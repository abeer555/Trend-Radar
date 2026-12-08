#!/usr/bin/env python3
"""Departed-issuer and earlier-public earnings documents (directive of 8 Dec 2026, Part V section 14). Outcome-blind: no return, label or forecast is read.

  census        issuer-period-document census from the ORIGINAL filing listings held (store listings nse-results/ + nse-integrated/, departed listings
                nse-results-departed-20261208/), over the A1 forecasting population: which documents are held, which are missing, by basis, format,
                year, membership group; which missing documents the A1 EARNINGS definitions need (the latest quarter AND its year-ago comparator on the same
                basis); the consolidated-first gap (earlier-public standalone filings never fetched). Writes census.json + queue.csv.gz.
  pilot-freeze  freeze a stratified pilot (years x format x basis x {departed, surviving}) from the queue BEFORE any fetch; hash recorded
  fetch         fetch queued documents (pilot first, then the rest in priority order) into the SEPARATE store nse-results-docs-rehab-20261208/ with the
                original collector's conduct (nse_results_docs_sync.py): honest User-Agent, >= 1.5 s apart, no cookies, stop on HTTP 401/403/429, on a
                non-document response or on repeated errors; a 404 is 'absent'; resumable (a stored seq is never re-fetched); --max N bounds a batch;
                --until 'YYYY-MM-DD HH:MM' (IST) stops before a deadline (the Friday refresh is never endangered)
  evaluate      parse the fetched documents with backend/app/forecast/earnings.py (the same parser as the store): parse success, usable share, timestamp
                validity, period/identity agreement with the listing row, unit sanity, storage and time per document
  status        counts only

The original stores (nse-results-docs/, earnings/records.json.gz) are never modified."""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

R = trhome.research()
OUT = R / "earnings-rehab-20261208"
STORE = R / "nse-results-docs-rehab-20261208"
UA = "TrendRadar-personal-research/1.0 (local, single-user)"
DELAY = 1.5
IST = ZoneInfo("Asia/Kolkata")


def _rows(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("*.json.gz")):
        try:
            out += json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError, EOFError):
            pass
    return out


def _d(s):
    try:
        return dt.datetime.strptime(s, "%d-%b-%Y").date()
    except (TypeError, ValueError):
        return None


