"""dnsx subprocess runner and JSONL parser.

The parser is pure: give it dnsx's stdout and get one record per hostname. The
runner validates every hostname before the subprocess starts and sends hosts on
stdin, never as part of a shell command. Tests inject a fake ``runner``.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from cleaning import in_domain, normalize_hostname

logger = logging.getLogger(__name__)

DEFAULT_BINARY = "dnsx"
DEFAULT_THREADS = 100
DEFAULT_RATE_LIMIT = 200
DEFAULT_RETRY = 2
DEFAULT_TIMEOUT_SECONDS = 120.0


class DnsxError(Exception):
    """dnsx could not run, or returned output we cannot trust."""


# Per-host DNS outcome sent to the API. Only "nxdomain" is positive proof a
# name no longer exists; "error" means the lookup was inconclusive (timeout,
# SERVFAIL, wildcard-filtered, or a dnsx build that drops NXDOMAIN JSON lines)
# and the API must keep the previously stored state.
DNS_STATUS_RESOLVED = "resolved"
DNS_STATUS_NXDOMAIN = "nxdomain"
DNS_STATUS_ERROR = "error"


@dataclass
class DnsRecord:
    hostname: str
    ips: list[str] = field(default_factory=list)
    cname: str | None = None
    resolved: bool = False
    dns_status: str = DNS_STATUS_ERROR


@dataclass
class DnsxRun:
    hostnames: list[str]
    records: dict[str, DnsRecord]
    invalid_hostnames: int = 0
    out_of_domain: int = 0
    malformed_lines: int = 0


def _clean_ips(value: object) -> list[str]:
    """Valid, canonical, deduped IPs from an A or AAAA JSON array."""
    if isinstance(value, str):
        values: list[object] = [value]
    elif isinstance(value, list):
        values = value
    else:
        return []

    ips: list[str] = []
    for item in values:
        if not isinstance(item, str):
            continue
        try:
            ip = str(ipaddress.ip_address(item.strip()))
        except ValueError:
            continue
        if ip not in ips:
            ips.append(ip)
    return ips


def _first_cname(value: object) -> str | None:
    """The first legal hostname in dnsx's cname array."""
    if isinstance(value, str):
        values: list[object] = [value]
    elif isinstance(value, list):
        values = value
    else:
        return None

    for item in values:
        if not isinstance(item, str):
            continue
        host = normalize_hostname(item)
        if host is not None:
            return host
    return None


def _dns_status(value: object) -> str:
    """Map a dnsx ``status_code`` value to a SurfaceX dns_status.

    dnsx JSON carries ``status_code`` (e.g. ``NOERROR``/``NXDOMAIN``). Older
    builds may omit it; a line with no code and no NXDOMAIN evidence keeps the
    historical meaning (dnsx answered, so the host counts as resolved). Any
    other explicit code (SERVFAIL, REFUSED, ...) is inconclusive, not proof
    of absence.
    """
    code = value.strip().upper() if isinstance(value, str) else ""
    if code == "NXDOMAIN":
        return DNS_STATUS_NXDOMAIN
    if code in ("", "NOERROR"):
        return DNS_STATUS_RESOLVED
    return DNS_STATUS_ERROR


def parse_dnsx_output(stdout: str) -> tuple[dict[str, DnsRecord], int]:
    """Parse dnsx JSONL into records keyed by normalized hostname.

    Returns ``(records, malformed_count)``. A malformed line is skipped, not
    fatal: one bad line should not throw away a whole scan. Any line that names
    a valid hostname means dnsx answered for it, so the host counts as resolved
    even when the line carries no A, AAAA, or CNAME value — unless the line's
    ``status_code`` says NXDOMAIN (or another error), which ``-rcode`` in
    ``build_args`` makes dnsx emit as a JSON line.

    Note: dnsx builds before the JSON ``-rcode`` fix (dnsx PR #1091) drop
    NXDOMAIN hosts from JSON output entirely. Those hosts are simply absent
    here and the DNS stage reports them as ``error``, never as NXDOMAIN.
    """
    records: dict[str, DnsRecord] = {}
    malformed = 0

    for raw_line in stdout.splitlines():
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

        hostname = normalize_hostname(data.get("host"))
        if hostname is None:
            malformed += 1
            continue

        ips = _clean_ips(data.get("a")) + _clean_ips(data.get("aaaa"))
        cname = _first_cname(data.get("cname"))

        record = records.get(hostname)
        if record is None:
            record = DnsRecord(hostname=hostname)
            records[hostname] = record
        for ip in ips:
            if ip not in record.ips:
                record.ips.append(ip)
        if cname is not None and record.cname is None:
            record.cname = cname
        # Merge duplicate lines conservatively: a resolved answer wins over
        # anything, NXDOMAIN wins over a bare error, and an error line never
        # downgrades a host already known resolved or NXDOMAIN in this run.
        status = _dns_status(data.get("status_code"))
        if status == DNS_STATUS_RESOLVED:
            record.dns_status = DNS_STATUS_RESOLVED
            record.resolved = True
        elif status == DNS_STATUS_NXDOMAIN and record.dns_status != DNS_STATUS_RESOLVED:
            record.dns_status = DNS_STATUS_NXDOMAIN
            record.resolved = False

    return records, malformed


