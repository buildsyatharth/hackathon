"""Test that the pipeline handles NaN, empty cells, and missing values without crashing."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline.run import run_pipeline


def _make_nan_df() -> pd.DataFrame:
    """Build a DataFrame with NaN values, empty cells, and missing values."""
    return pd.DataFrame([
        {
            "complaint_id": "CMP-001",
            "created_at": "2026-11-01T09:00:00",
            "customer_id": "CUST-001",
            "circle": "Delhi",
            "tower_id": "DT-0101",
            "plan": "Unlimited 5G",
            "channel": "App",
            "agent_id": "AGT-001",
            "vendor": "Vendor_X",
            "billing_release": "R5.0",
            "complaint_text": "Internet speed is very slow",
            "status": "Open",
            "resolved_at": "",
            "resolution_note": "",
        },
        {
            "complaint_id": "CMP-002",
            "created_at": "2026-11-01T10:00:00",
            "customer_id": "CUST-002",
            "circle": np.nan,
            "tower_id": np.nan,
            "plan": np.nan,
            "channel": np.nan,
            "agent_id": np.nan,
            "vendor": np.nan,
            "billing_release": np.nan,
            "complaint_text": "Call drops repeatedly",
            "status": "Open",
            "resolved_at": np.nan,
            "resolution_note": np.nan,
        },
        {
            "complaint_id": "CMP-003",
            "created_at": "2026-11-01T11:00:00",
            "customer_id": "CUST-003",
            "circle": "Mumbai",
            "tower_id": "",
            "plan": "",
            "channel": "",
            "agent_id": "",
            "vendor": "",
            "billing_release": "",
            "complaint_text": "",
            "status": "",
            "resolved_at": "",
            "resolution_note": "",
        },
        {
            "complaint_id": "CMP-004",
            "created_at": "2026-11-02T08:00:00",
            "customer_id": "CUST-004",
            "circle": "Chennai",
            "tower_id": "CT-0401",
            "plan": "Postpaid 799",
            "channel": "Website",
            "agent_id": "AGT-003",
            "vendor": "Vendor_Y",
            "billing_release": "R5.0",
            "complaint_text": "Wrong charge on bill",
            "status": "Closed",
            "resolved_at": "2026-11-02T09:00:00",
            "resolution_note": "Refund processed",
        },
    ])


def test_pipeline_handles_nan_and_missing_values():
    """Pipeline must not crash on NaN floats, empty strings, or missing columns."""
    df = _make_nan_df()

    # Verify NaN is actually present before cleaning
    assert df.isna().any().any(), "Test fixture should contain NaN values"

    # This should not raise AttributeError: 'float' object has no attribute 'strip'
    result = run_pipeline(df)

    # Pipeline must complete all stages
    assert result is not None
    assert result.clean is not None
    assert result.enriched is not None
    assert result.clusters is not None
    assert result.cluster_summary is not None
    assert result.root_causes is not None
    assert result.actions is not None

    # At least one valid row should survive (the rows with actual text)
    assert len(result.clean) >= 1, "At least one row with text should survive cleaning"

    # No NaN should remain in text columns after cleaning
    text_col = result.cfg.role("text")
    assert text_col in result.clean.columns
    assert result.clean[text_col].notna().all(), "No NaN should remain in text column"

    # All dimension columns should have values (no NaN)
    for dim in result.cfg.dimensions:
        if dim in result.clean.columns:
            assert result.clean[dim].notna().all(), f"No NaN should remain in dimension '{dim}'"

    print(f"\nPipeline succeeded with NaN input: {len(result.clean)} rows, "
          f"{result.cluster_summary['meta']['n_clusters']} clusters, "
          f"{len(result.actions)} actions")