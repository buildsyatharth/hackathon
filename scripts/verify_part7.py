"""Verification script for GrievanceIQ Part 7: light dashboard."""
from __future__ import annotations

import py_compile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts._verify_lib import Checker, config_from_args
from app.streamlit_app import format_root_cause_name

ROOT = Path(__file__).parent.parent
APP = ROOT / "app"
SRC = ["data_access.py", "streamlit_app.py"]
FILES = ["clean.csv", "enriched.csv", "clusters.csv", "root_causes.json",
         "actions.json", "simulation.json", "evaluation.json"]
FORBIDDEN = ["telecom", "tower", "prepaid", "postpaid", "gst", "recharge",
             "sim card", "mnp", "roaming"]


def _compiles(path: Path) -> bool:
    try:
        py_compile.compile(str(path), doraise=True)
        return True
    except Exception:
        return False


def main() -> None:
    cfg, _ = config_from_args()
    from giq.paths import get_paths
    paths = get_paths(cfg)
    checker = Checker()

    for name in SRC:
        p = APP / name
        checker.check(f"app\\{name} exists", p.exists())
        checker.check(f"app\\{name} compiles", _compiles(p) if p.exists() else False)

    offenders = [str(p.relative_to(ROOT)) for p in APP.rglob("*.py")
                 if any(w in p.read_text(encoding="utf-8", errors="ignore").lower()
                        for w in FORBIDDEN)]
    checker.check("no domain words in app/", not offenders, str(offenders))

    missing = [n for n in FILES if not (paths.processed_dir / n).exists()]
    checker.check("processed files exist", not missing, str(missing))

    from app.data_access import load_csv, load_json
    clean = load_csv(str(paths.clean))
    flags = load_csv(str(paths.flags))
    root_causes = load_json(str(paths.root_causes))
    simulation = load_json(str(paths.simulation))
    checker.check("clean.csv loads", clean is not None)
    checker.check("flags.csv loads", flags is not None)
    checker.check("root_causes.json loads", root_causes is not None)
    checker.check("simulation.json loads", simulation is not None)
    repeat_rate = float(flags["is_repeat"].mean())
    cnf_rate = float(flags["closed_not_fixed"].mean())
    systemic = sum(1 for rc in root_causes if rc.get("is_systemic"))
    reduction = next((float(s.get("pct_reduction", 0.0))
                      for s in (simulation or {}).get("scenarios", [])
                      if s.get("name") == "all"), 0.0)
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py")).run()
    checker.check("app loads without exception", not at.exception)

    for page in ["Overview", "Root causes", "Actions"]:
        at_page = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py")).run()
        at_page.sidebar.children[1].set_value(page)
        at_page.run()
        checker.check(f"page '{page}' renders without exception", not at_page.exception)

    at.sidebar.children[1].set_value("Overview")
    at.run()
    checker.check("overview page renders", not at.exception)
    metrics = {m.label: m.value for m in at.metric}
    checker.check("KPI: total complaints",
                  metrics.get("Total complaints") == f"{len(clean):,}",
                  f"got {metrics.get('Total complaints')}")
    checker.check("KPI: repeat rate",
                  metrics.get("Repeat rate") == f"{repeat_rate:.1%}")
    checker.check("KPI: closed-not-fixed rate",
                  metrics.get("Closed-not-fixed rate") == f"{cnf_rate:.1%}")
    checker.check("KPI: systemic root causes",
                  metrics.get("Systemic root causes") == str(systemic))
    checker.check("KPI: projected monthly reduction",
                  metrics.get("Projected monthly reduction") == f"{reduction:.1f}%")

    expected_top_raw = max(root_causes, key=lambda rc: rc["systemic_score"])["cluster_label"]
    expected_top = format_root_cause_name(expected_top_raw)
    table = at.dataframe[0].value
    checker.check("top root cause is highest systemic_score",
                  str(table.iloc[0, 0]) == expected_top,
                  f"got {table.iloc[0, 0]}, expected {expected_top}")

    checker.finish()

if __name__ == "__main__":
    main()