def _clean_hostnames(
    hostnames: list[str], domain: str
) -> tuple[list[str], int, int]:
    """Validate, scope-check, dedupe, and sort hostnames before dnsx runs."""
    cleaned: list[str] = []
    seen: set[str] = set()
    invalid = 0
    out_of_domain = 0

    for raw in hostnames:
        hostname = normalize_hostname(raw)
        if hostname is None:
            # normalize_hostname rejects option-like names (a leading "-"),
            # empty labels, and anything that is not a DNS hostname.
            invalid += 1
            continue
        if not in_domain(hostname, domain):
            out_of_domain += 1
            continue
        if hostname in seen:
            continue
        seen.add(hostname)
        cleaned.append(hostname)

    cleaned.sort()
    return cleaned, invalid, out_of_domain


def build_args(
    *,
    binary: str,
    resolvers: Path,
    threads: int,
    rate_limit: int,
    retry: int = DEFAULT_RETRY,
) -> list[str]:
    """The exact dnsx argument list. No shell, no string concatenation."""
    return [
        binary,
        "-l",
        "-",
        "-a",
        "-aaaa",
        "-cname",
        "-resp",
        # Emit NXDOMAIN hosts as JSON lines too (status_code field), so the
        # API can tell "name is gone" from "lookup inconclusive". Without
        # this, NXDOMAIN hosts are absent from the output like timeouts.
        # Builds without the JSON -rcode fix drop them anyway; the stage
        # maps absent hosts to dns_status="error", which is fail-safe.
        "-rcode",
        "noerror,nxdomain",
        "-json",
        "-silent",
        "-auto-wildcard",
        "-r",
        str(resolvers),
        "-t",
        str(threads),
        "-rl",
        str(rate_limit),
        "-retry",
        str(retry),
    ]


class DnsxRunner:
    """Resolve hostnames with dnsx using fixed, validated settings."""

    def __init__(
        self,
        *,
        binary: str = DEFAULT_BINARY,
        resolvers: str = "resolvers.txt",
        threads: int = DEFAULT_THREADS,
        rate_limit: int = DEFAULT_RATE_LIMIT,
        retry: int = DEFAULT_RETRY,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        runner=subprocess.run,
    ) -> None:
        self.binary = binary
        self.resolvers = resolvers
        self.threads = threads
        self.rate_limit = rate_limit
        self.retry = retry
        self.timeout = timeout
        self._runner = runner

    def resolve(self, hostnames: list[str], root_domain: str) -> DnsxRun:
        """Resolve hostnames and return parsed records.

        Raises ``DnsxError`` for a bad domain, bad settings, a missing resolvers
        file, a missing binary, a timeout, a non-zero exit, or output that
        cannot be parsed at all.
        """
        root = normalize_hostname(root_domain)
        if root is None:
            raise DnsxError(f"invalid domain {root_domain!r}")
        if self.threads < 1:
            raise DnsxError("dnsx threads must be at least 1")
        if self.rate_limit < 1:
            raise DnsxError("dnsx rate limit must be at least 1")
        if self.retry < 0:
            raise DnsxError("dnsx retry must be 0 or more")
        if self.timeout <= 0:
            raise DnsxError("dnsx timeout must be greater than 0")

        cleaned, invalid, out_of_domain = _clean_hostnames(hostnames, root)
        if invalid or out_of_domain:
            logger.warning(
                "dnsx skipped %d invalid and %d out-of-domain hostname(s)",
                invalid,
                out_of_domain,
            )
        if not cleaned:
            return DnsxRun(
                hostnames=[],
                records={},
                invalid_hostnames=invalid,
                out_of_domain=out_of_domain,
            )

        resolver_path = Path(self.resolvers).expanduser()
        if not resolver_path.is_file():
            raise DnsxError(f"dnsx resolvers file not found: {self.resolvers}")

        args = build_args(
            binary=self.binary,
            resolvers=resolver_path,
            threads=self.threads,
            rate_limit=self.rate_limit,
            retry=self.retry,
        )
        stdin = "\n".join(cleaned) + "\n"

        try:
            proc = self._runner(
                args,
                input=stdin,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except FileNotFoundError as exc:
            raise DnsxError(
                f"dnsx is not installed or not on PATH: {self.binary}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise DnsxError(f"dnsx timed out after {self.timeout:g}s") from exc

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()[-200:]
            detail = f": {stderr}" if stderr else ""
            raise DnsxError(f"dnsx exited {proc.returncode}{detail}")

        stdout = proc.stdout or ""
        records, malformed = parse_dnsx_output(stdout)
        if malformed:
            logger.warning("dnsx returned %d malformed JSON line(s)", malformed)
        if stdout.strip() and not records:
            raise DnsxError("dnsx returned output that could not be parsed")

        return DnsxRun(
            hostnames=cleaned,
            records=records,
            invalid_hostnames=invalid,
            out_of_domain=out_of_domain,
            malformed_lines=malformed,
        )


__all__ = [
    "DnsRecord",
    "DnsxError",
    "DnsxRun",
    "DnsxRunner",
    "build_args",
    "parse_dnsx_output",
]
