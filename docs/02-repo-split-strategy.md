# 02 — Repo Split Strategy

> **What this doc is:** The rationale, rules, and enforcement model for the public/private two-repo split that protects this project's IP.

---

## Why Two Repos

The NIFTY Waterfall Chart has two separable layers:

1. **The intelligence layer** — how data is fetched, which endpoints are used, how analytics are calculated, what the JSON schema looks like, and all credentials. This is proprietary.
2. **The rendering layer** — an SVG chart that reads a JSON URL and draws boxes. This is commodity frontend code.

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

## The Hard Boundary

The boundary between public and private is the **Cloudflare KV namespace**. Nothing crosses it except a pre-computed, anonymised JSON payload.

```
PRIVATE (fyf-nifty-engine)          PUBLIC (fyf-nifty-ui)
─────────────────────────           ──────────────────────
NSE fetch logic              →  KV  →  /api/nifty-data endpoint
Holiday calendar                        SVG renderer
Analytics formulas                      Tooltip logic
Volatility classifier                   CSS + weekday badges
KV writer + credentials                 Cloudflare Pages deploy
GitHub Actions cron                     README (generic)
```

The public repo has zero knowledge of:
- Where the data comes from
- How it is calculated
- Which Cloudflare account owns the KV namespace
- Any API keys or secrets

---

## What Lives Where — File-Level Rules

### `fyf-nifty-engine` (Private) — Contains

```
pipeline/
  fetch_nifty.py          ← NSE endpoint URL, request headers, fallback logic
  build_chart_data.py     ← All analytics computation
  kv_writer.py            ← CF_ACCOUNT_ID, KV_NAMESPACE_ID usage
  nse_holidays_2026.json  ← Curated holiday list
.github/workflows/
  daily-engine.yml        ← Cron schedule, secrets references
data/snapshots/           ← Historical JSON archive
docs/                     ← Full internal documentation
DECISIONS.md
STATUS.md
AI-NOTE.md
```

### `fyf-nifty-ui` (Public) — Contains

```
public/
  index.html              ← Skeleton only, no logic
  chart.js                ← SVG renderer, reads from /api/nifty-data
  styles.css              ← All visual styling
_worker.js                ← Cloudflare Pages Function: proxies KV read
                             (uses env bindings, no hardcoded credentials)
wrangler.toml             ← CF Pages config (no secrets)
README.md                 ← Generic: "chart powered by fyf-nifty-engine"
```

---

## Credential Rules

| Credential | Where stored | Never in |
|:---|:---|:---|
| `CF_ACCOUNT_ID` | GitHub Secrets (engine repo) | Any committed file |
| `KV_NAMESPACE_ID` | GitHub Secrets (engine repo) | Any committed file |
| `CF_API_TOKEN` | GitHub Secrets (engine repo) | Any committed file |
| KV binding in Worker | Cloudflare Pages env binding (UI side) | `_worker.js` source |

The `_worker.js` in the public repo uses `env.NIFTY_DATA` (a KV binding configured in the Cloudflare Pages dashboard) — not a hardcoded namespace ID. The binding is set up once in Cloudflare UI and never appears in code.

---

## Deployment Dependency Map

```
fyf-nifty-engine (private)
  └── GitHub Actions cron
        └── Writes to Cloudflare KV
              └── fyf-nifty-ui reads KV via Worker
                    └── Cloudflare Pages serves to users
```

If the engine stops running (e.g., GitHub Actions minutes exhausted), the UI continues serving the last cached JSON. Users see yesterday's data until the engine runs again. The UI never breaks — it just shows stale data with a `last_updated` timestamp visible in the chart header.

---

## Naming Convention

Both repos follow the `fyf-nifty-*` prefix pattern:
- `fyf` = Fund Your Freedom (the parent brand)
- `nifty` = the data subject (NIFTY 50 index)
- `-engine` = private backend
- `-ui` = public frontend

This matches the existing `fyf-guides-engine` / `fyf-guides` pattern already established in the HABSGconsulting GitHub org.
