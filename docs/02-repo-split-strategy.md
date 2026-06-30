# 02 — Repo Split Strategy

> **What this doc is:** The rationale, rules, and enforcement model for the public/private two-repo split that protects this project's IP, and the exact cross-repo workflow execution model.

---

## Why Two Repos

The NIFTY Waterfall Chart has two separable layers:

1. **The intelligence layer** — how data is fetched, which endpoints are used, how analytics are calculated, what the JSON schema looks like, and all credentials. This is proprietary.
2. **The rendering layer** — a chart that reads a JSON endpoint and draws UI. This is commodity frontend code.

Publishing the rendering layer as open source:
- Builds credibility with developers who visit `index.fundyourfreedom.in`
- Allows community contributions to the UI
- Does not expose any business logic

Keeping the intelligence layer private:
- Protects the NSE data sourcing approach
- Protects the analytics calculation methodology (weekday matrix, gap analysis, volatility regime classifier)
- Protects Cloudflare credentials and KV namespace IDs
- Prevents competitors from cloning a working product

---

## The GitHub Actions Minutes Decision

GitHub Free tier gives **2,000 Actions minutes/month for private repos** and **unlimited minutes for public repos**.

The daily pipeline runs every weekday (~22 runs/month). With setup, Python install, and all four scripts, each run is approximately 2–3 minutes. That is ~50–66 minutes/month — not enormous, but with 15+ existing private repos already on the account, we do not want to burn the quota.

**Decision: The GitHub Actions workflow lives in `fyf-nifty-ui` (public), not in `fyf-nifty-engine` (private).**

This means:
- The workflow YAML is public — but it contains no secrets, only references to GitHub Secrets by name
- The workflow checks out `fyf-nifty-engine` using a `GH_PAT` secret — the private code is never exposed
- The pipeline scripts run inside the Actions runner from the private checkout — invisible to the public
- All Actions minutes consumed are billed as public repo minutes → **unlimited, free**

---

## The Hard Boundary

The boundary between public and private is the **Cloudflare KV namespace**. Nothing crosses it except a pre-computed, anonymised JSON payload.

```
PRIVATE (fyf-nifty-engine)          PUBLIC (fyf-nifty-ui)
─────────────────────────           ──────────────────────
NSE fetch logic              →  KV  →  /api/nifty-data endpoint
Holiday calendar                        Chart renderer (Chart.js)
Analytics formulas                      Tooltip logic
Volatility classifier                   CSS + weekday badges
KV writer + credentials                 Cloudflare Pages deploy
GitHub Actions YAML          ←  checkout via GH_PAT
All pipeline scripts
data/snapshots/ archive
```

The public repo has zero knowledge of:
- Where the data comes from
- How it is calculated
- Which Cloudflare account owns the KV namespace
- Any API keys or secrets

---

## What Lives Where — Complete File Map

### `fyf-nifty-engine` (Private)

```
pipeline/
  holiday_manager.py      ← Three-tier NSE holiday acquisition
  fetch_nifty.py          ← NSE endpoint + yfinance + Stooq fallback chain
  build_chart_data.py     ← All analytics, SMA/RSI computation, chart-data assembler
  kv_writer.py            ← Cloudflare KV PUT with retry + verification
  nse_holidays_2026.json  ← Manually verified holiday file
  nse_holidays_YYYY.json  ← Auto-acquired by holiday_manager.py each year
data/
  snapshots/              ← One JSON file per trading day (permanent archive)
  chart-data.json         ← Latest assembled payload (overwritten daily)
docs/                     ← All internal documentation (this file and all others)
requirements.txt          ← Python dependencies
AI-NOTE.md
STATUS.md
```

### `fyf-nifty-ui` (Public)

