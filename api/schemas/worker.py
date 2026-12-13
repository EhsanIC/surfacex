"""Pydantic request models for the worker endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class SubdomainIn(BaseModel):
    hostname: str
    sources: list[str] = Field(default_factory=lambda: ["unknown"])


class DnsResultIn(BaseModel):
    """One hostname's DNS answer, already parsed by the worker."""

    hostname: str
    resolved: bool = False
    ips: list[str] = Field(default_factory=list)
    cname: str | None = None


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


class ResultsIn(BaseModel):
    stages_ran: list[str] = Field(default_factory=list)
    subdomains: list[SubdomainIn] = Field(default_factory=list)
    dns: list[DnsResultIn] = Field(default_factory=list)
    http: list[HttpResultIn] = Field(default_factory=list)
    raw: dict[str, Any] | None = None


class FailIn(BaseModel):
    error: str = "unknown error"
