#!/bin/zsh
# Corrected-information chain (directive Part V s14C -> Part VII s18), started after the earnings acquisition and the evening sync have ended.
# Order is the protocol: parse + coverage (outcome-blind) -> install records via A1R's hook -> A1R3 build (tag r3; frozen r2 inputs untouched)
# -> amendment 2 recorded -> V5 fit -> V5 score. Any failure stops the chain. Log: research/a1r-attribution-20261208/v5-chain.log
set -e
cd "$(dirname "$0")/../.."
PY=backend/.venv312/bin/python
R="$HOME/Library/Application Support/TrendRadar/private-data/research"
LOG="$R/a1r-attribution-20261208/v5-chain.log"
while pgrep -f "earnings_rehab_20261208.py fetch" >/dev/null || pgrep -f "latest_snapshot_20261208.py" >/dev/null; do sleep 60; done
{
  echo "start $(date)"
  $PY tools/personal/earnings_rehab_20261208.py evaluate --all | tail -30
  cp "$R/earnings-rehab-20261208/records-rehab.json.gz" "$R/a1r-20261208/earnings-departed-records.json.gz"
  $PY tools/personal/a1r_features.py --tag r3 | tail -20
  $PY tools/personal/a1r_attribution_v5.py amend
  $PY tools/personal/a1r_attribution_v5.py fit
  $PY tools/personal/a1r_attribution_v5.py score
  echo "end $(date)"
} >> "$LOG" 2>&1
