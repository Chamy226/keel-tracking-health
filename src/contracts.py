"""Standard-library domain contracts for Keel workbench templates."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


Persona = Literal["analyst", "scientist", "engineer"]
StepInputType = Literal[
    "file_upload",
    "yaml_upload",
    "column_select",
    "threshold",
    "none",
]
StepStatus = Literal["ok", "warning", "error"]


@dataclass(frozen=True)
class TipSpec:
    text: str


@dataclass(frozen=True)
class StepSpec:
    id: str
    title: str
    description: str
    operation_key: str
    input_type: StepInputType
    tip: TipSpec
    optional: bool = False


@dataclass(frozen=True)
class TemplateSpec:
    id: str
    title: str
    persona: Persona
    family: str
    summary: str
    steps: list[StepSpec]
    reusable_from_keel: bool = False


@dataclass(frozen=True)
class StepResult:
    step_id: str
    status: StepStatus
    headline: str
    metrics: dict = field(default_factory=dict)
    table_data: list[dict] | None = None
    artifact_html: str | None = None


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    template_id: str
    persona: Persona
    created_at: datetime
    health_score: int | None
    summary: str


@dataclass(frozen=True)
class RunOutcome:
    """One finished audit or profile run, in a UI-independent shape."""

    mode: str
    result: dict
    report_html: str
    event_count: int
    artifacts: dict = field(default_factory=dict)
    duration_ms: int | None = None
    run_id: str = ""
    input_hash: str = ""


@dataclass(frozen=True)
class Finding:
    """One detected break, typed at construction."""

    event_id: int
    event_name: str | None
    break_type: str
    property_name: str | None
    detail: str
    summary: str
    fix_snippet: str = ""
