"""Carry externally determined main-frame roof pressures without rescaling."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from app.services.calculators.roof_normal_pressure_transfer import NET_INSET_SCHEMA

NET_WIND_BASIS_SCHEMA = "scaffold.roof_declared_wind_basis/3"
PRESSURE_LEVEL = "unfactored_main_frame_equivalent_static"
NET_DECLARATION_FIELDS = {
    "site_ref", "coefficient_domain_ref", "ground_elevation_mm", "site", "cases", "pressure_level",
}


def compile_net_pressure_source(source: dict[str, Any], declaration: dict[str, Any]) -> dict[str, Any]:
    """Retain each signed pressure field in kN/m² of actual sloping surface.

    Azimuth is the wind-from direction in model XY, measured CCW from +X.
    Each case is one equivalent static field. The source must independently
    establish its applicability and how the fields were derived.
    """
    if (declaration.get("pressure_level") != PRESSURE_LEVEL
            or any(not isinstance(declaration[key], str) or not declaration[key].strip()
                   for key in ("site_ref", "coefficient_domain_ref"))):
        raise ValueError("ROOF_WIND_PROFILE: unfactored external pressure level and sources required")
    site = declaration["site"]
    if not isinstance(site, dict) or set(site) != {"building_height_m"}:
        raise ValueError("ROOF_WIND_PROFILE: external pressure basis requires its declared building height")
    height = site["building_height_m"]
    if type(height) not in (float, int) or not math.isfinite(height) or height <= 0.:
        raise ValueError("ROOF_WIND_PROFILE: positive finite external pressure basis building height required")
    cases = declaration["cases"]
    if not isinstance(cases, dict) or not cases:
        raise ValueError("ROOF_WIND_PROFILE: explicit external pressure scenarios required")
    fields = {"limit_state", "basis_ref", "wind_from_model_deg", "pressure_zones"}
    compiled = {}
    for name, row in cases.items():
        if not isinstance(row, dict) or set(row) != fields or row["limit_state"] not in ("ULS", "SLS"):
            raise ValueError("ROOF_WIND_PROFILE: signed pressure scenario requires limit state, direction and basis")
        angle = row["wind_from_model_deg"]
        if type(angle) not in (float, int) or not 0. <= angle < 360.:
            raise ValueError("ROOF_WIND_PROFILE: wind-from direction must be in [0, 360) model degrees")
        compiled[name] = {"basis_ref": row["basis_ref"], "pressure_zones": deepcopy(row["pressure_zones"])}
    return {
        **source,
        "schema": NET_INSET_SCHEMA,
        "transfer_basis_ref": f"Declared main-frame net field; site: {declaration['site_ref']}; "
                              f"pressure domain: {declaration['coefficient_domain_ref']}",
        "cases": compiled,
    }
