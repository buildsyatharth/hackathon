"""Verification library for GrievanceIQ."""

import subprocess
import sys
import os
import re
from pathlib import Path
from typing import List, Optional, Tuple


class Checker:
    """Checker class that prints PASS/FAIL lines and exits 1 on any failure."""

    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.details = []

    def check(self, name: str, ok: bool, detail: str = '') -> None:
        """Check a condition and print PASS/FAIL.

        Args:
            name: Name of the check
            ok: Whether the check passed
            detail: Additional detail string
        """
        if ok:
            line = f"PASS: {name}"
            self.passed += 1
        else:
            line = f"FAIL: {name}"
            if detail:
                line += f" - {detail}"
            self.failed += 1
            self.details.append(f"{name}: {detail}")
        print(line)

    def finish(self) -> None:
        """Print summary and exit 1 on any failure."""
        print(f"\n=== Summary: {self.passed} passed, {self.failed} failed ===")
        if self.details:
            print("Details:")
            for d in self.details:
                print(f"  - {d}")

        if self.failed > 0:
            print("FAILED: some checks failed")
            sys.exit(1)
        else:
            print("ALL CHECKS PASSED")


def config_from_args(args_list: Optional[List[str]] = None):
    """Parse --config argument, default to config/telecom.yaml.

    Returns:
        Tuple of (cfg object, repo_root Path)
    """
    import argparse

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--config', type=str, default=None,
                        help='Path to config file')
    parsed, _ = parser.parse_known_args(args_list)

    # Determine config path
    cfg_path = 'config/telecom.yaml'
    if parsed.config:
        cfg_path = parsed.config

    # Insert repo root in sys.path
    repo_root = Path(__file__).parent.parent.parent.resolve()
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    # Load config
    from giq.config_loader import load_config
    cfg = load_config(cfg_path)

    return cfg, repo_root


def scan_domain_leakage(root: str = '.') -> List[str]:
    """Scan Python files for forbidden domain words.

    Forbidden words (case-insensitive): telecom, tower, prepaid, postpaid, gst,
    recharge, sim card, mnp, roaming

    Scans giq/**/*.py and app/**/*.py except giq/data/synth_*.py

    Returns:
        List of offending file paths
    """
    forbidden = [
        'telecom', 'tower', 'prepaid', 'postpaid', 'gst',
        'recharge', 'sim card', 'mnp', 'roaming'
    ]

    root_path = Path(root)
    offenders = []

    # Scan giq/**/*.py
    giq_dir = root_path / 'giq'
    if giq_dir.exists():
        for py_file in giq_dir.rglob('*.py'):
            # Skip synth files
            if py_file.name.startswith('synth_') and py_file.suffix == '.py':
                continue

            try:
                content = py_file.read_text(encoding='utf-8').lower()
                for word in forbidden:
                    # Handle multi-word phrases
                    if ' ' in word:
                        if word in content:
                            offenders.append(str(py_file))
                            break
                    else:
                        if word in content:
                            offenders.append(str(py_file))
                            break
            except Exception:
                pass

    # Scan app/**/*.py
    app_dir = root_path / 'app'
    if app_dir.exists():
        for py_file in app_dir.rglob('*.py'):
            # Skip synth files
            if py_file.name.startswith('synth_') and py_file.suffix == '.py':
                continue

            try:
                content = py_file.read_text(encoding='utf-8').lower()
                for word in forbidden:
                    # Handle multi-word phrases
                    if ' ' in word:
                        if word in content:
                            offenders.append(str(py_file))
                            break
                    else:
                        if word in content:
                            offenders.append(str(py_file))
                            break
            except Exception:
                pass

    return offenders


