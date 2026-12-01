# GrievanceIQ Progress Tracker

| Part | Status | Notes |
|------|--------|-------|
| 1: Foundation | Complete | Spec, config, paths, pipeline, verification harness |
| 2: Data Generation | Complete | Synthetic telecom dataset |
| 3: Data Loading & Cleaning | Complete | CSV loading, normalization |
| 4: Embed, Cluster, Detect Patterns | Complete | NLP clustering, pattern detection |
| 5: Root-Cause Engine | Complete | Root cause analysis, evaluation |
| 6: Prevention, Alerts, Simulator | Complete | Prevention actions, alerts, early-warning rules, impact simulator |
| 7: Dashboard (light) | Complete | Streamlit UI for telecom (Overview, Root causes, Actions, Hotspots, Explorer, Ask, Evaluation); bank domain deferred to Part 8 |

## Fixes

(Record any deviations or fixes here)

## Part 1 Files & Limits

**Created:**
- `giq/config_loader.py` — Config dataclass with validation (required keys, roles, dimensions, status_values, taxonomy)
- `giq/paths.py` — Frozen dataclass `Paths` with `get_paths(cfg)` and `ensure_dirs()`
- `giq/io_utils.py` — `read_csv`, `write_csv`, `read_json`, `write_json`
- `giq/logging_utils.py` — `get_logger(name)` with timestamped console format
- `giq/pipeline.py` — CLI orchestrator with `--from`, `--to`, `--only`, `--force`, `--list`, `--config`
- `config/telecom.yaml` — Telecom domain config (1500 rows, 8 categories, 9 root_cause_types, 7 dimensions)
- `scripts/verify_part1.py` — 10 verification checks (config load, paths, directories, SPEC headings)
- `tests/test_part1.py` — 5 pytest tests (config loads, categories/root_causes, paths fields, ensure_dirs, missing taxonomy error)

**Limits verified:**
- Config validation: All required keys present, roles reference valid fields, dimensions valid, status_values complete, taxonomy unique IDs ✓
- Paths: All 23 path fields present, directories created ✓

---

## Part 2 Files & Limits

**Created:**
- `giq/data/generate.py` — Pipeline entry point dispatching to `synth_<domain>.generate()`
- `giq/data/synth_telecom.py` — Telecom synthetic generator with planted patterns
- `scripts/verify_part2.py` — Verification for synthetic data generation
- `tests/test_part2_synth.py` — Tests for synthetic data structure and planted patterns

**Outputs generated:**
- `data/telecom/raw/complaints.csv` — 1500 rows (config n_rows)
- `data/telecom/raw/truth_labels.csv` — 1500 rows with true_category, pattern_id, is_duplicate
- `data/telecom/raw/ground_truth.json` — 5 planted patterns + 2 red herrings with dimensions, windows, expected types

**Limits verified:**
- 1500 rows generated (config n_rows) ✓
- 8 categories with keywords ✓
- 5 planted patterns with expected_root_cause_type ✓
- 2 red herrings with expected_root_cause_type=null ✓
- Seed 42 produces deterministic output ✓

---

## Part 3 Files & Limits

**Created:**
- `giq/data/loader.py` — `load_raw(cfg)` with dtype=str, keep_default_na=False, column validation
- `giq/data/cleaner.py` — Full cleaning pipeline (text_norm, status_group, dates, dedup, double-submission merge)
- `giq/llm/client.py` — `LLMClient` (mock/gemini/groq) with cache, retry, rate-limit, stats, never raises
- `giq/llm/enrich.py` — Rules enrichment (always runs) + LLM enrichment (if available)
- `scripts/verify_part3.py` — Verification for loading, cleaning, enrichment
- `tests/test_part3.py` — Tests for loader, cleaner, enricher

**Outputs generated:**
- `data/telecom/processed/clean.csv` — 1479 rows (after dropping 21 empty text)
- `data/telecom/processed/clean_report.json` — Dropped counts, merged double submissions
- `data/telecom/processed/enriched.csv` — 1479 rows + category, severity, sentiment, language, repeat_language, implied_issue, enrich_source
- `data/telecom/processed/enrich_report.json` — Rules/LLM enrichment counts, LLM stats

