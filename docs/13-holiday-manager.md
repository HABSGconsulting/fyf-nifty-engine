# 13 — Holiday Manager: Predictive Auto-Acquisition Pipeline

> **What this doc is:** Full technical specification for `pipeline/holiday_manager.py` — the module responsible for ensuring a valid NSE holiday calendar file exists for the current year AND the next year (when in Q4). This module is called by `fetch_nifty.py` as its first step every day.

---

## The Problem This Solves

The pipeline reads `pipeline/nse_holidays_{YYYY}.json` every day. On January 1st of a new year, if that file doesn’t exist, one of two outcomes occurs:

- **Without this module:** `FileNotFoundError` — script crashes — KV not updated — chart goes blank
- **With this module:** Three-tier failover activates — file is acquired or generated — pipeline continues — admin is alerted

---

## Design Principles

1. **Predictive look-ahead, not reactive.** Don’t wait for January 1st. Start acquiring next year’s file on October 1st.
2. **Zero crash path.** Every tier has a try/except. Tier 3 always succeeds. The pipeline never throws `FileNotFoundError`.
3. **Silent failover is dangerous.** If Tier 3 activates, an alert fires immediately. Admin knows within minutes.
4. **Committed to the repo.** Files written to disk during a GitHub Actions run are ephemeral. The workflow must `git commit + push` any newly acquired file or it disappears when the runner terminates.
5. **Schema consistency.** All acquired files are normalised to our v1.1 schema before being written. No downstream adapter needed.

---

## Look-Ahead Trigger Logic

```
Daily Cron (4:05 PM IST)
        │
        ▼
  Is current month >= October?
  ┌──────┴──────┐
 [YES]          [NO]
  │               │
  │          ensure(current_year)
  │
  ensure(current_year)
  ensure(next_year)     ← look-ahead
```

From **October 1st** onward, the module checks for both `nse_holidays_{YYYY}.json` and `nse_holidays_{YYYY+1}.json`. NSE typically releases the next year’s circular in November or December, so this gives a 3-month window for Tier 1 to succeed cleanly.

---

## Three-Tier Failover Architecture

```
Acquisition requested for year YYYY
        │
        ▼
┌─────────────────────────────────────────────────┐
│ TIER 1: NSE holiday-master API                           │
│ requests.Session() cookie dance                          │
│ Endpoint: nseindia.com/api/holiday-master?type=trading   │
│ Pre-flight: GET nseindia.com (captures session cookies)  │
└─────────────────────────────────────────────────┘
        │ FAIL (403, timeout, schema change, zero results)
        ▼
┌─────────────────────────────────────────────────┐
│ TIER 2: Zerodha MarketIntel public page                  │
│ URL: zerodha.com/marketintel/holiday-calendar/           │
│ Method: HTML scrape with BeautifulSoup                   │
│ No auth, no API key, no subscription required            │
│ Zerodha’s own business depends on this page being live   │
└─────────────────────────────────────────────────┘
        │ FAIL (site down, HTML structure changed)
        ▼
┌─────────────────────────────────────────────────┐
│ TIER 3: Algorithmic fallback                             │
│ Hardcodes 3 fixed national holidays (weekdays only):     │
│   Jan 26 Republic Day                                    │
│   Aug 15 Independence Day (if weekday)                   │
│   Oct 2  Gandhi Jayanti (if weekday)                     │
│ Sets warning_fallback: true in _meta                     │
│ Fires GitHub Issue + optional webhook alert              │
└─────────────────────────────────────────────────┘
        │
        ▼
  git add + git commit + git push
  (file survives after GitHub Actions runner exits)
```

---

## Source Verification

### Why Not Zerodha Kite API

Zerodha’s Kite Connect API does have a holiday endpoint but requires a paid subscription (₹500–₹2000/month) and an API key. Not suitable as a free automated source.

### Why Not Groww API

Groww’s trading API is paid (₹499/month) and requires account registration. Ruled out.

### Why Zerodha MarketIntel Page (Tier 2)

- URL: `https://zerodha.com/marketintel/holiday-calendar/`
- No authentication, no subscription, publicly accessible
- Zerodha’s own compliance and customer operations depend on this page being accurate and live
- Lists both NSE and BSE holidays (they are identical for equity segment)
- Verified accurate against NSE circular CMTR71775 for all 15 holidays in 2026
- Scraping it with BeautifulSoup is stable because the holiday table structure is simple and unlikely to change frequently

