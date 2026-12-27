"""Turn CSV and Excel event exports into the JSONL shape the scorer reads."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pandas as pd

_PASSTHROUGH = {".json", ".jsonl", ".txt"}
_NUMBER = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")


def normalize_to_jsonl(file_path: str, output_path: str) -> None:
    """Write ``output_path`` as JSONL with ``event`` and nested ``properties``."""
    source = Path(file_path)
    extension = source.suffix.lower()
    if extension in _PASSTHROUGH:
        shutil.copyfile(source, output_path)
        return
    if extension == ".csv":
        frame = pd.read_csv(source)
    elif extension in {".xlsx", ".xls"}:
        frame = pd.read_excel(source)
    else:
        raise ValueError(f"Unsupported events file type: {extension or 'unknown'}")
    _write_nested_jsonl(frame, output_path)


def _write_nested_jsonl(frame: pd.DataFrame, output_path: str) -> None:
    frame = frame.copy()
    frame.columns = [str(column).strip() for column in frame.columns]
    if "event_name" in frame.columns:
        event_column = "event_name"
    elif "event" in frame.columns:
        event_column = "event"
    else:
        raise ValueError("The events file needs an event_name column.")
    if frame.empty:
        raise ValueError("No events found in the uploaded file.")

    event_name = frame[event_column].map(_json_value)
    properties = [
        {key: _json_value(value) for key, value in row.items()}
        for row in frame.drop(columns=[event_column]).to_dict(orient="records")
    ]
    nested = pd.DataFrame({"event": event_name, "properties": properties})
    payload = nested.to_json(orient="records", lines=True)
    Path(output_path).write_text(payload, encoding="utf-8")


def _json_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, str):
        token = value.strip()
        if token.lower() == "true":
            return True
        if token.lower() == "false":
            return False
        if _NUMBER.fullmatch(token):
            return float(token) if "." in token else int(token)
        return value
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return value.item()
        except (ValueError, AttributeError):
            return value
    return value
