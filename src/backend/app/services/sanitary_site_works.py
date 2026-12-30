"""Preliminary water and drainage works between the house pipes and the lot boundary.

The house routes end at a tank symbol and begin at a supply symbol. This step joins them to the
water connection, storage tank, pump, treatment tank, inspection chambers and the frontage. It
reads the designed house pipes and never moves them. Every body size, cover and gap below is a
drafting assumption. Public levels, ground levels and products are not known, so the result is
a coordination draft for an engineer. A lot that lacks an input keeps a stated reason instead.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable
from itertools import pairwise
from typing import Any

from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.bim_lapin.axis_distances import XYZ
from app.services.generators.sanitary_route_model import SanitaryRouteModel, SanitarySegment
from app.services.sanitary_route_design import CLEARANCE_M, NoRoute, _at_opening, _clean, _length, _Pipe, _Router, _slope

SCHEMA = "scaffold.sanitary_site_works/1"
XY = tuple[float, float]
BURIED_WATER_M = 0.35  # Depth of the incoming pipe axis below the ground datum.
WATER_ABOVE_DRAIN_M = 0.30  # Needed where the incoming pipe passes over or beside a drain.
CHAMBER_M = 0.60
CHAMBER_SPACING_M = 12.0
FRONT_CHAMBER_M = 0.80  # Distance of the last chamber from the frontage.
METER_M = 0.50
BODY_GAP_M = 0.30
TANKS_APART_M = 1.00
TREATMENT_DROP_M = 0.05  # Between the inlet and outlet axes of the treatment tank.
DRAIN_SLOPE = "1:100"
ASSUMPTIONS = {
    "ground_datum_m": 0.0, "incoming_axis_below_ground_m": BURIED_WATER_M,
    "water_above_drain_m": WATER_ABOVE_DRAIN_M, "chamber_side_m": CHAMBER_M,
    "longest_run_between_chambers_m": CHAMBER_SPACING_M, "treatment_inlet_to_outlet_drop_m": TREATMENT_DROP_M,
    "storage_tank_and_pump_base": "ground floor level",
    "tank_body": "width and height of a shop product of the same volume, else a cylinder enlarged by 10 percent",
}
# Product, width and height by kind and drafted litres. Read on homepro.co.th on 26 December 2026, not a selection.
# The 1,500 litre treatment tank is not sold in this range, so the next size sets the room it needs.
_SHOP = "https://www.homepro.co.th/p/"
BODIES: dict[tuple[str, int], tuple[str, float, float, str]] = {
    ("storage", 1000): ("DOS GREENERY 1000", 0.99, 1.57, _SHOP + "1138190"),
    ("storage", 1500): ("DOS CHABA 1500", 1.16, 1.75, _SHOP + "1165441"),
    ("treatment", 1500): ("DOS HERO 1600", 1.56, 1.41, _SHOP + "1138197"),
    ("treatment", 1600): ("DOS HERO 1600", 1.56, 1.41, _SHOP + "1138197"),
    ("treatment", 2000): ("DOS HERO 2000", 1.66, 1.54, _SHOP + "1138140"),
}
NO_STORM = "น้ำฝนไม่ต่อรวมกับแนวน้ำทิ้งนี้ ต้องออกแบบแยก"
HOLDS = [
    "ระดับและตำแหน่งท่อระบายสาธารณะ ถ้าไม่มีต้องออกแบบบ่อซึมจากผลทดสอบการซึม",
    "ระดับดินจริง ระดับฝาบ่อ และจุดต่อน้ำประปาจากการสำรวจ",
    "รุ่น ขนาดตัวถัง ปากท่อ ระดับติดตั้งและพื้นที่ซ่อมของถังน้ำ ปั๊ม ถังบำบัดและดักไขมัน",
    "วัสดุและชั้นท่อก่อนถังน้ำ ปลอกท่อใต้ทางรถ และระยะฝังกลบ",
    NO_STORM,
    "วิศวกรสุขาภิบาลตรวจและลงนาม",
]


class SiteInputMissing(Exception):
    """The lot or the house pipes lack an input that this draft must not guess."""


class _Lot:
    """Local axes of a rectangular lot: s along the road frontage and v into the lot."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        rows = sorted(rows, key=lambda row: row["vertex_order"])
        points = [(float(row["x_m"]), float(row["y_m"])) for row in rows]
        front = [i for i, row in enumerate(rows) if (row.get("properties") or {}).get("is_road_frontage")]
        if len(points) < 3 or len(front) != 1:
            raise SiteInputMissing("ไม่มีแนวเขตหรือด้านติดถนนเพียงด้านเดียว")
        (ax, ay), (bx, by) = points[front[0]], points[(front[0] + 1) % len(points)]
        self.width = math.dist((ax, ay), (bx, by))
        if self.width <= 0:
            raise SiteInputMissing("ด้านติดถนนไม่มีความยาว")
        ux, uy = (bx - ax) / self.width, (by - ay) / self.width
        inside = Polygon(points).representative_point()
        nx, ny = -uy, ux
        if (inside.x - ax) * nx + (inside.y - ay) * ny < 0:
            nx, ny = -nx, -ny
        # Left/right as seen from the road looking into the lot, independent
        # of whether the recorded boundary runs clockwise or anticlockwise.
        self.frontage_sign = 1 if ux * ny - uy * nx > 0 else -1
        self._matrix = [ux, uy, nx, ny, -(ax * ux + ay * uy), -(ax * nx + ay * ny)]
        self._axes = (ax, ay), (ux, uy), (nx, ny)
        shape = self.shape(Polygon(points))
        self.depth = shape.bounds[3]
        if abs(shape.area - self.width * self.depth) > 1e-3 or abs(shape.bounds[0]) > 1e-6:
            raise SiteInputMissing("ร่างนี้รองรับเฉพาะแปลงสี่เหลี่ยมมุมฉาก")

    def shape(self, geometry: Any) -> Any:
        return affine_transform(geometry, self._matrix)

    def local(self, x: float, y: float) -> XY:
        a, b, c, d, e, f = self._matrix
        return a * x + b * y + e, c * x + d * y + f

    def world(self, points: Iterable[XYZ]) -> list[XYZ]:
        (ax, ay), (ux, uy), (nx, ny) = self._axes
        return _clean((ax + s * ux + v * nx, ay + s * uy + v * ny, z) for s, v, z in points)


