#!/usr/bin/env python3
"""Continuation directive of 9 Dec 2026 (complete-population forecasting, learner robustness): population, contamination and label stages.
Research only, isolated under research/continuation-20261209/. Registered studies, pinned files, the frozen benchmark, labels-v2, requalification
runs 1-2 and panel B are read, never written. NO outcome is read by fix3, features, perturb or population; labels reads market prices to build
labels and compares them with labels-v2 on rows whose labels have already been used (label integrity, not model performance).

  fix3        B with ONLY the three M-1 phantom cells removed (APTECHT 2023-07-06, NBCC 2017-02-20, VISHAL 2020-12-15): B_fix3[k, t:] = B[k, t:] / exp(d),
              d = B - A at the cell (residual-small-multiplier.json), so the cell's return equals A's and nothing else moves  -> panel_Bfix3.npz
  features T  A1's 53 features by A1's UNCHANGED code (agg_all_signals_a1.stage_features, output redirected) for representation T in {Bfix3, B2},
              eligibility, sector peers and the as-of breadth recomputed from T (reconstruction_impact_20261209's method). Bfix3 on the matched
              frozen issuance (comparable row by row with release work_B); B2 on the UNION of the frozen issuance and the B2-issued population
  perturb     the complete downstream propagation of the 3-cell correction: work_B vs work_Bfix3 cell by cell (own-identity vs other rows), eligibility
              on the as-of roster, as-of breadth, design matrices, frozen STACK_FWD v1/v2 scores (no label)
  population  per weekly origin: as-of roster, frozen issuance (A), current-A, B and B2 eligibility; cohorts COMMON / B2_ONLY / A_ONLY / NEITHER;
              the cause of each B2_ONLY and A_ONLY row (the eligibility predicate and the A or B2 cell behind it), economic events, exclusion runs,
              years, liquidity, listing age; no label
  labels      independent H20 labels (the registered executable target: open of the first regular session after the origin to the close of the 20th
              regular session; regular sessions from the held files with tradingcal's policy, as benchmark_verify_20261125.file_sessions) with the B2
              ledger's applied share changes in (entry, exit]; unresolved corporate actions, terminal and missing bars kept as explicit statuses.
              Validated against labels-v2 on every frozen row before any new label is used"""
from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import pickle
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
REL9 = RES / "release-20261209"
OUT = RES / "continuation-20261209"
B2D = OUT / "price-reference-b2"
FEAT = OUT / "features"
H = 20


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def gz_csv(df: pd.DataFrame, path: Path) -> str:
    raw = df.to_csv(index=False).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(raw)
    path.write_bytes(buf.getvalue())
    return sha(raw)


def panel(tag: str) -> np.ndarray:
    import liquid250_benchmark_20261125 as L
    if tag == "A":
        return L.ctx()["bp"].close
    if tag == "B":
        return np.load(REL9 / "price-reference" / "panel_B.npz", allow_pickle=True)["close"]
    if tag == "B2":
        return np.load(B2D / "panel_B2.npz", allow_pickle=True)["close"]
    if tag == "Brun1":                                                # the superseded run-1 build of B (release s6 refit-sensitivity pair)
        return np.load(REL9 / "price-reference" / "run1-superseded" / "panel_B.npz", allow_pickle=True)["close"]
    if tag == "Bfix3":
        return np.load(OUT / "panel_Bfix3.npz", allow_pickle=True)["close"]
    raise KeyError(tag)


# ---- fix3 -------------------------------------------------------------------------------------------------------------------------------------------
def stage_fix3() -> dict:
    import liquid250_benchmark_20261125 as L
    c = L.ctx()
    dates = list(c["bp"].dates)
    B = panel("B")
    res = json.loads((REL9 / "price-reference" / "residual-small-multiplier.json").read_text())
    cells = res["duplicate_applied_cells"]
    assert len(cells) == 3
    F = B.copy()
    for z in cells:
        k, t = int(z["row"]), dates.index(z["session"])
        F[k, t:] = F[k, t:] / math.exp(float(z["B_minus_A"]))
    with np.errstate(all="ignore"):
        rA, rB, rF = (np.log(x[:, 1:] / x[:, :-1]) for x in (c["bp"].close, B, F))
    dif = np.abs(np.where(np.isfinite(rB) & np.isfinite(rF), rF - rB, 0)) > 1e-12
    np.savez_compressed(OUT / "panel_Bfix3.npz", close=F, dates=np.array(dates), tickers=np.array(c["bp"].tickers))
    out = {"cells": cells, "return_cells_changed_vs_B": int(dif.sum()),
           "changed_cells_equal_A": bool(all(abs(rF[int(z["row"]), dates.index(z["session"]) - 1] - rA[int(z["row"]), dates.index(z["session"]) - 1]) < 1e-12 for z in cells)),
           "panel_Bfix3_close_content_sha256": sha(np.ascontiguousarray(F).tobytes())}
    (OUT / "fix3.json").write_text(json.dumps(out, indent=1))
    return out


