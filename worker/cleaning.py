"""Hostname cleaning and source merging.

The worker's cleaning is polite: it keeps the payload small and predictable.
The API's cleaning is authoritative, including program scope. Never filter on
program scope here.
"""

import re

# One DNS label: no empty labels, no leading/trailing hyphens. Underscores are
# allowed because records such as _dmarc are legitimate hostnames.
_LABEL = r"[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?"
_HOST_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})+$")  # at least one dot
_LABEL_RE = re.compile(rf"^{_LABEL}$")

MAX_HOSTNAME_LENGTH = 253
MAX_LABEL_LENGTH = 63


def normalize_hostname(value: object) -> str | None:
    """Lowercase, strip one '*.' prefix and trailing dots; None if invalid."""
    if not isinstance(value, str):
        return None
    host = value.strip().lower()
    if host.startswith("*."):
        host = host[2:]
    host = host.rstrip(".")
    if not host or len(host) > MAX_HOSTNAME_LENGTH:
        return None
    if "*" in host:
        return None
    if not _HOST_RE.fullmatch(host):
        return None
    if any(len(label) > MAX_LABEL_LENGTH for label in host.split(".")):
        return None
    return host


def in_domain(host: str, domain: str) -> bool:
    """True when host is the domain or a subdomain of it.

    This is a cheap noise filter for providers such as crt.sh, which list every
    SAN on a certificate. It is not the program scope check; the API owns that.
    """
    host = host.strip().lower().rstrip(".")
    domain = domain.strip().lower().rstrip(".")
    if domain.startswith("*."):
        domain = domain[2:]
    if not host or not domain:
        return False
    return host == domain or host.endswith("." + domain)


def clean_hosts(hosts: list[str], source: str) -> tuple[list[str], int]:
    """Clean one source's hosts, dedupe, and count invalid values.

    Returns the kept hosts in input order (already unique) and the number of
    values that were not valid hostnames.
    """
    kept: list[str] = []
    seen: set[str] = set()
    invalid = 0
    for raw in hosts:
        host = normalize_hostname(raw)
        if host is None:
            invalid += 1
            continue
        if host in seen:
            continue
        seen.add(host)
        kept.append(host)
    return kept, invalid


def filter_hosts(hosts: list[str], domain: str) -> tuple[list[str], int]:
    """Clean hosts, keep only the requested domain, dedupe, and sort.

    Sources use this for their own noise filter. This is not the program scope
    check, which the API owns.
    """
    kept: list[str] = []
    seen: set[str] = set()
    dropped = 0
    for raw in hosts:
        host = normalize_hostname(raw)
        if host is None or not in_domain(host, domain):
            dropped += 1
            continue
        if host in seen:
            continue
        seen.add(host)
        kept.append(host)
    return sorted(kept), dropped


def merge_sources(results) -> list[dict]:
    """Merge SourceResult objects into one entry per host, sorted."""
    by_host: dict[str, set[str]] = {}
    for result in results:
        for host in result.hosts:
            by_host.setdefault(host, set()).add(result.name)
    return [
        {"hostname": host, "sources": sorted(by_host[host])}
        for host in sorted(by_host)
    ]
