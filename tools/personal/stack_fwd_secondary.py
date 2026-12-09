#!/usr/bin/env python3
"""STACK_FWD_v1 secondary analysis S1: the issued STACK score's partial rank association with the registered H20 target, given 12-1 momentum and
liquidity at the origin (prospective evidence directive, owner, Wed 9 Dec 2026). It changes nothing in STACK_FWD_v1: not its score, model, population,
counting, primary endpoint, decision rule or evaluation date. It never writes the study journal (research/stack-fwd/); its own files live under
research/stack-fwd-secondary/ and docs/forecasting/preregistration-stack-fwd-v1-analysis-note-1.json.

  historical   reproduce the motivating statistic (realize-20261209 increment.json) with this module's frozen statistic, prove the live liquidity
               definition (rank of A1's log_traded_value) equals the historical one (rank of the trailing traded value within the roster), and the
               planning power of the endpoint; exposed origins only (no prospective record, no reserve)
  note         write the hash-linked analysis note (once; refuses to overwrite; refuses once any counted STACK_FWD_v1 outcome exists)
  capture      for every complete STACK_FWD_v1 issue governed by amendment 2 that has no sidecar: bind research/stack-fwd/work to the issue (the gate's
               recorded live_feature_sha256 must equal the workspace's live rows) and write the issue's contemporaneous comparators (stack, 12-1
               momentum, log traded value) as an immutable sidecar; never reads outcomes; idempotent; a conflicting re-capture is refused and logged
  status       counts only (issues, sidecars, comparator coverage); no statistic, no outcome
  evaluate     SEALED until the note's boundary (156 counted origins matured AND not before 2029-11-26); refuses without reading any outcome before it

The frozen per-origin statistic (origin_statistic): on the rows with a finite score, outcome, momentum and liquidity (>= MIN_ROWS rows), each variable
is replaced by its average-tie rank, standardised (population SD); the standardised score ranks and outcome ranks are each residualised by ordinary
least squares on [1, momentum rank, liquidity rank]; the statistic is the Pearson correlation of the two residual vectors."""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
STUDY = RES / "stack-fwd"                                   # read only
SEC = RES / "stack-fwd-secondary"
NOTE = ROOT / "docs" / "forecasting" / "preregistration-stack-fwd-v1-analysis-note-1.json"
MIN_ROWS = 40
BLOCK = 26
ALPHA = 0.025
NEEDED = 156
NOT_BEFORE = "2029-11-26"
MATERIAL = 0.02
SEED = 20261209
CS_PARAMS = {"lag": 3, "q": 8, "block_len": BLOCK, "n_boot": 2000, "seed": SEED}      # conservative_stack, exactly as the primary's registered test
CI_DRAWS = 4000
DEPENDENCIES = ("backend/app/forecast/inference.py", "tools/personal/stack_fwd.py", "tools/personal/stack_population.py", "tools/personal/stack_live_inputs.py",
                "tools/personal/model_input_gate.py", "tools/personal/range_iv_shadow.py")
FORECAST_KINDS = ("FORECAST", "ISSUE_COMPLETE", "ISSUE_ABANDONED", "AMENDMENT_NOTE")   # the only journal kinds this tool may parse


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(o) -> str:
    return sha(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode())


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------------------------------------------------------------- the statistic
def _zrank(v: np.ndarray) -> np.ndarray | None:
    from scipy.stats import rankdata
    r = rankdata(v)                                          # average ranks for ties
    sd = r.std()
    return None if sd <= 0 else (r - r.mean()) / sd


def origin_statistic(F, Y, M, Lq, min_rows: int = MIN_ROWS) -> float:
    """the frozen per-origin partial rank correlation (see the module docstring). NaN when fewer than min_rows complete rows, when the score or the
    outcome is constant, or when either residual has no variance after the controls. A constant control carries no rank information and is dropped
    (projection on the intercept only); this never occurred on the 407 historical origins (historical stage asserts it)."""
    F, Y, M, Lq = (np.asarray(x, dtype=float) for x in (F, Y, M, Lq))
    ok = np.isfinite(F) & np.isfinite(Y) & np.isfinite(M) & np.isfinite(Lq)
    if ok.sum() < min_rows:
        return float("nan")
    zf, zy = _zrank(F[ok]), _zrank(Y[ok])
    if zf is None or zy is None:
        return float("nan")
    cols = [np.ones(int(ok.sum()))] + [z for z in (_zrank(M[ok]), _zrank(Lq[ok])) if z is not None]
    X = np.column_stack(cols)
    rf = zf - X @ np.linalg.lstsq(X, zf, rcond=None)[0]
    ry = zy - X @ np.linalg.lstsq(X, zy, rcond=None)[0]
    if rf.std() < 1e-12 or ry.std() < 1e-12:
        return float("nan")
    return float(np.corrcoef(rf, ry)[0, 1])


def aggregate(series) -> dict:
    """the frozen aggregation and inference: equal-weighted mean over valid origins; the primary's procedure (conservative_stack, block 26: the MAXIMUM of
    the one-sided Newey-West, EWC, block-t and moving-block-bootstrap p-values for mean > 0) and a 95% moving-block-bootstrap interval (block 26)."""
    from app.forecast import inference as INF
    x = np.asarray(series, float)
    x = x[np.isfinite(x)]
    out = {"origins": int(len(x)), "mean": float(x.mean()) if len(x) else None}
    if len(x) >= 30:
        cs = INF.conservative_stack(x, **CS_PARAMS)
        out["p_one_sided_max"] = cs["p_max"]
        out["p_components"] = {k: v for k, v in cs.items() if k.startswith("p_") and k != "p_max"}
        lo, hi = INF.block_ci_mean(x, 0.95, BLOCK, CI_DRAWS, seed=SEED)
        out["ci95"] = [lo, hi]
    return out


