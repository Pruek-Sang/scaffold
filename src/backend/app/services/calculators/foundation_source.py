"""Explicit, versioned NEW-run foundation source coordination; never a legacy migration."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any


FOUNDATION_RULE = "SCAFFOLD-NEW-RUN-PRELIMINARY-FOUNDATION/1"
SUPPORT_METHOD = "unique_foundation_support_columns"
STORAGE_STEP_M = 0.001
GRADE_BEAM_PAD_STEP_M = 0.05
# Coordination assumption only. The founding depth needs a soil report and an engineer.
FOOTING_TOP_BELOW_SLAB_M = 0.50
# Smallest pedestal between a footing and its column. A new Run records its own designed size on the footing.
PEDESTAL_MIN_SIZE_M = 0.25


def foundation_top_level_m(
    row: dict[str, Any], *, ground_elevation_m: float, slab_thickness_m: float,
) -> tuple[float, bool]:
    """Return one top level for the 3D scene, IFC and sections, and whether it is assumed."""
    source = row.get("top_z_m")
    if source is not None:
        level = float(source)
        if not math.isfinite(level):
            raise ValueError(f"FOUNDATION_SOURCE: {row.get('footing_code') or row.get('id')}.top_z_m")
        # A level set by the Run from its own grade beams is as unconfirmed as the default one.
        return level, row.get("top_level_status") == "ASSUMED"
    return ground_elevation_m - slab_thickness_m - FOOTING_TOP_BELOW_SLAB_M, True


def pedestal_size_m(row: dict[str, Any], column: dict[str, Any], width_m: float, depth_m: float) -> tuple[float, float]:
    """Plan size of the pedestal under one column, from the design where the Run has one."""
    label = str(column.get("column_label") or column.get("label") or "")
    for post in row.get("pedestals") or ():
        if post["column_label"] == label:
            return float(post["side_m"]), float(post["side_m"])
    return max(width_m, PEDESTAL_MIN_SIZE_M), max(depth_m, PEDESTAL_MIN_SIZE_M)


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(f"NEEDS_ENGINEER_INPUT: FOUNDATION_SOURCE: {detail}")


def _number(row: dict[str, Any], field: str, *, positive: bool = True) -> float:
    value = row.get(field)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and (not positive or value > 0):
        return float(value)
    raise ValueError(f"NEEDS_ENGINEER_INPUT: FOUNDATION_SOURCE: {row.get('id')}.{field}")


def foundation_support_basis(geometry: dict[str, Any], policy: str) -> dict[str, Any]:
    """Resolve actual isolated support identities; reject unsupported topology rather than estimate."""
    _require(policy == FOUNDATION_RULE, "unsupported new-run policy")
    ancillary = geometry.get("ancillary_geometry")
    if not isinstance(ancillary, dict):
        raise ValueError("NEEDS_ENGINEER_INPUT: FOUNDATION_SOURCE: missing ancillary geometry")
    columns, footings = ancillary.get("columns"), ancillary.get("footings")
    if not isinstance(columns, list) or not columns:
        raise ValueError("NEEDS_ENGINEER_INPUT: FOUNDATION_SOURCE: missing source columns")
    if not isinstance(footings, list) or not footings:
        raise ValueError("NEEDS_ENGINEER_INPUT: FOUNDATION_SOURCE: missing source footings")
    _require(all(isinstance(row, dict) and row.get("id") for row in columns+footings), "missing source identities")
    columns_by_id = {str(row["id"]): row for row in columns}
    _require(len(columns_by_id) == len(columns), "duplicate column identities")
    _require(len({row["id"] for row in footings}) == len(footings), "duplicate footing identities")
    support_ids = []
    for row in footings:
        identity = str(row.get("column_id") or "")
        _require(row.get("footing_type") == "isolated" and not row.get("wall_segment_id"),
                 f"{row['id']}: only isolated column support is covered by this preliminary policy")
        _require(identity in columns_by_id, f"{row['id']}: missing support column {identity}")
        _require(identity not in support_ids, f"{row['id']}: duplicate support column {identity}")
        column = columns_by_id[identity]
        for source in (row, column):
            _number(source, "x_m", positive=False)
            _number(source, "y_m", positive=False)
        for field in ("width_m", "length_m", "depth_m"):
            _number(row, field)
        for field in ("section_width_m", "section_depth_m"):
            _number(column, field)
        support_ids.append(identity)
    return {"source_column_ids": sorted(support_ids), "source_footing_ids": sorted(str(f["id"]) for f in footings),
            "column_count": len(support_ids), "method": SUPPORT_METHOD, "source_status": "derived_preliminary"}


def align_preliminary_foundations(
    geometry: dict[str, Any], civil: dict[str, Any], policy: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resize only an unlocked AI-owned run copy about its unchanged support center."""
    support = foundation_support_basis(geometry, policy)
    _require(civil["column_basis"]["column_count"] == support["column_count"]
             and civil["column_basis"].get("source_column_ids") == support["source_column_ids"],
             "civil support basis differs from source geometry")
    required = max(_number(civil["footing"], "required_area_exact_m2"), _number(civil["footing"], "required_area_m2"))
    soil = _number(civil["footing"], "soil_bearing_kpa")
    required_width = math.ceil(math.sqrt(required)/STORAGE_STEP_M)*STORAGE_STEP_M
    result = deepcopy(geometry)
    columns = {str(c["id"]): c for c in result["ancillary_geometry"]["columns"]}
    changes = []
    for footing in sorted(result["ancillary_geometry"]["footings"], key=lambda f: str(f["id"])):
        column = columns[str(footing["column_id"])]
        original = {key: footing.get(key) for key in ("x_m", "y_m", "width_m", "length_m", "depth_m", "bearing_capacity_kpa")}
        properties = footing.get("properties") or {}
        _require(isinstance(properties, dict), f"{footing['id']}: properties must be a mapping")
        mutable = (footing.get("source") == "ai" and footing.get("status") == "preliminary"
                   and footing.get("design_run_id") is None and not footing.get("catalog_ref")
                   and not any(properties.get(flag) for flag in ("locked", "is_locked", "geometry_locked")))
        if mutable:
            width = round(max(_number(footing, "width_m"), required_width, _number(column, "section_width_m")), 3)
            length = round(max(_number(footing, "length_m"), required_width, _number(column, "section_depth_m")), 3)
            footing.update(width_m=width, length_m=length,
                x_m=round(column["x_m"]-width/2, 4), y_m=round(column["y_m"]-length/2, 4),
                bearing_capacity_kpa=soil)
            footing["properties"] = {**properties, "source_rule": FOUNDATION_RULE,
                "previous_source_rule": properties.get("source_rule"),
                "soil_type": "unverified_profile_assumption", "review_status": "needs_engineer_review",
                "calculation_profile_hash": civil["calculation_profile"]["profile_hash"],
                "required_area_m2": required, "previous_geometry": original}
        _require(footing.get("bearing_capacity_kpa") == soil,
                 f"{footing['id']}: protected bearing differs from selected profile; reconfirmation required")
        _require(footing["width_m"]*footing["length_m"] >= required,
                 f"{footing['id']}: protected footprint below required preliminary area; reconfirmation required")
        _require(footing["x_m"] <= column["x_m"]-column["section_width_m"]/2
                 and footing["x_m"]+footing["width_m"] >= column["x_m"]+column["section_width_m"]/2
                 and footing["y_m"] <= column["y_m"]-column["section_depth_m"]/2
                 and footing["y_m"]+footing["length_m"] >= column["y_m"]+column["section_depth_m"]/2,
                 f"{footing['id']}: source column section not contained")
        changes.append({"footing_id": footing["id"], "column_id": footing["column_id"], "mutable": mutable,
            "before": original, "after": {key: footing.get(key) for key in original},
            "concrete_volume_m3": footing["width_m"]*footing["length_m"]*footing["depth_m"]})
    disclosure = {"source_rule": policy, **support, "soil_bearing_kpa": soil,
        "profile_hash": civil["calculation_profile"]["profile_hash"], "required_area_m2": required,
        "concrete_volume_m3": round(sum(row["concrete_volume_m3"] for row in changes), 6),
        "review_status": "needs_engineer_review", "rows": changes,
        "statement": (f"Preliminary foundation source alignment: {support['column_count']} actual isolated supports; "
                      f"{soil:g} kPa unverified profile/explicit bearing basis; equal gravity-load allocation only; "
                      "footing depth retained, reinforcement/settlement/shear/geotechnical design unresolved; "
                      "soil investigation and engineer review required. See BOQ-CONC for net concrete and price coverage.")}
    return result, disclosure


