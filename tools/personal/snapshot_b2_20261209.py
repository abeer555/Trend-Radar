#!/usr/bin/env python3
"""Isolated RECONSTRUCTED-RESEARCH snapshot on panel B2 (continuation directive of 9 Dec 2026, Part VII s22), beside the operational-compatible
research snapshot. RESEARCH ONLY: written under research/continuation-20261209/snapshot-b2/, NEVER under research/research-snapshots/ (the
folder researchsnap.latest() serves), never into a registered journal, model store or input; nothing here is registered, counted or served.

Same cutoff as the operational-compatible snapshot it is compared with, so no new market information enters the comparison. An attribution ladder
over the live roster at the cutoff, each step changing ONE thing (single fits on every label matured by the cutoff, j + 22 <= cutoff):
  S0  A-model on A live features            (A1 STACK / C refitted on the frozen issuance with A features: the operational snapshot's method)
  S0' S0 with GBT random_state 1            (seed noise of the registered learner, for scale)
  S1  A-model on B2 live features           (representation at inference)
  S2  B2m-model on B2 live features         (representation in training: B2 features, frozen population)
  S3  B2-model on B2 live features          (training population: roster AND B2-eligible, new labels included)
  S4  S3 with the stability intervention    (only if the frozen experiment adopted one)
Parity: S0 against the operational snapshot's STACK_refit / C_refit (same method, same inputs) is reported.

    snapshot_b2_20261209.py run"""
from __future__ import annotations

