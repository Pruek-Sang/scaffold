"""Preliminary exhaust fans of one Run: how many, which circuit, and where on the wall.

Everything is read from the rooms, walls and openings of the Run, so a room swap moves the fans with
the rooms. Nothing here depends on the name of a house. A room that cannot be solved keeps a reason.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.services.calculators.wall_span_ledger import free_wall_intervals

XY = tuple[float, float]
LOAD_TYPE = "ventilation_fan"
FAN_ROOMS = frozenset({"bathroom", "toilet", "wc", "kitchen"})
FAN: dict[str, Any] = {
    "model": "FV-20AL106", "brand": "Panasonic", "airflow_m3h": 546.0, "power_w": 27.0, "noise_db": 37.5,
    "size_mm": {"width": 300, "height": 240, "depth": 310}, "mass_kg": 2.2,
    "source": "https://www.homepro.co.th/p/1247491", "retrieved_at": "2026-12-26",
}
# Draft assumptions. The maker's free air figure drops once the fan works against a wall cap.
AIRFLOW_FACTOR = 0.80
TOP_GAP_M = 0.15
SIDE_GAP_M = 0.10
# The device symbols of the plans stand this far from the wall axis.
WALL_OFFSET_M = 0.165
STEP_M = 0.10
OPEN_ROOMS = frozenset({"parking", "carport", "terrace", "porch", "balcony"})
# Outlets and switches stand far below a fan. Only their conduit drops share its wall, so half the fan
# and a small gap keep them apart in plan.
LOW_DEVICES = frozenset({"receptacle", "switch"})
DROP_GAP_M = FAN["size_mm"]["width"] / 2000 + 0.03


class FanInputMissing(ValueError):
    """The Run lacks an input that this draft must not guess."""


def stair_outlines(geometry: Mapping[str, Any], floor_number: int) -> list[list[XY]]:
    """Plan of every stair that passes a floor. A stair is indoors but is not listed as a room."""
    ground = min(int(f["floor_number"]) for f in geometry["floors"])
    shapes = []
    for shaft in (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []:
        low, high = shaft.get("bottom_floor_number"), shaft.get("top_floor_number")
        if (ground if low is None else int(low)) <= floor_number <= (floor_number if high is None else int(high)):
            x, y = float(shaft["x_m"]), float(shaft["y_m"])
            u, v = x + float(shaft["width_m"]), y + float(shaft["length_m"])
            shapes.append([(x, y), (u, y), (u, v), (x, v)])
    return shapes


def fan_rows(review: Mapping[str, Any], geometry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Fans of every bathroom and kitchen, sized only from the airflow of the room ventilation review.

    A room on hold for its window area also gets a fan, because the review could not prove that its
    windows are enough. The row keeps the hold. A room proven to have enough open area gets none.
    """
    floors = {f["id"]: int(f["floor_number"]) for f in geometry["floors"]}
    names = {str(r["id"]): r["name"] for r in geometry["rooms"]}
    rows = []
    for room in review["rooms"]:
        if room["room_type"] not in FAN_ROOMS or room["status"] == "NATURAL":
            continue
        room_id = str(room["room_id"])
        required = room.get("min_flow_m3_h") or room.get("if_mechanical_m3_h")
        if not required:
            raise FanInputMissing(f"EXHAUST_FAN_AIRFLOW_MISSING: {room.get('room_code') or room_id}")
        count = math.ceil(required / (FAN["airflow_m3h"] * AIRFLOW_FACTOR) - 1e-9)
        rows.append({
            "room_id": room_id, "room_name": names[room_id], "floor_id": room["floor_id"],
            "floor_number": floors[room["floor_id"]], "review_status": room["status"], "review_reason": room["reason"],
            "required_m3h": required, "ceiling_height_mm": room.get("height_mm"), "fan": FAN["model"], "fan_count": count,
            "provided_m3h": round(count * FAN["airflow_m3h"] * AIRFLOW_FACTOR, 1), "power_w": FAN["power_w"],
            "source": FAN["source"], "status": "PRELIMINARY", "installation_verified": False,
        })
    return sorted(rows, key=lambda r: (r["floor_number"], str(r["room_name"]), r["room_id"]))


def fan_loads(rows: Iterable[Mapping[str, Any]], power_factor: float) -> list[dict[str, Any]]:
    """One fan circuit on each floor, in the form the load schedule reads."""
    by_floor: dict[int, dict[str, int]] = {}
    for row in rows:
        by_floor.setdefault(int(row["floor_number"]), {})[str(row["room_id"])] = int(row["fan_count"])
    return [{
        "name": f"Ventilation Fans Floor {floor}", "type": LOAD_TYPE, "quantity": sum(counts.values()),
        "power_w": FAN["power_w"], "connected_load_va": FAN["power_w"] / power_factor, "demand_factor": 1.0,
        "floor_number": floor, "room_ids": list(counts), "device_counts_by_room": counts, "requires_rcd": True,
        "source_status": "calculated",
        "source_ref": {"source_table": "bim.calc_results", "source_field": "hvac.exhaust_fans",
                       "model": FAN["model"]},
    } for floor, counts in sorted(by_floor.items())]


def uncovered_rooms(review: Mapping[str, Any], rows: Iterable[Mapping[str, Any]]) -> list[str]:
    """Rooms whose final airflow needs more than the fans already in the circuits."""
    provided = {str(row["room_id"]): float(row["provided_m3h"]) for row in rows}
    return [str(room.get("room_code") or room["room_id"]) for room in review["rooms"]
            if room["room_type"] in FAN_ROOMS and room["status"] != "NATURAL"
            and not 0 < (room.get("min_flow_m3_h") or room.get("if_mechanical_m3_h") or 0)
            <= provided.get(str(room["room_id"]), 0.0) + 1e-6]


