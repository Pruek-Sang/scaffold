"""Measure usability points of any planned house from its frozen Run.

Every rule reads geometry only: no house name, no fixed coordinate and no change to the design. A row gives the
place, the measured value and the limit with its source. Without a sourced limit the row says so and waits.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from math import hypot
from types import SimpleNamespace
from typing import Any

from shapely import get_coordinates
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.entry_stair import FLUSH_M
from app.services.calculators.roof_beam_boxes import beams_through_ceilings
from app.services.calculators.terrace_deck import opening_line, room_rings, terrace_decks, wall_line
from app.services.wall_spans import openings_by_host, solid_wall_spans

Row = dict[str, Any]
SCHEMA = "scaffold.design_checks/1"
TOUCH_MM = 0.5
REACH_MM = 50_000.0
OPEN_ROOMS = {"parking", "garage", "carport", "terrace", "balcony"}
CIRCULATION = {"hallway", "corridor", "landing", "foyer"}
CHECKS = {
    "DOOR_LEAF_PASSAGE": ("ทางเดินที่เหลือข้างบานประตูที่เปิดอยู่", "กลับด้านเปิด ใช้บานเลื่อน หรือขยายทางเดิน"),
    "OPEN_EDGE": ("ขอบเปิดที่ยังไม่มีราวกันตกในข้อมูล", "เพิ่มราวพร้อมจุดยึด หรือปิดช่องด้วยผนัง"),
    "COLUMN_WALL_GAP": ("ช่องแคบระหว่างเสากับผนัง", "ปิดช่องให้ชนผนัง ขยับผนัง หรือให้วิศวกรทบทวนตำแหน่งเสา"),
    "FOOTING_PLACE": ("ฐานรากที่ซ้อนกันหรือเลยแนวเขตที่ดิน", "ใช้ฐานร่วม ฐานตีนเป็ด หรือย้ายตำแหน่งโดยวิศวกร"),
    "WALL_THROUGH_ROOF": ("หัวผนังที่สูงเลยท้องหลังคา",
                          "ตัดหัวผนังตามลาดหลังคา ยกหลังคา หรือทำเป็นผนังกันตกพร้อมครอบกันซึม"),
    "GABLE_WALL_TYPE": ("พื้นที่ผนังปิดจั่วที่ยังไม่ได้ยืนยันชนิดวัสดุ",
                        "เลือกผนังก่อฉาบ ผนังเบา หรือแผ่นปิด แล้วตรวจปริมาณและราคาใน BOQ"),
    "DRIVE_SLOPE": ("ความชันทางรถ", "ยืดทางรถ ลดระดับพื้นจอด หรือยืนยันระดับถนนและดิน"),
    "OUTSIDE_DOOR_LEVEL": ("ประตูออกนอกบ้าน ที่จอดรถ หรือเฉลียง ที่ยังไม่มีขั้นหรือธรณี",
                           "ทำขั้น ทางลาด หรือธรณีกันน้ำ แล้วระบุระดับผิวทั้งสองฝั่ง"),
    "CLEAR_HEIGHT": ("ความสูงใต้ฝ้าและแถบใต้คานเทียบเป้าหมายห้อง", "ปรับแนวคานหรือระดับชั้นโดยวิศวกร หรือยอมรับแถบต่ำ"),
    "WET_ROOM_OUTLET": ("เต้ารับในห้องน้ำ ความสูงและระยะจากฝักบัว",
                        "ย้ายหรือยกเต้ารับ และกำหนดระดับกันน้ำโดยวิศวกรไฟฟ้า"),
    "DOORS_AND_FURNITURE": ("จำนวนประตูในห้องที่วางเครื่องเรือนหลักไม่ได้", "ลดหรือย้ายประตู หรือเปลี่ยนการใช้ห้อง"),
}
LIMIT_BASES = {
    "OWNER_DRAFT": "เกณฑ์ร่างของเจ้าของสำหรับทางเดิน วิศวกรต้องยืนยัน",
    "ROOM_TARGET": "เป้าหมายความสูงของห้องในข้อมูลรุ่นนี้",
    "MODEL_GEOMETRY": "ขนาดและตำแหน่งในแบบรุ่นนี้ ชิ้นงานสองชิ้นใช้ที่เดียวกันหรืออยู่นอกที่ดินไม่ได้",
}


def _row(code: str, floor: Row, place: str, at: Any, value: float, unit: str, *, ids: Iterable[object],
         limit: float | None = None, basis: str | None = None, note: str = "") -> Row:
    return {"code": code, "floor_number": int(floor["floor_number"]), "place": place, "element_ids": [str(i) for i in ids],
            "at_mm": None if at is None else [round(at.x), round(at.y)], "value": round(value, 1), "unit": unit,
            "limit": limit, "limit_basis": basis, "status": "NEEDS_LIMIT" if limit is None else "OUTSIDE_LIMIT", "note": note}


def _solid(walls: Iterable[Row], openings: Sequence[Row]) -> Any:
    """Wall bodies of one floor. A cased or open side is a gap. A door or window still closes its wall."""
    bodies = []
    for wall in walls:
        half = 500 * float(wall["thickness_m"])
        gaps = [opening_line(wall, o).buffer(half + 1, cap_style="flat") for o in openings
                if str(o["wall_segment_id"]) == str(wall["id"]) and o["opening_type"] not in {"door", "window"}]
        bodies.append(wall_line(wall).buffer(half, cap_style="square").difference(unary_union(gaps)))
    return unary_union(bodies)


def _columns(geometry: Row, floor: Row) -> list[tuple[str, Polygon]]:
    rows = []
    for column in (geometry.get("ancillary_geometry") or {}).get("columns_v2") or []:
        if int(column.get("floor_number") or 0) == int(floor["floor_number"]) and column.get("section_width_m"):
            x, y = 1000 * float(column["x_m"]), 1000 * float(column["y_m"])
            w, d = 500 * float(column["section_width_m"]), 500 * float(column["section_depth_m"])
            rows.append((str(column.get("column_label") or column.get("id") or ""), box(x - w, y - d, x + w, y + d)))
    return rows


def _reverse_leaf(span: LineString, way: tuple[float, float], half: float, solid: Any,
                  room_id: str, rings: dict[str, Polygon], fixtures: Sequence[Row]) -> str:
    """Screen both opposite swings in plan, excluding the host wall thickness. Never edit the opening."""
    if room_id not in rings or span.length <= half + TOUCH_MM:
        return "รอรูปห้องฝั่งตรงข้าม"
    # Clip a disk to the quadrant between the closed leaf and its reversed tip.
    # Start at the inner wall face so the host itself cannot block both hands.
    x, y = way
    a, b = span.coords
    near = half + TOUCH_MM
    clip = Polygon([(a[0] - near * x, a[1] - near * y), (b[0] - near * x, b[1] - near * y),
                    (b[0] - span.length * x, b[1] - span.length * y), (a[0] - span.length * x, a[1] - span.length * y)])
    results = []
    for hand, hinge in zip(("ซ้าย", "ขวา"), span.coords, strict=True):
        sector = Point(hinge).buffer(span.length + 0.1, quad_segs=96).intersection(clip)
        hits = set()
        if not rings[room_id].buffer(TOUCH_MM).covers(sector):
            hits.add("พ้นห้อง")
        if solid.intersects(sector):
            hits.add("ผนัง/เสา")
        for fixture in fixtures:
            if str(fixture.get("room_id")) != room_id:
                continue
            counters = fixture.get("counters_m") or {}
            for part in ("side", "back"):
                rect = counters.get(part)
                if rect and sector.intersects(box(*(1000 * float(v) for v in rect))):
                    hits.add("เคาน์เตอร์")
            body = fixture.get("body_m")
            if not body or len(body) != 4:
                hits.add("ขาดขนาดสุขภัณฑ์")
            elif sector.intersects(box(*(1000 * float(v) for v in body))):
                hits.add({"shower": "ฝักบัว", "bathtub": "อ่างอาบน้ำ"}.get(str(fixture.get("kind")), "สุขภัณฑ์"))
        results.append(hand + " " + ("/".join(sorted(hits)) if hits else "ไม่พบชนในข้อมูล"))
    return "ลองกลับบาน " + " · ".join(results) + " ตรวจสุขภัณฑ์ เฟอร์นิเจอร์และทางเข้าก่อนเลือก"


def _door_passages(floor: Row, rooms: list[Row], rings: dict[str, Polygon], walls: dict[str, Row],
                   openings: Sequence[Row], solid: Any, fixtures: Sequence[Row]) -> tuple[int, list[Row]]:
    from app.services.bounded_relayout import THAI_MIN_CORRIDOR_CLEAR_WIDTH_M
    from app.services.generators.cad_package_contract import source_door_swing
    from app.services.generators.dxf_generator import _door_swing_geometry

    limit, count, rows = 1000 * THAI_MIN_CORRIDOR_CLEAR_WIDTH_M, 0, []
    halls = [room for room in rooms if room["room_type"] in CIRCULATION]
    names = {str(room["id"]): str(room["name"]) for room in rooms}
    for door in openings:
        wall, swing = walls.get(str(door["wall_segment_id"])), source_door_swing(door)
        if door["opening_type"] != "door" or wall is None or swing is None:
            continue
        span, (start, end) = opening_line(wall, door), wall_line(wall).coords
        length = Point(start).distance(Point(end))
        normal = -(end[1] - start[1]) / length, (end[0] - start[0]) / length
        if span.length <= TOUCH_MM:
            continue
        first, second = span.coords
        hinge, tip, _, _ = _door_swing_geometry(
            (first[0], first[1]), (second[0], second[1]), normal, span.length, swing)
        hall = next((room for room in halls if rings[str(room["id"])].contains(LineString([hinge, tip]).centroid)), None)
        if hall is None:
            continue
        count += 1
        way = (tip[0] - hinge[0]) / span.length, (tip[1] - hinge[1]) / span.length
        half = 500 * float(wall["thickness_m"])
        start_at = half + TOUCH_MM
        ray = LineString([(hinge[0] + d * way[0], hinge[1] + d * way[1]) for d in (start_at, REACH_MM)])
        if not ray.intersects(solid):
            continue
        # A leaf that reaches through a wall or column has zero clearance, even if its tip is beyond it.
        depth = ray.intersection(solid).distance(Point(hinge))
        left = max(0.0, depth - span.length)
        if left < limit - TOUCH_MM:
            other_id = next((key for key in (str(door.get("room_id")), str(door.get("connects_to_room_id")))
                             if key in names and key != str(hall["id"])), "")
            other = names.get(other_id, "")
            trial = _reverse_leaf(span, way, half, solid, other_id, rings, fixtures)
            rows.append(_row("DOOR_LEAF_PASSAGE", floor, f"{hall['name']} · ประตู {other}".strip(" ·"), Point(tip), left, "มม.",
                             ids=[door["id"], hall["id"]], limit=limit, basis="OWNER_DRAFT",
                             note=f"บาน {span.length:.0f} มม. ช่องแนวนี้เมื่อปิด {max(0.0, depth - half):.0f} มม. · {trial}"))
    return count, rows


def _open_edges(geometry: Row, floors: list[Row]) -> tuple[int, list[Row]]:
    from app.services.calculators.stair_detail import stair_details

    base, rows, count = min(1000 * float(f["level_z_m"]) for f in floors), [], 0
    for stair in stair_details(geometry):
        count += 1
        for edge in stair["edges"]:
            if (edge.get("guard") or {}).get("passed"):
                continue
            level = edge["level_mm"]
            floor = max((f for f in floors if 1000 * float(f["level_z_m"]) <= level + 1), key=lambda f: f["level_z_m"])
            rows.append(_row("OPEN_EDGE", floor, f"{stair['label']} · {'ชานบน' if edge['at'] == 'LANDING-TOP' else 'ชานพัก'}",
                             LineString(edge["line_mm"]).centroid, edge["length_mm"], "มม.", ids=[stair["shaft_id"]],
                             note=f"ตกได้สูง {edge['drop_mm']:.0f} มม."))
    by_number = {int(f["floor_number"]): f for f in floors}
    for deck in terrace_decks(geometry):
        if deck["level_mm"] <= base + 1:
            continue
        count += 1
        for side in deck["edges"]:
            if (side.get("guard") or {}).get("passed"):
                continue
            rows.append(_row("OPEN_EDGE", by_number[deck["floor_number"]], deck["name"], LineString(side["line_mm"]).centroid,
                             side["opening_mm"], "มม.", ids=[side["opening_id"]],
                             note=f"มีขอบทึบสูง {side['curb_mm']:.0f} มม. ยังไม่มีชนิดราวและจุดยึด"))
    return count, rows


def _column_gaps(floor: Row, rooms: list[Row], rings: dict[str, Polygon], columns: list[tuple[str, Polygon]],
                 solid: Any) -> tuple[int, list[Row]]:
    from app.services.bounded_relayout import THAI_MIN_CORRIDOR_CLEAR_WIDTH_M

    rows = []
    for label, shape in columns:
        gap = shape.distance(solid) if not solid.is_empty else REACH_MM
        # A gap wide enough to walk through is not a slit. A column that meets a wall has none.
        if TOUCH_MM < gap < 1000 * THAI_MIN_CORRIDOR_CLEAR_WIDTH_M:
            place = next((str(r["name"]) for r in rooms if rings[str(r["id"])].contains(shape.centroid)), "นอกห้อง")
            rows.append(_row("COLUMN_WALL_GAP", floor, f"{place} · เสา {label}".strip(), shape.centroid, gap, "มม.", ids=[label]))
    return len(columns), rows


def _heights(floor: Row, rooms: list[Row], rings: dict[str, Polygon], finishes: Mapping[str, Row],
             targets: Mapping[str, float], beams: Sequence[Row] = ()) -> tuple[int, list[Row]]:
    count, rows = 0, []
    for room in rooms:
        key = str(room["id"])
        finish = finishes.get(key)
        if finish is None:
            continue
        target = targets.get(key)
        strips = [(str(d.get("beam_code") or d["drop_id"]), float(d["height_above_floor_mm"]), Polygon(d["polygon_mm"]).centroid)
                  for d in finish.get("beam_drops") or []]
        main = [("", float(finish["height_above_floor_mm"]), rings[key].representative_point())] if finish.get(
            "height_above_floor_mm") else []
        for beam, height, at in [*main, *strips]:
            count += 1
            if (target is None and not beam) or (target is not None and height >= target - TOUCH_MM):
                continue
            rows.append(_row("CLEAR_HEIGHT", floor, f"{room['name']}{f' · ใต้คาน {beam}' if beam else ' · ฝ้าหลัก'}", at, height,
                             "มม.", ids=[key, *([beam] if beam else [])], limit=target,
                             basis=None if target is None else "ROOM_TARGET"))
        for through in (b for b in beams if b["room_id"] == key):
            # The board cannot be built where a beam passes through it, whatever the target of the room.
            count += 1
            rows.append(_row("CLEAR_HEIGHT", floor, f"{room['name']} · คาน {through['beam_code']} ต่ำกว่าฝ้า", Point(through["at_mm"]),
                             through["height_mm"], "มม.", ids=[key, through["beam_code"]],
                             limit=float(finish["height_above_floor_mm"]), basis="MODEL_GEOMETRY", note="ยังไม่มีกล่องหุ้มคาน"))
    return count, rows


def _footings(floor: Row, footings: Sequence[Row], plot: Any) -> tuple[int, list[Row]]:
    """Bodies in plan. Footings at different depths still count: one would bear on or undermine the other."""
    bodies = []
    for footing in footings:
        (x, y), w, d = footing["center_m"], 500 * float(footing["width_m"]), 500 * float(footing["length_m"])
        bodies.append((str(footing["code"]), box(1000 * x - w, 1000 * y - d, 1000 * x + w, 1000 * y + d)))
    rows = []

    def add(place: str, ids: list[str], shape: Any, note: str) -> None:
        x0, y0, x1, y1 = shape.bounds
        rows.append(_row("FOOTING_PLACE", floor, place, shape.centroid, min(x1 - x0, y1 - y0), "มม.", ids=ids, limit=0.0,
                         basis="MODEL_GEOMETRY", note=note))

    for index, (code, body) in enumerate(bodies):
        for other, there in bodies[index + 1:]:
            shared = body.intersection(there)
            if shared.area > TOUCH_MM * REACH_MM:
                add(f"ฐานราก {code} กับ {other}", [code, other], shared, f"ซ้อนกัน {shared.area / 1e6:.2f} ตร.ม. ในผัง")
        outside = body.difference(plot) if plot is not None else None
        if outside is not None and outside.area > TOUCH_MM * REACH_MM:
            add(f"ฐานราก {code}", [code], outside, "เลยแนวเขตที่ดิน")
    return len(bodies), rows


def _walls_through_roof(floor: Row, walls: Iterable[Row], faces: Sequence[Row],
                        by_host: Mapping[str, Sequence[Row]]) -> tuple[int, list[Row]]:
    """Intersect each solid wall span with the underside of each roof face in world metres."""
    planes = []
    for face in faces:
        points, normal = face.get("vertices_wcs_m") or [], face.get("normal") or (0, 0, 0)
        if len(points) > 2 and abs(float(normal[2])) > 1e-6:
            planes.append((Polygon([(p[0], p[1]) for p in points]), points[0], normal))

    count, rows = 0, []
    for wall in walls:
        sx, sy = wall["start_m"][:2]
        ex, ey = wall["end_m"][:2]
        length = float(wall.get("length_m", hypot(ex - sx, ey - sy)))
        if length < 0.02:
            continue
        ux, uy = (ex - sx) / length, (ey - sy) / length
        half = float(wall.get("thickness_m", 0.0)) / 2
        count += 1
        worst, note = 5.0, ""
        at: Point | None = None
        for span in solid_wall_spans(length, float(wall["height_m"]), by_host.get(str(wall["id"]), ())):
            base = float(wall["z_bottom_m"]) + span.bottom
            head = base + span.height
            axis = LineString([(sx + ux * t, sy + uy * t) for t in (span.start, span.end)])
            footprint = axis.buffer(half, cap_style="flat") if half > 0 else axis
            for shape, origin, normal in planes:
                if not shape.intersects(footprint):
                    continue
                # An adjoining roof may terminate along the centre line of a taller wall.
                if shape.touches(axis) and shape.intersection(axis).length > 0:
                    continue
                overlap = shape.intersection(footprint)
                if (half > 0 and not overlap.area) or not overlap.length:
                    continue
                # A planar face reaches its lowest height at a vertex of the clipped footprint.
                for x, y in get_coordinates(overlap):
                    fall = normal[0] * (x - origin[0]) + normal[1] * (y - origin[1])
                    under = origin[2] - fall / normal[2]
                    delta = 1000 * (head - under)
                    if under > base and delta > worst:
                        worst, at = float(delta), Point(x * 1000, y * 1000)
                        note = f"หัวผนัง {head:+.3f} ม. · ท้องหลังคา {under:+.3f} ม."
        if at is not None:
            place = "ผนังภายนอก" if wall.get("is_exterior") else "ผนังภายใน"
            rows.append(_row("WALL_THROUGH_ROOF", floor, place, at, worst, "มม.", ids=[wall["id"]], limit=0.0,
                             basis="MODEL_GEOMETRY", note=note))
    return count, rows


def _gable_walls(floor: Row, gables: Sequence[Row]) -> tuple[int, list[Row]]:
    """Closure walls that the model adds between the wall heads and a gable roof. No budget row prices them."""
    rows = []
    for wall in gables:
        (x0, y0), (x1, y1) = wall["start_m"], wall["end_m"]
        rows.append(_row(
            "GABLE_WALL_TYPE", floor, "ผนังปิดจั่ว", Point(500 * (x0 + x1), 500 * (y0 + y1)),
            Polygon(wall["profile_sz_m"]).area, "ตร.ม.", ids=[wall["id"]],
            note=f"ยาว {float(wall['length_m']):.2f} ม. สูงสุด {float(wall['max_height_m']):.2f} ม. "
                 f"เหนือ {float(wall['z_bottom_m']):+.3f} ม."))
    return len(rows), rows


def _wet_outlets(floor: Row, rooms: list[Row], devices: Sequence[Row], fixtures: Sequence[Row]) -> tuple[int, list[Row]]:
    """Outlets in a bathroom, with the drawn level and the plan distance to the nearest shower. No limit is assumed."""
    count, rows = 0, []
    for room in rooms:
        key = str(room["id"])
        showers = [box(*(1000 * float(v) for v in f["body_m"])) for f in fixtures
                   if str(f["room_id"]) == key and f["kind"] in {"shower", "bathtub"}]
        if room["room_type"] != "bathroom" and not showers:
            continue
        for device in devices:
            if device["type"] != "receptacle" or str(device.get("room_id")) != key or device.get("mounting_height_m") is None:
                continue
            count += 1
            at = Point(1000 * float(device["x_m"]), 1000 * float(device["y_m"]))
            note = (f"ห่างขอบฝักบัวในผัง {min(s.distance(at) for s in showers):.0f} มม." if showers
                    else "ไม่มีตำแหน่งฝักบัวในข้อมูล")
            rows.append(_row("WET_ROOM_OUTLET", floor, f"{room['name']} · {device['label']}", at,
                             1000 * float(device["mounting_height_m"]), "มม.", ids=[device["id"]], note=note))
    return count, rows


def _outside_door_levels(floor: Row, rooms: list[Row], openings: Sequence[Row], walls: Mapping[str, Row],
                         outside: Row | None) -> tuple[int, list[Row]]:
    """Doors to the ground without steps, and doors to an open room whose sill stops no water."""
    named = {str(r["id"]): r for r in rooms}
    count, rows = 0, []
    for opening in openings:
        if opening["opening_type"] != "door":
            continue
        wall = walls[str(opening["wall_segment_id"])]
        sides = [named[k] for k in (str(opening.get("room_id")), str(opening.get("connects_to_room_id"))) if k in named]
        inside = [r for r in sides if r["room_type"] not in OPEN_ROOMS]
        at, sill = opening_line(wall, opening).interpolate(0.5, normalized=True), 1000 * float(opening.get("sill_height_m") or 0)
        place = " · ".join(str(r["name"]) for r in sides)
        if len(sides) == 2 and len(inside) == 1:
            count += 1
            if sill <= TOUCH_MM:
                rows.append(_row("OUTSIDE_DOOR_LEVEL", floor, place, at, sill, "มม.", ids=[opening["id"]],
                                 note="พื้นสองฝั่งอยู่ระดับเดียวกันในแบบ และยังไม่มีธรณี"))
        elif wall.get("is_exterior") and inside and outside is not None:
            count += 1
            rise = 1000 * float(floor["level_z_m"]) + sill - outside["ground_mm"]
            if str(opening["id"]) not in outside["stepped"] and rise > 1000 * FLUSH_M:
                rows.append(_row("OUTSIDE_DOOR_LEVEL", floor, place, at, rise, "มม.", ids=[opening["id"]],
                                 note="พื้นในสูงกว่าดินร่างนอกบ้าน และแบบยังไม่มีขั้นหรือทางลาดที่ประตูนี้"))
    return count, rows


def _doors_and_furniture(floor: Row, rooms: list[Row], openings: Sequence[Row], furniture: Sequence[Row],
                         rings: dict[str, Polygon]) -> tuple[int, list[Row]]:
    from app.services.generators.floor_plan_references import furniture_problems

    rows = []
    for room in rooms:
        key = str(room["id"])
        found = furniture_problems([SimpleNamespace(room_id=key, room_type=room["room_type"], name=room["name"])], furniture)
        doors = [o for o in openings if o["opening_type"] != "window"
                 and key in {str(o.get("room_id")), str(o.get("connects_to_room_id"))}]
        if found:
            rows.append(_row("DOORS_AND_FURNITURE", floor, str(room["name"]), rings[key].representative_point(), len(doors),
                             "ช่อง", ids=[key, *(o["id"] for o in doors)], note=found[0].removeprefix("ตรวจ: ")))
    return len(rooms), rows


def design_checks(geometry: Row, *, furniture: Sequence[Row] | None = None, finishes: Iterable[Row] = (),
                  targets: Iterable[Row] = (), drives: Sequence[Row] | None = None, footings: Sequence[Row] | None = None,
                  plot: Any = None, outside: Row | None = None, roof: Sequence[Row] | None = None, bodies: Sequence[Row] = (),
                  body_openings: Sequence[Row] = (),
                  devices: Sequence[Row] | None = None, fixtures: Sequence[Row] = (), gables: Sequence[Row] = ()) -> Row:
    """Rows for each rule, with the number of places measured. `None` input means that rule was not measured."""
    walls = {str(w["id"]): w for w in geometry["walls"]}
    rings = room_rings(geometry)
    floors = sorted(geometry["floors"], key=lambda f: int(f["floor_number"]))
    by_room = {str(f["room_id"]): f for f in finishes}
    aims = {str(t["room_id"]): 1000 * float(t["target_m"]) for t in targets if t.get("target_m")}
    pierced = beams_through_ceilings(geometry, by_room.values())
    by_host = openings_by_host(body_openings)
    counts: dict[str, int | None] = dict.fromkeys(CHECKS, 0)
    rows: list[Row] = []

    def add(code: str, result: tuple[int, list[Row]]) -> None:
        counts[code] = (counts[code] or 0) + result[0]
        rows.extend(result[1])

    for floor in floors:
        key = str(floor["id"])
        here = {i: w for i, w in walls.items() if str(w["floor_id"]) == key}
        openings = [o for o in geometry["openings"] if str(o["wall_segment_id"]) in here]
        rooms = [r for r in geometry["rooms"] if str(r["floor_id"]) == key and str(r["id"]) in rings]
        columns = _columns(geometry, floor)
        solid = _solid(here.values(), openings)
        add("DOOR_LEAF_PASSAGE", _door_passages(
            floor, rooms, rings, here, openings, unary_union([solid, *(shape for _, shape in columns)]), fixtures))
        add("COLUMN_WALL_GAP", _column_gaps(floor, rooms, rings, columns, solid))
        add("CLEAR_HEIGHT", _heights(floor, rooms, rings, by_room, aims, pierced))
        if roof:
            add("WALL_THROUGH_ROOF", _walls_through_roof(
                floor, [w for w in bodies if int(w["floor_number"]) == int(floor["floor_number"])], roof, by_host))
            add("GABLE_WALL_TYPE", _gable_walls(
                floor, [w for w in gables if int(w["floor_number"]) == int(floor["floor_number"])]))
        add("OUTSIDE_DOOR_LEVEL", _outside_door_levels(floor, rooms, openings, here, outside if floor is floors[0] else None))
        if devices:
            add("WET_ROOM_OUTLET", _wet_outlets(floor, rooms, devices, fixtures))
        if furniture is not None:
            add("DOORS_AND_FURNITURE", _doors_and_furniture(
                floor, rooms, openings, [p for p in furniture if str(p["floor_id"]) == key], rings))
    add("OPEN_EDGE", _open_edges(geometry, floors))
    if footings:
        add("FOOTING_PLACE", _footings(floors[0], footings, plot))
    else:
        counts["FOOTING_PLACE"] = None
    if not roof:
        counts["WALL_THROUGH_ROOF"] = counts["GABLE_WALL_TYPE"] = None
    if not devices:
        counts["WET_ROOM_OUTLET"] = None
    if furniture is None:
        counts["DOORS_AND_FURNITURE"] = None
    counts["DRIVE_SLOPE"] = None if drives is None else len(drives)
    for drive in drives or ():
        if abs(drive["rise_mm"]) > TOUCH_MM:
            at = Point(sum(drive["x_mm"]) / 2, sum(drive["y_mm"]) / 2)
            area = abs((drive["x_mm"][1] - drive["x_mm"][0]) * (drive["y_mm"][1] - drive["y_mm"][0])) / 1e6
            rows.append(_row("DRIVE_SLOPE", floors[0], "ทางรถ", at, drive["slope_percent"], "%", ids=[drive["opening_id"]],
                             note=f"สูงต่าง {drive['rise_mm']:.0f} มม. ในระยะ {drive['length_mm']:.0f} มม. ระดับดินเป็นค่าร่าง "
                                  f"พื้นที่ทางรถ {area:.2f} ตร.ม. ราคาดูแผ่นงบประมาณทั้งหลัง"))
    return {"schema": SCHEMA, "status": "PRELIMINARY_NOT_FOR_CONSTRUCTION", "limit_bases": LIMIT_BASES, "checks": [
        {"code": code, "title": title, "options": options, "measured": counts[code],
         "rows": [row for row in rows if row["code"] == code]} for code, (title, options) in CHECKS.items()]}


def _outside(scene: Row) -> Row:
    from app.services.calculators.stair_components import entry_stairs
    from app.services.generators.elevation_material_sheets import ground_level

    return {"ground_mm": ground_level(scene), "stepped": {row["opening_id"] for row in entry_stairs(scene)}}


def outside_door_levels(geometry: Row, scene: Row) -> list[Row]:
    """The door rows alone, for a document that does not need the other checks."""
    rows: list[Row] = []
    for index, floor in enumerate(sorted(geometry["floors"], key=lambda f: int(f["floor_number"]))):
        key = str(floor["id"])
        walls = {str(w["id"]): w for w in geometry["walls"] if str(w["floor_id"]) == key}
        rows += _outside_door_levels(floor, [r for r in geometry["rooms"] if str(r["floor_id"]) == key],
                                     [o for o in geometry["openings"] if str(o["wall_segment_id"]) in walls], walls,
                                     _outside(scene) if index == 0 else None)[1]
    return rows


def run_design_checks(source: Any) -> Row | None:
    """Read one frozen Run through the same model that draws its sheets. None without frozen geometry."""
    from app.services.generators.floor_plan_pdf_generator import compile_plan_scene
    from app.services.generators.site_setting_out_sheet import read_site_setting_out

    spec = source.spec_json or {}
    geometry = spec.get("architecture_geometry")
    scene = compile_plan_scene(source)
    if not isinstance(geometry, dict) or scene is None:
        return None
    site = read_site_setting_out(source, scene)
    boundary = source.dxf_composition.site_boundary if source.dxf_composition else None
    plot = Polygon(boundary.vertices) if boundary is not None and len(boundary.vertices) > 2 else None
    return design_checks(
        geometry, furniture=scene["furniture"], finishes=(spec.get("architecture") or {}).get("ceiling_finishes") or (),
        targets=spec.get("brief_ceiling_targets") or (), drives=None if site is None else site["drives"],
        roof=scene.get("roof_planes"), bodies=scene.get("walls") or (), body_openings=scene.get("openings") or (),
        gables=scene.get("gable_walls") or (),
        footings=scene.get("foundations"),
        outside=_outside(scene),
        devices=((source.calc_results or {}).get("electrical") or {}).get("coordination_devices"),
        fixtures=(spec.get("sanitary_layout") or {}).get("fixtures") or (),
        plot=plot if plot is not None and plot.is_valid else None)
