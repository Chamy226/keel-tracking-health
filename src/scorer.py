"""Score a batch of events against a dictionary. Local only."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import asdict, replace
from pathlib import Path

import duckdb
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.ai_summary import generate_fix_snippet, generate_summary
from src.contracts import Finding
from src.egress import public_finding
from src.taxonomy import (
    BREAK_TYPES,
    POINTS_PER_BREAK,
    TAXONOMY_VERSION,
    health_score_from_findings,
    health_score_to_band,
)

ROOT = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)

FINDINGS_SQL = """
WITH props AS (
    SELECT event_id, event_name, property_name, property_value, actual_type
    FROM silver_properties
),
unknown_events AS (
    SELECT
        b.event_id,
        b.event_name,
        'unknown_event' AS break_type,
        CAST(NULL AS VARCHAR) AS property_name,
        'event is not in the dictionary' AS detail
    FROM bronze_events b
    WHERE b.event_name IS NOT NULL
      AND b.event_name NOT IN (SELECT DISTINCT event_name FROM dictionary)
),
missing_required AS (
    SELECT
        b.event_id,
        b.event_name,
        'missing_property' AS break_type,
        d.property_name,
        'required property is missing' AS detail
    FROM bronze_events b
    JOIN dictionary d ON b.event_name = d.event_name
    LEFT JOIN props p
        ON p.event_id = b.event_id
       AND p.property_name = d.property_name
       AND p.actual_type != 'null'
    WHERE p.property_name IS NULL
),
type_mismatches AS (
    SELECT
        p.event_id,
        p.event_name,
        'type_mismatch' AS break_type,
        p.property_name,
        'expected ' || d.expected_type || ' but got ' || p.actual_type AS detail
    FROM props p
    JOIN dictionary d
        ON p.event_name = d.event_name
       AND p.property_name = d.property_name
    WHERE p.actual_type != 'null'
      AND p.actual_type != d.expected_type
),
unexpected_properties AS (
    SELECT
        p.event_id,
        p.event_name,
        'unexpected_property' AS break_type,
        p.property_name,
        'property is not in the dictionary' AS detail
    FROM props p
    LEFT JOIN dictionary d
        ON p.event_name = d.event_name
       AND p.property_name = d.property_name
    WHERE p.event_name IN (SELECT DISTINCT event_name FROM dictionary)
      AND d.property_name IS NULL
),
pii_detected AS (
    SELECT
        p.event_id,
        p.event_name,
        'pii' AS break_type,
        p.property_name,
        CASE
            WHEN regexp_matches(p.property_value, '[^@\\s]+@[^@\\s]+\\.[^@\\s]+')
                THEN 'value looks like an email address'
            ELSE 'value looks like a phone number'
        END AS detail
    FROM props p
    WHERE p.actual_type = 'string'
      AND p.property_value IS NOT NULL
      AND (
            regexp_matches(p.property_value, '[^@\\s]+@[^@\\s]+\\.[^@\\s]+')
            OR (
                lower(p.property_name) IN ('email', 'phone')
                AND regexp_matches(p.property_value, '^\\+?[0-9][0-9 ().-]{6,}[0-9]$')
            )
      )
),
malformed_payload AS (
    SELECT
        b.event_id,
        '' AS event_name,
        'malformed_payload' AS break_type,
        CAST(NULL AS VARCHAR) AS property_name,
        COALESCE(b.properties_json, 'malformed payload') AS detail
    FROM bronze_events b
    WHERE b.event_name IS NULL
)
SELECT * FROM unknown_events
UNION ALL
SELECT * FROM missing_required
UNION ALL
SELECT * FROM type_mismatches
UNION ALL
SELECT * FROM unexpected_properties
UNION ALL
SELECT * FROM pii_detected
UNION ALL
SELECT * FROM malformed_payload
ORDER BY event_id, break_type, property_name
"""

FUNNEL_SQL = """
WITH step_events AS (
    SELECT
        b.event_id,
        b.event_name,
        f.step_index,
        json_extract_string(b.properties_json, '$.user_id') AS user_id,
        COALESCE(b.occurred_at, b.ingested_at) AS event_time
    FROM bronze_events b
    JOIN funnel_steps f ON b.event_name = f.event_name
    WHERE b.event_name IS NOT NULL
      AND json_extract_string(b.properties_json, '$.user_id') IS NOT NULL
      AND length(trim(json_extract_string(b.properties_json, '$.user_id'))) > 0
),
first_hit AS (
    SELECT
        user_id,
        step_index,
        event_name,
        MIN(event_time) AS first_time,
        MIN(event_id) AS event_id
    FROM step_events
    GROUP BY user_id, step_index, event_name
),
breaks AS (
    SELECT
        curr.user_id,
        curr.step_index,
        curr.event_name,
        curr.event_id,
        curr.first_time AS first_time,
        prev.first_time AS prev_time,
        curr.step_index - 1 AS expected_prev_step
    FROM first_hit curr
    LEFT JOIN first_hit prev
        ON curr.user_id = prev.user_id
       AND prev.step_index = curr.step_index - 1
    WHERE curr.step_index > 1
)
SELECT
    b.event_id,
    b.event_name,
    'funnel_break' AS break_type,
    f_prev.event_name AS property_name,
    'reached ' || b.event_name || ' without ' || f_prev.event_name AS detail
