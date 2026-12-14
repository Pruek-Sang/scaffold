"""Structural quantities and loads from the completed house disciplines."""
from __future__ import annotations

import math
from typing import Any

from ..house_result import HouseCalculationResult
from .inputs import _room_area, _room_floor


def _calc_civil(
    spec: dict[str, Any],
    pass1_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Calculate civil/structural results.

    Pass 2 discipline: reads solar panel_count from Pass 1 solar result.
    Also reads HVAC outdoor unit weight for roof load consideration.
    """
    from app.services.calculators.civil import (
        dead_load_area,
        footing_area,
        load_combination,
        resolve_structural_profile,
        water_tank_load,
        solar_roof_load,
    )

    civil_spec = spec.get("civil", {})
    rooms = spec.get("rooms", [])

    profile = resolve_structural_profile(spec)
    warnings: list[str] = []

    # Dead loads per floor
    slab_t = float(civil_spec.get("slab_thickness_m", 0.15))
    concrete_unit_weight = float(profile["reinforced_concrete_unit_weight_kn_m3"])
    slab_dead = dead_load_area(slab_t, concrete_unit_weight)
    superimposed = profile["superimposed_dead_load_kn_m2"]
    superimposed_total = sum(float(value) for value in superimposed.values())
    total_dead_per_area = slab_dead + superimposed_total
    live_load_table = profile["live_load_kn_m2"]
    default_live_load = float(live_load_table["default"])

    # Live loads per room
    room_loads: list[dict[str, Any]] = []
    total_live = 0.0
    total_dead = 0.0
    floor_lineage = [
        isinstance(room, dict) and ("floor_number" in room or "floor_level" in room)
        for room in rooms
    ]
    if any(floor_lineage) and not all(floor_lineage):
        raise ValueError("Civil rooms have mixed floor lineage.")
    has_floor_lineage = bool(floor_lineage) and all(floor_lineage)
    floors = max(int(spec.get("floors", 1)), 1)
    inventory_multiplier = 1 if has_floor_lineage else floors
    for index, room in enumerate(rooms, start=1):
        area = _room_area(room)
        if area is None:
            raise ValueError(f"Civil room {index} has no positive source area.")
        rtype = str(room.get("type") or "living_room")
        area_basis = round(area, 3)
        live_load_kn_m2 = float(live_load_table.get(rtype, default_live_load))
        live_total = area_basis * live_load_kn_m2
        dead_total = area_basis * total_dead_per_area
        dead_only = profile["load_combinations"]["strength_dead_only"]
        dead_live = profile["load_combinations"]["strength_dead_live"]
        room_loads.append(
            {
                "room_id": str(room.get("id") or f"room-{index:03d}"),
                "name": str(room.get("name") or f"Room {index}"),
                "room_type": rtype,
                "floor_number": _room_floor(room),
                "area_m2": area_basis,
                "dead_load_kn_m2": round(total_dead_per_area, 3),
                "dead_load_kn": round(dead_total, 3),
                "live_load_kn_m2": round(live_load_kn_m2, 3),
                "live_load_kn": round(live_total, 3),
                "combo_dead_only_kn": round(
                    load_combination(
                        dead_total,
                        live_total,
                        factor_dead=float(dead_only["dead_factor"]),
                        factor_live=max(float(dead_only["live_factor"]), 1.0),
                    )
                    if float(dead_only["live_factor"]) > 0
                    else dead_total * float(dead_only["dead_factor"]),
                    3,
                ),
                "combo_dead_live_kn": round(
                    load_combination(
                        dead_total,
                        live_total,
                        factor_dead=float(dead_live["dead_factor"]),
                        factor_live=float(dead_live["live_factor"]),
                    ),
                    3,
                ),
                "source_status": str(room.get("source_status") or "calculated"),
            }
        )
        total_live += live_total
        total_dead += dead_total

    total_live *= inventory_multiplier
    total_dead *= inventory_multiplier

    from app.services.calculators.floor_plate_source import floor_slab_basis

    floor_geometry = spec.get("architecture_geometry")
    slab_basis = floor_slab_basis(floor_geometry) if isinstance(floor_geometry, dict) else None
    slab_replacement: dict[str, object] = {}
    if slab_basis is not None:
        plate_weight = sum(row["net_area_m2"] * row["slab_thickness_m"] for row in slab_basis) * concrete_unit_weight
        room_slab_weight = sum(row["area_m2"] for row in room_loads) * inventory_multiplier * slab_dead
        correction = plate_weight - room_slab_weight
        total_dead += correction
        slab_replacement = {"floor_slab_basis": slab_basis,
            "floor_slab_self_weight_kn": round(plate_weight, 3),
            "floor_slab_self_weight_correction_kn": round(correction, 3)}
        warnings.append("Floor plate proposal replaces room-only slab self-weight; engineer review required.")

    # Water tank load
    tank: dict[str, Any] = {}
    if spec.get("has_water_tank", True):
        sanitary_tank = pass1_result.sanitary.get("tank", {})
        if not isinstance(sanitary_tank, dict):
            raise ValueError("Civil calculation requires sanitary tank sizing.")
        tank_volume_l = float(
            sanitary_tank.get("rounded_volume_l")
            or sanitary_tank.get("volume_l")
            or 0.0
        )
        tank = water_tank_load(tank_volume_l)
        if tank.get("warning"):
            warnings.append(tank["warning"])

    # Solar structural load — read from Pass 1 solar result
    solar_load: dict[str, Any] = {}
    solar_result = pass1_result.solar
    if (
        solar_result.get("installed") is True
        and solar_result.get("calculation_status") == "calculated"
    ):
        panel_count_val = solar_result.get("panel_count")
        if panel_count_val is None:
            raise ValueError("Civil calculation requires calculated solar panel_count.")
        roof_area = spec.get("solar", {}).get("roof_area_m2")
        area_source: str | None = "explicit"
        if roof_area is None:
            raw_source = solar_result.get("roof_area_source")
            area_source = str(raw_source) if raw_source is not None else None
            if area_source == "roof_planes":
                roof_area = solar_result.get("available_roof_m2")
        if roof_area is None or not math.isfinite(float(roof_area)) or float(roof_area) <= 0:
            raise ValueError("NEEDS_ENGINEER_INPUT: confirm solar roof_area_m2 for civil loads.")
        solar_load = solar_roof_load(panel_count_val, roof_area_m2=float(roof_area))
        if area_source != "explicit":
            solar_load.update(roof_area_source=area_source, roof_area_m2=float(roof_area))
            warnings.append(
                f"Preliminary solar load uses gross roof area ({area_source}). "
                "Verify usable area, mounting reactions and local roof capacity."
            )

    # HVAC outdoor unit roof load — read from Pass 1 hvac
    hvac_result = pass1_result.hvac
    raw_hvac_roof_load_kn = hvac_result.get("outdoor_unit_weight_kg", 0.0) * 9.81 / 1000.0
    foundation_policy = spec.get("foundation_policy")
    hvac_roof_load_kn = (
        raw_hvac_roof_load_kn
        if foundation_policy is not None
        else round(raw_hvac_roof_load_kn, 3)
    )
    if hvac_roof_load_kn > 0:
        warnings.append(
            f"HVAC outdoor unit roof load ~{hvac_roof_load_kn:.2f} kN — "
            "verify roof structural capacity"
        )

    additional_dead_load = (
        float(tank.get("design_kn", 0.0))
        + float(solar_load.get("total_dead_kn", 0.0))
        + hvac_roof_load_kn
    )
    building_dead_load = total_dead + additional_dead_load
    combinations = profile["load_combinations"]
    dead_only_basis = combinations["strength_dead_only"]
    dead_live_basis = combinations["strength_dead_live"]
    dead_only_combo = building_dead_load * float(dead_only_basis["dead_factor"])
    dead_live_combo = load_combination(
        building_dead_load,
        total_live,
        factor_dead=float(dead_live_basis["dead_factor"]),
        factor_live=float(dead_live_basis["live_factor"]),
    )
    minimum_columns = int(profile["minimum_preliminary_column_count"])
    represented_room_count = len(room_loads) * inventory_multiplier
    column_count = max(represented_room_count // 2, minimum_columns)
    column_source: dict[str, Any] = {}
    foundation_policy = spec.get("foundation_policy")
    if foundation_policy is not None:
        from app.services.calculators.foundation_source import foundation_support_basis
        column_source = foundation_support_basis(spec.get("architecture_geometry", {}), foundation_policy)
        column_count = column_source["column_count"]
    load_per_column = dead_live_combo / column_count
    soil_q = float(
        civil_spec.get(
            "soil_bearing_kpa",
            civil_spec.get("regional_bearing_kpa", profile["soil_bearing_kpa_default"]),
        )
    )
    footing = footing_area(load_per_column, soil_q)
    footing.update(
        {
            "required_area_m2": footing["area_m2"],
            "soil_bearing_kpa": soil_q,
            "load_per_column_kn": round(load_per_column, 3),
            "source_status": "derived_preliminary",
            "soil_test_required": bool(profile["soil_test_required"]),
        }
    )
    if foundation_policy is not None:
        footing["required_area_exact_m2"] = load_per_column / soil_q
        footing["width_m"] = math.ceil(math.sqrt(max(footing["required_area_exact_m2"], footing["required_area_m2"]))*1000)/1000
    civil_seismic = civil_spec.get("seismic")
    seismic_design = (
        dict(civil_seismic)
        if isinstance(civil_seismic, dict)
        else {"status": "NEEDS_SITE_DATA"}
    )

    return {
        "calculation_profile": profile,
        **slab_replacement,
        "inventory_scope": (
            "all_floors" if has_floor_lineage else "per_floor_template"
        ),
        "inventory_multiplier": inventory_multiplier,
        "floor_count": floors,
        "slab_thickness_m": slab_t,
        "dead_load_components_kn_m2": {
            "slab": round(slab_dead, 3),
            **{key: round(float(value), 3) for key, value in superimposed.items()},
        },
        "total_dead_load_kn_m2": round(total_dead_per_area, 3),
        "slab_dead_load_kn_m2": round(slab_dead, 2),
        "room_loads": room_loads,
        "room_live_loads": [
            {"name": row["name"], "live_load_kn": row["live_load_kn"]}
            for row in room_loads
        ],
        "total_live_load_kn": round(total_live, 2),
        "total_dead_load_kn": round(building_dead_load, 2),
        "additional_dead_load_kn": round(additional_dead_load, 3),
        "load_combinations": {
            "strength_dead_only_kn": round(dead_only_combo, 3),
            "strength_dead_live_kn": round(dead_live_combo, 3),
        },
        "floor_load_combination_kn": round(dead_live_combo, 2),
        "column_basis": {
            "column_count": column_count,
            "load_per_column_kn": round(load_per_column, 3),
            "method": str(profile["column_count_method"]),
            "source_status": "derived_preliminary",
            **column_source,
        },
        "footing": footing,
        "materials": {
            "structural_system": str(profile["structural_system"]),
            "concrete_grade_ksc": float(profile["concrete_grade_ksc"]),
            "steel_grade": str(profile["steel_grade"]),
        },
        "seismic_design": seismic_design,
        "water_tank_load": tank,
        "solar_roof_load": solar_load,
        "hvac_roof_load_kn": (hvac_roof_load_kn if foundation_policy is not None else round(hvac_roof_load_kn, 3)),
        "warnings": warnings,
    }
