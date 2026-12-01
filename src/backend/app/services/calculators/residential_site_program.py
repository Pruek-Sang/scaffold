"""Explicit preliminary profiles, selected only after proven source infeasibility."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Mapping, Sequence
import uuid

from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
from app.services.calculators.layout_engine import MAX_ROW_WIDTH_M, FloorLayout, LayoutReservation, LayoutVariant, RoomLayout, generate_layout
from app.services.calculators.room_program import RoomProgramDefinition
from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints, program_room_id


COMPACT_PROFILE_ID = "residential_compact_v1"
# Product design assumptions, NOT regulatory minimum clear dimensions. Boundaries
# follow the existing wall-centreline convention; human circulation review remains.
COMPACT_DIMENSIONS_M = MappingProxyType({
    "living_room": (3.2, 4.0), "kitchen": (2.7, 3.0),
    "dining_room": (2.7, 3.2), "utility": (1.5, 2.0),
    "bedroom": (3.0, 3.5), "bathroom": (1.8, 2.2), "hallway": (1.2, 4.0),
})
PRELIMINARY_PROFILES = (
    (COMPACT_PROFILE_ID, COMPACT_DIMENSIONS_M),
    ("residential_compact_narrow_v1", MappingProxyType({
        **COMPACT_DIMENSIONS_M, "living_room": (2.8, 4.0), "bedroom": (2.8, 3.5),
    })),
)
HALLWAY_EXTENSION_RULE = "SCAFFOLD-PRELIMINARY-HALLWAY-EXTENSION/1"


@dataclass(frozen=True)
class SiteProgramSelection:
    program: list[list[RoomProgramDefinition]]
    layouts: tuple[FloorLayout, ...]
    profile_id: str
    reason: str
    stair_origin_m: tuple[float, float] | None = None
    stair_rotation_deg: int | None = None
    hallway_design: tuple[dict[str, Any], ...] = ()


def select_site_room_program(program: list[list[RoomProgramDefinition]], *,
        bounds: tuple[float, float], reservations: Mapping[int, Sequence[LayoutReservation]],
        variant: LayoutVariant, allow_compact: bool = True,
        stair_plans: Sequence[Mapping[str, Any]] = (),
        stair_world_origin_m: tuple[float, float] = (0., 0.),
        movable_stairs: bool = False, allow_stair_reversal: bool = False,
        protected_layout: ProtectedLayoutConstraints | None = None,
        source_profile_id: str = "residential_preliminary",
        allow_hallway_extension: bool = False) -> SiteProgramSelection:
    """Prove dimensions/public door paths; keep locks, stairs and finite limits."""
    if source_profile_id not in {"residential_preliminary", *(row[0] for row in PRELIMINARY_PROFILES)}:
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: unknown recorded source profile")
    if protected_layout is not None:
        protected_layout.validate_inventory({program_room_id(number, row["room_code"])
            for number, definitions in enumerate(program, 1) for row in definitions})
    if stair_plans:
        origin_x, origin_y = stair_world_origin_m
        for number in range(1, len(program)+1):
            expected = {(
                round(float(plan["x_m"])-origin_x, 4), round(float(plan["y_m"])-origin_y, 4),
                float(plan["width_m"]), float(plan["length_m"])) for plan in stair_plans
                if plan["bottom_floor_number"] <= number <= plan["top_floor_number"]}
            actual = {(row.x, row.y, row.width, row.length) for row in reservations.get(number, ())}
            if actual != expected:
                raise ValueError("NEEDS_ENGINEER_INPUT: joint stair reservations disagree with source; no obstacle omitted")
    stair_review = ("necessary source landing contacts included; headroom/door/clearance review remains"
        if stair_plans else "stair/clearance review remains")
    def fit(candidate: list[list[RoomProgramDefinition]], *,
            extensible_hallways: frozenset[uuid.UUID] = frozenset()) -> tuple[tuple[FloorLayout, ...], tuple[float, float] | None, int | None]:
        layouts = []
        for number, definitions in enumerate(candidate, 1):
            floor_id = uuid.uuid5(uuid.NAMESPACE_URL, f"residential-site-program/floor/{number}")
            layouts.append(generate_layout([{
                "id": uuid.uuid5(floor_id, row["room_code"]), "name": row["name"],
                "type": row["room_type"], "width_m": row["width_m"], "length_m": row["length_m"],
                "area_m2": row["width_m"]*row["length_m"],
            } for row in definitions], floor_id, f"Floor {number}", number,
                variant=variant, max_row_width_m=bounds[0], hard_bounds_m=None if stair_plans else bounds,
                reservations=() if stair_plans else reservations.get(number, ()),
                require_public_access=not stair_plans,
                protected_layout=protected_layout if not stair_plans else None))
        if stair_plans:
            from app.services.calculators.stair_room_layout import place_stair_connected_floors

            return place_stair_connected_floors(layouts, stair_plans, bounds=bounds, variant=variant,
                world_origin_m=stair_world_origin_m, movable=movable_stairs, allow_reversal=allow_stair_reversal,
                protected_layout=protected_layout, extensible_hallways=extensible_hallways)
        return tuple(layouts), None, None

    original = deepcopy(program)
    try:
        layouts, stair_origin, rotation = fit(original)
        return SiteProgramSelection(original, layouts, source_profile_id,
            f"original profile fits dimensions and public door access graph; {stair_review}", stair_origin, rotation)
    except BoundedLayoutInfeasible as original_error:
        if not allow_compact:
            raise BoundedLayoutInfeasible(
                "NEEDS_ENGINEER_RECONFIRMATION: original profile infeasible; protected source blocks automatic profile changes"
            ) from original_error
    failures = []
    for profile_index, (profile_id, dimensions) in enumerate(PRELIMINARY_PROFILES):
        compact = deepcopy(program)
        changed = False
        for row in (room for floor in compact for room in floor):
            if (row["dimension_source"] != "standard_preliminary" or row["room_type"] not in dimensions
                    or (protected_layout is not None and program_room_id(row["floor_number"], row["room_code"])
                        in protected_layout.fixed_rooms)):
                continue
            row["width_m"], row["length_m"] = dimensions[row["room_type"]]
            row["dimension_rule"] = f"{profile_id}.{row['room_type']}"
            changed = True
        if not changed:
            raise BoundedLayoutInfeasible("NEEDS_CLARIFICATION: explicit room dimensions infeasible; no default dimensions may change")
        # Use the last existing search slot, never append retries/budget. This
        # source design opt-in cannot resize explicit or protected geometry.
        hallways = {program_room_id(row["floor_number"], row["room_code"]): row
            for floor in compact for row in floor
            if (allow_hallway_extension and stair_plans and profile_index == len(PRELIMINARY_PROFILES)-1
                and row["room_type"] == "hallway" and row["dimension_source"] == "standard_preliminary"
                and (protected_layout is None or program_room_id(row["floor_number"], row["room_code"])
                     not in protected_layout.fixed_rooms))}
        try:
            layouts, stair_origin, rotation = fit(compact, extensible_hallways=frozenset(hallways))
        except BoundedLayoutInfeasible as error:
            failures.append(f"{profile_id}: {error}")
            continue
        designs = []
        for room in (room for floor in layouts for room in floor.rooms):
            hallway_definition = hallways.get(room.room_id)
            if hallway_definition is None or room.length == hallway_definition["length_m"]:
                continue
            designs.append({"floor_number": hallway_definition["floor_number"], "room_code": hallway_definition["room_code"],
                "width_m": hallway_definition["width_m"], "initial_length_m": hallway_definition["length_m"], "length_m": room.length})
            hallway_definition["length_m"] = room.length
            hallway_definition["dimension_rule"] = HALLWAY_EXTENSION_RULE
        disclosure = "; ".join(f"preliminary hallway {row['room_code']} floor {row['floor_number']} "
            f"{row['width_m']:g}m x {row['initial_length_m']:g}m -> {row['width_m']:g}m x {row['length_m']:g}m "
            "lengthened for actual public door/landing contact within declared source bounds"
            for row in designs)
        if hallways and variant != "area_rows":
            disclosure += "; wet-bank pattern is a preliminary preference, actual protected source/public contacts take priority"
        return SiteProgramSelection(compact, layouts, profile_id,
            "original profile proven infeasible for dimensions/public door access inside declared wall-inset envelope; "
            f"prior compact attempts: {len(failures)}; compact preliminary assumptions require engineer review; {stair_review}"
            + (f"; {disclosure}" if disclosure else ""),
            stair_origin, rotation, tuple(designs))
    raise BoundedLayoutInfeasible("NEEDS_CLARIFICATION: all finite preliminary profiles infeasible; " + "; ".join(failures))


def select_sketch_room_program(program: list[list[RoomProgramDefinition]], *,
        reservations: Mapping[int, Sequence[LayoutReservation]], variant: LayoutVariant,
        stair_plans: Sequence[Mapping[str, Any]], movable_stairs: bool = False,
        allow_stair_reversal: bool = False,
        protected_layout: ProtectedLayoutConstraints | None = None) -> SiteProgramSelection:
    """Coordinate original source sizes within a sketch extent, never a fake lot."""
    previews = []
    anchor_x = min((float(row["x_m"]) for row in stair_plans), default=0.)
    anchor_y = min((float(row["y_m"]) for row in stair_plans), default=0.)
    for number, definitions in enumerate(program, 1):
        floor_id = uuid.uuid5(uuid.NAMESPACE_URL, f"residential-site-program/floor/{number}")
        previews.append(generate_layout([{
            "id": uuid.uuid5(floor_id, row["room_code"]), "name": row["name"],
            "type": row["room_type"], "width_m": row["width_m"], "length_m": row["length_m"],
            "area_m2": row["width_m"]*row["length_m"],
        } for row in definitions], floor_id, f"Floor {number}", number,
            variant=variant, reservations=tuple(replace(row, x=round(row.x-anchor_x, 4), y=round(row.y-anchor_y, 4))
                for row in reservations.get(number, ()))))
    # Use exact unrounded source extents, not FloorLayout's two-decimal display
    # dimensions. Preliminary packing may grow; no regulatory site is inferred.
    rectangles: list[RoomLayout | LayoutReservation] = []
    for floor in previews:
        rectangles.extend(floor.rooms)
        rectangles.extend(floor.reservations)
    # One source-sized shaft band allows joint contact reflow rather than
    # treating the independent preview silhouette as a legal building limit.
    shaft_width = max((float(row["width_m"]) for row in stair_plans), default=0.)
    shaft_depth = max((float(row["length_m"]) for row in stair_plans), default=0.)
    bounds = (max([MAX_ROW_WIDTH_M, *(row.x+row.width for row in rectangles)])+shaft_width,
              max((row.y+row.length for row in rectangles), default=0.)+shaft_depth)
    bounds = (max(bounds[0], max((float(row["x_m"])+float(row["width_m"]) for row in stair_plans), default=0.)),
              max(bounds[1], max((float(row["y_m"])+float(row["length_m"]) for row in stair_plans), default=0.)))
    selected = select_site_room_program(program, bounds=bounds, reservations=reservations,
        variant=variant, allow_compact=False, stair_plans=stair_plans,
        movable_stairs=movable_stairs, allow_stair_reversal=allow_stair_reversal, protected_layout=protected_layout)
    return replace(selected, reason=(
        f"source-derived preliminary sketch envelope {bounds[0]:g}m x {bounds[1]:g}m; "
        "not site dimensions, setbacks or compliance; original room/stair sizes retained; "
        "necessary source landing contacts included; engineer clearance review remains"))
