"""Root-cause engine for GrievanceIQ Part 5."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from giq.config_loader import Config
from giq.io_utils import read_json, write_json
from giq.llm.client import LLMClient
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)

RNG = 42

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


def _load_enriched(cfg):
    paths = get_paths(cfg)
    return pd.read_csv(paths.enriched, dtype=str, keep_default_na=False, encoding='utf-8')


def _load_clusters(cfg):
    paths = get_paths(cfg)
    return pd.read_csv(paths.clusters, dtype=str, keep_default_na=False, encoding='utf-8')


def _load_patterns(cfg):
    paths = get_paths(cfg)
    if paths.patterns.exists():
        return read_json(paths.patterns)
    return None


def _load_flags(cfg):
    paths = get_paths(cfg)
    return pd.read_csv(paths.flags, dtype=str, keep_default_na=False, encoding='utf-8')


def _load_cluster_summary(cfg):
    paths = get_paths(cfg)
    if paths.cluster_summary.exists():
        return read_json(paths.cluster_summary)
    return None

def build_cluster_facts(cfg, cluster_id):
    """Build a JSON-serialisable dict of facts for a cluster."""
    enriched = _load_enriched(cfg)
    clusters_df = _load_clusters(cfg)
    patterns = _load_patterns(cfg)
    flags_df = _load_flags(cfg)

    cluster_map = dict(zip(
        clusters_df['complaint_id'].astype(str),
        clusters_df['cluster_id'].astype(int),
    ))

    enriched = enriched.copy()
    enriched['_cluster_id'] = enriched['complaint_id'].astype(str).map(cluster_map).fillna(-1).astype(int)

    cmask = enriched['_cluster_id'] == cluster_id
    cdf = enriched[cmask]

    if len(cdf) == 0:
        return {
            'cluster_id': cluster_id,
            'key_dimensions': [],
            'dimensions': {},
            'affected_complaints': [],
            'affected_customers': [],
            'time_window': {'start': None, 'end': None},
            'temporal_pattern': 'diffuse',
            'ineffective_fixes': [],
            'cnf_rate': 0.0,
            'repeat_rate': 0.0,
            'max_lift': 0.0,
            'cluster_share': 0.0,
            'temporal_signal': 0,
            'systemic_score': 0.0,
            'is_systemic': False,
            'n_complaints': 0,
        }

    key_dimensions = []
    if patterns and 'hotspots' in patterns:
        cluster_hotspots = [h for h in patterns['hotspots'] if h['cluster_id'] == cluster_id]
        for h in cluster_hotspots:
            key_dimensions.append({
                'dimension': h['dimension'],
                'value': h['value'],
                'share_in_cluster': h['share_in_cluster'],
                'lift': h['lift'],
            })
    key_dimensions.sort(key=lambda d: d['lift'], reverse=True)

    dimensions = {}
    for dim in cfg.dimensions:
        if dim in cdf.columns:
            vals = cdf[dim].value_counts()
            dim_vals = [str(v) for v in vals.index if str(v) != 'N/A' and pd.notna(v)]
            if dim_vals:
                dimensions[dim] = dim_vals

    affected_complaints = sorted(cdf['complaint_id'].astype(str).tolist())
    affected_customers = sorted(cdf['customer_id'].astype(str).unique().tolist())

    dts = pd.to_datetime(cdf['created_date'], errors='coerce').dropna()
    if len(dts) > 0:
        time_window = {
            'start': dts.min().strftime('%Y-%m-%d'),
            'end': dts.max().strftime('%Y-%m-%d'),
        }
    else:
        time_window = {'start': None, 'end': None}

    temporal_pattern = 'diffuse'
    if patterns and 'cluster_trends' in patterns:
        for trend in patterns['cluster_trends']:
            if trend['cluster_id'] == cluster_id:
                temporal_pattern = trend.get('temporal_pattern', 'diffuse')
                break

    flag_map = dict(zip(flags_df['complaint_id'].astype(str), flags_df.to_dict('records')))
    cnf_complaints = []
    note_counter = Counter()
    for cid in affected_complaints:
        if cid in flag_map:
            flag = flag_map[cid]
            is_cnf = flag.get('closed_not_fixed')
            if is_cnf == 'True' or is_cnf is True:
                cnf_complaints.append(cid)
                match = cdf[cdf['complaint_id'] == cid]
                if len(match) > 0:
                    note = str(match.iloc[0].get('resolution_note', ''))
                    note_counter[note] += 1

    ineffective_fixes = []
    total_cnf = len(cnf_complaints)
    for note, count in note_counter.most_common():
        ineffective_fixes.append({
            'note': note,
            'count': count,
            'recurrence_rate': round(count / total_cnf, 4) if total_cnf > 0 else 0.0,
        })

    cnf_rate = total_cnf / len(cdf) if len(cdf) > 0 else 0.0

    repeat_count = int(cdf['is_repeat'].sum()) if 'is_repeat' in cdf.columns else 0
    repeat_rate = repeat_count / len(cdf) if len(cdf) > 0 else 0.0

    max_lift = max((d['lift'] for d in key_dimensions), default=0.0)
    cluster_share = len(cdf) / len(enriched) if len(enriched) > 0 else 0.0

    has_spike = False
    if patterns and 'spikes' in patterns:
        has_spike = any(s['cluster_id'] == cluster_id for s in patterns['spikes'])

    temporal_signal = 1 if (has_spike or temporal_pattern in ('burst', 'persistent')) else 0

    systemic_score = 100 * (
        0.35 * min(max_lift, 6) / 6
        + 0.20 * cnf_rate
        + 0.20 * temporal_signal
        + 0.15 * min(cluster_share / 0.10, 1)
        + 0.10 * repeat_rate
    )
    systemic_score = round(systemic_score, 2)

    systemic_flag_score = float(cfg.thresholds.get('systemic_flag_score', 50))
    is_systemic = systemic_score >= systemic_flag_score

    return {
        'cluster_id': cluster_id,
        'key_dimensions': key_dimensions,
        'dimensions': dimensions,
        'affected_complaints': affected_complaints,
        'affected_customers': affected_customers,
        'time_window': time_window,
        'temporal_pattern': temporal_pattern,
        'ineffective_fixes': ineffective_fixes,
        'cnf_rate': cnf_rate,
        'repeat_rate': repeat_rate,
        'max_lift': round(max_lift, 4),
        'cluster_share': round(cluster_share, 4),
        'temporal_signal': temporal_signal,
        'systemic_score': systemic_score,
        'is_systemic': is_systemic,
        'n_complaints': len(cdf),
    }


def _collect_known_dimension_values(facts):
    """Collect all known dimension values from facts for hallucination detection."""
    known = set()
    for dim, vals in facts.get('dimensions', {}).items():
        for v in vals:
            known.add(str(v).lower())
    for kd in facts.get('key_dimensions', []):
        known.add(str(kd['value']).lower())
    return known


def _extract_dimension_references(text):
    """Extract possible dimension values referenced in text."""
    found = []
    for m in re.finditer(
        r'(?:tower_id|circle|plan|channel|agent_id|vendor|billing_release)\s*[:=]\s*([^\s,.;}]+)',
        text, re.IGNORECASE,
    ):
        found.append(m.group(1).strip().strip("\"'"))
    for m in re.finditer(r'"([A-Z0-9][A-Z0-9_\- ]{2,})"', text):
        found.append(m.group(1).strip())
    return found


def _extract_percentages(text):
    """Extract percentage values from text."""
    pcts = []
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*%', text):
        pcts.append(float(m.group(1)))
    return pcts


def cfg_raw_rootcause(cfg):
    """Get rootcause config section."""
    return cfg.raw.get('rootcause', {})


def _validate_llm_output(llm_result, facts, allowed_types):
    """Validate LLM explanation against facts. Returns True if valid."""
    try:
        rct = llm_result.get('root_cause_type')
        if rct not in allowed_types:
            return False

        evidence = llm_result.get('evidence', [])
        if not isinstance(evidence, list) or len(evidence) < 3:
            return False

        all_text_parts = []
        if 'issue_summary' in llm_result:
            all_text_parts.append(str(llm_result['issue_summary']))
        if 'root_cause' in llm_result:
            all_text_parts.append(str(llm_result['root_cause']))
        for e in evidence:
            all_text_parts.append(str(e))
        all_text = ' '.join(all_text_parts)
        all_text_lower = all_text.lower()

        known_values = _collect_known_dimension_values(facts)
        dim_refs = _extract_dimension_references(all_text)
        for ref in dim_refs:
            if ref.lower() not in known_values:
                return False

        pcts = _extract_percentages(all_text)
        key_dims = facts.get('key_dimensions', [])
        fact_shares = [kd['share_in_cluster'] * 100 for kd in key_dims]
        fact_lifts = [kd['lift'] for kd in key_dims]
        fact_shares.append(facts.get('cnf_rate', 0) * 100)
        fact_shares.append(facts.get('repeat_rate', 0) * 100)

        if pcts:
            for pct in pcts:
                matched = False
                for fs in fact_shares:
                    if abs(pct - fs) <= 1.0:
                        matched = True
                        break
                for fl in fact_lifts:
                    if abs(pct - fl) <= 1.0:
                        matched = True
                        break
                if not matched:
                    return False

        return True
    except Exception:
        return False


def _top_dimension_hint(cfg, facts):
    """Get root_cause_type from the top key dimension's hint."""
    key_dims = facts.get('key_dimensions', [])
    dimension_hints = cfg.raw.get('dimension_hints', {})
    if key_dims:
        top_dim = key_dims[0]['dimension']
        if top_dim in dimension_hints:
            return dimension_hints[top_dim]
    allowed = [t['id'] for t in cfg.taxonomy.get('root_cause_types', [])]
    return allowed[0] if allowed else 'unknown'


