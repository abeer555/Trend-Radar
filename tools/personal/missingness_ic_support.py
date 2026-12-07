#!/usr/bin/env python3
"""Tracked generator of missingness-d2/ic_by_support_per_origin.csv and its decomposition (independent quant review, 2 Dec 2026). EXPLORATORY_HISTORICAL.
Per exposed origin, date-balanced Spearman IC of saved predictions (STACK, C, NOSURV_C, 12-1 momentum, PRICE_RIDGE) on:
  full         every scored row
  present      rows whose store-only families are present (store_missing = every A1 ANNOUNCEMENTS feature non-finite, i.e. symbol outside today's store)
  neutral      store-missing rows' percentile (pandas rank(pct=True) among finite predictions) replaced by 0.5, then IC over all rows
  recentred    store-missing rows keep their WITHIN-GROUP order but the group is moved to the population centre (their percentiles shifted so the
               group mean is 0.5): isolates the LEVEL channel
  scrambled    store-missing rows keep their level but their within-group order is shuffled (seeded): isolates the WITHIN-GROUP channel
Present-only rows are survivor-conditioned too (membership is today's survival), so 'present' is NOT the unbiased truth: the honest statement is a bracket.

    missingness_ic_support.py"""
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


def main() -> dict:
    ev = pd.read_csv(R / "consolidation-20261202/evidence_exposed.csv.gz")
    d = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    fam = json.loads((R / "agg-all-signals-a1/families.json").read_text())
    rows = pd.read_csv(R / "agg-all-signals-a1/rows.csv.gz")
    rows["sm"] = (~np.isfinite(X[:, [names.index(f) for f in fam["ANNOUNCEMENTS"]]])).all(1)
    ev = ev.merge(rows[["origin", "a", "sm"]], on=["origin", "a"], validate="one_to_one")
    ns = pd.read_csv(R / "nosurv-c-a1/predictions.csv.gz")[["origin", "a", "NOSURV_C"]]
    ev = ev.merge(ns, on=["origin", "a"], how="left", validate="one_to_one")
    ev = ev[np.isfinite(ev.y)]
    rng = np.random.default_rng(20261202)
    recs = []
    for o, h in ev.groupby("origin", sort=True):
        r = {"origin": o}
        for m in ("STACK", "C", "NOSURV_C", "F_mom12_1", "PRICE_RIDGE"):
            hh = h[np.isfinite(h[m])].copy()
            if len(hh) < 11:
                continue
            ry = hh.y.rank()
            ic = lambda v: float(np.corrcoef(pd.Series(v, index=hh.index).rank(), ry)[0, 1])
            pct = hh[m].rank(pct=True)
            sm = hh.sm.to_numpy()
            r[f"{m}_full"] = ic(hh[m])
            p = hh[~hh.sm]
            r[f"{m}_present"] = float(np.corrcoef(p[m].rank(), p.y.rank())[0, 1]) if len(p) > 10 else np.nan
            neu = pct.copy(); neu[sm] = 0.5
            r[f"{m}_neutral"] = ic(neu)
            rec = pct.copy()
            if sm.any():
                rec[sm] = pct[sm] - pct[sm].mean() + 0.5
            r[f"{m}_recentred"] = ic(rec)
            scr = pct.copy()
            if sm.sum() > 1:
                scr[sm] = rng.permutation(pct[sm].to_numpy())
            r[f"{m}_scrambled"] = ic(scr)
            if sm.sum() > 2:
                g = hh[sm]
                r[f"{m}_within_missing"] = float(np.corrcoef(g[m].rank(), g.y.rank())[0, 1])
        recs.append(r)
    t = pd.DataFrame(recs).set_index("origin")
    (R / "missingness-d2").mkdir(exist_ok=True)
    t.to_csv(R / "missingness-d2/ic_by_support_per_origin.csv")

    def st(x):
        x = x.dropna().to_numpy()
        lo, hi = INF.block_ci_mean(x, 0.95, 26, 3000)
        return {"mean": round(float(x.mean()), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)], "n": int(len(x))}
    out = {c: st(t[c]) for c in t.columns}
    for a, b in (("C_present", "STACK_present"), ("STACK_present", "F_mom12_1_present"), ("C_present", "F_mom12_1_present")):
        out[f"{a}-{b}"] = st(t[a] - t[b])
    late = t.index >= "2025"
    out["late_2025_26"] = {c: round(float(t.loc[late, c].mean()), 4) for c in t.columns if c.endswith(("_full", "_present"))}
    (R / "missingness-d2/ic_by_support_summary.json").write_text(json.dumps(out, indent=1, sort_keys=True))
    return out


if __name__ == "__main__":
    o = main()
    for m in ("C", "STACK", "NOSURV_C", "F_mom12_1"):
        print(m, {k.split("_", 1)[1] if not k.startswith("F_mom") else k[len("F_mom12_1_"):]: v["mean"] for k, v in o.items() if k.startswith(m + "_") and isinstance(v, dict) and "mean" in v})
