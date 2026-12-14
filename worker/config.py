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


def _bool(name: str, default: bool) -> bool:
    """A boolean setting: true/false, yes/no, 1/0."""
    raw = setting(name).lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    sys.exit(f"{name} must be true or false, got {raw!r}")


def _path(name: str, default: str) -> str:
    """A filesystem path, resolved relative to the worker directory."""
    raw = setting(name, default)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = APP_DIR / path
    return str(path)


def _ports(name: str, default: str) -> list[int]:
    """A comma-separated port list, validated and deduped in input order."""
    raw = setting(name, default)
    ports: list[int] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            port = int(item)
        except ValueError:
            sys.exit(f"{name} must be a comma-separated list of ports, got {raw!r}")
        if not 1 <= port <= 65535:
            sys.exit(f"{name} port out of range: {port}")
        if port not in ports:
            ports.append(port)
    if not ports:
        sys.exit(f"{name} must name at least one port")
    return ports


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
        # ProjectDiscovery httpx. The binary name is deliberately configurable:
        # Python's httpx package installs its own `httpx` command, so a bare
        # name can resolve to the wrong tool. Set HTTPX_BIN to the full path.
        self.httpx_bin = setting("HTTPX_BIN", "httpx")
        # Global kill switch: when false, HTTP jobs fail with a clear message
        # instead of probing anything.
        self.httpx_enabled = _bool("HTTPX_ENABLED", True)
        # Grab leaf-certificate data (-tls-grab) during HTTP probes. Free
        # (rides the existing handshake) but still gated per program in the
        # API; this is the worker-side kill-switch half of that gate.
        self.httpx_tls_grab = _bool("HTTPX_TLS_GRAB", True)
        # Minimum ProjectDiscovery httpx version. Flags and JSON field names
        # shift between releases, so a too-old binary is refused loudly.
        self.httpx_min_version = setting("HTTPX_MIN_VERSION", "1.6.0")
        self.httpx_ports = _ports("HTTPX_PORTS", "80,443")
        self.httpx_threads = _int("HTTPX_THREADS", 50)
        self.httpx_rate_limit = _int("HTTPX_RATE_LIMIT", 150)
        # Per-request timeout in seconds (httpx's -timeout flag).
        self.httpx_timeout = _int("HTTPX_TIMEOUT_SECONDS", 10)
        # Hard ceiling for one HTTP stage run, including slow hosts.
        self.httpx_max_runtime = _float("HTTPX_MAX_RUNTIME_SECONDS", 1800.0)
        # A generous cap for the largest known domain (about 3,200 hosts).
        self.httpx_max_hosts = _int("HTTPX_MAX_HOSTS", 5000)
        # Only same-host redirects are followed, so the run never leaves scope.
        self.httpx_max_redirects = _int("HTTPX_MAX_REDIRECTS", 5)
        # Read at most this much of a body; hashing and tech detection use it.
        self.httpx_response_read_bytes = _int(
            "HTTPX_RESPONSE_READ_BYTES", 65536
        )
        # Ports stage (naabu). Two gates: this global kill-switch (default
        # off) and the per-program ports_authorized flag in the API. Ports
        # jobs are blocked with a clear message while this is false.
        self.ports_enabled = _bool("PORTS_ENABLED", False)
        self.naabu_bin = setting("NAABU_BIN", "naabu")
        # "c" = connect scan (default, no raw-socket privileges needed);
        # "s" = SYN scan, only where the worker host is privileged for it.
        self.naabu_scan_type = setting("NAABU_SCAN_TYPE", "c").lower()
        self.naabu_rate_limit = _int("NAABU_RATE", 200)
        self.naabu_threads = _int("NAABU_THREADS", 25)
        self.naabu_timeout_ms = _int("NAABU_TIMEOUT_MS", 1000)
        self.naabu_retries = _int("NAABU_RETRIES", 1)
        # Hard ceiling for one ports run, including slow targets.
        self.naabu_max_runtime = _float("NAABU_MAX_RUNTIME_SECONDS", 1800.0)
        self.naabu_max_ips = _int("NAABU_MAX_IPS", 5000)
        # How often to renew a claimed job's lease while it runs. The API
        # hands back its own interval on the claim (a third of its lease);
        # the worker uses whichever is more frequent, so this stays a cap.
        # JOB_HEARTBEAT_SECONDS is accepted as an alias (the shorter name
        # used in deployment docs); the INTERVAL name wins when both are set.
        heartbeat_name = (
            "JOB_HEARTBEAT_INTERVAL_SECONDS"
            if setting("JOB_HEARTBEAT_INTERVAL_SECONDS")
            else "JOB_HEARTBEAT_SECONDS"
        )
        self.job_heartbeat_interval = _float(heartbeat_name, 30.0)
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
        if self.job_heartbeat_interval <= 0:
            sys.exit(
                "JOB_HEARTBEAT_INTERVAL_SECONDS/JOB_HEARTBEAT_SECONDS "
                "must be greater than 0"
            )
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
        if self.httpx_threads < 1:
            sys.exit("HTTPX_THREADS must be at least 1")
        if self.httpx_rate_limit < 1:
            sys.exit("HTTPX_RATE_LIMIT must be at least 1")
        if self.httpx_timeout < 1:
            sys.exit("HTTPX_TIMEOUT_SECONDS must be at least 1")
        if self.httpx_max_runtime <= 0:
            sys.exit("HTTPX_MAX_RUNTIME_SECONDS must be greater than 0")
        if self.httpx_max_hosts < 1:
            sys.exit("HTTPX_MAX_HOSTS must be at least 1")
        if self.httpx_max_redirects < 0:
            sys.exit("HTTPX_MAX_REDIRECTS must be 0 or more")
        if self.httpx_response_read_bytes < 1:
            sys.exit("HTTPX_RESPONSE_READ_BYTES must be at least 1")
        if not self.httpx_min_version.strip():
            sys.exit("HTTPX_MIN_VERSION must name a version")
        if self.naabu_scan_type not in ("c", "connect", "s", "syn"):
            sys.exit("NAABU_SCAN_TYPE must be 'c' (connect) or 's' (SYN)")
        if self.naabu_rate_limit < 1:
            sys.exit("NAABU_RATE must be at least 1")
        if self.naabu_threads < 1:
            sys.exit("NAABU_THREADS must be at least 1")
        if self.naabu_timeout_ms < 1:
            sys.exit("NAABU_TIMEOUT_MS must be at least 1")
        if self.naabu_retries < 0:
            sys.exit("NAABU_RETRIES must be 0 or more")
        if self.naabu_max_runtime <= 0:
            sys.exit("NAABU_MAX_RUNTIME_SECONDS must be greater than 0")
        if self.naabu_max_ips < 1:
            sys.exit("NAABU_MAX_IPS must be at least 1")
        if not Path(self.dnsx_resolvers).is_file():
            sys.exit(
                f"DNSX_RESOLVERS_FILE not found: {self.dnsx_resolvers}"
            )
