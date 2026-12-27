"""Local Streamlit shell for the Keel tracking-health scorer."""

from __future__ import annotations

import html
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ingest import normalize_to_jsonl
from src.profiler import profile_dataset
from src.scorer import load_dictionary, score
from src.taxonomy import BREAK_TYPES

DATA_DIR = ROOT / "data"
DEMO_DICTIONARY = DATA_DIR / "dictionary.yaml"
DEMO_EVENTS = DATA_DIR / "events.jsonl"
MASSIVE_DICTIONARY = DATA_DIR / "massive_dictionary.yaml"
MASSIVE_EVENTS = DATA_DIR / "massive_events.jsonl"

BADGES = {
    break_type: (metadata["label"], metadata["badge_class"])
    for break_type, metadata in BREAK_TYPES.items()
}

SHIELD_SVG = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#2563EB" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>'
UPLOAD_SVG = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>'
SETTINGS_SVG = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>'
CHART_SVG = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#2563EB" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>'
SPARK_SVG = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#8B5CF6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v18"/><path d="M3 12h18"/><path d="M5.6 5.6l12.8 12.8"/><path d="M18.4 5.6L5.6 18.4"/></svg>'
DICTIONARY_ERROR = "Invalid Dictionary Format: Please ensure your YAML file contains a valid 'events' map."
AUDIT_ERROR = "The audit could not finish. Check the files and try again."
logger = logging.getLogger(__name__)


def inject_custom_css() -> None:
    """Light design system. The style block has no blank lines, so Streamlit keeps it."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
        html, body, .stApp, [class*="css"], .stApp p, .stApp label, .stApp button, .stApp h1, .stApp h2, .stApp h3 { font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important; }
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], header[data-testid="stHeader"] { background: #FAFAFA !important; color: #0F172A !important; }
        .stApp p, .stApp span, .stApp label, .stApp h1, .stApp h2, .stApp h3 { color: #0F172A; }
        .block-container { padding-top: 2rem !important; padding-bottom: 3rem !important; max-width: 1100px; }
        [data-testid="stSidebar"], [data-testid="stAppViewContainer"] { transition: none !important; }
        [data-testid="stSidebar"] { background: #F8FAFC !important; border-right: 1px solid #E2E8F0 !important; }
        [data-testid="stSidebar"] p, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label, [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { color: #0F172A !important; }
        .stApp h1 { font-weight: 700 !important; letter-spacing: -0.04em; color: #0F172A !important; font-size: 2rem !important; }
        .stButton > button, .stDownloadButton > button { background: #2563EB !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; padding: 0.6rem 1.2rem !important; font-weight: 600 !important; transition: all 0.2s ease-in-out !important; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06); }
        .stButton > button:hover, .stDownloadButton > button:hover { color: #FFFFFF !important; transform: translateY(-1px); box-shadow: 0 8px 16px rgba(37, 99, 235, 0.18); }
        .stButton > button p, .stDownloadButton > button p { color: #FFFFFF !important; font-weight: 600 !important; }
        [data-testid="stFileUploader"] { background: #FFFFFF !important; border: 1px dashed #CBD5E1 !important; border-radius: 12px !important; padding: 0.85rem !important; transition: all 0.2s ease-in-out; }
        [data-testid="stFileUploader"]:hover { border-color: #2563EB !important; box-shadow: 0 8px 16px rgba(15, 23, 42, 0.06); }
        [data-testid="stFileUploaderDropzone"] { background: #FFFFFF !important; }
        [data-testid="stFileUploader"] small, [data-testid="stFileUploader"] span { color: #64748B !important; }
        [data-testid="stExpander"], [data-testid="stStatus"] details { background: #FFFFFF !important; border: 1px solid #E2E8F0 !important; border-radius: 12px !important; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        [data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.05); background: #FFFFFF; }
        .keel-card { background: #FFFFFF; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); padding: 1.25rem 1.4rem; transition: all 0.2s ease-in-out; }
        .keel-card:hover { box-shadow: 0 8px 20px rgba(15, 23, 42, 0.06); }
        .keel-card p, .empty-state p, .keel-alert p { color: #64748B; }
        .brand, .drop-label, .keel-kicker, .empty-state, .keel-alert { display: flex; align-items: center; gap: 0.6rem; }
        .brand span, .drop-label span, .keel-kicker span { color: #0F172A; font-weight: 650; }
        .drop-label { margin: 0.85rem 0 0.35rem; }
        .score-value { font-size: 2.6rem; font-weight: 700; letter-spacing: -0.04em; line-height: 1; margin: 0.35rem 0 0; }
        .empty-state { flex-direction: column; text-align: center; justify-content: center; min-height: 320px; margin: 8vh auto 0; max-width: 32rem; background: #F1F5F9; border-radius: 16px; padding: 2.5rem 1.5rem; }
        .empty-state h1 { margin: 0.8rem 0 0.4rem; }
        .keel-alert { align-items: flex-start; background: #FFFFFF; border: 1px solid #FECACA; border-left: 4px solid #EF4444; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); padding: 1rem 1.1rem; margin-bottom: 1rem; }
        .keel-alert p { margin: 0; color: #0F172A; }
        .keel-grid { display: grid; grid-template-columns: 1.4fr 0.8fr; gap: 16px; margin-bottom: 16px; }
        .legal a { color: #64748B !important; text-decoration: none; }
        .loading-gap { height: 18vh; }
        </style>
        """,
        unsafe_allow_html=True,
    )


