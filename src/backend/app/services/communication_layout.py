"""Preliminary internet, television, WiFi and camera points of one Run, with their cable lengths.

Everything is read from the rooms, walls, openings and placed electrical devices of the Run, so a room
swap moves the points with the rooms. Nothing here depends on the name of a house. The points add no
load to a circuit. A point that cannot be placed keeps a stated reason.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.wall_span_ledger import free_wall_intervals
from app.services.exhaust_fans import WALL_OFFSET_M, stair_outlines
from app.services.split_ac_layout import OPEN_ROOMS, LayoutInputMissing, _Outline, _host, _polygon, _wall_axis

SCHEMA = "scaffold.communication_layout/1"
XY = tuple[float, float]
Row = dict[str, Any]

DATA_ROOMS = frozenset({"living_room", "family_room", "bedroom", "master_bedroom", "office", "home_office", "study"})
# The rack goes to the first room of this list on the lowest floor that has a clear wall beside an outlet.
RACK_ROOMS = ("living_room", "family_room", "office", "home_office", "study", "hallway", "corridor", "dining_room",
              "utility", "bedroom", "master_bedroom")
WET_ROOMS = frozenset({"bathroom", "toilet", "wc", "kitchen", "laundry", "utility", "storage"})
CAR_ROOMS = frozenset({"parking", "carport", "garage"})
KINDS = {"data_tv": "DT", "wifi": "AP", "cctv": "CAM"}
CABLES = {"data_tv": 2, "wifi": 1, "cctv": 1}
OUTLET_HEIGHT_M, RACK_HEIGHT_M, CAMERA_HEIGHT_M = 0.30, 1.80, 2.50
OUTLET_GAP_M, RACK_GAP_M, LIGHT_GAP_M = 0.25, 0.45, 0.60
OUTLET_HALF_M, RACK_HALF_M = 0.10, 0.30
COLUMN_HALF_M = 0.15
STEP_M = 0.10
SPARE = 0.10
ASSUMPTIONS = {
    "cable": "Cat6 UTP, one cable per device and two per internet/TV outlet, each run back to the rack",
    "conduit": "1/2 in uPVC, one conduit per point",
    "heights_m": {"outlet": OUTLET_HEIGHT_M, "rack": RACK_HEIGHT_M, "camera": CAMERA_HEIGHT_M},
    "gap_from_power_m": OUTLET_GAP_M,
    "length": f"square distance at ceiling level with both drops, {SPARE:.0%} spare cable, not a coordinated route",
    "basis": "draft of this program after an owner-supplied example of a data and CCTV riser, not a code value",
}
HOLDS = [
    "เจ้าของบ้านยืนยันจำนวนจุด ตำแหน่งทีวี และจุดที่ต้องการกล้อง",
    "ผู้ให้บริการอินเทอร์เน็ตยืนยันจุดนำสายเข้าบ้าน",
    "ตรวจแนวท่อจริงกับคาน ท่อน้ำ และท่อไฟฟ้าก่อนฝังท่อ",
    "ตู้พักสายใช้เต้ารับเดิมข้างตู้ ตรวจโหลดของอุปกรณ์ที่ซื้อกับวงจรนั้นก่อนใช้",
]


def _kind(room: Mapping[str, Any]) -> str:
    return str(room["room_type"]).lower()


def _openings_on(line: LineString, spans: Iterable[LineString]) -> list[tuple[float, float]]:
    """Openings on this wall, also when the row of the neighbour room holds them."""
    found = []
    for span in spans:
        ends = [Point(point) for point in span.coords]
        if all(line.distance(end) <= 0.20 for end in ends):
            low, high = sorted(float(line.project(end)) for end in ends)
            if high - low > 0.05:
                found.append((low, high))
    return found


def _wall_spots(room_id: str, shape: Polygon, walls: Iterable[Mapping[str, Any]], spans: Sequence[LineString],
                columns: Sequence[XY], half: float) -> list[Row]:
    """Clear places along the walls of a room."""
    spots = []
    for wall in walls:
        if str(wall["room_id"]) != room_id:
            continue
        (x0, y0), (ux, uy), length = _wall_axis(wall)
        line = LineString([(x0, y0), (x0 + ux * length, y0 + uy * length)])
        middle = x0 + ux * length / 2, y0 + uy * length / 2
        side = 1.0 if shape.covers(Point(middle[0] - uy * 0.05, middle[1] + ux * 0.05)) else -1.0
        nx, ny = -uy * side, ux * side
        blocked = _openings_on(line, spans)
        for column in columns:
            if line.distance(Point(column)) <= 0.23:
                at = float(line.project(Point(column)))
                blocked.append((at - COLUMN_HALF_M, at + COLUMN_HALF_M))
        edge = half + float(wall.get("thickness_m") or 0.15) / 2
        for low, high in free_wall_intervals(length, blocked, edge_clearance_m=edge):
            steps = int((high - low) / STEP_M + 1e-6)
            for index in range(steps + 1):
                # Steps share the free span evenly, so a mirrored wall gives mirrored places.
                at = (low + high) / 2 + (index - steps / 2) * STEP_M
                spots.append({"x_m": round(x0 + ux * at + nx * WALL_OFFSET_M, 4),
                              "y_m": round(y0 + uy * at + ny * WALL_OFFSET_M, 4), "host_wall_id": str(wall["id"])})
    return spots


def _xy(row: Mapping[str, Any]) -> XY:
    return float(row["x_m"]), float(row["y_m"])


def _nearest_outlet(spots: Iterable[Row], outlets: Sequence[Mapping[str, Any]], others: Sequence[XY], gap: float,
                    sign: float) -> Row | None:
    """The clear place closest to an outlet, because the equipment there needs power."""
    ranked = []
    for spot in spots:
        point = _xy(spot)
        clear = min((math.dist(point, other) for other in others), default=math.inf)
        if clear < gap - 1e-6:
            continue
        reach, outlet = min(((math.dist(point, _xy(o)), str(o["id"])) for o in outlets))
        ranked.append(((round(reach, 2), -round(clear, 2), round(point[1], 3), round(sign * point[0], 3)),
                       {**spot, "outlet_id": outlet}))
    return min(ranked, key=lambda item: item[0])[1] if ranked else None


def _wifi_spot(rooms: Sequence[tuple[str, Polygon]], centre: Point, lights: Sequence[Mapping[str, Any]],
               sign: float) -> Row | None:
    """The ceiling place nearest to the middle of the floor, clear of the lights."""
    ranked = []
    for room_id, shape in rooms:
        own = [light for light in lights if str(light["room_id"]) == room_id]
        if not own:
            continue
        height = max(float(light["mounting_height_m"]) for light in own)
        inner = shape.buffer(-0.50)
        if inner.is_empty:
            continue
        x0, y0, x1, y1 = inner.bounds
        across, up = int((x1 - x0) / 0.25 + 1e-6), int((y1 - y0) / 0.25 + 1e-6)
        for i in range(across + 1):
            for j in range(up + 1):
                x, y = (x0 + x1) / 2 + (i - across / 2) * 0.25, (y0 + y1) / 2 + (j - up / 2) * 0.25
                if inner.covers(Point(x, y)) and all(math.dist((x, y), _xy(light)) >= LIGHT_GAP_M for light in lights):
                    ranked.append(((round(centre.distance(Point(x, y)), 2), round(y, 3), round(sign * x, 3)),
                                   {"room_id": room_id, "x_m": round(x, 4), "y_m": round(y, 4), "height_m": height}))
    return min(ranked, key=lambda item: item[0])[1] if ranked else None


def _cameras(geometry: Mapping[str, Any], floor_id: str, outline: _Outline, shapes: Mapping[str, Polygon],
             kinds: Mapping[str, str], sign: float) -> list[Row]:
    """One camera over each outside door of the lowest floor, and one that sees the car space."""
    walls = {str(w["id"]): w for w in geometry["walls"]}
    rows: list[Row] = []
    for opening in sorted(geometry["openings"], key=lambda o: str(o.get("id") or "")):
        if opening["floor_id"] != floor_id or opening["opening_type"] != "door":
            continue
        wall = walls[_host(opening)]
        (x0, y0), (ux, uy), _length = _wall_axis(wall)
        at = float(opening["position_along_wall_m"]) + float(opening["width_m"]) / 2
        x, y = x0 + ux * at, y0 + uy * at
        sides = [n for n in ((-uy, ux), (uy, -ux))
                 if not outline.body.covers(Point(x + n[0] * 0.35, y + n[1] * 0.35))]
        if len(sides) != 1:
            continue
        spot = {"x_m": round(x + sides[0][0] * WALL_OFFSET_M, 4), "y_m": round(y + sides[0][1] * WALL_OFFSET_M, 4)}
        if any(math.dist(_xy(spot), _xy(other)) < 0.50 for other in rows):
            continue
        inside = min((key for key in shapes if kinds[key] not in OPEN_ROOMS),
                     key=lambda key: (round(shapes[key].distance(
                         Point(x - sides[0][0] * 0.35, y - sides[0][1] * 0.35)), 3), key))
        head = float(opening.get("sill_height_m") or 0) + float(opening.get("height_m") or 0)
        rows.append({**spot, "id": f"CAM-{opening['id']}", "room_id": inside, "host_wall_id": str(wall["id"]),
                     "height_m": round(max(CAMERA_HEIGHT_M, head + 0.20), 3), "watches": "door"})
    for room_id, shape in sorted(shapes.items()):
        if kinds[room_id] not in CAR_ROOMS or any(shape.buffer(0.30).covers(Point(_xy(row))) for row in rows):
            continue
        spot_on = outline.ring.interpolate(outline.ring.project(shape.centroid))
        rows.append({"x_m": round(float(spot_on.x), 4), "y_m": round(float(spot_on.y), 4), "id": f"CAM-{room_id}",
                     "room_id": room_id, "host_wall_id": None, "height_m": CAMERA_HEIGHT_M, "watches": "car"})
    return sorted(rows, key=lambda row: (round(sign * row["x_m"], 3), round(row["y_m"], 3)))


def communication_layout(
    geometry: Mapping[str, Any], devices: Iterable[Mapping[str, Any]], *, run_id: str, columns: Sequence[XY] = (),
) -> Row | None:
    """Place the points of every floor and the rack that all cables return to. None without placed outlets."""
    devices = [d for d in devices if d.get("room_id")]
    outlets = [d for d in devices if d["type"] == "receptacle"]
    if not outlets or not geometry.get("rooms") or not geometry.get("walls"):
        return None
    head: Row = {"schema": SCHEMA, "run_id": run_id, "status": "PRELIMINARY", "installation_verified": False,
                 "assumptions": ASSUMPTIONS, "holds": HOLDS}
    sign = -1.0 if (geometry.get("pilot_layout") or {}).get("mirror_x") is True else 1.0
    try:
        return {**head, **_place(geometry, devices, outlets, columns, sign)}
    except LayoutInputMissing as error:
        return {**head, "rack": None, "points": [], "gaps": [], "missing": str(error)}


def _place(geometry: Mapping[str, Any], devices: Sequence[Mapping[str, Any]], outlets: Sequence[Mapping[str, Any]],
           columns: Sequence[XY], sign: float) -> Row:
    floors = sorted(geometry["floors"], key=lambda f: int(f["floor_number"]))
    kinds = {str(r["id"]): _kind(r) for r in geometry["rooms"]}
    names = {str(r["id"]): str(r["name"]) for r in geometry["rooms"]}
    shapes = {key: _polygon(geometry, key) for key in kinds}
    walls = {str(w["id"]): w for w in geometry["walls"]}
    lights = [d for d in devices if d["type"] == "light" and d.get("mounting_height_m") is not None]
    on_floor = {f["id"]: [str(r["id"]) for r in geometry["rooms"] if r["floor_id"] == f["id"]] for f in floors}
    spans: dict[Any, list[LineString]] = {f["id"]: [] for f in floors}
    for opening in geometry["openings"]:
        (x, y), (ux, uy), _length = _wall_axis(walls[_host(opening)])
        low = float(opening["position_along_wall_m"])
        high = low + float(opening["width_m"])
        spans[opening["floor_id"]].append(LineString([(x + ux * low, y + uy * low), (x + ux * high, y + uy * high)]))

    def outlet_spot(room_id: str, floor_id: str, half: float, gap: float, taken: Sequence[XY]) -> Row | None:
        own = [o for o in outlets if str(o["room_id"]) == room_id]
        if not own:
            return None
        near = [_xy(d) for d in devices if str(d["room_id"]) == room_id and d["type"] != "light"]
        spots = _wall_spots(room_id, shapes[room_id], geometry["walls"], spans[floor_id], columns, half)
        return _nearest_outlet(spots, own, [*near, *taken], gap, sign)

    ground = floors[0]
    rack: Row | None = None
    for kind in RACK_ROOMS:
        for room_id in sorted((key for key in on_floor[ground["id"]] if kinds[key] == kind), key=lambda key: names[key]):
            if rack is None and (spot := outlet_spot(room_id, ground["id"], RACK_HALF_M, RACK_GAP_M, ())):
                rack = {**spot, "id": "RACK", "mark": "RK-01", "room_id": room_id, "floor_id": ground["id"],
                        "height_m": RACK_HEIGHT_M}
    if rack is None:
        raise LayoutInputMissing("ไม่มีผนังว่างข้างเต้ารับชั้นล่างสำหรับตู้พักสาย")

    points: list[Row] = []
    gaps: list[Row] = []
    for floor in floors:
        fid = floor["id"]
        outline = _Outline(geometry, fid)
        stairs = [Polygon(shape) for shape in stair_outlines(geometry, int(floor["floor_number"]))]
        here: list[Row] = []
        for room_id in on_floor[fid]:
            if kinds[room_id] not in DATA_ROOMS:
                continue
            taken = [_xy(rack)] if rack["room_id"] == room_id else []
            spot = outlet_spot(room_id, fid, OUTLET_HALF_M, OUTLET_GAP_M, taken)
            if spot is None:
                gaps.append({"kind": "data_tv", "room_id": room_id, "floor_id": fid,
                             "reason": f"{names[room_id]} ไม่มีผนังว่างข้างเต้ารับ"})
                continue
            here.append({**spot, "kind": "data_tv", "id": f"DT-{room_id}", "room_id": room_id,
                         "height_m": OUTLET_HEIGHT_M})
        dry = [(key, shapes[key]) for key in on_floor[fid] if kinds[key] not in OPEN_ROOMS | WET_ROOMS]
        for stair in stairs:
            dry = [(key, shape.difference(stair)) for key, shape in dry]
        wifi = _wifi_spot(dry, outline.body.centroid, lights, sign)
        if wifi:
            here.append({**wifi, "kind": "wifi", "id": f"AP-{fid}", "host_wall_id": None})
        else:
            gaps.append({"kind": "wifi", "room_id": None, "floor_id": fid,
                         "reason": f"ชั้น {floor['floor_number']} ไม่มีที่ว่างหรือระดับฝ้าสำหรับ WiFi"})
        here.sort(key=lambda row: (round(sign * row["x_m"], 3), round(row["y_m"], 3)))
        if floor is ground:
            own = {key: shapes[key] for key in on_floor[fid]}
            here += [{**row, "kind": "cctv"} for row in _cameras(geometry, fid, outline, own, kinds, sign)]
        for row in here:
            path = _path(row, floor, rack, ground, lights)
            points.append({**row, "floor_id": fid, "cables": CABLES[row["kind"]], "path": path,
                           "length_m": round(math.fsum(math.dist(a, b) for a, b in pairwise(path)), 3) if path else None})
    counts = dict.fromkeys(KINDS, 0)
    for point in points:
        counts[point["kind"]] += 1
        point["mark"] = f"{KINDS[point['kind']]}-{counts[point['kind']]:02d}"
    return {"rack": rack, "points": points, "gaps": gaps, "quantities": quantities(points)}


def _path(point: Row, floor: Mapping[str, Any], rack: Row, ground: Mapping[str, Any],
          lights: Sequence[Mapping[str, Any]]) -> list[list[float]] | None:
    """Up from the rack to the ceiling of the floor, square across, then to the point. House levels in metres."""
    heights = [float(light["mounting_height_m"]) for light in lights if light["floor_id"] == floor["id"]]
    if not heights:
        return None
    level = float(floor["level_z_m"])
    ceiling = round(level + max(heights), 4)
    x, y = _xy(rack)
    u, v = _xy(point)
    corners = [(x, y, round(float(ground["level_z_m"]) + rack["height_m"], 4)), (x, y, ceiling), (u, y, ceiling),
               (u, v, ceiling), (u, v, round(level + point["height_m"], 4))]
    path = [corners[0]]
    for corner in corners[1:]:
        if math.dist(corner, path[-1]) > 1e-3:
            path.append(corner)
    return [list(corner) for corner in path] if len(path) > 1 else None


def quantities(points: Sequence[Mapping[str, Any]]) -> Row:
    """Counts and lengths of the drawn points. A missing length leaves the total open."""
    known = all(point["length_m"] is not None for point in points)
    runs = [float(point["length_m"]) for point in points] if known else []
    cable = math.fsum(length * point["cables"] for length, point in zip(runs, points, strict=False))
    return {
        "points": {kind: sum(point["kind"] == kind for point in points) for kind in KINDS},
        "cables": sum(int(point["cables"]) for point in points),
        "conduit_m": round(math.fsum(runs), 1) if known else None,
        "cable_m": round(cable, 1) if known else None,
        "cable_with_spare_m": math.ceil(cable * (1 + SPARE) - 1e-6) if known else None,
    }


def scope_note(layout: Mapping[str, Any] | None, code: str, *, priced: bool = False) -> str:
    """The drawn quantity of one optional price scope. The owner still chooses whether to add it."""
    if not layout or not layout.get("points"):
        return ""
    counts = layout["quantities"]["points"]
    chosen = ("data_tv", "wifi") if code == "DATA" else ("cctv",) if code == "CCTV" else ()
    rows = [point for point in layout["points"] if point["kind"] in chosen]
    if not rows:
        return ""
    total = quantities(rows)
    text = f" แบบ E4 วางร่างไว้ {sum(counts[kind] for kind in chosen)} จุด"
    if total["cable_m"] is not None:
        text += f" สาย Cat6 รวมเผื่อประมาณ {total['cable_with_spare_m']} ม."
    if priced:
        text += " งบรวมตู้ เต้ารับ สาย ท่อ และค่าเดินสายแล้ว เพิ่มเฉพาะตัวอุปกรณ์หรือจุดใหม่"
    return text
