"""Minimal SurfaceX API client with retries and backoff.

The token is attached to every request but never logged. Non-retryable
statuses fail immediately; 429 and 5xx are retried with Retry-After and jitter.
"""

import logging
import random
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """A request failed after retries or with a non-retryable status."""


class NotFound(ApiError):
    """The API returned 404."""


class Conflict(ApiError):
    """The API returned 409."""


def _retry_after(response) -> float | None:
    """Seconds to wait from a Retry-After header, if present and valid."""
    value = response.headers.get("Retry-After")
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


class ApiClient:
    def __init__(
        self,
        api_url: str,
        token: str,
        *,
        timeout: float = 30.0,
        retry_attempts: int = 3,
        retry_max_seconds: float = 30.0,
        sleep=time.sleep,
        rng=None,
        session=None,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.retry_attempts = max(1, retry_attempts)
        self.retry_max_seconds = retry_max_seconds
        self._sleep = sleep
        self._random = rng or random.Random()
        self._session = session or requests.Session()

    def next_job(self) -> dict | None:
        """Claim a job, or return None when the queue is empty."""
        response = self._request("GET", "/worker/jobs/next")
        if response.status_code == 204:
            return None
        return response.json()

    def heartbeat(self, job_id: int, worker_id: str) -> dict:
        """Renew the lease on a claimed job.

        ``Conflict`` (the job was reclaimed by another worker) and
        ``NotFound`` (already finished) propagate so the caller can stop
        renewing; transient failures raise ``ApiError`` after retries and
        are safe to retry on the next tick.
        """
        response = self._request(
            "POST",
            f"/worker/jobs/{job_id}/heartbeat",
            json={"worker_id": worker_id},
        )
        return response.json() or {}

    def get_job_hostnames(self, job_id: int) -> list[str]:
        """Hostnames for a running DNS or HTTP job's domain."""
        response = self._request("GET", f"/worker/jobs/{job_id}/hostnames")
        return list(response.json().get("hostnames", []))

    def get_job_ips(self, job_id: int) -> dict:
        """Eligible IPs and port profile for a running ports job."""
        response = self._request("GET", f"/worker/jobs/{job_id}/ips")
        return response.json()

    def post_results(self, job_id: int, payload: dict) -> dict:
        """Post results. A 409 means this worker no longer owns the job."""
        try:
            response = self._request(
                "POST", f"/worker/jobs/{job_id}/results", json=payload
            )
        except Conflict:
            logger.warning(
                "job %s is no longer running for this worker; ignoring results",
                job_id,
            )
            return {}
        return response.json()

    def post_fail(self, job_id: int, error: str) -> None:
        """Report a failed job. A 404 means it is already not running."""
        try:
            self._request(
                "POST",
                f"/worker/jobs/{job_id}/fail",
                json={"error": error[:2000]},
            )
        except NotFound:
            logger.warning(
                "job %s is no longer running; skipping fail report", job_id
            )

    def _request(self, method: str, path: str, **kwargs):
        url = self.api_url + path
        headers = {"x-worker-token": self.token}
        last_error: ApiError | None = None

        for attempt in range(self.retry_attempts):
            try:
                response = self._session.request(
                    method, url, timeout=self.timeout, headers=headers, **kwargs
                )
            except requests.RequestException as exc:
                last_error = ApiError(
                    f"{method} {path} failed: {type(exc).__name__}"
                )
                if attempt + 1 >= self.retry_attempts:
                    raise last_error from exc
                self._sleep(self._backoff(attempt))
                continue

            status = response.status_code
            if status in (200, 201, 204):
                return response
            if status == 401:
                raise ApiError("worker token rejected (401)")
            if status == 409:
                raise Conflict(f"{method} {path} -> 409")
            if status == 404:
                raise NotFound(f"{method} {path} -> 404")
            if status == 429 or status >= 500:
                last_error = ApiError(f"{method} {path} -> HTTP {status}")
                if attempt + 1 >= self.retry_attempts:
                    raise last_error
                wait = _retry_after(response)
                if wait is None:
                    wait = self._backoff(attempt)
                self._sleep(min(wait, self.retry_max_seconds))
                continue
            raise ApiError(f"{method} {path} -> HTTP {status}")

        raise last_error or ApiError(f"{method} {path} failed")

    def _backoff(self, attempt: int) -> float:
        jitter = self._random.uniform(0, 0.5)
        return min(self.retry_max_seconds, (2**attempt) + jitter)
