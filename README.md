# TrendRadar

A personal, rule-based momentum screener for Indian equities (Nifty 500), plus a research workstation that tests whether stock returns can be forecast, and records the answer honestly.
**Educational tool only — not investment advice.**

> **Personal use only.** TrendRadar runs privately on its owner's Mac.
> - It is not deployed, distributed or offered to anyone.
> - It listens on loopback only.
> - It never trades.
> - Market data and research results live in a private store outside the repository and are never committed.

## What it is

| Part | What you get | Status |
|---|---|---|
| **Screener** | The original v1 leaderboard and stock pages (composite 0–100 momentum score, Trend Template, VCP, Mansfield stage, RS rank and others) on verified exchange and provider data. The v1 method is frozen and proven identical to the original code. | Working (499 of 504 configured securities scored) |
| **Forecasts / stock page** | Research rankings, named-stock return ranges, the measured inputs behind each stock, and data freshness. Withheld names carry no score. | Research display, not a recommendation |
| **Prospective studies** | Five pre-registered forecasting studies that issue a record every week and are evaluated once, years from now (below). | Collecting evidence |
| **Ask** (optional) | A research assistant (Groq, your own key). Answers are built from cited facts, and nothing is sent without your explicit grant. | Off by default |

## Quick start

```bash
./trendradar doctor          # read-only checks with actionable messages
./trendradar build           # build the production frontend (once, a few minutes)
./trendradar start           # loopback only; open the printed URL
./trendradar status | stop | logs
./trendradar refresh --yes-contact-yahoo   # the only command that fetches market data
./trendradar backup create | verify | rehearse
```

The workspace lives in `~/Library/Application Support/TrendRadar`. See [docs/PERSONAL_USE_GUIDE.md](docs/PERSONAL_USE_GUIDE.md) and [docs/PERSONAL_USE_ASSESSMENT.md](docs/PERSONAL_USE_ASSESSMENT.md) for what is real, synthetic, disabled or blocked, and why.

## Weekly operation (automatic)

One user LaunchAgent, `com.trendradar.weekly-refresh`, runs on Friday 18:30 IST, with a Saturday 10:00 retry and a run at login. It never creates a midweek origin.

1. **Refresh.** Exchange files, announcements, earnings, and a provider history generation, published only if it qualifies at the expected session. A bounded retry runs up to Monday 06:00, and nothing is ever backdated.
2. **Weekly emits** (`tools/personal/weekly_emits.py`). Each study issues its record before the next market open, behind its own input gates. Comparators needed by STACK_FWD_v1's secondary analysis are captured from the issue's own workspace.

**After each Friday run, check:**
- `tail scheduled-refresh-log.ndjson weekly-emits-log.ndjson` in the research store;
- `backend/.venv312/bin/python tools/personal/lifecycle_view.py` (counts and dates only, never performance).

**Rules:**
- Never edit pinned files (`model_input_gate.py`, `stack_live_inputs.py`, `breadth_reference.py`, `stack_population.py`, `panelfeat.py`, `bhavpanel.py`, `rev_coverage.py`, `stack_fwd_secondary.py`). Every emit refuses if one changes; a change needs a recorded amendment.
- Run no research job after Friday 16:00 until the chain reports COMPLETE.

## Forecasting: what has been established

Dozens of pre-registered studies, covering hundreds of model and feature variants, ran between November and December 2026. Each was written up with its protocol hash, its data and code hashes, and an independent review.

**All historical numbers below are exploratory.** The 407 benchmark origins have been examined many times, so none of these numbers is independent confirmation. Intervals are 95%, from a moving-block bootstrap over origins.

### The benchmark

`TR_LIQ250_BENCHMARK_V2`, frozen and hashed:

| Item | Definition |
|---|---|
| Universe | The point-in-time liquid-250 roster at each origin, by exchange traded value, including names that later left the market |
| Origins | 407 weekly origins, 2019-01-07 to 2026-10-19; 95,893 scored stock-dates |
| Target | Return from the next regular open to the 20th regular close |
| Labels | Rebuilt from the exchange's own daily files with corporate-action adjustments, verified against an independent price oracle |
| Fits | Walk-forward only, with a 22-session embargo and refits every 13 origins |

### Key results

**1. Point return forecasts: no skill.**

| Forecast | Mean absolute error (pp) | vs the historical median |
|---|---|---|
| Historical (matured) median | **8.236** | reference |
| Zero | 8.240 | equivalent |
| Best learned point model (price ridge) | ≈ 8.25 | −0.019 [−0.060, +0.025] |
| All-signals STACK (ridge + boosted trees, 53 features) | 8.355 | worse |

- Half of all misses exceed 6 pp, and 29% exceed 10 pp.
- With hindsight-chosen weights, even the best possible combination of the held signals stays under the 0.10 pp improvement required (bound 0.058–0.090 pp).
- **Result:** no stock-specific point forecast is shown. The app shows the unconditional median.

