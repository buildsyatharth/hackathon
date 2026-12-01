content = '''"""Theme and styling for GrievanceIQ Streamlit dashboard."""

from __future__ import annotations

import streamlit as st


# Color palettes
LIGHT_THEME = {
    "primary": "#1e40af",
    "primary_light": "#3b82f6",
    "secondary": "#64748b",
    "background": "#f8fafc",
    "surface": "#ffffff",
    "surface_alt": "#f1f5f9",
    "text": "#0f172a",
    "text_muted": "#64748b",
    "border": "#e2e8f0",
    "success": "#059669",
    "warning": "#d97706",
    "danger": "#dc2626",
    "info": "#0284c7",
    "chart_colors": [
        "#1e40af", "#059669", "#d97706", "#dc2626",
        "#7c3aed", "#0891b2", "#be185d", "#65a30d"
    ],
}

DARK_THEME = {
    "primary": "#60a5fa",
    "primary_light": "#93c5fd",
    "secondary": "#94a3b8",
    "background": "#0f172a",
    "surface": "#1e293b",
    "surface_alt": "#334155",
    "text": "#f1f5f9",
    "text_muted": "#94a3b8",
    "border": "#334155",
    "success": "#34d399",
    "warning": "#fbbf24",
    "danger": "#f87171",
    "info": "#38bdf8",
    "chart_colors": [
        "#60a5fa", "#34d399", "#fbbf24", "#f87171",
        "#a78bfa", "#22d3ee", "#fb7185", "#84cc16"
    ],
}


def get_theme() -> dict:
    """Get current theme colors based on Streamlit's theme."""
    try:
        base_theme = st.get_option("theme.base")
        if base_theme == "dark":
            return DARK_THEME
    except Exception:
        pass
    return LIGHT_THEME
'''

with open(r'c:\Users\DELL\OneDrive\Desktop\projects\app\theme.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Part 1 done')