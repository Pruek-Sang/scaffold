"""
House Calculator Orchestrator — Parallel Multi-Discipline Calculation
=====================================================================
Runs all discipline calculators in source-dependency order:

Pass 1: Architecture, Sanitary, HVAC and Earthing source calculations.
Pass 2: Electrical consumes Sanitary and HVAC.
Pass 3: Solar and RCD review consume authoritative Electrical circuits.
Pass 4: Civil and BOQ consume the completed discipline result.

Input: HouseSpec (dict with all project parameters)
Output: HouseCalculationResult (aggregated results from all disciplines)

อ้างอิง: วสท. 1008-38, วสท. 2001-56, DEDE คู่มือออกแบบ
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import math
import time
from copy import deepcopy
from typing import Any, TypedDict

logger = logging.getLogger("scaffold.calculators.orchestrator")


class HouseCalculationResult:
    """Aggregated result from all discipline calculations."""

    def __init__(self) -> None:
        self.architecture: dict[str, Any] = {}
        self.electrical: dict[str, Any] = {}
        self.civil: dict[str, Any] = {}
        self.sanitary: dict[str, Any] = {}
        self.solar: dict[str, Any] = {}
        self.boq: dict[str, Any] = {}
        self.hvac: dict[str, Any] = {}
        self.earthing: dict[str, Any] = {}
        self.rcd_compliance: dict[str, Any] = {}
        self.warnings: list[str] = []
        self.errors: list[dict[str, str]] = []
        self.duration_ms: int = 0
        self.discipline_count: int = 0
        self.discipline_results: dict[str, str] = {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "architecture": self.architecture,
            "electrical": self.electrical,
            "civil": self.civil,
            "sanitary": self.sanitary,
            "solar": self.solar,
            "boq": self.boq,
            "hvac": self.hvac,
            "earthing": self.earthing,
            "rcd_compliance": self.rcd_compliance,
            "warnings": self.warnings,
            "errors": self.errors,
            "duration_ms": self.duration_ms,
            "discipline_count": self.discipline_count,
            "discipline_results": self.discipline_results,
        }


async def calculate_house(spec: dict[str, Any]) -> HouseCalculationResult:
    """
    Run all discipline calculators in source-dependency order.

    Errors in one discipline do NOT affect others — captured and reported.
    """
    result = HouseCalculationResult()
    start = time.monotonic()

    async def _run_discipline(name: str, func: Any, *args: Any, **kwargs: Any) -> None:
        """Run a single discipline off the event loop when synchronous, capturing errors."""
        try:
            if inspect.iscoroutinefunction(func):
                output = await func(*args, **kwargs)
            else:
                output = await asyncio.to_thread(func, *args, **kwargs)
                if asyncio.iscoroutine(output):
                    output = await output
            setattr(result, name, output)
            result.discipline_results[name] = "ok"
            result.discipline_count += 1
        except Exception as exc:
            logger.error("Discipline %s failed: %s", name, exc)
            result.errors.append({"discipline": name, "error": str(exc)})
            result.discipline_results[name] = "error"

    # ── Pass 1: Independent disciplines (deterministic order off event loop) ──
    await _run_discipline("architecture", _calc_architecture, spec)
    await _run_discipline("sanitary", _calc_sanitary, spec)
    await _run_discipline("hvac", _calc_hvac, spec)
    await _run_discipline("earthing", _calc_earthing, spec)

    # Electrical is the source consumed by Solar, SLD and schedules.
    await _run_discipline("electrical", _calc_electrical, spec, result)
    await _run_discipline("solar", _calc_solar, spec, result)
    await _run_discipline("rcd_compliance", _calc_rcd, spec, result.electrical)

    # Civil and BOQ consume completed discipline outputs. They do not repeat
    # electrical or sanitary engineering calculations.
    await _run_discipline("civil", _calc_civil, spec, result)
    await _run_discipline("boq", _calc_boq, spec, result)

    result.duration_ms = int((time.monotonic() - start) * 1000)

    # Collect warnings from all disciplines
    for discipline_name in [
        "architecture",
        "electrical",
        "civil",
        "sanitary",
        "solar",
        "boq",
        "hvac",
        "earthing",
        "rcd_compliance",
    ]:
        data = getattr(result, discipline_name, {})
        if isinstance(data, dict):
            for w in data.get("warnings", []):
                result.warnings.append(f"[{discipline_name}] {w}")

    return result


# ── Architecture Discipline ────────────────────────────────────────────────


def _calc_architecture(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate all architecture quantities."""
    from app.services.calculators.architecture import (
        circulation_area,
        room_area,
    )

    rooms = spec.get("rooms", [])
    total_nua = 0.0
    room_results: list[dict[str, Any]] = []

    floor_lineage_flags = [
        isinstance(room, dict) and ("floor_number" in room or "floor_level" in room)
        for room in rooms
    ]
    if any(floor_lineage_flags) and not all(floor_lineage_flags):
        raise ValueError("Architecture rooms have mixed floor lineage.")
    has_floor_lineage = all(floor_lineage_flags) and bool(floor_lineage_flags)
    for index, room in enumerate(rooms, start=1):
        w = room.get("width", 0.0)
        length = room.get("length", 0.0)
        area = _room_area(room)
        if area is None:
            area = room_area(w, length)
        total_nua += area
        room_results.append(
            {
                "name": room.get("name", "unknown"),
                "width_m": w,
                "length_m": length,
                "area_m2": round(area, 2),
                "type": room.get("type", "unknown"),
                "room_id": str(room.get("id") or f"room-{index:03d}"),
                "floor_number": _room_floor(room),
                "source_status": str(room.get("source_status") or "calculated"),
            }
        )

    floors = spec.get("floors", 1)
    # Persisted rooms enumerate all floors. Legacy callers may still provide a
    # single-floor template without floor lineage and expect multiplication.
    inventory_scope = "all_floors" if has_floor_lineage else "per_floor_template"
    gfa = total_nua if has_floor_lineage else total_nua * floors
    circ = circulation_area(total_nua)

    from app.services.calculators.wall_datum_source import read_wall_datum_basis

    geometry = spec.get("architecture_geometry")
    wall_basis = read_wall_datum_basis(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_storey_surface_source import read_storey_roof_surface_basis

    roof_basis = read_storey_roof_surface_basis(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
        calculate_draft_transfer_demands,
        projected_roof_tributaries,
        read_roof_framing_basis,
    )

    framing_basis = read_roof_framing_basis(geometry) if isinstance(geometry, dict) else None
    gravity_demands = (calculate_draft_gravity_reactions(geometry, framing_basis)
                       if isinstance(geometry, dict) and framing_basis is not None else {})
    transfer_demands = (calculate_draft_transfer_demands(geometry, framing_basis, gravity_demands)
                        if isinstance(geometry, dict) and framing_basis is not None else {})
    from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence

    hydraulic_evidence = read_eave_hydraulic_evidence(geometry) if isinstance(geometry, dict) else None
    from app.services.calculators.roof_design_first import build_design_first_report
    from app.services.calculators.roof_parameter_register import KEY, build_roof_parameter_register

    draft_review = (build_design_first_report(geometry,framing_basis,gravity_demands)
                    if framing_basis is not None else None)
    residential_inputs=spec.get("residential_roof_design_inputs")
    roof_parameters = build_roof_parameter_register(residential_inputs, geometry, draft_review)

    return {
        "rooms": room_results,
        "total_nua_m2": round(total_nua, 2),
        "gfa_m2": round(gfa, 2),
        "circulation_m2": round(circ, 2),
        "usable_m2": round(total_nua - circ, 2),
        "floor_count": floors,
        "room_inventory_scope": inventory_scope,
        **({"wall_datum_basis": wall_basis} if wall_basis is not None else {}),
        **({"roof_storey_surface_basis": roof_basis} if roof_basis is not None else {}),
        **({
            "roof_framing_draft_basis": framing_basis,
            "roof_projected_tributaries": projected_roof_tributaries(geometry, framing_basis),
        } if isinstance(geometry, dict) and framing_basis is not None else {}),
        **({"roof_gravity_analysis": gravity_demands} if gravity_demands else {}),
        **({"roof_design_first_report":draft_review} if draft_review is not None else {}),
        **({"residential_roof_design_inputs":deepcopy(residential_inputs)} if residential_inputs is not None else {}),
        **({KEY: roof_parameters} if roof_parameters is not None else {}),
        **({"roof_transfer_demands": transfer_demands} if transfer_demands else {}),
        **({"roof_hydraulic_evidence": hydraulic_evidence} if hydraulic_evidence is not None else {}),
        "warnings": [row["statement"] for row in framing_basis["roofs"]] if framing_basis is not None else [],
    }


# ── Electrical Discipline ──────────────────────────────────────────────────


def _nested(data: dict[str, Any], *path: str, default: Any = None) -> Any:
    current: Any = data
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def _room_area(room: dict[str, Any]) -> float | None:
    area = room.get("area_m2")
    if area is not None:
        parsed_area = float(area)
        return parsed_area if math.isfinite(parsed_area) and parsed_area > 0 else None
    dimensions = room.get("dimensions")
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    width = room.get("width_m", room.get("width", dimensions.get("width_m")))
    length = room.get(
        "length_m",
        room.get("length", dimensions.get("length_m")),
    )
    if width is None or length is None:
        return None
    parsed_width = float(width)
    parsed_length = float(length)
    if (
        not math.isfinite(parsed_width)
        or not math.isfinite(parsed_length)
        or parsed_width <= 0
        or parsed_length <= 0
    ):
        return None
    return parsed_width * parsed_length


def _room_floor(room: dict[str, Any]) -> int:
    return max(int(room.get("floor_number") or room.get("floor_level") or 1), 1)


def _room_key(room: dict[str, Any]) -> str:
    room_type = (
        str(room.get("type") or room.get("room_type") or "general").strip().lower()
    )
    return {
        "living": "living_room",
        "dining": "dining_room",
        "utility": "utility_room",
    }.get(room_type, room_type)


def _profile_rules(spec: dict[str, Any], discipline: str) -> dict[str, Any]:
    """Return effective rules from the same source included in the basis hash."""
    from app.services.mep_design_basis import effective_mep_rules

    rules = effective_mep_rules(spec, discipline)
    if not isinstance(rules, dict):
        raise TypeError(f"{discipline} MEP rules must be a mapping")
    return rules


def _split_room_device_counts(
    room_counts: list[tuple[str, int]],
    *,
    circuit_limit: int,
) -> list[dict[str, int]]:
    """Allocate a room device inventory to circuits without losing lineage."""
    allocations: list[dict[str, int]] = []
    current: dict[str, int] = {}
    remaining_capacity = circuit_limit

    for room_id, raw_count in room_counts:
        remaining_count = max(int(raw_count), 0)
        while remaining_count > 0:
            assigned = min(remaining_count, remaining_capacity)
            current[room_id] = current.get(room_id, 0) + assigned
            remaining_count -= assigned
            remaining_capacity -= assigned
            if remaining_capacity == 0:
                allocations.append(current)
                current = {}
                remaining_capacity = circuit_limit

    if current:
        allocations.append(current)
    return allocations


def _derived_residential_loads(
    spec: dict[str, Any], elec: dict[str, Any]
) -> list[dict[str, Any]]:
    """Build the preliminary room load inventory before circuit sizing."""
    rooms = [room for room in spec.get("rooms", []) if isinstance(room, dict)]
    outlets = elec.get("outlets", {}) if isinstance(elec.get("outlets"), dict) else {}
    lighting = (
        elec.get("lighting", {}) if isinstance(elec.get("lighting"), dict) else {}
    )
    circuit_rules = (
        elec.get("circuit", {}) if isinstance(elec.get("circuit"), dict) else {}
    )
    load_calc = (
        elec.get("load_calc", {}) if isinstance(elec.get("load_calc"), dict) else {}
    )
    profile = _profile_rules(spec, "electrical")
    count_policy = profile.get("lighting_inventory_policy")
    if (
        not isinstance(count_policy, dict)
        or not isinstance(count_policy.get("profile_id"), str)
        or not count_policy["profile_id"].strip()
    ):
        raise ValueError("Lighting inventory requires a versioned count policy")
    room_count_policy = count_policy.get("room_counts")
    if not isinstance(room_count_policy, dict) or any(
        not isinstance(key, str)
        or not key.strip()
        or isinstance(count, bool)
        or not isinstance(count, int)
        or count < 1
        for key, count in room_count_policy.items()
    ):
        raise ValueError("Lighting room count policy must contain positive integer counts")
    _, pf = _branch_supply(spec, elec)
    unit_outlet_va = float(
        outlets.get("unit_load_va", profile.get("outlet_unit_load_va", 180.0)) or 180.0
    )
    lights_per_sqm = float(
        lighting.get("lights_per_room_per_sqm", profile.get("lights_per_sqm", 0.15))
        or 0.15
    )
    light_w = float(
        lighting.get("watt_per_point", profile.get("watt_per_point", 12.0)) or 12.0
    )
    max_lights = max(
        int(
            circuit_rules.get(
                "max_lights_per_circuit", profile.get("max_lights_per_circuit", 10)
            )
            or 10
        ),
        1,
    )
    max_outlets = max(
        int(
            circuit_rules.get(
                "max_outlets_per_circuit", profile.get("max_outlets_per_circuit", 8)
            )
            or 8
        ),
        1,
    )
    general_df = float(
        load_calc.get(
            "demand_factor_general", profile.get("demand_factor_general", 0.8)
        )
        or 0.8
    )
    lighting_df = float(
        load_calc.get(
            "demand_factor_lighting", profile.get("demand_factor_lighting", 1.0)
        )
        or 1.0
    )

    floor_lights: dict[int, list[tuple[str, int]]] = {}
    floor_outlets: dict[int, list[tuple[str, int]]] = {}
    light_count_basis: dict[str, dict[str, Any]] = {}
    for room in rooms:
        floor = _room_floor(room)
        room_id = str(
            room.get("id") or room.get("name") or f"room-{len(floor_lights) + 1}"
        )
        area = _room_area(room)
        key = _room_key(room)
        policy_key = key
        if "bed" in key or "master" in key:
            policy_key = "bedroom"
        elif "bath" in key or "toilet" in key:
            policy_key = "bathroom"
        if policy_key in room_count_policy or area is not None:
            fixed_count = room_count_policy.get(policy_key)
            if fixed_count is not None:
                light_count = fixed_count
            else:
                assert area is not None
                light_count = max(1, math.ceil(area * lights_per_sqm))
            floor_lights.setdefault(floor, []).append((room_id, light_count))
            light_count_basis[room_id] = {
                "room_type": key,
                "method": (
                    "room_type_policy"
                    if fixed_count is not None
                    else "room_area_density"
                ),
                "profile_id": count_policy["profile_id"],
                "total_room_count": light_count,
                "area_m2": area,
                "density_per_sqm": None if fixed_count is not None else lights_per_sqm,
            }

        if "bed" in key or "master" in key:
            outlet_count = int(outlets.get("per_bedroom", 4) or 4)
        elif "bath" in key or "toilet" in key:
            outlet_count = int(outlets.get("per_bathroom", 1) or 1)
        elif "kitchen" in key:
            outlet_count = int(outlets.get("per_kitchen", 8) or 8)
        elif "living" in key or "dining" in key:
            outlet_count = int(outlets.get("per_living_room", 6) or 6)
        else:
            outlet_count = int(outlets.get("per_hallway", 2) or 2)
        floor_outlets.setdefault(floor, []).append((room_id, outlet_count))

    loads: list[dict[str, Any]] = []
    for floor, room_counts in sorted(floor_lights.items()):
        allocations = _split_room_device_counts(
            room_counts,
            circuit_limit=max_lights,
        )
        for split, device_counts_by_room in enumerate(allocations):
            quantity = sum(device_counts_by_room.values())
            loads.append(
                {
                    "name": f"Lighting Floor {floor}-{split + 1}",
                    "type": "lighting",
                    "quantity": quantity,
                    "power_w": light_w,
                    "connected_load_va": light_w / pf,
                    "demand_factor": lighting_df,
                    "floor_number": floor,
                    "room_ids": list(device_counts_by_room),
                    "device_counts_by_room": device_counts_by_room,
                    "source_status": "derived_preliminary",
                    "lighting_assessment_status": "NEEDS_ENGINEER_INPUT",
                    "source_ref": {
                        "source_table": "bim.project_specs",
                        "source_field": "rooms[*].type|area_m2|width_m|length_m",
                        "calculation": "lighting_points_from_room_policy_or_area",
                        "count_policy_id": count_policy["profile_id"],
                        "count_basis_by_room": {
                            room_id: {**light_count_basis[room_id], "allocated_count": count}
                            for room_id, count in device_counts_by_room.items()
                        },
                        "photometry_status": "NEEDS_ENGINEER_INPUT",
                    },
                }
            )
    for floor, room_counts in sorted(floor_outlets.items()):
        allocations = _split_room_device_counts(
            room_counts,
            circuit_limit=max_outlets,
        )
        for split, device_counts_by_room in enumerate(allocations):
            quantity = sum(device_counts_by_room.values())
            loads.append(
                {
                    "name": f"Receptacles Floor {floor}-{split + 1}",
                    "type": "receptacle",
                    "quantity": quantity,
                    "power_w": unit_outlet_va * pf,
                    "connected_load_va": unit_outlet_va,
                    "demand_factor": general_df,
                    "floor_number": floor,
                    "room_ids": list(device_counts_by_room),
                    "device_counts_by_room": device_counts_by_room,
                    "requires_rcd": True,
                    "source_status": "profile_default",
                    "source_ref": {
                        "source_table": "bim.project_specs",
                        "source_field": "rooms[*].type",
                        "profile_field": "electrical.outlets",
                        "calculation": "receptacle_count_from_room_type",
                    },
                }
            )

    spatial_source = spec.get("electrical_spatial_source")
    if spatial_source is not None:
        from app.services.calculators.stair_lighting import stair_lighting_groups

        for group in stair_lighting_groups(spatial_source, profile["stair_lighting_policy"]):
            loads.append({
                "name": f"Stair Lighting {group.get('stair_label') or group['stair_shaft_id']}",
                "type": "lighting",
                "quantity": group["light_quantity"],
                "power_w": light_w,
                "connected_load_va": light_w / pf,
                "demand_factor": lighting_df,
                "floor_number": group["owner_floor_number"],
                "room_ids": [],
                "device_counts_by_room": {},
                "stair_lighting_group": group,
                "source_status": "derived_preliminary",
                "source_ref": {
                    "source_table": "bim.project_specs",
                    "source_field": "architecture_geometry.ancillary_geometry.stair_shafts",
                    "calculation": "lighting_points_from_floor_access_landings",
                    "stair_shaft_id": group["stair_shaft_id"],
                    "control_group_id": group["control_group_id"],
                    "stair_geometry_sha256": group["stair_geometry_sha256"],
                    "count_policy_id": group["placement_policy_id"],
                },
            })

    heater_kw = float(
        _nested(
            elec,
            "hot_water",
            "heater_power_kw",
            default=_nested(
                spec,
                "sanitary",
                "hot_water",
                "heater_power",
                default=profile.get("heater_power_kw", 3.5),
            ),
        )
        or 3.5
    )
    for room in rooms:
        if "bath" not in _room_key(room) and "toilet" not in _room_key(room):
            continue
        room_id = str(room.get("id") or room.get("name"))
        loads.append(
            {
                "name": f"Water Heater {room.get('name', room_id)}",
                "type": "water_heater",
                "power_w": heater_kw * 1000.0,
                "connected_load_va": heater_kw * 1000.0,
                "demand_factor": 1.0,
                "floor_number": _room_floor(room),
                "room_ids": [room_id],
                "requires_rcd": True,
                "source_status": "profile_default",
                "source_ref": {
                    "source_table": "bim.project_specs",
                    "source_field": "rooms[*].type",
                    "profile_field": "electrical.hot_water.heater_power_kw",
                },
            }
        )
    return loads


def _branch_supply(
    spec: dict[str, Any], section_data: dict[str, Any] | None = None
) -> tuple[float, float]:
    """Use one phase-to-neutral voltage and power factor for HVAC and branch loads."""
    electrical = section_data if section_data is not None else spec.get("electrical")
    if not isinstance(electrical, dict):
        electrical = {}
    rules = _profile_rules(spec, "electrical")

    def resolve(key: str, path: str, aliases: tuple[str, ...], units: set[str]) -> float:
        section, field = path.split(".")
        group = electrical.get(section)
        if group is not None and not isinstance(group, dict):
            raise ValueError(f"Electrical design basis has invalid {section}")
        candidates = [(group or {}).get(field), electrical.get(path)]
        candidates.extend(electrical.get(alias) for alias in aliases)
        declared: dict[int, set[float]] = {}
        for raw in candidates:
            priority = 2
            if isinstance(raw, dict):
                if "value" not in raw:
                    raise ValueError(f"Electrical design basis has invalid {key}")
                source = raw.get("source")
                if source in ("system_default", "assumption", "default", "profile"):
                    continue  # The frozen profile owns defaults, including voltage_ln.
                if source == "inferred":
                    priority = 1
                unit = raw.get("unit")
                if unit is not None and (not isinstance(unit, str) or unit not in units):
                    raise ValueError(f"Electrical design basis has invalid {key} unit")
                raw = raw["value"]
            if raw is None or raw == "":
                continue
            declared.setdefault(priority, set()).add(checked(key, raw))
        if not declared:
            return checked(key, rules[key])
        values = declared[max(declared)]
        if len(values) != 1:
            raise ValueError(f"Electrical design basis has conflicting {key} values")
        return next(iter(values))

    def checked(key: str, raw: Any) -> float:
        if isinstance(raw, bool):
            raise ValueError(f"Electrical design basis has invalid {key}")
        try:
            number = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Electrical design basis has invalid {key}") from exc
        if not math.isfinite(number) or number <= 0 or (key == "power_factor" and number > 1):
            raise ValueError(f"Electrical design basis has invalid {key}={number}")
        return number

    return (
        resolve("voltage_ln", "supply.voltage", ("voltage_ln", "voltage"), {"V", "โวลต์"}),
        resolve("power_factor", "load_calc.power_factor", ("pf",), {"", "1", "pu"}),
    )


def _calc_electrical(
    spec: dict[str, Any], pass1_result: HouseCalculationResult
) -> dict[str, Any]:
    """Calculate an inspectable residential circuit inventory for E1/E2."""
    from app.services.calculators.breaker_sizer import (
        select_breaker,
        select_main_breaker,
    )
    from app.services.calculators.constants import (
        AMPACITY_TABLE,
        SERVICE_BREAKER_PROFILE_ID,
    )
    from app.services.calculators.conduit_sizer import select_conduit
    from app.services.calculators.voltage_drop import resolve_voltage_drop_profile
    from app.services.calculators.wire_sizer import (
        resolve_route_wire_sizing,
        resolve_minimum_branch_conductor_size,
        select_protective_conductor_size,
        select_wire_size,
    )

    elec = (
        spec.get("electrical", {}) if isinstance(spec.get("electrical"), dict) else {}
    )
    profile = _profile_rules(spec, "electrical")
    frozen_profile = spec.get("standard_profile")
    frozen_rules = frozen_profile.get("rules") if isinstance(frozen_profile, dict) else None
    electrical_rules = frozen_rules.get("electrical") if isinstance(frozen_rules, dict) else None
    supply = elec.get("supply", {}) if isinstance(elec.get("supply"), dict) else {}
    voltage_ln, pf_default = _branch_supply(spec)

    phase_count_raw = supply.get("phases")
    if phase_count_raw is None or phase_count_raw == "":
        phase_count_raw = elec.get("phases")
    if isinstance(phase_count_raw, dict) and "value" in phase_count_raw:
        phase_count_source = str(phase_count_raw.get("source") or "")
        phase_count_raw = phase_count_raw.get("value")
    else:
        phase_count_source = "user" if phase_count_raw not in (None, "") else ""
    explicit_phase_selected = (
        phase_count_raw not in (None, "")
        and phase_count_source not in {"system_default", "default"}
    )
    if phase_count_raw is None or phase_count_raw == "":
        phase_count_raw = profile.get("default_phase_count", 1)
    if isinstance(phase_count_raw, dict):
        phase_count_raw = phase_count_raw.get("value", 1)
    phase_count = int(phase_count_raw)
    if phase_count not in {1, 3}:
        raise ValueError(
            f"Electrical design basis has invalid phase_count={phase_count}"
        )
    auto_upgrade_cfg = elec.get("auto_upgrade_three_phase")
    if isinstance(auto_upgrade_cfg, dict):
        auto_upgrade_three_phase = bool(auto_upgrade_cfg.get("value", False))
        auto_upgrade_threshold_a = float(auto_upgrade_cfg.get("threshold_a", 80.0) or 80.0)
    else:
        auto_upgrade_three_phase = bool(auto_upgrade_cfg)
        auto_upgrade_threshold_a = 80.0

    voltage_ll_raw = supply.get("line_voltage")
    if voltage_ll_raw is None or voltage_ll_raw == "":
        voltage_ll_raw = elec.get("voltage_ll")
    if voltage_ll_raw is None or voltage_ll_raw == "":
        voltage_ll_raw = profile.get("voltage_ll", 400.0)
    voltage_ll = float(voltage_ll_raw)
    if not math.isfinite(voltage_ll) or voltage_ll <= 0:
        raise ValueError(f"Electrical design basis has invalid voltage_ll={voltage_ll}")
    voltage_drop_profile = resolve_voltage_drop_profile(profile)
    conductor_temperature_c = float(voltage_drop_profile["conductor_temperature_c"])
    reactance_ohm_per_km = float(voltage_drop_profile["reactance_ohm_per_km"])
    voltage_drop_formula_profile = str(
        voltage_drop_profile["voltage_drop_formula_profile"]
    )

    explicit = []
    for source_index, item in enumerate(elec.get("loads", [])):
        if not isinstance(item, dict):
            continue
        from app.services.calculators.electrical_ownership import resolve_explicit_load_owner

        normalized = resolve_explicit_load_owner(
            item, spec.get("rooms", []), profile["explicit_load_ownership_policy"],
        )
        normalized["source_ref"] = {
            "source_table": "bim.project_specs",
            "source_field": f"electrical.loads[{source_index}]",
            **dict(normalized.get("source_ref") or {}),
        }
        if normalized.get("room_id") and not normalized.get("room_ids"):
            normalized["room_ids"] = [str(normalized["room_id"])]
        normalized.setdefault("source_status", "user_provided")
        explicit.append(normalized)
    explicit_types = {
        str(item.get("type") or "general").strip().lower() for item in explicit
    }
    suppressed_derived_types: set[str] = set()
    derived_base = _derived_residential_loads(spec, elec)
    loads = explicit + [
        item
        for item in derived_base
        if item.get("stair_lighting_group")
        or str(item.get("type") or "general").strip().lower() not in explicit_types
    ]
    suppressed_derived_types.update(
        str(item.get("type") or "general").strip().lower()
        for item in derived_base
        if not item.get("stair_lighting_group")
        and str(item.get("type") or "general").strip().lower() in explicit_types
    )
    derived_ac_rooms = pass1_result.hvac.get("ac_rooms", [])
    if derived_ac_rooms and "air_conditioner" in explicit_types:
        suppressed_derived_types.add("air_conditioner")
    for ac in [] if "air_conditioner" in explicit_types else derived_ac_rooms:
        circuit_load = ac.get("circuit_load", {})
        power = float(circuit_load.get("power_w", 0.0) or 0.0)
        if power > 0:
            loads.append(
                {
                    "name": f"AC {ac.get('room_name', 'Room')}",
                    "type": "air_conditioner",
                    "power_w": power,
                    "connected_load_va": power / pf_default,
                    "demand_factor": 1.0,
                    "floor_number": int(ac.get("floor_number", 1) or 1),
                    "room_ids": [str(ac["room_id"])] if ac.get("room_id") else [],
                    "source_status": "calculated",
                    "source_ref": {
                        "source_table": "bim.calc_results",
                        "source_field": "hvac.ac_rooms[*].circuit_load",
                        "conditioning_basis": ac.get("conditioning_basis", "needs_data"),
                        "conditioning_policy": deepcopy(pass1_result.hvac.get("conditioning_policy", {})),
                    },
                }
            )
    pump_w = float(pass1_result.sanitary.get("pump_power_w", 0.0) or 0.0)
    explicit_pump = bool({"pump", "water_pump"} & explicit_types)
    if pump_w > 0 and explicit_pump:
        suppressed_derived_types.add("pump")
    if pump_w > 0 and not explicit_pump:
        loads.append(
            {
                "name": "Water Pump",
                "type": "pump",
                "power_w": pump_w,
                "connected_load_va": pump_w / pf_default,
                "demand_factor": 1.0,
                "requires_rcd": True,
                "source_status": "calculated",
                "source_ref": {
                    "source_table": "bim.calc_results",
                    "source_field": "sanitary.pump_power_w",
                },
            }
        )
    ev = spec.get("ev", {}) if isinstance(spec.get("ev"), dict) else {}
    explicit_ev = bool({"ev_charger", "electric_vehicle_charger"} & explicit_types)
    if spec.get("has_ev", False) and explicit_ev:
        suppressed_derived_types.add("ev_charger")
    if spec.get("has_ev", False) and not explicit_ev:
        parking = [room for room in spec.get("rooms", [])
                   if str(room.get("type", room.get("room_type", ""))).lower() == "parking"]
        ev_owner: dict[str, object] = {}
        ownership: dict[str, object] = {
            "ownership_rule": "SCAFFOLD-DERIVED-EV-PARKING/1",
            "ownership_status": "needs_data",
            "ownership_issue": "missing_or_ambiguous_source_parking_room",
            "requires_engineer_signoff": True,
        }
        if (len(parking) == 1 and parking[0].get("id")
                and type(parking[0].get("floor_number")) is int and parking[0]["floor_number"] >= 1):
            ev_room = parking[0]
            ev_owner = {"room_ids": [str(ev_room["id"])], "floor_number": ev_room["floor_number"]}
            ownership = {
                "ownership_rule": "SCAFFOLD-DERIVED-EV-PARKING/1",
                "ownership_method": "unique_source_parking_room",
                "ownership_status": "derived_preliminary",
                "ownership_room_id": str(ev_room["id"]),
                "ownership_room_name": ev_room.get("name"),
                "requires_engineer_signoff": True,
            }
        ev_w = (
            float(
                ev.get("charger_power_kw", profile.get("ev_charger_power_kw", 7.0))
                or 7.0
            )
            * 1000.0
        )
        loads.append(
            {
                "name": "EV Charger",
                "type": "ev_charger",
                "power_w": ev_w,
                "connected_load_va": ev_w / pf_default,
                "demand_factor": 1.0,
                "poles": 3 if phase_count == 3 else 1,
                "phase": "3PH" if phase_count == 3 else "L1",
                "requires_rcd": True,
                **ev_owner,
                "source_status": "user_provided",
                "source_ref": {
                    "source_table": "bim.project_specs",
                    "source_field": "has_ev|ev.charger_power_kw",
                    **ownership,
                },
            }
        )

    from app.services.calculators.rcd_checker import check_rcd_requirement, is_integral_rcbo

    protected_rooms = {
        str(room.get("id") or room.get("name"))
        for room in spec.get("rooms", [])
        if (room.get("id") or room.get("name")) and check_rcd_requirement(_room_key(room))["required"]
    }
    protect_all = elec.get("protect_all_branch_circuits") is True
    circuits: list[dict[str, Any]] = []
    for index, load in enumerate(loads, start=1):
        load_name = str(load.get("name") or f"Circuit {index}")
        room_ids = list(load.get("room_ids", []))
        requires_rcd = bool(
            protect_all or load.get("requires_rcd", False) or protected_rooms.intersection(map(str, room_ids))
        )
        quantity_raw = load.get("quantity", 1)
        if isinstance(quantity_raw, bool):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid quantity={quantity_raw!r}"
            )
        quantity_float = float(quantity_raw)
        if (
            not math.isfinite(quantity_float)
            or quantity_float < 1
            or not quantity_float.is_integer()
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid quantity={quantity_raw!r}"
            )
        quantity = int(quantity_float)
        unit_power_w = float(load.get("power_w", 0.0) or 0.0)
        if not math.isfinite(unit_power_w) or unit_power_w < 0:
            raise ValueError(
                f"Electrical load {load_name!r} has negative power_w={unit_power_w}"
            )
        load_pf_raw = load.get("power_factor")
        has_explicit_pf = load_pf_raw is not None and load_pf_raw != ""
        connected_va_raw = load.get("connected_load_va")
        has_explicit_va = connected_va_raw is not None and connected_va_raw != ""
        if connected_va_raw is not None and connected_va_raw != "":
            unit_connected_va = float(connected_va_raw)
        elif unit_power_w == 0:
            unit_connected_va = 0.0
        else:
            unit_connected_va = unit_power_w / pf_default
        inferred_pf = (
            unit_power_w / unit_connected_va
            if not has_explicit_pf
            and has_explicit_va
            and unit_power_w > 0
            and unit_connected_va > 0
            else None
        )
        if load_pf_raw is not None and load_pf_raw != "":
            load_pf = float(load_pf_raw)
        elif inferred_pf is not None:
            load_pf = inferred_pf
        else:
            load_pf = pf_default
        if not math.isfinite(load_pf) or not 0 < load_pf <= 1:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid power_factor={load_pf}"
            )
        if not has_explicit_va and unit_power_w > 0:
            unit_connected_va = unit_power_w / load_pf
        if not math.isfinite(unit_connected_va) or unit_connected_va < 0:
            raise ValueError(
                f"Electrical load {load_name!r} has negative connected_load_va="
                f"{unit_connected_va}"
            )
        expected_unit_power_w = unit_connected_va * load_pf
        if (
            unit_power_w > 0
            and unit_connected_va > 0
            and not math.isclose(
                unit_power_w,
                expected_unit_power_w,
                rel_tol=0.01,
                abs_tol=1.0,
            )
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has inconsistent power_w, "
                "connected_load_va, and power_factor: "
                f"{unit_power_w:g} W != {unit_connected_va:g} VA x {load_pf:g}"
            )
        if unit_power_w == 0 and unit_connected_va > 0:
            unit_power_w = expected_unit_power_w
        if unit_power_w > 0 and unit_connected_va == 0:
            raise ValueError(
                f"Electrical load {load_name!r} has zero connected_load_va for positive power_w"
            )
        power_w = unit_power_w * quantity
        connected_va = unit_connected_va * quantity
        demand_factor_raw = load.get("demand_factor")
        demand_factor = (
            1.0
            if demand_factor_raw is None or demand_factor_raw == ""
            else float(demand_factor_raw)
        )
        if not math.isfinite(demand_factor) or not 0 <= demand_factor <= 1:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid demand_factor={demand_factor}"
            )
        demand_va = connected_va * demand_factor
        demand_w = power_w * demand_factor
        poles_raw = load.get("poles")
        poles = 1 if poles_raw is None or poles_raw == "" else int(poles_raw)
        if poles < 1:
            raise ValueError(f"Electrical load {load_name!r} has invalid poles={poles}")
        raw_phase = str(load.get("phase") or "").strip().upper()
        canonical_phase = {"L1": "A", "L2": "B", "L3": "C"}.get(raw_phase, raw_phase)
        is_three_phase = phase_count == 3 and (
            poles >= 3 or canonical_phase in {"3PH", "3P", "ABC", "A/B/C"}
        )
        current_a = (
            connected_va / (math.sqrt(3.0) * voltage_ll)
            if is_three_phase
            else connected_va / voltage_ln
        )
        load_type = str(load.get("type") or "general").strip().lower()
        minimum_wire_size = resolve_minimum_branch_conductor_size(load_type, profile)
        continuous = load_type == "lighting"
        breaker_a, utilization = select_breaker(current_a, continuous=continuous)
        interrupting_capacity_raw = (
            load.get("ic_ka")
            or load.get("interrupting_capacity_ka")
            or profile.get("branch_interrupting_capacity_ka")
        )
        if interrupting_capacity_raw in (None, ""):
            raise ValueError(
                f"Electrical load {load_name!r} has no branch interrupting-capacity basis"
            )
        interrupting_capacity_ka = float(interrupting_capacity_raw)
        if not math.isfinite(interrupting_capacity_ka) or interrupting_capacity_ka <= 0:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid "
                f"interrupting_capacity_ka={interrupting_capacity_ka}"
            )
        derating_raw = load.get("ampacity_derating_factor")
        derating_source_status = "user_provided"
        derating_basis = str(
            load.get("ampacity_derating_basis") or "project electrical load input"
        )
        if derating_raw is None or derating_raw == "":
            derating_raw = profile.get("ampacity_derating_factor")
            derating_source_status = (
                "profile_default"
                if derating_raw is not None and derating_raw != ""
                else "needs_data"
            )
            derating_basis = str(
                profile.get("ampacity_derating_basis")
                or "missing installation derating basis"
            )
        if (
            derating_source_status == "needs_data"
            or derating_raw is None
            or derating_raw == ""
        ):
            ampacity_derating_factor = 1.0
        else:
            ampacity_derating_factor = float(derating_raw)
        if (
            not math.isfinite(ampacity_derating_factor)
            or not 0 < ampacity_derating_factor <= 1
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid "
                f"ampacity_derating_factor={ampacity_derating_factor}"
            )
        requested_wire_raw = load.get("wire_mm2")
        has_explicit_wire = requested_wire_raw is not None and requested_wire_raw != ""
        raw_wire_source_status = load.get("wire_source_status")
        wire_source_status = (
            str(raw_wire_source_status)
            if has_explicit_wire and raw_wire_source_status
            else "needs_data"
            if has_explicit_wire
            else "derived_preliminary"
        )
        if wire_source_status not in {
            "user_provided",
            "needs_data",
            "derived_preliminary",
            "calculated",
            "profile_default",
        }:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid wire_source_status="
                f"{wire_source_status!r}"
            )
        if has_explicit_wire:
            wire_size = float(str(requested_wire_raw))
            if wire_size not in AMPACITY_TABLE:
                raise ValueError(
                    f"Electrical load {load_name!r} has unsupported wire_mm2={wire_size:g}"
                )
            if wire_size < minimum_wire_size:
                raise ValueError(
                    f"Electrical load {load_name!r} specifies wire_mm2={wire_size:g}, "
                    f"below the {load_type!r} profile minimum "
                    f"{minimum_wire_size:g} mm2"
                )
            ampacity = AMPACITY_TABLE[wire_size]
        else:
            wire_size, ampacity = select_wire_size(
                current_a,
                continuous=continuous,
                ampacity_derating_factor=ampacity_derating_factor,
            )
            if wire_size < minimum_wire_size:
                wire_size = minimum_wire_size
                ampacity = AMPACITY_TABLE[wire_size]
        floor_number = max(int(load.get("floor_number", 1) or 1), 1)
        spatial_placements = []
        placement_policy = profile["site_equipment_placement_policy"]
        if (load_type in placement_policy["load_types"] and not load.get("room_ids")
                and spec.get("electrical_spatial_source") is not None):
            from app.services.calculators.site_equipment import site_equipment_locations

            spatial_placements = site_equipment_locations(
                spec["electrical_spatial_source"], placement_policy, quantity=quantity,
            )
            floor_number = spatial_placements[0]["floor_number"]
        route_length_raw = load.get("route_length_m")
        route_length: float | None = None
        if route_length_raw is not None and route_length_raw != "":
            route_length = float(route_length_raw)
            if not math.isfinite(route_length) or route_length < 0:
                raise ValueError(
                    f"Electrical load {load_name!r} has negative route_length_m={route_length}"
                )
        vd_pct: float | None = None
        vd_within_limit: bool | None = None
        vd_limit_pct: float | None = None
        effective_ampacity = ampacity * ampacity_derating_factor
        ampacity_within_limit = effective_ampacity >= (
            current_a * 1.25 if continuous else current_a
        )
        wire_sizing_basis = (
            "user_provided_wire_unverified"
            if wire_source_status == "user_provided"
            else "unverified_wire_provenance_preserved"
            if has_explicit_wire
            else "ampacity"
        )
        if route_length is not None:
            wire_result = resolve_route_wire_sizing(
                current_a,
                length_m=route_length,
                requested_wire_size_mm2=(
                    wire_size
                    if has_explicit_wire
                    and wire_source_status in {"user_provided", "needs_data"}
                    else minimum_wire_size
                ),
                wire_source_status=wire_source_status,
                phases=3 if is_three_phase else 1,
                system_voltage=voltage_ll if is_three_phase else voltage_ln,
                continuous=continuous,
                power_factor=load_pf,
                reactance_ohm_per_km=reactance_ohm_per_km,
                conductor_temperature_c=conductor_temperature_c,
                ampacity_derating_factor=ampacity_derating_factor,
            )
            wire_size = wire_result.wire_size_mm2
            ampacity = wire_result.ampacity_a
            effective_ampacity = wire_result.effective_ampacity_a
            ampacity_within_limit = wire_result.ampacity_within_limit
            vd_pct = wire_result.voltage_drop_pct
            vd_within_limit = wire_result.voltage_drop_within_limit
            vd_limit_pct = wire_result.voltage_drop_limit_pct
            wire_sizing_basis = wire_result.sizing_basis
        ground_wire = select_protective_conductor_size(wire_size)
        count_key = "branch_conductor_count_3ph" if is_three_phase else "branch_conductor_count_1ph"
        raw_count = load.get("conductor_count")
        count_source = "load"
        if raw_count is None:
            raw_count = profile[count_key]
            count_source = (
                "standard_profile" if isinstance(electrical_rules, dict) and count_key in electrical_rules
                else "system_default"
            )
        try:
            numeric_count = float(raw_count)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Electrical load {load_name!r} has invalid conductor_count") from exc
        if isinstance(raw_count, bool) or not numeric_count.is_integer():
            raise ValueError(f"Electrical load {load_name!r} has invalid conductor_count")
        conductor_count = int(numeric_count)
        minimum_conductor_count = 5 if is_three_phase else 3
        if conductor_count < minimum_conductor_count:
            raise ValueError(
                f"Electrical load {load_name!r} has conductor_count="
                f"{conductor_count}; minimum is {minimum_conductor_count}"
            )
        current_carrying_count = conductor_count - 1
        conduit_size, conduit_fill_pct, conduit_within_limit = select_conduit(
            [*[wire_size] * current_carrying_count, ground_wire]
        )
        source_status = str(
            load.get("source_status")
            or ("user_provided" if explicit else "derived_preliminary")
        )
        route_source_status = (
            str(load.get("route_source_status") or "needs_data")
            if route_length is not None
            else "needs_data"
        )
        voltage_drop_source_status = (
            "calculated" if route_length is not None else "needs_data"
        )
        wire_ampacity_status = (
            "FAIL"
            if not ampacity_within_limit
            else "NEEDS_DATA"
            if derating_source_status == "needs_data"
            else "PASS"
        )
        load_source_ref = load.get("source_ref")
        load_source_ref = (
            dict(load_source_ref)
            if isinstance(load_source_ref, dict)
            else {
                "source_table": "bim.project_specs",
                "source_field": "electrical.loads",
            }
        )
        protection = str(profile["wet_area_protection"] if requires_rcd else profile["general_protection"]).strip()
        breaker_type = "MCCB" if breaker_a > 63 else "MCB"
        if requires_rcd and is_integral_rcbo(protection):
            breaker_type = "RCBO"
        circuits.append(
            {
                "load_id": str(
                    load.get("id")
                    or load.get("load_id")
                    or load.get("circuit_id")
                    or f"LOAD-{index:02d}"
                ),
                "circuit_id": str(load.get("circuit_id") or f"C-{index:02d}"),
                "circuit_no": index,
                "name": load_name,
                "description": str(load.get("description") or load_name),
                "type": load_type,
                "load_type": load_type,
                "quantity": quantity,
                "unit_power_w": round(unit_power_w, 2),
                "unit_connected_load_va": round(unit_connected_va, 2),
                "power_w": round(power_w, 2),
                "power_factor": round(load_pf, 4),
                "connected_load_va": round(connected_va, 2),
                "load_va": round(connected_va, 2),
                "demand_factor": round(demand_factor, 4),
                "demand_load_va": round(demand_va, 2),
                "demand_power_w": round(demand_w, 2),
                "current_a": round(current_a, 2),
                "phase": "3PH" if is_three_phase else canonical_phase,
                "poles": 3 if is_three_phase else 1,
                "wire_mm2": wire_size,
                "minimum_wire_size_mm2": minimum_wire_size,
                "minimum_wire_profile": "minimum_branch_wire_mm2_by_load_type",
                "wire_source_status": wire_source_status,
                "wire_ampacity_status": wire_ampacity_status,
                "ampacity_derating_factor": round(ampacity_derating_factor, 4),
                "ampacity_derating_source_status": derating_source_status,
                "ampacity_derating_basis": derating_basis,
                "effective_ampacity_a": round(effective_ampacity, 3),
                "ground_wire_mm2": ground_wire,
                "conductor_count": conductor_count,
                "conductor_count_source": count_source,
                "ampacity_a": ampacity,
                "mcb_a": breaker_a,
                "breaker_a": breaker_a,
                "ic_ka": round(interrupting_capacity_ka, 2),
                "utilization_pct": round(utilization, 1),
                "conduit_size_mm": conduit_size,
                "conduit": str(profile["conduit_material"]),
                "conduit_fill_pct": round(conduit_fill_pct, 2),
                "conduit_within_limit": conduit_within_limit,
                "route_length_m": round(route_length, 2)
                if route_length is not None
                else None,
                "voltage_drop_pct": round(vd_pct, 3) if vd_pct is not None else None,
                "voltage_drop_limit_pct": vd_limit_pct,
                "voltage_drop_status": (
                    "PASS"
                    if vd_within_limit is True
                    else "FAIL"
                    if vd_within_limit is False
                    else "NEEDS_DATA"
                ),
                "requires_rcd": requires_rcd,
                "rcd_type": protection,
                "breaker_type": breaker_type,
                "floor_number": floor_number,
                "room_ids": room_ids,
                "source_room_ids": list(room_ids),
                "device_counts_by_room": dict(load.get("device_counts_by_room", {})),
                **({"stair_lighting_group": deepcopy(load["stair_lighting_group"])}
                   if load.get("stair_lighting_group") else {}),
                **({"spatial_placements": spatial_placements} if spatial_placements else {}),
                "lighting_assessment_status": (
                    "NEEDS_ENGINEER_INPUT"
                    if load_type == "lighting"
                    else "NOT_APPLICABLE"
                ),
                "source_status": source_status,
                "route_source_status": route_source_status,
                "voltage_drop_source_status": voltage_drop_source_status,
                "engineer_review_required": (
                    wire_ampacity_status != "PASS"
                    or voltage_drop_source_status != "calculated"
                    or load_type == "lighting"
                ),
                "voltage_drop_formula_profile": voltage_drop_formula_profile,
                "conductor_temperature_c": conductor_temperature_c,
                "reactance_ohm_per_km": reactance_ohm_per_km,
                "source_ref": {
                    **load_source_ref,
                    **(
                        {"photometry_status": "NEEDS_ENGINEER_INPUT"}
                        if load_type == "lighting"
                        else {}
                    ),
                    "wire_source_status": wire_source_status,
                    "wire_sizing_basis": wire_sizing_basis,
                    "minimum_wire_size_mm2": minimum_wire_size,
                    "minimum_wire_profile": ("minimum_branch_wire_mm2_by_load_type"),
                    "interrupting_capacity_ka": round(
                        interrupting_capacity_ka,
                        2,
                    ),
                    "interrupting_capacity_profile": (
                        "branch_interrupting_capacity_ka"
                    ),
                    "ampacity_derating_factor": round(
                        ampacity_derating_factor,
                        4,
                    ),
                    "ampacity_derating_source_status": derating_source_status,
                    "ampacity_derating_basis": derating_basis,
                    "route_source_status": route_source_status,
                    "voltage_drop_source_status": voltage_drop_source_status,
                    "voltage_drop_formula_profile": voltage_drop_formula_profile,
                    "power_factor": round(load_pf, 4),
                    "quantity": quantity,
                    "unit_power_w": round(unit_power_w, 2),
                    "unit_connected_load_va": round(unit_connected_va, 2),
                    "conductor_temperature_c": conductor_temperature_c,
                    "reactance_ohm_per_km": reactance_ohm_per_km,
                },
            }
        )

    phase_upgrade_basis: str | None = None
    if (
        phase_count == 1
        and not explicit_phase_selected
        and auto_upgrade_three_phase
        and voltage_ln > 0
    ):
        projected_1p_demand_a = sum(float(row["demand_load_va"]) for row in circuits) / voltage_ln
        if projected_1p_demand_a > auto_upgrade_threshold_a:
            phase_count = 3
            phase_upgrade_basis = (
                f"auto_upgraded_1p_to_3p_demand_{projected_1p_demand_a:.1f}a_"
                f"exceeded_{auto_upgrade_threshold_a:g}a"
            )
            for circuit in circuits:
                if circuit.get("phase") == "L1":
                    circuit["phase"] = ""

    phase_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    if phase_count == 3:
        for circuit in sorted(
            circuits, key=lambda item: float(item["connected_load_va"]), reverse=True
        ):
            if circuit["phase"] == "3PH":
                share = float(circuit["connected_load_va"]) / 3.0
                for phase in phase_totals:
                    phase_totals[phase] += share
            elif circuit["phase"] in phase_totals:
                phase_totals[str(circuit["phase"])] += float(
                    circuit["connected_load_va"]
                )
            else:
                target = min(phase_totals, key=lambda phase: phase_totals[phase])
                circuit["phase"] = target
                phase_totals[target] += float(circuit["connected_load_va"])
    else:
        for circuit in circuits:
            circuit["phase"] = "L1"
            phase_totals["A"] += float(circuit["connected_load_va"])

    phase_demand_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    for circuit in circuits:
        demand_va = float(circuit["demand_load_va"])
        if phase_count == 3 and circuit["phase"] == "3PH":
            share = demand_va / 3.0
            for phase in phase_demand_totals:
                phase_demand_totals[phase] += share
        elif phase_count == 3 and circuit["phase"] in phase_demand_totals:
            phase_demand_totals[str(circuit["phase"])] += demand_va
        else:
            phase_demand_totals["A"] += demand_va

    total_connected_va = sum(float(row["connected_load_va"]) for row in circuits)
    total_demand_va = sum(float(row["demand_load_va"]) for row in circuits)
    phase_demand_currents = {
        phase: value / voltage_ln if voltage_ln > 0 else 0.0
        for phase, value in phase_demand_totals.items()
    }
    if phase_count == 3:
        # Mixed residential branch circuits are not inherently balanced.
        # Size the feeder from the highest line-neutral phase demand.
        main_current = max(phase_demand_currents.values(), default=0.0)
        main_current_basis = "max_phase_demand_va_over_voltage_ln"
    else:
        main_current = phase_demand_currents["A"]
        main_current_basis = "single_phase_demand_va_over_voltage_ln"
    main_breaker, main_util = select_main_breaker(main_current)
    spare_pct = (
        (main_breaker - main_current) / main_breaker * 100.0 if main_breaker else 0.0
    )
    phase_values = (
        list(phase_totals.values()) if phase_count == 3 else [phase_totals["A"]]
    )
    phase_average = sum(phase_values) / len(phase_values) if phase_values else 0.0
    imbalance = (
        ((max(phase_values) - min(phase_values)) / phase_average * 100.0)
        if phase_average
        else 0.0
    )
    demand_phase_values = (
        list(phase_demand_totals.values())
        if phase_count == 3
        else [phase_demand_totals["A"]]
    )
    demand_phase_average = (
        sum(demand_phase_values) / len(demand_phase_values)
        if demand_phase_values
        else 0.0
    )
    demand_imbalance = (
        (max(demand_phase_values) - min(demand_phase_values))
        / demand_phase_average
        * 100.0
        if demand_phase_average
        else 0.0
    )
    warnings: list[str] = []
    unresolved_lighting_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["lighting_assessment_status"] == "NEEDS_ENGINEER_INPUT"
    ]
    if unresolved_lighting_ids:
        warnings.append(
            "LUMINAIRE_PHOTOMETRY_NEEDS_ENGINEER_INPUT: catalog lumen, optics, "
            "mounting and room illumination evidence required for circuits: "
            + ", ".join(unresolved_lighting_ids)
        )
    if main_util > 100.0:
        warnings.append(
            "Calculated demand exceeds standard MCB table; engineer sizing required."
        )
    imbalance_limit = float(profile.get("phase_imbalance_limit_pct", 15.0) or 15.0)
    if phase_count == 3 and imbalance > imbalance_limit:
        warnings.append(
            f"Phase imbalance {imbalance:.1f}% exceeds {imbalance_limit:g}% StandardProfile limit."
        )
    derating_missing_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["ampacity_derating_source_status"] == "needs_data"
    ]
    derating_failure_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["wire_ampacity_status"] == "FAIL"
    ]
    if derating_missing_ids:
        warnings.append(
            "Cable ambient/grouping/installation derating factor requires "
            "engineer input for circuits: " + ", ".join(derating_missing_ids)
        )
    if derating_failure_ids:
        warnings.append(
            "Effective conductor ampacity is insufficient for circuits: "
            + ", ".join(derating_failure_ids)
        )
    installation_derating_status = (
        "FAIL"
        if derating_failure_ids
        else "NEEDS_DATA"
        if derating_missing_ids
        else "PASS"
    )

    meter_sizing_a = max(float(main_breaker), float(main_current))
    if phase_count == 3:
        if meter_sizing_a <= 45.0:
            meter_rating = "15(45)A 3P"
        elif meter_sizing_a <= 100.0:
            meter_rating = "30(100)A 3P"
        else:
            meter_rating = "CT-rated 3P"
    elif meter_sizing_a <= 45.0:
        meter_rating = "15(45)A"
    elif meter_sizing_a <= 100.0:
        meter_rating = "30(100)A"
    else:
        meter_rating = "Utility review"

    meter_needs_review = phase_count == 1 and meter_sizing_a > 100.0
    if meter_needs_review:
        warnings.append("Single-phase service exceeds the direct meter range. Confirm utility service and metering.")

    return {
        "service_type": "3ph-400/230v" if phase_count == 3 else "1ph-230v",
        "phase_count": phase_count,
        "phases": phase_count,
        **({"phase_upgrade_basis": phase_upgrade_basis} if phase_upgrade_basis else {}),
        "voltage_ln": voltage_ln,
        "voltage_ll": voltage_ll,
        "panel_id": str(_nested(elec, "main_panel", "panel_id", default="LP-1")),
        "meter": {
            "rating": meter_rating,
            "phase_count": phase_count,
            "sizing_current_a": round(meter_sizing_a, 2),
            "basis": "MEA/PEA residential demand sizing",
        },
        "circuits": sorted(circuits, key=lambda item: int(item["circuit_no"])),
        "total_connected_w": round(sum(float(row["power_w"]) for row in circuits), 2),
        "total_connected_va": round(total_connected_va, 2),
        "total_demand_w": round(
            sum(float(row["demand_power_w"]) for row in circuits), 2
        ),
        "total_demand_va": round(total_demand_va, 2),
        "demand_factor": round(total_demand_va / total_connected_va, 4)
        if total_connected_va
        else 0.0,
        "main_breaker_a": main_breaker,
        "main_breaker_profile_id": SERVICE_BREAKER_PROFILE_ID,
        "main_current_a": round(main_current, 2),
        "spare_capacity_pct": round(spare_pct, 1),
        "phase_totals_va": {
            key: round(value, 2) for key, value in phase_totals.items()
        },
        "phase_demand_totals_va": (
            {key: round(value, 2) for key, value in phase_demand_totals.items()}
            if phase_count == 3
            else {"L1": round(phase_demand_totals["A"], 2)}
        ),
        "phase_demand_currents_a": (
            {key: round(value, 2) for key, value in phase_demand_currents.items()}
            if phase_count == 3
            else {"L1": round(phase_demand_currents["A"], 2)}
        ),
        "main_current_basis": main_current_basis,
        "phase_imbalance_pct": round(imbalance, 2),
        "phase_demand_imbalance_pct": round(demand_imbalance, 2),
        "load_inventory_policy": "explicit_type_overrides_cross_discipline_derived",
        "suppressed_derived_types": sorted(suppressed_derived_types),
        "installation_derating_status": installation_derating_status,
        "engineer_review_required": (
            installation_derating_status != "PASS"
            or meter_needs_review
            or bool(unresolved_lighting_ids)
            or any(circuit["voltage_drop_status"] != "PASS" for circuit in circuits)
        ),
        "source_status": "derived_preliminary" if not explicit else "calculated",
        "warnings": warnings,
    }


