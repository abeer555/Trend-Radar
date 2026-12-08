"""STACK_FWD_v2 pre-issue checks (suite derived from STACK_FWD_v1) (closure audit, 25 Nov 2026): grading, one issue per origin, refit cadence and pilot-time fit reuse, crash/retry,
concurrency lock, stale-input refusals, keyed identity, input provenance, synthetic matured scoring, amendment integrity and the frozen-id map
(issuer ids renumber when new exchange files add a listing).

Everything runs in a child process whose HOME is a temporary directory, so the live journal, models and registration cannot be reached; data are
fakes and the calendar is a synthetic fixture. The live journal file (when present) is hashed before and after to prove it was not touched."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHILD = Path(__file__).with_name("stack_fwd_v2_child_scenarios.py")
LIVE = Path.home() / "Library/Application Support/TrendRadar/private-data/research/stack-fwd-v2"


def _digest(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


@pytest.fixture(scope="module")
def scenarios(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("stackfwdv2")
    home = tmp / "home"
    (home / "Library/Application Support/TrendRadar/private-data/research").mkdir(parents=True)
    cal = tmp / "calendar.json"
    cal.write_text(json.dumps({"schema": "TR_NSE_CALENDAR_V1", "cm_holidays": [{"date": "2026-12-25"}], "years_covered": [2026, 2027]}))
    before = {f: _digest(LIVE / f) for f in ("predictions.ndjson", "outcomes.ndjson", "models/index.json")}
    env = {k: os.environ[k] for k in ("PATH", "LANG", "TMPDIR") if k in os.environ}
    env.update({"HOME": str(home), "TR_NSE_CALENDAR": str(cal), "PYTHONDONTWRITEBYTECODE": "1", "DISABLE_SCHEDULER": "1"})
    r = subprocess.run([sys.executable, str(CHILD), str(ROOT), str(home)], env=env, capture_output=True, text=True, cwd=tmp, timeout=600)
    after = {f: _digest(LIVE / f) for f in before}
    assert before == after, "live STACK_FWD journal changed during the test"
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


EXPECTED = [
    "gate code or a threshold changed after the amendment -> refused GATE_CHANGED, nothing written",
    "an issue whose receipt carries an unpinned gate hash is not counted",
    "recording the amendment appended one hash-chained AMENDMENT_NOTE classifying the earlier issues; status surfaces it",
    "breadth incident: amendment 1 not recorded -> emit refused (fail closed), nothing written",
    "amendment 1 verifies, links to the v2 registration and records the breadth-section hash",
    "input gate hard failure -> refused, nothing written, receipt kept, the model fitted in the refused run is not kept",
    "the gate saw the live breadth already written into the live rows (never the missing value) and the amendment hash",
    "after the gate passes the origin issues; ISSUE_COMPLETE binds the breadth, the gate receipt and amendment 1",
    "the refused run left the origin issuable: no ISSUE_ABANDONED and no FORECAST from the refused attempt",
    "counting (amendment 1): a PROSPECTIVE issue without a QUALIFIED gate (as 2026-12-04) is listed, kept and not counted",
    "live-breadth code changed after the amendment -> refused, nothing written",
    "v2 registration hash verifies and links to v1 and its amendment 1",
    "pilot-time fit on a LATE origin (as in the live journal)",
    "first eligible Friday before the next open -> PROSPECTIVE, REUSING the pilot-time model (v1 + amendment 1)",
    "same origin again -> refused, nothing written",
    "midweek session -> PILOT",
    "Friday written after Monday 09:15 -> LATE",
    "keyed identity: each record's ident and symbol come from its issuer id; one record per member; no duplicates",
    "input provenance: ISSUE_COMPLETE records the origin's exchange file hash and the panel's last session",
    "sector-table provenance: hash recorded and a content-addressed copy kept in the journal's inputs",
    "insider-feed provenance recorded (absent store -> 0 files, no date)",
    "v2 build drops the INSIDER family from the design (PRICE kept)",
    "v2 build writes the frozen-id map",
    "refit only after 13 counted origins since the last fit; holiday Friday not counted",
    "crash mid-issue: partial issue abandoned, retry completes once, only the complete issue counts",
    "after a complete issue the same origin is refused",
    "stale panel (behind the last final session) -> refused",
    "origin exchange file missing -> refused",
    "empty roster -> refused (no zero-record issue)",
    "concurrent run: a second emit and a score are refused while the lock is held",
    "refusals wrote nothing",
    "the refused origin issues normally once inputs are complete and the lock is free",
    "scorer before maturity: nothing scored (exit file not held)",
    "RANGE_IV_v1 scorer amendment 1: nothing is scored until the exit session's corporate-action (Bc) file is held",
    "matured scoring: log(exit close x share multiplier / entry open); entitlement case unresolved",
    "scorer ignores the legacy record and abandoned partial records",
    "re-score is idempotent",
    "status shows counts only (no outcome value)",
    "both hash chains verify",
    "registration cannot be rewritten",
    "tampered registration stops emit",
    "id map: unchanged table -> identity",
    "id map: new listing shifts later ids; reused symbol resolved by trading at the origin",
    "labels re-keyed through the map (frozen BBB label lands on current id 2); live rows unlabelled",
    "id map: ambiguous symbol fails closed",
    "id map: tag/id count mismatch fails closed",
    "id map: duplicate frozen ids fail closed",
    "id map: origins without tags fail closed",
    "id map: two frozen issuers onto one current id fail closed",
    "id map: gap-split streams with one symbol resolve by the stream trading at each origin",
    "id map: issuer renamed after the freeze still resolves by its frozen symbol",
    "label re-key: many-to-one map refused",
    "label re-key: frozen-origin row without a frozen id refused",
    "label re-key: a label keyed to the live origin is never attached (live rows are not in the map)",
    "sector table: a different file in the working directory is refused, nothing written",
    "sector table: from a neutral working directory the build reads exactly the recorded file",
    "amendment 2: re-recording after deleting the file is refused (AMENDMENT_ALREADY_ANCHORED); counting unchanged once restored",
    "amendment 2: a duplicate note makes emit and status refuse (AMENDMENT_NOTE_DUPLICATE), nothing written",
    "announcement view behind the synced store -> refused ANNOUNCEMENT_VIEW_STALE before any build or gate, nothing written",
    "before amendment 2 the registered population is unchanged (an ineligible member is still issued, no population block)",
    "v2 amendment 2 verifies, links to v2 amendment 1 and pins stack_population.py",
    "amendment 2: the ineligible member is excluded (select then filter, no refill), recorded with a reason, never forecast",
    "amendment 2: the gate qualified the filtered population and saw the unchanged roster breadth on every issued row",
    "counting after amendment 2: the earlier issue keeps counting with its population; the amended issue counts; an issue written after it without the population rule does not",
    "population code changed after amendment 2 -> refused POPULATION_CODE_CHANGED, nothing written",
    "amendment 2 cannot be rewritten",
    "amendment 2 is anchored: one hash-chained AMENDMENT_NOTE with its hash, classifying the earlier issues, no record changed",
    "amendment 2: ISSUE_COMPLETE records the announcement view's provenance key",
    "amendment 2: the population module pins panelfeat.py and bhavpanel.py too",
    "amendment 2 file deleted after its note -> AMENDMENT_FILE_MISSING, nothing written",
    "amendment 2 file re-hashed with a later recorded_utc -> refused (hash differs from the anchored note), nothing written",
    "hash chain verifies after the amendment-2 scenarios",
]


def test_every_scenario_ran(scenarios):
    assert sorted(scenarios) == sorted(EXPECTED)


@pytest.mark.parametrize("name", EXPECTED)
def test_scenario(scenarios, name):
    ok, detail = scenarios[name]
    assert ok, detail


def test_default_amendment_paths_point_at_each_studys_own_file():
    """regression (8 Dec 2026): v2 inherits an unused constant AMEND = v1's amendment-1 path from v1; the v2 breadth amendment must use its own path."""
    sys.path.insert(0, str(ROOT / "tools/personal"))
    import stack_fwd as V1
    import stack_fwd_v2 as V2
    assert V2.AMEND_V2.name == "preregistration-stack-fwd-v2-amendment-1.json"
    assert V1.AMEND2.name == "preregistration-stack-fwd-v1-amendment-2.json" and V1.AMEND.name == "preregistration-stack-fwd-v1-amendment-1.json"
    import rev_fwd as RF
    assert V1.AMEND3.name == "preregistration-stack-fwd-v1-amendment-3.json" and V2.AMEND2_V2.name == "preregistration-stack-fwd-v2-amendment-2.json"
    assert RF.AMEND.name == "preregistration-rev-fwd-v1-amendment-1.json"
    for mod, getter, parent in ((V1, V1.amendment2, lambda: V1.amendment()["sha256"]), (V2, V2.amendment, lambda: V2.registration()["sha256"])):
        a = getter()
        if a is not None:                                       # once recorded, the real file must verify against its own parent
            assert a["parent_sha256"] == parent() and a["candidate_version"] == ("STACK_FWD_v1" if mod is V1 else "STACK_FWD_v2")
