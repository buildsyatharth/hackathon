"""Synthetic bank complaint generator for GrievanceIQ Part 7 (bank domain)."""

from __future__ import annotations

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
    issue: str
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


# Fixed vocabularies (bank domain)
BRANCHES = [
    "Downtown Branch", "Westside Branch", "Northgate Branch", "Southpoint Branch",
    "Eastside Branch", "Hilltop Branch", "Lakeside Branch", "Ridgebrook Branch",
]
CHANNELS = ["Web", "Mobile App", "Phone", "Branch"]
CATEGORIES = [
    "Credit Card Disputes", "Account Access Issues", "Loan Processing Delays",
    "Fee Disputes", "Fraud/Unauthorized Transactions", "Mobile App Issues",
    "Branch Service Complaints", "Wire Transfer Problems", "Mortgage Servicing",
    "Debit Card Issues",
]
ISSUES = {
    "Credit Card Disputes": ["Billing Error", "Unauthorized Charge", "Reward Points Issue", "Interest Rate Dispute", "Credit Limit Change"],
    "Account Access Issues": ["Online Banking Lockout", "Password Reset Failure", "2FA Problems", "Mobile App Login", "Account Frozen"],
    "Loan Processing Delays": ["Document Verification", "Underwriting Delay", "Appraisal Delay", "Closing Delay", "Rate Lock Expiration"],
    "Fee Disputes": ["Overdraft Fee", "Monthly Maintenance Fee", "ATM Fee", "Wire Transfer Fee", "Foreign Transaction Fee"],
    "Fraud/Unauthorized Transactions": ["Card Not Present Fraud", "Account Takeover", "Identity Theft", "Skimming", "Phishing"],
    "Mobile App Issues": ["App Crashes", "Transaction Not Showing", "Deposit Failure", "Transfer Failure", "Biometric Login"],
    "Branch Service Complaints": ["Long Wait Times", "Rude Staff", "Incorrect Information", "Transaction Error", "Appointment Issues"],
    "Wire Transfer Problems": ["Delayed Transfer", "Incorrect Amount", "Wrong Beneficiary", "Returned Wire", "SWIFT Code Error"],
    "Mortgage Servicing": ["Payment Misapplied", "Escrow Issue", "Force-placed Insurance", "Payoff Quote Error", "Modification Denial"],
    "Debit Card Issues": ["Card Declined", "Lost/Stolen Card", "Chip Malfunction", "Contactless Failure", "ATM Retention"],
}
EMPLOYEES = [f"EMP-{i:04d}" for i in range(1, 101)]
VENDORS = ["Vendor_A", "Vendor_B", "Vendor_C", "Vendor_D", "Vendor_E"]
RELEASES = ["v3.8", "v3.9", "v4.0", "v4.1", "v4.2", "v4.3"]
STATUSES = ["Open", "In Progress", "Resolved", "Closed", "Reopened"]

CITIES = [
    "New York", "Los Angeles", "Chicago", "Houston", "Phoenix", "Philadelphia",
    "San Antonio", "San Diego", "Dallas", "San Jose", "Austin", "Jacksonville",
]
STATES = ["NY", "CA", "IL", "TX", "AZ", "PA", "FL", "OH", "GA", "NC"]