import importlib.util
import json
import shutil
import tempfile

import pytest
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

from src.scorer import score

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

EXPECTED = {
    ("unknown_event", "page_view", None),
    ("missing_property", "purchase", "amount"),
    ("type_mismatch", "purchase", "amount"),
    ("missing_property", "signup", "email"),
    ("pii", "signup", "email"),
}


def test_detects_exactly_five_planted_bugs(tmp_path):
    report_path = tmp_path / "report.html"
    result = score(
        FIXTURES / "dictionary.yaml",
        FIXTURES / "events.jsonl",
        report_path,
    )

    found = {
        (finding["break_type"], finding["event_name"], finding["property_name"])
        for finding in result["findings"]
    }

    assert found == EXPECTED
    assert len(result["findings"]) == 5
    counts = {}
    for finding in result["findings"]:
        counts[finding["break_type"]] = counts.get(finding["break_type"], 0) + 1
    assert counts == {
        "missing_property": 2,
        "type_mismatch": 1,
        "unknown_event": 1,
        "pii": 1,
    }
    assert result["health_score"] == 50
    assert result["indicator"] in {"red", "yellow", "green"}

    html = report_path.read_text()
    visible = unescape(html)
    assert "<strong>50</strong>" in html
    assert "red" in html
    for _break_type, event_name, property_name in EXPECTED:
        assert event_name in visible
        if property_name is not None:
            assert property_name in visible
    for finding in result["findings"]:
        assert finding["summary"] in visible


def test_funnel_breaks_when_a_user_skips_a_step(tmp_path):
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "\n".join(
            [
                '{"event": "checkout_started", "properties": {"user_id": "skip_cart"}}',
                '{"event": "purchase", "properties": {"user_id": "skip_checkout", "amount": 20, "currency": "USD"}}',
                '{"event": "add_to_cart", "properties": {"user_id": "complete"}}',
                '{"event": "checkout_started", "properties": {"user_id": "complete"}}',
                '{"event": "purchase", "properties": {"user_id": "complete", "amount": 9, "currency": "USD"}}',
            ]
        )
        + "\n"
    )

    result = score(
        FIXTURES / "dictionary.yaml",
        events_path,
        tmp_path / "report.html",
    )
    found = {
        (finding["break_type"], finding["event_name"], finding["property_name"])
        for finding in result["findings"]
    }

    assert found == {
        ("funnel_break", "checkout_started", "add_to_cart"),
        ("funnel_break", "purchase", "checkout_started"),
        ("unexpected_property", "purchase", "user_id"),
    }
    assert len(result["findings"]) == 4
    assert result["health_score"] == 60
    for finding in result["findings"]:
        if finding["break_type"] == "funnel_break":
            assert finding["detail"] == (
                f"reached {finding['event_name']} without {finding['property_name']}"
            )
            assert "@" not in finding["detail"]
            assert "skip_" not in finding["detail"]


