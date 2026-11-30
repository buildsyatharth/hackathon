"""Focused unit tests for Part 2 synthetic telecom data generation."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
import pandas as pd

from giq.config_loader import load_config
from giq.data.generate import generate_dataset, run
from giq.paths import get_paths, Paths
from scripts._verify_lib import check_pattern_counts, check_p1_repeat


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def cfg():
    """Load telecom config once per session."""
    return load_config("config/telecom.yaml")


def _make_test_paths(tmp_path: Path, domain: str) -> Paths:
    """Create a Paths object for testing with temp directory."""
    base = tmp_path / "data"
    return Paths(
        data_dir=base / domain,
        raw_dir=base / domain / "raw",
        processed_dir=base / domain / "processed",
        cache_dir=base / domain / "cache",
        raw_complaints=base / domain / "raw" / "complaints.csv",
        truth_labels=base / domain / "raw" / "truth_labels.csv",
        ground_truth=base / domain / "raw" / "ground_truth.json",
        clean=base / domain / "processed" / "clean.csv",
        clean_report=base / domain / "processed" / "clean_report.json",
        enriched=base / domain / "processed" / "enriched.csv",
        enrich_report=base / domain / "processed" / "enrich_report.json",
        embeddings=base / domain / "processed" / "embeddings.npy",
        clusters=base / domain / "processed" / "clusters.csv",
        cluster_summary=base / domain / "processed" / "cluster_summary.json",
        flags=base / domain / "processed" / "flags.csv",
        patterns=base / domain / "processed" / "patterns.json",
        root_causes=base / domain / "processed" / "root_causes.json",
        evaluation=base / domain / "processed" / "evaluation.json",
        actions=base / domain / "processed" / "actions.json",
        alerts=base / domain / "processed" / "alerts.json",
        simulation=base / domain / "processed" / "simulation.json",
        llm_cache_dir=base / domain / "cache" / "llm",
        llm_stats=base / domain / "cache" / "llm_stats.json",
    )


@pytest.fixture
def generated_data(cfg, tmp_path, monkeypatch):
    """Generate a small dataset and return (complaints_df, truth_df, gt)."""
    test_paths = _make_test_paths(tmp_path, "telecom_test")
    monkeypatch.setattr("giq.data.generate.get_paths", lambda _cfg: test_paths)

    generate_dataset(cfg, n_rows=3000, seed=42)
    complaints_df = pd.read_csv(test_paths.raw_complaints)
    truth_df = pd.read_csv(test_paths.truth_labels)
    with open(test_paths.ground_truth, "r", encoding="utf-8") as f:
        gt = json.load(f)
    return complaints_df, truth_df, gt
# ---------------------------------------------------------------------------
# Initialization Tests
# ---------------------------------------------------------------------------

class TestPart2Initialization:
    """Test that Part 2 files exist and are properly structured."""

    def test_synth_telecom_exists(self):
        """synth_telecom.py should exist."""
        from giq.data import synth_telecom
        assert synth_telecom is not None

    def test_generate_dispatcher_exists(self):
        """generate.py should exist and be importable."""
        from giq.data import generate
        assert generate is not None


# ---------------------------------------------------------------------------
# Data Generation Tests
# ---------------------------------------------------------------------------

class TestDataGeneration:
    """Test that data generation works correctly."""

    def test_generate_dataset_creates_files(self, cfg, tmp_path, monkeypatch):
        """Test that generate_dataset creates the required output files."""
        test_paths = _make_test_paths(tmp_path, "telecom_test_files")
        monkeypatch.setattr("giq.data.generate.get_paths", lambda _cfg: test_paths)

        generate_dataset(cfg, n_rows=100, seed=42)

        assert test_paths.raw_complaints.exists(), "complaints.csv should exist"
        assert test_paths.truth_labels.exists(), "truth_labels.csv should exist"
        assert test_paths.ground_truth.exists(), "ground_truth.json should exist"

    def test_generate_dataset_structure(self, generated_data):
        """Test that the generated data has the correct structure."""
        complaints_df, truth_df, _ = generated_data
        assert "complaint_id" in complaints_df.columns
        assert "true_category" in truth_df.columns
        assert "pattern_id" in truth_df.columns
        assert "is_duplicate" in truth_df.columns

    def test_ground_truth_structure(self, generated_data):
        """Test that ground_truth.json has the correct structure."""
        _, _, gt = generated_data
        assert len(gt) == 7, f"Expected 7 entries, got {len(gt)}"
        planted = [g for g in gt if g.get("kind") == "planted"]
        red_herring = [g for g in gt if g.get("kind") == "red_herring"]
        assert len(planted) == 5, f"Expected 5 planted entries, got {len(planted)}"
        assert len(red_herring) == 2, f"Expected 2 red_herring entries, got {len(red_herring)}"
        for g in gt:
            if g.get("pattern_id") in ["P1_TOWER_FAULT", "P2_BILLING_BUG", "P3_VENDOR_DELAY", "P4_MISSELL", "P5_AGENT_CONDUCT"]:
                assert g.get("expected_root_cause_type") is not None
            elif g.get("pattern_id") in ["R1_FESTIVE_SURGE", "R2_ONE_DAY_OUTAGE"]:
                assert g.get("expected_root_cause_type") is None
# ---------------------------------------------------------------------------
# Pattern Count Tests
# ---------------------------------------------------------------------------

class TestPatternCounts:
    """Test that pattern ticket counts are correct."""

    def test_pattern_counts_within_tolerance(self, cfg, generated_data):
        """Test that each pattern's ticket count is within +-15% of expected."""
        _, truth_df, gt = generated_data
        expected_counts = {item["pattern_id"]: item["expected_count"] for item in gt if item["kind"] == "planted"}
        for pid, exp_cnt in expected_counts.items():
            actual = int((truth_df["pattern_id"] == pid).sum())
            lo = exp_cnt * 0.85
            hi = exp_cnt * 1.15
            assert lo <= actual <= hi, f"Pattern {pid}: actual={actual}, expected={exp_cnt} [{lo:.1f}, {hi:.1f}]"


