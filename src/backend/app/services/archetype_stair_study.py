"""Shared U stair for plan studies. Landing passages come from the actual solver surfaces."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.services.calculators.stair_access import derive_stair_access_openings
from app.services.calculators.stair_geometry import (
    DEFAULT_GUARD_INTRUSION_ALLOWANCE_MM,
    DEFAULT_GUARD_POST_SETBACK_MM,
    solve_u_stair,
)
from app.services.pilot_layout import reject

# Draft design assumptions only. The framing and headroom checks need a full design run.
LEVEL_MM = 3150
FRAMING_MM = 100
SHAFT_WIDTH_MM = 4230
SHAFT_DEPTH_MM = 2500


def study_stair(
    *, archetype_id: str, width_mm: int, wall_mm: int, front_mm: int,
    mirror: bool, floor_number: int, rooms: list[SimpleNamespace],
    walls: list[SimpleNamespace], openings: list[SimpleNamespace],
) -> tuple[SimpleNamespace, dict[str, Any]]:
    """Reserve the same edge shaft on both floors and bind one public hall per landing."""
    x = width_mm - wall_mm / 2 - SHAFT_WIDTH_MM if mirror else wall_mm / 2
    y = front_mm + wall_mm / 2
    name = f"study/{archetype_id}/{mirror}"
    ids = {i: str(uuid5(NAMESPACE_URL, f"{name}/{i}")) for i in (1, 2)}
    floor_id = ids[floor_number]
    room_ids = {r.id: str(uuid5(NAMESPACE_URL, f"{floor_id}/{r.id}")) for r in rooms}
    halls = [room.id for room in rooms if room.room_type == "hallway"]
    if len(halls) != 1:
        raise reject("A single hall must connect to each stair landing.")
    host = halls[0]
    try:
        geometry = solve_u_stair(
            bottom_level_mm=0, top_level_mm=LEVEL_MM, origin_x_mm=x, origin_y_mm=y, rotation_deg=90,
            mirror_x=mirror, default_framing_allowance_mm=FRAMING_MM,
            default_guard_allowance_mm=DEFAULT_GUARD_INTRUSION_ALLOWANCE_MM,
            default_guard_post_setback_mm=DEFAULT_GUARD_POST_SETBACK_MM,
            available_width_mm=SHAFT_WIDTH_MM, available_length_mm=SHAFT_DEPTH_MM,
        )
        if geometry["reservation_mm"] != {"x": x, "y": y, "width": SHAFT_WIDTH_MM, "length": SHAFT_DEPTH_MM}:
            raise reject("Stair solver and floor reservations differ.")
        shaft = SimpleNamespace(
            id=str(uuid5(NAMESPACE_URL, name)), x_m=x / 1000, y_m=y / 1000,
            width_m=SHAFT_WIDTH_MM / 1000, length_m=SHAFT_DEPTH_MM / 1000,
            bottom_floor_number=1, top_floor_number=2,
            properties={"stair_geometry": geometry,
                        "input_provenance": {"bottom_floor_id": ids[1], "top_floor_id": ids[2]}},
        )
        passages, reserved = derive_stair_access_openings(
            floor_id=floor_id, floor_number=floor_number, level_z_mm=(floor_number - 1) * LEVEL_MM,
            access_room_id=room_ids[host],
            rooms=[{"id": room_ids[r.id], "room_type": r.room_type} for r in rooms],
            walls=[{
                "id": w.id, "room_id": room_ids[w.room_id], "floor_id": floor_id,
                "segment_order": int(w.id.split("/")[-1]), "height_mm": w.height_m * 1000,
                "start_x_mm": w.start_x_m * 1000, "start_y_mm": w.start_y_m * 1000,
                "end_x_mm": w.end_x_m * 1000, "end_y_mm": w.end_y_m * 1000,
            } for w in walls],
            shafts=[{
                "id": shaft.id, "bottom_floor_number": 1, "top_floor_number": 2,
                "x_mm": x, "y_mm": y, "width_mm": SHAFT_WIDTH_MM, "length_mm": SHAFT_DEPTH_MM,
                "properties": shaft.properties,
            }],
        )
    except ValueError as exc:
        raise reject("Cannot match the draft stair to both landing passages.") from exc
    if len(passages) != 1:
        raise reject("Missing or ambiguous landing access.")
    for cut in openings:
        start = cut.position_along_wall_m * 1000
        end = start + cut.width_m * 1000
        if any(min(end, high) - max(start, low) > 0.001
               for low, high in reserved.get(cut.wall_segment_id, [])):
            raise reject("A door or window faces the reserved stair zone.", room=cut.room_id)
    passage = passages[0]
    openings.append(SimpleNamespace(
        id="stair-access", room_id=host, wall_segment_id=passage.host_wall_id,
        opening_type="opening", opening_subtype="stair_passage", connects_to_room_id=None,
        position_along_wall_m=passage.position_along_wall_mm / 1000,
        width_m=passage.width_mm / 1000, height_m=passage.height_mm / 1000, sill_height_m=0.0,
    ))
    # The exposed edge has no room on its outside. Give the enclosure to
    # the public hall as in brief_materialization, without double-counting.
    edge = (x + SHAFT_WIDTH_MM if mirror else x) / 1000
    walls.append(SimpleNamespace(
        id=f"{host}/11", room_id=host, start_x_m=edge, end_x_m=edge,
        start_y_m=y / 1000, end_y_m=(y + SHAFT_DEPTH_MM) / 1000,
        thickness_m=wall_mm / 1000, height_m=2.8, wall_type_code="stairwell_exterior_enclosure",
    ))
    return shaft, {
        "level_mm": LEVEL_MM,
        "riser_count": geometry["riser_count"],
        "rise_mm": geometry["rise_mm"],
        "going_mm": geometry["net_going_mm"],
        "headroom": geometry["headroom"]["status"],
        "access_width_mm": passage.width_mm,
        "treads_m": [
            [[px / 1000, py / 1000] for px, py, _ in tread["vertices_mm"]]
            for flight in geometry["flights"] for tread in flight["treads"]
        ],
    }
