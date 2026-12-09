"""Continuation directive of 9 Dec 2026: the B2 price reconstruction (tools/personal/price_reference_b2_20261209.py). Synthetic mini-panels only:
no private store, no network. Covers review M's mandatory M-1 and advisories A1-A3 and A5 (build()'s confirmation, deduplication, chaining and
identity gating were previously covered only by real-data cases)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
P2 = pytest.importorskip("price_reference_b2_20261209")


# ---- parser -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("BON-1:25/SPLIT RS10TORS.5", {("SPLIT", 2.0), ("BONUS", 1.04)}),          # A2: the bonus leg B lost (KTIL 2016)
    ("BONUS 2:1/FVS RS.5TORE.1", {("SPLIT", 5.0), ("BONUS", 3.0)}),            # A1: RASOYPR 2013
    ("BONUS- 1:2", {("BONUS", 1.5)}),                                         # B silently returned no event
    ("BONUS ISSUE 1 : 1", {("BONUS", 2.0)}),
    ("BONUS 1.5:1", {("BONUS", 2.5)}),
    ("BONUS22:1/SPLT RS10TORE1", {("SPLIT", 10.0), ("BONUS", 23.0)}),
    ("BONUS1:1/FV SPL-RS10TORS5", {("SPLIT", 2.0), ("BONUS", 2.0)}),           # B's TECHM wording, unchanged
    ("BONUS 1:1/SPLIT RS10 TO 2", {("SPLIT", 5.0), ("BONUS", 2.0)}),           # B's DEEPAKNTR wording, unchanged
    ("FV SPLIT FROM RS10 TO RS", {("SPLIT_TRUNC", 10.0)}),                     # A1: KSCL 2014, ratio cut by the field width
    ("FV SPLT FRM RS 10/- TO RS", {("SPLIT_TRUNC", 10.0)}),                    # A1: CONCOR 2018
    ("SCH AGMT-BONUS NCRPS 4:1", {("NON_EQUITY_DISTRIBUTION", None)}),
    ("BON 1 DVR : 20 EQ SHARES", {("NON_EQUITY_DISTRIBUTION", None)}),
    ("AGM/DIV-RS3/BON DEB 1:1", {("NON_EQUITY_DISTRIBUTION", None)}),
    ("SPLDIV - RS 15 PER SH", set()),                                         # a special dividend is never a split
    ("AGM/DIV-RS 29.50/BONUS", {("UNRESOLVED", None)}),                        # no ratio: never a guessed multiplier
    ("RIGHTS 1:4 @ PREM RS 50", {("RIGHTS", None)}),
])
def test_b2_parser_reads_the_advisory_wordings_and_never_guesses(text, expected):
    got = {(k, None if v is None else round(v, 9)) for k, v in P2.parse_purpose_b2(text)}
    assert got == {(k, None if v is None else round(v, 9)) for k, v in expected}


# ---- ledger: publication vintage ----------------------------------------------------------------------------------------------------------------
def _vint(rows):
    v = pd.DataFrame(rows, columns=["symbol", "rec_raw", "ex_raw", "purpose", "first_seen", "last_seen", "n_files"])
    v["ex_date"] = v.ex_raw.map(P2._date)
    v["rec_date"] = v.rec_raw.map(P2._date)
    return v


def _status(led, purpose, ex):
    return led[(led.purpose == purpose) & (led.ex_date == ex)].status.iloc[0]


def test_ledger_supersedes_a_withdrawn_record_reissued_while_pending():
    # APTECHT 2023: listed 28 Jun-4 Jul for ex 6 Jul, withdrawn, re-issued 5 Jul for ex 14 Jul
    led = P2.ledger(_vint([("APT", "06/07/2023", "06/07/2023", "BONUS 2:5", "2023-06-28", "2023-07-04", 8),
                           ("APT", "14/07/2023", "14/07/2023", "BONUS 2:5", "2023-07-05", "2023-07-13", 14)]))
    assert _status(led, "BONUS 2:5", "2023-07-06") == "SUPERSEDED"
    assert _status(led, "BONUS 2:5", "2023-07-14") == "EFFECTIVE"


def test_ledger_keeps_two_genuine_events_with_identical_ratios():
    # the same 1:2 bonus seven years apart: both listed through their ex-dates, no re-issue relation
    led = P2.ledger(_vint([("NBC", "21/02/2017", "17/02/2017", "BONUS 1:2", "2017-02-01", "2017-02-17", 12),
                           ("NBC", "07/10/2024", "07/10/2024", "BONUS 1:2", "2024-09-30", "2024-10-07", 10)]))
    assert set(led.status) == {"EFFECTIVE"}


def test_ledger_a_record_withdrawn_without_a_replacement_stays_effective():
    # INFY-like: last published a few files before the ex-date (the forward list is irregular), no re-issue -> documented, effective
    led = P2.ledger(_vint([("INF", "03/12/2014", "02/12/2014", "BONUS 1:1", "2014-11-20", "2014-11-24", 3)]))
    assert set(led.status) == {"EFFECTIVE"}


def test_ledger_a_ratio_correction_retires_the_wrong_ratio():
    # GLOBE 2021: BONUS 1:2 corrected to 2:1 for the same ex-date; B would have applied both bonuses
    led = P2.ledger(_vint([("GLB", "30/07/2021", "29/07/2021", "BONUS1:2/FVSPLIT10TO2", "2021-07-14", "2021-07-19", 4),
                           ("GLB", "30/07/2021", "29/07/2021", "BONUS2:1/FVSPLIT10TO2", "2021-07-20", "2021-07-26", 4)]))
    assert _status(led, "BONUS1:2/FVSPLIT10TO2", "2021-07-29") == "SUPERSEDED"
    assert _status(led, "BONUS2:1/FVSPLIT10TO2", "2021-07-29") == "EFFECTIVE"


def test_ledger_never_drops_a_leg_through_a_partial_reissue():
    # a bonus+split record followed only by a bonus-only re-issue is NOT superseded (the split leg would be lost)
    led = P2.ledger(_vint([("SHR", "09/10/2020", "08/10/2020", "BON 2:1/FVSPLIT RS2TORE1", "2020-09-30", "2020-10-06", 4),
                           ("SHR", "09/10/2020", "08/10/2020", "BONUS 2:1", "2020-10-07", "2020-10-08", 2)]))
    assert _status(led, "BON 2:1/FVSPLIT RS2TORE1", "2020-10-08") == "EFFECTIVE"
    # with a separate split re-issue as well, the combined record is retired
    led = P2.ledger(_vint([("SHR", "09/10/2020", "08/10/2020", "BON 2:1/FVSPLIT RS2TORE1", "2020-09-30", "2020-10-06", 4),
                           ("SHR", "09/10/2020", "08/10/2020", "BONUS 2:1", "2020-10-07", "2020-10-08", 2),
                           ("SHR", "09/10/2020", "08/10/2020", "FVSPLT FRM RS 2 TO RE 1", "2020-10-07", "2020-10-08", 2)]))
    assert _status(led, "BON 2:1/FVSPLIT RS2TORE1", "2020-10-08") == "SUPERSEDED"


def test_ledger_concurrent_identical_records_are_ambiguous_not_applied_twice():
    led = P2.ledger(_vint([("KBC", "28/03/2025", "28/03/2025", "BONUS 1:1", "2025-03-25", "2025-03-26", 2),
                           ("KBC", "04/04/2025", "04/04/2025", "BONUS 1:1", "2025-04-03", "2025-04-04", 2)]))
    assert set(led.status) == {"AMBIGUOUS_CONCURRENT"} and led.cluster.nunique() == 1


# ---- the chain on a synthetic mini-panel -----------------------------------------------------------------------------------------------------------
DAYS = ["2023-07-03", "2023-07-04", "2023-07-05", "2023-07-06", "2023-07-07", "2023-07-08", "2023-07-10", "2023-07-11", "2023-07-12", "2023-07-13", "2023-07-14",
        "2023-07-17", "2023-07-18"]


def _series(close, qty=None, prevclose=None):
    cl = np.array(close, float)
    pv = np.r_[np.nan, cl[:-1]] if prevclose is None else np.array(prevclose, float)
    qt = np.full(len(cl), 1000.0) if qty is None else np.array(qty, float)
    held = np.where(np.isfinite(cl))[0]
    return held, cl, pv, qt


def _ev(sym, ex, kind, val, status="EFFECTIVE", cluster="", rid=None):
    return {"rid": rid or f"{sym}{ex}{kind}{val}", "symbol": sym, "ex_date": ex, "kind": kind, "value": val, "status": status, "cluster": cluster, "first_seen": "2023-06-01"}


def _rets(lvl, held):
    return [math.log(lvl[t] / lvl[p]) for p, t in zip(held[:-1], held[1:])]


def test_chain_small_bonus_duplicate_applied_once_on_the_real_ex_date():
    # bonus 2:5 (M 1.4): the price drops on 14 Jul (index 10); a superseded record for 6 Jul (index 3) must not add a phantom +log 1.4
    close = [100, 101, 100, 101, 100, 100.5, 101, 100, 101, 100, 72, 72.5, 72]
    held, cl, pv, qt = _series(close)
    sym = ["APT"] * len(DAYS)
    ev = [_ev("APT", "2023-07-06", "BONUS", 1.4, status="SUPERSEDED"), _ev("APT", "2023-07-14", "BONUS", 1.4)]
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, sym, ev)
    r = _rets(lvl, held)
    assert abs(r[2] - math.log(101 / 100)) < 1e-12                    # 5 -> 6 Jul: raw, no phantom
    assert abs(r[9] - (math.log(72 / 100) + math.log(1.4))) < 1e-12   # 13 -> 14 Jul: adjusted
    assert "SUPERSEDED_RECORD_NOT_APPLIED" in pairs[2]["flags"]


def test_chain_ambiguous_cluster_applies_once_on_the_interval_that_shows_the_move():
    close = [100, 100, 100, 100, 100, 100, 100, 50, 50, 50, 50, 50, 50]          # the move is on 11 Jul (index 7)
    held, cl, pv, qt = _series(close)
    sym = ["KBC"] * len(DAYS)
    ev = [_ev("KBC", "2023-07-06", "BONUS", 2.0, "AMBIGUOUS_CONCURRENT", "C1", "r1"), _ev("KBC", "2023-07-11", "BONUS", 2.0, "AMBIGUOUS_CONCURRENT", "C1", "r2")]
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, sym, ev)
    r = _rets(lvl, held)
    assert max(abs(x) for x in r) < 1e-12                               # once, where the price halves: a flat series
    assert sum(1 for p in pairs if p["applied"]) == 1


def test_chain_special_session_between_regular_observations_telescopes():
    # a special (weekend) session on 8 Jul is an economic session: the level path telescopes through it exactly
    close = [100, 101, 102, 103, 104, 110, 108, 107, 106, 105, 104, 103, 102]
    held, cl, pv, qt = _series(close)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert abs(lvl[6] / lvl[4] - 108 / 104) < 1e-12
    assert all(p["cls"] == "ORDINARY" for p in pairs)


def test_chain_event_of_another_symbol_never_applies_and_a_big_unconfirmed_split_is_not_applied():
    close = [100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100]
    held, cl, pv, qt = _series(close)
    sym = ["OWN"] * len(DAYS)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, sym, [_ev("OTHER", "2023-07-06", "SPLIT", 5.0)])
    assert np.allclose(lvl[held], 1.0)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, sym, [_ev("OWN", "2023-07-06", "SPLIT", 5.0)])
    assert np.allclose(lvl[held], 1.0) and pairs[2]["cls"] == "SHARE_CHANGE_BC_NOT_CONFIRMED_BY_PRICE"


def test_chain_genuine_large_decline_is_never_neutralised_without_a_share_signature():
    close = [100, 100, 100, 100, 45, 44, 44, 44, 44, 44, 44, 44, 44]             # -55% with ordinary volume: a real move
    held, cl, pv, qt = _series(close)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert abs(lvl[4] / lvl[3] - 0.45) < 1e-12 and pairs[3]["cls"] == "ORDINARY"


def test_chain_quantity_signature_neutralises_an_undocumented_split_and_a_quote_flip_is_labelled():
    close = [100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 50, 50, 50]
    qty = [1000] * 10 + [2000, 2000, 2000]
    held, cl, pv, qt = _series(close, qty)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert abs(lvl[10] / lvl[9] - 1.0) < 1e-12 and pairs[9]["cls"] == "SHARE_CHANGE_INFERRED_FROM_QUANTITY"
    close = [100] * 10 + [50, 100, 100]
    qty = [1000] * 10 + [2000, 1000, 1000]
    held, cl, pv, qt = _series(close, qty)
    _, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert pairs[9]["cls"] == pairs[10]["cls"] == "QUOTE_UNIT_FLIP"


def test_chain_truncated_split_ratio_from_the_raw_move_only_when_it_matches():
    close = [100] * 6 + [20.4, 20.5, 20.3, 20.4, 20.4, 20.4, 20.4]               # 10 -> 2 face value: M 5
    held, cl, pv, qt = _series(close)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [_ev("X", "2023-07-10", "SPLIT_TRUNC", 10.0)])
    assert abs(math.log(lvl[6] / lvl[5]) - math.log(20.4 * 5 / 100)) < 1e-12 and "SPLIT_RATIO_FROM_PRICE" in pairs[5]["flags"]
    close = [100] * 6 + [90] * 7                                                 # -10%: matches no face value -> unresolved, not applied
    held, cl, pv, qt = _series(close)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [_ev("X", "2023-07-10", "SPLIT_TRUNC", 10.0)])
    assert abs(lvl[6] / lvl[5] - 0.9) < 1e-12 and "SPLIT_TRUNC_UNRESOLVED" in pairs[5]["flags"]


def test_chain_two_actions_in_one_interval_multiply_and_a_duplicated_leg_counts_once():
    close = [100] * 6 + [10.1] * 7                                               # bonus 1:1 and split 10 -> 2 on one day: M 10
    held, cl, pv, qt = _series(close)
    ev = [_ev("X", "2023-07-10", "BONUS", 2.0, rid="b1"), _ev("X", "2023-07-10", "SPLIT", 5.0, rid="s1"), _ev("X", "2023-07-10", "SPLIT", 5.0, rid="s2")]
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), ev)
    assert abs(math.log(lvl[6] / lvl[5]) - math.log(10.1 * 10 / 100)) < 1e-12 and len(pairs[5]["applied"]) == 2


def test_chain_missing_sessions_never_assume_zero_price_evolution():
    close = [100, 101, np.nan, np.nan, 104, 105, 106, 107, 108, 109, 110, 111, 112]
    prev = [np.nan, 100, np.nan, np.nan, 103, 104, 105, 106, 107, 108, 109, 110, 111]     # PREVCLOSE 103 = the unheld 6 Jul close
    held, cl, pv, qt = _series(close, prevclose=prev)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert pairs[1]["cls"] == "GAP_TELESCOPED_RAW" and abs(lvl[4] / lvl[1] - 104 / 101) < 1e-12      # not 104/103: the unheld move is kept
    # a huge move across the gap is not telescoped blindly: the exchange basis is kept and flagged
    close = [100, 101, np.nan, np.nan, 30, 30, 30, 30, 30, 30, 30, 30, 30]
    prev = [np.nan, 100, np.nan, np.nan, 31, 30, 30, 30, 30, 30, 30, 30, 30]
    held, cl, pv, qt = _series(close, prevclose=prev)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), [])
    assert pairs[1]["cls"] == "BREAK_AFTER_MISSING_SESSIONS" and abs(lvl[4] / lvl[1] - 30 / 31) < 1e-12


# ---- review M2 delta: ADV-3, ADV-2, ADV-1 and the mandatory M2-1 --------------------------------------------------------------------------------------
def test_ledger_supersedes_a_combined_record_reissued_as_two_records_on_a_new_date():
    led = P2.ledger(_vint([("GLB", "30/07/2021", "29/07/2021", "BONUS1:2/FVSPLIT10TO2", "2021-07-14", "2021-07-19", 4),
                           ("GLB", "03/08/2021", "03/08/2021", "BONUS 2:1", "2021-07-27", "2021-08-03", 4),
                           ("GLB", "03/08/2021", "03/08/2021", "FVSPLT FRM RS 10 TO RS 2", "2021-07-27", "2021-08-03", 4)]))
    assert _status(led, "BONUS1:2/FVSPLIT10TO2", "2021-07-29") == "SUPERSEDED"
    assert set(led[led.ex_date == "2021-08-03"].status) == {"EFFECTIVE"}


def test_chain_small_multiplier_needs_the_opening_gap_when_the_close_does_not_confirm_it():
    # bonus 1:10 (M 1.1): the close moves -2% (not a confirmation); open gap 0 -> not applied; open gap -9.5% -> applied
    close = [100] * 6 + [98] * 7
    held, cl, pv, qt = _series(close)
    ev = [_ev("X", "2023-07-10", "BONUS", 1.1)]
    op = np.array([100] * 6 + [100] + [98] * 6, float)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), ev, op=op)
    assert pairs[5]["cls"] == "SHARE_CHANGE_BC_SMALL_MULTIPLIER_UNCONFIRMED" and abs(lvl[6] / lvl[5] - 0.98) < 1e-12
    op = np.array([100] * 6 + [91] + [98] * 6, float)
    lvl, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), ev, op=op)
    assert pairs[5]["cls"] == "SHARE_CHANGE_BC_SMALL_MULTIPLIER_OPEN_GAP" and abs(lvl[6] / lvl[5] - 0.98 * 1.1) < 1e-12
    # a close that confirms the change within half a log multiplier needs no gap evidence
    close = [100] * 6 + [91] * 7
    held, cl, pv, qt = _series(close)
    op = np.array([100] * 13, float)
    _, pairs = P2.chain_identity(DAYS, held, cl, pv, qt, ["X"] * len(DAYS), ev, op=op)
    assert pairs[5]["cls"] == "SHARE_CHANGE_BC_CONFIRMED"


def test_bc_file_with_an_unquoted_comma_is_read_not_skipped(tmp_path):
    f = tmp_path / "2019-10-11-bc.csv"
    f.write_text("SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
                 "EQ,AAA,Aaa Ltd,18/10/2019, , ,17/10/2019, , ,DIV - RS 2,50 PER SH\n"
                 "EQ,BBB,Bbb, Co Ltd,18/10/2019, , ,17/10/2019, , ,BONUS 1:1\n")
    df = P2.read_bc(f)
    assert df is not None and list(df.PURPOSE) == ["DIV - RS 2,50 PER SH", "BONUS 1:1"] and list(df.EX_DT) == ["17/10/2019", "17/10/2019"]


def test_share_adjusted_volume_trend_removes_the_split_artefact():
    import continuation_20261209 as CT
    n = 400
    raw = np.r_[np.full(300, 100.0), np.full(100, 20.0)]          # 5:1 split at index 300; turnover in value constant
    vol = np.r_[np.full(300, 1000.0), np.full(100, 5000.0)]
    adj = np.full(n, 20.0)                                        # adjusted close: flat
    vt_raw = np.log(pd.Series(vol).rolling(21, min_periods=15).mean() / pd.Series(vol).rolling(252, min_periods=200).mean()).to_numpy()
    vt = CT.share_adjusted_volume_trend(adj[None, :], raw[None, :], vol[None, :])[0]
    assert vt_raw[330] > 1.0 and abs(vt[330]) < 1e-12 and np.isfinite(vt).sum() == np.isfinite(vt_raw).sum()


def test_complete_policy_decision_rule():
    """the frozen primary rule: IMPROVES only if both learners' lower bounds > 0, WORSENS only if both upper bounds < 0."""
    import exp_20261209 as EX
    rng = np.random.default_rng(0)
    n = 300

    def D(shift_s, shift_c):
        base = rng.normal(0, 1, n)
        return {"P_A:STACK": {"net": base}, "P_A:C": {"net": base}, "P_B2:STACK": {"net": base + shift_s + rng.normal(0, 0.1, n)},
                "P_B2:C": {"net": base + shift_c + rng.normal(0, 0.1, n)}}
    assert EX._primary(D(1.0, 1.0))[1] == "POLICY_IMPROVES"
    assert EX._primary(D(-1.0, -1.0))[1] == "POLICY_WORSENS"
    assert EX._primary(D(1.0, 0.0))[1] == "NOT_DISTINGUISHABLE"
    assert EX._primary(D(1.0, -1.0))[1] == "NOT_DISTINGUISHABLE"


