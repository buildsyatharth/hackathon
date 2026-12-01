import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Simulator View - Part 2
simulator_content2 = '''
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
'''

# Append to existing file
with open(os.path.join(views_dir, 'simulator.py'), 'a', encoding='utf-8') as f:
    f.write(simulator_content2)
print('simulator.py part 2 done')