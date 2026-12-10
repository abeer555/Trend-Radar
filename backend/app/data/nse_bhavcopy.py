"""
Official NSE India Bhavcopy & Corporate Actions client.

Uses permitted public NSE India web endpoints & archive downloads via httpx
with standard browser headers, cookie session bootstrap, and polite rate
limiting:
  - Equities UDiFF Bhavcopy (>= 2024-07-08):
      https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{YYYYMMDD}_F_0000.csv.zip
  - Equities Legacy Bhavcopy (< 2024-07-08):
      https://nsearchives.nseindia.com/content/historical/EQUITIES/{YYYY}/{MMM}/cm{DD}{MMM}{YYYY}bhav.csv.zip
  - Indices Daily Snapshot (^NSEI / Nifty 50):
      https://nsearchives.nseindia.com/content/indices/ind_close_all_{DDMMYYYY}.csv
  - Corporate Actions JSON:
      https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date=DD-MM-YYYY&to_date=DD-MM-YYYY
"""

from __future__ import annotations

import io
import logging
import math
import time
import zipfile
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pandas as pd

log = logging.getLogger(__name__)

_NSE_HOME = "https://www.nseindia.com"
_UDIFF_START_DATE = date(2024, 7, 8)
_MONTHS_UPPER = (
    "", "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)
_SERIES_PRIORITY = {"EQ": 0, "BE": 1, "BZ": 2, "SM": 3, "ST": 4}

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml,application/json,text/csv,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


def cm_bhavcopy_url(dt: date) -> str:
    """Return the official NSE CM Bhavcopy archive URL for `dt`."""
    if dt >= _UDIFF_START_DATE:
        ymd = dt.strftime("%Y%m%d")
        return f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
    mmm = _MONTHS_UPPER[dt.month]
    dd  = f"{dt.day:02d}"
    return f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{dt.year}/{mmm}/cm{dd}{mmm}{dt.year}bhav.csv.zip"


def index_bhavcopy_url(dt: date) -> str:
    """Return the official NSE daily index close CSV URL for `dt`."""
    dmy = dt.strftime("%d%m%Y")
    return f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{dmy}.csv"


class NSESession:
    """
    Polite, cookie-aware HTTP client for official NSE public archives & JSON routes.
    """

    def __init__(
        self,
        delay_sec: float | None = None,
        timeout_sec: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        from app.config import (
            NSE_HTTP_TIMEOUT_SEC,
            NSE_MAX_RETRIES,
            NSE_REQUEST_DELAY_SEC,
        )

        self.delay_sec   = NSE_REQUEST_DELAY_SEC if delay_sec is None else delay_sec
        self.timeout_sec = NSE_HTTP_TIMEOUT_SEC  if timeout_sec is None else timeout_sec
        self.max_retries = NSE_MAX_RETRIES       if max_retries is None else max_retries
        self._client: httpx.Client | None = None
        self._cookies_warm = False
        self._last_req_ts  = 0.0

    def __enter__(self) -> NSESession:
        self._ensure_client()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None
                self._cookies_warm = False

    def _ensure_client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                headers=_DEFAULT_HEADERS,
                timeout=self.timeout_sec,
                follow_redirects=True,
            )
        return self._client

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_req_ts
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)

    def _bootstrap_cookies(self, force: bool = False) -> None:
        if self._cookies_warm and not force:
            return
        client = self._ensure_client()
        self._throttle()
        try:
            resp = client.get(_NSE_HOME)
            self._last_req_ts = time.monotonic()
            if resp.status_code < 400:
                self._cookies_warm = True
        except Exception as exc:
            log.debug("NSE homepage cookie bootstrap failed: %s", exc)

    def get_bytes(self, url: str, require_cookies: bool = False) -> tuple[int, bytes | None]:
        """
        Fetch `url` politely and return `(status_code, content_bytes)`.
        Returns `(0, None)` on transport error. Does not retry on 404 (holiday).
        """
        client = self._ensure_client()
        if require_cookies:
            self._bootstrap_cookies()

        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                resp = client.get(url)
                self._last_req_ts = time.monotonic()
            except httpx.HTTPError as exc:
                log.debug("NSE request error (%s) on %s: %s", attempt + 1, url, exc)
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                return 0, None

            if resp.status_code == 200:
                return 200, resp.content
            if resp.status_code == 404:
                return 404, None
            if resp.status_code in (401, 403):
                # Refresh session cookies once and retry politely
                if attempt < self.max_retries:
                    self._bootstrap_cookies(force=True)
                    time.sleep(0.75 * (attempt + 1))
                    continue
                return resp.status_code, None
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < self.max_retries:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                return resp.status_code, None
            return resp.status_code, None

        return 0, None

    def get_json(self, url: str) -> Any | None:
        status, data = self.get_bytes(url, require_cookies=True)
        if status != 200 or not data:
            return None
        try:
            import json
            return json.loads(data.decode("utf-8"))
        except Exception as exc:
            log.warning("Invalid JSON from NSE %s: %s", url, exc)
            return None


