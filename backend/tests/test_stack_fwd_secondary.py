"""STACK_FWD_v1 analysis note 1 (S1): the frozen partial-rank statistic, the issue-time comparator capture (workspace binding, idempotency, conflict
refusal), the sealed evaluation boundary, and weekly_emits' post-chain capture, which must never alter the registered chain. Synthetic data and disposable
roots only: no private store, no network, no real journal."""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
S1 = pytest.importorskip("stack_fwd_secondary")


def direct(F, Y, M, L):
    from scipy.stats import rankdata
    z = lambda v: (rankdata(v) - rankdata(v).mean()) / rankdata(v).std()      # noqa: E731
    X = np.c_[np.ones(len(F)), z(M), z(L)]
    rf = z(F) - X @ np.linalg.lstsq(X, z(F), rcond=None)[0]
    ry = z(Y) - X @ np.linalg.lstsq(X, z(Y), rcond=None)[0]
    return np.corrcoef(rf, ry)[0, 1]


def data(n=120, seed=1):
    r = np.random.default_rng(seed)
    M, L = r.normal(size=n), r.normal(size=n)
    F = 0.5 * M + r.normal(size=n)
    Y = 0.3 * F + 0.4 * M + r.normal(size=n)
    return F, Y, M, L


# ---- the statistic ---------------------------------------------------------------------------------------------------------------------------------
def test_statistic_matches_a_direct_residual_correlation_and_is_rank_and_order_invariant():
    F, Y, M, L = data()
    v = S1.origin_statistic(F, Y, M, L)
    assert v == pytest.approx(direct(F, Y, M, L), abs=1e-12)
    p = np.random.default_rng(2).permutation(len(F))
    assert S1.origin_statistic(F[p], Y[p], M[p], L[p]) == pytest.approx(v, abs=1e-12)                     # row reordering
    assert S1.origin_statistic(np.exp(F), Y * 3 + 1, M ** 3, np.exp(L)) == pytest.approx(v, abs=1e-12)    # monotone transforms


def test_statistic_handles_ties_missing_rows_and_minimum_size():
    F, Y, M, L = data()
    F2 = np.round(F, 1)                                          # many ties: average ranks
    assert np.isfinite(S1.origin_statistic(F2, Y, M, L))
    Y2 = Y.copy()
    Y2[:5] = np.nan                                              # rows with a missing outcome are dropped
    assert S1.origin_statistic(F, Y2, M, L) == pytest.approx(direct(F[5:], Y[5:], M[5:], L[5:]), abs=1e-12)
    M2 = M.copy()
    M2[:81] = np.nan                                             # 39 complete rows < 40
    assert np.isnan(S1.origin_statistic(F, Y, M2, L))


def test_constant_score_or_outcome_is_invalid_and_a_constant_control_is_dropped():
    F, Y, M, L = data()
    assert np.isnan(S1.origin_statistic(np.ones_like(F), Y, M, L))
    assert np.isnan(S1.origin_statistic(F, np.ones_like(Y), M, L))
    from scipy.stats import rankdata
    z = lambda v: (rankdata(v) - rankdata(v).mean()) / rankdata(v).std()      # noqa: E731
    X = np.c_[np.ones(len(F)), z(M)]
    one = np.corrcoef(z(F) - X @ np.linalg.lstsq(X, z(F), rcond=None)[0], z(Y) - X @ np.linalg.lstsq(X, z(Y), rcond=None)[0])[0, 1]
    assert S1.origin_statistic(F, Y, M, np.full_like(L, 7.0)) == pytest.approx(one, abs=1e-12)
    assert S1.origin_statistic(F, Y, M, M.copy()) == pytest.approx(one, abs=1e-12)              # collinear controls: same projection


def test_score_equal_to_a_control_has_no_residual_and_is_invalid():
    F, Y, M, L = data()
    assert np.isnan(S1.origin_statistic(M.copy(), Y, M, L))


