"""Pydantic request/response models, re-exported per resource module."""

from .auth import LoginIn
from .dashboard import (
    DnsSummaryOut,
    JobIn,
    JobOut,
    ProgramIn,
    ProgramOut,
    ProgramScopeIn,
    SubdomainOut,
)
from .worker import DnsResultIn, FailIn, ResultsIn, SubdomainIn

__all__ = [
    "DnsResultIn",
    "DnsSummaryOut",
    "FailIn",
    "JobIn",
    "JobOut",
    "LoginIn",
    "ProgramIn",
    "ProgramOut",
    "ProgramScopeIn",
    "ResultsIn",
    "SubdomainIn",
    "SubdomainOut",
]
