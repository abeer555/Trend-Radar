#!/usr/bin/env python3
"""COMPLETE_POLICY_20261209: the one consolidated complete-population experiment (continuation directive of 9 Dec 2026, Part VI). POST_HOC,
EXPLORATORY_HISTORICAL: all 407 evaluation origins are exposed, and the newly labelled rows lie on dates and issuers that earlier research has
read; nothing here is an independent holdout. The 2 Nov 2026 reserve and every prospective outcome are outside the population (last origin
2026-10-19). The protocol is recorded before any fit that uses a new label and before any evaluation statistic.

Policies (each ranks only the names it can issue, inside ONE candidate universe: the as-of liquid-250 roster at the origin):
  P_A     the registered representation and population: frozen issuance (roster AND A-eligible), A features; STACK and C predictions of
          requalification run 2 (STACK_A, C_A; deterministic, bit-identical across runs 1-2) reused, PRICE_RIDGE_A and MOM12_1_A likewise
  P_B2m   B2 features on the SAME frozen issuance (effect 1, representation): the robustness diagnostic's registered fits on scenario B2
  P_B2    B2 features on the B2 population (roster AND B2-eligible; select-then-filter, no refill) with the B2_ONLY rows' new labels in training
          (effects 1 + 2): STACK, C, PRICE_RIDGE refitted by A1's unchanged machinery on that population; MOM12_1 from B2 features
  P_B2s   P_B2 with the single stability intervention chosen by the frozen diagnostic rule (robust/diag-report.json), if any (effect 3)
Labels: labels-v2 (registered) on frozen rows; the validated independent labels (labels_L2) on B2_ONLY rows. Excess returns are measured against
the mean label of every labelled universe row at the origin (frozen issuance AND B2-issued rows): the same basis for every policy.
Top-20: the 20 highest predictions among the policy's own issued rows with a finite prediction, chosen before labels; a selected row without a
label earns the universe mean (zero excess) and is counted, never replaced. Net = excess - round-trip cost x realised turnover (costs.py BASE,
Rs 5 lakh); the full-turnover net of run 2 is also reported.

PRIMARY (population question): paired per-origin net top-20 excess, P_B2 - P_A, for STACK and for C; 95% block bootstrap (block 26, 4000, seed
20261209). POLICY_IMPROVES if both lower bounds > 0 (useful only if both means >= 0.20 pp, about half the 0.43 pp round trip); POLICY_WORSENS
if both upper bounds < 0; NOT_DISTINGUISHABLE otherwise.
SECONDARY (labelled, unadjusted): IC on common rows P_B2m - P_A (effect 1) and P_B2 - P_B2m (effect 2 on common rows); the B2_ONLY cohort's pooled
rank correlation (prediction rank vs realised rank within the origin, 95% bootstrap over economic events; run only if the frozen feasibility gate
passes: >= 500 labelled exposed B2_ONLY rows and >= 30 economic events); the cohort's contribution to P_B2's IC (all rows minus common rows, same
predictions); coverage; liquidity of picks; B2_ONLY picks; turnover; downside (10th percentile and worst origin of pick excess); sector
concentration; MAE against the matured median and zero; LABEL-SOURCE SENSITIVITY: the primary contrast recomputed with the independent L2 labels on
every row (L2 agrees with labels-v2 on 181,791 of 182,038 frozen rows; the rest are labels-v2 UNRESOLVED rows and 15 rows where labels-v2 is
wrong: OPTOCIRCUI / OMAXE / GMBREW bonuses not adjusted, TRENT 2026 bonus adjusted twice, WIPRO / BRITANNIA clock remnants).
STABILITY (only if an intervention was chosen): P_B2s - P_B2 on the P_B2 population. ADOPT_AS_RESEARCH_DEFAULT if, for both STACK and C, the IC
difference lower bound > -0.010 AND the net top-20 difference lower bound > -0.20 pp; REJECT if either learner's IC lower bound <= -0.010 or its
mean IC difference < -0.005; INCONCLUSIVE otherwise. Whatever the result, nothing is registered or promoted.

    exp_20261209.py protocol | fit | amend | score"""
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
CON = RES / "continuation-20261209"
OUT = CON / "complete-policy"
SEED = 20261209
MARGIN_PP = 0.20
CODE = ("exp_20261209.py", "robust_20261209.py", "continuation_20261209.py", "price_reference_b2_20261209.py", "agg_all_signals_a1.py", "rank_obj_a1.py")


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def _inputs() -> dict:
    f = {"features/work_B2/features.npz": CON / "features" / "work_B2" / "features.npz", "features/work_B2/rows.csv.gz": CON / "features" / "work_B2" / "rows.csv.gz",
         "labels.json": CON / "labels.json", "population.json": CON / "population.json", "robust/diag-report.json": CON / "robust" / "diag-report.json",
         "requal-r2/predictions.csv.gz": REL9 / "requal-20261209-r2" / "predictions.csv.gz", "price-reference-b2/accounting.json": CON / "price-reference-b2" / "accounting.json"}
    out = {k: sha(p.read_bytes()) for k, p in f.items()}
    out["labels_L2 content"] = json.loads((CON / "labels.json").read_text())["labels_content_sha256"]
    out["cohort_manifest content"] = json.loads((CON / "population.json").read_text())["cohort_manifest_content_sha256"]
    return out


