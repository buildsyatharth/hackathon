"""Pattern detection module for GrievanceIQ Part 4.

Computes flags.csv (is_repeat, closed_not_fixed, etc.) and patterns.json
(cluster trends, spikes, hotspots, CNF/repeat rates, emerging clusters).
No LLM, no domain words hardcoded. All dimensions from config.
"""

from __future__ import annotations

from typing import Any
from pathlib import Path
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from scipy.stats import hypergeom

from giq.config_loader import Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)

RNG = 42


def compute_flags(cfg: Config, df: pd.DataFrame) -> pd.DataFrame:
    id_col = cfg.role('id')
    ts_col = cfg.role('timestamp')
    cust_col = cfg.role('customer')
    resolved_col = cfg.role('resolved_at')
    window_days = int(cfg.repeat_window_days)

    df = df.copy()
    df['_dt'] = pd.to_datetime(df[ts_col], errors='coerce')
    df['_resolved_dt'] = pd.to_datetime(df[resolved_col], errors='coerce') if resolved_col in df.columns else pd.NaT
    df = df.sort_values([cust_col, '_dt']).reset_index(drop=True)

    n = len(df)
    is_repeat = [False] * n
    prior_id = [''] * n
    days_since_prior = [0.0] * n
    cnf = [False] * n

    for cust, group in df.groupby(cust_col):
        group_sorted = group.sort_values('_dt')
        sorted_indices = group_sorted.index.tolist()
        cat_positions = defaultdict(list)

        for pos, idx in enumerate(sorted_indices):
            row = df.loc[idx]
            cat = row['category']
            dt = row['_dt']
            cid = row[id_col]

            best_prior_idx = -1
            best_prior_dt = None
            best_days = None
            for p_pos, p_idx, p_dt in cat_positions[cat]:
                if p_dt is not None and dt is not None and p_dt < dt:
                    delta = (dt - p_dt).total_seconds() / 86400.0
                    if 0 < delta <= window_days:
                        if best_prior_dt is None or p_dt > best_prior_dt:
                            best_prior_dt = p_dt
                            best_prior_idx = p_idx
                            best_days = delta

            full_pos = df.index.get_loc(idx)
            if best_prior_idx >= 0:
                is_repeat[full_pos] = True
                prior_id[full_pos] = str(df.loc[best_prior_idx, id_col])
                days_since_prior[full_pos] = round(best_days, 2)

            cat_positions[cat].append((pos, idx, dt))

    for cust, group in df.groupby(cust_col):
        group_sorted = group.sort_values('_dt')
        for _, row_a in group_sorted.iterrows():
            if row_a['status_group'] != 'closed':
                continue
            resolved_dt = row_a['_resolved_dt']
            if pd.isna(resolved_dt):
                continue
            cat_a = row_a['category']
            a_id = row_a[id_col]
            a_idx = row_a.name

            for _, row_b in group_sorted.iterrows():
                if row_b[id_col] == a_id:
                    continue
                if row_b['category'] != cat_a:
                    continue
                b_dt = row_b['_dt']
                if pd.isna(b_dt):
                    continue
                if resolved_dt < b_dt:
                    delta = (b_dt - resolved_dt).total_seconds() / 86400.0
                    if 0 < delta <= window_days:
                        full_pos = df.index.get_loc(a_idx)
                        cnf[full_pos] = True
                        break

    repeat_counts = defaultdict(int)
    for i, is_r in enumerate(is_repeat):
        if is_r:
            cust = df.iloc[i][cust_col]
            repeat_counts[cust] += 1

    customer_repeat_count = [repeat_counts.get(df.iloc[i][cust_col], 0) for i in range(n)]

    flags_df = pd.DataFrame({
        'complaint_id': df[id_col].astype(str).tolist(),
        'is_repeat': is_repeat,
        'prior_complaint_id': prior_id,
        'days_since_prior': days_since_prior,
        'closed_not_fixed': cnf,
        'customer_repeat_count': customer_repeat_count,
    })
    return flags_df


