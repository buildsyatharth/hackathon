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

    output_file = step_files.get(step)
    if not output_file:
        return False

    # Run the pipeline step
    try:
        from giq.pipeline import run_pipeline
        run_pipeline(cfg.path, only=step, force=True)
    except Exception as e:
        print(f"Warning: Step '{step}' raised: {e}")

    # Check if output file exists
    return output_file.exists()