"""Resilient, non-blocking webhook triggers for audit outcomes."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
import time
from typing import Any

import requests

from src.contracts import RunOutcome
from src.egress import public_finding

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 5.0
DEFAULT_RETRIES = 2


def idempotency_key(payload: dict[str, Any]) -> str:
    """Content-derived key so duplicate deliveries of the same audit dedupe."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _signature(wire_body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(
        secret.encode("utf-8"), wire_body, hashlib.sha256
    ).hexdigest()


def _build_payload(outcome: RunOutcome) -> dict[str, Any]:
    """Webhook payload matches latest_audit.json: sanitized findings only."""
    return {
        "health_score": outcome.result.get("health_score"),
        "total_events": outcome.event_count,
        "findings": [public_finding(f) for f in outcome.result.get("findings", [])],
        "duration_ms": outcome.duration_ms,
    }


def _fire_sync(
    url: str,
    payload: dict[str, Any],
    timeout: float,
    secret: str | None,
    retries: int,
) -> None:
    wire_body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-Keel-Idempotency-Key": idempotency_key(payload),
    }
    if secret:
        headers["X-Keel-Signature"] = _signature(wire_body, secret)
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = requests.post(
                url, json=payload, headers=headers, timeout=timeout
            )
            response.raise_for_status()
            return
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.05 * (attempt + 1))
    raise last_exc


def fire_audit_webhook(
    outcome: RunOutcome,
    webhook_url: str | None,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    background: bool = True,
    secret: str | None = None,
    retries: int = DEFAULT_RETRIES,
) -> None:
    """Fire a webhook. Never raises; logs failures. background=False runs inline."""
    if not webhook_url:
        return

    payload = _build_payload(outcome)

    def _target() -> None:
        try:
            _fire_sync(webhook_url, payload, timeout, secret, retries)
            logger.info("Webhook fired successfully to %s", webhook_url)
        except Exception as exc:
            logger.warning("Webhook failed to %s: %s", webhook_url, exc)

    if background:
        threading.Thread(target=_target, daemon=True).start()
    else:
        _target()
