"""Autonomous weekly operations (post-consolidation directive, 2 Dec 2026): the journal-derived weekly state of the five studies, the scheduler's emit stage after
the refresh (whatever DIST's outcome) and on a later wake, per-study windows, no false completion, process-group termination of descendants, the fail-closed
guards against running the real refresh/emits inside tests, and the scan-recovery containment of malformed volume, rate limits and stale names.
Disposable roots and fake processes only; a deterministic clock."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import types
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from app.forecast import tradingcal as TC

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/personal"))
import procgroup as PG          # noqa: E402
import scan_recovery as REC     # noqa: E402
import scheduled_refresh as SR  # noqa: E402
import weekly_state as WS       # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
CAL = TC.from_rows([{"date": d} for d in ("2026-11-24", "2026-12-25", "2027-01-01")])
O = "2026-12-04"


def at(y, m, d, hh, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=IST)


def ledger(path: Path, bodies: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        for b in bodies:
            fh.write(json.dumps({"body": b}) + "\n")


def write_emits(root: Path, grade: str = "PROSPECTIVE", origin: str = O, which=("range", "stack", "rev", "v2"), range_receipt: bool = True) -> None:
    if "range" in which:
        ledger(root / "range-iv-shadow/predictions.ndjson", [{"kind": "FORECAST", "origin": origin, "grade": grade, "symbol": "X"}])
        if range_receipt:
            with open(root / "range-iv-shadow/issue-receipts.ndjson", "a") as fh:
                fh.write(json.dumps({"kind": "ISSUE_RECEIPT", "status": "COMPLETE", "origin": origin, "expected": 1, "records_total": 1}) + "\n")
    for d, k in (("stack-fwd", "stack"), ("rev-fwd", "rev"), ("stack-fwd-v2", "v2")):
        if k in which:
            ledger(root / d / "predictions.ndjson", [{"kind": "FORECAST", "origin": origin, "grade": grade, "a": 1}, {"kind": "ISSUE_COMPLETE", "origin": origin, "grade": grade, "records": 1}])


def write_dist(root: Path, origin: str = O, grade: str = "PROSPECTIVE_SHADOW") -> None:
    ledger(root / "shadow/distribution-forecasts.ndjson", [{"kind": "DIST_PREDICTION", "evidence_grade": grade, "origin_session": origin}])


# ---- weekly state from the journals ----------------------------------------------------------------------------------------------------------------------------

def test_state_reads_the_journals_and_per_study_windows(tmp_path):
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 4, 20, 0), research=tmp_path, cal=CAL)
    assert {k: v["state"] for k, v in st["studies"].items()} == {s: "PENDING" for s in WS.STUDIES}
    assert st["studies"]["DIST_RISK_v1"]["deadline_ist"] == "2026-12-07T08:30+05:30" and st["studies"]["STACK_FWD_v1"]["deadline_ist"] == "2026-12-07T09:15+05:30"
    write_dist(tmp_path)
    write_emits(tmp_path)
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 4, 20, 0), research=tmp_path, cal=CAL)
    assert st["all_prospective"] and st["emits_complete"] and not st["emits_pending"]


def test_a_late_or_pilot_record_is_never_counted_and_a_partial_issue_is_not_complete(tmp_path):
    write_dist(tmp_path, grade="SHADOW_ENTRY_KNOWN")
    write_emits(tmp_path, grade="LATE", which=("stack",))
    ledger(tmp_path / "rev-fwd/predictions.ndjson", [{"kind": "FORECAST", "origin": O, "grade": "PROSPECTIVE"}])          # records but no ISSUE_COMPLETE (a crash)
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 5, 10, 0), research=tmp_path, cal=CAL)
    s = {k: v["state"] for k, v in st["studies"].items()}
    assert s["DIST_RISK_v1"] == "WRITTEN_NOT_PROSPECTIVE" and s["STACK_FWD_v1"] == "WRITTEN_NOT_PROSPECTIVE" and s["REV_FWD_v1"] == "PARTIAL"
    assert not st["all_prospective"] and "REV_FWD_v1" in st["emits_pending"]
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 7, 9, 15), research=tmp_path, cal=CAL)                          # the window has closed
    assert st["studies"]["REV_FWD_v1"]["state"] == "PARTIAL_MISSED" and st["studies"]["STACK_FWD_v2"]["state"] == "MISSED"


def test_a_late_range_record_is_not_prospective(tmp_path):
    write_emits(tmp_path, grade="LATE", which=("range",))
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 7, 10, 0), research=tmp_path, cal=CAL)
    assert st["studies"]["RANGE_IV_v1"]["state"] == "WRITTEN_NOT_PROSPECTIVE"


def test_a_record_for_another_origin_never_satisfies_this_one(tmp_path):
    write_emits(tmp_path, origin="2026-11-27")
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 4, 20, 0), research=tmp_path, cal=CAL)
    assert st["emits_pending"] == list(WS.EMIT_STUDIES)


# ---- the scheduler's emit stage -------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def ops(monkeypatch, tmp_path):
    monkeypatch.setattr(SR, "RESEARCH", tmp_path)
    monkeypatch.setattr(SR, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(SR, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(SR, "load_calendar", lambda refresh=False: CAL)
    write_dist(tmp_path, origin="2026-11-27")
    clock = {"now": at(2026, 12, 4, 18, 30)}

    class D(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"] if tz else clock["now"].replace(tzinfo=None)
    monkeypatch.setattr(SR.dt, "datetime", D)
    monkeypatch.setattr(SR, "_sleep", lambda sec: clock.__setitem__("now", clock["now"] + dt.timedelta(seconds=sec)))
    plan = {"refresh": [], "emits": [], "emit_writes": "PROSPECTIVE"}

    def refresh(argv, env, timeout):
        clock["now"] += dt.timedelta(minutes=20)
        res = plan["refresh"].pop(0) if plan["refresh"] else "FAIL"
        if res == "OK":
            write_dist(tmp_path)
        (tmp_path / "sync-status.json").write_text(json.dumps({"steps": {"prices": {"status": "OK" if res == "OK" else "FAILED"}, "journal": {"status": "OK" if res == "OK" else "SKIPPED"}}}))
        return types.SimpleNamespace(returncode=0 if res == "OK" else 1, stdout="", stderr="", timed_out=False)

    def emits(timeout):
        plan["emits"].append((clock["now"], timeout))
        if plan["emit_writes"]:
            write_emits(tmp_path, grade=plan["emit_writes"])
        return 0 if plan["emit_writes"] == "PROSPECTIVE" else 1
    monkeypatch.setattr(SR, "_refresh", refresh)
    monkeypatch.setattr(SR, "_run_emits", emits)
    monkeypatch.setattr(SR.subprocess, "run", lambda argv, **kw: types.SimpleNamespace(returncode=0, stdout=json.dumps({"running": False}), stderr=""))
    return plan, clock, tmp_path


def lines(tmp):
    return [json.loads(l) for l in (tmp / "log.ndjson").read_text().splitlines()]


def test_after_a_recorded_refresh_the_emit_chain_runs_once_and_the_state_is_read_back_from_the_journals(ops):
    plan, clock, tmp = ops
    plan["refresh"] = ["OK"]
    out = SR.run(clock["now"], cal=CAL)
    assert out["outcome"] == "RECORDED" and len(plan["emits"]) == 1
    w = out["weekly"]
    assert w["emit_stage"] == "RAN" and w["before"]["STACK_FWD_v1"] == "PENDING" and w["after"] == {s: "PROSPECTIVE" for s in WS.STUDIES} and w["all_prospective"]
    assert lines(tmp)[-1]["kind"] == "WEEKLY_STATE"


def test_dist_success_never_implies_the_others_and_late_emits_are_not_completion(ops):
    plan, clock, tmp = ops
    plan["refresh"], plan["emit_writes"] = ["OK"], "LATE"
    out = SR.run(clock["now"], cal=CAL)
    assert out["outcome"] == "RECORDED" and out["weekly"]["after"]["DIST_RISK_v1"] == "PROSPECTIVE"
    assert out["weekly"]["after"]["STACK_FWD_v1"] == "WRITTEN_NOT_PROSPECTIVE" and out["weekly"]["all_prospective"] is False


def test_when_every_refresh_attempt_fails_the_emits_are_still_attempted_inside_their_own_window(ops):
    plan, clock, tmp = ops
    plan["emit_writes"] = None                                                         # the emit tools refuse (stale inputs): nothing written
    out = SR.run(clock["now"], cal=CAL)
    assert out["terminal"] == "RETRIES_EXHAUSTED" and out["weekly"]["emit_stage"] == "RAN" and out["weekly"]["after"]["STACK_FWD_v1"] == "PENDING"


def test_a_saturday_wake_after_a_recorded_dist_runs_only_the_pending_emits(ops):
    plan, clock, tmp = ops
    write_dist(tmp)                                                                     # Friday's DIST record exists; the Friday job died before its emits
    clock["now"] = at(2026, 12, 5, 10, 0)
    out = SR.run(clock["now"], cal=CAL)
    assert out["decision"] == "SKIP" and len(plan["emits"]) == 1 and out["weekly"]["emit_stage"] == "RAN" and out["weekly"]["all_prospective"]
    out2 = SR.run(at(2026, 12, 5, 10, 5), cal=CAL)                                       # a second wake: nothing pending, nothing re-run
    assert out2["weekly"]["emit_stage"] == "NOTHING_PENDING" and len(plan["emits"]) == 1


def test_no_emit_round_starts_after_the_emit_latest_start(ops):
    plan, clock, tmp = ops
    write_dist(tmp)
    clock["now"] = at(2026, 12, 7, 8, 40)                                                # after 09:15 - 40 min
    out = SR.run(clock["now"], cal=CAL)
    assert out["weekly"]["emit_stage"] == "WINDOW_CLOSED" and plan["emits"] == []


def test_the_emit_timeout_is_bounded_by_the_emit_window(ops):
    plan, clock, tmp = ops
    plan["refresh"] = ["OK"]
    SR.run(clock["now"], cal=CAL)
    started, timeout = plan["emits"][0]
    assert started + dt.timedelta(seconds=timeout) <= at(2026, 12, 7, 9, 35)              # latest start 08:35 + 60 min slack


def test_the_real_refresh_and_emits_refuse_to_run_inside_a_test():
    with pytest.raises(RuntimeError, match="REAL refresh"):
        SR._refresh(["true"], {}, 5)
    with pytest.raises(RuntimeError, match="REAL weekly emits"):
        SR._run_emits(5)
    import weekly_emits as WE
    with pytest.raises(RuntimeError, match="REAL emit"):
        WE.subprocess_runner("stack_fwd.py", "emit")


# ---- process groups -------------------------------------------------------------------------------------------------------------------------------------------

def test_a_timeout_terminates_the_whole_process_group_so_no_descendant_writes_afterwards(tmp_path):
    marker = tmp_path / "late-write"
    grand = tmp_path / "grand.py"
    grand.write_text(f"import time\ntime.sleep(3)\nopen({str(marker)!r}, 'w').write('x')\n")
    child = tmp_path / "child.py"
    child.write_text(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, {str(grand)!r}])\ntime.sleep(30)\n")
    t0 = time.monotonic()
    rc, out, err, timed_out = PG.run_group([sys.executable, str(child)], timeout=1.0)
    assert timed_out and rc == -9 and time.monotonic() - t0 < 25
    time.sleep(4)                                                                        # the grandchild would have written at t = 3 s
    assert not marker.exists()


def test_an_exception_in_the_caller_terminates_the_group(tmp_path, monkeypatch):
    marker = tmp_path / "late-write"
    grand = tmp_path / "grand.py"
    grand.write_text(f"import time\ntime.sleep(2)\nopen({str(marker)!r}, 'w').write('x')\n")
    script = tmp_path / "child.py"
    script.write_text(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, {str(grand)!r}])\ntime.sleep(30)\n")
    child = str(script)
    real = PG.subprocess.Popen

    class Boom(real):
        def communicate(self, *a, **k):
            time.sleep(0.5)                                                                # the grandchild has been started
            raise KeyboardInterrupt
    monkeypatch.setattr(PG.subprocess, "Popen", Boom)
    with pytest.raises(KeyboardInterrupt):
        PG.run_group([sys.executable, child], timeout=10)
    time.sleep(3)
    assert not marker.exists() and not PG.CURRENT


# ---- scan-recovery containment ---------------------------------------------------------------------------------------------------------------------------------

def _db(tmp_path):
    from sqlalchemy import create_engine, text
    eng = create_engine(f"sqlite:///{tmp_path / 's.sqlite'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE daily_prices (ticker VARCHAR NOT NULL, date DATE NOT NULL, open FLOAT, high FLOAT, low FLOAT, close FLOAT, volume FLOAT, PRIMARY KEY (ticker, date))"))
    return eng


def test_a_bar_with_a_missing_volume_is_purged_and_the_frozen_volume_signal_then_scores(tmp_path):
    from app.database import load_prices, upsert_prices
    from app.signals.volume import compute_volume
    eng = _db(tmp_path)
    idx = pd.bdate_range(end="2026-11-27", periods=275)
    c = np.linspace(100, 120, 275)
    df = pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": np.linspace(1e5, 2e5, 275)}, index=idx)
    df.iloc[-3, df.columns.get_loc("Volume")] = np.nan                                     # valid close, missing volume
    upsert_prices("X.NS", df, eng)
    with eng.connect() as cn:
        from sqlalchemy import text
        cn.execute(text("UPDATE daily_prices SET volume = NULL WHERE ticker='X.NS' AND volume = 0"))
        cn.commit()
    before = load_prices("X.NS", eng, days=380)
    assert before["Volume"].isna().sum() == 1 and before["Close"].notna().all()                # a valid close with a missing volume is stored
    assert REC.purge_invalid(eng, ["X.NS"]) == 1                                           # exactly that malformed bar is removed
    after = load_prices("X.NS", eng, days=380)
    assert len(after) == len(before) - 1 and after["Volume"].notna().all() and after["Close"].notna().all()
    compute_volume(after)                                                                   # the frozen signal sees only complete bars


def test_a_rate_limit_response_stops_the_recovery_at_once():
    EXP = dt.date(2026, 11, 27)
    idx = pd.bdate_range(end=pd.Timestamp(EXP), periods=275)
    good = [(d.date(), 100.0) for d in idx]
    store = {f"T{i}.NS": good for i in range(100)}
    for i in range(30):
        store[f"T{i}.NS"] = good[:-1]                                                      # 30 names lack the session
    store["^NSEI"] = good
    calls = []

    def dl(chunk):
        calls.append(chunk)
        raise RuntimeError("YFRateLimitError: Too Many Requests. Rate limited. Try after a while.")
    out = REC.recover(sorted(k for k in store if k != "^NSEI"), "^NSEI", EXP, load_rows=lambda t: store[t], download=dl, write=lambda t, df: None, window=380, sleep=lambda s: None)
    assert out["status"] == "PROVIDER_RATE_LIMITED" and len(calls) == 1


def test_stale_names_are_presented_without_prices_so_they_count_against_the_guard(monkeypatch):
    import app.scanner as S
    from app.data import fetcher as F
    monkeypatch.setattr(S, "get_price_df", lambda t, *a, **k: pd.DataFrame({"Close": [1.0]}))
    monkeypatch.setattr(S, "ensure_prices", lambda *a, **k: "downloaded")
    monkeypatch.setattr(F, "ensure_prices", lambda *a, **k: "downloaded")
    REC.disable_downloads(frozenset({"OLD.NS"}))
    assert S.get_price_df("OLD.NS").empty and not S.get_price_df("NEW.NS").empty and S.ensure_prices(["X"]) is None and F.ensure_prices(["X"]) is None


# ---- independent ops review round 2 (2 Dec 2026) ---------------------------------------------------------------------------------------------------------------

def test_a_nested_managed_child_in_its_own_session_dies_with_the_outer_group(tmp_path):
    """review M1: run_group children start NEW sessions, so an outer killpg cannot reach a nested group; the nested caller's SIGTERM handler kills it."""
    marker = tmp_path / "late-write"
    tp = str(Path(PG.__file__).parent)
    grand = tmp_path / "grand.py"
    grand.write_text(f"import time\ntime.sleep(4)\nopen({str(marker)!r}, 'w').write('x')\n")
    mid = tmp_path / "mid.py"                       # a wrapper (like refresh_all) that itself runs a managed child in a new session
    mid.write_text(f"import sys\nsys.path.insert(0, {tp!r})\nimport procgroup\nprocgroup.run_group([sys.executable, {str(grand)!r}], timeout=60)\n")
    rc, out, err, timed_out = PG.run_group([sys.executable, str(mid)], timeout=1.5)
    assert timed_out
    time.sleep(5)
    assert not marker.exists()


