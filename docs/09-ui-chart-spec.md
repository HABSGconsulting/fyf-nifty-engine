# 09 — UI Chart Specification

> **What this doc is:** The complete rendering spec for the main waterfall chart in `fyf-nifty-ui`. This is the reference document the frontend developer works from. It describes every visual element, colour value, SVG behaviour, and interaction rule.

---

## Technology Stack (UI Repo)

| Layer | Choice | Reason |
|:---|:---|:---|
| Hosting | Cloudflare Pages | Zero cost, global CDN, auto-deploy on push |
| Chart rendering | Native SVG + D3.js v7 (scale math only) | Lightweight, hardware-accelerated, no vendor lock-in |
| Styling | CSS custom properties + vanilla CSS | No framework needed for this single-page component |
| Tooltip | Vanilla JS `mouseover` / `touchstart` | No jQuery, no library |
| Data fetch | `fetch('/api/nifty-data')` | Single call, returns pre-computed JSON |

**Explicitly banned:** TradingView widget, Highcharts, ApexCharts, Recharts, any enterprise charting library. All of these are bloated for this use case and introduce unnecessary JS bundle weight.

---

## Canvas Layout

```
[  Chart Header: "NIFTY 50 — 30-Day Calendar View"  last updated: Jun 29  ]
[─────────────────────────────────────────────────────────────────]
[  Y-Axis  |          SVG Chart Body (31 columns)          ]
[          |   Mon  Tue  Wed  [Sat]  [Sun]  Mon  Tue ...  ]
[─────────────────────────────────────────────────────────────────]
[  X-Axis date labels (colour-badged by weekday)           ]
```

---

## Column Rules

- Every calendar day = one fixed-width column. **No date skipping. No dynamic column compression.**
- Column width is computed as: `chart_width / 31` (or `/30` for February windows)
- All 31 columns are equal width regardless of trading/non-trading status

---

## Trading Day Column (Green / Red Bar)

| Property | Rule |
|:---|:---|
| Bar colour (gain) | `#22c55e` (green-500) |
| Bar colour (loss) | `#ef4444` (red-500) |
| Bar opacity | `0.85` |
| Bar x position | Column centre minus half bar width |
| Bar width | `column_width * 0.55` (leaves breathing room) |
| Bar y (SVG top) | `yScale(bar_top)` from JSON |
| Bar height | `yScale(bar_base) - yScale(bar_top)` |
| Minimum bar height | `2px` (prevents zero-height bars on flat sessions) |

---

## Non-Trading Day Column (Weekend / Holiday)

| Property | Rule |
|:---|:---|
| Background fill | `#1e293b` (dark slate, clearly differentiated from chart background) |
| Full column height | Spans entire chart body from top to bottom |
| No data elements | No bars, no dots, no lines inside this column |
| Label | Small centred text: `SAT`, `SUN`, or holiday short name |
| Label colour | `#475569` (muted slate) |

---

## Trajectory Bridge Lines

| Property | Rule |
|:---|:---|
| Line y position | `yScale(bridge_y)` from `bridges` array |
| Line x start | Right edge of last trading column before the gap |
| Line x end | Left edge of first trading column after the gap |
| Stroke colour | `#94a3b8` (slate-400) |
| Stroke width | `1px` |
| Stroke dash | `4, 4` |
| No arrowhead | Clean horizontal line only |

---

## X-Axis Weekday Badges

Each date label on the X-axis uses a background badge colour by weekday:

| Weekday | Badge background | Text colour |
|:---|:---|:---|
| Monday | `#dbeafe` (blue-100) | `#1e40af` (blue-800) |
| Tuesday | `#ede9fe` (violet-100) | `#5b21b6` (violet-800) |
| Wednesday | `#dcfce7` (green-100) | `#166534` (green-800) |
| Thursday | `#fef9c3` (yellow-100) | `#854d0e` (yellow-800) |
| Friday | `#ffedd5` (orange-100) | `#9a3412` (orange-800) |
| Saturday | `#f1f5f9` (slate-100) | `#475569` (slate-600) |
| Sunday | `#f1f5f9` (slate-100) | `#475569` (slate-600) |
| NSE Holiday | `#fce7f3` (pink-100) | `#9d174d` (pink-800) |

---

## Y-Axis

- Computed from D3 `scaleLinear` with domain `[window_low * 0.995, window_high * 1.005]` (5 point padding)
- 5–7 horizontal gridlines, stroke `#1e293b`, width `1px`, opacity `0.5`
- Y-axis labels: NIFTY values formatted as `24,850` (no decimal on axis, 2dp only in tooltip)
- Right-aligned, outside the chart body

---

## Tooltip Specification

### Trigger
- Desktop: `mouseover` on the column's invisible full-height hit area (not just the bar)
- Mobile: `touchstart` on same hit area

### Trading Day Tooltip

```
┌───────────────────────────┐
│  Friday, June 27th          │
│  Close:  24,850.50          │
│  ▲ +249.30 (+1.01%)         │  ← green text
└───────────────────────────┘
```

For a loss day: `▼ −312.10 (−1.24%)` in red text.

### Non-Trading Day Tooltip

```
┌───────────────────────────┐
│  Saturday, June 28th        │
│  Market Closed (Weekend)    │
└───────────────────────────┘
```

For a holiday: `Market Closed (Diwali Laxmi Pujan)`

### Tooltip Positioning
- Appears above the hovered column
- Flips to below if within 80px of top edge
- Flips left-aligned if within 120px of right edge
- `z-index: 9999`, `pointer-events: none`

---

## Mobile Behaviour

- Chart is horizontally scrollable on screens narrower than `640px`
- Minimum column width: `18px` (prevents unreadable compression)
- Touch tooltip dismisses on second tap or tap outside the chart
- Analytics cards stack vertically below the chart on mobile
