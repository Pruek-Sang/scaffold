"""Calculator-owned structural evidence for preliminary calculation documents.

The civil calculator owns all numeric engineering decisions.  This module
freezes those decisions into a verifiable manifest so PDF and CAD renderers can
display the same values without repeating load, column, or footing formulas.
"""

from __future__ import annotations

import json
import math
from copy import deepcopy
from hashlib import sha256
from typing import Any

from app.services.calculators.civil import footing_area, resolve_structural_profile
from app.services.calculators.floor_plate_source import floor_slab_basis
from app.services.calculators.evidence_contract import (
    CALCULATION_EVIDENCE_SCHEMA_V1,
    CALCULATION_EVIDENCE_SCHEMA_V2,
    finalize_evidence_manifest,
    verify_evidence_contract,
)


EVIDENCE_SCHEMA = CALCULATION_EVIDENCE_SCHEMA_V2
STRUCTURAL_FORMULA_ID = "scaffold.structural.preliminary-gravity-loads/1"
FLOOR_STRUCTURAL_FORMULA_ID = "scaffold.structural.preliminary-gravity-loads/2"
FOUNDATION_STRUCTURAL_FORMULA_ID = "scaffold.structural.preliminary-gravity-loads/3"


class StructuralCalculationEvidenceError(ValueError):
    """Raised when structural results cannot be reconciled to their basis."""


def footing_pressure_label(footing: dict[str, Any], soil: dict[str, Any]) -> str:
    """Display stored peak and allowable pressures in kPa. Keep the original bearing verdict."""
    bearing = footing.get("bearing") or {}
    peak = bearing.get("q_max_unrounded_kpa", bearing.get("q_max_kpa", bearing.get("q_gross_kpa")))
    qa = bearing.get("allowable_kpa")
    if peak is None or qa is None:
        return "NEEDS DATA"
    if (qa != soil.get("allowable_bearing_kpa", qa)
            or bearing.get("source_status", soil.get("source_status")) != soil.get("source_status")
            or bearing.get("soil_test_required", soil.get("soil_test_required")) != soil.get("soil_test_required")
            or ("q_max_unrounded_kpa" in bearing and round(peak, 3) != bearing["q_max_kpa"])):
        raise StructuralCalculationEvidenceError("Footing pressure or soil basis differs from the frozen Run")
    flag = "" if bearing.get("passed") is True else " CHECK"
    return f"{peak:.2f}/{qa:g} kPa{flag}"


def pile_load_label(cap: dict[str, Any]) -> str:
    """Pile count and the share of the draft pile capacity in use. A cap that fails any check is marked."""
    flag = "" if cap.get("passed") is True else " CHECK"
    return f"{cap['pile_count']} piles (u={cap['pile_utilization']:.2f}){flag}"


def foundation_failures(civil_v2: dict[str, Any]) -> dict[str, list[str]]:
    """Each foundation that did not pass its own calculation, with the checks that failed."""
    found: dict[str, list[str]] = {}
    for row in civil_v2.get("foundations") or []:
        reasons = []
        if row.get("pile_utilization") is not None and float(row["pile_utilization"]) > 1.0:
            reasons.append(f"เข็มรับแรง {row['pile_utilization']:.3f} เท่าของกำลังที่ตั้งไว้ (Pile load)")
        if row.get("pile_uplift_detected"):
            reasons.append("เข็มรับแรงถอน (Pile uplift)")
        punch = row.get("punching_shear") or {}
        parts = [punch] if "passed" in punch else [part for part in punch.values() if isinstance(part, dict)]
        for name, checks in (("แรงแบกทานดิน (Bearing)", [row.get("bearing")]), ("แรงเฉือนทางเดียว (One-way shear)",
                             [row.get("one_way_shear")]), ("แรงเฉือนทะลุ (Punching)", parts),
                             ("แรงดัด (Flexure)", [row.get("flexure"), *((row.get("flexure") or {}).get("directions") or {}).values()])):
            if any(check and check.get("passed") is False for check in checks):
                reasons.append(name)
        reasons += [f"ตอม่อ {post['pedestal_code']} (Pedestal)" for post in row.get("pedestals") or [] if post.get("passed") is False]
        if (row.get("hold_down") or {}).get("passed") is False:
            reasons.append("แรงถอนจากแรงด้านข้าง (Hold-down)")
        if row.get("passed") is False and not reasons:
            reasons.append("ผลตรวจรวมของฐาน (Overall check)")
        if reasons:
            found[str(row["footing_code"])] = reasons
    return found


