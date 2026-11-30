"""Tests for GrievanceIQ Part 3 (load, clean, enrich complaints)."""

import json
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from giq.config_loader import load_config
from giq.data.cleaner import clean as clean_fn
from giq.data.loader import load_raw
from giq.llm.client import LLMClient
from giq.llm.enrich import enrich as enrich_fn
from giq.paths import get_paths


CONFIG_PATH = os.path.join(os.path.dirname(__file__), '..', 'config', 'telecom.yaml')


@pytest.fixture
def cfg():
    return load_config(CONFIG_PATH)


@pytest.fixture
def paths(cfg):
    return get_paths(cfg)


def test_config_has_enrichment_fields(cfg):
    """Test that config has enrichment-related fields."""
    raw = cfg.raw
    assert 'severity_cues' in raw, "missing 'severity_cues' in raw config"
    assert 'sentiment_lexicon' in raw, "missing 'sentiment_lexicon' in raw config"
    assert 'hinglish_markers' in raw, "missing 'hinglish_markers' in raw config"
    assert 'repeat_phrases' in raw, "missing 'repeat_phrases' in raw config"


def test_config_taxonomy_categories(cfg):
    """Test that taxonomy has 8 categories."""
    cats = cfg.taxonomy['categories']
    assert len(cats) == 8
    cat_ids = [c['id'] for c in cats]
    expected = {'network_fault', 'billing_error', 'sim_kyc_activation', 'plan_missell',
                'recharge_payment_failure', 'mnp_porting', 'agent_behavior', 'other'}
    assert set(cat_ids) == expected


def test_raw_data_loads(cfg):
    """Test that raw data loads without errors."""
    df = load_raw(cfg)
    assert isinstance(df, pd.DataFrame)
    assert len(df) > 0
def test_clean_output_exists_and_columns(paths):
    """Test that clean.csv exists and has expected columns."""
    assert paths.clean.exists(), f"clean.csv not found at {paths.clean}"
    assert paths.clean_report.exists(), f"clean_report.json not found at {paths.clean_report}"

    df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False)
    cfg = load_config(CONFIG_PATH)

    expected_cols = cfg.field_names + [
        "text_norm", "status_group", "created_date", "week_start", "resolution_hours",
    ]
    missing = [c for c in expected_cols if c not in df.columns]
    assert not missing, f"Missing columns: {missing}"


def test_clean_no_empty_text(paths):
    """Test that clean.csv has no empty complaint_text."""
    cfg = load_config(CONFIG_PATH)
    df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False)
    text_col = cfg.role('text')
    empty = df[df[text_col].str.strip() == ""]
    assert len(empty) == 0, f"Found {len(empty)} rows with empty complaint_text"

    empty_norm = df[df["text_norm"].str.strip() == ""]
    assert len(empty_norm) == 0, f"Found {len(empty_norm)} rows with empty text_norm"


def test_clean_status_group_values(paths):
    """Test that status_group values are valid."""
    df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False)
    valid_groups = {"open", "closed", "reopened", "N/A"}
    actual = set(df["status_group"].unique())
    assert actual.issubset(valid_groups), f"Invalid status_group values: {actual - valid_groups}"


def test_clean_week_start_is_monday(paths):
    """Test that all week_start values are Mondays."""
    from datetime import datetime
    df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False)
    bad = 0
    for ws in df["week_start"]:
        if ws == "N/A":
            continue
        try:
            d = datetime.fromisoformat(ws)
            if d.weekday() != 0:
                bad += 1
        except ValueError:
            bad += 1
    assert bad == 0, f"Found {bad} week_start values that are not Mondays"


def test_clean_resolution_hours_non_negative(paths):
    """Test that resolution_hours are non-negative."""
    df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False)
    rh = pd.to_numeric(df["resolution_hours"], errors="coerce")
    neg = (rh < 0).sum()
    assert neg == 0, f"Found {neg} negative resolution_hours"
def test_enrich_output_exists_and_columns(paths):
    """Test that enriched.csv exists and has enrichment columns."""
    assert paths.enriched.exists(), f"enriched.csv not found at {paths.enriched}"
    assert paths.enrich_report.exists(), f"enrich_report.json not found at {paths.enrich_report}"

    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    required = ["category", "severity", "sentiment", "language", "repeat_language", "implied_issue", "enrich_source"]
    missing = [c for c in required if c not in df.columns]
    assert not missing, f"Missing enrichment columns: {missing}"


def test_enriched_categories_valid(paths, cfg):
    """Test that all category values are valid taxonomy IDs."""
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    valid = {c["id"] for c in cfg.taxonomy["categories"]}
    actual = set(df["category"].unique())
    invalid = actual - valid
    assert not invalid, f"Invalid categories: {invalid}"


def test_enriched_severity_range(paths):
    """Test that severity values are in 1-5."""
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    sev = pd.to_numeric(df["severity"], errors="coerce")
    bad = ((sev < 1) | (sev > 5)).sum()
    assert bad == 0, f"Found {bad} severity values outside 1-5"


def test_enriched_sentiment_range(paths):
    """Test that sentiment values are in -1..1."""
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    sent = pd.to_numeric(df["sentiment"], errors="coerce")
    bad = ((sent < -1) | (sent > 1)).sum()
    assert bad == 0, f"Found {bad} sentiment values outside -1..1"


def test_enriched_language_valid(paths):
    """Test that language values are valid."""
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    valid = {"en", "hi", "hinglish"}
    actual = set(df["language"].unique())
    invalid = actual - valid
    assert not invalid, f"Invalid languages: {invalid}"


def test_enriched_source_valid(paths):
    """Test that enrich_source values are valid."""
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    valid = {"llm", "rules"}
    actual = set(df["enrich_source"].unique())
    invalid = actual - valid
    assert not invalid, f"Invalid enrich_source values: {invalid}"
def test_llm_client_mock_mode(cfg):
    """Test that LLMClient works in mock mode."""
    client = LLMClient.from_env(cfg)
    assert client is not None
    assert client.provider_name == "mock"
    result = client.complete_json("Classify this", "Test complaint about network")
    assert isinstance(result, dict)
    assert "category" in result
    assert "severity" in result
    stats = client.stats()
    assert isinstance(stats, dict)
    assert "total_calls" in stats


def test_rules_category_accuracy(paths, cfg):
    """Test rules-based category accuracy against truth_labels."""
    truth_path = paths.truth_labels
    if not truth_path.exists():
        pytest.skip("truth_labels.csv not available")

    truth_df = pd.read_csv(truth_path, dtype=str, keep_default_na=False)
    enriched_df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)

    merged = enriched_df.merge(truth_df, on="complaint_id", how="inner")
    if len(merged) == 0:
        pytest.skip("No matching rows between enriched and truth_labels")

    correct = (merged["category"] == merged["true_category"]).sum()
    accuracy = correct / len(merged)
    assert accuracy >= 0.70, f"Rules category accuracy {accuracy:.2f} below 0.70 threshold"


def test_enrich_report_structure(paths, cfg):
    """Test that enrich_report.json has expected structure."""
    report = json.loads(paths.enrich_report.read_text(encoding="utf-8"))
    assert "input_rows" in report
    assert "rules_enriched" in report
    assert "llm_enriched" in report
    assert "llm_fallback" in report
    assert "output_rows" in report
    assert "llm_provider" in report
    assert report["llm_provider"] == "mock"
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False)
    assert cfg.role('text') in df.columns
    assert cfg.role('text') in df.columns