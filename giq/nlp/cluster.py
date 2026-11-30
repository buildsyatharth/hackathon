"""Clustering module for GrievanceIQ Part 4.

Clusters within each category on unique texts using HDBSCAN with
MiniBatchKMeans fallback. Reassigns noise to nearest centroid when
cosine similarity >= 0.55. Cluster ids are contiguous 0..k-1 (-1 = noise).
"""

from __future__ import annotations

from typing import Any
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN, MiniBatchKMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

from giq.config_loader import Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)

RNG = 42
NOISE_REASSIGN_COSINE = 0.55


def _row_embeddings_for_category(
    df: pd.DataFrame, embeddings: np.ndarray, cat_id: str
) -> tuple[np.ndarray, list[int], list[str]]:
    cat_mask = df['category'].values == cat_id
    row_indices = np.where(cat_mask)[0]
    if len(row_indices) == 0:
        return np.zeros((0, embeddings.shape[1])), [], []

    cat_embeddings = embeddings[row_indices]
    text_col = 'text_norm' if 'text_norm' in df.columns else 'complaint_text'
    cat_texts = df.iloc[row_indices][text_col].fillna('').astype(str).tolist()

    seen = {}
    unique_order = []
    for i, t in enumerate(cat_texts):
        if t not in seen:
            seen[t] = i
            unique_order.append(i)

    unique_embeddings = cat_embeddings[unique_order]
    unique_row_indices = row_indices[unique_order]
    unique_texts = [cat_texts[i] for i in unique_order]

    return unique_embeddings, unique_row_indices, unique_texts


def _assign_noise_to_nearest_centroid(
    embeddings: np.ndarray,
    labels: np.ndarray,
    threshold: float = NOISE_REASSIGN_COSINE,
) -> np.ndarray:
    labels = labels.copy()
    noise_mask = labels == -1
    if not noise_mask.any():
        return labels
    non_noise_mask = ~noise_mask
    if not non_noise_mask.any():
        return labels

    norm_emb = normalize(embeddings)
    noise_emb = norm_emb[noise_mask]

    cluster_ids = np.unique(labels[non_noise_mask])
    centroids = {}
    for cid in cluster_ids:
        cid_mask = labels == cid
        cent = norm_emb[cid_mask].mean(axis=0)
        centroids[cid] = cent / (np.linalg.norm(cent) + 1e-12)

    for i, row_idx in enumerate(np.where(noise_mask)[0]):
        best_cid = -1
        best_sim = -1.0
        for cid, cent in centroids.items():
            sim = float(np.dot(noise_emb[i], cent))
            if sim > best_sim:
                best_sim = sim
                best_cid = cid
        if best_sim >= threshold:
            labels[row_idx] = best_cid

    return labels


def _make_contiguous(labels: np.ndarray) -> np.ndarray:
    unique = np.unique(labels)
    mapping = {}
    next_id = 0
    for cid in unique:
        if cid == -1:
            mapping[cid] = -1
        else:
            mapping[cid] = next_id
            next_id += 1
    return np.array([mapping[c] for c in labels], dtype=int)


