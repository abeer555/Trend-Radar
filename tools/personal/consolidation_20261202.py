#!/usr/bin/env python3
"""CONSOLIDATION_20261202: one key-joined evidence table of every SAVED out-of-sample prediction on the frozen TR_LIQ250_BENCHMARK_V2 grid, separate
scoreboards per objective (point / rank / probability), and the residual-information diagnosis. Reuses saved predictions only: no model is refit by
`evidence`, `scoreboard` or `diagnose` (the hindsight ceilings in `diagnose` refit ridge models IN SAMPLE and are labelled HINDSIGHT, never a forecast).
EXPLORATORY_HISTORICAL: every origin here (2019-01-07..2026-10-19) has been exposed to earlier research; nothing here can confirm anything.

Joins are by key, never by row order: (origin, a) or (i, a) for files that carry the issuer id; the two files that carry only the origin index (SHP, sequence
learners) are attached positionally ONLY after the origin-index sequence matches the A1 rows exactly AND their recorded identity proof (CLOSURE_AUDIT_20261125:
k == row_of[a] on all 182,245 rows, permutation controls fail) is cited in the receipt.

    consolidation_20261202.py evidence | scoreboard | diagnose"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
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
OUT = R / "consolidation-20261202"
A1D, ROD, TSD = R / "agg-all-signals-a1", R / "rank-obj-a1", R / "trade-structure-a1"
MARGIN_IC = 0.010
MARGIN_MAE = 0.10


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stat(series, h0: float = 0.0) -> dict:
    """the A1 contract (agg_all_signals_a1.stat): 26-origin moving-block bootstrap CIs, conservative-stack p, effective n."""
    s = pd.Series(series).dropna().to_numpy()
    lo, hi = INF.block_ci_mean(s, 0.95, 26, 3000)
    lo90, hi90 = INF.block_ci_mean(s, 0.90, 26, 3000)
    p = INF.conservative_stack(s - h0, n_boot=1500, block_len=26)["p_max"]
    return {"mean": float(s.mean()), "ci95": [float(lo), float(hi)], "one_sided_95_lower": float(lo90), "one_sided_95_upper": float(hi90), "p_conservative_vs_h0": float(p),
            "n_origins": int(len(s)), "effective_n": float(INF.effective_n(s))}


# ---- evidence ----------------------------------------------------------------------------------------------------------------------------------------------------

def stage_evidence() -> dict:
    import liquid250_benchmark_20261125 as L
    OUT.mkdir(parents=True, exist_ok=True)
    meta = pd.read_csv(A1D / "rows.csv.gz")
    lab = pd.read_csv(R / "benchmark-verify-20261125/labels-v2.csv.gz")
    chk = {"rows": int(len(meta)), "labels_same_keys_positionally": bool((meta.origin.values == lab.origin.values).all() and (meta.a.values == lab.a.values).all())}
    chk["duplicate_origin_a"] = int(meta.duplicated(["origin", "a"]).sum())
    fin = np.isfinite(meta.v2.to_numpy())
    chk["y_equals_100_expm1_v2_maxabs"] = float(np.nanmax(np.abs(meta.y.to_numpy()[fin] - 100 * np.expm1(meta.v2.to_numpy()[fin]))))
    ex_orig = L.exposed()
    meta = meta.assign(exposed=meta.origin.isin(ex_orig))
    # A1 saved predictions (keyed by i, a)
    a1 = pd.read_csv(A1D / "predictions.csv.gz")
    chk["a1_keys_match"] = bool((a1.i.values == meta.i.values).all() and (a1.a.values == meta.a.values).all())
    w = meta.merge(a1.drop(columns=[]), on=["i", "a"], how="left", validate="one_to_one")
    ro = pd.read_csv(ROD / "predictions.csv.gz").rename(columns={"STACK": "STACK_ro", "ALL_RIDGE": "ALL_RIDGE_ro", "ALL_GBT": "ALL_GBT_ro"})
    w = w.merge(ro, on=["origin", "a"], how="left", validate="one_to_one")
    ts = pd.read_csv(TSD / "predictions.csv.gz").rename(columns={"STACK": "STACK_ts"})
    w = w.merge(ts, on=["origin", "a"], how="left", validate="one_to_one")
    op = pd.read_csv(R / "opt-a1/predictions.csv.gz")
    w = w.merge(op, on=["i", "a"], how="left", validate="one_to_one")
    shp = pd.read_csv(R / "shp-a1/predictions.csv.gz")
    chk["shp_i_sequence_equal"] = bool(len(shp) == len(meta) and (shp.i.values == meta.i.values).all())
    if chk["shp_i_sequence_equal"]:
        w["SHP_RIDGE"], w["SHP_GBT"] = shp.SHP_RIDGE.values, shp.SHP_GBT.values
    z = np.load(R / "ens-rank-e1/predictions-seq.npz")
    chk["seq_i_sequence_equal"] = bool(len(z["i"]) == len(meta) and (z["i"] == meta.i.values).all())
    if chk["seq_i_sequence_equal"]:
        w["TCN"], w["GRU"] = np.nanmean(z["TCN"], axis=0), np.nanmean(z["GRU"], axis=0)
    cf = pd.read_csv(R / "clockfix-r1/member_predictions.csv.gz")[["origin", "a", "PRICE_RIDGE_corrected", "ALL_RIDGE_corrected"]]
    w = w.merge(cf, on=["origin", "a"], how="left", validate="one_to_one")
    br = pd.read_csv(R / "breakthrough-20261125/br1/pilot_predictions.csv.gz")
    w = w.merge(br, on=["origin", "a"], how="left", validate="one_to_one")
    # consistency of the same model saved by different studies (same key, same value)
    for a, b in (("STACK", "STACK_ro"), ("STACK", "STACK_ts"), ("ALL_RIDGE", "ALL_RIDGE_ro"), ("ALL_GBT", "ALL_GBT_ro")):
        m = np.isfinite(w[a]) | np.isfinite(w[b])
        chk[f"same_values_{a}_vs_{b}_maxabs"] = float(np.nanmax(np.abs(w[a][m] - w[b][m])))
    chk["C_equals_mean_RANK_RIDGE_RANK_GBT_maxabs"] = float(np.nanmax(np.abs(w.C - (w.RANK_RIDGE + w.RANK_GBT) / 2)))
    # momentum and other single-feature baselines (as-of features of A1)
    d = np.load(A1D / "features.npz", allow_pickle=True)
    names = list(d["names"])
    for f in ("mom12_1", "mom21", "mom63", "mom126", "vol21", "log_traded_value"):
        if f in names:
            w[f"F_{f}"] = d["X"][:, names.index(f)]
    w = w.drop(columns=["STACK_ro", "STACK_ts", "ALL_RIDGE_ro", "ALL_GBT_ro"])
    # the matured pooled median (the frozen comparator): median of every finite y with j + 22 <= i
    iv, y = w.i.to_numpy(), w.y.to_numpy()
    order = np.argsort(iv, kind="stable")
    med = {}
    for s in sorted(set(iv[w.exposed.to_numpy()].tolist())):
        med[s] = float(np.nanmedian(y[(iv + 22 <= s) & np.isfinite(y)]))
    w["MEDIAN"] = w.i.map(med)
    w["ZERO"] = 0.0
    ex = w[w.exposed].reset_index(drop=True)
    chk["exposed_origins"], chk["exposed_rows"], chk["exposed_scored_rows"] = int(ex.origin.nunique()), int(len(ex)), int(np.isfinite(ex.y).sum())
    mae_med = ex[np.isfinite(ex.y)].assign(e=lambda t: (t.y - t.MEDIAN).abs()).groupby("origin").e.mean().mean()
    chk["median_mae_reproduced"] = float(mae_med)
    chk["median_mae_recorded"] = 8.236246496433946
    ex.to_csv(OUT / "evidence_exposed.csv.gz", index=False)
    inputs = {str(p.relative_to(R)): sha(p) for p in (A1D / "rows.csv.gz", A1D / "predictions.csv.gz", A1D / "features.npz", ROD / "predictions.csv.gz", TSD / "predictions.csv.gz",
                                                     R / "opt-a1/predictions.csv.gz", R / "shp-a1/predictions.csv.gz", R / "ens-rank-e1/predictions-seq.npz",
                                                     R / "clockfix-r1/member_predictions.csv.gz", R / "breakthrough-20261125/br1/pilot_predictions.csv.gz",
                                                     R / "benchmark-verify-20261125/labels-v2.csv.gz")}
    rec = {"stage": "evidence", "built_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "checks": chk, "inputs_sha256": inputs,
           "positional_attachments": "SHP_RIDGE/SHP_GBT and TCN/GRU carry only the origin index; attached positionally after the i-sequence check above and the recorded reconstruction proof (CLOSURE_AUDIT_20261125.md: sequence tensor and features rebuilt bit-identical, k == row_of[a] on all 182,245 rows, within-date permutation controls fail)",
           "columns": [c for c in ex.columns], "output": "evidence_exposed.csv.gz", "output_sha256": sha(OUT / "evidence_exposed.csv.gz")}
    (OUT / "evidence_receipt.json").write_text(json.dumps(rec, indent=1, sort_keys=True))
    log(json.dumps(chk, indent=1))
    return rec


# ---- scoreboard ---------------------------------------------------------------------------------------------------------------------------------------------------

RANK_MODELS = ["STACK", "C", "RANK_STACK", "TRADE_STACK", "TRADE_C", "PLACEBO", "ALL_RIDGE", "ALL_GBT", "PRICE_RIDGE", "RANK_RIDGE", "RANK_GBT", "OPT_RIDGE", "OPT_GBT",
               "SHP_RIDGE", "SHP_GBT", "TCN", "GRU", "F_mom12_1", "F_mom21", "F_mom63", "F_mom126"]
POINT_MODELS = ["MEDIAN", "ZERO", "PRICE_RIDGE", "ALL_RIDGE", "ALL_GBT", "STACK", "PRICE_RIDGE_corrected", "ALL_RIDGE_corrected", "W1_primary", "W2", "W3", "W4"]


def per_origin_ic(ex: pd.DataFrame, cols: list[str], common: bool) -> pd.DataFrame:
    """Spearman IC per origin; common=True: on rows where EVERY listed column and y are finite (identical population for all models)."""
    out = {}
    for o, g in ex.groupby("origin", sort=True):
        g = g[np.isfinite(g.y)]
        if common:
            g = g[np.isfinite(g[cols]).all(axis=1)]
        ry = g.y.rank()
        row = {}
        for c in cols:
            h = g[np.isfinite(g[c])] if not common else g
            row[c] = float(np.corrcoef(h[c].rank(), (ry[h.index] if common else h.y.rank()))[0, 1]) if len(h) > 10 else np.nan
        out[o] = row
    return pd.DataFrame(out).T.sort_index()


def top_k(ex: pd.DataFrame, col: str, k: int = 20) -> pd.Series:
    """executable top-k: picks from the issued cross-section by prediction alone (labels unseen); mean excess over the issued cross-section mean; unresolved picks
    are NOT replaced: they are bounded at the origin's lowest/highest resolved return (reported as lo/hi)."""
    lo, hi, mid = {}, {}, {}
    for o, g in ex.groupby("origin", sort=True):
        g = g[np.isfinite(g[col])]
        if len(g) < 2 * k:
            continue
        pick = g.nlargest(k, col)
        base = g.y.mean()
        res = pick.y.to_numpy()
        unres = ~np.isfinite(res)
        lo_v, hi_v = res.copy(), res.copy()
        lo_v[unres], hi_v[unres] = np.nanmin(g.y), np.nanmax(g.y)
        lo[o], hi[o] = lo_v.mean() - base, hi_v.mean() - base
        mid[o] = np.nanmean(res) - base
    return pd.DataFrame({"mid": mid, "lo": lo, "hi": hi}).sort_index()


