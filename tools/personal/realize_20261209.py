#!/usr/bin/env python3
"""REALIZE_20261209: where does the learned rankings' information go between RankIC and executable top-20 return? (economic signal realisation
directive, owner, Wed 9 Dec 2026, evening). Research only, POST_HOC on the 407 exposed origins: nothing here is registered, promoted or served,
no registered tool imports this file, and no journal, pinned file, protected reserve or prospective outcome is read or written.

Inputs are the saved artefacts of COMPLETE_POLICY_20261209 (protocol d315c838..., amendment ce97e73f..., results 529d2fea...) and the robustness
diagnostic's saved fits; they are joined exactly as exp_20261209.score() joins them (imported, never edited: exp_20261209.py is hash-pinned by its
own protocol). No model is fitted by the stages below.

Stages (each writes REZ/<stage>.json; REZ = RES/realize-20261209):
  reproduce   the evaluator re-run through exp_20261209._core (must equal results.json), then an INDEPENDENT re-implementation of top-20 / payoff /
              turnover / net (different code path) that must agree to 1e-9; inventory of the evaluator's conventions.
  accounting  alternative missing-payoff treatments for unlabelled picks; three turnover conventions (lag-1 = the evaluator's; lag-4 = the cost of
              a four-sleeve chronological book, each weekly origin's top-20 held 20 sessions and replacing the sleeve opened four origins earlier;
              full = every origin an independent round trip) under the three predeclared cost scenarios of costs.py.
  turnover    OUTCOME-BLIND: sources of chronological turnover (persistence, rank migration, boundary replacements, refit boundaries, the previous vs
              new model on the same origin, eligibility exits, members, seeds and the seed bag). No label is read.
  ranking     rank-bucket payoffs, quintile decomposition of RankIC, top-20 vs boundary, liquidity split, gross-to-net attribution with the
              accounting identity, break-even costs.
  increment   incremental information beyond 12-1 momentum: per-origin partial rank correlation and Fama-MacBeth slopes on ranks of
              (model, momentum, liquidity), and the model's IC inside momentum quintiles.
  gate        the feasibility and decision-value gate (written before any replacement-value or policy statistic exists).
  replacement post-gate diagnostic only: realised H20 value of the names a policy enters minus the names it leaves at the same origin.

    realize_20261209.py reproduce | accounting | turnover | ranking | increment | gate | replacement"""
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
CON = RES / "continuation-20261209"
REZ = RES / "realize-20261209"
SEED = 20261209
TOPN = 20
SLEEVES = 4          # H20 = 20 regular sessions = 4 weekly origins


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def stat(x, seed=SEED):
    from app.forecast import inference as INF
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 30:
        return {"mean": float(x.mean()) if len(x) else None, "n": int(len(x)), "ci95": None}
    lo, hi = INF.block_ci_mean(x, 0.95, 26, 4000, seed=seed)
    return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)], "n": int(len(x))}


