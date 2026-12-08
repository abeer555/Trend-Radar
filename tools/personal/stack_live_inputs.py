#!/usr/bin/env python3
"""Live inputs of the A1-design STACK studies (STACK_FWD v1 amendment 2, STACK_FWD v2 amendment 1; breadth incident, 8 Dec 2026).

  set_live_breadth   the as-of liquid-250 breadth for the live origin, computed with the benchmark's registered definition and written into the build
  gate               the model-input qualification gate (model_input_gate.qualify) on the actual live matrix, design and frozen model
  write_receipt      append the gate receipt to the study's own sidecar (<study>/input-gate-receipts.ndjson); the registered journal format is unchanged

A1's stage_features takes asof_breadth from the frozen issuance table (TR_LIQUID250_ISSUANCE_V1), which ends at its last frozen origin (2026-10-19); for a
live origin the value was None -> NaN, and A1's design turned a missing context into 0. The A1 code is unchanged; the live value is set after it runs."""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
A1DIR = RES / "agg-all-signals-a1"


# ==== BREADTH SECTION (hash-recorded in STACK_FWD v1 amendment 2 and STACK_FWD v2 amendment 1; emit refuses if it changes) ====================
def live_breadth(c: dict, i: int) -> dict:
    """the registered definition (liquid250_benchmark_20261125.stage_freeze): members = pitroster.roster_at(V, i, liquid_top=250, min_observed=120) over
    every exchange identity; breadth = pitroster.peer_breadth over the identity-indexed archive-panel mom63 (share > 0 among finite). None -> unknown."""
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    row_of, bp = c["row_of"], c["bp"]
    mom = np.full((len(c["info"]), len(bp.dates)), np.nan)
    ok = row_of >= 0
    mom[ok] = c["bf"]["X"]["mom63"][row_of[ok]]
    ros = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
    v = PR.peer_breadth(mom, ros)
    return {"value": v, "members": int(len(ros["members"])), "definition": "TR_LIQUID250_ISSUANCE_V1 asof_breadth_mom63 (pitroster.roster_at + peer_breadth)"}


