#!/usr/bin/env python3
"""REQUAL_PRICE_20261209, RUN 2 (correction of the reconstructed input; release directive of 9 Dec 2026, Part VI s18).

Run 1 (protocol a22cd15f…, results requal-20261209/results.json: NOT_DISTINGUISHABLE) used a reconstructed panel B that market-data reviewer M showed
to be defective (ISO ex-dates parsed day-first; the 2025-02-01 special session dropped; duplicated / unconfirmed Bc records applied; split legs of
combined wordings lost; another company's event applied through a reused symbol; attribution by the latest ticker only). Run 2 changes ONLY the input:
B is rebuilt by the corrected price_reference_20261209.py (unit tests in backend/tests/test_release_20261209.py; real-data checks
price-reference/checks.json: all 10 named cases pass), and A and B are rebuilt by the unchanged reconstruction_impact_20261209.py.
Design, models, rows, labels, origins, refit schedule, metrics and the DECISION RULE are exactly run 1's (this file reuses requal_20261209's code):
  B_IMPROVES if both STACK and C B-A lower bounds > 0; B_WORSENS if both upper bounds < 0; else NOT_DISTINGUISHABLE.
Run 1's protocol, predictions and results stay on file, superseded, never deleted. This protocol is recorded before any run-2 fit.

    requal_20261209_r2.py protocol | fit | score"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/personal"))
import requal_20261209 as R1  # noqa: E402

RUN1 = R1.OUT
R1.OUT = R1.REL / "requal-20261209-r2"
R1.CODE = R1.CODE + ("requal_20261209_r2.py", "price_reference_checks_20261209.py")


def protocol() -> dict:
    p = R1.OUT / "protocol.json"
    if p.exists():
        raise SystemExit("run-2 protocol exists; never rewritten")
    R1.OUT.mkdir(parents=True, exist_ok=True)
    run1 = json.loads((RUN1 / "protocol.json").read_text())
    checks = json.loads((R1.REL / "price-reference" / "checks.json").read_text())
    assert checks["all_ok"], "the corrected reconstruction does not pass its named-case checks"
    body = {"study": "REQUAL_PRICE_20261209", "run": 2, "recorded_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "design": __doc__,
            "supersedes": {"run": 1, "protocol_sha256": run1["sha256"], "results_sha256": R1.sha((RUN1 / "results.json").read_bytes()),
                           "reason": "defective reconstructed input B (market-data review M, findings 1-6); decision rule unchanged"},
            "state_at_recording": "no model has been fitted on the corrected B; run-1 results are known (NOT_DISTINGUISHABLE) and are not used",
            "inputs_sha256": R1._inputs() | {"price-reference/checks.json": R1.sha((R1.REL / "price-reference" / "checks.json").read_bytes()),
                                             "price-reference/panel_B.npz": R1.sha((R1.REL / "price-reference" / "panel_B.npz").read_bytes())},
            "code_sha256": {m: R1.sha((ROOT / "tools/personal" / m).read_bytes()) for m in R1.CODE}, "seed": R1.SEED}
    body["sha256"] = R1.canon(body)
    p.write_text(json.dumps(body, indent=1))
    return {"sha256": body["sha256"], "recorded_utc": body["recorded_utc"]}


def _verify() -> dict:
    a = json.loads((R1.OUT / "protocol.json").read_text())
    assert R1.canon({k: v for k, v in a.items() if k != "sha256"}) == a["sha256"], "protocol edited"
    for k, h in a["inputs_sha256"].items():
        assert R1.sha(((R1.IMP / k) if k.startswith("work_") or k == "impact.json" else (R1.REL / k)).read_bytes()) == h, f"input changed: {k}"
    for m, h in a["code_sha256"].items():
        assert R1.sha((ROOT / "tools/personal" / m).read_bytes()) == h, f"code changed: {m}"
    return a


R1._verify = _verify

if __name__ == "__main__":
    print(json.dumps({"protocol": protocol, "fit": R1.fit, "score": R1.score}[sys.argv[1]](), indent=1, default=float)[:8000])
