"""Prove that every viewer image belongs to the exact house version it names."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys

HANDS = ("left", "right")
FAMILIES = ("muji", "hip")
# V1 is the first design, V2 the swap and V3 the swap back. One project owns all three.
VERSIONS = {"V1": "{0}-{1}", "V2": "{0}swap-{1}", "V3": "{0}back-{1}"}


def required_shots(case: str) -> set[str]:
    """Twelve viewpoints, the measured model without its catalogue look, the layer variants and every storey's own plan."""
    shots = {"plan-2d", "cover", "neutral", "front", "left", "rear", "right", "low", "frontLeft",
             "frontRight", "rearLeft", "rearRight", "top", "overview", "coordination", "roof-off", "cutaway"}
    if case.startswith("hip"):
        shots.add("plan-2d-floor-2")
    return shots


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf8"))


def _only(root: Path, name: str, problems: list[str]) -> dict | None:
    found = sorted(root.rglob(name))
    if len(found) != 1:
        problems.append(f"expected one {name}, found {len(found)}")
        return None
    return _load(found[0])


def check_version(case: str, tested: Path, images: Path, stamp: dict) -> tuple[dict | None, list[str]]:
    """Compare the images with the run that the document checks read for the same version."""
    problems: list[str] = []
    owner = _only(tested, f"consistency-{case}.json", problems)
    shown = _only(images, f"{case}.json", problems)
    if owner is None or shown is None:
        return None, problems
    for key in ("project", "spec", "run"):
        if not owner.get(key) or shown.get(key) != owner[key]:
            problems.append(f"{key} of the images is {shown.get(key)}, but the checked version is {owner.get(key)}")
    for key, value in stamp.items():
        if owner.get(key) != value or shown.get(key) != value:
            problems.append(f"{key} does not belong to this workflow")
    shots = shown.get("shots") or {}
    named = {f"{case}-{name}.png": digest for name, digest in shots.items()}
    missing = required_shots(case) - shots.keys()
    if missing:
        problems.append(f"missing required views {sorted(missing)}")
    if len(set(shots.values())) != len(shots):
        problems.append("a view duplicates another image in the same run")
    present = {path.name for path in images.glob(f"{case}-*.png")}
    for name in sorted(present ^ named.keys()):
        problems.append(f"{name} is {'missing' if name in named else 'not recorded'}")
    for name in sorted(present & named.keys()):
        if sha256((images / name).read_bytes()).hexdigest() != named[name]:
            problems.append(f"{name} is not the image taken for this version")
    return owner, problems


def check(tested: Path, images: Path, stamp: dict) -> dict[str, list[str]]:
    results: dict[str, list[str]] = {}
    for family in FAMILIES:
        for hand in HANDS:
            owners = {}
            for version, pattern in VERSIONS.items():
                case = pattern.format(family, hand)
                owners[version], results[case] = check_version(case, tested, images, stamp)
            known = {version: owner for version, owner in owners.items() if owner}
            for key, count in (("project", 1), ("spec", len(known)), ("run", len(known))):
                if len({owner.get(key) for owner in known.values()}) != count:
                    for version in known:
                        results[VERSIONS[version].format(family, hand)].append(
                            f"the {key} of the three versions does not form one history")
    return results


def main(tested: Path, images: Path) -> int:
    results = check(tested, images, {
        "source": os.environ["GITHUB_SHA"], "workflow": os.environ["GITHUB_RUN_ID"],
        "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
    })
    (images / "binding.json").write_text(json.dumps(results, indent=1), encoding="utf8")
    for case, problems in results.items():
        print(f"{'FAIL' if problems else 'PASS'} {case}", *problems, sep="\n  " if problems else " ")
    passed = sum(not problems for problems in results.values())
    print(f"{passed}/{len(results)} versions have images bound to their own project, spec and run")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
