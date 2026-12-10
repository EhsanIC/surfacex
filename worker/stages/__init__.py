"""Supported scan stages.

A job runs exactly one stage: subdomain discovery or DNS resolution. The queue
selects which one; chaining is deliberately not automatic.
"""

SUPPORTED_STAGES = {"subdomains", "dns"}
