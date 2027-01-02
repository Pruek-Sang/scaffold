"""Pump bypass, treatment tank vent, cleanouts, traps and flexible joints of one drafted site.

Only a Run that froze `site_parts` gets them. Each part takes its place from the designed pipes,
the walls and the openings. A part without a clear place states the reason and is never drawn.
"""
from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from itertools import pairwise
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.bim_lapin.axis_distances import XYZ, segment_distance
from app.services.bim_lapin.pipe_route_review import FITTING_M, cut_at_joint
from app.services.sanitary_route_design import CLEARANCE_M, VENT_ABOVE_ROOF_M, NoRoute, _at_opening, _corners, _legs

if TYPE_CHECKING:
    from app.services.sanitary_site_works import _Site

VERSION = 1
STORM = 1  # Revision of the rain drains. A Run without it was issued before they existed.
XY = tuple[float, float]
BYPASS = "SW-05"
TANK_VENT = "SV-01"
TANK_VENT_DN = 50
BESIDE_RISER_M = (0.25, 0.0), (-0.25, 0.0), (0.0, 0.25), (0.35, 0.0), (-0.35, 0.0), (0.0, 0.35), (0.5, 0.0), (-0.5, 0.0)
VENT_OFF_WALL_M = (0.04, 0.09, 0.14)  # Ground beams and columns can stand proud of the wall.
VENT_FROM_OPENING_M = 3.0
VENT_ABOVE_OPENING_M = 0.9
VENT_LOWEST_M = 3.0
CLEANOUT_APART_M = 0.6
BODY_CLEAR_M = 0.05
# Interior Ministry notice, Royal Gazette 30 August 2567, clause 6: tank vent of 50 mm, separate from the building vents.
VENT_RULE = "https://download.asa.or.th/03media/04law/cba/ma/ma67-02.pdf"
ASSUMPTIONS = {
    "tank_vent_nominal_mm": TANK_VENT_DN, "tank_vent_rule": VENT_RULE,
    "tank_vent_from_openings_m": VENT_FROM_OPENING_M, "tank_vent_above_openings_m": VENT_ABOVE_OPENING_M,
    "tank_vent_above_roof_m": VENT_ABOVE_ROOF_M, "tank_vent_lowest_end_m": VENT_LOWEST_M,
}
HOLDS = [
    "บายพาสปั๊มต้องยืนยันแรงดันประปาและข้อกำหนดของการประปาก่อนใช้ เช็ควาล์ว CV-02 ต้องกันน้ำย้อนเข้าท่อสาธารณะ",
    "ปลายท่ออากาศถังบำบัดต้องทวนกับหน้าต่างของบ้านข้างเคียงและทิศลม",
    "ช่องล้างท่อในบ้านต้องทวนตำแหน่งฝากับผิวพื้นและเครื่องเรือน",
]


def frozen_choice(configuration: Mapping[str, Any] | None) -> dict[str, Any]:
    """Drainage answers of the Brief, copied once into the Run."""
    from app.services.sanitary_products import selected_codes
    from app.services.soakaway import INPUT_FIELDS, PUBLIC_DRAIN_FIELD

    fields = (configuration or {}).get("fields") or {}
    values = {key: (fields.get(path) or {}).get("value") for key, path in INPUT_FIELDS.items()}
    return {"version": VERSION, "storm": STORM, "public_drain": (fields.get(PUBLIC_DRAIN_FIELD) or {}).get("value"),
            # The listed drain has its own odour seal, so a second trap must not follow it.
            "sealed_floor_drain": "floor_drain" in selected_codes(configuration),
            **{key: value for key, value in values.items() if value is not None}}


