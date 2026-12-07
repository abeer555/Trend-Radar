#!/usr/bin/env python3
"""Workstream G: the consolidation's open methodological qualifications, resolved from existing artifacts (no predictive fit). EXPLORATORY_HISTORICAL.
  Q1 positional attachment (SHP, TCN, GRU carry only the origin index): the A1 row grid is sorted by issuer id within every origin, and a within-origin
     shuffle of the attached TCN scores destroys their IC (so the attachment is not an accident of row order).
  Q2 label-resolution classes: the executable top-20 recomputed with UNRESOLVED and GENUINE label classes treated as UNRESOLVED (scored only through the
     observed-extreme scenarios: the origin's lowest / highest resolved return); these are scenarios, not guaranteed bounds (a delisting can lie outside them).
  Q3 regime terciles with PAST-ONLY cut points: market-state terciles of an origin use only the market states of earlier origins (expanding quantiles).

    qualifications_20261202.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402
from app.forecast import inference as INF  # noqa: E402

R = trhome.research()
C = R / "consolidation-20261202"


def ci(x):
    x = pd.Series(x).dropna().to_numpy()
    lo, hi = INF.block_ci_mean(x, 0.95, 26, 3000)
    return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)], "n": int(len(x))}


def ic_by_origin(ex, col):
    return pd.Series({o: float(np.corrcoef(g[col].rank(), g.y.rank())[0, 1]) for o, g in ex.groupby("origin") if np.isfinite(g[col]).sum() > 10}).sort_index()


def main() -> dict:
    ex = pd.read_csv(C / "evidence_exposed.csv.gz")
    rows = pd.read_csv(R / "agg-all-signals-a1/rows.csv.gz")
    res = {}
    # Q1
    sorted_within = bool(rows.groupby("i").a.apply(lambda v: bool((np.diff(v.to_numpy()) > 0).all())).all())
    sc = ex[np.isfinite(ex.y) & np.isfinite(ex.TCN)].copy()
    rng = np.random.default_rng(20261202)
    sc["TCN_shuf"] = sc.groupby("origin").TCN.transform(lambda v: rng.permutation(v.to_numpy()))
    res["Q1_positional_attachment"] = {"a1_grid_sorted_by_issuer_within_every_origin": sorted_within, "TCN_ic": ci(ic_by_origin(sc, "TCN")),
                                       "TCN_within_origin_shuffled_ic": ci(ic_by_origin(sc, "TCN_shuf")),
                                       "verdict": "attachment consistent" if sorted_within else "GRID NOT SORTED: positional attachment unproven"}
    # Q2
    ex["RANK_STACK"] = ex.groupby("origin").RANK_RIDGE.rank(pct=True) + ex.groupby("origin").RANK_GBT.rank(pct=True)
    unres = ex.cls.isin(["UNRESOLVED", "GENUINE"]) | ~np.isfinite(ex.y)
    out = {}
    for m in ("C", "STACK", "RANK_STACK", "F_mom12_1"):
        mid, lo, hi = {}, {}, {}
        for o, g in ex.groupby("origin"):
            g = g[np.isfinite(g[m])]
            res_ok = g[~unres.loc[g.index]]
            if len(g) < 40 or res_ok.empty:
                continue
            pick = g.nlargest(20, m)
            base = res_ok.y.mean()
            yv = pick.y.where(~unres.loc[pick.index])
            lo[o] = yv.fillna(res_ok.y.min()).mean() - base
            hi[o] = yv.fillna(res_ok.y.max()).mean() - base
            mid[o] = np.nanmean(yv) - base
        out[m] = {"gross_resolved_picks_only": ci(pd.Series(mid)), "observed_extreme_scenario_low": float(pd.Series(lo).mean()),
                  "observed_extreme_scenario_high": float(pd.Series(hi).mean()), "unresolved_picks": int(sum(int(unres.loc[g.nlargest(20, m).index].sum()) for _, g in ex[np.isfinite(ex[m])].groupby("origin") if len(g) >= 40))}
    res["Q2_label_resolution_top20"] = out
    # Q3
    st = ex.groupby("origin").agg(mkt63=("F_mom63", "median"), disp21=("F_mom21", lambda v: np.nanstd(v))).sort_index()
    ic = pd.read_csv(C / "ic_per_origin_own.csv", index_col=0)
    q3 = {}
    for var in ("mkt63", "disp21"):
        lab = {}
        hist = []
        for o, v in st[var].items():
            if len(hist) >= 52:
                a, b = np.quantile(hist, [1 / 3, 2 / 3])
                lab[o] = "low" if v <= a else ("high" if v > b else "mid")
            hist.append(v)
        lab = pd.Series(lab)
        q3[var] = {m: {t: ci(ic.loc[lab[lab == t].index.intersection(ic.index), m]) for t in ("low", "mid", "high")} for m in ("C", "STACK", "F_mom12_1")}
        q3[var]["origins_classified"] = int(len(lab))
    res["Q3_past_only_regime_terciles"] = q3
    (C / "qualifications.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    return res


if __name__ == "__main__":
    r = main()
    print(json.dumps(r["Q1_positional_attachment"], indent=1))
    print({m: (round(v["gross_resolved_picks_only"]["mean"], 3), round(v["observed_extreme_scenario_low"], 3), round(v["observed_extreme_scenario_high"], 3), v["unresolved_picks"]) for m, v in r["Q2_label_resolution_top20"].items()})
    for var in ("mkt63", "disp21"):
        print(var, {m: {t: round(r["Q3_past_only_regime_terciles"][var][m][t]["mean"], 4) for t in ("low", "mid", "high")} for m in ("C", "STACK", "F_mom12_1")})
