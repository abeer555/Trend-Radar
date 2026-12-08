#!/usr/bin/env python3
"""STACK_FWD forecast-time population (release directive of 9 Dec 2026, Part III; STACK_FWD_v1 amendment 3 / STACK_FWD_v2 amendment 2). PINNED by
those amendments: an emit refuses POPULATION_CODE_CHANGED when this file differs from the hash the amendment recorded.

The historical issuance that trained both registered models (liquid250_benchmark_20261125.stage_freeze, issuance.json TR_LIQUID250_ISSUANCE_V1)
selects, at every origin and from sessions <= the origin only:
  C  market-context roster   top 250 identities by as-of 60-session median traded value, >= 120 observed sessions (pitroster.roster_at); the
                             registered as-of breadth is computed over C and is NOT changed here
  D  forecast-time eligible  C AND panelfeat's eligibility on the exchange archive panel at the origin: >= 250 of 253 bars, 63-session median raw
                             traded value >= Rs 1 crore, no |daily simple return| > 35% in the 253-session window, every F18 feature finite
  ORDER                      select C first, then drop the ineligible members; NO refill (the 251st name never enters)
Live, the registrations issued C AND (a finite exchange close at the origin). This module issues D, exactly as training, so the cross-sectional
feature ranks of live rows are taken over the same population definition as every training origin. Every predicate is a trailing-window function of
data at sessions <= the origin (panelfeat is causal; tests/test_panelfeat.py), so the rule is available at the forecast origin; it uses no outcome,
no later corporate-action confirmation and no post-origin data-quality observation. The independent re-derivation from the raw exchange files is
tools/personal/eligibility_reference_20261209.py (3,210/3,210 historical roster rows at 13 origins, 239/239 and 240/240 live)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

RULE = "TR_STACK_POPULATION_V1: roster (pitroster.roster_at, top 250, min_observed 120) with a finite exchange close at the origin AND panelfeat eligible at the origin; select then filter; no refill"


ROOT = Path(__file__).resolve().parents[2]
POLICY = "TR_STACK_POPULATION_V1"
# the rule's constants live in these files too (protocol review C2, advisory 1): pinned with this module
PINNED = {"stack_population": Path(__file__), "panelfeat": ROOT / "backend/app/forecast/panelfeat.py", "bhavpanel": ROOT / "backend/app/forecast/bhavpanel.py"}


def code_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def pinned_code() -> dict:
    return {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in PINNED.items()}


def _bodies(journal: Path) -> list[dict]:
    import json
    return [json.loads(x)["body"] for x in journal.read_text().splitlines() if x.strip()] if journal.exists() else []


def note_for(a: dict, journal: Path) -> dict:
    """the hash-chained AMENDMENT_NOTE appended to the study's journal when the amendment is recorded (protocol review C2, M1): it anchors the amendment
    in the chain; every ISSUE_COMPLETE AFTER it is governed by the population rule; earlier issues are classified and never changed."""
    cls = {b["origin"]: f"{b.get('grade')} complete issue before amendment {a['amendment']}: population = roster with a close (earlier rule); "
                        f"counted only by the earlier rules" for b in _bodies(journal) if b.get("kind") == "ISSUE_COMPLETE"}
    return {"kind": "AMENDMENT_NOTE", "policy": POLICY, "amendment_sha256": a["sha256"], "amendment": a["amendment"], "recorded_utc": a["recorded_utc"],
            "classification": dict(sorted(cls.items())), "governs": "every ISSUE_COMPLETE after this note in the chain", "records_changed": 0}


def notes_for(journal: Path, number: int) -> list[dict]:
    return [b for b in _bodies(journal) if b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == POLICY and b.get("amendment") == number]


def load_anchored(path: Path, journal: Path, number: int, parent_sha256: str, canon) -> dict | None:
    """the recorded amendment, verified against its ONE note in the journal; None while neither exists. Fails closed when the note and the file
    disagree, when the file is missing, and when more than one note exists (a delete-and-re-record would otherwise un-govern earlier issues)."""
    import json
    notes = notes_for(journal, number)
    if len(notes) > 1:
        raise SystemExit(f"AMENDMENT_NOTE_DUPLICATE: the journal holds {len(notes)} notes for amendment {number}; nothing issued")
    if not path.exists():
        if notes:
            raise SystemExit(f"AMENDMENT_FILE_MISSING: the journal anchors amendment {number} ({notes[-1]['amendment_sha256'][:12]}) but its file is absent; nothing issued")
        return None
    a = json.loads(path.read_text())
    assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], f"amendment {number} hash"
    assert a["parent_sha256"] == parent_sha256, f"amendment {number} parent"
    if not notes:
        raise SystemExit(f"AMENDMENT_NOT_ANCHORED: amendment {number} exists but the journal holds no note for it; nothing issued")
    assert notes[-1]["amendment_sha256"] == a["sha256"], f"amendment {number} hash"
    return a


def governed_after(recs: list[dict], am: dict | None) -> int | None:
    """chain position of the amendment's note (an ISSUE_COMPLETE at a later position is governed); None when not recorded."""
    if am is None:
        return None
    pos = [k for k, b in enumerate(recs) if b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == POLICY and b.get("amendment") == am["amendment"]]
    if len(pos) != 1 or recs[pos[0]]["amendment_sha256"] != am["sha256"]:
        raise SystemExit(f"AMENDMENT_NOTE_DUPLICATE: amendment {am['amendment']} must have exactly one note matching its hash ({len(pos)} found)")
    return pos[0]


