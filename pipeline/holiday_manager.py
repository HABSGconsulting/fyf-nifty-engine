"""
holiday_manager.py

Predictive NSE holiday calendar acquisition pipeline.
Called by fetch_nifty.py as its first step every day.

Three-tier failover:
  Tier 1: NSE holiday-master API (official, needs cookie session)
  Tier 2: Zerodha MarketIntel public page (no auth, HTML scrape)
  Tier 3: Algorithmic fallback (3 fixed national holidays only)

Look-ahead: From October 1st, also ensures next year's file exists.
All acquired files are git-committed by the calling workflow.

See: docs/13-holiday-manager.md
"""

import os
import json
import sys
import logging
from datetime import datetime, date
from typing import Optional

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PIPELINE_DIR = os.path.dirname(os.path.abspath(__file__))
ALERT_WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "")  # Slack/Telegram optional
GH_TOKEN = os.environ.get("GH_TOKEN", "")                    # For opening GitHub Issues
GH_REPO = os.environ.get("GITHUB_REPOSITORY", "HABSGconsulting/fyf-nifty-engine")

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/resources/exchange-communication-holidays",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("holiday_manager")

# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def holiday_file_path(year: int) -> str:
    return os.path.join(PIPELINE_DIR, f"nse_holidays_{year}.json")


def holiday_file_exists(year: int) -> bool:
    return os.path.exists(holiday_file_path(year))

# ---------------------------------------------------------------------------
# Schema normaliser
# Converts raw tier output into our standard v1.1 schema before writing.
# ---------------------------------------------------------------------------

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _normalise_and_write(year: int, raw_holidays: list, source: str,
                         source_url: str, warning_fallback: bool) -> None:
    """
    Normalise a list of {date, name} dicts into the project schema and write
    to pipeline/nse_holidays_{year}.json.

    raw_holidays: [{'date': 'YYYY-MM-DD', 'name': 'Holiday Name'}, ...]
    """
    trading_holidays = []
    for h in raw_holidays:
        dt = datetime.strptime(h["date"], "%Y-%m-%d")
        weekday_idx = dt.weekday()  # 0=Mon, 6=Sun
        # Only include weekday entries in trading_holidays
        if weekday_idx <= 4:
            trading_holidays.append({
                "date": h["date"],
                "weekday": DAY_NAMES[weekday_idx],
                "name": h["name"],
                "name_short": h.get("name_short", h["name"][:20]),
            })

    # Sort chronologically
    trading_holidays.sort(key=lambda x: x["date"])

    payload = {
        "_meta": {
            "year": year,
            "source": source,
            "source_url": source_url,
            "acquired_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+05:30"),
            "warning_fallback": warning_fallback,
            "schema_version": "1.1",
        },
        "trading_holidays": trading_holidays,
        "weekend_holidays_reference": [],  # Not auto-populated; filled manually for reference
    }

    path = holiday_file_path(year)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    log.info("Written: %s (%d trading holidays)", path, len(trading_holidays))

# ---------------------------------------------------------------------------
# Tier 1: NSE holiday-master API
# ---------------------------------------------------------------------------

def _tier1_nse_api(year: int) -> list:
    """
    Fetches from NSE's official holiday-master API.
    Requires a session cookie obtained from a homepage pre-flight request.
    Returns list of {'date': 'YYYY-MM-DD', 'name': str}
    """
    session = requests.Session()
    session.headers.update(NSE_HEADERS)

    # Pre-flight: capture session cookies
    log.info("[Tier 1] Pre-flight GET to NSE homepage...")
    session.get("https://www.nseindia.com", timeout=10)

    # API call
    log.info("[Tier 1] Requesting NSE holiday-master API...")
    resp = session.get(
        "https://www.nseindia.com/api/holiday-master?type=trading",
        timeout=10,
    )
    resp.raise_for_status()

    data = resp.json()
    raw_list = data.get("trading", [])
    if not raw_list:
        raise ValueError("NSE API returned empty trading holidays list")

    holidays = []
    for item in raw_list:
        raw_date = item.get("tradingDate", "")
        name = item.get("description", "Public Holiday").strip()
        try:
            # NSE format: '01-Jan-2027' or '01-JAN-2027'
            dt = datetime.strptime(raw_date, "%d-%b-%Y")
        except ValueError:
            try:
                dt = datetime.strptime(raw_date, "%d-%B-%Y")
            except ValueError:
                log.warning("Skipping unparseable date: %s", raw_date)
                continue
        if dt.year == year:
            holidays.append({"date": dt.strftime("%Y-%m-%d"), "name": name})

    if not holidays:
        raise ValueError(f"NSE API returned data but zero entries for year {year}")

    log.info("[Tier 1] SUCCESS: %d holidays for %d", len(holidays), year)
    return holidays