**2. Ranking: a modest, real-looking signal in history.**

| Ranking (407 origins) | Mean rank IC (Spearman) |
|---|---|
| C: rank-objective learner (ridge + boosted trees) | **0.064** |
| STACK: point-objective learner (ridge + boosted trees) | **0.057** [0.032, 0.088] |
| Price-only ridge | 0.035 |
| 12-1 momentum | 0.031 [−0.008, +0.068] |

- **Beyond momentum.** The learners' rank correlation with returns, after controlling for momentum and liquidity, is STACK 0.054 [0.036, 0.077] and C 0.057 [0.037, 0.081]. It is positive inside every momentum quintile.
- **Caveat 1:** the learners' direct advantage over momentum in rank IC is not statistically resolved (STACK − momentum +0.025 [−0.006, +0.064]).
- **Caveat 2:** part of the historical signal may come from survivorship and membership channels in some data families. The rank IC on a comparable, store-present population is about 0.04–0.06.
- **Where the signal sits:**
  - most of it is in the illiquid half of the roster (STACK 0.080 vs 0.032);
  - it leans slightly toward identifying losers rather than winners.

**3. Turning rankings into a portfolio: momentum still wins.**

Equal-weight top 20 held 20 sessions; excess over the universe mean, per origin. Costs: 0.43 pp per round trip (statutory charges plus an assumed 0.10% slippage per side).

| Policy | Gross | Net of costs | Weekly turnover | Top-20 picks in the realised top 10% |
|---|---|---|---|---|
| **12-1 momentum** | **+1.00 pp** | **+0.94 pp** | 15% | **17%** |
| STACK | +0.83 pp | +0.59 pp | 55% | 12% |
| C | +0.84 pp | +0.63 pp | 49% | 12% |

- STACK trails momentum by 0.34 pp per origin. About half of that is extra trading cost, which is statistically clear. The other half is lower gross return, a point estimate only ([−0.87, +0.58]).
- The learned top-20 holds significantly fewer extreme winners: 12% vs 17%, difference −0.052 [−0.078, −0.022].
- Their turnover comes from the boosted-tree member reacting to small weekly feature changes. The ridge member turns over 28%; the tree member 59%.
- **Two fixes were screened and stopped before testing:**
  - a turnover-reducing retention band: expected +0.04 pp;
  - a learned veto on momentum's picks: expected +0.18–0.20 pp.

  Neither could be detected reliably: that needs about 550–790 weekly origins, or 11–15 years.

**4. Probability of a gain:** no skill beyond the base rate (about 52% of 20-day windows are positive). The app shows only that base rate.

**5. Return ranges: calibrated in history, being confirmed prospectively.**
- The named-stock range model (DIST_RISK_v1) is calibrated on history and beats each stock's own-history ranges by about 1.5% in quantile loss. Its confirmation is running prospectively.
- Option-implied volatility ranges beat volatility-scaled ranges by 1.1% in quantile loss, 3.8% narrower, but narrowly missed their pre-set bar. They are now a prospective study (RANGE_IV_v1).

**6. Stability.** The boosted-tree learner is seed-chaotic: changing only its random seed moves the ranking more than small data corrections do (rank agreement 0.85).
- Averaging over seeds raises agreement to about 0.95 (measured on 3-seed bags; the adopted 5-seed bag is projected higher) with no loss of accuracy. It is the research default, but not a predictive gain.

### What else was tried and found no usable gain

Each was tested once under a protocol fixed in advance:
- **Earnings:** as-filed quarterly results, guidance, call transcripts.
- **Fundamentals:** value, quality, investment, payout from exchange XBRL.
- **Disclosures:** announcements, insider and promoter trades, pledges, order awards, credit ratings, shareholding changes, bulk and block deals.
- **Market structure:** securities-lending fees and short interest, margin funding, option-implied features, trade counts and sizes.
- **Attention and macro:** Wikipedia attention, RBI and Fed policy shocks, India VIX, index-membership flows.
- **Price-model variants:** peer and correlation features, residual and volatility-adjusted momentum, recency weighting, rank objectives.
- **Neural and foundation models:** TCN and GRU ensembles, StockMixer- and MASTER-style models, and zero-shot foundation models (Chronos-2, TimesFM 2.5, TiRex-2, Kronos-small).

**Blocked by source or underpowered:** broker estimate histories behind logins, mutual-fund holdings across fund houses, and company guidance (too few comparable issuers).

**Data-integrity defects found and corrected** before any prospective evaluation:
- a live market-breadth input that was silently zero;
- stale announcement views;
- issuer-id renumbering;
- missing exchange sessions;
- split and bonus adjustments;
- exchange date-format changes;
- survivorship artefacts in store-only data.

The prospective studies record these corrections as hash-linked amendments.

### Decision

- Historical research is **closed (STOP)**: further tuning on exposed history cannot resolve the remaining questions.
- 12-1 momentum stays the economic reference.
- Learned research rankings use the registered features with a 5-seed GBT bag.
- No point forecast or probability is shown beyond unconditional references.

