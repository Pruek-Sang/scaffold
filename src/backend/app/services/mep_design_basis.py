"""Frozen, hashable MEP design basis shared by calculations and exports."""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from typing import Any

from src.shared.residential_defaults import PRELIMINARY_PUMP_HEAD_M
from app.services.house_traits import has_template
from app.services.calculators.constants import AMPACITY_TABLE, RESISTANCE_TABLE
from app.services.calculators.sanitary import resolve_sanitary_profiles
from app.services.calculators.voltage_drop import resolve_voltage_drop_profile
from app.services.calculators.sanitary_placement import PLACEMENT_POLICY


MEP_DESIGN_BASIS_SCHEMA = "scaffold.mep_design_basis/1"
MEP_HASH_PROFILE = "json-string-keys-sorted/1"
DEFAULT_EARTH_ROD_LENGTH_M = 2.4
DEFAULT_EARTH_ROD_DIAMETER_M = 0.016
# This is an explicit preliminary reference condition, not a site-installation
# verification. A Brief or StandardProfile may override it for the actual route.
DEFAULT_AMPACITY_DERATING_FACTOR = 1.0
DEFAULT_AMPACITY_DERATING_BASIS = (
    "reference ambient; one branch circuit per PVC conduit; "
    "engineer to replace for grouping or elevated temperature"
)
MEP_EFFECTIVE_DEFAULTS: dict[str, dict[str, Any]] = {
    "hvac": {
        "conditioning_policy": {
            "profile_id": "residential-conditioned-room-intent/1",
            "room_types": ["bedroom"],
        },
    },
    "electrical": {
        "voltage_ln": 230.0,
        "voltage_ll": 400.0,
        "default_phase_count": 1,
        "branch_conductor_count_1ph": 3,
        "branch_conductor_count_3ph": 5,
        "minimum_branch_wire_mm2_by_load_type": {
            "default": 1.5,
            "lighting": 1.5,
            "receptacle": 2.5,
            "outlet": 2.5,
            "appliance": 2.5,
            "air_conditioner": 2.5,
            "hvac": 2.5,
            "motor": 2.5,
            "pump": 2.5,
            "water_heater": 2.5,
            "ev_charger": 2.5,
            "solar": 2.5,
        },
        "power_factor": 0.85,
        "conductor_temperature_c": 70.0,
        "ampacity_derating_factor": DEFAULT_AMPACITY_DERATING_FACTOR,
        "ampacity_derating_basis": DEFAULT_AMPACITY_DERATING_BASIS,
        "voltage_drop_reactance_ohm_per_km": 0.08,
        "voltage_drop_formula_profile": "schneider-eig-steady-load-rx/1",
        "outlet_unit_load_va": 180.0,
        "lights_per_sqm": 0.15,
        "lighting_inventory_policy": {
            "profile_id": "residential-lighting-inventory/1",
            "room_counts": {"bedroom": 1, "bathroom": 1},
        },
        "stair_lighting_policy": {
            "profile_id": "residential-stair-lighting/1",
            "lights_per_served_floor": 1,
            "switch_topology": "two_location",
            "preliminary_switch_separation_m": 0.4,
        },
        "explicit_load_ownership_policy": {
            "profile_id": "residential-explicit-load-owner/1",
            "equipment_prefixes": {"air_conditioner": ["air conditioner", "a/c", "ac"]},
            "room_type_aliases": {"living": "living_room", "dining": "dining_room", "utility": "utility_room"},
        },
        "watt_per_point": 12.0,
        "site_equipment_placement_policy": {
            "profile_id": "residential-rear-service-anchor/1",
            "load_types": ["pump"],
            "service_room_types": ["utility", "utility_room", "kitchen"],
            "anchor_offset_m": 0.4,
        },
        "max_lights_per_circuit": 10,
        "max_outlets_per_circuit": 8,
        "demand_factor_general": 0.8,
        "demand_factor_lighting": 1.0,
        "heater_power_kw": 3.5,
        "ev_charger_power_kw": 7.0,
        "phase_imbalance_limit_pct": 15.0,
        "conduit_material": "PVC",
        "wet_area_protection": "RCBO 30mA",
        "general_protection": "MCB",
        "meter_rating": "15(45)A",
        # Preliminary residential intent, not utility-approved equipment.
        "service_equipment": {
            "profile_id": "residential-service-equipment/1",
            "metering_type": "direct",
            "incoming_fuse_required": False,
            "phase_indicator_required": False,
            "main_breaker_type": None,
            "main_breaker_poles": None,
        },
        "default_panel_id": "LP-1",
        "branch_interrupting_capacity_ka": 6.0,
        "main_interrupting_capacity_ka": 10.0,
        "upstream_panel": "MDB",
        "panel_location": "INDOOR",
        "panel_mounting": "WALL MOUNTED",
        "grounding_system": "TN-C-S",
        "earth_bar": "50x6 mm copper earth bar at MDB",
        "earth_electrode": (
            f"Copper-clad rod {DEFAULT_EARTH_ROD_DIAMETER_M * 1000:g} mm x {DEFAULT_EARTH_ROD_LENGTH_M:g} m"
        ),
        "earth_resistance_ohm": 5.0,
    },
    "sanitary": {
        "placement_policy": PLACEMENT_POLICY,
        "wsfu_fixture_profile_id": "CPC-2016-T610.3-private/1",
        "dfu_fixture_profile_id": "CPC-2016-T702.1-private/1",
        "wsfu_demand_profile_id": "FRC-2017-P2903.6(1)-flush-tank/1",
        "demand_per_person_l_day": 200.0,
        "reserve_days": 1.0,
        "waste_diameter_mm": 50,
        "vent_diameter_mm": 50,
        "soil_diameter_mm": 100,
        "supply_diameter_mm": 20,
        "riser_supply_diameter_mm": 25,
        "minimum_slope": "1:50",
        "slope_by_diameter_mm": {
            "50": "1:50",
            "75": "1:100",
            "100": "1:100",
            "150": "1:100",
        },
        "pump_head_m": PRELIMINARY_PUMP_HEAD_M,
        "pump_efficiency": 0.70,
        "drain_material": "PVC",
        "vent_material": "PVC",
        "supply_material": "PPR",
        "sewer_destination": "septic_tank_or_public",
        "cleanout_required": True,
    },
}