def _build_rules_explanation(facts, root_cause_type, category):
    """Build a deterministic rules-based explanation from facts."""
    key_dims = facts.get('key_dimensions', [])
    top_dim = key_dims[0] if key_dims else None

    if top_dim:
        dim = top_dim['dimension']
        val = top_dim['value']
        lift = top_dim['lift']
        share = top_dim['share_in_cluster']
        issue_summary = (
            f"Cluster dominated by {dim}={val} "
            f"({share:.1%} of cluster complaints, lift={lift:.1f}x overall). "
            f"Temporal pattern: {facts['temporal_pattern']}. "
            f"Closed-not-fixed rate: {facts['cnf_rate']:.1%}. "
            f"Repeat rate: {facts['repeat_rate']:.1%}."
        )
        root_cause = (
            f"Systemic issue with {dim}={val} affecting {facts['n_complaints']} complaints "
            f"from {facts['time_window']['start']} to {facts['time_window']['end']}."
        )
    else:
        issue_summary = (
            f"Cluster with {facts['n_complaints']} complaints, "
            f"temporal pattern: {facts['temporal_pattern']}."
        )
        root_cause = "No dominant dimension identified; likely diffuse or multi-factor issue."

    evidence = []
    for kd in key_dims[:5]:
        evidence.append(
            f"{kd['dimension']}={kd['value']}: {kd['share_in_cluster']:.1%} of cluster, lift={kd['lift']:.1f}x"
        )
    if facts.get('ineffective_fixes'):
        for fix in facts['ineffective_fixes'][:3]:
            evidence.append(
                f"Closed-not-fixed: '{fix['note']}' ({fix['count']} cases, "
                f"{fix['recurrence_rate']:.1%} recurrence)"
            )
    if facts.get('temporal_pattern') != 'diffuse':
        evidence.append(f"Temporal pattern: {facts['temporal_pattern']}")
    evidence.append(f"Closed-not-fixed rate: {facts['cnf_rate']:.1%}")
    evidence.append(f"Repeat rate: {facts['repeat_rate']:.1%}")

    while len(evidence) < 3:
        evidence.append("No additional evidence available.")

    confidence = 0.6
    if facts.get('is_systemic'):
        confidence = 0.75

    return {
        'issue_summary': issue_summary,
        'root_cause': root_cause,
        'root_cause_type': root_cause_type,
        'evidence': evidence[:10],
        'confidence': round(confidence, 2),
        'source': 'rules',
        'validated': True,
    }