# ---- representations and feature builds --------------------------------------------------------------------------------------------------------
def share_adjusted_volume_trend(close_adj: np.ndarray, raw_close: np.ndarray, volume: np.ndarray) -> np.ndarray:
    """panelfeat's volume_trend, log(mean volume 21 / mean volume 252), on volume expressed in CURRENT share units: k = adjusted close / raw close is
    the cumulative share-change factor of each cell (it moves only at an adjusted split, bonus or neutralised share change), so volume / k converts
    pre-event share counts into post-event units, exactly as the adjusted price converts pre-event prices. Traded value (raw price x raw volume) is
    unchanged by construction. Review M2-1: with raw share volume, a name adjusted for a split or bonus shows a spurious volume_trend of up to log M
    for 252 sessions, concentrated in the newly eligible cohort."""
    with np.errstate(all="ignore"):
        k = close_adj / raw_close
    k = np.where(np.isfinite(k) & (k > 0), k, np.nan)
    va = np.where(np.isfinite(k), volume / k, volume)
    V = pd.DataFrame(va.T)
    v21, v252 = V.rolling(21, min_periods=15).mean(), V.rolling(252, min_periods=200).mean()
    with np.errstate(all="ignore"):
        return np.log(v21 / v252).to_numpy().T


def rep_ctx(close: np.ndarray, adjust_volume: bool = False) -> dict:
    """representation X: close replaced, open/high/low rescaled by the same daily factor, features and eligibility recomputed by panelfeat.
    adjust_volume (B2 only): volume_trend from share-adjusted volume (share_adjusted_volume_trend); finiteness, and so eligibility, is unchanged.
    B, B_fix3 and B_run1 keep raw volume, as the release built B."""
    import liquid250_benchmark_20261125 as L
    from app.forecast import panelfeat as PF
    cA = L.ctx()
    bpA = cA["bp"]
    with np.errstate(all="ignore"):
        f = np.where(np.isfinite(close) & np.isfinite(bpA.close), close / bpA.close, np.nan)
    o_, h_, l_ = (np.where(np.isfinite(f), x * f, x) for x in (bpA.open, bpA.high, bpA.low))
    bpX = dataclasses.replace(bpA, close=np.where(np.isfinite(f), close, bpA.close), open=o_, high=h_, low=l_)
    bf = PF.compute(bpX)
    if adjust_volume:
        vt = share_adjusted_volume_trend(bpX.close, bpA.raw_close, bpA.volume)
        assert (np.isfinite(vt) == np.isfinite(bf["X"]["volume_trend"])).all(), "share-adjusted volume_trend changed finiteness"
        bf["X"]["volume_trend"] = vt
    return {**cA, "bp": bpX, "bf": bf}


def frozen_issued() -> dict:
    """the frozen liquid-250 issuance mapped to current ids exactly as stack_fwd.build_features / reconstruction_impact do."""
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    cA = L.ctx()
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    frozen, _, _ = SF.map_frozen_ids(cA["info"], cA["row_of"], cA["bp"].close, {d: k for k, d in enumerate(cA["bp"].dates)}, L.load_issued(), tags)
    return frozen


def stage_idmap() -> dict:
    """the registered current-id <-> frozen-id map (stack_fwd.map_frozen_ids): issuer ids are alphabetical ranks over the held exchange files, so new
    listings renumber later issuers. Saved once; every join between continuation rows (current ids) and labels-v2 / A1 rows (frozen ids) goes through it."""
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    cA = L.ctx()
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    _, m, same = SF.map_frozen_ids(cA["info"], cA["row_of"], cA["bp"].close, {d: k for k, d in enumerate(cA["bp"].dates)}, L.load_issued(), tags)
    h = gz_csv(m, OUT / "identity_map.csv.gz")
    out = {"pairs": int(len(m)), "moved": int((m.a != m.a_frozen).sum()), "ids_unchanged": bool(same), "content_sha256": h}
    (OUT / "identity_map.json").write_text(json.dumps(out, indent=1))
    return out


def idmap() -> pd.DataFrame:
    return pd.read_csv(OUT / "identity_map.csv.gz")


def stage_rekey(tag: str) -> dict:
    """work rows carry CURRENT ids; A1's stage_features merges labels-v2 by id, which is wrong for moved ids. Re-key: a_frozen from the map, v2 / cls / y
    from labels-v2 by the frozen id (rows outside the frozen issuance keep no v2 label). Features are untouched."""
    w = FEAT / f"work_{tag}"
    meta = pd.read_csv(w / "rows.csv.gz")
    lab = pd.read_csv(RES / "benchmark-verify-20261125" / "labels-v2.csv.gz")
    x = meta.drop(columns=[c for c in ("v2", "cls", "y", "a_frozen") if c in meta.columns]).merge(idmap(), on=["origin", "a"], how="left", validate="one_to_one")
    x = x.merge(lab[["origin", "a", "v2", "cls"]].rename(columns={"a": "a_frozen"}), on=["origin", "a_frozen"], how="left", validate="many_to_one")
    x["y"] = np.expm1(x["v2"]) * 100.0
    assert len(x) == len(meta) and (x.origin.values == meta.origin.values).all() and (x.a.values == meta.a.values).all()
    x.to_csv(w / "rows.csv.gz", index=False)
    rec = json.loads((w / "receipt.json").read_text())
    rec["rows_content_sha256"] = sha(pd.read_csv(w / "rows.csv.gz").to_csv(index=False).encode())
    rec["rekeyed"] = {"frozen_rows": int(x.a_frozen.notna().sum()), "labelled": int(np.isfinite(x.y).sum())}
    (w / "receipt.json").write_text(json.dumps(rec, indent=1))
    return rec


