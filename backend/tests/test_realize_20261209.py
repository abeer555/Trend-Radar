"""Economic signal realisation of 9 Dec 2026 (tools/personal/realize_20261209.py). Synthetic origins only: no private store, no network, no model.
Covers the top-20 selection and its tie rule, the three turnover conventions, the missing-payoff rules, the four-sleeve retention band (outcome-blind,
every slot filled, held names kept only while issued and ranked <= 40), the normal-approximation gross change, and the accounting identity."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
RZ = pytest.importorskip("realize_20261209")


def origin(scores: dict, ys: dict | None = None, pop: set | None = None) -> pd.DataFrame:
    ids = list(scores)
    return pd.DataFrame({"a": ids, "in_A": [pop is None or a in pop for a in ids], "STACK_A": [scores[a] for a in ids],
                         "y": [np.nan if ys is None else ys.get(a, np.nan) for a in ids]})


def test_picks_take_the_top_issued_finite_scores_with_row_order_ties():
    g = origin({1: 5.0, 2: 5.0, 3: np.nan, 4: 9.0, 5: 1.0}, pop={1, 2, 3, 4})
    p = RZ.picks(g, "in_A", "STACK_A", n=3)
    assert g.a.to_numpy()[p].tolist() == [4, 1, 2]            # 5 not issued, 3 has no score, tie 1/2 in row order (mergesort)
    assert RZ.ranks_desc(g, "in_A", "STACK_A") == {4: 1, 1: 2, 2: 3}


def test_turnover_conventions():
    S = [set(range(20)), set(range(5, 25)), set(range(10, 30)), set(range(10, 30)), set(range(20, 40))]
    t1 = RZ.turnover_lag(S, 1)
    assert t1.tolist() == [1.0, 0.25, 0.25, 0.0, 0.5]           # the initial purchase is a full round trip
    t4 = RZ.turnover_lag(S, 4)
    assert t4.tolist() == [1.0, 1.0, 1.0, 1.0, 1.0]            # origin 4 vs origin 0: no overlap
    assert RZ.turnover_lag([set(range(20))] * 6, 4).tolist() == [1, 1, 1, 1, 0, 0]


@pytest.mark.parametrize("rule, expected", [("UMEAN", 0.0), ("TOTAL_LOSS", None), ("DROP", None), ("ORIGIN_MIN", None)])
def test_missing_payoff_rules(rule, expected, monkeypatch):
    sc = {a: float(100 - a) for a in range(60)}
    ys = {a: float(a % 7) for a in range(60) if a != 0}         # the top pick (a = 0) is unlabelled
    g = origin(sc, ys)
    monkeypatch.setitem(RZ.POLICIES, "T", ("in_A", "STACK_A"))
    out = RZ.payoff_table([("o", g)], "T", rule)
    y = g.y.to_numpy()
    um = np.nanmean(y)
    top = [ys.get(a, np.nan) for a in range(20)]
    lab = [v for v in top if np.isfinite(v)]
    want = {"UMEAN": (sum(lab) + um) / 20 - um, "TOTAL_LOSS": (sum(lab) - 100.0) / 20 - um, "DROP": np.mean(lab) - um,
            "ORIGIN_MIN": (sum(lab) + np.nanmin(y)) / 20 - um}[rule]
    assert out["gross"][0] == pytest.approx(want, abs=1e-12)
    assert out["unlab"][0] == 1


def test_band_keeps_held_names_ranked_within_40_and_fills_every_slot(monkeypatch):
    monkeypatch.setitem(RZ.POLICIES, "T", ("in_A", "STACK_A"))
    n = 100
    base = {a: float(n - a) for a in range(n)}                  # origin 0: ranks = a + 1
    G = [(f"o{i}", origin(base)) for i in range(4)]
    # origin 4 (sleeve 0 rolls): names 0-9 fall to ranks 31-40 (kept), names 10-19 fall to ranks 81-90 (sold)
    s4 = dict(base)
    for a in range(10):
        s4[a] = float(n - (30 + a))
    for a in range(10, 20):
        s4[a] = float(n - (80 + a - 10))
    for a in range(20, 50):
        s4[a] = float(n - (a - 20)) + 0.5                       # names 20-49 move to the top
    G.append(("o4", origin(s4)))
    sb = RZ.sim_band(G, "T")
    assert all(len(b) == 20 for b in sb["band"])
    assert sb["band"][0] == set(range(20)) == sb["roll"][0]
    kept = sb["band"][4] & sb["band"][0]
    assert kept == set(range(10))                              # ranked 31-40: kept; ranked 81-90: sold
    assert sb["band"][4] - kept == set(range(20, 30))            # free slots go to the best names the sleeve does not hold
    assert sb["roll"][4] == set(range(20, 40))
    assert "y" not in G[0][1].columns or G[0][1].y.isna().all()   # the band never needed a label


def test_band_sells_a_name_that_is_no_longer_issued(monkeypatch):
    monkeypatch.setitem(RZ.POLICIES, "T", ("in_A", "STACK_A"))
    base = {a: float(100 - a) for a in range(100)}
    G = [(f"o{i}", origin(base)) for i in range(4)] + [("o4", origin(base, pop=set(range(100)) - {0}))]
    sb = RZ.sim_band(G, "T")
    assert 0 not in sb["band"][4] and len(sb["band"][4]) == 20


def test_normal_approximation_sign_and_scale():
    assert RZ.IC_GROSS(0.05, [30], [10], 200) < 0                # keeping a lower-ranked name costs gross return
    assert RZ.IC_GROSS(0.05, [], [], 200) == 0.0
    z = RZ.blom(np.array([1, 2, 100, 101, 150]), 200)
    assert z[0] > z[1] > z[2] > 0 > z[3] > z[4]                 # 100 and 101 of 200 straddle the median
    one = RZ.IC_GROSS(0.1, [21], [20], 240)
    assert one == pytest.approx(0.1 * RZ.SIGMA_XS * (RZ.blom(np.array([21]), 240)[0] - RZ.blom(np.array([20]), 240)[0]) / 20)


def test_net_gap_identity():
    rng = np.random.default_rng(0)
    pl, pm, tl, tm = rng.normal(size=50), rng.normal(size=50), rng.uniform(size=50), rng.uniform(size=50)
    rt = 0.4255492
    assert np.allclose((pl - rt * tl) - (pm - rt * tm), (pl - pm) - rt * (tl - tm), atol=1e-12)


def test_replacement_refuses_without_the_recorded_stop_gate(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(RZ, "REZ", tmp_path)
    with pytest.raises(AssertionError):
        RZ.replacement()                                                   # no gate.json
    (tmp_path / "gate.json").write_text(json.dumps({"code_sha256": "0" * 64, "decision": "STOP"}))
    with pytest.raises(AssertionError):
        RZ.replacement()                                                   # a gate written by another code version
    (tmp_path / "gate.json").write_text(json.dumps({"code_sha256": RZ.GATE_CODE_SHA256, "decision": "GO: x"}))
    with pytest.raises(AssertionError):
        RZ.replacement()                                                   # a GO gate: the descriptive is not for scoring a policy


def test_gate_refuses_after_the_replacement_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setattr(RZ, "REZ", tmp_path)
    (tmp_path / "replacement.json").write_text("{}")
    with pytest.raises(SystemExit):
        RZ.gate()
