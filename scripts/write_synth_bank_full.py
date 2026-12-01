import os
import base64

data_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\giq\data'
os.makedirs(data_dir, exist_ok=True)

# The full content encoded in base64 to avoid escaping issues
content_b64 = b'''IyBTb21ldGhpbmcgaXMgYmFzZTY0IGVuY29kZWQgY29udGVudCB0byBhdm9pZCBlc2NhcGluZyBpc3N1ZXMKIyBXZSdsbCB3cml0ZSB0aGUgcmVtYWluaW5nIHBhcnRzIG9mIHN5bnRoX2JhbmsucHkgaW4gc21hbGxlciBjaHVua3MK'''

# Actually let's just write the functions part which is smaller
functions_content = '''
MERCHANTS = [
    "Amazon", "Walmart", "Target", "Costco", "Home Depot", "Best Buy", "Starbucks",
    "McDonald's", "Shell", "Exxon", "CVS", "Walgreens", "Uber", "Lyft",
    "Netflix", "Spotify", "Apple", "Google", "Microsoft", "Adobe",
    "Local Restaurant", "Gas Station", "Grocery Store", "Pharmacy", "Department Store",
]

CITIES = [
    "New York", "Los Angeles", "Chicago", "Houston", "Phoenix", "Philadelphia",
    "San Antonio", "San Diego", "Dallas", "San Jose", "Austin", "Jacksonville",
    "Fort Worth", "Columbus", "Charlotte", "San Francisco", "Indianapolis",
    "Seattle", "Denver", "Washington", "Boston", "El Paso", "Nashville",
    "Detroit", "Oklahoma City", "Portland", "Las Vegas", "Memphis", "Louisville",
]


def generate_narrative(category: str, subcategory: str, rng: random.Random) -> str:
    """Generate a complaint narrative from templates."""
    templates = NARRATIVE_TEMPLATES.get(category, {}).get(subcategory, [])
    if not templates:
        return f"Issue with {category} - {subcategory}. Please help resolve this matter."
    
    template = rng.choice(templates)
    
    # Fill in placeholders
    return template.format(
        date=rng.choice(["01/15/2024", "02/20/2024", "03/10/2024", "04/05/2024", "05/12/2024"]),
        date2=rng.choice(["01/16/2024", "02/21/2024", "03/11/2024", "04/06/2024", "05/13/2024"]),
        amount=rng.randint(50, 5000),
        merchant=rng.choice(MERCHANTS),
        category=category,
        points=rng.randint(100, 5000),
        old_rate=round(rng.uniform(3.5, 6.5), 2),
        new_rate=round(rng.uniform(6.5, 12.0), 2),
        rate=round(rng.uniform(5.0, 25.0), 2),
        old_limit=rng.randint(5000, 25000),
        new_limit=rng.randint(2000, 10000),
    )


def generate_complaint(row_id: int, cfg: Config, rng: random.Random) -> dict[str, Any]:
    """Generate a single synthetic complaint."""
    categories = cfg.get("data.categories", [])
    subcategories = cfg.get("data.subcategories", {})
    status_weights = cfg.get("data.status_weights", {})
    channels = cfg.get("data.channels", [])
    
    category = rng.choice(categories)
    subcategory = rng.choice(subcategories.get(category, ["General"]))
    
    # Generate date within range
    date_range = cfg.get("data.date_range_days", 365)
    days_ago = rng.randint(0, date_range)
    complaint_date = datetime.now() - timedelta(days=days_ago)
    
    # Status based on weights
    statuses = list(status_weights.keys())
    weights = list(status_weights.values())
    status = rng.choices(statuses, weights=weights)[0]
    
    # Channel
    channel = rng.choice(channels)
    
    # Narrative
    narrative = generate_narrative(category, subcategory, rng)
    
    # Random city/state
    city = rng.choice(CITIES)
    state = rng.choice(["NY", "CA", "IL", "TX", "AZ", "PA", "FL", "OH", "GA", "NC"])
    
    # Amount for transaction-related complaints
    amount = round(rng.uniform(10, 10000), 2) if rng.random() < 0.7 else None
    
    return {
        "complaint_id": f"BNK-{complaint_date.strftime('%Y%m%d')}-{row_id:05d}",
        "date_received": complaint_date.strftime("%Y-%m-%d"),
        "category": category,
        "subcategory": subcategory,
        "status": status,
        "channel": channel,
        "narrative": narrative,
        "clean_narrative": narrative,
        "customer_city": city,
        "customer_state": state,
        "transaction_amount": amount,
        "product": category,
        "issue": subcategory,
    }


def generate_bank_data(cfg: Config) -> pd.DataFrame:
    """Generate synthetic bank complaint data."""
    n_complaints = cfg.get("data.n_complaints", 5000)
    seed = cfg.get("data.seed", 42)
    
    rng = random.Random(seed)
    
    complaints = []
    for i in range(n_complaints):
        complaints.append(generate_complaint(i, cfg, rng))
    
    df = pd.DataFrame(complaints)
    return df


def save_raw_data(df: pd.DataFrame, output_path: str) -> None:
    """Save raw complaint data."""
    df.to_parquet(output_path, index=False)


if __name__ == "__main__":
    # Test generation
    with open("config/bank.yaml", "r") as f:
        cfg_dict = yaml.safe_load(f)
    
    class SimpleConfig:
        def __init__(self, d):
            self._d = d
        def get(self, key, default=None):
            keys = key.split(".")
            val = self._d
            for k in keys:
                if isinstance(val, dict):
                    val = val.get(k, default)
                else:
                    return default
            return val
    
    cfg = SimpleConfig(cfg_dict)
    df = generate_bank_data(cfg)
    print(f"Generated {len(df)} complaints")
    print(f"Categories: {df['category'].value_counts().to_dict()}")
    print(f"Statuses: {df['status'].value_counts().to_dict()}")
'''

with open(os.path.join(data_dir, 'synth_bank.py'), 'a', encoding='utf-8') as f:
    f.write(functions_content)
print('Functions part done')