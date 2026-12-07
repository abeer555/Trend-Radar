# Consolidation, diagnosis and operations · 2 Dec 2026

**Scope:** the owner's unified research and operations directive of 2 Dec 2026. Everything historical below is EXPLORATORY_HISTORICAL: all 407 benchmark origins (2019-01-07 … 2026-10-19) were exposed to earlier research, and nothing on them can confirm anything.

**Machine-readable companions in this folder:**
- `experiment_crosswalk.json`: 111 experiment rows (63 from before 25 Nov, 46 inventory rows, 2 from this cycle) plus 24 execution dispositions.
- `source_completeness.json`: one row per source and session.
- `scoreboard_summary.json`, `diagnosis_summary.json`, `economics_summary.json`: copies of the private-store results without row data.
- `operations_receipt.json`.

**Private artifacts:** `private-data/research/consolidation-20261202/` and `private-data/research/research-snapshots/`.

## 1. Reconciliation (machine clock Wed 2 Dec 2026, 01:41 IST at start)

| | State, verified directly |
|---|---|
| Git | Branch `wip/state-20261126`, HEAD `1074960` (TRADE_STRUCTURE_A1 run; record of the unissued 27 Nov week), as the transcript said. Ten untracked `backend/tmp*` folders are left by earlier test runs. |
| Disk / RAM | 59 GiB free of 460 GiB (the transcript's 59.7 GiB is consistent); 16 GiB RAM; 10 cores. |
| Tests reported last time | "78 focused" was a focused subset (TRADE_STRUCTURE 3 + recovery-era focused files). It is not the full suite: the full backend suite collects **4,238** tests today (section 9). |
| Scheduled refresh | LaunchAgent `com.trendradar.weekly-refresh`, Fri 18:30 IST, wrapped in `caffeinate -i`, loaded. One natural run so far: 27 Nov 18:30, `prices FAILED`, every later step SKIPPED, `refresh_rc 1`. No ORIGIN_MISSED line has been written yet, by design: the window was still open when the run ended, so the next run accounts it. |
| 27 Nov failure mechanism | Confirmed in the scan database. The frozen fetcher upserts provider NaN closes as NULL over previously valid rows: LICI.NS holds 275 rows of which 264 are NULL, and only the oldest 11 are valid. Its own retry pass re-fetches only tickers with **no rows**, so the truncated contiguous batch (LICI … RVNL, 25 names) plus three names with no usable close left 472/500 scored, below the 95% guard. `data/fetcher.py` is in the pinned legacy_v1 source digest, so the repair cannot live there (section 7). |
| Retry authorisation | Not implemented before this session. Implemented now (section 7). |
| Prospective studies (count-only) | **DIST_RISK_v1:** 2 prospective origins (19 and 20 Nov), 0 matured. **RANGE_IV_v1:** 1 pilot (23 Nov), 0 counted of 52. **STACK_FWD_v1:** 1 LATE (20 Nov), 0 counted of 156. **REV_FWD_v1:** 0 issues. **STACK_FWD_v2:** 0 issues. No sealed outcome was read. |
| Missed 27 Nov | It stays missed. A reconstructed replay is in section 8, graded RECONSTRUCTED_REPLAY and never counted. |
| Timestamps | The TRADE_STRUCTURE result is stamped 01:16 IST 2 Dec. It is consistent with the commit time, the file mtimes and the machine clock. No remaining discrepancy was found. |

**Reusable instead of recomputed:**
- every saved out-of-sample prediction on the frozen v2 grid (A1, RANK_OBJ, TRADE_STRUCTURE, OPT, SHP, TCN/GRU, CLOCKFIX, BR1);
- the frozen labels;
- the STACK_FWD_v1 model (`1ba5b2d9…`);
- the RANGE_IV_v1 frozen z quantiles.

**Already failed within scope, preserved:** every row marked FUTILE / NOT_SUPPORTED / STOP in the crosswalk.

**Genuinely unresolved:**
- whether ranking skill survives prospectively, which only the five registered streams can answer;
- whether any dense point-in-time stock-specific source exists at zero cost.

## 2. Information state (section 3 of the directive)

Regular sessions since the last full sync, from the stored NSE holiday master: Wed 25 (24 Nov holiday), Thu 26, Fri 27, Mon 30 Nov, Tue 1 Dec. The next weekly origin is **Fri 4 Dec 2026**: entry Mon 7 Dec 09:15, latest scheduled start Mon 06:30.

| Session | NSE CM bhavcopy (EQ/BE/BZ symbols) | F&O (underlyings) | PR corporate actions (rows) | Delivery MTO (lines) | Announcements (event date) | Yahoo scan DB (valid closes / 500) |
|---|---|---|---|---|---|---|
| 2026-11-20 | 2980 (bad closes 0) | 218 | 161 | 3524 | 421 | 500 |
| 2026-11-23 | 2992 (bad closes 0) | 218 | 110 | 3539 | 372 | 500 |
| 2026-11-25 | 2982 (bad closes 0) | 218 | 149 | 3534 | 374 | 500 |
| 2026-11-26 | 2992 (bad closes 0) | 218 | 150 | 3520 | 349 | 500 |
| 2026-11-27 | 2995 (bad closes 0) | 218 | 141 | 3546 | 395 | 500 |
| 2026-11-30 | 3008 (bad closes 0) | 218 | 131 | 3577 | 406 | 500 |
| 2026-12-01 | 2995 (bad closes 0) | 218 | 128 | 3537 | 558 | 0 |

**Per-source usable cutoff** (`source_completeness.json` has the per-file hashes; `tools/personal/source_completeness.py` regenerates it):

| Source | Usable cutoff and state |
|---|---|
| NSE CM, F&O, PR, MTO | **1 Dec**, complete for every regular session; acquired 2 Dec 01:5x IST through the existing paced routes. |
| NSE announcements | 518,418 records, newest event 1 Dec. |
| As-filed earnings | 23,657 records, newest publication 2026-11-25. The sync was resumed after a transient DNS failure. |
| Yahoo scan DB (v1 app) | The 1 Dec rows had no closes when the scan ran (provider not final). Recovery refused to score, and the published generation is still 21 Nov. |
| Yahoo `history-max` (real store) | **Mixed and transient.** {'2026-11-20': 271, '2026-12-01': 38, '2026-12-01 (close NaN)': 90, '2026-12-02': 101}. A full refresh started at 06:15 IST was interrupted by network timeouts while the Mac slept, then resumed while the market was open. Nothing that issues forecasts reads this store before Fri 4 Dec, whose scheduled refresh re-fetches every series (the store is behind). Until then, some stock-page charts can show a provisional 2 Dec bar. |
| Yahoo history for the snapshot | A fresh full fetch (474 symbols, 11:49–12:00 IST) truncated at 1 Dec in a scratch root, so no intraday bar is used. Yahoo's daily history **omits 1 Dec for 181 of 474 symbols** (provider defect). A1's price features come from the exchange panel, so the snapshot is unaffected. |
| Insider (restored `corporates-pit-gg`) | Newest filing 26 Nov. Not refreshed: no model used here consumes it (STACK_FWD_v1 reads the old endpoint by owner decision). |
| Yahoo analyst snapshots | 25 and 26 Nov. Not refreshed: REV_FWD_v1 takes its own snapshot at its weekly emit. |
| SEC guidance | Bounded sample of 26 Nov (ACN/CTSH/INFY); static, no consumer in this cycle. |

**Structural vs temporary:**
- Temporary: Yahoo's EOD finalisation lag (1 Dec closes were NaN from 01:50 to at least 06:14 IST and present by 11:45), the transient DNS failure, and the network timeouts during sleep.
- Structural: Yahoo's missing 1 Dec daily row for 181 symbols (it persisted at 12:00), and the dead old insider endpoint.

**Rights:** NSE archives under ADR-FC-01 (c) (personal local research, nothing redistributed); Yahoo terms undocumented for automated use (the owner's decision); nothing was sent anywhere.

**Uses of the new data, kept apart:**

- **(A) Current features.** The exchange-file features and ranges use the 1 Dec cutoff. The A1 ranking features also need the Yahoo index history; see section 8 for the cutoff actually used.
- **(B) Newly matured labels.**
  - The frozen v2 issuance ends 2026-10-19. Two later weekly origins have since matured.
  - 26 Oct was already looked at on 26 Nov (`fresh_origin_check_20261126.py`).
  - 2 Nov matures at the 1 Dec close.
  - **Reserve decision, frozen before any look:** no usable unexposed reserve exists. 2 Nov is one origin (IC SE ≈ 0.065), so it cannot test an increment of 0.01. Its role is fixed as "not used for any decision"; it is left for a future pre-registered batch.
  - Admitting the two origins into a refit would add 2/775 origins and needs an extension of the frozen issuance, which is a versioned change. The refits in section 8 therefore use the frozen labels only, and the snapshot manifest says so.
- **(C) Replays.** 20 Nov is a parity check. 27 Nov is the missed origin, reconstructed. Both are in section 8; no H20 outcome is scored, since none has matured.

## 3. One evidence table, every saved prediction (section 8)

`consolidation_20261202.py evidence` joins on keys only: (origin, a) or (i, a).

**Checks, all passed (`evidence_receipt.json`):**
- the 182,245 keys are unique;
- the labels align;
- y = 100·expm1(v2) to 0.0;
- STACK saved by three different studies is bit-identical, and ALL_RIDGE and ALL_GBT agree across studies;
- C equals the mean of RANK_RIDGE and RANK_GBT to 0.0;
- the matured median MAE reproduces **8.236246** exactly.

SHP and TCN/GRU carry only the origin index. They are attached positionally after an exact check of the i-sequence, citing the reconstruction proof in CLOSURE_AUDIT_20261125.

### 3.1 Ranking

Common population: 407 origins, 95,893 rows, identical for every model. Date-balanced Spearman IC; 26-origin block bootstrap; conservative p.

| Model | IC | 95% CI | Paired vs C | Paired 80% MDE |
|---|---|---|---|---|
| TRADE_C | 0.0633 | [0.037, 0.094] | +0.0013 [−0.003, +0.006] | 0.007 |
| **C** (rank objective) | **0.0620** | [0.036, 0.091] | — | — |
| RANK_STACK | 0.0615 | [0.033, 0.091] | −0.0005 [−0.012, +0.008] | 0.014 |
| RANK_GBT / RANK_RIDGE | 0.0528 / 0.0523 | | −0.009 / −0.010 | 0.015 / 0.033 |
| **STACK** (incumbent) | **0.0518** | [0.027, 0.082] | −0.0102 [−0.022, +0.003] | 0.018 |
| OPT_GBT | 0.0496 | | −0.012 | 0.021 |
| TRADE_STACK | 0.0488 | | −0.013 | 0.018 |
| ALL_RIDGE / ALL_GBT | 0.0460 / 0.0438 | | −0.016 / −0.018 | |
| OPT_RIDGE | 0.0420 | | | |
| GRU / TCN | 0.0377 / 0.0286 | | −0.024 / −0.033 | |
| PRICE_RIDGE | 0.0339 | [−0.004, 0.071] | | |
| 12-1 momentum | 0.0314 | [−0.008, 0.067] | −0.031 | 0.054 |
| 126 / 63 / 21-session momentum | 0.013 / 0.000 / −0.008 | | | |
| SHP_RIDGE / SHP_GBT (own population, 2022+) | 0.022 / 0.029 | | | |

Every recorded headline reproduces exactly from the saved files:
- STACK 0.0518; C 0.0620; RANK_STACK 0.0615;
- TRADE_STACK − STACK −0.0030 [−0.0092, +0.0020];
- TRADE_C − C +0.0013 [−0.0034, +0.0059];
- C − STACK +0.0102 [−0.0033, +0.0219].

### 3.2 Point (H20 simple return, pp; MAE date-balanced on 95,893 identical rows)

| Forecast | MAE | Gain vs matured median |
|---|---|---|
| matured median | 8.2362 | — |
| W3 (BR1 residual L1 tree) | 8.2330 | +0.0032 [−0.002, +0.009] |
| W1 | 8.2362 | +0.0001 |
| zero | 8.2400 | −0.004 [−0.041, +0.027] |
| PRICE_RIDGE (clock-corrected) | 8.2538 | −0.018 |
| ALL_RIDGE | 8.2621 | −0.026 [−0.081, +0.028] |
| W4 | 8.2709 | −0.035 [−0.082, −0.003] |
| STACK | 8.3545 | −0.118 [−0.385, +0.106] |
| W2 | 8.3728 | −0.137 |
| ALL_GBT | 8.7451 | −0.509 [−1.18, −0.05] |

**The matured median's own errors:**
- bias −0.76 pp;
- absolute-error quantiles: 50% 6.0, 75% 10.9, 90% 17.5, 99% 41.6 pp;
- date-balanced RMSE 11.7 pp;
- 28% of squared error is the date-wide common move;
- the top 10% of rows carry 33% of absolute error.

### 3.3 Probability of a positive return (A1 E3_PROB, reused)

| Model | Brier |
|---|---|
| Base rate | 0.2497 |
| STACK_PROB | 0.2549 (skill −0.0052 [−0.012, +0.001]) |
| ALL_LOGIT | 0.2505 |
| PRICE_LOGIT | 0.2509 |
| ALL_GBTC | 0.2691 |

No model beats the base rate, so no stock-specific probability is issued anywhere (section 8).

### 3.4 Ranges and risk (reused receipts)

| Study | Result |
|---|---|
| RANGE_FACTORIAL_R1 | EWMA scale × pooled residuals is the best cell, pinball 0.025771 vs 0.026067 for the fixed pool (+1.14% [+0.33, +1.94]). |
| OPT_A1 | Implied-vol range +1.08% [+0.69, +1.49] pinball over EWMA on F&O rows at equal coverage; Holm 0.067. |
| v13 DIST_RISK_v1 | Calibrated; +1.5% over own history. |
| v9 risk | Ridge beats EWMA decisively but not HAR in the top-250 (NOT_SUPPORTED). |

None of these is prospectively confirmed. RANGE_IV_v1 and DIST_RISK_v1 are the registered tests.

### 3.5 Executable top-20 (`economics.json`)

Picks are made from predictions before labels; unresolved picks are bounded, never replaced; one round trip per weekly 20-session tranche; gross and net are kept apart. The liquidity-aware column is a **sensitivity assumption**: high / mid / low liquidity tercile → OPTIMISTIC / BASE / CONSERVATIVE slippage.

| Model | Gross excess pp | Net BASE (0.43 pp RT) | Net liquidity-aware | Picks in least-liquid tercile | Weekly name turnover |
|---|---|---|---|---|---|
| 12-1 momentum | **1.002** | **0.576** [−0.09, 1.25] | 0.491 [−0.18, 1.16] | 38% | 0.15 |
| ALL_RIDGE | 0.758 | 0.332 | 0.228 | 43% | 0.27 |
| C | 0.749 | 0.324 [−0.08, 0.84] | 0.251 [−0.16, 0.77] | 35% | 0.49 |
| TRADE_C | 0.712 | 0.287 | 0.211 | 36% | 0.50 |
| STACK | 0.689 | 0.263 [−0.18, 0.95] | 0.190 | 35% | 0.56 |
| RANK_STACK | 0.531 | 0.105 | 0.038 | 34% | 0.44 |
| 63-session momentum | 0.432 | 0.006 | −0.086 | 41% | 0.26 |

**Gross vs net:**
- The gross excesses are positive with CIs that exclude zero: C [0.34, 1.27], STACK [0.25, 1.38], momentum [0.33, 1.68].
- No net figure is distinguishable from zero.

**The learned models' higher IC does not reach the top of the book:** 12-1 momentum has the best executable top-20 at a third of C's turnover.

**Qualifications (independent review):**
- Only the 34 unscored picks are bounded. The 272 UNRESOLVED and 8 GENUINE label classes carry finite y and are scored as resolved. Treating them as unresolved and bounding them moves gross to C 0.78, STACK 0.77, momentum 1.20; momentum is affected most (58 picks). The ordering is unchanged.
- Costs use the 18 Nov 2026 tariff for every year.

## 4. Why hundreds of experiments moved so little (section 9): the evidence

All of the following is in `diagnosis.json`. Groups are ex ante; hindsight quantities are labelled as such.

**1. The point target is information-bound, not model-bound.**
- Under the Laplace error law, a 0.10 pp MAE gain needs a correct conditional shift of RMS ≈ √(0.2·b) = 1.28 pp. With a cross-sectional SD of 9.40 pp, that needs a Pearson correlation between forecast and outcome of **0.137**.
- The best ranking signal held, C, has a Pearson correlation (centred rank vs return) of **0.045**. The implied gain is (0.045 × 9.40)² / (2 × 8.24) = **0.011 pp**.
- Measured, the agreement is close:
  - a hindsight constant slope on C's rank buys **0.009 pp**;
  - a walk-forward slope buys **+0.007 [−0.002, +0.017] pp**.
- Every point "failure" in the ledger is what IC ≈ 0.05 implies arithmetically. Reaching 0.10 pp needs about 3× the stock-specific information now held.
- This is the deep reason point experiments stalled. It is not a fitting defect.

**2. Ranking: the hindsight ceiling of a linear rank model on these 53 features is 0.052–0.068, against 0.052 realised out of sample.**
- A ridge with rank target fitted in hindsight on all 407 origins reaches IC 0.070 at alpha 100 (0.081 at alpha 10).
- Fitting noise alone (fitted and scored on within-origin permuted labels) produces 0.018–0.021 across three draws.
- Subtracting that linearly gives a net ceiling of 0.052. Subtracting it in quadrature (overfit adds variance) gives 0.068 at alpha 100 and up to 0.078 at alpha 10.
- The hindsight fit also uses future coefficients, so this gap mixes estimation error with time variation, and the two cannot be separated here.
- The out-of-sample RANK_RIDGE (0.0523) therefore sits 0 to about 0.015 below the linear ceiling. The room for better estimation is at most of the size of the 0.010 margin.
- This correction came from the independent review. My first wording ("better estimation cannot lift…") over-reached.
- C's extra +0.010 comes from the trees plus the rank target, which is consistent with the A/B/C/D attribution.

**3. The optimum moves over time; a one-year window cannot track it.**
- Per-year hindsight fits reach 0.142, against 0.049 for permuted labels (about 0.09 net).
- The previous year's fit applied to the next year gives 0.016 [−0.018, +0.029], far below the expanding-window 0.052. A one-year window is too small.
- This does **not** test recency weighting of the expanding window. That untested mechanism became this cycle's one new experiment (section 6).

**4. New families arrive as small orthogonal pieces, and orthogonal pieces add in quadrature.**
- Learned-model predictions have an effective dimension of 2.8 (participation ratio; the first eigenvalue carries 57%).
- Within-origin residual IC beyond C (no labels used for the residualisation):

  | Family | Residual IC beyond C |
  |---|---|
  | OPT_GBT | +0.018 [+0.005, +0.035] |
  | TRADE_C | +0.016 [+0.003, +0.029] |
  | TCN | +0.020 [+0.001, +0.039] |
  | others | in CI of 0 |

- The information is real but small, and orthogonal pieces add in quadrature, not linearly.
- The independent review computed a **hindsight** in-sample least-squares blend of the rank of C, OPT_GBT, TRADE_C, TCN and GRU: 0.0669 (+0.005). With ten experts it reaches 0.0713 (+0.009).
- A walk-forward blend can only do worse. Even the hindsight figure is at or below the 0.010 margin and below the paired MDE of about 0.018.
- This is why every new family came back FUTILE although several carried genuine signal, and why ENS_RANK_E1 / BR1 combinations realised about +0.004. Adding individually reported gains would have predicted the opposite.

**5. The evaluation cannot resolve the effects being sought.**
- Over 407 overlapping origins the paired 80% MDE is 0.007 for near-twins such as TRADE_C vs C, 0.014–0.021 for closely related models, and 0.03–0.05 for diverse ones.
- The 0.010 useful-effect margin sits at or below the resolution for anything but near-identical variants.
- C − STACK = +0.010 is at 0.57 of its MDE.
- Prospectively, 156 origins give an MDE of about 0.029 for C vs STACK. **A paired confirmation of C is infeasible within the registered horizon.** This is why C is carried as a snapshot challenger and is not registered as a sixth stream.

**6. Where the signal lives limits its value.**
- C's IC is **0.093 [0.071, 0.120] in the least-liquid within-origin tercile against 0.025 [−0.006, 0.054] in the most liquid**. STACK shows the same pattern (0.072 vs 0.025).
- Both are higher for high-volatility names (C 0.079 vs 0.048) and in high cross-sectional dispersion regimes (0.089 vs 0.046).
- The signal therefore sits where costs and capacity are worst. This connects §3.5 (no net-of-cost edge over momentum) with the IC table.

**7. Evaluation defects are not the explanation.** Everything reproduces to the last digit. The known defects are bounded and recorded:
- filing-basis 1.4% of rows;
- market-cap proxy rank agreement 0.996;
- clock fix ≤ 0.02 pp.

**Attribution to the directive's seven causes:**

| Cause | Role |
|---|---|
| Missing information | Primary for point (3×) and for ranking beyond about 0.06–0.07. |
| Representation | Secondary. Trees and the rank target add about 0.01; nothing else measurable. |
| Objective mismatch | Real twice: MSE training vs rank evaluation (+0.010 for C); IC vs top-k economics (momentum wins the top). |
| Estimation error | Small for linear models (hindsight net ≈ OOS). |
| Structural noise | Sets the Laplace scale b = 8.24. |
| Statistical power | Binding for every increment of ≤ 0.02. |
| Evaluation defects | Not responsible. |

## 5. Strongest defensible configuration (section E)

| Objective | Incumbent (best supported) | Strongest exploratory challenger | Status |
|---|---|---|---|
| H20 point | Matured pooled median | none (W3 +0.003) | Information-bound; no stock-specific point forecast is issued |
| Relative ranking | STACK (registered STACK_FWD_v1/v2) | **C** (rank objective) +0.010 [−0.003, +0.022] | Challenger unconfirmed; the paired test is infeasible prospectively |
| Top-20 selection | **12-1 momentum** (best gross and net, lowest turnover) | C | No net edge for any model |
| Probability of gain | Base rate | none | No skill |
| Range | DIST_RISK_v1 (all names), RANGE_IV_v1 (F&O) | — | Prospective, 0 counted |
| Risk (variance) | EWMA / HAR | ridge (v9) | NOT_SUPPORTED vs HAR |

**A collection of specialised outputs is better supported than one unified model:**
- the pooled median for location;
- a rank model for relative order;
- momentum for the executable top;
- registered range models for uncertainty.

A single model trained for MSE (STACK) is worse on point, on rank and on the top tail than these specialists.

## 6. New-mechanism decision (section 11)

**Screened out by design:**
- **More expressive learners on the same features:** TCN, GRU and ensembles were already tested; the linear ceiling leaves at most about 0.015.
- **C plus residual experts:** the hindsight blend gains +0.005 to +0.009, below the margin and the MDE.
- **Rank-to-point calibration:** 0.007–0.011 pp ≪ 0.10.

**Run: RECENCY_C_A1**, recency weighting of C's expanding training window. Its justification is the time variation in point 3 together with the untested gap in point 2. It is new: every earlier study weighted all matured history equally, and the only adaptive test used a one-year window.
- Protocol `f850f1b9…`, frozen before the run.
- Half-life 156 weekly origins, fixed a priori; C's design otherwise unchanged.
- The control governs qualification: a permuted-recency placebo must be null.
- Machinery check: the flat weighting must reproduce saved C to below 1e-9.

**Result: FUTILE.** Run 2 Dec 02:21–02:41 IST, once, attempt marker written before fitting. Predictions `eccc2d14…`.

| Score | IC |
|---|---|
| C | 0.0620 |
| RECENCY_C | 0.0575 [0.035, 0.083] |
| PLACEBO | 0.0583 |

- **Gain over C:** −0.0045 [−0.0187, +0.0072]; one-sided upper 0.0053 < 0.010; 49% of origins positive; p 0.82.
- **Control:** passed. The placebo's gain is −0.0036 (upper 0.0023).
- **By year:** the sign alternates (2023 +0.028, 2024 −0.042). The optimum's movement is real but does not persist long enough for a 3-year half-life to track it.

The time-variation hypothesis is now tested twice: a one-year window and recency weighting. The family is closed unless an ex-ante regime indicator with an economic rationale is proposed.

## 7. Operations: the 27 Nov failure mechanism, the bounded retry, and the next issuance

**Mechanism, reproduced deterministically:**
- `test_the_27_nov_failure_is_recovered_by_refetching_only_the_affected_tickers`: 500 tickers, one contiguous batch of 25 truncated, three with no close, giving 472/500.
- `test_the_real_sqlite_upsert_path_reproduces_the_overwrite_and_the_recovery`: the frozen upsert writes NULL over valid closes.
- `test_after_the_purge_a_same_day_retry_makes_the_frozen_fetcher_download_again`: the frozen freshness rule skips a NaN row dated today.

`backend/app/data/fetcher.py` and `scanner.py` are in the pinned legacy_v1 digest and are **unchanged**. `current_source_hash()` still equals the pin. The 95% publish guard is unchanged.

**Implemented (owner-authorised bounded retry):**

| Layer | File | Behaviour |
|---|---|---|
| In-scan recovery | `tools/personal/scan_recovery.py`, called by `refresh_scan.py` | Runs between the frozen download and frozen scoring. Purges stored rows without a usable close (before and after the download), so the frozen fetcher re-downloads them and the frozen volume signal never meets a NULL. Classifies each ticker: OK, SHORT_VALID (structural, never retried), NULL_CLOSES, LATEST_MISSING, NO_ROWS. Re-fetches only affected tickers in batches of 10, at most 3 rounds (20/60/180 s) and 60 requests, with the fetcher's exact parameters. A response is stored only if strictly better than what is held, and only its valid rows are stored. A benchmark without the session, or more than 40% of tickers failing (with at least 20), ends PROVIDER_NOT_FINAL / PROVIDER_DEGRADED, exit 3, nothing scored. A receipt goes to `fresh-scan/recovery/`. An unpublished scan's export status is renamed, so `refresh_all` can never accept it. |
| Scheduled retry | `tools/personal/scheduled_refresh.py` | At most 5 refreshes per weekly origin. They are counted from ATTEMPT_STARTED log lines, so a killed process cannot exceed the bound. Delays are 30 min, 2 h, 6 h, 12 h. A retry starts only before the latest start (Mon 06:30). Retryable: price, history, provider-not-final, unwritten status and timeout failures. A deterministic journal failure and a late finish are not retried. Each attempt is capped at the run budget plus 30 min. The app is usable while the job waits and is restarted in `finally`; SIGTERM becomes SystemExit. A record written elsewhere meanwhile ends the loop with no duplicate. The deadline, the journal and the 95% guard are unchanged. |
| Manual emits | `tools/personal/weekly_emits.py run --wait` | Runs, in the registered order, `range_iv_shadow emit` → `score` → `stack_fwd emit` → `rev_fwd emit` → `stack_fwd_v2 emit`. Refused while the refresh holds its lock. Refused steps are re-run every 30 min up to the issuance deadline (at most 8 rounds). It exits 0 only when every emit is PROSPECTIVE, already issued or nothing due; LATE or non-retryable refusals are listed. |

**Live exercise on real data (2 Dec 01:52 IST):** Yahoo's 1 Dec closes were not final (NaN). The recovery returned PROVIDER_NOT_FINAL with 0 recovery requests and nothing scored, and the previous generation was kept. The LICI…RVNL batch was no longer truncated.

**Next eligible issuance:** origin **Fri 4 Dec 2026**; LaunchAgent fires 18:30 IST; entry Mon 7 Dec 09:15; deadline 08:30; latest start 06:30. If every attempt failed, attempts would start at about 18:30, 19:20 and 21:40 Fri, then 04:00 and 16:20 Sat (`operations_receipt.json`).

**Owner checklist:** after the refresh is RECORDED (see `scheduled-refresh-log.ndjson`), run `backend/.venv312/bin/python tools/personal/weekly_emits.py run --wait`, before Mon 09:15.

**Missed 27 Nov:** stays missed. Its ORIGIN_MISSED line is written by the next scheduler invocation, by design.

**Isolated, needs owner authority (not done):**
1. Run `weekly_emits` automatically after a RECORDED refresh. Adding emits to the scheduled job was denied before.
2. A second LaunchAgent wake slot, e.g. Sat 10:00, so a refresh killed by a reboot is retried inside the window.

**Residuals accepted after two review rounds:**
- (R2) A timed-out refresh's grandchildren are not killed as a group; the journal deadline guard still blocks late records.
- (R5) A row with a valid close but NaN volume can still trip the frozen volume signal; not observed.
- (A7) PARTIAL recovery can score unrecovered names on older closes. They are listed in the receipt, and `step_prices` needs ≥ 90% of stocks at the top date.
- (A8) `caffeinate` keeps the Mac awake for at most about 22 h in the worst case.
- No 429-specific back-off; requests are bounded by the budgets.

## 8. Current research snapshot and recent-period replays (sections F, G)

`tools/personal/research_snapshot.py run --replay 2026-11-20,2026-11-27,2026-11-30`, run against a scratch HOME. Every research store is linked read-through; `history-max` is the 2 Dec re-fetch truncated at 1 Dec (no intraday bar).

**Output:** `private-data/research/research-snapshots/2026-12-01__20261202T063105Z/` (`manifest.json` holds input, model and code hashes).

**Status:** RESEARCH. Not registered, not counted, not production.

**Journals:** every registered journal and frozen artifact folder is byte-identical before and after (fingerprint check).

| Origin | Grade | Stocks | Entry → exit | ρ(STACK frozen, refit) | ρ(STACK refit, C) | ρ(C, 12-1 mom) | Top-20 overlap C ∩ STACK |
|---|---|---|---|---|---|---|---|
| **2026-12-01** (cutoff) | **CURRENT_RESEARCH_SNAPSHOT**, created 2 Dec 12:01 IST, before its entry | 240 | **Thu 3 Dec open → 31 Dec close** | 0.85 | 0.67 | −0.19 | 10 |
| 2026-11-30 | RECONSTRUCTED_REPLAY | 240 | 1 Dec → 29 Dec | 0.75 | 0.63 | −0.20 | 9 |
| 2026-11-27 (missed weekly origin) | RECONSTRUCTED_REPLAY, **never counted** | 240 | 30 Nov → 28 Dec | 0.81 | 0.60 | −0.15 | 9 |
| 2026-11-20 (parity) | RECONSTRUCTED_REPLAY | 241 | 23 Nov → 21 Dec | 0.79 | 0.59 | −0.12 | 9 |

**Parity:** the frozen STACK_FWD_v1 model rebuilt from today's inputs reproduces all **241/241** recorded 20 Nov forecasts exactly (max |Δ| 0.0, joined by symbol).
- The manifest's first parity field joined on `ident`, which shifts when new listings renumber issuers: 141,591 ids moved between the 25 Nov and 2 Dec builds. A corrected field is appended, and the tool now joins on symbol.

**What the snapshot issues, and what it withholds:**

| Output | Issued? |
|---|---|
| Relative ranking: consensus = mean percentile of C_refit and STACK_refit; STACK_frozen and 12-1 momentum shown beside it | Yes |
| Disagreement \|pct C − pct STACK\| | Yes; median 0.16, above 0.4 for 7% of names |
| H20 point forecast | **The matured pooled median, +0.43%, for every stock.** No stock-specific point forecast is issued (§4.1). |
| Probability of a positive return | **Unconditional base rate 52.2% only.** Stock-specific probabilities **abstain** (no skill, §3.3). |
| Ranges | RANGE_IV_v1's method off-cycle: EWMA scale for all 240 names, ATM implied vol for 180 F&O names, frozen z quantiles. Median 5–95% width: 34 pp (EWMA), 26 pp (IV). Historical calibration only. |

**Head of the 1 Dec consensus:** BANDHANBNK, IFCI, TMPV, ASHOKLEY, SHRIRAMFIN, MANAPPURAM, NAM-INDIA, APLAPOLLO, SUZLON, HINDCOPPER.
- All four model views agree closely at the top: C, STACK refit and STACK frozen are each ≥ 0.79 percentile for the top ten.
- 12-1 momentum often disagrees (TMPV 0.13, SUZLON 0.05).

**Data-quality flags:**
- **LOW_SUPPORT names.** 25 names (10%) have ≥ 20 of 53 features missing, because they are absent from the static sector table and the stores. The models rank them low: mean consensus 0.19 vs 0.54; 14 of the bottom 30, none of the top 30. **Their low ranks are mostly a missing-data effect, not a bearish signal.**
- **APLAPOLLO range.** Its EWMA range (−38% / +64%) is an outlier against its implied-vol range (−17% / +21%). Prefer the IV range where both exist.
- **Inputs.** Insider features read the dead old endpoint, as the registered v1 does. Earnings availability depends on the acquisition vintage (below).

**Why STACK_refit ≠ STACK_frozen** (ρ 0.75–0.85 at the same cutoff):
- The as-filed earnings store gained older filings after 25 Nov, changing the missing/non-missing pattern of 1,289 feature cells in 209 historical origins (values otherwise identical).
- The absolute-loss GBT member amplifies such tiny input changes: its refit predictions correlate 0.83 with the frozen ones on identical rows.
- **Implication for STACK_FWD_v1:** its registered 13-origin refit will produce a materially different model through vintage and instability, not new information. Its evaluation should be read as the IC of a re-estimated family, not of one fixed model.

**Recent-period observations (descriptive only, no outcome read):**
- The rankings are stable across the four origins: the head names persist from 20 Nov to 1 Dec.
- C and STACK disagree on about half of each top-20.
- Momentum is anti-correlated with both learned rankings on every origin. They currently favour beaten-down financials and metals.

**The missed 27 Nov origin:**
- The 27 Nov reconstruction uses exchange files and provider history acquired 2 Dec; it is never prospective.
- The failed 27 Nov v1 app scan (472/500) and the recovered data differ only in the 28 names of the truncated batch. The research pipeline reads exchange files, not the v1 scan, so the failure affected the app's scores and the scheduled issuance, not research features.
- **No H20 outcome is scored:** the earliest window (20 Nov) matures on 21 Dec.


## 9. Verification receipt

| Suite | Command | Result |
|---|---|---|
| Backend, full (tree at launch, 02:04 IST) | `python3 tools/verify_backend_suite.py --output … --workers 4` | **4,238 / 4,238 passed**: 0 failed, 0 errors, 0 skipped, completeness verified, sources unchanged. Groups took 25–31 min. |
| Backend, full (final tree, after the review fixes) | same | **4,249 / 4,249 passed**: 0 failed, 0 errors, 0 skipped, completeness verified, sources unchanged. Groups took 38–40 min of awake time; the Mac slept for part of the run. `research_snapshot.py` (not in the hashed set) was changed during the run only in its parity join; its test file was re-run afterwards and passed (2 tests). |
| Backend, focused (recovery, scheduler, emits, snapshot, disposable roots, refresh_all) | `pytest tests/test_scan_recovery.py tests/test_scheduled_refresh.py tests/test_weekly_emits.py tests/test_research_snapshot.py tests/test_disposable_roots.py tests/test_refresh_all.py` | 93 passed, then 35 in `test_scan_recovery.py` after the N1 test |
| Mutation checks (my harness; file hash restored and asserted after each mutant) | — | Round 1: 8/8 killed. After review: 18/18 killed, including the reviewer's 3 survivors. N1 and timeout: 2/2 killed. |
| Frontend gates | `python3 tools/verify_frontend_gates.py --output … --stage all` | **33 / 33 exit 0**, sources unchanged: unit 226; lint, typecheck, default and all-flags builds; browser 646 passed with 2 expected private-snapshot skips and 0 failed (unified 72, v2 browser 103, live journeys 49, personal 22, config 66, …) |
| Data identity (evidence stage) | `consolidation_20261202.py evidence` | All key, label, cross-study and median-reproduction checks passed (section 3) |
| Snapshot parity | `research_snapshot.py run` (dry run on the 20 Nov panel) | 241/241 STACK_FWD_v1 records reproduced, max \|Δ\| 0.0; registered journals byte-identical before and after |
| Live provider test | `./trendradar refresh --yes-contact-yahoo --skip-research-sync` | PROVIDER_NOT_FINAL path exercised on real data (section 7) |

**Not run, and why:**
- **Hosted CI:** none is configured for this local workstation.
- **Real Friday scheduler run:** it fires only at 18:30 on Fri 4 Dec. It was tested with a deterministic clock instead; consuming a real issuance slot to test mechanics is forbidden.
- **Real weekly emits:** a midweek emit would write PILOT records into registered journals. Tested with fakes.

## 10. Independent review (separate agents working from code and artifacts, not from this narrative)

| Review | Round 1 | Repairs | Round 2 |
|---|---|---|---|
| Quant (tr-quant-auditor) | **PASS_WITH_RESIDUALS.** Independently reproduced Q2/Q3/Q4/Q5/Q6/Q7/Q8/Q9 from the original files joined by key. Three mandatory wording over-reaches: the ceiling arithmetic (inflation must be subtracted in quadrature), the "+0.005 at most" figure (a hindsight blend gives +0.005 to +0.009), and the one-year window not testing recency. Advisories: gross CIs exclude 0; UNRESOLVED/GENUINE label classes counted as resolved; positional SHP/TCN attachment; full-sample regime cut points. | §§3.5, 4.2–4.4 and 6 rewritten. Recency became the one new experiment. TRADE_STRUCTURE qualifications appended to its receipt. | Wording corrections only. Numbers were already reproduced. |
| Ops/security (tr-security-auditor) | **FAIL**, 3 mandatory: same-day retries re-downloaded nothing; tolerated NULL closes crashed the frozen volume signal; `weekly_emits` reported false COMPLETE. Advisories: stale status, no timeout or finally, stale export. Three of my tests were vacuous. | Purge plus valid-only writes; COMPLETE only on PROSPECTIVE or already issued; ATTEMPT_STARTED, timeout, finally; stale-status detection. 12 regression tests added; 18/18 mutants killed. | **PASS_WITH_RESIDUALS**, plus 1 new mandatory (N1: an unpublished scan still left a "completed" export). Fixed in the parent, test added, mutant killed. Advisories taken: SIGTERM handler, per-attempt cap with TIMEOUT retryable. Residuals R2/R5/A7/A8 accepted (section 7). |

**TRADE_STRUCTURE_A1 qualifications.** The original FUTILE result is preserved; the qualifications are appended to `breakthrough/TRADE_STRUCTURE_20261126.md`:
- the placebo did not gate the decision;
- the comparator, labels and imported modules were not hash-bound;
- outputs were non-atomic, with no attempt ledger;
- the protocol's top-20 control was not computed.

None changes the verdict. The consolidation re-scoring found the unbound files bit-identical to every other study's copy.


## Corrections appended 2 Dec 2026, 14:00 IST (post-consolidation continuation; the text above is preserved as written)

1. **Section 2(B):** "2 Nov matures at the 1 Dec close" is wrong. The exchange calendar puts its 20th session on **2 Dec**, so 2 Nov had not matured. **No unexposed matured observation existed.** The only matured extension origin, 26 Oct, was already exposed (`label-extension-20261202`).
2. **Sections 3.1, 4 and 5: ranking ICs are partly a survivorship artefact.** The A1 design gives "wholly missing" indicators to store-only families whose store is **today's** 499-name list, so in history these rows are mostly issuers that later left.
   - On store-present rows, C = 0.044 and STACK = 0.041 (not 0.062 / 0.052). C − STACK = +0.0035 [−0.007, +0.012], and neither is distinguishable from 12-1 momentum (0.033).
   - Section 4's diagnosis stands in direction. Because present rows are also survivor-conditioned, the comparable ranking IC is a bracket of about 0.04–0.06, not the headline. See `post-consolidation-20261202/CONTINUATION_20261202.md` §5.
3. **Section 8 snapshot:** the bottom of the 1 Dec ranking (14 of the bottom 30) consisted of missing-data artefacts. They are withheld in the newer snapshot `2026-12-01__20261202T081747Z`.
4. **Section 7:** the history store was not refreshed by this cycle. It is now a qualified staged generation (`history_generation.py`); the mixed store is kept as `legacy-20261202T072101Z`.
