#!/usr/bin/env python3
"""Find exchange sessions that are NOT held as bhavcopy files (parity follow-up, 8 Dec 2026): between consecutive held files, if most securities'
PREVCLOSE differs from the earlier file's CLOSE, a session took place in between (e.g. the Sunday 2026-11-08 Muhurat). The archive panel's PREVCLOSE
chain drops such a session's return (CLOCKFIX_R1 class). Output: breadth-incident-20261208/unheld_sessions.json"""
from __future__ import annotations
import glob, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parity_matrix_20261208 import read_bhav   # noqa: E402
R = Path(os.path.expanduser("~/Library/Application Support/TrendRadar/private-data/research"))
files = sorted(glob.glob(str(R / "nse-bhavcopy" / "2*.zip")))
out, prev = [], None
for f in files:
    try:
        cur = read_bhav(Path(f)).set_index("ISIN")
    except Exception:   # noqa: BLE001
        prev = None
        continue
    if prev is not None:
        j = prev[1].join(cur, rsuffix="_n", how="inner")
        r = (j["PREVCLOSE_n"] / j["CLOSE"] - 1).abs()
        share = float((r > 1e-6).mean()) if len(j) else 0.0
        if share > 0.5:
            out.append({"after_file": prev[0], "before_file": os.path.basename(f)[:10], "share_prevclose_differs": round(share, 3), "median_gap": float(r.median())})
    prev = (os.path.basename(f)[:10], cur)
(R / "breadth-incident-20261208" / "unheld_sessions.json").write_text(json.dumps({"files_scanned": len(files), "unheld_session_gaps": out}, indent=1))
print(len(out), out[-12:])
