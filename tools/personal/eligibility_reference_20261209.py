#!/usr/bin/env python3
"""Independent reference for the historical liquid-250 ISSUANCE eligibility rule (release directive of 9 Dec 2026, Part III s5).

The frozen issuance (liquid250_benchmark_20261125.stage_freeze, issuance.json `TR_LIQUID250_ISSUANCE_V1`) issues roster AND eligible, where
eligibility is `panelfeat.compute` on the exchange archive panel:
  >= 250 of 253 bars; 63-session median raw traded value (close x qty, >= 50 present) >= Rs 1 crore; no |daily simple return| > 35% in the
  253-session window; every F18 feature finite.

This module re-derives those predicates WITHOUT panelfeat or bhavpanel: it reads the raw daily exchange files itself, applies the bhavpanel
row-validity filter as written in its docstring (close, prevclose, open > 0; high >= low; qty > 0), chains close/prevclose exactly as the archive
panel does (NOTE: the held files do NOT re-base PREVCLOSE on split/bonus ex-dates; the panel's documented split-signature step is applied
instead, as in production) and evaluates each predicate. Inputs taken from existing code, by declaration: the panel calendar (`bp.dates`,
a documented known deviation), the identity symbol chains (`info`) and the roster (`pitroster`, independently verified at 773/773 origins).

Every predicate reads sessions <= the origin only (as-of by construction; `test_eligibility_reference` poisons later sessions).

    eligibility_reference_20261209.py check            -> research/release-20261209/eligibility_reference.json"""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "release-20261209"
LOOKBACK, MIN_BARS, TV_MIN, TV_WIN, TV_MINP, BREAK = 253, 250, 1.0e7, 63, 50, 0.35
_U = {"TckrSymb": "symbol", "SctySrs": "series", "OpnPric": "open", "HghPric": "high", "LwPric": "low", "ClsPric": "close", "PrvsClsgPric": "prevclose", "TtlTradgVol": "qty"}
_O = {"SYMBOL": "symbol", "SERIES": "series", "OPEN": "open", "HIGH": "high", "LOW": "low", "CLOSE": "close", "PREVCLOSE": "prevclose", "TOTTRDQTY": "qty"}


