#!/usr/bin/env python3
"""Independent payoff oracle for share-count corporate actions (acceptance evidence for RANGE_IV_v1 amendment 1, 8 Dec 2026).

It does NOT parse any ratio from the corporate-action text and does not call the scorer's parser: the expected multiplier comes from PRICES. The
exchange's PREVCLOSE is NOT re-based on an ex-date (checked: RELIANCE bonus 1:1 ex 2024-10-28 has CLOSE(t-1)/PREVCLOSE(t) = 1.000), so the oracle reads
the raw overnight gap on the ex-date t:
    gap = CLOSE(t-1) / OPEN(t)  = share multiplier x (1 + overnight move)
A scorer multiplier m AGREES when |log(gap / m)| <= 0.15 and the gap is closer to m than to 1 (an overnight move beyond 15% on top of a share change is
rare; price bands are 2-20%); WEAK_EVIDENCE when m and 1 are within 0.30 in log (e.g. a 1:4 bonus, 1.25): the gap cannot separate them reliably.
Events are found by keyword only (split / bonus / consolidation words in the Bc PURPOSE, any date layout, read by this module's own date rules), one
per (symbol, ex-date). Only ex-dates <= CUTOFF are used: CUTOFF is the session before the first RANGE_IV_v1 entry (pilot entry 2026-11-25), so no
price inside any issued RANGE_IV / STACK / REV window is read.

For each event the scorer under test is evaluated on the one-session window (t-1, t] and classified:
    AGREE              resolved, and the gap on the listed ex-date matches the multiplier
    AGREE_DATE_OFFSET  the multiplier matches the gap of a session within 5 of the listed ex-date (a revised or mis-stated ex-date in the Bc file):
                       right over a 20-session window unless the listed and the true date fall on opposite sides of a window boundary
    WEAK_EVIDENCE      the multiplier is within 0.30 log of 1: the gap cannot separate it from no event
    DISAGREE           resolved, and no session within 5 shows the multiplier
    UNRESOLVED   the scorer declined (recorded and excluded from the loss under the registered target)
    NO_BAR       the symbol has no exchange bar on t-1 or t (renamed, suspended): not testable here

    payoff_oracle.py run      -> private research range-iv-amendment-20261208/oracle.json (+ disagreements.csv)"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "range-iv-amendment-20261208"
CUTOFF = "2026-11-24"
TOL = 0.15                          # log distance
KEYWORD = re.compile(r"SPLT|SPLIT|BONUS|\bBON\s*\d|CONSOLIDAT", re.I)
_DATE_RULES = ((re.compile(r"^(\d{2})/(\d{2})/(\d{4})$"), ("d", "m", "y")), (re.compile(r"^(\d{4})-(\d{2})-(\d{2})$"), ("y", "m", "d")),
               (re.compile(r"^(\d{2})-(\d{2})-(\d{4})$"), ("d", "m", "y")), (re.compile(r"^(\d{2})-([A-Za-z]{3})-(\d{4})$"), ("d", "b", "y")))
_MON = {m: i + 1 for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}


def own_date(v: str) -> str | None:
    """this module's own date reader (independent of exdate.py)."""
    v = str(v).strip()
    for rx, order in _DATE_RULES:
        m = rx.match(v)
        if m:
            parts = dict(zip(order, m.groups()))
            mon = _MON.get(parts["b"].upper()) if "b" in parts else int(parts["m"])
            try:
                return dt.date(int(parts["y"]), mon, int(parts["d"])).isoformat()
            except (TypeError, ValueError):
                return None
    return None


def events(cutoff: str = CUTOFF) -> pd.DataFrame:
    rows = []
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        try:
            bc = pd.read_csv(f, dtype=str, engine="python", on_bad_lines="skip").fillna("")
        except Exception:   # noqa: BLE001
            continue
        bc.columns = [c.strip() for c in bc.columns]
        if not {"SYMBOL", "EX_DT", "PURPOSE"} <= set(bc.columns):
            continue
        hit = bc[bc["PURPOSE"].str.contains(KEYWORD)]
        for s, ex, p in zip(hit["SYMBOL"], hit["EX_DT"], hit["PURPOSE"]):
            d = own_date(ex)
            if d and d <= cutoff:
                rows.append((s.strip(), d, re.sub(r"\s+", " ", p).strip()))
    ev = pd.DataFrame(rows, columns=["symbol", "ex", "purpose"])
    return ev.groupby(["symbol", "ex"], as_index=False).agg(purposes=("purpose", lambda x: " | ".join(sorted(set(x)))))


_CM: dict = {}


def cm(d: str) -> pd.DataFrame | None:
    from app.forecast import bhavpanel as BP
    if d not in _CM:
        p = RES / "nse-bhavcopy" / f"{d}.zip"
        if not p.exists():
            _CM[d] = None
        else:
            df = BP.parse_zip(p.read_bytes())
            _CM[d] = df[df["series"].isin(["EQ", "BE", "BZ"])].drop_duplicates("symbol", keep="last").set_index("symbol")
    return _CM[d]


def classify(m: float, unres: bool, implied: float | None) -> str:
    import math
    if implied is None or not implied > 0:
        return "NO_BAR"
    if unres:
        return "UNRESOLVED"
    d_m, d_1 = abs(math.log(implied / m)), abs(math.log(implied))
    if m != 1.0 and abs(math.log(m)) < 2 * TOL:
        return "WEAK_EVIDENCE"
    return "AGREE" if d_m <= TOL and d_m <= d_1 else "DISAGREE"


