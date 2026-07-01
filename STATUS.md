# STATUS

> Current pipeline health. Update this file after each significant change.
> **Last updated: 2026-07-01 by AI audit.**

---

## System Health (as of 2026-07-01)

| Component | Status |
|:---|:---|
| GitHub Actions cron (`daily-engine.yml`) | ✅ Live — runs weekdays at 4:05 PM IST |
| `fetch_nifty.py` | ✅ Deployed & running |
| `build_chart_data.py` | ✅ Deployed & running |
| `kv_writer.py` | ✅ Deployed & writing to Cloudflare KV |
| `manual-run.yml` workflow | ✅ Available |
| Cloudflare KV namespace | ✅ Live (`nifty-chart-data`) |
| GitHub Secrets | ✅ Configured |
| `fyf-nifty-ui` chart renderer | ✅ Live at `index.fundyourfreedom.in` |
| KV binding in Cloudflare Pages | ✅ Configured |
| `index.fundyourfreedom.in` | ✅ Live |
| Snapshot archive | ✅ 300+ daily snapshots (Apr 2025 – present) |

---

## Phase 1 Progress

| Task | Status |
|:---|:---|
| Repos created | ✅ Done |
| Documentation written | ✅ Done |
| `nse_holidays_2026.json` | ✅ Done |
| `fetch_nifty.py` | ✅ Done |
| `build_chart_data.py` | ✅ Done |
| `kv_writer.py` | ✅ Done |
| `daily-engine.yml` workflow | ✅ Done |
| `manual-run.yml` workflow | ✅ Done |
| Cloudflare KV namespace created | ✅ Done |
| GitHub Secrets configured | ✅ Done |
| `fyf-nifty-ui` chart.js built | ✅ Done |
| KV binding configured in Pages | ✅ Done |
| `index.fundyourfreedom.in` live | ✅ Done |
| 5 consecutive successful cron runs | ✅ Done |

**Phase 1 is 100% complete. System is in steady-state production.**

---

## Last Successful Pipeline Run

```
Date:         2026-07-01 (today's run pending — cron fires at 4:05 PM IST)
Last known:   2026-06-29 (window_end in chart-data.json)
Close:        See data/snapshots/2025-06-29.json
Source:       yfinance_bulk (see Known Issues #3)
KV write:     ✅ Verified (SHA-256 checksum)
Snapshot:     data/snapshots/2025-06-29.json
```

> ℹ️ Today (2026-07-01) the cron has not yet fired as of this update (12:52 IST). The UI stale badge will show correctly until 4:05 PM.

---

## Open Bugs (from 2026-07-01 Audit)

| # | Severity | Issue | File |
|:---|:---|:---|:---|
| B-01 | 🔴 High | `chart-data.json` has `source: "yfinance_bulk"` — origin script not in repo | `chart-data.json` / unknown backfill script |
| B-02 | 🔴 High | `kv_writer.py` checksum mismatch is non-fatal — should trigger alert webhook | `pipeline/kv_writer.py` |
| B-03 | 🔴 High | Divergence ratio formula in `app.js` is mathematically incorrect | `fyf-nifty-ui` / `public/app.js` |
| B-04 | 🟡 Medium | `enrich_with_technicals()` overwrites snapshot files with no file-lock — race condition possible | `pipeline/build_chart_data.py` |
| B-05 | 🟡 Medium | `wrangler.toml` `preview_id` = `id` — previews read from production KV | `fyf-nifty-ui` / `wrangler.toml` |
| B-06 | 🟡 Medium | `intraday_range_pct` divides by `prev_close` with no warning when `prev_close` is None | `pipeline/fetch_nifty.py` |
| B-07 | 🟢 Low | CORS wildcard (`*`) on `nifty-data.js` — consider restricting to production domain | `fyf-nifty-ui` / `functions/nifty-data.js` |
| B-08 | 🟢 Low | `nse_holidays_2026.json` only covers 2026 — 1-year lookback spans 2025 holidays | `pipeline/nse_holidays_2026.json` |

---

## Known Issues

- **B-01 (Critical):** The initial historical backfill (Apr 2025 → present) was done by a script outside this repo. The `source` field `"yfinance_bulk"` in the KV payload has no corresponding code. The script must be committed or documented.
- **B-02:** `kv_writer.py` detects write verification failures but does not alert on them. A silent mismatch means users could see stale data indefinitely without any notification.
- **B-03:** See `fyf-nifty-ui` repo bugs for the divergence ratio fix.