def protocol(feasibility: dict) -> dict:
    p = OUT / "protocol.json"
    if p.exists():
        raise SystemExit("protocol exists; never rewritten")
    OUT.mkdir(parents=True, exist_ok=True)
    rep = json.loads((CON / "robust" / "diag-report.json").read_text())
    body = {"study": "COMPLETE_POLICY_20261209", "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "stability_intervention_from_frozen_rule": rep["intervention"], "feasibility_counts_only": feasibility, "inputs_sha256": _inputs(),
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in CODE}, "seed": SEED, "margin_pp": MARGIN_PP,
            "state_at_recording": "no model has been fitted with a B2_ONLY label; no IC, MAE or return of any P_B2 / P_B2s prediction or of a B2_ONLY label "
                                  "exists; P_A's run-2 results and the diagnostic's prediction-to-prediction stability are known"}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"], "intervention": rep["intervention"]}


AMENDMENT_1 = """The first score attempt (after the fit; fit code unchanged) stopped at its own control assertion before any statistic was computed: it
required run-2 predictions on more than 99% of ALL frozen rows, but run 2 issues predictions only on the 407 exposed origins (95,927 of 182,245 frozen
rows), so the share was 0.526 by design. Checked without labels: on exposed origins run-2 predictions attach to 95,927 / 95,927 frozen rows (100%), and
P_B2 / P_B2s predictions to 100% of exposed B2 rows. The assertion is restricted to exposed origins. Nothing else changes: design, policies, endpoints,
rules, seed, inputs and predictions are as recorded; no IC, return, MAE or label statistic of any policy had been computed."""


def amend() -> dict:
    a = json.loads((OUT / "protocol.json").read_text())
    p = OUT / "amendment-1.json"
    if p.exists():
        raise SystemExit("amendment 1 exists; never rewritten")
    if (OUT / "results.json").exists():
        raise SystemExit("results exist: no amendment after scoring")
    body = {"study": "COMPLETE_POLICY_20261209", "amends_protocol_sha256": a["sha256"], "amendment": 1, "text": AMENDMENT_1,
            "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in CODE},
            "fit_receipt": json.loads((OUT / "fit_receipt.json").read_text())}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"]}


def _verify() -> dict:
    a = json.loads((OUT / "protocol.json").read_text())
    assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "protocol edited"
    assert _inputs() == a["inputs_sha256"], "inputs changed"
    code = a["code_sha256"]
    am = OUT / "amendment-1.json"
    if am.exists():
        b = json.loads(am.read_text())
        assert canon({k: v for k, v in b.items() if k != "sha256"}) == b["sha256"] and b["amends_protocol_sha256"] == a["sha256"], "amendment edited"
        code = b["code_sha256"]
        a = {**a, "amendment_1_sha256": b["sha256"]}
    for m, h in code.items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    return a


