"""
SQLite database — schema definition, session management, and helpers.

All access goes through the SQLAlchemy engine returned by get_engine().
Raw table objects are used directly (no ORM models) to keep things simple and
allow easy inspection from sqlite3 CLI.
"""

from __future__ import annotations

import json
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import Engine

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        from app.config import SQLITE_DB_PATH
        db_path = Path(SQLITE_DB_PATH)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            f"sqlite:///{db_path}",
            # 30s busy-timeout so concurrent writers wait instead of erroring;
            # check_same_thread=False lets the background scan thread share it.
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        _enable_wal(_engine)
        _ensure_schema(_engine)
    return _engine


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

metadata = MetaData()

daily_prices = Table(
    "daily_prices",
    metadata,
    Column("ticker",          String, primary_key=True),
    Column("date",            Date,   primary_key=True),
    Column("open",            Float),
    Column("high",            Float),
    Column("low",             Float),
    Column("close",           Float),
    Column("volume",          Float),
    Column("raw_close",       Float),
    Column("prev_close",      Float),
    Column("adj_factor",      Float,   default=1.0),
    Column("source",          String,  default="yfinance"),
    Column("price_validated", Boolean, default=True),
)

scan_results = Table(
    "scan_results",
    metadata,
    Column("id",              Integer, primary_key=True, autoincrement=True),
    Column("ticker",          String,  nullable=False),
    Column("scan_date",       Date,    nullable=False),
    Column("name",            String),
    Column("sector",          String),
    Column("industry",        String),
    # Price info
    Column("last_price",      Float),
    Column("pct_change_1d",   Float),
    Column("week52_high",     Float),
    Column("week52_low",      Float),
    # Scores  (0-100 normalised)
    Column("composite_score",         Float),
    Column("rs_rank",                 Float),   # 1-99
    Column("rs_score",                Float),   # normalised 0-100
    Column("momentum_12_1",           Float),   # raw return
    Column("momentum_12_1_score",     Float),
    Column("trend_template_score",    Float),
    Column("trend_template_pass",     Boolean),
    Column("vcp_detected",            Boolean),
    Column("vcp_contractions",        Integer),
    Column("vcp_pivot",               Float),
    Column("vcp_score",               Float),
    Column("mansfield_stage",         Integer),
    Column("mansfield_stage2",        Boolean),
    Column("mansfield_rs",            Float),
    Column("mansfield_score",         Float),
    Column("high_proximity",          Float),   # 0-1
    Column("high_proximity_score",    Float),
    Column("frog_in_pan",             Float),   # ID metric
    Column("frog_in_pan_score",       Float),
    Column("risk_adj_momentum",       Float),   # Sharpe-like
    Column("risk_adj_score",          Float),
    Column("volume_surge",            Boolean),
    Column("pocket_pivot",            Boolean),
    Column("volume_score",            Float),
    Column("adx",                     Float),
    Column("adx_score",               Float),
    # Technicals
    Column("rsi",             Float),
    Column("macd",            Float),
    Column("macd_signal",     Float),
    Column("stoch_k",         Float),
    Column("stoch_d",         Float),
    Column("atr",             Float),
    Column("bb_upper",        Float),
    Column("bb_lower",        Float),
    Column("ma50",            Float),
    Column("ma150",           Float),
    Column("ma200",           Float),
    # Fundamentals
    Column("pe_ratio",        Float),
    Column("pb_ratio",        Float),
    Column("ev_ebitda",       Float),
    Column("revenue_growth",  Float),
    Column("earnings_growth", Float),
    Column("debt_equity",     Float),
    Column("roe",             Float),
    Column("gross_margin",    Float),
    Column("market_cap",      Float),
    Column("roce",             Float),
    Column("fundamental_pass", Boolean),
    # Risk
    Column("beta",            Float),
    Column("volatility",      Float),
    Column("max_drawdown",    Float),
    Column("sharpe",          Float),
    Column("suggested_stop",  Float),
    Column("risk_label",      String),   # Low / Medium / High
    # Sparkline — JSON array of 30 closing prices
    Column("sparkline_json",  Text),
    # Top contributing factors — JSON list of {factor, score, weight}
    Column("top_factors_json", Text),
    # Trend template criteria — JSON dict of {criterion_key: bool}
    Column("trend_template_criteria_json", Text),
    # Data provenance & validation flags
    Column("price_source",        String),
    Column("fallback_used",       Boolean),
    Column("price_warnings_json", Text),
)

