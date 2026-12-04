"""SurfaceX API: app assembly."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from db.settings import setting
from routers import auth, dashboard, worker

app = FastAPI(title="SurfaceX API", version="0.1.0")

_secure_cookie = setting("SESSION_COOKIE_SECURE").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
app.add_middleware(
    SessionMiddleware,
    secret_key=setting("SESSION_SECRET", required=True),
    same_site="lax",
    https_only=_secure_cookie,
)

_origins = [o.strip() for o in setting("ALLOWED_ORIGINS").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Worker and dashboard routers (default-deny at the router level).
app.include_router(worker.router)
app.include_router(auth.router)
app.include_router(dashboard.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
