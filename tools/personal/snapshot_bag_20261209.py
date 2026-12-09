#!/usr/bin/env python3
"""Seed-bagged RESEARCH ranking beside the latest operational-compatible research snapshot (economic signal realisation directive of 9 Dec 2026,
Part VII). RESEARCH ONLY: written under research/realize-20261209/snapshot-bag/, NEVER under research/research-snapshots/ (the folder
researchsnap.latest() serves), never into a registered journal, model store or input; nothing here is registered, counted, promoted or served.

Same cutoff, same live roster and the same A features as the operational snapshot it accompanies (its own _work folder, copied first, because a
later snapshot overwrites research-snapshots/_work), so no new information enters. Fits (snapshot_b2_20261209.fit_once, unchanged; every label
matured by the cutoff, j + 22 <= cutoff; frozen issuance rows plus the live rows), for STACK and C:
  S0      the registered GBT seed: parity with the operational snapshot's STACK_refit / C_refit (must be exact)
  S0s1    GBT random_state 1: per-name seed sensitivity, for scale
  BAG5    the research default (ADOPT_AS_RESEARCH_DEFAULT, COMPLETE_POLICY_20261209): GBT member = mean of random_state 0-4, ridge unchanged
Served columns of the research file: percentiles among RANKED names (BAG5 for STACK and C, momentum, the registered-compatible STACK_frozen), a bag
consensus, C-vs-STACK disagreement and per-name seed sensitivity; point, probability and ranges are carried from the operational snapshot (no model
beats the matured median; no calibrated probability). Rank percentiles are NOT probabilities of profit.

    snapshot_bag_20261209.py run <operational snapshot dir>"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
REZ = RES / "realize-20261209"
OUT = REZ / "snapshot-bag"


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def cmp(rows, a, b, mask) -> dict:
    m = mask & rows[a].notna() & rows[b].notna()
    x, y = rows.loc[m, a].rank(), rows.loc[m, b].rank()
    return {"names": int(m.sum()), "spearman": float(np.corrcoef(x, y)[0, 1]),
            "top20_overlap": len(set(rows.loc[m].nlargest(20, a).a) & set(rows.loc[m].nlargest(20, b).a))}


def run(opsnap: str) -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import snapshot_b2_20261209 as SB
    OPSNAP = Path(opsnap).resolve()
    assert OPSNAP.parent == (RES / "research-snapshots").resolve() and (OPSNAP / "manifest.json").exists()
    man_op = json.loads((OPSNAP / "manifest.json").read_text())
    cutoff = man_op["cutoff_session"]
    op = pd.read_csv(OPSNAP / f"snapshot_{cutoff}.csv.gz")
    work = REZ / f"opwork-{cutoff}"
    if not work.exists():                                     # the operational snapshot's own work folder (read, copied; never written)
        src = RES / "research-snapshots" / "_work"
        rows_src = pd.read_csv(src / "rows.csv.gz", usecols=["origin"])
        assert (rows_src.origin == cutoff).any(), "research-snapshots/_work is not the build of this cutoff"
        shutil.copytree(src, work)
    created = dt.datetime.now(dt.timezone.utc)
    d_out = OUT / f"{cutoff}__{created:%Y%m%dT%H%M%SZ}"
    assert d_out.resolve().is_relative_to(REZ.resolve()), "isolation: output must stay under realize-20261209"
    c = L.ctx()
    dates = list(c["bp"].dates)
    assert dates[-1] == cutoff, f"panel ends {dates[-1]}, snapshot cutoff {cutoff}"
    s_cut = dates.index(cutoff)
    dA = np.load(work / "features.npz", allow_pickle=True)
    mA_all = pd.read_csv(work / "rows.csv.gz")
    names = list(dA["names"])
    fam = json.loads((work / "families.json").read_text())
    liveA = (mA_all.origin == cutoff).to_numpy()
    histA = mA_all.origin.isin(set(pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin"]).origin)).to_numpy()
    mA = mA_all[histA | liveA].reset_index(drop=True)
    XA = dA["X"][histA | liveA]
    lv = (mA.origin == cutoff).to_numpy()
    ml = mA[lv].copy()
    ml["y"] = np.nan
    M = pd.concat([mA[~lv][["origin", "i", "a", "y"]], ml[["origin", "i", "a", "y"]]], ignore_index=True)
    X = np.vstack([XA[~lv], XA[lv]])
    Z, _ = A.design(X, M, fam, names, list(fam))
    LM = (M.origin == cutoff).to_numpy()
    a_live = M.a.to_numpy()[LM].astype(int)
    rows = op[["a", "symbol", "rank_status", "support_class", "STACK_frozen", "STACK_refit", "C_refit", "mom12_1"]].copy()
    rows["a"] = rows.a.astype(int)
    cards = {}
    for lr in ("STACK", "C"):
        for tag, kw, seeds in (("S0", {}, ()), ("S0s1", {"random_state": 1}, ()), ("BAG5", {}, (0, 1, 2, 3, 4))):
            f, cards[f"{lr}_{tag}"] = SB.fit_once(lr, Z, M, s_cut, kw, seeds)
            rows[f"{lr}_{tag}"] = rows.a.map(pd.Series(f(Z[LM]), index=a_live))
            log(lr, tag)
    rk = (rows.rank_status == "RANKED").to_numpy()
    rkS = pd.Series(rk, index=rows.index)
    cmpd = {}
    for lr in ("STACK", "C"):
        cmpd[lr] = {"parity S0 vs operational refit": cmp(rows, f"{lr}_S0", f"{lr}_refit", rkS),
                    "seed noise S0 vs S0s1": cmp(rows, f"{lr}_S0", f"{lr}_S0s1", rkS),
                    "bag vs single seed S0": cmp(rows, f"{lr}_BAG5", f"{lr}_S0", rkS),
                    "bag vs momentum": cmp(rows, f"{lr}_BAG5", "mom12_1", rkS)}
    cmpd["STACK_BAG5 vs registered-compatible STACK_frozen"] = cmp(rows, "STACK_BAG5", "STACK_frozen", rkS)
    cmpd["C_BAG5 vs STACK_BAG5"] = cmp(rows, "C_BAG5", "STACK_BAG5", rkS)
    for c_ in ("STACK_BAG5", "C_BAG5", "mom12_1", "STACK_frozen"):
        rows[f"pct_{c_}"] = np.where(rk, rows[c_].where(rk).rank(pct=True), np.nan)
    rows["consensus_pct_bag"] = np.where(rk, ((rows.pct_STACK_BAG5 + rows.pct_C_BAG5) / 2).where(rk).rank(pct=True), np.nan)
    rows["disagreement_C_vs_STACK_bag"] = np.abs(rows.pct_STACK_BAG5 - rows.pct_C_BAG5)
    for lr in ("STACK", "C"):
        rows[f"seed_sensitivity_{lr}_pct"] = np.where(rk, np.abs(rows[f"{lr}_S0"].where(rk).rank(pct=True) - rows[f"{lr}_S0s1"].where(rk).rank(pct=True)), np.nan)
    for c_ in ("point_h20_pct", "p_positive_unconditional", "q_ew_05", "q_ew_25", "q_ew_50", "q_ew_75", "q_ew_95", "entry_session", "exit_session"):
        rows[c_] = rows.a.map(op.set_index(op.a.astype(int))[c_])
    rows["grade"] = "RESEARCH_SEED_BAG (isolated; not registered, not counted, not served; rank percentiles are not probabilities of profit)"
    d_out.mkdir(parents=True, exist_ok=False)
    raw = rows.to_csv(index=False).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(raw)
    (d_out / f"snapshot_bag_{cutoff}.csv.gz").write_bytes(buf.getvalue())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    top = rows[rk].nlargest(20, "consensus_pct_bag")[["symbol", "consensus_pct_bag", "pct_STACK_BAG5", "pct_C_BAG5", "pct_mom12_1", "seed_sensitivity_STACK_pct"]]
    man = {"kind": "RESEARCH_SEED_BAG_SNAPSHOT", "status": "RESEARCH, isolated (never served, registered or counted)", "created_utc": created.isoformat(timespec="seconds"),
           "cutoff_session": cutoff, "accompanies": OPSNAP.name, "git_head": head, "roster": int(len(rows)), "ranked": int(rk.sum()),
           "opwork_features_sha256": sha((work / "features.npz").read_bytes()), "model_cards": cards, "comparisons": cmpd,
           "snapshot_content_sha256": sha(raw), "top20_by_bag_consensus": top.to_dict("records"),
           "reading": "research ranking only. Historical evidence (realize-20261209): the learners' rank information exceeds momentum's in IC and is "
                      "partly incremental to it, but their top-20 has not beaten momentum's net of costs on the exposed history; momentum stays the "
                      "economic reference. No point or probability skill.",
           "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("snapshot_bag_20261209.py", "snapshot_b2_20261209.py", "agg_all_signals_a1.py", "rank_obj_a1.py")}}
    (d_out / "manifest.json").write_text(json.dumps(man, indent=1, default=float))
    return {"dir": str(d_out), "comparisons": cmpd, "cards": cards}


if __name__ == "__main__":
    print(json.dumps({"run": run}[sys.argv[1]](*sys.argv[2:]), indent=1, default=float)[:12000])
