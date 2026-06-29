# DECISIONS

> Quick-reference index of all architectural decisions. Full reasoning in `docs/11-decisions.md`.

| ID | Decision | Doc |
|:---|:---|:---|
| D-01 | Two-repo split: private engine + public UI | docs/11 |
| D-02 | No client-side data fetching — pre-computed JSON only | docs/11 |
| D-03 | GitHub Actions as cron server (no VPS) | docs/11 |
| D-04 | Cloudflare KV as the data bridge between repos | docs/11 |
| D-05 | Multi-period returns anchor to today’s date, not chart window | docs/11 |
| D-06 | Weekday matrix defaults to 1-Year view, 30-day is drill-down | docs/11 |
| D-07 | Gap = Friday Close to Monday Close (NAV execution basis) | docs/11 |
| D-08 | Stat suppression below 3 sessions | docs/11 |
| D-09 | Volatility regime pre-computed in Python, not JS | docs/11 |
