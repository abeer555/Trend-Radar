#!/usr/bin/env python3
"""Breadth incident (8 Dec 2026): outcome-free reconstruction of the STACK_FWD live-breadth defect.

  1. production as-of breadth (issuance.json, frozen 25 Nov) vs the independent reference (breadth_reference.py) at every frozen origin
  2. live sessions after the frozen table: production function (pitroster) vs the reference, plus a provider-basis momentum cross-check
  3. the issued 2026-12-04 STACK_FWD v1/v2 records reproduced exactly from the preserved emit work folders and the registered frozen models
     (breadth NaN -> design 0), then the diagnostic counterfactual with the reference breadth (never a replacement forecast)
Reads no outcome, label after 2026-10-19 or sealed record. Output: research/breadth-incident-20261208/incident.json"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402
import breadth_reference as BR                  # noqa: E402

RES = trhome.research()
OUT = RES / "breadth-incident-20261208"
ISSUED = OUT / "issued-20261204-work"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def journal(name: str, origin: str) -> list[dict]:
    p = RES / name / "predictions.ndjson"
    return [b for b in (json.loads(l)["body"] for l in p.read_text().splitlines() if l.strip()) if b.get("origin") == origin and b.get("kind") == "FORECAST"]


def reproduce(study: str, model_dir: str, origin: str, br_value: float) -> dict:
    import agg_all_signals_a1 as A
    w = ISSUED / study
    d = np.load(w / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(w / "rows.csv.gz")
    fam = json.loads((w / "families.json").read_text())
    live = (meta["origin"] == origin).to_numpy()
    jb = names.index("asof_breadth")
    issued_ctx = {f: X[live, names.index(f)] for f in fam["CONTEXT"]}
    recs = journal(model_dir, origin)
    mh = {r["model_sha256"] for r in recs}
    assert len(mh) == 1
    h = mh.pop()
    blob = (RES / model_dir / "models" / f"{h}.pkl").read_bytes()
    assert hashlib.sha256(blob).hexdigest() == h
    m = pickle.loads(blob)

    def score(Xv):
        Z, _ = A.design(Xv, meta, fam, names, list(fam))
        Zl = Z[live]
        r_, g_ = A.rpred(m["ridge"], Zl), m["gbt"].predict(Zl)
        return Zl, r_, g_, 0.5 * (r_ + g_)

    Zl, r0, g0, s0 = score(X)
    a_live = meta.loc[live, "a"].to_numpy()
    by_a = {int(r["a"]): r for r in recs}
    iss = np.array([by_a[int(a)]["stack_pp"] for a in a_live])
    iss_r = np.array([by_a[int(a)]["all_ridge_pp"] for a in a_live])
    iss_g = np.array([by_a[int(a)]["all_gbt_pp"] for a in a_live])
    bcol = Zl.shape[1] - len(fam["CONTEXT"]) + fam["CONTEXT"].index("asof_breadth")
    X1 = X.copy()
    X1[live, jb] = br_value
    _, r1, g1, s1 = score(X1)

    def agree(a, b, k=20):
        ta, tb = set(np.argsort(-a)[:k]), set(np.argsort(-b)[:k])
        ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
        return {"spearman": float(spearmanr(a, b)[0]), "kendall": float(kendalltau(a, b)[0]), f"top{k}_overlap": len(ta & tb),
                "median_abs_rank_displacement": float(np.median(np.abs(ra - rb))), "max_abs_rank_displacement": float(np.abs(ra - rb).max())}

    return {"study": study, "records": int(live.sum()), "journal_records": len(recs), "model_sha256": h,
            "issued_context_values": {k: {"nan": int(np.isnan(v).sum()), "unique": sorted({float(x) for x in v[np.isfinite(v)]})[:3]} for k, v in issued_ctx.items()},
            "design_breadth_column_issued": sorted({float(x) for x in Zl[:, bcol]}),
            "reproduction_max_abs": {"stack": float(np.abs(s0 - iss).max()), "ridge": float(np.abs(r0 - iss_r).max()), "gbt": float(np.abs(g0 - iss_g).max())},
            "counterfactual_breadth": br_value,
            "issued_vs_counterfactual": {"stack": agree(s0, s1), "ridge": agree(r0, r1), "gbt": agree(g0, g1)},
            "prediction_shift_pp": {"stack_mean": float((s1 - s0).mean()), "stack_sd": float((s1 - s0).std()), "ridge_mean": float((r1 - r0).mean()), "ridge_sd": float((r1 - r0).std()),
                                    "gbt_mean": float((g1 - g0).mean()), "gbt_sd": float((g1 - g0).std())},
            "dispersion_sd_pp": {"issued_stack": float(s0.std()), "counterfactual_stack": float(s1.std()), "issued_gbt": float(g0.std()), "counterfactual_gbt": float(g1.std())}}


def main() -> int:
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = dt.datetime.now()
    c = L.ctx()
    V, bp, row_of = c["V"], c["bp"], c["row_of"]
    dates = list(bp.dates)
    iss = json.loads((L.OUT / "issuance.json").read_text())
    per = {r["origin"]: r for r in iss["per_origin"]}
    cl = BR.identity_close(bp.close, row_of)
    # 1. frozen origins
    rows = []
    for o, r in per.items():
        i = dates.index(o)
        ref = BR.breadth(V, cl, i)
        prod = r["asof_breadth_mom63"]
        rows.append({"origin": o, "production": prod, "reference": ref["value"], "members": ref["members"], "finite": ref["finite_momentum"], "roster_frozen": r["roster"]})
    fr = pd.DataFrame(rows)
    both = fr.dropna(subset=["production", "reference"])
    frozen = {"origins": len(fr), "both_finite": len(both), "max_abs_diff": float((both["production"] - both["reference"]).abs().max()),
              "roster_size_mismatch": int((fr["members"] != fr["roster_frozen"]).sum()), "production_none": int(fr["production"].isna().sum()),
              "reference_none": int(fr["reference"].isna().sum()), "range": [float(both["production"].min()), float(both["production"].max())],
              "mean": float(both["production"].mean()), "q01_q99": [float(both["production"].quantile(.01)), float(both["production"].quantile(.99))],
              "last_origin": max(per)}
    print("frozen", frozen, flush=True)
    # 2. live sessions after the frozen table
    mom_id = np.full((len(c["info"]), len(dates)), np.nan)
    ok = row_of >= 0
    mom_id[ok] = c["bf"]["X"]["mom63"][row_of[ok]]
    p = c["p"]                                                            # provider store panel (adjusted closes) for the cross-check
    pdates = {d: k for k, d in enumerate(p.dates)}
    st_of = c["st_of"]
    live = []
    first_after = dates.index(max(per)) + 1
    for i in range(first_after, len(dates)):
        ros = PR.roster_at(V, i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
        prod = PR.peer_breadth(mom_id, ros)
        ref = BR.breadth(V, cl, i)
        mem = BR.roster(V, i)
        k = pdates.get(dates[i])
        prov = None
        if k is not None and k >= 63:
            sr = [st_of[a] for a in mem if st_of[a] >= 0]
            with np.errstate(all="ignore"):
                pm = p.close[sr, k] / p.close[sr, k - 63] - 1
            pm = pm[np.isfinite(pm)]
            prov = {"value": float((pm > 0).mean()), "names": int(len(pm))}
        live.append({"session": dates[i], "production_function": prod, "reference": ref["value"], "members": ref["members"], "finite": ref["finite_momentum"],
                     "same_members": sorted(mem) == sorted(int(a) for a in ros["members"]), "provider_basis": prov,
                     "in_frozen_table": dates[i] in per, "value_stack_fwd_used": None})
    print("live", [(r["session"], r["production_function"], r["reference"]) for r in live], flush=True)
    br_dec4 = next(r["reference"] for r in live if r["session"] == "2026-12-04")
    assert br_dec4 == next(r["production_function"] for r in live if r["session"] == "2026-12-04")
    # 3. the issued 4 Dec records
    rep = [reproduce("stack-fwd-v1", "stack-fwd", "2026-12-04", br_dec4), reproduce("stack-fwd-v2", "stack-fwd-v2", "2026-12-04", br_dec4)]
    for r in rep:
        print(r["study"], r["reproduction_max_abs"], r["issued_vs_counterfactual"]["stack"], flush=True)
    out = {"schema": "TR_BREADTH_INCIDENT_V1", "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "outcomes_read": False,
           "code_sha256": {"this": sha(Path(__file__)), "breadth_reference": sha(ROOT / "tools/personal/breadth_reference.py"),
                           "agg_all_signals_a1": sha(ROOT / "tools/personal/agg_all_signals_a1.py"), "stack_fwd": sha(ROOT / "tools/personal/stack_fwd.py"),
                           "stack_fwd_v2": sha(ROOT / "tools/personal/stack_fwd_v2.py"), "pitroster": sha(ROOT / "backend/app/forecast/pitroster.py")},
           "issuance_sha256": iss["sha256"], "panel_last_session": dates[-1], "frozen_origins": frozen, "live_sessions": live, "issued_20261204": rep,
           "runtime_s": (dt.datetime.now() - t0).total_seconds()}
    fr.to_csv(OUT / "frozen_breadth_reference.csv", index=False)
    (OUT / "incident.json").write_text(json.dumps(out, indent=1, default=str))
    print("written", OUT / "incident.json", out["runtime_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
