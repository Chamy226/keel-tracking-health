"""Turn tracking findings into a short business summary."""

from __future__ import annotations

import os
import logging
from pathlib import Path

import openai
import requests
import streamlit as st
from dotenv import load_dotenv
from streamlit.errors import StreamlitSecretNotFoundError

FALLBACK = "AI summary unavailable."
FIX_FALLBACK = "// AI-generated fix unavailable."
SAFE_FIELDS = ("event_name", "break_type", "property_name")
SENSITIVE_PROPERTY_NAMES = {"email", "phone", "name", "user_id"}
ROOT = Path(__file__).resolve().parents[1]
_FIX_CACHE: dict[str, str] = {}
logger = logging.getLogger(__name__)


def _safe_finding(finding: dict) -> dict:
    """Fields that may leave the machine. Values, emails, and user ids stay behind."""
    safe = {}
    for key in SAFE_FIELDS:
        value = finding.get(key)
        if isinstance(value, str) and "@" in value:
            value = None
        safe[key] = value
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
    except Exception as exc:
        logger.warning("OpenAI summary request failed; using fallback summary: %s", exc)
        return FALLBACK

    text = response.choices[0].message.content
    if not text or not text.strip():
        return FALLBACK
    return text.strip()


def _local_fix(event_name: str, break_type: str, property_name: str | None) -> str:
    """A short on-machine snippet used when neither model answers."""
    event = event_name or "event"
    prop = property_name or "value"
    if break_type == "type_mismatch":
        return f"analytics.track('{event}', {{\n  {prop}: Number({prop})\n}});"
    if break_type == "missing_property":
        return f"analytics.track('{event}', {{\n  {prop}: {prop}\n}});"
    if break_type == "pii":
        return f"analytics.track('{event}', {{\n  {prop}: redact({prop})\n}});"
    if break_type == "unexpected_property":
        return (
            f"const payload = {{ ...props }};\n"
            f"delete payload.{prop};\n"
            f"analytics.track('{event}', payload);"
        )
    if break_type == "unknown_event":
        return f"// Add '{event}' to the dictionary, or drop the call.\nanalytics.track('{event}', props);"
    if break_type == "funnel_break":
        return f"if (hasCompleted('{prop}')) {{\n  analytics.track('{event}', props);\n}}"
    if break_type == "malformed_payload":
        return "const event = JSON.parse(line);\nanalytics.track(event.event, event.properties);"
    return FIX_FALLBACK


def _strip_fence(text: str) -> str:
    snippet = text.strip()
    if snippet.startswith("```"):
        lines = snippet.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        snippet = "\n".join(lines).strip()
    return snippet


def generate_fix_snippet(finding: dict) -> str:
    """Return a 2-3 line fix. Ollama first, then OpenAI, then a local snippet."""
    safe = _safe_finding(finding)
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
    cached = _FIX_CACHE.get(prompt)
    if cached is not None:
        return cached
    local_summary = _summary_from_ollama(prompt)
    if local_summary:
        snippet = _strip_fence(local_summary) or _local_fix(
            finding.get("event_name"), finding.get("break_type"), finding.get("property_name")
        )
    elif has_api_key():
        try:
            response = openai.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "system", "content": prompt}],
                timeout=20,
                api_key=read_api_key(),
            )
            text = response.choices[0].message.content
            snippet = _strip_fence(text) if text and text.strip() else FIX_FALLBACK
        except Exception as exc:
            logger.warning("OpenAI fix request failed; using fallback snippet: %s", exc)
            snippet = FIX_FALLBACK
    else:
        snippet = _local_fix(
            finding.get("event_name"), finding.get("break_type"), finding.get("property_name")
        )
    _FIX_CACHE[prompt] = snippet
    return snippet