def population_rows() -> pd.DataFrame:
    """union rows (work_B2 order) with cohort, label (v2 on frozen rows, L2 on B2_ONLY rows), and policy membership."""
    w = CON / "features" / "work_B2"
    meta = pd.read_csv(w / "rows.csv.gz")
    man = pd.read_csv(CON / "cohort_manifest.csv.gz", usecols=["origin", "a", "cohort", "cause", "cause_session", "ticker", "liquidity_pct_in_roster"])
    lab = pd.read_csv(CON / "labels_L2.csv.gz", usecols=["origin", "a", "y_L2", "status_L2", "v2", "cls"])
    m = meta[["origin", "i", "a", "k"]].merge(man, on=["origin", "a"], how="left").merge(lab, on=["origin", "a"], how="left")
    assert len(m) == len(meta)
    frozen = m.cohort.isin(["COMMON", "A_ONLY"]).to_numpy()
    b2 = m.cohort.isin(["COMMON", "B2_ONLY"]).to_numpy()
    yl2 = np.where(m.status_L2.to_numpy() == "SCORED", m.y_L2.to_numpy(), np.nan)
    y = np.where(frozen, m.v2.to_numpy(), yl2)
    m["y"] = np.expm1(y) * 100.0
    m["y_l2all"] = np.expm1(yl2) * 100.0
    m["in_A"], m["in_B2"] = frozen, b2
    m["event"] = m.ticker.astype(str) + "@" + m.cause_session.fillna("").astype(str)
    return m


