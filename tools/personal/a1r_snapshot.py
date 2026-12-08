#!/usr/bin/env python3
"""Corrected-information exploratory candidates for a research snapshot (scientific rehabilitation directive, Workstream F15). NOT registered, NOT
promoted, never written to a journal. It ADDS a separate file to an existing research snapshot folder (the snapshot's own manifest is never edited):
    <snapshot>/a1r_candidates.csv.gz   per live name: C_R and STACK_R (V4 of A1R_ATTRIBUTION_20261208 amendment 1: A1R2 features without SECTOR and EARNINGS
                                       (the two families that still carry today's index membership), no missing indicators, live as-of breadth),
                                       their percentiles, the support of every reconstructed family, store membership (diagnostic only)
    <snapshot>/a1r_addon.json          hashes of every input, model and code file; the attribution verdict it rests on; the fit cutoff
The models are fitted on every row matured by the snapshot cutoff (j + 22 <= s), with the unchanged code of each construction (STACK: A1's ridge + GBT;
C: rank_obj_a1's centred-rank ridge + GBT). Absent families are neutral (rank 0) and carry no indicator, so missing information is never read as adverse.

    a1r_snapshot.py add <snapshot-folder>"""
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
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
AR_DIR = R / "a1r-20261208"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def add(snap: Path) -> dict:
    from sklearn.ensemble import HistGradientBoostingRegressor
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import rank_obj_a1 as RO
    man = json.loads((snap / "manifest.json").read_text())
    cutoff = man.get("cutoff") or snap.name.split("__")[0]
    import a1r_attribution_v4 as V4
    live_rows = pd.read_csv(AR_DIR / "rows_r_live_r2.csv.gz")
    assert set(live_rows.origin) == {cutoff}, f"A1R live rows are for {sorted(set(live_rows.origin))}, the snapshot cutoff is {cutoff}"
    d = np.load(AR_DIR / "features_r_r2.npz", allow_pickle=True)
    dl = np.load(AR_DIR / "features_r_live_r2.npz", allow_pickle=True)
    assert list(d["names"]) == list(dl["names"])
    names = list(d["names"])
    fam_all = json.loads((AR_DIR / "families_r_r2.json").read_text())
    fam = {g: v for g, v in fam_all.items() if g in V4.KEEP}
    _, _, meta = RO.inputs()
    rows_r = pd.read_csv(AR_DIR / "rows_r_r2.csv.gz")
    assert (rows_r.origin.values == meta.origin.values).all() and (rows_r.a.values == meta.a.values).all()
    X = np.vstack([d["X"], dl["X"]])
    m_all = pd.concat([meta[["origin", "i", "y"]], pd.DataFrame({"origin": live_rows.origin, "i": live_rows.i_current, "y": np.nan})], ignore_index=True)
    # every row indexed by TODAY's panel session of its origin (historical dates keep their order; the live origin is the last), then A1's rules
    import liquid250_benchmark_20261125 as L
    c = L.ctx()
    sess = {o: k for k, o in enumerate(c["bp"].dates)}
    m_all["i"] = m_all.origin.map(sess).astype(int)
    Z = AT.design_noind(A, X, m_all, fam, names)
    y, iv = m_all["y"].to_numpy(), m_all["i"].to_numpy()
    s_cut = sess[cutoff]
    tr = np.isfinite(y) & (iv + 22 <= s_cut)
    tr_o = sorted(set(iv[tr].tolist()))
    cut_o = tr_o[int(0.75 * len(tr_o))]
    fit_m, val_m = tr & (iv + 22 <= cut_o), tr & (iv >= cut_o)
    live = (m_all.origin == cutoff).to_numpy()
    # STACK (A1's objective)
    lo, hi = np.nanpercentile(y[tr], [1, 99])
    yc = np.clip(y, lo, hi)
    best, bl = None, np.inf
    for a in A.ALPHAS:
        mm = A.ridge(Z[fit_m], yc[fit_m], a)
        e = float(np.mean((A.rpred(mm, Z[val_m]) - y[val_m]) ** 2))
        if e <= bl:
            best, bl = a, e
    sr = A.ridge(Z[tr], yc[tr], best)
    sg = HistGradientBoostingRegressor(loss="absolute_error", **A.GBT).fit(Z[tr], yc[tr])
    stack = 0.5 * (A.rpred(sr, Z[live]) + sg.predict(Z[live]))
    # C (rank objective)
    yr = RO.centred_rank_by_origin(y, iv)
    nper = pd.Series(iv).map(pd.Series(iv).value_counts()).to_numpy().astype(float)
    w = 1.0 / nper
    bestc, blc = None, np.inf
    for a in A.ALPHAS:
        mm = RO.wridge(Z[fit_m], yr[fit_m], w[fit_m], a)
        e = float(np.sum(w[val_m] * (A.rpred(mm, Z[val_m]) - yr[val_m]) ** 2))
        if e <= blc:
            bestc, blc = a, e
    cr = RO.wridge(Z[tr], yr[tr], w[tr], bestc)
    cg = HistGradientBoostingRegressor(loss="squared_error", **A.GBT).fit(Z[tr], yr[tr], sample_weight=w[tr] / w[tr].mean())
    cpred = 0.5 * (A.rpred(cr, Z[live]) + cg.predict(Z[live]))
    Xl = dl["X"]
    out = live_rows[["symbol", "a_current", "store_present"]].copy()
    out["C_R"], out["STACK_R"] = cpred, stack
    import gzip as _gz
    import io as _io
    snapdf = pd.read_csv(_io.BytesIO(_gz.decompress((snap / f"snapshot_{cutoff}.csv.gz").read_bytes())))
    ranked = out.symbol.isin(set(snapdf.loc[snapdf.get("rank_status", pd.Series(dtype=str)) == "RANKED", "symbol"]))
    for col, v in (("C_R_pct", cpred), ("STACK_R_pct", stack)):          # served percentile among the RANKED names only (as the consensus), NaN otherwise
        out[col] = np.nan
        out.loc[ranked.to_numpy(), col] = pd.Series(v[ranked.to_numpy()]).rank(pct=True).to_numpy()
    for g in ("ANNOUNCEMENTS", "INSIDER", "DELIVERY"):
        out[f"support_{g}"] = np.isfinite(Xl[:, [names.index(f) for f in fam_all[g]]]).any(1)
    out.to_csv(snap / "a1r_candidates.csv.gz", index=False)
    blobs = {"STACK_R": pickle.dumps({"ridge": sr, "gbt": sg, "alpha": best}), "C_R": pickle.dumps({"ridge": cr, "gbt": cg, "alpha": bestc})}
    res = json.loads((R / "a1r-attribution-20261208" / "results.json").read_text()) if (R / "a1r-attribution-20261208" / "results.json").exists() else {}
    res4 = json.loads((R / "a1r-attribution-20261208" / "results_v4.json").read_text()) if (R / "a1r-attribution-20261208" / "results_v4.json").exists() else {}
    addon = {"kind": "A1R_CANDIDATES_ADDON", "status": "EXPLORATORY_RESEARCH_ONLY (not registered, not promoted, no prospective claim)", "cutoff": cutoff,
             "live_asof_breadth": float(np.unique(Xl[:, names.index("asof_breadth")])[0]),
             "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(out)), "train_rows": int(tr.sum()),
             "variant": "V4 of A1R_ATTRIBUTION_20261208 amendment 1 (A1R2 without SECTOR and EARNINGS, no missing indicators); POST-HOC cell",
             "attribution_protocol": res.get("protocol"), "historical_ic_v4": {k: res4.get("ic", {}).get(k, {}).get("mean") for k in ("V4_STACK", "V4_C", "MOM12_1")},
             "historical_within_membership_ic_v4": {k: res4.get("within_membership_ic", {}).get(k, {}).get("mean") for k in ("V4_C", "MOM12_1")},
             "models_sha256": {k: sha(v) for k, v in blobs.items()}, "alphas": {"STACK_R": best, "C_R": bestc},
             "inputs_sha256": {f: sha((AR_DIR / f).read_bytes()) for f in ("features_r_r2.npz", "features_r_live_r2.npz", "rows_r_r2.csv.gz", "rows_r_live_r2.csv.gz", "families_r_r2.json")},
             "code_sha256": {f: sha((ROOT / "tools/personal" / f).read_bytes()) for f in ("a1r_snapshot.py", "a1r_features.py", "a1r_attribution.py", "a1r_attribution_v4.py", "agg_all_signals_a1.py", "rank_obj_a1.py")},
             "output_sha256": sha((snap / "a1r_candidates.csv.gz").read_bytes())}
    tmp = snap / "a1r_addon.json.tmp"
    tmp.write_text(json.dumps(addon, indent=1, default=str))
    tmp.rename(snap / "a1r_addon.json")
    return {k: addon[k] for k in ("cutoff", "rows", "train_rows", "alphas", "historical_ic_v4", "live_asof_breadth")}


if __name__ == "__main__":
    print(json.dumps(add(Path(sys.argv[2])), indent=1, default=str))