def test_generated_dataset_flags_unexpected_color(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "test_dataset", FIXTURES / "sample_dataset.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()

    report_path = tmp_path / "report.html"
    result = score(
        FIXTURES / "test_dictionary.yaml",
        FIXTURES / "test_events.jsonl",
        report_path,
    )
    found = {
        (finding["break_type"], finding["event_name"], finding["property_name"])
        for finding in result["findings"]
    }

    assert {
        ("type_mismatch", "purchase_completed", "total_amount"),
        ("pii", "user_signed_up", "email"),
        ("missing_property", "checkout_started", "cart_value"),
        ("unexpected_property", "add_to_cart", "color"),
        ("unknown_event", "legacy_page_view", None),
    } == found
    assert len(result["findings"]) == 5
    assert result["health_score"] == 50
    rendered = " ".join(finding["detail"] + finding["summary"] for finding in result["findings"])
    assert "lina.osei@gmail.com" not in rendered

    html = report_path.read_text()
    visible = unescape(html)
    assert 'class="badge unexpected_property"' in html
    assert "Unexpected Property" in visible
    assert "color" in visible


def test_invalid_timestamp_is_a_type_mismatch(tmp_path):
    dictionary_path = tmp_path / "dictionary.yaml"
    events_path = tmp_path / "events.jsonl"
    dictionary_path.write_text(
        "events:\n  purchase:\n    required:\n      occurred_at: timestamp\n      amount: number\n"
    )
    events_path.write_text(
        "\n".join(
            [
                '{"event": "purchase", "properties": {"occurred_at": "2026-12-01T03:00:00Z", "amount": 10}}',
                '{"event": "purchase", "properties": {"occurred_at": "yesterday", "amount": 10}}',
            ]
        )
        + "\n"
    )

    result = score(dictionary_path, events_path)
    mismatches = [
        finding for finding in result["findings"] if finding["break_type"] == "type_mismatch"
    ]

    assert len(mismatches) == 1
    assert mismatches[0]["event_id"] == 2
    assert mismatches[0]["property_name"] == "occurred_at"
    assert mismatches[0]["detail"] == "expected timestamp but got string"
    assert result["health_score"] == 90


def test_pii_flags_real_contact_values_only(tmp_path):
    dictionary_path = tmp_path / "dictionary.yaml"
    events_path = tmp_path / "events.jsonl"
    dictionary_path.write_text(
        "events:\n  signup:\n    required:\n      user_id: string\n      email: string\n      phone: string\n      name: string\n"
    )
    events_path.write_text(
        "\n".join(
            [
                '{"event": "signup", "properties": {"user_id": "3f2b8c1e-6a4d-4e2f-9b7a-1c5d8e0f2a31", "email": "redacted", "phone": "redacted", "name": "Ada"}}',
                '{"event": "signup", "properties": {"user_id": "user@handle", "email": "ada@example.com", "phone": "+66 81 234 5678", "name": "Ada"}}',
            ]
        )
        + "\n"
    )

    result = score(dictionary_path, events_path)
    pii = {
        (finding["event_id"], finding["property_name"])
        for finding in result["findings"]
        if finding["break_type"] == "pii"
    }

    assert pii == {(2, "email"), (2, "phone")}
    assert result["health_score"] == 80


def test_score_reads_a_session_directory(tmp_path):
    source = tmp_path / "keel-session-test"
    source.mkdir()
    (source / "dictionary.yaml").write_text((FIXTURES / "dictionary.yaml").read_text())
    (source / "events.jsonl").write_text((FIXTURES / "events.jsonl").read_text())

    via_files = score(FIXTURES / "dictionary.yaml", FIXTURES / "events.jsonl")
    via_dir = score(source, tenant_id="tenant-a")

    assert via_dir["health_score"] == via_files["health_score"]
    assert len(via_dir["findings"]) == len(via_files["findings"])


def test_malformed_lines_become_findings(tmp_path):
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "\n".join(
            [
                "{",
                "null",
                "{}",
                '{"event": "purchase"}',
                '{"event": "purchase", "properties": {"amount": 10, "currency": "USD"}}',
            ]
        )
        + "\n"
    )

    result = score(FIXTURES / "dictionary.yaml", events_path, tmp_path / "report.html")
    malformed = [finding for finding in result["findings"] if finding["break_type"] == "malformed_payload"]

    assert len(malformed) == 4
    assert result["health_score"] == 60
    assert "Malformed Payload" in unescape(tmp_path.joinpath("report.html").read_text())


def test_prompt_sends_only_safe_fields(monkeypatch):
    captured = []

    class _Message:
        content = "ok"

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]

    def _create(**kwargs):
        captured.append(kwargs["messages"][0]["content"])
        return _Response()

    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    monkeypatch.setattr("src.ai_summary.read_api_key", lambda: "sk-test")
    monkeypatch.setattr("src.ai_summary.openai.chat.completions.create", _create)

    from src.ai_summary import generate_fix_snippet, generate_summary

    finding = {
        "event_name": "signup",
        "break_type": "funnel_break",
        "property_name": "add_to_cart",
        "detail": "user lina.osei@gmail.com reached signup without add_to_cart",
        "summary": "email lina.osei@gmail.com",
    }
    generate_summary([finding])
    generate_fix_snippet(finding)

    assert captured
    for prompt in captured:
        assert "lina.osei@gmail.com" not in prompt
        assert "signup" in prompt
        assert "add_to_cart" in prompt


def test_email_shaped_event_name_never_reaches_the_model(monkeypatch):
    captured = []

    class _Message:
        content = "ok"

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]

    def _create(**kwargs):
        captured.append(kwargs["messages"][0]["content"])
        return _Response()

    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    monkeypatch.setattr("src.ai_summary.read_api_key", lambda: "sk-test")
    monkeypatch.setattr("src.ai_summary.openai.chat.completions.create", _create)

    from src.ai_summary import generate_fix_snippet, generate_summary

    finding = {
        "event_name": "ada@example.com",
        "break_type": "unknown_event",
        "property_name": "email",
        "detail": "ada@example.com",
    }
    generate_summary([finding])
    generate_fix_snippet(finding)

    assert captured
    for prompt in captured:
        assert "@" not in prompt
        assert "ada" not in prompt
        assert "email" not in prompt
        assert "identifier" in prompt


