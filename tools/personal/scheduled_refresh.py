#!/usr/bin/env python3
"""Weekly recurring refresh for the confirmation stream (authorised by the owner on 21-22 Nov 2026; installed as a user LaunchAgent by tools/personal/schedule_install.py). It calls the EXISTING command
`./trendradar refresh --yes-contact-yahoo` and adds only the decision of WHETHER the weekly origin can still be recorded as a genuine forecast:

  * the weekly origin is the LAST REGULAR (Monday-Friday, not an exchange holiday) session of an ISO week (backend/app/forecast/tradingcal.py; a holiday Friday makes Thursday the origin); a run may START from the
    moment that session is final (16:00 IST) until the latest moment a run can still FINISH MARGIN minutes before the next regular session's open (09:15 IST): the latest start is open - MARGIN - RUN_BUDGET;
  * outside that window the origin is MISSED: nothing is fetched, nothing is recorded, nothing is backdated; every closed weekly origin that is neither in the journal nor already accounted gets its own
    `ORIGIN_MISSED` line in the log (a wake after several weeks accounts for each of them; a retry adds nothing: the origin is the key);
  * the issuance deadline (open - MARGIN) is passed to the refresh in TR_ISSUE_DEADLINE_UTC and enforced again at the journal write (shadow_run emit refuses to write after it), so a refresh that runs past its budget
    cannot produce a late record; the run then ends NOT_RECORDED and the origin is accounted MISSED;
  * a midweek wake (the latest final session is not the last regular session of its week) never creates a midweek origin.
Every invocation appends lines to private-data/research/scheduled-refresh-log.ndjson. The Mac being asleep at the scheduled time means launchd starts the job at wake: the same rules then decide. The schedule is in the
Mac's LOCAL time; the decision is always in IST, and a local zone other than IST is logged as a warning (the job would then fire at another IST time, still safely inside the same decision rules)."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402
from app.forecast import tradingcal as TC          # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
MARGIN = dt.timedelta(minutes=45)                  # the record must be written at least this long before the next open
RUN_BUDGET = dt.timedelta(minutes=150)             # the refresh took 118 min on Fri 4 Dec 2026 (scan 65, earnings 29, history 17, journal 6); 150 leaves slack (latest start Mon 06:00); a run that could not finish in time is not started
FIRST_ORIGIN = dt.date(2026, 11, 20)               # the first strictly prospective origin of the confirmation stream (preregistration-confirm-dist-v1.json)
HOME = trhome.root()                    # fail-closed single root (trhome.py)
RESEARCH = HOME / "private-data/research"
LOG = RESEARCH / "scheduled-refresh-log.ndjson"
LOCK = RESEARCH / ".scheduled-refresh.lock"
PY = ROOT / "backend/.venv312/bin/python"
LAUNCHER = ROOT / "trendradar"

# Bounded in-window retry (owner authorisation recorded 2 Dec 2026, after the 27 Nov 2026 failure: one truncated provider batch left the scan at 472/500 < 95% and nothing retried).
# The 95% guard, the window, the deadline and the journal are unchanged: a failed data step is retried, at most MAX_ATTEMPTS refreshes per weekly origin (counted from the log,
# so a restarted process cannot exceed it), each retry only if it can still START before the latest start; the app is restarted while the job waits.
MAX_ATTEMPTS = 5
RETRY_DELAYS = (dt.timedelta(minutes=30), dt.timedelta(hours=2), dt.timedelta(hours=6), dt.timedelta(hours=12))
POLL_SECONDS = 60.0


def attempts_logged(origin: str, log: Path | None = None) -> int:
    """attempts STARTED for this origin (an ATTEMPT_STARTED line is written before each refresh, so a process killed mid-attempt still counts)."""
    return sum(1 for e in read_log(log) if e.get("kind") == "ATTEMPT_STARTED" and e.get("origin") == origin)


def failure_class(res: dict, proc=None) -> str:
    """what failed, from the refresh's own status (sync-status.json) and exit code; never from an outcome."""
    steps = res.get("steps") or {}
    if res.get("outcome") == "RECORDED":
        return "NONE"
    if res.get("timed_out"):
        return "TIMEOUT"
    if res.get("status_stale"):
        return "STATUS_NOT_WRITTEN"                      # the refresh exited before recording its steps (app running, lock held, crash): nothing is known, so it is retried
    if res.get("refresh_rc") == 3:
        return "PROVIDER_NOT_FINAL_OR_DEGRADED"          # refresh_scan.py: the benchmark lacked the session or a universe-wide failure; nothing was scored
    if steps.get("prices") in ("FAILED", "STALE") or not steps:
        return "PRICES"                                  # the scan failed its 95% guard, could not publish, or did not reach the expected session
    if steps.get("history") == "STALE":
        return "HISTORY"
    if res.get("dist_origin_recorded") and not res.get("finished_inside_window"):
        return "LATE_FINISH"
    return "JOURNAL_OR_OTHER"


