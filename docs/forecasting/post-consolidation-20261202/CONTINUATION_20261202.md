# Post-consolidation continuation · 2 Dec 2026 (12:33–, IST)

**Scope:** the owner's post-consolidation directive (data rehabilitation, forecast robustness, autonomous operations, scientific acceptance).

**Status of the history:** everything historical here is EXPLORATORY_HISTORICAL. The 407 benchmark origins were exposed to earlier research.

**Unchanged:** the five registered prospective contracts (code, journals, windows); the 95% scan guard; the frozen legacy_v1 kernel.

**Machine-readable companions (this folder):**
- `ops_state_machine.md`
- `results_summary.json` (aggregates only)

## 1. Starting state (verified, 12:33 IST)

| Item | State |
|---|---|
| Git | HEAD `860ad70` on `wip/state-20261126`, one commit ahead of the fork, unpushed. Working tree clean apart from 10 old `backend/tmp*` folders. |
| Disk / RAM / CPU | 111 GiB free (59 GiB in the morning; the difference is system-side, not this work), 16 GiB, 10 cores. |
| Scheduler | Loaded; next Fri 4 Dec 18:30. |
| Processes | No TrendRadar process running. |
| Reported 4,249 / 33 / 646 / 20 / 111 / 24 / 95,893 | Each reconciled against its receipt in `consolidation-20261202` (backend completeness JSON, frontend ledger, mutation output, crosswalk JSON, evidence receipt). |

## 2. Preservation (Workstream A)

**Local versioned backup:** `tools/personal/private_backup.py snapshot` → `backups/private-store/20261202T070419Z`.
- Contents: 78,389 files, 9.85 GB (APFS clone copy), per-file SHA-256 manifest, 0 mismatches against the live store.
- **Restore test** (`restore-test`): a sample of each of 22 artifact families was restored into a disposable folder. Every hash matched and every file was usable: zips open, SQLite passes its integrity check, the frozen model's hash equals its filename, journals parse. The REV_FWD and STACK_FWD_v2 journals do not exist yet, because those studies have never issued.

**Off-device backup: BLOCKED.**
- No external drive is mounted (`/Volumes` holds only the system volume).
- iCloud Drive exists, but the owner has never authorised it for private financial data, and the standing rules forbid transferring private data to an unauthorised service.
- `private_backup.py offdevice /Volumes/<drive>/…` is ready and refuses any other destination.

**Public push:** not done. The fork is public, so any push needs its own review and authorisation.

## 3. Autonomous weekly operations (Workstream B; owner authorisation in this directive)

See `ops_state_machine.md`. In summary:

| Piece | Behaviour |
|---|---|
| Weekly state | `tools/personal/weekly_state.py` derives each study's state for an origin **from its own journal** (never from a receipt): PROSPECTIVE, WRITTEN_NOT_PROSPECTIVE, PARTIAL, PENDING, MISSED or PARTIAL_MISSED. |
| Per-study windows (verified in code) | DIST_RISK_v1: entry open − 45 min. RANGE_IV_v1, STACK_FWD_v1/v2: before the next regular open. REV_FWD_v1: snapshot and issue before the next open. |
| Scheduled job | `scheduled_refresh.py`: after the bounded refresh loop **releases the refresh lock**, `emit_stage` runs the existing `weekly_emits.py run --wait` (one process group) for every emit study still PENDING, whatever DIST's outcome. A Saturday or login run where DIST is already recorded runs only the pending emits. No round starts after open − 40 min. |
| LaunchAgent | Reinstalled: Fri 18:30 + **Sat 10:00** recovery slot + **RunAtLoad**. launchd runs a slot that fell during sleep at the next wake. It does **not** wake the Mac (`pmset` scheduling needs administrator rights, not available here) and does not replay a slot missed while powered off; RunAtLoad covers the next login. `caffeinate -i` keeps an idle Mac awake only while a job is running. |
| Residuals closed | (1) Process-group termination (`procgroup.py`): timeout or exception → SIGTERM then SIGKILL the group; a real grandchild test proves no write after cancellation. (2) Retries bounded by ATTEMPT_STARTED. (3) Per-attempt cap; TIMEOUT retryable. (4) Stale status ignored. (5) Rows with a missing volume purged like missing closes. (6) An HTTP 429 / rate-limit response stops recovery at once (PROVIDER_RATE_LIMITED, exit 3, the scheduler retries later). (7) Names whose newest valid close is older than the expected session are **excluded** from scoring, so they count against the unchanged 95% guard instead of being scored on stale data. (8) Locks are non-blocking everywhere: the emit chain runs only after the refresh lock is released and refuses while it is held. |
| Verification | Disposable roots, deterministic clock, fake processes; 16 weekly-ops tests plus the earlier 46. Mutation: 11/11 new mutants killed. |
| Natural run | Simulated readiness only. The first natural run is Fri 4 Dec 18:30. |

