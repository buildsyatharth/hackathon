"""Data cleaner for GrievanceIQ Part 3."""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from giq.config_loader import Config, ConfigError
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)

# Regex patterns for text normalization
URL_PATTERN = re.compile(r'https?://\S+|www\.\S+')
EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
PHONE_PATTERN = re.compile(r'(?:\+91[\s-]?)?[6-9]\d{9}\b')
REPEATED_LETTERS_PATTERN = re.compile(r'(.)\1{2,}')


def _collapse_whitespace(text: Any) -> str:
    """Collapse multiple whitespace characters into single space."""
    if pd.isna(text):
        return ''
    text = str(text)
    return re.sub(r'\s+', ' ', text).strip()


def _nfkc_normalize(text: Any) -> str:
    """Apply NFKC Unicode normalization."""
    if pd.isna(text):
        return ''
    text = str(text)
    return unicodedata.normalize('NFKC', text)


def _html_unescape(text: Any) -> str:
    """Unescape HTML entities."""
    if pd.isna(text):
        return ''
    text = str(text)
    return html.unescape(text)


def _text_norm(text: Any) -> str:
    """Normalize text by replacing URLs, emails, phones, and collapsing repeated letters."""
    if pd.isna(text) or not str(text).strip():
        return ''

    text = str(text)

    # Replace URLs with [URL]
    text = URL_PATTERN.sub('[URL]', text)

    # Replace emails with [EMAIL]
    text = EMAIL_PATTERN.sub('[EMAIL]', text)

    # Replace phone numbers with [PHONE]
    text = PHONE_PATTERN.sub('[PHONE]', text)

    # Collapse repeated letters (3+ -> 2)
    text = REPEATED_LETTERS_PATTERN.sub(r'\1\1', text)

    return text


def _canonical_dimension_value(value: Any, dimension: str) -> str:
    """Canonicalize dimension values (strip, title case for known dimensions)."""
    if pd.isna(value) or not str(value).strip():
        return 'N/A'

    value = str(value).strip()

    # For channel, normalize to lowercase + strip so "social media", "Social Media",
    # "SOCIAL MEDIA" and " social media " all count as a single value.
    if dimension == 'channel':
        return value.lower().strip()

    # For other dimensions, strip and return
    return value


def _map_status_group(status: Any, status_values: dict) -> str:
    """Map raw status to status_group (open|closed|reopened)."""
    if pd.isna(status) or not str(status).strip():
        return 'N/A'

    status = str(status).strip()
    for group, values in status_values.items():
        if status in values:
            return group
    return 'N/A'


def _parse_datetime(dt_str: Any) -> datetime | None:
    """Parse ISO format datetime string."""
    if pd.isna(dt_str) or not str(dt_str).strip():
        return None
    try:
        # Handle both with and without T23:59:59
        dt_str = str(dt_str).replace('T23:59:59', '')
        return datetime.fromisoformat(dt_str)
    except (ValueError, AttributeError):
        return None


def _week_start_monday(dt: datetime) -> str:
    """Get Monday of the week as YYYY-MM-DD."""
    # weekday() returns 0=Monday, 6=Sunday
    days_since_monday = dt.weekday()
    monday = dt - pd.Timedelta(days=days_since_monday)
    return monday.date().isoformat()


