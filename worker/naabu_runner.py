"""ProjectDiscovery naabu subprocess runner and JSONL parser.

The parser is pure: give it naabu's stdout and get one hit per open port.
The runner validates every IP before the subprocess starts, writes the list
to a temporary file (never a shell command), and enforces a hard runtime
ceiling so one slow scan cannot stall the worker forever.

Connect scans (``-s c``) are the default: SYN scans need raw-socket
privileges that an unprivileged worker host or container usually lacks.
``-exclude-cdn`` makes naabu itself only probe 80/443 on CDN/WAF IPs; the
API re-checks that rule authoritatively when it stores results.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_BINARY = "naabu"
DEFAULT_PROFILE = "top100"
DEFAULT_SCAN_TYPE = "c"
DEFAULT_RATE_LIMIT = 200
DEFAULT_THREADS = 25
DEFAULT_TIMEOUT_MS = 1000
DEFAULT_RETRIES = 1
DEFAULT_MAX_RUNTIME_SECONDS = 1800.0
DEFAULT_MAX_IPS = 5000

# Program port profiles mapped to naabu's most-common-ports sets. "full" is
# an explicit per-program choice and is the only profile that scans all ports.
PROFILES = {
    "top100": "100",
    "top1000": "1000",
    "full": "full",
}

_VERSION_RE = re.compile(r"naabu|current version", re.IGNORECASE)

# Keys naabu may use for CDN attribution; presence of a truthy value means
# the IP sits behind a CDN/WAF according to naabu's own detection.
_CDN_KEYS = ("cdn", "cdn-name", "cdn_name", "cdn-type", "cdn_type")


class NaabuError(Exception):
    """naabu could not run, or returned output we cannot trust."""


@dataclass
class PortHit:
    ip: str
    port: int
    protocol: str = "tcp"
    is_cdn: bool = False


@dataclass
class NaabuRun:
    ips: list[str]
    hits: list[PortHit] = field(default_factory=list)
    cdn_ips: set[str] = field(default_factory=set)
    invalid_ips: int = 0
    truncated_ips: int = 0
    malformed_lines: int = 0
    completed: bool = True


def _canonical_ip(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _is_cdn(data: dict) -> bool:
    for key in _CDN_KEYS:
        value = data.get(key)
        if value in (None, False, "", 0):
            continue
        if isinstance(value, str) and value.strip().lower() in ("", "false", "no"):
            continue
        return True
    return False


def parse_naabu_output(stdout: str) -> tuple[list[PortHit], set[str], int]:
    """Parse naabu JSONL into (hits, cdn_ips, malformed_count).

    Malformed lines are skipped, not fatal: one bad line should not throw
    away a whole scan that found real ports.
    """
    hits: dict[tuple[str, int, str], PortHit] = {}
    cdn_ips: set[str] = set()
    malformed = 0

    for raw_line in (stdout or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            malformed += 1
            continue
        if not isinstance(data, dict):
            malformed += 1
            continue

        ip = _canonical_ip(data.get("ip"))
        port = data.get("port")
        protocol = str(data.get("protocol") or "tcp").strip().lower()
        if (
            ip is None
            or isinstance(port, bool)
            or not isinstance(port, int)
            or not 1 <= port <= 65535
            or protocol not in ("tcp", "udp")
        ):
            malformed += 1
            continue

        cdn = _is_cdn(data)
        if cdn:
            cdn_ips.add(ip)
        key = (ip, port, protocol)
        existing = hits.get(key)
        if existing is None:
            hits[key] = PortHit(ip=ip, port=port, protocol=protocol, is_cdn=cdn)
        elif cdn:
            existing.is_cdn = True

    return list(hits.values()), cdn_ips, malformed


def _clean_ips(values) -> tuple[list[str], int]:
    """Canonical, deduped IPs in input order, plus the invalid count."""
    cleaned: list[str] = []
    seen: set[str] = set()
    invalid = 0
    for value in values or []:
        ip = _canonical_ip(value)
        if ip is None:
            invalid += 1
            continue
        if ip not in seen:
            seen.add(ip)
            cleaned.append(ip)
    return cleaned, invalid


def _scan_type_flag(value: str) -> str:
    """naabu accepts c/connect and s/syn spellings; normalize to c/s."""
    normalized = (value or "").strip().lower()
    if normalized in ("s", "syn"):
        return "s"
    return "c"


def build_args(
    *,
    binary: str,
    profile: str,
    scan_type: str,
    rate_limit: int,
    threads: int,
    timeout_ms: int,
    retries: int,
    list_path: str,
) -> list[str]:
    """The exact naabu argument list. No shell, no string concatenation."""
    return [
        binary,
        "-list",
        list_path,
        "-top-ports",
        PROFILES.get(profile, PROFILES[DEFAULT_PROFILE]),
        "-s",
        _scan_type_flag(scan_type),
        "-c",
        str(threads),
        "-rate",
        str(rate_limit),
        "-timeout",
        f"{timeout_ms}ms",
        "-retries",
        str(retries),
        # Display CDN attribution and let naabu itself limit CDN IPs to
        # 80/443 instead of spending a full profile on a shared edge.
        "-cdn",
        "-exclude-cdn",
        "-json",
        "-silent",
        "-nc",
        "-duc",
    ]


class NaabuRunner:
    """Run naabu over a list of IPs with fixed, validated settings."""

    def __init__(
        self,
        *,
        binary: str = DEFAULT_BINARY,
        profile: str = DEFAULT_PROFILE,
        scan_type: str = DEFAULT_SCAN_TYPE,
        rate_limit: int = DEFAULT_RATE_LIMIT,
        threads: int = DEFAULT_THREADS,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        retries: int = DEFAULT_RETRIES,
        max_runtime: float = DEFAULT_MAX_RUNTIME_SECONDS,
        max_ips: int = DEFAULT_MAX_IPS,
        runner=subprocess.run,
    ) -> None:
        self.binary = binary
        self.profile = profile if profile in PROFILES else DEFAULT_PROFILE
        self.scan_type = scan_type
        self.rate_limit = rate_limit
        self.threads = threads
        self.timeout_ms = timeout_ms
        self.retries = retries
        self.max_runtime = max_runtime
        self.max_ips = max_ips
        self._runner = runner

    def verify(self) -> str:
        """Run ``naabu -version``; raise NaabuError if this is not naabu."""
        try:
            proc = self._runner(
                [self.binary, "-version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except FileNotFoundError as exc:
            raise NaabuError(
                f"naabu is not installed or not on PATH: {self.binary}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise NaabuError("naabu -version timed out") from exc

        output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
        if proc.returncode != 0 or not _VERSION_RE.search(output):
            detail = output.strip().splitlines()[-1] if output.strip() else ""
            raise NaabuError(
                f"cannot verify naabu binary {self.binary!r}"
                + (f": {detail[:200]}" if detail else "")
            )
        return output.strip().splitlines()[-1].strip()

    def scan(self, ips) -> NaabuRun:
        """Scan the given IPs once each; truncated past ``max_ips``."""
        cleaned, invalid = _clean_ips(ips)
        truncated = max(0, len(cleaned) - self.max_ips)
        cleaned = cleaned[: self.max_ips]
        run = NaabuRun(ips=cleaned, invalid_ips=invalid, truncated_ips=truncated)
        if not cleaned:
            return run

        with tempfile.TemporaryDirectory(prefix="surfacex-naabu-") as tmp:
            list_path = str(Path(tmp) / "ips.txt")
            Path(list_path).write_text(
                "\n".join(cleaned) + "\n", encoding="utf-8"
            )
            args = build_args(
                binary=self.binary,
                profile=self.profile,
                scan_type=self.scan_type,
                rate_limit=self.rate_limit,
                threads=self.threads,
                timeout_ms=self.timeout_ms,
                retries=self.retries,
                list_path=list_path,
            )
            try:
                proc = self._runner(
                    args,
                    capture_output=True,
                    text=True,
                    timeout=self.max_runtime,
                )
            except FileNotFoundError as exc:
                raise NaabuError(
                    f"naabu is not installed or not on PATH: {self.binary}"
                ) from exc
            except subprocess.TimeoutExpired as exc:
                # Partial evidence from a killed run is still parsed, but
                # marked incomplete: the API must not count unchecked IPs
                # as checked or emit change events for a cut-short run.
                stdout = exc.stdout if isinstance(exc.stdout, str) else ""
                hits, cdn_ips, malformed = parse_naabu_output(stdout)
                run.hits = hits
                run.cdn_ips = cdn_ips
                run.malformed_lines = malformed
                run.completed = False
                return run

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()[-200:]
            detail = f": {stderr}" if stderr else ""
            raise NaabuError(f"naabu exited {proc.returncode}{detail}")

        stdout = proc.stdout or ""
        hits, cdn_ips, malformed = parse_naabu_output(stdout)
        if malformed and not hits and stdout.strip():
            raise NaabuError("naabu returned output that could not be parsed")

        run.hits = hits
        run.cdn_ips = cdn_ips
        run.malformed_lines = malformed
        return run


__all__ = [
    "DEFAULT_BINARY",
    "DEFAULT_PROFILE",
    "PROFILES",
    "NaabuError",
    "NaabuRun",
    "NaabuRunner",
    "PortHit",
    "build_args",
    "parse_naabu_output",
]