**Incident during implementation (12:39 IST).** After I moved the refresh call from `subprocess.run` to a process-group runner, an existing test that faked `subprocess.run` reached the **real** `./trendradar refresh`.

| Effect | Outcome |
|---|---|
| Frozen downloader | Wrote provider rows into the v1 scan database before the test was stopped. |
| Not reached | No recovery, scoring or publication; `sync-status` and the scheduler log unchanged; registered journals unchanged (mtimes 25 Nov). |
| Residue | Possibly provisional 2 Dec bars in the scan database. Friday's scan overwrites them, and the app serves the published generation, not that database. |
| Fix | `_refresh` / `_run_emits` / `subprocess_runner` now refuse to run under pytest unless replaced, and every scheduler test patches them. |

## 4. The information store (Workstream C)

### 4.1 Provider history generations

`tools/personal/history_generation.py`: staged fetch → validation → atomic symlink publication. Earlier generations are kept.

| Rule | Detail |
|---|---|
| Provisional bars | Rows after the expected session are dropped. |
| Data quality | Duplicates removed; a bar without a valid close **or volume** is invalid. |
| Gate | ^NSEI must have a valid close on the expected session (no exchange substitute for an index), and ≥ 95% of **every equity the generation holds** must reach it. |
| Worse series | A fresh series worse than the held one is kept as STALE_KEPT. |
| Exchange fills | Only for a provider-omitted or close-less regular session, only if the exchange has the row, the previous provider close equals the exchange close (\\|ratio − 1\\| < 1e-4), and there is no corporate-action ex-date that day. Each fill is recorded. Equivalence was checked on 27 Nov, 30 Nov and 1 Dec: raw provider Close = exchange CLOSE for 99.8–100% of symbols. |

**Defects found while building it:**
- `history_backfill`'s universe was the **last scan export**, i.e. only stocks the last scan scored. The failed 27 Nov scan silently dropped the truncated batch (LICI, LENSKART…) from every later history refresh; a new `--universe configured` option fixes this.
- `refresh_all.last_bar()` counted a NaN-close row as current; it now requires a valid close.
- My own first coverage denominator counted only fetched equities, so a fetch that had stopped after 178 series qualified. That generation (`…072101Z-euimtghx`) carries a `QUALIFICATION_CORRECTION.json`; the gate and a regression test were fixed.

**Published:** `2026-12-01__20261202T074702Z-xax3397u`.
- 500/500 configured equities fetched; 498 reach 1 Dec (ICICIPRULI renamed, JBCHEPHARM dead ticker).
- 188 exchange fills, all for Yahoo's persistent omission of 1 Dec for many symbols; 0 conflicts; no provisional bar.
- The pre-generation mixed store is kept as `legacy-20261202T072101Z` (and in the backup).
- The Friday refresh's history step now publishes a generation or keeps the last good one (status STALE, which the scheduler retries).

**Source-to-consumer map:**

| Consumer | What it reads from `history-max` |
|---|---|
| DIST_RISK_v1 (`shadow_run`) | Per-stock provider series through `longhist.load_store`, the ^NSEI close calendar, manifest fetch times, the price-basis sidecar |
| A1 / STACK_FWD v1/v2, REV_FWD, research snapshot | The ^NSEI calendar and the provider symbol set only; price features come from **exchange** files |
| RANGE_IV_v1 | Nothing (exchange files + trading calendar) |
| Stock page charts | Through `TR_PRICE_STORE`; the symlink is transparent |