def add_site_parts(site: _Site, works: dict[str, Any], sanitary: dict[str, Any], choice: dict[str, Any],
                   rain: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Extend the drafted works. The pipes that are already drafted keep their place."""
    if choice.get("version") != VERSION:
        raise ValueError("Unknown site parts revision")
    from app.services.sanitary_site_works import SiteInputMissing
    from app.services.soakaway import design_soakaway

    result: dict[str, Any] = {**works, "nodes": [*works["nodes"]], "pipes": [*works["pipes"]]}
    missing: dict[str, str] = {}
    result["soakaway"] = design_soakaway(site, result, sanitary, choice)
    for name, build in (("bypass", _bypass), ("tank_vent", _tank_vent)):
        try:
            part = build(site, result)
        except (SiteInputMissing, NoRoute) as reason:
            missing[name] = str(reason)
            continue
        result["nodes"] += part["nodes"]
        result["pipes"] += part["pipes"]
        result["valves"] = [*(result.get("valves") or []), *part.get("valves", [])]
    cleanouts = _cleanouts(site)
    result["nodes"] += [row.pop("node") for row in cleanouts]
    if "storm" in choice:
        _add_storm(site, result, choice["storm"], rain or {})
    result["parts"] = {
        "version": VERSION, "cleanouts": cleanouts, "traps": _traps(site, choice), "flexible_joints": _joints(site, result),
        "missing": missing, "assumptions": ASSUMPTIONS, "holds": HOLDS, "under_house": _under_house(site, result),
    }
    return result


def _add_storm(site: _Site, result: dict[str, Any], version: Any, rain: Mapping[str, float]) -> None:
    """Rain drains of their own, after every other pipe has its place."""
    from app.services.sanitary_site_works import SiteInputMissing
    from app.services.site_storm_drainage import design_storm

    if version != STORM:
        raise ValueError("Unknown storm drainage revision")
    try:
        storm = design_storm(site, result, rain)
    except (SiteInputMissing, NoRoute) as reason:
        result["storm"] = {"version": STORM, "missing": str(reason)}
        return
    if storm is not None:
        result["nodes"] += storm.pop("nodes")
        result["pipes"] += storm.pop("pipes")
        result["storm"] = storm


def _ground(site: _Site) -> Any:
    """The plan of the house, with its rooms filled."""
    return unary_union([Polygon(part.exterior) for part in getattr(site.walls, "geoms", [site.walls])])


def _under_house(site: _Site, works: dict[str, Any]) -> list[dict[str, Any]]:
    """Length of each buried site pipe below the house, where a repair has to open the floor."""
    ground = _ground(site)
    rows: list[dict[str, Any]] = []
    for pipe in works["pipes"]:
        length = math.fsum(
            LineString([site.lot.local(*a[:2]), site.lot.local(*b[:2])]).intersection(ground).length
            for a, b in pairwise(pipe["points"]) if max(a[2], b[2]) < 0 and a[:2] != b[:2])
        if length > 0.1:
            rows.append({"id": pipe["id"], "length_m": round(length, 2)})
    return rows


def _radius(site: _Site, material: str | None, dn: int) -> float:
    pipe: Any = SimpleNamespace(material=material, diameter_mm=dn)
    return dn / 2000 if material is None else site.router.radius(pipe)


def _bodies(site: _Site, works: dict[str, Any]) -> list[tuple[str, Any, float, float]]:
    """Plan shape and levels of the equipment that stands on the site."""
    rows = []
    for node in works["nodes"]:
        s, v = site.lot.local(node["x_m"], node["y_m"])
        if node["kind"] in {"storage_tank", "treatment_tank", "soakaway_pit"}:
            rows.append((node["id"], Point(s, v).buffer(node["diameter_m"] / 2), node["bottom_m"], node["top_m"]))
        elif node["kind"] == "inspection_chamber":
            half = node["side_m"] / 2
            rows.append((node["id"], box(s - half, v - half, s + half, v + half), node["level_m"] - 0.1, 0.05))
        elif node["kind"] == "pump":
            rows.append((node["id"], box(s - 0.15, v - 0.15, s + 0.15, v + 0.15), node["level_m"] - 0.15, node["level_out_m"]))
    return rows


def _clear_of_site(
    site: _Site, works: dict[str, Any], points: list[XYZ], radius: float, joints: dict[str, XYZ], skip: tuple[str, ...] = (),
) -> bool:
    """Test one path against the drafted site pipes and equipment. Joined pipes share only their fitting."""
    path = points
    for joint in joints.values():
        if math.dist(path[-1], joint) < 1e-3:
            path = cut_at_joint(path, joint, 2 * radius + FITTING_M + CLEARANCE_M)
        elif math.dist(path[0], joint) < 1e-3:
            path = cut_at_joint(path[::-1], joint, 2 * radius + FITTING_M + CLEARANCE_M)[::-1]
    for a, b in _legs(path):
        for row in works["pipes"]:
            need = radius + _radius(site, row["material"], row["diameter_mm"]) + CLEARANCE_M
            for c, d in pairwise(row["points"]):
                if segment_distance(a, b, tuple(c), tuple(d))[0] < need - 1e-6:
                    return False
        leg = LineString([site.lot.local(*a[:2]), site.lot.local(*b[:2])])
        for key, shape, low, high in _bodies(site, works):
            if (key not in skip and max(a[2], b[2]) + radius > low and min(a[2], b[2]) - radius < high
                    and leg.distance(shape) < radius + BODY_CLEAR_M):
                return False
    return True


def _inside_lot(site: _Site, points: list[XYZ]) -> bool:
    return all(0.05 <= s <= site.lot.width - 0.05 and 0 <= v <= site.lot.depth - 0.05
               for s, v in (site.lot.local(*p[:2]) for p in points))


def _at_ground_door(site: _Site, points: list[XYZ]) -> bool:
    """A pipe near the floor must not cross in front of a door."""
    low = {"openings": [row for row in site.scene.get("openings") or [] if float(row["z_bottom_m"]) < site.floor + 0.1]}
    for a, b in pairwise(points):
        if max(a[2], b[2]) < -0.1:
            continue
        steps = max(1, math.ceil(math.dist(a[:2], b[:2]) / 0.1))
        if any(_at_opening(low, (a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps), site.storey["id"])
               for k in range(steps + 1)):
            return True
    return False


def _plan(start: XY, end: XY, lanes_s: list[float], lanes_v: list[float]) -> Iterator[tuple[XY, ...]]:
    for v in (start[1], end[1], *lanes_v):
        yield _corners([start, (start[0], v), (end[0], v), end])
    for s in (start[0], end[0], *lanes_s):
        yield _corners([start, (s, start[1]), (s, end[1]), end])


def _run(path: tuple[XY, ...]) -> float:
    return math.fsum(math.dist(a, b) for a, b in pairwise(path))


def _bypass(site: _Site, works: dict[str, Any]) -> dict[str, Any]:
    """Join the buried incoming line to the pump riser, past the pump valve and its check valve."""
    from app.services.sanitary_site_works import BURIED_WATER_M, WATER_ABOVE_DRAIN_M, SiteInputMissing, _pipe

    pipes = {row["id"]: row for row in works["pipes"]}
    if not {"SW-02", "SW-04"} <= pipes.keys():
        raise SiteInputMissing("ยังไม่มีแนวท่อประปาเข้าถังและแนวหลังปั๊มครบ")
    lot, wide = site.lot, site.wide
    incoming, feed = pipes["SW-02"], pipes["SW-04"]
    radius = _radius(site, feed["material"], feed["diameter_mm"])
    rises = [(tuple(a), tuple(b)) for a, b in pairwise(feed["points"]) if a[:2] == b[:2]]
    tees: list[tuple[int, float, XY, float, tuple[XY, ...]]] = []
    if rises:
        foot, head = max(rises, key=lambda leg: abs(leg[1][2] - leg[0][2]))
        tees += [(0, lift, lot.local(*foot[:2]), round(foot[2] + lift, 4), BESIDE_RISER_M)
                 for lift in (0.4, 0.3, 0.5, 0.6, 0.8, 1.0) if foot[2] + lift <= head[2] - 0.2]
    # A drain can lie between the incoming line and the riser. The level pipe before the riser takes the tee then.
    for a, b in pairwise(feed["points"]):
        length = math.dist(a, b)
        if abs(a[2] - b[2]) > 1e-6 or length < 0.8:
            continue
        (as_, av), (bs, bv) = lot.local(*a[:2]), lot.local(*b[:2])
        steps = int((length - 0.6) / 0.2)
        for k in range(steps + 1):
            t = (0.4 + 0.2 * k) / length
            across = (av - bv) / length, (bs - as_) / length
            tees.append((1, 0.0, (as_ + (bs - as_) * t, av + (bv - av) * t), round(a[2], 4),
                         tuple((across[0] * off, across[1] * off) for off in (0.25, -0.25, 0.35, -0.35, 0.5, -0.5))))
    if not tees:
        raise SiteInputMissing("ท่อหลังปั๊มสั้นกว่าที่ต่อบายพาสได้")
    tank = next(n for n in works["nodes"] if n["id"] == "WT-01")
    (hub_s, hub_v), half = lot.local(tank["x_m"], tank["y_m"]), tank["diameter_m"] / 2 + BODY_CLEAR_M + radius + 0.05
    # A buried joint outside the house can be dug up. One below the floor is the last choice.
    ground = _ground(site)
    starts: list[XY] = []
    for a, b in pairwise(incoming["points"]):
        length = math.dist(a, b)
        if max(a[2], b[2]) > -BURIED_WATER_M + 1e-6 or length < 0.5:
            continue
        steps = max(1, int((length - 0.4) / 0.2))
        for k in range(steps + 1):
            t = (0.2 + (length - 0.4) * k / steps) / length
            starts.append(lot.local(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    routes = []
    for kind, lift, tee, level, offsets in tees:
        for ds, dv in offsets:
            rise = tee[0] + ds, tee[1] + dv
            for start in starts:
                below = ground.covers(Point(start))
                for path in _plan(start, rise, [hub_s - half, hub_s + half], [hub_v - half, hub_v + half]):
                    rank = (below, kind, round(_run(path), 3), len(path), lift, math.hypot(ds, dv), round(rise[0] * wide, 3),
                            tuple((round(s * wide, 3), round(v, 3)) for s, v in path))
                    routes.append((rank, path, rise, tee, level))
    seen: dict[tuple[XY, ...], bool] = {}
    tried = set()
    for (below, *_), path, rise, tee, level in sorted(routes, key=lambda row: row[0]):
        if len(path) < 2 or (path, level) in tried:
            continue
        tried.add((path, level))
        # A line over or beside a drain keeps the same height rule as the incoming line.
        if path not in seen:
            seen[path] = any(
                LineString(path).distance(line) < WATER_ABOVE_DRAIN_M and -BURIED_WATER_M < top + WATER_ABOVE_DRAIN_M
                for line, top in site.drains)
        if seen[path]:
            continue
        points = lot.world([*((*p, -BURIED_WATER_M) for p in path), (*rise, level), (*tee, level)])
        if (not _inside_lot(site, points) or _at_ground_door(site, points)
                or not _clear_of_site(site, works, points, radius, {"from": points[0], "to": points[-1]})
                or site.router.blocked_by(points, radius, "site-water") is not None):
            continue
        return {
            "nodes": [site.node("BP-01", "bypass_tee", "สามทางบายพาสก่อนถังน้ำ", "supply", path[0], -BURIED_WATER_M,
                                under_house=below),
                      site.node("BP-02", "bypass_tee", "สามทางบายพาสหลังปั๊ม", "supply", tee, level)],
            "pipes": [_pipe(BYPASS, "supply", "BP-01", "BP-02", feed["diameter_mm"], feed["material"], None, points)],
            "valves": ["V-05 และเช็ควาล์ว CV-02 บนบายพาส ปิดไว้ เปิดเมื่อปั๊มเสีย"],
        }
    raise SiteInputMissing("ไม่มีแนวบายพาสที่พ้นถัง ปั๊ม ประตู ท่อระบายและโครงสร้าง")


def _tank_vent(site: _Site, works: dict[str, Any]) -> dict[str, Any]:
    """Vent of the treatment tank along a house wall, away from the openings and over the roof."""
    from app.services.sanitary_site_works import SiteInputMissing

    tank = next((n for n in works["nodes"] if n["id"] == "ST-01"), None)
    if tank is None:
        raise SiteInputMissing("ยังไม่มีตำแหน่งถังบำบัด")
    radius = _radius(site, "PVC", TANK_VENT_DN)
    ts, tv = site.lot.local(tank["x_m"], tank["y_m"])
    for off in VENT_OFF_WALL_M:
        if drafted := _vent_beside(site, works, tank, radius, (ts, tv), off):
            return drafted
    raise SiteInputMissing("ไม่มีแนวผนังที่ท่ออากาศถังบำบัดขึ้นพ้นหลังคาโดยห่างช่องเปิด")


def _vent_beside(
    site: _Site, works: dict[str, Any], tank: dict[str, Any], radius: float, start: XY, off: float,
) -> dict[str, Any] | None:
    from app.services.sanitary_site_works import _pipe

    lot, wide, (ts, tv) = site.lot, site.wide, start
    faces = site.walls.buffer(radius + off, join_style="mitre")
    found: dict[XY, None] = {}
    for k in range(-30, 31):
        for ray in (LineString([(ts, tv + k * 0.2), (ts + side * 8, tv + k * 0.2)]) for side in (1, -1)):
            _hit(found, ray, faces)
        for ray in (LineString([(ts + k * 0.2 * wide, tv), (ts + k * 0.2 * wide, tv + side * 8)]) for side in (1, -1)):
            _hit(found, ray, faces)
    upper = [Polygon([p[:2] for p in row["exterior_m"]]) for row in site.scene.get("slabs") or []
             if float(row["z_top_m"]) > site.floor + 1]
    level = round(max(tank["top_m"], tank["top_m"] + 0.12), 4)
    reach = tank["diameter_m"] / 2 - radius - 0.05
    routes = []
    for rise in found:
        for path in _plan((ts, tv), rise, [], []):
            if len(path) < 2:
                continue
            first = math.dist(path[0], path[1])
            if first <= reach:
                continue
            exit_at = tuple(p + (q - p) * reach / first for p, q in zip(path[0], path[1], strict=True))
            rank = round(_run(path), 3), len(path), round(rise[0] * wide, 3), round(rise[1], 3)
            routes.append((rank, (exit_at, *path[1:]), rise))
    for _, path, rise in sorted(routes, key=lambda row: row[0]):
        x, y, _ = lot.world([(*rise, 0.0)])[0]
        if any(shape.buffer(radius).covers(Point(x, y)) for shape in upper) or any(
                _at_opening(site.scene, (x, y), row["id"]) for row in site.scene["storeys"]):
            continue
        run, points = 0.0, [(*path[0], tank["top_m"]), (*path[0], level)]
        for a, b in pairwise(path):
            run += math.dist(a, b)
            points.append((*b, round(level + run / 100, 4)))  # Condensate returns to the tank.
        end = _vent_end(site, x, y)
        world = lot.world([*points, (*rise, end)])
        if (not _inside_lot(site, world) or _at_ground_door(site, world[1:-1])
                or not _clear_of_site(site, works, world, radius, {}, skip=("ST-01",))
                or site.router.blocked_by(world, radius, "site-vent") is not None):
            continue
        return {
            "nodes": [site.node("VT-01", "tank_vent", f"ปลายท่ออากาศถังบำบัด DN{TANK_VENT_DN}", "vent", rise, end)],
            "pipes": [_pipe(TANK_VENT, "vent", "ST-01", "VT-01", TANK_VENT_DN, "PVC", "1:100", world)]}
    return None


def _hit(found: dict[XY, None], ray: LineString, faces: Any) -> None:
    crossed = ray.intersection(faces)
    if not crossed.is_empty and not faces.covers(Point(ray.coords[0])):
        start = Point(ray.coords[0])
        place = min((p for part in getattr(crossed, "geoms", [crossed]) for p in part.coords),
                    key=lambda p: start.distance(Point(p)))
        found[round(place[0], 4), round(place[1], 4)] = None


def _vent_end(site: _Site, x: float, y: float) -> float:
    ends = [VENT_LOWEST_M]
    try:
        ends.append(site.router.roof_underside(x, y) + 0.05 + VENT_ABOVE_ROOF_M)
    except NoRoute:
        pass  # No roof covers this wall.
    for row in site.scene.get("openings") or []:
        angle, half = math.radians(row["angle_deg"]), row["width_m"] / 2
        cx, cy = row["center_m"][:2]
        width = LineString([(cx - half * math.cos(angle), cy - half * math.sin(angle)),
                            (cx + half * math.cos(angle), cy + half * math.sin(angle))])
        if width.distance(Point(x, y)) < VENT_FROM_OPENING_M:
            ends.append(float(row["z_bottom_m"]) + float(row["height_m"]) + VENT_ABOVE_OPENING_M)
    return round(max(ends), 3)


def _cleanouts(site: _Site) -> list[dict[str, Any]]:
    """Head of the house main, foot of each soil or waste riser and every sharp turn of the main."""
    wanted: list[tuple[str, Any, XYZ, XYZ]] = []
    drains = [p for p in site.router.pipes if p.group == "drain"]
    mains = [p for p in drains if p.segment.fixture_id is None and not p.segment.is_interfloor_riser]
    for pipe in mains:
        wanted.append(("ต้นท่อเมน", pipe, pipe.points[0], pipe.points[1]))
        for a, b, c in zip(pipe.points, pipe.points[1:], pipe.points[2:], strict=False):
            u, w = [(q[0] - p[0], q[1] - p[1]) for p, q in ((a, b), (b, c))]
            size = math.hypot(*u) * math.hypot(*w)
            if size > 1e-6 and (u[0] * w[0] + u[1] * w[1]) / size < math.cos(math.radians(46)):
                wanted.append(("จุดเลี้ยวเกิน 45°", pipe, b, c))
    for pipe in drains:
        if pipe.segment.is_interfloor_riser:
            foot = min(pipe.points, key=lambda p: p[2])
            wanted.append(("โคนท่อดิ่ง", pipe, foot, foot))
    fixtures = [site.lot.local(f.x_m, f.y_m) for f in site.model.fixtures
                if f.floor_number == site.storey["floor_number"]]
    rows: list[dict[str, Any]] = []
    for reason, pipe, point, onward in wanted:
        if any(math.dist(point, row["axis_m"]) < CLEANOUT_APART_M for row in rows):
            continue
        length = math.dist(point, onward)
        place, ready = point, False
        for k in range(9):
            if k and 0.1 * k > length - 0.1:
                break
            part = 0.1 * k / length if k else 0.0
            at = (point[0] + (onward[0] - point[0]) * part, point[1] + (onward[1] - point[1]) * part,
                  point[2] + (onward[2] - point[2]) * part)
            spot = site.lot.local(*at[:2])
            if (site.walls.distance(Point(spot)) >= 0.12 and all(math.dist(spot, f) >= 0.3 for f in fixtures)):
                place, ready = at, True
                break
        inside = _room(site, place)
        top = site.floor if inside else 0.0
        if top - place[2] < 0.05:
            continue
        key = f"CO-{len(rows) + 1:02d}"
        rows.append({
            "id": key, "pipe": pipe.segment.segment_id, "reason": reason, "dn_mm": pipe.segment.diameter_mm,
            "material": pipe.segment.material, "axis_m": [round(v, 4) for v in place], "room": inside,
            "extension_m": round(top - place[2], 3), "place_checked": ready,
            "node": site.node(key, "cleanout", f"ช่องล้างท่อ {reason}", "drain", site.lot.local(*place[:2]), top,
                              segment_id=pipe.segment.segment_id)})
    return rows


def _room(site: _Site, point: XYZ) -> str | None:
    for space in site.scene.get("spaces") or []:
        if space.get("floor_id", site.storey["id"]) == site.storey["id"] and Polygon(
                [p[:2] for p in space["polygon_m"]]).buffer(0.06).covers(Point(point[:2])):
            return str(space.get("name") or space["id"])
    return None


def _traps(site: _Site, choice: dict[str, Any]) -> list[dict[str, Any]]:
    """One water seal for every fixture. A closet and a sealed grate already have theirs."""
    rows = []
    for fixture in sorted(site.model.fixtures, key=lambda f: f.fixture_id):
        own = ("ในตัวโถ" if fixture.fixture_type == "water_closet" else
               "ในตะแกรงกันกลิ่น ห้ามใส่ซ้ำ" if fixture.fixture_type == "floor_drain" and choice.get("sealed_floor_drain")
               else None)
        rows.append({"fixture_id": fixture.fixture_id, "tag": fixture.display_id or fixture.fixture_id,
                     "fixture_type": fixture.fixture_type, "floor_number": fixture.floor_number,
                     "x_m": round(fixture.x_m, 4), "y_m": round(fixture.y_m, 4), "dn_mm": fixture.drain_diameter_mm,
                     "integral": own, "kind": "ดักกลิ่นในตัว" if own else "P-trap มีช่องล้าง"})
    return rows


def _joints(site: _Site, works: dict[str, Any]) -> list[dict[str, Any]]:
    """The treatment tank settles apart from the house, so both of its drain connections stay flexible."""
    tank = next((n for n in works["nodes"] if n["id"] == "ST-01"), None)
    first = next((p for p in works["pipes"] if p["from"] == "ST-01" and p["system"] == "drain"), None)
    main = next((p for p in site.router.pipes if p.group == "drain" and p.segment.fixture_id is None
                 and not p.segment.is_interfloor_riser), None)
    if tank is None or first is None or main is None:
        return []
    return [{"id": key, "pipe": pipe, "place": place, "dn_mm": dn, "x_m": xyz[0], "y_m": xyz[1], "z_m": round(xyz[2], 4)}
            for key, pipe, place, dn, xyz in (
                ("FJ-01", main.segment.segment_id, "ท่อเข้าถังบำบัด", main.segment.diameter_mm, main.points[-1]),
                ("FJ-02", first["id"], "ท่อออกถังบำบัด", first["diameter_mm"], first["points"][0]))]


def checked_parts(works: dict[str, Any] | None) -> dict[str, Any] | None:
    """Read the frozen parts for a document. Reject a register that no longer agrees with the works."""
    parts: dict[str, Any] | None = (works or {}).get("parts")
    if works is None or parts is None:
        return None
    places = {row["id"] for row in works["nodes"]}
    pipes = {row["id"] for row in works["pipes"]}
    if (parts.get("version") != VERSION or {row["id"] for row in parts["cleanouts"]} != {
            row["id"] for row in works["nodes"] if row["kind"] == "cleanout"}
            or (BYPASS in pipes) != ({"BP-01", "BP-02"} <= places) or (BYPASS in pipes) == ("bypass" in parts["missing"])
            or (TANK_VENT in pipes) != ("VT-01" in places) or (TANK_VENT in pipes) == ("tank_vent" in parts["missing"])):
        raise ValueError("Site parts differ from the drafted works")
    return parts


def part_lines(works: dict[str, Any] | None, book: dict[str, Any]) -> tuple[list[tuple[str, str, float, str, str, str]], list[str]]:
    """Priced quantities as ref, name, quantity, unit, rate code and basis, and the refs without a rate."""
    from app.services.soakaway import RING_M

    parts = checked_parts(works)
    if not parts:
        return [], []
    assert works is not None
    lines, gaps = [], []

    def put(ref: str, name: str, quantity: float, unit: str, code: str, basis: str) -> None:
        if code in book["rates"]:
            lines.append((ref, name, quantity, unit, code, basis))
        else:
            gaps.append(ref)

    for row in parts["cleanouts"]:
        put(f"cleanout.{row['id']}", f"ช่องล้างท่อ {row['id']} DN{row['dn_mm']}", 1, "each", f"CLEANOUT-{row['dn_mm']}",
            f"วาย 45° ข้องอ 45° และฝาเกลียว บนท่อ {row['pipe']}")
        put(f"cleanout.pipe.{row['id']}", f"ท่อขึ้นช่องล้าง {row['id']}", row["extension_m"], "m", f"PIPE-PVC-{row['dn_mm']}",
            "ระยะจากแกนท่อถึงผิวฝา")
    for row in parts["traps"]:
        if row["integral"] is None:
            put(f"trap.{row['fixture_id']}", f"P-trap DN{row['dn_mm']} {row['tag']}", 1, "each", f"P-TRAP-{row['dn_mm']}",
                "หนึ่งชุดต่อจุด ถ้าชุดอ่างมีท่อดักกลิ่นมาด้วยให้ตัดออก")
    for row in parts["flexible_joints"]:
        put(f"flexible_joint.{row['id']}", f"ข้อต่ออ่อน {row['id']} DN{row['dn_mm']}", 1, "each", f"FLEX-{row['dn_mm']}",
            f"{row['place']} บน {row['pipe']}")
    for row in works["pipes"]:
        if row["id"] == TANK_VENT:
            put("tank_vent.SV-01", f"ท่ออากาศถังบำบัด DN{row['diameter_mm']}", row["length_m"], "m",
                f"PIPE-{row['material']}-{row['diameter_mm']}", "ตามแนวแกนท่อ ไม่รวมข้องอและตัวรัด")
    for row in works["nodes"]:
        if row["kind"] == "soakaway_pit":
            size = f"{row['diameter_m'] * 100:.0f}"
            put(f"soakaway.ring.{row['id']}", f"วงบ่อซึม {row['id']} Ø{size} ซม.",
                math.ceil((row["top_m"] - row["bottom_m"]) / RING_M - 1e-9), "each", f"SOAKAWAY-RING-{size}",
                "วงสูง 30 ซม. ปัดจำนวนซื้อขึ้น ปรับวงบนให้พอดี ห้ามขุดลึกกว่าแบบ ไม่รวมขุดดิน เจาะรู และหินรอบบ่อ")
            put(f"soakaway.lid.{row['id']}", f"ฝาบ่อซึม {row['id']} Ø{size} ซม.", 1, "each", f"SOAKAWAY-LID-{size}",
                "ฝาไม่มีรู หนึ่งฝาต่อบ่อ")
    return lines, gaps
