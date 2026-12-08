#!/usr/bin/env python3
"""A1R_ATTRIBUTION_20261208: controlled attribution of A1's survivorship channel (scientific rehabilitation directive, Workstream B section 7 and
Workstream D). EXPLORATORY_HISTORICAL: all 407 origins were exposed before. The purpose is attribution, not selecting the best of four variants; nothing
is promoted or registered.

Factorial (features x missingness design), each fitted by the UNCHANGED code of its construction on the SAME rows, labels and refit schedule:
              original A1 features (store-gated)          reconstructed features A1R_20261208 (a1r_features.py)
  indicators  V0  STACK = saved A1, C = saved rank-obj-a1   V2  refit (A1's design; ORDERS absent in A1R)
  none        V1  STACK refit, C = saved NOSURV_C_A1        V3  refit (missing ranks 0 = neutral, no 'wholly missing' column)
Constructions: STACK = mean(ridge, GBT) of agg_all_signals_a1.stage_fit (ALL set); C = rank_obj_a1 (date-balanced centred-rank target), via nosurv_c_a1.loop.
Population: TR_LIQ250_BENCHMARK_V2 exposed origins, every scored row (every variant predicts every row: fixed common keys). Diagnostics by store membership
(today's store) are reported but never read as a causal estimate.

Primary contrasts (per construction; date-balanced mean within-origin Spearman IC difference; 26-origin moving-block bootstrap 95% CI; conservative stack p
two-sided; Holm over the 8 = 4 contrasts x 2 constructions):
  P1 missingness on original features            V1 - V0
  P2 reconstruction with indicators              V2 - V0
  P3 reconstruction without indicators           V3 - V1
  P4 interaction                                 (V3 - V2) - (V1 - V0)
Reading (frozen): ESTABLISHED if Holm p < 0.05; MATERIAL if additionally |estimate| >= 0.010 (the useful IC margin); otherwise NOT_DISTINGUISHABLE.
Absolute ICs of V0..V3 and of MOM12_1 (12-1 momentum) on the same rows; the corrected-system IC is V3 (no survivorship-derived channel, no indicators).
Secondary (descriptive): store-present / store-absent IC; placement of store-absent rows (mean percentile vs realised); positive-origin and positive-year
shares; IC by date-effective liquidity tercile (trailing 60-session median value traded at the origin); executable top-20 net mean return and turnover
(A1's cost model); point MAE of STACK vs the matured median (E1, margin 0.10 pp).
Controls (governing): machinery: V0 through this script's loops reproduces saved A1 STACK and saved C on the first refit block (< 1e-9), else STOP; A1R
build receipt: every unchanged family reproduced exactly from today's panel.

    a1r_attribution.py protocol | fit | score"""
from __future__ import annotations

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

R = trhome.research()
OUT = R / "a1r-attribution-20261208"
AR_DIR = R / "a1r-20261208"
MARGIN = 0.010
SEED = 20261208


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


INPUTS = ("agg-all-signals-a1/features.npz", "agg-all-signals-a1/rows.csv.gz", "agg-all-signals-a1/predictions.csv.gz", "agg-all-signals-a1/families.json",
          "rank-obj-a1/predictions.csv.gz", "nosurv-c-a1/predictions.csv.gz", "benchmark-verify-20261125/labels-v2.csv.gz",
          "a1r-20261208/features_r.npz", "a1r-20261208/families_r.json", "a1r-20261208/rows_r.csv.gz", "a1r-20261208/build_receipt.json")
CODE = ("a1r_attribution.py", "a1r_features.py", "agg_all_signals_a1.py", "rank_obj_a1.py", "nosurv_c_a1.py", "liquid250_benchmark_20261125.py")


def stage_protocol() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "protocol.json"
    if p.exists():
        raise SystemExit("protocol already frozen")
    rec = json.loads((AR_DIR / "build_receipt.json").read_text())
    body = {"study": "A1R_ATTRIBUTION_20261208", "frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "grade": "EXPLORATORY_HISTORICAL (407 exposed origins); attribution, not selection; nothing promoted or registered",
            "design": __doc__, "margin_ic": MARGIN, "seed": SEED, "holm_family": 8,
            "a1r_reproduction_families_exact": rec["reproduction_of_frozen_A1"]["families_reproduced_exactly"],
            "inputs_sha256": {k: sha((R / k).read_bytes()) for k in INPUTS},
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in CODE},
            "outcomes_read_before_freeze": "none: a1r_features.py and a1r_lineage.py read no label; the labels below are first read by stage fit/score"}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1, sort_keys=True))
    log("frozen", body["sha256"])
    return {"sha256": body["sha256"]}


