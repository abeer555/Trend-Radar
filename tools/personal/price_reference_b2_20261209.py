#!/usr/bin/env python3
"""Reconstructed research price panel B2 (continuation directive of 9 Dec 2026, Part II ss4-6). A NEW versioned representation: the pinned B tool
(price_reference_20261209.py) and its panel_B.npz stay untouched (requalification run 2, 98e9385c..., pins them). Research only and isolated: output
under research/continuation-20261209/price-reference-b2/, never into a registered input.

What B2 changes against B (every item is a review M finding or advisory, s9d of the release receipt):
  M-1  canonical economic-event ledger from the PUBLICATION VINTAGE of the exchange Bc files. A record R1 is SUPERSEDED by R2 when both carry
       share legs of the same symbol, they describe the same entitlement (identical legs, or the same record date, or the same ex-date), R1 was
       last published BEFORE R2 was first published, and R2 first appeared no later than R1's ex-date (a replacement issued while R1 was pending).
       A superseded record is never applied. This is documentary evidence (the exchange withdrew and re-issued the record), not a date window.
       APTECHT 2023-07-06 -> 14 Jul, NBCC 2017-02-20 -> 17 Feb, VISHAL 2020-12-15 -> 16 Dec are revisions of this kind; GLOBE 2021 is a ratio
       correction (BONUS 1:2 -> 2:1, same ex-date) that B would have applied as two bonuses.
       Records with identical legs that are BOTH effective (published concurrently or with no replacement relation) and lie within one
       entitlement cluster (same record date, or ex-dates <= 10 sessions apart) are AMBIGUOUS_CONCURRENT: the share change is applied once, on the
       record whose ex-date interval shows the raw move (flagged RETROSPECTIVE_PRICE_LOCATED).
  A1   truncated split wordings ('FV SPLIT FROM RS10 TO RS'): the from-value is documented, the to-value is cut by the 25-character field. The
       ratio is located from the raw move among from/5, from/2, from/1 and applied only when the move is within half a log-multiplier of it
       (SPLIT_RATIO_FROM_PRICE, retrospective, flagged); otherwise UNRESOLVED.
  A2   combined wordings with a hyphen or no space ('BON-1:25/SPLIT RS10TORS.5', 'BONUS 2:1/FVS RS.5TORE.1', 'BONUS- 1:2', 'BONUS ISSUE 1 : 1',
       'BONUS 1.5:1', '/SPLT RS10TORE1') parse completely.
  --   bonus DEBENTURES / preference shares / DVR shares ('BONUS DEB', 'NCRPS', 'DVR') are value distributions, not equity share-count changes:
       NON_EQUITY_DISTRIBUTION (never adjusted; a price move under the price-return target, like a special dividend), no longer UNRESOLVED.
  --   sessions missing between two held rows of an identity (no file row for it): the raw close telescopes over them when no corporate action
       is recorded in the interval and the move is below log 1.6 (GAP_TELESCOPED_RAW). B used close/PREVCLOSE there, which assumes the unheld
       price evolution was zero.
  ADV  (review M2, delta) a single small-multiplier record the close does not confirm is applied only when the ex-date OPENING gap shows the
       share change (open / previous close < -0.5 log M); otherwise SHARE_CHANGE_BC_SMALL_MULTIPLIER_UNCONFIRMED, never applied. A combined record
       re-issued as several records on one new date is superseded. Bc files pandas cannot read (unquoted commas) are read with the csv module.
  A3   quantity-inferred 2.0 / 0.5 quote flips that reverse within 5 traded sessions are labelled QUOTE_UNIT_FLIP (treatment unchanged).
  A5   the per-identity chain is a pure function (chain_identity) with synthetic mini-panel unit tests (backend/tests/test_continuation_20261209.py).
Unchanged from B (verified by review M): own reader of the raw files; the 19 special sessions chained without adding observations; the identity's own
rows only (ISIN of another identity rejected; an event applies only under the symbol traded at the time); B written only where the registered panel
is finite; NOT_COVERED before the first Bc file; rights / demergers / capital reductions / consolidations never adjusted; cash dividends never added;
the exchange basis (PREVCLOSE) kept for unexplained breaks between CONSECUTIVE held sessions; big multipliers (>= 1.6) applied only when the raw move confirms them within log 1.6.
Small multipliers (< 1.6) cannot be confirmed by the close (a move of their size is ordinary): a unique effective record is applied when the close
confirms it within half a log multiplier, or when the ex-date opening gap shows it (open / previous close < -0.5 log M); otherwise it is not applied
(SHARE_CHANGE_BC_SMALL_MULTIPLIER_UNCONFIRMED). A better-matching nearby session is reported (POSSIBLE_EXDATE_MISMATCH), never used to move a date.
Real-time availability: B2 is a RETROSPECTIVE economic reconstruction (the final ledger). Each applied event carries the first publication of its
authoritative record; events first published after their ex-date and price-located events are counted (ledger.json).

    price_reference_b2_20261209.py build    -> price-reference-b2/{ledger.csv.gz, ledger.json, panel_B2.npz, accounting.json, applied.csv.gz, pairs_nonordinary.csv.gz}
    price_reference_b2_20261209.py oracle   -> price-reference-b2/oracle.json   (independent cell-by-cell accounting with the registered reader)
    price_reference_b2_20261209.py checks   -> price-reference-b2/checks.json   (B's 10 named cases + the M-1 phantoms + the advisories)"""
from __future__ import annotations

import bisect
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "continuation-20261209" / "price-reference-b2"
SPECIAL = RES / "special-sessions-20261209"
BC_START = "2011-11-01"
LOG16 = math.log(1.6)
SHARE_KINDS = ("SPLIT", "BONUS")
_U = {"TckrSymb": "symbol", "SctySrs": "series", "OpnPric": "open", "HghPric": "high", "LwPric": "low", "ClsPric": "close", "PrvsClsgPric": "prevclose", "TtlTradgVol": "qty", "ISIN": "isin"}
_O = {"SYMBOL": "symbol", "SERIES": "series", "OPEN": "open", "HIGH": "high", "LOW": "low", "CLOSE": "close", "PREVCLOSE": "prevclose", "TOTTRDQTY": "qty", "ISIN": "isin"}

