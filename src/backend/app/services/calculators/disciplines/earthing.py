"""Earthing calculation for the house electrical supply."""
from __future__ import annotations

from typing import Any

from .inputs import _profile_rules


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
