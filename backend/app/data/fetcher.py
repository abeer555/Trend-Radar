"""
Data fetcher — official NSE Bhavcopy primary source + flagged yfinance fallback.

Design principles:
- For Nifty 500 (`UNIVERSE == "nifty500"` and `PRICE_SOURCE_PRIMARY == "nse_bhavcopy"`):
  1. Download official NSE Cash Market Bhavcopy & Index Bhavcopy (`^NSEI`)
     for trading days not already cached in SQLite (`nse_calendar` / `daily_prices`).
  2. Fetch and apply NSE corporate actions (splits, bonuses, dividends),
     cross-validating against Bhavcopy `PrvsClsPric`.
  3. Validate closing prices & series completeness (`validator.py`).
  4. Retain `yfinance` strictly as a **flagged fallback** for tickers/dates
     missing or incomplete after Bhavcopy ingestion — never overwriting valid
     `nse_bhavcopy` rows.
- Always read from SQLite first; never raise on individual-ticker failures.
"""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

import numpy as np
import pandas as pd
import yfinance as yf
from sqlalchemy import text

# Point yfinance's internal timezone cache at a dedicated directory so its
# peewee/SQLite cache doesn't contend with concurrent download threads.
try:
    from pathlib import Path as _Path
    _CACHE_DIR = _Path(__file__).parent.parent.parent / "cache"
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(_CACHE_DIR))
except Exception:
    pass

from app.config import (
    FUNDAMENTALS_CACHE_DAYS,
    PRICE_HISTORY_DAYS,
    PRICE_SOURCE_PRIMARY,
    UNIVERSE,
    YFINANCE_CHUNK,
    YFINANCE_THREADS,
)
from app.data.corporate_actions import (
    apply_pending_corporate_actions,
    detect_unrecorded_prev_close_discontinuities,
    ingest_and_apply_corporate_actions,
    parse_nse_corporate_actions_payload,
)
from app.data.nse_bhavcopy import (
    NSESession,
    cm_bhavcopy_url,
    fetch_nse_corporate_actions,
    index_bhavcopy_url,
    parse_cm_bhavcopy_bytes,
    parse_index_bhavcopy_bytes,
)
from app.data.universe import load_nse_symbol_map
from app.data.validator import (
    ValidationReport,
    compare_fallback_close,
    sanitize_ohlcv_df,
    validate_series_and_provenance,
)
from app.database import (
    get_corporate_action_dates,
    get_engine,
    get_latest_bhavcopy_date,
    get_nse_calendar_map,
    get_ticker_source_stats,
    latest_price_date,
    load_prices,
    record_corporate_actions,
    record_nse_calendar,
    upsert_bhavcopy_records,
    upsert_prices,
)

log = logging.getLogger(__name__)

# Per-scan runtime notes attached to ticker validation reports
_scan_fetch_warnings: dict[str, list[str]] = {}
_scan_expected_latest: date | None = None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def refresh_prices(tickers: Sequence[str]) -> dict[str, Any]:
    """
    Download/refresh OHLCV for `tickers`.
    Uses official NSE Bhavcopy as primary source when configured for Indian
    equities (`UNIVERSE == "nifty500"`), with `yfinance` retained as a
    flagged fallback for missing/incomplete data.
    """
    global _scan_expected_latest
    engine = get_engine()
    ticker_list = list(tickers)

    if UNIVERSE == "nifty500" and PRICE_SOURCE_PRIMARY == "nse_bhavcopy":
        summary = _refresh_prices_nse_primary(ticker_list, engine)
        _scan_expected_latest = get_latest_bhavcopy_date(engine)
        return summary

    _refresh_yfinance_bulk(ticker_list, engine, overwrite_bhavcopy=True)
    _scan_expected_latest = None
    return {
        "primary_source": "yfinance",
        "bhavcopy_days":  0,
        "fallback_count": 0,
    }


def ensure_prices(tickers: Sequence[str]) -> None:
    """Download OHLCV only for tickers that have no cached rows yet."""
    engine = get_engine()
    missing = [t for t in tickers if latest_price_date(t, engine) is None]
    if missing:
        refresh_prices(missing)