@lru_cache(maxsize=6000)
def day(date: str) -> pd.DataFrame | None:
    """one session's valid EQ/BE/BZ rows indexed by symbol, from the raw file only."""
    p = RES / "nse-bhavcopy" / f"{date}.zip"
    if not p.exists():
        return None
    z = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
    df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), encoding="latin-1", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    m = _U if "TckrSymb" in df.columns else _O
    df = df[[c for c in m if c in df.columns]].rename(columns=m)
    df["symbol"] = df["symbol"].astype(str).str.strip()
    df["series"] = df["series"].astype(str).str.strip()
    df = df[df["series"].isin(["EQ", "BE", "BZ"])].copy()
    for c in ("open", "high", "low", "close", "prevclose", "qty"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[(df.close > 0) & (df.prevclose > 0) & (df.open > 0) & (df.high >= df.low) & (df.qty > 0)]
    return df.drop_duplicates("symbol", keep="last").set_index("symbol")[["close", "prevclose", "qty", "high", "low"]]


def series(symbols: list[str], dates: list[str]) -> pd.DataFrame:
    """rows of one identity over `dates` (NaN where it did not trade); the first listed symbol that traded that day."""
    rec = []
    for d in dates:
        f = day(d)
        row = None
        if f is not None:
            for s in reversed(symbols):
                if s in f.index:
                    row = f.loc[s]
                    break
        rec.append([np.nan] * 5 if row is None else [float(row.close), float(row.prevclose), float(row.qty), float(row.high), float(row.low)])
    return pd.DataFrame(rec, columns=["close", "prevclose", "qty", "high", "low"], index=dates)


def evaluate(symbols: list[str], dates: list[str], i: int) -> dict:
    """the issuance predicates for one identity at panel session i (reads dates[: i + 1] only)."""
    lo = max(0, i - 300)
    w = series(symbols, dates[lo: i + 1])
    present = w.close.notna().to_numpy()
    n = len(w)
    # adjusted close: cumulative product of close/prevclose over consecutive held rows (exchange re-basing), as documented for the archive panel.
    # Split signature (documented in the issuance basis 'split-signature neutralised'): a day whose close/prevclose is <= 0.65 or >= 1.6 AND whose traded
    # quantity, relative to the median of the identity's previous 20 traded rows (>= 10), scales with the inverse ratio within a factor 1.6 is a share-count
    # change the exchange did not re-base: no return that day.
    rel = (w.close / w.prevclose).to_numpy()
    qty_rows = w.qty[present]
    med_prev = qty_rows.shift(1).rolling(20, min_periods=10).median().reindex(w.index).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        sig = ((rel <= 0.65) | (rel >= 1.6)) & np.isfinite(w.qty.to_numpy() / med_prev) & (np.abs(np.log(w.qty.to_numpy() / med_prev) - np.log(1.0 / rel)) < np.log(1.6))
    split_days = [w.index[k] for k in np.where(sig)[0] if k >= n - LOOKBACK]
    rel = np.where(sig, 1.0, rel)
    adj = np.full(n, np.nan)
    run = np.nan
    for k in range(n):
        if present[k]:
            run = (1.0 if not np.isfinite(run) else run) * rel[k]
            adj[k] = run
    r = pd.Series(adj).pct_change(fill_method=None).to_numpy()          # simple return; NaN after a missing session (as pandas does on the panel)
    win = slice(max(0, n - LOOKBACK), n)
    bars = int(present[win].sum())
    big = r[win][np.isfinite(r[win])]
    jumps = [(w.index[max(0, n - LOOKBACK) + int(k)], float(r[max(0, n - LOOKBACK) + int(k)])) for k in np.where(np.isfinite(r[win]) & (np.abs(r[win]) > BREAK))[0]]
    tvv = (w.close * w.qty).to_numpy()[max(0, n - TV_WIN):]
    tvf = tvv[np.isfinite(tvv)]
    tv = float(np.median(tvf)) if len(tvf) >= TV_MINP else np.nan
    # F18 finiteness: the binding windows are a close 252 sessions back (mom12_1) and >= 230 of 252 values (vol252, prox252, dist_low252)
    back = n - 1 - 252
    f18 = bool(present[-1] and back >= 0 and np.isfinite(adj[back]) and np.isfinite(adj[n - 1 - 21]) and np.isfinite(r[max(0, n - 252):]).sum() >= 230)
    reasons = []
    if not present[-1]:
        reasons.append("NO_CLOSE_AT_ORIGIN")
    if bars < MIN_BARS:
        reasons.append(f"BARS_{bars}_LT_{MIN_BARS}")
    if not (np.isfinite(tv) and tv >= TV_MIN):
        reasons.append("TRADED_VALUE_LT_1CR" if np.isfinite(tv) else "TRADED_VALUE_UNDEFINED")
    if len(jumps):
        reasons.append("MOVE_GT_35PCT_IN_WINDOW")
    if not f18:
        reasons.append("F18_NOT_FINITE")
    return {"eligible": not reasons, "reasons": reasons, "bars": bars, "tv63_median": tv, "jumps": jumps, "split_signature_days": split_days,
            "max_abs_ret": float(np.abs(big).max()) if len(big) else None}


def check() -> dict:
    import liquid250_benchmark_20261125 as L
    from app.forecast import pitroster as PR
    c = L.ctx()
    dates, info, row_of, el = list(c["bp"].dates), c["info"], c["row_of"], c["bf"]["eligible"]
    origins = L.grid(dates)
    sample = sorted(set(origins[:: max(1, len(origins) // 12)][:12] + [dates.index("2026-10-19")]))
    live = [dates.index(d) for d in ("2026-12-04", "2026-12-08")]
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rule": {"bars": f">= {MIN_BARS} of {LOOKBACK}", "traded_value": f"median {TV_WIN} (>= {TV_MINP}) >= {TV_MIN:.0f}", "break": BREAK},
           "historical": [], "live": {}}
    for i in sample + live:
        mem = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)["members"]
        rows, agree, disagree = [], 0, []
        for a in mem:
            a = int(a)
            ref = evaluate(info[a]["symbols"], dates, i)
            prod = bool(row_of[a] >= 0 and el[row_of[a], i])
            agree += ref["eligible"] == prod
            if ref["eligible"] != prod:
                disagree.append({"a": a, "symbol": info[a]["symbols"][-1], "ref": ref, "prod": prod})
            rows.append({"a": a, "symbol": info[a]["symbols"][-1], **ref, "prod_eligible": prod})
        rec = {"origin": dates[i], "roster": len(mem), "ref_eligible": sum(r["eligible"] for r in rows), "prod_eligible": sum(r["prod_eligible"] for r in rows), "agree": agree, "disagree": disagree}
        if i in live:
            rec["ineligible"] = [r for r in rows if not r["eligible"]]
            out["live"][dates[i]] = rec
        else:
            out["historical"].append(rec)
        print(dates[i], rec["roster"], rec["ref_eligible"], rec["prod_eligible"], "agree", agree, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "eligibility_reference.json").write_text(json.dumps(out, indent=1, default=str))
    return {"historical_agree": sum(r["agree"] for r in out["historical"]), "historical_rows": sum(r["roster"] for r in out["historical"]),
            "live": {k: {"ineligible": [(x["symbol"], x["reasons"]) for x in v["ineligible"]], "agree": v["agree"], "roster": v["roster"]} for k, v in out["live"].items()}}


if __name__ == "__main__":
    print(json.dumps(check(), indent=1, default=str))
