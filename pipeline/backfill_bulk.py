"""
backfill_bulk.py

Fetches NIFTY 50 OHLCV for a full date range in a SINGLE yfinance call,
then writes one snapshot JSON per trading day to data/snapshots/.

Designed for the backfill workflow where:
  - NSE primary always fails from CI IPs (blocked)
  - Calling yfinance per-date triggers rate limiting after ~30 requests
  - One bulk yfinance call covers months of data with zero rate-limit risk

Usage:
  python pipeline/backfill_bulk.py --start 2025-04-01 --end 2026-06-29
  python pipeline/backfill_bulk.py --start 2025-04-01 --end 2026-06-29 --dry-run

Called by:
  .github/workflows/backfill.yml

See: docs/03-data-pipeline-spec.md
     docs/05-json-schema.md (schema v1.1)
"""

import os
import json
import sys
import logging
import argparse
from datetime import datetime, date, timedelta
from typing import Optional

import yfinance as yf
import pandas as pd

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SNAPSHOT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "snapshots"
)
os.makedirs(SNAPSHOT_DIR, exist_ok=True)

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("backfill_bulk")

# ---------------------------------------------------------------------------
# Bulk fetch
# ---------------------------------------------------------------------------

def fetch_bulk(start: date, end: date) -> pd.DataFrame:
    """
    Fetches ^NSEI OHLCV for the full date range in one yfinance call.
    Returns a DataFrame indexed by plain date (no timezone), columns:
    Open, High, Low, Close, Volume.
    Only trading days are returned (yfinance excludes weekends/holidays).
    """
    log.info("[yfinance] Fetching ^NSEI bulk: %s to %s", start, end)

    # yfinance end date is exclusive — add 1 day to include end
    end_exclusive = end + timedelta(days=1)

    ticker = yf.Ticker("^NSEI")
    df = ticker.history(
        start=start.strftime("%Y-%m-%d"),
        end=end_exclusive.strftime("%Y-%m-%d"),
        interval="1d",
        auto_adjust=True,
    )

    if df.empty:
        log.critical("yfinance returned empty dataframe for ^NSEI (%s to %s)", start, end)
        sys.exit(1)

    # Normalise timezone-aware index to plain date objects
    df.index = pd.to_datetime(df.index).normalize().date

    log.info("[yfinance] Got %d trading days", len(df))
    return df[["Open", "High", "Low", "Close", "Volume"]]

# ---------------------------------------------------------------------------
# Snapshot writer (mirrors fetch_nifty._write_snapshot exactly)
# ---------------------------------------------------------------------------

def write_snapshot(
    target_date: date,
    row: pd.Series,
    prev_close: Optional[float],
    dry_run: bool = False,
) -> str:
    """
    Assembles and writes snapshot JSON for a single trading day.
    Schema matches fetch_nifty.py _write_snapshot exactly (schema v1.1).
    """
    date_str      = target_date.strftime("%Y-%m-%d")
    weekday_idx   = target_date.weekday()
    close         = round(float(row["Close"]),  2)
    open_         = round(float(row["Open"]),   2)
    high          = round(float(row["High"]),   2)
    low           = round(float(row["Low"]),    2)
    volume        = int(row["Volume"])

    # Direction
    if prev_close is None:
        direction  = "flat"
        pct_change = 0.0
    elif close > prev_close:
        direction  = "gain"
        pct_change = round((close - prev_close) / prev_close * 100, 2)
    elif close < prev_close:
        direction  = "loss"
        pct_change = round((close - prev_close) / prev_close * 100, 2)
    else:
        direction  = "flat"
        pct_change = 0.0

    intraday_range_pts = round(high - low, 2)
    intraday_range_pct = round(
        (intraday_range_pts / prev_close * 100) if prev_close else 0.0, 2
    )

    snapshot = {
        # Identity
        "date":          date_str,
        "type":          "trading",
        "weekday":       DAY_NAMES[weekday_idx],
        "weekday_short": DAY_SHORT[weekday_idx],
        "weekday_index": weekday_idx,

        # OHLCV
        "open":       open_,
        "high":       high,
        "low":        low,
        "close":      close,
        "prev_close": prev_close,
        "volume":     volume,

        # Derived
        "pct_change":          pct_change,
        "direction":           direction,
        "intraday_range_pts":  intraday_range_pts,
        "intraday_range_pct":  intraday_range_pct,
        "bar_base": round(min(close, prev_close), 2) if prev_close else close,
        "bar_top":  round(max(close, prev_close), 2) if prev_close else close,

        # Technicals — populated later by build_chart_data.py
        "sma_20":        None,
        "sma_50":        None,
        "sma_200":       None,
        "above_sma_200": None,
        "rsi_14":        None,

        # Flags
        "significant_move": abs(pct_change) > 1.0,

        # Source metadata
        "_source":     "yfinance_bulk",
        "_fetched_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
    }

    path = os.path.join(SNAPSHOT_DIR, f"{date_str}.json")

    if dry_run:
        log.info("[DRY RUN] Would write: %s (close=%.2f, %s)", path, close, direction)
        return path

    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    log.info("Snapshot written: %s (close=%.2f, %s)", path, close, direction)
    return path

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Bulk-backfill NIFTY 50 snapshots using a single yfinance call."
    )
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD (inclusive)")
    parser.add_argument("--end",   required=True, help="End date YYYY-MM-DD (inclusive)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Build snapshots in memory but do not write files")
    args = parser.parse_args()

    start = datetime.strptime(args.start, "%Y-%m-%d").date()
    end   = datetime.strptime(args.end,   "%Y-%m-%d").date()

    log.info("=" * 60)
    log.info("backfill_bulk.py: %s → %s%s", start, end,
             " [DRY RUN]" if args.dry_run else "")
    log.info("=" * 60)

    # 1. Bulk fetch — one HTTP request
    df = fetch_bulk(start, end)

    # 2. Write snapshots in chronological order
    written  = 0
    skipped  = 0
    prev_close: Optional[float] = None

    for target_date, row in df.iterrows():
        snap_path = os.path.join(SNAPSHOT_DIR, f"{target_date.strftime('%Y-%m-%d')}.json")

        # Idempotency — skip if already exists
        if os.path.exists(snap_path):
            log.info("Already exists, skipping: %s", snap_path)
            # Still update prev_close from the existing file
            with open(snap_path) as f:
                prev_close = json.load(f).get("close")
            skipped += 1
            continue

        write_snapshot(target_date, row, prev_close, dry_run=args.dry_run)
        prev_close = round(float(row["Close"]), 2)
        written += 1

    log.info("=" * 60)
    log.info("Done. Written: %d  Skipped (already existed): %d", written, skipped)
    log.info("=" * 60)


if __name__ == "__main__":
    main()
