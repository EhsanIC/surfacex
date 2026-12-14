"""Shared settings loader: environment first, then api/.env (CRLF-safe)."""

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent


def setting(name: str, required: bool = False) -> str:
    """Named setting from the environment, falling back to api/.env (CRLF-safe)."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    env_file = APP_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip().rstrip("\r")
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    if required:
        sys.exit(f"{name} not found (set it in the environment or in .env)")
    return ""


def int_setting(name: str, default: int) -> int:
    """An integer setting with a default; exits on a non-numeric value."""
    raw = setting(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        sys.exit(f"{name} must be an integer, got {raw!r}")


def database_url() -> str:
    """DATABASE_URL setting."""
    return setting("DATABASE_URL", required=True)


# A host that resolved months ago should not be probed forever. The worker
# builds its target list from API data, so this window lives here.
HTTP_DNS_RECENCY_DAYS = int_setting("HTTP_DNS_RECENCY_DAYS", 30)

# Change events older than this are deleted opportunistically by the changes
# read endpoints (there is no scheduler in the API process).
CHANGE_EVENT_RETENTION_DAYS = int_setting("CHANGE_EVENT_RETENTION_DAYS", 90)

# An IP scanned for ports within this many days (at the program's current
# profile) is not scanned again until the window passes.
PORTS_RECENCY_DAYS = int_setting("PORTS_RECENCY_DAYS", 14)

# Hard cap on rows in one CSV export; larger result sets must narrow filters.
EXPORT_MAX_ROWS = int_setting("EXPORT_MAX_ROWS", 50000)

# Hard cap on any single request body, in bytes. Worker result payloads for
# the largest known domains fit comfortably under the default; the cap exists
# so one huge/garbage payload cannot exhaust API memory.
MAX_REQUEST_BODY_BYTES = int_setting("MAX_REQUEST_BODY_BYTES", 32 * 1024 * 1024)
if MAX_REQUEST_BODY_BYTES <= 0:
    sys.exit("MAX_REQUEST_BODY_BYTES must be greater than 0")
