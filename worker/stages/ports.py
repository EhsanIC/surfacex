"""Ports stage: scan eligible IPs with naabu and build the results payload.

Two gates guard this stage. The per-program authorization is enforced by the
API (queue-time and again at ingest); the worker's global ``PORTS_ENABLED``
kill-switch is enforced here, first, and completes the job as ``blocked``
with a message naming the gate — the API then lets a chain continue to HTTP
instead of stopping on a configuration block. A naabu failure completes the
job as ``error`` with no entries, mirroring the DNS stage, so no IP counts
as checked and no host changes state.
"""

import logging

from naabu_runner import DEFAULT_PROFILE, NaabuError

logger = logging.getLogger(__name__)

STAGE_NAME = "ports"

MAX_ERROR_LENGTH = 500
BLOCKED_MESSAGE = (
    "Ports stage is disabled on this worker (PORTS_ENABLED=false); "
    "set PORTS_ENABLED=true in worker/.env to scan ports"
)


def _summary(domain, profile, status, **extra):
    raw = {"status": status, "domain": domain, "profile": profile}
    raw.update(extra)
    return raw


def run(domain: str, ips: list[str], profile: str, runner, *, enabled: bool = True) -> dict:
    """Run the ports stage and return a ready-to-post results body.

    ``runner`` is a ``NaabuRunner`` (or None when disabled). ``ips`` are the
    unique eligible IPs from the API; every scanned IP is reported back in
    ``raw.ports.checked_ips`` even when it has no open ports.
    """
    profile = profile or DEFAULT_PROFILE

    if not enabled:
        logger.warning("ports job for %s blocked: PORTS_ENABLED=false", domain)
        return {
            "stages_ran": [STAGE_NAME],
            "ports": [],
            "raw": {
                "ports": _summary(
                    domain,
                    profile,
                    "blocked",
                    error=BLOCKED_MESSAGE,
                    completed=False,
                    checked_ips=[],
                    checked=0,
                    open=0,
                )
            },
        }

    try:
        result = runner.scan(ips)
    except NaabuError as exc:
        message = str(exc)[:MAX_ERROR_LENGTH]
        logger.warning("ports job for %s failed: %s", domain, message)
        return {
            "stages_ran": [STAGE_NAME],
            "ports": [],
            "raw": {
                "ports": _summary(
                    domain,
                    profile,
                    "error",
                    error=message,
                    completed=False,
                    checked_ips=[],
                    checked=0,
                    open=0,
                )
            },
        }

    entries = [
        {
            "ip": hit.ip,
            "port": hit.port,
            "protocol": hit.protocol,
            "is_cdn": hit.ip in result.cdn_ips or hit.is_cdn,
        }
        for hit in result.hits
    ]

    return {
        "stages_ran": [STAGE_NAME],
        "ports": entries,
        "raw": {
            "ports": _summary(
                domain,
                profile,
                "ok",
                completed=result.completed,
                checked_ips=list(result.ips),
                checked=len(result.ips),
                open=len(entries),
                cdn_ips=sorted(result.cdn_ips),
                cdn=len(result.cdn_ips),
                invalid_ips=result.invalid_ips,
                truncated_ips=result.truncated_ips,
                malformed_lines=result.malformed_lines,
            )
        },
    }


__all__ = ["STAGE_NAME", "run"]
