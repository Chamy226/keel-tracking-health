"""Thin profiling wrapper around the existing profiler."""

from __future__ import annotations

from pathlib import Path

from src.contracts import StepResult
from src.profiler import profile_dataset
from src.taxonomy import BREAK_TYPES


def profile_data(
    file_path: str | Path,
    *,
    step_id: str = "profile_data",
) -> StepResult:
    """Profile a dataset and adapt it to a StepResult."""
    result = profile_dataset(str(file_path))
    findings = result["findings"]
    table_data = []

    for finding in findings:
        break_type = str(finding.get("break_type") or "")
        metadata = BREAK_TYPES.get(break_type, {})
        table_data.append(
            {
                "break_type": break_type,
                "label": metadata.label if metadata else break_type,
                "severity": metadata.severity if metadata else "warning",
                "tip": metadata.tip if metadata else "",
                "detail": finding.get("detail"),
                "missing_count": finding.get("missing_count"),
                "unique_count": finding.get("unique_count"),
                "inferred_type": finding.get("inferred_type"),
                "count": finding.get("count"),
            }
        )

    status = "warning" if findings else "ok"
    headline = (
        f"Profile found {len(findings)} issue(s)"
        if findings
        else "Profile found no missing values or duplicate rows"
    )

    return StepResult(
        step_id=step_id,
        status=status,
        headline=headline,
        metrics={
            "health_score": int(result["health_score"]),
            "row_count": int(result["row_count"]),
            "column_count": len(result["columns"]),
            "duplicate_rows": int(result["duplicate_rows"]),
            "finding_count": len(findings),
        },
        table_data=table_data,
        artifact_html=result.get("executive_summary") or None,
    )
