"""Local Streamlit shell for the Keel tracking-health scorer."""

from __future__ import annotations

import html
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.scorer import score

DATA_DIR = ROOT / "data"
DEMO_DICTIONARY = DATA_DIR / "dictionary.yaml"
DEMO_EVENTS = DATA_DIR / "events.jsonl"

BADGES = {
    "pii": ("PII Leak", "pii"),
    "missing_property": ("Missing Property", "missing"),
    "type_mismatch": ("Type Mismatch", "type"),
    "unknown_event": ("Unknown Event", "unknown"),
    "Funnel Break": ("Funnel Break", "funnel"),
    "unexpected_property": ("Unexpected Property", "unexpected"),
    "malformed_payload": ("Malformed Payload", "malformed"),
}

SPARK = (
    '<svg class="spark" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">'
    '<path fill="#8B5CF6" d="M12 1.2 14.1 9.2 22.2 12 14.1 14.8 12 22.8 9.9 14.8 1.8 12 9.9 9.2 12 1.2Z"/>'
    "</svg>"
)


def inject_custom_css() -> None:
    """Premium dark theme. The style block has no blank lines, so Streamlit keeps it."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
        html, body, .stApp, [class*="css"], .stApp p, .stApp label, .stApp button { font-family: Inter, system-ui, sans-serif !important; }
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #09090B !important; color: #FAFAFA !important; }
        .stApp p, .stApp span, .stApp label, .stApp h1, .stApp h2, .stApp h3 { color: #FAFAFA; }
        .block-container { padding-top: 2rem !important; padding-bottom: 3rem !important; max-width: 1100px; }
        header, header[data-testid="stHeader"], .stAppHeader, footer, #MainMenu, [data-testid="stMainMenu"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stAppDeployButton"], .stDeployButton, .stAppDeployButton, [data-testid="stStatusWidget"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }
        .stApp h1, .stApp h2, .stApp h1 span, .stApp h2 span, .stApp [data-testid="stMarkdownContainer"] * { font-family: Inter, system-ui, sans-serif !important; }
        .stApp h1 { font-weight: 700 !important; letter-spacing: -0.045em; text-align: center; padding: 0 !important; }
        [data-testid="stHeaderActionElements"] { display: none !important; }
        .stButton > button, .stDownloadButton > button, button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-secondary"] { background: linear-gradient(135deg, #8B5CF6 0%, #3B82F6 100%) !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; padding: 0.6rem 1.5rem !important; font-weight: 600 !important; transition: transform 0.2s !important; }
        .stButton > button:hover, .stDownloadButton > button:hover, button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-secondary"]:hover { color: #FFFFFF !important; transform: scale(1.02); }
        .stButton > button p, .stDownloadButton > button p { color: #FFFFFF !important; font-weight: 600 !important; }
        button[data-testid="stBaseButton-tertiary"] { background: transparent !important; color: #A1A1AA !important; padding: 0 !important; box-shadow: none !important; transform: none !important; }
        button[data-testid="stBaseButton-tertiary"] p { color: #A1A1AA !important; font-weight: 500 !important; }
        button[data-testid="stBaseButton-tertiary"]:hover p { color: #FAFAFA !important; }
        [data-testid="stFileUploader"] { background: #18181B !important; border: 1px dashed #3F3F46 !important; border-radius: 12px !important; padding: 2rem !important; }
        [data-testid="stFileUploaderDropzone"] { background: #18181B !important; border: none !important; border-radius: 12px !important; }
        [data-testid="stFileUploader"] label p, [data-testid="stFileUploaderDropzoneInstructions"] span, [data-testid="stFileUploaderDropzoneInstructions"] small { color: #A1A1AA !important; }
        [data-testid="stFileUploader"] button { background: #27272A !important; color: #FAFAFA !important; border: 1px solid #3F3F46 !important; border-radius: 8px !important; }
        [data-testid="stExpander"], [data-testid="stStatus"] details { background: #18181B !important; border: 1px solid #27272A !important; border-radius: 12px !important; }
        iframe { border: none !important; background: #09090B; border-radius: 16px; }
        .hero { text-align: center; margin-top: 10vh; margin-bottom: 1.2rem; }
        .pill { display: inline-block; padding: 0.35rem 0.85rem; border-radius: 999px; border: 1px solid #3F3F46; background: #18181B; color: #D4D4D8; font-size: 0.85rem; font-weight: 500; }
        .subhead { color: #A1A1AA !important; font-size: 1.2rem; line-height: 1.6; text-align: center; margin: 0 auto 2rem; max-width: 36rem; }
        .page-title { text-align: center; font-size: 2rem; font-weight: 700; letter-spacing: -0.035em; margin: 1.5rem 0 0.5rem; }
        .stApp p.feature { text-align: center; color: #A1A1AA !important; font-size: 0.82rem !important; margin-top: 1.5rem; white-space: nowrap; }
        .stApp p.legal { text-align: center; color: #52525B !important; font-size: 0.8rem !important; margin-top: 3rem; }
        .legal a { color: #71717A !important; text-decoration: none; }
        .loading-gap { height: 18vh; }
        @keyframes drift { 0% { transform: translate(0, 0) scale(1); } 50% { transform: translate(-20px, 20px) scale(1.1); } 100% { transform: translate(0, 0) scale(1); } }
        .block-container { position: relative; z-index: 0; }
        .glow-orb { position: fixed; border-radius: 50%; pointer-events: none; z-index: -1; filter: blur(70px); animation: drift 16s ease-in-out infinite; will-change: transform; }
        .glow-orb.violet { top: -12vh; left: 50%; width: 620px; height: 620px; margin-left: -420px; background: radial-gradient(circle, rgba(139, 92, 246, 0.32) 0%, rgba(139, 92, 246, 0.10) 45%, transparent 70%); }
        .glow-orb.blue { top: 4vh; left: 50%; width: 520px; height: 520px; margin-left: -60px; background: radial-gradient(circle, rgba(59, 130, 246, 0.26) 0%, rgba(59, 130, 246, 0.08) 45%, transparent 70%); animation-duration: 22s; animation-direction: reverse; }
        @media (prefers-reduced-motion: reduce) { .glow-orb { animation: none; } }
        </style>
        """,
        unsafe_allow_html=True,
    )


