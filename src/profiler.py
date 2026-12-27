"""Profile a CSV or Excel file when the user has no event dictionary."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def profile_dataset(file_path: str) -> dict:
    """Score a table on missing values and duplicate rows."""
    frame = _load_frame(file_path)
    frame.columns = [str(column).strip() for column in frame.columns]
    row_count = int(len(frame))
    duplicate_rows = int(frame.duplicated().sum()) if row_count else 0
    columns = [_profile_column(frame[name], row_count) for name in frame.columns]

    penalty = 0
    findings = []
    for column in columns:
        if column["missing_count"] == 0 or row_count == 0:
            continue
        missing_pct = column["missing_count"] / row_count * 100
        penalty += int(missing_pct // 10) * 5
        findings.append(_missing_finding(column, missing_pct))

    duplicate_pct = (duplicate_rows / row_count * 100) if row_count else 0
    if duplicate_rows > 0:
        if duplicate_pct > 5:
            penalty += 10
        findings.append(_duplicate_finding(duplicate_rows, row_count, duplicate_pct))

    health_score = max(0, min(100, 100 - penalty))
    return {
        "mode": "profile",
        "health_score": health_score,
        "row_count": row_count,
        "duplicate_rows": duplicate_rows,
        "columns": columns,
        "findings": findings,
        "executive_summary": _summary(row_count, len(columns), health_score, findings),
    }


def _load_frame(file_path: str) -> pd.DataFrame:
    path = Path(file_path)
    extension = path.suffix.lower()
    if extension == ".csv":
        return pd.read_csv(path)
    if extension in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    if extension in {".json", ".jsonl", ".txt"}:
        return pd.read_json(path, lines=True)
    raise ValueError(f"Unsupported data file type: {extension or 'unknown'}")


def _profile_column(series: pd.Series, row_count: int) -> dict:
    missing_count = int(series.isna().sum())
    return {
        "name": str(series.name),
        "missing_count": missing_count,
        "unique_count": int(series.nunique(dropna=True)),
        "inferred_type": _inferred_type(series),
        "missing_ratio": (missing_count / row_count) if row_count else 0,
    }


def _inferred_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    return "string"


def _missing_finding(column: dict, missing_pct: float) -> dict:
    shown = int(round(missing_pct))
    percent = "less than 1%" if shown == 0 else f"{shown}%"
    name = column["name"]
    detail = f"Column '{name}' is missing {percent} of values"
    return {
        "event_name": name,
        "break_type": "missing_values",
        "property_name": name,
        "detail": detail,
        "summary": detail,
        "missing_count": column["missing_count"],
        "unique_count": column["unique_count"],
        "inferred_type": column["inferred_type"],
        "fix_snippet": f"Fill or drop empty values in '{name}' before this column is used.",
    }


def _duplicate_finding(duplicate_rows: int, row_count: int, duplicate_pct: float) -> dict:
    shown = int(round(duplicate_pct))
    noun = "duplicate row" if duplicate_rows == 1 else "duplicate rows"
    detail = f"{duplicate_rows} {noun} ({shown}% of the file)"
    return {
        "event_name": "rows",
        "break_type": "duplicate_rows",
        "property_name": None,
        "detail": detail,
        "summary": detail,
        "count": duplicate_rows,
        "fix_snippet": "df.drop_duplicates()",
    }


def _summary(row_count: int, column_count: int, health_score: int, findings: list) -> str:
    if not findings:
        return (
            f"This file has {row_count} rows and {column_count} columns. "
            "No missing values or duplicate rows stood out."
        )
    issues = " ".join(finding["detail"] + "." for finding in findings)
    return (
        f"This file has {row_count} rows and {column_count} columns. "
        f"The data quality score is {health_score}. {issues}"
    )
