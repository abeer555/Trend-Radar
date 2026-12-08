#!/usr/bin/env python3
"""ORDERS source freshness (release directive of 9 Dec 2026, Part V s14): re-run the UNCHANGED ORDER_Q0 extraction (order_feasibility_20261125.main)
on the CURRENT held announcement and earnings stores into a SEPARATE folder (research/release-20261209/orders-refresh/). The registered input
research/order-feasibility-20261125/feasibility.json is never written.

    orders_refresh_20261209.py run       -> orders-refresh/feasibility.json
    orders_refresh_20261209.py compare   -> orders-refresh/compare.json (original vs refreshed events; outcome-free)"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
import order_feasibility_20261125 as OF  # noqa: E402

NEW = OF.RES / "release-20261209" / (sys.argv[2] if len(sys.argv) > 2 else "orders-refresh")


def run() -> int:
    OF.OUT = NEW
    return OF.main()


def compare() -> dict:
    old = json.loads((OF.RES / "order-feasibility-20261125" / "feasibility.json").read_text())["events_all"]
    new = json.loads((NEW / "feasibility.json").read_text())["events_all"]
    key = lambda e: (e["symbol"], e["first_avail"])  # noqa: E731
    o, n = {key(e): e["z"] for e in old}, {key(e): e["z"] for e in new}
    cutoff = max(e["first_avail"] for e in old)
    common = set(o) & set(n)
    out = {"original_events": len(o), "refreshed_events": len(n), "original_last": cutoff, "refreshed_last": max(e["first_avail"] for e in new),
           "common": len(common), "z_identical_common": sum(abs(o[k] - n[k]) < 1e-12 for k in common),
           "z_changed_common": sorted([(k[0], k[1], o[k], n[k]) for k in common if abs(o[k] - n[k]) >= 1e-12]),
           "only_original": sorted(set(o) - set(n)), "only_refreshed_up_to_original_last": sorted(k for k in set(n) - set(o) if k[1] <= cutoff),
           "new_after_original_last": sorted([(k[0], k[1], n[k]) for k in set(n) - set(o) if k[1] > cutoff])}
    (NEW / "compare.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    r = {"run": run, "compare": compare}[sys.argv[1]]()
    print(json.dumps(r, indent=1, default=str) if isinstance(r, dict) else r)