def realign_preliminary_footings_for_grade_beams(
    geometry: dict[str, Any], disclosure: dict[str, Any],
    *, building_service_kn: float, reactions_by_pad: dict[str, float], concrete_weight_kn_m3: float,
) -> None:
    """Coordinate mutable run copies with the gross concentric service-bearing screen."""
    ancillary = geometry["ancillary_geometry"]
    columns = {row["id"]: row for row in ancillary["columns"]}
    pads = {row["id"]: row for row in ancillary["footings"]}
    base_share_kn = building_service_kn / len(pads)
    soil = disclosure["soil_bearing_kpa"]
    findings = []
    for row in disclosure["rows"]:
        pad = pads[row["footing_id"]]
        column = columns[row["column_id"]]
        if row["mutable"]:
            net_pressure_kpa = soil - concrete_weight_kn_m3 * pad["depth_m"]
            if net_pressure_kpa > 0:
                required_area = (base_share_kn + reactions_by_pad.get(pad["id"], 0.0)) / net_pressure_kpa
                existing_size = max(pad["width_m"], pad["length_m"])
                increments = max(math.sqrt(required_area), existing_size) / GRADE_BEAM_PAD_STEP_M
                width = GRADE_BEAM_PAD_STEP_M * math.ceil(math.nextafter(increments, -math.inf))
                width = round(width, 3)
                x = round(column["x_m"] - width / 2, 4)
                y = round(column["y_m"] - width / 2, 4)
                clashes = [other["id"] for other in pads.values() if other["id"] != pad["id"]
                           and min(x + width, other["x_m"] + other["width_m"]) > max(x, other["x_m"]) + 1e-6
                           and min(y + width, other["y_m"] + other["length_m"]) > max(y, other["y_m"]) + 1e-6]
                if clashes:
                    findings.append({"footing_id": pad["id"], "overlapping_footing_ids": sorted(clashes),
                                     "reason": "RESIZED_ISOLATED_PAD_OVERLAP", "proposed_width_m": width})
                else:
                    pad.update(width_m=width, length_m=width, x_m=x, y_m=y)
                    pad["properties"]["grade_beam_bearing_basis"] = {
                        "required_area_m2": required_area,
                        "service_building_share_kn": base_share_kn,
                        "service_grade_beam_reaction_kn": reactions_by_pad.get(pad["id"], 0.0),
                        "net_allowable_bearing_kpa": net_pressure_kpa,
                        "resize_increment_m": GRADE_BEAM_PAD_STEP_M,
                    }
            else:
                findings.append({"footing_id": pad["id"], "reason": "NO_ALLOWANCE_AFTER_PAD_SELF_WEIGHT"})
        row["after"] = {key: pad.get(key) for key in row["before"]}
        row["concrete_volume_m3"] = pad["width_m"] * pad["length_m"] * pad["depth_m"]
    disclosure["concrete_volume_m3"] = round(sum(row["concrete_volume_m3"] for row in disclosure["rows"]), 6)
    disclosure["grade_beam_coordination_findings"] = findings
    disclosure["statement"] = (
        f"Preliminary foundation bearing at {soil:g} kPa assumed gross allowable pressure. "
        "Equal-share building gravity plus draft grade-beam reactions and pad self-weight. "
        "See BOQ-CONC for net concrete and price coverage. "
        "Soil investigation and engineer review required for actual load distribution, "
        "foundation strength, reinforcement and settlement."
    )