def test_a_malformed_issue_deadline_refuses_instead_of_meaning_no_deadline(monkeypatch):
    import shadow_run as SH
    monkeypatch.setenv("TR_ISSUE_DEADLINE_UTC", "next monday")
    with pytest.raises(SystemExit, match="malformed deadline"):
        SH.issue_deadline()
    monkeypatch.setenv("TR_ISSUE_DEADLINE_UTC", "2026-12-07T03:00:00+00:00")
    assert SH.issue_deadline().isoformat() == "2026-12-07T03:00:00+00:00"


def test_dist_written_inside_the_45_minute_margin_is_flagged(tmp_path):
    ledger(tmp_path / "shadow/distribution-forecasts.ndjson", [{"kind": "DIST_PREDICTION", "evidence_grade": "PROSPECTIVE_SHADOW", "origin_session": O, "written_utc": "2026-12-07T03:20:00+00:00"}])
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 7, 10, 0), research=tmp_path, cal=CAL)
    assert st["studies"]["DIST_RISK_v1"]["written_inside_45min_margin"] == 1


def test_an_emit_chain_waiting_when_a_refresh_starts_stops_instead_of_running_during_it(monkeypatch, tmp_path):
    import fcntl
    import weekly_emits as WE
    monkeypatch.setattr(WE, "RESEARCH", tmp_path)
    monkeypatch.setattr(WE, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(WE, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(WE, "REFRESH_LOCK", tmp_path / ".refresh.lock")
    holder = {}
    clock = {"t": at(2026, 12, 4, 20, 0)}

    def sleep(sec):
        clock["t"] = clock["t"] + dt.timedelta(seconds=sec)
        if "fh" not in holder:                                                              # the Saturday refresh starts while the chain waits
            holder["fh"] = open(tmp_path / ".refresh.lock", "w")
            fcntl.flock(holder["fh"], fcntl.LOCK_EX)
    monkeypatch.setattr(WE, "_sleep", sleep)
    calls = []

    def runner(tool, cmd):
        calls.append(tool)
        return 0, json.dumps({"records_written": 0, "reason": "STALE_INPUTS: panel"} if tool == "stack_fwd.py" else {"records_written": 1, "grade": "PROSPECTIVE", "scored": 0}), ""
    out = WE.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=at(2026, 12, 7, 8, 35))
    assert out["outcome"] == "STOPPED_REFRESH_STARTED" and len(calls) == len(WE.STEPS)


def test_a_monday_morning_wake_after_dist_missed_still_runs_the_emits(ops):
    plan, clock, tmp = ops
    clock["now"] = at(2026, 12, 7, 7, 0)                                                   # DIST's latest start (06:00 since 8 Dec 2026) has passed; emits' window open to 08:35
    out = SR.run(clock["now"], cal=CAL)
    assert out["decision"] == "MISSED" and out["weekly"]["emit_stage"] == "RAN" and len(plan["emits"]) == 1


def test_main_installs_the_sigterm_handler(monkeypatch):
    import signal
    before = signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(SR, "run", lambda now, dry_run=False: {"decision": "SKIP"})
    monkeypatch.setattr(sys, "argv", ["scheduled_refresh.py", "--dry-run"])
    try:
        SR.main()
        h = signal.getsignal(signal.SIGTERM)
        assert callable(h) and h is not before
        with pytest.raises(SystemExit) as e:
            h(signal.SIGTERM, None)
        assert e.value.code == 143
    finally:
        signal.signal(signal.SIGTERM, before)


def test_an_instrument_without_an_indian_equity_isin_is_never_ranked():
    import research_snapshot as RSS
    fam = {"EARNINGS": ["e"], "ANNOUNCEMENTS": ["an"], "INSIDER": ["i"], "ORDERS": ["o"], "SECTOR": ["s"], "DELIVERY": ["d"], "CONTEXT": ["c"]}
    names = ["e", "an", "i", "o", "s", "d", "c"]
    X = np.ones((4, 7))
    cls, _ = RSS.support(fam, names, X, ["INE001A01036", "INF204KB17I5", None, "XYZ"])
    assert cls == ["FULL", "NOT_APPLICABLE", "UNVERIFIED_INSTRUMENT", "UNVERIFIED_INSTRUMENT"]


# ---- RANGE_IV_v1 completion receipt (8 Dec 2026) ----------------------------------------------------------------------------------------------------------------

def test_range_records_without_a_complete_receipt_read_partial_never_complete(tmp_path):
    write_dist(tmp_path)
    write_emits(tmp_path, range_receipt=False)
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 4, 20, 0), research=tmp_path, cal=CAL)
    assert st["studies"]["RANGE_IV_v1"]["state"] == "PARTIAL" and "RANGE_IV_v1" in st["emits_pending"] and not st["all_prospective"]
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 7, 9, 30), research=tmp_path, cal=CAL)
    assert st["studies"]["RANGE_IV_v1"]["state"] == "PARTIAL_MISSED"


