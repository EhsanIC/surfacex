"""Supported scan stages.

A job runs exactly one stage: subdomain discovery, DNS resolution, port
scanning, or HTTP probing. The queue selects which one; chaining is
deliberate and ordered by the API.
"""

SUPPORTED_STAGES = {"subdomains", "dns", "ports", "http"}
