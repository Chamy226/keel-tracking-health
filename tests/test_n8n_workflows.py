"""n8n workflows: valid JSON, honest failures, allowlist parity."""

import json
from pathlib import Path

from src.ai_summary import SAFE_FIELDS

N8N = Path(__file__).resolve().parents[1] / "n8n"


def _load(name):
    return json.loads((N8N / name).read_text(encoding="utf-8"))


def _node(doc, name):
    return next(n for n in doc["nodes"] if n["name"] == name)


def test_all_workflows_parse_and_wiring_is_valid():
    for path in sorted(N8N.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        names = {n["name"] for n in doc["nodes"]}
        for source, outputs in doc.get("connections", {}).items():
            assert source in names
            for branch in outputs.get("main", []):
                for edge in branch:
                    assert edge["node"] in names


def test_digest_reader_never_fabricates_health():
    doc = _load("keel-daily-health-digest.json")
    code = _node(doc, "Read Latest Audit")["parameters"]["jsCode"]
    assert "health_score: 100" not in code
    assert "audit_available: false" in code
    assert "health_score: null" in code


def test_digest_sanitizer_matches_python_allowlist():
    doc = _load("keel-daily-health-digest.json")
    code = _node(doc, "Sanitize Findings")["parameters"]["jsCode"]
    for field in SAFE_FIELDS:
        assert f'"{field}"' in code


def test_digest_groq_failure_does_not_kill_workflow():
    doc = _load("keel-daily-health-digest.json")
    assert _node(doc, "Summarize with Groq").get("onError") == "continueRegularOutput"


def test_critical_alert_copy_is_conditional():
    doc = _load("keel-critical-alert.json")
    code = _node(doc, "Normalize Alert")["parameters"]["jsCode"]
    assert "PII leak detected or severe schema break" not in code
    assert "reasons" in code
