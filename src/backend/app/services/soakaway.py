"""Soakaway pits after the treatment tank, for a lot without a public drain.

No infiltration rate, groundwater level or setback is assumed. Until the owner supplies them, the
drainage keeps its open end with the list of missing inputs. A pit never replaces the treatment tank.
"""
from __future__ import annotations

import math
from itertools import pairwise
from typing import TYPE_CHECKING, Any

from shapely.geometry import LineString, Point

if TYPE_CHECKING:
    from app.services.sanitary_site_works import _Site

PUBLIC_DRAIN_FIELD = "catalog.public_drain"
PUBLIC_DRAIN_CHOICES = [("available", "มี"), ("none", "ไม่มี ใช้บ่อซึม")]
INPUT_FIELDS = {
    "infiltration_l_m2_day": "catalog.soil_infiltration_l_m2_day", "groundwater_depth_m": "catalog.groundwater_depth_m",
    "house_gap_m": "catalog.soakaway_house_gap_m", "boundary_gap_m": "catalog.soakaway_boundary_gap_m",
}
INPUT_NAMES = {
    "infiltration_l_m2_day": "อัตราซึมออกแบบจากผลทดสอบดิน (ลิตร/ตร.ม./วัน)",
    "groundwater_depth_m": "ความลึกน้ำใต้ดินสูงสุดจากผิวดิน (ม.)",
    "house_gap_m": "ระยะห่างจากฐานรากบ้าน (ม.)", "boundary_gap_m": "ระยะห่างจากแนวเขต (ม.)",
}
# Public Health Ministry notice B.E. 2561: pit at least 1 m above groundwater, outlet at least 0.5 m deep, 30 m from wells.
RULE = "https://download.asa.or.th/03media/04law/pha/ma61.pdf"
ABOVE_GROUNDWATER_M = 1.0
OUTLET_DEPTH_M = 0.5
WELL_GAP_M = 30.0
PIT_M = 1.0  # Assumed ring size.
DEEPEST_M = 2.5  # Assumed limit of hand-dug rings.
SHALLOWEST_SEEP_M = 0.3
MOST_PITS = 12


def design_soakaway(site: _Site, works: dict[str, Any], sanitary: dict[str, Any], choice: dict[str, Any]) -> dict[str, Any]:
    """Size and place the pits, or say why not. Replaces the open end of the drain only when every pit fits."""
    from app.services.sanitary_site_works import SiteInputMissing

    drain = choice.get("public_drain")
    base = {"public_drain": drain, "rule": RULE, "well_gap_m": WELL_GAP_M}
    if drain == "available":
        return {**base, "status": "NOT_NEEDED", "missing": [], "reason": "ระบุว่ามีท่อระบายสาธารณะ รอยืนยันจุดและระดับรับน้ำ"}
    if drain != "none":
        return {**base, "status": "HOLD", "missing": [], "reason": "ยังไม่ระบุว่ามีท่อระบายสาธารณะหรือไม่"}
    end = next((n for n in works["nodes"] if n["id"] == "OUT-01"), None)
    if end is not None:
        end["name"] = "ปลายระบาย ไม่มีท่อสาธารณะ รอบ่อซึม"
    missing = [name for key, name in INPUT_NAMES.items() if choice.get(key) is None]
    if missing:
        return {**base, "status": "HOLD", "missing": missing, "reason": "ขาดค่าออกแบบบ่อซึม: " + ", ".join(missing)}
    values = {key: float(choice[key]) for key in INPUT_NAMES}
    flow = sanitary.get("daily_demand_l")
    if end is None or not flow:
        return {**base, "status": "HOLD", "missing": [], "reason": "ยังไม่มีแนวน้ำออกจากถังบำบัดหรือปริมาณน้ำต่อวัน"}
    try:
        return {**base, "missing": [], **_place(site, works, values, float(flow))}
    except SiteInputMissing as reason:
        return {**base, "status": "NOT_FEASIBLE", "missing": [], "reason": str(reason), "flow_l_day": float(flow), **values}


