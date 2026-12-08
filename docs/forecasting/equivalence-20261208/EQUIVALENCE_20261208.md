# Research-to-production equivalence and model requalification: 8 December 2026

This is the continuation receipt for the owner's directive **"Definitive research-to-production equivalence, forecasting integrity and model requalification"** (8 Dec 2026).

**Grading:**
- Every historical number is **EXPLORATORY_HISTORICAL**: the 407 benchmark origins were exposed before.
- No issued forecast was changed.
- No sealed outcome or label after 2026-10-19 was read.
- The 2026-11-02 reserve is untouched.

**Locations:**
- Evidence lives in the private store under `research/breadth-incident-20261208/` unless another path is given.
- Commands are run from the repository root with `backend/.venv312/bin/python`.

## 0. Starting state (8 Dec 2026, 10:48 IST)

**Git:**
- Branch `wip/state-20261126`, HEAD `ab2e343`.
- Three commits are ahead of `kharev/wip/state-20261126`. None was pushed.
- The working tree was clean apart from 4 Nov test leftovers.

**Disk:** 101 GiB free.

**Scheduler:**
- `com.trendradar.weekly-refresh` is loaded: Fri 18:30, Sat 10:00, and RunAtLoad.
- The last natural run (Fri 4 Dec) was RECORDED. All five studies were PROSPECTIVE for 2026-12-04, and the Saturday slot was SKIP.

**History generation:** `history-max` points to `2026-12-04__20261204T140759Z-zlk5kgz5`. The 7 Dec generation was refused (no ^NSEI close).

**Journals (counts only):**

| Study | Records |
|---|---|
| STACK_FWD_v1 | 2026-11-20 LATE 241 (no ISSUE_COMPLETE); 2026-12-04 PROSPECTIVE 239 + ISSUE_COMPLETE |
| STACK_FWD_v2 | 2026-12-04 PROSPECTIVE 239 + ISSUE_COMPLETE |

No outcome file exists in either STACK journal.

**Preservation:** the 4 Dec emit work folders, which the next emit overwrites, were copied read-only to `breadth-incident-20261208/issued-20261204-work/` with `SHA256SUMS`.

## 1. Incident and amendment receipt (deliverable 1)

### Root cause, from the code

1. `tools/personal/agg_all_signals_a1.py`, `stage_features`, reads `breadth = {r["origin"]: r["asof_breadth_mom63"] for r in issuance["per_origin"]}` from the frozen liquid-250 issuance table (TR_LIQUID250_ISSUANCE_V1). The table's last origin is 2026-10-19.
2. For a live origin, `breadth.get(o)` returns `None`, which becomes NaN in `X`.
3. `design()` then applies `np.where(np.isfinite(ctx), ctx, 0.0)`, so the model sees breadth = 0.
4. Training rows always carried the computed value: range 0.040–0.956, mean 0.572.
5. The model input is the raw context column 59 (v1) or 54 (v2).
6. **Ridge:** the input enters additively. Every stock shifts by −0.039 pp, so the rank correlation is 1.0.
7. **GBT:** 251 of 300 trees split on breadth. Breadth 0 re-routes the live rows in 132 trees (66% of rows in each), into the subtrees grown for the lowest-breadth markets. The prediction shifts by +13.0 pp on average.
8. The stock-specific part of that change (sd 2.3 pp) is larger than the cross-sectional spread of the GBT scores (sd 1.6 pp). That is why the ranking scrambles.

### Affected forecasts

| Study / origin | Grade | Defective input | Counted (registered rule) | Outcome matured | Outcome inspected | Counterfactual built |
|---|---|---|---|---|---|---|
| v1 2026-11-20 | LATE (pipeline test) | yes, breadth NaN → 0 (code path) | never | yes (exit 2026-12-18) | **no** | no |
| v1 2026-12-04 | PROSPECTIVE | yes, reproduced exactly | yes (amendment 1 rule) | no (exit 2027-01-04) | no | yes (diagnostic only) |
| v2 2026-12-04 | PROSPECTIVE | yes, reproduced exactly | yes | no | no | yes (diagnostic only) |

- The 2026-11-27 origin was **missed** (27 Nov refresh failure) and stays missed.
- REV_FWD_v1, RANGE_IV_v1 and DIST_RISK_v1 have their own input paths and do not use `asof_breadth` (§3).
- The research snapshots of 1 Dec were built by the same code; they are kept as records. The 4 Dec research snapshot was already corrected on 8 Dec. The earlier "STACK_frozen" snapshot columns are superseded.

### Independent reconstruction (`breadth_incident_20261208.py` → `incident.json`)

- **The reference:** `tools/personal/breadth_reference.py` is written from the registered rule alone (it imports neither `pitroster` nor `panelfeat`). It equals the frozen table at **773 of 773 origins** (max difference 0).
- **Live sessions:** it equals the production function at every live session from 2026-10-21 to 2026-12-04. The provider-basis momentum cross-check is within about 0.01–0.04.
- **4 Dec breadth:** 0.502092 (120 of 239 members with mom63 > 0).
- **Reproduction:** the issued 4 Dec records are reproduced from the preserved builds and the registered frozen models with a **max difference of 0.0**, for v1 and v2 and for stack, ridge and GBT alike.
- **Diagnostic counterfactual** (never written to a journal):

| Study | Spearman, issued vs corrected | Kendall | Top-20 overlap | Median rank displacement |
|---|---|---|---|---|
| v1 | −0.059 | −0.042 | 0 / 20 | 80 |
| v2 | −0.011 | −0.017 | 1 / 20 | 71 |

