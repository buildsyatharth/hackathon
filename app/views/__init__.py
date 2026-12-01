"""Views package for GrievanceIQ Streamlit dashboard."""

from app.views.overview import render as render_overview
from app.views.root_causes import render as render_root_causes
from app.views.hotspots import render as render_hotspots
from app.views.explorer import render as render_explorer
from app.views.actions import render as render_actions
from app.views.simulator import render as render_simulator
from app.views.ask import render as render_ask
from app.views.evaluation import render as render_evaluation

VIEW_RENDERERS = {
    "overview": render_overview,
    "root_causes": render_root_causes,
    "hotspots": render_hotspots,
    "explorer": render_explorer,
    "actions": render_actions,
    "simulator": render_simulator,
    "ask": render_ask,
    "evaluation": render_evaluation,
}

VIEW_LABELS = {
    "overview": "📊 Overview",
    "root_causes": "🎯 Root Causes",
    "hotspots": "🔥 Hotspots",
    "explorer": "🔍 Explorer",
    "actions": "🛡️ Actions",
    "simulator": "📈 Simulator",
    "ask": "💬 Ask GIQ",
    "evaluation": "✅ Evaluation",
}

VIEW_ORDER = [
    "overview",
    "root_causes",
    "hotspots",
    "explorer",
    "actions",
    "simulator",
    "ask",
    "evaluation",
]