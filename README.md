# GrievanceIQ

Domain-agnostic engine that finds recurring grievance patterns, uncovers their root causes, and recommends prevention actions.

Demo domain: **telecom**. Domain knowledge lives only in YAML configs (`config/telecom.yaml`, `config/bank.yaml` added in Part 7).

---

## Architecture Overview

```
config/
  telecom.yaml          # Domain config (telecom)
  bank.yaml             # Domain config (bank) - Part 7
giq/
  config_loader.py      # Config validation & loading
  paths.py              # Centralized path management (data/<domain>/{raw,processed,cache})
  io_utils.py           # CSV/JSON read/write helpers
  logging_utils.py      # Standardized logging
  pipeline.py           # CLI orchestrator: python -m giq.pipeline --config X [--from S] [--to S] [--only S]
  data/
    generate.py         # Dispatches to synth_<domain>.generate()
    loader.py           # load_raw(cfg) -> DataFrame
    cleaner.py          # clean(cfg, df) -> (DataFrame, report)  [text_norm, status_group, dates, dedup]
    synth_telecom.py    # Telecom synthetic data generator with planted patterns
  llm/
    client.py           # LLMClient (mock/gemini/groq) with cache, retry, rate-limit, stats
    enrich.py           # Enrich: rules always run; LLM if available
  nlp/
    embed.py            # TF-IDF char n-grams (3-5) + TruncatedSVD 64-dims, L2-normalised
    cluster.py          # HDBSCAN per-category, KMeans fallback, noise reassignment, contiguous IDs
  patterns/
    detect.py           # Flags (repeat, CNF), hotspots (Bonferroni hypergeometric), spikes, temporal patterns
  rootcause/
    engine.py           # Facts builder -> LLM (validated) -> rules fallback -> root_causes.json (sorted by systemic_score)
    evaluate.py         # Matches planted/red-herring ground truth against root causes
  prevention/
    engine.py           # Part 6: actions.json, alerts.json (Not Started)
    simulator.py        # Part 6: simulation.json (Not Started)
app/
  streamlit_app.py      # Part 7: Streamlit dashboard (Not Started)
  data_access.py        # Part 7: Data loading for UI (Not Started)
  theme.py              # Part 7: UI theme (Not Started)
scripts/
  _verify_lib.py        # Shared verification helpers
  verify_all.py         # python -m scripts.verify_all --upto N
  verify_part1.py .. verify_part5.py  # Per-part verification scripts
tests/
  test_part1.py .. test_part5.py      # pytest suites per part
data/
  <domain>/
    raw/                # complaints.csv, truth_labels.csv, ground_truth.json
    processed/          # clean.csv, enriched.csv, embeddings.npy, clusters.csv, cluster_summary.json,
                        # flags.csv, patterns.json, root_causes.json, evaluation.json,
                        # actions.json, alerts.json, simulation.json
    cache/              # llm/ (cached responses), llm_stats.json
docs/
  SPEC.md               # Source of truth (this file)
  DEMO_SCRIPT.md        # Part 7 demo script
PROGRESS.md             # Progress tracker (this file)
README.md               # This file
requirements.txt        # Dependencies
.env.example            # Environment template
.gitignore              # Git exclusions
```

---

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment (Optional)
```bash
cp .env.example .env
# Edit .env to set LLM_PROVIDER=gemini|groq|mock and API keys if using real LLM
# Default is mock provider (no API key needed)
```

### 3. Run Full Pipeline (Parts 1-5)
```bash
python -m giq.pipeline --config config/telecom.yaml
```
This runs all implemented steps: `generate` → `clean` → `enrich` → `cluster` → `patterns` → `rootcause` → `evaluate`

### 4. Run Individual Steps
```bash
# Run only clustering
python -m giq.pipeline --config config/telecom.yaml --only cluster

# Run from enrichment onwards
python -m giq.pipeline --config config/telecom.yaml --from enrich

# Force re-run a step
python -m giq.pipeline --config config/telecom.yaml --only cluster --force
```

### 5. Run Verifications
```bash
# Verify Parts 1-5
python -m scripts.verify_all --upto 5 --config config/telecom.yaml

# Verify specific part
python scripts/verify_part4.py --config config/telecom.yaml
```

### 6. Run Tests
```bash
# All tests
pytest tests/ -v

# Specific part
pytest tests/test_part4.py -v
pytest tests/test_part5.py -v
```