fundamentals_cache = Table(
    "fundamentals_cache",
    metadata,
    Column("ticker",         String, primary_key=True),
    Column("last_updated",   DateTime),
    Column("name",           String),
    Column("sector",         String),
    Column("industry",       String),
    Column("pe_ratio",       Float),
    Column("pb_ratio",       Float),
    Column("ev_ebitda",      Float),
    Column("revenue_growth", Float),
    Column("earnings_growth",Float),
    Column("debt_equity",    Float),
    Column("roe",            Float),
    Column("gross_margin",   Float),
    Column("market_cap",     Float),
    Column("beta",           Float),
    Column("roce",           Float),
)

scan_log = Table(
    "scan_log",
    metadata,
    Column("id",            Integer, primary_key=True, autoincrement=True),
    Column("started_at",    DateTime),
    Column("finished_at",   DateTime),
    Column("tickers_scanned", Integer),
    Column("status",        String),   # running / completed / failed
    Column("error_message", Text),
)

nse_calendar = Table(
    "nse_calendar",
    metadata,
    Column("date",          Date,     primary_key=True),
    Column("status",        String,   nullable=False),  # fetched | holiday | unavailable
    Column("rows_ingested", Integer,  default=0),
    Column("updated_at",    DateTime),
)

corporate_actions = Table(
    "corporate_actions",
    metadata,
    Column("id",          Integer, primary_key=True, autoincrement=True),
    Column("ticker",      String,  nullable=False),
    Column("ex_date",     Date,    nullable=False),
    Column("action_type", String,  nullable=False),   # split | bonus | dividend
    Column("ratio",       Float,   nullable=False),   # price multiplier for date < ex_date
    Column("subject",     Text),
    Column("source",      String,  default="nse_api"),
    Column("applied",     Boolean, default=False),
)


def _enable_wal(engine: Engine) -> None:
    """WAL mode lets readers and a writer coexist without locking the whole DB."""
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL"))
        conn.execute(text("PRAGMA busy_timeout=30000"))
        conn.commit()


def _ensure_schema(engine: Engine) -> None:
    metadata.create_all(engine)
    # Add a unique constraint on (ticker, scan_date) via index if missing
    with engine.connect() as conn:
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_scan_ticker_date "
            "ON scan_results (ticker, scan_date)"
        ))
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_corp_action "
            "ON corporate_actions (ticker, ex_date, action_type)"
        ))
        # Idempotent column migrations — SQLite does not support IF NOT EXISTS
        # for ALTER TABLE ADD COLUMN, so we swallow the duplicate-column error.
        for _tbl, _col, _typedef in [
            ("daily_prices",       "raw_close",                    "REAL"),
            ("daily_prices",       "prev_close",                   "REAL"),
            ("daily_prices",       "adj_factor",                   "REAL DEFAULT 1.0"),
            ("daily_prices",       "source",                       "TEXT DEFAULT 'yfinance'"),
            ("daily_prices",       "price_validated",              "INTEGER DEFAULT 1"),
            ("scan_results",       "roce",                         "REAL"),
            ("scan_results",       "fundamental_pass",             "INTEGER"),
            ("scan_results",       "mansfield_stage",              "INTEGER"),
            ("scan_results",       "trend_template_criteria_json", "TEXT"),
            ("scan_results",       "price_source",                 "TEXT"),
            ("scan_results",       "fallback_used",                "INTEGER"),
            ("scan_results",       "price_warnings_json",          "TEXT"),
            ("fundamentals_cache", "roce",                         "REAL"),
        ]:
            try:
                conn.execute(text(f"ALTER TABLE {_tbl} ADD COLUMN {_col} {_typedef}"))
            except Exception:
                pass  # column already exists — harmless
        conn.commit()


# ---------------------------------------------------------------------------
# Price helpers
# ---------------------------------------------------------------------------

def _finite_pos(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0.0 else None


def _finite_nonneg(val: Any) -> float:
    if val is None:
        return 0.0
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) and f >= 0.0 else 0.0


