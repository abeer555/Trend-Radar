#!/usr/bin/env python3
"""Workstream E (scientific rehabilitation directive, 8 Dec 2026): does the consolidation's information-ceiling diagnosis survive the correction?
Reads the attribution study's saved predictions (a1r-attribution-20261208, EXPLORATORY_HISTORICAL, exposed origins) and the saved A1 PRICE_RIDGE.

  redundancy      effective number of independent rankers (participation ratio of the mean within-origin Spearman correlation matrix) among
                  {original STACK, original C, corrected STACK, corrected C, PRICE_RIDGE, 12-1 momentum}, and the same without the original pair
  pearson         mean within-origin Pearson correlation of the STACK point forecast with the realised return (winsorised 1/99 per origin): the 'held
                  information' input of the consolidation's planning calculation (0.045 for original STACK); recomputed for the corrected STACK
  requirement     the consolidation's planning requirement (Pearson ~0.137 for a +0.10 pp MAE gain under Laplace errors, b = 8.24) is a CONDITIONAL planning
                  number; it is reported beside the corrected held value, never as a universal bound
  decomposition   paired squared-error decomposition of each STACK point forecast vs the matured median: market-timing part (origin means) vs
                  cross-sectional part (within-origin deviations)
  cross-fit       increment of corrected C over 12-1 momentum when both ranks are combined with weights fitted on the PREVIOUS 52 origins only
                  (out-of-sample combination; no in-sample oracle)

    a1r_ceiling.py run     -> private research a1r-attribution-20261208/ceiling.json"""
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

R = trhome.research()
OUT = R / "a1r-attribution-20261208"
SEED = 20261208


def participation_ratio(C: np.ndarray) -> float:
    ev = np.clip(np.linalg.eigvalsh(C), 0, None)
    return float(ev.sum() ** 2 / (ev ** 2).sum())


def run() -> dict:
    from app.forecast import inference as INF
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    _, _, meta = RO.inputs()
    P = pd.read_csv(OUT / "predictions.csv.gz")
    a1 = pd.read_csv(R / "agg-all-signals-a1/predictions.csv.gz")
    d0 = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    n0 = list(d0["names"])
    df = pd.DataFrame({"origin": meta.origin, "y": meta["y"], "V0_STACK": P.V0_STACK, "V0_C": P.V0_C, "V3_STACK": P.V3_STACK, "V3_C": P.V3_C,
                       "PRICE_RIDGE": a1.PRICE_RIDGE, "MOM12_1": d0["X"][:, n0.index("mom12_1")]})
    df = df[df.origin.isin(set(L.exposed())) & np.isfinite(df.y)]
    cols = ["V0_STACK", "V0_C", "V3_STACK", "V3_C", "PRICE_RIDGE", "MOM12_1"]
    mats = []
    for o, g in df.groupby("origin"):
        g = g.dropna(subset=cols)
        if len(g) > 30:
            mats.append(g[cols].rank().corr().to_numpy())
    Cm = np.nanmean(np.stack(mats), axis=0)
    red = {"mean_within_origin_spearman": pd.DataFrame(Cm, index=cols, columns=cols).round(3).to_dict(),
           "effective_rankers_all6": participation_ratio(Cm),
           "effective_rankers_without_original_pair": participation_ratio(Cm[np.ix_([2, 3, 4, 5], [2, 3, 4, 5])]),
           "effective_rankers_original_set (V0_STACK, V0_C, PRICE_RIDGE, MOM12_1)": participation_ratio(Cm[np.ix_([0, 1, 4, 5], [0, 1, 4, 5])])}
    pear = {}
    for c in ("V0_STACK", "V3_STACK", "PRICE_RIDGE"):
        v = []
        for o, g in df.groupby("origin"):
            g = g[np.isfinite(g[c])]
            lo, hi = np.percentile(g.y, [1, 99])
            v.append(float(np.corrcoef(g[c], g.y.clip(lo, hi))[0, 1]))
        a = np.array(v)
        lo_, hi_ = INF.block_ci_mean(a, 0.95, 26, 4000, seed=SEED)
        pear[c] = {"mean": float(a.mean()), "ci95": [float(lo_), float(hi_)]}
    grid = sorted({int(x) for x in meta.i})
    iv = meta.i.to_numpy()
    y_all = meta["y"].to_numpy()
    pool = {j: y_all[(iv == j) & np.isfinite(y_all)] for j in grid}
    hm = L.matured_median({j: np.log1p(v / 100.0) for j, v in pool.items()}, grid)
    imap = dict(zip(meta.origin, meta.i))
    dec = {}
    for c in ("V0_STACK", "V3_STACK"):
        mt, xs, mt0, xs0 = [], [], [], []
        for o, g in df.groupby("origin"):
            med = hm.get(int(imap[o]), (np.nan,))[0]
            e, e0 = g[c] - g.y, med - g.y
            mt.append(float(e.mean() ** 2))
            xs.append(float(((e - e.mean()) ** 2).mean()))
            mt0.append(float(e0.mean() ** 2))
            xs0.append(float(((e0 - e0.mean()) ** 2).mean()))
        dec[c] = {"timing_sq_err_minus_median": float(np.nanmean(mt) - np.nanmean(mt0)), "cross_section_sq_err_minus_median": float(np.nanmean(xs) - np.nanmean(xs0))}
    # out-of-sample combination of corrected C and momentum (weights from the previous 52 origins only)
    orgs = sorted(df.origin.unique())
    per = {}
    for o, g in df.groupby("origin"):
        g = g.dropna(subset=["V3_C", "MOM12_1"])
        rk = lambda s: (s.rank(pct=True) - 0.5).to_numpy()     # noqa: E731
        per[o] = (rk(g.V3_C), rk(g.MOM12_1), rk(g.y))
    inc = []
    for k, o in enumerate(orgs):
        if k < 52:
            continue
        past = orgs[k - 52:k - 4]                                     # labels of the last 4 weekly origins are not matured at o
        A_ = np.concatenate([np.column_stack(per[p][:2]) for p in past])
        b_ = np.concatenate([per[p][2] for p in past])
        w = np.linalg.lstsq(A_, b_, rcond=None)[0]
        c_, m_, y_ = per[o]
        comb = w[0] * c_ + w[1] * m_
        inc.append(float(np.corrcoef(pd.Series(comb).rank(), pd.Series(y_).rank())[0, 1] - np.corrcoef(pd.Series(m_).rank(), pd.Series(y_).rank())[0, 1]))
    a = np.array(inc)
    lo_, hi_ = INF.block_ci_mean(a, 0.95, 26, 4000, seed=SEED)
    res = {"grade": "EXPLORATORY_HISTORICAL", "origins": int(df.origin.nunique()), "redundancy": red, "within_origin_pearson_point": pear,
           "planning_requirement_note": "the consolidation's 0.137 Pearson requirement (for +0.10 pp MAE, Laplace b = 8.24) is a conditional planning number; compare with the corrected held values above",
           "squared_error_decomposition_vs_median": dec,
           "crossfit_combination_C_R_plus_mom_minus_mom": {"mean": float(a.mean()), "ci95": [float(lo_), float(hi_)], "origins": int(len(a))}}
    (OUT / "ceiling.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
