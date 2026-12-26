"""Outdoor units and their pipes for the BIM consumers. WCS metres only."""
from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import pairwise
from typing import Any

PIPES = (("refrigerant", "RF", "gas_mm"), ("condensate", "CD", "nominal_mm"))


def bind_cooling(scene: dict[str, Any], layout: Mapping[str, Any] | None) -> None:
    """Add the placed outdoor units of a Run. A unit without a place stays in the documents as a gap."""
    placed = [unit for unit in (layout or {}).get("units") or [] if unit["status"] == "derived_preliminary"]
    if not placed:
        return
    run_id = scene["lineage"]["design_run_id"]
    storeys = {floor["id"]: floor for floor in scene["storeys"]}
    rooms = {room["room_id"]: room["floor_id"] for room in scene["spaces"] if "room_id" in room}
    units: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    for unit in placed:
        mark, room = unit["mark"], unit["room_id"]
        width, _depth, height = (float(size) / 1000 for size in unit["size_mm"])
        if room not in rooms or unit["floor_id"] not in storeys or min(width, height) <= 0:
            raise ValueError(f"Outdoor unit {mark} does not belong to this house")
        common = {"design_run_id": run_id, "status": "PRELIMINARY"}
        units.append({
            **common, "id": mark, "model": unit["model"], "room_id": room, "floor_id": unit["floor_id"],
            "x_m": unit["x_m"], "y_m": unit["y_m"], "z_m": unit["z_m"], "height_m": height,
            "footprint_m": [list(point) for point in unit["footprint"]],
        })
        for system, code, size in PIPES:
            pipe = unit[system]
            points = [[float(value) for value in point] for point in pipe["points"]]
            lengths = [math.dist(a, b) for a, b in pairwise(points)]
            if (not lengths or not all(0 < length < math.inf for length in lengths)
                    or abs(math.fsum(lengths) - pipe["length_m"]) > 0.0006 or pipe[size] <= 0):
                raise ValueError(f"Invalid {system} pipe of {mark}")
            routes.append({
                **common, "id": f"{mark}:{code}", "unit_id": mark, "system": system, "points": points,
                "from": mark.replace("CU", "AC", 1), "to": mark if system == "refrigerant" else "จุดระบายน้ำทิ้งแอร์",
                "dn_mm": pipe[size], "length_m": pipe["length_m"], "floor_id": rooms[room],
                "basis": "source_xyz_centerline",
                **({"liquid_mm": pipe["liquid_mm"]} if system == "refrigerant" else {}),
            })
    if len({unit["id"] for unit in units}) != len(units):
        raise ValueError("Repeated outdoor unit mark")
    scene.update(cooling_units=units, cooling_routes=routes)
