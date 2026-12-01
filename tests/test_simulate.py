"""Unit tests for the live simulator in ``pipeline.run.simulate``.

Calls simulate() for every subset of actions and asserts the output is valid.
"""
from __future__ import annotations

from itertools import combinations
from types import SimpleNamespace

import pytest

from pipeline.run import simulate


def _make_result():
    """Build a minimal PipelineResult-like object with two clusters and actions."""
    cfg = SimpleNamespace(
        raw={"prevention": {"ramp_weeks": 4}}
    )
    patterns = {
        "cluster_trends": [
            {
                "cluster_id": 0,
                "weekly_counts": {
                    "2026-06-01": 10,
                    "2026-06-08": 12,
                    "2026-06-15": 11,
                    "2026-06-22": 13,
                },
            },
            {
                "cluster_id": 1,
                "weekly_counts": {
                    "2026-06-01": 5,
                    "2026-06-08": 6,
                    "2026-06-15": 5,
                    "2026-06-22": 7,
                },
            },
        ],
        "repeat": {"overall_rate": 0.2},
    }
    actions = [
        {
            "action_id": "ACT-000",
            "cluster_id": 0,
            "expected_reduction_pct": 50.0,
        },
        {
            "action_id": "ACT-001",
            "cluster_id": 0,
            "expected_reduction_pct": 30.0,
        },
        {
            "action_id": "ACT-002",
            "cluster_id": 1,
            "expected_reduction_pct": 40.0,
        },
    ]
    return SimpleNamespace(cfg=cfg, patterns=patterns, actions=actions)


def _all_subsets(action_ids):
    """Power set of action ids (as lists)."""
    subsets = [[]]
    for r in range(1, len(action_ids) + 1):
        for combo in combinations(action_ids, r):
            subsets.append(list(combo))
    return subsets


def test_simulate_every_subset_is_valid():
    result = _make_result()
    action_ids = [a["action_id"] for a in result.actions]
    horizon = 6

    for subset in _all_subsets(action_ids):
        out = simulate(subset, result, horizon=horizon)

        # --- structural validity ---
        for key in (
            "baseline_monthly",
            "horizon",
            "months",
            "total_avoided",
            "pct_reduction",
            "repeats_avoided",
            "action_ids",
        ):
            assert key in out, f"missing key {key} for subset {subset}"
        assert out["horizon"] == horizon
        assert len(out["months"]) == horizon
        assert out["action_ids"] == subset
        assert 0.0 <= out["pct_reduction"] <= 100.0
        assert out["total_avoided"] >= 0.0
        assert out["repeats_avoided"] >= 0.0

        # --- monthly validity ---
        for m in out["months"]:
            assert set(m.keys()) == {"month", "baseline", "with_actions"}
            assert m["baseline"] >= 0.0
            assert m["with_actions"] >= 0.0

        if not subset:
            # Empty selection -> baseline only, no avoidance.
            assert out["total_avoided"] == 0.0
            assert out["pct_reduction"] == 0.0
            assert out["action_ids"] == []
            for m in out["months"]:
                assert m["with_actions"] == m["baseline"]
        else:
            # Non-empty -> with_actions never exceeds baseline (no double counting).
            for m in out["months"]:
                assert m["with_actions"] <= m["baseline"] + 1e-9
            assert out["total_avoided"] >= 0.0

    # The full set should avoid at least as much as any single action.
    full = simulate(action_ids, result, horizon=horizon)
    singles = [simulate([aid], result, horizon=horizon) for aid in action_ids]
    assert full["total_avoided"] >= max(s["total_avoided"] for s in singles) - 1e-6
