"""Prepare an explicit validation-branch snapshot; never blanket-stage a worktree."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
EXTRA = (
    ".gitattributes", ".gitignore", ".dockerignore", "README.md",
    ".planning/STATE.md", ".planning/ROADMAP.md",
    ".planning/phases/28-engineer-ready-cad-cross-artifact",
    "src/docs/outputs/PHASE28I*", "src/docs/outputs/REPOSITORY_SYNC_AND_INGETRAZO_20261004.md",
    "src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md",
    "src/docs/policies/INGECAD*", "src/docs/50_LLM_WIKI", "src/docs/testing",
    "src/docs/reference/BRIEF_MODE_DEFAULTS.md",
    "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md",
    "scratch/prepare_phase28i_validation_snapshot.py",
    "scratch/verify_phase28i_staged_snapshot.py",
    "scratch/test_phase28i_native_font_session.ps1",
    "scratch/NativeCadPublisher.cs", "scratch/test_phase28i_native_wet_media.ps1",
    "scratch/capture_phase28i_hosted_wet_regression.py",
    "scratch/capture_native_crop_axis_fixture.py", "scratch/diagnose_native_center_pattern.py",
    "scratch/probe_current_cad_native.ps1", "scratch/inspect_current_cad_native.py",
    "scratch/inspect_panel_excel_physical_grid.py", "scratch/read_native_panel_registry.py",
    "scratch/import_ingetrazo_2d.ps1", "scratch/select_ingecad_v066_reference.py",
    "scratch/agent_context_rag/build_index.py", "scratch/context_graph",
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "scratch") or output.exists():
        raise ValueError("Require a fresh owned scratch output")
    if git("diff", "--cached", "--name-only").strip():
        raise ValueError("Preserve pre-existing index; refuse to prepare over staged changes")
    freeze = runpy.run_path(str(ROOT / "scratch/freeze_phase28i_test_sources.py"))
    prefixes = [*freeze["PATHS"], *EXTRA]
    eligible = set(git("ls-files", "-co", "--exclude-standard", "-z", "--", *prefixes)
                   .decode().split("\0")) - {""}
    changed = set(git("diff", "--name-only", "-z", "HEAD").decode().split("\0")) - {""}
    changed.update(set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""})
    selected = sorted(eligible & changed)
    if not selected:
        raise ValueError("No scoped source changes")
    excluded = sorted(changed - eligible)
    vendor_root = ROOT / "src/shared/third_party/ingetrazo_2d"
    manifest = json.loads((vendor_root / "UPSTREAM_MANIFEST.json").read_text(encoding="utf-8-sig"))
    vendor = [row for row in manifest["files"] if row["imported"]]
    if len(vendor) != manifest["imported_file_count"] or len(vendor) != 247:
        raise ValueError("Pinned IngeTrazo inventory changed without provenance review")
    for row in vendor:
        data = (vendor_root / "upstream" / row["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"] or len(data) != row["bytes"]:
            raise ValueError(f"Pinned reference byte mismatch: {row['path']}")
    ingecad_root = ROOT / "src/shared/third_party/ingecad_066_reference"
    ingecad = json.loads((ingecad_root / "UPSTREAM_MANIFEST.json").read_text(encoding="utf-8-sig"))
    if len(ingecad["files"]) != ingecad["file_count"] or ingecad["file_count"] != 33:
        raise ValueError("Pinned IngeCAD inventory changed without provenance review")
    for row in ingecad["files"]:
        data = (ingecad_root / "upstream" / row["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"] or len(data) != row["bytes"]:
            raise ValueError(f"Pinned IngeCAD byte mismatch: {row['path']}")
    rows = []
    for name in selected:
        path = ROOT / name
        if not path.resolve().is_relative_to(ROOT) or not path.is_file():
            raise ValueError(f"Missing/deleted/external candidate requires explicit review: {name}")
        if re.search(r"(^|/)(\.env(?:\..*)?|credentials\.json|service-account\.json|secrets\.ya?ml)$", name):
            raise ValueError(f"Sensitive file refused: {name}")
        data = path.read_bytes()
        if path.suffix == ".py" and "/third_party/" not in name:
            compile(data, name, "exec")
        rows.append({"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    output.mkdir(parents=True)
    tree = output / "tree"
    for row in rows:
        target = tree / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / row["path"], target)
    (output / "selected-paths.nul").write_bytes(b"\0".join(row["path"].encode() for row in rows) + b"\0")
    record = {"scope": "FEATURE_BRANCH_VALIDATION_SNAPSHOT_NOT_PRODUCTION_ACCEPTANCE",
              "base_revision": git("rev-parse", "HEAD").decode().strip(),
              "selected": rows, "excluded_untouched": excluded,
              "vendor_files_verified": len(vendor),
              "ingecad_files_verified": len(ingecad["files"]),
              "bytes": sum(row["bytes"] for row in rows)}
    (output / "manifest.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"selected_files": len(rows), "bytes": record["bytes"],
                      "vendor_files_verified": len(vendor), "excluded_files": len(excluded),
                      "categories": dict(Counter("/".join(row["path"].split("/")[:2]) for row in rows))}, indent=2))


if __name__ == "__main__":
    main()
