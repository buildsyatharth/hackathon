"""Verification script for GrievanceIQ Part 2 (synthetic telecom data)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from giq.data.generate import generate_dataset
from giq.paths import get_paths
from scripts._verify_lib import Checker, config_from_args, ensure_step, run_pytest


HINGLISH_MARKERS = {
    "hai", "nahi", "ka", "ke", "ki", "mein", "se", "ko", "ho", "raha",
    "rahi", "kya", "aur", "par", "baad", "pehle", "aaya", "gaya", "kar",
    "tha", "thi", "wala", "phir", "zyada", "bahut", "abhi", "liye",
}


def _count_hinglish(texts: list[str]) -> float:
    """Estimate share of texts containing Roman-script Hinglish markers."""
    if not texts:
        return 0.0
    hits = 0
    for t in texts:
        tokens = set(re.findall(r"[a-zA-Z]+", t.lower()))
        if tokens & HINGLISH_MARKERS:
            hits += 1
    return hits / len(texts)


def main() -> int:
    """Execute Part 2 checks and pytest suite."""
    cfg = config_from_args()
    paths = get_paths(cfg)
    ensure_step(cfg, "generate")

    chk = Checker("Part 2: Synthetic Telecom Data")

    complaints_path = paths.raw_complaints
    truth_path = paths.truth_labels
    gt_path = paths.ground_truth

    chk.check("complaints.csv exists", complaints_path.exists(), str(complaints_path))
    chk.check("truth_labels.csv exists", truth_path.exists(), str(truth_path))
    chk.check("ground_truth.json exists", gt_path.exists(), str(gt_path))
    if not (complaints_path.exists() and truth_path.exists() and gt_path.exists()):
        return chk.finish()

    df = pd.read_csv(complaints_path, dtype=str, keep_default_na=False)
    truth_df = pd.read_csv(truth_path, dtype=str, keep_default_na=False)
    gt = json.loads(gt_path.read_text(encoding="utf-8"))

    n_expected = int(cfg.dataset["n_rows"])
    chk.check("row count matches n_rows", len(df) == n_expected, f"got {len(df)}, expected {n_expected}")
    chk.check("columns match cfg.field_names in order", list(df.columns) == cfg.field_names, str(list(df.columns)))
    chk.check("complaint_id values are unique", df["complaint_id"].nunique() == len(df))

    start_str = str(cfg.dataset["start_date"])
    end_str = str(cfg.dataset["end_date"]) + "T23:59:59"
    in_window = ((df["created_at"] >= start_str) & (df["created_at"] <= end_str)).all()
    chk.check("all created_at within dataset window", bool(in_window))

    merged = df.merge(truth_df, on="complaint_id", how="inner")

    expected_counts = {item["pattern_id"]: item["expected_count"] for item in gt}
    for pid, exp_cnt in expected_counts.items():
        actual = int((merged["pattern_id"] == pid).sum())
        lo = exp_cnt * 0.85
        hi = exp_cnt * 1.15
        chk.check(
            f"pattern {pid} count within +-15%",
            lo <= actual <= hi,
            f"actual={actual}, expected={exp_cnt} [{lo:.1f}, {hi:.1f}]",
        )

    p1_win = merged[
        (merged["true_category"] == "network_fault")
        & (merged["tower_id"] == "MP-T-0417")
        & (merged["created_at"] >= "2026-06-10")
        & (merged["created_at"] <= "2026-08-20T23:59:59")
    ]
    p1_share_win = float((p1_win["pattern_id"] == "P1_TOWER_FAULT").mean()) if len(p1_win) else 0.0
    chk.check("P1 share among MP-T-0417 network_fault in window >= 80%", p1_share_win >= 0.80, f"{p1_share_win:.2f}")

    p1_rows = merged[merged["pattern_id"] == "P1_TOWER_FAULT"]
    p1_tower_share = float((p1_rows["tower_id"] == "MP-T-0417").mean()) if len(p1_rows) else 0.0
    chk.check("P1 share on tower MP-T-0417 >= 80%", p1_tower_share >= 0.80, f"{p1_tower_share:.2f}")

    p1_repeat_hits = 0
    p1_sorted = p1_rows.sort_values("created_at")
    p1_dt = pd.to_datetime(p1_sorted["created_at"], errors="coerce")
    for idx_i, (row_i, dt_i) in enumerate(zip(p1_sorted.itertuples(), p1_dt)):
        later = p1_sorted.iloc[idx_i + 1 :]
        later_dt = p1_dt.iloc[idx_i + 1 :]
        matches = later[
            (later["customer_id"] == row_i.customer_id)
            & (later["true_category"] == row_i.true_category)
            & ((later_dt - dt_i).dt.total_seconds() > 0)
            & ((later_dt - dt_i).dt.total_seconds() <= 30 * 86400)
        ]
        if len(matches) > 0:
            p1_repeat_hits += 1
    p1_rep_rate = p1_repeat_hits / len(p1_rows) if len(p1_rows) else 0.0
    chk.check("P1 repeat within 30d >= 40%", p1_rep_rate >= 0.40, f"{p1_rep_rate:.2f}")

    p2_rows = merged[merged["pattern_id"] == "P2_BILLING_BUG"]
    p2_v42 = float((p2_rows["billing_release"] == "v4.2").mean()) if len(p2_rows) else 0.0
    p2_in_win = float(
        ((p2_rows["created_at"] >= "2026-08-05") & (p2_rows["created_at"] <= "2026-08-31T23:59:59")).mean()
    ) if len(p2_rows) else 0.0
    chk.check("P2 billing_release v4.2 >= 95%", p2_v42 >= 0.95, f"{p2_v42:.2f}")
    chk.check("P2 within 2026-08-05..2026-08-31 >= 95%", p2_in_win >= 0.95, f"{p2_in_win:.2f}")

    r1_rows = merged[merged["pattern_id"] == "R1_FESTIVE_SURGE"]
    r1_max_circle = float(r1_rows["circle"].value_counts(normalize=True).max()) if len(r1_rows) else 1.0
    chk.check("R1 no circle > 30%", r1_max_circle <= 0.30, f"max={r1_max_circle:.2f}")

    r2_rows = merged[merged["pattern_id"] == "R2_ONE_DAY_OUTAGE"]
    r2_ok = (
        len(r2_rows) > 0
        and (r2_rows["created_at"].str.startswith("2026-09-09")).all()
        and (r2_rows["circle"] == "Maharashtra").all()
    )
    chk.check("R2 all on 2026-09-09 in Maharashtra", bool(r2_ok), f"n={len(r2_rows)}")

    texts = df["complaint_text"].tolist()
    non_empty_texts = [t for t in texts if t.strip()]
    hinglish_share = _count_hinglish(non_empty_texts)
    caps_share = sum(1 for t in non_empty_texts if len(t) >= 4 and t.isupper()) / max(1, len(non_empty_texts))
    short_share = sum(1 for t in non_empty_texts if len(t.split()) <= 4) / max(1, len(non_empty_texts))

    chk.check("hinglish share in [0.30, 0.55]", 0.30 <= hinglish_share <= 0.55, f"{hinglish_share:.2f}")
    chk.check("ALL CAPS share in [0.03, 0.14]", 0.03 <= caps_share <= 0.14, f"{caps_share:.2f}")
    chk.check("short text share in [0.04, 0.22]", 0.04 <= short_share <= 0.22, f"{short_share:.2f}")

    closed_share = float(df["status"].isin(["Resolved", "Closed"]).mean())
    chk.check("resolved/closed share near 0.78 (+-0.06)", abs(closed_share - 0.78) <= 0.06, f"{closed_share:.2f}")

    dup_rate = float((truth_df["is_duplicate"].astype(str) == "1").mean())
    odd_case = df["channel"].apply(lambda v: v != v.strip() or v.isupper() or v.islower()).any()
    blank_texts = sum(1 for t in texts if not t.strip())
    chk.check("duplicates >= 1%", dup_rate >= 0.01, f"{dup_rate:.4f}")
    chk.check("odd case/spacing channels present", bool(odd_case))
    chk.check("blank complaint_text count >= 3", blank_texts >= 3, f"got {blank_texts}")

    planted_cnt = sum(1 for g in gt if g.get("kind") == "planted")
    rh_cnt = sum(1 for g in gt if g.get("kind") == "red_herring")
    chk.check("ground_truth has 7 entries (5 planted, 2 red_herring)", len(gt) == 7 and planted_cnt == 5 and rh_cnt == 2)
    no_tower_in_text = not any("MP-T-0417" in t for t in texts)
    chk.check("no complaint_text contains MP-T-0417", no_tower_in_text)

    bytes_before = complaints_path.read_bytes()
    generate_dataset(cfg)
    bytes_after = complaints_path.read_bytes()
    chk.check("deterministic complaints.csv across repeated runs", bytes_before == bytes_after)

    print("\n--- Sample 12 Complaints ---")
    sample_df = df.sample(n=min(12, len(df)), random_state=42)
    for r in sample_df.itertuples():
        print(f"{r.complaint_id} | {r.created_at} | {r.circle} | {r.channel} | {r.status} | {r.complaint_text[:80]}")

    pytest_code = run_pytest("tests/test_part2_*.py")
    chk.check("pytest tests/test_part2_*.py passed", pytest_code == 0, f"exit={pytest_code}")

    return chk.finish()


if __name__ == "__main__":
    raise SystemExit(main())


