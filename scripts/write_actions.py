import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Actions View
actions_content = '''"""Actions view for GrievanceIQ dashboard."""

from __future__ import annotations

import streamlit as st
import pandas as pd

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
    st.header(f"🛡️ {cfg.display_name} - Prevention Actions")

    actions = data.get_actions()
    root_causes = data.get_root_causes()
    evaluation = data.get_evaluation()

    if not actions:
        render_empty_state("🛡️", "No Prevention Actions", "Run the prevention step to generate actions.")
        return

    # Summary metrics
    total = len(actions)
    p1 = sum(1 for a in actions if a.get("priority") == "P1")
    p2 = sum(1 for a in actions if a.get("priority") == "P2")
    p3 = sum(1 for a in actions if a.get("priority") == "P3")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_card("Total Actions", f"{total}", "Generated")
    with col2:
        render_card("P1 - Critical", f"{p1}", "Immediate action")
    with col3:
        render_card("P2 - High", f"{p2}", "Next sprint")
    with col4:
        render_card("P3 - Medium", f"{p3}", "Backlog")

    st.divider()

    # Filter by priority
    priority_filter = st.selectbox("Filter by Priority", ["All", "P1", "P2", "P3"])
    filtered = actions
    if priority_filter != "All":
        filtered = [a for a in filtered if a.get("priority") == priority_filter]

    # Action cards
    st.subheader("📋 Recommended Actions")
    for a in filtered:
        priority = a.get("priority", "P3")
        priority_color = {"P1": "danger", "P2": "warning", "P3": "info"}.get(priority, "cluster")
        
        with st.expander(f"[{priority}] {a['action_id']}: {a['title']}"):
            cols = st.columns([3, 1])
            with cols[0]:
                st.markdown(f"**Root Cause:** {a.get('root_cause_id', '—')}")
                st.markdown(f"**Type:** {a.get('action_type', '—').replace('_', ' ').title()}")
                st.markdown(f"**Description:** {a.get('description', '—')}")
                st.markdown(f"**Owner:** {a.get('owner', '—')}")
                st.markdown(f"**Timeline:** {a.get('timeline', '—')}")
                st.markdown(f"**Expected Impact:** {a.get('expected_impact', '—')}")
                
                if a.get("related_complaints"):
                    st.markdown(f"**Sample Complaints:** {', '.join(a['related_complaints'][:5])}")
            with cols[1]:
                render_badge(priority, priority_color)
                render_badge(a.get("action_type", "—").replace("_", " ").title(), "cluster")
                
                if st.button(f"Mark Complete", key=f"complete_{a['action_id']}"):
                    st.success(f"Action {a['action_id']} marked complete!")
                    st.rerun()

    # Action tracking chart
    if root_causes:
        st.divider()
        st.subheader("📊 Action Coverage by Root Cause")
        
        rc_with_actions = {}
        for a in actions:
            rc_id = a.get("root_cause_id")
            if rc_id:
                if rc_id not in rc_with_actions:
                    rc_with_actions[rc_id] = {"P1": 0, "P2": 0, "P3": 0}
                rc_with_actions[rc_id][a.get("priority", "P3")] += 1
        
        coverage_data = []
        for rc in root_causes:
            rc_id = rc.get("root_cause_id") or f"cluster_{rc['cluster_id']}"
            actions_for_rc = rc_with_actions.get(rc_id, {"P1": 0, "P2": 0, "P3": 0})
            coverage_data.append({
                "Root Cause": rc.get("cluster_label", rc_id),
                "P1": actions_for_rc["P1"],
                "P2": actions_for_rc["P2"],
                "P3": actions_for_rc["P3"],
                "Systemic": rc.get("is_systemic", False),
            })
        
        if coverage_data:
            cov_df = pd.DataFrame(coverage_data)
            cov_df["Total"] = cov_df["P1"] + cov_df["P2"] + cov_df["P3"]
            cov_df = cov_df.sort_values("Total", ascending=False)
            
            fig = px.bar(
                cov_df,
                x="Root Cause",
                y=["P1", "P2", "P3"],
                color_discrete_map={"P1": "#dc2626", "P2": "#d97706", "P3": "#0284c7"},
                barmode="stack",
            )
            fig.update_layout(height=400, xaxis_tickangle=-45)
            st.plotly_chart(fig, use_container_width=True)

    # Evaluation summary
    if evaluation:
        st.divider()
        st.subheader("✅ Action Quality Evaluation")
        cols = st.columns(4)
        with cols[0]:
            render_card("Actions Generated", f"{evaluation.get('actions_generated', 0)}", "Total")
        with cols[1]:
            render_card("Covered Root Causes", f"{evaluation.get('root_causes_covered', 0)}", f"of {len(root_causes) if root_causes else 0}")
        with cols[2]:
            render_card("Avg Actions/Root Cause", f"{evaluation.get('avg_actions_per_root_cause', 0):.1f}", "Coverage")
        with cols[3]:
            render_card("High Impact Actions", f"{evaluation.get('high_impact_actions', 0)}", "P1 + P2")
'''

with open(os.path.join(views_dir, 'actions.py'), 'w', encoding='utf-8') as f:
    f.write(actions_content)
print('actions.py done')