def test_a_receipt_whose_count_differs_from_the_journal_is_not_accepted(tmp_path):
    write_dist(tmp_path)
    write_emits(tmp_path, range_receipt=False)
    with open(tmp_path / "range-iv-shadow/issue-receipts.ndjson", "a") as fh:
        fh.write(json.dumps({"kind": "ISSUE_RECEIPT", "status": "COMPLETE", "origin": O, "expected": 2, "records_total": 2}) + "\n")
    st = WS.state(dt.date(2026, 12, 4), now=at(2026, 12, 4, 20, 0), research=tmp_path, cal=CAL)
    assert st["studies"]["RANGE_IV_v1"]["state"] == "PARTIAL"


# ---- startup reconciliation after a SIGKILL of the outer job (8 Dec 2026) ----------------------------------------------------------------------------------------

def _dead_pid() -> int:
    import subprocess
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


def _alive(pid: int) -> bool:
    import os
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _orphan(tmp_path, cmd, owner_pid=None, leader_start=None):
    import subprocess
    import procgroup as PG
    p = subprocess.Popen(cmd, start_new_session=True)
    (tmp_path / "reg").mkdir(exist_ok=True)
    rec = {"pgid": p.pid, "leader_start": leader_start if leader_start is not None else PG._start_time(p.pid), "leader_argv0": " ".join(cmd),
           "owner_pid": owner_pid or _dead_pid(), "owner_start": "Thu Jan  1 00:00:00 2026"}
    (tmp_path / "reg" / f"{p.pid}.json").write_text(json.dumps(rec))
    return p


