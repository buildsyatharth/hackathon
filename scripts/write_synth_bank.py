import os

data_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\giq\data'
os.makedirs(data_dir, exist_ok=True)

# This is a large file, let's write it in parts
content = '''"""Synthetic data generator for Bank domain."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
import yaml

from giq.config_loader import Config


# Narrative templates for each category/subcategory
NARRATIVE_TEMPLATES = {
    "Credit Card Disputes": {
        "Billing Error": [
            "I was charged twice for the same transaction on {date}. The amount is ${amount} for {merchant}. This is clearly a billing system error.",
            "My statement shows a charge of ${amount} from {merchant} that I don't recognize. It appears on {date} and again on {date2}. Please investigate this duplicate billing.",
            "There's an erroneous charge of ${amount} on my credit card from {date}. The merchant is {merchant} but I never made this purchase. This looks like a system glitch.",
            "I see a charge for ${amount} from {merchant} dated {date} that appears to be a billing error. The amount doesn't match my receipt.",
        ],
        "Unauthorized Charge": [
            "Someone made an unauthorized charge of ${amount} on my card at {merchant} on {date}. I never gave my card details to this merchant.",
            "I noticed a fraudulent charge of ${amount} from {merchant} on {date}. My card was in my possession the entire time.",
            "There's a charge of ${amount} from {merchant} on {date} that I didn't authorize. Please investigate and reverse this transaction.",
            "Unauthorized transaction of ${amount} at {merchant} on {date}. I want this disputed immediately.",
        ],
        "Reward Points Issue": [
            "My reward points for the ${amount} purchase at {merchant} on {date} were not credited. I should have received {points} points.",
            "The reward points for my {category} spending are not posting correctly. Missing points from {date} transaction.",
            "I didn't receive my bonus points for the ${amount} transaction at {merchant}. This has been happening for several months.",
        ],
        "Interest Rate Dispute": [
            "My interest rate was increased from {old_rate}% to {new_rate}% without proper notice. This seems unfair.",
            "I was charged interest on a balance I paid in full. The ${amount} interest charge on {date} is incorrect.",
            "The promotional rate expired early and I'm now being charged {rate}%. This wasn't disclosed properly.",
        ],
        "Credit Limit Change": [
            "My credit limit was reduced from ${old_limit} to ${new_limit} without any notification. This hurt my credit score.",
            "I requested a credit limit increase and was denied despite good payment history. The automated system seems broken.",
        ],
    },
    "Account Access Issues": {
        "Online Banking Lockout": [
            "I'm locked out of online banking after too many password attempts. The reset link isn't arriving in my email.",
            "Cannot access online banking - keeps saying 'account locked' even after password reset. This has been going on for days.",
            "Online banking locked me out and the temporary password SMS never arrives. I've tried 5 times.",
        ],
        "Password Reset Failure": [
            "Password reset emails are not being sent. I've requested reset 3 times over 2 hours with no email.",
            "The password reset link expires immediately when I click it. Cannot reset my password at all.",
            "Password reset process is broken - security questions not accepted even with correct answers.",
        ],
        "2FA Problems": [
            "Two-factor authentication codes are not arriving via SMS. Tried multiple times over several hours.",
            "Authenticator app codes are rejected even though they're correct. Time sync is fine on my phone.",
            "2FA backup codes don't work. I'm completely locked out of my account.",
        ],
        "Mobile App Login": [
            "Mobile app crashes immediately on login. Reinstalled twice, same issue. iOS version 17.2.",
            "Face ID login stopped working after latest app update. Falls back to password but that also fails.",
            "Cannot log into mobile app - 'session expired' error appears instantly. Works fine on web.",
        ],
        "Account Frozen": [
            "My account was frozen without any notice or explanation. I can't access any funds.",
            "Account frozen due to 'suspicious activity' but it was just my normal spending pattern. No one contacted me.",
        ],
    },
'''

with open(os.path.join(data_dir, 'synth_bank.py'), 'w', encoding='utf-8') as f:
    f.write(content)
print('Part 1 done')