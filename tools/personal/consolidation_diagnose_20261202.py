"""Residual-information diagnosis for CONSOLIDATION_20261202 (called by consolidation_20261202.py diagnose). EXPLORATORY_HISTORICAL on the 407 exposed v2 origins.
Groups are defined ex ante (features known at the origin), never from errors. HINDSIGHT quantities are labelled as such: they bound a model class on these
data and are not realizable forecasts.

D1 redundancy (outcome-blind): median within-origin Spearman between saved predictions; eigen-spectrum; participation ratio = effective number of distinct signals.
D2 residual information beyond C: within each origin, rank(M) is regressed on rank(C) (no label used); IC of the residual with y.
D3 concentration: IC by year; trimmed / median IC; terciles of ex-ante market state (cross-sectional median mom63, dispersion of mom21); within-origin
   terciles of ex-ante liquidity (log traded value) and volatility (vol21).
D4 rank -> point: what a ranking signal of this strength can buy in point MAE: (a) Laplace approximation gain ~ (rho*sigma)^2/(2b);
   (b) HINDSIGHT single slope on C's centred rank added to the matured median (one constant chosen on all origins); (c) WALK-FORWARD slope on prior matured origins only.
D5 HINDSIGHT linear ceilings (rank target, date-balanced, the A1 53-feature design): pooled in-sample fit, per-year in-sample fit, and the same with within-origin
   permuted labels (the in-sample inflation under no signal). Out-of-sample RANK_RIDGE is the realised counterpart.
D6 point-error anatomy of the matured median: tail share of absolute error, error by label class."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.forecast import inference as INF

SIGNALS = ["STACK", "C", "ALL_RIDGE", "ALL_GBT", "PRICE_RIDGE", "RANK_RIDGE", "RANK_GBT", "TRADE_C", "OPT_RIDGE", "OPT_GBT", "TCN", "GRU", "F_mom12_1", "F_mom21", "F_mom63", "F_mom126"]


def ci(x):
    x = pd.Series(x).dropna().to_numpy()
    lo, hi = INF.block_ci_mean(x, 0.95, 26, 3000)
    return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)], "n": int(len(x))}


def ic_series(g_iter, col, ycol="y"):
    out = {}
    for o, g in g_iter:
        g = g[np.isfinite(g[col]) & np.isfinite(g[ycol])]
        if len(g) > 10:
            out[o] = float(np.corrcoef(g[col].rank(), g[ycol].rank())[0, 1])
    return pd.Series(out).sort_index()


def d1_redundancy(ex):
    cols = [c for c in SIGNALS if c in ex.columns]
    mats = []
    for _, g in ex.groupby("origin"):
        g = g[cols].dropna()
        if len(g) > 50:
            mats.append(g.rank().corr().to_numpy())
    M = np.nanmedian(np.stack(mats), axis=0)
    lam = np.sort(np.linalg.eigvalsh(M))[::-1]
    learned = [c for c in cols if not c.startswith("F_")]
    Ml = pd.DataFrame(M, index=cols, columns=cols).loc[learned, learned].to_numpy()
    laml = np.sort(np.linalg.eigvalsh(Ml))[::-1]
    return {"columns": cols, "median_within_origin_spearman": pd.DataFrame(M, index=cols, columns=cols).round(3).to_dict(),
            "eigenvalues_all": [round(float(v), 3) for v in lam], "participation_ratio_all": float(lam.sum() ** 2 / (lam ** 2).sum()),
            "eigenvalues_learned_models": [round(float(v), 3) for v in laml], "participation_ratio_learned_models": float(laml.sum() ** 2 / (laml ** 2).sum()),
            "share_first_eigenvalue_learned": float(laml[0] / laml.sum()), "n_origins": len(mats)}


def d2_residual_beyond_c(ex):
    out = {}
    for m in [c for c in SIGNALS if c in ex.columns and c != "C"]:
        res = {}
        for o, g in ex.groupby("origin"):
            g = g[np.isfinite(g[m]) & np.isfinite(g.C) & np.isfinite(g.y)]
            if len(g) < 30:
                continue
            rm, rc = g[m].rank().to_numpy(), g.C.rank().to_numpy()
            rc = rc - rc.mean()
            beta = float((rm - rm.mean()) @ rc / (rc @ rc))
            e = rm - rm.mean() - beta * rc
            res[o] = float(np.corrcoef(e, g.y.rank())[0, 1])
        out[m] = ci(pd.Series(res))
    return out


def d3_concentration(ex, ic):
    out = {"by_year": {}, "robust_location": {}, "market_state_terciles": {}, "within_origin_groups": {}}
    yrs = pd.Series(pd.to_datetime(ic.index).year, index=ic.index)
    for c in ic.columns:
        out["by_year"][c] = {int(y): round(float(v), 4) for y, v in ic[c].groupby(yrs).mean().items()}
        s = ic[c].dropna().sort_values()
        k = int(0.05 * len(s))
        out["robust_location"][c] = {"mean": float(s.mean()), "median": float(s.median()), "trimmed_5pct_each_side": float(s.iloc[k:-k].mean()),
                                     "share_positive": float((s > 0).mean()), "top10pct_origins_share_of_sum": float(s.nlargest(int(0.1 * len(s))).sum() / s.sum()) if s.sum() > 0 else None}
    st = ex.groupby("origin").agg(mkt63=("F_mom63", "median"), disp21=("F_mom21", lambda v: np.nanstd(v)))
    for var in ("mkt63", "disp21"):
        q = pd.qcut(st[var], 3, labels=["low", "mid", "high"])
        out["market_state_terciles"][var] = {c: {str(t): ci(ic[c][q[q == t].index.intersection(ic.index)]) for t in ("low", "mid", "high")} for c in ("STACK", "C", "F_mom12_1")}
    for var in ("F_log_traded_value", "F_vol21"):
        tq = ex.groupby("origin")[var].transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False) if v.notna().sum() > 30 else np.nan)
        out["within_origin_groups"][var] = {}
        for c in ("STACK", "C", "F_mom12_1"):
            out["within_origin_groups"][var][c] = {["low", "mid", "high"][t]: ci(ic_series(ex[tq == t].groupby("origin"), c)) for t in (0, 1, 2)}
    return out


def d4_rank_to_point(ex):
    sc = ex[np.isfinite(ex.y) & np.isfinite(ex.C) & np.isfinite(ex.MEDIAN)].copy()
    sc["z"] = sc.groupby("origin").C.rank(pct=True) - 0.5
    sigma = float(sc.groupby("origin").y.std().median())
    b = float(sc.assign(e=(sc.y - sc.MEDIAN).abs()).groupby("origin").e.mean().mean())
    rho = float(sc.groupby("origin").apply(lambda g: np.corrcoef(g.z, g.y - g.y.mean())[0, 1]).mean())
    res = {"sigma_cross_section_pp_median": sigma, "laplace_b_pp": b, "pearson_rank_C_vs_y_mean": rho,
           "laplace_gain_pp_from_rho": float((rho * sigma) ** 2 / (2 * b)), "rho_needed_for_0p10": float(np.sqrt(0.2 * b) / sigma)}

    def mae_with(beta, rows):
        e = (rows.y - (rows.MEDIAN + beta * rows.z)).abs()
        return e.groupby(rows.origin).mean()
    base = mae_with(0.0, sc)
    grid = np.linspace(-2, 30, 129)
    gains = [float((base - mae_with(bt, sc)).mean()) for bt in grid]
    k = int(np.argmax(gains))
    res["hindsight_single_slope"] = {"beta_pp_per_unit_rank": float(grid[k]), "gain_pp": gains[k], "note": "HINDSIGHT: one constant slope chosen on all 407 origins; an upper bound for this one-parameter class"}
    # walk-forward: slope chosen on prior origins whose labels have matured (origin index j + 22 <= current i), refit every origin
    org = sc.groupby("origin").i.first().sort_index()
    per = {}
    for o, i_now in org.items():
        prior = org[org + 22 <= i_now].index
        if len(prior) < 26:
            continue
        tr = sc[sc.origin.isin(prior)]
        bt = grid[int(np.argmax([(mae_with(0.0, tr) - mae_with(g_, tr)).mean() for g_ in grid[::8]])) * 8]
        cur = sc[sc.origin == o]
        per[o] = float((cur.y - cur.MEDIAN).abs().mean() - (cur.y - (cur.MEDIAN + bt * cur.z)).abs().mean())
    res["walk_forward_slope_gain_pp"] = ci(pd.Series(per))
    return res


def d5_hindsight_ceiling(ex_all_rows_path: Path):
    import rank_obj_a1 as RO
    A, Z, meta = RO.inputs()
    import liquid250_benchmark_20261125 as L
    y = meta["y"].to_numpy()
    iv = meta["i"].to_numpy()
    yr = RO.centred_rank_by_origin(y, iv)
    exm = meta.origin.isin(L.exposed()).to_numpy() & np.isfinite(y)
    w = 1.0 / pd.Series(iv).map(pd.Series(iv[exm]).value_counts()).fillna(1).to_numpy()
    fits = json.loads((RO.OUT / "fits.json").read_text())
    alphas = [f.get("alpha") for f in (fits.get("RANK_RIDGE") or fits.get("fits") or []) if isinstance(f, dict)] if isinstance(fits, dict) else [f.get("alpha") for f in fits if isinstance(f, dict)]
    alpha = pd.Series([a for a in alphas if a is not None]).mode().iloc[0] if alphas else A.ALPHAS[len(A.ALPHAS) // 2]

    def ic_of(pred, mask, lab=None):
        lab = y if lab is None else lab
        s = {}
        for o in np.unique(iv[mask]):
            m = mask & (iv == o)
            if m.sum() > 10:
                s[o] = float(np.corrcoef(pd.Series(pred[m]).rank(), pd.Series(lab[m]).rank())[0, 1])
        return pd.Series(s)

    out = {"alpha": float(alpha)}
    mdl = RO.wridge(Z[exm], yr[exm], w[exm], alpha)
    out["pooled_in_sample_IC"] = ci(ic_of(A.rpred(mdl, Z), exm))
    rng = np.random.default_rng(20261202)
    yp = yr.copy()
    for o in np.unique(iv[exm]):
        idx = np.where(exm & (iv == o))[0]
        yp[idx] = yp[rng.permutation(idx)]
    mdl0 = RO.wridge(Z[exm], yp[exm], w[exm], alpha)
    out["pooled_in_sample_IC_permuted_labels_control"] = ci(ic_of(A.rpred(mdl0, Z), exm, yp))          # fitted AND scored on the permuted labels: pure in-sample inflation
    yrs = pd.to_datetime(meta.origin).dt.year.to_numpy()
    per_year, per_year_null = {}, {}
    pred, pred0 = np.full(len(y), np.nan), np.full(len(y), np.nan)
    for yy in np.unique(yrs[exm]):
        m = exm & (yrs == yy)
        pred[m] = A.rpred(RO.wridge(Z[m], yr[m], w[m], alpha), Z[m])
        pred0[m] = A.rpred(RO.wridge(Z[m], yp[m], w[m], alpha), Z[m])
    out["per_year_in_sample_IC"] = ci(ic_of(pred, exm))
    out["per_year_in_sample_IC_permuted_labels_control"] = ci(ic_of(pred0, exm, yp))
    # the same per-year fit evaluated on the NEXT year (past-only use of a one-year window): realizable counterpart of the per-year hindsight
    nxt = np.full(len(y), np.nan)
    ys = sorted(np.unique(yrs[exm]).tolist())
    for a_, b_ in zip(ys[:-1], ys[1:]):
        m_tr, m_te = exm & (yrs == a_), exm & (yrs == b_)
        nxt[m_te] = A.rpred(RO.wridge(Z[m_tr], yr[m_tr], w[m_tr], alpha), Z[m_te])
    out["previous_year_fit_scored_next_year_IC"] = ci(ic_of(nxt, exm & np.isfinite(nxt)))
    out["note"] = "HINDSIGHT: ridge fitted IN SAMPLE on the evaluation origins (pooled, or separately per year); bounds what a linear rank model on these 53 features could show on this sample, net of the permuted-label inflation; not a forecast"
    return out


def d6_point_anatomy(ex):
    sc = ex[np.isfinite(ex.y)].copy()
    e = (sc.y - sc.MEDIAN).abs()
    q90, q99 = np.quantile(e, 0.9), np.quantile(e, 0.99)
    return {"share_of_abs_error_from_top10pct_rows": float(e[e >= q90].sum() / e.sum()), "share_of_abs_error_from_top1pct_rows": float(e[e >= q99].sum() / e.sum()),
            "mae_by_label_class": {k: {"rows": int(len(v)), "mae": float(v.mean())} for k, v in e.groupby(sc.cls)}}


def run(OUT: Path, only: str | None = None) -> dict:
    if only == "D5":
        res = json.loads((OUT / "diagnosis.json").read_text())
        res["D5_hindsight_linear_ceiling"] = d5_hindsight_ceiling(OUT)
        (OUT / "diagnosis.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))
        return res
    ex = pd.read_csv(OUT / "evidence_exposed.csv.gz")
    ic = pd.read_csv(OUT / "ic_per_origin_own.csv", index_col=0)
    res = {"D1_redundancy": d1_redundancy(ex)}
    print("D1 done", flush=True)
    res["D2_residual_information_beyond_C"] = d2_residual_beyond_c(ex)
    print("D2 done", flush=True)
    res["D3_concentration"] = d3_concentration(ex, ic[[c for c in ("STACK", "C", "TRADE_C", "ALL_RIDGE", "F_mom12_1") if c in ic.columns]])
    print("D3 done", flush=True)
    res["D4_rank_to_point"] = d4_rank_to_point(ex)
    print("D4 done", flush=True)
    res["D6_point_error_anatomy"] = d6_point_anatomy(ex)
    res["D5_hindsight_linear_ceiling"] = d5_hindsight_ceiling(OUT)
    print("D5 done", flush=True)
    (OUT / "diagnosis.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))
    return res
