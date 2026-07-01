# AI-NOTE

> **Read this before starting any AI-assisted session on this repo.**
> This file gives an AI assistant the full context needed to contribute without re-reading every doc.
> **Last updated: 2026-07-01 by AI audit.**

---

## What This Repo Is

`fyf-nifty-engine` is the **private data pipeline** for the NIFTY 50 Waterfall Calendar Chart at `index.fundyourfreedom.in`. It fetches NIFTY 50 closing data every afternoon, computes a complete analytics payload, and writes it to Cloudflare KV for the public frontend to consume.

**Sister repo (public, UI only):** `HABSGconsulting/fyf-nifty-ui`

---

## Current Phase

**Phase 1 is COMPLETE. The system is in steady-state production.**

- All pipeline scripts are written and deployed: `fetch_nifty.py`, `build_chart_data.py`, `kv_writer.py`
- GitHub Actions cron runs daily at 4:05 PM IST (weekdays only)
- 300+ daily snapshots in `data/snapshots/` from April 2025 to present
- Live at: https://index.fundyourfreedom.in
- KV key: `nifty-chart-data` in Cloudflare namespace `47da474c...`
- Schema version: `1.1`

**Do NOT re-build or re-scaffold any existing scripts.** They are live.

---

## What To Work On Now

There are 8 open bugs from the 2026-07-01 audit. Priority order:

1. **[B-01]** Find/commit the missing historical backfill script (the one that wrote `source: "yfinance_bulk"` to chart-data.json)
2. **[B-02]** Fix `pipeline/kv_writer.py` — call `_send_alert()` on SHA-256 checksum mismatch (currently non-fatal warning only)
3. **[B-03]** Fix divergence ratio formula in `fyf-nifty-ui/public/app.js` — formula `avg / (avg - dev)` is wrong; should be `current / yearly_avg`
4. **[B-04]** Add atomic write / file-locking to `enrich_with_technicals()` in `build_chart_data.py`
5. **[B-05]** Create separate preview KV namespace in `fyf-nifty-ui/wrangler.toml`
6. **[B-06]** Add warning log when `prev_close` is None in `intraday_range_pct` calculation in `fetch_nifty.py`
7. **[B-07]** Optionally restrict CORS from `*` to `https://index.fundyourfreedom.in` in `functions/nifty-data.js`
8. **[B-08]** Verify `nse_holidays_2026.json` covers 2025 holidays for the 1-year lookback window

Full bug details: `STATUS.md` (Open Bugs table).

---

## The Stack

- **Data pipeline:** Python 3.12 scripts in `pipeline/`
- **Scheduler:** GitHub Actions cron at 4:05 PM IST (10:35 UTC), weekdays only
- **Storage:** Cloudflare KV (key: `nifty-chart-data`)
- **Data source:** NSE India primary → yfinance fallback → Stooq fallback
- **Output:** Single JSON payload (`chart-data.json` schema v1.1) in `docs/05-json-schema.md`
- **Frontend:** Cloudflare Pages + Workers at `index.fundyourfreedom.in`

---

## Key Decisions (Read Before Suggesting Changes)

1. **No client-side calculations.** All analytics are pre-computed in Python. The UI only renders.
2. **No date skipping.** Every calendar day (including weekends/holidays) is in the JSON.
3. **Weekday matrix defaults to 1-Year view** because 30-day sample (4-5 sessions) is statistically noisy.
4. **Gap = Friday Close → Monday Close** (NAV execution basis, not trader basis).
5. **Stat suppression** when a weekday has fewer than 3 sessions in the selected window.
6. **Volatility regime** is pre-classified in Python (`calm` / `elevated` / `high_volatility`) with pre-written copy strings — the UI does not compute this.

Full decision log: `DECISIONS.md` and `docs/11-decisions.md`.

---

## The JSON Contract

The schema for `chart-data.json` is the contract between this private engine and the public UI. Any field change requires a `schema_version` bump and a coordinated update in both repos. Full schema: `docs/05-json-schema.md`.
