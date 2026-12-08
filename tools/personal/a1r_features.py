#!/usr/bin/env python3
"""A1R_20261208: a SEPARATE, historically reconstructed ("survivorship-rehabilitated") version of A1's feature matrix (scientific rehabilitation
directive, 8 Dec 2026, Workstream B). A1's code, protocol and artifacts (agg-all-signals-a1/) are never modified. Outcome-blind: no label is read.

What changes against agg_all_signals_a1.stage_features (everything else is the same code path, the same rows, the same column order):
  R1 no store gate: ANNOUNCEMENTS and INSIDER are computed for every issued row; A1 forced them to missing unless the issuer's latest symbol was in TODAY's
     499-name store (agg_all_signals_a1.py:140-141), and their sources had been collected per symbol for that store only (a1r_lineage.py).
  R2 sources for departed / non-store issuers: the original stores PLUS the bounded acquisition of departed_sources_20261208.py (same exchange endpoints,
     same conduct), joined over EVERY symbol the issuer ever used (A1 joined on the latest symbol only: older-symbol files of renamed issuers were never
     read), with duplicate records removed at the record level (the same filing listed under two symbols counts once).
  R3 unknown is not zero: the insider source was requested from 2019-01-01 for every symbol, so an insider window that starts before 2019-01-01 is
     MISSING (NaN) for everyone; A1 coded it as zero activity for store names (missing coverage read as economic absence).
  R4 EARNINGS: the original as-filed records PLUS the 185 recovered standalone filings (filing-repair-20261202, each known from its own publication time),
     records under an issuer's older symbols re-keyed to the issuer (identity), and departed-issuer filings when acquired (earnings acquisition is
     reported separately; where none exists the family stays missing for that issuer and the asymmetry is MEASURED, not hidden).
  R5 ORDERS dropped: its events (order-feasibility-20261125) were derived for store issuers from attachment amounts that are not held for others; it cannot
     be reconstructed for departed issuers. (5% of store rows carried it.)
  SECTOR keeps A1's definition (today's index file -> 'Unknown' otherwise): a residual present-day gate, measured and handled by the availability policy of
  the attribution study, not hidden.
Also written: the ORIGINAL A1 definition recomputed on today's panel (rows keyed through the frozen-id map), compared with the frozen features.npz cell by
cell, as the reproduction / machinery check of every unchanged family.

    a1r_features.py build      -> private research a1r-20261208/{features_r.npz, features_orig_recomputed.npz, rows_r.csv.gz, build_receipt.json}"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome  # noqa: E402

RES = trhome.research()
OUT = RES / "a1r-20261208"
A1 = RES / "agg-all-signals-a1"
IST = ZoneInfo("Asia/Kolkata")
INSIDER_COVERAGE_START = dt.datetime(2019, 1, 1, tzinfo=IST)
ANN_STORES = (RES / "nse-announcements", RES / "nse-announcements-departed-20261208")
PIT_STORES = (RES / "news" / "nse-pit", RES / "news" / "nse-pit-departed-20261208")
INSIDER = ["ins_promo_netsell126", "ins_pledge_create63", "ins_pledge_invoke126", "ins_net_trades63"]


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---- pure helpers (unit-tested: backend/tests/test_a1r_features.py) ---------------------------------------------------------------------------------------

def _load(path: Path) -> list[dict]:
    try:
        d = json.loads(gzip.decompress(path.read_bytes()))
    except (OSError, EOFError, ValueError):
        return []
    if isinstance(d, dict):
        d = d.get("data", [])
    return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []


def ann_key(r: dict) -> tuple:
    return (str(r.get("an_dt") or r.get("sort_date") or ""), str(r.get("desc") or "").strip(), str(r.get("attchmntFile") or ""), str(r.get("attchmntText") or "")[:200])


def pit_key(r: dict) -> tuple:
    return tuple(str(r.get(k) or "").strip() for k in ("date", "acqName", "personCategory", "secAcq", "secVal", "acqMode", "tdpTransactionType",
                                                         "befAcqSharesPer", "afterAcqSharesPer", "acqfromDt", "acqtoDt"))


def alias_records(stores, symbols, key) -> list[dict]:
    """every record held for ANY of the issuer's symbols in ANY store, each distinct record once (key), in a stable order."""
    seen, out = set(), []
    for st in stores:
        for s in symbols:
            for r in _load(Path(st) / f"{s}.json.gz"):
                k = key(r)
                if k in seen:
                    continue
                seen.add(k)
                out.append(r)
    return sorted(out, key=lambda r: json.dumps(key(r), default=str))