# ── Civil Discipline ───────────────────────────────────────────────────────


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


# ── Sanitary Discipline ────────────────────────────────────────────────────


def _calc_sanitary(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate sanitary/plumbing results."""
    from app.services.mep_design_basis import sanitary_slope_for_diameter
    from src.shared.residential_defaults import checked_pump_head_m
    from app.services.sanitary_supply_source import resolve_supply_input_roles

    from app.services.calculators.sanitary import (
        daily_water_demand,
        dfu_total,
        resolve_sanitary_profiles,
        septic_tank_size,
        water_tank_size,
        wsfu_total,
    )
    from app.services.calculators.sanitary import pump_power as _pump_power

    occupants = spec.get("occupants", 4)
    rooms = [room for room in spec.get("rooms", []) if isinstance(room, dict)]
    sanitary = (
        spec.get("sanitary", {}) if isinstance(spec.get("sanitary"), dict) else {}
    )
    profile = _profile_rules(spec, "sanitary")

    # Water demand
    demand_per_person = float(
        _nested(
            sanitary,
            "water_supply",
            "demand_per_person",
            default=profile.get("demand_per_person_l_day", 200.0),
        )
        or 200.0
    )
    q_day = daily_water_demand(occupants, demand_l_per_person_day=demand_per_person)

    # Tank sizing
    reserve_days = float(
        _nested(
            sanitary, "septic", "reserve_days", default=profile.get("reserve_days", 1.0)
        )
        or 1.0
    )
    tank = water_tank_size(q_day, reserve_days=reserve_days)

    # WSFU — count fixtures from rooms
    fixture_units: list[dict[str, Any]] = []
    fixtures: list[dict[str, Any]] = []
    sanitary_profiles = resolve_sanitary_profiles(profile)
    wsfu_table = sanitary_profiles["wsfu_fixture_units"]
    dfu_table = sanitary_profiles["dfu_fixture_units"]
    demand_curve = sanitary_profiles["wsfu_demand_curve_gpm"]
    wsfu_profile_id = str(sanitary_profiles["wsfu_fixture_profile_id"])
    dfu_profile_id = str(sanitary_profiles["dfu_fixture_profile_id"])
    demand_profile_id = str(sanitary_profiles["wsfu_demand_profile_id"])

    waste_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_waste",
            default=profile.get("waste_diameter_mm", 50),
        )
        or 50
    )
    vent_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_vent",
            default=profile.get("vent_diameter_mm", 50),
        )
        or 50
    )
    soil_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_soil",
            default=profile.get("soil_diameter_mm", 100),
        )
        or 100
    )
    supply_roles = resolve_supply_input_roles(sanitary, profile)
    supply_size = int(supply_roles["branch"]["nominal_mm"])
    riser_supply_size = int(supply_roles["riser"]["nominal_mm"])
    slope_min = str(profile.get("minimum_slope", "1:50") or "1:50")
    slope_by_diameter_raw = profile.get("slope_by_diameter_mm", {})
    slope_by_diameter = (
        dict(slope_by_diameter_raw) if isinstance(slope_by_diameter_raw, dict) else {}
    )

    slope_rules = {
        "minimum_slope": slope_min,
        "slope_by_diameter_mm": slope_by_diameter,
    }

    def add_fixture(room: dict[str, Any], fixture_type: str, ordinal: int) -> None:
        room_id = str(room.get("id") or room.get("name") or f"room-{ordinal}")
        drain_size = soil_size if fixture_type == "water_closet" else waste_size
        fixtures.append(
            {
                "fixture_id": f"FX-{room_id}-{fixture_type}-{ordinal:02d}",
                "fixture_type": fixture_type,
                "room_id": room_id,
                "room_name": str(room.get("name") or room_id),
                "floor_number": _room_floor(room),
                "wsfu": wsfu_table[fixture_type],
                "dfu": dfu_table[fixture_type],
                "supply_diameter_mm": 0
                if fixture_type == "floor_drain"
                else supply_size,
                "drain_diameter_mm": drain_size,
                "vent_diameter_mm": vent_size,
                "slope_label": sanitary_slope_for_diameter(slope_rules, drain_size),
                "source_status": "derived_preliminary",
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": room_id,
                    "source_field": "room_type",
                    "wsfu_profile_id": wsfu_profile_id,
                    "dfu_profile_id": dfu_profile_id,
                },
            }
        )
        fixture_units.append({"fixture": fixture_type, "quantity": 1})

    for room in rooms:
        rtype = _room_key(room)
        if "bath" in rtype or "toilet" in rtype:
            for fixture_type in ("water_closet", "lavatory", "shower", "floor_drain"):
                add_fixture(room, fixture_type, len(fixtures) + 1)
        elif "kitchen" in rtype:
            add_fixture(room, "kitchen_sink", len(fixtures) + 1)

    if spec.get("sanitary_spatial_source") is not None:
        from app.services.calculators.sanitary_placement import place_sanitary_fixtures

        fixtures = place_sanitary_fixtures(
            fixtures, spec["sanitary_spatial_source"], profile["placement_policy"])

    wsfu_result: dict[str, Any] = {}
    dfu_result: float = 0.0
    if fixture_units:
        wsfu_result = wsfu_total(
            fixture_units,
            fixture_unit_table=wsfu_table,
            demand_curve_gpm=demand_curve,
            fixture_profile_id=wsfu_profile_id,
            demand_profile_id=demand_profile_id,
        )
        dfu_result = dfu_total(
            fixture_units,
            fixture_unit_table=dfu_table,
        )

    # Septic tank
    septic = septic_tank_size(q_day)

    display_peak_flow_lpm = float(wsfu_result.get("peak_flow_lpm", 0.0) or 0.0)
    calculation_peak_flow_lpm = float(
        wsfu_result.get(
            "calculation_peak_flow_lpm",
            display_peak_flow_lpm,
        )
        or 0.0
    )
    pump_flow_m3_s = calculation_peak_flow_lpm / 60_000.0
    pump_head_m = checked_pump_head_m(
        _nested(sanitary, "storage", "pump_head_m", default=profile["pump_head_m"])
    )
    pump_efficiency = float(
        _nested(
            sanitary,
            "storage",
            "pump_efficiency",
            default=profile.get("pump_efficiency", 0.70),
        )
        or 0.70
    )
    pump_power_w = _pump_power(pump_flow_m3_s, pump_head_m, efficiency=pump_efficiency)
    route_constraints: dict[str, Any] = {
        "soil_diameter_mm": soil_size,
        "waste_diameter_mm": waste_size,
        "vent_diameter_mm": vent_size,
        "supply_diameter_mm": supply_size,
        "riser_supply_diameter_mm": riser_supply_size,
        "main_supply_diameter_mm": supply_roles["main"]["nominal_mm"],
        "supply_input_roles": supply_roles,
        "minimum_slope": slope_min,
        "soil_slope_label": sanitary_slope_for_diameter(slope_rules, soil_size),
        "drain_material": str(profile.get("drain_material") or "PVC"),
        "vent_material": str(profile.get("vent_material") or "PVC"),
        "supply_material": str(profile.get("supply_material") or "PPR"),
        "sewer_destination": str(
            profile.get("sewer_destination") or "septic_tank_or_public"
        ),
        "cleanout_required": bool(profile.get("cleanout_required", True)),
        "source_status": "profile_default",
    }
    requested_tank_side = sanitary.get("wastewater_tank_side")
    if requested_tank_side is not None:
        from app.services.calculators.sanitary import select_wastewater_terminal

        route_constraints["wastewater_terminal"] = select_wastewater_terminal(
            requested_tank_side, spec.get("architecture_geometry") or {},
        )
    if slope_by_diameter:
        route_constraints["slope_by_diameter_mm"] = slope_by_diameter

    return {
        "daily_demand_l": round(q_day, 0),
        "demand_basis": {
            "occupants": int(occupants),
            "demand_l_per_person_day": demand_per_person,
            "special_demand_l": 0.0,
            "formula": ("Q_day_L=occupants*demand_L_per_person_day+special_demand_L"),
            "source_status": "calculated_from_runtime_spec_and_profile",
        },
        "tank": tank,
        "fixtures": fixtures,
        "wsfu": wsfu_result,
        "dfu_total": round(dfu_result, 1),
        "septic": septic,
        "fixture_count": len(fixtures),
        "pump_power_w": round(pump_power_w, 1),
        "pump_basis": {
            "peak_flow_lpm": round(display_peak_flow_lpm, 1),
            "calculation_peak_flow_lpm": calculation_peak_flow_lpm,
            "flow_m3_s": pump_flow_m3_s,
            "head_m": round(pump_head_m, 2),
            "efficiency": round(pump_efficiency, 3),
            "fluid_density_kg_m3": 1000.0,
            "gravity_m_s2": 9.81,
            "hydraulic_power_formula": "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta",
            "flow_input_precision": "unrounded_wsfu_demand_table_conversion",
            "source_status": "calculated_from_preliminary_inputs",
            "flow_formula_profile": demand_profile_id,
            "fixture_profile_id": wsfu_profile_id,
            "engineer_review_required": True,
        },
        "calculation_profiles": sanitary_profiles,
        "route_constraints": route_constraints,
        "source_status": "derived_preliminary",
        "warnings": (
            []
            if sanitary_profiles["jurisdiction_override_complete"]
            else [
                "Sanitary fixture units use a versioned residential reference "
                "profile; governing Thai StandardProfile and engineer review remain required."
            ]
        ),
    }


# ── Solar Discipline ───────────────────────────────────────────────────────


def _calc_solar(
    spec: dict[str, Any],
    calculation_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Size preliminary Solar provision from authoritative circuit energy."""
    from app.services.calculators.solar import (
        inverter_sizing,
        mppt_check,
        panel_count,
        pv_size_kw,
        roof_area_required,
        string_voc,
    )

    solar_spec = spec.get("solar", {})
    solar_spec = solar_spec if isinstance(solar_spec, dict) else {}
    intent = (
        str(
            spec.get("solar_intent")
            or solar_spec.get("intent")
            or ("installed" if spec.get("has_solar") else "none")
        )
        .strip()
        .lower()
    )
    system_type = (
        str(spec.get("solar_system_type") or solar_spec.get("system_type") or "on_grid")
        .strip()
        .lower()
    )
    if intent not in {"none", "ready", "installed"}:
        raise ValueError(f"Solar intent is invalid: {intent!r}")
    if system_type not in {"on_grid", "off_grid"}:
        raise ValueError(f"Solar system_type is invalid: {system_type!r}")
    if intent == "none":
        return {
            "intent": intent,
            "system_type": system_type,
            "installed": False,
            "skipped": True,
            "warnings": [],
        }
    if system_type == "off_grid":
        required = ("critical_load_ids", "autonomy_hours", "battery")
        missing = [key for key in required if not solar_spec.get(key)]
        if missing:
            raise ValueError(
                "NEEDS_ENGINEER_INPUT: off-grid Solar requires " + ", ".join(missing)
            )

    warnings: list[str] = []
    circuits = calculation_result.electrical.get("circuits", [])
    if not isinstance(circuits, list) or not circuits:
        return {
            "intent": intent,
            "system_type": system_type,
            "installed": intent == "installed",
            "calculation_status": "NEEDS_ELECTRICAL_RESULT",
            "target_loads": [],
            "warnings": [
                "Solar sizing was not performed because the authoritative "
                "electrical circuit result is unavailable."
            ],
        }
    target_ids = {
        str(value) for value in solar_spec.get("target_load_ids", []) if value
    }
    hours_input = solar_spec.get("ac_hours_per_day", 8.0)
    target_loads: list[dict[str, Any]] = []
    daily_kwh = 0.0
    matched_ids: set[str] = set()
    for circuit in circuits:
        if not isinstance(circuit, dict) or circuit.get("type") != "air_conditioner":
            continue
        identities = {
            str(circuit.get("load_id") or ""),
            str(circuit.get("circuit_id") or ""),
            str(circuit.get("name") or ""),
        }
        if target_ids and identities.isdisjoint(target_ids):
            continue
        if isinstance(hours_input, dict):
            hours = next(
                (
                    float(hours_input[key])
                    for key in identities
                    if key and key in hours_input
                ),
                8.0,
            )
        else:
            hours = float(hours_input)
        if not math.isfinite(hours) or not 0 <= hours <= 24:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: Solar AC hours/day is invalid: {hours}")
        energy = float(circuit["power_w"]) * hours / 1000.0
        load_id = str(circuit.get("load_id") or circuit["circuit_id"])
        target_loads.append(
            {
                "load_id": load_id,
                "circuit_id": str(circuit["circuit_id"]),
                "type": "air_conditioner",
                "power_w": float(circuit["power_w"]),
                "hours_per_day": hours,
                "daily_kwh": round(energy, 4),
                "source_ref": "electrical.circuits",
            }
        )
        matched_ids.update(identities & target_ids)
        daily_kwh += energy
    unmatched = target_ids - matched_ids
    if unmatched:
        raise ValueError(
            "Solar target_load_ids do not match calculated AC circuits: "
            + ", ".join(sorted(unmatched))
        )

    ev_circuit = next(
        (
            circuit
            for circuit in circuits
            if isinstance(circuit, dict) and circuit.get("type") == "ev_charger"
        ),
        None,
    )
    if ev_circuit is not None:
        ev_input = solar_spec.get("ev_kwh_per_day")
        ev_kwh = 14.0 if ev_input is None else float(ev_input)
        if not math.isfinite(ev_kwh) or ev_kwh < 0:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: Solar EV kWh/day is invalid: {ev_kwh}")
        target_loads.append(
            {
                "load_id": "EV-CHARGER",
                "circuit_id": str(ev_circuit["circuit_id"]),
                "type": "ev_charger",
                "power_w": float(ev_circuit["power_w"]),
                "daily_kwh": round(ev_kwh, 4),
                "source_ref": "solar.ev_kwh_per_day",
            }
        )
        daily_kwh += ev_kwh
    if daily_kwh <= 0:
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: Solar ready/installed requires AC target loads "
            "or EV daily energy."
        )

    def positive_input(key: str, fallback: float, maximum: float | None = None) -> float:
        raw = solar_spec.get(key)
        if raw is None:
            return fallback
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: invalid solar {key}.") from exc
        if not math.isfinite(value) or value <= 0 or (maximum is not None and value > maximum):
            raise ValueError(f"NEEDS_ENGINEER_INPUT: invalid solar {key}.")
        return value

    peak_sun_hours = positive_input("peak_sun_hours", 5.0, 24.0)
    derate = positive_input("derate", 0.8, 1.0)
    pv = pv_size_kw(daily_kwh, peak_sun_hours, derate)

    # Panel count
    panel_watt = positive_input("panel_watt", 550.0)
    panels = panel_count(pv, panel_watt)

    # Roof area
    roof_req = roof_area_required(panels)

    # Check against available roof: prefer explicit solar_spec input, otherwise
    # derive from solved roof planes or building footprint before falling back.
    explicit_roof_area = solar_spec.get("roof_area_m2")
    if explicit_roof_area is not None:
        try:
            available_roof = float(explicit_roof_area)
        except (ValueError, TypeError) as exc:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid solar roof_area_m2.") from exc
        if not math.isfinite(available_roof) or available_roof <= 0:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid solar roof_area_m2.")
        roof_area_source = "explicit"
    else:
        roof_area_source = "roof_planes"
        derived_roof_area = 0.0
        arch_geo = spec.get("architecture_geometry")
        if isinstance(arch_geo, dict):
            roof_planes = arch_geo.get("roof_planes") or (arch_geo.get("ancillary_geometry") or {}).get("roof_planes") or []
            for rp in roof_planes:
                if not isinstance(rp, dict):
                    continue
                properties = rp.get("properties") or {}
                # A separately supported carport is not part of the house roof load basis.
                if rp.get("open_sided_canopy") or properties.get("open_sided_canopy"):
                    continue
                solved = rp.get("solved_geometry") or properties.get("solved_geometry")
                if isinstance(solved, dict):
                    value = solved.get("surface_area_m2")
                    if value is None:
                        value = solved.get("plan_area_m2")
                    if value is not None:
                        try:
                            area = float(value)
                        except (TypeError, ValueError) as exc:
                            raise ValueError("NEEDS_ENGINEER_INPUT: invalid roof plane area.") from exc
                        if not math.isfinite(area) or area <= 0:
                            raise ValueError("NEEDS_ENGINEER_INPUT: invalid roof plane area.")
                        derived_roof_area += area
        if derived_roof_area <= 0:
            arch_res = calculation_result.architecture if isinstance(calculation_result.architecture, dict) else {}
            footprint_m2 = float(arch_res.get("footprint_m2") or 0.0)
            if footprint_m2 <= 0:
                gfa_m2 = float(arch_res.get("gfa_m2") or 0.0)
                floors = max(int(arch_res.get("floor_count") or spec.get("floors") or 1), 1)
                if gfa_m2 > 0:
                    footprint_m2 = gfa_m2 / floors
            if footprint_m2 > 0:
                # Include typical 15% eave overhang / slope allowance
                derived_roof_area = round(footprint_m2 * 1.15, 2)
                roof_area_source = "estimated_footprint"
            else:
                roof_area_source = "fallback"
        available_roof = derived_roof_area if derived_roof_area > 0 else 30.0
    if roof_req["required_m2"] > available_roof:
        warnings.append(
            f"Roof area required {roof_req['required_m2']:.1f}m² "
            f"exceeds available {available_roof:.1f}m²"
        )

    # Inverter
    inv = inverter_sizing(pv)

    # The preliminary component defaults limit cold Voc to 600 V at
    # 51.75 V per panel, which governs over the 500 V MPPT upper limit.
    explicit_series = solar_spec.get("panels_per_string")
    if explicit_series is not None and int(explicit_series) >= 1:
        series = int(explicit_series)
        full_strings, remainder = divmod(panels, series)
        string_panels = [series] * full_strings
        if remainder:
            string_panels.append(remainder)
    else:
        max_series = 11
        string_count = math.ceil(panels / max_series)
        series, extra_panels = divmod(panels, string_count)
        string_panels = [series + 1] * extra_panels + [series] * (string_count - extra_panels)

    # Cold Voc is highest on the longest string. The shortest string can
    # fall below the inverter MPPT minimum even if the longest passes.
    longest = string_panels[0]
    voc = string_voc(longest)
    mppt = mppt_check(longest)
    shortest = string_panels[-1]
    if shortest != longest:
        shortest_mppt = mppt_check(shortest)
        if not shortest_mppt["within_range"]:
            if mppt["within_range"]:
                mppt = shortest_mppt
            elif shortest_mppt["warning"] != mppt["warning"]:
                warnings.append(shortest_mppt["warning"])

    return {
        "intent": intent,
        "system_type": system_type,
        "installed": intent == "installed",
        "calculation_status": "calculated",
        "reserved_panel_space": True,
        "reserved_conduit": True,
        "target_daily_kwh": round(daily_kwh, 4),
        "target_loads": target_loads,
        "peak_sun_hours": peak_sun_hours,
        "derate": derate,
        "panel_watt": panel_watt,
        "pv_kw": round(pv, 2),
        "panel_count": panels,
        "string_count": len(string_panels),
        "string_panel_counts": string_panels,
        "panels_per_string": longest,
        "available_roof_m2": round(available_roof, 2),
        "roof_area_source": roof_area_source,
        "roof_area": roof_req,
        "inverter": inv,
        "string_voc": voc,
        "mppt": mppt,
        "daily_kwh": round(daily_kwh, 2),
        "formula_profile_ids": [
            "solar_target_energy_from_circuits@1",
            "solar_pv_size_psh_derate@1",
        ],
        "source_status": "derived_preliminary",
        "warnings": warnings,
    }


