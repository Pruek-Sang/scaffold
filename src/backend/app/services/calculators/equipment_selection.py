"""Reference equipment for preliminary coordination. No installation approval."""
from __future__ import annotations

import math
import re
from typing import Any

EDITION = "coordination-2026-12-21/1"
DAIKIN = "https://daikin.co.th/assets/uploads/product/59/product_manual/FTKQ-Y.pdf#page=32"
SHOWER = "https://www.panasonic.com/content/dam/panasonic/th/th/pdf/Operating-Instructions-DH-3WL2TW.pdf#page=14"
SHOWER_REFERENCE = "DH-3WL2TW"  # Replaces DH-3WL1TW, which the shop lists as discontinued.
SHOWER_WATTS, SHOWER_CORD_MM2 = 3500, 2.5  # Rated input and the supply cord in the same manual. It gives no breaker size.
SHOWER_LEVEL_M = 1.60  # Planning datum at the unit, not a measured inlet elevation.
# The manual covers DH-3WL2 and gives 9.8 kPa for the non-pump W series by the earlier code DH-3WL1.
SHOWER_PRESSURE_KPA = (9.8, 380.0)  # Manual EN13, before installation.
SHOWER_PRESSURE_SOURCE = SHOWER.partition("#")[0] + "#page=13"
# Shop page of a priced heater to its maker and model.
_HEATERS = {"291915": "TURBORA P3500", "1329359": f"Panasonic {SHOWER_REFERENCE}"}
# Nominal class to suffix, cooling kW, rated input W and outdoor mass in kg.
SPLITS = {9000: ("09", 2.7, 860, 21), 12000: ("12", 3.6, 1130, 24),
          18000: ("18", 5.3, 1740, 32)}


def heater_price_note(catalog_code: Any, source_url: Any) -> str:
    """Name the heater behind a printed price beside the drawn one. The price row of each Run decides, not the drawing."""
    page = re.match(r"https://www\.homepro\.co\.th/p/(\d+)(?:\?|$)", str(source_url or ""))
    model = _HEATERS.get(page[1]) if page else None
    if catalog_code != "ELEC-WATER-HEATER" or page is None or model is None:
        return ""
    drawn = f"Panasonic {SHOWER_REFERENCE}"
    if model == drawn:
        return f"ราคาเครื่องเป็นของ {model} (HomePro {page[1]}) ตรงกับรุ่นในแบบ"
    return (f"ราคาเครื่องเป็นของ {model} (HomePro {page[1]}) ส่วนรุ่นเทียบในแบบคือ {drawn} "
            "เป็นคนละรุ่น ให้เลือกรุ่นเดียวก่อนสั่งซื้อ")


def split_reference(capacity: int) -> dict[str, Any]:
    if capacity not in SPLITS:
        raise ValueError(f"No equipment reference for {capacity} BTU/h")
    suffix, cooling, watts, kg = SPLITS[capacity]
    return {"indoor": f"FTKQ{suffix}YV2S", "outdoor": f"RKQ{suffix}YV2S",
            "input_w": watts, "cooling_kw": cooling, "outdoor_kg": kg, "indoor_height_mm": 285,
            "source": DAIKIN, "edition": EDITION, "status": "PROVISIONAL"}


def room_conditions(geometry: dict[str, Any], finishes: list[dict[str, Any]], room_id: str) -> dict[str, Any]:
    """Take actual headroom and projected glass by facade. Plan north is +Y."""
    finish, = [f for f in finishes if f["room_id"] == room_id]
    room, = [r for r in geometry["rooms"] if r["id"] == room_id]
    h = float(finish["height_above_floor_mm"]) / 1000
    points = [(v["x_m"], v["y_m"]) for v in geometry["boundaries"] if v["room_id"] == room_id]
    if not points or finish["floor_id"] != room["floor_id"] or not math.isfinite(h) or h <= 0:
        raise ValueError(f"Invalid cooling envelope {room_id}")
    cx, cy = (math.fsum(p[i] for p in points) / len(points) for i in (0, 1))
    sides = dict.fromkeys(("north", "east", "south", "west"), 0.0)
    walls = {w["id"]: w for w in geometry["walls"]}
    glass = []
    for op in geometry["openings"]:
        if op["room_id"] != room_id or op["opening_type"] != "window":
            continue
        w = walls[op.get("wall_segment_id") or op["host_wall_segment_id"]]
        x, y, u, v = (float(w[k]) for k in ("start_x_m", "start_y_m", "end_x_m", "end_y_m"))
        nx, ny = y - v, u - x
        if nx * (cx - x) + ny * (cy - y) > 0:
            nx, ny = -nx, -ny
        side = ("east" if nx > 0 else "west") if abs(nx) > abs(ny) else ("north" if ny > 0 else "south")
        area = float(op["width_m"]) * float(op["height_m"])
        if "round" in str(op.get("opening_subtype")):
            area *= math.pi / 4
        if not area > 0 or not math.isfinite(area) or not math.hypot(nx, ny):
            raise ValueError(f"Invalid opening {op['id']}")
        sides[side] += area
        glass.append({"id": op["id"], "facade": side, "opening_m2": area})
    return {"height_m": h, "finish_id": finish["finish_id"], "opening_m2": sides, "windows": glass,
            "basis": "PROVISIONAL gross window area including frame, +Y plan north"}


def cooling_screen(btu: dict[str, Any], envelope: dict[str, Any], area: float) -> dict[str, Any]:
    """Screen sensitivity to additional volume and solar exposure, retaining original sizing as a floor."""
    sides = envelope["opening_m2"]
    volume = max(1., envelope["height_m"] / 2.7)
    exposed = sides["west"] + sides["south"]
    factor = 1 + .1 * min(1., exposed / area)
    candidate = math.ceil((area * btu["base_btu_m2"] * volume + btu["occupant_load_btu"]) * factor)
    return {**btu, "envelope": envelope, "initial_btu": btu["btu_required"],
            "sensitivity_btu": candidate, "btu_required": max(candidate, btu["btu_required"]),
            "sensitivity_basis": "Preliminary only. Scale base volume above 2.70 m, weight the existing "
                                 "10% west/south allowance by opening/floor area. No heat balance or SHGC data."}
