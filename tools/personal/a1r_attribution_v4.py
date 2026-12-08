#!/usr/bin/env python3
"""A1R_ATTRIBUTION_20261208, protocol amendment 1 (POST-HOC, recorded after the primary results were read and after the independent methodology
review of 8 Dec 2026, BEFORE any V4 fit): the review showed that V3 still carries TODAY's index membership through two channels the 2x2 did not remove:
SECTOR (non-members all share the sector 'Unknown', so every non-member gets one tied sector block; a model on SECTOR alone predicts membership with AUC 1.0)
and EARNINGS missingness (acquisition-gated: 91% vs 3%). P1-P4 therefore cannot test inflation through those channels.

Added (labelled POST-HOC everywhere):
  V4  A1R2 features (a1r_features.py --tag r2: empty source files are unknown except for fund units; insider unknown after the original feed's last
      broadcast, 2026-05-01; as-of breadth computed for live origins) with the SECTOR and EARNINGS families REMOVED and no missing indicators:
      PRICE, VOL, DELIVERY, ANNOUNCEMENTS, INSIDER, CONTEXT. Fitted by the unchanged STACK and C code on the same rows, labels and refit schedule.
  within-membership IC for every variant: per origin, the ranks of prediction and outcome are demeaned within today's-membership group (store present /
      absent) and correlated, so between-group ordering (which today's membership could supply) cannot contribute.
  membership-leakage control: AUC of a GBT predicting today's membership from each variant's design (train origins <= 2020, test >= 2022), with the PRICE
      family alone as the reference (past returns legitimately differ between later survivors and later leavers).
Reading: descriptive and post-hoc; no contrast is promoted to a claim. Holm is not applied to the post-hoc rows (they are reported with CIs only).

    a1r_attribution_v4.py amend | fit | score"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
OUT = R / "a1r-attribution-20261208"
AR = R / "a1r-20261208"
KEEP = ("PRICE", "VOL", "DELIVERY", "ANNOUNCEMENTS", "INSIDER", "CONTEXT")
SEED = 20261208


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def amend() -> dict:
    p = OUT / "protocol-amendment-1.json"
    if p.exists():
        raise SystemExit("amendment already recorded")
    prot = json.loads((OUT / "protocol.json").read_text())
    body = {"study": "A1R_ATTRIBUTION_20261208", "amendment": 1, "kind": "POST_HOC extension (after primary results and the independent review; before any V4 fit)",
            "parent_sha256": prot["sha256"], "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "inputs_sha256": {k: sha((AR / k).read_bytes()) for k in ("features_r_r2.npz", "rows_r_r2.csv.gz", "families_r_r2.json", "build_receipt_r2.json")},
            "code_sha256": {m: sha((ROOT / "tools/personal" / m).read_bytes()) for m in ("a1r_attribution_v4.py", "a1r_attribution.py", "a1r_features.py")}}
    body["sha256"] = canon(body)
    p.write_text(json.dumps(body, indent=1, sort_keys=True))
    return {"sha256": body["sha256"]}


def _verify() -> dict:
    a = json.loads((OUT / "protocol-amendment-1.json").read_text())
    assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "amendment edited"
    for k, h in a["inputs_sha256"].items():
        assert sha((AR / k).read_bytes()) == h, f"input changed: {k}"
    corr = OUT / "protocol-amendment-1-correction-1.json"
    allowed = {}
    if corr.exists():                                                   # a recorded crash fix made before any V4 statistic was read (see the file)
        c = json.loads(corr.read_text())
        assert c["parent_sha256"] == a["sha256"] and canon({k: v for k, v in c.items() if k != "sha256"}) == c["sha256"], "correction does not verify"
        allowed = c["code_sha256_after"]
    for m, h in a["code_sha256"].items():
        assert sha((ROOT / "tools/personal" / m).read_bytes()) in (h, allowed.get(m)), f"code changed: {m}"
    return a


def fit() -> dict:
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import nosurv_c_a1 as NS
    import rank_obj_a1 as RO
    _verify()
    if (OUT / "v4_fit_attempt.json").exists():
        raise SystemExit("a V4 fit attempt was already started")
    (OUT / "v4_fit_attempt.json").write_text(json.dumps({"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}))
    A_, _, meta = RO.inputs()
    d = np.load(AR / "features_r_r2.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    fam = {g: v for g, v in json.loads((AR / "families_r_r2.json").read_text()).items() if g in KEEP}
    rows = pd.read_csv(AR / "rows_r_r2.csv.gz")
    assert (rows.origin.values == meta.origin.values).all() and (rows.a.values == meta.a.values).all()
    Z = AT.design_noind(A, X, meta, fam, names)
    s4, _, _ = AT.stack_loop(A, Z, meta)
    c4, _ = NS.loop(A_, Z, meta)
    pd.DataFrame({"origin": meta.origin, "a": meta.a, "V4_STACK": s4, "V4_C": c4}).to_csv(OUT / "predictions_v4.csv.gz", index=False, compression="gzip")
    rec = {"finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "predictions_sha256": sha((OUT / "predictions_v4.csv.gz").read_bytes()),
           "families": list(fam)}
    (OUT / "v4_fit_receipt.json").write_text(json.dumps(rec, indent=1))
    return rec


def _within(pr: np.ndarray, y: np.ndarray, grp: np.ndarray) -> float:
    a, b = np.array(pd.Series(pr).rank(), dtype=float), np.array(pd.Series(y).rank(), dtype=float)        # writable copies (pandas 3 returns read-only views)
    for g in (True, False):
        m = grp == g
        if m.any():
            a[m] -= a[m].mean()
            b[m] -= b[m].mean()
    return float(np.corrcoef(a, b)[0, 1])


def score() -> dict:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from app.forecast import inference as INF
    import a1r_attribution as AT
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import rank_obj_a1 as RO
    a = _verify()
    rec = json.loads((OUT / "v4_fit_receipt.json").read_text())
    assert sha((OUT / "predictions_v4.csv.gz").read_bytes()) == rec["predictions_sha256"]
    _, _, meta = RO.inputs()
    P = pd.read_csv(OUT / "predictions.csv.gz").merge(pd.read_csv(OUT / "predictions_v4.csv.gz"), on=["origin", "a"])
    assert len(P) == len(meta)
    d0 = np.load(R / "agg-all-signals-a1/features.npz", allow_pickle=True)
    n0 = list(d0["names"])
    rows = pd.read_csv(AR / "rows_r_r2.csv.gz")
    df = P.assign(y=meta["y"].to_numpy(), sp=rows.store_present.to_numpy(), MOM12_1=d0["X"][:, n0.index("mom12_1")])
    df = df[df.origin.isin(set(L.exposed())) & np.isfinite(df.y)]
    cols = ["V0_STACK", "V0_C", "V3_STACK", "V3_C", "V4_STACK", "V4_C", "MOM12_1"]
    per = {f"ic_{c}": [] for c in cols} | {f"win_{c}": [] for c in cols}
    orgs = []
    for o, g in df.groupby("origin"):
        orgs.append(o)
        for c in cols:
            ok = np.isfinite(g[c].to_numpy())
            per[f"ic_{c}"].append(float(np.corrcoef(g[c][ok].rank(), g.y[ok].rank())[0, 1]))
            per[f"win_{c}"].append(_within(g[c].to_numpy()[ok], g.y.to_numpy()[ok], g.sp.to_numpy()[ok]))
    D = pd.DataFrame(per, index=orgs)

    def stat(v):
        x = v.dropna().to_numpy()
        lo, hi = INF.block_ci_mean(x, 0.95, 26, 4000, seed=SEED)
        return {"mean": float(x.mean()), "ci95": [float(lo), float(hi)]}
    res = {"amendment": a["sha256"], "grade": "POST_HOC, EXPLORATORY_HISTORICAL", "origins": int(len(D)),
           "ic": {c: stat(D[f"ic_{c}"]) for c in cols}, "within_membership_ic": {c: stat(D[f"win_{c}"]) for c in cols},
           "contrasts": {"V4_minus_V0_STACK": stat(D.ic_V4_STACK - D.ic_V0_STACK), "V4_minus_V0_C": stat(D.ic_V4_C - D.ic_V0_C),
                         "V4_minus_V3_STACK": stat(D.ic_V4_STACK - D.ic_V3_STACK), "V4_minus_V3_C": stat(D.ic_V4_C - D.ic_V3_C),
                         "V4_C_minus_MOM": stat(D.ic_V4_C - D.ic_MOM12_1), "V4_STACK_minus_MOM": stat(D.ic_V4_STACK - D.ic_MOM12_1),
                         "within_V4_minus_V0_C": stat(D.win_V4_C - D.win_V0_C), "within_V4_minus_V0_STACK": stat(D.win_V4_STACK - D.win_V0_STACK)}}
    # membership-leakage control
    d1 = np.load(AR / "features_r_r2.npz", allow_pickle=True)
    X1, n1 = d1["X"], list(d1["names"])
    f1 = json.loads((AR / "families_r_r2.json").read_text())
    yr = meta.origin.str[:4].astype(int).to_numpy()
    tr, te = yr <= 2020, yr >= 2022
    m = rows.store_present.to_numpy().astype(int)
    auc = {}
    for name, fams in (("SECTOR_only", ["SECTOR"]), ("EARNINGS_only", ["EARNINGS"]), ("PRICE_only", ["PRICE"]), ("V3_inputs", [g for g in f1]),
                       ("V4_inputs", list(KEEP)), ("V4_nonprice", ["DELIVERY", "ANNOUNCEMENTS", "INSIDER"])):
        fam = {g: f1[g] for g in fams if g in f1}
        if "CONTEXT" not in fam:
            fam["CONTEXT"] = f1["CONTEXT"]
        Z = AT.design_noind(A, X1, meta, fam, n1)
        clf = HistGradientBoostingClassifier(max_iter=150, random_state=0).fit(Z[tr], m[tr])
        auc[name] = float(roc_auc_score(m[te], clf.predict_proba(Z[te])[:, 1]))
    res["membership_auc_test_2022_on"] = auc
    (OUT / "results_v4.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "amend"
    print(json.dumps({"amend": amend, "fit": fit, "score": score}[cmd](), indent=1, default=str))
