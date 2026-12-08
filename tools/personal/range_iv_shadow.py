#!/usr/bin/env python3
"""RANGE_IV_v1 prospective research shadow (docs/forecasting/preregistration-range-iv-v1.json). A separate research version beside DIST_RISK_v1: it
never reads or writes the DIST_RISK_v1 journal, its contract or its confirmation records.

  emit [--session YYYY-MM-DD]   fetch any missing NSE CM / F&O / PR files up to the session (ADR-FC-01 option c conduct), then write one forecast record
                                per eligible F&O stock: the implied-volatility range and the EWMA comparator, with planned entry/exit and a grade
  score                         append outcomes for records whose 20th regular session has a CM file (exchange open/close, share multiplier from Bc)
  status                        counts only (no loss, coverage or outcome value is printed before the registered evaluation)"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import sys
import time
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
OUT = RES / "range-iv-shadow"
REG = ROOT / "docs/forecasting/preregistration-range-iv-v1.json"
IST = ZoneInfo("Asia/Kolkata")
QS = (0.05, 0.25, 0.5, 0.75, 0.95)
CAP, LAM, MIN_OBS = 0.35, 0.94, 60


def registration() -> dict:
    r = json.loads(REG.read_text())
    body = {k: v for k, v in r.items() if k not in ("sha256", "registered_utc")}
    if hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest() != r["sha256"]:
        raise SystemExit("registration hash does not verify")
    return r


def cal():
    from app.forecast import tradingcal as TC
    c = TC.load_default()
    if c is None:
        raise SystemExit("no exchange calendar")
    return c


def ensure_files(upto: dt.date) -> list[str]:
    """fetch missing CM bhavcopy (raw), F&O (raw + derived) and PR (Bc) files for regular sessions after the newest held CM file, up to `upto`."""
    import bhavcopy_backfill as BB
    import nse_fo_pr_backfill as FB
    c = cal()
    held = sorted(f.stem for f in (RES / "nse-bhavcopy").glob("2*.zip"))
    d = dt.date.fromisoformat(held[-1]) + dt.timedelta(days=1)
    got = []
    while d <= upto:
        if c.regular(d):
            ds = d.isoformat()
            raw = FB.fetch(BB.url_for(d))
            if raw is None:
                d += dt.timedelta(days=1)
                continue
            (RES / "nse-bhavcopy" / f"{ds}.zip").write_bytes(raw)
            time.sleep(FB.DELAY)
            fo = FB.fetch(FB.fo_url(d))
            if fo is not None:
                (FB.RAW / "fo").mkdir(parents=True, exist_ok=True)
                (FB.RAW / "fo" / f"{ds}.zip").write_bytes(fo)
                (FB.FO / f"{ds}.csv.gz").write_bytes(gzip.compress(FB.derive_fo(fo).to_csv(index=False).encode()))
            time.sleep(FB.DELAY)
            pr = FB.fetch(FB.pr_url(d))
            if pr is not None:
                (FB.RAW / "pr").mkdir(parents=True, exist_ok=True)
                (FB.RAW / "pr" / f"{ds}.zip").write_bytes(pr)
                bcb, _ = FB.derive_pr(pr)
                if bcb:
                    (FB.PR / f"{ds}-bc.csv").write_bytes(bcb)
            time.sleep(FB.DELAY)
            got.append(ds)
        d += dt.timedelta(days=1)
    return got


def cm_frame(ds: str) -> pd.DataFrame:
    from app.forecast import bhavpanel as BP
    df = BP.parse_zip((RES / "nse-bhavcopy" / f"{ds}.zip").read_bytes())
    return df[df["series"].isin(["EQ", "BE", "BZ"])].drop_duplicates("symbol", keep="last").set_index("symbol")


def ewma_scale(sessions: list[str]) -> dict:
    """sqrt(20 * EWMA variance) per symbol from exchange close/prevclose log returns over the given CM files (the exchange's own re-basing applies)."""
    state, count = {}, {}
    for ds in sessions:
        f = cm_frame(ds)
        with np.errstate(all="ignore"):
            r = np.clip(np.log(f["close"] / f["prevclose"]), -CAP, CAP)
        for s_, x in r.items():
            if not np.isfinite(x):
                continue
            state[s_] = x * x if s_ not in state else LAM * state[s_] + (1 - LAM) * x * x
            count[s_] = count.get(s_, 0) + 1
    return {s_: math.sqrt(20 * v) for s_, v in state.items() if count[s_] >= MIN_OBS}


RECEIPTS = "issue-receipts.ndjson"


def receipts(out: Path | None = None) -> dict:
    """{origin: receipt} of COMPLETE issues (operational sidecar, 8 Dec 2026: the registered FORECAST record format is unchanged; the receipt proves that
    every eligible record of an origin was written). An origin with FORECAST records and no receipt is PARTIAL."""
    p = (out or OUT) / RECEIPTS
    got = {}
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("status") == "COMPLETE":
                got[r["origin"]] = r
    return got


def _write_receipt(rec: dict) -> None:
    import os
    with open(OUT / RECEIPTS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def emit(session: str | None) -> dict:
    """one issue per origin, under a non-blocking lock; an interrupted issue (records without a receipt) is RESUMED: only the eligible symbols not yet
    written are appended (each record keeps its own written time and grade under the unchanged registered rule), then the receipt is written."""
    import fcntl
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / ".emit.lock", "w") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {"records_written": 0, "reason": "LOCKED: another range_iv_shadow emit is running"}
        return _emit(session)


def eligible_symbols(ds: str) -> list[str]:
    """the eligible population of an origin, recomputed exactly as emit does from the held inputs of that session (no outcome is read)."""
    import opt_a1 as O
    target = dt.date.fromisoformat(ds)
    held = sorted(f.stem for f in (RES / "nse-bhavcopy").glob("2*.zip") if f.stem <= ds)
    s_ew = ewma_scale(held[-320:])
    cm = cm_frame(ds)
    spot = {s_: float(v) for s_, v in cm["close"].items() if v > 0}
    feats = O.day_features(pd.read_csv(RES / "nse-fo" / f"{ds}.csv.gz"), spot, target)
    return sorted(s_ for s_, v in feats.items() if s_ in s_ew and v.get("iv_atm") is not None and np.isfinite(v["iv_atm"]) and v["iv_atm"] > 0)


def reconcile(origin: str) -> dict:
    """a receipt for an origin issued before receipts existed (8 Dec 2026): COMPLETE only if the journal's FORECAST symbols equal the recomputed eligible
    population exactly; marked reconciled_after_the_fact (never presented as written at issuance)."""
    if origin in receipts():
        return {"origin": origin, "receipt": "EXISTS"}
    recs = [json.loads(l)["body"] for l in (OUT / "predictions.ndjson").read_text().splitlines() if l.strip()]
    have = sorted(r["symbol"] for r in recs if r.get("kind") == "FORECAST" and r.get("origin") == origin)
    elig = eligible_symbols(origin)
    ok = have == elig
    _write_receipt({"kind": "ISSUE_RECEIPT", "status": "COMPLETE" if ok else "MISMATCH", "origin": origin, "expected": len(elig), "records_total": len(have),
                    "missing": sorted(set(elig) - set(have))[:50], "unexpected": sorted(set(have) - set(elig))[:50],
                    "symbols_sha256": hashlib.sha256(",".join(elig).encode()).hexdigest(), "registration_sha256": registration()["sha256"],
                    "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "reconciled_after_the_fact": True,
                    "completed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    return {"origin": origin, "receipt": "COMPLETE" if ok else "MISMATCH", "expected": len(elig), "records": len(have)}


def _emit(session: str | None) -> dict:
    import opt_a1 as O
    from app.forecast.hindcast import Ledger
    reg = registration()
    c = cal()
    now = dt.datetime.now(IST)
    target = dt.date.fromisoformat(session) if session else c.last_final_session(now)
    fetched = ensure_files(target)
    ds = target.isoformat()
    if not (RES / "nse-bhavcopy" / f"{ds}.zip").exists() or not (RES / "nse-fo" / f"{ds}.csv.gz").exists():
        return {"origin": ds, "records_written": 0, "reason": "CM or F&O file for the session not yet published", "fetched": fetched}
    OUT.mkdir(parents=True, exist_ok=True)
    led = Ledger(OUT / "predictions.ndjson")
    if ds in receipts():
        return {"origin": ds, "records_written": 0, "reason": "already issued for this origin"}
    have = {json.loads(l)["body"].get("symbol") for l in (OUT / "predictions.ndjson").read_text().splitlines()
            if l.strip() and json.loads(l)["body"].get("origin") == ds and json.loads(l)["body"].get("kind") == "FORECAST"} if (OUT / "predictions.ndjson").exists() else set()
    held = sorted(f.stem for f in (RES / "nse-bhavcopy").glob("2*.zip") if f.stem <= ds)
    s_ew = ewma_scale(held[-320:])
    cm = cm_frame(ds)
    spot = {s_: float(v) for s_, v in cm["close"].items() if v > 0}
    fo = pd.read_csv(RES / "nse-fo" / f"{ds}.csv.gz")
    feats = O.day_features(fo, spot, target)
    win = c.planned_window(target, 20)
    deadline = c.open_after(target)
    counted_origin = c.week_origin(target) == target
    written = dt.datetime.now(dt.timezone.utc)
    grade = ("PROSPECTIVE" if written < deadline.astimezone(dt.timezone.utc) else "LATE") if counted_origin else "PILOT_MIDWEEK"
    zi, ze = reg["forecasts"]["z_frozen_from_history"]["z_iv"], reg["forecasts"]["z_frozen_from_history"]["z_ew"]
    hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in (("cm", RES / "nse-bhavcopy" / f"{ds}.zip"), ("fo_derived", RES / "nse-fo" / f"{ds}.csv.gz"))}
    if have:
        prior = {json.dumps(json.loads(l)["body"].get("inputs_sha256"), sort_keys=True) for l in (OUT / "predictions.ndjson").read_text().splitlines()
                 if l.strip() and json.loads(l)["body"].get("origin") == ds and json.loads(l)["body"].get("kind") == "FORECAST"}
        if prior != {json.dumps(hashes, sort_keys=True)}:
            _write_receipt({"kind": "ISSUE_RECEIPT", "status": "MISMATCH", "origin": ds, "reason": "RESUME_INPUTS_CHANGED", "records_total": len(have),
                            "inputs_now_sha256": hashes, "completed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
            return {"origin": ds, "records_written": 0, "receipt": "MISMATCH",
                    "reason": "RESUME_INPUTS_CHANGED: the interrupted issue was written from different input files; it stays PARTIAL (never completed from mixed vintages)"}
    n = 0
    eligible = sorted(s_ for s_, v in feats.items() if s_ in s_ew and v.get("iv_atm") is not None and np.isfinite(v["iv_atm"]) and v["iv_atm"] > 0)
    for s_, v in sorted(feats.items()):
        iv = v.get("iv_atm")
        if s_ not in s_ew or iv is None or not np.isfinite(iv) or iv <= 0:
            continue
        if s_ in have:
            continue                                                       # resumed issue: already written by the interrupted run
        siv = iv * math.sqrt(20 / 252)
        led.append({"kind": "FORECAST", "candidate": reg["candidate"], "registration_sha256": reg["sha256"], "origin": ds, "symbol": s_,
                    "entry_session": win["entry"].isoformat(), "exit_session": win["exit"].isoformat(), "calendar_basis": win["basis"], "grade": grade,
                    "written_utc": written.isoformat(timespec="seconds"), "deadline_utc": deadline.astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
                    "spot": spot[s_], "iv_atm": float(iv), "s_iv": siv, "s_ew": s_ew[s_],
                    "q_iv": [siv * z for z in zi], "q_ew": [s_ew[s_] * z for z in ze], "inputs_sha256": hashes})
        n += 1
    written_total = len(have) + n
    rstatus = "COMPLETE" if written_total == len(eligible) and set(eligible) >= have else "MISMATCH"
    _write_receipt({"kind": "ISSUE_RECEIPT", "status": rstatus, "origin": ds,
                    "expected": len(eligible), "written_this_run": n, "resumed_from": len(have), "records_total": written_total,
                    "symbols_sha256": hashlib.sha256(",".join(eligible).encode()).hexdigest(), "registration_sha256": reg["sha256"],
                    "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "grade_this_run": grade,
                    "completed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    return {"origin": ds, "records_written": n, "grade": grade, "entry": win["entry"].isoformat(), "exit": win["exit"].isoformat(), "fetched": fetched,
            "receipt": rstatus, **({"resumed_from": len(have)} if have else {})}


# ==== RANGE_IV_v1 SCORER SECTION BEGIN (hashed by scorer_sha256(); recorded in the amendment chain; never edit without a new amendment) ====
MULT = (re.compile(r"FVSPLT\s+FRM\s+RS\.?\s*([\d.]+)\s+TO\s+R[SE]\.?\s*([\d.]+)", re.I), re.compile(r"BONUS\s+(\d+)\s*:\s*(\d+)", re.I))
ENTITLE = re.compile(r"RIGHTS|DEMERGER|ARRANGEMENT|AMALGAMATION|SCHEME", re.I)


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# AMENDMENT 1 (docs/forecasting/preregistration-range-iv-v1-amendment-1.json): a scoring-integrity correction of the implementation of the SAME
# registered target ("share multiplier from the exchange corporate-actions (Bc) records"). share_effect_v1 below is the registered implementation,
# kept verbatim for reproduction; share_effect is the amended RANGE_IV_v1 scorer, and the STACK_FWD v1/v2 and REV_FWD v1 targets name "the RANGE_IV_v1
# scorer", so they inherit it by reference. Unchanged: the window rule entry < ex <= exit, the target, cash dividends excluded, entitlement actions
# (rights, demerger, arrangement, amalgamation, scheme) unresolved, and every forecast. Changed (implementation defects found on the held Bc files):
#   D1 EX_DT layouts: ISO from the 13 Oct 2025 file (and 46 numeric dd-mm-yyyy rows) were silently skipped -> exdate.parse_ex_date.
#   D2 split text: only "FVSPLT FRM RS a TO RS b" was read; "FV SPLT FRM", "FV SPLIT RS.a TO RS.b", "...TO b", "FVSPLTFRMRS5TORS2", "FV SPL 10 TO 2",
#      "FV SPL-RS10TORS5", "FVS RS.5TORE.1" were ignored; "BONUS- 1:2" was not read and a bare ".../BONUS" (no ratio) was not flagged.
#   D3 combined purposes ("BONUS 1:1/FVSPLT ...", "BON1:1/SPLIT ..."): only the split was applied; "BON a:b" was not read.
#   D4 duplicates were keyed on the raw PURPOSE text: one bonus listed as "BONUS 1:1" and "BONUS 1:1/DIV-RS 30" counted twice. Events are now keyed by
#      (ex-date, kind, ratio); two different ratios of the same kind on one ex-date (source disagreement) -> unresolved, never guessed.
#   D5 a share-change text that cannot be read (e.g. "FV SPLT FRM RS 10 TO"), an undated share change with a record date in the window, a share
#      consolidation, a capital reduction, or an unreadable Bc file dated in the window -> unresolved (the registered code silently used 1.0).
#   D6 the Bc files were re-read for every record (about an hour for one weekly origin): parsed once per process (no value change).
# Bonus of non-equity instruments (NCRPS, preference shares, debentures) is a distribution, not a share-count change: multiplier 1, as before.
# AMENDMENT 2 (docs/forecasting/preregistration-range-iv-v1-amendment-2.json; independent payoff review of 8 Dec 2026, two MANDATORY findings):
#   E1 revised ex-dates: every listing of an event was applied; now, per event, the ex-date is the one in the LATEST Bc file dated <= the exit session
#      (listings of one kind within 40 days of each other are one event; different ratios inside one event = disagreement -> unresolved).
#   E2 fail closed: a purpose component is ignored only if it belongs to a known benign class (dividends, interest, meetings, book closures, buybacks,
#      distributions, redemptions, ...); any other component with an ex-date in the window -> unresolved (rights spelled RGHTS/RGTS/RHTS/RIGTS, 'SUB DIV',
#      'STK SPT', 'CNSLDATN', 'DE-MERGER', partly-paid calls, delisting exit prices, warrants, capital reductions were read as nothing).
#   E3 a Bc file that parsed only after dropping malformed rows is treated as unreadable for windows that contain it.
#   E4 scoring needs any Bc file dated >= the exit session (a session without a Bc file no longer blocks scoring forever); non-finite or non-positive
#      prices -> UNRESOLVED_NO_BAR; every outcome (also the dependents') carries scored_utc, amendment and scorer-code hashes.
#   E5 entitlement rows with a record date but no ex-date in the window -> unresolved.
SPLIT_A1 = re.compile(r"(?:SPL(?:I?T)?|\bFVS|SUB\s*-?\s*DIV\w*|\bSTK\s*SPT|\bSPT)[\s\-]*(?:FRM|FROM)?[\s\-]*(?:R[SE]\.?\s*)?(\d+(?:\.\d+)?)\s*(?:/-)?\s*TO\s*(?:R[SE]\.?\s*)?(\d+(?:\.\d+)?)", re.I)
CONSOL_A1 = re.compile(r"(?:CONSOLIDAT\w*|CNSL\w*)\s*(?:FRM|FROM)?\s*R[SE]\.?\s*(\d+(?:\.\d+)?)\s*(?:/-)?\s*TO\s*(?:R[SE]\.?\s*)?(\d+(?:\.\d+)?)", re.I)
BONUS_A1 = re.compile(r"\bBON(?:US)?[\s\-]*(\d+)\s*:\s*(\d+)", re.I)
NON_EQUITY_BONUS = re.compile(r"\bBON(?:US)?\b[^/]*\b(?:NCRPS|PREF\w*|DEBENTURE\w*|NCDS?|CRPS|OCRPS)\b", re.I)
SHARE_WORD_A1 = re.compile(r"SPL(?:I)?T|\bFV\s*SPL|\bFVS\b|CONSOLIDAT|\bBON(?:US)?(?=[\s\d:\-]|$)|CAPITAL\s+RED", re.I)
ENTITLE_A1 = re.compile(r"RIGHT|RGHT|RGTS|RHTS|RIGTS|DE-?\s*MERG|MERG|ARRANG|AMALG|SCHEME|\bSCH\b|SCHME|WRNT|WARRANT|CALL|\bCL\b|PAID|PARTLY|DELIST|EXIT|"
                        r"REDUCTION|CAP\w*\s*RED|CONSO|CNSL|ADD\w*\s*ISSU|ATTRIBUTE|SHRS?\s+TO|CONVER|SUB\s*-?\s*DIV|DIVISION|DIVEST|RESTRUCT|INTEGRAT|SHARES?\s+OF|OF\s+(?:EQUITY\s+)?SHARES", re.I)
BENIGN_A2 = re.compile(r"D(?:I)?V\w*|SPDV|\bINT\w*|INTERST|\b(?:E|EO|A)GM\b|\bAFM\b|^AM$|MEE\w*|EETING|METING|GENERAL|E\s*-?\s*VOTING|BUY.?BACK|DISTRI\w*|"
                       r"\bINCOME\b|BOOK\s+CLOS\w*|BK\s+CLSR|ANN\w*\s+(?:BC|CLOSURE|CLOSING)|CHANGE IN RTA|PURPOSE|ELECTION|NOVATION|REDM\w*|REDEMP\w*|"
                       r"COUPON|MATURITY|PRINCIPAL|^#$|^RS\.?\s*#|PR SH|PER SH|^RE #$", re.I)


def _components(p: str) -> list[str]:
    return [c.strip(" -") for c in re.split(r"\s*/\s*(?!-)", re.sub(r"\s+", " ", str(p)).strip().upper()) if c.strip(" -")]


def purpose_components(purpose: str) -> tuple[list[tuple[str, float]], bool]:
    """(share-count components [(kind, multiplier)], unresolved) of one Bc PURPOSE text. multiplier = old face value / new face value for a split or
    consolidation, (a + b) / b for a bonus a:b. Amendment 2 (E2): FAIL CLOSED: unresolved is True when any component is neither a read share change, a
    non-equity bonus (a distribution), nor a known benign class; entitlement words are always unresolved."""
    comps, unresolved = [], False
    for c in _components(purpose):
        found = False
        for kind, rx in (("SPLIT", SPLIT_A1), ("CONSOLIDATION", CONSOL_A1)):
            for mm in rx.finditer(c):
                a, b = float(mm.group(1)), float(mm.group(2))
                if a > 0 and b > 0:
                    comps.append((kind, a / b))
                    found = True
        if NON_EQUITY_BONUS.search(c):
            continue
        for mm in BONUS_A1.finditer(c):
            a, b = float(mm.group(1)), float(mm.group(2))
            if b > 0:
                comps.append(("BONUS", (a + b) / b))
                found = True
        if found:
            continue
        shape = re.sub(r"\d+(\.\d+)?", "#", c)
        if ENTITLE_A1.search(c) or SHARE_WORD_A1.search(c) or not BENIGN_A2.search(shape):
            unresolved = True
    return comps, unresolved


def _read_bc_folding(f: Path) -> pd.DataFrame:
    """a Bc file whose PURPOSE (the last column) contains unquoted commas: extra fields are joined back into PURPOSE; a row with too FEW fields, or a
    file whose row count still differs from its line count, raises (-> unreadable)."""
    import csv
    lines = [l for l in f.read_text(errors="replace").splitlines() if l.strip()]
    rows = list(csv.reader(lines))
    head = [h.strip() for h in rows[0]]
    out = []
    for r in rows[1:]:
        if len(r) < len(head):
            raise ValueError("short row")
        out.append(r[:len(head) - 1] + [",".join(r[len(head) - 1:])])
    df = pd.DataFrame(out, columns=head).fillna("")
    if len(df) != len(lines) - 1:
        raise ValueError("row count")
    return df


_BC_CACHE: dict = {}


def bc_events() -> tuple[dict, list]:
    """({symbol: [(file_date, ex_iso or None, record_iso or None, purpose)]}, [dates of Bc files that could not be read]) over every held Bc file,
    parsed once per process (the caller keeps only files dated <= the exit session, as registered)."""
    import exdate
    files = tuple(sorted((RES / "nse-pr").glob("*-bc.csv")))
    key = (str(RES), files[-1].name if files else "", len(files))
    if key in _BC_CACHE:
        return _BC_CACHE[key]
    ev, unreadable = {}, []

    def iso(v):
        try:
            return exdate.parse_ex_date(v) if str(v).strip() else None
        except ValueError:
            return "UNPARSEABLE"
    for f in files:
        try:
            bc = _read_bc_folding(f)               # amendment 3: the ONLY reader (pandas silently shifts columns on a row with one extra field)
        except Exception:       # noqa: BLE001
            unreadable.append(f.name[:10])
            continue
        bc.columns = [x.strip() for x in bc.columns]
        if "SYMBOL" not in bc or "EX_DT" not in bc or "PURPOSE" not in bc:
            unreadable.append(f.name[:10])
            continue
        rec = bc["RECORD_DT"] if "RECORD_DT" in bc else pd.Series([""] * len(bc))
        for s_, ex, rd, p in zip(bc["SYMBOL"], bc["EX_DT"], rec, bc["PURPOSE"]):
            ev.setdefault(str(s_).strip(), []).append((f.name[:10], iso(ex), iso(rd), str(p)))
    _BC_CACHE[key] = (ev, unreadable)
    return _BC_CACHE[key]


def share_effect(symbol: str, entry: str, exit_: str) -> tuple[float, bool]:
    """the RANGE_IV_v1 scorer's share multiplier after amendments 1-2: BLOCKED (SystemExit) unless the amendment chain is recorded and verifies."""
    amendment()
    return share_effect_a1(symbol, entry, exit_)


def share_effect_a1(symbol: str, entry: str, exit_: str) -> tuple[float, bool]:
    """amendments 1-2 implementation: (multiplier, unresolved) for the window (entry, exit]."""
    ev, unreadable = bc_events()
    unresolved = any(entry <= d <= exit_ for d in unreadable)
    listings: dict[str, list] = {}                     # kind -> [(file_date, ex, ratio)]
    undated: set[tuple[str, float]] = set()
    for fdate, ex, rd, p in ev.get(symbol, ()):
        if fdate > exit_:
            continue                                   # as registered: Bc files dated after the exit session are not read
        comps, unres_text = purpose_components(p)
        if ex is None or ex == "UNPARSEABLE":
            if not (comps or unres_text):
                continue
            if rd not in (None, "UNPARSEABLE"):
                if entry < rd <= exit_:
                    undated.update(comps)
                    unresolved = unresolved or unres_text                 # E5: an undated entitlement / unknown action with its record date in the window
            elif entry < fdate <= exit_:
                unresolved = True
            continue
        if unres_text and entry < ex <= exit_:
            unresolved = True
        for kind, mult in comps:
            listings.setdefault(kind, []).append((fdate, ex, round(mult, 9)))
    m, applied = 1.0, set()
    for kind, ls in listings.items():
        # E1: one event = listings of this kind whose ex-dates lie within 40 days of each other; its ex-date and ratio come from the LATEST file
        ls = sorted(ls, key=lambda t: t[1])
        clusters, cur = [], [ls[0]]
        for t in ls[1:]:
            if (dt.date.fromisoformat(t[1]) - dt.date.fromisoformat(cur[-1][1])).days <= 40:
                cur.append(t)
            else:
                clusters.append(cur)
                cur = [t]
        clusters.append(cur)
        for cl in clusters:
            latest = max(t[0] for t in cl)
            final = [t for t in cl if t[0] == latest]
            exs, ratios = {t[1] for t in final}, {t[2] for t in final}
            in_window = [x for x in exs if entry < x <= exit_]
            if len(ratios) > 1 or len({t[2] for t in cl if entry < t[1] <= exit_}) > 1:
                if in_window or any(entry < t[1] <= exit_ for t in cl):
                    unresolved = True                  # disagreement on the ratio of an event touching the window
                continue
            if len(exs) > 1 and in_window:
                unresolved = True                      # the latest file lists two dates for one event
                continue
            if in_window:
                r = next(iter(ratios))
                if kind == "CONSOLIDATION":
                    unresolved = True
                m *= r
                applied.add((kind, r))
    for kr in undated:
        if kr not in applied:
            unresolved = True
    return m, unresolved


def score_window(origin: str, planned_entry: str, planned_exit: str, calendar=None) -> dict:
    """D7 (amendment 1): the sessions the registered target names: the FIRST regular session after the origin (entry open) and the 20th regular session
    after it (exit close), recomputed at scoring time from the exchange holiday master. A window the stored master does not cover yet (e.g. a 2027 exit
    planned with the weekday rule before the exchange published 2027) is not scored: WAIT_CALENDAR. When the recomputed sessions differ from the ones
    planned at issue, the registered definition wins and the outcome records both."""
    c = calendar or cal()
    win = c.planned_window(dt.date.fromisoformat(origin), 20)
    if win["basis"] != "EXCHANGE_CALENDAR":
        return {"status": "WAIT_CALENDAR"}
    e, x = win["entry"].isoformat(), win["exit"].isoformat()
    return {"status": "OK", "entry": e, "exit": x, "recomputed": (e, x) != (planned_entry, planned_exit)}


def score_outcome(r: dict, held: set, held_bc: set, calendar=None) -> dict | None:
    """the outcome body of one FORECAST record under the RANGE_IV_v1 scorer after amendments 1-2 (shared by RANGE_IV_v1 and, by the reference in their
    registered targets, STACK_FWD v1/v2 and REV_FWD v1); None = not scoreable yet (calendar, exit CM file, or no Bc file dated on/after the exit)."""
    w = score_window(r["origin"], r["entry_session"], r["exit_session"], calendar)
    if w["status"] != "OK" or w["exit"] not in held or w["entry"] not in held or not any(d >= w["exit"] for d in held_bc):
        return None
    am = amendment()
    base = {"kind": "OUTCOME", "origin": r["origin"], "symbol": r["symbol"], "entry_session_scored": w["entry"], "exit_session_scored": w["exit"],
            "sessions_recomputed": w["recomputed"], "scored_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "amendment_sha256": am["sha256"], "scorer_section_sha256": scorer_sha256(), "scorer_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    e, x = cm_frame(w["entry"]), cm_frame(w["exit"])
    if r["symbol"] not in e.index or r["symbol"] not in x.index:
        return {**base, "state": "UNRESOLVED_NO_BAR", "y": None}
    o_, c_ = float(e.loc[r["symbol"], "open"]), float(x.loc[r["symbol"], "close"])
    if not (math.isfinite(o_) and math.isfinite(c_) and o_ > 0 and c_ > 0):
        return {**base, "state": "UNRESOLVED_NO_BAR", "y": None}
    mult, unres = share_effect(r["symbol"], w["entry"], w["exit"])
    y = math.log(c_ * mult / o_)
    return {**base, "state": "UNRESOLVED_ENTITLEMENT" if unres else "SCORED", "y": None if unres else y, "share_multiplier": mult}


AMEND = ROOT / "docs/forecasting/preregistration-range-iv-v1-amendment-1.json"
AMEND2 = ROOT / "docs/forecasting/preregistration-range-iv-v1-amendment-2.json"
AMEND3 = ROOT / "docs/forecasting/preregistration-range-iv-v1-amendment-3.json"


def scorer_sha256() -> str:
    """sha256 of the scorer section of this file (between the BEGIN / END markers): the provenance of every outcome; emit() edits never change it."""
    t = Path(__file__).read_text()
    a = t.index("# ==== RANGE_IV_v1 SCORER SECTION BEGIN")
    b = t.index("# ==== RANGE_IV_v1 SCORER SECTION END ====")
    return hashlib.sha256(t[a:b].encode()).hexdigest()


def _verified(path: Path, parent: str, n: int) -> dict:
    if not path.exists():
        raise SystemExit(f"RANGE_IV_v1 scoring BLOCKED: amendment {n} (corporate-action scoring integrity) is not recorded")
    a = json.loads(path.read_text())
    body = {k: v for k, v in a.items() if k != "sha256"}
    if hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest() != a["sha256"]:
        raise SystemExit(f"RANGE_IV_v1 amendment {n} hash does not verify")
    if a["parent_sha256"] != parent:
        raise SystemExit(f"RANGE_IV_v1 amendment {n} parent does not match")
    return a


def amendment() -> dict:
    """the LATEST amendment of the hash-linked chain registration -> amendment 1 -> amendment 2; every link must exist and verify before any outcome
    is scored: otherwise scoring is BLOCKED, never run with a superseded implementation."""
    a1 = _verified(AMEND, registration()["sha256"], 1)
    a2 = _verified(AMEND2, a1["sha256"], 2)
    a3 = _verified(AMEND3, a2["sha256"], 3)
    if a3.get("scorer_section_sha256") != scorer_sha256():
        raise SystemExit("RANGE_IV_v1 scoring BLOCKED: the scorer section differs from the one recorded in amendment 3")
    return a3


def share_effect_v1(symbol: str, entry: str, exit_: str) -> tuple[float, bool]:
    """the REGISTERED implementation (before amendment 1), verbatim; never used for scoring after amendment 1, kept for reproduction."""
    m, unresolved = 1.0, False
    seen = set()
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        if f.name[:10] > exit_:
            continue
        try:
            bc = pd.read_csv(f, dtype=str)
        except Exception:       # noqa: BLE001
            continue
        bc.columns = [x.strip() for x in bc.columns]
        for r in bc[bc["SYMBOL"].str.strip() == symbol].itertuples():
            try:
                ex = dt.datetime.strptime(str(r.EX_DT).strip(), "%d/%m/%Y").date().isoformat()
            except ValueError:
                continue
            if not (entry < ex <= exit_) or (ex, r.PURPOSE) in seen:
                continue
            seen.add((ex, r.PURPOSE))
            p = str(r.PURPOSE)
            a = MULT[0].search(p)
            b = MULT[1].search(p)
            if a:
                m *= float(a.group(1)) / float(a.group(2))
            elif b:
                m *= (float(b.group(1)) + float(b.group(2))) / float(b.group(2))
            elif ENTITLE.search(p):
                unresolved = True
    return m, unresolved
# ==== RANGE_IV_v1 SCORER SECTION END ====



def score() -> dict:
    from app.forecast.hindcast import Ledger
    p = OUT / "predictions.ndjson"
    if not p.exists():
        return {"scored": 0}
    recs = [json.loads(l)["body"] for l in p.read_text().splitlines() if l.strip()]
    op = OUT / "outcomes.ndjson"
    done = {(json.loads(l)["body"]["origin"], json.loads(l)["body"]["symbol"]) for l in op.read_text().splitlines() if l.strip()} if op.exists() else set()
    amendment()                                  # BLOCKED (SystemExit) unless the amendment chain is recorded and verifies
    led = Ledger(op)
    held = {f.stem for f in (RES / "nse-bhavcopy").glob("2*.zip")}
    held_bc = {f.name[:10] for f in (RES / "nse-pr").glob("*-bc.csv")}
    c = cal()
    n, waiting = 0, 0
    for r in recs:
        if r.get("kind") != "FORECAST" or (r["origin"], r["symbol"]) in done:
            continue
        o = score_outcome(r, held, held_bc, c)
        if o is None:
            waiting += 1
            continue
        led.append({**o, "scorer": "RANGE_IV_v1+amendments-1-3"})
        n += 1
    return {"scored": n, "not_yet_scoreable": waiting}


def status() -> dict:
    p, o = OUT / "predictions.ndjson", OUT / "outcomes.ndjson"
    recs = [json.loads(l)["body"] for l in p.read_text().splitlines() if l.strip()] if p.exists() else []
    outs = [json.loads(l)["body"] for l in o.read_text().splitlines() if l.strip()] if o.exists() else []
    by = {}
    for r in recs:
        by.setdefault((r["origin"], r["grade"]), 0)
        by[(r["origin"], r["grade"])] += 1
    counted = sorted({r["origin"] for r in recs if r["grade"] == "PROSPECTIVE"})
    return {"origins": [{"origin": k[0], "grade": k[1], "records": v} for k, v in sorted(by.items())], "counted_origins": len(counted), "needed": 52,
            "outcomes_recorded": len(outs), "evaluation": "not before 2027-11-26 and only after 52 counted origins have matured; no loss or coverage is shown before then"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("emit", "score", "status", "reconcile"))
    ap.add_argument("--session")
    a = ap.parse_args()
    if a.cmd == "reconcile":
        if not a.session:
            raise SystemExit("reconcile needs --session ORIGIN")
        print(json.dumps(reconcile(a.session)))
        return 0
    out = emit(a.session) if a.cmd == "emit" else (score() if a.cmd == "score" else status())
    print(json.dumps(out, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
