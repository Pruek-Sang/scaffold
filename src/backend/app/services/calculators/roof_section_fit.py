"""Conservative 3D envelope fit for declared square-cut roof members."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import math
from typing import Any

from app.services.generators.roof_structure_model import RoofMemberAxis

TOLERANCE_MM = 1e-6
SCHEMA = "scaffold.roof_member_section_fit/1"
FITTED_FACE_SCHEMA = "scaffold.roof_member_section_fit/2"


@dataclass(frozen=True)
class _Box:
    center: Any
    axes: Any
    half: Any
    aabb_radius: Any


def _box(member: RoofMemberAxis, start_cut: float, end_cut: float) -> _Box:
    import numpy as np

    start, end = (np.asarray(point, dtype=float) for point in (member.start_mm, member.end_mm))
    span = math.dist(start, end)
    along = (end - start) / span
    up = np.array([0., 0., 1.]) - along * along[2]
    up /= np.linalg.norm(up)
    axes = np.stack((along, up, np.cross(along, up)))
    half = np.array([(span - start_cut - end_cut) / 2, member.depth_mm / 2, member.width_mm / 2])
    center = start + along * (start_cut + half[0])
    return _Box(center, axes, half, half @ np.abs(axes))


def _overlap(a: _Box, b: _Box) -> float | None:
    """Minimum positive projection overlap across the box separating axes."""
    import numpy as np

    delta = b.center - a.center
    if np.any(np.abs(delta) >= a.aabb_radius + b.aabb_radius - TOLERANCE_MM):
        return None
    cross = np.cross(a.axes[:, None, :], b.axes[None, :, :]).reshape(9, 3)
    directions = np.concatenate((a.axes, b.axes, cross))
    lengths = np.linalg.norm(directions, axis=1)
    mask = lengths > 1e-12
    directions = directions[mask] / lengths[mask, None]
    overlaps = (np.abs(directions @ a.axes.T) @ a.half + np.abs(directions @ b.axes.T) @ b.half
                - np.abs(directions @ delta))
    minimum = float(np.min(overlaps))
    return minimum if minimum > TOLERANCE_MM else None


def member_cut_offsets(member: RoofMemberAxis, row: Any) -> tuple[float, float]:
    if not isinstance(row, dict) or set(row) != {"start_mm", "end_mm"}:
        raise ValueError(f"ROOF_SECTION_FIT: {member.id} requires both end cuts")
    length = math.dist(member.start_mm, member.end_mm)
    offsets = []
    for key in ("start_mm", "end_mm"):
        value = row[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < length:
            raise ValueError(f"ROOF_SECTION_FIT: {member.id} has an invalid {key} cut")
        offsets.append(float(value))
    if length - sum(offsets) <= TOLERANCE_MM:
        raise ValueError(f"ROOF_SECTION_FIT: {member.id} has no remaining body")
    return offsets[0], offsets[1]


def section_fit_report(members: tuple[RoofMemberAxis, ...], declaration: Any) -> dict[str, Any]:
    """Replay rectangular envelope fit; joint pieces and bearing fit are separate."""
    if (not isinstance(declaration, dict) or set(declaration) != {"schema", "basis_ref", "cuts"}
            or declaration["schema"] not in (SCHEMA, FITTED_FACE_SCHEMA)):
        raise ValueError("ROOF_SECTION_FIT: expected square-cut envelope source")
    reference = declaration["basis_ref"]
    if not isinstance(reference, str) or not reference.strip() or reference != reference.strip():
        raise ValueError("ROOF_SECTION_FIT: a source reference is required")
    cuts = declaration["cuts"]
    if not isinstance(cuts, dict) or cuts.keys() != {member.id for member in members}:
        raise ValueError("ROOF_SECTION_FIT: cuts must cover the exact member inventory")
    boxes: dict[str, _Box] = {}
    cut_lengths = {}
    for member in sorted(members, key=lambda row: row.id):
        start_cut, end_cut = member_cut_offsets(member, cuts[member.id])
        length = math.dist(member.start_mm, member.end_mm) - start_cut - end_cut
        boxes[member.id] = _box(member, start_cut, end_cut)
        cut_lengths[member.id] = length
    overlaps = []
    for first, second in combinations(boxes, 2):
        penetration = _overlap(boxes[first], boxes[second])
        if penetration is not None:
            overlaps.append({"member_ids": [first, second], "minimum_axis_overlap_mm": penetration})
    return {"schema": "scaffold.roof_member_section_fit_report/1",
            "scope": "rectangular_body_envelopes_only", "basis_ref": reference,
            "cut_body_lengths_mm": cut_lengths, "overlap_pairs": overlaps, "passes": not overlaps}
