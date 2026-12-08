#!/usr/bin/env python3
"""REQUAL_PRICE_20261209: the ONE controlled market-history requalification experiment (release directive of 9 Dec 2026, Part VI s18), justified by the
frozen materiality protocol (0c97e1c0…: M1, M2 and M3 all MATERIAL; research/release-20261209/reconstruction-impact/impact.json). POST_HOC,
EXPLORATORY_HISTORICAL: all 407 benchmark origins are exposed; no protected outcome (2026-11-02 reserve or later) is read.

Representations (features built by A1's UNCHANGED code on the MATCHED frozen issuance; reconstruction_impact_20261209.py):
  A  the registered exchange-archive panel, rebuilt from current sources (work_A)
  B  the economically reconstructed panel (19 special sessions + 27 provider-missing regular sessions restored; Bc split/bonus and quantity-inferred share
     changes adjusted), same feature calendar, same lookbacks (work_B)
Held fixed: identities, origins (407 exposed), the H20 target and labels (TR_LIQ250_BENCHMARK_V2 labels via the frozen A1 meta), entry/exit, the 22-session
training embargo, learner configurations, the 13-origin refit schedule, metrics and margins.
Models, each on A and on B: STACK (A1 ALL_RIDGE + ALL_GBT, a1r_attribution.stack_loop), C (rank-trained, nosurv_c_a1.loop on the full design),
PRICE_RIDGE (the ridge member of stack_loop on the PRICE family alone), MOM12_1 (the feature). References: matured median and zero (point MAE).
V4 is NOT refit (its A1R2 inputs are not rebuilt on B): its saved predictions are reported beside A as the existing exploratory reference only.
Population: the matched training population. The eligibility change (B admits 4,135 roster rows A excluded, and excludes 338 A admitted) is reported as
coverage only: those rows carry no benchmark label, so no model is scored on them.

Decision (fixed here, before any fit): per-origin Spearman IC, paired B - A, 95% block bootstrap (block 26, 4000 resamples, seed 20261209):
  B_IMPROVES          both STACK and C lower bounds > 0
  B_WORSENS           both STACK and C upper bounds < 0
  NOT_DISTINGUISHABLE otherwise
  A useful improvement additionally needs a mean gain >= 0.010 (the programme's standing IC margin). Whatever the verdict, no registered model changes:
  using B in a registered study needs a new registration and the owner's authorisation.

    requal_20261209.py protocol | fit | score"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
REL = RES / "release-20261209"
IMP = REL / "reconstruction-impact"
OUT = REL / "requal-20261209"
SEED = 20261209
CODE = ("requal_20261209.py", "reconstruction_impact_20261209.py", "price_reference_20261209.py", "a1r_attribution.py", "nosurv_c_a1.py", "agg_all_signals_a1.py")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def _inputs() -> dict:
    return {f"{w}/{f}": sha((IMP / w / f).read_bytes()) for w in ("work_A", "work_B") for f in ("features.npz", "rows.csv.gz", "families.json")} | \
           {"impact.json": sha((IMP / "impact.json").read_bytes()), "materiality-protocol.json": sha((REL / "materiality-protocol.json").read_bytes())}


def protocol() -> dict:
    p = OUT / "protocol.json"
    if p.exists():
        raise SystemExit("protocol exists; never rewritten")
    OUT.mkdir(parents=True, exist_ok=True)
    body = {"study": "REQUAL_PRICE_20261209", "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "state_at_recording": "no model has been fitted on B; no IC, MAE or return of any B prediction exists", "inputs_sha256": _inputs(),
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in CODE}, "seed": SEED}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"]}


def _verify() -> dict:
    a = json.loads((OUT / "protocol.json").read_text())
    assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "protocol edited"
    assert _inputs() == a["inputs_sha256"], "inputs changed"
    for m, h in a["code_sha256"].items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    return a


def _aligned():
    """work rows in the matched order of the frozen A1 meta (labels); asserts the alignment."""
    import rank_obj_a1 as RO
    _, _, meta = RO.inputs()
    mA, mB = (pd.read_csv(IMP / w / "rows.csv.gz") for w in ("work_A", "work_B"))
    assert len(mA) == len(meta) == len(mB) and (mA.origin.values == meta.origin.values).all() and (mB.origin.values == meta.origin.values).all()
    assert (mA.a.values == mB.a.values).all()
    return meta


def fit() -> dict:
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import nosurv_c_a1 as NS
    _verify()
    if (OUT / "fit_attempt.json").exists():
        raise SystemExit("a fit attempt was already started")
    (OUT / "fit_attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}))
    meta = _aligned()
    cols = {"origin": meta.origin, "a_frozen": meta.a}
    for rep in ("A", "B"):
        d = np.load(IMP / f"work_{rep}" / "features.npz", allow_pickle=True)
        X, names = d["X"], list(d["names"])
        fam = json.loads((IMP / f"work_{rep}" / "families.json").read_text())
        Z, _ = A.design(X, meta, fam, names, list(fam))
        s, _, _ = AT.stack_loop(A, Z, meta)
        c, _ = NS.loop(A, Z, meta)
        Zp, _ = A.design(X, meta, {"PRICE": fam["PRICE"]}, names, ["PRICE"])
        _, pr, _ = AT.stack_loop(A, Zp, meta)
        cols |= {f"STACK_{rep}": s, f"C_{rep}": c, f"PRICE_RIDGE_{rep}": pr, f"MOM12_1_{rep}": X[:, names.index("mom12_1")]}
    P = pd.DataFrame(cols)
    P.to_csv(OUT / "predictions.csv.gz", index=False, compression="gzip")
    rec = {"finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "predictions_sha256": sha((OUT / "predictions.csv.gz").read_bytes())}
    (OUT / "fit_receipt.json").write_text(json.dumps(rec, indent=1))
    return rec


def score() -> dict:
    from scipy.stats import spearmanr
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    from app.forecast import costs as CO
    from app.forecast import inference as INF
    a = _verify()
    rec = json.loads((OUT / "fit_receipt.json").read_text())
    assert sha((OUT / "predictions.csv.gz").read_bytes()) == rec["predictions_sha256"]
    meta = _aligned()
    P = pd.read_csv(OUT / "predictions.csv.gz")
    v4 = pd.read_csv(RES / "a1r-attribution-20261208" / "predictions_v4.csv.gz")
    P = P.merge(v4.rename(columns={"a": "a_frozen"}), on=["origin", "a_frozen"], how="left")
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    d = np.load(IMP / "work_A" / "features.npz", allow_pickle=True)
    ltv = d["X"][:, list(d["names"]).index("log_traded_value")]
    grid = sorted(set(iv.tolist()))
    exposed = sorted({int(x) for x in meta[meta.origin.isin(L.exposed())]["i"]})
    pool_log = {j: np.log1p(y[(iv == j) & np.isfinite(y)] / 100.0) for j in grid}
    hm = L.matured_median(pool_log, grid)
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    models = [f"{m}_{r}" for m in ("STACK", "C", "PRICE_RIDGE", "MOM12_1") for r in ("A", "B")] + ["V4_STACK", "V4_C"]
    per = {k: [] for k in ["mae_MEDIAN", "mae_ZERO"] + [f"{p}_{m}" for m in models for p in ("ic", "top20", "icliq", "icill")] +
           [f"mae_{m}" for m in ("STACK_A", "STACK_B", "PRICE_RIDGE_A", "PRICE_RIDGE_B")] + ["stab_STACK", "stab_C", "turn_STACK_A", "turn_STACK_B"]}
    prev_top = {}
    for s in exposed:
        m = (iv == s) & np.isfinite(y)
        if m.sum() < 40 or s not in hm:
            continue
        yy, med = y[m], hm[s][0]
        per["mae_MEDIAN"].append(float(np.abs(yy - med).mean()))
        per["mae_ZERO"].append(float(np.abs(yy).mean()))
        liq = ltv[m] >= np.nanmedian(ltv[m])
        for k in models:
            f = P[k].to_numpy()[m]
            ok = np.isfinite(f)
            per[f"ic_{k}"].append(float(spearmanr(f[ok], yy[ok]).correlation))
            top = np.argsort(-np.where(ok, f, -np.inf), kind="mergesort")[:20]
            per[f"top20_{k}"].append(float(yy[top].mean() - yy.mean()))
            for lab, g in (("icliq", liq & ok), ("icill", ~liq & ok)):
                per[f"{lab}_{k}"].append(float(spearmanr(f[g], yy[g]).correlation))
            if k in ("STACK_A", "STACK_B"):
                ids = set(P["a_frozen"].to_numpy()[m][top].tolist())
                per[f"turn_{k}"].append(np.nan if k not in prev_top else 1 - len(ids & prev_top[k]) / 20)
                prev_top[k] = ids
        for k in ("STACK_A", "STACK_B", "PRICE_RIDGE_A", "PRICE_RIDGE_B"):
            per[f"mae_{k}"].append(float(np.abs(yy - P[k].to_numpy()[m]).mean()))
        for k in ("STACK", "C"):
            per[f"stab_{k}"].append(float(spearmanr(P[f"{k}_A"].to_numpy()[m], P[f"{k}_B"].to_numpy()[m]).correlation))
    D = {k: np.array(v, float) for k, v in per.items()}

    def stat(x):
        x = x[np.isfinite(x)]
        lo, hi = INF.block_ci_mean(x, 0.95, 26, 4000, seed=SEED)
        return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)], "n": int(len(x))}
    prim = {k: stat(D[f"ic_{k}_B"] - D[f"ic_{k}_A"]) for k in ("STACK", "C")}
    if prim["STACK"]["ci95"][0] > 0 and prim["C"]["ci95"][0] > 0:
        verdict = "B_IMPROVES"
    elif prim["STACK"]["ci95"][1] < 0 and prim["C"]["ci95"][1] < 0:
        verdict = "B_WORSENS"
    else:
        verdict = "NOT_DISTINGUISHABLE"
    useful = verdict == "B_IMPROVES" and min(prim["STACK"]["mean"], prim["C"]["mean"]) >= 0.010
    res = {"protocol": a["sha256"], "grade": "POST_HOC, EXPLORATORY_HISTORICAL (407 exposed origins)", "origins": int(len(D["mae_MEDIAN"])),
           "primary_B_minus_A_ic": prim, "decision": verdict, "useful_improvement_margin_0.010": useful,
           "ic": {k: stat(D[f"ic_{k}"]) for k in models},
           "secondary_B_minus_A_ic": {k: stat(D[f"ic_{k}_B"] - D[f"ic_{k}_A"]) for k in ("PRICE_RIDGE", "MOM12_1")},
           "increment_over_momentum": {f"{k}_{r}": stat(D[f"ic_{k}_{r}"] - D[f"ic_MOM12_1_{r}"]) for k in ("STACK", "C") for r in ("A", "B")},
           "mae_pp": {k.replace("mae_", ""): float(np.nanmean(v)) for k, v in D.items() if k.startswith("mae_")},
           "mae_gain_vs_median": {k: stat(D["mae_MEDIAN"] - D[f"mae_{k}"]) for k in ("STACK_A", "STACK_B", "PRICE_RIDGE_A", "PRICE_RIDGE_B")},
           "top20_gross_pp": {k: stat(D[f"top20_{k}"]) for k in models}, "round_trip_cost_pp": rt,
           "top20_net_pp_full_turnover": {k: stat(D[f"top20_{k}"] - rt) for k in ("STACK_A", "STACK_B", "MOM12_1_A", "MOM12_1_B")},
           "turnover_top20_STACK": {k: float(np.nanmean(D[f"turn_{k}"])) for k in ("STACK_A", "STACK_B")},
           "liquidity_halves_ic": {k: {"liquid": stat(D[f"icliq_{k}"]), "illiquid": stat(D[f"icill_{k}"])} for k in ("STACK_A", "STACK_B", "C_A", "C_B")},
           "prediction_stability_A_vs_B_spearman": {k: float(np.nanmedian(D[f"stab_{k}"])) for k in ("STACK", "C")},
           "population_change_reported_not_scored": "impact.json M2: B admits 4,135 roster rows A excluded and excludes 338; no benchmark label exists for them"}
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=float))
    return res


if __name__ == "__main__":
    print(json.dumps({"protocol": protocol, "fit": fit, "score": score}[sys.argv[1]](), indent=1, default=float)[:8000])
