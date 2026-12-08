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
        if a == "PERMANENT":
            return 1, "", "Traceback\nSystemExit: RANGE_IV_v1 scoring BLOCKED: amendment 1 (corporate-action scoring integrity) is not recorded"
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


def test_a_transient_crash_is_retried_in_the_next_bounded_round(iso):
    """8 Dec 2026: an ERROR (crash, timeout, network) is retried within the bounded rounds instead of ending the chain; it no longer hides a later success."""
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd_v2.py", "emit")] = ["CRASH", {"origin": "2026-12-04", "records_written": 240, "grade": "PROSPECTIVE"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "COMPLETE" and len(out["rounds"]) == 2
    assert out["rounds"][0]["steps"][-1]["class"] == "ERROR" and out["rounds"][0]["steps"][-1]["stderr_tail"][-1].startswith("ValueError")


def test_a_transient_crash_without_wait_is_still_an_error(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd_v2.py", "emit")] = ["CRASH"]
    runner, _ = fake(ans)
    out = W.run(wait=False, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "ERROR"


def test_a_permanent_configuration_failure_stops_at_once(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("range_iv_shadow.py", "score")] = ["PERMANENT"]
    runner, calls = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "ERROR" and len(out["rounds"]) == 1


def test_a_locked_step_is_retried(iso):
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("stack_fwd.py", "emit")] = [{"records_written": 0, "reason": "LOCKED: another stack_fwd emit or score is running"},
                                     {"origin": "2026-12-04", "records_written": 240, "grade": "PROSPECTIVE"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert out["outcome"] == "COMPLETE" and len(out["rounds"]) == 2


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
    import procgroup as PG
    monkeypatch.setattr(PG, "REGISTRY", PG.REGISTRY)            # main() sets the global registry; restore it so later tests are not polluted (ops review 8 Dec 2026)
    monkeypatch.setattr(W, "run", lambda wait=False: {"outcome": "INCOMPLETE_REFUSED"})
    monkeypatch.setattr(sys, "argv", ["weekly_emits.py", "run"])
    assert W.main() == 1
    monkeypatch.setattr(W, "run", lambda wait=False: {"outcome": "COMPLETE"})
    assert W.main() == 0



def test_a_permanent_scoring_error_does_not_stop_retries_of_issuance(iso):
    """ops review 8 Dec 2026: a blocked scorer must never forfeit a counted issue of another study."""
    clock, _ = iso
    ans = {k: list(v) for k, v in OK.items()}
    ans[("range_iv_shadow.py", "score")] = ["PERMANENT"]
    ans[("stack_fwd.py", "emit")] = [{"records_written": 0, "reason": "STALE_INPUTS: exchange file not yet published"},
                                     {"origin": "2026-12-04", "records_written": 240, "grade": "PROSPECTIVE"}]
    runner, _ = fake(ans)
    out = W.run(wait=True, runner=runner, now_fn=lambda: clock["t"], deadline=dt.datetime(2026, 12, 7, 8, 30, tzinfo=IST))
    assert len(out["rounds"]) == 2 and out["rounds"][1]["steps"][2]["class"] == "WROTE" and out["outcome"] == "ERROR"
    assert out["permanent_errors"] == ["range_iv_shadow.py score"]


def test_source_lines_in_a_traceback_never_read_as_permanent():
    step = {"class": "ERROR", "stderr_tail": ["  File x, line 3, in score", "    am = amendment()", "ConnectionResetError: [Errno 54]"]}
    assert not W.permanent_error(step) and W.retryable(step)


def test_a_range_issue_that_did_not_complete_is_refused_not_wrote():
    assert W.classify(0, {"origin": "2026-12-04", "records_written": 3, "receipt": "MISMATCH"}, "emit") == "REFUSED"


def test_breadth_amendment_refusals_are_classified_retryable_or_permanent():
    """8 Dec 2026: a gate refusal may clear after a source re-sync (retried, bounded); a changed pinned gate or a missing amendment never clears."""
    def step(cls, reason=None, tail=None):
        return {"class": cls, "reason": reason, "stderr_tail": tail or []}
    assert W.retryable(step("REFUSED", "INPUT_GATE_FAILED: SOURCE_STALE[announcements]"))
    assert not W.retryable(step("REFUSED", "GATE_CHANGED: model_input_gate differ from the amendment's pinned code; nothing issued"))
    assert not W.retryable(step("REFUSED", "BREADTH_SECTION_CHANGED: the live-breadth code differs from the code the amendment recorded; nothing issued"))
    assert not W.retryable(step("REFUSED", "AMENDMENT_REQUIRED: STACK_FWD_v1 amendment 2 (live as-of breadth + input gate) is not recorded; nothing issued (fail closed)"))
    for line in ("AssertionError: amendment 2 parent", "AssertionError: amendment hash", "AssertionError: registration hash", "SystemExit: IDENTITY_UNRESOLVED: x"):
        assert W.permanent_error(step("ERROR", tail=["Traceback", line])) and not W.retryable(step("ERROR", tail=["Traceback", line]))


def test_release_20261209_refusals_are_classified_retryable_or_permanent():
    """9 Dec 2026: a stale announcement view and an insufficient analyst coverage may clear on a later round (retried, bounded by the chain's rounds and
    deadline); a changed pinned population or coverage module, or a broken amendment chain, never clears."""
    def step(cls, reason=None, tail=None):
        return {"class": cls, "reason": reason, "stderr_tail": tail or []}
    assert W.retryable(step("REFUSED", "ANNOUNCEMENT_VIEW_STALE: the per-symbol announcement view (2026-11-19) lags the synced store (2026-12-11)"))
    assert W.retryable(step("REFUSED", "COVERAGE_INSUFFICIENT: acquisition 0.800 (min 0.95), scorable 0.750 (min 0.8); classes {FETCH_ERROR: 8}; nothing issued"))
    assert not W.retryable(step("REFUSED", "POPULATION_CODE_CHANGED: stack_population.py differs from the file the eligibility amendment pinned; nothing issued"))
    assert not W.retryable(step("REFUSED", "COVERAGE_CODE_CHANGED: rev_coverage.py differs from the file REV_FWD_v1 amendment 1 pinned; nothing issued"))
    for line in ("AssertionError: amendment 3 parent", "AssertionError: amendment 3 hash", "AssertionError: amendment 1 hash", "AssertionError: amendment 1 parent",
                 "AssertionError: population: roster-with-close disagrees with the registered roster",
                 "AssertionError: eligibility explanation disagrees with the eligibility mask",
                 "SystemExit: AMENDMENT_NOTE_DUPLICATE: the journal holds 2 notes for amendment 3; nothing issued",
                 "SystemExit: AMENDMENT_ALREADY_ANCHORED: the journal already holds a note for amendment 3; never re-recorded",
                 "SystemExit: AMENDMENT_FILE_MISSING: x", "SystemExit: AMENDMENT_NOT_ANCHORED: x"):
        assert W.permanent_error(step("ERROR", tail=["Traceback", line])) and not W.retryable(step("ERROR", tail=["Traceback", line]))
