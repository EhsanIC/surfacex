"""Pure HTTP result cleaning for the worker results endpoint.

The worker's parser is polite; the API is authoritative. These helpers decide
what is stored: legal hostnames, ports, schemes, sane titles/tech/headers, one
entry per host+port, and a deterministic scheme when both answer on one port.

They also normalize final URLs (the nuclei stage will consume them later) and
build the composite wildcard/parked signature: status + title + content-length
bucket + favicon hash. Exact body hashes alone are too fragile because parked
pages often embed nonces, timestamps or the hostname itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import urlsplit, urlunsplit

from schemas.worker import HttpResultIn, TlsResultIn
from services.hostnames import normalize_hostname

MAX_TITLE_LENGTH = 300
MAX_TECH_ITEMS = 20
MAX_TECH_LENGTH = 64
MAX_HEADERS = 50
MAX_HEADER_NAME_LENGTH = 64
MAX_HEADER_LENGTH = 1024
MAX_URL_LENGTH = 2048
MAX_HASH_LENGTH = 128
MAX_SIGNATURE_TITLE_LENGTH = 120
MAX_TLS_DN_LENGTH = 2048
MAX_TLS_SANS = 100
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

ALLOWED_SCHEMES = {"http", "https"}
DEFAULT_PORTS = {"http": 80, "https": 443}

# When one port answers with both schemes, prefer the conventional one. Last
# line wins only when neither scheme matches the port's convention.
PREFERRED_SCHEME_BY_PORT = {80: "http", 443: "https"}

# Content lengths are bucketed so a dynamic page still shares a signature.
LENGTH_BUCKETS = (
    (1024, "lt1k"),
    (10 * 1024, "lt10k"),
    (100 * 1024, "lt100k"),
    (1024 * 1024, "lt1m"),
)


@dataclass(frozen=True)
class TlsEntry:
    """Cleaned leaf-certificate facts for one service (httpx -tls-grab)."""

    subject_dn: str | None = None
    issuer_dn: str | None = None
    sans: list[str] = field(default_factory=list)
    not_before: datetime | None = None
    not_after: datetime | None = None
    fingerprint_sha256: str | None = None
    self_signed: bool = False
    mismatched: bool = False


@dataclass(frozen=True)
class HttpEntry:
    hostname: str
    port: int
    scheme: str
    url: str
    final_url: str | None
    status_code: int | None
    title: str | None
    tech: list[str]
    headers: dict[str, str]
    favicon: str | None
    body_hash: str | None
    content_length: int | None
    signature: str | None
    tls: TlsEntry | None = None


def _text(value: object, limit: int) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    text = " ".join(str(value).split())
    return text[:limit] if text else None


def _datetime(value: object) -> datetime | None:
    """Parse an RFC3339 timestamp; naive values are taken as UTC."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = _text(value, 64)
        if text is None:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _clean_tls(value: TlsResultIn | None) -> TlsEntry | None:
    """Normalize -tls-grab data; an all-empty cert is no cert at all."""
    if value is None:
        return None
    sans: list[str] = []
    for raw in value.sans or []:
        host = normalize_hostname(raw) if isinstance(raw, str) else None
        if host is not None and host not in sans:
            sans.append(host)
        if len(sans) >= MAX_TLS_SANS:
            break
    fingerprint = _text(value.fingerprint_sha256, 128)
    fingerprint = (
        fingerprint.lower()
        if fingerprint is not None and _SHA256_RE.match(fingerprint.lower())
        else None
    )
    entry = TlsEntry(
        subject_dn=_text(value.subject_dn, MAX_TLS_DN_LENGTH),
        issuer_dn=_text(value.issuer_dn, MAX_TLS_DN_LENGTH),
        sans=sans,
        not_before=_datetime(value.not_before),
        not_after=_datetime(value.not_after),
        fingerprint_sha256=fingerprint,
        self_signed=value.self_signed is True,
        mismatched=value.mismatched is True,
    )
    if (
        entry.subject_dn is None
        and entry.issuer_dn is None
        and not entry.sans
        and entry.fingerprint_sha256 is None
    ):
        return None
    return entry


