# fyf-nifty-engine

> **Private repository.** This is the data pipeline engine for the NIFTY 50 Waterfall Calendar Chart at [index.fundyourfreedom.in](https://index.fundyourfreedom.in).

---

## What This Does

This repo runs a daily automated pipeline that:
1. Fetches NIFTY 50 closing data from NSE India (yfinance + Stooq as fallbacks)
2. Builds a complete analytics payload (waterfall chart data + 5 analytics card rows)
3. Writes the payload to Cloudflare KV for instant global edge delivery
4. Archives a daily JSON snapshot in `data/snapshots/` for audit and backfill

## Current Status

**🟢 LIVE — Phase 1 complete.** Pipeline has been running in production since April 2025.
See `STATUS.md` for the full health dashboard and open bug list.

## Pipeline Scripts

| Script | Purpose |
|:---|:---|
| `pipeline/fetch_nifty.py` | Fetches NIFTY 50 close, validates, writes daily snapshot |
| `pipeline/build_chart_data.py` | Aggregates snapshots → full analytics JSON payload |
| `pipeline/kv_writer.py` | Writes payload to Cloudflare KV, verifies SHA-256 checksum |
| `pipeline/nse_holidays_2026.json` | NSE holiday calendar used to skip non-trading days |

## Cron Schedule

GitHub Actions: `daily-engine.yml` — weekdays at **4:05 PM IST (10:35 UTC)**

## Sister Repo

The public frontend: [HABSGconsulting/fyf-nifty-ui](https://github.com/HABSGconsulting/fyf-nifty-ui)

## Documentation

All documentation is in `docs/`. Start with `docs/01-what-this-repo-does.md`.

## Part of the FundYourFreedom Platform

This engine is one component of the broader `index.fundyourfreedom.in` platform built by [HABSG Consulting](https://fundyourfreedom.in).
