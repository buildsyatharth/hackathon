# GrievanceIQ — Architecture

## Modules

### Core library (`giq/`)
| Module | Responsibility |
|--------|---------------|
| `giq/config_loader.py` | YAML config validation and loading (`Config` class) |
| `giq/paths.py` | Centralized path management — all paths derived from config (`data/<domain>/{raw,processed,cache}`) |
| `giq/io_utils.py` | CSV/JSON read/write helpers with directory creation |
| `giq/logging_utils.py` | Standardized logging |
| `giq/pipeline.py` | CLI orchestrator — `python -m giq.pipeline --config X [--from S] [--to S] [--only S] [--force]` |

### Data (`giq/data/`)
| Module | Responsibility |
|--------|---------------|
| `giq/data/loader.py` | `load_raw(cfg)` — strict dtype handling, column validation |
| `giq/data/cleaner.py` | `clean(cfg, df)` — text norm, status grouping, dates, dedup |
| `giq/data/synth_telecom.py` | Synthetic telecom data generator with planted patterns |

### LLM (`giq/llm/`)
| Module | Responsibility |
|--------|---------------|
| `giq/llm/client.py` | `LLMClient` — mock/gemini/groq with cache, retry, rate-limit, stats |
| `giq/llm/enrich.py` | Enrichment: category, severity, sentiment, language (rules always; LLM if available) |

### NLP (`giq/nlp/`)
| Module | Responsibility |
|--------|---------------|
| `giq/nlp/embed.py` | TF-IDF char n-grams (3-5) + TruncatedSVD 64-dims, L2-normalised float32 |
| `giq/nlp/cluster.py` | HDBSCAN per-category, KMeans fallback, noise reassignment, contiguous IDs |

### Patterns (`giq/patterns/`)
| Module | Responsibility |
|--------|---------------|
| `giq/patterns/detect.py` | Flags (repeat, CNF), hotspots (Bonferroni hypergeometric), spikes, temporal patterns |

### Root cause (`giq/rootcause/`)
| Module | Responsibility |
|--------|---------------|
| `giq/rootcause/engine.py` | Facts builder → LLM (validated) → rules fallback → root causes |
| `giq/rootcause/evaluate.py` | Ground truth matching — recall, red herring, type accuracy |

### Prevention (`giq/prevention/`)
| Module | Responsibility |
|--------|---------------|
| `giq/prevention/engine.py` | Prevention actions + CNF guard actions |
| `giq/prevention/simulator.py` | Impact simulation |

### Live pipeline (`pipeline/`)
| Module | Responsibility |
|--------|---------------|
| `pipeline/run.py` | `run_pipeline()` — in-memory stages; `simulate()` — live what-if; `score_complaint()` — single-complaint scoring |

### Dashboard (`app/`)
| Module | Responsibility |
|--------|---------------|
| `app/streamlit_app.py` | Main app — multi-view dashboard |
| `app/data_access.py` | Cached `load_csv`/`load_json` (mtime-keyed) |
| `app/theme.py` | Light/dark theme constants |
| `app/views/` | Tab views: overview, root_causes, actions, simulator, explorer, hotspots, ask, evaluation |

## Data Flow

```
Raw CSV (complaints.csv)
    │
    ▼
[Clean]  text_norm, status_group, dates, dedup → clean.csv
    │
    ▼
[Enrich] category, severity, sentiment, language → enriched.csv
    │
    ▼
[Embed]  TF-IDF + TruncatedSVD → embeddings.npy
    │
    ▼
[Cluster] HDBSCAN/KMeans per category → clusters.csv + cluster_summary.json
    │
    ▼
[Patterns] flags, hotspots, spikes, trends → flags.csv + patterns.json
    │
    ▼
[Root causes] facts → LLM (validated) → rules fallback → root_causes.json
    │
    ▼
[Actions] one action per systemic root cause → actions.json + alerts.json
    │
    ▼
[Simulation] live what-if → simulation.json
    │
    ▼
[Evaluation] planted patterns vs detected → evaluation.json
```

Outputs are written to `outputs/<run_id>/` and mirrored to `outputs/latest/` (precomputed fallback for the dashboard).

## Key Design Decisions

1. **In-memory pipeline** — `pipeline/run.py` runs every stage on in-memory pandas DataFrames. No stage depends on pre-generated CSV/JSON files on disk. Models (vectorizer/SVD/cluster) are persisted with joblib for scoring new complaints.

2. **Mock LLM by default** — `LLM_PROVIDER=mock` requires no API key. Real providers (gemini/groq) are optional via environment variables.

3. **Rules fallback always works** — If the LLM is unavailable or its output fails validation, a deterministic rules-based explanation is generated. The dashboard never crashes due to LLM issues.

4. **Anti-hallucination validation** — LLM output is validated against facts: rejects unknown dimension values, percentage mismatches > 1pp, invalid root_cause_type, and requires ≥ 3 evidence items.

5. **Cluster naming never falls back to "Other"** — Every cluster gets a human-readable name like "Network · MP-T-0417" or "Billing · v4.2" based on dominant category and top hotspot dimension.

6. **Live simulation replaces static scenarios** — `simulate()` computes baseline vs with-actions projections for any action subset over a 6-month horizon, rather than using pre-generated top1/top3/all scenarios.

7. **Precomputed fallback** — `outputs/latest/` contains committed pipeline results so the dashboard shows data immediately on first visit without requiring a user upload.

8. **Config-driven** — All domain knowledge lives in YAML configs (`config/telecom.yaml`, `config/bank.yaml`). Adding a new domain requires only a new config file.