st.set_page_config(
    page_title="Keel",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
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
    if score > 80:
        return "#10B981", "Healthy", "healthy"
    return "#F59E0B", "Watch", "watch"


def _dictionary_is_valid(payload: bytes) -> bool:
    try:
        yaml.safe_load(payload.decode("utf-8"))
    except (yaml.YAMLError, UnicodeError):
        st.error("Invalid YAML format. Please check your dictionary file.")
        return False
    return True


def _events_are_valid(payload: bytes) -> bool:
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
    st.session_state.view = "audit"
    st.session_state.audit_result = None
    st.session_state.report_html = None
    st.session_state.event_count = None
    st.session_state.pop("dictionary_upload", None)
    st.session_state.pop("events_upload", None)
    st.session_state.pop("dictionary_bytes", None)
    st.session_state.pop("events_bytes", None)
    st.session_state.pop("audit_source", None)
    st.rerun()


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
) -> tuple[dict, str, int] | None:
    """Score one batch from a private directory, then delete that directory."""
    temp_dir = Path(
        tempfile.mkdtemp(prefix=f"keel-session-{st.session_state.session_id}-")
    )
    try:
        if dictionary_bytes is None:
            dictionary_path = DEMO_DICTIONARY
            events_path = DEMO_EVENTS
            event_count = _event_count(events_path.read_bytes())
            report_path = temp_dir / "report.html"
            result = score(
                dictionary_path,
                events_path,
                report_path,
                tenant_id=st.session_state.session_id,
            )
        else:
            (temp_dir / "dictionary.yaml").write_bytes(dictionary_bytes)
            (temp_dir / "events.jsonl").write_bytes(events_bytes)
            event_count = _event_count(events_bytes)
            report_path = temp_dir / "report.html"
            result = score(
                temp_dir,
                report_path=report_path,
                tenant_id=st.session_state.session_id,
            )
        return result, report_path.read_text(encoding="utf-8"), event_count
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def render_dashboard(score: int, summary: str, findings: list) -> None:
    """Render the dark audit dashboard inside an iframe."""
    safe_summary = html.escape(summary or "")
    score = int(score)
    ring, status, status_class = _gauge_state(score)
    counts = {"pii": 0, "type_mismatch": 0, "missing_property": 0}
    for finding in findings:
        kind = finding.get("break_type")
        if kind in counts:
            counts[kind] += 1
    pills = (
        f'<span class="stat pii">{html.escape(_plural(counts["pii"], "PII Leak", "PII Leaks"))}</span>'
        f'<span class="stat type">{html.escape(_plural(counts["type_mismatch"], "Type Mismatch", "Type Mismatches"))}</span>'
        f'<span class="stat missing">{html.escape(_plural(counts["missing_property"], "Missing Property", "Missing Properties"))}</span>'
    )
    summary_html = (
        '<div class="dash-card summary-card">'
        f'<div class="kicker">{SPARK}AI Executive Summary</div>'
        f'<p class="summary-copy">{safe_summary}</p>'
        f'<div class="stats">{pills}</div>'
        "</div>"
    )
    score_html = (
        '<div class="dash-card score-card">'
        '<div class="kicker">Health Score</div>'
        '<div class="gauge-wrap">'
        f'<div class="gauge" style="--p:{max(0, min(score, 100))};--c:{ring};"></div>'
        f'<div class="gauge-label" style="color:{ring};">{score}<small>/100</small></div>'
        "</div>"
        f'<div class="status {status_class}">{status}</div>'
        "</div>"
    )
    rows = []
    for finding in findings:
        label, kind = BADGES.get(
            finding.get("break_type"),
            (str(finding.get("break_type")), "unknown"),
        )
        detail = finding.get("summary") or finding.get("detail") or ""
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(finding.get('event_name') or ''))}</td>"
            f'<td><span class="badge {kind}">{html.escape(label)}</span></td>'
            f"<td>{html.escape(str(detail))}</td>"
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td class="empty" colspan="3">No breaks in this batch.</td></tr>')
    table_html = (
        '<div class="dash-card table-card">'
        '<div class="table-head"><h3>Detected Schema &amp; PII Errors</h3>'
        f'<span class="active">{len(findings)} active</span></div>'
        "<table><thead><tr><th>Event</th><th>Error type</th><th>Detail</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )
    html_content = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<style>
body { margin: 0; background: #0B0F19; color: #F8FAFC; font-family: Inter, system-ui, sans-serif; }
.top { display: grid; grid-template-columns: 2fr 1fr; gap: 16px; align-items: stretch; }
.dash-card { background: #1E293B; border: 1px solid #334155; border-radius: 12px; padding: 1.2rem 1.25rem 1.25rem; box-sizing: border-box; }
.summary-card { background: linear-gradient(135deg, #1E1B4B 0%, #0B0F19 100%); min-height: 248px; }
.kicker { display: flex; align-items: center; gap: 0.5rem; color: #F8FAFC; font-size: 1rem; font-weight: 650; margin-bottom: 0.85rem; }
.spark { width: 18px; height: 18px; display: block; flex: none; }
.summary-copy { color: #E2E8F0; font-size: 1.02rem; line-height: 1.6; margin: 0 0 1.1rem; }
.stats { display: flex; flex-wrap: wrap; gap: 0.85rem 1.1rem; }
.stat { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.82rem; font-weight: 650; }
.stat::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
.stat.pii { color: #FCA5A5; }
.stat.type { color: #FCD34D; }
.stat.missing { color: #C4B5FD; }
.score-card { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; min-height: 248px; }
.gauge-wrap { position: relative; width: 156px; height: 156px; margin: 0.35rem 0 0.9rem; }
.gauge { position: absolute; inset: 0; border-radius: 50%; background: conic-gradient(from -90deg, var(--c) calc(var(--p) * 1%), #334155 0); -webkit-mask: radial-gradient(farthest-side, transparent 68%, #000 69%); mask: radial-gradient(farthest-side, transparent 68%, #000 69%); }
.gauge-label { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 2.5rem; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }
.gauge-label small { color: #94A3B8; font-size: 0.78rem; font-weight: 600; letter-spacing: 0; margin-top: 0.2rem; }
.status { border-radius: 999px; padding: 0.22rem 0.7rem; font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }
.status.critical { color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }
.status.watch { color: #FCD34D; background: rgba(245, 158, 11, 0.16); }
.status.healthy { color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }
.table-card { margin-top: 16px; }
.table-head { display: flex; align-items: center; gap: 0.65rem; margin-bottom: 0.7rem; }
.table-head h3 { margin: 0; font-size: 1.12rem; color: #F8FAFC; }
.active { background: rgba(16, 185, 129, 0.16); color: #6EE7B7; border-radius: 999px; padding: 0.15rem 0.55rem; font-size: 0.75rem; font-weight: 700; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; color: #94A3B8; font-size: 0.72rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; padding: 0.65rem 0.55rem; border-bottom: 1px solid #334155; }
td { padding: 0.85rem 0.55rem; border-bottom: 1px solid rgba(51, 65, 85, 0.85); color: #F8FAFC; font-size: 0.92rem; vertical-align: middle; }
td:first-child { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
tr:last-child td { border-bottom: none; }
.badge { display: inline-flex; align-items: center; gap: 0.35rem; border-radius: 999px; padding: 0.18rem 0.6rem; font-size: 0.75rem; font-weight: 700; }
.badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.badge.pii { color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }
.badge.missing { color: #C4B5FD; background: rgba(139, 92, 246, 0.2); }
.badge.type { color: #FCD34D; background: rgba(245, 158, 11, 0.18); }
.badge.unknown { color: #93C5FD; background: rgba(59, 130, 246, 0.18); }
.badge.funnel { color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }
.badge.unexpected { color: #FDE68A; background: rgba(250, 204, 21, 0.16); }
.badge.malformed { color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }
.empty { color: #94A3B8; }
</style>
</head>
<body>
<div class="top">__TOP__</div>
__TABLE__
</body>
</html>"""
    html_content = html_content.replace("__TOP__", summary_html + score_html).replace(
        "__TABLE__", table_html
    )
    st.iframe(html_content, height=800)


def render_home() -> None:
    st.markdown(
        '<div class="glow-orb violet"></div><div class="glow-orb blue"></div>',
        unsafe_allow_html=True,
    )
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.markdown(
            '<div class="hero"><span class="pill">✨ Now with 100% Local AI</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            "<h1 style='font-size: 3.5rem; line-height: 1.1; margin-bottom: 1rem;'>Stop shipping broken analytics.</h1>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<p class="subhead">Keel audits your event tracking against your dictionary. '
            "Detect PII leaks, schema drift, and funnel breaks locally in seconds.</p>",
            unsafe_allow_html=True,
        )
        if st.button("Run Free Audit", type="primary", use_container_width=True):
            st.session_state.view = "audit"
            st.rerun()
        local_column, duckdb_column, ai_column = st.columns(3)
        local_column.markdown('<p class="feature">🔒 100% Local</p>', unsafe_allow_html=True)
        duckdb_column.markdown('<p class="feature">⚡ DuckDB Powered</p>', unsafe_allow_html=True)
        ai_column.markdown('<p class="feature">🧠 AI Summaries</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="legal"><a href="https://github.com/Chamy226/keel-tracking-health/blob/main/PRIVACY.md">Privacy</a>'
            ' · <a href="https://github.com/Chamy226/keel-tracking-health/blob/main/TERMS.md">Terms</a></p>',
            unsafe_allow_html=True,
        )


def render_audit() -> None:
    if st.button("← Back to Home", type="tertiary"):
        st.session_state.view = "home"
        st.rerun()
    _, center, _ = st.columns([1, 6, 1])
    with center:
        st.markdown(
            '<h2 class="page-title">Upload your tracking files</h2>'
            '<p class="subhead">Drop your event dictionary and a raw event batch. The audit starts when both files are in.</p>',
            unsafe_allow_html=True,
        )
        dictionary_column, events_column = st.columns(2)
        with dictionary_column:
            dictionary_file = st.file_uploader(
                "dictionary.yaml",
                type=["yaml", "yml"],
                key="dictionary_upload",
            )
        with events_column:
            events_file = st.file_uploader(
                "events.jsonl",
                type=["jsonl"],
                key="events_upload",
            )
        run_demo = st.button(
            "Or run the demo with planted bugs",
            type="primary",
            use_container_width=True,
        )
    if run_demo:
        st.session_state.audit_source = "demo"
        st.session_state.view = "loading"
        st.rerun()
    if dictionary_file is not None and events_file is not None:
        dictionary_bytes = dictionary_file.getvalue()
        events_bytes = events_file.getvalue()
        if _dictionary_is_valid(dictionary_bytes) and _events_are_valid(events_bytes):
            st.session_state.audit_source = "upload"
            st.session_state.dictionary_bytes = dictionary_bytes
            st.session_state.events_bytes = events_bytes
            st.session_state.view = "loading"
            st.rerun()


def render_loading() -> None:
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.markdown('<div class="loading-gap"></div>', unsafe_allow_html=True)
        with st.status("Running Keel Pipeline...", expanded=True) as status:
            st.write("Ingesting raw events (Bronze layer)...")
            time.sleep(1)
            st.write("Validating schema, PII, and schema drift (Silver layer)...")
            if st.session_state.get("audit_source") == "upload":
                scored = _score_in_session_dir(
                    st.session_state.get("dictionary_bytes"),
                    st.session_state.get("events_bytes"),
                )
            else:
                scored = _score_in_session_dir(None, None)
            time.sleep(1)
            st.write("Generating AI Executive Summary (Gold layer)...")
            time.sleep(1)
            status.update(label="Keel pipeline complete", state="complete")
    _remember_audit(scored)
    st.session_state.view = "results" if scored is not None else "audit"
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
    )
    download_column, restart_column = st.columns(2)
    with download_column:
        st.download_button(
            label="Download Report",
            data=st.session_state.report_html or "",
            file_name="keel_audit_report.html",
            mime="text/html",
            use_container_width=True,
        )
    with restart_column:
        if st.button("Start New Audit", use_container_width=True):
            _open_audit()


if st.session_state.view == "home":
    render_home()
elif st.session_state.view == "audit":
    render_audit()
elif st.session_state.view == "loading":
    render_loading()
elif st.session_state.view == "results":
    render_results()
