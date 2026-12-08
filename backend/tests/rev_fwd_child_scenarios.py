"""Child-process scenarios for test_rev_fwd.py: HOME is a temporary directory, the roster/panel, the Yahoo snapshot and the calendar are fakes."""
import datetime as dt, json, sys, types
from pathlib import Path
import numpy as np, pandas as pd
ROOT, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(ROOT / "backend")); sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome
assert str(trhome.research()).startswith(str(T))
import analyst_snapshot as AS, liquid250_benchmark_20261125 as L, range_iv_shadow as RV, rev_fwd as RF
import app.forecast.hindcast as H
from app.forecast import pitroster as PR
RF.REG = T / "prereg.json"; RF.EXCH.mkdir(parents=True, exist_ok=True)
RF.AMEND = T / "amend1.json"     # never the recorded repository amendment (it is hash-linked to the real registration, not this test's)
res = {}
def check(n, ok, d=""): res[n] = [bool(ok), str(d)]
N = 6; state = {"dates": None}
INFO = [{"ident": 10 + a, "symbols": [f"S{a}"]} for a in range(N)]
L.ctx = lambda: {"bp": types.SimpleNamespace(dates=tuple(state["dates"]), close=np.ones((N, len(state["dates"])))), "V": np.ones((N, len(state["dates"]))), "row_of": np.arange(N), "info": INFO}
PR.roster_at = lambda V, i, liquid_top=250, min_observed=120: {"members": np.arange(N)}
def fake_snapshot(origin, symbols_from=None):
    d = AS.OUT / origin; d.mkdir(parents=True, exist_ok=True); man = {}
    for k, s in enumerate(json.loads(Path(symbols_from).read_text())):
        n = 0 if s == "S5" else 5                                     # S5: no analysts -> UNSCORED, never zero
        rec = {"symbol": s, "eps_trend": [{"period": "0y", "current": 10 + k, "30daysAgo": 10}], "eps_revisions": [{"period": "0y", "upLast30days": k, "downLast30days": 1}],
               "earnings_estimate": [{"period": "0y", "numberOfAnalysts": n}], "recommendations": [{"period": "0m", "strongBuy": k, "buy": 1, "hold": 1, "sell": 0, "strongSell": 0},
               {"period": "-1m", "strongBuy": 0, "buy": 1, "hold": 1, "sell": 0, "strongSell": 0}]}
        (d / f"{s}.json").write_text(json.dumps(rec)); man[s] = {"state": "ok", "sha256": "x", "fetched_utc": FakeDT.NOW.isoformat()}
    (d / "manifest.json").write_text(json.dumps(man))
AS.snapshot = fake_snapshot
class FakeDT(dt.datetime):
    NOW = dt.datetime(2026, 11, 25, 12, tzinfo=dt.timezone.utc)
    @classmethod
    def now(cls, tz=None): return cls.NOW
RF.dt = types.SimpleNamespace(datetime=FakeDT, date=dt.date, timezone=dt.timezone, timedelta=dt.timedelta)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
def emit_for(o, now, file=True):
    state["dates"] = [d.isoformat() for d in pd.bdate_range("2026-11-02", o).date]
    if file: (RF.EXCH / f"{o}.zip").write_bytes(b"x")
    FakeDT.NOW = dt.datetime.fromisoformat(now).replace(tzinfo=IST).astimezone(dt.timezone.utc)
    return RF.emit()
