#!/usr/bin/env python3
"""One operational lifecycle view of the five prospective studies (prospective evidence directive, 9 Dec 2026, Part V s13-s15). COUNTS AND DATES ONLY:
it runs each study's own status command and copies forward only ALLOW-LISTED keys whose values are integers, booleans or text without a decimal number
(recursively), so no interim performance value (IC, loss, coverage, return, calibration, p-value) passes even if a status command prints one (shadow_run.py status prints matured_mean_rank_ic of the exploratory
19 Nov ranking journal; it is dropped here). Planned windows come from the stored exchange calendar; a window outside it is WAIT_CALENDAR.
Reads no outcome file; writes nothing.

    lifecycle_view.py            print the view (JSON)"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
PY = ROOT / "backend/.venv312/bin/python"

STUDIES = {  # study -> (status tool, path to its block in the status JSON, needed, not-before, sealed decision)
    "DIST_RISK_v1": ("shadow_run.py", ("distribution_candidate",), 26, "2027-06-14", "distconfirm.confirm (single registered decision)"),
    "RANGE_IV_v1": ("range_iv_shadow.py", (), 52, "2027-11-26", "one evaluation after 52 counted origins"),
    "STACK_FWD_v1": ("stack_fwd.py", (), 156, "2029-11-26", "one evaluation after 156 counted origins (+ analysis note 1, gatekept secondary)"),
    "REV_FWD_v1": ("rev_fwd.py", (), 156, "2029-11-30", "one evaluation after 156 counted origins"),
    "STACK_FWD_v2": ("stack_fwd_v2.py", (), 156, "2029-11-30", "one evaluation after 156 counted origins"),
}
ALLOW = {"counted_origins", "needed", "outcomes_recorded", "prospective_issued_all", "abandoned_issues", "classification", "origins", "complete_issues",
         "prospective_issued_before_amendment_2", "prospective_issued_before_amendment_1", "prospective_not_counted_population_rule",
         "predictions", "predictions_prospective", "distinct_prospective_origins", "latest_origin", "matured_origins_prospective", "latest_forecasted",
         "latest_eligible", "evaluation", "performance"}
ROW_ALLOW = {"origin", "grade", "records", "input_gate", "coverage"}           # per-issue rows: never "scored" values beyond counts


SEALED_TEXT = "SEALED (no performance value before the study's registered evaluation)"
NUMERIC_TEXT = __import__("re").compile(r"\d\.\d")


def _clean(v):
    """values under allowed keys: integers, booleans, None and short text only, recursively. A float anywhere, or text that carries a decimal number,
    is withheld: counts are integers, and no interim statistic can pass even nested under an allowed key."""
    if isinstance(v, bool) or v is None or isinstance(v, int):
        return v
    if isinstance(v, float):
        return "[WITHHELD: non-integer value]"
    if isinstance(v, str):
        return "[WITHHELD: numeric text]" if NUMERIC_TEXT.search(v) else v
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return "[WITHHELD]"


def _filter(block: dict) -> dict:
    out = {}
    for k, v in block.items():
        if k not in ALLOW:
            continue
        if isinstance(v, list):
            v = [({kk: vv for kk, vv in x.items() if kk in ROW_ALLOW} if isinstance(x, dict) else x) for x in v]
        out[k] = SEALED_TEXT if k in ("performance", "evaluation") else _clean(v)
    return out


def window_state(origin: str, cal, last_held: str) -> dict:
    w = cal.planned_window(dt.date.fromisoformat(origin), 20)
    ent, ex = w["entry"].isoformat(), w["exit"].isoformat()
    if w["basis"] != "EXCHANGE_CALENDAR":
        st = "WAIT_CALENDAR"
    elif ex > last_held:
        st = "WAIT_MATURITY"
    else:
        st = "MATURED (the study's own scorer may score it; its evaluation stays sealed)"
    return {"entry": ent, "exit": ex, "basis": w["basis"], "state": st}


def view(status_runner=None, today: dt.date | None = None, week_state=None, cal=None, last_held: str | None = None) -> dict:
    import range_iv_shadow as RV
    import weekly_state as WS
    cal = cal or RV.cal()
    if last_held is None:
        held = sorted(p.stem for p in (RV.RES / "nse-bhavcopy").glob("2*.zip"))
        last_held = held[-1] if held else "0000-00-00"
    today = today or dt.date.today()

    def run_status(tool):
        if status_runner:
            return status_runner(tool)
        r = subprocess.run([str(PY), str(ROOT / "tools/personal" / tool), "status"], capture_output=True, text=True, cwd=str(ROOT), timeout=600)
        return json.loads(r.stdout)
    week = cal.week_origin(today) if hasattr(cal, "week_origin") else None
    pend = {}
    try:
        pend = (week_state or WS.state)(week) if week else {}
    except Exception as e:                       # noqa: BLE001
        pend = {"error": str(e)[:200]}
    out = {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "calendar_years": sorted(getattr(cal, "years", []) or []),
           "last_exchange_file": last_held, "this_week_origin": week.isoformat() if week else None, "this_week_state": pend, "studies": {}}
    for st, (tool, path, needed, nb, ev) in STUDIES.items():
        raw = run_status(tool)
        b = raw
        for p in path:
            b = b.get(p, {})
        f = _filter(b)
        origins = sorted({x["origin"] for x in (f.get("complete_issues") or f.get("origins") or []) if isinstance(x, dict) and "origin" in x})
        if st == "DIST_RISK_v1" and not origins:
            origins = sorted(o for o in raw.get("origins", []) if o >= "2026-11-20")
        f["issued_origin_windows"] = {o: window_state(o, cal, last_held) for o in origins}
        f["required_counted_origins"] = needed
        f["evaluation_not_before"] = nb
        f["evaluation_rule"] = ev
        f["evaluation_state"] = "SEALED"
        out["studies"][st] = f
    out["no_performance_values"] = "allow-listed keys only; no IC, loss, coverage, return, calibration or p-value is shown"
    return out


if __name__ == "__main__":
    print(json.dumps(view(), indent=1, default=str))
