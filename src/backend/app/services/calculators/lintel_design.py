"""Section, bars and links of the lintel, sill beam and stiffener posts around one wall opening.

The wall above an opening is carried in full height, with no credit for arching, because the wall beside many openings
is too short to take the thrust. Wind on the opening goes through the lintel and the posts to the beam and the slab.
Masonry carries no floor. Everything here is a preliminary design for the engineer to verify.
"""
from __future__ import annotations

import math
from typing import Any

Row = dict[str, Any]
STATUS = "PRELIMINARY_ENGINEER_VERIFY"
FC = 17.65  # 180 ksc, the least strength that A-24 asks for.
FY, FY_LINK = 390.0, 235.0  # SD40 and SR24.
CONCRETE, MASONRY = 24.0, 18.0  # kN/m3
LINK = 6
COVER = {"outside": 40, "inside": 20}  # ACI 318-19 table 20.5.1.3.1: exposed bars up to 16 mm, and dry walls and joists.
PRESSURE = {"outside": 0.60, "inside": 0.25}  # kN/m2
STEP, SMALLEST = 50, 100
LONG_TERM = 3.0  # Immediate deflection plus twice as much creep.
MAX_WALL_SHARE = 1500  # Half of the 3.0 m of wall that A-24 allows without another post.
UNIT_KG_M = {6: 0.222, 9: 0.499, 10: 0.617, 12: 0.888, 16: 1.578}
BASIS = {
    "strength": "ACI 318-19 chapters 9, 22 and 24, load factors 1.4D and 1.6W (Ministerial Regulation B.E. 2566 clause 7)",
    "deflection": "TMS 402 5.2.1.4: L/600 and 8 mm for a beam under masonry, L/360 for a post",
    "wind": "Ministerial Regulation B.E. 2566 clause 17 table 1, 0.60 kN/m2 outside, raised where the province has a higher "
            "design speed. 0.25 kN/m2 inside is ASSUMED",
    "end_ties": "ACI 318-19 22.4.2 for the post and 22.9 for dowels. Dowel depth of 15 diameters is ASSUMED",
    "status": STATUS,
}


def _bending(b: float, h: float, cover: float, dia: int, count: int) -> tuple[float, float, float]:
    """Design moment in kNm, effective depth and steel area of one row of bars."""
    d = h - cover - LINK - dia / 2
    steel = count * math.pi * dia**2 / 4
    a = steel * FY / (0.85 * FC * b)
    neutral = a / 0.85
    strain = 0.003 * (d - neutral) / neutral if d > neutral else 0.0
    if strain < FY / 200000:
        # The bars do not yield, so the section is read at its balanced depth with the lower factor.
        neutral = d * 0.003 / (0.003 + FY / 200000)
        a = 0.85 * neutral
        return 0.65 * 0.85 * FC * a * b * (d - a / 2) / 1e6, d, steel
    factor = min(0.9, 0.65 + max(0.0, strain - FY / 200000) * 0.25 / 0.003)
    return factor * steel * FY * (d - a / 2) / 1e6, d, steel


def _sag(b: float, h: float, d: float, steel: float, load: float, span: float) -> float:
    """Mid-span movement in mm of a simple span under ``load`` in N/mm."""
    elastic, gross = 4700 * math.sqrt(FC), b * h**3 / 12
    moment = load * span**2 / 8
    if moment <= 2 / 3 * 0.62 * math.sqrt(FC) * gross / (h / 2):
        inertia = gross
    else:
        ratio = 200000 / elastic
        depth = (-ratio * steel + math.sqrt((ratio * steel) ** 2 + 2 * b * ratio * steel * d)) / b
        inertia = b * depth**3 / 3 + ratio * steel * (d - depth) ** 2
    return 5 * load * span**4 / (384 * elastic * inertia)


