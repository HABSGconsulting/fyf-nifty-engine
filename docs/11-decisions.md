# 11 — Architectural Decisions

> **What this doc is:** A log of every significant architectural or product decision made during this project, with the reasoning captured at the time. Read this before questioning why something is built the way it is.

---

## D-01: Two-repo split (public UI + private engine)

**Decision:** All data logic lives in `fyf-nifty-engine` (private). All rendering lives in `fyf-nifty-ui` (public).

**Reason:** Protecting the NSE data sourcing approach and analytics methodology is the primary competitive moat. The rendering layer has no strategic value as private IP — making it public builds developer credibility without giving anything away.

**Alternative considered:** Single private repo. Rejected because it prevents Cloudflare Pages’ free-tier GitHub integration on a private repo without a paid Cloudflare plan.

---

## D-02: No client-side data fetching

**Decision:** The browser receives a pre-computed static JSON. It renders — it does not calculate.

**Reason:** Speed and security. Any calculation logic exposed in browser JS is readable by anyone. All business logic stays server-side (GitHub Actions runner). Page load is sub-200ms because the JSON is edge-cached.

**Alternative considered:** Client-side fetch from NSE API directly. Rejected because NSE blocks CORS requests from browsers, requires server-side proxy anyway, and introduces latency and failure modes on every page load.

---

## D-03: GitHub Actions as the cron server

**Decision:** Use GitHub Actions scheduled workflows instead of a VPS, Railway, or Render cron.

**Reason:** Zero infrastructure cost. Free tier provides 2,000 minutes/month. This pipeline consumes ~3 minutes/day × 22 trading days = ~66 minutes/month. 97% free tier headroom. No server to maintain, patch, or monitor.

**Alternative considered:** Cloudflare Workers Cron Trigger. Rejected because Workers have a 10ms CPU time limit per invocation — insufficient for the data processing this pipeline requires.

---

## D-04: Cloudflare KV as the data bridge

**Decision:** The engine writes to KV. The UI reads from KV. No direct repo-to-repo dependency.

**Reason:** Decouples the two repos completely. The UI is not aware of the engine’s schedule, implementation, or credentials. KV acts as a stateless message bus with automatic TTL expiry.

**Alternative considered:** Engine commits JSON to the UI repo via GitHub API. Rejected because it creates a cross-repo commit dependency, pollutes the public UI repo’s commit history with data updates, and exposes the data schema to anyone watching the repo.

---

## D-05: Multi-period returns anchor to today, not chart window

**Decision:** Card Row 2 (1W, 1M, 3M, 6M, 1Y, YTD returns) always measures from today’s calendar date.

**Reason:** A mutual fund investor asking “what is the 6-month return?” means “if I had invested 6 months ago, what would I have today?” — not “what happened within the 30-day display window.” The waterfall window is a visualisation tool; the returns panel is a decision tool. These serve different purposes.

---

## D-06: Weekday matrix defaults to 1-Year view

**Decision:** Card Row 3 loads on the 1-Year lookback by default. 30-day is a drill-down.

**Reason:** A 30-day window contains only 4–5 Mondays. A single macro event (US Fed surprise, election weekend) completely distorts the average. Showing this as the default would make the product a noise amplifier rather than a signal tool. 1-Year (~52 Mondays) is statistically meaningful.

---

## D-07: Gap defined as Friday Close to Monday Close

**Decision:** All gap metrics use Friday’s closing price vs. Monday’s closing price.

**Reason:** Mutual fund NAV transactions execute at end-of-day closing prices. Friday Open-to-Monday Open or Friday Close-to-Monday Open are trader metrics. The retail allocator receives NAV execution at Monday close, so that is the relevant gap.

---

## D-08: Stat suppression below 3 sessions

**Decision:** If a weekday has fewer than 3 sessions in the selected window, its stats are suppressed entirely (not shown).

**Reason:** A 2-session average is not a statistic — it is an anecdote. Displaying it with the same visual weight as a 52-session average misleads users. Suppression with an explanation is more honest than display with a footnote.

---

## D-09: Volatility regime pre-computed in Python, not JS

**Decision:** The `regime` classification (`calm` / `elevated` / `high_volatility`) and `regime_copy` string are computed by `build_chart_data.py` and written into the JSON. The UI only reads and renders.

**Reason:** Keeps all business logic in the private engine repo. If the regime classification logic changes (e.g., threshold adjustments), it is updated in one private place. The public UI code has zero knowledge of how the classification works.
