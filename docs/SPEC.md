# GrievanceIQ SPEC (source of truth)

## 1. Stack and conventions
Python 3.10+. Libraries: pandas numpy scipy scikit-learn pyyaml requests python-dotenv
streamlit plotly pytest. Optional: sentence-transformers (CPU torch).
LLM = cloud API (gemini|groq) or mock. The LLM only tags text and writes explanations; every
number is computed in code. Every LLM-using function has a deterministic rules fallback.
.env keys: LLM_PROVIDER (mock|gemini|groq), GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY,
GROQ_MODEL, GIQ_CONFIG. Never hardcode model names. Never print or log keys.
Conventions: seed 42; UTF-8; JSON indent=2 ensure_ascii=False; ISO 8601 datetimes; all
processed CSVs sorted by complaint id ascending; missing categorical dimension = N/A;
weeks start on Monday (week_start = that Monday as YYYY-MM-DD).

## 2. Layout
config/telecom.yaml (bank.yaml is added in Part 10)
giq/: __init__ paths config_loader logging_utils io_utils pipeline
giq/data/: generate loader cleaner synth_telecom (synth_bank in Part 10)
giq/llm/: client enrich | giq/nlp/: embed cluster | giq/patterns/: detect
giq/rootcause/: engine evaluate | giq/prevention/: engine simulator
app/: streamlit_app.py data_access.py theme.py views/
scripts/: _verify_lib.py verify_all.py verify_part1.py .. verify_part10.py
tests/ | data/<domain>/{raw,processed,cache} | docs/{SPEC.md,DEMO_SCRIPT.md}
PROGRESS.md README.md requirements.txt .env.example .gitignore

## 3. Config
Required keys: domain, display_name, dataset{n_rows,seed,start_date,end_date},
fields[{name,type}], roles{id,timestamp,customer,text,status,resolved_at,resolution_note},
dimensions[], status_values{open,closed,reopened}, repeat_window_days, thresholds{..},
taxonomy{categories[{id,label,description}], root_cause_types[{id,label,description}]},
llm{..}, embedding{..}.

## 5. Data schemas
raw/complaints.csv: columns = config fields, in order.
raw/truth_labels.csv: complaint_id,true_category,pattern_id,is_duplicate (pattern_id empty if none).
raw/ground_truth.json: list of {pattern_id, kind (planted|red_herring), description, category,
 dimensions {dim: value or [values]}, window_start, window_end,
 expected_root_cause_type (null for red herrings), expected_count}.
clean.csv: config fields + text_norm, status_group (open|closed|reopened), created_date,
 week_start, resolution_hours.
enriched.csv: clean columns + category, severity (1-5), sentiment (-1..1), implied_issue,
 language (en|hi|hinglish), repeat_language (bool), enrich_source (llm|rules).
embeddings.npy: float32 [n_rows, d], L2-normalised, row i = row i of enriched.csv.
clusters.csv: complaint_id, cluster_id (-1 = noise), x, y, membership_prob.
cluster_summary.json: {meta{n_clusters, noise_share, silhouette, embedding_backend},
 clusters[{cluster_id, size, label, top_terms, dominant_category, sample_ids, date_min, date_max}]}.
flags.csv: complaint_id, is_repeat, prior_complaint_id, days_since_prior, closed_not_fixed,
 customer_repeat_count.
patterns.json: {meta, cluster_trends[{cluster_id, weekly_counts{week_start:n}, slope,
 temporal_pattern}], spikes[{cluster_id, week_start, count, baseline, zscore}],
 hotspots[{cluster_id, dimension, value, count, share_in_cluster, share_overall, lift, p_adj}],
 closed_not_fixed{overall_rate, by_cluster[{cluster_id, n_closed, n_cnf, rate}]},
 repeat{overall_rate, by_cluster[{cluster_id, rate}]}, emerging_clusters[ids]}.
root_causes.json: list of {cluster_id, cluster_label, category, issue_summary, root_cause,
 root_cause_type, evidence[], confidence (0-1), affected_complaints, affected_customers,
 key_dimensions[{dimension, value, share_in_cluster, lift}], time_window{start,end},
 temporal_pattern, closed_not_fixed_rate, repeat_rate,
 ineffective_fixes[{note, count, recurrence_rate}], systemic_score (0-100), is_systemic,
 source (llm|rules), validated (bool)}, sorted by systemic_score descending.
evaluation.json: {planted_total, planted_found, recall, red_herring_total,
 red_herring_flagged, type_accuracy, details[]}.