Research reopens only on one of these:
- a genuinely new point-in-time data source;
- a distinct mechanism;
- prospective evidence reaching its evaluation boundary;
- a demonstrated integrity defect.

**Detailed receipts, latest first:**
- [`prospective-20261209`](docs/forecasting/prospective-20261209/PROSPECTIVE_20261209.md): S1 note and evidence preservation;
- [`realize-20261209`](docs/forecasting/realize-20261209/REALIZE_20261209.md): ranking-to-return economics;
- [`continuation-20261209`](docs/forecasting/continuation-20261209/CONTINUATION_20261209.md): population and stability;
- [`release-20261209`](docs/forecasting/release-20261209/RELEASE_20261209.md): live-input amendments;
- [`FINAL_FORECASTING_HANDOFF.md`](docs/forecasting/FINAL_FORECASTING_HANDOFF.md);
- the full inventory [`research_inventory.json`](docs/forecasting/breakthrough/research_inventory.json).

### Prospective studies

Each study has its own hash-chained journal and amendment chain. Outcomes stay sealed until one registered evaluation.

| Study | What it forecasts | Needs | Evaluated, not before |
|---|---|---|---|
| DIST_RISK_v1 | Named-stock 20-session return range | 26 matured weeks | 2027-06-14 |
| RANGE_IV_v1 | Implied-volatility return range (F&O names) | 52 counted origins | 2027-11-26 |
| STACK_FWD_v1 | Learned ranking (A1 STACK), plus gatekept secondary S1: rank information beyond momentum and liquidity | 156 counted origins | 2029-11-26 |
| REV_FWD_v1 | Analyst-revision ranking | 156 counted origins | 2029-11-30 |
| STACK_FWD_v2 | STACK without the dead insider feed | 156 counted origins | 2029-11-30 |

Registrations and amendments: `docs/forecasting/preregistration-*.json`.

**Calendar dependency:** scoring waits for the official exchange holiday calendar (WAIT_CALENDAR). The 2027 calendar was not yet published at the last check (9 Dec 2026).

## Architecture

```
backend/          FastAPI + SQLite (Python 3.12, backend/.venv312); frozen legacy_v1 kernel, verified data pipeline, forecast/serving modules
frontend/         Next.js 16 + React 19 + Tailwind + Lightweight Charts
tools/personal/   workstation launcher, refresh/scheduler, prospective-study tools, research tools (one file per study)
docs/             architecture, methodology, phase reports, forecasting receipts, decision log, risk register
```

**Private store** (not in git): `~/Library/Application Support/TrendRadar/private-data/research`. It holds:
- exchange bhavcopy, F&O and corporate-action files;
- provider history generations;
- announcements and earnings;
- study journals and research outputs.

**Backups:** `./trendradar backup` and `tools/personal/private_backup.py`, both restore-tested. Off-device backup is not yet configured.

## Tests

```bash
backend/.venv312/bin/python tools/verify_backend_suite.py --output <dir outside the repo> --workers 3   # full backend (4,623 tests)
cd backend && .venv312/bin/python -m pytest -q tests/<module>.py                                    # focused
python3 tools/verify_frontend_gates.py --output <dir outside the repo>                                # all frontend gates (lint, types, unit, builds, Playwright)
```

Tests use disposable roots and never write to the live store, scheduler or journals.

## Screener signals

| Signal | Method |
|---|---|
| RS Rank | IBD-style percentile of weighted trailing return (40/20/20/20 over 3/6/9/12 months) |
| 12-1 Momentum | 12-month return skipping the latest month |
| Trend Template | Minervini's 8 criteria |
| VCP | Volatility contraction (shrinking swings, volume dry-up) |
| Mansfield Stage | Weinstein stage analysis (Stage 2 = advancing) |
| 52-week High Proximity | Closeness to the annual high |
| Frog-in-Pan | Information discreteness ("frog in the pan": momentum built from many small moves) |
| Risk-Adjusted Momentum | Return / volatility |
| Volume / Pocket Pivot | Pocket pivot and volume surge |
| ADX | Trend-strength filter |

Weights and thresholds: `backend/app/config.py`. Universe: `backend/data/nifty500.csv` (columns `Symbol, Company Name, Industry, Series`; `.NS` is appended automatically).

## Not supported: the old hosted setup

Earlier versions described Vercel, public tunnels (`cloudflared`, `ngrok`), `uvicorn --host 0.0.0.0` and `AUTO_SCAN_ON_STARTUP=true`. **Do not use them.**
- They expose the app beyond your machine and start provider scans.
- The committed `frontend/public/data` snapshot has undocumented source rights.
- Yahoo's terms restrict automated collection, so data collection here is personal use, at the owner's own risk.

## Legal

Educational tool. Not investment advice, and past performance does not predict future results.

In India, sharing stock recommendations publicly may require SEBI Research Analyst or Investment Adviser registration.
