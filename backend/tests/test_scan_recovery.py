"""Bounded recovery of the v1 scan download (tools/personal/scan_recovery.py) and the bounded in-window retry of the scheduled refresh (tools/personal/scheduled_refresh.py).
Deterministic fault injection of the 27 Nov 2026 failure (one contiguous truncated batch + names with no usable close), partial responses, recovery on a later attempt,
exhaustion, request budget, deadline, market-wide delay, never overwriting with a worse response, the real SQLite upsert path, and the scheduler's attempt loop
(restart-safe bound, deadline, not-retryable failures, a record written elsewhere, no duplicate). No network, no real store."""
from __future__ import annotations

import datetime as dt
import json
import sys
import types
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from app.forecast import tradingcal as TC

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/personal"))
import scan_recovery as REC          # noqa: E402
import scheduled_refresh as SR       # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
EXP = dt.date(2026, 11, 27)
SESSIONS = list(pd.bdate_range(end=pd.Timestamp(EXP), periods=275).date)          # a synthetic 275-session window ending on the expected session
BENCH = "^NSEI"


def good(n=275, end=EXP):
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in SESSIONS if d <= end][-n:])
    c = np.linspace(100, 120, len(idx))
    return pd.DataFrame({"Open": c, "High": c + 1, "Low": c - 1, "Close": c, "Volume": 1e5}, index=idx)


def truncated(valid_oldest=11):
    df = good()
    df.loc[df.index[valid_oldest:], ["Open", "High", "Low", "Close"]] = np.nan        # the 27 Nov shape: oldest 11 closes valid, the rest NaN
    return df


def no_close():
    df = good()
    df["Close"] = np.nan
    return df


class Store:
    """in-memory stand-in for daily_prices with the frozen upsert semantics (INSERT OR REPLACE by date)."""
    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.writes: list[str] = []

    def put(self, t, df):
        m = self.rows.setdefault(t, {})
        for idx, c in df["Close"].items():
            m[idx.date()] = None if (c is None or (isinstance(c, float) and np.isnan(c))) else float(c)

    def load(self, t):
        return sorted(self.rows.get(t, {}).items())[-380:]

    def write(self, t, df):
        self.writes.append(t)
        self.put(t, df)


def world_27nov():
    """500 tickers; a contiguous alphabetical batch of 25 truncated, 3 with no usable close (the 27 Nov 2026 accounting)."""
    s = Store()
    tickers = [f"T{i:03d}.NS" for i in range(500)]
    bad_batch, no_close_names = tickers[300:325], tickers[400:403]
    for t in tickers:
        s.put(t, truncated() if t in bad_batch else no_close() if t in no_close_names else good())
    s.put(BENCH, good())
    return s, tickers, set(bad_batch) | set(no_close_names)


def run(s, tickers, download, **kw):
    sleeps = []
    out = REC.recover(tickers, BENCH, EXP, load_rows=s.load, download=download, write=s.write, window=380, sleep=sleeps.append, **kw)
    return out, sleeps


# ---- classification ---------------------------------------------------------------------------------------------------------------------------------------------

def rows(df):
    return REC.df_rows(df)


@pytest.mark.parametrize("df,cls", [
    (good(), "OK"),
    (truncated(), "NULL_CLOSES"),
    (no_close(), "NULL_CLOSES"),
    (good(end=EXP - dt.timedelta(days=1)), "LATEST_MISSING"),
    (good(n=10), "SHORT_VALID"),                    # a new listing: every row valid, fewer than the method's 22
])
def test_classification_of_a_stored_window(df, cls):
    assert REC.classify_rows(rows(df), EXP)[0] == cls


def test_empty_is_no_rows_and_a_few_suspension_days_are_tolerated():
    assert REC.classify_rows([], EXP)[0] == "NO_ROWS"
    df = good()
    df.loc[df.index[100:103], "Close"] = np.nan                                          # three suspended sessions
    assert REC.classify_rows(rows(df), EXP)[0] == "OK"
    df.loc[df.index[100:120], "Close"] = np.nan                                          # twenty: no longer a suspension, a malformed response
    assert REC.classify_rows(rows(df), EXP)[0] == "NULL_CLOSES"


