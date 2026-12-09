# Prospective evidence and integrity closure, 9 December 2026

Directive: "TRENDRADAR — PROSPECTIVE EVIDENCE, FINAL INTEGRITY CLOSURE AND SUSTAINED FORECASTING DIRECTIVE" (owner, Wed 9 Dec 2026, night). It continues `docs/forecasting/realize-20261209/REALIZE_20261209.md`.

**No predictive experiment was run.** The STOP decision of the realisation directive stands.
- No registered method, primary endpoint, threshold, journal record, pinned file or registered model changed.
- No prospective outcome exists or was read. The 2026-11-02 reserve was not read.
- No new study was registered, and nothing was pushed.

`RES` = `~/Library/Application Support/TrendRadar/private-data/research`.

## Short answers (§24 of the directive)

| Requirement | State |
|---|---|
| Prospective secondary analysis | **Recorded.** `docs/forecasting/preregistration-stack-fwd-v1-analysis-note-1.json`, sha `ab2be94b…`, 2026-12-09 17:20:46Z (22:50 IST). It is hash-linked to STACK_FWD_v1 amendment 3 (`8edeab60…`) and was recorded with 0 counted origins and 0 outcomes, before the first eligible issue (Fri 11 Dec). Analysis S1 is a gatekept secondary, tested only if the registered primary claims; otherwise it is descriptive (§1). |
| Issue-time comparators preserved | **Yes, from the next issue on.** Comparators are captured from the issue's own workspace and accepted only when it hashes to the issue's recorded input-gate `live_feature_sha256`. `weekly_emits` runs the capture before and after the chain, never changing the chain (§2). First real use: Fri 11 Dec. |
| Original primary study unchanged | **Yes.** `stack_fwd.py` and every pinned file equal HEAD (all amendment pins verified by review O). Nothing was written to the study journal. |
| No protected outcome accessed | **Yes.** No tool here opens an outcome file before its boundary. The evaluator is sealed by date, count, exchange-calendar maturity and scoring completeness, all tested (§3). |
| 20 Nov replay discrepancy | **Expected difference between original and corrected semantics, plus a bounded residual attributed by elimination** (§4). |
| Scheduler anomaly | **Attributed.** It was the LaunchAgent's owner-authorised `RunAtLoad` after a reboot at 18:49:59; no unsafe write path exists (§5). |
| Five lifecycles protected; calendar fail-closed | **Yes** (§6). The 2027 holiday master was still unpublished at 22:51 IST. Every first-week exit falls in 2027 and stays WAIT_CALENDAR. |
| Current forecasting outputs | **Available** at the latest completed session, 9 Dec (§7). |
| STOP intact; reopening policy | **Yes** (§9). |

## 1. Prospective analysis note S1 (deliverable 1)

**Hypothesis.** Does the issued STACK_FWD_v1 score have a positive partial rank association with the registered H20 target, given contemporaneous 12-1 momentum and liquidity?
- H0: the date-balanced mean of the per-origin statistic is ≤ 0. H1: it is > 0 (one-sided).
- It is not a test of:
  - C or seed-bag superiority;
  - profitability or top-20 return;
  - superiority to momentum;
  - causal attribution;
  - the absence of every survivorship channel.
- It is distinct from the registration's own descriptive secondary, the IC increment over MOM12_1, which is unchanged and, per amendment 1, unpowered.

**Statistic** (`origin_statistic` in `tools/personal/stack_fwd_secondary.py`). It is the historical one exactly.
- On rows with finite score F, outcome Y, momentum M and liquidity L (at least 40 rows), each variable is replaced by its average-tie rank and standardised.
- F and Y are each residualised by OLS on [1, M, L], and the statistic is the Pearson correlation of the two residuals.
- Reviewer P confirmed it equals the inverse-correlation-matrix partial Spearman correlation.
- On the 407 exposed origins it reproduces the motivating 0.054164805 with a difference of 0.0 (`RES/stack-fwd-secondary/historical.json`, `0ca7472a…`).
- **Live liquidity:** A1's `log_traded_value` = log of the 63-session median of close × volume. It gives per-origin values *identical* to the historical within-roster traded-value percentile (maximum difference 0.0), because the statistic re-ranks.
- Only deviation: a constant control is dropped. It never occurred historically.

