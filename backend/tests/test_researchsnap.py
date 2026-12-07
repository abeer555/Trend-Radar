"""app.forecast.researchsnap: the stock page's separately labelled research-snapshot block. A withheld stock (LOW_SUPPORT or a fund unit) carries NO model
score of any kind, so missing information can never render as an adverse forecast; a ranked stock carries its served percentile; the point and probability
are the unconditional baselines and say so; the newest real snapshot is used (underscore work folders ignored); every failure is an explicit UNAVAILABLE."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import pandas as pd

from app.forecast import researchsnap as RSN


def make(root: Path, name: str = "2026-12-01__20261202T090000Z", cutoff: str = "2026-12-01", qualified: bool = True) -> Path:
    d = root / name
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"cutoff_session": cutoff, "created_utc": "2026-12-02T09:00:00+00:00",
                                                 "inputs_freshness": {"history_generation": "g1", "history_generation_qualified": qualified}}))
    df = pd.DataFrame([
        {"symbol": "GOODCO", "rank_status": "RANKED", "support_class": "FULL", "consensus_pct_served": 0.91, "consensus_pct": 0.90, "pct_C_refit": 0.95, "disagreement_C_vs_STACK": 0.05,
         "point_h20_pct": 0.43, "p_positive_unconditional": 0.52, "q_iv_05": -0.15, "q_iv_95": 0.16, "q_ew_05": -0.17, "q_ew_95": 0.2, "entry_session": "2026-12-03", "exit_session": "2026-12-31"},
        {"symbol": "NEWCO", "rank_status": "WITHHELD_LOW_SUPPORT", "support_class": "LOW_SUPPORT", "consensus_pct_served": 0.04, "consensus_pct": 0.03, "pct_C_refit": 0.02,
         "disagreement_C_vs_STACK": 0.01, "point_h20_pct": 0.43, "p_positive_unconditional": 0.52, "q_ew_05": -0.2, "q_ew_95": 0.25, "entry_session": "2026-12-03", "exit_session": "2026-12-31"},
        {"symbol": "GOLDBEES", "rank_status": "WITHHELD_NOT_AN_EQUITY", "support_class": "NOT_APPLICABLE", "consensus_pct_served": 0.10, "consensus_pct": 0.1,
         "point_h20_pct": 0.43, "p_positive_unconditional": 0.52, "entry_session": "2026-12-03", "exit_session": "2026-12-31"},
    ])
    (d / f"snapshot_{cutoff}.csv.gz").write_bytes(gzip.compress(df.to_csv(index=False).encode()))
    return d


def test_a_ranked_stock_shows_its_served_percentile_and_labelled_baselines(tmp_path):
    make(tmp_path)
    b = RSN.block(tmp_path, "GOODCO.NS")
    assert b["state"] == "AVAILABLE" and b["status"] == "EXPLORATORY_RESEARCH" and "not validated" in b["label"]
    assert b["rank_status"] == "RANKED" and b["rank_pct"] == 0.91 and b["withheld_reason"] is None
    assert b["range_pct"]["basis"].startswith("option-implied") and round(b["range_pct"]["q05"], 2) == -13.93
    assert "unconditional" in b["point_note"] or "same" in b["point_note"]
    assert "base rate" in b["p_note"] and "historical calibration only" in b["range_note"].replace("calibrated on history only", "historical calibration only")


def test_a_low_support_stock_carries_no_model_score_at_all(tmp_path):
    make(tmp_path)
    b = RSN.block(tmp_path, "NEWCO.NS")
    assert b["rank_status"] == "WITHHELD_LOW_SUPPORT" and b["rank_pct"] is None and b["disagreement_C_vs_STACK"] is None
    assert "missing data, not evidence" in b["withheld_reason"]
    assert not any(k.startswith("pct_") or k.startswith("consensus") for k in b)                 # the raw (penalised) model percentiles never reach the page
    assert b["range_pct"]["basis"].startswith("recent exchange-price")


def test_a_fund_unit_is_not_ranked(tmp_path):
    make(tmp_path)
    b = RSN.block(tmp_path, "GOLDBEES.NS")
    assert b["rank_status"] == "WITHHELD_NOT_AN_EQUITY" and b["rank_pct"] is None and "fund unit" in b["withheld_reason"]


def test_the_newest_real_snapshot_is_used_and_work_folders_are_ignored(tmp_path):
    make(tmp_path, name="2026-11-20__20261201T000000Z", cutoff="2026-11-20")
    make(tmp_path, name="2026-12-01__20261202T090000Z")
    (tmp_path / "_work").mkdir()
    (tmp_path / "_dryrun-x").mkdir()
    assert RSN.block(tmp_path, "GOODCO")["cutoff_session"] == "2026-12-01"


def test_every_failure_is_an_explicit_unavailable(tmp_path):
    assert RSN.block(tmp_path / "missing", "GOODCO")["state"] == "UNAVAILABLE"
    assert RSN.block(None, "GOODCO")["state"] == "UNAVAILABLE"
    make(tmp_path)
    b = RSN.block(tmp_path, "NOTINIT")
    assert b["state"] == "UNAVAILABLE" and "outside its liquid roster" in b["reason"]


def test_a_snapshot_on_an_unqualified_history_generation_says_so(tmp_path):
    make(tmp_path, qualified=False)
    assert RSN.block(tmp_path, "GOODCO")["freshness"]["history_generation_qualified"] is False


def test_the_stock_context_view_attaches_the_block_even_when_measured_inputs_are_absent(tmp_path, monkeypatch):
    from app.forecast import service
    make(tmp_path)
    monkeypatch.setenv("TR_RESEARCH_SNAPSHOTS", str(tmp_path))
    monkeypatch.delenv("TR_STOCK_CONTEXT", raising=False)
    v = service.stock_context("NEWCO")
    assert v["state"] == "UNAVAILABLE" and v["research_snapshot"]["rank_status"] == "WITHHELD_LOW_SUPPORT" and v["research_snapshot"]["rank_pct"] is None
    monkeypatch.delenv("TR_RESEARCH_SNAPSHOTS")
    assert service.stock_context("NEWCO")["research_snapshot"]["state"] == "UNAVAILABLE"



def test_only_the_status_gate_hides_a_score_even_if_a_served_value_is_present(tmp_path):
    """the withheld fixture rows above carry a served percentile on purpose: only the RANKED status may expose it (review: a mutant without the gate passed)."""
    make(tmp_path)
    assert RSN.block(tmp_path, "NEWCO")["rank_pct"] is None and RSN.block(tmp_path, "GOLDBEES")["rank_pct"] is None


def test_a_corrupt_manifest_or_csv_is_unavailable_not_an_error(tmp_path):
    d = make(tmp_path)
    (d / "manifest.json").write_text("{not json")
    assert RSN.block(tmp_path, "GOODCO")["state"] == "UNAVAILABLE"
    d2 = make(tmp_path, name="2026-12-02__20261203T000000Z", cutoff="2026-12-02")
    (d2 / "snapshot_2026-12-02.csv.gz").write_bytes(b"\x1f\x8bgarbage")
    assert RSN.block(tmp_path, "GOODCO")["state"] == "UNAVAILABLE"


def test_an_old_snapshot_is_flagged_stale(tmp_path):
    import datetime as dt
    make(tmp_path)
    fresh = RSN.block(tmp_path, "GOODCO", now=dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc))
    old = RSN.block(tmp_path, "GOODCO", now=dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc))
    assert fresh["stale"] is False and old["stale"] is True


def test_the_rank_note_does_not_overstate_the_evidence(tmp_path):
    make(tmp_path)
    n = RSN.block(tmp_path, "GOODCO")["rank_note"]
    assert "weak" in n and "momentum" in n
