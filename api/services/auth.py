"""Route-level auth: worker token for worker routes, admin session for dashboard.

These run as FastAPI dependencies attached to each router, so a new route
cannot forget its check and the two callers never share an auth scheme.
"""

import secrets

from fastapi import HTTPException, Request

from db.settings import setting

WORKER_TOKEN = setting("WORKER_TOKEN")
ADMIN_USERNAME = setting("ADMIN_USERNAME")
ADMIN_PASSWORD = setting("ADMIN_PASSWORD")


def require_worker(request: Request) -> None:
    """Require the shared worker token in ``x-worker-token``."""
    if not WORKER_TOKEN:
        raise HTTPException(
            status_code=500, detail="WORKER_TOKEN is not configured"
        )
    token = request.headers.get("x-worker-token", "")
    if not secrets.compare_digest(token, WORKER_TOKEN):
        raise HTTPException(status_code=401, detail="invalid worker token")


def require_admin(request: Request) -> None:
    """Require a logged-in dashboard admin session."""
    if not request.session.get("admin"):
        raise HTTPException(status_code=401, detail="admin login required")


def verify_credentials(username: str, password: str) -> bool:
    """Timing-safe check against the single admin user from the environment."""
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        return False
    return secrets.compare_digest(
        username, ADMIN_USERNAME
    ) & secrets.compare_digest(password, ADMIN_PASSWORD)