def stage_scoreboard() -> dict:
    ex = pd.read_csv(OUT / "evidence_exposed.csv.gz")
    ex["RANK_STACK"] = ex.groupby("origin").RANK_RIDGE.rank(pct=True) + ex.groupby("origin").RANK_GBT.rank(pct=True)
    cols = [c for c in RANK_MODELS if c in ex.columns]
    res = {"population": {"origins": int(ex.origin.nunique()), "rows": int(len(ex)), "scored_rows": int(np.isfinite(ex.y).sum())}}
    own = per_origin_ic(ex, cols, common=False)
    com = per_origin_ic(ex, [c for c in cols if c not in ("SHP_RIDGE", "SHP_GBT")], common=True)    # SHP covers 2022+ only: excluded from the common population
    own.to_csv(OUT / "ic_per_origin_own.csv")
    com.to_csv(OUT / "ic_per_origin_common.csv")
    res["coverage_rows"] = {c: int(np.isfinite(ex[c]).sum()) for c in cols}
    res["rank_own_population"] = {c: stat(own[c]) for c in cols}
    res["rank_common_population"] = {"rows": int(np.isfinite(ex[[c for c in com.columns] + ["y"]]).all(axis=1).sum()), "ic": {c: stat(com[c]) for c in com.columns}}
    pairs = {}
    for ref in ("STACK", "C"):
        for c in com.columns:
            if c == ref:
                continue
            dlt = (com[c] - com[ref]).dropna()
            s = stat(dlt)
            fu = INF.futility(dlt.to_numpy(), MARGIN_IC, 0.95, 26, 4000)
            s.update(positive_origin_share=float((dlt > 0).mean()), corr_of_ic_series=float(np.corrcoef(com[c], com[ref])[0, 1]),
                     sd_paired=float(dlt.std()), futile_vs_0010=bool(fu.get("futile")), mde80_two_sided=float(2.8 * dlt.std() / np.sqrt(INF.effective_n(dlt.to_numpy()))))
            pairs[f"{c} - {ref}"] = s
    res["rank_paired_common"] = pairs
    res["top20_executable"] = {}
    for c in ("STACK", "C", "RANK_STACK", "TRADE_C", "ALL_RIDGE", "F_mom12_1", "F_mom63"):
        t = top_k(ex, c)
        res["top20_executable"][c] = {"gross_excess_pp": stat(t["mid"].dropna()), "bound_lo_mean": float(t.lo.mean()), "bound_hi_mean": float(t.hi.mean()), "origins": int(len(t))}
    # point
    pc = [c for c in POINT_MODELS if c in ex.columns]
    sc = ex[np.isfinite(ex.y)]
    mae = pd.DataFrame({c: sc.assign(e=(sc.y - sc[c]).abs()).groupby("origin").e.mean() for c in pc})
    mae_common = None
    allfin = sc[np.isfinite(sc[pc]).all(axis=1)]
    mae_common = pd.DataFrame({c: allfin.assign(e=(allfin.y - allfin[c]).abs()).groupby("origin").e.mean() for c in pc})
    res["point_mae_own"] = {c: float(mae[c].mean()) for c in pc}
    res["point_common"] = {"rows": int(len(allfin)), "mae": {c: float(mae_common[c].mean()) for c in pc},
                           "gain_vs_MEDIAN": {c: stat(mae_common["MEDIAN"] - mae_common[c]) for c in pc if c != "MEDIAN"}}
    res["point_error_distribution_MEDIAN"] = {"bias_pp": float((sc.MEDIAN - sc.y).mean()), "abs_error_quantiles_pp": {q: float(np.quantile((sc.y - sc.MEDIAN).abs(), q)) for q in (0.5, 0.75, 0.9, 0.99)},
                                               "rmse_pp_date_balanced": float(np.sqrt(sc.assign(e=(sc.y - sc.MEDIAN) ** 2).groupby("origin").e.mean().mean()))}
    shared = sc.groupby("origin").y.transform("mean")
    tot = ((sc.y - sc.MEDIAN) ** 2).mean()
    res["point_error_distribution_MEDIAN"]["share_of_squared_error_from_common_date_move"] = float(((shared - sc.MEDIAN) ** 2).mean() / tot)
    (OUT / "scoreboard.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    log("scoreboard written")
    return res


def stage_economics() -> dict:
    """executable top-20 under the existing cost model (backend/app/forecast/costs.py): picks from issued predictions before labels; unresolved picks bounded, never
    replaced; one round trip per weekly 20-session tranche (the A1 convention); gross and net kept apart. Liquidity-aware SENSITIVITY (an assumption, not a fitted
    impact model): a pick's slippage scenario follows its ex-ante within-origin liquidity tercile (high -> OPTIMISTIC 0.05%/side, mid -> BASE 0.10%, low -> CONSERVATIVE 0.25%)."""
    from app.forecast import costs as CO
    ex = pd.read_csv(OUT / "evidence_exposed.csv.gz")
    ex["RANK_STACK"] = ex.groupby("origin").RANK_RIDGE.rank(pct=True) + ex.groupby("origin").RANK_GBT.rank(pct=True)
    rt = {k: CO.round_trip_pct(CO.SCENARIOS[k], 500000.0) for k in ("OPTIMISTIC", "BASE", "CONSERVATIVE")}
    ex["liq_t"] = ex.groupby("origin").F_log_traded_value.transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False))
    cost_of = ex.liq_t.map({2: rt["OPTIMISTIC"], 1: rt["BASE"], 0: rt["CONSERVATIVE"]}).fillna(rt["CONSERVATIVE"])
    ex["rt_liq"] = cost_of
    res = {"round_trip_pct": rt, "convention": "one round trip per weekly tranche held 20 sessions; excess over the issued cross-section mean (long-only, unhedged)"}
    for c in ("STACK", "C", "RANK_STACK", "TRADE_C", "ALL_RIDGE", "F_mom12_1", "F_mom63"):
        mid, net_liq, low_share, names = {}, {}, {}, {}
        for o, g in ex.groupby("origin", sort=True):
            g = g[np.isfinite(g[c])]
            if len(g) < 40:
                continue
            pick = g.nlargest(20, c)
            mid[o] = float(np.nanmean(pick.y) - g.y.mean())
            net_liq[o] = mid[o] - float(pick.rt_liq.mean())
            low_share[o] = float((pick.liq_t == 0).mean())
            names[o] = set(pick.a.tolist())
        os_ = sorted(names)
        turn = [1 - len(names[a] & names[b]) / 20 for a, b in zip(os_[:-1], os_[1:])]
        m = pd.Series(mid)
        res[c] = {"gross": stat(m), "net_BASE": stat(m - rt["BASE"]), "net_CONSERVATIVE": stat(m - rt["CONSERVATIVE"]), "net_liquidity_aware": stat(pd.Series(net_liq)),
                  "share_of_picks_in_lowest_liquidity_tercile": float(np.mean(list(low_share.values()))), "weekly_name_turnover": float(np.mean(turn))}
    (OUT / "economics.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    log("economics written")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("evidence", "scoreboard", "diagnose", "economics"))
    a = ap.parse_args()
    if a.stage == "evidence":
        stage_evidence()
    elif a.stage == "scoreboard":
        stage_scoreboard()
    elif a.stage == "economics":
        stage_economics()
    else:
        import consolidation_diagnose_20261202 as D
        D.run(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
