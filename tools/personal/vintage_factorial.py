#!/usr/bin/env python3
"""Workstream E: model-vintage sensitivity of STACK (STACK_FWD_v1's model class), from the ACTUAL 25 Nov and 2 Dec feature builds. No registered record is
changed; the frozen model is only read. EXPLORATORY (diagnostic).

Builds compared (both A1 stage_features outputs, identical code):
  V25  stack-fwd/work           written 25 Nov 2026 18:08 by the STACK_FWD_v1 pipeline-test emit (the frozen model 1ba5b2d9 was fitted on it)
  V02  research-snapshots/_work written 2 Dec 2026 by research_snapshot.py (cutoff 1 Dec)
Keys: (origin, frozen issuer id). Each build's identity_map.csv.gz maps its current ids to the frozen ids, so rows are joined bijectively on the frozen key
(the 2 Dec build renumbered 141,591 ids after new listings); rows present in only one build are reported, never matched by position.

Difference manifest per cell: NEWLY_AVAILABLE, NEWLY_MISSING, NUMERIC_REVISION (|d| > 1e-12), by family and origin; labels compared the same way.
Factorial (STACK = 0.5 x (ridge + GBT), A1 objective, the registered refit code stack_fwd.fit_models):
  A  frozen model x V25 features at 2026-11-20                (the recorded forecasts)
  B  frozen model x V02 features at 2026-11-20                (inference-vintage effect)
  C  refit on V25 training rows (cutoff 2026-11-20)           (determinism / environment: must equal the frozen model)
  D  refit on V02's own training rows (the same frozen keys; the cell manifest shows the only difference is EARNINGS availability)
  E  frozen model x V02 features at 2026-11-27, 11-30, 12-01  (new market information only)
Measures: prediction correlation, max |difference| (pp), top-20 overlap, ridge-coefficient differences, GBT vs ridge part.

    vintage_factorial.py run"""
from __future__ import annotations

import hashlib
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
V25, V02 = R / "stack-fwd/work", R / "research-snapshots/_work"
OUT = R / "vintage-factorial"
FROZEN = "1ba5b2d964f147d8abd519deb66289bde7baece93b581a49e34e73d295902042"
O20 = "2026-11-20"


def load(work: Path, idmap: pd.DataFrame | None):
    """idmap: per-(origin, current a) -> a_frozen for the frozen-issuance rows (stack_fwd.map_frozen_ids on that build's panel); None when the build's ids
    ARE the frozen ids (its identity_map.json records ids_unchanged = true). Live-origin rows get af = -1 (no frozen key)."""
    d = np.load(work / "features.npz", allow_pickle=True)
    meta = pd.read_csv(work / "rows.csv.gz")
    fam = json.loads((work / "families.json").read_text())
    import liquid250_benchmark_20261125 as L
    frozen_origins = set(L.load_issued())
    if idmap is None:
        af = np.where(meta.origin.isin(frozen_origins), meta.a, -1)
    else:
        key = dict(zip(zip(idmap.origin, idmap.a), idmap.a_frozen))
        af = np.array([key.get((o, a), -1) for o, a in zip(meta.origin, meta.a)])
    return d["X"], list(d["names"]), meta.assign(af=af.astype(int)), fam


def current_idmap() -> pd.DataFrame:
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    c = L.ctx()
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    _, m, same = SF.map_frozen_ids(c["info"], c["row_of"], c["bp"].close, {d: k for k, d in enumerate(c["bp"].dates)}, L.load_issued(), tags)
    return m


def compare_cells(Xa, Xb, names, fam, ja, jb, meta_keys):
    A, B = Xa[ja], Xb[jb]
    fa, fb = np.isfinite(A), np.isfinite(B)
    newly_av, newly_miss = ~fa & fb, fa & ~fb
    both = fa & fb
    rev = both & (np.abs(np.where(both, A - B, 0)) > 1e-12)
    out = {"rows_joined": int(len(ja)), "cells": int(A.size), "NEWLY_AVAILABLE": int(newly_av.sum()), "NEWLY_MISSING": int(newly_miss.sum()), "NUMERIC_REVISION": int(rev.sum())}
    by_f = {}
    for g, cols in fam.items():
        jj = [names.index(c) for c in cols if c in names]
        by_f[g] = {"newly_available": int(newly_av[:, jj].sum()), "newly_missing": int(newly_miss[:, jj].sum()), "revised": int(rev[:, jj].sum())}
    out["by_family"] = by_f
    changed = (newly_av | newly_miss | rev).any(1)
    out["origins_with_any_change"] = int(meta_keys.origin.iloc[np.where(changed)[0]].nunique()) if changed.any() else 0
    out["first_changed_origin"] = str(meta_keys.origin.iloc[np.where(changed)[0]].min()) if changed.any() else None
    return out


