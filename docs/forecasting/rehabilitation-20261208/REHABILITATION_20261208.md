# Scientific rehabilitation and requalification: 8 December 2026

This document is the continuation receipt for the owner's **"Scientific rehabilitation and forecasting requalification master directive"** (8 Dec 2026).

- Machine-readable artifacts are in the private research store; paths are given per section.
- Every historical number below is **EXPLORATORY_HISTORICAL**, because all 407 benchmark origins were exposed before.
- Nothing was promoted or registered.
- No issued forecast or journal record was changed.

## 0. Starting state (reconciled, 8 Dec 00:49 IST)

**Git:** local commits `860ad70` and `49863fa` exist and are unpushed. The tree was clean apart from untracked test leftovers from 4 Nov.

**Scheduler:** loaded. Next run Fri 11 Dec 18:30 IST.

**First natural run (Fri 4 Dec), reconciled from the studies' own journals:**

| Study | Records for origin 2026-12-04 | Grade |
|---|---|---|
| DIST_RISK_v1 | 4 | PROSPECTIVE_SHADOW |
| RANGE_IV_v1 | 217 | PROSPECTIVE |
| STACK_FWD_v1 | 239 | PROSPECTIVE |
| REV_FWD_v1 | 239 | PROSPECTIVE |
| STACK_FWD_v2 | 239 | PROSPECTIVE |

- Counted origins: RANGE, STACK v1, STACK v2 and REV have 1 each; DIST has 3 distinct prospective origins (a different counting rule).
- Outcomes recorded: 0 in every emit study.
- The Saturday slot ran SKIP + NOTHING_PENDING.

**Disk:** 107 GiB free. No external volume is attached.

## 1. RANGE_IV_v1 scoring integrity (Workstream A, section 3)

**Dates:**
- First maturity: the 2026-11-23 pilot (215 records, PILOT_MIDWEEK, never counted), entry 2026-11-25, exit 2026-12-22.
- First counted exit: 2027-01-04 (origin 2026-12-04, planned with the weekday rule because the 2027 holiday master is not yet published).
- `score()` runs inside the weekly emit chain, so the first automatic scoring would have been in the week of 22 Dec.

