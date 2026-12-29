"""Thin quality-gate wrapper around the DuckDB scorer."""

from __future__ import annotations

from pathlib import Path

from src.contracts import StepResult
from src.scorer import score
from src.taxonomy import BREAK_TYPES


def run_quality(
    dictionary_path: str | Path,
    events_path: str | Path | None = None,
    *,
    step_id: str = "quality_gate",
    tenant_id: str = "local",
    report_path: str | Path | None = None,
    summarize: bool = False,
    write_artifacts: bool = False,
) -> StepResult:
    """Run Keel's existing DuckDB audit and adapt it to a StepResult."""
    result = score(
        Path(dictionary_path),
        Path(events_path) if events_path is not None else None,
        Path(report_path) if report_path is not None else None,
        tenant_id=tenant_id,
        write_artifacts=write_artifacts,
        summarize=summarize,
    )
    findings = result["findings"]
    counts_by_type: dict[str, int] = {}
    table_data = []

    for finding in findings:
        break_type = str(finding.get("break_type") or "")
        metadata = BREAK_TYPES.get(break_type, {})
        counts_by_type[break_type] = counts_by_type.get(break_type, 0) + 1
        table_data.append(
            {
                "event_name": finding.get("event_name"),
                "property_name": finding.get("property_name"),
                "break_type": break_type,
                "label": metadata.label if metadata else break_type,
                "severity": metadata.severity if metadata else "warning",
                "tip": metadata.tip if metadata else "",
                "summary": finding.get("summary"),
            }
        )

    health_score = int(result["health_score"])
    critical_count = sum(
        count
        for break_type, count in counts_by_type.items()
        if (BREAK_TYPES[break_type].severity if break_type in BREAK_TYPES else "warning") == "critical"
    )
    if critical_count:
        status = "error"
        headline = f"Quality gate failed with {critical_count} critical finding(s)"
    elif findings:
        status = "warning"
        headline = f"Quality gate found {len(findings)} issue(s)"
    elif health_score == 100:
        status = "ok"
        headline = "Quality gate passed"
    else:
        status = "warning"
        headline = "Quality gate completed with warnings"

    return StepResult(
        step_id=step_id,
        status=status,
        headline=headline,
        metrics={
            "health_score": health_score,
            "finding_count": len(findings),
            "critical_count": critical_count,
            "counts_by_type": counts_by_type,
        },
        table_data=table_data,
        artifact_html=result.get("executive_summary") or None,
    )


run_quality_gate = run_quality
