import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

# Explorer View
explorer_content = '''"""Explorer view for GrievanceIQ dashboard."""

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
    st.header(f"🔍 {cfg.display_name} - Explorer")

    enriched_df = data.get_enriched()
    clean_df = data.get_clean()

    if enriched_df is None:
        render_empty_state("🔍", "No Enriched Data", "Run the enrichment step.")
        return

    # Filters sidebar
    with st.sidebar:
        st.subheader("Filters")
        
        # Category filter
        categories = sorted(enriched_df["category"].dropna().unique())
        selected_cats = st.multiselect("Categories", categories, default=categories)
        
        # Status filter
        statuses = sorted(enriched_df["status_group"].dropna().unique())
        selected_status = st.multiselect("Status", statuses, default=statuses)
        
        # Date range
        if "date_received" in enriched_df.columns:
            min_date = pd.to_datetime(enriched_df["date_received"]).min()
            max_date = pd.to_datetime(enriched_df["date_received"]).max()
            date_range = st.date_input("Date Range", (min_date, max_date), min_value=min_date, max_value=max_date)
        else:
            date_range = None
        
        # Text search
        search_text = st.text_input("Search Narrative", placeholder="Keywords...")

    # Apply filters
    filtered = enriched_df.copy()
    if selected_cats:
        filtered = filtered[filtered["category"].isin(selected_cats)]
    if selected_status:
        filtered = filtered[filtered["status_group"].isin(selected_status)]
    if date_range and len(date_range) == 2:
        filtered = filtered[
            (pd.to_datetime(filtered["date_received"]) >= pd.Timestamp(date_range[0])) &
            (pd.to_datetime(filtered["date_received"]) <= pd.Timestamp(date_range[1]))
        ]
    if search_text:
        filtered = filtered[filtered["clean_narrative"].str.contains(search_text, case=False, na=False)]

    # Results summary
    col1, col2, col3 = st.columns(3)
    with col1:
        render_card("Total Complaints", f"{len(filtered):,}", f"of {len(enriched_df):,}")
    with col2:
        open_pct = len(filtered[filtered["status_group"] == "open"]) / len(filtered) * 100 if len(filtered) else 0
        render_card("Open", f"{open_pct:.1f}%", "of filtered")
    with col3:
        avg_len = filtered["clean_narrative"].str.len().mean() if len(filtered) else 0
        render_card("Avg Narrative Len", f"{avg_len:.0f}", "characters")

    st.divider()

    # Data table
    st.subheader("📋 Complaints Table")
    
    # Select columns to display
    display_cols = ["complaint_id", "date_received", "category", "status_group", "cluster_id", "cluster_label", "clean_narrative"]
    available_cols = [c for c in display_cols if c in filtered.columns]
    
    if available_cols:
        st.dataframe(
            filtered[available_cols].head(100),
            use_container_width=True,
            hide_index=True,
            column_config={
                "clean_narrative": st.column_config.TextColumn("Narrative", width="large"),
                "cluster_label": st.column_config.TextColumn("Cluster", width="medium"),
            }
        )
        
        if len(filtered) > 100:
            st.caption(f"Showing 100 of {len(filtered):,} complaints")
    
    # Download button
    csv = filtered.to_csv(index=False).encode("utf-8")
    st.download_button(
        "📥 Download Filtered Data (CSV)",
        csv,
        f"grievanceiq_{cfg.domain}_filtered.csv",
        "text/csv",
    )

    # Narrative viewer
    st.divider()
    st.subheader("📄 Narrative Viewer")
    if len(filtered) > 0:
        selected_id = st.selectbox(
            "Select Complaint",
            options=filtered["complaint_id"].tolist()[:50],
            format_func=lambda x: f"{x} - {filtered[filtered['complaint_id']==x]['clean_narrative'].iloc[0][:80]}..."
        )
        
        if selected_id:
            row = filtered[filtered["complaint_id"] == selected_id].iloc[0]
            with st.container():
                st.markdown(f"**ID:** {row['complaint_id']}")
                st.markdown(f"**Date:** {row.get('date_received', '—')}")
                st.markdown(f"**Category:** {row.get('category', '—')}")
                st.markdown(f"**Status:** {row.get('status_group', '—')}")
                st.markdown(f"**Cluster:** {row.get('cluster_label', '—')} ({row.get('cluster_id', '—')})")
                if row.get("root_cause_type"):
                    st.markdown(f"**Root Cause:** {row['root_cause_type'].replace('_', ' ').title()}")
                st.markdown("**Narrative:**")
                st.text_area("", row.get("clean_narrative", ""), height=200, disabled=True)
'''

with open(os.path.join(views_dir, 'explorer.py'), 'w', encoding='utf-8') as f:
    f.write(explorer_content)
print('explorer.py done')