def test_an_orphan_group_whose_owner_died_is_killed_only_after_its_identity_is_verified(tmp_path):
    import procgroup as PG
    p = _orphan(tmp_path, ["sleep", "60"])
    out = PG.reap_orphans(tmp_path / "reg")
    p.wait(timeout=15)
    assert out == [{"pgid": p.pid, "action": "KILLED_ORPHAN_GROUP"}] and not list((tmp_path / "reg").glob("*.json"))


def test_a_reused_pid_is_never_killed(tmp_path):
    import procgroup as PG
    p = _orphan(tmp_path, ["sleep", "60"], leader_start="Mon Jan  5 00:00:00 2026")       # the recorded start time is not this process's
    out = PG.reap_orphans(tmp_path / "reg")
    assert out[0]["action"] == "REMOVED_PID_REUSED" and _alive(p.pid)
    p.kill()
    p.wait()


def test_a_group_whose_owner_is_alive_is_kept(tmp_path):
    import os
    import procgroup as PG
    p = _orphan(tmp_path, ["sleep", "60"])
    rec = json.loads((tmp_path / "reg" / f"{p.pid}.json").read_text())
    rec.update(owner_pid=os.getpid(), owner_start=PG._start_time(os.getpid()))
    (tmp_path / "reg" / f"{p.pid}.json").write_text(json.dumps(rec))
    out = PG.reap_orphans(tmp_path / "reg")
    assert out[0]["action"] == "KEPT_OWNER_ALIVE" and _alive(p.pid)
    p.kill()
    p.wait()