- **Reviewer A, independently:** a third, loop-based breadth implementation matches the frozen table on 31 sampled origins and every live session. Reviewer A also re-derived the reproduction (0.0) and the counterfactual from the preserved builds.

### Amendments (recorded 2026-12-08, about 06:02–06:05 UTC; hash-linked; through the studies' own mechanism)

| Study | File | Canonical sha256 | Parent |
|---|---|---|---|
| STACK_FWD_v1 | `docs/forecasting/preregistration-stack-fwd-v1-amendment-2.json` | `0f1d2e277d323ff18b001f5fd4e0dda861c7ec9871bf7a3d4007c2984c965f69` | amendment 1 `09caca8f…` → registration `c1a82fae…` |
| STACK_FWD_v2 | `docs/forecasting/preregistration-stack-fwd-v2-amendment-1.json` | `b7d94c32b06552571e84916edad55ce482e37b5da2fcaa80695e67aecac5a1ce` | registration `2f26cada…` |

The amendment has four parts.

**Part A, the live breadth.** `stack_live_inputs.live_breadth` + `set_live_breadth` (the "BREADTH SECTION", sha `2b4cee7c…`) compute the registered definition at the live origin. The value is written into the live rows only, after A1's unchanged `stage_features`. A value that cannot be computed stays missing, and the issue is refused.

**Part B, the model-input gate** (`tools/personal/model_input_gate.py`):
- It runs on the actual live matrix, design and frozen model **before any journal write**.
- **Hard failures** refuse the issue, write nothing to the journal, and append a receipt to `input-gate-receipts.ndjson`.
- **Warnings** are recorded and never alter a score. No clipping and no abstention rule is added.
- **Pinning:** `model_input_gate.py` `4e3be8e4…`, `stack_live_inputs.py` `5606efbf…` and `breadth_reference.py` `a107e228…` are pinned. Emit refuses `GATE_CHANGED` or `BREADTH_SECTION_CHANGED`. `status` counts an issue only when its receipt carries the pinned gate hash. The three files are read-only on disk.

**Part C, counting: the corrected epoch.**
- An origin counts for the primary evaluation only with a PROSPECTIVE complete issue whose gate QUALIFIED under the pinned code.
- 2026-12-04 stays in the journal unchanged, graded PROSPECTIVE. A hash-chained `AMENDMENT_NOTE` (the newest line of each journal at recording) classifies it as `PROSPECTIVE_DEFECTIVE_INPUT`; v1's 2026-11-20 is classified `LATE_DEFECTIVE_INPUT`. `records_changed` is 0.
- This was decided before any affected outcome matured, and it does not depend on outcomes.
- The corrected epoch is **not** the original untouched study.
- The two mechanisms are never pooled.

**Part D, pre-specified descriptive sensitivities.**
- **S1:** the primary statistic over the corrected epoch plus 2026-12-04 as issued.
- **S2:** the corrected epoch without the rows the gate flagged. The flagged ids are copied into `ISSUE_COMPLETE.inputs.input_gate.flagged_rows`.
- Neither carries a test or a claim.

**Consequences:**
- **Duration:** the 156th counted origin moves one week, to 2029-11-30 (evaluation after it matures, about January 2030).
- **Power:** unchanged (0.61 at a true IC of 0.05).
- **Tests:** one primary test per study.
- **v1/v2:** identical treatment.
- **Refit counter:** unchanged; it still counts 2026-12-04 and does not define the primary population.

**Effective boundary:** the first issue after recording. The next eligible origin is **Fri 2026-12-11**.

**Code:**
- The emit files changed only in four places: the amendment preconditions, the breadth call, the gate call before any write (a newly fitted model is persisted only after the gate passes), and the provenance and status fields.
- The originals are kept at `scratchpad/stack_fwd*.orig.py` (identical to HEAD `ab2e343`).
- A defect found while recording, and fixed before the v2 amendment was written: v2 inherits an unused constant `AMEND = <v1 amendment-1 path>` that overrode the new v2 path. The v2 amendment now uses `AMEND_V2`, with the regression test `test_default_amendment_paths_point_at_each_studys_own_file`.

**Real-data rehearsal** (`stack_emit_rehearsal_20261208.py`; disposable journal and model copy; draft amendment; simulated clock Fri 4 Dec 20:00 IST; folder `rehearsal-20261208T055716Z/`):
- Both studies: gate QUALIFIED, 239 PROSPECTIVE records.
- **Records identical to the independent reconstruction (max difference 0.0 pp).**
- About 93 s per study; the model index is unchanged.

**Independent reviews:**
- **Reviewer A (training-serving):** PASS_WITH_RESIDUALS (2 mandatory), then delta **PASS**.
- **Reviewer C (protocol):** PASS_WITH_RESIDUALS (4 mandatory: pinning, classification in the chain, wording, scope/sensitivity precision), then delta **PASS**.
- Every mandatory finding was fixed before recording.

## 2. Model-input qualification (deliverable 4)

**Hard checks:**
- feature/family schema;
- live population; live session;
- rows after the origin;
- stale benchmark;
- a missing or non-shared context input;
- breadth differing from the independent reference;
- a PRICE/VOL feature missing on more than 5% of live rows;
- validity domains;
- gross unit or column errors (median shift > 50 robust scale units);
- historical parity of PRICE/VOL/CONTEXT against the frozen A1 matrix (exact today on 182,245 rows);
- required sources stale or future-dated;
- non-finite design, rank/indicator ranges, missing-value substitution in the design;
- model bytes and input dimension.

