"""Orchestrate one audit or profile run. UI-free by design."""

from __future__ import annotations

import hashlib
import html
import shutil
import tempfile
import uuid
from pathlib import Path

from src.contracts import RunOutcome
from src.ingest import normalize_to_jsonl
from src.profiler import profile_dataset
from src.scorer import score
from src.webhooks import fire_audit_webhook

ROOT = Path(__file__).resolve().parents[1]


class IngestError(ValueError):
    """Uploaded bytes could not be normalized into events.jsonl."""


def _count_lines(path: Path) -> int:
    return sum(
        1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    )


def _prepare_events_file(temp_dir: Path, events_bytes: bytes, events_name: str) -> Path:
    """Return events.jsonl, converting CSV and Excel inside the session directory."""
    extension = Path(events_name).suffix.lower()
    events_path = temp_dir / "events.jsonl"
    if extension in {".jsonl", ".json"}:
        events_path.write_bytes(events_bytes)
        return events_path
    raw_path = temp_dir / f"upload{extension or '.bin'}"
    raw_path.write_bytes(events_bytes)
    try:
        normalize_to_jsonl(str(raw_path), str(events_path))
    except Exception as exc:
        raise IngestError(f"Could not read that events file. {exc}") from exc
    return events_path


def _profile_report_html(profile: dict) -> str:
    items = "".join(
        f"<li>{html.escape(str(finding.get('detail') or ''))}</li>"
        for finding in profile.get("findings") or []
    )
    return (
        "<!DOCTYPE html><html><body>"
        f"<h1>Data Quality Score {int(profile['health_score'])}</h1>"
        f"<p>{html.escape(profile.get('executive_summary') or '')}</p>"
        f"<ul>{items}</ul></body></html>"
    )


def _outcome(mode: str, result: dict, report_path: Path, events_path: Path) -> RunOutcome:
    return RunOutcome(
        mode=mode,
        result=result,
        report_html=report_path.read_text(encoding="utf-8"),
        event_count=_count_lines(events_path),
        artifacts=result.get("artifacts") or {},
        duration_ms=result.get("duration_ms"),
        run_id=result.get("run_id") or "",
        input_hash=result.get("input_hash") or "",
    )


def run_audit(
    dictionary_bytes: bytes,
    events_bytes: bytes,
    events_name: str = "events.jsonl",
    *,
    session_id: str = "local",
    output_dir: Path | None = None,
    webhook_url: str | None = None,
    webhook_secret: str | None = None,
) -> RunOutcome:
    """Score one uploaded batch from a private directory, then delete it."""
    temp_dir = Path(tempfile.mkdtemp(prefix=f"keel-session-{session_id}-"))
    run_id = uuid.uuid4().hex
    input_hash = hashlib.sha256(
        dictionary_bytes + b"\x00" + events_bytes
    ).hexdigest()
    try:
        (temp_dir / "dictionary.yaml").write_bytes(dictionary_bytes)
        events_path = _prepare_events_file(temp_dir, events_bytes, events_name)
        report_path = temp_dir / "report.html"
        result = score(
            temp_dir,
            report_path=report_path,
            tenant_id=session_id,
            output_dir=output_dir,
            run_id=run_id,
            input_hash=input_hash,
        )
        outcome = _outcome("audit", result, report_path, events_path)
        fire_audit_webhook(outcome, webhook_url, secret=webhook_secret)
        return outcome
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def run_profile(
    events_bytes: bytes, events_name: str, *, session_id: str = "local"
) -> RunOutcome:
    """Profile one uploaded table from a private directory, then delete it."""
    temp_dir = Path(tempfile.mkdtemp(prefix=f"keel-session-{session_id}-"))
    run_id = uuid.uuid4().hex
    input_hash = hashlib.sha256(events_bytes).hexdigest()
    try:
        extension = Path(events_name).suffix.lower() or ".csv"
        raw_path = temp_dir / f"upload{extension}"
        raw_path.write_bytes(events_bytes)
        profile = profile_dataset(str(raw_path))
        return RunOutcome(
            mode="profile",
            result=profile,
            report_html=_profile_report_html(profile),
            event_count=int(profile["row_count"]),
            run_id=run_id,
            input_hash=input_hash,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def demo_available() -> bool:
    """True when the generated 10,000-event demo batch exists on disk."""
    return (ROOT / "data" / "massive_dictionary.yaml").exists() and (
        ROOT / "data" / "massive_events.jsonl"
    ).exists()


def run_demo(*, session_id: str = "local", output_dir: Path | None = None) -> RunOutcome:
    """Score the generated 10,000-event demo batch. Requires data/ to exist."""
    if not demo_available():
        raise FileNotFoundError(
            "Demo data is not generated in this deployment. Run generate_massive_demo.py."
        )
    run_id = uuid.uuid4().hex
    input_hash = hashlib.sha256(
        (ROOT / "data" / "massive_dictionary.yaml").read_bytes()
        + b"\x00"
        + (ROOT / "data" / "massive_events.jsonl").read_bytes()
    ).hexdigest()
    temp_dir = Path(tempfile.mkdtemp(prefix=f"keel-session-{session_id}-"))
    try:
        dictionary_path = ROOT / "data" / "massive_dictionary.yaml"
        events_path = ROOT / "data" / "massive_events.jsonl"
        report_path = temp_dir / "report.html"
        result = score(
            dictionary_path,
            events_path,
            report_path,
            tenant_id=session_id,
            output_dir=output_dir,
            run_id=run_id,
            input_hash=input_hash,
        )
        return _outcome("audit", result, report_path, events_path)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
