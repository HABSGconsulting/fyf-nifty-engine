"""
kv_writer.py

Reads data/chart-data.json and writes it to Cloudflare KV via the REST API.

Required environment variables (set as GitHub Actions secrets):
  CF_ACCOUNT_ID      Cloudflare account ID
  CF_KV_NAMESPACE_ID KV namespace ID for the nifty-chart binding
  CF_API_TOKEN       Cloudflare API token with KV:Edit permission

Optional:
  KV_KEY             Key name inside the namespace (default: "chart-data")
  ALERT_WEBHOOK_URL  Slack/Telegram webhook for failure alerts

Flow:
  1. Load chart-data.json from disk
  2. Validate size (warn if > 5 MB, abort if > 24 MB)
  3. PUT to KV with up to 3 retries (exponential backoff)
  4. Verify write with a GET and checksum comparison
  5. Print final status line for GitHub Actions log

See: docs/08-kv-architecture.md
"""

import os
import sys
import json
import time
import hashlib
import logging

import requests

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PIPELINE_DIR  = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT     = os.path.dirname(PIPELINE_DIR)
CHART_DATA_PATH = os.path.join(REPO_ROOT, "data", "chart-data.json")

CF_ACCOUNT_ID      = os.environ.get("CF_ACCOUNT_ID", "")
CF_KV_NAMESPACE_ID = os.environ.get("CF_KV_NAMESPACE_ID", "")
CF_API_TOKEN       = os.environ.get("CF_API_TOKEN", "")
KV_KEY             = os.environ.get("KV_KEY", "chart-data")
ALERT_WEBHOOK_URL  = os.environ.get("ALERT_WEBHOOK_URL", "")

KV_BASE_URL = (
    f"https://api.cloudflare.com/client/v4/accounts"
    f"/{CF_ACCOUNT_ID}/storage/kv/namespaces/{CF_KV_NAMESPACE_ID}"
)

MAX_RETRIES       = 3
RETRY_BACKOFF_SEC = [2, 5, 10]   # seconds between retries
WARN_SIZE_MB      = 5
ABORT_SIZE_MB     = 24           # CF KV hard limit is 25 MB per value

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
log = logging.getLogger("kv_writer")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _auth_headers() -> dict:
    return {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type":  "application/json",
    }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _send_alert(message: str) -> None:
    log.error("[ALERT] %s", message)
    if ALERT_WEBHOOK_URL:
        try:
            requests.post(
                ALERT_WEBHOOK_URL,
                json={"text": f"\u26a0\ufe0f *fyf-nifty-engine kv_writer*: {message}"},
                timeout=5,
            )
        except Exception as e:
            log.warning("Webhook delivery failed: %s", e)

# ---------------------------------------------------------------------------
# Step 1: Load
# ---------------------------------------------------------------------------

def load_payload() -> bytes:
    """
    Reads chart-data.json from disk.
    Returns raw UTF-8 bytes (already minified by build_chart_data.py).
    """
    if not os.path.exists(CHART_DATA_PATH):
        raise FileNotFoundError(f"chart-data.json not found at {CHART_DATA_PATH}")

    with open(CHART_DATA_PATH, "rb") as f:
        data = f.read()

    log.info("Loaded chart-data.json: %d bytes (%.2f MB)", len(data), len(data) / 1_048_576)
    return data

# ---------------------------------------------------------------------------
# Step 2: Size validation
# ---------------------------------------------------------------------------

def validate_size(data: bytes) -> None:
    size_mb = len(data) / 1_048_576
    if size_mb > ABORT_SIZE_MB:
        raise ValueError(
            f"Payload too large: {size_mb:.2f} MB exceeds Cloudflare KV limit of 25 MB. "
            f"Reduce CHART_WINDOW_DAYS in build_chart_data.py."
        )
    if size_mb > WARN_SIZE_MB:
        log.warning("Payload is %.2f MB — consider reducing CHART_WINDOW_DAYS if this keeps growing.", size_mb)
    else:
        log.info("Size check passed: %.2f MB", size_mb)

# ---------------------------------------------------------------------------
# Step 3: PUT to KV with retries
# ---------------------------------------------------------------------------

