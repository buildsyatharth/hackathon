append = '''

def render_card(title: str, value: str, label: str = "", icon: str = "") -> None:
    """Render a metric card."""
    theme = get_theme()
    st.markdown(
        f"""
        <div class="giq-card">
            <h3>{icon} {title}</h3>
            <div class="metric-value">{value}</div>
            <div class="metric-label">{label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_badge(text: str, kind: str = "cluster") -> None:
    """Render a badge."""
    st.markdown(
        f'<span class="giq-badge badge-{kind}">{text}</span>',
        unsafe_allow_html=True,
    )

def render_alert(message: str, kind: str = "info") -> None:
    """Render an alert box."""
    st.markdown(
        f'<div class="giq-alert giq-alert-{kind}">{message}</div>',
        unsafe_allow_html=True,
    )

def render_empty_state(icon: str, title: str, message: str) -> None:
    """Render an empty state."""
    st.markdown(
        f"""
        <div class="giq-empty">
            <div class="giq-empty-icon">{icon}</div>
            <h3>{title}</h3>
            <p>{message}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_pipeline_status(status: dict[str, bool]) -> None:
    """Render pipeline status in sidebar."""
    step_order = [
        ("generate", "📥", "Generate"),
        ("clean", "🧹", "Clean"),
        ("enrich", "🤖", "Enrich"),
        ("cluster", "🔍", "Cluster"),
        ("patterns", "📊", "Patterns"),
        ("rootcause", "🎯", "Root Cause"),
        ("evaluate", "✅", "Evaluate"),
        ("prevention", "🛡️", "Prevention"),
        ("simulate", "📈", "Simulate"),
    ]

    for key, icon, label in step_order:
        done = status.get(key, False)
        cls = "complete" if done else "incomplete"
        icon_char = "✓" if done else str(step_order.index((key, icon, label)) + 1)
        st.markdown(
            f"""
            <div class="pipeline-step {cls}">
                <span class="step-icon">{icon_char}</span>
                <span>{icon} {label}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

def get_chart_colors(n: int) -> list[str]:
    """Get n chart colors from current theme."""
    theme = get_theme()
    colors = theme["chart_colors"]
    if n <= len(colors):
        return colors[:n]
    return [colors[i % len(colors)] for i in range(n)]
'''

with open(r'c:\Users\DELL\OneDrive\Desktop\projects\app\theme.py', 'a', encoding='utf-8') as f:
    f.write(append)
print('Done')