"""SurfaceX API: app assembly."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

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


def _allowed_origins() -> list[str]:
    """Exact CORS origins from ALLOWED_ORIGINS; a wildcard is dropped.

    ``allow_credentials=True`` must never combine with ``*`` (browsers reject
    it and it would expose credentialed responses to any site). Origins are
    matched verbatim after stripping a trailing slash, which is a common
    copy-paste from a dashboard URL.
    """
    origins = [
        origin.strip().rstrip("/")
        for origin in setting("ALLOWED_ORIGINS").split(",")
        if origin.strip()
    ]
    if "*" in origins:
        logging.getLogger(__name__).warning(
            "ALLOWED_ORIGINS contains '*'; ignoring the wildcard "
            "(credentialed CORS requires exact origins)"
        )
        origins = [origin for origin in origins if origin != "*"]
    return origins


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
