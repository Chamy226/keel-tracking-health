"""Registry and lookup helpers for workbench templates."""

from __future__ import annotations

from src.contracts import Persona, TemplateSpec
from src.ops.clean import drop_duplicates, fill_or_drop_nulls, normalize_columns
from src.ops.profile import profile_data
from src.ops.quality import run_quality

OPERATION_REGISTRY = {
    "quality_gate": run_quality,
    "profile_data": profile_data,
    "normalize_columns": normalize_columns,
    "drop_duplicates": drop_duplicates,
    "fill_or_drop_nulls": fill_or_drop_nulls,
}

OPERATION_KEYS = frozenset(OPERATION_REGISTRY)


def list_templates(persona: Persona | str | None = None) -> list[TemplateSpec]:
    """Return starter templates, optionally filtered by persona."""
    from .starter_templates import STARTER_TEMPLATES

    if persona is None:
        return list(STARTER_TEMPLATES)
    return [template for template in STARTER_TEMPLATES if template.persona == persona]


def get_template(template_id: str) -> TemplateSpec | None:
    """Return a template by id, accepting case-insensitive ids."""
    normalized = template_id.strip().upper()
    for template in list_templates():
        if template.id.upper() == normalized:
            return template
    return None


def validate_template(template: TemplateSpec) -> None:
    """Raise ValueError if a template references an unregistered operation."""
    missing = [
        step.operation_key
        for step in template.steps
        if step.operation_key not in OPERATION_REGISTRY
    ]
    if missing:
        raise ValueError(
            f"Template '{template.id}' uses unregistered operation keys: "
            + ", ".join(sorted(set(missing)))
        )


def validate_operation_keys(template: TemplateSpec) -> None:
    """Alias with an explicit operation-key validation name."""
    validate_template(template)


def validate_registry() -> None:
    """Validate every starter template against the operation registry."""
    for template in list_templates():
        validate_template(template)
