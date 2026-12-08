#!/usr/bin/env python3
"""Differential parity (directive Part III section 8), outcome-free, for the A1-design STACK path at historical and live origins.

Three paths are compared on the SAME rows (the preserved 2026-12-04 STACK_FWD_v1 build: every frozen A1 origin + the live origin, with the as-of breadth
the amended emit sets):
  A  original frozen A1 matrix (agg-all-signals-a1/features.npz)                         [historical rows]
  B  the live/production path (stack_fwd build_features: A1 stage_features, today)      [every row]
  C  an independent reference that reads RAW files with its own code (no bhavpanel / panelfeat / pitroster import):
       - context: bench_mom63 and bench_vol21 from the provider ^NSEI file (history-max/^NSEI.csv.gz); asof_breadth from breadth_reference.py
       - price: mom21/63/126/12-1, rev5, vol21/63, prox252, dist_low252, ma50_gap from the raw exchange bhavcopy closes (both layouts), matched by the
         identity's ISINs, at six origins (five historical + the live one); rows with a suspected corporate action in the 253-session window (a daily
         close/prevclose move above 35%, or an ISIN change) are classified, not compared
A vs B over every historical cell is read from the gate replay (gate_replay.json historical_parity). Output: breadth-incident-20261208/parity.json"""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools/personal"))
import trhome                                   # noqa: E402

RES = trhome.research()
INC = RES / "breadth-incident-20261208"
LIVE = "2026-12-04"
PRICE_CHECK = ("mom21", "mom63", "mom126", "mom12_1", "rev5", "vol21", "vol63", "prox252", "dist_low252", "ma50_gap")


def read_bhav(p: Path) -> pd.DataFrame:
    """own minimal reader of one exchange bhavcopy zip (legacy SYMBOL/SERIES/CLOSE/PREVCLOSE/ISIN and UDiFF TckrSymb/SctySrs/ClsPric/PrvsClsgPric/ISIN)."""
    z = zipfile.ZipFile(io.BytesIO(p.read_bytes()))
    df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), dtype=str, low_memory=False)
    df.columns = [c.strip() for c in df.columns]
    if "TckrSymb" in df.columns:
        df = df.rename(columns={"TckrSymb": "SYMBOL", "SctySrs": "SERIES", "ClsPric": "CLOSE", "PrvsClsgPric": "PREVCLOSE"})
    df = df[["SYMBOL", "SERIES", "CLOSE", "PREVCLOSE", "ISIN"]].copy()
    for c in ("SYMBOL", "SERIES", "ISIN"):
        df[c] = df[c].astype(str).str.strip()
    df = df[df["SERIES"].isin(["EQ", "BE", "BZ"])]
    df["CLOSE"] = pd.to_numeric(df["CLOSE"], errors="coerce")
    df["PREVCLOSE"] = pd.to_numeric(df["PREVCLOSE"], errors="coerce")
    df["pri"] = df["SERIES"].map({"EQ": 0, "BE": 1, "BZ": 2})
    return df.sort_values("pri").drop_duplicates("ISIN")


