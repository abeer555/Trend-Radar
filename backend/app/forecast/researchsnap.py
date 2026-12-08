"""One stock's block of the latest RESEARCH SNAPSHOT (tools/personal/research_snapshot.py) for the stock page, read-only and separately labelled.

What the page may show, by design (post-consolidation directive, Workstream H):
  * status is always EXPLORATORY research: not validated, not a registered prospective record, not the default ranking, not advice;
  * a percentile only when the stock is RANKED (FULL or PARTIAL feature support). A LOW_SUPPORT stock (the non-price families wholly missing) or a fund unit
    (NOT_APPLICABLE) gets NO model percentile at all: the models answer missing information with a survivorship-learned penalty (missingness-d2), so a low
    score there would read as adverse evidence that does not exist;
  * the point forecast is the unconditional matured median (identical for every stock) and the probability is the unconditional base rate, both labelled so;
  * ranges carry 'historical calibration only' (the prospective range studies have no counted origins yet);
  * the input freshness of the snapshot (cutoff, history generation and whether it qualified) is passed through.
UNAVAILABLE when no snapshot exists or the stock is not in it."""
from __future__ import annotations

import gzip
import io
import json
import math
from pathlib import Path

import pandas as pd

SCHEMA = "TR_RESEARCH_SNAPSHOT_VIEW_V1"
WITHHELD = {"WITHHELD_LOW_SUPPORT": "Rank withheld: this stock lacks the non-price inputs (results filings, announcements, insider and order data, sector) the "
                                    "research models use. They answer missing information with a penalty learned from stocks that later left the index, so a low "
                                    "score here would reflect missing data, not evidence about the company.",
            "WITHHELD_NOT_AN_EQUITY": "Not ranked: this security is a fund unit (ETF), not a company's shares.",
            "WITHHELD_UNVERIFIED_INSTRUMENT": "Not ranked: the security's identity as a company share could not be verified from the exchange file.",
            "WITHHELD_OUTSIDE_TRAINING_POPULATION": "Rank withheld: on this date the stock is outside the population the models were trained on (fewer "
                                                    "than 250 of the last 253 trading sessions, or a one-day price move above 35% within the last year, "
                                                    "usually an unadjusted share split or bonus); the registered forecasts exclude it too."}
STALE_AFTER_DAYS = 8


def latest(root: Path) -> Path | None:
    try:
        # a superseded (defective) snapshot stays in research history but is never served as the current one (release 9 Dec 2026)
        cands = sorted((d for d in Path(root).iterdir() if d.is_dir() and not d.name.startswith("_") and (d / "manifest.json").exists()
                        and not (d / "SUPERSEDED.json").exists()), key=lambda d: d.name)
    except OSError:
        return None
    return cands[-1] if cands else None


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# shown for RANKED names only: on the 4 Dec 2026 snapshot the corrected candidate still placed the 19 low-support names at a mean percentile of 0.17
# (11 of 19 in the bottom 30; the old consensus 0.10): better, but not neutral (the tree half reads a pattern of neutral-zero inputs), so a low-support
# name keeps its withheld rank and gets no corrected rank either
CORRECTED_SHOWN_FOR = ("RANKED",)


def _pct(v) -> float | None:
    f = _num(v)
    return None if f is None else round(100.0 * f, 2)


def _corrected(d: Path, sym: str, status: str) -> dict | None:
    """the corrected-information exploratory candidate (a1r_snapshot.py add-on: reconstructed features without the survivorship channel; absent
    families are neutral, never a penalty). None when the add-on is absent or unreadable, or for instruments it never covers (ETFs, unverified)."""
    if status not in CORRECTED_SHOWN_FOR:
        return None
    try:
        addon = json.loads((d / "a1r_addon.json").read_text())
        c = pd.read_csv(io.BytesIO(gzip.decompress((d / "a1r_candidates.csv.gz").read_bytes())))
    except Exception:          # noqa: BLE001 - absent or corrupt add-on: the block is shown without it
        return None
    row = c[c["symbol"] == sym]
    if row.empty:
        return None
    r = row.iloc[0]
    fams = ("ANNOUNCEMENTS", "INSIDER", "DELIVERY")
    return {"status": "EXPLORATORY_RESEARCH", "variant": addon.get("variant"),
            "label": "Reconstructed-information research ranking (post-hoc variant, exploratory): built without the inputs that depend on today's index membership (sector, results filings) and without missing-data penalties. Not shown better than the registered ranking or than 12-1 momentum. Not validated, not registered.",
            "c_pct": _pct(r.get("C_R_pct")), "stack_pct": _pct(r.get("STACK_R_pct")),
            "support": {f: bool(r.get(f"support_{f}")) for f in fams if f"support_{f}" in c.columns},
            "historical_ic": addon.get("historical_ic_v4") or addon.get("historical_ic_v3")}


