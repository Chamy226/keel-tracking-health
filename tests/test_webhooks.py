"""Webhook triggers are resilient, deterministic, and sanitized."""

import json
from unittest.mock import patch

from src.contracts import RunOutcome
from src.webhooks import fire_audit_webhook


def _fake_outcome() -> RunOutcome:
    return RunOutcome(
        mode="audit",
        result={"health_score": 90, "findings": []},
        report_html="<html></html>",
        event_count=10,
        duration_ms=100,
    )


def test_fire_audit_webhook_does_nothing_without_url():
    fire_audit_webhook(_fake_outcome(), None)


def test_fire_audit_webhook_sanitizes_payload():
    with patch("src.webhooks.requests.post") as mock_post:
        mock_post.return_value.raise_for_status = lambda: None
        outcome = RunOutcome(
            mode="audit",
            result={
                "health_score": 50,
                "findings": [
                    {
                        "event_name": "ada@example.com",
                        "break_type": "pii",
                        "property_name": "email",
                        "detail": "ada@example.com",
                        "summary": "email ada@example.com",
                    }
                ],
            },
            report_html="",
            event_count=1,
        )
        fire_audit_webhook(outcome, "https://example.com/hook", background=False)
        payload = mock_post.call_args.kwargs["json"]
        assert payload["findings"][0] == {
            "event_name": None,
            "break_type": "pii",
            "property_name": "identifier",
        }
        assert "ada" not in json.dumps(payload)


def test_fire_audit_webhook_never_raises_on_network_error():
    with patch("src.webhooks.requests.post", side_effect=Exception("refused")):
        fire_audit_webhook(_fake_outcome(), "https://example.com/hook", background=False)


def test_payload_shape_matches_latest_audit():
    with patch("src.webhooks.requests.post") as mock_post:
        mock_post.return_value.raise_for_status = lambda: None
        fire_audit_webhook(_fake_outcome(), "https://example.com/hook", background=False)
        payload = mock_post.call_args.kwargs["json"]
        assert set(payload) == {"health_score", "total_events", "findings", "duration_ms"}