import datetime as dt
import hashlib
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
CON = RES / "continuation-20261209"
OUT = CON / "snapshot-b2"
OPSNAP = RES / "research-snapshots" / "2026-12-08__20261208T231247Z"
OPWORK = CON / "opwork-20261208"                               # a copy of research-snapshots/_work as built for 231247Z (a later snapshot overwrites _work)


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fit_once(learner: str, Z, meta, s_cut: int, gbt_kw: dict, seeds: tuple = ()):
    """the refit block of robust_20261209.loop at s_cut (A1 / rank_obj machinery, unchanged). seeds: the SEED_BAG intervention (GBT member = mean of
    the GBTs with these random_state values; the ridge member unchanged), as exp_20261209.fit."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    import agg_all_signals_a1 as A
    import rank_obj_a1 as RO
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    grid = sorted(set(iv.tolist()))
    tr_o = [j for j in grid if j + 22 <= s_cut]
    tr = np.isin(iv, tr_o) & np.isfinite(y)
    cut = tr_o[int(0.75 * len(tr_o))]
    fit_m, val_m = tr & (iv + 22 <= cut), tr & (iv >= cut)
    best, bl = None, np.inf
    if learner == "STACK":
        lo, hi = np.nanpercentile(y[tr], [1, 99])
        yc = np.clip(y, lo, hi)
        for a in A.ALPHAS:
            mm = A.ridge(Z[fit_m], yc[fit_m], a)
            e = float(np.mean((A.rpred(mm, Z[val_m]) - y[val_m]) ** 2))
            if e <= bl:
                best, bl = a, e
        mr = A.ridge(Z[tr], yc[tr], best)
        mgs = [HistGradientBoostingRegressor(loss="absolute_error", **{**A.GBT, **gbt_kw, **({"random_state": r} if seeds else {})}).fit(Z[tr], yc[tr])
               for r in (seeds or (None,))]
    else:
        yr = RO.centred_rank_by_origin(y, iv)
        nper = pd.Series(iv).map(pd.Series(iv).value_counts()).to_numpy().astype(float)
        w = 1.0 / nper
        for a in A.ALPHAS:
            mm = RO.wridge(Z[fit_m], yr[fit_m], w[fit_m], a)
            e = float(np.sum(w[val_m] * (A.rpred(mm, Z[val_m]) - yr[val_m]) ** 2))
            if e <= bl:
                best, bl = a, e
        mr = RO.wridge(Z[tr], yr[tr], w[tr], best)
        mgs = [HistGradientBoostingRegressor(loss="squared_error", **{**A.GBT, **gbt_kw, **({"random_state": r} if seeds else {})}).fit(
            Z[tr], yr[tr], sample_weight=w[tr] / w[tr].mean()) for r in (seeds or (None,))]
    return (lambda Zq: 0.5 * (A.rpred(mr, Zq) + np.mean([g.predict(Zq) for g in mgs], axis=0)),
            {"alpha": best, "train_rows": int(tr.sum()), "gbt_n_iter": [int(g.n_iter_) for g in mgs], "gbt_seeds": list(seeds) or "registered"})


def live_features(c2: dict, cutoff: str, members: np.ndarray) -> Path:
    """A1's unchanged feature code for the live cutoff rows on representation B2 (as research_snapshot.build, output redirected)."""
    import agg_all_signals_a1 as A
    import continuation_20261209 as CT
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    work = OUT / "_work_live"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    shutil.copy(RES / "agg-all-signals-a1" / "protocol.json", work / "protocol.json")
    idir = OUT / "_issuance_live"
    idir.mkdir(parents=True, exist_ok=True)
    (idir / "issuance.json").write_text(json.dumps(CT.breadth_issuance(c2)))
    orig = (L.ctx, L.OUT, L.load_issued, A.OUT)
    try:
        L.ctx, L.OUT, L.load_issued, A.OUT = (lambda: c2), idir, (lambda: {cutoff: members}), work
        assert Path(work).resolve().is_relative_to((RES / "continuation-20261209").resolve()) and Path(idir).resolve().is_relative_to((RES / "continuation-20261209").resolve()), "isolation: A1 output must stay under continuation-20261209"
        A.stage_features()
    finally:
        L.ctx, L.OUT, L.load_issued, A.OUT = orig
    d = np.load(work / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    dates = list(c2["bp"].dates)
    i = dates.index(cutoff)
    mom = np.full((len(c2["info"]), len(dates)), np.nan)
    ok = c2["row_of"] >= 0
    mom[ok] = c2["bf"]["X"]["mom63"][c2["row_of"][ok]]
    X[:, names.index("asof_breadth")] = PR.peer_breadth(mom, PR.roster_at(c2["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)) or np.nan
    np.savez_compressed(work / "features.npz", X=X, names=np.array(names))
    return work


def run() -> dict:
    import agg_all_signals_a1 as A
    import continuation_20261209 as CT
    import exp_20261209 as EX
    import liquid250_benchmark_20261125 as L
    import robust_20261209 as RB
    from app.forecast import pitroster as PR
    created = dt.datetime.now(dt.timezone.utc)
    man_op = json.loads((OPSNAP / "manifest.json").read_text())
    cutoff = man_op["cutoff_session"]
    op = pd.read_csv(OPSNAP / f"snapshot_{cutoff}.csv.gz")
    c = L.ctx()
    dates = list(c["bp"].dates)
    assert dates[-1] == cutoff, f"panel ends {dates[-1]}, operational snapshot cutoff {cutoff}: same cutoff required"
    s_cut = dates.index(cutoff)
    c2 = CT.rep_ctx(CT.panel("B2"), adjust_volume=True)
    ros = PR.roster_at(c["V"], s_cut, liquid_top=L.TOP, min_observed=L.MIN_OBS)
    members = np.array([int(a) for a in ros["members"] if c["row_of"][a] >= 0 and np.isfinite(c["bp"].close[c["row_of"][a], s_cut])])
    assert set(members.tolist()) == set(op.a.astype(int).tolist()), "live roster differs from the operational snapshot's"
    wl = live_features(c2, cutoff, members)
    # operational A live rows: the operational snapshot's own work folder (same cutoff); historical A: release work_A (frozen issuance)
    dA = np.load(OPWORK / "features.npz", allow_pickle=True)
    mA_all = pd.read_csv(OPWORK / "rows.csv.gz")
    names = list(dA["names"])
    fam = json.loads((OPWORK / "families.json").read_text())
    liveA = (mA_all.origin == cutoff).to_numpy()
    histA = mA_all.origin.isin(set(pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin"]).origin)).to_numpy()
    mA = mA_all[histA | liveA].reset_index(drop=True)
    XA = dA["X"][histA | liveA]
    d2l = np.load(wl / "features.npz", allow_pickle=True)
    m2l = pd.read_csv(wl / "rows.csv.gz")
    assert list(d2l["names"]) == names
    # B2 historical: union rows; matched (frozen) and B2 populations
    pop = EX.population_rows()
    d2 = np.load(CON / "features" / "work_B2" / "features.npz", allow_pickle=True)
    X2 = d2["X"]

    def stack_meta(Xh, mh, Xl, ml):
        ml = ml.copy()
        ml["y"] = np.nan
        M = pd.concat([mh[["origin", "i", "a", "y"]], ml[["origin", "i", "a", "y"]]], ignore_index=True)
        X = np.vstack([Xh, Xl])
        Z, _ = A.design(X, M, fam, names, list(fam))
        return Z, M, (M.origin == cutoff).to_numpy()
    rows = op[["a", "symbol", "rank_status", "support_class", "STACK_refit", "C_refit", "mom12_1"]].copy()
    rows["a"] = rows.a.astype(int)
    live_a = m2l.a.astype(int).to_numpy()
    out_cols, cards = {}, {}
    # S0 / S0' / S1: A-trained models
    ZA, MA, LA = stack_meta(XA[~(mA.origin == cutoff).to_numpy()], mA[mA.origin != cutoff], XA[(mA.origin == cutoff).to_numpy()], mA[mA.origin == cutoff])
    a_order_A = MA.a.to_numpy()[LA].astype(int)
    Z2live_with_A, _, L2A = stack_meta(XA[~(mA.origin == cutoff).to_numpy()], mA[mA.origin != cutoff], d2l["X"], m2l)
    for lr in ("STACK", "C"):
        f0, cards[f"{lr}_S0"] = fit_once(lr, ZA, MA, s_cut, {})
        out_cols[f"{lr}_S0"] = pd.Series(f0(ZA[LA]), index=a_order_A)
        f0b, cards[f"{lr}_S0seed1"] = fit_once(lr, ZA, MA, s_cut, {"random_state": 1})
        out_cols[f"{lr}_S0seed1"] = pd.Series(f0b(ZA[LA]), index=a_order_A)
        out_cols[f"{lr}_S1"] = pd.Series(f0(Z2live_with_A[L2A]), index=live_a)
        log("A models", lr)
    # S2: B2 features on the frozen population; S3 (and S4): B2 population
    for tag, mask in (("S2", pop.in_A.to_numpy()), ("S3", pop.in_B2.to_numpy())):
        mh = pop[mask][["origin", "i", "a", "y"]].reset_index(drop=True)
        Z, M, Lm = stack_meta(X2[mask], mh, d2l["X"], m2l)
        for lr in ("STACK", "C"):
            f_, cards[f"{lr}_{tag}"] = fit_once(lr, Z, M, s_cut, {})
            out_cols[f"{lr}_{tag}"] = pd.Series(f_(Z[Lm]), index=live_a)
            if tag == "S3":
                res = json.loads((CON / "complete-policy" / "results.json").read_text()) if (CON / "complete-policy" / "results.json").exists() else {}
                stab = res.get("stability", {})
                if stab.get("decision") == "ADOPT_AS_RESEARCH_DEFAULT" and stab.get("intervention") in ("NOES", "SEED_BAG"):
                    if stab["intervention"] == "NOES":
                        f4, cards[f"{lr}_S4"] = fit_once(lr, Z, M, s_cut, {"early_stopping": False})
                    else:
                        f4, cards[f"{lr}_S4"] = fit_once(lr, Z, M, s_cut, {}, seeds=(0, 1, 2, 3, 4))
                    out_cols[f"{lr}_S4"] = pd.Series(f4(Z[Lm]), index=live_a)
            log("B2 models", tag, lr)
    for k, s in out_cols.items():
        rows[k] = rows.a.map(s)
    rows["mom12_1_B2"] = rows.a.map(pd.Series(d2l["X"][:, names.index("mom12_1")], index=live_a))
    el2 = c2["bf"]["eligible"][:, s_cut]
    elA = c["bf"]["eligible"][:, s_cut]
    rows["eligible_A"] = [bool(elA[c["row_of"][a]]) for a in rows.a]
    rows["eligible_B2"] = [bool(el2[c["row_of"][a]]) for a in rows.a]
    served = rows.rank_status == "RANKED"
    rows["status_B2"] = np.where(~rows.eligible_B2, "WITHHELD_NOT_B2_ELIGIBLE",
                                 np.where(rows.rank_status.isin(["WITHHELD_NOT_AN_EQUITY", "WITHHELD_LOW_SUPPORT"]), rows.rank_status, "RANKED"))

    def cmp(a, b, mask):
        m = mask & rows[a].notna() & rows[b].notna()
        x, y = rows.loc[m, a].rank(), rows.loc[m, b].rank()
        top_a, top_b = set(rows.loc[m].nlargest(20, a).a), set(rows.loc[m].nlargest(20, b).a)
        return {"names": int(m.sum()), "spearman": float(np.corrcoef(x, y)[0, 1]), "top20_overlap": len(top_a & top_b)}
    common = served & (rows.status_B2 == "RANKED")
    ladder = {}
    for lr in ("STACK", "C"):
        ladder[lr] = {"parity S0 vs operational snapshot": cmp(f"{lr}_S0", f"{lr}_refit", served),
                      "seed noise S0 vs S0 seed 1": cmp(f"{lr}_S0", f"{lr}_S0seed1", common),
                      "representation at inference S0 -> S1": cmp(f"{lr}_S0", f"{lr}_S1", common),
                      "representation in training S1 -> S2": cmp(f"{lr}_S1", f"{lr}_S2", common),
                      "training population S2 -> S3": cmp(f"{lr}_S2", f"{lr}_S3", common),
                      "total S0 -> S3": cmp(f"{lr}_S0", f"{lr}_S3", common)}
        if f"{lr}_S4" in rows:
            ladder[lr]["stability intervention S3 -> S4"] = cmp(f"{lr}_S3", f"{lr}_S4", common)
    ladder["MOM12_1"] = {"A vs B2 feature": cmp("mom12_1", "mom12_1_B2", common)}
    pop_change = {"roster": int(len(rows)), "ranked_operational": int(served.sum()), "ranked_B2": int((rows.status_B2 == "RANKED").sum()),
                  "eligible_A": int(rows.eligible_A.sum()), "eligible_B2": int(rows.eligible_B2.sum()),
                  "B2_ranks_but_operational_withholds": rows[(rows.status_B2 == "RANKED") & ~served][["symbol", "rank_status"]].to_dict("records"),
                  "operational_ranks_but_B2_withholds": rows[served & (rows.status_B2 != "RANKED")][["symbol", "status_B2"]].to_dict("records")}
    # served B2 columns: percentiles among B2-ranked names, the single consensus, model disagreement; withheld names carry no score
    rk = rows.status_B2 == "RANKED"
    best = "S4" if "STACK_S4" in rows else "S3"
    for lr in ("STACK", "C"):
        rows[f"pct_{lr}_B2"] = np.where(rk, rows[f"{lr}_{best}"].where(rk).rank(pct=True), np.nan)
    rows["pct_mom12_1_B2"] = np.where(rk, rows.mom12_1_B2.where(rk).rank(pct=True), np.nan)
    rows["consensus_pct_B2"] = np.where(rk, ((rows.pct_STACK_B2 + rows.pct_C_B2) / 2).where(rk).rank(pct=True), np.nan)
    rows["disagreement_C_vs_STACK_B2"] = np.abs(rows.pct_STACK_B2 - rows.pct_C_B2)
    rows["seed_sensitivity_STACK_pct"] = np.abs(rows.STACK_S0.rank(pct=True) - rows.STACK_S0seed1.rank(pct=True))
    for c_ in ("point_h20_pct", "p_positive_unconditional", "q_ew_05", "q_ew_25", "q_ew_50", "q_ew_75", "q_ew_95", "entry_session", "exit_session"):
        rows[c_] = rows.a.map(op.set_index(op.a.astype(int))[c_])
    rows["grade"] = "RECONSTRUCTED_RESEARCH_SNAPSHOT (B2; isolated; not registered, not counted, not served)"
    d = OUT / f"{cutoff}__{created:%Y%m%dT%H%M%SZ}"
    d.mkdir(parents=True, exist_ok=False)
    raw = rows.to_csv(index=False).encode()
    import gzip
    import io
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(raw)
    (d / f"snapshot_b2_{cutoff}.csv.gz").write_bytes(buf.getvalue())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    man = {"kind": "RECONSTRUCTED_RESEARCH_SNAPSHOT_B2", "status": "RESEARCH, isolated (never served, registered or counted)", "created_utc": created.isoformat(timespec="seconds"),
           "cutoff_session": cutoff, "compared_with": str(OPSNAP.name), "git_head": head, "served_model": best,
           "inputs": {"panel_B2_close_content_sha256": json.loads((CON / "price-reference-b2" / "accounting.json").read_text())["panel_B2_close_content_sha256"],
                      "work_B2_receipt": json.loads((CON / "features" / "work_B2" / "receipt.json").read_text()),
                      "labels_content_sha256": json.loads((CON / "labels.json").read_text())["labels_content_sha256"]},
           "model_cards": cards, "attribution_ladder": ladder, "population_change": pop_change, "snapshot_content_sha256": sha(raw),
           "point_and_probability": "point: the matured pooled median (no model beats it); probability: the unconditional matured base rate (no calibrated skill); "
                                    "ranges: the operational snapshot's off-cycle RANGE_IV_v1 method, carried (historical calibration only)",
           "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("snapshot_b2_20261209.py", "continuation_20261209.py", "exp_20261209.py", "robust_20261209.py")}}
    (d / "manifest.json").write_text(json.dumps(man, indent=1, default=float))
    return {"dir": str(d), "attribution_ladder": ladder, "population_change": {k: v for k, v in pop_change.items() if not isinstance(v, list)} | {
        "B2_ranks_but_operational_withholds": pop_change["B2_ranks_but_operational_withholds"], "operational_ranks_but_B2_withholds": pop_change["operational_ranks_but_B2_withholds"]}}


if __name__ == "__main__":
    print(json.dumps({"run": run}[sys.argv[1]](), indent=1, default=float)[:12000])
