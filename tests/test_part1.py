"""Tests for GrievanceIQ Part 1."""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from giq.config_loader import load_config, ConfigError
from giq.paths import get_paths


def test_config_loads():
    """Test that config/telecom.yaml loads correctly."""
    cfg = load_config(os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'telecom.yaml'))
    assert cfg.domain == 'telecom'
    assert cfg.display_name == 'Telecom Customer Grievances'
    assert cfg.role('text') == 'complaint_text'


def test_categories_and_root_causes():
    """Test category and root-cause type counts."""
    cfg = load_config(os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'telecom.yaml'))
    assert len(cfg.taxonomy['categories']) == 8
    assert len(cfg.taxonomy['root_cause_types']) == 9
    category_ids = [c['id'] for c in cfg.taxonomy['categories']]
    assert 'other' in category_ids


def test_path_fields():
    """Test that get_paths has all required fields."""
    cfg = load_config(os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'telecom.yaml'))
    paths = get_paths(cfg)
    
    required_fields = [
        'data_dir', 'raw_dir', 'processed_dir', 'cache_dir',
        'raw_complaints', 'truth_labels', 'ground_truth',
        'clean', 'clean_report', 'enriched', 'enrich_report',
        'embeddings', 'clusters', 'cluster_summary', 'flags',
        'patterns', 'root_causes', 'evaluation', 'actions', 'alerts',
        'simulation', 'llm_cache_dir', 'llm_stats'
    ]
    
    for field in required_fields:
        assert hasattr(paths, field), f"Missing path field: {field}"


def test_ensure_dirs_creates_directories():
    """Test that ensure_dirs() creates directories."""
    cfg = load_config(os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'telecom.yaml'))
    paths = get_paths(cfg)
    paths.ensure_dirs()
    
    assert paths.data_dir.exists()
    assert paths.raw_dir.exists()
    assert paths.processed_dir.exists()


def test_temp_yaml_missing_taxonomy():
    """Test that a temp YAML missing taxonomy raises ConfigError."""
    import tempfile
    
    tmp_yaml = os.path.join(os.path.dirname(__file__), '..', '..', 'temp_test.yaml')
    with open(tmp_yaml, 'w') as f:
        f.write('domain: test\n')
        f.write('display_name: Test\n')
        f.write('dataset:\n')
        f.write('  n_rows: 100\n')
        f.write('  seed: 42\n')
        f.write('  start_date: 2024-01-01\n')
        f.write('  end_date: 2024-12-31\n')
        f.write('fields:\n')
        f.write('  - name: complaint_id, type: str\n')
        f.write('roles:\n')
        f.write('  id: complaint_id\n')
        f.write('  timestamp: created_at\n')
        f.write('  customer: customer_id\n')
        f.write('  text: complaint_text\n')
        f.write('  status: status\n')
        f.write('  resolved_at: resolved_at\n')
        f.write('  resolution_note: resolution_note\n')
        f.write('dimensions: [circle]\n')
        f.write('status_values:\n')
        f.write('  open: [Open]\n')
        f.write('  closed: [Closed]\n')
        f.write('  reopened: [Reopened]\n')
        f.write('repeat_window_days: 30\n')
        f.write('thresholds: {}')
    
    try:
        cfg = load_config(tmp_yaml)
        assert False, "Should have raised ConfigError"
    except ConfigError as e:
        assert 'taxonomy' in str(e).lower(), f"Error message should mention taxonomy: {e}"
    finally:
        if os.path.exists(tmp_yaml):
            os.unlink(tmp_yaml)


def test_species_md_has_headings():
    """Test that docs/SPEC.md has headings for sections 1 to 9."""
    spec_path = os.path.join(os.path.dirname(__file__), '..', '..', 'docs', 'SPEC.md')
    with open(spec_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    for i in range(1, 10):
        heading = f'## {i}.'
        assert heading in content, f"Missing heading {heading} in SPEC.md"