**Warnings:**
- context outside the training support;
- coverage or median shifts;
- rows outside the training support (a few new listings);
- rows ineligible under the historical issuance rule;
- historical existence drift in store families;
- stale optional sources (v1 INSIDER, the fixed ORDERS file);
- unusual ridge/GBT disagreement;
- **prediction level outside the frozen 1–99% band** (the issued 4 Dec mean, +5.98 pp, was above the 99th percentile of 5.75).

**Mutation tests:**
- **Real data** (`gate_replay_20261208.py` → `gate_replay.json`, both studies): the issued 4 Dec input **FAILS** (CONTEXT_MISSING, DESIGN_CONTEXT_SUBSTITUTION) and the corrected input **QUALIFIES**. Every required mutation is caught by a named hard check:

| Mutation | Caught by |
|---|---|
| Missing breadth → 0 | CONTEXT_MISSING + DESIGN_CONTEXT_SUBSTITUTION |
| Stale breadth reused | BREADTH_MISMATCH |
| Wrong roster | BREADTH_MISMATCH |
| Column order: values | DOMAIN + HISTORICAL_PARITY |
| Column order: names | FEATURE_SCHEMA |
| Future data in history | HISTORICAL_PARITY |
| Breadth in percent | DOMAIN |
| Benchmark vol ×100 | DOMAIN |
| Traded value in lakhs | DOMAIN |
| Delivery ×100 | DOMAIN |
| Model bytes | MODEL_ARTIFACT |
| Model width | MODEL_INPUT_DIMENSION |
| Stale benchmark | BENCHMARK_STALE |
| Partial rows | LIVE_POPULATION |
| Partial PRICE | REQUIRED_FEATURE_MISSING |
| Design substitution | DESIGN_CONTEXT_SUBSTITUTION |

- **Synthetic:** `backend/tests/test_model_input_gate.py` (31 tests) covers the same mutations, a legitimate zero breadth (QUALIFIED), a genuine out-of-support value (warning, not clipped), and the breadth wrapper with unmapped identities.
- **Child-process scenarios:** in `test_stack_fwd*.py` (113):
  - an unrecorded amendment refuses (fail closed);
  - a gate failure writes nothing and keeps no newly fitted model;
  - a changed breadth section or gate refuses;
  - an unpinned gate hash is not counted;
  - the AMENDMENT_NOTE is chained.

**Operations:**
- `INPUT_GATE_FAILED` is retryable inside the bounded `weekly_emits` rounds.
- `GATE_CHANGED` and `AMENDMENT_REQUIRED` are permanent.
- Other studies are never blocked: the steps run independently.

## 3. Feature contracts and parity (deliverables 2 and 3)

**Register:** `docs/forecasting/equivalence-20261208/feature_contracts.json` (`feature_contracts_20261208.py`). For all 53 A1 features it records:
- definition, source, units, availability cutoff;
- missing semantics, legitimate zero, transformation, cross-sectional reference;
- the training, replay and live implementations;
- validity domain, training support, live coverage as issued, and parity status.

It also records the input paths of RANGE_IV_v1, REV_FWD_v1, DIST_RISK_v1 and the research snapshot, plus a source → feature → transform → model graph.

**Parity: the same rows through three paths** (`parity_matrix_20261208.py` → `parity.json`):

| Comparison | Result |
|---|---|
| A frozen A1 vs B today's live-path build, 182,245 historical rows | PRICE, VOL, SECTOR, DELIVERY, CONTEXT: **0 mismatching cells**. EARNINGS 5,666, ANNOUNCEMENTS 160, INSIDER 128 and ORDERS 32 cells differ **only in existence** (archival additions and store membership), with 0 value differences |
| C independent: bench_mom63 / bench_vol21 from the raw ^NSEI file, 182,484 rows | max difference 0.0 / 6e-16 |
| C independent: asof_breadth | 773/773 frozen origins and every live session exact (§1) |
| C independent: price features from raw exchange closes (own reader), 6 origins, 1,023 rows | rev5 exact everywhere; longer windows differ at some origins; **all explained** below |
| B live path vs independent reconstruction, 239 live rows | max difference 0.0 (rehearsal) |

The price-window differences are explained by `unheld_sessions_scan_20261208.py` → `unheld_sessions.json`:
- **19** exchange sessions are not held as files: special and weekend sessions, budget days, and the 2026-02-01 and 2026-11-08 Muhurat sessions. Across them 83–99% of PREVCLOSE values differ from the previous held CLOSE.
- The archive panel's PREVCLOSE chain omits those sessions' returns **in training and live alike**.
- That is the registered CLOCKFIX_R1 known deviation, not a training/serving difference.
- The windows that differ are exactly the ones containing such a session; 2023-01-02 contains none and is exact.

**Classified train/serve findings:**

| Finding | Class | Treatment |
|---|---|---|
| asof_breadth frozen table → 0 | DEFECT | fixed by the amendments |
| ORDERS: fixed research file, last event 2026-11-02; later origins read "no event" | STALE SOURCE, immaterial (training non-zero share about 0.1%) | gate warning; not changed |
| INSIDER feed dead since ~May 2026, read as 0 (v1) | KNOWN, registered | v2 removes it; gate warning |
| Live roster admits rows the historical issuance excluded by eligibility: 9 of 239 on 4 Dec | POPULATION DIFFERENCE | flagged per issue; sensitivity S2; **owner decision** |
| Store-membership indicators: 25 of 239 live rows flagged "wholly missing", meaning "not in the fixed 499 store" | KNOWN, survivorship | recorded |
| SECTOR = today's label table | KNOWN, survivorship | §6 |
| Refits only ever see the frozen grid (last origin 2026-10-19) | KNOWN | recorded; not changed |
| 19 unheld special sessions | KNOWN DEVIATION (registered) | recorded |

