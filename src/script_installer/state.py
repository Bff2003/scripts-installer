"""Persistence for installed scripts metadata."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class InstalledRecord:
    """Metadata stored for each installed script."""

    name: str
    version: str
    runner: str
    install_dir: str
    shim_path: str
    installed_at: str


def load_state(state_file: Path) -> dict[str, InstalledRecord]:
    """Load installed scripts state from JSON, returning {} if absent."""
    if not state_file.is_file():
        return {}

    raw = json.loads(state_file.read_text(encoding="utf-8"))
    records: dict[str, InstalledRecord] = {}
    for name, item in raw.items():
        records[name] = InstalledRecord(**item)
    return records


def save_state(state_file: Path, records: dict[str, InstalledRecord]) -> None:
    """Persist installed scripts state atomically."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {name: asdict(rec) for name, rec in sorted(records.items())}
    tmp_file = state_file.with_suffix(".tmp")
    tmp_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_file.replace(state_file)
