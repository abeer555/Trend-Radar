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
            "WITHHELD_UNVERIFIED_INSTRUMENT": "Not ranked: the security's identity as a company share could not be verified from the exchange file."}
STALE_AFTER_DAYS = 8


def latest(root: Path) -> Path | None:
    try:
        cands = sorted((d for d in Path(root).iterdir() if d.is_dir() and not d.name.startswith("_") and (d / "manifest.json").exists()), key=lambda d: d.name)
    except OSError:
        return None
    return cands[-1] if cands else None


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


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
    try:
        created = dt.datetime.fromisoformat(str(man.get("created_utc")))
        age = ((now or dt.datetime.now(dt.timezone.utc)) - created).total_seconds() / 86400
        out["age_days"] = round(age, 1)
        out["stale"] = age > STALE_AFTER_DAYS
    except (TypeError, ValueError):
        out["stale"] = True
    return out
