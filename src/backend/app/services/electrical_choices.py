"""Preliminary choices that the owner, the engineer or the internet provider may change. This is the one file to edit.

A new Run reads the values here and freezes them, so the drawings, the 3D model, the IFC and the budget change
together. An earlier Run keeps its own values. Once a release has used these prices, add a new edition in
`public_price_reference.equipment_price_snapshot` instead of changing the numbers under the same edition.
"""
from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

SCHEMA = "scaffold.surge_protection/1"

# One surge protective device and its own breaker for each service, by phase count.
# Ratings, width and the breaker come from the maker's data sheets of A9L40501 and A9L40601.
SPD: dict[int, dict[str, Any]] = {
    1: {"model": "A9L40501", "name": "iPRD40r 1P+N", "type": "Type 2", "in_ka": 15, "imax_ka": 40, "uc_v": 350,
        "up_kv": 1.6, "modules": 2,
        "breaker": {"model": "A9F74240", "name": "iC60N C40 2P", "poles": 2, "amps": 40, "modules": 2}},
    3: {"model": "A9L40601", "name": "iPRD40r 3P+N", "type": "Type 2", "in_ka": 15, "imax_ka": 40, "uc_v": 350,
        "up_kv": 1.4, "modules": 4,
        "breaker": {"model": "A9F74340", "name": "iC60N C40 3P", "poles": 3, "amps": 40, "modules": 3}},
}
SPD_HOLDS = [
    "ต่อหลังจุดที่แยกนิวทรัลกับสายดิน เพราะคู่มือรุ่นนี้ระบุระบบ TT และ TN-S",
    "วิศวกรยืนยันรุ่น สายต่อ กระแสลัดวงจร และการประสาน C40 กับเมนก่อนซื้อ",
]

_RETAILER = "https://trp.co.th/downloads/2024/2024SCHNEIDER.pdf#page=9"
_BREAKERS = "https://www.sqdgroups.com/product/acti9/acti9-ic60n/"
_SPD_NOTE = "ราคาปี 2567 ต้นทางไม่ระบุ VAT สมมติว่ายังไม่รวม ค่าประกอบถือรวมในงานตู้ รอใบเสนอราคา"
_BREAKER_NOTE = "ราคาหน้าเว็บ 29 ธ.ค. 2569 หน้าเดียวกันมีราคาต่ำกว่า จึงใช้ค่าบน ไม่ระบุ VAT สมมติว่ายังไม่รวม รอใบเสนอราคา"
SPD_PRICES: dict[str, dict[str, Any]] = {
    "A9L40501": {"amount": 9100, "url": _RETAILER, "source": "Schneider Retailer 2024 หน้า C11", "note": _SPD_NOTE,
                 "vat_basis": "ASSUMED_EXCLUDED"},
    "A9L40601": {"amount": 18200, "url": _RETAILER, "source": "Schneider Retailer 2024 หน้า C11", "note": _SPD_NOTE,
                 "vat_basis": "ASSUMED_EXCLUDED"},
    "A9F74240": {"amount": 1200, "url": _BREAKERS, "source": "SQD Group · iC60N 2P 40 A", "note": _BREAKER_NOTE,
                 "vat_basis": "ASSUMED_EXCLUDED"},
    "A9F74340": {"amount": 2450, "url": _BREAKERS, "source": "SQD Group · iC60N 3P 40 A", "note": _BREAKER_NOTE,
                 "vat_basis": "ASSUMED_EXCLUDED"},
}

# Spare length of every Cat6 cable, as a part of its measured route.
CABLE_SPARE = 0.10

# The communication conduits run this far below the power conduits of the same ceiling, from axis to axis, so the two
# systems never lie in one another. A draft choice that fits the space over the lamps. It is not a separation rule.
BELOW_POWER_M = 0.05

# Where the provider's line reaches the house: the front wall, as straight as possible from the rack to the road.
# The height at the boundary is the lower end of 5.5 to 5.9 m, which the NBTC office gave for lines over a minor road.
# https://www.thebangkokinsight.com/news/pr-news/10505/ (8 May 2018). It is not a rule for a drop to a house.
INTERNET_ENTRY = {"wall_height_m": 2.60, "boundary_height_m": 5.50, "from_opening_m": 0.35, "from_camera_m": 0.50}


def _rail_place(layout: Mapping[str, Any], need: int) -> dict[str, Any] | None:
    """The first run of free modules on one rail of a drawn DIN panel."""
    width, main = layout.get("modules_per_row"), layout.get("main") or {}
    ways = layout.get("ways") or []
    if not isinstance(width, int) or "start_module" not in main or any("start_module" not in way for way in ways):
        return None
    for row in range(1, int(layout["rows"]) + 1):
        shut: set[int] = set()
        for part in [main, *(way for way in ways if not way["reserved"])]:
            if part["row"] == row:
                shut.update(range(part["start_module"], part["start_module"] + part["modules"]))
        for start in range(1, width - need + 2):
            span = set(range(start, start + need))
            if span & shut:
                continue
            used = [way["slot"] for way in ways if way["reserved"] and way["row"] == row
                    and span & set(range(way["start_module"], way["start_module"] + way["modules"]))]
            return {"row": row, "first_module": start, "last_module": start + need - 1, "spare_ways": used}
    return None


def surge_protection(electrical: Mapping[str, Any]) -> dict[str, Any] | None:
    """The chosen device for the service of this Run and its place in the drawn panel. None for another service."""
    choice = SPD.get(int(electrical.get("phase_count") or 0))
    if choice is None:
        return None
    need = choice["modules"] + choice["breaker"]["modules"]
    layout = (electrical.get("panel_basis") or {}).get("way_layout") or {}
    return {"schema": SCHEMA, "status": "PRELIMINARY", "installation_verified": False, **copy.deepcopy(choice),
            "total_modules": need, "place": _rail_place(layout, need), "holds": list(SPD_HOLDS)}
