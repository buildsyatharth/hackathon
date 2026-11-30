"""Tests for GrievanceIQ Part 4 (embeddings, clustering, pattern detection)."""

import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from giq.config_loader import load_config
from giq.paths import get_paths


CONFIG_PATH = os.path.join(os.path.dirname(__file__), '..', 'config', 'telecom.yaml')


@pytest.fixture
def cfg():
    return load_config(CONFIG_PATH)


@pytest.fixture
def paths(cfg):
    return get_paths(cfg)


def test_embeddings_npy_exists(paths):
    """Test that embeddings.npy exists and has valid shape."""
    assert paths.embeddings.exists(), f"embeddings.npy not found at {paths.embeddings}"
    emb = np.load(paths.embeddings)
    assert isinstance(emb, np.ndarray), "embeddings should be a numpy array"
    assert emb.ndim == 2, f"embeddings should be 2D, got {emb.ndim}D"
    assert emb.shape[0] > 0, "embeddings should have at least 1 row"
    assert emb.shape[1] > 0, "embeddings should have at least 1 column"


def test_embeddings_float32(paths):
    """Test that embeddings are float32."""
    emb = np.load(paths.embeddings)
    assert emb.dtype == np.float32, f"Expected float32, got {emb.dtype}"


def test_clusters_csv_exists_and_columns(paths):
    """Test that clusters.csv exists and has expected columns."""
    assert paths.clusters.exists(), f"clusters.csv not found at {paths.clusters}"
    df = pd.read_csv(paths.clusters, dtype=str, keep_default_na=False)
    expected_cols = ['complaint_id', 'cluster_id', 'x', 'y', 'membership_prob']
    missing = [c for c in expected_cols if c not in df.columns]
    assert not missing, f"Missing columns: {missing}"


def test_all_rows_have_cluster_id(paths):
    """Test that ALL df rows have a cluster ID (row-mapping fix)."""
    cfg = load_config(CONFIG_PATH)
    enriched_df = pd.read_csv(cfg.paths.enriched if hasattr(cfg, 'paths') else paths.enriched,
                              dtype=str, keep_default_na=False)
    cluster_df = pd.read_csv(paths.clusters, dtype=str, keep_default_na=False)
    # All enriched rows should appear in clusters
    assert len(cluster_df) == len(enriched_df), \
        f"clusters.csv has {len(cluster_df)} rows but enriched.csv has {len(enriched_df)} rows"
    # All complaint_ids should match
    enriched_ids = set(enriched_df['complaint_id'])
    cluster_ids = set(cluster_df['complaint_id'])
    missing_ids = enriched_ids - cluster_ids
    assert not missing_ids, f"Missing cluster IDs for {len(missing_ids)} complaint_ids"


def test_noise_share_under_30(paths):
    """Test that noise share is <= 30% (spec requirement)."""
    cluster_df = pd.read_csv(paths.clusters, dtype=str, keep_default_na=False)
    cluster_df['cluster_id'] = pd.to_numeric(cluster_df['cluster_id'], errors='coerce')
    n_noise = int((cluster_df['cluster_id'] == -1).sum())
    noise_share = n_noise / len(cluster_df) if len(cluster_df) > 0 else 1.0
    assert noise_share <= 0.30, f"Noise share {noise_share:.2%} exceeds 30% limit"


def test_cluster_ids_contiguous(paths):
    """Test that cluster IDs are contiguous 0..k-1 (-1 = noise)."""
    cluster_df = pd.read_csv(paths.clusters, dtype=str, keep_default_na=False)
    cluster_df['cluster_id'] = pd.to_numeric(cluster_df['cluster_id'], errors='coerce')
    non_noise = cluster_df[cluster_df['cluster_id'] != -1]['cluster_id'].unique()
    if len(non_noise) > 0:
        expected = set(range(int(non_noise.min()), int(non_noise.max()) + 1))
        actual = set(int(c) for c in non_noise)
        assert actual == expected, f"Cluster IDs not contiguous: missing={expected - actual}"


def test_patterns_json_exists(paths):
    """Test that patterns.json exists and has expected structure."""
    assert paths.patterns.exists(), f"patterns.json not found at {paths.patterns}"
    patterns = json.loads(paths.patterns.read_text(encoding='utf-8'))
    assert isinstance(patterns, dict), "patterns.json should be a dict"
    # Should have hotspots or patterns key
    assert 'hotspots' in patterns or 'patterns' in patterns or len(patterns) > 0


def test_flags_csv_exists(paths):
    """Test that flags.csv exists and has expected columns."""
    assert paths.flags.exists(), f"flags.csv not found at {paths.flags}"
    df = pd.read_csv(paths.flags, dtype=str, keep_default_na=False)
    assert len(df) > 0, "flags.csv should have at least 1 row"
    assert 'complaint_id' in df.columns, "flags.csv should have complaint_id column"


def test_cluster_summary_meta(paths):
    """Test that cluster_summary.json has meta with n_clusters, noise_share, silhouette."""
    assert paths.cluster_summary.exists(), f"cluster_summary.json not found at {paths.cluster_summary}"
    summary = json.loads(paths.cluster_summary.read_text(encoding='utf-8'))
    assert 'meta' in summary, "cluster_summary should have 'meta' key"
    meta = summary['meta']
    assert 'n_clusters' in meta, "meta should have 'n_clusters'"
    assert 'noise_share' in meta, "meta should have 'noise_share'"
    assert meta['noise_share'] <= 0.30, f"Noise share {meta['noise_share']} exceeds 30%"