# ---------------------------------------------------------------------------
# CSV / ZIP parsing helpers
# ---------------------------------------------------------------------------

def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return f if math.isfinite(f) else None
    s = str(val).strip().replace(",", "")
    if not s or s in ("-", "NA", "N/A", "nan", "NaN", "null"):
        return None
    try:
        f = float(s)
        return f if math.isfinite(f) else None
    except ValueError:
        return None


def _parse_nse_date(val: Any, fallback: date | None = None) -> date | None:
    if val is None:
        return fallback
    s = str(val).strip()
    if not s:
        return fallback
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return fallback


def _extract_csv_from_zip(raw_bytes: bytes) -> pd.DataFrame:
    """Read the first CSV inside a Bhavcopy ZIP (or parse raw CSV if unzipped)."""
    if raw_bytes[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csv_names:
                return pd.DataFrame()
            with zf.open(csv_names[0]) as fh:
                return pd.read_csv(fh, dtype=str, keep_default_na=False)
    return pd.read_csv(io.BytesIO(raw_bytes), dtype=str, keep_default_na=False)


def _col(df: pd.DataFrame, *candidates: str) -> str | None:
    cols = {c.strip().lower(): c for c in df.columns}
    for cand in candidates:
        found = cols.get(cand.lower())
        if found is not None:
            return found
    return None


def parse_cm_bhavcopy_bytes(
    raw_bytes: bytes,
    symbol_map: dict[str, tuple[str, str, str]],
    target_date: date | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Parse an NSE CM Bhavcopy archive (UDiFF or legacy format) and extract
    validated OHLCV records for tickers in `symbol_map`.

    Parameters
    ----------
    raw_bytes   : ZIP (or CSV) bytes from NSE Bhavcopy.
    symbol_map  : {ticker_ns: (nse_symbol, preferred_series, isin)}
    target_date : Fallback date if the CSV row lacks a parseable date.

    Returns
    -------
    (records, warnings)
    """
    warnings: list[str] = []
    df = _extract_csv_from_zip(raw_bytes)
    if df.empty:
        return [], ["empty_bhavcopy_csv"]

    df.columns = [c.strip() for c in df.columns]

    c_sym   = _col(df, "TckrSymb", "SYMBOL")
    c_ser   = _col(df, "SctySrs", "SERIES")
    c_isin  = _col(df, "ISIN")
    c_dt    = _col(df, "TradDt", "BizDt", "TIMESTAMP")
    c_open  = _col(df, "OpnPric", "OPEN")
    c_high  = _col(df, "HghPric", "HIGH")
    c_low   = _col(df, "LwPric", "LOW")
    c_close = _col(df, "ClsPric", "CLOSE")
    c_last  = _col(df, "LastPric", "LAST")
    c_prev  = _col(df, "PrvsClsPric", "PREVCLOSE")
    c_vol   = _col(df, "TtlTradgVol", "TOTTRDQTY")

    if not c_sym or not c_close:
        return [], ["missing_required_bhavcopy_columns"]

    # Build lookup tables for fast matching
    sym_to_tickers: dict[str, list[tuple[str, str]]] = {}
    isin_to_ticker: dict[str, str] = {}
    for ticker, (sym, ser, isin) in symbol_map.items():
        sym_to_tickers.setdefault(sym.upper(), []).append((ticker, ser.upper()))
        if isin:
            isin_to_ticker[isin.upper()] = ticker

    # Group candidate CSV rows by matched universe ticker, keeping highest-priority series
    matched: dict[str, tuple[int, dict[str, Any]]] = {}

    for _, row in df.iterrows():
        sym  = str(row.get(c_sym, "")).strip().upper()
        ser  = str(row.get(c_ser, "EQ")).strip().upper() if c_ser else "EQ"
        isin = str(row.get(c_isin, "")).strip().upper() if c_isin else ""

        target_ticker: str | None = None
        prio = 99

        if sym in sym_to_tickers:
            for cand_ticker, pref_ser in sym_to_tickers[sym]:
                if ser == pref_ser:
                    target_ticker = cand_ticker
                    prio = -1
                    break
                if ser in _SERIES_PRIORITY:
                    target_ticker = cand_ticker
                    prio = _SERIES_PRIORITY[ser]
        elif isin and isin in isin_to_ticker:
            # ISIN fallback handles symbol renames cleanly
            target_ticker = isin_to_ticker[isin]
            prio = _SERIES_PRIORITY.get(ser, 50)

        if target_ticker is None:
            continue

        # Only consider equity cash series unless explicitly matched to preferred series
        if prio >= 99:
            continue

        prev_match = matched.get(target_ticker)
        if prev_match is not None and prev_match[0] <= prio:
            continue

        row_dt = _parse_nse_date(row.get(c_dt) if c_dt else None, fallback=target_date)
        if row_dt is None:
            continue

        cls_p  = _to_float(row.get(c_close))
        last_p = _to_float(row.get(c_last)) if c_last else None
        used_last_fallback = False
        if cls_p is None or cls_p <= 0:
            if last_p is not None and last_p > 0:
                cls_p = last_p
                used_last_fallback = True
            else:
                continue

        open_p = _to_float(row.get(c_open)) if c_open else None
        high_p = _to_float(row.get(c_high)) if c_high else None
        low_p  = _to_float(row.get(c_low))  if c_low  else None
        prev_p = _to_float(row.get(c_prev)) if c_prev else None
        vol_v  = _to_float(row.get(c_vol))  if c_vol  else None

        if open_p is None or open_p <= 0:
            open_p = cls_p
        if high_p is None or high_p <= 0:
            high_p = max(open_p, cls_p)
        if low_p is None or low_p <= 0:
            low_p = min(open_p, cls_p)
        if high_p < low_p:
            warnings.append(f"{target_ticker}: invalid high<low on {row_dt}")
            continue

        # Enforce OHLC envelope consistency
        high_p = max(high_p, open_p, cls_p)
        low_p  = min(low_p,  open_p, cls_p)
        vol_v  = max(0.0, vol_v or 0.0)

        if used_last_fallback:
            warnings.append(f"{target_ticker}: ClsPric missing on {row_dt}, used LastPric")

        matched[target_ticker] = (
            prio,
            {
                "ticker":          target_ticker,
                "date":            row_dt,
                "open":            open_p,
                "high":            high_p,
                "low":             low_p,
                "close":           cls_p,
                "volume":          vol_v,
                "prev_close":      prev_p if (prev_p is not None and prev_p > 0) else None,
                "price_validated": True,
            },
        )

    return [item[1] for item in matched.values()], warnings


def parse_index_bhavcopy_bytes(
    raw_bytes: bytes,
    index_name: str = "Nifty 50",
    ticker: str = "^NSEI",
    target_date: date | None = None,
) -> dict[str, Any] | None:
    """
    Parse NSE `ind_close_all_DDMMYYYY.csv` and extract the record for `index_name`.
    """
    try:
        df = pd.read_csv(io.BytesIO(raw_bytes), dtype=str, keep_default_na=False)
    except Exception as exc:
        log.warning("Failed to parse index Bhavcopy CSV: %s", exc)
        return None
    if df.empty:
        return None

    df.columns = [c.strip() for c in df.columns]
    c_name  = _col(df, "Index Name")
    c_dt    = _col(df, "Index Date")
    c_open  = _col(df, "Open Index Value")
    c_high  = _col(df, "High Index Value")
    c_low   = _col(df, "Low Index Value")
    c_close = _col(df, "Closing Index Value")
    c_vol   = _col(df, "Volume")

    if not c_name or not c_close:
        return None

    target_lower = index_name.strip().lower()
    for _, row in df.iterrows():
        name_val = str(row.get(c_name, "")).strip().lower()
        if name_val != target_lower:
            continue
        cls_p = _to_float(row.get(c_close))
        if cls_p is None or cls_p <= 0:
            return None
        row_dt = _parse_nse_date(row.get(c_dt) if c_dt else None, fallback=target_date)
        if row_dt is None:
            return None
        open_p = _to_float(row.get(c_open)) if c_open else None
        high_p = _to_float(row.get(c_high)) if c_high else None
        low_p  = _to_float(row.get(c_low))  if c_low  else None
        vol_v  = _to_float(row.get(c_vol))  if c_vol  else None

        open_p = open_p if (open_p is not None and open_p > 0) else cls_p
        high_p = high_p if (high_p is not None and high_p > 0) else max(open_p, cls_p)
        low_p  = low_p  if (low_p  is not None and low_p  > 0) else min(open_p, cls_p)
        if high_p < low_p:
            return None
        high_p = max(high_p, open_p, cls_p)
        low_p  = min(low_p,  open_p, cls_p)

        return {
            "ticker":          ticker,
            "date":            row_dt,
            "open":            open_p,
            "high":            high_p,
            "low":             low_p,
            "close":           cls_p,
            "volume":          max(0.0, vol_v or 0.0),
            "prev_close":      None,
            "price_validated": True,
        }
    return None


def fetch_nse_corporate_actions(
    session: NSESession,
    from_date: date,
    to_date: date,
) -> list[dict[str, Any]]:
    """
    Fetch corporate actions from NSE's official JSON route in <=90-day chunks
    so responses are never truncated.
    """
    all_items: list[dict[str, Any]] = []
    cur_start = from_date
    while cur_start <= to_date:
        cur_end = min(cur_start + timedelta(days=89), to_date)
        url = (
            "https://www.nseindia.com/api/corporates-corporateActions"
            f"?index=equities&from_date={cur_start.strftime('%d-%m-%Y')}"
            f"&to_date={cur_end.strftime('%d-%m-%Y')}"
        )
        payload = session.get_json(url)
        if isinstance(payload, list):
            all_items.extend(payload)
        cur_start = cur_end + timedelta(days=1)
    return all_items
