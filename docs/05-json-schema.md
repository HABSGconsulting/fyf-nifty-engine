# 05 — JSON Schema Reference (v1.1)

> **What this doc is:** The complete, field-by-field reference for `chart-data.json` — the single payload produced by the engine and consumed by the UI. This is the contract between the two repos.
>
> **Schema version:** `1.1` — upgraded from 1.0 to add OHLCV, technicals (SMA, RSI), rolling analytics (52W high/low, monthly returns), `flat` direction value, and precise volatility thresholds.

---

## Design Principles

1. **The UI never computes — it only renders.** Every number, label, copy string, and classification is pre-computed by the Python pipeline.
2. **Every calendar day is present.** No date skipping. Weekends and holidays are explicit entries, not gaps.
3. **Future-proof from Day 1.** OHLCV and technical fields are stored now so Phase 2+ charts (candlestick, volume, MA overlays) have full historical data without a backfill exercise.
4. **Schema versioning is mandatory.** Any field addition, rename, or removal increments `schema_version`. The UI checks this on load.

---

## Top-Level Structure

```json
{
  "meta": { ... },
  "days": [ ... ],
  "bridges": [ ... ],
  "analytics": {
    "component_a": { ... },
    "component_b": { ... },
    "card_row_2": { ... },
    "card_row_4": { ... },
    "card_row_5": { ... },
    "rolling": { ... }
  }
}
```

---

## `meta` Object

| Field | Type | Description |
|:---|:---|:---|
| `last_updated` | string | ISO 8601 datetime with IST offset: `2026-06-30T16:05:12+05:30` |
| `window_start` | string | `YYYY-MM-DD` — first date in the 31-day calendar window |
| `window_end` | string | `YYYY-MM-DD` — last date in the 31-day calendar window |
| `trading_days_in_window` | int | Count of days with `type: "trading"` in the window |
| `source` | string | `"nse_primary"` or `"yfinance_fallback"` |
| `schema_version` | string | `"1.1"` — increment on any field change |

### Schema Version Rule

If any field is **added, renamed, or removed**, increment `schema_version`. The UI must check this on load and display a `"Chart update in progress — please refresh shortly"` banner if it encounters an unexpected version, rather than silently breaking.

---

## `days` Array

One entry per calendar date in the 31-day window. Always 30 or 31 entries. Sorted ascending by date.

---

### Trading Day Entry (v1.1 — Full)

```json
{
  "date": "2026-06-30",
  "type": "trading",
  "weekday": "Tuesday",
  "weekday_short": "Tue",
  "weekday_index": 1,

  "open": 24610.00,
  "high": 24890.00,
  "low": 24580.00,
  "close": 24850.50,
  "prev_close": 24601.20,
  "volume": 189450000,

  "pct_change": 1.01,
  "direction": "gain",
  "intraday_range_pts": 310.00,
  "intraday_range_pct": 1.26,

  "bar_base": 24601.20,
  "bar_top": 24850.50,

  "sma_20": 24430.10,
  "sma_50": 23980.50,
  "sma_200": 23105.00,
  "above_sma_200": true,
  "rsi_14": 61.40,

  "significant_move": false
}
```

#### Field Reference — Trading Day