def breadth_issuance(cX: dict) -> dict:
    """the frozen issuance.json with the as-of breadth recomputed from representation X (the registered definition)."""
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    cA = L.ctx()
    n, D = len(cA["info"]), len(cA["bp"].dates)
    mom = np.full((n, D), np.nan)
    ok = cA["row_of"] >= 0
    mom[ok] = cX["bf"]["X"]["mom63"][cA["row_of"][ok]]
    iss = copy.deepcopy(json.loads((L.OUT / "issuance.json").read_text()))
    for r in iss["per_origin"]:
        r["asof_breadth_mom63"] = PR.peer_breadth(mom, PR.roster_at(cA["V"], r["i"], liquid_top=L.TOP, min_observed=L.MIN_OBS))
    return iss


def b2_issued(cB2: dict) -> dict:
    """roster AND B2-eligible at every frozen-issuance origin (select-then-filter, no refill: the registered convention)."""
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    cA = L.ctx()
    V, n, row_of = cA["V"], cA["n"], cA["row_of"]
    med = PR.trailing_value_median(V, 60)
    obs_cum = np.cumsum(np.isfinite(V), axis=1)
    ix = {d: k for k, d in enumerate(cA["bp"].dates)}
    el = cB2["bf"]["eligible"]
    out = {}
    for o in frozen_issued():
        i = ix[o]
        mem, _ = L.roster_fast(med, obs_cum, i, n)
        out[o] = np.array([a for a in mem if row_of[a] >= 0 and bool(el[row_of[a], i])], int)
    return out


