"""Verification script for GrievanceIQ Part 4 (embeddings, clustering, pattern detection)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from giq.paths import get_paths
from scripts._verify_lib import Checker, config_from_args, run_pytest


def main() -> int:
    """Execute Part 4 checks and pytest suite."""
    cfg, _ = config_from_args()
    paths = get_paths(cfg)

    from scripts._verify_lib import ensure_step
    ensure_step(cfg, "cluster")
    ensure_step(cfg, "patterns")

    chk = Checker()

    # --- Embeddings checks ---
    emb_path = paths.embeddings
    chk.check("embeddings.npy exists", emb_path.exists())

    if emb_path.exists():
        emb = np.load(emb_path)
        chk.check("embeddings is 2D numpy array", isinstance(emb, np.ndarray) and emb.ndim == 2,
                  f"got {type(emb)} ndim={emb.ndim if isinstance(emb, np.ndarray) else 'N/A'}")
        chk.check("embeddings has rows and cols", emb.shape[0] > 0 and emb.shape[1] > 0,
                  f"shape={emb.shape}")
        chk.check("embeddings dtype is float32", emb.dtype == np.float32, f"got {emb.dtype}")

    # --- Clusters checks ---
    clusters_path = paths.clusters
    cluster_summary_path = paths.cluster_summary
    chk.check("clusters.csv exists", clusters_path.exists())
    chk.check("cluster_summary.json exists", cluster_summary_path.exists())

    if clusters_path.exists():
        clusters_df = pd.read_csv(clusters_path, dtype=str, keep_default_na=False)
        expected_cols = ['complaint_id', 'cluster_id', 'x', 'y', 'membership_prob']
        missing_cols = [c for c in expected_cols if c not in clusters_df.columns]
        chk.check("clusters.csv has all expected columns", len(missing_cols) == 0,
                  str(missing_cols))

        # All complaint_ids present
        enriched_path = paths.enriched
        if enriched_path.exists():
            enriched_df = pd.read_csv(enriched_path, dtype=str, keep_default_na=False)
            enriched_ids = set(enriched_df['complaint_id'])
            cluster_ids = set(clusters_df['complaint_id'])
            missing_ids = enriched_ids - cluster_ids
            chk.check("all enriched rows have cluster ID", len(missing_ids) == 0,
                      f"missing {len(missing_ids)} IDs")

        # Cluster IDs are contiguous
        clusters_df['cluster_id'] = pd.to_numeric(clusters_df['cluster_id'], errors='coerce')
        non_noise = clusters_df[clusters_df['cluster_id'] != -1]['cluster_id'].unique()
        if len(non_noise) > 0:
            expected = set(range(int(non_noise.min()), int(non_noise.max()) + 1))
            actual = set(int(c) for c in non_noise)
            chk.check("cluster IDs are contiguous", actual == expected,
                      f"missing={expected - actual}")

    # --- Noise share check ---
    if clusters_path.exists():
        clusters_df['cluster_id'] = pd.to_numeric(clusters_df['cluster_id'], errors='coerce')
        n_noise = int((clusters_df['cluster_id'] == -1).sum())
        noise_share = n_noise / len(clusters_df) if len(clusters_df) > 0 else 1.0
        chk.check("noise share <= 30%", noise_share <= 0.30,
                  f"noise_share={noise_share:.2%}")

    # --- Cluster summary checks ---
    if cluster_summary_path.exists():
        summary = json.loads(cluster_summary_path.read_text(encoding="utf-8"))
        chk.check("cluster_summary has meta", "meta" in summary)
        if "meta" in summary:
            meta = summary["meta"]
            chk.check("meta has n_clusters", "n_clusters" in meta)
            chk.check("meta has noise_share", "noise_share" in meta)
            chk.check("meta noise_share <= 0.30", meta.get("noise_share", 1.0) <= 0.30,
                      f"noise_share={meta.get('noise_share')}")

    # --- Patterns checks ---
    patterns_path = paths.patterns
    flags_path = paths.flags
    chk.check("patterns.json exists", patterns_path.exists())
    chk.check("flags.csv exists", flags_path.exists())

    if patterns_path.exists():
        patterns = json.loads(patterns_path.read_text(encoding="utf-8"))
        chk.check("patterns.json is dict", isinstance(patterns, dict))
        chk.check("patterns.json non-empty", len(patterns) > 0)

    if flags_path.exists():
        flags_df = pd.read_csv(flags_path, dtype=str, keep_default_na=False)
        chk.check("flags.csv has rows", len(flags_df) > 0)
        chk.check("flags.csv has complaint_id", "complaint_id" in flags_df.columns)

    # --- Run pytest ---
    pytest_code = run_pytest("tests/test_part4.py")
    chk.check("pytest tests/test_part4.py passed", pytest_code == 0, f"exit={pytest_code}")

    return chk.finish()


if __name__ == "__main__":
    raise SystemExit(main())