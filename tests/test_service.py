"""The service layer orchestrates runs without any UI import."""

from pathlib import Path

import pytest

from src import service
from src.service import IngestError

DICTIONARY_BYTES = b"""
events:
  signup:
    required:
      plan: string
"""

EVENT_BYTES = b'{"event": "signup", "properties": {"plan": "pro"}}\n'


def test_run_audit_returns_outcome(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    outcome = service.run_audit(DICTIONARY_BYTES, EVENT_BYTES)
    assert outcome.mode == "audit"
    assert outcome.event_count == 1
    assert outcome.result["health_score"] == 100
    assert "Health Score" in outcome.report_html
    assert outcome.artifacts == {"latest_audit": "skipped", "read_model": "skipped"}
    assert isinstance(outcome.duration_ms, int)


def test_run_audit_propagates_dictionary_errors(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    with pytest.raises(ValueError):
        service.run_audit(b"events: [not, a, map]", EVENT_BYTES)


def test_unreadable_events_file_raises_ingest_error(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    with pytest.raises(IngestError):
        service.run_audit(DICTIONARY_BYTES, b"not an excel file", "events.xlsx")


def test_run_profile_returns_outcome(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    outcome = service.run_profile(b"a,b\n1,2\n3,4\n", "upload.csv")
    assert outcome.mode == "profile"
    assert outcome.event_count == 2
    assert outcome.result["row_count"] == 2
    assert "Data Quality Score" in outcome.report_html


def test_service_is_ui_free():
    source = (Path(__file__).resolve().parents[1] / "src" / "service.py").read_text(
        encoding="utf-8"
    )
    assert "import streamlit" not in source
    assert "session_state" not in source