| Field | Type | Description |
|:---|:---|:---|
| `date` | string | `YYYY-MM-DD` |
| `type` | string | `"trading"` |
| `weekday` | string | Full name: `"Monday"` – `"Friday"` |
| `weekday_short` | string | `"Mon"` – `"Fri"` |
| `weekday_index` | int | 0=Monday, 1=Tuesday, …, 4=Friday |
| `open` | float | NSE opening value, 2dp |
| `high` | float | Intraday high, 2dp |
| `low` | float | Intraday low, 2dp |
| `close` | float | NIFTY 50 closing value, 2dp |
| `prev_close` | float | Previous trading session's close, 2dp |
| `volume` | int | Total traded volume (shares), whole number |
| `pct_change` | float | `((close − prev_close) / prev_close) × 100`, 2dp |
| `direction` | string | `"gain"` if close > prev_close · `"loss"` if close < prev_close · `"flat"` if equal |
| `intraday_range_pts` | float | `high − low`, 2dp |
| `intraday_range_pct` | float | `((high − low) / prev_close) × 100`, 2dp |
| `bar_base` | float | `min(close, prev_close)` — SVG rect bottom |
| `bar_top` | float | `max(close, prev_close)` — SVG rect top |
| `sma_20` | float | 20-day simple moving average of close, 2dp |
| `sma_50` | float | 50-day simple moving average of close, 2dp |
| `sma_200` | float | 200-day simple moving average of close, 2dp |
| `above_sma_200` | bool | `true` if close > sma_200 |
| `rsi_14` | float | 14-period Wilder RSI of close, 2dp |
| `significant_move` | bool | `true` if `abs(pct_change) > 1.0` — Phase 4 news tagging trigger |

#### `direction` Values

| Value | Condition | Bar colour |
|:---|:---|:---|
| `"gain"` | `close > prev_close` | `#22c55e` (green-500) |
| `"loss"` | `close < prev_close` | `#ef4444` (red-500) |
| `"flat"` | `close == prev_close` | `#94a3b8` (slate-400) |

> **Note on SMA availability:** SMA-200 requires 200 days of history. For the first run, if fewer than 200 days of snapshots exist, `sma_200` and `above_sma_200` are `null`. The pipeline backfill script (`pipeline/backfill.py`) populates the `data/snapshots/` history required for full SMA computation.

---

### Weekend Entry

```json
{
  "date": "2026-06-28",
  "type": "weekend",
  "weekday": "Saturday",
  "weekday_short": "Sat",
  "weekday_index": 5
}
```

---

### NSE Holiday Entry

```json
{
  "date": "2026-08-15",
  "type": "nse_holiday",
  "weekday": "Saturday",
  "weekday_short": "Sat",
  "weekday_index": 5,
  "holiday_name": "Independence Day"
}
```

---

## `bridges` Array

One entry per contiguous non-trading band (weekend or holiday sequence). Used by the UI to draw dashed horizontal connector lines across grey columns.

```json
[
  {
    "bridge_y": 24850.50,
    "start_date": "2026-06-28",
    "end_date": "2026-06-29",
    "reason": "weekend"
  }
]
```

| Field | Type | Description |
|:---|:---|:---|
| `bridge_y` | float | Closing value of the last trading day before the gap |
| `start_date` | string | First non-trading date in the band |
| `end_date` | string | Last non-trading date in the band |
| `reason` | string | `"weekend"` · `"nse_holiday"` · `"weekend+holiday"` |

---

## `analytics.component_a` — Window Snapshot (Card Row 1)

```json
{
  "window_high": { "value": 25100.00, "date": "2026-06-12" },
  "window_low":  { "value": 23950.00, "date": "2026-05-31" },
  "net_change":  { "points": 820.50, "pct": 3.41, "direction": "gain" }
}
```

- `window_high` / `window_low`: max and min **close** values within the 31-day window (trading days only)
- `net_change`: difference between the **last close** in the window and the **first close** in the window

---

## `analytics.component_b` — Weekday Matrix (Card Row 3)

Two lookback keys in Phase 1: `"30d"` and `"1y"`. Phase 2 adds `"3m"` and `"3y"`.

```json
{
  "30d": {
    "Monday": {
      "total_sessions": 4,
      "positive_sessions": 1,
      "negative_sessions": 3,
      "flat_sessions": 0,
      "avg_pct_change": -0.42,
      "best_session": { "value": 0.91, "date": "2026-06-09" },
      "worst_session": { "value": -1.10, "date": "2026-06-02" },
      "suppressed": false,
      "deviation_from_1y": -0.29
    }
  },
  "1y": {
    "Monday": {
      "total_sessions": 52,
      "positive_sessions": 27,
      "negative_sessions": 24,
      "flat_sessions": 1,
      "avg_pct_change": -0.13,
      "best_session": { "value": 2.14, "date": "2025-11-18" },
      "worst_session": { "value": -2.67, "date": "2026-04-07" },
      "suppressed": false,
      "deviation_from_1y": null
    }
  }
}
```

