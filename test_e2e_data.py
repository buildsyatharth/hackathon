"""Create test CSV files for end-to-end testing."""
import pandas as pd
import os

os.makedirs("test_data", exist_ok=True)

# 1. Fresh CSV with different data
fresh_data = pd.DataFrame([
    {"complaint_id": "FRESH-001", "created_at": "2026-11-01T09:00:00", "customer_id": "FCUST-001",
     "circle": "Delhi", "tower_id": "DT-0101", "plan": "Unlimited 5G", "channel": "App",
     "agent_id": "FAGT-01", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "Internet speed is very slow in Delhi since morning. Cannot load any website.",
     "status": "Open", "resolved_at": "", "resolution_note": ""},
    {"complaint_id": "FRESH-002", "created_at": "2026-11-01T10:30:00", "customer_id": "FCUST-002",
     "circle": "Delhi", "tower_id": "DT-0101", "plan": "Unlimited 5G", "channel": "App",
     "agent_id": "FAGT-01", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "Slow internet speed again. Same issue as yesterday. Still not fixed.",
     "status": "Open", "resolved_at": "", "resolution_note": ""},
    {"complaint_id": "FRESH-003", "created_at": "2026-11-01T11:00:00", "customer_id": "FCUST-003",
     "circle": "Delhi", "tower_id": "DT-0102", "plan": "Prepaid 299", "channel": "Call Center",
     "agent_id": "FAGT-02", "vendor": "Vendor_Y", "billing_release": "R5.0",
     "complaint_text": "Call drops every time I try to make a call from DT-0102 area.",
     "status": "Open", "resolved_at": "", "resolution_note": ""},
    {"complaint_id": "FRESH-004", "created_at": "2026-11-02T08:00:00", "customer_id": "FCUST-004",
     "circle": "Mumbai", "tower_id": "MT-0205", "plan": "Postpaid 799", "channel": "Website",
     "agent_id": "FAGT-03", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "Wrong charge on my bill. I was charged double for the same plan.",
     "status": "Open", "resolved_at": "", "resolution_note": ""},
    {"complaint_id": "FRESH-005", "created_at": "2026-11-02T09:00:00", "customer_id": "FCUST-005",
     "circle": "Mumbai", "tower_id": "MT-0205", "plan": "Postpaid 799", "channel": "Website",
     "agent_id": "FAGT-03", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "Duplicate charge appeared again. This is the third time this month.",
     "status": "Open", "resolved_at": "", "resolution_note": ""},
])
fresh_data.to_csv("test_data/fresh_complaints.csv", index=False)
print(f"Created fresh_complaints.csv: {len(fresh_data)} rows")

# 2. Bad CSV missing required columns
bad_data = pd.DataFrame([
    {"complaint_id": "BAD-001", "created_at": "2026-11-01T09:00:00", "customer_id": "BCUST-001",
     "circle": "Delhi", "tower_id": "DT-0101"},
    {"complaint_id": "BAD-002", "created_at": "2026-11-01T10:00:00", "customer_id": "BCUST-002",
     "complaint_text": "Some text", "circle": "Delhi"},
])
bad_data.to_csv("test_data/bad_missing_columns.csv", index=False)
print(f"Created bad_missing_columns.csv: {len(bad_data)} rows, missing complaint_text")

# 3. Empty CSV (just headers)
empty_data = pd.DataFrame(columns=[
    "complaint_id", "created_at", "customer_id", "circle", "tower_id", "plan", "channel",
    "agent_id", "vendor", "billing_release", "complaint_text", "status", "resolved_at", "resolution_note",
])
empty_data.to_csv("test_data/empty_file.csv", index=False)
print(f"Created empty_file.csv: {len(empty_data)} rows")

# 4. CSV with all empty text
empty_text_data = pd.DataFrame([
    {"complaint_id": "ET-001", "created_at": "2026-11-01T09:00:00", "customer_id": "ETCUST-001",
     "circle": "Delhi", "tower_id": "DT-0101", "plan": "Unlimited 5G", "channel": "App",
     "agent_id": "FAGT-01", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "", "status": "Open", "resolved_at": "", "resolution_note": ""},
    {"complaint_id": "ET-002", "created_at": "2026-11-01T10:00:00", "customer_id": "ETCUST-002",
     "circle": "Delhi", "tower_id": "DT-0101", "plan": "Prepaid 299", "channel": "App",
     "agent_id": "FAGT-01", "vendor": "Vendor_X", "billing_release": "R5.0",
     "complaint_text": "   ", "status": "Open", "resolved_at": "", "resolution_note": ""},
])
empty_text_data.to_csv("test_data/empty_text_only.csv", index=False)
print(f"Created empty_text_only.csv: {len(empty_text_data)} rows, all empty text")

print("\nAll test data files created in test_data/")