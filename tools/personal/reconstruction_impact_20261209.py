#!/usr/bin/env python3
"""Outcome-blind downstream impact of the reconstructed price representation (release directive of 9 Dec 2026, Part IV s12 / Part VI s17), under the
frozen materiality protocol research/release-20261209/materiality-protocol.json (0c97e1c0…, recorded before any comparison).

Builds A1's 53 features twice with A1's UNCHANGED code (agg_all_signals_a1.stage_features, output redirected), on the matched frozen issuance:
  A  the registered exchange-archive panel (current sources)
  B  the same, with close replaced by price_reference_20261209's panel_B (open/high/low rescaled by the same daily factor), eligibility and the as-of
     breadth recomputed from B
Then: feature and design cell differences by family; eligibility flips on the as-of roster; frozen STACK_FWD v1/v2 model scores on A vs B designs at the
407 exposed origins (rank agreement, top-20 overlap, magnitude, dispersion). NO label or outcome is read.

    reconstruction_impact_20261209.py run      -> research/release-20261209/reconstruction-impact/impact.json"""
from __future__ import annotations

import copy
import datetime as dt
import json
import pickle
import shutil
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
OUT = REL / "reconstruction-impact"


def _build(tag: str, c: dict, issued: dict, issuance_dir: Path) -> Path:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    work = OUT / f"work_{tag}"
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(RES / "agg-all-signals-a1" / "protocol.json", work / "protocol.json")
    L.ctx = lambda: c
    L.OUT = issuance_dir
    L.load_issued = lambda: issued
    A.OUT = work
    A.stage_features()
    return work