On the population difference: five of the 9 rows have a split or bonus inside the 253-session window, confirmed in the Bc files (HDFCAMC, LICI, CUPID, CAMS, TDPOWERSYS). POLICYBZR has a −36% move with no Bc record. Three are listings younger than 252 sessions.

**Other studies:**
- **RANGE_IV_v1** reads same-session CM and F&O files and refuses without them; its only frozen table is the registered z quantiles.
- **DIST_RISK_v1** has a 50% minimum-forecast-share guard and fit provenance.
- **REV_FWD_v1** reads a same-day snapshot with no coverage floor (4 Dec: 206 scored, 33 unscored). A coverage floor would change a registered study: recommendation only.
- None of the three reads a frozen context table of the breadth class.

## 4. Frozen-model sensitivity (deliverable 5)

`breadth_sensitivity_20261208.py` → `sensitivity.json`. The registered frozen models and the 4 Dec builds are held fixed; one context value is changed at a time. Outcome-free.

| Breadth setting (v1) | Inside training range | STACK Spearman vs as-of | Top-20 overlap |
|---|---|---|---|
| 0 (the erroneous value) | no | −0.06 | 0 |
| training q01 0.13 / q05 0.20 | yes | −0.04 / 0.26 | 0 / 3 |
| q25 0.40 … q99 0.93 | yes | 0.92–0.98 | 15–16 |
| as-of ±0.01 / ±0.02 / ±0.05 | yes | 0.93–0.996 | 15–19 |
| 1.0 (valid extreme) | no | 0.96 | 15 |

v2 is similar, slightly more sensitive: 0.82–0.95 over q25–q99.

- **bench_vol21:** at the training q95 the agreement is 0.75 (v1) / 0.61 (v2).
- **bench_mom63:** at q05 it is 0.67 / 0.76.
- **Historical origins** (26), breadth q25 vs q75: median 0.93 (v1) / 0.90 (v2), minimum 0.67.

**Mechanism:**
- The GBT's breadth splits sit above the stock-feature splits. The subtrees under them mostly use the other context columns (bench_vol21, bench_mom63; about 40%), then pos21, e_loss, insider pledges, neg21, beta63 and ord_z20.
- So the model ranks stocks *conditionally on the market regime*. In the very-low-breadth regime (bottom 5% of history) it ranks almost oppositely.
- Breadth 0 pushed every live row into that regime.

**Smallest justified intervention (§12):**
- Under ordinary valid inputs near the live state, sensitivity is moderate.
- Regime-conditional re-ranking under valid but extreme states is a property of the registered GBT member, not an implementation defect.
- Input qualification (done) is the only change made.
- A context-interaction-constrained GBT would be a separate research candidate. It is documented here, not run.

## 5. Evaluation integrity (deliverable 8)

- **RANGE_IV_v1 scorer chain:** registration `9c5a1080` → amendment 1 `850c58c7` → amendment 2 `a9eeaa67` → amendment 3 `38e33134`. It verifies, and the scorer section `5d0095f1…` is unchanged. STACK v1/v2 and REV score through `range_iv_shadow.score_outcome`.
- **Oracle denominator, 1,249, reconciled:** 928 agree + 2 agree within a few sessions + 21 disagree + 25 unresolved + 73 weak evidence + 199 no bar + **1 NO_SESSION** = 1,249. The missing one is AJMERA's 2026-01-15 FV split, whose listed ex-date has no panel session. The earlier summaries omitted that category.
- **The 21 disagreements:**
  - 15 are correct ratios on days with overnight moves above 15% (illiquid names, ETF unit splits).
  - 6 are listed actions with no price gap: HDFC ETFs 2020-03-26, HANUNG 2013, SUNILHITEC 2016 and SARVESHWAR 2023 are cancelled or re-dated actions; SAHPETRO 2013 has an inconsistent 23:19 bonus ratio.
  - **None touches a liquid-250 row** with the event in its window.
- **The 25 unresolved:** these are fail-closed by design (truncated purpose text such as INFY 2015 "AGM/DIV-RS 29.50/BONUS", bonus debentures and NCRPS, conflicting duplicate listings). Six fall inside historical liquid-250 windows (28 rows) and are excluded rather than guessed.
- **Cancelled-event detection** (a price-consistency guard) would be a new scorer amendment that conditions inclusion on the realised path. It is **not** proposed: its materiality is about 0.03% of rows and it would add bias.
- **Calendar:** first pilot maturity 2026-12-22. The 4 Dec cohort exits about 2027-01-04. The 2027 holiday master is still unpublished (sync today: UNCHANGED, 2026 only), so scoring waits (`WAIT_CALENDAR`). No exit date was changed.

## 6. Historical source rehabilitation (deliverable 6)

**Census** (`earnings_rehab_20261208.py census` → `earnings-rehab-20261208/census.json`; outcome-blind):
- 811 A1 issuers; 77,290 listing rows; **41,890 needed issuer-period documents** (latest quarter plus year-ago comparator, both bases).
- Departed issuers: 12,324 needed, **162 held (1.3%)**.
- Today's members: 29,566 needed, 15,430 held (52%).
- Consolidated-first gap: 16,487 needed documents were never selected, 12,674 of them the earliest-public filing for their period.
- Queue: **22,198 documents** in priority order (departed latest-quarter, earliest-public first). About 12 h at the original collector's pacing; about 124 MB.

