# GrievanceIQ

**Root-cause intelligence for repeat-complaint prevention** — finds systemic patterns in telecom grievances and recommends targeted actions.

[Live demo](<STREAMLIT_URL>)

---

## Problem

Telecom grievance teams drown in repeat complaints. The same issues surface again and again — dropped calls on one tower, wrong charges after a billing release, SIM activations stuck with a vendor — yet each ticket is handled in isolation. Two common failure modes:

* **Repeat complaints:** The same customer calls back because the original fix didn't stick.
* **"Closed but not fixed":** Tickets are marked closed while the underlying issue persists, papered over by closure metrics that look good but don't reflect reality.

Without systemic root-cause analysis, teams treat symptoms instead of causes, and the same clusters of complaints keep recurring.

---

## Solution

GrievanceIQ processes raw complaint data through a live pipeline that cleans, enriches, clusters, and analyzes every ticket. It surfaces systemic root causes — not individual tickets — and recommends specific, prioritized actions with expected impact. Built for hackathon judges to explore live: upload a CSV, watch the pipeline run, and drill into root causes, actions, and what-if simulations.

---

## Key Features

* **Live pipeline** — run the full analysis (clean → enrich → cluster → root causes → actions → evaluation) on your own CSV or bundled demo data
* **Root cause cards** — each cluster gets a plain-English story: what's happening, why, and what to do, with systemic score and confidence
* **Action recommendations** — prioritized (P1/P2/P3) prevention actions with owner, effort, expected reduction %, and proactive customer messages (EN + Hinglish)
* **What-if simulation** — model the impact of any subset of actions over a 6-month horizon with multiplicative overlap handling
* **Check a complaint** — score a single new complaint against trained models to get its likely root cause, repeat risk, and recommended action
* **Dark mode** — full light/dark theme toggle with synchronized Plotly charts
* **CSV upload plus demo data** — upload your own complaints CSV (14-column schema) or use the bundled 1,500-row synthetic telecom dataset

---

## How It Works

```mermaid
flowchart LR
    A[Clean] --> B[Enrich]
    B --> C[Cluster]
    C --> D[Root Causes]
    D --> E[Actions]
    E --> F[Simulation]
    F --> G[Evaluation]
```

| Stage | What happens |
|-------|-------------|
| **Clean** | Text normalization (URL/email/phone masking, NFKC, HTML unescape), status mapping, duplicate/double-submission removal, date parsing |
| **Enrich** | Category, severity, sentiment, language tagging (rules + optional LLM) |
| **Cluster** | TF-IDF + TruncatedSVD embeddings, HDBSCAN per-category with KMeans fallback, noise reassignment |
| **Root causes** | Facts builder → LLM (validated) → rules fallback → root causes sorted by systemic score |
| **Actions** | One prevention action per systemic root cause with priority, effort, owner, expected reduction, early-warning rule |
| **Simulation** | Live what-if: baseline vs with-actions projection over 6 months with multiplicative survival |
| **Evaluation** | Matches planted patterns and red herrings against detected root causes; reports recall, type accuracy |

---

## Try It in 3 Steps (for Judges)

1. **Open the live demo:** <STREAMLIT_URL>
2. **Demo data loads automatically** — the bundled 1,500-row synthetic telecom dataset is pre-loaded; the pipeline results are shown immediately
3. **Explore the tabs** — Overview (KPIs + check-a-complaint), Root Causes, Hotspots, Explorer, Actions, Simulator, Ask, Evaluation

---

## Dataset Format

The complaints CSV uses the following 14 columns:

| Column | Description |
|--------|-------------|
| `complaint_id` | Unique complaint identifier (e.g. `CMP-0001`) |
| `created_at` | Timestamp when the complaint was filed |
| `customer_id` | Unique customer identifier |
| `circle` | Telecom circle/region (e.g. `Maharashtra`, `Delhi`) |
| `tower_id` | Cell tower identifier (e.g. `MP-T-0417`) |
| `plan` | Customer's tariff plan (e.g. `Unlimited 5G`) |
| `channel` | How the complaint was raised (e.g. `App`, `Call Center`) |
| `agent_id` | Handling agent identifier (e.g. `AG-200`) |
| `vendor` | Third-party vendor involved (e.g. `VEND-5`) |
| `billing_release` | Billing system release version (e.g. `R23.1`) |
| `complaint_text` | Free-text complaint description |
| `status` | Ticket status (e.g. `Open`, `Closed`, `Reopened`) |
| `resolved_at` | Resolution timestamp (empty if unresolved) |
| `resolution_note` | Agent's resolution notes |

