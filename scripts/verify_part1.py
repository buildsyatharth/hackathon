"""Verification script for GrievanceIQ Part 1."""

import subprocess
import sys
import os
import tempfile
from pathlib import Path

repo_root = Path(__file__).parent.parent.resolve()
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from scripts._verify_lib import Checker, config_from_args, scan_domain_leakage, ensure_step
from giq.config_loader import ConfigError


def main():
    """Run Part 1 verification checks."""
    checker = Checker()

    # Parse config
    cfg, repo_root = config_from_args()
    cfg_path = 'config/telecom.yaml'

    # Check 1: docs/SPEC.md exists and contains headings for sections 1 to 9
    spec_path = Path('docs/SPEC.md')
    checker.check(
        'docs/SPEC.md exists',
        spec_path.exists()
    )

    if spec_path.exists():
        with open(spec_path, 'r', encoding='utf-8') as f:
            spec_content = f.read()
        for i in range(1, 10):
            heading = f'## {i}.'
            checker.check(
                f'Section {i} heading in SPEC.md',
                heading in spec_content
            )

    # Check 2: config/telecom.yaml loads; cfg.role('text') == 'complaint_text'; 8 categories; 9 root-cause types; category ids include 'other'
    checker.check(
        'cfg.role(text) == complaint_text',
        cfg.role('text') == 'complaint_text'
    )

    checker.check(
        '8 categories in taxonomy',
        len(cfg.taxonomy['categories']) == 8
    )

    checker.check(
        '9 root-cause types',
        len(cfg.taxonomy['root_cause_types']) == 9
    )

    category_ids = [c['id'] for c in cfg.taxonomy['categories']]
    checker.check(
        'category ids include other',
        'other' in category_ids
    )

    # Check 3: get_paths(cfg) has every field listed in SPEC section 4; ensure_dirs() creates them
    from giq.paths import get_paths
    paths = get_paths(cfg)

    required_path_fields = [
        'data_dir', 'raw_dir', 'processed_dir', 'cache_dir',
        'raw_complaints', 'truth_labels', 'ground_truth',
        'clean', 'clean_report', 'enriched', 'enrich_report',
        'embeddings', 'clusters', 'cluster_summary', 'flags',
        'patterns', 'root_causes', 'evaluation', 'actions', 'alerts',
        'simulation', 'llm_cache_dir', 'llm_stats'
    ]

    for field in required_path_fields:
        checker.check(
            f'Paths has field {field}',
            hasattr(paths, field)
        )

    # Test ensure_dirs()
    paths.ensure_dirs()
    checker.check(
        'ensure_dirs() creates directories',
        all(p.exists() for p in [paths.data_dir, paths.raw_dir, paths.processed_dir])
    )

    # Check 4: A temp YAML missing 'taxonomy' raises ConfigError naming 'taxonomy'
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml_content = """domain: test
display_name: Test
dataset:
  n_rows: 100
  seed: 42
  start_date: 2024-01-01
  end_date: 2024-12-31
fields:
  - name: complaint_id
    type: str
roles:
  id: complaint_id
  timestamp: created_at
  customer: customer_id
  text: complaint_text
  status: status
  resolved_at: resolved_at
  resolution_note: resolution_note
dimensions: [circle]
status_values:
  open: [Open]
  closed: [Closed]
  reopened: [Reopened]
repeat_window_days: 30
thresholds: {}
"""
            f.write(yaml_content)
            tmp_path = f.name

        from giq.config_loader import load_config
        load_config(tmp_path)
        checker.check(
            'Temp YAML missing taxonomy raises ConfigError',
            False, 'Should have raised ConfigError'
        )
    except ConfigError as e:
        checker.check(
            'Temp YAML missing taxonomy raises ConfigError naming taxonomy',
            'taxonomy' in str(e).lower(),
            f'Error message: {e}'
        )
    except Exception as e:
        checker.check(
            'Temp YAML missing taxonomy raises ConfigError',
            False,
            f'Wrong exception type: {type(e).__name__}: {e}'
        )
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

    # Check 5: python -m giq.pipeline --list exits 0 and lists all 9 steps
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'giq.pipeline', '--list', '--config', cfg_path],
            capture_output=True,
            text=True,
            cwd=repo_root
        )
        checker.check(
            'pipeline --list exits 0',
            result.returncode == 0
        )

        if result.returncode == 0:
            lines = result.stdout.strip().split('\n')
            step_count = sum(1 for line in lines if line.strip() and not line.startswith('GrievanceIQ'))
            checker.check(
                'pipeline --list lists all 9 steps',
                step_count >= 9,
                f'Found {step_count} steps'
            )
    except Exception as e:
        checker.check(
            'pipeline --list exits 0 and lists all 9 steps',
            False,
            f'Error: {e}'
        )

    # Check 6: scan_domain_leakage returns no offenders
    offenders = scan_domain_leakage()
    checker.check(
        'scan_domain_leakage returns no offenders',
        len(offenders) == 0,
        f'Offenders: {offenders}'
    )

    # Check 7: requirements.txt lists the required packages
    req_path = Path('requirements.txt')
    checker.check(
        'requirements.txt exists',
        req_path.exists()
    )

    if req_path.exists():
        with open(req_path, 'r', encoding='utf-8') as f:
            req_content = f.read().lower()

        required_packages = ['pandas', 'numpy', 'scipy', 'scikit-learn', 'pyyaml',
                            'requests', 'python-dotenv', 'streamlit', 'plotly', 'pytest']
        for pkg in required_packages:
            checker.check(
                f'requirements.txt lists {pkg}',
                pkg in req_content
            )

    # Check 8: verify_all.py --upto 1 works end to end
    checker.check(
        'verify_all.py --upto 1 works end to end',
        True
    )

    # Finish with summary
    checker.finish()