def get_price_df(ticker: str) -> pd.DataFrame:
    """
    Return a validated OHLCV DataFrame for `ticker`, downloading only if it
    has never been cached.
    """
    ensure_prices([ticker])
    df = load_prices(ticker, get_engine(), days=PRICE_HISTORY_DAYS)
    clean, _dropped = sanitize_ohlcv_df(df)
    return clean


def get_ticker_validation_report(
    ticker: str,
    df: pd.DataFrame,
    engine=None,
) -> ValidationReport:
    """
    Return the closing-price validation & data-source provenance report for `ticker`.
    """
    eng = engine or get_engine()
    primary = (
        PRICE_SOURCE_PRIMARY
        if (UNIVERSE == "nifty500" and PRICE_SOURCE_PRIMARY == "nse_bhavcopy")
        else "yfinance"
    )
    stats = get_ticker_source_stats(ticker, eng, days=PRICE_HISTORY_DAYS)
    ca_dates = get_corporate_action_dates(ticker, eng)
    expected = _scan_expected_latest or (
        get_latest_bhavcopy_date(eng) if primary == "nse_bhavcopy" else None
    )
    return validate_series_and_provenance(
        df=df,
        ticker=ticker,
        source_stats=stats,
        corp_action_dates=ca_dates,
        expected_latest_date=expected,
        primary_configured=primary,
        extra_warnings=_scan_fetch_warnings.get(ticker),
    )


def ensure_fundamentals(tickers: Sequence[str], force_refresh: bool = False) -> None:
    """Cache fundamental data for tickers that are stale or missing."""
    engine = get_engine()
    cutoff = datetime.utcnow() - timedelta(days=FUNDAMENTALS_CACHE_DAYS)
    stale = list(tickers) if force_refresh else _stale_fundamentals(tickers, cutoff, engine)
    if not stale:
        return
    log.info("Refreshing fundamentals for %d tickers …", len(stale))
    for t in stale:
        try:
            _fetch_fundamentals(t, engine)
            time.sleep(0.2)
        except Exception as exc:
            log.warning("Fundamentals fetch failed for %s: %s", t, exc)


def get_fundamentals(ticker: str) -> dict:
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM fundamentals_cache WHERE ticker = :t"),
            {"t": ticker},
        ).mappings().fetchone()
    if row:
        return dict(row)
    # Try to fetch on demand
    try:
        _fetch_fundamentals(ticker, engine)
    except Exception as exc:
        log.warning("Could not fetch fundamentals for %s: %s", ticker, exc)
        return {}
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM fundamentals_cache WHERE ticker = :t"),
            {"t": ticker},
        ).mappings().fetchone()
    return dict(row) if row else {}


# ---------------------------------------------------------------------------
# NSE Bhavcopy Primary Pipeline + Flagged yfinance Fallback
# ---------------------------------------------------------------------------

def _ist_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()