### 4.2 Filing-selection repair (owner-authorised, bounded)

- **Acquisition:** the 181 issuer-periods whose earlier-public standalone filing was never collected, during a window covering a benchmark origin, map to exactly 185 standalone documents. They were fetched with the collector's own conduct into a **separate** store (`nse-results-docs-repair-20261202/`, own manifest). The original store and `records.json.gz` are untouched.
- **Parsing:** 170 documents parsed, 166 usable.
- **Measured impact** (`filing-repair-20261202/impact.json`): A1 EARNINGS features differ on **1,377 grid rows**, of which **1,042** are exposed benchmark rows (**1.09%** of 95,927), across 176 origins. By year: 2018 335, 2019 660, 2020 320, 2021 36, 2023–26 26.
  - Cells: 2,516 newly available, 1,335 revised, **1,684 newly missing**.
  - *The first computation indexed today's identity table with frozen issuer ids and understated the impact about 3.4× (457 / 303 / 0.32%). The independent data-integrity review caught it; the tool now maps through `stack_fwd.map_frozen_ids` (asserted bijective) and A1's own ticker convention, and reproduces the reviewer's independent recomputation exactly.*
  - The newly missing cells are a construction interaction: once the earlier standalone filing is known, `quarter_features` uses that basis and loses year-on-year comparability. A basis-continuity rule would be a new feature version.