def census() -> dict:
    import nse_results_docs_sync as DS
    OUT.mkdir(parents=True, exist_ok=True)
    held = {}
    for line in (R / "nse-results-docs" / "manifest.ndjson").read_text().splitlines():
        if line.strip():
            m = json.loads(line)
            held[m["seq"]] = m["status"]
    store_rows = DS.load_listing()
    dep_rows = _rows(R / "nse-results-departed-20261208")
    # A1 population: issuers (by every symbol they used) with A1 rows, membership group, first/last origin
    lin = pd.read_csv(R / "a1r-20261208" / "lineage_rows.csv.gz", usecols=["origin", "symbol", "store_present"])
    grp = lin.groupby("symbol").agg(first=("origin", "min"), last=("origin", "max"), present=("store_present", "max"), rows=("origin", "size"))
    import liquid250_benchmark_20261125 as L
    c = L.ctx()
    sym_issuer = {}
    for a, inf in enumerate(c["info"]):
        latest = inf["symbols"][-1]
        if latest in grp.index:
            for s in inf["symbols"]:
                sym_issuer.setdefault(s, set()).add(latest)
    amb = {s for s, v in sym_issuer.items() if len(v) > 1}
    rows, seen = [], set()
    for src, rr in (("store_listing", store_rows), ("departed_listing", dep_rows)):
        for r in rr:
            if r["seqNumber"] in seen:
                continue
            seen.add(r["seqNumber"])
            iss = sym_issuer.get(r["symbol"])
            if not iss or r["symbol"] in amb:
                continue
            latest = next(iter(iss))
            g = grp.loc[latest]
            pe = _d(r["toDate"])
            st = DS.stamp(r)
            fmt_ok = r["format"] == "New" or st >= "2012-01-01"            # the original collector's scope (old-format HTML from 2012)
            rows.append({"seq": r["seqNumber"], "symbol": r["symbol"], "issuer": latest, "member_today": bool(g["present"]), "period_end": pe.isoformat() if pe else None,
                         "basis": "CONSOLIDATED" if r["consolidated"] == "Consolidated" else "STANDALONE", "format": r["format"], "stamp": st, "source": src,
                         "url_present": DS.url_of(r) is not None, "in_collector_scope": fmt_ok, "held": held.get(r["seqNumber"]), "first_origin": g["first"], "last_origin": g["last"]})
    df = pd.DataFrame(rows)
    df = df[df["period_end"].notna()]
    # relevance: a period whose filing could be the latest-known quarter at some A1 origin of the issuer, or the year-ago comparator of one
    fo = pd.to_datetime(df["first_origin"])
    lo = pd.to_datetime(df["last_origin"])
    pe = pd.to_datetime(df["period_end"])
    df["needed_latest"] = (pe <= lo) & (pe >= fo - pd.Timedelta(days=200))
    df["needed_comparator"] = ~df["needed_latest"] & (pe <= lo - pd.Timedelta(days=330)) & (pe >= fo - pd.Timedelta(days=200 + 400))
    df["needed"] = df["needed_latest"] | df["needed_comparator"]
    # consolidated-first rule of the original collector vs every basis
    first_rule = set()
    for (s, p), g in df.groupby(["symbol", "period_end"]):
        cons = g[g["basis"] == "CONSOLIDATED"]
        first_rule.update((cons if len(cons) else g)["seq"])
    df["consolidated_first_rule"] = df["seq"].isin(first_rule)
    # earlier-public: per (issuer, period) the earliest stamp across bases
    df["earliest_for_period"] = df["stamp"] == df.groupby(["issuer", "period_end"])["stamp"].transform("min")
    df["missing"] = df["held"].ne("ok") & df["held"].ne("absent") & df["held"].ne("no_link") & df["held"].ne("empty")
    q = df[df["needed"] & df["missing"] & df["in_collector_scope"] & df["url_present"]].copy()
    # priority: departed issuers' latest-quarter documents first (earliest-public basis first), then comparators, then surviving issuers' earlier-public standalone
    q["priority"] = np.select([~q["member_today"] & q["needed_latest"] & q["earliest_for_period"], ~q["member_today"] & q["needed_latest"], ~q["member_today"],
                               q["member_today"] & q["earliest_for_period"]], [0, 1, 2, 3], 4)
    q = q.sort_values(["priority", "stamp", "seq"])
    q.to_csv(OUT / "queue.csv.gz", index=False)
    yr = pd.to_datetime(q["period_end"]).dt.year
    mem = lambda x: "member_today" if x else "departed"   # noqa: E731
    summ = {
        "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "outcome_blind": True,
        "listing_rows": {"store_listing": len(store_rows), "departed_listing": len(dep_rows)},
        "population_issuers": int(grp.shape[0]), "ambiguous_symbols_excluded": sorted(amb),
        "rows_in_population": int(len(df)), "needed": int(df["needed"].sum()),
        "held_by_group": {mem(k): {"needed": int(v["needed"].sum()), "needed_held_ok": int((v["needed"] & v["held"].eq("ok")).sum())} for k, v in df.groupby("member_today")},
        "consolidated_first_gap": {"needed_not_selected_by_rule_and_missing": int((df["needed"] & ~df["consolidated_first_rule"] & df["missing"]).sum()),
                                   "of_which_earliest_public_for_their_period": int((df["needed"] & ~df["consolidated_first_rule"] & df["missing"] & df["earliest_for_period"]).sum())},
        "out_of_collector_scope_needed": int((df["needed"] & ~df["in_collector_scope"]).sum()), "needed_without_link": int((df["needed"] & ~df["url_present"]).sum()),
        "queue": {"documents": int(len(q)), "by_priority": {int(k): int(v) for k, v in q["priority"].value_counts().sort_index().items()},
                  "by_group": {mem(k): int(v) for k, v in q["member_today"].value_counts().items()}, "by_format": q["format"].value_counts().to_dict(),
                  "by_basis": q["basis"].value_counts().to_dict(), "by_year": {int(k): int(v) for k, v in yr.value_counts().sort_index().items()}},
        "forecast": {"hours_at_1.5s": round(len(q) * (DELAY + 0.45) / 3600, 1), "storage_mb_est": round(len(q) * 5.7 / 1024, 0)},
    }
    (OUT / "census.json").write_text(json.dumps(summ, indent=1, default=str))
    print(json.dumps(summ, indent=1, default=str))
    return summ