```
.github/
  workflows/
    daily-engine.yml      ← ★ THE WORKFLOW LIVES HERE (public = unlimited minutes)
    manual-run.yml        ← Manual override + dry-run capability
    backfill.yml          ← Historical snapshot population
worker.js                 ← Cloudflare Pages Function: proxies KV → JSON response
index.html                ← Full page: chart + header cards + summary stats
style.css                 ← Nexus design system, dark mode, responsive
app.js                    ← Fetches /api/nifty-data, renders Chart.js, populates cards
wrangler.toml             ← Cloudflare Pages config (no secrets)
README.md
```

---

## Cross-Repo Execution Model

Every time `daily-engine.yml` runs in `fyf-nifty-ui`:

```
1. Runner starts in fyf-nifty-ui workspace
   │
2. actions/checkout@v4 (fyf-nifty-ui)
   │   → workflow files, wrangler.toml, UI source
   │
3. actions/checkout@v4 (fyf-nifty-engine, via GH_PAT)
   │   → checked out into ./engine/ subdirectory
   │   → private code is on the runner but never logged or exposed
   │
4. pip install -r ./engine/requirements.txt
   │
5. python ./engine/pipeline/fetch_nifty.py
   │   → writes ./engine/data/snapshots/YYYY-MM-DD.json
   │
6. python ./engine/pipeline/build_chart_data.py
   │   → writes ./engine/data/chart-data.json
   │
7. python ./engine/pipeline/kv_writer.py
   │   → reads ./engine/data/chart-data.json
   │   → PUTs to Cloudflare KV
   │
8. git commit + push (inside ./engine/)
      → commits new snapshot + any acquired holiday files
      → pushes to fyf-nifty-engine main via GH_PAT
```

The public repo (`fyf-nifty-ui`) is only checked out to access the workflow file itself. All data work happens inside `./engine/`.

---

## Secrets — Where Each One Lives

| Secret | Repo where it is stored | Used by |
|:---|:---|:---|
| `GH_PAT` | `fyf-nifty-ui` Secrets | Checkout private engine repo + push commits back |
| `CF_ACCOUNT_ID` | `fyf-nifty-ui` Secrets | `kv_writer.py` |
| `CF_KV_NAMESPACE_ID` | `fyf-nifty-ui` Secrets | `kv_writer.py` |
| `CF_API_TOKEN` | `fyf-nifty-ui` Secrets | `kv_writer.py` |
| `ALERT_WEBHOOK_URL` | `fyf-nifty-ui` Secrets | `holiday_manager.py`, `kv_writer.py` (optional) |
| KV binding (`NIFTY_DATA`) | Cloudflare Pages env binding | `worker.js` (never in source) |

Note: All secrets are stored in **`fyf-nifty-ui`** (the public repo where the workflow runs). GitHub Secrets are never visible in logs or to the public regardless of repo visibility.

---

## Credential Rules

- No secret or credential ever appears in any committed file in either repo
- `worker.js` uses `env.NIFTY_DATA` (a Cloudflare Pages KV binding) — not a hardcoded namespace ID
- The binding is configured once in the Cloudflare Pages dashboard and never appears in source code

---

## Deployment Dependency Map

```
fyf-nifty-ui (public)
  └── .github/workflows/daily-engine.yml  (runs free, unlimited)
        └── checks out fyf-nifty-engine via GH_PAT
              └── runs pipeline scripts
                    └── writes to Cloudflare KV
                          └── worker.js serves /api/nifty-data
                                └── app.js renders chart
                                      └── Cloudflare Pages → index.fundyourfreedom.in
```

If the engine stops running, the UI continues serving the last cached JSON. Users see stale data with a visible `last_updated` timestamp. The UI never breaks — it just shows yesterday's data.

---

## Naming Convention

Both repos follow the `fyf-nifty-*` prefix:
- `fyf` = Fund Your Freedom (parent brand)
- `nifty` = the data subject (NIFTY 50 index)
- `-engine` = private backend
- `-ui` = public frontend

This matches the existing `fyf-guides-engine` / `fyf-guides` pattern in the HABSGconsulting GitHub org.
