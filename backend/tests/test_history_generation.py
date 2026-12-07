"""tools/personal/history_generation.py: staged, validated, atomically published generations of the provider history store (Workstream C, 2 Dec 2026).
Disposable root; the provider fetch and the exchange files are fakes. Covers: provisional bars after the expected session are dropped, the benchmark and
coverage gates, exchange fills only under the equivalence / no-ex-date conditions, a worse fresh series never replaces a better one, duplicate dates,
an interrupted publication leaves the published generation untouched, the one-time adoption, and refresh_all.last_bar ignoring rows without a close."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.forecast import tradingcal as TC

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/personal"))
import history_generation as HG   # noqa: E402

CAL = TC.from_rows([{"date": "2026-11-24"}])
E = "2026-12-01"
SESS = ["2026-11-20", "2026-11-23", "2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01"]


def series(dates, close=100.0, nan_at=(), vol=1000.0):
    rows = []
    for k, d in enumerate(dates):
        c = np.nan if d in nan_at else close + k
        rows.append({"date": d, "Open": c, "High": c, "Low": c, "Close": c, "Adj Close": (c * 0.9) if c == c else np.nan, "Volume": vol, "Dividends": 0.0, "Stock Splits": 0.0})
    return pd.DataFrame(rows).set_index("date")


def put(d: Path, name: str, df: pd.DataFrame):
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(gzip.compress(df.to_csv(index_label="date").encode()))


@pytest.fixture
def root(monkeypatch, tmp_path):
    res = tmp_path / "research"
    res.mkdir()
    monkeypatch.setattr(HG, "RES", res)
    monkeypatch.setattr(HG, "LINK", res / "history-max")
    monkeypatch.setattr(HG, "GENS", res / "history-generations")
    monkeypatch.setattr(HG, "STAGING", res / "history-staging")
    monkeypatch.setattr(HG, "MIN_SHARE", 0.9)
    monkeypatch.setattr(HG, "configured_symbols", lambda: None)                              # the synthetic universe, not the real configured list
    ex = {s: pd.DataFrame({"open": [0.0], "high": [0.0], "low": [0.0], "close": [0.0], "qty": [0.0]}, index=["X"]) for s in SESS}
    monkeypatch.setattr(HG, "exchange_day", lambda s: ex.get(s))
    exd = {s: set() for s in SESS}
    monkeypatch.setattr(HG, "ex_dates", lambda s: exd.get(s, set()))
    prev = res / "history-max"
    put(prev, "^NSEI.csv.gz", series(SESS[:-1]))
    for i in range(10):
        put(prev, f"S{i}.NS.csv.gz", series(SESS[:-1]))
    (prev / "manifest.ndjson").write_text('{"symbol": "S0.NS"}\n')
    (prev / "price-basis-corrections.json").write_text("[]")
    return res, ex, exd


def staged_fetch(files: dict):
    def f(d: Path):
        for n, df in files.items():
            put(d, n, df)
        (d / "manifest.ndjson").write_text('{"symbol": "fresh"}\n')
    return f


def good_fetch(extra_provisional=True):
    dates = SESS + (["2026-12-02"] if extra_provisional else [])
    return {"^NSEI.csv.gz": series(dates), **{f"S{i}.NS.csv.gz": series(dates) for i in range(10)}}


def test_a_qualified_generation_is_published_atomically_and_provisional_bars_are_dropped(root):
    res, _, _ = root
    out = HG.refresh(E, fetch=staged_fetch(good_fetch()), cal=CAL)
    assert out["status"] == "PUBLISHED" and (res / "history-max").is_symlink()
    g = (res / "history-max").resolve()
    df = HG.read_series(g / "S3.NS.csv.gz")
    assert df.index.max() == E and "2026-12-02" not in df.index
    assert (g / "price-basis-corrections.json").exists() and "fresh" in (g / "manifest.ndjson").read_text()
    legacy = [p for p in (res / "history-generations").iterdir() if p.name.startswith("legacy-")]
    assert legacy and HG.read_series(legacy[0] / "S3.NS.csv.gz").index.max() == SESS[-2]          # the previous store is kept intact
    rec = json.loads((g / "GENERATION.json").read_text())
    assert rec["qualified"] and rec["benchmark_at_expected"] and rec["files"]["S3.NS.csv.gz"]


def test_a_benchmark_without_a_close_on_the_expected_session_keeps_the_last_good_generation(root):
    res, _, _ = root
    files = good_fetch()
    files["^NSEI.csv.gz"] = series(SESS, nan_at=(E,))
    HG.adopt()
    before = (res / "history-max").resolve()
    out = HG.refresh(E, fetch=staged_fetch(files), cal=CAL)
    assert out["status"] == "KEPT_PREVIOUS" and "benchmark" in out["reason"] and (res / "history-max").resolve() == before


def test_coverage_below_the_threshold_is_not_published(root):
    res, _, _ = root
    files = good_fetch()
    for i in range(3):
        files[f"S{i}.NS.csv.gz"] = series(SESS[:-1])                                       # 3 of 10 behind, no exchange row to fill
    out = HG.refresh(E, fetch=staged_fetch(files), cal=CAL)
    assert out["status"] == "KEPT_PREVIOUS" and out["at_expected"] == 7


def test_an_omitted_session_is_filled_from_the_exchange_only_when_equivalent_and_without_an_ex_date(root):
    res, ex, exd = root
    files = good_fetch(extra_provisional=False)
    gap = [s for s in SESS if s != "2026-11-30"]
    for i in (0, 1, 2):
        files[f"S{i}.NS.csv.gz"] = series(gap)                                              # the provider omits 30 Nov for S0-S2
    prev_close = float(series(gap).loc["2026-11-27", "Close"])
    ex["2026-11-27"] = pd.DataFrame({"open": [prev_close] * 3, "high": [prev_close] * 3, "low": [prev_close] * 3, "close": [prev_close, prev_close, prev_close * 1.01], "qty": [5.0] * 3}, index=["S0", "S1", "S2"])
    ex["2026-11-30"] = pd.DataFrame({"open": [50.0] * 3, "high": [51.0] * 3, "low": [49.0] * 3, "close": [50.5] * 3, "qty": [7.0] * 3}, index=["S0", "S1", "S2"])
    exd["2026-11-30"] = {"S1"}                                                              # S1 has an ex-date on 30 Nov: never filled
    rep, chosen = HG.qualify_and_build(HG.stage(staged_fetch(files)), None, E, CAL)
    filled = {f["symbol"] for f in rep["fills"]}
    assert filled == {"S0"}                                                                 # S1 ex-date; S2 provider/exchange close differ on 27 Nov
    s0 = chosen["S0.NS.csv.gz"]
    assert float(s0.loc["2026-11-30", "Close"]) == 50.5 and abs(float(s0.loc["2026-11-30", "Adj Close"]) - 50.5 * 0.9) < 1e-9
    assert "2026-11-30" not in chosen["S1.NS.csv.gz"].index and "2026-11-30" in rep["symbols"]["S1.NS"]["interior_missing_recent_sessions"]


def test_a_worse_fresh_series_never_replaces_a_better_previous_one(root):
    res, _, _ = root
    files = good_fetch()
    files["S5.NS.csv.gz"] = series(SESS[:3])                                                # the provider returned a truncated history for S5
    HG.adopt()
    rep, chosen = HG.qualify_and_build(HG.stage(staged_fetch(files)), (res / "history-max").resolve(), E, CAL)
    assert rep["symbols"]["S5.NS"]["decision"] == "STALE_KEPT" and chosen["S5.NS.csv.gz"].index.max() == SESS[-2]


def test_duplicate_dates_and_rows_without_volume_are_handled(root):
    res, _, _ = root
    files = good_fetch()
    df = series(SESS)
    files["S6.NS.csv.gz"] = pd.concat([df, df.iloc[[-1]]])
    v = series(SESS)
    v.loc[E, "Volume"] = np.nan
    files["S7.NS.csv.gz"] = v
    rep, chosen = HG.qualify_and_build(HG.stage(staged_fetch(files)), None, E, CAL)
    assert rep["symbols"]["S6.NS"]["duplicate_dates"] == 1 and not chosen["S6.NS.csv.gz"].index.duplicated().any()
    assert rep["symbols"]["S7.NS"]["final_last_valid"] == SESS[-2]                          # a bar without a volume is not a valid observation


def test_an_interrupted_publication_leaves_the_published_generation_in_place(root, monkeypatch):
    res, _, _ = root
    HG.adopt()
    before = (res / "history-max").resolve()
    calls = {"n": 0}
    real = HG.write_series

    def crash(df, p):
        calls["n"] += 1
        if calls["n"] == 5:
            raise OSError("disk full")
        real(df, p)
    monkeypatch.setattr(HG, "write_series", crash)
    with pytest.raises(OSError):
        HG.refresh(E, fetch=staged_fetch(good_fetch()), cal=CAL)
    assert (res / "history-max").resolve() == before and HG.read_series(before / "S3.NS.csv.gz").index.max() == SESS[-2]
    monkeypatch.setattr(HG, "write_series", real)
    out = HG.refresh(E, fetch=staged_fetch(good_fetch()), cal=CAL)                         # the next run publishes normally over the leftover .tmp
    assert out["status"] == "PUBLISHED"


def test_adopt_turns_the_directory_into_a_symlink_without_changing_a_byte(root):
    res, _, _ = root
    b = (res / "history-max" / "S1.NS.csv.gz").read_bytes()
    out = HG.adopt()
    assert (res / "history-max").is_symlink() and (res / "history-max" / "S1.NS.csv.gz").read_bytes() == b and out["qualified"] is False
    assert HG.adopt()["adopted"] is False


def test_last_bar_ignores_a_row_without_a_close(tmp_path):
    import refresh_all as RA
    put(tmp_path, "^NSEI.csv.gz", series(SESS, nan_at=(E,)))
    assert RA.last_bar(tmp_path) == dt.date(2026, 11, 30)


def test_a_fetch_that_stopped_early_cannot_qualify_on_the_fetched_subset_alone(root):
    """2 Dec 2026 incident: a fetch stopped after 178 of 502 series and the generation qualified on the 176 fetched equities; every equity the generation
    would hold counts in the denominator."""
    res, _, _ = root
    partial = {"^NSEI.csv.gz": series(SESS), "S0.NS.csv.gz": series(SESS), "S1.NS.csv.gz": series(SESS)}     # 2 of 10 equities fetched, both complete
    out = HG.refresh(E, fetch=staged_fetch(partial), cal=CAL)
    assert out["status"] == "KEPT_PREVIOUS" and out["universe"] == 10 and out["at_expected"] == 2 and out["fetched_equities"] == 2


def test_a_series_complete_at_the_tail_but_missing_history_never_replaces_the_held_one(root):
    """review M2: a fresh series with only the last 30 rows (all at E) must not replace 2,500 held rows."""
    res, _, _ = root
    long = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end="2026-11-30", periods=600)]
    prev = res / "history-max"
    for i in range(10):
        put(prev, f"S{i}.NS.csv.gz", series(long))
    files = {"^NSEI.csv.gz": series(SESS), **{f"S{i}.NS.csv.gz": series(SESS) for i in range(10)}}     # 7 recent sessions only
    out = HG.refresh(E, fetch=staged_fetch(files), cal=CAL)
    assert out["status"] == "KEPT_PREVIOUS" and out["at_expected"] == 0
    assert not any(p.is_dir() and not p.name == "rejected" for p in (res / "history-staging").iterdir())        # the rejected staging is removed, its report kept
    assert list((res / "history-staging" / "rejected").glob("*.json"))


def test_history_backfill_refuses_to_write_into_a_published_generation(root, monkeypatch):
    import history_backfill as HB
    res, _, _ = root
    HG.adopt()
    monkeypatch.setattr(HB, "BASE", res)
    monkeypatch.setattr(sys, "argv", ["history_backfill.py", "--mode", "backfill", "--out", str(res / "history-max")])
    monkeypatch.setattr(HB, "universe", lambda: [])
    with pytest.raises(SystemExit, match="published history generation"):
        HB.main()


def test_the_refresh_history_step_does_not_trust_an_unqualified_generation(root, monkeypatch):
    import refresh_all as RA
    res, _, _ = root
    HG.adopt()
    put(res / "history-max", "^NSEI.csv.gz", series(SESS))
    g = res / "history-max" / "GENERATION.json"
    g.write_text(json.dumps({"expected_session": "2026-12-01", "qualified": False}))           # the right session, but NOT qualified
    monkeypatch.setattr(RA, "HIST", res / "history-max")
    monkeypatch.setattr(RA, "expected_session", lambda now=None: dt.date(2026, 12, 1))
    seen = {}
    monkeypatch.setattr(HG, "refresh", lambda exp=None, **k: seen.setdefault("called", exp) and {"status": "KEPT_PREVIOUS", "reason": "test"})
    r = RA.step_history(force=False)
    assert seen.get("called") == "2026-12-01" and r.status == "STALE"


def test_a_real_fetch_is_refused_inside_tests(root):
    with pytest.raises(RuntimeError, match="REAL provider fetch"):
        HG.stage()


def test_iso_dated_corporate_actions_are_seen_by_the_generation_guard(tmp_path, monkeypatch):
    """data-integrity review: Bc EX_DT switched to ISO on 13 Oct 2025; a dd/mm/yyyy-only parser silently saw no later corporate action. A real file, no mock
    of the parsing. (The registered RANGE_IV_v1 scorer has the same defect; its fix needs the owner's amendment and is not made here.)"""
    import exdate
    pr = tmp_path / "nse-pr"
    pr.mkdir()
    (pr / "2026-11-28-bc.csv").write_text("SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
                                           "EQ,ABC,ABC LTD,2026-12-01,,,2026-12-01,,,FVSPLT FRM RS 10 TO RS 2\n"
                                           "EQ,XYZ,XYZ LTD,02/12/2026,,,01/12/2026,,,BONUS 1:1\n")
    monkeypatch.setattr(HG, "RES", tmp_path)
    assert HG.ex_dates("2026-12-01") == {"ABC", "XYZ"}
    assert exdate.parse_ex_date("2026-12-01") == exdate.parse_ex_date("01/12/2026") == exdate.parse_ex_date("01-Dec-2026") == exdate.parse_ex_date("01-12-2026") == "2026-12-01"
    assert exdate.parse_ex_date("29-04-2016") == "2016-04-29"
    with pytest.raises(ValueError):
        exdate.parse_ex_date("tomorrow")
