"""DNS stage: resolve every stored hostname and build the results payload.

A dnsx failure is not a job failure. The stage returns an empty ``dns`` list
plus a ``raw.dns`` error summary, so the API can complete the job without
touching any host's DNS state.
"""

import logging

from dnsx import DnsxError

logger = logging.getLogger(__name__)

STAGE_NAME = "dns"

MAX_ERROR_LENGTH = 500


def _entry(hostname: str, record) -> dict:
    return {
        "hostname": hostname,
        "resolved": True,
        "ips": list(record.ips),
        "cname": record.cname,
    }


def run(domain: str, hostnames: list[str], runner) -> dict:
    """Run dnsx and return a ready-to-post DNS results body.

    ``runner`` is a ``DnsxRunner``. Every accepted hostname produces exactly one
    entry: hosts with no dnsx output are emitted as ``resolved=False``.
    """
    try:
        result = runner.resolve(hostnames, domain)
    except DnsxError as exc:
        message = str(exc)[:MAX_ERROR_LENGTH]
        logger.warning("dnsx failed for %s: %s", domain, message)
        return {
            "stages_ran": [STAGE_NAME],
            "dns": [],
            "raw": {
                "dns": {
                    "status": "error",
                    "error": message,
                }
            },
        }

    entries: list[dict] = []
    resolved_count = 0
    for hostname in result.hostnames:
        record = result.records.get(hostname)
        if record is not None and record.resolved:
            entries.append(_entry(hostname, record))
            resolved_count += 1
        else:
            # No output means NXDOMAIN, a wildcard-filtered name, or a failed
            # lookup. Keep the host in the payload so the API can mark it
            # checked-but-unresolved without deleting it or erasing old answers.
            entries.append(
                {
                    "hostname": hostname,
                    "resolved": False,
                    "ips": [],
                    "cname": None,
                }
            )

    return {
        "stages_ran": [STAGE_NAME],
        "dns": entries,
        "raw": {
            "dns": {
                "status": "ok",
                "domain": domain,
                "checked": len(result.hostnames),
                "resolved": resolved_count,
                "unresolved": len(result.hostnames) - resolved_count,
                "invalid_hostnames": result.invalid_hostnames,
                "out_of_domain": result.out_of_domain,
                "malformed_lines": result.malformed_lines,
            }
        },
    }


__all__ = ["STAGE_NAME", "run"]
