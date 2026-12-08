"""REV_FWD_v1 pre-issue checks in a child process with HOME in a temporary directory (fakes for roster, Yahoo snapshot and calendar); the live
REV_FWD journal (when present) is hashed before and after."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHILD = Path(__file__).with_name("rev_fwd_child_scenarios.py")
LIVE = Path.home() / "Library/Application Support/TrendRadar/private-data/research/rev-fwd"
EXPECTED = ["registration hash verifies", "Friday before the next open -> PROSPECTIVE", "name without analysts recorded UNSCORED with no score (never zero)",
            "scores are within-origin percentile means in (0, 1]; higher revision -> higher score", "same origin refused", "midweek -> PILOT",
            "written after Monday 09:15 -> LATE", "stale panel refused", "missing exchange file refused", "concurrent run refused",
            "nothing scored before the exit file is held", "nothing scored before the exit's Bc file is held (RANGE_IV_v1 scorer amendment 1)", "matured scoring covers SCORED names only (UNSCORED never scored)", "status counts only",
            "hash chains verify",
            "amendment 1 verifies, links to the registration and pins rev_coverage.py",
            "structural absence: uncovered names are OK_NO_ESTIMATES / OK_THIN, never retried, issue QUALIFIED with fixed denominators",
            "random failure, recovery after one bounded retry: QUALIFIED, the recovered names scored",
            "concentrated sector failure persisting through both retries -> COVERAGE_INSUFFICIENT, nothing written, FAILED receipt kept",
            "the refused origin issues once the provider recovers (the weekly chain retries it)",
            "stale responses (fetched before the origin close) are refetched, never used",
            "total provider failure -> refused, nothing written, no in-run retries during an outage; failures never counted as absent estimates",
            "an empty response for a previously covered name is SUSPECT_EMPTY (an acquisition failure, retried), not a structural absence",
            "provider rate limit stops the acquisition at once (no bypass, no retry inside the run), nothing written",
            "counting: the issue before the amendment counts as issued; amended QUALIFIED issues count; an issue written after it without a coverage receipt does not",
            "coverage code changed after the amendment -> refused COVERAGE_CODE_CHANGED, nothing written",
            "amendment 1 cannot be rewritten",
            "amendment 1 is anchored: one hash-chained AMENDMENT_NOTE classifying the earlier issues, no record changed",
            "a name that had >= 3 analysts and now shows fewer is SUSPECT_DROP: retried, unscored, counted against acquisition",
            "no retry wait starts inside the deadline margin",
            "a failed response is never scored from an old file on disk",
            "amendment 1 file deleted after its note -> AMENDMENT_FILE_MISSING, nothing written",
            "hash chain verifies after the amendment scenarios",
            "REV: re-recording after deleting the file is refused (AMENDMENT_ALREADY_ANCHORED); counting unchanged",
            "REV: a duplicate note makes emit and status refuse (AMENDMENT_NOTE_DUPLICATE), nothing written"]


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("revfwd")
    home = tmp / "home"
    (home / "Library/Application Support/TrendRadar/private-data/research").mkdir(parents=True)
    cal = tmp / "calendar.json"
    cal.write_text(json.dumps({"schema": "TR_NSE_CALENDAR_V1", "cm_holidays": [{"date": "2026-12-25"}], "years_covered": [2026, 2027]}))
    dig = lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None   # noqa: E731
    before = dig(LIVE / "predictions.ndjson")
    env = {k: os.environ[k] for k in ("PATH", "LANG", "TMPDIR") if k in os.environ}
    env.update({"HOME": str(home), "TR_NSE_CALENDAR": str(cal), "PYTHONDONTWRITEBYTECODE": "1"})
    r = subprocess.run([sys.executable, str(CHILD), str(ROOT), str(home)], env=env, capture_output=True, text=True, cwd=tmp, timeout=600)
    assert dig(LIVE / "predictions.ndjson") == before
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_every_scenario_ran(scenarios):
    assert sorted(scenarios) == sorted(EXPECTED)


@pytest.mark.parametrize("name", EXPECTED)
def test_scenario(scenarios, name):
    ok, detail = scenarios[name]
    assert ok, detail
