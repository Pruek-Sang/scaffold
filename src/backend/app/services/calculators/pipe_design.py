"""Class, buried strength and capacity of the drafted pipes. Lengths in m, sizes in mm, pressures in MPa.

The ring check is the modified Iowa equation. Soil, compaction and the wheel are assumptions until a
site survey exists, so a passing row picks a class for the draft and never releases the pipe.
"""
from __future__ import annotations

import math
from typing import Any

Row = dict[str, Any]

TIS_17 = "มอก. 17-2561 ตาราง 2"
# Outside diameter and wall of the plain-ended pipe for classes 5, 8.5 and 13.5. A dash in the table is left out.
PVC: dict[int, tuple[float, dict[str, float]]] = {
    25: (34.0, {"8.5": 2.0, "13.5": 3.0}),
    40: (48.0, {"5": 1.5, "8.5": 2.3, "13.5": 3.5}),
    55: (60.0, {"5": 1.8, "8.5": 2.9, "13.5": 4.3}),
    80: (89.0, {"5": 2.6, "8.5": 4.1, "13.5": 6.4}),
    100: (114.0, {"5": 3.2, "8.5": 5.2, "13.5": 8.1}),
    125: (140.0, {"5": 3.9, "8.5": 6.4, "13.5": 9.9}),
    150: (165.0, {"5": 4.6, "8.5": 7.5, "13.5": 11.7}),
}
BOUGHT = {50: 55}  # The route register calls the 2 inch pipe DN50.
E_PVC = 2750.0
E_SOIL = 1.4  # Fine soil with light compaction. Compacted sand is three times stiffer or more.
SOIL_KN_M3 = 18.0
BEDDING, LAG = 0.1, 1.5
DEFLECTION_PERCENT = 5.0
WHEEL_KN, TYRE_M = 13.35, 0.114  # Point load of a passenger car garage, ASCE 7-16 4.10.1.
SPREAD = 1.15  # Growth of the loaded patch with depth, for both directions.
WALKED_KPA = 5.0
SHALLOW_M = 0.30  # Above this depth the ring equation is no proof, because the wheel bends the crown directly.
ROUGHNESS = 0.011
SELF_CLEANING_M_S = 0.6
# Discharge units of EN 12056-2 system I in l/s, with K = 0.5 for a dwelling.
DISCHARGE = {"water_closet": 2.0, "wc": 2.0, "toilet": 2.0, "lavatory": 0.5, "washbasin": 0.5, "shower": 0.6, "kitchen_sink": 0.8,
             "floor_drain": 0.8, "washing_machine": 0.8, "bathtub": 0.8, "bidet": 0.5, "laundry_sink": 0.8}
SOURCES = {
    "pipe": TIS_17, "ring": "Modified Iowa (AWWA M23 / Uni-Bell), K 0.1, DL 1.5, ยุบตัวไม่เกิน 5%",
    "wheel": "ล้อรถนั่ง 13.35 kN บน 114x114 มม. (ASCE 7-16 4.10.1) กระจาย 1.15H · กระแทก 1.3 ถึง 1.0 ตามความลึก (NRCS NEH 636)",
    "flow": "Manning n 0.011 ครึ่งท่อ · EN 12056-2 ระบบ I, K 0.5",
    "assumed": f"ASSUMED E' ดิน {E_SOIL} MPa, ดินถม {SOIL_KN_M3:g} kN/m3, คนเดิน {WALKED_KPA:g} kPa",
}


def _impact(cover: float) -> float:
    return 1.3 if cover < 0.305 else 1.2 if cover < 0.61 else 1.1 if cover < 0.914 else 1.0


