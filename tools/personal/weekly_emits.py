#!/usr/bin/env python3
"""One manual command for the weekly prospective emits that follow the scheduled Friday refresh (they are NOT scheduled: the owner's permission covers only the
refresh LaunchAgent and its bounded retry). Runs, in the registered order, each in a fresh process:

    range_iv_shadow.py emit -> range_iv_shadow.py score -> stack_fwd.py emit -> rev_fwd.py emit -> stack_fwd_v2.py emit

Each tool keeps its own guards (stale inputs refused, duplicates refused, grade decided against the entry open); this wrapper changes no method, threshold or
record. It only classifies each step's own JSON answer (WROTE / ALREADY / REFUSED / ERROR), refuses to start while the scheduled refresh holds its lock (the
emits read the history store the refresh writes), and with --wait re-runs the chain at most MAX_ROUNDS times, POLL apart, while refused steps remain and the
issuance deadline (next regular open minus 45 minutes, the scheduler's own window) has not passed. Every invocation appends one line to
private-data/research/weekly-emits-log.ndjson.

    weekly_emits.py run [--wait]      weekly_emits.py status"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
PY = ROOT / "backend/.venv312/bin/python"
TOOLS = ROOT / "tools/personal"
RESEARCH = trhome.research()
LOG = RESEARCH / "weekly-emits-log.ndjson"
LOCK = RESEARCH / ".weekly-emits.lock"
REFRESH_LOCK = RESEARCH / ".scheduled-refresh.lock"
STEPS = (("range_iv_shadow.py", "emit"), ("range_iv_shadow.py", "score"), ("stack_fwd.py", "emit"), ("rev_fwd.py", "emit"), ("stack_fwd_v2.py", "emit"))
STATUS = (("shadow_run.py", "status"), ("range_iv_shadow.py", "status"), ("stack_fwd.py", "status"), ("rev_fwd.py", "status"), ("stack_fwd_v2.py", "status"))
MAX_ROUNDS = 8
POLL = dt.timedelta(minutes=30)
EMIT_LATEST_START_BEFORE_OPEN = dt.timedelta(minutes=40)   # the emit studies' own deadline is the next regular open (not open - 45 min, which is DIST_RISK_v1's)
STEP_TIMEOUT_S = 45 * 60
RETRYABLE_HINTS = ("STALE_INPUTS", "not yet published", "not yet", "EMPTY_ROSTER", "LOCKED", "INPUT_GATE_FAILED", "ANNOUNCEMENT_VIEW_STALE", "COVERAGE_INSUFFICIENT")   # a gate refusal may clear after a source re-sync; GATE_CHANGED / AMENDMENT_REQUIRED are permanent
# an ERROR step is retried in the next bounded round unless its stderr shows a PERMANENT scientific or configuration failure (a contract that does not
# verify, scoring blocked by a missing amendment, a refused stale/mismatched input table): those stop the chain, never loop
PERMANENT_ERROR_HINTS = ("does not verify", "scoring BLOCKED", "SECTOR_TABLE_MISMATCH", "refusing a REAL", "does not match the registration",
                         "amendment hash", "amendment 2 hash", "amendment parent", "amendment 2 parent", "registration hash", "IDENTITY_UNRESOLVED", "LABEL_REKEY_FAILED",
                         "amendment 1 hash", "amendment 1 parent", "amendment 3 hash", "amendment 3 parent", "population: roster-with-close",
                         "eligibility explanation disagrees", "AMENDMENT_FILE_MISSING", "AMENDMENT_NOT_ANCHORED", "AMENDMENT_NOTE_DUPLICATE", "AMENDMENT_ALREADY_ANCHORED")


def last_json(text: str) -> dict | None:
    for line in reversed([l for l in text.splitlines() if l.strip()]):
        try:
            v = json.loads(line)
            return v if isinstance(v, dict) else None
        except ValueError:
            continue
    return None


def classify(rc: int, out: dict | None, cmd: str) -> str:
    if rc != 0 or out is None:
        return "ERROR"
    if cmd == "score":
        return "WROTE" if out.get("scored", 0) else "NOTHING_DUE"                 # range_iv_shadow score returns {"scored": n}
    if out.get("receipt") == "MISMATCH":
        return "REFUSED"                                                            # range_iv_shadow: the issue did not complete against its eligible population
    if (out.get("records_written") or 0) > 0:
        return "WROTE"
    reason = str(out.get("reason", ""))
    if "already issued" in reason:
        return "ALREADY"
    return "REFUSED"


def retryable(step: dict) -> bool:
    if step["class"] == "ERROR":
        return not permanent_error(step)
    return step["class"] == "REFUSED" and any(h in str(step.get("reason", "")) for h in RETRYABLE_HINTS)


def permanent_error(step: dict) -> bool:
    """only the exception line (the last stderr line) is read: source lines in a traceback (e.g. 'am = amendment()') never match (ops review 8 Dec 2026)."""
    tail = [str(x) for x in (step.get("stderr_tail") or []) if str(x).strip()]
    return step["class"] == "ERROR" and bool(tail) and any(h in tail[-1] for h in PERMANENT_ERROR_HINTS)


def subprocess_runner(tool: str, cmd: str) -> tuple[int, str, str]:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("refusing a REAL emit inside a test: pass a fake runner")
    import procgroup
    rc, out, err, _ = procgroup.run_group([str(PY), str(TOOLS / tool), cmd], STEP_TIMEOUT_S, cwd=str(ROOT))
    return rc, out, err


CAPTURE = ("stack_fwd_secondary.py", "capture")         # ancillary (analysis note 1 of STACK_FWD_v1): never changes a step, an outcome or the exit code
CAPTURE_TIMEOUT_S = 600


def capture_runner(tool: str, cmd: str) -> tuple[int, str, str]:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("refusing a REAL capture inside a test: pass a fake capture runner")
    import procgroup
    rc, out, err, _ = procgroup.run_group([str(PY), str(TOOLS / tool), cmd], CAPTURE_TIMEOUT_S, cwd=str(ROOT))
    return rc, out, err


def post_chain_capture(runner=capture_runner) -> dict:
    """after the emit chain (whatever its outcome): bind and preserve the issue-time comparators of STACK_FWD_v1's secondary analysis. Any failure is
    recorded here and nowhere else: it never alters the chain's steps, outcome, retries or exit code."""
    try:
        rc, so, se = runner(*CAPTURE)
        j = last_json(so) or {}
        return {"rc": rc, "result": j.get("result"), "captured": j.get("captured"), "refused": j.get("refused"),
                **({"stderr_tail": se.strip().splitlines()[-2:]} if rc != 0 and se else {})}
    except Exception as e:                                  # noqa: BLE001
        return {"rc": None, "error": f"{type(e).__name__}: {e}"[:300]}


