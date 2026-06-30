# 04 — GitHub Actions Workflows

> **What this doc is:** Authoritative reference for all GitHub Actions workflows. Covers where they live, triggers, job structure, cross-repo checkout, secrets, failure handling, and the cron schedule.

---

## Critical: Workflows Live in `fyf-nifty-ui` (Public Repo)

All workflow YAML files are committed to **`fyf-nifty-ui`** (the public repo), not to `fyf-nifty-engine` (the private repo).

**Why:** GitHub Actions minutes are unlimited for public repos and limited to 2,000/month for private repos. Storing workflows in the public repo means all pipeline runs are free. See `docs/02-repo-split-strategy.md` for the full rationale.

The workflow checks out `fyf-nifty-engine` at runtime via a `GH_PAT` secret. The private code runs inside the Actions runner but is never exposed publicly.

---

## Workflow Files — Location

```
fyf-nifty-ui/
  .github/
    workflows/
      daily-engine.yml    ← Main daily cron pipeline
      manual-run.yml      ← Manual override + dry-run
      backfill.yml        ← Historical snapshot population
```

| Workflow file | Name | Purpose |
|:---|:---|:---|
| `daily-engine.yml` | Daily Engine | Fetch → Build → Write to KV (4:05 PM IST, weekdays) |
| `manual-run.yml` | Manual Run | Force a single run outside schedule |
| `backfill.yml` | Backfill | Populate `data/snapshots/` for a date range |

---

## Secrets Required

All secrets are stored in **`fyf-nifty-ui` → Settings → Secrets and variables → Actions**.

| Secret name | What it is |
|:---|:---|
| `GH_PAT` | GitHub PAT with `repo` scope — checks out private engine repo + pushes commits back |
| `CF_ACCOUNT_ID` | Cloudflare account ID |
| `CF_KV_NAMESPACE_ID` | KV namespace ID for `nifty-chart-data` |
| `CF_API_TOKEN` | Cloudflare API token with KV:Edit permission |
| `ALERT_WEBHOOK_URL` | Optional Slack/Telegram webhook for failure alerts |

---

## 1. `daily-engine.yml` — Daily Engine

### Trigger

```yaml
on:
  schedule:
    - cron: '35 10 * * 1-5'   # 4:05 PM IST = 10:35 UTC, Monday–Friday
  workflow_dispatch:           # Manual override always available
```

### Job: `run-pipeline`

Runs on: `ubuntu-latest`
Repo: `fyf-nifty-ui` (public)
Permissions: `contents: write`

| Step | What it does |
|:---|:---|
| Checkout UI repo | `actions/checkout@v4` — needed for the runner to access workflow context |
| Checkout engine repo | `actions/checkout@v4` with `GH_PAT`, repo: `HABSGconsulting/fyf-nifty-engine`, path: `./engine` |
| Set up Python 3.12 | Installs Python with pip cache enabled |
| Install dependencies | `pip install -r ./engine/requirements.txt` |
| Configure Git | Bot identity for engine repo commits |
| Run fetch_nifty.py | `python ./engine/pipeline/fetch_nifty.py` — holiday check + OHLCV fetch + snapshot write |
| Run build_chart_data.py | `python ./engine/pipeline/build_chart_data.py` — technicals + chart-data.json assembly |
| Run kv_writer.py | `python ./engine/pipeline/kv_writer.py` — PUT to Cloudflare KV |
| Commit to engine repo | `git add + commit + push` inside `./engine/` — commits snapshot + any acquired holiday files |
| Alert on failure | Opens GitHub Issue in `fyf-nifty-engine` with run log link |

### Concurrency

```yaml
concurrency:
  group: daily-engine
  cancel-in-progress: false
```

Only one pipeline run at a time. A manual trigger while the scheduled run is in progress will queue, not cancel.

### Commit Message Convention (to engine repo)

```
nifty-bot: snapshot YYYY-MM-DD — close XXXXX.XX [skip ci]
```

---

## 2. `manual-run.yml` — Manual Run

### Purpose
Force a single full pipeline run for today or a specific date, outside the scheduled cron. Used for:
- Testing after a script change
- Recovery after a failed scheduled run
- Running on a date when the cron was skipped but data is needed

### Trigger
`workflow_dispatch` only.

### Inputs

| Input | Required | Default | Description |
|:---|:---|:---|:---|
| `force_date` | No | today | Override date (`YYYY-MM-DD`) |
| `dry_run` | No | `false` | Build JSON but skip KV write and Git commit |
| `skip_holiday_check` | No | `false` | Force run even if date is a weekend/holiday |

---

## 3. `backfill.yml` — Backfill

### Purpose
Populate `data/snapshots/` for historical dates. Used once on initial setup and if a gap appears in the snapshot archive.

### Trigger
`workflow_dispatch` only.

### Inputs

| Input | Required | Description |
|:---|:---|:---|
| `start_date` | Yes | `YYYY-MM-DD` — start of backfill range |
| `end_date` | Yes | `YYYY-MM-DD` — end of backfill range |
| `dry_run` | No | If `true`, builds JSONs but does not commit or write to KV |

### Behaviour
Iterates every trading day in the range, fetches historical closes from yfinance (NSE primary unavailable for historical dates), builds JSON for each day, commits snapshots in batches of 10.

---

## Failure Handling

All three workflows open a GitHub Issue in `fyf-nifty-engine` on failure:

| Workflow | Issue title format | Labels |
|:---|:---|:---|
| `daily-engine.yml` | `[Engine] Pipeline failed — YYYY-MM-DD` | `bug` |
| `backfill.yml` | `[Backfill] Failed — YYYY-MM-DD range` | `bug` |
| `manual-run.yml` | `[Manual] Run failed — YYYY-MM-DD` | `bug` |

Every issue includes a direct link to the failed run logs.

---

## Bot Identity

| Field | Value |
|:---|:---|
| `git user.name` | `fyf-nifty-bot` |
| `git user.email` | `bot@fundyourfreedom.in` |

---

## Quick Reference: How to Run

### Force a run today (recovery)
```
fyf-nifty-ui → Actions → Manual Run → Run workflow
  force_date:          (leave blank for today)
  dry_run:             false
  skip_holiday_check:  false
```

### Test a script change without writing to KV
```
fyf-nifty-ui → Actions → Manual Run → Run workflow
  dry_run: true
```

### Backfill missing snapshots
```
fyf-nifty-ui → Actions → Backfill → Run workflow
  start_date: 2026-01-01
  end_date:   2026-06-28
  dry_run:    false
```
