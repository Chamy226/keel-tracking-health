"""AI summarization is opt-in at the config level."""

import pytest

from src import config
from src.ai_summary import generate_summary, generate_fix_snippet


def test_ai_disabled_by_default():
    """Verify the default in source code, as the conftest fixture overrides the runtime value."""
    import pathlib
    from src import config

    source = pathlib.Path(config.__file__).read_text(encoding="utf-8")
    assert "AI_ENABLED: bool = False" in source


def test_summary_returns_fallback_when_disabled(monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", False)
    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    
    finding = {"event_name": "test", "break_type": "pii", "property_name": "email", "detail": "test"}
    result = generate_summary([finding])
    assert result == "AI summary unavailable."


def test_fix_snippet_returns_local_fix_when_disabled(monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", False)
    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    
    finding = {"event_name": "test", "break_type": "pii", "property_name": "email", "detail": "test"}
    result = generate_fix_snippet(finding)
    assert "redact(email)" in result


def test_summary_calls_openai_when_enabled(monkeypatch):
    monkeypatch.setattr(config, "AI_ENABLED", True)
    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    monkeypatch.setattr("src.ai_summary.read_api_key", lambda: "sk-test")
    
    called = []
    def mock_create(**kwargs):
        called.append(True)
        class Msg: content = "ok"
        class Choice: message = Msg()
        class Resp: choices = [Choice()]
        return Resp()
    
    monkeypatch.setattr("src.ai_summary.openai.chat.completions.create", mock_create)
    
    finding = {"event_name": "test", "break_type": "pii", "property_name": "email", "detail": "test"}
    generate_summary([finding])
    assert called
