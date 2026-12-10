"""Supported scan stages.

A job runs exactly one stage: subdomain discovery, DNS resolution, or HTTP
probing. The queue selects which one; chaining is deliberately not automatic.
"""

SUPPORTED_STAGES = {"subdomains", "dns", "http"}
