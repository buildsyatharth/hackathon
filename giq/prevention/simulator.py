"""
GrievanceIQ Prevention Simulator

Formulas:
---------
1. Linear ramp over ramp_weeks:
   For month m (0-indexed) and action with ramp_weeks:
   ramp_factor = min(1.0, (m * 4.33) / ramp_weeks)
   effective_reduction_pct = action.expected_reduction_pct * ramp_factor / 100

2. Overlapping actions combined:
   For a cluster with multiple actions, combined_reduction = 1 - product(1 - effective_reduction_pct_i)
   This assumes independent effects (multiplicative survival).

3. Monthly baseline from cluster trends:
   baseline_monthly = total_complaints_in_period / n_months_in_period

4. With-actions projection for month m:
   with_actions_m = baseline_monthly * (1 - combined_reduction_m)

5. Scenarios:
   - top1: single action with highest expected_complaints_avoided_per_month
   - top3: top 3 actions by expected_complaints_avoided_per_month
   - all: all actions

6. Total avoided over simulation horizon:
   total_avoided = sum(baseline_monthly - with_actions_m) for m in 0..months-1

7. Pct reduction:
   pct_reduction = total_avoided / (baseline_monthly * months) * 100

8. Repeats avoided:
   repeats_avoided = total_avoided * overall_repeat_rate (from patterns.json)
"""

from pathlib import Path
from typing import Any
from dataclasses import dataclass, asdict
from collections import defaultdict

import pandas as pd
import numpy as np

from giq.config_loader import Config
from giq.paths import get_paths
from giq.io_utils import read_json, write_json


@dataclass
class MonthProjection:
    month: int
    baseline: float
    with_actions: float


@dataclass
class ScenarioResult:
    name: str
    action_ids: list[str]
    months: list[MonthProjection]
    total_avoided: float
    pct_reduction: float
    repeats_avoided: float


@dataclass
class SimulationOutput:
    baseline_monthly: float
    scenarios: list[ScenarioResult]


def _load_data(cfg: Config) -> tuple[list[dict], dict, dict, pd.DataFrame]:
    paths = get_paths(cfg)
    actions = read_json(paths.actions)
    patterns = read_json(paths.patterns)
    root_causes = read_json(paths.root_causes)
    enriched = pd.read_csv(paths.enriched)
    return actions, patterns, root_causes, enriched


def _compute_baseline_monthly(patterns: dict, root_causes: list[dict]) -> float:
    systemic_clusters = [rc["cluster_id"] for rc in root_causes if rc.get("is_systemic", False)]
    
    total_complaints = 0
    total_months = 0
    
    for ct in patterns["cluster_trends"]:
        if ct["cluster_id"] in systemic_clusters:
            weekly_counts = ct["weekly_counts"]
            if not weekly_counts:
                continue
            total_complaints += sum(weekly_counts.values())
            
            week_starts = sorted(weekly_counts.keys())
            if len(week_starts) >= 2:
                from datetime import datetime
                first_week = datetime.fromisoformat(week_starts[0])
                last_week = datetime.fromisoformat(week_starts[-1])
                n_weeks = (last_week - first_week).days / 7 + 1
                n_months = max(n_weeks / 4.33, 1)
            else:
                n_months = len(weekly_counts) / 4.33
            total_months += n_months
    
    if total_months == 0:
        return 0.0
    return total_complaints / total_months


def _get_cluster_baseline_monthly(cluster_id: int, patterns: dict) -> float:
    for ct in patterns["cluster_trends"]:
        if ct["cluster_id"] == cluster_id:
            weekly_counts = ct["weekly_counts"]
            if not weekly_counts:
                return 0.0
            total = sum(weekly_counts.values())
            week_starts = sorted(weekly_counts.keys())
            if len(week_starts) >= 2:
                from datetime import datetime
                first_week = datetime.fromisoformat(week_starts[0])
                last_week = datetime.fromisoformat(week_starts[-1])
                n_weeks = (last_week - first_week).days / 7 + 1
                n_months = max(n_weeks / 4.33, 1)
            else:
                n_months = len(weekly_counts) / 4.33
            return total / n_months
    return 0.0


