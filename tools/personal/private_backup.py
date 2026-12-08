#!/usr/bin/env python3
"""Versioned LOCAL backup of the private research store with a hash manifest and a restore test (post-consolidation directive, Workstream A).

This is NOT an off-device backup: the same disk holds both copies, so it protects against tool defects, accidental overwrites and staged-publication
mistakes, not against device loss. Off-device is BLOCKED until the owner names an authorised destination (an external drive under /Volumes, or a service the
owner approves for private financial data); `offdevice` refuses any destination that is not an existing directory under /Volumes. No secret is created or stored.

    private_backup.py snapshot            clone-copy private-data/ into backups/private-store/<utc>/ (APFS clones: no space until files diverge) + MANIFEST.json
    private_backup.py verify <dir>        re-hash every file against its manifest
    private_backup.py restore-test <dir>  restore a sample of every artifact family into a disposable folder; check hashes AND usability
    private_backup.py offdevice <dest>    the same snapshot + manifest onto an existing /Volumes/<drive> directory (refuses anything else)"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import pickle
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

HOME = trhome.root()
SRC = HOME / "private-data"
DEST = HOME / "backups" / "private-store"
FAMILIES = {   # artifact family -> glob under private-data (a sample of each is restored and opened)
    "exchange_bhavcopy": "research/nse-bhavcopy/2026-1*.zip", "exchange_fo": "research/nse-fo/2026-1*.csv.gz", "exchange_pr_raw": "research/nse-fo-pr-raw/pr/2026-1*.zip",
    "delivery": "research/nse-mto/2026-1*.dat.gz", "announcements_index": "research/nse-announcements/index.sqlite", "earnings_records": "research/earnings/records.json.gz",
    "provider_history": "research/history-generations/*/*.csv.gz", "benchmark_labels": "research/benchmark-verify-20261125/labels-v2.csv.gz",
    "frozen_issuance": "research/liquid250-benchmark-20261125/issuance.json", "saved_predictions": "research/*/predictions.csv.gz",
    "protocols": "research/*/protocol.json", "frozen_models": "research/stack-fwd/models/*.pkl",
    "journal_dist": "research/shadow/*.ndjson", "journal_range_iv": "research/range-iv-shadow/*.ndjson", "journal_stack_fwd": "research/stack-fwd/*.ndjson",
    "journal_rev_fwd": "research/rev-fwd/*.ndjson", "journal_stack_fwd_v2": "research/stack-fwd-v2/*.ndjson", "scheduler_log": "research/scheduled-refresh-log.ndjson",
    "identity_master": "research/nse-master/*.csv", "insider_store": "research/news/nse-pit-gg/*.json.gz", "research_snapshots": "research/research-snapshots/*/manifest.json",
    "scan_db": "fresh-scan/ops-root/scan.sqlite",
}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def manifest(root: Path) -> dict:
    files = {}
    for f in sorted(root.rglob("*")):
        if f.is_file() and not f.is_symlink() and f.name != "MANIFEST.json":
            files[str(f.relative_to(root))] = {"sha256": sha(f), "bytes": f.stat().st_size}
    return files


def _relink(out: Path) -> dict:
    """a symlink copied from the live store (history-max -> history-generations/<gen>, 2 Dec 2026) keeps its ABSOLUTE target, so the backup would point
    back into the live store: every such link is rewritten to a RELATIVE link to the backup's own copy (8 Dec 2026); a link that leaves the store is
    refused. Returns {link path: relative target}."""
    import os
    links = {}
    for f in sorted(out.rglob("*")):
        if not f.is_symlink():
            continue
        t = Path(os.readlink(f))
        tgt = t if t.is_absolute() else (f.parent / t)
        try:
            rel_in_store = Path(os.path.normpath(tgt)).relative_to(SRC) if t.is_absolute() else Path(os.path.normpath(tgt)).relative_to(out)
        except ValueError:
            raise SystemExit(f"refusing: {f} links outside the private store ({t})")
        new_t = os.path.relpath(out / rel_in_store, f.parent)
        f.unlink()
        f.symlink_to(new_t)
        if not f.exists():
            raise SystemExit(f"relinked {f} does not resolve inside the backup")
        links[str(f.relative_to(out))] = new_t
    return links


def snapshot(dest_root: Path = DEST) -> Path:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = dest_root / ts
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cp", "-cRp", str(SRC), str(out)], capture_output=True, text=True)        # -c: APFS clonefile; falls back to copy elsewhere
    if r.returncode != 0:
        shutil.rmtree(out, ignore_errors=True)
        r2 = subprocess.run(["cp", "-Rp", str(SRC), str(out)], capture_output=True, text=True)
        if r2.returncode != 0:
            raise SystemExit(f"copy failed: {r.stderr.strip()} / {r2.stderr.strip()}")
    links = _relink(out)
    files = manifest(out)
    src = manifest(SRC)
    diff = sorted(k for k in src if k not in files or files[k]["sha256"] != src[k]["sha256"])
    m = {"kind": "PRIVATE_STORE_BACKUP", "created_utc": ts, "source": str(SRC), "copy": str(out), "files": len(files), "bytes": sum(v["bytes"] for v in files.values()),
         "differs_from_live_at_end": diff[:50], "n_differs": len(diff), "off_device": False,
         "note": "same-disk versioned copy; protects against tool and publication defects, not device loss", "symlinks": links, "manifest": files}
    (out / "MANIFEST.json").write_text(json.dumps(m, indent=0, sort_keys=True))
    return out


def verify(d: Path) -> dict:
    m = json.loads((d / "MANIFEST.json").read_text())
    bad = [k for k, v in m["manifest"].items() if not (d / k).exists() or sha(d / k) != v["sha256"]]
    return {"backup": str(d), "files": len(m["manifest"]), "mismatched_or_missing": bad[:20], "n_bad": len(bad), "ok": not bad}


def usable(p: Path, family: str) -> str:
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as z:
            z.testzip()
            return f"zip ok ({len(z.namelist())} members)"
    if p.suffix == ".sqlite":
        import sqlite3
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        n = con.execute("select count(*) from sqlite_master").fetchone()[0]
        con.execute("pragma integrity_check").fetchone()
        con.close()
        return f"sqlite ok ({n} objects)"
    if p.suffix == ".pkl":
        b = p.read_bytes()
        pickle.loads(b)
        return "model ok" + (", hash == filename" if hashlib.sha256(b).hexdigest() == p.stem else " (hash != name)")
    if p.name.endswith(".ndjson"):
        lines = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        return f"ndjson ok ({len(lines)} lines)"
    if p.name.endswith(".json.gz") or p.name.endswith(".csv.gz") or p.name.endswith(".dat.gz"):
        n = len(gzip.decompress(p.read_bytes()))
        return f"gzip ok ({n} bytes)"
    if p.suffix in (".json",):
        json.loads(p.read_text())
        return "json ok"
    if p.suffix == ".csv":
        return f"csv ok ({len(p.read_text(errors='replace').splitlines())} lines)"
    return "bytes ok"


def restore_test(d: Path) -> dict:
    m = json.loads((d / "MANIFEST.json").read_text())["manifest"]
    out = {}
    with tempfile.TemporaryDirectory(prefix="tr-restore-") as tmp:
        t = Path(tmp)
        for fam, pat in FAMILIES.items():
            hits = sorted(k for k in m if Path(k).match(pat))
            if not hits:
                out[fam] = {"status": "NO_FILES", "pattern": pat}
                continue
            sample = [hits[0], hits[len(hits) // 2], hits[-1]] if len(hits) >= 3 else hits
            res = []
            for k in dict.fromkeys(sample):
                dst = t / k
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(d / k, dst)
                ok = sha(dst) == m[k]["sha256"]
                try:
                    u = usable(dst, fam)
                except Exception as exc:            # noqa: BLE001
                    u, ok = f"UNUSABLE: {type(exc).__name__}: {exc}"[:160], False
                res.append({"file": k, "hash_ok": sha(dst) == m[k]["sha256"], "usable": u, "ok": ok})
            out[fam] = {"files_in_family": len(hits), "restored": res, "status": "OK" if all(r["ok"] for r in res) else "FAIL"}
    return {"backup": str(d), "families": out, "all_ok": all(v.get("status") == "OK" for v in out.values() if v.get("status") != "NO_FILES"),
            "missing_families": [f for f, v in out.items() if v.get("status") == "NO_FILES"]}


def offdevice(dest: Path) -> Path:
    dest = dest.resolve()
    if not str(dest).startswith("/Volumes/") or str(dest).startswith("/Volumes/Macintosh HD") or not dest.is_dir():
        raise SystemExit("refused: an off-device destination must be an existing directory on an external drive under /Volumes (owner-authorised)")
    return snapshot(dest / "TrendRadar-private-store")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "snapshot":
        d = snapshot()
        print(json.dumps({"snapshot": str(d), **{k: v for k, v in verify(d).items() if k != "mismatched_or_missing"}}))
    elif cmd == "verify":
        print(json.dumps(verify(Path(sys.argv[2])), indent=1))
    elif cmd == "restore-test":
        r = restore_test(Path(sys.argv[2]))
        print(json.dumps(r, indent=1))
        return 0 if r["all_ok"] else 1
    elif cmd == "offdevice":
        print(offdevice(Path(sys.argv[2])))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