def ann_events(records_by_row: dict[int, list[dict]], dates: tuple[str, ...]) -> list[tuple[int, int, frozenset]]:
    """the same (row, session, tags) events as app.forecast.announce.load_events, from already-gathered records."""
    from app.forecast import announce as AN
    out = []
    for k, recs in records_by_row.items():
        for r in recs:
            ts, q = AN.known_time_quality(r)
            if ts is None:
                continue
            s = AN.assign_session(ts, dates)
            if s is not None and s < len(dates):
                out.append((k, s, AN.tag(r.get("desc"), r.get("attchmntText"))))
    out.sort(key=lambda e: (e[0], e[1]))
    return out


def pit_events(records: list[dict]) -> list[tuple]:
    """A1's insider parse (agg_all_signals_a1.stage_features), unchanged."""
    ev = []
    for x in records:
        try:
            t = dt.datetime.strptime(str(x["date"]).strip(), "%d-%b-%Y %H:%M").replace(tzinfo=IST)
            b, a_ = float(str(x.get("befAcqSharesPer")).replace(",", "")), float(str(x.get("afterAcqSharesPer")).replace(",", ""))
            delta = a_ - b
        except (KeyError, ValueError, TypeError):
            try:
                t = dt.datetime.strptime(str(x["date"]).strip(), "%d-%b-%Y %H:%M").replace(tzinfo=IST)
            except (KeyError, ValueError):
                continue
            delta = 0.0
        ev.append((t, x.get("personCategory"), x.get("acqMode"), x.get("tdpTransactionType"), delta))
    return ev


def insider_features(ev, co, c63, c126, promo, coverage_start=INSIDER_COVERAGE_START) -> list[float]:
    """A1's four insider features; NaN for every one when the longest window starts before the source's coverage (R3: unknown is not zero)."""
    if c126 < coverage_start:
        return [np.nan] * 4
    ns = sum(-d for t, cat, m, ty, d in ev if c126 < t <= co and cat in promo and m in ("Market Sale", "Market Purchase"))
    pc = sum(1 for t, cat, m, ty, d in ev if c63 < t <= co and cat in promo and m == "Pledge Creation")
    pi = sum(1 for t, cat, m, ty, d in ev if c126 < t <= co and cat in promo and (ty == "Pledge Invoke" or m == "Invocation of pledge"))
    nt = sum((1 if m == "Market Purchase" else -1) for t, cat, m, ty, d in ev if c63 < t <= co and m in ("Market Sale", "Market Purchase"))
    return [ns, pc, pi, nt]


def alias_map(info) -> dict[str, int]:
    """symbol -> identity index for symbols used by exactly one identity (a reused symbol is ambiguous and never re-keyed)."""
    owners = defaultdict(set)
    for a, inf in enumerate(info):
        for s in inf["symbols"]:
            owners[s].add(a)
    return {s: next(iter(v)) for s, v in owners.items() if len(v) == 1}


# ---- build -----------------------------------------------------------------------------------------------------------------------------------------------

