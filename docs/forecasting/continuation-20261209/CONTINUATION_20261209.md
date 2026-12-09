# Continuation, 9 December 2026: complete-population forecasting and learner robustness

Directive: "TRENDRADAR — COMPLETE-POPULATION FORECASTING, LEARNER ROBUSTNESS AND PROSPECTIVE RELEASE PROTECTION DIRECTIVE" (owner, Wed 9 Dec 2026). It continues the release of the same day (`docs/forecasting/release-20261209/RELEASE_20261209.md`, "the release"). Everything here is research: no registered study, journal, pinned file or served snapshot was changed, nothing was registered or promoted, and nothing was pushed.

`RES` = `~/Library/Application Support/TrendRadar/private-data/research`; this work's outputs are under `RES/continuation-20261209/` (`CON`).

The two questions, and the short answers (detail in §§1-8):

| Question | Answer |
|---|---|
| Does recovering the previously excluded population create useful predictive or economic opportunities? | **No useful opportunity was shown; none can be ruled out below about 0.4 pp.** Recovering the excluded population (4,529 rows, 2.3% of exposed issuance, 70 economic events, all excluded by the split/bonus break guard) changes net top-20 by −0.29 pp [−0.54, −0.04] for STACK and −0.06 pp [−0.29, +0.27] for C: NOT_DISTINGUISHABLE. STACK's point loss sits in the representation step (net −0.27 [−0.58, +0.06] pp), not the population step (−0.01 [−0.26, +0.24]). Under 3-seed bags on B, its IC difference is small and not distinguishable from zero (−0.003 [−0.007, +0.002]), but its net top-20 difference stays −0.15 to −0.30 pp (Bfix3's interval excludes 0). The bagged B2 policy against the single A draw is −0.0071 [−0.0123, −0.0005] IC; a B2 bag against an A bag was not computed. So a STACK representation loss is neither shown nor excluded. The population step is unresolved on both learners (about ±0.25 pp). The recovered names are no harder to rank (descriptive). Momentum still has the best net top-20. Grade: POST_HOC, EXPLORATORY_HISTORICAL (§5). |
| Can a more stable configuration be obtained without sacrificing genuine predictive information? | **Yes, for refit noise, at no detectable cost; not as a gain in prediction.** All refit instability is in the GBT member; the ridge member is stable (§4). The pre-defined rule chose averaging the GBT over seeds (SEED_BAG). Measured agreement between two disjoint 3-seed bags is 0.946 (STACK) and 0.960 (C), against 0.855 and 0.891 for single seeds, and 0.962 against 0.903 under a small data correction. IC changes by +0.001 / +0.002 and net top-20 by +0.09 / +0.06 pp, all intervals spanning zero: ADOPT_AS_RESEARCH_DEFAULT (non-inferiority). The adopted 5-seed bag's agreement is a Spearman–Brown projection (GBT member 0.959). A side finding: about half of the release's STACK B − A IC gap was seed noise on both sides; the registered seed 0 was the highest of three A draws and the lowest of three B draws (§5). |

## 0. Continuity

- **State verified at start (12:25 IST):** branch `wip/state-20261126` at `1b066e8`; only `frontend/next-env.d.ts` and `frontend/tsconfig.tsbuildinfo` modified (build artefacts). Pinned files: `model_input_gate.py` `4e3be8e4…`, `stack_live_inputs.py` `5606efbf…`, `breadth_reference.py` `a107e228…`, `stack_population.py` `5950f983…`, `panelfeat.py` `608a1e4d…`, `bhavpanel.py` `db743883…`, `rev_coverage.py` `de728a6e…`, `price_reference_20261209.py` `1095b65a…` (all equal to HEAD). LaunchAgent `com.trendradar.weekly-refresh` loaded, idle.
- **Release figures re-checked against their files**, not the terminal summary: run 2 (`98e9385c…`) STACK B − A −0.0076 [−0.0133, −0.0001], C +0.0028 [−0.0025, +0.0071]; M2 4,366 / 140; the three phantom cells (`residual-small-multiplier.json`).
- **New fact found on the way (§3c): 153,526 of the 182,245 frozen issuer ids have moved** since 25 Nov. Issuer ids are alphabetical ranks over the held exchange files, so new listings renumber later issuers. The registered code handles this (`stack_fwd.map_frozen_ids` / `rekey_labels`), and requalification run 2 aligned rows by position (verified by reviewer Q), so no release result is affected. The release's `work_A` / `work_B` `rows.csv.gz` carry current ids and a `y` column merged by current id, which is wrong for moved ids and never used. Every join in this continuation goes through the saved map `CON/identity_map.csv.gz` (`3ed0fa55…`).
- **2027 exchange calendar:** `nse_calendar_sync.py` (one request) returned the unchanged 2026 list at 13:30 IST: not yet published. Scoring after 31 Dec keeps `WAIT_CALENDAR`.

## 1. B2: a corrected research price representation (deliverable 1)

`tools/personal/price_reference_b2_20261209.py` (`cd922778…`), a new file. The pinned B tool, `panel_B.npz` (`cf08bb40…`), run 1 and run 2 are untouched. Output `CON/price-reference-b2/`.

### 1a. The event ledger, from publication vintage

The exchange Bc files are a rolling forward list, one file per publication day (3,722 files, 2011-11-01 to 2026-12-08, all read with the csv module: pandas refuses 4 files with unquoted commas and misreads silently a file in which every row has one surplus field; 8 rows re-joined). Each distinct record (symbol, record date, ex-date, purpose) gets its first and last publication date. **A record is SUPERSEDED only when** it carries share legs, a record of the same symbol for the same entitlement (identical legs, or the same record date, or the same ex-date) was **first published after the record's last publication and no later than its ex-date** (re-issued while pending), and the re-issued record(s) cover every share-leg kind (a ratio may be corrected; a leg is never silently dropped). A combined record re-issued as several records on one new date (each a subset of its legs, together all of them) is also superseded. Withdrawal alone is not evidence: the forward list is irregular (INFY's genuine 2014 bonus disappears five files before its ex-date with no replacement and stays EFFECTIVE).

| Ledger (share legs) | Count |
|---|---|
| EFFECTIVE | 1,267 |
| SUPERSEDED | 44 legs (40 records) |
| AMBIGUOUS_CONCURRENT (identical legs, both effective, same entitlement cluster: applied once, on the interval that shows the move; flagged retrospective) | 10 (5 clusters) |
| No usable ex-date | 1 |