def test_latest_audit_replaces_a_unique_temp_file(tmp_path):
    from src.scorer import _write_latest_audit

    _write_latest_audit(
        50,
        2,
        [
            {
                "event_name": "ada@example.com",
                "break_type": "unknown_event",
                "property_name": "email",
                "detail": "ada@example.com",
            }
        ],
        output_dir=tmp_path,
    )

    written = json.loads((tmp_path / "latest_audit.json").read_text())
    assert written == {
        "health_score": 50,
        "total_events": 2,
        "findings": [
            {
                "event_name": None,
                "break_type": "unknown_event",
                "property_name": "identifier",
            }
        ],
    }
    assert list(tmp_path.glob("*.json.tmp")) == []


def test_latest_audit_survives_a_volume_error(tmp_path, monkeypatch, capsys):
    from src.scorer import _write_latest_audit

    def _boom(*_args, **_kwargs):
        raise OSError("read-only")

    monkeypatch.setattr("src.scorer.os.replace", _boom)
    _write_latest_audit(10, 1, [], output_dir=tmp_path)

    assert not (tmp_path / "latest_audit.json").exists()
    assert "Failed to write latest_audit.json" in capsys.readouterr().out
    assert list(tmp_path.glob("*.json.tmp")) == []


def test_score_can_skip_models_and_artifact_writes(tmp_path, monkeypatch):
    def _boom(*_args, **_kwargs):
        raise AssertionError("model should not be called")

    monkeypatch.setattr("src.scorer.generate_summary", _boom)
    monkeypatch.setattr("src.scorer.generate_fix_snippet", _boom)
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("KEEL_DUCKDB_PATH", str(tmp_path / "keel.duckdb"))

    result = score(
        FIXTURES / "dictionary.yaml",
        FIXTURES / "events.jsonl",
        write_artifacts=False,
        summarize=False,
    )

    assert result["health_score"] == 50
    assert result["executive_summary"] == ""
    assert not (tmp_path / "out" / "latest_audit.json").exists()
    assert not (tmp_path / "keel.duckdb").exists()


def test_dictionary_without_events_map_does_not_crash(tmp_path):
    dictionary_path = tmp_path / "dictionary.yaml"
    dictionary_path.write_text("name: bare\n", encoding="utf-8")
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        '{"event": "purchase", "properties": {"amount": 1, "currency": "USD"}}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="events map"):
        score(dictionary_path, events_path)

    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    app.run()
    visible = " ".join((item.value or "") for item in app.markdown)
    assert "Upload your event dictionary and JSONL logs in the sidebar to begin the audit." in visible
    uploaders = list(app.sidebar.file_uploader)
    uploaders[0].upload("dictionary.yaml", b"name: bare\n")
    uploaders[1].upload("events.jsonl", events_path.read_bytes()).run()
    next(button for button in app.sidebar.button if button.label == "Run Audit").click().run()

    visible = " ".join((item.value or "") for item in app.markdown)
    assert not app.exception
    assert app.session_state["view"] == "home"
    assert "Invalid Dictionary Format" in visible
    assert "valid 'events' map" in visible


def test_malformed_json_does_not_crash(tmp_path):
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "\n".join(
            [
                "{}",
                "null",
                '{"event": "purchase"',
                '{"event": "purchase", "properties": {"amount": 12, "currency": "USD"}}',
            ]
        )
        + "\n"
    )

    result = score(FIXTURES / "dictionary.yaml", events_path, tmp_path / "report.html")
    malformed = [
        finding for finding in result["findings"] if finding["break_type"] == "malformed_payload"
    ]

    assert {finding["event_id"] for finding in malformed} == {1, 2, 3}
    assert all(finding["event_id"] != 4 for finding in malformed)
    assert not any(finding["event_id"] == 4 for finding in result["findings"])
    assert result["health_score"] == 70


