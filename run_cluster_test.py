import sys
sys.path.insert(0, 'c:/Users/DELL/OneDrive/Desktop/projects')
from giq.config_loader import load_config
cfg = load_config('config/telecom.yaml')
from giq.nlp.cluster import run as cluster_run
result = cluster_run(cfg, force=True)
with open('c:/Users/DELL/OneDrive/Desktop/projects/cluster_result.txt', 'w') as f:
    f.write(str(result))
print('DONE')