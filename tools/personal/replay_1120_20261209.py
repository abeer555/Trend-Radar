#!/usr/bin/env python3
"""Bounded investigation of the 2026-11-20 replay discrepancy (prospective evidence directive, 9 Dec 2026, Part IV s11). Research only; reads FORECAST
records of the 2026-11-20 LATE STACK_FWD_v1 pipeline test (never counted, never scored; no outcome is read) and the preserved 9 Dec research build
(realize-20261209/opwork-2026-12-09, a copy of research-snapshots/_work for snapshot 2026-12-09__20261209T135545Z). Writes integrity-20261209/replay-1120.json.

Three objectives, kept apart:
  A  original records under the original implementation and inputs: the earlier receipts (the 1 Dec dry run and snapshot 2026-12-04__20261207T223255Z,
     research_snapshot.py f9b3827a) reproduced them with max |diff| 0.0; not re-run here (those inputs are not all retained)
  B  current code and current inputs with the ORIGINAL semantics: live as-of breadth NaN (the design's 0), as when the records were written
  C  the corrected counterfactual: the same build with the corrected as-of breadth (what every snapshot since 2026-12-04__20261207T235352Z reports)
Matching is by exchange symbol (issuer ids and idents renumber between builds); each comparison reports matched, unmatched and per-row differences."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
BUILD = RES / "realize-20261209" / "opwork-2026-12-09"
SNAP = RES / "research-snapshots" / "2026-12-09__20261209T135545Z"
OUT = RES / "integrity-20261209"
ORIGIN = "2026-11-20"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run() -> dict:
    import agg_all_signals_a1 as A
    rec = [json.loads(l)["body"] for l in (RES / "stack-fwd" / "predictions.ndjson").read_text().splitlines() if l.strip()]
    rec = pd.DataFrame([r for r in rec if r.get("kind") == "FORECAST" and r.get("origin") == ORIGIN])
    models = sorted(set(rec.model_sha256))
    assert len(models) == 1, models
    blob = (RES / "stack-fwd" / "models" / f"{models[0]}.pkl").read_bytes()
    assert sha(blob) == models[0], "model bytes"
    mdl = pickle.loads(blob)
    d = np.load(BUILD / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(BUILD / "rows.csv.gz")
    fam = json.loads((BUILD / "families.json").read_text())
    live = (meta.origin.astype(str) == ORIGIN).to_numpy()
    jb = names.index("asof_breadth")
    breadth_in_build = sorted(set(np.round(X[live, jb], 12).tolist()))
    c_info = None
    out = {"records": int(len(rec)), "record_grade": sorted(set(rec.grade)), "model_sha256": models[0], "build": str(BUILD),
           "build_features_sha256": sha((BUILD / "features.npz").read_bytes()), "live_rows_in_build": int(live.sum()),
           "asof_breadth_in_build_for_origin": breadth_in_build}

    def predict(Xv) -> pd.DataFrame:
        Z, _ = A.design(Xv, meta, fam, names, list(fam))
        s = 0.5 * (A.rpred(mdl["ridge"], Z[live]) + mdl["gbt"].predict(Z[live]))
        return pd.DataFrame({"a": meta.loc[live, "a"].to_numpy(), "STACK": s})
    snap = pd.read_csv(SNAP / f"snapshot_{ORIGIN}.csv.gz")[["a", "symbol", "STACK_frozen"]]
    C = predict(X).merge(snap, on="a", how="left")
    assert C.symbol.notna().all()
    out["C_equals_served_snapshot_max_abs"] = float((C.STACK - C.STACK_frozen).abs().max())
    XB = X.copy()
    XB[live, jb] = np.nan                                              # the original semantics: A1's issuance table had no breadth for this origin
    B = predict(XB).merge(snap[["a", "symbol"]], on="a", how="left")

    def compare(df, tag):
        mm = rec[["symbol", "stack_pp"]].merge(df[["symbol", "STACK"]], on="symbol", how="outer", indicator=True)
        both = mm[mm._merge == "both"]
        dif = (both.stack_pp - both.STACK).abs()
        rk = both.stack_pp.rank().corr(both.STACK.rank())
        return {"matched_by_symbol": int(len(both)), "recorded_only": mm[mm._merge == "left_only"].symbol.tolist(), "replay_only": mm[mm._merge == "right_only"].symbol.tolist(),
                "max_abs_pp": float(dif.max()), "median_abs_pp": float(dif.median()), "rows_abs_gt_1e-9": int((dif > 1e-9).sum()), "rank_spearman": float(rk),
                "top20_overlap": len(set(both.nlargest(20, "stack_pp").symbol) & set(both.nlargest(20, "STACK").symbol))}
    out["B_original_semantics_vs_records"] = compare(B, "B")
    out["C_corrected_breadth_vs_records"] = compare(C, "C")
    resid = out["B_original_semantics_vs_records"]
    out["classification"] = ("EXPECTED_DIFFERENCE_ORIGINAL_VS_CORRECTED_SEMANTICS: restoring the original NaN breadth reproduces the records"
                             if resid["max_abs_pp"] < 1e-6 and resid["matched_by_symbol"] == len(rec) else
                             "EXPECTED_DIFFERENCE_ORIGINAL_VS_CORRECTED_SEMANTICS plus a BOUNDED RESIDUAL: restoring the original NaN breadth reduces the gap from "
                             f"{out['C_corrected_breadth_vs_records']['max_abs_pp']:.3f} to {resid['max_abs_pp']:.3f} pp; the residual's source is bounded by the "
                             "snapshot timeline (replay-1120-timeline.json), not reconstructed exactly")
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    out["code_sha256"] = sha(Path(__file__).read_bytes())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "replay-1120.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def residual() -> dict:
    """bounded attribution of B's residual: the same original-semantics replay on the preserved 8 Dec build (continuation-20261209/opwork-20261208,
    snapshot 2026-12-08__20261208T231247Z), and which feature families of the 2026-11-20 rows differ between the 8 Dec and 9 Dec builds, with the
    prediction change caused by swapping each family (9 Dec build, original breadth semantics)."""
    import agg_all_signals_a1 as A
    rec = [json.loads(l)["body"] for l in (RES / "stack-fwd" / "predictions.ndjson").read_text().splitlines() if l.strip()]
    rec = pd.DataFrame([r for r in rec if r.get("kind") == "FORECAST" and r.get("origin") == ORIGIN])
    mdl = pickle.loads((RES / "stack-fwd" / "models" / f"{rec.model_sha256.iloc[0]}.pkl").read_bytes())
    builds = {"2026-12-08": RES / "continuation-20261209" / "opwork-20261208", "2026-12-09": BUILD}
    snaps = {"2026-12-08": RES / "research-snapshots" / "2026-12-08__20261208T231247Z", "2026-12-09": SNAP}
    L = {}
    for k, b in builds.items():
        d = np.load(b / "features.npz", allow_pickle=True)
        meta = pd.read_csv(b / "rows.csv.gz")
        fam = json.loads((b / "families.json").read_text())
        sym = pd.read_csv(snaps[k] / f"snapshot_{ORIGIN}.csv.gz")[["a", "symbol"]]
        L[k] = {"X": d["X"].copy(), "names": list(d["names"]), "meta": meta, "fam": fam, "sym": sym, "live": (meta.origin.astype(str) == ORIGIN).to_numpy()}
    out = {}

    def pred(B_, X):
        Z, _ = A.design(X, B_["meta"], B_["fam"], B_["names"], list(B_["fam"]))
        s = 0.5 * (A.rpred(mdl["ridge"], Z[B_["live"]]) + mdl["gbt"].predict(Z[B_["live"]]))
        df = pd.DataFrame({"a": B_["meta"].loc[B_["live"], "a"].to_numpy(), "STACK": s}).merge(B_["sym"], on="a")
        return df.merge(rec[["symbol", "stack_pp"]], on="symbol")
    for k, B_ in L.items():
        X = B_["X"].copy()
        X[B_["live"], B_["names"].index("asof_breadth")] = np.nan
        df = pred(B_, X)
        dif = (df.stack_pp - df.STACK).abs()
        out[f"B_on_build_{k}"] = {"matched": int(len(df)), "max_abs_pp": float(dif.max()), "rows_abs_gt_1e-9": int((dif > 1e-9).sum())}
    a8, a9 = L["2026-12-08"], L["2026-12-09"]
    assert a8["names"] == a9["names"]
    f8 = pd.DataFrame(a8["X"][a8["live"]], columns=a8["names"]).assign(a=a8["meta"].loc[a8["live"], "a"].to_numpy()).merge(a8["sym"], on="a").set_index("symbol")
    f9 = pd.DataFrame(a9["X"][a9["live"]], columns=a9["names"]).assign(a=a9["meta"].loc[a9["live"], "a"].to_numpy()).merge(a9["sym"], on="a").set_index("symbol")
    common = f8.index.intersection(f9.index)
    diffcols = {}
    for c in a9["names"]:
        x8, x9 = f8.loc[common, c].to_numpy(), f9.loc[common, c].to_numpy()
        ch = ~((x8 == x9) | (np.isnan(x8) & np.isnan(x9)))
        if ch.any():
            diffcols[c] = int(ch.sum())
    fam_of = {c: f for f, cs in a9["fam"].items() for c in cs}
    out["features_changed_8Dec_to_9Dec_on_2026_11_20_rows"] = {c: {"rows": n, "family": fam_of.get(c)} for c, n in diffcols.items()}
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "replay-1120-residual.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def timeline() -> dict:
    """the served snapshots' own STACK_frozen predictions for 2026-11-20 (forecast values only), snapshot by snapshot, with the inputs that changed
    between consecutive snapshots (manifest fields): where the residual first appears and which input changed at that step."""
    snaps = sorted(p for p in (RES / "research-snapshots").iterdir() if p.is_dir() and p.name[:1].isdigit() and (p / f"snapshot_{ORIGIN}.csv.gz").exists())
    prev, prev_inputs, steps = None, None, []

    def flat(d, pfx=""):
        o = {}
        for k, v in (d or {}).items():
            o.update(flat(v, f"{pfx}{k}.") if isinstance(v, dict) else {f"{pfx}{k}": v})
        return o
    for p in snaps:
        f = pd.read_csv(p / f"snapshot_{ORIGIN}.csv.gz")[["symbol", "STACK_frozen"]].set_index("symbol").STACK_frozen
        man = json.loads((p / "manifest.json").read_text())
        inp = flat(man.get("inputs"))
        step = {"snapshot": p.name, "parity_field": (man.get("parity_2026_11_20") or {}).get("max_abs_stack_pp_diff"),
                "research_snapshot_code": (man.get("code_sha256") or {}).get("research_snapshot.py", "")[:8]}
        if prev is not None:
            common = f.index.intersection(prev.index)
            step["max_abs_change_vs_previous_pp"] = float((f[common] - prev[common]).abs().max())
            step["inputs_changed_vs_previous"] = sorted(k for k in set(inp) | set(prev_inputs) if inp.get(k) != prev_inputs.get(k)
                                                        and not k.startswith(("exchange", "cutoff")))
        steps.append(step)
        prev, prev_inputs = f, inp
    out = {"steps": steps, "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "code_sha256": sha(Path(__file__).read_bytes())}
    (OUT / "replay-1120-timeline.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    print(json.dumps({"run": run, "residual": residual, "timeline": timeline}[sys.argv[1] if len(sys.argv) > 1 else "run"](), indent=1, default=float)[:6000])
