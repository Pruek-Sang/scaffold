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
from app.services.pilot_layout import HIP_UPPER_STAIR_ACCESS, reject

EPS = 1e-7
PASSAGE_HEADROOM_M = 2.10  # Same draft limit as the stair flights. The engineer confirms it.
WALL_ORDER = "axis_thickness_id_v1"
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
    *,
    stair: Any | None = None,
    legacy_wall_order: bool = False,
    study_parking_count: int | None = None,
) -> dict[str, Any]:
    # Only a read-only study may have a single bay under a second floor or
    # separate open-to-below polygons. Keep persisted pilot checks unchanged.
    if study_parking_count is not None and (
        floor.id != "study" or study_parking_count not in (1, 2)
    ):
        raise reject("Invalid study parking program.")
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
    stair_zone = None
    access: set[Any] = set()
    if stair is not None:
        from shapely.geometry import box

        geometry = stair.properties["stair_geometry"]
        x0, y0 = _point(stair.x_m, stair.y_m)
        sw, sl = _point(stair.width_m, stair.length_m)
        stair_zone = box(x0, y0, round(x0 + sw, 4), round(y0 + sl, 4))
        if min(sw, sl) <= 0 or any(
            poly.intersection(stair_zone).area > EPS for poly in axes.values()
        ):
            raise reject("Stair reservation overlaps rooms.")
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
    # The materializer reads by floor, while Run replay loads room units.
    # Give GEOS the same ordered inputs for coincident, opposite wall axes.
    if not legacy_wall_order:
        walls = sorted(
            walls,
            key=lambda w: (
                _point(w.start_x_m, w.start_y_m),
                _point(w.end_x_m, w.end_y_m),
                float(w.thickness_m),
                str(w.id),
            ),
        )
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
            or axis.difference(
                stair_zone.boundary
                if stair_zone is not None
                and getattr(wall, "wall_type_code", "")
                == "stairwell_exterior_enclosure"
                else axes[wall.room_id].boundary
            ).length
            > EPS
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
    slab = float(floor.slab_thickness_m)
    if not all(math.isfinite(v) for v in (ffl, ssl, slab)) or slab <= 0:
        raise reject("Invalid floor datum or slab thickness.")
    if len({o.id for o in openings}) != len(openings) or any(
        o.id is None for o in openings
    ):
        raise reject("Missing or duplicate opening identifiers.")
    intervals: list[tuple[LineString, float, float]] = []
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
            or not math.isfinite(float(wall.height_m))
            or sill + height > float(wall.height_m) + EPS
        ):
            raise reject("Opening extends beyond its host.", room=codes.get(u))
        span = LineString([axis.interpolate(start), axis.interpolate(start + width)])
        # Shared partitions can have two host IDs. Compare the actual spans in
        # plan and height. A transom above a door is a distinct valid cut.
        if any(
            min(sill + height, top) - max(sill, bottom) > EPS
            and span.intersection(other).length > EPS
            for other, bottom, top in intervals
        ):
            raise reject("Overlapping wall openings.", room=codes[u])
        intervals.append((span, sill, sill + height))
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
        if op.opening_subtype == "stair_passage":
            if (
                stair_zone is None
                or sill > EPS
                or v is not None
                or span.difference(stair_zone.boundary.buffer(EPS)).length > EPS
            ):
                raise reject("Passage misses the selected stair.")
            access.add(u)
        elif op.opening_type == "door" or op.opening_subtype == "cased_opening":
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
    walkable = {room.id: room.room_type for room in rooms}
    if study_parking_count is not None:
        # A high-level opening is enclosed by the wall/guard bands and has
        # no floor. Its edge cannot host any passage or serve as a shortcut.
        voids = {rid for rid, kind in walkable.items() if kind == "void"}
        if voids and (
            stair is None or floor.floor_number != stair.top_floor_number
            or any(u in voids or v in voids for u, v in connections)
            or voids & access
        ):
            raise reject("Invalid circulation through an upper void.")
        walkable = {rid: kind for rid, kind in walkable.items() if rid not in voids}
    circulation = evaluate_public_circulation_connections(
        walkable,
        connections,
        floor_number=floor.floor_number,
        stair_access_rooms=frozenset(access) if stair is not None else None,
    )
    if circulation.status != "complete":
        raise reject("The pilot has no complete public door path.")
    parts = [*axes.values(), wall_union]
    if stair_zone is not None:
        if len(access) != 1:
            raise reject("Missing stair access on the pilot floor.")
        parts.append(stair_zone)
    gross = unary_union(parts)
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
    stair_basis: dict[str, Any] = {}
    bay_width = 3.0
    if stair_zone is not None and stair is not None:
        if study_parking_count != 1:
            bay_width = 5.5
        net_zone = stair_zone.difference(wall_union)
        void = Polygon()
        if floor.floor_number == stair.top_floor_number:
            void = Polygon(
                [
                    (round(x / 1000, 6), round(y / 1000, 6))
                    for x, y, z in geometry["upper_void_vertices_mm"]
                ]
            )
            if (
                not void.is_valid
                or void.area <= EPS
                or void.difference(stair_zone).area > EPS
            ):
                raise reject("Upper void exceeds stair envelope.")
        totals["stairs"] = net_zone.difference(void).area
        totals["void"] = net_zone.intersection(void).area
        stair_basis = {
            "stair": {
                "shaft_id": str(stair.id),
                "reservation_polygon_m": list(map(list, stair_zone.exterior.coords)),
                "slab_opening_polygon_m": list(map(list, void.exterior.coords)),
                "access": sorted(codes[room_id] for room_id in access),
            }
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
            right - x < bay_width - EPS
            or back - y < 5.5 - EPS
            or not any(
                c["room"] == room.room_code
                and c["subtype"] == "vehicle_open_front"
                and c["width_m"] >= bay_width - EPS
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
        soffit_m=round(ssl - slab, 6),
        gross_m2=round(gross.area, 8),
        areas_m2={k: round(v, 8) for k, v in totals.items()},
        rooms=rows,
        adjacency=neighbors,
        cuts=cuts,
        circulation=circulation.status,
        **stair_basis,
    )


def _first_difference(actual: Any, recorded: Any, path: str) -> tuple[str, str]:
    """Name the first mismatched ledger field without exposing project data."""
    if isinstance(actual, dict) and isinstance(recorded, dict):
        for key, value in actual.items():
            if key not in recorded:
                return f"{path}.{key}", "missing"
            if value != recorded[key]:
                return _first_difference(value, recorded[key], f"{path}.{key}")
        return path, "extra"
    if isinstance(actual, list) and isinstance(recorded, list):
        if len(actual) != len(recorded):
            return path, "length"
        for index, (a, b) in enumerate(zip(actual, recorded, strict=True)):
            if a != b:
                return _first_difference(a, b, f"{path}[{index}]")
    if isinstance(actual, (int, float)) and isinstance(recorded, (int, float)):
        # Diagnostic only. A one-bit change still rejects the takeoff.
        return path, "numeric" if abs(actual - recorded) > EPS else "precision"
    return path, "value"


def verify_hip_plan(snapshot: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    """Rebuild two takeoffs after framing. Reject outdated or obstructed sources."""
    from types import SimpleNamespace

    from shapely.geometry import box

    from app.services.calculators.stair_access import validate_stair_access_snapshot

    floors = sorted(snapshot["floors"], key=lambda f: f["floor_number"])
    ancillary = snapshot["ancillary_geometry"]
    shafts = ancillary.get("stair_shafts", [])
    if (
        ledger.get("source_spec_id") != snapshot["spec_id"]
        or ledger.get("archetype_id") != "SC-2F-HIP"
        or ledger.get("catalog_target_m2") != 192
        or [f["floor_number"] for f in floors] != [1, 2]
        or len(shafts) != 1
    ):
        raise reject("HIP requires a single two-floor stair and the selected spec.")
    shaft = shafts[0]
    validate_stair_access_snapshot(snapshot)
    geometry = shaft["properties"]["stair_geometry"]
    levels = [round(float(f["level_z_m"]) * 1000, 6) for f in floors]
    if levels != [geometry["bottom_level_mm"], geometry["top_level_mm"]]:
        raise reject("HIP floor datums differ from the stair.")
    ids = {f["id"] for f in floors}
    if len(ids) != 2 or any(
        row["floor_id"] not in ids
        for k in ("rooms", "walls", "boundaries", "openings")
        for row in snapshot[k]
    ):
        raise reject("HIP geometry references another floor.")

    def rows(key: str, fid: str) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(**row) for row in snapshot[key] if row["floor_id"] == fid
        ]

    actual = [
        measure_pilot_floor(
            SimpleNamespace(**f),
            rows("rooms", f["id"]),
            rows("boundaries", f["id"]),
            rows("walls", f["id"]),
            rows("openings", f["id"]),
            stair=SimpleNamespace(**shaft),
        )
        for f in floors
    ]
    net = round(sum(f["areas_m2"]["interior"] for f in actual), 8)
    expected = {
        "floors": actual,
        "net_interior_m2": net,
        "shortfall_m2": round(192 - net, 8),
    }
    for field, value in expected.items():
        if value != ledger.get(field):
            path, reason = _first_difference(value, ledger.get(field), field)
            raise reject(
                "HIP takeoff differs from frozen geometry.",
                takeoff_field=path,
                mismatch=reason,
            )
    if net > 170.5:
        raise reject("HIP takeoff exceeds the interior ceiling.")
    lower, upper = actual
    shapes = [
        {row["code"]: Polygon(row["clear_polygon_m"]) for row in f["rooms"]}
        for f in actual
    ]
    bay = shapes[0]["PARK-01"]
    if (
        bay.symmetric_difference(shapes[1]["TERR-02"]).area > EPS
        or shapes[0]["BATH-01"].difference(shapes[1]["BATH-02"]).area > EPS
        or upper["areas_m2"]["void"] <= 0
        or lower["areas_m2"]["void"] != 0
        or upper["stair"]["access"] != [HIP_UPPER_STAIR_ACCESS]
    ):
        raise reject("HIP terrace, stair landing or wet core lost alignment.")
    fronts = [v for v in lower["cuts"] if v["subtype"] == "vehicle_open_front"]
    if len(fronts) != 1:
        raise reject("HIP requires one continuous two-car entrance.")
    front = fronts[0]
    x0, y0, x1, _ = LineString(front["axis_m"]).bounds
    mid = (x0 + x1) / 2
    clear = box(mid - 2.75, bay.bounds[1], mid + 2.75, bay.bounds[1] + 5.5)
    if clear.difference(bay).area > EPS or abs(y0 - float(shaft["y_m"])) > EPS:
        raise reject("HIP parking lacks the complete clear bay.")
    gaps: list[float] = []
    passages: list[float] = []
    for f in actual:
        columns = [
            c for c in ancillary.get("columns_v2", []) if c["floor_id"] == f["floor_id"]
        ]
        faces = []
        for c in columns:
            x, y = _point(c["x_m"], c["y_m"])
            w, d = _point(c["section_width_m"], c["section_depth_m"])
            if min(w, d) <= 0:
                raise reject("Invalid HIP column geometry.")
            face = box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)
            if face.intersection(clear).area > EPS:
                raise reject(
                    "Column intrudes into HIP bay or terrace.", column_id=c["id"]
                )
            faces.append(face)
        for cut in f["cuts"]:
            line = LineString(cut["axis_m"])
            if any(line.intersection(face).length > EPS for face in faces):
                raise reject(
                    "Column intrudes into a HIP opening.", opening_id=cut["opening_id"]
                )
            for beam in ancillary.get("beams_v2", []):
                if beam["top_z_m"] <= cut["sill_wcs_m"] + EPS:
                    continue
                axis = LineString(
                    [
                        (beam["start_x_m"], beam["start_y_m"]),
                        (beam["end_x_m"], beam["end_y_m"]),
                    ]
                )
                if (
                    line.intersection(
                        axis.buffer(beam["width_m"] / 2, cap_style=2)
                    ).length
                    <= EPS
                ):
                    continue
                soffit = beam["top_z_m"] - beam["depth_m"]
                gap = soffit - cut["head_wcs_m"]
                if cut["subtype"] == "stair_passage" and gap < -EPS:
                    # A frameless passage is as high as its wall, so the beam above is its real head.
                    clear_height = round(soffit - cut["sill_wcs_m"], 6)
                    if clear_height < PASSAGE_HEADROOM_M - EPS:
                        raise reject("Beam leaves too little headroom in the HIP stair passage.",
                                     opening_id=cut["opening_id"], beam=beam["beam_code"])
                    passages.append(clear_height)
                    continue
                if gap < -EPS:
                    raise reject(
                        "Beam intrudes into a HIP opening.",
                        opening_id=cut["opening_id"],
                        beam=beam["beam_code"],
                    )
                if cut is front:
                    gaps.append(round(gap, 6))

    return {
        "status": "PRELIMINARY",
        "source_spec_id": snapshot["spec_id"],
        "shaft_id": shaft["id"],
        "net_interior_m2": net,
        "measured_bay_m": list(clear.bounds),
        "vehicle_opening_id": front["opening_id"],
        "vehicle_head_to_beam_m": min(gaps, default=None),
        "stair_passage_clear_m": min(passages, default=None),
        "headroom_status": geometry["headroom"]["status"],
        "stair_gaps": geometry["engineering_gaps"],
    }