def run() -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    from app.forecast import panelfeat as PF
    from app.forecast import pitroster as PR
    prot = json.loads((REL / "materiality-protocol.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    cA = L.ctx()
    bpA = cA["bp"]
    pb = np.load(REL / "price-reference" / "panel_B.npz", allow_pickle=True)
    assert tuple(pb["dates"]) == tuple(bpA.dates) and tuple(pb["tickers"]) == tuple(bpA.tickers)
    B = pb["close"]
    with np.errstate(all="ignore"):
        f = np.where(np.isfinite(B) & np.isfinite(bpA.close), B / bpA.close, np.nan)
    import dataclasses
    o_, h_, l_ = (np.where(np.isfinite(f), x * f, x) for x in (bpA.open, bpA.high, bpA.low))
    bpB = dataclasses.replace(bpA, close=np.where(np.isfinite(f), B, bpA.close), open=o_, high=h_, low=l_)
    bfB = PF.compute(bpB)
    cB = {**cA, "bp": bpB, "bf": bfB}
    # matched population: the frozen issuance mapped to current ids, exactly as stack_fwd.build_features does
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    frozen, idmap, same = SF.map_frozen_ids(cA["info"], cA["row_of"], bpA.close, {d: k for k, d in enumerate(bpA.dates)}, L.load_issued(), tags)
    # as-of breadth for B: the registered definition (pitroster roster, peer_breadth of mom63) on B's mom63
    dates = list(bpA.dates)
    n, D = len(cA["info"]), len(dates)
    momB = np.full((n, D), np.nan)
    ok = cA["row_of"] >= 0
    momB[ok] = bfB["X"]["mom63"][cA["row_of"][ok]]
    iss = json.loads((L.OUT / "issuance.json").read_text())
    issB = copy.deepcopy(iss)
    for r in issB["per_origin"]:
        r["asof_breadth_mom63"] = PR.peer_breadth(momB, PR.roster_at(cA["V"], r["i"], liquid_top=L.TOP, min_observed=L.MIN_OBS))
    dA, dB = OUT / "issuance_A", OUT / "issuance_B"
    for d_, body in ((dA, iss), (dB, issB)):
        d_.mkdir(exist_ok=True)
        (d_ / "issuance.json").write_text(json.dumps(body))
        shutil.copy(L.OUT / "issuance.npz", d_ / "issuance.npz")
    orig = (L.ctx, L.OUT, L.load_issued)
    wA = _build("A", cA, frozen, dA)
    wB = _build("B", cB, frozen, dB)
    L.ctx, L.OUT, L.load_issued = orig
    XA, XB = (np.load(w / "features.npz", allow_pickle=True) for w in (wA, wB))
    names = list(XA["names"])
    assert names == list(XB["names"])
    mA, mB = pd.read_csv(wA / "rows.csv.gz"), pd.read_csv(wB / "rows.csv.gz")
    assert (mA[["origin", "a"]].values == mB[["origin", "a"]].values).all()
    fam = json.loads((wA / "families.json").read_text())
    ZA, _ = A.design(XA["X"], mA, fam, names, list(fam))
    ZB, _ = A.design(XB["X"], mB, fam, names, list(fam))
    out = {"protocol_sha256": prot["sha256"], "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(mA)), "origins": int(mA.origin.nunique())}
    # feature and design differences by family
    fam_cols = {g: [names.index(x) for x in v] for g, v in fam.items()}
    zcols = {}
    k = 0
    for g, v in fam.items():                                        # A.design: ranks per feature (+ family missing indicator for store families)
        zcols[g] = list(range(k, k + len(v)))
        k += len(v) + (1 if g in A.STORE_ONLY or g in ("SECTOR", "DELIVERY") else 0)
    fe = {}
    for g, cols in fam_cols.items():
        a_, b_ = XA["X"][:, cols], XB["X"][:, cols]
        diff = ~((a_ == b_) | (np.isnan(a_) & np.isnan(b_)))
        fe[g] = {"rows_any_feature_changed": float(diff.any(axis=1).mean()), "cells_changed": float(diff.mean())}
    out["feature_changes_by_family"] = fe
    dz = np.abs(ZA - ZB)
    pv = [names.index(x) for x in fam["PRICE"] + fam["VOL"]]
    pv_z = [i for i, nm in enumerate(names) if nm in fam["PRICE"] + fam["VOL"]]          # design columns for PRICE/VOL equal feature order (no indicators)
    m1 = float((dz[:, pv_z] > 0.05).any(axis=1).mean())
    out["M1_feature_cells"] = {"share_rows_price_vol_design_change_gt_0.05": m1, "material": m1 > 0.02,
                               "design_abs_diff_quantiles_price_vol": {q: float(np.quantile(dz[:, pv_z], q)) for q in (0.5, 0.99, 0.999)}}
    out["context_breadth"] = {"origins_changed": int(sum(1 for a_, b_ in zip(iss["per_origin"], issB["per_origin"]) if a_["asof_breadth_mom63"] != b_["asof_breadth_mom63"])),
                              "max_abs": float(max(abs((a_["asof_breadth_mom63"] or 0) - (b_["asof_breadth_mom63"] or 0)) for a_, b_ in zip(iss["per_origin"], issB["per_origin"])))}
    # eligibility flips on the as-of roster at every weekly origin up to 2026-10-19
    elA, elB = cA["bf"]["eligible"], bfB["eligible"]
    flips, tot, per = 0, 0, []
    for r in iss["per_origin"]:
        i = r["i"]
        mem = PR.roster_at(cA["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)["members"]
        rows = [int(cA["row_of"][a]) for a in mem if cA["row_of"][a] >= 0]
        fa, fb = elA[rows, i], elB[rows, i]
        flips += int((fa != fb).sum())
        tot += len(rows)
        per.append({"origin": r["origin"], "A_only": int((fa & ~fb).sum()), "B_only": int((fb & ~fa).sum())})
    out["M2_eligibility"] = {"roster_rows": tot, "flips": flips, "share": flips / tot, "material": flips / tot > 0.01,
                             "origins_with_any_flip": sum(1 for x in per if x["A_only"] or x["B_only"]), "B_only_total": sum(x["B_only"] for x in per),
                             "A_only_total": sum(x["A_only"] for x in per)}
    # frozen models on the 407 exposed origins
    exp = set(L.exposed())
    sel = mA.origin.isin(exp).to_numpy()
    m3 = {}
    for study, jdir, h in (("STACK_FWD_v1", "stack-fwd", "1ba5b2d964f147d8"), ("STACK_FWD_v2", "stack-fwd-v2", "75ee1fa759ba87fb")):
        blob = next(p for p in (RES / jdir / "models").glob(f"{h}*.pkl"))
        mdl = pickle.loads(blob.read_bytes())
        zcols_study = slice(None)
        if study.endswith("v2"):
            keep = [j for j, nm in enumerate(names) if nm not in fam.get("INSIDER", [])]
            famv2 = {g: v for g, v in fam.items() if g != "INSIDER"}
            ZA2, _ = A.design(XA["X"][:, keep], mA, famv2, [names[j] for j in keep], list(famv2))
            ZB2, _ = A.design(XB["X"][:, keep], mB, famv2, [names[j] for j in keep], list(famv2))
        else:
            ZA2, ZB2 = ZA, ZB
        if ZA2.shape[1] != len(mdl["ridge"][0]):
            m3[study] = {"status": "SCHEMA_MISMATCH", "design": int(ZA2.shape[1]), "model": int(len(mdl["ridge"][0]))}
            continue
        sA = 0.5 * (A.rpred(mdl["ridge"], ZA2[sel]) + mdl["gbt"].predict(ZA2[sel]))
        sB = 0.5 * (A.rpred(mdl["ridge"], ZB2[sel]) + mdl["gbt"].predict(ZB2[sel]))
        df = pd.DataFrame({"origin": mA.origin[sel].to_numpy(), "a": sA, "b": sB})
        rho, top = [], []
        for _, g in df.groupby("origin"):
            rho.append(g.a.rank().corr(g.b.rank()))
            top.append(len(set(g.nlargest(20, "a").index) & set(g.nlargest(20, "b").index)))
        rho, top = np.array(rho), np.array(top)
        m3[study] = {"origins": len(rho), "median_spearman": float(np.median(rho)), "min_spearman": float(rho.min()), "share_origins_spearman_lt_0.95": float((rho < 0.95).mean()),
                     "mean_top20_overlap": float(top.mean()), "min_top20_overlap": int(top.min()), "mean_abs_score_change_pp": float(np.mean(np.abs(sA - sB))),
                     "score_sd_A": float(np.std(sA)), "score_sd_B": float(np.std(sB)),
                     "material": bool(np.median(rho) < 0.995 or top.mean() < 19 or (rho < 0.95).mean() > 0.02)}
    out["M3_frozen_model"] = m3
    out["decision"] = ("MATERIAL: one consolidated requalification experiment is justified" if (out["M1_feature_cells"]["material"] or out["M2_eligibility"]["material"]
                       or any(v.get("material") for v in m3.values())) else "NOT_MATERIAL: keep B as a qualified data-engineering improvement; no predictive experiment")
    (OUT / "impact.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    print(json.dumps({"run": run}[sys.argv[1]](), indent=1, default=float))
