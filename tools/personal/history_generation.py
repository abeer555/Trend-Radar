#!/usr/bin/env python3
"""Staged, validated, atomically published generations of the provider history store `history-max` (post-consolidation directive, Workstream C).

Why: the previous flow (`history_backfill.py --refresh` writing every file in place) let a provider's unfinished intraday bar, NaN closes and omitted sessions
into the store the prospective DIST_RISK_v1 issuance reads; on 2 Dec 2026 the store held 271 series ending 20 Nov, 128 ending 1 Dec (90 without a close) and
101 with a provisional 2 Dec bar. `refresh_all.last_bar()` even counted a NaN-close row as current.

Layout: research/history-generations/<generation-id>/ holds one complete, immutable generation; research/history-max is a SYMLINK to the published one, so
every existing reader (longhist.load_store, bhavpanel, shadow_run, stock_context, the stock page) is unchanged, and publication is one atomic symlink replace.
Earlier generations are kept (the newest KEEP), so a failed or suspect generation never destroys the last known-good one.

A generation for expected session E qualifies only if:
  * the benchmark ^NSEI has a finite positive close ON E (index closes exist only at the provider: no exchange fill);
  * at least MIN_SHARE of the universe symbols have their last valid observation (finite positive close, non-negative volume) ON E;
  * every row dated after E is removed (a provider bar for a session that is not final is never admitted), duplicate dates are removed;
  * a symbol whose fresh series is WORSE than the previous generation's (earlier last valid observation) keeps the previous file, flagged STALE_KEPT.
Exchange fill (explicit, recorded in exchange-fills.json and the receipt; mathematically equivalent, verified 2 Dec 2026: provider raw Close == exchange CLOSE
for 99.8-100% of symbols on 27 Nov, 30 Nov and 1 Dec): a regular session missing from a symbol's provider series (or present without a valid close), up to E,
is filled from the held CM bhavcopy ONLY IF the exchange has the symbol's EQ/BE/BZ row that day, the provider close of the previous row equals the exchange
close of that row's session (|ratio-1| < 1e-4), and no corporate action of the symbol has its ex-date that day (PR Bc file). Raw OHLCV come from the exchange,
Adj Close = raw Close x the previous row's adjustment factor (factors change only at ex-dates), Dividends = Stock Splits = 0.

    history_generation.py adopt                 one-time: move the real history-max directory into history-generations/legacy-<ts> and replace it by a symlink
    history_generation.py refresh [--session D] stage a full provider fetch, qualify, publish (or keep the last good generation); prints the receipt
    history_generation.py status                the published generation and its receipt"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402
from exdate import parse_ex_date  # noqa: E402

RES = trhome.research()
LINK = RES / "history-max"
GENS = RES / "history-generations"
STAGING = RES / "history-staging"
BENCH = "^NSEI.csv.gz"
MIN_SHARE = 0.95
MIN_RETAINED = 0.99         # a fresh series must keep >= 99% of the previous generation's valid dates (up to E) to replace it
KEEP = 4
EQUIV_TOL = 1e-4
SIDECARS = ("price-basis-corrections.json",)
PY = ROOT / "backend/.venv312/bin/python"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_series(p: Path) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(gzip.decompress(p.read_bytes())), index_col=0)
    df.index = df.index.astype(str).str[:10]
    return df


def write_series(df: pd.DataFrame, p: Path) -> None:
    p.write_bytes(gzip.compress(df.to_csv(index_label="date").encode()))


def valid_mask(df: pd.DataFrame) -> pd.Series:
    c = pd.to_numeric(df.get("Close"), errors="coerce")
    v = pd.to_numeric(df.get("Volume"), errors="coerce")
    return c.notna() & (c > 0) & v.notna() & (v >= 0)


def last_valid(df: pd.DataFrame) -> str | None:
    m = valid_mask(df)
    return str(df.index[m][-1]) if m.any() else None


def current_generation() -> Path | None:
    return LINK.resolve() if LINK.is_symlink() else None


def adopt() -> dict:
    """move the real directory under history-generations/ and replace it by a symlink (same filesystem: renames are atomic)."""
    if LINK.is_symlink():
        return {"adopted": False, "reason": "history-max is already a generation symlink", "points_to": str(LINK.resolve())}
    if not LINK.is_dir():
        raise SystemExit("history-max is neither a directory nor a symlink")
    GENS.mkdir(parents=True, exist_ok=True)
    gid = "legacy-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = GENS / gid
    os.rename(LINK, dest)
    os.symlink(dest, LINK)
    rec = {"kind": "GENERATION_ADOPTED", "generation": gid, "files": len(list(dest.glob("*.csv.gz"))), "qualified": False,
           "note": "the store as it was before staged generations; NOT qualified (mixed vintages possible)"}
    (dest / "GENERATION.json").write_text(json.dumps(rec, indent=1))
    return rec


def exchange_day(session: str):
    from app.forecast import bhavpanel as BP
    p = RES / "nse-bhavcopy" / f"{session}.zip"
    if not p.exists():
        return None
    cm = BP.parse_zip(p.read_bytes())
    cm = cm[cm["series"].isin(["EQ", "BE", "BZ"])].drop_duplicates("symbol", keep="last").set_index("symbol")
    return cm


def ex_dates(session: str) -> set[str]:
    """symbols with a corporate-action ex-date on `session` (PR Bc files are named by publication day; the ex-date column decides)."""
    out = set()
    for f in sorted((RES / "nse-pr").glob("*-bc.csv")):
        if f.name[:10] < (dt.date.fromisoformat(session) - dt.timedelta(days=40)).isoformat() or f.name[:10] > session:
            continue
        try:
            bc = pd.read_csv(f, dtype=str)
        except Exception:      # noqa: BLE001
            continue
        bc.columns = [c.strip() for c in bc.columns]
        for r in bc.itertuples():
            try:
                ex = parse_ex_date(r.EX_DT)
            except (ValueError, AttributeError):
                continue
            if ex == session:
                out.add(str(r.SYMBOL).strip())
    return out


def fill_from_exchange(df: pd.DataFrame, symbol: str, sessions: list[str], cms: dict, exd: dict) -> tuple[pd.DataFrame, list[dict]]:
    """fill provider-omitted (or close-less) regular sessions after the series' first valid row, up to the last session listed, under the stated conditions."""
    fills = []
    m = valid_mask(df)
    if not m.any():
        return df, fills
    first = str(df.index[m][0])
    for s in sessions:
        if s <= first or (s in df.index and bool(m.get(s, False))):
            continue
        cm = cms.get(s)
        if cm is None or symbol not in cm.index or symbol in exd.get(s, set()):
            continue
        prev = df[valid_mask(df) & (df.index < s)]
        if prev.empty:
            continue
        pdate = str(prev.index[-1])
        pcm = cms.get(pdate)
        if pcm is None or symbol not in pcm.index:
            continue
        pc, ec = float(prev["Close"].iloc[-1]), float(pcm.loc[symbol, "close"])
        if not (ec > 0 and abs(pc / ec - 1) < EQUIV_TOL):
            continue
        row = cm.loc[symbol]
        factor = float(prev["Adj Close"].iloc[-1]) / pc if pc > 0 else np.nan
        new = {"Open": float(row["open"]), "High": float(row["high"]), "Low": float(row["low"]), "Close": float(row["close"]), "Adj Close": float(row["close"]) * factor,
               "Volume": float(row["qty"]), "Dividends": 0.0, "Stock Splits": 0.0}
        df.loc[s, list(new)] = list(new.values())
        fills.append({"symbol": symbol, "session": s, "close": new["Close"], "previous_row": pdate, "factor": factor})
    return df.sort_index(), fills