def block(root: Path | None, ticker: str, now=None) -> dict:
    import datetime as dt
    sym = ticker[:-3] if ticker.endswith(".NS") else ticker
    d = latest(root) if root else None
    if d is None:
        return {"schema": SCHEMA, "state": "UNAVAILABLE", "reason": "no research snapshot on this machine"}
    try:
        man = json.loads((d / "manifest.json").read_text())
        cutoff = man.get("cutoff_session")
        df = pd.read_csv(io.BytesIO(gzip.decompress((d / f"snapshot_{cutoff}.csv.gz").read_bytes())))
        if "symbol" not in df.columns:
            raise ValueError("no symbol column")
    except Exception:          # noqa: BLE001 - a corrupt snapshot is an explicit UNAVAILABLE, never a failure of the stock page
        return {"schema": SCHEMA, "state": "UNAVAILABLE", "reason": "the research snapshot is unreadable"}
    row = df[df["symbol"] == sym]
    if row.empty:
        return {"schema": SCHEMA, "state": "UNAVAILABLE", "reason": f"not in the research snapshot of {cutoff} (outside its liquid roster)", "cutoff_session": cutoff}
    r = row.iloc[0]
    status = str(r.get("rank_status", "RANKED")) if "rank_status" in df.columns else "UNCLASSIFIED"
    out = {"schema": SCHEMA, "state": "AVAILABLE", "status": "EXPLORATORY_RESEARCH",
           "label": "Exploratory research snapshot: not validated, not a registered forecast, not the default ranking, not advice.",
           "snapshot": d.name, "cutoff_session": cutoff, "created_utc": man.get("created_utc"), "entry_session": str(r.get("entry_session")), "exit_session": str(r.get("exit_session")),
           "support_class": str(r.get("support_class", "UNKNOWN")), "rank_status": status, "rank_pct": None, "withheld_reason": WITHHELD.get(status),
           "point_h20_pct": _num(r.get("point_h20_pct")), "point_note": "the same unconditional matured median for every stock: no model beats it on the historical benchmark",
           "p_positive_unconditional": _num(r.get("p_positive_unconditional")), "p_note": "unconditional base rate; no stock-specific probability has shown skill",
           "freshness": man.get("inputs_freshness"), "disagreement_C_vs_STACK": None}
    if status == "RANKED":
        out["rank_pct"] = _num(r.get("consensus_pct_served"))
        out["disagreement_C_vs_STACK"] = _num(r.get("disagreement_C_vs_STACK"))
        out["rank_note"] = ("percentile among the ranked stocks of the snapshot (100 = most favoured by the two research models). Historically a weak signal: rank "
                            "correlation with later returns about 0.04-0.06 on comparable stocks, lower among the most liquid, and not distinguishable from simple 12-1 momentum")
    iv5, iv95 = _num(r.get("q_iv_05")), _num(r.get("q_iv_95"))
    ew5, ew95 = _num(r.get("q_ew_05")), _num(r.get("q_ew_95"))
    if iv5 is not None and iv95 is not None:
        out["range_pct"] = {"q05": 100 * math.expm1(iv5), "q95": 100 * math.expm1(iv95), "basis": "option-implied volatility (RANGE_IV_v1 method)"}
    elif ew5 is not None and ew95 is not None:
        out["range_pct"] = {"q05": 100 * math.expm1(ew5), "q95": 100 * math.expm1(ew95), "basis": "recent exchange-price volatility (RANGE_IV_v1 EWMA method)"}
    out["range_note"] = "90% range of the return over the stated window; calibrated on history only (its prospective study has no counted week yet)"
    out["corrected_candidate"] = _corrected(d, sym, status)
    try:
        created = dt.datetime.fromisoformat(str(man.get("created_utc")))
        age = ((now or dt.datetime.now(dt.timezone.utc)) - created).total_seconds() / 86400
        out["age_days"] = round(age, 1)
        out["stale"] = age > STALE_AFTER_DAYS
    except (TypeError, ValueError):
        out["stale"] = True
    return out
