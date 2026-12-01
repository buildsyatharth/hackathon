"""Evaluation view for GrievanceIQ dashboard."""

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
    st.header(f"✅ {cfg.display_name} - Evaluation")

    evaluation = data.get_evaluation()
    root_causes = data.get_root_causes()
    patterns = data.get_patterns()

    if not evaluation:
        render_empty_state("✅", "No Evaluation Data", "Run the evaluation step.")
        return

    # Key metrics
    st.subheader("📊 Overall Performance")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        recall = evaluation.get("recall", 0)
        render_card("Recall", f"{recall*100:.0f}%", f"{evaluation.get('planted_found', 0)}/{evaluation.get('planted_total', 0)} planted patterns found")
    
    with col2:
        rh_flagged = evaluation.get("red_herring_flagged", 0)
        rh_total = evaluation.get("red_herring_total", 0)
        precision = rh_flagged / rh_total if rh_total else 0
        render_card("Red Herring Precision", f"{precision*100:.0f}%", f"{rh_flagged}/{rh_total} correctly ignored")
    
    with col3:
        type_acc = evaluation.get("type_accuracy", 0)
        render_card("Type Accuracy", f"{type_acc*100:.0f}%", "Root cause type match")
    
    with col4:
        clusters = evaluation.get("clusters_analyzed", 0)
        render_card("Clusters Analyzed", f"{clusters}", "Total evaluated")

    st.divider()

    # Recall breakdown by pattern
    st.subheader("🎯 Recall by Planted Pattern")
    pattern_details = evaluation.get("pattern_details", [])
    if pattern_details:
        detail_df = pd.DataFrame(pattern_details)
        fig = px.bar(
            detail_df,
            x="pattern_name",
            y="detected",
            color="detected",
            color_discrete_map={True: "#059669", False: "#dc2626"},
            text="detected",
        )
        fig.update_layout(height=350, xaxis_title="Planted Pattern", yaxis_title="Detected", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        
        # Detail table
        st.dataframe(
            detail_df[["pattern_name", "pattern_type", "cluster_id", "detected", "type_match"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        render_alert("No pattern-level detail available.", "info")

    st.divider()

    # Red herring analysis
    st.subheader("🎭 Red Herring Analysis")
    rh_details = evaluation.get("red_herring_details", [])
    if rh_details:
        rh_df = pd.DataFrame(rh_details)
        col1, col2 = st.columns(2)
        with col1:
            fig = px.pie(
                rh_df,
                names="flagged",
                title="Red Herring Flagging",
                color="flagged",
                color_discrete_map={True: "#dc2626", False: "#059669"},
            )
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            st.dataframe(
                rh_df[["pattern_name", "cluster_id", "flagged"]],
                use_container_width=True,
                hide_index=True,
            )
    else:
        render_alert("No red herring detail available.", "info")

    st.divider()

    # Type accuracy breakdown
    st.subheader("🔍 Root Cause Type Accuracy")
    if root_causes:
        type_data = []
        for rc in root_causes:
            type_data.append({
                "cluster": f"C{rc['cluster_id']}",
                "predicted_type": rc.get("root_cause_type", "unknown"),
                "is_systemic": rc.get("is_systemic", False),
                "score": rc.get("systemic_score", 0),
            })
        
        type_df = pd.DataFrame(type_data)
        
        # Systemic vs non-systemic type distribution
        fig = px.histogram(
            type_df,
            x="predicted_type",
            color="is_systemic",
            barmode="group",
            color_discrete_map={True: "#dc2626", False: "#059669"},
        )
        fig.update_layout(height=350, xaxis_title="Predicted Root Cause Type", yaxis_title="Count")
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(type_df, use_container_width=True, hide_index=True)

    st.divider()

    # Confusion matrix style view
    st.subheader("📋 Evaluation Summary Table")
    summary_data = {
        "Metric": [
            "Total Planted Patterns",
            "Patterns Found (Recall)",
            "Patterns Missed",
            "Red Herrings Total",
            "Red Herrings Correctly Ignored",
            "Red Herrings False Positives",
            "Root Cause Type Accuracy",
            "Clusters Analyzed",
        ],
        "Value": [
            evaluation.get("planted_total", 0),
            evaluation.get("planted_found", 0),
            evaluation.get("planted_total", 0) - evaluation.get("planted_found", 0),
            evaluation.get("red_herring_total", 0),
            evaluation.get("red_herring_flagged", 0),
            evaluation.get("red_herring_total", 0) - evaluation.get("red_herring_flagged", 0),
            f"{evaluation.get('type_accuracy', 0)*100:.0f}%",
            evaluation.get("clusters_analyzed", 0),
        ],
    }
    st.dataframe(pd.DataFrame(summary_data), use_container_width=True, hide_index=True)

    # Threshold sensitivity
    st.divider()
    st.subheader("⚙️ Threshold Sensitivity")
    st.markdown("Recall at different systemic score thresholds:")
    
    if root_causes:
        thresholds = [30, 40, 50, 60, 70]
        sensitivity_data = []
        for thresh in thresholds:
            systemic_at_thresh = sum(1 for rc in root_causes if rc.get("systemic_score", 0) >= thresh)
            sensitivity_data.append({"Threshold": thresh, "Systemic Clusters": systemic_at_thresh})
        
        sens_df = pd.DataFrame(sensitivity_data)
        fig = px.line(
            sens_df,
            x="Threshold",
            y="Systemic Clusters",
            markers=True,
        )
        fig.add_vline(x=50, line_dash="dash", line_color="red", annotation_text="Default (50)")
        fig.update_layout(height=300)
        st.plotly_chart(fig, use_container_width=True)