def run() -> dict:
    import agg_all_signals_a1 as A
    import stack_fwd as SF
    OUT.mkdir(parents=True, exist_ok=True)
    X25, n25, m25, fam = load(V25, None)
    # V25 must be on the frozen numbering: its labels equal the frozen v2 labels at the same (origin, a) on every frozen-origin row
    lab = pd.read_csv(R / "agg-all-signals-a1/rows.csv.gz")[["origin", "a", "y"]]
    chk = m25[m25.af >= 0].merge(lab, on=["origin", "a"], how="left", suffixes=("", "_frozen"), validate="one_to_one")
    same = np.isclose(chk.y.fillna(-999), chk.y_frozen.fillna(-999)).mean()
    res_v25_numbering = {"rows_checked": int(len(chk)), "label_equality_share": float(same)}
    assert same > 0.9999, f"the 25 Nov build is not on the frozen numbering ({same:.4f})"
    X02, n02, m02, _ = load(V02, current_idmap())
    assert n25 == n02, "feature names differ"
    k25 = (m25.origin + "|" + m25.af.astype(str)).where(m25.af >= 0, other="LIVE|" + m25.index.astype(str))     # live-origin rows carry no frozen key: never matched
    k02 = (m02.origin + "|" + m02.af.astype(str)).where(m02.af >= 0, other="LIVE2|" + m02.index.astype(str))
    assert not k25.duplicated().any() and not k02.duplicated().any(), "keys not unique: the join would not be bijective"
    pos02 = pd.Series(np.arange(len(m02)), index=k02.values)
    common = k25[k25.isin(pos02.index)]
    ja = common.index.to_numpy()
    jb = pos02.loc[common.values].to_numpy()
    res = {"V25_numbering_check": res_v25_numbering, "V25_rows": int(len(m25)), "V02_rows": int(len(m02)), "joined_rows": int(len(ja)), "only_in_V25": int((~k25.isin(pos02.index)).sum()),
           "only_in_V02": int((~k02.isin(set(k25))).sum()), "only_in_V02_origins": sorted(set(m02.origin[~k02.isin(set(k25))]))[:10]}
    res["cell_manifest"] = compare_cells(X25, X02, n25, fam, ja, jb, m25.iloc[ja].reset_index(drop=True))
    y25, y02 = m25.y.to_numpy()[ja], m02.y.to_numpy()[jb]
    res["label_manifest"] = {"both_finite_and_different": int((np.isfinite(y25) & np.isfinite(y02) & (np.abs(y25 - y02) > 1e-9)).sum()),
                             "availability_changed": int((np.isfinite(y25) != np.isfinite(y02)).sum())}
    Z25, _ = A.design(X25, m25, fam, n25, list(fam))
    Z02, _ = A.design(X02, m02, fam, n02, list(fam))
    blob = (R / "stack-fwd/models" / f"{FROZEN}.pkl").read_bytes()
    assert hashlib.sha256(blob).hexdigest() == FROZEN
    mF = pickle.loads(blob)

    def stack(m, Z):
        r, g = A.rpred(m["ridge"], Z), m["gbt"].predict(Z)
        return 0.5 * (r + g), r, g

    def cmp(p, q, a_keys):
        p, q = np.asarray(p), np.asarray(q)
        top = lambda v: set(np.argsort(-v)[:20])
        return {"spearman": float(pd.Series(p).corr(pd.Series(q), method="spearman")), "max_abs_diff_pp": float(np.max(np.abs(p - q))), "top20_overlap": len(top(p) & top(q))}

    # the live origin 2026-11-20 is not in the frozen issuance, so its ids are each build's CURRENT ids (no frozen key): join by symbol through each build's own
    # records (V25: the STACK_FWD_v1 FORECAST records; V02: the research snapshot of that origin), after checking both maps are one-to-one
    rec25 = [json.loads(l)["body"] for l in (R / "stack-fwd/predictions.ndjson").read_text().splitlines() if l.strip()]
    s25 = {r["a"]: r["symbol"] for r in rec25 if r.get("kind") == "FORECAST" and r.get("origin") == O20}
    snap = pd.read_csv(R / "research-snapshots/2026-12-01__20261202T063105Z/snapshot_2026-11-20.csv.gz")
    s02 = dict(zip(snap.a, snap.symbol))
    assert len(set(s25.values())) == len(s25) and len(set(s02.values())) == len(s02), "symbol maps not one-to-one"
    i25 = {s25[a]: i for i, a in zip(np.where((m25.origin == O20).to_numpy())[0], m25.a.to_numpy()[(m25.origin == O20).to_numpy()]) if a in s25}
    i02 = {s02[a]: i for i, a in zip(np.where((m02.origin == O20).to_numpy())[0], m02.a.to_numpy()[(m02.origin == O20).to_numpy()]) if a in s02}
    syms = sorted(set(i25) & set(i02))
    res["live_origin_join"] = {"V25_rows": len(i25), "V02_rows": len(i02), "joined_by_symbol": len(syms)}
    l25 = np.array([i25[s_] for s_ in syms])
    l02 = np.array([i02[s_] for s_ in syms])
    A_, Ar, Ag = stack(mF, Z25[l25])
    B_, Br, Bg = stack(mF, Z02[l02])
    rec = [json.loads(l)["body"] for l in (R / "stack-fwd/predictions.ndjson").read_text().splitlines() if l.strip()]
    recd = {r["symbol"]: r["stack_pp"] for r in rec if r.get("kind") == "FORECAST" and r.get("origin") == O20}
    sym_l25 = [s25[a] for a in m25.a.to_numpy()[l25]]
    rec_vals = np.array([recd[x] for x in sym_l25])
    res["A_vs_recorded"] = {"rows": int(len(l25)), "max_abs_diff_pp": float(np.max(np.abs(A_ - rec_vals))), "computed": True}
    res["B_vs_A"] = {**cmp(A_, B_, None), "ridge_part_max_abs_diff": float(np.max(np.abs(Ar - Br))), "gbt_part_max_abs_diff": float(np.max(np.abs(Ag - Bg)))}
    s20 = int(m25.loc[m25.origin == O20, "i"].iloc[0])
    blob_c, _, _ = SF.fit_models(V25, s20)
    mC = pickle.loads(blob_c)
    C_, Cr, Cg = stack(mC, Z25[l25])
    res["C_refit_V25"] = {"sha256": hashlib.sha256(blob_c).hexdigest(), "equals_frozen_bytes": hashlib.sha256(blob_c).hexdigest() == FROZEN, **cmp(A_, C_, None),
                          "ridge_coef_max_abs_diff": float(np.max(np.abs(np.asarray(mC["ridge"][0]) - np.asarray(mF["ridge"][0])))), "gbt_pred_max_abs_diff": float(np.max(np.abs(Cg - Ag)))}
    # D: V02 training rows on V25's key set and V25's panel index (the cutoff rule is j + 22 <= s on each build's own index; both builds share the frozen grid)
    s02 = int(m02.loc[m02.origin == O20, "i"].iloc[0])
    blob_d, _, _ = SF.fit_models(V02, s02)
    mD = pickle.loads(blob_d)
    D_, Dr, Dg = stack(mD, Z02[l02])
    res["D_refit_V02"] = {"sha256": hashlib.sha256(blob_d).hexdigest(), "alpha": mD["alpha"], "train_rows": mD["train_rows"], "vs_C_on_same_inputs": cmp(C_, stack(mD, Z25[l25])[0], None),
                          "vs_A": cmp(A_, D_, None), "ridge_coef_max_abs_diff_vs_frozen": float(np.max(np.abs(np.asarray(mD["ridge"][0]) - np.asarray(mF["ridge"][0])))),
                          "ridge_part_vs_A": cmp(Ar, Dr, None), "gbt_part_vs_A": cmp(Ag, Dg, None)}
    # isolate: refit on V25 features but with V02's earnings availability pattern? (the only differing family) -> D already isolates the training vintage
    res["E_new_information"] = {}
    for o in ("2026-11-27", "2026-11-30", "2026-12-01"):
        lo = np.where((m02.origin == o).to_numpy())[0]
        if len(lo) == 0:
            continue
        p_o = stack(mF, Z02[lo])[0]
        a_o = m02.a.to_numpy()[lo]
        a_20 = m02.a.to_numpy()[l02]                                              # same build: current ids are consistent within V02
        common_a = sorted(set(a_o) & set(a_20))
        po = pd.Series(p_o, index=a_o).loc[common_a]
        p20 = pd.Series(B_, index=a_20).loc[common_a]
        res["E_new_information"][o] = {"names_common_with_20nov": len(common_a), "spearman_vs_20nov": float(po.corr(p20, method="spearman")),
                                       "top20_overlap_vs_20nov": len(set(po.nlargest(20).index) & set(p20.nlargest(20).index))}
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=float))
