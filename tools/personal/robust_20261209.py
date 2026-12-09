#!/usr/bin/env python3
"""Learner robustness and refit sensitivity (continuation directive of 9 Dec 2026, Part V). OUTCOME-BLIND: models are fitted on the frozen A1
training labels exactly as A1 / requalification run 2 fit them (expanding window, 22-session embargo, refit every 13 exposed origins), but NO
evaluation statistic (IC, MAE, return) is computed here; only prediction-to-prediction comparisons. The rule that chooses at most ONE
stability intervention is fixed in diag-protocol.json before the first diagnostic fit.

Data scenarios (features by A1's unchanged code on the matched frozen issuance, 182,245 rows; identical rows and labels in every scenario):
  A      release work_A (registered exchange-archive panel, current sources)
  B      release work_B (reconstructed panel B, run 2)
  Brun1  the superseded run-1 panel B (the 83-cell + 1,025-finiteness difference behind the release's -0.004 STACK refit change)
  Bfix3  B with only the three M-1 phantom cells removed (continuation_20261209 fix3)
  B2     the new B2 representation (continuation work_B2 restricted to the frozen rows; per-row features do not depend on the issued set)
Learner configurations (A1 / run 2 code, member by member):
  RIDGE       A1 ridge (STACK) / rank-objective weighted ridge (C): deterministic
  GBT_ES0     the registered HistGradientBoostingRegressor (early_stopping='auto' -> ON above 10,000 rows: a random 10% validation split chosen by
              random_state=0; at the registered max_iter=300 it never stops in the saved models, so its only effect is to train on a seed-chosen 90%)
  GBT_ES1/2   the same with random_state 1 / 2 (paired across scenarios: the seed noise of the registered configuration)
  GBT_NOES    early_stopping=False, otherwise identical (trains on every row; no random component)
Comparisons (pre-defined; median and 10th percentile of per-origin Spearman, mean and minimum top-20 overlap, mean absolute change of the
within-origin rank percentile, 99th percentile of the largest per-origin rank displacement, prediction dispersion ratio, by liquidity half):
  1 same model, same inputs              determinism: GBT_ES0 on B fitted twice (first refit block)
  2 same frozen model, changed inference  continuation perturb stage (frozen STACK_FWD scores, B vs Bfix3) and release impact M3 (A vs B)
  3 same configuration, changed training  refit on each scenario pair, same config and seed
  4 changed training AND inference         the same refits (each scenario predicts with its own features)
  5 genuinely new market observations      at every refit, the block's rows scored by the PREVIOUS model and by the new one (responsiveness)
  algorithmic                             GBT_ES0 vs GBT_ES1 vs GBT_ES2 on the same scenario

    robust_20261209.py protocol | amend | diag | report      (diag-amendment-1.json: B2 rebuilt after review M2, before any B2 fit)"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
REL9 = RES / "release-20261209"
OUT = RES / "continuation-20261209" / "robust"
FEAT = RES / "continuation-20261209" / "features"
A1D = RES / "agg-all-signals-a1"
WORK = {"A": REL9 / "reconstruction-impact" / "work_A", "B": REL9 / "reconstruction-impact" / "work_B", "Brun1": FEAT / "work_Brun1",
        "Bfix3": FEAT / "work_Bfix3", "B2": FEAT / "work_B2"}
GBT_CFG = {"GBT_ES0": {"random_state": 0}, "GBT_ES1": {"random_state": 1}, "GBT_ES2": {"random_state": 2}, "GBT_NOES": {"early_stopping": False}}
PLAN = [  # (learner, config, scenario) in run order; RIDGE members are fitted inside every first visit of a scenario
    ("STACK", "GBT_ES0", "B"), ("STACK", "GBT_ES0", "Bfix3"), ("STACK", "GBT_NOES", "B"), ("STACK", "GBT_NOES", "Bfix3"),
    ("STACK", "GBT_ES1", "B"), ("STACK", "GBT_ES1", "Bfix3"), ("STACK", "GBT_ES2", "B"), ("STACK", "GBT_ES2", "Bfix3"),
    ("STACK", "GBT_ES0", "Brun1"), ("STACK", "GBT_NOES", "Brun1"), ("STACK", "GBT_ES0", "A"), ("STACK", "GBT_NOES", "A"),
    ("STACK", "GBT_ES0", "B2"), ("STACK", "GBT_NOES", "B2"),
    ("C", "GBT_ES0", "B"), ("C", "GBT_ES0", "Bfix3"), ("C", "GBT_NOES", "B"), ("C", "GBT_NOES", "Bfix3"), ("C", "GBT_ES1", "B"), ("C", "GBT_ES1", "Bfix3"),
    ("C", "GBT_ES0", "B2"), ("C", "GBT_NOES", "B2"),
]
CHOICE_RULE = """Chosen from the diagnostic BEFORE any evaluation; applied separately to STACK and C, and the SAME change is used for both if both qualify (one
intervention: one change to the GBT member). Notation: S_data(cfg) = median per-origin Spearman of the full learner (0.5 ridge + 0.5 GBT) between
scenarios B and Bfix3 under cfg (the smallest real, documented input correction); S_run(cfg) the same for B vs Brun1; S_seed = median per-origin
Spearman GBT_ES0 vs GBT_ES1 on B (full learner); R(cfg) = responsiveness: 1 - median per-origin Spearman between the previous and the new model on
the same block rows, on B.
  1 NOES        if S_data(NOES) - S_data(ES0) >= 0.02 AND S_run(NOES) - S_run(ES0) >= 0.02 AND R(NOES) >= 0.5 R(ES0)
                -> candidate: early_stopping=False (train on every row; no random holdout)
  2 SEED_BAG    else if (1 - S_seed) >= 0.5 (1 - S_data(ES0))   (seed noise is at least half of the data-perturbation sensitivity)
                -> candidate: the mean of 5 registered GBTs with random_state 0..4
  3 NONE        otherwise: no stability intervention is justified; the registered learner is retained
