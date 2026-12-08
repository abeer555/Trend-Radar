#!/usr/bin/env python3
"""Workstream B (scientific rehabilitation directive, 8 Dec 2026), step 1: source -> feature -> model lineage of A1's feature families and the exact
mechanism of the store gate. Outcome-blind: no label, prediction or outcome is read.

For every issued benchmark row (TR_LIQ250_BENCHMARK_V2 issuance: the point-in-time liquid-250 roster, eligibility from exchange data only, never from
later survival) it records:
  * the issuer's latest symbol and whether that symbol is in TODAY's 499-name store (store_present);
  * per family, whether the frozen A1 feature matrix has any finite value (observed);
  * per family, whether its RAW SOURCE holds anything for that issuer at all (source_present), which separates
      CODE_GATE         the source has the issuer but A1's code forced the family to missing because the symbol is not in today's store;
      ACQUISITION_GATE  the source was collected per symbol for (roughly) today's store, so a non-store issuer has no file at all;
      ECONOMIC_ABSENCE  the source has the issuer but there was no event in the window (a genuine zero / missing by construction);
      IDENTITY          a renamed issuer whose older symbol holds the data.
Output: private research a1r-20261208/lineage.json and lineage_rows.csv.gz.

    a1r_lineage.py run"""
from __future__ import annotations

import gzip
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
OUT = R / "a1r-20261208"
A1 = R / "agg-all-signals-a1"

LINEAGE = {
    "PRICE": {"source": "exchange CM bhavcopy (all listed securities, daily, held from 2007)", "gate_in_code": None},
    "VOL": {"source": "exchange CM bhavcopy", "gate_in_code": None},
    "SECTOR": {"source": "backend/data/nifty500.csv committed 2026-06-07 (TODAY's index constituents); symbols not in it -> 'Unknown'", "gate_in_code": "today's index file"},
    "DELIVERY": {"source": "exchange MTO files (all securities, daily)", "gate_in_code": None},
    "EARNINGS": {"source": "earnings/records.json.gz from exchange results filings (nse-results-docs; listing per symbol)", "gate_in_code": None},
    "ANNOUNCEMENTS": {"source": "nse-announcements/<SYMBOL>.json.gz (fetched per symbol)", "gate_in_code": "store_syms (today's 499-name store)"},
    "INSIDER": {"source": "news/nse-pit/<SYMBOL>.json.gz (fetched per symbol)", "gate_in_code": "store_syms"},
    "ORDERS": {"source": "order-feasibility-20261125 events (derived from the announcement store)", "gate_in_code": "store_syms"},
}


def run() -> dict:
    import liquid250_benchmark_20261125 as L
    import nse_results_docs_sync as S
    import stack_fwd as SF
    OUT.mkdir(parents=True, exist_ok=True)
    c = L.ctx()
    dates = tuple(c["bp"].dates)
    rows = pd.read_csv(A1 / "rows.csv.gz")
    fam = json.loads((A1 / "families.json").read_text())
    X = np.load(A1 / "features.npz")
    F, names = X["X"], list(X["names"])
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    _, idm, _ = SF.map_frozen_ids(c["info"], c["row_of"], c["bp"].close, {d: k for k, d in enumerate(dates)}, L.load_issued(), tags)
    assert not idm.duplicated(["origin", "a_frozen"]).any() and not idm.duplicated(["origin", "a"]).any(), "identity map not bijective"
    cur = dict(zip(zip(idm.origin, idm.a_frozen), idm.a))
    store = {t[:-3] for t in c["p"].tickers}
    ann = {p.name[:-8] for p in (R / "nse-announcements").glob("*.json.gz")}
    pit = {p.name[:-8] for p in (R / "news" / "nse-pit").glob("*.json.gz")}
    listing = {r["symbol"] for r in S.load_listing()}
    recs = json.loads(gzip.decompress((R / "earnings" / "records.json.gz").read_bytes()))
    rec_syms = {str(r.get("symbol")) for r in recs}
    orders = {e["symbol"] for e in json.loads((R / "order-feasibility-20261125" / "feasibility.json").read_text())["events_all"]}
    nifty = set(pd.read_csv(ROOT / "backend/data/nifty500.csv")["Symbol"].astype(str)) if (ROOT / "backend/data/nifty500.csv").exists() else set()
    out = []
    for n, (o, af) in enumerate(zip(rows.origin, rows.a)):
        a = cur.get((o, int(af)))
        syms = list(c["info"][int(a)]["symbols"]) if a is not None else []
        s_ = syms[-1] if syms else None
        any_sym = lambda pool: bool(pool & set(syms))                                        # noqa: E731  (an older symbol of a renamed issuer counts)
        row = {"origin": o, "a_frozen": int(af), "symbol": s_, "n_symbols": len(syms), "store_present": s_ in store if s_ else False,
               "store_present_any_symbol": any_sym(store),
               "src_ANNOUNCEMENTS": any_sym(ann), "src_INSIDER": any_sym(pit), "src_EARNINGS_listing": any_sym(listing), "src_EARNINGS_records": any_sym(rec_syms),
               "src_ORDERS_events": any_sym(orders), "src_SECTOR": any_sym(nifty)}
        for g, cols in fam.items():
            if g == "CONTEXT":
                continue
            jj = [names.index(f) for f in cols]
            row[f"obs_{g}"] = bool(np.isfinite(F[n, jj]).any())
        out.append(row)
    df = pd.DataFrame(out)
    df.to_csv(OUT / "lineage_rows.csv.gz", index=False)
    exposed = set(L.exposed())
    df["exposed"] = df.origin.isin(exposed)
    res = {"rows": int(len(df)), "rows_mapped": int(df.symbol.notna().sum()), "issuers": int(df.symbol.nunique()),
           "store_present_rows": float(df.store_present.mean()), "store_present_by_year": df.groupby(df.origin.str[:4]).store_present.mean().round(3).to_dict(),
           "lineage": LINEAGE, "by_family": {}}
    for g in ("SECTOR", "DELIVERY", "EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS"):
        src = {"SECTOR": "src_SECTOR", "DELIVERY": None, "EARNINGS": "src_EARNINGS_records", "ANNOUNCEMENTS": "src_ANNOUNCEMENTS", "INSIDER": "src_INSIDER", "ORDERS": "src_ORDERS_events"}[g]
        d = {}
        for flag, sub in df.groupby("store_present"):
            k = "store_present" if flag else "store_absent"
            d[k] = {"rows": int(len(sub)), "observed": float(sub[f"obs_{g}"].mean())}
            if src:
                d[k]["source_has_issuer"] = float(sub[src].mean())
                d[k]["observed_given_source"] = float(sub.loc[sub[src], f"obs_{g}"].mean()) if sub[src].any() else None
        res["by_family"][g] = d
    res["store_absent_but_source_has_issuer"] = {g: int((~df.store_present & df[src]).sum()) for g, src in
                                                (("ANNOUNCEMENTS", "src_ANNOUNCEMENTS"), ("INSIDER", "src_INSIDER"), ("EARNINGS", "src_EARNINGS_records"), ("ORDERS", "src_ORDERS_events"))}
    res["renamed_store_issuers_with_older_symbol"] = int((~df.store_present & df.store_present_any_symbol).sum())
    (OUT / "lineage.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
