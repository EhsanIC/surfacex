"""Dashboard login for the single admin user from the environment."""

from fastapi import APIRouter, Depends, HTTPException, Request

from schemas import LoginIn
from services import rate_limit
from services.auth import ADMIN_USERNAME, require_admin, verify_credentials

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login")
def login(payload: LoginIn, request: Request) -> dict:
    """Check the admin credentials and start a session cookie."""
    key = _client_key(request)
    if rate_limit.too_many_failures(key):
        raise HTTPException(status_code=429, detail="too many login attempts")

    if not verify_credentials(payload.username, payload.password):
        rate_limit.record_failure(key)
        raise HTTPException(status_code=401, detail="invalid credentials")

    rate_limit.clear(key)
    request.session.clear()
    request.session["admin"] = True
    request.session["username"] = payload.username
    return {"ok": True}


@router.get("/me", dependencies=[Depends(require_admin)])
def me(request: Request) -> dict:
    """Return the current dashboard identity, or 401 when logged out."""
    return {
        "ok": True,
        "username": request.session.get("username") or ADMIN_USERNAME or "demo",
    }


@router.post("/logout")
def logout(request: Request) -> dict:
    """Clear the dashboard session cookie. Safe to call when logged out."""
    request.session.clear()
    return {"ok": True}
