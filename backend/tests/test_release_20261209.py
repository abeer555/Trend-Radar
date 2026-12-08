"""Release of 9 Dec 2026: the announcement legacy-view rule (ann_legacy_view.py), the forecast-time population module (stack_population.py) and the
independent eligibility reference (eligibility_reference_20261209.py). Disposable roots only; nothing live is read or written."""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import sys
import types
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))


def _rec(sym, sid, when, text="x"):
    return {"symbol": sym, "seq_id": sid, "an_dt": when, "exchdisstime": when, "desc": "General Updates", "attchmntText": text}


@pytest.fixture()
def view(tmp_path, monkeypatch):
    import ann_legacy_view as AV
    from app.forecast import announce_store as ST
    v, orig = tmp_path / "nse-announcements", tmp_path / "orig"
    v.mkdir()
    (v / "AAA.json.gz").write_bytes(gzip.compress(json.dumps([_rec("AAA", "1", "10-Nov-2026 10:00:00"), _rec("AAA", "2", "18-Nov-2026 11:00:00")]).encode()))
    (v / "BBB.json.gz").write_bytes(gzip.compress(json.dumps([_rec("BBB", "7", "01-Nov-2026 09:00:00")]).encode()))
    (v / "manifest.ndjson").write_text("\n".join(json.dumps({"symbol": s, "fetched_utc": "2026-11-19T14:00:00Z", "status": "ok"}) for s in ("AAA", "BBB")) + "\n")
    store = ST.Store(v)
    store.ingest([_rec("AAA", "1", "10-Nov-2026 10:00:00"), _rec("AAA", "2", "18-Nov-2026 11:00:00", "corrected text"),     # a correction of a captured record
                  _rec("AAA", "3", "25-Nov-2026 12:00:00"),                                                              # new after capture -> appended
                  _rec("AAA", "4", "19-Nov-2026 10:00:00"),                                                              # stamped before capture, missing -> late-surfaced
                  _rec("BBB", "8", "02-Dec-2026 16:00:00"), _rec("ZZZ", "1", "02-Dec-2026 16:00:00")], "2026-12-08T13:00:00Z", "test")
    store.set_watermark(dt.date(2026, 12, 8), "2026-12-08T13:00:00Z")
    monkeypatch.setattr(AV, "VIEW", v)
    monkeypatch.setattr(AV, "ORIG", orig)
    return AV, v, orig


def test_view_appends_only_records_published_after_capture_and_preserves_originals(view):
    AV, v, orig = view
    before = {f.name: f.read_bytes() for f in v.glob("*.json.gz")}
    assert AV.check() is not None                                          # never extended -> stale
    r = AV.materialize()
    assert r["totals"] == {"symbols": 2, "appended": 2, "late_surfaced_not_added": 1, "corrections_not_applied": 1, "symbols_with_new": 2}
    aaa = json.loads(gzip.decompress((v / "AAA.json.gz").read_bytes()))
    assert [x["seq_id"] for x in aaa] == ["1", "2", "3"] and aaa[1]["attchmntText"] == "x"     # captured vintage kept; correction not applied; late record not added
    assert not (v / "ZZZ.json.gz").exists()                                                    # no file for a symbol the view never held
    assert {f.name: f.read_bytes() for f in orig.glob("*.json.gz")} == before                  # byte copies of the originals, read-only
    assert all(not (f.stat().st_mode & 0o222) for f in orig.iterdir())
    assert AV.check() is None and AV.status()["state"] == "CURRENT"
    r2 = AV.materialize()                                                                       # idempotent: rebuilt from the preserved originals
    assert r2["totals"]["appended"] == 2 and json.loads(gzip.decompress((v / "AAA.json.gz").read_bytes())) == aaa


def test_view_is_stale_again_when_the_store_advances_and_tampered_originals_refuse(view):
    AV, v, orig = view
    from app.forecast import announce_store as ST
    AV.materialize()
    ST.Store(v).set_watermark(dt.date(2026, 12, 11), "2026-12-11T13:00:00Z")
    assert AV.check() is None                                              # a watermark move with no new record changes nothing the view must hold
    ST.Store(v).ingest([_rec("AAA", "5", "11-Dec-2026 10:00:00")], "2026-12-11T13:00:00Z", "fri")
    assert "ANNOUNCEMENT_VIEW_STALE" in AV.check()
    p = orig / "AAA.json.gz"
    p.chmod(0o644)
    p.write_bytes(b"tampered")
    with pytest.raises(SystemExit, match="preserved originals changed"):
        AV.materialize()


