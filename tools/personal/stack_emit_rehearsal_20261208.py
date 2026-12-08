#!/usr/bin/env python3
"""End-to-end rehearsal of the AMENDED STACK_FWD v1/v2 emit on real data (breadth incident, 8 Dec 2026). Nothing live is written:
  - the study's OUT (journal, models, work, receipts) is a disposable copy under research/breadth-incident-20261208/rehearsal-<ts>/ (models copied read-only)
  - the amendment is a DRAFT written into that folder (the registered docs/ file is not created here)
  - the clock is set to Friday 2026-12-04 20:00 IST (before the next open), so the grade logic runs as on a real Friday
The real data context, A1 feature build, live breadth, input gate and frozen model run unchanged. The written records are then compared with an
independent reconstruction: the preserved 4 Dec build with the as-of breadth set, scored by the same frozen model (incident.json's counterfactual).
Output: rehearsal.json in that folder."""
from __future__ import annotations

import datetime as dt
import json
import pickle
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
INC = RES / "breadth-incident-20261208"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


class FakeDT(dt.datetime):
    NOW = dt.datetime(2026, 12, 4, 20, 0, tzinfo=IST).astimezone(dt.timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.NOW if tz is None or tz == dt.timezone.utc else cls.NOW.astimezone(tz)


def expected(study_dir: str, jdir: str, a_order) -> dict:
    import agg_all_signals_a1 as A
    src = INC / "issued-20261204-work" / study_dir
    d = np.load(src / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(src / "rows.csv.gz")
    fam = json.loads((src / "families.json").read_text())
    live = (meta["origin"] == "2026-12-04").to_numpy()
    X[live, names.index("asof_breadth")] = json.loads((INC / "incident.json").read_text())["live_sessions"][-1]["reference"]
    Z, _ = A.design(X, meta, fam, names, list(fam))
    recs = [json.loads(l)["body"] for l in (RES / jdir / "predictions.ndjson").read_text().splitlines() if l.strip()]
    h = next(r["model_sha256"] for r in recs if r.get("origin") == "2026-12-04" and r.get("kind") == "FORECAST")
    m = pickle.loads((RES / jdir / "models" / f"{h}.pkl").read_bytes())
    s = 0.5 * (A.rpred(m["ridge"], Z[live]) + m["gbt"].predict(Z[live]))
    return dict(zip(meta.loc[live, "a"].astype(int), s))


def main() -> int:
    import stack_fwd as V1
    import stack_fwd_v2 as V2
    only = sys.argv[1]                                   # v1 | v2: one study per process, as in production (A1 monkeypatches module state)
    base = INC / f"rehearsal-{sys.argv[2]}"
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "clock": FakeDT.NOW.isoformat(), "studies": {}}
    for mod, name, jdir, sdir in ((V1, "STACK_FWD_v1", "stack-fwd", "stack-fwd-v1"), (V2, "STACK_FWD_v2", "stack-fwd-v2", "stack-fwd-v2")):
        if not name.endswith(only):
            continue
        T = base / jdir
        (T / "models").mkdir(parents=True)
        for f in (RES / jdir / "models").iterdir():
            shutil.copy2(f, T / "models" / f.name)
        mod.OUT = T
        mod.dt = types.SimpleNamespace(datetime=FakeDT, date=dt.date, timezone=dt.timezone, timedelta=dt.timedelta)
        if name.endswith("v1"):
            mod.AMEND2 = base / "draft-stack-fwd-v1-amendment-2.json"
            mod.amend2()
            am = mod.amendment2()
        else:
            mod.AMEND_V2 = base / "draft-stack-fwd-v2-amendment-1.json"
            mod.amend()
            am = mod.amendment()
        t0 = time.time()
        r = mod.emit()
        secs = time.time() - t0
        bodies = [json.loads(l)["body"] for l in (T / "predictions.ndjson").read_text().splitlines() if l.strip()] if (T / "predictions.ndjson").exists() else []
        fc = [b for b in bodies if b.get("kind") == "FORECAST"]
        comp = [b for b in bodies if b.get("kind") == "ISSUE_COMPLETE"]
        rec = [json.loads(l) for l in (T / "input-gate-receipts.ndjson").read_text().splitlines() if l.strip()]
        exp = expected(sdir, jdir, None)
        got = {int(b["a"]): b["stack_pp"] for b in fc}
        common = sorted(set(exp) & set(got))
        diff = [abs(exp[a] - got[a]) for a in common]
        out["studies"][name] = {"emit": r, "seconds": round(secs, 1), "draft_amendment_sha256": am["sha256"], "records": len(fc), "issue_complete": len(comp),
                                "grade": comp[0]["grade"] if comp else None, "gate": {"status": rec[-1]["status"], "hard": rec[-1]["hard_failures"],
                                                                                       "warnings": [{k: v for k, v in w.items() if k != "detail"} | ({"detail": w["detail"]} if w["check"].startswith("ROWS_") else {}) for w in rec[-1]["warnings"]]},
                                "asof_breadth": comp[0]["inputs"]["asof_breadth"] if comp else None,
                                "vs_independent_reconstruction": {"common_rows": len(common), "only_rehearsal": sorted(set(got) - set(exp)), "only_reconstruction": sorted(set(exp) - set(got)),
                                                                  "max_abs_diff_pp": max(diff) if diff else None},
                                "models_index_unchanged": json.loads((T / "models" / "index.json").read_text()) == json.loads((RES / jdir / "models" / "index.json").read_text())}
        print(name, json.dumps(out["studies"][name], default=str)[:1500], flush=True)
    (base / f"rehearsal-{only}.json").write_text(json.dumps(out, indent=1, default=str))
    print("written", base / f"rehearsal-{only}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
