"""
build_chart_data.py

Reads all daily snapshots from data/snapshots/*.json, computes rolling
technicals (SMA-20, SMA-50, SMA-200, RSI-14), and assembles the full
chart-data.json payload that gets written to Cloudflare KV.

Output schema: docs/05-json-schema.md (v1.1)

Output: data/chart-data.json
"""

import os
import json
import logging
from datetime import datetime, date, timedelta
from collections import defaultdict

import pandas as pd
import numpy as np

from holiday_manager import load_trading_holidays, load_holiday_names

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PIPELINE_DIR    = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT       = os.path.dirname(PIPELINE_DIR)
SNAPSHOT_DIR    = os.path.join(REPO_ROOT, "data", "snapshots")
OUTPUT_PATH     = os.path.join(REPO_ROOT, "data", "chart-data.json")

SCHEMA_VERSION  = "1.1"
CHART_WINDOW_DAYS = 31   # calendar days shown in the UI window
ANALYTICS_1Y    = 252   # trading days for 1-year lookback
ANALYTICS_30D   = 30    # trading days for 30-day lookback

DAY_NAMES = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
DAY_SHORT = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]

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
    return closes.rolling(window=window, min_periods=window).mean().round(2)

def compute_rsi(closes: pd.Series, period: int = 14) -> pd.Series:
    delta = closes.diff()
    gain  = delta.clip(lower=0)
    loss  = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    rs  = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi.round(2)

def enrich_with_technicals(snapshots: list) -> list:
    if not snapshots:
        return snapshots
    closes = pd.Series(
        [float(s["close"]) for s in snapshots],
        index=[s["date"] for s in snapshots],
    )
    sma_20  = compute_sma(closes, 20)
    sma_50  = compute_sma(closes, 50)
    sma_200 = compute_sma(closes, 200)
    rsi_14  = compute_rsi(closes, 14)

    for i, snap in enumerate(snapshots):
        d    = snap["date"]
        s20  = None if pd.isna(sma_20.iloc[i])  else float(sma_20.iloc[i])
        s50  = None if pd.isna(sma_50.iloc[i])  else float(sma_50.iloc[i])
        s200 = None if pd.isna(sma_200.iloc[i]) else float(sma_200.iloc[i])
        r14  = None if pd.isna(rsi_14.iloc[i])  else float(rsi_14.iloc[i])
        snap["sma_20"]        = s20
        snap["sma_50"]        = s50
        snap["sma_200"]       = s200
        snap["above_sma_200"] = (float(snap["close"]) > s200) if s200 is not None else None
        snap["rsi_14"]        = r14
        # Back-fill snapshot file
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

def generate_non_trading_days(window_start: date, window_end: date, trading_dates: set) -> list:
    """
    Returns skeleton entries for every weekend/holiday in the calendar window.
    """
    years = set()
    d = window_start
    while d <= window_end:
        years.add(d.year)
        d += timedelta(days=1)

    all_holidays = {}
    for yr in years:
        try:
            all_holidays.update(load_holiday_names(yr))
        except SystemExit:
            pass

    non_trading = []
    d = window_start
    while d <= window_end:
        date_str = d.strftime("%Y-%m-%d")
        if date_str not in trading_dates:
            weekday_idx = d.weekday()
            if weekday_idx > 4:
                day_type     = "weekend"
                holiday_name = None
            elif date_str in all_holidays:
                day_type     = "nse_holiday"
                holiday_name = all_holidays[date_str]
            else:
                d += timedelta(days=1)
                continue
            non_trading.append({
                "date":          date_str,
                "type":          day_type,
                "weekday":       DAY_NAMES[weekday_idx],
                "weekday_short": DAY_SHORT[weekday_idx],
                "weekday_index": weekday_idx,
                "holiday_name":  holiday_name,
            })
        d += timedelta(days=1)
    return non_trading

# ---------------------------------------------------------------------------
# Bridges array
# ---------------------------------------------------------------------------

