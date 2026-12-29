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
             "frontRight", "rearLeft", "rearRight", "top", "overview", "coordination", "roof-off", "cutaway",
             "site", "conduits", "communication"}
    if case.startswith("hip"):
        shots.add("plan-2d-floor-2")
    if not ("swap" in case or "back" in case):
        # The exploded view is one mechanism for every version, so the first design shows it.
        shots |= {"explode-floor", "explode-50", "explode-element", "explode-systems", "explode-xray",
                  "explode-390", "explode-saved"}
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


def drainage_findings(run: str, rain: dict, scene: dict) -> list[str]:
    """Require independent ratings for the same receivers shown by every roof in this run."""
    import math

    expected = {item["id"] for entries in scene.get("element_ranges", {}).values()
                for item in entries if item.get("category") == "rain_pit" and item.get("id")}
    by_plane = rain.get("by_plane")
    if not run or rain.get("run") != run or not isinstance(by_plane, dict) or not by_plane or not expected:
        return ["drainage/missing roof evidence or run mismatch"]
    seen = set()
    problems = []
    for plane, report in sorted(by_plane.items()):
        if not isinstance(report, dict) or not isinstance(report.get("receiver_schedule"), list):
            problems.append(f"{plane}/missing schedule")
            continue
        schedule = report["receiver_schedule"]
        if (not schedule or report.get("passes") is not True
                or report.get("missing") != {} or report.get("shortfalls") != {}):
            problems.append(f"{plane}/{report.get('missing')}/{report.get('shortfalls')}")
        for row in schedule:
            if not isinstance(row, dict):
                problems.append(f"{plane}/invalid receiver")
                continue
            key = f"{plane}:{row.get('receiver_ref')}"
            demand, capacity = row.get("design_flow_lpm"), row.get("capacity_lpm")
            if (key in seen or row.get("status") != "OK" or not str(row.get("capacity_ref") or "").strip()
                    or not all(type(q) in (int, float) and math.isfinite(q) and q > 0 for q in (demand, capacity))
                    or capacity < demand):
                problems.append(f"{key}/rating")
            seen.add(key)
    if expected != seen:
        problems.append(f"receiver mismatch/{sorted(expected ^ seen)}")
    return ["drainage/" + " | ".join(problems)] if problems else []


def closeout(tested: Path, binding: dict[str, list[str]]) -> dict:
    """Keep strict ticket acceptance separate from browser and preliminary draft success."""
    required = {"PLAN", "PIPE-ROUTES", "CIRCUIT-CHAIN", "PRICE-TOTALS", "PRICE-DECISIONS", "BOQ-CONC",
                "BOQ-DW", "BOQ-SAN", "BOQ-ARCH", "BOQ-ELEC", "STR-CALC", "A6", "A7", "C4", "E3",
                "OWNER-SUMMARY", "FLR-PLAN-PDF", "BIM-MODEL", "3D-VIEWER", "PUMP-CALC", "SWITCH-DOOR"}
    issues = {}
    totals = {}
    runs = set()
    for family in FAMILIES:
        for hand in HANDS:
            for version, pattern in VERSIONS.items():
                case = pattern.format(family, hand)
                problems = list(binding.get(case, ["missing image binding"]))
                owner = _only(tested, f"consistency-{case}.json", problems) or {}
                run = owner.get("run")
                if not run or run in runs:
                    problems.append("missing or repeated run")
                runs.add(run)
                ledger = owner.get("outputs", {})
                for code in sorted(required | ledger.keys()):
                    if code == "FLR-PLAN-DXF":
                        continue
                    status = ledger.get(code, {}).get("status", "MISSING")
                    if status != "PASS":
                        problems.append(f"{code}/{status}")
                outputs = {}
                for prefix, field in (("budget", "run"), ("scope", "run"), ("illuminance", "run_id")):
                    data = _only(tested, f"{prefix}-{case}.json", problems) or {}
                    outputs[prefix] = data
                    if not run or data.get(field) != run:
                        problems.append(f"{prefix}/run")
                budget, scope = outputs["budget"], outputs["scope"]
                source = [r["ref"] for r in scope.get("pending", []) + scope.get("scope", [])]
                decisions = [r["ref"] for r in budget.get("scope_resolution", [])]
                if (budget.get("unmatched") != [] or not decisions or len(set(source)) != len(source)
                        or sorted(source) != sorted(decisions) or budget.get("budget_total_thb", 0) <= 0):
                    problems.append("budget/incomplete or duplicate")
                totals[case] = budget.get("budget_total_thb")
                if version == "V3" and totals[case] != totals[f"{family}-{hand}"]:
                    problems.append("budget/V3 differs from V1")
                lighting = outputs["illuminance"]
                for field in ("unlit_zones", "below_target"):
                    if lighting.get(field) != []:
                        problems.append(f"lighting/{field}/{lighting.get(field)}")
                viewer = _only(tested, f"viewer-{case}.json", problems) or {}
                scene = viewer.get("scene", {})
                if (scene.get("lineage", {}).get("design_run_id") != run
                        or scene.get("lineage", {}).get("spec_id") != owner.get("spec")
                        or scene.get("project_id") != owner.get("project")):
                    problems.append("scene/lineage")
                if version != "V1":
                    promotion = viewer.get("promotion") or {}
                    if promotion.get("design_run_id") != run or promotion.get("gate_status") != "GATE_COMPLETE":
                        problems.append("promotion/" + str(promotion.get("gate_status")))
                    for gate in promotion.get("gates", []):
                        if gate.get("status") != "PASS" or gate.get("problems") != []:
                            problems.append(f"{gate['code']}/{gate.get('problems')}")
                rain = _only(tested, f"rain-{case}.json", problems) or {}
                problems.extend(drainage_findings(run, rain, scene))
                issues[case] = {"run": run, "findings": problems}
    return {"status": "HOLD" if any(v["findings"] for v in issues.values()) else "PASS", "versions": issues}


def main(tested: Path, images: Path) -> int:
    results = check(tested, images, {
        "source": os.environ["GITHUB_SHA"], "workflow": os.environ["GITHUB_RUN_ID"],
        "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
    })
    acceptance = closeout(tested, results)
    (images / "ticket-acceptance.json").write_text(json.dumps(acceptance, indent=1, ensure_ascii=False), encoding="utf8")
    print("Ticket acceptance", acceptance["status"])
    (images / "binding.json").write_text(json.dumps(results, indent=1), encoding="utf8")
    for case, problems in results.items():
        print(f"{'FAIL' if problems else 'PASS'} {case}", *problems, sep="\n  " if problems else " ")
    passed = sum(not problems for problems in results.values())
    print(f"{passed}/{len(results)} versions have images bound to their own project, spec and run")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
