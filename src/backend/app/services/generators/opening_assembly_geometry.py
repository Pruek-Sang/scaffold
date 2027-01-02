"""Pure joinery contours from frozen assembly intent; no profile selection.

Recess tone and diagonal glazing marks are graphic notation, not physical
reveal depth, solar shading, glass transmission or manufactured dimensions.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

from app.services.calculators.opening_layout import (
    validate_opening_assembly, validate_opening_section_assembly,
)
from app.services.generators.architectural_plan_geometry import (
    opening_endpoints, section_prism_span,
)


RECIPE_VERSION = "scaffold.opening_facade_notation/1"
GLAZING_GRAY = 0.85
RECESS_GRAY = 0.75
SECTION_RECIPE_VERSION = "scaffold.opening_section_prisms/1"
SECTION_ASSEMBLY_GAP = "ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP"
Bounds = tuple[float, float, float, float]
Segment = tuple[tuple[float, float], tuple[float, float]]


@dataclass(frozen=True)
class OpeningFacadeDetail:
    profile: Mapping[str, Any]
    contours: tuple[tuple[str, Bounds], ...]
    glazing: tuple[Segment, ...]
    tone_bands: tuple[Bounds, ...]


@dataclass(frozen=True)
class OpeningSectionDetail:
    face_profile: Mapping[str, Any]
    depth_profile: Mapping[str, Any]
    contours: tuple[tuple[str, Bounds], ...]


def opening_section_detail(
    opening: Mapping[str, Any], wall: dict[str, Any], level_z_mm: float,
    start: tuple[float, float], end: tuple[float, float],
) -> OpeningSectionDetail | None:
    """Intersect sourced frame/sash/infill prisms, not nominal facade rectangles."""
    properties = opening.get("properties") or {}
    if not isinstance(properties, Mapping):
        raise ValueError("Opening properties must be a mapping")
    depth_payload = properties.get("section_assembly_profile")
    width, height = float(opening["width_mm"]), float(opening["height_mm"])
    face_detail = opening_facade_detail(opening, (0, 0, width, height))
    depth = (validate_opening_section_assembly(depth_payload, str(opening.get("opening_type")))
             if depth_payload is not None else None)
    if face_detail is None or depth is None:
        return None
    face = face_detail.profile
    center = depth["center_offset_mm"]
    if abs(center)+depth["frame_depth_mm"]/2 > float(wall["thickness_mm"])/2+1e-6:
        raise ValueError("Opening section assembly exceeds source host thickness")
    first, second = opening_endpoints(wall, dict(opening))
    ux, uy = (second[0]-first[0])/width, (second[1]-first[1])/width
    first = (first[0]-uy*center, first[1]+ux*center)
    base_z = level_z_mm+float(opening["sill_height_mm"])
    frame, sash, mullion = (face[key] for key in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"))
    inner = (frame, frame, width-frame, height-frame)
    pieces: list[tuple[str, Bounds]] = []

    def ring(component: str, outer: Bounds, inset: float) -> None:
        left, bottom, right, top = outer
        pieces.extend((component, box) for box in (
            (left, bottom, right, bottom+inset), (left, top-inset, right, top),
            (left, bottom+inset, left+inset, top-inset), (right-inset, bottom+inset, right, top-inset)))

    ring("frame", (0, 0, width, height), frame)
    count = face["panel_count"]
    panel_width = (inner[2]-inner[0]-(count-1)*mullion)/count
    for index in range(count):
        x = inner[0]+index*(panel_width+mullion)
        panel = (x, inner[1], x+panel_width, inner[3])
        ring("sash", panel, sash)
        pieces.append(("infill", (x+sash, inner[1]+sash, x+panel_width-sash, inner[3]-sash)))
        if index < count-1:
            pieces.append(("frame", (x+panel_width, inner[1], x+panel_width+mullion, inner[3])))
    contours = []
    for component, (left, bottom, right, top) in pieces:
        a = (first[0]+ux*left, first[1]+uy*left)
        b = (first[0]+ux*right, first[1]+uy*right)
        span = section_prism_span(start, end, a, b, depth[f"{component}_depth_mm"])
        if span:
            contours.append((component, (span[0], base_z+bottom, span[1], base_z+top)))
    return OpeningSectionDetail(face, depth, tuple(contours))


def opening_facade_detail(opening: Mapping[str, Any], bounds: Bounds) -> OpeningFacadeDetail | None:
    properties = opening.get("properties") or {}
    if not isinstance(properties, Mapping):
        raise ValueError("Opening properties must be a mapping")
    payload = properties.get("assembly_profile")
    if payload is None:
        return None
    profile = validate_opening_assembly(payload, str(opening.get("opening_type")))
    left, bottom, right, top = bounds
    if not all(math.isfinite(value) for value in bounds) or right <= left or top <= bottom:
        raise ValueError("Invalid facade aperture bounds")
    frame, sash, mullion = (profile[key] for key in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"))
    count = profile["panel_count"]
    inner = (left + frame, bottom + frame, right - frame, top - frame)
    panel_width = (inner[2] - inner[0] - (count - 1) * mullion) / count
    if panel_width <= 2 * sash or inner[3] - inner[1] <= 2 * sash:
        raise ValueError("Opening assembly cannot fit the frozen aperture")
    contours = [("ELEVATION_FRAME_INNER", inner)]
    glazing: list[Segment] = []
    for index in range(count):
        x = inner[0] + index * (panel_width + mullion)
        panel = (x, inner[1], x + panel_width, inner[3])
        # Shared top/bottom frame edges already belong to FRAME_INNER. Draw the
        # actual separated leaf/pane inside its sash, not duplicate coincident lines.
        pane = (panel[0] + sash, panel[1] + sash, panel[2] - sash, panel[3] - sash)
        contours.append(("ELEVATION_PANE" if profile["glazed"] else "ELEVATION_LEAF", pane))
        if profile["glazed"]:
            width, height = pane[2] - pane[0], pane[3] - pane[1]
            # Two bounded 45-degree notation strokes per pane; no hatch over text.
            length = min(width, height) * .4
            for fraction in (.3, .6):
                ax, ay = pane[0] + width * fraction, pane[1] + height * .3
                length_here = min(length, pane[2] - ax, pane[3] - ay)
                glazing.append(((ax, ay), (ax + length_here, ay + length_here)))
    if opening.get("opening_subtype") == "fixed_circular_infill":
        # The frame and glazing perimeter are circles. The only rectangle is the rough opening.
        return OpeningFacadeDetail(profile, (), tuple(glazing), ())
    band = frame / 2
    tone = ((left, bottom, left + band, top), (left + band, top - band, right, top))
    return OpeningFacadeDetail(profile, tuple(contours), tuple(glazing), tone)
