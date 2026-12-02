#!/usr/bin/env python3
"""RECENCY_C_A1: the ONE new modelling mechanism of the 2 Dec 2026 consolidation cycle. EXPLORATORY_HISTORICAL (all 407 origins are exposed).

Why it is new and why it is justified (consolidation diagnosis, as corrected by the independent quant review):
  * hindsight per-year rank fits reach IC ~0.09 net of fitting inflation vs ~0.05-0.07 pooled, so the optimal weights move over time;
  * the only past-only test so far used a ONE-YEAR window (0.016: too few rows); no study has weighted the EXPANDING window towards recent origins.
  * prior studies trained every model with equal weight on all matured history (A1, RANK_OBJ_A1, TRADE_STRUCTURE_A1); none used recency weighting.
Mechanism: C exactly (rank_obj_a1: date-balanced centred-rank target, weighted ridge with alpha chosen on the last 25% of the training origins, GBT on the same
target, raw mean, refit every 13 exposed origins, labels matured j + 22 <= s), with every training row's weight multiplied by 0.5 ** (age / HALF_LIFE), age =
number of grid origins between the row's origin and the refit origin. HALF_LIFE = 156 weekly origins (3 years), fixed before any run, not tuned.
Control (governs qualification): PLACEBO = the same multiset of recency factors randomly permuted across training origins (same effective sample size, no
recency). If the placebo's gain over C is not null (one-sided 95% upper > 0.010 or lower > 0), the result is INVALID.
Decision (v11-style, frozen): FUTILE if the one-sided 95% upper bound of RECENCY_C - C < 0.010; PROMISING_EXPLORATORY if the one-sided 95% lower bound > 0;
otherwise INCONCLUSIVE. Planning MDE for close variants ~0.014-0.018 (consolidation scoreboard), so INCONCLUSIVE is the most likely outcome; the run is cheap.
Machinery check before scoring: with HALF_LIFE = inf the first refit block must reproduce the saved C predictions (max abs diff < 1e-9).

    recency_c_a1.py protocol | run"""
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
OUT = R / "recency-c-a1"
HALF_LIFE = 156.0
SEED = 20261202
MARGIN = 0.010


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def loop(A, Z, meta, recency: str, half_life: float, only_first_block: bool = False):
    """rank_obj_a1.loop (rank_obj=True, with_gbt=True) with a recency factor on the training weights. recency: 'flat' | 'recency' | 'placebo'."""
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
            age = {j: gpos[s] - gpos[j] for j in tr_o}
            fac = {j: (0.5 ** (age[j] / half_life) if np.isfinite(half_life) else 1.0) for j in tr_o}
            if recency == "placebo":
                vals = np.array([fac[j] for j in tr_o])
                fac = dict(zip(tr_o, rng.permutation(vals)))
            f_row = pd.Series(iv).map(fac).fillna(0.0).to_numpy()
            w_all = w_base * f_row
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
            log(recency, "refit", s, "alpha", best, "ess", round(ess))
        m = iv == s
        pr[m] = A.rpred(mr, Z[m])
        pg[m] = mg.predict(Z[m])
    return 0.5 * (pr + pg), fits


