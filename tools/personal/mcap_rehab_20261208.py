#!/usr/bin/env python3
"""Workstream C9 (scientific rehabilitation directive, 8 Dec 2026): market-capitalisation validation, second version. The 2 Dec version
(mcap_rehab_20261202.py, results kept unchanged in mcap-rehab-20261202/) re-implemented the REGISTERED split/bonus regexes, which miss most split-text
variants, combined bonus+split purposes and some bonus spellings (RANGE_IV_v1 amendment 1 defects D2-D4, found on 8 Dec). This version reads the
share-count multiplier with the amended parser (range_iv_shadow.share_effect_a1: every EX_DT layout, every observed split/bonus spelling, combined
purposes, duplicates keyed by (ex-date, kind, ratio), source disagreement -> unresolved) on the SAME 30,320 rows and the same reference (the exchange's
own MCAP, 2024-02-05..2026-10-19), reproduces the 2 Dec denominator, and classifies every unknown row and every residual error > 5%:
  MISSING_SHARE_HISTORY     no filed period-end share count, or no raw close at the origin
  CORPORATE_ACTION_UNRESOLVED  an entitlement / consolidation / disagreement in (period end, origin] (never guessed)
  UNIT                      corrected / exchange is within 2% of a power of ten (filed in lakhs/thousands/units)
  CORPORATE_ACTION_DISCREPANCY  the ratio is within 2% of a simple share-count fraction (2, 3, 5, 10, 1/2, ...): a split/bonus the Bc file misses or misdates
  TIMING_ISSUANCE_OR_BUYBACK  the 2 Dec stratum ISSUANCE_OR_BUYBACK_STALE_SHARES (shares changed after the period end: not reconstructable before 2024-02)
  IDENTITY_OR_UNRESOLVED    anything else (a different security's filing, a reporting-basis mix, an unexplained disagreement)
Nothing is fabricated: an unresolved row stays unknown.

    mcap_rehab_20261208.py      -> private research mcap-rehab-20261208/{results.json, rows.csv.gz}"""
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

R = trhome.research()
OUT = R / "mcap-rehab-20261208"
FRACTIONS = (2, 3, 4, 5, 10, 1.5, 2.5, 1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 10, 2 / 3, 0.4)


def classify(row) -> str:
    if not (row.shares_filed > 0) or not (row.raw_close_origin > 0):
        return "MISSING_SHARE_HISTORY"
    if row.unresolved:
        return "CORPORATE_ACTION_UNRESOLVED"
    r = row.corrected_cap / row.exch_cap
    if not np.isfinite(r) or r <= 0:
        return "IDENTITY_OR_UNRESOLVED"
    k = round(np.log10(r))
    if k != 0 and abs(np.log10(r) - k) < np.log10(1.02):
        return "UNIT"
    if any(abs(np.log(r / f)) < np.log(1.02) for f in FRACTIONS):
        return "CORPORATE_ACTION_DISCREPANCY"
    if row.stratum == "ISSUANCE_OR_BUYBACK_STALE_SHARES":
        return "TIMING_ISSUANCE_OR_BUYBACK"
    return "IDENTITY_OR_UNRESOLVED"


def main() -> dict:
    import range_iv_shadow as RV
    df = pd.read_csv(R / "precision-20261126/a2_cap_rows.csv.gz")
    old = json.loads((R / "mcap-rehab-20261202/results.json").read_text())
    mult, unres = [], []
    for s, pe, o in zip(df.symbol, df.shares_pe, df.origin):
        m, u = RV.share_effect_a1(str(s), str(pe), str(o))
        mult.append(m)
        unres.append(u)
    df["share_mult"], df["unresolved"] = mult, unres
    ok = df.shares_filed.notna() & (df.shares_filed > 0) & df.raw_close_origin.notna() & (df.raw_close_origin > 0) & ~df.unresolved
    df["corrected_cap"] = np.where(ok, df.raw_close_origin * df.shares_filed * df.share_mult, np.nan)
    df["abs_err_corrected"] = (df.corrected_cap / df.exch_cap - 1).abs()

    def dist(x):
        x = x.dropna()
        return {"n": int(len(x)), "median": float(x.median()), "p95": float(x.quantile(0.95)), "gt2pct": float((x > 0.02).mean()),
                "gt5pct": float((x > 0.05).mean()), "gt10pct": float((x > 0.10).mean())}
    flag = (~ok) | (df.abs_err_corrected > 0.05)
    df["residual_class"] = None
    df.loc[flag, "residual_class"] = [classify(r) for r in df[flag].itertuples()]
    rc = []
    for o, g in df[ok].groupby("origin"):
        if len(g) > 20:
            rc.append(float(g.corrected_cap.corr(g.exch_cap, method="spearman")))
    res = {"rows": int(len(df)), "denominator_reproduces_2_dec": int(len(df)) == int(old.get("rows", len(df))),
           "coverage_corrected": float(ok.mean()), "unknown_rows": int((~ok).sum()), "unknown_rows_2_dec": int(round((1 - old["coverage_corrected"]) * len(df))),
           "corrected_abs_error": dist(df.abs_err_corrected), "corrected_abs_error_2_dec": old["corrected_abs_error"],
           "residual_classes (unknown or error > 5%)": df.residual_class.value_counts().to_dict(),
           "unknown_by_class": df[~ok].residual_class.value_counts().to_dict(),
           "rank_agreement_with_exchange_median": float(np.median(rc)), "rank_agreement_min": float(np.min(rc)), "origins": len(rc),
           "usable_for_valuation_features": "rows with residual_class null (error <= 5%) and stratum SHARES_OK; UNIT rows only after the unit is confirmed per issuer"}
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "rows.csv.gz", index=False)
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=str))