def _verify() -> dict:
    prot = json.loads((OUT / "protocol.json").read_text())
    assert canon({k: v for k, v in prot.items() if k != "sha256"}) == prot["sha256"], "protocol edited"
    for k, h in prot["inputs_sha256"].items():
        assert sha((R / k).read_bytes()) == h, f"input changed: {k}"
    for m, h in prot["code_sha256"].items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    return prot


def stack_loop(A, Z, meta, only_first_block: bool = False):
    """agg_all_signals_a1.stage_fit for ALL_RIDGE and ALL_GBT, unchanged (the logit / probability heads are not needed here)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    import liquid250_benchmark_20261125 as L
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    grid = sorted(set(iv.tolist()))
    exposed = sorted({int(x) for x in meta[meta.origin.isin(L.exposed())]["i"]})
    pr, pg = np.full(len(meta), np.nan), np.full(len(meta), np.nan)
    mr = mg = None
    for n_, s in enumerate(exposed):
        if n_ % A.REFIT == 0 or mr is None:
            if only_first_block and n_ > 0:
                break
            tr_o = [j for j in grid if j + 22 <= s]
            tr = np.isin(iv, tr_o) & np.isfinite(y)
            cut = tr_o[int(0.75 * len(tr_o))]
            fit_m, val_m = tr & (iv + 22 <= cut), tr & (iv >= cut)
            lo, hi = np.nanpercentile(y[tr], [1, 99])
            yc = np.clip(y, lo, hi)
            best, bl = None, np.inf
            for a in A.ALPHAS:
                m = A.ridge(Z[fit_m], yc[fit_m], a)
                e = float(np.mean((A.rpred(m, Z[val_m]) - y[val_m]) ** 2))
                if e <= bl:
                    best, bl = a, e
            mr = A.ridge(Z[tr], yc[tr], best)
            mg = HistGradientBoostingRegressor(loss="absolute_error", **A.GBT).fit(Z[tr], yc[tr])
            log("stack refit", s)
        m = iv == s
        pr[m] = A.rpred(mr, Z[m])
        pg[m] = mg.predict(Z[m])
    return 0.5 * (pr + pg), pr, pg


def design_noind(A, X, meta, fam, names):
    Z, _ = A.design(X, meta, fam, names, list(fam))
    n_rank = len([f for g in fam for f in fam[g] if g != "CONTEXT"])
    n_ind = len([g for g in fam if g in A.STORE_ONLY + ("SECTOR", "DELIVERY")])
    return Z[:, list(range(n_rank)) + list(range(n_rank + n_ind, Z.shape[1]))]


def stage_fit() -> dict:
    import agg_all_signals_a1 as A
    import nosurv_c_a1 as NS
    import rank_obj_a1 as RO
    _verify()
    if (OUT / "fit_attempt.json").exists():
        raise SystemExit("a fit attempt was already started: refusing to repeat (see fit_attempt.json)")
    (OUT / "fit_attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}))
    A_, _, meta = RO.inputs()
    d0 = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    X0, n0 = d0["X"], list(d0["names"])
    f0 = json.loads((R / "agg-all-signals-a1/families.json").read_text())
    d1 = np.load(AR_DIR / "features_r.npz", allow_pickle=True)
    X1, n1 = d1["X"], list(d1["names"])
    f1 = json.loads((AR_DIR / "families_r.json").read_text())
    rows_r = pd.read_csv(AR_DIR / "rows_r.csv.gz")
    assert (rows_r.origin.values == meta.origin.values).all() and (rows_r.a.values == meta.a.values).all(), "A1R rows are not A1's rows"
    a1p = pd.read_csv(R / "agg-all-signals-a1/predictions.csv.gz")
    assert (a1p.a.values == meta.a.values).all()
    stack_saved = a1p.STACK.to_numpy()
    c_saved_df = pd.read_csv(R / "rank-obj-a1/predictions.csv.gz")
    c_saved = ((c_saved_df.RANK_RIDGE + c_saved_df.RANK_GBT) / 2).to_numpy()
    ns = pd.read_csv(R / "nosurv-c-a1/predictions.csv.gz")
    assert (ns.a.values == meta.a.values).all() and (ns.origin.values == meta.origin.values).all()
    # machinery checks (governing)
    Zfull0, _ = A.design(X0, meta, f0, n0, list(f0))
    chk_s, _, _ = stack_loop(A, Zfull0, meta, only_first_block=True)
    chk_c, _ = NS.loop(A_, Zfull0, meta, only_first_block=True)
    b = np.isfinite(chk_s)
    mach = {"stack_first_block_max_abs_diff": float(np.nanmax(np.abs(chk_s[b] - stack_saved[b]))),
            "c_first_block_max_abs_diff": float(np.nanmax(np.abs(chk_c[np.isfinite(chk_c)] - c_saved[np.isfinite(chk_c)]))), "rows": int(b.sum())}
    log("machinery", mach)
    if not (mach["stack_first_block_max_abs_diff"] < 1e-9 and mach["c_first_block_max_abs_diff"] < 1e-9):
        (OUT / "fit_receipt.json").write_text(json.dumps({"machinery": mach, "decision": "STOPPED: machinery check failed before any variant was fitted"}, indent=1))
        return {"stopped": mach}
    preds = {"V0_STACK": stack_saved, "V0_C": c_saved, "V1_C": ns.NOSURV_C.to_numpy()}
    Z1n = design_noind(A, X0, meta, f0, n0)
    preds["V1_STACK"], _, _ = stack_loop(A, Z1n, meta)
    Z2, _ = A.design(X1, meta, f1, n1, list(f1))
    preds["V2_STACK"], _, _ = stack_loop(A, Z2, meta)
    preds["V2_C"], _ = NS.loop(A_, Z2, meta)
    Z3 = design_noind(A, X1, meta, f1, n1)
    preds["V3_STACK"], _, _ = stack_loop(A, Z3, meta)
    preds["V3_C"], _ = NS.loop(A_, Z3, meta)
    df = pd.DataFrame({"origin": meta.origin, "a": meta.a, **preds})
    tmp = OUT / "predictions.csv.gz.tmp"
    df.to_csv(tmp, index=False, compression="gzip")
    tmp.rename(OUT / "predictions.csv.gz")
    (OUT / "fit_receipt.json").write_text(json.dumps({"machinery": mach, "variants": sorted(preds), "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                                      "predictions_sha256": sha((OUT / "predictions.csv.gz").read_bytes())}, indent=1))
    return {"machinery": mach, "variants": sorted(preds)}


def _spear(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy())[0, 1])


def stage_score() -> dict:
    from app.forecast import costs as CO
    from app.forecast import inference as INF
    from app.forecast.research import holm
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    prot = _verify()
    fr = json.loads((OUT / "fit_receipt.json").read_text())
    assert sha((OUT / "predictions.csv.gz").read_bytes()) == fr["predictions_sha256"], "predictions changed after the fit"
    _, _, meta = RO.inputs()
    P = pd.read_csv(OUT / "predictions.csv.gz")
    rows_r = pd.read_csv(AR_DIR / "rows_r.csv.gz")
    d0 = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    X0, n0 = d0["X"], list(d0["names"])
    cols = sorted(c for c in P.columns if c[:2] in ("V0", "V1", "V2", "V3"))
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    grid = sorted(set(iv.tolist()))
    exposed = sorted({int(x) for x in meta[meta.origin.isin(L.exposed())]["i"]})
    pool = {j: y[(iv == j) & np.isfinite(y)] for j in grid}
    hm = L.matured_median({j: np.log1p(v / 100.0) for j, v in pool.items()}, grid)
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    mom, liq = X0[:, n0.index("mom12_1")], X0[:, n0.index("log_traded_value")]
    sp = rows_r.store_present.to_numpy()
    per = {k: [] for k in ["origin"] + [f"ic_{c}" for c in cols + ["MOM12_1"]] + [f"top20_{c}" for c in cols + ["MOM12_1"]] + [f"turn_{c}" for c in cols + ["MOM12_1"]]
           + [f"mae_{c}" for c in cols if c.endswith("STACK")] + ["mae_MEDIAN"] + [f"icliq{t}_{c}" for t in range(3) for c in cols + ["MOM12_1"]]
           + [f"icsp_{c}" for c in cols] + [f"icsa_{c}" for c in cols] + [f"plc_{c}" for c in cols] + ["plc_REAL"]}
    prev = {}
    for s in exposed:
        m = (iv == s) & np.isfinite(y)
        if m.sum() < 40 or s not in hm:
            continue
        yy, med, names_ = y[m], hm[s][0], meta["a"].to_numpy()[m]
        per["origin"].append(meta["origin"].to_numpy()[m][0])
        per["mae_MEDIAN"].append(float(np.abs(yy - med).mean()))
        lq = liq[m]
        terc = pd.Series(lq).rank(pct=True).to_numpy()
        tbin = np.where(terc <= 1 / 3, 0, np.where(terc <= 2 / 3, 1, 2))
        real_pct = pd.Series(yy).rank(pct=True).to_numpy()
        absent = ~sp[m]
        per["plc_REAL"].append(float(real_pct[absent].mean()) if absent.any() else np.nan)
        for c in cols + ["MOM12_1"]:
            f = (mom if c == "MOM12_1" else P[c].to_numpy())[m]
            ok = np.isfinite(f)
            per[f"ic_{c}"].append(_spear(f[ok], yy[ok]))
            top = np.argsort(-np.where(ok, f, -np.inf), kind="mergesort")[:20]
            per[f"top20_{c}"].append(float(yy[top].mean() - yy.mean()))
            ids = set(names_[top].tolist())
            per[f"turn_{c}"].append(1.0 - len(ids & prev.get(c, set())) / 20.0 if c in prev else np.nan)
            prev[c] = ids
            for t in range(3):
                mt = ok & (tbin == t)
                per[f"icliq{t}_{c}"].append(_spear(f[mt], yy[mt]) if mt.sum() > 10 else np.nan)
            if c == "MOM12_1":
                continue
            if c.endswith("STACK"):
                per[f"mae_{c}"].append(float(np.abs(yy - f).mean()))
            ms, ma = ok & ~absent, ok & absent
            per[f"icsp_{c}"].append(_spear(f[ms], yy[ms]) if ms.sum() > 10 else np.nan)
            per[f"icsa_{c}"].append(_spear(f[ma], yy[ma]) if ma.sum() > 10 else np.nan)
            per[f"plc_{c}"].append(float(pd.Series(f).rank(pct=True).to_numpy()[absent].mean()) if absent.any() else np.nan)
    D = pd.DataFrame(per).set_index("origin")

    def stat(v: pd.Series) -> dict:
        x = v.dropna()
        a = x.to_numpy()
        lo, hi = INF.block_ci_mean(a, 0.95, 26, 4000, seed=SEED)
        cs = INF.conservative_stack(a, seed=SEED)
        yrs = x.groupby(lambda o: str(o)[:4]).mean()
        return {"mean": float(a.mean()), "ci95": [float(lo), float(hi)], "p_conservative": float(cs["p_max"]), "origins": int(len(a)),
                "pos_origin_share": float((a > 0).mean()), "pos_year_share": float((yrs > 0).mean())}
    absolute = {c: stat(D[f"ic_{c}"]) for c in cols + ["MOM12_1"]}
    con = {}
    for k in ("STACK", "C"):
        v = {j: D[f"ic_V{j}_{k}"] for j in range(4)}
        con[f"P1_missingness_on_original_{k}"] = v[1] - v[0]
        con[f"P2_reconstruction_with_indicators_{k}"] = v[2] - v[0]
        con[f"P3_reconstruction_without_indicators_{k}"] = v[3] - v[1]
        con[f"P4_interaction_{k}"] = (v[3] - v[2]) - (v[1] - v[0])
    contrasts = {c: stat(sr) for c, sr in con.items()}
    keys = list(contrasts)
    adj = holm([contrasts[c]["p_conservative"] for c in keys])
    for c, hp in zip(keys, adj):
        est = contrasts[c]["mean"]
        contrasts[c]["holm_p"] = float(hp)
        contrasts[c]["reading"] = "MATERIAL" if hp < 0.05 and abs(est) >= MARGIN else ("ESTABLISHED" if hp < 0.05 else "NOT_DISTINGUISHABLE")
    incr_vs_mom = {c: stat(D[f"ic_{c}"] - D["ic_MOM12_1"]) for c in cols}
    top20 = {c: {"gross_excess": stat(D[f"top20_{c}"]), "net_excess_full_turnover": stat(D[f"top20_{c}"] - rt), "mean_turnover": float(D[f"turn_{c}"].mean())}
             for c in cols + ["MOM12_1"]}
    point = {c: {"mae": float(D[f"mae_{c}"].mean()), "gain_vs_matured_median": stat(D["mae_MEDIAN"] - D[f"mae_{c}"])} for c in cols if c.endswith("STACK")}
    point["MEDIAN"] = {"mae": float(D["mae_MEDIAN"].mean())}
    liqt = {c: {f"tercile_{t}": float(D[f"icliq{t}_{c}"].mean()) for t in range(3)} for c in cols + ["MOM12_1"]}
    diag = {c: {"store_present_ic": float(D[f"icsp_{c}"].mean()), "store_absent_ic": float(D[f"icsa_{c}"].mean()),
                "store_absent_mean_pred_pct": float(D[f"plc_{c}"].mean())} for c in cols}
    res = {"protocol": prot["sha256"], "grade": "EXPLORATORY_HISTORICAL", "machinery": fr["machinery"], "origins": int(len(D)), "round_trip_pct": rt,
           "absolute_ic": absolute, "contrasts": contrasts, "increment_over_mom12_1": incr_vs_mom, "top20": top20, "point_stack": point, "ic_by_liquidity_tercile": liqt,
           "diagnostic_by_store_membership (not causal)": diag, "store_absent_mean_realised_pct": float(D["plc_REAL"].mean()),
           "scored_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    D.to_csv(OUT / "per_origin.csv.gz")
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str))
    return {k: res[k] for k in ("absolute_ic", "contrasts")}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "protocol"
    out = {"protocol": stage_protocol, "fit": stage_fit, "score": stage_score}[cmd]()
    print(json.dumps(out, indent=1, default=str))
