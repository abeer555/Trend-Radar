"""RANGE_IV_v1 emit: completion receipt, resume of an interrupted issue, and the refusal to complete an issue from changed inputs (operational sidecar,
8 Dec 2026; the registered record format is unchanged). Fake inputs in a temporary research folder; nothing real is fetched or written."""
from __future__ import annotations

import datetime as dt
import importlib
import json
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
D = "2026-12-04"


@pytest.fixture()
def rv(tmp_path, monkeypatch):
    import range_iv_shadow as RV
    RV = importlib.reload(RV)
    from app.forecast import tradingcal as TC
    for sub in ("nse-bhavcopy", "nse-fo"):
        (tmp_path / sub).mkdir()
    (tmp_path / "nse-bhavcopy" / f"{D}.zip").write_bytes(b"cm-v1")
    (tmp_path / "nse-fo" / f"{D}.csv.gz").write_bytes(b"fo")
    monkeypatch.setattr(RV, "RES", tmp_path)
    monkeypatch.setattr(RV, "OUT", tmp_path / "range-iv-shadow")
    monkeypatch.setattr(RV, "ensure_files", lambda d: [])
    monkeypatch.setattr(RV, "cal", lambda: TC.Calendar(frozenset({dt.date(2026, 12, 25)}), frozenset({2026, 2027})))
    monkeypatch.setattr(RV, "ewma_scale", lambda sessions: {s: 0.02 for s in "ABCDE"})
    monkeypatch.setattr(RV, "cm_frame", lambda ds: pd.DataFrame({"close": [100.0] * 5}, index=list("ABCDE")))
    monkeypatch.setattr(RV.pd, "read_csv", lambda *a, **k: pd.DataFrame())
    feats = {s: {"iv_atm": 0.3} for s in "ABCD"}
    fake_o = types.SimpleNamespace(day_features=lambda fo, spot, target: feats)
    monkeypatch.setitem(sys.modules, "opt_a1", fake_o)
    return RV, feats


def bodies(rv):
    p = rv.OUT / "predictions.ndjson"
    return [json.loads(l)["body"] for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def test_a_complete_issue_writes_a_complete_receipt_and_is_not_reissued(rv):
    RV, _ = rv
    out = RV.emit(D)
    assert out["records_written"] == 4 and out["receipt"] == "COMPLETE" and RV.receipts()[D]["expected"] == 4
    assert RV.emit(D)["reason"] == "already issued for this origin" and len(bodies(RV)) == 4


def test_an_interrupted_issue_is_resumed_with_only_the_missing_symbols(rv, monkeypatch):
    RV, _ = rv
    from app.forecast.hindcast import Ledger
    real = Ledger.append
    calls = {"n": 0}

    def crash_after_two(self, body):
        if calls["n"] >= 2:
            raise RuntimeError("crash mid-issue")
        calls["n"] += 1
        return real(self, body)
    monkeypatch.setattr(Ledger, "append", crash_after_two)
    with pytest.raises(RuntimeError):
        RV.emit(D)
    assert len(bodies(RV)) == 2 and D not in RV.receipts()
    monkeypatch.setattr(Ledger, "append", real)
    out = RV.emit(D)
    syms = [b["symbol"] for b in bodies(RV)]
    assert out["records_written"] == 2 and out["resumed_from"] == 2 and out["receipt"] == "COMPLETE" and sorted(syms) == list("ABCD") and len(set(syms)) == 4


def test_a_resume_from_changed_input_files_is_refused_and_stays_partial(rv, monkeypatch):
    RV, _ = rv
    from app.forecast.hindcast import Ledger
    real = Ledger.append
    calls = {"n": 0}

    def crash_after_two(self, body):
        if calls["n"] >= 2:
            raise RuntimeError("crash")
        calls["n"] += 1
        return real(self, body)
    monkeypatch.setattr(Ledger, "append", crash_after_two)
    with pytest.raises(RuntimeError):
        RV.emit(D)
    monkeypatch.setattr(Ledger, "append", real)
    (RV.RES / "nse-bhavcopy" / f"{D}.zip").write_bytes(b"cm-v2-revised")                  # the exchange file changed before the retry
    out = RV.emit(D)
    assert out["receipt"] == "MISMATCH" and "RESUME_INPUTS_CHANGED" in out["reason"] and len(bodies(RV)) == 2 and D not in RV.receipts()
    trace = [json.loads(l) for l in (RV.OUT / "issue-receipts.ndjson").read_text().splitlines()]
    assert trace[-1]["status"] == "MISMATCH" and trace[-1]["reason"] == "RESUME_INPUTS_CHANGED"                 # a durable trace, never COMPLETE


def test_a_second_concurrent_emit_is_refused(rv):
    import fcntl
    RV, _ = rv
    RV.OUT.mkdir(parents=True, exist_ok=True)
    with open(RV.OUT / ".emit.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        assert "LOCKED" in RV.emit(D)["reason"]
