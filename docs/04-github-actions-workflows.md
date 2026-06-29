# 04 — GitHub Actions Workflows

> **What this doc is:** Authoritative reference for all GitHub Actions workflows in this repo. Covers triggers, job structure, secrets, failure handling, and the cron schedule.

---

## Overview

All execution in `fyf-nifty-engine` happens on GitHub Actions ephemeral Ubuntu runners. There is no dedicated server. State is persisted via Cloudflare KV (live data) and Git commits (audit snapshots).

| Workflow file | Name | Purpose |
|:---|:---|:---|
| `.github/workflows/daily-engine.yml` | Daily Engine | Fetch → Build → Write to KV (runs at 4:05 PM IST weekdays) |
| `.github/workflows/backfill.yml` | Backfill | Manual: populate `data/snapshots/` for a date range |
| `.github/workflows/manual-run.yml` | Manual Run | Force a single run outside schedule (for testing/recovery) |

---

## Secrets Required

Set once in **Settings → Secrets and variables → Actions**:

| Secret name | What it is |
|:---|:---|
| `CF_ACCOUNT_ID` | Cloudflare account ID |
| `KV_NAMESPACE_ID` | KV namespace ID for `nifty-chart-data` |
| `CF_API_TOKEN` | Cloudflare API token with KV write permission |
| `GH_PAT` | GitHub PAT with `repo` scope — for committing snapshots |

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
Permissions: `contents: write`

| Step | What it does |
|:---|:---|
| Checkout | Checks out `main` with `GH_PAT` |
| Set up Python 3.12 | Installs Python with pip cache |
| Install dependencies | `pip install -r requirements.txt` |
| Configure Git | Bot identity: `fyf-nifty-bot / bot@fundyourfreedom.in` |
| Check if trading day | Runs `pipeline/fetch_nifty.py --check-only` — exits 0 if holiday/weekend (rest of steps skipped) |
| Fetch NIFTY data | `python pipeline/fetch_nifty.py` |
| Build chart data | `python pipeline/build_chart_data.py` |
| Write to KV | `python pipeline/kv_writer.py` |
| Commit snapshot | `git add data/snapshots/` → commit → push with `[skip ci]` |
| Alert on failure | Opens GitHub Issue: `[Engine] Pipeline failed — YYYY-MM-DD` with `bug` label and link to run logs |

### Concurrency

```yaml
concurrency:
  group: daily-engine
  cancel-in-progress: false
```

Only one pipeline run at a time. A manual trigger while the scheduled run is in progress will queue, not cancel.

### Commit Message Convention

```
nifty-bot: snapshot YYYY-MM-DD — close XXXXX.XX [skip ci]
```

---

## 2. `backfill.yml` — Backfill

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
Iterates over every trading day in the range, fetches historical closes from yfinance (primary source unavailable for historical dates), builds the JSON for each day, commits snapshots in batches of 10 to avoid large single commits.

---

## 3. `manual-run.yml` — Manual Run

### Purpose
Force a single full pipeline run for today's date, outside the scheduled cron. Used for:
- Testing after a script change
- Recovery after a failed scheduled run
- Running on a public holiday when the cron was skipped but data is needed

### Trigger
`workflow_dispatch` only.

### Inputs

| Input | Required | Default | Description |
|:---|:---|:---|:---|
| `force_date` | No | today | Override date for the run (`YYYY-MM-DD`) |
| `dry_run` | No | `false` | Build JSON but skip KV write and Git commit |
| `skip_holiday_check` | No | `false` | Force run even if date is a weekend/holiday |

---

## Failure Handling

All three workflows open a GitHub Issue on failure:

| Workflow | Issue title format | Labels |
|:---|:---|:---|
| `daily-engine.yml` | `[Engine] Pipeline failed — YYYY-MM-DD` | `bug` |
| `backfill.yml` | `[Backfill] Failed — YYYY-MM-DD range` | `bug` |
| `manual-run.yml` | `[Manual] Run failed — YYYY-MM-DD` | `bug` |

Every issue includes a direct link to the failed run logs and the last successful `last_updated` timestamp from KV.

---

## Bot Identity

| Workflow | Git user.name | Git user.email |
|:---|:---|:---|
| All workflows | `fyf-nifty-bot` | `bot@fundyourfreedom.in` |

---

## Quick Reference: How to Run

### Force a run today (recovery)
```
Actions → Manual Run → Run workflow
  force_date:          (leave blank for today)
  dry_run:             false
  skip_holiday_check:  false
```

### Test a script change without writing to KV
```
Actions → Manual Run → Run workflow
  dry_run: true
```

### Backfill missing snapshots
```
Actions → Backfill → Run workflow
  start_date: 2026-01-01
  end_date:   2026-06-28
  dry_run:    false
```