**Population.**
- **Evaluation set:** the first 156 distinct origins, in chronological order, counted by the primary's own rule (`stack_fwd.counts`).
  - It excludes the 20 Nov LATE issue and the 4 Dec PROSPECTIVE_DEFECTIVE_INPUT issue, as the primary does.
  - If the registered primary evaluation uses any other set, S1 is reported descriptively only.
- **Missing comparators:** an origin without a verified sidecar contributes no S1 value and is never replaced. It never affects the primary or its counting, and the set is never extended to make up for it.

**Temporal information.** M and L come only from the issued workspace (§2). They are never recomputed from later source histories.

**Inference.**
- The primary's own procedure: `conservative_stack` with lag 3, q 8, block 26, n_boot 2000 and seed 20261209, i.e. the maximum of the one-sided Newey-West, EWC, block-t and moving-block-bootstrap p-values.
- A 95% moving-block interval is reported descriptively.
- The note records the sha256 of every dependency: `inference.py`, `stack_fwd.py`, `stack_population.py`, `stack_live_inputs.py`, `model_input_gate.py` and `range_iv_shadow.py`.

**Multiplicity.** Fixed-sequence gatekeeping: S1 is tested at one-sided 0.025 only if the registered primary claims.
- The primary's 0.025 is untouched, and the family-wise error stays ≤ 0.025.
- The practical reading, whether the lower bound exceeds 0.02, is a descriptive convention and not validated.

**Evaluation boundary.** Once, with the primary, after the first 156 counted origins have matured under the exchange calendar, and not before 2029-11-26. The 156th origin falls around 30 Nov 2029 if none is missed.
- `evaluate()` refuses without opening outcomes before that point.
- It also refuses, writing nothing, unless every FORECAST row of the evaluation set has an outcome line.
- It recomputes the primary statistic only to apply the gate. The registered STACK_FWD_v1 evaluation governs the primary verdict.

**Power** (independently reproduced; `historical.json`). The 407-origin series is resampled as 26-session moving blocks to 156 origins, and the frozen test is applied: 1,000 replications, Monte Carlo SE ≤ 0.016.

| True partial IC | 0 (size) | 0.02 | 0.03 | 0.04 | 0.054 (the historical estimate) |
|---|---|---|---|---|---|
| S1 alone, actual test | 0.011 | 0.17 | 0.30 | 0.54 | 0.81 |
| Normal-approximation upper bound, α 0.025 | | 0.21 | 0.41 | 0.64 | 0.88 |

**Gatekept joint power** (primary claims, then S1 claims):

| True primary IC / true partial IC | Primary claims | Both claim |
|---|---|---|
| 0.05 / 0.054 | 0.45 | 0.44 |
| 0.05 / 0.03 | 0.48 | 0.26 |
| 0.04 / 0.04 | 0.30 | 0.29 |
| 0.03 / 0.03 | 0.18 | 0.15 |

- **For information only:** the registered primary's own test has simulated power 0.51 at a true IC of 0.05, below the registration's stated 0.61, which came from a normal approximation. Nothing in the primary is changed or re-benchmarked.
- **Caveats:**
  - The 0.054 is exposed and design-selected, with no shrinkage, so the truth is likely lower.
  - 156 origins hold about six blocks of 26.
  - The historical label differs from the prospective scorer (payoff oracle: 928 agree, 21 disagree of 1,249).
  - S1's chance of a claim can be no larger than the primary's.

**Authorization.** This directive, item 2.1. The mechanism is a hash-linked file like amendment 1: it governs analysis, not issuance, so it carries no journal note and nothing is written to the study journal.
- Its timing is evidenced by the recorded state (journal tip `2c6f4c1a…`, 483 lines, 0 counted origins, 0 outcomes), this commit and the backup.
- **Limitation:** local commits and backups are not third-party timestamps.