def compute_hotspots(
    cfg: Config,
    df: pd.DataFrame,
    clusters_df: pd.DataFrame,
) -> list[dict]:
    thresholds = cfg.thresholds
    min_count = int(thresholds.get('hotspot_min_count', 10))
    min_lift = float(thresholds.get('hotspot_min_lift', 2.5))
    alpha = float(thresholds.get('hotspot_alpha', 0.01))
    dimensions = cfg.dimensions

    n_total = len(df)
    if n_total == 0:
        return []

    cluster_map = dict(zip(clusters_df['complaint_id'].astype(str), clusters_df['cluster_id'].astype(int)))
    df = df.copy()
    df['_cluster_id'] = df['complaint_id'].astype(str).map(cluster_map).fillna(-1).astype(int)

    cluster_ids = sorted([c for c in df['_cluster_id'].unique() if c != -1])
    if not cluster_ids:
        return []

    test_count = 0
    for cid in cluster_ids:
        for dim in dimensions:
            if dim not in df.columns:
                continue
            vals = df[df['_cluster_id'] == cid][dim].dropna().unique()
            test_count += len([v for v in vals if str(v) != 'N/A'])
    if test_count == 0:
        return []

    hotspots = []
    for cid in cluster_ids:
        cluster_mask = df['_cluster_id'] == cid
        cluster_df = df[cluster_mask]
        n_cluster = len(cluster_df)
        if n_cluster == 0:
            continue

        for dim in dimensions:
            if dim not in df.columns:
                continue
            overall_counts = df[dim].value_counts()
            for value, count_in_cluster in cluster_df[dim].value_counts().items():
                if value == 'N/A' or pd.isna(value):
                    continue
                count_in_cluster = int(count_in_cluster)
                if count_in_cluster < min_count:
                    continue
                share_in_cluster = count_in_cluster / n_cluster
                count_overall = int(overall_counts.get(value, 0))
                if count_overall == 0:
                    continue
                share_overall = count_overall / n_total
                lift = share_in_cluster / share_overall if share_overall > 0 else 0.0
                if lift < min_lift:
                    continue

                k = count_in_cluster
                N = n_total
                K = count_overall
                n_draw = n_cluster
                try:
                    p_val = float(hypergeom.sf(k - 1, N, K, n_draw))
                except Exception:
                    p_val = 1.0

                p_adj = min(1.0, p_val * test_count)
                if p_adj <= alpha:
                    hotspots.append({
                        'cluster_id': int(cid),
                        'dimension': dim,
                        'value': str(value),
                        'count': count_in_cluster,
                        'share_in_cluster': round(share_in_cluster, 4),
                        'share_overall': round(share_overall, 4),
                        'lift': round(lift, 4),
                        'p_adj': round(p_adj, 6),
                    })

    return hotspots


