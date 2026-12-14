"""Area reconciliation from persisted wall axes and apertures (metres, square metres)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import combinations
from typing import Any

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.services.calculators.opening_layout import (
    evaluate_public_circulation_connections,
)
from app.services.pilot_layout import reject

EPS = 1e-7
CATEGORIES = {
    "parking": "carport",
    "balcony": "terrace",
    "terrace": "terrace",
    "courtyard": "courtyard",
    "void": "void",
    "stair": "stairs",
    "stairs": "stairs",
}


def _point(x: Any, y: Any) -> tuple[float, float]:
    if not all(math.isfinite(float(v)) for v in (x, y)):
        raise reject("Non-finite pilot vertex.")
    return float(x), float(y)


def measure_pilot_floor(
    floor: Any,
    rooms: Sequence[Any],
    vertices: Sequence[Any],
    walls: Sequence[Any],
    openings: Sequence[Any],
) -> dict[str, Any]:
    rooms = sorted(rooms, key=lambda r: r.room_code)
    codes = {r.id: r.room_code for r in rooms}
    if not rooms or len(codes) != len(rooms) or len(set(codes.values())) != len(rooms):
        raise reject("Missing or duplicate room identifiers.")
    axes = {}
    for room in rooms:
        ordered = sorted(
            (v for v in vertices if v.room_id == room.id), key=lambda v: v.vertex_order
        )
        points = [_point(v.x_m, v.y_m) for v in ordered]
        if len(set(points)) < 3 or len(set(v.vertex_order for v in ordered)) != len(
            points
        ):
            raise reject(
                "Missing or duplicated boundary vertices.", room=room.room_code
            )
        shape = Polygon(points)
        if not shape.is_valid or shape.area <= EPS:
            raise reject("Invalid room boundary.", room=room.room_code)
        axes[room.id] = shape
    neighbors: list[dict[str, Any]] = []
    for a, b in combinations(axes, 2):
        if axes[a].intersection(axes[b]).area > EPS:
            raise reject("Room polygons overlap.", rooms=[codes[a], codes[b]])
        shared = axes[a].boundary.intersection(axes[b].boundary).length
        if shared > EPS:
            neighbors.append(
                dict(rooms=[codes[a], codes[b]], length_m=round(shared, 6))
            )
    lines = {}
    bands = []
    for wall in walls:
        axis = LineString(
            [_point(wall.start_x_m, wall.start_y_m), _point(wall.end_x_m, wall.end_y_m)]
        )
        half = float(wall.thickness_m) / 2
        if (
            wall.room_id not in axes
            or axis.length <= EPS
            or not math.isfinite(half)
            or half <= 0
            or axis.difference(axes[wall.room_id].boundary).length > EPS
            or wall.id in lines
        ):
            raise reject("Invalid, duplicate or unhosted wall.", wall_id=str(wall.id))
        lines[wall.id] = (axis, wall, half)
        bands.append(axis.buffer(half, cap_style=3))
    for rid, poly in axes.items():
        boundary = unary_union(
            [line for line, wall, _ in lines.values() if wall.room_id == rid]
        )
        if poly.boundary.difference(boundary).length > EPS:
            raise reject("Incomplete wall boundary.", room=codes[rid])
    wall_union = unary_union(bands)
    cuts = []
    thresholds: list[Any] = []
    connections = []
    ffl, ssl = float(floor.level_z_m), float(floor.z_top_m)
    for op in sorted(
        openings,
        key=lambda o: (
            codes.get(o.room_id, ""),
            str(o.opening_subtype),
            float(o.position_along_wall_m),
            str(o.id),
        ),
    ):
        if op.wall_segment_id not in lines:
            raise reject("Opening has no host wall.")
        axis, wall, half = lines[op.wall_segment_id]
        u, v = op.room_id, op.connects_to_room_id
        start, width = float(op.position_along_wall_m), float(op.width_m)
        sill, height = float(op.sill_height_m), float(op.height_m)
        if (
            wall.room_id != u
            or not all(math.isfinite(n) for n in (sill, height, width, start))
            or min(sill, start) < 0
            or min(height, width) <= 0
            or start + width > axis.length + EPS
            or sill + height > float(wall.height_m) + EPS
        ):
            raise reject("Opening extends beyond its host.", room=codes.get(u))
        span = LineString([axis.interpolate(start), axis.interpolate(start + width)])
        if v is not None and (
            u == v
            or v not in axes
            or span.difference(axes[v].boundary.buffer(EPS)).length > EPS
        ):
            raise reject(
                "Passage misses the connected room.", room=codes[u], other=codes.get(v)
            )
        if v is None and any(
            span.intersection(poly.boundary).length > EPS
            for rid, poly in axes.items()
            if rid != u
        ):
            raise reject("Exterior opening faces another room.", room=codes[u])
        if op.opening_type == "door" or op.opening_subtype == "cased_opening":
            if sill > EPS:
                raise reject("Raised sill on circulation path.")
            connections.append((u, v))
        if sill <= EPS:
            # Both sides of a shared band are one physical passage.
            depth = max(
                t
                for line, _, t in lines.values()
                if line.intersection(span).length > EPS
            )
            cut = span.buffer(depth, cap_style=2).intersection(wall_union)
            if any(cut.intersection(prev).area > EPS for prev in thresholds):
                raise reject("Overlapping floor openings.", room=codes[u])
            thresholds.append(cut)
        cuts.append(
            dict(
                opening_id=str(op.id),
                wall_id=str(wall.id),
                room=codes[u],
                connects_to=codes.get(v),
                subtype=op.opening_subtype,
                width_m=width,
                axis_m=[list(p) for p in span.coords],
                sill_local_m=sill,
                sill_wcs_m=round(ffl + sill, 6),
                head_wcs_m=round(ffl + sill + height, 6),
            )
        )
    circulation = evaluate_public_circulation_connections(
        {room.id: room.room_type for room in rooms},
        connections,
        floor_number=floor.floor_number,
    )
    if circulation.status != "complete":
        raise reject("The pilot has no complete public door path.")
    gross = unary_union([*axes.values(), wall_union])
    if gross.geom_type != "Polygon" or gross.interiors:
        raise reject("Unclassified hole or disconnected footprint.")
    threshold = unary_union(thresholds)
    totals = {
        "interior": 0.0,
        "carport": 0.0,
        "terrace": 0.0,
        "courtyard": 0.0,
        "void": 0.0,
        "stairs": 0.0,
        "walls": wall_union.difference(threshold).area,
        "thresholds": threshold.area,
    }
    rows = []
    for room in rooms:
        kind = CATEGORIES.get(room.room_type, "interior")
        poly = axes[room.id]
        clear = poly.difference(wall_union)
        if clear.area <= EPS or clear.geom_type != "Polygon":
            raise reject("No connected clear area.", room=room.room_code)
        totals[kind] += clear.area
        x, y, right, back = clear.bounds
        if kind == "carport" and (
            right - x < 3 - EPS
            or back - y < 5.5 - EPS
            or not any(
                c["room"] == room.room_code
                and c["subtype"] == "vehicle_open_front"
                and c["width_m"] >= 3 - EPS
                for c in cuts
            )
        ):
            raise reject("Insufficient clear bay or vehicle frontage.")
        rows.append(
            dict(
                room_id=str(room.id),
                code=room.room_code,
                category=kind,
                axis_polygon_m=list(map(list, poly.exterior.coords)),
                clear_polygon_m=list(map(list, clear.exterior.coords)),
                axis_area_m2=round(poly.area, 8),
                net_m2=round(clear.area, 8),
            )
        )
    if abs(sum(totals.values()) - gross.area) > EPS:
        raise reject("Floor areas do not reconcile.")
    return dict(
        floor_id=str(floor.id),
        floor_number=floor.floor_number,
        ffl_m=ffl,
        ssl_m=ssl,
        soffit_m=round(ssl - float(floor.slab_thickness_m), 6),
        gross_m2=round(gross.area, 8),
        areas_m2={k: round(v, 8) for k, v in totals.items()},
        rooms=rows,
        adjacency=neighbors,
        cuts=cuts,
        circulation=circulation.status,
    )
