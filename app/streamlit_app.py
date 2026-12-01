"""GrievanceIQ dashboard — driven by the live pipeline (not saved files)."""
from __future__ import annotations

import sys
from pathlib import Path

# Ensure ``from pipeline.run import ...`` (and the sibling ``app``/``giq``
# packages) resolve no matter which directory Streamlit launches
# ``app/streamlit_app.py`` from. The repository root is the folder that
# contains the ``pipeline`` package (a sibling of ``app/``).
_here = Path(__file__).resolve()
for _p in [_here.parent, *_here.parents]:
    if (_p / "pipeline").is_dir():
        sys.path.insert(0, str(_p))
        break
ROOT = next((p for p in [_here.parent, *_here.parents] if (p / "pipeline").is_dir()), _here.parent)
import re
import io
import csv
import json
import base64
import hashlib
import joblib
import traceback
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pipeline.run import (
    run_pipeline,
    simulate,
    PipelineResult,
    CATEGORY_DISPLAY,
    PipelineError,
)
from giq.config_loader import Config, load_config
from giq.logging_utils import get_logger

logger = get_logger(__name__)
from app.theme import (
    get_theme,
    inject_css_variables,
    theme_name,
    theme_toggle_button,
    plotly_template,
    plotly_layout,
    PRIORITY_CHIP_COLORS,
)

FILE_NAMES = [
    "clean.csv",
    "enriched.csv",
    "clusters.csv",
    "root_causes.json",
    "actions.json",
    "simulation.json",
    "evaluation.json",
]

APP_ICON = "🎯"
APP_TITLE = "GrievanceIQ"
APP_TAGLINE = "Root-cause intelligence for repeat-complaint prevention"

# ── Glossary (plain-English definitions for complaint-cell managers) ─────────
GLOSSARY = {
    "Repeat rate": "Share of complaints that come back from the same customer within a short window. High repeat = the fix didn't stick.",
    "Closed-not-fixed": "Complaints marked 'closed' but the underlying issue wasn't actually resolved. A warning sign of paper-over fixes.",
    "Systemic score": "How widespread and recurring a problem is across the network. Higher = affects more customers, keeps coming back.",
    "Lift": "How much more likely this issue is vs. normal. '6x more likely than normal' means it happens 6× more often than expected.",
    "Confidence": "How sure the model is that this root cause is correct. Based on data volume and pattern clarity.",
}

EFFORT_LABELS = {"low": "Low effort", "medium": "Medium effort", "high": "High effort"}

