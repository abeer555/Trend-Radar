#!/usr/bin/env python3
"""Real-data rehearsal of the STACK_FWD v1/v2 emit under the release of 9 Dec 2026 (eligibility amendment + announcement view). Nothing live is written:
  - the study's OUT is a disposable folder research/release-20261209/rehearsal-<ts>/<journal>/ (models copied)
  - every amendment the emit needs is a DRAFT written into that folder (the registered docs/ files are not created here)
  - the clock is Tue 2026-12-08 20:00 IST, the latest held session (grade PILOT by the registered rule; the mechanics are those of a Friday)
The real data context, A1 feature build, live breadth, population module, input gate and frozen model run unchanged. Checked afterwards:
  issued rows == the independent eligibility reference's eligible set for 2026-12-08; excluded rows recorded with reasons; the gate QUALIFIED with no
  ROWS_INELIGIBLE warning; live feature ranks taken over the issued rows only; the announcement view CURRENT.
    stack_emit_rehearsal_20261209.py <v1|v2> <ts>"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import time
import types
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
REL = RES / "release-20261209"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ORIGIN = "2026-12-08"


class FakeDT(dt.datetime):
    NOW = dt.datetime(2026, 12, 8, 20, 0, tzinfo=IST).astimezone(dt.timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.NOW if tz is None or tz == dt.timezone.utc else cls.NOW.astimezone(tz)


def main() -> int:
    import ann_legacy_view as AV
    only, base = sys.argv[1], REL / f"rehearsal-{sys.argv[2]}"
    ref = json.loads((REL / "eligibility_reference.json").read_text())["live"][ORIGIN]
    ref_inel = {x["symbol"] for x in ref["ineligible"]}
    if only == "v1":
        import stack_fwd as mod
        jdir = "stack-fwd"
    else:
        import stack_fwd_v2 as mod
        jdir = "stack-fwd-v2"
    T = base / jdir
    (T / "models").mkdir(parents=True)
    for f in (RES / jdir / "models").iterdir():
        shutil.copy2(f, T / "models" / f.name)
    mod.OUT = T
    mod.dt = types.SimpleNamespace(datetime=FakeDT, date=dt.date, timezone=dt.timezone, timedelta=dt.timedelta)
    if only == "v1":
        mod.AMEND2, mod.AMEND3 = base / "draft-v1-amendment-2.json", base / "draft-v1-amendment-3.json"
        mod.amend2()
        FakeDT.NOW += dt.timedelta(seconds=1)
        mod.amend3()
        am_pop = mod.amendment3()
    else:
        mod.AMEND_V2, mod.AMEND2_V2 = base / "draft-v2-amendment-1.json", base / "draft-v2-amendment-2.json"
        mod.amend()
        FakeDT.NOW += dt.timedelta(seconds=1)
        mod.amend2()
        am_pop = mod.amendment2()
    FakeDT.NOW += dt.timedelta(seconds=1)
    view = AV.status()
    t0 = time.time()
    r = mod.emit()
    secs = time.time() - t0
    bodies = [json.loads(x)["body"] for x in (T / "predictions.ndjson").read_text().splitlines() if x.strip()]
    fc = [b for b in bodies if b.get("kind") == "FORECAST"]
    comp = [b for b in bodies if b.get("kind") == "ISSUE_COMPLETE"]
    rec = [json.loads(x) for x in (T / "input-gate-receipts.ndjson").read_text().splitlines() if x.strip()]
    pop = comp[0]["inputs"]["population"] if comp else {}
    excl = {v["symbol"] for v in (pop.get("excluded") or {}).values()}
    w = T / "work"
    meta = pd.read_csv(w / "rows.csv.gz")
    live = (meta["origin"] == ORIGIN).to_numpy()
    out = {"emit": r, "seconds": round(secs, 1), "clock": FakeDT.NOW.isoformat(), "announcement_view": view, "draft_population_amendment_sha256": am_pop["sha256"],
           "records": len(fc), "grade": comp[0]["grade"] if comp else None, "population": {k: v for k, v in pop.items() if k != "excluded"},
           "excluded": {v["symbol"]: v["reasons"] for v in (pop.get("excluded") or {}).values()},
           "excluded_equals_reference_ineligible": excl == ref_inel, "issued_equals_reference_eligible": len(fc) == ref["ref_eligible"],
           "live_rows_in_build": int(live.sum()),
           "gate": {"status": rec[-1]["status"], "hard": rec[-1]["hard_failures"], "warnings": sorted({x["check"] for x in rec[-1]["warnings"]})},
           "asof_breadth": comp[0]["inputs"]["asof_breadth"] if comp else None,
           "rank_pct_range": [min(b["stack_rank_pct"] for b in fc), max(b["stack_rank_pct"] for b in fc)] if fc else None,
           "models_index_unchanged": json.loads((T / "models" / "index.json").read_text()) == json.loads((RES / jdir / "models" / "index.json").read_text())}
    (base / f"rehearsal-{only}.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
