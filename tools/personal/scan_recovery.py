#!/usr/bin/env python3
"""Bounded recovery of the v1 scan's price download (owner authorisation recorded 2 Dec 2026: bounded scheduled-refresh retries; the 95% publish guard is unchanged).

Why this exists. On Fri 27 Nov 2026 the scheduled scan scored 472/500 (< 95%): one contiguous yfinance batch (LICI ... RVNL) came back with valid closes only for its
oldest 11 sessions and NULL closes for the rest, and three names had no usable close at all. The frozen fetcher (backend/app/data/fetcher.py, part of the pinned
legacy_v1 source digest, so it is NOT edited) upserts whatever the provider returns, so the truncated response also overwrote the previously valid closes in the scan
database, and its own retry pass only re-fetches tickers with NO rows at all. Nothing else retried.

What this module does, between the frozen download and the frozen scoring (refresh_scan.py calls it; the scanner itself is unchanged):
  1. classify every ticker's stored window (the same latest PRICE_HISTORY_DAYS rows the scanner loads):
       OK              valid closes through the expected session, at most a few null rows;
       SHORT_VALID     every row valid but fewer than the method's minimum (a new listing: structural, never retried);
       NULL_CLOSES     rows present but closes NULL/0 after the first valid close (truncated or malformed response: retried);
       LATEST_MISSING  the newest valid close is before the expected session (provider delay or suspension: retried);
       NO_ROWS         nothing stored (provider failure or an invalid listing: retried, then terminal).
  2. a market-wide condition is never hammered: if the benchmark lacks the expected session, or more than MARKET_WIDE_SHARE of the universe needs a retry, the
     run ends PROVIDER_NOT_FINAL / PROVIDER_DEGRADED with nothing scored (the scheduled wrapper retries the whole refresh hours later, inside its window);
  3. otherwise only the affected tickers are re-downloaded, in small batches, with the fetcher's exact request parameters, for at most ATTEMPTS rounds with
     increasing delays and a hard request budget; a ticker's new response is written ONLY if it is strictly better than what is stored (a worse response never
     overwrites a better one);
  4. a receipt (per-ticker class before/after, attempts, requests, terminal status) is returned for the caller to store.
No threshold of the scan or its publication is changed here."""
from __future__ import annotations

import datetime as dt
import math
import time
from typing import Callable, Iterable

RANK = {"NO_ROWS": 0, "NULL_CLOSES": 1, "LATEST_MISSING": 2, "SHORT_VALID": 3, "OK": 4}
RETRYABLE = ("NULL_CLOSES", "LATEST_MISSING", "NO_ROWS")
MIN_CLOSES = 22                    # the frozen method's minimum (scanner: "the frozen method needs at least 22")
NULL_TOLERANCE = 0.05              # share of null rows after the first valid close still treated as OK (suspension days)
NULL_TOLERANCE_ABS = 3
ATTEMPTS = 3
DELAYS_S = (20.0, 60.0, 180.0)     # before each recovery round
BATCH = 10
MAX_REQUESTS = 60                  # hard request budget for the whole recovery (3 rounds x 20 batches of 10)
MARKET_WIDE_SHARE = 0.40
MARKET_WIDE_MIN = 20
RATE_LIMIT_MARKERS = ("429", "too many requests", "rate limit", "ratelimit", "yfratelimiterror")              # a share rule needs a minimum count to mean "provider-wide"


def _valid(close) -> bool:
    try:
        c = float(close)
    except (TypeError, ValueError):
        return False
    return math.isfinite(c) and c > 0


