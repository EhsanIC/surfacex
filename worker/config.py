"""Worker settings: environment first, then worker/.env (CRLF-safe)."""

import os
import sys
from pathlib import Path
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent


def setting(name: str, default: str = "") -> str:
    """Named setting from the environment, falling back to worker/.env."""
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
    return default


def _int(name: str, default: int) -> int:
    raw = setting(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        sys.exit(f"{name} must be an integer, got {raw!r}")


def _float(name: str, default: float) -> float:
    raw = setting(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number, got {raw!r}")


def _path(name: str, default: str) -> str:
    """A filesystem path, resolved relative to the worker directory."""
    raw = setting(name, default)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = APP_DIR / path
    return str(path)


class Settings:
    """Validated settings read once at startup."""

    def __init__(self) -> None:
        self.api_url = setting("API_URL").rstrip("/")
        self.worker_token = setting("WORKER_TOKEN")
        self.enabled_sources = [
            name.strip().lower()
            for name in setting("ENABLED_SOURCES", "crtsh").split(",")
            if name.strip()
        ]
        self.poll_interval = _float("POLL_INTERVAL_SECONDS", 5.0)
        self.source_delay = _float("SOURCE_DELAY_SECONDS", 2.0)
        self.source_timeout = _float("SOURCE_TIMEOUT_SECONDS", 60.0)
        self.source_retry_attempts = _int("SOURCE_RETRY_ATTEMPTS", 1)
        self.source_max_bytes = _int("SOURCE_MAX_BYTES", 10 * 1024 * 1024)
        self.wayback_max_bytes = _int(
            "WAYBACK_MAX_BYTES", 20 * 1024 * 1024
        )
        self.crtsh_base_url = setting("CRTSH_BASE_URL", "https://crt.sh").rstrip("/")
        self.crtsh_max_bytes = _int(
            "CRTSH_MAX_BYTES", 20 * 1024 * 1024
        )
        self.chaos_api_key = setting("CHAOS_API_KEY")
        self.virustotal_api_key = setting("VIRUSTOTAL_API_KEY")
        self.virustotal_limit = _int("VIRUSTOTAL_LIMIT", 40)
        self.subfinder_bin = setting("SUBFINDER_BIN", "subfinder")
        self.subfinder_timeout = _float("SUBFINDER_TIMEOUT_SECONDS", 90.0)
        self.dnsx_bin = setting("DNSX_BIN", "dnsx")
        self.dnsx_threads = _int("DNSX_THREADS", 100)
        self.dnsx_rate_limit = _int("DNSX_RATE_LIMIT", 200)
        self.dnsx_retry = _int("DNSX_RETRY", 2)
        # DNSX_RESOLVERS_FILE is the documented name; DNSX_RESOLVERS is the
        # older alias, kept so existing worker/.env files keep working.
        resolvers_name = (
            "DNSX_RESOLVERS_FILE"
            if setting("DNSX_RESOLVERS_FILE")
            else "DNSX_RESOLVERS"
        )
        self.dnsx_resolvers = _path(resolvers_name, "resolvers.txt")
        self.dnsx_timeout = _float("DNSX_TIMEOUT_SECONDS", 120.0)
        self.api_timeout = _float("API_TIMEOUT_SECONDS", 30.0)
        self.retry_attempts = _int("RETRY_ATTEMPTS", 3)
        self.retry_max_seconds = _float("RETRY_MAX_SECONDS", 30.0)
        self.error_backoff_seconds = _float("ERROR_BACKOFF_SECONDS", 5.0)
        self.log_level = setting("LOG_LEVEL", "INFO").upper()
        self._validate()

    def _validate(self) -> None:
        if not self.api_url:
            sys.exit("API_URL is required (environment or worker/.env)")
        if not self.worker_token:
            sys.exit("WORKER_TOKEN is required (environment or worker/.env)")

        parsed = urlparse(self.api_url)
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and parsed.hostname not in local_hosts:
            sys.exit("API_URL must use https:// unless it points at localhost")

        if not self.enabled_sources:
            sys.exit("ENABLED_SOURCES must name at least one source")
        if self.retry_attempts < 1:
            sys.exit("RETRY_ATTEMPTS must be at least 1")
        if self.source_retry_attempts < 0:
            sys.exit("SOURCE_RETRY_ATTEMPTS must be 0 or more")
        if self.source_max_bytes <= 0:
            sys.exit("SOURCE_MAX_BYTES must be greater than 0")
        if self.wayback_max_bytes <= 0:
            sys.exit("WAYBACK_MAX_BYTES must be greater than 0")
        if self.crtsh_max_bytes <= 0:
            sys.exit("CRTSH_MAX_BYTES must be greater than 0")
        if self.virustotal_limit < 1:
            sys.exit("VIRUSTOTAL_LIMIT must be at least 1")
        if self.subfinder_timeout <= 0:
            sys.exit("SUBFINDER_TIMEOUT_SECONDS must be greater than 0")
        if self.dnsx_threads < 1:
            sys.exit("DNSX_THREADS must be at least 1")
        if self.dnsx_rate_limit < 1:
            sys.exit("DNSX_RATE_LIMIT must be at least 1")
        if self.dnsx_retry < 0:
            sys.exit("DNSX_RETRY must be 0 or more")
        if self.dnsx_timeout <= 0:
            sys.exit("DNSX_TIMEOUT_SECONDS must be greater than 0")
        if not Path(self.dnsx_resolvers).is_file():
            sys.exit(
                f"DNSX_RESOLVERS_FILE not found: {self.dnsx_resolvers}"
            )
