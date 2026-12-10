"""
Unit & integration tests for NSE Bhavcopy ingestion, corporate actions,
closing-price validation, and flagged yfinance fallback.
All tests are self-contained (mocked HTTP / yfinance, temp SQLite DB).
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, text

from app.data.corporate_actions import (
    detect_unrecorded_prev_close_discontinuities,
    ingest_and_apply_corporate_actions,
    parse_nse_corporate_actions_payload,
    parse_subject_actions,
)
from app.data.nse_bhavcopy import (
    cm_bhavcopy_url,
    index_bhavcopy_url,
    parse_cm_bhavcopy_bytes,
    parse_index_bhavcopy_bytes,
)
from app.data.validator import (
    compare_fallback_close,
    sanitize_ohlcv_df,
    validate_series_and_provenance,
)
from app.database import (
    _enable_wal,
    _ensure_schema,
    load_prices,
    upsert_bhavcopy_records,
    upsert_prices,
)


def _zip_csv(csv_text: str, filename: str = "bhav.csv") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(filename, csv_text)
    return buf.getvalue()


def _fresh_engine():
    tmp = tempfile.mktemp(suffix=".db")
    e = create_engine(f"sqlite:///{tmp}", connect_args={"check_same_thread": False})
    _enable_wal(e)
    _ensure_schema(e)
    return e, tmp


def _cleanup_db(tmp: str) -> None:
    for suffix in ("", "-wal", "-shm"):
        try:
            if os.path.exists(tmp + suffix):
                os.remove(tmp + suffix)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# URL & Bhavcopy Parsing
# ---------------------------------------------------------------------------

class TestNSEBhavcopyParsing:
    def test_urls_udiff_vs_legacy_and_index(self):
        assert "BhavCopy_NSE_CM_0_0_0_20251208_F_0000.csv.zip" in cm_bhavcopy_url(date(2025, 12, 8))
        assert "cm05JUL2024bhav.csv.zip" in cm_bhavcopy_url(date(2024, 7, 5))
        assert "ind_close_all_08122025.csv" in index_bhavcopy_url(date(2025, 12, 8))

    def test_udiff_parse_series_priority_isin_fallback_and_bad_rows(self):
        csv_text = "\n".join([
            "TradDt,BizDt,TckrSymb,SctySrs,ISIN,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsPric,TtlTradgVol",
            # Preferred EQ row vs BL row for RELIANCE
            "2025-12-08,2025-12-08,RELIANCE,BL,INE002A01018,1200,1200,1200,1200,1200,1200,100",
            "2025-12-08,2025-12-08,RELIANCE,EQ,INE002A01018,1300,1325,1295,1320.5,1319,1305,5400000",
            # Renamed symbol matched via ISIN
            "2025-12-08,2025-12-08,ETERNAL,EQ,INE758T01015,250,260,248,258,257.5,252,1000000",
            # Missing ClsPric -> LastPric fallback with warning
            "2025-12-08,2025-12-08,TCS,EQ,INE467B01029,4000,4050,3980,0,4020,4010,900000",
            # Invalid High < Low -> rejected
            "2025-12-08,2025-12-08,INFY,EQ,INE009A01021,1800,1700,1850,1800,1800,1790,500000",
        ])
        smap = {
            "RELIANCE.NS": ("RELIANCE", "EQ", "INE002A01018"),
            "ZOMATO.NS":   ("ZOMATO",   "EQ", "INE758T01015"),
            "TCS.NS":      ("TCS",      "EQ", "INE467B01029"),
            "INFY.NS":     ("INFY",     "EQ", "INE009A01021"),
        }
        records, warns = parse_cm_bhavcopy_bytes(_zip_csv(csv_text), smap)
        by_t = {r["ticker"]: r for r in records}

        assert by_t["RELIANCE.NS"]["close"] == pytest.approx(1320.5)
        assert by_t["RELIANCE.NS"]["prev_close"] == pytest.approx(1305.0)
        assert by_t["ZOMATO.NS"]["close"] == pytest.approx(258.0)
        assert by_t["TCS.NS"]["close"] == pytest.approx(4020.0)
        assert "INFY.NS" not in by_t
        assert any("TCS.NS" in w and "LastPric" in w for w in warns)
        assert any("INFY.NS" in w and "high<low" in w for w in warns)

    def test_legacy_bhavcopy_and_index_bhavcopy(self):
        legacy_csv = "\n".join([
            "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TIMESTAMP,ISIN",
            "HDFCBANK,EQ,1600,1625,1595,1618.2,1617,1602,3200000,05-JUL-2024,INE040A01034",
        ])
        smap = {"HDFCBANK.NS": ("HDFCBANK", "EQ", "INE040A01034")}
        recs, _ = parse_cm_bhavcopy_bytes(_zip_csv(legacy_csv), smap)
        assert len(recs) == 1
        assert recs[0]["date"] == date(2024, 7, 5)
        assert recs[0]["close"] == pytest.approx(1618.2)

        idx_csv = "\n".join([
            "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Points Change,Change(%),Volume,Turnover (Rs. Cr.),P/E,P/B,Div Yield",
            "Nifty 50,08-12-2025,24500.1,24650.0,24480.5,24610.75,110.65,0.45,250000000,25000,22.1,3.5,1.2",
            "Nifty Bank,08-12-2025,-,-,-,52100.0,100,0.2,-,-,-,-,-",
        ])
        idx_rec = parse_index_bhavcopy_bytes(idx_csv.encode("utf-8"), index_name="Nifty 50", ticker="^NSEI")
        assert idx_rec is not None
        assert idx_rec["date"] == date(2025, 12, 8)
        assert idx_rec["close"] == pytest.approx(24610.75)


# ---------------------------------------------------------------------------
# Corporate Actions Parsing & Adjustment
# ---------------------------------------------------------------------------

class TestCorporateActions:
    def test_parse_subject_actions_split_bonus_dividend(self):
        assert parse_subject_actions(
            "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share"
        ) == [("split", pytest.approx(0.2))]

        assert parse_subject_actions("Bonus 1:1") == [("bonus", pytest.approx(0.5))]
        assert parse_subject_actions("Bonus Issue in the ratio of 3:2") == [("bonus", pytest.approx(0.4))]
        assert parse_subject_actions(
            "Final Dividend - Rs 10 Per Share / Special Dividend - Rs 5 Per Share"
        ) == [("dividend", pytest.approx(15.0))]

    def test_corporate_action_adjustment_and_late_backfill_no_double_adjust(self):
        e, tmp = _fresh_engine()
        try:
            # Ingest Day 1 (pre-split) and Day 2 (post-split 1:5)
            upsert_bhavcopy_records([
                {
                    "ticker": "SPLIT.NS", "date": date(2025, 10, 10),
                    "open": 990, "high": 1010, "low": 980, "close": 1000.0,
                    "volume": 100_000, "prev_close": 995.0,
                },
                {
                    "ticker": "SPLIT.NS", "date": date(2025, 10, 13),
                    "open": 200, "high": 212, "low": 198, "close": 210.0,
                    "volume": 500_000, "prev_close": 200.0,
                },
            ], e)

            smap = {"SPLIT.NS": ("SPLIT", "EQ", "INE000A01011")}
            parsed = parse_nse_corporate_actions_payload([
                {
                    "symbol": "SPLIT",
                    "exDate": "13-Oct-2025",
                    "subject": "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share",
                }
            ], smap)
            adjusted_rows = ingest_and_apply_corporate_actions(parsed, e)
            assert adjusted_rows == 1

            # Running a second time must be a no-op (never double-adjust)
            assert ingest_and_apply_corporate_actions(parsed, e) == 0

            # Now backfill an even earlier date (< ex_date): should auto-adjust on insert!
            upsert_bhavcopy_records([
                {
                    "ticker": "SPLIT.NS", "date": date(2025, 10, 9),
                    "open": 950, "high": 970, "low": 945, "close": 960.0,
                    "volume": 80_000, "prev_close": 950.0,
                }
            ], e)

            df = load_prices("SPLIT.NS", e)
            assert df.loc[pd.Timestamp("2025-10-09"), "Close"] == pytest.approx(192.0)
            assert df.loc[pd.Timestamp("2025-10-10"), "Close"] == pytest.approx(200.0)
            assert df.loc[pd.Timestamp("2025-10-10"), "Volume"] == pytest.approx(500_000.0)
            assert df.loc[pd.Timestamp("2025-10-13"), "Close"] == pytest.approx(210.0)
        finally:
            _cleanup_db(tmp)

    def test_detect_unrecorded_prev_close_discontinuity(self):
        e, tmp = _fresh_engine()
        try:
            upsert_bhavcopy_records([
                {
                    "ticker": "BONUS.NS", "date": date(2025, 11, 5),
                    "open": 490, "high": 505, "low": 488, "close": 500.0,
                    "volume": 1000, "prev_close": 495.0,
                },
                {
                    "ticker": "BONUS.NS", "date": date(2025, 11, 6),
                    "open": 250, "high": 260, "low": 248, "close": 255.0,
                    "volume": 2000, "prev_close": 250.0,
                },
            ], e)
            suspects = detect_unrecorded_prev_close_discontinuities(["BONUS.NS"], e)
            assert len(suspects) == 1
            assert suspects[0]["ex_date"] == date(2025, 11, 6)
            assert suspects[0]["implied_ratio"] == pytest.approx(0.5)
        finally:
            _cleanup_db(tmp)


# ---------------------------------------------------------------------------
# Price Validation & Fallback Flagging
# ---------------------------------------------------------------------------

class TestValidationAndFallback:
    def test_sanitize_drops_nan_and_negative_closes(self):
        idx = pd.date_range("2025-12-01", periods=4, freq="B")
        df = pd.DataFrame({
            "Open":   [100.0, np.nan, 102.0, 103.0],
            "High":   [105.0, 104.0, 106.0, 100.0],  # bar 3 has High < Low
            "Low":    [99.0,  100.0, 101.0, 105.0],
            "Close":  [104.0, np.nan, 105.0, -5.0],  # bar 1 NaN, bar 3 negative
            "Volume": [1000,  500,   1200,  900],
        }, index=idx)
        clean, dropped = sanitize_ohlcv_df(df)
        assert len(clean) == 2
        assert dropped == 2

    def test_yfinance_fallback_never_overwrites_bhavcopy(self):
        e, tmp = _fresh_engine()
        try:
            upsert_bhavcopy_records([
                {
                    "ticker": "RELIANCE.NS", "date": date(2025, 12, 8),
                    "open": 1300, "high": 1325, "low": 1295, "close": 1320.5,
                    "volume": 5_000_000, "prev_close": 1305.0,
                }
            ], e)

            # Simulate yfinance fallback returning overlapping 2025-12-08 with a
            # slightly different close plus an earlier missing date 2025-12-05
            yf_df = pd.DataFrame({
                "Open":   [1290.0, 1301.0],
                "High":   [1310.0, 1328.0],
                "Low":    [1285.0, 1296.0],
                "Close":  [1305.0, 1318.0],
                "Volume": [4_000_000, 4_900_000],
            }, index=pd.to_datetime(["2025-12-05", "2025-12-08"]))

            upsert_prices("RELIANCE.NS", yf_df, e, source="yfinance", overwrite_bhavcopy=False)

            df = load_prices("RELIANCE.NS", e)
            # 2025-12-08 MUST still carry the official Bhavcopy close (1320.5)
            assert df.loc[pd.Timestamp("2025-12-08"), "Close"] == pytest.approx(1320.5)
            # 2025-12-05 gap was filled from yfinance
            assert df.loc[pd.Timestamp("2025-12-05"), "Close"] == pytest.approx(1305.0)

            report = validate_series_and_provenance(
                df,
                "RELIANCE.NS",
                source_stats={"total": 2, "by_source": {
                    "nse_bhavcopy": {"count": 1},
                    "yfinance":     {"count": 1},
                }},
                primary_configured="nse_bhavcopy",
            )
            assert report.price_source == "mixed_fallback"
            assert report.fallback_used is True
            assert "yfinance_fallback:partial_gap_fill" in report.warnings
        finally:
            _cleanup_db(tmp)

    def test_compare_fallback_close_flags_divergence(self):
        d = pd.to_datetime(["2025-12-05"])
        bhav = pd.DataFrame({"Close": [100.0]}, index=d)
        yf_d = pd.DataFrame({"Close": [105.0]}, index=d)
        warns = compare_fallback_close("TEST.NS", bhav, yf_d, tol=0.02)
        assert len(warns) == 1
        assert "bhavcopy_yfinance_divergence" in warns[0]

    def test_end_to_end_primary_and_flagged_fallback_pipeline(self):
        """
        Verify _refresh_prices_nse_primary:
          1. Ingests CM Bhavcopy + Nifty 50 Index Bhavcopy.
          2. Caches 404 past weekdays as 'holiday' in nse_calendar.
          3. Triggers flagged yfinance fallback ONLY for missing/incomplete tickers
             without overwriting valid nse_bhavcopy bars.
        """
        from unittest.mock import patch
        import app.data.fetcher as fetcher
        from app.database import get_nse_calendar_map

        e, tmp = _fresh_engine()
        try:
            today = date(2025, 12, 8)
            d1 = date(2025, 12, 4)
            d2 = date(2025, 12, 5)  # holiday (404)
            d3 = date(2025, 12, 8)

            # Pre-seed 200 valid Bhavcopy bars for RELIANCE.NS & ^NSEI prior to d1
            hist_records = []
            cur = d1 - timedelta(days=300)
            while cur < d1:
                if cur.weekday() < 5:
                    hist_records.append({
                        "ticker": "RELIANCE.NS", "date": cur,
                        "open": 1280, "high": 1300, "low": 1275, "close": 1290.0,
                        "volume": 900_000, "prev_close": 1285.0,
                    })
                    hist_records.append({
                        "ticker": "^NSEI", "date": cur,
                        "open": 24300, "high": 24450, "low": 24250, "close": 24400.0,
                        "volume": 1000, "prev_close": None,
                    })
                cur += timedelta(days=1)
            upsert_bhavcopy_records(hist_records, e)

            cm_d1 = "\n".join([
                "TradDt,TckrSymb,SctySrs,ISIN,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsPric,TtlTradgVol",
                "2025-12-04,RELIANCE,EQ,INE002A01018,1290,1310,1285,1300,1300,1290,1000000",
            ])
            cm_d3 = "\n".join([
                "TradDt,TckrSymb,SctySrs,ISIN,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsPric,TtlTradgVol",
                "2025-12-08,RELIANCE,EQ,INE002A01018,1305,1325,1300,1320,1320,1300,1200000",
            ])
            idx_d1 = "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Volume\nNifty 50,04-12-2025,24400,24500,24350,24450,1000\n"
            idx_d3 = "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Volume\nNifty 50,08-12-2025,24500,24650,24450,24600,1200\n"

            class FakeSession:
                def __enter__(self): return self
                def __exit__(self, *a): pass
                def get_bytes(self, url, require_cookies=False):
                    if "20251204" in url: return 200, _zip_csv(cm_d1)
                    if "20251205" in url: return 404, None
                    if "20251208" in url: return 200, _zip_csv(cm_d3)
                    if "04122025" in url: return 200, idx_d1.encode("utf-8")
                    if "05122025" in url: return 404, None
                    if "08122025" in url: return 200, idx_d3.encode("utf-8")
                    return 404, None
                def get_json(self, url):
                    return []

            # Pre-seed nse_calendar so only d1..d3 are queried
            with e.connect() as conn:
                cur = today - timedelta(days=400)
                while cur < d1:
                    if cur.weekday() < 5:
                        conn.execute(
                            text("INSERT OR REPLACE INTO nse_calendar (date, status, rows_ingested) VALUES (:d, 'holiday', 0)"),
                            {"d": cur},
                        )
                    cur += timedelta(days=1)
                conn.commit()

            yf_fallback_df = pd.DataFrame({
                "Open": [100.0, 102.0], "High": [103.0, 105.0],
                "Low": [99.0, 101.0], "Close": [101.0, 104.0], "Volume": [5000, 6000],
            }, index=pd.to_datetime(["2025-12-04", "2025-12-08"]))

            with (
                patch.object(fetcher, "_ist_today", return_value=today),
                patch.object(fetcher, "NSESession", FakeSession),
                patch.object(fetcher, "load_nse_symbol_map", return_value={
                    "RELIANCE.NS": ("RELIANCE", "EQ", "INE002A01018"),
                    "MISSING.NS":  ("MISSING",  "EQ", "INE999A01011"),
                }),
                patch.object(fetcher, "_download_yfinance_frames", return_value={"MISSING.NS": yf_fallback_df}) as mock_yf,
            ):
                summary = fetcher._refresh_prices_nse_primary(["RELIANCE.NS", "MISSING.NS", "^NSEI"], e)

            assert summary["primary_source"] == "nse_bhavcopy"
            assert summary["bhavcopy_days"] == 2
            assert summary["fallback_count"] == 1
            mock_yf.assert_called_once_with(["MISSING.NS"])

            cal = get_nse_calendar_map(e, d1, d3)
            assert cal[d1] == "fetched"
            assert cal[d2] == "holiday"
            assert cal[d3] == "fetched"

            rel_rep = fetcher.get_ticker_validation_report("RELIANCE.NS", load_prices("RELIANCE.NS", e), e)
            assert rel_rep.price_source == "nse_bhavcopy"
            assert rel_rep.fallback_used is False

            miss_rep = fetcher.get_ticker_validation_report("MISSING.NS", load_prices("MISSING.NS", e), e)
            assert miss_rep.price_source == "yfinance_fallback"
            assert miss_rep.fallback_used is True
        finally:
            _cleanup_db(tmp)
