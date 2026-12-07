#!/usr/bin/env python3
"""NOSURV_C_A1: the ONE predictive rehabilitation experiment of the post-consolidation cycle (2 Dec 2026). EXPLORATORY_HISTORICAL (all 407 origins exposed).

Why (missingness-d2, outcome-blind for the current origin; historical characterisation on exposed rows): A1's design gives each store-only family
(EARNINGS, ANNOUNCEMENTS, INSIDER, ORDERS) and SECTOR/DELIVERY a 'wholly missing' indicator. Store membership is TODAY's 499-name list, so in history the
absent rows are mostly issuers that later left the index; they realised lower returns (mean within-origin rank 0.42-0.48 in 2019-24, 0.50-0.52 in 2025-26)
and the models learned a large penalty (ridge -0.09..-0.12 pp per indicator vs median |rank coef| 0.02 pp). C places such rows at percentile 0.28 vs a
realised 0.46. On store-present rows C's IC is 0.044 (headline 0.062). For CURRENT names outside the store the penalty carries no information.
Mechanism: C exactly (rank_obj_a1: date-balanced centred-rank target, weighted ridge with alpha on the last 25% of training origins, GBT, raw mean,
refit every 13 exposed origins, labels matured j + 22 <= s) with the six missing-indicator columns REMOVED from the design (missing ranks stay 0 = neutral).
Primary (non-inferiority on the population the indicators cannot help): mean over origins of IC(NOSURV_C) - IC(C) on STORE-PRESENT rows.
  NON_INFERIOR if its one-sided 95% lower bound > -0.010; INFERIOR if its one-sided 95% upper bound < -0.010; otherwise INCONCLUSIVE.
Secondary (descriptive): mean full-cross-section percentile of store-missing rows vs their realised percentile (calibration of placement), the within-group
IC on store-missing rows, full-population IC.
Governing control: machinery check: the indicator-ful design through this code must reproduce saved C on the first refit block (< 1e-9), else STOP.

    nosurv_c_a1.py protocol | run"""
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
OUT = R / "nosurv-c-a1"
SEED = 20261202
MARGIN = 0.010


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def loop(A, Z, meta, only_first_block: bool = False):
    """rank_obj_a1.loop (rank_obj=True, with_gbt=True), unchanged; the design matrix Z decides the variant."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    grid = sorted(set(iv.tolist()))
    gpos = {g: k for k, g in enumerate(grid)}
    exposed = sorted({int(x) for x in meta[meta.origin.isin(L.exposed())]["i"]})
    yr = RO.centred_rank_by_origin(y, iv)
    nper = pd.Series(iv).map(pd.Series(iv).value_counts()).to_numpy().astype(float)
    w_base = 1.0 / nper
    rng = np.random.default_rng(SEED)
    pr, pg = np.full(len(meta), np.nan), np.full(len(meta), np.nan)
    mr = mg = None
    fits = []
    for n_, s in enumerate(exposed):
        if n_ % A.REFIT == 0 or mr is None:
            if only_first_block and n_ > 0:
                break
            tr_o = [j for j in grid if j + 22 <= s]
            w_all = w_base
            tr = np.isin(iv, tr_o) & np.isfinite(y)
            cut = tr_o[int(0.75 * len(tr_o))]
            fit_m, val_m = tr & (iv + 22 <= cut), tr & (iv >= cut)
            best, bl = None, np.inf
            for a in A.ALPHAS:
                m = RO.wridge(Z[fit_m], yr[fit_m], w_all[fit_m], a)
                e = float(np.sum(w_all[val_m] * (A.rpred(m, Z[val_m]) - yr[val_m]) ** 2))
                if e <= bl:
                    best, bl = a, e
            mr = RO.wridge(Z[tr], yr[tr], w_all[tr], best)
            mg = HistGradientBoostingRegressor(loss="squared_error", **A.GBT).fit(Z[tr], yr[tr], sample_weight=w_all[tr] / w_all[tr].mean())
            ess = float(w_all[tr].sum() ** 2 / (w_all[tr] ** 2).sum())
            fits.append({"refit_origin": int(s), "alpha": best, "train_rows": int(tr.sum()), "effective_rows": ess})
            log("refit", s, "alpha", best, "ess", round(ess))
        m = iv == s
        pr[m] = A.rpred(mr, Z[m])
        pg[m] = mg.predict(Z[m])
    return 0.5 * (pr + pg), fits


def design_variant(A, X, meta, fam, names, with_indicators: bool):
    Z, nz = A.design(X, meta, fam, names, list(fam))
    if with_indicators:
        return Z
    n_rank = len([f for g in fam for f in fam[g] if g != "CONTEXT"])
    n_ind = len([g for g in fam if g in A.STORE_ONLY + ("SECTOR", "DELIVERY")])
    keep = list(range(n_rank)) + list(range(n_rank + n_ind, Z.shape[1]))           # drop exactly the missing-indicator columns
    return Z[:, keep]


def store_missing(X, names, fam) -> np.ndarray:
    return (~np.isfinite(X[:, [names.index(f) for f in fam["ANNOUNCEMENTS"]]])).all(1)


def stage_protocol() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "protocol.json"
    if p.exists():
        raise SystemExit("protocol already frozen")
    body = {"study": "NOSURV_C_A1", "frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "script_sha256": sha(Path(__file__).read_bytes()),
            "seed": SEED, "margin_ic": MARGIN, "population": "TR_LIQ250_BENCHMARK_V2, 407 exposed origins, labels v2 (y = 100 expm1(v2))",
            "store_missing_definition": "every A1 ANNOUNCEMENTS feature non-finite for the row (the store-only gating of agg_all_signals_a1.stage_features)",
            "comparator": "C = saved rank-obj-a1 RANK_RIDGE/RANK_GBT raw mean",
            "primary": "mean over origins of Spearman IC(NOSURV_C) - IC(C) computed on STORE-PRESENT rows only; 26-origin block bootstrap",
            "decision": "NON_INFERIOR if one-sided 95% lower > -0.010; INFERIOR if one-sided 95% upper < -0.010; else INCONCLUSIVE (EXPLORATORY_HISTORICAL)",
            "secondary": ["mean full-cross-section percentile of store-missing rows vs their realised percentile, NOSURV_C and C", "within-store-missing IC", "full-population IC"],
            "governing_control": "machinery check: with indicators, the first refit block reproduces saved C to < 1e-9, else STOP before scoring",
            "inputs_sha256": {str(f.relative_to(R)): sha(f.read_bytes()) for f in (R / "agg-all-signals-a1/features.npz", R / "agg-all-signals-a1/rows.csv.gz",
                                                                                   R / "rank-obj-a1/predictions.csv.gz", R / "benchmark-verify-20261125/labels-v2.csv.gz")},
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("rank_obj_a1.py", "agg_all_signals_a1.py", "liquid250_benchmark_20261125.py")}}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1, sort_keys=True))
    log("frozen", body["sha256"])
    return body


def stage_run() -> dict:
    from app.forecast import inference as INF
    import rank_obj_a1 as RO
    prot = json.loads((OUT / "protocol.json").read_text())
    assert canon({k: v for k, v in prot.items() if k != "sha256"}) == prot["sha256"], "protocol edited"
    assert sha(Path(__file__).read_bytes()) == prot["script_sha256"], "script changed after the freeze"
    for k, h in prot["inputs_sha256"].items():
        assert sha((R / k).read_bytes()) == h, f"input changed: {k}"
    for m, h in prot["code_sha256"].items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    if (OUT / "attempt.json").exists():
        raise SystemExit("an attempt was already started: refusing to repeat (see attempt.json)")
    (OUT / "attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "protocol": prot["sha256"]}))
    A, _, meta = RO.inputs()
    d = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    fam = json.loads((R / "agg-all-signals-a1/families.json").read_text())
    saved = pd.read_csv(R / "rank-obj-a1/predictions.csv.gz")
    assert (saved.origin.values == meta.origin.values).all() and (saved.a.values == meta.a.values).all(), "row keys differ from the saved C file"
    c_saved = ((saved.RANK_RIDGE + saved.RANK_GBT) / 2).to_numpy()
    Zfull = design_variant(A, X, meta, fam, names, True)
    flat, _ = loop(A, Zfull, meta, only_first_block=True)
    blk = np.isfinite(flat)
    diff = float(np.nanmax(np.abs(flat[blk] - c_saved[blk])))
    log("machinery check max abs diff", diff, "rows", int(blk.sum()))
    if not diff < 1e-9:
        res = {"protocol": prot["sha256"], "machinery_check_max_abs_diff": diff, "decision": "STOPPED: machinery check failed before scoring"}
        (OUT / "results.json").write_text(json.dumps(res, indent=1))
        return res
    Zns = design_variant(A, X, meta, fam, names, False)
    ns, fits = loop(A, Zns, meta)
    sm = store_missing(X, names, fam)
    pred = pd.DataFrame({"origin": meta.origin, "a": meta.a, "C": c_saved, "NOSURV_C": ns, "store_missing": sm})
    tmp = OUT / "predictions.csv.gz.tmp"
    pred.to_csv(tmp, index=False, compression="gzip")
    tmp.rename(OUT / "predictions.csv.gz")
    x = pred.assign(y=meta["y"].to_numpy())
    x = x[np.isfinite(x.y) & np.isfinite(x.NOSURV_C)]

    def ic(df, col):
        return pd.Series({o: float(np.corrcoef(g[col].rank(), g.y.rank())[0, 1]) for o, g in df.groupby("origin") if len(g) > 10}).sort_index()

    def st(sr):
        s_ = sr.dropna().to_numpy()
        lo, hi = INF.block_ci_mean(s_, 0.95, 26, 4000)
        lo90, hi90 = INF.block_ci_mean(s_, 0.90, 26, 4000)
        return {"mean": float(s_.mean()), "ci95": [float(lo), float(hi)], "one_sided_95_lower": float(lo90), "one_sided_95_upper": float(hi90), "n": int(len(s_)), "positive_share": float((s_ > 0).mean())}
    pres = x[~x.store_missing]
    g = ic(pres, "NOSURV_C") - ic(pres, "C")
    res = {"protocol": prot["sha256"], "machinery_check_max_abs_diff": diff, "origins": int(x.origin.nunique()),
           "ic_store_present": {"C": st(ic(pres, "C")), "NOSURV_C": st(ic(pres, "NOSURV_C"))}, "primary_diff_store_present": st(g),
           "ic_full": {"C": st(ic(x, "C")), "NOSURV_C": st(ic(x, "NOSURV_C"))},
           "ic_within_store_missing": {"C": st(ic(x[x.store_missing], "C")), "NOSURV_C": st(ic(x[x.store_missing], "NOSURV_C"))}, "fits": fits,
           "predictions_sha256": sha((OUT / "predictions.csv.gz").read_bytes())}
    for col in ("C", "NOSURV_C"):
        pct = x.groupby("origin")[col].rank(pct=True)
        yr = x.groupby("origin").y.rank(pct=True)
        res[f"placement_store_missing_{col}"] = {"mean_pct": float(pct[x.store_missing].mean()), "realised_mean_pct": float(yr[x.store_missing].mean()),
                                                   "mean_pct_2025_26": float(pct[x.store_missing & (x.origin >= "2025")].mean()), "realised_2025_26": float(yr[x.store_missing & (x.origin >= "2025")].mean())}
    gp = res["primary_diff_store_present"]
    dec = "NON_INFERIOR" if gp["one_sided_95_lower"] > -MARGIN else ("INFERIOR" if gp["one_sided_95_upper"] < -MARGIN else "INCONCLUSIVE")
    res.update(decision=dec, completed_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    tmp = OUT / "results.json.tmp"
    tmp.write_text(json.dumps(res, indent=1, sort_keys=True))
    tmp.rename(OUT / "results.json")
    log("decision", dec)
    return res


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "protocol":
        stage_protocol()
    elif cmd == "run":
        print(json.dumps({k: v for k, v in stage_run().items() if k != "fits"}, indent=1, default=str))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