def test_gatekeeping_never_tests_the_secondary_unless_the_primary_claims():
    sec = {"p_one_sided_max": 0.001, "mean": 0.05, "ci95": [0.03, 0.07]}
    assert S1.decide({"p_one_sided_max": 0.03, "mean": 0.05}, sec)["secondary"].startswith("DESCRIPTIVE_ONLY")
    assert S1.decide({"p_one_sided_max": 0.01, "mean": -0.01}, sec)["secondary"].startswith("DESCRIPTIVE_ONLY")
    d = S1.decide({"p_one_sided_max": 0.01, "mean": 0.05}, sec)
    assert d["secondary"] == "CLAIM_POSITIVE_PARTIAL_ASSOCIATION" and "above the conventional 0.02" in d["practical_reading"]
    assert S1.decide({"p_one_sided_max": 0.01, "mean": 0.05}, {**sec, "p_one_sided_max": 0.03})["secondary"] == "NO_CLAIM"


# ---- capture ---------------------------------------------------------------------------------------------------------------------------------------
def world(tmp_path, monkeypatch, n=50, origin="2026-12-11"):
    import model_input_gate as G
    study, sec = tmp_path / "stack-fwd", tmp_path / "stack-fwd-secondary"
    work = study / "work"
    work.mkdir(parents=True)
    monkeypatch.setattr(S1, "STUDY", study)
    monkeypatch.setattr(S1, "SEC", sec)
    monkeypatch.setattr(S1, "NOTE", tmp_path / "note.json")
    r = np.random.default_rng(0)
    names = ["mom12_1", "x", "log_traded_value"]
    monkeypatch.setattr(S1, "registered_names", lambda: names)
    hist = 30
    X = r.normal(size=(hist + n, 3))
    meta = pd.DataFrame({"origin": ["2026-01-01"] * hist + [origin] * n, "a": list(range(1000, 1000 + hist)) + list(range(n)), "y": [0.1] * hist + [np.nan] * n})
    np.savez_compressed(work / "features.npz", X=X, names=np.array(names))
    meta.to_csv(work / "rows.csv.gz", index=False)
    live_hash = G.sha_array(X[hist:])
    issue = "abc123"
    lines = []

    def add(body):
        lines.append(json.dumps({"body": body, "hash": str(len(lines))}))
    for k in range(n):
        add({"kind": "FORECAST", "origin": origin, "issue_id": issue, "a": k, "ident": f"I{k}", "symbol": f"S{k}", "stack_pp": float(r.normal()),
             "mom12_1": float(X[hist + k, 0]), "registration_sha256": "reg", "grade": "PROSPECTIVE", "entry_session": "2026-12-14", "exit_session": "2027-01-11"})
    add({"kind": "OUTCOME", "origin": origin, "symbol": "S0", "y": 99.0})     # never parsed into a capture
    add({"kind": "ISSUE_COMPLETE", "origin": origin, "issue_id": issue, "grade": "PROSPECTIVE", "records": n, "amendment_sha256": "am2",
         "inputs": {"input_gate": {"status": "QUALIFIED", "live_feature_sha256": live_hash}, "population": {"amendment_sha256": "am3"}}})
    (study / "predictions.ndjson").write_text("\n".join(lines) + "\n")
    return study, sec, X, hist