def upsert_prices(
    ticker: str,
    df: pd.DataFrame,
    engine: Engine,
    source: str = "yfinance",
    overwrite_bhavcopy: bool = False,
) -> int:
    """
    Insert or replace validated OHLCV rows for a given ticker.
    Rows with missing/non-positive Close are rejected.
    When `source != 'nse_bhavcopy'` and `overwrite_bhavcopy=False`, existing
    `nse_bhavcopy` rows for the same date are preserved so yfinance fallback
    only fills missing dates.
    Returns number of rows written.
    """
    if df is None or df.empty:
        return 0

    bhav_dates: set[date] = set()
    if source != "nse_bhavcopy" and not overwrite_bhavcopy:
        with engine.connect() as conn:
            existing = conn.execute(
                text(
                    "SELECT date FROM daily_prices "
                    "WHERE ticker = :t AND source = 'nse_bhavcopy'"
                ),
                {"t": ticker},
            ).fetchall()
        for (dt_val,) in existing:
            if dt_val is not None:
                bhav_dates.add(date.fromisoformat(dt_val) if isinstance(dt_val, str) else dt_val)

    records = []
    for dt, row in df.iterrows():
        row_dt = dt.date() if hasattr(dt, "date") else dt
        if row_dt in bhav_dates:
            continue
        c = _finite_pos(row.get("Close"))
        if c is None:
            continue  # reject partial/corrupt bars with missing Close
        o = _finite_pos(row.get("Open")) or c
        h = _finite_pos(row.get("High")) or max(o, c)
        l = _finite_pos(row.get("Low")) or min(o, c)
        if h < l:
            continue
        h = max(h, o, c)
        l = min(l, o, c)
        v = _finite_nonneg(row.get("Volume"))
        prev_c = _finite_pos(row.get("PrevClose"))
        raw_c = _finite_pos(row.get("RawClose")) or c
        adj_f = _finite_pos(row.get("AdjFactor")) or 1.0
        records.append({
            "ticker":          ticker,
            "date":            row_dt,
            "open":            o,
            "high":            h,
            "low":             l,
            "close":           c,
            "volume":          v,
            "raw_close":       raw_c,
            "prev_close":      prev_c,
            "adj_factor":      adj_f,
            "source":          source,
            "price_validated": True,
        })

    if not records:
        return 0

    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT OR REPLACE INTO daily_prices "
                "(ticker, date, open, high, low, close, volume, raw_close, "
                "prev_close, adj_factor, source, price_validated) "
                "VALUES (:ticker, :date, :open, :high, :low, :close, :volume, "
                ":raw_close, :prev_close, :adj_factor, :source, :price_validated)"
            ),
            records,
        )
        conn.commit()
    return len(records)


def upsert_bhavcopy_records(records: list[dict[str, Any]], engine: Engine) -> int:
    """
    Batch-insert validated NSE Bhavcopy OHLCV rows in a single transaction.
    Automatically applies any already-applied corporate actions with ex_date > row.date
    so late/backfilled Bhavcopy dates remain on the adjusted price scale.
    """
    if not records:
        return 0

    # Fetch already-applied corporate actions to adjust historical inserts consistently
    applied_by_ticker: dict[str, list[tuple[date, str, float]]] = {}
    with engine.connect() as conn:
        ca_rows = conn.execute(
            text(
                "SELECT ticker, ex_date, action_type, ratio "
                "FROM corporate_actions WHERE applied = 1"
            )
        ).fetchall()
    for t, ex_dt, atype, ratio in ca_rows:
        dt_parsed = date.fromisoformat(ex_dt) if isinstance(ex_dt, str) else ex_dt
        applied_by_ticker.setdefault(t, []).append((dt_parsed, str(atype), float(ratio)))

    prepared: list[dict[str, Any]] = []
    for rec in records:
        row_dt = rec["date"]
        if isinstance(row_dt, str):
            row_dt = date.fromisoformat(row_dt)
        ticker = rec["ticker"]
        price_mult = 1.0
        vol_mult = 1.0
        for ex_dt, atype, ratio in applied_by_ticker.get(ticker, ()):
            if ex_dt > row_dt and ratio > 0:
                price_mult *= ratio
                if atype in ("split", "bonus"):
                    vol_mult /= ratio

        raw_c = float(rec["close"])
        prepared.append({
            "ticker":          ticker,
            "date":            row_dt,
            "open":            round(float(rec["open"]) * price_mult, 4),
            "high":            round(float(rec["high"]) * price_mult, 4),
            "low":             round(float(rec["low"]) * price_mult, 4),
            "close":           round(raw_c * price_mult, 4),
            "volume":          round(float(rec.get("volume", 0.0)) * vol_mult, 2),
            "raw_close":       raw_c,
            "prev_close":      rec.get("prev_close"),
            "adj_factor":      round(price_mult, 8),
            "source":          "nse_bhavcopy",
            "price_validated": bool(rec.get("price_validated", True)),
        })

    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT OR REPLACE INTO daily_prices "
                "(ticker, date, open, high, low, close, volume, raw_close, "
                "prev_close, adj_factor, source, price_validated) "
                "VALUES (:ticker, :date, :open, :high, :low, :close, :volume, "
                ":raw_close, :prev_close, :adj_factor, :source, :price_validated)"
            ),
            prepared,
        )
        conn.commit()
    return len(prepared)