def decide(primary: dict, secondary: dict) -> dict:
    """fixed-sequence gatekeeping: the secondary is tested at ALPHA only if the registered primary CLAIMS (p_max < 0.025 and mean > 0); the primary's own
    allocation is untouched and the family-wise error stays <= 0.025. Otherwise the secondary is reported descriptively and makes no claim."""
    pc = primary.get("p_one_sided_max") is not None and primary["p_one_sided_max"] < ALPHA and (primary.get("mean") or 0) > 0
    if not pc:
        return {"primary_claim": False, "secondary": "DESCRIPTIVE_ONLY (gate closed: the primary did not claim)"}
    sc = secondary.get("p_one_sided_max") is not None and secondary["p_one_sided_max"] < ALPHA and (secondary.get("mean") or 0) > 0
    mat = bool(secondary.get("ci95") and secondary["ci95"][0] > MATERIAL)
    return {"primary_claim": True, "secondary": "CLAIM_POSITIVE_PARTIAL_ASSOCIATION" if sc else "NO_CLAIM",
            "practical_reading": (f"DESCRIPTIVE: lower 95% moving-block bound above the conventional {MATERIAL}" if mat else f"DESCRIPTIVE: lower 95% bound not above the conventional {MATERIAL}"),
            "not_a_claim_of": "profitability, top-20 return, superiority to momentum, C or a seed bag, causal attribution, absence of every survivorship channel"}


# ---------------------------------------------------------------------------------------------------------------------------------- journal access
def journal_bodies(path: Path | None = None) -> list[dict]:
    """the study journal's FORECAST / ISSUE_* / AMENDMENT_NOTE bodies, with each line's own chain hash. Outcomes live in another file (outcomes.ndjson),
    which this function never opens; any other kind is skipped unparsed beyond its kind."""
    p = path or (STUDY / "predictions.ndjson")
    out = []
    if not p.exists():
        return out
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        b = rec.get("body", {})
        if b.get("kind") in FORECAST_KINDS:
            out.append({**b, "_line_sha256": sha(line.encode())})
    return out


@contextlib.contextmanager
def study_lock():
    """the study's own non-blocking run lock (stack_fwd.run_lock's file): never read a workspace an emit is writing."""
    if not STUDY.exists():
        yield True                                          # no study folder: nothing to read, nothing to lock
        return
    fh = open(STUDY / ".run.lock", "a")                      # the study's existing lock file; flock only, content never changed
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


def note() -> dict | None:
    if not NOTE.exists():
        return None
    n = json.loads(NOTE.read_text())
    assert canon({k: v for k, v in n.items() if k != "sha256"}) == n["sha256"], "analysis note hash"
    return n


