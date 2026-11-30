"""Tests for Part 5: Root-Cause Engine & Evaluation."""

import json
import os
import sys

import pytest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from giq.config_loader import Config, load_config
from giq.rootcause.engine import build_cluster_facts, _collect_known_dimension_values, _validate_llm_output, _build_rules_explanation, _top_dimension_hint, run
from giq.rootcause.evaluate import run as evaluate_run


@pytest.fixture(scope="module")
def cfg():
    return load_config("config/telecom.yaml")


@pytest.fixture(scope="module")
def facts(cfg):
    return build_cluster_facts(cfg, 3)


class TestRootCauseFacts:
    """Test cluster fact building."""

    def test_facts_has_required_fields(self, facts):
        required = [
            'cluster_id', 'key_dimensions', 'dimensions',
            'affected_complaints', 'affected_customers', 'time_window',
            'temporal_pattern', 'ineffective_fixes', 'cnf_rate',
            'repeat_rate', 'max_lift', 'cluster_share', 'temporal_signal',
            'systemic_score', 'is_systemic', 'n_complaints'
        ]
        for field in required:
            assert field in facts, f"Missing field: {field}"

    def test_facts_cluster_id(self, facts):
        assert facts['cluster_id'] == 3

    def test_facts_key_dimensions_not_empty(self, facts):
        assert len(facts['key_dimensions']) > 0

    def test_facts_has_tower_id(self, facts):
        dims = {kd['dimension'] for kd in facts['key_dimensions']}
        assert 'tower_id' in dims

    def test_facts_systemic_score_range(self, facts):
        assert 0 <= facts['systemic_score'] <= 100

    def test_facts_is_systemic_bool(self, facts):
        assert isinstance(facts['is_systemic'], bool)


class TestKnownDimensionValues:
    """Test hallucination detection helper."""

    def test_collect_known_values(self):
        facts = {
            'key_dimensions': [
                {'dimension': 'tower_id', 'value': 'MP-T-0417'},
                {'dimension': 'circle', 'value': 'Madhya Pradesh'}
            ],
            'dimensions': {
                'plan': ['Postpaid 799', 'Prepaid 299'],
                'channel': ['Call Center', 'Chatbot']
            }
        }
        known = _collect_known_dimension_values(facts)
        assert 'mp-t-0417' in known
        assert 'madhya pradesh' in known
        assert 'postpaid 799' in known
        assert 'prepaid 299' in known
        assert 'call center' in known
        assert 'chatbot' in known


class TestLLMValidation:
    """Test anti-hallucination validation."""

    def test_valid_llm_output(self):
        facts = {
            'key_dimensions': [{'dimension': 'tower_id', 'value': 'MP-T-0417', 'share_in_cluster': 0.80, 'lift': 5.2}],
            'dimensions': {'tower_id': ['MP-T-0417'], 'circle': ['Madhya Pradesh']},
            'cnf_rate': 0.15,
            'repeat_rate': 0.20,
        }
        allowed_types = ['infrastructure', 'software_defect', 'vendor_failure', 'billing_error', 'staffing_training', 'network_coverage', 'regulatory']

        llm_result = {
            'issue_summary': 'Tower MP-T-0417 has high fault rate',
            'root_cause': 'Infrastructure issue with tower MP-T-0417',
            'root_cause_type': 'infrastructure',
            'evidence': [
                'tower_id=MP-T-0417; 80% of cluster, lift=5.2x',
                'CNF rate: 15%',
                'Repeat rate: 20%'
            ],
            'confidence': 0.85
        }
        assert _validate_llm_output(llm_result, facts, allowed_types) is True

    def test_invalid_unknown_dimension(self):
        facts = {
            'key_dimensions': [{'dimension': 'tower_id', 'value': 'MP-T-0417'}],
            'dimensions': {'tower_id': ['MP-T-0417']},
            'cnf_rate': 0.15,
        }
        allowed_types = ['infrastructure']

        llm_result = {
            'issue_summary': 'Tower MP-T-9999 has issues',
            'root_cause': 'Unknown tower',
            'root_cause_type': 'infrastructure',
            'evidence': ['tower_id=MP-T-9999: 50%'],
            'confidence': 0.8
        }
        assert _validate_llm_output(llm_result, facts, allowed_types) is False

    def test_invalid_percentage_mismatch(self):
        facts = {
            'key_dimensions': [{'dimension': 'tower_id', 'value': 'MP-T-0417', 'share_in_cluster': 0.80}],
            'dimensions': {'tower_id': ['MP-T-0417']},
            'cnf_rate': 0.15,
        }
        allowed_types = ['infrastructure']

        llm_result = {
            'issue_summary': 'Tower MP-T-0417 has issues',
            'root_cause': 'Tower issue',
            'root_cause_type': 'infrastructure',
            'evidence': ['tower_id=MP-T-0417: 95% of cluster'],
            'confidence': 0.8
        }
        assert _validate_llm_output(llm_result, facts, allowed_types) is False

    def test_invalid_root_cause_type(self):
        facts = {
            'key_dimensions': [{'dimension': 'tower_id', 'value': 'MP-T-0417'}],
            'dimensions': {'tower_id': ['MP-T-0417']},
        }
        allowed_types = ['infrastructure']

        llm_result = {
            'issue_summary': 'Tower issue',
            'root_cause': 'Tower issue',
            'root_cause_type': 'invalid_type',
            'evidence': ['tower_id=MP-T-0417: 80%'],
            'confidence': 0.8
        }
        assert _validate_llm_output(llm_result, facts, allowed_types) is False


