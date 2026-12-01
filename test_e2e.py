"""End-to-end tests for GrievanceIQ refactor."""
from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

import pandas as pd

from pipeline.run import run_pipeline, simulate, score_complaint, CATEGORY_DISPLAY
from app.streamlit_app import (
    _validate_uploaded_csv,
    _get_template_csv,
    format_root_cause_name,
)
from giq.config_loader import load_config

RESULTS = []

def pass_(name, detail=""):
    RESULTS.append(("PASS", name, detail))
    print(f"  PASS: {name}" + (f" — {detail}" if detail else ""))

def fail_(name, detail=""):
    RESULTS.append(("FAIL", name, detail))
    print(f"  FAIL: {name}" + (f" — {detail}" if detail else ""))

cfg = load_config("config/telecom.yaml")

# ===== Test 1: Fresh CSV upload =====
print("\n=== Test 1: Fresh CSV upload ===")
try:
    fresh_df = pd.read_csv("test_data/fresh_complaints.csv", dtype=str, keep_default_na=False)
    result = run_pipeline(fresh_df)
    pass_("Pipeline runs on fresh CSV",
          f"{len(result.clean)} complaints, {result.cluster_summary['meta']['n_clusters']} clusters, {len(result.actions)} actions")
    assert result.run_id is not None and len(result.run_id) > 0
    pass_("New run_id generated", result.run_id)

    labels = [c.get("label", "") for c in result.cluster_summary.get("clusters", [])]
    bad_labels = [l for l in labels if "Other" in l or "-cluster-" in l]
    if bad_labels:
        fail_("Cluster labels contain 'Other' or raw 'cluster-'", str(bad_labels))
    else:
        pass_("No 'Other' or raw 'cluster-' in cluster labels", f"{len(labels)} labels checked")

    for label in labels:
        assert label and len(label) > 0, f"Empty label found"
    pass_("All cluster labels are non-empty", f"{len(labels)} labels")

    for a in result.actions:
        title = a.get("title", "")
        if "-cluster-" in title:
            fail_("Action title contains raw cluster ID", title)
    pass_("No action titles contain raw cluster IDs", f"{len(result.actions)} actions")

    for rc in result.root_causes:
        label = rc.get("cluster_label", "")
        if "-cluster-" in label:
            fail_("Root cause cluster_label contains raw cluster ID", label)
    pass_("No root cause labels contain raw cluster IDs", f"{len(result.root_causes)} root causes")

except Exception as exc:
    fail_("Fresh CSV pipeline run", f"Exception: {exc}")
    import traceback; traceback.print_exc()

# ===== Test 2: Bad CSV validation =====
print("\n=== Test 2: Bad CSV validation ===")

try:
    bad_df = pd.read_csv("test_data/bad_missing_columns.csv", dtype=str, keep_default_na=False)
    valid, errors, warnings = _validate_uploaded_csv(bad_df, cfg)
    if not valid and len(errors) > 0:
        pass_("Missing columns detected", f"{len(errors)} error(s): {'; '.join(errors)}")
    else:
        fail_("Missing columns not detected", f"valid={valid}, errors={errors}")
except Exception as exc:
    fail_("Missing columns test", f"Exception: {exc}")

try:
    empty_df = pd.read_csv("test_data/empty_file.csv", dtype=str, keep_default_na=False)
    valid, errors, warnings = _validate_uploaded_csv(empty_df, cfg)
    if not valid:
        pass_("Empty file detected", f"{len(errors)} error(s)")
    else:
        fail_("Empty file not detected", f"valid={valid}")
except Exception as exc:
    fail_("Empty file test", f"Exception: {exc}")

try:
    et_df = pd.read_csv("test_data/empty_text_only.csv", dtype=str, keep_default_na=False)
    valid, errors, warnings = _validate_uploaded_csv(et_df, cfg)
    if len(warnings) > 0:
        pass_("Empty text warning issued", f"{len(warnings)} warning(s)")
    else:
        fail_("Empty text warning missing", f"valid={valid}, warnings={warnings}")
except Exception as exc:
    fail_("Empty text test", f"Exception: {exc}")

try:
    template = _get_template_csv()
    if "complaint_id" in template and "complaint_text" in template:
        pass_("Template CSV generated", f"{len(template)} bytes")
    else:
        fail_("Template CSV missing columns", template[:200])
except Exception as exc:
    fail_("Template CSV generation", f"Exception: {exc}")

# ===== Test 3: What-if all action combinations =====
print("\n=== Test 3: What-if all action combinations ===")
try:
    result = run_pipeline(fresh_df)
    action_ids = [a["action_id"] for a in result.actions]
    print(f"  Testing {len(action_ids)} actions, {2**len(action_ids)} subsets...")

    all_valid = True
    for r in range(len(action_ids) + 1):
        for combo in combinations(action_ids, r):
            out = simulate(list(combo), result, horizon=6)
            if "months" not in out or len(out["months"]) == 0:
                all_valid = False
                fail_("What-if missing months", f"subset={list(combo)}")
                continue
            for m in out["months"]:
                if "baseline" not in m or "with_actions" not in m:
                    all_valid = False
                    fail_("What-if month missing baseline/with_actions", f"subset={list(combo)}, month={m}")
                    continue
                if m["baseline"] < 0 or m["with_actions"] < 0:
                    all_valid = False
                    fail_("What-if negative values", f"subset={list(combo)}, month={m}")
            if not combo:
                if out["total_avoided"] != 0 or out["pct_reduction"] != 0:
                    all_valid = False
                    fail_("Empty selection not baseline-only", f"avoided={out['total_avoided']}")
                for m in out["months"]:
                    if m["with_actions"] != m["baseline"]:
                        all_valid = False
                        fail_("Empty selection with_actions != baseline", f"month={m['month']}")
            else:
                for m in out["months"]:
                    if m["with_actions"] > m["baseline"] + 1e-9:
                        all_valid = False
                        fail_("Double counting detected", f"subset={list(combo)}, month={m['month']}")

    if all_valid:
        pass_("All 2^N what-if subsets valid", f"{len(action_ids)} actions")
    else:
        fail_("Some what-if subsets invalid", "")

    full_out = simulate(action_ids, result, horizon=6)
    if full_out["baseline_monthly"] >= 0:
        pass_("Y-axis baseline >= 0", f"baseline_monthly={full_out['baseline_monthly']}")
    else:
        fail_("Y-axis baseline negative", f"{full_out['baseline_monthly']}")

