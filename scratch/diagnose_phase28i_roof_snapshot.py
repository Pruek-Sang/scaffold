"""Observe exact frozen roof replay differences; never modify or accept sources."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

from app.services.calculators.roof_geometry import solve_rectangular_roof, validate_roof_edge_trim


def differences(before, after, path="roof"):
    if isinstance(before, dict) and isinstance(after, dict) and before.keys() == after.keys():
        return [row for key in sorted(before) for row in differences(before[key], after[key], f"{path}.{key}")]
    if isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        return [row for index, (a, b) in enumerate(zip(before, after)) for row in differences(a, b, f"{path}[{index}]")]
    if before == after:
        return []
    row = {"path": path, "frozen": before, "recomputed": after}
    if isinstance(before, (int, float)) and isinstance(after, (int, float)):
        row.update(delta=after-before, ulp=max(math.ulp(float(before)), math.ulp(float(after))))
    return [row]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Do not overwrite an existing diagnostic")
    with zipfile.ZipFile(args.fixture) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        package = archive.read("before-package.zip")
        assert hashlib.sha256(package).hexdigest() == provenance["members_sha256"]["before-package.zip"]
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
    records = []
    for plane in model["composition"]["roof"]["planes"]:
        solved = plane["properties"]["solved_geometry"]
        recomputed = solve_rectangular_roof(roof_type=solved["roof_family"], **solved["inputs"])
        chain = []
        try:
            validate_roof_edge_trim(plane["properties"]["edge_trim"], solved)
        except (KeyError, TypeError, ValueError) as error:
            while error is not None:
                chain.append(f"{type(error).__name__}: {error}")
                error = error.__cause__
        records.append({"plane_id": plane["id"], "differences": differences(solved, recomputed), "errors": chain})
    assert records, "Real frozen roof inventory is empty"
    failed = any(row["differences"] or row["errors"] for row in records)
    report = {"scope": "ACTUAL_FROZEN_ROOF_REPLAY_DIAGNOSTIC_NOT_ENGINEERING_ACCEPTANCE", "records": records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
