# Continuation, 9 December 2026: complete-population forecasting and learner robustness

Directive: "TRENDRADAR — COMPLETE-POPULATION FORECASTING, LEARNER ROBUSTNESS AND PROSPECTIVE RELEASE PROTECTION DIRECTIVE" (owner, Wed 9 Dec 2026). It continues the release of the same day (`docs/forecasting/release-20261209/RELEASE_20261209.md`, "the release"). Everything here is research: no registered study, journal, pinned file or served snapshot was changed, nothing was registered or promoted, and nothing was pushed.

`RES` = `~/Library/Application Support/TrendRadar/private-data/research`; this work's outputs are under `RES/continuation-20261209/` (`CON`).

The two questions, and the short answers (detail in §§1-8):

| Question | Answer |
|---|---|
| Does recovering the previously excluded population create useful predictive or economic opportunities? | __Q1__ |
| Can a more stable configuration be obtained without sacrificing genuine predictive information? | __Q2__ |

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

__DIAG__

## 5. The complete-policy experiment (deliverables 6, 7)

__EXP__

## 6. Recommendation (deliverable 8)

__REC__

## 7. Snapshots (deliverable 9)

__SNAP__

## 8. Isolation, readiness, reviews, verification, preservation (deliverables 10, 11)

__REV__
