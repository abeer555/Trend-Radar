#!/usr/bin/env python3
"""Frozen-model sensitivity of the registered STACK_FWD v1/v2 models to the shared market-context inputs (breadth incident, 8 Dec 2026, directive Part IV).

Outcome-free. The registered frozen models and the preserved 4 Dec 2026 builds are held fixed; only one context value is changed at a time:
  - asof_breadth: the erroneous 0, the as-of live value, historical training quantiles, local +-0.01/0.02/0.05, and the valid extremes 0 and 1 (flagged)
  - bench_mom63 and bench_vol21: historical training quantiles
Measured per setting: ridge / GBT / STACK predictions, Spearman / Kendall vs the as-of setting, top-20 overlap, rank displacement, mean shift, dispersion.
Mechanism: the GBT trees are opened (sklearn TreePredictor nodes): how many trees split on each context column, how often a live row's leaf changes when
breadth moves from 0 to the as-of value, which stock features the subtrees under a breadth split use, and the additive (mean) vs stock-specific (sd)
part of the prediction change. Historical ordinary-input sensitivity: at 26 frozen origins, the rank agreement between the breadth quartiles of training.
Output: research/breadth-incident-20261208/sensitivity.json"""
from __future__ import annotations

import datetime as dt
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
INC = RES / "breadth-incident-20261208"
ORIGIN = "2026-12-04"
LIVE_BREADTH = 0.502092050209205


def agree(a, b, k=20):
    ta, tb = set(np.argsort(-a)[:k]), set(np.argsort(-b)[:k])
    ra, rb = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    return {"spearman": round(float(spearmanr(a, b)[0]), 4), "kendall": round(float(kendalltau(a, b)[0]), 4), "top20": len(ta & tb),
            "median_rank_disp": float(np.median(np.abs(ra - rb)))}


def leaf_ids(pred, Z):
    """leaf index reached by each row in one sklearn TreePredictor (numeric splits; missing values follow missing_go_to_left)."""
    nodes = pred.nodes
    out = np.zeros(len(Z), int)
    for r in range(len(Z)):
        k = 0
        while not nodes["is_leaf"][k]:
            v = Z[r, nodes["feature_idx"][k]]
            left = (nodes["missing_go_to_left"][k] if np.isnan(v) else v <= nodes["num_threshold"][k])
            k = nodes["left"][k] if left else nodes["right"][k]
        out[r] = k
    return out


def subtree_features(pred, k):
    nodes, seen, st = pred.nodes, Counter(), [k]
    while st:
        n = st.pop()
        if nodes["is_leaf"][n]:
            continue
        seen[int(nodes["feature_idx"][n])] += 1
        st += [nodes["left"][n], nodes["right"][n]]
    return seen


