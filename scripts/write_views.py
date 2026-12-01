import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'
os.makedirs(views_dir, exist_ok=True)

# Root Causes View
root_causes_content = '''"""Root Causes view for GrievanceIQ dashboard."""

from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.express as px

from app.theme import (
    get_chart_colors,
    render_card,
    render_badge,
    render_alert,
    render_empty_state,
)
from app.data_access import DataAccess
from giq.config_loader import Config


def render(cfg: Config, data: DataAccess) -> None:
    st.header(f"🎯 {cfg.display_name} - Root Causes")

    root_causes = data.get_root_causes()
    patterns = data.get_patterns()
    enriched_df = data.get_enriched()
    clean_df = data.get_clean()

    if not root_causes:
        render_empty_state("🎯", "No Root Cause Data", "Run the root cause analysis step.")
        return

    # Filter controls
    col1, col2, col3 = st.columns(3)
    with col1:
        categories = sorted(set(rc["category"] for rc in root_causes))
        selected_cat = st.selectbox("Category", ["All"] + categories)
    with col2:
        types = sorted(set(rc["root_cause_type"] for rc in root_causes))
        selected_type = st.selectbox("Root Cause Type", ["All"] + types)
    with col3:
        show_systemic = st.checkbox("Systemic Only", value=False)

    filtered = root_causes
    if selected_cat != "All":
        filtered = [rc for rc in filtered if rc["category"] == selected_cat]
    if selected_type != "All":
        filtered = [rc for rc in filtered if rc["root_cause_type"] == selected_type]
    if show_systemic:
        filtered = [rc for rc in filtered if rc.get("is_systemic", False)]

    # Summary metrics
    total = len(root_causes)
    systemic = sum(1 for rc in root_causes if rc.get("is_systemic", False))
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_card("Total Clusters", f"{total}", "Analyzed")
    with col2:
        render_card("Systemic", f"{systemic}", f"{systemic/total*100:.0f}%" if total else "0%")
    with col3:
        avg_score = sum(rc["systemic_score"] for rc in root_causes) / total if total else 0
        render_card("Avg Score", f"{avg_score:.0f}", "Systemic score")
    with col4:
        high_cnf = sum(1 for rc in root_causes if rc.get("closed_not_fixed_rate", 0) > 0.3)
        render_card("High CNF", f"{high_cnf}", "Closed-not-fixed >30%")

    st.divider()

    # Root cause cards
    st.subheader("🔍 Root Cause Details")
    for rc in filtered:
        with st.expander(f"Cluster {rc['cluster_id']}: {rc['cluster_label']} (Score: {rc['systemic_score']:.0f})"):
            cols = st.columns([2, 1])
            with cols[0]:
                st.markdown(f"**Category:** {rc['category']}")
                st.markdown(f"**Root Cause Type:** {rc['root_cause_type'].replace('_', ' ').title()}")
                st.markdown(f"**Evidence:** {rc.get('evidence', '—')}")
                st.markdown(f"**Closed-Not-Fixed Rate:** {rc.get('closed_not_fixed_rate', 0)*100:.1f}%")
                st.markdown(f"**Repeat Rate:** {rc.get('repeat_rate', 0)*100:.1f}%")
                st.markdown(f"**Escalation Rate:** {rc.get('escalation_rate', 0)*100:.1f}%")
            with cols[1]:
                render_badge(f"Score: {rc['systemic_score']:.0f}", "systemic" if rc.get("is_systemic") else "cluster")
                render_badge(rc["root_cause_type"].replace("_", " ").title(), "cluster")
                if rc.get("is_systemic"):
                    render_alert("⚠️ Systemic Issue - Requires Process Fix", "danger")

    # Chart: Score distribution
    if root_causes:
        st.divider()
        st.subheader("📊 Systemic Score Distribution")
        scores_df = pd.DataFrame([{"cluster": f"C{rc['cluster_id']}", "score": rc["systemic_score"], "systemic": rc.get("is_systemic", False), "type": rc["root_cause_type"]} for rc in root_causes])
        fig = px.bar(
            scores_df.sort_values("score", ascending=False),
            x="cluster",
            y="score",
            color="systemic",
            color_discrete_map={True: get_chart_colors(1)[0], False: get_chart_colors(2)[1]},
            hover_data=["type"],
        )
        fig.add_hline(y=50, line_dash="dash", line_color="red", annotation_text="Systemic Threshold")
        fig.update_layout(height=400, xaxis_title="Cluster", yaxis_title="Systemic Score")
        st.plotly_chart(fig, use_container_width=True)
'''

with open(os.path.join(views_dir, 'root_causes.py'), 'w', encoding='utf-8') as f:
    f.write(root_causes_content)
print('root_causes.py done')