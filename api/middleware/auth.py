"""HTTP middleware enforcing the worker token on every /jobs route.

The check is timing-safe and lives here so the endpoints stay clean and any
future /jobs/... route is protected automatically. Other paths (health,
docs) pass through untouched.
"""

import secrets

from fastapi import Request
from fastapi.responses import JSONResponse

from db.settings import setting

WORKER_TOKEN = setting("WORKER_TOKEN")


async def worker_auth_middleware(request: Request, call_next):
    """Token-check every /jobs request; other paths stay open."""
    if request.url.path.startswith("/jobs"):
        if not WORKER_TOKEN:
            return JSONResponse(
                status_code=500, content={"detail": "WORKER_TOKEN is not configured"}
            )
        token = request.headers.get("x-worker-token", "")
        if not secrets.compare_digest(token, WORKER_TOKEN):
            return JSONResponse(
                status_code=401, content={"detail": "invalid worker token"}
            )
    return await call_next(request)
