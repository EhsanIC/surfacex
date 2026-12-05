"""Supported scan stages.

v1 can enumerate subdomains. Requesting more stages is reported in
``raw.unsupported_stages``; only a job with no supported stage fails.
"""

SUPPORTED_STAGES = {"subdomains"}
