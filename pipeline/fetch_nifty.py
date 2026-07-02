"""
fetch_nifty.py

Fetches NIFTY 50 OHLCV closing data for today (or a given date).
Writes a daily snapshot JSON to data/snapshots/YYYY-MM-DD.json.

Data source chain:
  Primary:    NSE India public endpoint (requires session cookie)
  Fallback 1: yfinance ^NSEI (Yahoo Finance, 15-min delay — irrelevant post-close)
  Fallback 2: Stooq (backup if Yahoo is down)

Called by:
  .github/workflows/daily-engine.yml (scheduled 4:05 PM IST / 10:35 UTC)
  .github/workflows/manual-run.yml
  build_chart_data.py (reads from snapshots, does not call this directly)

See: docs/03-data-pipeline-spec.md
     docs/05-json-schema.md (schema v1.1)
     docs/13-holiday-manager.md
"""

import os
import json
import sys
import logging
import argparse
from datetime import datetime, date, timedelta, timezone, time as dtime
from typing import Optional

import requests
import yfinance as yf
import pandas as pd

from holiday_manager import run_daily_check, load_trading_holidays, load_holiday_names

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SNAPSHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "snapshots")
os.makedirs(SNAPSHOT_DIR, exist_ok=True)

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/market-data/live-equity-market",
}

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# NSE closes at 15:30 IST. We require at least 15 min post-close before fetching.
MARKET_CLOSE_IST  = dtime(15, 30)
MIN_FETCH_IST     = dtime(15, 45)
IST               = timezone(timedelta(hours=5, minutes=30))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("fetch_nifty")

# ---------------------------------------------------------------------------
# Market-hours guard
# ---------------------------------------------------------------------------

def _check_market_hours(force_date: Optional[str], skip_check: bool) -> None:
    if force_date or skip_check:
        log.info("Market-hours guard skipped (override active).")
        return

    now_ist = datetime.now(IST).time()
    if now_ist < MIN_FETCH_IST:
        log.info(
            "Market-hours guard: current IST time is %s, before %s. "
            "NSE closes at 15:30 — data not yet available. Exiting cleanly.",
            now_ist.strftime("%H:%M"),
            MIN_FETCH_IST.strftime("%H:%M"),
        )
        log.info("To override, set FORCE_DATE=YYYY-MM-DD or SKIP_HOLIDAY_CHECK=true.")
        sys.exit(0)

# ---------------------------------------------------------------------------
# Source 1: NSE India
# ---------------------------------------------------------------------------

def _fetch_nse(target_date: date) -> dict:
    session = requests.Session()
    session.headers.update(NSE_HEADERS)

    log.info("[NSE] Pre-flight to acquire session cookies...")
    session.get("https://www.nseindia.com", timeout=10)

    date_str = target_date.strftime("%d-%m-%Y")
    url = (
        f"https://www.nseindia.com/api/historical/indicesHistory"
        f"?indexType=NIFTY%2050&from={date_str}&to={date_str}"
    )
    log.info("[NSE] Fetching: %s", url)
    resp = session.get(url, timeout=12)
    resp.raise_for_status()

    data = resp.json()
    rows = data.get("data", {}).get("indexCloseOnlineRecords", [])

    if not rows:
        raise ValueError(f"NSE returned no data for {target_date}")

    row = rows[-1]
    return {
        "open":   round(float(row.get("EOD_OPEN_INDEX_VAL",  row.get("EOD_CLOSE_INDEX_VAL", 0))), 2),
        "high":   round(float(row.get("EOD_HIGH_INDEX_VAL",  row.get("EOD_CLOSE_INDEX_VAL", 0))), 2),
        "low":    round(float(row.get("EOD_LOW_INDEX_VAL",   row.get("EOD_CLOSE_INDEX_VAL", 0))), 2),
        "close":  round(float(row.get("EOD_CLOSE_INDEX_VAL", 0)), 2),
        "volume": int(float(row.get("EOD_TRADED_QTY", 0))),
        "source": "nse_primary",
    }

# ---------------------------------------------------------------------------
# Source 2: yfinance
# ---------------------------------------------------------------------------