def bodies(n="predictions.ndjson"):
    p = RF.OUT / n
    return [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
RF.register(); check("registration hash verifies", RF.registration()["sha256"])
r = emit_for("2026-11-27", "2026-11-28T10:00:00"); check("Friday before the next open -> PROSPECTIVE", r.get("grade") == "PROSPECTIVE", r)
b = [x for x in bodies() if x.get("kind") == "FORECAST"]
check("name without analysts recorded UNSCORED with no score (never zero)", any(x["symbol"] == "S5" and x["state"] == "UNSCORED" and x["rev"] is None for x in b))
sc = [x for x in b if x["state"] == "SCORED"]
check("scores are within-origin percentile means in (0, 1]; higher revision -> higher score", len(sc) == 5 and sc[-1]["rev"] > sc[0]["rev"] and all(0 < x["rev"] <= 1 for x in sc))
check("same origin refused", emit_for("2026-11-27", "2026-11-29T10:00:00").get("records_written") == 0)
check("midweek -> PILOT", emit_for("2026-12-02", "2026-12-02T20:00:00").get("grade") == "PILOT")
check("written after Monday 09:15 -> LATE", emit_for("2026-12-04", "2026-12-07T10:00:00").get("grade") == "LATE")
check("stale panel refused", "STALE" in emit_for("2026-12-11", "2026-12-19T10:00:00").get("reason", ""))
check("missing exchange file refused", "not held" in emit_for("2026-12-18", "2026-12-19T10:00:00", file=False).get("reason", ""))
with RF.run_lock() as g:
    check("concurrent run refused", g and emit_for("2026-12-18", "2026-12-19T10:00:00").get("reason") == "LOCKED")
RV.cm_frame = lambda s: pd.DataFrame({"open": [100.0] * N, "close": [101.0] * N}, index=[f"S{a}" for a in range(N)])
RV.share_effect = lambda sym, e, x: (1.0, False)
c0 = RF.score()
check("nothing scored before the exit file is held", not any(x["origin"] == "2026-11-27" for x in bodies("outcomes.ndjson")), c0)
pr = [x for x in bodies() if x.get("origin") == "2026-11-27" and x.get("kind") == "FORECAST"][0]
(RF.EXCH / f"{pr['entry_session']}.zip").write_bytes(b"x"); (RF.EXCH / f"{pr['exit_session']}.zip").write_bytes(b"x")
RF.score()
check("nothing scored before the exit's Bc file is held (RANGE_IV_v1 scorer amendment 1)", not any(x["origin"] == "2026-11-27" for x in bodies("outcomes.ndjson")))
(RV.RES / "nse-pr").mkdir(parents=True, exist_ok=True); (RV.RES / "nse-pr" / f"{pr['exit_session']}-bc.csv").write_text("SYMBOL,EX_DT,PURPOSE\n")
RF.score(); outs = [x for x in bodies("outcomes.ndjson") if x["origin"] == "2026-11-27"]
check("matured scoring covers SCORED names only (UNSCORED never scored)", len(outs) == 5 and all(x["symbol"] != "S5" for x in outs))
check("status counts only", set(RF.status()) == {"complete_issues", "counted_origins", "needed", "outcomes_recorded", "evaluation", "counting_rule"})
ok1 = H.verify_ledger(RF.OUT / "predictions.ndjson")[0]; ok2 = H.verify_ledger(RF.OUT / "outcomes.ndjson")[0]
check("hash chains verify", ok1 and ok2)
# ---- amendment 1 (9 Dec 2026): response classes, coverage policy, bounded retries, refusal, counting --------------------------------------------
import hashlib, rev_coverage as RC
N = 40
INFO = [{"ident": 10 + a, "symbols": [f"S{a}"]} for a in range(N)]
ATT, PLAN, WAITS = {}, {}, []
RF.sleep = lambda w: WAITS.append(w)
def rec_for(s, k, kind):
    if kind == "etf" or kind == "empty":
        return {"symbol": s, "eps_trend": [], "eps_revisions": [], "earnings_estimate": [], "recommendations": [], "analyst_price_targets": {}}
    n = 1 if kind == "thin" else 5
    return {"symbol": s, "eps_trend": [{"period": "0y", "current": 10 + k % 7, "30daysAgo": 10}], "eps_revisions": [{"period": "0y", "upLast30days": k % 4, "downLast30days": 1}],
            "earnings_estimate": [{"period": "0y", "numberOfAnalysts": n}], "recommendations": [{"period": "0m", "strongBuy": k % 3, "buy": 1, "hold": 1, "sell": 0, "strongSell": 0},
            {"period": "-1m", "strongBuy": 0, "buy": 1, "hold": 1, "sell": 0, "strongSell": 0}]}
def fake_snapshot2(origin, symbols_from=None):
    d = AS.OUT / origin; d.mkdir(parents=True, exist_ok=True)
    mp = d / "manifest.json"; man = json.loads(mp.read_text()) if mp.exists() else {}
    for k, s in enumerate(json.loads(Path(symbols_from).read_text())):
        if man.get(s, {}).get("state") == "ok":
            continue                                                  # the real snapshot skips what it already holds
        a = ATT[(origin, s)] = ATT.get((origin, s), 0) + 1
        kind = PLAN.get(origin, lambda s, a: "ok")(s, a)
        if kind == "ratelimit":
            raise SystemExit("stopping: HTTP Error 429: Too Many Requests")
        if kind == "error":
            man[s] = {"state": "URLError", "detail": "temporary failure in name resolution"}; continue
        body = json.dumps(rec_for(s, k, kind), sort_keys=True).encode(); (d / f"{s}.json").write_bytes(body)
        when = FakeDT.NOW - (dt.timedelta(days=5) if kind == "stale" else dt.timedelta(0))
        man[s] = {"state": "ok", "sha256": hashlib.sha256(body).hexdigest(), "fetched_utc": when.isoformat()}
    mp.write_text(json.dumps(man))
AS.snapshot = fake_snapshot2
FakeDT.NOW = dt.datetime(2027, 1, 1, 12, tzinfo=dt.timezone.utc)
RF.amend(); am = RF.amendment()
check("amendment 1 verifies, links to the registration and pins rev_coverage.py", am["parent_sha256"] == RF.registration()["sha256"] and am["code"]["pinned"]["rev_coverage"] == RC.code_sha256(), am["sha256"])
def last(o, kind): return [x for x in bodies() if x.get("kind") == kind and x["origin"] == o]
def receipts(): return [json.loads(x) for x in (RF.OUT / "coverage-receipts.ndjson").read_text().splitlines() if x.strip()]
PLAN["2027-01-08"] = lambda s, a: "etf" if s in ("S36", "S37") else ("thin" if s in ("S32", "S33", "S34") else "ok")   # never covered before
WAITS.clear(); r = emit_for("2027-01-08", "2027-01-09T10:00:00"); c = last("2027-01-08", "ISSUE_COMPLETE")
cls = {x["symbol"]: x["response_class"] for x in last("2027-01-08", "FORECAST")}
check("structural absence: uncovered names are OK_NO_ESTIMATES / OK_THIN, never retried, issue QUALIFIED with fixed denominators",
      r.get("grade") == "PROSPECTIVE" and c and c[0]["coverage"]["status"] == "QUALIFIED" and cls["S36"] == "OK_NO_ESTIMATES" and cls["S32"] == "OK_THIN"
      and not WAITS and abs(c[0]["coverage"]["scorable_coverage"] - 35 / 40) < 1e-12 and c[0]["coverage"]["acquisition_coverage"] == 1.0, (r, WAITS))
PLAN["2027-01-15"] = lambda s, a: "error" if s in ("S10", "S11", "S12", "S13") and a == 1 else "ok"
WAITS.clear(); r = emit_for("2027-01-15", "2027-01-16T10:00:00"); c = last("2027-01-15", "ISSUE_COMPLETE")
check("random failure, recovery after one bounded retry: QUALIFIED, the recovered names scored",
      c and c[0]["coverage"]["status"] == "QUALIFIED" and WAITS == [60] and all(ATT[("2027-01-15", f"S{k}")] == 2 for k in range(10, 14))
      and {x["symbol"]: x["state"] for x in last("2027-01-15", "FORECAST")}["S10"] == "SCORED", (r, WAITS))
n0 = len(bodies()); WAITS.clear()
PLAN["2027-01-22"] = lambda s, a: "error" if int(s[1:]) in range(20, 28) else "ok"           # one 'sector' of 8 names fails on every pass
r = emit_for("2027-01-22", "2027-01-23T10:00:00")
check("concentrated sector failure persisting through both retries -> COVERAGE_INSUFFICIENT, nothing written, FAILED receipt kept",
      "COVERAGE_INSUFFICIENT" in r.get("reason", "") and len(bodies()) == n0 and WAITS == [60, 300] and receipts()[-1]["status"] == "FAILED"
      and receipts()[-1]["classes"]["FETCH_ERROR"] == 8 and abs(receipts()[-1]["acquisition_coverage"] - 0.8) < 1e-12, r.get("reason"))
PLAN["2027-01-22"] = lambda s, a: "ok"
r = emit_for("2027-01-22", "2027-01-23T11:00:00")
check("the refused origin issues once the provider recovers (the weekly chain retries it)", r.get("grade") == "PROSPECTIVE", r)
PLAN["2027-01-29"] = lambda s, a: "stale" if int(s[1:]) < 10 and a == 1 else "ok"
WAITS.clear(); r = emit_for("2027-01-29", "2027-01-30T10:00:00"); c = last("2027-01-29", "ISSUE_COMPLETE")
check("stale responses (fetched before the origin close) are refetched, never used", c and c[0]["coverage"]["status"] == "QUALIFIED" and WAITS == [60]
      and all(ATT[("2027-01-29", f"S{k}")] == 2 for k in range(10)), WAITS)
n0 = len(bodies()); WAITS.clear()
PLAN["2027-02-05"] = lambda s, a: "error"
r = emit_for("2027-02-05", "2027-02-06T10:00:00")
check("total provider failure -> refused, nothing written, no in-run retries during an outage; failures never counted as absent estimates",
      "COVERAGE_INSUFFICIENT" in r.get("reason", "") and len(bodies()) == n0 and WAITS == [] and receipts()[-1]["classes"]["FETCH_ERROR"] == 40 and receipts()[-1]["classes"]["OK_NO_ESTIMATES"] == 0, r.get("reason"))
PLAN["2027-02-05"] = lambda s, a: "empty" if s == "S30" else "ok"                              # S30 had 5 analysts in earlier snapshots
base = ATT.get(("2027-02-05", "S30"), 0)
WAITS.clear(); r = emit_for("2027-02-05", "2027-02-06T11:00:00"); c = last("2027-02-05", "ISSUE_COMPLETE")
cls = {x["symbol"]: x["response_class"] for x in last("2027-02-05", "FORECAST")}
check("an empty response for a previously covered name is SUSPECT_EMPTY (an acquisition failure, retried), not a structural absence",
      cls["S30"] == "SUSPECT_EMPTY" and ATT[("2027-02-05", "S30")] - base == 3 and WAITS == [60, 300] and c[0]["coverage"]["classes"]["SUSPECT_EMPTY"] == 1
      and c[0]["coverage"]["status"] == "QUALIFIED", (cls.get("S30"), WAITS))
n0 = len(bodies())
PLAN["2027-02-12"] = lambda s, a: "ratelimit" if s == "S3" else "ok"
try:
    emit_for("2027-02-12", "2027-02-13T10:00:00"); stopped = False
except SystemExit as e:
    stopped = "429" in str(e)
check("provider rate limit stops the acquisition at once (no bypass, no retry inside the run), nothing written", stopped and len(bodies()) == n0)
H.Ledger(RF.OUT / "predictions.ndjson").append({"kind": "FORECAST", "origin": "2027-02-19", "issue_id": "nocov", "symbol": "S0", "state": "SCORED", "grade": "PROSPECTIVE", "written_utc": "2099-01-01T00:00:00+00:00"})
H.Ledger(RF.OUT / "predictions.ndjson").append({"kind": "ISSUE_COMPLETE", "origin": "2027-02-19", "issue_id": "nocov", "records": 1, "scored": 1, "grade": "PROSPECTIVE"})
st = RF.status()
_all = bodies(); _pos = next(k for k, b in enumerate(_all) if b.get("kind") == "AMENDMENT_NOTE" and b.get("amendment_sha256") == am["sha256"])
counted = {x["origin"] for k, x in enumerate(_all) if x.get("kind") == "ISSUE_COMPLETE" and RF.counts(x, am, k > _pos)}
check("counting: the issue before the amendment counts as issued; amended QUALIFIED issues count; an issue written after it without a coverage receipt does not",
      "2026-11-27" in counted and {"2027-01-08", "2027-01-15", "2027-01-22", "2027-01-29", "2027-02-05"} <= counted and "2027-02-19" not in counted
      and st["counted_origins"] == len(counted), sorted(counted))
orig = RC.code_sha256; RC.code_sha256 = lambda: "4" * 64; n0 = len(bodies())
r = emit_for("2027-02-26", "2027-02-27T10:00:00"); RC.code_sha256 = orig
check("coverage code changed after the amendment -> refused COVERAGE_CODE_CHANGED, nothing written", "COVERAGE_CODE_CHANGED" in r.get("reason", "") and len(bodies()) == n0, r.get("reason"))
try:
    RF.amend(); check("amendment 1 cannot be rewritten", False)
except SystemExit:
    check("amendment 1 cannot be rewritten", True)
notes = [x for x in bodies() if x.get("kind") == "AMENDMENT_NOTE" and x.get("policy") == "TR_REV_COVERAGE_V1"]
check("amendment 1 is anchored: one hash-chained AMENDMENT_NOTE classifying the earlier issues, no record changed",
      len(notes) == 1 and notes[0]["amendment_sha256"] == am["sha256"] and notes[0]["records_changed"] == 0 and "2026-11-27" in notes[0]["classification"], notes)
# a previously well-covered name dropping below 3 analysts is a suspected partial provider miss (retried), never silently structural
PLAN["2027-03-05"] = lambda s, a: "thin" if s == "S31" else "ok"
WAITS.clear(); base = ATT.get(("2027-03-05", "S31"), 0)
r = emit_for("2027-03-05", "2027-03-06T10:00:00"); c = last("2027-03-05", "ISSUE_COMPLETE")
cls = {x["symbol"]: (x["response_class"], x["state"]) for x in last("2027-03-05", "FORECAST")}
check("a name that had >= 3 analysts and now shows fewer is SUSPECT_DROP: retried, unscored, counted against acquisition",
      cls["S31"] == ("SUSPECT_DROP", "UNSCORED") and ATT[("2027-03-05", "S31")] - base == 3 and c[0]["coverage"]["classes"]["SUSPECT_DROP"] == 1, cls.get("S31"))
# near the deadline no retry wait is started (the chain's next round or MISSED instead)
PLAN["2027-03-12"] = lambda s, a: "error" if s == "S7" and a == 1 else "ok"
WAITS.clear()
r = emit_for("2027-03-12", "2027-03-15T09:12:00")                  # Monday 09:12 IST: a 60 s wait would end inside the 5-minute margin of the 09:15 open
check("no retry wait starts inside the deadline margin", WAITS == [] and ATT[("2027-03-12", "S7")] == 1, (WAITS, r))
# only OK_SCORABLE responses are scored: a stale file left on disk for a symbol whose retry failed is never read as a score
d0 = AS.OUT / "2027-03-19"; d0.mkdir(parents=True, exist_ok=True)
(d0 / "S9.json").write_text(json.dumps(rec_for("S9", 9, "ok")))   # an old file from an earlier attempt
PLAN["2027-03-19"] = lambda s, a: "error" if s == "S9" else "ok"
WAITS.clear(); r = emit_for("2027-03-19", "2027-03-20T10:00:00")
st9 = {x["symbol"]: (x["response_class"], x["state"], x["rev"]) for x in last("2027-03-19", "FORECAST")}
check("a failed response is never scored from an old file on disk", st9["S9"] == ("FETCH_ERROR", "UNSCORED", None), st9.get("S9"))
_saved = RF.AMEND.read_text(); RF.AMEND.unlink(); n0 = len(bodies())
try:
    r = emit_for("2027-03-26", "2027-03-27T10:00:00"); _why = r.get("reason", "")
except SystemExit as e:
    _why = str(e)
RF.AMEND.write_text(_saved)
check("amendment 1 file deleted after its note -> AMENDMENT_FILE_MISSING, nothing written", "AMENDMENT_FILE_MISSING" in _why and len(bodies()) == n0, _why)
check("hash chain verifies after the amendment scenarios", H.verify_ledger(RF.OUT / "predictions.ndjson")[0])
_cnt = RF.status()["counted_origins"]
_saved = RF.AMEND.read_text(); RF.AMEND.unlink()
try:
    RF.amend(); _ok = False
except SystemExit as e:
    _ok = "AMENDMENT_ALREADY_ANCHORED" in str(e)
RF.AMEND.write_text(_saved)
check("REV: re-recording after deleting the file is refused (AMENDMENT_ALREADY_ANCHORED); counting unchanged", _ok and RF.status()["counted_origins"] == _cnt)
_dup = [x for x in bodies() if x.get("kind") == "AMENDMENT_NOTE" and x.get("policy") == "TR_REV_COVERAGE_V1"][0]
H.Ledger(RF.OUT / "predictions.ndjson").append(dict(_dup)); n0 = len(bodies())
try:
    emit_for("2027-04-02", "2027-04-03T10:00:00"); _e = ""
except SystemExit as e:
    _e = str(e)
try:
    RF.status(); _s = ""
except SystemExit as e:
    _s = str(e)
check("REV: a duplicate note makes emit and status refuse (AMENDMENT_NOTE_DUPLICATE), nothing written",
      "AMENDMENT_NOTE_DUPLICATE" in _e and "AMENDMENT_NOTE_DUPLICATE" in _s and len(bodies()) == n0, (_e, _s))
print(json.dumps(res))
