#!/usr/bin/env python3
"""Workstream C: market-capitalisation rehabilitation. The FUND proxy (precision-20261126 A2) carried the provider-ADJUSTED price (dividend re-basing) and
period-end shares; this computes the corrected quantity on the same 30,320 rows (2024-02-05..2026-10-19, where the exchange MCAP reference exists):
  corrected = raw exchange close at the origin x shares at the period end x the share-count multiplier of splits/bonuses with ex-date in (period end, origin]
(range_iv_shadow.share_effect over the exchange PR Bc files; an entitlement action -> UNKNOWN, never guessed). Issuance and buybacks between the period end
and the origin are NOT reconstructable from the filings: they remain as measured error (stratum ISSUANCE_OR_BUYBACK_STALE_SHARES), never invented.
Compared against the exchange's own MCAP (issue size x close) per row; rank agreement per origin. No study is refitted.

    mcap_rehab_20261202.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402
from exdate import parse_ex_date  # noqa: E402

R = trhome.research()
OUT = R / "mcap-rehab-20261202"


def main() -> dict:
    import datetime as dt
    import range_iv_shadow as RV
    df = pd.read_csv(R / "precision-20261126/a2_cap_rows.csv.gz")
    # the exchange PR Bc events, read ONCE (range_iv_shadow.share_effect re-reads every file per call); the same regexes and rules
    ev: dict[str, set] = {}
    for f in sorted((R / "nse-pr").glob("*-bc.csv")):
        try:
            bc = pd.read_csv(f, dtype=str)
        except Exception:      # noqa: BLE001
            continue
        bc.columns = [x.strip() for x in bc.columns]
        for r in bc.itertuples():
            try:
                ex = parse_ex_date(r.EX_DT)
            except (ValueError, AttributeError):
                continue
            ev.setdefault(str(r.SYMBOL).strip(), set()).add((ex, str(r.PURPOSE)))

    def effect(symbol: str, a: str, b: str):
        m, unres = 1.0, False
        for ex, purpose in sorted(ev.get(symbol, ())):
            if not (a < ex <= b):
                continue
            x, y = RV.MULT[0].search(purpose), RV.MULT[1].search(purpose)
            if x:
                m *= float(x.group(1)) / float(x.group(2))
            elif y:
                m *= (float(y.group(1)) + float(y.group(2))) / float(y.group(2))
            elif RV.ENTITLE.search(purpose):
                unres = True
        return m, unres
    mult, unres = [], []
    for s, pe, o in zip(df.symbol, df.shares_pe, df.origin):
        m, u = effect(s, str(pe), str(o))
        mult.append(m)
        unres.append(u)
    df["share_mult"], df["unresolved"] = mult, unres
    ok = df.shares_filed.notna() & (df.shares_filed > 0) & df.raw_close_origin.notna() & (df.raw_close_origin > 0) & ~df.unresolved
    df["corrected_cap"] = np.where(ok, df.raw_close_origin * df.shares_filed * df.share_mult, np.nan)
    df["err_corrected"] = df.corrected_cap / df.exch_cap - 1
    df["abs_err_corrected"] = df.err_corrected.abs()

    def dist(x):
        x = x.dropna()
        return {"n": int(len(x)), "median": float(x.median()), "p90": float(x.quantile(0.9)), "p95": float(x.quantile(0.95)),
                "gt2pct": float((x > 0.02).mean()), "gt5pct": float((x > 0.05).mean()), "gt10pct": float((x > 0.10).mean())}
    res = {"rows": int(len(df)), "coverage_corrected": float(ok.mean()), "unknown_entitlement_rows": int(df.unresolved.sum()),
           "proxy_abs_error": dist(df.abs_err), "corrected_abs_error": dist(df.abs_err_corrected),
           "by_stratum": {st: {"proxy": dist(g.abs_err), "corrected": dist(g.abs_err_corrected)} for st, g in df.groupby("stratum")}}
    rc = []
    for o, g in df[ok].groupby("origin"):
        if len(g) > 20:
            rc.append({"origin": o, "proxy_rank_corr": float(g.est_cap.corr(g.exch_cap, method="spearman")), "corrected_rank_corr": float(g.corrected_cap.corr(g.exch_cap, method="spearman"))})
    r = pd.DataFrame(rc)
    res["rank_agreement_with_exchange"] = {"proxy_median": float(r.proxy_rank_corr.median()), "corrected_median": float(r.corrected_rank_corr.median()),
                                           "proxy_min": float(r.proxy_rank_corr.min()), "corrected_min": float(r.corrected_rank_corr.min()), "origins": int(len(r))}
    res["note"] = ("corrected = raw close x period-end shares x split/bonus multiplier; remaining error is mostly issuance/buybacks after the period end and unit/identity "
                   "mismatches in the filed share count (not reconstructable without date-effective share records before 2024-02)")
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "rows.csv.gz", index=False)
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    return res


if __name__ == "__main__":
    r = main()
    print(json.dumps({k: r[k] for k in ("rows", "coverage_corrected", "unknown_entitlement_rows", "proxy_abs_error", "corrected_abs_error", "rank_agreement_with_exchange")}, indent=1))
    print({k: (round(v["proxy"]["median"], 4), round(v["corrected"]["median"], 4), round(v["proxy"]["gt5pct"], 3), round(v["corrected"]["gt5pct"], 3)) for k, v in r["by_stratum"].items()})