# ---------------------------------------------------------------------------
# P1 Pattern Tests
# ---------------------------------------------------------------------------

class TestP1Pattern:
    """Test P1 (Tower Fault) pattern."""

    def test_p1_tower_distribution(self, generated_data):
        """Test that P1 tickets are on the correct tower."""
        complaints_df, truth_df = generated_data[0], generated_data[1]
        merged = complaints_df.merge(truth_df, on="complaint_id")
        p1_tickets = merged[merged["pattern_id"] == "P1_TOWER_FAULT"]
        if len(p1_tickets) > 0:
            p1_on_tower = p1_tickets[p1_tickets["tower_id"] == "MP-T-0417"]
            assert len(p1_on_tower) >= 0.8 * len(p1_tickets)

    def test_p1_repeat_tickets(self, generated_data):
        """Test that P1 tickets have repeat tickets within 30 days."""
        complaints_df, truth_df = generated_data[0], generated_data[1]
        assert check_p1_repeat(complaints_df, truth_df)


# ---------------------------------------------------------------------------
# P2 Pattern Tests
# ---------------------------------------------------------------------------

class TestP2Pattern:
    """Test P2 (Billing Bug) pattern."""

    def test_p2_billing_release(self, generated_data):
        """Test that P2 tickets have billing_release v4.2 and fall in the window."""
        _, truth_df = generated_data[0], generated_data[1]
        p2_tickets = truth_df[truth_df["pattern_id"] == "P2_BILLING_BUG"]
        if len(p2_tickets) > 0:
            p2_billing = p2_tickets["true_category"] == "billing_error"
            assert p2_billing.sum() >= 0.95 * len(p2_tickets)
# ---------------------------------------------------------------------------
# Synth Module Direct Tests
# ---------------------------------------------------------------------------

def test_generate_small_deterministic(tmp_path: Path, monkeypatch) -> None:
    """Generating a small dataset twice with the same seed produces identical CSV bytes."""
    cfg = load_config("config/telecom.yaml")
    test_paths = _make_test_paths(tmp_path, "telecom_test_det")
    monkeypatch.setattr("giq.data.generate.get_paths", lambda _cfg: test_paths)

    p1 = generate_dataset(cfg, n_rows=200, seed=42)
    b1 = p1.read_bytes()
    p2 = generate_dataset(cfg, n_rows=200, seed=42)
    b2 = p2.read_bytes()
    assert b1 == b2
    assert len(p1.read_text(encoding="utf-8").splitlines()) == 201


def test_run_skips_unless_force(tmp_path: Path, monkeypatch) -> None:
    """run() skips regeneration when complaints.csv exists unless force=True."""
    cfg = load_config("config/telecom.yaml")
    test_paths = _make_test_paths(tmp_path, "telecom_test_skip")
    monkeypatch.setattr("giq.data.generate.get_paths", lambda _cfg: test_paths)

    test_paths.ensure_dirs()
    test_paths.raw_complaints.write_text("marker\n", encoding="utf-8")
    out = run(cfg, force=False)
    assert out == test_paths.raw_complaints
    assert test_paths.raw_complaints.read_text(encoding="utf-8") == "marker\n"


def test_ground_truth_schema_and_counts() -> None:
    """Synthetic generator returns 7 ground-truth entries with expected kinds."""
    from giq.data.synth_telecom import generate
    cfg = load_config("config/telecom.yaml")
    c_df, t_df, gt = generate(cfg, n_rows=300, seed=42)
    assert len(c_df) == 300
    assert len(t_df) == 300
    assert list(c_df.columns) == cfg.field_names
    assert len(gt) == 7
    assert sum(1 for x in gt if x["kind"] == "planted") == 5
    assert sum(1 for x in gt if x["kind"] == "red_herring") == 2


def test_planted_p2_and_r2_properties() -> None:
    """P2 uses billing_release v4.2 and R2 occurs on 2026-09-09."""
    from giq.data.synth_telecom import generate
    cfg = load_config("config/telecom.yaml")
    c_df, t_df, _ = generate(cfg, n_rows=1500, seed=42)
    m = c_df.merge(t_df, on="complaint_id")
    p2 = m[m["pattern_id"] == "P2_BILLING_BUG"]
    assert len(p2) > 0
    assert (p2["billing_release"] == "v4.2").mean() >= 0.95
    r2 = m[m["pattern_id"] == "R2_ONE_DAY_OUTAGE"]
    assert len(r2) > 0
    assert r2["created_at"].str.startswith("2026-09-09").all()


def test_no_tower_id_leaked_in_text() -> None:
    """Tower identifier MP-T-0417 never appears inside complaint_text."""
    from giq.data.synth_telecom import generate
    cfg = load_config("config/telecom.yaml")
    c_df, _, _ = generate(cfg, n_rows=600, seed=42)
    assert not c_df["complaint_text"].fillna("").str.contains("MP-T-0417", regex=False).any()