def main() -> int:
    import breadth_reference as BR
    import liquid250_benchmark_20261125 as L
    c = L.ctx()                                                        # used ONLY for the panel calendar (a documented known deviation) and identities
    dates = list(c["bp"].dates)
    src = INC / "issued-20261204-work" / "stack-fwd-v1"
    d = np.load(src / "features.npz", allow_pickle=True)
    X, names = d["X"].copy(), list(d["names"])
    meta = pd.read_csv(src / "rows.csv.gz")
    live = (meta["origin"] == LIVE).to_numpy()
    X[live, names.index("asof_breadth")] = BR.breadth(c["V"], BR.identity_close(c["bp"].close, c["row_of"]), dates.index(LIVE))["value"]
    out = {"written_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "outcomes_read": False}
    # ---- context (every origin in the build) ------------------------------------------------------------------------------------------------------
    nsei = pd.read_csv(RES / "history-max" / "^NSEI.csv.gz")
    dcol = next(cn for cn in nsei.columns if cn.lower() in ("date", "datetime"))
    ccol = next(cn for cn in nsei.columns if cn.lower() in ("close", "adj close", "adj_close"))
    s = pd.Series(pd.to_numeric(nsei[ccol], errors="coerce").to_numpy(), index=pd.to_datetime(nsei[dcol]).dt.strftime("%Y-%m-%d")).groupby(level=0).last()
    b = s.reindex(dates).to_numpy(float)
    mom = np.full(len(b), np.nan)
    mom[63:] = b[63:] / b[:-63] - 1
    lr = np.full(len(b), np.nan)
    lr[1:] = np.log(b[1:] / b[:-1])
    vol = pd.Series(lr).rolling(21, min_periods=18).std().to_numpy()
    ix = {dd: k for k, dd in enumerate(dates)}
    oi = meta["origin"].map(ix).to_numpy()
    ctx = {}
    for f, ref in (("bench_mom63", mom), ("bench_vol21", vol)):
        got = X[:, names.index(f)]
        diff = np.abs(got - ref[oi])
        ctx[f] = {"rows": int(len(got)), "max_abs_diff": float(np.nanmax(diff)), "rows_over_1e-12": int((diff > 1e-12).sum()), "live_value": float(got[live][0]), "live_reference": float(ref[ix[LIVE]])}
    out["context_independent"] = {**ctx, "asof_breadth": {"source": "breadth_incident_20261208 frozen 773/773 exact + live sessions exact", "live_value": float(X[live, names.index("asof_breadth")][0])}}
    print("context", out["context_independent"], flush=True)
    # ---- price features from raw exchange files --------------------------------------------------------------------------------------------------
    frozen_or = sorted(set(meta.loc[~live, "origin"]))
    pick = [min(frozen_or, key=lambda o: abs(pd.Timestamp(o) - pd.Timestamp(t))) for t in ("2014-03-03", "2017-06-05", "2020-04-06", "2023-01-02", "2026-10-19")] + [LIVE]
    need = sorted({dates[k] for o in pick for k in range(max(0, ix[o] - 253), ix[o] + 1)})
    raw = {}
    for dd in need:
        p = RES / "nse-bhavcopy" / f"{dd}.zip"
        if p.exists():
            try:
                raw[dd] = read_bhav(p).set_index("ISIN")
            except Exception:   # noqa: BLE001
                pass
    rows_out, cls = [], {"compared": 0, "skipped_corporate_action_or_isin_change": 0, "skipped_missing_bars": 0}
    feats = {f: [] for f in PRICE_CHECK}
    for o in pick:
        i = ix[o]
        win = dates[max(0, i - 253): i + 1]
        for r in meta[(meta["origin"] == o)].itertuples():
            isins = [z for z in c["info"][int(r.a)]["isins"] if isinstance(z, str)]
            cl, pc = [], []
            for dd in win:
                f_ = raw.get(dd)
                hit = None
                if f_ is not None:
                    for z in isins:
                        if z in f_.index:
                            hit = f_.loc[z]
                            break
                cl.append(float(hit["CLOSE"]) if hit is not None else np.nan)
                pc.append(float(hit["PREVCLOSE"]) if hit is not None else np.nan)
            C_, P_ = np.array(cl), np.array(pc)
            if np.isnan(C_[-1]) or np.isnan(C_).sum() > 3:
                cls["skipped_missing_bars"] += 1
                continue
            jumps = np.abs(C_ / P_ - 1)
            if np.nanmax(jumps) > 0.35 or len(isins) > 1:
                cls["skipped_corporate_action_or_isin_change"] += 1
                continue
            Cs = pd.Series(C_)
            lrs = np.log(Cs).diff()
            ref = {"mom21": C_[-1] / C_[-22] - 1, "mom63": C_[-1] / C_[-64] - 1, "mom126": C_[-1] / C_[-127] - 1, "mom12_1": C_[-22] / C_[-253] - 1,
                   "rev5": -(C_[-1] / C_[-6] - 1), "vol21": lrs.iloc[-21:].std() if lrs.iloc[-21:].notna().sum() >= 18 else np.nan,
                   "vol63": lrs.iloc[-63:].std() if lrs.iloc[-63:].notna().sum() >= 55 else np.nan,
                   "prox252": C_[-1] / np.nanmax(C_[-252:]), "dist_low252": C_[-1] / np.nanmin(C_[-252:]) - 1, "ma50_gap": C_[-1] / np.nanmean(C_[-50:]) - 1}
            cls["compared"] += 1
            k = int(r.Index)
            for f in PRICE_CHECK:
                g = X[k, names.index(f)]
                feats[f].append((o, int(r.a), g, ref[f]))
    res = {}
    for f, v in feats.items():
        a = np.array([[x[2], x[3]] for x in v], float)
        ok = np.isfinite(a).all(1)
        rel = np.abs(a[ok, 0] - a[ok, 1]) / np.maximum(1e-9, np.abs(a[ok, 1]))
        bad = [v[j] for j in np.where(ok)[0][rel > 1e-6]]
        res[f] = {"rows": int(ok.sum()), "max_rel_diff": float(rel.max()) if len(rel) else None, "rows_rel_diff_over_1e-6": int((rel > 1e-6).sum()),
                  "examples": [{"origin": x[0], "a": x[1], "symbol": c["info"][x[1]]["symbols"][-1], "production": float(x[2]), "reference": float(x[3])} for x in bad[:4]],
                  "nan_mismatch": int((np.isfinite(a[:, 0]) != np.isfinite(a[:, 1])).sum()),
                  "by_origin": {o: {"rows": int(sum(1 for j in np.where(ok)[0] if v[j][0] == o)), "rel_diff_over_1e-6": int(sum(1 for j, rr in zip(np.where(ok)[0], rel) if v[j][0] == o and rr > 1e-6)),
                                    "median_abs_diff": float(np.median([abs(a[j, 0] - a[j, 1]) for j in np.where(ok)[0] if v[j][0] == o] or [np.nan]))} for o in pick}}
    out["price_independent"] = {"origins": pick, "classification": cls, "features": res}
    print("price", json.dumps(out["price_independent"])[:3000], flush=True)
    gr = json.loads((INC / "gate_replay.json").read_text())
    out["historical_frozen_vs_today_build"] = {k: {kk: vv for kk, vv in v.items() if kk != "examples"} for k, v in gr["cases"]["STACK_FWD_v1"]["corrected"]["info"]["historical_parity"].items()}
    (INC / "parity.json").write_text(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