def compute_bridges(all_days: list) -> list:
    """
    One bridge entry per contiguous non-trading band.
    bridge_y = close of the last trading day before the band.
    """
    bridges = []
    last_trading_close = None
    band_start = None

    for i, day in enumerate(all_days):
        if day["type"] == "trading":
            if band_start is not None:
                # Close the band
                bridges.append({
                    "bridge_y":   last_trading_close,
                    "start_date": band_start,
                    "end_date":   all_days[i - 1]["date"],
                    "reason":     _bridge_reason(all_days, band_start, all_days[i - 1]["date"]),
                })
                band_start = None
            last_trading_close = float(day["close"])
        else:
            if band_start is None and last_trading_close is not None:
                band_start = day["date"]

    return bridges

def _bridge_reason(all_days: list, start: str, end: str) -> str:
    types = {d["type"] for d in all_days if start <= d["date"] <= end}
    if "nse_holiday" in types and "weekend" in types:
        return "weekend+holiday"
    if "nse_holiday" in types:
        return "nse_holiday"
    return "weekend"

# ---------------------------------------------------------------------------
# analytics.component_a — Window Snapshot
# ---------------------------------------------------------------------------

def compute_component_a(window_trading: list) -> dict:
    if not window_trading:
        return {}
    closes = [float(s["close"]) for s in window_trading]
    dates  = [s["date"] for s in window_trading]
    high_val  = max(closes)
    high_date = dates[closes.index(high_val)]
    low_val   = min(closes)
    low_date  = dates[closes.index(low_val)]
    first_close = closes[0]
    last_close  = closes[-1]
    net_pts = round(last_close - first_close, 2)
    net_pct = round((last_close - first_close) / first_close * 100, 2) if first_close else 0
    direction = "gain" if net_pts > 0 else ("loss" if net_pts < 0 else "flat")
    return {
        "window_high": {"value": round(high_val, 2), "date": high_date},
        "window_low":  {"value": round(low_val,  2), "date": low_date},
        "net_change":  {"points": net_pts, "pct": net_pct, "direction": direction},
    }

# ---------------------------------------------------------------------------
# analytics.card_row_2 — Multi-Period Returns
# ---------------------------------------------------------------------------

def compute_card_row_2(all_trading: list) -> dict:
    """
    All periods anchor to the latest trading day.
    """
    if not all_trading:
        return {}
    latest_close = float(all_trading[-1]["close"])
    latest_date  = all_trading[-1]["date"]

    periods = {
        "1w":  5,
        "2w":  10,
        "1m":  21,
        "3m":  63,
        "6m":  126,
        "1y":  252,
    }

    result = {}
    for key, n in periods.items():
        if len(all_trading) > n:
            base = float(all_trading[-(n + 1)]["close"])
            pts  = round(latest_close - base, 2)
            pct  = round((latest_close - base) / base * 100, 2) if base else 0
            result[key] = {
                "points":    pts,
                "pct":       pct,
                "direction": "gain" if pts > 0 else ("loss" if pts < 0 else "flat"),
            }
        else:
            result[key] = None

    # YTD: first trading day of current calendar year
    current_year = latest_date[:4]
    ytd_snaps = [s for s in all_trading if s["date"].startswith(current_year)]
    if len(ytd_snaps) >= 2:
        ytd_base = float(ytd_snaps[0]["close"])
        pts  = round(latest_close - ytd_base, 2)
        pct  = round((latest_close - ytd_base) / ytd_base * 100, 2) if ytd_base else 0
        result["ytd"] = {
            "points":    pts,
            "pct":       pct,
            "direction": "gain" if pts > 0 else ("loss" if pts < 0 else "flat"),
        }
    else:
        result["ytd"] = None

    return result

# ---------------------------------------------------------------------------
# analytics.component_b — Weekday Intelligence Matrix
# ---------------------------------------------------------------------------

