#!/usr/bin/env python3
"""REV_FWD_v1: forward-only prospective ranking record of FREE analyst-expectation revisions (Yahoo Finance analysis data; analyst_snapshot.py).
Yahoo keeps no history, so this signal cannot be backtested: it is tested only on records written before each origin's next open. Own registration
(docs/forecasting/preregistration-rev-fwd-v1.json) and own hash-chained journal (private-data/research/rev-fwd/); never reads or writes
DIST_RISK_v1, RANGE_IV_v1, STACK_FWD_v1, the refresh or the scheduler. Manual weekly step, after the Friday exchange files are held.

  register   write the frozen registration (refuses to overwrite)
  emit       snapshot (if absent) + score the as-of liquid-250 roster for the latest held session; grade PROSPECTIVE / LATE / PILOT
  score      matured outcomes (RANGE_IV_v1 scorer: next regular open -> 20th regular close, share multiplier); complete issues only
  status     counts only"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "rev-fwd"
EXCH = RES / "nse-bhavcopy"
REG = ROOT / "docs" / "forecasting" / "preregistration-rev-fwd-v1.json"
AMEND = ROOT / "docs" / "forecasting" / "preregistration-rev-fwd-v1-amendment-1.json"
MIN_ANALYSTS = 3
COMPONENTS = ("rev30_0y", "net_rev30_0y", "rec_change_1m")


def canon(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def register():
    if REG.exists():
        raise SystemExit("registration exists; never rewritten")
    r = {"schema": "TR_PREREGISTRATION", "candidate_version": "REV_FWD_v1", "registered_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         "status": "PROSPECTIVE_RECORD (no forward record exists at registration; a pilot snapshot of 2026-11-25 informed coverage only, no return was read)",
         "question": "Do free analyst-expectation revisions rank liquid-250 stocks by their next-20-session return on genuinely fresh weekly origins?",
         "source": "Yahoo Finance analysis data via yfinance (eps_trend 0y current and 30daysAgo; eps_revisions 0y up/down last 30 days; earnings_estimate 0y "
                   "numberOfAnalysts; recommendations 0m and -1m); owner authorisation 25 Nov 2026 for free official or unofficial sources",
         "score": "REV = mean of the within-origin percentile ranks of the available components among scored names: rev30_0y = (EPS0y current - 30 days ago) / "
                  "|30 days ago|; net_rev30_0y = (up - down last 30 days) / analysts; rec_change_1m = net buy share (strongBuy+buy-sell-strongSell)/total at 0m minus -1m. "
                  f"A name is scored only with >= {MIN_ANALYSTS} analysts (0y) and >= 1 component; others are recorded UNSCORED (never zero)",
         "roster": "as-of liquid-250 members at the origin (app.forecast.pitroster.roster_at on exchange traded value, liquid_top 250, min_observed 120) with a "
                   "finite exchange close at the origin",
         "origin_and_grade": "origin = the last regular session of the ISO week; PROSPECTIVE only if the snapshot fetch and the complete issue are both before the next "
                             "regular open (09:15 IST); otherwise LATE; any other session PILOT; one complete issue per origin (ISSUE_COMPLETE marker)",
         "target": "log(exchange close at the 20th regular session after the origin x share multiplier / exchange open of the first regular session after it) "
                   "(RANGE_IV_v1 scorer); unresolved outcomes recorded and excluded",
         "evaluation": {"when": "once, after 156 counted origins have matured (about three years; not before 2029-11-30)",
                        "primary": "mean within-origin Spearman IC of REV vs the realised target over counted origins (scored names); CLAIM if the conservative "
                                   "stack p (app.forecast.inference.conservative_stack, block 26) < 0.025 and the mean > 0",
                        "secondary_descriptive": ["paired IC of (STACK_FWD_v1 rank + REV rank)/2 vs STACK_FWD_v1 rank alone on common names and origins",
                                                  "each component's IC", "IC on names with >= 10 analysts"],
                        "power_stated_in_advance": "with the A1 per-origin uncertainty (SE ~0.0139 at 407 overlapping origins) power ~0.61 at a true IC 0.05 and ~0.27 "
                                                   "at 0.03 for 156 origins; the incremental comparison over STACK is not powered",
                        "no_interim_look": "status shows counts only; no IC, loss or outcome is displayed or used before the evaluation"},
         "separation": "own journal (private-data/research/rev-fwd/); no other forward study is read or written; STACK_FWD_v1 forecasts are read only at evaluation"}
    r["sha256"] = canon(r)
    REG.write_text(json.dumps(r, indent=1))
    print("registered", r["sha256"])


def registration() -> dict:
    r = json.loads(REG.read_text())
    assert canon({k: v for k, v in r.items() if k != "sha256"}) == r["sha256"], "registration hash"
    return r


def amendment() -> dict | None:
    """amendment 1 (acquisition quality and minimum coverage, 9 Dec 2026); None while not recorded (the emit then issues as registered)."""
    notes = _notes()
    if len(notes) > 1:
        raise SystemExit(f"AMENDMENT_NOTE_DUPLICATE: the journal holds {len(notes)} notes for REV_FWD_v1 amendment 1; nothing issued")
    if not AMEND.exists():
        if notes:
            raise SystemExit(f"AMENDMENT_FILE_MISSING: the journal anchors REV_FWD_v1 amendment 1 ({notes[-1]['amendment_sha256'][:12]}) but its file is absent; nothing issued")
        return None
    a = json.loads(AMEND.read_text())
    assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "amendment 1 hash"
    assert a["parent_sha256"] == registration()["sha256"], "amendment 1 parent"
    if not notes:
        raise SystemExit("AMENDMENT_NOT_ANCHORED: REV_FWD_v1 amendment 1 exists but the journal holds no note for it; nothing issued")
    assert notes[-1]["amendment_sha256"] == a["sha256"], "amendment 1 hash"
    return a


def _notes() -> list[dict]:
    return [b for b in _bodies() if b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == "TR_REV_COVERAGE_V1" and b.get("amendment") == 1]


def _bodies() -> list[dict]:
    p = OUT / "predictions.ndjson"
    return [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def amend():
    """Amendment 1: classify every expected response and refuse an issue below the frozen coverage policy (rev_coverage.py, pinned)."""
    import rev_coverage as RC
    with run_lock() as got:
        if not got:
            raise SystemExit("LOCKED: an emit or score is running; record the amendment afterwards")
        if _notes():                                              # checked INSIDE the lock (review C2 delta-2, residual 1)
            raise SystemExit("AMENDMENT_ALREADY_ANCHORED: the journal already holds a note for REV_FWD_v1 amendment 1; never re-recorded")
        return _amend(RC)


def _amend(RC):
    p = OUT / "predictions.ndjson"
    bodies = [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
    op = OUT / "outcomes.ndjson"
    a = {"schema": "TR_PREREGISTRATION_AMENDMENT", "candidate_version": "REV_FWD_v1", "amendment": 1, "parent_sha256": registration()["sha256"],
         "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         "authority": "owner directive of 9 Dec 2026, Part I s2 item 2: 'A REV_FWD_v1 acquisition-quality and minimum-coverage amendment, justified and frozen "
                      "before examining outcomes.'",
         "defect": "the registration completes and counts an issue whatever share of the expected analyst responses were acquired or scorable, and it "
                   "records a failed request and a genuinely absent estimate identically (UNSCORED)",
         "change": {"classification": "rev_coverage.py module docstring (ten classes; one per expected security; denominators fixed by the expected population)",
                    "policy": {"acquisition_min": RC.ACQ_MIN, "scorable_min": RC.SCORABLE_MIN, "retries": f"at most {len(RC.RETRY_WAITS_S)} further passes after {RC.RETRY_WAITS_S} s, "
                               "retryable classes only", "stale_hours": RC.STALE_HOURS},
                    "justification": "rev_coverage.py docstring: of three held snapshots the classifier accepts two as as-of snapshots (2026-11-25: 225/225 "
                                     "acquired, 0.880 scorable; 2026-12-04: 239/239, 0.862); the third (2026-11-26) was a pre-close pilot classified STALE "
                                     "in full, so 1 of 3 would be refused and the acquisition floor rests on two valid observations; every unscored name in "
                                     "the valid snapshots was structural and stable; outcome-blind evidence only",
                    "rate_limit": "a provider refusal (401/403/429) stops the run inside analyst_snapshot before any receipt; the weekly chain records an ERROR "
                                  "and retries in a later round (RATE_LIMITED is not reached in-run)",
                    "scoring": "only symbols classed OK_SCORABLE are scored",
                    "suspect_drop": "a name that had >= 3 analysts in its previous snapshot and now shows fewer is retried; if the drop is genuine it counts "
                                    "as an acquisition failure for that one week only (the next week's prior is the lower count); the 0.95 floor bounds the effect",
                    "records": "each FORECAST record carries its response class; ISSUE_COMPLETE carries the coverage receipt (sha256) and this amendment's hash",
                    "refusal": "below policy after retries: nothing written, reason COVERAGE_INSUFFICIENT (retryable by the weekly chain until the registered "
                               "deadline; then the origin is MISSED, never backdated)"},
         "unchanged": ["score, components and the 3-analyst rule", "population, origin, grade and deadline", "target and scorer", "evaluation, threshold, 156 "
                       "counted origins and the not-before date"],
         "counting": "an origin counts only with a PROSPECTIVE complete issue; for an issue written after this amendment is recorded, its ISSUE_COMPLETE must "
                     "carry a QUALIFIED coverage receipt under this amendment",
         "power": "the two valid held snapshots both qualify (the pre-close pilot would be refused); at the stated power a refusal of k origins delays "
                  "the evaluation by k weeks (the count of 156 is unchanged)",
         "effective_boundary": "the first complete issue after this amendment's AMENDMENT_NOTE in the journal: origin 2026-12-11 if recorded before Fri "
                               "11 Dec 2026 18:30 IST, else the first later origin",
         "issues_before_this_amendment": [{"origin": b["origin"], "grade": b["grade"], "records": b["records"], "scored": b["scored"]} for b in bodies if b.get("kind") == "ISSUE_COMPLETE"],
         "pre_outcome_classification": {"2026-12-04": "complete acquisition (239/239 responses), scorable 206/239 = 0.862; the 33 unscored are structural "
                                                      "(10 with no analyst count and 4 with no estimates, at least 6 of these 14 ETFs; 19 with 1-2 "
                                                      "analysts); under this policy it would QUALIFY; it stays counted as issued, no record changed"},
         "outcome_access": {"outcomes_recorded_at_amendment": sum(1 for x in op.read_text().splitlines() if x.strip()) if op.exists() else 0,
                            "statement": "no REV outcome was read to design this amendment"},
         "code": {"pinned": {"rev_coverage": RC.code_sha256()}, "emit_file": {"path": "tools/personal/rev_fwd.py", "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}}
    a["sha256"] = canon(a)
    from app.forecast.hindcast import Ledger
    OUT.mkdir(parents=True, exist_ok=True)
    note = {"kind": "AMENDMENT_NOTE", "policy": "TR_REV_COVERAGE_V1", "amendment_sha256": a["sha256"], "amendment": 1, "recorded_utc": a["recorded_utc"],
            "classification": {b["origin"]: f"{b['grade']} complete issue before amendment 1: no coverage receipt; counted by the registration's rule"
                               for b in bodies if b.get("kind") == "ISSUE_COMPLETE"},
            "governs": "every ISSUE_COMPLETE after this note in the chain", "records_changed": 0}
    recovered = AMEND.exists()
    if recovered:                                                 # a crash between the two writes: verify the file and append only the missing note
        a = json.loads(AMEND.read_text())
        assert canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "amendment 1 hash"
        assert a["parent_sha256"] == registration()["sha256"], "amendment 1 parent"
        note["amendment_sha256"], note["recorded_utc"] = a["sha256"], a["recorded_utc"]
    else:
        AMEND.write_text(json.dumps(a, indent=1))
    Ledger(OUT / "predictions.ndjson").append(note)               # anchors the amendment in the hash chain (protocol review C2, M1)
    print("amendment 1", a["sha256"])


def sleep(s: float) -> None:
    """seam for the isolated tests."""
    import time
    time.sleep(s)


def counts(issue_complete: dict, am: dict | None, governed: bool) -> bool:
    """a PROSPECTIVE complete issue; one after the amendment's note in the chain (governed) also needs a QUALIFIED coverage receipt under it."""
    if issue_complete.get("grade") != "PROSPECTIVE":
        return False
    if am is None or not governed:
        return True
    cov = issue_complete.get("coverage") or {}
    return cov.get("status") == "QUALIFIED" and cov.get("amendment_sha256") == am["sha256"]


