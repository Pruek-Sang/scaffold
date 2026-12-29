"""Soakaway pits after the treatment tank, for a lot without a public drain.

Soil and groundwater are never assumed. Until the owner supplies them, the drainage keeps its open end
with the list of missing inputs. A pit never replaces the treatment tank.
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
SOIL_FIELD = "catalog.soakaway_soil"
INPUT_FIELDS = {
    "soil": SOIL_FIELD, "percolation_min": "catalog.percolation_min_per_25mm",
    "groundwater_depth_m": "catalog.groundwater_depth_m", "house_gap_m": "catalog.soakaway_house_gap_m",
    "domestic_water_gap_m": "catalog.soakaway_domestic_water_gap_m",
    "well_gap_m": "catalog.soakaway_well_gap_m", "water_gap_m": "catalog.soakaway_public_water_gap_m",
}
# Wastewater infiltration by soil in L/m2/day. CAWST Technical Brief, July 2015, page 16, after Harvey et al. 2002.
SOIL_SOURCE = ("CAWST Technical Brief 2015 หน้า 16", "https://www.fsmtoolbox.com/assets/pdf/"
               "37.Sanitation_Technical_Brief_Soak_Pit_and_Infiltration_Trench_Design_2015-07_en.pdf")
SOILS: dict[str, tuple[str, float | None]] = {
    "coarse_sand": ("กรวด ทรายหยาบ ทรายกลาง", 50.0), "fine_sand": ("ทรายละเอียด ทรายปนดินร่วน", 33.0),
    "sandy_loam": ("ดินร่วนปนทราย", 24.0), "silt_loam": ("ดินร่วนปนทรายแป้ง", 18.0),
    "clay_loam": ("ดินร่วนเหนียว", 8.0), "clay": ("ดินเหนียว", None),
}
SOIL_CHOICES = [(key, name) for key, (name, _) in SOILS.items()]
# IS 2470 (Part 2):1985: figure 1 and table 2 for the rate, clause 5.2.1 for the pit, clause 5.3 for the house gap.
CODE = ("IS 2470 (Part 2):1985", "https://law.resource.org/pub/in/bis/S03/is.2470.2.1985.pdf")
SLOWEST_MIN = 30.0
HOUSE_GAP_M = 6.0
INLET_LOSS_M = 0.15
LEAST_DEPTH_M = 1.0
# Civil and Commercial Code section 1342: no sewage pit may be dug within 2 m of the boundary.
BOUNDARY_GAP_M = 2.0
BOUNDARY_RULE = "ป.พ.พ. มาตรา 1342"
# Ministerial Regulation 39 (B.E. 2537) clause 10.
WATER_GAP_M = 10.0
WATER_RULE = "กฎกระทรวงฉบับที่ 39 ข้อ 10"
# Public Health Ministry notice B.E. 2561: pit at least 1 m above groundwater, outlet at least 0.5 m deep, 30 m from water sources for domestic use.
RULE = "https://download.asa.or.th/03media/04law/pha/ma61.pdf"
ABOVE_GROUNDWATER_M = 1.0
OUTLET_DEPTH_M = 0.5
WELL_GAP_M = 30.0
PIT_M = 1.0  # Assumed ring size. The code asks for at least 0.9 m.
DEEPEST_M = 2.5  # Assumed limit of hand-dug rings.
MOST_PITS = 12
RING_M = 0.3


def design_rate(soil: str | None, percolation_min: float | None) -> tuple[float | None, str]:
    """Design rate in L/m2/day with its basis. The lower one governs when both answers are given."""
    rates: list[tuple[float, str]] = []
    if percolation_min is not None:
        if percolation_min > SLOWEST_MIN:
            return None, f"ผลทดสอบ {percolation_min:g} นาทีต่อ 25 มม. ช้ากว่า {SLOWEST_MIN:g} นาที ใช้บ่อซึมไม่ได้ตาม {CODE[0]}"
        rates.append((204.0 / math.sqrt(max(percolation_min, 1.0)),
                      f"ผลทดสอบ {percolation_min:g} นาทีต่อ 25 มม. ตาม {CODE[0]}"))
    if soil is not None:
        name, rate = SOILS[soil]
        if rate is None:
            return None, f"{name}ใช้บ่อซึมไม่ได้ตาม {SOIL_SOURCE[0]}"
        rates.append((rate, f"{name}ตาม {SOIL_SOURCE[0]}" + ("" if rates else " ต้องทดสอบการซึมก่อนก่อสร้าง")))
    return min(rates) if rates else (None, "")


def design_soakaway(site: _Site, works: dict[str, Any], sanitary: dict[str, Any], choice: dict[str, Any]) -> dict[str, Any]:
    """Size and place the pits, or say why not. Replaces the open end of the drain only when every pit fits."""
    from app.services.sanitary_site_works import SiteInputMissing

    drain = choice.get("public_drain")
    base: dict[str, Any] = {"public_drain": drain, "rule": RULE, "boundary_gap_m": BOUNDARY_GAP_M}
    if drain == "available":
        return {**base, "status": "NOT_NEEDED", "missing": [], "reason": "ระบุว่ามีท่อระบายสาธารณะ รอยืนยันจุดและระดับรับน้ำ"}
    if drain != "none":
        return {**base, "status": "HOLD", "missing": [], "reason": "ยังไม่ระบุว่ามีท่อระบายสาธารณะหรือไม่"}
    end = next((n for n in works["nodes"] if n["id"] == "OUT-01"), None)
    if end is not None:
        end["name"] = "ปลายระบาย ไม่มีท่อสาธารณะ รอบ่อซึม"
    rate, basis = design_rate(choice.get("soil"), choice.get("percolation_min"))
    values: dict[str, Any] = {key: choice[key] for key in INPUT_FIELDS if choice.get(key) is not None}
    values.setdefault("house_gap_m", HOUSE_GAP_M)
    base |= {**values, "rate_basis": basis, "open": _open_checks(choice)}
    refused = [basis] if basis and rate is None else []
    public_health = "เกณฑ์ประกาศกระทรวงสาธารณสุข 2561"
    for key, least, name, rule in (
        ("well_gap_m", WELL_GAP_M, "บ่อน้ำดื่ม", public_health),
        ("domestic_water_gap_m", WELL_GAP_M, "แหล่งน้ำอุปโภคบริโภค", public_health),
        ("water_gap_m", WATER_GAP_M, "แหล่งน้ำสาธารณะ", WATER_RULE),
    ):
        if choice.get(key) is not None and choice[key] < least:
            refused.append(f"ห่าง{name} {choice[key]:g} ม. ต่ำกว่า {least:g} ม. ตาม{rule}")
    if refused:
        return {**base, "status": "NOT_FEASIBLE", "missing": [], "reason": " · ".join(refused)}
    missing = [*([] if rate else ["ชนิดดินหรือผลทดสอบการซึม (นาทีต่อ 25 มม.)"]),
               *([] if "groundwater_depth_m" in values else ["ความลึกน้ำใต้ดินสูงสุดจากผิวดิน (ม.)"])]
    if rate is None or missing:
        return {**base, "status": "HOLD", "missing": missing, "reason": "ขาดค่าออกแบบบ่อซึม: " + ", ".join(missing)}
    base["infiltration_l_m2_day"] = round(rate, 1)
    values["infiltration_l_m2_day"] = rate
    flow = sanitary.get("daily_demand_l")
    if end is None or not flow:
        return {**base, "status": "HOLD", "missing": [], "reason": "ยังไม่มีแนวน้ำออกจากถังบำบัดหรือปริมาณน้ำต่อวัน"}
    try:
        return {**base, "missing": [], **_place(site, works, values, float(flow))}
    except SiteInputMissing as reason:
        return {**base, "status": "NOT_FEASIBLE", "missing": [], "reason": str(reason), "flow_l_day": float(flow)}


def _open_checks(choice: dict[str, Any]) -> list[str]:
    """What the drawing still asks for, with the rule behind it."""
    gap = choice.get("house_gap_m")
    return [
        "ทวนเขตบังคับและเงื่อนไขตามประกาศ สธ. 2561 ข้อ 8–10 ก่อนใช้บ่อซึม",
        *([f"บ่อซึมห่างบ้าน {gap:g} ม. ต่ำกว่า {HOUSE_GAP_M:g} ม. ตาม {CODE[0]} วิศวกรโครงสร้างต้องยืนยัน"]
          if gap is not None and gap < HOUSE_GAP_M else []),
        *([] if choice.get("percolation_min") is not None
          else ["ทดสอบการซึมที่ระดับบ่อ: แช่หลุม 24 ชม. แล้วจับเวลาที่น้ำลด 25 มม."]),
        *([] if choice.get("well_gap_m") is not None else [f"ยืนยันว่าบ่อซึมห่างบ่อน้ำดื่มอย่างน้อย {WELL_GAP_M:g} ม."]),
        *([] if choice.get("domestic_water_gap_m") is not None
          else [f"ยืนยันว่าบ่อซึมห่างแหล่งน้ำอุปโภคบริโภคทุกแห่งอย่างน้อย {WELL_GAP_M:g} ม."]),
        *([] if choice.get("water_gap_m") is not None
          else [f"ยืนยันว่าบ่อซึมห่างแหล่งน้ำสาธารณะอย่างน้อย {WATER_GAP_M:g} ม."]),
    ]


def _place(site: _Site, works: dict[str, Any], values: dict[str, Any], flow: float) -> dict[str, Any]:
    from app.services.sanitary_route_design import _slope
    from app.services.sanitary_site_works import DRAIN_SLOPE, WATER_ABOVE_DRAIN_M, SiteInputMissing, _pipe

    lot = site.lot
    # The pits take the water at the tank, so the chambers and the line to the road are not built.
    last = next(p for p in works["pipes"] if p["system"] == "drain" and p["from"] == "ST-01")
    start = next(n for n in works["nodes"] if n["id"] == "ST-01")
    kept = {**works, "nodes": [n for n in works["nodes"] if n["kind"] not in {"outfall", "inspection_chamber"}],
            "pipes": [p for p in works["pipes"] if p["system"] != "drain"]}
    replaced = [p for p in works["pipes"] if p["system"] == "drain"]
    s0, v0 = lot.local(*last["points"][0][:2])
    z0, fall = last["points"][0][2], _slope(DRAIN_SLOPE)
    limit = min(values["groundwater_depth_m"] - ABOVE_GROUNDWATER_M, DEEPEST_M)
    # Draw to millimetres without rounding the pit down into the required separation.
    bottom = -math.floor(limit * 1000) / 1000
    area = flow / values["infiltration_l_m2_day"]
    # The pit needs its least depth between the outlet of the tank and the height kept above the groundwater.
    least = LEAST_DEPTH_M + ABOVE_GROUNDWATER_M - z0
    if values["groundwater_depth_m"] < least <= DEEPEST_M + ABOVE_GROUNDWATER_M:
        raise SiteInputMissing(
            f"น้ำใต้ดินลึก {values['groundwater_depth_m']:g} ม. ตื้นเกินไป แนวท่อนี้ต้องการอย่างน้อย {math.ceil(least * 20) / 20:g} ม. "
            f"เพื่อให้บ่อลึก {LEAST_DEPTH_M:g} ม. และก้นบ่ออยู่เหนือน้ำใต้ดิน {ABOVE_GROUNDWATER_M:g} ม.")
    from app.services.sanitary_site_parts import _bodies

    shapes = {key: shape for key, shape, _, _ in _bodies(site, kept)}
    tank = shapes[start["id"]].buffer(-0.05)
    bodies = [shape for key, shape in shapes.items() if key != start["id"]]
    half = PIT_M / 2
    water = [(LineString([lot.local(*a[:2]), lot.local(*b[:2])]), min(a[2], b[2]))
             for p in works["pipes"] if p["system"] == "supply" for a, b in pairwise(p["points"]) if a[:2] != b[:2]]
    edge = BOUNDARY_GAP_M + half
    spots = [(s, v) for s in _grid(edge, lot.width - edge) for v in _grid(edge, lot.depth - edge)
             if Point(s, v).distance(site.house) >= values["house_gap_m"] + half
             and all(Point(s, v).distance(shape) >= half + 0.3 for shape in shapes.values())
             and all(Point(s, v).distance(line) >= half + 0.5 for line, _ in water)]
    placed: list[tuple[tuple[float, float], float, list[Any]]] = []
    seep, here, z = 0.0, (s0, v0), z0
    pipes = list(kept["pipes"])
    while seep < area:
        found = None
        for spot in sorted(spots, key=lambda p: (round(math.dist(here, p), 3), -p[1], p[0] * site.wide)):
            # Pits stand three diameters apart, an assumption to confirm with the soil test.
            if any(math.dist(spot, other) < 3 * PIT_M for other, _, _ in placed) or math.dist(spot, here) < half + 0.35:
                continue
            level = round(z - math.dist(here, spot) * fall, 4)
            leg = LineString([here, spot])
            depth = min(level - INLET_LOSS_M, -OUTLET_DEPTH_M) - bottom
            points = lot.world([(*here, z), (*spot, level)])
            if level - bottom < LEAST_DEPTH_M or leg.intersects(tank) or any(
                    leg.distance(shape) < 0.15 for shape in bodies):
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
                f"ในแปลงนี้ เมื่อห่างบ้าน {values['house_gap_m']:g} ม. ห่างแนวเขต {BOUNDARY_GAP_M:g} ม. "
                f"และน้ำใต้ดินลึก {values['groundwater_depth_m']:g} ม.")
        here, z, points, depth = found
        placed.append((here, z, points))
        seep += math.pi * PIT_M * depth  # Side walls only. The base clogs first.
    nodes = list(kept["nodes"])
    before = start["id"]
    for index, (spot, level, points) in enumerate(placed, 1):
        key = f"SP-{index:02d}"
        pipes.append(_pipe(f"SD-{index:02d}", "drain", before, key, last["diameter_mm"], last["material"],
                           DRAIN_SLOPE, points))
        nodes.append(site.node(key, "soakaway_pit", f"บ่อซึม Ø{PIT_M:g} ม.", "drain", spot, level, level_out_m=round(level, 3),
                               diameter_m=PIT_M, top_m=0.0, bottom_m=round(bottom, 3)))
        before = key
    works["nodes"], works["pipes"] = nodes, pipes
    # Later parts must keep the water line rule against the new drains, not against the line to the road.
    old = [LineString([lot.local(*p["points"][0][:2]), lot.local(*p["points"][-1][:2])]) for p in replaced]
    site.drains = [row for row in site.drains if not any(row[0].equals_exact(line, 2e-3) for line in old)]
    site.drains += [(LineString([lot.local(*a[:2]), lot.local(*b[:2])]), max(a[2], b[2])) for _, _, (a, b) in placed]
    return {"status": "PRELIMINARY", "reason": "ขนาดร่างจากค่าที่ระบุ วิศวกรต้องตรวจผลทดสอบการซึม",
            "flow_l_day": flow, "needed_area_m2": round(area, 2), "area_m2": round(seep, 2), "pits": len(placed),
            "pit_m": PIT_M, "bottom_m": round(bottom, 3)}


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
                f"จากที่ต้องการ {row['needed_area_m2']:.1f} ตร.ม. อัตราซึม {row['infiltration_l_m2_day']:g} ลิตร/ตร.ม./วัน "
                f"จาก{row['rate_basis']}")
    name = {"NOT_NEEDED": "ไม่ใช้บ่อซึม", "NOT_FEASIBLE": "วางบ่อซึมไม่ได้"}.get(row["status"], "บ่อซึม HOLD")
    return f"{name} · {row['reason']}"