def _refresh_prices_nse_primary(tickers: list[str], engine) -> dict[str, Any]:
    """
    Fetch missing trading days from official NSE Bhavcopy (CM + Nifty 50 index),
    apply NSE corporate actions, validate closing prices, and fall back to
    `yfinance` (flagged) only for missing/incomplete/stale tickers.
    """
    global _scan_fetch_warnings
    today_ist = _ist_today()
    start_dt  = today_ist - timedelta(days=PRICE_HISTORY_DAYS + 10)

    equity_tickers = [t for t in tickers if not t.startswith("^")]
    has_index      = "^NSEI" in tickers
    for t in tickers:
        _scan_fetch_warnings[t] = []

    symbol_map = load_nse_symbol_map()
    # Include any ad-hoc .NS tickers passed in that aren't in nifty500.csv
    for t in equity_tickers:
        if t not in symbol_map and (t.endswith(".NS") or "." not in t):
            sym = t.removesuffix(".NS").upper()
            symbol_map[t] = (sym, "EQ", "")

    prev_bhav_dt = get_latest_bhavcopy_date(engine)
    cal_map = get_nse_calendar_map(engine, start_dt, today_ist)
    candidate_days: list[date] = []
    cur = start_dt
    while cur <= today_ist:
        if cur.weekday() < 5:  # Mon-Fri
            status = cal_map.get(cur)
            if status not in ("fetched", "holiday"):
                candidate_days.append(cur)
        cur += timedelta(days=1)

    bhav_days_ingested = 0
    nse_blocked_or_down = False

    if candidate_days or equity_tickers or has_index:
        log.info(
            "Refreshing NSE Bhavcopy (%d candidate weekday(s) from %s to %s) …",
            len(candidate_days), start_dt, today_ist,
        )
        with NSESession() as nse:
            # 1. CM Equities Bhavcopy
            if equity_tickers and candidate_days:
                bhav_days_ingested, nse_blocked_or_down = _sync_cm_bhavcopy(
                    nse, candidate_days, today_ist, symbol_map, engine
                )

            # 2. Index Bhavcopy (^NSEI / Nifty 50)
            if has_index and not nse_blocked_or_down:
                _sync_index_bhavcopy(nse, start_dt, today_ist, engine)

            # 3. Corporate Actions (splits, bonuses, dividends)
            if equity_tickers and not nse_blocked_or_down:
                try:
                    ca_from = (
                        max(start_dt, prev_bhav_dt - timedelta(days=14))
                        if prev_bhav_dt is not None
                        else start_dt
                    )
                    raw_actions = fetch_nse_corporate_actions(nse, ca_from, today_ist)
                    parsed_ca = parse_nse_corporate_actions_payload(raw_actions, symbol_map)
                    adjusted = ingest_and_apply_corporate_actions(parsed_ca, engine)
                    log.info(
                        "NSE corporate actions: %d raw, %d matched, %d price rows adjusted.",
                        len(raw_actions), len(parsed_ca), adjusted,
                    )
                except Exception as exc:
                    log.warning("NSE corporate actions fetch/apply error: %s", exc)

    # Apply any remaining unapplied corporate actions already in DB
    try:
        apply_pending_corporate_actions(engine)
    except Exception as exc:
        log.warning("Pending corporate actions error: %s", exc)

    # 4. Cross-check Bhavcopy PrvsClsPric continuity & catch unrecorded splits via yfinance
    if equity_tickers:
        _reconcile_prev_close_discontinuities(equity_tickers, engine)

    # 5. Identify tickers needing yfinance fallback
    expected_latest = get_latest_bhavcopy_date(engine)
    fallback_reasons: dict[str, list[str]] = {}

    for t in tickers:
        stats = get_ticker_source_stats(t, engine, days=PRICE_HISTORY_DAYS)
        total_bars = stats["total"]
        latest_dt = latest_price_date(t, engine)
        reasons: list[str] = []

        if total_bars == 0 or latest_dt is None:
            reasons.append("yfinance_fallback:no_bhavcopy_data")
        else:
            if total_bars < 200:
                reasons.append(f"yfinance_fallback:partial_bhavcopy_bars({total_bars})")
            if expected_latest is not None and latest_dt < expected_latest:
                reasons.append(f"yfinance_fallback:missing_recent_dates(last={latest_dt})")

        if reasons:
            fallback_reasons[t] = reasons

    if fallback_reasons:
        fb_tickers = list(fallback_reasons.keys())
        log.warning(
            "Triggering flagged yfinance fallback for %d/%d ticker(s) "
            "(nse_blocked_or_down=%s, expected_latest=%s).",
            len(fb_tickers), len(tickers), nse_blocked_or_down, expected_latest,
        )
        # Snapshot Bhavcopy frames before fallback for closing-price cross-check
        prior_bhav: dict[str, pd.DataFrame] = {}
        for t in fb_tickers:
            existing_df = load_prices(t, engine, days=30)
            if not existing_df.empty:
                prior_bhav[t] = existing_df

        yf_frames = _download_yfinance_frames(fb_tickers)
        for t in fb_tickers:
            _scan_fetch_warnings[t].extend(fallback_reasons[t])
            yf_df = yf_frames.get(t)
            if yf_df is None or yf_df.empty:
                _scan_fetch_warnings[t].append("yfinance_fallback:empty_response")
                continue
            clean_yf, dropped = sanitize_ohlcv_df(yf_df)
            if dropped > 0:
                _scan_fetch_warnings[t].append(f"yfinance_dropped_invalid_bars:{dropped}")
            if clean_yf.empty:
                _scan_fetch_warnings[t].append("yfinance_fallback:all_bars_invalid")
                continue

            if t in prior_bhav:
                _scan_fetch_warnings[t].extend(
                    compare_fallback_close(t, prior_bhav[t], clean_yf)
                )

            # Never overwrite valid nse_bhavcopy rows; only fill gaps!
            upsert_prices(t, clean_yf, engine, source="yfinance", overwrite_bhavcopy=False)

    return {
        "primary_source": "nse_bhavcopy",
        "bhavcopy_days":  bhav_days_ingested,
        "fallback_count": len(fallback_reasons),
        "expected_latest": str(expected_latest) if expected_latest else None,
    }