def soil_basis_label(soil: dict[str, Any]) -> str:
    if soil.get("allowable_bearing_kpa") is None:
        return "Soil bearing data pending"
    source = {"site_verified": "site verified", "user_specified": "user specified",
              "profile_assumed": "assumed"}.get(str(soil.get("source_status")), "source pending")
    review = " / confirm by soil investigation" if soil.get("soil_test_required", True) else ""
    return f"Soil {soil['allowable_bearing_kpa']:g} kPa ({source}){review}"


def resolve_structural_document_source(
    civil: dict[str, Any],
    runtime_snapshot: dict[str, Any],
    *,
    design_basis_hash: str = "",
) -> dict[str, Any]:
    """Validate and freeze structural values consumed by downstream artifacts."""

    resolved = deepcopy(civil)
    existing_manifest = resolved.get("calculation_evidence_manifest")
    if isinstance(existing_manifest, dict):
        errors = verify_structural_evidence_manifest(existing_manifest)
        if errors:
            raise StructuralCalculationEvidenceError(
                "Existing structural calculation evidence failed verification: "
                + "; ".join(errors)
            )

    profile = _required_mapping(resolved.get("calculation_profile"), "calculation_profile")
    _verify_profile_hash(profile)
    _verify_frozen_profile(profile, runtime_snapshot)

    rooms = _normalise_room_basis(resolved.get("room_loads"))
    _verify_runtime_rooms(rooms, runtime_snapshot)
    inventory_scope = _required_text(resolved.get("inventory_scope"), "inventory_scope")
    inventory_multiplier = _positive_int(
        resolved.get("inventory_multiplier"), "inventory_multiplier"
    )
    floor_count = _positive_int(resolved.get("floor_count"), "floor_count")
    slab_thickness_m = _positive_float(
        resolved.get("slab_thickness_m"), "slab_thickness_m"
    )
    footing = _required_mapping(resolved.get("footing"), "footing")
    soil_bearing_kpa = _positive_float(
        footing.get("soil_bearing_kpa"), "footing.soil_bearing_kpa"
    )

    water_tank = resolved.get("water_tank_load")
    solar = resolved.get("solar_roof_load")
    supplemental = {
        "water_tank_design_kn": _mapping_float(
            water_tank, "design_kn", "water_tank_load.design_kn"
        ),
        "solar_total_dead_kn": _mapping_float(
            solar, "total_dead_kn", "solar_roof_load.total_dead_kn"
        ),
        "hvac_roof_load_kn": _nonnegative_float(
            resolved.get("hvac_roof_load_kn", 0.0), "hvac_roof_load_kn"
        ),
    }
    seismic_design = _normalise_seismic_design(
        resolved.get("seismic_design"), runtime_snapshot
    )
    inputs = {
        "calculation_profile": profile,
        "inventory_scope": inventory_scope,
        "inventory_multiplier": inventory_multiplier,
        "floor_count": floor_count,
        "slab_thickness_m": slab_thickness_m,
        "rooms": rooms,
        "supplemental_dead_loads_kn": supplemental,
        "soil_bearing_kpa": soil_bearing_kpa,
        "seismic_design": seismic_design,
    }
    formula_id = STRUCTURAL_FORMULA_ID
    geometry = runtime_snapshot.get("architecture_geometry")
    if isinstance(geometry, dict) and "floors" in geometry and floor_slab_basis(geometry) is not None:
        inputs["architecture_geometry"] = deepcopy(geometry)
        formula_id = FLOOR_STRUCTURAL_FORMULA_ID
    if runtime_snapshot.get("foundation_policy") is not None:
        inputs["foundation_policy"] = runtime_snapshot["foundation_policy"]
        inputs["architecture_geometry"] = deepcopy(geometry)
        formula_id = FOUNDATION_STRUCTURAL_FORMULA_ID
    expected = _calculate_expected_outputs(inputs)
    if formula_id == FOUNDATION_STRUCTURAL_FORMULA_ID:
        precision_errors = _foundation_precision_errors(resolved, expected)
        if precision_errors:
            raise StructuralCalculationEvidenceError("; ".join(precision_errors))
    _assert_structural_matches(resolved, expected)

    resolved.update(deepcopy(expected))
    resolved["water_tank_load"] = deepcopy(water_tank) if isinstance(water_tank, dict) else {}
    resolved["solar_roof_load"] = deepcopy(solar) if isinstance(solar, dict) else {}
    resolved["hvac_roof_load_kn"] = supplemental["hvac_roof_load_kn"]
    resolved["calculation_profile"] = profile
    resolved["inventory_scope"] = inventory_scope
    resolved["inventory_multiplier"] = inventory_multiplier
    resolved["floor_count"] = floor_count
    resolved["slab_thickness_m"] = slab_thickness_m

    manifest = finalize_evidence_manifest({
        "schema": EVIDENCE_SCHEMA,
        "discipline": "structural",
        "design_basis_hash": design_basis_hash,
        "entries": [
            {
                "evidence_id": "structural.gravity_loads",
                "formula_id": formula_id,
                "inputs": inputs,
                "outputs": expected,
                "unit": "mixed",
                "source_refs": [
                    {"source_field": "civil.calculation_profile"},
                    {"source_field": "civil.room_loads"},
                    {"source_field": "civil.water_tank_load"},
                    {"source_field": "civil.solar_roof_load"},
                    {"source_field": "civil.hvac_roof_load_kn"},
                    *([{"source_field": "architecture_geometry.floors[*].floor_plate_source|slab_thickness_m"}]
                      if formula_id in {FLOOR_STRUCTURAL_FORMULA_ID, FOUNDATION_STRUCTURAL_FORMULA_ID} else []),
                    *([{"source_field": "architecture_geometry.ancillary_geometry.footings[*].column_id"},
                       {"source_field": "foundation_policy"}]
                      if formula_id == FOUNDATION_STRUCTURAL_FORMULA_ID else []),
                ],
                "status": "calculated",
            }
        ],
    })
    resolved["calculation_evidence_manifest"] = manifest
    return resolved