**Pilot** (frozen before any fetch, `pilot.json` `b1333afd…`):
- 72 documents across era × format × basis × membership.
- 71 retrieved; 1 absent (404).
- 71 parsed by the store's own parser; **61 usable (86%; departed 42/48)**.
- Period matches the listing 71/71; magnitudes are plausible rupee values.

**Acquisition:**
- Separate store `nse-results-docs-rehab-20261208/` with a manifest and sha256 per document.
- The original collector's conduct: honest User-Agent, ≥1.5 s apart, stop on 401/403/429 or a non-document response.
- Self-stops at Thu 10 Dec 18:00 IST, a day before the Friday refresh.
- Results: §6a.

**Sector and identity:**
- No dated sector classification is held: the 25 Nov search found 13 archived captures, none for 2021–23.
- So no sector family is rebuilt. The sector-free V4 alternative is preserved instead of a disguised present-day proxy.
- The six ambiguous-symbol issuers (561 rows) stay excluded from alias joins.

### 6a. Acquisition results (8 Dec 2026, 11:15–23:44 IST)

**Fetch** (`fetch-20261208T054934Z.log`; 44,696 s):
- The whole queue was answered: 22,198 of 22,198 documents, including the 72 pilot documents.
- 21,452 retrieved (96.6%), 725 absent at the exchange's address, 21 empty responses.
- Never stopped: no 401, 403 or 429 and no non-document response. Pace about 29 documents a minute, ≥1.5 s apart.
- The routine evening earnings sync of `refresh_all.py` (§11) ran against the exchange at the same time for about 27 minutes. Both finished without a refusal, and they write to separate stores.
- Store `nse-results-docs-rehab-20261208/`, 142 MB. The original stores were not modified.

