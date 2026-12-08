#!/usr/bin/env python3
"""Model-input qualification gate for the A1-design forecasting paths (STACK_FWD v1/v2, research snapshots). Breadth incident, 8 Dec 2026.

The 4 Dec 2026 STACK_FWD issues ran on a shared market-context input (asof_breadth) that was missing at the live origin and silently became 0 in the
design, outside 0.04-0.96 in training; every test passed. This gate is run on the actual live feature matrix, the actual transformed design and the actual
frozen model BEFORE any record is written, and separates:

  HARD failures   the inputs are not what the model was trained on, or are invalid: no qualified inference, the caller must refuse and write nothing
  WARNINGS        genuine values outside the training support, coverage shifts, stale optional sources, unusual model disagreement: recorded, never
                  clipped, never used to alter a score (the registered methods have no abstention rule)

qualify(...) returns a receipt (status QUALIFIED | FAILED, every check with its evidence, and the hashes that bind the inputs to the issue). It reads no
outcome and no label after the frozen benchmark."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math

import numpy as np
import pandas as pd

GATE_VERSION = "TR_MODEL_INPUT_GATE_V1"

# mathematical validity domains of the raw feature values (closed intervals; None = unbounded). A value outside is invalid, not unusual.
DOMAIN = {
    **{f: (-1.0, None) for f in ("mom21", "mom63", "mom126", "mom12_1", "rev5", "ma50_gap", "ma50_200_gap", "sec_mom63", "resid_mom63", "bench_mom63")},
    **{f: (0.0, None) for f in ("vol21", "vol63", "vol252", "range21", "idio_vol63", "vol_ewma20", "downside_vol63", "dist_low252", "ann_cnt21", "neg21", "pos21",
                                "mgmt63", "ins_pledge_create63", "ins_pledge_invoke126")},
    "prox252": (0.0, 1.0), "sec_breadth": (0.0, 1.0), "asof_breadth": (0.0, 1.0), "e_loss": (0.0, 1.0),
    "dp21": (0.0, 100.0), "dp_signed21": (-100.0, 100.0), "log_traded_value": (14.0, 35.0), "deliv_value63": (9.0, 35.0),
    "bench_vol21": (0.0, 0.25), "e_margin": (-1.0, 1.0), "e_margin_chg": (-1.0, 1.0),
}
CONTEXT_REQUIRED = ("bench_mom63", "bench_vol21", "asof_breadth")
REQUIRED_FAMILIES = ("PRICE", "VOL")           # finite for every issued row by the eligibility rule (historical coverage 1.0)
UNIT_HARD_IQR, UNIT_WARN_IQR = 50.0, 5.0
COVERAGE_WARN = 0.20
PARTIAL_GENERATION_SHARE = 0.05    # a required feature missing on more than 5% of live rows is a broken build, not a few new listings
REF_ORIGINS = 13


def sha_array(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(np.asarray(a, dtype=np.float64)).tobytes()).hexdigest()


def canon(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _scale(v: np.ndarray) -> float:
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return math.nan
    q1, q3 = np.percentile(v, [25, 75])
    mad = 1.4826 * float(np.median(np.abs(v - np.median(v))))
    return max(float(q3 - q1), mad, float(v.std()), 1e-12)


def qualify(*, study: str, X: np.ndarray, names: list[str], meta: pd.DataFrame, families: dict, live_origin: str, live_i: int, expected_members: int,
            expected_names: list[str], expected_families: dict, breadth_reference: dict, Z: np.ndarray | None = None, model: dict | None = None,
            model_blob: bytes | None = None, model_sha256: str | None = None, frozen: dict | None = None, sources: dict | None = None,
            training_origins: list[str] | None = None) -> dict:
    """X/names/meta/families: the live build (every row, historical and live); Z: the design of every row (A1 design order); model: the unpickled
    {"ridge", "gbt"} and its bytes; frozen: {"X", "names", "keys"} the frozen A1 matrix keyed by (origin, frozen a) with "map" (origin, a) -> a_frozen
    for the historical-parity check; sources: freshness manifest {name: {"newest": iso date, "required": bool, "max_age_days": int}} plus
    "bench_last_finite" (iso date)."""
    hard, warn, info = [], [], {}

    def H(code, **ev):
        hard.append({"check": code, **ev})

    def W(code, **ev):
        warn.append({"check": code, **ev})

    # schema -------------------------------------------------------------------------------------------------------------------------------------
    if list(names) != list(expected_names):
        H("FEATURE_SCHEMA", reason="feature names or their order differ from the frozen design", got=list(names)[:60], expected=list(expected_names)[:60])
    if json.dumps(families) != json.dumps(expected_families):
        H("FAMILY_SCHEMA", reason="family composition or order differs from the registered design", got=families, expected=expected_families)
    if X.shape != (len(meta), len(names)):
        H("MATRIX_SHAPE", got=list(X.shape), rows=len(meta), names=len(names))
        return _receipt(study, live_origin, hard, warn, info, X, Z, model_sha256, breadth_reference)
    col = {f: j for j, f in enumerate(names)}
    origins = meta["origin"].astype(str).to_numpy()
    live = origins == live_origin
    # live population ---------------------------------------------------------------------------------------------------------------------------
    nl = int(live.sum())
    info["live_rows"] = nl
    if nl == 0 or nl != expected_members:
        H("LIVE_POPULATION", reason="live rows differ from the as-of roster members with a close at the origin", live_rows=nl, expected=expected_members)
    if meta.loc[live, "a"].duplicated().any():
        H("LIVE_POPULATION", reason="duplicate issuer id among live rows")
    if nl and set(meta.loc[live, "i"].astype(int)) != {int(live_i)}:
        H("LIVE_SESSION", reason="live rows are not at the live panel session", sessions=sorted(set(meta.loc[live, "i"].astype(int))), expected=int(live_i))
    later = sorted({o for o in origins if o > live_origin})
    if later:
        H("FUTURE_ORIGIN", reason="rows dated after the live origin exist in the build", origins=later[:5])
    if sources is not None and sources.get("bench_last_finite") != live_origin:
        H("BENCHMARK_STALE", reason="the benchmark index has no finite close at the live origin", bench_last_finite=sources.get("bench_last_finite"))
    if nl == 0:
        return _receipt(study, live_origin, hard, warn, info, X, Z, model_sha256, breadth_reference)
    XL = X[live]
    # shared market context -----------------------------------------------------------------------------------------------------------------------
    for f in CONTEXT_REQUIRED:
        if f not in col:
            continue
        v = XL[:, col[f]]
        if not np.isfinite(v).all():
            H("CONTEXT_MISSING", feature=f, reason="a required shared market-context input is missing at the live origin (never substituted)", missing=int((~np.isfinite(v)).sum()))
        elif len(np.unique(v)) != 1:
            H("CONTEXT_NOT_SHARED", feature=f, reason="a market-context input differs across live rows", values=sorted({float(x) for x in v})[:5])
    if "asof_breadth" in col:
        v = XL[:, col["asof_breadth"]]
        ref = breadth_reference.get("value") if breadth_reference else None
        info["asof_breadth"] = {"live": float(v[0]) if np.isfinite(v).all() else None, "reference": ref, "reference_detail": breadth_reference}
        if ref is None or breadth_reference.get("status") != "OK":
            H("BREADTH_REFERENCE_UNAVAILABLE", reason="the independent as-of breadth reference cannot be computed at the live origin", detail=breadth_reference)
        elif np.isfinite(v).all() and float(np.abs(v - ref).max()) > 1e-12:
            H("BREADTH_MISMATCH", reason="live breadth differs from the independent as-of reference (stale, wrong roster or wrong momentum)", live=float(v[0]), reference=ref)
    # required families ---------------------------------------------------------------------------------------------------------------------------
    # per-row gaps (e.g. a listing younger than the 252-session lookback, admitted by the registered live roster rule but never present in training,
    # where issuance also required eligibility) get A1's neutral missing rank: a support warning listing the rows; a broad gap is a broken build
    short_rows = {}
    for g in REQUIRED_FAMILIES:
        for f in families.get(g, []):
            badm = ~np.isfinite(XL[:, col[f]])
            if badm.mean() > PARTIAL_GENERATION_SHARE:
                H("REQUIRED_FEATURE_MISSING", feature=f, family=g, rows=int(badm.sum()), share=round(float(badm.mean()), 4))
            elif badm.any():
                for a_ in meta.loc[live, "a"].to_numpy()[badm]:
                    short_rows.setdefault(int(a_), []).append(f)
    if short_rows:
        W("ROWS_OUTSIDE_TRAINING_SUPPORT", reason="required features missing for a few live rows (neutral rank in the design; never in training)",
          rows=len(short_rows), detail={str(k): v for k, v in sorted(short_rows.items())})
    # validity domains ----------------------------------------------------------------------------------------------------------------------------
    for f, (lo, hi) in DOMAIN.items():
        if f not in col:
            continue
        v = XL[:, col[f]]
        v = v[np.isfinite(v)]
        out = int(((v < lo) if lo is not None else np.zeros(len(v), bool)).sum() + ((v > hi) if hi is not None else np.zeros(len(v), bool)).sum())
        if out:
            H("DOMAIN", feature=f, rows=out, domain=[lo, hi], examples=[float(x) for x in v[((v < lo) if lo is not None else False) | ((v > hi) if hi is not None else False)][:3]])
    # reference distribution: the last REF_ORIGINS frozen origins in the same build ------------------------------------------------------------------
    hist_o = sorted({o for o in origins if o < live_origin})[-REF_ORIGINS:]
    ref_m = np.isin(origins, hist_o)
    shifts = {}
    for f, j in col.items():
        hv, lv = X[ref_m, j], XL[:, j]
        hcov, lcov = float(np.isfinite(hv).mean()) if ref_m.any() else math.nan, float(np.isfinite(lv).mean())
        if math.isfinite(hcov) and abs(lcov - hcov) > COVERAGE_WARN:
            W("COVERAGE_SHIFT", feature=f, live_coverage=round(lcov, 3), reference_coverage=round(hcov, 3))
        s = _scale(hv)
        if np.isfinite(lv).sum() >= 5 and math.isfinite(s) and f not in CONTEXT_REQUIRED:
            z = abs(float(np.nanmedian(lv)) - float(np.nanmedian(hv))) / s
            shifts[f] = round(z, 3)
            if z > UNIT_HARD_IQR:
                H("UNIT_SCALE", feature=f, reason="live median is far outside the recent distribution (unit or column error)", shift_in_scale_units=round(z, 1))
            elif z > UNIT_WARN_IQR:
                W("FEATURE_SHIFT", feature=f, shift_in_scale_units=round(z, 2))
    info["median_shift_scale_units"] = shifts
    # context against the training support (warning only: genuine values are never clipped) ------------------------------------------------------
    tr_m = np.isin(origins, training_origins) if training_origins is not None else (origins < live_origin)
    for f in CONTEXT_REQUIRED:
        if f in col and np.isfinite(XL[:, col[f]]).all():
            h = X[tr_m, col[f]]
            h = h[np.isfinite(h)]
            v = float(XL[0, col[f]])
            if len(h) and (v < h.min() or v > h.max()):
                W("CONTEXT_OUTSIDE_TRAINING_SUPPORT", feature=f, value=v, training_min=float(h.min()), training_max=float(h.max()))
            if len(h):
                info.setdefault("context_training_percentile", {})[f] = round(float((h < v).mean()), 4)
    # historical parity against the frozen matrix ------------------------------------------------------------------------------------------------
    if frozen is not None:
        info["historical_parity"] = par = historical_parity(X, names, meta, frozen)
        for g, r in par.items():
            if g in ("CONTEXT", "PRICE", "VOL") and r["mismatch_cells"]:
                H("HISTORICAL_PARITY", family=g, reason="historical price or market-context values differ from the frozen matrix (exact on 182,245 rows at 4 Dec 2026)", **r)
            elif r["mismatch_cells"]:
                W("HISTORICAL_DRIFT", family=g, **{k: v for k, v in r.items() if k != "examples"})
    # sources ------------------------------------------------------------------------------------------------------------------------------------
    if sources is not None:
        od = pd.Timestamp(live_origin)
        today = pd.Timestamp(dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date())
        for name, s in sources.items():
            if not isinstance(s, dict):
                continue
            nw = s.get("newest")
            age = None if nw is None else (od - pd.Timestamp(nw)).days
            if nw is not None and pd.Timestamp(nw) > today:
                H("SOURCE_FUTURE_DATED", source=name, newest=nw)
            elif nw is None or (s.get("max_age_days") is not None and age > s["max_age_days"]):
                (H if s.get("required") else W)("SOURCE_STALE", source=name, newest=nw, age_days=age, max_age_days=s.get("max_age_days"), note=s.get("note"))
        info["sources"] = sources
    # design and model ----------------------------------------------------------------------------------------------------------------------------
    if Z is not None:
        ZL = Z[live]
        nctx = len(families.get("CONTEXT", []))
        nind = sum(1 for g in families if g in ("EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS", "SECTOR", "DELIVERY"))
        nrank = Z.shape[1] - nctx - nind
        if not np.isfinite(ZL).all():
            H("DESIGN_NONFINITE", cells=int((~np.isfinite(ZL)).sum()))
        if nrank < 0 or (np.abs(ZL[:, :nrank]) > 0.5 + 1e-12).any():
            H("DESIGN_RANK_RANGE", reason="a cross-sectional rank column is outside (-0.5, 0.5)")
        ind = ZL[:, nrank: nrank + nind]
        if not np.isin(ind, (0.0, 1.0)).all():
            H("DESIGN_INDICATOR", reason="a missing indicator is not 0/1")
        cx = ZL[:, Z.shape[1] - nctx:]
        raw = XL[:, [col[f] for f in families.get("CONTEXT", [])]]
        sub = np.isfinite(raw) & (cx != raw)
        if sub.any() or (~np.isfinite(raw)).any():
            H("DESIGN_CONTEXT_SUBSTITUTION", reason="the design's context columns are not the raw context values (missing-value substitution)",
              design=[float(x) for x in cx[0]], raw=[float(x) if np.isfinite(x) else None for x in raw[0]])
        info["design_width"] = int(Z.shape[1])
    if model is not None:
        if model_blob is not None and hashlib.sha256(model_blob).hexdigest() != model_sha256:
            H("MODEL_ARTIFACT", reason="model bytes do not match the recorded hash")
        try:
            g_in = int(model["gbt"].n_features_in_)
            r_in = int(np.asarray(model["ridge"][0] if isinstance(model["ridge"], tuple) else model["ridge"]["coef"] if isinstance(model["ridge"], dict) else model["ridge"].coef_).shape[-1])
        except Exception as e:   # noqa: BLE001
            g_in = r_in = None
            H("MODEL_ARTIFACT", reason=f"model object unreadable: {type(e).__name__}")
        if Z is not None and g_in is not None and (g_in != Z.shape[1] or r_in != Z.shape[1]):
            H("MODEL_INPUT_DIMENSION", gbt=g_in, ridge=r_in, design=int(Z.shape[1]))
    return _receipt(study, live_origin, hard, warn, info, X[live] if len(X) else X, Z[live] if Z is not None else None, model_sha256, breadth_reference)


def model_disagreement(ridge_live: np.ndarray, gbt_live: np.ndarray, hist: list[float]) -> dict | None:
    """warning when the live within-origin correlation of the two members is below every one of the reference origins' (hist)."""
    from scipy.stats import spearmanr
    r = float(spearmanr(ridge_live, gbt_live)[0])
    if hist and r < min(hist):
        return {"check": "MODEL_DISAGREEMENT", "live_ridge_gbt_spearman": round(r, 4), "reference_min": round(min(hist), 4), "reference_median": round(float(np.median(hist)), 4)}
    return None


