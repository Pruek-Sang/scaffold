"""Reject incomplete inputs before installing Chromium or rendering any views."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from full_matrix import PARTS, identity
from viewer_evidence import FAMILIES, HANDS, VERSIONS


def inspect(root: Path, stamp: dict) -> dict:
    expected = {str(index) for index in range(PARTS)}
    actual = {p.name for p in root.iterdir()} if root.is_dir() else set()
    missing = [f"ci-{stamp['attempt']}-fast-{key}" for key in sorted(expected - actual)]
    problems = []
    if missing:
        problems.append("Missing current-attempt artifacts: " + ", ".join(missing))
    if actual - expected:
        problems.append("Unexpected groups: " + ", ".join(sorted(actual - expected)))
    for key in sorted(expected & actual):
        path = root / key / "identity.json"
        if not path.is_file() or json.loads(path.read_bytes()) != {**stamp, "mode": "fast", "index": int(key)}:
            problems.append(f"Missing or stale group identity: {key}")

    cases = [pattern.format(family, hand) for family in FAMILIES for hand in HANDS for pattern in VERSIONS.values()]
    binding = {"source": stamp["sha"], "workflow": stamp["workflow"], "attempt": stamp["attempt"]}
    files = {}
    for path in root.rglob("*.json"):
        files.setdefault(path.name, []).append(path)
    for case in cases:
        receipts = files.get(f"consistency-{case}.json", [])
        views = files.get(f"viewer-{case}.json", [])
        if len(receipts) != 1 or len(views) != 1:
            problems.append(f"{case}: expected one consistency record and one viewer input, found {len(receipts)}/{len(views)}")
            continue
        if receipts[0].parent != views[0].parent or receipts[0].parent.parent != root:
            problems.append(f"{case}: mismatched Fast groups")
            continue
        record = json.loads(receipts[0].read_bytes())
        if any(record.get(k) != v for k, v in binding.items()) or not all(record.get(k) for k in ("project", "spec", "run")):
            problems.append(f"{case}: missing lineage or stale consistency record")
            continue
        view = json.loads(views[0].read_bytes())
        scene, canvas = view["scene"], view["canvas"]
        if (any(view.get(k) != v for k, v in binding.items())
                or scene.get("project_id") != record["project"] or canvas.get("project_id") != record["project"]
                or scene["lineage"].get("design_run_id") != record["run"] or canvas.get("run_id") != record["run"]
                or scene["lineage"].get("spec_id") != record["spec"]):
            problems.append(f"{case}: viewer does not match the tested revision")
    return {**stamp, "cases": cases, "missing": missing, "problems": problems}


def main(root: Path, output: Path) -> int:
    report = inspect(root, identity())
    (output / "input-audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    if report["problems"]:
        print(*report["problems"], sep="\n", file=sys.stderr)
        print("Viewer blocked before rendering. All Fast groups must come from this workflow attempt.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
