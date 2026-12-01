"""Theme and styling for GrievanceIQ Streamlit dashboard."""

from __future__ import annotations

import streamlit as st


# Color palettes (WCAG AA compliant)
LIGHT_PALETTE = {
    "bg": "#F8FAFC", "card": "#FFFFFF", "border": "#E2E8F0",
    "text": "#0F172A", "text_muted": "#64748B", "primary": "#4F46E5",
    "primary_light": "#E0E7FF", "success": "#059669", "warning": "#D97706",
    "danger": "#DC2626", "surface_alt": "#F1F5F9",
    "badge_infra_bg": "#E0E7FF", "badge_infra_text": "#3730A3",
    "badge_process_bg": "#DCFCE7", "badge_process_text": "#15803D",
    "badge_policy_bg": "#FEF3C7", "badge_policy_text": "#B45309",
    "badge_staffing_bg": "#EDE9FE", "badge_staffing_text": "#6D28D9",
    "badge_defect_bg": "#CCFEFC", "badge_defect_text": "#0E7490",
}

DARK_PALETTE = {
    "bg": "#0F172A", "card": "#1E293B", "border": "#334155",
    "text": "#F8FAFC", "text_muted": "#94A3B8", "primary": "#818CF8",
    "primary_light": "#312E81", "success": "#34D399", "warning": "#FBBF24",
    "danger": "#F87171", "surface_alt": "#2D3748",
    "badge_infra_bg": "#4338CA", "badge_infra_text": "#C7D2FE",
    "badge_process_bg": "#15803D", "badge_process_text": "#D1FAE5",
    "badge_policy_bg": "#B45309", "badge_policy_text": "#FEF3C7",
    "badge_staffing_bg": "#6D28D9", "badge_staffing_text": "#EDE9FE",
    "badge_defect_bg": "#0E7490", "badge_defect_text": "#CCFEFC",
}

PRIORITY_CHIP_COLORS = {"P1": "#DC2626", "P2": "#D97706", "P3": "#6B7280"}


def get_theme() -> dict:
    """Return the active palette from session_state.

    Defaults to the Streamlit/browser preference where detectable, then
    falls back to light. Stored in ``st.session_state.theme`` so a toggle
    persists across reruns.
    """
    if "theme" not in st.session_state:
        try:
            base = st.get_option("theme.base")
            st.session_state.theme = "dark" if base == "dark" else "light"
        except Exception:
            st.session_state.theme = "light"
    return LIGHT_PALETTE if st.session_state.theme == "light" else DARK_PALETTE


def theme_name() -> str:
    """Return the current theme name string ('light' or 'dark')."""
    return st.session_state.get("theme", "light")


def toggle_theme() -> None:
    """Toggle between light and dark themes."""
    st.session_state.theme = "dark" if theme_name() == "light" else "light"


def theme_toggle_button() -> None:
    """Render a sun/moon toggle button in the header."""
    icon = "🌙" if theme_name() == "light" else "☀️"
    label = "Switch to dark mode" if theme_name() == "light" else "Switch to light mode"
    if st.button(icon, key="theme_toggle", help=label):
        toggle_theme()
        st.rerun()