# ---------------------------------------------------------------------------------------------------------------------------------- the frame
def load_frame() -> tuple[pd.DataFrame, dict]:
    """exp_20261209.score()'s join, step for step, plus the A seed replicates and the A members (frozen-id order of agg-all-signals-a1)."""
    import exp_20261209 as EX
    import liquid250_benchmark_20261125 as L
    from app.data.universe import load_universe
    a = EX._verify()                                         # protocol, amendment, inputs and code hashes (raises if anything moved)
    P = pd.read_csv(EX.OUT / "predictions.csv.gz")
    rec = json.loads((EX.OUT / "fit_receipt.json").read_text())
    assert sha(P.to_csv(index=False).encode()) == rec["predictions_content_sha256"]
    m = EX.population_rows().merge(P, on=["origin", "a"], how="left")
    im = pd.read_csv(CON / "identity_map.csv.gz")
    m = m.merge(im, on=["origin", "a"], how="left", validate="many_to_one")
    r2 = pd.read_csv(EX.REL9 / "requal-20261209-r2" / "predictions.csv.gz")[["origin", "a_frozen", "STACK_A", "C_A", "PRICE_RIDGE_A", "MOM12_1_A"]]
    m = m.merge(r2, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    a1 = pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin", "a"]).rename(columns={"a": "a_frozen"})
    z0 = np.load(CON / "robust" / "preds" / "STACK_GBT_ES0_A.npz")
    z1 = np.load(CON / "robust" / "posthoc-preds" / "STACK_seed1_A.npz")
    z2 = np.load(CON / "robust" / "posthoc-preds" / "STACK_seed2_A.npz")
    assert np.array_equal(z0["ridge"], z1["ridge"], equal_nan=True) and np.array_equal(z0["ridge"], z2["ridge"], equal_nan=True), "ridge member differs across seeds"
    a1["STACK_A_ridge"] = z0["ridge"]
    a1["STACK_A_gbt"] = z0["gbt"]
    a1["STACK_A_prev"] = 0.5 * (z0["prev_ridge"] + z0["prev_gbt"])
    a1["STACK_A_s0"] = 0.5 * (z0["ridge"] + z0["gbt"])
    a1["STACK_A_s1"] = 0.5 * (z0["ridge"] + z1["gbt"])
    a1["STACK_A_s2"] = 0.5 * (z0["ridge"] + z2["gbt"])
    a1["STACK_A_bag3"] = 0.5 * (z0["ridge"] + (z0["gbt"] + z1["gbt"] + z2["gbt"]) / 3.0)
    m = m.merge(a1, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    secmap = {u.ticker[:-3] if u.ticker.endswith(".NS") else u.ticker: u.sector for u in load_universe()}
    m["sector"] = m.ticker.astype(str).str.split("#").str[0].map(secmap).fillna("Unknown")
    exp = set(L.exposed())
    m = m[m.origin.isin(exp)].reset_index(drop=True)
    return m, a


POLICIES = {  # name -> (population column, prediction column)
    "A:STACK": ("in_A", "STACK_A"), "A:C": ("in_A", "C_A"), "A:MOM12_1": ("in_A", "MOM12_1_A"), "A:PRICE_RIDGE": ("in_A", "PRICE_RIDGE_A"),
    "A:STACK_ridge": ("in_A", "STACK_A_ridge"), "A:STACK_gbt": ("in_A", "STACK_A_gbt"),
    "A:STACK_s1": ("in_A", "STACK_A_s1"), "A:STACK_s2": ("in_A", "STACK_A_s2"), "A:STACK_bag3": ("in_A", "STACK_A_bag3"),
    "B2s:STACK": ("in_B2", "STACK_B2s"), "B2s:C": ("in_B2", "C_B2s"), "B2:MOM12_1": ("in_B2", "MOM12_1_B2"),
}
PRIMARY = ["A:STACK", "A:C", "A:MOM12_1", "B2s:STACK", "B2s:C", "B2:MOM12_1"]


def by_origin(m: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    out = []
    for o, g in m.groupby("origin", sort=True):
        if np.isfinite(g.y.to_numpy()).sum() >= 40:          # the evaluator's scored-origin rule
            out.append((o, g))
    return out


def picks(g: pd.DataFrame, pop: str, col: str, n: int = TOPN) -> np.ndarray:
    """positional indices (into g) of the n highest predictions among the policy's issued rows; ties broken by row order (mergesort), as _core."""
    f = g[col].to_numpy()
    ok = g[pop].to_numpy() & np.isfinite(f)
    idx = np.where(ok)[0]
    return idx[np.argsort(-f[idx], kind="mergesort")[:n]]


def ranks_desc(g: pd.DataFrame, pop: str, col: str) -> dict:
    """identity -> 1-based rank among the policy's issued rows (descending prediction, mergesort ties)."""
    f = g[col].to_numpy()
    ok = g[pop].to_numpy() & np.isfinite(f)
    idx = np.where(ok)[0]
    order = idx[np.argsort(-f[idx], kind="mergesort")]
    ids = g.a.to_numpy()
    return {ids[j]: r + 1 for r, j in enumerate(order)}


def sets_by_origin(G, pol) -> list[set]:
    pop, col = POLICIES[pol]
    return [set(g.a.to_numpy()[picks(g, pop, col)].tolist()) for _, g in G]


def turnover_lag(S: list[set], lag: int) -> np.ndarray:
    """1 - overlap / TOPN against the selection `lag` scored origins earlier; 1.0 when no earlier selection exists (initial purchase)."""
    return np.array([1.0 if i < lag else 1.0 - len(S[i] & S[i - lag]) / TOPN for i in range(len(S))])


def costs_pp() -> dict:
    from app.forecast import costs as CO
    return {k: CO.round_trip_pct(CO.SCENARIOS[k], 500000.0) for k in ("OPTIMISTIC", "BASE", "CONSERVATIVE")}


def payoff_table(G, pol, missing="UMEAN") -> dict:
    """per origin: gross excess of the equal-weight top-20 against the universe mean; unlabelled picks per the missing-payoff rule."""
    pop, col = POLICIES[pol]
    gross, unlab = [], []
    for _, g in G:
        y = g.y.to_numpy()
        lab = np.isfinite(y)
        um = float(y[lab].mean())
        t = picks(g, pop, col)
        yt = y[t]
        miss = ~np.isfinite(yt)
        unlab.append(int(miss.sum()))
        if missing == "UMEAN":
            pay = np.where(miss, um, yt)
        elif missing == "TOTAL_LOSS":
            pay = np.where(miss, -100.0, yt)
        elif missing == "ORIGIN_MIN":
            pay = np.where(miss, float(y[lab].min()), yt)
        elif missing == "ORIGIN_P10":
            pay = np.where(miss, float(np.quantile(y[lab], 0.10)), yt)
        elif missing == "DROP":
            pay = yt[~miss] if (~miss).any() else np.array([um])
        else:
            raise ValueError(missing)
        gross.append(float(pay.mean() - um))
    return {"gross": np.array(gross), "unlab": np.array(unlab)}


def save(name: str, obj: dict) -> dict:
    REZ.mkdir(parents=True, exist_ok=True)
    obj = {"stage": name, "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "code_sha256": sha(Path(__file__).read_bytes()), **obj}
    p = REZ / f"{name}.json"
    p.write_text(json.dumps(obj, indent=1, default=float))
    log("wrote", p.name, sha(p.read_bytes())[:12])
    return obj


# ---------------------------------------------------------------------------------------------------------------------------------- stages
def reproduce() -> dict:
    import exp_20261209 as EX
    from app.forecast import costs as CO
    m, a = load_frame()
    G = by_origin(m)
    res = json.loads((EX.OUT / "results.json").read_text())
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    assert abs(rt - res["round_trip_cost_pp"]) < 1e-12
    # (1) the evaluator itself, on the experiment's own frame (all origins of the frame are exposed already)
    pol = {"P_A": ("in_A", {"STACK": "STACK_A", "C": "C_A", "PRICE_RIDGE": "PRICE_RIDGE_A", "MOM12_1": "MOM12_1_A"}),
           "P_B2s": ("in_B2", {"STACK": "STACK_B2s", "C": "C_B2s"}), "P_B2": ("in_B2", {"MOM12_1": "MOM12_1_B2"})}
    D, _, pool = EX._core(m, pol, sorted(m.origin.unique()), rt)
    chk = {}
    for k, v in D.items():
        for f in ("gross", "turn", "net", "net_full", "ic_own"):
            mine, theirs = float(np.nanmean(v[f])), res["policies"][k][f]["mean"]
            chk[f"{k}:{f}"] = {"rerun": mine, "results_json": theirs, "abs_diff": abs(mine - theirs)}
    assert max(c["abs_diff"] for c in chk.values()) < 1e-12, "evaluator re-run differs from results.json"
    # (2) independent re-implementation (picks / sets / turnover written here, payoffs by payoff_table)
    ind = {}
    for pn, mn in (("P_A", "STACK"), ("P_A", "C"), ("P_A", "MOM12_1"), ("P_B2s", "STACK"), ("P_B2s", "C"), ("P_B2", "MOM12_1")):
        key = {"P_A": "A", "P_B2s": "B2s", "P_B2": "B2"}[pn] + ":" + mn
        pt = payoff_table(G, key)
        tl = turnover_lag(sets_by_origin(G, key), 1)
        net = pt["gross"] - rt * tl
        d = D[f"{pn}:{mn}"]
        ind[key] = {"max_abs_diff_gross": float(np.max(np.abs(pt["gross"] - d["gross"]))), "max_abs_diff_turn": float(np.max(np.abs(tl - d["turn"]))),
                    "max_abs_diff_net": float(np.max(np.abs(net - d["net"]))), "gross": float(pt["gross"].mean()), "turn": float(tl.mean()), "net": float(net.mean())}
        assert max(ind[key][f] for f in ("max_abs_diff_gross", "max_abs_diff_turn", "max_abs_diff_net")) < 1e-9, key
    conv = {
        "estimand": "mean over 407 exposed weekly origins of an independent origin-level portfolio: equal-weight top-20 held from the next regular open "
                    "to the 20th regular close (labels are log(close t+20 / open t+1), reported as expm1 x 100), minus the equal-weight mean label of "
                    "every labelled universe row at that origin (frozen issuance AND B2-issued rows)",
        "overlap": "consecutive weekly origins overlap by about 15 of 20 sessions; each origin is a separate hypothetical portfolio, NOT a continuously "
                   "invested account; the block bootstrap (block 26 origins) is the only allowance for the overlap",
        "turnover": "1 - |picks_t intersect picks_(t-1)| / 20 against the previous SCORED origin (weekly lag); 1.0 at the first origin (initial purchase)",
        "cost": f"round trip {rt:.4f} pp (costs.py BASE, Rs 5 lakh per position, 2026-11-18 tariff, slippage 0.10% per side assumed) x turnover; one "
                "round trip charged at each purchase covers the later sale, so the final liquidation is not charged twice and not omitted",
        "net_full": "gross - one full round trip (every origin an independent round trip)",
        "inconsistency": "the lag-1 convention charges the turnover of a WEEKLY rebalance while crediting a 20-SESSION holding return; the coherent "
                         "chronological implementation of overlapping H20 portfolios is four sleeves, each replacing the sleeve opened four origins "
                         "earlier, whose cost is the LAG-4 turnover (stage accounting)",
        "weights": "equal weight at entry, buy and hold; no weight drift rebalancing is charged (drift within a 20-session hold is in the label)",
        "population_changes": "the top-20 is drawn from the policy's own issued rows at each origin; a name that leaves the population is simply "
                              "not selected (its exit is counted as turnover)",
        "insufficient_names": "an origin with fewer than 40 labelled universe rows is skipped (none of the 407 exposed origins is)",
        "missing_payoff": "a selected row without a label earns the universe mean (zero excess) and is counted, never replaced: a NEUTRAL "
                          "IMPUTATION, not an observed payoff (stage accounting tests alternatives)",
        "unresolved_labels": "a pick whose label is missing (labels-v2 UNRESOLVED or unscored on frozen rows; L2 status other than SCORED on B2_ONLY rows) is an unlabelled pick",
    }
    return save("reproduce", {"protocol": a["sha256"], "amendment_1": a.get("amendment_1_sha256"), "origins": len(G),
                              "evaluator_rerun_vs_results_json": chk, "independent_reimplementation": ind, "conventions": conv})


def accounting() -> dict:
    m, _ = load_frame()
    G = by_origin(m)
    C = costs_pp()
    out = {"round_trip_pp": C, "missing_payoff": {}, "turnover_conventions": {}, "vs_momentum": {}}
    for pol in PRIMARY:
        alt = {}
        for rule in ("UMEAN", "TOTAL_LOSS", "ORIGIN_MIN", "ORIGIN_P10", "DROP"):
            pt = payoff_table(G, pol, rule)
            alt[rule] = float(pt["gross"].mean())
        pt = payoff_table(G, pol, "UMEAN")
        alt["unlabelled_picks_total"] = int(pt["unlab"].sum())
        alt["origins_with_unlabelled_pick"] = int((pt["unlab"] > 0).sum())
        out["missing_payoff"][pol] = alt
        S = sets_by_origin(G, pol)
        conv = {}
        for nm, tl in (("lag1", turnover_lag(S, 1)), ("lag4_sleeve", turnover_lag(S, SLEEVES)), ("full", np.ones(len(S)))):
            conv[nm] = {"turnover_mean": float(tl.mean()), "turnover_mean_after_warmup": float(tl[SLEEVES:].mean()),
                        "net": {k: float((pt["gross"] - c * tl).mean()) for k, c in C.items()}}
        conv["gross"] = float(pt["gross"].mean())
        out["turnover_conventions"][pol] = conv
    # paired learned - momentum under each convention, BASE and CONSERVATIVE; worst-case missing payoff on the learned side only
    for pop, mom, models in (("A", "A:MOM12_1", ("A:STACK", "A:C")), ("B2", "B2:MOM12_1", ("B2s:STACK", "B2s:C"))):
        pm = payoff_table(G, mom)["gross"]
        Sm = sets_by_origin(G, mom)
        for pol in models:
            pl = payoff_table(G, pol)["gross"]
            plw = payoff_table(G, pol, "TOTAL_LOSS")["gross"]
            Sl = sets_by_origin(G, pol)
            r = {"gross": stat(pl - pm)}
            for nm, lag in (("lag1", 1), ("lag4_sleeve", SLEEVES)):
                tl, tm = turnover_lag(Sl, lag), turnover_lag(Sm, lag)
                for k in ("BASE", "CONSERVATIVE"):
                    r[f"net_{nm}_{k}"] = stat((pl - C[k] * tl) - (pm - C[k] * tm))
                r[f"net_{nm}_BASE_learned_unlabelled_total_loss"] = stat((plw - C["BASE"] * tl) - (pm - C["BASE"] * tm))
            r["net_full_BASE"] = stat(pl - pm)                # equal full round trips cancel
            out["vs_momentum"][pol] = r
    return save("accounting", out)


def turnover() -> dict:
    """outcome-blind: no label column is read here (assertion: the frame's y is dropped before any computation)."""
    import agg_all_signals_a1 as A
    m, _ = load_frame()
    G0 = by_origin(m)                                       # the scored-origin list uses label COUNTS only (>= 40 labelled rows)
    G = [(o, g.drop(columns=[c for c in g.columns if c in ("y", "y_l2all", "y_L2", "v2")])) for o, g in G0]
    assert all("y" not in g.columns for _, g in G)
    origins = [o for o, _ in G]
    nblk = np.array([n % A.REFIT == 0 for n in range(len(origins))])       # exposed origins enumerate the same way as the refit loop
    out = {"refit_every": A.REFIT, "refit_origins": int(nblk.sum()), "policies": {}}
    for pol in ["A:STACK", "A:C", "A:MOM12_1", "A:PRICE_RIDGE", "A:STACK_ridge", "A:STACK_gbt", "A:STACK_s1", "A:STACK_s2", "A:STACK_bag3",
                "B2s:STACK", "B2s:C", "B2:MOM12_1"]:
        pop, col = POLICIES[pol]
        S = sets_by_origin(G, pol)
        t1 = turnover_lag(S, 1)
        mig = {"1-20": 0, "21-40": 0, "41-80": 0, "81+": 0, "not_issued": 0}
        elig_exit, exits, boundary_entries, entries = 0, 0, 0, 0
        entry_rank_prev = []
        runs, cur = [], {}
        for i in range(1, len(G)):
            g = G[i][1]
            rk = ranks_desc(g, pop, col)
            rk_prev = ranks_desc(G[i - 1][1], pop, col)
            for a_ in S[i - 1]:
                r = rk.get(a_)
                if r is None:
                    mig["not_issued"] += 1
                elif r <= 20:
                    mig["1-20"] += 1
                elif r <= 40:
                    mig["21-40"] += 1
                elif r <= 80:
                    mig["41-80"] += 1
                else:
                    mig["81+"] += 1
            for a_ in S[i - 1] - S[i]:
                exits += 1
                if a_ not in rk:
                    elig_exit += 1
            for a_ in S[i] - S[i - 1]:
                entries += 1
                rp = rk_prev.get(a_)
                entry_rank_prev.append(rp if rp is not None else -1)
                if rp is not None and rp <= 40:
                    boundary_entries += 1
        for i in range(len(G)):                              # holding spells (consecutive origins in the top-20)
            nxt = {}
            for a_ in S[i]:
                nxt[a_] = cur.get(a_, 0) + 1
            for a_, L_ in cur.items():
                if a_ not in S[i]:
                    runs.append(L_)
            cur = nxt
        runs.extend(cur.values())
        tot = sum(mig.values())
        erp = np.array(entry_rank_prev)
        d = {"turnover_lag1": float(t1.mean()), "turnover_lag4": float(turnover_lag(S, SLEEVES)[SLEEVES:].mean()),
             "turnover_lag1_at_refit_origins": float(t1[nblk][1:].mean()), "turnover_lag1_within_block": float(t1[~nblk].mean()),
             "next_origin_rank_of_held_picks": {k: v / tot for k, v in mig.items()},
             "exits_per_origin": exits / (len(G) - 1), "exits_not_issued_share": elig_exit / max(1, exits),
             "entries_from_prev_rank_21_40_share": boundary_entries / max(1, entries),
             "entries_prev_rank_median": float(np.median(erp[erp > 0])) if (erp > 0).any() else None,
             "entries_new_to_population_share": float((erp == -1).mean()),
             "holding_spell_origins_mean": float(np.mean(runs)), "holding_spell_origins_median": float(np.median(runs)),
             "turnover_lag1_by_origin": stat(t1)}
        out["policies"][pol] = d
    # refit-induced replacement: on each refit origin (except the first), the previous model's top-20 vs the new model's top-20 at the SAME origin
    for pol, prevcol in (("A:STACK", "STACK_A_prev"),):
        pop, col = POLICIES[pol]
        ov = []
        for i, (o, g) in enumerate(G):
            if nblk[i] and i > 0:
                s_new = set(g.a.to_numpy()[picks(g, pop, col)].tolist())
                s_old = set(g.a.to_numpy()[picks(g, pop, prevcol)].tolist())
                ov.append(len(s_new & s_old) / TOPN)
        out["policies"][pol]["refit_same_origin_top20_overlap_prev_vs_new_model"] = {"mean": float(np.mean(ov)), "min": float(np.min(ov)), "n": len(ov)}
    # same-origin seed dispersion of the top-20 (A STACK, seeds 0-2) and of the bag
    so = []
    for _, g in G:
        s = [set(g.a.to_numpy()[picks(g, "in_A", c)].tolist()) for c in ("STACK_A_s0", "STACK_A_s1", "STACK_A_s2")]
        so.append([len(s[0] & s[1]) / TOPN, len(s[0] & s[2]) / TOPN, len(s[1] & s[2]) / TOPN])
    so = np.array(so)
    out["same_origin_seed_top20_overlap_A_STACK"] = {"mean_pairwise": float(so.mean()), "p10_origin": float(np.quantile(so.mean(1), 0.1)),
                                                     "note": "same-origin seed agreement is NOT chronological turnover; reported separately"}
    # decomposition of A:STACK weekly exits: seed-attributable share = 1 - same-origin overlap, compared with chronological exits
    st = out["policies"]["A:STACK"]
    out["decomposition_A_STACK_weekly_exits_per_origin"] = {
        "total": st["exits_per_origin"],
        "eligibility_exits": st["exits_per_origin"] * st["exits_not_issued_share"],
        "refit_origins_excess_turnover_pp_of_20": (st["turnover_lag1_at_refit_origins"] - st["turnover_lag1_within_block"]) * TOPN,
        "refit_origins_share": float(nblk.mean()),
        "source_vintage": "0 by construction: every historical prediction was computed from ONE data vintage (no revision between consecutive origins)",
        "within_block_turnover_same_model_new_features": st["turnover_lag1_within_block"] * TOPN,
        "bagged_within_block_turnover": out["policies"]["A:STACK_bag3"]["turnover_lag1_within_block"] * TOPN,
        "ridge_member_within_block_turnover": out["policies"]["A:STACK_ridge"]["turnover_lag1_within_block"] * TOPN,
        "momentum_within_block_turnover": out["policies"]["A:MOM12_1"]["turnover_lag1_within_block"] * TOPN,
    }
    return save("turnover", out)


def ranking() -> dict:
    from scipy.stats import rankdata
    m, _ = load_frame()
    G = by_origin(m)
    C = costs_pp()
    rt = C["BASE"]
    buckets = [("1-20", 0, 20), ("21-40", 20, 40), ("41-60", 40, 60), ("61-100", 60, 100), ("101-150", 100, 150)]
    out = {"buckets": {}, "ic_quintile_contribution": {}, "liquidity": {}, "attribution": {}, "top20_composition": {}}
    for pol in ["A:STACK", "A:C", "A:MOM12_1", "A:PRICE_RIDGE", "A:STACK_ridge", "A:STACK_gbt", "A:STACK_bag3", "B2s:STACK", "B2s:C", "B2:MOM12_1"]:
        pop, col = POLICIES[pol]
        B = {b[0]: [] for b in buckets} | {"151-to-bottom21": [], "bottom-20": []}
        qc = [[] for _ in range(5)]
        ic, ic_liq, ic_ill, g_liq, g_ill, liqpct, mom_pct = [], [], [], [], [], [], []
        for _, g in G:
            y = g.y.to_numpy()
            lab = np.isfinite(y)
            um = float(y[lab].mean())
            f = g[col].to_numpy()
            ok = g[pop].to_numpy() & np.isfinite(f)
            idx = np.where(ok)[0]
            order = idx[np.argsort(-f[idx], kind="mergesort")]
            pay = np.where(np.isfinite(y[order]), y[order], um) - um
            n = len(order)
            for nm, lo, hi in buckets:
                B[nm].append(float(pay[lo:hi].mean()))
            B["151-to-bottom21"].append(float(pay[150:n - 20].mean()) if n > 170 else np.nan)
            B["bottom-20"].append(float(pay[n - 20:].mean()))
            both = ok & lab
            rf = rankdata(f[both])
            ry = rankdata(y[both])
            rf, ry = rf - rf.mean(), ry - ry.mean()
            den = np.sqrt((rf ** 2).sum() * (ry ** 2).sum())
            ic.append(float((rf * ry).sum() / den))
            qs = np.floor((rankdata(f[both]) - 1) / both.sum() * 5).astype(int)  # 0 = lowest predicted quintile
            for q in range(5):
                qc[q].append(float((rf[qs == q] * ry[qs == q]).sum() / den))
            liq = g.liquidity_pct_in_roster.to_numpy()
            for half, store in ((liq >= 0.5, ic_liq), (liq < 0.5, ic_ill)):
                h = both & half
                store.append(float(pd.Series(f[h]).corr(pd.Series(y[h]), method="spearman")) if h.sum() > 20 else np.nan)
            t = order[:TOPN]
            pt = np.where(np.isfinite(y[t]), y[t], um) - um
            il = liq[t] < 0.5
            g_ill.append(float(pt[il].sum() / TOPN))
            g_liq.append(float(pt[~il].sum() / TOPN))
            liqpct.append(float(np.nanmean(liq[t])))
            mm = g.MOM12_1_A.to_numpy() if pop == "in_A" else g.MOM12_1_B2.to_numpy()
            okm = g[pop].to_numpy() & np.isfinite(mm)
            r_m = pd.Series(np.where(okm, mm, np.nan)).rank(pct=True).to_numpy()
            mom_pct.append(float(np.nanmean(r_m[t])))
        out["buckets"][pol] = {k: stat(v) for k, v in B.items()}
        out["buckets"][pol]["top20_minus_21_40"] = stat(np.array(B["1-20"]) - np.array(B["21-40"]))
        out["buckets"][pol]["top20_minus_bottom20"] = stat(np.array(B["1-20"]) - np.array(B["bottom-20"]))
        out["buckets"][pol]["bottom20_vs_universe"] = stat(B["bottom-20"])
        out["ic_quintile_contribution"][pol] = {"ic": stat(ic)} | {f"Q{q + 1}{' (lowest predicted)' if q == 0 else ' (highest predicted)' if q == 4 else ''}": stat(qc[q]) for q in range(5)}
        out["liquidity"][pol] = {"ic_liquid_half": stat(ic_liq), "ic_illiquid_half": stat(ic_ill), "top20_gross_from_liquid_picks": stat(g_liq),
                                 "top20_gross_from_illiquid_picks": stat(g_ill), "top20_mean_liquidity_pct": float(np.mean(liqpct))}
        out["top20_composition"][pol] = {"mean_momentum_percentile_of_picks": float(np.mean(mom_pct))}
    # gross-to-net attribution vs momentum (same population), lag-1 (the evaluator) and lag-4 (sleeves); identity checked to 1e-12
    for pop, mom, models in (("A", "A:MOM12_1", ("A:STACK", "A:C", "A:STACK_bag3")), ("B2", "B2:MOM12_1", ("B2s:STACK", "B2s:C"))):
        pm = payoff_table(G, mom)["gross"]
        Sm = sets_by_origin(G, mom)
        for pol in models:
            pl = payoff_table(G, pol)["gross"]
            Sl = sets_by_origin(G, pol)
            r = {}
            for nm, lag in (("lag1", 1), ("lag4_sleeve", SLEEVES)):
                tl, tm = turnover_lag(Sl, lag), turnover_lag(Sm, lag)
                dnet = (pl - rt * tl) - (pm - rt * tm)
                dgross = pl - pm
                dcost = rt * (tl - tm)
                assert np.max(np.abs(dnet - (dgross - dcost))) < 1e-12
                dg, dt_ = float(dgross.mean()), float((tl - tm).mean())
                r[nm] = {"delta_net": stat(dnet), "delta_gross": stat(dgross), "delta_cost_burden": stat(dcost), "delta_turnover": dt_,
                         "identity_max_abs_error": float(np.max(np.abs(dnet - (dgross - dcost)))),
                         "share_of_net_gap_from_gross": float(dg / dnet.mean()) if dnet.mean() != 0 else None,
                         "break_even_round_trip_pp": (dg / dt_) if (dg > 0 and dt_ > 0) else "NONE: the learned policy's gross top-20 is not above momentum's, so no non-negative cost reverses the ordering",
                         "learned_net_at_zero_cost_minus_momentum_net_BASE": float((pl - (pm - rt * tm)).mean())}
            out["attribution"][pol] = r
    return save("ranking", out)


def increment() -> dict:
    from scipy.stats import rankdata
    m, _ = load_frame()
    G = by_origin(m)
    out = {"partial_ic_given_momentum": {}, "partial_ic_given_momentum_liquidity": {}, "fama_macbeth": {}, "ic_within_momentum_quintile": {},
           "score_corr_with_momentum": {}}

    def z(v):
        r = rankdata(v)
        r = (r - r.mean()) / r.std()
        return r
    for pol in ("A:STACK", "A:C", "A:STACK_bag3", "A:PRICE_RIDGE", "B2s:STACK", "B2s:C"):
        pop, col = POLICIES[pol]
        momc = "MOM12_1_A" if pop == "in_A" else "MOM12_1_B2"
        pc, pcl, fm, sc = [], [], [], []
        wq = [[] for _ in range(5)]
        for _, g in G:
            f, y, mo, lq = (g[c].to_numpy() for c in (col, "y", momc, "liquidity_pct_in_roster"))
            ok = g[pop].to_numpy() & np.isfinite(f) & np.isfinite(y) & np.isfinite(mo) & np.isfinite(lq)
            if ok.sum() < 40:
                continue
            F, Y, M, Lq = z(f[ok]), z(y[ok]), z(mo[ok]), z(lq[ok])
            sc.append(float(np.corrcoef(F, M)[0, 1]))
            for Xc, store in ((np.c_[np.ones(ok.sum()), M], pc), (np.c_[np.ones(ok.sum()), M, Lq], pcl)):
                rf = F - Xc @ np.linalg.lstsq(Xc, F, rcond=None)[0]
                ry = Y - Xc @ np.linalg.lstsq(Xc, Y, rcond=None)[0]
                store.append(float(np.corrcoef(rf, ry)[0, 1]))
            Xf = np.c_[np.ones(ok.sum()), F, M, Lq]
            fm.append(np.linalg.lstsq(Xf, Y, rcond=None)[0][1:])
            qm = np.floor((rankdata(mo[ok]) - 1) / ok.sum() * 5).astype(int)
            for q in range(5):
                h = qm == q
                wq[q].append(float(pd.Series(f[ok][h]).corr(pd.Series(y[ok][h]), method="spearman")) if h.sum() > 10 else np.nan)
        fm = np.array(fm)
        out["partial_ic_given_momentum"][pol] = stat(pc)
        out["partial_ic_given_momentum_liquidity"][pol] = stat(pcl)
        out["fama_macbeth"][pol] = {"slope_model": stat(fm[:, 0]), "slope_momentum": stat(fm[:, 1]), "slope_liquidity": stat(fm[:, 2]),
                                    "units": "per-origin OLS of the standardised rank of the label on standardised ranks of (model, momentum, liquidity)"}
        out["ic_within_momentum_quintile"][pol] = {f"MQ{q + 1}{' (highest momentum)' if q == 4 else ''}": stat(wq[q]) for q in range(5)}
        out["score_corr_with_momentum"][pol] = stat(sc)
    # momentum's own IC on the same rows, for scale
    mc = []
    for _, g in G:
        y, mo = g.y.to_numpy(), g.MOM12_1_A.to_numpy()
        ok = g.in_A.to_numpy() & np.isfinite(y) & np.isfinite(mo)
        mc.append(float(pd.Series(mo[ok]).corr(pd.Series(y[ok]), method="spearman")))
    out["momentum_ic_A"] = stat(mc)
    return save("increment", out)


# ---------------------------------------------------------------------------------------------------------------------------------- the gate
SIGMA_XS = 9.38      # within-origin cross-sectional SD of H20 returns, liquid-250 (screen H, 26 Nov; a known planning constant, not re-estimated)
MARGIN_PP = 0.20     # COMPLETE_POLICY_20261209's useful margin; same estimand (per-origin top-20 net excess, independent-origin portfolios)
BAND = 40            # EXEC_BAND_v1's retention rank (the one already-tested band), reused, not tuned


def blom(r: np.ndarray, n: int) -> np.ndarray:
    """expected standard-normal score of descending rank r among n (Blom)."""
    from scipy.stats import norm
    return norm.ppf(1.0 - (np.asarray(r, float) - 0.375) / (n + 0.25))


def sim_band(G, pol) -> dict:
    """OUTCOME-BLIND four-sleeve chronological book (sleeve = origin index mod 4): ROLL_ALL takes the top-20 at every roll; BAND keeps a held name
    of the sleeve if it is still issued and ranked <= BAND at the roll, and fills the free slots with the best-ranked names the sleeve does not
    hold (EXEC_BAND_v1's rule, without its cash defect: every slot is filled). Returns per-origin sets and positional ranks; reads no label."""
    pop, col = POLICIES[pol]
    held = {s: set() for s in range(SLEEVES)}
    roll, band, rkmaps, ns = [], [], [], []
    for i, (_, g) in enumerate(G):
        rk = ranks_desc(g, pop, col)
        order = sorted(rk, key=rk.get)
        top = set(order[:TOPN])
        keep = {a_ for a_ in held[i % SLEEVES] if a_ in rk and rk[a_] <= BAND}
        new = set(keep)
        for a_ in order:
            if len(new) >= TOPN:
                break
            new.add(a_)
        held[i % SLEEVES] = new
        roll.append(top)
        band.append(new)
        rkmaps.append(rk)
        ns.append(len(rk))
    return {"roll": roll, "band": band, "ranks": rkmaps, "n": ns}


def gate() -> dict:
    """written BEFORE any replacement-value or policy-return statistic of a candidate exists. Expected effects use only scores, already-known
    aggregate ICs (ranking.json / increment.json / results.json) and SIGMA_XS; the planning SD of a paired contrast comes from an EXISTING known
    contrast (A STACK seed 0 vs seed 1: the seed-noise contrast of posthoc-aseed.json), scaled by the number of names that differ."""
    if (REZ / "replacement.json").exists():
        raise SystemExit("replacement diagnostic exists: the gate must precede it")
    m, _ = load_frame()
    G0 = by_origin(m)
    ranking_ = json.loads((REZ / "ranking.json").read_text())
    inc = json.loads((REZ / "increment.json").read_text())
    acc = json.loads((REZ / "accounting.json").read_text())
    C = costs_pp()
    rt = C["BASE"]
    # planning SD: existing paired contrast A:STACK seed 0 - seed 1 (net, lag-4), and its differing names per origin
    p0, p1 = payoff_table(G0, "A:STACK")["gross"], payoff_table(G0, "A:STACK_s1")["gross"]
    S0, S1 = sets_by_origin(G0, "A:STACK"), sets_by_origin(G0, "A:STACK_s1")
    dref = (p0 - rt * turnover_lag(S0, SLEEVES)) - (p1 - rt * turnover_lag(S1, SLEEVES))
    from app.forecast import inference as INF
    lo, hi = INF.block_ci_mean(dref, 0.95, 26, 4000, seed=SEED)
    d_ref = float(np.mean([TOPN - len(a & b) for a, b in zip(S0, S1)]))
    se_ref = (hi - lo) / 3.92
    G = [(o, g.drop(columns=[c for c in ("y", "y_l2all", "y_L2", "v2") if c in g.columns])) for o, g in G0]   # no label below
    out = {"planning_reference": {"contrast": "A:STACK seed 0 minus seed 1, net top-20 lag-4 (known, posthoc-aseed)", "names_differing_per_origin": d_ref,
                                  "sd_per_origin_pp": float(np.std(dref)), "block_se_pp": float(se_ref), "mde80_pp": float(2.8 * se_ref)},
           "sigma_xs_pp": SIGMA_XS, "margin_pp": MARGIN_PP, "round_trip_pp": C, "candidates": {}}

    def mde_for(d):
        return float(2.8 * se_ref * np.sqrt(max(d, 1e-9) / d_ref))
    # candidate T: turnover-aware retention band on the learned score (and the identical band on momentum, the generic-cost control)
    for pol in ("A:STACK", "A:C", "A:STACK_bag3", "A:MOM12_1"):
        ic = ranking_["ic_quintile_contribution"][pol]["ic"]["mean"]
        sb = sim_band(G, pol)
        t_roll = turnover_lag(sb["roll"], SLEEVES)
        t_band = np.array([1.0 if i < SLEEVES else 1.0 - len(sb["band"][i] & sb["band"][i - SLEEVES]) / TOPN for i in range(len(G))])
        diff, eg = [], []
        for i in range(len(G)):
            rk, n = sb["ranks"][i], sb["n"][i]
            out_ = sb["roll"][i] - sb["band"][i]
            in_ = sb["band"][i] - sb["roll"][i]
            diff.append(len(in_))
            eg.append(IC_GROSS(ic, [rk[a_] for a_ in in_], [rk[a_] for a_ in out_], n))
        diff, eg = np.array(diff), np.array(eg)
        saving = rt * (t_roll - t_band)
        out["candidates"].setdefault("T_retention_band", {})[pol] = {
            "ic_used": ic, "turnover_lag4_roll_all": float(t_roll[SLEEVES:].mean()), "turnover_lag4_band": float(t_band[SLEEVES:].mean()),
            "names_differing_per_origin": float(diff.mean()), "expected_cost_saving_pp": float(saving.mean()),
            "expected_gross_change_pp_normal_approx": float(eg.mean()), "expected_net_change_pp": float((saving + eg).mean()),
            "upper_bound_all_cost_removed_no_gross_loss_pp": float(rt * t_roll[SLEEVES:].mean()),
            "planning_mde80_pp": mde_for(float(diff.mean()))}
    # candidate V: veto of momentum's top-20 picks that the learned score places in its bottom quintile (gross-side mechanism; uses the learner's
    # incremental information beyond momentum, increment.json). Expected effect from the per-origin Fama-MacBeth slopes (rank units).
    for pol in ("A:STACK", "A:C"):
        fm = inc["fama_macbeth"][pol]
        bF, bM = fm["slope_model"]["mean"], fm["slope_momentum"]["mean"]
        pop, col = POLICIES[pol]
        dv, eg, tv, tm_ = [], [], [], []
        Sv, Sm = [], []
        for _, g in G:
            rm = ranks_desc(g, "in_A", "MOM12_1_A")
            rf = ranks_desc(g, pop, col)
            n = len(rm)
            order = sorted(rm, key=rm.get)
            nf = len(rf)
            vetoed = lambda a_: a_ in rf and rf[a_] > 0.8 * nf
            sel, out_v = [], []
            for a_ in order:
                if len(sel) >= TOPN:
                    break
                if vetoed(a_):
                    if rm[a_] <= TOPN:
                        out_v.append(a_)
                    continue
                sel.append(a_)
            top = order[:TOPN]
            ins = [a_ for a_ in sel if a_ not in top]
            dv.append(len(ins))
            zF = lambda a_: blom(np.array([rf.get(a_, (nf + 1) / 2)]), nf)[0]
            zM = lambda a_: blom(np.array([rm[a_]]), n)[0]
            eg.append(SIGMA_XS * (sum(bF * zF(a_) + bM * zM(a_) for a_ in ins) - sum(bF * zF(a_) + bM * zM(a_) for a_ in out_v)) / TOPN)
            Sv.append(set(sel))
            Sm.append(set(top))
        tv, tm_ = turnover_lag(Sv, SLEEVES), turnover_lag(Sm, SLEEVES)
        out["candidates"].setdefault("V_learned_veto_on_momentum", {})[pol] = {
            "slopes_used": {"model": bF, "momentum": bM}, "vetoed_per_origin": float(np.mean(dv)),
            "expected_gross_change_pp_rank_model": float(np.mean(eg)), "extra_cost_pp": float(rt * (tv - tm_)[SLEEVES:].mean()),
            "expected_net_change_pp": float(np.mean(eg) - rt * (tv - tm_)[SLEEVES:].mean()), "planning_mde80_pp": mde_for(float(np.mean(dv)))}
    # decision rule (fixed in this code before the numbers below were printed): GO for a candidate only if (a) its expected net change >= the
    # margin OR (its upper bound >= the margin AND expected >= half the margin), (b) its planning MDE80 <= max(expected, margin), and (c) it is
    # not equivalent to a mechanism already tested; at most ONE GO (the larger expected effect); otherwise STOP.
    tested = {"T_retention_band": "EXEC_BAND_v1 (22 Nov, registered): the identical rank-40 band on V1 and momentum, four sleeve chains; INCONCLUSIVE in "
                                  "all four families; for momentum the gross forgone consumed the saving. Not tested on STACK or C.",
              "V_learned_veto_on_momentum": "no identical test found; related: v12 T1 top-decile objective (INCONCLUSIVE), BR1 expert combinations "
                                            "(point MAE, futile), ENS_RANK_E1 (IC +0.004 n.s.), RANK_OBJ_A1 (NOT_SUPPORTED)"}
    dec = {}
    for cand, d in out["candidates"].items():
        for pol, v in d.items():
            if pol == "A:MOM12_1":
                continue
            e = v["expected_net_change_pp"]
            ub = v.get("upper_bound_all_cost_removed_no_gross_loss_pp", e)
            a_ok = e >= MARGIN_PP or (ub >= MARGIN_PP and e >= MARGIN_PP / 2)
            b_ok = v["planning_mde80_pp"] <= max(e, MARGIN_PP)
            c_ok = True          # neither mechanism has been tested on a learned score (prior_tests); the band's momentum result is context
            dec[f"{cand}:{pol}"] = {"expected_net_pp": e, "upper_bound_pp": ub, "mde80_pp": v["planning_mde80_pp"], "a_effect": a_ok, "b_power": b_ok,
                                    "c_not_already_tested_on_this_score": c_ok, "GO": bool(a_ok and b_ok and c_ok)}
    go = [k for k, v in dec.items() if v["GO"]]
    out["prior_tests"] = tested
    out["decision_by_candidate"] = dec
    out["decision"] = ("GO: " + max(go, key=lambda k: dec[k]["expected_net_pp"])) if go else "STOP"
    out["seed_bag_A_vs_B2_fill"] = {"decision": "SKIP", "reason": "no decision depends on it: (1) the registered methods stay on A by rule; (2) no "
                                    "learned policy, single seed or bagged, on A or B2, is above momentum's net top-20 (ranking.json attribution: even at zero "
                                    "cost the learned top-20 at best ties momentum's net); (3) C shows no representation effect (+0.0010 [-0.0051, +0.0068] "
                                    "common-row IC); (4) the 3-seed A-bag vs B-bag contrast already exists (-0.0028 IC, -0.15 pp net, posthoc-aseed.json). "
                                    "Filling the 5-seed cells would refine a contrast whose sign does not change any choice of research reference."}
    return save("gate", out)


def IC_GROSS(ic, ranks_in, ranks_out, n) -> float:
    """normal-approximation expected change of the top-20's mean excess (pp) when names at ranks_out are replaced by names at ranks_in."""
    return float(ic * SIGMA_XS * (blom(np.array(ranks_in), n).sum() - blom(np.array(ranks_out), n).sum()) / TOPN) if len(ranks_in) else 0.0


def replacement() -> dict:
    """POST-GATE, DESCRIPTIVE: the realised H20 excess of the names each policy ENTERS at a weekly origin minus the names it LEAVES (both measured
    from that origin), and, for the four-sleeve book, of the names a rank-40 band would have kept vs the entrants it would have skipped. Never used to
    choose, tune or score a policy (gate.json precedes it)."""
    assert (REZ / "gate.json").exists(), "gate first"
    gj = json.loads((REZ / "gate.json").read_text())
    assert gj["code_sha256"] == GATE_CODE_SHA256 and gj["decision"] == "STOP", "replacement is descriptive only, after the recorded STOP gate"
    m, _ = load_frame()
    G = by_origin(m)
    out = {"weekly_lag1": {}, "sleeve_band_kept_vs_skipped": {}, "extreme_winner_share": {}}
    for pol in ("A:STACK", "A:C", "A:STACK_bag3", "A:MOM12_1", "B2s:STACK", "B2s:C", "B2:MOM12_1"):
        pop, col = POLICIES[pol]
        S = sets_by_origin(G, pol)
        v, ew = [], []
        for i in range(len(G)):
            g = G[i][1]
            y = g.y.to_numpy()
            lab = np.isfinite(y)
            um = float(y[lab].mean())
            ymap = dict(zip(g.a.to_numpy(), np.where(lab, y, um) - um))
            top10 = np.quantile(y[lab], 0.9)
            t = picks(g, pop, col)
            ew.append(float(np.mean(np.where(np.isfinite(y[t]), y[t], -np.inf) >= top10)))
            if i == 0:
                continue
            ent, lev = S[i] - S[i - 1], S[i - 1] - S[i]
            lev = [a_ for a_ in lev if a_ in ymap]                  # a name that left the population has no payoff from this origin
            if ent and lev:
                v.append(float(np.mean([ymap[a_] for a_ in ent]) - np.mean([ymap[a_] for a_ in lev])))
        out["weekly_lag1"][pol] = {"entered_minus_left_pp": stat(v), "round_trip_pp": costs_pp()["BASE"],
                                   "note": "a replacement pays a round trip; its realised value is the entrant's excess minus the leaver's over the next H20"}
        out["extreme_winner_share"][pol] = {"share_of_top20_in_realised_top_decile": float(np.mean(ew)), "chance": 0.10}
        if pol.startswith("A:"):
            Gb = [(o, g) for o, g in G]
            sb = sim_band(Gb, pol)
            kv = []
            for i in range(len(G)):
                g = G[i][1]
                y = g.y.to_numpy()
                lab = np.isfinite(y)
                um = float(y[lab].mean())
                ymap = dict(zip(g.a.to_numpy(), np.where(lab, y, um) - um))
                kept = sb["band"][i] - sb["roll"][i]
                skipped = sb["roll"][i] - sb["band"][i]
                if kept:
                    kv.append(float((sum(ymap[a_] for a_ in kept) - sum(ymap[a_] for a_ in skipped)) / TOPN))
                else:
                    kv.append(0.0)
            out["sleeve_band_kept_vs_skipped"][pol] = {"gross_change_pp_per_origin": stat(kv),
                                                       "note": "DESCRIPTIVE ONLY, after the gate: the gross part of a band; the gate decided without it"}
    return save("replacement", out)


GATE_CODE_SHA256 = "108908d8b09ea60895367981c53e0076c17fc32faeab2f3ea72e23d854257df3"   # the tool version that wrote gate.json (archived in REZ)


def addenda() -> dict:
    """POST HOC, after review A (changes no decision): paired tests the write-up needs for two descriptive claims, the turnover basis of the
    accounting table, and the equal-turnover counterfactual. Reads the same frame; writes REZ/addenda.json."""
    from scipy.stats import rankdata
    m, _ = load_frame()
    G = by_origin(m)
    rt = costs_pp()["BASE"]
    out = {"note": "post hoc after review A; descriptive tests only; the gate and every decision are unchanged",
           "extreme_winner_share_paired": {}, "ic_q1_minus_q5_paired": {}, "turnover_basis": {}, "equal_turnover_counterfactual": {}}

    def share(pol):
        pop, col = POLICIES[pol]
        s = []
        for _, g in G:
            y = g.y.to_numpy()
            lab = np.isfinite(y)
            t = picks(g, pop, col)
            s.append(float(np.mean(np.where(np.isfinite(y[t]), y[t], -np.inf) >= np.quantile(y[lab], 0.9))))
        return np.array(s)

    def q15(pol):
        pop, col = POLICIES[pol]
        d = []
        for _, g in G:
            y, f = g.y.to_numpy(), g[col].to_numpy()
            both = g[pop].to_numpy() & np.isfinite(f) & np.isfinite(y)
            rf, ry = rankdata(f[both]), rankdata(y[both])
            qs = np.floor((rf - 1) / both.sum() * 5).astype(int)
            rf, ry = rf - rf.mean(), ry - ry.mean()
            den = np.sqrt((rf ** 2).sum() * (ry ** 2).sum())
            d.append(float((rf[qs == 0] * ry[qs == 0]).sum() / den - (rf[qs == 4] * ry[qs == 4]).sum() / den))
        return np.array(d)
    for a, b in (("A:STACK", "A:MOM12_1"), ("A:C", "A:MOM12_1"), ("A:STACK_bag3", "A:MOM12_1"), ("B2s:STACK", "B2:MOM12_1"), ("B2s:C", "B2:MOM12_1")):
        out["extreme_winner_share_paired"][f"{a} - {b}"] = stat(share(a) - share(b))
    for pol in ("A:STACK", "A:C", "A:MOM12_1", "A:STACK_ridge", "A:STACK_gbt", "A:STACK_bag3"):
        out["ic_q1_minus_q5_paired"][pol] = stat(q15(pol))
    for pol in PRIMARY:
        S = sets_by_origin(G, pol)
        out["turnover_basis"][pol] = {f"lag{L_}_all_origins": float(turnover_lag(S, L_).mean()) for L_ in (1, SLEEVES)} | {
            f"lag{L_}_after_warmup": float(turnover_lag(S, L_)[SLEEVES:].mean()) for L_ in (1, SLEEVES)}
    for pop, mom, models in (("A", "A:MOM12_1", ("A:STACK", "A:C")), ("B2", "B2:MOM12_1", ("B2s:STACK", "B2s:C"))):
        pm = payoff_table(G, mom)["gross"]
        for pol in models:
            out["equal_turnover_counterfactual"][pol] = {"delta_net_if_both_paid_the_same_cost_pp": stat(payoff_table(G, pol)["gross"] - pm),
                                                         "note": "with equal turnover the cost terms cancel and the gap is the gross gap"}
    # paired learner - momentum (and C - STACK) contrasts for the "ranks better" wording (review B)
    def ic_series(pol):
        pop, col = POLICIES[pol]
        r = []
        for _, g in G:
            y, f = g.y.to_numpy(), g[col].to_numpy()
            both = g[pop].to_numpy() & np.isfinite(f) & np.isfinite(y)
            r.append(float(pd.Series(f[both]).corr(pd.Series(y[both]), method="spearman")))
        return np.array(r)

    def bucket(pol, lo, hi):
        pop, col = POLICIES[pol]
        r = []
        for _, g in G:
            y = g.y.to_numpy()
            um_ = float(np.nanmean(y))
            f = g[col].to_numpy()
            idx = np.where(g[pop].to_numpy() & np.isfinite(f))[0]
            order = idx[np.argsort(-f[idx], kind="mergesort")]
            sl = order[lo:hi] if hi is not None else order[len(order) - 20:]
            r.append(float(np.mean(np.where(np.isfinite(y[sl]), y[sl], um_)) - um_))
        return np.array(r)
    ics = {p: ic_series(p) for p in ("A:STACK", "A:C", "A:MOM12_1")}
    out["paired_ic"] = {"A:STACK - A:MOM12_1": stat(ics["A:STACK"] - ics["A:MOM12_1"]), "A:C - A:MOM12_1": stat(ics["A:C"] - ics["A:MOM12_1"]),
                        "A:C - A:STACK": stat(ics["A:C"] - ics["A:STACK"])}
    out["paired_buckets"] = {"bottom20 A:STACK - A:MOM12_1": stat(bucket("A:STACK", None, None) - bucket("A:MOM12_1", None, None)),
                             "ranks41-100 A:STACK - A:MOM12_1": stat(bucket("A:STACK", 40, 100) - bucket("A:MOM12_1", 40, 100))}
    um = [float(np.mean(~np.isfinite(g.y.to_numpy()[g.in_A.to_numpy()]))) for _, g in G]
    out["unlabelled_share_of_in_A_rows"] = float(np.mean(um))
    out["round_trip_pp"] = rt
    return save("addenda", out)


if __name__ == "__main__":
    st = sys.argv[1]
    if st == "addenda":
        print(json.dumps(addenda(), indent=1, default=float)[:20000])
        raise SystemExit(0)
    r = {"reproduce": reproduce, "accounting": accounting, "turnover": turnover, "ranking": ranking, "increment": increment, "gate": gate,
         "replacement": replacement}[st]()
    print(json.dumps(r, indent=1, default=float)[:20000])