def verify_muji_plan(
    snapshot: dict[str, Any], ledger: dict[str, Any]
) -> dict[str, Any]:
    """Replay the single-storey takeoff and check plan clearances against actual RC faces."""
    from types import SimpleNamespace

    from shapely.geometry import box

    if len(snapshot["floors"]) != 1 or ledger["source_spec_id"] != snapshot["spec_id"]:
        raise reject("MUJI requires one floor from this spec.")
    floor = snapshot["floors"][0]
    parts = ("rooms", "boundaries", "walls", "openings")
    if floor["floor_number"] != 1 or any(
        row["floor_id"] != floor["id"] for key in parts for row in snapshot[key]
    ):
        raise reject("MUJI geometry references the wrong floor.")

    def rows(key: str) -> list[SimpleNamespace]:
        return [SimpleNamespace(**row) for row in snapshot[key]]

    # Pre-existing one-storey ledgers used the snapshot's wall sequence.
    # Never retry a failed comparison using a different order.
    if "wall_order" in ledger and ledger["wall_order"] != WALL_ORDER:
        raise reject("Unexpected MUJI wall order.")
    measured = measure_pilot_floor(
        SimpleNamespace(**floor),
        rows("rooms"),
        rows("boundaries"),
        rows("walls"),
        rows("openings"),
        legacy_wall_order="wall_order" not in ledger,
    )
    net = measured["areas_m2"]["interior"]
    if (
        ledger["floors"] != [measured]
        or ledger["net_interior_m2"] != net
        or ledger["shortfall_m2"]
        != round(max(0.0, ledger["catalog_target_m2"] - net), 8)
    ):
        path, reason = "totals", "value"
        if ledger["floors"] != [measured]:
            path, reason = _first_difference([measured], ledger["floors"], "floors")
        raise reject(f"MUJI takeoff differs from frozen geometry at {path} ({reason}).")

    ancillary = snapshot["ancillary_geometry"]
    grids = {grid["id"]: grid for grid in ancillary["structural_grids"]}
    columns = ancillary["columns"]
    if not columns or len(grids) != len(ancillary["structural_grids"]):
        raise reject("Missing columns or duplicate grid IDs.")
    footprints: dict[str, Polygon] = {}
    for column in columns:
        x, y = _point(column["x_m"], column["y_m"])
        width, depth = _point(column["section_width_m"], column["section_depth_m"])
        if (
            column["floor_id"] != floor["id"]
            or column["id"] in footprints
            or column["section_type"] != "rectangular"
            or min(width, depth) <= 0
        ):
            raise reject("Invalid MUJI column.", column_id=column["id"])
        for axis, value in (("x", x), ("y", y)):
            grid = grids.get(column[f"grid_{axis}_id"])
            if (
                not grid
                or grid["axis_direction"] != axis.upper()
                or not math.isclose(value, grid["position_m"], rel_tol=0, abs_tol=EPS)
            ):
                raise reject("Column is off grid.", column_id=column["id"])
        face = box(x - width / 2, y - depth / 2, x + width / 2, y + depth / 2)
        if any(face.intersection(other).area > EPS for other in footprints.values()):
            raise reject("Overlapping MUJI columns.", column_id=column["id"])
        footprints[column["id"]] = face
    obstacles = unary_union(list(footprints.values()))
    walls = {wall["id"]: wall for wall in snapshot["walls"]}
    for cut in measured["cuts"]:
        axis = LineString(cut["axis_m"])
        recess = axis.buffer(walls[cut["wall_id"]]["thickness_m"] / 2, cap_style=2)
        if obstacles.intersection(recess).area > EPS:
            raise reject(
                "Column intrudes into an opening.", opening_id=cut["opening_id"]
            )

    bays = [r for r in measured["rooms"] if r["category"] == "carport"]
    fronts = [c for c in measured["cuts"] if c["subtype"] == "vehicle_open_front"]
    if len(bays) != 1 or len(fronts) != 1 or fronts[0]["room"] != bays[0]["code"]:
        raise reject("MUJI requires one vehicle entrance on its bay.")
    clear = Polygon(bays[0]["clear_polygon_m"])
    front = LineString(fronts[0]["axis_m"])
    x0, y0, x1, y1 = front.bounds
    cx = (x0 + x1) / 2
    start = clear.bounds[1]
    # South-facing bay. Measure the whole rectangle, not just the bounding box.
    required = box(cx - 1.5, start, cx + 1.5, start + 5.5)
    if (
        abs(y0 - y1) > EPS
        or y0 > start + EPS
        or x1 - x0 < 3 - EPS
        or required.difference(clear).area > EPS
        or obstacles.intersection(box(cx - 1.5, y0, cx + 1.5, start + 5.5)).area > EPS
    ):
        raise reject("MUJI bay lacks a continuous clear rectangle.")
    return {
        "scope": "preliminary_plan_only",
        "floor_id": floor["id"],
        "column_ids": sorted(footprints),
        "opening_ids": sorted(c["opening_id"] for c in measured["cuts"]),
        "vehicle_front_id": fronts[0]["opening_id"],
        "checked_bay_bounds_m": [round(n, 6) for n in required.bounds],
        "vehicle_front_width_m": round(front.length, 6),
    }