def effective_mep_rules(runtime_snapshot: dict[str, Any], discipline: str) -> dict[str, Any]:
    """Resolve code defaults plus the frozen StandardProfile override."""
    resolved = deepcopy(MEP_EFFECTIVE_DEFAULTS.get(discipline, {}))
    profile = runtime_snapshot.get("standard_profile")
    if not isinstance(profile, dict):
        return resolved
    rules = profile.get("rules")
    if not isinstance(rules, dict):
        return resolved
    discipline_rules = rules.get(discipline)
    if isinstance(discipline_rules, dict):
        resolved.update(deepcopy(discipline_rules))
    return resolved


def sanitary_slope_for_diameter(rules: dict[str, Any], diameter_mm: int) -> str:
    """Resolve a traceable sanitary slope from the frozen profile rules."""
    raw_mapping = rules.get("slope_by_diameter_mm")
    if isinstance(raw_mapping, dict):
        exact = raw_mapping.get(str(diameter_mm), raw_mapping.get(diameter_mm))
        if exact:
            return str(exact)

        eligible: list[tuple[int, str]] = []
        for raw_diameter, raw_slope in raw_mapping.items():
            try:
                threshold = int(raw_diameter)
            except (TypeError, ValueError):
                continue
            if threshold <= diameter_mm and raw_slope:
                eligible.append((threshold, str(raw_slope)))
        if eligible:
            return max(eligible, key=lambda item: item[0])[1]

    return str(rules.get("minimum_slope") or "1:50")


