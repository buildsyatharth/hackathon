"""Overview view for GrievanceIQ dashboard."""

from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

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
    """Render the overview dashboard."""
    st.header(f"📊 {cfg.display_name} - Overview")

    # Load data
    clean_df = data.get_clean()
    enriched_df = data.get_enriched()
    patterns = data.get_patterns()
    root_causes = data.get_root_causes()
    evaluation = data.get_evaluation()
    actions = data.get_actions()
    alerts = data.get_alerts()

    if clean_df is None:
        render_empty_state("📭", "No Data Available", "Run the pipeline to generate data.")
        return

    # Key metrics row
    col1, col2, col3, col4 = st.columns(4)

    total_complaints = len(clean_df)
    with col1:
        render_card("Total Complaints", f"{total_complaints:,}", "All time")

    if enriched_df is not None:
        open_count = len(enriched_df[enriched_df["status_group"] == "open"])
        with col2:
            render_card("Open", f"{open_count:,}", f"{open_count/total_complaints*100:.1f}%")

        systemic_count = sum(1 for rc in (root_causes or []) if rc.get("is_systemic", False))
        with col3:
            render_card("Systemic Clusters", f"{systemic_count}", "Root causes flagged")

        if actions:
            p1_count = sum(1 for a in actions if a.get("priority") == "P1")
            with col4:
                render_card("P1 Actions", f"{p1_count}", "High priority fixes")
        else:
            with col4:
                render_card("Actions", "—", "Run prevention step")

    st.divider()
# Charts row
    col_left, col_right = st.columns([2, 1])

    with col_left:
        st.subheader("📈 Weekly Complaint Volume")
        if enriched_df is not None and "week_start" in enriched_df.columns:
            weekly = enriched_df.groupby("week_start").size().reset_index(name="count")
            weekly["week_start"] = pd.to_datetime(weekly["week_start"])

            fig = px.line(
                weekly,
                x="week_start",
                y="count",
                markers=True,
                color_discrete_sequence=get_chart_colors(1),
            )
            fig.update_layout(
                xaxis_title="Week",
                yaxis_title="Complaints",
                hovermode="x unified",
                height=350,
                margin=dict(l=10, r=10, t=30, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            render_empty_state("📊", "No Time Series Data", "Run clustering step to generate weekly trends.")

    with col_right:
        st.subheader("🏷️ Category Distribution")
        if enriched_df is not None and "category" in enriched_df.columns:
            cat_counts = enriched_df["category"].value_counts().reset_index()
            cat_counts.columns = ["category", "count"]

            fig = px.pie(
                cat_counts,
                values="count",
                names="category",
                hole=0.4,
                color_discrete_sequence=get_chart_colors(len(cat_counts)),
            )
            fig.update_layout(
                height=350,
                margin=dict(l=10, r=10, t=30, b=10),
                showlegend=True,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            render_empty_state("🏷️", "No Category Data", "Run enrichment step.")

    st.divider()
# Systemic clusters summary
    st.subheader("🎯 Top Systemic Issues")
    if root_causes:
        systemic_rcs = [rc for rc in root_causes if rc.get("is_systemic", False)][:5]
        if systemic_rcs:
            for rc in systemic_rcs:
                with st.container():
                    cols = st.columns([3, 1, 1, 1, 1])
                    with cols[0]:
                        st.markdown(f"**{rc[\"cluster_label\"]}**  \nCluster {rc[\"cluster_id\"]} • {rc[\"category\"]}")
                    with cols[1]:
                        render_badge(f"Score: {rc[\"systemic_score\"]:.0f}", "systemic")
                    with cols[2]:
                        render_badge(rc["root_cause_type"].replace("_", " ").title(), "cluster")
                    with cols[3]:
                        render_badge(f"CNF: {rc.get(\"closed_not_fixed_rate\", 0)*100:.0f}%", "p2")
                    with cols[4]:
                        render_badge(f"Repeat: {rc.get(\"repeat_rate\", 0)*100:.0f}%", "p3")
        else:
            render_alert("No systemic clusters found (score ≥ 50).", "info")
    else:
        render_empty_state("🎯", "No Root Causes", "Run root cause analysis step.")

    st.divider()
# Evaluation summary
    if evaluation:
        st.subheader("✅ Pattern Detection Evaluation")
        cols = st.columns(4)
        with cols[0]:
            recall = evaluation.get("recall", 0)
            render_card("Recall", f"{recall*100:.0f}%", f"{evaluation.get(\"planted_found\", 0)}/{evaluation.get(\"planted_total\", 0)} planted")
        with cols[1]:
            rh_flagged = evaluation.get("red_herring_flagged", 0)
            rh_total = evaluation.get("red_herring_total", 0)
            render_card("Red Herrings Flagged", f"{rh_flagged}/{rh_total}", "Correctly ignored")
        with cols[2]:
            type_acc = evaluation.get("type_accuracy", 0)
            render_card("Type Accuracy", f"{type_acc*100:.0f}%", "Root cause type match")
        with cols[3]:
            render_card("Clusters Analyzed", f"{len(root_causes) if root_causes else 0}", "Total clusters")

    # Alerts summary
    if alerts:
        firing = [a for a in alerts if a.get("status") == "firing"]
        if firing:
            st.subheader("🚨 Active Alerts")
            for alert in firing[:3]:
                render_alert(
                    f"**{alert[\"action_id\"]}**: {alert[\"current\"]:.0f} weekly complaints "
                    f"(threshold: {alert[\"threshold\"]:.0f})",
                    "warning"
                )


if __name__ == "__main__":
    # For testing
    pass
