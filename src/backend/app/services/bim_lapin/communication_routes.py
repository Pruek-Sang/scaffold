"""Internet, television, WiFi and camera points for the BIM consumers. WCS metres only."""
from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import pairwise
from typing import Any

CONDUIT_MM = 20  # Nominal metric size of the 1/2 in uPVC conduit in the layout.
DROP_MM = 5  # Nominal size of the drawn provider line. The provider chooses the cable.
ROAD = "ROAD"


def bind_communication(scene: dict[str, Any], layout: Mapping[str, Any] | None) -> None:
    """Add the rack, the points and their draft conduits of a Run. A gap stays in the documents."""
    rack = (layout or {}).get("rack")
    if not layout or not rack:
        return
    run_id = scene["lineage"]["design_run_id"]
    if layout["run_id"] != run_id:
        raise ValueError("Communication points belong to another run")
    levels = {floor["id"]: float(floor["elevation_m"]) for floor in scene["storeys"]}
    rooms = {room["room_id"]: room["floor_id"] for room in scene["spaces"] if "room_id" in room}
    points: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    for row in [{**rack, "kind": "rack"}, *layout["points"]]:
        mark, floor = row["mark"], row["floor_id"]
        if rooms.get(row["room_id"]) != floor or floor not in levels:
            raise ValueError(f"Communication point {mark} does not belong to this house")
        spot = [float(row["x_m"]), float(row["y_m"]), round(levels[floor] + float(row["height_m"]), 4)]
        if not all(math.isfinite(value) for value in spot):
            raise ValueError(f"Invalid place of {mark}")
        common = {"design_run_id": run_id, "status": "PRELIMINARY", "floor_id": floor}
        points.append({**common, "id": mark, "kind": row["kind"], "room_id": row["room_id"],
                       "x_m": spot[0], "y_m": spot[1], "z_m": spot[2]})
        if row["kind"] == "rack" or not row["path"]:
            continue
        path = [[float(value) for value in point] for point in row["path"]]
        start = [points[0][key] for key in ("x_m", "y_m", "z_m")]
        if (math.dist(path[0], start) > 1e-3 or math.dist(path[-1], spot) > 1e-3
                or abs(math.fsum(math.dist(a, b) for a, b in pairwise(path)) - row["length_m"]) > 0.0006):
            raise ValueError(f"Invalid conduit of {mark}")
        routes.append({**common, "id": f"{mark}:CD", "point_id": mark, "system": row["kind"], "points": path,
                       "from": rack["mark"], "to": mark, "dn_mm": CONDUIT_MM, "length_m": row["length_m"],
                       "cables": row["cables"], "basis": "draft_ceiling_axis"})
        if drop := row.get("drop"):
            line = [[float(value) for value in point] for point in drop["path"]]
            if len(line) != 2 or math.dist(line[1], spot) > 1e-3 or abs(math.dist(*line) - drop["length_m"]) > 0.0006:
                raise ValueError(f"Invalid provider line of {mark}")
            routes.append({**common, "id": f"{mark}:DROP", "point_id": mark, "system": row["kind"], "points": line,
                           "from": ROAD, "to": mark, "dn_mm": DROP_MM, "length_m": drop["length_m"], "cables": 0,
                           "basis": "provider_line_from_lot_boundary"})
    if len({point["id"] for point in points}) != len(points):
        raise ValueError("Repeated communication mark")
    scene.update(communication_points=points, communication_routes=routes)