---

## Pipeline Steps (Public API)

Each step module exposes `run(cfg, *, force=False, limit=None, **kwargs) -> Path | dict`:

| Step | Module | Description | Output |
|------|--------|-------------|--------|
| `generate` | `giq.data.generate` | Synthetic data generation | `raw/complaints.csv`, `raw/truth_labels.csv`, `raw/ground_truth.json` |
| `clean` | `giq.data.cleaner` | Text norm, dedup, date parsing | `processed/clean.csv`, `clean_report.json` |
| `enrich` | `giq.llm.enrich` | Category, severity, sentiment, language | `processed/enriched.csv`, `enrich_report.json` |
| `cluster` | `giq.nlp.cluster` | HDBSCAN/KMeans per category | `processed/clusters.csv`, `cluster_summary.json` |
| `patterns` | `giq.patterns.detect` | Flags, hotspots, spikes, trends | `processed/flags.csv`, `patterns.json` |
| `rootcause` | `giq.rootcause.engine` | Facts + LLM/rules explanation | `processed/root_causes.json` |
| `evaluate` | `giq.rootcause.evaluate` | Ground truth matching | `processed/evaluation.json` |
| `prevention` | `giq.prevention.engine` | Actions & alerts | `processed/actions.json`, `alerts.json` *(Not Started)* |
| `simulate` | `giq.prevention.simulator` | Impact simulation | `processed/simulation.json` *(Not Started)* |

---

## Key Features Implemented

### Part 1: Foundation ✅
- Config validation (`config_loader.py`) with comprehensive checks
- Centralized path management (`paths.py`) - all paths derived from config
- I/O utilities (`io_utils.py`) - CSV/JSON with directory creation
- Logging utilities (`logging_utils.py`) - standardized format
- Pipeline orchestrator (`pipeline.py`) with CLI: `--from`, `--to`, `--only`, `--force`, `--list`

### Part 2: Data Generation ✅
- `synth_telecom.py` generates 1500 telecom complaints with:
  - 8 categories with keywords
  - 5 planted patterns (for evaluation)
  - 2 red herrings (for evaluation)
  - Hinglish text, realistic dimensions (circle, tower_id, plan, channel, agent_id, vendor, billing_release)
  - Configurable seed, date range, row count

### Part 3: Data Loading & Cleaning ✅
- `loader.py`: Strict dtype handling, column validation
- `cleaner.py`: 
  - Text normalization (URL/email/phone masking, repeated letters, NFKC, HTML unescape)
  - Canonical dimension values
  - Status → status_group mapping (open/closed/reopened)
  - Empty text & duplicate ID removal
  - Double-submission merge (15-min window, same customer + text)
  - Date parsing → `created_date`, `week_start` (Monday), `resolution_hours`

### Part 4: Embed, Cluster, Detect Patterns ✅
- **Embeddings** (`embed.py`): TF-IDF char n-grams (3-5) + TruncatedSVD 64-dims, L2-normalised float32
- **Clustering** (`cluster.py`):
  - Per-category HDBSCAN with `min_cluster_size=15`
  - Noise reassignment via cosine similarity ≥ 0.55 to nearest centroid
  - KMeans fallback when noise > 30% or HDBSCAN fails
  - Contiguous cluster IDs 0..k-1 (-1 = noise)
  - All rows mapped via (category, text_norm) key
  - 2D XY coordinates via TruncatedSVD for visualization
- **Pattern Detection** (`detect.py`):
  - `flags.csv`: `is_repeat`, `prior_complaint_id`, `days_since_prior`, `closed_not_fixed`, `customer_repeat_count`
  - `patterns.json`: cluster trends (weekly counts, slope, temporal pattern), spikes (z-score), hotspots (Bonferroni-adjusted hypergeometric), CNF/repeat rates by cluster, emerging clusters
  - Temporal patterns: `one_off_event`, `burst`, `persistent`, `diffuse`

### Part 5: Root-Cause Engine & Evaluation ✅
- **Facts Builder** (`engine.build_cluster_facts`): Aggregates all cluster evidence (key dimensions, hotspots, CNF, repeat, temporal, ineffective fixes)
- **Anti-Hallucination Validation** (`engine._validate_llm_output`):
  - Rejects unknown dimension values
  - Rejects percentage mismatches > 1pp from facts
  - Requires valid root_cause_type from taxonomy
  - Requires ≥ 3 evidence items