def test_population_selects_then_filters_without_refill_and_explains_every_exclusion():
    import stack_population as SP
    N, D = 6, 300
    close = np.ones((N, D))
    close[4, -1] = np.nan                                                   # no close at the origin: not in the registered population
    el = np.ones((N, D), bool)
    el[1, -1] = el[3, -1] = False
    c = {"row_of": np.arange(N), "bp": types.SimpleNamespace(close=close, dates=tuple(f"d{k}" for k in range(D))), "bf": {"eligible": el},
         "info": [{"symbols": [f"S{a}"]} for a in range(N)]}
    pop = SP.issued_population(c, D - 1, np.array([0, 1, 3, 4]))          # roster of 4 (names 2 and 5 are outside the top 250 here)
    assert pop["roster_with_close"] == [0, 1, 3] and pop["issued"] == [0] and sorted(pop["excluded"]) == ["1", "3"]
    assert 2 not in pop["issued"] and 5 not in pop["issued"]                # never refilled from outside the roster
    assert SP.check(None) is None and SP.check({"code": {"pinned": SP.pinned_code()}}) is None
    assert "POPULATION_CODE_CHANGED" in SP.check({"code": {"pinned": {**SP.pinned_code(), "stack_population": "0" * 64}}})
    assert "panelfeat" in SP.check({"code": {"pinned": {**SP.pinned_code(), "panelfeat": "0" * 64}}})


def _zip(rows: pd.DataFrame) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.csv", rows.to_csv(index=False))
    return b.getvalue()


def test_eligibility_reference_is_as_of_and_applies_each_predicate(tmp_path, monkeypatch):
    import eligibility_reference_20261209 as E
    dates = [d.isoformat() for d in pd.bdate_range("2025-01-01", periods=320).date]
    (tmp_path / "nse-bhavcopy").mkdir()
    px = {"OK": 100.0, "JMP": 100.0, "YNG": 50.0, "SPL": 200.0}
    for k, d in enumerate(dates):
        rows = []
        for s in px:
            if s == "YNG" and k < 100:
                continue                                                    # listed late: too few bars
            prev = px[s]
            if s == "JMP" and k == 250:
                px[s] *= 0.55                                               # an unexplained -45% day
            elif s == "SPL" and k == 200:
                px[s] /= 2.0                                                # a 2:1 split the exchange did not re-base; quantity doubles
            else:
                px[s] *= 1.001
            qty = 2e6 if (s == "SPL" and k >= 200) else 1e6
            rows.append({"SYMBOL": s, "SERIES": "EQ", "OPEN": px[s], "HIGH": px[s], "LOW": px[s], "CLOSE": px[s], "PREVCLOSE": prev, "TOTTRDQTY": qty})
        (tmp_path / "nse-bhavcopy" / f"{d}.zip").write_bytes(_zip(pd.DataFrame(rows)))
    monkeypatch.setattr(E, "RES", tmp_path)
    E.day.cache_clear()
    i = len(dates) - 1
    got = {s: E.evaluate([s], dates, i) for s in px}
    assert got["OK"]["eligible"] and got["SPL"]["eligible"] and got["SPL"]["split_signature_days"] == [dates[200]]
    assert got["JMP"]["reasons"] == ["MOVE_GT_35PCT_IN_WINDOW"] and got["YNG"]["reasons"][0].startswith("BARS_")
    # as of: poisoning every later file changes nothing at an earlier origin
    j = 280
    early = {s: E.evaluate([s], dates, j) for s in px}
    for d in dates[j + 1:]:
        (tmp_path / "nse-bhavcopy" / f"{d}.zip").write_bytes(_zip(pd.DataFrame([{"SYMBOL": s, "SERIES": "EQ", "OPEN": 1.0, "HIGH": 1.0, "LOW": 1.0, "CLOSE": 1.0,
                                                                                    "PREVCLOSE": 999.0, "TOTTRDQTY": 1.0} for s in px])))
    E.day.cache_clear()
    assert {s: E.evaluate([s], dates, j) for s in px} == early


def test_view_state_unreadable_or_files_changed_is_never_current_and_check_never_raises(view):
    AV, v, orig = view
    AV.materialize()
    assert AV.check() is None
    (v / AV.STATE).write_text("")                                                     # truncated state (killed write)
    assert AV.status()["state"] == "UNREADABLE" and "ANNOUNCEMENT_VIEW_STALE" in AV.check()
    AV.materialize()                                                                   # the bounded repair restores it
    assert AV.check() is None
    p = v / "AAA.json.gz"
    p.write_bytes(p.read_bytes()[:10])                                                 # truncated view file
    assert AV.status()["state"] == "VIEW_FILES_CHANGED"
    AV.materialize()
    assert AV.check() is None and json.loads(gzip.decompress(p.read_bytes()))[-1]["seq_id"] == "3"


def test_a_second_ingest_on_the_same_date_makes_the_view_stale(view):
    AV, v, orig = view
    from app.forecast import announce_store as ST
    AV.materialize()
    ST.Store(v).ingest([_rec("BBB", "9", "08-Dec-2026 18:00:00")], "2026-12-08T19:00:00Z", "same-day")   # watermark date unchanged
    assert AV.status()["state"] == "BEHIND_STORE"
    AV.materialize()
    assert AV.check() is None and [x["seq_id"] for x in json.loads(gzip.decompress((v / "BBB.json.gz").read_bytes()))] == ["7", "8", "9"]


