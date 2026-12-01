"""Dataset generation entry point dispatching to domain synthetic generators."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from giq.config_loader import Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)


def generate_dataset(
    cfg: Config,
    n_rows: int | None = None,
    seed: int | None = None,
) -> Path:
    """Generate raw complaints, truth labels, and ground truth for cfg.domain.

    Dispatches dynamically via importlib to giq.data.synth_<cfg.domain>.
    Raises clear errors if the module or generate() function is missing.

    Args:
        cfg: Config object with domain, dataset settings, fields, roles, dimensions
        n_rows: Number of rows to generate (overrides cfg.dataset.n_rows)
        seed: Random seed (overrides cfg.dataset.seed)

    Returns:
        Path to the generated complaints.csv file
    """
    paths = get_paths(cfg)
    paths.ensure_dirs()

    module_name = f"giq.data.synth_{cfg.domain}"
    try:
        synth_mod = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        raise ImportError(
            f"Synthetic generator module '{module_name}' not found for domain '{cfg.domain}'."
        ) from exc

    if not hasattr(synth_mod, "generate"):
        raise AttributeError(
            f"Module '{module_name}' does not define 'generate(cfg, n_rows, seed)'"
        )

    complaints_df, truth_df, ground_truth = synth_mod.generate(
        cfg, n_rows=n_rows, seed=seed
    )

    write_csv(paths.raw_complaints, complaints_df.to_dict("records"))
    write_csv(paths.truth_labels, truth_df.to_dict("records"))
    write_json(paths.ground_truth, ground_truth)
    logger.info(
        "Wrote %d synthetic complaints to %s", len(complaints_df), paths.raw_complaints
    )
    return paths.raw_complaints


def run(
    cfg: Config,
    *,
    force: bool = False,
    limit: int | None = None,
    **_: Any,
) -> Path:
    """Pipeline entry point for generating synthetic raw data.

    Skips generation when complaints.csv already exists unless force=True.
    Resolves all paths via get_paths(cfg) and ensures directories exist.

    Args:
        cfg: Config object with domain, dataset settings, fields, roles, dimensions
        force: If True, regenerate even if complaints.csv already exists
        limit: Reserved for future use; currently not applied

    Returns:
        Path to the generated complaints.csv file
    """
    paths = get_paths(cfg)
    if paths.raw_complaints.exists() and not force:
        logger.info(
            "Skipping generate; %s already exists (use --force to regenerate)",
            paths.raw_complaints,
        )
        return paths.raw_complaints

    result = generate_dataset(cfg)
    logger.info("Generation complete: %s", result)
    return result