- **Deterministic Rules Fallback** (`engine._build_rules_explanation`): Always produces valid output from facts
- **Root Cause Output** (`root_causes.json`): 33 clusters analyzed, sorted by `systemic_score` (0-100)
- **Evaluation** (`evaluate.py`): Matches planted patterns & red herrings against root causes
  - Recall: 60% (3/5 planted matched)
  - Red herring flagged: 50% (1/2)
  - Type accuracy: 100%
  - Systemic clusters: 14/33 (score ≥ 50)

---

## Output Files (Telecom Domain)

All outputs under `data/telecom/processed/`:

| File | Description | Rows/Size |
|------|-------------|-----------|
| `clean.csv` | Cleaned complaints | 1479 rows |
| `enriched.csv` | + category, severity, sentiment, language | 1479 rows |
| `embeddings.npy` | Float32 [1479, 64] L2-normalised | 1479 × 64 |
| `clusters.csv` | complaint_id, cluster_id, x, y, membership_prob | 1479 rows |
| `cluster_summary.json` | Meta + cluster details (label, size, top_terms, dates) | 33 clusters |
| `flags.csv` | is_repeat, prior_id, days_since_prior, CNF, repeat_count | 1479 rows |
| `patterns.json` | Trends, spikes, hotspots, CNF/repeat rates, emerging | 22 hotspots |
| `root_causes.json` | 33 root causes sorted by systemic_score | 33 entries |
| `evaluation.json` | Planted recall, red herring flagging, type accuracy | - |

---

## Configuration

Edit `config/telecom.yaml` to customize:
- **Dataset**: `n_rows`, `seed`, `start_date`, `end_date`
- **Fields & Roles**: Column names and their semantic roles
- **Dimensions**: Categorical fields for hotspot analysis
- **Status Values**: Mapping raw status → `open/closed/reopened`
- **Thresholds**: Cluster size, hotspot criteria, spike z-score, systemic flag score
- **Taxonomy**: Categories (with keywords), root cause types
- **LLM**: Provider settings, rate limits, cache
- **Embedding**: Backend (auto/tfidf), dimensions
- **Severity/Sentiment/Hinglish/Repeat**: Rule-based enrichment lexicons
- **Dimension Hints**: Maps dimension → root_cause_type for rules fallback

---

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | `mock` \| `gemini` \| `groq` | `mock` |
| `GEMINI_API_KEY` | Google Gemini API key | - |
| `GEMINI_MODEL` | Gemini model name | `gemini-1.5-flash` |
| `GROQ_API_KEY` | Groq API key | - |
| `GROQ_MODEL` | Groq model name | `llama-3.1-8b-instant` |
| `GIQ_CONFIG` | Default config path | `config/telecom.yaml` |

---

## Verification & Testing

### Verification Scripts
- `python -m scripts.verify_all --upto 5` — Runs all part verifications sequentially
- Each `verify_partN.py` runs 20+ checks specific to that part
- Outputs checkpoint summaries (cluster count, noise %, silhouette, etc.)

### Test Suites
- `test_part1.py` — Config loading, paths, SPEC.md structure
- `test_part2.py` — Synthetic data generation (not shown but exists)
- `test_part3.py` — Loading, cleaning, enrichment
- `test_part4.py` — Embeddings shape/dtype, cluster mapping, noise ≤ 30%, contiguous IDs, patterns/flags structure
- `test_part5.py` — Facts building, validation, rules explanation, systemic scoring, evaluation metrics

---

## Progress Status

| Part | Name | Status |
|------|------|--------|
| 1 | Foundation | ✅ Complete |
| 2 | Data Generation | ✅ Complete |
| 3 | Data Loading & Cleaning | ✅ Complete |
| 4 | Embed, Cluster, Detect Patterns | ✅ Complete |
| 5 | Root-Cause Engine & Evaluation | ✅ Complete |
| 6 | Prevention, Alerts, Simulator | ⏳ Not Started |
| 7 | Dashboard, Bank Domain, Demo Kit | ⏳ Not Started |

See `PROGRESS.md` for detailed tracking, file lists, outputs, and limits verified.

---

## License

MIT License - Feel free to use and modify.