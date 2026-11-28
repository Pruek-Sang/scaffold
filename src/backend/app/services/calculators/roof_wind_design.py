"""DPT 1311-50 simple-method velocity pressure and declared zoned loads.

Reference: clauses 2.2-2.4, table 2-2 and eqs 2-4 to 2-6.
Caller must establish the site, exposure, coefficient applicability and
complete directional combinations. This does not infer roof coefficients
from a footprint or certify a wind design.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from app.services.calculators.roof_normal_pressure_transfer import (
    INSET_SCHEMA,
    ZONE_SCHEMA,
    pressure_case_names,
)

IMPORTANCE_ULS = {"low": 0.8, "normal": 1.0, "high": 1.15, "very_high": 1.15}


def _positive(value: Any, name: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"ROOF_WIND_DESIGN: positive finite {name} required")
    return float(value)


def _reference(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"ROOF_WIND_DESIGN: explicit {name} required")
    return value.strip()


def dpt_reference_pressure(*, v50_m_s: float, typhoon_factor: float, importance: str,
                           limit_state: str, terrain: str, z_m: float,
                           building_height_m: float, upstream_fetch_m: float,
                           topography_pressure_multiplier: float) -> dict[str, Any]:
    """Pressure including importance, exposure and explicit topographic factor.

    Only simple-method terrain A/B, height <= 80 m. The external/underside
    combined pressure/gust coefficients must be applied separately.
    """
    v = _positive(v50_m_s, "reference speed")
    tf = _positive(typhoon_factor, "typhoon factor")
    h = _positive(building_height_m, "building height")
    z = _positive(z_m, "reference height")
    topo = _positive(topography_pressure_multiplier, "topographic pressure multiplier")
    if (h > 80 or z > h or tf < 1 or topo < 1 or importance not in IMPORTANCE_ULS
            or limit_state not in ("ULS", "SLS") or terrain not in ("A", "B")
            or type(upstream_fetch_m) not in (int, float)
            or not math.isfinite(upstream_fetch_m) or upstream_fetch_m < 0):
        raise ValueError("ROOF_WIND_DESIGN: outside supported simple-method domain")
    if terrain == "B" and (upstream_fetch_m < max(1000., 10*h) or tf*v <= 25.):
        raise ValueError("ROOF_WIND_DESIGN: terrain B not applicable under clause 2.4.1")
    speed = v*tf if limit_state == "ULS" else v
    iw = IMPORTANCE_ULS[importance] if limit_state == "ULS" else 0.75
    ce = max(0.9, (z/10.)**0.2) if terrain == "A" else max(0.7, 0.7*(z/12.)**0.3)
    q = 0.5*1.25*speed**2/1000.
    effective = q*iw*ce*topo
    if not math.isfinite(effective):
        raise ValueError("ROOF_WIND_DESIGN: pressure outside finite range")
    return {"scope": "declared_dpt_1311_50_simple_method_reference_pressure",
            "limit_state": limit_state, "reference_speed_m_s": speed, "q_kn_m2": q,
            "importance_factor": iw, "exposure_factor": ce,
            "topography_pressure_multiplier": topo, "effective_q_kn_m2": effective}


def dpt_gable_internal_pressure_components(
    geometry: dict[str, Any], site: dict[str, Any], *, ground_elevation_mm: float,
) -> dict[str, Any]:
    """Calculate DPT 2.2.3/2.5.2/2.6.2 subcases on the upper interior plan.

    Above-wall and outside projections keep their own underside conditions.
    The closed and large-opening cases are conditional comparisons for an
    upper cavity connected to the inside of the roof. They neither choose
    the actual enclosure state nor supply any external pressure component.
    """
    import numpy as np

    from app.services.calculators.roof_wind_geometry_domain import upper_roof_pressure_regions

    roof = geometry["roof_geometry"]
    eave = (roof["eave_elevation_mm"]-ground_elevation_mm)/1000
    ridge = (roof["ridge_elevation_mm"]-ground_elevation_mm)/1000
    if not 0. < eave < ridge or not math.isclose(site["building_height_m"], ridge, rel_tol=0., abs_tol=1e-8):
        raise ValueError("ROOF_WIND_DESIGN: actual gable elevations and declared ground/height must align")
    height = max(6., (eave+ridge)/2)
    topology = upper_roof_pressure_regions(geometry)
    interior = [row for row in topology["regions"] if row["underside_region"] == "inside_upper_wall"]
    rows = {}
    for limit_state in ("ULS", "SLS"):
        q = dpt_reference_pressure(**site, z_m=height, limit_state=limit_state)["effective_q_kn_m2"]
        for envelope, coefficients in (
            ("closed_storm_capable_openings_case_2", (-.45, .30)),
            ("large_opening_case_3", (-.70, .70)),
        ):
            by_sign = {}
            for label, coefficient in zip(("negative", "positive"), coefficients, strict=True):
                pressure = q * 2. * coefficient
                resultant = np.zeros(6)
                for zone in interior:
                    force = pressure * zone["sloping_area_m2"] * np.asarray(zone["outward_normal"])
                    moment = np.cross(np.asarray(zone["centroid_mm"]) / 1000., force)
                    resultant += np.r_[force, moment]
                by_sign[label] = {"cpi": coefficient, "outward_pressure_kn_m2": pressure,
                                  "resultant_about_model_origin_kn_knm": resultant.tolist()}
            rows[f"{limit_state}_{envelope}"] = {"q_times_ce_iw_kn_m2": q, "cgi": 2., "signs": by_sign}
    return {
        "schema": "scaffold.roof_dpt_conditional_internal_pressure/1",
        "reference": "DPT 1311-50 §§2.2.3, 2.5.2 and 2.6.2, Figure B.1 note 6 reference height for comparison",
        "assumed_connected_upper_roof_cavity": True, "reference_height_m": height,
        "assumed_grade_mm": ground_elevation_mm,
        "site": dict(site), "topology": topology,
        "interior_zone_ids": [row["zone_id"] for row in interior],
        "conditional_cases": rows, "external_pressures": None, "load_basis_qualified": False,
    }


def compile_declared_wind_cases(template: dict[str, Any], *, site_ref: str,
                                coefficient_domain_ref: str, site: dict[str, Any],
                                cases: dict[str, Any]) -> dict[str, Any]:
    """Compile explicit signed Cp*Cg zones into the existing load-transfer schema.

    Geometry partition and attachment completeness are checked by the ordinary
    physical solver. No fallback coefficients; distinct ULS/SLS load cases.
    The result does not attest the references or classify load combinations.
    """
    site_ref = _reference(site_ref, "site basis")
    coefficient_domain_ref = _reference(coefficient_domain_ref, "coefficient domain")
    if template.get("schema") not in (INSET_SCHEMA, ZONE_SCHEMA):
        raise ValueError("ROOF_WIND_DESIGN: actual zoned attachment geometry required")
    if not isinstance(cases, dict) or not cases:
        raise ValueError("ROOF_WIND_DESIGN: explicit wind case inventory required")
    result = deepcopy(template)
    result["transfer_basis_ref"] = ("DPT 1311-50 cl 2.2-2.4; declared site: "+site_ref
                                    +"; coefficients: "+coefficient_domain_ref)
    result["cases"] = {}
    classifications = set()
    for name, case in cases.items():
        if not isinstance(case, dict) or set(case) != {"limit_state", "basis_ref", "pressure_zones"}:
            raise ValueError("ROOF_WIND_DESIGN: complete wind case required")
        state = case["limit_state"]
        classifications.add(state)
        zone_rows = {}
        for zid, zone in case["pressure_zones"].items():
            fields = {"face_id", "projected_bounds_mm", "basis_ref", "z_external_m",
                      "z_opposite_m", "c_external", "c_opposite"}
            if not isinstance(zone, dict) or set(zone) != fields:
                raise ValueError("ROOF_WIND_DESIGN: explicit two-surface zone required")
            row = {k: deepcopy(zone[k]) for k in
                   ("face_id", "projected_bounds_mm", "basis_ref", "c_external", "c_opposite")}
            for side in ("external", "opposite"):
                row[f"q_{side}_kn_m2"] = dpt_reference_pressure(
                    **site, limit_state=state, z_m=zone[f"z_{side}_m"])["effective_q_kn_m2"]
            zone_rows[zid] = row
        result["cases"][name] = {"basis_ref": _reference(case["basis_ref"], "case basis"),
                                 "pressure_zones": zone_rows}
    if classifications != {"ULS", "SLS"}:
        raise ValueError("ROOF_WIND_DESIGN: both strength and serviceability cases required")
    pressure_case_names(result)
    return result
