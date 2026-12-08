#!/usr/bin/env python3
"""Outcome-free impact of the announcement-view staleness (9 Dec 2026): A1 ANNOUNCEMENTS features at the live origins computed from the 19 Nov
per-symbol files (what the registered live path read) and from the extended view (ann_legacy_view.py --into); historical rows (<= 2026-10-19) must
be identical.   ann_view_impact_20261209.py <extended-view-dir>   -> research/release-20261209/ann_view_impact.json"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend")); sys.path.insert(0, str(ROOT / "tools/personal"))
import liquid250_benchmark_20261125 as L  # noqa: E402
from app.forecast import announce as AN  # noqa: E402
from app.forecast import pitroster as PR  # noqa: E402


def main(ext: Path, base: Path | None = None) -> dict:
    c = L.ctx()
    bp = c["bp"]
    dates = tuple(bp.dates)
    tick_ns = tuple(t.split("#")[0] + ".NS" for t in bp.tickers)
    store_syms = {t[:-3] for t in c["p"].tickers}
    old = AN.compute(bp, AN.load_events(base or (L.RES / "nse-announcements"), tick_ns, dates))
    new = AN.compute(bp, AN.load_events(ext, tick_ns, dates))
    hist = dates.index("2026-10-19")
    out = {"historical_identical_through_2026-10-19": {f: bool(np.array_equal(old[f][:, : hist + 1], new[f][:, : hist + 1], equal_nan=True)) for f in AN.NEW_FEATURES}, "live": {}}
    for o in ("2026-11-20", "2026-11-27", "2026-12-04", "2026-12-08"):
        if o not in dates:
            continue
        i = dates.index(o)
        mem = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)["members"]
        rows = [int(c["row_of"][a]) for a in mem if c["row_of"][a] >= 0 and bp.tickers[c["row_of"][a]].split("#")[0] in store_syms]
        rec = {"store_rows": len(rows)}
        for f in AN.NEW_FEATURES:
            a, b = old[f][rows, i], new[f][rows, i]
            fa, fb = np.isfinite(a), np.isfinite(b)
            nz_a, nz_b = (fa & (a != 0)).mean(), (fb & (b != 0)).mean()
            diff = fa & fb & (np.abs(a - b) > 1e-12)
            rec[f] = {"finite_old": float(fa.mean()), "finite_new": float(fb.mean()), "nonzero_old": float(nz_a), "nonzero_new": float(nz_b), "rows_changed": int(diff.sum() + (fa != fb).sum())}
        out["live"][o] = rec
    p = L.RES / "release-20261209" / "ann_view_impact.json"
    p.write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None), indent=1))
