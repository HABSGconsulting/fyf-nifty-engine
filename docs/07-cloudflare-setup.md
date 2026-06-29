# 07 — Cloudflare Setup

> **What this doc is:** Step-by-step instructions for configuring the Cloudflare resources this project depends on: the KV namespace, the Pages project, the Worker binding, and the API token.

---

## Overview

Two Cloudflare products are used:

| Product | Used by | Purpose |
|:---|:---|:---|
| **KV (Key-Value storage)** | `fyf-nifty-engine` writes; `fyf-nifty-ui` reads | Stores the daily `chart-data.json` payload |
| **Pages** | `fyf-nifty-ui` | Hosts the static frontend at `index.fundyourfreedom.in` |

---

## Step 1: Create the KV Namespace

1. Log in to Cloudflare Dashboard → `Workers & Pages` → `KV`
2. Click `Create namespace`
3. Name: `fyf-nifty-data`
4. Copy the **Namespace ID** — this goes into GitHub Secrets as `KV_NAMESPACE_ID`

---

## Step 2: Create the Cloudflare API Token

1. Cloudflare Dashboard → `My Profile` → `API Tokens` → `Create Token`
2. Use template: `Edit Cloudflare Workers`
3. Scope permissions:
   - `Account` → `Workers KV Storage` → `Edit`
4. Set `Account Resources`: your HABSGconsulting account only
5. Copy the token — this goes into GitHub Secrets as `CF_API_TOKEN`
6. Also copy your **Account ID** from the dashboard sidebar — this is `CF_ACCOUNT_ID`

---

## Step 3: Add GitHub Secrets to `fyf-nifty-engine`

In `fyf-nifty-engine` → Settings → Secrets and variables → Actions:

| Secret name | Value |
|:---|:---|
| `CF_ACCOUNT_ID` | Your Cloudflare Account ID |
| `KV_NAMESPACE_ID` | The namespace ID from Step 1 |
| `CF_API_TOKEN` | The API token from Step 2 |
| `GH_PAT` | GitHub PAT with `repo` scope |

---

## Step 4: Set Up Cloudflare Pages for `fyf-nifty-ui`

1. Cloudflare Dashboard → `Workers & Pages` → `Create application` → `Pages`
2. Connect to GitHub → select `HABSGconsulting/fyf-nifty-ui`
3. Build settings:
   - Framework preset: `None`
   - Build command: (leave blank)
   - Build output directory: `public`
4. Set custom domain: `index.fundyourfreedom.in`
5. Deploy

---

## Step 5: Bind the KV Namespace to the Pages Worker

This is the step that connects the UI to the data without exposing credentials in code.

1. In the Pages project → `Settings` → `Functions`
2. Under `KV namespace bindings` → `Add binding`
   - Variable name: `NIFTY_DATA`
   - KV namespace: `fyf-nifty-data` (the one created in Step 1)
3. Save and redeploy

The `_worker.js` in `fyf-nifty-ui` now accesses the KV store via `env.NIFTY_DATA.get('nifty-chart-data')` without any hardcoded namespace ID or token.

---

## Step 6: Verify the Full Chain

1. Run `Actions → Manual Run → dry_run: false, skip_holiday_check: true` in `fyf-nifty-engine`
2. Confirm KV write: check KV namespace in Cloudflare dashboard — key `nifty-chart-data` should appear
3. Visit `index.fundyourfreedom.in/api/nifty-data` — should return the JSON payload
4. Visit `index.fundyourfreedom.in` — chart should render

---

## CDN Cache Behaviour

Cloudflare Pages serves all static assets (HTML, CSS, JS) with automatic CDN caching at the edge. The `/api/nifty-data` Worker response includes:

```
Cache-Control: public, max-age=3600, s-maxage=3600
```

This means the JSON is cached at Cloudflare's edge for 1 hour. When the engine writes a new payload at 4:05 PM, the cache purges automatically on the next request after the TTL expires. For instant purge on engine write, the `kv_writer.py` script can call Cloudflare's Cache Purge API (optional, documented in the script's inline comments).

---

## Estimated Free Tier Usage

| Resource | Daily usage | Free tier limit | Headroom |
|:---|:---|:---|:---|
| KV writes | 1 write/day | 1,000 writes/day | 99.9% free |
| KV reads | ~1,000 reads/day (edge cached) | 100,000 reads/day | 99% free |
| Pages requests | ~500 visits/day (estimated) | 500,000 requests/month | Comfortable |
| Actions minutes | ~3 min/day × 22 days = 66 min/month | 2,000 min/month | 97% free |

This project runs entirely within free tier limits at typical traffic volumes.
