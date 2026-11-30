import json
with open('data/telecom/processed/root_causes.json') as f:
    rc = json.load(f)
for r in rc:
    if r['cluster_id'] in [3, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 27, 30]:
        kd = [(d['dimension'], d['value']) for d in r['key_dimensions']]
        print(f"Cluster {r['cluster_id']}: type={r['root_cause_type']}, score={r['systemic_score']}, kd={kd}")