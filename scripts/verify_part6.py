#!/usr/bin/env python
"""Verification script for Part 6: Prevention, Alerts, Simulator"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from giq.config_loader import load_config
from giq.paths import get_paths


def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def check_actions_exist(paths):
    """Check that actions.json and alerts.json exist."""
    actions_path = paths.actions
    alerts_path = paths.alerts
    sim_path = paths.simulation
    
    assert actions_path.exists(), f"actions.json not found at {actions_path}"
    assert alerts_path.exists(), f"alerts.json not found at {alerts_path}"
    assert sim_path.exists(), f"simulation.json not found at {sim_path}"
    print("✓ All output files exist")


def load_data(cfg):
    paths = get_paths(cfg)
    actions = load_json(paths.actions)
    alerts = load_json(paths.alerts)
    simulation = load_json(paths.simulation)
    root_causes = load_json(paths.root_causes)
    patterns = load_json(paths.patterns)
    return actions, alerts, simulation, root_causes, patterns


def check_systemic_root_causes_have_actions(actions, root_causes):
    """Each systemic root cause has an action (or CNF guard)."""
    systemic_clusters = {rc["cluster_id"] for rc in root_causes if rc.get("is_systemic", False)}
    action_clusters = {a["cluster_id"] for a in actions}
    
    missing = systemic_clusters - action_clusters
    assert not missing, f"Systemic clusters missing actions: {missing}"
    print(f"✓ All {len(systemic_clusters)} systemic root causes have actions")