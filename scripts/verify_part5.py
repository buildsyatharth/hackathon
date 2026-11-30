#!/usr/bin/env python
"""Verification script for Part 5: Root-Cause Engine & Evaluation."""
import json
import subprocess
import sys
from pathlib import Path


def run_test():
    """Run pytest for Part 5 tests."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_part5.py", "-v"],
        capture_output=True,
        text=True,
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode == 0


def verify_outputs():
    """Verify root_causes.json and evaluation.json exist and have expected structure."""
    root_causes_path = Path("data/telecom/processed/root_causes.json")
    evaluation_path = Path("data/telecom/processed/evaluation.json")

    if not root_causes_path.exists():
        print(f"FAIL: {root_causes_path} does not exist")
        return False

    if not evaluation_path.exists():
        print(f"FAIL: {evaluation_path} does not exist")
        return False

    with open(root_causes_path) as f:
        root_causes = json.load(f)

    with open(evaluation_path) as f:
        evaluation = json.load(f)

    # Verify root_causes structure
    if not isinstance(root_causes, list):
        print("FAIL: root_causes.json is not a list")
        return False

    if len(root_causes) == 0:
        print("FAIL: root_causes.json is empty")
        return False

    required_fields = [
        'cluster_id', 'cluster_label', 'category', 'issue_summary',
        'root_cause', 'root_cause_type', 'evidence', 'confidence',
        'affected_complaints', 'affected_customers', 'key_dimensions',
        'time_window', 'temporal_pattern', 'closed_not_fixed_rate',
        'repeat_rate', 'ineffective_fixes', 'systemic_score',
        'is_systemic', 'source', 'validated'
    ]

    for rc in root_causes:
        for field in required_fields:
            if field not in rc:
                print(f"FAIL: Missing field '{field}' in root cause entry")
                return False

        # Check evidence has at least 3 items
        if len(rc.get('evidence', [])) < 3:
            print(f"FAIL: Cluster {rc['cluster_id']} has fewer than 3 evidence items")
            return False

        # Check source is either 'llm' or 'rules'
        if rc['source'] not in ('llm', 'rules'):
            print(f"FAIL: Invalid source '{rc['source']}' for cluster {rc['cluster_id']}")
            return False

    # Verify sorted by systemic_score descending
    scores = [rc['systemic_score'] for rc in root_causes]
    if scores != sorted(scores, reverse=True):
        print("FAIL: root_causes not sorted by systemic_score descending")
        return False

    print(f"PASS: root_causes.json has {len(root_causes)} entries, all validated")

    # Verify evaluation structure
    eval_required = ['planted_total', 'planted_found', 'recall', 'red_herring_total', 'red_herring_flagged', 'type_accuracy', 'details']
    for field in eval_required:
        if field not in evaluation:
            print(f"FAIL: Missing field '{field}' in evaluation.json")
            return False

    print(f"PASS: evaluation.json - recall={evaluation['recall']:.2f}, red_herring_flagged={evaluation['red_herring_flagged']}/{evaluation['red_herring_total']}, type_accuracy={evaluation['type_accuracy']:.2f}")

    # Verify minimum performance
    if evaluation['recall'] < 0.4:
        print(f"WARN: Recall {evaluation['recall']:.2f} is below 0.4 threshold")

    if evaluation['type_accuracy'] < 1.0:
        print(f"WARN: Type accuracy {evaluation['type_accuracy']:.2f} is below 1.0")

    return True


def main():
    print("=== Verifying Part 5: Root-Cause Engine ===\n")

    print("--- Running pytest tests ---")
    tests_passed = run_test()

    print("\n--- Verifying output files ---")
    outputs_valid = verify_outputs()

    if tests_passed and outputs_valid:
        print("\n=== ALL PART 5 CHECKS PASSED ===")
        return 0
    else:
        print("\n=== PART 5 CHECKS FAILED ===")
        return 1


if __name__ == "__main__":
    sys.exit(main())