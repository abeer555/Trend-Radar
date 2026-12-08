#!/usr/bin/env python3
"""Decomposition of the reconstructed price representation's materiality into its three economic corrections (release directive of 9 Dec 2026,
Part IV s12: 'do not combine these effects into one opaque correction'). Outcome-blind; under the frozen materiality protocol (0c97e1c0…).

Per return cell on the feature calendar, d = log R_B - log R_A is attributed (as in price_reference_20261209) to exactly one class:
  SPECIAL   a recovered special session lies between the two panel sessions
  OFFPANEL  a held regular session missing from the provider-index calendar lies between them (CLOCKFIX class, measured 25 Nov 2026)
  SHARES    everything else: documented split/bonus multipliers, quantity-inferred share changes, and the residual (71 cells)
Variant V_c applies ONLY class c's corrections to A (log-additive, so the three variants partition B exactly):
  close_Vc = A_close * exp(cumsum over the identity's panel sessions of d * [class == c])
Each variant is built through A1's unchanged feature code (as reconstruction_impact_20261209) and compared with A on M1-M3 and eligibility.

    reconstruction_decompose_20261209.py run    -> research/release-20261209/reconstruction-impact/decomposition.json"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
REL = RES / "release-20261209"
OUT = REL / "reconstruction-impact"


def run() -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import reconstruction_impact_20261209 as RI
    import stack_fwd as SF
    from app.forecast import panelfeat as PF
    from app.forecast import pitroster as PR
    prot = json.loads((REL / "materiality-protocol.json").read_text())
    cA = L.ctx()
    bpA = cA["bp"]
    dates = list(bpA.dates)
    B = np.load(REL / "price-reference" / "panel_B.npz", allow_pickle=True)["close"]
    acc = json.loads((REL / "price-reference" / "accounting.json").read_text())
    special, off = acc["special_sessions"], acc["off_panel_regular_sessions"]
    with np.errstate(all="ignore"):
        rA = np.log(bpA.close[:, 1:] / bpA.close[:, :-1])
        rB = np.log(B[:, 1:] / B[:, :-1])
    d = np.where(np.isfinite(rA) & np.isfinite(rB), rB - rA, 0.0)
    nxt = lambda s: next((k for k, x in enumerate(dates) if x > s), None)   # noqa: E731
    sp_col, off_col = np.zeros(len(dates), bool), np.zeros(len(dates), bool)
    for s in special:
        k = nxt(s)
        if k is not None:
            sp_col[k] = True
    for s in off:
        k = nxt(s)
        if k is not None:
            off_col[k] = True
    cls = np.full(d.shape, "SHARES", dtype=object)
    cls[:, off_col[1:]] = "OFFPANEL"
    cls[:, sp_col[1:]] = "SPECIAL"
    # roster rows per origin, once (eligibility flips for every variant)
    iss = json.loads((L.OUT / "issuance.json").read_text())
    roster_rows = {r["i"]: [int(cA["row_of"][a]) for a in PR.roster_at(cA["V"], r["i"], liquid_top=L.TOP, min_observed=L.MIN_OBS)["members"] if cA["row_of"][a] >= 0]
                   for r in iss["per_origin"]}
    tags = iss["issued"]
    frozen, _, _ = SF.map_frozen_ids(cA["info"], cA["row_of"], bpA.close, {x: k for k, x in enumerate(dates)}, L.load_issued(), tags)
    wA = OUT / "work_A"
    XA = np.load(wA / "features.npz", allow_pickle=True)
    names = list(XA["names"])
    mA = pd.read_csv(wA / "rows.csv.gz")
    fam = json.loads((wA / "families.json").read_text())
    ZA, _ = A.design(XA["X"], mA, fam, names, list(fam))
    exp = set(L.exposed())
    sel = mA.origin.isin(exp).to_numpy()
    models = {}
    for study, jdir, h in (("STACK_FWD_v1", "stack-fwd", "1ba5b2d964f147d8"), ("STACK_FWD_v2", "stack-fwd-v2", "75ee1fa759ba87fb")):
        models[study] = pickle.loads(next((RES / jdir / "models").glob(f"{h}*.pkl")).read_bytes())

    def design(X, meta, study):
        if study.endswith("v2"):
            keep = [j for j, nm in enumerate(names) if nm not in fam.get("INSIDER", [])]
            f2 = {g: v for g, v in fam.items() if g != "INSIDER"}
            return A.design(X[:, keep], meta, f2, [names[j] for j in keep], list(f2))[0]
        return A.design(X, meta, fam, names, list(fam))[0]

    out = {"protocol_sha256": prot["sha256"], "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "cells_by_class": {c: int(((np.abs(d) > 1e-9) & (cls == c)).sum()) for c in ("SPECIAL", "OFFPANEL", "SHARES")}, "variants": {}}
    orig = (L.ctx, L.OUT, L.load_issued)
    for c in ("SPECIAL", "OFFPANEL", "SHARES"):
        dc = np.where(cls == c, d, 0.0)
        lvl = np.concatenate([np.zeros((d.shape[0], 1)), np.cumsum(dc, axis=1)], axis=1)
        close = np.where(np.isfinite(bpA.close), bpA.close * np.exp(lvl), np.nan)
        f = np.where(np.isfinite(close) & np.isfinite(bpA.close), close / bpA.close, 1.0)
        bpV = dataclasses.replace(bpA, close=close, open=bpA.open * f, high=bpA.high * f, low=bpA.low * f)
        bfV = PF.compute(bpV)
        cV = {**cA, "bp": bpV, "bf": bfV}
        momV = np.full((len(cA["info"]), len(dates)), np.nan)
        ok = cA["row_of"] >= 0
        momV[ok] = bfV["X"]["mom63"][cA["row_of"][ok]]
        issV = json.loads(json.dumps(iss))
        for r in issV["per_origin"]:
            mem = PR.roster_at(cA["V"], r["i"], liquid_top=L.TOP, min_observed=L.MIN_OBS)
            r["asof_breadth_mom63"] = PR.peer_breadth(momV, mem)
        dV = OUT / f"issuance_{c}"
        dV.mkdir(exist_ok=True)
        (dV / "issuance.json").write_text(json.dumps(issV))
        (dV / "issuance.npz").write_bytes((L.OUT / "issuance.npz").read_bytes())
        wV = RI._build(c, cV, frozen, dV)
        L.ctx, L.OUT, L.load_issued = orig
        XV = np.load(wV / "features.npz", allow_pickle=True)
        mV = pd.read_csv(wV / "rows.csv.gz")
        ZV, _ = A.design(XV["X"], mV, fam, names, list(fam))
        pv = [i for i, nm in enumerate(names) if nm in fam["PRICE"] + fam["VOL"]]
        m1 = float((np.abs(ZA[:, pv] - ZV[:, pv]) > 0.05).any(axis=1).mean())
        flips = sum(int((cA["bf"]["eligible"][rows, i] != bfV["eligible"][rows, i]).sum()) for i, rows in roster_rows.items())
        tot = sum(len(r) for r in roster_rows.values())
        m3 = {}
        for study, mdl in models.items():
            za, zv = design(XA["X"], mA, study), design(XV["X"], mV, study)
            sa = 0.5 * (A.rpred(mdl["ridge"], za[sel]) + mdl["gbt"].predict(za[sel]))
            sv = 0.5 * (A.rpred(mdl["ridge"], zv[sel]) + mdl["gbt"].predict(zv[sel]))
            df = pd.DataFrame({"o": mA.origin[sel].to_numpy(), "a": sa, "b": sv})
            rho = np.array([g.a.rank().corr(g.b.rank()) for _, g in df.groupby("o")])
            top = np.array([len(set(g.nlargest(20, "a").index) & set(g.nlargest(20, "b").index)) for _, g in df.groupby("o")])
            m3[study] = {"median_spearman": float(np.median(rho)), "share_lt_0.95": float((rho < 0.95).mean()), "mean_top20": float(top.mean()),
                         "mean_abs_score_change_pp": float(np.mean(np.abs(sa - sv)))}
        out["variants"][c] = {"M1_share_rows": m1, "M2_flip_share": flips / tot, "M2_flips": flips, "M3": m3}
        print(c, json.dumps(out["variants"][c]), flush=True)
    (OUT / "decomposition.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    print(json.dumps({"run": run}[sys.argv[1]](), indent=1))
