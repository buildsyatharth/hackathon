"""Embedding module for GrievanceIQ Part 4.

Default backend: tfidf (char n-grams + TruncatedSVD, 64 dims, random_state=42).
Other backends are opt-in via config only. No torch / sentence-transformers.
"""

from __future__ import annotations

from typing import Any
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from giq.config_loader import Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def embed_texts(cfg: Config, texts: list[str]) -> np.ndarray:
    """Embed a list of texts into L2-normalised float32 vectors.

    Args:
        cfg: Config object (reads cfg.embedding.backend, cfg.embedding.tfidf_svd_dims)
        texts: List of text strings to embed.

    Returns:
        np.ndarray of shape (len(texts), d), dtype float32, L2-normalised rows.
    """
    backend = cfg.embedding.get('backend', 'auto') if hasattr(cfg, 'embedding') else 'auto'
    if backend in ('auto', 'tfidf', None):
        return _embed_tfidf(cfg, texts)
    # Any other backend is opt-in only; we do not install torch/sentence-transformers.
    logger.warning("Embedding backend '%s' not available, falling back to tfidf", backend)
    return _embed_tfidf(cfg, texts)


def _embed_tfidf(cfg: Config, texts: list[str]) -> np.ndarray:
    """TF-IDF char n-grams (3-5) + TruncatedSVD to tfidf_svd_dims, L2-normalised."""
    n_dims = int(cfg.embedding.get('tfidf_svd_dims', 64)) if hasattr(cfg, 'embedding') else 64
    rng = 42

    if not texts:
        return np.zeros((0, n_dims), dtype=np.float32)

    vectorizer = TfidfVectorizer(
        analyzer='char',
        ngram_range=(3, 5),
        min_df=1,
        max_df=1.0,
        lowercase=True,
    )
    tfidf = vectorizer.fit_transform(texts)

    n_features = tfidf.shape[1]
    n_components = min(n_dims, max(1, n_features - 1)) if n_features > 1 else 1
    svd = TruncatedSVD(n_components=n_components, random_state=rng)
    reduced = svd.fit_transform(tfidf)

    # Pad to n_dims if SVD produced fewer components
    if reduced.shape[1] < n_dims:
        padding = np.zeros((reduced.shape[0], n_dims - reduced.shape[1]), dtype=reduced.dtype)
        reduced = np.hstack([reduced, padding])

    normalized = normalize(reduced, norm='l2')
    return normalized.astype(np.float32)


# ---------------------------------------------------------------------------
# Pipeline entry point
# ---------------------------------------------------------------------------

def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    """Pipeline entry point: compute embeddings for enriched.csv rows.

    Embeds unique texts, maps back to all rows, writes embeddings.npy.
    """
    paths = get_paths(cfg)

    if paths.embeddings.exists() and not force:
        logger.info("Skipping embed; %s already exists (use --force to re-run)", paths.embeddings)
        return paths.embeddings

    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False, encoding='utf-8')

    text_col = 'text_norm' if 'text_norm' in df.columns else cfg.role('text')
    texts = df[text_col].fillna('').astype(str).tolist()

    # Embed unique texts, then map back to all rows
    unique_texts = list(dict.fromkeys(texts))
    unique_embeddings = embed_texts(cfg, unique_texts)

    text_to_idx = {t: i for i, t in enumerate(unique_texts)}
    embeddings = np.vstack([unique_embeddings[text_to_idx[t]] for t in texts])

    np.save(paths.embeddings, embeddings)

    logger.info(
        "Embedded %d unique texts -> %d rows, shape=%s, dtype=%s",
        len(unique_texts), len(embeddings), embeddings.shape, embeddings.dtype,
    )
    return paths.embeddings