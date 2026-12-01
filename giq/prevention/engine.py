"""
GrievanceIQ Prevention Engine

Formulas:
---------
1. Monthly baseline per cluster:
   baseline_monthly = total_complaints_in_cluster / n_months_in_data
   where n_months_in_data = (max_date - min_date).days / 30.44

2. Expected reduction percentage (capped at 95%):
   expected_reduction_pct = min(95, fix_effectiveness * 100 * systemic_score / 100)
   - fix_effectiveness from config per root_cause_type (0-1)
   - systemic_score from root_causes.json (0-100)

3. Expected complaints avoided per month:
   expected_complaints_avoided_per_month = baseline_monthly * expected_reduction_pct / 100

4. Priority assignment:
   - P1: systemic_score >= 60 AND expected_complaints_avoided_per_month >= 5
   - P2: systemic_score >= 50 OR expected_complaints_avoided_per_month >= 2
   - P3: otherwise

5. Effort assignment:
   - high: fix_effectiveness < 0.5 OR root_cause_type in {process_gap, policy_misalignment, unknown}
   - medium: fix_effectiveness < 0.75
   - low: otherwise

6. Early-warning rule:
   metric = "weekly_complaints"
   window_days = 7
   threshold = baseline_weekly * (1 + alert_k_sigma * cv)
   where baseline_weekly = baseline_monthly / 4.33
         cv = std(weekly_counts) / mean(weekly_counts) (coefficient of variation)
         alert_k_sigma from config (default 3)

7. Proactive message (EN) from template:
   "We're fixing {label} affecting {dimension}={value}. Expect fewer issues soon."
   Hinglish template:
   "{label} jo {dimension}={value} pe asar karta hai, usse fix kar rahe hain. Jaldi hi improvement milegi."

8. CNF Guard Action (added when overall CNF rate > cnf_flag_rate from config):
   - One guard action per high-CNF cluster (rate > cnf_flag_rate)
   - target = null
   - root_cause_type = "process_gap"
   - title = "CNF Guard: Improve closure verification for {cluster_label}"
   - expected_reduction_pct = min(95, 0.5 * 100)  # 50% effectiveness for process fix
"""

import json
from pathlib import Path
from typing import Any
from dataclasses import dataclass, asdict

import pandas as pd
import numpy as np

from giq.config_loader import load_config, Config
from giq.paths import get_paths
from giq.io_utils import read_json, write_json


@dataclass
class PreventionAction:
    action_id: str
    cluster_id: int
    title: str
    description: str
    owner: str
    priority: str  # P1, P2, P3
    effort: str  # low, medium, high
    root_cause_type: str
    target: dict | None  # {"dimension": "...", "value": "..."} or null
    target_customers: int
    expected_reduction_pct: float
    attributable_monthly_complaints: float
    expected_complaints_avoided_per_month: float
    rationale: str
    early_warning_rule: dict  # metric, window_days, threshold
    proactive_message: dict  # en, hinglish
    source: str  # "rules" or "llm"


@dataclass
class Alert:
    action_id: str
    cluster_id: int
    rule: dict
    current: float
    threshold: float
    status: str  # "firing" or "ok"


def _load_data(cfg: Config) -> tuple[list[dict], dict, pd.DataFrame]:
    paths = get_paths(cfg)
    root_causes = read_json(paths.root_causes)
    patterns = read_json(paths.patterns)
    enriched = pd.read_csv(paths.enriched)
    return root_causes, patterns, enriched


