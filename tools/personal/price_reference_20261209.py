#!/usr/bin/env python3
"""Independent price-return reconstruction (release directive of 9 Dec 2026, Part IV ss9-12). A RESEARCH representation, isolated: it never writes
into nse-bhavcopy/, history-max or any registered input; output under research/release-20261209/price-reference/.

Three clocks, kept apart:
  economic sessions     every session the exchange traded: the held daily files PLUS the 19 special sessions recovered into
                        research/special-sessions-20261209/ (Muhurat, Budget-day and DR-test sessions; census.json)
  feature observations  the registered panel calendar (A1's provider-index sessions; unchanged: windows keep their lengths)
  executable sessions   regular sessions (tradingcal); the H20 target is NOT touched here

Price relative of an identity from its previous traded economic session p to session t (own reader, raw CLOSE only):
      R_t = CLOSE_t * M_t / CLOSE_p        M_t = share multiplier of every split/bonus whose ex-date is in (p, t]
  split 'FV ... FROM RS a TO RS b'  -> M = a / b        bonus 'BONUS x:y' (x new per y held) -> M = (x + y) / y
  Rights, demergers, capital reductions and consolidations are NOT price-neutral share changes with a known ratio here: kept as RESOLVED_ECONOMIC
  (rights: the price move is real under a price-return convention) or UNRESOLVED (demerger / reduction / unparsed), counted, never adjusted.
  Cash dividends are NOT added (price-return target). The exchange's PREVCLOSE is used ONLY as an accounting check: PREVCLOSE_t must equal CLOSE_p;
  every break is classified (the held exchange files do NOT re-base PREVCLOSE on ex-dates: verified on TATASTEEL 2022-07-28, INFY 2018-09-04,
  BAJFINANCE 2025-06-16, RELIANCE 2024-10-28).
Adjusted close on the feature calendar: cumulative product of R over economic sessions, sampled at panel sessions, so a special session's price change
enters the next regular observation without adding an observation.

    price_reference_20261209.py build        -> price-reference/{events.csv.gz, accounting.json, panel_B.npz, attribution.json}"""
from __future__ import annotations

import datetime as dt
import io
import json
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
OUT = RES / "release-20261209" / "price-reference"
SPECIAL = RES / "special-sessions-20261209"
BC_START = "2011-11-01"          # first held corporate-action (Bc) file: before it B keeps the registered returns (NOT_COVERED)
_U = {"TckrSymb": "symbol", "SctySrs": "series", "OpnPric": "open", "HghPric": "high", "LwPric": "low", "ClsPric": "close", "PrvsClsgPric": "prevclose", "TtlTradgVol": "qty", "ISIN": "isin"}
_O = {"SYMBOL": "symbol", "SERIES": "series", "OPEN": "open", "HIGH": "high", "LOW": "low", "CLOSE": "close", "PREVCLOSE": "prevclose", "TOTTRDQTY": "qty", "ISIN": "isin"}
SPLIT = re.compile(r"(?:FV\s*SPLI?T|FVSPLT|FV\s*SPL\b|FACE\s*VALUE\s*SPLIT|SUB-?DIVISION|\bSPLIT\b)[^0-9]*?(?:FRM|FROM)?\s*-?\s*(?:RS|RE)?\.?\s*([\d.]+)\s*/?-?\s*(?:PER\s*SHARE)?\s*(?:TO|-)\s*(?:RS|RE)?\.?\s*([\d.]+)")
SHARE_WORDS = re.compile(r"SPLI?T|FVSPLT|FV\s*SPL\b|SUB-?DIVISION|\bBON(?:US)?\b")
BONUS = re.compile(r"\bBON(?:US)?(?=[\s\d])\s*([\d]+)\s*:\s*([\d]+)")
OTHER = (("RIGHTS", re.compile(r"\bRIGHTS?\b")), ("DEMERGER", re.compile(r"DEMERG")), ("CAPITAL_REDUCTION", re.compile(r"CAPITAL\s*REDUC|REDUCTION OF CAPITAL")),
         ("CONSOLIDATION", re.compile(r"CONSOLIDAT")))


