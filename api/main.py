"""SurfaceX API: app assembly."""

from fastapi import FastAPI

from middleware import worker_auth_middleware
from routers import worker

app = FastAPI(title="SurfaceX API", version="0.1.0")
app.middleware("http")(worker_auth_middleware)
app.include_router(worker.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