def verify_structural_evidence_manifest(manifest: dict[str, Any]) -> list[str]:
    """Independently recompute the structural manifest and report mismatches."""

    errors: list[str] = []
    schema = manifest.get("schema")
    if schema not in {EVIDENCE_SCHEMA, CALCULATION_EVIDENCE_SCHEMA_V1}:
        errors.append("manifest schema is invalid")
    if manifest.get("discipline") != "structural":
        errors.append("manifest discipline is invalid")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        return ["manifest entries must be a list"]
    aggregates = [
            entry
            for entry in entries
            if isinstance(entry, dict)
            and entry.get("formula_id") in {STRUCTURAL_FORMULA_ID, FLOOR_STRUCTURAL_FORMULA_ID, FOUNDATION_STRUCTURAL_FORMULA_ID}
    ]
    if len(aggregates) != 1:
        return ["structural aggregate evidence is missing or duplicated"]
    aggregate = aggregates[0]
    inputs = aggregate.get("inputs")
    outputs = aggregate.get("outputs")
    if not isinstance(inputs, dict) or not isinstance(outputs, dict):
        return ["structural aggregate inputs/outputs are invalid"]
    if (aggregate["formula_id"] in {FLOOR_STRUCTURAL_FORMULA_ID, FOUNDATION_STRUCTURAL_FORMULA_ID}) != ("architecture_geometry" in inputs):
        return ["structural floor source does not match formula version"]
    if (aggregate["formula_id"] == FOUNDATION_STRUCTURAL_FORMULA_ID) != ("foundation_policy" in inputs):
        return ["structural foundation policy does not match formula version"]

    try:
        profile = _required_mapping(
            inputs.get("calculation_profile"), "calculation_profile"
        )
        _verify_profile_hash(profile)
        expected = _calculate_expected_outputs(inputs)
        _collect_output_mismatches(outputs, expected, errors)
        if aggregate["formula_id"] == FOUNDATION_STRUCTURAL_FORMULA_ID:
            errors.extend(_foundation_precision_errors(outputs, expected))
    except StructuralCalculationEvidenceError as exc:
        errors.append(str(exc))

    if manifest.get("manifest_hash") != _hash_payload(manifest):
        errors.append("manifest_hash does not match payload")
    if schema == EVIDENCE_SCHEMA:
        errors.extend(verify_evidence_contract(manifest))
    return errors


