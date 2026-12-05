"""SurfaceX worker: poll the API, run enabled sources, post results.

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
from logging_setup import configure
from sources import enabled_sources
from stages import SUPPORTED_STAGES
from stages.subdomains import AllSourcesFailed, run as run_subdomains_stage

logger = logging.getLogger(__name__)

_BACKOFF_CAP_SECONDS = 60.0


def process_job(client: ApiClient, job: dict, settings: Settings, sources, *, sleep=time.sleep) -> None:
    """Run one claimed job and report the outcome to the API."""
    job_id = job.get("id")
    domain = job.get("domain") or ""
    requested = list(job.get("stages") or [])
    supported = [stage for stage in requested if stage in SUPPORTED_STAGES]

    if not supported:
        detail = ", ".join(requested) or "none"
        logger.warning("job %s requests no supported stage (%s)", job_id, detail)
        client.post_fail(job_id, f"unsupported stages: {detail}")
        return

    started = time.monotonic()
    try:
        payload = run_subdomains_stage(
            domain,
            sources,
            timeout=settings.source_timeout,
            delay=settings.source_delay,
            sleep=sleep,
            requested_stages=requested,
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
    elapsed = int((time.monotonic() - started) * 1000)
    source_counts = {
        name: summary["count"]
        for name, summary in payload["raw"]["sources"].items()
    }
    logger.info(
        "job %s domain=%s sources=%s api=%s duration_ms=%d",
        job_id,
        domain,
        source_counts,
        counts or "not-owner",
        elapsed,
    )


def run_forever(
    client: ApiClient,
    settings: Settings,
    sources,
    *,
    sleep=time.sleep,
    once: bool = False,
    should_stop=None,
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

        process_job(client, job, settings, sources, sleep=sleep)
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

    try:
        sources = enabled_sources(
            settings.enabled_sources,
            crtsh_base_url=settings.crtsh_base_url,
            crtsh_max_bytes=settings.crtsh_max_bytes,
            source_retry_attempts=settings.source_retry_attempts,
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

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
        settings.enabled_sources,
        args.once,
    )
    run_forever(
        client,
        settings,
        sources,
        once=args.once,
        should_stop=lambda: stop["flag"],
    )
    logger.info("worker stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
