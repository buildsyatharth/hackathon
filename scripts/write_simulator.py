import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Simulator View - Part 1
simulator_content = '''"""Simulator view for GrievanceIQ dashboard."""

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
    st.header(f"📈 {cfg.display_name} - Impact Simulator")

    simulation = data.get_simulation()
    actions = data.get_actions()
    root_causes = data.get_root_causes()
    enriched_df = data.get_enriched()

    if not simulation:
        render_empty_state("📈", "No Simulation Data", "Run the simulation step.")
        return

    # Scenario selector
    scenarios = list(simulation.get("scenarios", {}).keys())
    if not scenarios:
        render_alert("No scenarios available.", "info")
        return
    
    selected_scenario = st.selectbox("Select Scenario", scenarios)
    scenario = simulation["scenarios"][selected_scenario]

    # Baseline metrics
    baseline = scenario.get("baseline", {})
    projected = scenario.get("projected", {})
    
    st.subheader("📊 Scenario Summary")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_card("Baseline Weekly", f"{baseline.get('weekly_complaints', 0):.0f}", "Current volume")
    with col2:
        render_card("Projected Weekly", f"{projected.get('weekly_complaints', 0):.0f}", "After actions")
    with col3:
        reduction = baseline.get('weekly_complaints', 0) - projected.get('weekly_complaints', 0)
        pct = (reduction / baseline.get('weekly_complaints', 1)) * 100 if baseline.get('weekly_complaints', 0) else 0
        render_card("Reduction", f"{reduction:.0f}", f"{pct:.1f}% decrease")
    with col4:
        render_card("Time to Impact", f"{projected.get('weeks_to_impact', 0):.0f} weeks", "Estimated")

    st.divider()

    # Volume projection chart
    st.subheader("📉 Weekly Volume Projection")
    weeks = scenario.get("weeks", list(range(1, 13)))
    baseline_series = scenario.get("baseline_series", [baseline.get("weekly_complaints", 0)] * len(weeks))
    projected_series = scenario.get("projected_series", [projected.get("weekly_complaints", 0)] * len(weeks))
    
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=weeks, y=baseline_series, mode="lines+markers", name="Baseline", line=dict(color="#dc2626", dash="dash")))
    fig.add_trace(go.Scatter(x=weeks, y=projected_series, mode="lines+markers", name="Projected", line=dict(color="#059669")))
    fig.add_vline(x=projected.get("weeks_to_impact", 0), line_dash="dot", line_color="gray", annotation_text="Impact Starts")
    fig.update_layout(height=400, xaxis_title="Week", yaxis_title="Weekly Complaints", hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)
'''

with open(os.path.join(views_dir, 'simulator.py'), 'w', encoding='utf-8') as f:
    f.write(simulator_content)
print('simulator.py part 1 done')