## 2. Comparator preservation (deliverable 2)

**Audit.**
- Each STACK_FWD_v1 `FORECAST` record already holds `a`, `ident`, `symbol`, `stack_pp` and the contemporaneous `mom12_1`.
- **Liquidity was not preserved.** The workspace `research/stack-fwd/work/` is overwritten at every emit.
- The panel calendar depends on the history generation, which the KEEP = 4 rule retires. Recomputing later would therefore not be contemporaneous.

**Sidecar** (`stack_fwd_secondary.py capture`):
- **Output:** `RES/stack-fwd-secondary/comparators/<origin>__<issue_id>.json`.
- **Contents:** study, registration and amendment identities, the note sha, the issue's `ISSUE_COMPLETE` body and line hashes, origin, cutoff, and grade. Per issuer: `a`, `ident`, `symbol`, `stack_pp`, `mom12_1` and `log_traded_value`, with validity flags. It contains no outcome.
- **Acceptance requires all of the following:**
  - the workspace's live rows hash to the issue's input-gate `live_feature_sha256`, which both emit paths gate on the same on-disk file (review I);
  - its feature names equal the registered A1 order;
  - its issuers equal the issue's FORECAST records;
  - its momentum equals theirs.
- **Writes:** atomic and exclusive. A conflicting re-capture is refused, logged in `incidents.ndjson` and never overwritten. The capture takes the study's own non-blocking lock and never opens `outcomes.ndjson`.
- **Pre-amendment-2 issues** (4 Dec) are NOT_BINDABLE and are skipped. A bindable issue whose workspace has moved on without a sidecar is an incident (ATTENTION).

**Automation** (`weekly_emits.py`; review O):
- The capture runs PRE-chain, recovering a missed capture before this week's emit overwrites the workspace, and POST-chain. Each run is logged as its own `COMPARATOR_CAPTURE` line, after the chain's line.
- It runs only on the real runner, never on the REFUSED_* paths, and is capped at 600 s.
- It never changes a step, outcome, retry or exit code.
- The capture has not yet been exercised on a real post-amendment issue. After Friday, check `capture-log.ndjson` and `incidents.ndjson` (§6).

## 3. Power and analysis qualification (deliverable 3)

- **Historical reproduction:** 0.0 difference, and the live definition is identical (§1).
- **Evaluator validation:** `backend/tests/test_stack_fwd_secondary.py`, 26 tests:
  - ties, constant score or outcome, constant and collinear controls, a score equal to a control, fewer than 40 rows, missing values, row reordering and monotone invariance;
  - an inverse-correlation-matrix cross-check, with a 7-row hand vector;
  - `aggregate` (no p-value below 30 origins);
  - the gate (`decide`);
  - capture: binding, idempotency, conflict, population and momentum mismatch, a reordered feature schema, NOT_BINDABLE, the lock, a moved workspace;
  - `counted_issues` against the real amendment chain, equal to `stack_fwd.status`;
  - the boundary by date, count, WAIT_CALENDAR and maturity;
  - `evaluate` refusing incomplete scoring, applying the gate, and running once;
  - the note refusing once outcomes exist;
  - weekly_emits non-interference, and the pre-chain order;
  - the lifecycle view withholding nested numbers;
  - the scheduler never refreshing the live calendar inside a test.
- Every test passes under a disposable scratch HOME and under the real HOME.

## 4. The 20 November replay (deliverable 4)

**The observation.** Every research snapshot since `2026-12-04__20261207T235352Z` reports `max_abs_stack_pp_diff` 8.685 for the replayed 2026-11-20 origin against the recorded LATE STACK_FWD_v1 records. Earlier snapshots reported 0.0. Tools: `tools/personal/replay_1120_20261209.py` (`run | residual | timeline`); outputs in `RES/integrity-20261209/`.