def compute_component_b(all_trading: list) -> dict:
    """
    Computes weekday stats for 30d and 1y lookbacks.
    """
    weekday_keys = ["Monday","Tuesday","Wednesday","Thursday","Friday"]
    result = {}

    lookbacks = {"30d": ANALYTICS_30D, "1y": ANALYTICS_1Y}
    yearly_avgs = {}  # weekday -> avg_pct_change over 1y, for deviation calc

    for period_key, n_days in lookbacks.items():
        subset = all_trading[-n_days:] if len(all_trading) >= n_days else all_trading
        by_weekday = defaultdict(list)
        for snap in subset:
            wd = snap.get("weekday")
            if wd in weekday_keys and snap.get("pct_change") is not None:
                by_weekday[wd].append(snap)

        period_result = {}
        for wd in weekday_keys:
            snaps = by_weekday[wd]
            total = len(snaps)
            if total == 0:
                period_result[wd] = {
                    "total_sessions": 0, "positive_sessions": 0,
                    "negative_sessions": 0, "flat_sessions": 0,
                    "avg_pct_change": None,
                    "best_session":  None,
                    "worst_session": None,
                    "suppressed": True,
                    "deviation_from_1y": None,
                }
                continue

            pos   = sum(1 for s in snaps if s.get("direction") == "gain")
            neg   = sum(1 for s in snaps if s.get("direction") == "loss")
            flat  = sum(1 for s in snaps if s.get("direction") == "flat")
            pcts  = [float(s["pct_change"]) for s in snaps]
            avg   = round(sum(pcts) / len(pcts), 2)

            best  = max(snaps, key=lambda s: float(s["pct_change"]))
            worst = min(snaps, key=lambda s: float(s["pct_change"]))

            suppressed = total < 3

            if period_key == "1y":
                yearly_avgs[wd] = avg

            period_result[wd] = {
                "total_sessions":    total,
                "positive_sessions": pos,
                "negative_sessions": neg,
                "flat_sessions":     flat,
                "avg_pct_change":    avg,
                "best_session":  {"value": float(best["pct_change"]),  "date": best["date"]},
                "worst_session": {"value": float(worst["pct_change"]), "date": worst["date"]},
                "suppressed": suppressed,
                "deviation_from_1y": None,  # filled in after both periods computed
            }

        result[period_key] = period_result

    # Fill deviation_from_1y on 30d rows
    for wd in weekday_keys:
        row_30d = result.get("30d", {}).get(wd)
        if row_30d and row_30d["avg_pct_change"] is not None and wd in yearly_avgs:
            row_30d["deviation_from_1y"] = round(
                row_30d["avg_pct_change"] - yearly_avgs[wd], 2
            )

    return result

# ---------------------------------------------------------------------------
# analytics.card_row_4 — Gap Analysis
# ---------------------------------------------------------------------------