**Defects found on the held exchange files (3,720 Bc files):**
- **D1:** ISO `EX_DT` from 13 Oct 2025 (80,138 rows), and 46 numeric dd-mm-yyyy rows, were skipped.
- **D2:** split and bonus text variants were not read (about 5,700 of 23,000 rows). This defect is wider than the date-format problem reported on 2 Dec.
- **D3:** a combined bonus + split applied only the split.
- **D4:** duplicates were keyed on the raw purpose text, so one bonus could count twice.
- **D5:** unreadable share-change text silently became a multiplier of 1.
- **D6:** the Bc files were re-read for every record (about an hour per origin, beyond the chain's 45-minute step limit).
- **D7:** the scorer used the sessions planned at issue, not the sessions the target names.

**Amendment 1:**
- File: `docs/forecasting/preregistration-range-iv-v1-amendment-1.json`, canonical hash `850c58c7…`, parent `9c5a1080…`.
- Recorded 2026-12-07 20:31 UTC under the owner's section 2 item 1 authorisation, through the registration's own hash-linked amendment format.
- Code hashes: the registered `range_iv_shadow.py` is `dc883779…`, kept verbatim as `share_effect_v1`; the amended version is `7d65e48f…`.

**Exact behavioural change:**
- the share multiplier reads every ex-date layout and every observed split/bonus spelling;
- events are keyed by (ex-date, kind, ratio);
- source disagreement, a revised ex-date, an unreadable share change, a consolidation, a capital reduction or an unreadable Bc file in the window → unresolved;
- sessions are recomputed from the holiday master at scoring time (WAIT_CALENDAR while uncovered);
- a window is scored only once the exit session's CM and Bc files are held.

**Unchanged:** every forecast, issuance time, grade, the counted-origin rule, target, horizon, dividends excluded, entitlements unresolved, the window rule, the frozen z quantiles and the evaluation.

**Dependents:** STACK_FWD v1/v2 and REV_FWD v1 define their target as "the RANGE_IV_v1 scorer", so they now score through `range_iv_shadow.score_outcome`. Their registrations are not edited, and none has an outcome yet.

**Sealed outcomes:** none inspected. No outcome file exists in any of the four journals.

**Evidence (all acceptance fixtures agree):**

1. **Hand-oracle fixtures,** `backend/tests/test_range_iv_amendment.py`, 46 tests. Expected multipliers are computed by hand for:
   - every date layout;
   - splits, bonuses, combined and multiple actions;
   - entry/exit boundaries and events just outside the window;
   - malformed and missing dates;
   - duplicates and revisions;
   - entitlements, consolidation and unreadable text;
   - special dividends and non-equity bonuses.

   Every case the registered code handled correctly reproduces it exactly, and the registered code's D1 and D4 failures are shown on that code itself. Scoring is BLOCKED without a verified amendment.
2. **Independent price oracle,** `tools/personal/payoff_oracle.py`. It reads the multiplier implied by the raw overnight gap close(t−1)/open(t) on each listed ex-date ≤ 2026-11-24, uses its own date reader, and parses no ratio. The exchange `PREVCLOSE` is **not** re-based on ex-dates, which I verified on RELIANCE's 2024-10-28 bonus; a first oracle version wrongly assumed it was.

| 1,249 events | Agree | Agree within 5 sessions of the listed date | Disagree | Unresolved | Weak evidence | No bar |
|---|---|---|---|---|---|---|
| Registered scorer | 574 | – | 405 | 1 | 69 | 199 |
| Amended scorer | 911 | 14 | 25 | 25 | 74 | 199 |

- **ISO era (128 events):** registered 9 agree and 98 disagree; amended 101 agree and 0 disagree.
- **The remaining 25 disagreements contain no parse error.** 16 are correct multipliers on days with an overnight move above 15%. 9 are listed ex-dates with no matching gap within 5 sessions (revised, postponed or cancelled actions; ETF unit splits). That is a limit of the Bc file, about 0.7% of events.

**Residuals:**
- the frozen z quantiles were estimated with the registered parser (not re-estimated, because that would change the forecasts);
- a Bc ex-date that is wrong by more than the window can still misplace a multiplier;
- consolidations are read but kept unresolved.

**Data:** `range-iv-amendment-20261208/` (`oracle.json`, `oracle_events.csv.gz`).

### 1a. Amendment 2 (after the independent payoff review)

The review returned **FAIL**, with two mandatory findings against amendment 1:
1. **Revised ex-dates:** every listing of an event was applied, although later Bc files revise the date. Cases: HAL 2023 and AJMERA 2026 (stale ex-date inside the window, true ex-date on the entry session), and USASEEDS (postponed beyond the window).
2. **Fail-open lexicon:** unrecognised texts scored as multiplier 1. Examples: RGHTS/RGTS/RHTS/RIGTS rights (NATCOPHARM, 1 Oct 2026), "SUB DIV", "STK SPT", "CNSLDATN", "DE-MERGER", partly-paid calls and delisting exits.

**Amendment 2:**
- File: `docs/forecasting/preregistration-range-iv-v1-amendment-2.json`, canonical hash `a9eeaa67…`, parent = amendment 1 `850c58c7…`.
- Recorded 2026-12-07 23:16 UTC under the same authorisation. `amendment()` now verifies the chain registration → amendment 1 → amendment 2 before any outcome is scored.

**Changes:**
- **E1:** per event (listings of one kind within 40 days), the ex-date and ratio come from the latest Bc file dated ≤ the exit. Different ratios inside one event → unresolved.
- **E2:** fail closed. A purpose component is ignored only if it is a read share change, a non-equity bonus, or a known benign class (dividends, interest, meetings, book closures, buybacks, distributions, redemptions). Anything else with an ex-date in the window → unresolved. "SUB DIV" and "STK SPT" are read as splits.
- **E3:** a Bc file that parses only after dropping rows counts as unreadable for windows that contain it.
- **E4:**
  - a window is scored once any Bc file dated on or after the exit is held (a session without a Bc file, such as 2022-01-10, no longer blocks scoring);
  - non-finite or non-positive prices → UNRESOLVED_NO_BAR;
  - every outcome, including the dependents', carries `scored_utc`, the amendment hash and the scorer-code hash.
- **E5:** an undated entitlement with its record date in the window → unresolved.

**Fixtures:** 63, covering amendment 1's cases plus every case the review raised. All agree with the hand table.

**Price oracle on the final scorer (1,249 events, ex-dates ≤ 24 Nov 2026):**

| Scorer | Agree | Agree within 5 sessions of the listed date | Disagree | Unresolved | Weak evidence | No bar |
|---|---|---|---|---|---|---|
| Registered | 574 | – | 405 | 1 | 69 | 199 |
| Amendment 1 | 911 | 14 | 25 | 25 | 74 | 199 |
| **Amendment 2** | **927** | **2** | **21** | **26** | 73 | 199 |

- ISO era: 101 agree, 0 disagree.
- **Keyword-free price-first scan:** 29,488 equity ex-events, of which 14 have a large overnight gap but resolve to multiplier 1. All 14 are large cash dividends (excluded by the registered price-return target) or one-tick moves of penny stocks on meeting dates. No missed share action.
- The label extension was re-run on the final scorer: counts unchanged (240 / 239 rows resolved, 0 unresolved); labels hash `85d650dc…`.

**Code hash note:** between the two amendments `range_iv_shadow.py` also changed in `emit()` (operational: receipt status, and refusing to resume from changed inputs). The amendment-2 record carries the final file hash.

### 1b. Amendment 3 (after the payoff delta review)

The delta review returned PASS_WITH_RESIDUALS with one mandatory provenance finding: amendment 2 recorded a whole-file hash that later `emit()` edits changed.

**Amendment 3:**
- File: `docs/forecasting/preregistration-range-iv-v1-amendment-3.json`, canonical hash `38e33134…`, parent = amendment 2 `a9eeaa67…`. Recorded 2026-12-07 23:52 UTC.
- **P1 (provenance):** the scorer is delimited in `range_iv_shadow.py` by SCORER SECTION markers. `scorer_sha256()` hashes that section (`5d0095f1…`, recorded in the amendment). `amendment()` verifies the whole chain **and** that the section is unchanged, otherwise scoring is BLOCKED. Every outcome records `scorer_section_sha256`.
- **F1:** share-change words inside benign-looking text fail closed: SUB DIV, DIVISION, DIVEST, RESTRUCT, INTEGRAT, "SHARES OF".
- **F2:** Bc files are read by one reader that folds unquoted commas back into PURPOSE. Plain pandas silently shifted columns on a row with one extra field. The 4 historical files with malformed lines now read in full (0 unreadable files; 1,419,914 rows).

**Final price oracle (1,249 events):**
- 928 agree, 2 agree within a few sessions of the listed date, 21 disagree, 25 unresolved, 73 weak evidence, 199 no bar.
- ISO era: 0 disagree.
- Price-first scan: 14 of 29,488 equity events, all dividends or penny ticks.

**Tests:** 75 amendment tests and 4 emit tests.

## 2. Prospective operations (Workstream A, section 4)

**RANGE_IV_v1 completion:**
- `emit` takes a non-blocking lock and writes a durable sidecar receipt (`range-iv-shadow/issue-receipts.ndjson`). The receipt records origin, expected population, records written this run, records in total, a symbol hash, the registration and code hashes, and the grade.
- An interrupted issue is resumed: only missing eligible symbols are appended, each under the unchanged grading rule.
- The registered record format is unchanged.
- `weekly_state` reads RANGE as PARTIAL unless a COMPLETE receipt matches the journal count.
- The pre-receipt origins were reconciled from their own inputs, with no outcome read, and are marked `reconciled_after_the_fact`: 2026-11-23 is 215/215 and 2026-12-04 is 217/217.

**Exit status:** `scheduled_refresh` now exits 1 when a RUN did not record DIST, or when any emit study is PENDING or PARTIAL after the emit stage. SKIP and closed-window cases exit 0.

**Retry:**
- `weekly_emits` retries ERROR steps (crash, timeout, network) and LOCKED steps inside its bounded rounds.
- A permanent configuration failure stops at once: a contract that does not verify, a scoring block from a missing amendment, or a mismatched input table.

**SIGKILL of the outer job:**
- Every process group `procgroup` starts is registered with the identity of its leader and of its owner.
- At startup, `reconcile_orphans()` kills a registered group only when its owner is gone and its leader is verifiably the same process (start time and command).
- A leader that has exited has its surviving members killed only if their command lies in this repository.
- A reused PID is never killed.
- Not claimed: recovery of anything started outside `procgroup`, or of a job killed before it registered.

**Runtime slack:**
- On Fri 4 Dec the refresh took 118 minutes (scan 65, earnings 29, history 17, journal 6) against a 120-minute budget and a 150-minute per-attempt cap.
- The budget is now 150 minutes, so the latest Monday start is 06:00 instead of 06:30. The per-attempt cap is now 180 minutes.

**Calendar:**
- The exchange master still covers 2026 only (synced 8 Dec 00:5x, response UNCHANGED).
- 2027 dates cannot produce a silently qualified issue. A closed Friday means no bar and therefore no issue. An unlisted holiday can only make the next open later, so the deadline errs on the early side.
- Scoring waits for coverage (D7), and the weekly refresh re-syncs the master.

**Tests:** fault injection on fakes and temporary folders only (no natural opportunity was used):
- receipts and resume;
- PARTIAL and PARTIAL_MISSED;
- a receipt whose count differs from the journal;
- retry, LOCKED and permanent errors;
- reaper cases: orphan killed, reused PID spared, live owner kept, foreign survivors spared;
- exit codes;
- budget boundaries.

**Independent operations review** (FAIL, one mandatory finding; fixed):
- **Mandatory:** the orphan reaper compared the leader's command, which changes on `exec` (the `./trendradar` shell launcher and the venv Python), so it would never kill a real orphan. Identity is now (PID, start time). A failed `ps` is treated as unknown and the group is kept.
- **Leader-gone branch:** surviving members are killed only if they started after the leader and the record is less than 7 days old.
- **RANGE resume:** an issue started from different input files is refused (receipt MISMATCH, reason `RESUME_INPUTS_CHANGED`), and `emit` reports its receipt status.
- **Retries:** a permanent error is recorded without stopping retries of the other studies, so scoring never gates issuance. Errors are matched on the exception line only.
- **Exit status, one policy:** exit 1 only while work is still owed (PENDING, PARTIAL, or a RUN without DIST). MISSED and PARTIAL_MISSED exit 0.
- **Tests:** `test_range_iv_emit.py` (crash and resume, changed inputs, lock) and reaper tests (exec'ing leader, `ps` failure, old record).
- **Residual:** the app is not restarted after an orphan reap.

**Next eligible origin:** Fri 11 Dec 2026 (a regular session in the held master).

## 3. Intermittent frontend failure (Workstream G, section 17)

**Original trace (8 Dec, gate `browser-unified`, 768 and 1024 px):** the status line read "Checking…" and the leaderboard "Loading…" when the 5-second assertion expired.

**Cause:** an application defect. On a cold server, the dashboard's first three requests (leaderboard, sectors, status) each ran the full generation verification in parallel, CPU-bound threads, because the cache had no single-flight protection.

**Reproduced under the original conditions (8 CPU-bound processes):**

| Code | Runs of the dashboard test (4 widths × 3) | Result |
|---|---|---|
| Pre-fix | 12 | 11 failed |
| Fixed | 12 | 12 passed |

**Fix:** a single-flight lock in `backend/app/serving/legacy_view._pinned`. Rights are still decided on every call. The regression test `test_legacy_view_single_flight.py` fails without the fix. No test or timeout was changed.

## 4. Market capitalisation (Workstream C, section 9)

**Version:** `mcap_rehab_20261208.py` uses the amended share-multiplier parser. The 2 Dec results are kept unchanged.

**Reproduction:** the denominator reproduces exactly: 30,320 rows over 2024-02-05..2026-10-19 against the exchange's own MCAP, with 108 unknown rows.

**Errors above 5%:** 3.485% (2 Dec: 3.495%).

**Unknown rows and errors above 5%, by class:**

| Class | Rows |
|---|---|
| Timing: issuance or buyback after the period end | 631 |
| Identity, or unresolved disagreement | 252 |
| Unit (power of ten) | 116 |
| Corporate action unresolved (all 108 unknown rows) | 108 |
| Corporate-action discrepancy | 54 |

**Materiality:** rank agreement with the exchange's cap is 0.984 median per origin (min 0.937). Valuation ranks were already 0.996 (B/M) and 0.985 (E/Y), so the repair does not change the valuation information materially, and the FUTILE fundamental study (FUND_PIT_A1) is not refitted.

## 5. Survivorship mechanism: lineage (Workstream B, section 5)

**Tool:** `a1r_lineage.py`; output in `a1r-20261208/lineage.json`.

**Scope:**
- 182,245 issued A1 rows and 811 issuers.
- Today's 499-name store covers 78.4% of rows: 58% in 2012, rising to 95% in 2025.
- Store-absent rows: 39,431 rows from 405 issuers.

**Where each family's data comes from, for store-absent rows:**

| Family | Raw source holds the issuer, store-absent rows | Same for store-present rows | Gate in A1's code |
|---|---|---|---|
| ANNOUNCEMENTS | 1.6% | 100% | `store_syms` |
| INSIDER | 1.6% | 100% | `store_syms` |
| EARNINGS | 4.0% | 99% | none |
| ORDERS | 0% | – | `store_syms` |

The gate is therefore overwhelmingly an **acquisition gate**: the sources were collected per symbol for today's store, so removing the code gate alone would change almost nothing. In addition:
- **SECTOR** comes from today's index file, a present-day gate.
- **Identity:** A1 joins every store-only source on the issuer's *latest* symbol, so a renamed issuer's older-symbol files were never read (623 rows).
- **Unknown coded as zero:** the insider source was only ever requested from 2019-01-01, yet A1 gives store names zero insider activity on every earlier row.

## 6. Recent data (Workstream F, section 14)

**Labels:** extension LIQ250_EXT_20261202, re-run on 8 Dec with the amended scorer. The earlier run is kept in `run-20261202/`.

| Origin | Status | Rows resolved | Role |
|---|---|---|---|
| 2026-10-26 | MATURED | 240 | EXPOSED |
| 2026-11-02 | MATURED | 239 of 239 | RESERVED_UNEXPOSED: counted and hashed; no statistic computed (a single origin has an IC standard error of about 0.065) |
| 2026-11-09 onward | NOT_MATURED | – | – |

Labels hash: `43ae1367…`.

## 7. Historically reconstructed features A1R_20261208 (Workstream B, section 6)

**Tool:** `tools/personal/a1r_features.py`; output in `a1r-20261208/`.

- A1's code, protocol and artifacts are untouched.
- The rows are A1's own frozen grid, mapped bijectively to today's identities.

**Bounded acquisition.** `departed_sources_20261208.py` uses the original collectors' conduct: one request per security, paced, an honest User-Agent, and a stop on any refusal. No refusal occurred. Everything was written to separate stores.

| Source | Symbols fetched | Store |
|---|---|---|
| Announcements | 505 | `nse-announcements-departed-20261208` |
| Insider filings | 505 | `news/nse-pit-departed-20261208` |
| Results-filing listings | 498 | `nse-results-departed-20261208` |

These are every symbol ever used by the 405 issuers that have A1 rows and are absent from today's store. The exchange still serves full histories for merged symbols.

**Changes against A1:**
- **R1:** no store gate.
- **R2:** sources joined over every symbol an issuer used, original plus departed stores, with duplicates removed at the record level.
- **R3:** unknown is not zero:
  - an insider window that starts before the source's 2019-01-01 coverage is missing;
  - an issuer with no source file in any store is missing;
  - an existing file with no events is a genuine zero.
- **R4:** EARNINGS = original records + the 170 recovered standalone records (filing repair) + identity re-keying. Departed-issuer filings were **not** acquired: the listings show about 25,900 documents, roughly 11 hours. That remains an owner decision.
- **R5:** ORDERS dropped, because it cannot be reconstructed for departed issuers.
- **SECTOR** keeps today's index file. This residual present-day gate is measured, not hidden.

**Reproduction.** The original A1 definition, recomputed on today's panel, equals the frozen matrix wherever both have a value (maximum difference 0 in every family):
- PRICE, VOL, SECTOR, DELIVERY and CONTEXT reproduce cell for cell.
- 32 rows differ in which cells exist, because today's store membership changed after A1 was built.
- 453–872 EARNINGS cells per feature are newly available from filings added to the earnings store after the A1 build (archival additions).

**Coverage of store-absent rows:**

| Family | Observed, original | Observed, reconstructed |
|---|---|---|
| ANNOUNCEMENTS | 0% | 100% |
| INSIDER | 0% | 24% (the rest predate 2019) |
| EARNINGS | 0.8% | 3.0% (residual acquisition asymmetry: store-present 91%) |

**Invariance tests** (`backend/tests/test_a1r_features.py`):
- records gathered over every symbol and store, each record once, independent of row order;
- removing another issuer's file changes nothing for this issuer;
- an insider window before coverage is missing, while a covered window with no event is zero;
- post-cutoff events never change a feature;
- an announcement after the close goes to the next session;
- a symbol used by two issuers is never re-keyed;
- the reconstructed row never reads today's store membership.

## 8. Frozen-model interventions (section 7; outcome-free)

**Tool:** `a1r_intervention.py`; output in `a1r-20261208/intervention.json`.

The registered STACK_FWD_v1 model `1ba5b2d9…` is held fixed on the 407 exposed origins.

| Intervention | Rows changed (store-absent) | Rank correlation with original, DIRECT / INDIRECT | Top-20 overlap, DIRECT / INDIRECT | Store-absent mean percentile | Store-absent share in bottom 30 |
|---|---|---|---|---|---|
| EARNINGS (repair + identity) | 1,381 (341) | 1.000 / 0.9995 | 19.9 / 19.4 | 0.335 → 0.335 | 46% → 46% |
| ANNOUNCEMENTS | 17,567 (10,858) | 0.993 / 0.976 | 18.8 / 16.8 | 0.335 → 0.384 | 46% → 39% |
| INSIDER | 15,041 (9,418) | 0.993 / 0.944 | 18.1 / 14.5 | 0.335 → 0.334 | 46% → 41% |
| All three, ORDERS missing | 95,895 (10,858) | 0.949 / 0.870 | 16.6 / 12.8 | 0.335 → 0.403 | 46% → 26% |

**Reading:**
- The penalty the frozen model put on departed issuers ran mostly through the "wholly missing" ANNOUNCEMENTS and INSIDER inputs.
- Recomputing the cross-sectional reference (INDIRECT) roughly doubles the prediction changes relative to the direct effect.
- The filing repair alone barely moves the model.
- The ridge half is barely affected (median rank correlation 0.90 even for all three); the change is mostly in the tree half (0.85 INDIRECT).

## 9. Controlled attribution (sections 7, 11, 12)

**Protocol:** `98af9ec9…`, frozen before any fit or label read. Study A1R_ATTRIBUTION_20261208, grade EXPLORATORY_HISTORICAL. Outputs in `a1r-attribution-20261208/`.

**Design:** a 2×2 factorial, features {original, reconstructed} × design {A1's missing-indicators, none}, for STACK and C.
- Fitting code, hyperparameters, labels, refit schedule and rows are all held fixed.
- **Machinery check:** saved A1 STACK and saved C reproduce on the first block with a maximum difference of 0.0 (3,035 rows).

**Population:** 407 exposed origins, every scored row (fixed common keys).

**Absolute IC** (date-balanced Spearman; 26-origin block bootstrap 95% CI):

| Variant | STACK | C |
|---|---|---|
| V0 original (store-gated, indicators) | 0.0518 [0.028, 0.083] | 0.0620 [0.036, 0.092] |
| V1 original, no indicators | 0.0509 | 0.0616 |
| V2 reconstructed, indicators | 0.0592 | 0.0622 |
| **V3 reconstructed, no indicators** (label "corrected system" withdrawn; see the 8 Dec errata) | **0.0594 [0.035, 0.088]** | **0.0601 [0.031, 0.091]** |
| 12-1 momentum | 0.0314 [−0.008, 0.066] | – |

**Primary contrasts** (Holm over 8). **All are NOT_DISTINGUISHABLE**, and every Holm p is at least 0.698:

| Contrast | STACK | C |
|---|---|---|
| P1 missingness on original features | −0.0009 [−0.008, +0.005] | −0.0003 |
| P2 reconstruction with indicators | +0.0074 [−0.003, +0.015] | +0.0003 |
| P3 reconstruction without indicators | +0.0085 [−0.002, +0.017] | −0.0016 |
| P4 interaction | +0.0011 | −0.0018 |

**Increment of V3 (reconstructed; still membership-carrying via SECTOR/EARNINGS) over momentum:**
- C +0.029 [−0.004, +0.067], p 0.09;
- STACK +0.028 [−0.003, +0.065];
- not established.

**Executable top-20, net of costs at full turnover:**

| Ranking | Net excess (pp) | 95% CI | Mean turnover |
|---|---|---|---|
| V3 C | +0.40 | [−0.01, +0.90] | 0.50 |
| V3 STACK | +0.28 | – | 0.54 |
| 12-1 momentum | +0.58 | [−0.05, +1.25] | 0.15 |

**Point forecast:** V3 (reconstructed) STACK MAE 8.285 against the matured median's 8.236, a gain of −0.048 [−0.147, +0.083]. The original was −0.118. No point skill.

**Liquidity:** IC by date-effective liquidity tercile (least → most liquid) is 0.090 / 0.062 / 0.026 for V3 (reconstructed) C and 0.044 / 0.033 / 0.020 for momentum.

**Diagnostics by today's store membership (not causal):**
- Store-present IC is 0.041–0.046 in every variant.
- Store-absent IC is 0.09–0.12: the models rank within departed and non-index issuers well.
- Departed issuers are still placed low, at a mean percentile of 0.27–0.39 against a realised 0.465, even in V3 without indicators.

**Conclusion (superseded in part by §9a after the independent methodology review):**
- The primary 2×2 removes only the "wholly missing" indicator columns. It cannot test inflation through the other two channels that still carry today's membership:
  - **SECTOR:** non-members share the sector "Unknown". A model on SECTOR alone predicts membership with AUC 1.0.
  - **EARNINGS** missingness.
- The primary results therefore show only that the **indicator** channel does not move the date-balanced IC; on placement see §8.
- The earlier wording "no survivorship-derived channel" and "corrected system" for V3 was **wrong** and is withdrawn.
- **Inference note:** the conservative p is one-sided for mean > 0, so the Holm values do not bear on a negative (inflation) effect; only the CIs do.

## 9a. Post-hoc extension: V4 (protocol amendment 1, `d3484c92…`)

**Status:** POST-HOC and exploratory. It was recorded after the primary results and the review, before any V4 fit.

**What V4 is:** A1R2 features (`a1r_features.py --tag r2`) with the SECTOR and EARNINGS families removed and no missing indicators. A1R2 changes against A1R:
- an empty source file counts as unknown, except for fund units (122 of 505 departed announcement files are empty; some, such as RELCAPITAL, are empty although the issuer filed);
- insider data is unknown after the original feed's last broadcast (2026-05-01);
- live as-of breadth is computed.

**Added metrics:** within-membership IC for every variant, and a membership-leakage control.

**Correction record:** the scoring stage crashed (pandas 3 read-only arrays) before any V4 statistic was read. The fix is recorded in `protocol-amendment-1-correction-1.json` (`819526b4…`).

| Variant | IC (95% CI) | Within-membership IC |
|---|---|---|
| V0 STACK | 0.052 [0.028, 0.083] | 0.044 |
| V0 C | 0.062 [0.036, 0.092] | 0.049 |
| V3 STACK | 0.059 | 0.049 |
| V3 C | 0.060 | 0.050 |
| **V4 STACK** | **0.063 [0.032, 0.092]** | **0.057 [0.026, 0.086]** |
| **V4 C** | **0.060 [0.028, 0.093]** | **0.054 [0.023, 0.086]** |
| 12-1 momentum | 0.031 [−0.008, 0.066] | 0.030 |

**Contrasts (CIs only, no claim):**

| Contrast | Estimate | 95% CI |
|---|---|---|
| V4 − V0 STACK | +0.012 | [−0.008, +0.023] |
| V4 − V0 C | −0.002 | [−0.016, +0.008] |
| Within-membership V4 − V0, STACK | +0.014 | [−0.005, +0.026] |
| Within-membership V4 − V0, C | +0.005 | [−0.007, +0.015] |
| V4 C − momentum | +0.029 | [−0.008, +0.065] |
| V4 STACK − momentum | +0.032 | [−0.005, +0.069] |

**Membership-leakage control** (AUC of predicting today's membership, test 2022 onward):

| Inputs | AUC |
|---|---|
| SECTOR alone | 1.000 |
| EARNINGS alone | 0.957 |
| V3 inputs | 1.000 |
| PRICE alone (legitimate: past returns differ between later survivors and later leavers) | 0.822 |
| **V4 inputs** | **0.837** |
| V4 non-price families | 0.782 |

**Reading (exploratory, all origins exposed):**
- The ranking signal survives removing the membership-carrying families. It is about 0.054–0.057 even when today's membership cannot contribute any between-group ordering, against 0.044–0.049 for the original models on the same footing.
- V4 (no SECTOR, no EARNINGS, no indicators) is therefore the **least membership-dependent** configuration tested. It is **not shown better** than V0 or V3 (V4−V3 +0.004 [−0.011, +0.014] for STACK, −0.0002 for C), and it was chosen post hoc. *(Wording corrected 8 Dec 2026 after the independent re-review; it previously read "the strongest supported configuration".)*
- It is still **not** distinguishable from 12-1 momentum.
- It is still concentrated in illiquid names.
- Its non-price families still predict membership somewhat (0.78), so V4 is the least membership-dependent version, not a proven survivorship-free one.

## 10. Information ceiling (Workstream E, section 13)

**Tool:** `a1r_ceiling.py`; output in `a1r-attribution-20261208/ceiling.json`.

- **Redundancy:** about 2.4–2.5 effective independent rankers, unchanged by the correction (V3 reconstructed C vs original C 0.83; vs momentum 0.26).
- **Held point information:** within-origin Pearson is 0.052 for V3 (reconstructed) STACK (0.044 original) against the consolidation's *conditional* planning requirement of about 0.137 for +0.10 pp. The point target stays out of reach; this is a planning calculation, not a universal bound.
- **Squared-error decomposition against the median:**
  - V3 (reconstructed) STACK: timing +0.41, cross-section −0.14;
  - original: timing +1.56, cross-section +0.21.

  The correction removed most of the cross-sectional excess error; the remaining point loss is market timing. The timing-versus-cross-section split was already examined in A1 on 25 Nov (cross-sectional part alone ≤ +0.008 pp), so it is not a materially new mechanism.
- **Out-of-sample combination of V3 (reconstructed) C with momentum** (weights from the previous 52 origins): +0.006 [−0.039, +0.042] over momentum. Complementarity is not established.

**New predictive mechanism: none qualifies,** and none was run. The V4 cell of §9a is an attribution control, not a new mechanism. The specific remaining bottleneck is:
- no stock-specific information that is dense and point-in-time beyond price and liquidity;
- EARNINGS for departed issuers (about 25,900 documents, an owner decision);
- the timing component of point error.

## 11. Current research snapshot (Workstream F, section 15)

**Snapshot served:** `research-snapshots/2026-12-04__20261207T235352Z`.

- **Cutoff:** 4 Dec, the latest qualified generation.
- **Monday 7 Dec:** its exchange files, MTO and announcements were synced, but the new history generation was **refused by its gate**: the provider's ^NSEI had no valid 7 Dec close (`history-staging/rejected/20261207T221355Z-…`). The snapshot does not include 7 Dec, and that is stated.
- **Breadth:** built with the as-of live breadth fix (0.502).

**Superseded snapshot:** `2026-12-04__20261207T223255Z`, built earlier with breadth 0, is kept unchanged with a `SUPERSEDED.json` note and is not served. The breadth fix moves the served consensus almost entirely: its rank correlation with that snapshot is 0.14. **The 1 Dec snapshots were built by the same code and share the defect;** they are kept as records.

**Contents:** 239 names; 213 FULL, 19 LOW_SUPPORT (withheld), 6 ETFs (not applicable), 1 PARTIAL.

**Add-on** (`a1r_candidates.csv.gz` + `a1r_addon.json`, from `a1r_snapshot.py`):
- The V4 C_R and STACK_R are fitted on 182,142 matured rows, with the live breadth set.
- Served percentiles are ranked **among the RANKED names only** (214), following the review.
- V4 C_R correlates 0.72 with the breadth-fixed consensus among ranked names.
- The stock page shows it for RANKED names only. It is labelled "built without the inputs that depend on today's index membership … not validated, not registered".
- Low-support names stay withheld. The earlier V3 add-on still placed them low, at a mean percentile of 0.17.

**Unchanged:** point = the unconditional matured median; p(gain) = the base rate; ranges = the RANGE_IV_v1 method (historical calibration only).

**Preserved:** the 1 Dec snapshots and every registered 4 Dec record.

**Prospective-contract recommendation: none now.**
- V4 is post-hoc; its IC (0.06) is not distinguishable from the registered STACK or from momentum; and an absolute-IC test needs about 156 counted weeks (power about 0.6).
- The higher-value step is fixing the live breadth of the registered STACK_FWD studies (§12).
- If the owner later wants a V4 record, register V4 C alone with the absolute-IC claim only, replacing nothing.

## 12. URGENT owner decision: live breadth in the registered STACK_FWD v1 and v2

The independent methodology review found that A1's context feature `asof_breadth` comes from the frozen issuance table, which ends 2026-10-19.

**Where the defect occurs:** for every live origin, `stage_features` leaves breadth NaN, and A1's design turns that into 0. The training range is 0.04–0.96, mean 0.57. This code path is the one the **registered** STACK_FWD_v1 and STACK_FWD_v2 emits use.

**Measured on the issued 4 Dec 2026 origin** (outcome-free; the registered frozen models re-scored with the benchmark's as-of breadth of 0.502 instead of 0):

| Study | Rank correlation of the issued ranking with the as-of-breadth ranking | Top-20 overlap |
|---|---|---|
| STACK_FWD_v1 | −0.06 | 0 of 20 |
| STACK_FWD_v2 | −0.01 | 1 of 20 |

The issued live rankings are dominated by an out-of-range context input. The tree half reacts to it; the ridge half barely does.

**What I did:**
- **Issued records:** none changed.
- **Registered code:** not changed. The authorisation does not extend to changing registered prospective methods.
- **Research snapshot:** fixed (`research_snapshot.py` sets the as-of breadth for live origins; not registered).
- **A1R2 live rows:** fixed as well.

**Options for the owner, before the next issue (Fri 11 Dec 18:30 IST):**
- **(a)** Amend STACK_FWD_v1 and v2 with the same as-of breadth fix from the next origin on, through their hash-linked amendment mechanism. The 4 Dec issue stays counted as issued (with its defect recorded), or is excluded by the amendment's counting rule.
- **(b)** Keep v1 and v2 unchanged and record the defect as a known limitation of their absolute-IC claim.
- **(c)** Stop counting them and register a corrected v3.

Option (a) is the minimal correction of the implementation of the registered features: the registrations name A1's as-of breadth, and no value was ever meant to be 0.

REV_FWD_v1 uses its own features and is not affected; its scorer is the RANGE_IV_v1 scorer.

## 13. Preservation (Workstream G, section 16)

- **Local backup:** `backups/private-store/20261208T005950Z`. 101,611 files, all hashes OK. The restore test passes for every artifact family.
- It includes:
  - the departed-source stores;
  - the A1R / A1R2 features;
  - the attribution and oracle outputs;
  - every history generation;
  - all registered journals and the RANGE receipts.
- **Defect found and fixed:** since 2 Dec, `history-max` has been a symlink. `cp -R` kept its **absolute** target, so a backup's `history-max` pointed back into the *live* store. `private_backup._relink` now rewrites every link into the store as a relative link to the backup's own copy, and refuses a link that leaves the store. Tests: `test_private_backup.py`.
- The earlier backup `20261208T003112Z` (before the fix) is kept.
- **Off-device: BLOCKED.** No volume is attached; `/Volumes` holds only Macintosh HD.

## 14. Verification and independent review

**Full suites:**
- **Backend:** `tools/verify_backend_suite.py`, **4,408 / 4,408 passed**, 0 failed, 0 skipped, 177 modules, `source_unchanged: true` on the tree before the backup-tool fix; **re-run on the final tree: 4,410 / 4,410**, `source_unchanged: true`.
- **Frontend:** `tools/verify_frontend_gates.py --stage all`, **33 / 33 gates exit 0**, `source_unchanged: true`. This includes unit 226 and the unified browser gate at 72/72, the gate that failed intermittently before the single-flight fix.

**Independent reviews** (read-only, isolated contexts, implementer ≠ reviewer):

| Review | First round | Delta round |
|---|---|---|
| Payoff integrity | FAIL (2 mandatory: revised ex-dates, fail-open lexicon) → amendment 2 | PASS_WITH_RESIDUALS (1 mandatory: provenance hash) → amendment 3 |
| Operations | FAIL (1 mandatory: reaper identity on `exec`) → fixed | PASS_WITH_RESIDUALS (all fixes hold) |
| Point-in-time / survivorship / methodology | FAIL (2 mandatory: live breadth train/serve; V3 still carries membership) → snapshot fix, post-hoc V4, report corrected | not re-run (below) |

- **Methodology review, what passed:** the point-in-time truncation test (240 stratified rows, 0 mismatches); reproduction of every IC and contrast; and the machinery check.
- **Methodology review, not re-run:** the fixes to its findings (V4, the breadth fix, ranking among RANKED names, the empty-file rule, insider feed end) have **not** been independently re-reviewed.
- **Residuals:**
  - the app is not restarted after an orphan reap;
  - permanent-error hints are message substrings;
  - the orphan registry has not yet run in a natural job (watch Friday's `ORPHANS_RECONCILED`);
  - the allow-list is substring-based;
  - cancelled events are not detected;
  - ambiguous symbols are not excluded in alias joins (6 issuers, 561 rows).

**Not run:** hosted CI; human usability testing.

## 15. Decisions that need the owner

1. **URGENT, before Fri 11 Dec 18:30 IST:** the live as-of breadth defect in the registered STACK_FWD v1/v2 (§12). Options (a), (b) or (c); (a) is recommended.
2. Departed-issuer EARNINGS acquisition: about 25,900 documents, roughly 11 hours of paced requests. It is the remaining acquisition asymmetry.
3. Off-device backup destination.
4. Public push of the local commits (the fork is public).
5. Whether a V4 C prospective record is wanted (not recommended now; §11).
6. 2027 holiday master: not yet published by the exchange. The weekly refresh re-syncs it, and scoring waits for it.


## Errata (8 Dec 2026, after the independent methodology re-review, Reviewer B)

The re-review reproduced every V4 number from the saved predictions and labels. It found two wording over-claims, both corrected above:
1. "corrected" is no longer used for V3 or V4. V3 carries today's membership through SECTOR and EARNINGS; "reconstructed" is used instead.
2. V4 is "least membership-dependent; not shown better", not "the strongest supported configuration".

The stock page label now reads "Reconstructed research rank (post-hoc, exploratory)".

Residuals recorded by the reviewer:
- The V4 non-price membership AUC of 0.78 is mostly delivery and volume, i.e. liquidity.
- V4 still places store-absent names at a mean percentile of 0.41 against 0.46 realised.
- V4 C IC by liquidity tercile is 0.081 / 0.059 / 0.038.
- V4 STACK MAE is 8.297 against the matured median's 8.2362.
- `a1r_features.py` was edited in place for `--tag r2`, so the primary protocol's pinned hash (`5da64d6a…`) no longer matches the file. The primary artifacts and their input hashes are intact.
- `earnings_records_rekeyed_to_issuer` is 0 in both builds, so the EARNINGS re-keying of R4 did nothing.
- V4−V3 mixes the A1R2 rule changes with the family removal.

Details: docs/forecasting/equivalence-20261208/EQUIVALENCE_20261208.md section 7.
