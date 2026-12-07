#!/usr/bin/env python3
"""Workstream D, stages D1-D2: why do securities with missing A1 features rank low? Outcome-blind for the CURRENT origin (no outcome exists yet); the
historical part reads exposed labels only to characterise the training relationship the models learned (EXPLORATORY_HISTORICAL).

Interventions on the 1 Dec 2026 research-snapshot build (research-snapshots/_work), frozen models only (no fit is changed):
  population  fully supported current names (no family wholly missing)
  masks       OBSERVED: the store-only pattern of the low-support rows (EARNINGS + ANNOUNCEMENTS + INSIDER + ORDERS wholly missing); and each family alone
  DIRECT      only the masked row changes: its family ranks set to 0 and its missing indicators to 1, every other row's design unchanged (the cross-sectional
              reference is preserved)
  INDIRECT    the feature matrix is masked and the per-origin ranks recomputed for everyone
  models      STACK_frozen (the registered STACK_FWD_v1 model, ridge + GBT) and C (rank objective, refitted once on the same matured labels as the snapshot)
  outputs     percentile change of the masked name within the full current cross-section, share entering the bottom 30, ridge vs GBT parts
Historical: the frozen ridge's coefficients on the missing indicators, and the mean within-origin rank of realised H20 return for rows whose store-only
families are wholly missing vs present, by year (exposed 2019-2026 v2 rows).

    missingness_d2.py run"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
W = R / "research-snapshots/_work"
SNAP = R / "research-snapshots/2026-12-01__20261202T063105Z"
OUT = R / "missingness-d2"
ORIGIN = "2026-12-01"
OBSERVED = ("EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS")      # SECTOR is never WHOLLY missing in practice (independent review): not in the observed mask


def run() -> dict:
    import agg_all_signals_a1 as A
    import research_snapshot as RS
    OUT.mkdir(parents=True, exist_ok=True)
    d = np.load(W / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(W / "rows.csv.gz")
    fam = json.loads((W / "families.json").read_text())
    use = list(fam)
    Z, nz = A.design(X, meta, fam, names, use)
    blob = (R / "stack-fwd/models/1ba5b2d964f147d8abd519deb66289bde7baece93b581a49e34e73d295902042.pkl").read_bytes()
    mS = pickle.loads(blob)
    snap_man = json.loads((SNAP / "manifest.json").read_text())
    s_cut = int(meta.loc[meta.origin == ORIGIN, "i"].iloc[0])
    mC = RS.fit_c(Z, meta, s_cut)
    live = np.where((meta.origin == ORIGIN).to_numpy())[0]
    a_live = meta.a.to_numpy()[live]
    # design column bookkeeping: rank block columns follow `cols` order; indicators follow in family order
    cols = [f for g in use for f in fam[g] if g != "CONTEXT"]
    ind_fams = [g for g in use if g in A.STORE_ONLY + ("SECTOR", "DELIVERY")]
    col_of = {f: k for k, f in enumerate(cols)}
    ind_col = {g: len(cols) + k for k, g in enumerate(ind_fams)}

    def preds(Zl):
        r_s, g_s = A.rpred(mS["ridge"], Zl), mS["gbt"].predict(Zl)
        r_c, g_c = A.rpred(mC["ridge"], Zl), mC["gbt"].predict(Zl)
        return {"STACK": 0.5 * (r_s + g_s), "STACK_ridge": r_s, "STACK_gbt": g_s, "C": 0.5 * (r_c + g_c)}

    base = preds(Z[live])
    fam_missing = {g: (~np.isfinite(X[np.ix_(live, [names.index(f) for f in fam[g]])])).all(1) for g in fam if g != "CONTEXT"}
    supported = ~np.any(np.column_stack([fam_missing[g] for g in fam_missing]), axis=1)
    observed_low = np.all(np.column_stack([fam_missing[g] for g in OBSERVED]), axis=1)
    res = {"origin": ORIGIN, "population": int(len(live)), "fully_supported": int(supported.sum()), "observed_low_pattern_rows": int(observed_low.sum()),
           "models": {"STACK_frozen_sha256": "1ba5b2d9…", "C_refit": {"alpha": mC["alpha"], "train_rows": mC["train_rows"], "snapshot_C_sha256": snap_man["models"]["C_refit"]["sha256"][:16]}}}

    def pct_of(vals, k, allv):
        return float((allv < vals[k]).mean())

    def direct(mask_fams):
        """mask one supported row at a time; everyone else's design row fixed."""
        out = {m: [] for m in base}
        for k in np.where(supported)[0]:
            z = Z[live].copy()
            for g in mask_fams:
                for f in fam[g]:
                    if f in col_of:
                        z[k, col_of[f]] = 0.0
                if g in ind_col:
                    z[k, ind_col[g]] = 1.0
            p = preds(z[[k]])
            for m in base:
                allv = base[m].copy()
                before = pct_of(allv, k, allv)
                allv[k] = p[m][0]
                out[m].append(pct_of(allv, k, allv) - before)
        return {m: {"mean_pct_change": float(np.mean(v)), "median": float(np.median(v)), "share_falling_over_20pts": float(np.mean(np.array(v) < -0.20))} for m, v in out.items()}

    res["DIRECT"] = {"OBSERVED_PATTERN": direct(OBSERVED), **{g: direct((g,)) for g in OBSERVED + ("DELIVERY",)}}

    def indirect(mask_fams):
        Xm = X.copy()
        rows = live[supported]
        for g in mask_fams:
            for f in fam[g]:
                Xm[np.ix_(rows, [names.index(f)])] = np.nan
        # mask a random half of the supported rows (so the cross-section keeps a supported reference), seeded
        rng = np.random.default_rng(20261202)
        half = rng.permutation(np.where(supported)[0])[: supported.sum() // 2]
        Xm2 = X.copy()
        for g in mask_fams:
            for f in fam[g]:
                Xm2[np.ix_(live[half], [names.index(f)])] = np.nan
        Zm, _ = A.design(Xm2, meta, fam, names, use)
        p = preds(Zm[live])
        out = {}
        for m in base:
            pb = pd.Series(base[m]).rank(pct=True).to_numpy()
            pm = pd.Series(p[m]).rank(pct=True).to_numpy()
            out[m] = {"masked_mean_pct_change": float((pm - pb)[half].mean()), "unmasked_mean_pct_change": float(np.delete(pm - pb, half).mean()),
                      "masked_in_bottom30": int((pd.Series(p[m]).rank(ascending=True).to_numpy()[half] <= 30).sum()), "masked_in_top30": int((pd.Series(p[m]).rank(ascending=False).to_numpy()[half] <= 30).sum()),
                      "masked_rows": int(len(half))}
        return out

    res["INDIRECT_half_masked"] = {"OBSERVED_PATTERN": indirect(OBSERVED)}
    # where the penalty sits in the frozen models
    coef = np.asarray(mS["ridge"][0])                                                    # agg_all_signals_a1.ridge returns (coef, x_mean, y_mean); target in pp
    res["frozen_ridge_indicator_coefficients_pp"] = {g: float(coef[ind_col[g]]) for g in ind_col}
    res["frozen_ridge_coefficient_scale_pp"] = {"median_abs_rank_coef": float(np.median(np.abs(coef[:len(cols)])))}
    res["frozen_ridge_joint_store_only_indicator_pp"] = float(sum(coef[ind_col[g]] for g in ("EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS")))   # the ANNOUNCEMENTS/INSIDER/ORDERS indicators are collinear: only the sum is identified
    # the observed low rows: how much of their deficit the indicators explain (DIRECT counterfactual: indicators -> 0, family ranks unchanged at 0)
    low_rows = np.where(observed_low)[0]
    z = Z[live].copy()
    for g in ind_col:
        z[low_rows, ind_col[g]] = 0.0
    p0 = preds(z)
    res["observed_low_rows_if_indicators_off"] = {m: {"mean_pct_now": float(pd.Series(base[m]).rank(pct=True).to_numpy()[low_rows].mean()),
                                                       "mean_pct_indicators_off": float(pd.Series(np.where(np.isin(np.arange(len(live)), low_rows), p0[m], base[m])).rank(pct=True).to_numpy()[low_rows].mean())}
                                                   for m in ("STACK", "C")}
    # historical relationship the indicators learned (exposed rows; descriptive)
    import liquid250_benchmark_20261125 as L
    ex = meta.origin.isin(L.exposed()).to_numpy() & np.isfinite(meta.y.to_numpy())
    store_missing = (~np.isfinite(X[:, [names.index(f) for f in fam["ANNOUNCEMENTS"]]])).all(1)
    h = pd.DataFrame({"origin": meta.origin[ex], "y": meta.y[ex], "miss": store_missing[ex]})
    h["ry"] = h.groupby("origin").y.rank(pct=True)
    h["year"] = h.origin.str[:4]
    byy = h.groupby(["year", "miss"]).ry.mean().unstack()
    share = h.groupby("year").miss.mean()
    res["historical_store_missing"] = {"by_year_mean_return_pct_rank": {y: {"missing": round(float(r.get(True, np.nan)), 4), "present": round(float(r.get(False, np.nan)), 4)} for y, r in byy.iterrows()},
                                       "by_year_share_missing": {y: round(float(v), 3) for y, v in share.items()},
                                       "note": "store membership is TODAY's 499-name list: in history, absent rows are mostly issuers that later left; a lower realised rank for them is survivorship look-ahead, not information available at the origin"}
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=float))
