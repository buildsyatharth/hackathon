"""Evaluation module for GrievanceIQ Part 5.

Matches each planted pattern and red herring in ground_truth.json against
root causes. Only this module reads ground truth. Writes processed/evaluation.json.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from giq.config_loader import Config
from giq.io_utils import read_json, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)


def _parse_date(value):
    if not value or value == 'N/A' or value == 'nan' or value == 'None':
        return None
    try:
        return datetime.fromisoformat(str(value))
    except (ValueError, TypeError):
        try:
            return datetime.strptime(str(value), '%Y-%m-%d')
        except (ValueError, TypeError):
            return None


def _pattern_matches_root_cause(pattern, root_cause):
    """Check if a ground truth pattern matches a root cause.

    A match requires all pattern dimensions to appear in the root cause's
    key_dimensions, and the time windows to overlap.
    """
    pattern_dims = pattern.get('dimensions', {})
    if not pattern_dims:
        return False

    rc_key_dims = root_cause.get('key_dimensions', [])
    rc_dim_map = {}
    for kd in rc_key_dims:
        rc_dim_map[kd['dimension']] = kd['value']

    for dim, val in pattern_dims.items():
        if dim not in rc_dim_map or rc_dim_map[dim] != val:
            return False

    pattern_start = _parse_date(pattern.get('window_start', ''))
    pattern_end = _parse_date(pattern.get('window_end', ''))
    rc_start = _parse_date(root_cause.get('time_window', {}).get('start', ''))
    rc_end = _parse_date(root_cause.get('time_window', {}).get('end', ''))

    if pattern_start and pattern_end and rc_start and rc_end:
        if rc_end < pattern_start or rc_start > pattern_end:
            return False

    return True


def run(cfg, *, force=False, limit=None, **_):
    """Run evaluation: match ground truth against root causes, write evaluation.json."""
    paths = get_paths(cfg)

    if paths.evaluation.exists() and not force:
        logger.info("Skipping evaluation; output already exists (use --force to re-run)")
        return paths.evaluation

    if not paths.root_causes.exists():
        logger.error("root_causes.json not found; run rootcause engine first")
        return paths.evaluation

    root_causes = read_json(paths.root_causes)

    # Only the evaluator reads ground truth
    if not paths.ground_truth.exists():
        logger.error("ground_truth.json not found")
        return paths.evaluation
    ground_truth = read_json(paths.ground_truth)

    details = []
    planted_total = 0
    planted_found = 0
    red_herring_total = 0
    red_herring_flagged = 0
    type_correct = 0

    for entry in ground_truth:
        pattern_id = entry.get('pattern_id', '')
        kind = entry.get('kind', '')
        expected_type = entry.get('expected_root_cause_type')

        matched_root_cause = None
        for rc in root_causes:
            if _pattern_matches_root_cause(entry, rc):
                matched_root_cause = rc
                break

        matched = matched_root_cause is not None
        type_match = False
        if matched and expected_type is not None:
            type_match = matched_root_cause.get('root_cause_type') == expected_type

        detail = {
            'pattern_id': pattern_id,
            'kind': kind,
            'matched': matched,
            'matched_cluster_id': matched_root_cause['cluster_id'] if matched_root_cause else None,
            'root_cause_type': matched_root_cause.get('root_cause_type') if matched_root_cause else None,
            'expected_root_cause_type': expected_type,
            'type_match': type_match,
        }
        details.append(detail)

        if kind == 'planted':
            planted_total += 1
            if matched:
                planted_found += 1
                if type_match:
                    type_correct += 1
        elif kind == 'red_herring':
            red_herring_total += 1
            if not matched:
                red_herring_flagged += 1

    recall = planted_found / planted_total if planted_total > 0 else 0.0
    type_accuracy = type_correct / planted_found if planted_found > 0 else 0.0

    evaluation = {
        'planted_total': planted_total,
        'planted_found': planted_found,
        'recall': round(recall, 4),
        'red_herring_total': red_herring_total,
        'red_herring_flagged': red_herring_flagged,
        'type_accuracy': round(type_accuracy, 4),
        'details': details,
    }

    write_json(paths.evaluation, evaluation)

    logger.info(
        "Evaluation complete: recall=%.4f, red_herring_flagged=%d/%d, type_accuracy=%.4f",
        recall, red_herring_flagged, red_herring_total, type_accuracy,
    )

    return paths.evaluation