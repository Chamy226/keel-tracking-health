"""Pure-Python taxonomy for Keel break types."""

BREAK_TYPES = {
    "missing_property": {
        "label": "Missing Required Property",
        "severity": "warning",
        "badge_class": "missing_property",
        "tip": "Add the required property to the event payload or update the dictionary.",
    },
    "type_mismatch": {
        "label": "Type Mismatch",
        "severity": "warning",
        "badge_class": "type_mismatch",
        "tip": "Send the declared JSON type, especially numbers as numbers rather than strings.",
    },
    "unknown_event": {
        "label": "Unknown Event",
        "severity": "warning",
        "badge_class": "unknown_event",
        "tip": "Add the event to the dictionary or remove the unintended tracking call.",
    },
    "unexpected_property": {
        "label": "Unexpected Property",
        "severity": "info",
        "badge_class": "unexpected_property",
        "tip": "Remove the extra property or add it to the event dictionary deliberately.",
    },
    "pii": {
        "label": "PII-Shaped Value",
        "severity": "critical",
        "badge_class": "pii",
        "tip": "Remove or redact email-shaped values and phone-shaped values from event payloads.",
    },
    "malformed_payload": {
        "label": "Malformed Payload",
        "severity": "critical",
        "badge_class": "malformed_payload",
        "tip": "Emit one JSON object per line with a string event name and properties object.",
    },
    "funnel_break": {
        "label": "Funnel Break",
        "severity": "critical",
        "badge_class": "funnel",
        "tip": "Fire funnel steps in their declared order and verify the shared user identifier.",
    },
    "missing_values": {
        "label": "Missing Values",
        "severity": "warning",
        "badge_class": "missing",
        "tip": "Review blank values and decide whether to fill, drop, or retain them.",
    },
    "duplicate_rows": {
        "label": "Duplicate Rows",
        "severity": "warning",
        "badge_class": "duplicate",
        "tip": "Deduplicate rows at ingestion or verify that repeated records are intentional.",
    },
}


def display_label(break_type: str) -> str:
    metadata = BREAK_TYPES.get(break_type)
    return metadata["label"] if metadata else break_type


def badge_class(break_type: str) -> str:
    metadata = BREAK_TYPES.get(break_type)
    return metadata["badge_class"] if metadata else "unknown"


POINTS_PER_BREAK = 10


def health_score_from_findings(findings_count: int) -> int:
    """Canonical health math: 100 minus POINTS_PER_BREAK per finding, clamped to [0, 100]."""
    return max(0, min(100, 100 - findings_count * POINTS_PER_BREAK))


def health_score_to_band(health_score: int) -> str:
    """Map a health score to a color band: green (>=90), yellow (70-89), red (<70)."""
    if health_score >= 90:
        return "green"
    if health_score >= 70:
        return "yellow"
    return "red"