def test_surviving_members_of_a_departed_leader_are_killed_only_if_they_belong_to_this_repository(tmp_path):
    import subprocess
    import sys
    import time
    import procgroup as PG
    marker = PG.REPO_MARK
    # leader starts a child that keeps running (same group), then exits
    script = f"import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)','{marker}']); subprocess.Popen(['sleep','61'])"
    p = _orphan(tmp_path, [sys.executable, "-c", script])
    p.wait(timeout=15)
    time.sleep(0.5)
    members = PG._members(p.pid)
    assert len(members) == 2
    out = PG.reap_orphans(tmp_path / "reg")
    time.sleep(0.5)
    left = PG._members(p.pid)
    assert out[0]["action"] == "KILLED_SURVIVING_MEMBERS" and len(left) == 1 and "sleep 61" in left[0][1]          # the foreign 'sleep' is left alone
    subprocess.run(["kill", str(left[0][0])])


def test_the_scheduled_job_exit_code_reflects_an_incomplete_week():
    import scheduled_refresh as SR
    assert SR.exit_code({"decision": "RUN", "outcome": "RECORDED", "weekly": {"after": {s: "PROSPECTIVE" for s in WS.STUDIES}}}) == 0
    assert SR.exit_code({"decision": "RUN", "outcome": "FAILED"}) == 1
    assert SR.exit_code({"decision": "SKIP", "weekly": {"after": {"RANGE_IV_v1": "PARTIAL"}}}) == 1
    assert SR.exit_code({"decision": "SKIP", "weekly": {"after": {"STACK_FWD_v1": "PENDING"}}}) == 1
    assert SR.exit_code({"decision": "SKIP", "weekly": {"after": {"STACK_FWD_v1": "MISSED"}}}) == 0           # a closed window is not 'incomplete work'
    assert SR.exit_code({"decision": "NOT_IN_WINDOW"}) == 0
    assert SR.exit_code({"decision": "SKIP", "weekly": {"after": {"RANGE_IV_v1": "PARTIAL_MISSED"}}}) == 0    # one policy: closed windows owe nothing more