def fit() -> dict:
    import agg_all_signals_a1 as A
    import robust_20261209 as RB
    a = _verify()
    if (OUT / "fit_attempt.json").exists():
        raise SystemExit("a fit attempt was already started")
    (OUT / "fit_attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}))
    m = population_rows()
    sub = m[m.in_B2].reset_index(drop=True)
    d = np.load(CON / "features" / "work_B2" / "features.npz", allow_pickle=True)
    X, names = d["X"][m.in_B2.to_numpy()], list(d["names"])
    fam = json.loads((CON / "features" / "work_B2" / "families.json").read_text())
    meta = sub[["origin", "i", "a", "k", "y"]].copy()
    Z, _ = A.design(X, meta, fam, names, list(fam))
    cols = {"origin": sub.origin, "a": sub.a}
    for lr in ("STACK", "C"):
        pr, pg, *_ = RB.loop(lr, Z, meta, RB.GBT_CFG["GBT_ES0"])
        cols[f"{lr}_B2"] = 0.5 * (pr + pg)
        log("fit", lr)
        iv = a["stability_intervention_from_frozen_rule"]
        if iv == "NOES":
            pr2, pg2, *_ = RB.loop(lr, Z, meta, RB.GBT_CFG["GBT_NOES"])
            cols[f"{lr}_B2s"] = 0.5 * (pr2 + pg2)
        elif iv == "SEED_BAG":
            gs = [pg] + [RB.loop(lr, Z, meta, {"random_state": s})[1] for s in (1, 2, 3, 4)]
            cols[f"{lr}_B2s"] = 0.5 * (pr + np.mean(gs, axis=0))
        log("fit stability", lr, iv)
    Zp, _ = A.design(X, meta, {"PRICE": fam["PRICE"]}, names, ["PRICE"])
    cols["PRICE_RIDGE_B2"], *_ = RB.loop("STACK", Zp, meta, {}, ridge_only=True)
    cols["MOM12_1_B2"] = X[:, names.index("mom12_1")]
    P = pd.DataFrame(cols)
    P.to_csv(OUT / "predictions.csv.gz", index=False, compression="gzip")
    rec = {"finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(P)),
           "predictions_content_sha256": sha(P.to_csv(index=False).encode())}
    (OUT / "fit_receipt.json").write_text(json.dumps(rec, indent=1))
    return rec


def _core(m, pol, origins, rt):
    """per-origin metrics for every policy:model; the B2_ONLY cohort points; the scored origins."""
    from scipy.stats import rankdata, spearmanr
    per, prev_picks, cohort_pts, pool = {}, {}, [], {}
    for o in origins:
        g = m[m.origin == o]
        y = g.y.to_numpy()
        lab = np.isfinite(y)
        if lab.sum() < 40:
            continue
        umean = float(y[lab].mean())
        pool[o] = g
        for pn, (memcol, models) in pol.items():
            inpop = g[memcol].to_numpy()
            for mn, col in models.items():
                key = f"{pn}:{mn}"
                f = g[col].to_numpy()
                ok = inpop & np.isfinite(f)
                d = per.setdefault(key, {k: [] for k in ("ic_own", "ic_common", "net", "net_full", "gross", "turn", "illiq_share", "b2only_picks", "unlab_picks",
                                                         "pick_p10", "sector_max", "coverage", "mae")})
                both = ok & lab
                common = both & g.in_A.to_numpy() & g.in_B2.to_numpy()
                d["ic_own"].append(float(spearmanr(f[both], y[both]).correlation) if both.sum() > 10 else np.nan)
                d["ic_common"].append(float(spearmanr(f[common], y[common]).correlation) if common.sum() > 10 else np.nan)
                idx = np.where(ok)[0]
                top = idx[np.argsort(-f[idx], kind="mergesort")[:20]]
                pay = np.where(np.isfinite(y[top]), y[top], umean)
                gross = float(pay.mean() - umean)
                ids = set(g.a.to_numpy()[top].tolist())
                turn = 1.0 if key not in prev_picks else 1 - len(ids & prev_picks[key]) / 20
                prev_picks[key] = ids
                d["gross"].append(gross)
                d["turn"].append(turn)
                d["net"].append(gross - rt * turn)
                d["net_full"].append(gross - rt)
                d["illiq_share"].append(float(np.mean(g.liquidity_pct_in_roster.to_numpy()[top] < 0.5)))
                d["b2only_picks"].append(int((g.cohort.to_numpy()[top] == "B2_ONLY").sum()))
                d["unlab_picks"].append(int((~np.isfinite(y[top])).sum()))
                d["pick_p10"].append(float(np.quantile(pay - umean, 0.1)))
                d["sector_max"].append(float(pd.Series(g.sector.to_numpy()[top]).value_counts(normalize=True).iloc[0]))
                d["coverage"].append(float(ok.sum() / len(g)))
                d["mae"].append(float(np.abs(f[both] - y[both]).mean()) if mn == "STACK" and both.any() else np.nan)
                if pn == "P_B2" and mn in ("STACK", "C"):
                    co = both & (g.cohort.to_numpy() == "B2_ONLY")
                    if co.any():
                        rf = rankdata(f[both]) / both.sum()
                        ry = rankdata(y[both]) / both.sum()
                        pos = {j: n for n, j in enumerate(np.where(both)[0])}
                        for j in np.where(co)[0]:
                            cohort_pts.append((mn, g.event.to_numpy()[j], rf[pos[j]], ry[pos[j]], float(y[j] - umean)))
    D = {k: {kk: np.array(vv, dtype=float) for kk, vv in v.items()} for k, v in per.items()}
    return D, cohort_pts, pool


def _stat(x):
    from app.forecast import inference as INF
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 30:
        return {"mean": float(x.mean()) if len(x) else None, "n": int(len(x)), "ci95": None}
    lo, hi = INF.block_ci_mean(x, 0.95, 26, 4000, seed=SEED)
    return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)], "n": int(len(x))}


def _primary(D):
    prim = {lr: _stat(D[f"P_B2:{lr}"]["net"] - D[f"P_A:{lr}"]["net"]) for lr in ("STACK", "C")}
    if all(prim[lr]["ci95"][0] > 0 for lr in prim):
        verdict = "POLICY_IMPROVES"
    elif all(prim[lr]["ci95"][1] < 0 for lr in prim):
        verdict = "POLICY_WORSENS"
    else:
        verdict = "NOT_DISTINGUISHABLE"
    return prim, verdict


