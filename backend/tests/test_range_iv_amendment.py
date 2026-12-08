"""RANGE_IV_v1 amendment 1 (corporate-action scoring integrity, 8 Dec 2026): acceptance fixtures.

The EXPECTED column of every case is computed by hand here (an independent oracle table: old face value / new face value for a split, (a + b) / b for a
bonus a:b, 1 for a cash dividend or a non-equity bonus, UNRESOLVED for an entitlement, a consolidation, a source disagreement, an unreadable share-change
text or an undated share change in the window); it never calls the parser under test. The real-data oracle (exchange PREVCLOSE re-basing over every held
event up to 2026-11-24) is tools/personal/payoff_oracle.py."""
from __future__ import annotations

import datetime as dt
import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))

HEADER = "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"


@pytest.fixture()
def rv(tmp_path, monkeypatch):
    import range_iv_shadow as RV
    RV = importlib.reload(RV)
    (tmp_path / "nse-pr").mkdir()
    monkeypatch.setattr(RV, "RES", tmp_path)
    monkeypatch.setattr(RV, "OUT", tmp_path / "range-iv-shadow")
    RV._BC_CACHE.clear()
    yield RV
    RV._BC_CACHE.clear()


def bc(tmp: Path, day: str, rows: list[tuple[str, str, str, str]]) -> None:
    """rows: (symbol, record_dt, ex_dt, purpose)"""
    with open(tmp / "nse-pr" / f"{day}-bc.csv", "w") as fh:
        fh.write(HEADER)
        for s, rd, ex, p in rows:
            fh.write(f"EQ,{s},X LTD,{rd},,,{ex},,,{p}\n")


ENTRY, EXIT = "2026-02-02", "2026-03-02"