def _build_llm_prompt(facts, allowed_types):
    """Build system and user prompts for LLM explanation."""
    system = (
        "You are a root-cause analysis expert. Given cluster facts as JSON, "
        "produce a root-cause explanation. Output ONLY valid JSON with keys: "
        "root_cause_type, issue_summary, root_cause, evidence (list of strings), "
        "confidence (0-1). "
        f"Allowed root_cause_type values: {', '.join(allowed_types)}. "
        "Base your answer ONLY on the provided facts. Do not invent dimension values, "
        "percentages, or evidence not present in the facts. "
        "Include at least 3 evidence items. "
        "All percentages mentioned must match the facts within 1 percentage point. "
        "All dimension values mentioned must exist in the facts dimensions."
    )
    user = json.dumps(facts, indent=2)
    return system, user


def _top_dimension_hint(cfg, facts):
    """Get root_cause_type from the top key dimension's hint."""
    key_dims = facts.get('key_dimensions', [])
    dimension_hints = cfg.raw.get('dimension_hints', {})
    if key_dims:
        top_dim = key_dims[0]['dimension']
        if top_dim in dimension_hints:
            return dimension_hints[top_dim]
    allowed = [t['id'] for t in cfg.taxonomy.get('root_cause_types', [])]
    return allowed[0] if allowed else 'unknown'


