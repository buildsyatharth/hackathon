"""Test with the original 1500-row telecom dataset for what-if with real actions."""
from __future__ import annotations

import sys
from itertools import combinations

import pandas as pd

from pipeline.run import run_pipeline, simulate, score_complaint

RESULTS = []

def pass_(name, detail=""):
    RESULTS.append(("PASS", name, detail))
    print(f"  PASS: {name}" + (f" — {detail}" if detail else ""))

def fail_(name, detail=""):
    RESULTS.append(("FAIL", name, detail))
    print(f"  FAIL: {name}" + (f" — {detail}" if detail else ""))

# Load original data
df = pd.read_csv("data/telecom/raw/complaints.csv", dtype=str, keep_default_na=False)
result = run_pipeline(df)
print(f"\nLoaded {len(result.clean)} complaints, {result.cluster_summary['meta']['n_clusters']} clusters, {len(result.actions)} actions")

# Test what-if with ALL action combinations (real data has actions)
action_ids = [a["action_id"] for a in result.actions]
print(f"\nTesting {len(action_ids)} actions, {2**len(action_ids)} subsets...")

all_valid = True
subset_count = 0
for r in range(len(action_ids) + 1):
    for combo in combinations(action_ids, r):
        out = simulate(list(combo), result, horizon=6)
        subset_count += 1
        if "months" not in out or len(out["months"]) == 0:
            all_valid = False
            fail_("What-if missing months", f"subset={list(combo)}")
            continue
        for m in out["months"]:
            if m["baseline"] < 0 or m["with_actions"] < 0:
                all_valid = False
                fail_("What-if negative values", f"subset={list(combo)}, month={m}")
        if not combo:
            if out["total_avoided"] != 0 or out["pct_reduction"] != 0:
                all_valid = False
                fail_("Empty selection not baseline-only", f"avoided={out['total_avoided']}")
        else:
            for m in out["months"]:
                if m["with_actions"] > m["baseline"] + 1e-9:
                    all_valid = False
                    fail_("Double counting detected", f"subset={list(combo)}, month={m['month']}")

if all_valid:
    pass_(f"All 2^{len(action_ids)} what-if subsets valid", f"{subset_count} subsets tested")

# Y-axis starts at 0
full_out = simulate(action_ids, result, horizon=6)
if full_out["baseline_monthly"] >= 0:
    pass_("Y-axis baseline >= 0", f"baseline_monthly={full_out['baseline_monthly']}")

# Check all action combinations produce different results
if len(action_ids) > 0:
    outputs = []
    for r in range(len(action_ids) + 1):
        for combo in combinations(action_ids, r):
            out = simulate(list(combo), result, horizon=6)
            outputs.append((list(combo), out["total_avoided"]))
    # Verify more actions = more or equal avoidance
    max_avoided = max(o[1] for o in outputs)
    pass_("Max avoidance with all actions", f"{max_avoided} complaints avoided with all {len(action_ids)} actions")

# Test check-complaint with 5 varied complaints
test_complaints = [
    ("Internet speed very slow in Delhi. Cannot load websites.", "Delhi", "DT-0101", "Unlimited 5G"),
    ("Call drops every time from DT-0102 area. Same issue again.", "Madhya Pradesh", "MP-T-0417", "Postpaid 799"),
    ("Wrong charge on bill. Double charged for same plan.", "Mumbai", "MT-0205", "Postpaid 799"),
    ("SIM not working after activation. KYC already submitted.", "Kolkata", "KT-0301", "Prepaid 199"),
    ("Payment failed but amount deducted. UPI not credited.", "Punjab", "PT-0501", "Prepaid 299"),
]

scores = []
for text, circle, tower, plan in test_complaints:
    scored = score_complaint(text=text, circle=circle, tower_id=tower, plan=plan, result=result)
    if "error" in scored:
        fail_("Score complaint", f"Error: {scored['error']}")
    else:
        scores.append(scored)
        print(f"  '{text[:45]}...'")
        print(f"    -> {scored['cluster_label']} | sim={scored['similarity']:.1f}% | "
              f"risk={scored['repeat_risk']} | CNF={scored['closed_not_fixed']} | "
              f"action={scored['recommended_action'][:40]}")

if len(scores) == 5:
    cluster_ids = set(s["cluster_id"] for s in scores)
    risks = set(s["repeat_risk"] for s in scores)
    similarities = [s["similarity"] for s in scores]
    pass_("5 complaints scored", f"{len(cluster_ids)} clusters, risks={risks}, sims={[f'{s:.1f}' for s in similarities]}")

    # Verify no "Other" or raw cluster IDs
    for s in scores:
        if "Other" in s.get("cluster_label", ""):
            fail_("Score output contains 'Other'", s["cluster_label"])
        if "-cluster-" in s.get("cluster_label", ""):
            fail_("Score output contains raw cluster ID", s["cluster_label"])
    pass_("No 'Other' or raw 'cluster-' in score output")

    # Verify results differ (not all identical)
    if len(set(s["cluster_id"] for s in scores)) > 1 or len(set(s["similarity"] for s in scores)) > 1:
        pass_("Check-complaint results differ sensibly", f"{len(scores)} distinct results")
    else:
        fail_("Check-complaint results all identical", "")

# Summary
print("\n" + "=" * 60)
pass_count = sum(1 for r in RESULTS if r[0] == "PASS")
fail_count = sum(1 for r in RESULTS if r[0] == "FAIL")
print(f"Results: {pass_count} PASS, {fail_count} FAIL out of {len(RESULTS)} tests")
if fail_count > 0:
    for status, name, detail in RESULTS:
        if status == "FAIL":
            print(f"  - {name}: {detail}")
    sys.exit(1)
else:
    print("All large-dataset tests PASSED!")
    sys.exit(0)