# ── HVAC Discipline ────────────────────────────────────────────────────────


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

        # AC unit size
        ac_size = ac_unit_size(btu_result["btu_required"])

        # Power consumption — use standard AC size, not raw BTU
        power = ac_power_consumption(ac_size["recommended_btu"])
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
        circuit = ac_circuit_load(ac_size["recommended_btu"], voltage=voltage_ln, pf=pf)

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
                "power": power,
                "eer_basis": {
                    "calculation": power["eer"],
                    "minimum": minimum_eer,
                    "calculation_policy": "conservative_electrical_sizing",
                    "model_verified": False,
                },
                "circuit_load": circuit,
            }
        )
        total_btu += btu_result["btu_required"]

    # Outdoor unit weight estimate (rough: 1kg per 1000 BTU)
    outdoor_unit_weight_kg = total_btu / 1000.0 * 1.5  # 1.5 kg per 1000 BTU typical

    return {
        "ac_rooms": ac_rooms,
        "conditioning_policy": deepcopy(policy),
        "conditioning_scope": "preliminary_room_sizing_not_installed_equipment",
        "total_btu": total_btu,
        "outdoor_unit_weight_kg": round(outdoor_unit_weight_kg, 1),
        "warnings": warnings,
    }


# ── Earthing Discipline ────────────────────────────────────────────────────


