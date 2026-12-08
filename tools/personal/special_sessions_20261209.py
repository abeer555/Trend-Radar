#!/usr/bin/env python3
"""Special-session census and acquisition (release directive of 9 Dec 2026, Part IV s10).

Inventory: the 19 gaps found on 8 Dec by unheld_sessions_scan_20261208.py (research/breadth-incident-20261208/unheld_sessions.json): two consecutive
HELD daily files whose later PREVCLOSE differs from the earlier CLOSE for most names, i.e. a session traded in between whose file is not held.
The dates are never assumed: every calendar day strictly between the two files is requested from the exchange's own archive, and a session is
established only by an official file that (a) parses, (b) carries the requested trade date where the format records it, (c) chains: its CLOSE equals
the next held file's PREVCLOSE and its PREVCLOSE equals the previous held file's CLOSE for >= 95% of common symbols.

Isolation: files go to research/special-sessions-20261209/ (never nse-bhavcopy/, which registered readers glob; history-max is not touched).
Conduct: the existing collectors' route and conduct (honest User-Agent, >= 1.2 s apart, stop on 401/403/429 or a non-file response).
Also fetched per established session: the PR zip (corporate actions, MCAP) and the official index close file (Nifty 50).

    special_sessions_20261209.py census     -> special-sessions-20261209/census.json (+ files)"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
import bhavcopy_backfill as BB  # noqa: E402
import nse_fo_pr_backfill as FB  # noqa: E402
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "special-sessions-20261209"
GAPS = RES / "breadth-incident-20261208" / "unheld_sessions.json"


def idx_url(d: dt.date) -> str:
    return f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{d:%d%m%Y}.csv"


def fetch_text(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": BB.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise SystemExit(f"stopping: HTTP {e.code} at {url}")
        return None
    if raw.lstrip()[:1] == b"<":
        raise SystemExit(f"stopping: HTML instead of a file (possible block page) at {url}")
    return raw


def frame(raw: bytes) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), encoding="latin-1", low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    m = {"TckrSymb": "symbol", "SctySrs": "series", "ClsPric": "close", "PrvsClsgPric": "prevclose", "TradDt": "tdate"} if "TckrSymb" in df.columns else \
        {"SYMBOL": "symbol", "SERIES": "series", "CLOSE": "close", "PREVCLOSE": "prevclose", "TIMESTAMP": "tdate"}
    df = df[[c for c in m if c in df.columns]].rename(columns=m)
    df["symbol"] = df.symbol.astype(str).str.strip()
    df["series"] = df.series.astype(str).str.strip()
    df = df[df.series.isin(["EQ", "BE", "BZ"])].drop_duplicates("symbol", keep="last").set_index("symbol")
    return df


def chain_share(a: pd.DataFrame, b: pd.DataFrame) -> tuple[float, int]:
    """share of common symbols with b.prevclose == a.close (to the paisa)."""
    j = a[["close"]].join(b[["prevclose"]], how="inner")
    j = j[(pd.to_numeric(j.close, errors="coerce") > 0) & (pd.to_numeric(j.prevclose, errors="coerce") > 0)]
    if not len(j):
        return 0.0, 0
    return float((abs(pd.to_numeric(j.close) - pd.to_numeric(j.prevclose)) < 0.005).mean()), len(j)


def census() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    gaps = json.loads(GAPS.read_text())["unheld_session_gaps"]
    held = RES / "nse-bhavcopy"
    res = []
    for g in gaps:
        a, b = dt.date.fromisoformat(g["after_file"]), dt.date.fromisoformat(g["before_file"])
        fa, fb = frame((held / f"{a}.zip").read_bytes()), frame((held / f"{b}.zip").read_bytes())
        rec = {"after_file": str(a), "before_file": str(b), "candidates": [], "sessions": []}
        for k in range(1, (b - a).days):
            d = a + dt.timedelta(days=k)
            dst = OUT / f"{d}.zip"
            raw = dst.read_bytes() if dst.exists() else FB.fetch(BB.url_for(d))
            time.sleep(BB.DELAY)
            rec["candidates"].append({"date": str(d), "weekday": d.strftime("%a"), "cm_file": raw is not None})
            if raw is None:
                continue
            dst.write_bytes(raw)
            f = frame(raw)
            td = sorted(set(str(x) for x in f.get("tdate", pd.Series(dtype=str)).dropna().unique()))[:3]
            up, n_up = chain_share(fa, f)
            down, n_down = chain_share(f, fb)
            s = {"date": str(d), "weekday": d.strftime("%a"), "sha256": hashlib.sha256(raw).hexdigest(), "rows_eq_be_bz": int(len(f)), "file_trade_date": td,
                 "prevclose_equals_previous_held_close": up, "common_prev": n_up, "next_held_prevclose_equals_close": down, "common_next": n_down}
            for kind, url, name in (("pr", FB.pr_url(d), f"{d}-PR.zip"), ("index_close", idx_url(d), f"{d}-ind_close_all.csv")):
                p = OUT / name
                if not p.exists():
                    x = FB.fetch(url) if kind == "pr" else fetch_text(url)
                    time.sleep(BB.DELAY)
                    if x is not None:
                        p.write_bytes(x)
                s[kind] = {"held": p.exists(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None}
            if s["index_close"]["held"]:
                ic = pd.read_csv(OUT / f"{d}-ind_close_all.csv")
                ic.columns = [c.strip() for c in ic.columns]
                row = ic[ic.iloc[:, 0].astype(str).str.strip().str.upper() == "NIFTY 50"]
                s["nifty50_close"] = float(row["Closing Index Value"].iloc[0]) if len(row) and "Closing Index Value" in row else None
            rec["sessions"].append(s)
        # the chain must be complete: previous -> sessions -> next, each link >= 95%
        seq = [fa] + [frame((OUT / f"{s['date']}.zip").read_bytes()) for s in rec["sessions"]] + [fb]
        links = [chain_share(seq[k], seq[k + 1])[0] for k in range(len(seq) - 1)]
        rec["chain_links"] = links
        rec["status"] = ("ESTABLISHED" if rec["sessions"] and min(links) >= 0.95 else
                         "FILE_FOUND_CHAIN_INCOMPLETE" if rec["sessions"] else "NOT_RECOVERED_NO_OFFICIAL_FILE")
        res.append(rec)
        print(rec["after_file"], rec["before_file"], [s["date"] for s in rec["sessions"]], [round(x, 3) for x in links], rec["status"], flush=True)
    body = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "source_inventory": str(GAPS), "isolated_store": str(OUT), "gaps": res,
            "summary": {k: sum(1 for r in res if r["status"] == k) for k in ("ESTABLISHED", "FILE_FOUND_CHAIN_INCOMPLETE", "NOT_RECOVERED_NO_OFFICIAL_FILE")}}
    (OUT / "census.json").write_text(json.dumps(body, indent=1))
    return body["summary"]


if __name__ == "__main__":
    print(json.dumps({"census": census}[sys.argv[1]](), indent=1))
