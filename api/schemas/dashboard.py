"""Pydantic models for the dashboard: programs, jobs, and subdomains."""

from datetime import datetime

from pydantic import BaseModel, Field


class ProgramIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    scope: list[str] = Field(min_length=1)


class ProgramOut(BaseModel):
    id: int
    name: str
    scope: list[str]
    enabled_stages: list[str]
    created_at: datetime


class ProgramScopeIn(BaseModel):
    """Full scope replacement from the program page (one domain per line)."""

    domains: list[str] = Field(min_length=1)


class JobIn(BaseModel):
    program_id: int
    domain: str | None = None


class JobOut(BaseModel):
    id: int
    program_id: int
    program_name: str
    domain: str
    stages: list[str]
    status: str
    found: int | None = None
    new: int | None = None
    updated: int | None = None
    dropped: int | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class SubdomainOut(BaseModel):
    id: int
    hostname: str
    sources: list[str]
    first_seen: datetime
    last_seen: datetime
    is_new: bool
