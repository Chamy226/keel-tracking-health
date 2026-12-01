"""Turn tracking findings into a short business summary."""

from __future__ import annotations

import os
from pathlib import Path

import openai
import requests
import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

FALLBACK = "Upgrade to Pro to unlock AI-driven insights."
FIX_FALLBACK = "// Upgrade to Pro to generate the exact code fix."
SAFE_FIELDS = ("event_name", "break_type", "property_name")
SENSITIVE_PROPERTY_NAMES = {"email", "phone", "name", "user_id"}
ROOT = Path(__file__).resolve().parents[1]


def _safe_finding(finding: dict) -> dict:
    """Fields that may leave the machine. Values, emails, and user ids stay behind."""
    safe = {key: finding.get(key) for key in SAFE_FIELDS}
    property_name = safe.get("property_name")
    if isinstance(property_name, str) and property_name.lower() in SENSITIVE_PROPERTY_NAMES:
        safe["property_name"] = "identifier"
    return safe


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


def _ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")


def _ollama_available() -> bool:
    """True when the local Ollama server answers. A missing server is not an error."""
    try:
        response = requests.get(f"{_ollama_base_url()}/api/tags", timeout=0.4)
    except requests.RequestException:
        return False
    return response.status_code == 200


def _summary_from_ollama(prompt: str) -> str | None:
    """Ask llama3, then qwen. Return None when neither model answers."""
    if not _ollama_available():
        return None
    preferred = os.getenv("OLLAMA_MODEL", "llama3")
    models = [preferred] if preferred == "qwen" else [preferred, "qwen"]
    for model in models:
        try:
            response = requests.post(
                f"{_ollama_base_url()}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False},
                timeout=60,
            )
        except requests.RequestException:
            return None
        if response.status_code == 404:
            continue
        try:
            response.raise_for_status()
            text = str(response.json().get("response") or "").strip()
        except (requests.RequestException, ValueError):
            return None
        if text:
            return text
    return None


def generate_summary(findings: list) -> str:
    safe_findings = [_safe_finding(f) for f in findings]
    prompt = "You are a Senior Data Product Manager at a top-tier tech company. You are reviewing a tracking health audit. The following data quality issues were found: {findings}. Write a 2-paragraph executive summary. Paragraph 1: Explain the business impact of these broken events (e.g., inaccurate metrics, broken funnels, security risks). Paragraph 2: Give the engineering team a prioritized action plan on which bugs to fix first. Keep the tone professional, direct, and urgent.".format(findings=safe_findings)
    local_summary = _summary_from_ollama(prompt)
    if local_summary:
        return local_summary
    if not has_api_key():
        return FALLBACK
    try:
        response = openai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": prompt}],
            timeout=20,
            api_key=read_api_key(),
        )
    except Exception:
        return FALLBACK

    text = response.choices[0].message.content
    if not text or not text.strip():
        return FALLBACK
    return text.strip()


def generate_fix_snippet(finding: dict) -> str:
    """Return a short code fix for one finding, or the Pro placeholder."""
    if not has_api_key():
        return FIX_FALLBACK

    safe_findings = [_safe_finding(f) for f in [finding]]
    safe = safe_findings[0]
    prompt = (
        "You are a senior analytics engineer. Write a 3-5 line JavaScript or Python "
        "snippet that fixes this one tracking bug. Return only the code, with no "
        "explanation and no markdown fence. Match this style when the bug is a type "
        "mismatch on purchase.amount: analytics.track('purchase', "
        "{{ amount: Number(amount), currency: currency }}); "
        "Bug: event={event_name}; break_type={break_type}; property={property_name}."
    ).format(
        event_name=safe.get("event_name"),
        break_type=safe.get("break_type"),
        property_name=safe.get("property_name"),
    )
    try:
        response = openai.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": prompt}],
            timeout=20,
            api_key=read_api_key(),
        )
    except Exception:
        return FIX_FALLBACK

    text = response.choices[0].message.content
    if not text or not text.strip():
        return FIX_FALLBACK
    snippet = text.strip()
    if snippet.startswith("```"):
        lines = snippet.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        snippet = "\n".join(lines).strip() or FIX_FALLBACK
    return snippet