- **Verdict:** the defect is bounded precisely (1.1% of benchmark rows, 8% of 2019 origins' rows). It is not material to any conclusion, because the EARNINGS family is FUTILE and its features are 8 of 53. No frozen experiment was rewritten.
- **Reproducibility:** the target selection and the fetch are tracked stages of `filing_repair_20261202.py` (`targets` / `fetch` / `impact`).

### 4.3 Market-capitalisation repair

`mcap_rehab_20261202.py`, on the 30,320 rows where the exchange's own MCAP exists (2024-02 to 2026-10). Corrected cap = raw exchange close × period-end shares × split/bonus multiplier from the exchange PR files; an entitlement action leaves it unknown and is not guessed.

| Measure | Old proxy | Corrected |
|---|---|---|
| Coverage | — | 99.6% (108 rows unknown because of entitlement actions) |
| Median absolute error | 0.063% | **0.003%** |
| Rows with error > 5% | 8.0% | **3.5%** |
| Median rank agreement per origin | 0.983 | 0.983 |

*The corrected figures use the shared ex-date parser. The exchange's corporate-action files switched to ISO dates on 13 Oct 2025, and the first run missed 70 rows' events.*

What remains is issuance/buybacks after the period end (39% of that stratum still exceeds 5%) and unit/identity errors in the filed share counts. Neither can be reconstructed before the exchange MCAP file begins (2024-02).

### 4.4 Identity

- **Within a frozen issuance:** issuer ids are renumbered when listings appear; between the 25 Nov and 2 Dec builds, 141,591 ids moved. The vintage comparison therefore joins on the **frozen key** (origin × frozen issuer id), via `stack_fwd.map_frozen_ids` on the current panel. The 25 Nov build was verified to be on the frozen numbering (its labels equal the frozen labels on 182,245/182,245 rows). The join is bijective: all 182,245 rows matched, keys unique, and the only unmatched rows are live origins.
- **Live origins:** they have no frozen key and are joined by symbol inside one session only, with one-to-one maps asserted.
- **Symbols are not historical identities:** renames, reuse, mergers and delistings go through the exchange identity streams and frozen tags.
- **Positional attachments:** SHP/TCN/GRU are confirmed. The grid is sorted by issuer id within every origin, and a within-origin shuffle drops TCN's IC from 0.029 to 0.005.

## 5. Missing information is not adverse evidence (Workstream D)

**D1, attribution.** In the 1 Dec snapshot, 25 names have ≥ 20 of 53 features missing:
- 6 are **ETFs** (INF ISINs: SILVERBEES, GOLDBEES, NIFTYBEES, LIQUIDBEES, LIQUIDCASE, LIQUID1);
- 19 are companies outside today's 499-name provider store and static sector table.

For all 25, the EARNINGS, ANNOUNCEMENTS, INSIDER and ORDERS families are missing in their entirety. This is **implementation-induced**: `agg_all_signals_a1` computes those families only for store symbols. Price features are complete.

**D2, interventions** (frozen STACK model and C, current origin, `missingness-d2/results.json`):

| Test | Finding |
|---|---|
| Frozen ridge coefficients | The store-only indicators carry a **joint −0.44 pp**. ANNOUNCEMENTS, INSIDER and ORDERS are collinear, so only their sum is identified. The median feature-rank coefficient is 0.02 pp. |
| Direct masking of the store-only pattern on fully supported names (everyone else fixed) | Percentile change: C −0.15 (35% fall more than 20 points); STACK ridge −0.51 (89%); STACK GBT **+0.16**; STACK as a whole +0.09. STACK's two members respond in opposite directions. *(The first run also masked SECTOR, which is never wholly missing in practice; corrected after the independent review.)* |
| Indirect masking (half the names masked, ranks recomputed) | Gap between masked and unmasked names: C 0.14, STACK 0.05, STACK ridge 0.50. |
| The 25 actual low-support rows with the indicators switched off | Mean percentile: C 0.16 → 0.25; STACK 0.26 → 0.33. The indicators explain part of the low placement, not all. |
| History: mean realised-return rank | Store-missing rows: 0.42–0.48 in 2019–24 (pooled 0.453 [0.436, 0.466]) and 0.503 [0.452, 0.563] in 2025–26; present rows about 0.51. Store membership is **today's** list, so a survivorship look-ahead is the likely mechanism. **The independent review found the 2025–26 contrast suggestive, not conclusive:** the CIs overlap, there are only 94 late origins with about 14 store-missing rows each, and 2019–24 store-missing issuers still listed after mid-2025 also realised 0.436, so genuine underperformance of small or new names is not excluded. |

**This changes the scientific picture.** Source: `missingness-d2/ic_by_support_per_origin.csv` and `ic_by_support_summary.json`, generated by the tracked `tools/personal/missingness_ic_support.py`.

| Model | Headline IC | Store-present rows only | Store-missing names at the median |
|---|---|---|---|
| C | 0.0620 | **0.0441** | 0.0433 |
| STACK | 0.0518 | **0.0406** | 0.0391 |
| 12-1 momentum | 0.0314 | 0.0329 | 0.0297 |

- On store-present rows, C − STACK is +0.0035 [−0.007, +0.012]. STACK − momentum is +0.008 [−0.021, +0.043] and C − momentum +0.011 [−0.021, +0.047]: neither learned model is distinguishable from momentum.
- In 2025–26: STACK 0.008–0.010, C 0.023, momentum 0.024.
- **Store-present rows are not the unbiased truth either.** Present rows are also conditioned on today's survival, and truncating losers biases price-signal ICs down. The honest statement is a **bracket: comparable-population ranking IC about 0.04–0.06.**
- **Decomposition of C's 0.062:**
  - re-centring the store-missing group at the median while keeping its internal order gives 0.0514, so the **level channel** is about 0.011;
  - shuffling the group's internal order while keeping its level gives 0.0533, so the **within-group channel** is about 0.009.
  - The level channel is the mis-calibrated one (realised 0.46 vs predicted 0.28). Whether the within-group order (IC 0.11) is look-ahead or real is **not isolated**.
- **The models' placement of these rows is systematically miscalibrated:** STACK puts store-missing rows at mean percentile 0.33 and C at 0.28, against a realised 0.46; in 2025–26, 0.27 against 0.51.

**D3, serving policy** (implemented in `research_snapshot.py` and on the stock page):
- `consensus_pct_served` ranks only FULL and PARTIAL names, re-ranked among themselves.
- LOW_SUPPORT names are **WITHHELD**, with the reason shown and **no model score of any kind**; ETFs are NOT_APPLICABLE.
- Raw model percentiles stay in the private file for audit only.
- Historical performance under the policy: coverage 88.6% of rows, C IC 0.044 on the covered rows (neutralising instead of withholding: 100% coverage, IC 0.043).
- Withholding is preferred because the within-group order is informative but the group's level is not.

**The registered studies are unchanged.** STACK_FWD v1/v2 use the same features, so their prospective IC should be read against ~0.04, not 0.052.

## 6. Model vintage and reproducibility (Workstream E)

`vintage-factorial/results.json`, comparing the actual 25 Nov and 2 Dec builds:

**Difference manifest** (all 182,245 frozen-key rows):
- labels: 0 differences;
- features: **4,537 EARNINGS cells newly available**, none newly missing, none revised, across 599 origins from 2012;
- cause: a **source-acquisition change**. Older filings acquired after 25 Nov enter history at their original publication time.

**Factorial** (arm A is now computed by the script: 0.0 max difference on all 241 recorded forecasts):

| Arm | Spearman vs A | Notes |
|---|---|---|
| B: frozen model on the 2 Dec features at 20 Nov | 1.0 | Max diff 0.0. No inference-vintage effect. |
| C: refit on the original 25 Nov features | 1.0 | Max diff 0.0; ridge coefficients identical; **pickle bytes differ**. Training is deterministic; byte equality is the wrong reproducibility test. |
| D: refit on the 2 Dec features | 0.79 | Top-20 13/20. Ridge part 0.99993 (max 0.002 pp); **GBT part 0.80**. |
| E: frozen model on 27 Nov / 30 Nov / 1 Dec vs 20 Nov | 0.63 / 0.53 / 0.56 | New market information over 1–2 weeks. |

**Conclusion:**
- The STACK refit instability comes entirely from the absolute-loss GBT reacting to a 0.05% change in training-input availability. It is not environment, nondeterminism or new information.
- The refit-induced change is about half the size of 1–2 weeks of genuine new market information.
- Smallest effective correction, reported but not applied to any frozen method: a STACK-class research model whose GBT is regularised or bagged, or a ridge-only member. The registered STACK_FWD_v1 refit rule is unchanged; its evaluation should be read as the IC of a re-estimated model family.

**Reproducibility contract:** every model the snapshot fits now carries a `model_card` with:
- features, labels and identity map;
- source vintages (earnings, announcements, history generation, sector table);
- hashes of every imported implementation module;
- seeds and runtime versions;
- the fit cutoff and artifact hash;
- a **prediction fingerprint at 1e-9**, which is the stated tolerance criterion.

## 7. Recent matured labels (Workstream F)

`label-extension-20261202/receipt.json` (version LIQ250_EXT_20261202; the 407-origin benchmark is unchanged):

| Origin | Exit | Status | Role |
|---|---|---|---|
| 2026-10-26 | 25 Nov | MATURED, 240/240 resolved | EXPOSED: inspected on 26 Nov |
| 2026-11-02 | **2 Dec** | NOT matured | — |
| 2026-11-09, 11-16, 11-23, 11-30 | 9, 15, 22, 29 Dec | NOT matured | — |

**Correction to the consolidation report:** it said 2 Nov matures at the 1 Dec close. The exchange calendar puts its 20th session on 2 Dec. **No unexposed matured observation exists.** The extension is labelled with the RANGE_IV_v1 scorer, equivalent to v2's price return on ordinary windows (flagged EXT_SCORER, never pooled silently with v2), and no statistic was computed on it.

## 8. Methodological qualifications (Workstream G; `consolidation-20261202/qualifications.json`)

| Qualification | Resolution |
|---|---|
| Positional attachment | Confirmed (section 4.4). |
| Label-resolution classes | With UNRESOLVED and GENUINE treated as unresolved, gross top-20 is momentum 1.14 pp (observed-extreme scenarios 0.93–1.47), C 0.75 (0.67–0.89), STACK 0.73. The ordering is unchanged. The "bounds" in the consolidation report are **observed-extreme scenarios, not guaranteed bounds**: a delisting can lie outside them. |
| Past-only regime terciles | The same pattern holds: C's IC is 0.097 in high-dispersion regimes vs 0.041 in low. |
| Information ceiling | Restated as 0.052–0.068 (quadrature) in the consolidation report. |
| TRADE_STRUCTURE_A1 | Qualifications appended to its receipt (placebo did not govern the decision; inputs not hash-bound; non-atomic outputs). Its result is unchanged. |

## 9. One rehabilitation experiment: NOSURV_C_A1 (protocol `21580193…`, frozen first, run once)

**Mechanism:** C with the six missing-indicator columns removed, which removes the **indicator** channel identified in D2. It is **not** free of survivorship: rank-0 inputs still let the GBT recover missingness, and a level penalty remains. Everything else is identical.

**Governing control:** machinery reproduction of C, which was exact (0.0).

| Measure | Result |
|---|---|
| Primary: IC on store-present rows | 0.0458 vs C 0.0441; difference +0.0017 [−0.0022, +0.0059]; one-sided lower bound −0.0016 > −0.010 → **NON_INFERIOR** |
| Full-population IC | 0.0616 vs 0.0620 |
| IC within the store-missing group | 0.124 vs 0.120 |
| Placement of store-missing rows | 0.36 vs C 0.28, against a realised 0.46; in 2025–26, 0.38 vs 0.51 |

**Reading:**
- Removing the indicators costs nothing on supported names and halves part of the misplacement, but does not calibrate it; other correlated inputs still carry the penalty. Withholding therefore remains the serving policy.
- NOSURV_C is the better-specified exploratory challenger: same IC, smaller survivorship channel. It is **not promoted** and not registered.
- **Caveats (independent review):**
  - the protocol was frozen in the same second the run started (formally first);
  - the hypothesis came from the same exposed outcomes;
  - a 0.010 margin, 23% of the IC, makes NON_INFERIOR easy to reach.

  Read it as an engineering equivalence check, not evidence of improvement.

**Other fitting:** none. Everything else came from reconciliation, frozen-model sensitivity and saved predictions.

## 10. Scientific picture after the corrections

| Item | Status |
|---|---|
| Median point MAE | 8.236246 pp: unchanged and information-bound. |
| Ranking | The headline ICs (STACK 0.052, C 0.062) include a missing-data level channel. On comparable rows the IC is **somewhere in 0.04–0.06**: store-present 0.041 / 0.044 / NOSURV_C 0.046, and those rows are themselves survivor-conditioned. None is distinguishable from 12-1 momentum (0.033). The registered prospective studies remain the only valid test. |
| Executable top-20 | 12-1 momentum stays the best. |
| Ranges | DIST_RISK_v1 / RANGE_IV_v1: historical calibration only. |
| Probabilities | No skill. |
| A materially better predictive model | **Not found.** The corrections mostly removed an artifact that had made the learned models look better than they are. |

## 11. New current research snapshot (Workstream H)

`research-snapshots/2026-12-01__20261202T081747Z/`, created 2 Dec 13:47 IST. The previous `…063105Z` snapshot is preserved unchanged.

**Cutoff and window:**
- The latest complete session is still **1 Dec**: 2 Dec is not final until 16:00 IST and the provider later still.
- Entry **Thu 3 Dec open**, exit 31 Dec close. Issued before its entry, so genuinely forward-looking.
- RESEARCH status: not registered, not counted, not production.

**Inputs:**
- the qualified history generation `…074702Z-xax3397u`;
- exchange files to 1 Dec;
- earnings newest publication 25 Nov;
- announcements to 1 Dec;
- the insider feed as the registered v1 reads it (old endpoint).

**Integrity:** registered journals byte-identical before and after; 20 Nov parity 241/241 exact.

**Support:**
- 214 FULL, 1 PARTIAL (**ranked**: 215 of 240 = 89.6%);
- 19 LOW_SUPPORT (**withheld**);
- 6 ETFs (NOT_APPLICABLE).

**Outputs** (each versioned through model cards and prediction fingerprints):
- incumbent frozen STACK_FWD_v1 model;
- STACK refit;
- exploratory challenger C refit;
- 12-1 momentum reference;
- served consensus (FULL/PARTIAL only);
- disagreement;
- point = matured median +0.43% for every stock (labelled);
- probability = unconditional base rate 52.2% (labelled);
- ranges with the RANGE_IV_v1 method (historical calibration only);
- per-name support and rank status.

**Change against the morning snapshot (same cutoff)** — `snapshot_compare.py`:

| Item | Result |
|---|---|
| Population | Unchanged: 240 names in common. |
| Frozen STACK | Spearman 1.0: the inputs at the cutoff are identical, so there is **no new market information and no inference-vintage change**. |
| STACK refit | 0.88: the earnings training-vintage change (section 6) amplified by its GBT. |
| C refit | 0.95; top-20 overlap 14/20. |
| History generation | Now recorded (absent before). |
| Support policy | 25 names withheld. **14 of the morning's bottom 30 are now withheld:** APOLLO, CUPID, FCL, LIQUID1, LIQUIDBEES, MTARTECH, NIFTYBEES, PARAS, RATNAVEER, RAYMOND, SANSERA, SBC, SKYGOLD, TDPOWERSYS. These were missing-data artefacts, not bearish evidence. |
| Served vs old consensus | Spearman 0.93. |

**Head of the served ranking:** BANDHANBNK, SUZLON, BPCL, TMPV, HINDCOPPER, ASHOKLEY, IFCI, MFSL, SAIL, MANAPPURAM. The historical rank IC behind it, on comparable stocks, is about 0.04: a weak signal, and not distinguishable from momentum historically.

## 12. Product (stock page)

- **Backend:** `app/forecast/researchsnap.py`, returned by `service.stock_context` (`/api/v2/serving/forecast/stock/{ticker}/context`) as `research_snapshot`.
- **Frontend:** a separately labelled block in `StockContextPanel` ("Research snapshot (exploratory)"):
  - a withheld stock shows the **reason and no model score**;
  - an ETF shows "not ranked: fund unit";
  - the point and probability are presented as the all-stock baselines they are;
  - the range is flagged "historical calibration only";
  - a snapshot built on an unqualified history generation is marked provisional.
- `serve_workstation.py` sets `TR_RESEARCH_SNAPSHOTS`.
- **Unfinished candles:** the chart store `history-max` is now a qualified generation with every provisional bar removed.
- The frozen default ranking is unchanged.

## 13. Decisions that need the owner

1. **RANGE_IV_v1 scorer defect (time-bound).**
   - The exchange's corporate-action files switched `EX_DT` to ISO dates on 13 Oct 2025.
   - The registered scorer `range_iv_shadow.share_effect` parses only dd/mm/yyyy, so it sees no split or bonus after that date. A split inside a scored window would score as a price fall.
   - 0 outcomes are scored so far; the first window (the 23 Nov pilot) matures on 22 Dec.
   - A hash-linked amendment (parse both layouts, rules unchanged) was prepared but **refused by the permission system** (contracts must stay unchanged). The scorer is untouched.
   - The frozen z quantiles were estimated with the same parser: a residual, not re-estimated.
   - **Recommendation:** approve amendment 1 before 22 Dec. The fixed parser already exists (`tools/personal/exdate.py`).
2. **Off-device backup.** Mount an external drive and run `private_backup.py offdevice /Volumes/<drive>/…`, or name another authorised destination.
3. **Public push.** The fork is public. Commits stay local until you review them.
4. **A1 store gating, for a future v2 feature version.** The store-only families could be computed for every issuer with a filing or announcement (the data exist for non-store names) instead of only for today's 499. That would remove the survivorship channel at the source. It changes features, so it means a new registration, not a change to STACK_FWD.
5. **2027 holiday master.** Sync the exchange calendar before the first 2027 holiday week; `calendar_covers_next_open` is logged but not gated.

## 14. First natural run with the new automation (Fri 4 Dec 2026; scheduler log and journals, counts only, no outcome read)

- **Refresh:** started 18:32 IST, attempt 1 of 5, RECORDED, failure class NONE. Steps announcements / earnings / history / journal / mto / prices all OK.
- **History generation:** `2026-12-04__20261204T140759Z-zlk5kgz5` published (qualified; 496/500 equities = 0.992 at 4 Dec plus both indices; 0 fills).
  - Independent scan of all 502 files: no row after 4 Dec, no duplicate or non-monotonic dates, 0 invalid rows.
  - 100% retention of the previous generation.
  - Provider close equals exchange close for 496/496 symbols on 2, 3 and 4 Dec.
  - Lagging: ENGINERSIN (1 Dec), HEG and ICICIPRULI (3 Dec), JBCHEPHARM (dead).
- **Emit stage:** chain COMPLETE at 21:01 IST, round 1. Every study reads PROSPECTIVE for origin 2026-12-04 in its own journal:

  | Study | Records |
  |---|---|
  | DIST_RISK_v1 | 4 (PROSPECTIVE_SHADOW) |
  | RANGE_IV_v1 | 217 |
  | STACK_FWD_v1 | 239 |
  | REV_FWD_v1 | 239 |
  | STACK_FWD_v2 | 239 |

  - Counted origins: 1 each for RANGE_IV, STACK v1, STACK v2 and REV.
  - DIST: 3 distinct prospective origins.
  - 0 outcomes scored in any emit study.
- **Saturday 10:06 slot:** SKIP (origin already recorded) + NOTHING_PENDING. No duplicate issuance.
- **Duration:** the refresh plus emit chain took about 2 h 30 min. It ended far inside the window, but a slow Friday has less slack than the 120-minute refresh budget suggests.

## 15. Verification (final tree, 7–8 Dec 2026)

**Backend:**
- `tools/verify_backend_suite.py`: **4,298/4,298 passed**, 0 failed, 0 skipped, 173 modules, all four groups exit 0, `source_unchanged: true`.
- The previous run, with source edited mid-run, had 2 failures, both fixed:
  1. `test_issuance_deadline` still expected a malformed `TR_ISSUE_DEADLINE_UTC` to mean "no deadline". The test was updated to the fail-closed behaviour that ops finding M3 required.
  2. The P21 claims inventory flagged a code comment in `StockContextPanel.tsx` ("adverse forecast"). It was reworded; the inventory was not regenerated.

**Frontend:**
- `tools/verify_frontend_gates.py --stage all`: **32 of 33 gates exit 0**, `source_unchanged: true`. This includes lint, typecheck, unit 226, and the v2, monitor, replay, research and private-snapshot browser suites.
- `browser-unified` failed 2 of 40: "the dashboard states the data date" at 768 and 1024 px. The "Data as of … close" status was not found. That page is the dashboard, which this work did not change.
- On re-run: the test alone passed 8/8 at all four widths (×2), and the full unified config passed **72/72**. The cause was not determined. It is recorded as intermittent and not reproduced, and it is not counted as a pass of the original gate run.

**Independent reviews (Sonnet, read-only, implementer ≠ reviewer):**
- **Ops:** round 1 FAIL (4 mandatory: nested process groups, truncated generation, DIST deadline, in-place history writes) → all repaired → round 2 **PASS_WITH_RESIDUALS**, no mandatory finding open.
  - Re-review evidence: a nested `kill_all` leaves no survivor; a truncated fixture is rejected; history-staging is empty; the 4 Dec natural run is as above.
- **Data integrity:** round 1 FAIL (2 mandatory: ISO `EX_DT` parsing; frozen-id identity in the filing impact) → repaired → round 2 **PASS_WITH_RESIDUALS**.
  - Filing impact independently reproduced: 1,377 / 1,042 / 2,516 / 1,684 / 1,335 / 176.
  - Market-cap repair reproduced: 3.495% of errors > 5%, 108 unknown.
  - Its advisory (numeric dd-mm-yyyy ex-dates, 46 old Bc rows) was applied: `exdate.FORMATS` with a regression test.
- **Quant:** the earlier round's findings were all applied (§5–§10).

**Residuals (advisory, recorded and not fixed):**
1. A SIGKILL of the outer job (launchd ExitTimeOut) can leave nested sessions. The SIGTERM handler covers the normal path.
2. `weekly_state` reports DIST records written inside the 45-minute margin as a count, not as a state. The deadline variable is the protection.
3. Up to 5% of symbols can stay STALE_KEPT in a qualified generation (the 95% gate).
4. RANGE_IV_v1 has no ISSUE_COMPLETE marker, so a partial issue reads as complete.
5. The job exits 0 whatever the outcome; ERROR and LOCKED outcomes are not retried.
6. The holiday master covers 2026 only.
7. The RANGE_IV_v1 registered scorer parses only dd/mm/yyyy (§13 item 1). This is an owner decision before 22 Dec.
8. The off-device backup is BLOCKED: there is no drive.

**Not run:** a hosted CI; any human usability test.