The ridge-only learner is NOT a candidate: it changes the information content (A1: ALL_RIDGE vs STACK is a model-family comparison already
made) rather than the stability of the same learner, and BR1 / ENS_RANK_E1 already tested combinations of different experts."""


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def protocol() -> dict:
    p = OUT / "diag-protocol.json"
    if p.exists():
        raise SystemExit("diag protocol exists; never rewritten")
    OUT.mkdir(parents=True, exist_ok=True)
    code = {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("robust_20261209.py", "agg_all_signals_a1.py", "rank_obj_a1.py", "liquid250_benchmark_20261125.py")}
    body = {"study": "ROBUST_20261209_DIAGNOSTIC", "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "choice_rule": CHOICE_RULE, "plan": PLAN, "configs": GBT_CFG, "code_sha256": code, "inputs_content_sha256": _inputs(),
            "state_at_recording": "no diagnostic fit has run; no IC / MAE / return of any new fit exists; no new-population label value has been examined"}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"]}


def _inputs() -> dict:
    """content hashes of every scenario's feature matrix (decompressed array bytes: independent of the gzip header) and of the training labels."""
    out = {t: sha(np.ascontiguousarray(np.load(w / "features.npz", allow_pickle=True)["X"]).tobytes()) for t, w in WORK.items()}
    out["a1_rows"] = sha(pd.read_csv(A1D / "rows.csv.gz").to_csv(index=False).encode())
    out["identity_map"] = sha((RES / "continuation-20261209" / "identity_map.csv.gz").read_bytes())
    return out


def meta_frozen() -> pd.DataFrame:
    return pd.read_csv(A1D / "rows.csv.gz")


