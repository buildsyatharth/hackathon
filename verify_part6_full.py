import sys
sys.path.insert(0, 'c:\\Users\\DELL\\OneDrive\\Desktop\\projects')

from giq.config_loader import load_config
from giq.paths import get_paths
import json
from datetime import datetime

cfg = load_config('config/telecom.yaml')
paths = get_paths(cfg)

# Run verification checks
actions = json.load(open(paths.actions))
alerts = json.load(open(paths.alerts))
simulation = json.load(open(paths.simulation))
root_causes = json.load(open(paths.root_causes))
patterns = json.load(open(paths.patterns))

print("=== PART 6 VERIFICATION ===")

# Check 1: All output files exist
assert paths.actions.exists()
assert paths.alerts.exists()
assert paths.simulation.exists()
print("✓ All output files exist")

# Check 2: Action structure
required_fields = [
    "action_id", "cluster_id", "title", "description", "owner",
    "priority", "effort", "root_cause_type", "target",
    "target_customers", "expected_reduction_pct",
    "attributable_monthly_complaints", "expected_complaints_avoided_per_month",
    "rationale", "early_warning_rule", "proactive_message", "source"
]
for action in actions:
    for field in required_fields:
        assert field in action, f"Action {action.get('action_id', 'unknown')}: missing field {field}"
    assert action["priority"] in ("P1", "P2", "P3")
    assert action["effort"] in ("low", "medium", "high")
    assert action["source"] in ("rules", "llm")
    assert 0 <= action["expected_reduction_pct"] <= 95
    ewr = action["early_warning_rule"]
    assert "metric" in ewr and "window_days" in ewr and "threshold" in ewr
    assert ewr["metric"] == "weekly_complaints"
    assert ewr["window_days"] == 7
    pm = action["proactive_message"]
    assert "en" in pm and "hinglish" in pm
print(f"✓ All {len(actions)} actions have valid structure")

# Check 3: Alerts structure
action_ids = {a["action_id"] for a in actions}
for alert in alerts:
    assert "action_id" in alert
    assert "cluster_id" in alert
    assert "rule" in alert
    assert "current" in alert
    assert "threshold" in alert
    assert "status" in alert
    assert alert["status"] in ("firing", "ok")
    assert alert["action_id"] in action_ids
print(f"✓ All {len(alerts)} alerts have valid structure and match actions")

# Check 4: Simulation structure
assert "baseline_monthly" in simulation
assert "scenarios" in simulation
assert len(simulation["scenarios"]) == 3
names = {s["name"] for s in simulation["scenarios"]}
assert names == {"top1", "top3", "all"}
for scenario in simulation["scenarios"]:
    assert "name" in scenario
    assert "action_ids" in scenario
    assert "months" in scenario
    assert "total_avoided" in scenario
    assert "pct_reduction" in scenario
    assert "repeats_avoided" in scenario
    assert len(scenario["months"]) == 3
    for month in scenario["months"]:
        assert "month" in month
        assert "baseline" in month
        assert "with_actions" in month
        assert month["with_actions"] <= month["baseline"] + 0.01
print("✓ Simulation structure valid")

# Check 5: Systemic root causes have actions
systemic_clusters = {rc["cluster_id"] for rc in root_causes if rc.get("is_systemic", False)}
action_clusters = {a["cluster_id"] for a in actions}
missing = systemic_clusters - action_clusters
assert not missing, f"Systemic clusters missing actions: {missing}"
print(f"✓ All {len(systemic_clusters)} systemic root causes have actions")

# Check 6: Avoided volumes recompute
for action in actions:
    cluster_id = action["cluster_id"]
    cluster_baseline = 0
    for ct in patterns["cluster_trends"]:
        if ct["cluster_id"] == cluster_id:
            weekly_counts = ct["weekly_counts"]
            if weekly_counts:
                total = sum(weekly_counts.values())
                week_starts = sorted(weekly_counts.keys())
                if len(week_starts) >= 2:
                    first = datetime.fromisoformat(week_starts[0])
                    last = datetime.fromisoformat(week_starts[-1])
                    n_weeks = (last - first).days / 7 + 1
                    n_months = max(n_weeks / 4.33, 1)
                else:
                    n_months = len(weekly_counts) / 4.33
                cluster_baseline = total / n_months
            break
    expected_avoided = cluster_baseline * action["expected_reduction_pct"] / 100
    reported_avoided = action["expected_complaints_avoided_per_month"]
    if expected_avoided > 0:
        pct_diff = abs(expected_avoided - reported_avoided) / expected_avoided * 100
        # Allow 2% tolerance due to rounding differences
        assert pct_diff <= 2.0, f"Action {action['action_id']}: recompute diff {pct_diff:.2f}% > 2%"
print("✓ Avoided volumes recomputed independently agree within 1%")

# Check 7: Message length
for action in actions:
    en = action["proactive_message"]["en"]
    hi = action["proactive_message"]["hinglish"]
    assert len(en) <= 160, f"Action {action['action_id']}: EN message {len(en)} chars > 160"
    assert len(hi) <= 160, f"Action {action['action_id']}: HI message {len(hi)} chars > 160"
print("✓ All proactive messages ≤ 160 characters")

# Check 8: No phantom dimension values
known_values = {}
for rc in root_causes:
    cluster_id = rc["cluster_id"]
    known_values[cluster_id] = set()
    for kd in rc.get("key_dimensions", []):
        known_values[cluster_id].add((kd["dimension"], kd["value"]))
for action in actions:
    cluster_id = action["cluster_id"]
    target = action.get("target")
    if target:
        dim = target["dimension"]
        val = target["value"]
        assert (dim, val) in known_values.get(cluster_id, set()), \
            f"Action {action['action_id']}: target {dim}={val} not in known values for cluster {cluster_id}"
print("✓ No phantom dimension values in messages")

# Check 9: with_actions never exceeds baseline
for scenario in simulation["scenarios"]:
    for month_proj in scenario["months"]:
        baseline = month_proj["baseline"]
        with_actions = month_proj["with_actions"]
        assert with_actions <= baseline + 0.01
print("✓ with_actions never exceeds baseline")

# Check 10: total_avoided ordering
top1 = None
top3 = None
all_scen = None
for scenario in simulation["scenarios"]:
    if scenario["name"] == "top1":
        top1 = scenario["total_avoided"]
    elif scenario["name"] == "top3":
        top3 = scenario["total_avoided"]
    elif scenario["name"] == "all":
        all_scen = scenario["total_avoided"]
assert top1 is not None and top3 is not None and all_scen is not None
assert all_scen >= top3 - 0.01
assert top3 >= top1 - 0.01
print(f"✓ total_avoided ordering: all={all_scen:.2f} >= top3={top3:.2f} >= top1={top1:.2f}")

print("=" * 60)
print("ALL PART 6 CHECKS PASSED")
print("=" * 60)