def retryable(res: dict) -> bool:
    """a data-availability failure is retried; a deterministic one (the journal step failing on fresh inputs, a late finish) is not."""
    return failure_class(res) in ("PROVIDER_NOT_FINAL_OR_DEGRADED", "PRICES", "HISTORY", "STATUS_NOT_WRITTEN", "TIMEOUT")


def _refresh(argv: list[str], env: dict, timeout: float):
    """the refresh in its own process group (procgroup.run_group): a timeout or a SIGTERM of this job terminates every descendant."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("refusing the REAL refresh inside a test: patch scheduled_refresh._refresh")          # fail closed (2 Dec 2026 incident)
    import procgroup
    rc, out, err, timed_out = procgroup.run_group(argv, timeout, env=env)
    return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err, timed_out=timed_out)


def _run_emits(timeout: float) -> int:
    """the existing weekly emit chain (weekly_emits.py run --wait) as its own process group; returns its exit code (0 = every emit PROSPECTIVE or already issued)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("refusing the REAL weekly emits inside a test: patch scheduled_refresh._run_emits")
    import procgroup
    rc, _, _, _ = procgroup.run_group([str(PY), str(ROOT / "tools/personal/weekly_emits.py"), "run", "--wait"], timeout, cwd=str(ROOT))
    return rc


EMIT_TIMEOUT_SLACK = dt.timedelta(minutes=60)


def emit_stage(origin: str, cal, now: dt.datetime) -> dict:
    """after the refresh (whatever its outcome) or on a later wake: run the emit chain if any of the four emit studies is still PENDING for this origin and its
    window is open. State is read from the studies' own journals before and after (never from a receipt)."""
    import weekly_emits as WE
    import weekly_state as WS
    o = dt.date.fromisoformat(origin)
    before = WS.state(o, now=now, research=RESEARCH, cal=cal)
    out = {"kind": "WEEKLY_STATE", "origin": origin, "before": {k: v["state"] for k, v in before["studies"].items()}}
    latest = cal.open_after(o) - WE.EMIT_LATEST_START_BEFORE_OPEN
    if not before["emits_pending"]:
        out["emit_stage"] = "NOTHING_PENDING"
    elif now >= latest:
        out["emit_stage"] = "WINDOW_CLOSED"
    else:
        out["emits_rc"] = _run_emits((latest - now + EMIT_TIMEOUT_SLACK).total_seconds())
        out["emit_stage"] = "RAN"
    after = WS.state(o, now=dt.datetime.now(IST), research=RESEARCH, cal=cal)
    out["after"] = {k: v["state"] for k, v in after["studies"].items()}
    out["all_prospective"] = after["all_prospective"]
    append_log(out)
    return out


def _sleep(seconds: float) -> None:
    import time
    time.sleep(seconds)


def wait_until(target: dt.datetime) -> None:
    """wall-clock wait in short steps (a sleeping Mac suspends monotonic timers; the deadline is re-checked by the caller after waking)."""
    while True:
        left = (target - dt.datetime.now(IST)).total_seconds()
        if left <= 0:
            return
        _sleep(min(POLL_SECONDS, left))