def _memoise_v1_reads(RV) -> None:
    """the registered share_effect_v1 re-reads every Bc file per call (defect D6). For the oracle only, its pandas.read_csv is memoised (a copy per
    call): the registered code itself runs verbatim."""
    real = RV.pd.read_csv
    cache: dict = {}

    class _PD:
        def __getattr__(self, k):
            return getattr(pd, k)

        @staticmethod
        def read_csv(f, *a, **k):
            key = (str(f), repr(a), repr(sorted(k.items())))
            if key not in cache:
                try:
                    cache[key] = real(f, *a, **k)
                except Exception as e:      # noqa: BLE001
                    cache[key] = e
            if isinstance(cache[key], Exception):
                raise cache[key]
            return cache[key].copy()
    RV.pd = _PD()


def price_first(cutoff: str, sessions: list[str], RV) -> dict:
    """independent of any keyword: every equity Bc row with an ex-date <= cutoff whose raw overnight gap is beyond 1.45x / 0.69x while the scorer resolves
    the one-session window to multiplier 1 (a share change the scorer would miss)."""
    import math
    seen, out, n = set(), [], 0
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        try:
            bc = pd.read_csv(f, dtype=str, engine="python", on_bad_lines="skip").fillna("")
        except Exception:   # noqa: BLE001
            continue
        bc.columns = [c.strip() for c in bc.columns]
        if not {"SYMBOL", "EX_DT", "SERIES"} <= set(bc.columns):
            continue
        for s_, se, ex in zip(bc["SYMBOL"], bc["SERIES"], bc["EX_DT"]):
            d = own_date(ex)
            if not d or d > cutoff or se.strip() not in ("EQ", "BE", "BZ", "SM", "ST") or (s_.strip(), d) in seen or d not in sessions:
                continue
            seen.add((s_.strip(), d))
            prev = sessions[sessions.index(d) - 1]
            a, b = cm(prev), cm(d)
            s2 = s_.strip()
            if a is None or b is None or s2 not in a.index or s2 not in b.index or not float(b.loc[s2, "open"]) > 0:
                continue
            n += 1
            g = float(a.loc[s2, "close"]) / float(b.loc[s2, "open"])
            if abs(math.log(g)) > math.log(1.45):
                m, u = RV.share_effect_a1(s2, prev, d)
                if m == 1.0 and not u:
                    out.append({"symbol": s2, "ex": d, "gap": round(g, 4)})
    pd.DataFrame(out).to_csv(OUT / "price_first_missed.csv", index=False)
    return {"equity_ex_events_with_bars": n, "large_gap_resolved_to_one": len(out), "examples": out[:15]}


def run(cutoff: str = CUTOFF) -> dict:
    import range_iv_shadow as RV
    _memoise_v1_reads(RV)
    OUT.mkdir(parents=True, exist_ok=True)
    sessions = sorted(f.stem for f in (RES / "nse-bhavcopy").glob("2*.zip"))
    ev = events(cutoff)
    out = []
    for r in ev.itertuples():
        if r.ex not in sessions:
            out.append({"symbol": r.symbol, "ex": r.ex, "purposes": r.purposes, "implied": None, "v1": "NO_SESSION", "amended": "NO_SESSION"})
            continue
        prev = sessions[sessions.index(r.ex) - 1]
        a, b = cm(prev), cm(r.ex)
        implied = None
        if a is not None and b is not None and r.symbol in a.index and r.symbol in b.index and float(b.loc[r.symbol, "open"]) > 0:
            implied = float(a.loc[r.symbol, "close"]) / float(b.loc[r.symbol, "open"])
        m1, u1 = RV.share_effect_v1(r.symbol, prev, r.ex)
        m2, u2 = RV.share_effect_a1(r.symbol, prev, r.ex)
        c1, c2 = classify(m1, u1, implied), classify(m2, u2, implied)
        off = None
        if c2 == "DISAGREE" and m2 != 1.0:              # is the amended multiplier the gap of a NEARBY session (a revised / mis-stated ex-date)?
            k = sessions.index(r.ex)
            for j in range(max(1, k - 5), min(len(sessions), k + 6)):
                if j == k:
                    continue
                a2, b2 = cm(sessions[j - 1]), cm(sessions[j])
                if a2 is not None and b2 is not None and r.symbol in a2.index and r.symbol in b2.index and float(b2.loc[r.symbol, "open"]) > 0:
                    g = float(a2.loc[r.symbol, "close"]) / float(b2.loc[r.symbol, "open"])
                    if classify(m2, False, g) == "AGREE":
                        off = j - k
                        break
        out.append({"symbol": r.symbol, "ex": r.ex, "purposes": r.purposes, "implied": implied, "m_v1": m1, "u_v1": u1, "m_amended": m2, "u_amended": u2,
                    "v1": c1, "amended": ("AGREE_DATE_OFFSET" if off is not None else c2), "date_offset_sessions": off})
    df = pd.DataFrame(out)
    df.to_csv(OUT / "oracle_events.csv.gz", index=False)
    res = {"cutoff": cutoff, "tolerance": TOL, "events": int(len(df)), "first_ex": df.ex.min(), "last_ex": df.ex.max(),
           "v1": df.v1.value_counts().to_dict(), "amended": df.amended.value_counts().to_dict(),
           "transition": df.groupby(["v1", "amended"]).size().rename("n").reset_index().to_dict("records"),
           "iso_era_events (ex >= 2025-10-13)": {"n": int((df.ex >= "2025-10-13").sum()),
                                                 "v1": df[df.ex >= "2025-10-13"].v1.value_counts().to_dict(),
                                                 "amended": df[df.ex >= "2025-10-13"].amended.value_counts().to_dict()},
           "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    df[df.amended == "DISAGREE"].to_csv(OUT / "amended_disagreements.csv", index=False)
    res["price_first_scan"] = price_first(cutoff, sessions, RV)
    (OUT / "oracle.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