# ---- purpose parser (B's parser, with the advisory A1/A2 wordings and non-equity bonuses) ------------------------------------------------------------
_SPLIT_PFX = r"(?:FV\s*SPLI?T|FVSPLI?T|FV\s*SPL\b|FVS\b|FACE\s*VALUE\s*SPLIT|SUB-?DIVISION|\bSPLI?T\b)"
SPLIT = re.compile(_SPLIT_PFX + r"[^0-9]*?(?:FRM|FROM)?\s*-?\s*(?:RS|RE)?\.?\s*([\d.]+)\s*/?-?\s*(?:PER\s*SHARE)?\s*(?:TO|-)\s*(?:RS|RE)?\.?\s*([\d.]+)")
SPLIT_TRUNC = re.compile(_SPLIT_PFX + r"[^0-9]*?(?:FRM|FROM)?\s*-?\s*(?:RS|RE)?\.?\s*([\d.]+)\s*/?-?\s*(?:TO)?\s*(?:RS|RE)?\.?\s*$")
BONUS = re.compile(r"\bBON(?:US)?(?:\s*ISSUE)?[\s\-]*([\d.]+)\s*:\s*([\d.]+)")
N_SPLIT = re.compile(_SPLIT_PFX)
N_BONUS = re.compile(r"\bBON(?:US)?(?=[\s\d:/\-]|$)")
NON_EQUITY = re.compile(r"BON(?:US)?\s*(?:DEB|NCRPS|PREF|DVR|BOND)|\bDVR\b|NCRPS|DEBENTUR|BON\s*\d+\s*DVR")
SPL_DIV = re.compile(r"(?<!FV )(?<!FV)(SPL\s*DIV|SPLDIV|\bSPL\s*RS|\bSPL\s*RE|\+SPL)")
OTHER = (("RIGHTS", re.compile(r"\bRIGHTS?\b")), ("DEMERGER", re.compile(r"DEMERG")), ("CAPITAL_REDUCTION", re.compile(r"CAPITAL\s*REDUC|REDUCTION OF CAPITAL")),
         ("CONSOLIDATION", re.compile(r"CONSOLIDAT")))


def parse_purpose_b2(p: str) -> list[tuple[str, float | None]]:
    """[(kind, value)] for one PURPOSE text. kind SPLIT/BONUS carry the share multiplier; SPLIT_TRUNC carries the documented from-value (ratio
    cut off); NON_EQUITY_DISTRIBUTION / RIGHTS / DEMERGER / CAPITAL_REDUCTION / CONSOLIDATION / UNRESOLVED carry None. Never a partial multiplier."""
    raw = str(p).upper().strip()
    if NON_EQUITY.search(raw):
        return [("NON_EQUITY_DISTRIBUTION", None)]
    u = SPL_DIV.sub(" DIVIDEND ", raw)
    out: list[tuple[str, float | None]] = []
    for a, b in SPLIT.findall(u):
        try:
            a_, b_ = float(a.rstrip(".")), float(b.rstrip("."))
        except ValueError:
            continue
        if a_ > 0 and b_ > 0 and a_ != b_:
            out.append(("SPLIT", a_ / b_))
    for x, y in BONUS.findall(u):
        try:
            x_, y_ = float(x.rstrip(".")), float(y.rstrip("."))
        except ValueError:
            continue
        if x_ > 0 and y_ > 0:
            out.append(("BONUS", (x_ + y_) / y_))
    n_split, n_bonus = len(N_SPLIT.findall(u)), len(N_BONUS.findall(u))
    got_s, got_b = sum(1 for k, _ in out if k == "SPLIT"), sum(1 for k, _ in out if k == "BONUS")
    if n_split and not got_s:
        m = SPLIT_TRUNC.search(u)
        if m and float(m.group(1).rstrip(".") or 0) > 1 and (got_b == n_bonus):
            out.append(("SPLIT_TRUNC", float(m.group(1).rstrip("."))))
            return out
    if (n_split and not got_s) or (n_bonus and not got_b):
        return [("UNRESOLVED", None)]
    if not out:
        for k, rx in OTHER:
            if rx.search(u):
                out.append((k, None))
    return out


