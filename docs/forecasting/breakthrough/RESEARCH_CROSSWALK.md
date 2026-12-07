# Research crosswalk · 25 Nov 2026

Every family, its latest receipt, the result in its own units and sample, and what would reopen it. Values are from the dated receipts (not recomputed here unless stated). Machine-readable: `research_inventory.json`.

| Family | Receipt | Target | Sample | Result | Status | Reopen only if |
|---|---|---|---|---|---|---|
| Matured median vs zero | BENCHMARK_VERIFICATION_20261125.md | point MAE | 407 origins v2 | +0.004 [-0.027,+0.041] | BASELINE | - |
| A1 53-feature stack (ridge/GBT/STACK) | AGG_ALL_SIGNALS_A1_20261125.md | point MAE / IC / Brier | 407 origins v2 | MAE 8.355 (worse); IC 0.0518; Brier 0.2549 vs 0.2497 | TESTED: point worse, IC exploratory claim, prob no skill | new information only |
| PRICE_RIDGE / ALL_RIDGE point | AGG_ALL_SIGNALS_A1_20261125.md | point MAE | 407 v2 | -0.019 [-0.060,+0.025] / -0.026 | TESTED negative | - |
| ENS_RANK_E1 (TCN/GRU ensembles) | ENS_RANK_E1_20261125.md | rank IC | 407 v2 | ENS_FULL 0.0587 vs STACK 0.0544 (+0.004 n.s.) | TESTED n.s. | - |
| OPT_A1 options features | OPT_A1_20261125.md | rank IC; range pinball | 407 v2; F&O rows | IC +0.0001; IV range +1.08% [0.69,1.49] Holm 0.067 | IC null; range -> RANGE_IV_v1 prospective | RANGE_IV decision >= 2027-11-26 |
| SHP_A1 quarterly ownership | SHP_A1_AND_RANGE_IV_SHADOW_20261125.md | rank IC | 251 origins 2022+ | -0.003 [-0.015,+0.003] | TESTED null | - |
| POINT_COMBO_C1 (median+2 ridges+events) | POINT_COMBO_C1_20261125.md | point MAE (class bound) | 407 v2 | certified 0.0581; worst-case labels 0.1207 unresolved | BOUND (class) | new members only |
| CLOCKFIX_R1 corrected members | CLOCKFIX_R1_20261125.md | point MAE (headroom) | 407 v2 | bound 0.0904986 on recorded labels | BOUND (class) | - |
| Earnings v11/v15/v18b | EARNINGS_PILOT.md; ACCURACY_AUDIT.md | rank IC; point MSE | PIT250/ALL; v18b | FUTILE | TESTED futile | PIT consensus |
| Guidance census | FINAL_FORECASTING_HANDOFF.md s25 | point MAE (bound) | 400 draws | k=6; U=0.0647 | BOUND | dense dated guidance feed |
| Insider/pledge/order events | CANDIDATE_SCREEN_20261125.md; ORDER_AWARDS_FEASIBILITY_20261125.md | point MAE (bound) | 407 v2 | 0.087 / 0.0007 pp | BOUND | - |
| Analyst revisions access | ANALYST_REVISIONS_ACCESS_DECISION_20261125.md | access | - | no entitlement | INACCESSIBLE (paid) | owner spend |
| Mutual-fund portfolios | NEXT_SOURCE_MF_AND_ISSUANCE_20261125.md | feasibility | Nippon sample | vintages unverifiable; HDFC 403 | BLOCKED | first-seen log + access |
| Net share issuance | ISSUANCE_DECISION_20261125.md | rank IC (power) | 209 origins | MDE 0.014-0.019; GFD India 2013-25 -0.17%/mo | PARKED | test-era India evidence |
| US Treasury common location | findings folder rate_results.json | point MAE | 407 v2 | -0.0233 [-0.064,+0.013] (reproduced) | TESTED negative | exposure interactions only |
| NSE margin funding overlay | findings folder funding_result.json | rank IC | 142 origins | +0.0050 [-0.0031,+0.0136]; top20 -0.14 pp | TESTED below margin (not reproduced: raw not kept) | leverage-stress events |
| Bond issuer reach | findings folder bond_identity_coverage.json | feasibility | 142 origins | 4.76% | REACH-LIMITED | specialist only |
| CALLX_E1 call extraction | CALLX_E1_20261125.md | feasibility | 100 pairs | text 80.5%; 14/30 correct; 6-day delay | FEASIBILITY FAILED | OCR+structured, call-only quantities |
| BR1 complementarity (this cycle) | breakthrough/BREAKTHROUGH_MASTER_REPORT.md | point MAE | 407 v2 | see report | THIS CYCLE | - |

**Predecessor → this cycle's proposal → distinguishing change:**

- **C1 (median + two ridges + events, convex weights per block)** → **BR1 W1–W4**. What changes:
  - BR1 uses **11 experts** (adding trees, options, SHP, sequence scores and clock-fixed ridges);
  - it separates each expert's **market-timing (common) part from its cross-sectional part**;
  - it adds a **residual LAD/quantile objective** and **volatility-conditioned gating**.
  - C1 used two ridges with their common parts included.
