"""Shared settings loader: environment first, then api/.env (CRLF-safe)."""

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent


def setting(name: str, required: bool = False) -> str:
    """Named setting from the environment, falling back to api/.env (CRLF-safe)."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    env_file = APP_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip().rstrip("\r")
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    if required:
        sys.exit(f"{name} not found (set it in the environment or in .env)")
    return ""


def database_url() -> str:
    """DATABASE_URL setting."""
    return setting("DATABASE_URL", required=True)