| Objective | Result |
|---|---|
| A. Original records, original code and inputs | Reproduced exactly at the time: 0.0 in the 1 Dec dry run and in snapshot `2026-12-04__20261207T223255Z` (code `f9b3827a`). Not re-run: those inputs are kept only as hashes. |
| B. Current code and inputs, original semantics (live as-of breadth NaN, as issued before amendment 2) | Max 0.047 pp, median 0.0001 pp, rank 0.9999, top-20 20/20, on all 241 names matched by symbol. |
| C. Corrected counterfactual (corrected live as-of breadth) | Max 8.685 pp, rank −0.075, top-20 1/20. Reproduces the served value exactly. |

**Cause.** `research_snapshot.py` began applying the corrected live as-of breadth to every replayed origin in commit `ab2e343` (code `e66b6b50`; `git diff 49863fa ab2e343`). The 20 Nov records were issued with breadth NaN (design 0): the 8 Dec breadth defect. The 8.685 pp is therefore the expected difference between original and corrected semantics. It is the same defect that gave the 4 Dec issues rank correlation −0.06 against as-of breadth.

**Residual (≤ 0.047 pp).** Its source is bounded by the snapshots' own 20 Nov predictions (`replay-1120-timeline.json`):
- They are bit-identical through every snapshot whose provider history, announcement index or earnings records changed.
- They move by exactly 0.0474 pp at `2026-12-08__20261208T230350Z`, where the only changes are the announcement view and the snapshot code that reads it.
- Attributed **by elimination** to the announcement-view repair (release §5a). It is not an exact reconstruction, because the 13:55Z and 23:03Z feature matrices were not kept.

**Classification:** expected difference between original and corrected semantics, plus a bounded residual from a later input-vintage repair. There is no implementation defect.
- Current registered inference is unaffected: the registered emits set live breadth under amendment 2, with the gate and a CURRENT-view check.
- The 20 Nov records are LATE and are never counted or scored.

**Reporting corrected:** new snapshots carry a `semantics` field beside the parity number. No past receipt or prediction was changed.

## 5. Scheduler provenance (deliverable 5)

**Original anomaly.** `scheduled-refresh-log.ndjson` holds a non-dry-run `RUN_DECISION` dated 2026-12-09 18:50:48 IST, decision SKIP ("Wednesday … a midweek origin is never created"), pid 999. `nse-holidays.json` was rewritten at the same moment, and only its `last_checked_utc` changed. Evidence copies, byte-identical to the live files: `RES/integrity-20261209/*.evidence-20261209T2010.*`.

**Attribution: the owner-authorised LaunchAgent at load.**
- `kern.boottime` is 18:49:59, and `last` shows the reboot and the console login at 18:49–18:50.
- The plist has `RunAtLoad: true`.
- `scheduled-refresh.out.log` holds exactly that decision. That log is written only for launchd-started runs.
- `launchctl print` shows runs = 1, last exit 0 (review O).
- `run()` calls `load_calendar(refresh=True)`, so `nse_calendar_sync.run()` refreshed `last_checked_utc` for an unchanged response.
- A low PID right after boot is normal.

**Tested mechanisms:**
- The test suites patch the log, lock and calendar.
- `load_calendar` never refreshes under pytest; this was in place before 18:50, and a new regression test now guards it.
- The full backend suite left the live log, the calendar file and the journals byte-identical.

**No unsafe write path exists**, and no scheduler change was made before Friday. Residual: the test guard relies on `PYTEST_CURRENT_TEST`, so a non-pytest harness would not be guarded (advisory).

## 6. Prospective lifecycle (deliverable 6)

`tools/personal/lifecycle_view.py` provides one operational view of the five studies. It shows counts and dates only:
- It keeps only allow-listed keys, and only integers, booleans and decimal-free text, recursively.
- `performance` and `evaluation` are replaced by a fixed SEALED text.
- It reads no outcome file and writes nothing.

