"""HTTP stage: probe resolved hostnames and build the results payload.

An httpx failure is not a job failure. The stage returns an empty ``http`` list
plus a ``raw.http`` error summary, so the API can complete the job without
touching any stored service state.
"""

import logging

from httpx_runner import HttpxError

logger = logging.getLogger(__name__)

STAGE_NAME = "http"

MAX_ERROR_LENGTH = 500


def _entry(service) -> dict:
    tls = getattr(service, "tls", None)
    entry = {
        "hostname": service.hostname,
        "port": service.port,
        "scheme": service.scheme,
        "url": service.url,
        "final_url": service.final_url,
        "status_code": service.status_code,
        "title": service.title,
        "tech": list(service.tech),
        "headers": dict(service.headers),
        "favicon": service.favicon,
        "body_hash": service.body_hash,
        "content_length": service.content_length,
    }
    if tls is not None:
        entry["tls"] = {
            "subject_dn": tls.subject_dn,
            "issuer_dn": tls.issuer_dn,
            "sans": list(tls.sans),
            "not_before": tls.not_before,
            "not_after": tls.not_after,
            "fingerprint_sha256": tls.fingerprint_sha256,
            "self_signed": bool(tls.self_signed),
            "mismatched": bool(tls.mismatched),
        }
    return entry


def run(domain: str, hostnames: list[str], runner, *, should_stop=None) -> dict:
    """Run httpx and return a ready-to-post HTTP results body.

    ``runner`` is an ``HttpxRunner``. Only reachable services are emitted; the
    checked/responded counts travel in ``raw.http`` so the API can report how
    many hosts were tried and how many answered.
    """
    try:
        result = runner.enumerate(hostnames, domain, should_stop=should_stop)
    except HttpxError as exc:
        message = str(exc)[:MAX_ERROR_LENGTH]
        logger.warning("httpx failed for %s: %s", domain, message)
        return {
            "stages_ran": [STAGE_NAME],
            "http": [],
            "raw": {
                "http": {
                    "status": "error",
                    "completed": False,
                    "error": message,
                }
            },
        }

    entries = [_entry(service) for service in result.services.values()]
    entries.sort(key=lambda item: (item["hostname"], item["port"]))

    return {
        "stages_ran": [STAGE_NAME],
        "http": entries,
        "raw": {
            "http": {
                "status": "ok",
                "completed": True,
                "domain": domain,
                "ports": list(getattr(runner, "ports", []) or []),
                "checked": len(result.hostnames),
                "responded": len(entries),
                "no_response": len(result.hostnames) - len(entries),
                "checked_hostnames": list(result.hostnames),
                "invalid_hostnames": result.invalid_hostnames,
                "out_of_domain": result.out_of_domain,
                "malformed_lines": result.malformed_lines,
                "truncated_hosts": result.truncated_hosts,
            }
        },
    }


__all__ = ["STAGE_NAME", "run"]
