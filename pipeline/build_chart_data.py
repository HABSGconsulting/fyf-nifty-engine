"""
build_chart_data.py

Reads all daily snapshots from data/snapshots/*.json, computes rolling
technicals (SMA-20, SMA-50, SMA-200, RSI-14), and assembles the full
chart-data.json payload that gets written to Cloudflare KV.

Also back-fills the sma_*/rsi_14/above_sma_200 fields in each snapshot
file so the historical record is always complete.

Output: data/chart-data.json

Called by:
  .github/workflows/daily-engine.yml (runs after fetch_nifty.py)
  Can also be run standalone: python build_chart_data.py

See: docs/05-json-schema.md (schema v1.1)
     docs/06-technicals-spec.md
"""

import os
import json
import logging
from datetime import datetime, date, timedelta
from typing import Optional

import pandas as pd
import numpy as np

from holiday_manager import load_trading_holidays, load_holiday_names

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PIPELINE_DIR  = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT     = os.path.dirname(PIPELINE_DIR)
SNAPSHOT_DIR  = os.path.join(REPO_ROOT, "data", "snapshots")
OUTPUT_PATH   = os.path.join(REPO_ROOT, "data", "chart-data.json")

SCHEMA_VERSION = "1.1"

# Number of trading days to include in the chart payload.
# All history is used for computing technicals; only recent days are sent to KV.
CHART_WINDOW_DAYS = 252  # ~1 full trading year

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("build_chart_data")

# ---------------------------------------------------------------------------
# Snapshot loader
# ---------------------------------------------------------------------------

