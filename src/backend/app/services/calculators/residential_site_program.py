"""Explicit preliminary profiles, selected only after proven source infeasibility."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import math
from types import MappingProxyType
from typing import Any, Mapping, Sequence
import uuid

from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
from app.services.calculators.cpsat_two_storey_solver import solve_enclosed_two_storey_cpsat
from app.services.calculators.layout_engine import MAX_ROW_WIDTH_M, FloorLayout, LayoutReservation, LayoutVariant, RoomLayout, generate_layout
from app.services.calculators.opening_layout import (
    derive_preliminary_openings, evaluate_derived_circulation,
    evaluate_public_circulation_connections,
)
from app.services.calculators.room_program import RoomProgramDefinition
from app.services.calculators.stair_geometry import ENCLOSED_STOREYS_RULE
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
ENCLOSED_STOREYS_CIRCULATION_ROOMS = (
    ("LND-02", "Landing", "foyer"),
    ("HALL-02-CROSS", "Cross Hall", "hallway"),
)


@dataclass(frozen=True)
class SiteProgramSelection:
    program: list[list[RoomProgramDefinition]]
    layouts: tuple[FloorLayout, ...]
    profile_id: str
    reason: str
    stair_origin_m: tuple[float, float] | None = None
    stair_rotation_deg: int | None = None
    hallway_design: tuple[dict[str, Any], ...] = ()
    enclosed_storeys: bool = False


def _program_for_house_area(
    source: list[list[RoomProgramDefinition]], target_area_m2: float,
) -> list[list[RoomProgramDefinition]]:
    program = deepcopy(source)
    rooms = [room for floor in program for room in floor if room["room_type"] != "parking"]
    adjustable = [room for room in rooms if room["dimension_source"] == "standard_preliminary"
                  and room["room_type"] in COMPACT_DIMENSIONS_M]
    if not adjustable:
        return program
    fixed_area = sum(room["width_m"] * room["length_m"] for room in rooms if room not in adjustable)

    def dimensions(room: RoomProgramDefinition, scale: float) -> tuple[float, float]:
        width, depth = room["width_m"], room["length_m"]
        lower_width, lower_depth = COMPACT_DIMENSIONS_M[room["room_type"]]
        return (max(min(width, lower_width), width * scale),
                max(min(depth, lower_depth), depth * scale))

    current_area = sum(room["width_m"] * room["length_m"] for room in adjustable)
    lower, upper = 0.0, max(1.0, math.sqrt(max(0.0, target_area_m2 - fixed_area) / current_area))
    for _ in range(32):
        scale = (lower + upper) / 2
        area = fixed_area + sum(math.prod(dimensions(room, scale)) for room in adjustable)
        if area < target_area_m2:
            lower = scale
        else:
            upper = scale

    for room in adjustable:
        width, depth = dimensions(room, upper)
        room["width_m"] = round(width, 2)
        room["length_m"] = round(depth, 2)
        room["dimension_rule"] = "SCAFFOLD-PRELIMINARY-BRIEF-AREA-TARGET/1"
    return program


def select_site_room_program(program: list[list[RoomProgramDefinition]], *,
        bounds: tuple[float, float], reservations: Mapping[int, Sequence[LayoutReservation]],
        variant: LayoutVariant, allow_compact: bool = True,
        stair_plans: Sequence[Mapping[str, Any]] = (),
        stair_world_origin_m: tuple[float, float] = (0., 0.),
        movable_stairs: bool = False, allow_stair_reversal: bool = False,
        protected_layout: ProtectedLayoutConstraints | None = None,
        source_profile_id: str = "residential_preliminary",
        allow_hallway_extension: bool = False,
        parking_side: str | None = None,
        parking_integration: str | None = None,
        narrow_lot_priority: str = "extend_depth",
        target_house_area_m2: float | None = None,
        explicit_wet_core: bool = False,
        fit_parking_area_target: bool = False,
        prefer_enclosed_two_storey: bool = False,
        stair_side: str | None = None,
) -> SiteProgramSelection:
    """Prove dimensions/public door paths; keep locks, stairs and finite limits."""
    if source_profile_id not in {"residential_preliminary", *(row[0] for row in PRELIMINARY_PROFILES)}:
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: unknown recorded source profile")
    if stair_side is not None and (stair_side not in ("left", "right") or not stair_plans):
        raise ValueError("NEEDS_CLARIFICATION: a stair-side choice requires stairs and a left or right side")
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
    if (target_house_area_m2 is not None and protected_layout is None
            and source_profile_id == "residential_preliminary" and not stair_plans
            and len(program) == 1 and all(
                row["dimension_source"] == "standard_preliminary"
                or row["room_type"] == "parking"
                for row in program[0]
            )):
        single = _compose_enclosed_single_storey(
            program, bounds=bounds, target_area=target_house_area_m2,
            variant=variant, parking_side=parking_side,
        )
        if single is not None:
            return single
    if ((target_house_area_m2 is not None or prefer_enclosed_two_storey)
            and movable_stairs and allow_stair_reversal and protected_layout is None
            and source_profile_id == "residential_preliminary" and len(stair_plans) == 1
            and len(program) == 2 and all(
                row["dimension_source"] == "standard_preliminary"
                or row["room_type"] == "parking"
                for definitions in program for row in definitions
            )):
        enclosed = compose_enclosed_storeys(
            program, stair_plans[0], bounds=bounds, target_area=target_house_area_m2, variant=variant,
            explicit_wet_core=explicit_wet_core, parking_side=parking_side,
            parking_integration=parking_integration, narrow_lot_priority=narrow_lot_priority,
            stair_side=stair_side,
        )
        if enclosed is not None:
            return enclosed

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
                protected_layout=protected_layout if not stair_plans else None,
                parking_side=parking_side if not stair_plans else None))
        if stair_plans:
            from app.services.calculators.stair_room_layout import place_stair_connected_floors

            return place_stair_connected_floors(layouts, stair_plans, bounds=bounds, variant=variant,
                world_origin_m=stair_world_origin_m, movable=movable_stairs, allow_reversal=allow_stair_reversal,
                protected_layout=protected_layout, extensible_hallways=extensible_hallways,
                parking_side=parking_side, stair_side=stair_side)
        return tuple(layouts), None, None

    original = deepcopy(program)
    if fit_parking_area_target and target_house_area_m2 and protected_layout is None:
        sized = _program_for_house_area(original, target_house_area_m2)
        if sized != original:
            try:
                layouts, stair_origin, rotation = fit(sized)
            except BoundedLayoutInfeasible:
                # The Run reports the difference when the target-sized program cannot fit.
                pass
            else:
                return SiteProgramSelection(
                    sized, layouts, source_profile_id,
                    f"preliminary room dimensions adjusted towards {target_house_area_m2:g} m2 house area; {stair_review}",
                    stair_origin, rotation,
                )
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
        protected_layout: ProtectedLayoutConstraints | None = None,
        parking_side: str | None = None,
        target_house_area_m2: float | None = None,
        explicit_wet_core: bool = False,
        stair_side: str | None = None,
) -> SiteProgramSelection:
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
        movable_stairs=movable_stairs, allow_stair_reversal=allow_stair_reversal, protected_layout=protected_layout,
        parking_side=parking_side, target_house_area_m2=target_house_area_m2,
        explicit_wet_core=explicit_wet_core, stair_side=stair_side)
    if selected.enclosed_storeys:
        return selected
    return replace(selected, reason=(
        f"source-derived preliminary sketch envelope {bounds[0]:g}m x {bounds[1]:g}m; "
        "not site dimensions, setbacks or compliance; original room/stair sizes retained; "
        "necessary source landing contacts included; engineer clearance review remains"))


def _compose_enclosed_single_storey(
    source: list[list[RoomProgramDefinition]], *,
    bounds: tuple[float, float], target_area: float, variant: LayoutVariant,
    parking_side: str | None = None,
) -> SiteProgramSelection | None:
    """Compose a clean gap-free rectangular 1-storey house with optional flush carport."""
    defs = source[0]
    parking_defs = [r for r in defs if r["room_type"] == "parking"]
    house_defs = [r for r in defs if r["room_type"] != "parking"]
    if len(parking_defs) > 1 or any(r["room_type"] not in COMPACT_DIMENSIONS_M for r in house_defs):
        return None
    by_type: dict[str, list[RoomProgramDefinition]] = {}
    for row in house_defs:
        by_type.setdefault(row["room_type"], []).append(row)
    # Standard Thai single-storey template: 1 living, 1 dining, 1 kitchen, 1 utility, 1 bath, 1-3 bedrooms
    if (len(by_type.get("living_room", [])) != 1
            or len(by_type.get("dining_room", [])) != 1
            or len(by_type.get("kitchen", [])) != 1
            or len(by_type.get("utility", [])) != 1
            or len(by_type.get("bathroom", [])) != 1
            or not 1 <= len(by_type.get("bedroom", [])) <= 3):
        return None
    bedrooms = by_type["bedroom"]
    park_w = float(parking_defs[0]["width_m"]) if parking_defs else 0.0
    park_d = float(parking_defs[0]["length_m"]) if parking_defs else 0.0
    max_house_w = bounds[0] - park_w
    max_house_d = bounds[1]
    if max_house_w < 6.8 or max_house_d < 8.5:
        return None

    # Aspect ratio ~0.82 (compact Thai single-storey rectangle) clamped inside available lot width/depth
    ideal_w = math.sqrt(max(65.0, target_area) * 0.84)
    house_w = round(max(7.2, min(max_house_w, ideal_w)), 2)
    house_d = round(max(8.8, min(max_house_d, target_area / house_w)), 2)
    if house_w * house_d < 65.0:
        return None

    # Split into Open-Plan Main Column (Living -> Dining -> Kitchen) + Private/Wet Column (Bedrooms + Utility + Bath)
    w_main = round(max(3.6, min(house_w - 3.4, house_w * 0.52)), 2)
    w_priv = round(house_w - w_main, 2)
    # Wet rear band (Utility + compact Bathroom ~4.2-4.8 m2)
    d_wet = round(max(2.1, min(2.6, house_d * 0.24)), 2)
    w_bath = round(max(1.8, min(2.2, w_priv * 0.52)), 2)
    w_util = round(w_priv - w_bath, 2)
    if w_util < 1.5:
        w_util = 1.5
        w_bath = round(w_priv - w_util, 2)
    if w_bath < 1.8:
        return None

    # Main column vertical split: Living (front), Dining (mid), Kitchen (rear aligned with wet band)
    d_kit = round(max(d_wet, min(3.2, house_d * 0.28)), 2)
    d_front_mid = round(house_d - d_kit, 2)
    d_liv = round(max(3.4, d_front_mid * 0.54), 2)
    d_din = round(d_front_mid - d_liv, 2)
    if d_din < 2.8:
        return None

    # Private column bedrooms split along y = 0 .. (house_d - d_wet)
    d_beds_total = round(house_d - d_wet, 2)
    bed_slices: list[tuple[float, float]] = []
    n_beds = len(bedrooms)
    if n_beds == 1:
        bed_slices.append((0.0, d_beds_total))
    elif n_beds == 2:
        b1 = round(d_beds_total * 0.52, 2)
        b2 = round(d_beds_total - b1, 2)
        bed_slices.extend([(0.0, b1), (b1, b2)])
    else:
        b1 = round(d_beds_total / 3.0, 2)
        b2 = round(d_beds_total / 3.0, 2)
        b3 = round(d_beds_total - b1 - b2, 2)
        bed_slices.extend([(0.0, b1), (b1, b2), (b1 + b2, b3)])
    if any(depth < 2.6 for _, depth in bed_slices):
        return None

    # Local coordinates inside house_w x house_d:
    # Always place Open-Plan Main Column (Living/Dining/Kitchen) adjacent to the carport when parking exists
    # so residents step directly from carport into Living Room (complete public circulation).
    if parking_defs:
        mirror_x = parking_side != "left"
    else:
        mirror_x = variant == "wet_core_left"
    raw_rects: list[tuple[RoomProgramDefinition, float, float, float, float]] = [
        (by_type["living_room"][0], 0.0, 0.0, w_main, d_liv),
        (by_type["dining_room"][0], 0.0, d_liv, w_main, d_din),
        (by_type["kitchen"][0], 0.0, round(d_liv + d_din, 2), w_main, d_kit),
        (by_type["utility"][0], w_main, round(house_d - d_wet, 2), w_util, d_wet),
        (by_type["bathroom"][0], round(w_main + w_util, 2), round(house_d - d_wet, 2), w_bath, d_wet),
    ]
    for bed_def, (by, bd) in zip(bedrooms, bed_slices, strict=True):
        raw_rects.append((bed_def, w_main, by, w_priv, bd))

    house_offset_x = park_w if (parking_defs and parking_side == "left") else 0.0
    floor_id = uuid.uuid5(uuid.NAMESPACE_URL, "residential-site-program/floor/1")
    resolved = deepcopy(source)
    by_code_res = {r["room_code"]: r for r in resolved[0]}
    placed_rooms: list[RoomLayout] = []

    for row, rx, ry, rw, rd in raw_rects:
        raw_x = (house_w - (rx + rw) if mirror_x else rx) + house_offset_x
        final_x = 0.0 if abs(raw_x) < 1e-9 else round(raw_x, 2)
        final_y = 0.0 if abs(ry) < 1e-9 else round(ry, 2)
        rid = uuid.uuid5(floor_id, row["room_code"])
        placed_rooms.append(RoomLayout(
            rid, row["name"], final_x, final_y, rw, rd, round(rw * rd, 4),
            row["room_type"], floor_id, effective_width=rw,
        ))
        target_def = by_code_res[row["room_code"]]
        target_def["width_m"] = rw
        target_def["length_m"] = rd
        target_def["dimension_rule"] = "SCAFFOLD-PRELIMINARY-ENCLOSED-SINGLE-STOREY/1"

    if parking_defs:
        p_row = parking_defs[0]
        px = 0.0 if parking_side == "left" else house_w
        pid = uuid.uuid5(floor_id, p_row["room_code"])
        placed_rooms.append(RoomLayout(
            pid, p_row["name"], round(px, 2), 0.0, park_w, park_d, round(park_w * park_d, 4),
            p_row["room_type"], floor_id, effective_width=park_w,
        ))

    # Verify complete public circulation & zero overlaps before accepting
    openings = derive_preliminary_openings(
        placed_rooms,
        vehicle_front_y_m=0.0 if parking_defs else None,
        allow_exterior_entry=True,
    )
    access = evaluate_public_circulation_connections(
        {room.room_id: room.room_type for room in placed_rooms},
        [(row.room_id, row.connects_to_room_id) for row in openings if row.opening_type == "door"],
        floor_number=1,
    )
    if access.status != "complete" or evaluate_derived_circulation(placed_rooms, openings).status != "complete":
        return None

    total_w = round(max(r.x + r.width for r in placed_rooms), 4)
    total_l = round(max(r.y + r.length for r in placed_rooms), 4)
    house_area = sum(r.area_m2 for r in placed_rooms if r.room_type != "parking")
    layout = FloorLayout(
        floor_id=floor_id, floor_name="Floor 1", floor_number=1,
        rooms=placed_rooms, total_width=total_w, total_length=total_l,
        layout_variant=variant,
    )
    return SiteProgramSelection(
        resolved, (layout,), "residential_preliminary",
        f"SCAFFOLD-PRELIMINARY-ENCLOSED-SINGLE-STOREY/1 target {target_area:g} m2; "
        f"house room-centreline area {house_area:.2f} m2; compact rectangular envelope",
        None, None, enclosed_storeys=False,
    )


def compose_enclosed_storeys(
    source: list[list[RoomProgramDefinition]], stair: Mapping[str, Any], *,
    bounds: tuple[float, float], target_area: float | None, variant: LayoutVariant,
    explicit_wet_core: bool = False,
    parking_side: str | None = None,
    parking_integration: str | None = None,
    narrow_lot_priority: str = "extend_depth",
    stair_side: str | None = None,
) -> SiteProgramSelection | None:
    """Compose two matching enclosed envelopes around a real stair reservation via OR-Tools CP-SAT.

    Replaces the prior hand-coded architectural template and 900-candidate brute-force
    room tiler with a single deterministic CP-SAT solver. Protected/authored/legacy runs
    continue through `place_stair_connected_floors`.
    """
    if (len(source[1]) not in (5, 7) or not any(row["room_code"] == "HALL-02" for row in source[1])) or any(
        len(definitions) > 7 or any(
            row["room_type"] not in COMPACT_DIMENSIONS_M and row["room_type"] != "parking"
            for row in definitions
        )
        for definitions in source
    ):
        return None
    pending = deepcopy(source)
    last_order = max(row["sort_order"] for definitions in pending for row in definitions)
    pending[1].extend([
        {"room_code": code, "name": name, "room_type": kind, "sort_order": last_order + order,
         "floor_number": 2, "width_m": 1.2, "length_m": 1.2,
         "dimension_source": "standard_preliminary", "dimension_rule": ENCLOSED_STOREYS_RULE}
        for order, (code, name, kind) in enumerate(ENCLOSED_STOREYS_CIRCULATION_ROOMS, 1)
    ])
    if target_area is None:
        target_area = sum(row["width_m"] * row["length_m"] for floor in source
                          for row in floor if row["room_type"] != "parking")
    solved = solve_enclosed_two_storey_cpsat(
        pending,
        stair,
        bounds=bounds,
        target_area=target_area,
        variant=variant,
        explicit_wet_core=explicit_wet_core,
        parking_side=parking_side,
        parking_integration=parking_integration,
        narrow_lot_priority=narrow_lot_priority,
        stair_side=stair_side,
    )
    if solved is None:
        return None
    resolved, layouts, stair_origin, rot, reason = solved
    return SiteProgramSelection(
        resolved,
        layouts,
        "residential_preliminary",
        reason,
        stair_origin,
        rot,
        enclosed_storeys=True,
    )