def run_chain(runner=subprocess_runner) -> list[dict]:
    out = []
    for tool, cmd in STEPS:
        rc, so, se = runner(tool, cmd)
        j = last_json(so)
        step = {"step": f"{tool} {cmd}", "rc": rc, "class": classify(rc, j, cmd), "reason": (j or {}).get("reason"), "origin": (j or {}).get("origin"),
                "records_written": (j or {}).get("records_written"), "grade": (j or {}).get("grade")}
        if step["class"] == "ERROR":
            step["stderr_tail"] = se.strip().splitlines()[-3:] if se else []
        out.append(step)
    return out


def deadline_for(now: dt.datetime) -> dt.datetime:
    """latest moment a new round may START: the next regular open after the weekly origin minus EMIT_LATEST_START_BEFORE_OPEN (each tool grades itself)."""
    import scheduled_refresh as SR
    cal = SR.load_calendar(refresh=False)
    exp = cal.last_final_session(now.astimezone(IST))
    return cal.open_after(exp) - EMIT_LATEST_START_BEFORE_OPEN


def append_log(entry: dict, log: Path | None = None) -> None:
    log = log or LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True, default=str) + "\n")


def _sleep(seconds: float) -> None:
    import time
    time.sleep(seconds)


def refresh_running() -> bool:
    if not REFRESH_LOCK.exists():
        return False
    with open(REFRESH_LOCK, "a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
            return False
        except OSError:
            return True


def run(wait: bool = False, runner=subprocess_runner, now_fn=lambda: dt.datetime.now(IST), deadline: dt.datetime | None = None, capture=None) -> dict:
    now = now_fn()
    entry = {"kind": "WEEKLY_EMITS", "started_ist": now.isoformat(timespec="minutes"), "wait": wait, "pid": os.getpid(), "rounds": []}
    if refresh_running():
        entry.update(outcome="REFUSED_REFRESH_RUNNING", reason="the scheduled refresh holds its lock (it may be waiting to retry); the emits read the store it writes: run again after it ends")
        append_log(entry)
        return entry
    RESEARCH.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            entry.update(outcome="REFUSED_CONCURRENT", reason="another weekly_emits run is in progress")
            append_log(entry)
            return entry
        dl = deadline or deadline_for(now)
        entry["deadline_ist"] = dl.isoformat(timespec="minutes")
        cap = capture if capture is not None else (post_chain_capture if runner is subprocess_runner else None)
        if cap is not None:                                                 # PRE-chain: recover a capture missed last week before an emit overwrites the workspace
            append_log({"kind": "COMPARATOR_CAPTURE", "stage": "pre_chain", "started_ist": entry["started_ist"], **cap()})
        for k in range(MAX_ROUNDS):
            if k > 0 and refresh_running():                                    # a refresh started while this chain waited (e.g. the Saturday slot): stop, never run during it
                entry["outcome"] = "STOPPED_REFRESH_STARTED"
                break
            steps = run_chain(runner)
            entry["rounds"].append({"round": k + 1, "at_ist": now_fn().isoformat(timespec="minutes"), "steps": steps})
            pending = [s for s in steps if retryable(s)]
            permanent = [s["step"] for s in steps if permanent_error(s)]
            if permanent:
                entry["permanent_errors"] = permanent            # recorded; the OTHER studies' retryable steps are still retried (scoring never gates issuance)
                if not pending:
                    entry["outcome"] = "ERROR"
                    break
            if not pending:
                good = all(s["class"] in ("ALREADY", "NOTHING_DUE") or (s["class"] == "WROTE" and (s["grade"] in (None, "PROSPECTIVE") or s["step"].endswith(" score")))
                           for s in steps)
                refused = [s["step"] for s in steps if s["class"] == "REFUSED"]
                late = [s["step"] for s in steps if s["class"] == "WROTE" and s["grade"] not in (None, "PROSPECTIVE") and not s["step"].endswith(" score")]
                entry["outcome"] = "COMPLETE" if good else ("INCOMPLETE_REFUSED_NOT_RETRYABLE" if refused else "INCOMPLETE_NOT_PROSPECTIVE")
                if refused or late:
                    entry["attention"] = {"refused_not_retryable": refused, "written_not_prospective": late}
                break
            if k == MAX_ROUNDS - 1:
                continue                                                          # last round: no sleep before INCOMPLETE_ROUNDS_EXHAUSTED
            nxt = now_fn() + POLL
            if not wait or nxt >= dl:
                transient = any(s["class"] == "ERROR" for s in pending)
                entry["outcome"] = ("ERROR" if transient or entry.get("permanent_errors") else "INCOMPLETE_REFUSED") if not wait else "INCOMPLETE_DEADLINE"
                break
            while now_fn() < nxt:
                _sleep(min(60.0, (nxt - now_fn()).total_seconds()))
        else:
            entry["outcome"] = "INCOMPLETE_ROUNDS_EXHAUSTED"
        entry["final"] = {s["step"]: s["class"] for s in entry["rounds"][-1]["steps"]}
        append_log(entry)                                                   # the chain's own line first: a capture failure or kill cannot lose it
        if cap is not None:                                                 # still under the emit lock; the emits have all returned
            entry["comparator_capture"] = cap() if not refresh_running() else {"rc": None, "result": "SKIPPED: a refresh holds its lock"}
            append_log({"kind": "COMPARATOR_CAPTURE", "stage": "post_chain", "started_ist": entry["started_ist"], **entry["comparator_capture"]})
        return entry


def status(runner=subprocess_runner) -> dict:
    out = {}
    for tool, cmd in STATUS:
        rc, so, _ = runner(tool, cmd)
        try:
            out[tool] = json.loads(so)
        except ValueError:
            out[tool] = last_json(so) or {"rc": rc}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run", "status"))
    ap.add_argument("--wait", action="store_true", help="re-run refused steps every 30 minutes until the issuance deadline (bounded)")
    a = ap.parse_args()
    if a.cmd == "run":
        import procgroup
        procgroup.REGISTRY = RESEARCH / ".procgroups"
        reaped = [r for r in procgroup.reap_orphans() if r["action"] != "KEPT_OWNER_ALIVE"]
        if reaped:
            append_log({"kind": "ORPHANS_RECONCILED", "at_ist": dt.datetime.now(IST).isoformat(timespec="minutes"), "groups": reaped})
    out = run(wait=a.wait) if a.cmd == "run" else status()
    print(json.dumps(out, indent=1, default=str))
    return 0 if a.cmd == "status" or out.get("outcome") == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
