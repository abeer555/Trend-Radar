#!/usr/bin/env python3
"""Workstream B acquisition (scientific rehabilitation directive, 8 Dec 2026): the A1 store-only families were absent for issuers outside TODAY's 499-name
store because their sources were COLLECTED per symbol for that store (a1r_lineage.py: store-absent rows have a source file 1.6% of the time). The exchange
still serves full histories for departed and merged symbols (probe: HDFC 2,129 announcements and 5,493 insider records; MINDTREE 1,330).

Bounded acquisition, the original collectors' own conduct (ADR-FC-01 (c) personal-use collection; honest User-Agent; one request per security, >= 3 s
apart; ordinary redirect following; no cookies; stop on HTTP 401/403/429 or repeated errors; nothing re-fetched once stored), for exactly the symbols of
the issuers that appear in the A1 issued rows and are absent from today's store (every symbol the issuer ever used), into SEPARATE stores:
    ann      nse-announcements-departed-20261208/<SYMBOL>.json.gz   (same URL as nse_announcements_backfill.py: full history)
    pit      news/nse-pit-departed-20261208/<SYMBOL>.json.gz         (same URL/window as nse_pit_sync.py: 2019-01-01 .. 2026-12-31)
    listing  nse-results-departed-20261208/<SYMBOL>.json.gz          (same filing-list request as nse_results_listing_sync.py)
The original stores are never modified. Each store keeps a manifest (sha256, retrieval time).

    departed_sources_20261208.py symbols | ann | pit | listing"""
from __future__ import annotations

import gzip
import hashlib
import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
UA = "TrendRadar-personal-research/1.0 (local, single-user)"
STORES = {"ann": R / "nse-announcements-departed-20261208", "pit": R / "news" / "nse-pit-departed-20261208", "listing": R / "nse-results-departed-20261208"}
ORIGINAL = {"ann": R / "nse-announcements", "pit": R / "news" / "nse-pit", "listing": R / "nse-results"}
URLS = {"ann": "https://www.nseindia.com/api/corporate-announcements?index=equities&from_date=01-01-2007&to_date=31-12-2026&symbol={s}",
        "pit": "https://www.nseindia.in/api/corporates-pit?index=equities&symbol={s}&from_date=01-01-2019&to_date=31-12-2026"}
DELAY = 3.2


def symbols() -> list[str]:
    """every symbol ever used by an issuer that has A1 issued rows and whose latest symbol is not in today's store (from a1r_lineage.py's rows and the
    exchange-panel identity table)."""
    import liquid250_benchmark_20261125 as L
    lin = pd.read_csv(R / "a1r-20261208" / "lineage_rows.csv.gz")
    absent = set(lin.loc[~lin.store_present, "symbol"])
    c = L.ctx()
    out = set()
    for inf in c["info"]:
        syms = list(inf["symbols"])
        if syms and syms[-1] in absent:
            out.update(syms)
    return sorted(out)


def _listing_url() -> str:
    import nse_results_listing_sync as LS
    return LS.URL


def fetch(kind: str) -> dict:
    base = STORES[kind]
    base.mkdir(parents=True, exist_ok=True)
    man_path = base / "manifest.ndjson"
    done = {json.loads(l)["symbol"] for l in man_path.read_text().splitlines() if l.strip()} if man_path.exists() else set()
    syms = [s for s in symbols() if s not in done and not (ORIGINAL[kind] / f"{s}.json.gz").exists()]
    url = URLS.get(kind) or _listing_url()
    errors, n = 0, 0
    with man_path.open("a") as man:
        i = 0
        while i < len(syms):
            s = syms[i]
            rec = {"symbol": s, "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            try:
                req = urllib.request.Request(url.format(s=urllib.parse.quote(s)), headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    raw = r.read()
                data = json.loads(raw)
                if not isinstance(data, (list, dict)):
                    raise ValueError("not JSON list/dict")
                (base / f"{s}.json.gz").write_bytes(gzip.compress(raw))
                k = len(data) if isinstance(data, list) else len(data.get("data", []) if isinstance(data.get("data", []), list) else [])
                rec.update(status="ok", n=k, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                errors = 0
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 429):
                    print("stopping: HTTP", e.code, "at", s, flush=True)
                    return {"kind": kind, "fetched": n, "stopped": f"HTTP {e.code}", "remaining": len(syms) - i}
                if e.code == 404:
                    rec.update(status="absent")
                else:
                    errors += 1
                    rec = None
            except (urllib.error.URLError, TimeoutError, OSError, ValueError, http.client.HTTPException):          # IncompleteRead included (8 Dec 2026)
                errors += 1
                rec = None
            if rec is not None:
                man.write(json.dumps(rec) + "\n")
                man.flush()
                n += 1
                i += 1
                if n % 50 == 0:
                    print(time.strftime("%H:%M:%S"), kind, "fetched", n, "of", len(syms), flush=True)
            elif errors >= 5:
                return {"kind": kind, "fetched": n, "stopped": "repeated errors", "remaining": len(syms) - i}
            else:
                time.sleep(15)
                continue
            time.sleep(DELAY)
    return {"kind": kind, "fetched": n, "symbols_requested": len(syms)}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "symbols"
    out = {"symbols": len(symbols())} if cmd == "symbols" else fetch(cmd)
    print(json.dumps(out, indent=1))