def get_nse_calendar_map(engine: Engine, start_date: date, end_date: date) -> dict[date, str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT date, status FROM nse_calendar "
                "WHERE date >= :s AND date <= :e"
            ),
            {"s": start_date, "e": end_date},
        ).fetchall()
    out: dict[date, str] = {}
    for dt_val, status in rows:
        dt = date.fromisoformat(dt_val) if isinstance(dt_val, str) else dt_val
        out[dt] = str(status)
    return out


def record_nse_calendar(dt: date, status: str, rows_ingested: int, engine: Engine) -> None:
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT OR REPLACE INTO nse_calendar (date, status, rows_ingested, updated_at) "
                "VALUES (:d, :s, :n, :ts)"
            ),
            {
                "d": dt,
                "s": status,
                "n": int(rows_ingested),
                "ts": datetime.now(timezone.utc).replace(tzinfo=None),
            },
        )
        conn.commit()


def get_ticker_source_stats(ticker: str, engine: Engine, days: int = 380) -> dict[str, Any]:
    """Return counts and latest date per price source for `ticker`."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT source, COUNT(*), MAX(date) "
                "FROM ("
                "  SELECT source, date FROM daily_prices "
                "  WHERE ticker = :t ORDER BY date DESC LIMIT :n"
                ") "
                "GROUP BY source"
            ),
            {"t": ticker, "n": days},
        ).fetchall()
    by_source: dict[str, dict[str, Any]] = {}
    total = 0
    for src, cnt, max_dt in rows:
        key = src or "yfinance"
        by_source[key] = {"count": int(cnt), "max_date": str(max_dt) if max_dt else None}
        total += int(cnt)
    return {"total": total, "by_source": by_source}


def get_latest_bhavcopy_date(engine: Engine, ticker: str | None = None) -> date | None:
    sql = "SELECT MAX(date) FROM daily_prices WHERE source = 'nse_bhavcopy'"
    params: dict[str, Any] = {}
    if ticker is not None:
        sql += " AND ticker = :t"
        params["t"] = ticker
    with engine.connect() as conn:
        row = conn.execute(text(sql), params).fetchone()
    val = row[0] if row else None
    if val is None:
        return None
    return date.fromisoformat(val) if isinstance(val, str) else val


def record_corporate_actions(actions: list[dict[str, Any]], engine: Engine) -> int:
    """Insert newly discovered corporate actions (ignoring duplicates)."""
    if not actions:
        return 0
    inserted = 0
    with engine.connect() as conn:
        for act in actions:
            res = conn.execute(
                text(
                    "INSERT OR IGNORE INTO corporate_actions "
                    "(ticker, ex_date, action_type, ratio, subject, source, applied) "
                    "VALUES (:ticker, :ex_date, :action_type, :ratio, :subject, :source, 0)"
                ),
                {
                    "ticker":      act["ticker"],
                    "ex_date":     act["ex_date"],
                    "action_type": act["action_type"],
                    "ratio":       float(act["ratio"]),
                    "subject":     act.get("subject", ""),
                    "source":      act.get("source", "nse_api"),
                },
            )
            inserted += res.rowcount or 0
        conn.commit()
    return inserted


def get_pending_corporate_actions(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT id, ticker, ex_date, action_type, ratio, subject, source "
                "FROM corporate_actions WHERE applied = 0 ORDER BY ex_date ASC, id ASC"
            )
        ).mappings().fetchall()
    return [dict(r) for r in rows]


def get_corporate_action_dates(ticker: str, engine: Engine) -> set[date]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT ex_date FROM corporate_actions WHERE ticker = :t"),
            {"t": ticker},
        ).fetchall()
    out: set[date] = set()
    for (d,) in rows:
        if d is not None:
            out.add(date.fromisoformat(d) if isinstance(d, str) else d)
    return out


def apply_single_corporate_action(
    action_id: int,
    ticker: str,
    ex_date: date,
    action_type: str,
    ratio: float,
    engine: Engine,
) -> int:
    """
    Backward-adjust all `nse_bhavcopy` rows strictly before `ex_date` (and mark
    the action applied). Also adjusts pre-ex_date `yfinance` rows if the newest
    cached `yfinance` row predates `ex_date` (avoiding double-adjustment).
    """
    if ratio <= 0 or not math.isfinite(ratio):
        with engine.connect() as conn:
            conn.execute(
                text("UPDATE corporate_actions SET applied = 1 WHERE id = :id"),
                {"id": action_id},
            )
            conn.commit()
        return 0

    vol_mult = (1.0 / ratio) if action_type in ("split", "bonus") else 1.0
    updated = 0
    with engine.connect() as conn:
        res1 = conn.execute(
            text(
                "UPDATE daily_prices "
                "SET open = open * :r, high = high * :r, low = low * :r, "
                "    close = close * :r, volume = volume * :vm, "
                "    adj_factor = COALESCE(adj_factor, 1.0) * :r "
                "WHERE ticker = :t AND date < :ex AND source = 'nse_bhavcopy'"
            ),
            {"r": ratio, "vm": vol_mult, "t": ticker, "ex": ex_date},
        )
        updated += res1.rowcount or 0

        # Only adjust yfinance rows if we have no post-ex-date yfinance rows
        # (since post-ex-date yfinance downloads with auto_adjust=True are already adjusted).
        yf_after = conn.execute(
            text(
                "SELECT COUNT(*) FROM daily_prices "
                "WHERE ticker = :t AND date >= :ex AND source = 'yfinance'"
            ),
            {"t": ticker, "ex": ex_date},
        ).fetchone()
        if yf_after and (yf_after[0] or 0) == 0:
            res2 = conn.execute(
                text(
                    "UPDATE daily_prices "
                    "SET open = open * :r, high = high * :r, low = low * :r, "
                    "    close = close * :r, volume = volume * :vm, "
                    "    adj_factor = COALESCE(adj_factor, 1.0) * :r "
                    "WHERE ticker = :t AND date < :ex AND source = 'yfinance'"
                ),
                {"r": ratio, "vm": vol_mult, "t": ticker, "ex": ex_date},
            )
            updated += res2.rowcount or 0

        conn.execute(
            text("UPDATE corporate_actions SET ratio = :r, applied = 1 WHERE id = :id"),
            {"r": ratio, "id": action_id},
        )
        conn.commit()
    return updated


def load_prices(ticker: str, engine: Engine, days: int = 380) -> pd.DataFrame:
    """Load the most recent `days` rows for a ticker as a DataFrame."""
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "SELECT date, open, high, low, close, volume "
                "FROM daily_prices "
                "WHERE ticker = :t "
                "ORDER BY date DESC LIMIT :n"
            ),
            {"t": ticker, "n": days},
        )
        rows = result.fetchall()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["date", "Open", "High", "Low", "Close", "Volume"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    return df


def latest_price_date(ticker: str, engine: Engine) -> date | None:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT MAX(date) FROM daily_prices WHERE ticker = :t"),
            {"t": ticker},
        ).fetchone()
    val = row[0] if row else None
    if val is None:
        return None
    return date.fromisoformat(val) if isinstance(val, str) else val


# ---------------------------------------------------------------------------
# Scan-result helpers
# ---------------------------------------------------------------------------

def upsert_scan_result(record: dict[str, Any], engine: Engine) -> None:
    cols = ", ".join(record.keys())
    placeholders = ", ".join(f":{k}" for k in record.keys())
    with engine.connect() as conn:
        conn.execute(
            text(
                f"INSERT OR REPLACE INTO scan_results ({cols}) "
                f"VALUES ({placeholders})"
            ),
            record,
        )
        conn.commit()


def load_leaderboard(
    engine: Engine,
    scan_date: date | None = None,
    sector: str | None = None,
    min_price: float | None = None,
    min_rs: float | None = None,
    trend_template: bool | None = None,
    vcp: bool | None = None,
    fundamental: bool | None = None,
    sort_by: str = "composite_score",
    descending: bool = True,
    limit: int = 100,
) -> list[dict]:
    allowed_sort = {
        "composite_score", "rs_rank", "momentum_12_1", "last_price",
        "pct_change_1d", "adx", "atr", "volatility", "trend_template_score",
        "high_proximity", "vcp_score", "mansfield_score", "volume_score",
        "frog_in_pan_score", "risk_adj_score",
    }
    # Defense in depth: sort_by is f-string'd into the SQL below, so it must be
    # whitelisted to a known-safe column, never user input.
    if sort_by not in allowed_sort:
        sort_by = "composite_score"

    where_clauses = ["scan_date = :scan_date"]
    params: dict[str, Any] = {}

    if scan_date is None:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT MAX(scan_date) FROM scan_results")).fetchone()
        scan_date = row[0] if row and row[0] else date.today()
    params["scan_date"] = scan_date

    if sector:
        where_clauses.append("sector = :sector")
        params["sector"] = sector
    if min_price is not None:
        where_clauses.append("last_price >= :min_price")
        params["min_price"] = min_price
    if min_rs is not None:
        where_clauses.append("rs_rank >= :min_rs")
        params["min_rs"] = min_rs
    if trend_template is True:
        where_clauses.append("trend_template_pass = 1")
    if vcp is True:
        where_clauses.append("vcp_detected = 1")
    if fundamental is True:
        where_clauses.append("fundamental_pass = 1")

    order = "DESC" if descending else "ASC"
    sql = (
        f"SELECT * FROM scan_results "
        f"WHERE {' AND '.join(where_clauses)} "
        f"ORDER BY {sort_by} {order} "
        f"LIMIT {int(limit)}"
    )
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().fetchall()
    return [dict(r) for r in rows]


def load_scan_result(ticker: str, engine: Engine, scan_date: date | None = None) -> dict | None:
    if scan_date is None:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT MAX(scan_date) FROM scan_results")).fetchone()
        scan_date = row[0] if row and row[0] else date.today()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM scan_results WHERE ticker = :t AND scan_date = :d"),
            {"t": ticker, "d": scan_date},
        ).mappings().fetchone()
    return dict(row) if row else None


def get_sectors(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT DISTINCT sector FROM scan_results WHERE sector IS NOT NULL ORDER BY sector")
        ).fetchall()
    return [r[0] for r in rows if r[0]]


def log_scan_start(engine: Engine) -> int:
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "INSERT INTO scan_log (started_at, status) "
                "VALUES (:ts, 'running')"
            ),
            {"ts": datetime.utcnow()},
        )
        conn.commit()
        return result.lastrowid


def log_scan_end(log_id: int, tickers: int, status: str, error: str | None, engine: Engine) -> None:
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE scan_log SET finished_at=:ts, tickers_scanned=:n, "
                "status=:s, error_message=:e WHERE id=:id"
            ),
            {"ts": datetime.utcnow(), "n": tickers, "s": status, "e": error, "id": log_id},
        )
        conn.commit()


def get_last_scan_status(engine: Engine) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM scan_log ORDER BY id DESC LIMIT 1")
        ).mappings().fetchone()
    return dict(row) if row else None


def get_last_completed_scan(engine: Engine) -> dict | None:
    """Return the most recent scan_log row whose status is 'completed*'."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT * FROM scan_log "
                "WHERE status LIKE 'completed%' "
                "ORDER BY id DESC LIMIT 1"
            )
        ).mappings().fetchone()
    return dict(row) if row else None


def recover_stale_running_scans(engine: Engine) -> int:
    """
    Mark any `running` scan_log rows as failed.

    If the laptop (or container) was closed mid-scan, a `running` row can be
    left behind forever.  On startup the previous process is gone, so any
    `running` rows are by definition orphaned.  Returns number of rows fixed.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text(
                "UPDATE scan_log SET status='failed', "
                "finished_at=:ts, error_message=:msg "
                "WHERE status='running'"
            ),
            {"ts": datetime.now(timezone.utc).replace(tzinfo=None), "msg": "interrupted — process closed before scan finished"},
        )
        conn.commit()
        return result.rowcount or 0


def latest_completed_scan_age_hours(engine: Engine) -> float | None:
    """Hours since the last *completed* scan finished.  None if never completed."""
    last = get_last_completed_scan(engine)
    if not last or not last.get("finished_at"):
        return None
    finished = last["finished_at"]
    if isinstance(finished, str):
        try:
            finished = datetime.fromisoformat(finished)
        except ValueError:
            return None
    delta = datetime.now(timezone.utc).replace(tzinfo=None) - finished
    return max(0.0, delta.total_seconds() / 3600.0)