def ring_check(od: float, wall: float, cover: float, wheel: bool) -> Row:
    """Deflection of one pipe ring under soil and either a wheel or people."""
    soil = SOIL_KN_M3 * max(cover, 0.0) / 1000
    live = WALKED_KPA / 1000
    if wheel:
        live = _impact(cover) * WHEEL_KN / (TYRE_M + SPREAD * max(cover, 0.0)) ** 2 / 1000
    middle = od - wall
    stiffness = 2 * E_PVC / 3 * (wall / middle) ** 3  # 8 E I / D^3
    deflection = 100 * BEDDING * (LAG * soil + live) / (stiffness + 0.061 * E_SOIL)
    return {"soil_kpa": round(1000 * soil, 2), "live_kpa": round(1000 * live, 2), "deflection_percent": round(deflection, 2),
            "deep_enough": not wheel or cover >= SHALLOW_M,
            "passed": deflection <= DEFLECTION_PERCENT and (not wheel or cover >= SHALLOW_M)}


def pvc_size(dn: int) -> tuple[float, dict[str, float]] | None:
    return PVC.get(BOUGHT.get(dn, dn))


def choose_class(dn: int, *, pressure: bool, cover: float | None, wheel: bool) -> Row | None:
    """Thinnest class for the duty that also holds the soil and the wheel. A pipe above ground needs no ring check.

    Drains start at class 8.5, which is the class of the public rate in the bill. Incoming water starts at 13.5.
    The other classes stay in ``checks`` for comparison only.
    """
    size = pvc_size(dn)
    if size is None:
        return None
    od, walls = size
    names = ["13.5"] if pressure else ["8.5", "13.5"]
    checks = {name: ring_check(od, wall, cover, wheel) for name, wall in walls.items()} if cover is not None else {}
    chosen = next((name for name in names if not checks or checks[name]["passed"]), names[-1])
    row = {"class": chosen, "od_mm": od, "wall_mm": walls[chosen], "bore_mm": round(od - 2 * walls[chosen], 1),
           "checks": checks, "check": checks.get(chosen)}
    row["slab"] = bool(checks) and wheel and not checks[chosen]["passed"]
    return row


def drain_flow(bore_mm: float, slope_percent: float, units: float, largest: float) -> Row:
    """Half full capacity against the probable flow of the fixtures above it."""
    bore = bore_mm / 1000
    velocity = (bore / 4) ** (2 / 3) * math.sqrt(max(slope_percent, 0.0) / 100) / ROUGHNESS
    capacity = velocity * math.pi * bore**2 / 8 * 1000
    needed = max(0.5 * math.sqrt(units), largest)
    return {"velocity_m_s": round(velocity, 2), "capacity_l_s": round(capacity, 2), "flow_l_s": round(needed, 2),
            "passed": capacity >= needed and velocity >= SELF_CLEANING_M_S}


def relief_slab(length_m: float, od_mm: float) -> Row:
    """Reinforced slab over a pipe that a wheel would load directly. It rests 300 mm on firm soil at each side.

    The wheel stands at midspan of a simply supported strip as wide as the tyre patch plus one slab depth each side.
    """
    depth, cover, bar, pitch = 0.15, 0.05, 12, 200
    trench = od_mm / 1000 + 0.30
    span = trench + 0.10
    strip = TYRE_M + 2 * depth
    moment = 1.7 * 1.3 * WHEEL_KN / strip * span / 4 + 1.4 * 24 * depth * span**2 / 8
    d = depth - cover - bar / 2000
    area = math.pi * bar**2 / 4 * 1000 / pitch
    strength = 0.9 * area * 390 * (1000 * d - area * 390 / (2 * 0.85 * 17.65 * 1000)) / 1e6
    width = trench + 0.60
    return {"width_m": round(width, 3), "depth_m": depth, "length_m": round(length_m + 0.6, 3), "bars": f"DB{bar}@{pitch} สองทาง",
            "moment_kn_m_m": round(moment, 2), "strength_kn_m_m": round(strength, 2), "passed": moment <= strength,
            "concrete_m3": round(width * depth * (length_m + 0.6), 3)}