def stage_features(tag: str) -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    cX = rep_ctx(panel(tag), adjust_volume=(tag == "B2"))
    fr = frozen_issued()
    if tag == "B2":
        b2 = b2_issued(cX)
        issued = {o: np.array(sorted(set(fr[o].tolist()) | set(b2[o].tolist())), int) for o in fr}
    else:
        issued = fr
    idir, work = FEAT / f"issuance_{tag}", FEAT / f"work_{tag}"
    idir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    (idir / "issuance.json").write_text(json.dumps(breadth_issuance(cX)))
    np.savez_compressed(idir / "issued.npz", origins=np.array(list(issued)), **{f"iss__{o}": v for o, v in issued.items()})
    shutil.copy(RES / "agg-all-signals-a1" / "protocol.json", work / "protocol.json")
    orig = (L.ctx, L.OUT, L.load_issued, A.OUT)
    try:
        L.ctx, L.OUT, L.load_issued, A.OUT = (lambda: cX), idir, (lambda: issued), work
        assert Path(work).resolve().is_relative_to((RES / "continuation-20261209").resolve()) and Path(idir).resolve().is_relative_to((RES / "continuation-20261209").resolve()), "isolation: A1 output must stay under continuation-20261209"
        A.stage_features()
    finally:
        L.ctx, L.OUT, L.load_issued, A.OUT = orig
    X = np.load(work / "features.npz", allow_pickle=True)["X"]
    rec = {"tag": tag, "rows": int(len(X)), "origins": len(issued), "features_content_sha256": sha(np.ascontiguousarray(X).tobytes()),
           "rows_content_sha256": sha(pd.read_csv(work / "rows.csv.gz").to_csv(index=False).encode()), "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    (work / "receipt.json").write_text(json.dumps(rec, indent=1))
    return stage_rekey(tag)


# ---- perturb: the 3-cell correction, end to end ----------------------------------------------------------------------------------------------------
def _frozen_scores(XA, mA, XB, mB, names, fam, sel):
    import agg_all_signals_a1 as A
    out = {}
    for study, jdir, h in (("STACK_FWD_v1", "stack-fwd", "1ba5b2d964f147d8"), ("STACK_FWD_v2", "stack-fwd-v2", "75ee1fa759ba87fb")):
        mdl = pickle.loads(next((RES / jdir / "models").glob(f"{h}*.pkl")).read_bytes())
        if study.endswith("v2"):
            keep = [j for j, nm in enumerate(names) if nm not in fam.get("INSIDER", [])]
            famv = {g: v for g, v in fam.items() if g != "INSIDER"}
            nm2 = [names[j] for j in keep]
            ZA, _ = A.design(XA[:, keep], mA, famv, nm2, list(famv))
            ZB, _ = A.design(XB[:, keep], mB, famv, nm2, list(famv))
        else:
            ZA, _ = A.design(XA, mA, fam, names, list(fam))
            ZB, _ = A.design(XB, mB, fam, names, list(fam))
        sA = 0.5 * (A.rpred(mdl["ridge"], ZA[sel]) + mdl["gbt"].predict(ZA[sel]))
        sB = 0.5 * (A.rpred(mdl["ridge"], ZB[sel]) + mdl["gbt"].predict(ZB[sel]))
        out[study] = (sA, sB, np.abs(ZA - ZB))
    return out


def stage_perturb() -> dict:
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    cA = L.ctx()
    dates = list(cA["bp"].dates)
    wB, wF = REL9 / "reconstruction-impact" / "work_B", FEAT / "work_Bfix3"
    XB, XF = (np.load(w / "features.npz", allow_pickle=True) for w in (wB, wF))
    names = list(XB["names"])
    mB, mF = pd.read_csv(wB / "rows.csv.gz"), pd.read_csv(wF / "rows.csv.gz")
    assert (mB[["origin", "a"]].values == mF[["origin", "a"]].values).all()
    fam = json.loads((wB / "families.json").read_text())
    fx = json.loads((OUT / "fix3.json").read_text())
    rows3 = {int(z["row"]) for z in fx["cells"]}
    own = mB.k.isin(rows3).to_numpy()
    xb, xf = XB["X"], XF["X"]
    diff = ~((xb == xf) | (np.isnan(xb) & np.isnan(xf)))
    fam_of = {f: g for g, v in fam.items() for f in v}
    by_fam = {}
    for g, v in fam.items():
        j = [names.index(f) for f in v]
        d = diff[:, j].any(axis=1)
        by_fam[g] = {"rows_changed": int(d.sum()), "own_identity_rows": int((d & own).sum()), "other_rows": int((d & ~own).sum()),
                     "max_abs_change": float(np.nanmax(np.abs(np.where(diff[:, j], xf[:, j] - xb[:, j], 0.0)))) if d.any() else 0.0}
    feat = {}
    for j, f in enumerate(names):
        if diff[:, j].any():
            feat[f] = {"family": fam_of[f], "rows": int(diff[:, j].sum()), "own": int((diff[:, j] & own).sum()), "other": int((diff[:, j] & ~own).sum())}
    any_row = diff.any(axis=1)
    origins_changed = sorted(set(mB.origin[any_row]))
    # eligibility and breadth on the full as-of roster
    cB, cF = rep_ctx(panel("B")), rep_ctx(panel("Bfix3"))
    elB, elF = cB["bf"]["eligible"], cF["bf"]["eligible"]
    iss = json.loads((L.OUT / "issuance.json").read_text())
    flips = []
    for r in iss["per_origin"]:
        i = r["i"]
        mem = PR.roster_at(cA["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)["members"]
        for a in mem:
            k = int(cA["row_of"][a])
            if k >= 0 and elB[k, i] != elF[k, i]:
                flips.append({"origin": r["origin"], "row": k, "ticker": str(cA["bp"].tickers[k]), "B": bool(elB[k, i]), "Bfix3": bool(elF[k, i])})
    bB = json.loads((REL9 / "reconstruction-impact" / "issuance_B" / "issuance.json").read_text())["per_origin"]
    bF = json.loads((FEAT / "issuance_Bfix3" / "issuance.json").read_text())["per_origin"]
    bd = [(x["origin"], (y["asof_breadth_mom63"] or 0) - (x["asof_breadth_mom63"] or 0)) for x, y in zip(bB, bF) if x["asof_breadth_mom63"] != y["asof_breadth_mom63"]]
    # frozen models at the 407 exposed origins
    sel = mB.origin.isin(set(L.exposed())).to_numpy()
    sc = _frozen_scores(xb, mB, xf, mF, names, fam, sel)
    m3 = {}
    for study, (sA, sF, dz) in sc.items():
        df = pd.DataFrame({"origin": mB.origin[sel].to_numpy(), "b": sA, "f": sF})
        ch = np.abs(sA - sF) > 1e-12
        rho, top, maxd = [], [], []
        for o, g in df.groupby("origin"):
            if (np.abs(g.b - g.f) > 1e-12).any():
                rho.append(g.b.rank().corr(g.f.rank()))
                top.append(len(set(g.nlargest(20, "b").index) & set(g.nlargest(20, "f").index)))
                maxd.append(float(np.abs(g.b - g.f).max()))
        m3[study] = {"exposed_rows_with_score_change": int(ch.sum()), "own_identity_rows_with_change": int((ch & own[sel]).sum()), "origins_with_any_change": len(rho),
                     "design_cells_changed": int((dz > 1e-12).sum()), "max_abs_score_change_pp": float(np.abs(sA - sF).max()), "mean_abs_score_change_pp_over_changed_rows": float(np.abs(sA - sF)[ch].mean()) if ch.any() else 0.0,
                     "min_spearman_over_changed_origins": float(min(rho)) if rho else 1.0, "median_spearman_over_changed_origins": float(np.median(rho)) if rho else 1.0,
                     "min_top20_overlap_over_changed_origins": int(min(top)) if top else 20}
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(mB)), "origins": int(mB.origin.nunique()),
           "phantom_rows": sorted(rows3), "direct_return_cells": fx["return_cells_changed_vs_B"],
           "feature_rows_changed": {"any": int(any_row.sum()), "own_identity": int((any_row & own).sum()), "other_identities": int((any_row & ~own).sum())},
           "origins_with_any_feature_change": len(origins_changed), "origins_changed_sample": origins_changed[:20],
           "by_family": by_fam, "by_feature": feat, "eligibility_flips_on_roster": {"count": len(flips), "rows": flips[:50]},
           "asof_breadth": {"origins_changed": len(bd), "max_abs": float(max((abs(x[1]) for x in bd), default=0.0)), "changes": bd[:20]},
           "frozen_models_407_exposed": m3}
    (OUT / "perturb_fix3.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def stage_perturb_material(tol: float = 1e-9) -> dict:
    """the perturbation counted above a numerical tolerance: rescaling B's level from the phantom onward changes later ratios by ~1e-14 (float
    rounding) and the infinite-memory EWMA volatility by ~1e-7; neither is an economic change. Reads features only."""
    wB, wF = REL9 / "reconstruction-impact" / "work_B", FEAT / "work_Bfix3"
    XB, XF = (np.load(w / "features.npz", allow_pickle=True) for w in (wB, wF))
    names = list(XB["names"])
    mB = pd.read_csv(wB / "rows.csv.gz")
    fam = json.loads((wB / "families.json").read_text())
    fx = json.loads((OUT / "fix3.json").read_text())
    own = mB.k.isin({int(z["row"]) for z in fx["cells"]}).to_numpy()
    xb, xf = XB["X"], XF["X"]
    nan_flip = np.isnan(xb) != np.isnan(xf)
    big = nan_flip | (np.abs(np.nan_to_num(xf - xb)) > tol)
    out = {"tolerance": tol, "rows_changed": int(big.any(1).sum()), "own_identity": int((big.any(1) & own).sum()), "other_identities": int((big.any(1) & ~own).sum()),
           "origins": int(mB.origin[big.any(1)].nunique()), "exposed_origins": int(mB.origin[big.any(1)].isin(set(__import__('liquid250_benchmark_20261125').exposed())).sum()),
           "years": {k: int(v) for k, v in mB.origin[big.any(1)].str[:4].value_counts().sort_index().items()},
           "by_family": {g: {"rows": int(big[:, [names.index(f) for f in v]].any(1).sum()), "own": int((big[:, [names.index(f) for f in v]].any(1) & own).sum())} for g, v in fam.items()},
           "by_feature": {f: int(big[:, j].sum()) for j, f in enumerate(names) if big[:, j].any()}}
    (OUT / "perturb_fix3_material.json").write_text(json.dumps(out, indent=1))
    return out


# ---- population ---------------------------------------------------------------------------------------------------------------------------------
def _pred(bf, k, i):
    """the eligibility predicates of panelfeat.compute at (row k, session i), recomputed so a cause can be named."""
    from app.forecast import panelfeat as PF
    return {"elig": bool(bf["eligible"][k, i]), "feat_finite": bool(all(np.isfinite(bf["X"][f][k, i]) for f in PF.FEATURES))}


def stage_population() -> dict:
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    cA = L.ctx()
    bp, row_of, info, V = cA["bp"], cA["row_of"], cA["info"], cA["V"]
    dates = list(bp.dates)
    ix = {d: k for k, d in enumerate(dates)}
    cB, cB2 = rep_ctx(panel("B")), rep_ctx(panel("B2"), adjust_volume=True)
    elA, elB, elB2 = cA["bf"]["eligible"], cB["bf"]["eligible"], cB2["bf"]["eligible"]
    tv = cA["bf"]["tv"]
    fr = frozen_issued()
    med = PR.trailing_value_median(V, 60)
    obs_cum = np.cumsum(np.isfinite(V), axis=1)
    acc = json.loads((REL9 / "price-reference" / "accounting.json").read_text())
    special = set(acc["special_sessions"])
    offp = set(acc["off_panel_regular_sessions"])
    no = pd.read_csv(B2D / "pairs_nonordinary.csv.gz")
    no_by = defaultdict(list)
    for r in no.itertuples():
        no_by[int(r.row)].append((r.previous, r.session, r.cls, str(r.kinds) if isinstance(r.kinds, str) else "", r.log_rel, r.log_raw))
    with np.errstate(all="ignore"):
        rA = np.full(bp.close.shape, np.nan)
        rA[:, 1:] = bp.close[:, 1:] / bp.close[:, :-1] - 1
        r2 = np.full(bp.close.shape, np.nan)
        B2 = cB2["bp"].close
        r2[:, 1:] = B2[:, 1:] / B2[:, :-1] - 1

    def cell_cause(k, t):
        """why the A and B2 returns differ on panel cell (t-1 -> t) of row k."""
        lo, hi = dates[t - 1], dates[t]
        kinds = [x for x in no_by.get(k, ()) if lo < x[1] <= hi]
        if any(x[2].startswith("SHARE_CHANGE_BC") for x in kinds):
            ks = "+".join(sorted({kk for x in kinds for kk in x[3].split("+") if kk in ("SPLIT", "BONUS")})) or "SHARE"
            return "SPLIT_BONUS_ADJUSTED:" + ks
        if any(x[2] == "QUOTE_UNIT_FLIP" for x in kinds):
            return "QUOTE_UNIT_FLIP"
        if any(x[2] == "SHARE_CHANGE_INFERRED_FROM_QUANTITY" for x in kinds):
            return "QUANTITY_INFERRED"
        if any(x[2] == "GAP_TELESCOPED_RAW" for x in kinds):
            return "MISSING_OBSERVATION_TELESCOPED"
        if any(lo < s <= hi for s in special):
            return "SPECIAL_SESSION_RESTORED"
        if any(lo < s <= hi for s in offp):
            return "OFF_PANEL_SESSION_RESTORED"
        return "OTHER:" + ("+".join(sorted({x[2] for x in kinds})) if kinds else "no_B2_record")

    def window_cause(k, i, r_from, r_to):
        """the first cell in the 253-session window where |r_from| > 35% and |r_to| <= 35% (the break guard)."""
        lo = max(1, i - 252)
        w = np.where((np.abs(r_from[k, lo: i + 1]) > 0.35) & ~(np.abs(r_to[k, lo: i + 1]) > 0.35))[0]
        if len(w):
            t = lo + int(w[0])
            return cell_cause(k, t), dates[t]
        return None, None
    rows, roster_check = [], []
    iss_meta = {r["origin"]: r for r in json.loads((L.OUT / "issuance.json").read_text())["per_origin"]}
    for o in fr:
        i = ix[o]
        mem, rank = L.roster_fast(med, obs_cum, i, cA["n"])
        roster_check.append(len(mem) == iss_meta[o]["roster"])
        fset = set(fr[o].tolist())
        assert fset <= set(mem.tolist()), o
        lv = tv[:, i]
        mrows = [int(row_of[a]) for a in mem if row_of[a] >= 0]
        pct = pd.Series(lv[mrows]).rank(pct=True).to_numpy() if mrows else []
        pmap = dict(zip(mrows, pct))
        for a in mem:
            k = int(row_of[a])
            if k < 0:
                continue
            a_iss, eA, eB, e2 = a in fset, bool(elA[k, i]), bool(elB[k, i]), bool(elB2[k, i])
            coh = "COMMON" if (a_iss and e2) else ("A_ONLY" if a_iss else ("B2_ONLY" if e2 else "NEITHER"))
            cause, cdate = None, None
            if coh == "B2_ONLY":
                cause, cdate = window_cause(k, i, rA, r2)
                if cause is None:
                    cause = "VINTAGE:current_A_eligible" if eA else ("FEATURES_FINITE_ONLY_IN_B2" if not _pred(cA["bf"], k, i)["feat_finite"] else "OTHER")
            elif coh == "A_ONLY":
                cause, cdate = window_cause(k, i, r2, rA)
                if cause is None:
                    cause = "VINTAGE:current_A_ineligible" if not eA else ("FEATURES_FINITE_ONLY_IN_A" if not _pred(cB2["bf"], k, i)["feat_finite"] else "OTHER")
            rows.append((o, i, int(a), k, str(bp.tickers[k]), coh, a_iss, eA, eB, e2, cause, cdate, float(pmap.get(k, np.nan)), int(obs_cum[a, i])))
    P = pd.DataFrame(rows, columns=["origin", "i", "a", "k", "ticker", "cohort", "frozen_issued", "elig_A_current", "elig_B", "elig_B2", "cause", "cause_session",
                                    "liquidity_pct_in_roster", "observed_sessions"])
    man_sha = gz_csv(P, OUT / "cohort_manifest.csv.gz")
    exp = set(L.exposed())
    P["exposed"] = P.origin.isin(exp)

    def summ(df):
        g = df.copy()
        g["event"] = g.ticker + "@" + g.cause_session.fillna("")
        runs = []
        for (tk, ev), h in g.groupby(["ticker", "event"]):
            runs.append(len(h))
        return {"rows": int(len(g)), "exposed_rows": int(g.exposed.sum()), "identities": int(g.a.nunique()), "economic_events": int(g.event.nunique()),
                "origins": int(g.origin.nunique()), "exposed_origins": int(g[g.exposed].origin.nunique()),
                "rows_per_event": {"median": float(np.median(runs)) if runs else 0, "max": int(max(runs)) if runs else 0},
                "by_cause": {k: int(v) for k, v in g.cause.fillna("NONE").str.split(":").str[0].value_counts().items()},
                "by_cause_detail": {k: int(v) for k, v in g.cause.fillna("NONE").value_counts().head(15).items()},
                "by_year": {k: int(v) for k, v in g.origin.str[:4].value_counts().sort_index().items()},
                "liquidity_pct_quartiles": [float(x) for x in np.nanquantile(g.liquidity_pct_in_roster, [0.25, 0.5, 0.75])] if len(g) else [],
                "observed_sessions_median": float(g.observed_sessions.median()) if len(g) else None}
    coh = {c: summ(P[P.cohort == c]) for c in ("COMMON", "B2_ONLY", "A_ONLY")}
    # comparisons with release M2 (B vs current A on the same roster)
    m2 = {"B_only_vs_current_A": int(((P.elig_B) & ~(P.elig_A_current)).sum()), "A_current_only_vs_B": int(((~P.elig_B) & (P.elig_A_current)).sum()),
          "B2_only_vs_current_A": int(((P.elig_B2) & ~(P.elig_A_current)).sum()), "A_current_only_vs_B2": int(((~P.elig_B2) & (P.elig_A_current)).sum()),
          "B2_vs_B_flips": int((P.elig_B2 != P.elig_B).sum()), "frozen_issued_vs_current_A_flips": int((P.frozen_issued != P.elig_A_current).sum())}
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "origins": int(P.origin.nunique()), "roster_rows": int(len(P)),
           "roster_equals_frozen_roster_count_at_every_origin": bool(all(roster_check)), "cohorts": coh, "eligibility_comparisons": m2,
           "per_origin_counts": P.groupby("origin").cohort.value_counts().unstack(fill_value=0).describe().to_dict(),
           "cohort_manifest_content_sha256": man_sha,
           "convention": "select-then-filter, no refill: issued = as-of liquid-250 roster AND eligible; A = the frozen issuance (labels-v2 exist); B2 = roster AND B2-eligible"}
    (OUT / "population.json").write_text(json.dumps(out, indent=1, default=float))
    return out


# ---- labels -------------------------------------------------------------------------------------------------------------------------------------
UNRESOLVED_CLS = {"SHARE_CHANGE_BC_NOT_CONFIRMED_BY_PRICE", "SHARE_CHANGE_INFERRED_FROM_QUANTITY", "QUOTE_UNIT_FLIP", "BREAK_AT_CORPORATE_ACTION", "BREAK_UNEXPLAINED",
                  "BREAK_AFTER_MISSING_SESSIONS"}
UNRESOLVED_KINDS = {"DEMERGER", "CAPITAL_REDUCTION", "CONSOLIDATION", "UNRESOLVED", "SPLIT_TRUNC"}


def stage_labels() -> dict:
    """independent labels for every union row (frozen issuance AND B2-issued) -> labels_L2.csv.gz; validation against labels-v2 on frozen rows."""
    import benchmark_verify_20261125 as BV
    import liquid250_benchmark_20261125 as L
    cA = L.ctx()
    info, row_of = cA["info"], cA["row_of"]
    regular, muhurat, frames, _ = BV.file_sessions()
    rpos = {d: k for k, d in enumerate(regular)}
    w = FEAT / "work_B2"
    meta = pd.read_csv(w / "rows.csv.gz")
    ap = pd.read_csv(B2D / "applied.csv.gz")
    adj = defaultdict(list)
    for r in ap.itertuples():
        adj[int(r.identity)].append((r.session, math.log(float(r.value))))
    no = pd.read_csv(B2D / "pairs_nonordinary.csv.gz")
    bad = defaultdict(list)
    for r in no.itertuples():
        ks = set(str(r.kinds).split("+")) if isinstance(r.kinds, str) else set()
        flg = str(r.flags) if isinstance(r.flags, str) else ""
        if r.cls in UNRESOLVED_CLS or (ks & UNRESOLVED_KINDS and not r.cls.startswith("SHARE_CHANGE_BC")) or "SPLIT_TRUNC_UNRESOLVED" in flg:
            bad[int(r.identity)].append((r.session, r.cls + ("|" + "+".join(sorted(ks & UNRESOLVED_KINDS)) if ks & UNRESOLVED_KINDS else "")))
    last_trade = {}
    sym_dates = defaultdict(list)

    def sym(a, d):
        f = frames.get(d)
        if f is None:
            return None
        for s_ in reversed(info[a]["symbols"]):
            if s_ in f.index:
                return s_
        return None
    out = []
    for r in meta[["origin", "a"]].itertuples():
        o, a = r.origin, int(r.a)
        nxt = regular[rpos[o] + 1] if o in rpos else next(d for d in regular if d > o)
        k = rpos[nxt]
        if k + H - 1 >= len(regular):
            out.append((o, a, nxt, None, np.nan, "IMMATURE"))
            continue
        ex = regular[k + H - 1]
        s0, s1 = sym(a, nxt), sym(a, ex)
        op = float(frames[nxt].loc[s0, "open"]) if s0 else np.nan
        cl = float(frames[ex].loc[s1, "close"]) if s1 else np.nan
        if not np.isfinite(op) or op <= 0:
            out.append((o, a, nxt, ex, np.nan, "ENTRY_BAR_MISSING"))
            continue
        if not np.isfinite(cl) or cl <= 0:
            later = any(sym(a, d) for d in regular[k + H: k + H + 60])
            out.append((o, a, nxt, ex, np.nan, "EXIT_BAR_MISSING_STILL_TRADING" if later else "TERMINAL"))
            continue
        b = [c for s, c in bad.get(a, ()) if nxt < s <= ex]
        if b:
            out.append((o, a, nxt, ex, np.nan, "UNRESOLVED:" + b[0]))
            continue
        y = math.log(cl / op) + sum(lm for s, lm in adj.get(a, ()) if nxt < s <= ex)
        out.append((o, a, nxt, ex, y, "SCORED"))
    Lb = pd.DataFrame(out, columns=["origin", "a", "entry", "exit", "y_L2", "status_L2"])
    v2 = pd.read_csv(RES / "benchmark-verify-20261125" / "labels-v2.csv.gz")
    Lb = Lb.merge(idmap(), on=["origin", "a"], how="left", validate="one_to_one")
    Lb = Lb.merge(v2[["origin", "a", "v2", "cls", "clock_tag"]].rename(columns={"a": "a_frozen"}), on=["origin", "a_frozen"], how="left", validate="many_to_one")
    assert int(Lb.a_frozen.notna().sum()) == len(v2), "every frozen row must map"
    Lb = Lb.drop(columns=["a_frozen"]).merge(idmap(), on=["origin", "a"], how="left")
    lab_sha = gz_csv(Lb, OUT / "labels_L2.csv.gz")
    fz = Lb[Lb.a_frozen.notna()]
    both = fz[np.isfinite(fz.y_L2) & np.isfinite(fz.v2)]
    d = (both.y_L2 - both.v2).abs()
    dis = both[d > 1e-3]
    val = {"frozen_rows": int(len(fz)), "both_finite": int(len(both)), "agree_within_1e-6": int((d <= 1e-6).sum()), "agree_within_1e-3": int((d <= 1e-3).sum()),
           "share_agree_1e-3": float((d <= 1e-3).mean()), "disagree_gt_1e-3": int(len(dis)), "disagreement_by_v2_cls": {k: int(v) for k, v in dis.cls.value_counts().items()},
           "disagreement_by_clock_tag": {k: int(v) for k, v in dis.clock_tag.value_counts().items()},
           "disagreement_abs_quantiles": [float(x) for x in np.quantile(d[d > 1e-3], [0.5, 0.9, 1.0])] if len(dis) else [],
           "L2_unscored_where_v2_finite": {k: int(v) for k, v in fz[np.isfinite(fz.v2) & ~np.isfinite(fz.y_L2)].status_L2.str.split(":").str[0].value_counts().items()},
           "L2_scored_where_v2_missing": int((~np.isfinite(fz.v2) & np.isfinite(fz.y_L2)).sum()),
           "disagreement_sample": dis.assign(diff=d[d > 1e-3]).sort_values("diff", ascending=False).head(25).to_dict("records")}
    new = Lb[Lb.a_frozen.isna()]
    res = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(Lb)), "labels_content_sha256": lab_sha,
           "validation_on_frozen_rows": val, "new_rows": int(len(new)), "new_rows_status": {k: int(v) for k, v in new.status_L2.str.split(":").str[0].value_counts().items()},
           "new_rows_unresolved_detail": {k: int(v) for k, v in new[new.status_L2.str.startswith("UNRESOLVED")].status_L2.value_counts().items()},
           "rule": "entry = first regular session after the origin (open), exit = 20th regular session counting the entry (close); + sum of log M of B2's applied "
                   "split/bonus legs on sessions in (entry, exit]; unresolved if the window holds an unconfirmed / quantity-inferred share change, a quote flip, "
                   "an exchange-basis break, a demerger, capital reduction, consolidation or unresolved wording; rights and cash dividends are price moves"}
    (OUT / "labels.json").write_text(json.dumps(res, indent=1, default=str))
    return {k: v for k, v in res.items()} | {"validation_on_frozen_rows": {k: v for k, v in val.items() if k != "disagreement_sample"}}


if __name__ == "__main__":
    st = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    FEAT.mkdir(parents=True, exist_ok=True)
    fn = {"idmap": stage_idmap, "fix3": stage_fix3, "perturb": stage_perturb, "perturb_material": stage_perturb_material, "population": stage_population, "labels": stage_labels}
    r = stage_features(sys.argv[2]) if st == "features" else (stage_rekey(sys.argv[2]) if st == "rekey" else fn[st]())
    print(json.dumps(r, indent=1, default=str)[:15000])