FROM breaks b
JOIN funnel_steps f_prev ON f_prev.step_index = b.expected_prev_step
WHERE b.prev_time IS NULL
   OR b.first_time < b.prev_time
ORDER BY b.event_id
"""


def load_dictionary(dictionary_path: Path) -> list[tuple[str, str, str]]:
    document = yaml.safe_load(Path(dictionary_path).read_text(encoding="utf-8")) or {}
    events = document.get("events") if isinstance(document, dict) else None
    if not isinstance(events, dict):
        raise ValueError("The dictionary needs an events map.")
    rows = []
    for event_name, spec in events.items():
        required = (spec or {}).get("required") or {}
        if not isinstance(required, dict):
            raise ValueError(f"Event '{event_name}' needs a required map.")
        for property_name, expected_type in required.items():
            rows.append((event_name, property_name, str(expected_type)))
    return rows


def load_funnel(dictionary_path: Path) -> list[tuple[int, str]]:
    document = yaml.safe_load(Path(dictionary_path).read_text())
    steps = (document.get("funnel") or {}).get("steps") or []
    return [(index, name) for index, name in enumerate(steps, start=1)]


def load_events(events_path: Path) -> tuple[list[tuple[int, str, str]], list[tuple[int, str]]]:
    """Parse JSONL one line at a time. Bad lines go to the dead list, not an exception."""
    valid = []
    dead = []
    try:
        lines = Path(events_path).read_text(encoding="utf-8").splitlines()
    except UnicodeError as exc:
        return valid, [(1, str(exc))]

    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            if not isinstance(payload, dict):
                raise TypeError("payload is not a JSON object")
            event_name = payload.get("event")
            properties = payload.get("properties")
            if not isinstance(event_name, str) or not isinstance(properties, dict):
                raise ValueError("expected an event string and a properties object")
            valid.append((line_number, event_name, json.dumps(properties)))
        except (ValueError, TypeError) as exc:
            dead.append((line_number, str(exc)))
    return valid, dead


def _blank_to_none(value):
    if value is None or isinstance(value, float) and value != value:
        return None
    return value


def describe(finding: Finding) -> str:
    event_id = finding.event_id
    event_name = finding.event_name
    property_name = finding.property_name
    if finding.break_type == "unknown_event":
        return f"Line {event_id}: '{event_name}' is not in the dictionary."
    if finding.break_type == "missing_property":
        return (
            f"Line {event_id} {event_name}: missing required property '{property_name}'."
        )
    if finding.break_type == "type_mismatch":
        return f"Line {event_id} {event_name}: '{property_name}' {finding.detail}."
    if finding.break_type == "unexpected_property":
        return (
            f"Line {event_id} {event_name}: unexpected property '{property_name}'."
        )
    if finding.break_type == "funnel_break":
        return f"Line {event_id} {event_name}: reached {event_name} without {property_name}."
    if finding.break_type == "malformed_payload":
        return f"Line {event_id}: malformed payload."
    if finding.detail == "value looks like a phone number":
        return f"Line {event_id} {event_name}: '{property_name}' contains a phone number."
    return f"Line {event_id} {event_name}: '{property_name}' contains an email address."


def _resolve_inputs(dictionary_path: Path, events_path: Path | None) -> tuple[Path, Path]:
    """A session directory holds dictionary.yaml and events.jsonl. A file path is the dictionary itself."""
    dictionary_path = Path(dictionary_path)
    if dictionary_path.is_dir():
        return dictionary_path / "dictionary.yaml", dictionary_path / "events.jsonl"
    if events_path is None:
        raise TypeError("events_path is required when dictionary_path is a file")
    return dictionary_path, Path(events_path)


def score(
    dictionary_path: Path,
    events_path: Path | None = None,
    report_path: Path | None = None,
    tenant_id: str = "local",
    write_artifacts: bool = True,
    summarize: bool = True,
    output_dir: Path | None = None,
    run_id: str | None = None,
    input_hash: str | None = None,
) -> dict:
    started = time.perf_counter()
    dictionary_path, events_path = _resolve_inputs(dictionary_path, events_path)
    dictionary_rows = load_dictionary(dictionary_path)
    valid_rows, dead_rows = load_events(events_path)
    tenant = str(tenant_id)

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
    if dictionary_rows:
        connection.executemany("INSERT INTO dictionary VALUES (?, ?, ?)", dictionary_rows)
    connection.execute(
        """
        CREATE TABLE bronze_events (
            tenant_id VARCHAR,
            event_id BIGINT,
            ingested_at TIMESTAMP,
            occurred_at TIMESTAMP,
            event_name VARCHAR,
            properties_json VARCHAR
        )
        """
    )
    if valid_rows:
        connection.executemany(
            """
            INSERT INTO bronze_events
                (tenant_id, event_id, ingested_at, occurred_at, event_name, properties_json)
            VALUES (
                ?,
                ?,
                CURRENT_TIMESTAMP,
                TRY_CAST(json_extract_string(?, '$.occurred_at') AS TIMESTAMP),
                ?,
                ?
            )
            """,
            [
                (tenant, event_id, properties_json, event_name, properties_json)
                for event_id, event_name, properties_json in valid_rows
            ],
        )
    if dead_rows:
        connection.executemany(
            """
            INSERT INTO bronze_events
                (tenant_id, event_id, ingested_at, occurred_at, event_name, properties_json)
            VALUES (?, ?, CURRENT_TIMESTAMP, NULL, NULL, ?)
            """,
            [(tenant, event_id, reason) for event_id, reason in dead_rows],
        )
    connection.execute(
        """
        CREATE TABLE silver_properties AS
        WITH exploded AS (
            SELECT
                b.tenant_id,
                b.event_id,
                b.event_name,
                je.key AS property_name,
                json_extract_string(je.value, '$') AS property_value,
                json_type(je.value) AS json_kind,
                TRY_CAST(json_extract_string(je.value, '$') AS TIMESTAMP) AS parsed_timestamp
            FROM (
                SELECT *
                FROM bronze_events
                WHERE event_name IS NOT NULL
                  AND json_valid(properties_json)
                  AND json_type(properties_json) = 'OBJECT'
            ) b, json_each(CAST(b.properties_json AS JSON)) AS je
        )
        SELECT
            e.tenant_id,
            e.event_id,
            e.event_name,
            e.property_name,
            e.property_value,
            CASE
                WHEN e.json_kind IN (
                    'BIGINT', 'UBIGINT', 'HUGEINT', 'DOUBLE', 'FLOAT', 'INTEGER', 'DECIMAL'
                ) THEN 'number'
                WHEN e.json_kind = 'BOOLEAN' THEN 'boolean'
                WHEN e.json_kind IS NULL OR e.json_kind = 'NULL' THEN 'null'
                WHEN e.json_kind = 'VARCHAR'
                     AND lower(d.expected_type) = 'timestamp'
                     AND TRY_CAST(e.property_value AS TIMESTAMP) IS NOT NULL
                    THEN 'timestamp'
                WHEN e.json_kind = 'VARCHAR' THEN 'string'
                ELSE 'other'
            END AS actual_type
        FROM exploded e
        LEFT JOIN dictionary d
            ON e.event_name = d.event_name
           AND e.property_name = d.property_name
        """
    )
    connection.execute(
        """
        CREATE TABLE funnel_steps (
            step_index INTEGER,
            event_name VARCHAR
        )
        """
    )
    funnel_rows = load_funnel(dictionary_path)
    if funnel_rows:
        connection.executemany("INSERT INTO funnel_steps VALUES (?, ?)", funnel_rows)
    connection.execute(f"CREATE TABLE gold_findings AS {FINDINGS_SQL}")
    connection.execute(f"INSERT INTO gold_findings {FUNNEL_SQL}")
    findings_total = int(
        connection.execute("SELECT COUNT(*) FROM gold_findings").fetchone()[0]
    )
    health_score = health_score_from_findings(findings_total)
    findings_frame = connection.execute(
        """
        SELECT event_id, event_name, break_type, property_name, detail
        FROM gold_findings
        ORDER BY event_id, break_type, property_name
        """
    ).fetchdf()

    findings = []
    for row in findings_frame.to_dict(orient="records"):
        finding = Finding(
            event_id=int(row["event_id"]),
            event_name=row["event_name"],
            break_type=row["break_type"],
            property_name=_blank_to_none(row["property_name"]),
            detail=row["detail"],
            summary="",
        )
        findings.append(replace(finding, summary=describe(finding)))

    finding_dicts = [asdict(f) for f in findings]
    duration_ms = int((time.perf_counter() - started) * 1000)
    latest_audit_status = "skipped"
    if write_artifacts:
        latest_audit_status = _write_latest_audit(
            health_score,
            len(valid_rows) + len(dead_rows),
            finding_dicts,
            output_dir=output_dir,
        )
    if summarize:
        executive_summary = generate_summary(finding_dicts)
        findings = [
            replace(f, fix_snippet=generate_fix_snippet(asdict(f))) for f in findings
        ]
        finding_dicts = [asdict(f) for f in findings]
    else:
        executive_summary = ""
    findings_frame["property_name"] = [f.property_name for f in findings]
    findings_frame["summary"] = [f.summary for f in findings]
    findings_frame["fix_snippet"] = [f.fix_snippet for f in findings]
    read_model_status = "skipped"
    if write_artifacts:
        read_model_status = _persist_read_model(
            connection,
            health_score,
            duration_ms=duration_ms,
            total_events=len(valid_rows) + len(dead_rows),
            findings_count=len(findings),
            run_id=run_id,
            input_hash=input_hash,
        )
    connection.close()
    result = {
        "health_score": health_score,
        "indicator": health_score_to_band(health_score),
        "findings": finding_dicts,
        "gold_findings": findings_frame,
        "executive_summary": executive_summary,
        "artifacts": {"latest_audit": latest_audit_status, "read_model": read_model_status},
        "duration_ms": duration_ms,
        "run_id": run_id,
        "input_hash": input_hash,
        "taxonomy_version": TAXONOMY_VERSION,
    }

    if report_path is not None:
        _write_report(result, Path(report_path))

    return result


def _audit_output_dir() -> Path | None:
    """Directory for latest_audit.json. OUTPUT_DIR wins, then the DuckDB directory."""
    output_dir = os.environ.get("OUTPUT_DIR")
    if output_dir:
        return Path(output_dir)
    raw_path = os.environ.get("KEEL_DUCKDB_PATH")
    if raw_path:
        return Path(raw_path).parent
    return None


def _public_finding(finding: dict) -> dict:
    """Delegates to the single egress boundary."""
    return public_finding(finding)


def _write_latest_audit(
    health_score: int,
    total_events: int,
    findings: list,
    output_dir: Path | None = None,
) -> str:
    """Atomically write the latest audit summary to prevent read/write collisions."""
    directory = output_dir if output_dir is not None else _audit_output_dir()
    if directory is None:
        return "skipped"
    temp_path = ""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=directory, suffix=".json.tmp")
        payload = {
            "health_score": int(health_score),
            "total_events": int(total_events),
            "findings": [_public_finding(finding) for finding in findings],
        }
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, directory / "latest_audit.json")
        temp_path = ""
        return "written"
    except OSError as exc:
        logger.warning("Failed to write latest_audit.json: %s", exc)
        print(f"Warning: Failed to write latest_audit.json: {exc}")
        return "failed"
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError as exc:
                logger.warning("Failed to remove temporary audit file %s: %s", temp_path, exc)


def _persist_read_model(
    connection,
    health_score: int,
    *,
    duration_ms: int | None = None,
    total_events: int | None = None,
    findings_count: int | None = None,
    run_id: str | None = None,
    input_hash: str | None = None,
) -> str:
    """Write the dictionary and finding counts for the MCP server.

    The file has no property values, summaries, or raw lines.
    duration_ms measures the DuckDB pipeline only (ingest to gold findings to score); AI summarization and artifact writes are excluded. audited_at is the persist time.
    """
    raw_path = os.environ.get("KEEL_DUCKDB_PATH")
    if not raw_path:
        return "skipped"
    path = Path(raw_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    escaped = str(path).replace("'", "''")
    try:
        connection.execute(f"ATTACH '{escaped}' AS keel_read_model")
        connection.execute(
            """
            CREATE OR REPLACE TABLE keel_read_model.dictionary AS
            SELECT event_name, property_name, expected_type FROM dictionary
            """
        )
        connection.execute(
            """
            CREATE OR REPLACE TABLE keel_read_model.gold_findings AS
            SELECT break_type FROM gold_findings
            """
        )
        connection.execute(
            """
            CREATE OR REPLACE TABLE keel_read_model.audit_meta (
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
            INSERT INTO keel_read_model.audit_meta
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
                health_score,
                duration_ms,
                total_events,
                findings_count,
                run_id,
                input_hash,
                TAXONOMY_VERSION,
            ],
        )
        connection.execute("DETACH keel_read_model")
        return "written"
    except Exception as exc:
        logger.warning(
            "Failed to persist the DuckDB read model at %s: %s",
            path,
            exc,
        )
        try:
            connection.execute("DETACH keel_read_model")
        except Exception as detach_exc:
            logger.warning("Failed to detach DuckDB read model: %s", detach_exc)
        return "failed"


def _write_report(result: dict, report_path: Path) -> None:
    environment = Environment(
        loader=FileSystemLoader(Path(__file__).parent),
        autoescape=select_autoescape(["html"]),
    )
    template = environment.get_template("report_template.html")
    html = template.render(
        health_score=result["health_score"],
        indicator=result["indicator"],
        findings=result["findings"],
        executive_summary=result["executive_summary"],
        badge_labels={
            break_type: metadata.label
            for break_type, metadata in BREAK_TYPES.items()
        },
        badge_classes={
            break_type: metadata.badge_class
            for break_type, metadata in BREAK_TYPES.items()
        },
        points_per_break=POINTS_PER_BREAK,
        band=health_score_to_band(result["health_score"]),
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(html)


def main() -> None:
    result = score(
        ROOT / "demo" / "dictionary.yaml",
        ROOT / "demo" / "events.jsonl",
        ROOT / "report.html",
    )
    print(f"health_score={result['health_score']} indicator={result['indicator']}")
    for finding in result["findings"]:
        print(finding.get("summary"))


if __name__ == "__main__":
    main()
