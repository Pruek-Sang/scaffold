"""Lineage JSON writer for review packet evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REQUIRED_LINEAGE_FIELDS = ("project_id", "spec_id", "design_run_id", "export_id")


def write_lineage(packet_dir: Path, lineage: dict[str, Any]) -> Path:
    """Validate and write lineage.json for an acceptance packet."""

    missing = [field for field in REQUIRED_LINEAGE_FIELDS if not lineage.get(field)]
    if missing:
        raise ValueError(f"lineage missing required fields: {', '.join(missing)}")
    packet_dir.mkdir(parents=True, exist_ok=True)
    path = packet_dir / "lineage.json"
    path.write_text(json.dumps(lineage, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