def score() -> dict:
    from scipy.stats import spearmanr
    import liquid250_benchmark_20261125 as L
    from app.data.universe import load_universe
    from app.forecast import costs as CO
    a = _verify()
    rec = json.loads((OUT / "fit_receipt.json").read_text())
    P = pd.read_csv(OUT / "predictions.csv.gz")
    assert sha(P.to_csv(index=False).encode()) == rec["predictions_content_sha256"]
    m = population_rows().merge(P, on=["origin", "a"], how="left")
    im = pd.read_csv(CON / "identity_map.csv.gz")
    m = m.merge(im, on=["origin", "a"], how="left", validate="many_to_one")         # a_frozen (frozen-issuance rows only)
    # P_A: run 2 predictions (rows keyed by FROZEN id); P_B2m: the diagnostic's registered B2 fits (A1 meta order = frozen ids); V4: frozen ids
    r2 = pd.read_csv(REL9 / "requal-20261209-r2" / "predictions.csv.gz")[["origin", "a_frozen", "STACK_A", "C_A", "PRICE_RIDGE_A", "MOM12_1_A"]]
    m = m.merge(r2, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    a1 = pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin", "a"]).rename(columns={"a": "a_frozen"})
    for lr in ("STACK", "C"):
        z = np.load(CON / "robust" / "preds" / f"{lr}_GBT_ES0_B2.npz")
        a1[f"{lr}_B2m"] = 0.5 * (z["ridge"] + z["gbt"])
    m = m.merge(a1, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    v4 = pd.read_csv(RES / "a1r-attribution-20261208" / "predictions_v4.csv.gz").rename(columns={"a": "a_frozen"})
    m = m.merge(v4[["origin", "a_frozen", "V4_STACK", "V4_C"]], on=["origin", "a_frozen"], how="left", validate="many_to_one")
    _ex = m.origin.isin(set(L.exposed())).to_numpy()
    assert m.STACK_A[m.in_A & _ex].notna().mean() > 0.99, "run-2 predictions did not attach to the frozen rows (exposed origins; amendment 1)"
    secmap = {u.ticker[:-3] if u.ticker.endswith(".NS") else u.ticker: u.sector for u in load_universe()}
    m["sector"] = m.ticker.astype(str).str.split("#").str[0].map(secmap).fillna("Unknown")
    rt = CO.round_trip_pct(CO.SCENARIOS["BASE"], 500000.0)
    exp = set(L.exposed())
    iv_s = a["stability_intervention_from_frozen_rule"]
    pol = {"P_A": ("in_A", {"STACK": "STACK_A", "C": "C_A", "PRICE_RIDGE": "PRICE_RIDGE_A", "MOM12_1": "MOM12_1_A"}),
           "P_B2m": ("in_A", {"STACK": "STACK_B2m", "C": "C_B2m"}),
           "P_B2": ("in_B2", {"STACK": "STACK_B2", "C": "C_B2", "PRICE_RIDGE": "PRICE_RIDGE_B2", "MOM12_1": "MOM12_1_B2"})}
    if iv_s != "NONE":
        pol["P_B2s"] = ("in_B2", {"STACK": "STACK_B2s", "C": "C_B2s"})
    origins = sorted(o for o in m.origin.unique() if o in exp)
    D, cohort_pts, pool = _core(m, pol, origins, rt)
    prim, verdict = _primary(D)
    useful = verdict == "POLICY_IMPROVES" and min(prim[lr]["mean"] for lr in prim) >= MARGIN_PP
    m2 = m.copy()
    m2["y"] = m2["y_l2all"]
    D2, _, _ = _core(m2, pol, origins, rt)
    prim2, verdict2 = _primary(D2)

    def paired(k1, k2, field, DD=D):
        return _stat(DD[k1][field] - DD[k2][field])
    res = {"protocol": a["sha256"], "amendment_1": a.get("amendment_1_sha256"), "grade": "POST_HOC, EXPLORATORY_HISTORICAL (407 exposed origins; new labels on previously read dates and issuers)",
           "origins_scored": len(pool), "round_trip_cost_pp": rt,
           "control_P_A_reproduces_run2": {"STACK_ic_own_mean": float(np.nanmean(D["P_A:STACK"]["ic_own"])), "C_ic_own_mean": float(np.nanmean(D["P_A:C"]["ic_own"])),
                                           "run2_results": {k: json.loads((REL9 / "requal-20261209-r2" / "results.json").read_text())["ic"][k]["mean"] for k in ("STACK_A", "C_A")}},
           "primary_net_top20_P_B2_minus_P_A": prim, "decision": verdict, "useful_margin_0.20pp": useful,
           "label_source_sensitivity_L2_all_rows": {"primary": prim2, "decision": verdict2},
           "policies": {k: {f: _stat(v[f]) for f in v} | {"worst_origin_net_pp": float(np.nanmin(v["net"]))} for k, v in D.items()},
           "effect1_ic_common_P_B2m_minus_P_A": {lr: paired(f"P_B2m:{lr}", f"P_A:{lr}", "ic_common") for lr in ("STACK", "C")},
           "effect2_ic_common_P_B2_minus_P_B2m": {lr: paired(f"P_B2:{lr}", f"P_B2m:{lr}", "ic_common") for lr in ("STACK", "C")},
           "effects12_ic_common_P_B2_minus_P_A": {lr: paired(f"P_B2:{lr}", f"P_A:{lr}", "ic_common") for lr in ("STACK", "C", "PRICE_RIDGE", "MOM12_1")},
           "cohort_contribution_ic_own_minus_common_P_B2": {lr: _stat(D[f"P_B2:{lr}"]["ic_own"] - D[f"P_B2:{lr}"]["ic_common"]) for lr in ("STACK", "C")},
           "net_top20_vs_momentum": {k: paired(k, k.split(":")[0] + ":MOM12_1", "net") for k in ("P_A:STACK", "P_A:C", "P_B2:STACK", "P_B2:C")},
           "v4_reference_ic_frozen_rows": _stat([spearmanr(g.V4_STACK[np.isfinite(g.V4_STACK) & np.isfinite(g.y)], g.y[np.isfinite(g.V4_STACK) & np.isfinite(g.y)]).correlation
                                                 for g in pool.values() if (np.isfinite(g.V4_STACK) & np.isfinite(g.y)).sum() > 10])}
    if "P_B2s" in pol:
        stab = {lr: {"ic": paired(f"P_B2s:{lr}", f"P_B2:{lr}", "ic_own"), "net": paired(f"P_B2s:{lr}", f"P_B2:{lr}", "net")} for lr in ("STACK", "C")}
        rej = any(stab[lr]["ic"]["ci95"][0] <= -0.010 or stab[lr]["ic"]["mean"] < -0.005 for lr in stab)
        adopt = all(stab[lr]["ic"]["ci95"][0] > -0.010 and stab[lr]["net"]["ci95"][0] > -MARGIN_PP for lr in stab)
        res["stability"] = {"intervention": iv_s, "contrasts": stab, "decision": "REJECT" if rej else ("ADOPT_AS_RESEARCH_DEFAULT" if adopt else "INCONCLUSIVE")}
    if a["feasibility_counts_only"].get("cohort_gate_passed"):
        cp = pd.DataFrame(cohort_pts, columns=["model", "event", "rf", "ry", "excess"])
        rng = np.random.default_rng(SEED)
        coh = {}
        for lr, g in cp.groupby("model"):
            evs = g.event.unique()
            by = {e: h for e, h in g.groupby("event")}
            bs = []
            for _ in range(4000):
                h = pd.concat([by[e] for e in rng.choice(evs, len(evs), replace=True)])
                bs.append(np.corrcoef(h.rf, h.ry)[0, 1])
            coh[lr] = {"rows": int(len(g)), "events": int(len(evs)), "pooled_rank_corr": float(np.corrcoef(g.rf, g.ry)[0, 1]),
                       "ci95_event_bootstrap": [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))]}
        evm = cp[cp.model == "STACK"].groupby("event").excess.mean()
        bs = [float(rng.choice(evm.to_numpy(), len(evm), replace=True).mean()) for _ in range(4000)]
        coh["cohort_excess_vs_universe_pp"] = {"event_mean": float(evm.mean()), "ci95_event_bootstrap": [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))],
                                               "events": int(len(evm))}
        res["cohort_B2_ONLY"] = coh
    else:
        res["cohort_B2_ONLY"] = "INSUFFICIENT under the frozen feasibility gate"
    res["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=float))
    return res


def feasibility() -> dict:
    """counts only (no label value): labelled exposed B2_ONLY rows and their economic events, and the planning MDE of the primary contrast."""
    import liquid250_benchmark_20261125 as L
    m = population_rows()
    exp = m.origin.isin(set(L.exposed()))
    co = m[(m.cohort == "B2_ONLY") & exp]
    lab = co.status_L2 == "SCORED"
    out = {"b2_only_exposed_rows": int(len(co)), "b2_only_exposed_labelled": int(lab.sum()), "b2_only_exposed_events": int(co[lab].event.nunique()),
           "b2_only_exposed_identities": int(co[lab].a.nunique()), "b2_only_share_of_B2_population_exposed": float(len(co) / max(1, int((m.in_B2 & exp).sum()))),
           "unresolved_or_unscored": {k: int(v) for k, v in co[~lab].status_L2.str.split(":").str[0].value_counts().items()},
           "gate": ">= 500 labelled exposed B2_ONLY rows and >= 30 economic events for the cohort analysis"}
    out["cohort_gate_passed"] = out["b2_only_exposed_labelled"] >= 500 and out["b2_only_exposed_events"] >= 30
    # planning power (no new label): the cohort's pooled rank correlation is limited by its independent events; the primary contrast's per-origin
    # variability is taken from a KNOWN result, requalification run 2 (top-20 net of STACK on B minus on A, the closest existing paired policy contrast)
    from app.forecast import inference as INF
    out["planning_mde80_cohort_rank_corr"] = float(2.8 / np.sqrt(max(1, out["b2_only_exposed_events"])))
    r2 = pd.read_csv(REL9 / "requal-20261209-r2" / "predictions.csv.gz")
    a1 = pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin", "a", "y"]).rename(columns={"a": "a_frozen"})
    x = a1.merge(r2, on=["origin", "a_frozen"], how="left")
    x = x[x.origin.isin(set(L.exposed()))]
    diffs = []
    for _, g in x.groupby("origin"):
        g = g[np.isfinite(g.y)]
        if len(g) < 40:
            continue
        u = g.y.mean()
        diffs.append(float(g.nlargest(20, "STACK_B").y.mean() - g.nlargest(20, "STACK_A").y.mean()))
    lo, hi = INF.block_ci_mean(np.array(diffs), 0.95, 26, 4000, seed=SEED)
    out["planning_run2_top20_STACK_B_minus_A"] = {"sd_pp": float(np.std(diffs)), "block_ci95_halfwidth_pp": float((hi - lo) / 2),
                                                  "mde80_pp": float(2.8 * (hi - lo) / 3.92)}
    out["power_statement"] = ("the cohort analysis can detect only a pooled rank correlation of about the MDE above (realistic IC 0.03-0.07): it is "
                              "DESCRIPTIVE; the primary contrast can resolve an effect of about its MDE, compared with the 0.20 pp useful margin")
    return out


if __name__ == "__main__":
    st = sys.argv[1]
    if st == "protocol":
        r = protocol(feasibility())
    else:
        r = {"fit": fit, "score": score, "feasibility": feasibility, "amend": amend}[st]()
    print(json.dumps(r, indent=1, default=float)[:15000])
