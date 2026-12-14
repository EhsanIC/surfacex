"""ProjectDiscovery httpx subprocess runner and JSONL parser.

The parser is pure: give it httpx's stdout and get one service per host+port.
The runner validates every hostname before the subprocess starts, writes them
to a temporary file (never a shell command), and enforces a per-run ceiling so
one slow domain cannot stall the worker forever.

The module is named ``httpx_runner`` on purpose. Python's ``httpx`` package
installs a command called ``httpx`` too, so the binary is always resolved from
an explicit setting and its version is checked before it is trusted.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from cleaning import in_domain, normalize_hostname

logger = logging.getLogger(__name__)

DEFAULT_BINARY = "httpx"
DEFAULT_MIN_VERSION = "1.6.0"
DEFAULT_PORTS = (80, 443)
DEFAULT_THREADS = 50
DEFAULT_RATE_LIMIT = 150
DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_MAX_RUNTIME_SECONDS = 1800.0
DEFAULT_MAX_HOSTS = 5000
DEFAULT_MAX_REDIRECTS = 5
DEFAULT_RESPONSE_READ_BYTES = 65536

MAX_TITLE_LENGTH = 300
MAX_TLS_DN_LENGTH = 2048
MAX_TLS_SANS = 100
MAX_TLS_NAME_LENGTH = 253
MAX_TECH_ITEMS = 20
MAX_TECH_LENGTH = 64
MAX_HEADERS = 50
MAX_HEADER_LENGTH = 1024
MAX_URL_LENGTH = 2048
MAX_HASH_LENGTH = 128

# ProjectDiscovery prints "httpx v1.7.0" (and sometimes its name in full).
_VERSION_RE = re.compile(r"\bhttpx\s+v\d", re.IGNORECASE)
_VERSION_NUMBER_RE = re.compile(r"\bv?(\d+)\.(\d+)\.(\d+)\b")


class HttpxError(Exception):
    """httpx could not run, is the wrong binary, or returned untrustworthy data."""


@dataclass
class TlsInfo:
    """Leaf certificate facts from httpx ``-tls-grab`` (its ``tls`` object)."""

    subject_dn: str | None = None
    issuer_dn: str | None = None
    sans: list[str] = field(default_factory=list)
    not_before: str | None = None
    not_after: str | None = None
    fingerprint_sha256: str | None = None
    self_signed: bool = False
    mismatched: bool = False


@dataclass
class HttpService:
    hostname: str
    port: int
    scheme: str
    url: str
    final_url: str | None = None
    status_code: int | None = None
    title: str | None = None
    tech: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    favicon: str | None = None
    body_hash: str | None = None
    content_length: int | None = None
    tls: TlsInfo | None = None


@dataclass
class HttpxRun:
    hostnames: list[str]
    services: dict[tuple[str, int], HttpService]
    invalid_hostnames: int = 0
    out_of_domain: int = 0
    malformed_lines: int = 0
    truncated_hosts: int = 0


def _parse_version(value: str) -> tuple[int, int, int] | None:
    """The first semantic version in text, or None."""
    match = _VERSION_NUMBER_RE.search(value or "")
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def _clean_text(value: object, limit: int) -> str | None:
    """A trimmed string, or None when the value is not usable text."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    return text[:limit]


