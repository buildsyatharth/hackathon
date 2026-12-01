import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Hotspots View
hotspots_content = '''"""Hotspots view for GrievanceIQ dashboard."""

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
    st.header(f"🔥 {cfg.display_name} - Hotspots")

    patterns = data.get_patterns()
    enriched_df = data.get_enriched()
    root_causes = data.get_root_causes()

    if not patterns:
        render_empty_state("🔥", "No Hotspot Data", "Run the pattern detection step.")
        return

    # Summary metrics
    total_patterns = len(patterns)
    systemic_patterns = sum(1 for p in patterns if p.get("is_systemic", False))
    growing = sum(1 for p in patterns if p.get("trend") == "growing")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_card("Total Hotspots", f"{total_patterns}", "Detected patterns")
    with col2:
        render_card("Systemic", f"{systemic_patterns}", f"{systemic_patterns/total_patterns*100:.0f}%" if total_patterns else "0%")
    with col3:
        render_card("Growing", f"{growing}", "Trend: increasing")
    with col4:
        if enriched_df is not None:
            affected = enriched_df[enriched_df["cluster_id"].isin([p["cluster_id"] for p in patterns])]
            render_card("Complaints Affected", f"{len(affected):,}", f"{len(affected)/len(enriched_df)*100:.1f}% of total")

    st.divider()

    # Filters
    col1, col2 = st.columns(2)
    with col1:
        dimensions = sorted(set(p["dimension"] for p in patterns))
        selected_dim = st.selectbox("Dimension", ["All"] + dimensions)
    with col2:
        trend_filter = st.selectbox("Trend", ["All", "growing", "stable", "declining"])

    filtered = patterns
    if selected_dim != "All":
        filtered = [p for p in filtered if p["dimension"] == selected_dim]
    if trend_filter != "All":
        filtered = [p for p in filtered if p.get("trend") == trend_filter]

    # Hotspot cards
    st.subheader("📍 Hotspot Details")
    for p in filtered[:20]:
        with st.expander(f"{p['dimension']}: {p['value']} ({p['count']} complaints, {p.get('trend', '?').title()})"):
            cols = st.columns([2, 1])
            with cols[0]:
                st.markdown(f"**Cluster:** {p.get('cluster_label', f'Cluster {p[\"cluster_id\"]}')}")
                st.markdown(f"**Category:** {p.get('category', '—')}")
                st.markdown(f"**Count:** {p['count']} complaints")
                st.markdown(f"**Trend:** {p.get('trend', '—').title()}")
                st.markdown(f"**Weekly Avg:** {p.get('weekly_avg', 0):.1f}")
                st.markdown(f"**Growth Rate:** {p.get('growth_rate', 0)*100:.1f}%")
                if p.get("related_root_cause"):
                    st.markdown(f"**Related Root Cause:** {p['related_root_cause']}")
            with cols[1]:
                render_badge(f"Score: {p.get('hotspot_score', 0):.0f}", "cluster")
                render_badge(p.get("trend", "?").title(), "p2" if p.get("trend") == "growing" else "p3")
                if p.get("is_systemic"):
                    render_badge("Systemic", "systemic")
                    render_alert("⚠️ Systemic Hotspot", "danger")

    # Chart: Hotspot heatmap
    if patterns:
        st.divider()
        st.subheader("📈 Hotspot Trends by Dimension")
        dim_trends = {}
        for p in patterns:
            dim = p["dimension"]
            if dim not in dim_trends:
                dim_trends[dim] = {"growing": 0, "stable": 0, "declining": 0, "total": 0}
            dim_trends[dim]["total"] += 1
            trend = p.get("trend", "stable")
            if trend in dim_trends[dim]:
                dim_trends[dim][trend] += 1
        
        trend_df = pd.DataFrame([
            {"Dimension": dim, "Trend": trend, "Count": counts[trend]}
            for dim, counts in dim_trends.items()
            for trend in ["growing", "stable", "declining"]
        ])
        
        fig = px.bar(
            trend_df,
            x="Dimension",
            y="Count",
            color="Trend",
            color_discrete_map={"growing": "#dc2626", "stable": "#d97706", "declining": "#059669"},
            barmode="stack",
        )
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)
'''

with open(os.path.join(views_dir, 'hotspots.py'), 'w', encoding='utf-8') as f:
    f.write(hotspots_content)
print('hotspots.py done')