def _body(kind: str, litres: float) -> tuple[float, float, dict[str, Any]]:
    """Width, height and origin of the tank body. Without a product, a cylinder rounded up to 50 mm."""
    if product := BODIES.get((kind, int(litres))) if litres == int(litres) else None:
        name, width, height, url = product
        return width, height, {"body_model": name, "body_source": url}
    side = float(round(math.ceil((4 * litres / 1000 / math.pi) ** (1 / 3) * 1.1 / 0.05 - 1e-9) * 0.05, 2))
    return side, side, {"body_model": None, "body_source": None}


def _one_tank(row: Any, name: str) -> float:
    sizes = (row or {}).get("tank_unit_sizes_l") or []
    if len(sizes) != 1 or not math.isfinite(float(sizes[0])) or float(sizes[0]) <= 0:
        raise SiteInputMissing(f"ต้องระบุ{name}หนึ่งใบ")
    return float(sizes[0])


def _axis(segment: SanitarySegment) -> list[XYZ]:
    if len(segment.points) != len(segment.elevations_m) or any(z is None for z in segment.elevations_m):
        raise SiteInputMissing(f"{segment.segment_id} ยังไม่มีระดับ")
    return [(x, y, float(z or 0.0)) for (x, y), z in zip(segment.points, segment.elevations_m, strict=True)]


def _water_connection(rows: list[dict[str, Any]]) -> XY:
    found = []
    for row in rows:
        listed = (row.get("properties") or {}).get("utility_connections")
        found += [item for item in listed or [] if isinstance(item, dict)
                  and re.match("water", str(item.get("type") or item.get("feature_type") or ""))]
    if len(found) != 1:
        raise SiteInputMissing("ไม่มีจุดต่อน้ำประปาหนึ่งจุด")
    return float(found[0]["x_m"]), float(found[0]["y_m"])


def _pump(electrical: dict[str, Any]) -> tuple[XY, str]:
    found = [item for row in electrical.get("circuits") or [] if isinstance(row, dict)
             and (row.get("load_type") or row.get("type")) == "pump" for item in row.get("spatial_placements") or []]
    if len(found) != 1:
        raise SiteInputMissing("ไม่มีตำแหน่งปั๊มหนึ่งจุด")
    return (float(found[0]["x_m"]), float(found[0]["y_m"])), str(found[0].get("equipment_model") or "")