def record(path: Path, journal: Path, build, number: int, parent_sha256: str, canon) -> dict:
    """record an amendment ONCE: refuses when a note for it exists (AMENDMENT_ALREADY_ANCHORED); when the file exists without a note (a crash between
    the two writes) the file is verified and only the missing note is appended; otherwise writes the file, then the note. Run under the study lock."""
    import json
    from app.forecast.hindcast import Ledger
    if notes_for(journal, number):
        raise SystemExit(f"AMENDMENT_ALREADY_ANCHORED: the journal already holds a note for amendment {number}; never re-recorded")
    if path.exists():
        a = json.loads(path.read_text())
        assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], f"amendment {number} hash"
        assert a["parent_sha256"] == parent_sha256, f"amendment {number} parent"
        recovered = True
    else:
        a = build()
        a["sha256"] = canon(a)
        path.write_text(json.dumps(a, indent=1))
        recovered = False
    journal.parent.mkdir(parents=True, exist_ok=True)
    Ledger(journal).append(note_for(a, journal))
    return {"sha256": a["sha256"], "recovered_missing_note": recovered}


def issued_population(c: dict, i: int, roster_members) -> dict:
    """{'roster_with_close': [...], 'issued': [...], 'excluded': {a: {...}}} for the live origin i. `roster_members` is pitroster's member array."""
    import stack_live_inputs as SL
    row_of, bp, el = c["row_of"], c["bp"], c["bf"]["eligible"]
    with_close = [int(a) for a in roster_members if row_of[a] >= 0 and np.isfinite(bp.close[row_of[a], i])]
    issued = [a for a in with_close if bool(el[int(row_of[a]), i])]
    excluded = SL.ineligible_live_rows(c, i, with_close)
    assert set(excluded) == {str(a) for a in with_close if a not in set(issued)}, "eligibility explanation disagrees with the eligibility mask"
    return {"rule": RULE, "roster": int(len(roster_members)), "roster_with_close": with_close, "issued": issued, "excluded": excluded}


