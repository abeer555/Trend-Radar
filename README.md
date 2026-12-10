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

Several hundred pre-registered or explicitly exploratory experiments ran from Nov to Dec 2026: learned models, neural and foundation models, earnings, announcements, insider and pledge data, options, securities lending, ownership, analyst estimates, macro shocks and more.

Most were tested on a frozen point-in-time liquid-250 benchmark: 407 weekly origins (2019–2026), 20-session returns, exchange-reconstructed labels. Most of that history is now exposed, so new historical results are exploratory.

| Question | Answer |
|---|---|
| Can we predict a stock's 20-day **return**? | **No.** No model beats the historical median (miss about 8.24 pp) by the required 0.10 pp. |
| Can we **rank** stocks? | **Modestly, in history.** Learned rankings reach a rank correlation of about 0.05–0.06 (momentum about 0.03), partly beyond momentum. Their top-20 holds fewer big winners and trades about 3× more, so **12-1 momentum still has the better top-20 net of costs**. That difference is not statistically resolved. |
| **Probability** of a gain? | No skill beyond the base rate. |
| Return **ranges**? | Calibrated in history; confirmation is prospective (DIST_RISK_v1, RANGE_IV_v1). |

**Decision.**
- Historical research is **closed (STOP)**: further tuning on exposed history cannot resolve the remaining questions.
- Momentum stays the economic reference.
- Learned research rankings use the registered features with a 5-seed GBT bag.
- No point forecast or probability is shown beyond unconditional references.

Research reopens only on one of these:
- a genuinely new point-in-time data source;
- a distinct mechanism;
- prospective evidence reaching its boundary;
- a demonstrated integrity defect.

The full story, latest first:
- [`docs/forecasting/prospective-20261209/`](docs/forecasting/prospective-20261209/PROSPECTIVE_20261209.md);
- [`realize-20261209/`](docs/forecasting/realize-20261209/REALIZE_20261209.md);
- [`continuation-20261209/`](docs/forecasting/continuation-20261209/CONTINUATION_20261209.md);
- [`release-20261209/`](docs/forecasting/release-20261209/RELEASE_20261209.md);
- [`FINAL_FORECASTING_HANDOFF.md`](docs/forecasting/FINAL_FORECASTING_HANDOFF.md);
- the inventory [`breakthrough/research_inventory.json`](docs/forecasting/breakthrough/research_inventory.json).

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
