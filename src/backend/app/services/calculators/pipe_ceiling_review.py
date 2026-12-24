"""Advisory for upper-storey sanitary branches crossing a lower room interior."""

from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.services.calculators.clearance_geometry import ceiling_room_geometry, room_obstructions
from app.services.calculators.pipe_dimensions import pipe_size
from app.services.calculators.terrace_deck import wall_line


def pipe_ceiling_review(
    geometry: dict[str, Any], finishes: list[dict[str, Any]], axes: list[dict[str, Any]],
    source_pipe_ids: set[str], *, floor_number: int = 1,
) -> list[dict[str, Any]]:
    """Keep the lowest observed pipe body per room and branch. No hits do not certify clearance.

    Only screen the interiors of modeled ceiling regions. Perimeters, vertical stacks,
    fittings, hangers and shaft enclosures need separate coordination.
    """
    floors = [f for f in geometry.get("floors", []) if f["floor_number"] == floor_number]
    if not source_pipe_ids or not finishes or len(floors) != 1:
        return []
    floor_id = floors[0]["id"]
    walls = [w for w in geometry.get("walls", []) if w["floor_id"] == floor_id]
    if not walls or not all(w.get("thickness_m") for w in walls):
        return []
    names = {r["id"]: r["name"] for r in geometry["rooms"]}
    rooms = [ceiling_room_geometry(geometry, f) for f in finishes if f["floor_id"] == floor_id]
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for axis in axes:
        pid = axis["id"]
        if pid not in source_pipe_ids or any(None in p for p in axis["points"]):
            continue
        od = float(pipe_size(axis["material"], axis["dn_mm"]).outside_mm)
        points = [[float(v) * 1000 for v in p] for p in axis["points"]]
        # Each wall hides a pipe within its own thickness only. A thin wall must not borrow the thickest one.
        hidden = unary_union([wall_line(w).buffer(500 * float(w["thickness_m"]) + od / 2, cap_style="square") for w in walls])
        legs = [(i, a, b) for i, (a, b) in enumerate(pairwise(points)) if a[:2] != b[:2]]
        for room in rooms:
            rid = room["room_id"]
            for region in room["regions"]:
                footprint = Polygon(region["polygon_mm"], region["holes_mm"])
                inner = footprint.difference(hidden)
                for part in getattr(inner, "geoms", [inner]):
                    if part.is_empty or not isinstance(part, Polygon):
                        continue
                    area = {**region, "polygon_mm": list(part.exterior.coords)[:-1],
                            "holes_mm": [list(ring.coords)[:-1] for ring in part.interiors]}
                    bodies = [
                        {"id": str(i), "run_id": room["run_id"], "kind": "pipe",
                         "axis_mm": [a, b], "outer_diameter_mm": od}
                        for i, a, b in legs if LineString([a[:2], b[:2]]).crosses(part)
                        or part.contains(LineString([a[:2], b[:2]]))
                    ]
                    for hit in room_obstructions({**room, "regions": [area]}, bodies):
                        level = region["floor_z_mm"]
                        bottom = hit["xyz_mm"][2] - level
                        old = best.get((rid, pid))
                        if old is None or bottom < old["underside_mm"]:
                            best[rid, pid] = {
                                "run_id": room["run_id"], "room_id": rid, "room_name": names[rid],
                                "pipe_id": pid, "leg_index": int(hit["obstacle_id"]),
                                "region_id": region["id"], "underside_mm": bottom,
                                "board_mm": region["ceiling_z_mm"] - level,
                                "below_ceiling_mm": hit["below_ceiling_mm"],
                            }
    return sorted(best.values(), key=lambda h: (h["room_name"], h["pipe_id"]))
