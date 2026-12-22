from __future__ import annotations

import contextvars
import os
import re

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
PROFILES_DIR = os.path.join(DATA_DIR, "profiles")
LEGACY_DB_PATH = os.path.join(DATA_DIR, "portfolio.db")

CURRENT_PROFILE_ID: contextvars.ContextVar[str] = contextvars.ContextVar("profile_id", default="default")


def sanitize_profile_id(raw: str | None) -> str:
    if not raw:
        return "default"
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", str(raw).strip())[:48]
    return cleaned if cleaned else "default"


def get_active_profile_id() -> str:
    return sanitize_profile_id(CURRENT_PROFILE_ID.get())


def get_profile_db_path(profile_id: str | None = None) -> str:
    pid = sanitize_profile_id(profile_id) if profile_id is not None else get_active_profile_id()
    if pid == "default":
        os.makedirs(DATA_DIR, exist_ok=True)
        return LEGACY_DB_PATH
    os.makedirs(PROFILES_DIR, exist_ok=True)
    return os.path.join(PROFILES_DIR, f"{pid}.db")
