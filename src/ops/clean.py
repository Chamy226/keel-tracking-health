"""Small pure-Pandas cleaning helpers."""

from __future__ import annotations

import re

import pandas as pd

from src.contracts import StepResult


def _snake_case(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9]+", "_", str(name).strip())
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    return text.strip("_").lower()


def drop_duplicates(
    frame: pd.DataFrame,
    *,
    step_id: str = "drop_duplicates",
    subset: list[str] | None = None,
) -> tuple[pd.DataFrame, StepResult]:
    """Drop duplicate rows and report the number removed."""
    before = len(frame)
    cleaned = frame.drop_duplicates(subset=subset).copy()
    removed = before - len(cleaned)
    return cleaned, StepResult(
        step_id=step_id,
        status="ok" if removed == 0 else "warning",
        headline=f"Removed {removed} duplicate row(s)",
        metrics={"rows_before": before, "rows_after": len(cleaned), "removed": removed},
        table_data=None,
        artifact_html=None,
    )


def fill_or_drop_nulls(
    frame: pd.DataFrame,
    columns: list[str] | None = None,
    action: str = "drop",
    fill_value=None,
    *,
    step_id: str = "fill_or_drop_nulls",
    strategy: str | None = None,
) -> tuple[pd.DataFrame, StepResult]:
    """Fill or drop null values in selected columns or the whole frame."""
    if strategy is not None:
        action = strategy
    action = action.lower().strip()
    if action not in {"fill", "drop"}:
        raise ValueError("action must be 'fill' or 'drop'")

    before = int(frame.isna().sum().sum())
    if action == "fill":
        if columns is None:
            cleaned = frame.fillna(fill_value).copy()
        else:
            cleaned = frame.copy()
            cleaned[columns] = cleaned[columns].fillna(fill_value)
        changed = int(before - cleaned.isna().sum().sum())
    else:
        cleaned = frame.dropna(subset=columns).copy() if columns else frame.dropna().copy()
        changed = len(frame) - len(cleaned)

    status = "warning" if before else "ok"
    headline = (
        f"Filled {changed} null value(s)"
        if action == "fill"
        else f"Dropped {changed} row(s) containing null values"
    )
    return cleaned, StepResult(
        step_id=step_id,
        status=status,
        headline=headline,
        metrics={
            "nulls_before": before,
            "changed": changed,
            "rows_before": len(frame),
            "rows_after": len(cleaned),
            "action": action,
        },
        table_data=None,
        artifact_html=None,
    )


def normalize_columns(
    frame: pd.DataFrame,
    *,
    step_id: str = "normalize_columns",
) -> tuple[pd.DataFrame, StepResult]:
    """Trim column names and convert them to snake_case."""
    before = list(frame.columns)
    cleaned = frame.copy()
    cleaned.columns = [_snake_case(column) for column in cleaned.columns]
    changed = sum(old != new for old, new in zip(before, cleaned.columns))
    return cleaned, StepResult(
        step_id=step_id,
        status="ok" if changed == 0 else "warning",
        headline=f"Normalized {changed} column name(s)",
        metrics={
            "columns_before": before,
            "columns_after": list(cleaned.columns),
            "changed": changed,
        },
        table_data=None,
        artifact_html=None,
    )