def pilot_freeze(n_per_cell: int = 4) -> dict:
    q = pd.read_csv(OUT / "queue.csv.gz", dtype={"seq": str})
    if (OUT / "pilot.json").exists():
        raise SystemExit("pilot frozen already; never rewritten")
    q["year"] = pd.to_datetime(q["period_end"]).dt.year
    q["era"] = pd.cut(q["year"], [2010, 2014, 2017, 2020, 2023, 2027], labels=["2011-14", "2015-17", "2018-20", "2021-23", "2024-26"]).astype(str)
    pick = []
    for _, g in q.groupby(["era", "format", "basis", "member_today"]):
        pick += g.sample(min(n_per_cell, len(g)), random_state=20261208)["seq"].tolist()
    body = {"frozen_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rule": f"<= {n_per_cell} per (era x format x basis x membership) cell, random_state 20261208",
            "seqs": sorted(pick), "queue_sha256": hashlib.sha256((OUT / "queue.csv.gz").read_bytes()).hexdigest()}
    body["sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    (OUT / "pilot.json").write_text(json.dumps(body, indent=1))
    print("pilot", len(pick), body["sha256"])
    return body


def fetch(pilot_only: bool, max_n: int, until: str | None) -> dict:
    import nse_results_docs_sync as DS
    STORE.mkdir(parents=True, exist_ok=True)
    man = STORE / "manifest.ndjson"
    done = {json.loads(l)["seq"] for l in man.read_text().splitlines() if l.strip()} if man.exists() else set()
    q = pd.read_csv(OUT / "queue.csv.gz", dtype={"seq": str})
    pil = json.loads((OUT / "pilot.json").read_text())["seqs"]
    order = pil + ([] if pilot_only else [s for s in q["seq"] if s not in set(pil)])
    listing = {r["seqNumber"]: r for r in DS.load_listing() + _rows(R / "nse-results-departed-20261208")}
    stop_at = dt.datetime.strptime(until, "%Y-%m-%d %H:%M").replace(tzinfo=IST) if until else None
    n = errors = 0
    t0 = time.time()
    with man.open("a") as mf:
        for seq in order:
            if seq in done:
                continue
            if max_n and n >= max_n:
                return {"fetched": n, "stopped": "MAX_REACHED", "seconds": round(time.time() - t0)}
            if stop_at and dt.datetime.now(IST) >= stop_at:
                return {"fetched": n, "stopped": "DEADLINE", "seconds": round(time.time() - t0)}
            r = listing[seq]
            u = DS.url_of(r)
            rec = {"seq": seq, "symbol": r["symbol"], "format": r["format"], "consolidated": r["consolidated"], "to_date": r["toDate"], "stamp": DS.stamp(r), "url": u}
            while True:
                try:
                    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as resp:
                        raw = resp.read()
                        ctype = resp.headers.get("Content-Type", "")
                    head = raw[:300].lower()
                    if not raw.strip():
                        rec.update(status="empty", http=200, bytes=0)
                    elif not (b"<?xml" in head or b"<html" in head or b"<!doctype" in head or b"<xbrli" in head):
                        return {"fetched": n, "stopped": f"NOT_A_DOCUMENT at {seq}", "seconds": round(time.time() - t0)}
                    else:
                        ext = "xml" if r["format"] == "New" else "html"
                        (STORE / f"{seq}.{ext}.gz").write_bytes(gzip.compress(raw))
                        rec.update(status="ok", bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), content_type=ctype)
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (401, 403, 429):
                        return {"fetched": n, "stopped": f"HTTP_{e.code} at {seq}", "seconds": round(time.time() - t0)}
                    if e.code == 404:
                        rec.update(status="absent", http=404)
                        break
                    errors += 1
                except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
                    errors += 1
                if errors >= 5:
                    return {"fetched": n, "stopped": "REPEATED_ERRORS", "seconds": round(time.time() - t0)}
                time.sleep(10)
            errors = 0
            rec["fetched_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            mf.write(json.dumps(rec) + "\n")
            mf.flush()
            n += 1
            if n % 200 == 0:
                print(time.strftime("%H:%M:%S"), "fetched", n, flush=True)
            time.sleep(DELAY)
    return {"fetched": n, "stopped": None, "seconds": round(time.time() - t0)}


def evaluate(pilot_only: bool = True) -> dict:
    import nse_results_docs_sync as DS
    from app.forecast import earnings as EA
    man = [json.loads(l) for l in (STORE / "manifest.ndjson").read_text().splitlines() if l.strip()]
    pil = set(json.loads((OUT / "pilot.json").read_text())["seqs"])
    if pilot_only:
        man = [m for m in man if m["seq"] in pil]
    listing = {r["seqNumber"]: r for r in DS.load_listing() + _rows(R / "nse-results-departed-20261208")}
    q = pd.read_csv(OUT / "queue.csv.gz", dtype={"seq": str}).set_index("seq")
    st = Counter(m["status"] for m in man)
    parsed, usable, flags, ident, period, sizes, by = 0, 0, Counter(), 0, 0, [], defaultdict(lambda: Counter())
    recs = []
    for m in man:
        g = "departed" if not q.loc[m["seq"], "member_today"] else "member_today"
        by[g][m["status"]] += 1
        if m["status"] != "ok":
            continue
        raw = gzip.decompress((STORE / f"{m['seq']}.{'xml' if m['format'] == 'New' else 'html'}.gz").read_bytes())
        sizes.append(len(raw))
        try:
            rec = EA.parse_document(raw, listing[m["seq"]])
        except Exception as e:     # noqa: BLE001
            flags[f"PARSE_EXCEPTION:{type(e).__name__}"] += 1
            continue
        parsed += 1
        flags.update(rec["flags"])
        ok = EA.usable(rec)
        usable += ok
        by[g]["usable"] += ok
        ident += int(raw.upper().find(listing[m["seq"]]["symbol"].upper().encode()) >= 0 or (listing[m["seq"]].get("isin") or "~").encode() in raw)
        period += int(rec["period_end"] == listing[m["seq"]]["toDate"])
        recs.append(rec)
    sales = [r["items"].get("sales") for r in recs if r["items"].get("sales")]
    res = {"documents": len(man), "status": dict(st), "by_group": {k: dict(v) for k, v in by.items()}, "parsed": parsed, "usable": usable,
           "usable_share_of_ok": round(usable / max(1, st.get("ok", 0)), 3), "flags": dict(flags.most_common(15)),
           "listing_identity_found_in_document": ident, "period_matches_listing": period, "mean_bytes": int(np.mean(sizes)) if sizes else None,
           "sales_magnitude_log10_quantiles": [round(float(x), 2) for x in np.quantile(np.log10(np.abs(sales)), [0.01, 0.5, 0.99])] if sales else None}
    (OUT / ("evaluate-pilot.json" if pilot_only else "evaluate-all.json")).write_text(json.dumps(res, indent=1))
    if not pilot_only:
        with gzip.open(OUT / "records-rehab.json.gz", "wt") as fh:
            json.dump(recs, fh)
    print(json.dumps(res, indent=1))
    return res


def status() -> dict:
    man = [json.loads(l) for l in (STORE / "manifest.ndjson").read_text().splitlines() if l.strip()] if (STORE / "manifest.ndjson").exists() else []
    q = pd.read_csv(OUT / "queue.csv.gz", dtype={"seq": str}) if (OUT / "queue.csv.gz").exists() else pd.DataFrame()
    return {"queue": len(q), "fetched": len(man), "status": dict(Counter(m["status"] for m in man))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("census", "pilot-freeze", "fetch", "evaluate", "status"))
    ap.add_argument("--pilot-only", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--until")
    a = ap.parse_args()
    if a.cmd == "census":
        census()
    elif a.cmd == "pilot-freeze":
        pilot_freeze()
    elif a.cmd == "fetch":
        print(json.dumps(fetch(a.pilot_only, a.max, a.until)))
    elif a.cmd == "evaluate":
        evaluate(pilot_only=not a.all)
    else:
        print(json.dumps(status()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