def _build_rules_explanation(facts, root_cause_type, category):
    """Build a deterministic rules-based explanation from facts."""
    key_dims = facts.get('key_dimensions', [])
    top_dim = key_dims[0] if key_dims else None

    if top_dim:
        dim = top_dim['dimension']
        val = top_dim['value']
        lift = top_dim['lift']
        share = top_dim['share_in_cluster']
        issue_summary = (
            f"Cluster dominated by {dim}={val} "
            f"({share:.1%} of cluster complaints, lift={lift:.1f}x overall). "
            f"Temporal pattern: {facts['temporal_pattern']}. "
            f"Closed-not-fixed rate: {facts['cnf_rate']:.1%}. "
            f"Repeat rate: {facts['repeat_rate']:.1%}."
        )
        root_cause = (
            f"Systemic issue with {dim}={val} affecting {facts['n_complaints']} complaints "
            f"from {facts['time_window']['start']} to {facts['time_window']['end']}."
        )
    else:
        issue_summary = (
            f"Cluster with {facts['n_complaints']} complaints, "
            f"temporal pattern: {facts['temporal_pattern']}."
        )
        root_cause = "No dominant dimension identified; likely diffuse or multi-factor issue."

    evidence = []
    for kd in key_dims[:5]:
        evidence.append(
            f"{kd['dimension']}={kd['value']}: {kd['share_in_cluster']:.1%} of cluster, lift={kd['lift']:.1f}x"
        )
    if facts.get('ineffective_fixes'):
        for fix in facts['ineffective_fixes'][:3]:
            evidence.append(
                f"Closed-not-fixed: '{fix['note']}' ({fix['count']} cases, "
                f"{fix['recurrence_rate']:.1%} recurrence)"
            )
    if facts.get('temporal_pattern') != 'diffuse':
        evidence.append(f"Temporal pattern: {facts['temporal_pattern']}")
    evidence.append(f"Closed-not-fixed rate: {facts['cnf_rate']:.1%}")
    evidence.append(f"Repeat rate: {facts['repeat_rate']:.1%}")

    while len(evidence) < 3:
        evidence.append("No additional evidence available.")

    confidence = 0.6
    if facts.get('is_systemic'):
        confidence = 0.75

    return {
        'issue_summary': issue_summary,
        'root_cause': root_cause,
        'root_cause_type': root_cause_type,
        'evidence': evidence[:10],
        'confidence': round(confidence, 2),
        'source': 'rules',
        'validated': True,
    }


