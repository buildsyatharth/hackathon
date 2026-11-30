"""Paths module for GrievanceIQ."""

import pathlib
from dataclasses import dataclass, field
from typing import FrozenSet


@dataclass(frozen=True)
class Paths:
    """Frozen dataclass of pathlib.Path for GrievanceIQ data directories."""

    data_dir: pathlib.Path
    raw_dir: pathlib.Path
    processed_dir: pathlib.Path
    cache_dir: pathlib.Path
    raw_complaints: pathlib.Path
    truth_labels: pathlib.Path
    ground_truth: pathlib.Path
    clean: pathlib.Path
    clean_report: pathlib.Path
    enriched: pathlib.Path
    enrich_report: pathlib.Path
    embeddings: pathlib.Path
    clusters: pathlib.Path
    cluster_summary: pathlib.Path
    flags: pathlib.Path
    patterns: pathlib.Path
    root_causes: pathlib.Path
    evaluation: pathlib.Path
    actions: pathlib.Path
    alerts: pathlib.Path
    simulation: pathlib.Path
    llm_cache_dir: pathlib.Path
    llm_stats: pathlib.Path

    def ensure_dirs(self) -> None:
        """Create all directories if they don't exist."""
        dir_attrs = {
            "data_dir", "raw_dir", "processed_dir", "cache_dir",
            "llm_cache_dir",
        }
        for attr in dir_attrs:
            path = getattr(self, attr)
            if isinstance(path, pathlib.Path):
                path.mkdir(parents=True, exist_ok=True)


def get_paths(cfg) -> Paths:
    """Create Paths object from config.

    Every data path comes from this function. Never hardcode data paths elsewhere.
    """
    domain = cfg.domain
    base = cfg.data_dir  # This will be data/<domain>

    return Paths(
        data_dir=base / domain,
        raw_dir=base / domain / 'raw',
        processed_dir=base / domain / 'processed',
        cache_dir=base / domain / 'cache',
        raw_complaints=base / domain / 'raw' / 'complaints.csv',
        truth_labels=base / domain / 'raw' / 'truth_labels.csv',
        ground_truth=base / domain / 'raw' / 'ground_truth.json',
        clean=base / domain / 'processed' / 'clean.csv',
        clean_report=base / domain / 'processed' / 'clean_report.json',
        enriched=base / domain / 'processed' / 'enriched.csv',
        enrich_report=base / domain / 'processed' / 'enrich_report.json',
        embeddings=base / domain / 'processed' / 'embeddings.npy',
        clusters=base / domain / 'processed' / 'clusters.csv',
        cluster_summary=base / domain / 'processed' / 'cluster_summary.json',
        flags=base / domain / 'processed' / 'flags.csv',
        patterns=base / domain / 'processed' / 'patterns.json',
        root_causes=base / domain / 'processed' / 'root_causes.json',
        evaluation=base / domain / 'processed' / 'evaluation.json',
        actions=base / domain / 'processed' / 'actions.json',
        alerts=base / domain / 'processed' / 'alerts.json',
        simulation=base / domain / 'processed' / 'simulation.json',
        llm_cache_dir=base / domain / 'cache' / 'llm',
        llm_stats=base / domain / 'cache' / 'llm_stats.json',
    )