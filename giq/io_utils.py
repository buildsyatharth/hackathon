"""I/O utilities for GrievanceIQ."""

import csv
import json
from pathlib import Path
from typing import List, Dict, Any, Optional


def read_csv(path: str | Path) -> List[Dict[str, Any]]:
    """Read CSV file and return list of dicts.

    Args:
        path: Path to CSV file

    Returns:
        List of dictionaries representing rows
    """
    path = Path(path)
    with open(path, 'r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        return list(reader)


def write_csv(path: str | Path, rows: List[Dict[str, Any]], fieldnames: Optional[List[str]] = None) -> None:
    """Write rows to CSV file, creating parent directories if needed.

    Args:
        path: Path to write CSV file
        rows: List of dictionaries representing rows
        fieldnames: Column names (uses keys from first row if not provided)
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        return

    if fieldnames is None:
        fieldnames = list(rows[0].keys())

    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def read_json(path: str | Path) -> Any:
    """Read JSON file.

    Args:
        path: Path to JSON file

    Returns:
        Parsed JSON data
    """
    path = Path(path)
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def write_json(path: str | Path, data: Any, indent: int = 2) -> None:
    """Write data to JSON file.

    Args:
        path: Path to write JSON file
        data: Data to write
        indent: Indent level (default 2)
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)