def compute_card_row_4(all_trading: list, window_trading: list) -> dict:
    if not all_trading or not window_trading:
        return {}

    # 1Y subset for post-holiday average only
    subset_1y = all_trading[-ANALYTICS_1Y:] if len(all_trading) >= ANALYTICS_1Y else all_trading
    trading_dates_1y = {s["date"]: s for s in subset_1y}
    sorted_dates_1y  = sorted(trading_dates_1y.keys())

    # FIX #3: Post-weekend avg uses WINDOW Mondays only (not 1Y)
    # Rationale: this metric appears in the Gap Analysis card which is scoped
    # to the current 31-day display window. Using 1Y Mondays mixes long-term
    # regime bias with the current window's post-weekend behaviour.
    monday_pcts_window = [
        float(s["pct_change"]) for s in window_trading
        if s.get("weekday") == "Monday" and s.get("pct_change") is not None
    ]
    post_weekend_avg = (
        round(sum(monday_pcts_window) / len(monday_pcts_window), 2)
        if monday_pcts_window else None
    )

    # Post-holiday: first trading day after each holiday — 1Y lookback
    years_needed = {s["date"][:4] for s in subset_1y}
    all_holiday_dates = set()
    for yr in years_needed:
        try:
            all_holiday_dates.update(load_trading_holidays(int(yr)))
        except Exception:
            pass

    post_holiday_pcts = []
    for i, d in enumerate(sorted_dates_1y):
        if i == 0:
            continue
        prev_dt = datetime.strptime(sorted_dates_1y[i - 1], "%Y-%m-%d").date()
        curr_dt = datetime.strptime(d, "%Y-%m-%d").date()
        gap_has_holiday = False
        check = prev_dt + timedelta(days=1)
        while check < curr_dt:
            if check.strftime("%Y-%m-%d") in all_holiday_dates:
                gap_has_holiday = True
                break
            check += timedelta(days=1)
        if gap_has_holiday and trading_dates_1y[d].get("pct_change") is not None:
            post_holiday_pcts.append(float(trading_dates_1y[d]["pct_change"]))

    post_holiday_avg = round(sum(post_holiday_pcts) / len(post_holiday_pcts), 2) if post_holiday_pcts else None

    # FIX #2: Longest green/red streak — flat sessions must reset both streaks.
    # Previously only 'loss' reset green and only 'gain' reset red;
    # 'flat' fell through to the else branch which also reset both — but the
    # else branch was missing the tmp_g_start / tmp_r_start resets, causing
    # the next gain/loss after a flat to inherit the old streak start date.
    green_streak = red_streak = 0
    cur_green = cur_red = 0
    g_start = g_end = r_start = r_end = None
    tmp_g_start = tmp_r_start = None

    for snap in window_trading:
        d_str = snap["date"]
        direction = snap.get("direction")
        if direction == "gain":
            cur_red = 0
            tmp_r_start = None
            if cur_green == 0:
                tmp_g_start = d_str
            cur_green += 1
            if cur_green > green_streak:
                green_streak = cur_green
                g_start = tmp_g_start
                g_end = d_str
        elif direction == "loss":
            cur_green = 0
            tmp_g_start = None
            if cur_red == 0:
                tmp_r_start = d_str
            cur_red += 1
            if cur_red > red_streak:
                red_streak = cur_red
                r_start = tmp_r_start
                r_end = d_str
        else:
            # flat or unknown — resets both streaks fully
            cur_green = 0
            cur_red = 0
            tmp_g_start = None
            tmp_r_start = None

    window_closes = [float(s["close"]) for s in window_trading]
    window_mean   = sum(window_closes) / len(window_closes) if window_closes else 0
    days_above    = sum(1 for c in window_closes if c > window_mean)
    pct_above     = round(days_above / len(window_closes) * 100, 1) if window_closes else None

    return {
        "post_weekend_avg_pct":  post_weekend_avg,
        "post_holiday_avg_pct":  post_holiday_avg,
        "longest_green_streak":  {
            "sessions":   green_streak,
            "start_date": g_start,
            "end_date":   g_end,
        } if green_streak > 0 else None,
        "longest_red_streak": {
            "sessions":   red_streak,
            "start_date": r_start,
            "end_date":   r_end,
        } if red_streak > 0 else None,
        "pct_days_above_30d_avg": pct_above,
        "gap_definition": "Friday Close to Monday Close (NAV execution basis)",
    }

# ---------------------------------------------------------------------------
# analytics.card_row_5 — Volatility Regime
# ---------------------------------------------------------------------------

