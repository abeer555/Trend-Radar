#!/usr/bin/env python3
"""POST_HOC sensitivity for COMPLETE_POLICY_20261209 (continuation directive of 9 Dec 2026), run AFTER its results were read and NOT part of its
protocol: how large are labelled IC and net top-20 differences between two refits that differ only in the GBT random seed (or the early-stopping
holdout)? It gives the noise scale against which the experiment's single-seed contrasts (P_B2 - P_A for STACK: IC -0.0104, net -0.285 pp) are read.
It changes no decision. Uses only predictions already saved by the robustness diagnostic (robust/preds, frozen issuance rows, A1 order = frozen ids),
labels-v2 on those rows, and the experiment's own metric code (exp_20261209._core) on the 407 exposed origins. Writes
complete-policy/posthoc-seed-noise.json.

bagfit / bagreport (prediction-to-prediction, no label): the measured stability of the adopted SEED_BAG intervention. Two DISJOINT 3-seed bags
of the GBT member on scenario B (seeds 0,1,2 vs 3,4,5; seeds 0-2 reuse the diagnostic's fits where they exist), each beside the same ridge member;
the median per-origin Spearman between the two bags' full learners is compared with single seed vs single seed (0.854 STACK, 0.891 C), and the
5-seed value is projected by Spearman-Brown from the GBT member's measured single- and 3-bag agreement. Extra fits go to robust/posthoc-preds
(never robust/preds, which the diagnostic report reads).

aseed (after review Q3 M2/A6; post hoc, label-aware): STACK GBT seeds 1 and 2 on scenario A (A's own seed noise was unmeasured), then the
representation contrast between 3-seed bags (A seeds 0-2 vs B, Bfix3 and B2 seeds 0-2 where they exist; IC and net top-20 by the experiment's metric
code, which removes most single-seed noise from the contrast), and the data-perturbation stability of the bag (B vs Bfix3, prediction-to-prediction).

    posthoc_seed_noise_20261209.py run | bagfit | bagreport | aseed"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))


def run() -> dict:
    import exp_20261209 as EX
    import liquid250_benchmark_20261125 as L
    from app.data.universe import load_universe
    from app.forecast import costs as CO
    assert (EX.OUT / "results.json").exists(), "post hoc: the experiment must already be scored"
    m = EX.population_rows()
    m = m[m.in_A].reset_index(drop=True)
    im = pd.read_csv(EX.CON / "identity_map.csv.gz")
    m = m.merge(im, on=["origin", "a"], how="left", validate="many_to_one")
    a1 = pd.read_csv(EX.RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin", "a"]).rename(columns={"a": "a_frozen"})
    cols = {}
    for f in sorted((EX.CON / "robust" / "preds").glob("*.npz")):
        z = np.load(f)
        a1[f.stem] = 0.5 * (z["ridge"] + z["gbt"])
        cols[f.stem] = f.stem
    m = m.merge(a1, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    secmap = {u.ticker[:-3] if u.ticker.endswith(".NS") else u.ticker: u.sector for u in load_universe()}
    m["sector"] = m.ticker.astype(str).str.split("#").str[0].map(secmap).fillna("Unknown")
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    origins = sorted(o for o in m.origin.unique() if o in set(L.exposed()))
    pol = {k: ("in_A", {"M": k}) for k in cols}
    D, _, _ = EX._core(m, pol, origins, rt)
    g = lambda k: D[f"{k}:M"]                                                               # noqa: E731
    out = {"grade": "POST_HOC sensitivity (after COMPLETE_POLICY_20261209 results were read); changes no decision",
           "origins": len(D[next(iter(D))]["ic_own"]), "means": {k: {"ic": float(np.nanmean(g(k)["ic_own"])), "net_pp": float(np.nanmean(g(k)["net"]))} for k in cols},
           "pairs": {}}
    pairs = [("STACK_GBT_ES0_B", "STACK_GBT_ES1_B"), ("STACK_GBT_ES0_B", "STACK_GBT_ES2_B"), ("STACK_GBT_ES1_B", "STACK_GBT_ES2_B"),
             ("STACK_GBT_ES0_Bfix3", "STACK_GBT_ES1_Bfix3"), ("STACK_GBT_ES0_Bfix3", "STACK_GBT_ES2_Bfix3"), ("STACK_GBT_ES1_Bfix3", "STACK_GBT_ES2_Bfix3"),
             ("STACK_GBT_ES0_B", "STACK_GBT_NOES_B"), ("STACK_GBT_ES0_A", "STACK_GBT_NOES_A"), ("STACK_GBT_ES0_B2", "STACK_GBT_NOES_B2"),
             ("STACK_GBT_ES0_B", "STACK_GBT_ES0_Bfix3"),
             ("C_GBT_ES0_B", "C_GBT_ES1_B"), ("C_GBT_ES0_Bfix3", "C_GBT_ES1_Bfix3"), ("C_GBT_ES0_B", "C_GBT_NOES_B"), ("C_GBT_ES0_B2", "C_GBT_NOES_B2"),
             ("C_GBT_ES0_B", "C_GBT_ES0_Bfix3"),
             ("STACK_GBT_ES0_A", "STACK_GBT_ES0_B2"), ("STACK_GBT_NOES_A", "STACK_GBT_NOES_B2"), ("STACK_GBT_ES0_A", "STACK_GBT_ES0_B")]
    for k1, k2 in pairs:
        if f"{k1}:M" in D and f"{k2}:M" in D:
            out["pairs"][f"{k2} - {k1}"] = {"ic": EX._stat(g(k2)["ic_own"] - g(k1)["ic_own"]), "net_pp": EX._stat(g(k2)["net"] - g(k1)["net"])}
    seed_pairs = [v for k, v in out["pairs"].items() if ("ES1" in k or "ES2" in k) and "ES0_Bfix3 - " not in k]
    out["seed_only_abs_mean_diff"] = {"ic": [abs(v["ic"]["mean"]) for v in seed_pairs], "net_pp": [abs(v["net_pp"]["mean"]) for v in seed_pairs]}
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (EX.OUT / "posthoc-seed-noise.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def bagfit() -> dict:
    import agg_all_signals_a1 as A
    import robust_20261209 as RB
    meta = RB.meta_frozen()
    X, names, fam = RB.scenario("B", meta)
    Z, _ = A.design(X, meta, fam, names, list(fam))
    pdir = RB.OUT / "posthoc-preds"
    pdir.mkdir(parents=True, exist_ok=True)
    for lr in ("STACK", "C"):
        for s_ in range(6):
            have = RB.OUT / "preds" / f"{lr}_GBT_ES{s_}_B.npz"
            f = pdir / f"{lr}_seed{s_}_B.npz"
            if have.exists() or f.exists():
                continue
            t0 = dt.datetime.now()
            pr, pg, *_ = RB.loop(lr, Z, meta, {"random_state": s_})
            np.savez_compressed(f, ridge=pr, gbt=pg)
            print(dt.datetime.now().strftime("%H:%M:%S"), "fit", lr, "seed", s_, "minutes", round((dt.datetime.now() - t0).total_seconds() / 60, 1), flush=True)
    return {"done": True}


def bagreport() -> dict:
    import liquid250_benchmark_20261125 as L
    import robust_20261209 as RB
    meta = RB.meta_frozen()
    iv = meta["i"].to_numpy()
    sel = meta.origin.isin(set(L.exposed())).to_numpy()
    d = np.load(RB.WORK["A"] / "features.npz", allow_pickle=True)
    liq = d["X"][:, list(d["names"]).index("log_traded_value")]

    def load(lr, s_):
        f = RB.OUT / "preds" / f"{lr}_GBT_ES{s_}_B.npz"
        z = np.load(f if f.exists() else RB.OUT / "posthoc-preds" / f"{lr}_seed{s_}_B.npz")
        return z["ridge"], z["gbt"]
    out = {"grade": "POST_HOC, prediction-to-prediction (no label)"}
    for lr in ("STACK", "C"):
        R = [load(lr, s_) for s_ in range(6)]
        ridge = R[0][0]
        assert all(np.allclose(r[0], ridge, equal_nan=True) for r in R), "ridge member must not depend on the GBT seed"
        g = [r[1] for r in R]
        single = RB._cmp(0.5 * (ridge + g[0]), 0.5 * (ridge + g[3]), iv, sel, liq)
        bag3 = RB._cmp(0.5 * (ridge + np.mean(g[:3], 0)), 0.5 * (ridge + np.mean(g[3:], 0)), iv, sel, liq)
        g1 = RB._cmp(g[0], g[3], iv, sel, liq)["median_spearman"]
        g3 = RB._cmp(np.mean(g[:3], 0), np.mean(g[3:], 0), iv, sel, liq)["median_spearman"]
        sb = lambda r, k: k * r / (1 + (k - 1) * r)                    # noqa: E731
        out[lr] = {"single_seed_vs_single_seed_full": single, "bag3_vs_bag3_full": bag3, "gbt_member_single": g1, "gbt_member_bag3": g3,
                   "gbt_member_bag3_spearman_brown_from_single": sb(g1, 3), "gbt_member_bag5_projected": sb(g1, 5)}
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (RB.OUT / "posthoc-bag-stability.json").write_text(json.dumps(out, indent=1, default=float))
    return out


def aseed() -> dict:
    import agg_all_signals_a1 as A
    import exp_20261209 as EX
    import liquid250_benchmark_20261125 as L
    import robust_20261209 as RB
    from app.data.universe import load_universe
    from app.forecast import costs as CO
    meta = RB.meta_frozen()
    pdir = RB.OUT / "posthoc-preds"
    pdir.mkdir(parents=True, exist_ok=True)
    need = [s_ for s_ in (1, 2) if not (pdir / f"STACK_seed{s_}_A.npz").exists()]
    if need:
        X, names, fam = RB.scenario("A", meta)
        Z, _ = A.design(X, meta, fam, names, list(fam))
        for s_ in need:
            t0 = dt.datetime.now()
            pr, pg, *_ = RB.loop("STACK", Z, meta, {"random_state": s_})
            np.savez_compressed(pdir / f"STACK_seed{s_}_A.npz", ridge=pr, gbt=pg)
            print(dt.datetime.now().strftime("%H:%M:%S"), "fit STACK seed", s_, "A minutes", round((dt.datetime.now() - t0).total_seconds() / 60, 1), flush=True)

    def load(lr, s_, scen):
        f = RB.OUT / "preds" / f"{lr}_GBT_ES{s_}_{scen}.npz"
        f = f if f.exists() else pdir / f"{lr}_seed{s_}_{scen}.npz"
        if not f.exists():
            return None
        z = np.load(f)
        return z["ridge"], z["gbt"]
    preds = {}
    for lr in ("STACK", "C"):
        for scen in ("A", "B", "Bfix3", "B2"):
            R = [load(lr, s_, scen) for s_ in range(3)]
            if any(r is None for r in R):
                continue
            for s_, r in enumerate(R):
                preds[f"{lr}_{scen}_seed{s_}"] = 0.5 * (r[0] + r[1])
            preds[f"{lr}_{scen}_bag3"] = 0.5 * (R[0][0] + np.mean([r[1] for r in R], 0))
    # labelled metrics with the experiment's code on frozen rows (A1 order = frozen ids)
    m = EX.population_rows()
    m = m[m.in_A].reset_index(drop=True)
    im = pd.read_csv(EX.CON / "identity_map.csv.gz")
    m = m.merge(im, on=["origin", "a"], how="left", validate="many_to_one")
    a1 = meta[["origin", "a"]].rename(columns={"a": "a_frozen"}).copy()
    for k, v in preds.items():
        a1[k] = v
    m = m.merge(a1, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    secmap = {u.ticker[:-3] if u.ticker.endswith(".NS") else u.ticker: u.sector for u in load_universe()}
    m["sector"] = m.ticker.astype(str).str.split("#").str[0].map(secmap).fillna("Unknown")
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    origins = sorted(o for o in m.origin.unique() if o in set(L.exposed()))
    D, _, _ = EX._core(m, {k: ("in_A", {"M": k}) for k in preds}, origins, rt)
    g = lambda k: D[f"{k}:M"]                                                               # noqa: E731
    out = {"grade": "POST_HOC (after review Q3); label-aware; changes no decision", "available": sorted(preds),
           "means": {k: {"ic": float(np.nanmean(g(k)["ic_own"])), "net_pp": float(np.nanmean(g(k)["net"]))} for k in preds}, "contrasts": {}}
    for lr in ("STACK", "C"):
        for s1, s2 in (("A", "B"), ("A", "Bfix3"), ("A", "B2"), ("B", "B2")):
            k1, k2 = f"{lr}_{s1}_bag3", f"{lr}_{s2}_bag3"
            if k1 in preds and k2 in preds:
                out["contrasts"][f"{k2} - {k1}"] = {"ic": EX._stat(g(k2)["ic_own"] - g(k1)["ic_own"]), "net_pp": EX._stat(g(k2)["net"] - g(k1)["net"])}
        if f"{lr}_A_seed0" in preds:
            for s_ in (1, 2):
                if f"{lr}_A_seed{s_}" in preds:
                    out["contrasts"][f"{lr}_A_seed{s_} - {lr}_A_seed0"] = {"ic": EX._stat(g(f"{lr}_A_seed{s_}")["ic_own"] - g(f"{lr}_A_seed0")["ic_own"]),
                                                                             "net_pp": EX._stat(g(f"{lr}_A_seed{s_}")["net"] - g(f"{lr}_A_seed0")["net"])}
    # prediction-to-prediction: data-perturbation stability, single seed vs bag (B vs Bfix3)
    iv = meta["i"].to_numpy()
    sel = meta.origin.isin(set(L.exposed())).to_numpy()
    d = np.load(RB.WORK["A"] / "features.npz", allow_pickle=True)
    liq = d["X"][:, list(d["names"]).index("log_traded_value")]
    out["data_stability_B_vs_Bfix3"] = {}
    for lr in ("STACK", "C"):
        if f"{lr}_Bfix3_bag3" in preds:
            out["data_stability_B_vs_Bfix3"][lr] = {"single_seed0": RB._cmp(preds[f"{lr}_B_seed0"], preds[f"{lr}_Bfix3_seed0"], iv, sel, liq),
                                                    "bag3": RB._cmp(preds[f"{lr}_B_bag3"], preds[f"{lr}_Bfix3_bag3"], iv, sel, liq)}
    out["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (EX.OUT / "posthoc-aseed.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    print(json.dumps({"run": run, "bagfit": bagfit, "bagreport": bagreport, "aseed": aseed}[sys.argv[1]](), indent=1, default=float)[:20000])