@contextlib.contextmanager
def run_lock():
    OUT.mkdir(parents=True, exist_ok=True)
    fh = open(OUT / ".run.lock", "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        yield False
        return
    try:
        yield True
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()


def score_frame(feat: pd.DataFrame) -> pd.DataFrame:
    f = feat[feat.n_analysts_0y.fillna(0) >= MIN_ANALYSTS].copy()
    for c in COMPONENTS:
        f[c + "_r"] = f[c].rank(pct=True)
    f["rev"] = f[[c + "_r" for c in COMPONENTS]].mean(axis=1, skipna=True)
    return f[f.rev.notna()]


def emit() -> dict:
    with run_lock() as got:
        if not got:
            return {"records_written": 0, "reason": "LOCKED"}
        return _emit()


def _emit() -> dict:
    import analyst_snapshot as AS
    import liquid250_benchmark_20261125 as L
    import range_iv_shadow as RV
    from app.forecast import pitroster as PR
    from app.forecast.hindcast import Ledger
    import rev_coverage as RC
    reg = registration()
    am = amendment()
    why = RC.check(am)
    if why:
        return {"records_written": 0, "reason": why}
    c = L.ctx()
    dates = list(c["bp"].dates)
    origin = dates[-1]
    od = dt.date.fromisoformat(origin)
    cal = RV.cal()
    led_p = OUT / "predictions.ndjson"
    prior = [json.loads(x)["body"] for x in led_p.read_text().splitlines() if x.strip()] if led_p.exists() else []
    if any(r.get("kind") == "ISSUE_COMPLETE" and r["origin"] == origin for r in prior):
        return {"origin": origin, "records_written": 0, "reason": "already issued for this origin"}
    if od < cal.last_final_session(dt.datetime.now(dt.timezone.utc)):
        return {"origin": origin, "records_written": 0, "reason": f"STALE_INPUTS: panel ends {origin}; finish the Friday refresh and the RANGE_IV_v1 emit, then retry"}
    if not (EXCH / f"{origin}.zip").exists():
        return {"origin": origin, "records_written": 0, "reason": f"STALE_INPUTS: exchange file for {origin} not held"}
    i = len(dates) - 1
    ros = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
    row_of, bp, info = c["row_of"], c["bp"], c["info"]
    members = [int(a) for a in ros["members"] if row_of[a] >= 0 and np.isfinite(bp.close[row_of[a], i])]
    if not members:
        return {"origin": origin, "records_written": 0, "reason": "EMPTY_ROSTER"}
    syms = {a: info[a]["symbols"][-1] for a in members}
    sl = OUT / f"roster-{origin}.json"
    sl.parent.mkdir(parents=True, exist_ok=True)
    sl.write_text(json.dumps(sorted(set(syms.values()))))
    AS.snapshot(origin, str(sl))
    cov = None
    if am is not None:                                       # amendment 1: classify every expected response; bounded retries; refuse below policy
        expected = sorted(set(syms.values()))
        cov = RC.qualify(AS.OUT, origin, expected, dt.datetime.now(dt.timezone.utc), am["sha256"])
        deadline_utc = cal.open_after(od).astimezone(dt.timezone.utc)
        for wait in RC.RETRY_WAITS_S:
            if not RC.should_retry(cov, dt.datetime.now(dt.timezone.utc), wait, deadline_utc):   # bounded; never in an outage or near the deadline
                break
            sleep(wait)
            RC.prepare_retry(AS.OUT, origin, cov["retryable"])
            AS.snapshot(origin, str(sl))
            cov = RC.qualify(AS.OUT, origin, expected, dt.datetime.now(dt.timezone.utc), am["sha256"])
        with open(OUT / "coverage-receipts.ndjson", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(cov, sort_keys=True) + "\n")
        if cov["status"] != "QUALIFIED":
            return {"origin": origin, "records_written": 0, "reason": RC.failure_reason(cov), "coverage_receipt_sha256": cov["receipt_sha256"]}
    man = json.loads((AS.OUT / origin / "manifest.json").read_text())
    last_fetch = max(v["fetched_utc"] for v in man.values() if v.get("state") == "ok")
    feat = AS.features(origin)
    if cov is not None:                                       # amendment 1: only responses classed OK_SCORABLE are scored
        feat = feat[feat.symbol.map(lambda x: cov["by_symbol"].get(x) == "OK_SCORABLE")]
    sc = score_frame(feat).set_index("symbol")
    win = cal.planned_window(od, 20)
    deadline = cal.open_after(od)
    written = dt.datetime.now(dt.timezone.utc)
    counted = cal.week_origin(od) == od
    on_time = written < deadline.astimezone(dt.timezone.utc) and dt.datetime.fromisoformat(last_fetch) < deadline.astimezone(dt.timezone.utc)
    grade = ("PROSPECTIVE" if on_time else "LATE") if counted else "PILOT"
    led = Ledger(led_p)
    issue_id = hashlib.sha256(f"{origin}|{written.isoformat()}".encode()).hexdigest()[:16]
    n_scored = 0
    for a in members:
        s = syms[a]
        row = sc.loc[s] if s in sc.index else None
        led.append({"kind": "FORECAST", "candidate_version": "REV_FWD_v1", "registration_sha256": reg["sha256"], "issue_id": issue_id, "origin": origin, "a": a,
                    "ident": info[a]["ident"], "symbol": s, "state": "SCORED" if row is not None else "UNSCORED",
                    "response_class": cov["by_symbol"].get(s) if cov else None,
                    "rev": float(row["rev"]) if row is not None else None,
                    "components": {k: (float(row[k]) if row is not None and pd.notna(row[k]) else None) for k in COMPONENTS},
                    "n_analysts_0y": float(row["n_analysts_0y"]) if row is not None else None, "snapshot_sha256": (man.get(s) or {}).get("sha256"),
                    "entry_session": str(win.get("entry")), "exit_session": str(win.get("exit")), "grade": grade, "written_utc": written.isoformat(timespec="seconds")})
        n_scored += row is not None
    led.append({"kind": "ISSUE_COMPLETE", "origin": origin, "issue_id": issue_id, "records": len(members), "scored": n_scored, "grade": grade,
                "snapshot_last_fetch_utc": last_fetch, "exchange_sha256": hashlib.sha256((EXCH / f"{origin}.zip").read_bytes()).hexdigest(),
                "coverage": ({"status": cov["status"], "receipt_sha256": cov["receipt_sha256"], "amendment_sha256": am["sha256"], "acquisition_coverage": cov["acquisition_coverage"],
                              "scorable_coverage": cov["scorable_coverage"], "classes": cov["classes"]} if cov else None)})
    return {"origin": origin, "records_written": len(members), "scored": n_scored, "grade": grade}


def score() -> dict:
    with run_lock() as got:
        if not got:
            return {"scored": 0, "reason": "LOCKED"}
        import range_iv_shadow as RV
        from app.forecast.hindcast import Ledger
        p = OUT / "predictions.ndjson"
        if not p.exists():
            return {"scored": 0}
        allr = [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()]
        done_issues = {r["issue_id"] for r in allr if r.get("kind") == "ISSUE_COMPLETE"}
        recs = [r for r in allr if r.get("kind") == "FORECAST" and r.get("issue_id") in done_issues and r.get("state") == "SCORED"]
        op = OUT / "outcomes.ndjson"
        done = {(json.loads(x)["body"]["origin"], json.loads(x)["body"]["symbol"]) for x in op.read_text().splitlines() if x.strip()} if op.exists() else set()
        held = {f.stem for f in EXCH.glob("2*.zip")}
        led = Ledger(op)
        n = 0
        held_bc = {f.name[:10] for f in (RV.RES / 'nse-pr').glob('*-bc.csv')}
        c_score = RV.cal()
        for r in recs:
            if (r["origin"], r["symbol"]) in done:
                continue
            o = RV.score_outcome(r, held, held_bc, c_score)        # the RANGE_IV_v1 scorer (amendment 1), named by this study's registered target
            if o is None:
                continue                                              # not scoreable yet (exchange calendar, exit CM or Bc file)
            led.append({**o, "scorer": "RANGE_IV_v1+amendments-1-3"})
            n += 1
        return {"scored": n}


def status() -> dict:
    p, o = OUT / "predictions.ndjson", OUT / "outcomes.ndjson"
    recs = [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
    comp = [r for r in recs if r.get("kind") == "ISSUE_COMPLETE"]
    am = amendment() if (AMEND.exists() or p.exists()) else None
    pos = next((k for k, b in enumerate(recs) if am and b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == "TR_REV_COVERAGE_V1"), None)   # exactly one (amendment() checks)
    idx = {id(r): k for k, r in enumerate(recs)}
    return {"complete_issues": [{"origin": r["origin"], "grade": r["grade"], "records": r["records"], "scored": r["scored"],
                                 "coverage": (r.get("coverage") or {}).get("status", "NONE (before amendment 1)")} for r in comp],
            "counted_origins": len({r["origin"] for r in comp if counts(r, am, pos is not None and idx[id(r)] > pos)}), "needed": 156,
            "counting_rule": "a PROSPECTIVE complete issue; after amendment 1's AMENDMENT_NOTE in the chain also a QUALIFIED coverage receipt under it",
            "outcomes_recorded": sum(1 for x in o.read_text().splitlines() if x.strip()) if o.exists() else 0,
            "evaluation": "once, after 156 counted origins have matured; not before 2029-11-30; no IC or outcome is shown before then"}


if __name__ == "__main__":
    out = {"register": register, "amend": amend, "emit": emit, "score": score, "status": status}[sys.argv[1]]()
    if out is not None:
        print(json.dumps(out, default=str))