def run_pytest(pattern: str) -> int:
    """Run pytest on matching test files and return exit code."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", pattern, "-v"],
        capture_output=True,
        text=True,
    )
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode


def ensure_step(cfg, step: str) -> bool:
    """Run pipeline step and check if output file exists.

    Args:
        cfg: Config object
        step: Step name

    Returns:
        True if the step's output file exists, False otherwise
    """
    from giq.paths import get_paths
    paths = get_paths(cfg)

    # Determine output file based on step
    step_files = {
        'generate': paths.raw_complaints,
        'clean': paths.clean,
        'enrich': paths.enriched,
        'cluster': paths.clusters,
        'patterns': paths.patterns,
        'rootcause': paths.root_causes,
        'evaluate': paths.evaluation,
        'prevention': paths.actions,
        'simulate': paths.simulation,
    }
import pandas as pd


def check_pattern_counts(truth_df: pd.DataFrame, cfg) -> bool:
    """Check that each pattern's ticket count is within +-15% of expected."""
    import json
    from giq.paths import get_paths
    paths = get_paths(cfg)
    if not paths.ground_truth.exists():
        return False
    with open(paths.ground_truth, "r", encoding="utf-8") as f:
        gt = json.load(f)
    expected_counts = {item["pattern_id"]: item["expected_count"] for item in gt if item["kind"] == "planted"}
    for pid, exp_cnt in expected_counts.items():
        actual = int((truth_df["pattern_id"] == pid).sum())
        lo = exp_cnt * 0.85
        hi = exp_cnt * 1.15
        if not (lo <= actual <= hi):
            return False
    return True


def check_p1_repeat(complaints_df: pd.DataFrame, truth_df: pd.DataFrame) -> bool:
    """Check that P1 tickets have repeat tickets within 30 days (>=40%)."""
    merged = complaints_df.merge(truth_df, on="complaint_id", how="inner")
    p1_rows = merged[merged["pattern_id"] == "P1_TOWER_FAULT"]
    if len(p1_rows) == 0:
        return False
    p1_repeat_hits = 0
    p1_sorted = p1_rows.sort_values("created_at")
    p1_dt = pd.to_datetime(p1_sorted["created_at"], errors="coerce")
    for idx_i, (row_i, dt_i) in enumerate(zip(p1_sorted.itertuples(), p1_dt)):
        later = p1_sorted.iloc[idx_i + 1:]
        later_dt = p1_dt.iloc[idx_i + 1:]
        matches = later[
            (later["customer_id"] == row_i.customer_id)
            & (later["true_category"] == row_i.true_category)
            & ((later_dt - dt_i).dt.total_seconds() > 0)
            & ((later_dt - dt_i).dt.total_seconds() <= 30 * 86400)
        ]
        if len(matches) > 0:
            p1_repeat_hits += 1
    p1_rep_rate = p1_repeat_hits / len(p1_rows)
    return p1_rep_rate >= 0.40

    output_file = step_files.get(step)
    if not output_file:
        return False

    # If output file already exists, consider step done
    if output_file.exists():
        return True

    # Run the pipeline step via subprocess
    config_path = getattr(cfg, 'config_path', 'config/telecom.yaml')
    try:
        result = subprocess.run(
            [sys.executable, "-m", "giq.pipeline", "--config", str(config_path), "--only", step, "--force"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode != 0:
            # Print only last 5 lines of stderr
            err_lines = result.stderr.strip().split('\n')
            for line in err_lines[-5:]:
                print(line)
            return False
        return output_file.exists()
    except subprocess.TimeoutExpired:
        print(f"Timeout running step '{step}'")
        return False
    except Exception as e:
        print(f"Error running step '{step}': {e}")
        return False


def run_pytest(pattern: str) -> int:
    """Run pytest on matching test files and return exit code."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", pattern, "-q"],
        capture_output=True,
        text=True,
    )
    # Print only the summary line
    if result.stdout:
        lines = result.stdout.strip().split('\n')
        for line in lines[-3:]:
            print(line)
    if result.stderr:
        print(result.stderr.strip()[:200], file=sys.stderr)
    return result.returncode