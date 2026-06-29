# 03 — Data Pipeline Specification

> **What this doc is:** The authoritative spec for every script in `pipeline/`. Covers inputs, outputs, logic rules, error handling, and the exact JSON schema produced.

---

## Overview

The pipeline runs as a single sequential chain. Each script has one job and passes its output to the next.

```
fetch_nifty.py  →  build_chart_data.py  →  kv_writer.py
     ↓                    ↓                      ↓
raw_close.json      chart-data.json         Cloudflare KV
                         ↓
               data/snapshots/YYYY-MM-DD.json
```

---

## Script 1: `fetch_nifty.py`

### Purpose
Fetch today's NIFTY 50 closing price and the trailing 400 calendar days of historical closes (enough to compute 1Y weekday baselines and 1Y return periods).

### Primary Source
NSE India public endpoint. Request headers must include a valid `Referer` and `User-Agent` to avoid 403 blocks. Full endpoint details in `pipeline/fetch_nifty.py` source — not documented here to protect the approach.

### Fallback Source
`yfinance` library — ticker `^NSEI`. Used automatically if the primary source returns a non-200 status or malformed JSON.

### Execution Guard
If today is a weekend or NSE holiday (cross-referenced against `nse_holidays_2026.json`), the script exits cleanly with code `0` and writes nothing. The cron workflow treats this as a successful no-op. The previous day's KV payload remains live.

### Output
`data/raw_close.json` — temporary file, not committed to Git.

```json
{
  "fetched_at": "2026-06-29T16:05:12+05:30",
  "source": "nse_primary",
  "history": [
    { "date": "2026-06-29", "close": 24850.50 },
    { "date": "2026-06-28", "close": 24601.20 },
    ...
  ]
}
```

History is always sorted descending (newest first). Minimum 400 entries required; script raises `InsufficientDataError` if fewer are returned.

---

## Script 2: `build_chart_data.py`

### Purpose
Consume `raw_close.json` and produce the complete `chart-data.json` payload consumed by the UI.

### Calendar Window Construction

1. Determine `window_end` = today's date
2. Determine `window_start` = `window_end` minus 30 calendar days
3. Generate every consecutive calendar date in `[window_start, window_end]` — 31 entries total
4. For each date, classify as one of three types:
   - `trading` — weekday AND not in `nse_holidays_2026.json`
   - `weekend` — Saturday or Sunday
   - `nse_holiday` — weekday but present in `nse_holidays_2026.json`

### Floating Bar Computation (Trading Days Only)

For each `trading` day:
- `prev_close` = closing value of the most recent preceding trading day
- `current_close` = closing value from `raw_close.json` for this date
- `pct_change` = `((current_close - prev_close) / prev_close) * 100`, rounded to 2 decimal places
- `direction` = `"gain"` if `current_close > prev_close`, else `"loss"`
- `bar_base` = `min(prev_close, current_close)` — bottom of SVG rect
- `bar_top` = `max(prev_close, current_close)` — top of SVG rect

### Bridge Line Computation

For every sequence of consecutive non-trading days (weekend or holiday band):
- `bridge_y` = closing value of the last trading day before the gap
- `bridge_start_date` = first non-trading date in the sequence
- `bridge_end_date` = last non-trading date in the sequence
- The UI draws a dashed horizontal line at `bridge_y` across this entire band

### Analytics: Component A — Period Extremes

Computed across all trading days in the 31-day window:
- `window_high`: `{ value: float, date: YYYY-MM-DD }`
- `window_low`: `{ value: float, date: YYYY-MM-DD }`
- `net_change`: `{ points: float, pct: float }` — first trading day close → last trading day close

### Analytics: Component B — Weekday Aggregator Matrix

Computed for two lookback windows: `30d` (current waterfall window) and `1y` (trailing 252 trading days).

