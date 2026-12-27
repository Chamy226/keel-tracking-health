import json
import logging
from pathlib import Path

from src.scorer import _persist_read_model
from src.taxonomy import BREAK_TYPES


SCORER_BREAK_TYPES = {
    "unknown_event",
    "missing_property",
    "type_mismatch",
    "unexpected_property",
    "pii",
    "malformed_payload",
    "funnel_break",
}


def test_n8n_workflows_are_valid_json():
    workflow_dir = Path(__file__).resolve().parents[1] / "n8n"

    workflow_files = sorted(workflow_dir.glob("*.json"))

    assert workflow_files
    for workflow_file in workflow_files:
        json.loads(workflow_file.read_text(encoding="utf-8"))


def test_persist_read_model_logs_write_failure(tmp_path, monkeypatch, caplog):
    class BrokenConnection:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("disk unavailable")

    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(tmp_path / "keel.duckdb"))

    with caplog.at_level(logging.WARNING):
        _persist_read_model(BrokenConnection(), 50)

    assert "Failed to persist the DuckDB read model" in caplog.text
    assert "disk unavailable" in caplog.text


def test_taxonomy_covers_scorer_break_types():
    assert SCORER_BREAK_TYPES <= set(BREAK_TYPES)