# (case, file rows, expected multiplier or "UNRESOLVED", registered v1 handled it correctly?)
CASES = [
    ("split dd/mm/yyyy", [("A", "", "10/02/2026", "FVSPLT FRM RS 10 TO RS 2")], 5.0, True),
    ("split ISO", [("A", "", "2026-02-10", "FVSPLT FRM RS 10 TO RS 2")], 5.0, False),
    ("split dd-Mon-yyyy", [("A", "", "10-Feb-2026", "FVSPLT FRM RS 10 TO RE 1")], 10.0, False),
    ("split dd-mm-yyyy", [("A", "", "10-02-2026", "FVSPLT FRM RS 5 TO RE 1")], 5.0, False),
    ("split 'FV SPLT FRM'", [("A", "", "2026-02-10", "FV SPLT FRM RS 10 TO RE 1")], 10.0, False),
    ("split 'FV SPLIT RS.10 TO RS.2'", [("A", "", "10/02/2026", "FV SPLIT RS.10 TO RS.2")], 5.0, False),
    ("split '...TO 2' (no RS)", [("A", "", "10/02/2026", "FV SPLT FRM RS 10 TO 2")], 5.0, False),
    ("bonus 1:1", [("A", "", "10/02/2026", "BONUS 1:1")], 2.0, True),
    ("bonus 3 : 2", [("A", "", "10/02/2026", "BONUS 3 : 2")], 2.5, True),
    ("bonus ISO", [("A", "", "2026-02-10", "BONUS 1:4")], 1.25, False),
    ("combined bonus + split one text", [("A", "", "10/02/2026", "BON1:1/FVSPLTFRMRS5TORS2")], 5.0, False),
    ("combined BONUS then FVSPLT", [("A", "", "10/02/2026", "BONUS 1:1/FVSPLT FRM RS 10 TO RS 5")], 4.0, False),
    ("two actions in window", [("A", "", "05/02/2026", "BONUS 1:1"), ("A", "", "2026-02-20", "FV SPLT FRM RS 10 TO RS 5")], 4.0, False),
    ("same bonus listed twice, different text", [("A", "", "10/02/2026", "BONUS 1:1/DIV-RS 30 PR SH"), ("A", "", "10/02/2026", "BONUS 1:1")], 2.0, False),
    ("same split re-listed in later file (ISO)", [("A", "", "10/02/2026", "FVSPLT FRM RS 10 TO RS 2")], 5.0, True),
    ("ex on entry session (excluded)", [("A", "", "02/02/2026", "BONUS 1:1")], 1.0, True),
    ("ex on exit session (included)", [("A", "", "2026-03-02", "BONUS 1:1")], 2.0, False),
    ("ex the session after exit (excluded)", [("A", "", "2026-03-03", "BONUS 1:1")], 1.0, True),
    ("ex before entry (excluded)", [("A", "", "2026-01-30", "BONUS 1:1")], 1.0, True),
    ("cash dividend only", [("A", "", "2026-02-10", "INTERIM DIVIDEND - RS 5 PER SHARE")], 1.0, True),
    ("non-equity bonus (NCRPS)", [("A", "", "2026-02-10", "SCH AGMT-BONUS NCRPS 1:1")], 1.0, True),
    ("rights (entitlement)", [("A", "", "2026-02-10", "RIGHTS 1:5 @ PRM RS 10/-")], "UNRESOLVED", False),
    ("demerger ISO (entitlement)", [("A", "", "2026-02-10", "DEMERGER")], "UNRESOLVED", False),
    ("consolidation", [("A", "", "2026-02-10", "CONSOLIDATION RE1 TO RS10")], "UNRESOLVED", False),
    ("capital reduction", [("A", "", "2026-02-10", "CAPITAL REDUCTION")], "UNRESOLVED", False),
    ("unreadable split text", [("A", "", "2026-02-10", "FV SPLT FRM RS 10 TO")], "UNRESOLVED", False),
    ("conflicting bonus ratios same ex", [("A", "", "10/02/2026", "BONUS 1:1"), ("A", "", "10/02/2026", "BONUS 1:10")], "UNRESOLVED", False),
    ("revised ex-date, both in window", [("A", "", "10/02/2026", "BONUS 1:1"), ("A", "", "2026-02-17", "BONUS 1:1")], "UNRESOLVED", False),
    ("undated bonus, record date in window", [("A", "12/02/2026", "", "BONUS 1:1")], "UNRESOLVED", False),
    ("undated bonus confirmed by a dated row", [("A", "12/02/2026", "", "BONUS 1:1"), ("A", "", "2026-02-12", "BONUS 1:1")], 2.0, False),
    ("undated bonus, record date outside", [("A", "12/04/2026", "", "BONUS 1:1")], 1.0, True),
    ("malformed ex-date, non share change", [("A", "", "31/02/2026", "DIVIDEND")], 1.0, True),
    ("other symbol's split", [("B", "", "2026-02-10", "FVSPLT FRM RS 10 TO RS 2")], 1.0, True),
    ("'BONUS- 1:2' (hyphen)", [("A", "", "10/02/2026", "BONUS- 1:2")], 1.5, False),
    ("bare '.../BONUS' without a ratio", [("A", "", "10/02/2026", "AGM/DIV-RS 29.50/BONUS")], "UNRESOLVED", False),
    ("'BONUS 1:1/FV SPL 10 TO 2'", [("A", "", "10/02/2026", "BONUS 1:1/FV SPL 10 TO 2")], 10.0, False),
    ("'BONUS1:1/FV SPL-RS10TORS5'", [("A", "", "10/02/2026", "BONUS1:1/FV SPL-RS10TORS5")], 4.0, False),
    ("'BONUS 2:1/FVS RS.5TORE.1'", [("A", "", "10/02/2026", "BONUS 2:1/FVS RS.5TORE.1")], 15.0, False),
    ("special dividend is not a split", [("A", "", "10/02/2026", "AGM/SPL DIV-RS 2.50")], 1.0, True),
]


