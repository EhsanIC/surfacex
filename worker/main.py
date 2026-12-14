"""SurfaceX worker: poll the API, run one scan stage, post results.

A job carries exactly one stage. Discovery and DNS are separate queue entries,
and the API never chains one from the other; the worker only runs the stage
named on the job it claimed.

Run ``python main.py`` forever, or ``python main.py --once`` to claim at most
one job for a smoke test.
"""

import argparse
import logging
import signal
import sys
import time

from client import ApiClient, ApiError
from config import Settings
from dnsx import DnsxRunner
from httpx_runner import HttpxError, HttpxRunner
from logging_setup import configure
from naabu_runner import NaabuError, NaabuRunner
from sources import build_sources
from stages import SUPPORTED_STAGES
from stages.dns import run as run_dns_stage
from stages.http import run as run_http_stage
from stages.ports import run as run_ports_stage
from stages.subdomains import AllSourcesFailed, run as run_subdomains_stage

logger = logging.getLogger(__name__)

_BACKOFF_CAP_SECONDS = 60.0


def _check_stage(job_id, requested: list[str]) -> str | None:
    """The one supported stage this job asks for, or None after failing it."""
    supported = [stage for stage in requested if stage in SUPPORTED_STAGES]
    if not supported:
        detail = ", ".join(requested) or "none"
        logger.warning("job %s requests no supported stage (%s)", job_id, detail)
        return None
    if len(supported) > 1:
        detail = ", ".join(supported)
        logger.warning("job %s requests more than one stage (%s)", job_id, detail)
        return None
    return supported[0]


def process_job(
    client: ApiClient,
    job: dict,
    settings: Settings,
    sources,
    *,
    sleep=time.sleep,
    skipped_sources: dict[str, str] | None = None,
    should_stop=None,
) -> None:
    """Run one claimed job and report the outcome to the API."""
    job_id = job.get("id")
    domain = job.get("domain") or ""
    requested = list(job.get("stages") or [])
    stage = _check_stage(job_id, requested)

    if stage is None:
        detail = ", ".join(requested) or "none"
        client.post_fail(job_id, f"unsupported stages: {detail}")
        return

    started = time.monotonic()
    try:
        if stage == "subdomains":
            payload = run_subdomains_stage(
                domain,
                sources,
                timeout=settings.source_timeout,
                delay=settings.source_delay,
                sleep=sleep,
                requested_stages=requested,
                skipped_sources=skipped_sources,
            )
        elif stage == "dns":
            # The API owns the hostname list: a DNS job resolves every stored
            # hostname for the domain, not just the last discovery run.
            hostnames = client.get_job_hostnames(job_id)
            runner = DnsxRunner(
                binary=settings.dnsx_bin,
                resolvers=settings.dnsx_resolvers,
                threads=settings.dnsx_threads,
                rate_limit=settings.dnsx_rate_limit,
                retry=settings.dnsx_retry,
                timeout=settings.dnsx_timeout,
            )
            payload = run_dns_stage(domain, hostnames, runner)
        elif stage == "ports":
            if not settings.ports_enabled:
                # Global kill-switch: complete the job as blocked (not a
                # failure), so a chained run still proceeds to HTTP and the
                # job message names the gate that stopped the scan.
                payload = run_ports_stage(
                    domain, [], "top100", None, enabled=False
                )
            else:
                # The API owns eligibility (recency, profile, scope): the
                # worker scans exactly the unique IPs it is handed, once.
                targets = client.get_job_ips(job_id)
                runner = NaabuRunner(
                    binary=settings.naabu_bin,
                    profile=targets.get("profile") or "top100",
                    scan_type=settings.naabu_scan_type,
                    rate_limit=settings.naabu_rate_limit,
                    threads=settings.naabu_threads,
                    timeout_ms=settings.naabu_timeout_ms,
                    retries=settings.naabu_retries,
                    max_runtime=settings.naabu_max_runtime,
                    max_ips=settings.naabu_max_ips,
                )
                payload = run_ports_stage(
                    domain,
                    list(targets.get("ips") or []),
                    runner.profile,
                    runner,
                )
        elif not settings.httpx_enabled:
            client.post_fail(
                job_id,
                "HTTP stage is disabled on this worker (HTTPX_ENABLED=false)",
            )
            return
        else:
            # HTTP probes only hosts DNS already resolved, so a wildcard or
            # dead name cannot waste the run.
            hostnames = client.get_job_hostnames(job_id)
            runner = HttpxRunner(
                binary=settings.httpx_bin,
                min_version=settings.httpx_min_version,
                ports=settings.httpx_ports,
                threads=settings.httpx_threads,
                rate_limit=settings.httpx_rate_limit,
                timeout=settings.httpx_timeout,
                max_runtime=settings.httpx_max_runtime,
                max_hosts=settings.httpx_max_hosts,
                max_redirects=settings.httpx_max_redirects,
                response_read_bytes=settings.httpx_response_read_bytes,
                # Both gates: worker kill-switch and the program's own
                # tls_enabled flag carried on the job by the API.
                tls_grab=settings.httpx_tls_grab
                and bool(job.get("tls_enabled", True)),
            )
            payload = run_http_stage(
                domain, hostnames, runner, should_stop=should_stop
            )
    except AllSourcesFailed as exc:
        logger.warning("job %s failed: %s", job_id, exc)
        client.post_fail(job_id, str(exc))
        return
    except Exception as exc:  # unexpected worker bug: never leave it running
        logger.exception("job %s crashed", job_id)
        client.post_fail(job_id, f"{type(exc).__name__}: {exc}")
        return

    counts = client.post_results(job_id, payload)
    duration_ms = int((time.monotonic() - started) * 1000)
    if stage == "subdomains":
        source_counts = {
            name: summary["count"]
            for name, summary in payload["raw"]["sources"].items()
        }
        logger.info(
            "job %s domain=%s stage=subdomains sources=%s api=%s duration_ms=%d",
            job_id,
            domain,
            source_counts,
            counts or "not-owner",
            duration_ms,
        )
    elif stage == "dns":
        raw = (payload.get("raw") or {}).get("dns") or {}
        if raw.get("status") == "error":
            logger.info(
                "job %s domain=%s stage=dns status=error api=%s duration_ms=%d",
                job_id,
                domain,
                counts or "not-owner",
                duration_ms,
            )
        else:
            logger.info(
                "job %s domain=%s stage=dns checked=%s resolved=%s api=%s "
                "duration_ms=%d",
                job_id,
                domain,
                raw.get("checked"),
                raw.get("resolved"),
                counts or "not-owner",
                duration_ms,
            )
    elif stage == "ports":
        raw = (payload.get("raw") or {}).get("ports") or {}
        logger.info(
            "job %s domain=%s stage=ports status=%s checked=%s open=%s "
            "api=%s duration_ms=%d",
            job_id,
            domain,
            raw.get("status"),
            raw.get("checked"),
            raw.get("open"),
            counts or "not-owner",
            duration_ms,
        )
    else:
        raw = (payload.get("raw") or {}).get("http") or {}
        if raw.get("status") == "error":
            logger.info(
                "job %s domain=%s stage=http status=error api=%s duration_ms=%d",
                job_id,
                domain,
                counts or "not-owner",
                duration_ms,
            )
        else:
            logger.info(
                "job %s domain=%s stage=http checked=%s responded=%s api=%s "
                "duration_ms=%d",
                job_id,
                domain,
                raw.get("checked"),
                raw.get("responded"),
                counts or "not-owner",
                duration_ms,
            )


