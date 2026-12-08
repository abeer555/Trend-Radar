#!/usr/bin/env python3
"""A1R_ATTRIBUTION_20261208, protocol amendment 2 (POST-HOC, directive of 8 Dec 2026 Part VII s18): the ONE controlled corrected-information experiment.

Information change (and only this): the EARNINGS family rebuilt from the as-filed records PLUS the documents acquired by earnings_rehab_20261208.py
(departed issuers' filings and the earlier-public standalone filings the consolidated-first collector never fetched), parsed by the store's own parser
and joined exactly as A1R2 joins every family (a1r_features.py --tag r3; the file a1r-20261208/earnings-departed-records.json.gz is A1R's existing hook).

  V5  A1R3 features, families PRICE, VOL, DELIVERY, ANNOUNCEMENTS, INSIDER, CONTEXT (= V4) + EARNINGS (rehabilitated); no SECTOR; no missing indicators.
      Fitted by the unchanged STACK and C code on the same rows, labels and refit schedule as V0-V4 (a1r_attribution.stack_loop, nosurv_c_a1.loop).
  Separated effects (the smallest set of contrasts): V5 - V4 = adding the rehabilitated EARNINGS family to the least membership-dependent design.
      (V4 vs V0 already separates SECTOR/EARNINGS removal + A1R2 rules; reported in results_v4.json.) Refitting is shared by every variant.
  Controls: 12-1 momentum IC; within-membership IC; membership-leakage AUC of EARNINGS_only (A1R2: 0.957) and of the V5 inputs, PRICE_only as reference;
      EARNINGS coverage by membership group.
  Pre-specified decision (fixed before any V5 fit): the rehabilitated EARNINGS information is treated as ADDING ranking information only if, for BOTH
      STACK and C, the 95% block-bootstrap lower bound of V5 - V4 is above 0 AND the EARNINGS_only membership AUC is at most 0.85 (no more membership-
      predictive than past prices, 0.82). Otherwise: NOT_SUPPORTED (no promotion; V4 remains the exploratory reference). POST-HOC, EXPLORATORY_HISTORICAL
      (all 407 origins exposed); no claim, no registration follows from it; no hyperparameter is searched.

    a1r_attribution_v5.py amend | fit | score"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402
import a1r_attribution_v4 as V4  # noqa: E402

R = trhome.research()
OUT = R / "a1r-attribution-20261208"
AR = R / "a1r-20261208"
KEEP = V4.KEEP + ("EARNINGS",)
SEED = V4.SEED
INPUTS = ("features_r_r3.npz", "rows_r_r3.csv.gz", "families_r_r3.json", "build_receipt_r3.json", "earnings-departed-records.json.gz")


def amend() -> dict:
    p = OUT / "protocol-amendment-2.json"
    if p.exists():
        raise SystemExit("amendment 2 already recorded")
    a1 = json.loads((OUT / "protocol-amendment-1.json").read_text())
    body = {"study": "A1R_ATTRIBUTION_20261208", "amendment": 2, "kind": "POST_HOC corrected-information experiment (before any V5 fit or V5 statistic)",
            "parent_sha256": a1["sha256"], "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "inputs_sha256": {k: V4.sha((AR / k).read_bytes()) for k in INPUTS},
            "acquisition": {k: V4.sha((R / "earnings-rehab-20261208" / k).read_bytes()) for k in ("census.json", "pilot.json", "evaluate-all.json")},
            "code_sha256": {m: V4.sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("a1r_attribution_v5.py", "a1r_attribution_v4.py", "a1r_attribution.py", "a1r_features.py", "earnings_rehab_20261208.py")}}
    body["sha256"] = V4.canon(body)
    p.write_text(json.dumps(body, indent=1, sort_keys=True))
    return {"sha256": body["sha256"]}


def _verify() -> dict:
    a = json.loads((OUT / "protocol-amendment-2.json").read_text())
    assert V4.canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "amendment 2 edited"
    for k, h in a["inputs_sha256"].items():
        assert V4.sha((AR / k).read_bytes()) == h, f"input changed: {k}"
    for m, h in a["code_sha256"].items():
        assert V4.sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    return a


def fit() -> dict:
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import nosurv_c_a1 as NS
    import rank_obj_a1 as RO
    _verify()
    if (OUT / "v5_fit_attempt.json").exists():
        raise SystemExit("a V5 fit attempt was already started")
    (OUT / "v5_fit_attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}))
    A_, _, meta = RO.inputs()
    d = np.load(AR / "features_r_r3.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    fam = {g: v for g, v in json.loads((AR / "families_r_r3.json").read_text()).items() if g in KEEP}
    rows = pd.read_csv(AR / "rows_r_r3.csv.gz")
    assert (rows.origin.values == meta.origin.values).all() and (rows.a.values == meta.a.values).all()
    Z = AT.design_noind(A, X, meta, fam, names)
    s5, _, _ = AT.stack_loop(A, Z, meta)
    c5, _ = NS.loop(A_, Z, meta)
    pd.DataFrame({"origin": meta.origin, "a": meta.a, "V5_STACK": s5, "V5_C": c5}).to_csv(OUT / "predictions_v5.csv.gz", index=False, compression="gzip")
    rec = {"finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "predictions_sha256": V4.sha((OUT / "predictions_v5.csv.gz").read_bytes()), "families": list(fam)}
    (OUT / "v5_fit_receipt.json").write_text(json.dumps(rec, indent=1))
    return rec


def score() -> dict:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from app.forecast import inference as INF
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    a = _verify()
    rec = json.loads((OUT / "v5_fit_receipt.json").read_text())
    assert V4.sha((OUT / "predictions_v5.csv.gz").read_bytes()) == rec["predictions_sha256"]
    _, _, meta = RO.inputs()
    P = pd.read_csv(OUT / "predictions.csv.gz").merge(pd.read_csv(OUT / "predictions_v4.csv.gz"), on=["origin", "a"]).merge(pd.read_csv(OUT / "predictions_v5.csv.gz"), on=["origin", "a"])
    assert len(P) == len(meta)
    d0 = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    n0 = list(d0["names"])
    rows = pd.read_csv(AR / "rows_r_r3.csv.gz")
    df = P.assign(y=meta["y"].to_numpy(), sp=rows.store_present.to_numpy(), MOM12_1=d0["X"][:, n0.index("mom12_1")])
    df = df[df.origin.isin(set(L.exposed())) & np.isfinite(df.y)]
    cols = ["V0_STACK", "V0_C", "V4_STACK", "V4_C", "V5_STACK", "V5_C", "MOM12_1"]
    per = {f"ic_{c}": [] for c in cols} | {f"win_{c}": [] for c in cols}
    orgs = []
    for o, g in df.groupby("origin"):
        orgs.append(o)
        for c in cols:
            ok = np.isfinite(g[c].to_numpy())
            per[f"ic_{c}"].append(float(np.corrcoef(g[c][ok].rank(), g.y[ok].rank())[0, 1]))
            per[f"win_{c}"].append(V4._within(g[c].to_numpy()[ok], g.y.to_numpy()[ok], g.sp.to_numpy()[ok]))
    D = pd.DataFrame(per, index=orgs)

    def stat(v):
        x = v.dropna().to_numpy()
        lo, hi = INF.block_ci_mean(x, 0.95, 26, 4000, seed=SEED)
        return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)]}
    con = {"V5_minus_V4_STACK": stat(D.ic_V5_STACK - D.ic_V4_STACK), "V5_minus_V4_C": stat(D.ic_V5_C - D.ic_V4_C),
           "within_V5_minus_V4_STACK": stat(D.win_V5_STACK - D.win_V4_STACK), "within_V5_minus_V4_C": stat(D.win_V5_C - D.win_V4_C),
           "V5_C_minus_MOM": stat(D.ic_V5_C - D.ic_MOM12_1), "V5_STACK_minus_MOM": stat(D.ic_V5_STACK - D.ic_MOM12_1),
           "V5_minus_V0_STACK": stat(D.ic_V5_STACK - D.ic_V0_STACK), "V5_minus_V0_C": stat(D.ic_V5_C - D.ic_V0_C)}
    # leakage control and coverage
    d1 = np.load(AR / "features_r_r3.npz", allow_pickle=True)
    X1, n1 = d1["X"], list(d1["names"])
    f1 = json.loads((AR / "families_r_r3.json").read_text())
    yr = meta.origin.str[:4].astype(int).to_numpy()
    tr, te = yr <= 2020, yr >= 2022
    m = rows.store_present.to_numpy().astype(int)
    auc = {}
    for name, fams in (("EARNINGS_only", ["EARNINGS"]), ("PRICE_only", ["PRICE"]), ("V5_inputs", list(KEEP)), ("V4_inputs", list(V4.KEEP))):
        fam = {g: f1[g] for g in fams if g in f1}
        fam.setdefault("CONTEXT", f1["CONTEXT"])
        Z = AT.design_noind(A, X1, meta, fam, n1)
        clf = HistGradientBoostingClassifier(max_iter=150, random_state=0).fit(Z[tr], m[tr])
        auc[name] = float(roc_auc_score(m[te], clf.predict_proba(Z[te])[:, 1]))
    jj = [n1.index(f) for f in f1["EARNINGS"]]
    obs = np.isfinite(X1[:, jj]).any(axis=1)
    cov = {"departed": float(obs[~rows.store_present.to_numpy()].mean()), "member_today": float(obs[rows.store_present.to_numpy()].mean())}
    lo_s, lo_c = con["V5_minus_V4_STACK"]["ci95"][0], con["V5_minus_V4_C"]["ci95"][0]
    verdict = "ADDS_RANKING_INFORMATION" if (lo_s > 0 and lo_c > 0 and auc["EARNINGS_only"] <= 0.85) else "NOT_SUPPORTED"
    res = {"amendment": a["sha256"], "grade": "POST_HOC, EXPLORATORY_HISTORICAL", "origins": int(len(D)), "ic": {c: stat(D[f"ic_{c}"]) for c in cols},
           "within_membership_ic": {c: stat(D[f"win_{c}"]) for c in cols}, "contrasts": con, "membership_auc_test_2022_on": auc,
           "earnings_coverage_by_group": cov, "decision": verdict,
           "decision_rule": "both V5-V4 lower bounds > 0 AND EARNINGS_only membership AUC <= 0.85 (fixed before the fit)"}
    (OUT / "results_v5.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "amend"
    print(json.dumps({"amend": amend, "fit": fit, "score": score}[cmd](), indent=1, default=str))
