"""Pure DNS result cleaning for the worker results endpoint.

The worker's parser is polite; the API is authoritative. These helpers decide
what is stored: valid canonical IPs, one legal CNAME, and one entry per
hostname. They do no database work, so they are easy to unit test.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Iterable

from schemas.worker import DnsResultIn
from services.hostnames import normalize_hostname


@dataclass(frozen=True)
class DnsEntry:
    hostname: str
    resolved: bool
    ips: list[str]
    cname: str | None


def clean_ips(values: Iterable[object]) -> list[str]:
    """Valid, canonical, deduped IPs, preserving input order."""
    ips: list[str] = []
    for value in values:
        if not isinstance(value, str):
            continue
        try:
            ip = str(ipaddress.ip_address(value.strip()))
        except ValueError:
            continue
        if ip not in ips:
            ips.append(ip)
    return ips


def clean_cname(value: object) -> str | None:
    """One legal CNAME hostname, or None."""
    if not isinstance(value, str):
        return None
    return normalize_hostname(value)


def merge_dns_entries(entries: Iterable[DnsResultIn]) -> dict[str, DnsEntry]:
    """Normalize hostnames, drop invalid ones, and let the last entry win."""
    merged: dict[str, DnsEntry] = {}
    for item in entries:
        hostname = normalize_hostname(item.hostname)
        if hostname is None:
            continue
        merged[hostname] = DnsEntry(
            hostname=hostname,
            resolved=bool(item.resolved),
            ips=clean_ips(item.ips),
            cname=clean_cname(item.cname),
        )
    return merged


__all__ = ["DnsEntry", "clean_cname", "clean_ips", "merge_dns_entries"]
