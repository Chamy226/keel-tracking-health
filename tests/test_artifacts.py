"""Artifact persistence: explicit output_dir, honest statuses."""

from pathlib import Path

from src.scorer import score

DICTIONARY_YAML = """
events:
  signup:
    required:
      plan: string
"""

EVENTS_JSONL = '{"event": "signup", "properties": {"plan": "pro"}}\n'


def _inputs(tmp_path: Path) -> tuple[Path, Path]:
    dictionary = tmp_path / "dictionary.yaml"
    events = tmp_path / "events.jsonl"
    dictionary.write_text(DICTIONARY_YAML, encoding="utf-8")
    events.write_text(EVENTS_JSONL, encoding="utf-8")
    return dictionary, events


def test_explicit_output_dir_writes_latest_audit(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    dictionary, events = _inputs(tmp_path)
    out = tmp_path / "out"
    result = score(dictionary, events, summarize=False, output_dir=out)
    assert (out / "latest_audit.json").exists()
    assert result["artifacts"]["latest_audit"] == "written"
    assert result["artifacts"]["read_model"] == "skipped"


def test_unwritable_output_dir_reports_failed(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    dictionary, events = _inputs(tmp_path)
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory", encoding="utf-8")
    result = score(dictionary, events, summarize=False, output_dir=blocked)
    assert result["artifacts"]["latest_audit"] == "failed"


def test_no_output_config_skips_latest_audit(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    dictionary, events = _inputs(tmp_path)
    result = score(dictionary, events, summarize=False)
    assert result["artifacts"]["latest_audit"] == "skipped"


def test_read_model_written_when_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(tmp_path / "read_model.duckdb"))
    dictionary, events = _inputs(tmp_path)
    result = score(dictionary, events, summarize=False)
    assert result["artifacts"]["read_model"] == "written"
    assert (tmp_path / "read_model.duckdb").exists()


def test_write_artifacts_false_skips_everything(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "env_out"))
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(tmp_path / "rm.duckdb"))
    dictionary, events = _inputs(tmp_path)
    result = score(dictionary, events, summarize=False, write_artifacts=False)
    assert result["artifacts"] == {"latest_audit": "skipped", "read_model": "skipped"}
    assert not (tmp_path / "env_out").exists()