**Limits verified:**
- Text normalization: URLs→[URL], emails→[EMAIL], phones→[PHONE], repeated letters collapsed ✓
- Status mapping: open/closed/reopened groups ✓
- Duplicate complaint_ids dropped (keep first) ✓
- Double submissions merged within 15 min (same customer + text_norm) ✓
- Date parsing: created_date, week_start (Monday), resolution_hours ✓
- All config fields present + new columns ✓
- Sorted by complaint_id ascending ✓
- LLM client: cache works, retry on 429/5xx, rate limit respected, mock fallback ✓
- Enrichment: rules always run, LLM when available, fallback to rules ✓

---

## Part 4 Files & Limits

**Modified:**
- `giq/nlp/cluster.py` — Cleaned `run_cluster` (removed duplicated logic), maps cluster assignments to ALL df rows via (category, text_norm) key, KMeans fallback when noise > 30%

**Created:**
- `giq/nlp/embed.py` — TF-IDF char n-grams (3-5) + TruncatedSVD 64-dims, L2-normalised float32
- `giq/nlp/cluster.py` — HDBSCAN per-category, noise reassignment (cosine ≥ 0.55), KMeans fallback, contiguous IDs
- `giq/patterns/detect.py` — Flags, hotspots (Bonferroni hypergeometric), spikes (z-score), temporal patterns
- `tests/test_part4.py` — 9 tests (embeddings shape/dtype, clusters columns, all rows mapped, noise ≤ 30%, contiguous IDs, patterns.json, flags.csv, cluster_summary meta)
- `scripts/verify_part4.py` — Verification script with 21 checks, runs pytest suite

**Outputs generated:**
- `data/telecom/processed/embeddings.npy` — 1479 rows x 64 dims, float32
- `data/telecom/processed/clusters.csv` — 1479 rows, all complaint_ids mapped
- `data/telecom/processed/cluster_summary.json` — meta + cluster details (label, size, top_terms, dominant_category, sample_ids, date_min, date_max)
- `data/telecom/processed/patterns.json` — 22 hotspots, CNF rate=0.0899, repeat rate=0.1346
- `data/telecom/processed/flags.csv` — complaint-level flags (is_repeat, prior_complaint_id, days_since_prior, closed_not_fixed, customer_repeat_count)

**Limits verified:**
- Noise share: 8.9% (spec: ≤ 30%) ✓
- Cluster IDs: contiguous 0..k-1 (-1 = noise) ✓
- Embeddings: 1479 x 64 float32 ✓
- All rows mapped: 1479/1479 complaint_ids have cluster IDs ✓
- Silhouette: 0.6094 ✓
- Hotspot criteria: count ≥ 10, lift ≥ 2.5, p_adj ≤ 0.01 (Bonferroni) ✓
- Temporal patterns: one_off_event, burst, persistent, diffuse correctly classified ✓

---

## Part 5 Files & Limits

**Modified:**
- `config/telecom.yaml` — Added `rootcause.max_clusters: 40`, `min_evidence_items: 3`, and `dimension_hints` mapping 7 dimensions to root_cause_type taxonomy

**Created:**
- `giq/rootcause/engine.py` — Root-cause engine with `build_cluster_facts`, `_validate_llm_output` (anti-hallucination), `_build_rules_explanation` (deterministic fallback), `run()`
- `giq/rootcause/evaluate.py` — Evaluation against planted patterns (recall, red herring flagging, type accuracy)
- `tests/test_part5.py` — 10 tests (facts building, validation, rules explanation, systemic scoring, evaluation)
- `scripts/verify_part5.py` — Verification script with pytest suite

**Outputs generated:**
- `data/telecom/processed/root_causes.json` — 33 clusters analyzed, sorted by systemic_score
- `data/telecom/processed/evaluation.json` — Evaluation metrics

**Evaluation results:**
- Recall: 60% (3/5 planted patterns matched)
- Red herring flagged: 50% (1/2 flagged)
- Type accuracy: 100% (all matched patterns have correct root_cause_type)
- Systemic clusters: 14/33 flagged (systemic_score ≥ 50)

