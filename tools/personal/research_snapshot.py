#!/usr/bin/env python3
"""Off-cycle RESEARCH SNAPSHOT of every qualified model family at the latest verified cutoff, plus labelled reconstructions of recent origins.
NOT a registered record: it never writes to any registered journal (shadow/, range-iv-shadow/, stack-fwd/, rev-fwd/, stack-fwd-v2/) and is never counted by any
study. Output: private-data/research/research-snapshots/<cutoff>__<created_utc>/ (snapshot.csv.gz per origin, manifest.json with input/model/code hashes).

Per origin (the liquid-250 roster at that session, the STACK_FWD rule):
  STACK_frozen   the registered STACK_FWD_v1 model (read-only, hash-verified) on the A1 features: exactly what that stream computes for a counted origin
  STACK_refit    the same A1 objective refitted on every label matured by the cutoff (research refit)
  C_refit        the rank-objective challenger (rank_obj_a1: date-balanced centred-rank target; ridge + GBT, raw mean) refitted on matured labels
  mom12_1        12-1 momentum (A1 feature), the economic reference
  consensus      mean of the percentile ranks of C_refit and STACK_refit; disagreement = |pct(C) - pct(STACK)| and the rank SD across the four
  point_h20      the matured pooled median (the frozen benchmark comparator): no model beats it on the benchmark, so no stock-specific point forecast is issued
  p_positive     unconditional matured base rate only; stock-specific probabilities ABSTAIN (no calibrated skill: A1 E3_PROB)
  ranges         RANGE_IV_v1's method applied off-cycle (EWMA scale from exchange closes for every name; ATM implied vol for F&O names; the registration's frozen z
                 quantiles): log-return quantiles 5/25/50/75/95 over the 20-session window; historical calibration only (prospective study at 0 counted origins)
Reconstructed origins are graded RECONSTRUCTED_REPLAY: features are causal as of their origin (A1 post-cutoff perturbation verified bit-identical), but the
inputs were acquired after the fact; they are never prospective. The 2026-11-20 origin doubles as a parity check against the LATE STACK_FWD_v1 records.

    research_snapshot.py run [--replay 2026-11-20,2026-11-27]"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import pickle
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
sys.path.insert(0, str(ROOT / "backend"))
import trhome  # noqa: E402

R = trhome.research()
SNAP = R / "research-snapshots"
IST = ZoneInfo("Asia/Kolkata")
REGISTERED = ("shadow", "range-iv-shadow", "stack-fwd", "rev-fwd", "stack-fwd-v2")
PROTECTED = REGISTERED + ("agg-all-signals-a1", "rank-obj-a1", "liquid250-benchmark-20261125", "benchmark-verify-20261125")      # frozen research artifacts the build must not touch
Q = (0.05, 0.25, 0.5, 0.75, 0.95)


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def journal_fingerprint(root: Path | None = None) -> dict:
    """hash of every file under each registered journal: compared before and after the run (the snapshot must leave them byte-identical)."""
    out = {}
    for d in PROTECTED:
        h = hashlib.sha256()
        base = root or R
        for f in sorted((base / d).rglob("*")) if (base / d).exists() else []:
            if f.is_file() and "work" not in f.relative_to(base / d).parts:
                h.update(str(f.relative_to(base)).encode())
                h.update(f.read_bytes())
        out[d] = h.hexdigest()
    return out


def entry_after(created: dt.datetime, cal) -> dt.date:
    """the first regular session whose 09:15 IST open is after the creation time."""
    d = created.astimezone(IST).date() - dt.timedelta(days=1)
    while True:
        d = cal.next_session_after(d)
        if dt.datetime.combine(d, dt.time(9, 15), tzinfo=IST) > created:
            return d


def fit_c(Z, meta, s_live: int) -> dict:
    """rank_obj_a1's rank-objective fit, once, on every row whose label matured by s_live (j + 22 <= s_live)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    import agg_all_signals_a1 as A
    import rank_obj_a1 as RO
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    yr = RO.centred_rank_by_origin(y, iv)
    nper = pd.Series(iv).map(pd.Series(iv).value_counts()).to_numpy().astype(float)
    w_all = 1.0 / nper
    grid = sorted(set(iv.tolist()))
    tr_o = [j for j in grid if j + 22 <= s_live]
    tr = np.isin(iv, tr_o) & np.isfinite(y)
    cut = tr_o[int(0.75 * len(tr_o))]
    fit_m, val_m = tr & (iv + 22 <= cut), tr & (iv >= cut)
    best, bl = None, np.inf
    for a in A.ALPHAS:
        m = RO.wridge(Z[fit_m], yr[fit_m], w_all[fit_m], a)
        e = float(np.sum(w_all[val_m] * (A.rpred(m, Z[val_m]) - yr[val_m]) ** 2))
        if e <= bl:
            best, bl = a, e
    mr = RO.wridge(Z[tr], yr[tr], w_all[tr], best)
    mg = HistGradientBoostingRegressor(loss="squared_error", **A.GBT).fit(Z[tr], yr[tr], sample_weight=w_all[tr] / w_all[tr].mean())
    return {"ridge": mr, "gbt": mg, "alpha": best, "train_rows": int(tr.sum()), "last_train_origin_i": int(max(tr_o))}


