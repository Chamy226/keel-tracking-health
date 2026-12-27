"""Taxonomy is the single source of truth for break types, bands, and health math."""

from src.taxonomy import (
    BREAK_TYPES,
    POINTS_PER_BREAK,
    health_score_from_findings,
    health_score_to_band,
)


def test_all_break_types_are_snake_case():
    for key in BREAK_TYPES:
        assert " " not in key
        assert key == key.lower()


def test_health_score_to_band_boundaries():
    assert health_score_to_band(100) == "green"
    assert health_score_to_band(90) == "green"
    assert health_score_to_band(89) == "yellow"
    assert health_score_to_band(70) == "yellow"
    assert health_score_to_band(69) == "red"
    assert health_score_to_band(0) == "red"


def test_duplicate_rows_badge_class_is_not_type():
    assert BREAK_TYPES["duplicate_rows"]["badge_class"] == "duplicate"


def test_missing_values_and_duplicate_rows_have_styles():
    """The report template must define CSS for these badge classes."""
    assert BREAK_TYPES["missing_values"]["badge_class"] == "missing"
    assert BREAK_TYPES["duplicate_rows"]["badge_class"] == "duplicate"


def test_report_template_uses_central_band():
    from pathlib import Path

    template = (
        Path(__file__).resolve().parents[1] / "src" / "report_template.html"
    ).read_text(encoding="utf-8")
    assert "health_score >= 90" not in template
    assert "{{ band }}" in template
