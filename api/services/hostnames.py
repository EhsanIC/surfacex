"""Cleaning helpers: normalize worker input before the API stores it.

The worker's cleaning is polite; the API's is authoritative. These functions
define what the API accepts: hostname shape, source tags, and scope.
"""

import re

# One DNS label: no empty labels (so no "a..b"), no leading/trailing hyphens.
# Underscores are allowed because DNS records such as _dmarc are in scope.
_LABEL = r"[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?"
_HOST_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*$")
_SOURCE_RE = re.compile(r"^[a-z0-9_-]{1,32}$")


def normalize_hostname(value: str) -> str | None:
    """Lowercase, strip '*.' prefixes and trailing dots; None if not a hostname."""
    host = value.strip().lower().rstrip(".")
    if host.startswith("*."):
        host = host[2:]
    host = host.rstrip(".")
    if not _HOST_RE.fullmatch(host):
        return None
    return host


def clean_source(value: str) -> str:
    """Lowercase a source tag; 'unknown' when it is not a plain short tag."""
    value = value.strip().lower()
    return value if _SOURCE_RE.fullmatch(value) else "unknown"


def normalize_scope(entries: list[str]) -> list[str]:
    """Clean and dedupe scope entries; drop anything that is not a hostname."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        host = normalize_hostname(entry)
        if host is None or host in seen:
            continue
        seen.add(host)
        cleaned.append(host)
    return cleaned


def in_scope(hostname: str, scope: list[str]) -> bool:
    """Exact match or subdomain of any scope entry ('*.example.com' ≈ 'example.com')."""
    # Normalize here too: this is the safety-critical check, so it must not
    # depend on the caller having cleaned the hostname first.
    hostname = hostname.strip().lower().rstrip(".")
    for entry in scope:
        base = entry.strip().lower().rstrip(".")
        if base.startswith("*."):
            base = base[2:]
        if hostname == base or hostname.endswith("." + base):
            return True
    return False