# ---------------------------------------------------------------------------
# Live pipeline session state + cached runner (keyed by file hash)
# ---------------------------------------------------------------------------
def _ensure_session_state() -> None:
    defaults = {
        "pipeline_result": None,
        "run_id": None,
        "file_hash": None,
        "pipeline_progress": 0.0,
        "pipeline_stage": "",
        "pipeline_running": False,
        "raw_df": None,
        "last_analysed": None,
        "complaint_count": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


@st.cache_data(show_spinner=False, ttl=300)
def _cached_run_pipeline(file_hash: str, config_path: str) -> PipelineResult:
    """Run the pipeline, cached by the hash of the source CSV file."""
    raw_df = pd.read_csv(ROOT / "uploads" / f"{file_hash}.csv")
    return run_pipeline(raw_df, config_path=config_path, progress_cb=None)


def _save_uploaded_file(uploaded) -> str:
    file_hash = hashlib.md5(uploaded.getvalue()).hexdigest()
    dest = ROOT / "uploads" / f"{file_hash}.csv"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(uploaded.getvalue())
    return file_hash


def _update_progress(stage_name: str, pct: float) -> None:
    st.session_state.pipeline_stage = stage_name
    st.session_state.pipeline_progress = float(pct)


def format_root_cause_name(cluster_label: str) -> str:
    """Convert a raw root cause id like 'network_fault-cluster-3' into a
    readable name like 'Network Fault · Cluster 3'. Never returns 'Other'."""
    match = re.compile(r"^(.+)-cluster-(\d+)$").match(str(cluster_label or ""))
    if match:
        category, number = match.group(1), match.group(2)
        display = CATEGORY_DISPLAY.get(category, category.replace("_", " ").title())
        return f"{display} · Cluster {number}"
    return str(cluster_label)


def _parse_summary(summary: str) -> dict:
    """Pull plain-English facts out of a machine-generated issue_summary."""
    facts = {}
    tower = re.search(r"tower_id=([^\s,)]+)", summary)
    if tower:
        facts["tower_id"] = tower.group(1)
    circle = re.search(r"circle=([^\s,)]+)", summary)
    if circle:
        facts["circle"] = circle.group(1)
    pct = re.search(r"([\d.]+)% of cluster", summary)
    if pct:
        facts["pct_of_cluster"] = float(pct.group(1))
    cnf = re.search(r"Closed-not-fixed rate: ([\d.]+)%", summary)
    if cnf:
        facts["closed_not_fixed_rate"] = float(cnf.group(1))
    rr = re.search(r"Repeat rate: ([\d.]+)%", summary)
    if rr:
        facts["repeat_rate"] = float(rr.group(1))
    temporal = re.search(r"Temporal pattern: (\w+)", summary)
    if temporal:
        facts["temporal"] = temporal.group(1)
    return facts


def _format_lift_plain(text: str) -> str:
    """Convert 'lift=6.1x' → '6x more likely than normal'."""
    def _repl(m):
        val = float(m.group(1))
        return f"{val:.0f}x more likely than normal"
    return re.sub(r"lift=([\d.]+)x", _repl, str(text))


def _root_cause_story(rc: dict) -> dict:
    """Build a 3-step plain-English story from a root cause record."""
    summary = rc.get("issue_summary", "")
    facts = _parse_summary(summary)
    root_cause_text = rc.get("root_cause", "")
    evidence = rc.get("evidence", [])

    # 1. What's happening
    if facts.get("tower_id") and facts.get("pct_of_cluster") is not None:
        happening = (
            f"Most complaints in this group come from one tower "
            f"({facts['tower_id']}) and it accounts for "
            f"{facts['pct_of_cluster']:.0f}% of all complaints in this cluster."
        )
    elif facts.get("circle") and facts.get("pct_of_cluster") is not None:
        happening = (
            f"Most complaints in this group come from one area "
            f"({facts['circle']}) — it makes up "
            f"{facts['pct_of_cluster']:.0f}% of this cluster."
        )
    else:
        happening = "This complaint cluster keeps coming back across multiple customers."

    # 2. Why we think so
    why_parts = []
    for item in evidence[:3]:
        clean = _format_lift_plain(item)
        clean = re.sub(r"^[a-z_]+=.*?:\s*", "", clean)
        clean = clean.replace("tower_id=", "Tower ").replace("circle=", "Area ")
        if clean.strip():
            why_parts.append("• " + clean.strip())
    if not why_parts:
        why_parts.append("• The data shows a clear repeat pattern for this issue.")
    why_text = " ".join(why_parts)

    # 3. What to do
    rct = rc.get("root_cause_type", "cluster")
    do_map = {
        "infrastructure": "Send a field team to inspect and repair the affected tower or equipment.",
        "process": "Review and change the operating procedure so this stops recurring.",
        "policy": "Update the policy or rule that is causing repeat complaints.",
        "staffing_training": "Provide additional training or staffing for the affected team.",
        "software_defect": "Escalate to the software team to fix the underlying defect.",
    }
    doing = do_map.get(rct, "Assign a team to investigate and resolve the underlying cause.")

    return {"happening": happening, "why": why_text, "doing": doing}


def generate_key_insight(root_causes: list) -> str:
    """Auto-generate a one-line key insight from the top root cause."""
    if not root_causes:
        return ""
    summary = root_causes[0].get("issue_summary", "")
    tower_match = re.search(r"tower_id=([^\s,)]+)", summary)
    pct_match = re.search(r"([\d.]+)% of cluster", summary)
    if tower_match and pct_match:
        tower = tower_match.group(1)
        pct = float(pct_match.group(1))
        return (
            f"🔍 <b>Key insight:</b> Tower {tower} drives {pct:.0f}% of the "
            f"top cluster's complaints — the single biggest repeat-complaint driver."
        )
    circle_match = re.search(r"circle=([^\s,)]+)", summary)
    if circle_match and pct_match:
        circle = circle_match.group(1)
        pct = float(pct_match.group(1))
        return (
            f"🔍 <b>Key insight:</b> {circle} accounts for {pct:.0f}% of the "
            f"top cluster's complaints — the biggest repeat-complaint driver."
        )
    return ""


def render_download_report(clean, flags, root_causes, actions, simulation) -> None:
    """Export top root causes and actions as CSV + HTML report (printable to PDF)."""
    st.markdown("#### 📥 Download report")

    # Build CSV bundle
    csv_parts = []
    if root_causes:
        rc_rows = []
        for rc in (root_causes or [])[:10]:
            rc_rows.append({
                "cluster_id": rc.get("cluster_id", ""),
                "cluster_label": rc.get("cluster_label", ""),
                "name": format_root_cause_name(rc.get("cluster_label", "")),
                "type": rc.get("root_cause_type", ""),
                "systemic_score": float(rc.get("systemic_score", 0) or 0),
                "confidence": float(rc.get("confidence", 0) or 0),
                "summary": rc.get("issue_summary", ""),
            })
        csv_parts.append(("top_root_causes.csv", pd.DataFrame(rc_rows)))

    if actions:
        act_rows = []
        for a in (actions or [])[:10]:
            act_rows.append({
                "action_id": a.get("action_id", ""),
                "title": format_root_cause_name(str(a.get("title", "")).replace("Fix ", "", 1)),
                "priority": a.get("priority", ""),
                "effort": a.get("effort", ""),
                "owner": a.get("owner", ""),
                "complaints_avoided_per_month": float(a.get("expected_complaints_avoided_per_month", 0) or 0),
                "reduction_pct": float(a.get("expected_reduction_pct", 0) or 0),
                "description": a.get("description", ""),
            })
        csv_parts.append(("top_actions.csv", pd.DataFrame(act_rows)))

    col_csv, col_html = st.columns(2)
    with col_csv:
        if csv_parts:
            combined = pd.concat([df for _, df in csv_parts], keys=[name for name, _ in csv_parts])
            csv_bytes = combined.to_csv(index=True).encode("utf-8")
            st.download_button(
                "⬇️ Download CSV",
                data=csv_bytes,
                file_name="grievanceiq_report.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.button("⬇️ Download CSV", disabled=True, use_container_width=True)

    with col_html:
        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>GrievanceIQ Report</title>
<style>body{{font-family:sans-serif;color:#0f172a;padding:2rem;}}
h1{{color:#4f46e5;}}table{{border-collapse:collapse;width:100%;margin:1rem 0;}}
th,td{{border:1px solid #e2e8f0;padding:0.5rem;text-align:left;}}
th{{background:#f8fafc;}}</style></head>
<body>
<h1>🎯 GrievanceIQ — Complaint Intelligence Report</h1>
<p><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
<h2>Top Root Causes</h2>
<table><tr><th>Name</th><th>Type</th><th>Systemic Score</th><th>Confidence</th></tr>
{"".join(f"<tr><td>{format_root_cause_name(rc.get('cluster_label',''))}</td><td>{rc.get('root_cause_type','')}</td><td>{float(rc.get('systemic_score',0) or 0):.1f}</td><td>{float(rc.get('confidence',0) or 0):.0%}</td></tr>" for rc in (root_causes or [])[:10])}
</table>
<h2>Top Actions</h2>
<table><tr><th>Action</th><th>Priority</th><th>Effort</th><th>Owner</th><th>Avoided/mo</th></tr>
{"".join(f"<tr><td>{format_root_cause_name(str(a.get('title','')).replace('Fix ','',1))}</td><td>{a.get('priority','')}</td><td>{a.get('effort','')}</td><td>{a.get('owner','')}</td><td>{float(a.get('expected_complaints_avoided_per_month',0) or 0):.1f}</td></tr>" for a in (actions or [])[:10])}
</table>
</body></html>"""
        st.download_button(
            "📄 Download HTML report",
            data=html.encode("utf-8"),
            file_name="grievanceiq_report.html",
            mime="text/html",
            use_container_width=True,
        )
        st.caption("Open in browser → Print → Save as PDF")


def inject_css() -> None:
    """Inject theme CSS variables from the active palette."""
    theme = get_theme()
    inject_css_variables(theme)


def render_sidebar(processed: Path) -> None:
    """Render the sidebar with branding and live pipeline run controls."""
    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding-bottom: 1.5rem; border-bottom: 1px solid var(--giq-border); margin-bottom: 1rem;">
                <div style="font-size: 1.75rem; font-weight: 700; color: var(--giq-text);">{APP_TITLE}</div>
                <div style="font-size: 0.8rem; color: var(--giq-text-muted); margin-top: 0.25rem;">Enterprise</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # ── Live pipeline run controls ─────────────────────────────────────
        st.markdown("#### 🚀 Run pipeline")

        # Bundled demo data: one-click sample, placed above the uploader.
        st.caption("1,500 sample telecom complaints")
        if st.button(
            "Use demo data",
            key="sidebar_use_demo",
            use_container_width=True,
            type="primary",
        ):
            config_path = st.session_state.get(
                "pipeline_config", str(ROOT / "config" / "telecom.yaml")
            )
            _run_demo_pipeline(config_path)

        st.download_button(
            "⬇️ Download demo CSV",
            data=_load_demo_bytes(),
            file_name="sample_complaints.csv",
            mime="text/csv",
            key="sidebar_download_demo",
            use_container_width=True,
        )

        st.divider()

        st.caption("Upload a complaints CSV and run all stages live.")
        uploaded = st.file_uploader(
            "Complaints CSV", type=["csv"], key="pipeline_csv_uploader"
        )
        # Uploading a file overrides the active demo dataset.
        if uploaded is not None:
            st.session_state.active_dataset_source = "upload"
            st.session_state.active_dataset_name = uploaded.name

        config_path = st.text_input(
            "Config path",
            value=str(ROOT / "config" / "telecom.yaml"),
            key="pipeline_config",
        )

        col_run, col_clear = st.columns([2, 1])
        with col_run:
            run_clicked = st.button(
                "Run pipeline", key="run_pipeline_btn", use_container_width=True,
                type="primary",
            )
        with col_clear:
            if st.button("Clear", key="clear_pipeline_btn", use_container_width=True):
                for k in (
                    "pipeline_result", "run_id", "file_hash",
                    "pipeline_progress", "pipeline_stage", "raw_df",
                ):
                    st.session_state[k] = None if k != "pipeline_progress" else 0.0
                st.session_state.pipeline_stage = ""
                st.rerun()

        if run_clicked:
            if uploaded is None:
                st.error("Please upload a CSV file first.")
            else:
                try:
                    file_hash = _save_uploaded_file(uploaded)
                    st.session_state.file_hash = file_hash
                    st.session_state.active_dataset_source = "upload"
                    st.session_state.active_dataset_name = uploaded.name
                    raw_df = pd.read_csv(ROOT / "uploads" / f"{file_hash}.csv")
                    st.session_state.raw_df = raw_df
                    st.session_state.pipeline_running = True
                    st.session_state.pipeline_progress = 0.0
                    st.session_state.pipeline_stage = "starting"
                    # Run live (cached by file hash on repeat runs).
                    result = _cached_run_pipeline(file_hash, config_path)
                    st.session_state.pipeline_result = result
                    st.session_state.run_id = result.run_id
                    st.session_state.pipeline_running = False
                    st.session_state.pipeline_progress = 100.0
                    st.session_state.pipeline_stage = "complete"
                    st.success(f"Pipeline complete — run {result.run_id}")
                    st.rerun()
                except PipelineError as exc:
                    st.session_state.pipeline_running = False
                    st.error(f"{exc}")
                    logger.error("Pipeline error: %s", exc, exc_info=True)
                except Exception as exc:  # never crash the dashboard
                    st.session_state.pipeline_running = False
                    st.error(f"Pipeline failed: {exc}")
                    logger.error("Unexpected pipeline error: %s", exc, exc_info=True)

        if st.session_state.pipeline_running:
            st.progress(st.session_state.pipeline_progress / 100.0)
            st.caption(f"Stage: {st.session_state.pipeline_stage}")

        if st.session_state.run_id:
            st.caption(f"Current run: `{st.session_state.run_id}`")

        st.divider()

        # ── Pipeline status (outputs of current run) ───────────────────────
        with st.expander("Pipeline status", expanded=False):
            result = st.session_state.pipeline_result
            if result is None:
                st.caption("No run yet. Upload a CSV and run the pipeline.")
            else:
                meta = result.cluster_summary.get("meta", {})
                status_rows = [
                    ("clean", len(result.clean)),
                    ("enrich", len(result.enriched)),
                    ("cluster", meta.get("n_clusters", 0)),
                    ("patterns", len(result.patterns.get("hotspots", []))),
                    ("root_causes", len(result.root_causes)),
                    ("actions", len(result.actions)),
                    ("evaluation", result.evaluation.get("clusters_analyzed", 0)),
                ]
                for name, count in status_rows:
                    st.markdown(
                        f'<div class="giq-pipeline-badge"><span class="dot" aria-hidden="true">✓</span>{name} · {count}</div>',
                        unsafe_allow_html=True,
                    )


def render_header(download_callback=None, last_analysed=None, complaint_count=None) -> None:
    """Render the sticky top app header with logo, title, tagline, theme toggle, and download report button."""
    st.markdown('<div class="giq-header-wrap giq-fade-in">', unsafe_allow_html=True)
    col_logo, col_toggle, col_dl = st.columns([5, 1, 1.5])
    with col_logo:
        st.markdown(
            f"""
            <div style="display: flex; align-items: center; gap: 1rem;">
                <div style="font-size: 2.25rem; line-height: 1;">{APP_ICON}</div>
                <div>
                    <div style="font-size: 1.35rem; font-weight: 700; color: var(--giq-text); letter-spacing: -0.01em;">{APP_TITLE}</div>
                    <div style="font-size: 0.85rem; color: var(--giq-text-muted); font-weight: 400;">{APP_TAGLINE}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_toggle:
        theme_toggle_button()
    with col_dl:
        if download_callback:
            download_callback()

    # Last analysed strip
    if last_analysed and complaint_count is not None:
        st.markdown(
            f"""
            <div style="display: flex; justify-content: flex-end; margin-top: 0.35rem; padding-right: 0.5rem;">
                <div style="background: var(--giq-surface-alt); border: 1px solid var(--giq-border); border-radius: 8px; padding: 0.35rem 0.75rem; font-size: 0.82rem; color: var(--giq-text-muted);">
                    <strong>Last analysed:</strong> {last_analysed} · <strong>{complaint_count:,}</strong> complaints
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown('</div>', unsafe_allow_html=True)


def render_footer(data_source: str = "data/telecom/processed/") -> None:
    """Render a small footer with last updated time and data source."""
    st.divider()
    st.markdown(
        f"""
        <div style="display: flex; justify-content: space-between; align-items: center; color: var(--giq-text-muted); font-size: 0.8rem; padding-top: 0.75rem;">
            <div>GrievanceIQ · Enterprise Complaint Intelligence</div>
            <div>Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')} · Data: {data_source}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dataset_banner(config_path: str) -> None:
    """Banner showing the active dataset.

    Shows ``Using: Demo data (1,500 complaints)`` when the bundled demo is active or
    ``Using: <filename>`` when an uploaded file overrides it. Uploading a file overrides
    the demo; a ``Back to demo data`` button restores the demo and re-runs the pipeline.
    """
    source = st.session_state.get("active_dataset_source")
    name = st.session_state.get("active_dataset_name")
    if source == "demo":
        st.info("Using: Demo data (1,500 complaints)")
    elif source == "upload" and name:
        bcol1, bcol2 = st.columns([6, 1])
        with bcol1:
            st.info(f"Using: {name}")
        with bcol2:
            if st.button(
                "Back to demo data",
                key="banner_back_to_demo",
                use_container_width=True,
            ):
                _run_demo_pipeline(config_path)
                st.rerun()


# ---------------------------------------------------------------------------
# Data tab helpers
# ---------------------------------------------------------------------------
SAMPLE_DATA_PATH = ROOT / "data" / "telecom" / "raw" / "complaints.csv"

# Bundled demo data shipped with the app (project root: data/sample_complaints.csv).
# Resolved relative to this file so it never depends on the current working directory;
# no absolute or C:\\ paths are used.
DEMO_DATA_PATH = ROOT / "data" / "sample_complaints.csv"

REQUIRED_COLUMNS = [
    "complaint_id", "created_at", "customer_id", "complaint_text",
]
RECOMMENDED_COLUMNS = [
    "circle", "tower_id", "plan", "channel", "agent_id", "vendor",
    "billing_release", "status", "resolved_at", "resolution_note",
]


def _validate_uploaded_csv(df: pd.DataFrame, cfg: Config) -> tuple[bool, list[str], list[str]]:
    """Validate an uploaded CSV against required/recommended columns.

    Returns (is_valid, errors, warnings).
    """
    errors = []
    warnings = []
    present = set(df.columns)

    for col in REQUIRED_COLUMNS:
        if col not in present:
            errors.append(f"Missing required column: `{col}`")
        else:
            # Check for missing values in required columns
            missing = df[col].astype(str).str.strip().eq("").sum()
            if missing > 0:
                errors.append(f"`{col}` has {missing} row(s) with empty values")

    for col in RECOMMENDED_COLUMNS:
        if col not in present:
            warnings.append(f"Missing recommended column: `{col}` (some insights may be limited)")

    if len(df) == 0:
        errors.append("The CSV contains no data rows.")

    text_col = cfg.role("text")
    if text_col in present:
        empty_text = df[text_col].astype(str).str.strip().eq("").sum()
        if empty_text > 0:
            warnings.append(f"{empty_text} row(s) have empty complaint text (will be dropped during cleaning).")

    is_valid = len(errors) == 0
    return is_valid, errors, warnings


def _get_template_csv() -> str:
    """Generate a template CSV with required columns and two example rows."""
    columns = [
        "complaint_id", "created_at", "customer_id", "circle", "tower_id",
        "plan", "channel", "agent_id", "vendor", "billing_release",
        "complaint_text", "status", "resolved_at", "resolution_note",
    ]
    rows = [
        [
            "CMP-0001", "2026-06-01 10:00:00", "CUST-1001", "Maharashtra", "MP-T-0417",
            "Unlimited 5G", "App", "AG-200", "VEND-5", "R23.1",
            "Call drops repeatedly in my area since morning", "Open", "", "",
        ],
        [
            "CMP-0002", "2026-06-01 11:30:00", "CUST-1002", "Delhi", "MP-T-0892",
            "Prepaid 299", "Call Center", "AG-305", "VEND-3", "R23.1",
            "Wrong charge on last month bill", "Closed", "2026-06-02 09:00:00", "Adjustment done",
        ],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    writer.writerows(rows)
    return output.getvalue()


def _load_sample_data() -> pd.DataFrame | None:
    """Load the bundled sample complaints CSV if it exists."""
    if SAMPLE_DATA_PATH.exists():
        return pd.read_csv(SAMPLE_DATA_PATH, dtype=str, keep_default_na=False)
    return None


@st.cache_data(show_spinner=False)
def _load_demo_bytes() -> bytes:
    """Raw bytes of the bundled demo CSV (cached, re-read once)."""
    return DEMO_DATA_PATH.read_bytes()


@st.cache_data(show_spinner=False)
def _load_demo_df() -> pd.DataFrame:
    """Bundled demo DataFrame (cached by Streamlit)."""
    return pd.read_csv(DEMO_DATA_PATH, dtype=str, keep_default_na=False)


def _run_demo_pipeline(config_path: str) -> None:
    """Load the bundled demo data and run the pipeline on it.

    The bundled file is persisted under the uploads root using its MD5 hash so the
    cached runner (``_cached_run_pipeline``) can read it back by that same hash. The
    pipeline run itself is cached by the file hash, so it executes only once per demo
    file across reruns.
    """
    demo_df = _load_demo_df()
    content = _load_demo_bytes()
    file_hash = hashlib.md5(content).hexdigest()
    dest = ROOT / "uploads" / f"{file_hash}.csv"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)

    st.session_state.file_hash = file_hash
    st.session_state.raw_df = demo_df
    st.session_state.active_dataset_source = "demo"
    st.session_state.active_dataset_name = "Demo data"
    st.session_state.pipeline_running = True
    st.session_state.pipeline_progress = 0.0
    st.session_state.pipeline_stage = "starting"

    result = _cached_run_pipeline(file_hash, config_path)
    st.session_state.pipeline_result = result
    st.session_state.run_id = result.run_id
    st.session_state.last_analysed = datetime.now().strftime("%Y-%m-%d %H:%M")
    st.session_state.complaint_count = len(result.clean)
    st.session_state.pipeline_running = False
    st.session_state.pipeline_progress = 100.0
    st.session_state.pipeline_stage = "complete"


RISK_CHIP_COLORS = {
    "Low": "#059669",
    "Medium": "#D97706",
    "High": "#DC2626",
}


def _save_uploaded_file_like(df: pd.DataFrame, file_name: str) -> str:
    """Save a DataFrame to the uploads folder and return its MD5 hash."""
    content = df.to_csv(index=False).encode("utf-8")
    file_hash = hashlib.md5(content).hexdigest()
    dest = ROOT / "uploads" / f"{file_hash}.csv"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    return file_hash


def _data_tab(result: PipelineResult | None) -> None:
    """Data tab: upload/validate/template/run the live pipeline."""
    st.markdown("#### 📁 Data — Upload & Run Analysis")
    st.caption("Upload a complaints CSV, validate it, then run the full pipeline live.")

    cfg = None
    if result is not None:
        cfg = result.cfg

    # ── Upload / sample data ─────────────────────────────────────────────
    st.markdown("##### 1. Load data")
    upcol1, upcol2 = st.columns([2, 1])
    with upcol1:
        uploaded = st.file_uploader(
            "Complaints CSV", type=["csv"], key="data_tab_csv_uploader"
        )
    with upcol2:
        if st.button("Load sample data", key="data_tab_load_sample", use_container_width=True):
            sample_df = _load_sample_data()
            if sample_df is not None:
                st.session_state["data_tab_df"] = sample_df
                st.session_state["data_tab_file_name"] = "data/telecom/raw/complaints.csv"
                st.session_state["data_tab_validated"] = False
                st.success(f"Loaded sample data: {len(sample_df)} rows")
                st.rerun()
            else:
                st.error("Sample data not found at data/telecom/raw/complaints.csv")

    df = st.session_state.get("data_tab_df")

    # ── Validate ─────────────────────────────────────────────────────────
    if uploaded is not None:
        try:
            uploaded_df = pd.read_csv(uploaded, dtype=str, keep_default_na=False)
            st.session_state["data_tab_df"] = uploaded_df
            st.session_state["data_tab_file_name"] = uploaded.name
            st.session_state["data_tab_validated"] = False
            df = uploaded_df
        except Exception as exc:
            st.error(f"Could not read CSV: {exc}")

    if df is not None:
        is_valid = st.session_state.get("data_tab_validated", False)
        if not is_valid and cfg is not None:
            valid, errors, warnings = _validate_uploaded_csv(df, cfg)
            if errors:
                st.markdown("##### ❌ Validation errors")
                for e in errors:
                    st.error(e)
            if warnings:
                st.markdown("##### ⚠️ Warnings")
                for w in warnings:
                    st.warning(w)
            if valid:
                st.session_state["data_tab_validated"] = True
                st.success(f"✅ Valid CSV — {len(df)} rows ready to analyse.")
                st.rerun()

        # Preview
        with st.expander("Preview data", expanded=False):
            st.dataframe(df.head(10), use_container_width=True)
            st.caption(f"{len(df):,} rows × {len(df.columns)} columns")

    # ── Template download ────────────────────────────────────────────────
    st.markdown("##### 2. Download template")
    st.download_button(
        "⬇️ Download template CSV",
        data=_get_template_csv(),
        file_name="grievanceiq_template.csv",
        mime="text/csv",
        use_container_width=True,
        key="data_tab_download_template",
    )

    # ── Run analysis ─────────────────────────────────────────────────────
    st.markdown("##### 3. Run analysis")
    config_path = st.text_input(
        "Config path",
        value=str(ROOT / "config" / "telecom.yaml"),
        key="data_tab_config_path",
    )

    ready = (
        df is not None
        and st.session_state.get("data_tab_validated", False)
        and not st.session_state.get("pipeline_running", False)
    )

    if st.button(
        "🚀 Run analysis",
        key="data_tab_run_analysis",
        use_container_width=True,
        type="primary",
        disabled=not ready,
    ):
        assert df is not None
        try:
            file_hash = _save_uploaded_file_like(df, st.session_state.get("data_tab_file_name", "uploaded.csv"))
            st.session_state.file_hash = file_hash
            st.session_state.raw_df = df
            st.session_state.pipeline_running = True
            st.session_state.pipeline_progress = 0.0
            st.session_state.pipeline_stage = "starting"

            with st.status("Running pipeline...", expanded=True) as status:
                progress_text = st.empty()
                progress_bar = st.progress(0)

                def progress_cb(stage_name: str, pct: float) -> None:
                    progress_text.text(f"{stage_name} — {pct:.0f}%")
                    progress_bar.progress(pct / 100.0)

                result = run_pipeline(df, config_path=config_path, progress_cb=progress_cb)
                status.update(label="✅ Analysis complete!", state="complete")

            st.session_state.pipeline_result = result
            st.session_state.run_id = result.run_id
            st.session_state.last_analysed = datetime.now().strftime("%Y-%m-%d %H:%M")
            st.session_state.complaint_count = len(result.clean)
            st.session_state.pipeline_running = False
            st.session_state.pipeline_progress = 100.0
            st.session_state.pipeline_stage = "complete"
            st.session_state["data_tab_validated"] = False
            st.success(f"Pipeline complete — {len(result.clean)} complaints, {len(result.actions)} actions")
            st.rerun()
        except PipelineError as exc:
            st.session_state.pipeline_running = False
            st.error(f"{exc}")
            logger.error("Pipeline error: %s", exc, exc_info=True)
        except Exception as exc:
            st.session_state.pipeline_running = False
            st.error(f"Pipeline failed: {exc}")
            logger.error("Unexpected pipeline error: %s", exc, exc_info=True)

    if not ready:
        if df is None:
            st.info("Upload a CSV or load sample data to begin.")
        elif not st.session_state.get("data_tab_validated", False):
            st.info("Fix the validation errors above, then run the analysis.")


# ---------------------------------------------------------------------------
# Check a complaint panel (Overview tab)
# ---------------------------------------------------------------------------
def _check_complaint_panel(result: PipelineResult) -> None:
    """Small form to score a single new complaint using saved pipeline models."""
    st.markdown("#### 🔍 Check a complaint")
    st.caption("Enter a new complaint to see its likely root cause, repeat risk, and recommended action.")

    with st.form("check_complaint_form", clear_on_submit=False):
        fcol1, fcol2, fcol3 = st.columns([2, 1, 1])
        with fcol1:
            complaint_text = st.text_area(
                "Complaint text",
                placeholder="e.g. Call drops repeatedly in my area since morning",
                height=90,
                key="cc_text",
            )
        with fcol2:
            circle = st.text_input("Circle (area)", placeholder="e.g. Maharashtra", key="cc_circle")
        with fcol3:
            tower_id = st.text_input("Tower ID", placeholder="e.g. MP-T-0417", key="cc_tower")
        plan = st.text_input("Plan", placeholder="e.g. Unlimited 5G", key="cc_plan")

        submitted = st.form_submit_button("Analyse complaint", use_container_width=True, type="primary")

    if submitted:
        if not complaint_text or not complaint_text.strip():
            st.error("Please enter complaint text.")
            return

        # Compute using saved models (spinner while working)
        with st.spinner("Analysing complaint with trained models…"):
            try:
                from pipeline.run import score_complaint
                scored = score_complaint(
                    text=complaint_text,
                    circle=circle or "",
                    tower_id=tower_id or "",
                    plan=plan or "",
                    result=result,
                )
            except Exception as exc:
                st.error(f"Scoring failed: {exc}")
                return

        if "error" in scored:
            st.error(scored["error"])
            return

        # ── Results ──────────────────────────────────────────────────────
        risk = scored["repeat_risk"]
        risk_color = RISK_CHIP_COLORS.get(risk, "#6B7280")

        st.markdown(
            f"""
            <div style="background: var(--giq-card); border: 1px solid var(--giq-border);
                 border-radius: 12px; padding: 1.25rem; margin-top: 1rem;">
                <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 0.75rem;">
                    <div style="font-size: 1rem; font-weight: 700; color: var(--giq-text);">Result</div>
                    <span style="background:{risk_color}22; color:{risk_color}; border:1px solid {risk_color};
                         border-radius:6px; padding:0.2rem 0.6rem; font-size:0.7rem; font-weight:700;">
                        {risk} repeat risk
                    </span>
                </div>
                <div style="color: var(--giq-text-muted); font-size: 0.875rem; margin-bottom: 0.75rem;">
                    <div style="margin-bottom:0.25rem;"><strong>Matched root cause:</strong> {scored['root_cause']}</div>
                    <div style="margin-bottom:0.25rem;"><strong>Cluster:</strong> {scored['cluster_label']}</div>
                    <div style="margin-bottom:0.25rem;"><strong>Similarity:</strong> {scored['similarity']:.1f}%</div>
                    <div style="margin-bottom:0.25rem;"><strong>Previously closed without fix:</strong> {'Yes' if scored['closed_not_fixed'] else 'No'}</div>
                    <div><strong>Recommended action:</strong> {scored['recommended_action']}</div>
                </div>
                <div style="display: flex; gap: 0.75rem; margin-top: 0.75rem;">
                    <div style="flex: 1; background: var(--giq-surface-alt); border-radius: 8px; padding: 0.75rem; font-size: 0.85rem; color: var(--giq-text-muted);">
                        <div style="font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--giq-text-muted); margin-bottom: 0.25rem;">Repeat rate</div>
                        <div style="font-weight: 600; color: var(--giq-text);">{scored['repeat_rate']:.1%}</div>
                    </div>
                    <div style="flex: 1; background: var(--giq-surface-alt); border-radius: 8px; padding: 0.75rem; font-size: 0.85rem; color: var(--giq-text-muted);">
                        <div style="font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--giq-text-muted); margin-bottom: 0.25rem;">Closed-not-fixed rate</div>
                        <div style="font-weight: 600; color: var(--giq-text);">{scored['cnf_rate']:.1%}</div>
                    </div>
                    <div style="flex: 1; background: var(--giq-surface-alt); border-radius: 8px; padding: 0.75rem; font-size: 0.85rem; color: var(--giq-text-muted);">
                        <div style="font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--giq-text-muted); margin-bottom: 0.25rem;">Systemic score</div>
                        <div style="font-weight: 600; color: var(--giq-text);">{scored['systemic_score']:.1f}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _howto_banner() -> None:
    """First-time 'How to read this dashboard' dismissible banner."""
    if st.session_state.get("dismissed_howto", False):
        return
    st.markdown(
        """
        <div class="giq-banner giq-fade-in">
            <div style="flex: 1;">
                <strong>How to read this dashboard</strong>
                <ul>
                    <li><strong>Overview:</strong> Start here — the hero cards show the 3 actions with the biggest impact on repeat complaints.</li>
                    <li><strong>Root Causes:</strong> Each card explains what's happening, why, and what to do. Technical details stay collapsed unless you need them.</li>
                    <li><strong>Actions:</strong> Filter by priority or effort, then simulate the impact of your chosen fixes.</li>
                </ul>
            </div>
            <button class="giq-banner-close" onclick="this.parentElement.style.display='none';" title="Dismiss">&times;</button>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Dismiss guide", key="dismiss_howto", help="Hide this banner"):
        st.session_state.dismissed_howto = True
        st.rerun()


# ---------------------------------------------------------------------------
# Auto-load from outputs/latest/ on startup (so the website shows data immediately)
# ---------------------------------------------------------------------------
def _load_latest_outputs() -> PipelineResult | None:
    """Load pipeline results from ``outputs/latest/`` if available.

    This lets the website show data on first visit without requiring the user
    to upload and run a CSV manually.
    """
    latest_dir = ROOT / "outputs" / "latest"
    if not latest_dir.exists():
        return None

    try:
        import numpy as np

        clean = pd.read_csv(latest_dir / "clean.csv", dtype=str, keep_default_na=False)
        flags = pd.read_csv(latest_dir / "flags.csv", dtype=str, keep_default_na=False)
        root_causes = json.loads(
            (latest_dir / "root_causes.json").read_text(encoding="utf-8")
        )
        actions = json.loads(
            (latest_dir / "actions.json").read_text(encoding="utf-8")
        )
        patterns = json.loads(
            (latest_dir / "patterns.json").read_text(encoding="utf-8")
        )
        evaluation = json.loads(
            (latest_dir / "evaluation.json").read_text(encoding="utf-8")
        )
        cluster_summary = json.loads(
            (latest_dir / "cluster_summary.json").read_text(encoding="utf-8")
        )
        enriched = pd.read_csv(
            latest_dir / "enriched.csv", dtype=str, keep_default_na=False
        )
        embeddings = np.load(latest_dir / "embeddings.npy")
        clusters = pd.read_csv(
            latest_dir / "clusters.csv", dtype=str, keep_default_na=False
        )

        cfg = load_config(ROOT / "config" / "telecom.yaml")

        run_id = (
            (ROOT / "outputs" / "latest_run_id.txt").read_text(encoding="utf-8").strip()
        )

        return PipelineResult(
            run_id=run_id,
            config_path=str(ROOT / "config" / "telecom.yaml"),
            cfg=cfg,
            clean=clean,
            clean_report={},
            enriched=enriched,
            enrich_report={},
            embeddings=embeddings,
            clusters=clusters,
            cluster_summary=cluster_summary,
            flags=flags,
            patterns=patterns,
            root_causes=root_causes,
            actions=actions,
            alerts=[],
            evaluation=evaluation,
            models_dir=latest_dir / "models",
            run_dir=latest_dir,
            created_at="",
        )
    except Exception as exc:
        logger.warning("Could not load outputs/latest: %s", exc)
        return None


def main() -> None:
    st.set_page_config(layout="wide", page_title="GrievanceIQ", page_icon=APP_ICON)
    _ensure_session_state()
    inject_css()
    render_sidebar(Path("data"))

    # Session state for "View details" navigation from Overview hero
    if "highlight_action_id" not in st.session_state:
        st.session_state.highlight_action_id = None
    if "qa_selected" not in st.session_state:
        st.session_state.qa_selected = None
    # Show-all toggles
    if "rc_show_all" not in st.session_state:
        st.session_state.rc_show_all = False
    if "actions_show_all" not in st.session_state:
        st.session_state.actions_show_all = False
    if "overview_show_all" not in st.session_state:
        st.session_state.overview_show_all = False

    result: PipelineResult | None = st.session_state.pipeline_result
    config_path = st.session_state.get(
        "pipeline_config", str(ROOT / "config" / "telecom.yaml")
    )

    # Auto-load the demo on first visit: no uploaded file and no previous run in
    # st.session_state -> run the pipeline on the bundled demo data so the dashboard
    # is filled with zero clicks. The run is cached by the file hash (runs once).
    if result is None and st.session_state.get("active_dataset_source") is None:
        _run_demo_pipeline(config_path)
        result = st.session_state.pipeline_result

    # No data yet -> only reached when a run failed (failed or empty upload).
    if result is None:
        render_header()
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">🚀</div>
                <div class="giq-empty-title">No data loaded yet</div>
                <div class="giq-empty-desc">
                    Upload a complaints CSV in the sidebar and run the pipeline to
                    generate live insights. All stages (clean → enrich → cluster →
                    root causes → actions → evaluation) are computed on demand.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_footer("outputs/latest/")
        return

    clean = result.clean
    flags = result.flags
    root_causes = result.root_causes
    actions = result.actions
    patterns = result.patterns

    render_header(
        download_callback=lambda: render_download_report(
            clean, flags, root_causes, actions, None
        ),
        last_analysed=st.session_state.last_analysed,
        complaint_count=st.session_state.complaint_count,
    )

    # Active dataset banner (demo vs uploaded file)
    render_dataset_banner(config_path)

    # Dismissible how-to banner
    _howto_banner()

    tab_overview, tab_root_causes, tab_actions, tab_data = st.tabs(
        ["📊 Overview", "🎯 Root Causes", "🛡️ Actions", "📁 Data"]
    )

    with tab_overview:
        _overview(clean, flags, root_causes, None, actions, result)
    with tab_root_causes:
        _root_causes_page(root_causes)
    with tab_actions:
        _actions_page(actions, result, patterns)
    with tab_data:
        _data_tab(result)

    render_footer("outputs/latest/")





def _overview(clean, flags, root_causes, simulation, actions, result):
    # ── Hero: What should we fix first? ─────────────────────────────────────
    st.markdown(
        """
        <div style="background: var(--giq-card); border: 1px solid var(--giq-border);
             border-radius: 16px; padding: 1.75rem 2rem; margin-bottom: 1.5rem;
             box-shadow: 0 4px 6px rgba(0,0,0,0.04);">
            <div style="font-size: 1.1rem; font-weight: 700; color: var(--giq-text);
                 margin-bottom: 1rem; letter-spacing: -0.01em;">
                🚨 What should we fix first?
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    top_actions = sorted(
        actions or [],
        key=lambda a: float(a.get("expected_complaints_avoided_per_month", 0) or 0),
        reverse=True,
    )[:3]

    if top_actions:
        cols = st.columns(3)
        for i, a in enumerate(top_actions):
            with cols[i]:
                impact = float(a.get("expected_complaints_avoided_per_month", 0) or 0)
                effort = a.get("effort", "—")
                owner = a.get("owner", "—")
                priority = a.get("priority", "P3")
                chip_color = PRIORITY_CHIP_COLORS.get(priority, "#6B7280")
                title = str(a.get("title", "")).replace("Fix ", "", 1)
                display = format_root_cause_name(title)

                st.markdown(
                    f"""
                    <div style="background: var(--giq-card); border: 1px solid var(--giq-border);
                         border-radius: 12px; padding: 1.25rem; height: 220px;
                         display: flex; flex-direction: column;">
                        <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 0.75rem;">
                            <div style="font-size: 1rem; font-weight: 700; color: var(--giq-text); line-height: 1.3;">{display}</div>
                            <span style="background:{chip_color}22; color:{chip_color}; border:1px solid {chip_color}; border-radius:6px; padding:0.2rem 0.6rem; font-size:0.7rem; font-weight:700;">{priority}</span>
                        </div>
                        <div style="color: var(--giq-text-muted); font-size: 0.875rem; margin-bottom: 0.75rem; flex: 1;">
                            <div style="margin-bottom:0.25rem;"><strong>Complaints avoided/month:</strong> {impact:.1f}</div>
                            <div style="margin-bottom:0.25rem;"><strong>Effort:</strong> {EFFORT_LABELS.get(str(effort).lower(), str(effort).title())}</div>
                            <div><strong>Owner:</strong> {owner}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button("View details →", key=f"view_action_{a['action_id']}", use_container_width=True):
                    st.session_state.highlight_action_id = a["action_id"]
                    st.rerun()
    else:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">📭</div>
                <div class="giq-empty-title">No recommended actions</div>
                <div class="giq-empty-desc">There are no actions to display. Run the prevention pipeline to generate recommendations.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.divider()

    # ── KPIs ────────────────────────────────────────────────────────────────
    insight = generate_key_insight(root_causes or [])
    if insight:
        st.markdown(f'<div class="giq-insight">{insight}</div>', unsafe_allow_html=True)

    repeat_rate = float(flags["is_repeat"].mean()) if flags is not None else 0.0
    cnf_rate = float(flags["closed_not_fixed"].mean()) if flags is not None else 0.0
    systemic = sum(1 for rc in (root_causes or []) if rc.get("is_systemic"))
    reduction = next((float(s.get("pct_reduction", 0.0)) for s in (simulation or {}).get("scenarios", []) if s.get("name") == "all"), 0.0)
    reduction = max(0.0, min(100.0, reduction))
    cols = st.columns(5)
    cols[0].metric("Total complaints", f"{len(clean) if clean is not None else 0:,}")
    cols[1].metric("Repeat rate", f"{repeat_rate:.1%}", help=GLOSSARY["Repeat rate"])
    cols[2].metric("Closed-not-fixed rate", f"{cnf_rate:.1%}", help=GLOSSARY["Closed-not-fixed"])
    cols[3].metric("Systemic root causes", str(systemic), help=GLOSSARY["Systemic score"])
    cols[4].metric("Projected monthly reduction", f"{reduction:.1f}%")

    st.divider()

    # ── Check a complaint panel ─────────────────────────────────────────────
    if result is not None:
        _check_complaint_panel(result)

    st.divider()

    # ── Top 5 / Show all toggle for bar chart ───────────────────────────────
    chart_label = "Top 5 root causes by systemic score"
    if not st.session_state.overview_show_all and root_causes and len(root_causes) > 5:
        show_all = st.checkbox(
            f"Show all {len(root_causes)}",
            key="overview_show_all_cb",
            value=False,
        )
        st.session_state.overview_show_all = show_all
        display_count = 5
    else:
        display_count = len(root_causes or [])

    st.subheader(chart_label)
    chart_data = (root_causes or [])[:display_count]
    if chart_data:
        theme = get_theme()
        labels = [format_root_cause_name(rc["cluster_label"]) for rc in chart_data]
        scores = [float(rc["systemic_score"]) for rc in chart_data]
        fig = go.Figure(
            go.Bar(
                x=scores,
                y=labels,
                orientation="h",
                marker=dict(
                    color=scores,
                    colorscale=[[0.0, "#E2E8F0"], [0.5, "#818CF8"], [1.0, theme["primary"]]],
                    line=dict(color=theme["primary"], width=1),
                ),
                text=[f"{s:.1f}" for s in scores],
                textposition="outside",
                textfont=dict(color=theme["text"], size=12, family="sans-serif"),
                hovertemplate="<b>%{y}</b><br>Systemic score: %{x:.1f}<extra></extra>",
            )
        )
        _max_score = max(scores) if scores else 100
        layout = plotly_layout(
            theme,
            xaxis=dict(
                title="Systemic score",
                range=[0, min(100, _max_score * 1.12)],
                tickfont=dict(size=11),
            ),
            yaxis=dict(title="", autorange="reversed", tickfont=dict(size=12)),
            height=max(320, 40 * len(chart_data)),
            showlegend=False,
        )
        fig.update_layout(**layout)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">📭</div>
                <div class="giq-empty-title">No root causes available</div>
                <div class="giq-empty-desc">Run the clustering pipeline to generate root cause insights.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _format_lift(text: str) -> str:
    """Highlight lift values like 'lift=6.1x' as '6.1x' in evidence text."""
    import re

    def _repl(m):
        return f'<span class="giq-lift">{m.group(1)}x</span>'

    return re.sub(r"lift=([\d.]+)x", _repl, str(text))


def _root_causes_page(root_causes):
    if not root_causes:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">📭</div>
                <div class="giq-empty-title">No root causes available</div>
                <div class="giq-empty-desc">Run the clustering pipeline to generate root cause insights.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── Filters ─────────────────────────────────────────────────────────────
    st.markdown("#### 🔍 Search & filter root causes")

    all_types = sorted(set(rc.get("root_cause_type", "cluster") for rc in root_causes))
    all_circles = sorted(
        set(
            _parse_summary(rc.get("issue_summary", "")).get("circle", "")
            for rc in root_causes
        )
        - {""}
    )

    fcol1, fcol2, fcol3, fcol4 = st.columns([1.2, 1.2, 1, 1])
    with fcol1:
        type_filter = st.multiselect(
            "Type",
            options=all_types,
            default=[],
            format_func=lambda x: x.replace("_", " ").title(),
        )
    with fcol2:
        conf_min = st.slider(
            "Min confidence",
            min_value=0.0,
            max_value=1.0,
            value=0.0,
            step=0.05,
            help=GLOSSARY["Confidence"],
        )
    with fcol3:
        circle_filter = st.multiselect("Circle", options=all_circles, default=[])
    with fcol4:
        search_text = st.text_input("Search", placeholder="Search by tower, area…")

    if st.button("Reset filters", key="reset_rc_filters"):
        st.session_state.rc_type_filter = []
        st.session_state.rc_conf_min = 0.0
        st.session_state.rc_circle_filter = []
        st.session_state.rc_search = ""
        st.rerun()

    # Apply filters
    filtered = []
    for rc in root_causes:
        facts = _parse_summary(rc.get("issue_summary", ""))
        rct = rc.get("root_cause_type", "cluster")
        conf = float(rc.get("confidence", 0) or 0)
        circle = facts.get("circle", "")

        if type_filter and rct not in type_filter:
            continue
        if conf < conf_min:
            continue
        if circle_filter and circle not in circle_filter:
            continue
        if search_text and search_text.lower() not in str(rc.get("issue_summary", "")).lower() and search_text.lower() not in str(rc.get("cluster_label", "")).lower():
            continue
        filtered.append(rc)

    # Summary metrics row
    total = len(filtered)
    systemic = sum(1 for rc in filtered if rc.get("is_systemic"))
    avg_conf = sum(rc.get("confidence", 0) for rc in filtered) / total if total else 0
    col1, col2, col3 = st.columns(3)
    col1.metric("Total clusters", f"{total}")
    col2.metric("Systemic", f"{systemic}", f"{systemic/total*100:.0f}% of total" if total else "0%")
    col3.metric("Avg confidence", f"{avg_conf:.0%}", help=GLOSSARY["Confidence"])

    st.divider()
    st.subheader("Root Cause Details")

    if not filtered:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">🔍</div>
                <div class="giq-empty-title">No root causes match your filters</div>
                <div class="giq-empty-desc">Try resetting or broadening your filters to see results.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── Top 5 / Show all toggle for root cause cards ────────────────────────
    display_rc = filtered
    if not st.session_state.rc_show_all and len(filtered) > 5:
        show_all = st.checkbox(
            f"Show all {len(filtered)}",
            key="rc_show_all_cb",
            value=False,
        )
        st.session_state.rc_show_all = show_all
        display_rc = filtered[:5]
    elif st.session_state.rc_show_all:
        display_rc = filtered

    theme = get_theme()
    # Display each cause as a card in a 2-column grid
    for i in range(0, len(display_rc), 2):
        pair = display_rc[i : i + 2]
        cols = st.columns(2)
        for col, rc in zip(cols, pair):
            with col:
                story = _root_cause_story(rc)
                rct = rc.get("root_cause_type", "cluster")
                badge_css = f"badge-{rct}"
                confidence = float(rc.get("confidence", 0) or 0)
                display_name = format_root_cause_name(rc["cluster_label"])
                facts = _parse_summary(rc.get("issue_summary", ""))

                st.markdown(
                    f"""
                    <div class="giq-card" style="height: 460px; display: flex; flex-direction: column;">
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 0.75rem;">
                            <div style="font-size: 1.1rem; font-weight: 700; color: var(--giq-text); line-height: 1.3;">{display_name}</div>
                            <span class="giq-badge {badge_css}">
                                {rct.replace('_', ' ').title()}
                            </span>
                        </div>
                        <div style="color: var(--giq-text); font-size: 0.95rem; margin-bottom: 0.75rem; line-height: 1.5; flex: 1;">
                            <strong style="color: var(--giq-primary);">What's happening:</strong> {story['happening']}
                        </div>
                        <div style="color: var(--giq-text-muted); font-size: 0.875rem; margin-bottom: 0.75rem; line-height: 1.5; flex: 1;">
                            <strong style="color: var(--giq-primary);">Why we think so:</strong> {story['why']}
                        </div>
                        <div style="color: var(--giq-text); font-size: 0.95rem; margin-bottom: 0.75rem; line-height: 1.5; flex: 1;">
                            <strong style="color: var(--giq-primary);">What to do:</strong> {story['doing']}
                        </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Technical details expander (collapsed by default)
                with st.expander("Technical details", expanded=False):
                    st.markdown(
                        f"""
                        <div style="color: var(--giq-text-muted); font-size: 0.8rem; line-height: 1.5;">
                            <div><strong>Systemic score:</strong> {float(rc.get('systemic_score', 0) or 0):.1f}</div>
                            <div><strong>Confidence:</strong> {confidence:.0%}</div>
                            <div><strong>Raw ID:</strong> {rc.get('cluster_label', '—')}</div>
                            <div><strong>Closed-not-fixed rate:</strong> {facts.get('closed_not_fixed_rate', 0):.1f}%</div>
                            <div><strong>Repeat rate:</strong> {facts.get('repeat_rate', 0):.1f}%</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    st.markdown("<br/>", unsafe_allow_html=True)
                    st.markdown(
                        "<strong>Raw evidence:</strong>",
                        unsafe_allow_html=True,
                    )
                    for item in rc.get("evidence", []):
                        st.markdown(
                            f'<div style="font-size: 0.8rem; color: var(--giq-text-muted); margin-bottom: 0.25rem;">• {_format_lift(item)}</div>',
                            unsafe_allow_html=True,
                        )

                st.markdown("</div>", unsafe_allow_html=True)

    st.divider()
    st.caption(f"{total} root cause(s) displayed · {systemic} flagged as systemic")


def _actions_page(actions, result, patterns):
    if not actions:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">📭</div>
                <div class="giq-empty-title">No actions available</div>
                <div class="giq-empty-desc">Run the prevention pipeline to generate recommended actions.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # ── Filters ─────────────────────────────────────────────────────────────
    st.markdown("#### 🔍 Search & filter actions")
    fcol1, fcol2, fcol3, fcol4 = st.columns([1, 1, 1, 1])
    with fcol1:
        priority_filter = st.multiselect(
            "Priority",
            options=["P1", "P2", "P3"],
            default=[],
        )
    with fcol2:
        effort_filter = st.multiselect(
            "Effort",
            options=["low", "medium", "high"],
            default=[],
            format_func=lambda x: EFFORT_LABELS.get(x, x.title()),
        )
    with fcol3:
        st.write("")
        st.write("")
        if st.button("Reset filters", key="reset_action_filters"):
            st.session_state.action_priority_filter = []
            st.session_state.action_effort_filter = []
            st.rerun()
    with fcol4:
        action_search = st.text_input("Search", placeholder="Search by owner, ID…")

    # Apply filters
    filtered_actions = []
    for a in actions:
        priority = a.get("priority", "P3")
        effort = a.get("effort", "—")
        if priority_filter and priority not in priority_filter:
            continue
        if effort_filter and effort not in effort_filter:
            continue
        if action_search and action_search.lower() not in str(a.get("action_id", "")).lower() and action_search.lower() not in str(a.get("owner", "")).lower() and action_search.lower() not in str(a.get("title", "")).lower():
            continue
        filtered_actions.append(a)

    # ── Summary metrics row ─────────────────────────────────────────────────
    total = len(filtered_actions)
    p1 = sum(1 for a in filtered_actions if a.get("priority") == "P1")
    p2 = sum(1 for a in filtered_actions if a.get("priority") == "P2")
    p3 = sum(1 for a in filtered_actions if a.get("priority") == "P3")
    total_avoided = sum(float(a.get("expected_complaints_avoided_per_month", 0) or 0) for a in filtered_actions)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total actions", f"{total}")
    col2.metric("P1 - Critical", f"{p1}", "Immediate action")
    col3.metric("P2 - High", f"{p2}", "Next sprint")
    col4.metric("Avoided / month", f"{total_avoided:.1f}", "Complaints")

    st.divider()

    # ── Top 5 / Show all toggle for action expanders ────────────────────────
    display_actions = filtered_actions
    if not st.session_state.actions_show_all and len(filtered_actions) > 5:
        show_all = st.checkbox(
            f"Show all {len(filtered_actions)}",
            key="actions_show_all_cb",
            value=False,
        )
        st.session_state.actions_show_all = show_all
        display_actions = filtered_actions[:5]
    elif st.session_state.actions_show_all:
        display_actions = filtered_actions

    st.subheader("Recommended Actions")

    # Auto-expand the action highlighted from Overview hero
    highlight_id = st.session_state.get("highlight_action_id")

    for a in display_actions:
        impact = float(a.get("expected_complaints_avoided_per_month", 0) or 0)
        reduction = float(a.get("expected_reduction_pct", 0) or 0)
        effort = a.get("effort", "—")
        owner = a.get("owner", "—")
        priority = a.get("priority", "P3")

        _raw_title = str(a.get("title", ""))
        _display_name = format_root_cause_name(_raw_title.replace("Fix ", "", 1))
        _chip_color = PRIORITY_CHIP_COLORS.get(priority, "#6B7280")

        is_highlighted = highlight_id == a["action_id"]
        expander_label = f"🔍 Fix {_display_name}" if is_highlighted else f"Fix {_display_name}"

        with st.expander(expander_label, expanded=is_highlighted):
            # Priority chip + action ID
            st.markdown(
                f'<span class="giq-badge" style="background:{_chip_color}22; color:{_chip_color}; border-color:{_chip_color};">{priority}</span> '
                f'<span style="color:var(--giq-text-muted); font-size:0.875rem; font-weight:500;">{a["action_id"]}</span>',
                unsafe_allow_html=True,
            )
            # Tags row: Impact, Effort, Owner
            tag_cols = st.columns([1, 1, 1, 2])
            with tag_cols[0]:
                st.markdown(
                    f'<span class="giq-tag tag-impact">Impact: {impact:.1f}/mo · {reduction:.0f}% reduction</span>',
                    unsafe_allow_html=True,
                )
            with tag_cols[1]:
                st.markdown(
                    f'<span class="giq-tag tag-effort">Effort: {EFFORT_LABELS.get(str(effort).lower(), str(effort).title())}</span>',
                    unsafe_allow_html=True,
                )
            with tag_cols[2]:
                st.markdown(
                    f'<span class="giq-tag tag-owner">Owner: {owner}</span>',
                    unsafe_allow_html=True,
                )
            with tag_cols[3]:
                st.markdown(
                    f'<span class="giq-tag tag-owner">Priority: {priority}</span>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                f'<div style="color:var(--giq-text-muted); font-size: 0.875rem; margin: 1rem 0 0.5rem 0;">{a.get("description", "—")}</div>',
                unsafe_allow_html=True,
            )

            pm = a.get("proactive_message", {})
            if pm:
                st.caption("Proactive message")
                mc1, mc2 = st.columns(2)
                with mc1:
                    st.markdown(f"**English:** {pm.get('en', '—')}")
                with mc2:
                    st.markdown(f"**Hinglish:** {pm.get('hinglish', '—')}")

    # Clear highlight after rendering so it only expands once
    if highlight_id:
        st.session_state.highlight_action_id = None

    st.divider()
    _what_if(filtered_actions, result)


def _what_if(actions, result):
    st.subheader("What-if: baseline vs with actions")
    st.caption(
        "See how fixing selected actions would reduce complaints over the next 6 months."
    )
    titles = [a["title"] for a in actions]

    # Quick action buttons
    top3 = sorted(
        actions,
        key=lambda a: float(a.get("expected_complaints_avoided_per_month", 0) or 0),
        reverse=True,
    )[:3]
    top3_titles = [a["title"] for a in top3]
    p1_titles = [a["title"] for a in actions if a.get("priority") == "P1"]

    qcol1, qcol2, qcol3 = st.columns(3)
    with qcol1:
        if st.button(
            "Top 3", key="qa_top3", use_container_width=True,
            help="Select the 3 actions with highest impact",
        ):
            st.session_state.qa_selected = top3_titles
            st.rerun()
    with qcol2:
        if st.button(
            "All P1", key="qa_p1", use_container_width=True,
            help="Select all critical-priority actions",
        ):
            st.session_state.qa_selected = p1_titles if p1_titles else top3_titles
            st.rerun()
    with qcol3:
        if st.button(
            "Clear", key="qa_clear", use_container_width=True,
            help="Clear all selections",
        ):
            st.session_state.qa_selected = []
            st.rerun()

    default_titles = st.session_state.get("qa_selected", top3_titles)
    picked = st.multiselect(
        "Select actions to simulate", titles, default=default_titles
    )

    selected_actions = [a for a in actions if a["title"] in set(picked)]
    selected_ids = [a["action_id"] for a in selected_actions]

    # Live simulation for ANY subset -- no pre-computed scenario lookup.
    sim_out = simulate(selected_ids, result, horizon=6)
    months = sim_out.get("months", [])
    months_n = [int(m["month"]) + 1 for m in months]
    baseline = [float(m["baseline"]) for m in months]
    improved = [float(m["with_actions"]) for m in months]

    def _plotly_chart(months_n, baseline, improved):
        _ymax = max(baseline) * 1.1 if baseline else 100
        if improved:
            _ymax = max(_ymax, max(improved) * 1.1)

        theme = get_theme()
        tmpl = plotly_template(theme_name())

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=months_n,
                y=baseline,
                mode="lines+markers",
                name="Baseline",
                line=dict(color=theme["text_muted"], width=2, dash="dash"),
                marker=dict(size=6),
            )
        )
        if selected_actions:
            fig.add_trace(
                go.Scatter(
                    x=months_n,
                    y=improved,
                    mode="lines+markers",
                    name="With selected actions",
                    line=dict(color=theme["primary"], width=3),
                    marker=dict(size=6),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=months_n + months_n[::-1],
                    y=baseline + improved[::-1],
                    fill="toself",
                    fillcolor=f"{theme['primary']}22",
                    line=dict(color="rgba(0,0,0,0)"),
                    hoverinfo="skip",
                    showlegend=False,
                    name="Impact",
                )
            )
        layout = plotly_layout(
            theme,
            template=tmpl,
            xaxis=dict(
                title="Month", tickmode="linear", tick0=1, dtick=1,
                tickfont=dict(size=11),
            ),
            yaxis=dict(
                title="Projected complaints",
                rangemode="tozero",
                range=[0, _ymax],
                tickfont=dict(size=11),
            ),
            height=320,
            legend=dict(
                orientation="h", yanchor="bottom", y=1.02,
                xanchor="right", x=1,
            ),
        )
        fig.update_layout(**layout)
        st.plotly_chart(fig, use_container_width=True)

        if selected_actions:
            avoided = sum(max(0, b - i) for b, i in zip(baseline, improved))
            st.metric(
                "Complaints avoided per month", f"{avoided:.1f}", "Projected"
            )
            st.caption(
                f"Scenario: {sim_out['pct_reduction']:.1f}% reduction · "
                f"{sim_out['total_avoided']:.1f} complaints avoided over horizon · "
                f"{len(selected_actions)} action(s)"
            )

    if not months_n:
        st.markdown(
            """
            <div class="giq-empty-state">
                <div class="giq-empty-icon">📊</div>
                <div class="giq-empty-title">No projection data</div>
                <div class="giq-empty-desc">Unable to build a baseline for these actions.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    _plotly_chart(months_n, baseline, improved)

if __name__ == "__main__":
    main()