"""Webhook wiring: CLI flags, env defaults, idempotency, signatures."""

import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from src.cli import cli
from src.contracts import RunOutcome
from src.webhooks import fire_audit_webhook, idempotency_key

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _outcome() -> RunOutcome:
    return RunOutcome(
        mode="audit",
        result={"health_score": 90, "findings": []},
        report_html="",
        event_count=1,
        duration_ms=1,
    )


def test_cli_passes_webhook_url_and_secret(monkeypatch):
    monkeypatch.setenv("KEEL_WEBHOOK_SECRET", "s3cret")
    with patch("src.service.fire_audit_webhook") as mock_fire:
        result = CliRunner().invoke(
            cli,
            [
                "audit",
                str(FIXTURES / "dictionary.yaml"),
                str(FIXTURES / "events.jsonl"),
                "--webhook-url",
                "https://example.com/hook",
            ],
        )
    assert result.exit_code == 0
    assert mock_fire.call_args.args[1] == "https://example.com/hook"
    assert mock_fire.call_args.kwargs["secret"] == "s3cret"


def test_cli_webhook_url_defaults_to_env(monkeypatch):
    monkeypatch.setenv("KEEL_WEBHOOK_URL", "https://env.example/hook")
    with patch("src.service.fire_audit_webhook") as mock_fire:
        result = CliRunner().invoke(
            cli,
            ["audit", str(FIXTURES / "dictionary.yaml"), str(FIXTURES / "events.jsonl")],
        )
    assert result.exit_code == 0
    assert mock_fire.call_args.args[1] == "https://env.example/hook"


def test_idempotency_key_is_content_derived():
    a = {"health_score": 50, "findings": []}
    b = {"findings": [], "health_score": 50}
    assert idempotency_key(a) == idempotency_key(b)
    assert idempotency_key(a) != idempotency_key({"health_score": 51, "findings": []})


def test_signature_header_when_secret_set():
    with patch("src.webhooks.requests.post") as mock_post:
        mock_post.return_value.raise_for_status = lambda: None
        fire_audit_webhook(
            _outcome(),
            "https://example.com/hook",
            background=False,
            secret="s3cret",
            retries=0,
        )
        headers = mock_post.call_args.kwargs["headers"]
        payload = mock_post.call_args.kwargs["json"]
        expected = "sha256=" + hmac.new(
            b"s3cret", json.dumps(payload).encode(), hashlib.sha256
        ).hexdigest()
        assert headers["X-Keel-Signature"] == expected
        assert headers["X-Keel-Idempotency-Key"] == idempotency_key(payload)
