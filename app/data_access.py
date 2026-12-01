"""Cached readers for processed GrievanceIQ files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st


def _mtime(path: str | Path) -> float:
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return 0.0


@st.cache_data(show_spinner=False, ttl=300)
def load_csv(path: str, _file_mtime: float | None = None) -> pd.DataFrame | None:
    """Load a processed CSV, cache keyed on file modification time."""
    if _file_mtime is None:
        _file_mtime = _mtime(path)
    p = Path(path)
    if not p.exists():
        st.info(f"Missing processed file: {p.name}")
        return None
    try:
        return pd.read_csv(p)
    except Exception as exc:  # never crash the dashboard
        st.info(f"Could not read {p.name}: {exc}")
        return None
@st.cache_data(show_spinner=False, ttl=300)
def load_json(path: str, _file_mtime: float | None = None) -> Any:
    """Load a processed JSON, cache keyed on file modification time."""
    if _file_mtime is None:
        _file_mtime = _mtime(path)
    p = Path(path)
    if not p.exists():
        st.info(f"Missing processed file: {p.name}")
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        st.info(f"Could not read {p.name}: {exc}")
        return None




