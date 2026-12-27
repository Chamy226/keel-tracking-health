"""Finding is the typed schema behind every finding payload."""

from dataclasses import asdict, fields

from src.contracts import Finding


def _finding() -> Finding:
    return Finding(
        event_id=3,
        event_name="signup",
        break_type="missing_property",
        property_name="plan",
        detail="required property is missing",
        summary="Line 3 signup: missing required property 'plan'.",
    )


def test_finding_field_set_is_stable():
    names = [f.name for f in fields(Finding)]
    assert names == [
        "event_id",
        "event_name",
        "break_type",
        "property_name",
        "detail",
        "summary",
        "fix_snippet",
    ]


def test_finding_serializes_to_wire_shape():
    payload = asdict(_finding())
    assert payload["event_id"] == 3
    assert payload["fix_snippet"] == ""
    assert set(payload) == {f.name for f in fields(Finding)}


def test_describe_reads_typed_finding():
    from src.scorer import describe

    assert describe(_finding()) == "Line 3 signup: missing required property 'plan'."


def test_scorer_findings_match_contract(tmp_path, monkeypatch):
    from src.scorer import score

    monkeypatch.delenv("OUTPUT_DIR", raising=False)
    monkeypatch.delenv("KEEL_DUCKDB_PATH", raising=False)
    dictionary = tmp_path / "dictionary.yaml"
    events = tmp_path / "events.jsonl"
    dictionary.write_text(
        "events:\n  signup:\n    required:\n      plan: string\n", encoding="utf-8"
    )
    events.write_text('{"event": "signup", "properties": {}}\n', encoding="utf-8")
    result = score(dictionary, events, summarize=False)
    contract_fields = {f.name for f in fields(Finding)}
    assert result["findings"]
    for payload in result["findings"]:
        assert set(payload) == contract_fields
