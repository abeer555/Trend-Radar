"""Child-process scenarios for test_stack_fwd_v2.py (derived from the v1 suite; amendment checks replaced by registration-lineage checks) (STACK_FWD_v1 pre-issue checks, closure audit 25 Nov 2026).

Run ONLY by test_stack_fwd.py with HOME set to a temporary directory and TR_NSE_CALENDAR pointing at a synthetic calendar, so every default path of
stack_fwd (journal, models, exchange files, registration copies) resolves inside the disposable root. The data context, roster, feature build and
model fit are fakes; the registration and amendment are written fresh into the temporary root. Prints one JSON object: scenario -> [ok, detail]."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import pickle
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1])
T = Path(sys.argv[2])
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))

import trhome  # noqa: E402

assert str(trhome.research()).startswith(str(T)), "state root is not disposable"

import agg_all_signals_a1 as A  # noqa: E402
import liquid250_benchmark_20261125 as L  # noqa: E402
import range_iv_shadow as RV  # noqa: E402
import stack_fwd_v2 as SF  # noqa: E402
import app.forecast.hindcast as H  # noqa: E402
from app.forecast import pitroster as PR  # noqa: E402

for p in (SF.OUT, SF.EXCH):
    assert str(p).startswith(str(T)), p
DEFAULT_AMEND_V2 = SF.AMEND_V2
SF.REG, SF.AMEND_V2, SF.AMEND2_V2 = T / "prereg.json", T / "amend.json", T / "amend2.json"
SF.EXCH.mkdir(parents=True, exist_ok=True)
results: dict = {}


def check(name, ok, detail=""):
    results[name] = [bool(ok), str(detail)]


class FakeGBT:
    def predict(self, Z):
        return Z[:, 0] * 0.5


N = 5
state = {"dates": None, "members": np.arange(N), "ineligible": set()}
INFO = [{"ident": 100 + a, "symbols": [f"S{a}"]} for a in range(N)]


def fake_ctx():
    D = len(state["dates"])
    bp = types.SimpleNamespace(dates=tuple(state["dates"]), close=np.ones((N, D)))
    el = np.ones((N, D), bool)
    for a in state["ineligible"]:
        el[a, :] = False
    return {"bp": bp, "V": np.ones((N, D)), "row_of": np.arange(N), "info": INFO, "bf": {"eligible": el}}


L.ctx = fake_ctx
PR.roster_at = lambda V, i, liquid_top=250, min_observed=120: {"members": state["members"]}


def fake_build(origin, members):
    w = SF.OUT / "work"
    w.mkdir(parents=True, exist_ok=True)
    X = np.column_stack([np.arange(len(members), dtype=float), np.full(len(members), np.nan)])     # asof_breadth missing, as A1 leaves it for a live origin
    np.savez_compressed(w / "features.npz", X=X, names=np.array(["mom12_1", "asof_breadth"]))
    pd.DataFrame({"origin": origin, "i": len(state["dates"]) - 1, "a": members, "y": np.nan}).to_csv(w / "rows.csv.gz", index=False)
    (w / "families.json").write_text(json.dumps({"PRICE": ["mom12_1"]}))
    return w


fits = []


def fake_fit(work, s):
    meta = pd.read_csv(work / "rows.csv.gz")
    Z = np.load(work / "features.npz")["X"]
    fits.append(s)
    blob = pickle.dumps({"ridge": (np.array([1.0, 0.0]), np.array([0.0, 0.0]), 0.0), "gbt": FakeGBT(), "alpha": 1, "train_rows": 10, "last_train_origin_i": s})
    return blob, Z, meta


real_build = SF.build_features
SF.build_features, SF.fit_models = fake_build, fake_fit
import stack_live_inputs as SL  # noqa: E402
SL.live_breadth = lambda c, i: {"value": 0.5, "members": N, "definition": "fake"}
GATE = {"fail": False, "seen": []}


def fake_qualify(**kw):
    """stands in for the real gate (its real-data acceptance is gate_replay_20261208.py and test_model_input_gate.py); records what it was given."""
    X = np.load(kw["work"] / "features.npz", allow_pickle=True)
    live = (kw["meta"]["origin"] == kw["origin"]).to_numpy()
    GATE["seen"].append({"origin": kw["origin"], "members": kw["members"], "breadth": X["X"][live, list(X["names"]).index("asof_breadth")].tolist(), "amendment": kw.get("amendment_sha256")})
    hard = [{"check": "CONTEXT_MISSING", "feature": "asof_breadth"}] if GATE["fail"] else []
    return {"schema": "TR_MODEL_INPUT_GATE_V1", "study": kw["study"], "origin": kw["origin"], "status": "FAILED" if hard else "QUALIFIED", "hard_failures": hard,
            "warnings": [{"check": "SOURCE_STALE", "source": "orders_events"}], "info": {}, "live_feature_sha256": "f", "live_design_sha256": "d",
            "model_sha256": kw["h"], "amendment_sha256": kw.get("amendment_sha256"), "receipt_sha256": "r-" + kw["origin"] + str(len(GATE["seen"])),
            "gate_code_sha256": SL.pinned_code()["model_input_gate"]}


SF.qualify_inputs = fake_qualify
VIEW = {"why": None}
SF.announcement_view_check = lambda: VIEW["why"]
A.design = lambda X, meta, fam, names, use: (np.asarray(X, float), 1)


class FakeDT(dt.datetime):
    NOW = None

    @classmethod
    def now(cls, tz=None):
        return cls.NOW


SF.dt = types.SimpleNamespace(datetime=FakeDT, date=dt.date, timezone=dt.timezone, timedelta=dt.timedelta)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def emit_for(origin, now_ist, file=True):
    state["dates"] = [d.isoformat() for d in pd.bdate_range("2026-11-02", origin).date]
    if file:
        (SF.EXCH / f"{origin}.zip").write_bytes(f"exchange file {origin}".encode())
    FakeDT.NOW = dt.datetime.fromisoformat(now_ist).replace(tzinfo=IST).astimezone(dt.timezone.utc)
    return SF.emit()


def bodies(name="predictions.ndjson"):
    p = SF.OUT / name
    return [json.loads(x)["body"] for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


FakeDT.NOW = dt.datetime(2026, 11, 25, 12, 0, tzinfo=dt.timezone.utc)
SF.register()
reg = SF.registration()
r = emit_for("2026-11-20", "2026-11-23T10:00:00")
check("breadth incident: amendment 1 not recorded -> emit refused (fail closed), nothing written",
      "AMENDMENT_REQUIRED" in r.get("reason", "") and not (SF.OUT / "predictions.ndjson").exists() and not GATE["seen"], r.get("reason"))
SF.amend()
am = SF.amendment()
check("amendment 1 verifies, links to the v2 registration and records the breadth-section hash", am["parent_sha256"] == reg["sha256"] and am["breadth_section_sha256"] == SL.breadth_section_sha256(), am["sha256"])
v1 = json.loads((ROOT / "docs/forecasting/preregistration-stack-fwd-v1.json").read_text())["sha256"]
a1 = json.loads((ROOT / "docs/forecasting/preregistration-stack-fwd-v1-amendment-1.json").read_text())["sha256"]
check("v2 registration hash verifies and links to v1 and its amendment 1", reg["parent"] == {"version": "STACK_FWD_v1", "registration_sha256": v1, "amendment_1_sha256": a1})

# a legacy record without issue_id, like the live 2026-11-20 pipeline test: kept, never counted, never scored
SF.OUT.mkdir(parents=True, exist_ok=True)
H.Ledger(SF.OUT / "predictions.ndjson").append({"kind": "FORECAST", "candidate_version": "STACK_FWD_v1", "origin": "2026-11-13", "a": 0, "symbol": "S0",
                                                 "grade": "LATE", "entry_session": "2026-11-16", "exit_session": "2026-12-11"})

r = emit_for("2026-11-20", "2026-11-23T10:00:00")   # after Monday's open while the panel is current -> LATE
check("pilot-time fit on a LATE origin (as in the live journal)", r.get("grade") == "LATE" and len(fits) == 1, r)
r = emit_for("2026-11-27", "2026-11-28T10:00:00")
check("first eligible Friday before the next open -> PROSPECTIVE, REUSING the pilot-time model (v1 + amendment 1)",
      r.get("grade") == "PROSPECTIVE" and len(fits) == 1, f"{r.get('grade')}, fits={len(fits)}")
r = emit_for("2026-11-27", "2026-11-29T10:00:00")
check("same origin again -> refused, nothing written", r.get("records_written") == 0, r.get("reason"))
r = emit_for("2026-12-03", "2026-12-03T20:00:00")
check("midweek session -> PILOT", r.get("grade") == "PILOT", r.get("grade"))
r = emit_for("2026-12-04", "2026-12-07T10:00:00")
check("Friday written after Monday 09:15 -> LATE", r.get("grade") == "LATE", r.get("grade"))

comp = [b for b in bodies() if b.get("kind") == "ISSUE_COMPLETE" and b["origin"] == "2026-11-27"][0]
fc = [b for b in bodies() if b.get("kind") == "FORECAST" and b.get("issue_id") == comp["issue_id"]]
check("keyed identity: each record's ident and symbol come from its issuer id; one record per member; no duplicates",
      sorted(b["a"] for b in fc) == list(range(N)) and all(b["ident"] == INFO[b["a"]]["ident"] and b["symbol"] == INFO[b["a"]]["symbols"][-1] for b in fc), len(fc))
check("input provenance: ISSUE_COMPLETE records the origin's exchange file hash and the panel's last session",
      comp["inputs"]["exchange_sha256"] == hashlib.sha256((SF.EXCH / "2026-11-27.zip").read_bytes()).hexdigest() and comp["inputs"]["panel_last_session"] == "2026-11-27",
      comp.get("inputs"))

check("insider-feed provenance recorded (absent store -> 0 files, no date)", comp["inputs"]["insider_feed"] == {"files": 0, "newest_broadcast": None}, comp["inputs"].get("insider_feed"))
st_sha = hashlib.sha256(SF.SECTOR_TABLE.read_bytes()).hexdigest()
check("sector-table provenance: hash recorded and a content-addressed copy kept in the journal's inputs",
      comp["inputs"]["sector_table"]["sha256"] == st_sha and (SF.OUT / "inputs" / f"sector-table-{st_sha}.csv").read_bytes() == SF.SECTOR_TABLE.read_bytes())

for f in [d.isoformat() for d in pd.date_range("2026-12-11", periods=14, freq="7D").date]:   # 2026-12-25 is a holiday in the fixture calendar
    emit_for(f, (dt.date.fromisoformat(f) + dt.timedelta(days=1)).isoformat() + "T10:00:00")
idx = json.loads((SF.OUT / "models" / "index.json").read_text())
st = SF.status()
check("refit only after 13 counted origins since the last fit; holiday Friday not counted",
      len(fits) == 2 and [x["counted_at_fit"] for x in idx] == [0, 13] and st["counted_origins"] == 14, f"fits={len(fits)} idx={[x['counted_at_fit'] for x in idx]} counted={st['counted_origins']}")

orig, calls = H.Ledger.append, {"n": 0}


def boom(self, rec):
    calls["n"] += 1
    if calls["n"] == 3:
        raise OSError("simulated crash mid-issue")
    return orig(self, rec)


H.Ledger.append = boom
try:
    emit_for("2027-03-19", "2027-03-20T10:00:00")
    crashed = False
except OSError:
    crashed = True
H.Ledger.append = orig
retry = emit_for("2027-03-19", "2027-03-20T11:00:00")
aband = [b for b in bodies() if b.get("kind") == "ISSUE_ABANDONED" and b["origin"] == "2027-03-19"]
comp = [b for b in bodies() if b.get("kind") == "ISSUE_COMPLETE" and b["origin"] == "2027-03-19"]
check("crash mid-issue: partial issue abandoned, retry completes once, only the complete issue counts",
      crashed and len(aband) == 1 and len(comp) == 1 and comp[0]["records"] == N and SF.status()["counted_origins"] == 15, f"{len(aband)} {len(comp)} {retry.get('grade')}")
r = emit_for("2027-03-19", "2027-03-20T12:00:00")
check("after a complete issue the same origin is refused", r.get("records_written") == 0, r.get("reason"))

n0 = len(bodies())
r = emit_for("2027-03-26", "2027-04-03T10:00:00")
check("stale panel (behind the last final session) -> refused", "STALE" in r.get("reason", ""), r.get("reason"))
r = emit_for("2027-04-02", "2027-04-03T10:00:00", file=False)
check("origin exchange file missing -> refused", "not held" in r.get("reason", ""), r.get("reason"))
state["members"] = np.array([], dtype=int)
r = emit_for("2027-04-02", "2027-04-03T10:00:00")
check("empty roster -> refused (no zero-record issue)", "EMPTY" in r.get("reason", ""), r.get("reason"))
state["members"] = np.arange(N)
with SF.run_lock() as got:
    r_e = emit_for("2027-04-02", "2027-04-03T10:00:00")
    r_s = SF.score()
check("concurrent run: a second emit and a score are refused while the lock is held", got and "LOCKED" in r_e.get("reason", "") and "LOCKED" in r_s.get("reason", ""),
      f"{r_e.get('reason')} | {r_s.get('reason')}")
check("refusals wrote nothing", len(bodies()) == n0)
r = emit_for("2027-04-02", "2027-04-03T10:00:00")
check("the refused origin issues normally once inputs are complete and the lock is free", r.get("grade") == "PROSPECTIVE", r.get("grade"))

# breadth incident (8 Dec 2026): live breadth set before the gate; a hard gate failure refuses, writes nothing, keeps a receipt and no new model
idx_p = SF.OUT / "models" / "index.json"
n_idx, n_b, nf = len(json.loads(idx_p.read_text())), len(bodies()), len(fits)
GATE["fail"], SF.REFIT_EVERY = True, 1                          # a refit is due in this run
r = emit_for("2027-04-23", "2027-04-24T10:00:00")
GATE["fail"], SF.REFIT_EVERY = False, 13
rec = [json.loads(x) for x in (SF.OUT / "input-gate-receipts.ndjson").read_text().splitlines() if x.strip()]
check("input gate hard failure -> refused, nothing written, receipt kept, the model fitted in the refused run is not kept",
      "INPUT_GATE_FAILED" in r.get("reason", "") and "CONTEXT_MISSING" in r["reason"] and len(bodies()) == n_b and len(fits) == nf + 1
      and len(json.loads(idx_p.read_text())) == n_idx and rec[-1]["status"] == "FAILED" and rec[-1]["origin"] == "2027-04-23", r)
check("the gate saw the live breadth already written into the live rows (never the missing value) and the amendment hash",
      GATE["seen"][-1]["breadth"] == [0.5] * N and GATE["seen"][-1]["amendment"] == SF.amendment()["sha256"], GATE["seen"][-1])
r = emit_for("2027-04-23", "2027-04-24T11:00:00")
comp = [b for b in bodies() if b.get("kind") == "ISSUE_COMPLETE" and b["origin"] == "2027-04-23"]
fc = [b for b in bodies() if b.get("kind") == "FORECAST" and b["origin"] == "2027-04-23"]
check("after the gate passes the origin issues; ISSUE_COMPLETE binds the breadth, the gate receipt and amendment 1",
      (r.get("grade") == "PROSPECTIVE" and len(comp) == 1
      and comp[0]["inputs"]["input_gate"]["status"] == "QUALIFIED" and comp[0]["inputs"]["asof_breadth"]["value"] == 0.5 and comp[0]["amendment_sha256"] == SF.amendment()["sha256"]
      and all(b["amendment_sha256"] == SF.amendment()["sha256"] for b in fc) and len(fc) == N), comp[0].get("inputs", {}).get("input_gate") if comp else r)
check("the refused run left the origin issuable: no ISSUE_ABANDONED and no FORECAST from the refused attempt",
      not any(b.get("kind") == "ISSUE_ABANDONED" and b["origin"] == "2027-04-23" for b in bodies()))
H.Ledger(SF.OUT / "predictions.ndjson").append({"kind": "ISSUE_COMPLETE", "origin": "2027-06-04", "issue_id": "legacy", "records": N, "grade": "PROSPECTIVE", "inputs": {}})
st = SF.status()
check("counting (amendment 1): a PROSPECTIVE issue without a QUALIFIED gate (as 2026-12-04) is listed, kept and not counted",
      "2027-06-04" in st["prospective_issued_before_amendment_1"] and st["counted_origins"] == st["prospective_issued_all"] - 1, st)
orig_sec = SL.breadth_section_sha256
SL.breadth_section_sha256 = lambda: "0" * 64
n_b = len(bodies())
r = emit_for("2027-04-30", "2027-05-01T10:00:00")
SL.breadth_section_sha256 = orig_sec
check("live-breadth code changed after the amendment -> refused, nothing written", "BREADTH_SECTION_CHANGED" in r.get("reason", "") and len(bodies()) == n_b, r.get("reason"))
orig_pin = SL.pinned_code
SL.pinned_code = lambda: {**orig_pin(), "model_input_gate": "1" * 64}
r = emit_for("2027-04-30", "2027-05-01T10:00:00")
SL.pinned_code = orig_pin
check("gate code or a threshold changed after the amendment -> refused GATE_CHANGED, nothing written", "GATE_CHANGED" in r.get("reason", "") and len(bodies()) == n_b, r.get("reason"))
H.Ledger(SF.OUT / "predictions.ndjson").append({"kind": "ISSUE_COMPLETE", "origin": "2027-06-11", "issue_id": "foreign-gate", "records": N, "grade": "PROSPECTIVE",
                                                 "inputs": {"input_gate": {"status": "QUALIFIED", "gate_code_sha256": "2" * 64}}})
st2 = SF.status()
check("an issue whose receipt carries an unpinned gate hash is not counted", st2["counted_origins"] == st["counted_origins"] and "2027-06-11" in st2["prospective_issued_before_amendment_1"], st2["counted_origins"])
notes = [b for b in bodies() if b.get("kind") == "AMENDMENT_NOTE"]
check("recording the amendment appended one hash-chained AMENDMENT_NOTE classifying the earlier issues; status surfaces it",
      len(notes) == 1 and notes[0]["amendment_sha256"] == SF.amendment()["sha256"] and notes[0]["records_changed"] == 0 and isinstance(st2["classification"], dict), notes)

# synthetic matured scoring (fake exchange frames; nothing live is opened)
def cm_frame(session):
    k = (dt.date.fromisoformat(session) - dt.date(2026, 1, 1)).days
    return pd.DataFrame({"open": [100.0 + a for a in range(N)], "close": [100.0 + a + k * 0.01 * (a + 1) for a in range(N)]}, index=[f"S{a}" for a in range(N)])


RV.cm_frame = cm_frame
RV.share_effect = lambda sym, e, x: (2.0, False) if sym == "S1" else ((1.0, True) if sym == "S2" else (1.0, False))
target = [b for b in bodies() if b.get("kind") == "FORECAST" and b.get("origin") == "2026-11-27" and b.get("issue_id")]
ent, ext = target[0]["entry_session"], target[0]["exit_session"]
s0 = SF.score()
check("scorer before maturity: nothing scored (exit file not held)", not any(b["origin"] == "2026-11-27" for b in bodies("outcomes.ndjson")), s0)
(SF.EXCH / f"{ent}.zip").write_bytes(b"x")
(SF.EXCH / f"{ext}.zip").write_bytes(b"x")
s_bc = SF.score()
check("RANGE_IV_v1 scorer amendment 1: nothing is scored until the exit session's corporate-action (Bc) file is held",
      not any(b["origin"] == "2026-11-27" for b in bodies("outcomes.ndjson")), s_bc)
(RV.RES / "nse-pr").mkdir(parents=True, exist_ok=True)
(RV.RES / "nse-pr" / f"{ext}-bc.csv").write_text("SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n")
s1 = SF.score()
outs = {b["symbol"]: b for b in bodies("outcomes.ndjson") if b["origin"] == "2026-11-27"}
e, x = cm_frame(ent), cm_frame(ext)
exp0 = math.log(x.loc["S0", "close"] / e.loc["S0", "open"])
exp1 = math.log(x.loc["S1", "close"] * 2.0 / e.loc["S1", "open"])
check("matured scoring: log(exit close x share multiplier / entry open); entitlement case unresolved",
      len(outs) == N and abs(outs["S0"]["y"] - exp0) < 1e-12 and abs(outs["S1"]["y"] - exp1) < 1e-12 and outs["S2"]["state"] == "UNRESOLVED_ENTITLEMENT" and outs["S2"]["y"] is None,
      s1)
check("scorer ignores the legacy record and abandoned partial records", not any(b["origin"] in ("2026-11-13",) for b in bodies("outcomes.ndjson"))
      and sum(1 for b in bodies("outcomes.ndjson") if b["origin"] == "2027-03-19") == 0, "")
check("re-score is idempotent", SF.score().get("scored") == 0)
st = SF.status()
check("status shows counts only (no outcome value)", "y" not in json.dumps(st).replace('"y', '').lower() or all(k in ("origins", "complete_issues", "abandoned_issues", "counted_origins", "needed", "outcomes_recorded", "evaluation", "counting_rule", "classification", "prospective_issued_before_amendment_1", "prospective_issued_all", "population_rule", "prospective_not_counted_population_rule") for k in st), list(st))
ok1, _, n1 = H.verify_ledger(SF.OUT / "predictions.ndjson")
ok2, _, n2 = H.verify_ledger(SF.OUT / "outcomes.ndjson")
check("both hash chains verify", ok1 and ok2, f"{n1} predictions, {n2} outcomes")
try:
    SF.register()
    check("registration cannot be rewritten", False)
except SystemExit:
    check("registration cannot be rewritten", True)
SF.REG.write_text(SF.REG.read_text().replace("Spearman", "SPEARMAN"))
try:
    emit_for("2027-04-09", "2027-04-10T10:00:00")
    check("tampered registration stops emit", False)
except AssertionError as exc:
    check("tampered registration stops emit", True, exc)

# frozen issuer ids vs a renumbered identity table (a new listing shifts later ids; a reused symbol is resolved by "trading at the origin")
old = [{"symbols": ["AAA"]}, {"symbols": ["BBB"]}, {"symbols": ["CCC"]}]
cl_old = np.ones((3, 2))
fr, m, same = SF.map_frozen_ids(old, np.arange(3), cl_old, {"o1": 0, "o2": 1}, {"o1": np.array([0, 1, 2])}, {"o1": ["AAA#1", "BBB#2", "CCC#3"]})
check("id map: unchanged table -> identity", same and list(fr["o1"]) == [0, 1, 2], m.to_dict("list"))
new = [{"symbols": ["AAA"]}, {"symbols": ["ABC"]}, {"symbols": ["BBB"]}, {"symbols": ["CCC"]}, {"symbols": ["CCC"]}]   # ABC listed; CCC reused later
cl = np.array([[1.0, 1.0], [np.nan, 1.0], [1.0, 1.0], [1.0, np.nan], [np.nan, 1.0]])                                   # old CCC trades at o1, new CCC at o2 only
fr, m, same = SF.map_frozen_ids(new, np.arange(5), cl, {"o1": 0, "o2": 1}, {"o1": np.array([0, 1, 2])}, {"o1": ["AAA#1", "BBB#2", "CCC#3"]})
check("id map: new listing shifts later ids; reused symbol resolved by trading at the origin", (not same) and list(fr["o1"]) == [0, 2, 3], list(fr["o1"]))
meta = pd.DataFrame({"origin": ["o1"] * 3 + ["live"], "a": [0, 2, 3, 1], "v2": np.nan})
lab = pd.DataFrame({"origin": ["o1"] * 3, "a": [0, 1, 2], "v2": [0.01, 0.02, 0.03], "cls": ["x"] * 3})
rk = SF.rekey_labels(meta, m, lab).set_index(["origin", "a"])
check("labels re-keyed through the map (frozen BBB label lands on current id 2); live rows unlabelled",
      abs(rk.loc[("o1", 2), "v2"] - 0.02) < 1e-12 and abs(rk.loc[("o1", 3), "v2"] - 0.03) < 1e-12 and np.isnan(rk.loc[("live", 1), "v2"]), rk.v2.to_dict())
cl_amb = np.array([[1.0, 1.0], [1.0, 1.0], [1.0, 1.0], [1.0, 1.0], [1.0, 1.0]])
try:
    SF.map_frozen_ids(new, np.arange(5), cl_amb, {"o1": 0}, {"o1": np.array([2])}, {"o1": ["CCC#3"]})
    check("id map: ambiguous symbol fails closed", False)
except SystemExit as exc:
    check("id map: ambiguous symbol fails closed", "IDENTITY_UNRESOLVED" in str(exc), exc)

def fails(fn, token):
    try:
        fn()
        return False
    except SystemExit as exc:
        return token in str(exc)


cl3 = np.ones((3, 2))
check("id map: tag/id count mismatch fails closed",
      fails(lambda: SF.map_frozen_ids(old, np.arange(3), cl3, {"o1": 0}, {"o1": np.array([0, 1, 2])}, {"o1": ["AAA#1", "BBB#2"]}), "IDENTITY_UNRESOLVED"))
check("id map: duplicate frozen ids fail closed",
      fails(lambda: SF.map_frozen_ids(old, np.arange(3), cl3, {"o1": 0}, {"o1": np.array([0, 0])}, {"o1": ["AAA#1", "AAA#1"]}), "IDENTITY_UNRESOLVED"))
check("id map: origins without tags fail closed",
      fails(lambda: SF.map_frozen_ids(old, np.arange(3), cl3, {"o1": 0, "o2": 1}, {"o1": np.array([0]), "o2": np.array([1])}, {"o1": ["AAA#1"]}), "IDENTITY_UNRESOLVED"))
two = [{"symbols": ["XYZ"]}, {"symbols": ["XYZ"]}, {"symbols": ["QQQ"]}]                    # two frozen issuers would collapse onto one current id
check("id map: two frozen issuers onto one current id fail closed",
      fails(lambda: SF.map_frozen_ids(two, np.arange(3), np.array([[1.0], [np.nan], [1.0]]), {"o1": 0}, {"o1": np.array([0, 1])}, {"o1": ["XYZ#1", "XYZ#2"]}), "IDENTITY_UNRESOLVED"))
gap = [{"symbols": ["FRC"]}, {"symbols": ["FRC"]}]                                           # same symbol, two streams split by a trading gap
fr, m, _ = SF.map_frozen_ids(gap, np.arange(2), np.array([[1.0, np.nan], [np.nan, 1.0]]), {"o1": 0, "o2": 1}, {"o1": np.array([0]), "o2": np.array([1])},
                             {"o1": ["FRC#1"], "o2": ["FRC#2"]})
check("id map: gap-split streams with one symbol resolve by the stream trading at each origin", list(fr["o1"]) == [0] and list(fr["o2"]) == [1], fr)
ren = [{"symbols": ["OLDNM", "NEWNM"]}, {"symbols": ["OTHER"]}]                              # renamed after the freeze: the tag symbol stays in the list
fr, m, same = SF.map_frozen_ids(ren, np.arange(2), np.ones((2, 1)), {"o1": 0}, {"o1": np.array([0])}, {"o1": ["OLDNM#1"]})
check("id map: issuer renamed after the freeze still resolves by its frozen symbol", same and list(fr["o1"]) == [0])
mm = pd.DataFrame({"origin": ["o1", "o1"], "a": [5, 6], "a_frozen": [1, 1]})
check("label re-key: many-to-one map refused", fails(lambda: SF.rekey_labels(pd.DataFrame({"origin": ["o1", "o1"], "a": [5, 6]}), mm, lab), "LABEL_REKEY_FAILED"))
m1 = pd.DataFrame({"origin": ["o1"], "a": [5], "a_frozen": [0]})
check("label re-key: frozen-origin row without a frozen id refused",
      fails(lambda: SF.rekey_labels(pd.DataFrame({"origin": ["o1", "o1"], "a": [5, 7]}), m1, lab), "LABEL_REKEY_FAILED"))
badlab = pd.concat([lab, pd.DataFrame({"origin": ["live"], "a": [1], "v2": [0.5], "cls": ["x"]})])
rk = SF.rekey_labels(pd.DataFrame({"origin": ["o1", "live"], "a": [5, 1]}), m1, badlab)
check("label re-key: a label keyed to the live origin is never attached (live rows are not in the map)", np.isnan(rk.loc[rk.origin == "live", "v2"]).all() and len(rk) == 2)

import os
_cwd = os.getcwd()
decoy = T / "decoy"
(decoy / "data").mkdir(parents=True, exist_ok=True)
(decoy / "data" / "nifty500.csv").write_text("Company Name,Industry,Symbol,Series,ISIN Code\n")
os.chdir(decoy)
SF.REG.write_text(SF.REG.read_text().replace("SPEARMAN", "Spearman"))               # undo the earlier tamper scenario so emit reaches the check
n_before = len(bodies())
r = emit_for("2027-04-16", "2027-04-17T10:00:00")
os.chdir(_cwd)
check("sector table: a different file in the working directory is refused, nothing written",
      "SECTOR_TABLE_MISMATCH" in r.get("reason", "") and len(bodies()) == n_before, r.get("reason"))
check("sector table: from a neutral working directory the build reads exactly the recorded file", SF.sector_table_in_use().resolve() == SF.SECTOR_TABLE.resolve())

# v2-specific: the real build_features drops the INSIDER family from the design (fake A1 stage, synthetic frozen issuance)
os.chdir(_cwd)
lo = T / "l250"; lo.mkdir(exist_ok=True)
(lo / "issuance.json").write_text(json.dumps({"issued": {"2027-05-03": [f"S{a}#{100 + a}" for a in range(N)]}}))
L.OUT = lo
L.load_issued = lambda: {"2027-05-03": np.arange(N)}
state["dates"] = [d.isoformat() for d in pd.bdate_range("2027-04-01", "2027-05-07").date]
def fake_stage():
    w = A.OUT
    np.savez_compressed(w / "features.npz", X=np.zeros((N, 2)), names=np.array(["mom12_1", "ins_net_trades63"]))
    pd.DataFrame({"origin": "2027-05-07", "i": len(state["dates"]) - 1, "a": np.arange(N), "k": np.arange(N), "v2": np.nan}).to_csv(w / "rows.csv.gz", index=False)
    (w / "families.json").write_text(json.dumps({"PRICE": ["mom12_1"], "INSIDER": ["ins_net_trades63"]}))
A.stage_features = fake_stage
(SF.A1DIR).mkdir(parents=True, exist_ok=True); (SF.A1DIR / "protocol.json").write_text("{}")
w = real_build("2027-05-07", list(range(N)))
fam = json.loads((w / "families.json").read_text())
check("v2 build drops the INSIDER family from the design (PRICE kept)", "INSIDER" not in fam and fam.get("PRICE") == ["mom12_1"], fam)
check("v2 build writes the frozen-id map", json.loads((w / "identity_map.json").read_text())["pairs"] == N)

# release 9 Dec 2026: announcement view, eligibility amendment 2 (population = the training issuance rule) and its counting
import stack_population as SP  # noqa: E402
n_b, n_g = len(bodies()), len(GATE["seen"])
VIEW["why"] = "ANNOUNCEMENT_VIEW_STALE: the per-symbol announcement view (2026-11-19) lags the synced store (2027-07-02)"
r = emit_for("2027-07-02", "2027-07-03T10:00:00")
VIEW["why"] = None
check("announcement view behind the synced store -> refused ANNOUNCEMENT_VIEW_STALE before any build or gate, nothing written",
      "ANNOUNCEMENT_VIEW_STALE" in r.get("reason", "") and len(bodies()) == n_b and len(GATE["seen"]) == n_g, r.get("reason"))
state["ineligible"] = {2}
r = emit_for("2027-07-09", "2027-07-10T10:00:00")
pre = [b for b in bodies() if b.get("kind") == "ISSUE_COMPLETE" and b["origin"] == "2027-07-09"][0]
check("before amendment 2 the registered population is unchanged (an ineligible member is still issued, no population block)",
      r.get("records_written") == N and pre["inputs"]["population"] is None, r)
FakeDT.NOW = FakeDT.NOW + dt.timedelta(hours=2)              # the amendment is recorded after the earlier issue was written
SF.amend2()
a2p = SF.amendment2()
check("v2 amendment 2 verifies, links to v2 amendment 1 and pins stack_population.py",
      a2p["parent_sha256"] == SF.amendment()["sha256"] and a2p["code"]["pinned"]["stack_population"] == SP.code_sha256() and a2p["amendment"] == 2, a2p["sha256"])
r = emit_for("2027-07-16", "2027-07-17T10:00:00")
comp = [b for b in bodies() if b.get("kind") == "ISSUE_COMPLETE" and b["origin"] == "2027-07-16"][0]
fc = [b for b in bodies() if b.get("kind") == "FORECAST" and b["origin"] == "2027-07-16"]
popb = comp["inputs"]["population"]
check("amendment 2: the ineligible member is excluded (select then filter, no refill), recorded with a reason, never forecast",
      r.get("records_written") == N - 1 and sorted(b["a"] for b in fc) == [0, 1, 3, 4] and popb["amendment_sha256"] == a2p["sha256"]
      and popb["roster_with_close"] == N and popb["issued"] == N - 1 and list(popb["excluded"]) == ["2"] and popb["excluded"]["2"]["reasons"], popb)
check("amendment 2: the gate qualified the filtered population and saw the unchanged roster breadth on every issued row",
      GATE["seen"][-1]["members"] == N - 1 and GATE["seen"][-1]["breadth"] == [0.5] * (N - 1), GATE["seen"][-1])
state["ineligible"] = set()
H.Ledger(SF.OUT / "predictions.ndjson").append({"kind": "FORECAST", "origin": "2027-07-30", "issue_id": "nopop", "a": 0, "grade": "PROSPECTIVE", "written_utc": "2099-01-01T00:00:00+00:00"})
H.Ledger(SF.OUT / "predictions.ndjson").append({"kind": "ISSUE_COMPLETE", "origin": "2027-07-30", "issue_id": "nopop", "records": 1, "grade": "PROSPECTIVE",
                                                 "inputs": {"input_gate": {"status": "QUALIFIED", "gate_code_sha256": SL.pinned_code()["model_input_gate"]}, "population": None}})
st3 = SF.status()
_all = bodies(); _pos = SP.governed_after(_all, a2p)
counted = {b["origin"] for k, b in enumerate(_all) if b.get("kind") == "ISSUE_COMPLETE" and SF.counts(b, SF.amendment(), a2p, k > _pos)}
check("counting after amendment 2: the earlier issue keeps counting with its population; the amended issue counts; an issue written after it without the "
      "population rule does not", "2027-07-09" in counted and "2027-07-16" in counted and "2027-07-30" not in counted
      and st3["prospective_not_counted_population_rule"] == ["2027-07-30"] and st3["population_rule"]["amendment_2"] == a2p["sha256"] and st3["population_rule"]["issues"]["2027-07-16"] == N - 1, sorted(counted)[-4:])
orig_cs = SP.pinned_code
SP.pinned_code = lambda: {**orig_cs(), "panelfeat": "3" * 64}                 # a silent edit of the rule's constants
n_b = len(bodies())
r = emit_for("2027-07-23", "2027-07-24T10:00:00")
SP.pinned_code = orig_cs
check("population code changed after amendment 2 -> refused POPULATION_CODE_CHANGED, nothing written",
      "POPULATION_CODE_CHANGED" in r.get("reason", "") and len(bodies()) == n_b, r.get("reason"))
check("amendment 2 cannot be rewritten", fails(SF.amend2, "AMENDMENT_ALREADY_ANCHORED"))
notes = [b for b in bodies() if b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == SP.POLICY]
check("amendment 2 is anchored: one hash-chained AMENDMENT_NOTE with its hash, classifying the earlier issues, no record changed",
      len(notes) == 1 and notes[0]["amendment_sha256"] == a2p["sha256"] and notes[0]["records_changed"] == 0 and "2027-07-09" in notes[0]["classification"], notes)
check("amendment 2: ISSUE_COMPLETE records the announcement view's provenance key", "announcement_view" in comp["inputs"], list(comp["inputs"]))
check("amendment 2: the population module pins panelfeat.py and bhavpanel.py too", set(a2p["code"]["pinned"]) == {"stack_population", "panelfeat", "bhavpanel"})
_saved = SF.AMEND2_V2.read_text()
SF.AMEND2_V2.unlink()
n_b = len(bodies())
try:
    r = emit_for("2027-08-06", "2027-08-07T10:00:00"); _why = r.get("reason", "")
except SystemExit as e:
    _why = str(e)
check("amendment 2 file deleted after its note -> AMENDMENT_FILE_MISSING, nothing written", "AMENDMENT_FILE_MISSING" in _why and len(bodies()) == n_b, _why)
_forged = json.loads(_saved); _forged["recorded_utc"] = "2099-01-01T00:00:00+00:00"; _forged.pop("sha256"); _forged["sha256"] = SF.canon(_forged)
SF.AMEND2_V2.write_text(json.dumps(_forged))
try:
    emit_for("2027-08-06", "2027-08-07T11:00:00"); _ok = False
except AssertionError as e:
    _ok = "hash" in str(e)
check("amendment 2 file re-hashed with a later recorded_utc -> refused (hash differs from the anchored note), nothing written", _ok and len(bodies()) == n_b)
SF.AMEND2_V2.write_text(_saved)
ok1, _, n1 = H.verify_ledger(SF.OUT / "predictions.ndjson")
check("hash chain verifies after the amendment-2 scenarios", ok1, n1)

# review C2 N1: delete-and-re-record must never un-govern earlier issues; a duplicate note fails closed
_cnt = SF.status()["counted_origins"]
_saved = SF.AMEND2_V2.read_text(); SF.AMEND2_V2.unlink()
check("amendment 2: re-recording after deleting the file is refused (AMENDMENT_ALREADY_ANCHORED); counting unchanged once restored",
      fails(SF.amend2, "AMENDMENT_ALREADY_ANCHORED") and not SF.AMEND2_V2.exists() and (SF.AMEND2_V2.write_text(_saved) or True) and SF.status()["counted_origins"] == _cnt)
_dup = [b for b in bodies() if b.get("kind") == "AMENDMENT_NOTE" and b.get("policy") == SP.POLICY][0]
H.Ledger(SF.OUT / "predictions.ndjson").append(dict(_dup))
n_b = len(bodies())
try:
    emit_for("2027-08-13", "2027-08-14T10:00:00"); _e = ""
except SystemExit as e:
    _e = str(e)
check("amendment 2: a duplicate note makes emit and status refuse (AMENDMENT_NOTE_DUPLICATE), nothing written",
      "AMENDMENT_NOTE_DUPLICATE" in _e and fails(SF.status, "AMENDMENT_NOTE_DUPLICATE") and len(bodies()) == n_b, _e)
print(json.dumps(results))