def put_to_kv(data: bytes) -> None:
    """
    Writes the payload to Cloudflare KV.
    Retries up to MAX_RETRIES times with exponential backoff.
    Uses the bulk values endpoint (multipart) which handles large payloads
    more reliably than the single-key endpoint for values > 1 MB.
    """
    url = f"{KV_BASE_URL}/values/{KV_KEY}"
    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        # Content-Type is set automatically by requests when using `data=`
    }

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            log.info("[PUT] Attempt %d/%d → key: %s", attempt, MAX_RETRIES, KV_KEY)
            resp = requests.put(
                url,
                headers=headers,
                data=data,                      # raw bytes, not json=
                timeout=30,
            )

            if resp.status_code == 200:
                result = resp.json()
                if result.get("success"):
                    log.info("[PUT] SUCCESS on attempt %d", attempt)
                    return
                else:
                    errors = result.get("errors", [])
                    raise ValueError(f"KV API returned success=false: {errors}")
            else:
                raise requests.HTTPError(
                    f"HTTP {resp.status_code}: {resp.text[:200]}"
                )

        except Exception as e:
            last_error = e
            log.warning("[PUT] Attempt %d failed: %s", attempt, e)
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_SEC[attempt - 1]
                log.info("Retrying in %ds...", wait)
                time.sleep(wait)

    raise RuntimeError(
        f"KV PUT failed after {MAX_RETRIES} attempts. Last error: {last_error}"
    )

# ---------------------------------------------------------------------------
# Step 4: Verify write
# ---------------------------------------------------------------------------

def verify_write(expected_checksum: str) -> None:
    """
    Reads the key back from KV and compares SHA-256 checksums.

    A mismatch means users may be served stale or corrupt data.
    This is treated as a FATAL condition — _send_alert() is called and
    the pipeline exits with a non-zero status so GitHub Actions marks the
    run as failed and the operator is notified.

    Fix for B-02 (2026-07-01 audit): previously this was non-fatal (logged
    a WARNING and continued). A checksum mismatch is not a recoverable
    edge-cache race — it means the write was not acknowledged correctly.
    """
    url = f"{KV_BASE_URL}/values/{KV_KEY}"
    log.info("[VERIFY] Reading back key: %s", KV_KEY)

    try:
        resp = requests.get(url, headers=_auth_headers(), timeout=15)
        resp.raise_for_status()
        actual_checksum = _sha256(resp.content)

        if actual_checksum == expected_checksum:
            log.info("[VERIFY] Checksum match ✔  (%s)", actual_checksum[:16])
        else:
            msg = (
                f"KV checksum MISMATCH after write — "
                f"written: {expected_checksum[:16]}... | "
                f"read-back: {actual_checksum[:16]}... | "
                f"key: {KV_KEY}. "
                f"Users may be seeing stale data. Manual KV inspection required."
            )
            _send_alert(msg)
            raise RuntimeError(msg)

    except RuntimeError:
        raise  # re-raise so write() catches it and exits non-zero
    except Exception as e:
        # Network failure on the read-back — treat as non-fatal since
        # the PUT itself succeeded. Log a warning but do not alert.
        log.warning("[VERIFY] Read-back network error (non-fatal): %s", e)

# ---------------------------------------------------------------------------
# Preflight: validate environment
# ---------------------------------------------------------------------------

def preflight_check() -> None:
    missing = []
    for var in ("CF_ACCOUNT_ID", "CF_KV_NAMESPACE_ID", "CF_API_TOKEN"):
        if not os.environ.get(var):
            missing.append(var)
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            f"Set these as GitHub Actions secrets."
        )
    log.info("Preflight OK — account: %s...  namespace: %s...",
             CF_ACCOUNT_ID[:6], CF_KV_NAMESPACE_ID[:6])

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def write() -> None:
    """
    Orchestrates the full write pipeline.
    Called by daily-engine.yml after build_chart_data.py completes.
    """
    log.info("=" * 60)
    log.info("kv_writer.py starting")
    log.info("=" * 60)

    try:
        preflight_check()
        data = load_payload()
        validate_size(data)

        checksum = _sha256(data)
        log.info("Payload SHA-256: %s", checksum)

        put_to_kv(data)
        verify_write(checksum)

        log.info("=" * 60)
        log.info("KV WRITE COMPLETE ✔  key=%s  size=%.2f MB", KV_KEY, len(data) / 1_048_576)
        log.info("=" * 60)

    except Exception as e:
        _send_alert(str(e))
        log.critical("kv_writer FAILED: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    write()
