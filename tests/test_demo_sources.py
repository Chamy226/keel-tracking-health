"""Runtime demo sources are tracked in-repo, not gitignored data/."""

from pathlib import Path

from src.scorer import load_dictionary

ROOT = Path(__file__).resolve().parents[1]


def test_demo_batch_loads():
    rows = load_dictionary(ROOT / "demo" / "dictionary.yaml")
    assert rows
    assert (ROOT / "demo" / "events.jsonl").exists()


def test_mcp_memory_fallback_uses_demo(monkeypatch):
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    from mcp_server.main import _memory_read_model

    connection = _memory_read_model()
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables"
            ).fetchall()
        }
        assert {"dictionary", "gold_findings", "audit_meta"} <= tables
        row = connection.execute(
            "SELECT health_score FROM audit_meta LIMIT 1"
        ).fetchone()
        assert row is not None
    finally:
        connection.close()