CASES += [   # amendment 2 (independent payoff review, 8 Dec 2026); a 5th element is the Bc file date of that row
    ("revised: stale ex in window, latest file says entry (HAL)", [("A", "", "2026-02-10", "FV SPLT FRM RS 10 TO RS 5", "2026-01-20"),
                                                                    ("A", "", "2026-02-02", "FV SPLT FRM RS 10 TO RS 5", "2026-01-28")], 1.0, False),
    ("postponed: stale ex in window, latest file moves it after exit", [("A", "", "2026-02-20", "BONUS 3:7", "2026-02-04"),
                                                                        ("A", "", "2026-03-06", "BONUS 3:7", "2026-02-12")], 1.0, False),
    ("true ex = exit, stale listing after exit", [("A", "", "2026-03-04", "BONUS 1:1", "2026-02-04"), ("A", "", "2026-03-02", "BONUS 1:1", "2026-02-20")], 2.0, False),
    ("rights spelled RGHTS", [("A", "", "2026-02-10", "RGHTS 1:5 @ PRM RS 10")], "UNRESOLVED", False),
    ("rights spelled RIGTS", [("A", "", "2026-02-10", "RIGTS 2:7 @ PRM RS 40/")], "UNRESOLVED", False),
    ("'SUB DIV FRM RS 10 TO RS 2'", [("A", "", "2026-02-10", "SUB DIV FRM RS 10 TO RS 2")], 5.0, False),
    ("'STK SPT10 TO1'", [("A", "", "2026-02-10", "STK SPT10 TO1")], 10.0, False),
    ("'CNSLDATNRE1 TO RS10'", [("A", "", "2026-02-10", "CNSLDATNRE1 TO RS10")], "UNRESOLVED", False),
    ("'DE-MERGER'", [("A", "", "2026-02-10", "DE-MERGER")], "UNRESOLVED", False),
    ("partly paid call", [("A", "", "2026-02-10", "FIRST CL RS 5 PR SH")], "UNRESOLVED", False),
    ("unknown action text fails closed", [("A", "", "2026-02-10", "CHANGE IN ATTRIBUTE")], "UNRESOLVED", False),
    ("misspelled meeting is benign", [("A", "", "2026-02-10", "ANNUAL GENERAL MEEING")], 1.0, True),
    ("special dividend 'SPDV RS 5'", [("A", "", "2026-02-10", "SPDV RS 5")], 1.0, True),
    ("undated demerger with record date in window", [("A", "12/02/2026", "", "DEMERGER")], "UNRESOLVED", False),
]


@pytest.mark.parametrize("name,rows,expected,v1_ok", CASES, ids=[c[0] for c in CASES])
def test_amended_scorer_matches_the_hand_oracle(rv, tmp_path, name, rows, expected, v1_ok):
    by_file = {}
    for r in rows:
        by_file.setdefault(r[4] if len(r) > 4 else "2026-02-04", []).append(r[:4])
    if name == "same split re-listed in later file (ISO)":
        by_file["2026-02-06"] = [("A", "", "2026-02-10", "FVSPLT FRM RS 10 TO RS 2")]
    for day, rs in by_file.items():
        bc(tmp_path, day, rs)
    m, unres = rv.share_effect_a1("A", ENTRY, EXIT)
    if expected == "UNRESOLVED":
        assert unres, name
    else:
        assert not unres and m == pytest.approx(expected), (name, m, unres)
    if v1_ok:                                        # unchanged valid cases reproduce the registered implementation exactly
        m1, u1 = rv.share_effect_v1("A", ENTRY, EXIT)
        assert (m1, u1) == (m, unres), (name, (m1, u1), (m, unres))


