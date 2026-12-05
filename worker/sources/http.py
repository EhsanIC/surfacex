"""Shared HTTP helper for source modules.

Every source gets the same politeness rules: one shared User-Agent, encoded
params, streaming with a byte cap, and one retry only on timeout, 429, or 5xx.
Sources never sleep; the runner paces the queue.
"""

import requests

from .base import SourceError

USER_AGENT = "surfacex-worker/0.1"
RETRY_STATUS = {429, 500, 502, 503, 504}
_CHUNK_SIZE = 64 * 1024

__all__ = ["USER_AGENT", "RETRY_STATUS", "SourceError", "get_bytes"]


def get_bytes(
    url: str,
    *,
    params=None,
    headers: dict | None = None,
    timeout: float,
    max_bytes: int,
    retry_attempts: int = 1,
    session=None,
) -> bytes:
    """Fetch a URL and return its body, enforcing the shared source rules."""
    client = session or requests
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)

    attempts = 1 + max(0, int(retry_attempts))
    last_error: SourceError | None = None

    for attempt in range(attempts):
        response = None
        try:
            response = client.get(
                url,
                params=params,
                timeout=timeout,
                headers=request_headers,
                stream=True,
            )
            status = response.status_code
            if status in RETRY_STATUS and attempt + 1 < attempts:
                last_error = SourceError(f"HTTP {status}")
                continue
            if status >= 400:
                raise SourceError(f"HTTP {status}")

            body = bytearray()
            for chunk in response.iter_content(_CHUNK_SIZE):
                if not chunk:
                    continue
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise SourceError(
                        f"response larger than {max_bytes} bytes"
                    )
            return bytes(body)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = SourceError(
                f"request failed: {type(exc).__name__}"
            )
            if attempt + 1 >= attempts:
                raise last_error from exc
        except requests.RequestException as exc:
            raise SourceError(
                f"request failed: {type(exc).__name__}"
            ) from exc
        finally:
            if response is not None:
                response.close()

    raise last_error or SourceError("request failed")