- **A1 STACK (mean of predictions, MSE/L1 on raw y)** → **W3**, a residual absolute-loss tree with the timing removed and nested shrinkage. A1's trees put about 4 pp of market timing into every forecast.
- **ENS_RANK_E1 (rank ensembles, IC objective)** → **W1**, which stacks the same scores against the **point loss**, not IC.


**2 Dec 2026 additions** (full crosswalk incl. the 63 pre-25-Nov rows and execution dispositions: `../consolidation-20261202/experiment_crosswalk.json`):

| Family | Receipt | Target | Sample | Result | Status | Reopen only if |
|---|---|---|---|---|---|---|
| Unified re-scoring of every saved prediction (CONSOLIDATION_20261202) | consolidation-20261202/CONSOLIDATION_20261202.md | rank IC / point MAE / top-20 on identical stock-dates | 407 exposed origins, 95,893 rows | all recorded headlines reproduced exactly; C 0.0620, STACK 0.0518, paired MDE 0.014-0.05; 12-1 momentum best executable top-20 (net 0.58 pp) | REPRODUCED (EXPLORATORY_HISTORICAL) | - |
| Residual-information diagnosis (CONSOLIDATION_20261202) | consolidation-20261202/CONSOLIDATION_20261202.md | why increments are small | 407 exposed origins | point needs Pearson 0.137 vs 0.045 held; learned-model dimension 2.8; residual families add in quadrature (+0.005-0.009 hindsight); linear hindsight ceiling 0.052-0.068; C IC 0.093 least-liquid vs 0.025 most-liquid | DIAGNOSTIC | a new dense PIT stock-specific source |
| Recency-weighted rank model (RECENCY_C_A1) | consolidation-20261202/CONSOLIDATION_20261202.md | H20 v2 rank IC vs C | 407 exposed origins | -0.0045 [-0.0187,+0.0072], upper 0.0053; placebo null | FUTILE (EXPLORATORY_HISTORICAL; protocol f850f1b9) | an ex-ante regime indicator with an economic rationale |
| Scan download recovery + bounded scheduled retry (27 Nov failure) | consolidation-20261202/CONSOLIDATION_20261202.md | operations | fault injection + live run 2 Dec | mechanism reproduced; recovery and retry implemented, two review rounds, 18+2 mutants killed | IMPLEMENTED (first natural use Fri 4 Dec 2026) | - |


**2 Dec 2026 post-consolidation additions:**

| Family | Receipt | Target | Sample | Result | Status | Reopen only if |
|---|---|---|---|---|---|---|
| Missing-feature penalty / survivorship channel (missingness D1-D2) | post-consolidation-20261202/CONTINUATION_20261202.md | why low-support names rank low; IC on comparable rows | 1 Dec 2026 origin (interventions); 407 exposed origins (history) | store-only families wholly missing for 25 names (6 ETFs, 19 non-store companies); indicator penalty learned from survivorship; IC on store-present rows C 0.044, STACK 0.041 (headline 0.062/0.052), not distinguishable from momentum 0.033 | DIAGNOSTIC (changes the scientific picture) | - |
| No-survivorship-indicator rank model (NOSURV_C_A1) | post-consolidation-20261202/CONTINUATION_20261202.md | H20 v2 rank IC on store-present rows vs C (non-inferiority) | 407 exposed origins | +0.0017 [-0.0022,+0.0059], lower -0.0016 > -0.010; placement of store-missing rows 0.36 vs C 0.28 (realised 0.46) | NON_INFERIOR (EXPLORATORY_HISTORICAL; protocol 21580193); preferred exploratory challenger, not promoted | - |
| Model-vintage factorial (STACK class) | post-consolidation-20261202/CONTINUATION_20261202.md | prediction stability across input vintages | 25 Nov vs 2 Dec builds, origin 2026-11-20 | 4,537 EARNINGS cells newly available (acquisition vintage); frozen model unchanged; refit deterministic; refit on new vintage rho 0.79 (GBT 0.80, ridge 0.99993) | DIAGNOSTIC | - |
| Filing-selection repair (181 issuer-periods) | post-consolidation-20261202/CONTINUATION_20261202.md | A1 EARNINGS feature cells | 185 standalone documents (separate store) | 1,377 grid rows changed (1,042 exposed benchmark rows, 1.09%); 2,516 newly available, 1,684 newly missing, 1,335 revised (corrected after review) | BOUNDED (not material) | a basis-continuity feature version |
| Market-cap rehabilitation | post-consolidation-20261202/CONTINUATION_20261202.md | cap vs exchange MCAP | 30,320 rows 2024-02..2026-10 | median error 0.063% -> 0.003%; >5% rows 8.0% -> 3.5%; rank agreement 0.983 unchanged | CORRECTED (residual: post-period issuance, filed-share errors) | - |
| Provider history generations | post-consolidation-20261202/CONTINUATION_20261202.md | coherent store | 500 configured equities | qualified generation for 1 Dec: 498/500 at session, 188 exchange fills, 0 provisional bars; scan-export universe defect fixed | IMPLEMENTED | - |
| Autonomous weekly operations | post-consolidation-20261202/CONTINUATION_20261202.md | operations | fault injection | journal-derived state, post-refresh emit stage, Saturday + login recovery, process groups, rate-limit stop, stale-name exclusion | IMPLEMENTED (first natural run Fri 4 Dec 2026) | - |
