"""Data loader for GrievanceIQ Part 3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from giq.config_loader import Config, ConfigError
from giq.paths import get_paths


def load_raw(cfg: Config) -> pd.DataFrame:
    """Load raw complaints CSV with strict dtype handling.

    Reads raw/complaints.csv with dtype=str and keep_default_na=False.
    Validates that all required columns from config are present.

    Args:
        cfg: Config object with field definitions and roles

    Returns:
        DataFrame with raw complaints data

    Raises:
        ConfigError: If required columns are missing from the CSV
    """
    paths = get_paths(cfg)
    raw_file = paths.raw_complaints

    if not raw_file.exists():
        raise ConfigError(f"Raw complaints file not found: {raw_file}")

    # Read with dtype=str and keep_default_na=False to preserve empty strings
    df = pd.read_csv(
        raw_file,
        dtype=str,
        keep_default_na=False,
        encoding='utf-8'
    )

    # Validate required columns from config fields
    required_columns = cfg.field_names
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ConfigError(f"Missing required columns in raw CSV: {', '.join(missing)}")

    return df


def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    """Pipeline entry point for loading raw data.

    Args:
        cfg: Config object
        force: Not used for loading (always loads)
        limit: Reserved for future use

    Returns:
        Path to raw complaints CSV
    """
    paths = get_paths(cfg)
    _ = load_raw(cfg)  # Validates the file exists and has correct columns
    return paths.raw_complaints