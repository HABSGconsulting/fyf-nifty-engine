# AI-NOTE

> **Read this before starting any AI-assisted session on this repo.**
> This file gives an AI assistant the full context needed to contribute without re-reading every doc.

---

## What This Repo Is

`fyf-nifty-engine` is the **private data pipeline** for the NIFTY 50 Waterfall Calendar Chart at `index.fundyourfreedom.in`. It fetches NIFTY 50 closing data every afternoon, computes a complete analytics payload, and writes it to Cloudflare KV for the public frontend to consume.

**Sister repo (public, UI only):** `HABSGconsulting/fyf-nifty-ui`

---

## The Stack

- **Data pipeline:** Python 3.12 scripts in `pipeline/`
- **Scheduler:** GitHub Actions cron at 4:05 PM IST (10:35 UTC), weekdays only
- **Storage:** Cloudflare KV (key: `nifty-chart-data`)
- **Data source:** NSE India public endpoint + yfinance fallback
- **Output:** Single JSON file (`chart-data.json`) matching schema in `docs/05-json-schema.md`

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

## Current Phase

**Phase 1 — Foundation.** All documentation complete. Scripts not yet written. Starting with `pipeline/nse_holidays_2026.json` then `fetch_nifty.py`.

Current status: `STATUS.md`

---

## The JSON Contract

The schema for `chart-data.json` is the contract between this private engine and the public UI. Any field change requires a `schema_version` bump and a coordinated update in both repos. Full schema: `docs/05-json-schema.md`.

---

## What To Build Next

See `STATUS.md` for the pending Phase 1 checklist. The next immediate task is:
1. Create `pipeline/nse_holidays_2026.json` with verified NSE holiday dates
2. Write `pipeline/fetch_nifty.py`
3. Write `pipeline/build_chart_data.py`