def run_forever(
    client: ApiClient,
    settings: Settings,
    sources,
    *,
    sleep=time.sleep,
    once: bool = False,
    should_stop=None,
    skipped_sources: dict[str, str] | None = None,
) -> None:
    """Poll for jobs until ``once`` completes or ``should_stop`` is true."""
    should_stop = should_stop or (lambda: False)
    failures = 0

    while not should_stop():
        try:
            job = client.next_job()
            failures = 0
        except ApiError as exc:
            logger.warning("could not claim a job: %s", exc)
            if once:
                return
            failures += 1
            wait = min(
                settings.error_backoff_seconds * (2 ** (failures - 1)),
                _BACKOFF_CAP_SECONDS,
            )
            sleep(wait)
            continue

        if job is None:
            if once:
                return
            sleep(settings.poll_interval)
            continue

        process_job(
            client,
            job,
            settings,
            sources,
            sleep=sleep,
            skipped_sources=skipped_sources,
            should_stop=should_stop,
        )
        if once:
            return


def _install_signal_handlers(stop: dict) -> None:
    def handler(signum, _frame):
        logger.info(
            "signal %s received; finishing the current job then exiting", signum
        )
        stop["flag"] = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, handler)
        except (AttributeError, OSError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SurfaceX worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="claim at most one job, then exit (smoke testing)",
    )
    args = parser.parse_args(argv)

    settings = Settings()
    configure(settings.log_level)

    # Check the HTTP binary once at startup so a wrong `httpx` (Python's
    # package ships one) is visible before any job claims it.
    try:
        version = HttpxRunner(
            binary=settings.httpx_bin,
            min_version=settings.httpx_min_version,
            ports=settings.httpx_ports,
        ).verify()
        logger.info("httpx ready: %s", version)
    except HttpxError as exc:
        logger.warning("HTTP stage unavailable until fixed: %s", exc)

    # Same idea for naabu, but only when the ports kill-switch is on: with
    # PORTS_ENABLED=false (the default) ports jobs complete as blocked and a
    # missing naabu binary must not warn on every startup.
    if settings.ports_enabled:
        try:
            version = NaabuRunner(binary=settings.naabu_bin).verify()
            logger.info("naabu ready: %s", version)
        except NaabuError as exc:
            logger.warning("Ports stage unavailable until fixed: %s", exc)

    try:
        selection = build_sources(
            settings.enabled_sources,
            source_max_bytes=settings.source_max_bytes,
            wayback_max_bytes=settings.wayback_max_bytes,
            source_retry_attempts=settings.source_retry_attempts,
            crtsh_base_url=settings.crtsh_base_url,
            crtsh_max_bytes=settings.crtsh_max_bytes,
            chaos_api_key=settings.chaos_api_key,
            virustotal_api_key=settings.virustotal_api_key,
            virustotal_limit=settings.virustotal_limit,
            subfinder_bin=settings.subfinder_bin,
            subfinder_timeout=settings.subfinder_timeout,
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    for name, reason in selection.skipped.items():
        logger.warning("source %s skipped: %s", name, reason)
    if not selection.sources and not selection.skipped:
        logger.error("no usable sources; check ENABLED_SOURCES")
        return 2
    if not selection.sources:
        logger.warning(
            "every enabled source is skipped; jobs will fail until a "
            "required setting is provided"
        )

    client = ApiClient(
        settings.api_url,
        settings.worker_token,
        timeout=settings.api_timeout,
        retry_attempts=settings.retry_attempts,
        retry_max_seconds=settings.retry_max_seconds,
    )

    stop = {"flag": False}
    _install_signal_handlers(stop)
    logger.info(
        "worker started: api=%s sources=%s once=%s",
        settings.api_url,
        [source.name for source in selection.sources],
        args.once,
    )
    run_forever(
        client,
        settings,
        selection.sources,
        once=args.once,
        should_stop=lambda: stop["flag"],
        skipped_sources=selection.skipped,
    )
    logger.info("worker stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
