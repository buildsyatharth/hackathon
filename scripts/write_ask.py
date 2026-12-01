import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Ask View - Part 1
ask_content = '''"""Ask view for GrievanceIQ dashboard - Natural Language Q&A."""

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
'''

with open(os.path.join(views_dir, 'ask.py'), 'w', encoding='utf-8') as f:
    f.write(ask_content)
print('ask.py part 1 done')