def _fetch_yfinance(target_date: date) -> dict:
    log.info("[yfinance] Fetching ^NSEI for %s", target_date)
    end   = target_date + timedelta(days=1)
    start = target_date - timedelta(days=4)

    ticker = yf.Ticker("^NSEI")
    df = ticker.history(start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"), interval="1d")

    if df.empty:
        raise ValueError(f"yfinance returned empty dataframe for ^NSEI on {target_date}")

    df.index = pd.to_datetime(df.index).normalize().date

    if target_date not in df.index:
        raise ValueError(f"yfinance has no row for {target_date} in returned data")

    row = df.loc[target_date]
    return {
        "open":   round(float(row["Open"]),   2),
        "high":   round(float(row["High"]),   2),
        "low":    round(float(row["Low"]),    2),
        "close":  round(float(row["Close"]),  2),
        "volume": int(row["Volume"]),
        "source": "yfinance_fallback",
    }

# ---------------------------------------------------------------------------
# Source 3: Stooq
# ---------------------------------------------------------------------------

def _fetch_stooq(target_date: date) -> dict:
    log.info("[Stooq] Fetching ^NIF for %s", target_date)
    date_str = target_date.strftime("%Y%m%d")
    url = f"https://stooq.com/q/d/l/?s=%5Enif&d1={date_str}&d2={date_str}&i=d"

    resp = requests.get(url, timeout=10, headers={"User-Agent": NSE_HEADERS["User-Agent"]})
    resp.raise_for_status()

    lines = resp.text.strip().splitlines()
    if len(lines) < 2:
        raise ValueError(f"Stooq returned no data for {target_date}")

    header = lines[0].split(",")
    values = lines[-1].split(",")
    row = dict(zip(header, values))

    return {
        "open":   round(float(row.get("Open",  row["Close"])), 2),
        "high":   round(float(row.get("High",  row["Close"])), 2),
        "low":    round(float(row.get("Low",   row["Close"])), 2),
        "close":  round(float(row["Close"]), 2),
        "volume": int(float(row.get("Volume", 0))),
        "source": "stooq_fallback",
    }

# ---------------------------------------------------------------------------
# Previous close resolver
# ---------------------------------------------------------------------------

def _get_prev_close(target_date: date) -> Optional[float]:
    """
    Finds the most recent snapshot before target_date and returns its close.
    Looks back up to 10 calendar days.

    FIX B-06: Previously, if a snapshot existed but had close=null or close=0,
    this function would return that falsy value and the caller would treat it
    as a valid prev_close (or silently propagate null). Now we explicitly
    validate that the loaded close is a positive number before returning it.
    """
    for delta in range(1, 11):
        candidate = target_date - timedelta(days=delta)
        path = os.path.join(SNAPSHOT_DIR, f"{candidate.strftime('%Y-%m-%d')}.json")
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    snap = json.load(f)
                prev = snap.get("close")
                # Explicit validation: must be a real positive number
                if prev is not None and float(prev) > 0:
                    log.info("Found prev_close %.2f from %s", float(prev), candidate)
                    return round(float(prev), 2)
                else:
                    log.warning(
                        "Snapshot %s has invalid close=%r — skipping as prev_close candidate",
                        candidate, prev
                    )
            except Exception as e:
                log.warning("Could not read snapshot %s: %s", candidate, e)
    log.warning("No valid previous snapshot found within 10 days of %s", target_date)
    return None

# ---------------------------------------------------------------------------
# Day classifier
# ---------------------------------------------------------------------------

def _is_trading_day(target_date: date, holidays: set) -> bool:
    if target_date.weekday() > 4:
        return False
    if target_date.strftime("%Y-%m-%d") in holidays:
        return False
    return True

# ---------------------------------------------------------------------------
# Snapshot back-filler
# ---------------------------------------------------------------------------

def _backfill_prev_close(target_date: date) -> bool:
    """
    If the snapshot for target_date exists but has prev_close=null,
    resolve prev_close from prior snapshots and rewrite the file.

    Returns True if a back-fill was performed, False otherwise.

    This is called by build_chart_data.py after loading all snapshots,
    so that any snapshot written without a valid prev_close (e.g. due to
    a pipeline race condition) is corrected before analytics are computed.
    """
    path = os.path.join(SNAPSHOT_DIR, f"{target_date.strftime('%Y-%m-%d')}.json")
    if not os.path.exists(path):
        return False

    with open(path, "r", encoding="utf-8") as f:
        snap = json.load(f)

    if snap.get("prev_close") is not None and float(snap.get("prev_close", 0)) > 0:
        return False  # already correct

    prev_close = _get_prev_close(target_date)
    if prev_close is None:
        log.warning("[backfill] Cannot resolve prev_close for %s", target_date)
        return False

    close = float(snap["close"])
    pct_change = round((close - prev_close) / prev_close * 100, 2)
    direction  = "gain" if close > prev_close else ("loss" if close < prev_close else "flat")
    intraday_range_pts = round(float(snap["high"]) - float(snap["low"]), 2)
    intraday_range_pct = round(intraday_range_pts / prev_close * 100, 2)

    snap["prev_close"]         = prev_close
    snap["pct_change"]         = pct_change
    snap["direction"]          = direction
    snap["intraday_range_pct"] = intraday_range_pct
    snap["bar_base"]           = round(min(close, prev_close), 2)
    snap["bar_top"]            = round(max(close, prev_close), 2)
    snap["significant_move"]   = abs(pct_change) > 1.0

    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2, ensure_ascii=False)

    log.info(
        "[backfill] %s: prev_close set to %.2f, pct_change=%.2f%%, direction=%s",
        target_date, prev_close, pct_change, direction
    )
    return True

# ---------------------------------------------------------------------------
# Snapshot writer
# ---------------------------------------------------------------------------

