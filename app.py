"""Local Streamlit shell for the Keel tracking-health scorer."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scorer import score

DATA_DIR = ROOT / "data"
DEMO_DICTIONARY = DATA_DIR / "dictionary.yaml"
DEMO_EVENTS = DATA_DIR / "events.jsonl"
REPORT_PATH = ROOT / "report.html"

st.set_page_config(page_title="Keel: Tracking Health Auditor", layout="centered")
st.markdown(
    """
    <style>
    .stApp {
        background: #F4F6F8;
    }
    [data-testid="stSidebar"] {
        background: #FFFFFF;
        border-right: 1px solid #E6E8EC;
    }
    .block-container {
        padding-top: 2.5rem;
        padding-bottom: 3rem;
    }
    h1,
    [data-testid="stHeading"] h1,
    [data-testid="stHeading"] h1 span,
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h1 span {
        color: #0B1F3A !important;
        font-weight: 700 !important;
        letter-spacing: -0.02em;
    }
    .stButton > button,
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-secondary"] {
        border-radius: 10px;
        background-color: #0A84FF;
        color: #FFFFFF;
        border: none;
        font-weight: 600;
    }
    .stButton > button:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover {
        background-color: #0066CC;
        color: #FFFFFF;
        border: none;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.title("About Keel")
    st.write(
        "Keel automatically audits your event tracking data against your dictionary. "
        "Catch missing properties, type mismatches, and PII leaks before they ruin your dashboards."
    )
    st.subheader("How to use")
    st.markdown(
        "1\\. Upload your `dictionary.yaml`. "
        "2\\. Upload your `events.jsonl`. "
        "3\\. Get your Health Score."
    )

st.title("Keel: Tracking Health Auditor")
st.subheader(
    "Upload your event dictionary and raw events to calculate your data quality score."
)

dictionary_column, events_column = st.columns(2)
with dictionary_column:
    dictionary_file = st.file_uploader(
        "Event dictionary (dictionary.yaml)",
        type=["yaml", "yml"],
    )
with events_column:
    events_file = st.file_uploader(
        "Raw events (events.jsonl)",
        type=["jsonl"],
    )

run_demo = st.button("Run Demo with Planted Bugs", type="primary", use_container_width=True)


def _show_report(dictionary_path: Path, events_path: Path) -> None:
    score(dictionary_path, events_path, REPORT_PATH)
    report_html = REPORT_PATH.read_text()
    st.components.v1.html(report_html, height=760, scrolling=True)


def _save_upload(uploaded, destination: Path) -> None:
    destination.write_bytes(uploaded.getvalue())


def _dictionary_is_valid(dictionary_path: Path) -> bool:
    try:
        yaml.safe_load(dictionary_path.read_text())
    except yaml.YAMLError:
        st.error("Invalid YAML format. Please check your dictionary file.")
        return False
    return True


def _events_are_valid(events_path: Path) -> bool:
    event_count = 0
    try:
        lines = events_path.read_text().splitlines()
    except UnicodeError:
        st.error("Invalid JSON format in events file. Please check line 1.")
        return False
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            json.loads(line)
        except json.JSONDecodeError:
            st.error(f"Invalid JSON format in events file. Please check line {line_number}.")
            return False
        event_count += 1
    if event_count == 0:
        st.warning("No events found in the uploaded file.")
        return False
    return True


if run_demo:
    _show_report(DEMO_DICTIONARY, DEMO_EVENTS)
elif dictionary_file is not None and events_file is not None:
    dictionary_path = DATA_DIR / "_upload_dictionary.yaml"
    events_path = DATA_DIR / "_upload_events.jsonl"
    try:
        _save_upload(dictionary_file, dictionary_path)
        _save_upload(events_file, events_path)
        if _dictionary_is_valid(dictionary_path) and _events_are_valid(events_path):
            _show_report(dictionary_path, events_path)
    finally:
        dictionary_path.unlink(missing_ok=True)
        events_path.unlink(missing_ok=True)