def test_snapshot_seed_bag_is_the_mean_of_the_seeded_gbts_beside_one_ridge():
    import snapshot_b2_20261209 as SB
    rng = np.random.default_rng(1)
    n_o, per = 60, 40
    iv = np.repeat(np.arange(n_o), per)
    Z = rng.normal(size=(n_o * per, 4))
    meta = pd.DataFrame({"i": iv, "y": Z[:, 0] + rng.normal(0, 1, len(iv))})
    f_bag, card = SB.fit_once("STACK", Z, meta, n_o + 30, {"max_iter": 20, "early_stopping": True}, seeds=(0, 1))
    f0, _ = SB.fit_once("STACK", Z, meta, n_o + 30, {"max_iter": 20, "early_stopping": True, "random_state": 0})
    f1, _ = SB.fit_once("STACK", Z, meta, n_o + 30, {"max_iter": 20, "early_stopping": True, "random_state": 1})
    q = Z[:50]
    assert card["gbt_seeds"] == [0, 1] and len(card["gbt_n_iter"]) == 2
    assert not np.allclose(f0(q), f1(q)) and np.allclose(f_bag(q), 0.5 * (f0(q) + f1(q)))
    fr, card_r = SB.fit_once("STACK", Z, meta, n_o + 30, {"max_iter": 20, "early_stopping": True})
    assert card_r["gbt_seeds"] == "registered" and np.allclose(fr(q), f0(q))