def stage_protocol() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "protocol.json"
    if p.exists():
        raise SystemExit("protocol already frozen")
    body = {"study": "RECENCY_C_A1", "frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "script_sha256": sha(Path(__file__).read_bytes()),
            "half_life_origins": HALF_LIFE, "seed": SEED, "margin_ic": MARGIN, "population": "TR_LIQ250_BENCHMARK_V2, 407 exposed origins, labels v2 (y = 100 expm1(v2))",
            "comparator": "C = saved rank-obj-a1 RANK_RIDGE/RANK_GBT raw mean", "primary": "mean over origins of Spearman IC(RECENCY_C) - IC(C), 26-origin block bootstrap",
            "control": "PLACEBO (permuted recency factors) must be null: one-sided 95% upper of PLACEBO - C <= 0.010 and lower <= 0, else INVALID",
            "decision": "FUTILE if one-sided 95% upper < 0.010; PROMISING_EXPLORATORY if one-sided 95% lower > 0; else INCONCLUSIVE (all EXPLORATORY_HISTORICAL)",
            "machinery_check": "HALF_LIFE=inf, first refit block reproduces saved C to < 1e-9, else stop before scoring",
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
    A, Z, meta = RO.inputs()
    saved = pd.read_csv(R / "rank-obj-a1/predictions.csv.gz")
    assert (saved.origin.values == meta.origin.values).all() and (saved.a.values == meta.a.values).all(), "row keys differ from the saved C file"
    c_saved = ((saved.RANK_RIDGE + saved.RANK_GBT) / 2).to_numpy()
    flat, _ = loop(A, Z, meta, "flat", float("inf"), only_first_block=True)
    blk = np.isfinite(flat)
    diff = float(np.nanmax(np.abs(flat[blk] - c_saved[blk])))
    log("machinery check max abs diff", diff, "rows", int(blk.sum()))
    if not diff < 1e-9:
        res = {"protocol": prot["sha256"], "machinery_check_max_abs_diff": diff, "decision": "STOPPED: machinery check failed before scoring"}
        (OUT / "results.json").write_text(json.dumps(res, indent=1))
        return res
    rec, fits_r = loop(A, Z, meta, "recency", HALF_LIFE)
    pla, fits_p = loop(A, Z, meta, "placebo", HALF_LIFE)
    pred = pd.DataFrame({"origin": meta.origin, "a": meta.a, "C": c_saved, "RECENCY_C": rec, "PLACEBO": pla})
    tmp = OUT / "predictions.csv.gz.tmp"
    pred.to_csv(tmp, index=False, compression="gzip")
    tmp.rename(OUT / "predictions.csv.gz")
    x = pred.assign(y=meta["y"].to_numpy())
    x = x[np.isfinite(x.y) & np.isfinite(x.RECENCY_C)]

    def ic(col):
        return pd.Series({o: float(np.corrcoef(g[col].rank(), g.y.rank())[0, 1]) for o, g in x.groupby("origin")}).sort_index()
    ics = {k: ic(k) for k in ("C", "RECENCY_C", "PLACEBO")}

    def st(sr):
        s = sr.to_numpy()
        lo, hi = INF.block_ci_mean(s, 0.95, 26, 4000)
        lo90, hi90 = INF.block_ci_mean(s, 0.90, 26, 4000)
        return {"mean": float(s.mean()), "ci95": [float(lo), float(hi)], "one_sided_95_lower": float(lo90), "one_sided_95_upper": float(hi90),
                "p_conservative": float(INF.conservative_stack(s, n_boot=1500, block_len=26)["p_max"]), "n": int(len(s)), "positive_share": float((s > 0).mean())}
    g, gp = ics["RECENCY_C"] - ics["C"], ics["PLACEBO"] - ics["C"]
    res = {"protocol": prot["sha256"], "machinery_check_max_abs_diff": diff, "origins": int(len(g)), "ic": {k: st(v) for k, v in ics.items()},
           "gain_primary": st(g), "placebo_gain": st(gp), "by_year_gain": {int(k): round(float(v), 4) for k, v in g.groupby(pd.to_datetime(g.index).year).mean().items()},
           "fits": {"recency": fits_r, "placebo": fits_p}, "predictions_sha256": sha((OUT / "predictions.csv.gz").read_bytes())}
    pg_ = res["placebo_gain"]
    control_ok = pg_["one_sided_95_upper"] <= MARGIN and pg_["one_sided_95_lower"] <= 0
    gp_ = res["gain_primary"]
    if not control_ok:
        dec = "INVALID (placebo control not null)"
    elif gp_["one_sided_95_upper"] < MARGIN:
        dec = "FUTILE"
    elif gp_["one_sided_95_lower"] > 0:
        dec = "PROMISING_EXPLORATORY"
    else:
        dec = "INCONCLUSIVE"
    res.update(control_passed=bool(control_ok), decision=dec, completed_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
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