### Suppression Rule

`suppressed: true` is set when `total_sessions < 3`. The UI must hide all stat values and show:
> ⛔ `Insufficient data (N sessions) — stat suppressed`

### `deviation_from_1y`

- On the `30d` object: `avg_pct_change_30d − avg_pct_change_1y` for that weekday
- On the `1y` object: always `null` (it is its own baseline)

---

## `analytics.card_row_2` — Multi-Period Returns (Card Row 2)

All periods anchor to **today's calendar date**, not the waterfall window start.

```json
{
  "1w":  { "points": 301.20,   "pct": 1.22,   "direction": "gain" },
  "2w":  { "points": -215.40,  "pct": -0.87,  "direction": "loss" },
  "1m":  { "points": 843.10,   "pct": 3.52,   "direction": "gain" },
  "3m":  { "points": 1740.00,  "pct": 7.53,   "direction": "gain" },
  "6m":  { "points": 2601.50,  "pct": 11.69,  "direction": "gain" },
  "1y":  { "points": 4120.30,  "pct": 19.88,  "direction": "gain" },
  "ytd": { "points": 1950.00,  "pct": 8.51,   "direction": "gain" }
}
```

| Key | Lookback |
|:---|:---|
| `1w` | Last 5 trading sessions |
| `2w` | Last 10 trading sessions |
| `1m` | Last 21 trading sessions |
| `3m` | Last 63 trading sessions |
| `6m` | Last 126 trading sessions |
| `1y` | Last 252 trading sessions |
| `ytd` | Jan 1 of current year to today |

---

## `analytics.card_row_4` — Gap Analysis (Card Row 4)

```json
{
  "post_weekend_avg_pct": 0.08,
  "post_holiday_avg_pct": 0.31,
  "longest_green_streak": { "sessions": 4, "start_date": "2026-06-10", "end_date": "2026-06-13" },
  "longest_red_streak":   { "sessions": 3, "start_date": "2026-06-03", "end_date": "2026-06-05" },
  "pct_days_above_30d_avg": 63.6,
  "gap_definition": "Friday Close to Monday Close (NAV execution basis)"
}
```

| Field | Description |
|:---|:---|
| `post_weekend_avg_pct` | Mean `pct_change` of all Monday sessions in the 1-year window |
| `post_holiday_avg_pct` | Mean `pct_change` of the first trading session after each NSE holiday in the 1-year window |
| `longest_green_streak` | Max consecutive `direction: "gain"` sessions in the 31-day window |
| `longest_red_streak` | Max consecutive `direction: "loss"` sessions in the 31-day window |
| `pct_days_above_30d_avg` | % of trading sessions in window where `close > mean(all closes in window)` |
| `gap_definition` | Static label string — rendered in the UI tooltip |

---

## `analytics.card_row_5` — Volatility Regime (Card Row 5)

```json
{
  "avg_daily_swing_pts": 142.30,
  "avg_daily_swing_pct": 0.57,
  "norm_1y_swing_pts": 198.10,
  "swing_ratio": 0.718,
  "regime": "calm",
  "regime_label": "Calm — Favours Lumpsum Deployment",
  "regime_copy": "Market swings are 28% below the 1-year average. Conditions favour deploying a lumpsum or increasing your SIP amount.",
  "high_vol_days": 2,
  "calm_days": 14,
  "intra_period_drawdown": { "points": -512.40, "pct": -2.06 }
}
```

### Regime Classification (Exact Thresholds)

