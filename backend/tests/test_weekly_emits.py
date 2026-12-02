"""tools/personal/weekly_emits.py: classification of each tool's own answer, registered order, bounded waiting until the issuance deadline, refusal while the
scheduled refresh holds its lock, no concurrent chains, and isolation from the real log. No real tool is executed."""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/personal"))
import weekly_emits as W   # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def iso(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "RESEARCH", tmp_path)
    monkeypatch.setattr(W, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(W, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(W, "REFRESH_LOCK", tmp_path / ".refresh.lock")
    clock = {"t": dt.datetime(2026, 12, 4, 20, 0, tzinfo=IST)}
    monkeypatch.setattr(W, "_sleep", lambda s: clock.__setitem__("t", clock["t"] + dt.timedelta(seconds=s)))
    return clock, tmp_path


def fake(answers):
    """answers: {(tool, cmd): [json, json, ...]} consumed per call; the last answer repeats."""
    calls = []

    def runner(tool, cmd):
        calls.append((tool, cmd))
        seq = answers[(tool, cmd)]
        a = seq.pop(0) if len(seq) > 1 else seq[0]
        return (0, json.dumps(a), "") if a != "CRASH" else (1, "", "Traceback\nValueError: boom")
    return runner, calls


OK = {("range_iv_shadow.py", "emit"): [{"origin": "2026-12-04", "records_written": 210, "grade": "PROSPECTIVE"}],
      ("range_iv_shadow.py", "score"): [{"scored": 0}],
      ("stack_fwd.py", "emit"): [{"origin": "2026-12-04", "records_written": 240, "grade": "PROSPECTIVE"}],
      ("rev_fwd.py", "emit"): [{"origin": "2026-12-04", "records_written": 200, "grade": "PROSPECTIVE"}],
      ("stack_fwd_v2.py", "emit"): [{"origin": "2026-12-04", "records_written": 240, "grade": "PROSPECTIVE"}]}


def test_the_registered_order_and_a_complete_chain(iso):
    clock, tmp = iso
    runner, calls = fake({k: list(v) for k, v in OK.items()})
    out = W.run(runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert calls == list(W.STEPS) and out["outcome"] == "COMPLETE"
    assert out["final"]["range_iv_shadow.py score"] == "NOTHING_DUE" and [json.loads(l)["kind"] for l in (tmp / "log.ndjson").read_text().splitlines()] == ["WEEKLY_EMITS"]


def test_stale_inputs_are_retried_with_wait_until_written_and_already_issued_steps_are_not_rewritten(iso):
    clock, tmp = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd.py", "emit")] = [{"origin": "2026-12-03", "records_written": 0, "reason": "STALE_INPUTS: panel ends 2026-12-03"}, {"origin": "2026-12-04", "records_written": 240}]
    ans[("range_iv_shadow.py", "emit")] = [{"origin": "2026-12-04", "records_written": 210}, {"origin": "2026-12-04", "records_written": 0, "reason": "already issued for this origin"}]
    runner, calls = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "COMPLETE" and len(out["rounds"]) == 2 and out["final"]["range_iv_shadow.py emit"] == "ALREADY"
    assert clock["t"] == dt.datetime(2026, 12, 4, 20, 30, tzinfo=IST)


def test_without_wait_a_refusal_is_reported_not_retried(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("rev_fwd.py", "emit")] = [{"records_written": 0, "reason": "STALE_INPUTS: snapshot"}]
    runner, calls = fake(ans)
    out = W.run(runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "INCOMPLETE_REFUSED" and len(calls) == len(W.STEPS)


def test_waiting_stops_at_the_issuance_deadline(iso):
    clock, _ = iso
    clock["t"] = dt.datetime(2026, 12, 7, 7, 45, tzinfo=IST)
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd.py", "emit")] = [{"records_written": 0, "reason": "STALE_INPUTS"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "INCOMPLETE_DEADLINE" and len(out["rounds"]) == 2                 # 07:45, 08:15; the next (08:45) would be after the deadline


def test_rounds_are_bounded(iso, monkeypatch):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd.py", "emit")] = [{"records_written": 0, "reason": "STALE_INPUTS"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 9, 8, 30, tzinfo=IST))
    assert out["outcome"] == "INCOMPLETE_ROUNDS_EXHAUSTED" and len(out["rounds"]) == W.MAX_ROUNDS


def test_a_crash_is_an_error_and_stops_waiting(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd_v2.py", "emit")] = ["CRASH"]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "ERROR" and out["rounds"][0]["steps"][-1]["stderr_tail"][-1].startswith("ValueError")


def test_refused_while_the_scheduled_refresh_holds_its_lock_and_while_another_chain_runs(iso):
    clock, tmp = iso
    runner, calls = fake({k: list(v) for k, v in OK.items()})
    with open(tmp / ".refresh.lock", "w") as h:
        fcntl.flock(h, fcntl.LOCK_EX)
        out = W.run(runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "REFUSED_REFRESH_RUNNING" and calls == []
    with open(tmp / ".lock", "w") as h:
        fcntl.flock(h, fcntl.LOCK_EX)
        out = W.run(runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "REFUSED_CONCURRENT" and calls == []



def test_a_late_record_or_a_non_retryable_refusal_is_never_reported_complete(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd.py", "emit")] = [{"origin": "2026-12-04", "records_written": 240, "grade": "LATE"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "INCOMPLETE_NOT_PROSPECTIVE" and out["attention"]["written_not_prospective"] == ["stack_fwd.py emit"] and len(out["rounds"]) == 1
    ans = {k: list(v) for k, v in OK.items()}
    ans[("rev_fwd.py", "emit")] = [{"records_written": 0, "reason": "SECTOR_TABLE_MISMATCH: run from the repository"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "INCOMPLETE_REFUSED_NOT_RETRYABLE" and out["attention"]["refused_not_retryable"] == ["rev_fwd.py emit"]


def test_the_exit_code_is_nonzero_unless_complete(iso, monkeypatch, capsys):
    monkeypatch.setattr(W, "run", lambda wait=False: {"outcome": "INCOMPLETE_REFUSED"})
    monkeypatch.setattr(sys, "argv", ["weekly_emits.py", "run"])
    assert W.main() == 1
    monkeypatch.setattr(W, "run", lambda wait=False: {"outcome": "COMPLETE"})
    assert W.main() == 0