def build(live_origins: list[str] | None = None, tag: str = "") -> dict:
    """tag '' = A1R_20261208 (frozen inputs of the attribution); tag 'r2' = A1R2 (independent methodology review, 8 Dec 2026): an EMPTY source file
    is covered only for fund units (INF ISIN: no corporate announcements exist) and otherwise unknown; insider windows past the original feed's last
    record are unknown; the live as-of breadth is computed (it is NaN in A1's issuance table after 2026-10-19)."""
    sfx = f"_{tag}" if tag else ""
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    from app.data.universe import load_universe
    from app.forecast import announce as AN
    from app.forecast import delivery as DV
    from app.forecast import earnings as EA
    from app.forecast import panelfeat as PF
    from app.forecast import panelfeat_sector as PS
    from app.forecast import pitroster as PR
    from app.forecast import riskfeat as RF
    OUT.mkdir(parents=True, exist_ok=True)
    c = L.ctx()
    bp, bf, info, row_of, V = c["bp"], c["bf"], c["info"], c["row_of"], c["V"]
    dates = tuple(bp.dates)
    N = len(bp.tickers)
    ixp = {d: i for i, d in enumerate(dates)}
    sym = [t.split("#")[0] for t in bp.tickers]
    tick_ns = tuple(s + ".NS" for s in sym)
    ident_of_row = np.full(N, -1)
    for a in range(len(info)):
        if row_of[a] >= 0:
            ident_of_row[row_of[a]] = a
    aliases = {k: list(info[int(ident_of_row[k])]["symbols"]) if ident_of_row[k] >= 0 else [sym[k]] for k in range(N)}
    # --- unchanged families, A1's code -----------------------------------------------------------------------------------------------------------------
    med = PR.trailing_value_median(V, 60)
    obs = np.cumsum(np.isfinite(V), axis=1)
    rank = np.argsort(np.argsort(-np.where(np.isfinite(med), med, -np.inf), axis=0, kind="mergesort"), axis=0)
    roster_row = ((rank < 700) & np.isfinite(med) & (obs >= 120))[ident_of_row]
    store_syms = {t[:-3] for t in c["p"].tickers}
    secmap = {u.ticker[:-3] if u.ticker.endswith(".NS") else u.ticker: u.sector for u in load_universe()}
    sectors = [secmap.get(s, "Unknown") for s in sym]
    sec = PS.compute(bp, {**bf, "eligible": bf["eligible"] & roster_row}, sectors)
    traded, deliv = DV.load_arrays(RES / "nse-mto", dates, tick_ns)
    t2, d2 = np.full_like(traded, np.nan), np.full_like(deliv, np.nan)
    t2[:, 1:], d2[:, 1:] = traded[:, :-1], deliv[:, :-1]
    dv = DV.compute(bp, t2, d2)
    with np.errstate(all="ignore"):
        lr = np.full(bp.close.shape, np.nan)
        lr[:, 1:] = np.log(bp.close[:, 1:] / bp.close[:, :-1])
    vol = np.sqrt(A.H * RF.ewma(lr))
    log("unchanged families")
    # --- EARNINGS: original (A1) and reconstructed (R4) -----------------------------------------------------------------------------------------------------
    recs = json.loads(gzip.decompress((RES / "earnings" / "records.json.gz").read_bytes()))
    ea0, _ = EA.compute(recs, tick_ns, dates)
    am = alias_map(info)
    latest = {a: info[a]["symbols"][-1] for a in range(len(info))}
    rec_extra = []
    rp = RES / "filing-repair-20261202" / "records-recovered.json.gz"
    if rp.exists():
        rec_extra += json.loads(gzip.decompress(rp.read_bytes()))
    dp = OUT / "earnings-departed-records.json.gz"
    if dp.exists():
        rec_extra += json.loads(gzip.decompress(dp.read_bytes()))
    rekeyed = 0
    recs_r = []
    for r in recs + rec_extra:
        s = str(r.get("symbol"))
        a = am.get(s)
        if a is not None and latest[a] != s:
            r = {**r, "symbol": latest[a]}
            rekeyed += 1
        recs_r.append(r)
    ea1, _ = EA.compute(recs_r, tick_ns, dates)
    log("earnings", "re-keyed records", rekeyed, "extra records", len(rec_extra))
    # --- ANNOUNCEMENTS: original (A1: latest-symbol file of the original store) and reconstructed (R1, R2) ----------------------------------------------------
    an0 = AN.compute(bp, AN.load_events(ANN_STORES[0], tick_ns, dates))
    ann_by_row = {k: alias_records(ANN_STORES, aliases[k], ann_key) for k in range(N)}
    an1 = AN.compute(bp, ann_events(ann_by_row, dates))
    # R3 (also for announcements): a source FILE that exists (possibly an empty list) means covered, so zero events are a genuine zero; no file for any of
    # the issuer's symbols in any store means NOT covered -> the family is missing (NaN), never zero
    ann_cov = np.array([any((st / f"{s}.json.gz").exists() for st in ANN_STORES for s in aliases[k]) for k in range(N)])
    pit_cov = np.array([any((st / f"{s}.json.gz").exists() for st in PIT_STORES for s in aliases[k]) for k in range(N)])
    pit_end = None
    if tag:
        fund = np.array([ident_of_row[k] >= 0 and any(str(x).startswith("INF") for x in info[int(ident_of_row[k])].get("isins", ())) for k in range(N)])
        ann_cov = np.array([bool(ann_by_row[k]) or (ann_cov[k] and fund[k]) for k in range(N)])          # empty file: covered only for fund units

    for f_ in AN.NEW_FEATURES:
        an1[f_] = np.where(ann_cov[:, None], an1[f_], np.nan)
    log("announcements")
    # --- INSIDER: original (A1) and reconstructed (R1-R3) -------------------------------------------------------------------------------------------------
    pit0 = defaultdict(list)
    for f in sorted(PIT_STORES[0].glob("*.json.gz")):
        try:
            items = json.loads(gzip.decompress(f.read_bytes()))
        except Exception:       # noqa: BLE001
            continue
        pit0_items = items if isinstance(items, list) else items.get("data", []) if isinstance(items, dict) else []
        for x in pit0_items:
            if isinstance(x, dict):
                pit0[x.get("symbol")].extend(pit_events([x]))
    pit1 = {k: pit_events(alias_records(PIT_STORES, aliases[k], pit_key)) for k in range(N)}
    if tag:
        last = [t for k_ in range(N) for (t, *_r) in pit1.get(k_, ())]
        pit_end = max(last) if last else None                         # the original feed's last broadcast (the corporates-pit endpoint stopped ~1 May 2026)
    orders = defaultdict(list)
    for e in json.loads((RES / "order-feasibility-20261125" / "feasibility.json").read_text())["events_all"]:
        orders[e["symbol"]].append((dt.datetime.fromisoformat(e["first_avail"]), float(e["z"])))
    log("insider")
    # --- rows: A1's frozen grid, mapped to today's ids -------------------------------------------------------------------------------------------------
    issuance = json.loads((L.OUT / "issuance.json").read_text())
    breadth = {r["origin"]: r["asof_breadth_mom63"] for r in issuance["per_origin"]}
    rows = pd.read_csv(A1 / "rows.csv.gz")
    _, idm, _ = SF.map_frozen_ids(info, row_of, bp.close, ixp, L.load_issued(), issuance["issued"])
    assert not idm.duplicated(["origin", "a_frozen"]).any() and not idm.duplicated(["origin", "a"]).any(), "identity map not bijective"
    cur = dict(zip(zip(idm.origin, idm.a_frozen), idm.a))
    fam0 = json.loads((A1 / "families.json").read_text())
    names0 = [f for v in fam0.values() for f in v]
    fam1 = {g: v for g, v in fam0.items() if g != "ORDERS"}
    names1 = [f for v in fam1.values() for f in v]
    src0 = {**{f: bf["X"][f] for f in PF.FEATURES}, **sec, **dv, **ea0, **an0}
    src1 = {**{f: bf["X"][f] for f in PF.FEATURES}, **sec, **dv, **ea1, **an1}
    cut = lambda d: dt.datetime.fromisoformat(d + "T15:30:00").replace(tzinfo=IST)    # noqa: E731
    X0, X1, meta = [], [], []
    for o, af in zip(rows.origin, rows.a):
        a = cur[(o, int(af))]
        k, i = int(row_of[a]), ixp[o]
        s_ = sym[k]
        co, c63, c126, c20 = cut(o), cut(dates[max(0, i - 63)]), cut(dates[max(0, i - 126)]), cut(dates[max(0, i - 20)])
        ctx_v = [float(bf["context"]["bench_mom63"][i]), float(bf["context"]["bench_vol21"][i]), breadth.get(o)]
        base = [src0[f][k, i] for f in PF.FEATURES] + [vol[k, i]] + [src0[f][k, i] for f in PS.NEW_FEATURES] + [src0[f][k, i] for f in DV.NEW_FEATURES]
        # original A1 definition
        v0 = base + [src0[f][k, i] for f in EA.FEATURES] + [src0[f][k, i] if s_ in store_syms else np.nan for f in AN.NEW_FEATURES]
        if s_ in store_syms:
            v0 += insider_features(pit0.get(s_, ()), co, c63, c126, A.PROMO, coverage_start=dt.datetime(1900, 1, 1, tzinfo=IST))
            v0 += [sum(z for t, z in orders.get(s_, ()) if c20 < t <= co)]
        else:
            v0 += [np.nan] * 5
        X0.append(v0 + ctx_v)
        # reconstructed
        ins = insider_features(pit1.get(k, ()), co, c63, c126, A.PROMO) if pit_cov[k] and (pit_end is None or co <= pit_end) else [np.nan] * 4
        v1 = base + [src1[f][k, i] for f in EA.FEATURES] + [src1[f][k, i] for f in AN.NEW_FEATURES] + ins
        X1.append(v1 + ctx_v)
        meta.append({"origin": o, "a": int(af), "a_current": int(a), "k_current": k, "i_current": i, "symbol": s_, "store_present": s_ in store_syms,
                     "ann_source_held": bool(ann_cov[k]), "pit_source_held": bool(pit_cov[k]), "ann_records": len(ann_by_row[k]), "n_aliases": len(aliases[k])})
    X0, X1 = np.array(X0, float), np.array(X1, float)
    # live origins (research snapshot): the liquid roster at the session, as stack_fwd / research_snapshot select it; reconstructed definition only
    if live_origins:
        XL, ML = [], []
        for o in live_origins:
            i = ixp[o]
            ros = PR.roster_at(V, i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
            co, c63, c126 = cut(o), cut(dates[max(0, i - 63)]), cut(dates[max(0, i - 126)])
            br_live = breadth.get(o)
            if br_live is None and tag:                                  # A1R2: the as-of breadth the benchmark defines (liquid250 peer_breadth), computed for the live origin
                mom_id = np.full((len(info), len(dates)), np.nan)
                okr = row_of >= 0
                mom_id[okr] = bf["X"]["mom63"][row_of[okr]]
                br_live = PR.peer_breadth(mom_id, ros)
            ctx_v = [float(bf["context"]["bench_mom63"][i]), float(bf["context"]["bench_vol21"][i]), np.nan if br_live is None else br_live]
            for a in ros["members"]:
                k = int(row_of[a])
                if k < 0 or not np.isfinite(bp.close[k, i]):
                    continue
                base = [src1[f][k, i] for f in PF.FEATURES] + [vol[k, i]] + [src1[f][k, i] for f in PS.NEW_FEATURES] + [src1[f][k, i] for f in DV.NEW_FEATURES]
                ins = insider_features(pit1.get(k, ()), co, c63, c126, A.PROMO) if pit_cov[k] and (pit_end is None or co <= pit_end) else [np.nan] * 4
                v1 = base + [src1[f][k, i] for f in EA.FEATURES] + [src1[f][k, i] for f in AN.NEW_FEATURES] + ins
                XL.append(v1 + ctx_v)
                ML.append({"origin": o, "a_current": int(a), "k_current": k, "i_current": i, "symbol": sym[k], "store_present": sym[k] in store_syms,
                           "ann_source_held": bool(ann_cov[k]), "pit_source_held": bool(pit_cov[k])})
        np.savez_compressed(OUT / f"features_r_live{sfx}.npz", X=np.array(XL, float), names=np.array(names1))
        pd.DataFrame(ML).to_csv(OUT / f"rows_r_live{sfx}.csv.gz", index=False)
        log("live rows", len(ML))
    frozen = np.load(A1 / "features.npz", allow_pickle=True)
    XF = frozen["X"]
    assert list(frozen["names"]) == names0
    repro = {}
    for j, f in enumerate(names0):
        a_, b_ = XF[:, j], X0[:, j]
        both = np.isfinite(a_) & np.isfinite(b_)
        repro[f] = {"finite_pattern_equal": bool((np.isfinite(a_) == np.isfinite(b_)).all()), "max_abs_diff": float(np.max(np.abs(a_[both] - b_[both]))) if both.any() else 0.0,
                    "cells_differ": int(((np.isfinite(a_) != np.isfinite(b_)) | (both & (np.abs(a_ - b_) > 1e-9))).sum())}
    np.savez_compressed(OUT / f"features_orig_recomputed{sfx}.npz", X=X0, names=np.array(names0))
    np.savez_compressed(OUT / f"features_r{sfx}.npz", X=X1, names=np.array(names1))
    (OUT / f"families_r{sfx}.json").write_text(json.dumps(fam1, indent=1))
    pd.DataFrame(meta).to_csv(OUT / f"rows_r{sfx}.csv.gz", index=False)
    cov = {f: {"orig": float(np.isfinite(XF[:, names0.index(f)]).mean()), "r": float(np.isfinite(X1[:, j]).mean())} for j, f in enumerate(names1)}
    m = pd.DataFrame(meta)
    sp = m.store_present.to_numpy()
    by_store = {}
    for g in ("EARNINGS", "ANNOUNCEMENTS", "INSIDER"):
        j0 = [names0.index(f) for f in fam0[g]]
        j1 = [names1.index(f) for f in fam1[g]]
        o0, o1 = np.isfinite(XF[:, j0]).any(1), np.isfinite(X1[:, j1]).any(1)
        by_store[g] = {"orig_observed_store_present": float(o0[sp].mean()), "orig_observed_store_absent": float(o0[~sp].mean()),
                       "r_observed_store_present": float(o1[sp].mean()), "r_observed_store_absent": float(o1[~sp].mean())}
    receipt = {"version": "A1R2_20261208" if tag else "A1R_20261208", "pit_feed_end": None if pit_end is None else pit_end.isoformat(), "built_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": int(len(m)),
               "reproduction_of_frozen_A1": {"families_reproduced_exactly": sorted({g for g, v in fam0.items() if all(repro[f]["cells_differ"] == 0 for f in v)}),
                                             "per_feature": repro},
               "coverage": cov, "observed_by_store_membership": by_store, "earnings_records_rekeyed_to_issuer": rekeyed, "earnings_extra_records": len(rec_extra),
               "insider_coverage_start": INSIDER_COVERAGE_START.isoformat(),
               "inputs_sha256": {str(p.relative_to(RES)): sha(p.read_bytes()) for p in (A1 / "features.npz", A1 / "rows.csv.gz", RES / "earnings" / "records.json.gz")
                                 if p.exists()},
               "departed_store_manifests_sha256": {str(p.relative_to(RES)): sha(p.read_bytes()) for st in (ANN_STORES[1], PIT_STORES[1]) for p in [st / "manifest.ndjson"] if p.exists()},
               "code_sha256": {f: sha((ROOT / "tools/personal" / f).read_bytes()) for f in ("a1r_features.py", "agg_all_signals_a1.py")}}
    (OUT / f"build_receipt{sfx}.json").write_text(json.dumps(receipt, indent=1, default=str))
    log("built", X1.shape)
    return {k: receipt[k] for k in ("rows", "observed_by_store_membership")} | {"reproduced": receipt["reproduction_of_frozen_A1"]["families_reproduced_exactly"]}


if __name__ == "__main__":
    live = sys.argv[sys.argv.index("--live") + 1].split(",") if "--live" in sys.argv else None
    tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
    print(json.dumps(build(live, tag), indent=1, default=str))
