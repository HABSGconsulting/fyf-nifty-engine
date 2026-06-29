# 05 — JSON Schema Reference

> **What this doc is:** The complete, field-by-field reference for `chart-data.json` — the single payload produced by the engine and consumed by the UI. This is the contract between the two repos.

---

## Overview

`chart-data.json` is a flat, self-contained JSON object. It contains everything the UI needs to render the chart and all five analytics card rows. The UI must never perform any calculations — it only reads values and renders them.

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
    "card_row_5": { ... }
  }
}
```

---

## `meta` Object

| Field | Type | Description |
|:---|:---|:---|
| `last_updated` | string | ISO 8601 datetime with IST offset: `2026-06-29T16:05:12+05:30` |
| `window_start` | string | `YYYY-MM-DD` — first date in the 31-day calendar window |
| `window_end` | string | `YYYY-MM-DD` — last date in the 31-day calendar window |
| `trading_days_in_window` | int | Count of days with `type: "trading"` |
| `source` | string | `"nse_primary"` or `"yfinance_fallback"` |
| `schema_version` | string | `"1.0"` — increment when schema changes |

---

## `days` Array

One entry per calendar date in the window. Always 30 or 31 entries. Sorted ascending by date.

### Trading Day Entry

```json
{
  "date": "2026-06-27",
  "type": "trading",
  "weekday": "Friday",
  "weekday_short": "Fri",
  "weekday_index": 4,
  "close": 24850.50,
  "prev_close": 24601.20,
  "pct_change": 1.01,
  "direction": "gain",
  "bar_base": 24601.20,
  "bar_top": 24850.50
}
```

| Field | Type | Description |
|:---|:---|:---|
| `date` | string | `YYYY-MM-DD` |
| `type` | string | `"trading"` |
| `weekday` | string | Full name: `"Monday"` – `"Friday"` |
| `weekday_short` | string | `"Mon"` – `"Fri"` |
| `weekday_index` | int | 0=Monday, 4=Friday |
| `close` | float | NIFTY 50 closing value, 2dp |
| `prev_close` | float | Previous trading session's close |
| `pct_change` | float | `((close - prev_close) / prev_close) * 100`, 2dp |
| `direction` | string | `"gain"` or `"loss"` |
| `bar_base` | float | Lower bound of SVG rect = `min(close, prev_close)` |
| `bar_top` | float | Upper bound of SVG rect = `max(close, prev_close)` |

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

One entry per contiguous non-trading band (weekend or holiday sequence). Used by the UI to draw dashed horizontal connector lines.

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
| `bridge_y` | float | The closing value of the last trading day before the gap |
| `start_date` | string | First non-trading date in the band |
| `end_date` | string | Last non-trading date in the band |
| `reason` | string | `"weekend"` or `"nse_holiday"` or `"weekend+holiday"` |

---

## `analytics.component_a` — Period Extremes

```json
{
  "window_high": { "value": 25100.00, "date": "2026-06-12" },
  "window_low":  { "value": 23950.00, "date": "2026-05-31" },
  "net_change":  { "points": 820.50, "pct": 3.41, "direction": "gain" }
}
```

---

## `analytics.component_b` — Weekday Matrix

```json
{
  "30d": {
    "Monday": {
      "total_sessions": 4,
      "positive_sessions": 1,
      "negative_sessions": 3,
      "avg_pct_change": -0.42,
      "best_session": { "value": 0.91, "date": "2026-06-09" },
      "worst_session": { "value": -1.10, "date": "2026-06-02" },
      "suppressed": false,
      "deviation_from_1y": -0.29
    },
    ...
  },
  "1y": {
    "Monday": {
      "total_sessions": 52,
      "avg_pct_change": -0.13,
      ...
    },
    ...
  }
}
```

`suppressed: true` is set when `total_sessions < 3`. The UI must hide the stat values and show a suppression notice instead.

---

## `analytics.card_row_2` — Multi-Period Returns

```json
{
  "1w":  { "points": 301.20, "pct": 1.22, "direction": "gain" },
  "2w":  { "points": -215.40, "pct": -0.87, "direction": "loss" },
  "1m":  { "points": 843.10, "pct": 3.52, "direction": "gain" },
  "3m":  { "points": 1740.00, "pct": 7.53, "direction": "gain" },
  "6m":  { "points": 2601.50, "pct": 11.69, "direction": "gain" },
  "1y":  { "points": 4120.30, "pct": 19.88, "direction": "gain" },
  "ytd": { "points": 1950.00, "pct": 8.51, "direction": "gain" }
}
```

All periods anchor to today's calendar date, not the waterfall window start.

---

## `analytics.card_row_4` — Gap Analysis

```json
{
  "post_weekend_avg_pct": 0.08,
  "post_holiday_avg_pct": 0.31,
  "longest_green_streak": { "sessions": 4, "start_date": "2026-06-10", "end_date": "2026-06-13" },
  "longest_red_streak": { "sessions": 3, "start_date": "2026-06-03", "end_date": "2026-06-05" },
  "pct_days_above_30d_avg": 63.6,
  "gap_definition": "Friday Close to Monday Close (NAV execution basis)"
}
```

---

## `analytics.card_row_5` — Volatility Regime

```json
{
  "avg_daily_swing_pts": 142.30,
  "avg_daily_swing_pct": 0.57,
  "norm_1y_swing_pts": 198.10,
  "swing_ratio": 0.718,
  "regime": "calm",
  "regime_label": "Calm — Favours Lumpsum Deployment",
  "regime_copy": "Market swings are 28% below the 1-year average. Conditions favour deploying a lumpsum or increasing SIP amount.",
  "high_vol_days": 2,
  "calm_days": 14,
  "intra_period_drawdown": { "points": -512.40, "pct": -2.06 }
}
```

### Regime Classification Rules

| `regime` value | `swing_ratio` condition | `regime_label` |
|:---|:---|:---|
| `"calm"` | `< 0.75` | `"Calm — Favours Lumpsum Deployment"` |
| `"elevated"` | `>= 0.75 AND < 1.5` | `"Elevated — Consider Staggered Entry (STP)"` |
| `"high_volatility"` | `>= 1.5` | `"High Volatility — Favours SIP / Pause Lumpsum"` |

---

## Schema Versioning Rule

If any field is added, renamed, or removed, increment `meta.schema_version`. The UI must check `schema_version` on load and display a `"Chart update in progress"` banner if it encounters an unexpected version, rather than silently breaking.
