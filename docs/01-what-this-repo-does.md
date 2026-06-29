# 01 — What This Repo Does

> **Read this first.** Everything else in `docs/` builds on this foundation.

---

## The One-Line Version

This repo is the private data brain behind `index.fundyourfreedom.in` — a fully automated pipeline that fetches NIFTY 50 closing data every afternoon, computes a complete analytics payload, and writes it to Cloudflare KV so the public frontend can serve it instantly to any user anywhere in the world.

---

## The Problem It Solves

Every financial charting tool available to Indian retail investors is built for traders — candle charts, intraday intervals, option chains. Mutual fund investors make decisions on end-of-day NAV prices only. Intraday noise is irrelevant to them.

This engine powers a chart that:
1. Shows every calendar day (including weekends and holidays) as a fixed-width column
2. Renders floating waterfall bars anchored to previous-day close → current-day close
3. Pre-computes all analytics server-side so the browser receives a tiny static JSON and renders instantly
4. Answers the retail allocator's real questions: *Is today a good lumpsum day? Which weekday is statistically better for my SIP auto-debit?*

---

## The Two-Repo Architecture

This project is deliberately split across two repositories to protect intellectual property.

| Repo | Visibility | Contains |
|:---|:---|:---|
| `fyf-nifty-engine` (this repo) | **Private** | Data pipeline, fetch scripts, analytics builder, cron workflow, KV writer |
| `fyf-nifty-ui` | **Public** | SVG chart renderer, CSS, tooltip logic, Cloudflare Pages deployment |

The two repos never directly reference each other on GitHub. The only bridge between them is **Cloudflare KV** — the engine writes a JSON payload to KV, the UI reads from KV via a Cloudflare Worker.

Someone cloning `fyf-nifty-ui` gets a shell that renders nothing without the KV data. All calculation logic, data sources, and credentials live exclusively in this private repo.

---

## The Flow (End-to-End)

```
4:05 PM IST (weekdays)
GitHub Actions triggers daily-engine.yml
        ↓
pipeline/fetch_nifty.py
  — Fetches NIFTY 50 closing price from NSE
  — Falls back to yfinance if NSE endpoint fails
        ↓
pipeline/build_chart_data.py
  — Builds 31-day calendar window (no date skipping)
  — Classifies each day: trading / weekend / nse_holiday
  — Computes floating bar anchors (prev_close → current_close)
  — Calculates directional color (green/red)
  — Builds bridge line coordinates across non-trading gaps
  — Computes Component A: window high, low, net change
  — Computes Component B: weekday aggregator matrix (30d + 1Y)
  — Computes Card Row 2: multi-period returns (1W/2W/1M/3M/6M/1Y/YTD)
  — Computes Card Row 4: gap analysis (post-weekend, post-holiday)
  — Computes Card Row 5: volatility regime classifier
  — Outputs: chart-data.json
        ↓
pipeline/kv_writer.py
  — Authenticates with Cloudflare API
  — Writes chart-data.json to Cloudflare KV namespace
  — TTL set to 86400 seconds (refreshed daily)
        ↓
(Optional) Git commit of chart-data.json → data/snapshots/YYYY-MM-DD.json
  — Permanent audit trail of every day's payload
        ↓
User visits index.fundyourfreedom.in
  — Cloudflare Pages serves static HTML/JS/CSS from fyf-nifty-ui
  — chart.js fetches /api/nifty-data
  — Cloudflare Worker reads KV → returns chart-data.json
  — SVG waterfall chart renders in < 200ms
```

---

## What This Repo Does NOT Do

- It does NOT build or host the frontend (separate repo: `fyf-nifty-ui`)
- It does NOT handle user authentication or subscriptions
- It does NOT compute intraday data (end-of-day only, by design)
- It does NOT run the guides engine pipeline (separate repo: `fyf-guides-engine`)
- It does NOT serve any public HTTP endpoints (all serving is via the Worker in `fyf-nifty-ui`)

---

## Key Files

| File | Purpose |
|:---|:---|
| `pipeline/fetch_nifty.py` | NSE data fetcher with yfinance fallback |
| `pipeline/build_chart_data.py` | Full analytics builder — produces chart-data.json |
| `pipeline/kv_writer.py` | Writes payload to Cloudflare KV via REST API |
| `pipeline/nse_holidays_2026.json` | Curated NSE holiday calendar for 2026 |
| `data/snapshots/` | Daily JSON snapshots for audit and backfill |
| `.github/workflows/daily-engine.yml` | Scheduled cron at 4:05 PM IST weekdays |
| `docs/` | Full project documentation (you are here) |
| `DECISIONS.md` | All architectural decisions with rationale |
| `STATUS.md` | Current pipeline health and last successful run |
| `AI-NOTE.md` | Context primer for AI-assisted dev sessions |
