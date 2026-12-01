"""Final source scan for 'Other ·' and raw 'cluster-' issues."""
from pathlib import Path
import re

app_src = Path("app/streamlit_app.py").read_text(encoding="utf-8")
pipe_src = Path("pipeline/run.py").read_text(encoding="utf-8")

issues = []

if "Other ·" in app_src:
    issues.append("'Other ·' found in streamlit_app.py")

# Check for raw cluster_label output without formatting
for m in re.finditer(r"\{scored\[.cluster_label.\]\}", app_src):
    line_no = app_src[: m.start()].count("\n") + 1
    issues.append(f"streamlit_app.py line {line_no}: raw cluster_label output")

# Check pipeline/run.py for bare 'Other' output (not in CATEGORY_DISPLAY or comments)
for i, line in enumerate(pipe_src.split("\n"), 1):
    stripped = line.strip()
    if "Other" in stripped:
        # Skip comments and CATEGORY_DISPLAY entries
        if stripped.startswith("#"):
            continue
        if '"other"' in stripped or "'other'" in stripped:
            continue
        if "CATEGORY_DISPLAY" in stripped:
            continue
        # Check if it's returning 'Other' as a string literal
        if '"Other"' in stripped or "'Other'" in stripped:
            issues.append(f"pipeline/run.py line {i}: {stripped}")

if issues:
    print("ISSUES FOUND:")
    for i in issues:
        print(f"  - {i}")
else:
    print("SOURCE SCAN CLEAN: No 'Other ·' or raw 'cluster-' issues")