"""Bill of quantities and source evidence for the completed calculations."""
from __future__ import annotations

import math
from typing import Any, TypedDict

from ..boq_selection import floor_selection, panel_selection
from ..house_result import HouseCalculationResult
from .inputs import _room_area


class _OpeningQuantity(TypedDict):
    quantity: int
    room_trace: dict[str, int]
    source_statuses: set[str]
    ids: list[str]


def _calc_boq(
    spec: dict[str, Any],
    calculation_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Assemble BOQ quantity evidence from completed discipline results."""
    from app.services.calculators.boq import concrete_volume, qty_from_area

    rooms = [room for room in spec.get("rooms", []) if isinstance(room, dict)]
    floors = max(int(spec.get("floors", 1) or 1), 1)
    floor_lineage_flags = [
        "floor_number" in room or "floor_level" in room for room in rooms
    ]
    if any(floor_lineage_flags) and not all(floor_lineage_flags):
        raise ValueError("BOQ rooms have mixed floor lineage.")
    has_floor_lineage = all(floor_lineage_flags) and bool(floor_lineage_flags)
    items: list[dict[str, Any]] = []
    room_areas: list[float] = []

    def add_item(
        *,
        item: str,
        description: str,
        quantity: float,
        unit: str,
        discipline: str,
        section: str,
        kind: str,
        catalog_code: str,
        source_field: str,
        source_status: str = "calculated",
        system: str | None = None,
        quantity_trace: dict[str, float] | None = None,
        pricing_hold: str | None = None,
        required_rating: dict[str, Any] | None = None,
    ) -> None:
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError(f"BOQ item {item!r} has invalid quantity={quantity}")
        row: dict[str, Any] = {
            "item": item,
            "description": description,
            "quantity": round(quantity, 3),
            "unit": unit,
            "discipline": discipline,
            "section": section,
            "kind": kind,
            "catalog_code": catalog_code,
            "quantity_source_status": source_status,
            "source_status": source_status,
            "quantity_source_refs": [
                {
                    "source_table": "bim.calc_results",
                    "source_field": source_field,
                }
            ],
        }
        if system is not None:
            row["system"] = system
        if quantity_trace:
            row["quantity_trace"] = quantity_trace
        if pricing_hold:
            row["pricing_hold"] = pricing_hold
        if required_rating:
            row["required_rating"] = required_rating
        items.append(row)

    for index, room in enumerate(rooms, start=1):
        area = _room_area(room)
        if area is None:
            raise ValueError(f"BOQ room {room.get('name') or index} has no valid area.")
        room_areas.append(area)
        quantity = qty_from_area(area)
        room_id = str(room.get("id") or f"room-{index:03d}")
        add_item(
            item=f"Floor finish - {room.get('name', 'room')}",
            quantity=quantity,
            unit="m2",
            discipline="architecture",
            section="floor_finish",
            kind="floor_finish",
            source_field=f"architecture.rooms[{room_id}].area_m2",
            source_status="derived_preliminary",
            quantity_trace={room_id: round(quantity, 3)},
            **floor_selection(room, spec),
        )

    total_area = sum(room_areas)
    civil_spec = spec.get("civil", {})
    civil_spec = civil_spec if isinstance(civil_spec, dict) else {}
    slab_t = float(civil_spec.get("slab_thickness_m") or 0.15)
    repeats = 1 if has_floor_lineage else floors
    from app.services.calculators.floor_plate_source import floor_slab_basis

    floor_geometry = spec.get("architecture_geometry")
    slab_basis = floor_slab_basis(floor_geometry) if isinstance(floor_geometry, dict) else None
    slab_volume = (sum(row["net_area_m2"] * row["slab_thickness_m"] for row in slab_basis)
                   if slab_basis is not None else concrete_volume(1.0, slab_t, total_area) * repeats)
    add_item(
        item="Concrete floor slab",
        description="Concrete floor slab",
        quantity=slab_volume,
        unit="m3",
        discipline="civil",
        section="concrete",
        kind="concrete",
        catalog_code="CIV-CONCRETE-FLOOR-SLAB",
        source_field=("architecture_geometry.floors[*].floor_plate_source|slab_thickness_m"
                      if slab_basis is not None else "civil.room_loads|slab_thickness_m"),
    )

    warnings: list[str] = []
    circuits = calculation_result.electrical.get("circuits", [])
    if not isinstance(circuits, list):
        circuits = []
    if circuits:
        add_item(
            item="Main distribution panel",
            quantity=1.0,
            unit="set",
            discipline="electrical",
            section="panel",
            kind="distribution_panel",
            source_field="electrical.main_breaker_a|phase_count",
            system="house_electrical",
            **panel_selection(calculation_result.electrical),
        )
    else:
        warnings.append(
            "Electrical BOQ rows were not assembled because the authoritative "
            "electrical circuit result is unavailable."
        )
    load_catalog = {
        "air_conditioner": "ELEC-AC-UNIT",
        "water_heater": "ELEC-WATER-HEATER",
        "pump": "ELEC-WATER-PUMP",
        "ev_charger": "ELEC-EV-CHARGER",
        "ventilation_fan": "ELEC-VENT-FAN",
    }
    valid_room_ids = {str(room.get("id")) for room in rooms if room.get("id")}
    room_btu = {str(row["room_id"]): (row.get("ac_size") or {}).get("recommended_btu")
                for row in calculation_result.hvac.get("ac_rooms", []) if row.get("room_id")}
    for circuit in circuits:
        if not isinstance(circuit, dict):
            continue
        circuit_id = str(circuit["circuit_id"])
        load_type = str(circuit.get("type") or "general")
        protection = str(circuit.get("rcd_type") or "").strip()
        is_mcb = (
            not circuit.get("requires_rcd") and protection.upper() == "MCB"
            and circuit.get("breaker_type", "MCB") == "MCB"
        )
        poles, amps = int(circuit["poles"]), float(circuit["breaker_a"])
        rating = f"{poles}P-{amps:g}A"
        device = protection or "รอยืนยันชนิดอุปกรณ์ป้องกัน"
        # A requirement key keeps quantity lineage without impersonating a catalog SKU.
        add_item(
            item=f"Branch breaker {circuit_id}",
            description=f"อุปกรณ์ป้องกัน {device} {poles} ขั้ว {amps:g} A วงจร {circuit_id}",
            quantity=1.0,
            unit="each",
            discipline="electrical",
            section="branch_protection",
            kind="branch_breaker",
            catalog_code=f"ELEC-MCB-{rating}" if is_mcb else f"REQUIREMENT-{circuit_id}-{rating}",
            source_field=f"electrical.circuits[{circuit_id}].breaker_a",
            system="house_electrical",
        )
        if not is_mcb:
            items[-1]["pricing_hold"] = "รอยืนยันอุปกรณ์ให้ตรงชนิดและค่าป้องกันตามแบบ"
            ic_ka = circuit.get("ic_ka")
            if ic_ka is not None and type(ic_ka) in (float, int) and ic_ka > 0:
                items[-1]["description"] += f" · พิกัดตัด {ic_ka:g} kA"
                items[-1]["quantity_source_refs"].append({
                    "source_table": "bim.calc_results", "source_field": f"electrical.circuits[{circuit_id}].ic_ka",
                })
            items[-1]["required_protection"] = {"type": protection, "poles": poles, "rating_a": amps,
                                                 "requires_rcd": circuit.get("requires_rcd"), "ic_ka": ic_ka}
            items[-1]["quantity_source_refs"].append({
                "source_table": "bim.calc_results", "source_field": f"electrical.circuits[{circuit_id}].rcd_type",
            })
        if load_type in load_catalog:
            eq_qty = float(circuit.get("quantity") or 1.0)
            eq_room_ids = [
                str(rid)
                for rid in (circuit.get("room_ids") or [])
                if str(rid) in valid_room_ids
            ]
            eq_trace: dict[str, float] | None = None
            if eq_room_ids:
                share = round(eq_qty / len(eq_room_ids), 3)
                eq_trace = {rid: share for rid in eq_room_ids}
                remainder = round(eq_qty - sum(eq_trace.values()), 3)
                if abs(remainder) > 0:
                    eq_trace[eq_room_ids[0]] = round(eq_trace[eq_room_ids[0]] + remainder, 3)
                if load_type == "ventilation_fan":
                    # A large room can need more fans than the others on the same circuit.
                    eq_trace = {rid: float(circuit["device_counts_by_room"][rid]) for rid in eq_room_ids}
            add_item(
                item=str(circuit.get("name") or load_type),
                description=str(circuit.get("description") or load_type),
                quantity=eq_qty,
                unit="each",
                discipline="electrical",
                section="connected_equipment",
                kind=load_type,
                catalog_code=load_catalog[load_type],
                source_field=f"electrical.circuits[{circuit_id}].quantity",
                system="ev" if load_type == "ev_charger" else "house_electrical",
                quantity_trace=eq_trace,
            )
            if load_type in {"air_conditioner", "pump"}:
                if load_type == "air_conditioner":
                    sizes = {room_btu.get(room_id) for room_id in eq_room_ids}
                    size = sizes.pop() if len(sizes) == 1 else None
                    field, label, unit_label = "btu", "เครื่องปรับอากาศ", "บีทียู"
                else:
                    size = circuit.get("unit_power_w")
                    field, label, unit_label = "power_w", "เครื่องสูบน้ำ", "วัตต์"
                if isinstance(size, (int, float)) and math.isfinite(size) and size > 0:
                    items[-1]["required_rating"] = {field: size}
                    label += f" {size:g} {unit_label}"
                else:
                    items[-1]["pricing_hold"] = "รอยืนยันขนาดอุปกรณ์จากผลคำนวณ"
                items[-1]["description"] = f"{label} วงจร {circuit_id}"
            elif load_type == "ventilation_fan":
                model = (circuit.get("source_ref") or {}).get("model")
                items[-1]["required_rating"] = {"power_w": circuit.get("unit_power_w"), "model": model}
                items[-1]["description"] = f"พัดลมระบายอากาศ {model or 'รอเลือกรุ่น'} วงจร {circuit_id}"
                items[-1]["pricing_hold"] = "รอราคาพัดลม ฝาครอบ ช่องเจาะผนัง และค่าติดตั้ง"

    fixtures = calculation_result.sanitary.get("fixtures", [])
    fixture_counts: dict[str, int] = {}
    fixture_room_traces: dict[str, dict[str, float]] = {}
    for fixture in fixtures if isinstance(fixtures, list) else []:
        if isinstance(fixture, dict):
            fixture_type = str(fixture.get("fixture_type") or "fixture")
            fixture_counts[fixture_type] = fixture_counts.get(fixture_type, 0) + 1
            f_room_id = str(fixture.get("room_id") or "")
            if f_room_id in valid_room_ids:
                room_map = fixture_room_traces.setdefault(fixture_type, {})
                room_map[f_room_id] = round(room_map.get(f_room_id, 0.0) + 1.0, 3)
    for fixture_type, quantity in sorted(fixture_counts.items()):
        room_trace = fixture_room_traces.get(fixture_type)
        valid_trace = (
            room_trace
            if room_trace and abs(sum(room_trace.values()) - float(quantity)) <= 0.001
            else None
        )
        add_item(
            item=fixture_type.replace("_", " ").title(),
            description=f"Sanitary fixture: {fixture_type}",
            quantity=float(quantity),
            unit="each",
            discipline="sanitary",
            section="fixtures",
            kind=fixture_type,
            catalog_code=f"SAN-FIXTURE-{fixture_type.upper()}",
            source_field="sanitary.fixtures",
            source_status="derived_preliminary",
            system="sanitary",
            quantity_trace=valid_trace,
        )

    from app.services.opening_register import (
        OpeningScheduleType, classify_openings, opening_marks, opening_schedule_type, wet_room_ids,
    )

    wet_rooms = wet_room_ids(rooms)
    opening_groups: dict[OpeningScheduleType, _OpeningQuantity] = {}
    for index, opening in enumerate(classify_openings(spec.get("openings", []), rooms), start=1):
        if not isinstance(opening, dict):
            continue
        opening_type = str(opening.get("opening_type") or "").strip().lower()
        if opening_type not in {"door", "window"}:
            continue
        width_m = round(float(opening.get("width_m") or 0.0), 3)
        height_m = round(float(opening.get("height_m") or 0.0), 3)
        if width_m <= 0 or height_m <= 0:
            raise ValueError(
                f"BOQ opening {opening.get('id') or index} has invalid dimensions."
            )
        key = opening_schedule_type(opening)
        if key is None:
            continue
        group = opening_groups.setdefault(
            key,
            {"quantity": 0, "room_trace": {}, "source_statuses": set(), "ids": []},
        )
        group["quantity"] += 1
        if opening.get("id"):
            group["ids"].append(str(opening["id"]))
        room_id = str(opening.get("room_id") or "")
        if key.wet_room:
            # A shared door may be hosted on either wall. Count it once for the
            # unique wet room, retaining the host when the source is ambiguous.
            adjacent_wet = wet_rooms.intersection(
                (room_id, str(opening.get("connects_to_room_id") or ""))
            )
            if len(adjacent_wet) == 1:
                room_id = next(iter(adjacent_wet))
        if room_id:
            group["room_trace"][room_id] = group["room_trace"].get(room_id, 0) + 1
        group["source_statuses"].add(
            str(opening.get("status") or opening.get("source") or "derived_preliminary")
        )
    for key, tag in opening_marks(tuple(opening_groups)).items():
        group = opening_groups[key]
        opening_type, subtype = key.kind, key.subtype or "generic"
        if key.wet_room:
            subtype += " ห้องน้ำ บานกันชื้น UPVC/WPC รอยืนยันชนิด"
        width_mm, height_mm = key.width_mm, key.height_mm
        width_m, height_m = width_mm / 1000, height_mm / 1000
        source_status = (
            "persisted_geometry"
            if any(
                status in {"user", "engineer", "confirmed", "persisted_geometry"}
                for status in group["source_statuses"]
            )
            else "derived_preliminary"
        )
        add_item(
            item=f"{tag} {opening_type.title()}",
            description=(
                f"{tag} {opening_type.title()} {subtype}; "
                f"{width_mm}x{height_mm} mm ({width_m:g} x {height_m:g} m)"
            ),
            quantity=float(group["quantity"]),
            unit="each",
            discipline="door_window",
            section="doors" if opening_type == "door" else "windows",
            kind=opening_type,
            catalog_code=(
                f"REQUIREMENT-WET-DOOR-{tag}" if key.wet_room else
                "ARCH-DOOR-GENERIC" if opening_type == "door" else "ARCH-WINDOW-GENERIC"
            ),
            source_field="architecture_geometry.openings",
            source_status=source_status,
            quantity_trace={
                room_id: float(quantity)
                for room_id, quantity in group["room_trace"].items()
            },
        )

        if group["ids"]:
            items[-1]["quantity_source_ids"] = sorted(group["ids"])
        if key.wet_room:
            items[-1]["pricing_hold"] = "รอยืนยันชนิดบานกันชื้นและราคาที่ตรงขนาด"

    solar = calculation_result.solar
    if (
        solar.get("installed") is True
        and solar.get("calculation_status") == "calculated"
    ):
        raw_panel_watt = solar.get("panel_watt")
        panel_watt_val: float | None = (
            float(raw_panel_watt)
            if not isinstance(raw_panel_watt, bool)
            and isinstance(raw_panel_watt, (int, float))
            and math.isfinite(raw_panel_watt)
            and raw_panel_watt > 0
            else None
        )
        pv_desc = (
            f"แผงเซลล์แสงอาทิตย์ {panel_watt_val:g} W"
            if panel_watt_val is not None
            else "แผงเซลล์แสงอาทิตย์"
        )
        add_item(
            item="PV module",
            description=pv_desc,
            quantity=float(solar["panel_count"]),
            unit="each",
            discipline="electrical",
            section="solar",
            kind="pv_module",
            catalog_code="ELEC-SOLAR-PV-MODULE",
            source_field="solar.panel_count",
            system="solar_installed",
        )
        if panel_watt_val is not None:
            items[-1]["required_rating"] = {
                "panel_watt": panel_watt_val,
                "selection_scope": "installed_on_grid",
            }
        else:
            items[-1]["pricing_hold"] = "รอยืนยันขนาดแผงโซลาร์จากผลคำนวณ"
        for item, description, kind, catalog_code, source_field in (
            (
                "PV DC/AC protection set",
                "DC isolator, surge protection, AC isolation and PV breaker",
                "solar_protection",
                "ELEC-SOLAR-PROTECTION-SET",
                "solar.protection",
            ),
            (
                "PV mounting set",
                "Preliminary roof mounting set for calculated PV array",
                "solar_mounting",
                "ELEC-SOLAR-MOUNTING-SET",
                "solar.panel_count",
            ),
        ):
            add_item(
                item=item,
                description=description,
                quantity=1.0,
                unit="set",
                discipline="electrical",
                section="solar",
                kind=kind,
                catalog_code=catalog_code,
                source_field=source_field,
                source_status="derived_preliminary",
                system="solar_installed",
            )
        raw_inv_kw = (solar.get("inverter") or {}).get("inverter_kw")
        inv_kw_val: float | None = (
            float(raw_inv_kw)
            if not isinstance(raw_inv_kw, bool)
            and isinstance(raw_inv_kw, (int, float))
            and math.isfinite(raw_inv_kw)
            and raw_inv_kw > 0
            else None
        )
        solar_sys = str(solar.get("system_type") or "").strip()
        inv_prefix = (
            "อินเวอร์เตอร์เชื่อมต่อโครงข่าย"
            if solar_sys in {"", "on_grid"}
            else f"อินเวอร์เตอร์ระบบ {solar_sys}"
        )
        inv_desc = (
            f"{inv_prefix} {inv_kw_val:g} kW"
            if inv_kw_val is not None
            else inv_prefix
        )
        add_item(
            item="On-grid inverter",
            description=inv_desc,
            quantity=1.0,
            unit="each",
            discipline="electrical",
            section="solar",
            kind="solar_inverter",
            catalog_code="ELEC-SOLAR-INVERTER-ON-GRID",
            source_field="solar.inverter",
            source_status="derived_preliminary",
            system="solar_installed",
        )
        if inv_kw_val is not None and solar_sys:
            items[-1]["required_rating"] = {
                "rated_power_kw": inv_kw_val,
                "system_type": solar_sys,
            }
        else:
            items[-1]["pricing_hold"] = "รอยืนยันขนาดและชนิดอินเวอร์เตอร์จากผลคำนวณ"

    return {"items": items, "item_count": len(items), "warnings": warnings}