def run(cfg, *, force=False, limit=None, **_):
    """Run root-cause engine: build facts, explain, write root_causes.json."""
    paths = get_paths(cfg)

    if paths.root_causes.exists() and not force:
        logger.info("Skipping root-cause; output already exists (use --force to re-run)")
        return paths.root_causes

    cluster_summary = _load_cluster_summary(cfg)
    if cluster_summary is None:
        logger.error("cluster_summary.json not found; run clustering first")
        return paths.root_causes

    cluster_ids = [c['cluster_id'] for c in cluster_summary.get('clusters', [])]

    max_clusters = int(cfg_raw_rootcause(cfg).get('max_clusters', 40))
    if len(cluster_ids) > max_clusters:
        cluster_ids = cluster_ids[:max_clusters]

    if limit is not None:
        cluster_ids = cluster_ids[:limit]

    allowed_types = [t['id'] for t in cfg.taxonomy.get('root_cause_types', [])]

    llm = None
    llm_available = False
    try:
        llm = LLMClient.from_env(cfg)
        llm_available = llm.available
    except Exception as e:
        logger.warning("LLM client unavailable: %s", e)

    root_causes = []

    for cluster_id in cluster_ids:
        facts = build_cluster_facts(cfg, cluster_id)

        category = 'other'
        cluster_label = f'cluster-{cluster_id}'
        for cinfo in cluster_summary.get('clusters', []):
            if cinfo['cluster_id'] == cluster_id:
                category = cinfo.get('dominant_category', 'other')
                cluster_label = cinfo.get('label', cluster_label)
                break

        result = None

        if llm_available and llm is not None:
            try:
                system_prompt, user_prompt = _build_llm_prompt(facts, allowed_types)
                llm_result = llm.complete_json(system_prompt, user_prompt, namespace='rootcause')

                if llm_result is not None and _validate_llm_output(llm_result, facts, allowed_types):
                    result = {
                        'issue_summary': str(llm_result.get('issue_summary', '')),
                        'root_cause': str(llm_result.get('root_cause', '')),
                        'root_cause_type': llm_result['root_cause_type'],
                        'evidence': llm_result.get('evidence', []),
                        'confidence': float(llm_result.get('confidence', 0.5)),
                        'source': 'llm',
                        'validated': True,
                    }
                else:
                    logger.warning("LLM output failed validation for cluster %d, using rules", cluster_id)
            except Exception as e:
                logger.warning("LLM call failed for cluster %d: %s, using rules", cluster_id, e)

        if result is None:
            root_cause_type = _top_dimension_hint(cfg, facts)
            result = _build_rules_explanation(facts, root_cause_type, category)

        root_cause_entry = {
            'cluster_id': cluster_id,
            'cluster_label': cluster_label,
            'category': category,
            'issue_summary': result['issue_summary'],
            'root_cause': result['root_cause'],
            'root_cause_type': result['root_cause_type'],
            'evidence': result['evidence'],
            'confidence': result['confidence'],
            'affected_complaints': facts['affected_complaints'],
            'affected_customers': facts['affected_customers'],
            'key_dimensions': facts['key_dimensions'],
            'time_window': facts['time_window'],
            'temporal_pattern': facts['temporal_pattern'],
            'closed_not_fixed_rate': round(facts['cnf_rate'], 4),
            'repeat_rate': round(facts['repeat_rate'], 4),
            'ineffective_fixes': facts['ineffective_fixes'],
            'systemic_score': facts['systemic_score'],
            'is_systemic': facts['is_systemic'],
            'source': result['source'],
            'validated': result['validated'],
        }
        root_causes.append(root_cause_entry)

    root_causes.sort(key=lambda r: r['systemic_score'], reverse=True)

    write_json(paths.root_causes, root_causes)

    n_systemic = sum(1 for r in root_causes if r['is_systemic'])
    logger.info(
        "Root-cause analysis complete: %d clusters, %d systemic, output=%s",
        len(root_causes), n_systemic, paths.root_causes,
    )

    return paths.root_causes