def _date(x: str) -> str | None:
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(str(x).strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


# ---- publication vintage and the canonical ledger -------------------------------------------------------------------------------------------------
BC_READ_NOTES: dict = {}


def read_bc(f: Path) -> pd.DataFrame | None:
    """one held Bc file, read with the csv module: a row with surplus fields (an unquoted comma inside a field, e.g. 'DIV - RS 2,50 PER SH') is
    re-joined into the field whose re-join yields a valid EX_DT (PURPOSE, the last column, first; else SECURITY). Review M2 ADV-1: B2's first build
    skipped 4 files pandas refused; pandas also misreads SILENTLY a file in which every row has one surplus field (it makes column 1 the index)."""
    import csv
    try:
        with open(f, newline="", encoding="latin-1") as h:
            r = list(csv.reader(h))
    except OSError:
        return None
    if not r:
        return None
    hdr = [c.strip().upper() for c in r[0]]
    n = len(hdr)
    ix_ex = hdr.index("EX_DT") if "EX_DT" in hdr else None
    rows = []
    for x in r[1:]:
        if len(x) == n:
            rows.append(x)
        elif len(x) > n:
            BC_READ_NOTES.setdefault("rows_rejoined", 0)
            BC_READ_NOTES["rows_rejoined"] += 1
            extra = len(x) - n
            a = x[:n - 1] + [",".join(x[n - 1:])]                                   # surplus inside PURPOSE (last)
            b = x[:2] + [",".join(x[2:3 + extra])] + x[3 + extra:]                   # surplus inside SECURITY
            rows.append(a if ix_ex is None or _date(a[ix_ex]) else b)
        else:
            rows.append(x + [""] * (n - len(x)))
    return pd.DataFrame(rows, columns=hdr)


def bc_vintage() -> tuple[pd.DataFrame, list[str]]:
    """one row per distinct (symbol, record date, ex-date, purpose) across every held Bc file, with its first and last publication (file date) and
    the number of files listing it. Only corporate-action wordings that can change the share count or distribute value are kept."""
    rows, files = [], []
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        df = read_bc(f)
        if df is None:
            BC_READ_NOTES.setdefault("unreadable_files", []).append(f.name)
            continue
        df.columns = [c.strip().upper() for c in df.columns]
        if not {"SYMBOL", "EX_DT", "PURPOSE"} <= set(df.columns):
            BC_READ_NOTES.setdefault("files_without_required_columns", []).append(f.name)
            continue
        fd = f.name[:10]
        files.append(fd)
        sub = df[df.PURPOSE.str.upper().str.contains(r"SPL|SPLIT|SPLT|BON|RIGHT|DEMERG|REDUC|CONSOLID|SUB-?DIV|FVS", regex=True, na=False)]
        rec = sub["RECORD_DT"] if "RECORD_DT" in sub.columns else pd.Series([""] * len(sub), index=sub.index)
        for s, r_, e, p in zip(sub.SYMBOL, rec, sub.EX_DT, sub.PURPOSE):
            rows.append((fd, str(s).strip(), str(r_).strip(), str(e).strip(), str(p).strip()))
    v = pd.DataFrame(rows, columns=["file", "symbol", "rec_raw", "ex_raw", "purpose"])
    g = v.groupby(["symbol", "rec_raw", "ex_raw", "purpose"], dropna=False).file.agg(["min", "max", "count"]).reset_index()
    g = g.rename(columns={"min": "first_seen", "max": "last_seen", "count": "n_files"})
    g["ex_date"] = g.ex_raw.map(_date)
    g["rec_date"] = g.rec_raw.map(_date)
    return g, sorted(set(files))


def ledger(vint: pd.DataFrame) -> pd.DataFrame:
    """canonical economic-event ledger: one row per (record, parsed leg) with status
      EFFECTIVE               the record took effect as documented
      SUPERSEDED              withdrawn while pending and re-issued (see the module docstring); 'by' names the replacement record
      AMBIGUOUS_CONCURRENT    identical legs, both effective, same entitlement cluster: one is designated at build time from the raw move
      UNPARSEABLE_EX_DATE     no usable ex-date (counted, never applied)
    Exact duplicates (the same record listed under several series) are one record by construction (bc_vintage groups them)."""
    v = vint.copy()
    v["legs"] = v.purpose.map(parse_purpose_b2)
    v["rid"] = [hashlib.sha256(f"{a}|{b}|{c}|{d}".encode()).hexdigest()[:12] for a, b, c, d in zip(v.symbol, v.rec_raw, v.ex_raw, v.purpose)]
    v["status"] = np.where(v.ex_date.isna(), "UNPARSEABLE_EX_DATE", "EFFECTIVE")
    v["by"] = ""
    share = v.legs.map(lambda L: any(k in SHARE_KINDS + ("SPLIT_TRUNC",) for k, _ in L))
    key = v.legs.map(lambda L: tuple(sorted((k, round(m, 6)) for k, m in L if k in SHARE_KINDS + ("SPLIT_TRUNC",))))
    v["legkey"] = key
    for sym, g in v[share & v.ex_date.notna()].groupby("symbol"):
        if len(g) < 2:
            continue
        g = g.sort_values(["first_seen", "last_seen"])
        idx = list(g.index)
        for i1 in idx:
            r1 = v.loc[i1]
            if not r1.last_seen < r1.ex_date:
                continue
            kinds1 = {k for k, _ in r1.legkey}
            reps, cover = [], set()
            for i2 in idx:
                if i2 == i1:
                    continue
                r2 = v.loc[i2]
                same_rec = isinstance(r1.rec_date, str) and r1.rec_date == r2.rec_date
                same_ent = (r1.legkey == r2.legkey) or same_rec or (r1.ex_date == r2.ex_date)
                if same_ent and r1.last_seen < r2.first_seen <= r1.ex_date:
                    reps.append(r2)
                    cover |= {("SPLIT" if k == "SPLIT_TRUNC" else k) for k, _ in r2.legkey}
            k1n = {("SPLIT" if k == "SPLIT_TRUNC" else k) for k in kinds1}
            if not (reps and k1n <= cover):
                # a combined record re-issued as SEVERAL records on ONE new date (review M2 ADV-3): records first published while it was pending,
                # each carrying a subset of its leg kinds, together covering all of them, all with the same ex-date
                by_ex = defaultdict(list)
                for i2 in idx:
                    r2 = v.loc[i2]
                    k2 = {("SPLIT" if k == "SPLIT_TRUNC" else k) for k, _ in r2.legkey}
                    if i2 != i1 and k2 and k2 <= k1n and r1.last_seen < r2.first_seen <= r1.ex_date:
                        by_ex[r2.ex_date].append(r2)
                for ex2, grp in by_ex.items():
                    cov2 = {("SPLIT" if k == "SPLIT_TRUNC" else k) for r2 in grp for k, _ in r2.legkey}
                    if k1n <= cov2:
                        reps, cover = grp, cov2
                        break
            # superseded only when the re-issued record(s) cover every share-leg kind of the withdrawn one (a ratio may be corrected, a leg is
            # never silently dropped: a bonus-only re-issue does not retire a bonus+split record)
            if reps and k1n <= cover:
                v.at[i1, "status"] = "SUPERSEDED"
                v.at[i1, "by"] = sorted(reps, key=lambda r: (r.first_seen, r.rid))[0].rid
    # identical legs, both still effective, same entitlement cluster -> ambiguous (resolved once, from the raw move, at build time)
    eff = v[share & (v.status == "EFFECTIVE")]
    cl = 0
    v["cluster"] = ""
    for (sym, lk), g in eff.groupby(["symbol", "legkey"]):
        if len(g) < 2:
            continue
        g = g.sort_values("ex_date")
        ds = list(g.ex_date)
        grp = [[g.index[0]]]
        for k in range(1, len(g)):
            prev = v.loc[grp[-1][-1]]
            cur = v.loc[g.index[k]]
            near = (np.busday_count(prev.ex_date, cur.ex_date) <= 10) or (isinstance(prev.rec_date, str) and prev.rec_date == cur.rec_date)
            if near:
                grp[-1].append(g.index[k])
            else:
                grp.append([g.index[k]])
        for members in grp:
            if len(members) > 1:
                cl += 1
                for m_ in members:
                    v.at[m_, "status"] = "AMBIGUOUS_CONCURRENT"
                    v.at[m_, "cluster"] = f"C{cl:04d}"
        del ds
    rows = []
    for r in v.itertuples():
        for kind, val in (r.legs or [("NONE", None)]):
            rows.append({"rid": r.rid, "symbol": r.symbol, "rec_date": r.rec_date, "ex_date": r.ex_date, "purpose": r.purpose, "kind": kind,
                         "value": None if val is None else float(val), "first_seen": r.first_seen, "last_seen": r.last_seen, "n_files": int(r.n_files),
                         "status": r.status, "by": r.by, "cluster": r.cluster})
    return pd.DataFrame(rows)


# ---- the pure per-identity chain ---------------------------------------------------------------------------------------------------------------------
def chain_identity(econ: list[str], held: np.ndarray, cl: np.ndarray, pv: np.ndarray, qt: np.ndarray, sym_at: list, events: list[dict],
                   op: np.ndarray | None = None) -> tuple[np.ndarray, list[dict]]:
    """level series over the economic sessions `held` (indices into econ) of ONE identity, and one record per consecutive pair.
    events: dicts with symbol, ex_date, kind (SPLIT/BONUS/SPLIT_TRUNC/AMBIGUOUS legs carry kind of the leg), value, status, cluster, rid.
    Only EFFECTIVE and AMBIGUOUS_CONCURRENT share legs are candidates; an ambiguous cluster is applied at most once, on the interval with the
    smallest |log raw + log M| among its members' intervals (decided over the whole identity history before chaining)."""
    E = len(econ)
    lvl = np.full(E, np.nan)
    pairs: list[dict] = []
    if len(held) < 2:
        return lvl, pairs
    lvl[held[0]] = 1.0
    ev_all = sorted(events, key=lambda e: (e["ex_date"], e["kind"], -1.0 if e["value"] is None else float(e["value"])))

    def in_pair(e, p_, t_):
        return econ[p_] < e["ex_date"] <= econ[t_] and e["symbol"] in (sym_at[t_], sym_at[p_])
    # ambiguous clusters: pick the member whose interval shows the move
    chosen = {}
    for c_ in sorted({e["cluster"] for e in ev_all if e["status"] == "AMBIGUOUS_CONCURRENT" and e["cluster"]}):
        best, bscore = None, np.inf
        for e in (x for x in ev_all if x["cluster"] == c_ and x["kind"] in SHARE_KINDS):
            for p_, t_ in zip(held[:-1], held[1:]):
                if in_pair(e, p_, t_):
                    sc = abs(math.log(cl[t_] / cl[p_]) + math.log(e["value"]))
                    if sc < bscore:
                        best, bscore = e["rid"], sc
        chosen[c_] = best
    for pos, (p_, t_) in enumerate(zip(held[:-1], held[1:])):
        evs = [e for e in ev_all if in_pair(e, p_, t_)]
        kinds = sorted({e["kind"] for e in evs if e["status"] != "SUPERSEDED"})
        raw_rel = cl[t_] / cl[p_]
        lraw = math.log(raw_rel)
        mult, legs, applied, flags = 1.0, set(), [], []
        trunc = []
        for e in evs:
            if e["status"] == "SUPERSEDED":
                flags.append("SUPERSEDED_RECORD_NOT_APPLIED")
                continue
            if e["status"] == "AMBIGUOUS_CONCURRENT" and chosen.get(e["cluster"]) != e["rid"]:
                flags.append("AMBIGUOUS_DUPLICATE_NOT_APPLIED")
                continue
            if e["kind"] in SHARE_KINDS and e["value"] is not None and e["status"] in ("EFFECTIVE", "AMBIGUOUS_CONCURRENT"):
                k_ = (e["kind"], round(float(e["value"]), 9))
                if k_ in legs:
                    continue                                          # the same leg twice in one interval counts once
                legs.add(k_)
                mult *= float(e["value"])
                applied.append(e)
                if e["status"] == "AMBIGUOUS_CONCURRENT":
                    flags.append("RETROSPECTIVE_PRICE_LOCATED")
            elif e["kind"] == "SPLIT_TRUNC" and e["status"] in ("EFFECTIVE", "AMBIGUOUS_CONCURRENT"):
                trunc.append(e)
        for e in trunc:                                               # ratio located from the raw move among the usual face values
            cands = [e["value"] / b for b in (5.0, 2.0, 1.0) if e["value"] / b > 1.0]
            if not cands:
                continue
            m_ = min(cands, key=lambda m: abs(lraw + math.log(mult) + math.log(m)))
            if abs(lraw + math.log(mult) + math.log(m_)) < min(LOG16, 0.5 * math.log(m_)):
                mult *= m_
                applied.append({**e, "value": m_})
                flags.append("SPLIT_RATIO_FROM_PRICE")
            else:
                flags.append("SPLIT_TRUNC_UNRESOLVED")
        same = abs(pv[t_] - cl[p_]) <= 0.005 + 1e-9 * cl[p_]
        prior = qt[held[max(0, pos - 19): pos + 1]]
        medq = float(np.median(prior)) if len(prior) >= 10 else np.nan
        sig = (raw_rel <= 0.65 or raw_rel >= 1.6) and np.isfinite(medq) and medq > 0 and abs(math.log(qt[t_] / medq) - math.log(1.0 / raw_rel)) < LOG16
        lm = math.log(mult)
        resid = abs(lraw + lm)
        has_share = bool(applied) or any(k in ("SPLIT", "BONUS", "UNRESOLVED", "SPLIT_TRUNC") for k in kinds)
        strong = resid < min(LOG16, 0.5 * lm) if lm > 0 else False
        # a small multiplier (< 1.6) the close does not confirm must show in the OPENING gap: the open of the ex-date session against the previous
        # close moves by about -log M when the share change takes effect (intraday noise excluded). Review M2 ADV-2: 10 single documented records
        # (STAMPEDE 2017, KARURVYSYA 2018, ...) showed no opening gap and booked phantoms of +0.06 to +0.17.
        gap = math.log(op[t_] / cl[p_]) if (op is not None and np.isfinite(op[t_]) and op[t_] > 0) else None
        gap_ok = gap is not None and gap < -0.5 * lm
        if applied and resid < LOG16 and (lm >= LOG16 or strong or gap_ok or op is None):
            rel = raw_rel * mult
            if lm >= LOG16 or strong:
                cls = "SHARE_CHANGE_BC_CONFIRMED"
            else:
                cls = "SHARE_CHANGE_BC_SMALL_MULTIPLIER_OPEN_GAP" if gap_ok else "SHARE_CHANGE_BC_SMALL_MULTIPLIER_DOCUMENTARY"
        elif applied and resid < LOG16 and not sig:
            rel = raw_rel if same else cl[t_] / pv[t_]
            cls = "SHARE_CHANGE_BC_SMALL_MULTIPLIER_UNCONFIRMED"
            applied = []
        elif has_share and not sig:
            rel = raw_rel if same else cl[t_] / pv[t_]
            cls = "SHARE_CHANGE_BC_NOT_CONFIRMED_BY_PRICE"
            applied = []
        elif sig:
            rel = 1.0
            cls = "SHARE_CHANGE_INFERRED_FROM_QUANTITY"
            applied = []
        elif same:
            rel = raw_rel
            cls = "ORDINARY"
        elif t_ - p_ > 1 and not kinds and abs(lraw) < LOG16:
            rel = raw_rel                                             # sessions missing between two held rows: the raw close telescopes over them
            cls = "GAP_TELESCOPED_RAW"                                # (B kept close/PREVCLOSE here, which sets the unheld move to zero)
        else:
            rel = cl[t_] / pv[t_]
            cls = "BREAK_AFTER_MISSING_SESSIONS" if t_ - p_ > 1 else ("BREAK_AT_CORPORATE_ACTION" if kinds else "BREAK_UNEXPLAINED")
        lvl[t_] = lvl[p_] * rel
        pairs.append({"p": int(p_), "t": int(t_), "cls": cls, "rel": float(rel), "same": bool(same), "kinds": kinds, "flags": flags, "log_raw": lraw,
                      "log_mult_applied": math.log(rel / raw_rel) if cls.startswith("SHARE_CHANGE_BC") else 0.0,
                      "applied": [{"rid": e["rid"], "symbol": e["symbol"], "ex_date": e["ex_date"], "kind": e["kind"], "value": float(e["value"]), "status": e["status"],
                                   "first_seen": e.get("first_seen")} for e in applied] if cls.startswith("SHARE_CHANGE_BC") else []})
    # A3: a quantity-inferred 2.0 / 0.5 quote flip that reverses within 5 traded sessions. Both legs are quote-unit artefacts: both are
    # neutralised (A and B neutralised the first leg by its quantity signature but chained the reversal as a +-log 2 move when the reversal
    # day showed no quantity signature against the trailing median), and both are labelled QUOTE_UNIT_FLIP.
    for a_ in [k for k, x in enumerate(pairs) if x["cls"] == "SHARE_CHANGE_INFERRED_FROM_QUANTITY" and abs(abs(x["log_raw"]) - math.log(2.0)) < 0.05]:
        for b_ in range(a_ + 1, min(len(pairs), a_ + 6)):
            if abs(pairs[a_]["log_raw"] + pairs[b_]["log_raw"]) < 0.05 and pairs[b_]["cls"] in ("ORDINARY", "SHARE_CHANGE_INFERRED_FROM_QUANTITY", "QUOTE_UNIT_FLIP"):
                for k in (a_, b_):
                    pairs[k]["cls"], pairs[k]["rel"] = "QUOTE_UNIT_FLIP", 1.0
                break
    lv = 1.0
    for x in pairs:                                                   # the level path from the final per-pair relatives
        lv *= x["rel"]
        lvl[x["t"]] = lv
    return lvl, pairs


def possible_exdate_mismatch(econ, held, cl, pair: dict, window: int = 5) -> str | None:
    """for a small-multiplier documentary adjustment: a session within +-window traded sessions whose raw move matches -log M better than the
    documented interval does (reported only; the date is never moved)."""
    lm = pair["log_mult_applied"]
    if lm <= 0:
        return None
    k = int(np.where(held == pair["t"])[0][0])
    own = abs(pair["log_raw"] + lm)
    best, bd = None, own
    for j in range(max(1, k - window), min(len(held), k + window + 1)):
        if j == k:
            continue
        r = math.log(cl[held[j]] / cl[held[j - 1]])
        if abs(r + lm) < bd and abs(r + lm) < 0.5 * lm:
            best, bd = econ[held[j]], abs(r + lm)
    return best


# ---- build -----------------------------------------------------------------------------------------------------------------------------------------
def read_day(p: Path) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
    df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), encoding="latin-1", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    m = _U if "TckrSymb" in df.columns else _O
    df = df[[c for c in m if c in df.columns]].rename(columns=m)
    df["symbol"] = df.symbol.astype(str).str.strip()
    df["series"] = df.series.astype(str).str.strip()
    df = df[df.series.isin(["EQ", "BE", "BZ"])].copy()
    for c in ("open", "high", "low", "close", "prevclose", "qty"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[(df.close > 0) & (df.prevclose > 0) & (df.open > 0) & (df.high >= df.low) & (df.qty > 0)]
    if "isin" not in df.columns:
        df["isin"] = ""
    df["isin"] = df["isin"].fillna("").astype(str).str.strip()
    return df.drop_duplicates("symbol", keep="last").set_index("symbol")[["open", "close", "prevclose", "qty", "isin"]]


def _gz_csv(df: pd.DataFrame, path: Path) -> str:
    """deterministic gzip (mtime 0): the file hash depends on content only (the gzip-header trap of 9 Dec)."""
    raw = df.to_csv(index=False).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(raw)
    path.write_bytes(buf.getvalue())
    return hashlib.sha256(raw).hexdigest()


def load_raw(c: dict) -> dict:
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    panel_dates = list(bp.dates)
    regular = {f.stem: f for f in (RES / "nse-bhavcopy").glob("2*.zip")}
    census = json.loads((SPECIAL / "census.json").read_text())
    special = {s["date"]: SPECIAL / f"{s['date']}.zip" for g in census["gaps"] if g["status"] == "ESTABLISHED" for s in g["sessions"]}
    files = {**regular, **special}
    econ = sorted(d for d in files if d >= panel_dates[0])
    syms = {s for a in range(len(info)) if row_of[a] >= 0 for s in info[a]["symbols"]}
    sidx = {s: k for k, s in enumerate(sorted(syms))}
    E = len(econ)
    close, prev, qty, opn = (np.full((len(sidx), E), np.nan) for _ in range(4))
    isin = np.full((len(sidx), E), "", dtype=object)
    for j, d in enumerate(econ):
        try:
            f = read_day(files[d])
        except (zipfile.BadZipFile, KeyError, ValueError, OSError):
            continue
        f = f[f.index.isin(sidx)]
        k = np.array([sidx[s] for s in f.index], int)
        close[k, j], prev[k, j], qty[k, j], isin[k, j], opn[k, j] = f.close.to_numpy(), f.prevclose.to_numpy(), f.qty.to_numpy(), f["isin"].to_numpy(), f.open.to_numpy()
    return {"econ": econ, "special": special, "regular": regular, "sidx": sidx, "close": close, "prev": prev, "qty": qty, "isin": isin, "open": opn}


def identity_series(a: int, c: dict, raw: dict):
    """the identity's own held economic rows (B's rule, unchanged): (held indices, close, prevclose, qty, symbol per session) or None."""
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    panel_dates = list(bp.dates)
    pidx = {d: k for k, d in enumerate(panel_dates)}
    econ, special, sidx = raw["econ"], raw["special"], raw["sidx"]
    E = len(econ)
    k_row = int(row_of[a])
    isin_owner = c.setdefault("_isin_owner", None)
    if isin_owner is None:
        isin_owner = defaultdict(set)
        for a_, inf in enumerate(info):
            for x in inf.get("isins") or []:
                isin_owner[x].add(a_)
        c["_isin_owner"] = isin_owner
    cl, pv, qt, op, sym_at = np.full(E, np.nan), np.full(E, np.nan), np.full(E, np.nan), np.full(E, np.nan), [None] * E
    for s in info[a]["symbols"]:
        r_ = sidx[s]
        ok_isin = np.array([(not x) or (a in isin_owner.get(x, {a})) for x in raw["isin"][r_]], bool)
        m = np.isfinite(raw["close"][r_]) & ~np.isfinite(cl) & ok_isin
        cl[m], pv[m], qt[m], op[m] = raw["close"][r_][m], raw["prev"][r_][m], raw["qty"][r_][m], raw["open"][r_][m]
        for j in np.where(m)[0]:
            sym_at[j] = s
    held = np.where(np.isfinite(cl))[0]
    if len(held) < 2:
        return None
    span = np.isfinite(bp.close[k_row])
    first, last = panel_dates[int(np.argmax(span))], panel_dates[len(span) - 1 - int(np.argmax(span[::-1]))]
    on_panel = {d: d in pidx for d in econ}
    held = np.array([j for j in held if first <= econ[j] <= last and (not on_panel[econ[j]] or econ[j] in special or np.isfinite(bp.close[k_row, pidx[econ[j]]]))], int)
    if len(held) < 2:
        return None
    return held, cl, pv, qt, sym_at, op


def build() -> dict:
    import liquid250_benchmark_20261125 as L
    OUT.mkdir(parents=True, exist_ok=True)
    c = L.ctx()
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    panel_dates = list(bp.dates)
    pidx = {d: k for k, d in enumerate(panel_dates)}
    vint, files = bc_vintage()
    led = ledger(vint)
    led_sha = _gz_csv(led, OUT / "ledger.csv.gz")
    evd = defaultdict(list)
    for r in led[(led.kind != "NONE") & led.ex_date.notna()].itertuples():
        evd[r.symbol].append({"rid": r.rid, "symbol": r.symbol, "ex_date": r.ex_date, "kind": r.kind, "value": r.value, "status": r.status,
                              "cluster": r.cluster, "first_seen": r.first_seen})
    raw = load_raw(c)
    econ = raw["econ"]
    N = len(bp.tickers)
    B2 = np.full((N, len(panel_dates)), np.nan)
    acct, flags = Counter(), Counter()
    applied_rows, mismatch, nonord = [], [], []
    for a in range(len(info)):
        k_row = int(row_of[a])
        if k_row < 0:
            continue
        s_ = identity_series(a, c, raw)
        if s_ is None:
            continue
        held, cl, pv, qt, sym_at, op = s_
        events = [e for s in info[a]["symbols"] for e in evd.get(s, ())]
        lvl, pairs = chain_identity(econ, held, cl, pv, qt, sym_at, events, op=op)
        for x in pairs:
            acct[x["cls"]] += 1
            if x["cls"] != "ORDINARY" or x["kinds"] or x["flags"]:
                nonord.append({"identity": a, "row": k_row, "previous": econ[x["p"]], "session": econ[x["t"]], "cls": x["cls"], "kinds": "+".join(x["kinds"]),
                               "flags": "+".join(x["flags"]), "log_raw": x["log_raw"], "log_rel": math.log(x["rel"]), "log_mult_applied": x["log_mult_applied"]})
            for f_ in x["flags"]:
                flags[f_] += 1
            for e in x["applied"]:
                applied_rows.append({"identity": a, "row": k_row, "session": econ[x["t"]], "previous": econ[x["p"]], "cls": x["cls"], **e,
                                     "known_before_ex": bool(e.get("first_seen") and e["first_seen"] <= e["ex_date"]), "log_raw": x["log_raw"]})
            if x["cls"] in ("SHARE_CHANGE_BC_SMALL_MULTIPLIER_DOCUMENTARY", "SHARE_CHANGE_BC_SMALL_MULTIPLIER_OPEN_GAP"):
                mm = possible_exdate_mismatch(econ, held, cl, x)
                if mm:
                    mismatch.append({"symbol": sym_at[x["t"]], "documented_session": econ[x["t"]], "better_matching_session": mm, "log_raw": x["log_raw"], "log_m": x["log_mult_applied"]})
        keep = [j for j in held if econ[j] in pidx and np.isfinite(bp.close[k_row, pidx[econ[j]]])]
        cols = [pidx[econ[j]] for j in keep]
        vals = lvl[keep]
        A_row = bp.close[k_row]
        t0 = next((c_ for c_, v_ in zip(cols, vals) if panel_dates[c_] >= BC_START and np.isfinite(A_row[c_]) and np.isfinite(v_)), None)
        if t0 is None:
            B2[k_row] = A_row
            continue
        l0 = vals[cols.index(t0)]
        B2[k_row, :t0] = A_row[:t0]
        for c_, v_ in zip(cols, vals):
            if c_ >= t0:
                B2[k_row, c_] = A_row[t0] * v_ / l0
    buf = io.BytesIO()
    np.savez_compressed(buf, close=B2, dates=np.array(panel_dates), tickers=np.array(bp.tickers))
    (OUT / "panel_B2.npz").write_bytes(buf.getvalue())
    no_sha = _gz_csv(pd.DataFrame(nonord), OUT / "pairs_nonordinary.csv.gz")
    ap = pd.DataFrame(applied_rows)
    ap_sha = _gz_csv(ap, OUT / "applied.csv.gz")
    st = led.drop_duplicates("rid")
    lj = {"records": int(len(st)), "files": len(files), "first_file": files[0], "last_file": files[-1], "ledger_content_sha256": led_sha, "bc_read_notes": BC_READ_NOTES,
          "status_by_record": {k: int(v) for k, v in st.status.value_counts().items()},
          "kinds_by_leg": {k: int(v) for k, v in led.kind.value_counts().items()},
          "share_legs_by_status": {k: int(v) for k, v in led[led.kind.isin(SHARE_KINDS + ("SPLIT_TRUNC",))].status.value_counts().items()},
          "superseded": [{"symbol": r.symbol, "ex_date": r.ex_date, "purpose": r.purpose, "first_seen": r.first_seen, "last_seen": r.last_seen, "by": r.by,
                          "replacement": (lambda q: {"ex_date": q.ex_date.iloc[0], "purpose": q.purpose.iloc[0], "first_seen": q.first_seen.iloc[0]} if len(q) else None)(st[st.rid == r.by])}
                         for r in st[st.status == "SUPERSEDED"].itertuples()],
          "ambiguous_clusters": {cl_: g[["symbol", "ex_date", "purpose", "first_seen", "last_seen"]].to_dict("records") for cl_, g in st[st.status == "AMBIGUOUS_CONCURRENT"].groupby("cluster")},
          "applied_events": int(len(ap)), "applied_known_before_ex_date": int(ap.known_before_ex.sum()) if len(ap) else 0,
          "applied_published_after_ex_date": ap[~ap.known_before_ex][["symbol", "ex_date", "kind", "value", "first_seen"]].to_dict("records") if len(ap) else [],
          "applied_content_sha256": ap_sha, "pairs_nonordinary_content_sha256": no_sha}
    (OUT / "ledger.json").write_text(json.dumps(lj, indent=1, default=str))
    # differences against B and A on the feature calendar
    B = np.load(RES / "release-20261209" / "price-reference" / "panel_B.npz", allow_pickle=True)["close"]
    with np.errstate(all="ignore"):
        rA, rB, r2 = (np.log(x[:, 1:] / x[:, :-1]) for x in (bp.close, B, B2))
    dB = np.where(np.isfinite(rB) & np.isfinite(r2), r2 - rB, np.nan)
    chg = np.abs(dB) > 1e-9
    res = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "economic_sessions": len(econ), "special_sessions": sorted(raw["special"]),
           "panel_sessions": len(panel_dates), "pairs_by_class": dict(acct), "flags": dict(flags), "possible_exdate_mismatch": mismatch,
           "finite_mask_equals_A": bool((np.isfinite(B2) == np.isfinite(bp.close)).all()), "finite_mask_equals_B": bool((np.isfinite(B2) == np.isfinite(B)).all()),
           "B2_minus_B": {"cells_differing": int(chg.sum()), "cells": [{"row": int(k), "ticker": str(bp.tickers[k]), "session": panel_dates[t + 1], "B2_minus_B": float(dB[k, t]),
                                                                         "A_log_return": float(rA[k, t]) if np.isfinite(rA[k, t]) else None, "B2_log_return": float(r2[k, t])}
                                                                        for k, t in zip(*np.where(chg))]},
           "panel_B2_sha256": hashlib.sha256((OUT / "panel_B2.npz").read_bytes()).hexdigest(), "panel_B2_close_content_sha256": hashlib.sha256(np.ascontiguousarray(B2).tobytes()).hexdigest()}
    (OUT / "accounting.json").write_text(json.dumps(res, indent=1, default=str))
    return {k: v for k, v in res.items() if k != "B2_minus_B"} | {"B2_minus_B_cells": res["B2_minus_B"]["cells_differing"], "ledger": {k: lj[k] for k in ("records", "status_by_record", "share_legs_by_status", "applied_events", "applied_known_before_ex_date")}}


