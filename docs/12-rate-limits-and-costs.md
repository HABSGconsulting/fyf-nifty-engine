# 12 — Rate Limits and Costs

> **What this doc is:** A complete breakdown of all resource consumption, rate limits, and costs for this project across GitHub Actions, Cloudflare, and data sources.

---

## GitHub Actions

| Metric | This project | Free tier limit |
|:---|:---|:---|
| Runs per month | ~22 scheduled + ~5 manual = ~27 runs | Unlimited runs |
| Minutes per run | ~3 minutes | — |
| Total minutes/month | ~81 minutes | 2,000 minutes/month |
| Free tier headroom | **96% unused** | — |

GitHub Actions free tier is per-account (not per-repo). All other repos in HABSGconsulting consume from the same 2,000 minute pool. Monitor usage at: `github.com/organizations/HABSGconsulting/settings/billing`.

---

## Cloudflare KV

| Metric | This project | Free tier limit |
|:---|:---|:---|
| KV writes/day | 1 write (engine cron) | 1,000 writes/day |
| KV reads/day | ~500–2,000 (edge-cached, low actual reads) | 100,000 reads/day |
| Storage | 1 key, ~15KB JSON | 1 GB total |
| Free tier headroom | **>99% unused** | — |

---

## Cloudflare Pages

| Metric | This project | Free tier limit |
|:---|:---|:---|
| Requests/month | ~15,000 (500/day estimate) | 500,000/month |
| Bandwidth | ~150 MB/month | Unlimited |
| Builds/month | ~30 (one per UI commit) | 500 builds/month |
| Free tier headroom | **97% unused** | — |

---

## NSE Data Source

The NSE India public endpoint is free to use for personal/educational projects. It has no published rate limit but applies informal throttling:
- Maximum safe request rate: 1 request per 2 seconds
- This pipeline makes 1 request per day — well within any limit
- No API key or registration required
- If NSE blocks the request, yfinance fallback activates automatically

**Important:** NSE data is for informational purposes. This project does not redistribute raw NSE data — it processes it into a derived analytical payload.

---

## yfinance Fallback

- Free, no API key required
- Yahoo Finance rate limit: ~2,000 requests/hour per IP
- This pipeline makes 1 request per day as fallback — no concern
- yfinance data has a 15-minute delay but this is irrelevant for a 4:05 PM post-close run

---

## Total Monthly Cost

| Service | Cost |
|:---|:---|
| GitHub (HABSGconsulting org) | ₹0 (free tier) |
| Cloudflare Pages | ₹0 (free tier) |
| Cloudflare KV | ₹0 (free tier) |
| NSE data | ₹0 (public) |
| yfinance | ₹0 (public) |
| **Total** | **₹0/month** |

This project has zero running costs at any realistic traffic volume for a retail Indian fintech tool.

---

## When Free Tier Breaks

| Trigger | When it happens | Fix |
|:---|:---|:---|
| GitHub Actions minutes exhausted | If total org usage exceeds 2,000 min/month | Upgrade to GitHub Team (₹650/month) or reduce other workflow runs |
| KV reads spike | If traffic exceeds ~3,000 visits/day with cold cache | Increase `Cache-Control` max-age on Worker response from 3600 to 86400 |
| Pages requests spike | If traffic exceeds 500,000 requests/month | Cloudflare Pages Pro (₹1,400/month) — unlikely at this stage |