def test_concurrent_materialize_never_publishes_an_empty_or_partial_file(view):
    """two processes extending the view at once (refresh hook + an emit's bounded attempt): the flock serialises them; no 0-byte file, no tmp left."""
    import multiprocessing as mp
    AV, v, orig = view
    ctx = mp.get_context("fork")
    ps = [ctx.Process(target=AV.materialize) for _ in range(4)]
    for p_ in ps:
        p_.start()
    for p_ in ps:
        p_.join(60)
    assert all(p_.exitcode == 0 for p_ in ps)
    assert all(f.stat().st_size > 0 for f in v.glob("*.json.gz")) and not [f for f in v.iterdir() if ".json.gz." in f.name]
    assert AV.check() is None


def test_refresh_hook_failure_keeps_the_sync_result_and_earnings(monkeypatch):
    import ann_legacy_view as AV
    import nse_announcements_sync as NS
    import refresh_all as RA
    monkeypatch.setattr(NS, "run", lambda: {"new": 3, "corrections": 0, "last_event_date": "2026-12-11", "to": "2026-12-11", "coverage_90d": 0.9})
    def boom(*a, **k):
        raise KeyError("corrupt state")
    monkeypatch.setattr(AV, "materialize", boom)
    r = RA.step_announcements()
    assert r.status == "OK" and "legacy-view FAILED KeyError" in r.version


def test_interrupted_preservation_restarts_cleanly(view, monkeypatch):
    AV, v, orig = view
    partial = orig.with_name(orig.name + ".partial")
    partial.mkdir()
    (partial / "AAA.json.gz").write_bytes(b"half")
    AV.materialize()
    assert not partial.exists() and (orig / "SHA256SUMS").exists() and AV.check() is None


@pytest.mark.parametrize("text,expected", [
    ("FV SPLT FRM RS 10 TO RS 2", [("SPLIT", 5.0)]),
    ("FVSPLT FRM RS 2 TO RE 1", [("SPLIT", 2.0)]),
    ("FV SPLIT RS.10 TO RS.2", [("SPLIT", 5.0)]),
    ("FACE VALUE SPLIT (SUB-DIVISION) - FROM RS 10/- PER SHARE TO RS 2/- PER SHARE", [("SPLIT", 5.0)]),
    ("BONUS 1:1", [("BONUS", 2.0)]),
    ("BONUS 4:1", [("BONUS", 5.0)]),
    ("BONUS 3:10", [("BONUS", 1.3)]),
    ("BON 1:2/SPLIT RS.10TORS.2", [("SPLIT", 5.0), ("BONUS", 1.5)]),
    ("BONUS 1:1/SPLIT RS10 TO 2", [("SPLIT", 5.0), ("BONUS", 2.0)]),          # DEEPAKNTR 2014 (review M, finding 4)
    ("BON 1:1/FV SPL 10 TO 2", [("SPLIT", 5.0), ("BONUS", 2.0)]),             # MINDACORP
    ("BONUS1:1/FV SPL-RS10TORS5", [("SPLIT", 2.0), ("BONUS", 2.0)]),          # TECHM 2015
    ("AGM/DIV-RS20/SPLDIV-RS10", []),                                          # a special dividend is never a split
    ("DIV-FIN RS.7+SPL RS.10", []),
    ("SPLDIV - RS 22.50 PER SH", []),
    ("RIGHTS 2:3 @ PRM RS 40/-", [("RIGHTS", None)]),
    ("DEMERGER", [("DEMERGER", None)]),
    ("CAPITAL REDUCTION", [("CAPITAL_REDUCTION", None)]),
])
def test_purpose_parser_reads_every_held_wording_and_never_a_partial_multiplier(text, expected):
    import price_reference_20261209 as P
    assert sorted(P.parse_purpose(text)) == sorted(expected)


def test_purpose_with_an_unparsable_share_leg_is_unresolved():
    import price_reference_20261209 as P
    assert P.parse_purpose("BONUS 1:1 / SPLIT OF FACE VALUE") == [("UNRESOLVED", None)]


def test_ex_dates_parse_each_format_explicitly_and_never_swap_an_iso_day_and_month(tmp_path, monkeypatch):
    import price_reference_20261209 as P
    (tmp_path / "nse-pr").mkdir()
    (tmp_path / "nse-pr" / "2025-12-04-bc.csv").write_text("SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
                                                            "EQ,CAMS,x,2025-12-05,,,2025-12-05,,,FV SPLT FRM RS 10 TO RS 2\n"
                                                            "EQ,OLDCO,x,,,,05/06/2015,,,BONUS 1:1\n"
                                                            "EQ,OLDER,x,,,,17-Mar-2022,,,BONUS 1:2\n")
    monkeypatch.setattr(P, "RES", tmp_path)
    ev = P.corporate_events().set_index("symbol")
    assert ev.loc["CAMS", "ex_date"] == "2025-12-05" and ev.loc["OLDCO", "ex_date"] == "2015-06-05" and ev.loc["OLDER", "ex_date"] == "2022-03-17"