For each weekday (Monday–Friday):
- `total_sessions`: count of trading sessions in window
- `positive_sessions`: count where `pct_change > 0`
- `negative_sessions`: count where `pct_change <= 0`
- `avg_pct_change`: mean of all session `pct_change` values, rounded to 2dp
- `best_session`: `{ value: float, date: YYYY-MM-DD }`
- `worst_session`: `{ value: float, date: YYYY-MM-DD }`
- `suppressed`: `true` if `total_sessions < 3` (stat suppressed in UI)
- `deviation_from_1y`: `30d_avg - 1y_avg` — shown as divergence signal

### Analytics: Card Row 2 — Multi-Period Returns

All periods anchor to today's calendar date (not the waterfall window):

| Key | Period | Trading Sessions |
|:---|:---|:---|
| `1w` | Last 5 trading sessions | 5 |
| `2w` | Last 10 trading sessions | 10 |
| `1m` | Last 21 trading sessions | 21 |
| `3m` | Last 63 trading sessions | 63 |
| `6m` | Last 126 trading sessions | 126 |
| `1y` | Last 252 trading sessions | 252 |
| `ytd` | Jan 1 of current year → today | variable |

Each entry: `{ points: float, pct: float, direction: "gain" | "loss" }`

### Analytics: Card Row 4 — Gap Analysis

- `post_weekend_avg_pct`: mean of (Monday close - Friday close) / Friday close × 100, over all Mondays in the 1Y window
- `post_holiday_avg_pct`: same calculation for first trading day after each NSE holiday in the 1Y window
- `longest_green_streak`: `{ sessions: int, start_date: YYYY-MM-DD, end_date: YYYY-MM-DD }`
- `longest_red_streak`: same
- `pct_days_above_30d_avg`: percentage of trading days in window where close > 30-day mean close

**Gap definition:** Friday Close → Monday Close (NAV execution price basis — not Friday Close → Monday Open).

### Analytics: Card Row 5 — Volatility Regime

- `avg_daily_swing_pts`: mean of `|current_close - prev_close|` over all trading days in the 31-day window
- `avg_daily_swing_pct`: same expressed as percentage of prev_close
- `norm_1y_swing_pts`: 1Y mean of daily swing (baseline)
- `swing_ratio`: `avg_daily_swing_pts / norm_1y_swing_pts`
- `regime`: classified as:
  - `"calm"` if `swing_ratio < 0.75`
  - `"elevated"` if `0.75 <= swing_ratio < 1.5`
  - `"high_volatility"` if `swing_ratio >= 1.5`
- `regime_label`: human-readable string (see doc 08 for copy strings)
- `high_vol_days`: count of days where swing > 1.5× `norm_1y_swing_pts`
- `calm_days`: count of days where swing < 0.5× `norm_1y_swing_pts`
- `intra_period_drawdown`: largest peak-to-trough drop within the 31-day window, in points and percent

### Output
`chart-data.json` written to repo root (temporary) and also to `data/snapshots/YYYY-MM-DD.json` (permanent archive).

Full schema: `docs/05-json-schema.md`

---

## Script 3: `kv_writer.py`

### Purpose
Authenticate with Cloudflare API and write `chart-data.json` to the KV namespace that the UI Worker reads.

### Environment Variables Required

| Variable | Source |
|:---|:---|
| `CF_ACCOUNT_ID` | GitHub Secret |
| `KV_NAMESPACE_ID` | GitHub Secret |
| `CF_API_TOKEN` | GitHub Secret |

### KV Key
Writes to key: `nifty-chart-data`

### TTL
`86400` seconds (24 hours). Even if the cron fails, the previous day's data stays live for 24 hours before expiry.

### Verification
After writing, the script reads back the key and validates that `last_updated` in the returned JSON matches today's date. If not, raises `KVWriteVerificationError` and the workflow fails loudly.

### Error Handling
- HTTP 401: Invalid API token → fail loudly, open GitHub Issue
- HTTP 429: Rate limited → retry with 30s exponential backoff, max 3 attempts
- HTTP 5xx: Cloudflare error → retry 3 times, then fail and open GitHub Issue
