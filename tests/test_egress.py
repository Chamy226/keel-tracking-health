"""One egress boundary, shared by scorer, AI prompts, and webhooks."""

from src import egress
from src.ai_summary import SAFE_FIELDS, _safe_finding
from src.scorer import _public_finding


def test_allowlist_is_shared():
    assert SAFE_FIELDS is egress.SAFE_FIELDS
    assert _safe_finding is egress.safe_finding


def test_public_finding_drops_values_and_emails():
    finding = {
        "event_name": "ada@example.com",
        "break_type": "pii",
        "property_name": "phone",
        "detail": "ada@example.com",
    }
    expected = {"event_name": None, "break_type": "pii", "property_name": "identifier"}
    assert _public_finding(finding) == expected
    assert egress.public_finding(finding) == expected


def test_safe_finding_keeps_only_allowlisted_keys():
    out = egress.safe_finding(
        {
            "event_name": "signup",
            "break_type": "pii",
            "property_name": "plan",
            "detail": "x",
            "summary": "y",
        }
    )
    assert set(out) == {"event_name", "break_type", "property_name"}
