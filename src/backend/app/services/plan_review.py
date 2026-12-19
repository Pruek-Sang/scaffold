"""Measure the plan of one calculated run: door swings, furniture, corridors and moved openings."""

from __future__ import annotations

from typing import Any

from app.services.bounded_relayout import THAI_MIN_CORRIDOR_CLEAR_WIDTH_M
from app.services.electrical_placement_model import _room_door_sweeps

# A shared edge is contact, not a collision.
CONTACT_AREA_MM2 = 100.0
OPENING_FIELDS = ("position_along_wall_m", "width_m", "height_m", "sill_height_m")


def opening_positions(geometry: dict[str, Any]) -> list[tuple[str, ...]]:
    """Describe each opening by its wall, size and swing, without row or room IDs."""
    walls = {str(wall["id"]): wall for wall in geometry["walls"]}
    floors = {str(floor["id"]): str(floor["floor_number"]) for floor in geometry["floors"]}
    rows = []
    for opening in geometry["openings"]:
        wall = walls[str(opening["wall_segment_id"])]
        values = [wall[key] for key in ("start_x_m", "start_y_m", "end_x_m", "end_y_m")]
        values += [opening.get(key) for key in OPENING_FIELDS]
        rows.append((
            floors[str(wall["floor_id"])], str(opening["opening_type"]), str(opening.get("opening_subtype")),
            str(opening.get("swing_direction")), str(opening.get("swing_side")),
            *("" if value is None else f"{float(value):.4f}" for value in values),
        ))
    return sorted(rows)


def door_swing_problems(geometry: dict[str, Any], furniture: list[dict[str, Any]]) -> list[str]:
    """Name every wall or piece of furniture inside the swing of a door on its own floor."""
    from shapely.geometry import LineString, box

    walls = geometry["walls"]
    by_id = {str(wall["id"]): wall for wall in walls}

    def axis(wall: dict[str, Any]) -> LineString:
        return LineString([
            (float(wall["start_x_m"]) * 1000, float(wall["start_y_m"]) * 1000),
            (float(wall["end_x_m"]) * 1000, float(wall["end_y_m"]) * 1000),
        ])

    problems = []
    for door in geometry["openings"]:
        if door["opening_type"] != "door":
            continue
        host = by_id[str(door["wall_segment_id"])]
        sweeps = _room_door_sweeps([host], [door])
        if not sweeps:
            continue
        sweep = next(iter(sweeps.values()))[0]
        line = axis(host).buffer(10)
        for wall in walls:
            # The two rooms of a door hold the same wall, so the twin of the host is the host.
            if wall["floor_id"] != host["floor_id"] or line.intersection(axis(wall)).length > 50:
                continue
            body = axis(wall).buffer(float(wall.get("thickness_m") or 0.15) * 500, cap_style="flat")
            if sweep.intersection(body).area > CONTACT_AREA_MM2:
                problems.append(f"Door {door['id']} opens into wall {wall['id']}")
        for piece in furniture:
            if str(piece["floor_id"]) != str(host["floor_id"]):
                continue
            x, y = piece["x_m"] * 1000, piece["y_m"] * 1000
            shape = box(x, y, x + piece["width_m"] * 1000, y + piece["depth_m"] * 1000)
            if sweep.intersection(shape).area > CONTACT_AREA_MM2:
                problems.append(f"Door {door['id']} opens into {piece['name']}")
    return problems


def corridor_problems(spaces: list[dict[str, Any]], wall_thickness_m: float = 0.15,
                      walls: list[dict[str, Any]] | None = None) -> list[str]:
    """Name every corridor that a person cannot walk at the minimum clear width."""
    from shapely.geometry import Polygon

    problems = []
    for space in spaces:
        if space["room_type"] != "hallway":
            continue
        from shapely.geometry import LineString

        axis = Polygon(space["polygon_m"])
        hosts = [w for w in walls or [] if space.get("id") and str(w.get("room_id")) == str(space["id"])]
        if hosts:
            clear = axis
            for wall in hosts:
                segment = LineString([(float(wall[f"{k}_x_m"]), float(wall[f"{k}_y_m"])) for k in ("start", "end")])
                clear = clear.difference(segment.buffer(float(wall["thickness_m"]) / 2, cap_style="square"))
        else:
            clear = axis.buffer(-wall_thickness_m / 2, join_style="mitre")
        # For a rectangular hall use the exact clear span even at the limit.
        bounds = clear.minimum_rotated_rectangle
        if clear.is_empty or clear.geom_type != "Polygon":
            narrow = True
        elif abs(bounds.area - clear.area) < 1e-9:
            corners = list(bounds.exterior.coords)
            import math
            narrow = min(math.dist(a, b) for a, b in zip(corners, corners[1:])) + 1e-9 < THAI_MIN_CORRIDOR_CLEAR_WIDTH_M
        else:
            path = clear.buffer(-THAI_MIN_CORRIDOR_CLEAR_WIDTH_M / 2 + 1e-7, join_style="mitre")
            narrow = path.is_empty or path.geom_type != "Polygon"
        if narrow:
            problems.append(f"{space['code']} is narrower than {THAI_MIN_CORRIDOR_CLEAR_WIDTH_M:.2f} m clear")
    return problems


def plan_problems(
    geometry: dict[str, Any], scene: dict[str, Any], source: dict[str, Any] | None = None,
) -> list[str]:
    problems = [*door_swing_problems(geometry, scene["furniture"]), *corridor_problems(scene["spaces"], walls=geometry["walls"])]
    if source is not None:
        before, after = opening_positions(source), opening_positions(geometry)
        if before != after:
            changed = len(set(before) ^ set(after))
            problems.append(f"{changed} opening positions, sizes or swings changed without a request")
    return problems