# ---- recovery ---------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_27_nov_failure_is_recovered_by_refetching_only_the_affected_tickers():
    s, tickers, bad = world_27nov()
    asked = []

    def dl(chunk):
        asked.append(list(chunk))
        return {t: good() for t in chunk}
    out, sleeps = run(s, tickers, dl)
    assert out["before_counts"] == {"NULL_CLOSES": 28, "OK": 472}                        # the 472/500 of 27 Nov
    assert out["status"] == "COMPLETE" and out["after_counts"] == {"OK": 500} and set(out["recovered"]) == bad
    assert sorted(t for c in asked for t in c) == sorted(bad) and out["requests"] == 3 and max(len(c) for c in asked) <= REC.BATCH
    assert sleeps == [REC.DELAYS_S[0]] and len(out["attempts"]) == 1


def test_recovery_on_a_later_attempt():
    s, tickers, bad = world_27nov()
    n = {"k": 0}

    def dl(chunk):
        n["k"] += 1
        return {t: (truncated() if n["k"] <= 3 else good()) for t in chunk}            # the first round (3 requests) is still truncated
    out, sleeps = run(s, tickers, dl)
    assert out["status"] == "COMPLETE" and len(out["attempts"]) == 2 and sleeps == list(REC.DELAYS_S[:2])
    assert sorted(out["attempts"][0]["improved"]) == ["T400.NS", "T401.NS", "T402.NS"]          # 0 -> 11 valid closes is strictly better and is kept; still retried
    assert len(out["attempts"][0]["rejected_worse"]) == 25


def test_retry_exhaustion_is_bounded_and_reported():
    s, tickers, bad = world_27nov()
    out, sleeps = run(s, tickers, lambda chunk: {t: truncated() for t in chunk})
    assert out["status"] == "PARTIAL" and set(out["unrecovered"]) == bad and len(out["attempts"]) == REC.ATTEMPTS
    assert sleeps == list(REC.DELAYS_S) and out["requests"] == 3 * REC.ATTEMPTS


def test_a_worse_response_never_overwrites_a_better_stored_one():
    s = Store()
    partial = good()
    partial.loc[partial.index[200:], "Close"] = np.nan                                     # 200 valid closes, then a truncated tail
    s.put("X.NS", partial)
    s.put(BENCH, good())
    for i in range(9):
        s.put(f"G{i}.NS", good())
    before = dict(s.rows["X.NS"])
    out, _ = run(s, ["X.NS"] + [f"G{i}.NS" for i in range(9)], lambda chunk: {t: no_close() for t in chunk})
    assert s.rows["X.NS"] == before and "X.NS" not in s.writes and out["status"] == "PARTIAL"


