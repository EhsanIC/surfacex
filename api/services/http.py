"""Pure HTTP result cleaning for the worker results endpoint.

The worker's parser is polite; the API is authoritative. These helpers decide
what is stored: legal hostnames, ports, schemes, sane titles/tech/headers, and
one entry per host+port. They do no database work, so they are easy to unit
test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlsplit

from schemas.worker import HttpResultIn
from services.hostnames import normalize_hostname

MAX_TITLE_LENGTH = 300
MAX_TECH_ITEMS = 20
MAX_TECH_LENGTH = 64
MAX_HEADERS = 50
MAX_HEADER_NAME_LENGTH = 64
MAX_HEADER_LENGTH = 1024
MAX_URL_LENGTH = 2048
MAX_HASH_LENGTH = 128

ALLOWED_SCHEMES = {"http", "https"}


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


def _text(value: object, limit: int) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    text = " ".join(str(value).split())
    return text[:limit] if text else None


def _url(value: object) -> str | None:
    text = _text(value, MAX_URL_LENGTH)
    if text is None:
        return None
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if parts.scheme.lower() not in ALLOWED_SCHEMES or not parts.netloc:
        return None
    if parts.username or parts.password:
        return None
    return text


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


def clean_http_entries(
    entries: Iterable[HttpResultIn],
) -> dict[tuple[str, int], HttpEntry]:
    """Normalize entries and keep the last one per host+port."""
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
        url = _url(item.url)
        if url is None:
            continue
        final_url = _url(item.final_url) if item.final_url else None
        if final_url == url:
            final_url = None

        merged[(hostname, item.port)] = HttpEntry(
            hostname=hostname,
            port=item.port,
            scheme=scheme,
            url=url,
            final_url=final_url,
            status_code=_status(item.status_code),
            title=_text(item.title, MAX_TITLE_LENGTH),
            tech=_tech(item.tech),
            headers=_headers(item.headers),
            favicon=_text(item.favicon, MAX_HASH_LENGTH),
            body_hash=_text(item.body_hash, MAX_HASH_LENGTH),
        )

    return merged


__all__ = ["HttpEntry", "clean_http_entries"]
