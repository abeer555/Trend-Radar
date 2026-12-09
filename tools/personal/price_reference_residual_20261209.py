#!/usr/bin/env python3
"""Size of the small-multiplier residual in the reconstructed panel B (market-data review M, delta round, mandatory M-1; 9 Dec 2026).

Defect: price_reference_20261209.build() confirms a documented split/bonus when |log raw + log M| < log 1.6. For M below about 1.6 that test
passes for almost any raw move, so a duplicated bonus record a few days from the real ex-date is applied on a day the price did not move,
adding a phantom +log M (APTECHT 2023-07-06, NBCC 2017-02-20, VISHAL 2020-12-15). That file and panel_B.npz are hash-pinned by the final
requalification run 2 (98e9385c...), so they are NOT edited; this read-only diagnostic measures the residual on the pinned B.

Candidates: SHARES-class cells (no special or off-panel session in the interval) where B - A = d with 0 < |d| < log 1.6 and the
registered/raw move does not show it (|r_A| < 0.5 |d|). Each is classified against the parsed Bc events of the identity's symbols:
  DUPLICATE_APPLIED   d = log M (within 0.01) of a split/bonus whose same (symbol, kind, M) has another record on a different ex-date within
                      30 days: the M-1 defect (the share change applied twice)
  SINGLE_RECORD       d = log M of a single record on its documented ex-date: the adjustment follows the document; the raw move was weaker
  OTHER               no multiplier match within 0.01: A's return is 0 (A neutralised a split/bonus day by its quantity signature) and B
                      carries the real post-adjustment return (review M delta: the intended effect, not M-1)
Exposure: a training row (origin session i, panel row k) whose 253-session lookback (the longest A1 window, the eligibility window)
contains a cell of row k of the class. Outcome-blind: no label is read.

    price_reference_residual_20261209.py   -> research/release-20261209/price-reference/residual-small-multiplier.json"""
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

REL = trhome.research() / "release-20261209"
PRF = REL / "price-reference"
NAMED = [("APTECHT", "2023-07-06"), ("NBCC", "2017-02-20"), ("VISHAL", "2020-12-15")]
LOOKBACK = 253


