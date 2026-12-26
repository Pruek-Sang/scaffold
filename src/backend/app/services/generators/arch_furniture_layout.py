"""Canonical architectural furniture & sanitary fixture layout shared by 3D IFC, 2D CAD, and 2D PDF.

Every placement is purely visual/presentation (`quantity_source=False`) and never alters
structural, MEP, or BOQ quantities. Coordinates are deterministic WCS meters derived from
each room's frozen boundary and door-swing clearances.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Mapping, Sequence

from shapely import get_coordinates, union_all
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points

from app.services.generators.furniture_fit import (
    BEHIND_M, COFFEE_TABLE_M, SOFA_DEPTH_M, SOFA_TO_TABLE_M, WALL_FACE_M, WAYS_M, Rect, Room, fit_bed, fit_sofa,
    fit_table, nightstand_rect, table_parts,
)

# Assumed ordinary car, body width by length. The owner's own car replaces it.
CAR_SIZE_M = (1.80, 4.70)
# The house catalogue asks for this clear width before it counts two cars.
TWO_CAR_BAY_M = 5.5


def opening_approach_zone(
    center: tuple[float, float], width: float, direction_xy: tuple[float, float],
    wall_thickness_m: float, depth_m: float = 0.65,
) -> BaseGeometry:
    """Keep a strip of clear floor at the opening measured from the wall face."""
    x, y = center
    ux, uy = direction_xy
    half = width / 2
    line = LineString([(x-ux*half, y-uy*half), (x+ux*half, y+uy*half)])
    return line.buffer(depth_m + wall_thickness_m / 2, cap_style="flat")


# A 600 x 650 mm washing machine with its hoses, from the wall face. The machine is an assumption, not a purchase.
WASHER_WIDTH_M = 0.60
WASHER_DEPTH_M = 0.65
WASHER_GAP_M = 0.05
SHORTEST_COUNTER_M = 0.30


def utility_counter(
    x: float, y: float, width: float, depth: float, zones: Sequence[BaseGeometry] = (), *, unit: float = 1.0,
) -> tuple[float, float, float, float]:
    """Counter along the back wall of a utility room, as left, low, width and depth between wall centres.

    It fills the wall when a machine can stand in a front corner clear of the doors. Otherwise it leaves a back
    corner for the machine, if the doors leave one free. `unit` is the number of model units in a metre.
    """
    margin = min(max(min(width, depth) * 0.08, 0.12 * unit), 0.32 * unit)
    deep = min(max(min(width, depth) * 0.18, 0.45 * unit), 0.65 * unit)
    low, left, right = y + depth - margin - deep, x + margin, x + width - margin
    full = (left, low, max(right - left, 0.50 * unit), deep)
    body, reach = (WALL_FACE_M + WASHER_WIDTH_M) * unit, (WALL_FACE_M + WASHER_DEPTH_M) * unit
    # The box passes the wall centre, so that a door which opens to the other side still counts as a door here.
    past, touch = 0.01 * unit, 0.005 * unit

    def free(x0: float, y0: float, x1: float, y1: float) -> bool:
        return all(box(x0, y0, x1, y1).intersection(zone).area < 1e-4 * unit * unit for zone in zones)

    columns = [(x - past, x + body - touch), (x + width - body + touch, x + width + past)]
    if any(free(x0, y - past, x1, y + reach - touch) for x0, x1 in columns):
        return full
    open_corners = [free(x0, y + depth - reach + touch, x1, y + depth + past) for x0, x1 in columns]
    if not any(open_corners):
        return full
    # Between two free corners, take the one away from the door hinges. This mirrors with the house.
    beside = body + WASHER_GAP_M * unit
    away = sum(zone.centroid.x - (x + width / 2) for zone in zones if zone.distance(
        box(x, y, x + width, y + depth)) < touch)
    if open_corners[0] and (away >= 0 or not open_corners[1]):
        left = x + beside
    else:
        right = x + width - beside
    return (left, low, right - left, deep) if right - left >= SHORTEST_COUNTER_M * unit else full


def furniture_opening_clearance(
    opening_type: str, subtype: str, center: tuple[float, float], width: float,
    direction_xy: tuple[float, float], swing_side: str, swing_direction: str,
    *, host_thickness_m: float = 0.0, sill_height_m: float | None = None,
) -> BaseGeometry | None:
    """Measure furniture clearances from the frozen host and opening."""
    x, y = center
    if width <= 0:
        return None
    ux, uy = direction_xy
    approach = 0.0
    if opening_type == "opening" and subtype in {"cased_opening", "stair_passage"}:
        approach = 0.85
    elif opening_type == "window" and sill_height_m is not None and 0 <= sill_height_m <= 0.90:
        approach = 0.45
    if approach:
        return opening_approach_zone(center, width, direction_xy, host_thickness_m, depth_m=approach)
    if opening_type != "door":
        return None
    if subtype in {"sliding", "sliding_door"}:
        return None
    swing_direction = {"in": "inward", "out": "outward"}.get(swing_direction, swing_direction)
    if swing_side not in {"left", "right"} or swing_direction not in {"inward", "outward"}:
        reach = width * 0.90
        return box(x - reach, y - reach, x + reach, y + reach)
    tangent = 1 if swing_side == "left" else -1
    normal = 1 if swing_direction == "inward" else -1
    hx, hy = x - tangent * ux * width / 2, y - tangent * uy * width / 2
    angles = [index * math.pi / 128 for index in range(65)]
    arc = [
        (hx + width * (tangent * ux * math.cos(angle) - normal * uy * math.sin(angle)),
         hy + width * (tangent * uy * math.cos(angle) + normal * ux * math.sin(angle)))
        for angle in angles
    ]
    return Polygon([(hx, hy), *arc]).buffer(0.001)


def _clear_position(
    room: tuple[float, float, float, float], footprint: BaseGeometry,
    obstacles: Sequence[BaseGeometry],
) -> tuple[float, float] | None:
    """Fit a furniture group by translating its WCS footprint as one piece."""
    rx0, ry0, rx1, ry1 = room
    x0, y0, x1, y1 = footprint.bounds
    width, depth = x1 - x0, y1 - y0
    if width >= rx1-rx0 or depth >= ry1-ry0:
        return None
    preference = Point(x0, y0)
    domain = box(rx0, ry0, rx1-width, ry1-depth)
    room_region = box(*room)
    obstacles = [zone for zone in obstacles if zone.intersects(room_region)]
    if domain.covers(preference) and all(not zone.intersects(footprint) for zone in obstacles):
        return (0.0, 0.0)
    # A forbidden lower-left position is the obstacle expanded by the
    # reflected group rectangle. Clearance absorbs WCS rounding at export.
    forbidden = [
        MultiPoint([(x-dx, y-dy) for x, y in get_coordinates(zone.convex_hull)
                    for dx, dy in ((0.0, 0.0), (width, 0.0), (0.0, depth), (width, depth))]).convex_hull.buffer(0.002)
        for zone in obstacles
    ]
    available = domain.difference(union_all(forbidden)) if forbidden else domain
    if available.is_empty:
        return None
    point = nearest_points(preference, available)[1]
    return point.x-x0, point.y-y0


@dataclass(frozen=True)
class FurniturePiece:
    """One deterministic rectangular or circular architectural furnishing/fixture item."""

    item_id: str
    room_id: str
    room_type: str
    category: str
    name: str
    x_m: float
    y_m: float
    width_m: float
    depth_m: float
    z_base_m: float
    height_m: float
    style_key: str
    shape: str = "rect"  # "rect" | "circle"
    emit_in_3d: bool = True
    presentation_fixture_type: str | None = None
    # Set for a sanitary fixture of the Run, so that a picked part names the fixture of the drawings.
    fixture_id: str | None = None
    tag: str | None = None
    shape_status: str | None = None


def _fixture_pieces(room_type: str, fixtures: Sequence[Mapping[str, Any]]) -> list[FurniturePiece]:
    from app.services.sanitary_fixture_bodies import NAMES, body_boxes

    styles = {"floor_drain": "frame"}
    return [
        FurniturePiece(
            item_id=f"{row['fixture_id']}:{part}", room_id=row["room_id"], room_type=room_type,
            category="sanitary_fixture", name=f"{NAMES[row['kind']]} {row['tag']}",
            x_m=x0, y_m=y0, width_m=round(x1 - x0, 4), depth_m=round(y1 - y0, 4),
            z_base_m=round(low / 1000, 4), height_m=round((high - low) / 1000, 4),
            style_key=styles.get(row["kind"], "furn_ceramic"), presentation_fixture_type=row["kind"],
            fixture_id=row["fixture_id"], tag=row["tag"], shape_status=row["shape_status"],
        )
        for row in fixtures for part, (x0, y0, x1, y1), low, high in body_boxes(row)
    ]


def _kitchen_around_sink(
    room_id: str, room_type: str, fixtures: Sequence[Mapping[str, Any]],
) -> list[FurniturePiece]:
    """Draw the frozen counters and hob of a kitchen, then its sink."""
    from app.services.sanitary_fixture_bodies import ASSUMED_MM

    counters = next(row for row in fixtures if row["kind"] == "kitchen_sink")["counters_m"]
    top = ASSUMED_MM["counter_top"] / 1000

    def piece(suffix: str, category: str, name: str, rect: Sequence[float], z0: float, height: float,
              style: str, shape: str = "rect") -> FurniturePiece:
        a, b, c, d = rect
        return FurniturePiece(f"{room_id}:{suffix}", room_id, room_type, category, name, round(a, 4), round(b, 4),
                              round(c - a, 4), round(d - b, 4), z0, height, style, shape)

    items = [piece("counter-h", "kitchen_counter", "Kitchen Counter", counters["back"], 0.0, top, "furn_counter")]
    if counters["side"]:
        items.append(piece("counter-v", "kitchen_counter", "Kitchen Return Counter", counters["side"], 0.0, top, "furn_counter"))
    if counters["hob"]:
        ring = 0.09
        for index, (dx, dy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1)), 1):
            cx, cy = counters["hob"][0] + dx * ring * 1.3, counters["hob"][1] + dy * ring * 1.3
            items.append(piece(f"burner-{index}", "cooktop", f"Burner {index}",
                               (cx - ring, cy - ring, cx + ring, cy + ring), top, 0.02, "frame", "circle"))
    return [*items, *_fixture_pieces(room_type, fixtures)]


def _group_bounds(pieces: Sequence[FurniturePiece]) -> tuple[float, float, float, float]:
    return (
        min(piece.x_m for piece in pieces), min(piece.y_m for piece in pieces),
        max(piece.x_m + piece.width_m for piece in pieces),
        max(piece.y_m + piece.depth_m for piece in pieces),
    )


def build_room_furniture_layout(
    *,
    room_id: str,
    room_type: str,
    x_m: float,
    y_m: float,
    width_m: float,
    depth_m: float,
    door_sweeps_m: Sequence[BaseGeometry] = (),
    passage_clearances_m: Sequence[BaseGeometry] = (),
    low_window_clearances_m: Sequence[BaseGeometry] = (),
    columns_m: Sequence[BaseGeometry] = (),
    fixtures: Sequence[Mapping[str, Any]] = (),
) -> list[FurniturePiece]:
    """Compute canonical presentation furniture/fixtures inside a room in WCS meters.

    `columns_m` are column outlines that beds, sofas and tables stand clear of.
    `fixtures` are the frozen sanitary fixtures of this room. When given, they replace the drawn ones.
    """
    normalized = room_type.casefold().replace("-", "_").replace(" ", "_")
    if min(width_m, depth_m) < 0.90:
        return []
    margin = min(max(min(width_m, depth_m) * 0.08, 0.12), 0.32)
    blocked_zones: tuple[BaseGeometry, ...] = (*door_sweeps_m, *passage_clearances_m)
    # Preserve the window approach when positioning movable furniture.
    if any(role in normalized for role in ("bed", "living", "lounge", "dining")):
        blocked_zones = (*blocked_zones, *low_window_clearances_m)
    items: list[FurniturePiece] = []
    if fixtures:
        if any(row["kind"] == "kitchen_sink" for row in fixtures):
            return _kitchen_around_sink(room_id, normalized, fixtures)
        return _fixture_pieces(normalized, fixtures)

    def _clears_zones(px: float, py: float, pw: float, pd: float) -> bool:
        if not blocked_zones:
            return True
        fp = box(px, py, px + pw, py + pd)
        return all(not fp.intersects(z) for z in blocked_zones)

    def add(
        suffix: str,
        category: str,
        name: str,
        px: float,
        py: float,
        pw: float,
        pd: float,
        z0: float,
        hz: float,
        style_key: str,
        *,
        shape: str = "rect",
        emit_in_3d: bool = True,
        presentation_fixture_type: str | None = None,
    ) -> None:
        items.append(
            FurniturePiece(
                item_id=f"{room_id}:{suffix}",
                room_id=room_id,
                room_type=normalized,
                category=category,
                name=name,
                x_m=round(px, 4),
                y_m=round(py, 4),
                width_m=round(pw, 4),
                depth_m=round(pd, 4),
                z_base_m=round(z0, 4),
                height_m=round(hz, 4),
                style_key=style_key,
                shape=shape,
                emit_in_3d=emit_in_3d,
                presentation_fixture_type=presentation_fixture_type,
            )
        )

    def place_groups(*groups: tuple[str, ...]) -> list[FurniturePiece]:
        placed: list[FurniturePiece] = []
        obstacles = list(blocked_zones)
        room = (x_m + 0.04, y_m + 0.04, x_m + width_m - 0.04, y_m + depth_m - 0.04)
        pieces_by_suffix = {piece.item_id.removeprefix(f"{room_id}:"): piece for piece in items}
        for suffixes in groups:
            group = [pieces_by_suffix[suffix] for suffix in suffixes if suffix in pieces_by_suffix]
            if not group:
                continue
            bounds = _group_bounds(group)
            offset = _clear_position(room, box(*bounds), obstacles)
            if offset is None:
                continue
            dx, dy = offset
            placed.extend(replace(piece, x_m=round(piece.x_m + dx, 4), y_m=round(piece.y_m + dy, 4))
                          for piece in group)
            lx, ly, hx, hy = bounds
            obstacles.append(box(lx + dx, ly + dy, hx + dx, hy + dy))
        return placed

    def put(suffix: str, category: str, name: str, rect: Rect, z0: float, hz: float, style: str) -> None:
        x0, y0, x1, y1 = rect
        add(suffix, category, name, x0, y0, x1 - x0, y1 - y0, z0, hz, style)

    # The outline runs on wall centres, so the room knows where the wall faces are.
    floor = Room((x_m, y_m, x_m + width_m, y_m + depth_m), (*blocked_zones, *columns_m),
                 (*door_sweeps_m, *passage_clearances_m), columns_m)
    if "bed" in normalized:
        bed = fit_bed(floor)
        if bed is None:
            return items
        stand, bed_w, bed_l, tables = bed
        put("bed", "bed", "Bed", stand.rect(-bed_w / 2, 0, bed_w, bed_l), 0.0, 0.48, "furn_bedding")
        put("headboard", "headboard", "Bed Headboard", stand.rect(-bed_w / 2, 0, bed_w, 0.08), 0.0, 1.05, "furn_wood")
        pillows = 2 if bed_w >= 1.5 else 1
        pillow_w, gap = 0.60, (bed_w - 0.60 * pillows) / (pillows + 1)
        for index in range(pillows):
            at = -bed_w / 2 + gap + index * (pillow_w + gap)
            put(f"pillow-{index + 1}", "pillow", f"Pillow {index + 1}",
                stand.rect(at, 0.12, pillow_w, 0.36), 0.48, 0.12, "furn_fabric")
        for which in tables:
            put(f"nightstand-{which}", "nightstand", f"Nightstand {which.upper()}",
                nightstand_rect(stand, bed_w, which), 0.0, 0.50, "furn_wood")
        return items

    if any(token in normalized for token in ("bath", "toilet", "wc")):
        zone_w = max(width_m - margin * 2.0, 0.60)
        zone_d = max(depth_m - margin * 2.0, 0.60)
        wc_cx = x_m + margin + zone_w * 0.22
        wc_cy = y_m + margin + zone_d * 0.28
        wc_r = max(min(zone_w, zone_d) * 0.10, 0.14)
        add(
            "wc-bowl", "water_closet", "Water Closet",
            wc_cx - wc_r, wc_cy - wc_r, wc_r * 2.0, wc_r * 2.0, 0.0, 0.42, "furn_ceramic",
            shape="circle", presentation_fixture_type="water_closet",
        )
        cis_w = min(zone_w * 0.22, 0.36)
        cis_d = min(zone_d * 0.12, 0.22)
        add(
            "wc-cistern", "cistern", "WC Cistern",
            wc_cx - min(zone_w * 0.11, 0.18), wc_cy + min(zone_d * 0.10, 0.18),
            cis_w, cis_d, 0.40, 0.42, "furn_ceramic",
            presentation_fixture_type="water_closet",
        )
        shower_size = min(zone_w * 0.34, zone_d * 0.34, 0.90)
        shower_x = x_m + width_m - margin - shower_size
        shower_y = y_m + margin
        add(
            "shower", "shower_tray", "Shower Zone",
            shower_x, shower_y, shower_size, shower_size, 0.0, 0.08, "furn_ceramic",
            presentation_fixture_type="shower",
        )
        vanity_w = min(zone_w * 0.30, 0.70)
        vanity_d = min(zone_d * 0.18, 0.45)
        vanity_x = x_m + width_m - margin - vanity_w
        vanity_y = y_m + depth_m - margin - vanity_d
        add(
            "vanity", "vanity", "Lavatory Vanity",
            vanity_x, vanity_y, vanity_w, vanity_d, 0.0, 0.82, "furn_counter",
            presentation_fixture_type="lavatory",
        )
        basin_r = max(min(vanity_w, vanity_d) * 0.22, 0.08)
        add(
            "basin", "basin", "Lavatory Basin",
            vanity_x + vanity_w / 2.0 - basin_r, vanity_y + vanity_d / 2.0 - basin_r,
            basin_r * 2.0, basin_r * 2.0, 0.82, 0.06, "furn_ceramic",
            shape="circle", presentation_fixture_type="lavatory",
        )
        return place_groups(("wc-bowl", "wc-cistern"), ("shower",), ("vanity", "basin"))

    if "kitchen" in normalized:
        counter_d = min(max(min(width_m, depth_m) * 0.14, 0.45), 0.65)
        horiz = (x_m + margin, y_m + depth_m - margin - counter_d, max(width_m - margin * 2.0, 0.50), counter_d)
        vert = (x_m + width_m - margin - counter_d, y_m + margin, counter_d, max(depth_m - margin * 2.0, 0.50))
        reflect_x, reflect_y = False, False
        draw_h, draw_v = True, True

        def pos(px: float, py: float, pw: float, pd: float) -> tuple[float, float]:
            return (
                2.0 * x_m + width_m - px - pw if reflect_x else px,
                2.0 * y_m + depth_m - py - pd if reflect_y else py,
            )

        def clears(rect: tuple[float, float, float, float]) -> bool:
            px, py = pos(*rect)
            return _clears_zones(px, py, rect[2], rect[3])

        if blocked_zones:
            best = (0, False, False, False, False)
            for reflect_x, reflect_y in ((False, False), (True, False), (False, True), (True, True)):
                ch, cv = clears(horiz), clears(vert)
                score = int(ch) + int(cv)
                if score > best[0]:
                    best = (score, reflect_x, reflect_y, ch, cv)
                if score == 2:
                    break
            _, reflect_x, reflect_y, draw_h, draw_v = best

        def add_sink(px: float, py: float, width: float, depth: float) -> None:
            sx, sy = pos(px, py, width, depth)
            add(
                "sink", "kitchen_sink", "Kitchen Sink",
                sx, sy, width, depth, 0.85, 0.04, "furn_ceramic",
                presentation_fixture_type="kitchen_sink",
            )

        sink_w = min(max(width_m * 0.20, 0.45), 0.80)
        sink_d = counter_d * 0.58
        sink_x = horiz[0] + min(width_m * 0.14, 0.60)
        ring = min(counter_d * 0.16, 0.09)
        burner_radius = ring * 2.3
        cooktop: tuple[float, float] | None = None
        if draw_h:
            hx, hy = pos(*horiz)
            add("counter-h", "kitchen_counter", "Kitchen Counter", hx, hy, horiz[2], horiz[3], 0.0, 0.85, "furn_counter")
            if sink_x + sink_w <= horiz[0] + horiz[2]:
                add_sink(sink_x, horiz[1] + (counter_d - sink_d) / 2, sink_w, sink_d)
            if not draw_v:
                end_x = horiz[0] + horiz[2] - burner_radius - 0.08
                if end_x - burner_radius >= sink_x + sink_w + 0.10:
                    cooktop = (end_x, horiz[1] + counter_d / 2)
        if draw_v:
            vx, vy = pos(*vert)
            add("counter-v", "kitchen_counter", "Kitchen Return Counter", vx, vy, vert[2], vert[3], 0.0, 0.85, "furn_counter")
            cook_cx = x_m + width_m - margin - counter_d / 2.0
            cook_cy = y_m + margin + min(depth_m * 0.24, 0.80)
            if vert[1] + burner_radius <= cook_cy <= vert[1] + vert[3] - burner_radius:
                cooktop = (cook_cx, cook_cy)
            if not draw_h:
                sink_y = vert[1] + vert[3] - sink_w - 0.08
                if sink_y >= cook_cy + burner_radius + 0.10:
                    add_sink(cook_cx - sink_d / 2, sink_y, sink_d, sink_w)
        if cooktop is not None:
            cook_cx, cook_cy = cooktop
            for idx, (dx, dy) in enumerate(((-ring * 1.3, -ring * 1.3), (ring * 1.3, -ring * 1.3), (-ring * 1.3, ring * 1.3), (ring * 1.3, ring * 1.3)), 1):
                px, py = pos(cook_cx + dx - ring, cook_cy + dy - ring, ring * 2.0, ring * 2.0)
                add(f"burner-{idx}", "cooktop", f"Burner {idx}", px, py, ring * 2.0, ring * 2.0, 0.85, 0.02, "frame", shape="circle")
        return items

    if "living" in normalized or "lounge" in normalized:
        sofa = fit_sofa(floor)
        if sofa is None:
            return items
        stand, sofa_w, with_table = sofa
        bodies = [stand.rect(-sofa_w / 2, 0, sofa_w, SOFA_DEPTH_M)]
        put("sofa", "sofa", "Sofa" if sofa_w > SOFA_DEPTH_M else "Armchair", bodies[0], 0.0, 0.44, "furn_fabric")
        put("sofa-back", "sofa_back", "Sofa Backrest", stand.rect(-sofa_w / 2, 0, sofa_w, 0.18), 0.44, 0.36, "furn_fabric")
        if with_table:
            long, deep = COFFEE_TABLE_M
            bodies.append(stand.rect(-long / 2, SOFA_DEPTH_M + SOFA_TO_TABLE_M, long, deep))
            put("coffee-table", "coffee_table", "Coffee Table", bodies[1], 0.0, 0.42, "furn_wood")
        # A TV console faces the sofa only where it blocks no door or passage (P-05).
        span = (depth_m if stand.side in "BT" else width_m) - 2 * (WALL_FACE_M + BEHIND_M)
        tv = stand.rect(-0.75, span - 0.42, 1.50, 0.42)
        if span >= 3.0 and floor.fits(tv) and floor.reached([*bodies, tv], WAYS_M[0]) is not None:
            put("tv-console", "tv_console", "TV Console", tv, 0.0, 0.48, "furn_wood")
        return items

    if "dining" in normalized:
        dining = fit_table(floor)
        if dining is None:
            return items
        centre, turned, table = dining
        top, *chairs = table_parts(centre, turned, table)
        put("dining-table", "dining_table", "Dining Table", top, 0.0, 0.75, "furn_wood")
        for index, chair in enumerate(chairs, 1):
            put(f"chair-{index}", "dining_chair", f"Dining Chair {index}", chair, 0.0, 0.46, "furn_wood")
        return items

    if any(token in normalized for token in ("parking", "garage", "car")):
        car_w = min(CAR_SIZE_M[0], width_m * 0.60)
        car_d = min(CAR_SIZE_M[1], depth_m * 0.90)
        cars = 2 if width_m >= TWO_CAR_BAY_M else 1
        gap = (width_m - cars * car_w) / (cars + 1)
        cy = y_m + (depth_m - car_d) / 2.0
        # Reference car outline for 2D CAD/PDF only; keep 3D parking clearance unobstructed
        for index in range(cars):
            add("car-outline" if not index else f"car-outline-{index + 1}", "car_outline", "Vehicle Reference Envelope",
                x_m + gap + index * (car_w + gap), cy, car_w, car_d, 0.0, 0.02, "frame", emit_in_3d=False)
        return items

    if any(token in normalized for token in ("utility", "laundry")):
        add("laundry-counter", "laundry_counter", "Utility Counter",
            *utility_counter(x_m, y_m, width_m, depth_m, door_sweeps_m), 0.0, 0.85, "furn_counter")
    return items
