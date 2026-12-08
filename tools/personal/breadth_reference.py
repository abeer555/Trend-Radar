#!/usr/bin/env python3
"""Independent reference implementation of the as-of liquid-250 peer breadth (TR_LIQUID250_ISSUANCE_V1 rule, liquid250_benchmark_20261125.stage_freeze).

Written from the registered definition only; it deliberately does NOT import app.forecast.pitroster or app.forecast.panelfeat, so that the production
path (pitroster.roster_at + pitroster.peer_breadth over panelfeat mom63) can be checked against it (breadth incident, 8 Dec 2026).

Definition (issuance.json "rule"):
  roster(s)   identities ranked by the median traded value over the 60 sessions BEFORE s (sessions s-60 .. s-1; at least 40 of them present), descending,
              ties kept in identity order; members = rank < 250 AND at least 120 sessions with a traded value at sessions <= s
  mom63(a,s)  close(a, s) / close(a, s - 63) - 1 on the exchange-archive panel close (both finite, else unknown)
  breadth(s)  share of members with mom63 > 0, over members whose mom63 is finite; UNKNOWN (None) when no member has a finite mom63

Missing is never zero: an empty or unsupported roster returns None, and a caller that needs a value must fail closed."""
from __future__ import annotations

import math

import numpy as np

TOP, MIN_OBS, TRAIL, MIN_PRESENT = 250, 120, 60, 40


def _median_before(v_row: np.ndarray, s: int) -> float:
    w = v_row[max(0, s - TRAIL): s]
    w = w[np.isfinite(w)]
    if len(w) < MIN_PRESENT:
        return math.nan
    return float(np.median(w))


def roster(value: np.ndarray, s: int, top: int = TOP, min_obs: int = MIN_OBS) -> list[int]:
    """members at session s from columns <= s only."""
    n = value.shape[0]
    med = np.array([_median_before(value[a], s) for a in range(n)])
    obs = np.isfinite(value[:, : s + 1]).sum(axis=1)
    cands = [a for a in range(n) if math.isfinite(med[a])]
    cands.sort(key=lambda a: (-med[a], a))                   # descending value, identity order on ties
    rank = {a: r for r, a in enumerate(cands)}
    return [a for a in cands if rank[a] < top and obs[a] >= min_obs]


def mom63(close_id: np.ndarray, s: int) -> np.ndarray:
    """identity-indexed 63-session simple momentum at s (NaN where either close is missing or s < 63)."""
    if s < 63:
        return np.full(close_id.shape[0], np.nan)
    with np.errstate(all="ignore"):
        return close_id[:, s] / close_id[:, s - 63] - 1.0


def breadth(value: np.ndarray, close_id: np.ndarray, s: int, top: int = TOP, min_obs: int = MIN_OBS) -> dict:
    mem = roster(value, s, top, min_obs)
    m = mom63(close_id, s)[mem] if mem else np.array([])
    fin = m[np.isfinite(m)]
    val = float((fin > 0).mean()) if len(fin) else None
    return {"value": val, "members": len(mem), "finite_momentum": int(len(fin)), "positive": int((fin > 0).sum()), "status": "OK" if val is not None else "UNKNOWN_NO_SUPPORT"}


def identity_close(bp_close: np.ndarray, row_of: np.ndarray) -> np.ndarray:
    """map the archive panel's row-indexed closes onto identities (row_of[a] = panel row of identity a, -1 when the identity has no panel row)."""
    out = np.full((len(row_of), bp_close.shape[1]), np.nan)
    ok = row_of >= 0
    out[ok] = bp_close[row_of[ok]]
    return out
