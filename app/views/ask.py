"""Ask view for GrievanceIQ dashboard - Natural Language Q&A."""

from __future__ import annotations

import streamlit as st
import pandas as pd

from app.theme import (
    render_card,
    render_badge,
    render_alert,
    render_empty_state,
)
from app.data_access import DataAccess
from giq.config_loader import Config


def render(cfg: Config, data: DataAccess) -> None:
    st.header(f"💬 {cfg.display_name} - Ask GIQ")

    enriched_df = data.get_enriched()
    root_causes = data.get_root_causes()
    actions = data.get_actions()
    patterns = data.get_patterns()
    evaluation = data.get_evaluation()

    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": f"Hi! I'm your GrievanceIQ assistant for {cfg.display_name}. Ask me anything about complaints, patterns, root causes, or prevention actions."}
        ]

    # Display chat history
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Chat input
    if prompt := st.chat_input("Ask about complaints, trends, root causes, actions..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Generate response
        response = generate_response(prompt, enriched_df, root_causes, actions, patterns, evaluation, cfg)
        
        st.session_state.messages.append({"role": "assistant", "content": response})
        with st.chat_message("assistant"):
            st.markdown(response)

    # Quick action buttons
    st.divider()
    st.subheader("💡 Quick Questions")
    
    quick_questions = [
        "What are the top 3 systemic issues?",
        "Show me trending complaint categories",
        "Which clusters have high repeat rates?",
        "What prevention actions are recommended?",
        "How many complaints this month?",
        "What's the evaluation recall score?",
    ]
    
    cols = st.columns(3)
    for i, q in enumerate(quick_questions):
        with cols[i % 3]:
            if st.button(q, key=f"quick_{i}", use_container_width=True):
                st.session_state.messages.append({"role": "user", "content": q})
                response = generate_response(q, enriched_df, root_causes, actions, patterns, evaluation, cfg)
                st.session_state.messages.append({"role": "assistant", "content": response})
                st.rerun()


def generate_response(prompt: str, enriched_df, root_causes, actions, patterns, evaluation, cfg) -> str:
    """Generate a response based on the user's question and available data."""
    prompt_lower = prompt.lower()
    
    if any(kw in prompt_lower for kw in ["systemic", "top issue", "biggest problem"]):
        if root_causes:
            systemic = [rc for rc in root_causes if rc.get("is_systemic", False)]
            if systemic:
                top3 = sorted(systemic, key=lambda x: x["systemic_score"], reverse=True)[:3]
                resp = "🎯 **Top Systemic Issues:**

"
                for i, rc in enumerate(top3, 1):
                    resp += f"{i}. **{rc['cluster_label']}** (Cluster {rc['cluster_id']})
"
                    resp += f"   - Score: {rc['systemic_score']:.0f}/100
"
                    resp += f"   - Type: {rc['root_cause_type'].replace('_', ' ').title()}
"
                    resp += f"   - CNF Rate: {rc.get('closed_not_fixed_rate', 0)*100:.1f}%

"
                return resp
        return "No systemic issues found in the current analysis."

    elif any(kw in prompt_lower for kw in ["trend", "trending", "growing", "increasing"]):
        if patterns:
            growing = [p for p in patterns if p.get("trend") == "growing"]
            if growing:
                top5 = sorted(growing, key=lambda x: x.get("growth_rate", 0), reverse=True)[:5]
                resp = "📈 **Growing Hotspots:**

"
                for p in top5:
                    resp += f"- **{p['dimension']}: {p['value']}** - {p['count']} complaints, {p.get('growth_rate', 0)*100:.1f}% growth
"
                return resp
        return "No growing trends detected in current patterns."

    elif any(kw in prompt_lower for kw in ["repeat", "recurring", "repeated"]):
        if root_causes:
            high_repeat = sorted(root_causes, key=lambda x: x.get("repeat_rate", 0), reverse=True)[:5]
            resp = "🔄 **Highest Repeat Rates:**

"
            for rc in high_repeat:
                resp += f"- **{rc['cluster_label']}**: {rc.get('repeat_rate', 0)*100:.1f}% repeat rate
"
            return resp
        return "No repeat rate data available."

    elif any(kw in prompt_lower for kw in ["action", "prevention", "recommend", "fix"]):
        if actions:
            p1_actions = [a for a in actions if a.get("priority") == "P1"]
            resp = f"🛡️ **Prevention Actions ({len(actions)} total, {len(p1_actions)} P1):**

"
            for a in actions[:5]:
                resp += f"- **[{a.get('priority', 'P3')}] {a['action_id']}**: {a['title']}
"
                resp += f"  {a.get('description', '')[:100]}...

"
            if len(actions) > 5:
                resp += f"... and {len(actions) - 5} more actions."
            return resp
        return "No prevention actions generated yet. Run the prevention pipeline step."

    elif any(kw in prompt_lower for kw in ["how many", "count", "total", "volume", "this month", "this week"]):
        if enriched_df is not None:
            total = len(enriched_df)
            if "date_received" in enriched_df.columns:
                import pandas as pd
                df = enriched_df.copy()
                df["date_received"] = pd.to_datetime(df["date_received"])
                this_month = df[df["date_received"].dt.to_period("M") == pd.Timestamp.now().to_period("M")]
                resp = f"📊 **Complaint Volume:**

"
                resp += f"- Total: {total:,}
"
                resp += f"- This Month: {len(this_month):,}
"
                resp += f"- Open: {len(df[df['status_group']=='open']):,}
"
                return resp
            return f"Total complaints: {total:,}"
        return "No complaint data available."

    elif any(kw in prompt_lower for kw in ["evaluation", "recall", "accuracy", "score", "performance"]):
        if evaluation:
            resp = "✅ **Pattern Detection Evaluation:**

"
            resp += f"- **Recall**: {evaluation.get('recall', 0)*100:.0f}% ({evaluation.get('planted_found', 0)}/{evaluation.get('planted_total', 0)} planted patterns found)
"
            resp += f"- **Red Herrings Ignored**: {evaluation.get('red_herring_flagged', 0)}/{evaluation.get('red_herring_total', 0)}
"
            resp += f"- **Type Accuracy**: {evaluation.get('type_accuracy', 0)*100:.0f}%
"
            resp += f"- **Clusters Analyzed**: {evaluation.get('clusters_analyzed', 0)}
"
            return resp
        return "No evaluation data available."

    elif any(kw in prompt_lower for kw in ["category", "categories", "breakdown"]):
        if enriched_df is not None and "category" in enriched_df.columns:
            cats = enriched_df["category"].value_counts()
            resp = "🏷️ **Category Breakdown:**

"
            for cat, count in cats.items():
                resp += f"- {cat}: {count:,} ({count/len(enriched_df)*100:.1f}%)
"
            return resp
        return "No category data available."

    else:
        # Generic response with data summary
        parts = []
        if enriched_df is not None:
            parts.append(f"📊 {len(enriched_df):,} complaints loaded")
        if root_causes:
            systemic = sum(1 for rc in root_causes if rc.get("is_systemic", False))
            parts.append(f"🎯 {len(root_causes)} root causes ({systemic} systemic)")
        if actions:
            parts.append(f"🛡️ {len(actions)} prevention actions")
        if patterns:
            parts.append(f"🔥 {len(patterns)} hotspots")
        if evaluation:
            parts.append(f"✅ Evaluation: {evaluation.get('recall', 0)*100:.0f}% recall")
        
        return "I can help you with:

" + "
".join(f"- {p}" for p in parts) + "

Try asking: 'What are the top systemic issues?' or 'Show me trending categories'"
