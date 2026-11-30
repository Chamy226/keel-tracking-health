"""Local Streamlit shell for the Keel tracking-health scorer."""

from __future__ import annotations

import html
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

BADGES = {
    "pii": ("PII Leak", "pii"),
    "missing_property": ("Missing Property", "missing"),
    "type_mismatch": ("Type Mismatch", "type"),
    "unknown_event": ("Unknown Event", "unknown"),
    "Funnel Break": ("Funnel Break", "funnel"),
}

st.set_page_config(
    page_title="Keel: Tracking Health Auditor",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    html, body, .stApp, [class*="css"] { font-family: "Inter", -apple-system, BlinkMacSystemFont, sans-serif; }
    .stApp { background: #0B0F19 !important; color: #F8FAFC; }
    .block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1180px; }
    h1, [data-testid="stHeading"] h1, [data-testid="stHeading"] h1 span,
    h2, [data-testid="stHeading"] h2, [data-testid="stHeading"] h2 span,
    h3, [data-testid="stHeading"] h3, [data-testid="stHeading"] h3 span { color: #F8FAFC !important; font-weight: 700 !important; letter-spacing: -0.03em; }
    [data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] { color: #94A3B8; }
    #MainMenu, [data-testid="stMainMenu"], [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stAppDeployButton"], footer, .stDeployButton, .stAppDeployButton { display: none !important; visibility: hidden !important; height: 0 !important; }
    header[data-testid="stHeader"] { background: transparent; }
    header [data-testid="stMainMenuButton"], header [data-testid="stBaseButton-header"] { display: none !important; }
    [data-testid="stSidebar"], [data-testid="stSidebar"] > div, [data-testid="stSidebarContent"], [data-testid="stSidebarHeader"] { background: #0A192F !important; border-right: 1px solid #334155; }
    [data-testid="stSidebarContent"] { padding: 1.25rem 1.1rem 1.5rem !important; }
    [data-testid="stSidebarHeader"] { padding: 0.35rem 0.4rem 0 !important; background: #0A192F !important; }
    [data-testid="stSidebar"] p, [data-testid="stSidebar"] span, [data-testid="stSidebar"] li, [data-testid="stSidebar"] label, [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p, [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h1 span, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h2 span, [data-testid="stSidebar"] h3, [data-testid="stSidebar"] h3 span { color: #FFFFFF !important; }
    [data-testid="stSidebarCollapseButton"] button, [data-testid="stSidebarCollapsedControl"] button { color: #F8FAFC !important; background: transparent !important; }
    .keel-side { padding: 1.15rem 1.15rem 1.6rem; }
    .keel-brand { display: flex; align-items: center; gap: 0.65rem; margin-bottom: 1.35rem; font-weight: 700; font-size: 1.15rem; letter-spacing: -0.03em; color: #F8FAFC; }
    .keel-mark { width: 32px; height: 32px; border-radius: 9px; display: grid; place-items: center; background: linear-gradient(135deg, #8B5CF6, #A78BFA); color: #FFFFFF; font-weight: 700; }
    .keel-side h3 { margin: 1.15rem 0 0.35rem; font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; color: #94A3B8 !important; }
    .keel-side p { color: #94A3B8 !important; font-size: 0.92rem; line-height: 1.55; }
    .keel-side code { background: rgba(139, 92, 246, 0.18) !important; color: #DDD6FE !important; border-radius: 6px; padding: 0.05rem 0.35rem; }
    .stButton > button, button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-secondary"] { border-radius: 8px !important; background: linear-gradient(90deg, #7C3AED, #8B5CF6) !important; color: #FFFFFF !important; border: none !important; font-weight: 600 !important; box-shadow: 0 8px 20px rgba(139, 92, 246, 0.28); }
    .stButton > button:hover, button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-secondary"]:hover { color: #FFFFFF !important; border: none !important; box-shadow: 0 12px 28px rgba(139, 92, 246, 0.45); }
    [data-testid="stFileUploader"] { background: #1E293B; border: 1px solid #334155; border-radius: 12px; padding: 0.85rem 1rem 0.45rem; }
    [data-testid="stFileUploader"] label, [data-testid="stFileUploader"] [data-testid="stWidgetLabel"] p, [data-testid="stFileUploaderDropzoneInstructions"], [data-testid="stFileUploaderDropzoneInstructions"] span { color: #94A3B8 !important; }
    [data-testid="stFileUploaderDropzone"] { background: #0B0F19; border: 1px dashed #334155; border-radius: 12px; }
    [data-testid="stFileUploader"] section button, [data-testid="stFileUploader"] button { background: linear-gradient(90deg, #7C3AED, #8B5CF6) !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; box-shadow: none !important; }
    [data-testid="stVerticalBlockBorderWrapper"] { background: #1E293B !important; border: 1px solid #334155 !important; border-radius: 12px !important; padding: 0.35rem 0.85rem 0.85rem !important; }
    [data-testid="stVerticalBlockBorderWrapper"] p, [data-testid="stVerticalBlockBorderWrapper"] strong { color: #F8FAFC !important; }
    .dash-card { background: #1E293B; border: 1px solid #334155; border-radius: 12px; padding: 1.2rem 1.25rem 1.25rem; min-height: 248px; box-sizing: border-box; }
    .summary-card { background: linear-gradient(135deg, #1E1B4B 0%, #0B0F19 100%); }
    .kicker { display: flex; align-items: center; gap: 0.5rem; color: #F8FAFC; font-size: 1rem; font-weight: 650; margin-bottom: 0.85rem; }
    .spark { width: 18px; height: 18px; display: block; flex: none; }
    .summary-copy { color: #E2E8F0 !important; font-size: 1.02rem; line-height: 1.6; margin: 0 0 1.1rem; }
    .stats { display: flex; flex-wrap: wrap; gap: 0.85rem 1.1rem; }
    .stat { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.82rem; font-weight: 650; }
    .stat::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
    .stat.pii { color: #FCA5A5; }
    .stat.type { color: #FCD34D; }
    .stat.missing { color: #C4B5FD; }
    .score-card { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
    .gauge-wrap { position: relative; width: 156px; height: 156px; margin: 0.35rem 0 0.9rem; }
    .gauge { position: absolute; inset: 0; border-radius: 50%; background: conic-gradient(from -90deg, var(--c) calc(var(--p) * 1%), #334155 0); -webkit-mask: radial-gradient(farthest-side, transparent 68%, #000 69%); mask: radial-gradient(farthest-side, transparent 68%, #000 69%); }
    .gauge-label { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; color: var(--c); font-size: 2.5rem; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }
    .gauge-label small { color: #94A3B8; font-size: 0.78rem; font-weight: 600; letter-spacing: 0; margin-top: 0.2rem; }
    .status { border-radius: 999px; padding: 0.22rem 0.7rem; font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }
    .status.critical { color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }
    .status.watch { color: #FCD34D; background: rgba(245, 158, 11, 0.16); }
    .status.healthy { color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }
    iframe { border: none !important; background: #0B0F19; }
    .table-card { min-height: 0; margin-top: 0.35rem; }
    .table-head { display: flex; align-items: center; gap: 0.65rem; margin-bottom: 0.7rem; }
    .table-head h3 { margin: 0; font-size: 1.12rem; color: #F8FAFC; }
    .active { background: rgba(16, 185, 129, 0.16); color: #6EE7B7; border-radius: 999px; padding: 0.15rem 0.55rem; font-size: 0.75rem; font-weight: 700; }
    .table-card table { width: 100%; border-collapse: collapse; }
    .table-card th { text-align: left; color: #94A3B8; font-size: 0.72rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; padding: 0.65rem 0.55rem; border-bottom: 1px solid #334155; }
    .table-card td { padding: 0.85rem 0.55rem; border-bottom: 1px solid rgba(51, 65, 85, 0.85); color: #F8FAFC; font-size: 0.92rem; vertical-align: middle; }
    .table-card td:first-child { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    .table-card tr:last-child td { border-bottom: none; }
    .badge { display: inline-flex; align-items: center; gap: 0.35rem; border-radius: 999px; padding: 0.18rem 0.6rem; font-size: 0.75rem; font-weight: 700; }
    .badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
    .badge.pii { color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }
    .badge.missing { color: #C4B5FD; background: rgba(139, 92, 246, 0.2); }
    .badge.type { color: #FCD34D; background: rgba(245, 158, 11, 0.18); }
    .badge.unknown { color: #93C5FD; background: rgba(59, 130, 246, 0.18); }
    .badge.funnel { color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }
    .empty { color: #94A3B8 !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(
        '<div class="keel-brand"><span class="keel-mark">K</span> Keel</div>',
        unsafe_allow_html=True,
    )
    st.subheader("About Keel")
    st.write(
        "Keel automatically audits your event tracking data against your dictionary. "
        "Catch missing properties, type mismatches, and PII leaks before they ruin your dashboards."
    )
    st.subheader("How to use")
    st.markdown(
        "1\\. Upload your `dictionary.yaml`.\n\n"
        "2\\. Upload your `events.jsonl`.\n\n"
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

with st.container(border=True):
    st.markdown("**Planted demo batch**")
    run_demo = st.button("Run Demo with Planted Bugs", type="primary", use_container_width=True)


SPARK = (
    '<svg class="spark" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">'
    '<path fill="#8B5CF6" d="M12 1.2 14.1 9.2 22.2 12 14.1 14.8 12 22.8 9.9 14.8 1.8 12 9.9 9.2 12 1.2Z"/>'
    "</svg>"
)


def _plural(count: int, singular: str, plural: str) -> str:
    noun = singular if count == 1 else plural
    return f"{count} {noun}"


def _gauge_state(score: int) -> tuple[str, str, str]:
    if score < 70:
        return "#EF4444", "Critical", "critical"
    if score > 80:
        return "#10B981", "Healthy", "healthy"
    return "#F59E0B", "Watch", "watch"


def render_dashboard(score: int, summary: str, findings: list) -> str:
    """Render the dark audit dashboard and return the HTML that was injected."""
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
        label, kind = BADGES.get(finding.get("break_type"), (str(finding.get("break_type")), "unknown"))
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
    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap">
<style>
body {{ margin: 0; background: #0B0F19; color: #F8FAFC; font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif; }}
.top {{ display: grid; grid-template-columns: 2fr 1fr; gap: 16px; align-items: stretch; }}
.dash-card {{ background: #1E293B; border: 1px solid #334155; border-radius: 12px; padding: 1.2rem 1.25rem 1.25rem; box-sizing: border-box; }}
.summary-card {{ background: linear-gradient(135deg, #1E1B4B 0%, #0B0F19 100%); min-height: 248px; }}
.kicker {{ display: flex; align-items: center; gap: 0.5rem; color: #F8FAFC; font-size: 1rem; font-weight: 650; margin-bottom: 0.85rem; }}
.spark {{ width: 18px; height: 18px; display: block; flex: none; }}
.summary-copy {{ color: #E2E8F0; font-size: 1.02rem; line-height: 1.6; margin: 0 0 1.1rem; }}
.stats {{ display: flex; flex-wrap: wrap; gap: 0.85rem 1.1rem; }}
.stat {{ display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.82rem; font-weight: 650; }}
.stat::before {{ content: ""; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }}
.stat.pii {{ color: #FCA5A5; }}
.stat.type {{ color: #FCD34D; }}
.stat.missing {{ color: #C4B5FD; }}
.score-card {{ display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; min-height: 248px; }}
.gauge-wrap {{ position: relative; width: 156px; height: 156px; margin: 0.35rem 0 0.9rem; }}
.gauge {{ position: absolute; inset: 0; border-radius: 50%; background: conic-gradient(from -90deg, var(--c) calc(var(--p) * 1%), #334155 0); -webkit-mask: radial-gradient(farthest-side, transparent 68%, #000 69%); mask: radial-gradient(farthest-side, transparent 68%, #000 69%); }}
.gauge-label {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 2.5rem; font-weight: 700; letter-spacing: -0.04em; line-height: 1; }}
.gauge-label small {{ color: #94A3B8; font-size: 0.78rem; font-weight: 600; letter-spacing: 0; margin-top: 0.2rem; }}
.status {{ border-radius: 999px; padding: 0.22rem 0.7rem; font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }}
.status.critical {{ color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }}
.status.watch {{ color: #FCD34D; background: rgba(245, 158, 11, 0.16); }}
.status.healthy {{ color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }}
.table-card {{ margin-top: 16px; }}
.table-head {{ display: flex; align-items: center; gap: 0.65rem; margin-bottom: 0.7rem; }}
.table-head h3 {{ margin: 0; font-size: 1.12rem; color: #F8FAFC; }}
.active {{ background: rgba(16, 185, 129, 0.16); color: #6EE7B7; border-radius: 999px; padding: 0.15rem 0.55rem; font-size: 0.75rem; font-weight: 700; }}
table {{ width: 100%; border-collapse: collapse; }}
th {{ text-align: left; color: #94A3B8; font-size: 0.72rem; font-weight: 650; letter-spacing: 0.08em; text-transform: uppercase; padding: 0.65rem 0.55rem; border-bottom: 1px solid #334155; }}
td {{ padding: 0.85rem 0.55rem; border-bottom: 1px solid rgba(51, 65, 85, 0.85); color: #F8FAFC; font-size: 0.92rem; vertical-align: middle; }}
td:first-child {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
tr:last-child td {{ border-bottom: none; }}
.badge {{ display: inline-flex; align-items: center; gap: 0.35rem; border-radius: 999px; padding: 0.18rem 0.6rem; font-size: 0.75rem; font-weight: 700; }}
.badge::before {{ content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }}
.badge.pii {{ color: #FCA5A5; background: rgba(239, 68, 68, 0.16); }}
.badge.missing {{ color: #C4B5FD; background: rgba(139, 92, 246, 0.2); }}
.badge.type {{ color: #FCD34D; background: rgba(245, 158, 11, 0.18); }}
.badge.unknown {{ color: #93C5FD; background: rgba(59, 130, 246, 0.18); }}
.badge.funnel {{ color: #6EE7B7; background: rgba(16, 185, 129, 0.16); }}
.empty {{ color: #94A3B8; }}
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
    return html_content


def _show_report(dictionary_path: Path, events_path: Path) -> None:
    result = score(dictionary_path, events_path, REPORT_PATH)
    render_dashboard(result["health_score"], result["executive_summary"], result["findings"])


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
