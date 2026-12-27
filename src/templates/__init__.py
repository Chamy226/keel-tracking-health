"""Starter template definitions and registry for the Keel workbench."""

from .registry import (
    get_template,
    list_templates,
    validate_registry,
    validate_template,
)
from .starter_templates import STARTER_TEMPLATES

__all__ = [
    "STARTER_TEMPLATES",
    "get_template",
    "list_templates",
    "validate_registry",
    "validate_template",
]