def concrete_component_takeoff(
    civil: dict[str, Any], *, lineage: dict[str, str]
) -> dict[str, Any] | None:
    """Measure unpriced concrete components from the structural Run snapshot."""
    manifest = civil.get("calculation_evidence_manifest")
    if not isinstance(manifest, dict):
        return None
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        raise StructuralCalculationEvidenceError("Invalid structural takeoff evidence entries.")
    entry = next(
        (row for row in entries if isinstance(row, dict) and row.get("formula_id") in {
            FLOOR_STRUCTURAL_FORMULA_ID, FOUNDATION_STRUCTURAL_FORMULA_ID
        }),
        None,
    )
    if entry is None:
        return None

    errors = verify_structural_evidence_manifest(manifest)
    if errors:
        raise StructuralCalculationEvidenceError(
            "Structural takeoff evidence failed verification: " + ", ".join(errors)
        )
    geometry = _required_mapping(entry["inputs"].get("architecture_geometry"), "architecture_geometry")
    for key in ("project_id", "spec_id", "design_run_id"):
        if str(geometry.get(key) or "") != lineage[key]:
            raise StructuralCalculationEvidenceError(f"Concrete takeoff {key} differs from the export Run.")
    ancillary = _required_mapping(geometry.get("ancillary_geometry"), "ancillary_geometry")

    rows = []
    missing = []
    inventories = (
        ("footings", "Isolated footing", "footing_type", "isolated",
         ("width_m", "length_m", "depth_m")),
        ("columns", "Rectangular column", "section_type", "rectangular",
         ("section_width_m", "section_depth_m", "height_m")),
        ("grade_beams", "Grade beam", None, None, ("width_m", "depth_m")),
    )
    for table, label, shape_field, shape, dimensions in inventories:
        sources = ancillary.get(table) or []
        if not isinstance(sources, list) or any(not isinstance(row, dict) for row in sources):
            raise StructuralCalculationEvidenceError(f"Concrete takeoff {table} inventory is invalid.")
        if not sources:
            missing.append(f"{label}: source inventory unavailable")
            continue
        identities = [str(row.get("id") or "") for row in sources]
        if not all(identities) or len(set(identities)) != len(identities):
            raise StructuralCalculationEvidenceError(f"Concrete takeoff {table} identities are missing or duplicated.")

        for index, source in enumerate(sorted(sources, key=lambda row: str(row["id"])), start=1):
            description = f"{label} {index:02d}"
            material = str(source.get("material") or "").casefold()
            if material and material not in {"reinforced_concrete", "concrete"}:
                continue
            if not material or (shape_field is not None and source.get(shape_field) != shape):
                missing.append(f"{description}: concrete material or supported section not established")
                continue
            try:
                measurements = {
                    key: _positive_float(source.get(key), f"{description}.{key}")
                    for key in dimensions
                }
                if table == "grade_beams":
                    coords = [source.get(f"{end}_{axis}_m") for end in ("start", "end") for axis in ("x", "y")]
                    if any(type(value) not in (int, float) or not math.isfinite(value) for value in coords):
                        raise StructuralCalculationEvidenceError(f"{description} requires both source end points.")
                    measurements["length_m"] = _positive_float(
                        math.dist(coords[:2], coords[2:]), f"{description}.length_m"
                    )
            except StructuralCalculationEvidenceError:
                missing.append(f"{description}: dimensions or endpoints incomplete")
                continue
            design_quantity = (source.get("properties") or {}).get("concrete_quantity") if table == "grade_beams" else None
            volume = round(math.prod(measurements.values()), 6)
            if design_quantity is not None and geometry.get("grade_beam_design") is not None:
                if abs(volume - design_quantity["net_volume_m3"]) > 1e-6:
                    raise StructuralCalculationEvidenceError(f"{description} clear geometry differs from its concrete quantity.")
            rows.append({
                "description": description,
                "quantity_m3": volume,
                "dimensions_m": measurements,
                "source_table": f"bim.{table}",
                "source_id": str(source["id"]),
                "source_status": str(source.get("status") or "preliminary"),
                **({"quantity_basis": design_quantity} if design_quantity and geometry.get("grade_beam_design") else {}),
            })
    return {
        "scope": "preliminary_gross_geometry_unpriced",
        "source_manifest_hash": manifest["manifest_hash"],
        "rows": rows,
        "missing_sources": missing,
    }


