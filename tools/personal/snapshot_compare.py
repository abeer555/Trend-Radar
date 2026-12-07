#!/usr/bin/env python3
"""Compare two research snapshots of the same or different cutoffs, joined by symbol within each snapshot's cutoff (one-to-one checked; a symbol is a valid key
INSIDE one session, not a historical identity), and attribute the differences:
  population         names entering / leaving the roster
  model refit        STACK_refit / C_refit artifact or prediction-fingerprint changed
  input vintage      earnings / announcements / history-generation hashes changed at an identical cutoff (the frozen model then isolates it: its outputs
                     change only through inputs)
  new market info    the cutoff changed (the frozen model's change between cutoffs)
  support policy     names whose rank is now WITHHELD (or no longer)

    snapshot_compare.py OLD_DIR NEW_DIR"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd


def load(d: Path):
    man = json.loads((d / "manifest.json").read_text())
    df = pd.read_csv(d / f"snapshot_{man['cutoff_session']}.csv.gz")
    assert not df.symbol.duplicated().any(), f"{d.name}: symbol not unique within the snapshot"
    return man, df.set_index("symbol")


def compare(old: Path, new: Path) -> dict:
    mo, a = load(old)
    mn, b = load(new)
    common = a.index.intersection(b.index)
    res = {"old": old.name, "new": new.name, "old_cutoff": mo["cutoff_session"], "new_cutoff": mn["cutoff_session"], "same_cutoff": mo["cutoff_session"] == mn["cutoff_session"],
           "population": {"old": int(len(a)), "new": int(len(b)), "common": int(len(common)), "entered": sorted(set(b.index) - set(a.index)), "left": sorted(set(a.index) - set(b.index))}}
    for col in ("STACK_frozen", "STACK_refit", "C_refit", "mom12_1"):
        if col in a and col in b:
            x, y = a.loc[common, col], b.loc[common, col]
            res[f"spearman_{col}"] = float(x.corr(y, method="spearman"))
            res[f"top20_overlap_{col}"] = len(set(x.nlargest(20).index) & set(y.nlargest(20).index))
    res["model_artifacts"] = {k: {"old": (mo.get("models") or {}).get(k, {}).get("sha256", "")[:16], "new": (mn.get("models") or {}).get(k, {}).get("sha256", "")[:16]} for k in ("STACK_frozen", "STACK_refit", "C_refit")}
    fi, fn = mo.get("inputs") or {}, mn.get("inputs") or {}
    res["input_hashes_changed"] = sorted(k for k in set(fi) | set(fn) if isinstance(fi.get(k), str) and fi.get(k) != fn.get(k))
    res["history_generation"] = {"old": (mo.get("inputs_freshness") or {}).get("history_generation", "NOT RECORDED (pre-generation snapshot)"),
                                 "new": (mn.get("inputs_freshness") or {}).get("history_generation")}
    if "rank_status" in b:
        res["support_policy"] = {"new_withheld": sorted(b.index[b.rank_status != "RANKED"]), "classes": b.support_class.value_counts().to_dict()}
        if "consensus_pct_served" in b:
            served = b.loc[common].dropna(subset=["consensus_pct_served"])
            res["served_vs_old_consensus_spearman"] = float(served.consensus_pct_served.corr(a.loc[served.index, "consensus_pct"], method="spearman"))
            res["old_bottom30_now_withheld"] = sorted(set(a.nsmallest(30, "consensus_pct").index) & set(res["support_policy"]["new_withheld"]))
    attrib = []
    if res["same_cutoff"]:
        attrib.append("no new market information (same cutoff)")
        attrib.append("frozen-model change = input vintage only" if res.get("spearman_STACK_frozen", 1) < 0.999999 else "frozen model unchanged: inputs at the cutoff are identical")
    else:
        attrib.append("cutoff changed: the frozen model's change carries new market information (plus any input-vintage change)")
    res["attribution"] = attrib
    return res


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2])), indent=1, default=str))
