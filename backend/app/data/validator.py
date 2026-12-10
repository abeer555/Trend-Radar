"""
OHLCV & closing-price validation utilities.

Validates raw and historical OHLCV bars before scoring/caching:
  - Rejects non-finite, zero, or negative prices and inverted High < Low bars.
  - Detects unexplained single-day price jumps exceeding configured tolerance.
  - Reports missing sessions, partial history (<200 bars), and source provenance
    (official NSE Bhavcopy vs flagged yfinance fallback).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd


@dataclass
class ValidationReport:
    ticker:         str
    price_source:   str             # nse_bhavcopy | yfinance_fallback | mixed_fallback | yfinance | none
    fallback_used:  bool
    valid_bars:     int
    dropped_bars:   int = 0
    latest_date:    date | None = None
    warnings:       list[str] = field(default_factory=list)


def sanitize_ohlcv_df(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """
    Drop rows with missing/non-positive Close or broken High < Low invariants
    and normalize missing Open/High/Low/Volume within valid bounds.
    Returns `(clean_df, dropped_count)`.
    """
    if df is None or df.empty or "Close" not in df.columns:
        return pd.DataFrame(), 0

    clean = df.copy()
    initial_len = len(clean)

    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in clean.columns:
            clean[col] = pd.to_numeric(clean[col], errors="coerce")

    # Close must be strictly positive & finite
    mask_valid = clean["Close"].notna() & np.isfinite(clean["Close"]) & (clean["Close"] > 0)
    clean = clean.loc[mask_valid].copy()
    if clean.empty:
        return pd.DataFrame(), initial_len

    # Repair minor missing O/H/L from Close, reject inverted High < Low
    if "Open" not in clean.columns:
        clean["Open"] = clean["Close"]
    else:
        bad_o = ~np.isfinite(clean["Open"]) | (clean["Open"] <= 0)
        clean.loc[bad_o, "Open"] = clean.loc[bad_o, "Close"]

    if "High" not in clean.columns:
        clean["High"] = clean[["Open", "Close"]].max(axis=1)
    else:
        bad_h = ~np.isfinite(clean["High"]) | (clean["High"] <= 0)
        clean.loc[bad_h, "High"] = clean.loc[bad_h, ["Open", "Close"]].max(axis=1)

    if "Low" not in clean.columns:
        clean["Low"] = clean[["Open", "Close"]].min(axis=1)
    else:
        bad_l = ~np.isfinite(clean["Low"]) | (clean["Low"] <= 0)
        clean.loc[bad_l, "Low"] = clean.loc[bad_l, ["Open", "Close"]].min(axis=1)

    # Reject rows where High < Low
    clean = clean.loc[clean["High"] >= clean["Low"]].copy()
    if clean.empty:
        return pd.DataFrame(), initial_len

    # Enforce OHLC envelope
    clean["High"] = clean[["High", "Open", "Close"]].max(axis=1)
    clean["Low"]  = clean[["Low",  "Open", "Close"]].min(axis=1)

    if "Volume" not in clean.columns:
        clean["Volume"] = 0.0
    else:
        clean["Volume"] = clean["Volume"].fillna(0.0).clip(lower=0.0)

    clean = clean.sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]
    dropped = initial_len - len(clean)
    return clean, dropped


def validate_series_and_provenance(
    df: pd.DataFrame,
    ticker: str,
    source_stats: dict[str, Any] | None = None,
    corp_action_dates: set[date] | None = None,
    expected_latest_date: date | None = None,
    primary_configured: str = "nse_bhavcopy",
    extra_warnings: list[str] | None = None,
) -> ValidationReport:
    """
    Validate closing-price continuity, completeness, and source provenance
    for an already-stored OHLCV DataFrame.
    """
    from app.config import PRICE_VALIDATION_MAX_DAILY_JUMP

    warnings: list[str] = list(extra_warnings or [])

    if df is None or df.empty or "Close" not in df.columns:
        return ValidationReport(
            ticker=ticker,
            price_source="none",
            fallback_used=(primary_configured == "nse_bhavcopy"),
            valid_bars=0,
            warnings=[*warnings, "no_price_data"],
        )

    clean, dropped = sanitize_ohlcv_df(df)
    if clean.empty:
        return ValidationReport(
            ticker=ticker,
            price_source="none",
            fallback_used=(primary_configured == "nse_bhavcopy"),
            valid_bars=0,
            dropped_bars=dropped,
            warnings=[*warnings, "no_valid_closing_prices"],
        )

    if dropped > 0:
        warnings.append(f"dropped_invalid_bars:{dropped}")

    closes = clean["Close"]
    latest_ts = closes.index[-1]
    latest_dt = latest_ts.date() if hasattr(latest_ts, "date") else latest_ts

    # Check single-day jumps not explained by a recorded corporate action
    ca_dates = corp_action_dates or set()
    rets = closes.pct_change().dropna()
    jump_mask = rets.abs() > PRICE_VALIDATION_MAX_DAILY_JUMP
    for idx in rets.index[jump_mask]:
        bar_dt = idx.date() if hasattr(idx, "date") else idx
        if bar_dt not in ca_dates:
            warnings.append(f"unexplained_price_jump:{bar_dt}")

    if len(clean) < 22:
        warnings.append("insufficient_history_under_22d")
    elif len(clean) < 200:
        warnings.append("partial_history_under_200d")

    if expected_latest_date is not None and latest_dt < expected_latest_date:
        warnings.append(f"stale_last_date:{latest_dt}")

    # Determine provenance & fallback flag
    by_src = (source_stats or {}).get("by_source", {})
    bhav_cnt = int((by_src.get("nse_bhavcopy") or {}).get("count", 0))
    yf_cnt   = int((by_src.get("yfinance") or {}).get("count", 0))

    if primary_configured == "nse_bhavcopy":
        if bhav_cnt > 0 and yf_cnt == 0:
            price_source  = "nse_bhavcopy"
            fallback_used = False
        elif bhav_cnt > 0 and yf_cnt > 0:
            price_source  = "mixed_fallback"
            fallback_used = True
            warnings.append("yfinance_fallback:partial_gap_fill")
        elif yf_cnt > 0:
            price_source  = "yfinance_fallback"
            fallback_used = True
            warnings.append("yfinance_fallback:primary_unavailable")
        else:
            price_source  = "none"
            fallback_used = True
    else:
        price_source  = "yfinance"
        fallback_used = False

    # Deduplicate warnings while preserving order
    seen: set[str] = set()
    uniq_warnings = [w for w in warnings if not (w in seen or seen.add(w))]

    return ValidationReport(
        ticker        = ticker,
        price_source  = price_source,
        fallback_used = fallback_used,
        valid_bars    = len(clean),
        dropped_bars  = dropped,
        latest_date   = latest_dt,
        warnings      = uniq_warnings,
    )


def compare_fallback_close(
    ticker: str,
    bhav_df: pd.DataFrame,
    yf_df: pd.DataFrame,
    tol: float | None = None,
) -> list[str]:
    """
    Cross-check closing prices on overlapping dates between NSE Bhavcopy and
    yfinance fallback, returning divergence warnings if they exceed `tol`.
    """
    from app.config import PRICE_VALIDATION_PREV_CLOSE_TOL

    threshold = PRICE_VALIDATION_PREV_CLOSE_TOL if tol is None else tol
    if bhav_df is None or bhav_df.empty or yf_df is None or yf_df.empty:
        return []
    common = bhav_df.index.intersection(yf_df.index)
    if len(common) == 0:
        return []
    # Check most recent overlapping trading day
    dt = common[-1]
    b_c = float(bhav_df.loc[dt, "Close"])
    y_c = float(yf_df.loc[dt, "Close"])
    if b_c > 0 and y_c > 0 and math.isfinite(b_c) and math.isfinite(y_c):
        diff = abs(y_c - b_c) / b_c
        if diff > threshold:
            dt_s = str(dt.date() if hasattr(dt, "date") else dt)
            return [f"bhavcopy_yfinance_divergence:{dt_s}:{diff:.3f}"]
    return []