def _compute_monthly_baseline(root_cause: dict, patterns: dict, enriched: pd.DataFrame) -> float:
    cluster_id = root_cause["cluster_id"]
    
    cluster_trend = None
    for ct in patterns["cluster_trends"]:
        if ct["cluster_id"] == cluster_id:
            cluster_trend = ct
            break
    
    if not cluster_trend or not cluster_trend["weekly_counts"]:
        return 0.0
    
    weekly_counts = cluster_trend["weekly_counts"]
    total_complaints = sum(weekly_counts.values())
    
    week_starts = sorted(weekly_counts.keys())
    if len(week_starts) < 2:
        return total_complaints / 4.33
    
    from datetime import datetime
    first_week = datetime.fromisoformat(week_starts[0])
    last_week = datetime.fromisoformat(week_starts[-1])
    n_weeks = (last_week - first_week).days / 7 + 1
    n_months = max(n_weeks / 4.33, 1)
    
    return total_complaints / n_months


def _compute_cv(weekly_counts: dict) -> float:
    values = list(weekly_counts.values())
    if len(values) < 2:
        return 1.0
    mean_val = np.mean(values)
    std_val = np.std(values)
    if mean_val == 0:
        return 1.0
    return float(std_val / mean_val)


def _get_priority(systemic_score: float, expected_avoided: float) -> str:
    if systemic_score >= 60 and expected_avoided >= 5:
        return "P1"
    elif systemic_score >= 50 or expected_avoided >= 2:
        return "P2"
    return "P3"


def _get_effort(fix_effectiveness: float, root_cause_type: str) -> str:
    high_effort_types = {"process_gap", "policy_misalignment", "unknown"}
    if fix_effectiveness < 0.5 or root_cause_type in high_effort_types:
        return "high"
    elif fix_effectiveness < 0.75:
        return "medium"
    return "low"


def _build_early_warning_rule(
    baseline_monthly: float, 
    weekly_counts: dict, 
    alert_k_sigma: float
) -> dict:
    baseline_weekly = baseline_monthly / 4.33
    cv = _compute_cv(weekly_counts)
    threshold = baseline_weekly * (1 + alert_k_sigma * cv)
    return {
        "metric": "weekly_complaints",
        "window_days": 7,
        "threshold": round(threshold, 2)
    }


def _build_proactive_messages(
    label: str, 
    dimension: str | None, 
    value: str | None
) -> dict:
    if dimension and value:
        en = f"We're fixing {label} affecting {dimension}={value}. Expect fewer issues soon."
        hi = f"{label} jo {dimension}={value} pe asar karta hai, usse fix kar rahe hain. Jaldi hi improvement milegi."
    else:
        en = f"We're addressing {label} issues. Expect fewer problems soon."
        hi = f"{label} ke issues fix kar rahe hain. Jaldi hi sudhar milega."
    
    en = en[:160]
    hi = hi[:160]
    
    return {"en": en, "hinglish": hi}