def compute_temporal_pattern(
    df: pd.DataFrame,
    cluster_mask: pd.Series,
    cfg: Config,
) -> str:
    thresholds = cfg.thresholds
    one_off_days = int(thresholds.get('one_off_days', 3))
    one_off_share = float(thresholds.get('one_off_share', 0.7))
    burst_days = int(thresholds.get('burst_days', 28))
    burst_share = float(thresholds.get('burst_share', 0.6))

    cluster_df = df[cluster_mask].copy()
    if len(cluster_df) == 0:
        return 'diffuse'

    dts = pd.to_datetime(cluster_df['created_date'], errors='coerce').dropna()
    if len(dts) == 0:
        return 'diffuse'

    dt_min = dts.min()
    dt_max = dts.max()
    total_span = (dt_max - dt_min).days + 1

    if total_span <= one_off_days:
        return 'one_off_event'

    dts_sorted = dts.sort_values()
    for i in range(len(dts_sorted)):
        window_end = dts_sorted.iloc[i] + pd.Timedelta(days=one_off_days)
        count_in_window = ((dts_sorted >= dts_sorted.iloc[i]) & (dts_sorted <= window_end)).sum()
        if count_in_window / len(dts_sorted) >= one_off_share:
            return 'one_off_event'

    for i in range(len(dts_sorted)):
        window_end = dts_sorted.iloc[i] + pd.Timedelta(days=burst_days)
        count_in_window = ((dts_sorted >= dts_sorted.iloc[i]) & (dts_sorted <= window_end)).sum()
        if count_in_window / len(dts_sorted) >= burst_share:
            return 'burst'

    week_starts = pd.to_datetime(cluster_df['week_start'], errors='coerce').dropna().unique()
    if len(week_starts) > 0:
        ws_min = week_starts.min()
        ws_max = week_starts.max()
        total_weeks = ((ws_max - ws_min).days // 7) + 1
        if total_weeks > 0 and len(week_starts) / total_weeks >= 0.60:
            return 'persistent'

    return 'diffuse'


def detect(cfg: Config, df: pd.DataFrame, clusters_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    flags_df = compute_flags(cfg, df)
    cluster_map = dict(zip(clusters_df['complaint_id'].astype(str), clusters_df['cluster_id'].astype(int)))
    df = df.copy()
    df['_cluster_id'] = df['complaint_id'].astype(str).map(cluster_map).fillna(-1).astype(int)
    flag_map = dict(zip(flags_df['complaint_id'].astype(str), flags_df.to_dict('records')))
    for i, row in df.iterrows():
        cid = str(row['complaint_id'])
        if cid in flag_map:
            for k, v in flag_map[cid].items():
                if k != 'complaint_id':
                    df.at[i, k] = v
    cluster_ids = sorted([c for c in df['_cluster_id'].unique() if c != -1])
    cluster_trends = []
    spikes = []
    for cid in cluster_ids:
        cmask = df['_cluster_id'] == cid
        cdf = df[cmask].copy()
        if len(cdf) == 0:
            continue
        cdf['_ws'] = pd.to_datetime(cdf['week_start'], errors='coerce')
        weekly = cdf.groupby(cdf['_ws'].dt.strftime('%Y-%m-%d')).size()
        weekly_counts = {str(k): int(v) for k, v in weekly.sort_index().items()}
        if len(weekly_counts) >= 2:
            x = np.arange(len(weekly_counts))
            y = np.array(list(weekly_counts.values()), dtype=float)
            slope = float(np.polyfit(x, y, 1)[0]) if len(x) > 1 else 0.0
        else:
            slope = 0.0
        temporal_pattern = compute_temporal_pattern(cdf, cmask, cfg)
        cluster_trends.append({
            'cluster_id': int(cid),
            'weekly_counts': weekly_counts,
            'slope': round(slope, 4),
            'temporal_pattern': temporal_pattern,
        })
        if len(weekly_counts) >= 3:
            counts = np.array(list(weekly_counts.values()), dtype=float)
            baseline = float(np.mean(counts))
            std = float(np.std(counts))
            z_threshold = float(cfg.thresholds.get('spike_zscore', 2.5))
            min_count = int(cfg.thresholds.get('spike_min_count', 8))
            for week_str, count in weekly_counts.items():
                if count < min_count:
                    continue
                z = (count - baseline) / (std + 1e-12) if std > 0 else 0.0
                if z >= z_threshold:
                    spikes.append({
                        'cluster_id': int(cid),
                        'week_start': week_str,
                        'count': int(count),
                        'baseline': round(baseline, 2),
                        'zscore': round(z, 2),
                    })
    hotspots = compute_hotspots(cfg, df, clusters_df)
    overall_cnf_rate = float(flags_df['closed_not_fixed'].mean()) if len(flags_df) > 0 else 0.0
    overall_repeat_rate = float(flags_df['is_repeat'].mean()) if len(flags_df) > 0 else 0.0
    cnf_by_cluster = []
    repeat_by_cluster = []
    for cid in cluster_ids:
        cmask = df['_cluster_id'] == cid
        cdf = df[cmask]
        if len(cdf) == 0:
            continue
        cnf_rate = float(cdf['closed_not_fixed'].mean()) if 'closed_not_fixed' in cdf.columns else 0.0
        rep_rate = float(cdf['is_repeat'].mean()) if 'is_repeat' in cdf.columns else 0.0
        cnf_by_cluster.append({
            'cluster_id': int(cid),
            'n_closed': int((cdf['status_group'] == 'closed').sum()),
            'n_cnf': int(cdf['closed_not_fixed'].sum()) if 'closed_not_fixed' in cdf.columns else 0,
            'rate': round(cnf_rate, 4),
        })
        repeat_by_cluster.append({
            'cluster_id': int(cid),
            'rate': round(rep_rate, 4),
        })
    emerging_ratio = float(cfg.thresholds.get('emerging_ratio', 2.0))
    emerging_clusters = []
    for trend in cluster_trends:
        if trend['slope'] > 0:
            weekly = trend['weekly_counts']
            if len(weekly) >= 2:
                vals = list(weekly.values())
                recent = np.array(vals[-3:])
                earlier = np.array(vals[:-3]) if len(vals) > 3 else np.array(vals[:-1])
                if len(earlier) > 0 and np.mean(earlier) > 0:
                    if np.mean(recent) / np.mean(earlier) >= emerging_ratio:
                        emerging_clusters.append(trend['cluster_id'])
    patterns = {
        'meta': {
            'n_clusters': len(cluster_ids),
            'total_complaints': len(df),
            'overall_cnf_rate': round(overall_cnf_rate, 4),
            'overall_repeat_rate': round(overall_repeat_rate, 4),
        },
        'cluster_trends': cluster_trends,
        'spikes': spikes,
        'hotspots': hotspots,
        'closed_not_fixed': {
            'overall_rate': round(overall_cnf_rate, 4),
            'by_cluster': cnf_by_cluster,
        },
        'repeat': {
            'overall_rate': round(overall_repeat_rate, 4),
            'by_cluster': repeat_by_cluster,
        },
        'emerging_clusters': sorted(emerging_clusters),
    }
    return flags_df, patterns


def run(cfg: Config, *, force: bool = False, limit: int | None = None, **_: Any) -> Path:
    paths = get_paths(cfg)

    if paths.flags.exists() and paths.patterns.exists() and not force:
        logger.info("Skipping patterns; outputs already exist (use --force to re-run)")
        return paths.patterns

    df = pd.read_csv(paths.enriched, dtype=str, keep_default_na=False, encoding='utf-8')
    clusters_df = pd.read_csv(paths.clusters, dtype=str, keep_default_na=False, encoding='utf-8')

    flags_df, patterns = detect(cfg, df, clusters_df)

    write_csv(paths.flags, flags_df.to_dict('records'))
    write_json(paths.patterns, patterns)

    logger.info(
        "Pattern detection complete: %d hotspots, CNF rate=%.4f, repeat rate=%.4f",
        len(patterns['hotspots']),
        patterns['meta']['overall_cnf_rate'],
        patterns['meta']['overall_repeat_rate'],
    )

    return paths.patterns