def test_a_partial_response_that_omits_tickers_and_a_failing_request_do_not_crash():
    s, tickers, bad = world_27nov()
    n = {"k": 0}

    def dl(chunk):
        n["k"] += 1
        if n["k"] == 1:
            raise TimeoutError("read timed out")
        return {t: good() for t in chunk[: len(chunk) // 2]}                              # half of each batch missing from the response
    out, _ = run(s, tickers, dl)
    assert out["attempts"][0]["errors"] and out["status"] in ("COMPLETE", "PARTIAL") and len(out["recovered"]) >= 14


def test_a_provider_delay_on_the_benchmark_is_never_hammered():
    s, tickers, _ = world_27nov()
    s.rows[BENCH] = {}
    s.put(BENCH, good(end=EXP - dt.timedelta(days=1)))
    calls = []
    out, sleeps = run(s, tickers, lambda chunk: calls.append(chunk) or {})
    assert out["status"] == "PROVIDER_NOT_FINAL" and calls == [] and sleeps == [] and out["requests"] == 0


def test_a_universe_wide_failure_is_left_to_the_scheduled_retry():
    s = Store()
    tickers = [f"T{i:03d}.NS" for i in range(100)]
    for i, t in enumerate(tickers):
        s.put(t, truncated() if i < 50 else good())
    small = Store()
    small.put("A.NS", truncated()); small.put(BENCH, good())
    assert run(small, ["A.NS"], lambda chunk: {})[0]["status"] == "PARTIAL"            # one affected ticker in a tiny universe is not "provider-wide"
    s.put(BENCH, good())
    calls = []
    out, _ = run(s, tickers, lambda chunk: calls.append(chunk) or {})
    assert out["status"] == "PROVIDER_DEGRADED" and calls == []


def test_the_request_budget_and_the_deadline_stop_the_recovery():
    s, tickers, _ = world_27nov()
    out, _ = run(s, tickers, lambda chunk: {}, max_requests=4)
    assert out["requests"] == 4 and out["stopped"] == "REQUEST_BUDGET"
    s2, t2, _ = world_27nov()
    calls = []
    out2, sleeps = run(s2, t2, lambda chunk: calls.append(chunk) or {}, deadline=lambda: True)
    assert out2["stopped"] == "DEADLINE" and calls == [] and sleeps == []


def test_a_structurally_short_history_is_not_retried():
    s = Store()
    s.put("NEW.NS", good(n=10))
    s.put(BENCH, good())
    for i in range(9):
        s.put(f"G{i}.NS", good())
    calls = []
    out, _ = run(s, ["NEW.NS"] + [f"G{i}.NS" for i in range(9)], lambda chunk: calls.append(chunk) or {})
    assert calls == [] and out["status"] == "COMPLETE"


def test_the_real_sqlite_upsert_path_reproduces_the_overwrite_and_the_recovery(tmp_path):
    """the frozen upsert (INSERT OR REPLACE with NaN -> NULL) destroys valid closes; recovery through the same upsert restores them."""
    from sqlalchemy import create_engine, text
    from app.database import upsert_prices
    eng = create_engine(f"sqlite:///{tmp_path / 'scan.sqlite'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE daily_prices (ticker VARCHAR NOT NULL, date DATE NOT NULL, open FLOAT, high FLOAT, low FLOAT, close FLOAT, volume FLOAT, PRIMARY KEY (ticker, date))"))
    for t in ("LICI.NS", BENCH):
        upsert_prices(t, good(), eng)
    upsert_prices("LICI.NS", truncated(), eng)                                            # what the frozen fetcher did on 27 Nov
    load = REC.db_loader(eng, 380)
    assert REC.classify_rows(load("LICI.NS"), EXP)[0] == "NULL_CLOSES"
    out = REC.recover(["LICI.NS"], BENCH, EXP, load_rows=load, download=lambda chunk: {t: good() for t in chunk}, write=lambda t, df: upsert_prices(t, df, eng), window=380, sleep=lambda s: None)
    assert out["status"] == "COMPLETE" and REC.classify_rows(load("LICI.NS"), EXP)[0] == "OK"


def test_the_frozen_fetcher_and_scanner_are_not_edited_by_the_recovery():
    """the recovery only patches names at run time inside the scan child; the pinned legacy_v1 source digest is unchanged."""
    from app.quant import methods
    assert "scan_recovery" not in (Path(methods.__file__).parents[1] / "data/fetcher.py").read_text()
    assert "scan_recovery" not in (Path(methods.__file__).parents[1] / "scanner.py").read_text()


# ---- scheduled retry --------------------------------------------------------------------------------------------------------------------------------------------

CAL = TC.from_rows([{"date": d} for d in ("2026-11-24", "2026-12-25", "2027-01-01")])


def at(y, m, d, hh, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=IST)


@pytest.fixture
def sched(monkeypatch, tmp_path):
    monkeypatch.setattr(SR, "RESEARCH", tmp_path)
    monkeypatch.setattr(SR, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(SR, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(SR, "load_calendar", lambda refresh=False: CAL)
    monkeypatch.setattr(SR, "_refresh", lambda argv, env, timeout: SR.subprocess.run(argv, capture_output=True, text=True, env=env, timeout=timeout))
    emits = []
    monkeypatch.setattr(SR, "_run_emits", lambda timeout: emits.append(timeout) or 0)
    (tmp_path / "shadow").mkdir()
    (tmp_path / "shadow" / "distribution-forecasts.ndjson").write_text(json.dumps({"body": {"kind": "DIST_PREDICTION", "evidence_grade": "PROSPECTIVE_SHADOW", "origin_session": "2026-11-20"}}) + "\n")
    clock = {"now": at(2026, 11, 27, 18, 30)}

    class D(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"] if tz else clock["now"].replace(tzinfo=None)
    monkeypatch.setattr(SR.dt, "datetime", D)

    def sleep(sec):
        clock["now"] = clock["now"] + dt.timedelta(seconds=sec)
    monkeypatch.setattr(SR, "_sleep", sleep)
    plan = {"results": [], "calls": [], "running": True}

    def fake_run(argv, **kw):
        cmd = list(argv[1:])
        plan["calls"].append(cmd[0])
        if cmd[:1] == ["status"]:
            return types.SimpleNamespace(returncode=0, stdout=json.dumps({"running": plan["running"], "frontend_mode": "prod"}), stderr="")
        if cmd[:1] == ["refresh"]:
            clock["now"] = clock["now"] + dt.timedelta(minutes=20)
            res = plan["results"].pop(0) if plan["results"] else "PRICES_FAILED"
            if res == "OK":
                with open(tmp_path / "shadow" / "distribution-forecasts.ndjson", "a") as fh:
                    fh.write(json.dumps({"body": {"kind": "DIST_PREDICTION", "evidence_grade": "PROSPECTIVE_SHADOW", "origin_session": "2026-11-27"}}) + "\n")
                steps, rc = {"prices": {"status": "OK"}, "journal": {"status": "OK"}}, 0
            elif res == "JOURNAL_ERROR":
                steps, rc = {"prices": {"status": "OK"}, "history": {"status": "OK"}, "journal": {"status": "FAILED", "error": "x"}}, 0
            elif res == "NOT_FINAL":
                steps, rc = {"prices": {"status": "FAILED"}, "journal": {"status": "SKIPPED"}}, 3
            else:
                steps, rc = {"prices": {"status": "FAILED"}, "journal": {"status": "SKIPPED"}}, 1
            (tmp_path / "sync-status.json").write_text(json.dumps({"steps": steps}))
            return types.SimpleNamespace(returncode=rc, stdout="", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(SR.subprocess, "run", fake_run)
    return plan, clock, tmp_path


def kinds(tmp):
    return [json.loads(l)["kind"] for l in (tmp / "log.ndjson").read_text().splitlines()]


def test_a_failed_price_step_is_retried_and_the_second_attempt_records(sched):
    plan, clock, tmp = sched
    plan["results"] = ["PRICES_FAILED", "OK"]
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["outcome"] == "RECORDED" and [a["attempt"] for a in out["attempts"]] == [1, 2] and out["attempts"][0]["failure_class"] == "PRICES"
    assert kinds(tmp) == ["ATTEMPT_STARTED", "REFRESH_ATTEMPT", "REFRESH_RETRY_SCHEDULED", "ATTEMPT_STARTED", "REFRESH_ATTEMPT", "RUN_DECISION", "WEEKLY_STATE"]
    assert plan["calls"] == ["status", "stop", "refresh", "start", "stop", "refresh", "start"]      # the app is usable while the job waits
    assert "ORIGIN_MISSED" not in kinds(tmp)


def test_retries_are_bounded_and_a_restarted_process_cannot_exceed_the_bound(sched):
    plan, clock, tmp = sched
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["terminal"] == "RETRIES_EXHAUSTED" and len(out["attempts"]) == SR.MAX_ATTEMPTS and plan["calls"].count("refresh") == SR.MAX_ATTEMPTS
    assert clock["now"] < at(2026, 11, 30, 6, 30)
    plan["calls"].clear()
    out2 = SR.run(clock["now"], cal=CAL)                                                   # the job is started again inside the window
    assert out2["terminal"] == "RETRIES_EXHAUSTED" and "refresh" not in plan["calls"] and out2["outcome"] == "RETRIES_EXHAUSTED"


def test_no_retry_starts_after_the_latest_start_and_the_origin_is_then_accounted_missed(sched):
    plan, clock, tmp = sched
    clock["now"] = at(2026, 11, 29, 20, 0)
    out = SR.run(clock["now"], cal=CAL)
    assert out["terminal"] == "DEADLINE" and all(dt.datetime.fromisoformat(a["finished_ist"]) < at(2026, 11, 30, 6, 30) for a in out["attempts"])
    assert len(out["attempts"]) == 4                                                       # 20:20, 21:10, 23:30 Sun, 05:50 Mon; the next would start after 06:30
    assert "ORIGIN_MISSED" not in kinds(tmp)                                                # the window is still open at the end of the run
    clock["now"] = at(2026, 11, 30, 9, 30)
    SR.run(clock["now"], cal=CAL)
    assert kinds(tmp).count("ORIGIN_MISSED") == 1


def test_a_deterministic_journal_failure_is_not_retried(sched):
    plan, clock, tmp = sched
    plan["results"] = ["JOURNAL_ERROR"]
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["terminal"] == "NOT_RETRYABLE" and plan["calls"].count("refresh") == 1 and out["attempts"][0]["failure_class"] == "JOURNAL_OR_OTHER"


def test_a_provider_not_final_exit_is_retried(sched):
    plan, clock, tmp = sched
    plan["results"] = ["NOT_FINAL", "OK"]
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["attempts"][0]["failure_class"] == "PROVIDER_NOT_FINAL_OR_DEGRADED" and out["outcome"] == "RECORDED"


def test_a_record_written_elsewhere_while_waiting_stops_the_loop_without_a_duplicate(sched, monkeypatch):
    plan, clock, tmp = sched
    real_sleep = SR._sleep

    def sleep_and_record(sec):
        real_sleep(sec)
        jf = tmp / "shadow" / "distribution-forecasts.ndjson"
        if "2026-11-27" not in jf.read_text():
            jf.write_text(jf.read_text() + json.dumps({"body": {"kind": "DIST_PREDICTION", "evidence_grade": "PROSPECTIVE_SHADOW", "origin_session": "2026-11-27"}}) + "\n")
    monkeypatch.setattr(SR, "_sleep", sleep_and_record)
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["terminal"] == "RECORDED_ELSEWHERE" and plan["calls"].count("refresh") == 1
    assert "ORIGIN_MISSED" not in kinds(tmp)


def test_a_concurrent_run_during_the_retry_wait_is_refused(sched):
    import fcntl
    plan, clock, tmp = sched
    with open(tmp / ".lock", "w") as holder:                                                # the first process holds the lock for its whole retry loop
        fcntl.flock(holder, fcntl.LOCK_EX)
        out = SR.run(at(2026, 11, 28, 2, 0), cal=CAL)
    assert out["decision"] == "SKIP" and "already running" in out["reason"] and "refresh" not in plan["calls"]


def test_wait_until_uses_the_wall_clock_in_short_steps(sched):
    plan, clock, tmp = sched
    start = clock["now"]
    SR.wait_until(start + dt.timedelta(minutes=5, seconds=30))
    assert clock["now"] == start + dt.timedelta(minutes=5, seconds=30)


# ---- review round 1 (2 Dec 2026): regressions for the independent ops review ---------------------------------------------------------------------------------

def test_a_response_with_a_truncated_history_but_a_valid_latest_close_is_judged_on_what_would_be_stored():
    """judged on the response alone this is NULL_CLOSES (worse than the stored LATEST_MISSING) and would be refused; only its valid rows are stored, and the
    merged window is OK, so it is accepted and the NaN rows are never written."""
    s = Store()
    s.put("X.NS", good(end=EXP - dt.timedelta(days=3)))                                     # through Wednesday: Friday missing
    s.put(BENCH, good())
    for i in range(9):
        s.put(f"G{i}.NS", good())
    resp = good()
    resp.loc[resp.index[11:-1], "Close"] = np.nan                                            # truncated history, but Friday's close is valid
    out, _ = run(s, ["X.NS"] + [f"G{i}.NS" for i in range(9)], lambda chunk: {t: resp for t in chunk})
    assert out["status"] == "COMPLETE" and REC.classify_rows(s.load("X.NS"), EXP)[0] == "OK"
    assert all(v is not None for v in s.rows["X.NS"].values())                              # no NULL close was stored


def test_purging_invalid_rows_lets_the_frozen_volume_signal_score_a_window_that_had_a_null_close(tmp_path):
    from sqlalchemy import create_engine, text
    from app.database import load_prices, upsert_prices
    from app.signals.volume import compute_volume
    eng = create_engine(f"sqlite:///{tmp_path / 's.sqlite'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE daily_prices (ticker VARCHAR NOT NULL, date DATE NOT NULL, open FLOAT, high FLOAT, low FLOAT, close FLOAT, volume FLOAT, PRIMARY KEY (ticker, date))"))
    df = good()
    df["Volume"] = np.linspace(1e5, 2e5, len(df))
    df.loc[df.index[-4], "Close"] = np.nan                                                   # a NULL close three sessions ago, with volume
    upsert_prices("X.NS", df, eng)
    with pytest.raises(Exception):
        compute_volume(load_prices("X.NS", eng, days=380))                                   # the frozen signal fails on the stored NULL (the defect)
    assert REC.purge_invalid(eng, ["X.NS"]) == 1
    compute_volume(load_prices("X.NS", eng, days=380))                                       # and scores once the row without a price is gone


def test_after_the_purge_a_same_day_retry_makes_the_frozen_fetcher_download_again(tmp_path, monkeypatch):
    """the frozen fetcher treats a ticker whose newest row is dated today as fresh, even with a NaN close; the purge removes that row first."""
    from sqlalchemy import create_engine, text
    from app.data import fetcher as F
    eng = create_engine(f"sqlite:///{tmp_path / 's.sqlite'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE daily_prices (ticker VARCHAR NOT NULL, date DATE NOT NULL, open FLOAT, high FLOAT, low FLOAT, close FLOAT, volume FLOAT, PRIMARY KEY (ticker, date))"))
    df = good()
    df.loc[df.index[-1], "Close"] = np.nan
    F.upsert_prices(BENCH, df, eng)

    class D(dt.date):
        @classmethod
        def today(cls):
            return EXP

    class DT(dt.datetime):
        @classmethod
        def utcnow(cls):
            return dt.datetime(2026, 11, 27, 13, 35)
    calls = []
    monkeypatch.setattr(F, "date", D)
    monkeypatch.setattr(F, "datetime", DT)
    monkeypatch.setattr(F, "get_engine", lambda: eng)
    monkeypatch.setattr(F, "_download_chunk", lambda chunk, engine: calls.append(list(chunk)))
    monkeypatch.setattr(F.time, "sleep", lambda s: None)
    F.ensure_prices([BENCH])
    assert calls == []                                                                       # without the purge: nothing is fetched (the reviewer's repro)
    REC.purge_invalid(eng, [BENCH])
    F.ensure_prices([BENCH])
    assert calls == [[BENCH]]


def test_a_sleep_that_jumps_past_the_latest_start_ends_the_loop_without_another_attempt(sched, monkeypatch):
    plan, clock, tmp = sched
    monkeypatch.setattr(SR, "_sleep", lambda sec: clock.__setitem__("now", at(2026, 11, 30, 7, 0)))      # the Mac slept through Sunday
    out = SR.run(at(2026, 11, 29, 22, 0), cal=CAL)
    assert out["terminal"] == "DEADLINE" and plan["calls"].count("refresh") == 1


def test_a_run_that_ends_after_the_latest_start_accounts_the_origin_missed_itself(sched, monkeypatch):
    plan, clock, tmp = sched
    clock["now"] = at(2026, 11, 30, 5, 45)
    out = SR.run(clock["now"], cal=CAL)                                                      # one attempt, finished 06:05 > latest start 06:00 (150-minute budget)
    assert out["terminal"] == "DEADLINE" and kinds(tmp).count("ORIGIN_MISSED") == 1


def test_an_attempt_killed_mid_run_still_counts_towards_the_bound(sched):
    plan, clock, tmp = sched
    for k in range(SR.MAX_ATTEMPTS):                                                         # an earlier process logged its starts and was killed each time
        SR.append_log({"kind": "ATTEMPT_STARTED", "origin": "2026-11-27", "attempt": k + 1})
    out = SR.run(at(2026, 11, 28, 10, 0), cal=CAL)
    assert out["terminal"] == "RETRIES_EXHAUSTED" and "refresh" not in plan["calls"]


def test_a_status_file_not_rewritten_by_the_attempt_is_not_trusted_and_the_attempt_is_retried(sched, monkeypatch):
    plan, clock, tmp = sched
    import os
    (tmp / "sync-status.json").write_text(json.dumps({"steps": {"prices": {"status": "OK"}, "journal": {"status": "OK"}}}))   # last week's all-OK status
    old = (dt.datetime(2026, 11, 20, 12, 0, tzinfo=dt.timezone.utc)).timestamp()
    os.utime(tmp / "sync-status.json", (old, old))
    real = SR.subprocess.run

    def refresh_exits_early(argv, **kw):                                                     # e.g. "Stop TrendRadar first": returns 1 before writing any status
        if list(argv[1:2]) == ["refresh"]:
            clock["now"] = clock["now"] + dt.timedelta(minutes=1)
            return types.SimpleNamespace(returncode=1, stdout="", stderr="")
        return real(argv, **kw)
    monkeypatch.setattr(SR.subprocess, "run", refresh_exits_early)
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert out["attempts"][0]["failure_class"] == "STATUS_NOT_WRITTEN" and len(out["attempts"]) > 1


def test_a_hung_refresh_is_capped_at_the_run_budget_and_retried(sched, monkeypatch):
    plan, clock, tmp = sched
    real = SR.subprocess.run
    seen = []

    def hang_once(argv, **kw):
        if list(argv[1:2]) == ["refresh"]:
            seen.append(kw.get("timeout"))
            if len(seen) == 1:
                clock["now"] = clock["now"] + dt.timedelta(seconds=kw["timeout"])
                raise SR.subprocess.TimeoutExpired(argv, kw["timeout"])
        return real(argv, **kw)
    plan["results"] = ["OK"]
    monkeypatch.setattr(SR.subprocess, "run", hang_once)
    out = SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert seen[0] == (SR.RUN_BUDGET + dt.timedelta(minutes=30)).total_seconds()                # not the ~62 h left until the deadline
    assert out["attempts"][0]["failure_class"] == "TIMEOUT" and out["outcome"] == "RECORDED" and len(out["attempts"]) == 2


def test_the_app_is_restarted_even_if_the_loop_raises(sched, monkeypatch):
    plan, clock, tmp = sched
    real = SR.subprocess.run

    def boom(argv, **kw):
        if list(argv[1:2]) == ["refresh"]:
            plan["calls"].append("refresh")
            raise RuntimeError("unexpected")
        return real(argv, **kw)
    monkeypatch.setattr(SR.subprocess, "run", boom)
    with pytest.raises(RuntimeError):
        SR.run(at(2026, 11, 27, 18, 30), cal=CAL)
    assert plan["calls"][-1] == "start"


def test_an_unpublished_scan_leaves_no_completed_export_status(tmp_path, monkeypatch):
    """the scanner writes a 'completed' export before the 95% publish guard; when the child fails (guard or crash) the parent renames that status so
    refresh_all.step_prices can never accept an unpublished scan (independent review N1, 2 Dec 2026)."""
    import refresh_scan as RS_
    home = tmp_path / "home"
    exp = home / "private-data/fresh-scan/export"
    exp.mkdir(parents=True)

    def child(argv, **kw):
        (exp / "status.json").write_text('{"status": "completed", "tickers_scanned": 472}')      # what the frozen scan wrote on 27 Nov
        return types.SimpleNamespace(returncode=1)
    monkeypatch.setattr(RS_.subprocess, "run", child)
    monkeypatch.setattr(sys, "argv", ["refresh_scan.py", "--home", str(home), "--yes-contact-yahoo"])
    assert RS_.main() == 1
    assert not (exp / "status.json").exists() and (exp / "status.unpublished.json").exists()
    monkeypatch.setattr(RS_.subprocess, "run", lambda argv, **kw: types.SimpleNamespace(returncode=3))  # provider not final: nothing scored, the export is untouched
    (exp / "status.json").write_text('{"status": "completed"}')
    assert RS_.main() == 3 and (exp / "status.json").exists()