def stage(fetch=None) -> Path:
    STAGING.mkdir(parents=True, exist_ok=True)
    import tempfile
    d = Path(tempfile.mkdtemp(prefix=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-", dir=STAGING))     # unique even for two stagings in one second
    if fetch is not None:
        fetch(d)
        return d
    if os.environ.get("PYTEST_CURRENT_TEST"):
        raise RuntimeError("refusing the REAL provider fetch inside a test: pass fetch=")
    import procgroup
    rc, out, err, timed_out = procgroup.run_group([str(PY), str(ROOT / "tools/personal/history_backfill.py"), "--mode", "backfill", "--refresh", "--universe", "configured", "--out", str(d)], 3 * 3600)
    (d / "FETCH.log").write_text((out or "")[-20000:] + "\n--- stderr ---\n" + (err or "")[-5000:])
    return d


def qualify_and_build(staged: Path, previous: Path | None, expected: str, cal, sessions_back: int = 10, configured: set | None = None) -> tuple[dict, dict[str, pd.DataFrame]]:
    """per-symbol decision; returns (report, chosen frames). Nothing is written."""
    sessions = []
    d = dt.date.fromisoformat(expected)
    while len(sessions) < sessions_back:
        if cal.regular(d):
            sessions.append(d.isoformat())
        d -= dt.timedelta(days=1)
    sessions = sorted(sessions)
    cms = {s: exchange_day(s) for s in sessions}
    exd = {s: ex_dates(s) for s in sessions}
    names = sorted({p.name for p in staged.glob("*.csv.gz")} | ({p.name for p in previous.glob("*.csv.gz")} if previous else set()))
    rep = {"expected_session": expected, "symbols": {}, "fills": [], "conflicts": []}
    chosen = {}
    for n in names:
        sym = n[:-7]
        info = {}
        new = None
        if (staged / n).exists():
            try:
                new = read_series(staged / n)
            except Exception as exc:          # noqa: BLE001
                info["new_error"] = f"{type(exc).__name__}: {str(exc)[:80]}"
        old = read_series(previous / n) if previous and (previous / n).exists() else None
        if new is not None:
            info["dropped_after_expected"] = int((new.index > expected).sum())
            info["duplicate_dates"] = int(new.index.duplicated().sum())
            new = new[(new.index <= expected) & ~new.index.duplicated(keep="last")]
            info["rows_without_valid_close"] = int((~valid_mask(new)).sum())
            if n != BENCH and sym.endswith(".NS"):
                new, fills = fill_from_exchange(new, sym[:-3], sessions, cms, exd)
                rep["fills"].extend(fills)
                info["exchange_fills"] = len(fills)
            info["new_last_valid"] = last_valid(new)
        info["old_last_valid"] = last_valid(old[old.index <= expected]) if old is not None else None
        nl, ol = info.get("new_last_valid"), info.get("old_last_valid")
        retained = None
        if new is not None and old is not None:
            o_valid = set(old.index[(old.index <= expected) & valid_mask(old)])
            if o_valid:
                retained = len(o_valid & set(new.index[valid_mask(new)])) / len(o_valid)
                info["share_of_previous_valid_dates_retained"] = round(retained, 6)
        if retained is not None and retained < MIN_RETAINED:
            info["truncated_response"] = True                                  # complete at the tail but missing history: never replaces a better series
        if new is not None and nl is not None and (ol is None or nl >= ol) and not info.get("truncated_response"):
            chosen[n], info["decision"] = new, "NEW"
            if old is not None:
                o = old[(old.index <= expected) & valid_mask(old)]
                lost = sorted(set(o.index) - set(new.index[valid_mask(new)]))
                if lost:
                    rep["conflicts"].append({"symbol": sym, "valid_in_previous_absent_in_new": lost[-5:], "count": len(lost)})
        elif old is not None:
            chosen[n], info["decision"] = old[old.index <= expected], "STALE_KEPT"
        else:
            info["decision"] = "ABSENT"
        last = last_valid(chosen[n]) if n in chosen else None
        info["final_last_valid"] = last
        if n in chosen:
            ch = chosen[n]
            have = set(ch.index[valid_mask(ch)])
            info["interior_missing_recent_sessions"] = [s for s in sessions if s not in have and s > (str(ch.index[valid_mask(ch)][0]) if valid_mask(ch).any() else s)]
        rep["symbols"][sym] = info
    # the denominator is EVERY equity series the generation would hold (fresh or kept), never only the fetched ones: a fetch that stopped early must not qualify
    universe = [s for s in rep["symbols"] if s.endswith(".NS") and rep["symbols"][s].get("decision") in ("NEW", "STALE_KEPT")]
    if configured is not None:
        universe = [s for s in universe if s in configured]
    rep["fetched_equities"] = sum(1 for s in rep["symbols"] if s.endswith(".NS") and (staged / f"{s}.csv.gz").exists())
    at_e = [s for s in universe if rep["symbols"][s]["final_last_valid"] == expected]
    bench_ok = rep["symbols"].get("^NSEI", {}).get("final_last_valid") == expected
    rep.update(universe=len(universe), at_expected=len(at_e), share_at_expected=(len(at_e) / len(universe)) if universe else 0.0, benchmark_at_expected=bench_ok,
               stale_kept=sorted(s for s, v in rep["symbols"].items() if v.get("decision") == "STALE_KEPT"),
               behind_expected=sorted(s for s in universe if rep["symbols"][s]["final_last_valid"] != expected))
    rep["qualified"] = bool(bench_ok and rep["share_at_expected"] >= MIN_SHARE)
    rep["reason"] = ("qualified" if rep["qualified"] else (f"benchmark ^NSEI has no valid close on {expected}" if not bench_ok
                     else f"only {len(at_e)}/{len(universe)} symbols reach {expected} (< {MIN_SHARE:.0%})"))
    return rep, chosen


def publish(staged: Path, previous: Path | None, rep: dict, chosen: dict[str, pd.DataFrame]) -> Path:
    GENS.mkdir(parents=True, exist_ok=True)
    gid = f"{rep['expected_session']}__{staged.name}"
    tmp = GENS / (gid + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    for n, df in chosen.items():
        write_series(df, tmp / n)
    man = []
    for src in (staged / "manifest.ndjson", previous / "manifest.ndjson" if previous else None):
        if src and src.exists():
            man.append(src.read_text())
    (tmp / "manifest.ndjson").write_text("".join(man))
    for sc in SIDECARS:
        src = staged / sc if (staged / sc).exists() else (previous / sc if previous and (previous / sc).exists() else None)
        if src:
            shutil.copy2(src, tmp / sc)
    (tmp / "exchange-fills.json").write_text(json.dumps(rep["fills"], indent=0))
    if (staged / "FETCH.log").exists():
        shutil.copy2(staged / "FETCH.log", tmp / "FETCH.log")
    rec = {k: v for k, v in rep.items() if k != "symbols"}
    rec.update(kind="GENERATION", generation=gid, previous=previous.name if previous else None, published_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               files={n: sha(tmp / n) for n in sorted(p.name for p in tmp.glob("*.csv.gz"))})
    (tmp / "GENERATION.json").write_text(json.dumps(rec, indent=0, sort_keys=True))
    (tmp / "SYMBOLS.json").write_text(json.dumps(rep["symbols"], indent=0, sort_keys=True))
    final = GENS / gid
    os.rename(tmp, final)
    link_tmp = RES / ".history-max.link.tmp"
    if link_tmp.is_symlink() or link_tmp.exists():
        link_tmp.unlink()
    os.symlink(final, link_tmp)
    os.replace(link_tmp, LINK)                                  # atomic: readers see the old or the new generation, never a mix
    prune()
    return final


def prune() -> None:
    gens = sorted((g for g in GENS.iterdir() if g.is_dir() and not g.name.endswith(".tmp")), key=lambda g: g.stat().st_mtime)
    cur = current_generation()
    for g in gens[:-KEEP]:
        if g != cur and not g.name.startswith("legacy-"):
            shutil.rmtree(g, ignore_errors=True)


def configured_symbols() -> set | None:
    """the configured equity universe (placeholders excluded) plus every symbol already held: the coverage denominator."""
    try:
        import history_backfill as HB
        return {t for t, _ in HB.configured_universe()}
    except Exception:          # noqa: BLE001
        return None


def refresh(expected: str | None = None, fetch=None, cal=None) -> dict:
    from app.forecast import tradingcal as TC
    cal = cal or TC.load_default() or TC.WEEKDAY_ONLY
    exp = expected or cal.last_final_session(dt.datetime.now(dt.timezone.utc)).isoformat()
    import fcntl
    RES.mkdir(parents=True, exist_ok=True)
    lk = open(RES / ".history-generation.lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lk.close()
        return {"status": "KEPT_PREVIOUS", "reason": "another history generation refresh is running", "generation": current_generation().name if current_generation() else None}
    if not LINK.is_symlink():
        adopt()
    prev = current_generation()
    staged = stage(fetch)
    rep, chosen = qualify_and_build(staged, prev, exp, cal, configured=configured_symbols())
    out = {k: v for k, v in rep.items() if k not in ("symbols",)}
    out["fills"] = len(rep["fills"])
    out["staged"] = str(staged)
    if rep["qualified"]:
        g = publish(staged, prev, rep, chosen)
        out.update(status="PUBLISHED", generation=g.name)
    else:
        out.update(status="KEPT_PREVIOUS", generation=prev.name if prev else None)
        rej = STAGING / "rejected"
        rej.mkdir(parents=True, exist_ok=True)
        (rej / f"{staged.name}.json").write_text(json.dumps({k: v for k, v in rep.items() if k != "symbols"}, indent=0, default=str))
        shutil.rmtree(staged, ignore_errors=True)                                 # a rejected staging is not kept (disk); its report is
    shutil.rmtree(staged, ignore_errors=True) if rep["qualified"] else None
    return out


def status() -> dict:
    g = current_generation()
    if g is None:
        return {"published": None, "history_max_is_directory": LINK.is_dir()}
    rec = json.loads((g / "GENERATION.json").read_text()) if (g / "GENERATION.json").exists() else {}
    return {"published": g.name, **{k: rec.get(k) for k in ("expected_session", "qualified", "share_at_expected", "benchmark_at_expected", "published_utc", "previous")},
            "fills": len(json.loads((g / "exchange-fills.json").read_text())) if (g / "exchange-fills.json").exists() else 0}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("adopt", "refresh", "status"))
    ap.add_argument("--session")
    a = ap.parse_args()
    out = adopt() if a.cmd == "adopt" else (refresh(a.session) if a.cmd == "refresh" else status())
    print(json.dumps(out, indent=1, default=str))
    return 0 if a.cmd != "refresh" or out.get("status") == "PUBLISHED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