| Study | Counted / required | Issued prospective origins | First exits | Evaluation not before |
|---|---|---|---|---|
| DIST_RISK_v1 | 0 matured / 26 | 2026-11-20, 2026-12-04 | 21 Dec (WAIT_MATURITY); 4 Jan 2027 (WAIT_CALENDAR) | 2027-06-14 |
| RANGE_IV_v1 | 1 / 52 | 2026-12-04 (+ midweek pilot 11-23, not counted) | pilot 22 Dec (2026 calendar: scoreable after that close; not counted); 4 Jan 2027 (WAIT_CALENDAR) | 2027-11-26 |
| STACK_FWD_v1 | 0 / 156 | 2026-12-04 (pre-amendment-2, not counted) | 4 Jan 2027 (WAIT_CALENDAR) | 2029-11-26 |
| REV_FWD_v1 | 1 / 156 | 2026-12-04 | 4 Jan 2027 (WAIT_CALENDAR) | 2029-11-30 |
| STACK_FWD_v2 | 0 / 156 | 2026-12-04 (pre-amendment-1, not counted) | 4 Jan 2027 (WAIT_CALENDAR) | 2029-11-30 |

- **This week's origin, Fri 11 Dec:** all five studies PENDING. Entry is Mon 14 Dec; the exit is about 11 Jan 2027 by the weekday rule (WAIT_CALENDAR).
- **Scoring readiness:** every scorer goes through `range_iv_shadow.score_window`, which returns WAIT_CALENDAR outside the stored calendar. Review O checked the year boundary with the 25 Dec holiday.
- **2027 calendar:** two read-only probes (19:14 and 22:51 IST) found the master still 2026-only. `scheduled_refresh` re-syncs it at every run.
- **A routine status leaks interim performance.** `shadow_run.py status`, which `weekly_emits.py status` prints, shows `matured_mean_rank_ic` for the exploratory, unregistered 19 Nov ranking journal (H5, n = 2). It is also served by `service.py`.
  - It is not one of the five studies; DIST_RISK_v1's own field reads SEALED. The lifecycle view drops it.
  - Changing `shadow_run.py` before Friday was avoided, because it issues DIST_RISK_v1. **Owner decision:** restrict or label it as exploratory after the run.
- **`sync-status.json`:** a mixed-session record until Friday's refresh rewrites it. Nothing on the issuance path reads it (review C, 9 Dec), so it was left unchanged.

## 7. Current forecasting outputs (deliverable 7)

- **Data:** synced through the latest completed session, Wed 9 Dec. No newer session exists at 22:51 IST.
- **Configurations:**
  - registered: unchanged;
  - research: served snapshot `2026-12-09__20261209T135545Z` (211 ranked), and the isolated 5-seed A-representation bag `realize-20261209/snapshot-bag/2026-12-09__20261209T140518Z` (parity 1.000);
  - economic reference: 12-1 momentum.
- **Point and probability:** unconditional only.
- **B2 and L2:** preserved as research representations; nothing was refitted.
- **Prediction support, freshness and uncertainty** are as in REALIZE §8.

## 8. Verification, reviews, preservation (deliverable 8)

**Reviews** (independent, fresh context; implementer ≠ reviewer):

| Review | Scope | Verdict | Disposition |
|---|---|---|---|
| **P** scientific protocol | endpoint, population, hypothesis, multiplicity, power, boundary, wording | PASS_WITH_RESIDUALS → delta **PASS** | Four mandatory items fixed before recording: power of the actual test; `evaluate` completeness; evaluation set and enforced gate; pinned parameters and dependencies. Advisories adopted. |
| **I** evidence integrity | capture binding, outcome sealing, replay, scheduler, lifecycle view | PASS_WITH_RESIDUALS → delta PASS_WITH_RESIDUALS | Mandatory: the replay classification wording, and deep-filtering of the lifecycle values; both fixed. Advisories adopted: escalation, log order, lock, robustness, the store-independent test, literal SEALED text. |
| **O** operational reliability | Friday readiness, weekly_emits semantics, recovery, calendar, test isolation | PASS_WITH_RESIDUALS (no mandatory item) → delta **PASS** | **Friday readiness confirmed:** `decide()` returns RUN at Fri 18:30 and Sat 10:00, all five studies are PENDING, every amendment pin check passes, and the announcement view is CURRENT. Advisories adopted: the pre-chain capture retry and the refresh guard. Residuals disclosed: (1) an *injected* test capture that raises would abort `run()`; the production capture catches every exception; (2) the first real binding is Friday (§2). |

