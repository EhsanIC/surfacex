"""Pydantic request models for the worker endpoints.

Length/count caps here are deliberate: a buggy or compromised worker must
not be able to make the API buffer or store unbounded garbage in one post.
Caps are generous relative to what the real worker sends (it cleans to
253-char hostnames and caps a run at 5,000 hosts/IPs), and the global
request-body limit is the outer bound.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

_MAX_HOSTS = 10_000
_MAX_PORT_ENTRIES = 50_000


class SubdomainIn(BaseModel):
    hostname: str = Field(max_length=253)
    sources: list[Annotated[str, Field(max_length=100)]] = Field(
        default_factory=lambda: ["unknown"], max_length=20
    )


class DnsResultIn(BaseModel):
    """One hostname's DNS answer, already parsed by the worker.

    ``dns_status`` distinguishes a proven NXDOMAIN from an inconclusive
    lookup (timeout/SERVFAIL/absent). Older workers omit it; the API then
    treats ``resolved=true`` as resolved and anything else as ``error`` —
    never as NXDOMAIN.
    """

    hostname: str = Field(max_length=253)
    resolved: bool = False
    dns_status: Literal["resolved", "nxdomain", "error"] | None = None
    ips: list[Annotated[str, Field(max_length=253)]] = Field(
        default_factory=list, max_length=50
    )
    cname: str | None = Field(default=None, max_length=253)


class TlsResultIn(BaseModel):
    """Leaf certificate facts from httpx ``-tls-grab``, already parsed."""

    subject_dn: str | None = Field(default=None, max_length=1000)
    issuer_dn: str | None = Field(default=None, max_length=1000)
    sans: list[Annotated[str, Field(max_length=253)]] = Field(
        default_factory=list, max_length=100
    )
    not_before: str | None = Field(default=None, max_length=100)
    not_after: str | None = Field(default=None, max_length=100)
    fingerprint_sha256: str | None = Field(default=None, max_length=128)
    self_signed: bool = False
    mismatched: bool = False


class HttpResultIn(BaseModel):
    """One reachable HTTP service, already parsed by the worker."""

    hostname: str = Field(max_length=253)
    port: int = Field(default=443, ge=1, le=65535)
    scheme: str = Field(default="https", max_length=10)
    url: str = Field(max_length=8192)
    final_url: str | None = Field(default=None, max_length=8192)
    status_code: int | None = None
    title: str | None = Field(default=None, max_length=10000)
    tech: list[Annotated[str, Field(max_length=500)]] = Field(
        default_factory=list, max_length=100
    )
    headers: dict[str, Annotated[str, Field(max_length=32768)]] = Field(
        default_factory=dict
    )
    favicon: str | None = Field(default=None, max_length=8192)
    body_hash: str | None = Field(default=None, max_length=128)
    content_length: int | None = Field(default=None, ge=0)
    tls: TlsResultIn | None = None


class PortResultIn(BaseModel):
    """One open port on one scanned IP, already parsed by the worker."""

    ip: str = Field(max_length=100)
    port: int = Field(ge=1, le=65535)
    protocol: str = Field(default="tcp", max_length=20)
    is_cdn: bool = False


class ResultsIn(BaseModel):
    stages_ran: list[Annotated[str, Field(max_length=100)]] = Field(
        default_factory=list, max_length=16
    )
    subdomains: list[SubdomainIn] = Field(default_factory=list, max_length=_MAX_HOSTS)
    dns: list[DnsResultIn] = Field(default_factory=list, max_length=_MAX_HOSTS)
    http: list[HttpResultIn] = Field(default_factory=list, max_length=_MAX_HOSTS)
    ports: list[PortResultIn] = Field(
        default_factory=list, max_length=_MAX_PORT_ENTRIES
    )
    raw: dict[str, Any] | None = None


class FailIn(BaseModel):
    # Handlers truncate to 2000 chars for storage; the looser cap here just
    # bounds what one post can make the API read.
    error: str = Field(default="unknown error", max_length=10000)


class HeartbeatIn(BaseModel):
    """One lease renewal from the worker that claimed the job."""

    worker_id: str = Field(min_length=1, max_length=200)