def test_a_leader_that_execs_is_still_recognised_by_pid_and_start_time(tmp_path):
    """ops review 8 Dec 2026: ./trendradar (sh) and the venv python re-exec, so the command changes but (pid, start time) does not."""
    import procgroup as PG
    p = _orphan(tmp_path, ["/bin/sh", "-c", "exec sleep 60"])
    import time
    time.sleep(0.5)
    out = PG.reap_orphans(tmp_path / "reg")
    p.wait(timeout=15)
    assert out[0]["action"] == "KILLED_ORPHAN_GROUP"


def test_when_ps_cannot_tell_the_group_is_kept(tmp_path, monkeypatch):
    import procgroup as PG
    p = _orphan(tmp_path, ["sleep", "60"])
    monkeypatch.setattr(PG, "_start_time", lambda pid: None)           # ps failed for a process that exists
    out = PG.reap_orphans(tmp_path / "reg")
    assert out[0]["action"] == "KEPT_UNKNOWN" and _alive(p.pid) and list((tmp_path / "reg").glob("*.json"))
    p.kill()
    p.wait()


def test_an_old_record_never_kills_members_of_a_recycled_group(tmp_path):
    import sys
    import time
    import procgroup as PG
    marker = PG.REPO_MARK
    script = f"import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)','{marker}'])"
    p = _orphan(tmp_path, [sys.executable, "-c", script])
    p.wait(timeout=15)
    time.sleep(0.5)
    out = PG.reap_orphans(tmp_path / "reg", now=time.time() + PG.MAX_RECORD_AGE_S + 60)
    left = PG._members(p.pid)
    assert out[0]["action"] == "REMOVED_LEADER_GONE" and len(left) == 1
    import subprocess
    subprocess.run(["kill", str(left[0][0])])
