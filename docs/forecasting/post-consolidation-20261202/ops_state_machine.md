# Weekly refresh-to-issuance state machine (from 2 Dec 2026)

**One job:** LaunchAgent `com.trendradar.weekly-refresh` runs `caffeinate -i …/scheduled_refresh.py`. It fires Fri 18:30, Sat 10:00, and at load or login.

**One rule:** every run decides in IST from the exchange calendar, and **each study's state is read from its own journal** (`weekly_state.py`). The state is never taken from a receipt.

## States per weekly origin O

| Component | Decided by | States | Window (unchanged contracts) |
|---|---|---|---|
| Refresh | `scheduled_refresh.decide` and the attempt loop | RUN, SKIP, MISSED; each attempt RECORDED, FAILED, NOT_RECORDED or TIMEOUT; terminal RETRIES_EXHAUSTED, DEADLINE, NOT_RETRYABLE or RECORDED_ELSEWHERE | Start from O 16:00 until open(O) − 45 min − 150 min (Mon 06:00; 120 min and 06:30 before 8 Dec 2026) |
| Prices / history inputs | `refresh_scan` + `scan_recovery`, `history_generation` | COMPLETE, PARTIAL, PROVIDER_NOT_FINAL, PROVIDER_DEGRADED or PROVIDER_RATE_LIMITED; generation PUBLISHED or KEPT_PREVIOUS | Inside a refresh attempt |
| DIST_RISK_v1 | `shadow/distribution-forecasts.ndjson` | PROSPECTIVE, WRITTEN_NOT_PROSPECTIVE, PENDING, MISSED | Written before open − 45 min (08:30) |
| RANGE_IV_v1 | `range-iv-shadow/predictions.ndjson` | PROSPECTIVE, WRITTEN_NOT_PROSPECTIVE, PENDING, MISSED | Before the next open (09:15) |
| STACK_FWD_v1 / v2 | `stack-fwd[-v2]/predictions.ndjson` ISSUE_COMPLETE | PROSPECTIVE, WRITTEN_NOT_PROSPECTIVE, PARTIAL, PENDING, MISSED, PARTIAL_MISSED | Before the next open |
| REV_FWD_v1 | `rev-fwd/predictions.ndjson` ISSUE_COMPLETE | as STACK | Snapshot and issue before the next open |
| Emit chain | `weekly_emits.py run --wait` | COMPLETE, INCOMPLETE_REFUSED(_NOT_RETRYABLE), INCOMPLETE_NOT_PROSPECTIVE, INCOMPLETE_DEADLINE, INCOMPLETE_ROUNDS_EXHAUSTED, ERROR, REFUSED_REFRESH_RUNNING, REFUSED_CONCURRENT | Rounds start before open − 40 min |

## Transitions

1. **Friday run:**
   - The job takes the refresh lock.
   - It runs the bounded attempt loop: at most 5 attempts per origin, counted from ATTEMPT_STARTED, at delays of 30 min, 2 h, 6 h and 12 h. Each attempt is capped at the run budget plus 30 min and runs in its own process group.
   - It releases the lock and runs `emit_stage`: if any emit study is PENDING and its window is open, it starts the emit chain once (its own process group, timeout = window + 60 min).
   - It appends a `WEEKLY_STATE` line with the journal-derived state before and after.
2. **Saturday 10:00, a login, or a Monday wake before 08:35:**
   - If DIST is already recorded, the run is SKIP + `emit_stage`, which runs only the pending emits.
   - If DIST is not recorded and attempts remain, it resumes the bounded loop.
   - If the lock is held (a Friday job still waiting to retry), it is SKIP.
   - If DIST's own window has closed (MISSED, e.g. a 06:00–08:35 Monday wake), the emit stage still runs for the studies whose windows are open.
   - The refresh's journal step always passes the DIST deadline (open − 45 min) when none is set, so a manual refresh gets it too; a malformed deadline refuses to issue.
3. **Missed origins:** the first run after an origin's window has closed writes `ORIGIN_MISSED` (DIST); emit studies read as MISSED in `WEEKLY_STATE`.
4. **Duplicates:** these are impossible at three levels:
   - each emit tool refuses an origin it already issued;
   - the scheduler stops if the origin appears in the journal while it waits (RECORDED_ELSEWHERE);
   - every lock is non-blocking and exclusive.

## What is guaranteed, and what is not

**Guaranteed:**
- No record is graded prospective after its window: each tool grades itself against its own deadline.
- No refresh descendant survives cancellation.
- No partial scan publishes: the 95% guard is unchanged, and stale names count against it.
- No provisional bar is admitted to the history store.

**Not guaranteed:**
- That the Mac is awake. launchd runs a missed slot at the next wake but never wakes the machine (`pmset` scheduling needs administrator rights).
- That a slot missed while powered off is replayed. RunAtLoad covers the next login.

**Manual fallback:** `backend/.venv312/bin/python tools/personal/weekly_emits.py run --wait`, and `weekly_state.py O` for the state.
