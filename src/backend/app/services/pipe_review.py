"""Report pipe heights and contacts of one calculated house, apart from the measured quantities.

The measured routes of a pilot house have no heights yet. The trial study gives every route
point an inferred height and tests it. A trial contact is a warning for the engineer. It never
changes a quantity and it never counts as a checked installation.
"""

from __future__ import annotations

from typing import Any


def _contacts(study: dict[str, Any]) -> set[tuple[Any, ...]]:
    """Name each trial contact by values that stay equal when the same pipes are calculated again."""
    touching = {
        (row["pipe_id"], row["category"], row["leg"], round(row["axis_gap_m"], 3))
        for row in study["review"]["distances"] if row["nominal_alert"]
    }
    crossing = {
        (*sorted(row["pipe_ids"]), "pipe", round(row["axis_gap_m"], 3))
        for row in study["pipe_pairs"]["nominal_candidates"] if not row["shared_endpoint"]
    }
    return touching | crossing


def pipe_report(scene: dict[str, Any]) -> dict[str, Any]:
    """Count the height gaps of the measured routes and the contacts of the trial routes."""
    study = scene["pipe_axis_study"]
    contacts = _contacts(study)
    return {
        "route_points_without_height": scene["sanitary"]["missing_z"],
        "trial_points": sum(len(axis["points"]) for axis in study["axes"]),
        "trial_points_without_height": sum(
            point[2] is None for axis in study["axes"] for point in axis["points"]),
        "trial_tests_missing": study["pipe_pairs"]["missing_leg_pairs"],
        "risers_without_height": len(study["unresolved_risers"]),
        "structure_contacts": sorted(row for row in contacts if "pipe" not in row),
        "pipe_crossings": sorted(row for row in contacts if "pipe" in row),
    }


def pipe_problems(scene: dict[str, Any], source: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return what the swap broke and what the source design still leaves open."""
    if not scene.get("pipe_axis_study") or not source.get("pipe_axis_study"):
        return ["The run has no pipe study"], []
    report, before = pipe_report(scene), pipe_report(source)
    problems = []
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
    for key in ("structure_contacts", "pipe_crossings"):
        problems += [f"New contact of {row[0]} with {row[1]}" for row in sorted(set(report[key]) - set(before[key]))]
    gaps = []
    if report["route_points_without_height"]:
        gaps.append(f"{report['route_points_without_height']} measured route points have no height")
    if report["structure_contacts"]:
        gaps.append(f"{len(report['structure_contacts'])} trial contacts of a pipe and the structure need a decision")
    if report["pipe_crossings"]:
        gaps.append(f"{len(report['pipe_crossings'])} trial pipe crossings need a fitting or another level")
    return problems, gaps