def test_the_registered_implementation_misses_iso_and_double_counts(rv, tmp_path):
    """the defects the amendment corrects, shown on the registered code itself (so the fixtures above are not vacuous)."""
    bc(tmp_path, "2026-02-04", [("A", "", "2026-02-10", "FVSPLT FRM RS 10 TO RS 2")])
    assert rv.share_effect_v1("A", ENTRY, EXIT) == (1.0, False)                     # D1: ISO ex-date silently skipped
    rv._BC_CACHE.clear()
    (tmp_path / "nse-pr" / "2026-02-04-bc.csv").unlink()
    bc(tmp_path, "2026-02-04", [("A", "", "10/02/2026", "BONUS 1:1/DIV-RS 30 PR SH"), ("A", "", "10/02/2026", "BONUS 1:1")])
    assert rv.share_effect_v1("A", ENTRY, EXIT)[0] == 4.0                           # D4: one bonus counted twice
    assert rv.share_effect_a1("A", ENTRY, EXIT) == (2.0, False)


def test_files_after_the_exit_are_not_read(rv, tmp_path):
    bc(tmp_path, "2026-03-05", [("A", "", "2026-02-10", "BONUS 1:1")])          # a file dated after the exit session (as registered: not read)
    assert rv.share_effect_a1("A", ENTRY, EXIT) == (1.0, False)


def test_an_unreadable_bc_file_inside_the_window_is_unresolved(rv, tmp_path):
    (tmp_path / "nse-pr" / "2026-02-10-bc.csv").write_bytes(b"\x00\x01garbage-without-columns")
    assert rv.share_effect_a1("A", ENTRY, EXIT)[1] is True


def test_scoring_is_blocked_without_a_verified_amendment(rv, tmp_path, monkeypatch):
    monkeypatch.setattr(rv, "AMEND2", tmp_path / "missing2.json")
    with pytest.raises(SystemExit, match="BLOCKED"):
        rv.share_effect("A", ENTRY, EXIT)
    monkeypatch.setattr(rv, "AMEND", tmp_path / "missing.json")
    with pytest.raises(SystemExit, match="BLOCKED"):
        rv.share_effect("A", ENTRY, EXIT)
    bad = tmp_path / "amend.json"
    bad.write_text('{"parent_sha256": "x", "sha256": "y"}')
    monkeypatch.setattr(rv, "AMEND", bad)
    with pytest.raises(SystemExit, match="does not verify"):
        rv.share_effect("A", ENTRY, EXIT)


def test_the_recorded_amendment_chain_verifies_and_links_to_the_registration(rv):
    import json as _j
    a1, a2 = _j.loads(rv.AMEND.read_text()), _j.loads(rv.AMEND2.read_text())
    a3 = rv.amendment()
    assert a1["parent_sha256"] == rv.registration()["sha256"] and a2["parent_sha256"] == a1["sha256"] and a3["parent_sha256"] == a2["sha256"]
    assert a3["candidate_version"] == "RANGE_IV_v1" and a3["amendment"] == 3


def test_unquoted_commas_in_purpose_are_folded_back_not_dropped(rv, tmp_path):
    """amendment 3: the 4 historical files with unquoted commas in PURPOSE are read in full (the comma text is folded into PURPOSE)."""
    (tmp_path / "nse-pr" / "2026-02-10-bc.csv").write_text(HEADER + "EQ,A,X LTD,,,,10/02/2026,,,BONUS 1:1, AGM\nEQ,B,Y LTD,,,,10/02/2026,,,DIV RS 1\n")
    assert rv.share_effect_a1("A", ENTRY, EXIT) == (2.0, False)


def test_a_file_with_a_short_row_is_unresolved_inside_its_window(rv, tmp_path):
    (tmp_path / "nse-pr" / "2026-02-10-bc.csv").write_text(HEADER + "EQ,A,X LTD,,,,10/02/2026,,,DIVIDEND RS 2\nEQ,B,Y LTD\n")
    assert rv.share_effect_a1("A", ENTRY, EXIT)[1] is True
    assert rv.share_effect_a1("A", "2026-03-02", "2026-03-30") == (1.0, False)


