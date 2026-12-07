#!/usr/bin/env python3
"""Workstream C (owner-authorised targeted repair, post-consolidation directive): the 181 issuer-periods whose earlier-public STANDALONE result filing was
never collected (the collector's consolidated-first rule), during a window that covered at least one benchmark origin (precision-20261126/a1_affected_rows).

Acquisition: 185 standalone documents fetched with the existing collector's conduct into a SEPARATE store (nse-results-docs-repair-20261202/, own manifest);
the original document store and earnings/records.json.gz are NOT modified.
Selection at each historical cutoff: earnings.compute keeps, per (security, basis, period), the latest version KNOWN at each session, and quarter_features
works on what is known; adding the recovered standalone records therefore makes a standalone result count from its own publication time, and a later
consolidated filing replaces it only from the consolidated filing's publication (the as-of rule of precision_checks_20261126.asof_select).
Impact: A1 EARNINGS features (8) recomputed with the original records and with original + recovered records on the A1 panel, compared on every frozen
benchmark row (origin x issuer): cells newly available, newly missing, revised; rows and origins affected; benchmark (exposed) rows affected.
Output: filing-repair-20261202/ (records-recovered.json.gz, impact.json, changed_cells.csv.gz). EXPLORATORY: no model is refitted here.

    filing_repair_20261202.py targets | fetch | impact"""
from __future__ import annotations

import gzip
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
REPAIR = R / "nse-results-docs-repair-20261202"
OUT = R / "filing-repair-20261202"


def impact() -> dict:
    import liquid250_benchmark_20261125 as L
    import nse_results_docs_sync as S
    from app.forecast import earnings as EA
    OUT.mkdir(parents=True, exist_ok=True)
    listing = {r["seqNumber"]: r for r in S.load_listing()}
    rec_new = EA.load_records(REPAIR, listing)
    usable = [r for r in rec_new if EA.usable(r)]
    (OUT / "records-recovered.json.gz").write_bytes(gzip.compress(json.dumps(rec_new, default=str).encode()))
    recs = json.loads(gzip.decompress((R / "earnings" / "records.json.gz").read_bytes()))
    c = L.ctx()
    dates = tuple(c["bp"].dates)
    tick = tuple(t.split("#")[0] + ".NS" for t in c["bp"].tickers)                # A1's own convention (agg_all_signals_a1.stage_features: tick_ns over the exchange panel)
    ea0, cov0 = EA.compute(recs, tick, dates)
    ea1, cov1 = EA.compute(recs + rec_new, tick, dates)
    rows = pd.read_csv(R / "agg-all-signals-a1/rows.csv.gz")
    # the frozen issuer ids of rows.csv.gz are NOT today's panel ids (new listings renumber issuers): map every frozen (origin, a) to the current id through
    # stack_fwd.map_frozen_ids, bijectively (data-integrity review: indexing today's info with frozen ids hit a different issuer for 1,002 of 1,362 rows)
    import stack_fwd as SF
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    _, idm, _ = SF.map_frozen_ids(c["info"], c["row_of"], c["bp"].close, {d: k for k, d in enumerate(dates)}, L.load_issued(), tags)
    assert not idm.duplicated(["origin", "a_frozen"]).any() and not idm.duplicated(["origin", "a"]).any(), "identity map not bijective"
    cur = dict(zip(zip(idm.origin, idm.a_frozen), idm.a))
    tix = {t: k for k, t in enumerate(tick)}
    res = {"documents_recovered": len(rec_new), "documents_usable": len(usable), "issuer_periods_targeted": 181,
           "records_original": len(recs), "records_recovered_sha256": hashlib.sha256((OUT / "records-recovered.json.gz").read_bytes()).hexdigest()}
    out = []
    exposed = set(L.exposed())
    for o, a_frozen, i in zip(rows.origin, rows.a, rows.i):
        a = cur.get((o, int(a_frozen)))
        if a is None:
            continue
        s_ = c["info"][int(a)]["symbols"][-1]
        k = int(c["row_of"][int(a)])                                              # A1 indexes features by the issuer's exchange-panel row
        if k < 0:
            continue
        v0 = np.array([ea0[f][k, i] for f in EA.FEATURES])
        v1 = np.array([ea1[f][k, i] for f in EA.FEATURES])
        f0, f1 = np.isfinite(v0), np.isfinite(v1)
        na, nm = int((~f0 & f1).sum()), int((f0 & ~f1).sum())
        rv = int((f0 & f1 & (np.abs(np.where(f0 & f1, v0 - v1, 0)) > 1e-12)).sum())
        if na or nm or rv:
            out.append({"origin": o, "a": int(a_frozen), "a_current": int(a), "symbol": s_, "newly_available": na, "newly_missing": nm, "revised": rv, "exposed": o in exposed})
    ch = pd.DataFrame(out)
    ch.to_csv(OUT / "changed_cells.csv.gz", index=False)
    res.update(rows_changed=int(len(ch)), cells_newly_available=int(ch.newly_available.sum()) if len(ch) else 0, cells_newly_missing=int(ch.newly_missing.sum()) if len(ch) else 0,
               cells_revised=int(ch.revised.sum()) if len(ch) else 0, origins_changed=int(ch.origin.nunique()) if len(ch) else 0,
               exposed_benchmark_rows_changed=int(ch.exposed.sum()) if len(ch) else 0,
               exposed_rows_total=int(rows.origin.isin(exposed).sum()), by_year=ch.groupby(ch.origin.str[:4]).size().to_dict() if len(ch) else {},
               census_expectation="precision-20261126 a1: 1,362 issued rows (1.4%) lacked a public filing, 8.0% of 2019 rows",
               note="rows changed = frozen grid rows whose A1 EARNINGS features differ once the recovered standalone filings are known from their publication")
    (OUT / "impact.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
    return res


def targets() -> list[str]:
    """the standalone filings (listing seqNumbers) of the 181 issuer-periods of precision-20261126/a1_affected_rows.csv.gz (185 documents)."""
    import nse_results_docs_sync as S
    aff = pd.read_csv(R / "precision-20261126/a1_affected_rows.csv.gz")
    key = set(map(tuple, aff[["symbol", "period_end"]].drop_duplicates().values))
    return sorted(r["seqNumber"] for r in S.load_listing() if (r["symbol"], r["toDate"]) in key and r["consolidated"] != "Consolidated")


def fetch() -> dict:
    """the collector's own conduct (honest User-Agent, pacing, stop on refusals, immutable manifest), into the SEPARATE repair store only."""
    import nse_results_docs_sync as S
    seqs = set(targets())
    S.DOCS = REPAIR
    S.pilot_rows = lambda rs: [r for r in rs if r["seqNumber"] in seqs]
    return S.collect(phase="all")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "impact"
    out = {"targets": lambda: {"documents": len(targets()), "seqs": targets()}, "fetch": fetch, "impact": impact}[cmd]()
    print(json.dumps(out, indent=1, default=str))