def test_capture_binds_the_workspace_writes_once_and_contains_no_outcome(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    (study / "outcomes.ndjson").mkdir()                          # opening outcomes would raise: capture must never touch it
    r1 = S1.capture()
    assert r1["captured"] == ["2026-12-11__abc123"] and r1["result"] == "OK"
    body = json.loads((sec / "comparators" / "2026-12-11__abc123.json").read_text())
    assert body["issued"] == 50 and body["comparators_valid"] == 50 and body["contains_outcomes"] is False
    assert [r["log_traded_value"] for r in body["rows"]] == [float(v) for v in X[hist:, 2]]
    assert all(set(r) == {"a", "ident", "symbol", "stack_pp", "mom12_1", "log_traded_value", "comparators_valid"} for r in body["rows"])
    assert "99.0" not in json.dumps(body)                       # the OUTCOME line in the journal never reaches the sidecar
    assert S1.canon({k: v for k, v in body.items() if k != "sha256"}) == body["sha256"]
    r2 = S1.capture()
    assert r2["already"] == ["2026-12-11__abc123"] and not r2["captured"]
    monkeypatch.setattr(S1, "counted_issues", lambda: [])          # the primary's counting rule needs the real amendment chain
    st = S1.status()
    assert st["sidecars"] == 1 and "SEALED" in st["evaluation"] and set(st) >= {"comparator_rows_valid_of_issued"}


def test_capture_refuses_a_workspace_that_is_not_the_issue(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    X2 = X.copy()
    X2[hist, 2] += 1e-9                                         # a later emit's workspace: one live cell differs
    np.savez_compressed(study / "work" / "features.npz", X=X2, names=np.array(["mom12_1", "x", "log_traded_value"]))
    r = S1.capture()
    assert not r["captured"] and r["refused"][0]["reason"].startswith("WORKSPACE_NOT_THIS_ISSUE") and r["result"] == "ATTENTION"
    assert not (sec / "comparators").exists()


def test_a_conflicting_recapture_is_refused_logged_and_never_overwrites(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    S1.capture()
    p = sec / "comparators" / "2026-12-11__abc123.json"
    b = json.loads(p.read_text())
    b["rows_sha256"] = "0" * 64
    p.write_text(json.dumps(b))
    before = p.read_bytes()
    r = S1.capture()
    assert r["refused"][0]["reason"].startswith("CONFLICT") and p.read_bytes() == before
    assert "CAPTURE_CONFLICT" in (sec / "incidents.ndjson").read_text()


def test_population_and_momentum_mismatches_are_refused(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    lines = (study / "predictions.ndjson").read_text().splitlines()
    first = json.loads(lines[0])
    first["body"]["mom12_1"] = first["body"]["mom12_1"] + 1.0
    (study / "predictions.ndjson").write_text("\n".join([json.dumps(first)] + lines[1:]) + "\n")
    r = S1.capture()
    assert r["refused"][0]["reason"].startswith("MOMENTUM_MISMATCH")
    lines = [l for l in lines if json.loads(l)["body"].get("a") != 3]            # issuer 3 missing from the FORECAST records
    (study / "predictions.ndjson").write_text("\n".join(lines) + "\n")
    r = S1.capture()
    assert r["refused"][0]["reason"].startswith("POPULATION_MISMATCH")


def test_an_issue_before_amendment_2_is_not_bindable(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    lines = (study / "predictions.ndjson").read_text().splitlines()
    ic = json.loads(lines[-1])
    ic["body"]["inputs"] = {}
    (study / "predictions.ndjson").write_text("\n".join(lines[:-1] + [json.dumps(ic)]) + "\n")
    r = S1.capture()
    assert r["skipped"][0]["reason"].startswith("NOT_BINDABLE") and not r["refused"]


def test_capture_respects_the_study_lock(tmp_path, monkeypatch):
    import fcntl
    study, sec, X, hist = world(tmp_path, monkeypatch)
    with open(study / ".run.lock", "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert S1.capture()["result"].startswith("BUSY")


# ---- sealing ---------------------------------------------------------------------------------------------------------------------------------------
def test_boundary_is_sealed_by_date_count_and_calendar_without_outcomes(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    counted = [{"origin": f"2027-{(k % 12) + 1:02d}-01", "issue_id": "abc123"} for k in range(156)]
    ok = lambda o, e, x: {"status": "OK", "exit": "2027-01-11"}          # noqa: E731
    assert S1.boundary(dt.date(2029, 11, 25), counted, "2030-01-01", ok).startswith("SEALED: not before")
    assert "155 of 156" in S1.boundary(dt.date(2030, 1, 1), counted[:155], "2030-01-01", ok)
    assert "WAIT_CALENDAR" in S1.boundary(dt.date(2030, 1, 1), counted, "2030-01-01", lambda o, e, x: {"status": "WAIT_CALENDAR"})
    assert "not matured" in S1.boundary(dt.date(2030, 1, 1), counted, "2027-01-08", ok)
    assert S1.boundary(dt.date(2030, 1, 1), counted, "2030-01-01", ok) is None


def test_evaluate_refuses_before_the_boundary_without_opening_outcomes(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    (study / "outcomes.ndjson").mkdir()                          # any attempt to read it would raise IsADirectoryError
    monkeypatch.setattr(S1, "counted_issues", lambda: [])
    r = S1.evaluate()
    assert r["result"].startswith("SEALED") and not (sec / "evaluation.json").exists()


def test_the_note_writer_refuses_once_any_outcome_exists(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    (study / "outcomes.ndjson").write_text(json.dumps({"body": {"kind": "OUTCOME"}}) + "\n")
    with pytest.raises(SystemExit, match="outcomes exist"):
        S1.write_note()


# ---- weekly_emits: the capture never alters the registered chain ----------------------------------------------------------------------------------
def test_post_chain_capture_failures_never_change_the_chain(tmp_path, monkeypatch):
    import weekly_emits as WE
    monkeypatch.setattr(WE, "RESEARCH", tmp_path)
    monkeypatch.setattr(WE, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(WE, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(WE, "REFRESH_LOCK", tmp_path / ".refresh.lock")
    good = lambda tool, cmd: (0, json.dumps({"records_written": 3, "grade": "PROSPECTIVE"} if cmd == "emit" else {"scored": 0}), "")   # noqa: E731
    now = dt.datetime(2026, 12, 11, 19, 0, tzinfo=WE.IST)
    base = WE.run(runner=good, now_fn=lambda: now, deadline=now + dt.timedelta(hours=1))
    assert "comparator_capture" not in base                       # fake runner: the real capture is never invoked in a test

    def boom():
        raise RuntimeError("capture exploded")
    e1 = WE.run(runner=good, now_fn=lambda: now, deadline=now + dt.timedelta(hours=1), capture=lambda: WE.post_chain_capture(runner=lambda t, c: boom()))
    assert e1["outcome"] == base["outcome"] == "COMPLETE" and e1["final"] == base["final"]
    assert e1["comparator_capture"]["error"].startswith("RuntimeError")
    log = [json.loads(l) for l in (tmp_path / "log.ndjson").read_text().splitlines()]
    assert [(x["kind"], x.get("stage")) for x in log[-3:]] == [("COMPARATOR_CAPTURE", "pre_chain"), ("WEEKLY_EMITS", None), ("COMPARATOR_CAPTURE", "post_chain")]
    assert "comparator_capture" not in log[-2]                     # the chain line is written before the post-chain capture
    e2 = WE.run(runner=good, now_fn=lambda: now, deadline=now + dt.timedelta(hours=1), capture=lambda: WE.post_chain_capture(runner=lambda t, c: (1, "", "Traceback\nValueError: x")))
    assert e2["outcome"] == "COMPLETE" and e2["comparator_capture"]["rc"] == 1
    with pytest.raises(RuntimeError, match="REAL capture"):
        WE.capture_runner(*WE.CAPTURE)


# ---- scheduler / calendar isolation (December 9 provenance follow-up) -----------------------------------------------------------------------------
def test_the_scheduler_never_refreshes_the_live_calendar_inside_a_test(monkeypatch):
    import nse_calendar_sync as CS
    import scheduled_refresh as SR
    called = []
    monkeypatch.setattr(CS, "run", lambda *a, **k: called.append(1))
    SR.load_calendar(refresh=True)
    assert called == []                                          # PYTEST_CURRENT_TEST guard: no network, no write to nse-holidays.json


# ---- lifecycle view: counts and dates only --------------------------------------------------------------------------------------------------------
def test_lifecycle_view_never_passes_a_performance_value(monkeypatch):
    import lifecycle_view as LV
    leaky = {"distribution_candidate": {"predictions": 8, "performance": "SEALED", "coverage_80": 0.81},
             "matured_mean_rank_ic": {"GBT/H5": {"n": 2, "mean": 0.13}}, "origins": ["2026-11-20", "2026-12-04"],
             "counted_origins": 1, "needed": 52, "outcomes_recorded": 0, "ic_mean": 0.05, "pinball_loss": 0.02, "p_value": 0.01,
             "complete_issues": [{"origin": "2026-12-04", "grade": "PROSPECTIVE", "records": 239, "scored": 206, "ic": 0.04}]}
    from app.forecast import tradingcal as TC
    cal = TC.Calendar(frozenset({dt.date(2026, 11, 24), dt.date(2026, 12, 25)}), frozenset({2026}))
    v = LV.view(status_runner=lambda tool: leaky, today=dt.date(2026, 12, 9), week_state=lambda w: {"STACK_FWD_v1": "PENDING"}, cal=cal, last_held="2026-12-09")
    s = json.dumps(v)
    for banned in ("0.13", "rank_ic", "ic_mean", "pinball", "p_value", "coverage_80", "\"scored\"", "\"ic\""):
        assert banned not in s, banned
    w = v["studies"]["RANGE_IV_v1"]["issued_origin_windows"]["2026-12-04"]
    assert w["state"] == "WAIT_CALENDAR" and w["basis"] == "WEEKDAY_RULE"          # 2027 holidays not published: never a definitive session


def test_statistic_equals_the_inverse_correlation_matrix_partial_correlation():
    from scipy.stats import rankdata
    F, Y, M, L = data(n=90, seed=5)
    Rk = np.corrcoef(np.vstack([rankdata(v) for v in (F, Y, M, L)]))
    P = np.linalg.inv(Rk)
    assert S1.origin_statistic(F, Y, M, L) == pytest.approx(-P[0, 1] / np.sqrt(P[0, 0] * P[1, 1]), abs=1e-12)
    f, y, m, l = (np.array(v, float) for v in ([3, 1, 4, 1, 5, 9, 2], [2, 7, 1, 8, 2, 8, 1], [6, 2, 8, 3, 1, 8, 5], [4, 5, 9, 0, 4, 2, 3]))
    Rk = np.corrcoef(np.vstack([rankdata(v) for v in (f, y, m, l)]))
    P = np.linalg.inv(Rk)
    v = S1.origin_statistic(f, y, m, l, min_rows=1)
    assert np.isfinite(v) and v == pytest.approx(-P[0, 1] / np.sqrt(P[0, 0] * P[1, 1]), abs=1e-9)


def test_aggregate_reports_no_p_value_below_30_origins_and_drops_invalid_origins():
    a = S1.aggregate([0.1, np.nan, 0.2])
    assert a["origins"] == 2 and a["mean"] == pytest.approx(0.15) and "p_one_sided_max" not in a
    b = S1.aggregate(list(np.random.default_rng(3).normal(0.05, 0.1, 60)) + [np.nan])
    assert b["origins"] == 60 and 0 <= b["p_one_sided_max"] <= 1 and len(b["ci95"]) == 2


def test_capture_refuses_a_workspace_with_reordered_feature_columns(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    monkeypatch.setattr(S1, "registered_names", lambda: ["log_traded_value", "x", "mom12_1"])
    r = S1.capture()
    assert r["refused"][0]["reason"].startswith("FEATURE_SCHEMA") and not (sec / "comparators").exists()


def test_counted_issues_uses_the_primary_rule_in_chronological_order(tmp_path, monkeypatch):
    import stack_fwd as SF
    import stack_population as SP
    study = tmp_path / "stack-fwd"
    study.mkdir()
    monkeypatch.setattr(SF, "OUT", study)                         # before any amendment is loaded: anchoring is checked against THIS journal only
    am2 = json.loads(SF.AMEND2.read_text())                        # the repository's recorded amendment files, read directly
    am3 = json.loads(SF.AMEND3.read_text())
    gate = am2["code"]["pinned"]["model_input_gate"]
    q = {"input_gate": {"status": "QUALIFIED", "gate_code_sha256": gate}}
    bodies = [
        {"kind": "ISSUE_COMPLETE", "origin": "2026-11-20", "issue_id": "late", "grade": "LATE", "records": 1, "inputs": q},                      # LATE: never counted
        {"kind": "ISSUE_COMPLETE", "origin": "2026-12-04", "issue_id": "nogate", "grade": "PROSPECTIVE", "records": 1, "inputs": {}},             # before amendment 2
        {"kind": "AMENDMENT_NOTE", "policy": SP.POLICY, "amendment": am3["amendment"], "amendment_sha256": am3["sha256"], "classification": {}},
        {"kind": "ISSUE_COMPLETE", "origin": "2026-12-25", "issue_id": "late-in-journal", "grade": "PROSPECTIVE", "records": 1,
         "inputs": {**q, "population": {"amendment_sha256": am3["sha256"]}}},
        {"kind": "ISSUE_COMPLETE", "origin": "2026-12-18", "issue_id": "wrongpop", "grade": "PROSPECTIVE", "records": 1, "inputs": {**q, "population": {"amendment_sha256": "x"}}},
        {"kind": "ISSUE_COMPLETE", "origin": "2026-12-11", "issue_id": "ok", "grade": "PROSPECTIVE", "records": 1, "inputs": {**q, "population": {"amendment_sha256": am3["sha256"]}}},
        {"kind": "ISSUE_COMPLETE", "origin": "2026-12-11", "issue_id": "dup", "grade": "PROSPECTIVE", "records": 1, "inputs": {**q, "population": {"amendment_sha256": am3["sha256"]}}},
    ]
    (study / "predictions.ndjson").write_text("".join(json.dumps({"body": b}) + "\n" for b in bodies))
    monkeypatch.setattr(S1, "STUDY", study)
    got = S1.counted_issues()
    assert [r["origin"] for r in got] == ["2026-12-11", "2026-12-25"] and got[0]["issue_id"] == "ok"
    assert SF.status()["counted_origins"] == len(got)


def evaluation_world(tmp_path, monkeypatch, n_origins=32, rows=50, drop_outcome=False):
    study, sec = tmp_path / "stack-fwd", tmp_path / "stack-fwd-secondary"
    (sec / "comparators").mkdir(parents=True)
    study.mkdir()
    monkeypatch.setattr(S1, "STUDY", study)
    monkeypatch.setattr(S1, "SEC", sec)
    monkeypatch.setattr(S1, "NEEDED", n_origins)
    note = {"schema": "test"}
    note["sha256"] = S1.canon(note)
    (tmp_path / "note.json").write_text(json.dumps(note))
    monkeypatch.setattr(S1, "NOTE", tmp_path / "note.json")
    monkeypatch.setattr(S1, "boundary", lambda: None)
    r = np.random.default_rng(7)
    lines, outs, issues, hand = [], [], [], []
    for k in range(n_origins + 2):                              # two later origins must be ignored
        o = (dt.date(2027, 1, 1) + dt.timedelta(weeks=k)).isoformat()
        F, Y, M, L = data(n=rows, seed=100 + k)
        sc_rows = []
        for j in range(rows):
            sym = f"S{j}"
            lines.append({"kind": "FORECAST", "origin": o, "issue_id": f"i{k}", "symbol": sym, "stack_pp": float(F[j])})
            if not (drop_outcome and k == 3 and j == 0):
                outs.append({"kind": "OUTCOME", "origin": o, "symbol": sym, "state": "SCORED", "y": float(Y[j])})
            sc_rows.append({"a": j, "ident": sym, "symbol": sym, "stack_pp": float(F[j]), "mom12_1": float(M[j]), "log_traded_value": float(L[j]), "comparators_valid": True})
        (sec / "comparators" / f"{o}__i{k}.json").write_text(json.dumps({"rows": sc_rows}))
        issues.append({"origin": o, "issue_id": f"i{k}"})
        hand.append(S1.origin_statistic(F, Y, M, L))
    (study / "predictions.ndjson").write_text("".join(json.dumps({"body": b}) + "\n" for b in lines))
    (study / "outcomes.ndjson").write_text("".join(json.dumps({"body": b}) + "\n" for b in outs))
    monkeypatch.setattr(S1, "counted_issues", lambda: list(reversed(issues)) and sorted(issues, key=lambda r: r["origin"]))
    return sec, hand


def test_evaluate_refuses_incomplete_scoring_and_writes_nothing(tmp_path, monkeypatch):
    sec, hand = evaluation_world(tmp_path, monkeypatch, drop_outcome=True)
    r = S1.evaluate()
    assert r["result"].startswith("SEALED/INCOMPLETE_SCORING") and not (sec / "evaluation.json").exists()


def test_evaluate_uses_the_first_set_applies_the_gate_and_runs_once(tmp_path, monkeypatch):
    sec, hand = evaluation_world(tmp_path, monkeypatch)
    r = S1.evaluate()
    assert len(r["evaluation_set"]) == 32 and r["secondary"]["origins"] == 32
    assert r["secondary"]["mean"] == pytest.approx(float(np.mean(hand[:32])), abs=1e-12)
    assert r["decision"]["primary_claim"] is True and r["decision"]["secondary"] in ("CLAIM_POSITIVE_PARTIAL_ASSOCIATION", "NO_CLAIM")
    assert "governance" in r and (sec / "evaluation.json").exists()
    assert S1.evaluate()["result"].startswith("ALREADY_EVALUATED")


def test_lifecycle_view_withholds_numbers_nested_under_allowed_keys():
    import lifecycle_view as LV
    leak = {"performance": {"ic": 0.13, "coverage_80": 0.8}, "evaluation": "IC 0.05 so far", "classification": {"2026-12-04": "mean IC 0.06"},
            "counted_origins": 3, "complete_issues": [{"origin": "2026-12-04", "grade": "PROSPECTIVE", "records": 239, "coverage": 0.91, "input_gate": "QUALIFIED"}]}
    f = LV._filter(leak)
    s = json.dumps(f)
    assert "0.13" not in s and "0.05" not in s and "0.06" not in s and "0.91" not in s and "0.8" not in s
    assert f["counted_origins"] == 3 and f["complete_issues"][0]["records"] == 239 and f["complete_issues"][0]["input_gate"] == "QUALIFIED"
    assert f["performance"] == LV.SEALED_TEXT and f["evaluation"] == LV.SEALED_TEXT                        # free text is never copied for these keys


def test_a_bindable_issue_whose_workspace_moved_on_is_an_incident_unless_already_captured(tmp_path, monkeypatch):
    study, sec, X, hist = world(tmp_path, monkeypatch)
    S1.capture()                                                # captured while the workspace is the issue's
    X2 = X.copy()
    X2[hist, 2] += 1.0                                          # next week's emit overwrites the workspace
    np.savez_compressed(study / "work" / "features.npz", X=X2, names=np.array(["mom12_1", "x", "log_traded_value"]))
    r = S1.capture()
    assert r["already"] == ["2026-12-11__abc123"] and r["result"] == "OK"
    (sec / "comparators" / "2026-12-11__abc123.json").unlink()   # never captured: the workspace is gone -> refused + incident, ATTENTION
    r = S1.capture()
    assert r["result"] == "ATTENTION" and r["refused"][0]["reason"].startswith("WORKSPACE_NOT_THIS_ISSUE")
    assert "CAPTURE_REFUSED" in (sec / "incidents.ndjson").read_text()


def test_the_pre_chain_capture_runs_before_any_emit(tmp_path, monkeypatch):
    import weekly_emits as WE
    monkeypatch.setattr(WE, "RESEARCH", tmp_path)
    monkeypatch.setattr(WE, "LOG", tmp_path / "log.ndjson")
    monkeypatch.setattr(WE, "LOCK", tmp_path / ".lock")
    monkeypatch.setattr(WE, "REFRESH_LOCK", tmp_path / ".refresh.lock")
    order = []

    def runner(tool, cmd):
        order.append(f"{tool} {cmd}")
        return 0, json.dumps({"records_written": 3, "grade": "PROSPECTIVE"} if cmd == "emit" else {"scored": 0}), ""

    def cap():
        order.append("capture")
        return {"rc": 0, "result": "OK"}
    now = dt.datetime(2026, 12, 18, 19, 0, tzinfo=WE.IST)
    e = WE.run(runner=runner, now_fn=lambda: now, deadline=now + dt.timedelta(hours=1), capture=cap)
    assert order[0] == "capture" and order[-1] == "capture" and order.index("stack_fwd.py emit") > 0 and e["outcome"] == "COMPLETE"
