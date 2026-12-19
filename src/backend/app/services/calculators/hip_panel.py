"""Preliminary LP-1 selection. Preserve the calculated phase of each branch."""

from hashlib import sha256
import json
from typing import Any

KIND = "hip_din_4x18"
PROFILE = "hip_3p40_72m_v1"
SERVICE = {"main_breaker_type": "MCB", "main_breaker_poles": 3}
PANEL = {"bus_rating_a": 125, "module_capacity": 72, "usable_ways": 27, "main_ic_ka": 10}


def layout(calc: dict[str, Any]) -> dict[str, Any] | None:
    circuits = calc.get("circuits") or []
    if (calc.get("phase_count") != 3 or calc.get("voltage_ll") != 400 or calc.get("voltage_ln") != 230
            or calc.get("panel_id") != "LP-1" or calc.get("main_breaker_a") != 40
            or not 0 < (calc.get("main_current_a") or 0) <= 40 or len(circuits) != 21):
        return None
    phases: dict[str, list[str]] = {"A": [], "B": [], "C": []}
    ratings: dict[str, int] = {}
    for c in circuits:
        key, phase = c.get("circuit_id"), c.get("phase")
        if (phase not in phases or len(phases[phase]) >= 9 or not isinstance(key, str) or not key or key in ratings
                or c.get("poles") != 1 or c.get("breaker_type") != "RCBO" or c.get("ic_ka") != 6
                or c.get("rcd_type") != "RCBO 30mA" or c.get("requires_rcd") is not True
                or c.get("breaker_a") not in (6, 10, 16)):
            return None
        ratings[key] = int(c["breaker_a"])
        phases[phase].append(key)
    ways: list[dict[str, Any]] = []
    slots: dict[str, list[int]] = {}
    for row, (phase, keys) in enumerate(phases.items(), 2):
        keys.sort()
        for index in range(9):
            slot = 1 + len(ways)
            if index < len(keys):
                slots[keys[index]] = [slot]
            ways.append({"slot": slot, "phase": phase, "row": row, "start_module": 2 * index + 1,
                         "modules": 2, "reserved": index >= len(keys)})
    result: dict[str, Any] = {
        "layout_kind": KIND, "profile_id": PROFILE, "source_status": "derived_preliminary",
        "reference": "SCAFFOLD_RF05_HIP_CAD.md#lp-1", "enclosure": "LVSXM418",
        "main": {"row": 1, "start_module": 1, "modules": 3, "reference": "A9F84340", "amps": 40},
        "envelope_sha256": envelope()["sha256"],
        "rows": 4, "modules_per_row": 18, "ways": ways, "circuit_slots": slots,
        "branch_amps": ratings, "construction_release": False, "distribution": "NEEDS_EVIDENCE",
    }
    result["source_id"] = sha256(json.dumps([SERVICE, PANEL, result], sort_keys=True).encode()).hexdigest()
    return result


def apply(calc: dict[str, Any]) -> None:
    plan = layout(calc)
    if plan is None or {"panel_basis", "service_equipment", "preliminary_panel"}.intersection(calc):
        return
    for name, values in (("panel_basis", PANEL), ("service_equipment", SERVICE)):
        calc[name] = {**values, "field_sources": {
            field: {"source_status": "derived_preliminary", "profile_id": PROFILE,
                    "source_sha256": plan["source_id"]} for field in values
        }}
    calc["panel_basis"]["way_layout"] = plan
    calc["preliminary_panel"] = {
        "profile": PROFILE, "model": plan["enclosure"], "system": "3P 4W 400/230V",
        "branch_count": len(plan["circuit_slots"]), "status": "derived_preliminary",
        "source_sha256": plan["source_id"], "construction_release": False,
    }
    ref = (calc.get("service_panel_placement") or {}).get("coordination_reference") or {}
    if ref.get("source_sha256") == plan["envelope_sha256"]:
        ref["main_protection"] = "A9F84340 / PRELIMINARY"
    calc.setdefault("warnings", []).append(
        "LP-1 PRELIMINARY / 4x18M · ตรวจบัส ขั้วนิวทรัล ขนาดลูกย่อย กระแสลัดวงจร และระยะทำงานก่อนติดตั้ง"
    )


def envelope() -> dict[str, Any]:
    panel = {
        "model": "LVSXM418", "panel_layout": KIND, "source": "SCAFFOLD_RF05_HIP_CAD.md#lp-1",
        "dimensions_mm": {"width": 426, "height": 750, "depth": 125},
        "manufacturer_source": "https://download.se.com/files?p_Doc_Ref=Catalog-PrismaSeT-XS-S",
        "mounting_center_height_m": 1.5,
        "working_clearance_mm": {"width": 750, "depth": 1000, "door_swing_deg": 90},
    }
    return {"panel_profile": PROFILE, "panel": panel,
            "sha256": sha256(json.dumps(panel, sort_keys=True).encode()).hexdigest()}

