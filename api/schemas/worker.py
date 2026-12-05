"""Pydantic request models for the worker endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class SubdomainIn(BaseModel):
    hostname: str
    sources: list[str] = Field(default_factory=lambda: ["unknown"])


class ResultsIn(BaseModel):
    stages_ran: list[str] = Field(default_factory=list)
    subdomains: list[SubdomainIn] = Field(default_factory=list)
    raw: dict[str, Any] | None = None


class FailIn(BaseModel):
    error: str = "unknown error"