- **The three M-1 phantoms are revisions:** APTECHT bonus 2:5 listed 28 Jun–4 Jul 2023 for ex 6 Jul, withdrawn, re-issued 5 Jul for ex 14 Jul; NBCC 1:2 (same record date 21 Feb 2017) ex 20 Feb listed to 15 Feb, re-issued 16 Feb for ex 17 Feb; VISHAL 1:2 ex 15 Dec 2020 listed once (10 Dec), re-issued 14 Dec for ex 16 Dec.
- **Ratio corrections:** GLOBE 2021 (BONUS 1:2 → 2:1, same ex-date; B would have applied both bonuses), CUB 2017 (1:1 → 1:10), GRUH 2012 (split 10→5 → 10→2).
- **Leg coverage:** GICL 2025, SHRENIK 2020 and TIDEWATER 2021 retire a combined bonus+split record only because separate bonus and split re-issues cover both legs.
- **Real-time availability:** all 853 applied events were first published on or before their ex-date (4 on the ex-date itself: HAL, SHRENIK ×2, SYMPHONY). B2 is still a retrospective reconstruction (the final ledger); the ambiguous clusters (3 applied) and the 2 truncated splits are located by price and flagged.

### 1b. Parser (review M advisories A1, A2) and other corrections

| Change | Example | Effect |
|---|---|---|
| hyphen / no-space / `ISSUE` / decimal bonus wordings | `BON-1:25/SPLIT RS10TORS.5` (KTIL; bonus leg lost in B), `BONUS- 1:2` (AJANTPHARM 2022: B returned no event), `BONUS - 3:1` (INVENTURE 2012), `BONUS22:1/SPLT RS10TORE1` (DPSCLTD 2011, M 230) | fake collapses removed |
| `FVS` split prefix | `BONUS 2:1/FVS RS.5TORE.1` (RASOYPR 2013) | both legs |
| truncated split (`FV SPLIT FROM RS10 TO RS`) | KSCL 2014, CONCOR 2018 | ratio located from the raw move among from/5, from/2, from/1, applied only within half a log multiplier |
| bonus debentures / preference / DVR shares | `SCH AGMT-BONUS NCRPS 4:1`, `BON 1 DVR : 20 EQ SHARES` | NON_EQUITY_DISTRIBUTION (a value distribution, never a share change), no longer UNRESOLVED |
| quote-unit flips (A3) | VISESHINFO, BIRLACOT, UVSL, KSERASERA, FARMAXIND | A and B neutralised the first leg by its quantity signature but chained the reversal as a ±log 2 move; B2 neutralises both legs (QUOTE_UNIT_FLIP) |
| sessions missing for one identity | 32 pairs | the raw close telescopes over them (GAP_TELESCOPED_RAW) when no action is recorded and the move is ordinary; B used close/PREVCLOSE, which sets the unheld move to zero |

**Small multipliers (< 1.6)** cannot be confirmed by the close (a move of their size is ordinary). A unique effective record is applied when the close confirms it within half a log multiplier, or when the **ex-date opening gap** shows it (open / previous close < −0.5 log M, intraday noise excluded); otherwise it is **not applied** (SHARE_CHANGE_BC_SMALL_MULTIPLIER_UNCONFIRMED: 12 records, e.g. STAMPEDE 2017, KARURVYSYA 2018, CUPID 2018, MUTHOOTCAP, TTML, IGARASHI, ORIENTTECH 2026, which booked phantoms of +0.06 to +0.17 in the first B2 build; review M2 ADV-2). 5 are confirmed by the opening gap. This removes the M-1 phantom class generally, not only for duplicates.

### 1c. Acceptance

