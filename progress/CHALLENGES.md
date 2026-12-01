# GrievanceIQ — Challenges Solved

Real problems encountered during development and how each was fixed.

## 1. NaN crash on blank complaint_text

**Problem:** The cleaning stage crashed when `complaint_text` was blank or NaN. TF-IDF vectorization and downstream stages could not handle empty or null text values, causing a traceback during pipeline execution.

**Fix:** `giq/data/cleaner.py` now drops rows with empty `complaint_text` during cleaning and reports the count in `clean_report.json`. The embedding stage (`pipeline/run.py`, `embed_stage`) fills missing text with `""` before vectorization. Verified: 1,500 input → 1,479 output (21 empty-text rows dropped).

## 2. Hardcoded simulation scenarios replaced by live `simulate()`

**Problem:** The original simulator used static pre-generated `top1/top3/all` scenarios stored in `simulation.json`. Judges could not explore the impact of arbitrary action subsets — only the three hardcoded scenarios were available.

**Fix:** `pipeline/run.py` implements `simulate(selected_action_ids, result, horizon)` — a live what-if function that computes baseline vs with-actions projections for ANY action subset over a configurable horizon (default 6 months). Multiplicative survival handles overlap so complaints are never double-counted. The dashboard's Simulator tab calls this live function.

## 3. Cluster naming fallback never returns "Other"

**Problem:** Early cluster labeling fell back to the literal word "Other" for clusters without a clear dominant dimension value, producing unhelpful labels like "Other" or "cluster-5".

**Fix:** `pipeline/run.py` implements `attach_cluster_names()` and `_cluster_display_name()` — every cluster gets a human-readable name like "Network · MP-T-0417" or "Billing · v4.2" based on dominant category plus the top hotspot dimension value. If no dimension value is available, it falls back to just the category display name (e.g. "Billing"), never "Other".

## 4. Empty text rows crash validation

**Problem:** Uploaded CSVs with empty required columns caused cryptic errors during pipeline execution.

**Fix:** `app/streamlit_app.py` (`_validate_uploaded_csv`) checks for empty values in required columns (`complaint_id`, `created_at`, `customer_id`, `complaint_text`) and reports them as validation errors with row counts before the pipeline runs.

## 5. Pipeline failure at any stage crashes the dashboard

**Problem:** An exception in any pipeline stage would propagate up and crash the Streamlit app.

**Fix:** `pipeline/run.py` (`run_pipeline`) wraps each stage in try/except, logs the error with stage name, and raises `PipelineError`. The Streamlit app catches `PipelineError` and generic exceptions separately, showing user-friendly error messages without crashing.

## 6. Windows file locking when mirroring outputs/latest

**Problem:** On Windows, `shutil.rmtree` and `shutil.copytree` failed when files were locked (e.g., by an open file handle or antivirus), breaking the `outputs/latest/` mirror.

**Fix:** `pipeline/run.py` (`_remove_dir`) uses a custom `onerror` handler that `chmod`s read-only files before retrying. If mirroring still fails, the run ID is still recorded so the app can locate `outputs/<run_id>/` directly.