def _foundation_precision_errors(actual: dict[str, Any], expected: dict[str, Any]) -> list[str]:
    errors = []
    for path, tolerance in (("foundation_concrete_volume_m3", 0.0000005),
                            ("footing.required_area_exact_m2", 1e-10)):
        actual_value: Any = actual
        expected_value: Any = expected
        for key in path.split("."):
            actual_value = actual_value.get(key) if isinstance(actual_value, dict) else None
            expected_value = expected_value[key]
        if (not isinstance(actual_value, (int, float)) or isinstance(actual_value, bool)
                or not math.isfinite(actual_value) or abs(actual_value-expected_value) > tolerance):
            errors.append(f"foundation precision {path} does not reconcile")
    return errors


def _calculate_expected_outputs(inputs: dict[str, Any]) -> dict[str, Any]:
    profile = _required_mapping(inputs.get("calculation_profile"), "calculation_profile")
    rooms = _normalise_room_basis(inputs.get("rooms"))
    multiplier = _positive_int(inputs.get("inventory_multiplier"), "inventory_multiplier")
    slab_thickness = _positive_float(inputs.get("slab_thickness_m"), "slab_thickness_m")
    unit_weight = _positive_float(
        profile.get("reinforced_concrete_unit_weight_kn_m3"),
        "profile.reinforced_concrete_unit_weight_kn_m3",
    )
    superimposed = _required_mapping(
        profile.get("superimposed_dead_load_kn_m2"),
        "profile.superimposed_dead_load_kn_m2",
    )
    components = {"slab": round(slab_thickness * unit_weight, 3)}
    for key in sorted(superimposed):
        components[str(key)] = round(
            _nonnegative_float(superimposed[key], f"profile.superimposed.{key}"),
            3,
        )
    total_dead_per_area = sum(components.values())

    live_table = _required_mapping(
        profile.get("live_load_kn_m2"), "profile.live_load_kn_m2"
    )
    default_live = _nonnegative_float(
        live_table.get("default"), "profile.live_load.default"
    )
    combinations = _required_mapping(
        profile.get("load_combinations"), "profile.load_combinations"
    )
    dead_only_basis = _required_mapping(
        combinations.get("strength_dead_only"), "profile.strength_dead_only"
    )
    dead_live_basis = _required_mapping(
        combinations.get("strength_dead_live"), "profile.strength_dead_live"
    )
    dead_only_d = _positive_float(
        dead_only_basis.get("dead_factor"), "profile.dead_only.dead_factor"
    )
    dead_only_l = _nonnegative_float(
        dead_only_basis.get("live_factor", 0.0), "profile.dead_only.live_factor"
    )
    dead_live_d = _positive_float(
        dead_live_basis.get("dead_factor"), "profile.dead_live.dead_factor"
    )
    dead_live_l = _positive_float(
        dead_live_basis.get("live_factor"), "profile.dead_live.live_factor"
    )

    expected_rooms: list[dict[str, Any]] = []
    base_dead = 0.0
    base_live = 0.0
    for room in rooms:
        area = room["area_m2"]
        room_type = room["room_type"]
        live_per_area = _nonnegative_float(
            live_table.get(room_type, default_live),
            f"profile.live_load.{room_type}",
        )
        room_dead = area * total_dead_per_area
        room_live = area * live_per_area
        expected_rooms.append(
            {
                **room,
                "dead_load_kn_m2": round(total_dead_per_area, 3),
                "dead_load_kn": round(room_dead, 3),
                "live_load_kn_m2": round(live_per_area, 3),
                "live_load_kn": round(room_live, 3),
                "combo_dead_only_kn": round(
                    dead_only_d * room_dead + dead_only_l * room_live, 3
                ),
                "combo_dead_live_kn": round(
                    dead_live_d * room_dead + dead_live_l * room_live, 3
                ),
            }
        )
        base_dead += room_dead
        base_live += room_live

    base_dead *= multiplier
    base_live *= multiplier
    slab_replacement: dict[str, Any] = {}
    if "architecture_geometry" in inputs:
        try:
            basis = floor_slab_basis(_required_mapping(inputs["architecture_geometry"], "architecture_geometry"))
            if basis is None:
                raise ValueError("validated floor profiles are missing")
        except ValueError as error:
            raise StructuralCalculationEvidenceError(str(error)) from error
        plate_weight = sum(row["net_area_m2"] * row["slab_thickness_m"] for row in basis) * unit_weight
        old_weight = sum(room["area_m2"] for room in rooms) * multiplier * slab_thickness * unit_weight
        correction = plate_weight - old_weight
        base_dead += correction
        slab_replacement = {"floor_slab_basis": basis,
            "floor_slab_self_weight_kn": round(plate_weight, 3),
            "floor_slab_self_weight_correction_kn": round(correction, 3)}
    supplemental = _required_mapping(
        inputs.get("supplemental_dead_loads_kn"),
        "supplemental_dead_loads_kn",
    )
    additional = sum(
        _nonnegative_float(value, f"supplemental.{key}")
        for key, value in supplemental.items()
    )
    total_dead = base_dead + additional
    dead_only_total = dead_only_d * total_dead + dead_only_l * base_live
    dead_live_total = dead_live_d * total_dead + dead_live_l * base_live

    minimum_columns = _positive_int(
        profile.get("minimum_preliminary_column_count"),
        "profile.minimum_preliminary_column_count",
    )
    column_count = max(len(expected_rooms) * multiplier // 2, minimum_columns)
    column_source: dict[str, Any] = {}
    grade_beam_bearing: dict[str, Any] = {}
    if "foundation_policy" in inputs:
        from app.services.calculators.foundation_source import foundation_support_basis
        from app.services.calculators.grade_beam_source import grade_beam_bearing_screen, read_grade_beam_design
        try:
            geometry = inputs["architecture_geometry"]
            column_source = foundation_support_basis(geometry, inputs["foundation_policy"])
            beam_design = read_grade_beam_design(geometry, profile)
            if beam_design and beam_design["beams"]:
                bearing = grade_beam_bearing_screen(
                    geometry, beam_design["beams"], profile, round(total_dead, 2), round(base_live, 2),
                    _positive_float(inputs.get("soil_bearing_kpa"), "soil_bearing_kpa"),
                )
                if geometry.get("grade_beam_bearing_screen") != bearing:
                    raise ValueError("GRADE_BEAM_SOURCE: saved bearing screen differs from frozen loads or supports")
                grade_beam_bearing["grade_beam_bearing_screen"] = bearing
        except ValueError as error:
            raise StructuralCalculationEvidenceError(str(error)) from error
        column_count = column_source["column_count"]
    load_per_column = dead_live_total / column_count
    soil = _positive_float(inputs.get("soil_bearing_kpa"), "soil_bearing_kpa")
    area = load_per_column / soil
    calculated = footing_area(load_per_column, soil)
    footing: dict[str, Any] = {
        **calculated,
        "required_area_m2": calculated["area_m2"],
        "soil_bearing_kpa": soil,
        "load_per_column_kn": round(load_per_column, 3),
        "source_status": "derived_preliminary",
        "soil_test_required": bool(profile.get("soil_test_required", True)),
    }
    if "foundation_policy" in inputs:
        footing["required_area_exact_m2"] = area
        footing["width_m"] = math.ceil(math.sqrt(max(area, footing["required_area_m2"]))*1000)/1000
    foundation_quantity: dict[str, Any] = {}
    if "foundation_policy" in inputs:
        source_footings = inputs["architecture_geometry"]["ancillary_geometry"]["footings"]
        volume = 0.0
        for source in source_footings:
            width = _positive_float(source.get("width_m"), f"footing.{source['id']}.width_m")
            length = _positive_float(source.get("length_m"), f"footing.{source['id']}.length_m")
            depth = _positive_float(source.get("depth_m"), f"footing.{source['id']}.depth_m")
            if source.get("bearing_capacity_kpa") != soil or width*length < area:
                raise StructuralCalculationEvidenceError(f"Footing {source['id']} geometry/bearing does not reconcile to civil basis.")
            volume += width*length*depth
        foundation_quantity["foundation_concrete_volume_m3"] = round(volume, 6)

    return {
        "dead_load_components_kn_m2": components,
        **foundation_quantity,
        **grade_beam_bearing,
        **slab_replacement,
        "total_dead_load_kn_m2": round(total_dead_per_area, 3),
        "slab_dead_load_kn_m2": round(components["slab"], 2),
        "room_loads": expected_rooms,
        "room_live_loads": [
            {"name": row["name"], "live_load_kn": row["live_load_kn"]}
            for row in expected_rooms
        ],
        "total_live_load_kn": round(base_live, 2),
        "total_dead_load_kn": round(total_dead, 2),
        "additional_dead_load_kn": round(additional, 3),
        "load_combinations": {
            "strength_dead_only_kn": round(dead_only_total, 3),
            "strength_dead_live_kn": round(dead_live_total, 3),
        },
        "floor_load_combination_kn": round(dead_live_total, 2),
        "column_basis": {
            "column_count": column_count,
            "load_per_column_kn": round(load_per_column, 3),
            "method": _required_text(
                profile.get("column_count_method"), "profile.column_count_method"
            ),
            "source_status": "derived_preliminary",
            **column_source,
        },
        "footing": footing,
        "materials": {
            "structural_system": _required_text(
                profile.get("structural_system"), "profile.structural_system"
            ),
            "concrete_grade_ksc": _positive_float(
                profile.get("concrete_grade_ksc"), "profile.concrete_grade_ksc"
            ),
            "steel_grade": _required_text(
                profile.get("steel_grade"), "profile.steel_grade"
            ),
        },
        "seismic_design": deepcopy(
            _required_mapping(inputs.get("seismic_design"), "seismic_design")
        ),
    }


def _normalise_room_basis(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise StructuralCalculationEvidenceError(
            "Structural calculation authority must provide room_loads."
        )
    rooms: list[dict[str, Any]] = []
    ids: set[str] = set()
    for index, raw in enumerate(value, start=1):
        row = _required_mapping(raw, f"room_loads[{index}]")
        room_id = _required_text(row.get("room_id"), f"room_loads[{index}].room_id")
        if room_id in ids:
            raise StructuralCalculationEvidenceError(
                f"Duplicate structural room_id {room_id!r}."
            )
        ids.add(room_id)
        rooms.append(
            {
                "room_id": room_id,
                "name": _required_text(row.get("name"), f"{room_id}.name"),
                "room_type": _required_text(
                    row.get("room_type"), f"{room_id}.room_type"
                ),
                "floor_number": _positive_int(
                    row.get("floor_number"), f"{room_id}.floor_number"
                ),
                "area_m2": round(
                    _positive_float(row.get("area_m2"), f"{room_id}.area_m2"), 3
                ),
                "source_status": _required_text(
                    row.get("source_status"), f"{room_id}.source_status"
                ),
            }
        )
    return rooms


def _verify_runtime_rooms(
    room_basis: list[dict[str, Any]], runtime_snapshot: dict[str, Any]
) -> None:
    raw_rooms = runtime_snapshot.get("rooms")
    if not isinstance(raw_rooms, list) or not raw_rooms:
        return
    runtime_by_id = {
        str(room.get("id")): room
        for room in raw_rooms
        if isinstance(room, dict) and room.get("id")
    }
    for room in room_basis:
        source = runtime_by_id.get(room["room_id"])
        if source is None:
            raise StructuralCalculationEvidenceError(
                f"Structural room {room['room_id']!r} is absent from frozen Brief."
            )
        source_type = str(source.get("type") or source.get("room_type") or "")
        if source_type and source_type != room["room_type"]:
            raise StructuralCalculationEvidenceError(
                f"Structural room {room['room_id']!r} type does not match frozen Brief."
            )
        source_area = _runtime_room_area(source)
        if source_area is not None and not math.isclose(
            source_area, room["area_m2"], rel_tol=0.0, abs_tol=0.01
        ):
            raise StructuralCalculationEvidenceError(
                f"Structural room {room['room_id']!r} area does not match frozen Brief."
            )


def _runtime_room_area(room: dict[str, Any]) -> float | None:
    for key in ("area_m2", "area_sqm"):
        value = room.get(key)
        if isinstance(value, (int, float)) and float(value) > 0:
            return round(float(value), 3)
    width = room.get("width") or room.get("width_m")
    length = room.get("length") or room.get("length_m")
    if isinstance(width, (int, float)) and isinstance(length, (int, float)):
        area = float(width) * float(length)
        return round(area, 3) if area > 0 else None
    return None


def _verify_frozen_profile(
    profile: dict[str, Any], runtime_snapshot: dict[str, Any]
) -> None:
    standard_profile = runtime_snapshot.get("standard_profile")
    rules = standard_profile.get("rules") if isinstance(standard_profile, dict) else None
    if not isinstance(rules, dict) or not isinstance(rules.get("structural"), dict):
        return
    expected = resolve_structural_profile(runtime_snapshot)
    if profile.get("profile_hash") != expected.get("profile_hash"):
        raise StructuralCalculationEvidenceError(
            "Structural calculation profile does not match the frozen StandardProfile."
        )


def _verify_profile_hash(profile: dict[str, Any]) -> None:
    stable = deepcopy(profile)
    actual = stable.pop("profile_hash", None)
    if not actual or actual != _hash_payload(stable):
        raise StructuralCalculationEvidenceError(
            "Structural calculation profile hash is invalid."
        )


def _normalise_seismic_design(
    value: Any, runtime_snapshot: dict[str, Any]
) -> dict[str, Any]:
    result = deepcopy(value) if isinstance(value, dict) else {"status": "NEEDS_SITE_DATA"}
    civil = runtime_snapshot.get("civil")
    source = civil.get("seismic") if isinstance(civil, dict) else None
    if isinstance(source, dict):
        if result != source:
            raise StructuralCalculationEvidenceError(
                "Seismic design does not match the frozen Brief input."
            )
    elif result != {"status": "NEEDS_SITE_DATA"}:
        raise StructuralCalculationEvidenceError(
            "Seismic values require explicit frozen site data."
        )
    return result


def _assert_structural_matches(
    actual: dict[str, Any], expected: dict[str, Any]
) -> None:
    errors: list[str] = []
    _collect_output_mismatches(actual, expected, errors)
    if errors:
        raise StructuralCalculationEvidenceError("; ".join(errors))


def _collect_output_mismatches(
    actual: dict[str, Any], expected: dict[str, Any], errors: list[str]
) -> None:
    for key, expected_value in expected.items():
        if key not in actual:
            errors.append(f"{key} is missing")
            continue
        _compare_value(actual[key], expected_value, key, errors)


def _compare_value(actual: Any, expected: Any, path: str, errors: list[str]) -> None:
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            errors.append(f"{path} is not a mapping")
            return
        for key, value in expected.items():
            if key not in actual:
                errors.append(f"{path}.{key} is missing")
            else:
                _compare_value(actual[key], value, f"{path}.{key}", errors)
        return
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            errors.append(f"{path} length does not reconcile")
            return
        for index, value in enumerate(expected):
            _compare_value(actual[index], value, f"{path}[{index}]", errors)
        return
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            number = float(actual)
        except (TypeError, ValueError):
            errors.append(f"{path} is not numeric")
            return
        if not math.isclose(number, float(expected), rel_tol=0.0, abs_tol=0.011):
            errors.append(f"{path} does not reconcile")
        return
    if actual != expected:
        errors.append(f"{path} does not reconcile")


def _mapping_float(value: Any, key: str, label: str) -> float:
    if not isinstance(value, dict):
        return 0.0
    return _nonnegative_float(value.get(key, 0.0), label)


def _required_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise StructuralCalculationEvidenceError(f"{label} must be a mapping.")
    return deepcopy(value)


def _required_text(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise StructuralCalculationEvidenceError(f"{label} is required.")
    return text


def _positive_float(value: Any, label: str) -> float:
    number = _nonnegative_float(value, label)
    if number <= 0:
        raise StructuralCalculationEvidenceError(f"{label} must be positive.")
    return number


def _nonnegative_float(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise StructuralCalculationEvidenceError(f"{label} must be numeric.") from exc
    if not math.isfinite(number) or number < 0:
        raise StructuralCalculationEvidenceError(
            f"{label} must be a finite non-negative number."
        )
    return number


def _positive_int(value: Any, label: str) -> int:
    number = _positive_float(value, label)
    integer = int(number)
    if not math.isclose(number, integer, rel_tol=0.0, abs_tol=1e-9):
        raise StructuralCalculationEvidenceError(f"{label} must be an integer.")
    return integer


def _hash_payload(payload: dict[str, Any]) -> str:
    stable = deepcopy(payload)
    stable.pop("manifest_hash", None)
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