def compute_card_row_5(all_trading: list, window_trading: list) -> dict:
    if not all_trading or not window_trading:
        return {}

    subset_1y = all_trading[-ANALYTICS_1Y:] if len(all_trading) >= ANALYTICS_1Y else all_trading

    # 1Y norm: average intraday range in points
    ranges_1y = [
        float(s["intraday_range_pts"]) for s in subset_1y
        if s.get("intraday_range_pts") is not None
    ]
    norm_1y = round(sum(ranges_1y) / len(ranges_1y), 2) if ranges_1y else None

    # Window average swing
    ranges_win = [
        float(s["intraday_range_pts"]) for s in window_trading
        if s.get("intraday_range_pts") is not None
    ]
    avg_swing_pts = round(sum(ranges_win) / len(ranges_win), 2) if ranges_win else None
    latest_close  = float(window_trading[-1]["close"])
    avg_swing_pct = round(avg_swing_pts / latest_close * 100, 2) if avg_swing_pts else None

    # Swing ratio
    swing_ratio = round(avg_swing_pts / norm_1y, 3) if (avg_swing_pts and norm_1y) else None

    # FIX #4: Corrected regime thresholds.
    # Previous: calm < 0.75 / elevated < 1.5 / high_vol >= 1.5
    # swing_ratio=1.002 (0.2% above norm) was wrongly classified 'elevated'.
    # New four-tier scale:
    #   calm           < 0.85   (meaningfully below norm — lumpsum favoured)
    #   normal   0.85 – 1.15   (within ±15% of norm — no action signal)
    #   elevated 1.15 – 1.5    (noticeably above norm — STP recommended)
    #   high_volatility >= 1.5  (well outside norm — SIP / pause lumpsum)
    if swing_ratio is None:
        regime = "normal"
    elif swing_ratio < 0.85:
        regime = "calm"
    elif swing_ratio < 1.15:
        regime = "normal"
    elif swing_ratio < 1.5:
        regime = "elevated"
    else:
        regime = "high_volatility"

    regime_labels = {
        "calm":            "Calm \u2014 Favours Lumpsum Deployment",
        "normal":          "Normal \u2014 No Specific Entry Signal",
        "elevated":        "Elevated \u2014 Consider Staggered Entry (STP)",
        "high_volatility": "High Volatility \u2014 Favours SIP / Pause Lumpsum",
    }

    # FIX #5: Use round(..., 1) not int() to avoid truncating 0.2 → 0.
    if swing_ratio is not None and norm_1y:
        diff_pct = round(abs((avg_swing_pts - norm_1y) / norm_1y * 100), 1)
    else:
        diff_pct = 0.0

    if regime == "calm":
        copy = (
            f"Market swings are {diff_pct}% below the 1-year average. "
            f"Conditions favour deploying a lumpsum or increasing your SIP amount."
        )
    elif regime == "normal":
        copy = (
            f"Market swings are {diff_pct}% {'above' if avg_swing_pts and norm_1y and avg_swing_pts >= norm_1y else 'below'} "
            f"the 1-year average — within normal range. No specific entry-timing signal."
        )
    elif regime == "elevated":
        copy = (
            f"Market swings are {diff_pct}% above the 1-year average. "
            f"Consider spreading a lumpsum over 2\u20133 tranches (STP) rather than a single deployment."
        )
    else:
        copy = (
            f"Market swings are {diff_pct}% above the 1-year average \u2014 well outside normal range. "
            f"A systematic SIP provides better cost averaging than lumpsum right now."
        )

    # High-vol and calm day counts in window
    high_vol_days = 0
    calm_days     = 0
    if norm_1y:
        for s in window_trading:
            r = s.get("intraday_range_pts")
            if r is None:
                continue
            r = float(r)
            if r > 1.5 * norm_1y:
                high_vol_days += 1
            elif r < 0.5 * norm_1y:
                calm_days += 1

    # Intra-window drawdown: max peak-to-trough on closes
    closes = [float(s["close"]) for s in window_trading]
    peak   = closes[0]
    max_dd = 0.0
    for c in closes:
        if c > peak:
            peak = c
        dd = c - peak
        if dd < max_dd:
            max_dd = dd
    dd_pct = round(max_dd / peak * 100, 2) if peak else 0

    return {
        "avg_daily_swing_pts": avg_swing_pts,
        "avg_daily_swing_pct": avg_swing_pct,
        "norm_1y_swing_pts":   norm_1y,
        "swing_ratio":         swing_ratio,
        "regime":              regime,
        "regime_label":        regime_labels[regime],
        "regime_copy":         copy,
        "high_vol_days":       high_vol_days,
        "calm_days":           calm_days,
        "intra_period_drawdown": {
            "points": round(max_dd, 2),
            "pct":    dd_pct,
        },
    }

# ---------------------------------------------------------------------------
# analytics.rolling — 52W range + monthly returns
# ---------------------------------------------------------------------------