def _calc_earthing(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate earthing/grounding results.

    Pass 1 discipline: runs independently.

    อ้างอิง: IEEE 80, วสท. 2001-56 §7
    """
    from app.services.calculators.earthing import (
        check_earthing_system,
        earth_rod_count,
        earth_rod_resistance,
        earthing_conductor_size,
    )
    from app.services.calculators.constants import EARTH_MAX_RESISTANCE_OHM
    from app.services.mep_design_basis import DEFAULT_EARTH_ROD_DIAMETER_M, DEFAULT_EARTH_ROD_LENGTH_M

    earthing_spec = spec.get("earthing", {})
    warnings: list[str] = []

    # Default parameters aligned with electrical design basis (TN-C-S <= 5 ohm)
    elec_rules = _profile_rules(spec, "electrical")
    rod_length = earthing_spec.get("rod_length_m", DEFAULT_EARTH_ROD_LENGTH_M)
    rod_diameter = earthing_spec.get("rod_diameter_m", DEFAULT_EARTH_ROD_DIAMETER_M)
    soil_resistivity = earthing_spec.get("soil_resistivity_ohm_m", 100.0)
    system_type = str(
        earthing_spec.get("system_type")
        or elec_rules.get("grounding_system")
        or "TN-C-S"
    )
    has_rcd = earthing_spec.get("has_rcd", True)
    spacing = earthing_spec.get("spacing_m", 3.0)
    fault_current = earthing_spec.get("fault_current_a", 1000.0)
    disconnect_time = earthing_spec.get("disconnect_time_s", 1.0)
    target_r = float(
        earthing_spec.get("target_resistance_ohm")
        or elec_rules.get("earth_resistance_ohm")
        or EARTH_MAX_RESISTANCE_OHM
    )

    # Single rod resistance
    rod_res = earth_rod_resistance(rod_length, rod_diameter, soil_resistivity)

    # Rod count to meet target
    rod_count_result = earth_rod_count(
        target_resistance_ohm=target_r,
        single_rod_resistance=rod_res["resistance_ohm"],
        spacing_m=spacing,
        rod_length_m=rod_length,
    )

    # Earthing conductor sizing
    conductor = earthing_conductor_size(fault_current, disconnect_time)

    # System check using achieved parallel resistance of the designed rod array
    achieved_r = float(
        rod_count_result.get("parallel_resistance_ohm") or rod_res["resistance_ohm"]
    )
    system_check = check_earthing_system(
        system_type, achieved_r, has_rcd
    )

    if not system_check.get("acceptable", False):
        warnings.append(system_check.get("reason", "Earthing system not acceptable"))

    return {
        "single_rod_resistance": rod_res,
        "rod_count": rod_count_result,
        "conductor": conductor,
        "system_check": system_check,
        "warnings": warnings,
    }


# ── RCD Compliance Discipline ──────────────────────────────────────────────


def _calc_rcd(spec: dict[str, Any], electrical: dict[str, Any]) -> dict[str, Any]:
    """Check planned protection on the same circuit rows consumed by SLD."""
    from app.services.calculators.rcd_checker import check_calculated_circuit_rcd

    result = check_calculated_circuit_rcd(electrical.get("circuits", []))
    if spec.get("rcd_installed") is False:
        result["warnings"].append("Existing installation was reported without RCD. Circuit assignments are design only.")
    return result


# ── BOQ Discipline ─────────────────────────────────────────────────────────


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
            description=f"Floor finish - {room.get('name', 'room')}",
            quantity=quantity,
            unit="m2",
            discipline="architecture",
            section="floor_finish",
            kind="floor_finish",
            catalog_code="ARCH-FLOOR-FINISH-GENERIC",
            source_field=f"architecture.rooms[{room_id}].area_m2",
            source_status="derived_preliminary",
            quantity_trace={room_id: round(quantity, 3)},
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
            description="Main distribution panel with main protective device",
            quantity=1.0,
            unit="set",
            discipline="electrical",
            section="panel",
            kind="distribution_panel",
            catalog_code="ELEC-MDB-RESIDENTIAL",
            source_field="electrical.main_breaker_a|phase_count",
            system="house_electrical",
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