# ---------------------------------------------------------------------------
# Tier 2: Zerodha MarketIntel public page
# ---------------------------------------------------------------------------

def _tier2_zerodha_scrape(year: int) -> list:
    """
    Scrapes Zerodha's public holiday calendar page.
    No auth, no API key required.
    Returns list of {'date': 'YYYY-MM-DD', 'name': str}
    """
    url = "https://zerodha.com/marketintel/holiday-calendar/"
    log.info("[Tier 2] Scraping Zerodha MarketIntel: %s", url)

    resp = requests.get(url, timeout=12, headers={
        "User-Agent": NSE_HEADERS["User-Agent"],
        "Accept": "text/html,application/xhtml+xml",
    })
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Find all rows that contain a date and holiday name.
    # Zerodha renders a table with columns: Date | Day | Holiday | Exchange
    holidays = []
    rows = soup.find_all("tr")

    for row in rows:
        cells = row.find_all("td")
        if len(cells) < 3:
            continue
        date_text = cells[0].get_text(strip=True)   # e.g. "26 Jan 2027"
        name_text = cells[2].get_text(strip=True)   # e.g. "Republic Day"
        exchange_text = cells[3].get_text(strip=True) if len(cells) > 3 else ""

        # Only include rows that mention NSE (or both NSE/BSE)
        if "nse" not in exchange_text.lower() and "bse" not in exchange_text.lower():
            continue

        try:
            dt = datetime.strptime(date_text, "%d %b %Y")
        except ValueError:
            try:
                dt = datetime.strptime(date_text, "%d %B %Y")
            except ValueError:
                continue

        if dt.year == year:
            holidays.append({"date": dt.strftime("%Y-%m-%d"), "name": name_text})

    if not holidays:
        raise ValueError(f"Zerodha scrape completed but zero entries found for year {year}")

    log.info("[Tier 2] SUCCESS: %d holidays for %d", len(holidays), year)
    return holidays

# ---------------------------------------------------------------------------
# Tier 3: Algorithmic fallback
# ---------------------------------------------------------------------------

def _tier3_algorithmic_fallback(year: int) -> list:
    """
    Generates only the 3 fixed Indian national holidays that never shift dates.
    WEEKDAY-ONLY entries. Weekends are handled by the pipeline, not this file.
    """
    log.warning("[Tier 3] Activating algorithmic fallback for year %d", year)

    fixed = [
        {"date": f"{year}-01-26", "name": "Republic Day"},
        {"date": f"{year}-08-15", "name": "Independence Day"},
        {"date": f"{year}-10-02", "name": "Gandhi Jayanti"},
    ]

    # Only include if they fall on a weekday
    holidays = []
    for h in fixed:
        dt = datetime.strptime(h["date"], "%Y-%m-%d")
        if dt.weekday() <= 4:  # Mon-Fri
            holidays.append(h)

    log.warning("[Tier 3] Generated %d fixed holidays. Admin review REQUIRED.", len(holidays))
    return holidays

# ---------------------------------------------------------------------------
# Alert dispatcher
# ---------------------------------------------------------------------------