def _build_action_from_root_cause(
    root_cause: dict,
    patterns: dict,
    enriched: pd.DataFrame,
    cfg: Config
) -> PreventionAction | None:
    if not root_cause.get("is_systemic", False):
        return None
    
    cluster_id = root_cause["cluster_id"]
    cluster_label = root_cause["cluster_label"]
    root_cause_type = root_cause["root_cause_type"]
    systemic_score = root_cause["systemic_score"]
    key_dimensions = root_cause.get("key_dimensions", [])
    affected_customers = root_cause.get("affected_customers", [])
    
    prevention_cfg = cfg.raw.get("prevention", {})
    owners = prevention_cfg.get("owners", {})
    fix_effectiveness_map = prevention_cfg.get("fix_effectiveness", {})
    playbook_templates = prevention_cfg.get("playbook_templates", {})
    
    owner = owners.get(root_cause_type, "Root Cause Analysis Team")
    fix_effectiveness = fix_effectiveness_map.get(root_cause_type, 0.5)
    
    baseline_monthly = _compute_monthly_baseline(root_cause, patterns, enriched)
    expected_reduction_pct = min(95.0, fix_effectiveness * 100 * systemic_score / 100)
    expected_avoided = baseline_monthly * expected_reduction_pct / 100
    
    target = None
    dimension = None
    value = None
    if key_dimensions:
        kd = key_dimensions[0]
        dimension = kd["dimension"]
        value = kd["value"]
        target = {"dimension": dimension, "value": value}
    
    templates = playbook_templates.get(root_cause_type, [
        "Fix {label} for {dimension}={value}",
        "Monitor {label} on {dimension}={value}"
    ])
    if dimension and value:
        description = templates[0].format(label=cluster_label, dimension=dimension, value=value)
    else:
        description = f"Address {cluster_label} systemically"
    
    priority = _get_priority(systemic_score, expected_avoided)
    effort = _get_effort(fix_effectiveness, root_cause_type)
    
    cluster_trend = None
    for ct in patterns["cluster_trends"]:
        if ct["cluster_id"] == cluster_id:
            cluster_trend = ct
            break
    weekly_counts = cluster_trend["weekly_counts"] if cluster_trend else {}
    alert_k_sigma = prevention_cfg.get("alert_k_sigma", 3)
    early_warning_rule = _build_early_warning_rule(baseline_monthly, weekly_counts, alert_k_sigma)
    
    proactive_message = _build_proactive_messages(cluster_label, dimension, value)
    
    rationale = (
        f"Cluster {cluster_label} has systemic_score={systemic_score:.1f}, "
        f"root_cause_type={root_cause_type}, baseline={baseline_monthly:.1f}/mo. "
        f"Fix effectiveness for {root_cause_type} is {fix_effectiveness:.0%}. "
        f"Expected reduction {expected_reduction_pct:.1f}% = {expected_avoided:.1f} complaints avoided/mo."
    )
    
    action_id = f"ACT-{cluster_id:03d}"
    
    return PreventionAction(
        action_id=action_id,
        cluster_id=cluster_id,
        title=f"Fix {cluster_label}",
        description=description,
        owner=owner,
        priority=priority,
        effort=effort,
        root_cause_type=root_cause_type,
        target=target,
        target_customers=len(affected_customers),
        expected_reduction_pct=round(expected_reduction_pct, 1),
        attributable_monthly_complaints=round(baseline_monthly, 1),
        expected_complaints_avoided_per_month=round(expected_avoided, 1),
        rationale=rationale,
        early_warning_rule=early_warning_rule,
        proactive_message=proactive_message,
        source="rules"
    )


def _build_cnf_guard_actions(
    root_causes: list[dict],
    patterns: dict,
    enriched: pd.DataFrame,
    cfg: Config
) -> list[PreventionAction]:
    prevention_cfg = cfg.raw.get("prevention", {})
    cnf_flag_rate = cfg.thresholds.get("cnf_flag_rate", 0.25)
    owners = prevention_cfg.get("owners", {})
    fix_effectiveness_map = prevention_cfg.get("fix_effectiveness", {})
    alert_k_sigma = prevention_cfg.get("alert_k_sigma", 3)
    
    cnf_by_cluster = {item["cluster_id"]: item["rate"] for item in patterns["closed_not_fixed"]["by_cluster"]}
    
    guard_actions = []
    for rc in root_causes:
        cluster_id = rc["cluster_id"]
        cnf_rate = cnf_by_cluster.get(cluster_id, 0)
        if cnf_rate > cnf_flag_rate:
            cluster_label = rc["cluster_label"]
            baseline_monthly = _compute_monthly_baseline(rc, patterns, enriched)
            affected_customers = rc.get("affected_customers", [])
            
            fix_eff = fix_effectiveness_map.get("process_gap", 0.5)
            expected_reduction_pct = min(95.0, fix_eff * 100 * 50 / 100)
            expected_avoided = baseline_monthly * expected_reduction_pct / 100
            
            priority = _get_priority(50, expected_avoided)
            effort = _get_effort(fix_eff, "process_gap")
            owner = owners.get("process_gap", "Operations Excellence")
            
            cluster_trend = None
            for ct in patterns["cluster_trends"]:
                if ct["cluster_id"] == cluster_id:
                    cluster_trend = ct
                    break
            weekly_counts = cluster_trend["weekly_counts"] if cluster_trend else {}
            early_warning_rule = _build_early_warning_rule(baseline_monthly, weekly_counts, alert_k_sigma)
            
            proactive_message = _build_proactive_messages(
                f"CNF Guard: {cluster_label}", None, None
            )
            
            rationale = (
                f"Cluster {cluster_label} has closed-not-fixed rate {cnf_rate:.1%} "
                f"(threshold {cnf_flag_rate:.0%}). Adding guard action to improve "
                f"closure verification and prevent recurrence."
            )
            
            action_id = f"ACT-CNF-{cluster_id:03d}"
            
            guard_actions.append(PreventionAction(
                action_id=action_id,
                cluster_id=cluster_id,
                title=f"CNF Guard: Improve closure verification for {cluster_label}",
                description=f"Implement stricter closure checks and follow-up for {cluster_label} to reduce closed-not-fixed rate",
                owner=owner,
                priority=priority,
                effort=effort,
                root_cause_type="process_gap",
                target=None,
                target_customers=len(affected_customers),
                expected_reduction_pct=round(expected_reduction_pct, 1),
                attributable_monthly_complaints=round(baseline_monthly, 1),
                expected_complaints_avoided_per_month=round(expected_avoided, 1),
                rationale=rationale,
                early_warning_rule=early_warning_rule,
                proactive_message=proactive_message,
                source="rules"
            ))
    
    return guard_actions


