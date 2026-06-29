# 08 — Analytics Cards Specification

> **What this doc is:** The complete display specification for all five analytics card rows below the main waterfall chart. Covers layout, copy strings, colour rules, interaction rules, and the exact regime copy for Card Row 5.

---

## Overview

Five card rows appear directly beneath the main waterfall chart canvas. They are populated exclusively from the `analytics` object in `chart-data.json`. The UI never computes values — it only renders.

```
[ Main Waterfall Chart ]
[ Card Row 1: Window Snapshot          ]
[ Card Row 2: Multi-Period Returns      ]
[ Card Row 3: Weekday Intelligence      ]
[ Card Row 4: Gap Analysis              ]
[ Card Row 5: Volatility Regime         ]
```

---

## Card Row 1 — Window Snapshot

**Source fields:** `analytics.component_a`

| Stat | Label | Format |
|:---|:---|:---|
| `window_high.value` | `30-Day High` | `24,850.50` with date badge |
| `window_low.value` | `30-Day Low` | `23,415.20` with date badge |
| `net_change.points` + `net_change.pct` | `Period Change` | `+820.50 pts (+3.41%)` in green or `−512.10 pts (−2.06%)` in red |

**Colour rule:** All green/red colouring uses `net_change.direction`.

---

## Card Row 2 — Multi-Period Returns

**Source fields:** `analytics.card_row_2`

Displayed as a horizontal strip of 7 pill cards: `1W`, `2W`, `1M`, `3M`, `6M`, `1Y`, `YTD`.

Each pill shows:
- Period label (top)
- Percentage change (large, coloured)
- Point change (small, below)

**Important note displayed below the strip:**
> “Returns measured from today’s date, not the chart window start.”

**Colour rule:** Green if `direction: "gain"`, red if `direction: "loss"`.

---

## Card Row 3 — Weekday Intelligence

**Source fields:** `analytics.component_b`

### Lookback Toggle

A pill toggle above the table:
```
[ 30 Days ]  [ 3 Months ]  [ 1 Year ]  [ 3 Years ]
```
Default on first load: **1 Year**. The `30 Days` view is a drill-down.

> **Note:** `3 Months` and `3 Years` lookback periods require the pipeline to compute additional `3m` and `3y` keys in `analytics.component_b`. Add these to `build_chart_data.py` in Phase 2.

### Table Columns

| Column | Source field |
|:---|:---|
| Weekday | Key name |
| Sessions | `total_sessions` |
| Green | `positive_sessions` |
| Red | `negative_sessions` |
| Avg % | `avg_pct_change` (green/red) |
| Best Day | `best_session.value` + date |
| Worst Day | `worst_session.value` + date |
| vs. 1Y Avg | `deviation_from_1y` (shown only on 30d view) |

### Suppression Rule

If `suppressed: true` for a weekday row:
- Hide all stat values
- Show instead: `⛔ Insufficient data (N sessions) — stat suppressed`

### Warning Badge

On the **30 Days** view only, display an amber badge above the table:
> ⚠️ **Short-window signal.** Sample size is 4–5 sessions per weekday. A single macro event can distort these averages. Use the 1-Year view for structural decisions.

### Divergence Signal

For any weekday where `|deviation_from_1y| > 0.20` on the 30d view:
> 📊 Monday’s current −0.42% is 3.1× worse than its 1-year average of −0.13%. Likely driven by a recent macro event — treat with caution.

### Social Share Watermark

When the card row is shared/screenshotted (or a dedicated Share button is tapped), the exported image includes a footer line:
> `30-day sample, n=4 sessions | fundyourfreedom.in | Not investment advice`

---

## Card Row 4 — Gap Analysis

**Source fields:** `analytics.card_row_4`

| Stat | Label | Format |
|:---|:---|:---|
| `post_weekend_avg_pct` | `Post-Weekend Avg` | `+0.08%` in green |
| `post_holiday_avg_pct` | `Post-Holiday Avg` | `+0.31%` in green |
| `longest_green_streak.sessions` | `Longest Green Run` | `4 sessions (Jun 10–13)` |
| `longest_red_streak.sessions` | `Longest Red Run` | `3 sessions (Jun 3–5)` |
| `pct_days_above_30d_avg` | `Days Above Mean` | `63.6% of trading days` |

### Gap Definition Tooltip

An info icon (ⓘ) next to every gap stat shows on hover:
> “Gap = Friday closing price vs. Monday closing price — the actual NAV execution price a mutual fund investor receives. Not Friday Close vs. Monday Open.”

---

## Card Row 5 — Volatility Regime

**Source fields:** `analytics.card_row_5`

### Regime Header (Primary Signal)

Displayed prominently at the top of the card:

| `regime` | Icon | Header text |
|:---|:---|:---|
| `calm` | 🟢 | `CALM — Favours Lumpsum Deployment` |
| `elevated` | 🟡 | `ELEVATED — Consider Staggered Entry (STP)` |
| `high_volatility` | 🔴 | `HIGH VOLATILITY — Favours SIP / Pause Lumpsum` |

Below the header, display `regime_copy` from the JSON (pre-written copy string, not computed by the UI).

### Regime Copy Strings (authored in `build_chart_data.py`)

**Calm:**
> “Market swings are [X]% below the 1-year average. Conditions favour deploying a lumpsum or increasing your SIP amount.”

**Elevated:**
> “Market swings are [X]% above the 1-year average. Consider spreading a lumpsum over 2–3 tranches (STP) rather than a single deployment.”

**High Volatility:**
> “Market swings are [X]% above the 1-year average — well outside normal range. A systematic SIP provides better cost averaging than lumpsum right now.”

### Supporting Stats

| Stat | Label |
|:---|:---|
| `avg_daily_swing_pts` + `avg_daily_swing_pct` | `Avg Daily Swing` |
| `norm_1y_swing_pts` | `1-Year Norm` |
| `high_vol_days` | `High-Swing Days (this window)` |
| `calm_days` | `Calm Days (this window)` |
| `intra_period_drawdown.pct` | `Max Intra-Window Drawdown` |
