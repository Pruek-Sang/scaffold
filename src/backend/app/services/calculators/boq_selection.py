"""Derive price lookup keys from frozen design inputs, independently of quantities."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, NotRequired, TypedDict

FLOOR_USES = {
    "FL1": ("แห้ง", "ห้องแห้งในบ้าน", "วัสดุและบัวเชิงผนัง"),
    "FL2": ("ใช้น้ำ", "ห้องที่ใช้น้ำ", "วัสดุ ค่ากันลื่น ระดับลดพื้น และกันซึม"),
    "FL3": ("รถ", "ที่จอดรถ", "ผิวรับล้อรถ ค่ากันลื่น และความลาด"),
    "FL4": ("โล่ง", "ระเบียงและเฉลียง", "วัสดุ ค่ากันลื่น ความลาด และกันซึม"),
}
# Assumed materials of a reference house until the project selects its own. Each code has a dated price source.
FLOOR_DEFAULTS = {
    "FL1": "FLOOR-SPC-5MM", "FL2": "FLOOR-PORCELAIN-12X24-R10",
    "FL3": "FLOOR-WASHED-GRAVEL", "FL4": "FLOOR-PORCELAIN-12X12-R11",
}
_FLOOR_NAMES = {
    "FLOOR-SPC-5MM": "กระเบื้อง SPC ลายไม้ คลิกล็อก 5 มม.",
    "FLOOR-PORCELAIN-12X24-R10": "กระเบื้องพอร์ซเลน 12x24 นิ้ว กันลื่น R10",
    "FLOOR-WASHED-GRAVEL": "กรวดล้าง",
    "FLOOR-PORCELAIN-12X12-R11": "กระเบื้องพอร์ซเลน 12x12 นิ้ว กันลื่น R11",
}
_SPECIAL = {
    **dict.fromkeys(("bathroom", "toilet", "shower", "powder_room", "kitchen", "laundry", "utility", "utility_room"), "FL2"),
    **dict.fromkeys(("parking", "garage", "carport"), "FL3"),
    **dict.fromkeys(("terrace", "balcony", "porch", "veranda"), "FL4"),
}


def floor_code(room_type: Any) -> str | None:
    """A room use is not a material or a price."""
    kind = str(room_type or "").strip().lower()
    return _SPECIAL.get(kind, "FL1") if kind and kind != "unknown" else None


class Selection(TypedDict):
    description: str
    catalog_code: str
    pricing_hold: NotRequired[str]
    required_rating: NotRequired[dict[str, Any]]


def floor_selection(room: Mapping[str, Any], spec: Mapping[str, Any]) -> Selection:
    """Only an explicit catalog SKU for this use may enter the price lookup."""
    use = floor_code(room.get("room_type") or room.get("type"))
    architecture = spec.get("architecture")
    choices = architecture.get("floor_material_by_use") if isinstance(architecture, Mapping) else None
    selected = choices.get(use) if use and isinstance(choices, Mapping) else None
    code = selected.strip() if isinstance(selected, str) else ""
    label = f"วัสดุปูพื้น {use or 'ไม่ระบุการใช้'}"
    if (not code or code.upper() == "ARCH-FLOOR-FINISH-GENERIC"
            or code.upper() in FLOOR_USES or code.upper().startswith("REQUIREMENT-")):
        return {
            "description": label,
            "catalog_code": f"REQUIREMENT-FLOOR-{use or 'UNKNOWN'}",
            "pricing_hold": f"รอเลือกรหัสวัสดุพื้น {use}" if use else "รอยืนยันการใช้ห้องและวัสดุพื้น",
        }
    return {"description": f"{label} · {_FLOOR_NAMES.get(code, code)}", "catalog_code": code}


def panel_selection(electrical: Mapping[str, Any]) -> Selection:
    """Read final phase count and main device rating, never the meter or a branch."""
    phases = electrical.get("phase_count")
    amps = electrical.get("main_breaker_a")
    if (type(phases) is not int or phases not in (1, 3)
            or isinstance(amps, bool) or not isinstance(amps, (int, float)) or amps <= 0
            or (isinstance(amps, float) and (not math.isfinite(amps) or not amps.is_integer()))):
        return {
            "description": "ตู้เมนไฟฟ้าพร้อมอุปกรณ์ป้องกันหลัก",
            "catalog_code": "REQUIREMENT-MDB-UNKNOWN",
            "pricing_hold": "รอยืนยันจำนวนเฟสและพิกัดเบรกเกอร์เมน",
        }
    amps = int(amps)
    return {
        "description": f"ตู้เมนไฟฟ้า {phases} เฟส พร้อมเบรกเกอร์เมน {amps} A",
        "catalog_code": f"ELEC-MDB-{phases}PH-{amps}A",
        "required_rating": {"phase_count": phases, "main_breaker_a": amps},
    }
