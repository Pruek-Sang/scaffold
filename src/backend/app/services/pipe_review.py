"""Report pipe heights and contacts of one calculated house.

A house with designed routes is judged on its measured axes: every pair is tested and no clash
may remain. A house that still has plan routes only is judged on its trial study. A trial contact
is a warning for the engineer. It never changes a quantity or counts as a checked installation.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

Row = dict[str, Any]


def _place(*points: Any) -> tuple[float, ...]:
    return tuple(round(float(value), 3) for point in points for value in point)


def _touch_key(row: Row) -> tuple[Any, ...]:
    """Name a contact by its pipe, leg and places. Element ids change with every calculation."""
    return (row["pipe_id"], row["category"], row["leg"],
            _place(row["axis_xyz_m"], row["body_xyz_m"], row["solid_z_range_m"]))


def _crossing_key(row: Row) -> tuple[Any, ...]:
    ends = sorted(zip(row["pipe_ids"], row["legs"], map(_place, row["witnesses_m"]), strict=True))
    return (ends[0][0], ends[1][0], *ends)


def _missing_evidence(study: Row) -> list[str]:
    """Count again what the study had to test. A deleted row must not read as a clean result."""
    problems = []
    legs = [max(0, len(axis["points"]) - 1) for axis in study["axes"]]
    pairs = (sum(legs) ** 2 - sum(n * n for n in legs)) // 2
    tested = study["pipe_pairs"].get("tested_leg_pairs")
    lost = study["pipe_pairs"].get("missing_leg_pairs")
    if None in (tested, lost) or tested + lost != pairs:
        problems.append(f"The pipe study names {tested} of {pairs} pipe leg pairs")
    review = study["review"]
    if not isinstance(review.get("distances"), list):
        problems.append("The pipe study has no distance evidence")
    solids = sum((review.get("solid_counts") or {}).values())
    known = sum(
        a[2] is not None and b[2] is not None
        for axis in study["axes"] for a, b in zip(axis["points"], axis["points"][1:], strict=False))
    if not solids or review.get("xyz_leg_solid_tests") != known * solids:
        problems.append(f"The pipe study names {review.get('xyz_leg_solid_tests')} of {known * solids} structure tests")
    return problems


def pipe_report(scene: Row) -> Row:
    """Count the height gaps of the measured routes and list every contact of the trial routes."""
    study = scene["pipe_axis_study"]
    return {
        "route_points_without_height": scene["sanitary"]["missing_z"],
        "trial_points": sum(len(axis["points"]) for axis in study["axes"]),
        "trial_points_without_height": sum(
            point[2] is None for axis in study["axes"] for point in axis["points"]),
        "trial_tests_missing": study["pipe_pairs"]["missing_leg_pairs"],
        "risers_without_height": len(study["unresolved_risers"]),
        "evidence_problems": _missing_evidence(study),
        "structure_contacts": [row for row in study["review"].get("distances") or [] if row["nominal_alert"]],
        "pipe_crossings": [
            {**row, "pipe_ids": sorted(row["pipe_ids"])} if row["pipe_ids"] == sorted(row["pipe_ids"])
            else {**row, "pipe_ids": row["pipe_ids"][::-1], "legs": row["legs"][::-1],
                  "witnesses_m": row["witnesses_m"][::-1]}
            for row in study["pipe_pairs"]["nominal_candidates"] if not row["shared_endpoint"]],
    }


def _route_problems(scene: Row) -> list[str]:
    """Judge the measured axes of a house with designed routes."""
    from app.services.bim_lapin.pipe_route_review import review_routes

    review, pipes = scene["pipe_route_review"], scene["sanitary"]["pipes"]
    # A matching total alone cannot prove that no clash or penetration was removed.
    try:
        replay = review_routes(scene, scene.get("pipe_route_panel"))
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        return [f"Incomplete measured route evidence: {exc}"]
    if replay != review:
        return ["The measured route review differs from its run, axes or modelled bodies"]
    problems = []
    if review["source_model_hash"] != scene["sanitary"]["model_hash"]:
        problems.append("The pipe review belongs to other routes")
    if scene["sanitary"]["missing_z"] or scene["sanitary"]["schematic_ids"]:
        problems.append(f"{scene['sanitary']['missing_z']} measured route points have no height")
    pairs = review["pipe_pairs"]
    if not pipes or not pairs["tested"] == pairs["expected"] == len(pipes) * (len(pipes) - 1) // 2:
        problems.append(f"Only {pairs['tested']} of {len(pipes) * (len(pipes) - 1) // 2} pipe pairs were tested")
    counts = [len(pipe["points"]) - 1 for pipe in pipes]
    legs = sum(counts)
    expected = (legs ** 2 - sum(n ** 2 for n in counts)) // 2
    if review["leg_pairs"] != {"expected": expected, "tested": expected}:
        problems.append(f"Incomplete cross-route leg tests, expected {expected}")
    tests = review["leg_solid_tests"]
    if not tests["tested"] or tests["tested"] != tests["expected"] or tests["tested"] % max(1, legs):
        problems.append(f"Only {tests['tested']} of {tests['expected']} structure tests were made")
    for row in review["clashes"]:
        other = row.get("other_pipe_id") or f"{row['category']} {row['element_id']}"
        problems.append(
            f"{row['pipe_id']} leg {row['leg']} clashes with {other} at {_place(row['xyz_m'])}: "
            f"{row['axis_gap_m']:.3f} m, needs {row['required_gap_m']:.3f} m")
    return problems


def pipe_problems(scene: Row, source: Row) -> tuple[list[str], list[str]]:
    """Return what the swap broke and what the source design still leaves open."""
    if scene.get("pipe_route_review"):
        return _route_problems(scene), []
    if scene.get("sanitary_route_design_version"):
        return ["The required measured route review is missing. Trial axes cannot replace it"], []
    if source.get("pipe_route_review"):
        return ["The source run has designed pipe routes and this run has none"], []
    if not scene.get("pipe_axis_study") or not source.get("pipe_axis_study"):
        return ["The run has no pipe study"], []
    report, before = pipe_report(scene), pipe_report(source)
    problems = list(report["evidence_problems"])
    for key, text in (
        ("trial_points_without_height", "trial route points have no height"),
        ("trial_tests_missing", "trial pipe pairs were not tested"),
        ("risers_without_height", "risers have no height"),
    ):
        if report[key]:
            problems.append(f"{report[key]} {text}")
    if not report["trial_points"]:
        problems.append("The pipe study has no route")
    if report["route_points_without_height"] > before["route_points_without_height"]:
        problems.append("More measured route points lost their height than in the source run")
    for key, name in (("structure_contacts", _touch_key), ("pipe_crossings", _crossing_key)):
        new = Counter(map(name, report[key])) - Counter(map(name, before[key]))
        problems += [f"New contact of {row[0]} with {row[1]}" for row in sorted(new.elements(), key=str)]
    gaps = []
    if report["route_points_without_height"]:
        gaps.append(f"{report['route_points_without_height']} measured route points have no height")
    if report["structure_contacts"]:
        gaps.append(f"{len(report['structure_contacts'])} trial contacts of a pipe and the structure need a decision")
    if report["pipe_crossings"]:
        gaps.append(f"{len(report['pipe_crossings'])} trial pipe crossings need a fitting or another level")
    return problems, gaps
