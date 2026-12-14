"""Pydantic request models for the worker endpoints."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class SubdomainIn(BaseModel):
    hostname: str
    sources: list[str] = Field(default_factory=lambda: ["unknown"])


class DnsResultIn(BaseModel):
    """One hostname's DNS answer, already parsed by the worker.

    ``dns_status`` distinguishes a proven NXDOMAIN from an inconclusive
    lookup (timeout/SERVFAIL/absent). Older workers omit it; the API then
    treats ``resolved=true`` as resolved and anything else as ``error`` —
    never as NXDOMAIN.
    """

    hostname: str
    resolved: bool = False
    dns_status: Literal["resolved", "nxdomain", "error"] | None = None
    ips: list[str] = Field(default_factory=list)
    cname: str | None = None


class TlsResultIn(BaseModel):
    """Leaf certificate facts from httpx ``-tls-grab``, already parsed."""

    subject_dn: str | None = None
    issuer_dn: str | None = None
    sans: list[str] = Field(default_factory=list)
    not_before: str | None = None
    not_after: str | None = None
    fingerprint_sha256: str | None = None
    self_signed: bool = False
    mismatched: bool = False


class HttpResultIn(BaseModel):
    """One reachable HTTP service, already parsed by the worker."""

    hostname: str
    port: int = Field(default=443, ge=1, le=65535)
    scheme: str = "https"
    url: str
    final_url: str | None = None
    status_code: int | None = None
    title: str | None = None
    tech: list[str] = Field(default_factory=list)
    headers: dict[str, str] = Field(default_factory=dict)
    favicon: str | None = None
    body_hash: str | None = None
    content_length: int | None = Field(default=None, ge=0)
    tls: TlsResultIn | None = None


class PortResultIn(BaseModel):
    """One open port on one scanned IP, already parsed by the worker."""

    ip: str
    port: int = Field(ge=1, le=65535)
    protocol: str = "tcp"
    is_cdn: bool = False


class ResultsIn(BaseModel):
    stages_ran: list[str] = Field(default_factory=list)
    subdomains: list[SubdomainIn] = Field(default_factory=list)
    dns: list[DnsResultIn] = Field(default_factory=list)
    http: list[HttpResultIn] = Field(default_factory=list)
    ports: list[PortResultIn] = Field(default_factory=list)
    raw: dict[str, Any] | None = None


class FailIn(BaseModel):
    error: str = "unknown error"


class HeartbeatIn(BaseModel):
    """One lease renewal from the worker that claimed the job."""

    worker_id: str = Field(min_length=1, max_length=200)
