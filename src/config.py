"""Configuration and environment variable helpers for SmartMate AI Agent."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# Load .env from project root without overwriting already-set system env vars.
load_dotenv(dotenv_path=ENV_FILE, override=False)

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "smartmate.db"
MAX_UPLOAD_SIZE_MB = 15
# Keep prompt payload well within Google Gemini API Free Tier token limits.
MAX_PROMPT_CHARS = 24000


def get_api_key(override_key: str | None = None) -> str:
    """Return the existing Gemini API key from override, environment, or Streamlit secrets."""
    if override_key and override_key.strip():
        return override_key.strip()

    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.getenv(env_name, "").strip()
        if val and val != "your_gemini_api_key_here":
            return val

    # Optional fallback to Streamlit secrets if configured by the user.
    try:
        import streamlit as st

        if "GEMINI_API_KEY" in st.secrets:
            secret_val = str(st.secrets["GEMINI_API_KEY"]).strip()
            if secret_val and secret_val != "your_gemini_api_key_here":
                return secret_val
    except Exception:
        pass

    return ""


def is_api_key_configured(override_key: str | None = None) -> bool:
    """Return True if a non-placeholder Gemini API key is available."""
    return bool(get_api_key(override_key))


def get_model_name(override_model: str | None = None) -> str:
    """Return the configured Gemini model name from override or GEMINI_MODEL env var."""
    if override_model and override_model.strip():
        return override_model.strip()
    return os.getenv("GEMINI_MODEL", "").strip()


def get_configured_models() -> list[str]:
    """Return any user-configured model names from GEMINI_MODELS / GEMINI_MODEL env vars."""
    models: list[str] = []
    raw_list = os.getenv("GEMINI_MODELS", "").strip()
    if raw_list:
        for item in raw_list.split(","):
            cleaned = item.strip()
            if cleaned and cleaned not in models:
                models.append(cleaned)

    single = os.getenv("GEMINI_MODEL", "").strip()
    if single and single not in models:
        models.insert(0, single)

    return models


def get_db_path(override_path: str | Path | None = None) -> Path:
    """Return the resolved SQLite database file path."""
    if override_path:
        path = Path(override_path)
    else:
        env_path = os.getenv("SMARTMATE_DB_PATH", "").strip()
        path = Path(env_path) if env_path else DEFAULT_DB_PATH

    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path
