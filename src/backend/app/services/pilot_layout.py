"""Reviewed SC floor plans, in local metres. Only explicit requests enter this path."""

from __future__ import annotations

import uuid
from dataclasses import replace
from app.services.calculators.opening_layout import (
    DerivedOpening,
    derive_preliminary_openings,
)
from typing import Any

from app.schemas.brief import PilotLayoutRequest
from app.services.archetype_catalog import load_reference_catalog
from app.services.calculators.layout_engine import FloorLayout, RoomLayout
from app.services.calculators.residential_site_program import SiteProgramSelection
from app.services.calculators.room_program import RoomProgramDefinition
from app.services.site_spec_fields import SiteInputError

MUJI = "SC-1F-MUJI"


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
    row = load_reference_catalog().get(request.archetype_id)
    if (
        request.archetype_id != MUJI
        or not row
        or request.catalog_version != "1.0.1"
        or row["version"] != request.catalog_version
        or reference.get("archetype_id") != request.archetype_id
        or reference.get("catalog_version") != request.catalog_version
        or reference.get("image_sha256") != row["image_sha256"]
    ):
        raise reject(
            "Unsupported or changed pilot reference. Review the selected image again."
        )
    return request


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


def pilot_openings(
    rooms: list[RoomLayout],
    columns: list[tuple[float, float]],
    section_m: float,
    mirror_x: bool,
    frontage: float | None,
    height: float,
    partitions: str | None,
    targets: frozenset[str] | None,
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
    openings.extend(
        [
            replace(entry, position_along_wall_m=2.25),
            replace(
                front,
                room_id=entry.room_id,
                width_m=1.8,
                height_m=1.8,
                sill_height_m=0.3,
                position_along_wall_m=0.22,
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
    if not mirror_x:
        return openings
    return [reflect_opening(op, by_id[op.room_id]) for op in openings]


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
) -> SiteProgramSelection:
    key = pilot.archetype_id
    cfg = load_reference_catalog()[key]["inferred_engineering_defaults"]
    if key != MUJI or counts != (
        1,
        cfg["bedrooms"],
        cfg["bathrooms"],
        cfg["parking_count"],
    ):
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
    # Template limits come from the actual bay, room and corridor spans below.
    # They are preliminary design constraints, not statutory dimensions.
    bay = cfg["carport_clear_m"]
    px = round(bay["width"] + 0.3, 4)
    py = round(bay["depth"] + 0.3, 4)
    w, d = round(width - wall_m, 4), round(depth - wall_m, 4)
    if (
        width > box["width"]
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
    wet, hall = 8.2, 7.0
    mid = w - 3.3
    split = w - 3.6
    spans = [
        ("PARK-01", 0.0, 0.0, px, py),
        ("LIV-01", px, 0.6, mid, 4.0),
        ("DIN-01", px, 4.0, mid, hall),
        ("BED-01", mid, 0.0, w, 3.5),
        ("BED-02", mid, 3.5, w, hall),
        ("HALL-01", px, hall, w, wet),
        ("KIT-01", px, wet, split - 1.25, d),
        ("UTL-01", split - 1.25, wet, split, d),
        ("BATH-01", split, wet, w - 1.8, d),
        ("BATH-02", w - 1.8, wet, w, d),
    ]
    fid = uuid.uuid5(uuid.NAMESPACE_URL, key + "/1")
    layout = FloorLayout(
        fid, "Ground Floor", 1, total_width=w, total_length=d, layout_variant=key
    )
    for code, x, y, right, back in spans:
        if pilot.mirror_x:
            x, right = reflect_span(w, x, right)
        row = rows[code]
        a, b = round(right - x, 4), round(back - y, 4)
        row.update(
            width_m=a,
            length_m=b,
            dimension_rule=key,
            dimension_source="standard_preliminary",
        )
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
    return SiteProgramSelection(
        [list(rows.values())],
        (layout,),
        key,
        f"Measured preliminary plan {width:g} x {depth:g} m, mirror_x={pilot.mirror_x}",
    )