def write_note(draft: bool = False) -> dict:
    """record the analysis note once: hash-linked to STACK_FWD_v1 amendment 3 (the latest of its chain), to the journal tip and to the historical
    receipt; refuses if a note exists or if any STACK_FWD_v1 outcome line exists (no outcome may precede it)."""
    import stack_fwd as SF
    if NOTE.exists() and not draft:
        raise SystemExit("analysis note exists; never rewritten")
    op = STUDY / "outcomes.ndjson"
    if op.exists() and op.stat().st_size > 0:                # never read: its size alone decides
        raise SystemExit("refused: STACK_FWD_v1 outcomes exist; a note recorded now would not precede them")
    hist = SEC / "historical.json"
    reg, am1, am2, am3 = SF.registration(), SF.amendment(), SF.amendment2(), SF.amendment3()
    assert am2 and am3, "amendments 2 and 3 must be recorded"
    lines = [l for l in (STUDY / "predictions.ndjson").read_text().splitlines() if l.strip()]
    st = SF.status()
    h = json.loads(hist.read_text())
    n = {"schema": "TR_PREREGISTRATION_ANALYSIS_NOTE", "candidate_version": "STACK_FWD_v1", "analysis_note": 1, "analysis": "S1",
         "parent_sha256": am3["sha256"], "chain": {"registration": reg["sha256"], "amendment_1": am1["sha256"], "amendment_2": am2["sha256"], "amendment_3": am3["sha256"]},
         "recorded_utc": now_utc(), "authorised_by": "owner directive 'PROSPECTIVE EVIDENCE, FINAL INTEGRITY CLOSURE AND SUSTAINED FORECASTING' (9 Dec 2026), item 2.1",
         "state_at_recording": {"journal_lines": len(lines), "journal_tip_line_sha256": sha(lines[-1].encode()) if lines else None,
                                "counted_origins": st["counted_origins"], "outcomes_recorded": st["outcomes_recorded"],
                                "complete_issues": [(c["origin"], c["grade"], c["input_gate"]) for c in st["complete_issues"]]},
         "changes_nothing": "the registered score, features, models, refit, roster and population, origin and grade rules, target, counting, primary endpoint, "
                            "primary decision rule (conservative stack p < 0.025, mean > 0) and evaluation timing are unchanged; the registration's own "
                            "descriptive secondary (IC increment over MOM12_1) is unchanged; nothing is written to the study journal",
         "hypothesis": {"question": "Does the issued STACK_FWD_v1 score exhibit a positive partial rank association with the registered H20 target, conditional "
                                    "on the contemporaneous 12-1 momentum and liquidity of the issued names?",
                        "null": "the mean over counted origins of the per-origin partial rank correlation is <= 0",
                        "alternative": "the mean is > 0 (one-sided)",
                        "not_tested": ["C or seed-bag superiority", "economic profitability or top-20 return", "superiority to momentum",
                                       "causal attribution of the information", "absence of every historical survivorship or membership channel",
                                       "nonlinear momentum or other controls"],
                        "motivation": "POST_HOC historical estimate 0.0542 [0.0360, 0.0773] on 407 exposed origins (realize-20261209 increment.json; reproduced "
                                      "exactly by this module): historically motivated, never a guarantee; the source of the association is not attributed: A1's "
                                      "SECTOR and EARNINGS families carry a known membership channel in history; it cannot discriminate among live names directly, "
                                      "but its influence on the learned weights is not excluded",
                        "distinct_from_registered_secondary": "S1 is NOT the registration's descriptive secondary (the paired IC increment over MOM12_1, which "
                                                              "amendment 1 states is unpowered, ~0.12); a partial correlation is not a difference of ICs; that "
                                                              "secondary is unchanged"},
         "endpoint": {"per_origin": "origin_statistic(F, Y, M, L) in tools/personal/stack_fwd_secondary.py: rows with finite F, Y, M, L; each replaced by its "
                                    "average-tie rank, standardised by the population SD; F and Y residualised by OLS on [1, M, L] (a control with zero rank "
                                    "variance is dropped); Pearson correlation of the residuals; NaN (origin invalid) if fewer than 40 complete rows, a constant "
                                    "F or Y, or a residual without variance",
                      "F": "stack_pp of the issue's FORECAST records (the registered score; any monotone transform is equivalent)",
                      "Y": "the registered target y of the RANGE_IV_v1 scorer (amendments 1-3) as recorded in outcomes.ndjson, state SCORED only; UNRESOLVED rows "
                           "dropped (the historical 0.054 used A1's label construction, not this scorer)",
                      "M": "mom12_1 of the issued live rows (A1 feature; equals the FORECAST record's value)",
                      "L": "log_traded_value of the issued live rows (A1 feature = log of the 63-session median of close x volume); rank-identical to the "
                           "historical within-roster traded-value percentile (historical.json: per-origin statistic identical, max difference 0.0)",
                      "aggregation": "equal-weighted (date-balanced) mean over valid origins of the evaluation set",
                      "deviation_from_historical": "none in value on the 407 historical origins; the constant-control rule is a definition for a degenerate case that never occurred"},
         "population": {"evaluation_set": f"the first {NEEDED} DISTINCT origins, in CHRONOLOGICAL order, counted by the PRIMARY's own rule (stack_fwd.counts: "
                                          "PROSPECTIVE complete issue, input gate QUALIFIED under amendment 2, population rule under amendment 3 after its "
                                          "AMENDMENT_NOTE); if the registered primary evaluation uses any other set, S1 is reported DESCRIPTIVE_ONLY",
                        "rows": "the issue's FORECAST records with a verified comparator sidecar and a SCORED outcome",
                        "excluded": "the 2026-11-20 LATE issue, the 2026-12-04 PROSPECTIVE_DEFECTIVE_INPUT issue (no input gate) and every non-counted issue, as for the primary",
                        "comparator_missingness": "an origin without a verified sidecar (research/stack-fwd-secondary/comparators/<origin>__<issue_id>.json) or with "
                                                  "fewer than 40 complete rows contributes no value to S1 and is NOT replaced; it never affects the primary or its counting; "
                                                  "the evaluation set is never extended to make up for missing S1 values"},
         "temporal_information": "M and L are read from the issue's own workspace (research/stack-fwd/work), accepted only when the workspace's live rows hash to the "
                                 "issue's recorded input-gate live_feature_sha256 and M equals every FORECAST record's mom12_1; captured after the issue by "
                                 "weekly_emits (post-chain, non-blocking) or manually, with the true capture time; never recomputed from later source histories",
         "inference": {"test": f"app.forecast.inference.conservative_stack(series, **{CS_PARAMS}): the maximum of the one-sided Newey-West (lag 3), EWC, "
                               "block-t (q 8) and moving-block-bootstrap (block 26, 2000 draws) p-values for mean > 0 (the primary's own procedure, as "
                               "registered: block 26); a 95% moving-block-bootstrap interval, block 26, 4000 draws, seed 20261209 (descriptive)",
                       "completeness": "evaluate() refuses, writing nothing, unless every FORECAST row of the evaluation set has a recorded outcome line "
                                       "(SCORED or UNRESOLVED_*); UNRESOLVED rows are dropped from their origin",
                       "dependencies_sha256_at_recording": {d: sha((ROOT / d).read_bytes()) for d in DEPENDENCIES},
                       "dependence": "overlapping H20 windows and temporal dependence: block 26 weekly origins; cross-sectional clustering is absorbed by the "
                                     "origin-level statistic (one value per origin)",
                       "sensitivity_reported_not_decisive": ["block 13 and 52", "origins with complete sidecars only vs all evaluable origins"]},
         "multiplicity": {"rule": "fixed-sequence gatekeeping: S1 is tested at one-sided 0.025 ONLY IF the registered primary CLAIMS; otherwise S1 is "
                                  "DESCRIPTIVE_ONLY. The primary's 0.025 is untouched and the family-wise error rate stays <= 0.025",
                          "practical_interpretation": f"separately from significance and DESCRIPTIVE only: whether the 95% moving-block lower bound exceeds "
                                                      f"{MATERIAL}, a convention (about a third to a half of the 0.04-0.07 realistic IC range), not validated; "
                                                      "with about 6 blocks the bound may be anti-conservative; no claim attaches to it",
                          "gate_enforced_in_code": "evaluate() computes the registered primary statistic on the same set and applies decide(); the registered "
                                                   "STACK_FWD_v1 evaluation governs the primary verdict",
                          "decision_code": "decide() in tools/personal/stack_fwd_secondary.py"},
         "evaluation_boundary": {"when": f"once, with the primary: after the first {NEEDED} counted origins have matured under the exchange calendar (scorer window "
                                         f"status OK and exit held) and not before {NOT_BEFORE}",
                                 "sealed": "evaluate() refuses before the boundary without opening outcomes.ndjson; status shows counts only",
                                 "no_interim": "no interim look, no early stop, no repeated testing, no extension for missing comparators"},
         "power": {"source": "research/stack-fwd-secondary/historical.json (code and data hashes inside); exposed history, planning only",
                   "se_at_156_block26": h["power"]["se_by_n_and_block"]["n156_L26"],
                   "BINDING_s1_alone_actual_test_power": h["power"]["BINDING_s1_alone_actual_test_power"],
                   "BINDING_gatekept_joint_power": h["power"]["BINDING_gatekept_joint_power"],
                   "primary_alone_actual_test_power_for_information": h["power"]["primary_alone_actual_test_power_for_information"],
                   "primary_note": h["power"]["primary_note"], "monte_carlo_se_at_most": h["power"]["monte_carlo_se_at_most"],
                   "normal_approximation_upper_bound_at_156_alpha_0.025": {k.split("_mu")[1].split("_a")[0]: v for k, v in h["power"]["normal_approximation_upper_bound"].items()
                                                                          if k.startswith("n156_") and k.endswith("_a0.025_vs_zero")},
                   "caveats": h["power"]["caveats"]},
         "historical_receipt_sha256": sha(hist.read_bytes()), "code_sha256": {"stack_fwd_secondary.py": sha(Path(__file__).read_bytes())},
         "comparator_binding": "a sidecar is accepted only when the workspace's live rows hash to the issue's input-gate live_feature_sha256, its feature "
                               "names equal the registered A1 order, its issuers equal the FORECAST records and its momentum equals theirs"}
    n["sha256"] = canon(n)
    if draft:                                                # for review only: never the official file
        SEC.mkdir(parents=True, exist_ok=True)
        (SEC / "analysis-note-DRAFT.json").write_text(json.dumps({**n, "DRAFT": "not recorded; for review"}, indent=1))
        return {"draft": str(SEC / "analysis-note-DRAFT.json")}
    NOTE.write_text(json.dumps(n, indent=1))
    return {"note": n["sha256"], "recorded_utc": n["recorded_utc"]}


