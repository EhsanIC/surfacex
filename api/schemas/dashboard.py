"""Pydantic models for the dashboard: programs, jobs, subdomains, DNS."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


PortProfile = Literal["top100", "top1000", "full"]


class ProgramIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    scope: list[Annotated[str, Field(max_length=253)]] = Field(
        min_length=1, max_length=100
    )
    ports_authorized: bool = False
    port_profile: PortProfile = "top100"
    tls_enabled: bool = True


class ProgramOut(BaseModel):
    id: int
    name: str
    scope: list[str]
    enabled_stages: list[str]
    created_at: datetime
    hosts_count: int = 0
    live_count: int = 0
    ports_authorized: bool = False
    port_profile: str = "top100"
    tls_enabled: bool = True


class ProgramSettingsIn(BaseModel):
    """Program settings edited from the program page (partial update)."""

    ports_authorized: bool | None = None
    port_profile: PortProfile | None = None
    tls_enabled: bool | None = None


class ProgramScopeIn(BaseModel):
    """Full scope replacement from the program page (one domain per line)."""

    domains: list[Annotated[str, Field(max_length=253)]] = Field(
        min_length=1, max_length=100
    )


# The one ordered stage list the chain logic walks. Ports sits after DNS
# (it scans resolved IPs) and before HTTP.
STAGE_ORDER = ["subdomains", "dns", "ports", "http"]


class JobIn(BaseModel):
    program_id: int
    domain: str | None = None
    # Single-stage request (the original shape) ...
    stage: Literal["subdomains", "dns", "ports", "http"] | None = None
    # ... or a chained request: stages run in the order given, each
    # completion queueing the next. Exactly one of the two must be sent.
    stages: list[Literal["subdomains", "dns", "ports", "http"]] | None = Field(
        default=None, max_length=16
    )

    @model_validator(mode="after")
    def _exactly_one_shape(self):
        if self.stage is not None and self.stages is not None:
            raise ValueError("provide exactly one of stage or stages")
        if self.stages is not None and len(self.stages) == 0:
            raise ValueError("stages must not be empty")
        if self.stage is None and self.stages is None:
            # Backwards compatible default: no stage named means discovery,
            # exactly as before chained runs existed.
            self.stage = "subdomains"
        return self


class JobOut(BaseModel):
    id: int
    program_id: int
    program_name: str
    domain: str
    stages: list[str]
    remaining_stages: list[str] = []
    status: str
    found: int | None = None
    new: int | None = None
    updated: int | None = None
    dropped: int | None = None
    newly_resolved: int | None = None
    no_longer_resolving: int | None = None
    checked: int | None = None
    responded: int | None = None
    error: str | None = None
    warning: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class SubdomainOut(BaseModel):
    id: int
    hostname: str
    sources: list[str]
    ips: list[str]
    cname: str | None
    resolved: bool
    first_seen: datetime
    last_seen: datetime
    last_resolved_at: datetime | None
    dns_checked_at: datetime | None
    is_new: bool


class DataHttpOut(BaseModel):
    """One stored web service attached to an inventory row."""

    port: int
    scheme: str
    url: str
    final_url: str | None = None
    status_code: int | None = None
    title: str | None = None
    tech: list[str]
    wildcard: bool
    stale: bool
    headers: dict = {}
    favicon: str | None = None
    content_length: int | None = None
    redirects_to_sibling: bool = False
    changed: bool = False
    is_new: bool = False
    last_checked_at: datetime | None = None
    tls_subject_dn: str | None = None
    tls_issuer_dn: str | None = None
    tls_sans: list[str] = Field(default_factory=list)
    tls_not_before: datetime | None = None
    tls_not_after: datetime | None = None
    tls_fingerprint_sha256: str | None = None
    tls_self_signed: bool = False
    tls_mismatched: bool = False


class DataPortOut(BaseModel):
    """One open port on one of the host's IPs."""

    ip: str
    port: int
    protocol: str
    is_cdn: bool
    first_seen: datetime
    last_seen: datetime
    last_checked_at: datetime


class DataRowOut(BaseModel):
    """One subdomain with its DNS state and every web service on it.

    The inventory keeps one row per hostname across all programs, so two HTTP
    services on the same host (80 and 443) arrive as a list instead of two
    rows.
    """

    id: int
    program_id: int
    program_name: str
    hostname: str
    sources: list[str]
    ips: list[str]
    cname: str | None = None
    resolved: bool
    dns_checked_at: datetime | None = None
    last_resolved_at: datetime | None = None
    first_seen: datetime
    last_seen: datetime
    is_new: bool = False
    has_unacked_changes: bool = False
    http: list[DataHttpOut]
    ports: list[DataPortOut] = Field(default_factory=list)


class DataCountsOut(BaseModel):
    """Chip counts for the inventory views, under the same search/program."""

    all: int
    live: int
    pending: int


class DnsSummaryOut(BaseModel):
    total: int
    resolved: int
    unresolved: int
    unchecked: int
    newly_resolved: int | None = None
    no_longer_resolving: int | None = None
    last_scan_at: datetime | None = None
    last_resolved_at: datetime | None = None
    last_error: str | None = None


class HttpServiceOut(BaseModel):
    id: int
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
    wildcard: bool
    stale: bool
    redirects_to_sibling: bool
    last_failure_reason: str | None
    changed: bool
    is_new: bool
    first_seen: datetime
    last_seen: datetime
    last_checked_at: datetime
    tls_subject_dn: str | None = None
    tls_issuer_dn: str | None = None
    tls_sans: list[str] = Field(default_factory=list)
    tls_not_before: datetime | None = None
    tls_not_after: datetime | None = None
    tls_fingerprint_sha256: str | None = None
    tls_self_signed: bool = False
    tls_mismatched: bool = False


class DataServiceOut(HttpServiceOut):
    """One HTTP service row in the cross-program services search view."""

    program_id: int
    program_name: str


class ChangeOut(BaseModel):
    """One row of the change-tracking event log for a program."""

    id: int
    program_id: int
    domain: str
    hostname: str
    entity_type: str
    entity_id: int | None
    kind: str
    old_value: dict | list | str | int | None = None
    new_value: dict | list | str | int | None = None
    job_id: int | None
    detected_at: datetime
    acknowledged_at: datetime | None


class ChangeListOut(BaseModel):
    items: list[ChangeOut]
    next_cursor: str | None = None


class ChangeCountsOut(BaseModel):
    """Unacknowledged event counts for the last 7 days, grouped by kind."""

    total: int
    by_kind: dict[str, int]


class ChangeAckIn(BaseModel):
    """Acknowledge specific events, or all unacknowledged (ids omitted)."""

    ids: list[int] | None = Field(default=None, max_length=1000)
    domain: str | None = Field(default=None, max_length=253)


class ChangeAckOut(BaseModel):
    acknowledged: int


class HttpSummaryOut(BaseModel):
    total: int
    live: int
    stale: int
    wildcard: int
    new: int
    changed: int
    last_job_id: int | None = None
    last_checked: int | None = None
    last_responded: int | None = None
    last_error: str | None = None
    last_scan_at: datetime | None = None