def _normalize_url(value: object) -> str | None:
    """A canonical http(s) URL, or None when it is not safe to store.

    Lowercases the scheme and host, drops the default port and any fragment,
    and keeps the path/query exactly as received. This is what makes the same
    redirect compare equal across runs and across the nuclei stage.
    """
    text = _text(value, MAX_URL_LENGTH)
    if text is None:
        return None
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES or not parts.netloc or parts.username:
        return None
    if parts.password:
        return None

    hostname = (parts.hostname or "").lower()
    if not hostname:
        return None
    try:
        port = parts.port
    except ValueError:
        return None

    netloc = hostname
    if ":" in hostname:  # bare IPv6 needs brackets again
        netloc = f"[{hostname}]"
    if port is not None and port != DEFAULT_PORTS[scheme]:
        netloc = f"{netloc}:{port}"

    return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def _tech(values: Iterable[object]) -> list[str]:
    tech: list[str] = []
    for value in values:
        text = _text(value, MAX_TECH_LENGTH)
        if text is not None and text not in tech:
            tech.append(text)
        if len(tech) >= MAX_TECH_ITEMS:
            break
    return tech


def _headers(values: dict[str, str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for raw_name, raw_value in values.items():
        name = str(raw_name).strip().lower()
        text = str(raw_value).strip()
        if not name or not text or len(headers) >= MAX_HEADERS:
            continue
        headers[name[:MAX_HEADER_NAME_LENGTH]] = text[:MAX_HEADER_LENGTH]
    return headers


def _status(value: int | None) -> int | None:
    return value if value is not None and 100 <= value <= 599 else None


def _content_length(value: int | None) -> int | None:
    return value if value is not None and value >= 0 else None


def length_bucket(content_length: int | None) -> str:
    if content_length is None:
        return "na"
    for limit, label in LENGTH_BUCKETS:
        if content_length < limit:
            return label
    return "gte1m"


def service_signature(
    *,
    status_code: int | None,
    title: str | None,
    content_length: int | None,
    favicon: str | None,
) -> str | None:
    """A wildcard/parked fingerprint that survives dynamic page content.

    Returns None when every component is absent, so an empty response is not
    folded into one giant "unknown" cluster.
    """
    normalized_title = " ".join((title or "").lower().split())
    normalized_title = normalized_title[:MAX_SIGNATURE_TITLE_LENGTH]
    normalized_favicon = (favicon or "").strip() or "na"
    if (
        status_code is None
        and not normalized_title
        and content_length is None
        and normalized_favicon == "na"
    ):
        return None
    return "|".join(
        (
            str(status_code) if status_code is not None else "na",
            normalized_title or "na",
            length_bucket(content_length),
            normalized_favicon,
        )
    )


def _prefers(new_scheme: str, port: int, existing: HttpEntry) -> bool:
    """Whether a second answer on one host+port should replace the first."""
    preferred = PREFERRED_SCHEME_BY_PORT.get(port)
    if preferred is None:
        return new_scheme == "https" or existing.scheme != "https"
    if existing.scheme == preferred:
        return False
    return new_scheme == preferred or existing.scheme != preferred


def clean_http_entries(
    entries: Iterable[HttpResultIn],
) -> dict[tuple[str, int], HttpEntry]:
    """Normalize entries and keep one deterministic service per host+port."""
    merged: dict[tuple[str, int], HttpEntry] = {}

    for item in entries:
        hostname = normalize_hostname(item.hostname)
        if hostname is None:
            continue
        if not 1 <= item.port <= 65535:
            continue
        scheme = (item.scheme or "").strip().lower()
        if scheme not in ALLOWED_SCHEMES:
            continue
        url = _normalize_url(item.url)
        if url is None:
            continue
        final_url = _normalize_url(item.final_url) if item.final_url else None
        if final_url == url:
            final_url = None

        content_length = _content_length(item.content_length)
        status_code = _status(item.status_code)
        title = _text(item.title, MAX_TITLE_LENGTH)
        favicon = _text(item.favicon, MAX_HASH_LENGTH)
        entry = HttpEntry(
            hostname=hostname,
            port=item.port,
            scheme=scheme,
            url=url,
            final_url=final_url,
            status_code=status_code,
            title=title,
            tech=_tech(item.tech),
            headers=_headers(item.headers),
            favicon=favicon,
            body_hash=_text(item.body_hash, MAX_HASH_LENGTH),
            content_length=content_length,
            signature=service_signature(
                status_code=status_code,
                title=title,
                content_length=content_length,
                favicon=favicon,
            ),
            tls=_clean_tls(getattr(item, "tls", None)),
        )

        key = (hostname, item.port)
        existing = merged.get(key)
        if existing is None or _prefers(scheme, item.port, existing):
            merged[key] = entry

    return merged


__all__ = [
    "HttpEntry",
    "TlsEntry",
    "clean_http_entries",
    "length_bucket",
    "service_signature",
]
