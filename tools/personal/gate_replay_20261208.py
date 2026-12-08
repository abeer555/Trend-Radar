#!/usr/bin/env python3
"""Real-data acceptance of the model-input gate (breadth incident, 8 Dec 2026): the preserved 4 Dec STACK_FWD v1/v2 builds and their registered frozen
models, run through stack_live_inputs.gate as issued (breadth missing -> design 0), as corrected, and under the required mutations. Outcome-free.
Output: research/breadth-incident-20261208/gate_replay.json"""
from __future__ import annotations

import copy
import datetime as dt
import json
import pickle
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
INC = RES / "breadth-incident-20261208"
ORIGIN = "2026-12-04"


def main() -> int:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import model_input_gate as G
    import stack_live_inputs as S
    c = L.ctx()
    dates = list(c["bp"].dates)
    i = dates.index(ORIGIN)
    br = S.live_breadth(c, i)
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "origin": ORIGIN, "live_breadth": br, "reference": S.reference_breadth(c, i), "cases": {}}
    # population: the registered live roster (members with a close) vs the historical issuance rule (roster AND panelfeat eligibility at the origin)
    from app.forecast import pitroster as PR
    ros = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
    row_of, bp, el = c["row_of"], c["bp"], c["bf"]["eligible"]
    mem = [int(a) for a in ros["members"] if row_of[a] >= 0 and np.isfinite(bp.close[row_of[a], i])]
    inel = [a for a in mem if not bool(el[row_of[a], i])]
    out["population"] = {"live_members": len(mem), "ineligible_under_historical_rule": len(inel),
                         "ineligible": [{"a": a, "symbol": c["info"][a]["symbols"][-1], "bars_253": int(np.isfinite(bp.close[row_of[a], max(0, i - 252): i + 1]).sum())} for a in inel]}
    print("population", out["population"], flush=True)
    for study, jdir, excl in (("STACK_FWD_v1", "stack-fwd", ()), ("STACK_FWD_v2", "stack-fwd-v2", ("INSIDER",))):
        src = INC / "issued-20261204-work" / ("stack-fwd-v1" if study.endswith("v1") else "stack-fwd-v2")
        recs = [json.loads(l)["body"] for l in (RES / jdir / "predictions.ndjson").read_text().splitlines() if l.strip()]
        h = next(r["model_sha256"] for r in recs if r.get("origin") == ORIGIN and r.get("kind") == "FORECAST")
        blob = (RES / jdir / "models" / f"{h}.pkl").read_bytes()
        mdl = pickle.loads(blob)
        tmp = Path(tempfile.mkdtemp(prefix="gate-replay-"))
        try:
            def run(name, mutate_X=None, mutate_names=None, mutate_Z=None, mutate_meta=None, mdl_=mdl, blob_=blob, members=None, sources_patch=None, set_breadth=True):
                w = tmp / name
                shutil.copytree(src, w)
                w.chmod(0o755)
                for f in w.iterdir():
                    f.chmod(0o644)
                if set_breadth:
                    S.set_live_breadth(w, ORIGIN, br["value"])
                d = np.load(w / "features.npz", allow_pickle=True)
                X, names = d["X"].copy(), list(d["names"])
                meta = pd.read_csv(w / "rows.csv.gz")
                if mutate_X:
                    mutate_X(X, names, meta)
                if mutate_names:
                    names = mutate_names(names)
                if mutate_meta:
                    meta = mutate_meta(meta)
                np.savez_compressed(w / "features.npz", X=X, names=np.array(names))
                fam = json.loads((w / "families.json").read_text())
                Z, _ = A.design(X, meta, fam, names, list(fam))
                if mutate_Z:
                    mutate_Z(Z, meta, fam)
                orig = S.sources_manifest
                if sources_patch:
                    S.sources_manifest = lambda c_, o_, f_: {**orig(c_, o_, f_), **sources_patch}
                try:
                    nmem = members if members is not None else int((meta["origin"] == ORIGIN).sum())
                    r = S.gate(study=study, work=w, c=c, origin=ORIGIN, i=i, members=239 if members is None else nmem, Z=Z, meta=meta, mdl=mdl_, blob=blob_, h=h, excluded=excl)
                finally:
                    S.sources_manifest = orig
                return {"status": r["status"], "hard": sorted({x["check"] for x in r["hard_failures"]}), "warnings": sorted({x["check"] + ":" + str(x.get("feature") or x.get("source") or x.get("family") or "") for x in r["warnings"]}),
                        "info": {k: r["info"].get(k) for k in ("asof_breadth", "historical_parity", "context_training_percentile", "ridge_gbt_spearman_reference")} if name in ("issued", "corrected") else None}

            jb = lambda names: names.index("asof_breadth")   # noqa: E731
            live = lambda meta: (meta["origin"] == ORIGIN).to_numpy()   # noqa: E731
            stale = next(r["asof_breadth_mom63"] for r in json.loads((L.OUT / "issuance.json").read_text())["per_origin"] if r["origin"] == "2026-10-19")
            from app.forecast import pitroster as PR
            mom = np.full((len(c["info"]), len(dates)), np.nan)
            ok = c["row_of"] >= 0
            mom[ok] = c["bf"]["X"]["mom63"][c["row_of"][ok]]
            wrong_roster = PR.peer_breadth(mom, PR.roster_at(c["V"], i, liquid_top=700, min_observed=120))
            first_hist = sorted(set(pd.read_csv(src / "rows.csv.gz", usecols=["origin"])["origin"]))[100]

            def m_future(X, names, meta):
                k = np.where((meta["origin"] == first_hist).to_numpy())[0]
                X[k, names.index("mom21")] = X[k, names.index("mom21")] + 0.05          # a later price leaking into one historical origin

            def m_swap(X, names, meta):
                a_, b_ = names.index("mom21"), names.index("log_traded_value")
                X[:, [a_, b_]] = X[:, [b_, a_]]

            def m_ctx_sub(Z, meta, fam):
                Z[live(meta), -1] = 0.0

            bad_blob = blob[:-10] + b"0123456789"
            small = copy.deepcopy(mdl)
            small["gbt"].n_features_in_ = mdl["gbt"].n_features_in_ - 1
            cases = {
                "issued": run("issued", set_breadth=False),
                "corrected": run("corrected"),
                "M01_missing_breadth_to_zero": run("m01", mutate_X=lambda X, n, m: X.__setitem__((live(m), jb(n)), np.nan)),
                "M02_stale_breadth_reused": run("m02", mutate_X=lambda X, n, m: X.__setitem__((live(m), jb(n)), stale)),
                "M03_wrong_breadth_roster": run("m03", mutate_X=lambda X, n, m: X.__setitem__((live(m), jb(n)), wrong_roster)),
                "M04_wrong_column_order_values": run("m04", mutate_X=m_swap),
                "M04b_wrong_column_order_names": run("m04b", mutate_names=lambda n: n[1:2] + n[:1] + n[2:]),
                "M05_future_data_in_history": run("m05", mutate_X=m_future),
                "M06_breadth_in_percent": run("m06", mutate_X=lambda X, n, m: X.__setitem__((live(m), jb(n)), 100 * br["value"])),
                "M06b_bench_vol_scaled": run("m06b", mutate_X=lambda X, n, m: X.__setitem__((live(m), n.index("bench_vol21")), 100 * X[live(m), n.index("bench_vol21")])),
                "M07_traded_value_in_lakhs": run("m07", mutate_X=lambda X, n, m: X.__setitem__((live(m), n.index("log_traded_value")), X[live(m), n.index("log_traded_value")] - np.log(1e5))),
                "M07b_delivery_fraction_x100_partial": run("m07b", mutate_X=lambda X, n, m: X.__setitem__((np.where(live(m))[0][:50], n.index("dp21")), 100 * X[np.where(live(m))[0][:50], n.index("dp21")])),
                "M08_invalid_model_bytes": run("m08", blob_=bad_blob),
                "M08b_model_width": run("m08b", mdl_=small),
                "M09_stale_benchmark": run("m09", sources_patch={"bench_last_finite": "2026-12-03"}),
                "M10_partial_generation_rows": run("m10", members=260),
                "M10b_partial_generation_price_nan": run("m10b", mutate_X=lambda X, n, m: X.__setitem__((np.where(live(m))[0][:30], n.index("vol63")), np.nan)),
                "M11_missingness_substitution_in_design": run("m11", mutate_Z=m_ctx_sub),
            }
            out["cases"][study] = cases
            for k, v in cases.items():
                print(study, k, v["status"], v["hard"], flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    (INC / "gate_replay.json").write_text(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
