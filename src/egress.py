"""Single egress sanitization boundary. Nothing leaves the machine unfiltered."""

from __future__ import annotations

SAFE_FIELDS = ("event_name", "break_type", "property_name")
SENSITIVE_PROPERTY_NAMES = {"email", "phone", "name", "user_id"}


def safe_finding(finding: dict) -> dict:
    """Fields that may leave the machine. Values, emails, and user ids stay behind."""
    safe = {}
    for key in SAFE_FIELDS:
        value = finding.get(key)
        if isinstance(value, str) and "@" in value:
            value = None
        safe[key] = value
    property_name = safe.get("property_name")
    if isinstance(property_name, str) and property_name.lower() in SENSITIVE_PROPERTY_NAMES:
        safe["property_name"] = "identifier"
    return safe


def public_finding(finding: dict) -> dict:
    """Allowlist plus a second @-scrub for any surviving string field."""
    safe = safe_finding(finding)
    for key, value in safe.items():
        if isinstance(value, str) and "@" in value:
            safe[key] = None
    return safe