**Parse and coverage** (`evaluate --all` → `evaluate-all.json` `2f0cccfe…`; outcome-blind; the store's own parser):

| Group | Retrieved | Usable | Absent | Empty |
|---|---|---|---|---|
| Departed issuers | 10,272 | 10,023 | 330 | 17 |
| Today's members | 11,180 | 11,018 | 395 | 4 |
| **All** | **21,452** | **21,041 (98.1% of retrieved)** | 725 | 21 |

- **Parser flags** (kept missing, never guessed): AMBIGUOUS_TAX 1,070, COLUMN_BY_CONVENTION 342, IMPLAUSIBLE 230, NO_QUARTER_COLUMN 109, DOCUMENT_UNPARSEABLE 72, CUMULATIVE_FILING 1.
- **Identity checks:** the period matches the listing for 21,452 of 21,452 documents; the listing identity was found in the document text for 20,640.
- **Records** `records-rehab.json.gz` `b012d53d…` were installed through A1R's existing hook (`a1r-20261208/earnings-departed-records.json.gz`) and joined exactly as A1R2 joins every family (`a1r_features.py --tag r3`). The frozen r2 inputs were not rebuilt. The non-earnings families reproduce exactly in r3.
- **EARNINGS coverage on the 407-origin rows:**
  - Departed issuers: 0% before, **84.1%** after.
  - Today's members: 92.1%.

## 7. Requalification classification of prior results (Part VII §17)

The breadth defect lives only in the **live** path: every historical A1 row carried the computed breadth (exact against the reference at 773/773 origins). So it invalidates no historical result.

The other findings of this run do not change any recorded number:
- the 19 unheld special sessions (applied identically in training and serving, as registered);
- the ORDERS stale source (live only);
- the live-population difference (live only).

| Result | Class | Note |
|---|---|---|
| A1 STACK IC 0.0518, C/RANK_OBJ 0.0615, OPT/ENS, NOSURV_C non-inferior | UNAFFECTED by the new defects; interpretation already survivorship-qualified (bracket 0.04–0.06) | historical breadth correct; same panel chain in training and serving |
| A1R attribution 2×2 (`98af9ec9…`) | UNAFFECTED; interpretation narrowed (indicator channel only) | report errata of 8 Dec |
| V4 post-hoc (`d3484c92…`) | REPRODUCED independently (Reviewer B); POST_HOC, EXPLORATORY; "least membership-dependent, not shown better" | §8 |
| FUTILE families (TRADE_STRUCTURE, RECENCY_C, FUND_PIT, CPEER, SLB, ATTN, SHP, OPT ranking, BR1 combinations, CLOCKFIX/POINT_COMBO bounds) | UNAFFECTED | none used the live breadth path |
| Earnings-based studies (v11, v15, replay v18 earnings, A1 EARNINGS family) | REQUIRES SOURCE-COVERAGE QUALIFICATION | the consolidated-first gap (12,674 earliest-public standalone filings never fetched) and the departed-issuer gap (98.7% missing) make their earnings availability timing- and survivor-shaped; the earlier CONFIRMED_DEFECT (material mainly 2019) is widened. Both gaps are now filled in a separate store (§6a: departed coverage 0% → 84%). With balanced coverage the family adds nothing to V4 (§11a, V5 NOT_SUPPORTED), so A1's EARNINGS contribution is best read as a survivorship artefact |
| STACK_FWD v1/v2 2026-12-04 prospective records | DEFECTIVE INPUT; kept unchanged, PROSPECTIVE_DEFECTIVE_INPUT, outside the primary population (amendments) | §1 |
| v1 2026-11-20 LATE records and the November 20 "parity" replay | REPRODUCTION ≠ COUNTED: the replay reproduced LATE records built with the same defect; never counted | §1 |
| Research snapshots of 1 Dec and the first 4 Dec build | DEFECTIVE (breadth 0); kept, superseded, not served | already marked 8 Dec |
| RANGE_IV_v1, REV_FWD_v1, DIST_RISK_v1 records | UNAFFECTED (own input paths) | §3 |

## 8. Independent V4 methodology re-review (deliverable 7)

Reviewer B, a fresh context, closes the methodology review that returned FAIL on 8 Dec.

**Reproduction.** Every material V4 number reproduces from the saved predictions and the labels (y = expm1(v2)·100 exactly; 407 origins; 95,893 rows; the protocol's block bootstrap):

| Quantity | Value |
|---|---|
| V4 STACK IC | 0.0634 [0.0317, 0.0921] |
| V4 C IC | 0.0599 |
| Within-membership IC, V4 STACK / C | 0.0574 / 0.0541 |
| Within-membership IC, V0 STACK / C | 0.0436 / 0.0491 |
| V4 − V0, STACK | +0.0116 [−0.0078, +0.0227] |
| V4 − momentum, STACK / C | +0.032 / +0.029 |
| Membership AUC: SECTOR / EARNINGS / V4 inputs / PRICE / V4 non-price | 0.9999 / 0.957 / 0.837 / 0.822 / 0.782 |

The non-price AUC of 0.78 is mostly delivery and volume (0.72–0.74), which is liquidity.

**Timing.** Amendment `d3484c92…` was recorded at the same second the V4 fit started (23:36:56 UTC), before any V4 statistic. The crash correction was recorded before any V4 statistic was read.

**Verdict.** PASS_WITH_RESIDUALS, with two mandatory wording findings, both fixed and confirmed in a delta round (**PASS**):
1. "corrected" is no longer used for V3 or V4. The stock page now reads "Reconstructed research rank (post-hoc, exploratory)", and the payload label says "not shown better than the registered ranking or than 12-1 momentum".
2. V4 is "least membership-dependent; not shown better", replacing "strongest supported configuration".

The rehabilitation report keeps its text, with dated in-place corrections and an Errata section.

**Earlier mandatory findings:**
- **M1 (live breadth): CLOSED.** It is closed for the research path, and the registered path is fixed by the amendments of §1.
- **M2 (SECTOR/EARNINGS membership channels): CLOSED** for the two named channels.
- Absence of survivorship inflation is **not** established. V4 still places departed names at a mean percentile of 0.41 against 0.46 realised, and its non-price AUC is 0.78.

**Residuals:**
- `ann_cov` is a time-invariant flag.
- 150 symbols shared by 345 identities are merged in the alias joins (561 rows, 0.3%).
- The R4 earnings re-keying did nothing: all store records already carry current symbols.
- V4−V3 mixes the rule changes with the family removal.
- No unit tests exist for the A1R2 rules.
- `a1r_features.py` was edited in place, so the primary protocol's pinned hash no longer matches. The primary artifacts are intact.

## 9. Operations (deliverable 11)

Reviewer E: PASS_WITH_RESIDUALS, no mandatory finding.

**Verified:**
- **Isolation:** a STACK refusal or exception cannot block RANGE, REV or DIST.
- **Retry classes:** AMENDMENT_REQUIRED, GATE_CHANGED and BREADTH_SECTION_CHANGED are not retried; INPUT_GATE_FAILED is retried, bounded by 8 rounds, the 08:35 Monday latest start and a 45-minute step timeout.
- **A gate refusal** writes no journal line and no model, and the lock is released.
- **A refused origin** is PENDING until Monday 09:15 and then MISSED; there is no loop.
- **Deadline arithmetic for origin 2026-12-11:** next open Mon 14 Dec 09:15; DIST deadline 08:30; latest refresh start 06:00; emit latest start 08:35.

**Fixed advisories:**
- The intermittent `test_weekly_ops` failure is test-order pollution: `test_weekly_emits` called the real `main()`, which leaves `procgroup.REGISTRY` set. The test now restores the registry.
- `procgroup.run_group` now registers inside the kill-on-exception block.
- New permanent-error hints: amendment and registration hash or parent assertions, IDENTITY_UNRESOLVED and LABEL_REKEY_FAILED.
- There is no 30-minute sleep after the last round.
- A test covers the retryable and permanent classes of the new refusals.

The combined six-file set passes 197/197; it failed 4/4 before.

**Open residuals:**
- The app is not restarted after an orphan reap.
- Process identities that `ps` cannot establish are kept and re-logged.

**Calendar:** the 2027 holiday master is still unpublished. Scoring waits; issuance on 2027 dates errs early.

**Natural-run evidence:** none yet. The next natural run is Fri 11 Dec 18:30 IST.

## 10. Protected reserve and newer origins (Part VII s19)

**2026-11-02 reserve:**
- It holds 239 of 239 matured rows and is still `RESERVED_UNEXPOSED` (`label-extension-20261202/receipt.json`).
- The label file was last accessed at 04:48 IST on 8 Dec, before this session began at 10:48 IST.
- No tool run today references `label-extension-20261202`.
- No statistic was computed on it.

**Newer origins:** the roles of 2026-11-09 (exit 2026-12-09), 2026-11-16, 2026-11-23, 2026-11-30 and every later origin are fixed **before** any of them matures:
- **RESERVED_UNEXPOSED** for research. They may be used only by a future pre-registered batch, after full maturity plus one session of embargo, and never to select and then confirm the same model.
- A single weekly origin is never read as evidence of general skill (IC standard error about 0.065).
- The prospective studies' own counted origins are scored only by their registered scorers.
- They can still be used **as inputs** for current forecasts. Their unmatured targets are never read.
- The 407-origin benchmark is not rewritten. Extensions stay versioned (LIQ250_EXT_20261202).

## 11. Corrected-information experiment (deliverable 9) and latest snapshot (deliverable 10)

### 11a. V5: the rehabilitated EARNINGS family (POST_HOC, EXPLORATORY_HISTORICAL)

**Protocol.** A1R_ATTRIBUTION amendment 2 `77802c7f…` (parent `d3484c92…`) was recorded at 18:17:02 UTC. It hashes the r3 inputs, the acquisition receipts and five code files. The V5 fit started one second later (18:17:03 UTC), and no V5 statistic existed before it.
- V5 = V4 families (PRICE, VOL, DELIVERY, ANNOUNCEMENTS, INSIDER, CONTEXT) + the rehabilitated EARNINGS family.
- No SECTOR family and no missing indicators.
- Fitted by the unchanged STACK and C code on the same rows, labels and refit schedule.
- No hyperparameter was searched.

**Decision rule, fixed before the fit:** ADDS_RANKING_INFORMATION only if, for both STACK and C, the 95% block-bootstrap lower bound of V5 − V4 is above 0 **and** the EARNINGS-only membership AUC is at most 0.85.

**Results.** 407 exposed origins. Baselines reproduce `results_v4.json` exactly: V0 STACK 0.0518, V4 STACK 0.0634, V4 C 0.0599.

| Quantity | STACK | C |
|---|---|---|
| IC, V5 | 0.0567 [0.0267, 0.0855] | 0.0580 [0.0269, 0.0895] |
| IC, V4 (reference) | 0.0634 [0.0317, 0.0921] | 0.0599 [0.0279, 0.0928] |
| **V5 − V4** | **−0.0067 [−0.0131, +0.0003]** | **−0.0019 [−0.0079, +0.0036]** |
| Within-membership V5 − V4 | −0.0075 [−0.0140, −0.0006] | −0.0027 [−0.0089, +0.0028] |
| V5 − V0 | +0.0049 [−0.0119, +0.0140] | −0.0039 [−0.0187, +0.0070] |
| V5 − 12-1 momentum | +0.0254 [−0.0105, +0.0617] | +0.0267 [−0.0071, +0.0610] |

**Membership leakage** (AUC for predicting today's store membership, trained ≤2020 and tested 2022 onwards):

| Inputs | AUC |
|---|---|
| EARNINGS only | **0.620** (A1R2 before rehabilitation: 0.957) |
| PRICE only | 0.822 |
| V4 inputs | 0.837 |
| V5 inputs | 0.846 |

**Decision: NOT_SUPPORTED.** The leakage condition now passes: the acquisition closed the EARNINGS survivorship channel, which predicts membership less well than past prices. But neither V5 − V4 lower bound is above 0. Both point estimates are negative, and STACK is significantly worse within membership.

**Reading.**
- With a survivor-balanced earnings source, the as-filed earnings family adds no ranking information to V4. It mildly hurts the tree-heavy STACK.
- This is consistent with the A1 EARNINGS contribution having been carried by its missingness (survivorship), not by its content.
- V4 remains the exploratory reference: least membership-dependent, not shown better than 12-1 momentum.
- Nothing is registered or promoted. The as-filed earnings content itself was already FUTILE in v11 and v15.

Files: `a1r-attribution-20261208/{protocol-amendment-2.json, v5_fit_receipt.json, predictions_v5.csv.gz (b4c385d3…), results_v5.json, v5-chain.log}`.

### 11b. Latest qualified research snapshot (cutoff Tue 8 Dec 2026)

Chain `latest_snapshot_20261208.py 2026-12-08`, 18:45–19:31 IST (log `breadth-incident-20261208/latest-snapshot-2026-12-08.json`). It wrote no registered journal record.

**Steps:**
1. Exchange files for 8 Dec: CM and Bc fetched (F&O not yet published; not an input).
2. MTO, announcements and earnings synced. The journal, history and price steps were skipped.
3. History generation `2026-12-08__20261208T134326Z-5baiiozt` qualified on the first attempt. The guard is unchanged.
4. Gated research snapshot **`2026-12-08__20261208T135554Z`**. The model-input gate QUALIFIED both STACK_frozen and STACK_refit with no hard failure. Live as-of breadth is 0.5083 (4 Dec: 0.5021).
5. A1R2 live rows built under tag r2b; the earlier live files are archived (`live-archive-20261208T140004Z`); the V4 add-on was written.

**Gate warnings** (recorded, not refusing):
- 4 live rows outside training support.
- COVERAGE_SHIFT on `res_ret2`: live coverage 0.19 against 0.39.
- HISTORICAL_DRIFT existence-only on EARNINGS (7,281 cells, 0.50%), ANNOUNCEMENTS, INSIDER and ORDERS, with zero value differences.
- Known stale INSIDER and ORDERS sources.
- 9 rows ineligible under the training rule.

**Defect in step 6, fixed:**
- The comparison selected `_dryrun-panel-ends-2026-11-20…` as the previous snapshot, because `_` sorts after digits, and failed (rc 1).
- Selection now admits only dated folders, and the comparison was re-run against `2026-12-04__20261208T063819Z` (rc 0).
- Recorded in the chain log under `compare_defect`.

**Change from the gated 4 Dec snapshot** (`compare_vs_2026-12-04__20261208T063819Z.json`):
- **Population:** 239 → 240 (235 common). Entered: TATAELXSI, TATSILV, UNITDSPR, VAML, VOLTAS. Left: CARTRADE, FINCABLES, MOREPENLAB, PWL. Support changes: 0.
- **Models:** STACK_frozen identical (`1ba5b2d9…`). STACK_refit and C_refit differ, with identical matured labels (182,142 rows) and the same alpha. The routine earnings sync added past-dated records, so EARNINGS existence cells against the frozen features rose from 5,666 to 7,281, with no value changed. The refits therefore mix new information with a slightly fuller earnings history.
- **Rank agreement on common ranked names:**

| Ranking | Rank agreement |
|---|---|
| STACK_frozen | 0.943 |
| STACK_refit | 0.816 |
| C_refit | 0.794 |
| 12-1 momentum | 0.987 |
| Displayed consensus | 0.865 |

- Top-20 consensus overlap: 13 of 20.
- STACK_frozen's 0.94 is the pure new-information effect: four sessions of prices, filings and context.
- The snapshot is research-only: not registered, not counted, entry next open.


## 12. Verification and preservation (deliverable 12)

### Backend certifying run on the final tree

**Run 1: FAILED (1 of 4,465), caused by the run itself.**
- `--output` pointed inside the repository (`docs/…/verification/backend-final`).
- `test_release_candidate_p21::test_real_worktree_candidate_is_secret_free…` scans the real worktree while the run is in progress. It flagged the run's own `backend-execution-plan.json`, whose parametrised test ids carry the suites' deliberately fake secrets.
- Every other test passed: 4,464 executed with 0 errors, `source_unchanged: true`.
- The attempt is kept, not deleted, at `breadth-incident-20261208/verification/backend-final-attempt1-self-detected/`.

**Run 2, output outside the repository: 4,465 of 4,465 passed.**
- 0 failed, 0 errors, 0 skipped; 179 modules in 4 isolated groups; `source_unchanged: true`.
- The counts-only receipt is at `verification/backend-final/backend-completeness.json`. The full evidence is in the private store (`…/backend-final-attempt2/`).

No source file under `backend/app`, `backend/tests` or the verification tools changed during either run. This receipt and one research tool (`latest_snapshot_20261208.py`, the comparison fix of §11b) were edited outside those runs.

### Frontend

33 of 33 gates pass (unified browser 72/72, unit 226), with the source unchanged (`verification/frontend-final/`, commit `004f021`). No frontend source has changed since. The only frontend differences are the Next.js-generated `next-env.d.ts` and `tsconfig.tsbuildinfo`, which are not committed.

### Preservation

- **Registered journals:**
  - `stack-fwd/predictions.ndjson`: 482 lines, ending with the amendment 2 AMENDMENT_NOTE.
  - `stack-fwd-v2/predictions.ndjson`: 241 lines, ending with the amendment 1 AMENDMENT_NOTE.
  - `status` for both: 0 counted origins, 0 outcomes recorded, 0 abandoned issues.
  - The 2026-12-04 issue is classified PROSPECTIVE_DEFECTIVE_INPUT. No earlier record was rewritten, and nothing was backdated.
- **Issued 4 Dec working copy:** `issued-20261204-work/SHA256SUMS`, 14 of 14 files OK.
- **Pinned files**, unchanged since the amendments:

| File | sha256 prefix |
|---|---|
| `model_input_gate.py` | `4e3be8e4…` |
| `stack_live_inputs.py` | `5606efbf…` |
| `breadth_reference.py` | `a107e228…` |

- **2026-11-02 reserve:** the label file was last accessed 04:48 IST on 8 Dec, before this session. It is still RESERVED_UNEXPOSED.
- **Local backup:** `backups/private-store/20261208T192400Z`, 124,334 files, 0 bad. `verify` is OK, and `restore-test` restores every artifact family (`all_ok: true`, no missing family).
- **Off-device backup:** BLOCKED, as no external volume is attached.
- **Disk:** 82 GiB free.
- **Commits:** local only, never pushed.

### Not yet observed

The first natural run under the amendments is Fri 11 Dec 2026 at 18:30 IST. No claim is made about it until it has run. Verify it from:
- `scheduled-refresh-log.ndjson`;
- both journals;
- `stack-fwd*/input-gate-receipts.ndjson`.

## 13. Decisions that need the owner

1. **STACK_FWD live population.** The registered live roster admits names that the historical issuance excluded by its eligibility rule (9 of 239 on 4 Dec: five with an unadjusted split or bonus inside the 253-session window, one unconfirmed −36% move, three young listings).
   - Their momentum features are distorted or missing at serving time.
   - Requiring eligibility live would be a method change: a new amendment or a v3.
   - Until then the rows are issued as registered, flagged per issue, and covered by sensitivity S2.
2. **REV_FWD_v1 coverage floor.** A partly failed analyst snapshot still completes and counts (4 Dec: 206 scored / 33 unscored). A minimum-coverage refusal would be an amendment to a registered study. Recommended, not made.
3. **ORDERS family (STACK v1/v2).** It reads a fixed research file (last event 2026-11-02), so live rows read "no event". This is immaterial (about 0.1% non-zero in training) and recorded as a gate warning. Fixing it would be a method change.
4. **Special-session files.** 19 special or weekend sessions are not held as files, so the panel chain omits their returns. Acquiring them would change registered features (the CLOCKFIX class); research use only.
5. **Public push** of the local commits: the fork is public; private data is never pushed.
6. **Off-device backup destination:** still BLOCKED, as no external volume is attached.
7. **A V4 or V5 prospective record:** not recommended. Both are post-hoc and not distinguishable from 12-1 momentum, and V5 is NOT_SUPPORTED (§11a).
