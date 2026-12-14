"""Central configuration. Secrets come from environment variables or Streamlit secrets only."""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "FinPilot"
APP_TAGLINE = "AI-powered financial analysis"
VERSION = "2.0.0"

ROOT = Path(__file__).parent
STORAGE = Path(os.getenv("FINPILOT_STORAGE", ROOT / "storage"))
MAX_MB = float(os.getenv("FINPILOT_MAX_MB", "10"))
MAX_BYTES = int(MAX_MB * 1024 * 1024)

# Set FINPILOT_WORKSPACE ONLY for a private, single-user install. Unset (default) means nothing is
# written to disk: uploads, figures and chats live in the browser session's memory and disappear with it.
WORKSPACE = os.getenv("FINPILOT_WORKSPACE") or None
PERSISTENT = WORKSPACE is not None
KEEP_ORIGINALS = PERSISTENT and os.getenv("FINPILOT_KEEP_ORIGINALS") == "1"

OCR_ENABLED = os.getenv("FINPILOT_OCR", "1") != "0"

# AI provider: Gemini through its OpenAI-compatible endpoint (unchanged from Stage 1).
DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
AI_TIMEOUT_SECONDS = float(os.getenv("FINPILOT_AI_TIMEOUT", "45"))
AI_MAX_RETRIES = 2


def get_secret(name: str, default: str | None = None) -> str | None:
    """Environment variable first, then Streamlit secrets. Never logs or returns a hardcoded key."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st
        value = st.secrets.get(name)          # raises if no secrets file exists
        return str(value) if value else default
    except Exception:
        return default


def ai_settings() -> dict:
    return {"api_key": get_secret("GEMINI_API_KEY"),
            "model": get_secret("FINPILOT_MODEL", DEFAULT_MODEL),
            "base_url": get_secret("FINPILOT_BASE_URL", DEFAULT_BASE_URL),
            "timeout": AI_TIMEOUT_SECONDS}