def classify_rows(rows: Iterable[tuple[dt.date, object]], expected: dt.date) -> tuple[str, dict]:
    """rows = (date, close) of one ticker's stored window, any order."""
    rows = sorted(rows, key=lambda r: r[0])
    if not rows:
        return "NO_ROWS", {"rows": 0, "valid": 0}
    valid_dates = [d for d, c in rows if _valid(c)]
    info = {"rows": len(rows), "valid": len(valid_dates), "last_row": rows[-1][0].isoformat(), "last_valid": valid_dates[-1].isoformat() if valid_dates else None}
    if not valid_dates:
        return "NULL_CLOSES", info
    after = [(d, c) for d, c in rows if d >= valid_dates[0]]
    nulls = sum(1 for _, c in after if not _valid(c))
    info["nulls_after_first_valid"] = nulls
    if nulls > max(NULL_TOLERANCE_ABS, NULL_TOLERANCE * len(after)):
        return "NULL_CLOSES", info
    if valid_dates[-1] < expected:
        return "LATEST_MISSING", info
    if len(valid_dates) < MIN_CLOSES:
        return "SHORT_VALID", info
    return "OK", info


def better(new: tuple[str, dict], old: tuple[str, dict]) -> bool:
    """strictly better: a higher class, or the same class with more valid closes."""
    if RANK[new[0]] != RANK[old[0]]:
        return RANK[new[0]] > RANK[old[0]]
    return new[1].get("valid", 0) > old[1].get("valid", 0)


def df_rows(df) -> list[tuple[dt.date, object]]:
    out = []
    if df is None or getattr(df, "empty", True):
        return out
    col = "Close" if "Close" in df.columns else None
    if col is None:
        return out
    for idx, c in df[col].items():
        d = idx.date() if hasattr(idx, "date") else idx
        out.append((d, c))
    return out


def merged_rows(stored: list[tuple[dt.date, object]], df, window: int) -> list[tuple[dt.date, object]]:
    """what the store would hold after an INSERT OR REPLACE of df (rows keyed by date), restricted to the scanner's window (latest `window` rows)."""
    m = {d: c for d, c in stored}
    for d, c in df_rows(valid_only(df)):
        m[d] = c
    return sorted(m.items())[-window:]


def valid_only(df):
    """the rows of a provider response that carry a usable close: the only rows a recovery write stores (a NaN close is never written over anything)."""
    if df is None or getattr(df, "empty", True) or "Close" not in df.columns:
        return df
    c = df["Close"]
    return df[c.notna() & (c.astype(float) > 0)]