**Note:** The sample data (`data/sample_complaints.csv`) is fully synthetic — generated for demonstration with planted patterns for evaluation. No real customer data is used.

---

## Tech Stack

* **Python 3.14** — runtime
* **pandas** — data manipulation
* **numpy / scipy** — numerical computing
* **scikit-learn** — TF-IDF, TruncatedSVD, HDBSCAN, KMeans, MiniBatchKMeans
* **PyYAML** — domain configuration
* **requests** — HTTP client
* **python-dotenv** — environment variable loading
* **Streamlit** — web dashboard
* **Plotly** — interactive visualizations
* **pytest** — testing
* **joblib** — model persistence

---

## Run Locally

```bash
# 1. Clone the repo
git clone <STREAMLIT_URL>
cd projects

# 2. Create a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the app
streamlit run app/streamlit_app.py
```

The app loads the bundled demo data automatically on first visit via `outputs/latest/` (precomputed fallback). No API keys required — the LLM provider defaults to `mock`.

---

## Project Structure

```
projects/
├── app/                          # Streamlit dashboard
│   ├── streamlit_app.py          # Main app entry point
│   ├── data_access.py            # Cached data loading
│   ├── theme.py                  # Light/dark theme constants
│   └── views/                    # Tab views
├── config/                       # Domain YAML configs (telecom.yaml, bank.yaml)
├── data/
│   ├── sample_complaints.csv     # Bundled 1,500-row synthetic demo data (committed)
│   └── telecom/                  # Generated per-domain data (gitignored)
├── giq/                          # Core pipeline library
│   ├── config_loader.py          # Config validation & loading
│   ├── paths.py                  # Centralized path management
│   ├── io_utils.py               # CSV/JSON read/write helpers
│   ├── logging_utils.py          # Standardized logging
│   ├── pipeline.py               # CLI orchestrator
│   ├── data/                     # Loading, cleaning, synthetic generation
│   ├── llm/                      # LLM client + enrichment
│   ├── nlp/                      # Embeddings + clustering
│   ├── patterns/                 # Pattern detection
│   ├── rootcause/                # Root-cause engine + evaluation
│   └── prevention/               # Actions, alerts, simulator
├── pipeline/                     # Live in-memory pipeline runner
│   └── run.py                    # run_pipeline(), simulate(), score_complaint()
├── outputs/
│   └── latest/                   # Precomputed fallback (committed)
├── scripts/                      # Verification and code-generation scripts
├── tests/                        # pytest suites
├── progress/                     # Submission documentation
├── .streamlit/
│   └── config.toml               # Streamlit server/theme config
├── .env.example                  # Environment template
├── .gitignore                    # Git exclusions
├── requirements.txt              # Pinned Python dependencies
├── runtime.txt                   # Python version pin
└── README.md                     # This file
```

---

## Evaluation Results

All numbers below come from the committed `outputs/latest/evaluation.json` (precomputed pipeline run on the 1,500-row demo dataset). Nothing is invented.

| Metric | Value |
|--------|-------|
| Complaints processed | 1,500 input → 1,479 after cleaning (21 empty-text rows dropped) |
| Clusters identified | 33 |
| Noise share | 8.7% |
| Silhouette score | 0.59 |
| Systemic clusters (score ≥ 50) | 13 / 33 |
| Average systemic score | 39.01 |
| Planted patterns matched (recall) | 3 / 5 = 60% |
| Red herrings correctly rejected | 2 / 2 = 100% |
| Root cause type accuracy | 100% (3/3 matched with correct type) |
| Prevention actions generated | 15 (including CNF guard actions) |

*Planted patterns:* 5 synthetic root causes were embedded in the demo data; 3 were recovered with correct type. 2 were not matched by the current rule+LLM fallback configuration. Both red herring patterns (one-day outage, festive surge) were correctly flagged as non-systemic.

---

## Limitations and Future Work

* **Recall on planted patterns is 60%** — 2 of 5 planted patterns were not recovered; the LLM-free rules fallback misses some dimension-value combinations
* **Red herring detection relies on temporal windowing** — a one-day outage coincidentally aligned with a real cluster could be misclassified
* **Demo data is synthetic** — real-world telecom data may have different column names, missing values, or text patterns requiring config changes
* **No real LLM integration by default** — the mock provider is used unless `GEMINI_API_KEY` or `GROQ_API_KEY` is set; LLM-enhanced root causes require an API key
* **Single-domain focus** — telecom is fully implemented; the bank domain config exists but is deferred to a later phase

---

## Team and Hackathon

**Project:** GrievanceIQ
**Hackathon:** [Hackathon name]
**Team:** [Team members]