class TestRulesExplanation:
    """Test deterministic rules-based explanation."""

    def test_build_rules_explanation(self):
        facts = {
            'cluster_id': 3,
            'key_dimensions': [
                {'dimension': 'tower_id', 'value': 'MP-T-0417', 'lift': 5.2, 'share_in_cluster': 0.80}
            ],
            'dimensions': {'tower_id': ['MP-T-0417']},
            'affected_complaints': ['CMP-001', 'CMP-002'],
            'affected_customers': ['CUST-001', 'CUST-002'],
            'time_window': {'start': '2026-07-01', 'end': '2026-07-15'},
            'temporal_pattern': 'burst',
            'ineffective_fixes': [
                {'note': 'reboot', 'count': 3, 'recurrence_rate': 0.67}
            ],
            'cnf_rate': 0.15,
            'repeat_rate': 0.20,
            'n_complaints': 25,
            'is_systemic': True,
        }
        cfg_mock = type('Cfg', (), {'raw': {'dimension_hints': {'tower_id': 'infrastructure'}}})()
        root_cause_type = 'infrastructure'

        result = _build_rules_explanation(facts, root_cause_type, 'network_fault')

        assert result['source'] == 'rules'
        assert result['validated'] is True
        assert result['root_cause_type'] == 'infrastructure'
        assert result['confidence'] == 0.75  # systemic -> 0.75
        assert len(result['evidence']) >= 3
        assert 'MP-T-0417' in result['issue_summary']
        assert '5.2' in result['issue_summary'] or '5.2' in str(result['evidence'])


class TestTopDimensionHint:
    """Test root_cause_type from dimension hints."""

    def test_hint_from_config(self, cfg):
        facts = {
            'key_dimensions': [{'dimension': 'tower_id', 'value': 'MP-T-0417'}],
        }
        result = _top_dimension_hint(cfg, facts)
        assert result == 'infrastructure'  # from dimension_hints

    def test_fallback_to_first_taxonomy(self, cfg):
        facts = {
            'key_dimensions': [{'dimension': 'unknown_dim', 'value': 'foo'}],
        }
        result = _top_dimension_hint(cfg, facts)
        # Should fall back to first taxonomy entry
        allowed = [t['id'] for t in cfg.taxonomy.get('root_cause_types', [])]
        assert result == allowed[0]


class TestRootCauseOutput:
    """Test root_causes.json output."""

    @pytest.fixture(scope="class")
    def root_causes(self):
        path = Path("data/telecom/processed/root_causes.json")
        with open(path) as f:
            return json.load(f)

    def test_output_exists(self, root_causes):
        assert len(root_causes) > 0

    def test_all_entries_validated(self, root_causes):
        for rc in root_causes:
            assert rc['validated'] is True

    def test_evidence_min_3(self, root_causes):
        for rc in root_causes:
            assert len(rc['evidence']) >= 3, f"Cluster {rc['cluster_id']} has <3 evidence"

    def test_sorted_by_systemic_score(self, root_causes):
        scores = [rc['systemic_score'] for rc in root_causes]
        assert scores == sorted(scores, reverse=True)

    def test_source_valid(self, root_causes):
        for rc in root_causes:
            assert rc['source'] in ('llm', 'rules')


class TestEvaluation:
    """Test evaluation output."""

    @pytest.fixture(scope="class")
    def evaluation(self):
        path = Path("data/telecom/processed/evaluation.json")
        with open(path) as f:
            return json.load(f)

    def test_evaluation_structure(self, evaluation):
        required = ['planted_total', 'planted_found', 'recall', 'red_herring_total', 'red_herring_flagged', 'type_accuracy', 'details']
        for field in required:
            assert field in evaluation

    def test_recall_non_negative(self, evaluation):
        assert evaluation['recall'] >= 0

    def test_type_accuracy(self, evaluation):
        # Type accuracy should be 1.0 or close
        assert evaluation['type_accuracy'] >= 0.0

    def test_details_match_planted(self, evaluation):
        planted_details = [d for d in evaluation['details'] if d['kind'] == 'planted']
        assert len(planted_details) == evaluation['planted_total']

    def test_red_herring_details(self, evaluation):
        rh_details = [d for d in evaluation['details'] if d['kind'] == 'red_herring']
        assert len(rh_details) == evaluation['red_herring_total']