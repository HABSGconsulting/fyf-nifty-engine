# 10 — Phase Roadmap

> **What this doc is:** The phased build plan for the entire project. Each phase has a clear scope, completion criteria, and the files it produces.

---

## Phase 1 — Foundation (Current)

**Goal:** Working pipeline, working chart, working KV bridge, live on `index.fundyourfreedom.in`.

### Engine Repo (`fyf-nifty-engine`) Deliverables

- [ ] `pipeline/nse_holidays_2026.json` — verified against NSE circular
- [ ] `pipeline/fetch_nifty.py` — NSE primary + yfinance fallback
- [ ] `pipeline/build_chart_data.py` — full analytics (Component A, B, Card Rows 2, 4, 5)
- [ ] `pipeline/kv_writer.py` — writes + verifies KV
- [ ] `.github/workflows/daily-engine.yml` — cron at 4:05 PM IST
- [ ] `.github/workflows/manual-run.yml` — manual override
- [ ] `data/snapshots/` — backfilled for last 90 days
- [ ] All secrets configured in GitHub

### UI Repo (`fyf-nifty-ui`) Deliverables

- [ ] `_worker.js` — KV proxy endpoint at `/api/nifty-data`
- [ ] `public/index.html` — skeleton
- [ ] `public/chart.js` — SVG waterfall renderer (all visual rules from doc 09)
- [ ] `public/styles.css` — weekday badges, dark theme, responsive
- [ ] Cloudflare Pages connected to GitHub
- [ ] KV binding configured
- [ ] Custom domain `index.fundyourfreedom.in` live

### Phase 1 Completion Criteria

- Chart renders correctly with live data at `index.fundyourfreedom.in`
- Weekends and NSE holidays show as grey columns
- Tooltips work on both desktop and mobile
- All 5 analytics card rows populate correctly
- Daily cron runs without failure for 5 consecutive trading days

---

## Phase 2 — Analytics Depth

**Goal:** Add 3-month and 3-year lookback to the weekday matrix. Add shareable card image export.

- [ ] `build_chart_data.py`: add `3m` and `3y` keys to `analytics.component_b`
- [ ] UI: Activate `3 Months` and `3 Years` tabs in the weekday toggle
- [ ] UI: Share button on Card Row 3 that exports a watermarked PNG
- [ ] `data/snapshots/` backfilled to 3 years for 3Y weekday baseline

---

## Phase 3 — Multi-Index Support

**Goal:** Add NIFTY Bank and NIFTY Midcap 150 as selectable indexes.

- [ ] `fetch_nifty.py` extended to support `--index` flag: `nifty50`, `banknifty`, `midcap150`
- [ ] `build_chart_data.py` extended: one JSON payload per index
- [ ] KV: three keys — `nifty50-chart-data`, `banknifty-chart-data`, `midcap150-chart-data`
- [ ] UI: Index selector tabs at top of chart
- [ ] UI: Chart title and analytics labels update per selected index

---

## Phase 4 — Contextual News Integration

**Goal:** On significant move days (|pct_change| > 1.0%), attach a one-line news headline to the tooltip.

- [ ] `build_chart_data.py`: flag days with `significant_move: true`
- [ ] New script: `pipeline/news_tagger.py` — matches significant move dates to headlines from the `fyf-news-engine` pipeline
- [ ] UI tooltip: shows headline as a third line on significant move days
- [ ] Headline data stored in chart-data.json, not fetched client-side

---

## Phase 5 — User Personalisation

**Goal:** Allow users to set their SIP date and see a personal performance overlay.

- [ ] UI: "My SIP Date" input (stored in localStorage, never sent to server)
- [ ] UI: Highlight the user's SIP date column with a distinct border each month
- [ ] UI: Card Row 6 — "Your SIP Performance" — shows historical close on the user's SIP date for the last 6 months

---

## Not Planned

- Intraday data (incompatible with the product philosophy)
- User accounts or login (adds complexity without Phase 1 value)
- Push notifications (Phase 5+ consideration)
- Paid data vendor integrations (NSE public data is sufficient)
