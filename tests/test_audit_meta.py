"""audit_meta carries measured timings and counts, not claims."""

import duckdb

from src.scorer import score

DICTIONARY_YAML = """
events:
  signup:
    required:
      plan: string
"""


def _write_inputs(tmp_path, events_line):
    dictionary = tmp_path / "dictionary.yaml"
    events = tmp_path / "events.jsonl"
    dictionary.write_text(DICTIONARY_YAML, encoding="utf-8")
    events.write_text(events_line, encoding="utf-8")
    return dictionary, events


def test_audit_meta_has_measured_timings(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    db_path = tmp_path / "rm.duckdb"
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(db_path))
    dictionary, events = _write_inputs(
        tmp_path, '{"event": "signup", "properties": {"plan": "pro"}}\n'
    )
    result = score(dictionary, events, summarize=False)
    assert result["artifacts"]["read_model"] == "written"
    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        row = connection.execute(
            "SELECT health_score, audited_at, duration_ms, total_events, findings_count FROM audit_meta"
        ).fetchone()
    finally:
        connection.close()
    health_score, audited_at, duration_ms, total_events, findings_count = row
    assert health_score == 100
    assert audited_at is not None
    assert isinstance(duration_ms, int) and duration_ms >= 0
    assert total_events == 1
    assert findings_count == 0


def test_meta_counts_match_findings(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    db_path = tmp_path / "rm.duckdb"
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(db_path))
    dictionary, events = _write_inputs(
        tmp_path, '{"event": "signup", "properties": {}}\n'
    )
    result = score(dictionary, events, summarize=False)
    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        row = connection.execute(
            "SELECT health_score, total_events, findings_count FROM audit_meta"
        ).fetchone()
    finally:
        connection.close()
    assert row == (90, 1, 1)
    assert len(result["findings"]) == 1


def test_result_includes_duration_ms(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    dictionary, events = _write_inputs(
        tmp_path, '{"event": "signup", "properties": {"plan": "pro"}}\n'
    )
    result = score(dictionary, events, summarize=False)
    assert isinstance(result["duration_ms"], int)
    assert result["duration_ms"] >= 0
