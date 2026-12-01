"""Freeze/verify actual product source hashes and installed test dependencies."""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import distributions
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PATHS = ["src/backend", "src/ai", "src/shared", "src/frontend", "src/database", "src/deploy",
         ".github", ".gitattributes", "Docker", "pyproject.toml", "docker-compose.yml", "AGENTS.md", "scratch/ci",
         "scratch/build_cad_rendered_drafting_evidence.py",
         "scratch/governance/assert_live_acceptance_evidence.py",
         "scratch/inspect_phase28i_native_rcp_curves.py",
         "scratch/capture_phase28i_native_rcp_gate_fixture.py",
         "scratch/run_native_autocad_gate.ps1", "scratch/run_phase28i_sanitary_baseline.py",
         "scratch/test_phase28i_native_rcp_replay_determinism.py",
         "scratch/repair_phase28i_arial_current_user.ps1",
         "scratch/post_test_oracles", "scratch/test_live_file_open_artifacts.py",
         "scratch/freeze_phase28i_test_sources.py", "scratch/cad_quality_current_state_audit.py",
         "scratch/probe_phase28i_scale_audit_viewports.py"]
PATHS += ["scratch/inspect_canonical_dws_readback.py", "scratch/inspect_canonical_dws_usage.py",
          "scratch/build_canonical_dws_seed.py", "scratch/probe_canonical_dws_styles.ps1",
          "scratch/probe_canonical_dws_usage.ps1"]


def snapshot() -> dict[str, object]:
    tracked = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z", "--", *PATHS], cwd=ROOT)
    paths = sorted(set(tracked.decode("utf-8").split("\0")) - {""})
    records = {}
    for name in paths:
        path = ROOT / name
        if path.is_file():
            records[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            records[name] = "DELETED_OR_NONFILE"
    return {"root": str(ROOT), "head": subprocess.check_output(["git", "rev-parse", "HEAD"],
        cwd=ROOT, text=True).strip(), "python_version": sys.version,
        "files": records, "dependencies": sorted({(item.metadata["Name"], item.version)
            for item in distributions() if item.metadata["Name"]})}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    path = args.manifest.resolve()
    assert path.is_relative_to(ROOT / "scratch")
    current = snapshot()
    if args.verify:
        previous = json.loads(path.read_text(encoding="utf-8"))
        assert previous == json.loads(json.dumps(current)), "Tested source/dependency content drifted"
        print(json.dumps({"verified_unchanged": True, "files": len(current["files"])}))
    else:
        assert not path.exists(), "Never overwrite a baseline manifest"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"manifest": str(path), "files": len(current["files"]),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
