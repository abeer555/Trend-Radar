# Natural operational acceptance, release of 9 Dec 2026

Directive: "TRENDRADAR — NATURAL OPERATIONAL ACCEPTANCE, EVIDENCE DURABILITY AND SUSTAINED MAINTENANCE DIRECTIVE" (owner).

**Execution stage: BEFORE the natural operation.** The machine clock read Thu 10 Dec 2026, 00:33 IST. The natural run is Fri 11 Dec, 18:30 IST, and has not occurred.

Under the directive's §3, this pass verified readiness read-only:
- No issue, refresh, backup, test run or code change was made.
- **Natural acceptance is PENDING.** This receipt is completed after the run.

`RES` = `~/Library/Application Support/TrendRadar/private-data/research`.

## 1. Pre-run readiness (verified 10 Dec, 00:33–00:40 IST)

| Check | Result |
|---|---|
| Git | `wip/state-20261126` at `ebb9627`. Only the build artefacts `frontend/next-env.d.ts` and `tsconfig.tsbuildinfo` are modified. Nothing pushed. |
| LaunchAgent `com.trendradar.weekly-refresh` | Loaded, not running. Last exit 0; one run, the 9 Dec 18:50 RunAtLoad SKIP. Plist: Fri 18:30, Sat 10:00, RunAtLoad. |
| Scheduler decision (pure `scheduled_refresh.decide`, stored calendar) | Fri 11 Dec 18:30: **RUN** for session 2026-12-11. Sat 12 Dec 10:00: RUN, if still pending. Latest start Mon 14 Dec 06:00; deadline Mon 08:30. That deadline is DIST's 45-minute margin before the 09:15 entry. |
| Study states for origin 2026-12-11 (`weekly_state.state`) | DIST_RISK_v1, RANGE_IV_v1, STACK_FWD_v1, REV_FWD_v1, STACK_FWD_v2: all **PENDING** |
| Pins | All pass (`None` = no refusal): `stack_live_inputs.code_check` for v1 amendment 2 and v2 amendment 1; `stack_population.check` for v1 amendment 3 and v2 amendment 2; `rev_coverage.check` for REV amendment 1 (`17a0bf32`), whose emit-file pin matches. The RANGE scorer section is `5d0095f1`, matching scorer amendment 3. |
| Analysis note S1 | `ab2be94b…` verifies. The pinned code `4fc4848c` equals the file, and all six recorded dependency hashes equal the files. |
| Comparator capture | `weekly_emits` hook runs `stack_fwd_secondary.py capture`, pre- and post-chain, 600 s cap. S1 status: 0 counted origins, 0 sidecars, 0 incidents (none expected before Friday). |
| Announcement view | CURRENT |
| Sources | History generation `2026-12-09__20261209T134225Z-a2ue57tc`; exchange files to 2026-12-09. Friday's refresh fetches 10–11 Dec, as designed. |
| Locks and processes | No lock held, and no refresh, emit, history, scan or study process running |
| Resources | 116 GiB free on the data volume |
| Calendar | Stored master is 2026-only. The last probes, at 19:14 and 22:51 IST on 9 Dec, found no 2027 publication. The next open, Mon 14 Dec, is covered. Every exit in 2027 stays WAIT_CALENDAR. |
| STOP receipt | `realize-20261209/gate.json` (`cdd1ad4e…`) unchanged |

**Readiness: ESTABLISHED.** The natural run needs no intervention.

## 2. Evidence-durability finding (read-only audit; implementation after acceptance)

**What a STACK_FWD issue retains** (v1 and v2):
- the content-addressed model, `stack-fwd*/models/<sha>.pkl`;
- the FORECAST records: issued scores, and momentum for v1;
- the `ISSUE_COMPLETE` inputs: hashes of the live features and design, the exchange file, the sector-table copy and the announcement-view provenance;
- the gate receipt, which holds **hashes and summary information only**;
- the S1 sidecar for v1: momentum and `log_traded_value` only.

**The gap.** The issue's live feature rows exist only in `stack-fwd*/work/`, which the next weekly emit overwrites. Their inputs (history generation, announcement view) are later revised or retired.
- After the 18 Dec emit, Friday's predictions could be reproduced only by rebuilding retired inputs. That is the limitation that blocked an exact 20 Nov reconstruction (`PROSPECTIVE_20261209.md` §4).
- The minimum artifact for exact reproduction without refitting is small: the live rows of `features.npz`, their row identities (`origin`, `i`, `a`), and the feature names and families, about 240 × 53 values per issue.
- It contains no outcome, and `A1.design` and the retained model are deterministic.

**Obligation (time-bound):** after Friday's natural acceptance, and **before Fri 18 Dec 18:30 IST** when the next emit overwrites the workspace:
1. Preserve these rows for the 11 Dec v1 and v2 issues, bound to each issue's recorded `live_feature_sha256`.
2. Demonstrate exact reproduction of the issued scores.
3. Add the same preservation to the post-chain step.

This must happen outside the pinned scientific files and outside `stack_fwd_secondary.py`, whose hash S1 pins.

## 3. Pending until the natural run (directive §§4–16)

| Deliverable | State |
|---|---|
| Natural refresh and issuance timeline; five-study acceptance | PENDING (Fri 11 Dec 18:30 IST) |
| First real S1 comparator binding | PENDING. Check `RES/stack-fwd-secondary/capture-log.ndjson` and `incidents.ndjson`. |
| Temporal non-interference on real timings | PENDING. Existing deterministic tests cover the synthetic cases (`backend/tests/test_stack_fwd_secondary.py`). |
| Forecast reconstruction | PENDING, and time-bound (§2) |
| Saturday recovery | PENDING (Sat 12 Dec 10:00; a SKIP / NOTHING_PENDING is a valid result) |
| Separation of exploratory interim IC from `shadow_run.py status` and serving | PENDING. The directive authorises it only after natural acceptance. |
| Calendar re-probe; RANGE pilot exit 22 Dec (2026 calendar) | PENDING, checked at acceptance |
| Backup of new natural-issue artefacts | PENDING. The latest backup is `20261209T175433Z` (22/22 restore). OFF_DEVICE_BACKUP_BLOCKED (no destination). |
| Publication-readiness receipt for the unpushed commits | PENDING. Not pushed; no push authorised. |

**Acceptance state now: READINESS ESTABLISHED — NATURAL ACCEPTANCE PENDING.**

**Re-run after the chain reports COMPLETE**, or after its retry window ends. Never after Fri 16:00 IST while it is running. Reproduce the readiness checks with:

```
backend/.venv312/bin/python tools/personal/lifecycle_view.py
backend/.venv312/bin/python tools/personal/stack_fwd_secondary.py status
backend/.venv312/bin/python tools/personal/stack_fwd.py status   # and stack_fwd_v2.py, rev_fwd.py, range_iv_shadow.py status (counts only)
tail -3 "$RES/scheduled-refresh-log.ndjson" "$RES/weekly-emits-log.ndjson"
```