def parse_purpose(p: str) -> list[tuple[str, float | None]]:
    """[(kind, multiplier)] for one PURPOSE text; SPLDIV (special dividend) is never a split."""
    raw = str(p).upper()
    u = re.sub(r"(?<!FV )(?<!FV)(SPL\s*DIV|SPLDIV|\bSPL\s*RS|\bSPL\s*RE|\+SPL)", " DIVIDEND ", raw)        # special dividends never read as splits
    out = []
    for a, b in SPLIT.findall(raw):
        a, b = float(a), float(b)
        if a > 0 and b > 0 and a != b:
            out.append(("SPLIT", a / b))
    for x, y in BONUS.findall(u):
        x, y = float(x), float(y)
        if x > 0 and y > 0:
            out.append(("BONUS", (x + y) / y))
    # a share-change text whose legs did not all parse is UNRESOLVED (never a partial multiplier)
    n_split = len(re.findall(r"SPLI?T|FVSPLT|FV\s*SPL\b|SUB-?DIVISION", u))
    n_bonus = len(re.findall(r"\bBON(?:US)?(?=[\s\d:/]|$)", u))
    got_s, got_b = sum(1 for k, _ in out if k == "SPLIT"), sum(1 for k, _ in out if k == "BONUS")
    if (n_split and not got_s) or (n_bonus and not got_b):
        return [("UNRESOLVED", None)]
    if not out:
        for k, rx in OTHER:
            if rx.search(u):
                out.append((k, None))
    return out


def corporate_events() -> pd.DataFrame:
    """distinct (symbol, ex_date, purpose) from every held Bc file, parsed; ISO and dd-Mon-yyyy / dd/mm/yyyy ex-dates."""
    rows = []
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        try:
            df = pd.read_csv(f, dtype=str)
        except (ValueError, OSError):
            continue
        df.columns = [c.strip().upper() for c in df.columns]
        if not {"SYMBOL", "EX_DT", "PURPOSE"} <= set(df.columns):
            continue
        sub = df[df.PURPOSE.str.upper().str.contains(r"SPL|SPLIT|BONUS|BON |RIGHT|DEMERG|REDUC|CONSOLID|SUB-?DIV", regex=True, na=False)]
        for s, e, p in zip(sub.SYMBOL, sub.EX_DT, sub.PURPOSE):
            rows.append((str(s).strip(), str(e).strip(), str(p).strip()))
    ev = pd.DataFrame(sorted(set(rows)), columns=["symbol", "ex_raw", "purpose"])
    def _ex(x: str):
        for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y"):
            try:
                return dt.datetime.strptime(x.strip(), fmt).date().isoformat()
            except ValueError:
                continue
        return None
    ev["ex_date"] = ev.ex_raw.map(_ex)                          # each format explicitly; never day-first on ISO dates (review M, finding 1)
    ev = ev[ev.ex_date.notna() & ev.ex_date.astype(str).str.match(r"^\d{4}-\d{2}-\d{2}$")].copy()      # an unparseable ex-date is dropped (counted in accounting.json)
    parsed = ev.purpose.map(parse_purpose)
    ev = ev.assign(parsed=parsed).explode("parsed")
    ev = ev[ev.parsed.notna()]
    ev["kind"] = ev.parsed.map(lambda x: x[0])
    ev["multiplier"] = ev.parsed.map(lambda x: x[1])
    return ev.drop(columns=["parsed"]).drop_duplicates(["symbol", "ex_date", "kind", "multiplier"]).reset_index(drop=True)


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
    return df.drop_duplicates("symbol", keep="last").set_index("symbol")[["close", "prevclose", "qty", "isin"]]


