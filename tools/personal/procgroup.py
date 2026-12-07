"""Run a child in its own process group and terminate the WHOLE group on timeout or on any exception in the caller (including SystemExit from SIGTERM),
so no descendant (scan child, refresh_all, history fetch) can keep writing after cancellation. Shared by scheduled_refresh.py and weekly_emits.py."""
from __future__ import annotations

import os
import signal
import subprocess
import sys

CURRENT: set[int] = set()          # process-group ids of children still running (killed by kill_all() in a caller's finally)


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