### Why NSE API (Tier 1)

- Official source — most authoritative
- Endpoint: `https://www.nseindia.com/api/holiday-master?type=trading`
- Returns JSON with `tradingDate` and `description` fields per entry
- Requires session cookie dance: GET homepage first to capture cookies, then hit the API
- Must use `requests.Session()` with a full cookie jar — `urllib` only captures the last `Set-Cookie` header and fails ~80% of the time against NSE
- Most likely to fail on cloud IPs (GitHub Actions) due to NSE’s anti-scraper measures — hence it is Tier 1 (try first) but Tier 2 is the more reliable workhorse

### Why NOT a Community GitHub Mirror (Gemini’s suggestion)

Gemini’s blueprint referenced `github.com/stock-market-india/holidays` as a Tier 2 mirror. **This repository does not exist.** Using a fictional URL as a production fallback would cause silent, undetectable failures. Rejected.

---

## Critical Implementation Notes

### 1. Use `requests.Session()`, not `urllib`

NSE sets multiple `Set-Cookie` headers per response. `urllib.request` only captures the last one. `requests.Session()` handles the full cookie jar automatically and is already a pipeline dependency for `fetch_nifty.py`.

### 2. Weekends Are NOT in the Holiday File

The holiday file contains **only weekday trading closures**. Weekends are handled separately by the pipeline via `weekday_index`. Gemini’s Tier 3 incorrectly added Saturday/Sunday entries — this would corrupt the pipeline’s day classification logic. Tier 3 only outputs the 3 fixed national holidays that fall on weekdays.

### 3. Files Must Be Git-Committed After Acquisition

GitHub Actions runners are ephemeral. Any file written to disk during a workflow run disappears when the runner exits. After acquiring a new holiday file, the workflow must:

```bash
git config user.email "actions@github.com"
git config user.name "GitHub Actions"
git add pipeline/nse_holidays_YYYY.json
git commit -m "auto: acquire nse_holidays_YYYY.json via [tier]"
git push
```

The `daily-engine.yml` workflow must include `write` permissions on `contents` for this to work.

### 4. Schema Normalisation Before Write

All three tiers output raw data in different formats. Before writing to disk, the module normalises to our standard schema:

```json
{
  "_meta": {
    "year": 2027,
    "source": "tier1_nse_api | tier2_zerodha_scrape | tier3_algorithmic",
    "source_url": "...",
    "acquired_at": "2026-10-15T16:05:22+05:30",
    "warning_fallback": false
  },
  "trading_holidays": [
    {
      "date": "2027-01-26",
      "weekday": "Tuesday",
      "name": "Republic Day",
      "name_short": "Republic Day"
    }
  ],
  "weekend_holidays_reference": []
}
```

`warning_fallback: true` is set only when Tier 3 activates. The UI checks this flag and displays an amber banner if true.

---

## Alert Channels

| Trigger | Alert method |
|:---|:---|
| Tier 3 activates | GitHub Issue opened via `GH_TOKEN` (always available in Actions) |
| Tier 3 activates | Optional webhook POST to `ALERT_WEBHOOK_URL` secret (Slack/Telegram) |
| Next-year file acquired via Tier 1 or 2 | Info log in Actions run only — no alert needed |
| All tiers fail (should never happen) | `sys.exit(1)` — workflow fails — GitHub sends failure email |

---

## File Naming Convention

```
pipeline/
  nse_holidays_2026.json   ← manually verified, already committed
  nse_holidays_2027.json   ← auto-acquired Oct–Dec 2026
  nse_holidays_2028.json   ← auto-acquired Oct–Dec 2027
  ...
```

The pipeline resolves the filename at runtime: `f"pipeline/nse_holidays_{datetime.now().year}.json"`

---

## Annual Manual Review (10 minutes, every December)

Even with full automation, a quick human review in December is recommended:

1. Open `pipeline/nse_holidays_{next_year}.json`
2. Cross-check against the NSE circular (linked in `_meta.source_url`)
3. Check the Muharram date — moon-sighting dependent, may shift by 1 day
4. Check Diwali Laxmi Pujan — NSE sometimes announces a special Muhurat trading session
5. Commit any corrections with message: `fix: manually verified nse_holidays_{year}.json`

This review is optional if `warning_fallback: false` and the source was Tier 1 or Tier 2. It is **mandatory** if `warning_fallback: true`.