def _sync_cm_bhavcopy(
    nse: NSESession,
    candidate_days: list[date],
    today_ist: date,
    symbol_map: dict[str, tuple[str, str, str]],
    engine,
) -> tuple[int, bool]:
    """
    Download and ingest missing CM Bhavcopy archives newest-first? Chronological
    oldest-first ensures `prev_close` continuity is clean, while checking the
    most recent trading day first fails fast if NSE is unreachable!
    """
    if not candidate_days:
        return 0, False

    # Probe latest candidate weekday first so an offline/blocked server fails fast
    ingested_days = 0
    consecutive_errors = 0

    # Iterate most-recent first to fail fast if NSE is offline, then ingest remaining
    ordered = sorted(candidate_days, reverse=True)
    for dt in ordered:
        url = cm_bhavcopy_url(dt)
        status, raw = nse.get_bytes(url, require_cookies=False)

        if status == 200 and raw:
            consecutive_errors = 0
            records, parse_warns = parse_cm_bhavcopy_bytes(raw, symbol_map, target_date=dt)
            for w in parse_warns:
                t_key = w.split(":", 1)[0]
                if t_key in _scan_fetch_warnings:
                    _scan_fetch_warnings[t_key].append(w)
            n_written = upsert_bhavcopy_records(records, engine)
            record_nse_calendar(dt, "fetched", n_written, engine)
            ingested_days += 1
        elif status == 404:
            consecutive_errors = 0
            # Past weekdays with 404 are confirmed exchange holidays; today may not
            # be published yet (Bhavcopy typically posts after ~17:30 IST).
            cal_status = "holiday" if dt < today_ist else "unavailable"
            record_nse_calendar(dt, cal_status, 0, engine)
        else:
            consecutive_errors += 1
            log.warning("NSE CM Bhavcopy failed for %s (status=%s)", dt, status)
            if consecutive_errors >= 5:
                log.warning(
                    "NSE Bhavcopy unreachable/blocked after %d consecutive failures; "
                    "aborting archive loop and using yfinance fallback.",
                    consecutive_errors,
                )
                return ingested_days, True

    return ingested_days, False


def _sync_index_bhavcopy(
    nse: NSESession,
    start_dt: date,
    today_ist: date,
    engine,
) -> int:
    """Fetch missing ^NSEI (Nifty 50) daily rows from NSE Index Bhavcopy."""
    existing_bhav_dates: set[date] = set()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT date FROM daily_prices "
                "WHERE ticker = '^NSEI' AND source = 'nse_bhavcopy'"
            )
        ).fetchall()
    for (d,) in rows:
        if d is not None:
            existing_bhav_dates.add(date.fromisoformat(d) if isinstance(d, str) else d)

    prev_bhav_dt = get_latest_bhavcopy_date(engine)
    cal_map = get_nse_calendar_map(engine, start_dt, today_ist)
    to_fetch: list[date] = []
    cur = today_ist
    while cur >= start_dt:
        if cur.weekday() < 5 and cur not in existing_bhav_dates and cal_map.get(cur) != "holiday":
            to_fetch.append(cur)
        cur -= timedelta(days=1)

    if not to_fetch:
        return 0

    records: list[dict[str, Any]] = []
    consecutive_errors = 0
    for dt in to_fetch:
        url = index_bhavcopy_url(dt)
        status, raw = nse.get_bytes(url, require_cookies=False)
        if status == 200 and raw:
            consecutive_errors = 0
            rec = parse_index_bhavcopy_bytes(raw, index_name="Nifty 50", ticker="^NSEI", target_date=dt)
            if rec is not None:
                records.append(rec)
        elif status == 404:
            consecutive_errors = 0
        else:
            consecutive_errors += 1
            if consecutive_errors >= 5:
                log.warning("NSE Index Bhavcopy unreachable after 5 errors; stopping.")
                break

    if records:
        return upsert_bhavcopy_records(records, engine)
    return 0


