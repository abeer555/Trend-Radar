#!/usr/bin/env python3
"""Compare two research snapshots (directive Part VIII s21): attribute ranking changes to population, support, model version and new information.
Outcome-free: reads only the two snapshot folders' manifests and per-origin CSVs.

    snapshot_compare_20261208.py <old-snapshot-dir> <new-snapshot-dir>    -> <new>/compare_vs_<old-name>.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd


def load(d: Path) -> tuple[dict, pd.DataFrame]:
    man = json.loads((d / "manifest.json").read_text())
    return man, pd.read_csv(d / f"snapshot_{man['cutoff_session']}.csv.gz")


def main() -> int:
    old, new = Path(sys.argv[1]), Path(sys.argv[2])
    mo, fo = load(old)
    mn, fn = load(new)
    j = fo.merge(fn, on="symbol", suffixes=("_old", "_new"))
    out = {"old": old.name, "new": new.name, "cutoff_old": mo["cutoff_session"], "cutoff_new": mn["cutoff_session"],
           "population": {"old": int(len(fo)), "new": int(len(fn)), "common": int(len(j)), "entered": sorted(set(fn.symbol) - set(fo.symbol)), "left": sorted(set(fo.symbol) - set(fn.symbol))},
           "support_changes": int((j.support_class_old != j.support_class_new).sum()),
           "models_same": {k: mo["models"].get(k, {}).get("sha256") == mn["models"].get(k, {}).get("sha256") for k in ("STACK_frozen", "STACK_refit", "C_refit")},
           "matured_labels_same": mo["matured_labels"].get("rows") == mn["matured_labels"].get("rows"),
           "features_sha_same": mo["inputs"].get("features_sha256") == mn["inputs"].get("features_sha256"),
           "breadth": {"old": (mo.get("input_gate", {}).get("STACK_frozen", {}).get("info", {}).get("asof_breadth") or {}).get("live"),
                       "new": (mn.get("input_gate", {}).get("STACK_frozen", {}).get("info", {}).get("asof_breadth") or {}).get("live")}}
    ranked = j[(j.rank_status_old == "RANKED") & (j.rank_status_new == "RANKED")]
    out["rank_agreement_common_ranked"] = {c: round(float(ranked[f"{c}_old"].corr(ranked[f"{c}_new"], method="spearman")), 4)
                                           for c in ("consensus_pct_served", "STACK_frozen", "STACK_refit", "C_refit", "mom12_1") if f"{c}_old" in ranked}
    top = lambda f: set(f.dropna(subset=["consensus_pct_served"]).nlargest(20, "consensus_pct_served").symbol)   # noqa: E731
    out["top20_overlap_consensus"] = len(top(fo) & top(fn))
    out["attribution"] = ("models and matured labels are identical, so every change comes from new market information at the later cutoff (prices, "
                          "delivery, announcements, filings, context incl. breadth) plus the population and support changes listed"
                          if all(out["models_same"].values()) and out["matured_labels_same"] else
                          "model versions or the matured label set differ: changes mix new information with refitting (see models_same)")
    (new / f"compare_vs_{old.name}.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