def _send_alert(message: str) -> None:
    """Opens a GitHub Issue and optionally fires a webhook."""
    log.warning("[ALERT] %s", message)

    # GitHub Issue via API
    if GH_TOKEN:
        try:
            resp = requests.post(
                f"https://api.github.com/repos/{GH_REPO}/issues",
                headers={
                    "Authorization": f"token {GH_TOKEN}",
                    "Accept": "application/vnd.github.v3+json",
                },
                json={
                    "title": f"⚠️ Holiday Manager: Tier 3 fallback activated",
                    "body": (
                        f"{message}\n\n"
                        "**Action required:** Manually verify and update the holiday file.\n"
                        "See `docs/13-holiday-manager.md` for instructions."
                    ),
                    "labels": ["ops", "holiday-manager"],
                },
                timeout=8,
            )
            if resp.status_code == 201:
                log.info("GitHub Issue opened: %s", resp.json().get("html_url"))
        except Exception as e:
            log.error("Failed to open GitHub Issue: %s", e)

    # Optional Slack/Telegram webhook
    if ALERT_WEBHOOK_URL:
        try:
            requests.post(
                ALERT_WEBHOOK_URL,
                json={"text": f"⚠️ *fyf-nifty-engine alert*: {message}"},
                timeout=5,
            )
        except Exception as e:
            log.error("Webhook delivery failed: %s", e)

# ---------------------------------------------------------------------------
# Main acquisition controller
# ---------------------------------------------------------------------------

def ensure_holiday_calendar_exists(year: int) -> str:
    """
    Main entry point. Ensures nse_holidays_{year}.json exists and is valid.
    Returns the file path on success. Raises SystemExit only if all tiers
    fail AND Tier 3 also fails (should never happen).
    """
    path = holiday_file_path(year)

    # Happy path: file already exists
    if holiday_file_exists(year):
        log.info("Holiday file for %d already exists: %s", year, path)
        return path

    log.info("Holiday file for %d not found. Starting acquisition...", year)
    warning_fallback = False

    # --- Tier 1 ---
    try:
        holidays = _tier1_nse_api(year)
        _normalise_and_write(
            year, holidays,
            source="tier1_nse_api",
            source_url="https://www.nseindia.com/api/holiday-master?type=trading",
            warning_fallback=False,
        )
        return path
    except Exception as e:
        log.warning("[Tier 1] FAILED: %s", e)

    # --- Tier 2 ---
    try:
        holidays = _tier2_zerodha_scrape(year)
        _normalise_and_write(
            year, holidays,
            source="tier2_zerodha_scrape",
            source_url="https://zerodha.com/marketintel/holiday-calendar/",
            warning_fallback=False,
        )
        return path
    except Exception as e:
        log.warning("[Tier 2] FAILED: %s", e)

    # --- Tier 3 ---
    try:
        holidays = _tier3_algorithmic_fallback(year)
        _normalise_and_write(
            year, holidays,
            source="tier3_algorithmic",
            source_url="",
            warning_fallback=True,
        )
        _send_alert(
            f"All online sources failed for `nse_holidays_{year}.json`. "
            f"Tier 3 algorithmic fallback activated — only 3 fixed national holidays included. "
            f"Moving holidays (Holi, Eid, Diwali etc.) are MISSING. Manual update required."
        )
        return path
    except Exception as e:
        log.critical("[Tier 3] FAILED (should never happen): %s", e)
        sys.exit(1)


def run_daily_check() -> None:
    """
    Called by fetch_nifty.py every day.
    Ensures current year file exists.
    From October 1st, also ensures next year file exists (look-ahead).
    """
    today = date.today()
    current_year = today.year

    ensure_holiday_calendar_exists(current_year)

    # Look-ahead: prepare next year's file starting October 1
    if today.month >= 10:
        log.info("Q4 look-ahead: checking holiday file for %d", current_year + 1)
        ensure_holiday_calendar_exists(current_year + 1)


# ---------------------------------------------------------------------------
# Convenience: load holidays for a given year into a Python set of date strings
# ---------------------------------------------------------------------------

def load_trading_holidays(year: int) -> set:
    """
    Returns a set of 'YYYY-MM-DD' strings representing NSE trading holidays
    for the given year. Used by fetch_nifty.py and build_chart_data.py.
    """
    ensure_holiday_calendar_exists(year)
    path = holiday_file_path(year)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {h["date"] for h in data.get("trading_holidays", [])}


def load_holiday_names(year: int) -> dict:
    """
    Returns a dict of {'YYYY-MM-DD': 'Holiday Name'} for the given year.
    Used by build_chart_data.py to populate holiday_name in day entries.
    """
    ensure_holiday_calendar_exists(year)
    path = holiday_file_path(year)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {h["date"]: h["name"] for h in data.get("trading_holidays", [])}


if __name__ == "__main__":
    run_daily_check()