def load_calendar(refresh: bool = False) -> TC.Calendar:
    """the stored exchange calendar (refreshed first when asked; a failed refresh keeps the stored one); the weekday rule when none exists."""
    if refresh and not os.environ.get("PYTEST_CURRENT_TEST"):              # never the network inside a test
        try:
            import nse_calendar_sync as CS
            CS.run()
        except Exception:       # noqa: BLE001
            pass
    return TC.load_default() or TC.WEEKDAY_ONLY


def window(origin: dt.date, cal: TC.Calendar) -> dict:
    opened = cal.open_after(origin)
    deadline = opened - MARGIN
    return {"entry_open": opened, "deadline": deadline, "latest_start": deadline - RUN_BUDGET}


def decide(now: dt.datetime, recorded_origins: set[str], cal: TC.Calendar | None = None) -> dict:
    """pure decision. RUN | SKIP | MISSED with a reason; `now` is any aware datetime."""
    cal = cal or TC.WEEKDAY_ONLY
    n = now.astimezone(IST)
    exp = cal.last_final_session(n)
    origin = cal.week_origin(exp)
    w = window(exp, cal)
    out = {"now_ist": n.isoformat(timespec="minutes"), "expected_session": exp.isoformat(), "weekday": exp.strftime("%A"), "week_origin": origin.isoformat() if origin else None,
           "calendar_covers_next_open": cal.covers(w["entry_open"].date()), "entry_open_ist": w["entry_open"].isoformat(timespec="minutes"), "deadline_ist": w["deadline"].isoformat(timespec="minutes"),
           "latest_start_ist": w["latest_start"].isoformat(timespec="minutes")}
    if origin != exp:
        late = origin is not None and origin > exp
        return {**out, "decision": "SKIP", "reason": (f"the latest final session ({exp.isoformat()}, {out['weekday']}) is not the last regular session of its week ({origin.isoformat() if origin else 'none'} is still to come): a midweek origin is never created"
                                                      if late else "the week has no regular session")}
    if exp.isoformat() in recorded_origins:
        return {**out, "decision": "SKIP", "reason": f"the weekly origin {exp.isoformat()} is already in the distribution journal"}
    if n >= w["latest_start"]:
        return {**out, "decision": "MISSED", "reason": f"the entry open ({out['entry_open_ist']}) is too close or has passed (a run started after {w['latest_start'].strftime('%a %H:%M')} IST cannot finish in time): a record now could not be prospective, so nothing is fetched or recorded"}
    return {**out, "decision": "RUN", "reason": "inside the window: the session is final and the next entry open is still far enough ahead"}


def week_origins(first: dt.date, upto: dt.date, cal: TC.Calendar) -> list[dt.date]:
    """the weekly origins (last regular session of each ISO week) from the week of `first` up to and including `upto`."""
    out, monday = [], first - dt.timedelta(days=first.weekday())
    while monday <= upto:
        o = cal.week_origin(monday)
        if o is not None and first <= o <= upto:
            out.append(o)
        monday += dt.timedelta(days=7)
    return out


def recorded_origins(journal: Path | None = None) -> set[str]:
    p = (journal or RESEARCH / "shadow") / "distribution-forecasts.ndjson"
    out: set[str] = set()
    try:
        for line in p.read_text().splitlines():
            b = json.loads(line)["body"]
            if b.get("kind") == "DIST_PREDICTION" and b.get("evidence_grade") == "PROSPECTIVE_SHADOW":
                out.add(b["origin_session"])
    except (OSError, ValueError, KeyError):
        pass
    return out


def read_log(log: Path | None = None) -> list[dict]:
    out = []
    try:
        for line in (log or LOG).read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def append_log(entry: dict, log: Path | None = None) -> None:
    log = log or LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")


