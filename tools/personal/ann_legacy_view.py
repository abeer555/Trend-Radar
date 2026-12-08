#!/usr/bin/env python3
"""Announcement LEGACY-VIEW maintenance (release directive of 9 Dec 2026, Part V s15; defect found 9 Dec 2026).

DEFECT. A1's ANNOUNCEMENTS family (agg_all_signals_a1 -> announce.load_events) and A1R read the PER-SYMBOL files research/nse-announcements/<SYM>.json.gz
written by the 19 Nov 2026 backfill. Since 19 Nov the weekly sync (nse_announcements_sync -> announce_store) writes only the APPEND-ONLY store
(chunks/ + index.sqlite) of the same feed; the per-symbol files were never updated again. The registered STACK_FWD v1/v2 live path therefore read
no announcement after 19 Nov, while the pinned model-input gate certifies freshness from index.sqlite (a different file). Training rows end 2026-10-19
and are unaffected.

REPAIR (data, not method): the per-symbol view is extended with the records the feed has published SINCE each file was captured, in the identical
raw format, so the registered reader sees the same feed the registration describes. Rule per symbol (fixed before any comparison):
  append a current store record iff  key_of(record) is not in the file  AND  known_time(record) > the file's capture time (manifest fetched_utc).
Never: rewriting or removing an existing record (a later correction of a captured record is counted, not applied: the captured vintage stays),
records stamped at or before the capture time that the capture lacked ('late-surfaced', counted, not added: they would move historical features),
files for symbols the view never held (A1 reads only the 499-store symbols).
The 19 Nov originals are preserved once, read-only, in research/nse-announcements-legacy-20261119/ (byte copies + SHA256SUMS). The view is DERIVED
data: it is always rebuilt from those originals plus the store, never edited by hand.

Integrity (operations review E2, 9 Dec 2026): one writer at a time (exclusive flock on <view>/.view.lock; readers of the state take it shared);
every file and the state are written atomically (mkstemp in the same folder, fsync, replace, folder fsync); the state records the store fingerprint
(row count and newest last_seen) read BEFORE the store is iterated, and the sha256 of every view file. check() is CURRENT only when the store
fingerprint is unchanged AND every view file still has its recorded sha256; an unreadable state is never CURRENT. check() never raises.

    ann_legacy_view.py materialize [--into DIR]   extend the view (default: in place; --into writes a full copy elsewhere, for impact studies)
    ann_legacy_view.py status                      CURRENT / BEHIND_STORE / VIEW_FILES_CHANGED / UNREADABLE / NEVER_EXTENDED"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402
from app.forecast import announce as AN  # noqa: E402
from app.forecast import announce_store as ST  # noqa: E402

RES = trhome.research()
VIEW = RES / "nse-announcements"
ORIG = RES / "nse-announcements-legacy-20261119"
STATE = "legacy-view-state.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def _fsync_dir(d: Path) -> None:
    fd = os.open(d, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic(path: Path, data: bytes) -> None:
    ST._atomic_write(path, data)                     # mkstemp in the same folder (name '<file>.<random>', never matching *.json.gz), fsync, replace
    _fsync_dir(path.parent)


@contextlib.contextmanager
def _lock(view: Path, exclusive: bool):
    view.mkdir(parents=True, exist_ok=True)
    fh = open(view / ".view.lock", "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def store_fingerprint(view: Path) -> dict:
    """the store's row count and newest last_seen, read-only (changes whenever any record is ingested, even twice on one date)."""
    con = sqlite3.connect(f"file:{view / 'index.sqlite'}?mode=ro", uri=True)
    try:
        n, last = con.execute("SELECT COUNT(*), MAX(last_seen) FROM ann").fetchone()
    finally:
        con.close()
    return {"rows": int(n), "max_last_seen": last}


def _capture_times(src: Path) -> dict[str, dt.datetime]:
    out = {}
    for line in (src / "manifest.ndjson").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("status") == "ok" and r.get("fetched_utc"):
                out[r["symbol"]] = dt.datetime.fromisoformat(r["fetched_utc"].replace("Z", "+00:00"))
    return out