def design_site_works(
    rows: list[dict[str, Any]], scene: dict[str, Any], panel: dict[str, Any] | None,
    model: SanitaryRouteModel, sanitary: dict[str, Any], electrical: dict[str, Any],
    choice: dict[str, Any] | None = None, rain: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Draft drainage and water separately, so a missing input of one never hides the other.

    `choice` is the frozen `site_parts` of a Run. A Run without it keeps the works it was issued with.
    `rain` is the design flow in litres per minute at each ground pit of the roof.
    """
    works: dict[str, Any] = {"nodes": [], "pipes": []}
    missing: dict[str, str] = {}
    site = None
    try:
        site = _Site(rows, scene, panel, model)
    except (SiteInputMissing, NoRoute) as reason:
        missing = {"drainage": str(reason), "water": str(reason)}
    if site is not None:
        for name in ("drainage", "water"):
            try:
                part = site.drainage(sanitary) if name == "drainage" else site.water(rows, sanitary, electrical, works)
            except (SiteInputMissing, NoRoute) as reason:
                missing[name] = str(reason)
                continue
            works["nodes"] += part.pop("nodes")
            works["pipes"] += part.pop("pipes")
            works.update(part)
        if choice is not None and works["pipes"]:
            from app.services.sanitary_site_parts import add_site_parts

            works = add_site_parts(site, works, sanitary, choice, rain)
    status = "DRAFTED" if not missing else "PARTIAL" if works["pipes"] else "NEEDS_INPUT"
    # A lot that drains to its own pits does not wait for a public drain.
    pits = any(row["kind"] == "soakaway_pit" for row in works["nodes"])
    holds = HOLDS[1:] if pits else list(HOLDS)
    if (works.get("storm") or {}).get("lines"):
        holds[holds.index(NO_STORM)] = "แนวน้ำฝนนอกบ้านร่างแยกแล้ว แต่จุดรับน้ำและระดับจริงยังไม่ได้ตัดสินใจ"
    return {"schema": SCHEMA, "status": status, **works, "missing": missing,
            "assumptions": ASSUMPTIONS, "holds": holds, "construction_release": False}


class _Site:
    """The house bodies and pipes, and the side yard kept for each system."""

    def __init__(self, rows: list[dict[str, Any]], scene: dict[str, Any], panel: dict[str, Any] | None,
                 model: SanitaryRouteModel) -> None:
        self.lot = lot = _Lot(rows)
        self.scene, self.model = scene, model
        self.router = router = _Router(scene, panel)
        groups = {"supply": "supply", "vent": "vent"}
        router.pipes = [_Pipe(s, groups.get(s.system_class, "drain"), _axis(s), router.radius(s)) for s in model.segments]
        self.storey = min(scene["storeys"], key=lambda row: row["floor_number"])
        self.floor = float(self.storey["elevation_m"])
        self.walls = lot.shape(unary_union([
            LineString([w["start_m"][:2], w["end_m"][:2]]).buffer(w["thickness_m"] / 2, cap_style="square")
            for w in scene["walls"] if not w.get("floor_id") or w["floor_id"] == self.storey["id"]]))
        below = lot.shape(unary_union([body.footprint for body in router.solids if body.bottom < self.floor]))
        self.house = unary_union([below, self.walls])
        left, right = self.house.bounds[0], lot.width - self.house.bounds[2]
        if max(left, right) < CHAMBER_M + BODY_GAP_M or min(left, right) < BODY_GAP_M:
            raise SiteInputMissing("ลานข้างบ้านแคบกว่าที่วางแนวท่อและบ่อได้")
        # Drains take the wider side yard and the incoming water takes the other one.
        self.wide = 1 if right >= left else -1
        self.drain_s = lot.width - right / 2 if self.wide > 0 else left / 2
        self.water_s = left / 2 if self.wide > 0 else lot.width - right / 2
        self.inside = box(BODY_GAP_M, BODY_GAP_M, lot.width - BODY_GAP_M, lot.depth - BODY_GAP_M)
        self.treatment: Any = None
        # Plan line and highest level of every drain leg that the water line must respect.
        self.drains = [(LineString([lot.local(*a[:2]), lot.local(*b[:2])]), max(a[2], b[2]))
                       for p in router.pipes if p.group == "drain"
                       for a, b in pairwise(p.points) if a[:2] != b[:2]]

    def node(self, key: str, kind: str, name: str, system: str, place: XY, z: float, **more: Any) -> dict[str, Any]:
        x, y, _ = self.lot.world([(*place, 0.0)])[0]
        return {"id": key, "kind": kind, "name": name, "system": system, "x_m": x, "y_m": y,
                "level_m": round(z, 3), **more}

    def drainage(self, sanitary: dict[str, Any]) -> dict[str, Any]:
        """House main, treatment tank, a chamber at each turn, then the frontage."""
        lot, router, model, wide = self.lot, self.router, self.model, self.wide
        outlets = [n for n in model.nodes if n.node_type == "septic_tank"]
        mains = [p for p in router.pipes if p.group == "drain" and p.segment.fixture_id is None
                 and not p.segment.is_interfloor_riser]
        if len(outlets) != 1 or len(mains) != 1 or math.dist(
                mains[0].points[-1][:2], (outlets[0].x_m, outlets[0].y_m)) > 1e-3:
            raise SiteInputMissing("ท่อหลักในบ้านไม่จบที่ถังบำบัดหนึ่งจุด")
        main = mains[0]
        inlet_z = main.points[-1][2]
        (s0, v0), (s1, v1) = (lot.local(*p[:2]) for p in main.points[-2:])
        run = math.dist((s0, v0), (s1, v1))
        if run < 1e-3:
            raise SiteInputMissing("ช่วงเข้าถังบำบัดเป็นท่อดิ่ง")
        ds, dv = (s1 - s0) / run, (v1 - v0) / run
        if ds * wide < -0.5:
            raise SiteInputMissing("ท่อหลักเข้าถังบำบัดสวนกับทางออก")
        litres = _one_tank(sanitary.get("septic"), "ถังบำบัด")
        body, tall, origin = _body("treatment", litres)
        ts, tv = s1 + ds * body / 2, v1 + dv * body / 2
        treatment = Point(ts, tv).buffer(body / 2)
        if not self.inside.covers(treatment) or treatment.distance(self.house) < BODY_GAP_M:
            raise SiteInputMissing("ถังบำบัดชิดบ้านหรือแนวเขตเกินไป")
        start_s = ts + wide * body / 2
        if (self.drain_s - start_s) * wide < CHAMBER_M:
            raise SiteInputMissing("ไม่มีระยะจากถังบำบัดถึงบ่อตรวจแรก")
        across = max(1, math.ceil(abs(self.drain_s - start_s) / CHAMBER_SPACING_M - 1e-9))
        along = max(1, math.ceil((tv - FRONT_CHAMBER_M) / CHAMBER_SPACING_M - 1e-9))
        turns = [(start_s + (self.drain_s - start_s) * k / across, tv) for k in range(1, across + 1)]
        turns += [(self.drain_s, tv - (tv - FRONT_CHAMBER_M) * k / along) for k in range(1, along + 1)]
        stops: list[tuple[str, XY]] = [
            ("ST-01", (start_s, tv)), *((f"IC-{k:02d}", p) for k, p in enumerate(turns, 1)),
            ("OUT-01", (self.drain_s, 0.0))]
        fall, z = _slope(DRAIN_SLOPE), inlet_z - TREATMENT_DROP_M
        nodes = [self.node(
            "ST-01", "treatment_tank", f"ถังบำบัด {litres:g} ลิตร", "drain", (ts, tv), inlet_z,
            level_out_m=round(z, 3), diameter_m=body, top_m=round(inlet_z + 0.25, 3),
            bottom_m=round(inlet_z + 0.25 - tall, 3), **origin)]
        pipes, drains = [], []
        for number, ((first, a), (last, b)) in enumerate(pairwise(stops), 1):
            end = z - math.dist(a, b) * fall
            points = lot.world([(*a, z), (*b, end)])
            if blocked := router.blocked_by(points, main.radius, "site-drain"):
                raise SiteInputMissing(f"แนวระบายนอกบ้านชน {blocked}")
            pipes.append(_pipe(f"SD-{number:02d}", "drain", first, last, main.segment.diameter_mm,
                               main.segment.material, DRAIN_SLOPE, points))
            drains.append((LineString([a, b]), z))
            z = end
            nodes.append(self.node(last, "outfall", "ปลายระบาย รอจุดรับสาธารณะ", "drain", b, z) if last == "OUT-01"
                         else self.node(last, "inspection_chamber", "บ่อตรวจ", "drain", b, z,
                                        level_out_m=round(z, 3), side_m=CHAMBER_M))
        levels = {row["floor_number"]: float(row["elevation_m"]) for row in self.scene["storeys"]}
        sinks = [f for f in model.fixtures if f.fixture_type == "kitchen_sink"]
        nodes += [self.node(f"GT-{k:02d}", "grease_trap", "ดักไขมันใต้ซิงก์", "drain", lot.local(f.x_m, f.y_m),
                            levels[f.floor_number], fixture_id=f.fixture_id) for k, f in enumerate(sinks, 1)]
        self.treatment = treatment
        self.drains += drains
        septic = sanitary["septic"]
        return {"nodes": nodes, "pipes": pipes, "drain_side": "right" if wide * lot.frontage_sign > 0 else "left",
                "treatment": {
                    "occupants": (sanitary.get("demand_basis") or {}).get("occupants"),
                    "needed_l": septic.get("volume_l"), "litres": litres, "body_model": origin["body_model"],
                    **({"legal_minimum_l": septic["legal_minimum_l"],
                        "legal_governs": bool(septic["legal_minimum_l"])
                        and septic["legal_minimum_l"] > septic["calculated_volume_l"]}
                       if "legal_minimum_l" in septic else {}),
                    "lid_m": round(max(0.0, inlet_z + 0.25), 3),
                    "house_gap_m": round(treatment.distance(self.house), 3),
                    "boundary_gap_m": round(min(ts, lot.width - ts, tv, lot.depth - tv) - body / 2, 3)},
                # Cover to the crown, including the house outlet before the treatment drop.
                "shallowest_drain_cover_m": round(-max(
                    *(p[2] for p in main.points),
                    *(p[2] for pipe in pipes for p in pipe["points"]),
                ) - main.radius, 3)}

    def water(
        self, rows: list[dict[str, Any]], sanitary: dict[str, Any], electrical: dict[str, Any], drainage: dict[str, Any],
    ) -> dict[str, Any]:
        """Water connection, meter, storage tank, pump, then a tee on the ground-floor header."""
        lot, router, floor = self.lot, self.router, self.floor
        (px, py), pump_model = _pump(electrical)
        pump = ps, pv = lot.local(px, py)
        cs, cv = lot.local(*_water_connection(rows))
        if abs(cv) > 0.05 or not 0 < cs < lot.width:
            raise SiteInputMissing("จุดต่อน้ำประปาไม่อยู่บนด้านติดถนน")
        headers = [p for p in router.pipes if p.group == "supply" and p.segment.fixture_id is None
                   and not p.segment.is_interfloor_riser and p.segment.floor_number == self.storey["floor_number"]]
        if len(headers) != 1:
            raise SiteInputMissing("ไม่มีท่อเมนน้ำดีชั้นล่างหนึ่งแนว")
        header = headers[0]
        size, material = header.segment.diameter_mm, header.segment.material
        nominal = int((sanitary.get("route_constraints") or {}).get("main_supply_diameter_mm") or size)
        litres = _one_tank(sanitary.get("tank"), "ถังเก็บน้ำ")
        width, tall, origin = _body("storage", litres)
        (s, v), line, candidate = self._storage_place(pump, cs, width, tall, nominal / 2000, header.radius)
        # Keep the selected tank tapping, then check the entire route against both completed systems.
        outlet = (*lot.local(*candidate[0][:2]), candidate[0][2])
        feed = _feed(router, lot, self.scene, self.storey, header, self.walls, (ps, pv, floor + 0.5), header.radius,
                     self.wide)
        incoming = _pipe("SW-02", "supply", "WM-01", "WT-01", nominal, None, None, line[1:])
        discharge = _pipe("SW-04", "supply", "PU-01", "IN-01", size, material, None, feed)
        obstructions = {"nodes": drainage["nodes"], "pipes": [*drainage["pipes"], incoming, discharge]}
        suction = self._suction_route(outlet, (s, v), pump, header.radius, obstructions)
        return {
            "nodes": [
                self.node("CW-01", "water_connection", "จุดต่อน้ำประปา", "supply", (cs, 0.0), -BURIED_WATER_M),
                self.node("WM-01", "water_meter", "มิเตอร์และวาล์ว V-01", "supply", (cs, METER_M), -BURIED_WATER_M),
                self.node("WT-01", "storage_tank", f"ถังเก็บน้ำ {litres:g} ลิตร", "supply", (s, v), floor + 0.15,
                          diameter_m=width, top_m=round(floor + tall, 3), bottom_m=round(floor, 3), **origin),
                self.node("PU-01", "pump", f"ปั๊ม {pump_model}".strip(), "supply", pump, floor + 0.15,
                          level_out_m=round(floor + 0.5, 3)),
                self.node("IN-01", "house_entry", f"ต่อเข้า {header.segment.segment_id}", "supply",
                          lot.local(*feed[-1][:2]), feed[-1][2], segment_id=header.segment.segment_id),
            ],
            "pipes": [
                _pipe("SW-01", "supply", "CW-01", "WM-01", nominal, None, None, line[:2]),
                incoming,
                _pipe("SW-03", "supply", "WT-01", "PU-01", size, material, None, suction),
                discharge,
            ],
            "sleeves": self._sleeves("SW-04", feed),
            "valves": ["V-01 หลังมิเตอร์", "V-02 เข้าถังน้ำพร้อมลูกลอย", "V-03 ออกถังน้ำ",
                       "V-04 และเช็ควาล์ว CV-01 หลังปั๊ม"],
        }

    def _suction_route(
        self, outlet: XYZ, tank: XY, pump: XY, radius: float, obstructions: dict[str, Any],
    ) -> list[XYZ]:
        """Route SW-03 in the lot axes, retaining the tank tapping and the pump inlet level."""
        from app.services.sanitary_route_design import _plan_paths
        from app.services.sanitary_site_parts import _at_ground_door, _clear_of_site, _ground, _inside_lot

        start = outlet[:2]
        level = outlet[2]
        hub = Point(tank)
        tank_radius = math.dist(start, tank)
        gap = radius + CLEARANCE_M
        house = _ground(self) if not self.walls.is_empty else self.walls
        # A reflected lot must take the reflected detour when two paths cost the same.
        paths = sorted(_plan_paths(start, pump), key=lambda p: (
            round(_length(p), 4), len(p), tuple((round(s * self.wide, 4), v) for s, v in p),
        ))
        for path in paths:
            if len(path) < 2:
                continue
            points = self.lot.world([outlet, *((s, v, level) for s, v in path[1:-1]), (*pump, level)])
            if len(points) < 2 or not _inside_lot(self, points):
                continue
            local = [self.lot.local(x, y) for x, y, _ in points]
            axis = LineString(local)
            # Only the first leg starts on the tank skin. No later bend may enter either body.
            if (not axis.is_simple or axis.distance(hub) < tank_radius - 1e-4
                    or (not house.is_empty and axis.distance(house) < gap)
                    or len(local) > 2 and (LineString(local[1:]).distance(hub) < tank_radius + gap
                                          or LineString(local[:-1]).distance(Point(pump)) < 0.15 + gap)):
                continue
            if (_at_ground_door(self, points)
                    or self.router.blocked_by(points, radius, "site-water") is not None
                    or not _clear_of_site(self, obstructions, points, radius, {})):
                continue
            return points
        raise SiteInputMissing("SW-03 ไม่มีแนวท่อดูดจากถังถึงปั๊มที่พ้นตัวบ้าน ช่องเปิด โครงสร้างและท่ออื่น")

    def _sleeves(self, key: str, points: list[XYZ]) -> list[dict[str, Any]]:
        """Middle of every wall that a level leg passes, with the thickness to cross."""
        found: list[dict[str, Any]] = []
        for a, b in pairwise(points):
            crossed = LineString([self.lot.local(*a[:2]), self.lot.local(*b[:2])]).intersection(self.walls)
            for part in getattr(crossed, "geoms", [crossed]):
                if part.length > 0.01:
                    middle = part.interpolate(0.5, normalized=True)
                    x, y, z = self.lot.world([(middle.x, middle.y, a[2])])[0]
                    found.append({"id": f"SL-{len(found) + 1:02d}", "pipe": key, "x_m": x, "y_m": y,
                                  "level_m": round(z, 3), "wall_m": round(part.length, 3)})
        return found

    def _suction(self, tank: XY, pump: XY, width: float, radius: float) -> list[XYZ] | None:
        """The pipe from the tank to the pump: straight, or with one corner that keeps it outside the house walls."""
        passages = [Point(self.lot.local(*row["center_m"][:2])).buffer(row["width_m"] / 2)
                    for row in self.scene.get("openings") or [] if float(row["z_bottom_m"]) < self.floor + 0.1
                    and (not row.get("floor_id") or row["floor_id"] == self.storey["id"])]
        for corner in (None, (tank[0], pump[1]), (pump[0], tank[1])):
            way = [tank, *([corner] if corner else []), pump]
            first = math.dist(way[0], way[1])
            if first <= width / 2 + 0.05 or any(math.dist(a, b) < 0.05 for a, b in pairwise(way)):
                continue
            reach = width / 2 / first
            way[0] = tank[0] + (way[1][0] - tank[0]) * reach, tank[1] + (way[1][1] - tank[1]) * reach
            axis = LineString(way)
            if axis.distance(self.walls) < radius + CLEARANCE_M or any(axis.intersects(door) for door in passages):
                continue
            points = self.lot.world([(*p, self.floor + 0.15) for p in way])
            if self.router.blocked_by(points, radius, "site-water") is None:
                return points
        return None

    def _storage_place(self, pump: XY, entry_s: float, width: float, tall: float, radius: float,
                       suction_radius: float) -> tuple[XY, list[XYZ], list[XYZ]]:
        """Nearest tank position to the pump that stays clear and that both water lines can reach."""
        doors = [Point(self.lot.local(*row["center_m"][:2])).buffer(row["width_m"] / 2 + 0.6)
                 for row in self.scene.get("openings") or [] if float(row["z_bottom_m"]) < self.floor + 0.1
                 and (not row.get("floor_id") or row["floor_id"] == self.storey["id"])]
        steps = [(i / 10, j / 10) for i in range(-40, 41) for j in range(-40, 41)]
        for ds, dv in sorted(steps, key=lambda d: (round(math.hypot(*d), 6), -d[1], d[0] * self.wide)):
            s, v = pump[0] + ds, pump[1] + dv
            tank = Point(s, v).buffer(width / 2)
            if (math.hypot(ds, dv) < width / 2 + 0.35 or not self.inside.covers(tank)
                    or tank.distance(self.house) < BODY_GAP_M
                    or (self.treatment is not None and tank.distance(self.treatment) < TANKS_APART_M)
                    or any(tank.distance(line) < BODY_GAP_M for line, _ in self.drains)
                    or any(tank.intersects(door) for door in doors)):
                continue
            if ((suction := self._suction((s, v), pump, width, suction_radius)) is not None
                    and (line := self._incoming(s, v, entry_s, width, tall, radius)) is not None):
                return (s, v), line, suction
        raise SiteInputMissing("ไม่มีที่วางถังเก็บน้ำใกล้ปั๊มที่พ้นบ้าน ประตู และท่อระบาย")

    def _incoming(
        self, s: float, v: float, entry_s: float, width: float, tall: float, radius: float,
    ) -> list[XYZ] | None:
        """The buried line to one tank position, or None when it meets a drain or a structure."""
        side = 1 if self.water_s > s else -1
        near, top = s + side * (width / 2 + 0.15), self.floor + tall - 0.15
        if (self.water_s - near) * side < 0:
            return None
        # Keep the serviceable buried run outside the ground-floor envelope.
        # The original side yard can reach a tank on the far side via the rear yard.
        low, front, high, back = self.house.bounds
        clear = BODY_GAP_M + radius
        envelope = box(low, front, high, back).buffer(radius)
        start = [(entry_s, 0.0), (entry_s, METER_M), (self.water_s, METER_M)]
        paths = [[*start, (self.water_s, v), (near, v)]]
        for turn in (back + clear, front - clear):
            if METER_M < turn < self.lot.depth - clear:
                paths.append([*start, (self.water_s, turn), (near, turn), (near, v)])
        for buried in paths:
            if LineString(buried).intersects(envelope):
                continue
            if self._buried_obstruction(buried):
                continue
            points = self.lot.world([*((*p, -BURIED_WATER_M) for p in buried), (near, v, top),
                                     (s + side * width / 2, v, top)])
            if self.router.blocked_by(points, radius, "site-water") is None:
                return points
        return None

    def _buried_obstruction(self, buried: list[XY]) -> bool:
        for a, b in pairwise(buried):
            leg = LineString([a, b])
            if any(leg.distance(line) < WATER_ABOVE_DRAIN_M and -BURIED_WATER_M < level + WATER_ABOVE_DRAIN_M
                   for line, level in self.drains):
                return True
            if self.treatment is not None and leg.distance(self.treatment) < BODY_GAP_M:
                return True
        return False


def _pipe(key: str, system: str, first: str, last: str, dn: int, material: str | None, slope: str | None,
          points: list[XYZ]) -> dict[str, Any]:
    return {"id": key, "system": system, "from": first, "to": last, "diameter_mm": dn, "material": material,
            "slope": slope, "points": [list(p) for p in points], "length_m": round(_length(points), 3)}


def _feed(
    router: _Router, lot: _Lot, scene: dict[str, Any], storey: dict[str, Any], header: _Pipe, walls: Any,
    pump: XYZ, radius: float, wide: int,
) -> list[XYZ]:
    """Rise beside the wall behind the pump, pass the wall and end on a tee of the header."""
    ps, pv, low = pump
    lane = header.points[0][2]
    low_openings = {"openings": [row for row in scene.get("openings") or [] if float(row["z_bottom_m"]) < low + 0.1]}
    tees: list[XY] = []
    for a, b in pairwise(header.points):
        length = math.dist(a, b)
        if a[2] != lane or b[2] != lane or length < 0.4:
            continue
        steps = max(1, int((length - 0.3) / 0.3))
        for k in range(steps + 1):
            t = (0.15 + (length - 0.3) * k / steps) / length
            tees.append(lot.local(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))

    def at(s: float, v: float) -> XY:
        x, y, _ = lot.world([(s, v, 0.0)])[0]
        return x, y

    rises: list[XY] = []
    for s in sorted({round(ps + k * 0.2, 4) for k in range(-12, 13)} | {round(t[0], 4) for t in tees if abs(t[0] - ps) < 3},
                    key=lambda value: (round(abs(value - ps), 4), value * wide)):
        face = LineString([(s, pv), (s, pv - 1.5)]).intersection(walls)
        if face.is_empty:
            continue
        v = face.bounds[3] + radius + 0.04
        if v > pv or _at_opening(scene, at(s, v), storey["id"]):
            continue
        across = [ps + (s - ps) * k / 20 for k in range(21)]
        if not any(_at_opening(low_openings, at(q, v), storey["id"]) for q in across):
            rises.append((s, v))
    routes = []
    for s, v in rises:
        for ts, tv in tees:
            for k in (0, 1, -1, 2, -2, 3, -3, 4, -4):
                z = round(lane + k * 0.1, 4)
                points = lot.world([(ps, pv, low), (ps, v, low), (s, v, low), (s, v, z), (s, tv, z), (ts, tv, z), (ts, tv, lane)])
                # Both hands of a house must take the mirrored route, so ties follow the drain side.
                rank = round(_length(points), 3), len(points), abs(k), -k, round(s * wide, 3), round(ts * wide, 3), tv
                routes.append((rank, points))
    for _, points in sorted(routes, key=lambda row: row[0]):
        if _roof_is_clear(router, points, radius) and router.blocked_by(points, radius, "supply", points[-1]) is None:
            return points
    raise SiteInputMissing("ไม่มีทางผ่านจากปั๊มเข้าท่อเมนที่พ้นช่องเปิด โครงสร้างและท่ออื่น")


def _roof_is_clear(router: _Router, points: list[XYZ], radius: float) -> bool:
    for x, y, z in points:
        try:
            if z + radius + CLEARANCE_M > router.roof_underside(x, y):
                return False
        except NoRoute:
            continue  # No roof covers this point.
    return True


def feed_head(works: dict[str, Any], check: dict[str, Any] | None) -> dict[str, Any]:
    """Add the measured tank and pump pipes to the head check, which assumes one straight rise."""
    from app.services.calculators.sanitary import hazen_williamns_head_loss

    # The bypass is closed while the pump works.
    feed = [row for row in works["pipes"] if row["system"] == "supply" and row["material"] and row["id"] != "SW-05"]
    bore = {20: 16.2, 32: 26.2}.get(feed[0]["diameter_mm"]) if feed else None
    if not check or bore is None:
        return {}
    extra = max(0.0, math.fsum(row["length_m"] for row in feed) - check["assumed_inlet_length_m"])
    # The old source sits at the end of the header, so its path is never shorter than from the new tee.
    required = check["required_m"] + 1.3 * hazen_williamns_head_loss(check["flow_lpm"], bore, extra)
    return {"head_with_site_feed_m": round(required, 3), "design_head_m": check["design_m"],
            "meets_design_head": required <= check["design_m"]}


def drafted_site_works(register: dict[str, Any]) -> dict[str, Any] | None:
    """Read the frozen works for a document. Reject rows that no longer agree with each other."""
    works = register.get("site_works")
    if works is not None and not isinstance(works, dict):
        raise ValueError("Invalid site works register")
    if not works or not works.get("pipes"):
        return None
    if works.get("schema") != SCHEMA or works.get("model_hash") != register.get("model_hash"):
        raise ValueError("Site works belong to another sanitary model")
    places = {row["id"]: row for row in works["nodes"]}
    if len(places) != len(works["nodes"]) or len({row["id"] for row in works["pipes"]}) != len(works["pipes"]):
        raise ValueError("Repeated site works identity")
    for row in works["pipes"]:
        if not {row["from"], row["to"]} <= places.keys():
            raise ValueError(f"{row['id']} has no end node")
        if abs(_length(tuple(p) for p in row["points"]) - row["length_m"]) > 0.0006:
            raise ValueError(f"{row['id']} length differs from its axis")
    return works


def grease_coordination(works: dict[str, Any]) -> dict[str, Any] | None:
    """Compare one hypothetical volume per mapped sink against a drainage unit.

    This calculation is intentionally outside the frozen routing and pricing
    schemas. A discharge unit is not a measured inflow or a sizing criterion.
    """
    from app.services.calculators.pipe_design import DISCHARGE

    traps = [node for node in works["nodes"] if node["kind"] == "grease_trap"]
    if not traps:
        return None
    sink_ids = [node.get("fixture_id") for node in traps]
    if not all(sink_ids) or len(set(sink_ids)) != len(traps) or len({n["id"] for n in traps}) != len(traps):
        return {"status": "HOLD", "reason": "ตรวจรหัสซิงก์กับถังดักไขมันให้ตรงกันทีละจุด"}
    # PCD guidance of B.E. 2537 for a household trap: 170 L up to 5 people and 340 L up to 10.
    # Sizes that Thai shops recommend under the sink: 15 L up to 5 people, 30 L from 6 people.
    guidance_l: float | None = None
    household_l: float | None = None
    people = (works.get("treatment") or {}).get("occupants")
    if isinstance(people, (int, float)) and not isinstance(people, bool) and 0 < people <= 10:
        guidance_l, household_l = (170.0, 15.0) if people <= 5 else (340.0, 30.0)
    # This coordination assumption follows the catalogue. It does not select a product or reprice a Run.
    from app.services.calculators.public_price_reference import equipment_price_snapshot

    assumption = equipment_price_snapshot()
    assumed_l = float(assumption["grease_trap"]["litres"])
    unit_lps = DISCHARGE["kitchen_sink"]
    return {
        "status": "HOLD", "basis": assumption["version"], "assumed_l_per_sink": assumed_l,
        "drainage_unit_lps": unit_lps, "volume_equivalent_s": assumed_l / unit_lps,
        "connections": [(n["id"], n["fixture_id"]) for n in traps],
        "occupants": people, "guidance_l": guidance_l, "household_l": household_l,
    }


def treatment_coordination(works: dict[str, Any]) -> dict[str, Any] | None:
    """Read levels in the same model datum. Neither the datum nor the lid has been surveyed."""
    row = works.get("treatment")
    if not row:
        return None
    tanks = [n for n in works["nodes"] if n["id"] == "ST-01" and n["kind"] == "treatment_tank"]
    datum = (works.get("assumptions") or {}).get("ground_datum_m")
    top = tanks[0].get("top_m") if len(tanks) == 1 else None
    lid = row.get("lid_m")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
           for v in (datum, top, lid)):
        return {"status": "HOLD", "reason": "ตรวจระดับหลังถัง ฝา และหมุดอ้างอิงให้ครบ"}
    # The 1,600 L envelope is a space reservation, never a capacity substitution.
    need = row.get("needed_l")
    return {
        "status": "HOLD", "datum_m": datum, "top_m": top, "lid_m": lid,
        "lid_above_datum_mm": round((lid - datum) * 1000),
        "lid_above_top_mm": round((lid - top) * 1000),
        "volume_delta_l": None if need is None else round(float(row["litres"]) - float(need), 3),
        "different_body_volume": row.get("body_model") == "DOS HERO 1600" and row["litres"] != 1600,
    }


def site_quantities(works: dict[str, Any]) -> list[tuple[str, str, int, int, float]]:
    """Totals by system, material and size. Water and drainage never share a total."""
    totals: dict[tuple[str, str, int], list[float]] = {}
    for row in works["pipes"]:
        totals.setdefault((row["system"], row["material"] or "รอเลือกวัสดุ", row["diameter_mm"]), []).append(row["length_m"])
    return [(*key, len(lengths), round(math.fsum(lengths), 3)) for key, lengths in sorted(totals.items())]