def _cluster_category(
    unique_embeddings: np.ndarray,
    min_cluster_size: int,
) -> np.ndarray:
    n = len(unique_embeddings)
    if n == 0:
        return np.array([], dtype=int)

    # Try HDBSCAN first
    hdb_labels = None
    try:
        hdb = HDBSCAN(
            min_cluster_size=min_cluster_size,
            metric='cosine',
            cluster_selection_method='eom',
        )
        hdb_labels = hdb.fit_predict(unique_embeddings)
    except Exception as e:
        logger.debug("HDBSCAN failed: %s", e)

    # If HDBSCAN produces acceptable results (low noise), use it
    if hdb_labels is not None:
        noise_share = float((hdb_labels == -1).sum()) / len(hdb_labels)
        n_clusters = len(set(hdb_labels)) - (1 if -1 in hdb_labels else 0)
        if n_clusters >= 1 and noise_share <= 0.70:
            return hdb_labels

    # Fallback: MiniBatchKMeans with best k by silhouette
    max_k = max(2, min(10, n // max(1, min_cluster_size)))
    best_labels = None
    best_score = -1
    for k in range(2, max_k + 1):
        if k > n:
            break
        try:
            km = MiniBatchKMeans(n_clusters=k, random_state=RNG, batch_size=min(100, n))
            km_labels = km.fit_predict(unique_embeddings)
            if len(set(km_labels)) < 2:
                continue
            score = silhouette_score(unique_embeddings, km_labels)
            if score > best_score:
                best_score = score
                best_labels = km_labels
        except Exception:
            continue

    if best_labels is not None:
        return best_labels

    # Last resort: if HDBSCAN produced something, use it even with high noise
    if hdb_labels is not None:
        return hdb_labels

    return np.zeros(n, dtype=int)


def compute_xy(embeddings: np.ndarray, n_components: int = 2) -> np.ndarray:
    if len(embeddings) == 0:
        return np.zeros((0, 2), dtype=np.float64)
    n_comp = min(n_components, embeddings.shape[1])
    if n_comp < 1:
        n_comp = 1
    svd = TruncatedSVD(n_components=n_comp, random_state=RNG)
    xy = svd.fit_transform(embeddings)
    if xy.shape[1] < 2:
        pad = np.zeros((xy.shape[0], 2 - xy.shape[1]), dtype=xy.dtype)
        xy = np.hstack([xy, pad])
    return xy


def _kmeans_fallback(
    unique_embeddings: np.ndarray,
    min_cluster_size: int,
) -> np.ndarray:
    n = len(unique_embeddings)
    if n == 0:
        return np.array([], dtype=int)
    if n == 1:
        return np.zeros(1, dtype=int)
    max_k = max(2, min(10, n // max(1, min_cluster_size)))
    best_labels = None
    best_score = -1
    for k in range(2, max_k + 1):
        if k > n:
            break
        try:
            km = MiniBatchKMeans(n_clusters=k, random_state=RNG, batch_size=min(100, n))
            km_labels = km.fit_predict(unique_embeddings)
            if len(set(km_labels)) < 2:
                continue
            score = silhouette_score(unique_embeddings, km_labels)
            if score > best_score:
                best_score = score
                best_labels = km_labels
        except Exception:
            continue
    if best_labels is not None:
        return best_labels
    # Last resort: single cluster for all
    return np.zeros(n, dtype=int)


def run_cluster(cfg, embeddings, df):
    from collections import Counter

    min_cluster_size = int(cfg.thresholds.get('min_cluster_size', 15))
    category_ids = [c['id'] for c in cfg.taxonomy.get('categories', [])]
    text_col = 'text_norm' if 'text_norm' in df.columns else 'complaint_text'

    all_cluster_infos = []
    cluster_id_map = {}
    global_cluster_id = 0
    cat_text_to_info = {}

    for cat_id in category_ids:
        unique_emb, unique_row_indices, unique_texts = _row_embeddings_for_category(
            df, embeddings, cat_id
        )
        if len(unique_emb) == 0:
            continue

        labels = _cluster_category(unique_emb, min_cluster_size)
        labels = _assign_noise_to_nearest_centroid(unique_emb, labels)

        noise_share = float((labels == -1).sum()) / len(labels) if len(labels) > 0 else 0.0
        if noise_share > 0.30:
            labels = _kmeans_fallback(unique_emb, min_cluster_size)

        labels = _make_contiguous(labels)

        for local_cid in np.unique(labels):
            if local_cid == -1:
                continue
            key = (cat_id, int(local_cid))
            if key not in cluster_id_map:
                cluster_id_map[key] = global_cluster_id
                global_cluster_id += 1

        xy = compute_xy(unique_emb)
        unique_texts_list = [str(t) for t in unique_texts]

        for local_idx, (uidx, label) in enumerate(zip(unique_row_indices, labels)):
            cid = int(label)
            global_cid = -1 if cid == -1 else cluster_id_map[(cat_id, cid)]
            t = unique_texts_list[local_idx]
            cat_text_to_info[(cat_id, t)] = {
                'cluster_id': global_cid,
                'x': float(xy[local_idx, 0]) if local_idx < xy.shape[0] else 0.0,
                'y': float(xy[local_idx, 1]) if local_idx < xy.shape[0] else 0.0,
                'membership_prob': 1.0,
            }

        for local_cid in sorted(np.unique(labels)):
            if local_cid == -1:
                continue
            mask = labels == local_cid
            member_texts = [unique_texts_list[i] for i in np.where(mask)[0]]
            member_row_indices = unique_row_indices[mask]
            member_complaint_ids = [str(df.iloc[ridx]['complaint_id']) for ridx in member_row_indices]

            word_counter = Counter()
            for t in member_texts:
                for w in t.lower().split():
                    if len(w) >= 3:
                        word_counter[w] += 1
            top_terms = [w for w, _ in word_counter.most_common(10)]

            dates = []
            for ridx in member_row_indices:
                d = str(df.iloc[ridx].get('created_date', 'N/A'))
                if d and d != 'N/A':
                    dates.append(d)
            date_min = min(dates) if dates else 'N/A'
            date_max = max(dates) if dates else 'N/A'

            all_cluster_infos.append({
                'cluster_id': cluster_id_map[(cat_id, int(local_cid))],
                'size': int(mask.sum()),
                'label': f'{cat_id}-cluster-{int(local_cid)}',
                'top_terms': top_terms,
                'dominant_category': cat_id,
                'sample_ids': member_complaint_ids[:5],
                'date_min': date_min,
                'date_max': date_max,
            })

    # Build final rows for ALL df rows by (category, text) lookup
    final_rows = []
    for _, row in df.iterrows():
        cid = str(row['complaint_id'])
        cat = str(row.get('category', ''))
        t = str(row.get(text_col, ''))
        info = cat_text_to_info.get((cat, t))
        if info is not None:
            final_rows.append({
                'complaint_id': cid,
                'cluster_id': info['cluster_id'],
                'x': info['x'],
                'y': info['y'],
                'membership_prob': info['membership_prob'],
            })
        else:
            final_rows.append({
                'complaint_id': cid,
                'cluster_id': -1,
                'x': 0.0,
                'y': 0.0,
                'membership_prob': 1.0,
            })

    clusters_df = pd.DataFrame(final_rows)
    if len(clusters_df) > 0:
        clusters_df = clusters_df[['complaint_id', 'cluster_id', 'x', 'y', 'membership_prob']]

    valid_mask = clusters_df['cluster_id'].values != -1
    silhouette = float('nan')
    if valid_mask.sum() > 1 and len(np.unique(clusters_df.loc[valid_mask, 'cluster_id'])) > 1:
        valid_emb = embeddings[valid_mask]
        valid_labels = clusters_df.loc[valid_mask, 'cluster_id'].values.astype(int)
        try:
            silhouette = float(silhouette_score(valid_emb, valid_labels))
        except Exception:
            silhouette = float('nan')

    n_clusters = len([c for c in clusters_df['cluster_id'].unique() if c != -1])
    n_noise = int((clusters_df['cluster_id'] == -1).sum())
    noise_share = n_noise / len(clusters_df) if len(clusters_df) > 0 else 0.0

    summary = {
        'meta': {
            'n_clusters': n_clusters,
            'noise_share': round(noise_share, 4),
            'silhouette': round(silhouette, 4) if not np.isnan(silhouette) else None,
            'embedding_backend': cfg.embedding.get('backend', 'tfidf') if hasattr(cfg, 'embedding') else 'tfidf',
        },
        'clusters': sorted(all_cluster_infos, key=lambda c: c['cluster_id']),
    }

    return clusters_df, summary


def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    paths = get_paths(cfg)

    if paths.clusters.exists() and paths.cluster_summary.exists() and not force:
        logger.info("Skipping cluster; outputs already exist (use --force to re-run)")
        return paths.clusters

    embeddings = np.load(paths.embeddings)
    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False, encoding='utf-8')

    clusters_df, summary = run_cluster(cfg, embeddings, df)

    write_csv(paths.clusters, clusters_df.to_dict('records'))
    write_json(paths.cluster_summary, summary)

    logger.info(
        "Clustering complete: %d clusters, noise share=%.4f, silhouette=%s",
        summary['meta']['n_clusters'],
        summary['meta']['noise_share'],
        summary['meta']['silhouette'],
    )
    print(f"CHECKPOINT: cluster count={summary['meta']['n_clusters']}, noise %={summary['meta']['noise_share']*100:.1f}%")

    return paths.clusters