def _simulate_action(
    action: dict,
    cluster_baseline: float,
    month: int,
    ramp_weeks: int
) -> float:
    if cluster_baseline <= 0:
        return 0.0
    
    weeks_elapsed = month * 4.33
    ramp_factor = min(1.0, weeks_elapsed / ramp_weeks)
    
    reduction_pct = action["expected_reduction_pct"] / 100
    return reduction_pct * ramp_factor


def _simulate_scenario(
    action_ids: list[str],
    actions: list[dict],
    patterns: dict,
    root_causes: list[dict],
    cfg: Config,
    months: int
) -> ScenarioResult:
    ramp_weeks = cfg.raw.get("prevention", {}).get("ramp_weeks", 4)
    
    action_map = {a["action_id"]: a for a in actions}
    selected_actions = [action_map[aid] for aid in action_ids if aid in action_map]
    
    actions_by_cluster = defaultdict(list)
    for a in selected_actions:
        actions_by_cluster[a["cluster_id"]].append(a)
    
    systemic_clusters = [rc["cluster_id"] for rc in root_causes if rc.get("is_systemic", False)]
    overall_repeat_rate = patterns["repeat"]["overall_rate"]
    
    month_projections = []
    total_baseline = 0.0
    total_with_actions = 0.0
    
    for m in range(months):
        month_baseline = 0.0
        month_with_actions = 0.0
        
        for cluster_id in systemic_clusters:
            cluster_baseline = _get_cluster_baseline_monthly(cluster_id, patterns)
            if cluster_baseline <= 0:
                continue
            
            month_baseline += cluster_baseline
            
            cluster_actions = actions_by_cluster.get(cluster_id, [])
            if not cluster_actions:
                month_with_actions += cluster_baseline
                continue
            
            survival = 1.0
            for action in cluster_actions:
                reduction = _simulate_action(action, cluster_baseline, m, ramp_weeks)
                survival *= (1 - reduction)
            
            combined_reduction = 1 - survival
            month_with_actions += cluster_baseline * (1 - combined_reduction)
        
        month_projections.append(MonthProjection(
            month=m,
            baseline=round(month_baseline, 2),
            with_actions=round(month_with_actions, 2)
        ))
        total_baseline += month_baseline
        total_with_actions += month_with_actions
    
    total_avoided = total_baseline - total_with_actions
    pct_reduction = (total_avoided / total_baseline * 100) if total_baseline > 0 else 0.0
    repeats_avoided = total_avoided * overall_repeat_rate
    
    return ScenarioResult(
        name="",
        action_ids=action_ids,
        months=month_projections,
        total_avoided=round(total_avoided, 2),
        pct_reduction=round(pct_reduction, 2),
        repeats_avoided=round(repeats_avoided, 2)
    )


def simulate(
    cfg: Config,
    action_ids: list[str] | None = None,
    months: int = 3
) -> dict:
    actions, patterns, root_causes, enriched = _load_data(cfg)
    
    if action_ids is None:
        action_ids = sorted(
            [a["action_id"] for a in actions if not a["action_id"].startswith("ACT-CNF-")],
            key=lambda aid: next(a["expected_complaints_avoided_per_month"] for a in actions if a["action_id"] == aid),
            reverse=True
        )
    
    top1_ids = action_ids[:1] if action_ids else []
    top3_ids = action_ids[:3] if len(action_ids) >= 3 else action_ids
    all_ids = action_ids
    
    scenarios = []
    
    for name, ids in [("top1", top1_ids), ("top3", top3_ids), ("all", all_ids)]:
        if ids:
            result = _simulate_scenario(ids, actions, patterns, root_causes, cfg, months)
            result.name = name
            scenarios.append(result)
    
    baseline_monthly = _compute_baseline_monthly(patterns, root_causes)
    
    output = SimulationOutput(
        baseline_monthly=round(baseline_monthly, 2),
        scenarios=scenarios
    )
    
    return asdict(output)


def run(cfg: Config, *, force: bool = False, **kwargs) -> Path:
    paths = get_paths(cfg)
    paths.ensure_dirs()
    
    sim_path = paths.simulation
    
    if not force and sim_path.exists():
        return sim_path
    
    result = simulate(cfg)
    write_json(sim_path, result)
    
    return sim_path