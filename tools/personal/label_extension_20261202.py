#!/usr/bin/env python3
"""Workstream F: matured H20 labels for the weekly research origins AFTER the frozen issuance (TR_LIQ250_BENCHMARK_V2 ends 2026-10-19). The 407-origin
benchmark is NOT changed; this is a separately versioned extension (LIQ250_EXT_20261202).

Maturity: an origin is admitted only if its 20th regular session after the next open (tradingcal.planned_window) is a held, final exchange session.
Endpoint: the RANGE_IV_v1 scorer (raw open of the first regular session after the origin -> raw close of the 20th, x the share multiplier of documented
splits/bonuses; an entitlement-type action leaves the row UNRESOLVED). This equals TR_LIQ250_BENCHMARK_V2's PRICE_RETURN on ordinary windows; v2's richer
corporate-action reconciliation is NOT reproduced, so extension labels are flagged EXT_SCORER and never pooled silently with v2.
Roster: the as-of liquid roster at the origin (pitroster.roster_at with the benchmark's TOP / MIN_OBS), names with an exchange close at the origin.

Exposure (frozen BEFORE any value is computed, recorded in the output):
  2026-10-26  EXPOSED: inspected on 26 Nov 2026 by fresh_origin_check_20261126.py (market median +9.2%, STACK IC -0.065)
  2026-11-02  UNEXPOSED, matured at the 1 Dec 2026 close; role RESERVED: no statistic is computed or shown here; usable only inside a future
              pre-registered batch (a single origin has an IC standard error of about 0.065 and cannot confirm or refute increments of 0.01)
This tool prints counts and hashes only, never an outcome value or a metric.

    label_extension_20261202.py run"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
OUT = R / "label-extension-20261202"
ROLES = {"2026-10-26": "EXPOSED (fresh_origin_check_20261126, 26 Nov 2026)", "2026-11-02": "RESERVED_UNEXPOSED (no statistic computed; future pre-registered batch only)"}


def run() -> dict:
    import liquid250_benchmark_20261125 as L
    import range_iv_shadow as RV
    from app.forecast import pitroster as PR
    OUT.mkdir(parents=True, exist_ok=True)
    cal = RV.cal()
    c = L.ctx()
    dates = list(c["bp"].dates)
    held = {f.stem for f in (R / "nse-bhavcopy").glob("2*.zip")}
    frozen_last = max(L.exposed())
    rows, summary = [], {}
    d = dt.date.fromisoformat(frozen_last) + dt.timedelta(days=1)
    candidates = []
    while d <= dt.date.fromisoformat(dates[-1]):
        if d.weekday() == 0 and d.isoformat() in dates:                   # the frozen grid's weekday (Monday origins)
            candidates.append(d.isoformat())
        d += dt.timedelta(days=1)
    for o in candidates:
        win = cal.planned_window(dt.date.fromisoformat(o), 20)
        ent, ext = str(win["entry"]), str(win["exit"])
        if ext not in held:
            summary[o] = {"status": "NOT_MATURED", "exit": ext}
            continue
        i = dates.index(o)
        ros = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
        mem = [int(a) for a in ros["members"] if c["row_of"][a] >= 0 and np.isfinite(c["bp"].close[c["row_of"][a], i])]
        e, x = RV.cm_frame(ent), RV.cm_frame(ext)
        n_ok = n_unres = n_missing = 0
        for a in mem:
            s = c["info"][a]["symbols"][-1]
            y, status = np.nan, "MISSING_EXCHANGE_ROW"
            if s in e.index and s in x.index:
                mult, unres = RV.share_effect(s, ent, ext)
                if unres:
                    status = "UNRESOLVED_ENTITLEMENT"
                    n_unres += 1
                else:
                    y = math.expm1(math.log(float(x.loc[s, "close"]) * mult / float(e.loc[s, "open"]))) * 100
                    status = "RESOLVED"
                    n_ok += 1
            else:
                n_missing += 1
            rows.append({"origin": o, "ident": c["info"][a]["ident"], "symbol": s, "entry": ent, "exit": ext, "y_pp": y, "status": status, "scorer": "EXT_SCORER_RANGE_IV_V1",
                         "exposure_role": ROLES.get(o, "UNCLASSIFIED")})
        summary[o] = {"status": "MATURED", "entry": ent, "exit": ext, "roster": len(mem), "resolved": n_ok, "unresolved": n_unres, "missing": n_missing, "role": ROLES.get(o, "UNCLASSIFIED")}
    df = pd.DataFrame(rows)
    f = OUT / "labels-extension.csv.gz"
    df.to_csv(f, index=False, compression="gzip")
    rec = {"kind": "LABEL_EXTENSION", "version": "LIQ250_EXT_20261202", "frozen_issuance_ends": frozen_last, "origins": summary,
           "labels_sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "note": "counts only; no outcome value or metric was printed or computed by this tool"}
    (OUT / "receipt.json").write_text(json.dumps(rec, indent=1, sort_keys=True))
    return rec


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