def _electrical_spatial_source(runtime_snapshot: dict[str, Any]) -> dict[str, Any] | None:
    architecture = runtime_snapshot.get("architecture_geometry")
    if architecture is None:
        return None
    if not isinstance(architecture, dict) or not architecture.get("schema"):
        raise ValueError("ELECTRICAL_SPATIAL_SOURCE_INVALID: architecture snapshot schema missing")
    ancillary = architecture.get("ancillary_geometry")
    if not isinstance(ancillary, dict):
        raise ValueError("ELECTRICAL_SPATIAL_SOURCE_INVALID: ancillary geometry missing")
    source: dict[str, Any] = {
        "schema": "scaffold.electrical_spatial_source/1",
        "source_schema": architecture["schema"],
    }
    pilot = architecture.get("pilot_layout")
    # MUJI runs issued before this rule retain their original site-axis ranking.
    if isinstance(pilot, dict) and (
        has_template(pilot) and (
            pilot.get("archetype_id") != "SC-1F-MUJI"
            or runtime_snapshot.get("electrical_site_anchor_rule") == "muji_template_axis/1")
    ):
        source["pilot_layout"] = deepcopy(pilot)
    for name in ("floors", "rooms", "boundaries", "walls", "openings",
                 "stair_shafts", "site_boundary_vertices"):
        rows = ancillary.get(name) if name in {"stair_shafts", "site_boundary_vertices"} else architecture.get(name)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"ELECTRICAL_SPATIAL_SOURCE_INVALID: {name} requires source rows")
        # Run association is not a physical fact. Keep all source coordinates,
        # units, IDs and status, without making identical replays hash differently.
        source[name] = [{key: deepcopy(value) for key, value in row.items()
                         if key != "design_run_id"} for row in rows]
    return source