def recover(tickers: list[str], benchmark: str, expected: dt.date, *, load_rows: Callable[[str], list], download: Callable[[list[str]], dict], write: Callable[[str, object], None],
            window: int, sleep: Callable[[float], None] = time.sleep, attempts: int = ATTEMPTS, delays: tuple = DELAYS_S, batch: int = BATCH,
            max_requests: int = MAX_REQUESTS, deadline: Callable[[], bool] | None = None) -> dict:
    """load_rows(t) -> stored (date, close) window; download(list) -> {ticker: DataFrame}; write(t, df) stores a response (INSERT OR REPLACE). Returns the receipt."""
    state = {t: classify_rows(load_rows(t), expected) for t in tickers}
    before = {t: s[0] for t, s in state.items()}
    bench = classify_rows(load_rows(benchmark), expected)
    rec = {"expected_session": expected.isoformat(), "universe": len(tickers), "benchmark": {"ticker": benchmark, "class": bench[0], **bench[1]},
           "before_counts": _counts(before), "attempts": [], "requests": 0}
    need = [t for t in tickers if state[t][0] in RETRYABLE]
    if bench[0] != "OK" or (tickers and len(need) >= MARKET_WIDE_MIN and len(need) / len(tickers) > MARKET_WIDE_SHARE):
        rec["status"] = "PROVIDER_NOT_FINAL" if bench[0] != "OK" else "PROVIDER_DEGRADED"
        rec["reason"] = (f"the benchmark {benchmark} has no valid close for {expected.isoformat()} ({bench[0]}): the provider's session is not final; nothing is retried or scored now"
                         if bench[0] != "OK" else f"{len(need)} of {len(tickers)} tickers need a retry (> {MARKET_WIDE_SHARE:.0%}): a provider-wide problem; nothing is retried or scored now")
        rec["after_counts"] = rec["before_counts"]
        rec["unrecovered"] = sorted(need)
        return rec
    for k in range(attempts):
        todo = [t for t in tickers if state[t][0] in RETRYABLE]
        if not todo:
            break
        if deadline is not None and deadline():
            rec["stopped"] = "DEADLINE"
            break
        sleep(delays[min(k, len(delays) - 1)])
        round_ = {"attempt": k + 1, "tickers": len(todo), "improved": [], "rejected_worse": []}
        for i in range(0, len(todo), batch):
            if rec["requests"] >= max_requests:
                rec["stopped"] = "REQUEST_BUDGET"
                break
            chunk = todo[i:i + batch]
            rec["requests"] += 1
            try:
                frames = download(chunk) or {}
            except Exception as exc:          # noqa: BLE001 - a failed request is one failed attempt, never a crash of the scan
                round_.setdefault("errors", []).append(f"{type(exc).__name__}: {str(exc)[:120]}")
                if any(m in str(exc).lower() for m in RATE_LIMIT_MARKERS):            # the provider asked us to stop: never retry into a rate limit
                    rec["stopped"] = "RATE_LIMITED"
                    break
                continue
            for t in chunk:
                df = frames.get(t)
                if df is None or getattr(df, "empty", True):
                    continue
                cand = classify_rows(merged_rows(load_rows(t), df, window), expected)
                if better(cand, state[t]):
                    write(t, valid_only(df))
                    state[t] = classify_rows(load_rows(t), expected)
                    round_["improved"].append(t)
                else:
                    round_["rejected_worse"].append(t)
        rec["attempts"].append(round_)
        if rec.get("stopped"):
            break
    after = {t: s[0] for t, s in state.items()}
    rec["after_counts"] = _counts(after)
    rec["recovered"] = sorted(t for t in tickers if before[t] in RETRYABLE and after[t] not in RETRYABLE)
    rec["unrecovered"] = sorted(t for t in tickers if after[t] in RETRYABLE)
    rec["per_ticker"] = {t: {"before": before[t], "after": after[t], **state[t][1]} for t in tickers if before[t] != "OK" or after[t] != "OK"}
    rec["status"] = "PROVIDER_RATE_LIMITED" if rec.get("stopped") == "RATE_LIMITED" else ("COMPLETE" if not rec["unrecovered"] else "PARTIAL")
    return rec


def _counts(m: dict) -> dict:
    out: dict[str, int] = {}
    for v in m.values():
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


# ---- adapters to the real scan database and provider (used by refresh_scan.py; tests inject fakes) -------------------------------------------------------------

def db_loader(engine, window: int):
    from sqlalchemy import text

    def load(t: str) -> list:
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT date, close FROM daily_prices WHERE ticker = :t ORDER BY date DESC LIMIT :n"), {"t": t, "n": window}).fetchall()
        return [(dt.date.fromisoformat(d) if isinstance(d, str) else d, c) for d, c in rows]
    return load


def yf_downloader():
    """the frozen fetcher's exact request (same start, auto_adjust, threads, column split); only the batch is smaller."""
    import pandas as pd
    import yfinance as yf
    from app.config import PRICE_HISTORY_DAYS, YFINANCE_THREADS

    def download(chunk: list[str]) -> dict:
        start = (dt.datetime.utcnow() - dt.timedelta(days=PRICE_HISTORY_DAYS + 10)).strftime("%Y-%m-%d")
        raw = yf.download(" ".join(chunk), start=start, auto_adjust=True, progress=False, threads=YFINANCE_THREADS)
        out = {}
        if raw is None or raw.empty:
            return out
        if isinstance(raw.columns, pd.MultiIndex):
            for t in chunk:
                try:
                    out[t] = raw.xs(t, axis=1, level=1)
                except KeyError:
                    pass
        elif len(chunk) == 1:
            out[chunk[0]] = raw
        return out
    return download