def scenario(tag: str, meta: pd.DataFrame):
    """(X, names, fam) aligned to the frozen A1 row order."""
    w = WORK[tag]
    d = np.load(w / "features.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    m = pd.read_csv(w / "rows.csv.gz", usecols=["origin", "a"])
    fam = json.loads((w / "families.json").read_text())
    # work rows carry CURRENT ids, A1 rows FROZEN ids (new listings renumber issuers): align through the registered map, never by raw id
    im = pd.read_csv(RES / "continuation-20261209" / "identity_map.csv.gz")
    cur = meta[["origin", "a"]].rename(columns={"a": "a_frozen"}).merge(im, on=["origin", "a_frozen"], how="left", validate="one_to_one")
    assert cur.a.notna().all() and len(cur) == len(meta)
    pos = pd.Series(np.arange(len(m)), index=pd.MultiIndex.from_arrays([m.origin, m.a]))
    idx = pos.loc[list(zip(cur.origin, cur.a.astype(int)))].to_numpy()
    if tag != "B2":
        assert (idx == np.arange(len(meta))).all(), f"{tag}: frozen-issuance work rows are not in A1 order"
    return X[idx], names, fam


def loop(learner: str, Z, meta, gbt_kw: dict, ridge_only: bool = False, only_first_block: bool = False):
    """A1 stack_loop / nosurv_c_a1.loop, unchanged except the GBT keyword override; returns the ridge member, the GBT member and, for every block
    after the first, the block's predictions by the PREVIOUS model (ridge and GBT)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    grid = sorted(set(iv.tolist()))
    exposed = sorted({int(x) for x in meta[meta.origin.isin(L.exposed())]["i"]})
    if learner == "C":
        yr = RO.centred_rank_by_origin(y, iv)
        nper = pd.Series(iv).map(pd.Series(iv).value_counts()).to_numpy().astype(float)
        w_base = 1.0 / nper
    pr, pg, ppr, ppg = (np.full(len(meta), np.nan) for _ in range(4))
    mr = mg = None
    niter = []
    for n_, s in enumerate(exposed):
        m = iv == s
        if n_ % A.REFIT == 0 or mr is None:
            if only_first_block and n_ > 0:
                break
            if mr is not None:                                        # the block about to be refitted, scored by the previous model
                blk = np.isin(iv, exposed[n_: n_ + A.REFIT])
                ppr[blk] = A.rpred(mr, Z[blk])
                if mg is not None:
                    ppg[blk] = mg.predict(Z[blk])
            tr_o = [j for j in grid if j + 22 <= s]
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
                if not ridge_only:
                    mg = HistGradientBoostingRegressor(loss="absolute_error", **{**A.GBT, **gbt_kw}).fit(Z[tr], yc[tr])
            else:
                for a in A.ALPHAS:
                    mm = RO.wridge(Z[fit_m], yr[fit_m], w_base[fit_m], a)
                    e = float(np.sum(w_base[val_m] * (A.rpred(mm, Z[val_m]) - yr[val_m]) ** 2))
                    if e <= bl:
                        best, bl = a, e
                mr = RO.wridge(Z[tr], yr[tr], w_base[tr], best)
                if not ridge_only:
                    mg = HistGradientBoostingRegressor(loss="squared_error", **{**A.GBT, **gbt_kw}).fit(Z[tr], yr[tr], sample_weight=w_base[tr] / w_base[tr].mean())
            if mg is not None:
                niter.append(int(mg.n_iter_))
        pr[m] = A.rpred(mr, Z[m])
        if mg is not None:
            pg[m] = mg.predict(Z[m])
    return pr, pg, ppr, ppg, niter


AMENDMENT_1 = """Review M2 (market data, 9 Dec 2026) found, after the protocol and before any fit on scenario B2: (M2-1, mandatory) B2's volume_trend
used raw share volume across adjusted splits and bonuses, biasing it by about 0.8 SD for the newly eligible cohort; (ADV-2) 10 single small-multiplier
records booked phantoms (no opening gap); (ADV-3) a combined record re-issued as two records on a new date was not superseded; (ADV-1) 4 Bc files were
skipped. B2 was rebuilt with all four fixed (price_reference_b2_20261209.py, continuation_20261209.rep_ctx adjust_volume) and its features rebuilt.
The diagnostic was stopped after 7 fits, ALL on scenarios B and Bfix3, whose inputs are unchanged (their prediction files are pinned below); no fit
on B2, Brun1 or A had run. Plan, configurations, comparisons and the choice rule are unchanged. robust_20261209.py changed only to verify this
amendment."""


def amend() -> dict:
    p = json.loads((OUT / "diag-protocol.json").read_text())
    f = OUT / "diag-amendment-1.json"
    if f.exists():
        raise SystemExit("amendment 1 exists; never rewritten")
    done = {x.name: sha(x.read_bytes()) for x in sorted((OUT / "preds").glob("*.npz"))}
    assert all(n.split("_")[-1].split(".")[0] in ("B", "Bfix3") for n in done), "a completed fit is on a changed scenario"
    body = {"amends": p["sha256"], "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "reason": AMENDMENT_1,
            "completed_fits_kept": done, "inputs_content_sha256": _inputs(),
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in p["code_sha256"]}}
    body["sha256"] = canon(body)
    f.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"]}


def _verify_diag() -> dict:
    p = json.loads((OUT / "diag-protocol.json").read_text())
    assert canon({k: v for k, v in p.items() if k != "sha256"}) == p["sha256"], "diag protocol edited"
    pin = p
    f = OUT / "diag-amendment-1.json"
    if f.exists():
        a = json.loads(f.read_text())
        assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"] and a["amends"] == p["sha256"], "amendment 1 edited or unlinked"
        for n, h in a["completed_fits_kept"].items():
            assert sha((OUT / "preds" / n).read_bytes()) == h, f"kept fit changed: {n}"
        pin = a
    for m, h in pin["code_sha256"].items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    assert _inputs() == pin["inputs_content_sha256"], "diagnostic inputs changed"
    return p


def diag() -> dict:
    import agg_all_signals_a1 as A
    p = _verify_diag()
    meta = meta_frozen()
    pdir = OUT / "preds"
    pdir.mkdir(parents=True, exist_ok=True)
    # 1 determinism: the registered GBT on B, first refit block, twice
    det = pdir / "determinism.json"
    if not det.exists():
        X, names, fam = scenario("B", meta)
        Z, _ = A.design(X, meta, fam, names, list(fam))
        a1 = loop("STACK", Z, meta, GBT_CFG["GBT_ES0"], only_first_block=True)
        a2 = loop("STACK", Z, meta, GBT_CFG["GBT_ES0"], only_first_block=True)
        ok = np.isfinite(a1[1])
        det.write_text(json.dumps({"rows": int(ok.sum()), "max_abs_diff_gbt": float(np.max(np.abs(a1[1][ok] - a2[1][ok]))),
                                   "max_abs_diff_ridge": float(np.max(np.abs(a1[0][ok] - a2[0][ok])))}, indent=1))
        log("determinism", det.read_text())
    Zc = {}
    for learner, cfg, scen in p["plan"]:
        f = pdir / f"{learner}_{cfg}_{scen}.npz"
        if f.exists():
            continue
        if scen not in Zc:
            Zc.clear()
            X, names, fam = scenario(scen, meta)
            Zc[scen] = A.design(X, meta, fam, names, list(fam))[0]
        t0 = dt.datetime.now()
        pr, pg, ppr, ppg, niter = loop(learner, Zc[scen], meta, GBT_CFG[cfg])
        np.savez_compressed(f, ridge=pr, gbt=pg, prev_ridge=ppr, prev_gbt=ppg, n_iter=np.array(niter))
        log("fit", learner, cfg, scen, "n_iter", sorted(set(niter)), "minutes", round((dt.datetime.now() - t0).total_seconds() / 60, 1))
    return {"done": True}


# ---- report (prediction-to-prediction only) ------------------------------------------------------------------------------------------------------
def _cmp(a, b, iv, sel, liq):
    from scipy.stats import rankdata
    rho, top, mrank, disp, sdr, rliq, rill = [], [], [], [], [], [], []
    for s in np.unique(iv[sel]):
        m = sel & (iv == s) & np.isfinite(a) & np.isfinite(b)
        n = int(m.sum())
        if n < 20:
            continue
        ra, rb = rankdata(a[m]) / n, rankdata(b[m]) / n
        rho.append(float(np.corrcoef(ra, rb)[0, 1]))
        ta, tb = set(np.argsort(-a[m])[:20]), set(np.argsort(-b[m])[:20])
        top.append(len(ta & tb))
        mrank.append(float(np.mean(np.abs(ra - rb))))
        disp.append(float(np.max(np.abs(ra - rb))))
        sdr.append(float(np.std(b[m]) / np.std(a[m])) if np.std(a[m]) > 0 else np.nan)
        lq = liq[m] >= np.nanmedian(liq[m])
        for g, acc in ((lq, rliq), (~lq, rill)):
            if g.sum() > 5:
                acc.append(float(np.corrcoef(ra[g], rb[g])[0, 1]))
    rho = np.array(rho)
    return {"origins": len(rho), "median_spearman": float(np.median(rho)), "p10_spearman": float(np.quantile(rho, 0.1)), "mean_top20_overlap": float(np.mean(top)),
            "min_top20_overlap": int(np.min(top)), "mean_abs_rank_pct_change": float(np.mean(mrank)), "p99_max_rank_displacement": float(np.quantile(disp, 0.99)),
            "median_dispersion_ratio": float(np.nanmedian(sdr)), "median_spearman_liquid_half": float(np.median(rliq)), "median_spearman_illiquid_half": float(np.median(rill))}


def report() -> dict:
    import liquid250_benchmark_20261125 as L
    meta = meta_frozen()
    iv = meta["i"].to_numpy()
    sel = meta.origin.isin(set(L.exposed())).to_numpy()
    d = np.load(WORK["A"] / "features.npz", allow_pickle=True)
    liq = d["X"][:, list(d["names"]).index("log_traded_value")]
    pdir = OUT / "preds"
    P = {}
    for f in sorted(pdir.glob("*.npz")):
        z = np.load(f)
        learner, cfg, scen = f.stem.split("_", 1)[0], "_".join(f.stem.split("_")[1:3]), f.stem.split("_")[-1]
        P[(learner, cfg, scen)] = {"ridge": z["ridge"], "gbt": z["gbt"], "full": 0.5 * (z["ridge"] + z["gbt"]), "prev_full": 0.5 * (z["prev_ridge"] + z["prev_gbt"]),
                                   "n_iter": z["n_iter"].tolist()}
    out = {"determinism": json.loads((pdir / "determinism.json").read_text()), "n_iter": {"/".join(k): sorted(set(v["n_iter"])) for k, v in P.items()}, "comparisons": {}}
    C = out["comparisons"]

    def add(name, k1, k2, part="full"):
        if k1 in P and k2 in P:
            C[name + f" [{part}]"] = _cmp(P[k1][part], P[k2][part], iv, sel, liq)
    for lr in ("STACK", "C"):
        for cfg in ("GBT_ES0", "GBT_NOES", "GBT_ES1", "GBT_ES2"):
            for s1, s2 in (("B", "Bfix3"), ("B", "Brun1"), ("A", "B"), ("B", "B2")):
                for part in ("full", "ridge", "gbt"):
                    add(f"{lr} {cfg} data {s1} vs {s2}", (lr, cfg, s1), (lr, cfg, s2), part)
        for scen in ("B", "Bfix3"):
            for c1, c2 in (("GBT_ES0", "GBT_ES1"), ("GBT_ES0", "GBT_ES2"), ("GBT_ES1", "GBT_ES2"), ("GBT_ES0", "GBT_NOES")):
                for part in ("full", "gbt"):
                    add(f"{lr} seed/config {scen} {c1} vs {c2}", (lr, c1, scen), (lr, c2, scen), part)
        for cfg in ("GBT_ES0", "GBT_NOES"):
            k = (lr, cfg, "B")
            if k in P:
                m = sel & np.isfinite(P[k]["prev_full"])
                C[f"{lr} {cfg} B new-observations: previous vs refitted model [full]"] = _cmp(P[k]["prev_full"], P[k]["full"], iv, m, liq)
    # the choice rule, mechanically
    choice = {}
    for lr in ("STACK", "C"):
        g = lambda n: C.get(n, {}).get("median_spearman", np.nan)        # noqa: E731
        sd0, sdn = g(f"{lr} GBT_ES0 data B vs Bfix3 [full]"), g(f"{lr} GBT_NOES data B vs Bfix3 [full]")
        sr0, srn = g(f"{lr} GBT_ES0 data B vs Brun1 [full]"), g(f"{lr} GBT_NOES data B vs Brun1 [full]")
        ss = g(f"{lr} seed/config B GBT_ES0 vs GBT_ES1 [full]")
        r0 = 1 - g(f"{lr} GBT_ES0 B new-observations: previous vs refitted model [full]")
        rn = 1 - g(f"{lr} GBT_NOES B new-observations: previous vs refitted model [full]")
        c1 = (sdn - sd0 >= 0.02) and (np.isnan(srn) or np.isnan(sr0) or srn - sr0 >= 0.02) and (rn >= 0.5 * r0)
        c2 = (1 - ss) >= 0.5 * (1 - sd0)
        choice[lr] = {"S_data_ES0": sd0, "S_data_NOES": sdn, "S_run_ES0": sr0, "S_run_NOES": srn, "S_seed": ss, "R_ES0": r0, "R_NOES": rn,
                      "rule1_NOES": bool(c1), "rule2_SEED_BAG": bool((not c1) and c2), "choice": "NOES" if c1 else ("SEED_BAG" if c2 else "NONE"),
                      "note": "S_run uses Brun1 where fitted (STACK only); for C rule 1 uses S_data only"}
    both = {v["choice"] for v in choice.values()}
    out["choice"] = choice
    out["intervention"] = (next(iter(both)) if len(both) == 1 else ("NOES" if "NOES" in both else ("SEED_BAG" if "SEED_BAG" in both else "NONE")))
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (OUT / "diag-report.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    print(json.dumps({"protocol": protocol, "amend": amend, "diag": diag, "report": report}[sys.argv[1]](), indent=1, default=float)[:15000])
