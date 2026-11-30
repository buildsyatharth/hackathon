import yaml

# Read existing config
with open('c:/Users/DELL/OneDrive/Desktop/projects/config/telecom.yaml', 'r') as f:
    config = yaml.safe_load(f)

# Add the Part 3/4 additions
config['taxonomy']['categories'] = [
    {'id': 'network_fault', 'keywords': ["call drop", "no signal", "slow data", "network down", "tower", "coverage", "signal strength", "internet not working", "data speed", "connectivity"]},
    {'id': 'billing_error', 'keywords': ["wrong charge", "duplicate charge", "unexplained charge", "bill error", "overcharge", "billing issue", "refund", "gst", "amount", "charged"]},
    {'id': 'sim_kyc_activation', 'keywords': ["sim activation", "kyc", "sim delivery", "verification", "activate sim", "sim not working", "delivery", "vendor", "documents"]},
    {'id': 'plan_missell', 'keywords': ["mis-sell", "mislead", "promised", "not as promised", "agent", "plan benefit", "unlimited", "features differ", "sale", "mis-sold"]},
    {'id': 'recharge_payment_failure', 'keywords': ["recharge failed", "payment failed", "payment deducted", "not credited", "transaction", "upi", "gateway", "auto-recharge", "amount deducted"]},
    {'id': 'mnp_porting', 'keywords': ["mnp", "porting", "number portability", "port request", "porting code", "operator", "switch", "delayed"]},
    {'id': 'agent_behavior', 'keywords': ["rude", "unhelpful", "misleading", "hung up", "unprofessional", "not trained", "refused", "escalate", "supervisor", "manager", "behavior", "attitude"]},
    {'id': 'other', 'keywords': ["general", "service quality", "app", "email", "customer service", "complaint"]},
]

config['severity_cues'] = {
    'high': ["urgent", "emergency", "critical", "legal", "consumer court", "lawyer", "sue", "harassment", "fraud", "scam", "lost money", "financial loss"],
    'medium': ["repeated", "again", "still not fixed", "multiple times", "follow up", "escalate", "supervisor", "manager", "days", "weeks"],
    'low': ["query", "question", "information", "clarification", "update", "status"],
}

config['sentiment_lexicon'] = {
    'positive': ["resolved", "fixed", "satisfied", "happy", "thank", "good", "excellent", "great", "working", "activated", "credited", "helpful"],
    'negative': ["angry", "frustrated", "disappointed", "worst", "terrible", "pathetic", "useless", "waste", "horrible", "never", "failed", "broken", "wrong", "unfair", "cheated"],
}

config['hinglish_markers'] = ["hai", "nahi", "ka", "ke", "ki", "mein", "se", "ko", "ho", "raha", "rahi", "kya", "aur", "par", "baad", "pehle", "aaya", "gaya", "kar", "tha", "thi", "wala", "phir", "zyada", "bahut", "abhi", "liye", "nahin", "nhi", "bhi", "toh", "thik", "sahi", "galat"]

config['repeat_phrases'] = ["again", "once more", "repeated", "still", "not resolved", "same issue", "same problem", "follow up", "reopened", "recurring", "back again"]

with open('c:/Users/DELL/OneDrive/Desktop/projects/config/telecom.yaml', 'w') as f:
    yaml.dump(config, f, sort_keys=False, allow_unicode=True)
print('Config updated with Part 3/4 additions')