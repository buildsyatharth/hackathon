"""Config loader for GrievanceIQ."""

import yaml
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from pathlib import Path


class ConfigError(Exception):
    """Raised when config validation fails."""
    pass


@dataclass
class Config:
    """Configuration dataclass for GrievanceIQ."""
    domain: str
    display_name: str
    dataset: Dict
    fields: List[Dict]
    roles: Dict[str, str]
    dimensions: List[str]
    status_values: Dict[str, List[str]]
    repeat_window_days: int
    thresholds: Dict
    taxonomy: Dict
    llm: Dict
    embedding: Dict
    raw: Dict = field(default_factory=dict)
    config_path: Optional[Path] = field(default=None)
    extra: Dict = field(default_factory=dict)
    data_dir: Path = field(default_factory=lambda: Path("data"))

    @property
    def field_names(self) -> List[str]:
        """Extract field names from fields list."""
        return [f['name'] for f in self.fields]

    def role(self, name: str) -> str:
        """Get role value by name, raises ConfigError if unknown."""
        if name not in self.roles:
            raise ConfigError(f"Unknown role: {name}")
        return self.roles[name]


def load_config(path: str | Path) -> Config:
    """Load and validate config from YAML file."""
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")

    with open(path, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f)

    # Validate required keys
    required_keys = [
        'domain', 'display_name', 'dataset', 'fields', 'roles',
        'dimensions', 'status_values', 'repeat_window_days', 'thresholds',
        'taxonomy', 'llm', 'embedding'
    ]
    missing = [k for k in required_keys if k not in cfg]
    if missing:
        raise ConfigError(f"Missing required keys: {', '.join(missing)}")

    # Validate roles values are field names
    field_names = [f['name'] for f in cfg['fields']]
    for role_name, role_val in cfg['roles'].items():
        if role_val not in field_names:
            raise ConfigError(
                f"Role '{role_name}' value '{role_val}' is not a field name"
            )

    # Validate dimensions are field names
    for dim in cfg['dimensions']:
        if dim not in field_names:
            raise ConfigError(f"Dimension '{dim}' is not a field name")

    # Validate status_values has open/closed/reopened
    status_vals = cfg['status_values']
    required_status = {'open', 'closed', 'reopened'}
    if not required_status.issubset(set(status_vals.keys())):
        missing_status = required_status - set(status_vals.keys())
        raise ConfigError(f"status_values missing required keys: {', '.join(missing_status)}")

    # Validate taxonomy categories have unique ids including 'other'
    categories = cfg['taxonomy']['categories']
    category_ids = [c['id'] for c in categories]
    if 'other' not in category_ids:
        raise ConfigError("Taxonomy categories must include 'other' id")
    if len(category_ids) != len(set(category_ids)):
        raise ConfigError("Taxonomy category ids must be unique")

    # Validate root_cause_types have unique ids
    root_cause_types = cfg['taxonomy']['root_cause_types']
    root_cause_ids = [t['id'] for t in root_cause_types]
    if len(root_cause_ids) != len(set(root_cause_ids)):
        raise ConfigError("Root cause type ids must be unique")

    # Parse dataset
    dataset = cfg['dataset']
    required_dataset_keys = ['n_rows', 'seed', 'start_date', 'end_date']
    for dk in required_dataset_keys:
        if dk not in dataset:
            raise ConfigError(f"dataset missing required key: {dk}")

    # Create Config object
    config = Config(
        domain=cfg['domain'],
        display_name=cfg['display_name'],
        dataset=dataset,
        fields=cfg['fields'],
        roles=cfg['roles'],
        dimensions=cfg['dimensions'],
        status_values=cfg['status_values'],
        repeat_window_days=cfg['repeat_window_days'],
        thresholds=cfg['thresholds'],
        taxonomy=cfg['taxonomy'],
        llm=cfg['llm'],
        embedding=cfg['embedding'],
    )

    # Store raw and config_path
    config.raw = cfg
    config.config_path = Path(path)

    return config