def clean(cfg: Config, df: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Clean raw complaints data.

    Applies:
    - Whitespace collapse, NFKC, HTML unescape
    - text_norm (URLs, emails, phones, repeated letters)
    - Canonical dimension values
    - Status mapping to status_group
    - Drop empty text and duplicate complaint_ids
    - Merge double submissions within 15 minutes
    - Add created_date, week_start (Monday), resolution_hours

    Args:
        cfg: Config object
        df: Optional DataFrame to clean (if None, loads from raw)

    Returns:
        Tuple of (cleaned DataFrame, report dict)
    """
    paths = get_paths(cfg)

    if df is None:
        df = pd.read_csv(paths.raw_complaints, dtype=str, keep_default_na=False, encoding='utf-8')

    original_count = len(df)
    report = {
        'input_rows': original_count,
        'dropped_empty_text': 0,
        'dropped_duplicate_ids': 0,
        'merged_double_submissions': 0,
        'output_rows': 0,
    }

    # 0. Defensive: fill NaN in all text columns with "" and cast to str.
    #    Normalize numeric columns safely so NaN floats never reach string checks.
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            df[col] = pd.to_numeric(df[col], errors='coerce')
        else:
            df[col] = df[col].fillna('').astype(str)

    # 1. Whitespace collapse, NFKC, HTML unescape on complaint_text
    text_col = cfg.role('text')
    if text_col in df.columns:
        df[text_col] = df[text_col].apply(_html_unescape)
        df[text_col] = df[text_col].apply(_nfkc_normalize)
        df[text_col] = df[text_col].apply(_collapse_whitespace)

    # 2. text_norm on complaint_text (create new column)
    df['text_norm'] = df[text_col].apply(_text_norm)

    # 3. Canonical dimension values
    for dim in cfg.dimensions:
        if dim in df.columns:
            df[dim] = df[dim].apply(lambda v: _canonical_dimension_value(v, dim))

    # 4. Status mapping to status_group
    status_col = cfg.role('status')
    if status_col in df.columns:
        df['status_group'] = df[status_col].apply(
            lambda s: _map_status_group(s, cfg.status_values)
        )

    # 5. Drop rows with empty complaint_text
    before_empty = len(df)
    df = df[df[text_col].str.strip() != ''].copy()
    report['dropped_empty_text'] = before_empty - len(df)

    # 6. Drop duplicate complaint_ids (keep first)
    id_col = cfg.role('id')
    before_dup = len(df)
    df = df.drop_duplicates(subset=[id_col], keep='first')
    report['dropped_duplicate_ids'] = before_dup - len(df)

    # 7. Merge double submissions within 15 minutes (same customer, same text_norm)
    ts_col = cfg.role('timestamp')
    cust_col = cfg.role('customer')

    if ts_col in df.columns and cust_col in df.columns:
        df[ts_col] = pd.to_datetime(df[ts_col], errors='coerce')
        df = df.sort_values([cust_col, ts_col])

        # Find consecutive rows from same customer with same text_norm within 15 min
        df['_time_diff'] = df.groupby(cust_col)[ts_col].diff().dt.total_seconds()
        df['_text_same'] = df.groupby(cust_col)['text_norm'].transform(
            lambda x: x == x.shift(1)
        )

        # Mark rows to merge (keep first, drop subsequent within 15 min with same text)
        to_merge = df[
            (df['_time_diff'] > 0) &
            (df['_time_diff'] <= 900) &  # 15 minutes = 900 seconds
            (df['_text_same'])
        ].index

        report['merged_double_submissions'] = len(to_merge)
        df = df.drop(index=to_merge).copy()
        df = df.drop(columns=['_time_diff', '_text_same'])

    # 8. Add created_date, week_start, resolution_hours
    if ts_col in df.columns:
        df['created_date'] = pd.to_datetime(df[ts_col], errors='coerce').dt.date.astype(str)

    df['week_start'] = pd.to_datetime(df[ts_col], errors='coerce').apply(
        lambda x: _week_start_monday(x) if pd.notna(x) else 'N/A'
    )

    resolved_col = cfg.role('resolved_at')
    if ts_col in df.columns and resolved_col in df.columns:
        created_dt = pd.to_datetime(df[ts_col], errors='coerce')
        resolved_dt = pd.to_datetime(df[resolved_col], errors='coerce')
        diff_hours = (resolved_dt - created_dt).dt.total_seconds() / 3600
        df['resolution_hours'] = diff_hours.where(diff_hours >= 0, pd.NA)
    else:
        df['resolution_hours'] = pd.NA

    # Ensure all config fields are present plus new columns
    expected_cols = cfg.field_names + ['text_norm', 'status_group', 'created_date', 'week_start', 'resolution_hours']
    for col in expected_cols:
        if col not in df.columns:
            df[col] = 'N/A'

    # Sort by complaint_id ascending
    df = df.sort_values(id_col).reset_index(drop=True)

    report['output_rows'] = len(df)

    # Write outputs
    write_csv(paths.clean, df.to_dict('records'))
    write_json(paths.clean_report, report)

    logger.info(
        "Cleaned %d -> %d rows (dropped %d empty text, %d duplicate IDs, merged %d double submissions)",
        original_count, report['output_rows'],
        report['dropped_empty_text'], report['dropped_duplicate_ids'],
        report['merged_double_submissions']
    )

    return df, report


def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    """Pipeline entry point for cleaning data.

    Args:
        cfg: Config object
        force: If True, re-run cleaning even if clean.csv exists
        limit: Reserved for future use

    Returns:
        Path to clean.csv
    """
    paths = get_paths(cfg)

    if paths.clean.exists() and not force:
        logger.info("Skipping clean; %s already exists (use --force to re-run)", paths.clean)
        return paths.clean

    df, _ = clean(cfg)
    logger.info("Cleaning complete: %s", paths.clean)
    return paths.clean