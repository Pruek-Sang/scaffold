"""Preliminary rain drains outside the house, from the ground pits of the roof to the frontage.

The roof step ends at a pit below each downpipe. This step joins those pits in one line per side yard and
brings each line to a chamber and an open end at the frontage. Rain never enters the drains or the pits of
the treatment tank. Ground levels and the place that takes the water are not surveyed, so every end of a
line stays undecided. A lot without a clear line states the reason instead.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import pairwise
from typing import TYPE_CHECKING, Any

from shapely.geometry import LineString, Point, box

from app.services.sanitary_route_design import NoRoute, _slope

if TYPE_CHECKING:
    from app.services.sanitary_site_works import _Site

VERSION = 1
SYSTEM = "storm"
XY = tuple[float, float]
MATERIAL, DN = "PVC", 100
SLOPE = "1:100"
SHALLOWEST_AXIS_M = -0.35
LEVEL_STEP_M = 0.01
DEEPEST_AXIS_M = -1.50
SAME_PLACE_M = 0.35  # A side branch this close to a pit of the line ends in that pit.
CHAMBER_GAP_M = 0.05
ASSUMPTIONS = {
    "ground_datum_m": 0.0, "pipe": f"{MATERIAL} DN{DN}", "slope": SLOPE, "shallowest_axis_m": SHALLOWEST_AXIS_M,
    "chamber": "same plan size as the rain pit of the roof draft", "capacity": "Manning, full bore",
}
HOLDS = [
    "จุดรับน้ำฝนและระดับก้นรางหรือท่อสาธารณะ ยังไม่ได้ตัดสินใจ ต้องสำรวจและขออนุญาตเชื่อม",
    "ระดับดินจริงและระดับฝาบ่อ ค่าในแบบสมมติจากดิน ±0.000",
    "ห้ามต่อน้ำฝนเข้าถังบำบัด บ่อซึม หรือแนวน้ำทิ้ง",
    "ขนาดบ่อพัก ตะแกรงดักเศษ และระยะฝังกลบใต้ทางรถ วิศวกรต้องยืนยัน",
]


# The price list measures RD and RC from this step. No row measures the inlets below the downpipes.
PRICE_NOTE = "ราคาท่อ RD และบ่อพัก RC ดูใน BOQ ส่วนบ่อรับน้ำฝน RI ยังไม่มีรายการใน BOQ"


def capacity_lpm() -> float:
    """Full bore capacity of the rain line at its fall."""
    from app.services.calculators.roof_draft_design import BASIS

    d = DN / 1000
    flow: float = math.pi * d * d / 4 * (d / 4) ** (2 / 3) * math.sqrt(_slope(SLOPE)) / BASIS["pvc_manning_n"]
    return round(flow * 60_000, 1)


def rain_flows(geometry: dict[str, Any]) -> dict[str, float]:
    """Design flow at each ground pit, recomputed from the frozen roof."""
    from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence

    return {row["receiver_ref"]: float(row["design_flow_lpm"])
            for report in (read_eave_hydraulic_evidence(geometry) or {}).values()
            for row in report.get("receiver_schedule") or []}


def design_storm(site: _Site, works: dict[str, Any], flows: Mapping[str, float]) -> dict[str, Any] | None:
    """Nodes, pipes and the flow of each line. None without a rain pit on the ground."""
    from app.services.sanitary_site_works import SiteInputMissing

    pits = _pits(site)
    if not pits:
        return None
    lost = sorted(key for key in pits if not flows.get(key, 0) > 0)
    if lost:
        raise SiteInputMissing("ไม่มีอัตราน้ำฝนของ " + ", ".join(lost))
    middle = (min(p[0] for p in pits.values()) + max(p[0] for p in pits.values())) / 2
    lines = []
    for side in (site.wide, -site.wide):
        mine = {key: p for key, p in pits.items() if (p[0] - middle) * side > 1e-6
                or (abs(p[0] - middle) <= 1e-6 and side == site.wide)}
        if mine:
            lines.append(_Line(site, works, mine, side).drafted(flows))
    nodes: list[dict[str, Any]] = []
    pipes: list[dict[str, Any]] = []
    summary = []
    for number, line in enumerate(lines, 1):
        names = {}
        for node in line["nodes"]:
            prefix = {"rain_inlet": "RI", "storm_chamber": "RC", "storm_outfall": "RO"}[node["kind"]]
            names[node["id"]] = f"{prefix}-{sum(n['kind'] == node['kind'] for n in nodes) + 1:02d}"
            nodes.append({**node, "id": names[node["id"]]})
        for pipe in line["pipes"]:
            pipes.append({**pipe, "id": f"RD-{len(pipes) + 1:02d}", "from": names[pipe["from"]], "to": names[pipe["to"]]})
        summary.append({"line": number, "pits": line["pits"], "flow_lpm": line["flow_lpm"], "capacity_lpm": capacity_lpm(),
                        "outfall": nodes[-1]["id"], "outfall_level_m": nodes[-1]["level_m"]})
    return {"version": VERSION, "nodes": nodes, "pipes": pipes, "lines": summary, "receiver": "UNDECIDED",
            "assumptions": ASSUMPTIONS, "holds": HOLDS}


def _pits(site: _Site) -> dict[str, XY]:
    result = {}
    for part in site.scene.get("roof_details") or []:
        if part["kind"] == "rain_pit":
            body = next(b for b in site.router.solids if b.category == "rain_pit" and b.identity == part["id"])
            centre = body.footprint.centroid
            result[str(part.get("source_id") or part["id"])] = site.lot.local(centre.x, centre.y)
    return result


class _Line:
    """The pits of one side yard and the lane that collects them."""

    def __init__(self, site: _Site, works: dict[str, Any], pits: dict[str, XY], side: int) -> None:
        self.site, self.works, self.pits, self.side = site, works, pits, side
        from app.services.sanitary_site_parts import _radius

        self.radius = _radius(site, MATERIAL, DN)
        bodies = {str(p.get("source_id") or p["id"]): p for p in site.scene["roof_details"] if p["kind"] == "rain_pit"}
        self.size = max(float(bodies[key]["width_m"]) for key in pits)
        self.floor_m = {key: min(float(z) for _, z in bodies[key]["profile_sz_m"]) for key in pits}
        # Water pipes in the ground and the highest level that a rain pipe may take below them.
        self.water = [(LineString([site.lot.local(*a[:2]), site.lot.local(*b[:2])]), min(a[2], b[2]))
                      for p in works["pipes"] if p["system"] == "supply" for a, b in pairwise(p["points"])
                      if a[:2] != b[:2] and min(a[2], b[2]) < 0]

    def drafted(self, flows: Mapping[str, float]) -> dict[str, Any]:
        from app.services.sanitary_site_works import SiteInputMissing

        flow = math.fsum(flows[key] for key in self.pits)
        if flow > capacity_lpm():
            raise SiteInputMissing(f"น้ำฝน {flow:.0f} ลิตร/นาที เกินท่อ DN{DN} ลาด {SLOPE} ที่รับได้ {capacity_lpm():.0f}")
        lanes = sorted({round(p[0], 4) for p in self.pits.values()}, key=lambda s: -s * self.side)
        reason = "ไม่มีแนว"
        for lane in lanes:
            for front in (0.8, 1.0, 1.2, 1.4, 1.6):
                try:
                    return {**self._along(lane, front), "pits": sorted(self.pits), "flow_lpm": round(flow, 1)}
                except (SiteInputMissing, NoRoute) as found:
                    reason = str(found)
        raise SiteInputMissing(f"ไม่มีแนวท่อน้ำฝนข้างบ้านที่พ้นโครงสร้าง ท่อประปา และบ่อ: {reason}")

    def _along(self, lane: float, front: float) -> dict[str, Any]:
        """One lane parallel to the side boundary. Each pit away from it joins it at its own depth in the lot."""
        from app.services.sanitary_site_works import CHAMBER_SPACING_M

        site = self.site
        stops: dict[str, tuple[float, str]] = {key: (v, key) for key, (s, v) in self.pits.items() if abs(s - lane) < 0.05}
        branches = []
        for key, (s, v) in sorted(self.pits.items(), key=lambda row: (-row[1][1], row[0])):
            if key in stops:
                continue
            near = min(stops.values(), key=lambda row: abs(row[0] - v), default=None)
            target = near[1] if near and abs(near[0] - v) < SAME_PLACE_M else f"join:{key}"
            stops.setdefault(target, (v, target))
            branches.append((key, (s, v), target))
        order = sorted(stops.values(), key=lambda row: (-row[0], row[1]))
        if order[-1][0] < front + SAME_PLACE_M:
            front = order[-1][0]
        else:
            order.append((front, "front"))
        for (high, key), (low, _) in pairwise(list(order)):
            parts = math.ceil((high - low) / CHAMBER_SPACING_M - 1e-9)
            order += [(high - (high - low) * k / parts, f"between:{key}:{k}") for k in range(1, parts)]
        order.sort(key=lambda row: (-row[0], row[1]))
        levels: dict[str, float] = {}
        nodes: list[dict[str, Any]] = []
        pipes: list[dict[str, Any]] = []

        def add(first: str, last: str, a: XY, b: XY, start: float) -> None:
            z, end = self._levels(a, b, start, first in self.pits, last in self.pits)
            pipes.append(self._row(first, last, [(*a, z), (*b, end)]))
            starts[first] = z
            levels[last] = min(levels.get(last, 0.0), end)

        starts: dict[str, float] = {}
        for key, (s, v), target in branches:
            add(key, target, (s, v), (lane, stops[target][0]), SHALLOWEST_AXIS_M)
            nodes.append(self._inlet(key, (s, v), starts[key], starts[key]))
        for (v, key), after in zip(order, [*order[1:], None], strict=True):
            here = lane, v
            incoming = levels.get(key, SHALLOWEST_AXIS_M)
            last, there = (after[1], (lane, after[0])) if after else ("end", (lane, 0.0))
            add(key, last, here, there, incoming)
            if key in self.pits:
                nodes.append(self._inlet(key, here, incoming, starts[key]))
            else:
                self._chamber_fits(here, starts[key])
                nodes.append(site.node(key, "storm_chamber", "บ่อพักน้ำฝน", SYSTEM, here, incoming,
                                       level_out_m=round(starts[key], 3), side_m=self.size))
        nodes.append(site.node("end", "storm_outfall", "ปลายท่อน้ำฝน ยังไม่ได้ตัดสินใจจุดรับ", SYSTEM, (lane, 0.0),
                               levels["end"], basis="undecided"))
        return {"nodes": nodes, "pipes": pipes}

    def _inlet(self, key: str, place: XY, z: float, out: float) -> dict[str, Any]:
        # A line below the drafted pit needs a deeper pit. The roof draft does not know this level.
        deeper = max(0.0, self.floor_m[key] - (out - self.radius))
        return self.site.node(key, "rain_inlet", f"บ่อรับน้ำฝน {key.removeprefix('RAIN-PIT-')}", SYSTEM, place, z,
                              level_out_m=round(out, 3), pit_id=key, pit_deeper_m=round(deeper, 3))

    def _row(self, first: str, last: str, points: list[Any]) -> dict[str, Any]:
        from app.services.sanitary_site_works import _pipe

        return _pipe(f"{first}>{last}", SYSTEM, first, last, DN, MATERIAL, SLOPE, self.site.lot.world(points))

    def _levels(self, a: XY, b: XY, start: float, from_pit: bool, to_pit: bool) -> tuple[float, float]:
        """The shallowest start level, not above the water that arrives, whose pipe is clear."""
        from app.services.sanitary_site_parts import _clear_of_site
        from app.services.sanitary_site_works import WATER_ABOVE_DRAIN_M

        run, fall = math.dist(a, b), _slope(SLOPE)
        axis = LineString([a, b])
        under = min((z - WATER_ABOVE_DRAIN_M for line, z in self.water if axis.distance(line) < WATER_ABOVE_DRAIN_M),
                    default=0.0)
        z = min(start, under)
        # The pits are bodies of the roof draft. The pipe enters its own two and must clear every other body.
        trim = self.size / 2 + self.radius + 0.02
        t0, t1 = (trim / run if pit else 0.0 for pit in (from_pit, to_pit))
        while z - run * fall >= DEEPEST_AXIS_M:
            points = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z - run * fall * t) for t in (t0, 1 - t1)]
            world = self.site.lot.world(points)
            blocked = self.site.router.blocked_by(world, self.radius, SYSTEM)
            if blocked is None and _clear_of_site(self.site, self.works, world, self.radius, {}):
                return z, z - run * fall
            z -= LEVEL_STEP_M
        raise NoRoute(blocked or "ท่อหรืออุปกรณ์นอกบ้าน")

    def _chamber_fits(self, place: XY, z: float) -> None:
        """The box of a new chamber keeps clear of the frame, the equipment and every other site pipe."""
        from app.services.sanitary_site_parts import _bodies

        half, lot = self.size / 2, self.site.lot
        shape = box(place[0] - half, place[1] - half, place[0] + half, place[1] + half)
        low = z - 0.1
        for body in self.site.router.solids:
            if body.bottom < 0.05 and body.top > low and lot.shape(body.footprint).distance(shape) < CHAMBER_GAP_M:
                raise NoRoute(f"บ่อพักน้ำฝนชน {body.category}:{body.identity}")
        for key, other, bottom, _top in _bodies(self.site, self.works):
            if bottom < 0.05 and other.distance(shape) < CHAMBER_GAP_M:
                raise NoRoute(f"บ่อพักน้ำฝนชน {key}")
        for row in self.works["pipes"]:
            for a, b in pairwise(row["points"]):
                p, q = lot.local(*a[:2]), lot.local(*b[:2])
                if min(a[2], b[2]) < 0.05 and max(a[2], b[2]) > low and (
                        LineString([p, q]) if p != q else Point(p)).distance(shape) < row["diameter_mm"] / 2000 + 0.02:
                    raise NoRoute(f"บ่อพักน้ำฝนชน {row['id']}")


def storm_lines(works: dict[str, Any]) -> list[str]:
    """What each line carries, what is assumed and what is still undecided."""
    storm = works.get("storm")
    if not storm:
        return []
    if storm.get("missing"):
        return [f"ยังไม่ได้ร่างท่อน้ำฝนนอกบ้าน: {storm['missing']}"]
    rows = [f"แนวที่ {row['line']} รับ {len(row['pits'])} บ่อ น้ำฝน {row['flow_lpm']:g} ลิตร/นาที "
            f"ท่อ DN{DN} ลาด {SLOPE} รับได้ {row['capacity_lpm']:g} ถึง {row['outfall']} ระดับ {row['outfall_level_m']:+.3f} ม."
            for row in storm["lines"]]
    deeper = [f"{n['id']} {n['pit_deeper_m']:.2f} ม." for n in works["nodes"] if n.get("pit_deeper_m")]
    if deeper:
        rows.append("ต้องขุดบ่อรับน้ำฝนลึกกว่าแบบหลังคา: " + ", ".join(deeper))
    return [*rows, *(f"รอ: {text}" for text in storm["holds"])]