def main() -> int:
    import agg_all_signals_a1 as A
    import stack_live_inputs as S
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "origin": ORIGIN, "outcomes_read": False, "studies": {}}
    for study, jdir in (("STACK_FWD_v1", "stack-fwd"), ("STACK_FWD_v2", "stack-fwd-v2")):
        src = INC / "issued-20261204-work" / ("stack-fwd-v1" if study.endswith("v1") else "stack-fwd-v2")
        d = np.load(src / "features.npz", allow_pickle=True)
        X0, names = d["X"].copy(), list(d["names"])
        meta = pd.read_csv(src / "rows.csv.gz")
        fam = json.loads((src / "families.json").read_text())
        live = (meta["origin"] == ORIGIN).to_numpy()
        recs = [json.loads(l)["body"] for l in (RES / jdir / "predictions.ndjson").read_text().splitlines() if l.strip()]
        h = next(r["model_sha256"] for r in recs if r.get("origin") == ORIGIN and r.get("kind") == "FORECAST")
        mdl = pickle.loads((RES / jdir / "models" / f"{h}.pkl").read_bytes())
        hist = ~live
        X0[live, names.index("asof_breadth")] = LIVE_BREADTH
        Zb, _ = A.design(X0, meta, fam, names, list(fam))
        ctx_cols = {f: Zb.shape[1] - len(fam["CONTEXT"]) + fam["CONTEXT"].index(f) for f in fam["CONTEXT"]}
        dnames = [f for g in fam for f in fam[g] if g != "CONTEXT"]
        ind_names = [f"MISSING_{g}" for g in fam if g in A.STORE_ONLY + ("SECTOR", "DELIVERY")]
        col_names = dnames + ind_names + fam["CONTEXT"]
        assert len(col_names) == Zb.shape[1]
        ZL = Zb[live]

        def preds(Zl):
            r_, g_ = A.rpred(mdl["ridge"], Zl), mdl["gbt"].predict(Zl)
            return r_, g_, 0.5 * (r_ + g_)

        rb, gb, sb = preds(ZL)
        res = {"model_sha256": h, "live_rows": int(live.sum()), "settings": {}}
        trq = {}
        for f in fam["CONTEXT"]:
            v = X0[hist, names.index(f)]
            v = v[np.isfinite(v)]
            trq[f] = {q: float(np.quantile(v, q)) for q in (0.0, 0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 1.0)}
        res["training_quantiles"] = trq
        grid = {"erroneous_missing_as_0": 0.0, "asof_live": LIVE_BREADTH, **{f"train_q{int(q * 100):02d}": trq["asof_breadth"][q] for q in (0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99)},
                **{f"local_{d_:+.2f}": LIVE_BREADTH + d_ for d_ in (-0.05, -0.02, -0.01, 0.01, 0.02, 0.05)}, "valid_extreme_1.0": 1.0}
        for name, v in grid.items():
            Z = ZL.copy()
            Z[:, ctx_cols["asof_breadth"]] = v
            r_, g_, s_ = preds(Z)
            res["settings"][f"asof_breadth={name}"] = {"value": round(v, 4), "inside_training_range": bool(trq["asof_breadth"][0.0] <= v <= trq["asof_breadth"][1.0]),
                                                      "stack": agree(sb, s_), "ridge": agree(rb, r_), "gbt": agree(gb, g_),
                                                      "shift_mean_pp": {"stack": round(float((s_ - sb).mean()), 3), "gbt": round(float((g_ - gb).mean()), 3), "ridge": round(float((r_ - rb).mean()), 3)},
                                                      "shift_sd_pp": {"stack": round(float((s_ - sb).std()), 3), "gbt": round(float((g_ - gb).std()), 3)},
                                                      "dispersion_sd_pp": {"stack": round(float(s_.std()), 3), "gbt": round(float(g_.std()), 3)}}
        for f in ("bench_mom63", "bench_vol21"):
            for q in (0.05, 0.25, 0.5, 0.75, 0.95):
                Z = ZL.copy()
                Z[:, ctx_cols[f]] = trq[f][q]
                r_, g_, s_ = preds(Z)
                res["settings"][f"{f}=train_q{int(q * 100):02d}"] = {"value": round(trq[f][q], 5), "stack": agree(sb, s_), "gbt": agree(gb, g_),
                                                                      "shift_mean_pp": {"stack": round(float((s_ - sb).mean()), 3)}, "shift_sd_pp": {"stack": round(float((s_ - sb).std()), 3)}}
        # mechanism: the trees
        preds_ = [t[0] for t in mdl["gbt"]._predictors]
        split_counts = {f: sum(int((p.nodes["feature_idx"][~p.nodes["is_leaf"].astype(bool)] == c).sum() > 0) for p in preds_) for f, c in ctx_cols.items()}
        Z0 = ZL.copy()
        Z0[:, ctx_cols["asof_breadth"]] = 0.0
        changed_trees, rows_changed, sub = 0, [], Counter()
        thr = []
        for p in preds_:
            nl = p.nodes
            isb = (~nl["is_leaf"].astype(bool)) & (nl["feature_idx"] == ctx_cols["asof_breadth"])
            if not isb.any():
                continue
            thr += [float(x) for x in nl["num_threshold"][isb]]
            l0, l1 = leaf_ids(p, Z0), leaf_ids(p, ZL)
            if (l0 != l1).any():
                changed_trees += 1
                rows_changed.append(float((l0 != l1).mean()))
            for k in np.where(isb)[0]:
                sub += subtree_features(p, nl["left"][k]) + subtree_features(p, nl["right"][k])
        sub.pop(ctx_cols["asof_breadth"], None)
        tot = sum(sub.values())
        res["gbt_mechanism"] = {"trees": len(preds_), "trees_splitting_on": split_counts, "breadth_thresholds_quantiles": [round(float(x), 4) for x in np.quantile(thr, [0, .1, .5, .9, 1])] if thr else [],
                                "trees_whose_live_leaves_change_0_vs_asof": changed_trees, "mean_share_of_live_rows_rerouted_in_those_trees": round(float(np.mean(rows_changed)), 3) if rows_changed else 0,
                                "features_in_subtrees_under_breadth_splits_top12": [{"feature": col_names[c], "share": round(n / tot, 3)} for c, n in sub.most_common(12)],
                                "reading": "a common additive shift cannot reorder stocks; the GBT reorders because the breadth split sits above stock-feature splits, so "
                                           "moving breadth to 0 routes each stock into a different subtree whose stock-specific splits differ"}
        r0, g0, s0 = preds(Z0)
        res["decomposition_0_vs_asof"] = {"gbt_change_mean_pp": round(float((g0 - gb).mean()), 3), "gbt_change_sd_pp": round(float((g0 - gb).std()), 3),
                                          "ridge_change_mean_pp": round(float((r0 - rb).mean()), 3), "ridge_change_sd_pp": round(float((r0 - rb).std()), 6),
                                          "share_of_gbt_change_variance_stock_specific": round(float((g0 - gb).var() / ((g0 - gb) ** 2).mean()), 4)}
        # ordinary valid inputs: rank agreement between the training breadth quartiles at historical origins (inputs otherwise as recorded)
        orgs = sorted(set(meta.loc[hist, "origin"]))
        pick = orgs[:: max(1, len(orgs) // 26)][:26]
        hs = []
        for o in pick:
            m_ = (meta["origin"] == o).to_numpy()
            Za, Zc = Zb[m_].copy(), Zb[m_].copy()
            Za[:, ctx_cols["asof_breadth"]] = trq["asof_breadth"][0.25]
            Zc[:, ctx_cols["asof_breadth"]] = trq["asof_breadth"][0.75]
            hs.append(agree(preds(Za)[2], preds(Zc)[2])["spearman"])
        res["historical_q25_vs_q75_stack_spearman"] = {"origins": len(pick), "median": round(float(np.median(hs)), 4), "min": round(float(np.min(hs)), 4), "max": round(float(np.max(hs)), 4)}
        out["studies"][study] = res
        print(study, json.dumps({k: res[k] for k in ("gbt_mechanism", "decomposition_0_vs_asof", "historical_q25_vs_q75_stack_spearman")})[:2500], flush=True)
    (INC / "sensitivity.json").write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