def account_missed(now: dt.datetime, cal: TC.Calendar, recorded: set[str], log: Path | None = None, first: dt.date = FIRST_ORIGIN) -> list[dict]:
    """append one ORIGIN_MISSED line for every weekly origin whose window has closed and that is neither in the journal nor already accounted. Idempotent: the origin is the key, so a retry, a second wake
    or a run that ended NOT_RECORDED adds each missed origin exactly once. Returns the lines written."""
    n = now.astimezone(IST)
    seen = {e["origin"] for e in read_log(log) if e.get("kind") == "ORIGIN_MISSED"}
    done = []
    for o in week_origins(first, cal.last_final_session(n), cal):
        w = window(o, cal)
        if n < w["latest_start"] or o.isoformat() in recorded or o.isoformat() in seen:
            continue
        line = {"kind": "ORIGIN_MISSED", "origin": o.isoformat(), "decided_utc": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "entry_open_ist": w["entry_open"].isoformat(timespec="minutes"),
                "latest_start_ist": w["latest_start"].isoformat(timespec="minutes"), "reason": "no genuine pre-entry record exists for this weekly origin and its window has closed: it stays a missed origin and is never backdated"}
        append_log(line, log)
        done.append(line)
    return done


def app_state() -> dict:
    r = subprocess.run([str(LAUNCHER), "status", "--json"], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def journal_result(expected: str, since: dt.datetime | None = None) -> dict:
    """the refresh's own step status; a status file not rewritten since `since` (the attempt start) is stale and its steps are NOT used."""
    out = {"journal_step": None, "dist_origin_recorded": None}
    try:
        f = RESEARCH / "sync-status.json"
        if since is not None and dt.datetime.fromtimestamp(f.stat().st_mtime, dt.timezone.utc) < since.astimezone(dt.timezone.utc) - dt.timedelta(seconds=2):
            raise ValueError("stale status")
        st = json.loads(f.read_text())["steps"]
        out["journal_step"] = {"status": st["journal"]["status"], "last_event_time": st["journal"].get("last_event_time"), "error": st["journal"].get("error")}
        out["steps"] = {k: v["status"] for k, v in st.items()}
    except (OSError, ValueError, KeyError):
        out["status_stale"] = since is not None
    out["dist_origin_recorded"] = expected in recorded_origins()
    return out


def local_zone_warning() -> str | None:
    off = dt.datetime.now().astimezone().utcoffset()
    return None if off == dt.timedelta(hours=5, minutes=30) else f"the Mac's local time zone is UTC{off} (not IST): the Friday 18:30 slot fires at another IST time; decisions are still made in IST"


def run(now: dt.datetime, dry_run: bool = False, cal: TC.Calendar | None = None) -> dict:
    cal = cal if cal is not None else load_calendar(refresh=not dry_run)
    rec = recorded_origins()
    d = decide(now, rec, cal)
    entry = {**d, "kind": "RUN_DECISION", "decided_utc": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "dry_run": dry_run, "pid": os.getpid(), "calendar": "stored NSE holiday master" if cal.years else "weekday fallback (no stored calendar)"}
    warn = local_zone_warning()
    if warn:
        entry["warning"] = warn
    if d["decision"] != "RUN" or dry_run:
        if dry_run and d["decision"] == "RUN":
            entry["decision"] = "WOULD_RUN"
        append_log(entry)
        if not dry_run:
            entry["origins_accounted_missed"] = [m["origin"] for m in account_missed(now, cal, rec)]
            if d.get("week_origin") == d.get("expected_session") and ((d["decision"] == "SKIP" and d["expected_session"] in rec) or d["decision"] == "MISSED"):
                # DIST already recorded (SKIP), or DIST's own window closed (MISSED, e.g. a Monday 06:30-08:35 wake): the emit studies' windows may still be open
                entry["weekly"] = emit_stage(d["expected_session"], cal, now)
        return entry
    RESEARCH.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            entry.update(decision="SKIP", reason="another scheduled refresh is already running")
            append_log(entry)
            return entry
        # every EARLIER closed origin that was never recorded is accounted now; the current one is still open
        entry["origins_accounted_missed"] = [m["origin"] for m in account_missed(now, cal, rec)]
        st = app_state()
        was_running = bool(st.get("running"))
        mode = st.get("frontend_mode") or "prod"
        origin = d["expected_session"]
        deadline_ist = dt.datetime.fromisoformat(d["deadline_ist"])
        latest_start = dt.datetime.fromisoformat(d["latest_start_ist"])
        deadline_utc = deadline_ist.astimezone(dt.timezone.utc)
        attempt = attempts_logged(origin)                                 # restart-safe bound: attempts already made for this origin (an earlier process that died) count
        entry["attempts"] = []
        finished = dt.datetime.now(IST)
        try:
            _attempt_loop(entry, d, origin, deadline_ist, latest_start, deadline_utc, attempt, was_running, mode)
        finally:                                                          # whatever happens (an exception, or SIGTERM turned into SystemExit by main()) the app is restarted
            import procgroup
            procgroup.kill_all()                                          # no refresh descendant survives the job
            if was_running:
                rs = subprocess.run([str(LAUNCHER), "start", "--detach", "--frontend", mode if mode in ("prod", "dev") else "prod"], capture_output=True, text=True)
                entry["app_restarted"] = rs.returncode == 0
        finished = dt.datetime.fromisoformat(entry["finished_ist"]) if entry.get("finished_ist") else dt.datetime.now(IST)
        append_log(entry)
        if entry.get("outcome") not in ("RECORDED", "RECORDED_ELSEWHERE"):    # the origin could not be recorded: it is accounted as missed once its window has closed (now, if the run ended past it)
            account_missed(max(finished, dt.datetime.now(IST)), cal, recorded_origins())
    # the refresh lock is released: the emit chain (which refuses while that lock is held) runs for every emit study still pending, whatever DIST's outcome
    entry["weekly"] = emit_stage(origin, cal, dt.datetime.now(IST))
    return entry


def _attempt_loop(entry: dict, d: dict, origin: str, deadline_ist: dt.datetime, latest_start: dt.datetime, deadline_utc: dt.datetime, attempt: int, was_running: bool, mode: str) -> None:
        while True:
            if attempt >= MAX_ATTEMPTS:
                entry["terminal"] = "RETRIES_EXHAUSTED"
                entry.setdefault("outcome", "RETRIES_EXHAUSTED")
                break
            attempt += 1
            started = dt.datetime.now(IST)
            append_log({"kind": "ATTEMPT_STARTED", "origin": origin, "attempt": attempt, "started_ist": started.isoformat(timespec="minutes"), "pid": os.getpid()})
            if was_running:
                subprocess.run([str(LAUNCHER), "stop"], capture_output=True)
            timeout = min(max(600.0, (deadline_ist - started).total_seconds() + 600.0), (RUN_BUDGET + dt.timedelta(minutes=30)).total_seconds())   # 180 min per attempt (118 min observed)   # one hung attempt cannot use the whole window
            timed_out = False
            try:
                r = _refresh([str(LAUNCHER), "refresh", "--yes-contact-yahoo"], {**os.environ, "TR_ISSUE_DEADLINE_UTC": deadline_utc.isoformat(timespec="seconds")}, timeout)
                timed_out = bool(getattr(r, "timed_out", False))
            except subprocess.TimeoutExpired:
                r, timed_out = types.SimpleNamespace(returncode=-9, stdout="", stderr="timeout"), True
            finished = dt.datetime.now(IST)
            res = {"refresh_rc": r.returncode, "finished_ist": finished.isoformat(timespec="minutes"), **journal_result(origin, since=started)}
            if timed_out:
                res["timed_out"] = True
            res["finished_inside_window"] = finished < deadline_ist
            res["outcome"] = "RECORDED" if res["dist_origin_recorded"] and res["finished_inside_window"] else ("FAILED" if r.returncode != 0 else "NOT_RECORDED")
            entry.update(res)                                             # the last attempt's fields stay at the top level (same shape as before the retry existed)
            att = {"kind": "REFRESH_ATTEMPT", "origin": origin, "attempt": attempt, "max_attempts": MAX_ATTEMPTS, "pid": os.getpid(), **{k: res.get(k) for k in ("refresh_rc", "finished_ist", "outcome", "steps", "journal_step")},
                   "failure_class": failure_class(res, r)}
            append_log(att)
            entry["attempts"].append({k: att[k] for k in ("attempt", "outcome", "refresh_rc", "failure_class", "finished_ist")})
            if res["outcome"] == "RECORDED":
                break
            if not retryable(res):
                entry["terminal"] = "NOT_RETRYABLE"
                break
            nxt = finished + RETRY_DELAYS[min(attempt - 1, len(RETRY_DELAYS) - 1)]
            if nxt >= latest_start:
                entry["terminal"] = "DEADLINE"
                break
            if was_running:                                               # the app is usable while the job waits
                subprocess.run([str(LAUNCHER), "start", "--detach", "--frontend", mode if mode in ("prod", "dev") else "prod"], capture_output=True, text=True)
            append_log({"kind": "REFRESH_RETRY_SCHEDULED", "origin": origin, "after_attempt": attempt, "next_attempt_ist": nxt.isoformat(timespec="minutes"), "latest_start_ist": d["latest_start_ist"]})
            wait_until(nxt)
            now2 = dt.datetime.now(IST)
            if origin in recorded_origins():                              # recorded by someone else meanwhile (a manual refresh): never a duplicate
                entry["terminal"] = "RECORDED_ELSEWHERE"
                entry["outcome"] = "RECORDED_ELSEWHERE"
                break
            if now2 >= latest_start:
                entry["terminal"] = "DEADLINE"
                break


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", help="ISO time (with offset) to decide at: only for explaining or testing the decision; implies --dry-run")
    ap.add_argument("--dry-run", action="store_true", help="decide and log, never fetch or record")
    a = ap.parse_args()
    now = dt.datetime.fromisoformat(a.now) if a.now else dt.datetime.now(IST)
    import signal
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))              # launchctl bootout / kill: run the finally blocks (app restart, lock release) before exiting
    if not (a.dry_run or a.now):
        reaped = reconcile_orphans()
        if reaped:
            append_log({"kind": "ORPHANS_RECONCILED", "at_ist": dt.datetime.now(IST).isoformat(timespec="minutes"), "groups": reaped})
    out = run(now, dry_run=a.dry_run or bool(a.now))
    print(json.dumps(out, indent=1))
    return exit_code(out)