def _clean_tech(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    tech: list[str] = []
    for item in value:
        text = _clean_text(item, MAX_TECH_LENGTH)
        if text is not None and text not in tech:
            tech.append(text)
        if len(tech) >= MAX_TECH_ITEMS:
            break
    return tech


def _clean_headers(value: object) -> dict[str, str]:
    """Normalize httpx's header map (values are usually lists) to text."""
    if not isinstance(value, dict):
        return {}
    headers: dict[str, str] = {}
    for raw_name, raw_value in value.items():
        name = str(raw_name).strip().lower()
        if not name or len(headers) >= MAX_HEADERS:
            continue
        if isinstance(raw_value, list):
            parts = [str(item).strip() for item in raw_value if str(item).strip()]
            text = ", ".join(parts)
        else:
            text = str(raw_value).strip()
        if text:
            headers[name] = text[:MAX_HEADER_LENGTH]
    return headers


def _clean_port(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None


def _body_hash(data: dict) -> str | None:
    """The response body hash from -hash, whatever shape httpx uses."""
    value = data.get("hash")
    if isinstance(value, dict):
        for key, item in value.items():
            if "body" in str(key).lower() or "md5" in str(key).lower():
                text = _clean_text(item, MAX_HASH_LENGTH)
                if text is not None:
                    return text
    text = _clean_text(value, MAX_HASH_LENGTH)
    if text is not None:
        return text
    return _clean_text(data.get("body_md5"), MAX_HASH_LENGTH)


def _content_length(data: dict, headers: dict[str, str]) -> int | None:
    """Response size in bytes, from the JSON field or the header."""
    for value in (data.get("content_length"), headers.get("content-length")):
        if value is None or isinstance(value, bool):
            continue
        try:
            length = int(str(value).strip())
        except ValueError:
            continue
        if length >= 0:
            return length
    return None


def _first_text(value: object, limit: int) -> str | None:
    """First item of a one-element list, otherwise plain text.

    httpx has emitted some string fields as one-element arrays across
    releases, so accept both shapes without storing a bracketed list.
    """
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    return _clean_text(value, limit)


def _redirect_target(data: dict, url: str, headers: dict[str, str]) -> str | None:
    """Where the request ended, including an unfollowed off-host Location.

    Only same-host redirects are followed (``-fhr``), so an off-host hop
    stops at the first response. Recording its Location as the final URL
    keeps the redirect visible without ever probing the other host.
    """
    final_url = _first_text(data.get("final_url"), MAX_URL_LENGTH)
    if final_url is None or final_url == url:
        # With -fhr an off-host hop is not followed; httpx may leave
        # final_url at the original URL, so the first Location still tells us
        # where it wanted to go without us asking.
        location = headers.get("location")
        if location:
            try:
                final_url = urljoin(url, location)[:MAX_URL_LENGTH]
            except ValueError:
                final_url = None
    if final_url is None or final_url == url:
        return None
    return final_url


def _preferred_scheme(port: int) -> str:
    """The conventional scheme for a port; used as a deterministic tiebreak."""
    return "http" if port == 80 else "https"


def _should_replace(existing: HttpService, new: HttpService) -> bool:
    """Prefer http on 80 and https on 443; otherwise let the last line win."""
    if existing.scheme == new.scheme:
        return True
    preferred = _preferred_scheme(new.port)
    return existing.scheme != preferred


def _tls_from_json(data: dict) -> TlsInfo | None:
    """Leaf-certificate facts from httpx's ``tls`` object (``-tls-grab``).

    Field names verified against httpx/tlsx source: SANs are ``subject_an``
    (``domains`` is the CN+SAN dedup), validity is RFC3339 text, and the
    sha256 fingerprint lives under ``fingerprint_hash.sha256``. Anything
    missing or malformed degrades to None fields — TLS data must never
    fail the HTTP run that carries it.
    """
    tls = data.get("tls")
    if not isinstance(tls, dict) or tls.get("probe_status") is False:
        return None

    sans: list[str] = []
    for key in ("subject_an", "domains", "sans"):
        raw = tls.get(key)
        if isinstance(raw, list):
            for item in raw:
                name = _clean_text(item, MAX_TLS_NAME_LENGTH)
                if name is not None and name not in sans:
                    sans.append(name)
                if len(sans) >= MAX_TLS_SANS:
                    break
            if sans:
                break

    fingerprint = tls.get("fingerprint_hash")
    sha256 = None
    if isinstance(fingerprint, dict):
        value = _clean_text(fingerprint.get("sha256"), MAX_HASH_LENGTH)
        sha256 = value.lower() if value else None

    subject_dn = _clean_text(tls.get("subject_dn"), MAX_TLS_DN_LENGTH)
    if subject_dn is None:
        cn = _clean_text(tls.get("subject_cn"), MAX_TLS_NAME_LENGTH)
        subject_dn = f"CN={cn}" if cn else None
    issuer_dn = _clean_text(tls.get("issuer_dn"), MAX_TLS_DN_LENGTH)
    if issuer_dn is None:
        cn = _clean_text(tls.get("issuer_cn"), MAX_TLS_NAME_LENGTH)
        issuer_dn = f"CN={cn}" if cn else None

    info = TlsInfo(
        subject_dn=subject_dn,
        issuer_dn=issuer_dn,
        sans=sans,
        not_before=_clean_text(tls.get("not_before"), 64),
        not_after=_clean_text(tls.get("not_after"), 64),
        fingerprint_sha256=sha256,
        self_signed=tls.get("self_signed") is True,
        mismatched=tls.get("mismatched") is True,
    )
    if (
        info.subject_dn is None
        and info.issuer_dn is None
        and not info.sans
        and info.fingerprint_sha256 is None
    ):
        return None
    return info


def _service_from_json(data: dict) -> HttpService | None:
    url = _clean_text(data.get("url"), MAX_URL_LENGTH)
    if url is None:
        return None
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None

    # ``input`` is the hostname we asked about. ``host`` can be the resolved
    # IP, so it is only a fallback; the URL hostname is the last resort.
    hostname = normalize_hostname(
        data.get("input") or data.get("host") or parts.hostname
    )
    if hostname is None:
        return None

    port = _clean_port(data.get("port"))
    if port is None:
        try:
            port = parts.port
        except ValueError:
            port = None
    if port is None:
        port = 443 if scheme == "https" else 80

    status_code = _clean_port(data.get("status_code"))
    if status_code is not None and not 100 <= status_code <= 599:
        status_code = None

    headers = _clean_headers(data.get("header"))

    return HttpService(
        hostname=hostname,
        port=port,
        scheme=scheme,
        url=url,
        final_url=_redirect_target(data, url, headers),
        status_code=status_code,
        title=_clean_text(data.get("title"), MAX_TITLE_LENGTH),
        tech=_clean_tech(data.get("tech")),
        headers=headers,
        favicon=_clean_text(data.get("favicon"), MAX_HASH_LENGTH),
        body_hash=_body_hash(data),
        content_length=_content_length(data, headers),
        tls=_tls_from_json(data),
    )


def parse_httpx_output(stdout: str) -> tuple[dict[tuple[str, int], HttpService], int]:
    """Parse httpx JSONL into services keyed by (hostname, port).

    Returns ``(services, malformed_count)``. Malformed lines are skipped, not
    fatal: one bad line should not throw away a whole scan. One row per
    host+port survives: a later line wins, except that the port's conventional
    scheme (http on 80, https on 443) wins over a conflicting one.
    """
    services: dict[tuple[str, int], HttpService] = {}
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

        service = _service_from_json(data)
        if service is None:
            malformed += 1
            continue
        key = (service.hostname, service.port)
        existing = services.get(key)
        if existing is None or _should_replace(existing, service):
            services[key] = service

    return services, malformed


def _clean_hostnames(
    hostnames: list[str], domain: str
) -> tuple[list[str], int, int]:
    """Validate, scope-check, dedupe, and sort hostnames before httpx runs."""
    cleaned: list[str] = []
    seen: set[str] = set()
    invalid = 0
    out_of_domain = 0

    for raw in hostnames:
        hostname = normalize_hostname(raw)
        if hostname is None:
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
    input_path: Path,
    ports: list[int] | tuple[int, ...],
    threads: int,
    rate_limit: int,
    timeout: int,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    response_read_bytes: int = DEFAULT_RESPONSE_READ_BYTES,
    tls_grab: bool = False,
) -> list[str]:
    """The exact httpx argument list. No shell, no string concatenation.

    ``-fhr`` follows redirects only when they stay on the same host, so an
    out-of-scope SSO or CDN hop is recorded (Location header) but never
    requested. ``-rstr`` caps how much body is read, which also caps what
    ``-hash`` hashes. ``-tls-grab`` (when enabled) reads the leaf
    certificate from the handshake the probe already made — no extra
    requests and no separate TLS stage.
    """
    args = [
        binary,
        "-l",
        str(input_path),
        "-json",
        "-silent",
        "-nc",
        "-ports",
        ",".join(str(port) for port in ports),
        "-t",
        str(threads),
        "-rl",
        str(rate_limit),
        "-timeout",
        str(timeout),
        "-retries",
        "1",
        "-status-code",
        "-title",
        "-tech-detect",
        "-web-server",
        "-favicon",
        "-hash",
        "md5",
        "-rstr",
        str(response_read_bytes),
        "-fhr",
        "-max-redirects",
        str(max_redirects),
    ]
    if tls_grab:
        args.append("-tls-grab")
    return args


def _terminate(proc) -> None:
    """Stop a child process, escalating to kill if it ignores terminate."""
    try:
        proc.terminate()
        proc.wait(timeout=5)
        return
    except Exception:  # noqa: BLE001 - best-effort shutdown
        pass
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001 - nothing else to do
        pass


class HttpxRunner:
    """Probe hostnames with ProjectDiscovery httpx using fixed settings."""

    def __init__(
        self,
        *,
        binary: str = DEFAULT_BINARY,
        min_version: str = DEFAULT_MIN_VERSION,
        ports: list[int] | tuple[int, ...] = DEFAULT_PORTS,
        threads: int = DEFAULT_THREADS,
        rate_limit: int = DEFAULT_RATE_LIMIT,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        max_runtime: float = DEFAULT_MAX_RUNTIME_SECONDS,
        max_hosts: int = DEFAULT_MAX_HOSTS,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        response_read_bytes: int = DEFAULT_RESPONSE_READ_BYTES,
        tls_grab: bool = False,
        version_runner=subprocess.run,
        popen=subprocess.Popen,
        sleep=time.sleep,
    ) -> None:
        self.binary = binary
        self.min_version = min_version
        self.ports = list(ports)
        self.threads = threads
        self.rate_limit = rate_limit
        self.timeout = timeout
        self.max_runtime = max_runtime
        self.max_hosts = max_hosts
        self.max_redirects = max_redirects
        self.response_read_bytes = response_read_bytes
        self.tls_grab = tls_grab
        self._version_runner = version_runner
        self._popen = popen
        self._sleep = sleep

    def verify(self) -> str:
        """Confirm the configured binary is ProjectDiscovery httpx.

        A bare ``httpx`` can be the Python package's unrelated CLI. Failing
        here with a clear message is much better than silently probing with
        the wrong tool.
        """
        try:
            proc = self._version_runner(
                [self.binary, "-version"],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except FileNotFoundError as exc:
            raise HttpxError(
                f"httpx is not installed or not on PATH: {self.binary!r}. "
                "Set HTTPX_BIN to the full path of ProjectDiscovery httpx."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise HttpxError(f"httpx version check timed out: {self.binary!r}") from exc
        except OSError as exc:
            raise HttpxError(f"httpx could not be executed: {exc}") from exc

        output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        lowered = output.lower()
        if proc.returncode != 0 or not (
            "projectdiscovery" in lowered or _VERSION_RE.search(output)
        ):
            detail = output.splitlines()[0][:200] if output else "no output"
            raise HttpxError(
                f"{self.binary!r} is not ProjectDiscovery httpx ({detail}). "
                "Python's httpx package installs a conflicting `httpx` command; "
                "set HTTPX_BIN to the full path of ProjectDiscovery's binary."
            )

        required = _parse_version(self.min_version)
        found = _parse_version(output)
        if required is None:
            raise HttpxError(
                f"HTTPX_MIN_VERSION is not a version: {self.min_version!r}"
            )
        if found is None:
            raise HttpxError(
                f"could not read an httpx version from {output.splitlines()[0][:120]!r}"
            )
        if found < required:
            raise HttpxError(
                f"httpx {'.'.join(str(part) for part in found)} is too old; "
                f"HTTPX_MIN_VERSION is {self.min_version}. Upgrade the binary."
            )
        return output.splitlines()[0][:200] if output else "httpx"

    def enumerate(
        self,
        hostnames: list[str],
        root_domain: str,
        *,
        should_stop=None,
    ) -> HttpxRun:
        """Probe hostnames and return parsed services.

        Raises ``HttpxError`` for a bad domain, bad settings, a missing or
        wrong binary, a timeout, a cancelled run, a non-zero exit, or output
        that cannot be parsed at all.
        """
        root = normalize_hostname(root_domain)
        if root is None:
            raise HttpxError(f"invalid domain {root_domain!r}")
        if self.threads < 1:
            raise HttpxError("httpx threads must be at least 1")
        if self.rate_limit < 1:
            raise HttpxError("httpx rate limit must be at least 1")
        if self.timeout < 1:
            raise HttpxError("httpx timeout must be at least 1 second")
        if self.max_runtime <= 0:
            raise HttpxError("httpx maximum runtime must be greater than 0")
        if self.max_redirects < 0:
            raise HttpxError("httpx max redirects must be 0 or more")
        if self.response_read_bytes < 1:
            raise HttpxError("httpx response read limit must be at least 1 byte")
        if not self.ports:
            raise HttpxError("httpx ports must name at least one port")

        cleaned, invalid, out_of_domain = _clean_hostnames(hostnames, root)
        if invalid or out_of_domain:
            logger.warning(
                "httpx skipped %d invalid and %d out-of-domain hostname(s)",
                invalid,
                out_of_domain,
            )

        truncated = 0
        if len(cleaned) > self.max_hosts:
            truncated = len(cleaned) - self.max_hosts
            cleaned = cleaned[: self.max_hosts]
            logger.warning(
                "httpx capped %s at %d host(s), %d skipped",
                root,
                self.max_hosts,
                truncated,
            )

        if not cleaned:
            return HttpxRun(
                hostnames=[],
                services={},
                invalid_hostnames=invalid,
                out_of_domain=out_of_domain,
                truncated_hosts=truncated,
            )

        self.verify()

        with tempfile.TemporaryDirectory(prefix="surfacex-httpx-") as tmp:
            input_path = Path(tmp) / "hosts.txt"
            input_path.write_text("\n".join(cleaned) + "\n", encoding="utf-8")
            out_path = Path(tmp) / "out.jsonl"
            err_path = Path(tmp) / "err.txt"
            args = build_args(
                binary=self.binary,
                input_path=input_path,
                ports=self.ports,
                threads=self.threads,
                rate_limit=self.rate_limit,
                timeout=self.timeout,
                max_redirects=self.max_redirects,
                response_read_bytes=self.response_read_bytes,
                tls_grab=self.tls_grab,
            )

            with open(out_path, "w", encoding="utf-8") as out, open(
                err_path, "w", encoding="utf-8"
            ) as err:
                try:
                    proc = self._popen(
                        args,
                        stdin=subprocess.DEVNULL,
                        stdout=out,
                        stderr=err,
                        text=True,
                    )
                except FileNotFoundError as exc:
                    raise HttpxError(
                        f"httpx is not installed or not on PATH: {self.binary}"
                    ) from exc
                except OSError as exc:
                    raise HttpxError(f"httpx could not be started: {exc}") from exc

                deadline = time.monotonic() + self.max_runtime
                while proc.poll() is None:
                    if should_stop is not None and should_stop():
                        _terminate(proc)
                        raise HttpxError("httpx cancelled")
                    if time.monotonic() >= deadline:
                        _terminate(proc)
                        raise HttpxError(
                            f"httpx exceeded {self.max_runtime:g}s for {root}"
                        )
                    self._sleep(0.1)

            stdout = out_path.read_text(encoding="utf-8", errors="replace")
            stderr = err_path.read_text(encoding="utf-8", errors="replace")

        if proc.returncode != 0:
            detail = stderr.strip()[-200:]
            suffix = f": {detail}" if detail else ""
            raise HttpxError(f"httpx exited {proc.returncode}{suffix}")

        services, malformed = parse_httpx_output(stdout)
        if malformed:
            logger.warning("httpx returned %d malformed JSON line(s)", malformed)
        if stdout.strip() and not services:
            raise HttpxError("httpx returned output that could not be parsed")

        return HttpxRun(
            hostnames=cleaned,
            services=services,
            invalid_hostnames=invalid,
            out_of_domain=out_of_domain,
            malformed_lines=malformed,
            truncated_hosts=truncated,
        )


__all__ = [
    "HttpService",
    "HttpxError",
    "TlsInfo",
    "HttpxRun",
    "HttpxRunner",
    "build_args",
    "parse_httpx_output",
]
