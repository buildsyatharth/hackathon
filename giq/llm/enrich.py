"""Enrichment module for GrievanceIQ Part 3."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from giq.config_loader import Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.llm.client import LLMClient
from giq.paths import get_paths

logger = get_logger(__name__)


def _rules_classify(text: str, cfg: Config) -> dict:
    """Rules-based classification (always runs as fallback).

    Uses config keywords, severity_cues, sentiment_lexicon, hinglish_markers, repeat_phrases.

    Args:
        text: Normalized complaint text
        cfg: Config object

    Returns:
        Dict with category, severity, sentiment, language, repeat_language, implied_issue
    """
    text_lower = text.lower()

    # 1. Category classification via keyword matching
    categories = cfg.taxonomy.get('categories', [])
    best_category = 'other'
    best_score = 0

    for cat in categories:
        cat_id = cat.get('id', '')
        keywords = cat.get('keywords', [])
        score = sum(1 for kw in keywords if kw.lower() in text_lower)
        if score > best_score:
            best_score = score
            best_category = cat_id

    # 2. Severity classification
    severity_cues = cfg.raw.get('severity_cues', {})
    severity = 1  # default low
    for level in ['high', 'medium', 'low']:
        cues = severity_cues.get(level, [])
        if any(cue.lower() in text_lower for cue in cues):
            severity = {'high': 5, 'medium': 3, 'low': 1}[level]
            break

    # 3. Sentiment analysis
    sentiment_lexicon = cfg.raw.get('sentiment_lexicon', {})
    pos_words = sentiment_lexicon.get('positive', [])
    neg_words = sentiment_lexicon.get('negative', [])

    pos_count = sum(1 for w in pos_words if w.lower() in text_lower)
    neg_count = sum(1 for w in neg_words if w.lower() in text_lower)

    if pos_count + neg_count > 0:
        sentiment = (pos_count - neg_count) / (pos_count + neg_count)
    else:
        sentiment = 0.0
    sentiment = max(-1.0, min(1.0, sentiment))

    # 4. Language detection
    hinglish_markers = cfg.raw.get('hinglish_markers', [])
    hinglish_count = sum(1 for m in hinglish_markers if f' {m} ' in f' {text_lower} ')

    # Also check for Devanagari script
    has_devanagari = bool(re.search(r'[\u0900-\u097F]', text))

    if has_devanagari:
        language = 'hi'
    elif hinglish_count >= 2:
        language = 'hinglish'
    else:
        language = 'en'

    # 5. Repeat language detection
    repeat_phrases = cfg.raw.get('repeat_phrases', [])
    repeat_language = any(phrase.lower() in text_lower for phrase in repeat_phrases)

    # 6. Implied issue extraction (first sentence or key phrase)
    sentences = re.split(r'[.!?]+', text)
    implied_issue = sentences[0].strip() if sentences else text[:100]

    return {
        'category': best_category,
        'severity': severity,
        'sentiment': round(sentiment, 2),
        'language': language,
        'repeat_language': repeat_language,
        'implied_issue': implied_issue[:200],
        'enrich_source': 'rules',
    }
def _llm_classify(text: str, cfg: Config, client: LLMClient) -> dict | None:
    """LLM-based classification.

    Args:
        text: Normalized complaint text
        cfg: Config object
        client: LLMClient instance

    Returns:
        Dict with classification or None if LLM unavailable
    """
    if not client.available:
        return None

    categories = cfg.taxonomy.get('categories', [])
    cat_list = ', '.join([f"{c['id']}: {c['label']}" for c in categories])

    system = f"""You are a telecom complaint classifier. Classify the complaint into one of these categories:
{cat_list}

