"""Score a batch of events against a dictionary. Local only."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.ai_summary import generate_summary

ROOT = Path(__file__).resolve().parents[1]
POINTS_PER_BREAK = 10

FINDINGS_SQL = """
WITH props AS (
    SELECT
        b.event_id,
        b.event_name,
        je.key AS property_name,
        json_extract_string(je.value, '$') AS property_value,
        CASE
            WHEN json_type(je.value) IN (
                'BIGINT', 'UBIGINT', 'HUGEINT', 'DOUBLE', 'FLOAT', 'INTEGER', 'DECIMAL'
            ) THEN 'number'
            WHEN json_type(je.value) = 'VARCHAR' THEN 'string'
            WHEN json_type(je.value) = 'BOOLEAN' THEN 'boolean'
            WHEN json_type(je.value) IS NULL OR json_type(je.value) = 'NULL' THEN 'null'
            ELSE 'other'
        END AS actual_type
    FROM bronze_events b, json_each(CAST(b.properties_json AS JSON)) AS je
),
unknown_events AS (
    SELECT
        b.event_id,
        b.event_name,
        'unknown_event' AS break_type,
        CAST(NULL AS VARCHAR) AS property_name,
        'event is not in the dictionary' AS detail
    FROM bronze_events b
    WHERE b.event_name NOT IN (SELECT DISTINCT event_name FROM dictionary)
),
missing_properties AS (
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
pii_hits AS (
    SELECT
        p.event_id,
        p.event_name,
        'pii' AS break_type,
        p.property_name,
        'string field matches /@/' AS detail
    FROM props p
    WHERE p.actual_type = 'string'
      AND p.property_value IS NOT NULL
      AND regexp_matches(p.property_value, '@')
)
SELECT * FROM unknown_events
UNION ALL
SELECT * FROM missing_properties
UNION ALL
SELECT * FROM type_mismatches
UNION ALL
SELECT * FROM pii_hits
ORDER BY event_id, break_type, property_name
"""

FUNNEL_SQL = """
WITH step_events AS (
    SELECT
        b.event_id,
        b.event_name,
        f.step_index,
        json_extract_string(b.properties_json, '$.user_id') AS user_id
    FROM bronze_events b
    JOIN funnel_steps f ON b.event_name = f.event_name
    WHERE json_extract_string(b.properties_json, '$.user_id') IS NOT NULL
      AND length(trim(json_extract_string(b.properties_json, '$.user_id'))) > 0
),
first_hit AS (
    SELECT
        user_id,
        step_index,
        event_name,
        MIN(event_id) AS event_id
    FROM step_events
    GROUP BY user_id, step_index, event_name
),
with_previous AS (
    SELECT
        user_id,
        step_index,
        event_name,
        event_id,
        LAG(step_index) OVER (PARTITION BY user_id ORDER BY step_index) AS previous_step_seen
    FROM first_hit
)
SELECT
    w.event_id,
    w.event_name,
    'Funnel Break' AS break_type,
    prev.event_name AS property_name,
    'user ' || w.user_id || ' reached ' || w.event_name || ' without ' || prev.event_name AS detail
FROM with_previous w
JOIN funnel_steps prev ON prev.step_index = w.step_index - 1
WHERE w.step_index > 1
  AND (w.previous_step_seen IS NULL OR w.previous_step_seen <> w.step_index - 1)
ORDER BY w.event_id
"""


def load_dictionary(dictionary_path: Path) -> pd.DataFrame:
    document = yaml.safe_load(Path(dictionary_path).read_text())
    rows = []
    for event_name, spec in document["events"].items():
        for property_name, expected_type in spec["required"].items():
            rows.append(
                {
                    "event_name": event_name,
                    "property_name": property_name,
                    "expected_type": expected_type,
                }
            )
    return pd.DataFrame(rows)


def load_funnel(dictionary_path: Path) -> pd.DataFrame:
    document = yaml.safe_load(Path(dictionary_path).read_text())
    steps = (document.get("funnel") or {}).get("steps") or []
    rows = [
        {"step_index": index, "event_name": name}
        for index, name in enumerate(steps, start=1)
    ]
    return pd.DataFrame(rows, columns=["step_index", "event_name"])


def _json_ready(value):
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return _json_ready(value.item())
        except (ValueError, AttributeError):
            return value
    return value


def load_events(events_path: Path) -> pd.DataFrame:
    raw = pd.read_json(events_path, lines=True)
    properties = raw["properties"].map(
        lambda value: json.dumps(_json_ready(value) if isinstance(value, dict) else {})
    )
    return pd.DataFrame(
        {
            "event_id": range(1, len(raw) + 1),
            "event_name": raw["event"].astype(str),
            "properties_json": properties,
        }
    )


def _blank_to_none(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def describe(finding: dict) -> str:
    event_id = finding["event_id"]
    event_name = finding["event_name"]
    property_name = finding["property_name"]
    if finding["break_type"] == "unknown_event":
        return f"Line {event_id}: '{event_name}' is not in the dictionary."
    if finding["break_type"] == "missing_property":
        return (
            f"Line {event_id} {event_name}: missing required property '{property_name}'."
        )
    if finding["break_type"] == "type_mismatch":
        return f"Line {event_id} {event_name}: '{property_name}' {finding['detail']}."
    if finding["break_type"] == "Funnel Break":
        return (
            f"Line {event_id} {event_name}: funnel break, '{property_name}' never fired "
            "for this user."
        )
    return (
        f"Line {event_id} {event_name}: '{property_name}' looks like personal data "
        "(contains @)."
    )


def score(dictionary_path: Path, events_path: Path, report_path: Path | None = None) -> dict:
    dictionary = load_dictionary(dictionary_path)
    bronze = load_events(events_path)

    connection = duckdb.connect()
    connection.register("bronze_df", bronze)
    connection.register("dictionary_df", dictionary)
    connection.execute("CREATE VIEW bronze_events AS SELECT * FROM bronze_df")
    connection.execute("CREATE VIEW dictionary AS SELECT * FROM dictionary_df")
    funnel = load_funnel(dictionary_path)
    connection.register("funnel_steps_df", funnel)
    connection.execute("CREATE VIEW funnel_steps AS SELECT * FROM funnel_steps_df")
    findings_frame = connection.execute(FINDINGS_SQL).fetchdf()
    funnel_frame = connection.execute(FUNNEL_SQL).fetchdf()
    if not funnel_frame.empty:
        findings_frame = pd.concat([findings_frame, funnel_frame], ignore_index=True)

    findings = []
    for row in findings_frame.to_dict(orient="records"):
        finding = {
            "event_id": int(row["event_id"]),
            "event_name": row["event_name"],
            "break_type": row["break_type"],
            "property_name": _blank_to_none(row["property_name"]),
            "detail": row["detail"],
        }
        finding["summary"] = describe(finding)
        findings.append(finding)

    health_score = max(0, 100 - POINTS_PER_BREAK * len(findings))
    result = {
        "health_score": health_score,
        "indicator": "green" if health_score == 100 else "red",
        "findings": findings,
        "executive_summary": generate_summary(findings),
    }

    if report_path is not None:
        _write_report(result, Path(report_path))

    return result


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
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(html)


def main() -> None:
    result = score(
        ROOT / "data" / "dictionary.yaml",
        ROOT / "data" / "events.jsonl",
        ROOT / "report.html",
    )
    print(f"health_score={result['health_score']} indicator={result['indicator']}")
    for finding in result["findings"]:
        print(finding["summary"])


if __name__ == "__main__":
    main()