def _links(b: float, d: float, shear_kn: float) -> tuple[int, float]:
    """Spacing of RB6 links and the design shear in kN."""
    concrete = 0.75 * 0.17 * math.sqrt(FC) * b * d / 1000
    spacing = 150 if shear_kn <= concrete / 2 else max(50, int(min(150, d / 2) // 10 * 10))
    # Links wider apart than half the depth hold the bars and carry no shear.
    steel = 0.75 * 2 * math.pi * LINK**2 / 4 * FY_LINK * d / spacing / 1000 if spacing <= d / 2 else 0.0
    return spacing, concrete + steel


def _fits(b: float, cover: float, dia: int, count: int) -> bool:
    return b - 2 * cover - 2 * LINK - count * dia >= max(25, dia) * (count - 1)


def design_lintel(*, width_mm: float, height_mm: float, above_mm: float, wall_mm: float, bearing_mm: list[float],
                  exterior: bool, filled: bool = True, wind_kpa: float = PRESSURE["outside"]) -> Row:
    """The smallest section under the wall that is left above the opening. An empty opening passes no wind to it."""
    place = "outside" if exterior else "inside"
    cover, gust = COVER[place], (wind_kpa if exterior else PRESSURE[place]) / 1000
    last: Row = {}
    deepest = max(150, int(above_mm // STEP * STEP))
    options = sorted(((b, h, dia) for b in sorted({min(SMALLEST, round(wall_mm)), round(wall_mm)})
                      for h in range(150, deepest + 1, STEP) for dia in (10, 12, 16)),
                     key=lambda o: (o[0] * o[1], o[2]))
    for b, h, dia in options:
        if not _fits(b, cover, dia, 2):
            continue
        span = width_mm + min(h, sum(bearing_mm) / 2)
        dead = CONCRETE * b * h / 1e6 + MASONRY * wall_mm * max(0.0, above_mm - h) / 1e6
        side = gust * ((height_mm + above_mm) / 2 if filled else above_mm)
        strong, d, steel = _bending(b, h, cover, dia, 2)
        weak, _, _ = _bending(h, b, cover, dia, 1)
        moment, sideways = 1.4 * dead * span**2 / 8e6, 1.6 * side * span**2 / 8e6
        shear = 1.4 * dead * span / 2000
        spacing, capacity = _links(b, d, shear)
        sag, limit = LONG_TERM * _sag(b, h, d, steel, dead, span), min(span / 600, 8.0)
        use = max(moment / strong + sideways / weak, shear / capacity, sag / limit)
        last = {"section_mm": [b, h], "bars": f"2-DB{dia}", "bar_mm": dia, "links": f"RB6@{spacing}", "link_spacing_mm": spacing,
                "span_mm": round(span), "load_kn_m": round(dead, 3), "side_load_kn_m": round(side, 3),
                "moment_kn_m": round(moment, 3), "moment_capacity_kn_m": round(strong, 3),
                "side_moment_kn_m": round(sideways, 3), "side_capacity_kn_m": round(weak, 3),
                "shear_kn": round(shear, 3), "shear_capacity_kn": round(capacity, 3),
                "deflection_mm": round(sag, 2), "deflection_limit_mm": round(limit, 2),
                "cover_mm": cover, "ratio": round(use, 3), "passed": use <= 1}
        if use <= 1:
            break
    return last or {"section_mm": [round(wall_mm), 150], "bars": None, "bar_mm": 0, "links": None, "passed": False}


def design_post(*, width_mm: float, beside_mm: float, height_mm: float, wall_mm: float, exterior: bool,
                wind_kpa: float = PRESSURE["outside"]) -> Row:
    """A post beside the opening that spans from the slab to the beam or slab above under wind."""
    place = "outside" if exterior else "inside"
    cover = COVER[place]
    share = width_mm / 2 + min(beside_mm / 2, MAX_WALL_SHARE)
    load = (wind_kpa if exterior else PRESSURE[place]) / 1000 * share
    moment, limit = 1.6 * load * height_mm**2 / 8e6, height_mm / 360
    last: Row = {}
    for b in (100, 150, 200):
        for dia in (10, 12):
            if not _fits(b, cover, dia, 2) or not _fits(wall_mm, cover, dia, 2):
                continue
            capacity, d, steel = _bending(b, wall_mm, cover, dia, 2)
            sag = _sag(b, wall_mm, d, steel, load, height_mm)
            use = max(moment / capacity, sag / limit)
            last = {"section_mm": [b, round(wall_mm)], "bars": f"4-DB{dia}", "bar_mm": dia, "links": "RB6@150",
                    "link_spacing_mm": 150, "height_mm": round(height_mm), "load_kn_m": round(load, 3),
                    "moment_kn_m": round(moment, 3), "moment_capacity_kn_m": round(capacity, 3),
                    "end_force_kn": round(1.6 * load * height_mm / 2000, 3),
                    "deflection_mm": round(sag, 2), "deflection_limit_mm": round(limit, 2),
                    "cover_mm": cover, "ratio": round(use, 3), "passed": use <= 1}
            if use <= 1:
                return last
    return last or {"section_mm": [150, round(wall_mm)], "bars": None, "bar_mm": 0, "links": None, "passed": False}


def design_end_tie(design: Row, post: Row | None) -> Row:
    """How one end that lacks the usual bearing is held: cast into the post, or doweled into the column beside it.

    The post carries the end as a short column while it also spans under the wind. The dowels carry it in shear friction across a
    plain joint, ACI 318-19 22.9 with a factor of 0.6. Their depth of 15 diameters is ASSUMED until the adhesive is chosen.
    """
    down = design["shear_kn"]
    if post is not None:
        b, h = post["section_mm"]
        steel = 4 * math.pi * post["bar_mm"] ** 2 / 4
        axial = down + 1.4 * CONCRETE * b * h * post["height_mm"] / 1e9
        capacity = 0.65 * 0.80 * (0.85 * FC * (b * h - steel) + FY * steel) / 1000
        # Up to a tenth of its strength the axial force does not lower the bending strength. Above that the two add up.
        share = axial / capacity
        ratio = max(share, post["ratio"]) if share <= 0.1 else share + post["ratio"]
        return {"to": "post", "force_kn": round(axial, 3), "capacity_kn": round(capacity, 3), "ratio": round(ratio, 3),
                "bars": design["bars"], "steel_kg": 0.0, "passed": ratio <= 1}
    force = math.hypot(down, 1.6 * design["side_load_kn_m"] * design["span_mm"] / 2000)
    row: Row = {}
    for dia in (10, 12, 16):
        capacity = 0.75 * 0.6 * 2 * math.pi * dia**2 / 4 * FY / 1000
        row = {"to": "column", "force_kn": round(force, 3), "capacity_kn": round(capacity, 3),
               "ratio": round(force / capacity, 3), "bars": f"2-DB{dia}", "embed_mm": 15 * dia, "lap_mm": 40 * dia,
               "steel_kg": round(2 * 55 * dia * UNIT_KG_M[dia] / 1000, 3), "passed": force <= capacity}
        if row["passed"]:
            break
    return row


def _hook_mm(dia: int) -> int:
    return 12 * dia


def bars_kg(design: Row, length_mm: float, count: int, bearing_mm: list[float] | None = None) -> float:
    """Bars and links of one member. Hooks at both ends of each bar, and two RB9 that hold the links of a lintel."""
    if not design.get("bar_mm"):
        return 0.0
    dia = int(design["bar_mm"])
    main = count * (length_mm + 2 * _hook_mm(dia)) * UNIT_KG_M[dia]
    hangers = 2 * length_mm * UNIT_KG_M[9] if bearing_mm is not None else 0.0
    b, h = design["section_mm"]
    link = 2 * (b + h - 4 * design["cover_mm"]) + 2 * 75
    links = (math.ceil(length_mm / design["link_spacing_mm"]) + 1) * link * UNIT_KG_M[LINK]
    return float(main + hangers + links) / 1000