def _build_alerts(actions: list[PreventionAction], patterns: dict) -> list[Alert]:
    alerts = []
    for action in actions:
        cluster_id = action.cluster_id
        rule = action.early_warning_rule
        threshold = rule["threshold"]
        
        cluster_trend = None
        for ct in patterns["cluster_trends"]:
            if ct["cluster_id"] == cluster_id:
                cluster_trend = ct
                break
        
        current = 0.0
        if cluster_trend and cluster_trend["weekly_counts"]:
            week_starts = sorted(cluster_trend["weekly_counts"].keys())
            if week_starts:
                current = float(cluster_trend["weekly_counts"][week_starts[-1]])
        
        status = "firing" if current > threshold else "ok"
        
        alerts.append(Alert(
            action_id=action.action_id,
            cluster_id=cluster_id,
            rule=rule,
            current=current,
            threshold=threshold,
            status=status
        ))
    
    return alerts


def run(cfg: Config, *, force: bool = False, **kwargs) -> Path:
    paths = get_paths(cfg)
    paths.ensure_dirs()
    
    actions_path = paths.actions
    alerts_path = paths.alerts
    
    if not force and actions_path.exists() and alerts_path.exists():
        return actions_path
    
    root_causes, patterns, enriched = _load_data(cfg)
    
    actions = []
    for rc in root_causes:
        action = _build_action_from_root_cause(rc, patterns, enriched, cfg)
        if action:
            actions.append(action)
    
    cnf_actions = _build_cnf_guard_actions(root_causes, patterns, enriched, cfg)
    actions.extend(cnf_actions)
    
    score_map = {rc["cluster_id"]: rc["systemic_score"] for rc in root_causes}
    for a in actions:
        if a.action_id.startswith("ACT-CNF-"):
            score_map[a.cluster_id] = min(score_map.get(a.cluster_id, 0), 50)
    
    actions.sort(key=lambda a: (-score_map.get(a.cluster_id, 0), -a.expected_complaints_avoided_per_month))
    
    max_actions = cfg.raw.get("prevention", {}).get("max_actions", 12)
    actions = actions[:max_actions]
    
    alerts = _build_alerts(actions, patterns)
    
    write_json(actions_path, [asdict(a) for a in actions])
    write_json(alerts_path, [asdict(a) for a in alerts])
    
    return actions_path