def compute_rolling(all_trading: list) -> dict:
    if not all_trading:
        return {}

    subset_1y  = all_trading[-ANALYTICS_1Y:] if len(all_trading) >= ANALYTICS_1Y else all_trading
    closes_1y  = [float(s["close"]) for s in subset_1y]
    dates_1y   = [s["date"] for s in subset_1y]
    latest_close = closes_1y[-1]

    high_val  = max(closes_1y); high_date = dates_1y[closes_1y.index(high_val)]
    low_val   = min(closes_1y); low_date  = dates_1y[closes_1y.index(low_val)]

    dist_high = round((latest_close - high_val) / high_val * 100, 2)
    dist_low  = round((latest_close - low_val)  / low_val  * 100, 2)

    # Monthly returns: last 12 months
    by_month = defaultdict(list)
    for s in all_trading:
        month_key = s["date"][:7]  # "YYYY-MM"
        by_month[month_key].append(float(s["close"]))

    sorted_months = sorted(by_month.keys())[-12:]
    monthly_returns = {}
    for mk in sorted_months:
        closes = by_month[mk]
        if len(closes) < 2:
            continue
        pct  = round((closes[-1] - closes[0]) / closes[0] * 100, 2)
        monthly_returns[mk] = {
            "pct":       pct,
            "direction": "gain" if pct > 0 else ("loss" if pct < 0 else "flat"),
        }

    return {
        "52w_high":  {"value": round(high_val, 2), "date": high_date},
        "52w_low":   {"value": round(low_val,  2), "date": low_date},
        "distance_from_52w_high_pct": dist_high,
        "distance_from_52w_low_pct":  dist_low,
        "monthly_returns": monthly_returns,
    }

# ---------------------------------------------------------------------------
# Main assembler
# ---------------------------------------------------------------------------

def build() -> str:
    log.info("=" * 60)
    log.info("build_chart_data.py starting")
    log.info("=" * 60)

    # 1. Load all snapshots
    all_snapshots = load_all_snapshots()
    if not all_snapshots:
        raise FileNotFoundError(f"No snapshots in {SNAPSHOT_DIR}")

    # 2. Enrich with technicals
    all_snapshots = enrich_with_technicals(all_snapshots)

    # 3. Determine the 31-calendar-day window
    last_date  = datetime.strptime(all_snapshots[-1]["date"], "%Y-%m-%d").date()
    first_date = last_date - timedelta(days=CHART_WINDOW_DAYS - 1)

    # 4. Trading days inside the window
    window_trading = [s for s in all_snapshots if first_date.strftime("%Y-%m-%d") <= s["date"] <= last_date.strftime("%Y-%m-%d")]
    trading_dates  = {s["date"] for s in window_trading}

    # 5. Non-trading days in the window
    non_trading = generate_non_trading_days(first_date, last_date, trading_dates)

    # 6. Merge and sort
    all_days = window_trading + non_trading
    all_days.sort(key=lambda x: x["date"])

    # 7. Bridges
    bridges = compute_bridges(all_days)

    # 8. Analytics
    analytics = {
        "component_a": compute_component_a(window_trading),
        "card_row_2":  compute_card_row_2(all_snapshots),
        "component_b": compute_component_b(all_snapshots),
        "card_row_4":  compute_card_row_4(all_snapshots, window_trading),
        "card_row_5":  compute_card_row_5(all_snapshots, window_trading),
        "rolling":     compute_rolling(all_snapshots),
    }

    # 9. Meta
    source_used = all_snapshots[-1].get("_source", "nse_primary")
    meta = {
        "last_updated":             datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
        "window_start":             first_date.strftime("%Y-%m-%d"),
        "window_end":               last_date.strftime("%Y-%m-%d"),
        "trading_days_in_window":   len(window_trading),
        "source":                   source_used,
        "schema_version":           SCHEMA_VERSION,
    }

    # 10. Assemble payload
    payload = {
        "meta":      meta,
        "days":      all_days,
        "bridges":   bridges,
        "analytics": analytics,
    }

    # 11. Write output
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)

    size_kb = os.path.getsize(OUTPUT_PATH) / 1024
    log.info("chart-data.json written: %.1f KB, %d total days (%d trading)",
             size_kb, len(all_days), len(window_trading))

    return OUTPUT_PATH


if __name__ == "__main__":
    build()
