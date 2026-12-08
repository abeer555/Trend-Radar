#!/usr/bin/env python3
"""REV_FWD_v1 acquisition-quality and minimum-coverage policy (release directive of 9 Dec 2026, Part V s13; REV_FWD_v1 amendment 1). PINNED by that
amendment: an emit refuses COVERAGE_CODE_CHANGED when this file differs from the recorded hash.

Every EXPECTED security (the registered population: as-of liquid-250 roster members with a finite exchange close at the origin) gets exactly one
response class. Denominators are fixed by the expected population, never by which requests succeeded.

  OK_SCORABLE          >= 3 analysts (0y) and >= 1 registered component: scored
  OK_THIN              1-2 analysts: structurally unscored
  OK_NO_ANALYST_COUNT  estimate rows returned but no analyst count: structurally unscored
  OK_NO_ESTIMATES      every analysis table empty and no earlier snapshot of the symbol had an analyst: structurally unscored (ETFs, uncovered names)
  OK_NO_COMPONENT      >= 3 analysts but no component computable (e.g. a zero 30-days-ago EPS and no recommendation history): unscored
  SUSPECT_EMPTY        every table empty although the symbol's most recent earlier snapshot had >= 1 analyst: treated as an acquisition FAILURE
  SUSPECT_DROP         fewer than 3 analysts (or none counted) although the symbol's most recent earlier snapshot had >= 3: a possible partial provider
                       miss, treated as an acquisition FAILURE (retried; if it persists it is unscored and counts against acquisition coverage)
  STALE                fetched before the origin session's close (15:30 IST) or more than 72 h before qualification: FAILURE
  FETCH_ERROR          the request raised (network error, provider error)
  RATE_LIMITED         the provider refused (401/403/429)
  MALFORMED            no file, unparseable file, or the file's symbol is not the requested one (identity)

  acquisition coverage = (OK_* classes) / expected          policy: >= 0.95
  scorable coverage    = OK_SCORABLE / expected             policy: >= 0.80

Thresholds (fixed before any REV outcome exists; 0 outcomes recorded). Three snapshots are held; this classifier accepts TWO as as-of snapshots:
2026-11-25 (225/225 acquired, 198 scorable = 0.880) and 2026-12-04, the one issue (239/239, 206 scorable = 0.862). The third, labelled 2026-11-26, was a
pilot fetched before that session's close and is classified STALE in full (policy status FAILED): under this classifier 1 of 3 held snapshots would
be refused, and the acquisition floor rests on two valid observations only. In both valid snapshots every unscored name was structural (ETFs, no
analyst count, 1-2 analysts) and the same names were unscored in each. 0.95 tolerates ~12 transient failures in ~240 requests and refuses a
provider fault that loses a sector or more; 0.80 sits 6 points under the lowest observed structural level, so a scorable drop of ~15 names beyond
structure refuses the issue. Retryable failures (FETCH_ERROR, SUSPECT_EMPTY, SUSPECT_DROP, STALE, MALFORMED) get at most two further passes (after
60 s and 300 s) within one emit, skipped when the wait would end within 5 minutes of the registered deadline or when more than half of the expected
requests failed (a provider outage: the weekly chain's next round retries instead); structural absences are never retried. A provider refusal
(401/403/429) stops the run at once inside analyst_snapshot, before any receipt (RATE_LIMITED is then never reached in-run; the chain records an
ERROR and retries in a later round). A refused issue writes no forecast; after the registered deadline the origin is MISSED (never backdated).
Only symbols classed OK_SCORABLE are scored."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

ACQ_MIN, SCORABLE_MIN, MIN_ANALYSTS = 0.95, 0.80, 3
RETRY_WAITS_S = (60, 300)
STALE_HOURS = 72
OK = ("OK_SCORABLE", "OK_THIN", "OK_NO_ANALYST_COUNT", "OK_NO_ESTIMATES", "OK_NO_COMPONENT")
RETRYABLE = ("FETCH_ERROR", "SUSPECT_EMPTY", "SUSPECT_DROP", "STALE", "MALFORMED")
OUTAGE_SHARE = 0.5
DEADLINE_MARGIN_S = 300
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def code_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _empty(rec: dict) -> bool:
    return all(not rec.get(k) for k in ("eps_trend", "eps_revisions", "earnings_estimate", "recommendations", "analyst_price_targets"))


def prior_analysts(snap_root: Path, origin: str, symbol: str) -> float | None:
    """analyst count of the symbol in the most recent EARLIER snapshot that holds it (None if never held or never counted)."""
    import analyst_snapshot as AS
    for d in sorted((p.name for p in snap_root.iterdir() if p.is_dir() and p.name < origin), reverse=True):
        f = snap_root / d / f"{symbol}.json"
        if f.exists():
            try:
                r = json.loads(f.read_text())
            except ValueError:
                continue
            return AS._get(r.get("earnings_estimate"), "0y", "numberOfAnalysts")
    return None


def classify(snap_root: Path, origin: str, symbol: str, manifest: dict, now_utc: dt.datetime) -> str:
    import analyst_snapshot as AS
    import pandas as pd
    m = manifest.get(symbol)
    if m is None:
        return "MALFORMED"
    if m.get("state") != "ok":
        det = str(m.get("detail", "")) + str(m.get("state", ""))
        return "RATE_LIMITED" if any(c in det for c in ("401", "403", "429", "Too Many Requests")) else "FETCH_ERROR"
    f = snap_root / origin / f"{symbol}.json"
    try:
        rec = json.loads(f.read_text())
    except (OSError, ValueError):
        return "MALFORMED"
    if rec.get("symbol") != symbol or hashlib.sha256(f.read_bytes()).hexdigest() != m.get("sha256"):
        return "MALFORMED"
    fetched = dt.datetime.fromisoformat(m["fetched_utc"])
    close = dt.datetime.fromisoformat(origin + "T15:30:00").replace(tzinfo=IST)
    if fetched < close or now_utc - fetched > dt.timedelta(hours=STALE_HOURS):
        return "STALE"
    if _empty(rec):
        pa = prior_analysts(snap_root, origin, symbol)
        return "SUSPECT_EMPTY" if pa is not None and pa >= 1 else "OK_NO_ESTIMATES"
    n = AS._get(rec.get("earnings_estimate"), "0y", "numberOfAnalysts")
    if n is None or n < MIN_ANALYSTS:
        pa = prior_analysts(snap_root, origin, symbol)
        if pa is not None and pa >= MIN_ANALYSTS:
            return "SUSPECT_DROP"
        return "OK_NO_ANALYST_COUNT" if n is None else "OK_THIN"
    row = AS.features_from_records([rec])
    if row.empty or all(pd.isna(row.iloc[0][c]) for c in ("rev30_0y", "net_rev30_0y", "rec_change_1m")):
        return "OK_NO_COMPONENT"
    return "OK_SCORABLE"


def qualify(snap_root: Path, origin: str, expected: list[str], now_utc: dt.datetime, amendment_sha256: str | None = None) -> dict:
    mp = snap_root / origin / "manifest.json"
    man = json.loads(mp.read_text()) if mp.exists() else {}
    cls = {s: classify(snap_root, origin, s, man, now_utc) for s in sorted(set(expected))}
    n = len(cls)
    counts = {k: sum(1 for v in cls.values() if v == k) for k in OK + RETRYABLE + ("RATE_LIMITED",)}
    acq = sum(counts[k] for k in OK) / n if n else 0.0
    sco = counts["OK_SCORABLE"] / n if n else 0.0
    status = "QUALIFIED" if n and acq >= ACQ_MIN and sco >= SCORABLE_MIN else "FAILED"
    body = {"schema": "TR_REV_COVERAGE_V1", "origin": origin, "expected": n, "classes": counts, "acquisition_coverage": acq, "scorable_coverage": sco,
            "policy": {"acquisition_min": ACQ_MIN, "scorable_min": SCORABLE_MIN, "min_analysts": MIN_ANALYSTS}, "status": status,
            "retryable": sorted(s for s, v in cls.items() if v in RETRYABLE), "by_symbol": cls, "code_sha256": code_sha256(),
            "amendment_sha256": amendment_sha256, "qualified_utc": now_utc.isoformat(timespec="seconds")}
    body["receipt_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return body


def prepare_retry(snap_root: Path, origin: str, symbols: list[str]) -> None:
    """mark retryable symbols so analyst_snapshot.snapshot fetches them again (it skips only state 'ok'); the earlier file is replaced on success."""
    from app.forecast.announce_store import _atomic_write
    mp = snap_root / origin / "manifest.json"
    man = json.loads(mp.read_text()) if mp.exists() else {}
    for s in symbols:
        prev = man.get(s, {})
        man[s] = {"state": "retry", "previous": {k: prev.get(k) for k in ("state", "sha256", "fetched_utc", "detail")}}
    _atomic_write(mp, json.dumps(man, indent=1).encode())


def should_retry(receipt: dict, now_utc: dt.datetime, wait_s: float, deadline_utc: dt.datetime) -> bool:
    """retry only retryable failures, never during an apparent outage, never when the wait would end inside the deadline margin."""
    if not receipt["retryable"]:
        return False
    if receipt["classes"].get("FETCH_ERROR", 0) > OUTAGE_SHARE * receipt["expected"]:
        return False
    return now_utc + dt.timedelta(seconds=wait_s + DEADLINE_MARGIN_S) < deadline_utc


def failure_reason(receipt: dict) -> str:
    return (f"COVERAGE_INSUFFICIENT: acquisition {receipt['acquisition_coverage']:.3f} (min {ACQ_MIN}), scorable {receipt['scorable_coverage']:.3f} "
            f"(min {SCORABLE_MIN}); classes {{{', '.join(f'{k}: {v}' for k, v in receipt['classes'].items() if v)}}}; nothing issued")


def check(am: dict | None) -> str | None:
    if am is None:
        return None
    if am.get("code", {}).get("pinned", {}).get("rev_coverage") != code_sha256():
        return "COVERAGE_CODE_CHANGED: rev_coverage.py differs from the file REV_FWD_v1 amendment 1 pinned; nothing issued"
    return None