def historical_parity(X, names, meta, frozen) -> dict:
    """frozen-origin rows of the live build vs the frozen A1 matrix, per family, keyed by (origin, frozen issuer id)."""
    fX, fnames, fkeys = frozen["X"], list(frozen["names"]), frozen["keys"]          # fkeys: DataFrame origin, a (frozen ids), row position
    m = meta[["origin", "a"]].reset_index().rename(columns={"index": "row"})
    if frozen.get("map") is not None:
        m = m.merge(frozen["map"], on=["origin", "a"], how="inner")
    else:
        m["a_frozen"] = m["a"]
    j = m.merge(fkeys.rename(columns={"a": "a_frozen", "row": "frow"}), on=["origin", "a_frozen"], how="inner")
    out = {}
    for g, fs in frozen["families"].items():
        fs = [f for f in fs if f in names and f in fnames]
        if not fs:
            continue
        A_ = X[np.ix_(j["row"].to_numpy(), [names.index(f) for f in fs])]
        B_ = fX[np.ix_(j["frow"].to_numpy(), [fnames.index(f) for f in fs])]
        both = np.isfinite(A_) & np.isfinite(B_)
        diff = both & (np.abs(A_ - B_) > 1e-9 * np.maximum(1.0, np.abs(B_)))
        exist = np.isfinite(A_) != np.isfinite(B_)
        bad = diff | exist
        ex = []
        for r_, c_ in zip(*np.where(bad)):
            if len(ex) >= 5:
                break
            ex.append({"origin": j["origin"].iloc[r_], "a_frozen": int(j["a_frozen"].iloc[r_]), "feature": fs[c_], "build": float(A_[r_, c_]) if np.isfinite(A_[r_, c_]) else None,
                       "frozen": float(B_[r_, c_]) if np.isfinite(B_[r_, c_]) else None})
        out[g] = {"rows_compared": int(len(j)), "cells": int(A_.size), "mismatch_cells": int(bad.sum()), "value_diff_cells": int(diff.sum()),
                  "existence_diff_cells": int(exist.sum()), "mismatch_share": float(bad.mean()) if A_.size else 0.0,
                  "max_abs_diff": float(np.abs(A_ - B_)[both].max()) if both.any() else 0.0, "examples": ex}
    return out


def _receipt(study, live_origin, hard, warn, info, XL, ZL, model_sha256, breadth_reference) -> dict:
    r = {"schema": GATE_VERSION, "study": study, "origin": live_origin, "status": "FAILED" if hard else "QUALIFIED", "hard_failures": hard, "warnings": warn,
         "info": info, "live_feature_sha256": sha_array(XL) if XL is not None and len(XL) else None, "live_design_sha256": sha_array(ZL) if ZL is not None and len(ZL) else None,
         "model_sha256": model_sha256}
    r["receipt_sha256"] = canon({k: v for k, v in r.items() if k != "info"})
    return r


def failure_reason(receipt: dict) -> str:
    return "INPUT_GATE_FAILED: " + "; ".join(f"{h['check']}" + (f"[{h.get('feature') or h.get('family') or h.get('source')}]" if (h.get('feature') or h.get('family') or h.get('source')) else "")
                                            for h in receipt["hard_failures"])
