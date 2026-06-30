# 10 — Phase Roadmap

> **What this doc is:** The phased build plan for the entire project. Each phase has a clear scope, completion criteria, and the files it produces. Cross-repo responsibilities are explicit.

---

## Architecture Reminder

Before reading the phases, understand the two-repo model:

- **`fyf-nifty-engine` (private)** — all pipeline scripts, data, analytics, documentation
- **`fyf-nifty-ui` (public)** — all UI files AND all GitHub Actions workflows
- Workflows live in the public repo for unlimited Actions minutes
- The workflow checks out the private engine repo at runtime via `GH_PAT`
- The boundary between repos is Cloudflare KV — only a pre-computed JSON payload crosses it

See `docs/02-repo-split-strategy.md` for the full rationale.

---

## Phase 1 — Foundation

**Goal:** Working pipeline, working chart, live on `index.fundyourfreedom.in`.

**Status:** In progress.

### `fyf-nifty-engine` (Private) Deliverables

- [x] `pipeline/nse_holidays_2026.json` — verified against NSE circular
- [x] `pipeline/holiday_manager.py` — three-tier auto-acquisition, look-ahead, alert system
- [x] `pipeline/fetch_nifty.py` — NSE primary + yfinance + Stooq fallback chain
- [x] `pipeline/build_chart_data.py` — SMA/RSI technicals + chart-data.json assembler
- [x] `pipeline/kv_writer.py` — CF KV PUT with retry + SHA-256 verification
- [x] `docs/` — full internal documentation (docs 01–13)
- [ ] `requirements.txt` — Python dependencies
- [ ] `data/snapshots/` — backfilled for last 90 trading days
- [ ] All Cloudflare secrets configured in `fyf-nifty-ui` GitHub Secrets

### `fyf-nifty-ui` (Public) Deliverables

- [ ] `.github/workflows/daily-engine.yml` — cron 4:05 PM IST, cross-repo checkout
- [ ] `.github/workflows/manual-run.yml` — manual override + dry-run
- [ ] `.github/workflows/backfill.yml` — historical snapshot population
- [ ] `worker.js` — Cloudflare Pages Function: KV → `/api/nifty-data`
- [ ] `index.html` — full page structure
- [ ] `style.css` — Nexus design system, dark mode, responsive
- [ ] `app.js` — fetches `/api/nifty-data`, renders Chart.js waterfall, populates all cards
- [ ] Cloudflare Pages connected to `fyf-nifty-ui` GitHub repo
- [ ] KV binding (`NIFTY_DATA`) configured in Cloudflare Pages dashboard
- [ ] Custom domain `index.fundyourfreedom.in` live

### Phase 1 Completion Criteria

- Chart renders with live data at `index.fundyourfreedom.in`
- Weekends and NSE holidays show as grey columns
- Tooltips work on desktop and mobile
- All analytics cards populate correctly
- Daily cron runs without failure for 5 consecutive trading days
- Holiday auto-acquisition tested: Tier 1 or Tier 2 acquires 2027 file by December 2026

---

## Phase 2 — Analytics Depth

**Goal:** Add 3-month and 3-year lookback to the weekday matrix. Add shareable card image export.

### `fyf-nifty-engine` Changes
- `build_chart_data.py`: add `3m` and `3y` aggregation keys to `analytics.component_b`
- `data/snapshots/` backfilled to 3 years for 3Y weekday baseline

### `fyf-nifty-ui` Changes
- UI: Activate `3 Months` and `3 Years` tabs in the weekday toggle
- UI: Share button on Card Row 3 that exports a watermarked PNG via Canvas API

### Phase 2 Completion Criteria
- 3M and 3Y tabs render correct weekday win-rate data
- Share button produces a correctly watermarked PNG on mobile and desktop

---

## Phase 3 — Multi-Index Support

**Goal:** Add NIFTY Bank and NIFTY Midcap 150 as selectable indexes.

### `fyf-nifty-engine` Changes
- `fetch_nifty.py`: add `--index` flag (`nifty50`, `banknifty`, `midcap150`)
- `build_chart_data.py`: separate output per index
- KV: three keys — `nifty50-chart-data`, `banknifty-chart-data`, `midcap150-chart-data`
- Snapshot dirs: `data/snapshots/nifty50/`, `data/snapshots/banknifty/`, `data/snapshots/midcap150/`
- Holiday calendar applies to all indexes equally (same NSE trading calendar)

### `fyf-nifty-ui` Changes
- `daily-engine.yml`: run pipeline three times per day (once per index)
- `app.js`: index selector tabs; fetch different KV key per selection
- Chart title and card labels update per selected index

### Phase 3 Completion Criteria
- All three indexes render correctly with independent data
- Switching indexes updates chart and all cards without page reload

---

## Phase 4 — Contextual News Integration

**Goal:** On significant move days (|pct_change| > 1%), attach a one-line headline to the tooltip.

### `fyf-nifty-engine` Changes
- New script: `pipeline/news_tagger.py` — matches significant move dates to headlines from `fyf-news-engine` pipeline
- `build_chart_data.py`: include `headline` field in day entries where `significant_move: true`
- Headlines stored in `chart-data.json` — not fetched client-side

### `fyf-nifty-ui` Changes
- Tooltip: third line appears on significant move days showing the matched headline
- No additional API calls from the browser

### Phase 4 Completion Criteria
- At least 80% of significant move days have a matched headline
- Tooltip headline renders correctly on desktop and mobile
- No performance regression on chart load time

---

## Phase 5 — User Personalisation

**Goal:** Allow users to set their SIP date and see a personal performance overlay.

### `fyf-nifty-engine` Changes
- None — all personalisation is client-side

### `fyf-nifty-ui` Changes
- "My SIP Date" input (stored in `localStorage`, never sent to server)
- Highlight user's SIP date column with a distinct border each month
- Card Row 6: "Your SIP Performance" — historical close on the user's SIP date for the last 6 months

### Phase 5 Completion Criteria
- SIP date persists across sessions via `localStorage`
- SIP column highlights are visually clear and do not clash with holiday/weekend styling
- Card Row 6 populates correctly for any valid SIP date (1st–28th of month)

---

## Not Planned

- Intraday data (incompatible with the product philosophy)
- User accounts or login (adds complexity without Phase 1 value)
- Push notifications (Phase 5+ consideration)
- Paid data vendor integrations (NSE public data is sufficient)
- Moving the workflow to the private repo (would consume free-tier Action minutes)