def preserve_originals() -> dict:
    """byte copies of the 19 Nov per-symbol files and manifest, once, via a temporary folder renamed only after its SHA256SUMS is complete;
    refuses if a preserved copy differs from its recorded hash."""
    sums = ORIG / "SHA256SUMS"
    if sums.exists():
        bad = [ln.split("  ", 1)[1] for ln in sums.read_text().splitlines() if _sha(ORIG / ln.split("  ", 1)[1]) != ln.split("  ", 1)[0]]
        if bad:
            raise SystemExit(f"preserved originals changed: {bad[:5]}")
        return {"preserved": "already", "files": len(sums.read_text().splitlines())}
    if (VIEW / STATE).exists():
        raise SystemExit("the view was already extended but no preserved originals exist; refusing")
    tmp = ORIG.with_name(ORIG.name + ".partial")
    if tmp.exists():
        shutil.rmtree(tmp)                                   # an interrupted earlier attempt: start again from the untouched view
    tmp.mkdir(parents=True)
    lines = []
    for f in sorted(list(VIEW.glob("*.json.gz")) + [VIEW / "manifest.ndjson"]):
        shutil.copy2(f, tmp / f.name)
        lines.append(f"{_sha(tmp / f.name)}  {f.name}")
    (tmp / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    for f in tmp.iterdir():
        os.chmod(f, 0o444)
    os.replace(tmp, ORIG)
    _fsync_dir(ORIG.parent)
    return {"preserved": "now", "files": len(lines)}


def materialize(into: Path | None = None) -> dict:
    target = into or VIEW
    with _lock(VIEW, exclusive=True):
        pre = preserve_originals() if into is None else {"preserved": "not needed (copy)"}
        src = ORIG if (ORIG / "SHA256SUMS").exists() else VIEW
        target.mkdir(parents=True, exist_ok=True)
        store = ST.Store(VIEW)
        fp = store_fingerprint(VIEW)                         # BEFORE iterating: a record ingested during the run is never certified as present
        wm = store.watermark()
        cap = _capture_times(src)
        by_sym: dict[str, list[dict]] = {}
        for rec, _ret in store.iter_current():
            s = rec.get("symbol")
            if s in cap:
                by_sym.setdefault(s, []).append(rec)
        tot = {"symbols": 0, "appended": 0, "late_surfaced_not_added": 0, "corrections_not_applied": 0, "symbols_with_new": 0}
        per, shas = {}, {}
        for s, t_cap in sorted(cap.items()):
            fn = src / f"{s}.json.gz"
            base = json.loads(gzip.decompress(fn.read_bytes())) if fn.exists() else []
            keys = {ST.key_of(r): ST.sha_of(r) for r in base}
            add, late, corr = [], 0, 0
            for r in by_sym.get(s, []):
                k = ST.key_of(r)
                if k in keys:
                    corr += keys[k] != ST.sha_of(r)
                    continue
                t = AN.known_time(r)
                if t is None:
                    continue
                if t.tzinfo is None:
                    t = t.replace(tzinfo=IST)
                if t > t_cap:
                    add.append(r)
                else:
                    late += 1
            add.sort(key=lambda r: (AN.known_time(r) or dt.datetime.min).isoformat())
            dst = target / f"{s}.json.gz"
            if add or into is not None or not dst.exists() or (src is ORIG and _sha(dst) != _sha(fn)):
                data = fn.read_bytes() if not add else gzip.compress(json.dumps(base + add).encode(), mtime=0)
                if not dst.exists() or dst.read_bytes() != data:
                    _atomic(dst, data)
            shas[s] = _sha(dst)
            tot["symbols"] += 1
            tot["appended"] += len(add)
            tot["late_surfaced_not_added"] += late
            tot["corrections_not_applied"] += corr
            tot["symbols_with_new"] += bool(add)
            per[s] = {"appended": len(add), "late_surfaced": late, "corrections": corr}
        if into is not None:
            shutil.copy2(src / "manifest.ndjson", into / "manifest.ndjson")
        rec = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "store_watermark": wm.isoformat() if wm else None,
               "store_fingerprint": fp, "rule": "append iff key absent and known_time > capture time", "originals": pre, "totals": tot}
        _atomic(target / STATE, json.dumps({**rec, "view_sha256": shas, "per_symbol": per}, indent=1).encode())
        return rec


def status(view: Path | None = None) -> dict:
    """never raises: an unreadable state, a changed view file or a moved store is reported, never CURRENT."""
    v = view or VIEW
    try:
        fp = store_fingerprint(v)
    except (sqlite3.Error, OSError) as e:
        return {"state": "UNREADABLE", "detail": f"store: {str(e)[:120]}"}
    p = v / STATE
    if not p.exists():
        return {"state": "NEVER_EXTENDED", "store_fingerprint": fp}
    try:
        with _lock(v, exclusive=False):
            s = json.loads(p.read_text())
            shas = s["view_sha256"]
            changed = sorted(sym for sym, h in shas.items() if not (v / f"{sym}.json.gz").exists() or _sha(v / f"{sym}.json.gz") != h)
    except (ValueError, KeyError, OSError, TypeError) as e:
        return {"state": "UNREADABLE", "detail": f"state: {type(e).__name__}"}
    if changed:
        return {"state": "VIEW_FILES_CHANGED", "files": changed[:10], "n": len(changed)}
    if s.get("store_fingerprint") != fp:
        return {"state": "BEHIND_STORE", "view_store_fingerprint": s.get("store_fingerprint"), "store_fingerprint": fp, "written_utc": s.get("written_utc")}
    return {"state": "CURRENT", "store_fingerprint": fp, "store_watermark": s.get("store_watermark"), "written_utc": s.get("written_utc")}


def check() -> str | None:
    """None when the view reflects the store exactly as recorded; else the refusal reason (used by the STACK emits before building features)."""
    try:
        s = status()
    except Exception as e:  # noqa: BLE001 - check() must never raise: the caller then attempts one bounded materialize
        s = {"state": "UNREADABLE", "detail": type(e).__name__}
    if s["state"] == "CURRENT":
        return None
    return f"ANNOUNCEMENT_VIEW_STALE: the per-symbol announcement view is {s['state']} ({json.dumps({k: v for k, v in s.items() if k != 'state'}, default=str)[:160]}); run ann_legacy_view.py materialize"


def provenance() -> dict | None:
    """what an issue records about the view it read (advisory A1): the store fingerprint and a digest of the per-file sha256 map."""
    try:
        s = json.loads((VIEW / STATE).read_text())
        return {"store_fingerprint": s["store_fingerprint"], "view_digest": hashlib.sha256(json.dumps(s["view_sha256"], sort_keys=True).encode()).hexdigest(),
                "written_utc": s["written_utc"]}
    except (ValueError, KeyError, OSError):
        return None


if __name__ == "__main__":
    if sys.argv[1] == "materialize":
        into = Path(sys.argv[sys.argv.index("--into") + 1]) if "--into" in sys.argv else None
        print(json.dumps(materialize(into), indent=1))
    else:
        print(json.dumps(status(), indent=1, default=str))