def reconcile_orphans() -> list[dict]:
    """startup reconciliation after a possible SIGKILL of an earlier job (launchd ExitTimeOut, power loss): registered process groups whose owner is gone
    are killed only when their leader is verifiably the same process (procgroup.reap_orphans). Registers this job's own groups from now on."""
    import procgroup
    procgroup.REGISTRY = RESEARCH / ".procgroups"
    return [r for r in procgroup.reap_orphans() if r["action"] != "KEPT_OWNER_ALIVE"]


def exit_code(out: dict) -> int:
    """1 when work is still owed: a RUN that did not record DIST, or an emit study still PENDING / PARTIAL (window open) after the emit stage; a closed
    window (MISSED, PARTIAL_MISSED) is accounted in the log and exits 0 on every later wake (one policy, ops review 8 Dec 2026)."""
    if out.get("decision") == "RUN" and out.get("outcome") not in ("RECORDED", "RECORDED_ELSEWHERE"):
        return 1
    w = out.get("weekly") or {}
    if any(v in ("PENDING", "PARTIAL") for v in (w.get("after") or {}).values()):
        return 1                                                                # work still owed while its window is open
    return 0                                                                    # a closed window (MISSED / PARTIAL_MISSED) owes nothing more: it is logged, not re-failed


if __name__ == "__main__":
    raise SystemExit(main())
