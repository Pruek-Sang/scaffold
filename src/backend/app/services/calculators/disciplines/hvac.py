"""Room cooling demand and equipment selection."""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from .inputs import _profile_rules, _room_floor, _room_key
from .supply import _branch_supply


def _calc_hvac(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate HVAC/AC results for all rooms.

    Pass 1 discipline: runs independently.

    อ้างอิง: ASHRAE fundamentals, วสท. 2001-56 §4.6, EGAT label 5
    """
    from app.services.calculators.hvac import (
        ac_circuit_load,
        ac_power_consumption,
        ac_unit_size,
        btu_per_room,
    )

    rooms = spec.get("rooms", [])
    orientation = spec.get("orientation", "")
    hvac_spec = spec.get("hvac", {})
    # The equipment selection minimum is not the EER of an installed unit.
    minimum_eer: float | None = None
    if isinstance(hvac_spec, dict) and "ac.eer_min_default" in hvac_spec:
        raw_minimum = hvac_spec["ac.eer_min_default"]
        if isinstance(raw_minimum, dict):
            raw_minimum = raw_minimum.get("value")
        try:
            minimum_eer = float(raw_minimum)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Invalid hvac.ac.eer_min_default") from exc
        if isinstance(raw_minimum, bool) or not math.isfinite(minimum_eer) or minimum_eer <= 0:
            raise ValueError("Invalid hvac.ac.eer_min_default")
    policy = _profile_rules(spec, "hvac").get("conditioning_policy")
    if (not isinstance(policy, dict)
            or not isinstance(policy.get("profile_id"), str)
            or not policy["profile_id"].strip()
            or not isinstance(policy.get("room_types"), list)
            or any(not isinstance(value, str) or not value.strip() for value in policy["room_types"])):
        raise ValueError("HVAC_CONDITIONING_POLICY_INVALID: profile_id and room_types are required")
    eligible_types = {_room_key({"type": value}) for value in policy["room_types"]}
    ac_target_override = hvac_spec.get("ac_target_rooms") if isinstance(hvac_spec, dict) else None
    if isinstance(ac_target_override, dict) and "value" in ac_target_override:
        ac_target_override = ac_target_override.get("value")
    if isinstance(ac_target_override, list):
        eligible_types = {_room_key({"type": str(value)}) for value in ac_target_override if str(value).strip()}
    explicit_room_ids: set[str] = set()
    electrical = spec.get("electrical", {})
    for load in electrical.get("loads", []) if isinstance(electrical, dict) else []:
        if not isinstance(load, dict) or str(load.get("type") or "").strip().lower() != "air_conditioner":
            continue
        from app.services.calculators.electrical_ownership import resolve_explicit_load_owner

        load = resolve_explicit_load_owner(
            load, rooms, _profile_rules(spec, "electrical")["explicit_load_ownership_policy"],
        )
        if isinstance(load.get("room_ids"), list):
            explicit_room_ids.update(str(value) for value in load["room_ids"] if value is not None)
        if load.get("room_id") is not None:
            explicit_room_ids.add(str(load["room_id"]))

    ac_rooms: list[dict[str, Any]] = []
    total_btu = 0
    warnings: list[str] = []
    branch_supply: tuple[float, float] | None = None

    for room in rooms:
        room_type = _room_key(room)
        room_id = str(room.get("id") or room.get("name") or "")
        explicitly_selected = room_id in explicit_room_ids
        if room_type not in eligible_types and not explicitly_selected:
            continue

        w = room.get("width", 0.0)
        length = room.get("length", 0.0)
        area = w * length
        if area <= 0:
            continue

        occupants = hvac_spec.get("occupants_per_room", 2)

        # Calculate BTU
        btu_result = btu_per_room(
            room_area_m2=area,
            occupants=occupants,
            room_type=room_type,
            orientation=orientation,
        )

        from app.services.calculators.equipment_selection import (
            EDITION, SPLITS, cooling_screen, room_conditions, split_reference,
        )

        coordinated = spec.get("equipment_edition") == EDITION
        if coordinated:
            envelope = room_conditions(spec["architecture_geometry"], spec["cooling_finishes"], room_id)
            btu_result = cooling_screen(btu_result, envelope, area)

        # AC unit size
        ac_size = ac_unit_size(btu_result["btu_required"])

        # Power consumption — use standard AC size, not raw BTU
        capacity = ac_size["recommended_btu"]
        unit = split_reference(capacity) if coordinated and capacity in SPLITS else None
        # Use the published capacity, not the rounded catalogue class, for both calculations.
        cooling_btu = unit["cooling_kw"] * 3412.142 if unit else capacity
        if unit and cooling_btu < btu_result["btu_required"]:
            raise ValueError(f"{room_id}: insufficient capacity for {unit['indoor']}")
        rating = cooling_btu / unit["input_w"] if unit else None
        power = ac_power_consumption(cooling_btu, eer=rating)
        if unit:
            power["eer"] = round(power["eer"], 3)
        if minimum_eer is not None and power["eer"] < minimum_eer:
            warnings.append(
                f"{room.get('name') or room_id} คำนวณโหลดไฟฟ้าเผื่อความปลอดภัยที่ EER {power['eer']:g} "
                f"(เกณฑ์เลือกรุ่นประหยัดไฟ >= {minimum_eer:g}) "
                f"ให้ยืนยันรุ่นและกำลังไฟจริงจากแค็ตตาล็อกก่อนสั่งซื้อ"
            )

        # Circuit load — use standard AC size, not raw BTU
        if branch_supply is None:
            branch_supply = _branch_supply(spec)
        voltage_ln, pf = branch_supply
        circuit = ac_circuit_load(cooling_btu, voltage=voltage_ln, pf=pf, eer=rating)

        ac_rooms.append(
            {
                "room_id": room_id,
                "conditioning_basis": "explicit_load_room" if explicitly_selected else "preliminary_room_policy",
                "room_name": room.get("name", "unknown"),
                "room_type": room_type,
                "floor_number": _room_floor(room),
                "area_m2": round(area, 2),
                "btu": btu_result,
                "ac_size": ac_size,
                **({"reference_equipment": unit} if unit else {}),
                "power": power,
                "eer_basis": {
                    "calculation": power["eer"],
                    "minimum": minimum_eer,
                    "calculation_policy": "reference_nameplate" if unit else "conservative_electrical_sizing",
                    "model_verified": False,
                },
                "circuit_load": circuit,
            }
        )
        total_btu += btu_result["btu_required"]

    # Outdoor unit weight estimate (rough: 1kg per 1000 BTU)
    outdoor_unit_weight_kg = total_btu / 1000.0 * 1.5  # 1.5 kg per 1000 BTU typical

    outdoor: list[dict[str, Any]] = []
    if any("reference_equipment" in r for r in ac_rooms):
        for room_load in ac_rooms:
            selected = room_load.get("reference_equipment")
            if selected:
                model, mass = selected["outdoor"], selected["outdoor_kg"]
            else:
                # Keep the legacy estimate for this room alone when no reference fits.
                model = "unselected_split_cdu"
                mass = room_load["btu"]["btu_required"] * 1.5 / 1000
                warnings.append(f"{room_load['room_id']} ไม่พบรุ่นแอร์ตรงขนาด ใช้น้ำหนักประมาณการเฉพาะห้องนี้")
            outdoor.append({"id": "CDU-" + room_load["room_id"], "model": model, "mass_kg": mass})
        outdoor_unit_weight_kg = math.fsum(u["mass_kg"] for u in outdoor)
    return {
        "ac_rooms": ac_rooms,
        **({"outdoor_units": outdoor} if outdoor else {}),
        "conditioning_policy": deepcopy(policy),
        "conditioning_scope": "preliminary_room_sizing_not_installed_equipment",
        "total_btu": total_btu,
        "outdoor_unit_weight_kg": outdoor_unit_weight_kg if outdoor else round(outdoor_unit_weight_kg, 1),
        "warnings": warnings,
    }
