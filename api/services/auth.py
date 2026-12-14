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

# Optional local-only account for showing the dashboard UI. It is disabled
# unless DEMO_MODE is explicitly on and never replaces the real admin check.
DEMO_MODE = setting("DEMO_MODE").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
DEMO_USERNAME = setting("DEMO_USERNAME")
DEMO_PASSWORD = setting("DEMO_PASSWORD")

# Portfolio-demo mode: the dashboard is public and the admin session check
# is bypassed, so recruiters can click through without credentials. This is
# ONLY for deployments whose database contains sample data (see DEPLOY.md);
# it never weakens worker-token auth, and turning it off restores the login
# gate with no code change.
PUBLIC_DEMO_MODE = setting("PUBLIC_DEMO_MODE").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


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
    """Require a logged-in dashboard admin session (unless demo mode)."""
    if PUBLIC_DEMO_MODE:
        return
    if not request.session.get("admin"):
        raise HTTPException(status_code=401, detail="admin login required")


def _matches(
    username: str,
    password: str,
    expected_username: str,
    expected_password: str,
) -> bool:
    """Timing-safe credentials check that rejects missing configuration."""
    if not expected_username or not expected_password:
        return False
    return secrets.compare_digest(
        username, expected_username
    ) & secrets.compare_digest(password, expected_password)


def verify_credentials(username: str, password: str) -> bool:
    """Check the real admin, plus the optional local demo account."""
    admin_ok = _matches(
        username, password, ADMIN_USERNAME, ADMIN_PASSWORD
    )
    demo_ok = DEMO_MODE and _matches(
        username, password, DEMO_USERNAME, DEMO_PASSWORD
    )
    return admin_ok or demo_ok
