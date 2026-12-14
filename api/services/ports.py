"""Pure port-result cleaning for the worker results endpoint.

The worker's parser is polite; the API is authoritative. These helpers
decide what is stored: canonical IPs, valid TCP ports, one entry per
IP+port+protocol. Scope/eligibility and CDN filtering happen in the ingest
handler, which knows the stored hosts; this module only normalizes shape.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Iterable

from schemas.worker import PortResultIn


@dataclass(frozen=True)
class PortEntry:
    ip: str
    port: int
    protocol: str = "tcp"
    is_cdn: bool = False


def canonical_ip(value: object) -> str | None:
    """Canonical string form of an IP, or None when unusable."""
    if not isinstance(value, str):
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def clean_port_entries(
    entries: Iterable[PortResultIn],
) -> dict[tuple[str, int, str], PortEntry]:
    """Normalize entries and keep one row per ip+port+protocol.

    TCP only in v1: anything else (UDP, junk protocol strings) is dropped
    here and counted as ignored by the caller. A CDN flag on any duplicate
    line sticks to the merged entry.
    """
    merged: dict[tuple[str, int, str], PortEntry] = {}
    for item in entries:
        ip = canonical_ip(item.ip)
        protocol = (item.protocol or "").strip().lower()
        if ip is None or protocol != "tcp":
            continue
        if isinstance(item.port, bool) or not 1 <= item.port <= 65535:
            continue
        key = (ip, item.port, protocol)
        existing = merged.get(key)
        is_cdn = bool(item.is_cdn) or (existing.is_cdn if existing else False)
        merged[key] = PortEntry(
            ip=ip, port=item.port, protocol=protocol, is_cdn=is_cdn
        )
    return merged


def clean_ip_list(values: object) -> list[str]:
    """Canonical, deduped IPs from a raw list value (order preserved)."""
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values:
        ip = canonical_ip(value)
        if ip is not None and ip not in seen:
            seen.add(ip)
            cleaned.append(ip)
    return cleaned


__all__ = ["PortEntry", "canonical_ip", "clean_ip_list", "clean_port_entries"]