def _place(site: _Site, works: dict[str, Any], values: dict[str, float], flow: float) -> dict[str, Any]:
    from app.services.sanitary_route_design import _slope
    from app.services.sanitary_site_works import DRAIN_SLOPE, WATER_ABOVE_DRAIN_M, SiteInputMissing, _pipe

    lot = site.lot
    last = next(p for p in works["pipes"] if p["to"] == "OUT-01")
    start = next(n for n in works["nodes"] if n["id"] == last["from"])
    s0, v0 = lot.local(*last["points"][0][:2])
    z0, fall = last["points"][0][2], _slope(DRAIN_SLOPE)
    bottom = -min(values["groundwater_depth_m"] - ABOVE_GROUNDWATER_M, DEEPEST_M)
    area = flow / values["infiltration_l_m2_day"]
    from app.services.sanitary_site_parts import _bodies

    bodies = [shape for key, shape, _, _ in _bodies(site, works) if key != start["id"]]
    half = PIT_M / 2
    water = [(LineString([lot.local(*a[:2]), lot.local(*b[:2])]), min(a[2], b[2]))
             for p in works["pipes"] if p["system"] == "supply" for a, b in pairwise(p["points"]) if a[:2] != b[:2]]
    edge = values["boundary_gap_m"] + half
    spots = [(s, v) for s in _grid(edge, lot.width - edge) for v in _grid(edge, lot.depth - edge)
             if Point(s, v).distance(site.house) >= values["house_gap_m"] + half
             and all(Point(s, v).distance(shape) >= half + 0.3 for shape in bodies)
             and all(Point(s, v).distance(line) >= half + 0.5 for line, _ in water)]
    placed: list[tuple[tuple[float, float], float, list[Any]]] = []
    seep, here, z = 0.0, (s0, v0), z0
    pipes = [p for p in works["pipes"] if p is not last]
    while seep < area:
        found = None
        for spot in sorted(spots, key=lambda p: (round(math.dist(here, p), 3), -p[1], p[0] * site.wide)):
            # Pits stand three diameters apart, an assumption to confirm with the soil test.
            if any(math.dist(spot, other) < 3 * PIT_M for other, _, _ in placed) or math.dist(spot, here) < half + 0.35:
                continue
            level = round(z - math.dist(here, spot) * fall, 4)
            leg = LineString([here, spot])
            depth = min(level, -OUTLET_DEPTH_M) - bottom
            points = lot.world([(*here, z), (*spot, level)])
            if depth < SHALLOWEST_SEEP_M or any(leg.distance(shape) < 0.15 for shape in bodies):
                continue
            if any(leg.distance(line) < WATER_ABOVE_DRAIN_M and low < z + WATER_ABOVE_DRAIN_M for line, low in water):
                continue
            if any(leg.distance(Point(other)) < half + 0.1 for other, _, _ in placed[:-1]):
                continue
            if site.router.blocked_by(points, last["diameter_mm"] / 2000 + 0.01, "site-drain") is None:
                found = spot, level, points, depth
                break
        if found is None or len(placed) >= MOST_PITS:
            raise SiteInputMissing(
                f"ต้องการพื้นที่ซึม {area:.1f} ตร.ม. วางได้ {seep:.1f} ตร.ม. จาก {len(placed)} บ่อ "
                "ในแปลงนี้ตามระยะห่างและระดับน้ำใต้ดินที่ระบุ")
        here, z, points, depth = found
        placed.append((here, z, points))
        seep += math.pi * PIT_M * depth  # Side walls only. The base clogs first.
    nodes = [n for n in works["nodes"] if n["id"] != "OUT-01"]
    before, number = start["id"], int(last["id"].split("-")[1])
    for index, (spot, level, points) in enumerate(placed, 1):
        key = f"SP-{index:02d}"
        pipes.append(_pipe(f"SD-{number + index - 1:02d}", "drain", before, key, last["diameter_mm"], last["material"],
                           DRAIN_SLOPE, points))
        nodes.append(site.node(key, "soakaway_pit", f"บ่อซึม Ø{PIT_M:g} ม.", "drain", spot, level, level_out_m=round(level, 3),
                               diameter_m=PIT_M, top_m=0.0, bottom_m=round(bottom, 3)))
        before = key
    works["nodes"], works["pipes"] = nodes, pipes
    # Later parts must keep the water line rule against the new drains.
    site.drains += [(LineString([lot.local(*a[:2]), lot.local(*b[:2])]), max(a[2], b[2])) for _, _, (a, b) in placed]
    return {"status": "PRELIMINARY", "reason": "ขนาดร่างจากค่าที่ระบุ วิศวกรต้องตรวจผลทดสอบการซึม",
            "flow_l_day": flow, "needed_area_m2": round(area, 2), "area_m2": round(seep, 2), "pits": len(placed),
            "pit_m": PIT_M, "bottom_m": round(bottom, 3), **values}


def _grid(low: float, high: float) -> list[float]:
    """Steps from the middle, so that both hands of a house test the same places."""
    if high < low:
        return []
    middle, count = (low + high) / 2, int((high - low) / 2 / 0.25)
    return [middle + k * 0.25 for k in range(-count, count + 1)] + ([low, high] if count else [])


def soakaway_line(works: dict[str, Any]) -> str | None:
    row = works.get("soakaway")
    if not row:
        return None
    if row["status"] == "PRELIMINARY":
        return (f"บ่อซึมร่าง {row['pits']} บ่อ Ø{row['pit_m']:g} ม. ก้น {row['bottom_m']:+.2f} ม. พื้นที่ซึม {row['area_m2']:.1f} "
                f"จากที่ต้องการ {row['needed_area_m2']:.1f} ตร.ม. ต้องห่างบ่อน้ำดื่ม {row['well_gap_m']:g} ม.")
    name = {"NOT_NEEDED": "ไม่ใช้บ่อซึม", "NOT_FEASIBLE": "วางบ่อซึมไม่ได้"}.get(row["status"], "บ่อซึม HOLD")
    return f"{name} · {row['reason']}"