def prepare(receipt_dir, now: dt.datetime | None = None) -> dict:
    """INSIDE the scan child process (get_engine() is the scan database): run the frozen download exactly as the scanner would, then recover; store the receipt.
    The caller scores only when the status is COMPLETE or PARTIAL (the unchanged 95% publish guard then decides)."""
    import json
    from pathlib import Path
    from app.config import PRICE_HISTORY_DAYS, UNIVERSE
    from app.data import fetcher as F
    from app.data.universe import load_universe
    from app.database import get_engine, upsert_prices
    from app.forecast import sessions as SE
    from app.forecast import tradingcal as TC
    from app.scans.accounting import is_placeholder
    exp = SE.expected_session(now, TC.load_default())
    universe = load_universe()
    tickers = [s.ticker for s in universe]
    bench = "^NSEI" if UNIVERSE == "nifty500" else "^GSPC"
    eng = get_engine()
    real = [s.ticker for s in universe if not is_placeholder(getattr(s, "name", None), getattr(s, "isin", None))]
    purged_before = purge_invalid(eng, real + [bench])          # rows without a usable close (a provider NaN) make the frozen fetcher treat a same-day retry as fresh
    F.ensure_prices(tickers)                                   # the frozen first download, unchanged (the scanner's own step 1 and 2)
    F.ensure_prices([bench])
    load = db_loader(eng, PRICE_HISTORY_DAYS)
    raw = {}
    for t in real:
        k = classify_rows(load(t), exp)[0]
        raw[k] = raw.get(k, 0) + 1
    purged_after = purge_invalid(eng, real + [bench])           # the frozen upsert stores NaN closes as NULL over valid rows; the frozen scorer misaligns on them
    rec = recover(real, bench, exp, load_rows=load, download=yf_downloader(), write=lambda t, df: upsert_prices(t, valid_only(df), eng), window=PRICE_HISTORY_DAYS)
    rec["purged_invalid_close_rows"] = {"before_download": purged_before, "after_download": purged_after, "after_recovery": purge_invalid(eng, real + [bench])}
    rec["raw_counts_after_frozen_download"] = dict(sorted(raw.items()))
    rec["stale_excluded_from_scoring"] = sorted(t for t, v in (rec.get("per_ticker") or {}).items() if v.get("after") == "LATEST_MISSING")
    rec["placeholders_skipped"] = len(tickers) - len(real)
    rec["decided_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    d = Path(receipt_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"recovery-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}.json").write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    return rec


def purge_invalid(engine, tickers: list[str]) -> int:
    """delete stored rows of these tickers whose close is NULL or not positive, or whose volume is NULL/negative (a malformed bar: the frozen volume signal
    misaligns on a NULL volume exactly as on a NULL close; a zero volume is a valid no-trade day and is kept). Such a row carries no price; keeping it (a) makes the frozen fetcher's same-day
    staleness rule skip the re-download and (b) misaligns the frozen volume signal (closes.dropna vs volumes.dropna). Returns the rows deleted."""
    from sqlalchemy import bindparam, text
    if not tickers:
        return 0
    q = text("DELETE FROM daily_prices WHERE ticker IN :ts AND (close IS NULL OR close <= 0 OR volume IS NULL OR volume < 0)").bindparams(bindparam("ts", expanding=True))
    with engine.begin() as conn:
        r = conn.execute(q, {"ts": list(tickers)})
    return int(r.rowcount or 0)


def disable_downloads(stale: set[str] | frozenset = frozenset()) -> None:
    """after prepare(): the frozen scanner then scores exactly the validated store (its own ensure_prices would re-download everything after local midnight).
    Names in `stale` (newest valid close before the expected session after recovery) are presented with NO price data, so the frozen accounting records them as
    unscored (SOURCE_UNAVAILABLE) and they count against the unchanged 95% guard, instead of being scored on an older session as if current."""
    import pandas as pd
    import app.scanner as S
    from app.data import fetcher as F

    def _noop(*_a, **_k):
        return None
    S.ensure_prices = _noop
    F.ensure_prices = _noop
    if stale:
        orig = S.get_price_df

        def _gated(ticker, *a, **k):
            return pd.DataFrame() if ticker in stale else orig(ticker, *a, **k)
        S.get_price_df = _gated
