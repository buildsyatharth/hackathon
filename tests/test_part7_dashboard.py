"""Tests for Part 7: light dashboard data access and KPIs."""
from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.data_access import load_csv, load_json

CLEAN = "data/telecom/processed/clean.csv"
ROOT = "data/telecom/processed/root_causes.json"
SIM = "data/telecom/processed/simulation.json"
MISSING = "data/telecom/processed/does_not_exist.bin"


def test_app_files_exist():
    assert Path("app/data_access.py").exists()
    assert Path("app/streamlit_app.py").exists()


def test_app_files_compile():
    for name in ["app/data_access.py", "app/streamlit_app.py"]:
        py_compile.compile(name, doraise=True)


def test_load_missing_csv_returns_none():
    assert load_csv(MISSING) is None


def test_load_missing_json_returns_none():
    assert load_json("data/telecom/processed/does_not_exist.json") is None


def test_clean_loads():
    df = load_csv(CLEAN)
    assert df is not None and len(df) > 0


def test_root_causes_sorted_desc():
    rc = load_json(ROOT)
    assert len(rc) > 0
    scores = [r["systemic_score"] for r in rc]
    assert scores == sorted(scores, reverse=True)


def test_simulation_has_all_scenario():
    sim = load_json(SIM)
    assert sim is not None
    assert any(s.get("name") == "all" for s in sim.get("scenarios", []))