def set_live_breadth(work: Path, live_origin: str, value) -> int:
    """write the live breadth into the build's features.npz for the live origin's rows only; frozen-origin rows are never touched. Missing stays NaN
    (the gate then refuses): it is never replaced by a number."""
    d = np.load(work / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(work / "rows.csv.gz", usecols=["origin"])
    live = (meta["origin"].astype(str) == live_origin).to_numpy()
    X[live, names.index("asof_breadth")] = np.nan if value is None else float(value)
    np.savez_compressed(work / "features.npz", X=X, names=np.array(names))
    return int(live.sum())
# ==== END BREADTH SECTION ======================================================================================================================


def breadth_section_sha256() -> str:
    src = Path(__file__).read_text()
    a = src.index("# ==== BREADTH SECTION")
    b = src.index("# ==== END BREADTH SECTION")
    return hashlib.sha256(src[a:b].encode()).hexdigest()


def pinned_code() -> dict:
    """files whose behaviour defines a QUALIFIED issue; pinned by the amendments (emit refuses GATE_CHANGED if any differs)."""
    return {"model_input_gate": _sha(ROOT / "tools/personal/model_input_gate.py"), "stack_live_inputs": _sha(Path(__file__)),
            "breadth_reference": _sha(ROOT / "tools/personal/breadth_reference.py")}


def code_check(am: dict) -> str | None:
    """None when the live-breadth section and every pinned file equal what the amendment recorded; else the refusal reason."""
    if breadth_section_sha256() != am["breadth_section_sha256"]:
        return "BREADTH_SECTION_CHANGED: the live-breadth code differs from the code the amendment recorded; nothing issued"
    now, pin = pinned_code(), am.get("code", {}).get("pinned", {})
    bad = sorted(k for k in pin if now.get(k) != pin[k]) + sorted(k for k in now if k not in pin)
    return f"GATE_CHANGED: {', '.join(bad)} differ from the amendment's pinned code; nothing issued (a change needs a new amendment)" if bad else None


def qualified(issue_complete: dict, am: dict | None) -> bool:
    """an ISSUE_COMPLETE counts for the primary evaluation only when its gate QUALIFIED under the amendment's pinned gate code."""
    g = (issue_complete.get("inputs") or {}).get("input_gate") or {}
    return am is not None and g.get("status") == "QUALIFIED" and g.get("gate_code_sha256") == am.get("code", {}).get("pinned", {}).get("model_input_gate")


def flagged_rows(receipt: dict) -> list[int]:
    out = set()
    for w in receipt.get("warnings", []):
        if w.get("check") in ("ROWS_INELIGIBLE_UNDER_TRAINING_RULE", "ROWS_OUTSIDE_TRAINING_SUPPORT"):
            out.update(int(k) for k in (w.get("detail") or {}))
    return sorted(out)


def classification_note(out_dir: Path, am: dict) -> dict:
    """the hash-chained NOTE appended to the study's journal when its amendment is recorded: classifies every earlier issue; changes no record."""
    jp = out_dir / "predictions.ndjson"
    bodies = [json.loads(l)["body"] for l in jp.read_text().splitlines() if l.strip()] if jp.exists() else []
    cls = {}
    for b in bodies:
        if b.get("kind") == "ISSUE_COMPLETE":
            cls[b["origin"]] = f"{b.get('grade')}_DEFECTIVE_INPUT (complete issue before the amendment: breadth missing -> design 0)"
        elif b.get("kind") == "FORECAST" and b["origin"] not in cls:
            cls[b["origin"]] = f"{b.get('grade')}_DEFECTIVE_INPUT (no ISSUE_COMPLETE; never counted or scored under amendment 1 rules)"
    return {"kind": "AMENDMENT_NOTE", "amendment_sha256": am["sha256"], "amendment": am["amendment"], "recorded_utc": am["recorded_utc"],
            "classification": dict(sorted(cls.items())), "primary_population": "corrected epoch only (see the amendment's change_counting)",
            "records_changed": 0}


def reference_breadth(c: dict, i: int) -> dict:
    import breadth_reference as BR
    return BR.breadth(c["V"], BR.identity_close(c["bp"].close, c["row_of"]), i)


def _newest_ann() -> str | None:
    p = RES / "nse-announcements" / "index.sqlite"
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        return con.execute("select max(event_date) from ann").fetchone()[0]
    finally:
        con.close()


def _newest_insider() -> str | None:
    newest = None
    for f in (RES / "news" / "nse-pit").glob("*.json.gz"):
        try:
            items = json.loads(gzip.decompress(f.read_bytes()))
        except Exception:   # noqa: BLE001
            continue
        for r in items:
            try:
                t = dt.datetime.strptime(str(r.get("date", "")).strip(), "%d-%b-%Y %H:%M").date().isoformat()
            except ValueError:
                continue
            newest = t if newest is None or t > newest else newest
    return newest


def sources_manifest(c: dict, origin: str, families: dict) -> dict:
    """newest dated item of every source the build reads, with the study's policy: required sources must be fresh (hard), the others are recorded."""
    import liquid250_benchmark_20261125 as L  # noqa: F401
    bp = c["bp"]
    bench = np.asarray(c["p"].bench, float)
    fin = np.where(np.isfinite(bench))[0]
    mto = sorted(f.name[:10] for f in (RES / "nse-mto").glob("2*.dat.gz"))
    dl = list(bp.dates)
    prev = dl[dl.index(origin) - 1] if origin in dl else None
    recs = json.loads(gzip.decompress((RES / "earnings" / "records.json.gz").read_bytes()))
    e_new = max((str(r.get("publish", ""))[:10] for r in recs if r.get("publish")), default=None)
    orders = json.loads((RES / "order-feasibility-20261125" / "feasibility.json").read_text())["events_all"]
    o_new = max((e["first_avail"][:10] for e in orders), default=None)
    m = {"bench_last_finite": c["p"].dates[int(fin[-1])] if len(fin) else None,
         "panel_last_session": dl[-1],
         "exchange_file": {"newest": origin if (RES / "nse-bhavcopy" / f"{origin}.zip").exists() else None, "required": True, "max_age_days": 0},
         "delivery_mto": {"newest": max([d for d in mto if prev is not None and d <= origin], default=None), "required": "DELIVERY" in families, "max_age_days": 4,
                          "note": "features use the session before the origin (lagged one session)"},
         "announcements": {"newest": _newest_ann(), "required": "ANNOUNCEMENTS" in families, "max_age_days": 4},
         "earnings_filings": {"newest": e_new, "required": False, "max_age_days": 60, "note": "quarterly filings arrive in seasons"}}
    if "INSIDER" in families:
        m["insider_feed"] = {"newest": _newest_insider(), "required": False, "max_age_days": 30,
                             "note": "KNOWN_REGISTERED_LIMITATION: the exchange feed returns nothing after ~1 May 2026 (STACK_FWD v2 reason); A1 counts unknown as zero"}
    if "ORDERS" in families:
        m["orders_events"] = {"newest": o_new, "required": False, "max_age_days": 30,
                              "note": "A1's ORDERS source is a fixed research file (order-feasibility-20261125, last event 2026-11-02); later origins read as no event"}
    return m


def frozen_reference(work: Path) -> dict:
    d = np.load(A1DIR / "features.npz", allow_pickle=True)
    rows = pd.read_csv(A1DIR / "rows.csv.gz", usecols=["origin", "a"])
    keys = rows.reset_index().rename(columns={"index": "row"})[["origin", "a", "row"]]
    mp = pd.read_csv(work / "identity_map.csv.gz") if (work / "identity_map.csv.gz").exists() else None
    fam = json.loads((A1DIR / "families.json").read_text())
    return {"X": d["X"], "names": list(d["names"]), "keys": keys, "map": mp, "families": {g: fam[g] for g in ("PRICE", "VOL", "SECTOR", "DELIVERY", "CONTEXT", "EARNINGS", "ANNOUNCEMENTS", "INSIDER", "ORDERS") if g in fam}}


def expected_schema(excluded: tuple = ()) -> tuple[list, dict]:
    d = np.load(A1DIR / "features.npz", allow_pickle=True)
    fam = json.loads((A1DIR / "families.json").read_text())
    for g in excluded:
        fam.pop(g, None)
    return list(d["names"]), fam


def gate(*, study: str, work: Path, c: dict, origin: str, i: int, members: int, Z: np.ndarray, meta: pd.DataFrame, mdl: dict, blob: bytes, h: str,
         excluded: tuple = (), amendment_sha256: str | None = None) -> dict:
    import agg_all_signals_a1 as A
    import model_input_gate as G
    d = np.load(work / "features.npz", allow_pickle=True)
    X, names = d["X"], list(d["names"])
    fam = json.loads((work / "families.json").read_text())
    exp_names, exp_fam = expected_schema(excluded)
    ref = reference_breadth(c, i)
    r = G.qualify(study=study, X=X, names=names, meta=meta, families=fam, live_origin=origin, live_i=i, expected_members=members, expected_names=exp_names,
                  expected_families=exp_fam, breadth_reference=ref, Z=Z, model=mdl, model_blob=blob, model_sha256=h, frozen=frozen_reference(work),
                  sources=sources_manifest(c, origin, fam))
    # model disagreement: live within-origin Spearman of the two members vs the last 52 frozen origins (warning only)
    from scipy.stats import spearmanr
    org = meta["origin"].astype(str).to_numpy()
    live = org == origin
    hist, w = [], None
    if live.any() and r["status"] == "QUALIFIED":                  # only a model that accepted the design is evaluated
        for o in sorted({x for x in org if x < origin})[-52:]:
            m_ = org == o
            hist.append(float(spearmanr(A.rpred(mdl["ridge"], Z[m_]), mdl["gbt"].predict(Z[m_]))[0]))
        w = G.model_disagreement(A.rpred(mdl["ridge"], Z[live]), mdl["gbt"].predict(Z[live]), hist)
        # prediction level: the live cross-sectional mean and SD of the STACK score vs every frozen origin's (Reviewer A, 8 Dec 2026: the defective
        # 2026-12-04 issue had mean +5.98 pp, above the frozen 99th percentile 5.75); warning only
        hm = ~live & np.isin(org, sorted({x for x in org if x < origin}))
        sh = 0.5 * (A.rpred(mdl["ridge"], Z[hm]) + mdl["gbt"].predict(Z[hm]))
        st = pd.DataFrame({"o": org[hm], "s": sh}).groupby("o")["s"].agg(["mean", "std"])
        sl = 0.5 * (A.rpred(mdl["ridge"], Z[live]) + mdl["gbt"].predict(Z[live]))
        lv = {"mean": float(sl.mean()), "std": float(sl.std(ddof=1))}
        band = {k: [float(st[k].quantile(0.01)), float(st[k].quantile(0.99))] for k in ("mean", "std")}
        r["info"]["prediction_level"] = {"live": lv, "frozen_p01_p99": band, "origins": int(len(st))}
        out_ = [k for k in ("mean", "std") if not band[k][0] <= lv[k] <= band[k][1]]
        if out_:
            r["warnings"].append({"check": "PREDICTION_LEVEL_UNUSUAL", "statistics": out_, "live": lv, "frozen_p01_p99": band})
    if w:
        r["warnings"].append(w)
    r["info"]["ridge_gbt_spearman_reference"] = {"min": min(hist) if hist else None, "median": float(np.median(hist)) if hist else None}
    inel = ineligible_live_rows(c, i, meta.loc[live, "a"].astype(int).tolist())
    if inel:
        r["warnings"].append({"check": "ROWS_INELIGIBLE_UNDER_TRAINING_RULE", "rows": len(inel), "detail": inel,
                              "reason": "the registered live roster admits members that the historical issuance (roster AND panelfeat eligibility) excluded: "
                                        "fewer than 250 of 253 bars, traded value below Rs 1 crore, or a daily move above 35% in the window (a suspected "
                                        "unadjusted corporate action that distorts momentum features)"})
    r["breadth_section_sha256"] = breadth_section_sha256()
    r["gate_code_sha256"] = hashlib.sha256((ROOT / "tools/personal/model_input_gate.py").read_bytes()).hexdigest()
    r["checked_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    r["amendment_sha256"] = amendment_sha256
    r["receipt_sha256"] = G.canon({k: v for k, v in r.items() if k not in ("info", "receipt_sha256")})
    return r


def ineligible_live_rows(c: dict, i: int, live_a: list[int]) -> dict:
    """live rows that fail panelfeat's historical eligibility at the origin, with the reason (bars, value, the largest daily move and its session)."""
    from app.forecast import panelfeat as PF
    bp, row_of, el = c["bp"], c["row_of"], c["bf"]["eligible"]
    dates = list(bp.dates)
    out = {}
    for a in live_a:
        k = int(row_of[a])
        if k < 0 or bool(el[k, i]):
            continue
        C = bp.close[k, max(0, i - PF.LOOKBACK + 1): i + 1]
        with np.errstate(all="ignore"):
            r = C[1:] / C[:-1] - 1
        j = int(np.nanargmax(np.abs(r))) if np.isfinite(r).any() else None
        why = []
        if np.isfinite(C).sum() < PF.LOOKBACK - 3:
            why.append(f"bars {int(np.isfinite(C).sum())} < {PF.LOOKBACK - 3}")
        if j is not None and abs(r[j]) > PF.BREAK:
            why.append(f"daily move {r[j]:+.3f} on {dates[max(0, i - PF.LOOKBACK + 1) + j + 1]}")
        out[str(a)] = {"symbol": c["info"][a]["symbols"][-1], "reasons": why or ["a feature not finite or traded value below the minimum"]}
    return out


def write_receipt(out: Path, receipt: dict) -> str:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "input-gate-receipts.ndjson", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, sort_keys=True, default=str) + "\n")
    return receipt["receipt_sha256"]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def amendment_text(*, study: str, parent_sha256: str, journal: str, code_file: Path, evaluation_not_before: str) -> dict:
    """the one amendment policy for STACK_FWD_v1 (amendment 2) and STACK_FWD_v2 (amendment 1); the state of the study's journal is read (counts only)."""
    jp = RES / journal / "predictions.ndjson"
    bodies = [json.loads(l)["body"] for l in jp.read_text().splitlines() if l.strip()] if jp.exists() else []
    comp = [b for b in bodies if b.get("kind") == "ISSUE_COMPLETE"]
    pro = sorted({b["origin"] for b in comp if b.get("grade") == "PROSPECTIVE"})
    other = sorted({(b["origin"], b.get("grade")) for b in bodies if b.get("kind") == "FORECAST" and b["origin"] not in pro})
    op = RES / journal / "outcomes.ndjson"
    n_out = sum(1 for l in op.read_text().splitlines() if l.strip()) if op.exists() else 0
    inc = RES / "breadth-incident-20261208"
    num = "2" if study.endswith("v1") else "1"
    return {
        "schema": "TR_PREREGISTRATION_AMENDMENT", "candidate_version": study, "amendment": int(num), "parent_sha256": parent_sha256,
        "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "authorisation": "owner directive of 8 Dec 2026 (research-to-production equivalence), Part I section 2 item 1 and Part II section 5: the minimal "
                         "hash-linked amendment correcting the confirmed live-breadth implementation defect",
        "state_at_amendment": {"prospective_complete_origins": pro, "other_forecast_origins": [list(x) for x in other], "outcomes_recorded": n_out,
                               "outcomes_inspected": "none; no outcome of an affected origin has matured (2026-12-04 exits on or after 2027-01-04)"},
        "defect": "A1's stage_features takes the CONTEXT feature asof_breadth from the frozen liquid-250 issuance table (TR_LIQUID250_ISSUANCE_V1), whose last "
                  "origin is 2026-10-19; for every later (live) origin the lookup returned None -> NaN, and A1's design() maps a missing context value to 0. "
                  "Training rows always carried the computed value (0.040-0.956, mean 0.572), so the issued live rankings ran with a value outside the "
                  "training support. The ridge member is unaffected in rank (the context enters additively); the GBT member routes every live row through "
                  "the lowest-breadth branches.",
        "evidence": {"sensitivity": {"file": "research/breadth-incident-20261208/sensitivity.json", "sha256": _sha(inc / "sensitivity.json") if (inc / "sensitivity.json").exists() else None},
                     "parity": {"file": "research/breadth-incident-20261208/parity.json", "sha256": _sha(inc / "parity.json") if (inc / "parity.json").exists() else None},
                     "unheld_sessions": {"file": "research/breadth-incident-20261208/unheld_sessions.json", "sha256": _sha(inc / "unheld_sessions.json") if (inc / "unheld_sessions.json").exists() else None,
                                         "reading": "19 exchange sessions (special/weekend sessions, e.g. 2026-02-01 and the 2026-11-08 Muhurat) are not held as files; the "
                                                    "archive panel's PREVCLOSE chain omits their returns in training and live alike (the registered CLOCKFIX known "
                                                    "deviation); not a train/serve difference and not changed here"},
                     "incident": {"file": "research/breadth-incident-20261208/incident.json", "sha256": _sha(inc / "incident.json") if (inc / "incident.json").exists() else None},
                     "gate_replay": {"file": "research/breadth-incident-20261208/gate_replay.json", "sha256": _sha(inc / "gate_replay.json") if (inc / "gate_replay.json").exists() else None},
                     "summary": "independent breadth reference (breadth_reference.py, no pitroster/panelfeat import) equals the frozen table at 773/773 origins (max "
                                "difference 0) and the production function at every live session 2026-10-21..2026-12-04; the issued 2026-12-04 records are "
                                "reproduced exactly (max difference 0.0) from the preserved emit builds with breadth NaN -> 0; with the as-of value 0.5021 "
                                "the issued ranking's Spearman is -0.059 (v1) / -0.011 (v2), top-20 overlap 0 / 1 of 20"},
        "parts": {"A": "change_inputs (the live breadth)", "B": "change_gate (the model-input gate)", "C": "change_counting (corrected epoch)",
                  "D": "sensitivities (S1, S2)",
                  "authority": "A: directive Part I s2 item 1 / Part II s5; B: Part I s2 item 4 and Part III s10 ('every live forecasting model must validate its "
                               "required inputs before inference and before publication'); C and D: Part I s2 item 2 and Part II s6 (pre-outcome incident "
                               "classification and scientific-continuity treatment)"},
        "change_inputs": "for the live origin, asof_breadth is computed with the registered definition (pitroster.roster_at over every exchange identity, "
                         "liquid_top 250, min_observed 120; pitroster.peer_breadth over the identity-indexed archive-panel mom63; share > 0 among finite) and "
                         "written into the live rows of the build after A1's unchanged stage_features; frozen-origin rows are never touched; a value that "
                         "cannot be computed stays missing and the issue is refused (it is never replaced by a number or clipped)",
        "change_gate": "before any record is written, the model-input gate (tools/personal/model_input_gate.py via stack_live_inputs.gate) checks the actual "
                       "live matrix, design and frozen model. HARD failures (refuse the issue, write nothing to the journal, append a receipt to "
                       "input-gate-receipts.ndjson): feature/family schema, live population, live session, rows after the origin, stale benchmark, a "
                       "missing or non-shared context input, breadth differing from the independent reference, values "
                       "outside their validity domain, gross unit/column errors, a PRICE/VOL feature missing on more than 5% of live rows (fewer rows: the warning ROWS_OUTSIDE_TRAINING_SUPPORT), historical parity of CONTEXT and PRICE/VOL against the frozen A1 "
                       "matrix, required sources stale or future-dated, non-finite design, rank/indicator ranges, missing-value substitution in the "
                       "design, model bytes and input dimension. WARNINGS (recorded in the receipt and ISSUE_COMPLETE, never alter a score; no "
                       "abstention rule is added): context outside the training support, coverage or distribution shifts, stale optional sources "
                       "(INSIDER feed for v1, the fixed ORDERS research file), unusual ridge/GBT disagreement. A refused origin is a missed origin: "
                       "not counted, never backdated, like any other refused input. QUALIFIED means 'passed the hard input checks, warnings listed'; it "
                       "is not a claim that every input is valid (v1 still reads the dead INSIDER feed and both read the fixed ORDERS file). The gate code "
                       "and its thresholds are pinned (code.pinned): emit refuses GATE_CHANGED if any pinned file differs, and status counts an issue only "
                       "when its receipt carries the pinned gate hash; any change needs a new amendment",
        "change_counting": "the primary evaluation population is the CORRECTED EPOCH: an origin counts only with a PROSPECTIVE complete issue whose "
                           "ISSUE_COMPLETE records input_gate status QUALIFIED with the pinned gate_code_sha256. This is decided before any affected outcome has matured and does not "
                           "depend on outcomes. The corrected epoch is not the original untouched study: the original implementation produced one "
                           "counted origin (2026-12-04) under a different input mechanism",
        "treatment_of_earlier_records": {
            "2026-12-04": "kept unchanged, grade PROSPECTIVE as issued; classified PROSPECTIVE_DEFECTIVE_INPUT by a hash-chained AMENDMENT_NOTE "
                          "appended to the journal when this amendment is recorded (no record is changed); not in the primary population; scored by the "
                          "unchanged scorer like every complete issue; reported once, at the evaluation, as sensitivity S1",
            "2026-11-20": "v1 only: LATE pipeline test, never counted, never scored (amendment 1); also built with breadth NaN -> 0",
            "never_pooled_as_one_mechanism": "pre- and post-amendment records are never pooled as if their inputs were identical",
            "diagnostic_counterfactual": "the corrected 2026-12-04 reconstruction (breadth-incident-20261208/incident.json) is a diagnostic, never a "
                                         "replacement forecast; it is not written to the journal"},
        "sensitivities": {
            "statistic": "as the registered primary: mean over origins of the within-origin Spearman correlation between stack_pp and the realised target "
                         "over that origin's scored (resolved) rows; reported with the registered conservative stack interval; descriptive, no test, no claim",
            "S1": "the corrected-epoch origins PLUS 2026-12-04 as issued (all of its scored rows; no row dropped)",
            "S2": "the corrected-epoch origins, each without the rows its own gate receipt flags (ROWS_INELIGIBLE_UNDER_TRAINING_RULE and "
                  "ROWS_OUTSIDE_TRAINING_SUPPORT); the flagged issuer ids are copied into ISSUE_COMPLETE.inputs.input_gate.flagged_rows, so the list is "
                  "in the hash chain"},
        "rows_flagged_by_the_gate": "rows the gate lists as ROWS_INELIGIBLE_UNDER_TRAINING_RULE (e.g. on 2026-12-04: 9 of 239: five with a split or bonus inside "
                                    "the 253-session window confirmed by the exchange Bc lists (HDFCAMC, LICI, CUPID, CAMS, TDPOWERSYS), one daily move of -36% "
                                    "with no corporate-action record (POLICYBZR, unconfirmed), three listings younger than 252 sessions) or ROWS_OUTSIDE_TRAINING_SUPPORT "
                                    "are issued and scored as registered (the roster rule is unchanged); the evaluation adds one pre-specified descriptive "
                                    "sensitivity S2. Whether "
                                    "the live roster should require the historical eligibility rule is an owner decision (a method change, not part of this amendment)",
        "effective_boundary": "the first issue written after recorded_utc; the next eligible origin is Friday 2026-12-11",
        "evaluation": f"unchanged rule; 156 counted origins are now counted from the corrected epoch, so with no missed week the 156th counted origin "
                      f"is 2029-11-30 (one week later than with 2026-12-04 counted) and the evaluation follows its maturity (about early January 2030); "
                      f"the registered floor ({evaluation_not_before}) is unchanged and no longer binding",
        "power_and_multiplicity": "power at 156 corrected origins is unchanged (about 0.61 at a true IC 0.05, 0.27 at 0.03); one primary test per study as "
                                  "registered; the 2026-12-04 sensitivity is descriptive and carries no test",
        "comparability": "STACK_FWD_v1 and STACK_FWD_v2 receive the identical correction, gate and counting rule; v2-vs-v1 descriptive comparisons use common "
                         "counted origins only; the cohorts stay separate and are never pooled",
        "why_amendment_not_new_registration": "the registrations name the A1 53-feature design 'unchanged code, output redirected', and that code cannot "
                                              "supply asof_breadth after the frozen table's last origin (2026-10-19): a gap in the registered method's live "
                                              "implementation, not a different method. Every training row carried the computed value and the frozen models "
                                              "are unaffected; the amendment supplies the feature by its own registered definition",
        "unchanged": "score definition, features and their code (A1 stage_features/design), models and their bytes (reused), refit cadence (its counter keeps "
                     "the amendment-1 definition: every 13 PROSPECTIVE complete issues, 2026-12-04 included; it does not define the primary population), roster, origin and grade rules, target and scorer, decision rule",
        "known_limitations_not_changed": ["v1: INSIDER family reads zero after the feed ended (~1 May 2026), as registered (v2 removes it)",
                                          "v1/v2: the ORDERS family reads a fixed research file whose last event is 2026-11-02; later origins read 'no event' "
                                          "(recorded as a gate warning; not corrected here)",
                                          "v1/v2: refits only ever see the frozen benchmark grid (last origin 2026-10-19); newer matured origins are not added "
                                          "(recorded; not changed here)"],
        "code": {"breadth_section_sha256": breadth_section_sha256(), "emit_file": {"path": f"tools/personal/{code_file.name}", "sha256": _sha(code_file)},
                 "stack_live_inputs": _sha(Path(__file__)), "model_input_gate": _sha(ROOT / "tools/personal/model_input_gate.py"),
                 "breadth_reference": _sha(ROOT / "tools/personal/breadth_reference.py"), "agg_all_signals_a1": _sha(ROOT / "tools/personal/agg_all_signals_a1.py"),
                 "liquid250_benchmark_20261125": _sha(ROOT / "tools/personal/liquid250_benchmark_20261125.py"), "pitroster": _sha(ROOT / "backend/app/forecast/pitroster.py"),
                 "pinned": pinned_code(),
                 "enforced_at_emit": "breadth_section_sha256 and every file in 'pinned' (emit refuses BREADTH_SECTION_CHANGED / GATE_CHANGED); the emit file's "
                                     "hash is recorded in every ISSUE_COMPLETE; the other hashes are provenance"},
        "breadth_section_sha256": breadth_section_sha256(),
        "outcome_access": "no outcome, label or realised return after 2026-10-19 and no sealed record was read to make or check this amendment (held "
                          "exchange files after 2026-12-04 exist, e.g. 2026-12-07, but no return was computed from them)"}
