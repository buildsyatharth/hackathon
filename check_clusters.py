import sys
sys.path.insert(0, 'c:\\Users\\DELL\\OneDrive\\Desktop\\projects')

from giq.config_loader import load_config
from giq.paths import get_paths
import json

cfg = load_config('config/telecom.yaml')
paths = get_paths(cfg)

actions = json.load(open(paths.actions))
print(len(actions), 'actions')
for a in actions:
    print(f'  {a["action_id"]}: cluster={a["cluster_id"]}, priority={a["priority"]}')