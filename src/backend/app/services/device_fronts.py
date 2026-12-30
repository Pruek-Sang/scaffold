"""Free wall in front of the switches, outlets, exhaust fans and shower heaters of one Run, so that no water pipe stands there.

The devices are placed before the pipes, and the conduits are routed around the pipes afterwards. A pipe
down a wall therefore moves aside for a device. Where no other path exists the pipe stays and is named.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import TYPE_CHECKING, Any

from shapely.geometry import Polygon

from app.services.calculators.clearance_geometry import PRELIMINARY_PLATE_MM
from app.services.exhaust_fans import FAN, WALL_OFFSET_M

# The 3D package imports the pipe design, which imports this module, so it is read inside the functions.
if TYPE_CHECKING:
    from app.services.bim_lapin.pipe_route_review import _Prism

# Draft clearances of this program, not a quoted standard: a margin for a hand around the plate or the
# grille, and the free depth in front of the wall face. For a fan it is the depth of its body and the same margin,
# because the maker does not state how much of the body stands in the room.
HAND_M = 0.04
WALL_HALF_M = 0.075


def _space(size: Mapping[str, Any], wide: str, tall: str, depth: float) -> tuple[float, float, float]:
    """Half width, half height and depth from the wall axis."""
    return float(size[wide]) / 2000 + HAND_M, float(size[tall]) / 2000 + HAND_M, WALL_HALF_M + depth


_PLATE = _space(PRELIMINARY_PLATE_MM, "width_mm", "height_mm", 0.30)
# A shower heater hangs beside the pipes of its shower. It keeps the width of a plate at its anchor and the
# conduit above it, up to the ceiling. This is not the size of its body, which the manual in use does not give here.
_HEATER = (_PLATE[0], _PLATE[1], WALL_HALF_M + 0.15, 1.40)
SPACES_M: dict[str, tuple[float, ...]] = {
    "water_heater": _HEATER,
    "switch": _PLATE, "receptacle": _PLATE,
    "ventilation_fan": _space(FAN["size_mm"], "width", "height", FAN["size_mm"]["depth"] / 1000 + HAND_M),
}


def device_fronts(
    devices: Iterable[Any], room_floors: Mapping[str, str], levels: Mapping[str, float],
) -> list[dict[str, Any]]:
    """One box for each device with a known wall, side and height. The others keep no space."""
    rows = []
    for device in devices:
        space = SPACES_M.get(device.device_type)
        normal = device.properties.get("wall_inward_normal_xy")
        height = device.properties.get("mounting_height_m")
        floor = room_floors.get(str(device.room_id)) if device.room_id is not None else device.floor_id
        if space is None or not normal or height is None or str(floor) not in levels:
            continue
        nx, ny = (float(v) for v in normal)
        length = math.hypot(nx, ny)
        if length < 1e-9:
            continue
        nx, ny = nx / length, ny / length
        half, tall, deep, *above = space
        z = levels[str(floor)] + float(height)
        rows.append({
            "id": str(device.id), "label": device.label, "type": device.device_type,
            "polygon_m": [[device.x_m + a * nx - b * ny, device.y_m + a * ny + b * nx]
                          for a, b in ((-WALL_OFFSET_M, -half), (deep - WALL_OFFSET_M, -half),
                                       (deep - WALL_OFFSET_M, half), (-WALL_OFFSET_M, half))],
            "z_bottom_m": z - tall, "z_top_m": z + (above[0] if above else tall),
        })
    return rows


def front_bodies(rows: Iterable[Mapping[str, Any]]) -> list[_Prism]:
    from app.services.bim_lapin.pipe_route_review import _Prism

    return [_Prism("device_fronts", row["id"], Polygon(row["polygon_m"]), row["z_bottom_m"], row["z_top_m"]) for row in rows]


def pipes_in_front(axes: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Pipes that still enter the kept space of a device."""
    from app.services.bim_lapin.pipe_route_review import body_distance

    found = []
    for row, body in zip(rows, front_bodies(rows), strict=True):
        for pipe in axes:
            legs = [(a, b) for a, b in pairwise(tuple(p) for p in pipe["points"]) if a != b]
            gap = min((body_distance(a, b, body)[0] for a, b in legs), default=math.inf)
            if gap < float(pipe["outside_mm"]) / 2000 - 1e-6:
                found.append({"pipe_id": pipe["id"], "device_id": row["id"], "label": row["label"]})
    return found