def mounting_height(ceiling_m: float) -> float:
    """Centre of the fan above the finished floor."""
    return float(round(ceiling_m - TOP_GAP_M - FAN["size_mm"]["height"] / 2000, 3))


def fan_spots(
    room_id: str, outline: Sequence[XY], walls: Iterable[Mapping[str, Any]],
    openings: Iterable[Mapping[str, Any]], columns: Sequence[XY], ceiling_m: float | None,
    enclosed: Iterable[Sequence[XY]] = (),
) -> list[tuple[XY, dict[str, Any]]]:
    """Places on the outside walls of a room, best first.

    `enclosed` holds the outlines of the other indoor rooms of the floor, because a wall can be shared
    along part of its length. A place above a window is used only when no clear stretch is left.
    """
    from shapely.geometry import LineString, Point, Polygon

    room = Polygon(outline)
    others = [Polygon(points) for points in enclosed]
    openings = list(openings)
    bottom = None if ceiling_m is None else mounting_height(ceiling_m) - FAN["size_mm"]["height"] / 2000
    half = FAN["size_mm"]["width"] / 2000 + SIDE_GAP_M
    own = {str(wall["id"]): wall for wall in walls if str(wall.get("room_id")) == room_id}
    axes = {key: _axis(wall) for key, wall in own.items()}
    doors = []
    for opening in openings:
        host = str(opening.get("wall_segment_id") or "")
        if host in axes and opening.get("opening_type") != "window":
            (x, y), (ux, uy), _length = axes[host]
            at = float(opening["position_along_wall_m"]) + float(opening["width_m"]) / 2
            doors.append((x + ux * at, y + uy * at))
    found: list[tuple[tuple[Any, ...], XY, dict[str, Any]]] = []
    for key, wall in own.items():
        if wall.get("is_exterior") is not True or wall.get("adjacent_wall_segment_id"):
            continue
        (x0, y0), (ux, uy), length = axes[key]
        side = 1.0 if room.covers(Point(x0 + ux * length / 2 - uy * 0.05, y0 + uy * length / 2 + ux * 0.05)) else -1.0
        nx, ny = -uy * side, ux * side
        line = LineString([(x0, y0), (x0 + ux * length, y0 + uy * length)])
        blocked: list[tuple[float, float]] = []
        cut: list[tuple[float, float]] = []
        for opening in openings:
            if str(opening.get("wall_segment_id") or "") != key:
                continue
            low = float(opening["position_along_wall_m"])
            span = (low, low + float(opening["width_m"]))
            cut.append(span)
            head = float(opening.get("sill_height_m") or 0) + float(opening.get("height_m") or 0)
            if bottom is None or head + SIDE_GAP_M > bottom + 1e-6:
                blocked.append(span)
        for point in columns:
            if line.distance(Point(point)) <= 0.23:
                at = float(line.project(Point(point)))
                blocked.append((at - 0.15, at + 0.15))
        # Half a wall stands inside each end of the axis.
        edge = half + float(wall.get("thickness_m") or 0.15) / 2
        for low, high in free_wall_intervals(length, blocked, edge_clearance_m=edge):
            steps = int((high - low) / STEP_M + 1e-6)
            for index in range(steps + 1):
                # Steps share the free span evenly, so a mirrored wall gives mirrored places.
                at = (low + high) / 2 + (index - steps / 2) * STEP_M
                x, y = x0 + ux * at, y0 + uy * at
                if any(shape.covers(Point(x - nx * 0.5, y - ny * 0.5)) for shape in others):
                    continue
                above = any(a - half < at < b + half for a, b in cut)
                far = min((math.dist((x, y), door) for door in doors), default=0.0)
                point = (round(x + nx * WALL_OFFSET_M, 4), round(y + ny * WALL_OFFSET_M, 4))
                found.append(((above, -round(far, 3), point), point, {
                    "host_wall_segment_id": key, "position_along_wall_m": round(at, 4),
                    "wall_inward_normal_xy": [round(nx, 6), round(ny, 6)],
                    "host_wall_status": "derived_preliminary_host", "above_opening": above,
                }))
    return [(point, props) for _rank, point, props in sorted(found, key=lambda item: item[0])]


def clear_spots(
    places: Iterable[tuple[XY, dict[str, Any]]], others: Iterable[XY], low: Iterable[XY], separation_m: float,
) -> list[tuple[XY, dict[str, Any]]]:
    """Places clear of the equipment in the room and of the conduit drops to its outlets and switches.

    A crowded wall still takes the fan. The drops then need the check that the note of the fan asks for.
    """
    others, low = list(others), list(low)
    beside = [row for row in places if all(math.dist(row[0], other) >= separation_m for other in others)]
    return [row for row in beside if all(math.dist(row[0], other) >= DROP_GAP_M for other in low)] or beside


def _axis(wall: Mapping[str, Any]) -> tuple[XY, XY, float]:
    start = float(wall["start_x_m"]), float(wall["start_y_m"])
    dx, dy = float(wall["end_x_m"]) - start[0], float(wall["end_y_m"]) - start[1]
    length = math.hypot(dx, dy)
    if length <= 0:
        raise FanInputMissing(f"EXHAUST_FAN_WALL_INVALID: {wall['id']}")
    return start, (dx / length, dy / length), length
