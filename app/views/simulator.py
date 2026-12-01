"""Simulator view for GrievanceIQ dashboard."""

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

    # What-if analysis
    st.divider()
    st.subheader("🔧 What-If Analysis")
    
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Adjust Parameters**")
        adoption_rate = st.slider("Adoption Rate", 0.0, 1.0, 0.8, 0.05, help="Fraction of complaints affected by fix")
        fix_effectiveness = st.slider("Fix Effectiveness", 0.0, 1.0, 0.7, 0.05, help="Reduction in complaints for affected")
        rollout_weeks = st.slider("Rollout Weeks", 1, 12, 4, help="Weeks to full deployment")
    
    with col2:
        # Calculate custom projection
        baseline_weekly = baseline.get("weekly_complaints", 0)
        custom_reduction = baseline_weekly * adoption_rate * fix_effectiveness
        custom_projected = baseline_weekly - custom_reduction
        
        render_card("Custom Projected Weekly", f"{custom_projected:.0f}", f"vs {baseline_weekly:.0f} baseline")
        render_card("Custom Reduction", f"{custom_reduction:.0f}", f"{(custom_reduction/baseline_weekly*100):.1f}%" if baseline_weekly else "0%")
        
        # Simple projection over time
        custom_weeks = list(range(1, 13))
        custom_series = []
        for w in custom_weeks:
            if w <= rollout_weeks:
                progress = w / rollout_weeks
                custom_series.append(baseline_weekly - custom_reduction * progress)
            else:
                custom_series.append(custom_projected)
        
        fig2 = go.Figure()
        fig2.add_trace(go.Scatter(x=weeks, y=baseline_series, mode="lines", name="Baseline", line=dict(color="#dc2626", dash="dash")))
        fig2.add_trace(go.Scatter(x=custom_weeks, y=custom_series, mode="lines+markers", name="Custom", line=dict(color="#7c3aed")))
        fig2.update_layout(height=300, xaxis_title="Week", yaxis_title="Weekly Complaints", showlegend=True)
        st.plotly_chart(fig2, use_container_width=True)

    # Action impact breakdown
    if actions:
        st.divider()
        st.subheader("🎯 Action Impact Breakdown")
        
        impact_data = []
        for a in actions:
            if a.get("priority") in ["P1", "P2"]:
                impact_data.append({
                    "Action": a["action_id"],
                    "Type": a.get("action_type", "—").replace("_", " ").title(),
                    "Priority": a.get("priority"),
                    "Est. Weekly Reduction": a.get("estimated_reduction", 0),
                    "Confidence": a.get("confidence", "medium"),
                })
        
        if impact_data:
            imp_df = pd.DataFrame(impact_data)
            st.dataframe(imp_df, use_container_width=True, hide_index=True)
            
            # Stacked bar of impact by priority
            fig3 = px.bar(
                imp_df,
                x="Action",
                y="Est. Weekly Reduction",
                color="Priority",
                color_discrete_map={"P1": "#dc2626", "P2": "#d97706"},
                text="Est. Weekly Reduction",
            )
            fig3.update_layout(height=350)
            st.plotly_chart(fig3, use_container_width=True)

    # ROI estimate
    st.divider()
    st.subheader("💰 ROI Estimate")
    
    cost_per_complaint = st.number_input("Cost per Complaint ($)", value=50, min_value=0, step=10)
    implementation_cost = st.number_input("Implementation Cost ($)", value=50000, min_value=0, step=1000)
    
    annual_reduction = custom_reduction * 52
    annual_savings = annual_reduction * cost_per_complaint
    roi = ((annual_savings - implementation_cost) / implementation_cost * 100) if implementation_cost else 0
    
    col1, col2, col3 = st.columns(3)
    with col1:
        render_card("Annual Complaints Reduced", f"{annual_reduction:,.0f}", "Estimated")
    with col2:
        render_card("Annual Savings", f"${annual_savings:,.0f}", f"at ${cost_per_complaint}/complaint")
    with col3:
        render_card("ROI", f"{roi:.0f}%", f"Payback: {implementation_cost/max(annual_savings/12,1):.1f} months" if annual_savings else "N/A")
