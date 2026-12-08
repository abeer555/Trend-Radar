"""Run a child in its own process group and terminate the WHOLE group on timeout or on any exception in the caller (including SystemExit from SIGTERM),
so no descendant (scan child, refresh_all, history fetch) can keep writing after cancellation. Shared by scheduled_refresh.py and weekly_emits.py."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

CURRENT: set[int] = set()          # process-group ids of children still running (killed by kill_all() in a caller's finally)

# ---- SIGKILL of the OUTER job (launchd ExitTimeOut, kill -9): no handler runs, so its groups may survive. Every group this module starts is registered
# on disk with the identity of its leader (pid, start time, command) and of its owner (this process: pid, start time); the next job calls reap_orphans(),
# which kills a registered group only when its owner is gone AND the leader is still the SAME process (start time and command match): a reused pid is
# never killed. A record whose leader is gone is just removed.
REGISTRY: "Path | None" = None     # set by callers (scheduled_refresh / weekly_emits) to research/.procgroups; None = no registry (tests, ad-hoc use)


def _start_time(pid: int) -> str | None:
    """the process start time as reported by ps (stable for the life of a process), or None if it does not exist."""
    try:
        r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except Exception:          # noqa: BLE001
        return None
    v = r.stdout.strip()
    return v or None


def _command(pid: int) -> str | None:
    try:
        r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except Exception:          # noqa: BLE001
        return None
    v = r.stdout.strip()
    return v or None


def _register(pid: int, argv: list[str]) -> None:
    if REGISTRY is None:
        return
    import json
    REGISTRY.mkdir(parents=True, exist_ok=True)
    rec = {"pgid": pid, "leader_start": _start_time(pid), "leader_argv0": " ".join(map(str, argv))[:300],
           "owner_pid": os.getpid(), "owner_start": _start_time(os.getpid())}
    tmp = REGISTRY / f".{pid}.tmp"
    tmp.write_text(json.dumps(rec))
    os.replace(tmp, REGISTRY / f"{pid}.json")


def _unregister(pid: int) -> None:
    if REGISTRY is None:
        return
    try:
        (REGISTRY / f"{pid}.json").unlink()
    except FileNotFoundError:
        pass


REPO_MARK = str(Path(__file__).resolve().parents[2])


def _members(pgid: int) -> list[tuple[int, str]]:
    """(pid, command) of every process in the group, via ps (no third-party dependency)."""
    try:
        r = subprocess.run(["ps", "-A", "-o", "pid=,pgid=,command="], capture_output=True, text=True, timeout=10)
    except Exception:          # noqa: BLE001
        return []
    out = []
    for line in r.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[1] == str(pgid) and parts[0] != str(os.getpid()):
            out.append((int(parts[0]), parts[2]))
    return out


UNKNOWN = "UNKNOWN"
MAX_RECORD_AGE_S = 7 * 86400


def _exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _proc_start(pid: int):
    """the process start time (ps lstart), None if the process does not exist, UNKNOWN if it exists but ps could not tell (fail safe)."""
    if not _exists(pid):
        return None
    st = _start_time(pid)
    return st if st is not None else UNKNOWN


def _epoch(lstart: str) -> float | None:
    import time
    try:
        return time.mktime(time.strptime(" ".join(str(lstart).split()), "%a %b %d %H:%M:%S %Y"))
    except (TypeError, ValueError):
        return None


def reap_orphans(registry: "Path | None" = None, now: float | None = None) -> list[dict]:
    """kill the registered groups whose owner process is gone and whose leader is verifiably the same process; return what was done per record.
    Identity is (pid, start time): both survive exec (the ./trendradar shell launcher and the venv python re-exec, independent ops review 8 Dec 2026), and
    a reused pid has a different start time. Anything ps cannot establish is kept (fail safe). When the leader is gone, a surviving member is killed only
    if it belongs to this repository and started no earlier than the leader, and only while the record is younger than MAX_RECORD_AGE_S."""
    import json
    import time
    reg = registry or REGISTRY
    out = []
    if reg is None or not reg.exists():
        return out
    now = time.time() if now is None else now
    for f in sorted(reg.glob("*.json")):
        try:
            rec = json.loads(f.read_text())
        except (OSError, ValueError):
            f.unlink(missing_ok=True)
            continue
        owner = _proc_start(int(rec["owner_pid"]))
        if owner == UNKNOWN or (owner is not None and (rec.get("owner_start") in (None, owner))):
            out.append({"pgid": rec["pgid"], "action": "KEPT_OWNER_ALIVE" if owner != UNKNOWN else "KEPT_UNKNOWN"})
            continue
        leader = _proc_start(int(rec["pgid"]))
        if leader == UNKNOWN:
            out.append({"pgid": rec["pgid"], "action": "KEPT_UNKNOWN"})
            continue
        if leader is None:
            t0 = _epoch(rec.get("leader_start"))
            age_ok = t0 is not None and now - t0 < MAX_RECORD_AGE_S
            mine = []
            if age_ok:
                for pid, cmd in _members(int(rec["pgid"])):
                    ts = _epoch(_start_time(pid))
                    if REPO_MARK in cmd and ts is not None and ts >= t0:
                        mine.append(pid)
            for pid in mine:                           # the leader exited but its descendants survive: kill only processes of this repository
                try:
                    os.kill(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            action = "KILLED_SURVIVING_MEMBERS" if mine else "REMOVED_LEADER_GONE"
        elif rec.get("leader_start") and leader == rec["leader_start"]:
            kill_group(int(rec["pgid"]))
            action = "KILLED_ORPHAN_GROUP"
        else:
            action = "REMOVED_PID_REUSED"
        f.unlink(missing_ok=True)
        out.append({"pgid": rec["pgid"], "action": action})
    return out


def kill_group(pgid: int, grace: float = 10.0) -> None:
    """SIGTERM the group, wait up to `grace` seconds for it to disappear, then SIGKILL it unconditionally. macOS answers killpg(pgid, 0) with EPERM while
    the leader is an unreaped zombie, so EPERM is never read as 'gone'."""
    import time
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        pass
    t = time.monotonic()
    while time.monotonic() - t < grace:
        try:
            os.waitpid(pgid, os.WNOHANG)          # reap the leader if it is our child (no-op otherwise)
        except ChildProcessError:
            pass
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            pass
        time.sleep(0.2)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def kill_all() -> None:
    for g in list(CURRENT):
        kill_group(g)
        CURRENT.discard(g)


_HANDLER_INSTALLED = False


def _install_handler() -> None:
    """a process that runs managed children kills THEIR groups first when it is itself terminated (SIGTERM from an outer procgroup or launchd), then
    exits; a nested child runs in its own session, so an outer killpg alone would not reach it (independent ops review, 2 Dec 2026)."""
    global _HANDLER_INSTALLED
    if _HANDLER_INSTALLED:
        return
    import threading
    if threading.current_thread() is not threading.main_thread():
        return
    prev = signal.getsignal(signal.SIGTERM)

    def handler(signum, frame):
        for g in list(CURRENT):
            try:
                os.killpg(g, signal.SIGKILL)               # fast: the outer group is already being torn down
            except (ProcessLookupError, PermissionError):
                pass
        if callable(prev) and prev not in (signal.SIG_DFL, signal.SIG_IGN):
            prev(signum, frame)
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, handler)
    _HANDLER_INSTALLED = True


def run_group(argv: list[str], timeout: float, env: dict | None = None, cwd: str | None = None) -> tuple[int, str, str, bool]:
    """(returncode, stdout, stderr, timed_out). On timeout the group is terminated and returncode is -9."""
    _install_handler()
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=env, start_new_session=True)
    CURRENT.add(p.pid)
    try:
        try:
            _register(p.pid, argv)                       # inside the outer try (ops review 8 Dec 2026): any exception here still kills the group
        except OSError:
            pass
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        kill_group(p.pid)
        try:
            out, err = p.communicate(timeout=5)
        except Exception:      # noqa: BLE001
            out, err = "", ""
        return -9, out or "", (err or "") + "\nTIMEOUT: process group terminated", True
    except BaseException:
        kill_group(p.pid)
        raise
    finally:
        CURRENT.discard(p.pid)
        if p.poll() is None:
            p.kill()
        _unregister(p.pid)
