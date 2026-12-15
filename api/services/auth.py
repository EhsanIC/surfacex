"""Worker authentication: a shared token on every worker route.

The dashboard panel is public (portfolio/sample-data demo). Only workers prove
their identity, with the long random token sent in ``x-worker-token``.
"""

import secrets

from fastapi import HTTPException, Request

from db.settings import setting

WORKER_TOKEN = setting("WORKER_TOKEN")


def require_worker(request: Request) -> None:
    """Require the shared worker token in ``x-worker-token``."""
    if not WORKER_TOKEN:
        raise HTTPException(
            status_code=500, detail="WORKER_TOKEN is not configured"
        )
    token = request.headers.get("x-worker-token", "")
    if not secrets.compare_digest(token, WORKER_TOKEN):
        raise HTTPException(status_code=401, detail="invalid worker token")
