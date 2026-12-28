"""Taxonomy is typed, validated, and exportable as JSON Schema."""

from src.taxonomy import (
    BREAK_TYPES,
    BreakType,
    get_taxonomy_schema,
)


def test_taxonomy_validates_on_import():
    """If this test runs, the module imported successfully and Pydantic validated."""
    assert len(BREAK_TYPES) == 9
    for key, spec in BREAK_TYPES.items():
        assert isinstance(spec, BreakType)
        assert spec.label
        assert spec.severity in {"info", "warning", "critical"}
        assert spec.badge_class
        assert spec.tip


def test_taxonomy_schema_is_exportable():
    schema = get_taxonomy_schema()
    assert schema["type"] == "object"
    assert "breaks" in schema["properties"]
    assert "BreakType" in str(schema)


def test_all_break_types_have_unique_badge_classes():
    classes = [spec.badge_class for spec in BREAK_TYPES.values()]
    assert len(classes) == len(set(classes))
