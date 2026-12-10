"""
Corporate actions parser & historical price adjustment engine.

Handles stock splits (face-value sub-divisions / consolidations), bonus issues,
and cash dividends parsed from NSE's official corporate actions feed, with
cross-checking against Bhavcopy's official `PrvsClsPric` and optional yfinance
split fallback.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.database import (
    apply_single_corporate_action,
    get_pending_corporate_actions,
    record_corporate_actions,
)

log = logging.getLogger(__name__)

# Patterns for NSE `subject` strings
_SPLIT_RE = re.compile(
    r"(?:split|sub[\s\-]*division|consolidation).*?"
    r"(?:from|of)\s*(?:rs\.?|inr|re\.?|₹)?\s*(\d+(?:\.\d+)?)\s*/?-?"
    r".*?to\s*(?:rs\.?|inr|re\.?|₹)?\s*(\d+(?:\.\d+)?)\s*/?-?",
    re.IGNORECASE,
)
_BONUS_RE = re.compile(
    r"bonus(?:\s+issue)?\s*(?:in\s+the\s+ratio\s+of\s*)?(\d+)\s*:\s*(\d+)",
    re.IGNORECASE,
)
_DIV_RE = re.compile(
    r"(?:interim|final|special|annual)?\s*dividend"
    r"[^0-9]{0,25}(?:rs\.?|re\.?|inr|₹)\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def parse_ex_date(val: Any) -> date | None:
    if val is None:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    s = str(val).strip()
    if not s or s == "-":
        return None
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_subject_actions(subject: str) -> list[tuple[str, float]]:
    """
    Parse an NSE corporate action `subject` string into
    `[(action_type, value), ...]`:
      - ("split", price_ratio)   where price_ratio = new_fv / old_fv
      - ("bonus", price_ratio)   where price_ratio = B / (A + B) for "Bonus A:B"
      - ("dividend", cash_amt)   where cash_amt is total per-share dividend in INR
    """
    if not subject:
        return []

    out: list[tuple[str, float]] = []

    m_split = _SPLIT_RE.search(subject)
    if m_split:
        old_fv = float(m_split.group(1))
        new_fv = float(m_split.group(2))
        if old_fv > 0 and new_fv > 0 and old_fv != new_fv:
            ratio = new_fv / old_fv
            if 0.01 <= ratio <= 100.0:
                out.append(("split", round(ratio, 8)))

    m_bonus = _BONUS_RE.search(subject)
    if m_bonus:
        bonus_shares = int(m_bonus.group(1))
        held_shares  = int(m_bonus.group(2))
        if bonus_shares > 0 and held_shares > 0:
            ratio = held_shares / (bonus_shares + held_shares)
            if 0.01 <= ratio < 1.0:
                out.append(("bonus", round(ratio, 8)))

    div_matches = _DIV_RE.findall(subject)
    if div_matches:
        total_div = sum(float(x) for x in div_matches if float(x) > 0)
        if total_div > 0:
            out.append(("dividend", round(total_div, 4)))

    return out


def parse_nse_corporate_actions_payload(
    items: list[dict[str, Any]],
    symbol_map: dict[str, tuple[str, str, str]],
) -> list[dict[str, Any]]:
    """
    Convert raw NSE `/api/corporates-corporateActions` items into normalized DB
    action records filtered to tickers in `symbol_map`.
    """
    sym_lookup: dict[str, str] = {}
    isin_lookup: dict[str, str] = {}
    for ticker, (sym, _ser, isin) in symbol_map.items():
        sym_lookup[sym.upper()] = ticker
        if isin:
            isin_lookup[isin.upper()] = ticker

    parsed: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        sym  = str(item.get("symbol", "")).strip().upper()
        isin = str(item.get("isin", "")).strip().upper()
        ticker = sym_lookup.get(sym) or (isin_lookup.get(isin) if isin else None)
        if not ticker:
            continue

        ex_dt = parse_ex_date(item.get("exDate"))
        if ex_dt is None:
            continue

        subject = str(item.get("subject") or item.get("purpose") or "").strip()
        for atype, val in parse_subject_actions(subject):
            # Store dividend amount temporarily as negative/raw? Wait:
            # ratio column stores price multiplier for split/bonus, and for
            # dividend we store -cash_amt (or resolve before insert). Better:
            # store positive dividend amount in `cash_amount` inside payload
            # and resolve ratio before DB apply, OR encode cleanly!
            parsed.append({
                "ticker":      ticker,
                "ex_date":     ex_dt,
                "action_type": atype,
                "value":       val,
                "subject":     subject,
                "source":      "nse_api",
            })
    return parsed


def ingest_and_apply_corporate_actions(
    parsed_actions: list[dict[str, Any]],
    engine: Engine,
) -> int:
    """
    Resolve dividend adjustment factors against prior closing prices, record
    corporate actions in SQLite, and apply any unapplied adjustments to
    historical `daily_prices` rows. Returns count of price rows adjusted.
    """
    if parsed_actions:
        db_records: list[dict[str, Any]] = []
        for act in parsed_actions:
            atype = act["action_type"]
            val   = float(act["value"])
            if atype in ("split", "bonus"):
                ratio = val
            elif atype == "dividend":
                ratio = _compute_dividend_ratio(act["ticker"], act["ex_date"], val, engine)
                if ratio is None:
                    continue
            else:
                continue

            db_records.append({
                "ticker":      act["ticker"],
                "ex_date":     act["ex_date"],
                "action_type": atype,
                "ratio":       ratio,
                "subject":     act.get("subject", ""),
                "source":      act.get("source", "nse_api"),
            })
        record_corporate_actions(db_records, engine)

    return apply_pending_corporate_actions(engine)


def apply_pending_corporate_actions(engine: Engine) -> int:
    """Apply all pending (`applied = 0`) corporate actions in chronological order."""
    pending = get_pending_corporate_actions(engine)
    total_rows_updated = 0
    for act in pending:
        ex_dt = act["ex_date"]
        if isinstance(ex_dt, str):
            ex_dt = date.fromisoformat(ex_dt)

        ratio = float(act["ratio"])
        # Cross-validate split/bonus ratio against NSE Bhavcopy PrvsClsPric if available
        if act["action_type"] in ("split", "bonus"):
            bhav_ratio = _bhavcopy_implied_ratio(act["ticker"], ex_dt, engine)
            if bhav_ratio is not None and 0.02 <= bhav_ratio <= 20.0:
                if abs(bhav_ratio - ratio) / max(ratio, 1e-9) <= 0.10:
                    ratio = round(bhav_ratio, 8)

        updated = apply_single_corporate_action(
            action_id   = int(act["id"]),
            ticker      = str(act["ticker"]),
            ex_date     = ex_dt,
            action_type = str(act["action_type"]),
            ratio       = ratio,
            engine      = engine,
        )
        total_rows_updated += updated
        if updated > 0:
            log.info(
                "Applied %s (ratio=%.5f, ex=%s) to %d rows for %s",
                act["action_type"], ratio, ex_dt, updated, act["ticker"],
            )
    return total_rows_updated


def detect_unrecorded_prev_close_discontinuities(
    tickers: list[str],
    engine: Engine,
    tol: float | None = None,
) -> list[dict[str, Any]]:
    """
    Inspect `daily_prices` where NSE Bhavcopy's `prev_close` (`PrvsClsPric`) on
    day T differs from day T-1's `raw_close` by more than `tol`, which indicates
    an unrecorded split/bonus/special dividend on day T.
    """
    from app.config import PRICE_VALIDATION_PREV_CLOSE_TOL

    threshold = PRICE_VALIDATION_PREV_CLOSE_TOL if tol is None else tol
    suspects: list[dict[str, Any]] = []
    with engine.connect() as conn:
        for ticker in tickers:
            rows = conn.execute(
                text(
                    "SELECT date, raw_close, prev_close, source "
                    "FROM daily_prices "
                    "WHERE ticker = :t AND source = 'nse_bhavcopy' "
                    "ORDER BY date ASC"
                ),
                {"t": ticker},
            ).fetchall()
            if len(rows) < 2:
                continue
            ca_dates = {
                (date.fromisoformat(r[0]) if isinstance(r[0], str) else r[0])
                for r in conn.execute(
                    text("SELECT ex_date FROM corporate_actions WHERE ticker = :t"),
                    {"t": ticker},
                ).fetchall()
            }
            for i in range(1, len(rows)):
                prev_raw = rows[i - 1][1]
                cur_dt_s, _cur_raw, cur_prev, _src = rows[i]
                cur_dt = date.fromisoformat(cur_dt_s) if isinstance(cur_dt_s, str) else cur_dt_s
                if cur_dt in ca_dates:
                    continue
                if prev_raw and cur_prev and prev_raw > 0 and cur_prev > 0:
                    diff = abs(cur_prev - prev_raw) / prev_raw
                    if diff > threshold:
                        suspects.append({
                            "ticker":        ticker,
                            "ex_date":       cur_dt,
                            "prior_close":   float(prev_raw),
                            "bhav_prev_cls": float(cur_prev),
                            "implied_ratio": float(cur_prev) / float(prev_raw),
                        })
    return suspects


def _compute_dividend_ratio(
    ticker: str,
    ex_date: date,
    div_amount: float,
    engine: Engine,
) -> float | None:
    """Compute backward total-return adjustment factor `(P_prev - div) / P_prev`."""
    if div_amount <= 0:
        return None
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT raw_close, close FROM daily_prices "
                "WHERE ticker = :t AND date < :ex "
                "ORDER BY date DESC LIMIT 1"
            ),
            {"t": ticker, "ex": ex_date},
        ).fetchone()
    if not row:
        return None
    prior_p = float(row[0] or row[1] or 0.0)
    if prior_p <= 0 or div_amount >= prior_p * 0.5:
        return None
    ratio = (prior_p - div_amount) / prior_p
    return round(ratio, 8) if (0.2 <= ratio < 1.0 and math.isfinite(ratio)) else None


def _bhavcopy_implied_ratio(ticker: str, ex_date: date, engine: Engine) -> float | None:
    """Return `ex_date.prev_close / prior_day.raw_close` when both are Bhavcopy rows."""
    with engine.connect() as conn:
        ex_row = conn.execute(
            text(
                "SELECT prev_close FROM daily_prices "
                "WHERE ticker = :t AND date = :ex AND source = 'nse_bhavcopy'"
            ),
            {"t": ticker, "ex": ex_date},
        ).fetchone()
        if not ex_row or not ex_row[0] or float(ex_row[0]) <= 0:
            return None
        prior_row = conn.execute(
            text(
                "SELECT raw_close FROM daily_prices "
                "WHERE ticker = :t AND date < :ex AND source = 'nse_bhavcopy' "
                "ORDER BY date DESC LIMIT 1"
            ),
            {"t": ticker, "ex": ex_date},
        ).fetchone()
    if not prior_row or not prior_row[0] or float(prior_row[0]) <= 0:
        return None
    return float(ex_row[0]) / float(prior_row[0])