def load_all_snapshots() -> list:
    """
    Reads every file in data/snapshots/*.json.
    Returns a list of dicts sorted chronologically by date.
    Skips files that fail to parse.
    """
    snapshots = []
    if not os.path.exists(SNAPSHOT_DIR):
        log.warning("Snapshot directory not found: %s", SNAPSHOT_DIR)
        return snapshots

    for filename in sorted(os.listdir(SNAPSHOT_DIR)):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(SNAPSHOT_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                snap = json.load(f)
            # Minimal validation
            if "date" not in snap or "close" not in snap:
                log.warning("Skipping malformed snapshot: %s", filename)
                continue
            snapshots.append(snap)
        except Exception as e:
            log.warning("Failed to parse %s: %s", filename, e)

    snapshots.sort(key=lambda x: x["date"])
    log.info("Loaded %d snapshots", len(snapshots))
    return snapshots

# ---------------------------------------------------------------------------
# Technical indicators
# ---------------------------------------------------------------------------

def compute_sma(closes: pd.Series, window: int) -> pd.Series:
    """
    Simple moving average. Returns NaN for the first (window-1) entries.
    Rounded to 2 decimal places.
    """
    return closes.rolling(window=window, min_periods=window).mean().round(2)


def compute_rsi(closes: pd.Series, period: int = 14) -> pd.Series:
    """
    RSI-14 using Wilder's smoothed average (standard industry method).
    Returns NaN for the first `period` entries.
    Rounded to 2 decimal places.
    """
    delta = closes.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    # Wilder smoothing (equivalent to EWM with alpha=1/period)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi.round(2)


def enrich_with_technicals(snapshots: list) -> list:
    """
    Adds sma_20, sma_50, sma_200, above_sma_200, rsi_14 to every snapshot.
    Also back-fills these values into the snapshot files on disk.
    Returns the enriched snapshot list.
    """
    if not snapshots:
        return snapshots

    closes = pd.Series(
        [float(s["close"]) for s in snapshots],
        index=[s["date"] for s in snapshots],
        name="close",
    )

    sma_20  = compute_sma(closes, 20)
    sma_50  = compute_sma(closes, 50)
    sma_200 = compute_sma(closes, 200)
    rsi_14  = compute_rsi(closes, 14)

    for i, snap in enumerate(snapshots):
        d = snap["date"]
        s20  = None if pd.isna(sma_20.iloc[i])  else float(sma_20.iloc[i])
        s50  = None if pd.isna(sma_50.iloc[i])  else float(sma_50.iloc[i])
        s200 = None if pd.isna(sma_200.iloc[i]) else float(sma_200.iloc[i])
        r14  = None if pd.isna(rsi_14.iloc[i])  else float(rsi_14.iloc[i])

        snap["sma_20"]        = s20
        snap["sma_50"]        = s50
        snap["sma_200"]       = s200
        snap["above_sma_200"] = (float(snap["close"]) > s200) if s200 is not None else None
        snap["rsi_14"]        = r14

        # Back-fill snapshot file on disk
        snap_path = os.path.join(SNAPSHOT_DIR, f"{d}.json")
        if os.path.exists(snap_path):
            try:
                with open(snap_path, "w", encoding="utf-8") as f:
                    json.dump(snap, f, indent=2, ensure_ascii=False)
            except Exception as e:
                log.warning("Could not back-fill snapshot %s: %s", d, e)

    log.info("Technicals computed and back-filled for %d snapshots", len(snapshots))
    return snapshots

# ---------------------------------------------------------------------------
# Non-trading day generator
# ---------------------------------------------------------------------------

def generate_non_trading_days(snapshots: list) -> list:
    """
    For every calendar day between the first and last snapshot date,
    generates a skeleton entry for weekends and NSE holidays.
    These are included in chart-data.json so the frontend can render
    gap labels ("Closed — Diwali", "Saturday") without any data gaps
    causing chart artifacts.

    Only generates for the CHART_WINDOW_DAYS range to keep payload small.
    """
    if not snapshots:
        return []

    trading_dates = {s["date"] for s in snapshots}

    # Determine the window start
    last_date = datetime.strptime(snapshots[-1]["date"], "%Y-%m-%d").date()
    window_start = last_date - timedelta(days=CHART_WINDOW_DAYS * 1.5)  # generous buffer

    # Load holidays for all relevant years
    years_in_window = set()
    d = window_start
    while d <= last_date:
        years_in_window.add(d.year)
        d += timedelta(days=1)

    all_holidays = {}
    for yr in years_in_window:
        try:
            all_holidays.update(load_holiday_names(yr))
        except SystemExit:
            pass

    # Walk every calendar day in window
    non_trading = []
    d = window_start
    while d <= last_date:
        date_str = d.strftime("%Y-%m-%d")
        if date_str not in trading_dates:
            weekday_idx = d.weekday()
            if weekday_idx > 4:
                day_type = "weekend"
                label = "Saturday" if weekday_idx == 5 else "Sunday"
            elif date_str in all_holidays:
                day_type = "nse_holiday"
                label = all_holidays[date_str]
            else:
                # Gaps before data collection started — skip
                d += timedelta(days=1)
                continue

            non_trading.append({
                "date":           date_str,
                "type":           day_type,
                "weekday":        ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][weekday_idx],
                "weekday_short":  ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][weekday_idx],
                "weekday_index":  weekday_idx,
                "close":          None,
                "holiday_name":   label if day_type == "nse_holiday" else None,
            })
        d += timedelta(days=1)

    return non_trading

# ---------------------------------------------------------------------------
# Summary statistics
# ---------------------------------------------------------------------------