**Verification:**
- **Backend: 4,623 / 4,623.** Command: `tools/verify_backend_suite.py --output <session scratchpad>/verify-backend-prospective --workers 3`, run outside the repo.
  - Every collected test executed, with 0 failures, errors or skips; all 3 groups exited 0; source unchanged.
  - The count rises from 4,597 by the 26 tests of `backend/tests/test_stack_fwd_secondary.py`.
- **Test isolation, shown on the live store:** `scheduled-refresh-log.ndjson`, `weekly-emits-log.ndjson`, `nse-holidays.json` and `stack-fwd/predictions.ndjson` are byte-identical before and after the full suite.
- **Frontend:** not re-run; 33 / 33 at the release, and no frontend source changed.
- **Changed shared code:**
  - `tools/personal/weekly_emits.py`: the capture hook, logged after the chain line;
  - `tools/personal/research_snapshot.py`: one explanatory field.
- **New code:**
  - `tools/personal/stack_fwd_secondary.py`: `4fc4848c`, pinned by the note;
  - `tools/personal/lifecycle_view.py`;
  - `tools/personal/replay_1120_20261209.py`.
- **Not changed:** `stack_fwd*.py`, `rev_fwd.py`, `range_iv_shadow.py`, `scheduled_refresh.py`, `weekly_state.py`, every pinned file and `backend/app`.
- **Isolation, end of work:**
  - all 9 protected journals and frozen research folders equal the 18:58 IST fingerprint (`REZ/fingerprint-after-prospective.json`);
  - `stack-fwd/` holds no `outcomes.ndjson`;
  - the reserve was last accessed on 8 Dec at 04:48.

**Preservation:**
- **Local backup:** `backups/private-store/20261209T175433Z` holds 125,418 files with 0 mismatches. It includes `stack-fwd-secondary/` and `integrity-20261209/`. `restore-test`: all 22 families OK.
- **The note and the code** are in the local git commit. The private backup holds the receipts it pins, `historical.json` and the series.
- **Off-device: BLOCKED.** `/Volumes` holds only the system disk; no destination has been authorised. A same-device copy is not disaster recovery.
- **Not pushed.**

## 9. Research closure (deliverable 9)

**Preserved:**
- `RES/realize-20261209/gate.json` (`cdd1ad4e…`, decision STOP, code `108908d8`), its first-run inputs, and the post-gate replacement descriptive;
- the skipped 5-seed A-vs-B2 disposition.

Nothing was scored, reopened or re-run.

**No new predictive work is justified now.** Reopen only on one of the following:
1. A new, qualified point-in-time information source with useful coverage.
2. A genuinely distinct mechanism not in the research inventory.
3. Prospective evidence reaching an authorised boundary:
   - DIST_RISK_v1's decision (≥ 26 matured weeks, not before 2027-06-14);
   - RANGE_IV_v1 (52 counted, 2027-11-26);
   - STACK_FWD_v1 with S1, and REV_FWD_v1 and STACK_FWD_v2 (156 counted, from 2029-11).
4. A demonstrated material integrity defect affecting forecasting validity.
5. A previously blocked hypothesis becoming feasible, for example a non-exposed sample of at least 550–800 weekly origins for a 0.20 pp policy effect.

**Not sufficient on its own:** a new session, a disappointing prediction, or a small historical metric difference.

**Any new experiment must first show** novelty, feasibility, effective power, decision value, controls and a predefined stopping rule.

**The system is ready to collect evidence.** Required now: let the weekly chain run, and check the Friday receipts (release §10b, continuation §8d, REALIZE §11b, plus §2 here).