| Check | Result |
|---|---|
| Unit tests (`backend/tests/test_continuation_20261209.py`, synthetic mini-panels: parser, ledger supersession / genuine repeats / ratio correction / leg coverage / split re-issue on a new date / ambiguity, chain: small duplicate, ambiguous cluster, special session, other symbol, big unconfirmed split, genuine −55% move kept, quantity signature, quote flip, truncated split, two actions, missing sessions, opening-gap rule; Bc reader with unquoted commas; share-adjusted volume trend) | 35 / 35 |
| Named real-data cases (`checks.json`): B's 10, the 3 phantoms (B2 = raw within 0.05 on the superseded date; the real ex-date keeps log M exactly), KTIL, RASOYPR, KSCL, CONCOR | 20 / 20 |
| Cells above 0.7 absolute log return in B2 not in A | 0 (B2 184, A 494) |
| B2 missing where A is finite; finite mask equal to A and to B | 0; yes; yes |
| B2 differs from B | 117 cells, all attributed: 92 second legs of quote flips; 3 phantoms; 12 unconfirmed small multipliers B applied; newly parsed or located AJANTPHARM, INVENTURE, DPSCLTD, KTIL, RASOYPR, KSCL, CONCOR; ratio corrections CUB, GRUH ×2 |
| Independent oracle (`oracle.json`; the registered reader `bhavpanel.parse_zip`, not B2's; raw closes on panel sessions telescope through any special or off-panel session) | 5,315,456 cells: raw 5,314,374; raw + applied legs 809; quantity-neutralised 236; exchange basis at a break 26; documented demerger / capital reduction neutralised by the inherited quantity rule 10 (e.g. SANOFI 2024-06-13, named residual); exchange basis or quantity rule inside a chained interval 1; **unexplained 0**; telescoping error 1.8e-15. Scope (review M2 ADV-5): it verifies the raw read, the arithmetic and telescoping; it takes the applied list from the chain, so missed or phantom ledger events were checked by reviewer M2's own search (none beyond ADV-2, now fixed) |

Pairs by class (`accounting.json`): ordinary 6,552,064; unexplained break (exchange basis kept, mostly 2009–10, before every feature window) 2,287; split/bonus confirmed 808; small multiplier confirmed by the opening gap 5; small multiplier unconfirmed (not applied) 12; quantity-inferred 146; quote flip 222; gap telescoped 32; Bc not confirmed by price 6; break at a non-share action 3; break after missing sessions 2.

Panel: `panel_B2.npz` (file `6cea7c73…`, close content `e02f443c…`); ledger content `4abe000c…`; applied `2af5f526…`; non-ordinary pairs `8c3227a5…`. Commands: `price_reference_b2_20261209.py build | oracle | checks`. The first build (before review M2) is kept in `CON/b2-first-build-superseded/`.

**Share volume (review M2-1, mandatory, fixed).** B2 adjusts prices for splits and bonuses, so its features must express volume in the same share units: `volume_trend` (log mean volume 21 / mean volume 252) is computed on volume / k, k = adjusted close / raw close (`continuation_20261209.share_adjusted_volume_trend`; traded value, which uses raw price × raw volume, is unchanged; finiteness and therefore eligibility unchanged). With raw volume the newly eligible cohort's `volume_trend` averaged +0.37 (about 0.8 SD); share-adjusted it is −0.07 (COMMON −0.02). The registered representation A keeps raw volume (its own documented limitation where A neutralised a split).

**Residuals (explicit; review M2 advisories):**
- documented demergers / capital reductions zeroed by the inherited quantity rule (10 cells, e.g. SANOFI 2024-06-13, VEDL 2026-04-30): the module docstring's "never adjusted" means no ratio is applied; the quantity rule still neutralises such a day, as A and B do. Labels treat these windows as UNRESOLVED, so labels and features are consistent (ADV-4);
- where the exchange re-bases PREVCLOSE without a price move, the exchange basis creates a phantom in 3 names never on the roster (SFCL 2015, SHEKHAWATI 2024, TVVISION 2023) (ADV-4);
- about 301 ±log 2 tick-flip cells in five penny names (prices ≤ ₹0.15) that do not reverse within 5 sessions stay unneutralised; none is ever on the roster (ADV-6);
- the 35% break guard is applied per panel cell: the A_ONLY rows arise because a two-session cell across a restored session compounds above 35% though neither session does (ADV-7, §3a);
- unexplained 2009–10 breaks (before every window); pre-November-2011 fake splits (NOT_COVERED: B2 equals A there, so the 2012 lookbacks keep A's fake-split cells);
- the share-volume factor k also moves on the 10 demerger / capital-reduction days the quantity rule neutralises, where no share count changes: VEDL 2026-04-30 reaches 25 B2-eligible roster rows whose pre-event volume is divided by about 2.85 in `volume_trend` (review M2 delta advisory; disclosed, not rebuilt);
- 5 events were selected or sized by price (3 ambiguous clusters, 2 truncated splits) and 4 were published only on the ex-date: B2 is a retrospective economic reconstruction (ADV-10).

## 2. Contamination: the three phantom cells end to end (deliverable 2)

`continuation_20261209.py fix3 | features Bfix3 | perturb | perturb_material`. B_fix3 is B with **only** the three cells removed (`B[k, t:] / exp(B − A)`), every other input fixed; A1's 53 features rebuilt by A1's unchanged code on the matched frozen issuance, with eligibility, sector peers and as-of breadth recomputed from B_fix3. No label was read.

| Measure | Count |
|---|---|
| Direct return cells | 3 |
| Feature rows changed above 1e-9 | **653**: own identity 9 (EWMA volatility only), **other identities 644** |
| of which via sector peers (`sec_mom63`, `rel_mom63/126/12_1`, `sec_breadth`) | 189 rows |
| of which via as-of breadth | 462 rows (2 origins, 2017-04-17 and 2017-05-22; at most 0.004) |
| Origins affected | 62 (2017: 610 rows, 2018: 43) |
| Eligibility flips on the roster | **54** (NBCC, 2017–18: re-admitted; the release's upper bound was 161) |
| Exposed scoring origins affected | **0** |
| Frozen STACK_FWD v1 / v2 scores on the 407 exposed origins | 2 rows change, at most 1.8e-5 / 1.9e-5 pp; Spearman 1.000, top-20 20/20 |

Below 1e-9 a further 480 rows change by float rescaling (~1e-14 in price features, ~1e-7 in the infinite-memory EWMA volatility): not economic.

**Reading:** zero direct own-name exposure did **not** mean zero model exposure. The phantom NBCC cell removed NBCC from the 2017 eligible set for a year, which changed its sector's peer statistics for 189 other rows and the as-of breadth for 462. None of it reaches a scored origin, so frozen-model inference is unaffected; but every refit after 2018 trains on these rows, which is what §4 measures. Run 2's conclusion stands; this qualifies the release's "indirect feature exposure unmeasured" (§9d) with a measured count.

## 3. The complete historical population (deliverables 3, 4)

### 3a. Cohorts (`continuation_20261209.py population`; no label)

Per weekly origin (773, 2012-01-03 to 2026-10-19): the as-of liquid-250 roster (reproduces the frozen roster count at every origin), the frozen issuance A (roster AND A-eligible; equals current-A eligibility, 0 flips), and B2-issued (roster AND B2-eligible; select-then-filter, no refill).

| Cohort | Roster rows | Exposed rows (407 origins) | Identities | Economic events | Rows per event (median / max) |
|---|---|---|---|---|---|
| COMMON | 182,105 | 95,787 | 811 | — | — |
| B2_ONLY | **4,529** | **2,245** | **116** | **123** (exposed: 70) | 47 / 55 |
| A_ONLY | 140 | 140 | 3 | 3 | 53 |

- **Why B2_ONLY rows were excluded:** every one by the 35% break guard on an unadjusted split or bonus day (bonus 2,209, split 1,960, both 251, other share 109). A name is out for about a year (median 47 weekly rows) after each action. Thousands of rows are about 120 events.
- **A_ONLY:** 3 identities in 2019–20. IDEA 2019-03-29: a −46% rights-day return that A's calendar skipped. TATAMTRDVR 2019-10: the restored Muhurat session of 27 Oct (+15.4%) and the next day (+16.5%) form one panel cell of +45.7%; the break guard is applied per panel cell, so B2 excludes the name though neither session moved 35% (review M2 ADV-7).
- **Selection:** B2_ONLY names are somewhat less liquid (median roster liquidity percentile 0.44 vs 0.50 for COMMON; quartiles 0.22 / 0.78 vs 0.26 / 0.75), spread over every year (159–550 rows a year), median listing history 2,122 sessions. Market capitalisation was not used (no defensible as-of series for all names).
- B (release) vs B2 eligibility differs on 163 roster rows (the phantoms and the newly parsed events); B2 vs current A: 4,529 / 140.

### 3b. Labels (`continuation_20261209.py labels`; `labels_L2.csv.gz` content `ba7c5e26…`)

Independent H20 labels with the registered executable target: open of the first regular session after the origin to the close of the 20th regular session (regular = a weekday exchange file that is not a Muhurat-only session, `benchmark_verify_20261125.file_sessions`), plus the log multipliers of B2's applied split/bonus legs on sessions in (entry, exit]. Unresolved when the window holds an unconfirmed or quantity-inferred share change, a quote flip, an exchange-basis break, a demerger, capital reduction, consolidation or unresolved wording; rights and cash dividends are price moves (price-return target); terminal and missing bars kept as statuses.

**Validation on every frozen row before any new label was used:**

| | Rows |
|---|---|
| frozen rows (via the identity map) | 182,245 |
| both labels finite | 182,038 |
| agree within 1e-6 / 1e-3 | 181,789 / 181,791 (99.86%) |
| disagree | 247: 230 are rows labels-v2 itself classes UNRESOLVED (it kept the unadjusted frozen label across a documented share change); 17 on "clean" classes |
| L2 unresolved or unscored where labels-v2 is finite | 104: 86 demerger windows labels-v2 calls NO_EVENT, the rest unconfirmed / quantity-inferred share changes, 1 terminal (more conservative, judged correct by reviewer M2) |

The 17 were adjudicated against the ledger and the raw files: **labels-v2 is wrong on 15** (OPTOCIRCUI 2012 bonus 3:10, OMAXE 2013 bonus 10:39 and GMBREW 2016 bonus 1:4 documented and price-confirmed inside the window but not adjusted, 11 rows; TRENT bonus 1:2 ex 2026-06-04 adjusted twice, +0.41 where the economic return is about 0, 4 exposed rows); WIPRO 2019 keeps a bonus adjustment after its clock correction moved the exit before the ex-date; BRITANNIA 2018 keeps the old clock (CLOCK_UNRESOLVED_KEPT_V1). These are recorded, not edited: labels-v2 is a frozen registered artefact (15 of 95,893 scored rows, immaterial).

**New rows:** all 4,529 B2_ONLY rows resolved (SCORED); 2,245 on exposed origins. Terminal rows (98) and missing entry bars (6) carry no label, the same survivorship convention as labels-v2; they stay in every issuance denominator.

**Reviewer M2 reconstructed 85 labels independently** (all 17 disputed rows, 45 B2_ONLY rows stratified by year, 8 A_ONLY, 15 COMMON) and found no L2 error; entry and exit equal its own regular-session calendar on all 186,774 rows.

**Exposure:** every B2_ONLY row lies on a date and, mostly, an issuer that earlier research has read (the 407 exposed origins; the 499-store replays). The new labels are not an independent holdout; everything built on them is EXPLORATORY_HISTORICAL. Last origin 2026-10-19 (exit 2026-11-17): the 2 Nov reserve and every prospective outcome are outside.

### 3c. Feasibility (frozen into the experiment protocol before any new label value was examined)

| | Value |
|---|---|
| Exposed B2_ONLY rows, labelled | 2,245 (2.3% of the exposed B2 population) |
| Independent economic events / identities | 70 / 69 |
| Cohort gate (≥ 500 rows and ≥ 30 events) | passes |
| Planning MDE80, cohort pooled rank correlation | 0.33 (realistic IC 0.03–0.07): the cohort analysis is **descriptive** |
| Planning MDE80, primary policy contrast (from run 2's known per-origin top-20 variability, SD 2.26 pp) | 0.43 pp, against a useful margin of 0.20 pp |

## 4. Learner robustness (deliverable 5)

`tools/personal/robust_20261209.py` (`protocol | amend | diag | report`). Protocol `d6b053f6…` (07:46:27Z) fixed the plan, the four GBT configurations, the prediction-to-prediction comparisons and the choice rule before any fit. Amendment 1 `576e6bea…` (08:47:24Z): review M2 rebuilt B2 after 7 fits, all on scenarios B and Bfix3, whose inputs were unchanged (those 7 prediction files are pinned); no B2, Brun1 or A fit had run. No label enters any comparison here: every number is between two prediction vectors on the 407 exposed origins.

**Mechanics.** A1's learner (0.5 ridge + 0.5 HistGradientBoosting, refitted every 13 origins) has `early_stopping='auto'`, which switches on above 10,000 rows and holds out a random 10% chosen by `random_state=0`. Every one of the 22 fits (every refit block) ran the full 300 iterations: early stopping never stopped, so its only effect is to drop a seed-chosen 10% of the training rows. Refitting on identical inputs is deterministic (3,035 rows refitted, difference 0.0). The diagnostic's fits reproduce requalification run 2 bit for bit (STACK on A; STACK and C on B: 95,927 rows each, max difference 0.0).

**Median per-origin Spearman between two prediction vectors (exposed origins; mean top-20 overlap in brackets):**

| Comparison | STACK full | STACK ridge | STACK GBT | C full | C ridge | C GBT |
|---|---|---|---|---|---|---|
| Data: B vs Bfix3 (3 phantom cells; frozen-model scores move ≤ 1.9e-5 pp) | 0.903 (13.0) | **1.0000** (20.0) | 0.877 | 0.939 (14.7) | **1.0000** | 0.911 |
| Data: B vs Brun1 (review-M run-1 panel) | 0.894 (12.8) | 1.0000 | 0.862 | not fitted | | |
| Data: B vs B2 | 0.890 (12.9) | 0.9999 | 0.861 | 0.936 (14.4) | 0.9999 | 0.902 |
| Data: A vs B | 0.836 (10.8) | 0.991 | 0.787 | not fitted | | |
| Seed: ES0 vs ES1, same data B | **0.854** (11.4) | identical | 0.818 | **0.891** (12.8) | identical | 0.838 |
| Seed: ES0 vs ES2 / ES1 vs ES2 | 0.852 / 0.847 | | 0.818 / 0.813 | | | |
| Config: ES0 vs NOES (no holdout) | 0.865 (12.0) | | 0.827 | 0.908 (13.5) | | 0.863 |
| Refit responsiveness: previous vs new model on the new block (ES0 / NOES) | 0.800 / 0.822 | | | 0.859 / 0.890 | | |

Liquid and illiquid halves behave alike (liquid half 0.01–0.02 lower throughout); prediction dispersion is unchanged (ratios 0.97–1.03).

**What this shows.**
- **The ridge member is stable; all the refit instability is in the GBT member.** A correction that moves 653 feature rows by tiny amounts leaves the ridge ranking identical (Spearman 1.0000, top-20 20/20) and moves the GBT ranking to 0.877 (top-20 about 12.6 of 20).
- **Changing only the random seed moves the full learner more than any data correction tested except A vs B.** For STACK, ES0 vs ES1 is 0.854, B vs Bfix3 is 0.903, B vs B2 0.890. The GBT is chaotic in its inputs: any change, a seed or a 1e-5 feature change, reshuffles the trees. So the requalification run-2 contrast of two representations (A vs B, 0.836) contains a refit-noise component of about a seed change; this diagnostic cannot say how much of run 2's IC difference that is, since it reads no label (the labelled stability contrast is §5).
- **Turning early stopping off** changes the ranking about as much as a seed change (0.865) and does not make it more robust to data (0.909 vs 0.903): the holdout was not the source.

**Mechanical choice (frozen rule, `CON/robust/diag-report.json` `774cb834…`):**

| | S_data ES0 → NOES | S_run ES0 → NOES | 1 − S_seed | 0.5 (1 − S_data ES0) | Rule 1 NOES | Rule 2 SEED_BAG | Choice |
|---|---|---|---|---|---|---|---|
| STACK | 0.903 → 0.909 (+0.007 < 0.02) | 0.894 → 0.893 | 0.146 | 0.049 | fails | passes | SEED_BAG |
| C | 0.939 → 0.942 (+0.002) | n/a | 0.109 | 0.030 | fails | passes | SEED_BAG |

Notes on the rule (review Q3 A2): rule 2 is nearly vacuous here, because seed noise (0.146) is about three times the data sensitivity (0.049), so any reasonable threshold selects it. For C, which has no Brun1 fit, the code treats a missing S_run as passing rule 1's second clause (the text says "S_data only"; rule 1 fails on S_data anyway). When STACK and C disagree, the code applies NOES before SEED_BAG before NONE; the text says only "the same change for both if both qualify". Both points are moot here: both learners chose SEED_BAG.

**The single stability intervention is SEED_BAG:** the GBT member becomes the mean of five GBTs with `random_state` 0–4 (the ridge member and everything else unchanged). It was chosen from prediction-to-prediction stability alone, before any labelled evaluation, and is tested once in §5 (P_B2s − P_B2). No other intervention was tried; ridge-only was excluded in advance as a change of information content, not of stability.

## 5. The complete-policy experiment (deliverables 6, 7)

`tools/personal/exp_20261209.py` (`protocol | fit | amend | score`), output `CON/complete-policy/`. Grade **POST_HOC, EXPLORATORY_HISTORICAL**: all 407 evaluation origins are exposed and the new labels lie on dates and issuers earlier research has read. The design (policies, one candidate universe, top-20 rule, costs, endpoints, decision rules) is in the tool's docstring, frozen in the protocol.

**Sequence.**
1. **Protocol `d315c838…`** recorded at 10:37:55Z, before any fit that used a B2_ONLY label and before any statistic of a new policy. It embeds the feasibility counts (§3c) and the diagnostic's choice (SEED_BAG).
2. **Fit**, one attempt, 10:38–11:41Z: 186,634 rows. Predictions content `c4f0d4b1…` (file `a577725d…`).
3. **Amendment 1 `ce97e73f…`** (11:42:32Z). The first score attempt stopped at its own control assertion before computing anything. The assertion required run-2 predictions on more than 99% of all frozen rows, but run 2 predicts only on the 407 exposed origins (95,927 of 182,245 rows, a share of 0.526 by design). Checked without labels: on exposed origins they attach to 95,927 of 95,927. The assertion was restricted to exposed origins; nothing else changed.
4. **Score** at 11:42:49Z: `results.json` (`529d2fea…`).

**Control.** P_A reproduces run 2's mean IC exactly: STACK 0.05657, C 0.06387.

**Primary: paired per-origin net top-20 excess, P_B2 − P_A** (block bootstrap 26 / 4,000; round trip 0.43 pp × realised turnover):

| | Mean (pp) | 95% CI |
|---|---|---|
| STACK | **−0.285** | [−0.536, −0.038] |
| C | −0.059 | [−0.293, +0.269] |
| Decision | **NOT_DISTINGUISHABLE**. The rule needs both learners for IMPROVES or WORSENS; STACK alone is worse. **Usefulness not established:** the contrast cannot resolve effects smaller than about 0.4 pp (planning MDE80 0.43 pp; C's interval spans ±0.28 pp and contains +0.20). The interval covers time sampling only, not refit noise (below). | |
| Label-source sensitivity (L2 labels on every row) | STACK −0.301 [−0.548, −0.055]; C −0.052 [−0.290, +0.284]: same decision | |

**Secondary: where the difference comes from** (common-row IC, paired):

| Effect | STACK | C |
|---|---|---|
| 1. Representation (B2 features, same frozen population): P_B2m − P_A | −0.0076 [−0.0155, +0.0017] | +0.0010 [−0.0051, +0.0068] |
| 2. Population and new labels in training: P_B2 − P_B2m | −0.0028 [−0.0104, +0.0053] | −0.0004 [−0.0061, +0.0065] |
| 1 + 2: P_B2 − P_A | −0.0104 [−0.0159, −0.0036] | +0.0006 [−0.0054, +0.0077] |
| PRICE_RIDGE / MOM12_1, 1 + 2 | +0.0027 [−0.0008, +0.0056] / +0.0003 | |
| Cohort contribution to P_B2's IC (all rows − common rows) | +0.0022 [+0.0004, +0.0049] | +0.0014 [−0.0006, +0.0042] |
| *Net top-20 (pp), post hoc after review Q3:* representation, P_B2m − P_A | −0.272 [−0.579, +0.055] | +0.056 [−0.147, +0.305] |
| *Net top-20 (pp), post hoc:* population, P_B2 − P_B2m | −0.014 [−0.262, +0.241] | −0.115 [−0.330, +0.156] |

The net decomposition was added after review Q3 (`complete-policy/posthoc-net-decomposition.json`, same metric code). STACK's primary loss is almost entirely the representation step; the population step is unresolved on both learners (intervals about ±0.25 pp against an MDE of about 0.4 pp), not shown to be zero.

**Policies** (mean over 407 origins; IC on each policy's own labelled rows; net top-20 in pp):

| Policy | IC | Net top-20 | Turnover | B2_ONLY picks per origin | Coverage of the universe |
|---|---|---|---|---|---|
| P_A STACK / C | 0.0566 / 0.0639 | +0.59 / +0.63 | 0.55 / 0.49 | 0 | 0.977 |
| P_B2m STACK / C | 0.0492 / 0.0647 | +0.32 / +0.69 | 0.56 / 0.50 | 0 | 0.977 |
| P_B2 STACK / C | 0.0483 / 0.0658 | +0.31 / +0.57 | 0.57 / 0.50 | 0.43 / 0.46 | 0.999 |
| P_B2s STACK / C (seed bag) | 0.0494 / 0.0681 | +0.40 / +0.64 | 0.53 / 0.47 | 0.47 / 0.44 | 0.999 |
| MOM12_1 on A / B2 | 0.0314 / 0.0323 | **+0.94 / +0.91** | 0.15 | 0 / 1.23 | |
| V4 reference (frozen rows) | 0.0634 [0.0318, 0.0935] | | | | |

Other columns in the file, all similar across policies: downside (10th-percentile pick excess −8.09 to −9.02 pp for STACK and C, −11.4 for momentum; worst origin −7.1 to −13.7 pp), sector concentration 0.30–0.33, share of illiquid picks 0.51–0.53, unlabelled picks ≤ 0.02 per origin. STACK's MAE (mean of per-origin MAEs on each policy's own rows) is 8.34–8.36 pp for every policy; the matured median's 8.236 is the pooled benchmark on frozen rows, so the comparison is not like for like, and no median baseline was computed on B2 or B2_ONLY rows. On frozen rows: no point skill, unchanged. Momentum still has the best net top-20 of every policy, as in every earlier study (the learners' net minus momentum's is −0.30 to −0.61 pp, all intervals spanning 0).

**The B2_ONLY cohort** (2,245 labelled exposed rows, 70 economic events, 69 identities; frozen gate passed; **descriptive**):
- Pooled rank correlation of these rows within their origins: STACK 0.108 [0.029, 0.188], C 0.094 [0.002, 0.183] (event-cluster bootstrap). This is not compared with other rows by any test; the only formal comparison is the paired cohort contribution above (+0.0022 [+0.0004, +0.0049] for STACK).
- As a group they earned −0.78 pp [−2.04, +0.51] against the universe mean (event mean).
- Power: the frozen planning MDE was 0.33; the realised interval half-width (about 0.08) is narrower than the planning formula assumed, but events that share dates are not independent and 70 events over 407 exposed origins is a small, post hoc sample.
- Reading: **no evidence that these names are harder to rank**; nothing here resolves effects below about 0.4 pp. Including them makes about 0.45 of 20 picks per origin B2_ONLY.

**Stability intervention (P_B2s − P_B2, SEED_BAG, on the P_B2 population):**

| | IC | Net top-20 (pp) |
|---|---|---|
| STACK | +0.0011 [−0.0028, +0.0047] | +0.086 [−0.124, +0.273] |
| C | +0.0023 [−0.0014, +0.0051] | +0.064 [−0.113, +0.193] |
| Decision | **ADOPT_AS_RESEARCH_DEFAULT**: both IC lower bounds > −0.010 and both net lower bounds > −0.20 pp. Nothing registered or promoted. | |

This is **non-inferiority at a generous margin** (the IC bound is about 20% of the IC), not an improvement in prediction. The comparison is partly mechanical: P_B2s contains P_B2's single-seed GBT as one of its five members. The bag does not recover the A representation's STACK IC: P_B2s − P_A is −0.0071 [−0.0123, −0.0005] IC and −0.20 [−0.46, +0.06] pp net for STACK, +0.0042 [−0.0019, +0.0116] and +0.005 pp for C (post hoc, `posthoc-net-decomposition.json`). Selection bias is small: the intervention was chosen from prediction-to-prediction stability only, and labels were used once, in this test; but all 407 origins are exposed (POST_HOC).

**Post-hoc sensitivity: refit noise** (`tools/personal/posthoc_seed_noise_20261209.py run`, `complete-policy/posthoc-seed-noise.json` `94d9ce2f…`). Run after the results were read; changes no decision. It applies the experiment's metric code to the diagnostic's saved predictions, labels-v2, frozen rows, 407 origins.
- **Refits differing only in the GBT seed** differ by 0.0004–0.0054 in mean IC and by up to 0.15 pp in net top-20 (STACK on B: 0.0489 / 0.0512 / 0.0521; net +0.50 / +0.42 / +0.35 pp).
- **The net top-20 loss is not robust to refit noise:** −0.27 pp under ES0 but −0.13 [−0.45, +0.16] under NOES. The primary's bootstrap interval covers time sampling only, not refit noise.

**Post-hoc, after review Q3: A's own seed noise and a bag-vs-bag representation contrast** (`posthoc_seed_noise_20261209.py aseed`; `complete-policy/posthoc-aseed.json` `03a220ec…`). Two more STACK fits on A (GBT seeds 1, 2; `CON/robust/posthoc-preds/`), label-aware, changes no decision.

| STACK, 407 exposed origins | IC | Net top-20 (pp) |
|---|---|---|
| A, seed 0 (the registered draw; = run 2's STACK_A) / seed 1 / seed 2 | 0.0566 / 0.0524 / 0.0529 | +0.59 / +0.49 / +0.49 |
| A 3-seed bag / B 3-seed bag / Bfix3 3-seed bag | 0.0561 / 0.0533 / 0.0512 | +0.64 / +0.49 / +0.35 |
| B bag − A bag (paired) | −0.0028 [−0.0068, +0.0020] | −0.15 [−0.32, +0.00] |
| Bfix3 bag − A bag (paired) | −0.0050 [−0.0089, +0.0010] | −0.30 [−0.49, −0.10] |

- **About half of requalification run 2's STACK B − A IC difference is seed noise on both sides.** Run 2's figure is −0.0076 [−0.0133, −0.0001] (release §6).
  - Seed 0, the registered draw, is the highest of three A draws: 0.0566 against an A mean over seeds of 0.0540, and an A bag of 0.0561.
  - It is also the lowest of three B draws: 0.0489 against a B mean of 0.0507, and a B bag of 0.0533.
  - Seed 0 against seed 0 gives −0.0077; the mean over seeds gives −0.0033; the 3-seed bags give −0.0028 [−0.0068, +0.0020] (−0.0050 [−0.0089, +0.0010] on Bfix3).
  - The release's result is unchanged as recorded; this qualifies its reading.
- **The representation effect on STACK is not shown to be zero, and not shown to be a loss.** Its IC under bags is small and not distinguishable from zero. The net top-20 difference under the same bags stays −0.15 [−0.32, +0.00] pp (B) and −0.30 [−0.49, −0.10] pp (Bfix3; this interval excludes 0). The experiment's bagged B2 policy against the single, high A draw is −0.0071 [−0.0123, −0.0005] IC; a B2 bag against an A bag was not computed.
- **Net top-20 stays fragile even under 3-seed bags.** B and Bfix3, which differ by three panel cells, give −0.15 and −0.30 pp against A. A 0.15 pp swing from a three-cell correction means STACK's net top-20 differences of this size cannot be attributed confidently to representation.
- **C shows no representation effect** (common-row IC +0.0010 [−0.0051, +0.0068]). C has no A seed replicates; its own seed noise on B is 0.0666 / 0.0612 / 0.0662 IC (seeds 0–2; 3-seed bag 0.0666).
- Why STACK's point estimates are negative while C's are not was not tested. The loss function (absolute error on clipped returns vs a rank target) is one untested explanation among several (review Q3 M3).

**Bag stability against a data correction** (prediction-to-prediction, same file): B vs Bfix3, STACK full learner, single seed 0.9025 → 3-seed bag **0.9615** (mean top-20 overlap 15.6; 10th percentile 0.924). The bag also makes the ranking less sensitive to small input corrections, not only to the seed.

**Measured stability of the adopted intervention** (`posthoc_seed_noise_20261209.py bagfit | bagreport`; `CON/robust/posthoc-bag-stability.json` `a0d01033…`). Post hoc, prediction-to-prediction only, no label. Scenario B, frozen rows, 407 exposed origins. Two disjoint 3-seed bags of the GBT member (seeds 0–2 and 3–5), each beside the same ridge member (asserted identical across seeds). Seven extra fits were written to `CON/robust/posthoc-preds/`, never to the diagnostic's folder.

| Median per-origin Spearman (mean / minimum top-20 overlap) | STACK | C |
|---|---|---|
| single seed vs single seed (full learner) | 0.855 (11.6 / 4) | 0.891 (12.9 / 7) |
| 3-seed bag vs disjoint 3-seed bag (full learner) | **0.946** (14.8 / 8) | **0.960** (15.5 / 10) |
| GBT member: single, then 3-bag measured; 3-bag predicted by Spearman–Brown from single | 0.822 → 0.929; predicted 0.933 | 0.839 → 0.939; predicted 0.940 |
| GBT member, 5-seed bag (adopted), projected | 0.959 | 0.963 |
| 10th-percentile origin, full learner: single → 3-bag | 0.741 → 0.892 | 0.826 → 0.932 |

Averaging seeds removes most of the refit noise without losing IC or net top-20. Spearman–Brown predicts the measured 3-bag value within 0.004, so the 5-seed projection is credible, but it is a projection, not a measurement. The cost is five GBT fits per refit instead of one.

## 6. Recommendation (deliverable 8)

Nothing is registered or promoted, and no registered method changes. This directive does not authorise either.

1. **Registered methods: unchanged.** STACK_FWD v1/v2 and REV_FWD keep their single-seed learners and A representation. Nothing here justifies an amendment: the evidence is post hoc, on exposed history, and shows no predictive gain.
2. **Research default from now on: the 5-seed GBT bag** (ADOPT_AS_RESEARCH_DEFAULT) for any research fit of STACK or C. It costs five GBT fits per refit.
   - Comparisons between learners, representations or populations should be made with bagged fits, or with seed replicates on both sides.
   - As a heuristic (from three seeds per cell), do not read a single-seed net top-20 difference below about 0.3 pp, or an IC difference below about 0.005, as an effect. Seed changes alone produced up to 0.0054 IC and 0.15 pp net, and a three-cell data correction under bags 0.15 pp net (§5).
3. **B2 stays the research price representation** where corrected prices matter: it has the documented ledger, no phantom breaks and its own labels. It is not adopted for ranking on economic grounds: no policy gain was shown (Q1). The B2_ONLY names may be included in research populations (no evidence they are harder to rank); there is no evidence that including them helps.
4. **The release's reading of requalification run 2 is qualified, not rewritten.** Its STACK B − A IC difference (−0.0076) stands as recorded. About half of it is seed noise on both sides: seed 0 was the highest A draw and the lowest B draw. Under 3-seed bags the IC difference is −0.003 to −0.005, not distinguishable from zero, but the net top-20 difference stays −0.15 to −0.30 pp. A STACK representation loss is neither shown nor excluded.
5. **Momentum (12-1)** still has the best net top-20 of every policy tested. The learners' IC point estimates (0.057 / 0.064) exceed momentum's (0.031), but the increment over momentum is not established here or in earlier studies. Momentum's net top-20 lead is also unchanged from every earlier study.
6. **Owner decisions** (none taken here):
   - (a) whether any future registration should use a seed-bagged GBT;
   - (b) whether a prospective record for B2-based research rankings is wanted (not recommended on this evidence);
   - (c) the public push of these local commits;
   - (d) the off-device backup destination.

## 7. Snapshots (deliverable 9)

`tools/personal/snapshot_b2_20261209.py run` → `CON/snapshot-b2/2026-12-08__20261209T114440Z/` (manifest `36a76a66…`; snapshot content `ab386e7b…`, file `826dc526…`, gzip without mtime). This is an isolated RECONSTRUCTED_RESEARCH_SNAPSHOT on B2: never under `research-snapshots/`, never served, registered or counted. It uses the same cutoff (8 Dec) and live roster (240 names) as the operational-compatible snapshot `2026-12-08__20261208T231247Z`, so no new market information enters the comparison. No 9 Dec exchange file had arrived, so `2026-12-08__20261208T231247Z` remains the latest operational-compatible snapshot; no 9 Dec cutoff snapshot was built.

**Attribution ladder at the live cutoff** (Spearman / top-20 overlap among the 209 names both rank; one fit per step on every label matured by the cutoff):

| Step | STACK | C |
|---|---|---|
| Parity: S0 (A model, A features) vs the operational snapshot | **1.000 / 20** | **1.000 / 20** |
| Seed noise: S0 vs S0 with GBT seed 1 | 0.790 / 13 | 0.838 / 12 |
| Representation at inference: S0 → S1 (A model, B2 live features) | 0.959 / 18 | 0.967 / 17 |
| Representation in training: S1 → S2 (B2 model, frozen population) | 0.786 / 9 | 0.837 / 12 |
| Training population: S2 → S3 (B2 population, new labels) | 0.681 / 11 | 0.826 / 14 |
| Total S0 → S3 | 0.699 / 10 | 0.776 / 12 |
| Stability intervention S3 → S4 (5-seed bag) | 0.861 / 15 | 0.926 / 16 |
| MOM12_1 feature, A vs B2 | 0.987 / 19 | |

- **At one cutoff, one single-seed ranking cannot attribute a difference.** The training steps are of the same order as a seed change. For C the population step (0.826) is within the seed draw (0.838). For STACK it exceeds it (0.681 vs 0.790), but that is one draw, and adding rows also changes the seed-chosen early-stopping holdout, so a population step is not a pure single change. The historical experiment (§5) is the evidence; the ladder is not.
- **The inference-side representation change is small** (0.96–0.97): B2 features fed to the A model.
- **Population:** B2 ranks 213 names and the operational snapshot 209. LICI, CAMS, CUPID and TDPOWERSYS are B2-eligible (no phantom break) and would be ranked; the operational snapshot withholds them as outside the training population. They keep the operational `support_class`, computed on A; their support under B2 was not re-evaluated. No name ranked operationally is withheld by B2.
- **Served columns** (research file only): percentiles among B2-ranked names from S4, a consensus, C-vs-STACK disagreement, and per-name seed sensitivity. Point, probability and ranges are carried from the operational snapshot (no model beats the matured median; no calibrated probability).

## 8. Isolation, readiness, reviews, verification, preservation (deliverables 10, 11)

### 8a. Isolation (end-of-work check, 9 Dec evening)

- **Protected research folders.** `research_snapshot.journal_fingerprint()` was hashed at 13:28 IST (`CON/fingerprint-before.json`) and again after all computation: **every one of the 9 is unchanged**. They are the shadow, range-iv-shadow, stack-fwd, rev-fwd and stack-fwd-v2 journals, agg-all-signals-a1, rank-obj-a1, liquid250-benchmark-20261125 and benchmark-verify-20261125.
- **Folder listings unchanged:** `research-snapshots/` (no generation published; the B2 snapshot lives only under `CON/snapshot-b2/`), the exchange bhavcopy and PR folders (no bulk acquisition; no 9 Dec file fetched), and `history-generations/`.
- **Pinned files equal HEAD:**

| File | Hash |
|---|---|
| `model_input_gate.py` | `4e3be8e4` |
| `stack_live_inputs.py` | `5606efbf` |
| `breadth_reference.py` | `a107e228` |
| `stack_population.py` | `5950f983` |
| `panelfeat.py` | `608a1e4d` |
| `bhavpanel.py` | `db743883` |
| `rev_coverage.py` | `de728a6e` |
| `price_reference_20261209.py` | `1095b65a` |

  `panel_B.npz` `cf08bb40…` and requalification runs 1 and 2 are untouched.
- **Every research write is guarded.** Each patched A1 feature build asserts that its output stays under `CON` (the isolation assert in `continuation_20261209.stage_features` and `snapshot_b2_20261209.live_features`). Nothing was written where a registered reader looks.
- **The one shared-file write was mine.** `nse-holidays.json` was rewritten at 13:25 IST by `nse_calendar_sync.py` with unchanged content (2027 not yet published; reviewer O advisory A1).
- **Scheduler.** LaunchAgent `com.trendradar.weekly-refresh` is loaded and idle. No lock files are held. Heavy fits ran under `nice 5`; the last finished at 18:28 IST Wednesday, 48 hours before the natural run.

### 8b. Reviews (independent, fresh context; implementer ≠ reviewer)

| Review | Scope | Verdict | Disposition |
|---|---|---|---|
| **O** (operational isolation) | research writes vs registered readers, locks, CPU and memory near Friday, shared files, the calendar write | PASS_WITH_RESIDUALS, no mandatory finding | A1: calendar write attributed (above). A2: the diagnostic code was not edited while it ran (amendment instead). A3: isolation assert added. A4: tools and tests committed before Fri 16:00 (backend count changes). A5: Friday checklist (§8d) |
| **M2** (market data, labels) | B2 ledger, chain, oracle, labels L2 (85 labels reconstructed independently) | PASS_WITH_RESIDUALS, then delta **PASS** | M2-1 (share volume) fixed. ADV-1/2/3 fixed. ADV-4 to ADV-10 and the VEDL volume-k advisory disclosed in §1 |
| **Q3** (quantitative methodology) | diagnostic and choice rule, experiment joins, labels, inference and decision rules, amendment 1, post-hoc analyses, snapshot ladder, conclusions | **PASS** (after two delta rounds). Round 1 PASS_WITH_RESIDUALS: no numeric, join or decision-rule defect (every primary number, the joins, labels, top-20/turnover/net and both amendments recomputed independently); mandatory wording M1–M4 (usefulness overstated, a false "every B below every A", an untested loss-function claim, cohort overstatement) fixed; post-hoc A seed replicates added for M2; A3 pre-amendment source archived (hash `c535ae43…` verified). Round 2: N1 (seed noise is on both sides, not A's draw), N2 (report net top-20 under bags and the B2-bag vs single-A contrast, not IC alone), N3 (no learner-vs-momentum IC claim) fixed. Round 3: PASS | all mandatory items fixed |

### 8c. Verification

- **Backend: 4,585 / 4,585** (`tools/verify_backend_suite.py --output` outside the repo, in the session scratchpad `verify-backend-20261209-cont/`).
  - Every collected test executed: none missing, unexpected or duplicated.
  - All 4 isolated groups exited 0; 0 failures, 0 errors, 0 skips.
  - App source was unchanged during the run.
  - The count rises from 4,548 by the 37 tests of `backend/tests/test_continuation_20261209.py`. They cover the B2 parser and ledger rules (including review M2's fixtures), the chain (quote flips, missing sessions, truncated splits, the open-gap rule), unquoted-comma Bc files, share-adjusted volume, the experiment's frozen decision rule, and the snapshot seed bag (seeded GBTs differ; the bag is their mean beside one ridge).
- **Frontend: not re-run, 33 / 33 at the release.** No frontend source changed: `frontend/next-env.d.ts` and `tsconfig.tsbuildinfo` are build artefacts modified before this work.
- **Shared code:** none changed. Every continuation tool is a new file under `tools/personal/`; no registered tool imports them.

### 8d. Friday 11 Dec 18:30 IST

Nothing here has happened; nothing is certified in advance. The release's checklist (`RELEASE_20261209.md` §10b) applies unchanged. This continuation changes no registered input, so it adds only:
- **`git status`** must show no pinned file modified and no continuation tool under a registered path. The continuation tools are new files under `tools/personal/` that no registered tool imports.
- **No research generation.** `research-snapshots/` must list the same generations as above plus only what the Friday chain itself writes.
- **Leave the Friday run alone.** Run no continuation stage after Fri 16:00 IST until the chain reports COMPLETE.

### 8e. Preservation

- **Local backup:** `private_backup.py snapshot` → `backups/private-store/20261209T130858Z`. It holds 125,339 files with 0 hash mismatches and includes all of `CON`. `restore-test`: all 22 artefact families restored and usable (`all_ok: true`, exit 0).
- **Off-device: BLOCKED.** `/Volumes` holds only the system disk; no destination has been authorised.
- **Git:** local commits only (below). Nothing was pushed.
