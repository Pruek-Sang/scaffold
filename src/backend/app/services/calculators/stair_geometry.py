"""Deterministic preliminary stair source; renderers must not solve these values.

Only a two-flight, parallel U stair is supported. Thickness, reinforcement,
finish quantities and overhead obstructions are not inferred from this surface
model. A solved rise/going is not a construction or headroom approval.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, replace
from typing import Any, SupportsFloat, SupportsIndex

from typing_extensions import Buffer


ENCLOSED_STOREYS_RULE = "SCAFFOLD-ENCLOSED-STOREYS/1"
ENCLOSED_STOREYS_CIRCULATION_RULE = "SCAFFOLD-ENCLOSED-CROSS-HALL/1"
SOLVER_ID = "SCAFFOLD-PARALLEL-U-STAIR/1"
PROFILE_ID = "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STAIR/1"
DEFAULT_GUARD_POST_SETBACK_MM = 25.0
DEFAULT_GUARD_INTRUSION_ALLOWANCE_MM = 2 * DEFAULT_GUARD_POST_SETBACK_MM
AUTHORITY_URL = (
    "https://webportal.bangkok.go.th/public/user_files_editor/95/ITA2566/O4/CI/ci-11.pdf"
)


class StairGeometryInputError(ValueError):
    """A source limitation, not permission to shrink rooms or guess a stair."""

    @property
    def detail(self) -> dict[str, str]:
        code, separator, message = str(self).partition(":")
        if not separator or code not in {"NEEDS_ENGINEER_INPUT", "NEEDS_ENGINEER_RECONFIRMATION"}:
            code, message = "NEEDS_ENGINEER_INPUT", str(self)
        return {"code": code, "message": message.strip(),
                "field_path": "engineering.floor_to_floor_m" if "floor_to_floor_m" in message
                else "program.stair_design"}


def _finite(value: object, name: str, *, positive: bool = False) -> float:
    try:
        if not isinstance(value, (str, Buffer, SupportsFloat, SupportsIndex)):
            raise TypeError("unsupported numeric source")
        number = float(value) if not isinstance(value, bool) else math.nan
    except (ValueError, TypeError, OverflowError) as exc:
        raise StairGeometryInputError(f"NEEDS_ENGINEER_INPUT: stair {name} is invalid") from exc
    if not math.isfinite(number) or (positive and number <= 0):
        raise StairGeometryInputError(f"NEEDS_ENGINEER_INPUT: stair {name} is invalid")
    return number


@dataclass(frozen=True)
class StairDesignProfile:
    """Graphic/design choices, separate from the clause-23 dimensional checks.

    Clear width excludes rails/walls. Rail centreline height is preliminary,
    not a statutory guard specification. Applicability/local rules still need
    engineer review; the BMA compilation is the inspected authority reference.
    """

    clear_width_mm: float = 1000.0
    target_rise_mm: float = 175.0
    net_going_mm: float = 260.0
    landing_depth_mm: float = 1000.0
    forecourt_depth_mm: float = 1000.0
    flight_gap_mm: float = 200.0
    rail_centreline_height_mm: float = 900.0
    framing_edge_allowance_mm: float = 0.0
    guard_intrusion_allowance_mm: float = 0.0
    guard_post_setback_mm: float = 0.0

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            nonnegative = name in {"flight_gap_mm", "framing_edge_allowance_mm",
                                   "guard_intrusion_allowance_mm", "guard_post_setback_mm"}
            number = _finite(value, name, positive=not nonnegative)
            if nonnegative and number < 0:
                raise StairGeometryInputError(f"NEEDS_ENGINEER_INPUT: stair {name} is negative")
            object.__setattr__(self, name, number)
        if (self.clear_width_mm < 800 or self.target_rise_mm > 200
                or self.net_going_mm < 220
                or self.flight_gap_mm < 4 * (self.guard_intrusion_allowance_mm - self.guard_post_setback_mm)
                or self.landing_depth_mm < self.clear_width_mm
                or self.forecourt_depth_mm < self.clear_width_mm):
            raise StairGeometryInputError(
                "NEEDS_ENGINEER_INPUT: stair profile violates residential clause-23 dimensions"
            )
        if self.guard_post_setback_mm and (
            self.guard_post_setback_mm < DEFAULT_GUARD_POST_SETBACK_MM
            or self.guard_post_setback_mm + DEFAULT_GUARD_POST_SETBACK_MM > self.guard_intrusion_allowance_mm
            or 2 * self.guard_post_setback_mm >= self.net_going_mm
        ):
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: guard posts do not fit the clear stair profile")


def solve_u_stair(
    *,
    bottom_level_mm: float,
    top_level_mm: float,
    origin_x_mm: float = 0.0,
    origin_y_mm: float = 0.0,
    rotation_deg: int = 0,
    mirror_x: bool = False,
    profile: StairDesignProfile | None = None,
    default_framing_allowance_mm: float = 0.0,
    default_guard_allowance_mm: float = 0.0,
    default_guard_post_setback_mm: float = 0.0,
    available_width_mm: float | None = None,
    available_length_mm: float | None = None,
) -> dict[str, Any]:
    """Return ordered world-coordinate surfaces and access/void reservations.

    N risers produce N-1 treads per flight: the last rise ends at a landing,
    not at a duplicate tread. Odd counts are balanced without changing the
    last rise or net going. A quarter turn rotates geometry, not its aspect.
    """
    if profile is not None and not isinstance(profile, StairDesignProfile):
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair profile must be a StairDesignProfile")
    profile_source_status = "profile_default" if profile is None else "explicit_design_input"
    if profile is None and (default_framing_allowance_mm or default_guard_allowance_mm
                            or default_guard_post_setback_mm):
        profile = replace(StairDesignProfile(), framing_edge_allowance_mm=default_framing_allowance_mm,
                          guard_intrusion_allowance_mm=default_guard_allowance_mm,
                          guard_post_setback_mm=default_guard_post_setback_mm)
    profile = profile or StairDesignProfile()
    bottom = _finite(bottom_level_mm, "bottom_level_mm")
    top = _finite(top_level_mm, "top_level_mm")
    ox = _finite(origin_x_mm, "origin_x_mm")
    oy = _finite(origin_y_mm, "origin_y_mm")
    rotation = _finite(rotation_deg, "rotation_deg")
    if rotation not in (0, 90, 180, 270):
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair rotation must be 0/90/180/270")
    rotation_deg = int(rotation)
    height = top - bottom
    if not math.isfinite(height) or height <= 0:
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair levels must increase")
    # Bound the supported source before allocating a surface for every step.
    if height > 6000:
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair exceeds supported two-flight 6m rise")
    target_count = height / profile.target_rise_mm
    if not math.isfinite(target_count) or target_count > 128:
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair exceeds supported 128 risers")
    count = max(4, math.floor(target_count + 0.5), math.ceil(height / 200))
    rise = height / count
    first_count = (count + 1) // 2
    second_count = count - first_count
    if first_count * rise > 3000 + 1e-7:
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair flight exceeds 3m rise")
    w, gap, going = profile.clear_width_mm, profile.flight_gap_mm, profile.net_going_mm
    margin = profile.framing_edge_allowance_mm
    guard_allowance = profile.guard_intrusion_allowance_mm
    post_setback = profile.guard_post_setback_mm
    tread_width = w + 2 * guard_allowance
    # Keep the centre well available after widening the treads for seated posts.
    return_x = margin + w + gap - 2 * guard_allowance + 4 * post_setback
    total_width = 2 * w + gap + 2 * margin + 4 * post_setback
    run = (first_count - 1) * going
    forecourt = profile.forecourt_depth_mm
    rear = forecourt + run
    # The last newels sit on the landing, so reserve space beyond their full base.
    landing_depth = profile.landing_depth_mm + 2 * post_setback
    turn_end = rear + landing_depth
    total_length = turn_end + margin
    exit_y = rear - (second_count - 1) * going
    rotated_width, rotated_length = (
        (total_length, total_width) if rotation_deg in (90, 270)
        else (total_width, total_length)
    )
    if not all(math.isfinite(value) for value in (rotated_width, rotated_length, exit_y)):
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair dimension overflow")
    for actual, available, name in (
        (rotated_width, available_width_mm, "available_width_mm"),
        (rotated_length, available_length_mm, "available_length_mm"),
    ):
        if available is not None and actual > _finite(available, name, positive=True) + 1e-7:
            raise StairGeometryInputError(f"NEEDS_ENGINEER_INPUT: stair does not fit {name}")

    def point(x: float, y: float, z: float) -> list[float]:
        if rotation_deg == 90:
            x, y = total_length - y, x
        elif rotation_deg == 180:
            x, y = total_width - x, total_length - y
        elif rotation_deg == 270:
            x, y = y, total_width - x
        if mirror_x:
            x = rotated_width - x
        result = [ox + x, oy + y, z]
        if not all(math.isfinite(value) for value in result):
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair coordinate overflow")
        return result

    def rectangle(x0: float, y0: float, x1: float, y1: float, z: float) -> list[list[float]]:
        return [point(x0, y0, z), point(x1, y0, z), point(x1, y1, z), point(x0, y1, z)]

    flights = []
    for flight_index, (n, start_index, x0, start_y, direction) in enumerate(
        ((first_count, 0, margin, forecourt, 1),
         (second_count, first_count, return_x, rear, -1)), start=1
    ):
        risers, treads, rail, inner_rail = [], [], [], []
        for local_index in range(n):
            index = start_index + local_index + 1
            y = start_y + direction * local_index * going
            low_z = bottom + (index - 1) * rise
            high_z = top if index == count else bottom + index * rise
            riser_vertices = [
                point(x0, y, low_z), point(x0 + tread_width, y, low_z),
                point(x0 + tread_width, y, high_z), point(x0, y, high_z),
            ]
            if direction == -1:
                riser_vertices.reverse()
            risers.append({"id": f"R-{index:03d}", "index": index, "vertices_mm": riser_vertices})
            if local_index < n - 1:
                next_y = y + direction * going
                treads.append({"id": f"T-{index:03d}", "riser_index": index,
                    "vertices_mm": rectangle(x0, min(y, next_y), x0 + tread_width, max(y, next_y), high_z),
                    "nosing_mm": [point(x0, y, high_z), point(x0 + tread_width, y, high_z)]})
            left_post, right_post = x0 + post_setback, x0 + tread_width - post_setback
            post_y = y + direction * post_setback
            rail.append(point(left_post if direction == 1 else right_post, post_y,
                              high_z + profile.rail_centreline_height_mm))
            if guard_allowance:
                inner_rail.append(point(right_post if direction == 1 else left_post, post_y,
                                        high_z + profile.rail_centreline_height_mm))
        flights.append({"id": f"FLIGHT-{flight_index}", "riser_count": n,
            "start_level_mm": bottom + start_index * rise,
            "end_level_mm": top if flight_index == 2 else bottom + first_count * rise,
            "risers": risers, "treads": treads, "outer_rail_centreline_mm": rail,
            **({"inner_rail_centreline_mm": inner_rail} if inner_rail else {})})

    middle_z = bottom + first_count * rise
    landings = [
        {"id": "LANDING-BOTTOM", "role": "floor_access", "level_mm": bottom,
         "vertices_mm": rectangle(0, 0, margin + tread_width, forecourt, bottom)},
        {"id": "LANDING-TURN", "role": "intermediate", "level_mm": middle_z,
         "vertices_mm": rectangle(margin, rear, total_width - margin, turn_end, middle_z)},
        {"id": "LANDING-TOP", "role": "floor_access", "level_mm": top,
         "vertices_mm": rectangle(return_x, exit_y - forecourt, total_width, exit_y, top)},
    ]
    profile_data = asdict(profile)
    if margin == 0:
        profile_data.pop("framing_edge_allowance_mm")
    if guard_allowance == 0:
        profile_data.pop("guard_intrusion_allowance_mm")
    if post_setback == 0:
        profile_data.pop("guard_post_setback_mm")
    payload: dict[str, Any] = {
        "schema": "scaffold.stair_surface_source/1", "solver_id": SOLVER_ID,
        "profile_id": PROFILE_ID, "profile": profile_data,
        "profile_source_status": profile_source_status,
        "source_status": "derived_preliminary", "units": "mm",
        "rotation_deg": rotation_deg, "bottom_level_mm": bottom, "top_level_mm": top,
        "riser_count": count, "rise_mm": rise, "net_going_mm": going,
        "reservation_mm": {"x": ox, "y": oy, "width": rotated_width, "length": rotated_length},
        "flights": flights, "landings": landings,
        "upper_void_vertices_mm": [point(x, y, top) for x, y in (
            (0, 0), (return_x, 0), (return_x, exit_y),
            (total_width, exit_y), (total_width, total_length), (0, total_length))],
        "upper_slab_opening": {
            "boundary_ref": "upper_void_vertices_mm", "floor_level_mm": top,
            "source_rule": SOLVER_ID, "source_status": "derived_preliminary",
            "coordination_status": "needs_engineer_review",
        },
        "travel_path_mm": [point((margin + tread_width) / 2, forecourt / 2, bottom),
            point(margin + tread_width / 2, rear, middle_z),
            point(margin + tread_width / 2, rear + landing_depth / 2, middle_z),
            point(return_x + tread_width / 2, rear + landing_depth / 2, middle_z),
            point(return_x + tread_width / 2, rear, middle_z),
            point(return_x + tread_width / 2, exit_y, top),
            point(return_x + (tread_width + margin) / 2, exit_y - forecourt / 2, top)],
        "travel_path_kind": "schematic_centreline_not_takeoff",
        "authority_basis": {"document": "Ministerial Regulation 55 (2543)", "clause": "23",
            "url": AUTHORITY_URL, "applicability": "residential; local/engineer review required"},
        "headroom": {"status": "needs_data", "minimum_mm": 1900.0,
            "measured_mm": None, "reason": "Actual overhead roof/slab/beam geometry is required"},
        "engineering_gaps": ["STAIR_HEADROOM_SOURCE_GAP", "STAIR_GUARD_ASSEMBLY_SOURCE_GAP",
            "STAIR_STRUCTURE_FINISH_SOURCE_GAP", "STAIR_ACCESS_COORDINATION_GAP",
            "STAIR_SLAB_QUANTITY_COORDINATION_GAP"],
    }
    if mirror_x:
        payload["mirror_x"] = True
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    payload["geometry_sha256"] = hashlib.sha256(encoded).hexdigest()
    return payload