def build(origins: list[str], c) -> Path:
    """stack_fwd.build_features generalised to several live origins, output redirected into the snapshot's own work folder."""
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import stack_fwd as SF
    from app.forecast import pitroster as PR
    work = SNAP / "_work"
    work.mkdir(parents=True, exist_ok=True)
    (work / "protocol.json").write_bytes((SF.A1DIR / "protocol.json").read_bytes())
    dates = list(c["bp"].dates)
    tags = json.loads((L.OUT / "issuance.json").read_text())["issued"]
    frozen, idmap, same = SF.map_frozen_ids(c["info"], c["row_of"], c["bp"].close, {d: k for k, d in enumerate(dates)}, L.load_issued(), tags)
    live, members = {}, {}
    for o in origins:
        i = dates.index(o)
        ros = PR.roster_at(c["V"], i, liquid_top=L.TOP, min_observed=L.MIN_OBS)
        mem = [int(a) for a in ros["members"] if c["row_of"][a] >= 0 and np.isfinite(c["bp"].close[c["row_of"][a], i])]
        live[o], members[o] = np.array(mem), mem
    A.OUT = work
    L.load_issued = lambda: {**frozen, **live}
    A.stage_features()
    meta = pd.read_csv(work / "rows.csv.gz")
    if not same:
        lab = pd.read_csv(R / "benchmark-verify-20261125" / "labels-v2.csv.gz")
        SF.rekey_labels(meta, idmap, lab).to_csv(work / "rows.csv.gz", index=False)
    (work / "identity_map.json").write_text(json.dumps({"ids_unchanged": same, "pairs": int(len(idmap)), "moved": int((idmap["a"] != idmap["a_frozen"]).sum())}))
    return work


def ranges(origin: str, symbols: list[str]) -> pd.DataFrame:
    import opt_a1 as O
    import range_iv_shadow as RV
    reg = RV.registration()
    held = sorted(f.stem for f in (R / "nse-bhavcopy").glob("2*.zip") if f.stem <= origin)
    s_ew = RV.ewma_scale(held[-320:])
    cm = RV.cm_frame(origin)
    spot = {s_: float(v) for s_, v in cm["close"].items() if v > 0}
    fo_p = R / "nse-fo" / f"{origin}.csv.gz"
    feats = O.day_features(pd.read_csv(fo_p), spot, dt.date.fromisoformat(origin)) if fo_p.exists() else {}
    zi, ze = reg["forecasts"]["z_frozen_from_history"]["z_iv"], reg["forecasts"]["z_frozen_from_history"]["z_ew"]
    rows = []
    for s_ in symbols:
        r = {"symbol": s_}
        if s_ in s_ew:
            r.update({f"q_ew_{int(q * 100):02d}": s_ew[s_] * z for q, z in zip(Q, ze)})
        iv = (feats.get(s_) or {}).get("iv_atm")
        if iv is not None and np.isfinite(iv) and iv > 0 and s_ in s_ew:
            siv = iv * math.sqrt(20 / 252)
            r.update({f"q_iv_{int(q * 100):02d}": siv * z for q, z in zip(Q, zi)}, iv_atm=float(iv))
        rows.append(r)
    return pd.DataFrame(rows)