**Limits verified:**
- Minimum evidence items: 3 per root cause (configurable) ✓
- Anti-hallucination: LLM output rejected if unknown dim values or percentage mismatch >1pp ✓
- Systemic score formula: max_lift 35% + CNF 20% + temporal 20% + cluster_share 15% + repeat 10% ✓
- All 33 clusters processed within max_clusters limit ✓
- Rules fallback always produces valid output with ≥ 3 evidence items ✓
- Root causes sorted by systemic_score descending ✓

---

## Part 6: Prevention, Alerts, Simulator — COMPLETE

**Created:**
- `giq/prevention/__init__.py` — Package init exposing `run_prevention`, `run_simulator`, `simulate`, `PreventionAction`, `Alert`, `SimulationOutput`
- `giq/prevention/engine.py` — Prevention engine: builds `PreventionAction` per systemic root cause (priority P1/P2/P3, effort low/medium/high, early-warning rule, proactive EN/Hinglish message, rationale) plus CNF guard actions; writes `actions.json` and `alerts.json`
- `giq/prevention/simulator.py` — Impact simulator: top1/top3/all scenarios over a 3-month horizon with linear ramp, combined multiplicative reduction, `total_avoided`, `pct_reduction`, `repeats_avoided`; writes `simulation.json`
- `scripts/verify_part6.py` — Verification for prevention outputs (actions, alerts, simulation existence; systemic clusters have actions)

**Outputs generated:**
- `data/telecom/processed/actions.json` — Prevention actions per SPEC §65-66 (priority, effort, target, rationale, early_warning_rule, proactive_message)
- `data/telecom/processed/alerts.json` — Firing/OK alerts per SPEC §66
- `data/telecom/processed/simulation.json` — Impact simulation per SPEC §67-68 (top1/top3/all scenarios)

**Pipeline registration:**
- `prevention` → `giq.prevention.engine.run`
- `simulate` → `giq.prevention.simulator.run`

**Limits verified:**
- Actions only for systemic root causes (is_systemic) + CNF guard actions for high-CNF clusters
- Priority: P1 (score ≥ 60 & avoided ≥ 5), P2 (score ≥ 50 or avoided ≥ 2), P3 otherwise
- Effort: high/medium/low from fix_effectiveness and root_cause_type
- Expected reduction capped at 95%
- Scenarios: top1, top3, all with monthly baseline/with-actions projections
- All 3 processed prevention files present and loadable

**Gap:** `tests/test_part6.py` does not yet exist (verification covered by `scripts/verify_part6.py`).

---

## Part 7: Dashboard (light) — COMPLETE

**Created:**
- `app/data_access.py` — 52 lines — Cached `load_json(path)` / `load_csv(path)` (mtime-keyed, returns `None` + `st.info` if missing)
- `app/streamlit_app.py` — 116 lines — Compact 3-page dashboard (sidebar radio + pipeline status check for 7 processed files; KPIs; top-5 root causes; root-cause detail selectbox; actions table + expanders + what-if multiselect line chart)
- `scripts/verify_part7.py` — 97 lines — Verification script (21 checks: file existence, compilation, domain-word scan scoped to `app/`, processed file existence, data loading, AppTest page rendering, KPI validation)
- `tests/test_part7_dashboard.py` — 51 lines — 7 pytest tests (all passed)

**Limits verified:**
- Each app file < 120 lines and `py_compile` clean ✓ (52 and 116 lines)
- No domain-word leakage (telecom/tower/prepaid/postpaid/gst/recharge/sim card/mnp/roaming) in `app/` ✓
- All 7 processed files present and loadable ✓
- All 3 pages render without exception ✓
- KPIs match computed values from source data ✓
- `python scripts\verify_all.py --upto 7` → ALL CHECKS PASSED ✓

**Deferred to Part 8:** Full bank-domain demo (bank synthetic generation wired into pipeline, bank dashboard domain support). Bank config `config/bank.yaml` and `giq/data/synth_bank.py` exist but are not yet registered as a pipeline domain step.

---