def test_no_pii_in_llm_prompt(tmp_path, monkeypatch):
    captured = []

    class _Message:
        content = "ok"

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]

    def _create(**kwargs):
        captured.append(kwargs["messages"][0]["content"])
        return _Response()

    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: False)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    monkeypatch.setattr("src.ai_summary.read_api_key", lambda: "sk-test")
    monkeypatch.setattr("src.ai_summary.openai.chat.completions.create", _create)

    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        json.dumps(
            {
                "event": "purchase",
                "properties": {
                    "user_id": "lina.osei@gmail.com",
                    "amount": 20,
                    "currency": "USD",
                },
            }
        )
        + "\n"
    )

    result = score(FIXTURES / "dictionary.yaml", events_path)
    assert any(finding["break_type"] == "funnel_break" for finding in result["findings"])
    assert captured
    for prompt in captured:
        assert "@" not in prompt
        assert "lina" not in prompt
        assert "user_id" not in prompt


def test_summary_uses_ollama_before_openai(monkeypatch):
    posted = {}

    class _Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"response": "Local summary."}

    def _post(url, json, timeout):
        posted["url"] = url
        posted["body"] = json
        posted["timeout"] = timeout
        return _Response()

    def _openai(**kwargs):
        raise AssertionError("OpenAI should not be called when Ollama answers")

    monkeypatch.setattr("src.ai_summary._ollama_available", lambda: True)
    monkeypatch.setattr("src.ai_summary.has_api_key", lambda: True)
    monkeypatch.setattr("src.ai_summary.requests.post", _post)
    monkeypatch.setattr("src.ai_summary.openai.chat.completions.create", _openai)

    from src.ai_summary import generate_summary

    text = generate_summary(
        [
            {
                "event_name": "signup",
                "break_type": "pii",
                "property_name": "user_id",
                "detail": "lina.osei@gmail.com",
            }
        ]
    )

    assert text == "Local summary."
    assert posted["url"].endswith("/api/generate")
    assert posted["body"]["model"] == "llama3"
    assert posted["body"]["stream"] is False
    assert "user_id" not in posted["body"]["prompt"]
    assert "lina" not in posted["body"]["prompt"]
    assert "@" not in posted["body"]["prompt"]


def test_concurrent_session_isolation():
    dictionary = (FIXTURES / "dictionary.yaml").read_text()

    def audit(session_id: str, event_name: str, marker: str) -> dict:
        directory = Path(tempfile.mkdtemp(prefix=f"keel-session-{session_id}-"))
        try:
            (directory / "dictionary.yaml").write_text(dictionary)
            (directory / "events.jsonl").write_text(
                json.dumps({"event": event_name, "properties": {"marker": marker}}) + "\n"
            )
            on_disk = (directory / "events.jsonl").read_text()
            result = score(directory, tenant_id=session_id)
            return {
                "directory": str(directory),
                "on_disk": on_disk,
                "event_names": {finding["event_name"] for finding in result["findings"]},
            }
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        alpha = pool.submit(audit, "session-alpha", "alpha_session_event", "alpha-marker")
        beta = pool.submit(audit, "session-beta", "beta_session_event", "beta-marker")
        alpha_result = alpha.result()
        beta_result = beta.result()

    assert alpha_result["directory"] != beta_result["directory"]
    assert "keel-session-session-alpha-" in alpha_result["directory"]
    assert "keel-session-session-beta-" in beta_result["directory"]
    assert "alpha-marker" in alpha_result["on_disk"]
    assert "beta-marker" not in alpha_result["on_disk"]
    assert "beta-marker" in beta_result["on_disk"]
    assert "alpha-marker" not in beta_result["on_disk"]
    assert "alpha_session_event" in alpha_result["event_names"]
    assert "beta_session_event" not in alpha_result["event_names"]
    assert "beta_session_event" in beta_result["event_names"]
    assert "alpha_session_event" not in beta_result["event_names"]


def test_funnel_break_detects_steps_out_of_time_order(tmp_path):
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        "\n".join(
            [
                '{"event": "checkout_started", "properties": {"user_id": "chronological", "occurred_at": "2026-01-01T10:00:00Z"}}',
                '{"event": "purchase", "properties": {"user_id": "chronological", "amount": 20, "currency": "USD", "occurred_at": "2026-01-01T09:00:00Z"}}',
            ]
        )
        + "\n"
    )

    result = score(
        FIXTURES / "dictionary.yaml",
        events_path,
        tmp_path / "report.html",
    )

    assert any(
        finding["break_type"] == "funnel_break"
        and finding["event_name"] == "purchase"
        for finding in result["findings"]
    )
