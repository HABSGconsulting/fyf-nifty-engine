# fyf-nifty-engine

> **Private repository.** This is the data pipeline engine for the NIFTY 50 Waterfall Calendar Chart at [index.fundyourfreedom.in](https://index.fundyourfreedom.in).

---

## What This Does

This repo runs a daily automated pipeline that:
1. Fetches NIFTY 50 closing data from NSE India
2. Builds a complete analytics payload (waterfall chart data + 5 analytics card rows)
3. Writes the payload to Cloudflare KV for instant global edge delivery
4. Archives a daily JSON snapshot for audit and backfill

## Sister Repo

The public frontend: [HABSGconsulting/fyf-nifty-ui](https://github.com/HABSGconsulting/fyf-nifty-ui)

## Documentation

All documentation is in `docs/`. Start with `docs/01-what-this-repo-does.md`.

## Current Status

See `STATUS.md`.

## Part of the FundYourFreedom Platform

This engine is one component of the broader `index.fundyourfreedom.in` platform built by [HABSG Consulting](https://fundyourfreedom.in).
