#!/usr/bin/env python3
"""Frozen-model interventions on the survivorship channel (scientific rehabilitation directive, Workstream B section 7). OUTCOME-FREE: no label is read.

The registered STACK_FWD_v1 model (1ba5b2d9..., fitted on every matured row up to 2026-10) is held FIXED; only suspect information channels of A1's
feature matrix are replaced by their historically reconstructed values (a1r_features.py, A1R_20261208), on every exposed benchmark origin:
  INT_EARNINGS       EARNINGS from the original records + the 185 recovered standalone filings + identity re-keying (a data correction; no store gate existed)
  INT_ANNOUNCEMENTS  ANNOUNCEMENTS ungated, sources for departed issuers, every symbol of the issuer
  INT_INSIDER        INSIDER ungated, departed sources, every symbol, NaN before the source's 2019-01-01 coverage
  INT_ALL            all three, and ORDERS missing for everyone (the A1R definition)
Two ways each (the directive's distinction):
  DIRECT    only the changed rows move: their new values are ranked against the ORIGINAL cross-section of that origin (every other row keeps its design)
  INDIRECT  the per-origin ranks are recomputed for everyone (the reference itself changes)
Per origin: Spearman correlation of the original and intervened predictions, top-20 overlap, mean percentile of store-absent vs store-present rows,
share of store-absent rows in the bottom 30; ridge and GBT parts separately; and the change in family support.

    a1r_intervention.py run   -> private research a1r-20261208/intervention.json"""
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
OUT = R / "a1r-20261208"
A1 = R / "agg-all-signals-a1"
MODEL = "1ba5b2d964f147d8abd519deb66289bde7baece93b581a49e34e73d295902042"


def direct_design(A, X_orig, X_new, changed_rows, meta, fam, names):
    """A1's design of X_orig, then for changed rows only: each changed column re-ranked against that origin's ORIGINAL finite values (the row's own
    original value excluded), missing -> 0, and the row's missing indicators recomputed from its new values."""
    Z, _ = A.design(X_orig, meta, fam, names, list(fam))
    cols = [f for g in fam for f in fam[g] if g != "CONTEXT"]
    ix = [names.index(f) for f in cols]
    ind_groups = [g for g in fam if g in A.STORE_ONLY + ("SECTOR", "DELIVERY")]
    groups_iv = meta.groupby("i").indices
    for i, g in groups_iv.items():
        rows = [r for r in g if changed_rows[r]]
        if not rows:
            continue
        for jj, j in enumerate(ix):
            ref = X_orig[g, j]
            for r in rows:
                v = X_new[r, j]
                if X_new[r, j] == X_orig[r, j] or (np.isnan(v) and np.isnan(X_orig[r, j])):
                    continue
                others = ref[(g != r) & np.isfinite(ref)]
                if not np.isfinite(v) or len(others) < 1:
                    Z[r, jj] = 0.0
                    continue
                n = len(others) + 1
                rk = (others < v).sum() + 0.5 * (others == v).sum() + 1.0
                Z[r, jj] = (rk - 0.5) / n - 0.5
        for r in rows:
            for k, g_ in enumerate(ind_groups):
                jj_ = [names.index(f) for f in fam[g_]]
                Z[r, len(ix) + k] = float((~np.isfinite(X_new[r, jj_])).all())
    return Z


