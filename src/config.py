"""Read API keys from Streamlit secrets, environment, or .env. UI-aware by design."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

ROOT = Path(__file__).resolve().parents[1]


def read_api_key() -> str | None:
    """Prefer Streamlit secrets, then the environment or a local .env file."""
    load_dotenv(ROOT / ".env")
    api_key = None
    try:
        if "OPENAI_API_KEY" in st.secrets:
            api_key = st.secrets["OPENAI_API_KEY"]
        else:
            api_key = os.getenv("OPENAI_API_KEY")
    except (StreamlitSecretNotFoundError, FileNotFoundError):
        api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key == "my_key_here":
        return None
    return str(api_key)


def has_api_key() -> bool:
    return read_api_key() is not None


AI_ENABLED: bool = False