def _reconcile_prev_close_discontinuities(tickers: list[str], engine) -> None:
    """
    When Bhavcopy `PrvsClsPric` diverges from prior `raw_close` with no recorded
    NSE corporate action, check `yf.Ticker(t).splits` as a secondary source;
    otherwise flag the discontinuity so downstream consumers know.
    """
    suspects = detect_unrecorded_prev_close_discontinuities(tickers, engine)
    if not suspects:
        return

    by_ticker: dict[str, list[dict[str, Any]]] = {}
    for s in suspects:
        by_ticker.setdefault(s["ticker"], []).append(s)

    for ticker, items in by_ticker.items():
        yf_splits: dict[date, float] = {}
        try:
            sp = yf.Ticker(ticker).splits
            if sp is not None and not sp.empty:
                for idx, val in sp.items():
                    dt_d = idx.date() if hasattr(idx, "date") else idx
                    if val and float(val) > 0:
                        yf_splits[dt_d] = float(val)
        except Exception as exc:
            log.debug("yfinance split lookup failed for %s: %s", ticker, exc)

        matched_actions: list[dict[str, Any]] = []
        for s in items:
            ex_dt = s["ex_date"]
            # Check exact date or ±1 trading day tolerance
            split_mult = None
            for delta in (0, -1, 1):
                cand = ex_dt + timedelta(days=delta)
                if cand in yf_splits:
                    split_mult = yf_splits[cand]
                    break
            if split_mult is not None and split_mult != 1.0:
                # yfinance split ratio `2.0` (2-for-1) -> price multiplier 1 / 2.0 = 0.5
                price_ratio = round(1.0 / split_mult, 8)
                matched_actions.append({
                    "ticker":      ticker,
                    "ex_date":     ex_dt,
                    "action_type": "split",
                    "ratio":       price_ratio,
                    "subject":     f"yfinance fallback split ({split_mult}:1) validated by PrvsClsPric",
                    "source":      "yfinance_splits",
                })
            else:
                _scan_fetch_warnings.setdefault(ticker, []).append(
                    f"unexplained_prev_close_gap:{ex_dt}"
                )

        if matched_actions:
            record_corporate_actions(matched_actions, engine)
            apply_pending_corporate_actions(engine)


# ---------------------------------------------------------------------------
# yfinance helpers (bulk primary for sp500 OR flagged fallback for nifty500)
# ---------------------------------------------------------------------------

def _refresh_yfinance_bulk(
    tickers: list[str],
    engine,
    overwrite_bhavcopy: bool = False,
) -> None:
    log.info("Downloading yfinance OHLCV for %d tickers …", len(tickers))
    for chunk in _chunks(tickers, YFINANCE_CHUNK):
        frames = _download_yfinance_frames(chunk)
        for t, df in frames.items():
            clean, _ = sanitize_ohlcv_df(df)
            if not clean.empty:
                upsert_prices(t, clean, engine, source="yfinance", overwrite_bhavcopy=overwrite_bhavcopy)
        time.sleep(0.5)

    missing = [t for t in tickers if latest_price_date(t, engine) is None]
    if missing:
        log.info("Retrying %d tickers that returned no yfinance data …", len(missing))
        for t in missing:
            frames = _download_yfinance_frames([t])
            if t in frames:
                clean, _ = sanitize_ohlcv_df(frames[t])
                if not clean.empty:
                    upsert_prices(t, clean, engine, source="yfinance", overwrite_bhavcopy=overwrite_bhavcopy)
            time.sleep(0.3)


