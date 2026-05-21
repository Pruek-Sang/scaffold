"""Fingerprint writer for review packet reproducibility."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_fingerprint(
    *,
    scenario_id: str,
    scenario_name: str,
    environment: str,
    deployment_url: str | None = None,
    commit_sha: str | None = None,
    branch: str | None = None,
    run_at: str | None = None,
) -> dict[str, Any]:
    """Build a self-hashed fingerprint for one evidence packet."""

    fingerprint: dict[str, Any] = {
        "schema": "scaffold.fingerprint.v1",
        "scenario_id": scenario_id,
        "scenario_name": scenario_name,
        "run_at": run_at or datetime.now(timezone.utc).isoformat(),
        "environment": environment,
        "deployment_url": deployment_url,
        "code_version": {
            "commit_sha": commit_sha or _git_value("rev-parse", "HEAD"),
            "branch": branch or _git_value("branch", "--show-current"),
        },
    }
    fingerprint["fingerprint_sha256"] = _self_hash(fingerprint)
    return fingerprint


def write_fingerprint(packet_dir: Path, fingerprint: dict[str, Any]) -> Path:
    """Write fingerprint.json and return its path."""

    packet_dir.mkdir(parents=True, exist_ok=True)
    path = packet_dir / "fingerprint.json"
    path.write_text(json.dumps(fingerprint, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def verify_fingerprint(fingerprint: dict[str, Any]) -> bool:
    """Verify fingerprint self-hash after loading JSON."""

    expected = fingerprint.get("fingerprint_sha256")
    return isinstance(expected, str) and expected == _self_hash(fingerprint)


def _self_hash(payload: dict[str, Any]) -> str:
    clone = {key: value for key, value in payload.items() if key != "fingerprint_sha256"}
    encoded = json.dumps(clone, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def _git_value(*args: str) -> str:
    try:
        return subprocess.check_output(("git", *args), text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return os.environ.get("GITHUB_SHA", "unknown")
