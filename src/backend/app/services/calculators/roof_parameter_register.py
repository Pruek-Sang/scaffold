"""Report the input policy and the parameters of the frozen roof calculation."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_normal_pressure_transfer import NET_INSET_SCHEMA, pressure_case_names
from app.services.calculators.roof_wind_profile import THAI_WIND_BASIS_SCHEMAS, WIND_BASIS_SCHEMA

KEY = "roof_parameter_register"
SCHEMA = "scaffold.roof_parameter_register/1"
WIND_TRACE_SCHEMA = "scaffold.roof_parameter_register/2"

_WIND_SITE_VALUES = {
    "v50_m_s": ("50-year reference wind speed", "m/s"),
    "typhoon_factor": ("Typhoon factor", "1"),
    "importance": ("Wind importance category", "category"),
    "terrain": ("Wind terrain", "category"),
    "building_height_m": ("Wind basis building height", "m"),
    "upstream_fetch_m": ("Upstream fetch", "m"),
    "topography_pressure_multiplier": ("Topographic pressure multiplier", "1"),
}

_MATERIALS = {
    "steel_grade": ("RHS steel grade", "grade"),
    "shaft_plate_grade": ("Shaft and plate grade", "grade"),
    "steel_E_mpa": ("Steel elastic modulus", "MPa"),
    "steel_nu": ("Steel Poisson ratio", "1"),
    "steel_density_kg_m3": ("Steel density", "kg/m3"),
    "concrete_grade": ("Concrete grade", "grade"),
    "concrete_fck_mpa": ("Concrete cylinder strength", "MPa"),
    "concrete_E_mpa": ("Concrete comparison modulus", "MPa"),
    "reinforcement_grade": ("Reinforcement grade", "grade"),
    "reinforcement_fy_min_mpa": ("Reinforcement minimum yield strength", "MPa"),
    "reinforcement_fu_min_mpa": ("Reinforcement minimum tensile strength", "MPa"),
    "reinforcement_E_mpa": ("Reinforcement elastic modulus", "MPa"),
}

_REPORTABLE_WIND_INPUTS = (
    ("value_kn_m2", "Reference wind pressure", "kN/m2", "source"),
    ("exposure", "Wind exposure", "category", "exposure_source"),
    ("ground_elevation_mm", "Ground elevation", "mm", "ground_source"),
    ("height_m", "Roof height above ground", "m", ""),
)
_FRAME_MATERIALS = {
    "material": ("Member steel grade", "grade"),
    "E_mpa": ("Member elastic modulus", "MPa"),
    "nu": ("Member Poisson ratio", "1"),
    "density_kn_m3": ("Member unit weight", "kN/m3"),
}
_WIND_ZONE_VALUES = {
    "c_external": ("External pressure coefficient", "1"),
    "c_opposite": ("Opposite face pressure coefficient", "1"),
    "z_external_m": ("External reference height", "m"),
    "z_opposite_m": ("Opposite reference height", "m"),
}
_SHAFT_VALUES = {
    "diameter_mm": ("Shaft diameter", "mm"),
    "E_mpa": ("Shaft elastic modulus", "MPa"),
    "nu": ("Shaft Poisson ratio", "1"),
    "density_kn_m3": ("Shaft unit weight", "kN/m3"),
    "lower_weld_position_allowance_mm": ("Lower weld position allowance", "mm"),
}
_WELD_VALUES = {
    "throat_mm": ("Weld throat", "mm"),
    "weaker_part_fu_mpa": ("Weaker parent tensile strength", "MPa"),
    "beta_w": ("Weld correlation factor", "1"),
    "gamma_m2": ("Weld resistance factor", "1"),
}


def _row(
    parameter: str, value: Any, unit: str, origin: str, method: str, use: str, state: str, source_field: str,
) -> dict[str, Any]:
    return {
        "parameter": parameter,
        "value": value,
        "unit": unit,
        "origin": origin,
        "method": method,
        "use": use,
        "state": state,
        "source_field": source_field,
    }


def _policy_rows(policy: Mapping[str, Any]) -> list[dict[str, Any]]:
    profile = f"{policy['profile_id']} v{policy['profile_version']}"
    rows = []
    for key, (label, unit) in _MATERIALS.items():
        method = f"{profile} / TIS 24-2559 Table 7" if key in (
            "reinforcement_grade", "reinforcement_fy_min_mpa", "reinforcement_fu_min_mpa",
        ) else profile
        rows.append(_row(label, policy["material_defaults"][key], unit, "Locked default",
                         method, "Material selection policy", "Policy", f"material_defaults.{key}"))
    for key, value in sorted(policy["gravity_defaults_kn_m2"].items()):
        rows.append(_row(key.replace("_", " ").title(), value, "kN/m2", "Locked default",
                         profile, "Roof gravity input policy", "Policy", f"gravity_defaults_kn_m2.{key}"))
    for key, value in sorted(policy["method_defaults"].items()):
        rows.append(_row(key, value, "1", "Locked default", profile,
                         "Applicable method input policy", "Policy", f"method_defaults.{key}"))
    wind = policy["wind_reference"]
    for key, label, unit, origin_key in _REPORTABLE_WIND_INPUTS:
        value = wind[key]
        declared_origin = wind.get(origin_key)
        origin = {
            "user": "User input",
            "declared": "Declared input",
            "DEFAULT_ASSUMPTION": "Selected assumption",
            "EXPOSURE_DEFAULT": "Exposure default",
        }.get(declared_origin, "Declared input") if isinstance(declared_origin, str) else (
            "Declared input" if origin_key else "Calculated"
        )
        rows.append(_row(label, value, unit, origin if value is not None else "Unresolved",
                         profile, "Main-structure reference intake", "Reference only", f"wind_reference.{key}"))
    return rows


def _member_material_rows(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    groups: dict[tuple[Any, ...], list[str]] = {}
    for member in raw.get("members", []):
        section = member["section"]
        group = (
            section.get("profile_id", section["kind"]),
            member.get("material_basis_ref", raw.get("basis_ref", "Frozen frame declaration")),
            *(member[key] for key in _FRAME_MATERIALS),
        )
        groups.setdefault(group, []).append(member["member_id"])
    rows = []
    for (profile, method, *values), members in sorted(groups.items()):
        for (key, (label, unit)), value in zip(_FRAME_MATERIALS.items(), values, strict=True):
            row = _row(label, value, unit, "Frame input", method, f"{profile} ({len(members)} members)",
                       "Analysis input", f"members.{key}")
            rows.append({**row, "member_ids": sorted(members)})
    return rows


def _wind_zone_rows(basis: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for case, details in sorted(basis.get("cases", {}).items()):
        zones = details.get("pressure_zones", {}) if isinstance(details, Mapping) else {}
        grouped: dict[tuple[str, str, float], list[str]] = {}
        for zone_id, zone in sorted(zones.items()):
            for key in _WIND_ZONE_VALUES.keys() & zone.keys():
                grouped.setdefault((key, zone["basis_ref"], zone[key]), []).append(zone_id)
        for (key, method, value), zone_ids in sorted(grouped.items()):
            label, unit = _WIND_ZONE_VALUES[key]
            rows.append({
                **_row(label, value, unit, "Frame input", method, f"{case} ({len(zone_ids)} zones)",
                       basis["basis_kind"], f"roof_normal_pressure_transfer.wind_design_basis.cases.{case}.{key}"),
                "zone_ids": zone_ids,
            })
    return rows


def _wind_trace(pressure: dict[str, Any]) -> dict[str, Any]:
    from app.services.calculators.civil import ec1_net_surface_pressure

    pressure_case_names(pressure)
    basis = pressure["wind_design_basis"]
    net = pressure["schema"] == NET_INSET_SCHEMA
    cases = {}
    for case, detail in sorted(basis["cases"].items()):
        zones = {}
        for zone_id, declared in sorted(detail["pressure_zones"].items()):
            applied = pressure["cases"][case]["pressure_zones"][zone_id]
            fields = {"outward_kn_m2": applied["outward_kn_m2"]} if net else {
                "q_external_kn_m2": applied["q_external_kn_m2"],
                "q_opposite_kn_m2": applied["q_opposite_kn_m2"],
                "outward_kn_m2": ec1_net_surface_pressure(
                    applied["q_external_kn_m2"], applied["c_external"],
                    applied["q_opposite_kn_m2"], applied["c_opposite"],
                ),
            }
            zones[zone_id] = {
                **declared,
                "projected_bounds_mm": list(declared["projected_bounds_mm"]),
                **fields,
            }
        cases[case] = {
            "limit_state": detail["limit_state"], "basis_ref": detail["basis_ref"], "zones": zones,
            **({"wind_from_model_deg": detail["wind_from_model_deg"]} if net else {}),
        }
    return {
        "source_sha256": digest(pressure),
        "basis_kind": basis["basis_kind"],
        "site_ref": basis["site_ref"],
        "coefficient_domain_ref": basis["coefficient_domain_ref"],
        "cases": cases,
        **({"pressure_level": basis["pressure_level"]} if net else {}),
    }


def _declared_rows(
    data: Mapping[str, Any],
    fields: Mapping[str, tuple[str, str]],
    method: str,
    use: str,
    source_field: str,
) -> list[dict[str, Any]]:
    return [
        _row(label, data[key], unit, "Frame input", method, use, "Analysis input", f"{source_field}.{key}")
        for key, (label, unit) in fields.items()
        if key in data
    ]


def _support_rows(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for support in sorted(raw.get("supports", []), key=lambda support: support["bearing_id"]):
        identity = support["bearing_id"]
        link = support.get("bearing_link")
        if not isinstance(link, Mapping):
            continue
        source = f"supports.{identity}.bearing_link"
        rows.extend(_declared_rows(link, _SHAFT_VALUES, link["basis_ref"], f"Bearing {identity}", source))
        stability = link.get("stability_basis", {})
        rows.extend(_declared_rows(
            stability, {"effective_length_mm": ("Conditional shaft effective length", "mm")},
            stability.get("basis_ref", link["basis_ref"]), f"Bearing {identity}", f"{source}.stability_basis",
        ))
        strength = link.get("strength_basis", {})
        strength_method = strength.get("basis_ref", link["basis_ref"])
        rows.extend(_declared_rows(
            strength, {"fy_mpa": ("Conditional shaft yield strength", "MPa")},
            strength_method, f"Bearing {identity}", f"{source}.strength_basis",
        ))
        for interface, weld in sorted(strength.get("welds", {}).items()):
            rows.extend(_declared_rows(weld, _WELD_VALUES, strength_method,
                                       f"{interface.title()} weld / {identity}", f"{source}.strength_basis.welds.{interface}"))
    stack = raw.get("coupled_plate_contacts", {}).get("support_stack", {})
    rows.extend(_declared_rows(stack, {
        "elastic_modulus_mpa": ("Support stack elastic modulus", "MPa"),
        "poisson_ratio": ("Support stack Poisson ratio", "1"),
        "foundation_assumption": ("Base restraint assumption", "model"),
        "unit_weight_kn_m3": ("Support stack unit weight", "kN/m3"),
    }, stack.get("basis_ref", "Frozen frame declaration"), "Column and support stiffness",
        "coupled_plate_contacts.support_stack"))
    if (floor := stack.get("floor_transfer")) is not None:
        for case, actions in sorted(floor["factored_wrenches_by_case"].items()):
            for column, values in sorted(actions.items()):
                field = f"coupled_plate_contacts.support_stack.floor_transfer.{case}.{column}"
                use = f"{case} / bottom of column {column}"
                for label, unit, components in (("Floor forces X, Y, Z", "kN", values[:3]),
                                                 ("Floor moments X, Y, Z", "kN m", values[3:])):
                    rows.append(_row(label, components, unit, "Declared input", floor["basis_ref"], use,
                                     "Factored stack load", field))
    return rows


def _roof_group(raw: Mapping[str, Any], evidence: Mapping[str, Any], *, include_wind_trace: bool) -> dict[str, Any]:
    pressure = raw.get("roof_normal_pressure_transfer", {})
    pressure_basis = pressure.get("transfer_basis_ref", raw.get("basis_ref", "Frozen frame declaration"))
    load_basis = evidence["load_basis"]
    gravity = load_basis["calculation_gravity"] or {}
    case_rows = load_basis["case_classifications"]
    assessment = evidence["engineering_design"]
    rows = _member_material_rows(raw)
    rows.extend(_support_rows(raw))
    shaft_end_fit = evidence.get("shaft_end_fit")
    unresolved = set(load_basis["unresolved"]) | set(assessment["load_basis_unverified"])
    if shaft_end_fit is not None:
        if (shaft_end_fit["schema"] != "scaffold.roof_flat_shaft_end_fit/1"
                or shaft_end_fit["frame_source_sha256"] != evidence["frame_source_sha256"]
                or shaft_end_fit["capacity_approval"] is not False):
            raise ValueError("ROOF_PARAMETER_REGISTER: shaft end fit differs from the frozen frame")
        unresolved.update(shaft_end_fit["unverified"])
        for identity, fit in sorted(shaft_end_fit["items"].items()):
            for key, label, unit in (
                ("nominal_plate_separation_mm", "Shaft seat separation", "mm"),
                ("nominal_axial_clearance_mm", "Shaft axial clearance", "mm"),
                ("initial_axial_clearance_loss_mm_per_mrad", "Shaft tilt sensitivity", "mm/mrad"),
            ):
                rows.append(_row(label, fit[key], unit, "Calculated", "Flat shaft and parallel seats",
                                 fit["node_id"], fit["status"], f"shaft_end_fit.items.{identity}.{key}"))
    for case, value in sorted(pressure.get("projected_vertical_kn_m2_by_case", {}).items()):
        rows.append(_row(case, value, "kN/m2", "Frame input", pressure_basis, "Projected vertical load",
                         "Analysis input", f"roof_normal_pressure_transfer.projected_vertical_kn_m2_by_case.{case}"))
    wind_trace = None
    wind = pressure.get("wind_design_basis", {})
    if not include_wind_trace and pressure.get("schema") == NET_INSET_SCHEMA:
        raise ValueError("ROOF_PARAMETER_REGISTER: restored net wind requires the applied pressure register")
    if include_wind_trace and wind.get("schema") in (WIND_BASIS_SCHEMA, *THAI_WIND_BASIS_SCHEMAS):
        wind_trace = _wind_trace(pressure)
        source = "roof_normal_pressure_transfer.wind_design_basis"
        origin = "Diagnostic input" if wind["basis_kind"] == "synthetic_qa" else "Declared wind input"
        for key, (label, unit) in _WIND_SITE_VALUES.items():
            if key in wind["site"]:
                rows.append(_row(label, wind["site"][key], unit, origin, wind["site_ref"],
                                 "Applied wind pressure", wind["basis_kind"], f"{source}.site.{key}"))
        rows.append(_row("Wind basis ground elevation", wind["ground_elevation_mm"], "mm", origin,
                         wind["site_ref"], "Applied wind pressure height check", wind["basis_kind"],
                         f"{source}.ground_elevation_mm"))
    else:
        rows.extend(_wind_zone_rows(wind))
    for case, factors in sorted(raw["load_combinations"].items()):
        classification = case_rows[case]["classification"]
        method = gravity.get("reference", pressure_basis) if classification == "GRAVITY_CODE_ULS" else pressure_basis
        for name, factor in sorted(factors.items()):
            rows.append(_row(name, factor, "1", "Frame input", method, case, classification,
                             f"load_combinations.{case}.{name}"))
    if gravity.get("status") == "PASS":
        method = gravity["reference"]
        for key, value in sorted(gravity["weight_kn"].items()):
            rows.append(_row(key.replace("_", " ").title(), value, "kN", "Calculated", method,
                             "Gravity equilibrium", "Calculated", f"calculation_gravity.weight_kn.{key}"))
        rows.append(_row("Projected roof area", gravity["projected_area_m2"], "m2", "Calculated", method,
                         "Gravity area loads", "Calculated", "calculation_gravity.projected_area_m2"))
    if (calc_load := load_basis.get("calculated_load_basis")) is not None:
        method = calc_load["standard_ref"]
        rows.extend([
            _row("Preliminary wind load basis", calc_load["method"], "method", "Calculated",
                 method, "Level 2 Preliminary Design (Review PENDING)", calc_load["status"],
                 "calculated_load_basis.method"),
            _row("Wind exposure reference floor", calc_load["reference_pressure_kn_m2"], "kN/m2",
                 f"Selected assumption ({calc_load['exposure']})", method, "Main-structure reference floor",
                 "Applied floor", "calculated_load_basis.reference_pressure_kn_m2"),
            _row("DPT effective velocity pressure (ULS)", round(calc_load["q_dpt_uls_kn_m2"], 6), "kN/m2",
                 "Calculated", calc_load["site_ref"], "ULS roof pressure basis (before Cg)",
                 "Applied ULS", "calculated_load_basis.q_dpt_uls_kn_m2"),
            _row("Gust-inclusive peak pressure q*Ce*Iw*Cg (ULS)", round(calc_load["q_peak_uls_kn_m2"], 6), "kN/m2",
                 "Calculated", method, "ULS peak velocity pressure (Cg=2.0)",
                 "Applied ULS", "calculated_load_basis.q_peak_uls_kn_m2"),
            _row("DPT effective velocity pressure (SLS)", round(calc_load["q_dpt_sls_kn_m2"], 6), "kN/m2",
                 "Calculated", calc_load["site_ref"], "SLS roof pressure basis (before Cg)",
                 "Applied SLS", "calculated_load_basis.q_dpt_sls_kn_m2"),
        ])
    transfer_review = load_basis.get("surface_load_transfer")
    return {
        "frame_source_sha256": evidence["frame_source_sha256"],
        "load_basis_status": load_basis["full_design_status"],
        **({"wind_pressures": wind_trace} if wind_trace is not None else {}),
        **({"surface_load_transfer": {
            "status": transfer_review["status"], "wind_basis_kind": transfer_review["wind_basis_kind"],
            "combination_count": len(transfer_review["combinations"]),
        }} if transfer_review is not None else {}),
        "unresolved": sorted(unresolved),
        "rows": rows,
    }


def build_roof_parameter_register(
    policy: dict[str, Any] | None,
    snapshot: dict[str, Any] | None,
    draft: dict[str, Any] | None,
    *,
    schema: str | None = None,
) -> dict[str, Any] | None:
    """Build display rows from the same sources used or classified by the solver."""
    if schema not in (None, SCHEMA, WIND_TRACE_SCHEMA):
        raise ValueError("ROOF_PARAMETER_REGISTER: unsupported frozen register schema")
    if policy is None and draft is None:
        return None
    policy_section = None
    if policy is not None:
        policy_section = {
            "source_sha256": digest(policy),
            "unresolved": policy["wind_reference"]["unresolved"],
            "rows": _policy_rows(policy),
        }
    roofs = {}
    if draft is not None:
        if snapshot is None or snapshot.get("roof_framing_draft_basis", {}).get("basis_sha256") != draft["framing_basis_sha256"]:
            raise ValueError("ROOF_PARAMETER_REGISTER: draft differs from the frozen framing basis")
        planes = snapshot["ancillary_geometry"]["roof_planes"]
        for plane in sorted(planes, key=lambda plane: str(plane["id"])):
            identity = str(plane["id"])
            raw = plane["properties"]["frame_analysis"]
            evidence = draft["roofs"][identity]
            if digest(raw) != evidence["frame_source_sha256"]:
                raise ValueError("ROOF_PARAMETER_REGISTER: frame declaration differs from the draft calculation")
            roofs[identity] = _roof_group(raw, evidence, include_wind_trace=schema != SCHEMA)
        if roofs.keys() != draft["roofs"].keys():
            raise ValueError("ROOF_PARAMETER_REGISTER: draft roof inventory differs from the snapshot")
    version = WIND_TRACE_SCHEMA if any("wind_pressures" in roof for roof in roofs.values()) else SCHEMA
    return {"schema": version, "policy": policy_section, "roofs": roofs}