def amendment_text(*, study: str, number: int, parent_sha256: str, journal: str, emit_file: Path, res: Path, evaluation_not_before: str, recorded_utc: str) -> dict:
    """the one eligibility amendment for STACK_FWD_v1 (amendment 3) and STACK_FWD_v2 (amendment 2); the journal is read for counts and grades only."""
    import json
    jp = res / journal / "predictions.ndjson"
    bodies = [json.loads(x)["body"] for x in jp.read_text().splitlines() if x.strip()] if jp.exists() else []
    comp = [b for b in bodies if b.get("kind") == "ISSUE_COMPLETE"]
    op = res / journal / "outcomes.ndjson"
    root = Path(__file__).resolve().parents[2]
    return {
        "schema": "TR_PREREGISTRATION_AMENDMENT", "candidate_version": study, "amendment": number, "parent_sha256": parent_sha256,
        "recorded_utc": recorded_utc,
        "authority": "owner directive of 9 Dec 2026 (final market-data reconstruction, population qualification and sustained forecasting), Part I s2 item 1: "
                     "'A narrowly scoped STACK_FWD v1/v2 eligibility amendment that aligns qualified live inference with a verified, point-in-time-valid "
                     "historical eligibility rule.'",
        "defect": "the registration issues the as-of liquid-250 roster with a finite exchange close; the models were trained on the frozen issuance "
                  "(TR_LIQUID250_ISSUANCE_V1) = that roster AND panelfeat eligibility. On 2026-12-04 9 of 239 live rows were outside the training "
                  "population (CAMS, CUPID, HDFCAMC, LICI, TDPOWERSYS: an unadjusted split or bonus produced a fake > 35% fall inside the 253-session "
                  "window; POLICYBZR: a -36.0% day with no corporate action on record; ICICIAMC, MEESHO, SHADOWFAX: 235/242/210 of 253 bars), and the "
                  "live feature ranks were taken over 239 names instead of the training definition. Reproduced from the raw exchange files by an "
                  "implementation reading the raw files with its own reader (eligibility_reference_20261209.py: 3,210/3,210 historical roster rows at 13 "
                  "origins, 239/239 and 240/240 live; it shares the panel calendar, identity chains and roster with production) and by protocol reviewer C2: "
                  "the current eligibility mask on the as-of roster equals the frozen training issuance at 773/773 origins.",
        "change_population": {"rule": RULE,
                              "populations": {"C_context_roster": "unchanged; the registered as-of breadth is computed over it (amendment 2 code, pinned)",
                                              "D_issued": "C with a finite close AND panelfeat eligible at the origin",
                                              "excluded": "recorded per issue in ISSUE_COMPLETE.inputs.population with reasons; never refilled, never scored, no forecast record"},
                              "cross_sectional_ranks": "over the issued rows D, exactly as at every training origin",
                              "availability_at_cutoff": "every predicate reads sessions <= the origin only (causal panelfeat); no outcome, no later corporate-action "
                                                        "confirmation and no post-origin observation is used",
                              "historical_vs_live": "the 35% rule is the training rule's mechanical guard against unadjusted corporate actions; it also excludes "
                                                    "genuine large moves (POLICYBZR) exactly as it did in training"},
        "unchanged": ["models and their fit specification", "the 53/48 features and their code", "the refit schedule (a refit after 13 PROSPECTIVE complete issues since the last fit, as "
                      "implemented) and the training rows (the historical issuance is already D)", "target, entry and exit", "the model-input gate and every pinned file of the breadth amendment",
                      "the primary statistic, threshold, number of counted origins and the not-before date"],
        "counting": "an origin counts for the primary evaluation only with a PROSPECTIVE complete issue whose input gate QUALIFIED (breadth amendment) AND, "
                    "for every ISSUE_COMPLETE that follows this amendment's AMENDMENT_NOTE in the study's hash-chained journal, "
                    "ISSUE_COMPLETE.inputs.population.amendment_sha256 equal to this amendment. An issue before the note keeps its issued population: the "
                    "new rule is never applied retroactively to remove observations. Emit and status fail closed when the note and this file disagree "
                    "(AMENDMENT_FILE_MISSING, AMENDMENT_NOT_ANCHORED, hash).",
        "effective_boundary": "the first complete issue written after the note; origin 2026-12-11 if recorded before Fri 11 Dec 2026 18:30 IST, else the "
                              "first later origin",
        "evaluation_coverage": {"primary": "per-origin IC over each counted issue's issued rows (unchanged statistic)",
                                "sensitivity_S3": "every counted origin restricted to rows eligible under this rule (earlier issues: drop the rows their gate "
                                                  "receipt flagged ROWS_INELIGIBLE_UNDER_TRAINING_RULE); reported beside the primary, never decisive"},
        "epoch": "same confirmation design and epoch: the change aligns serving with the registered training population; complete issues before it are "
                 "listed below with their grades",
        "issues_before_this_amendment": [{"origin": b["origin"], "grade": b.get("grade"), "records": b.get("records"),
                                          "input_gate": ((b.get("inputs") or {}).get("input_gate") or {}).get("status")} for b in comp],
        "pre_outcome_classification": "the 2026-12-04 issue (already PROSPECTIVE_DEFECTIVE_INPUT: breadth) also read announcement features from the "
                                      "per-symbol files captured 19 Nov 2026 (no announcement after that date); recorded here, no record changed",
        "announcement_view": "data maintenance, not a method change: from this release the per-symbol announcement files that A1's registered reader opens "
                             "are extended with the records the feed published after each file's capture (ann_legacy_view.py); every historical feature "
                             "through 2026-10-19 is byte-identical; an emit refuses ANNOUNCEMENT_VIEW_STALE when the view lags the synced store",
        "power": "issued rows fall from ~239 to ~230 per origin: the per-origin IC standard error changes by about 2% (sqrt(239/230)); the stated power is unchanged",
        "outcome_access": {"outcomes_recorded_at_amendment": sum(1 for x in op.read_text().splitlines() if x.strip()) if op.exists() else 0,
                           "statement": "no outcome of any forward record was read to design this amendment"},
        "evaluation_not_before": evaluation_not_before,
        "code": {"pinned": pinned_code(), "emit_file": {"path": str(emit_file.relative_to(root)), "sha256": hashlib.sha256(emit_file.read_bytes()).hexdigest()},
                 "reference": "tools/personal/eligibility_reference_20261209.py"},
    }


def check(am: dict | None) -> str | None:
    """None when this file equals what the amendment pinned; else the refusal reason."""
    if am is None:
        return None
    pin = am.get("code", {}).get("pinned", {})
    now = pinned_code()
    changed = sorted(k for k in now if pin.get(k) != now[k])
    if changed:
        return f"POPULATION_CODE_CHANGED: {', '.join(changed)} differ from the files the eligibility amendment pinned; nothing issued"
    return None