except Exception as exc:
    fail_("What-if all combinations", f"Exception: {exc}")
    import traceback; traceback.print_exc()

# ===== Test 4: Check a complaint — 5 different complaints =====
print("\n=== Test 4: Check a complaint — 5 different complaints ===")
try:
    result = run_pipeline(fresh_df)

    test_complaints = [
        ("Internet speed very slow in Delhi. Cannot load websites.", "Delhi", "DT-0101", "Unlimited 5G"),
        ("Call drops every time from DT-0102 area. Same issue again.", "Delhi", "DT-0102", "Prepaid 299"),
        ("Wrong charge on bill. Double charged for same plan.", "Mumbai", "MT-0205", "Postpaid 799"),
        ("SIM not working after activation. KYC already submitted.", "Bangalore", "BT-0301", "Prepaid 199"),
        ("Payment failed but amount deducted. UPI not credited.", "Delhi", "DT-0101", "Prepaid 299"),
    ]

    scores = []
    for text, circle, tower, plan in test_complaints:
        scored = score_complaint(text=text, circle=circle, tower_id=tower, plan=plan, result=result)
        if "error" in scored:
            fail_("Score complaint", f"Error: {scored['error']}")
        else:
            scores.append(scored)
            print(f"  '{text[:45]}...'")
            print(f"    -> {scored['cluster_label']} | similarity={scored['similarity']:.1f}% | "
                  f"risk={scored['repeat_risk']} | CNF={scored['closed_not_fixed']} | "
                  f"action={scored['recommended_action'][:40]}")

    if len(scores) == 5:
        cluster_ids = set(s["cluster_id"] for s in scores)
        risks = set(s["repeat_risk"] for s in scores)
        actions = set(s["recommended_action"] for s in scores if s["recommended_action"] != "—")
        pass_("5 complaints scored", f"{len(cluster_ids)} distinct clusters, {len(risks)} risk levels, {len(actions)} actions")

        for s in scores:
            if "Other" in s.get("cluster_label", ""):
                fail_("Score output contains 'Other'", s["cluster_label"])
            if "-cluster-" in s.get("cluster_label", ""):
                fail_("Score output contains raw cluster ID", s["cluster_label"])
        pass_("No 'Other' or raw 'cluster-' in score output", f"{len(scores)} results")

        for s in scores:
            if not (0 <= s["similarity"] <= 100):
                fail_("Similarity out of range", f"{s['similarity']}")
        pass_("All similarities in 0-100 range", f"{len(scores)} results")

        valid_risks = {"Low", "Medium", "High"}
        for s in scores:
            if s["repeat_risk"] not in valid_risks:
                fail_("Invalid repeat risk", s["repeat_risk"])
        pass_("All repeat risks valid", f"{len(scores)} results")

except Exception as exc:
    fail_("Check a complaint test", f"Exception: {exc}")
    import traceback; traceback.print_exc()

# ===== Test 5: Search UI for 'Other ·' and raw 'cluster-' =====
print("\n=== Test 5: UI scan for 'Other ·' and raw 'cluster-' ===")
try:
    test_labels = [
        "network_fault-cluster-3",
        "billing_error-cluster-0",
        "other-cluster-5",
        "General",
        "Billing · v4.2",
        "SIM & KYC · Maharashtra",
    ]
    for label in test_labels:
        formatted = format_root_cause_name(label)
        if "Other ·" in formatted or formatted == "Other":
            fail_("format_root_cause_name produces 'Other'", f"{label} → {formatted}")
    pass_("format_root_cause_name never returns 'Other'", f"{len(test_labels)} labels tested")

    app_src = Path("app/streamlit_app.py").read_text(encoding="utf-8")
    issues = []
    if "Other ·" in app_src:
        issues.append("'Other ·' found in source")
    pass_("UI source scan", f"{len(issues)} issues found" if issues else "None")
    if issues:
        for i in issues:
            fail_(i)

except Exception as exc:
    fail_("UI source scan", f"Exception: {exc}")

# ===== Summary =====
print("\n" + "=" * 60)
pass_count = sum(1 for r in RESULTS if r[0] == "PASS")
fail_count = sum(1 for r in RESULTS if r[0] == "FAIL")
print(f"Results: {pass_count} PASS, {fail_count} FAIL out of {len(RESULTS)} tests")
if fail_count > 0:
    print("\nFailures:")
    for status, name, detail in RESULTS:
        if status == "FAIL":
            print(f"  - {name}: {detail}")
    sys.exit(1)
else:
    print("All tests PASSED!")
    sys.exit(0)