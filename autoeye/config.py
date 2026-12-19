"""Explicit .env.autoeye loading. Secrets stay in the process environment only."""

import os
from pathlib import Path

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = REPO_ROOT / ".env.autoeye"


def load_env(path: Path = ENV_FILE) -> None:
    """Merge .env.autoeye into os.environ without overriding values already set."""
    if not path.exists():
        return
    for key, value in dotenv_values(path).items():
        if value is not None and key not in os.environ:
            os.environ[key] = value


def get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def get_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def get_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def root() -> Path:
    return Path(get("AE_ROOT", str(REPO_ROOT / ".autoeye"))).resolve()
