import json
data = json.load(open('data/telecom/processed/root_causes.json'))
systemic = [r for r in data if r['is_systemic']]
print('Total systemic:', len(systemic))
for r in systemic:
    print('  cluster_id=%s, label=%s, type=%s, score=%.2f, cnf=%.2f%%, complaints=%d' % (r['cluster_id'], r['cluster_label'], r['root_cause_type'], r['systemic_score'], r['closed_not_fixed_rate']*100, len(r['affected_complaints'])))