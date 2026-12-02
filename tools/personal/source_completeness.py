#!/usr/bin/env python3
"""Source-by-session completeness matrix (consolidation directive of 2 Dec 2026, section 3). Read-only: counts, coverage, hashes and the usable cutoff of each held
source for the regular sessions in a window; no row data is copied. A source that holds a row for a session is NOT assumed complete for it: each check below
states its own completeness test.

    source_completeness.py [--from 2026-11-20] [--to 2026-12-01] [--out FILE]"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
HOME = trhome.root()


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def sessions(a: dt.date, b: dt.date) -> list[dt.date]:
    from app.forecast import tradingcal as TC
    cal = TC.load_default()
    out, d = [], a
    while d <= b:
        if cal.regular(d):
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def cm(d: dt.date) -> dict:
    from app.forecast import bhavpanel as BP
    p = R / "nse-bhavcopy" / f"{d}.zip"
    if not p.exists():
        return {"present": False}
    df = BP.parse_zip(p.read_bytes())
    eq = df[df["series"].isin(["EQ", "BE", "BZ"])]
    bad = int((~np.isfinite(pd.to_numeric(eq["close"], errors="coerce"))).sum() + (pd.to_numeric(eq["close"], errors="coerce") <= 0).sum())
    return {"present": True, "rows": int(len(df)), "eq_be_bz_symbols": int(eq["symbol"].nunique()), "bad_close_rows": bad, "sha256": sha(p)}


def fo(d: dt.date) -> dict:
    p = R / "nse-fo" / f"{d}.csv.gz"
    if not p.exists():
        return {"present": False}
    df = pd.read_csv(p)
    und = next((c for c in df.columns if c.lower() in ("symbol", "underlying", "tckrsymb")), None)
    return {"present": True, "rows": int(len(df)), "underlyings": int(df[und].nunique()) if und else None, "sha256": sha(p)}


def pr(d: dt.date) -> dict:
    p = R / "nse-pr" / f"{d}-bc.csv"
    raw = R / "nse-fo-pr-raw" / "pr" / f"{d}.zip"
    return {"bc_present": p.exists(), "bc_rows": int(len(pd.read_csv(p, dtype=str))) if p.exists() else 0, "raw_zip_present": raw.exists(), "raw_sha256": sha(raw)}


def mto(d: dt.date) -> dict:
    p = R / "nse-mto" / f"{d}.dat.gz"
    if not p.exists():
        return {"present": False}
    lines = gzip.decompress(p.read_bytes()).decode("latin-1").splitlines()
    return {"present": True, "lines": len(lines), "sha256": sha(p)}


def history_last(sym: str) -> str | None:
    p = R / "history-max" / f"{sym}.csv.gz"
    if not p.exists():
        return None
    last = None
    with gzip.open(p, "rt") as fh:
        for line in fh:
            if line[:1].isdigit():
                last = line
    if not last:
        return None
    parts = last.split(",")
    return parts[0][:10] if len(parts) > 4 and parts[4] not in ("", "nan", "NaN") else parts[0][:10] + " (close NaN)"


def history_summary(ss: list[dt.date]) -> dict:
    files = sorted((R / "history-max").glob("*.csv.gz"))
    lasts = {}
    for f in files:
        lasts[f.name[:-7]] = history_last(f.name[:-7])
    vc = pd.Series(list(lasts.values())).value_counts()
    return {"symbols": len(lasts), "nsei_last": lasts.get("^NSEI"), "last_date_counts_top": {str(k): int(v) for k, v in vc.head(4).items()}, "nsei_sha256": sha(R / "history-max/^NSEI.csv.gz")}


def scan_db(ss: list[dt.date]) -> dict:
    db = HOME / "private-data/fresh-scan/ops-root/scan.sqlite"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = {}
    for d in ss:
        n, v = con.execute("select count(*), sum(close is not null and close > 0) from daily_prices where date = ? and ticker not like 'DUMMY%'", (d.isoformat(),)).fetchone()
        out[d.isoformat()] = {"rows": int(n or 0), "valid_close": int(v or 0)}
    tickers = con.execute("select count(distinct ticker) from daily_prices where ticker not like 'DUMMY%'").fetchone()[0]
    con.close()
    return {"tickers": int(tickers), "by_session": out}


def announcements(ss: list[dt.date]) -> dict:
    con = sqlite3.connect(f"file:{R / 'nse-announcements/index.sqlite'}?mode=ro", uri=True)
    out = {d.isoformat(): int(con.execute("select count(*) from ann where substr(event_date,1,10) = ?", (d.isoformat(),)).fetchone()[0]) for d in ss}
    newest = con.execute("select max(event_date), max(first_seen) from ann").fetchone()
    total = con.execute("select count(*) from ann").fetchone()[0]
    con.close()
    return {"total": int(total), "by_event_date": out, "newest_event_date": newest[0], "newest_first_seen": newest[1]}


def insider_gg() -> dict:
    newest, n = None, 0
    for f in (R / "news/nse-pit-gg").glob("*.json.gz"):
        for r in json.load(gzip.open(f)):
            n += 1
            d = r.get("date_of_filing")
            if d and (newest is None or d > newest):
                newest = d
    return {"records": n, "newest_filing_date": newest, "note": "separate restored store (corporates-pit-gg); STACK_FWD_v1 reads the old endpoint by owner decision"}


def earnings() -> dict:
    p = R / "earnings/records.json.gz"
    recs = json.loads(gzip.decompress(p.read_bytes())) if p.exists() else []
    pubs = sorted(str(r.get("publish", ""))[:10] for r in recs if r.get("publish"))
    return {"records": len(recs), "newest_publish": pubs[-1] if pubs else None, "sha256": sha(p)}


def analyst() -> dict:
    snaps = sorted(p.name for p in (R / "analyst-snapshots").iterdir() if p.is_dir())
    return {"snapshots": snaps, "latest_files": len(list((R / "analyst-snapshots" / snaps[-1]).glob("*.json"))) if snaps else 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", default="2026-11-20")
    ap.add_argument("--to", dest="b", default=None)
    ap.add_argument("--out", default=str(ROOT / "docs/forecasting/consolidation-20261202/source_completeness.json"))
    a = ap.parse_args()
    from app.forecast import tradingcal as TC
    cal = TC.load_default()
    b = dt.date.fromisoformat(a.b) if a.b else cal.last_final_session(dt.datetime.now(dt.timezone.utc))
    ss = sessions(dt.date.fromisoformat(a.a), b)
    by = {}
    for d in ss:
        by[d.isoformat()] = {"nse_cm_bhavcopy": cm(d), "nse_fo": fo(d), "nse_pr_corporate_actions": pr(d), "nse_delivery_mto": mto(d)}
    res = {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "expected_final_session": b.isoformat(), "regular_sessions": [d.isoformat() for d in ss],
           "per_session_exchange": by, "yahoo_history_max": history_summary(ss), "yahoo_scan_db": scan_db(ss), "nse_announcements": announcements(ss),
           "insider_pit_gg": insider_gg(), "earnings_as_filed": earnings(), "analyst_snapshots_yahoo": analyst(),
           "rights": {"nse_archives": "ADR-FC-01 (c) owner conduct; personal local research; nothing redistributed", "yahoo": "terms undocumented for automated use; owner's decision for personal use",
                      "sec": "declared-contact User-Agent from env SEC_UA_CONTACT; bounded sample only"}}
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
    print(json.dumps({k: res[k] for k in ("expected_final_session", "regular_sessions")}, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
