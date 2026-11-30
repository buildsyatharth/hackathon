"""Verification script for GrievanceIQ Part 3 (load, clean, enrich complaints)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from giq.data.loader import load_raw
from giq.llm.client import LLMClient
from giq.paths import get_paths
from scripts._verify_lib import Checker, config_from_args, run_pytest


def main() -> int:
    """Execute Part 3 checks and pytest suite."""
    cfg, _ = config_from_args()
    paths = get_paths(cfg)

    from scripts._verify_lib import ensure_step
    ensure_step(cfg, "generate")
    ensure_step(cfg, "clean")

    chk = Checker()

    try:
        raw_df = load_raw(cfg)
        chk.check("load_raw returns DataFrame", isinstance(raw_df, pd.DataFrame))
        chk.check("raw row count > 0", len(raw_df) > 0)
    except Exception as e:
        chk.check("load_raw returns DataFrame", False, str(e))
        raw_df = pd.read_csv(paths.raw_complaints, dtype=str, keep_default_na=False)

    clean_path = paths.clean
    clean_report_path = paths.clean_report

    chk.check("clean.csv exists", clean_path.exists())
    chk.check("clean_report.json exists", clean_report_path.exists())

    if not clean_path.exists():
        return chk.finish()

    clean_df = pd.read_csv(clean_path, dtype=str, keep_default_na=False)
    clean_report = json.loads(clean_report_path.read_text(encoding="utf-8"))

    expected_cols = cfg.field_names + [
        "text_norm", "status_group", "created_date", "week_start", "resolution_hours",
    ]
    missing_cols = [c for c in expected_cols if c not in clean_df.columns]
    chk.check("clean.csv has all expected columns", len(missing_cols) == 0, str(missing_cols))

    first_cols = list(clean_df.columns[: len(cfg.field_names)])
    chk.check("config fields appear first", first_cols == cfg.field_names, str(first_cols))

    n_raw = len(raw_df)
    n_clean = len(clean_df)
    chk.check("clean row count <= raw row count", n_clean <= n_raw, f"raw={n_raw}, clean={n_clean}")
    chk.check("clean_report output_rows matches", clean_report.get("output_rows") == n_clean)

    text_col = cfg.role("text")
    empty_texts = clean_df[clean_df[text_col].str.strip() == ""]
    chk.check("no empty complaint_text", len(empty_texts) == 0, f"found {len(empty_texts)}")

    empty_norm = clean_df[clean_df["text_norm"].str.strip() == ""]
    chk.check("no empty text_norm", len(empty_norm) == 0, f"found {len(empty_norm)}")

    truth_path = paths.truth_labels
    if truth_path.exists():
        truth_df = pd.read_csv(truth_path, dtype=str, keep_default_na=False)
        dup_removal_rate = (n_raw - n_clean) / max(1, n_raw)
        chk.check("some duplicates removed", dup_removal_rate > 0, f"removed={n_raw - n_clean}")

        id_col = cfg.role("id")
        dup_ids = clean_df[clean_df.duplicated(subset=[id_col], keep=False)]
        chk.check("no duplicate complaint_ids", len(dup_ids) == 0, f"found {len(dup_ids)}")

    valid_groups = {"open", "closed", "reopened", "N/A"}
    actual_groups = set(clean_df["status_group"].unique())
    chk.check("status_group values valid", actual_groups.issubset(valid_groups), str(actual_groups))

    from datetime import datetime
    bad_week = 0
    for ws in clean_df["week_start"]:
        if ws == "N/A":
            continue
        try:
            d = datetime.fromisoformat(ws)
            if d.weekday() != 0:
                bad_week += 1
        except ValueError:
            bad_week += 1
    chk.check("all week_start are Mondays", bad_week == 0, f"bad={bad_week}")

    chk.check("resolution_hours column exists", "resolution_hours" in clean_df.columns)
    if "resolution_hours" in clean_df.columns:
        rh = pd.to_numeric(clean_df["resolution_hours"], errors="coerce")
        neg_count = (rh < 0).sum()
        chk.check("no negative resolution_hours", neg_count == 0, f"found {neg_count}")

    ensure_step(cfg, "enrich")
    enriched_path = paths.enriched
    enrich_report_path = paths.enrich_report

    chk.check("enriched.csv exists", enriched_path.exists())
    chk.check("enrich_report.json exists", enrich_report_path.exists())

    if enriched_path.exists():
        enriched_df = pd.read_csv(enriched_path, dtype=str, keep_default_na=False)

        required_enrich_cols = ["category", "severity", "sentiment", "language", "repeat_language", "implied_issue", "enrich_source"]
        missing_enrich = [c for c in required_enrich_cols if c not in enriched_df.columns]
        chk.check("enriched.csv has all enrichment columns", len(missing_enrich) == 0, str(missing_enrich))

        valid_categories = {c["id"] for c in cfg.taxonomy["categories"]}
        actual_categories = set(enriched_df["category"].unique())
        invalid_cats = actual_categories - valid_categories
        chk.check("all categories valid", len(invalid_cats) == 0, str(invalid_cats))

        sev = pd.to_numeric(enriched_df["severity"], errors="coerce")
        bad_sev = ((sev < 1) | (sev > 5)).sum()
        chk.check("all severity in 1-5", bad_sev == 0, f"bad={bad_sev}")

        sent = pd.to_numeric(enriched_df["sentiment"], errors="coerce")
        bad_sent = ((sent < -1) | (sent > 1)).sum()
        chk.check("all sentiment in -1..1", bad_sent == 0, f"bad={bad_sent}")

        valid_langs = {"en", "hi", "hinglish"}
        actual_langs = set(enriched_df["language"].unique())
        invalid_langs = actual_langs - valid_langs
        chk.check("all language valid", len(invalid_langs) == 0, str(invalid_langs))

        valid_sources = {"llm", "rules"}
        actual_sources = set(enriched_df["enrich_source"].unique())
        invalid_sources = actual_sources - valid_sources
        chk.check("all enrich_source valid", len(invalid_sources) == 0, str(invalid_sources))

        if truth_path.exists():
            merged = enriched_df.merge(truth_df, on="complaint_id", how="inner")
            if len(merged) > 0:
                correct = (merged["category"] == merged["true_category"]).sum()
                accuracy = correct / len(merged)
                chk.check(
                    f"rules category accuracy >= 0.70 (got {accuracy:.2f})",
                    accuracy >= 0.70,
                    f"correct={correct}, total={len(merged)}, acc={accuracy:.2f}",
                )

    client = LLMClient.from_env(cfg)
    chk.check("LLM client created", client is not None)
    chk.check("LLM provider is mock", client.provider_name == "mock", client.provider_name)
    result = client.complete_json("Classify this", "Test complaint about network")
    chk.check("LLM mock returns dict", isinstance(result, dict))
    if isinstance(result, dict):
        chk.check("LLM mock has category", "category" in result)
        chk.check("LLM mock has severity", "severity" in result)
    stats = client.stats()
    chk.check("LLM stats available", isinstance(stats, dict) and "total_calls" in stats)

    pytest_code = run_pytest("tests/test_part3.py")
    chk.check("pytest tests/test_part3.py passed", pytest_code == 0, f"exit={pytest_code}")

    return chk.finish()


if __name__ == "__main__":
    raise SystemExit(main())