def build_mep_design_basis(runtime_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Extract the immutable MEP inputs from a RuntimeHouseSpec snapshot."""
    electrical_rules = effective_mep_rules(runtime_snapshot, "electrical")
    sanitary_rules = effective_mep_rules(runtime_snapshot, "sanitary")
    hvac_rules = effective_mep_rules(runtime_snapshot, "hvac")
    electrical_profile = resolve_voltage_drop_profile(electrical_rules)
    sanitary_profile = resolve_sanitary_profiles(sanitary_rules)
    electrical_profile["resistance_table_ohm_per_km"] = deepcopy(
        RESISTANCE_TABLE
    )
    electrical_profile["ampacity_table_a"] = deepcopy(AMPACITY_TABLE)
    electrical_profile["ampacity_table_checksum"] = _hash_payload(
        AMPACITY_TABLE
    )

    basis: dict[str, Any] = {
        "schema": MEP_DESIGN_BASIS_SCHEMA,
        "hash_profile": MEP_HASH_PROFILE,
        "program": {
            key: deepcopy(runtime_snapshot.get(key))
            for key in (
                "floors",
                "bedroom_count",
                "bathroom_count",
                "occupants",
                "has_solar",
                "has_ev",
                "car_count",
            )
        },
        "rooms": deepcopy(runtime_snapshot.get("rooms", [])),
        "electrical": deepcopy(runtime_snapshot.get("electrical", {})),
        "sanitary": deepcopy(runtime_snapshot.get("sanitary", {})),
        "solar": deepcopy(runtime_snapshot.get("solar", {})),
        "ev": deepcopy(runtime_snapshot.get("ev", {})),
        "hvac": deepcopy(runtime_snapshot.get("hvac", {})),
        "standard_profile": deepcopy(runtime_snapshot.get("standard_profile", {})),
        "effective_rules": {
            "electrical": electrical_rules,
            "sanitary": sanitary_rules,
            "hvac": hvac_rules,
        },
        "calculation_profiles": {
            "electrical": electrical_profile,
            "sanitary": sanitary_profile,
        },
    }
    spatial_source = _electrical_spatial_source(runtime_snapshot)
    if spatial_source is not None:
        basis["electrical_spatial_source"] = spatial_source
        architecture = runtime_snapshot["architecture_geometry"]
        if not architecture.get("project_id") or not architecture.get("spec_id"):
            raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: frozen project/spec identity missing")
        basis["sanitary_spatial_source"] = {
            "schema": "scaffold.sanitary_spatial_source/1",
            "coordinate_units": "m",
            "source_schema": spatial_source["source_schema"],
            "project_id": deepcopy(architecture["project_id"]),
            "spec_id": deepcopy(architecture["spec_id"]),
            **{name: deepcopy(spatial_source[name])
               for name in ("floors", "rooms", "boundaries", "walls", "openings")},
        }
        if runtime_snapshot.get("fixture_reservations"):
            basis["sanitary_spatial_source"]["fixture_reservations"] = deepcopy(runtime_snapshot["fixture_reservations"])
        layout_rule = runtime_snapshot.get("sanitary_layout_rule")
        if layout_rule is not None:
            from app.services.calculators.sanitary_wall_layout import RULE

            if layout_rule != RULE["rule_id"]:
                raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: unknown wall layout rule")
            basis["sanitary_spatial_source"]["layout_rule"] = deepcopy(RULE)
            # A column flush with the wet wall leaves no room for a pipe or valve behind the fixture.
            columns = [{key: deepcopy(row.get(key)) for key in (
                "id", "floor_id", "x_m", "y_m", "section_width_m", "section_depth_m")}
                for row in (architecture.get("ancillary_geometry") or {}).get("columns") or []]
            if columns:
                basis["sanitary_spatial_source"]["columns"] = columns
        pilot = architecture.get("pilot_layout") or {}
        if not isinstance(pilot, dict):
            raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: malformed pilot")
        if pilot and ("mirror_x" in pilot or "archetype_id" in pilot):
            if not isinstance(pilot.get("archetype_id"), str) or not pilot["archetype_id"].strip():
                raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: missing layout identity")
            mirror = pilot.get("mirror_x", False)
            if type(mirror) is not bool:
                raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: pilot hand must be boolean")
            basis["sanitary_spatial_source"]["pilot_layout"] = {
                "archetype_id": pilot["archetype_id"], "mirror_x": mirror,
            }
    if runtime_snapshot.get("preliminary_basis"):
        choice = runtime_snapshot["preliminary_basis"]
        basis["preliminary_panel"] = {k: deepcopy(choice[k]) for k in ("panel_profile", "panel", "sha256")}
    basis["design_basis_hash"] = hash_mep_design_basis(basis)
    return basis


def preliminary_rail_review(loads: list[tuple[str, str]]) -> dict[str, Any]:
    """Screen the report's two 12M rails at the upper width, without assigning ways."""
    upper, lower = 2, 0  # 2M main on the top rail
    unknown: list[str] = []
    for circuit_id, load in loads:
        if load in ("lighting", "receptacle"):
            upper += 2
        elif load in ("air_conditioner", "pump", "ventilation_fan"):
            lower += 2
        else:
            unknown.append(circuit_id)
    return {
        "upper_modules": upper, "lower_modules": lower, "modules_per_rail": 12,
        "unclassified": sorted(unknown), "branch_modules_assumed": 2,
        "over_limit": [name for name, used in (("upper", upper), ("lower", lower)) if used > 12],
    }


def has_explicit_panel(electrical: dict[str, Any], basis: dict[str, Any]) -> bool:
    rules = basis["effective_rules"]["electrical"]
    return any(
        key in owner for owner in (electrical, basis.get("electrical") or {})
        for key in ("service_equipment", "panel_basis")
    ) or "panel_basis" in rules or any(
        (rules.get("service_equipment") or {}).get(key) is not None
        for key in ("main_breaker_type", "main_breaker_poles")
    )


def apply_preliminary_panel(electrical: dict[str, Any], basis: dict[str, Any]) -> None:
    """Project a compatible LP-1 reference without changing any circuit or a supplied panel."""
    from app.services.calculators import din_panel
    from app.services.calculators.estimate_reference import THREE_PHASE_PANEL

    choice = basis["preliminary_panel"]
    three_phase = choice["panel_profile"] == THREE_PHASE_PANEL
    profile = choice["panel"]
    circuits = electrical["circuits"]
    policy_b = choice["panel_profile"] == "full_rcbo_din_rail"
    branch_count = len(circuits)
    # The report gives 1–2 modules per DIN RCBO. Reserve the larger envelope for
    # the draft, independently of the way count. This is not a factory slot map.
    modules = 2 + 2 * branch_count if policy_b else None
    summary: dict[str, Any] = {
        "profile": choice["panel_profile"], "status": "reference_only",
        "branch_count": branch_count, "remaining_ways": profile["usable_ways"] - branch_count,
        "reserved_modules": modules,
        "remaining_modules": profile["module_capacity"] - modules if modules is not None else None,
        "model": profile["model"], "system": profile["system"], "bus_rating_a": profile["bus_rating_a"],
        "mounting_center_height_m": profile["mounting_center_height_m"],
        "working_clearance_mm": deepcopy(profile["working_clearance_mm"]),
        "layout": profile["panel_layout"], "source_sha256": choice["sha256"],
    }
    electrical["preliminary_panel"] = summary
    explicit = has_explicit_panel(electrical, basis)
    reason = ""
    ids = [c["circuit_id"] for c in circuits if "circuit_id" in c]
    if explicit:
        reason = "คงข้อมูลตู้ไฟที่ระบุไว้ในโครงการ"
    elif choice["panel_profile"] == din_panel.PROFILE:
        if profile != din_panel.profile():
            raise ValueError("NEEDS_ENGINEER_INPUT: changed LP-1 DIN design assumptions")
        din_panel.apply(electrical, summary)
        return
    elif not circuits or (ids and (len(ids) != branch_count or
                                    any(not isinstance(i, str) or not i.strip() or i != i.strip() for i in ids)
                                    or len(set(ids)) != branch_count)):
        reason = "ตรวจรายการวงจรและรหัสที่ขาดหรือซ้ำก่อนจัดตู้"
    elif type(electrical.get("phase_count")) is not int or electrical.get("voltage_ln", 230) != 230:
        reason = "ตรวจจำนวนเฟสและแรงดันเทียบกับตู้ตัวอย่าง"
    elif three_phase:
        # Cabinet family alone does not select a breaker, a pole schedule or factory slots.
        amps = electrical.get("main_breaker_a")
        poles = [row.get("poles") for row in circuits]
        if (electrical.get("phase_count") != 3 or electrical.get("voltage_ll", 400) != 400
                or amps is None or type(amps) not in (int, float) or not 0 < amps <= profile["bus_rating_a"]):
            reason = "ตรวจเฟส แรงดัน และกระแสเมนเทียบกับตู้ตัวอย่าง 3 เฟส"
        elif len(ids) != branch_count or any(type(p) is not int or p not in (1, 2, 3) for p in poles):
            reason = "รอตรวจจำนวนขั้วและรหัสวงจรของตู้ 3 เฟส"
        else:
            summary["remaining_ways"] = profile["usable_ways"] - sum(poles)
            if summary["remaining_ways"] < 0:
                reason = "จำนวนขั้วเกินพื้นที่ตู้ 3 เฟส"
            else:
                summary.update(status="derived_preliminary", occupied_poles=sum(poles),
                               factory_layout="NEEDS_EVIDENCE", main_protection="NEEDS_EVIDENCE")
                electrical["panel_basis"] = {
                    "bus_rating_a": profile["bus_rating_a"], "usable_ways": profile["usable_ways"],
                    "field_sources": {
                        key: {"source_status": "derived_preliminary", "profile_id": choice["panel_profile"],
                              "source_sha256": choice["sha256"], "edition": profile["edition"]}
                        for key in ("bus_rating_a", "usable_ways")
                    },
                }
                return
    elif electrical.get("phase_count") != 1 or electrical.get("main_breaker_a") != 50:
        reason = "พิกัดเมนหรือจำนวนเฟสต่างจากตู้ตัวอย่าง"
    elif summary["remaining_ways"] < 0 or (modules is not None and modules > profile["module_capacity"]):
        reason = "ตู้ตัวอย่างมีพื้นที่ไม่พอสำหรับวงจรที่คำนวณได้"
    elif not policy_b:
        if len(ids) != branch_count or not all(
            type(row.get("poles")) is int and row["poles"] == 1 and row.get("ic_ka") == 6 and (
                (row.get("requires_rcd") is False and row.get("breaker_type") == "MCB"
                 and row.get("breaker_a") in (10, 16, 20))
                or (row.get("requires_rcd") is True and row.get("breaker_type") == "RCBO"
                    and row.get("rcd_type") == "RCBO 30mA" and row.get("breaker_a") in (10, 16))
            ) for row in circuits
        ):
            reason = "ตู้ปลั๊กออนเป็นตัวเลือกเปรียบเทียบ ต้องตรวจชนิดและขนาดลูกย่อยก่อนจัดตู้"
    elif not all(
        row.get("breaker_type") == "RCBO" and type(row.get("poles")) is int and row.get("poles") == 1
        and row.get("requires_rcd") is True and row.get("rcd_type") == "RCBO 30mA"
        and row.get("breaker_a") in (6, 10, 16) and row.get("ic_ka") == 6
        for row in circuits
    ):
        reason = "อุปกรณ์ป้องกันวงจรย่อยต่างจากตู้ตัวอย่าง"
    if reason:
        summary["reason"] = reason
        electrical.setdefault("warnings", []).append(reason)
        return

    summary["status"] = "derived_preliminary"
    if ids and policy_b:
        review = preliminary_rail_review([(row["circuit_id"], row.get("load_type", "")) for row in circuits])
        summary["rail_review"] = review
        if review["over_limit"] or review["unclassified"]:
            electrical.setdefault("warnings", []).append(
                f"ร่างตู้แบบ B เมื่อลูกย่อยใช้ 2 โมดูล แถวบนรวมเมน {review['upper_modules']}/12 "
                f"แถวล่าง {review['lower_modules']}/12 โมดูล "
                f"ยังไม่ระบุแถว {', '.join(review['unclassified']) or 'ไม่มี'} ต้องทวนผังติดตั้ง"
            )
    if summary["remaining_modules"] == 0:
        electrical.setdefault("warnings", []).append(
            "หากลูกย่อยใช้ตัวละ 2 โมดูล ตู้จะเต็ม แม้จำนวนช่องวงจรจะยังเหลือ"
        )
    for section, values in (
        ("service_equipment", {
            "main_breaker_type": profile["main_breaker_type"].split("_")[0],
            "main_breaker_poles": profile["main_breaker_poles"],
        }),
        ("panel_basis", {
            "main_ic_ka": int(profile["main_breaker_type"].split("_")[-1].removesuffix("kA")),
            **{k: profile[k] for k in ("bus_rating_a", "usable_ways", "module_capacity")},
        }),
    ):
        electrical[section] = {
            **values, "field_sources": {
                key: {"source_status": "profile_default", "profile_id": choice["panel_profile"],
                      "source_sha256": choice["sha256"]} for key in values
            },
        }


def sanitary_elevation_evidence(points: list[dict[str, float]], source_status: str) -> dict[str, Any]:
    """Record the provenance of each ordered centreline ordinate, including explicit zero.

    A verified segment can confirm only supplied ordinates. Neither its level,
    nominal bore, fixture host, nor an adjacent bend supplies a missing Z.
    """
    quality = "unverified"
    if source_status == "engineer_verified":
        quality = "confirmed"
    elif source_status in {"calculated", "derived_preliminary", "preliminary", "profile_default"}:
        quality = "inferred"
    vertices = []
    zero_indices = []
    for index, point in enumerate(points):
        z = point.get("z_m")
        if z is None:
            vertices.append("missing")
            continue
        if isinstance(z, bool) or not isinstance(z, (int, float)) or not math.isfinite(z):
            raise ValueError("Invalid sanitary vertex elevation")
        vertices.append(quality)
        if z == 0:
            zero_indices.append(index)
    return {"source_status": source_status, "vertices": vertices, "zero_indices": zero_indices}


def sanitary_axis_digest(segment_id: str, fixture_id: str | None, points: list[dict[str, float]]) -> str:
    """Bind the ordered WCS centreline in metres, preserving missing Z across JSON round trips."""
    return _hash_payload({
        "segment_id": segment_id, "fixture_id": fixture_id or None,
        "xyz_m": [[None if p.get(key) is None else float(p[key]) or 0.0
                   for key in ("x_m", "y_m", "z_m")] for p in points],
    })


def hash_mep_design_basis(basis: dict[str, Any]) -> str:
    stable = deepcopy(basis)
    stable.pop("design_basis_hash", None)
    # JSON/JSONB stringifies numeric table keys. Canonicalize before sorting,
    # but never collapse two source keys into one engineering value.
    stable = json.loads(
        json.dumps(stable, ensure_ascii=False, default=str, allow_nan=False),
        object_pairs_hook=_unique_json_object,
    )
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"MEP_DESIGN_BASIS_DUPLICATE_JSON_KEY:{key}")
        result[key] = value
    return result


def _hash_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
