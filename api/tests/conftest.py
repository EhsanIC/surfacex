"""Shared fixtures for the SurfaceX API test suite.

The worker tests run against a real Postgres database named by
``TEST_DATABASE_URL``. Pending migrations are applied to it before the app
starts, and its tables are TRUNCATE'd before every test, so that URL must
point at a throwaway database. The suite refuses to run if it looks like the
real database configured in ``.env``.
"""

import os
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = API_DIR.parent

WORKER_TOKEN = "test-token"
# services/auth.py expects the raw token in this header.
AUTH = {"x-worker-token": WORKER_TOKEN}

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "test-password"
SESSION_SECRET = "test-session-secret"
CORS_ALLOWED_ORIGINS = "http://localhost:3000"
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "test-demo-password"


def _env_file_value(path: Path, name: str) -> str | None:
    """Value of ``name`` in an env file, or None when the file/key is absent."""
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().rstrip("\r")
        if line.startswith(f"{name}="):
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                return value
    return None


def _dsn_identity(dsn: str) -> tuple[str, str, str, str] | None:
    """(host, port, dbname, user) for a DSN; None when it cannot be parsed."""
    try:
        from psycopg.conninfo import conninfo_to_dict

        info = conninfo_to_dict(dsn)
    except Exception:
        return None
    return (
        str(info.get("host") or "").lower(),
        str(info.get("port") or 5432),
        str(info.get("dbname") or ""),
        str(info.get("user") or ""),
    )


def _same_database(left: str, right: str) -> bool:
    if left.strip() == right.strip():
        return True
    left_id, right_id = _dsn_identity(left), _dsn_identity(right)
    return left_id is not None and left_id == right_id


@pytest.fixture(autouse=True)
def _reset_login_limiter():
    """Keep the in-memory login limiter from leaking between tests."""
    from services import rate_limit

    rate_limit.reset()
    yield


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The throwaway database URL, after checking it is not the real one."""
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        url = _env_file_value(API_DIR / ".env.test", "TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")

    # db/settings.py reads api/.env; the repo root is checked too in case the
    # layout changes. Never let the truncating tests touch either database.
    for env_file in (API_DIR / ".env", REPO_ROOT / ".env"):
        real = _env_file_value(env_file, "DATABASE_URL")
        if real and _same_database(url, real):
            pytest.exit(
                f"refusing to run: TEST_DATABASE_URL points at the real "
                f"DATABASE_URL in {env_file} (tests TRUNCATE tables)",
                returncode=1,
            )
    return url


def _configure_env(test_database_url: str) -> None:
    """Pin every setting before ``main`` is imported (auth reads them once)."""
    os.environ["DATABASE_URL"] = test_database_url
    os.environ["WORKER_TOKEN"] = WORKER_TOKEN
    os.environ["ADMIN_USERNAME"] = ADMIN_USERNAME
    os.environ["ADMIN_PASSWORD"] = ADMIN_PASSWORD
    os.environ["SESSION_SECRET"] = SESSION_SECRET
    os.environ["CORS_ALLOWED_ORIGINS"] = CORS_ALLOWED_ORIGINS
    # Keep a demo account from a local api/.env out of the test run. Tests that
    # exercise it opt in by monkeypatching services.auth.DEMO_MODE.
    os.environ["DEMO_MODE"] = "false"
    # Same for the public portfolio-demo bypass: a local api/.env used to run
    # the demo deployment must not turn the whole test suite anonymous.
    os.environ["PUBLIC_DEMO_MODE"] = "false"
    os.environ["DEMO_USERNAME"] = DEMO_USERNAME
    os.environ["DEMO_PASSWORD"] = DEMO_PASSWORD


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> str:
    """Apply pending migrations before the app or any test touches the DB.

    ``python db/migrate.py`` targets DATABASE_URL, so a throwaway test
    database can silently keep an old schema (for example the pre-0007
    one-active-job-per-domain index). Migrating it here keeps tests honest.
    """
    from db.migrate import apply_migrations

    apply_migrations(test_database_url)
    return test_database_url


@pytest.fixture(scope="session")
def client(migrated_database: str):
    """TestClient for the app, with settings pinned to the test database."""
    _configure_env(migrated_database)

    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def anon_client(migrated_database: str):
    """A separate client with no session cookie, for auth checks."""
    _configure_env(migrated_database)

    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin(client):
    """The shared client, logged in as the single admin."""
    response = client.post(
        "/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


@pytest.fixture(scope="session")
def auth() -> dict[str, str]:
    """Headers carrying a valid worker token."""
    return dict(AUTH)


@pytest.fixture()
def db(migrated_database: str):
    """Autocommit connection with empty programs/jobs/subdomains tables."""
    import psycopg

    conn = psycopg.connect(migrated_database, autocommit=True)
    conn.execute("TRUNCATE subdomains, jobs, programs RESTART IDENTITY CASCADE")
    yield conn
    conn.close()
