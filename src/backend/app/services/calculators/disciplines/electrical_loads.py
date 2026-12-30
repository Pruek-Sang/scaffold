"""Residential load derivation and allocation to rooms."""
from __future__ import annotations

import math
from typing import Any

from .inputs import _nested, _profile_rules, _room_area, _room_floor, _room_key
from .supply import _branch_supply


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


def _add_entry_light(loads: list[dict[str, Any]], entry: dict[str, Any], rooms: list[dict[str, Any]], limit: int) -> None:
    """Count the light outside the front door on a lighting circuit of its floor that still has room.

    The circuit of the room behind the door comes first. A new circuit is only made when all are full.
    """
    room_id = str(entry["room_id"])
    owner = next((room for room in rooms if str(room.get("id")) == room_id), None)
    if owner is None:
        raise ValueError("ELECTRICAL_ENTRY_LIGHT_ROOM_CONFLICT")
    floor = _room_floor(owner)
    group = [load for load in loads if load["type"] == "lighting" and load["floor_number"] == floor]
    if not group:
        return
    free = [load for load in group if load["quantity"] < limit]
    free.sort(key=lambda load: room_id not in load["device_counts_by_room"])
    if free:
        load = free[0]
    else:
        load = {**group[-1], "name": f"Lighting Floor {floor}-{len(group) + 1}", "quantity": 0, "room_ids": [],
                "device_counts_by_room": {},
                "source_ref": {**group[-1]["source_ref"], "count_basis_by_room": {}}}
        loads.insert(loads.index(group[-1]) + 1, load)
    counts = load["device_counts_by_room"]
    counts[room_id] = counts.get(room_id, 0) + 1
    load.update(quantity=load["quantity"] + 1, room_ids=list(counts), entry_light=dict(entry))
    load["source_ref"]["entry_light"] = dict(entry)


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
    if spec.get("entry_light"):
        _add_entry_light(loads, spec["entry_light"], rooms, max_lights)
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
