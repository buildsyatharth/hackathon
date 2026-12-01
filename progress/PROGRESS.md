# GrievanceIQ — Progress Log

Chronological log of milestones, built from `git log` and the existing codebase. No dates or claims are invented beyond what is in the repository history and code.

## Milestones

### 2026-11-30 — Snapshot before Part 2 repair (`308c8c3`)
- Initial checkpoint capturing the project state before synthetic data generation fixes.
- Foundation modules present: `giq/config_loader.py`, `giq/paths.py`, `giq/io_utils.py`, `giq/logging_utils.py`, `giq/pipeline.py`.

### 2026-11-30 — Exclude nested hackathon repo (`44045c4`)
- Removed the nested `hackathon/` directory from tracking to keep the repo clean.
- Confirmed `config/telecom.yaml` and `config/bank.yaml` are present.

### 2026-11-30 — Fix Part 2 synthetic telecom data generation (`9b64cfe`)
- Repaired `giq/data/synth_telecom.py` to generate 1,500 telecom complaints with planted patterns and red herrings.
- Data includes Hinglish text and realistic dimensions (circle, tower_id, plan, channel, agent_id, vendor, billing_release).
- `data/sample_complaints.csv` (bundled demo data) committed at 334 KB.

### 2026-11-30 — Part 3 done (`6bab328`)
- Data loading and cleaning implemented: `giq/data/loader.py`, `giq/data/cleaner.py`.
- Cleaning handles text normalization, status mapping, duplicate/double-submission removal, date parsing.
- `data/telecom/raw/complaints.csv`, `ground_truth.json`, `truth_labels.csv` generated.

### 2026-11-30 — Part 6 done (`a3fe37e`, HEAD)
- Prevention engine and simulator complete: `giq/prevention/engine.py`, `giq/prevention/simulator.py`.
- Actions (`actions.json`), alerts (`alerts.json`), and simulation (`simulation.json`) generated under `data/telecom/processed/`.
- Live in-memory pipeline runner: `pipeline/run.py` with `run_pipeline()`, `simulate()`, `score_complaint()`.
- Streamlit dashboard: `app/streamlit_app.py`, `app/data_access.py`, `app/theme.py`, `app/views/`.
- Precomputed fallback outputs committed under `outputs/latest/`.

## Implemented Parts (from code evidence)

| Part | Name | Modules | Status |
|------|------|---------|--------|
| 1 | Foundation | `giq/config_loader.py`, `giq/paths.py`, `giq/io_utils.py`, `giq/logging_utils.py`, `giq/pipeline.py` | Complete |
| 2 | Data Generation | `giq/data/synth_telecom.py`, `data/sample_complaints.csv` | Complete |
| 3 | Data Loading & Cleaning | `giq/data/loader.py`, `giq/data/cleaner.py` | Complete |
| 4 | Embed, Cluster, Detect Patterns | `giq/nlp/embed.py`, `giq/nlp/cluster.py`, `giq/patterns/detect.py` | Complete |
| 5 | Root-Cause Engine & Evaluation | `giq/rootcause/engine.py`, `giq/rootcause/evaluate.py` | Complete |
| 6 | Prevention, Alerts, Simulator | `giq/prevention/engine.py`, `giq/prevention/simulator.py` | Complete |
| 7 | Dashboard | `app/streamlit_app.py`, `app/data_access.py`, `app/theme.py`, `app/views/` | Complete |

## Verified Outputs (from `outputs/latest/`)

- `clean.csv` — 1,479 rows (1,500 input, 21 empty-text dropped)
- `enriched.csv` — 1,479 rows with category, severity, sentiment, language
- `clusters.csv` — 1,479 rows with cluster assignments
- `cluster_summary.json` — 33 clusters, 8.7% noise, 0.59 silhouette
- `flags.csv` — 1,479 rows with repeat/CNF flags
- `patterns.json` — trends, spikes, hotspots
- `root_causes.json` — 33 root causes sorted by systemic score
- `evaluation.json` — 60% planted recall, 100% red herring flagged, 100% type accuracy
- `actions.json` — 15 prevention actions (including CNF guards)
- `alerts.json` — firing/OK status per action

## Git History (main branch)

```
a3fe37e 2026-11-30 part 6 done
6bab328 2026-11-30 part 3 done
9b64cfe 2026-11-30 Fix Part 2 synthetic telecom data generation
44045c4 2026-11-30 exclude nested hackathon repo
308c8c3 2026-11-30 snapshot before part 2 repair
```

All commits on `main` are dated 2026-11-30. Additional commits exist on other branches/reflogs (cline checkpoints) but are not part of `main` history.