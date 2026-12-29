"""Resilient, non-blocking webhook triggers for audit outcomes."""

from __future__ import annotations

import logging
import threading
from typing import Any

import requests

from src.contracts import RunOutcome
from src.egress import public_finding

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 5.0


def _build_payload(outcome: RunOutcome) -> dict[str, Any]:
    """Webhook payload matches latest_audit.json: sanitized findings only."""
    return {
        "health_score": outcome.result.get("health_score"),
        "total_events": outcome.event_count,
        "findings": [public_finding(f) for f in outcome.result.get("findings", [])],
        "duration_ms": outcome.duration_ms,
    }


def _fire_sync(url: str, payload: dict[str, Any], timeout: float) -> None:
    """Fire the webhook synchronously. Raises on network errors."""
    response = requests.post(
        url,
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    response.raise_for_status()


def fire_audit_webhook(
    outcome: RunOutcome,
    webhook_url: str | None,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    background: bool = True,
) -> None:
    """Fire a webhook. Never raises; logs failures. background=False runs inline."""
    if not webhook_url:
        return

    payload = _build_payload(outcome)

    def _target() -> None:
        try:
            _fire_sync(webhook_url, payload, timeout)
            logger.info("Webhook fired successfully to %s", webhook_url)
        except Exception as exc:
            logger.warning("Webhook failed to %s: %s", webhook_url, exc)

    if background:
        threading.Thread(target=_target, daemon=True).start()
    else:
        _target()