Return JSON with: category, severity (1-5), sentiment (-1 to 1), language (en|hi|hinglish), repeat_language (bool), implied_issue (short phrase), explanation (brief)."""

    user = f"Complaint: {text}"

    result = client.complete_json(system, user, namespace='enrich')
    if result:
        result['enrich_source'] = 'llm'
        # Validate and clamp values
        result['severity'] = max(1, min(5, int(result.get('severity', 1))))
        result['sentiment'] = max(-1.0, min(1.0, float(result.get('sentiment', 0.0))))
        result['language'] = result.get('language', 'en')
        if result['language'] not in ('en', 'hi', 'hinglish'):
            result['language'] = 'en'
        result['repeat_language'] = bool(result.get('repeat_language', False))
        result['implied_issue'] = str(result.get('implied_issue', ''))[:200]
    return result


def enrich(cfg: Config, df: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Enrich cleaned complaints with category, severity, sentiment, language, etc.

    Rules enrichment always runs. LLM enrichment runs if provider is available.

    Args:
        cfg: Config object
        df: Optional DataFrame to enrich (if None, loads from clean.csv)

    Returns:
        Tuple of (enriched DataFrame, report dict)
    """
    paths = get_paths(cfg)

    if df is None:
        df = pd.read_csv(paths.clean, dtype=str, keep_default_na=False, encoding='utf-8')

    original_count = len(df)
    report = {
        'input_rows': original_count,
        'rules_enriched': 0,
        'llm_enriched': 0,
        'llm_fallback': 0,
        'output_rows': 0,
        'llm_stats': {},
    }

    # Initialize LLM client
    client = LLMClient.from_env(cfg)
    report['llm_provider'] = client.provider_name
    report['llm_available'] = client.available

    # Ensure text_norm column exists
    if 'text_norm' not in df.columns:
        text_col = cfg.role('text')
        if text_col in df.columns:
            df['text_norm'] = df[text_col]
        else:
            df['text_norm'] = ''

    # Enrich each row
    enriched_rows = []
    for _, row in df.iterrows():
        text = row.get('text_norm', '') or row.get(cfg.role('text'), '')

        # Rules enrichment (always runs)
        rules_result = _rules_classify(text, cfg)
        report['rules_enriched'] += 1

        # LLM enrichment (if available)
        llm_result = _llm_classify(text, cfg, client)
        if llm_result:
            report['llm_enriched'] += 1
            result = llm_result
        else:
            report['llm_fallback'] += 1
            result = rules_result

        # Combine with original row
        enriched_row = row.to_dict()
        enriched_row.update(result)
        enriched_rows.append(enriched_row)

    enriched_df = pd.DataFrame(enriched_rows)

    # Ensure all required columns exist
    required_cols = ['category', 'severity', 'sentiment', 'language', 'repeat_language', 'implied_issue', 'enrich_source']
    for col in required_cols:
        if col not in enriched_df.columns:
            enriched_df[col] = 'N/A' if col != 'severity' else 1

    # Sort by complaint_id ascending
    id_col = cfg.role('id')
    enriched_df = enriched_df.sort_values(id_col).reset_index(drop=True)

    report['output_rows'] = len(enriched_df)
    report['llm_stats'] = client.stats()

    # Write outputs
    write_csv(paths.enriched, enriched_df.to_dict('records'))
    write_json(paths.enrich_report, report)

    logger.info(
        "Enriched %d rows (rules: %d, llm: %d, fallback: %d)",
        original_count, report['rules_enriched'], report['llm_enriched'], report['llm_fallback']
    )

    return enriched_df, report


def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    """Pipeline entry point for enrichment.

    Args:
        cfg: Config object
        force: If True, re-run enrichment even if enriched.csv exists
        limit: Reserved for future use

    Returns:
        Path to enriched.csv
    """
    paths = get_paths(cfg)

    if paths.enriched.exists() and not force:
        logger.info("Skipping enrich; %s already exists (use --force to re-run)", paths.enriched)
        return paths.enriched

    df, _ = enrich(cfg)
    logger.info("Enrichment complete: %s", paths.enriched)
    return paths.enriched
