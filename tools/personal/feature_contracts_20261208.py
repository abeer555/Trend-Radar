#!/usr/bin/env python3
"""Feature-contract register (directive of 8 Dec 2026, Part III section 7): every input of the active forecasting paths, with its definition, source,
units, missing semantics, legitimate zero, transformation, training / replay / live implementation, freshness, validity domain, training support and
parity status, plus a source -> feature -> transform -> model dependency graph. Thin layer over existing code and evidence (no feature store).
Statistics come from the frozen A1 matrix (training support) and the preserved 2026-12-04 STACK_FWD_v1 build (live coverage). Outcome-free.
Output: docs/forecasting/equivalence-20261208/feature_contracts.json"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
OUT = ROOT / "docs" / "forecasting" / "equivalence-20261208" / "feature_contracts.json"

P = "exchange-archive panel close C (bhavpanel PREVCLOSE chain, split signature neutralised; provider-derived session calendar)"
DEF = {
    "mom21": f"C_t / C_t-21 - 1 on {P}", "mom63": "C_t / C_t-63 - 1", "mom126": "C_t / C_t-126 - 1", "mom12_1": "C_t-21 / C_t-252 - 1 (12-1 momentum)",
    "rev5": "-(C_t / C_t-5 - 1)", "vol21": "SD of daily log returns, 21 sessions (min 18)", "vol63": "SD of daily log returns, 63 sessions (min 55)",
    "vol252": "SD of daily log returns, 252 sessions (min 230)", "prox252": "C_t / max C over 252 sessions (min 230)", "dist_low252": "C_t / min C over 252 - 1",
    "ma50_gap": "C_t / SMA50 - 1", "ma50_200_gap": "SMA50 / SMA200 - 1", "range21": "mean (high - low) / close over 21 sessions",
    "volume_trend": "log(mean volume 21 / mean volume 252)", "log_traded_value": "log of the 63-session median raw close x volume (rupees)",
    "beta63": "63-session beta of daily returns on the ^NSEI benchmark", "idio_vol63": "sqrt(total var - beta^2 var_m), 63 sessions", "max_ret21": "max daily return, 21 sessions",
    "vol_ewma20": "sqrt(20 x EWMA variance of daily log returns) (riskfeat.ewma)",
    "sec_mom63": "mean mom63 of the as-of top-700 peers in the same sector (sector = today's nifty500.csv industry; 'Unknown' if absent)",
    "rel_mom63": "mom63 - sector peer mean", "rel_mom126": "mom126 - sector peer mean", "rel_mom12_1": "mom12_1 - sector peer mean",
    "resid_mom63": "63-session residual momentum on sector", "downside_vol63": "downside SD, 63 sessions", "skew63": "skewness of daily returns, 63 sessions",
    "sec_breadth": "share of sector peers with mom63 > 0",
    "dp21": "delivery percentage, 21-session mean (exchange MTO file, lagged one session)", "dp_surge": "dp21 minus its longer mean", "deliv_value63": "log delivered value, 63 sessions",
    "dp_signed21": "delivery percentage signed by the daily return, 21 sessions",
    "e_rev_yoy": "as-filed revenue growth vs the same quarter a year earlier, same basis", "e_rev_accel": "change in e_rev_yoy", "e_np_yoy": "net profit growth y/y (clipped)",
    "e_np_accel": "change in e_np_yoy", "e_margin": "net margin (clipped to [-1, 1])", "e_margin_chg": "margin change y/y", "e_loss": "1 if the latest quarter is a loss",
    "e_sue_proxy": "own-history standardised profit change (not an analyst surprise)",
    "ann_cnt21": "log(1 + announcements in 21 sessions)", "ann_surge": "announcement count vs own trailing rate", "res_ret2": "2-session return around the latest results announcement",
    "neg21": "negative-tagged announcements, 21 sessions", "pos21": "positive-tagged announcements, 21 sessions", "mgmt63": "management-change announcements, 63 sessions",
    "ins_promo_netsell126": "promoter open-market net sale % of holding, 126 sessions", "ins_pledge_create63": "promoter pledge creations, 63 sessions",
    "ins_pledge_invoke126": "pledge invocations, 126 sessions", "ins_net_trades63": "insider purchases minus sales (count), 63 sessions",
    "ord_z20": "sum of order-award z values (amount / trailing revenue), 20 sessions",
    "bench_mom63": "^NSEI close_t / close_t-63 - 1 (provider index, price return)", "bench_vol21": "SD of ^NSEI daily log returns, 21 sessions (min 18)",
    "asof_breadth": "share of the as-of liquid-250 roster with mom63 > 0 (TR_LIQUID250_ISSUANCE_V1)",
}
FAMILY_SOURCE = {
    "PRICE": ("research/nse-bhavcopy (exchange CM bhavcopy) + history-max (calendar)", "same session", "panelfeat.compute", "NaN when the lookback is incomplete", "a true 0 return is possible"),
    "VOL": ("research/nse-bhavcopy", "same session", "riskfeat.ewma", "NaN without history", "0 only for a constant price"),
    "SECTOR": ("backend/data/nifty500.csv (TODAY's industry labels, committed 2026-06-07) + bhavcopy", "static table", "panelfeat_sector.compute", "NaN without peers; 'Unknown' sector for non-members", "0 legitimate for relative features"),
    "DELIVERY": ("research/nse-mto (exchange MTO), lagged one session", "previous session", "delivery.compute", "NaN when the MTO file is absent", "0 legitimate"),
    "EARNINGS": ("research/earnings/records.json.gz (as-filed XBRL/HTML via nse-results-docs; integrated filings from 2025)", "publish timestamp <= origin close", "earnings.compute", "NaN when a required quarter/basis is missing", "e_loss 0 legitimate"),
    "ANNOUNCEMENTS": ("research/nse-announcements (store symbols only in A1)", "broadcast time <= 15:30 at the origin", "announce.compute", "NaN for non-store symbols (A1 store gate)", "0 = no announcement (only for store symbols)"),
    "INSIDER": ("research/news/nse-pit (store symbols only; feed returns nothing after ~2026-05-01)", "broadcast time", "agg_all_signals_a1 inline", "NaN for non-store symbols; ZERO for store symbols even after the feed ended (unknown coded as 0)", "0 ambiguous after 2026-05-01"),
    "ORDERS": ("research/order-feasibility-20261125/feasibility.json (fixed research file, last event 2026-11-02)", "first_avail <= origin", "agg_all_signals_a1 inline", "NaN for non-store symbols; ZERO for later origins (stale source)", "0 ambiguous after 2026-11-02"),
    "CONTEXT": ("bench: history-max/^NSEI (provider); breadth: frozen issuance table (training) / live computation (amended emits)", "same session", "panelfeat.context + liquid250 peer_breadth", "breadth: None -> NaN -> design 0 before the 8 Dec amendments; now NaN refuses the issue", "breadth 0 legitimate (all members falling); bench_mom63 0 legitimate"),
}
TRANSFORM = {"cross_sectional": "per-origin average rank among the origin's issued rows in (-0.5, 0.5); missing -> 0 (neutral rank)",
             "indicator": "per store-only / sparse family (EARNINGS, ANNOUNCEMENTS, INSIDER, ORDERS, SECTOR, DELIVERY): 1 if every feature of the family is missing",
             "context": "raw value, missing -> 0 (A1 design); the amended emits refuse a missing context instead"}


def main() -> int:
    from model_input_gate import DOMAIN
    fz = np.load(RES / "agg-all-signals-a1" / "features.npz", allow_pickle=True)
    X, names = fz["X"], list(fz["names"])
    fam = json.loads((RES / "agg-all-signals-a1" / "families.json").read_text())
    w = RES / "breadth-incident-20261208" / "issued-20261204-work" / "stack-fwd-v1"
    lx = np.load(w / "features.npz", allow_pickle=True)
    lmeta = pd.read_csv(w / "rows.csv.gz", usecols=["origin"])
    live = (lmeta["origin"] == "2026-12-04").to_numpy()
    XL = lx["X"][live]
    par = json.loads((RES / "breadth-incident-20261208" / "parity.json").read_text())
    gate = json.loads((RES / "breadth-incident-20261208" / "gate_replay.json").read_text())["cases"]["STACK_FWD_v1"]["corrected"]["info"]
    feats = []
    for g, fs in fam.items():
        src, cutoff, impl, miss, zero = FAMILY_SOURCE[g]
        for f in fs:
            j = names.index(f)
            v = X[:, j]
            fin = v[np.isfinite(v)]
            lv = XL[:, list(lx["names"]).index(f)]
            pi = par["price_independent"]["features"].get(f)
            parity = {"frozen_vs_today_build": par["historical_frozen_vs_today_build"].get(g, {}).get("mismatch_cells"),
                      "frozen_vs_today_build_value_diffs": par["historical_frozen_vs_today_build"].get(g, {}).get("value_diff_cells"),
                      "independent_raw_reference": ({"rows": pi["rows"], "rows_rel_diff_over_1e-6": pi["rows_rel_diff_over_1e-6"],
                                                     "explained_by": "unheld special sessions omitted by the PREVCLOSE chain in training and live alike (unheld_sessions.json)" if pi["rows_rel_diff_over_1e-6"] else None}
                                                    if pi else (par["context_independent"].get(f) if g == "CONTEXT" else None))}
            feats.append({"feature": f, "family": g, "definition": DEF[f], "source": src, "availability_cutoff": cutoff, "producer": impl,
                          "units": "fraction" if f.startswith(("mom", "rev", "ma50", "prox", "dist", "rel_", "resid", "e_rev", "e_np", "e_margin", "bench_mom", "sec_mom")) else
                                   ("log rupees" if f in ("log_traded_value", "deliv_value63") else ("percent" if f.startswith("dp") else ("share" if "breadth" in f else "native"))),
                          "missing_semantics": miss, "legitimate_zero": zero,
                          "transform": TRANSFORM["context"] if g == "CONTEXT" else TRANSFORM["cross_sectional"], "cross_sectional_reference": None if g == "CONTEXT" else "the issued rows of the same origin",
                          "implementation": {"training": "agg_all_signals_a1.stage_features on the frozen issuance (2012-2026-10-19)", "replay": "same code (research_snapshot / a1r_features reconstructions)",
                                             "live": "stack_fwd(_v2).build_features -> the same stage_features + (CONTEXT asof_breadth) stack_live_inputs.set_live_breadth"},
                          "validity_domain": list(DOMAIN[f]) if f in DOMAIN else None,
                          "training_support": {"coverage": round(float(np.isfinite(v).mean()), 4), "q01": float(np.quantile(fin, .01)), "q50": float(np.quantile(fin, .5)), "q99": float(np.quantile(fin, .99)),
                                               "min": float(fin.min()), "max": float(fin.max())},
                          "live_20261204": {"coverage": round(float(np.isfinite(lv).mean()), 4), "median": float(np.nanmedian(lv)) if np.isfinite(lv).any() else None,
                                            "median_shift_in_scale_units": gate.get("median_shift_scale_units", {}).get(f)},
                          "parity": parity,
                          "model_behaviour_when_invalid": "hard refusal (gate) for PRICE/VOL > 5% missing, any CONTEXT missing, domain/unit violations; row-level gaps are warnings; store-family staleness is a recorded warning"})
    known = {
        "asof_breadth": "DEFECT (fixed by STACK_FWD v1 amendment 2 / v2 amendment 1): frozen table ended 2026-10-19 -> live NaN -> design 0",
        "INSIDER": "KNOWN_LIMITATION (v1 registered): unknown coded as 0 after the feed ended; v2 removes the family",
        "ORDERS": "KNOWN_LIMITATION: fixed research file, last event 2026-11-02; live rows read 'no event' (gate warning SOURCE_STALE)",
        "SECTOR": "KNOWN_LIMITATION (survivorship): today's label table; 'Unknown' marks non-members (membership AUC 1.0); no dated source held",
        "store_indicators": "KNOWN_LIMITATION (survivorship): live 'wholly missing' means 'not in the fixed 499-name store' (25 of 239 rows on 4 Dec)",
        "live_population": "OWNER_DECISION: the registered live roster admits rows the historical issuance excluded by eligibility (9 of 239 on 4 Dec; gate warning ROWS_INELIGIBLE_UNDER_TRAINING_RULE)",
        "panel_calendar": "KNOWN_DEVIATION (registered, CLOCKFIX_R1): 19 special sessions are not held; their returns are omitted in training and live alike",
        "refit_grid": "KNOWN_LIMITATION: refits see only the frozen grid (last origin 2026-10-19)",
    }
    models = {
        "STACK_FWD_v1": {"inputs": "all 53 A1 features (9 families)", "design": "A1 design: 48 ranked + 6 indicators + 3 context = 57? see design_width", "models": "ridge + HistGradientBoosting (frozen 1ba5b2d9)", "gate": "model_input_gate (pinned)", "live_path": "tools/personal/stack_fwd.py"},
        "STACK_FWD_v2": {"inputs": "A1 features minus INSIDER", "models": "ridge + GBT (frozen 75ee1fa7)", "gate": "model_input_gate (pinned)", "live_path": "tools/personal/stack_fwd_v2.py"},
        "RANGE_IV_v1": {"inputs": ["same-session exchange CM bhavcopy (spot, EWMA scale from held closes, last 320 sessions)", "same-session F&O bhavcopy -> ATM implied volatility (nse-fo derived)", "frozen z quantiles (registration)"],
                        "guards": "refuses without both files for the session; a name without finite positive IV or EWMA scale is not eligible; completion receipts", "frozen_tables": "z quantiles only (by design)", "breadth_class_risk": "none found"},
        "REV_FWD_v1": {"inputs": ["same-day Yahoo analyst snapshot (analyst_snapshot.py) for the as-of liquid-250 roster"], "guards": "STALE_INPUTS (panel/exchange file); snapshot fetched before the next open",
                       "frozen_tables": "none", "breadth_class_risk": "no coverage floor: a partly failed snapshot still completes (4 Dec: 206 SCORED / 33 UNSCORED) -> recommendation, not changed (registered study)"},
        "DIST_RISK_v1": {"inputs": ["store panel (history-max, provider adjusted closes)", "ridge risk-model features", "pooled standardised quantiles"], "guards": "MIN_FORECASTED_SHARE 0.5, fit provenance, 63-session refit cadence",
                         "frozen_tables": "none", "breadth_class_risk": "none found"},
        "research_snapshot": {"inputs": "A1 features for live origins with the as-of breadth (research_snapshot.py), STACK_frozen / STACK_refit / C_refit / mom12_1; V4 add-on = A1R2 minus SECTOR and EARNINGS",
                              "gate": "model_input_gate is applied in the 2026-12-08 snapshot run (see snapshot manifest)"},
    }
    graph = []
    for ft in feats:
        graph.append({"source": ft["source"].split(" (")[0], "feature": ft["feature"], "transform": "context_raw" if ft["family"] == "CONTEXT" else "rank_per_origin",
                      "models": ["STACK_FWD_v1"] + ([] if ft["family"] == "INSIDER" else ["STACK_FWD_v2"]) + (["V4_research"] if ft["family"] not in ("SECTOR", "EARNINGS", "ORDERS") else [])})
    for g in fam:
        if g in ("EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS", "SECTOR", "DELIVERY"):
            graph.append({"source": "derived", "feature": f"MISSING_{g}", "transform": "family_missing_indicator", "models": ["STACK_FWD_v1"] + ([] if g == "INSIDER" else ["STACK_FWD_v2"])})
    body = {"schema": "TR_FEATURE_CONTRACTS_V1", "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "outcome_free": True,
            "features": feats, "transforms": TRANSFORM, "known_issues": known, "models": models, "dependency_graph": graph,
            "design_width": {"STACK_FWD_v1": 59, "STACK_FWD_v2": 54},
            "evidence": {k: hashlib.sha256((RES / "breadth-incident-20261208" / k).read_bytes()).hexdigest() for k in ("parity.json", "gate_replay.json", "incident.json", "unheld_sessions.json")}}
    body["models"]["STACK_FWD_v1"]["design"] = "A1 design: 50 ranked columns + 6 family indicators + 3 raw context = 59"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(body, indent=1))
    print("features", len(feats), "->", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