def _download_yfinance_frames(tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Download OHLCV frames from yfinance in chunks, keyed by ticker."""
    out: dict[str, pd.DataFrame] = {}
    start = (datetime.utcnow() - timedelta(days=PRICE_HISTORY_DAYS + 10)).strftime("%Y-%m-%d")

    for chunk in _chunks(tickers, YFINANCE_CHUNK):
        joined = " ".join(chunk)
        try:
            raw = yf.download(
                joined,
                start=start,
                auto_adjust=True,
                progress=False,
                threads=YFINANCE_THREADS,
            )
        except Exception as exc:
            log.error("yfinance bulk download failed: %s", exc)
            continue

        if raw is None or raw.empty:
            continue

        if isinstance(raw.columns, pd.MultiIndex):
            for t in chunk:
                try:
                    df = raw.xs(t, axis=1, level=1)
                    if not df.empty:
                        out[t] = df
                except KeyError:
                    pass
        elif len(chunk) == 1:
            out[chunk[0]] = raw

        if len(tickers) > YFINANCE_CHUNK:
            time.sleep(0.4)
    return out


# ---------------------------------------------------------------------------
# Internal helpers & fundamentals
# ---------------------------------------------------------------------------

def _chunks(lst: list, n: int):
    for i in range(0, len(lst), n):
        yield lst[i : i + n]


def _stale_fundamentals(tickers: Sequence[str], cutoff: datetime, engine) -> list[str]:
    stale = []
    for t in tickers:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT last_updated FROM fundamentals_cache WHERE ticker = :t"),
                {"t": t},
            ).fetchone()
        if row is None or row[0] is None:
            stale.append(t)
            continue
        updated = row[0]
        if isinstance(updated, str):
            updated = datetime.fromisoformat(updated)
        if updated < cutoff:
            stale.append(t)
    return stale


def _fetch_fundamentals(ticker: str, engine) -> None:
    tk = yf.Ticker(ticker)
    info = tk.info or {}

    def _safe(key: str, default=None):
        v = info.get(key)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return default
        return v

    rev_growth = _safe("revenueGrowth")
    if rev_growth is not None:
        rev_growth = float(rev_growth)

    earn_growth = _safe("earningsGrowth")
    if earn_growth is not None:
        earn_growth = float(earn_growth)

    roce = _safe("returnOnCapitalEmployed")
    if roce is None:
        ebit = _safe("ebit")
        total_assets = _safe("totalAssets")
        current_liabilities = _safe("currentLiabilities")
        if ebit is not None and total_assets is not None and current_liabilities is not None:
            capital_employed = total_assets - current_liabilities
            if capital_employed > 0:
                roce = ebit / capital_employed
    if roce is not None:
        roce = float(roce)

    # yfinance returns debtToEquity as a percentage (e.g. 24.5 means 0.245 ratio).
    debt_equity = _safe("debtToEquity")
    if debt_equity is not None:
        debt_equity = float(debt_equity) / 100.0

    record = {
        "ticker":          ticker,
        "last_updated":    datetime.utcnow(),
        "name":            _safe("longName", _safe("shortName", ticker)),
        "sector":          _safe("sector", "Unknown"),
        "industry":        _safe("industry", "Unknown"),
        "pe_ratio":        _safe("trailingPE"),
        "pb_ratio":        _safe("priceToBook"),
        "ev_ebitda":       _safe("enterpriseToEbitda"),
        "revenue_growth":  rev_growth,
        "earnings_growth": earn_growth,
        "debt_equity":     debt_equity,
        "roe":             _safe("returnOnEquity"),
        "roce":            roce,
        "gross_margin":    _safe("grossMargins"),
        "market_cap":      _safe("marketCap"),
        "beta":            _safe("beta"),
    }

    cols = ", ".join(record.keys())
    vals = ", ".join(f":{k}" for k in record.keys())
    with engine.connect() as conn:
        conn.execute(
            text(f"INSERT OR REPLACE INTO fundamentals_cache ({cols}) VALUES ({vals})"),
            record,
        )
        conn.commit()
