"""SurfaceX API: app assembly."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from db import close_pool, open_pool
from db.settings import setting
from middleware.body_limit import BodyLimitMiddleware
from middleware.security_headers import SecurityHeadersMiddleware
from middleware.timing import TimingMiddleware
from routers import auth, dashboard, worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def _bool_setting(name: str, default: bool = False) -> bool:
    raw = setting(name).strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _parse_cors_allowed_origins(raw: str) -> list[str]:
    """Parse ``CORS_ALLOWED_ORIGINS`` into an exact-match allowlist.

    Comma-separated origins (scheme + host + port). Whitespace and empty
    entries are ignored and a trailing slash is stripped (a common
    copy-paste from a dashboard URL). Missing/empty config denies every
    cross-origin browser request. Wildcards and malformed entries (no
    http/https scheme, a path/query/fragment, userinfo, a bad port) are
    startup errors, not silently dropped.

    CORS is a browser policy only — it is **not** a security control for
    non-browser clients: curl and the worker ignore it entirely, and the
    worker routes keep requiring the worker token regardless of origins.
    """
    origins: list[str] = []
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue

        def invalid(reason: str) -> ValueError:
            return ValueError(
                f"CORS_ALLOWED_ORIGINS entry {entry!r} is invalid: {reason}. "
                "Expected exact origins like "
                "'http://localhost:3000,https://app.example.com'."
            )

        if "*" in entry:
            raise invalid("wildcards are not supported")
        candidate = entry.rstrip("/")
        if any(ch.isspace() for ch in candidate):
            raise invalid("contains whitespace")
        parsed = urlparse(candidate)
        scheme = parsed.scheme.lower()
        if scheme not in ("http", "https"):
            raise invalid("scheme must be http or https")
        if parsed.path or parsed.params or parsed.query or parsed.fragment:
            raise invalid(
                "must be an origin (scheme + host + port) with no path, "
                "query, or fragment"
            )
        if parsed.username or parsed.password:
            raise invalid("must not contain user information")
        if not parsed.hostname:
            raise invalid("missing host")
        try:
            port = parsed.port
        except ValueError:
            raise invalid("invalid port") from None
        host = parsed.hostname.lower()
        if ":" in host:  # IPv6 literal: hostname strips the brackets.
            host = f"[{host}]"
        default_port = 80 if scheme == "http" else 443
        netloc = host if port is None or port == default_port else f"{host}:{port}"
        origins.append(f"{scheme}://{netloc}")
    return origins


def _cors_allow_methods(demo_mode: bool) -> list[str]:
    """Methods allowed for cross-origin browser calls.

    The dashboard's browser client (``lib/api.ts``) uses GET/POST/PUT/
    DELETE. While the DEMO_MODE demo login is on, cross-origin calls are
    read-only: GET/HEAD/OPTIONS only, so preflights refuse writes.
    """
    if demo_mode:
        return ["GET", "HEAD", "OPTIONS"]
    return ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Open the shared DB pool once, close it on shutdown."""
    open_pool()
    try:
        yield
    finally:
        close_pool()


# Interactive docs expose the full API schema unauthenticated, so they are
# opt-in for local development only (API_DOCS_ENABLED=true). Production
# deployments leave them off (see DEPLOY.md).
_docs_enabled = _bool_setting("API_DOCS_ENABLED")
app = FastAPI(
    title="SurfaceX API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)

_secure_cookie = _bool_setting("SESSION_COOKIE_SECURE")
app.add_middleware(
    SessionMiddleware,
    secret_key=setting("SESSION_SECRET", required=True),
    # 7 days: long enough for a working week of dashboard sessions, short
    # enough that a leaked cookie (signed only by SESSION_SECRET) ages out.
    max_age=7 * 24 * 60 * 60,
    same_site="lax",
    https_only=_secure_cookie,
)

# CORS is deny-by-default exact-origin matching (see
# _parse_cors_allowed_origins). Credentials stay off: the dashboard browser
# only ever calls the same-origin /api/backend rewrite (the session cookie
# is first-party through Vercel), never the API cross-origin with cookies,
# so Access-Control-Allow-Credentials is neither needed nor emitted.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_allowed_origins(setting("CORS_ALLOWED_ORIGINS")),
    allow_credentials=False,
    allow_methods=_cors_allow_methods(_bool_setting("DEMO_MODE")),
    allow_headers=["Content-Type"],
    max_age=600,
)

# Middleware added later wraps earlier ones, so execution order is:
# ProxyHeaders (outermost, when enabled) -> Timing -> SecurityHeaders ->
# BodyLimit -> CORS -> Session -> router.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(TimingMiddleware)

# Only behind a trusted reverse proxy (Render): rewrites scheme/host/client
# from X-Forwarded-* headers. Never enable when the API is directly exposed,
# or any client could spoof its address (login rate limiting keys on it).
if _bool_setting("TRUST_PROXY_HEADERS"):
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

# Worker and dashboard routers (default-deny at the router level).
app.include_router(worker.router)
app.include_router(auth.router)
app.include_router(dashboard.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
