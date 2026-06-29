# 06 — NSE Holiday Calendar

> **What this doc is:** The rules for maintaining `pipeline/nse_holidays_2026.json`, how holidays are sourced, and how the pipeline uses this file.

---

## Purpose

The NSE declares a fixed list of trading holidays each year, typically published in December for the following year. These are distinct from general public holidays — not every public holiday is an NSE holiday and vice versa.

The `nse_holidays_2026.json` file is the single source of truth for holiday classification in the pipeline. Both `fetch_nifty.py` (to decide whether to run) and `build_chart_data.py` (to classify day types) read from this file.

---

## File Format

```json
{
  "year": 2026,
  "source": "NSE India official holiday list",
  "last_verified": "2026-01-01",
  "holidays": [
    { "date": "2026-01-26", "name": "Republic Day" },
    { "date": "2026-03-19", "name": "Holi" },
    { "date": "2026-04-02", "name": "Good Friday" },
    { "date": "2026-04-14", "name": "Dr. Ambedkar Jayanti" },
    { "date": "2026-04-30", "name": "Maharashtra Day" },
    { "date": "2026-06-17", "name": "Eid-ul-Adha (Bakri Id)" },
    { "date": "2026-08-15", "name": "Independence Day" },
    { "date": "2026-08-27", "name": "Ganesh Chaturthi" },
    { "date": "2026-10-02", "name": "Gandhi Jayanti" },
    { "date": "2026-10-22", "name": "Dussehra" },
    { "date": "2026-11-10", "name": "Diwali Laxmi Pujan" },
    { "date": "2026-11-11", "name": "Diwali Balipratipada" },
    { "date": "2026-11-25", "name": "Gurunanak Jayanti" },
    { "date": "2026-12-25", "name": "Christmas" }
  ]
}
```

> **Note:** The dates above are illustrative placeholders. The actual list must be verified against the official NSE circular published at `nseindia.com` before the start of each year.

---

## Annual Update Procedure

Each December, before the new year begins:

1. Visit `nseindia.com → Resources → Trading Holidays`
2. Download the official PDF for the upcoming year
3. Update `nse_holidays_2026.json` (create a new file for the new year: `nse_holidays_2027.json`)
4. Update `pipeline/fetch_nifty.py` and `pipeline/build_chart_data.py` to reference the new filename
5. Run `Actions → Manual Run → dry_run: true` to verify no unexpected holiday/trading day misclassifications
6. Commit with message: `data: update NSE holiday calendar for YYYY`

---

## Muharram and Moveable Feasts

Certain NSE holidays (Muharram, Eid dates, etc.) are announced only 1–2 weeks in advance as they depend on moon sighting. The pipeline handles this as follows:

- The holiday file is the ground truth
- When a moveable holiday is announced, update the JSON and commit immediately
- If the daily cron runs on an unregistered holiday (market is actually closed but not in the file), `fetch_nifty.py` will receive a market-closed error from NSE and fall back to yfinance — which also returns no data for that date — and exit cleanly with a no-op
- A `missing_holiday` flag in the Status file tracks any such gaps for manual correction

---

## How the Pipeline Uses This File

| Script | Usage |
|:---|:---|
| `fetch_nifty.py --check-only` | Returns exit code `1` (skip run) if today's date is in the holiday list |
| `build_chart_data.py` | Classifies each calendar day as `trading`, `weekend`, or `nse_holiday` |
| `build_chart_data.py` | Attaches `holiday_name` field to `nse_holiday` day entries |
| `build_chart_data.py` | Computes `post_holiday_avg_pct` in Card Row 4 by identifying all holidays in the 1Y lookback window |