# ---------------------------------------------------------------------------------------------------------------------------------- capture
def _atomic_write_new(path: Path, data: bytes) -> bool:
    """write data at path only if path does not exist (O_EXCL on a temp name, then link): False if it already exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        os.link(tmp, path)                                   # atomic, fails if path exists
        return True
    except FileExistsError:
        return False
    finally:
        tmp.unlink(missing_ok=True)


def _log(name: str, entry: dict) -> None:
    SEC.mkdir(parents=True, exist_ok=True)
    with open(SEC / name, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True, default=str) + "\n")


def registered_names() -> list:
    """the registered A1 feature order (the gate's expected schema, stack_live_inputs.expected_schema)."""
    import stack_live_inputs as SL
    return SL.expected_schema()[0]


def capture_issue(ic: dict, forecasts: list[dict], work: Path, nt: dict | None) -> dict:
    """bind the workspace to the issue and return the sidecar body (no write). Raises ValueError with the reason when the binding fails."""
    import pandas as pd
    import model_input_gate as G
    gate = ((ic.get("inputs") or {}).get("input_gate") or {})
    rec_hash = gate.get("live_feature_sha256")
    if not rec_hash:
        raise ValueError("NOT_BINDABLE: the issue records no live_feature_sha256 (issued before amendment 2)")
    d = np.load(work / "features.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    if names != registered_names():
        raise ValueError("FEATURE_SCHEMA: the workspace's feature names or their order differ from the registered A1 design")
    meta = pd.read_csv(work / "rows.csv.gz", usecols=["origin", "a"])
    live = (meta["origin"].astype(str) == ic["origin"]).to_numpy()
    if G.sha_array(X[live]) != rec_hash:
        raise ValueError("WORKSPACE_NOT_THIS_ISSUE: research/stack-fwd/work does not hold the issued live rows (live_feature_sha256 differs)")
    a_live = meta.loc[live, "a"].astype(int).to_numpy()
    fc = {int(r["a"]): r for r in forecasts}
    if len(fc) != len(forecasts):
        raise ValueError("DUPLICATE_IDENTITY: an issuer id appears twice among the issue's FORECAST records")
    if len(set(a_live.tolist())) != len(a_live) or set(a_live.tolist()) != set(fc):
        raise ValueError("POPULATION_MISMATCH: the workspace's live rows and the issue's FORECAST records are different issuers")
    mom = X[live, names.index("mom12_1")]
    ltv = X[live, names.index("log_traded_value")]
    rows = []
    for k, a in enumerate(a_live):
        f = fc[int(a)]
        m_ = float(mom[k]) if np.isfinite(mom[k]) else None
        if (m_ is None) != (f.get("mom12_1") is None) or (m_ is not None and abs(m_ - f["mom12_1"]) > 1e-12):
            raise ValueError(f"MOMENTUM_MISMATCH: issuer {a}: workspace {m_} vs FORECAST record {f.get('mom12_1')}")
        l_ = float(ltv[k]) if np.isfinite(ltv[k]) else None
        rows.append({"a": int(a), "ident": f["ident"], "symbol": f["symbol"], "stack_pp": f["stack_pp"], "mom12_1": m_, "log_traded_value": l_,
                     "comparators_valid": bool(m_ is not None and l_ is not None)})
    rows.sort(key=lambda r: r["a"])
    body = {"schema": "TR_STACK_FWD_V1_SECONDARY_SIDECAR_V1", "study": "STACK_FWD_v1", "analysis": "S1",
            "analysis_note_sha256": nt["sha256"] if nt else None,
            "registration_sha256": forecasts[0]["registration_sha256"], "amendment_sha256": ic.get("amendment_sha256"),
            "population_amendment_sha256": ((ic.get("inputs") or {}).get("population") or {}).get("amendment_sha256"),
            "origin": ic["origin"], "issue_id": ic["issue_id"], "grade": ic["grade"], "issue_complete_body_sha256": canon({k: v for k, v in ic.items() if k != "_line_sha256"}),
            "issue_complete_line_sha256": ic["_line_sha256"], "information_cutoff": ic["origin"],
            "workspace_binding": {"recorded_live_feature_sha256": rec_hash, "recomputed_live_feature_sha256": rec_hash,
                                  "features_npz_sha256": sha((work / "features.npz").read_bytes()), "rows_csv_sha256": sha((work / "rows.csv.gz").read_bytes()),
                                  "feature_names_sha256": canon(names), "names_equal_registered_schema": True},
            "sources": {"momentum": "A1 feature mom12_1 of the issued live rows (equals each FORECAST record's mom12_1)",
                        "liquidity": "A1 feature log_traded_value of the issued live rows = log of the 63-session median of close x volume (panelfeat), "
                                     "rank-equivalent to the historical within-roster traded-value percentile"},
            "rows": rows, "rows_sha256": canon(rows), "issued": len(rows), "comparators_valid": int(sum(r["comparators_valid"] for r in rows)),
            "contains_outcomes": False}
    return body


def capture() -> dict:
    """capture every bindable complete issue without a sidecar; returns a JSON summary (never raises on a per-issue failure)."""
    nt = note()
    res = {"captured": [], "already": [], "refused": [], "skipped": [], "at_utc": now_utc()}
    with study_lock() as got:
        if not got:
            res["result"] = "BUSY: a stack_fwd emit or score holds the study lock; retry later"
            return res
        recs = journal_bodies()
        comp = [r for r in recs if r.get("kind") == "ISSUE_COMPLETE"]
        for ic in comp:
            key = f"{ic['origin']}__{ic['issue_id']}"
            path = SEC / "comparators" / f"{key}.json"
            fc = [r for r in recs if r.get("kind") == "FORECAST" and r.get("issue_id") == ic["issue_id"]]
            try:
                body = capture_issue(ic, fc, STUDY / "work", nt)
            except Exception as e:                           # noqa: BLE001  one issue's failure never stops the others
                reason = str(e) if isinstance(e, ValueError) else f"ERROR {type(e).__name__}: {e}"
                if reason.startswith("NOT_BINDABLE"):
                    res["skipped"].append({"issue": key, "reason": reason[:300]})
                    continue
                if reason.startswith("WORKSPACE_NOT_THIS_ISSUE") and path.exists():
                    res["already"].append(key)                # captured earlier; the workspace has since moved on (expected)
                    continue
                res["refused"].append({"issue": key, "reason": reason[:300]})   # includes a bindable issue whose workspace is gone: its comparators are lost
                _log("incidents.ndjson", {"kind": "CAPTURE_REFUSED", "issue": key, "reason": reason, "at_utc": res["at_utc"]})
                continue
            if path.exists():
                old = json.loads(path.read_text())
                if old.get("rows_sha256") == body["rows_sha256"] and old.get("issue_complete_line_sha256") == body["issue_complete_line_sha256"]:
                    res["already"].append(key)
                else:
                    res["refused"].append({"issue": key, "reason": "CONFLICT: a sidecar with different content exists; not overwritten"})
                    _log("incidents.ndjson", {"kind": "CAPTURE_CONFLICT", "issue": key, "existing_rows_sha256": old.get("rows_sha256"),
                                              "new_rows_sha256": body["rows_sha256"], "at_utc": res["at_utc"]})
                continue
            body["captured_utc"] = now_utc()
            body["capture_code_sha256"] = sha(Path(__file__).read_bytes())
            body["sha256"] = canon({k: v for k, v in body.items() if k != "sha256"})
            if _atomic_write_new(path, json.dumps(body, indent=1, sort_keys=True).encode()):
                res["captured"].append(key)
            else:
                res["refused"].append({"issue": key, "reason": "RACE: the sidecar appeared during capture; not overwritten"})
    res["result"] = "OK" if not res["refused"] else "ATTENTION"
    _log("capture-log.ndjson", {k: v for k, v in res.items()})
    return res


# ---------------------------------------------------------------------------------------------------------------------------------- status / evaluate
def counted_issues() -> list[dict]:
    """the primary's counted origins, by the primary's own rule (stack_fwd.counts / status), never re-derived here."""
    import stack_fwd as SF
    import stack_live_inputs as SL
    import stack_population as SP
    recs = journal_bodies()
    am2 = SF.amendment2() if SF.AMEND2.exists() else None
    am3 = SF.amendment3()
    pos = SP.governed_after(recs, am3)
    out, seen = [], set()
    for k, r in enumerate(recs):
        if r.get("kind") == "ISSUE_COMPLETE" and r.get("grade") == "PROSPECTIVE" and SF.counts(r, am2, am3, pos is not None and k > pos) and r["origin"] not in seen:
            out.append(r)
            seen.add(r["origin"])
    return sorted(out, key=lambda r: r["origin"])                 # the evaluation set is the first NEEDED distinct counted origins in chronological order


def status() -> dict:
    side = sorted((SEC / "comparators").glob("*.json")) if (SEC / "comparators").exists() else []
    bodies = [json.loads(p.read_text()) for p in side]
    cnt = counted_issues()
    cap = {(b["origin"], b["issue_id"]) for b in bodies}
    nt = note()
    return {"analysis_note": nt["sha256"] if nt else "NOT_RECORDED", "counted_origins_primary_rule": len(cnt), "needed": NEEDED, "not_before": NOT_BEFORE,
            "sidecars": len(bodies), "counted_with_sidecar": sum(1 for r in cnt if (r["origin"], r["issue_id"]) in cap),
            "comparator_rows_valid_of_issued": [int(sum(b["comparators_valid"] for b in bodies)), int(sum(b["issued"] for b in bodies))],
            "incidents": sum(1 for _ in open(SEC / "incidents.ndjson")) if (SEC / "incidents.ndjson").exists() else 0,
            "evaluation": "SEALED: no statistic, no outcome before the boundary"}


def boundary(today: dt.date | None = None, counted: list[dict] | None = None, last_exchange_session: str | None = None, window=None) -> str | None:
    """None when the evaluation may run; otherwise the reason. Uses no outcome: dates, counts, FORECAST sessions and the scorer's own calendar window
    (range_iv_shadow.score_window: WAIT_CALENDAR outside the authoritative exchange calendar), never outcomes.ndjson."""
    today = today or dt.date.today()
    if today < dt.date.fromisoformat(NOT_BEFORE):
        return f"SEALED: not before {NOT_BEFORE}"
    counted = counted if counted is not None else counted_issues()
    if len(counted) < NEEDED:
        return f"SEALED: {len(counted)} of {NEEDED} counted origins"
    if window is None:
        import range_iv_shadow as RV
        window = RV.score_window
    if last_exchange_session is None:
        held = sorted(p.stem for p in (RES / "nse-bhavcopy").glob("2*.zip"))
        last_exchange_session = held[-1] if held else "0000-00-00"
    recs = journal_bodies()
    first = counted[:NEEDED]
    waiting = 0
    for r in first:
        f = next(x for x in recs if x.get("kind") == "FORECAST" and x.get("issue_id") == r["issue_id"])
        w = window(r["origin"], f["entry_session"], f["exit_session"])
        if w.get("status") != "OK" or w["exit"] > last_exchange_session:
            waiting += 1
    if waiting:
        return f"SEALED: {waiting} of the first {NEEDED} counted origins have not matured under the exchange calendar (WAIT_MATURITY / WAIT_CALENDAR)"
    return None


def evaluate() -> dict:
    """the one evaluation. Refuses before the boundary WITHOUT opening outcomes.ndjson. Past it: the evaluation set is the first NEEDED distinct counted
    origins in chronological order; it refuses (writing nothing) unless every FORECAST row of those issues has a recorded outcome line (SCORED or
    UNRESOLVED_*). It computes the registered primary statistic on the same set ONLY to apply the gate (decide); the registered STACK_FWD_v1 evaluation
    governs the primary verdict: if it differs, or uses another set, S1 is DESCRIPTIVE_ONLY. Writes evaluation.json once."""
    from scipy.stats import spearmanr
    why = boundary()
    if why:
        return {"result": why}
    if (SEC / "evaluation.json").exists():
        return {"result": "ALREADY_EVALUATED (one evaluation only)"}
    nt = note()
    assert nt is not None, "no analysis note"
    cnt = counted_issues()[:NEEDED]
    recs = journal_bodies()
    outs = {}
    for line in (STUDY / "outcomes.ndjson").read_text().splitlines():          # opened only here, after the boundary
        if line.strip():
            b = json.loads(line)["body"]
            outs[(b["origin"], b["symbol"])] = b
    rows = {r["issue_id"]: [f for f in recs if f.get("kind") == "FORECAST" and f.get("issue_id") == r["issue_id"]] for r in cnt}
    missing = sum(1 for r in cnt for f in rows[r["issue_id"]] if (r["origin"], f["symbol"]) not in outs)
    if missing:
        return {"result": f"SEALED/INCOMPLETE_SCORING: {missing} FORECAST rows of the evaluation set have no outcome line; run the study's scorer first; nothing written"}
    prim, secn, cover = [], [], []
    for r in cnt:
        fc = rows[r["issue_id"]]
        y = {f["symbol"]: (outs[(r["origin"], f["symbol"])].get("y") if outs[(r["origin"], f["symbol"])].get("state") == "SCORED" else None) for f in fc}
        pf = [(f["stack_pp"], y[f["symbol"]]) for f in fc if isinstance(y[f["symbol"]], (int, float))]
        prim.append(float(spearmanr(*zip(*pf)).correlation) if len(pf) >= 3 else float("nan"))
        p = SEC / "comparators" / f"{r['origin']}__{r['issue_id']}.json"
        if not p.exists():
            secn.append(float("nan"))
            cover.append(0)
            continue
        sc = json.loads(p.read_text())
        Y = np.array([y.get(row["symbol"]) if isinstance(y.get(row["symbol"]), (int, float)) else np.nan for row in sc["rows"]], float)   # unresolved: dropped
        F = np.array([row["stack_pp"] for row in sc["rows"]], float)
        M = np.array([row["mom12_1"] if row["mom12_1"] is not None else np.nan for row in sc["rows"]], float)
        Lq = np.array([row["log_traded_value"] if row["log_traded_value"] is not None else np.nan for row in sc["rows"]], float)
        secn.append(origin_statistic(F, Y, M, Lq))
        cover.append(1)
    pa, sa = aggregate(prim), aggregate(secn)
    res = {"note": nt["sha256"], "evaluation_set": [r["origin"] for r in cnt], "primary_recomputed_for_the_gate": pa, "secondary": sa,
           "decision": decide(pa, sa), "origins_with_sidecar": int(sum(cover)), "evaluated_utc": now_utc(),
           "governance": "the registered STACK_FWD_v1 evaluation governs the primary verdict; if it differs from this recomputation or uses another set, S1 is DESCRIPTIVE_ONLY",
           "dependencies_sha256": {d: sha((ROOT / d).read_bytes()) for d in DEPENDENCIES}}
    (SEC / "evaluation.json").write_text(json.dumps(res, indent=1, default=float))
    return res


# ---------------------------------------------------------------------------------------------------------------------------------- historical
def historical() -> dict:
    """exposed history only (POST_HOC): reproduction, liquidity-definition equivalence, origin-level series and planning power."""
    import pandas as pd
    import realize_20261209 as RZ
    from app.forecast import inference as INF
    from scipy.stats import spearmanr
    m, _ = RZ.load_frame()
    a1 = pd.read_csv(RES / "agg-all-signals-a1" / "rows.csv.gz", usecols=["origin", "a"]).rename(columns={"a": "a_frozen"})
    d = np.load(RES / "agg-all-signals-a1" / "features.npz", allow_pickle=True)
    nm = list(d["names"])
    a1["ltv_A1"] = d["X"][:, nm.index("log_traded_value")]
    a1["mom_A1"] = d["X"][:, nm.index("mom12_1")]
    m = m.merge(a1, on=["origin", "a_frozen"], how="left", validate="many_to_one")
    G = RZ.by_origin(m)
    inc = json.loads((RZ.REZ / "increment.json").read_text())
    s_hist, s_live, s_ic, eq_liq, eq_mom, const_ctrl = [], [], [], [], [], 0
    for _, g in G:
        A = g[g.in_A.to_numpy() & np.isfinite(g.STACK_A.to_numpy())]
        F, Y, M = A.STACK_A.to_numpy(), A.y.to_numpy(), A.MOM12_1_A.to_numpy()
        ok = np.isfinite(F) & np.isfinite(Y) & np.isfinite(M) & np.isfinite(A.liquidity_pct_in_roster.to_numpy())
        if ok.sum() < 40:
            continue
        for v in (M[ok], A.liquidity_pct_in_roster.to_numpy()[ok]):
            const_ctrl += int(np.nanstd(v) == 0)
        s_hist.append(origin_statistic(F, Y, M, A.liquidity_pct_in_roster.to_numpy()))
        s_live.append(origin_statistic(F, Y, A.mom_A1.to_numpy(), A.ltv_A1.to_numpy()))
        okl = ok & np.isfinite(A.ltv_A1.to_numpy())
        eq_liq.append(float(spearmanr(A.liquidity_pct_in_roster.to_numpy()[okl], A.ltv_A1.to_numpy()[okl]).correlation))
        eq_mom.append(float(np.nanmax(np.abs(A.mom_A1.to_numpy()[ok] - M[ok]))))
        s_ic.append(float(spearmanr(F[np.isfinite(F) & np.isfinite(Y)], Y[np.isfinite(F) & np.isfinite(Y)]).correlation))
    s_hist, s_live, s_ic = np.array(s_hist), np.array(s_live), np.array(s_ic)
    assert const_ctrl == 0, "a constant control occurred historically"
    ref = inc["partial_ic_given_momentum_liquidity"]["A:STACK"]["mean"]
    out = {"grade": "POST_HOC on 407 exposed origins (the motivating evidence; never a prospective result)",
           "reproduction": {"increment_json_A_STACK": ref, "this_module_historical_liquidity": float(np.nanmean(s_hist)),
                            "abs_diff": abs(float(np.nanmean(s_hist)) - ref), "origins": int(np.isfinite(s_hist).sum())},
           "live_definition": {"mean": float(np.nanmean(s_live)), "max_abs_origin_diff_vs_historical": float(np.nanmax(np.abs(s_live - s_hist))),
                               "liquidity_rank_spearman_min_over_origins": float(np.min(eq_liq)), "momentum_max_abs_diff": float(np.max(eq_mom))},
           "historical_series": {"partial_ic": aggregate(s_live), "plain_ic_stack": aggregate(s_ic),
                                 "corr_partial_vs_plain_ic_by_origin": float(np.corrcoef(s_live, s_ic)[0, 1]),
                                 "lag1_autocorrelation_partial": float(np.corrcoef(s_live[1:], s_live[:-1])[0, 1])}}
    assert out["reproduction"]["abs_diff"] < 1e-9, "the frozen statistic does not reproduce increment.json"
    # planning power (block-bootstrap of the historical paired series, recentred to hypothesised true means; n prospective origins drawn as moving blocks)
    rng = np.random.default_rng(SEED)
    T = len(s_live)
    P = np.c_[s_ic - s_ic.mean(), s_live - s_live.mean()]
    sd_ratio = {}
    pw = {}
    for n in (156, 130, 104):
        for L in (13, 26, 52):
            se_b = []
            for _ in range(400):
                idx = np.concatenate([np.arange(s, s + L) for s in rng.integers(0, T - L + 1, size=int(np.ceil(n / L)))])[:n]
                se_b.append(P[idx, 1].mean())
            sd_ratio[f"n{n}_L{L}"] = float(np.std(se_b))
    for n in (156, 130, 104):
        se = sd_ratio[f"n{n}_L26"]
        from scipy.stats import norm
        for mu in (0.01, 0.02, 0.03, 0.04, 0.054):
            for a in (0.025, 0.05):
                pw[f"n{n}_mu{mu}_a{a}_vs_zero"] = float(norm.sf(norm.isf(a) - mu / se))
            pw[f"n{n}_mu{mu}_lower95_above_{MATERIAL}"] = float(norm.sf(norm.isf(0.025) - (mu - MATERIAL) / se))
    # joint power with the gate (primary must claim first): simulate the paired series at the hypothesised means through the frozen decision
    def test(x):                                             # the frozen test, exactly (CS_PARAMS), except a fresh bootstrap seed per replication
        pr = INF.conservative_stack(x, **{**CS_PARAMS, "seed": int(rng.integers(1 << 30))})
        return pr["p_max"] < ALPHA and x.mean() > 0

    def draw():
        return np.concatenate([np.arange(s, s + BLOCK) for s in rng.integers(0, T - BLOCK + 1, size=int(np.ceil(NEEDED / BLOCK)))])[:NEEDED]
    R = 1000
    alone, prim_alone, joint = {}, {}, {}
    for mu in (0.0, 0.02, 0.03, 0.04, 0.054):
        alone[f"partial{mu}"] = float(np.mean([test(P[draw(), 1] + mu) for _ in range(R)]))
    for mu in (0.03, 0.04, 0.05):
        prim_alone[f"ic{mu}"] = float(np.mean([test(P[draw(), 0] + mu) for _ in range(R)]))
    for mu_ic, mu_p in ((0.05, 0.054), (0.05, 0.03), (0.03, 0.03), (0.04, 0.04)):
        hp, hb = 0, 0
        for _ in range(R):
            idx = draw()
            if test(P[idx, 0] + mu_ic):
                hp += 1
                hb += int(test(P[idx, 1] + mu_p))
        joint[f"ic{mu_ic}_partial{mu_p}"] = {"primary_claims": hp / R, "both_claim": hb / R}
    mc = float(np.sqrt(0.25 / R))
    out["power"] = {"method": "the historical per-origin series (live definition), centred, resampled as moving blocks of 26 to 156 prospective origins; the "
                              "frozen test (conservative_stack, CS_PARAMS) applied to each replication at hypothesised true means",
                    "replications": R, "monte_carlo_se_at_most": mc,
                    "BINDING_s1_alone_actual_test_power": alone, "BINDING_gatekept_joint_power": joint,
                    "primary_alone_actual_test_power_for_information": prim_alone,
                    "primary_note": "the simulated power of the REGISTERED primary test at a true IC of 0.05 is below the registration's stated 0.61 (a normal "
                                    "approximation); reported for information only: nothing in the primary is changed or re-benchmarked",
                    "se_by_n_and_block": sd_ratio, "normal_approximation_upper_bound": pw,
                    "caveats": ["the normal-approximation table is an upper bound: the frozen test is the MAXIMUM of four one-sided p-values (block-t on ~6 blocks)",
                                "the 0.054 is an exposed, design-selected estimate (no shrinkage): the true value is more likely below it",
                                "dependence is taken from 407 overlapping historical origins; 156 prospective origins hold about 6 blocks of 26",
                                "missing sidecars or comparators reduce n (normal rows at n = 130 and 104)",
                                "the variance of a prospective series may differ from the historical one",
                                "the historical label is A1's construction; the prospective target is the RANGE_IV_v1 scorer (independent payoff oracle: 928 agree, "
                                "21 disagree of 1,249 compared, 8 Dec 2026), so the 0.054 is not on exactly the same target",
                                "the gate makes S1's chance of a claim no larger than the primary's"]}
    SEC.mkdir(parents=True, exist_ok=True)
    out["code_sha256"] = sha(Path(__file__).read_bytes())
    out["written_utc"] = now_utc()
    (SEC / "historical.json").write_text(json.dumps(out, indent=1, default=float))
    np.savez_compressed(SEC / "historical_series.npz", partial_ic=s_live, partial_ic_hist_liq=s_hist, ic=s_ic)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    out = {"historical": historical, "note": write_note, "note-draft": lambda: write_note(draft=True), "capture": capture, "status": status, "evaluate": evaluate}[cmd]()
    print(json.dumps(out, default=float) if cmd == "capture" else json.dumps(out, indent=1, default=float)[:12000])    # capture: one full line for weekly_emits