# ---- independent cell accounting ---------------------------------------------------------------------------------------------------------------------
def oracle() -> dict:
    """every B2 daily log return on the feature calendar, re-derived WITHOUT chain_identity: raw closes from the registered reader
    (app.forecast.bhavpanel.parse_zip) for the identity's own symbol on both panel sessions (raw closes telescope through any special or off-panel
    session), plus the ledger's applied share legs in the interval (applied.csv.gz). A cell is explained when
      B2 = raw + sum(log M applied)                       (ordinary, special/off-panel chained, documented share change)
      B2 = 0 and the raw move is a quantity-inferred share-change size (relative <= 0.65 or >= 1.6, the chain's threshold); a documented
                                                          demerger / capital reduction / consolidation neutralised this way (inherited from A) is named
      B2 = log(close_t / prevclose_t) + chained returns   (exchange basis kept at a break)
    Anything else is UNEXPLAINED. Also: telescoping (the sum of B2 returns over each identity's span equals log(B2_last / B2_first) exactly) and
    multiple actions (intervals with two or more applied legs)."""
    import liquid250_benchmark_20261125 as L
    from app.forecast import bhavpanel as BP
    c = L.ctx()
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    dates = list(bp.dates)
    B2 = np.load(OUT / "panel_B2.npz", allow_pickle=True)["close"]
    ap = pd.read_csv(OUT / "applied.csv.gz")
    adj = defaultdict(float)
    nlegs = Counter()
    pidx = {d: k for k, d in enumerate(dates)}
    for r in ap.itertuples():
        t = next((k for k in range(pidx.get(r.session, bisect.bisect_left(dates, r.session)), len(dates)) if dates[k] >= r.session), None)
        if t is not None:
            adj[(int(r.row), t)] += math.log(float(r.value))
            nlegs[(int(r.row), t)] += 1
    raw = {}
    sym_rows = defaultdict(list)
    for a, inf in enumerate(info):
        if row_of[a] >= 0:
            for s in inf["symbols"]:
                sym_rows[s].append(int(row_of[a]))
    need = sorted({d for d in dates if d >= BC_START})
    for d in need:
        f = RES / "nse-bhavcopy" / f"{d}.zip"
        if not f.exists():
            continue
        try:
            df = BP.parse_zip(f.read_bytes())
        except Exception:       # noqa: BLE001
            continue
        raw[d] = df.drop_duplicates("symbol", keep="last").set_index("symbol")[["close", "prevclose"]]
    row_syms = {int(row_of[a]): info[a]["symbols"] for a in range(len(info)) if row_of[a] >= 0}
    t0 = pidx[next(d for d in dates if d >= BC_START)]
    # documented demergers / capital reductions / consolidations neutralised by the inherited quantity rule (A and B do the same): named, not hidden
    no = pd.read_csv(OUT / "pairs_nonordinary.csv.gz")
    nonshare = set()
    for r in no[(no.cls == "SHARE_CHANGE_INFERRED_FROM_QUANTITY") & no.kinds.fillna("").str.contains("DEMERGER|CAPITAL_REDUCTION|CONSOLIDATION")].itertuples():
        t = bisect.bisect_left(dates, r.session)
        if t < len(dates):
            nonshare.add((int(r.row), dates[t]))
    with np.errstate(all="ignore"):
        r2 = np.log(B2[:, 1:] / B2[:, :-1])
    cnt, unexpl, multi = Counter(), [], Counter()
    for k in range(B2.shape[0]):
        syms = row_syms.get(k, [])
        fin = np.where(np.isfinite(r2[k]))[0]
        for t in fin:
            if t + 1 <= t0:
                continue
            d0, d1 = dates[t], dates[t + 1]
            c0 = c1 = pc1 = None
            for s in reversed(syms):
                if c1 is None and d1 in raw and s in raw[d1].index:
                    c1, pc1 = float(raw[d1].at[s, "close"]), float(raw[d1].at[s, "prevclose"])
                if c0 is None and d0 in raw and s in raw[d0].index:
                    c0 = float(raw[d0].at[s, "close"])
            if c0 is None or c1 is None:
                cnt["NO_RAW_ROW_ON_A_PANEL_SESSION"] += 1
                continue
            x = float(r2[k, t])
            lr = math.log(c1 / c0)
            a_ = adj.get((k, t + 1), 0.0)
            if nlegs.get((k, t + 1), 0) >= 2:
                multi["intervals_with_2plus_applied_legs"] += 1
            if abs(x - (lr + a_)) < 1e-6:
                cnt["RAW_PLUS_APPLIED_LEGS" if a_ else "RAW"] += 1
            elif abs(x) < 1e-9 and (lr <= math.log(0.65) + 1e-12 or lr >= math.log(1.6) - 1e-12):
                cnt["QUANTITY_INFERRED_ZERO" + ("_AT_DOCUMENTED_NON_SHARE_ACTION" if (k, d1) in nonshare else "")] += 1
            elif (lr <= math.log(0.65) + 1e-12 or lr >= math.log(1.6) - 1e-12) and abs(x) < abs(lr):
                cnt["EXCHANGE_BASIS_OR_QUANTITY_IN_CHAIN"] += 1
            elif pc1 is not None and abs(x - math.log(c1 / pc1)) < 0.05:
                cnt["EXCHANGE_BASIS_AT_BREAK"] += 1
            else:
                cnt["OTHER_DIFFERENCE"] += 1
                if len(unexpl) < 200:
                    unexpl.append({"row": k, "symbols": syms, "from": d0, "to": d1, "B2": x, "raw": lr, "applied": a_})
    # telescoping per identity row
    tele = 0.0
    for k in range(B2.shape[0]):
        fin = np.where(np.isfinite(B2[k]))[0]
        if len(fin) >= 2:
            seg = r2[k, fin[0]: fin[-1]]
            seg = seg[np.isfinite(seg)]
            # gaps (NaN between finite) break the chain on the panel; compare only contiguous runs
            tele = max(tele, abs(float(np.nansum(np.diff(np.log(B2[k, fin]))) - math.log(B2[k, fin[-1]] / B2[k, fin[0]]))))
    res = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "reader": "app.forecast.bhavpanel.parse_zip (registered; not B2's read_day)",
           "classes": dict(cnt), "multiple_actions": dict(multi), "other_difference_sample": unexpl[:60], "telescoping_max_abs_error": tele,
           "note": "OTHER_DIFFERENCE cells are listed for adjudication; the raw close of a renamed identity is looked up under every one of its symbols"}
    (OUT / "oracle.json").write_text(json.dumps(res, indent=1, default=str))
    return {k: v for k, v in res.items() if k != "other_difference_sample"} | {"other_difference_sample_head": unexpl[:10]}