def inject_css_variables(theme: dict) -> None:
    """Inject CSS custom properties from the active palette."""
    st.markdown(
        f"""
        <style>
        :root {{
            --giq-bg: {theme['bg']};
            --giq-card: {theme['card']};
            --giq-border: {theme['border']};
            --giq-text: {theme['text']};
            --giq-text-muted: {theme['text_muted']};
            --giq-primary: {theme['primary']};
            --giq-primary-light: {theme['primary_light']};
            --giq-success: {theme['success']};
            --giq-warning: {theme['warning']};
            --giq-danger: {theme['danger']};
            --giq-surface-alt: {theme['surface_alt']};
            --giq-badge-infra-bg: {theme['badge_infra_bg']};
            --giq-badge-infra-text: {theme['badge_infra_text']};
            --giq-badge-process-bg: {theme['badge_process_bg']};
            --giq-badge-process-text: {theme['badge_process_text']};
            --giq-badge-policy-bg: {theme['badge_policy_bg']};
            --giq-badge-policy-text: {theme['badge_policy_text']};
            --giq-badge-staffing-bg: {theme['badge_staffing_bg']};
            --giq-badge-staffing-text: {theme['badge_staffing_text']};
            --giq-badge-defect-bg: {theme['badge_defect_bg']};
            --giq-badge-defect-text: {theme['badge_defect_text']};
        }}

        .stApp {{ background-color: var(--giq-bg) !important; }}

        section[data-testid="stSidebar"] {{
            background-color: var(--giq-card) !important;
            border-right: 1px solid var(--giq-border) !important;
        }}

        footer {{visibility: hidden !important; display: none !important;}}
        header {{visibility: hidden !important; display: none !important;}}
        .stAppToolbar {{visibility: hidden !important;}}

        .main .block-container {{
            padding-top: 1rem;
            padding-bottom: 2rem;
            max-width: 1400px;
            background-color: var(--giq-bg);
        }}

        /* KPI metric cards */
        [data-testid="stMetric"] {{
            background: var(--giq-card) !important;
            border: 1px solid var(--giq-border) !important;
            border-radius: 12px !important;
            padding: 1rem 1.25rem !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08), 0 1px 2px rgba(0, 0, 0, 0.04) !important;
            margin-bottom: 0.75rem !important;
            min-height: 140px !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: center !important;
        }}
        [data-testid="stMetricLabel"] {{
            color: var(--giq-text-muted) !important;
            font-size: 0.875rem !important;
            font-weight: 500 !important;
            text-transform: uppercase;
            letter-spacing: 0.025em;
        }}
        [data-testid="stMetricValue"] {{
            color: var(--giq-text) !important;
            font-size: 1.75rem !important;
            font-weight: 700 !important;
            line-height: 1.2 !important;
        }}
        [data-testid="stMetricDelta"] {{
            font-weight: 600 !important;
            font-size: 0.875rem !important;
        }}
        [data-testid="stMetricDelta"][data-color="normal"] {{ color: var(--giq-success) !important; }}
        [data-testid="stMetricDelta"][data-color="inverse"] {{ color: var(--giq-danger) !important; }}
        [data-testid="stMetricDelta"][data-color="off"] {{ color: var(--giq-warning) !important; }}
        [data-testid="stMetricDelta"] svg {{ display: none !important; }}

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {{
            gap: 0 !important;
            background: transparent !important;
            border-bottom: 1px solid var(--giq-border) !important;
            padding-bottom: 0.5rem !important;
            margin-bottom: 1.5rem !important;
        }}
        .stTabs [data-baseweb="tab"] {{
            background: transparent !important;
            border-radius: 0 !important;
            color: var(--giq-text-muted) !important;
            font-weight: 500 !important;
            font-size: 0.95rem !important;
            border-bottom: 2px solid transparent !important;
            padding: 0.75rem 1rem !important;
            margin-right: 0 !important;
        }}
        .stTabs [data-baseweb="tab"]:hover {{
            color: var(--giq-primary) !important;
            background: var(--giq-surface-alt) !important;
        }}
        .stTabs [aria-selected="true"] {{
            color: var(--giq-primary) !important;
            border-bottom: 2px solid var(--giq-primary) !important;
            background: transparent !important;
            outline: none !important;
            box-shadow: none !important;
        }}
        .stTabs [data-baseweb="tab"]:focus-visible,
        .stTabs [aria-selected="true"]:focus-visible {{
            outline: none !important;
            box-shadow: none !important;
        }}

        /* Enterprise cards */
        .giq-card {{
            background: var(--giq-card);
            border: 1px solid var(--giq-border);
            border-radius: 12px;
            padding: 1.25rem;
            margin-bottom: 1rem;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
            color: var(--giq-text);
        }}

        /* Type badges */
        .giq-badge {{
            display: inline-flex;
            align-items: center;
            gap: 0.375rem;
            padding: 0.375rem 0.875rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            margin-right: 0.5rem;
            margin-bottom: 0.5rem;
            border: 1px solid;
            color: var(--giq-text);
        }}
        .badge-infrastructure {{
            background: var(--giq-badge-infra-bg);
            color: var(--giq-badge-infra-text);
            border-color: var(--giq-badge-infra-text);
        }}
        .badge-process {{
            background: var(--giq-badge-process-bg);
            color: var(--giq-badge-process-text);
            border-color: var(--giq-badge-process-text);
        }}
        .badge-policy {{
            background: var(--giq-badge-policy-bg);
            color: var(--giq-badge-policy-text);
            border-color: var(--giq-badge-policy-text);
        }}
        .badge-staffing_training {{
            background: var(--giq-badge-staffing-bg);
            color: var(--giq-badge-staffing-text);
            border-color: var(--giq-badge-staffing-text);
        }}
        .badge-software_defect {{
            background: var(--giq-badge-defect-bg);
            color: var(--giq-badge-defect-text);
            border-color: var(--giq-badge-defect-text);
        }}
        .badge-cluster {{
            background: var(--giq-surface-alt);
            color: var(--giq-text-muted);
            border-color: var(--giq-border);
        }}

        /* Key insight callout */
        .giq-insight {{
            background: var(--giq-primary-light);
            border: 1px solid var(--giq-primary);
            border-radius: 10px;
            padding: 0.875rem 1.25rem;
            margin-bottom: 1.25rem;
            font-size: 0.95rem;
            color: var(--giq-primary);
            display: flex;
            align-items: center;
            gap: 0.625rem;
        }}
        /* Tags */
        .giq-tag {{
            display: inline-flex;
            align-items: center;
            gap: 0.375rem;
            padding: 0.375rem 0.875rem;
            border-radius: 8px;
            font-size: 0.75rem;
            font-weight: 600;
            margin-right: 0.5rem;
            margin-bottom: 0.5rem;
            border: 1px solid;
        }}
        .tag-impact {{ background: #fef2f2; color: var(--giq-danger); border-color: var(--giq-danger); }}
        .tag-effort {{ background: #fef3c7; color: var(--giq-warning); border-color: var(--giq-warning); }}
        .tag-owner {{ background: var(--giq-primary-light); color: var(--giq-primary); border-color: var(--giq-primary); }}

        /* Lift value */
        .giq-lift {{ font-weight: 700; color: var(--giq-success); }}

        /* Pipeline status badges in sidebar */
        .giq-pipeline-badge {{
            display: flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.5rem 0.75rem;
            background: #f0fdf4;
            border: 1px solid #bbf7d0;
            border-radius: 8px;
            font-size: 0.875rem;
            color: #166534;
            margin-bottom: 0.5rem;
        }}
        .giq-pipeline-badge .dot {{
            width: 8px; height: 8px; border-radius: 50%;
            background: #16a34a; flex-shrink: 0;
        }}
        .giq-pipeline-badge.missing {{
            background: var(--giq-bg);
            border-color: var(--giq-border);
            color: var(--giq-text-muted);
        }}
        .giq-pipeline-badge.missing .dot {{ background: var(--giq-text-muted); }}

        /* Inputs */
        .stSelectbox > div > div,
        .stMultiSelect > div > div,
        .stTextInput > div > div {{
            background-color: var(--giq-card) !important;
            border-color: var(--giq-border) !important;
            color: var(--giq-text) !important;
        }}
        .stSelectbox > div > div:focus-within,
        .stMultiSelect > div > div:focus-within,
        .stTextInput > div > div:focus-within {{
            border-color: var(--giq-primary) !important;
            box-shadow: 0 0 0 3px var(--giq-primary-light) !important;
        }}

        /* Expanders */
        .streamlit-expander {{
            background: var(--giq-card) !important;
            border: 1px solid var(--giq-border) !important;
            border-radius: 12px !important;
        }}
        .streamlit-expanderHeader {{
            color: var(--giq-text) !important;
            background: var(--giq-surface-alt) !important;
        }}

        /* ── Sticky header bar ─────────────────────────────────────────── */
        .giq-header-wrap {{
            position: sticky;
            top: 0;
            z-index: 100;
            background: var(--giq-card);
            border-bottom: 1px solid var(--giq-border);
            padding: 0.75rem 1rem;
            margin-bottom: 1.5rem;
            backdrop-filter: blur(8px);
        }}

        /* ── Card hover lift ───────────────────────────────────────────── */
        .giq-card {{
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }}
        .giq-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.10) !important;
        }}

        /* ── Fade-in on load ───────────────────────────────────────────── */
        .giq-fade-in {{
            animation: giqFadeIn 0.6s ease-out both;
        }}
        @keyframes giqFadeIn {{
            from {{ opacity: 0; transform: translateY(6px); }}
            to   {{ opacity: 1; transform: translateY(0); }}
        }}

        /* ── Dismissible banner ────────────────────────────────────────── */
        .giq-banner {{
            background: var(--giq-primary-light);
            border: 1px solid var(--giq-primary);
            border-radius: 10px;
            padding: 1rem 1.25rem;
            margin-bottom: 1.25rem;
            display: flex;
            align-items: flex-start;
            gap: 0.75rem;
            color: var(--giq-primary);
        }}
        .giq-banner-close {{
            background: transparent;
            border: none;
            color: var(--giq-primary);
            font-size: 1.25rem;
            cursor: pointer;
            padding: 0 0.25rem;
            line-height: 1;
        }}
        .giq-banner-close:hover {{ opacity: 0.7; }}
        .giq-banner ul {{ margin: 0; padding-left: 1.25rem; }}
        .giq-banner li {{ margin-bottom: 0.375rem; font-size: 0.9rem; }}

        /* ── Empty / error states ──────────────────────────────────────── */
        .giq-empty-state {{
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 3rem 1rem;
            text-align: center;
            border: 2px dashed var(--giq-border);
            border-radius: 16px;
            background: var(--giq-card);
            margin: 2rem 0;
        }}
        .giq-empty-icon {{ font-size: 3rem; margin-bottom: 1rem; }}
        .giq-empty-title {{ font-size: 1.25rem; font-weight: 700; color: var(--giq-text); margin-bottom: 0.5rem; }}
        .giq-empty-desc {{ color: var(--giq-text-muted); font-size: 0.95rem; max-width: 420px; margin: 0 auto 1rem; }}

        /* ── Responsive: KPI cards stack on narrow screens ─────────────── */
        @media (max-width: 768px) {{
            .main .block-container {{ padding-left: 1rem; padding-right: 1rem; }}
            .giq-header-wrap {{ padding: 0.75rem 0.5rem; }}
        }}

        /* ── Smooth tab transitions ────────────────────────────────────── */
        .stTabs [data-baseweb="tab-list"] {{
            transition: all 0.2s ease;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def plotly_template(theme_name_str: str) -> str:
    """Return the Plotly template name for the active theme."""
    return "plotly_dark" if theme_name_str == "dark" else "plotly_white"


def plotly_layout(theme: dict, **kwargs) -> dict:
    """Return a base Plotly layout dict that follows the active theme."""
    base = {
        "plot_bgcolor": "rgba(0,0,0,0)",
        "paper_bgcolor": "rgba(0,0,0,0)",
        "font": dict(color=theme["text"], family="sans-serif"),
        "xaxis": dict(
            gridcolor=theme["border"],
            tickfont=dict(color=theme["text_muted"], size=11),
            title_font=dict(color=theme["text"], size=12),
        ),
        "yaxis": dict(
            gridcolor=theme["border"],
            tickfont=dict(color=theme["text_muted"], size=11),
            title_font=dict(color=theme["text"], size=12),
        ),
        "legend": dict(
            font=dict(color=theme["text"], size=11),
            bgcolor="rgba(0,0,0,0)",
            bordercolor=theme["border"],
        ),
        "margin": dict(l=10, r=10, t=10, b=10),
    }
    base.update(kwargs)
    return base
