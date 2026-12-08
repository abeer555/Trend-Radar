#!/usr/bin/env python3
"""Latest qualified research snapshot (directive Part VIII ss20-21), one logged chain. Writes NO registered journal record:
  1. exchange CM / F&O / Bc files up to the target session: range_iv_shadow.ensure_files (the file sync only; no RANGE_IV_v1 emit, so no midweek record)
  2. MTO, announcements and earnings: refresh_all.py --no-prices-step --skip history journal (the journal step, which issues DIST_RISK_v1, is skipped)
  3. history generation for the target session: history_generation.py refresh --session <D> (qualifies only with a finite ^NSEI close on D; otherwise the
     last qualified generation is kept and the chain stops: the guard is never weakened)
  4. research_snapshot.py run (gated: the model-input gate refuses a snapshot on a hard failure)
  5. A1R2 live rows for the cutoff under tag r2b (the frozen r2 historical inputs of the V4/V5 amendments are never rebuilt); the previous live files are
     archived and the cutoff's live rows installed under the r2 live names; a1r_snapshot.py add
  6. snapshot_compare against the previous served snapshot
Log: research/breadth-incident-20261208/latest-snapshot-<session>.json

    latest_snapshot_20261208.py <session> [--wait-until HH:MM]"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
PY = str(ROOT / "backend/.venv312/bin/python")
IST = ZoneInfo("Asia/Kolkata")
LOG = {}


def step(name, argv, timeout=7200):
    t0 = time.time()
    r = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    LOG[name] = {"rc": r.returncode, "seconds": round(time.time() - t0), "stdout_tail": r.stdout.strip().splitlines()[-6:], "stderr_tail": [x for x in r.stderr.strip().splitlines() if "Warning" not in x][-4:]}
    print(name, LOG[name]["rc"], LOG[name]["seconds"], flush=True)
    return r


def save(session):
    (RES / "breadth-incident-20261208" / f"latest-snapshot-{session}.json").write_text(json.dumps(LOG, indent=1, default=str))


def main() -> int:
    session = sys.argv[1]
    d = dt.date.fromisoformat(session)
    snaps = RES / "research-snapshots"
    # served snapshots only: '<cutoff>__<ts>' (a leading '_' marks dry runs/work dirs, and '_' sorts after digits)
    prev = sorted(p for p in snaps.iterdir() if p.is_dir() and p.name[:1].isdigit() and (p / "manifest.json").exists() and not (p / "SUPERSEDED.json").exists())[-1]
    LOG["started_ist"] = dt.datetime.now(IST).isoformat(timespec="minutes")
    LOG["previous_snapshot"] = prev.name
    # 1. exchange files (retry while not yet published, until 23:30 IST)
    import range_iv_shadow as RV
    while True:
        got = RV.ensure_files(d)
        if (RES / "nse-bhavcopy" / f"{session}.zip").exists():
            LOG["exchange_files"] = {"fetched": got, "cm": True, "fo": (RES / "nse-fo" / f"{session}.csv.gz").exists(), "bc": (RES / "nse-pr" / f"{session}-bc.csv").exists()}
            break
        if dt.datetime.now(IST).time() > dt.time(23, 30):
            LOG["exchange_files"] = {"fetched": got, "cm": False, "stopped": "NOT_PUBLISHED_BY_23:30"}
            save(session)
            return 1
        time.sleep(1200)
    print("exchange", LOG["exchange_files"], flush=True)
    save(session)
    # 2. MTO, announcements, earnings (no journal step)
    step("sync_mto_announcements_earnings", [PY, "tools/personal/refresh_all.py", "--no-prices-step", "--skip", "history", "journal"])
    save(session)
    # 3. history generation (two retries one hour apart if the provider index close is not final)
    for k in range(3):
        r = step(f"history_generation_{k}", [PY, "tools/personal/history_generation.py", "refresh", "--session", session])
        hm = (RES / "history-max").resolve().name
        LOG["history_max_now"] = hm
        if hm.startswith(session):
            break
        save(session)
        if k < 2:
            time.sleep(3600)
    save(session)
    if not (RES / "history-max").resolve().name.startswith(session):
        LOG["outcome"] = f"HISTORY_NOT_QUALIFIED_FOR_{session}: the last qualified generation is kept; no snapshot beyond it"
        save(session)
        return 1
    # 4. gated research snapshot
    r = step("research_snapshot", [PY, "tools/personal/research_snapshot.py", "run"])
    save(session)
    new = sorted(p for p in snaps.iterdir() if p.is_dir() and p.name.startswith(session) and (p / "manifest.json").exists())
    if r.returncode != 0 or not new:
        LOG["outcome"] = "SNAPSHOT_REFUSED_OR_FAILED"
        save(session)
        return 1
    new = new[-1]
    LOG["new_snapshot"] = new.name
    # 5. A1R2 live rows (tag r2b) -> V4 add-on
    r = step("a1r_live_r2b", [PY, "tools/personal/a1r_features.py", "--live", session, "--tag", "r2b"])
    AR = RES / "a1r-20261208"
    if r.returncode == 0:
        arch = AR / f"live-archive-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}"
        arch.mkdir()
        for f in ("features_r_live_r2.npz", "rows_r_live_r2.csv.gz"):
            shutil.copy2(AR / f, arch / f)
            shutil.copy2(AR / f.replace("_r2.", "_r2b."), AR / f)
        LOG["a1r_live_archived_to"] = arch.name
        step("a1r_addon", [PY, "tools/personal/a1r_snapshot.py", "add", str(new)])
    save(session)
    # 6. comparison
    step("compare", [PY, "tools/personal/snapshot_compare_20261208.py", str(prev), str(new)])
    LOG["outcome"] = "SNAPSHOT_WRITTEN"
    LOG["finished_ist"] = dt.datetime.now(IST).isoformat(timespec="minutes")
    save(session)
    return 0


if __name__ == "__main__":
    if "--wait-until" in sys.argv:
        hh, mm = map(int, sys.argv[sys.argv.index("--wait-until") + 1].split(":"))
        while dt.datetime.now(IST).time() < dt.time(hh, mm):
            time.sleep(60)
    raise SystemExit(main())