def run() -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    d0 = np.load(A1 / "features.npz", allow_pickle=True)
    X0, names = d0["X"], list(d0["names"])
    fam = json.loads((A1 / "families.json").read_text())
    meta = pd.read_csv(A1 / "rows.csv.gz")[["origin", "a", "i"]]
    d1 = np.load(OUT / "features_r.npz", allow_pickle=True)
    X1, n1 = d1["X"], list(d1["names"])
    rows_r = pd.read_csv(OUT / "rows_r.csv.gz")
    assert (rows_r.origin.values == meta.origin.values).all() and (rows_r.a.values == meta.a.values).all()
    blob = (R / "stack-fwd" / "models" / f"{MODEL}.pkl").read_bytes()
    import hashlib
    assert hashlib.sha256(blob).hexdigest() == MODEL
    mdl = pickle.loads(blob)
    sp = rows_r.store_present.to_numpy()
    exp = meta.origin.isin(set(L.exposed())).to_numpy()

    def swapped(groups):
        X = X0.copy()
        for g in groups:
            for f in fam[g]:
                X[:, names.index(f)] = X1[:, n1.index(f)] if f in n1 else np.nan
        return X

    def predict(Z):
        r = A.rpred(mdl["ridge"], Z)
        g = mdl["gbt"].predict(Z)
        return 0.5 * (r + g), r, g
    Z0, _ = A.design(X0, meta, fam, names, list(fam))
    p0, r0, g0 = predict(Z0)
    out = {"model": MODEL, "rows": int(exp.sum()), "origins": int(meta.origin[exp].nunique()), "note": "outcome-free; the frozen model saw these origins in training: prediction changes only"}
    for name, groups in (("INT_EARNINGS", ["EARNINGS"]), ("INT_ANNOUNCEMENTS", ["ANNOUNCEMENTS"]), ("INT_INSIDER", ["INSIDER"]), ("INT_ALL", ["EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS"])):
        Xn = swapped(groups)
        changed = np.array([not np.array_equal(Xn[r], X0[r], equal_nan=True) for r in range(len(Xn))])
        res = {"rows_changed": int((changed & exp).sum()), "rows_changed_store_absent": int((changed & exp & ~sp).sum())}
        for how in ("DIRECT", "INDIRECT"):
            Zn = direct_design(A, X0, Xn, changed, meta, fam, names) if how == "DIRECT" else A.design(Xn, meta, fam, names, list(fam))[0]
            p1, r1, g1 = predict(Zn)
            per = []
            for o, g in meta[exp].groupby("origin").indices.items():
                idx = meta[exp].index.to_numpy()[g]
                a_, b_ = pd.Series(p0[idx]).rank(pct=True).to_numpy(), pd.Series(p1[idx]).rank(pct=True).to_numpy()
                t0, t1 = set(np.argsort(-p0[idx])[:20]), set(np.argsort(-p1[idx])[:20])
                ab = ~sp[idx]
                per.append({"rho": float(np.corrcoef(a_, b_)[0, 1]), "top20_overlap": len(t0 & t1),
                            "absent_pct_before": float(a_[ab].mean()) if ab.any() else np.nan, "absent_pct_after": float(b_[ab].mean()) if ab.any() else np.nan,
                            "present_pct_before": float(a_[~ab].mean()), "present_pct_after": float(b_[~ab].mean()),
                            "absent_in_bottom30_before": float((a_[ab] <= 30 / len(idx)).mean()) if ab.any() else np.nan,
                            "absent_in_bottom30_after": float((b_[ab] <= 30 / len(idx)).mean()) if ab.any() else np.nan,
                            "rho_ridge": float(np.corrcoef(pd.Series(r0[idx]).rank(), pd.Series(r1[idx]).rank())[0, 1]),
                            "rho_gbt": float(np.corrcoef(pd.Series(g0[idx]).rank(), pd.Series(g1[idx]).rank())[0, 1])})
            P = pd.DataFrame(per)
            res[how] = {"median_rho": float(P.rho.median()), "min_rho": float(P.rho.min()), "mean_top20_overlap": float(P.top20_overlap.mean()),
                        "store_absent_mean_pct": [float(P.absent_pct_before.mean()), float(P.absent_pct_after.mean())],
                        "store_present_mean_pct": [float(P.present_pct_before.mean()), float(P.present_pct_after.mean())],
                        "store_absent_share_in_bottom30": [float(P.absent_in_bottom30_before.mean()), float(P.absent_in_bottom30_after.mean())],
                        "median_rho_ridge": float(P.rho_ridge.median()), "median_rho_gbt": float(P.rho_gbt.median())}
        out[name] = res
    sup = {}
    for g in ("EARNINGS", "ANNOUNCEMENTS", "INSIDER"):
        j0 = [names.index(f) for f in fam[g]]
        j1 = [n1.index(f) for f in fam[g]]
        w0, w1 = (~np.isfinite(X0[:, j0])).all(1), (~np.isfinite(X1[:, j1])).all(1)
        sup[g] = {"wholly_missing_share_store_absent": [float(w0[exp & ~sp].mean()), float(w1[exp & ~sp].mean())],
                  "wholly_missing_share_store_present": [float(w0[exp & sp].mean()), float(w1[exp & sp].mean())]}
    out["family_support (original, reconstructed)"] = sup
    (OUT / "intervention.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