def compute_summary(trading_snapshots: list) -> dict:
    """
    Computes summary stats for the chart header cards.
    Uses the full enriched trading snapshot history.
    """
    if not trading_snapshots:
        return {}

    closes = [float(s["close"]) for s in trading_snapshots]
    pct_changes = [s["pct_change"] for s in trading_snapshots if s.get("pct_change") is not None]

    latest = trading_snapshots[-1]
    prev   = trading_snapshots[-2] if len(trading_snapshots) >= 2 else None

    # YTD: first snapshot of the current calendar year
    current_year = latest["date"][:4]
    ytd_snaps = [s for s in trading_snapshots if s["date"].startswith(current_year)]
    ytd_start_close = float(ytd_snaps[0]["prev_close"]) if ytd_snaps and ytd_snaps[0].get("prev_close") else None
    ytd_pct = round(
        (float(latest["close"]) - ytd_start_close) / ytd_start_close * 100, 2
    ) if ytd_start_close else None

    # 52-week range
    one_year_ago = (datetime.strptime(latest["date"], "%Y-%m-%d") - timedelta(days=365)).strftime("%Y-%m-%d")
    ttm_snaps = [s for s in trading_snapshots if s["date"] >= one_year_ago]
    ttm_closes = [float(s["close"]) for s in ttm_snaps]

    # Win rate: % of days with close > prev_close
    gains = [s for s in trading_snapshots if s.get("direction") == "gain"]
    win_rate = round(len(gains) / len(trading_snapshots) * 100, 1) if trading_snapshots else None

    # Largest single-day move in 52W
    ttm_moves = [abs(s.get("pct_change", 0)) for s in ttm_snaps if s.get("pct_change") is not None]

    return {
        "latest_close":         float(latest["close"]),
        "latest_date":          latest["date"],
        "prev_close":           float(latest["prev_close"]) if latest.get("prev_close") else None,
        "day_pct_change":       latest.get("pct_change"),
        "day_direction":        latest.get("direction"),
        "ytd_pct_change":       ytd_pct,
        "52w_high":             round(max(ttm_closes), 2) if ttm_closes else None,
        "52w_low":              round(min(ttm_closes), 2) if ttm_closes else None,
        "52w_largest_move_pct": round(max(ttm_moves), 2) if ttm_moves else None,
        "all_time_high":        round(max(closes), 2),
        "all_time_high_date":   trading_snapshots[closes.index(max(closes))]["date"],
        "sma_20":               latest.get("sma_20"),
        "sma_50":               latest.get("sma_50"),
        "sma_200":              latest.get("sma_200"),
        "above_sma_200":        latest.get("above_sma_200"),
        "rsi_14":               latest.get("rsi_14"),
        "win_rate_all_time":    win_rate,
        "total_trading_days":   len(trading_snapshots),
    }

# ---------------------------------------------------------------------------
# Main assembler
# ---------------------------------------------------------------------------

def build() -> str:
    """
    Main entry point.
    1. Load all snapshots
    2. Enrich with technicals
    3. Generate non-trading day entries
    4. Trim to CHART_WINDOW_DAYS
    5. Assemble and write chart-data.json
    Returns output file path.
    """
    log.info("=" * 60)
    log.info("build_chart_data.py starting")
    log.info("=" * 60)

    # 1. Load
    all_snapshots = load_all_snapshots()
    if not all_snapshots:
        log.error("No snapshots found in %s — aborting", SNAPSHOT_DIR)
        raise FileNotFoundError(f"No snapshots in {SNAPSHOT_DIR}")

    # 2. Enrich with technicals (modifies in place + back-fills disk)
    all_snapshots = enrich_with_technicals(all_snapshots)

    # 3. Trim trading snapshots to window before mixing in non-trading days
    if len(all_snapshots) > CHART_WINDOW_DAYS:
        windowed_trading = all_snapshots[-CHART_WINDOW_DAYS:]
    else:
        windowed_trading = all_snapshots

    # 4. Generate non-trading day stubs for the window
    non_trading = generate_non_trading_days(windowed_trading)

    # 5. Merge and sort all days
    all_days = windowed_trading + non_trading
    all_days.sort(key=lambda x: x["date"])

    # 6. Summary stats (uses full history, not just window)
    summary = compute_summary(all_snapshots)

    # 7. Assemble payload
    payload = {
        "_meta": {
            "schema_version":  SCHEMA_VERSION,
            "generated_at":    datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
            "latest_date":     all_snapshots[-1]["date"],
            "total_days":      len(all_days),
            "trading_days":    len(windowed_trading),
            "non_trading_days": len(non_trading),
            "window_days":     CHART_WINDOW_DAYS,
            "technicals_note": "SMA/RSI computed from full history; window shown is last 252 trading days",
        },
        "summary": summary,
        "days": all_days,
    }

    # 8. Write output
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)  # minified for KV

    size_kb = os.path.getsize(OUTPUT_PATH) / 1024
    log.info("chart-data.json written: %s (%.1f KB, %d total days)",
             OUTPUT_PATH, size_kb, len(all_days))

    if size_kb > 900:
        log.warning("Payload is %.1f KB — approaching Cloudflare KV 25MB limit (fine, just noting)", size_kb)

    return OUTPUT_PATH


if __name__ == "__main__":
    build()