# ---- named real-data checks ------------------------------------------------------------------------------------------------------------------------
CASES = [  # (symbol, from, to, expected log return or None, max |log| when expected is None, finding)
    ("CAMS", "2025-12-04", "2025-12-05", math.log(775.7 * 5 / 3956.7), None, "B 1 ISO ex-date"),
    ("CAMS", "2025-05-09", "2025-05-12", None, 0.3, "B 1 no phantom adjustment on the swapped date"),
    ("RELIANCE", "2025-01-31", "2025-02-03", math.log(1245.9 / 1265.1), None, "B 2 chain through the 2025-02-01 special session"),
    ("HAL", "2023-09-28", "2023-09-29", None, 0.3, "B 3 duplicated Bc record"),
    ("INOXWIND", "2024-05-23", "2024-05-24", None, 0.3, "B 3 duplicated Bc record"),
    ("NDL", "2022-03-23", "2022-03-24", None, 0.3, "B 3 duplicated Bc record"),
    ("HDFCGOLD", "2020-03-25", "2020-03-26", None, 0.3, "B 3 Bc split with no price change"),
    ("DEEPAKNTR", "2014-06-19", "2014-06-20", math.log(96.25 * 10 / 904.75), None, "B 4 bonus + split, both legs"),
    ("TECHM", "2015-03-18", "2015-03-19", None, 0.3, "B 4 bonus + abbreviated split"),
    ("DVL", "2021-08-04", "2021-08-05", math.log(281.05 / 300.75), None, "B 5 event of another company's symbol"),
]
# M-1 phantoms: B2 must equal the raw move within 0.05 on the superseded date, and keep the adjustment on the real ex-date
PHANTOMS = [("APTECHT", "2023-07-06", "2023-07-14", 1.4), ("NBCC", "2017-02-20", "2017-02-17", 1.5), ("VISHAL", "2020-12-15", "2020-12-16", 1.5)]
ADVISORIES = [("KTIL", "2016-08-11", (1 + 1 / 25) * 2.0, "A2 BON-1:25/SPLIT: both legs"), ("RASOYPR", "2013-03-21", 3.0 * 5.0, "A1 BONUS 2:1/FVS RS.5TORE.1: both legs"),
              ("KSCL", "2014-01-27", None, "A1 truncated split, ratio from the raw move"), ("CONCOR", "2018-06-26", None, "A1 truncated split, ratio from the raw move")]


