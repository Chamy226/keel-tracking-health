"""Audits carry reproducible provenance: run id, input hash, taxonomy version."""

import hashlib

import duckdb

from src import service
from src.taxonomy import TAXONOMY_VERSION

DICTIONARY_BYTES = b"events:\n  signup:\n    required:\n      plan: string\n"
EVENT_BYTES = b'{"event": "signup", "properties": {"plan": "pro"}}\n'


def test_run_audit_carries_provenance(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    outcome = service.run_audit(DICTIONARY_BYTES, EVENT_BYTES)
    assert len(outcome.run_id) == 32
    expected = hashlib.sha256(DICTIONARY_BYTES + b"\x00" + EVENT_BYTES).hexdigest()
    assert outcome.input_hash == expected
    assert outcome.result["taxonomy_version"] == TAXONOMY_VERSION


def test_run_ids_are_unique_and_hashes_stable(monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    first = service.run_audit(DICTIONARY_BYTES, EVENT_BYTES)
    second = service.run_audit(DICTIONARY_BYTES, EVENT_BYTES)
    assert first.run_id != second.run_id
    assert first.input_hash == second.input_hash


def test_audit_meta_stores_provenance(tmp_path, monkeypatch):
    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    db_path = tmp_path / "rm.duckdb"
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(db_path))
    outcome = service.run_audit(DICTIONARY_BYTES, EVENT_BYTES)
    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        row = connection.execute(
            "SELECT run_id, input_hash, taxonomy_version FROM audit_meta"
        ).fetchone()
    finally:
        connection.close()
    assert row == (outcome.run_id, outcome.input_hash, TAXONOMY_VERSION)