actions.json: list of {action_id, cluster_id, title, description, owner, priority (P1|P2|P3),
 effort (low|medium|high), root_cause_type, target{dimension,value} or null,
 target_customers, expected_reduction_pct, attributable_monthly_complaints,
 expected_complaints_avoided_per_month, rationale,
 early_warning_rule{metric, window_days, threshold}, proactive_message{en, hinglish}, source}.
alerts.json: list of {action_id, cluster_id, rule, current, threshold, status (firing|ok)}.
simulation.json: {baseline_monthly, scenarios[{name, action_ids, months[{month, baseline,
 with_actions}], total_avoided, pct_reduction, repeats_avoided}]}.

## 6. Public API
Every step module exposes run(cfg, *, force=False, limit=None, **kwargs) -> Path | dict.
load_config(path) -> Config | get_paths(cfg) -> Paths | giq.io_utils: read_csv, write_csv,
read_json, write_json | giq.data.generate.generate_dataset(cfg, n_rows=None, seed=None) -> Path
giq.data.loader.load_raw(cfg) | giq.data.cleaner.clean(cfg, df=None)
giq.llm.client: LLMClient.from_env(), .available, .provider,
 .complete_json(system, user, namespace='') -> Any or None, .stats()
giq.nlp.embed.embed_texts(cfg, texts) -> np.ndarray
giq.rootcause.engine.build_cluster_facts(cfg, cluster_id) -> dict
giq.prevention.simulator.simulate(cfg, action_ids=None, months=3) -> dict

## 7. Pipeline steps
python -m giq.pipeline --config X [--from S] [--to S] [--only S] [--limit N] [--force] [--list]
generate=giq.data.generate | clean=giq.data.cleaner | enrich=giq.llm.enrich |
cluster=giq.nlp.cluster | patterns=giq.patterns.detect | rootcause=giq.rootcause.engine |
evaluate=giq.rootcause.evaluate | prevention=giq.prevention.engine |
simulate=giq.prevention.simulator. Each module's run() is the entry point.

## 8. Definitions
repeat: ticket B is_repeat if the same customer and same category had an earlier ticket A with
 0 < B.created - A.created <= repeat_window_days; prior = the most recent such A.
closed_not_fixed (ticket A): A is closed and a ticket B of the same customer and category
 exists with A.resolved_at < B.created <= A.resolved_at + repeat_window_days.
lift = share_in_cluster / share_overall. Hotspot = a dimension value with
 count >= hotspot_min_count, lift >= hotspot_min_lift and Bonferroni-adjusted hypergeometric
 p <= hotspot_alpha. Ignore N/A.
temporal_pattern: one_off_event (>= one_off_share of tickets inside one_off_days), burst
 (>= burst_share inside burst_days), persistent (tickets in >= 60% of weeks), else diffuse.
systemic_score = 100*(0.35*min(max_lift,6)/6 + 0.20*cnf_rate + 0.20*temporal_signal
 + 0.15*min(cluster_share/0.10,1) + 0.10*repeat_rate). temporal_signal = 1 if the cluster has
 a spike or its pattern is burst/persistent, else 0. is_systemic = score >= systemic_flag_score.

## 9. Build protocol
Each part: preflight (verify_all --upto N-1) -> build -> write scripts/verify_partN.py and
tests -> verify_all --upto N -> update PROGRESS.md. Any deviation from this SPEC must be
edited here and logged in PROGRESS.md.
Optional sections added by later parts (loader defaults them, never fails when absent):
 Part 4: taxonomy.categories[].keywords, severity_cues, sentiment_lexicon,
 hinglish_markers, repeat_phrases. Part 7: dimension_hints, rootcause. Part 8: prevention.
Config API: cfg.domain, display_name, dataset, fields, field_names, roles, role(name),
dimensions, status_values, repeat_window_days, thresholds, taxonomy, category_ids,
root_cause_ids, llm, embedding, extra(key, default), raw, config_path.

## 4. Paths: get_paths(cfg) -> Paths (frozen dataclass of pathlib.Path)
Fields: data_dir (data/<domain>), raw_dir, processed_dir, cache_dir, raw_complaints,
truth_labels, ground_truth, clean, clean_report, enriched, enrich_report, embeddings,
clusters, cluster_summary, flags, patterns, root_causes, evaluation, actions, alerts,
simulation, llm_cache_dir, llm_stats. Method: ensure_dirs().
Files: raw/complaints.csv, raw/truth_labels.csv, raw/ground_truth.json; processed/clean.csv,
clean_report.json, enriched.csv, enrich_report.json, embeddings.npy, clusters.csv,
cluster_summary.json, flags.csv, patterns.json, root_causes.json, evaluation.json,
actions.json, alerts.json, simulation.json; cache/llm/ and cache/llm_stats.json.