def _write_snapshot(target_date: date, ohlcv: dict, prev_close: Optional[float],
                    holiday_names: dict) -> str:
    """
    Assembles and writes the full day snapshot to data/snapshots/YYYY-MM-DD.json.

    Note on intraday_range_pct:
      = (high − low) / prev_close × 100
      Expresses intraday range as % of prior session's close (Decision D-13).
      When prev_close is None (first-ever snapshot), defaults to 0.0 and
      a WARNING is logged. The snapshot will be back-filled by
      _backfill_prev_close() on the next pipeline run once a prior snapshot exists.
    """
    date_str = target_date.strftime("%Y-%m-%d")
    weekday_idx = target_date.weekday()
    close = ohlcv["close"]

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

    intraday_range_pts = round(ohlcv["high"] - ohlcv["low"], 2)
    if prev_close:
        intraday_range_pct = round(intraday_range_pts / prev_close * 100, 2)
    else:
        log.warning(
            "[B-06] prev_close is None for %s — intraday_range_pct set to 0.0. "
            "Will be back-filled on next pipeline run.",
            date_str,
        )
        intraday_range_pct = 0.0

    snapshot = {
        "date":            date_str,
        "type":            "trading",
        "weekday":         DAY_NAMES[weekday_idx],
        "weekday_short":   DAY_SHORT[weekday_idx],
        "weekday_index":   weekday_idx,
        "open":            ohlcv["open"],
        "high":            ohlcv["high"],
        "low":             ohlcv["low"],
        "close":           close,
        "prev_close":      prev_close,
        "volume":          ohlcv["volume"],
        "pct_change":      pct_change,
        "direction":       direction,
        "intraday_range_pts": intraday_range_pts,
        "intraday_range_pct": intraday_range_pct,
        "bar_base": round(min(close, prev_close), 2) if prev_close else close,
        "bar_top":  round(max(close, prev_close), 2) if prev_close else close,
        "sma_20":        None,
        "sma_50":        None,
        "sma_200":       None,
        "above_sma_200": None,
        "rsi_14":        None,
        "significant_move": abs(pct_change) > 1.0,
        "_source":       ohlcv["source"],
        "_fetched_at":   datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
    }

    path = os.path.join(SNAPSHOT_DIR, f"{date_str}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)

    log.info("Snapshot written: %s (close=%.2f, %s, source=%s)",
             path, close, direction, ohlcv["source"])
    return path

# ---------------------------------------------------------------------------
# Main fetch orchestrator
# ---------------------------------------------------------------------------

def fetch_day(target_date: date, force_date: Optional[str] = None,
              skip_check: bool = False) -> Optional[str]:
    """
    Main entry point. Fetches OHLCV for target_date using three-source chain.
    Returns path to written snapshot, or None if target_date is non-trading.
    """
    _check_market_hours(force_date, skip_check)
    run_daily_check()

    year = target_date.year
    holidays = load_trading_holidays(year)
    if target_date.month == 12:
        try:
            holidays |= load_trading_holidays(year + 1)
        except SystemExit:
            pass

    holiday_names = load_holiday_names(year)

    if not _is_trading_day(target_date, holidays):
        day_type = "weekend" if target_date.weekday() > 4 else "nse_holiday"
        log.info("%s is %s — no fetch needed", target_date, day_type)
        return None

    snap_path = os.path.join(SNAPSHOT_DIR, f"{target_date.strftime('%Y-%m-%d')}.json")

    # FIX B-06: If snapshot exists but has prev_close=null, attempt back-fill
    # before deciding to skip. This handles the race condition where the
    # snapshot was written during a pipeline run that had no prior snapshot.
    if os.path.exists(snap_path):
        backfilled = _backfill_prev_close(target_date)
        if backfilled:
            log.info("Back-filled prev_close for existing snapshot %s", target_date)
        else:
            log.info("Snapshot already exists for %s, skipping fetch", target_date)
        return snap_path

    prev_close = _get_prev_close(target_date)

    ohlcv = None
    errors = []

    for source_fn, source_name in [
        (_fetch_nse,      "NSE primary"),
        (_fetch_yfinance, "yfinance fallback"),
        (_fetch_stooq,    "Stooq fallback"),
    ]:
        try:
            ohlcv = source_fn(target_date)
            break
        except Exception as e:
            log.warning("%s FAILED: %s", source_name, e)
            errors.append(f"{source_name}: {e}")

    if ohlcv is None:
        log.critical("All data sources failed for %s: %s", target_date, " | ".join(errors))
        sys.exit(1)

    return _write_snapshot(target_date, ohlcv, prev_close, holiday_names)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch NIFTY 50 OHLCV for a given date")
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Target date in YYYY-MM-DD format. Defaults to today.",
    )
    args = parser.parse_args()

    force_date  = os.environ.get("FORCE_DATE", "").strip() or None
    skip_check  = os.environ.get("SKIP_HOLIDAY_CHECK", "false").lower() == "true"

    if args.date:
        target = datetime.strptime(args.date, "%Y-%m-%d").date()
        force_date = args.date
    else:
        target = date.today()

    log.info("=" * 60)
    log.info("fetch_nifty.py starting for date: %s", target)
    log.info("=" * 60)

    result = fetch_day(target, force_date=force_date, skip_check=skip_check)

    if result:
        log.info("SUCCESS: %s", result)
    else:
        log.info("Non-trading day — nothing to fetch.")
        sys.exit(0)
