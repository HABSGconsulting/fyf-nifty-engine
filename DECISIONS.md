# DECISIONS

> Quick-reference index of all architectural decisions. Full reasoning in `docs/11-decisions.md`.
> **Last updated: 2026-07-01**

| ID | Decision | Status | Doc |
|:---|:---|:---|:---|
| D-01 | Two-repo split: private engine + public UI | ✅ Active | docs/11 |
| D-02 | No client-side data fetching — pre-computed JSON only | ✅ Active | docs/11 |
| D-03 | GitHub Actions as cron server (no VPS) | ✅ Active | docs/11 |
| D-04 | Cloudflare KV as the data bridge between repos | ✅ Active | docs/11 |
| D-05 | Multi-period returns anchor to today's date, not chart window | ✅ Active | docs/11 |
| D-06 | Weekday matrix defaults to 1-Year view, 30-day is drill-down | ✅ Active | docs/11 |
| D-07 | Gap = Friday Close to Monday Close (NAV execution basis) | ✅ Active | docs/11 |
| D-08 | Stat suppression below 3 sessions | ✅ Active | docs/11 |
| D-09 | Volatility regime pre-computed in Python, not JS | ✅ Active | docs/11 |
| D-10 | Three-source fetch chain: NSE → yfinance → Stooq | ✅ Active | pipeline/fetch_nifty.py |
| D-11 | Market-hours guard: pipeline exits before 3:45 PM IST to avoid partial-day data | ✅ Active | pipeline/fetch_nifty.py |
| D-12 | Stale threshold: UI badge shows Stale if `last_updated` > 26 hours old | ✅ Active | fyf-nifty-ui/public/app.js |
| D-13 | `intraday_range_pct` = (high−low) / prev_close × 100 (% of prior close, not intraday open) | ✅ Active — document only | pipeline/fetch_nifty.py |

---

## Open Architecture Questions

| ID | Question | Priority |
|:---|:---|:---|
| AQ-01 | Should `preview_id` in `wrangler.toml` use a separate KV namespace? (Currently shares production KV) | Medium |
| AQ-02 | Should CORS be restricted from `*` to `https://index.fundyourfreedom.in`? | Low |
| AQ-03 | Should the historical backfill script be committed to this repo? | High |