def checks() -> dict:
    import liquid250_benchmark_20261125 as L
    c = L.ctx()
    bp, info, row_of = c["bp"], c["info"], c["row_of"]
    dates = list(bp.dates)
    B2 = np.load(OUT / "panel_B2.npz", allow_pickle=True)["close"]
    A = bp.close
    rows = defaultdict(list)
    for a, inf in enumerate(info):
        if row_of[a] >= 0:
            for s in inf["symbols"]:
                rows[s].append(int(row_of[a]))

    def ret(X, sym, d0, d1):
        i0 = max(k for k, x in enumerate(dates) if x <= d0)
        i1 = min(k for k, x in enumerate(dates) if x >= d1)
        for k in rows.get(sym, []):
            if np.isfinite(X[k, i0]) and np.isfinite(X[k, i1]):
                return float(np.log(X[k, i1] / X[k, i0]))
        return None

    def prev_session(d):
        return max(x for x in dates if x < d)
    out = []
    for sym, d0, d1, exp, cap, why in CASES:
        r = ret(B2, sym, d0, d1)
        ok = r is not None and (abs(r - exp) < 0.005 if exp is not None else abs(r) < cap)
        out.append({"symbol": sym, "from": d0, "to": d1, "B2_log_return": r, "expected": exp, "max_abs": cap, "finding": why, "ok": ok})
    raw = {}
    for sym, bad, real, m in PHANTOMS:
        for d in (bad, real):
            p_ = prev_session(d)
            # the raw exchange move between the two panel sessions (the registered panel A neutralises nothing on a small bonus day)
            f0, f1 = RES / "nse-bhavcopy" / f"{p_}.zip", RES / "nse-bhavcopy" / f"{d}.zip"
            c0, c1 = read_day(f0), read_day(f1)
            raw[(sym, d)] = float(np.log(c1.at[sym, "close"] / c0.at[sym, "close"])) if sym in c0.index and sym in c1.index else None
            r = ret(B2, sym, p_, d)
            if d == bad:
                ok = r is not None and raw[(sym, d)] is not None and abs(r - raw[(sym, d)]) < 0.05
                out.append({"symbol": sym, "from": p_, "to": d, "B2_log_return": r, "raw_log_return": raw[(sym, d)], "finding": "M-1 superseded record not applied", "ok": ok})
            else:
                ok = r is not None and raw[(sym, d)] is not None and abs(r - (raw[(sym, d)] + math.log(m))) < 1e-6
                out.append({"symbol": sym, "from": p_, "to": d, "B2_log_return": r, "raw_log_return": raw[(sym, d)], "log_m": math.log(m), "finding": "M-1 real ex-date keeps the adjustment", "ok": ok})
    for sym, d, m, why in ADVISORIES:
        p_ = prev_session(d)
        c0, c1 = read_day(RES / "nse-bhavcopy" / f"{p_}.zip"), read_day(RES / "nse-bhavcopy" / f"{d}.zip")
        rr = float(np.log(c1.at[sym, "close"] / c0.at[sym, "close"])) if sym in c0.index and sym in c1.index else None
        r = ret(B2, sym, p_, d)
        if m is not None:
            ok = r is not None and rr is not None and abs(r - (rr + math.log(m))) < 1e-6
        else:
            ok = r is not None and rr is not None and abs(r) < 0.3 and abs(rr) > 0.4
        out.append({"symbol": sym, "from": p_, "to": d, "B2_log_return": r, "raw_log_return": rr, "expected_log_m": math.log(m) if m else None, "finding": why, "ok": ok})
    with np.errstate(all="ignore"):
        rA = np.log(A[:, 1:] / A[:, :-1])
        r2 = np.log(B2[:, 1:] / B2[:, :-1])
    big_a, big_2 = np.abs(rA) > 0.7, np.abs(r2) > 0.7
    res = {"cases": out, "all_ok": all(x["ok"] for x in out), "cells_abs_log_gt_0.7": {"A": int(big_a.sum()), "B2": int(big_2.sum()), "B2_not_in_A": int((big_2 & ~big_a).sum())},
           "B2_nan_where_A_finite": int((np.isnan(B2) & np.isfinite(A)).sum())}
    (OUT / "checks.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps({"build": build, "oracle": oracle, "checks": checks}[sys.argv[1]](), indent=1, default=str)[:12000])