def run() -> dict:
    import liquid250_benchmark_20261125 as L
    c = L.ctx()
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    dates = list(bp.dates)
    B = np.load(PRF / "panel_B.npz", allow_pickle=True)["close"]
    acc = json.loads((PRF / "accounting.json").read_text())
    with np.errstate(all="ignore"):
        rA = np.log(bp.close[:, 1:] / bp.close[:, :-1])
        rB = np.log(B[:, 1:] / B[:, :-1])
    both = np.isfinite(rA) & np.isfinite(rB)
    d = np.where(both, rB - rA, 0.0)
    nxt = lambda s: next((k for k, x in enumerate(dates) if x > s), None)   # noqa: E731
    gap = np.zeros(len(dates), bool)
    for s in acc["special_sessions"] + acc["off_panel_regular_sessions"]:
        k = nxt(s)
        if k is not None:
            gap[k] = True
    shares = (np.abs(d) > 1e-9) & ~gap[1:][None, :]
    ph = shares & (np.abs(d) < np.log(1.6)) & (np.abs(rA) < 0.5 * np.abs(d))
    sym = {}
    for a, inf in enumerate(info):
        if row_of[a] >= 0:
            sym.setdefault(int(row_of[a]), inf["symbols"][-1])
    cells = [{"symbol": sym.get(int(k), str(k)), "row": int(k), "session": dates[t + 1], "B_minus_A": float(d[k, t]), "A_log_return": float(rA[k, t])}
             for k, t in zip(*np.where(ph))]
    ev = pd.read_csv(PRF / "events.csv.gz")
    ev = ev[ev.kind.isin(["SPLIT", "BONUS"]) & ev.multiplier.notna()].copy()
    ev["ex"] = pd.to_datetime(ev.ex_date)
    syms = {int(row_of[a]): inf["symbols"] for a, inf in enumerate(info) if row_of[a] >= 0}
    for z in cells:
        x = ev[ev.symbol.isin(syms.get(z["row"], [z["symbol"]]))]
        x = x[(np.log(x.multiplier) - z["B_minus_A"]).abs() < 0.01]
        x = x[(x.ex - pd.Timestamp(z["session"])).dt.days.abs() <= 10]
        if x.empty:
            z["class"] = "OTHER"
            continue
        r = x.iloc[0]
        same = ev[(ev.symbol == r.symbol) & (ev.kind == r.kind) & (np.abs(ev.multiplier - r.multiplier) < 1e-9)]
        other_dates = same[(same.ex != r.ex) & ((same.ex - r.ex).dt.days.abs() <= 30)]
        z["class"] = "DUPLICATE_APPLIED" if len(other_dates) else "SINGLE_RECORD"
        z["event"] = f"{r.symbol} {r.kind} M={r.multiplier:g} ex {r.ex_date}; other records {sorted(set(other_dates.ex_date))}"
    named = {f"{s} {x}": next((z["class"] for z in cells if z["session"] == x and s in syms.get(z["row"], [])), "NOT_FOUND") for s, x in NAMED}
    rows = pd.read_csv(REL / "reconstruction-impact" / "work_A" / "rows.csv.gz", usecols=["origin", "i", "k"])
    exp = rows.origin.isin(set(L.exposed())).to_numpy()
    rk, ri = rows.k.to_numpy(), rows.i.to_numpy()

    def exposure(sel):
        by_row = {}
        for z in sel:
            by_row.setdefault(z["row"], []).append(dates.index(z["session"]))
        hit = np.zeros(len(rows), bool)
        for k, ts in by_row.items():
            m = np.where(rk == k)[0]
            hit[m] = [any(i0 - LOOKBACK < t <= i0 for t in ts) for i0 in ri[m]]
        return {"cells": len(sel), "identities": len(by_row), "training_rows": int(hit.sum()), "share_of_rows": float(hit.mean()),
                "exposed_origin_rows": int(hit[exp].sum()), "max_abs_B_minus_A": max((abs(z["B_minus_A"]) for z in sel), default=0.0)}
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "panel_B_sha256": hashlib.sha256((PRF / "panel_B.npz").read_bytes()).hexdigest(),
           "rule": "SHARES-class cell, 0 < |B-A| < log 1.6, |A return| < 0.5 |B-A|; classified against parsed Bc events",
           "candidate_cells": len(cells), "shares_class_cells_total": int(shares.sum()), "rows_total": int(len(rows)), "exposed_origin_rows_total": int(exp.sum()),
           "named_cases": named, "by_class": {c_: exposure([z for z in cells if z["class"] == c_]) for c_ in ("DUPLICATE_APPLIED", "SINGLE_RECORD", "OTHER")},
           "duplicate_applied_cells": [z for z in cells if z["class"] == "DUPLICATE_APPLIED"],
           # a phantom +log M >= log 1.35 trips the 35% eligibility guard in B for 253 sessions: upper bound on roster rows it can touch
           "eligibility_bound_roster_rows": (lambda I: sum(sum(1 for i in I if dates.index(z["session"]) <= i < dates.index(z["session"]) + LOOKBACK)
                                                           for z in cells if z["class"] == "DUPLICATE_APPLIED" and abs(z["B_minus_A"]) >= np.log(1.35)))(
               sorted(r["i"] for r in json.loads((L.OUT / "issuance.json").read_text())["per_origin"])),
           "cells": sorted(cells, key=lambda z: (z["symbol"], z["session"]))}
    (PRF / "residual-small-multiplier.json").write_text(json.dumps(out, indent=1))
    return {k: v for k, v in out.items() if k != "cells"}


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
