"""Live, in-memory GrievanceIQ pipeline.

Every stage is a pure function operating on in-memory pandas DataFrames -- no
stage depends on a pre-generated CSV/JSON file existing on disk. Fitted models
(vectorizer / SVD / cluster model) are persisted with joblib so new complaints
can be scored later.

Outputs are written to ``outputs/<run_id>/`` and mirrored to ``outputs/latest``.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from collections import defaultdict, Counter
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from giq.config_loader import load_config, Config
from giq.io_utils import write_csv, write_json
from giq.logging_utils import get_logger
from giq.paths import get_paths

from giq.data.cleaner import clean as cleaner_clean
from giq.llm.enrich import enrich as enrich_enrich
from giq.nlp.cluster import run_cluster as cluster_run_cluster
from giq.patterns.detect import detect as detect_patterns
from giq.rootcause.engine import (
    _build_rules_explanation,
    _top_dimension_hint,
    _build_llm_prompt,
    _validate_llm_output,
    _parse_date,
)
from giq.llm.client import LLMClient
from giq.prevention.engine import (
    PreventionAction,
    _build_action_from_root_cause,
    _build_cnf_guard_actions,
    _build_alerts,
)

logger = get_logger(__name__)

# Repository-root-relative so the pipeline writes/reads outputs and uploads
# next to the repo (where ``app/streamlit_app.py`` looks) regardless of the
# current working directory Streamlit is launched from.
_REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_ROOT = _REPO_ROOT / "outputs"
UPLOADS_ROOT = _REPO_ROOT / "uploads"


class PipelineError(Exception):
    """Raised when a pipeline stage fails, with the stage name included."""
    pass

CATEGORY_DISPLAY = {
    "network_fault": "Network",
    "billing_error": "Billing",
    "sim_kyc_activation": "SIM & KYC",
    "plan_missell": "Plan",
    "recharge_payment_failure": "Recharge & Payment",
    "mnp_porting": "MNP & Porting",
    "agent_behavior": "Agent behavior",
    "other": "General",
}

STAGE_ORDER = [
    "clean",
    "enrich",
    "embed",
    "cluster",
    "patterns",
    "root_causes",
    "actions",
    "evaluation",
]


@dataclass
class PipelineResult:
    run_id: str
    config_path: str
    cfg: Config
    clean: pd.DataFrame
    clean_report: dict
    enriched: pd.DataFrame
    enrich_report: dict
    embeddings: np.ndarray
    clusters: pd.DataFrame
    cluster_summary: dict
    flags: pd.DataFrame
    patterns: dict
    root_causes: list[dict]
    actions: list[dict]
    alerts: list[dict]
    evaluation: dict
    models_dir: Path
    run_dir: Path
    created_at: str






# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def _persist_models(models_dir: Path, vectorizer, svd, cluster_model):
    models_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(vectorizer, models_dir / "vectorizer.joblib")
    joblib.dump(svd, models_dir / "svd.joblib")
    if cluster_model is not None:
        joblib.dump(cluster_model, models_dir / "cluster_model.joblib")


def _write_run_outputs(
    run_dir: Path,
    clean_df, clean_report,
    enriched_df, enrich_report,
    embeddings,
    clusters_df, cluster_summary,
    flags_df, patterns,
    root_causes, actions, alerts, evaluation,
):
    run_dir.mkdir(parents=True, exist_ok=True)
    write_csv(run_dir / "clean.csv", clean_df.to_dict("records"))
    write_json(run_dir / "clean_report.json", clean_report)
    write_csv(run_dir / "enriched.csv", enriched_df.to_dict("records"))
    write_json(run_dir / "enrich_report.json", enrich_report)
    np.save(run_dir / "embeddings.npy", embeddings)
    write_csv(run_dir / "clusters.csv", clusters_df.to_dict("records"))
    write_json(run_dir / "cluster_summary.json", cluster_summary)
    write_csv(run_dir / "flags.csv", flags_df.to_dict("records"))
    write_json(run_dir / "patterns.json", patterns)
    write_json(run_dir / "root_causes.json", root_causes)
    write_json(run_dir / "actions.json", actions)
    write_json(run_dir / "alerts.json", alerts)
    write_json(run_dir / "evaluation.json", evaluation)


def _remove_dir(path: Path) -> None:
    """Remove a directory tree, tolerating Windows read-only/locked files."""
    import stat

    def _onerror(func, p, exc_info):
        try:
            os.chmod(p, stat.S_IWRITE)
        except OSError:
            pass
        func(p)

    if path.exists():
        shutil.rmtree(path, onerror=_onerror)


def _mirror_latest(run_dir: Path):
    latest_dir = OUTPUTS_ROOT / "latest"
    try:
        _remove_dir(latest_dir)
        shutil.copytree(run_dir, latest_dir)
        (OUTPUTS_ROOT / "latest_run_id.txt").write_text(
            run_dir.name, encoding="utf-8"
        )
    except OSError as exc:  # pragma: no cover - environment file locking
        logger.warning("Could not mirror outputs/latest: %s", exc)
        # Still record the run id so the app can locate outputs/<run_id>/ directly.
        (OUTPUTS_ROOT / "latest_run_id.txt").write_text(
            run_dir.name, encoding="utf-8"
        )


def run_pipeline(
    raw_df: pd.DataFrame,
    config_path: Optional[str] = None,
    progress_cb: Optional[Callable[[str, float], None]] = None,
) -> PipelineResult:
    """Run the full GrievanceIQ pipeline live on ``raw_df``.

    Args:
        raw_df: Raw complaints DataFrame.
        config_path: Path to YAML config (default ``config/telecom.yaml``).
        progress_cb: Called as ``progress_cb(stage_name, pct)`` after each stage.

    Returns:
        A :class:`PipelineResult` with every stage computed in memory and
        persisted under ``outputs/<run_id>/`` (mirrored to ``outputs/latest``).
    """
    config_path = config_path or "config/telecom.yaml"
    cfg = load_config(config_path)

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    run_dir = OUTPUTS_ROOT / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    models_dir = run_dir / "models"

    total = len(STAGE_ORDER)
    clean_df = enriched_df = None
    clean_report = enrich_report = {}
    embeddings = vectorizer = svd = cluster_model = None
    clusters_df = cluster_summary = None
    flags_df = patterns = None
    root_causes = actions = alerts = []
    evaluation = {}

    for i, stage_name in enumerate(STAGE_ORDER):
        pct = (i + 1) / total * 100.0
        try:
            if stage_name == "clean":
                clean_df, clean_report = clean_stage(cfg, raw_df)
            elif stage_name == "enrich":
                enriched_df, enrich_report = enrich_stage(cfg, clean_df)
            elif stage_name == "embed":
                embeddings, vectorizer, svd = embed_stage(cfg, enriched_df)
            elif stage_name == "cluster":
                clusters_df, cluster_summary, cluster_model = cluster_stage(
                    cfg, embeddings, enriched_df
                )
            elif stage_name == "patterns":
                flags_df, patterns = patterns_stage(cfg, enriched_df, clusters_df)
                cluster_summary = attach_cluster_names(
                    cfg, cluster_summary, patterns, enriched_df
                )
            elif stage_name == "root_causes":
                root_causes = root_causes_stage(
                    cfg, enriched_df, clusters_df, patterns, flags_df, cluster_summary
                )
            elif stage_name == "actions":
                actions, alerts = actions_stage(cfg, root_causes, patterns, enriched_df)
            elif stage_name == "evaluation":
                evaluation = evaluation_stage(cfg, root_causes, patterns)
        except Exception as exc:
            logger.error(
                "Pipeline failed at stage '%s': %s", stage_name, exc, exc_info=True
            )
            raise PipelineError(f"Failed at stage '{stage_name}': {exc}") from exc

        if progress_cb:
            progress_cb(stage_name, pct)

    _persist_models(models_dir, vectorizer, svd, cluster_model)
    _write_run_outputs(
        run_dir, clean_df, clean_report, enriched_df, enrich_report,
        embeddings, clusters_df, cluster_summary,
        flags_df, patterns, root_causes, actions, alerts, evaluation,
    )
    _mirror_latest(run_dir)

    result = PipelineResult(
        run_id=run_id,
        config_path=config_path,
        cfg=cfg,
        clean=clean_df,
        clean_report=clean_report,
        enriched=enriched_df,
        enrich_report=enrich_report,
        embeddings=embeddings,
        clusters=clusters_df,
        cluster_summary=cluster_summary,
        flags=flags_df,
        patterns=patterns,
        root_causes=root_causes,
        actions=actions,
        alerts=alerts,
        evaluation=evaluation,
        models_dir=models_dir,
        run_dir=run_dir,
        created_at=datetime.now().isoformat(),
    )
    logger.info(
        "Pipeline run %s complete: %d complaints, %d clusters, %d actions",
        run_id, len(clean_df), cluster_summary.get("meta", {}).get("n_clusters", 0),
        len(actions),
    )
    return result


def actions_stage(
    cfg: Config,
    root_causes: list[dict],
    patterns: dict,
    enriched_df: pd.DataFrame,
) -> tuple[list[dict], list[dict]]:
    action_objs: list[PreventionAction] = []
    for rc in root_causes:
        action = _build_action_from_root_cause(rc, patterns, enriched_df, cfg)
        if action:
            action_objs.append(action)
    cnf_actions = _build_cnf_guard_actions(root_causes, patterns, enriched_df, cfg)
    action_objs.extend(cnf_actions)

    score_map = {rc["cluster_id"]: rc["systemic_score"] for rc in root_causes}
    for a in action_objs:
        if a.action_id.startswith("ACT-CNF-"):
            score_map[a.cluster_id] = min(score_map.get(a.cluster_id, 0), 50)

    action_objs.sort(
        key=lambda a: (
            -score_map.get(a.cluster_id, 0),
            -a.expected_complaints_avoided_per_month,
        )
    )
    max_actions = int(cfg.raw.get("prevention", {}).get("max_actions", 15))
    action_objs = action_objs[:max_actions]

    alerts = _build_alerts(action_objs, patterns)
    actions = [asdict(a) for a in action_objs]
    alerts = [asdict(a) for a in alerts]
    return actions, alerts


def evaluation_stage(
    cfg: Config, root_causes: list[dict], patterns: dict
) -> dict:
    """Structural evaluation; matches ground truth only when available."""
    paths = get_paths(cfg)
    structural = {
        "clusters_analyzed": len(root_causes),
        "systemic_count": sum(1 for r in root_causes if r.get("is_systemic")),
        "avg_systemic_score": round(
            sum(r.get("systemic_score", 0) for r in root_causes)
            / max(len(root_causes), 1), 2
        ),
        "ground_truth_available": paths.ground_truth.exists(),
    }
    if not paths.ground_truth.exists():
        return structural

    ground_truth = json.loads(paths.ground_truth.read_text(encoding="utf-8"))

    def _pattern_matches_root_cause(pattern, root_cause):
        pattern_dims = pattern.get("dimensions", {})
        if not pattern_dims:
            return False
        rc_dim_map = {kd["dimension"]: kd["value"] for kd in root_cause.get("key_dimensions", [])}
        for dim, val in pattern_dims.items():
            if rc_dim_map.get(dim) != val:
                return False
        ps = _parse_date(pattern.get("window_start", ""))
        pe = _parse_date(pattern.get("window_end", ""))
        rs = _parse_date(root_cause.get("time_window", {}).get("start", ""))
        re_ = _parse_date(root_cause.get("time_window", {}).get("end", ""))
        if ps and pe and rs and re_:
            if re_ < ps or rs > pe:
                return False
        return True

    details = []
    planted_total = planted_found = type_correct = 0
    red_herring_total = red_herring_flagged = 0
    for entry in ground_truth:
        pattern_id = entry.get("pattern_id", "")
        kind = entry.get("kind", "")
        expected_type = entry.get("expected_root_cause_type")
        matched_root_cause = None
        for rc in root_causes:
            if _pattern_matches_root_cause(entry, rc):
                matched_root_cause = rc
                break
        matched = matched_root_cause is not None
        type_match = False
        if matched and expected_type is not None:
            type_match = matched_root_cause.get("root_cause_type") == expected_type
        details.append({
            "pattern_id": pattern_id,
            "kind": kind,
            "matched": matched,
            "matched_cluster_id": (
                matched_root_cause["cluster_id"] if matched_root_cause else None
            ),
            "root_cause_type": (
                matched_root_cause.get("root_cause_type") if matched_root_cause else None
            ),
            "expected_root_cause_type": expected_type,
            "type_match": type_match,
        })
        if kind == "planted":
            planted_total += 1
            if matched:
                planted_found += 1
                if type_match:
                    type_correct += 1
        elif kind == "red_herring":
            red_herring_total += 1
            if not matched:
                red_herring_flagged += 1

    recall = planted_found / planted_total if planted_total else 0.0
    type_accuracy = type_correct / planted_found if planted_found else 0.0
    structural.update({
        "planted_total": planted_total,
        "planted_found": planted_found,
        "recall": round(recall, 4),
        "red_herring_total": red_herring_total,
        "red_herring_flagged": red_herring_flagged,
        "type_accuracy": round(type_accuracy, 4),
        "details": details,
    })
    return structural


def root_causes_stage(
    cfg: Config,
    enriched_df: pd.DataFrame,
    clusters_df: pd.DataFrame,
    patterns: dict,
    flags_df: pd.DataFrame,
    cluster_summary: dict,
) -> list[dict]:
    cluster_ids = [c["cluster_id"] for c in cluster_summary.get("clusters", [])]
    max_clusters = int(cfg.raw.get("rootcause", {}).get("max_clusters", 40))
    cluster_ids = cluster_ids[:max_clusters]
    allowed_types = [t["id"] for t in cfg.taxonomy.get("root_cause_types", [])]

    llm = None
    llm_available = False
    try:
        llm = LLMClient.from_env(cfg)
        llm_available = bool(llm.available)
    except Exception as e:  # pragma: no cover - depends on env
        logger.warning("LLM client unavailable: %s", e)

    root_causes = []
    for cluster_id in cluster_ids:
        facts = compute_cluster_facts(
            cfg, cluster_id, enriched_df, clusters_df, patterns, flags_df
        )

        category = "other"
        cluster_label = f"cluster-{cluster_id}"
        for cinfo in cluster_summary.get("clusters", []):
            if cinfo["cluster_id"] == cluster_id:
                category = cinfo.get("dominant_category", "other")
                cluster_label = cinfo.get("label", cluster_label)
                break

        result = None
        if llm_available and llm is not None:
            try:
                system_prompt, user_prompt = _build_llm_prompt(facts, allowed_types)
                llm_result = llm.complete_json(
                    system_prompt, user_prompt, namespace="rootcause"
                )
                if llm_result is not None and _validate_llm_output(
                    llm_result, facts, allowed_types
                ):
                    result = {
                        "issue_summary": str(llm_result.get("issue_summary", "")),
                        "root_cause": str(llm_result.get("root_cause", "")),
                        "root_cause_type": llm_result["root_cause_type"],
                        "evidence": llm_result.get("evidence", []),
                        "confidence": float(llm_result.get("confidence", 0.5)),
                        "source": "llm",
                        "validated": True,
                    }
            except Exception as e:  # pragma: no cover - depends on env
                logger.warning("LLM call failed for cluster %d: %s", cluster_id, e)

        if result is None:
            root_cause_type = _top_dimension_hint(cfg, facts)
            result = _build_rules_explanation(facts, root_cause_type, category)
            result["source"] = "rules"
            result["validated"] = True

        root_causes.append({
            "cluster_id": cluster_id,
            "cluster_label": cluster_label,
            "category": category,
            "issue_summary": result["issue_summary"],
            "root_cause": result["root_cause"],
            "root_cause_type": result["root_cause_type"],
            "evidence": result["evidence"],
            "confidence": result["confidence"],
            "affected_complaints": facts["affected_complaints"],
            "affected_customers": facts["affected_customers"],
            "key_dimensions": facts["key_dimensions"],
            "time_window": facts["time_window"],
            "temporal_pattern": facts["temporal_pattern"],
            "closed_not_fixed_rate": round(facts["cnf_rate"], 4),
            "repeat_rate": round(facts["repeat_rate"], 4),
            "ineffective_fixes": facts["ineffective_fixes"],
            "systemic_score": facts["systemic_score"],
            "is_systemic": facts["is_systemic"],
            "source": result["source"],
            "validated": result["validated"],
        })

    root_causes.sort(key=lambda r: r["systemic_score"], reverse=True)
    return root_causes


def compute_cluster_facts(
    cfg: Config,
    cluster_id: int,
    enriched_df: pd.DataFrame,
    clusters_df: pd.DataFrame,
    patterns: dict | None,
    flags_df: pd.DataFrame,
) -> dict:
    """In-memory equivalent of ``rootcause.engine.build_cluster_facts``.

    Operates on the passed DataFrames instead of reading processed files.
    """
    cluster_map = dict(zip(
        clusters_df["complaint_id"].astype(str),
        clusters_df["cluster_id"].astype(int),
    ))
    enriched = enriched_df.copy()
    enriched["_cluster_id"] = (
        enriched["complaint_id"].astype(str).map(cluster_map).fillna(-1).astype(int)
    )
    cmask = enriched["_cluster_id"] == cluster_id
    cdf = enriched[cmask]

    if len(cdf) == 0:
        return {
            "cluster_id": cluster_id,
            "key_dimensions": [],
            "dimensions": {},
            "affected_complaints": [],
            "affected_customers": [],
            "time_window": {"start": None, "end": None},
            "temporal_pattern": "diffuse",
            "ineffective_fixes": [],
            "cnf_rate": 0.0,
            "repeat_rate": 0.0,
            "max_lift": 0.0,
            "cluster_share": 0.0,
            "temporal_signal": 0,
            "systemic_score": 0.0,
            "is_systemic": False,
            "n_complaints": 0,
        }

    key_dimensions = []
    if patterns and "hotspots" in patterns:
        for h in patterns["hotspots"]:
            if h["cluster_id"] == cluster_id:
                key_dimensions.append({
                    "dimension": h["dimension"],
                    "value": h["value"],
                    "share_in_cluster": h["share_in_cluster"],
                    "lift": h["lift"],
                })
    key_dimensions.sort(key=lambda d: d["lift"], reverse=True)

    dimensions = {}
    for dim in cfg.dimensions:
        if dim in cdf.columns:
            vals = cdf[dim].value_counts()
            dim_vals = [
                str(v) for v in vals.index
                if str(v) != "N/A" and pd.notna(v)
            ]
            if dim_vals:
                dimensions[dim] = dim_vals

    affected_complaints = sorted(cdf["complaint_id"].astype(str).tolist())
    affected_customers = sorted(cdf["customer_id"].astype(str).unique().tolist())

    dts = pd.to_datetime(cdf["created_date"], errors="coerce").dropna()
    if len(dts) > 0:
        time_window = {
            "start": dts.min().strftime("%Y-%m-%d"),
            "end": dts.max().strftime("%Y-%m-%d"),
        }
    else:
        time_window = {"start": None, "end": None}

    temporal_pattern = "diffuse"
    if patterns and "cluster_trends" in patterns:
        for trend in patterns["cluster_trends"]:
            if trend["cluster_id"] == cluster_id:
                temporal_pattern = trend.get("temporal_pattern", "diffuse")
                break

    flag_map = dict(zip(
        flags_df["complaint_id"].astype(str), flags_df.to_dict("records")
    ))
    note_counter = Counter()
    cnf_complaints = []
    for cid in affected_complaints:
        if cid in flag_map:
            flag = flag_map[cid]
            is_cnf = flag.get("closed_not_fixed")
            if is_cnf == "True" or is_cnf is True:
                cnf_complaints.append(cid)
                match = cdf[cdf["complaint_id"] == cid]
                if len(match) > 0:
                    note = str(match.iloc[0].get("resolution_note", ""))
                    note_counter[note] += 1

    ineffective_fixes = []
    total_cnf = len(cnf_complaints)
    for note, count in note_counter.most_common():
        ineffective_fixes.append({
            "note": note,
            "count": count,
            "recurrence_rate": round(count / total_cnf, 4) if total_cnf > 0 else 0.0,
        })

    cnf_rate = total_cnf / len(cdf) if len(cdf) > 0 else 0.0
    repeat_count = int(cdf["is_repeat"].sum()) if "is_repeat" in cdf.columns else 0
    repeat_rate = repeat_count / len(cdf) if len(cdf) > 0 else 0.0

    max_lift = max((d["lift"] for d in key_dimensions), default=0.0)
    cluster_share = len(cdf) / len(enriched) if len(enriched) > 0 else 0.0

    has_spike = False
    if patterns and "spikes" in patterns:
        has_spike = any(s["cluster_id"] == cluster_id for s in patterns["spikes"])
    temporal_signal = 1 if (has_spike or temporal_pattern in ("burst", "persistent")) else 0

    systemic_score = 100 * (
        0.35 * min(max_lift, 6) / 6
        + 0.20 * cnf_rate
        + 0.20 * temporal_signal
        + 0.15 * min(cluster_share / 0.10, 1)
        + 0.10 * repeat_rate
    )
    systemic_score = round(systemic_score, 2)
    systemic_flag_score = float(cfg.thresholds.get("systemic_flag_score", 50))
    is_systemic = systemic_score >= systemic_flag_score

    return {
        "cluster_id": cluster_id,
        "key_dimensions": key_dimensions,
        "dimensions": dimensions,
        "affected_complaints": affected_complaints,
        "affected_customers": affected_customers,
        "time_window": time_window,
        "temporal_pattern": temporal_pattern,
        "ineffective_fixes": ineffective_fixes,
        "cnf_rate": cnf_rate,
        "repeat_rate": repeat_rate,
        "max_lift": round(max_lift, 4),
        "cluster_share": round(cluster_share, 4),
        "temporal_signal": temporal_signal,
        "systemic_score": systemic_score,
        "is_systemic": is_systemic,
        "n_complaints": len(cdf),
    }


# ---------------------------------------------------------------------------
# Stage helpers (pure, in-memory)
# ---------------------------------------------------------------------------
def clean_stage(cfg: Config, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    return cleaner_clean(cfg, df)


def enrich_stage(cfg: Config, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    return enrich_enrich(cfg, df)


def embed_stage(
    cfg: Config, df: pd.DataFrame
) -> tuple[np.ndarray, TfidfVectorizer, TruncatedSVD]:
    """TF-IDF + TruncatedSVD embeddings (no external model dependency)."""
    text_col = "text_norm" if "text_norm" in df.columns else cfg.role("text")
    texts = df[text_col].fillna("").astype(str).tolist()
    vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2))
    X = vectorizer.fit_transform(texts)
    n_components = int(cfg.embedding.get("tfidf_svd_dims", 64))
    n_components = max(1, min(n_components, X.shape[1]))
    svd = TruncatedSVD(n_components=n_components, random_state=42)
    embeddings = svd.fit_transform(X)
    return embeddings, vectorizer, svd


def cluster_stage(
    cfg: Config, embeddings: np.ndarray, df: pd.DataFrame
) -> tuple[pd.DataFrame, dict, Optional[MiniBatchKMeans]]:
    clusters_df, summary = cluster_run_cluster(cfg, embeddings, df)
    # Fit a persistable cluster model so new complaints can be assigned later.
    model: Optional[MiniBatchKMeans] = None
    n_clusters = int(summary.get("meta", {}).get("n_clusters", 0))
    if n_clusters > 0 and len(embeddings) > 0:
        model = MiniBatchKMeans(
            n_clusters=n_clusters, random_state=42,
            batch_size=min(100, len(embeddings)),
        )
        model.fit(embeddings)
    return clusters_df, summary, model


def _cluster_display_name(category_id: str, dim_value: Any) -> str:
    display = CATEGORY_DISPLAY.get(
        category_id, category_id.replace("_", " ").title()
    )
    if dim_value is not None and str(dim_value) not in ("", "N/A", "nan"):
        return f"{display} · {dim_value}"
    return display


def attach_cluster_names(
    cfg: Config, cluster_summary: dict, patterns: dict, df: pd.DataFrame
) -> dict:
    """Give every cluster a human name like ``Billing disputes · Maharashtra``.

    Never falls back to the literal word ``Other``.
    """
    hotspots_by_cluster: dict[int, list[dict]] = defaultdict(list)
    for h in patterns.get("hotspots", []):
        hotspots_by_cluster[int(h["cluster_id"])].append(h)
    for c in cluster_summary.get("clusters", []):
        cid = int(c["cluster_id"])
        cat = c.get("dominant_category", "other")
        dim_value = None
        for h in sorted(
            hotspots_by_cluster.get(cid, []),
            key=lambda x: float(x.get("lift", 0)),
            reverse=True,
        ):
            v = h.get("value")
            if v is not None and str(v) not in ("", "N/A"):
                dim_value = v
                break
        c["label"] = _cluster_display_name(cat, dim_value)
        c["display_name"] = c["label"]
    return cluster_summary


def patterns_stage(
    cfg: Config, df: pd.DataFrame, clusters_df: pd.DataFrame
) -> tuple[pd.DataFrame, dict]:
    return detect_patterns(cfg, df, clusters_df)



# ---------------------------------------------------------------------------
# Live simulation (replaces pre-generated simulation.json lookup)
# ---------------------------------------------------------------------------
def _cluster_baseline_monthly_from_trend(trend: dict) -> float:
    weekly_counts = trend.get("weekly_counts") or {}
    if not weekly_counts:
        return 0.0
    total = sum(weekly_counts.values())
    week_starts = sorted(weekly_counts.keys())
    if len(week_starts) >= 2:
        from datetime import datetime as _dt
        first = _dt.fromisoformat(week_starts[0])
        last = _dt.fromisoformat(week_starts[-1])
        n_weeks = (last - first).days / 7.0 + 1.0
    else:
        n_weeks = len(weekly_counts)
    n_months = max(n_weeks / 4.33, 1.0)
    return total / n_months


def simulate(
    selected_action_ids: list[str],
    result: PipelineResult,
    horizon: int = 6,
) -> dict:
    """Compute baseline vs with-actions monthly projection for ANY action subset.

    Expected reduction per action = cluster complaint volume x action
    effectiveness. Overlap across actions on the same cluster is handled with
    multiplicative survival so complaints are never double-counted.

    Empty selection returns the baseline only (with_actions == baseline).
    """
    cfg = result.cfg
    patterns = result.patterns
    actions = result.actions

    ramp_weeks = int(cfg.raw.get("prevention", {}).get("ramp_weeks", 4))
    action_map = {a["action_id"]: a for a in actions}
    selected = [action_map[aid] for aid in selected_action_ids if aid in action_map]

    # Baseline monthly volume per cluster from pattern cluster trends.
    cluster_baseline: dict[int, float] = {}
    for ct in patterns.get("cluster_trends", []):
        cid = int(ct["cluster_id"])
        cluster_baseline[cid] = _cluster_baseline_monthly_from_trend(ct)

    by_cluster: dict[int, list[dict]] = defaultdict(list)
    for a in selected:
        by_cluster[int(a["cluster_id"])].append(a)

    months = []
    total_baseline = 0.0
    total_with = 0.0
    for m in range(horizon):
        ramp_factor = min(1.0, (m * 4.33) / ramp_weeks)
        month_baseline = 0.0
        month_with = 0.0
        for cid, base in cluster_baseline.items():
            if base <= 0:
                continue
            month_baseline += base
            cluster_actions = by_cluster.get(cid, [])
            survival = 1.0
            for a in cluster_actions:
                eff = float(a.get("expected_reduction_pct", 0)) / 100.0
                survival *= (1.0 - eff * ramp_factor)
            month_with += base * survival
        months.append({
            "month": m,
            "baseline": round(month_baseline, 2),
            "with_actions": round(month_with, 2),
        })
        total_baseline += month_baseline
        total_with += month_with

    total_avoided = total_baseline - total_with
    pct_reduction = (total_avoided / total_baseline * 100.0) if total_baseline > 0 else 0.0
    overall_repeat_rate = float(
        patterns.get("repeat", {}).get("overall_rate", 0.0)
    )

    return {
        "baseline_monthly": round(total_baseline / max(horizon, 1), 2),
        "horizon": horizon,
        "months": months,
        "total_avoided": round(total_avoided, 2),
        "pct_reduction": round(pct_reduction, 2),
        "repeats_avoided": round(total_avoided * overall_repeat_rate, 2),
        "action_ids": [a["action_id"] for a in selected],
    }


# ---------------------------------------------------------------------------
# Live complaint scoring (uses saved models from the current pipeline run)
# ---------------------------------------------------------------------------
def score_complaint(
    text: str,
    circle: str,
    tower_id: str,
    plan: str,
    result: PipelineResult,
) -> dict:
    """Score a new complaint using saved models from the current pipeline run.

    Transforms the text with the persisted vectorizer + SVD, predicts its
    cluster with the persisted MiniBatchKMeans model, then maps the cluster to
    its root cause, recommended action, similarity, and repeat risk.

    Returns a dict with cluster_id, cluster_label, category, similarity,
    repeat_risk, root_cause, recommended_action, closed_not_fixed, etc.
    """
    import joblib
    from sklearn.metrics.pairwise import cosine_similarity

    models_dir = result.models_dir
    vectorizer_path = models_dir / "vectorizer.joblib"
    svd_path = models_dir / "svd.joblib"
    cluster_model_path = models_dir / "cluster_model.joblib"

    missing = [p.name for p in [vectorizer_path, svd_path, cluster_model_path] if not p.exists()]
    if missing:
        return {
            "error": f"Model files not found: {', '.join(missing)}. Run the pipeline first.",
        }

    vectorizer = joblib.load(vectorizer_path)
    svd = joblib.load(svd_path)
    cluster_model = joblib.load(cluster_model_path)

    # Normalize text identically to the pipeline's embed stage.
    from giq.data.cleaner import _text_norm
    text_norm = _text_norm(text or "")

    X = vectorizer.transform([text_norm])
    embedding = svd.transform(X)

    # Predict cluster.
    cluster_id = int(cluster_model.predict(embedding)[0])

    # Similarity to cluster centroid (cosine, 0-100%).
    centroid = cluster_model.cluster_centers_[cluster_id].reshape(1, -1)
    similarity = float(cosine_similarity(embedding, centroid)[0][0]) * 100.0

    # Look up cluster info.
    cluster_info = None
    for c in result.cluster_summary.get("clusters", []):
        if c["cluster_id"] == cluster_id:
            cluster_info = c
            break

    if cluster_info is None:
        return {"error": f"Cluster {cluster_id} not found in cluster summary."}

    category = cluster_info.get("dominant_category", "other")
    cluster_label = cluster_info.get("label", f"Cluster {cluster_id}")

    # Find root cause for this cluster.
    root_cause = None
    for rc in result.root_causes:
        if rc["cluster_id"] == cluster_id:
            root_cause = rc
            break

    # Find recommended action for this cluster.
    recommended_action = None
    for a in result.actions:
        if a.get("cluster_id") == cluster_id:
            recommended_action = a
            break

    # Repeat risk from cluster stats.
    repeat_rate = float(root_cause.get("repeat_rate", 0) or 0) if root_cause else 0.0
    cnf_rate = float(root_cause.get("closed_not_fixed_rate", 0) or 0) if root_cause else 0.0

    if repeat_rate >= 0.30 or cnf_rate >= 0.30:
        repeat_risk = "High"
    elif repeat_rate >= 0.10 or cnf_rate >= 0.10:
        repeat_risk = "Medium"
    else:
        repeat_risk = "Low"

    closed_not_fixed = cnf_rate >= 0.25

    return {
        "cluster_id": cluster_id,
        "cluster_label": cluster_label,
        "category": category,
        "similarity": round(similarity, 1),
        "repeat_risk": repeat_risk,
        "repeat_rate": round(repeat_rate, 3),
        "cnf_rate": round(cnf_rate, 3),
        "closed_not_fixed": closed_not_fixed,
        "root_cause": root_cause.get("root_cause", "—") if root_cause else "—",
        "root_cause_type": root_cause.get("root_cause_type", "—") if root_cause else "—",
        "recommended_action": (
            recommended_action.get("title", "—") if recommended_action else "—"
        ),
        "action_id": recommended_action.get("action_id", "—") if recommended_action else "—",
        "systemic_score": float(root_cause.get("systemic_score", 0) or 0) if root_cause else 0.0,
        "is_systemic": bool(root_cause.get("is_systemic", False)) if root_cause else False,
    }

