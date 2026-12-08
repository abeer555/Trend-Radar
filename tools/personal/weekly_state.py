#!/usr/bin/env python3
"""Weekly issuance state of the five registered prospective studies for one weekly origin, DERIVED FROM THEIR OWN JOURNALS (never from a status file), so a
restart, a second process or a stale receipt cannot misreport it. Read-only; changes no study.

Per-study contractual windows (from each registration / tool, verified 2 Dec 2026):
  DIST_RISK_v1   PROSPECTIVE_SHADOW record written before the entry open minus 45 min (scheduled_refresh MARGIN; shadow_run enforces TR_ISSUE_DEADLINE_UTC)
  RANGE_IV_v1    FORECAST records with grade PROSPECTIVE: written before the next regular open (range_iv_shadow.emit: deadline = open_after(origin))
  STACK_FWD_v1   ISSUE_COMPLETE with grade PROSPECTIVE: written before the next regular open (stack_fwd._emit; amendment 1: only complete issues count)
  REV_FWD_v1     ISSUE_COMPLETE with grade PROSPECTIVE: snapshot fetch AND issue before the next regular open (rev_fwd.emit)
  STACK_FWD_v2   ISSUE_COMPLETE with grade PROSPECTIVE: as STACK_FWD_v1
States per study: PROSPECTIVE (counted) | WRITTEN_NOT_PROSPECTIVE (LATE / PILOT: kept, never counted) | PARTIAL (records without ISSUE_COMPLETE) | PENDING
(nothing yet, window open) | MISSED (nothing counted and its window has closed).

    weekly_state.py [ORIGIN]      (default: the latest weekly origin whose session is final)"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
STUDIES = ("DIST_RISK_v1", "RANGE_IV_v1", "STACK_FWD_v1", "REV_FWD_v1", "STACK_FWD_v2")
EMIT_STUDIES = STUDIES[1:]
DIST_MARGIN = dt.timedelta(minutes=45)


def _bodies(p: Path) -> list[dict]:
    out = []
    try:
        for line in p.read_text().splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line)["body"])
                except (ValueError, KeyError):
                    out.append({"kind": "UNPARSABLE"})
    except OSError:
        pass
    return out


def windows(origin: dt.date, cal) -> dict:
    opened = cal.open_after(origin)
    return {"entry_open": opened, "DIST_RISK_v1": opened - DIST_MARGIN, **{s: opened for s in EMIT_STUDIES}}


def study_state(study: str, origin: str, research: Path, margin_deadline: dt.datetime | None = None) -> dict:
    if study == "DIST_RISK_v1":
        recs = [b for b in _bodies(research / "shadow" / "distribution-forecasts.ndjson") if b.get("kind") == "DIST_PREDICTION" and b.get("origin_session") == origin]
        grades = sorted({b.get("evidence_grade") for b in recs})
        out = {"records": len(recs), "grades": grades, "state": "PROSPECTIVE" if "PROSPECTIVE_SHADOW" in grades else ("WRITTEN_NOT_PROSPECTIVE" if recs else None)}
        if margin_deadline is not None:                                   # the registered grade is 'before the entry'; the scheduler margin is open - 45 min
            late = [b for b in recs if b.get("evidence_grade") == "PROSPECTIVE_SHADOW" and b.get("written_utc")
                    and dt.datetime.fromisoformat(b["written_utc"]) >= margin_deadline]
            out["written_inside_45min_margin"] = len(late)
        return out
    if study == "RANGE_IV_v1":
        recs = [b for b in _bodies(research / "range-iv-shadow" / "predictions.ndjson") if b.get("kind") == "FORECAST" and b.get("origin") == origin]
        grades = sorted({b.get("grade") for b in recs})
        rc = None
        for line in (research / "range-iv-shadow" / "issue-receipts.ndjson").read_text().splitlines() if (research / "range-iv-shadow" / "issue-receipts.ndjson").exists() else []:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("origin") == origin and r.get("status") == "COMPLETE" and r.get("records_total") == len(recs):
                rc = r
        if recs and rc is None:
            st = "PARTIAL"                         # records without a matching COMPLETE receipt (8 Dec 2026): an interrupted issue is never read as complete
        else:
            st = "PROSPECTIVE" if grades == ["PROSPECTIVE"] else ("WRITTEN_NOT_PROSPECTIVE" if recs else None)
        return {"records": len(recs), "grades": grades, "receipt": None if rc is None else ("RECONCILED" if rc.get("reconciled_after_the_fact") else "AT_ISSUE"), "state": st}
    d = {"STACK_FWD_v1": "stack-fwd", "REV_FWD_v1": "rev-fwd", "STACK_FWD_v2": "stack-fwd-v2"}[study]
    bodies = [b for b in _bodies(research / d / "predictions.ndjson") if b.get("origin") == origin]
    comp = [b for b in bodies if b.get("kind") == "ISSUE_COMPLETE"]
    fc = [b for b in bodies if b.get("kind") == "FORECAST"]
    grades = sorted({b.get("grade") for b in comp})
    if comp:
        st = "PROSPECTIVE" if "PROSPECTIVE" in grades else "WRITTEN_NOT_PROSPECTIVE"
    else:
        st = "PARTIAL" if fc else None
    return {"records": len(fc), "complete_issues": len(comp), "grades": grades, "forecast_grades": sorted({str(b.get("grade")) for b in fc}), "state": st}


def state(origin: dt.date, now: dt.datetime | None = None, research: Path | None = None, cal=None) -> dict:
    from app.forecast import tradingcal as TC
    cal = cal or TC.load_default() or TC.WEEKDAY_ONLY
    research = research or trhome.research()
    now = (now or dt.datetime.now(IST)).astimezone(IST)
    w = windows(origin, cal)
    out = {"origin": origin.isoformat(), "evaluated_ist": now.isoformat(timespec="minutes"), "entry_open_ist": w["entry_open"].isoformat(timespec="minutes"), "studies": {}}
    for s in STUDIES:
        r = study_state(s, origin.isoformat(), research, margin_deadline=w["DIST_RISK_v1"] if s == "DIST_RISK_v1" else None)
        if r["state"] is None or r["state"] == "PARTIAL":
            r["state"] = ("MISSED" if r["state"] is None else "PARTIAL_MISSED") if now >= w[s] else (r["state"] or "PENDING")
        r["deadline_ist"] = w[s].isoformat(timespec="minutes")
        out["studies"][s] = r
    sts = [v["state"] for v in out["studies"].values()]
    out["all_prospective"] = all(x == "PROSPECTIVE" for x in sts)
    out["emits_complete"] = all(out["studies"][s]["state"] in ("PROSPECTIVE", "WRITTEN_NOT_PROSPECTIVE", "MISSED", "PARTIAL_MISSED") for s in EMIT_STUDIES)
    out["emits_pending"] = [s for s in EMIT_STUDIES if out["studies"][s]["state"] in ("PENDING", "PARTIAL")]
    return out


def main() -> int:
    from app.forecast import tradingcal as TC
    cal = TC.load_default() or TC.WEEKDAY_ONLY
    if len(sys.argv) > 1:
        o = dt.date.fromisoformat(sys.argv[1])
    else:
        o = cal.week_origin(cal.last_final_session(dt.datetime.now(IST)))
    print(json.dumps(state(o, cal=cal), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
