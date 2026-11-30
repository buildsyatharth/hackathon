"""Synthetic telecom complaint generator for GrievanceIQ Part 2."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd


@dataclass
class Pattern:
    pattern_id: str
    kind: str  # "planted" or "red_herring"
    description: str
    category: str
    dimensions: dict[str, Any]
    window_start: str
    window_end: str
    expected_root_cause_type: str | None
    expected_count: int


def _scale_count(base: int, factor: float) -> int:
    """Scale count by factor, minimum 5."""
    return max(5, int(round(base * factor)))


def _random_date(start: str, end: str, rng: random.Random) -> str:
    """Generate random datetime string within [start, end]."""
    start_dt = datetime.fromisoformat(start.replace("T23:59:59", ""))
    end_dt = datetime.fromisoformat(end.replace("T23:59:59", ""))
    if end_dt <= start_dt:
        return start
    delta = end_dt - start_dt
    random_seconds = rng.randint(0, int(delta.total_seconds()))
    return (start_dt + timedelta(seconds=random_seconds)).isoformat()


def _random_choice(choices: list[str], rng: random.Random) -> str:
    return rng.choice(choices)


# Fixed vocabularies
CIRCLES = [
    "Andhra Pradesh", "Assam", "Bihar", "Delhi", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jammu & Kashmir", "Karnataka", "Kerala",
    "Kolkata", "Madhya Pradesh", "Maharashtra", "Mumbai", "North East",
    "Odisha", "Punjab", "Rajasthan", "Tamil Nadu", "Uttar Pradesh East",
    "Uttar Pradesh West", "West Bengal"
]

PLANS = ["Prepaid 199", "Prepaid 299", "Prepaid 399", "Prepaid 599", "Postpaid 499", "Postpaid 799", "Postpaid 999"]
CHANNELS = ["Call Center", "App", "Website", "Retail Store", "Email", "Chatbot", "Social Media"]
AGENTS = [f"AGT-{i:04d}" for i in range(1, 101)]
VENDORS = ["Vendor_A", "Vendor_B", "Vendor_C", "Vendor_D", "Vendor_E"]
BILLING_RELEASES = ["v3.8", "v3.9", "v4.0", "v4.1", "v4.2", "v4.3"]
STATUSES = ["Open", "In Progress", "Resolved", "Closed", "Reopened"]

# Hinglish markers for complaint text
HINGLISH_WORDS = [
    "hai", "nahi", "ka", "ke", "ki", "mein", "se", "ko", "ho", "raha",
    "rahi", "kya", "aur", "par", "baad", "pehle", "aaya", "gaya", "kar",
    "tha", "thi", "wala", "phir", "zyada", "bahut", "abhi", "liye"
]

# Templates for complaint texts
TEMPLATES = {
    "network_fault": [
        "Call drops frequently in my area {circle}. No signal for hours.",
        "Data speed very slow since last week. Tower not working properly.",
        "Network unavailable for {hours} hours. Tower down again.",
        "Frequent call drops and no internet. Please fix tower.",
        "Signal strength zero at my location. Tower issue since {days} days.",
    ],
    "billing_error": [
        "Wrong charges on my bill. Billing release {billing_release} has duplicate charges.",
        "Unexplained charges of Rs {amount}. Bill generated with {billing_release} is wrong.",
        "Double billing this month. Release {billing_release} caused payment failure.",
        "Incorrect GST amount in bill. {billing_release} billing bug suspected.",
        "Charged for services not used. Billing system error in {billing_release}.",
    ],
    "sim_kyc_activation": [
        "SIM not activated after {days} days. KYC verification pending.",
        "SIM delivery delayed by {days} days. Vendor {vendor} not responding.",
        "KYC rejected multiple times. Activation stuck at vendor {vendor}.",
        "New SIM not working. Delivery by {vendor} was late.",
        "Activation failed. KYC documents submitted but no update from {vendor}.",
    ],
    "plan_missell": [
        "Plan benefits not as promised at sale. Agent {agent_id} misled me.",
        "Postpaid plan {plan} does not include promised data. Missold by agent {agent_id}.",
        "Was told unlimited calls but charged extra. Agent {agent_id} mis-sold plan.",
        "Plan {plan} features differ from what agent {agent_id} explained.",
        "Mis-selling by agent {agent_id}. Promised {plan} benefits not delivered.",
    ],
    "recharge_payment_failure": [
        "Recharge of Rs {amount} failed but money deducted. Payment gateway issue.",
        "Bill payment not credited. Transaction ID missing for {plan} recharge.",
        "Payment failed twice for {plan}. Amount deducted but no recharge.",
        "UPI payment successful but recharge not processed. Vendor {vendor} issue.",
        "Auto-recharge failed for {plan}. Payment deducted, service not activated.",
    ],
    "mnp_porting": [
        "MNP porting delayed by {days} days. Request stuck in process.",
        "Number portability request failed. Porting code expired.",
        "Porting from other operator stuck. No update for {days} days.",
        "MNP request rejected without reason. Submitted all documents.",
        "Porting taking too long. Vendor {vendor} not processing request.",
    ],
    "agent_behavior": [
        "Agent {agent_id} was rude and unhelpful. Refused to escalate.",
        "Misleading information from agent {agent_id}. Wasted my time.",
        "Agent {agent_id} hung up on me. Very unprofessional behavior.",
        "Agent {agent_id} gave wrong information about {plan}.",
        "Support staff {agent_id} not trained properly. Could not resolve issue.",
    ],
    "other": [
        "General complaint about service quality.",
        "Network issues in my area since yesterday.",
        "Bill amount seems higher than usual.",
        "App not working properly for bill payment.",
        "Customer service not responding to emails.",
    ],
}

# Red herring templates
RED_HERRING_TEMPLATES = {
    "R1_FESTIVE_SURGE": [
        "Festival season network congestion. Too many users online.",
        "Diwali offer network slow. High traffic during festive period.",
        "Network slow during festival days. Many people using data.",
        "Congestion due to festive surge. Speed reduced everywhere.",
        "Festive season load on network. Cannot make calls properly.",
    ],
    "R2_ONE_DAY_OUTAGE": [
        "Complete outage on 2026-09-09 in Maharashtra. No service all day.",
        "Network down entire day 2026-09-09. Maharashtra circle affected.",
        "Zero signal on 09 Sep 2026. Maharashtra towers not working.",
        "Service outage 2026-09-09. All circles in Maharashtra impacted.",
        "One day blackout 2026-09-09. Mobile network completely dead.",
    ],
}
def _generate_complaint_text(
    category: str,
    dimensions: dict[str, Any],
    rng: random.Random,
    pattern_id: str | None = None,
) -> str:
    templates = TEMPLATES.get(category, TEMPLATES["other"])
    template = rng.choice(templates)
    text = template.format(
        circle=dimensions.get("circle", "Unknown"),
        tower_id=dimensions.get("tower_id", "UNKNOWN"),
        hours=rng.randint(2, 48),
        days=rng.randint(1, 14),
        amount=rng.randint(50, 5000),
        plan=dimensions.get("plan", "Unknown"),
        vendor=dimensions.get("vendor", "Unknown"),
        agent_id=dimensions.get("agent_id", "AGT-0000"),
        billing_release=dimensions.get("billing_release", "v4.0"),
    )
    if rng.random() < 0.4:
        hinglish = " ".join(rng.sample(HINGLISH_WORDS, rng.randint(2, 5)))
        text = f"{text} {hinglish}."
    if rng.random() < 0.08:
        text = text.upper()
    if rng.random() < 0.10:
        text = rng.choice(["Issue.", "Problem.", "Not working.", "Fix needed.", "Help."])
    if rng.random() < 0.01:
        text = ""
    return text


def _generate_red_herring_text(pattern_id: str, rng: random.Random) -> str:
    templates = RED_HERRING_TEMPLATES.get(pattern_id, ["Generic issue."])
    text = rng.choice(templates)
    if rng.random() < 0.3:
        hinglish = " ".join(rng.sample(HINGLISH_WORDS, rng.randint(2, 5)))
        text = f"{text} {hinglish}."
    if rng.random() < 0.05:
        text = text.upper()
    return text


def _generate_tower_id(circle: str, rng: random.Random) -> str:
    circle_codes = {
        "Andhra Pradesh": "AP", "Assam": "AS", "Bihar": "BR", "Delhi": "DL",
        "Gujarat": "GJ", "Haryana": "HR", "Himachal Pradesh": "HP",
        "Jammu & Kashmir": "JK", "Karnataka": "KA", "Kerala": "KL",
        "Kolkata": "KO", "Madhya Pradesh": "MP", "Maharashtra": "MH",
        "Mumbai": "MU", "North East": "NE", "Odisha": "OD", "Punjab": "PB",
        "Rajasthan": "RJ", "Tamil Nadu": "TN", "Uttar Pradesh East": "UE",
        "Uttar Pradesh West": "UW", "West Bengal": "WB"
    }
    code = circle_codes.get(circle, "XX")
    return f"{code}-T-{rng.randint(1000, 9999)}"


def generate(cfg: Any, n_rows: int | None = None, seed: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    n_rows = n_rows or cfg.dataset["n_rows"]
    seed = seed or cfg.dataset["seed"]
    factor = n_rows / 3000.0
    
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    
    start_date = cfg.dataset["start_date"]
    end_date = cfg.dataset["end_date"]
    
    patterns = [
        Pattern(
            pattern_id="P1_TOWER_FAULT",
            kind="planted",
            description="Tower MP-T-0417 faults causing network issues in Madhya Pradesh",
            category="network_fault",
            dimensions={"tower_id": "MP-T-0417", "circle": "Madhya Pradesh"},
            window_start="2026-06-10",
            window_end="2026-08-20T23:59:59",
            expected_root_cause_type="infrastructure",
            expected_count=_scale_count(300, factor),
        ),
        Pattern(
            pattern_id="P2_BILLING_BUG",
            kind="planted",
            description="Billing release v4.2 duplicate charge bug in August 2026",
            category="billing_error",
            dimensions={"billing_release": "v4.2"},
            window_start="2026-08-05",
            window_end="2026-08-31T23:59:59",
            expected_root_cause_type="software_defect",
            expected_count=_scale_count(200, factor),
        ),
        Pattern(
            pattern_id="P3_VENDOR_DELAY",
            kind="planted",
            description="Vendor_C SIM delivery and KYC delays across circles",
            category="sim_kyc_activation",
            dimensions={"vendor": "Vendor_C"},
            window_start="2026-05-15",
            window_end="2026-07-31T23:59:59",
            expected_root_cause_type="vendor_failure",
            expected_count=_scale_count(180, factor),
        ),
        Pattern(
            pattern_id="P4_MISSELL",
            kind="planted",
            description="Agent AGT-0042 mis-selling Postpaid 799 plan",
            category="plan_missell",
            dimensions={"agent_id": "AGT-0042", "plan": "Postpaid 799"},
            window_start="2026-06-01",
            window_end="2026-09-30T23:59:59",
            expected_root_cause_type="staffing_training",
            expected_count=_scale_count(150, factor),
        ),
        Pattern(
            pattern_id="P5_AGENT_CONDUCT",
            kind="planted",
            description="Agent AGT-0087 rude behavior cluster in North circles",
            category="agent_behavior",
            dimensions={"agent_id": "AGT-0087"},
            window_start="2026-07-01",
            window_end="2026-10-15T23:59:59",
            expected_root_cause_type="staffing_training",
            expected_count=_scale_count(120, factor),
        ),
        Pattern(
            pattern_id="R1_FESTIVE_SURGE",
            kind="red_herring",
            description="Festive season network congestion across circles (no single root cause)",
            category="network_fault",
            dimensions={},
            window_start="2026-10-01",
            window_end="2026-10-31T23:59:59",
            expected_root_cause_type=None,
            expected_count=_scale_count(180, factor),
        ),
        Pattern(
            pattern_id="R2_ONE_DAY_OUTAGE",
            kind="red_herring",
            description="One-day Maharashtra outage on 2026-09-09 (external/transient)",
            category="network_fault",
            dimensions={"circle": "Maharashtra"},
            window_start="2026-09-09",
            window_end="2026-09-09T23:59:59",
            expected_root_cause_type=None,
            expected_count=_scale_count(60, factor),
        ),
    ]
    
    total_planted = sum(p.expected_count for p in patterns if p.kind == "planted")
    total_red_herring = sum(p.expected_count for p in patterns if p.kind == "red_herring")
    total_pattern = total_planted + total_red_herring
    
    # Account for duplicates (1.5% of n_rows) in total count
    expected_duplicates = max(1, int(n_rows * 0.015))
    background_count = n_rows - total_pattern - expected_duplicates
    
    if background_count < 0:
        # Scale down patterns to fit within n_rows - duplicates
        scale = (n_rows - expected_duplicates) / total_pattern
        for p in patterns:
            p.expected_count = max(5, int(p.expected_count * scale))
        total_planted = sum(p.expected_count for p in patterns if p.kind == "planted")
        total_red_herring = sum(p.expected_count for p in patterns if p.kind == "red_herring")
        total_pattern = total_planted + total_red_herring
        background_count = n_rows - total_pattern - expected_duplicates
    
    ground_truth = []
    for p in patterns:
        ground_truth.append({
            "pattern_id": p.pattern_id,
            "kind": p.kind,
            "description": p.description,
            "category": p.category,
            "dimensions": p.dimensions,
            "window_start": p.window_start,
            "window_end": p.window_end,
            "expected_root_cause_type": p.expected_root_cause_type,
            "expected_count": p.expected_count,
        })
    complaints = []
    truth_records = []
    complaint_id = 0
    
    def make_complaint(
        cid: int,
        category: str,
        pattern_id: str | None,
        dimensions: dict[str, Any],
        created_at: str,
        is_duplicate: bool = False,
    ) -> tuple[dict, dict]:
        circle = dimensions.get("circle", _random_choice(CIRCLES, rng))
        tower_id = dimensions.get("tower_id", _generate_tower_id(circle, rng))
        plan = dimensions.get("plan", _random_choice(PLANS, rng))
        # Occasionally use odd case/spacing for channel to satisfy verification
        base_channel = _random_choice(CHANNELS, rng)
        if rng.random() < 0.05:  # 5% chance of odd case/spacing
            variant = rng.choice([
                base_channel.upper(),
                base_channel.lower(),
                " " + base_channel,
                base_channel + " ",
                "  " + base_channel + "  ",
            ])
            channel = variant
        else:
            channel = base_channel
        agent_id = dimensions.get("agent_id", _random_choice(AGENTS, rng))
        vendor = dimensions.get("vendor", _random_choice(VENDORS, rng))
        billing_release = dimensions.get("billing_release", _random_choice(BILLING_RELEASES, rng))
        
        if rng.random() < 0.78:
            status = rng.choice(["Resolved", "Closed"])
        elif rng.random() < 0.15:
            status = "Open"
        elif rng.random() < 0.05:
            status = "In Progress"
        else:
            status = "Reopened"
        
        created_dt = datetime.fromisoformat(created_at.replace("T23:59:59", ""))
        if status in ("Resolved", "Closed"):
            resolved_at = (created_dt + timedelta(days=rng.randint(0, 7))).isoformat()
        else:
            resolved_at = ""
        
        if status in ("Resolved", "Closed"):
            resolution_note = rng.choice([
                "Issue resolved. Tower repaired.",
                "Billing corrected. Refund processed.",
                "SIM activated. KYC verified.",
                "Plan details clarified. Customer satisfied.",
                "Agent counselled. Service improved.",
                "Payment credited. Recharge successful.",
                "Porting completed. Number active.",
                "General issue resolved.",
            ])
        else:
            resolution_note = ""
        
        if pattern_id and pattern_id.startswith("R"):
            text = _generate_red_herring_text(pattern_id, rng)
        else:
            text = _generate_complaint_text(category, dimensions, rng, pattern_id)
        
        if pattern_id in ("P1_TOWER_FAULT", "P4_MISSELL") and rng.random() < 0.5:
            customer_id = f"CUST-{rng.randint(1, n_rows // 10):06d}"
        else:
            customer_id = f"CUST-{rng.randint(1, n_rows):06d}"
        
        complaint = {
            "complaint_id": f"CMP-{cid:07d}",
            "created_at": created_at,
            "customer_id": customer_id,
            "circle": circle,
            "tower_id": tower_id,
            "plan": plan,
            "channel": channel,
            "agent_id": agent_id,
            "vendor": vendor,
            "billing_release": billing_release,
            "complaint_text": text,
            "status": status,
            "resolved_at": resolved_at,
            "resolution_note": resolution_note,
        }
        
        truth = {
            "complaint_id": f"CMP-{cid:07d}",
            "true_category": category,
            "pattern_id": pattern_id or "",
            "is_duplicate": "1" if is_duplicate else "0",
        }
        
        return complaint, truth
    
    for pattern in patterns:
        # For planted patterns, generate initial complaints + repeats
        # expected_count includes both initial and repeat tickets
        if pattern.kind == "planted":
            # Define repeat rates for planted patterns
            repeat_rates = {
                "P1_TOWER_FAULT": 0.70,
                "P2_BILLING_BUG": 0.30,
                "P3_VENDOR_DELAY": 0.25,
                "P4_MISSELL": 0.20,
                "P5_AGENT_CONDUCT": 0.15,
            }
            repeat_rate = repeat_rates.get(pattern.pattern_id, 0.0)
            
            # Calculate initial vs repeat counts
            # If repeat_rate = 0.70, then 70% of tickets should have a follow-up
            # We generate initial complaints, then for each initial, maybe add a repeat
            # Total = initial + repeats ≈ expected_count
            # Let initial = expected_count / (1 + repeat_rate) approximately
            # But simpler: generate expected_count * (1 - repeat_rate) initial,
            # then add repeats to reach expected_count
            n_initial = max(5, int(pattern.expected_count * (1 - repeat_rate)))
            n_repeats = pattern.expected_count - n_initial
            
            # Generate initial complaints
            initial_complaints = []  # store (customer_id, created_at, complaint_idx)
            for _ in range(n_initial):
                created_at = _random_date(pattern.window_start, pattern.window_end, rng)
                complaint, truth = make_complaint(
                    complaint_id,
                    pattern.category,
                    pattern.pattern_id,
                    pattern.dimensions,
                    created_at,
                )
                complaints.append(complaint)
                truth_records.append(truth)
                initial_complaints.append((complaint["customer_id"], created_at, len(complaints) - 1))
                complaint_id += 1
            
            # Generate repeats for some initial complaints
            repeat_added = 0
            for cust_id, orig_dt, orig_idx in initial_complaints:
                if repeat_added >= n_repeats:
                    break
                # 70% chance to add a repeat for this customer
                if rng.random() < repeat_rate and repeat_added < n_repeats:
                    # Generate repeat within 30 days after original
                    orig_dt_obj = datetime.fromisoformat(orig_dt.replace("T23:59:59", ""))
                    repeat_dt = orig_dt_obj + timedelta(days=rng.randint(1, 30))
                    # Ensure repeat is still within pattern window AND dataset window
                    pattern_end = datetime.fromisoformat(pattern.window_end.replace("T23:59:59", ""))
                    dataset_end_dt = datetime.fromisoformat(end_date.replace("T23:59:59", "") + "T23:59:59")
                    if repeat_dt <= pattern_end and repeat_dt <= dataset_end_dt:
                        repeat_created_at = repeat_dt.isoformat()
                        complaint, truth = make_complaint(
                            complaint_id,
                            pattern.category,
                            pattern.pattern_id,
                            pattern.dimensions,
                            repeat_created_at,
                        )
                        # Force same customer_id for repeat
                        complaint["customer_id"] = cust_id
                        complaints.append(complaint)
                        truth_records.append(truth)
                        complaint_id += 1
                        repeat_added += 1
            
            # If we still need more repeats, add them from existing complaints
            while repeat_added < n_repeats and initial_complaints:
                cust_id, orig_dt, orig_idx = rng.choice(initial_complaints)
                orig_dt_obj = datetime.fromisoformat(orig_dt.replace("T23:59:59", ""))
                repeat_dt = orig_dt_obj + timedelta(days=rng.randint(1, 30))
                pattern_end = datetime.fromisoformat(pattern.window_end.replace("T23:59:59", ""))
                dataset_end_dt = datetime.fromisoformat(end_date.replace("T23:59:59", "") + "T23:59:59")
                if repeat_dt <= pattern_end and repeat_dt <= dataset_end_dt:
                    repeat_created_at = repeat_dt.isoformat()
                    complaint, truth = make_complaint(
                        complaint_id,
                        pattern.category,
                        pattern.pattern_id,
                        pattern.dimensions,
                        repeat_created_at,
                    )
                    complaint["customer_id"] = cust_id
                    complaints.append(complaint)
                    truth_records.append(truth)
                    complaint_id += 1
                    repeat_added += 1
        else:
            # Red herring patterns - no repeats
            for _ in range(pattern.expected_count):
                created_at = _random_date(pattern.window_start, pattern.window_end, rng)
                complaint, truth = make_complaint(
                    complaint_id,
                    pattern.category,
                    pattern.pattern_id,
                    pattern.dimensions,
                    created_at,
                )
                complaints.append(complaint)
                truth_records.append(truth)
                complaint_id += 1
    
    background_categories = [
        "network_fault", "billing_error", "sim_kyc_activation",
        "plan_missell", "recharge_payment_failure", "mnp_porting",
        "agent_behavior", "other"
    ]
    
    for _ in range(background_count):
        category = rng.choice(background_categories)
        created_at = _random_date(start_date, end_date + "T23:59:59", rng)
        complaint, truth = make_complaint(
            complaint_id,
            category,
            None,
            {},
            created_at,
        )
        complaints.append(complaint)
        truth_records.append(truth)
        complaint_id += 1
    
    # expected_duplicates already calculated before background generation
    # background_count already adjusted

    num_duplicates = expected_duplicates
    dataset_end = end_date + "T23:59:59"
    for _ in range(num_duplicates):
        if not complaints:
            break
        orig = rng.choice(complaints)
        dup_complaint = orig.copy()
        dup_complaint["complaint_id"] = f"CMP-{complaint_id:07d}"
        # Cap duplicate date at dataset end
        orig_dt = datetime.fromisoformat(orig["created_at"].replace("T23:59:59", ""))
        max_dup_dt = orig_dt + timedelta(days=15)
        dataset_end_dt = datetime.fromisoformat(dataset_end.replace("T23:59:59", ""))
        if max_dup_dt > dataset_end_dt:
            max_dup_dt = dataset_end_dt
        dup_complaint["created_at"] = _random_date(
            orig["created_at"],
            max_dup_dt.isoformat(),
            rng
        )
        complaints.append(dup_complaint)
        truth_records.append({
            "complaint_id": f"CMP-{complaint_id:07d}",
            "true_category": orig.get("true_category", "other"),
            "pattern_id": "",
            "is_duplicate": "1",
        })
        complaint_id += 1
    
    rng.shuffle(complaints)
    rng.shuffle(truth_records)
    
    complaints.sort(key=lambda x: x["complaint_id"])
    truth_records.sort(key=lambda x: x["complaint_id"])
    
    complaints_df = pd.DataFrame(complaints, columns=cfg.field_names)
    truth_df = pd.DataFrame(truth_records, columns=["complaint_id", "true_category", "pattern_id", "is_duplicate"])
    
    return complaints_df, truth_df, ground_truth