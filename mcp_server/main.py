"""Read-only MCP server for Keel tracking-health audits.

Launch with stdio for Cursor:

    .venv/bin/python mcp_server/main.py

Or with Streamable HTTP:

    .venv/bin/python mcp_server/main.py --transport streamable-http --port 8765

The server reads KEEL_DUCKDB_PATH when that file exists. The scorer writes it
only when the same variable is set, and the file stores the dictionary plus
break types. It does not store property values. Without that file, the server
scores demo/dictionary.yaml and demo/events.jsonl in memory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import duckdb
from mcp.server.mcpserver import MCPServer

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scorer import load_dictionary, score
from src.taxonomy import TAXONOMY_VERSION, health_score_from_findings

DEFAULT_DB = ROOT / "data" / "keel.duckdb"
EVENT_NAME = re.compile(r"[A-Za-z0-9_.:-]{1,80}")

server = MCPServer(
    "keel",
    instructions=(
        "Read-only tracking-health tools. They return scores, break counts, "
        "and dictionary types. They never return property values, emails, or user ids."
    ),
)


def _database_path() -> Path:
    raw = os.environ.get("KEEL_DUCKDB_PATH")
    return Path(raw) if raw else DEFAULT_DB


def _connect() -> duckdb.DuckDBPyConnection:
    path = _database_path()
    if path.exists():
        return duckdb.connect(str(path), read_only=True)
    return _memory_read_model()


def _memory_read_model() -> duckdb.DuckDBPyConnection:
    """Score the on-disk demo batch and keep only columns that cannot hold a value."""
    dictionary_path = ROOT / "demo" / "dictionary.yaml"
    events_path = ROOT / "demo" / "events.jsonl"
    result = score(
        dictionary_path=dictionary_path,
        events_path=events_path,
        write_artifacts=False,
        summarize=False,
    )
    connection = duckdb.connect()
    connection.execute(
        """
        CREATE TABLE dictionary (
            event_name VARCHAR,
            property_name VARCHAR,
            expected_type VARCHAR
        )
        """
    )
    connection.executemany(
        "INSERT INTO dictionary VALUES (?, ?, ?)",
        load_dictionary(dictionary_path),
    )
    connection.execute("CREATE TABLE gold_findings (break_type VARCHAR)")
    break_types = [
        (str(value),)
        for value in result["gold_findings"]["break_type"].tolist()
    ]
    if break_types:
        connection.executemany("INSERT INTO gold_findings VALUES (?)", break_types)
    connection.execute(
        """
        CREATE TABLE audit_meta (
            health_score INTEGER,
            audited_at TIMESTAMPTZ,
            duration_ms BIGINT,
            total_events INTEGER,
            findings_count INTEGER,
            run_id VARCHAR,
            input_hash VARCHAR,
            taxonomy_version VARCHAR
        )
        """
    )
    connection.execute(
        """
        INSERT INTO audit_meta
            (
                health_score,
                audited_at,
                duration_ms,
                total_events,
                findings_count,
                run_id,
                input_hash,
                taxonomy_version
            )
        VALUES (?, CURRENT_TIMESTAMP, ?, ?, ?, ?, ?, ?)
        """,
        [
            int(result["health_score"]),
            result.get("duration_ms"),
            None,
            len(result["findings"]),
            result.get("run_id"),
            result.get("input_hash"),
            TAXONOMY_VERSION,
        ],
    )
    return connection


def _health_payload(connection: duckdb.DuckDBPyConnection) -> dict:
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT table_name FROM information_schema.tables"
        ).fetchall()
    }
    if "gold_findings" not in tables:
        return {
            "health_score": None,
            "findings_by_type": {},
            "message": "gold_findings is not in the DuckDB file.",
        }
    counts = connection.execute(
        """
        SELECT break_type, COUNT(*)::INTEGER AS findings
        FROM gold_findings
        GROUP BY break_type
        ORDER BY break_type
        """
    ).fetchall()
    if "audit_meta" in tables:
        health_score = connection.execute(
            "SELECT health_score FROM audit_meta LIMIT 1"
        ).fetchone()
        score = int(health_score[0]) if health_score else None
    else:
        total = sum(count for _kind, count in counts)
        score = health_score_from_findings(total)
    return {
        "health_score": score,
        "findings_by_type": {kind: count for kind, count in counts},
    }


@server.tool(
    description=(
        "Return the current health score and the number of findings for each "
        "break type. Takes no arguments. Does not return property values."
    )
)
def get_health_summary() -> str:
    connection = _connect()
    try:
        payload = _health_payload(connection)
    finally:
        connection.close()
    return json.dumps(payload)


@server.tool(
    description=(
        "Return the dictionary properties and expected types for one event name. "
        "Does not return stored property values."
    )
)
def check_event_schema(event_name: str) -> str:
    if not isinstance(event_name, str) or EVENT_NAME.fullmatch(event_name) is None:
        return json.dumps(
            {"error": "event_name must be a schema name such as purchase or signup."}
        )
    connection = _connect()
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables"
            ).fetchall()
        }
        if "dictionary" not in tables:
            return json.dumps({"event_name": event_name, "properties": [], "message": "dictionary is not loaded."})
        rows = connection.execute(
            """
            SELECT property_name, expected_type
            FROM dictionary
            WHERE event_name = ?
            ORDER BY property_name
            """,
            [event_name],
        ).fetchall()
    finally:
        connection.close()
    return json.dumps(
        {
            "event_name": event_name,
            "properties": [
                {"property_name": name, "expected_type": expected}
                for name, expected in rows
            ],
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Keel read-only MCP server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.transport == "stdio":
        server.run(transport="stdio")
        return
    server.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        stateless_http=True,
    )


if __name__ == "__main__":
    main()
