"""Reviewed SC floor plans, in local metres. Only explicit requests enter this path."""

from __future__ import annotations

import uuid
from dataclasses import replace
from app.services.calculators.opening_layout import (
    OPENING_EDGE_CLEARANCE_M,
    WINDOW_ROOM_TYPES,
    DerivedOpening,
    _fit_opening_position,
    derive_preliminary_openings,
)
from typing import Any

from app.schemas.brief import PilotLayoutRequest
from app.services.archetype_catalog import find_reference_entry, supports_pilot_layout
from app.services.calculators.layout_engine import FloorLayout, RoomLayout
from app.services.calculators.residential_site_program import SiteProgramSelection
from app.services.calculators.room_program import RoomProgramDefinition
from app.services.site_spec_fields import SiteInputError

MUJI = "SC-1F-MUJI"
HIP = "SC-2F-HIP"
HIP_UPPER_STAIR_ACCESS = "FOYER-02"

# Preserve the old comparison for replay. The fixed-frame revision takes
# its outside dimensions only from the selected catalog record.
FIXED_FRAME = "fixed-frame-1217-v1"
HIP_DRAFT_ROAD_M = 6.0  # Stated draft assumption, not a survey.
# Half a wall and a 600 x 650 mm washing machine with its hoses, from the wall centre. The machine is an assumption.
WASHER_CORNER_M = 0.725
SHARED_AIR_PARTITIONS = "living_dining_open_kitchen_closed"
# Solid wall kept beside the shared opening for the sockets and switch of the front room, and the narrowest opening.
SHARED_AIR_WALL_M = 2.05
SHARED_AIR_MIN_WIDTH_M = 1.2
WALL_RETURN_M = 0.10
UTILITY_BATH_DOOR_M = 0.80
# Half the 114 mm soil pipe and a 43 mm gap, from the pipe axis to the window. A draft value, not a quoted standard.
SOIL_STACK_SIDE_M = 0.10
APPROVED_SCHEMA = "scaffold.approved_layout/1"
FRAME_STUDIES = {"facade-1217-v1": {MUJI: (11.50, 10.50), HIP: (12.00, 11.00)}}


def reject(message: str, **details: Any) -> SiteInputError:
    return SiteInputError(
        message, field_path="brief_configuration.pilot_layout", values=details
    )


def requested_pilot(spec: dict[str, Any]) -> PilotLayoutRequest | None:
    config = spec.get("brief_configuration")
    if not isinstance(config, dict) or config.get("pilot_layout") is None:
        return None
    request = PilotLayoutRequest.model_validate(config["pilot_layout"])
    reference = config.get("reference") or {}
    row = find_reference_entry(request.archetype_id, request.catalog_version)
    if (
        not row
        or not supports_pilot_layout(request.archetype_id, request.catalog_version)
        or reference.get("archetype_id") != request.archetype_id
        or reference.get("catalog_version") != request.catalog_version
        or reference.get("image_sha256") != row["image_sha256"]
    ):
        raise reject(
            "Unsupported or changed pilot reference. Review the selected image again."
        )
    return request


def approved_layout(spec: dict[str, Any], pilot: PilotLayoutRequest) -> dict[str, Any] | None:
    """Read the committed room rectangles. Without them the catalog plan stays in charge."""
    config = spec.get("brief_configuration")
    approved = config.get("approved_layout") if isinstance(config, dict) else None
    if approved is None:
        return None
    if (
        not isinstance(approved, dict)
        or approved.get("schema") != APPROVED_SCHEMA
        or approved.get("archetype_id") != pilot.archetype_id
        or approved.get("mirror_x") is not pilot.mirror_x
        or approved.get("frame_study") != FIXED_FRAME
        or pilot.frame_study != FIXED_FRAME
    ):
        raise reject("The approved layout belongs to a different pilot or frame.")
    return approved


Rect = tuple[float, float, float, float]


def _approved_spans(
    approved: dict[str, Any],
    floor_number: int,
    template: list[tuple[str, float, float, float, float]],
    rows: dict[str, RoomProgramDefinition],
    width: float,
    mirror_x: bool,
) -> list[tuple[str, float, float, float, float]]:
    """Place every room on the template span it was swapped onto.

    The set of spans must stay the same, so walls, columns and roof cannot move.
    """
    spans = {code: (x, y, right, back) for code, x, y, right, back in template}
    placed: dict[str, str] = {}
    try:
        floor, = [f for f in approved["floors"] if f["floor_number"] == floor_number]
        for room in floor["rooms"]:
            code, slot = room["room_code"], room["slot_code"]
            x, y = float(room["x_m"]), float(room["y_m"])
            right, back = round(x + float(room["width_m"]), 4), round(y + float(room["length_m"]), 4)
            if mirror_x:
                x, right = reflect_span(width, x, right)
            if (code in placed or room["room_type"] != rows[code]["room_type"]
                    or any(abs(a - b) > 1e-4 for a, b in zip((x, y, right, back), spans[slot], strict=True))):
                raise ValueError("Room repeated, retyped or moved off its span")
            placed[code] = slot
    except (KeyError, TypeError, ValueError) as exc:
        raise reject("The approved layout has missing or invalid rooms.", floor=floor_number) from exc
    if placed.keys() != spans.keys() or set(placed.values()) != spans.keys():
        raise reject("The approved layout must swap the existing rooms only.", floor=floor_number)
    return [(code, *spans[placed[code]]) for code in spans]