def run(replay: list[str]) -> dict:
    import agg_all_signals_a1 as A
    import liquid250_benchmark_20261125 as L
    import range_iv_shadow as RV
    created = dt.datetime.now(dt.timezone.utc)
    before = journal_fingerprint()
    cal = RV.cal()
    c = L.ctx()
    dates = list(c["bp"].dates)
    cutoff = dates[-1]
    expected = cal.last_final_session(dt.datetime.now(IST)).isoformat()
    origins = sorted(set(replay + [cutoff]))
    for o in origins:
        assert o in dates, f"{o} is not a panel session"
    log("cutoff", cutoff, "expected session", expected, "origins", origins)
    work = build(origins, c)
    d_ = np.load(work / "features.npz", allow_pickle=True)
    meta = pd.read_csv(work / "rows.csv.gz")
    fam = json.loads((work / "families.json").read_text())
    names = list(d_["names"])
    Z, _ = A.design(d_["X"], meta, fam, names, list(fam))
    s_cut = dates.index(cutoff)
    import stack_fwd as SF
    idx = json.loads((R / "stack-fwd/models/index.json").read_text())
    h_frozen = idx[-1]["sha256"]
    blob_f = (R / "stack-fwd/models" / f"{h_frozen}.pkl").read_bytes()
    assert sha(blob_f) == h_frozen, "registered model bytes changed"
    m_frozen = pickle.loads(blob_f)
    log("refitting STACK (A1 objective) on labels matured by", cutoff)
    blob_s, _, _ = SF.fit_models(work, s_cut)
    m_stack = pickle.loads(blob_s)
    log("refitting C (rank objective)")
    m_c = fit_c(Z, meta, s_cut)
    y, iv = meta["y"].to_numpy(), meta["i"].to_numpy()
    matured = (iv + 22 <= s_cut) & np.isfinite(y)
    med = float(np.nanmedian(y[matured]))
    base_rate = float((y[matured] > 0).mean())
    hq = {f"y_q{int(q * 100):02d}": float(np.quantile(y[matured], q)) for q in Q}
    outdir = SNAP / f"{cutoff}__{created:%Y%m%dT%H%M%SZ}"
    outdir.mkdir(parents=True, exist_ok=False)
    info = c["info"]
    summary = {}
    for o in origins:
        live = (meta["origin"] == o).to_numpy()
        a_live = meta.loc[live, "a"].to_numpy()
        sym = [info[int(a)]["symbols"][-1] for a in a_live]
        f_ = pd.DataFrame({"a": a_live, "ident": [info[int(a)]["ident"] for a in a_live], "symbol": sym})
        f_["STACK_frozen"] = 0.5 * (A.rpred(m_frozen["ridge"], Z[live]) + m_frozen["gbt"].predict(Z[live]))
        f_["STACK_refit"] = 0.5 * (A.rpred(m_stack["ridge"], Z[live]) + m_stack["gbt"].predict(Z[live]))
        f_["C_refit"] = 0.5 * (A.rpred(m_c["ridge"], Z[live]) + m_c["gbt"].predict(Z[live]))
        f_["mom12_1"] = d_["X"][live, names.index("mom12_1")]
        f_["features_missing"] = np.isnan(d_["X"][live]).sum(axis=1)
        for k in ("STACK_frozen", "STACK_refit", "C_refit", "mom12_1"):
            f_[f"pct_{k}"] = f_[k].rank(pct=True)
        f_["consensus_pct"] = (f_.pct_C_refit + f_.pct_STACK_refit) / 2
        f_["disagreement_C_vs_STACK"] = (f_.pct_C_refit - f_.pct_STACK_refit).abs()
        f_["rank_sd_4models"] = f_[[f"pct_{k}" for k in ("STACK_frozen", "STACK_refit", "C_refit", "mom12_1")]].std(axis=1)
        f_["point_h20_pct"] = med
        f_["point_note"] = "matured pooled median for every stock: no stock-specific point forecast beats it on the frozen benchmark"
        f_["p_positive_unconditional"] = base_rate
        f_ = f_.merge(ranges(o, sym), on="symbol", how="left")
        grade = "CURRENT_RESEARCH_SNAPSHOT" if o == cutoff else "RECONSTRUCTED_REPLAY"
        entry = entry_after(created, cal) if o == cutoff else cal.planned_window(dt.date.fromisoformat(o), 20)["entry"]
        exit_ = cal.sessions_after(entry - dt.timedelta(days=1), 20)[-1] if o == cutoff else cal.planned_window(dt.date.fromisoformat(o), 20)["exit"]
        f_["grade"], f_["origin"], f_["entry_session"], f_["exit_session"] = grade, o, entry.isoformat(), exit_.isoformat()
        f_ = f_.sort_values("consensus_pct", ascending=False)
        f_.to_csv(outdir / f"snapshot_{o}.csv.gz", index=False)
        summary[o] = {"grade": grade, "stocks": int(len(f_)), "entry_session": entry.isoformat(), "exit_session": exit_.isoformat(),
                      "median_spearman": {f"{a}~{b}": float(f_[a].corr(f_[b], method="spearman")) for a, b in (("STACK_frozen", "STACK_refit"), ("STACK_refit", "C_refit"), ("C_refit", "mom12_1"), ("STACK_frozen", "C_refit"))},
                      "top20_overlap_C_vs_STACK_refit": int(len(set(f_.nlargest(20, "C_refit").a) & set(f_.nlargest(20, "STACK_refit").a))),
                      "with_iv_range": int(f_.filter(like="q_iv_50").notna().any(axis=1).sum()), "with_ew_range": int(f_.filter(like="q_ew_50").notna().any(axis=1).sum()),
                      "top10_consensus": f_.head(10).symbol.tolist()}
    # parity: the 2026-11-20 replay with the frozen model against the recorded LATE STACK_FWD_v1 records (forecasts only; outcomes are not read)
    parity = None
    if "2026-11-20" in origins:
        rec = [json.loads(l)["body"] for l in (R / "stack-fwd/predictions.ndjson").read_text().splitlines() if l.strip()]
        rec = pd.DataFrame([r for r in rec if r.get("kind") == "FORECAST" and r.get("origin") == "2026-11-20"])
        rp = pd.read_csv(outdir / "snapshot_2026-11-20.csv.gz")
        mm = rec.merge(rp, on="symbol", how="outer", indicator=True)        # NOT ident: new listings renumber issuer ids AND idents between builds (2 Dec run: 141,591 ids moved)
        both = mm[mm._merge == "both"]
        parity = {"recorded": int(len(rec)), "replayed": int(len(rp)), "matched_by_symbol": int(len(both)), "max_abs_stack_pp_diff": float((both.stack_pp - both.STACK_frozen).abs().max()) if len(both) else None}
    after = journal_fingerprint()
    git = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=str(ROOT)).stdout.strip()
    code = {p: sha((ROOT / "tools/personal" / p).read_bytes()) for p in ("research_snapshot.py", "stack_fwd.py", "agg_all_signals_a1.py", "rank_obj_a1.py", "range_iv_shadow.py", "opt_a1.py", "liquid250_benchmark_20261125.py")}
    man = {"kind": "RESEARCH_SNAPSHOT", "status": "RESEARCH (not registered, not counted, not production)", "created_utc": created.isoformat(timespec="seconds"), "cutoff_session": cutoff,
           "expected_final_session_at_creation": expected, "git_head": git, "code_sha256": code, "origins": summary,
           "models": {"STACK_frozen": {"sha256": h_frozen, "fitted_for_origin": idx[-1]["fitted_for_origin"]}, "STACK_refit": {"sha256": sha(blob_s), "alpha": m_stack["alpha"], "train_rows": m_stack["train_rows"]},
                      "C_refit": {"sha256": sha(pickle.dumps(m_c)), "alpha": m_c["alpha"], "train_rows": m_c["train_rows"], "last_train_origin_i": m_c["last_train_origin_i"]}},
           "matured_labels": {"rule": "panel origin index j + 22 <= cutoff index, frozen v2 labels re-keyed (the frozen issuance ends 2026-10-19; later weekly origins are not in it)", "rows": int(matured.sum()),
                              "median_pct": med, "base_rate_positive": base_rate, **hq},
           "inputs": {"earnings_records_sha256": sha((R / "earnings/records.json.gz").read_bytes()), "announcements_index_sha256": sha((R / "nse-announcements/index.sqlite").read_bytes()),
                      "exchange_file_cutoff_sha256": sha((R / "nse-bhavcopy" / f"{cutoff}.zip").read_bytes()), "nsei_history_sha256": sha((R / "history-max/^NSEI.csv.gz").read_bytes()),
                      "identity_map": json.loads((work / "identity_map.json").read_text()), "features_sha256": sha((work / "features.npz").read_bytes()), "rows_sha256": sha((work / "rows.csv.gz").read_bytes())},
           "parity_2026_11_20": parity, "registered_journals_unchanged": before == after, "journal_fingerprints": after,
           "limitations": ["EXPLORATORY: no model here is validated; C is a challenger whose historical edge over STACK (+0.010 [-0.003, +0.022]) is unconfirmed",
                           "the ranking signal is concentrated in the least liquid tercile (historical IC ~0.09 vs ~0.02 in the most liquid)",
                           "A1 INSIDER features read the old (dead since May 2026) insider endpoint, as the registered v1 does",
                           "ranges carry only historical calibration; RANGE_IV_v1 has 0 counted prospective origins",
                           "earnings-feature availability depends on the acquisition vintage of the as-filed store (1,289 cells / 209 historical origins changed between the 25 Nov and 2 Dec builds); STACK's absolute-loss GBT amplifies such changes (refit vs frozen prediction corr ~0.83 at the same cutoff), so STACK_refit differs from STACK_frozen mostly through vintage and model instability, not new information"]}
    (outdir / "manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True, default=str))
    log("written", outdir)
    return man


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run",))
    ap.add_argument("--replay", default="2026-11-20,2026-11-27")
    a = ap.parse_args()
    man = run([s for s in a.replay.split(",") if s])
    print(json.dumps({k: man[k] for k in ("cutoff_session", "created_utc", "registered_journals_unchanged", "parity_2026_11_20", "origins")}, indent=1, default=str))
    return 0 if man["registered_journals_unchanged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