st.set_page_config(
    page_title="Keel",
    page_icon="K",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_custom_css()

if "view" not in st.session_state:
    st.session_state.view = "home"
if "session_id" not in st.session_state:
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    ctx = get_script_run_ctx()
    st.session_state.session_id = ctx.session_id if ctx is not None else "local"
if "audit_result" not in st.session_state:
    st.session_state.audit_result = None
if "report_html" not in st.session_state:
    st.session_state.report_html = None
if "event_count" not in st.session_state:
    st.session_state.event_count = None


def _event_count(payload: bytes) -> int:
    try:
        text = payload.decode("utf-8")
    except UnicodeError:
        return 0
    return sum(1 for line in text.splitlines() if line.strip())


def _plural(count: int, singular: str, plural: str) -> str:
    noun = singular if count == 1 else plural
    return f"{count} {noun}"


def _gauge_state(score: int) -> tuple[str, str, str]:
    if score < 70:
        return "#EF4444", "Critical", "critical"
    if score >= 90:
        return "#10B981", "Healthy", "healthy"
    return "#2563EB", "Watch", "watch"


def _dictionary_is_valid(payload: bytes) -> bool:
    try:
        yaml.safe_load(payload.decode("utf-8"))
    except (yaml.YAMLError, UnicodeError):
        st.session_state.ingest_error = DICTIONARY_ERROR
        return False
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as handle:
            handle.write(payload)
            temp_path = Path(handle.name)
        load_dictionary(temp_path)
    except ValueError:
        st.session_state.ingest_error = DICTIONARY_ERROR
        return False
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return True


def _events_are_valid(payload: bytes, file_name: str) -> bool:
    extension = Path(file_name).suffix.lower()
    if extension in {".csv", ".xlsx", ".xls"}:
        if not payload:
            st.warning("No events found in the uploaded file.")
            return False
        return True
    event_count = 0
    try:
        lines = payload.decode("utf-8").splitlines()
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


def _open_audit() -> None:
    """Return to an empty upload form and drop any files the widgets still hold."""
    st.session_state.view = "home"
    st.session_state.audit_result = None
    st.session_state.report_html = None
    st.session_state.event_count = None
    st.session_state.pop("dictionary_upload", None)
    st.session_state.pop("events_upload", None)
    st.session_state.pop("dictionary_bytes", None)
    st.session_state.pop("events_bytes", None)
    st.session_state.pop("events_name", None)
    st.session_state.pop("ingest_error", None)
    st.session_state.pop("audit_source", None)
    st.session_state.pop("demo_toasted", None)
    st.rerun()


def _render_alert(message: str) -> None:
    shield = SHIELD_SVG.replace('stroke="#2563EB"', 'stroke="#EF4444"')
    st.markdown(
        f'<div class="keel-alert">{shield}<p>{message}</p></div>',
        unsafe_allow_html=True,
    )


def _remember_audit(scored: tuple[dict, str, int] | None) -> None:
    if scored is None:
        return
    result, report_html, event_count = scored
    st.session_state.audit_result = result
    st.session_state.report_html = report_html
    st.session_state.event_count = event_count


def _score_in_session_dir(
    dictionary_bytes: bytes | None,
    events_bytes: bytes | None,
    events_name: str = "events.jsonl",
) -> tuple[dict, str, int] | None:
    """Score one batch from a private directory, then delete that directory."""
    temp_dir = Path(
        tempfile.mkdtemp(prefix=f"keel-session-{st.session_state.session_id}-")
    )
    output_dir_setting = (st.session_state.get("output_dir_setting") or "").strip()
    output_dir = Path(output_dir_setting) if output_dir_setting else None
    try:
        try:
            if dictionary_bytes is None:
                dictionary_path = MASSIVE_DICTIONARY
                events_path = MASSIVE_EVENTS
                event_count = _event_count(events_path.read_bytes())
                report_path = temp_dir / "report.html"
                result = score(
                    dictionary_path,
                    events_path,
                    report_path,
                    tenant_id=st.session_state.session_id,
                    output_dir=output_dir,
                )
            else:
                (temp_dir / "dictionary.yaml").write_bytes(dictionary_bytes)
                events_path = _prepare_events_file(temp_dir, events_bytes, events_name)
                if events_path is None:
                    return None
                event_count = _event_count(events_path.read_bytes())
                report_path = temp_dir / "report.html"
                result = score(
                    temp_dir,
                    report_path=report_path,
                    tenant_id=st.session_state.session_id,
                    output_dir=output_dir,
                )
            return result, report_path.read_text(encoding="utf-8"), event_count
        except (ValueError, yaml.YAMLError):
            st.session_state.ingest_error = DICTIONARY_ERROR
            return None
        except Exception as exc:
            logger.warning("Audit session failed: %s", exc)
            st.session_state.ingest_error = AUDIT_ERROR
            return None
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _prepare_events_file(temp_dir: Path, events_bytes: bytes, events_name: str) -> Path | None:
    """Return events.jsonl, converting CSV and Excel inside the session directory."""
    extension = Path(events_name).suffix.lower()
    events_path = temp_dir / "events.jsonl"
    if extension in {".jsonl", ".json"}:
        events_path.write_bytes(events_bytes)
        return events_path
    raw_path = temp_dir / f"upload{extension or '.bin'}"
    raw_path.write_bytes(events_bytes)
    try:
        normalize_to_jsonl(str(raw_path), str(events_path))
    except Exception as exc:
        logger.warning("Could not convert uploaded events file %s: %s", events_name, exc)
        st.session_state.ingest_error = f"Could not read that events file. {exc}"
        return None
    return events_path


def _profile_in_session_dir(
    events_bytes: bytes | None,
    events_name: str,
) -> tuple[dict, str, int] | None:
    """Profile one uploaded table from a private directory, then delete that directory."""
    temp_dir = Path(
        tempfile.mkdtemp(prefix=f"keel-session-{st.session_state.session_id}-")
    )
    try:
        if not events_bytes:
            st.session_state.ingest_error = "Upload a data file to profile it without a dictionary."
            return None
        extension = Path(events_name).suffix.lower() or ".csv"
        raw_path = temp_dir / f"upload{extension}"
        raw_path.write_bytes(events_bytes)
        try:
            profile = profile_dataset(str(raw_path))
        except Exception as exc:
            logger.warning("Could not profile uploaded data file %s: %s", events_name, exc)
            st.session_state.ingest_error = f"Could not profile that file. {exc}"
            return None
        report_html = _profile_report_html(profile)
        return profile, report_html, int(profile["row_count"])
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _profile_report_html(profile: dict) -> str:
    items = "".join(
        f"<li>{html.escape(str(finding.get('detail') or ''))}</li>"
        for finding in profile.get("findings") or []
    )
    return (
        "<!DOCTYPE html><html><body>"
        f"<h1>Data Quality Score {int(profile['health_score'])}</h1>"
        f"<p>{html.escape(profile.get('executive_summary') or '')}</p>"
        f"<ul>{items}</ul></body></html>"
    )


def _findings_frame(findings: list) -> pd.DataFrame:
    rows = []
    for finding in findings:
        label = BADGES.get(finding.get("break_type"), (str(finding.get("break_type") or ""), ""))[0]
        rows.append(
            {
                "Event": finding.get("event_name") or "",
                "Type": label,
                "Detail": finding.get("summary") or finding.get("detail") or "",
                "Fix": finding.get("fix_snippet") or "",
            }
        )
    return pd.DataFrame(rows, columns=["Event", "Type", "Detail", "Fix"])


def render_dashboard(score: int, summary: str, findings: list, mode: str = "audit") -> None:
    """Light score cards plus a rounded findings table."""
    score = int(score)
    color, status, _status_class = _gauge_state(score)
    title = "Data quality profile" if mode == "profile" else "AI executive summary"
    st.markdown(
        (
            '<div class="keel-grid">'
            f'<div class="keel-card"><div class="keel-kicker">{SPARK_SVG}<span>{html.escape(title)}</span></div>'
            f"<p>{html.escape(summary or '')}</p></div>"
            f'<div class="keel-card"><div class="keel-kicker">{CHART_SVG}<span>Health score</span></div>'
            f'<p class="score-value" style="color:{color};">{score}</p>'
            f"<p>{html.escape(status)}</p></div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    st.dataframe(_findings_frame(findings), width="stretch", hide_index=True)


def render_sidebar() -> tuple:
    """Sidebar controls. Called on every run, outside the main-view branch."""
    with st.sidebar:
        st.markdown(
            f'<div class="brand">{SHIELD_SVG}<span>Keel</span></div>',
            unsafe_allow_html=True,
        )
        st.write(
            "Keel audits event tracking against your dictionary and flags schema drift, email-shaped PII, phone-shaped values on phone properties, and broken funnels."
        )
        st.write(
            "A data file alone is profiled for missing values and duplicates. Add a dictionary for a tracking audit."
        )
        st.markdown(
            f'<div class="drop-label">{UPLOAD_SVG}<span>dictionary.yaml</span></div>',
            unsafe_allow_html=True,
        )
        dictionary_file = st.file_uploader(
            "dictionary.yaml",
            type=["yaml", "yml"],
            key="dictionary_upload",
        )
        st.markdown(
            f'<div class="drop-label">{UPLOAD_SVG}<span>events.jsonl</span></div>',
            unsafe_allow_html=True,
        )
        events_file = st.file_uploader(
            "events.jsonl",
            type=["jsonl", "json", "csv", "xlsx", "xls", "txt"],
            key="events_upload",
        )
        run_audit = st.button("Run Audit", type="primary", width="stretch")
        st.markdown(
            f'<div class="drop-label">{SETTINGS_SVG}<span>Advanced Settings</span></div>',
            unsafe_allow_html=True,
        )
        with st.expander("Advanced Settings"):
            if "output_dir_setting" not in st.session_state:
                st.session_state.output_dir_setting = os.environ.get("OUTPUT_DIR", "")
            st.text_input("OUTPUT_DIR", key="output_dir_setting")
            run_profile = st.button("Profile without a dictionary", width="stretch")
            run_demo = st.button("Run the 10,000-event demo", width="stretch")
        st.markdown(
            '<p class="legal"><a href="https://github.com/Chamy226/keel-tracking-health/blob/main/PRIVACY.md">Privacy</a>'
            ' · <a href="https://github.com/Chamy226/keel-tracking-health/blob/main/TERMS.md">Terms</a></p>',
            unsafe_allow_html=True,
        )
    return dictionary_file, events_file, run_audit, run_profile, run_demo


def _start_profile(events_file) -> None:
    if events_file is None:
        st.warning("Upload a data file to profile it without a dictionary.")
        return
    if not _events_are_valid(events_file.getvalue(), events_file.name):
        return
    st.session_state.audit_source = "profile"
    st.session_state.dictionary_bytes = None
    st.session_state.events_bytes = events_file.getvalue()
    st.session_state.events_name = events_file.name
    st.session_state.view = "loading"
    st.rerun()


def _start_audit(dictionary_file, events_file) -> None:
    if events_file is None:
        st.warning("Upload a data file in the sidebar, then click Run Audit.")
        return
    if dictionary_file is None:
        _start_profile(events_file)
        return
    dictionary_bytes = dictionary_file.getvalue()
    events_bytes = events_file.getvalue()
    if _dictionary_is_valid(dictionary_bytes) and _events_are_valid(
        events_bytes, events_file.name
    ):
        st.session_state.audit_source = "upload"
        st.session_state.dictionary_bytes = dictionary_bytes
        st.session_state.events_bytes = events_bytes
        st.session_state.events_name = events_file.name
        st.session_state.view = "loading"
        st.rerun()


def render_loading() -> None:
    scored = None
    try:
        _, center, _ = st.columns([1, 2, 1])
        with center:
            st.markdown('<div class="loading-gap"></div>', unsafe_allow_html=True)
            with st.status("Running Keel Pipeline...", expanded=True) as status:
                source = st.session_state.get("audit_source")
                if source == "profile":
                    st.write("Profiling missing values, duplicates, and column types...")
                    scored = _profile_in_session_dir(
                        st.session_state.get("events_bytes"),
                        st.session_state.get("events_name") or "upload.csv",
                    )
                elif source == "upload":
                    st.write("Auditing events against the dictionary (schema, PII, funnels)...")
                    scored = _score_in_session_dir(
                        st.session_state.get("dictionary_bytes"),
                        st.session_state.get("events_bytes"),
                        st.session_state.get("events_name") or "events.jsonl",
                    )
                else:
                    st.write("Auditing the demo dataset...")
                    scored = _score_in_session_dir(None, None)
                if scored is not None:
                    status.update(label="Keel pipeline complete", state="complete")
                else:
                    status.update(label="Keel pipeline failed", state="error")
    except Exception as exc:
        logger.warning("Unexpected error while rendering the audit pipeline: %s", exc)
        st.session_state.ingest_error = st.session_state.get("ingest_error") or AUDIT_ERROR
        scored = None
    _remember_audit(scored)
    st.session_state.view = "results" if scored is not None else "home"
    st.rerun()


def render_results() -> None:
    result = st.session_state.audit_result
    if result is None:
        st.session_state.view = "home"
        st.rerun()
    render_dashboard(
        result["health_score"],
        result.get("executive_summary") or "",
        result.get("findings") or [],
        mode=result.get("mode") or "audit",
    )
    artifacts = result.get("artifacts") or {}
    if artifacts.get("latest_audit") == "failed":
        st.warning("Could not write latest_audit.json. Check the OUTPUT_DIR setting and folder permissions.")
    elif artifacts.get("latest_audit") == "written":
        st.caption("Saved latest_audit.json to your output folder.")
    if artifacts.get("read_model") == "failed":
        st.warning("Could not update the DuckDB read model. MCP tools may show stale results.")
    if st.session_state.get("audit_source") == "demo" and not st.session_state.get("demo_toasted"):
        st.toast("Successfully completed the 10,000-event demo!")
        st.session_state.demo_toasted = True
    download_column, restart_column = st.columns(2)
    with download_column:
        st.download_button(
            label="Download Report",
            data=st.session_state.report_html or "",
            file_name="keel_audit_report.html",
            mime="text/html",
            width="stretch",
        )
    with restart_column:
        if st.button("Start New Audit", width="stretch"):
            _open_audit()


dictionary_file, events_file, run_audit, run_profile, run_demo = render_sidebar()
if run_demo:
    st.session_state.audit_source = "demo"
    st.session_state.view = "loading"
    st.rerun()
if run_profile:
    _start_profile(events_file)
if run_audit:
    _start_audit(dictionary_file, events_file)

ingest_error = st.session_state.pop("ingest_error", None)
if ingest_error:
    _render_alert(ingest_error)
if st.session_state.view == "loading":
    render_loading()
elif st.session_state.get("audit_result") is not None:
    render_results()
else:
    st.markdown(
        (
            '<div class="empty-state">'
            f"{CHART_SVG}"
            "<h1>Stop shipping broken analytics.</h1>"
            "<p>Upload your event dictionary and JSONL logs in the sidebar to begin the audit.</p>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