def rooms_by_slot(rooms: list[dict[str, Any]], spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Add the type and name of the template position under each room of a swapped plan."""
    approved = (spec.get("brief_configuration") or {}).get("approved_layout")
    if not approved:
        return rooms
    slots = {room["room_code"]: room["slot_code"] for floor in approved["floors"] for room in floor["rooms"]}
    by_code = {room["room_code"]: room for room in rooms}
    return [{**room, "slot_type": by_code[slots[room["room_code"]]]["type"],
             "slot_name": by_code[slots[room["room_code"]]]["name"]} for room in rooms]


def slot_layouts(
    spec: dict[str, Any], pilot: PilotLayoutRequest, floor_number: int,
    layouts: list[RoomLayout], codes: dict[uuid.UUID, str],
) -> list[RoomLayout]:
    """Return the rooms typed by the span they stand on, so a swap keeps every door and window.

    Each row keeps the ID of its present occupant. Use this for openings only.
    """
    approved = approved_layout(spec, pilot)
    if approved is None:
        return layouts
    floor, = [f for f in approved["floors"] if f["floor_number"] == floor_number]
    occupant = {room["slot_code"]: room["room_code"] for room in floor["rooms"]}
    by_code = {codes[row.room_id]: row for row in layouts}
    # Same order, name and type as the unswapped plan, so ties are settled the same way.
    return [
        replace(by_code[occupant[codes[row.room_id]]], name=row.name, room_type=row.room_type)
        for row in layouts
    ]


def reflect_opening(op: DerivedOpening, room: RoomLayout) -> DerivedOpening:
    """Reverse signed host distance and handedness on the reflected CCW ring."""
    extent = room.width if op.wall_order in (1, 3) else room.length
    other = {2: 4, 4: 2}.get(op.wall_order, op.wall_order)
    start = round(extent - op.position_along_wall_m - op.width_m, 4)
    if start < 0:
        raise reject("Opening exceeds mirrored host.")
    return replace(
        op,
        wall_order=other,
        position_along_wall_m=start,
        swing_side={"left": "right", "right": "left"}.get(
            op.swing_side or "", op.swing_side
        ),
    )


def _clear_parking_bay(
    openings: list[DerivedOpening], rooms: dict[uuid.UUID, RoomLayout]
) -> list[DerivedOpening]:
    """Swing the generated internal link toward living, away from the parking bay."""
    return [
        replace(
            op,
            swing_direction=(
                "outward" if rooms[op.room_id].room_type == "parking" else "inward"
            ),
        )
        if op.opening_type == "door"
        and op.opening_subtype == "single_swing"
        and op.connects_to_room_id is not None
        and {rooms[op.room_id].room_type, rooms[op.connects_to_room_id].room_type}
        == {"parking", "living_room"}
        else op
        for op in openings
    ]


def _clear_washer_corner(
    openings: list[DerivedOpening], rooms: dict[uuid.UUID, RoomLayout],
    reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]],
) -> list[DerivedOpening]:
    """Start both side doors of the utility room behind a washing machine that stands in its front corner.

    The bathroom leaf swings towards the toilet, so it becomes 800 mm wide instead of moving its far edge. The
    doors change together or not at all: one door alone does not make room for the machine.
    """
    side_doors = [
        op for op in openings
        if op.opening_type == "door" and op.wall_order in (2, 4) and op.connects_to_room_id is not None
        and "utility" in {rooms[op.room_id].room_type, rooms[op.connects_to_room_id].room_type}
    ]
    if len(side_doors) != 2:
        return openings
    changed: dict[int, DerivedOpening] = {}
    for op in side_doors:
        host, other = rooms[op.room_id], rooms[op.connects_to_room_id]  # type: ignore[index]
        utility = host if host.room_type == "utility" else other
        start = round(utility.y + WASHER_CORNER_M - host.y, 4)
        if op.position_along_wall_m >= start:
            continue
        width = UTILITY_BATH_DOOR_M if "bathroom" in {host.room_type, other.room_type} else op.width_m
        end = start + width
        spans = [*reserved.get((op.room_id, op.wall_order), ()), *(
            (item.position_along_wall_m, item.position_along_wall_m + item.width_m)
            for item in openings if item is not op and (item.room_id, item.wall_order) == (op.room_id, op.wall_order)
        )]
        if end > min(host.y + host.length, other.y + other.length) - host.y - 0.075 or any(
                lo < end and hi > start for lo, hi in spans):
            return openings
        changed[id(op)] = replace(op, position_along_wall_m=start, width_m=width,
                                  source_rule="utility-washer-v1")
    return [changed.get(id(op), op) for op in openings]


def _clear_soil_stack(
    openings: list[DerivedOpening], rooms: dict[uuid.UUID, RoomLayout],
    reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]],
) -> list[DerivedOpening]:
    """Move the ground bathroom window behind the soil pipe from the upper floor.

    The pipe stands at the middle of the outer wall, or nearer the front when a footing pushes it aside, so the
    back part of the wall stays free in every case. Without room for the window it keeps its place.
    """
    result = []
    for op in openings:
        room = rooms[op.room_id]
        if op.opening_type != "window" or op.wall_order != 4 or room.room_type != "bathroom":
            result.append(op)
            continue
        # Wall 4 is measured from the back corner.
        start = round(room.length / 2 - SOIL_STACK_SIDE_M - op.width_m, 4)
        spans = [*reserved.get((op.room_id, 4), ()), *(
            (item.position_along_wall_m, item.position_along_wall_m + item.width_m)
            for item in openings if item is not op and (item.room_id, item.wall_order) == (op.room_id, 4))]
        end = start + op.width_m
        if start < OPENING_EDGE_CLEARANCE_M or any(
                lo < end + OPENING_EDGE_CLEARANCE_M and hi > start - OPENING_EDGE_CLEARANCE_M for lo, hi in spans):
            result.append(op)
        else:
            result.append(replace(op, position_along_wall_m=start, source_rule="SC-2F-HIP/soil-stack-window-v1"))
    return result


def _muji_parking_windows(
    rooms: list[RoomLayout],
    openings: list[DerivedOpening],
    reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]],
    sample: DerivedOpening,
) -> list[DerivedOpening]:
    """Fixed-frame option only. The parking wall and the two room walls run in opposite directions."""
    bay = next((r for r in rooms if r.room_type == "parking"), None)
    if bay is None or sample.assembly_profile is None:
        raise reject("Missing MUJI carport or window profile.")
    profile = replace(sample.assembly_profile, profile_id="SC-1F-MUJI/carport-fixed", panel_count=1)
    result: list[DerivedOpening] = []
    # Preliminary dimensions from the cover rhythm. Leave the swing door on
    # its existing host. Keep one logical aperture per cut on the occupied side.
    width = 0.40
    # Keep the first wall return clear for the existing LP-1 and its work
    # area. All three lights sit beyond the link door, measured from the bay.
    for offset in (3.03, 4.03, 5.03):
        y = bay.y + offset
        hosts = [r for r in rooms if r.room_type in WINDOW_ROOM_TYPES
                 and abs(r.x - bay.x - bay.width) < 1e-5
                 and r.y + 0.20 <= y and y + width <= r.y + r.length - 0.20]
        if len(hosts) != 1 or offset + width > bay.length - 0.20:
            raise reject("Review the shared MUJI parking wall before placing windows.")
        host = hosts[0]
        start = round(host.y + host.length - y - width, 4)
        for room_id, order, local in ((bay.room_id, 2, offset), (host.room_id, 4, start)):
            occupied = [(op.position_along_wall_m, op.position_along_wall_m + op.width_m)
                        for op in openings + result if op.room_id == room_id and op.wall_order == order]
            if any(local < hi + 0.10 and local + width > lo - 0.10
                   for lo, hi in [*reserved.get((room_id, order), ()), *occupied]):
                raise reject("MUJI carport window conflicts with a column or another opening.")
        result.append(DerivedOpening(
            room_id=host.room_id, wall_order=4, opening_type="window", opening_subtype="fixed",
            connects_to_room_id=bay.room_id,
            position_along_wall_m=start, width_m=width, height_m=1.45, sill_height_m=0.65,
            source_rule="SC-1F-MUJI/carport-fixed", assembly_profile=profile,
        ))
    return result


def _shared_air_opening(
    openings: list[DerivedOpening], rooms: dict[uuid.UUID, RoomLayout],
    reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]],
) -> list[DerivedOpening]:
    """Put the opening between the living and dining rooms at one end of their wall, on the entrance side.

    A centred opening leaves two short stretches that hold no socket. One long stretch keeps the
    calculated sockets and the switch of the front room on solid wall.
    """
    result = []
    for op in openings:
        other = rooms.get(op.connects_to_room_id) if op.connects_to_room_id else None
        host = rooms[op.room_id]
        if (op.opening_subtype != "cased_opening" or other is None or op.wall_order not in (1, 3)
                or {host.room_type, other.room_type} != {"living_room", "dining_room"}):
            result.append(op)
            continue

        def across(station: float, room: RoomLayout = host, order: int = op.wall_order) -> float:
            """Wall 3 runs against X."""
            return station if order == 1 else room.width - station

        low = max(host.x, other.x) - host.x
        high = min(host.x + host.width, other.x + other.width) - host.x
        far = high - WALL_RETURN_M
        width = round(min(op.width_m, high - low - WALL_RETURN_M - SHARED_AIR_WALL_M), 3)
        for a, b in sorted((sorted(map(across, span)) for span in reserved.get((op.room_id, op.wall_order), ())),
                           reverse=True):
            if a < far and b > far - width:
                far = a - WALL_RETURN_M
        if width < SHARED_AIR_MIN_WIDTH_M or far - width < low + WALL_RETURN_M:
            result.append(op)
            continue
        start = far - width if op.wall_order == 1 else across(far)
        result.append(replace(op, width_m=width, position_along_wall_m=round(start, 4)))
    return result


def pilot_openings(
    rooms: list[RoomLayout],
    columns: list[tuple[float, float]],
    section_m: float,
    mirror_x: bool,
    frontage: float | None,
    height: float,
    partitions: str | None,
    targets: frozenset[str] | None,
    *,
    balance_front: bool = False,
) -> list[DerivedOpening]:
    """Solve only in template coordinates so mirrored openings retain their hosts."""
    from app.services.calculators.wall_span_ledger import (
        compute_column_wall_reservations,
    )

    if mirror_x:
        total = min(r.x for r in rooms) + max(r.x + r.width for r in rooms)
        rooms = [replace(r, x=round(total - r.x - r.width, 4)) for r in rooms]
        columns = [(round(total - x, 4), y) for x, y in columns]
    by_id = {r.room_id: r for r in rooms}
    if balance_front:
        # The inner living or dining room has no outside wall. It shares air through a wide opening
        # unless the brief already sets how the public rooms are divided.
        partitions = partitions or SHARED_AIR_PARTITIONS
    reservations = compute_column_wall_reservations(
        rooms, columns, col_half_clearance_m=section_m / 2 + 0.02
    )
    reserved = {
        k: v
        for k, v in reservations.items()
        if not (by_id[k[0]].room_type == "parking" and k[1] == 1)
    }
    openings: list[DerivedOpening] = derive_preliminary_openings(
        rooms,
        reserved_wall_spans=reserved,
        vehicle_front_y_m=frontage,
        open_carport_sides=True,
        vehicle_opening_height_m=height,
        public_zone_partition_mode=partitions,
        ac_target_room_types=targets,
    )
    # Keep the front glazing and the recessed entrance on the public room.
    # The circular unit has an opaque surround inside a square rough opening.
    # Its opening dimensions and sill stay identical in the schedule and wall cut.
    entry = next(
        (op for op in openings if op.opening_subtype == "entry_single_swing"), None
    )
    front = next(
        (
            op
            for op in openings
            if op.opening_type == "window"
            and op.wall_order == 1
            and by_id[op.room_id].room_type == "bedroom"
        ),
        None,
    )
    if (
        entry is None
        or entry.wall_order != 1
        or by_id[entry.room_id].room_type != "living_room"
        or front is None
        or front.assembly_profile is None
    ):
        raise reject("Review the pilot front openings and column reservations.")
    openings = [
        op
        for op in openings
        if op != front
        and op != entry
        and not (
            op.room_id == entry.room_id
            and op.opening_type == "window"
            and op.wall_order == 1
        )
    ]
    # Equalize the end returns of the recessed living-room frontage.
    # The two rough widths and their existing 230 mm divider stay unchanged.
    glazing_start, door_start = 0.22, 2.25
    if balance_front:
        room_span = by_id[entry.room_id].width
        glazing_start = round((room_span - 1.8 - 0.23 - entry.width_m) / 2, 4)
        if glazing_start < 0.22:
            raise reject("The front openings cannot retain both wall returns.")
        door_start = round(glazing_start + 1.8 + 0.23, 4)
        if any(
            start < right and end > left
            for left, right in reserved.get((entry.room_id, 1), ())
            for start, end in ((glazing_start, glazing_start + 1.8), (door_start, door_start + entry.width_m))
        ):
            raise reject("The balanced frontage conflicts with a column reservation.")
    openings.extend(
        [
            replace(entry, position_along_wall_m=door_start),
            replace(
                front,
                room_id=entry.room_id,
                width_m=1.8,
                height_m=2.05 if balance_front else 1.8,
                sill_height_m=0.05 if balance_front else 0.3,
                position_along_wall_m=glazing_start,
                source_rule="SC-1F-MUJI/front-glazing",
            ),
            replace(
                front,
                opening_subtype="fixed_circular_infill",
                width_m=1.2,
                height_m=1.2,
                sill_height_m=0.9,
                position_along_wall_m=1.05,
                source_rule="SC-1F-MUJI/round-infill",
                assembly_profile=replace(
                    front.assembly_profile,
                    profile_id="SC-1F-MUJI/round-infill",
                    panel_count=1,
                ),
            ),
        ]
    )
    if balance_front:
        openings = _shared_air_opening(openings, by_id, reserved)
        openings.extend(_muji_parking_windows(rooms, openings, reserved, front))
        # An open leaf leaves 225 mm of the hall. The kitchen and the utility room have the floor for their own
        # leaves. The bathroom leaves stay in the hall: turned inward, the release gate holds the design.
        openings = [
            replace(op, swing_direction="outward")
            if op.opening_type == "door"
            and op.connects_to_room_id is not None
            and by_id[op.room_id].room_type == "hallway"
            and by_id[op.connects_to_room_id].room_type in {"kitchen", "utility"}
            else op
            for op in openings
        ]
    openings = _clear_parking_bay(openings, by_id)
    if not mirror_x:
        return openings
    return [reflect_opening(op, by_id[op.room_id]) for op in openings]


def hip_openings(
    rooms: list[RoomLayout],
    reserved: dict[tuple[uuid.UUID, int], list[tuple[float, float]]],
    mirror_x: bool,
    *,
    ground: bool,
    frontage: float | None,
    height: float,
    partitions: str | None,
    targets: frozenset[str] | None,
    fixed_frame: bool = False,
) -> list[DerivedOpening]:
    """Pick hosts once in template coordinates, including actual stair reservations."""
    by_id = {room.room_id: room for room in rooms}
    if mirror_x:
        total = min(room.x for room in rooms) + max(
            room.x + room.width for room in rooms
        )
        rooms = [
            replace(room, x=round(total - room.x - room.width, 4)) for room in rooms
        ]
        reflected = {}
        for (rid, order), intervals in reserved.items():
            room = by_id[rid]
            extent = room.width if order in (1, 3) else room.length
            key = (rid, {2: 4, 4: 2}.get(order, order))
            reflected[key] = sorted(
                reflect_span(extent, lo, hi) for lo, hi in intervals
            )
        reserved = reflected
    # Use the same persisted precision for adjacency ranking on either hand.
    rooms = [
        replace(
            room,
            x=round(room.x, 4),
            y=round(room.y, 4),
            width=round(room.width, 4),
            length=round(room.length, 4),
        )
        for room in rooms
    ]
    reserved = {
        k: sorted((round(a, 4), round(b, 4)) for a, b in spans)
        for k, spans in reserved.items()
    }
    proposed = derive_preliminary_openings(
        rooms,
        reserved_wall_spans=reserved,
        vehicle_front_y_m=frontage,
        allow_exterior_entry=ground,
        open_carport_sides=True,
        vehicle_opening_height_m=height,
        public_zone_partition_mode=partitions,
        ac_target_room_types=targets,
        split_public_windows=fixed_frame,
    )
    # Keep the two opposing bathroom leaves out of the narrow hall.
    proposed = [
        replace(op, swing_direction="outward")
        if op.opening_type == "door"
        and op.connects_to_room_id is not None
        and by_id[op.room_id].room_type == "hallway"
        and by_id[op.connects_to_room_id].room_type in {"bathroom", "bedroom"}
        else op
        for op in proposed
    ]
    if ground:
        # In this template the street and carport face wall 1. The generic
        # longest exterior wall is the side of the foyer, behind the frontage.
        entries = [op for op in proposed if op.opening_subtype == "entry_single_swing"]
        if len(entries) != 1 or by_id[entries[0].room_id].room_type != "foyer":
            raise reject("HIP requires one exterior entry in the front foyer.")
        entry = entries[0]
        foyer = by_id[entry.room_id]
        occupied = list(reserved.get((entry.room_id, 1), ()))
        occupied.extend(
            (op.position_along_wall_m, op.position_along_wall_m + op.width_m)
            for op in proposed
            if op is not entry and op.room_id == entry.room_id and op.wall_order == 1
        )
        position = _fit_opening_position(
            available_start=0.0,
            available_length=foyer.width,
            width=entry.width_m,
            occupied=occupied,
        )
        if position is None:
            raise reject("HIP front entrance conflicts with a reserved span.")
        proposed[proposed.index(entry)] = replace(
            entry, wall_order=1, position_along_wall_m=position,
            source_rule="SC-2F-HIP/front-entry-v1",
        )
        proposed = _clear_parking_bay(proposed, by_id)
        if fixed_frame:
            template = {room.room_id: room for room in rooms}
            proposed = _clear_washer_corner(proposed, template, reserved)
            proposed = _clear_soil_stack(proposed, template, reserved)
    else:
        (terrace,) = [room for room in rooms if room.room_type == "terrace"]
        if fixed_frame:
            # Open-sky balcony over carport: 200 mm plastered curb + tempered glass guard
            # (full opening height to wall top removes the floating top lintel).
            for order, span in ((1, terrace.width), (4, terrace.length)):
                proposed.append(
                    DerivedOpening(
                        room_id=terrace.room_id,
                        wall_order=order,
                        opening_type="opening",
                        opening_subtype="terrace_open_side",
                        width_m=round(span - 0.24, 4),
                        height_m=2.60,
                        sill_height_m=0.20,
                        position_along_wall_m=0.12,
                        source_rule="SC-2F-HIP/terrace-glass-balcony-v2",
                    )
                )
            # Upper-right front facade window in FOYER-02 above the ground entry.
            foyer_upper = next(
                (
                    r
                    for r in rooms
                    if r.room_type == "hallway"
                    and abs(r.y - terrace.y) < 0.05
                    and r.width >= 1.8
                ),
                None,
            )
            sample_win = next(
                (
                    op
                    for op in proposed
                    if op.opening_type == "window"
                    and op.opening_subtype == "sliding"
                    and op.assembly_profile is not None
                ),
                next(
                    (
                        op
                        for op in proposed
                        if op.opening_type == "window"
                        and op.assembly_profile is not None
                    ),
                    None,
                ),
            )
            if foyer_upper is not None and sample_win is not None:
                occ_f2 = list(reserved.get((foyer_upper.room_id, 1), ()))
                occ_f2.extend(
                    (op.position_along_wall_m, op.position_along_wall_m + op.width_m)
                    for op in proposed
                    if op.room_id == foyer_upper.room_id and op.wall_order == 1
                )
                win_pos = _fit_opening_position(
                    available_start=0.0,
                    available_length=foyer_upper.width,
                    width=1.0,
                    occupied=occ_f2,
                )
                if win_pos is not None:
                    proposed.append(
                        replace(
                            sample_win,
                            room_id=foyer_upper.room_id,
                            wall_order=1,
                            opening_subtype="sliding",
                            width_m=1.0,
                            height_m=1.50,
                            sill_height_m=0.85,
                            position_along_wall_m=win_pos,
                            source_rule="SC-2F-HIP/foyer-front-window-v2",
                        )
                    )
        else:
            # These are open bands above a preliminary solid edge. Neither a
            # pedestrian exit nor a specification for a certified glass railing.
            for order, span in ((1, terrace.width), (4, terrace.length)):
                proposed.append(
                    DerivedOpening(
                        room_id=terrace.room_id,
                        wall_order=order,
                        opening_type="opening",
                        opening_subtype="terrace_open_side",
                        width_m=round(span - 0.4, 4),
                        height_m=1.50,
                        sill_height_m=1.10,
                        position_along_wall_m=0.20,
                        source_rule="SC-2F-HIP/terrace-edge-v1",
                    )
                )
    if mirror_x:
        return [reflect_opening(op, by_id[op.room_id]) for op in proposed]
    return proposed


Span = tuple[str, str, str, float, float, float, float]


def canonical_muji_spans(
    w: float, d: float, px: float, py: float, *, fixed_frame: bool = True
) -> list[Span]:
    """Single source of truth for left-hand SC-1F-MUJI room spans."""
    wet, hall = 8.2, 7.0
    mid = round(w - 3.3, 4)
    split = round(w - 3.6, 4)
    recess = 0.6
    public_split = (recess + hall) / 2.0 if fixed_frame else 4.0
    return [
        ("PARK-01", "Parking", "parking", 0.0, 0.0, px, py),
        ("LIV-01", "Living Room", "living_room", px, recess, mid, public_split),
        ("DIN-01", "Dining Room", "dining_room", px, public_split, mid, hall),
        ("BED-01", "Bedroom 1", "bedroom", mid, 0.0, w, 3.5),
        ("BED-02", "Bedroom 2", "bedroom", mid, 3.5, w, hall),
        ("HALL-01", "Hallway Floor 1", "hallway", px, hall, w, wet),
        ("KIT-01", "Kitchen", "kitchen", px, wet, round(split - 1.25, 4), d),
        ("UTL-01", "Utility", "utility", round(split - 1.25, 4), wet, split, d),
        ("BATH-01", "Bathroom 1", "bathroom", split, wet, round(w - 1.8, 4), d),
        ("BATH-02", "Bathroom 2", "bathroom", round(w - 1.8, 4), wet, w, d),
    ]


def canonical_hip_spans(
    w: float,
    d: float,
    px: float,
    py: float,
    stair: tuple[float, float],
    *,
    fixed_frame: bool = True,
) -> tuple[list[Span], list[Span]]:
    """Single source of truth for left-hand SC-2F-HIP room spans across both storeys."""
    sw, sy = stair
    sx = round(px + sw, 4)
    rear, wet = 7.55, 8.65
    if fixed_frame:
        # Only the floor 2 partitions move. At 10.50 x 11.00 m the clear sizes are
        # BED-02 3.01 x 2.66 m (8.01 m2) and BED-04 4.21 x 2.50 m (10.53 m2).
        # The landing stays 1.00 m clear behind the solved 4.24 m stair.
        landing, upper_rear = 5.39, 8.20
        bath_end = 5.99
        bedroom_start = round(max(px + 1.20, bath_end + 0.90 + 2 * 0.15), 4)
    else:
        landing, upper_rear = 5.45, 8.05
        bath_end = 6.15
        bedroom_start = 7.55
    floor1: list[Span] = [
        ("PARK-01", "Parking", "parking", 0.0, 0.0, px, py),
        ("ENTRY-01", "Entry Hall", "foyer", sx, 0.0, w, sy),
        ("LIV-01", "Living Room", "living_room", px, sy, w, rear),
        ("DIN-01", "Dining Room", "dining_room", 0.0, py, px, wet),
        ("BATH-01", "Bathroom 1", "bathroom", 0.0, wet, 2.0, d),
        ("UTL-01", "Utility", "utility", 2.0, wet, 3.25, d),
        ("KIT-01", "Kitchen", "kitchen", 3.25, wet, px, d),
        ("BED-01", "Bedroom 1", "bedroom", px, rear, w, d),
    ]
    floor2: list[Span] = [
        ("TERR-02", "Terrace", "terrace", 0.0, 0.0, px, py),
        (HIP_UPPER_STAIR_ACCESS, "Stair Hall", "hallway", sx, 0.0, w, sy),
        ("LAND-02", "Landing", "hallway", px, sy, w, landing),
        ("BED-02", "Bedroom 2", "bedroom", bedroom_start, landing, w, upper_rear),
        ("LINK-02", "Cross Hall", "hallway", px, landing, bedroom_start, upper_rear),
        ("BED-03", "Bedroom 3", "bedroom", 0.0, py, 3.25, wet),
        ("HALL-02", "Upper Hall", "hallway", 3.25, py, px, upper_rear),
        ("WET-HALL-02", "Bath Hall", "hallway", 3.25, upper_rear, 4.45, d),
        ("BATH-02", "Bathroom 2", "bathroom", 0.0, wet, 3.25, d),
        ("BATH-03", "Bathroom 3", "bathroom", 4.45, upper_rear, bath_end, d),
        ("BED-04", "Bedroom 4", "bedroom", bath_end, upper_rear, w, d),
    ]
    return floor1, floor2


def reflect_span(width: float, start: float, end: float) -> tuple[float, float]:
    return round(width - end, 4), round(width - start, 4)


def pilot_selection(
    pilot: PilotLayoutRequest,
    program: list[list[RoomProgramDefinition]],
    bounds: tuple[float, float],
    lot: tuple[float, float],
    wall_m: float,
    counts: tuple[int, int, int, int],
    parking_side: Any,
    stair_size: tuple[float, float] | None = None,
    approved: dict[str, Any] | None = None,
) -> SiteProgramSelection:
    key = pilot.archetype_id
    row = find_reference_entry(key, pilot.catalog_version)
    if row is None or not supports_pilot_layout(key, pilot.catalog_version):
        raise reject(
            "Selected reference does not declare pilot layout support.",
            archetype_id=key,
            catalog_version=pilot.catalog_version,
        )
    cfg = row["inferred_engineering_defaults"]
    expected = (row["storeys"], cfg["bedrooms"], cfg["bathrooms"], cfg["parking_count"])
    if counts != expected:
        raise reject(
            "Check storey, bedroom, bathroom and parking counts for the pilot.",
            counts=counts,
        )
    if parking_side not in (None, "right" if pilot.mirror_x else "left"):
        raise reject("Parking side conflicts with the selected orientation.")
    if pilot.mirror_x and not cfg["allow_mirror_x"]:
        raise reject("This reference cannot be mirrored.")
    box = cfg["footprint_including_carport_m"]
    width = pilot.footprint_width_m or box["width"]
    depth = pilot.footprint_depth_m or box["depth"]
    max_width = box["width"]
    if pilot.frame_study is not None:
        proposal = (
            (box["width"], box["depth"])
            if pilot.frame_study == FIXED_FRAME
            else FRAME_STUDIES[pilot.frame_study][key]
        )
        if (pilot.footprint_width_m, pilot.footprint_depth_m) != proposal:
            raise reject("A frame study requires the exact proposed width and depth.")
        max_width = proposal[0]
    # Template limits come from the actual bay, room and corridor spans below.
    # They are preliminary design constraints, not statutory dimensions.
    bay = cfg["carport_clear_m"]
    px = round(bay["width"] + 0.3, 4)
    py = round(bay["depth"] + 0.3, 4)
    w, d = round(width - wall_m, 4), round(depth - wall_m, 4)
    if key == HIP:
        if (
            width > max_width
            or depth > box["depth"]
            or width != round(width, 2)
            or depth != round(depth, 2)
            or w > bounds[0] + 1e-8
            or d > bounds[1] + 1e-8
            or lot[0] < cfg["min_lot_m"]["width"]
            or lot[1] < cfg["min_lot_m"]["depth"]
        ):
            raise reject(
                "The HIP footprint and setbacks do not fit this site or catalog envelope."
            )
        return _hip_selection(pilot, program, w, d, px, py, stair_size, approved)
    if (
        width > max_width
        or depth > box["depth"]
        or width != round(width, 4)
        or depth != round(depth, 4)
        or w < round(px + 2 * 1.8 + 1.25 + 2.1, 4)
        or d < round(3.5 * 2 + 1.2 + 2.1, 4)
    ):
        raise reject(
            "Requested dimensions exceed the supported pilot range.",
            width=width,
            depth=depth,
        )
    if (
        w > bounds[0] + 1e-8
        or d > bounds[1] + 1e-8
        or lot[0] < cfg["min_lot_m"]["width"]
        or lot[1] < cfg["min_lot_m"]["depth"]
    ):
        raise reject(
            "The declared plot and setbacks cannot fit this footprint.",
            required_axes_m=[w, d],
            available_axes_m=list(bounds),
        )
    rows = {r["room_code"]: r.copy() for floor in program for r in floor}
    rows["HALL-01"] = RoomProgramDefinition(
        room_code="HALL-01",
        name="Hallway Floor 1",
        room_type="hallway",
        floor_number=1,
        sort_order=len(rows) + 1,
        width_m=0,
        length_m=0,
        dimension_source="standard_preliminary",
        dimension_rule=key,
    )
    spans = [
        (code, x, y, right, back)
        for code, _name, _kind, x, y, right, back in canonical_muji_spans(
            w, d, px, py, fixed_frame=pilot.frame_study == FIXED_FRAME
        )
    ]
    if approved is not None:
        spans = _approved_spans(approved, 1, spans, rows, w, pilot.mirror_x)
    fid = uuid.uuid5(uuid.NAMESPACE_URL, key + "/1")
    layout = FloorLayout(
        fid, "Ground Floor", 1, total_width=w, total_length=d, layout_variant=key
    )
    for code, x, y, right, back in spans:
        if pilot.mirror_x:
            x, right = reflect_span(w, x, right)
        room = rows[code]
        a, b = round(right - x, 4), round(back - y, 4)
        room["width_m"] = a
        room["length_m"] = b
        room["dimension_rule"] = key
        room["dimension_source"] = "standard_preliminary"
        layout.rooms.append(
            RoomLayout(
                uuid.uuid5(fid, code),
                room["name"],
                round(x, 4),
                round(y, 4),
                a,
                b,
                round(a * b, 8),
                room["room_type"],
                fid,
                a,
            )
        )
    return SiteProgramSelection(
        [list(rows.values())],
        (layout,),
        key,
        f"Measured preliminary plan {width:g} x {depth:g} m, mirror_x={pilot.mirror_x}",
    )


def _hip_selection(
    pilot: PilotLayoutRequest,
    program: list[list[RoomProgramDefinition]],
    w: float,
    d: float,
    px: float,
    py: float,
    stair_size: tuple[float, float] | None,
    approved: dict[str, Any] | None = None,
) -> SiteProgramSelection:
    """Ground elder bedroom, vertically aligned rear wet rooms and covered terrace."""
    if stair_size is None or len(program) != 2:
        raise reject("A solved two-floor stair is required.")
    sw, sy = stair_size
    sx = round(px + sw, 4)
    # Maintain the entry, cross-hall, upper bedrooms and rear wet block.
    if w - sx < 1.85 - 1e-7 or not 4 <= sy <= 4.4 or w < 10.25 or d < 10.75:
        raise reject(
            "HIP dimensions do not accommodate the bay, stair and bedroom clearances."
        )
    rows = {r["room_code"]: r.copy() for floor in program for r in floor}
    for code, name, kind, number in (
        ("ENTRY-01", "Entry Hall", "foyer", 1),
        (HIP_UPPER_STAIR_ACCESS, "Stair Hall", "hallway", 2),
        ("LINK-02", "Cross Hall", "hallway", 2),
        ("LAND-02", "Landing", "hallway", 2),
        ("WET-HALL-02", "Bath Hall", "hallway", 2),
        ("TERR-02", "Terrace", "terrace", 2),
    ):
        rows[code] = RoomProgramDefinition(
            room_code=code,
            name=name,
            room_type=kind,
            floor_number=number,
            sort_order=len(rows) + 1,
            width_m=0,
            length_m=0,
            dimension_source="standard_preliminary",
            dimension_rule=HIP,
        )
    f1_spans, f2_spans = canonical_hip_spans(
        w, d, px, py, (sw, sy), fixed_frame=pilot.frame_study == FIXED_FRAME
    )
    spans = (
        [(code, x, y, right, back) for code, _n, _k, x, y, right, back in f1_spans],
        [(code, x, y, right, back) for code, _n, _k, x, y, right, back in f2_spans],
    )
    if approved is not None:
        spans = (
            _approved_spans(approved, 1, spans[0], rows, w, pilot.mirror_x),
            _approved_spans(approved, 2, spans[1], rows, w, pilot.mirror_x),
        )
    programs: list[list[RoomProgramDefinition]] = [[], []]
    layouts = []
    for n, level in enumerate(spans, 1):
        fid = uuid.uuid5(uuid.NAMESPACE_URL, f"{HIP}/{n}")
        layout = FloorLayout(
            fid,
            "Ground Floor" if n == 1 else "Floor 2",
            n,
            total_width=w,
            total_length=d,
            layout_variant=HIP,
        )
        for code, x, y, right, back in level:
            if pilot.mirror_x:
                x, right = reflect_span(w, x, right)
            a, b = round(right - x, 4), round(back - y, 4)
            row = rows.pop(code)
            row["floor_number"] = n
            row["width_m"] = a
            row["length_m"] = b
            row["dimension_rule"] = HIP
            row["dimension_source"] = "standard_preliminary"
            programs[n - 1].append(row)
            layout.rooms.append(
                RoomLayout(
                    uuid.uuid5(fid, code),
                    row["name"],
                    round(x, 4),
                    round(y, 4),
                    a,
                    b,
                    round(a * b, 8),
                    row["room_type"],
                    fid,
                    a,
                )
            )
        layouts.append(layout)
    if rows:
        raise reject("The HIP pilot would omit requested rooms.", rooms=sorted(rows))
    return SiteProgramSelection(
        programs,
        tuple(layouts),
        HIP,
        f"Preliminary covered terrace over parking, axes {w:g} x {d:g} m, mirror_x={pilot.mirror_x}",
        stair_origin_m=(round(w - sx, 4) if pilot.mirror_x else px, 0.0),
        stair_rotation_deg=180,
        enclosed_storeys=True,
    )
