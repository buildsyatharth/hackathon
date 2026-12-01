import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Evaluation View - Part 2
eval_content2 = '''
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
'''

with open(os.path.join(views_dir, 'evaluation.py'), 'a', encoding='utf-8') as f:
    f.write(eval_content2)
print('evaluation.py part 2 done')