| `regime` | `swing_ratio` condition | `regime_label` |
|:---|:---|:---|
| `"calm"` | `< 0.75` | `"Calm — Favours Lumpsum Deployment"` |
| `"elevated"` | `>= 0.75 AND < 1.5` | `"Elevated — Consider Staggered Entry (STP)"` |
| `"high_volatility"` | `>= 1.5` | `"High Volatility — Favours SIP / Pause Lumpsum"` |

where `swing_ratio = avg_daily_swing_pts / norm_1y_swing_pts`

### Volatility Day Classification (Exact Thresholds)

| Classification | Condition | Stored in |
|:---|:---|:---|
| High-volatility day | `intraday_range_pts > 1.5 × avg_daily_swing_pts` (1Y norm) | counted in `high_vol_days` |
| Calm day | `intraday_range_pts < 0.5 × avg_daily_swing_pts` (1Y norm) | counted in `calm_days` |

### Regime Copy Strings

Pre-written by `build_chart_data.py`. The UI renders the string — it never computes it.

**Calm:** `"Market swings are [X]% below the 1-year average. Conditions favour deploying a lumpsum or increasing your SIP amount."`

**Elevated:** `"Market swings are [X]% above the 1-year average. Consider spreading a lumpsum over 2–3 tranches (STP) rather than a single deployment."`

**High Volatility:** `"Market swings are [X]% above the 1-year average — well outside normal range. A systematic SIP provides better cost averaging than lumpsum right now."`

---

## `analytics.rolling` — 52-Week Range + Monthly Returns (NEW in v1.1)

```json
{
  "52w_high": { "value": 26277.35, "date": "2025-09-27" },
  "52w_low":  { "value": 21964.60, "date": "2026-04-07" },
  "distance_from_52w_high_pct": -5.43,
  "distance_from_52w_low_pct": 13.15,
  "monthly_returns": {
    "2026-01": { "pct": 2.10,  "direction": "gain" },
    "2026-02": { "pct": -1.40, "direction": "loss" },
    "2026-03": { "pct": 3.80,  "direction": "gain" },
    "2026-04": { "pct": -4.20, "direction": "loss" },
    "2026-05": { "pct": 5.10,  "direction": "gain" },
    "2026-06": { "pct": 1.30,  "direction": "gain" }
  }
}
```

| Field | Description |
|:---|:---|
| `52w_high` | Highest close in the trailing 252 trading sessions, with date |
| `52w_low` | Lowest close in the trailing 252 trading sessions, with date |
| `distance_from_52w_high_pct` | `((today_close − 52w_high) / 52w_high) × 100` — always negative or zero |
| `distance_from_52w_low_pct` | `((today_close − 52w_low) / 52w_low) × 100` — always positive or zero |
| `monthly_returns` | Keyed by `YYYY-MM`. Value = last close of month vs first close of month. Last 12 months rolling. |

---

## Complete Payload Size Estimate

| Component | Approx size |
|:---|:---|
| `meta` | ~200 bytes |
| `days` (31 entries × ~400 bytes each) | ~12 KB |
| `bridges` (2–5 entries) | ~400 bytes |
| `analytics.*` | ~3 KB |
| **Total uncompressed** | **~16 KB** |
| **Total gzip compressed (edge delivery)** | **~4 KB** |

Edge delivery via Cloudflare KV with `Cache-Control: public, max-age=3600` — sub-50ms to any global location.

---

## Changelog

| Version | Date | Changes |
|:---|:---|:---|
| `1.0` | 2026-06-29 | Initial schema — waterfall chart + 5 card rows |
| `1.1` | 2026-06-30 | Added `open`, `high`, `low`, `volume` · Added `intraday_range_pts/pct` · Added `sma_20`, `sma_50`, `sma_200`, `above_sma_200`, `rsi_14` · Added `significant_move` flag · Added `flat` as third `direction` value · Added `flat_sessions` to weekday matrix · Added `analytics.rolling` block (52W range + monthly returns) · Locked exact volatility thresholds (1.5× / 0.5×) · Added payload size estimate |