def build() -> dict:
    import liquid250_benchmark_20261125 as L
    OUT.mkdir(parents=True, exist_ok=True)
    c = L.ctx()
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
    close, prev, qty = np.full((len(sidx), E), np.nan), np.full((len(sidx), E), np.nan), np.full((len(sidx), E), np.nan)
    isin = np.full((len(sidx), E), "", dtype=object)
    for j, d in enumerate(econ):
        try:
            f = read_day(files[d])
        except (zipfile.BadZipFile, KeyError, ValueError, OSError):
            continue
        f = f[f.index.isin(sidx)]
        k = np.array([sidx[s] for s in f.index], int)
        close[k, j], prev[k, j], qty[k, j], isin[k, j] = f.close.to_numpy(), f.prevclose.to_numpy(), f.qty.to_numpy(), f["isin"].to_numpy()
    ev = corporate_events()
    ev["multiplier"] = ev.multiplier.map(lambda x: None if x is None or (isinstance(x, float) and not np.isfinite(x)) else float(x))
    ev.to_csv(OUT / "events.csv.gz", index=False, compression="gzip")
    evd = defaultdict(list)
    for r in ev.itertuples():
        evd[r.symbol].append((r.ex_date, r.kind, r.multiplier))
    pidx = {d: k for k, d in enumerate(panel_dates)}
    on_panel = np.array([d in pidx for d in econ])
    N = len(bp.tickers)
    B = np.full((N, len(panel_dates)), np.nan)
    acct, attrib, break_days = Counter(), Counter(), Counter()
    breaks = []
    isin_owner = defaultdict(set)
    for a_, inf in enumerate(info):
        for x in inf.get("isins") or []:
            isin_owner[x].add(a_)
    for a in range(len(info)):
        k_row = int(row_of[a])
        if k_row < 0:
            continue
        # one identity: the row of the first of its symbols that traded each economic session
        cl, pv, qt, sym_at = np.full(E, np.nan), np.full(E, np.nan), np.full(E, np.nan), [None] * E
        for s in info[a]["symbols"]:
            r_ = sidx[s]
            ok_isin = np.array([(not x) or (a in isin_owner.get(x, {a})) for x in isin[r_]], bool)   # a row whose ISIN belongs to ANOTHER identity never enters
            m = np.isfinite(close[r_]) & ~np.isfinite(cl) & ok_isin
            cl[m], pv[m], qt[m] = close[r_][m], prev[r_][m], qty[r_][m]
            for j in np.where(m)[0]:
                sym_at[j] = s
        held = np.where(np.isfinite(cl))[0]
        if len(held) < 2:
            continue
        # restrict to the panel row's span (production identities are streams; never chain across a gap the panel did not)
        span = np.isfinite(bp.close[k_row])
        first, last = panel_dates[int(np.argmax(span))], panel_dates[len(span) - 1 - int(np.argmax(span[::-1]))]
        # stay on the identity's own rows: on a panel session only where the registered panel holds this identity (a reused symbol of another
        # company never enters); off-panel economic sessions (special, provider-missing) are kept inside the span
        held = np.array([j for j in held if first <= econ[j] <= last and (not on_panel[j] or econ[j] in special or np.isfinite(bp.close[k_row, pidx[econ[j]]]))], int)
        if len(held) < 2:
            continue
        lvl = np.full(E, np.nan)
        lvl[held[0]] = 1.0
        events = sorted({(s,) + e for s in info[a]["symbols"] for e in evd.get(s, ())}, key=lambda e: (e[1], e[2], -1.0 if e[3] is None else float(e[3])))
        for pos, (p_, t_) in enumerate(zip(held[:-1], held[1:])):
            mult, kinds, mults = 1.0, [], []
            for (s_ev, exd, kind, mul) in events:
                if econ[p_] < exd <= econ[t_] and s_ev in (sym_at[t_], sym_at[p_]):      # the event of the symbol this identity traded under then
                    kinds.append(kind)
                    if mul is not None and kind in ("SPLIT", "BONUS") and (kind, mul) not in mults:
                        mult *= mul                                  # a duplicated record (same kind AND multiplier in the same interval) counts once
                    mults.append((kind, mul))
            # accounting check: the exchange's PREVCLOSE against the previous traded close (no re-basing expected)
            same = abs(pv[t_] - cl[p_]) <= 0.005 + 1e-9 * cl[p_]
            prior = qt[held[max(0, pos - 19): pos + 1]]                # the identity's previous 20 traded rows (incl. p)
            medq = float(np.median(prior)) if len(prior) >= 10 else np.nan
            raw_rel = cl[t_] / cl[p_]
            confirmed = mult != 1.0 and abs(np.log(raw_rel) + np.log(mult)) < np.log(1.6)    # the raw price move must show the share change
            sig = (raw_rel <= 0.65 or raw_rel >= 1.6) and np.isfinite(medq) and medq > 0 and abs(np.log(qt[t_] / medq) - np.log(1.0 / raw_rel)) < np.log(1.6)
            if any(k in ("SPLIT", "BONUS") for k in kinds) and confirmed:
                rel = cl[t_] * mult / cl[p_]                          # documented AND price-confirmed share-count change: adjust by its parsed ratio
                acct["SHARE_CHANGE_BC_CONFIRMED"] += 1
            elif any(k in ("SPLIT", "BONUS", "UNRESOLVED") for k in kinds) and not sig:
                acct["SHARE_CHANGE_BC_NOT_CONFIRMED_BY_PRICE (unadjusted)"] += 1
                rel = cl[t_] / cl[p_] if same else cl[t_] / pv[t_]
            elif sig:
                rel = 1.0                                             # share change inferred from traded quantity (no Bc record): no return that day
                acct["SHARE_CHANGE_INFERRED_FROM_QUANTITY (no price-confirmed Bc record)"] += 1
            elif same:
                rel = cl[t_] / cl[p_]
            else:
                rel = cl[t_] / pv[t_]                                 # unexplained break: keep the exchange's own basis (as the registered panel), flagged
            lvl[t_] = lvl[p_] * rel
            gap_special = any(econ[j] in special for j in range(p_ + 1, t_))
            if same:
                acct["PREVCLOSE_EQUALS_PREVIOUS_CLOSE"] += 1
            elif kinds:
                acct["BREAK_AT_CORPORATE_ACTION:" + "+".join(sorted(set(kinds)))] += 1
            elif t_ - p_ > 1:
                acct["BREAK_AFTER_MISSING_SESSIONS"] += 1
            else:
                acct["BREAK_UNEXPLAINED"] += 1
                break_days[econ[t_]] += 1
                if len(breaks) < 200:
                    breaks.append({"symbol": sym_at[t_], "session": econ[t_], "prevclose": float(pv[t_]), "previous_close": float(cl[p_])})
            if not same and gap_special:
                acct["  of which a special session lies between"] += 1
        keep = [j for j in held if on_panel[j] and np.isfinite(bp.close[k_row, pidx[econ[j]]])]
        cols = [pidx[econ[j]] for j in keep]
        vals = lvl[keep]
        A_row = bp.close[k_row]
        t0 = next((c_ for c_, v_ in zip(cols, vals) if panel_dates[c_] >= BC_START and np.isfinite(A_row[c_]) and np.isfinite(v_)), None)
        if t0 is None:
            B[k_row] = A_row                                      # never inside Bc coverage: the registered series (NOT_COVERED)
            continue
        l0 = vals[cols.index(t0)]
        B[k_row, :t0] = A_row[:t0]
        for c_, v_ in zip(cols, vals):
            if c_ >= t0:
                B[k_row, c_] = A_row[t0] * v_ / l0
    # attribution: compare daily log returns A (registered panel) vs B on the feature calendar
    with np.errstate(all="ignore"):
        rA = np.log(bp.close[:, 1:] / bp.close[:, :-1])
        rB = np.log(B[:, 1:] / B[:, :-1])
    both = np.isfinite(rA) & np.isfinite(rB)
    d = np.where(both, rB - rA, np.nan)
    sp_next = np.zeros(len(panel_dates), bool)
    off_next = np.zeros(len(panel_dates), bool)                      # a HELD regular file whose session is not on the provider-index panel calendar
    off_panel = sorted(d_ for d_ in regular if d_ >= panel_dates[0] and d_ not in pidx)
    for s_list, flag in ((special, sp_next), (off_panel, off_next)):
        for s in s_list:
            nxt = next((k for k, x in enumerate(panel_dates) if x > s), None)
            if nxt is not None:
                flag[nxt] = True
    ev_days = defaultdict(set)
    for r in ev.itertuples():
        if r.multiplier is not None and np.isfinite(r.multiplier):
            ev_days[r.symbol].add(r.ex_date)
    row_syms = {int(row_of[a_]): info[a_]["symbols"] for a_ in range(len(info)) if row_of[a_] >= 0}
    big = np.abs(d) > 1e-9
    for k, t in zip(*np.where(big)):
        dd = panel_dates[t + 1]
        if sp_next[t + 1]:
            attrib["SPECIAL_SESSION_RESTORED"] += 1
        elif off_next[t + 1]:
            attrib["OFF_PANEL_REGULAR_SESSION_RESTORED (CLOCKFIX class)"] += 1
        elif any(panel_dates[t] < x <= dd for s_ in row_syms.get(int(k), ()) for x in ev_days.get(s_, ())):     # every symbol of the identity (review M, 6)
            attrib["CORPORATE_ACTION_ADJUSTED"] += 1
        else:
            attrib["OTHER"] += 1
    np.savez_compressed(OUT / "panel_B.npz", close=B, dates=np.array(panel_dates), tickers=np.array(bp.tickers))
    res = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "economic_sessions": E, "special_sessions": sorted(special),
           "panel_sessions": len(panel_dates), "events": {k: int(v) for k, v in ev.kind.value_counts().items()},
           "accounting": dict(acct), "unexplained_breaks_by_session": dict(break_days.most_common()), "unexplained_breaks_sample": breaks[:50],
           "off_panel_regular_sessions": off_panel,
           "return_cells_compared": int(both.sum()), "return_cells_differing": int(big.sum()), "attribution": dict(attrib),
           "abs_log_diff_quantiles": {q: float(np.nanquantile(np.abs(d[big]), q)) for q in (0.5, 0.9, 0.99)} if big.any() else {}}
    (OUT / "accounting.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps({"build": build}[sys.argv[1]](), indent=1, default=str)[:6000])
