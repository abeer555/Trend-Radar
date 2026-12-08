#!/usr/bin/env python3
"""Real-data regression checks of the price reconstruction for every case market-data reviewer M named (9 Dec 2026). Expected values come from the raw
exchange closes; B's daily log return is taken between the two named panel sessions.   -> research/release-20261209/price-reference/checks.json"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import liquid250_benchmark_20261125 as L  # noqa: E402
import price_reference_20261209 as P  # noqa: E402

CASES = [  # (symbol, from_session, to_session, expected log return or None, max |log| when expected is None, finding)
    ("CAMS", "2025-12-04", "2025-12-05", math.log(775.7 * 5 / 3956.7), None, "1 ISO ex-date"),
    ("CAMS", "2025-05-09", "2025-05-12", None, 0.3, "1 no phantom adjustment on the swapped date"),
    ("RELIANCE", "2025-01-31", "2025-02-03", math.log(1245.9 / 1265.1), None, "2 chain through the 2025-02-01 special session"),
    ("HAL", "2023-09-28", "2023-09-29", None, 0.3, "3 duplicated Bc record"),
    ("INOXWIND", "2024-05-23", "2024-05-24", None, 0.3, "3 duplicated Bc record"),
    ("NDL", "2022-03-23", "2022-03-24", None, 0.3, "3 duplicated Bc record"),
    ("HDFCGOLD", "2020-03-25", "2020-03-26", None, 0.3, "3 Bc split with no price change"),
    ("DEEPAKNTR", "2014-06-19", "2014-06-20", math.log(96.25 * 10 / 904.75), None, "4 bonus + split, both legs"),
    ("TECHM", "2015-03-18", "2015-03-19", None, 0.3, "4 bonus + abbreviated split"),
    ("DVL", "2021-08-04", "2021-08-05", math.log(281.05 / 300.75), None, "5 event of another company's symbol"),
]


def main() -> dict:
    c = L.ctx()
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    dates = list(bp.dates)
    B = np.load(P.OUT / "panel_B.npz", allow_pickle=True)["close"]
    rows = {}
    for a, inf in enumerate(info):
        if row_of[a] >= 0:
            for s in inf["symbols"]:
                rows.setdefault(s, []).append(int(row_of[a]))
    out = []
    for sym, d0, d1, exp, cap, why in CASES:
        r = None
        i0 = max(k for k, x in enumerate(dates) if x <= d0)          # nearest panel sessions on either side (holidays)
        i1 = min(k for k, x in enumerate(dates) if x >= d1)
        for k in rows.get(sym, []):
            if np.isfinite(B[k, i0]) and np.isfinite(B[k, i1]):
                r = float(np.log(B[k, i1] / B[k, i0]))
                break
        ok = r is not None and (abs(r - exp) < 0.005 if exp is not None else abs(r) < cap)
        out.append({"symbol": sym, "from": d0, "to": d1, "B_log_return": r, "expected": exp, "max_abs": cap, "finding": why, "ok": ok})
    with np.errstate(all="ignore"):
        rA = np.log(bp.close[:, 1:] / bp.close[:, :-1])
        rB = np.log(B[:, 1:] / B[:, :-1])
    big_a, big_b = np.abs(rA) > 0.7, np.abs(rB) > 0.7
    res = {"cases": out, "all_ok": all(x["ok"] for x in out), "cells_abs_log_gt_0.7": {"A": int(big_a.sum()), "B": int(big_b.sum()),
           "B_not_in_A": int((big_b & ~big_a).sum())},
           "B_nan_where_A_finite": int((np.isnan(B) & np.isfinite(bp.close)).sum())}
    (P.OUT / "checks.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