@pytest.mark.parametrize("text", ["SUBDIVISION", "SUB DIVISION OF SHARES", "SUBDIV OF EQUITY SHARES", "DISTRIBUTION OF SHARES OF XYZ", "INTEGRATION",
                                  "INTERNAL RESTRUCTURING", "DIVESTMENT", "DIVISION OF CAPITAL"])
def test_share_change_words_inside_benign_looking_text_fail_closed(rv, text):
    assert rv.purpose_components(text)[1] is True


def test_the_scorer_section_is_the_one_recorded_in_the_amendment_chain(rv):
    """provenance (payoff delta review): an edit to the scorer section without a new amendment blocks scoring."""
    assert rv.amendment()["scorer_section_sha256"] == rv.scorer_sha256()


def test_a_session_without_a_bc_file_does_not_block_scoring_forever(rv, tmp_path, monkeypatch):
    import pandas as pd
    monkeypatch.setattr(rv, "cm_frame", lambda d: pd.DataFrame({"open": [100.0], "close": [110.0]}, index=["A"]))
    monkeypatch.setattr(rv, "share_effect", lambda s, e, x: (1.0, False))
    monkeypatch.setattr(rv, "amendment", lambda: {"sha256": "x"})
    cal_ = _cal({2026}, [])
    rec = {"origin": "2026-02-02", "symbol": "A", "entry_session": "2026-02-03", "exit_session": "2026-03-02"}
    held = {"2026-02-03", "2026-03-02"}
    assert rv.score_outcome(rec, held, {"2026-02-27"}, cal_) is None                       # nothing at or after the exit yet
    o = rv.score_outcome(rec, held, {"2026-03-03"}, cal_)                                   # the exit session itself had no Bc file; a later one exists
    assert o["state"] == "SCORED" and o["amendment_sha256"] == "x" and "scored_utc" in o


def test_non_finite_or_zero_prices_are_unresolved_not_scored(rv, monkeypatch):
    import pandas as pd
    monkeypatch.setattr(rv, "cm_frame", lambda d: pd.DataFrame({"open": [0.0], "close": [float("nan")]}, index=["A"]))
    monkeypatch.setattr(rv, "amendment", lambda: {"sha256": "x"})
    rec = {"origin": "2026-02-02", "symbol": "A", "entry_session": "2026-02-03", "exit_session": "2026-03-02"}
    o = rv.score_outcome(rec, {"2026-02-03", "2026-03-02"}, {"2026-03-02"}, _cal({2026}, []))
    assert o["state"] == "UNRESOLVED_NO_BAR" and o["y"] is None


def _cal(years, holidays=()):
    from app.forecast import tradingcal as TC
    return TC.Calendar(frozenset(dt.date.fromisoformat(h) for h in holidays), frozenset(years))


def test_score_window_waits_for_the_exchange_calendar_and_recomputes_sessions(rv):
    planned = ("2026-12-07", "2027-01-04")                                         # 4 Dec 2026 origin, planned with the weekday rule for 2027
    assert rv.score_window("2026-12-04", *planned, calendar=_cal({2026}, ["2026-12-25"])) == {"status": "WAIT_CALENDAR"}
    w = rv.score_window("2026-12-04", *planned, calendar=_cal({2026, 2027}, ["2026-12-25"]))
    assert w == {"status": "OK", "entry": "2026-12-07", "exit": "2027-01-04", "recomputed": False}
    w = rv.score_window("2026-12-04", *planned, calendar=_cal({2026, 2027}, ["2026-12-25", "2027-01-01"]))
    assert w["exit"] == "2027-01-05" and w["recomputed"] is True                   # an unlisted 2027 holiday: the registered 20th session wins


def test_dependents_score_through_the_shared_amended_scorer():
    for fn in ("stack_fwd.py", "stack_fwd_v2.py", "rev_fwd.py"):
        src = (ROOT / "tools/personal" / fn).read_text()
        assert "RV.score_outcome(" in src and "RV.share_effect(" not in src, fn
