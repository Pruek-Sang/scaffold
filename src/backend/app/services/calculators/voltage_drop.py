"""Steady-load voltage-drop calculation for copper conductors.

The resistance table is referenced at 20 C. The implementation applies
conductor-temperature correction and the AC impedance term before calculating
single-phase or balanced three-phase voltage drop.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from typing import Any

from app.services.calculators.constants import (
    RESISTANCE_TABLE,
    VD_BRANCH_LIMIT_PCT,
)

logger = logging.getLogger("scaffold.calculators.voltage_drop")

COPPER_TEMP_COEFFICIENT_PER_C = 0.00393
DEFAULT_REACTANCE_OHM_PER_KM = 0.08
VOLTAGE_DROP_FORMULA_PROFILE = "schneider-eig-steady-load-rx/1"


def _stable_checksum(payload: dict[Any, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def voltage_drop_formula_manifest() -> dict[str, Any]:
    """Return the immutable formula/table fingerprint included in run lineage."""
    return {
        "voltage_drop_formula_profile": VOLTAGE_DROP_FORMULA_PROFILE,
        "copper_temperature_coefficient_per_c": COPPER_TEMP_COEFFICIENT_PER_C,
        "default_reactance_ohm_per_km": DEFAULT_REACTANCE_OHM_PER_KM,
        "branch_voltage_drop_limit_pct": VD_BRANCH_LIMIT_PCT,
        "resistance_table_checksum": _stable_checksum(RESISTANCE_TABLE),
    }


def resolve_voltage_drop_profile(rules: dict[str, Any] | None) -> dict[str, Any]:
    """Validate the selected formula profile and preserve meaningful zeroes."""
    selected = rules if isinstance(rules, dict) else {}
    formula_profile = str(
        selected.get("voltage_drop_formula_profile")
        or VOLTAGE_DROP_FORMULA_PROFILE
    )
    if formula_profile != VOLTAGE_DROP_FORMULA_PROFILE:
        raise ValueError(
            f"Unsupported voltage_drop_formula_profile={formula_profile!r}; "
            f"implemented profile is {VOLTAGE_DROP_FORMULA_PROFILE!r}"
        )

    raw_temperature = selected.get("conductor_temperature_c")
    conductor_temperature_c = (
        70.0
        if raw_temperature is None or raw_temperature == ""
        else float(raw_temperature)
    )
    raw_reactance = selected.get("voltage_drop_reactance_ohm_per_km")
    reactance_ohm_per_km = (
        DEFAULT_REACTANCE_OHM_PER_KM
        if raw_reactance is None or raw_reactance == ""
        else float(raw_reactance)
    )
    if not math.isfinite(conductor_temperature_c):
        raise ValueError("conductor_temperature_c must be finite")
    if not -50.0 <= conductor_temperature_c <= 250.0:
        raise ValueError(
            "conductor_temperature_c must be between -50 C and 250 C"
        )
    if not math.isfinite(reactance_ohm_per_km):
        raise ValueError("voltage_drop_reactance_ohm_per_km must be finite")
    if reactance_ohm_per_km < 0:
        raise ValueError("voltage_drop_reactance_ohm_per_km must be non-negative")

    return {
        **voltage_drop_formula_manifest(),
        "conductor_temperature_c": conductor_temperature_c,
        "reactance_ohm_per_km": reactance_ohm_per_km,
    }


def calculate_voltage_drop(
    load_current_a: float,
    length_m: float,
    wire_size_mm2: float,
    phases: int = 1,
    system_voltage: float = 220.0,
    *,
    power_factor: float = 1.0,
    reactance_ohm_per_km: float = DEFAULT_REACTANCE_OHM_PER_KM,
    conductor_temperature_c: float = 20.0,
) -> tuple[float, float, bool, float]:
    """Calculate steady-load voltage drop for a branch conductor.

    Single phase:
        dU = 2 * I * (R*cos(phi) + X*sin(phi)) * L

    Balanced three phase:
        dU = sqrt(3) * I * (R*cos(phi) + X*sin(phi)) * L

    R and X are in ohm/km and L is converted from metres to kilometres.
    ``load_current_a`` must be the actual line current for the supplied load.
    """
    finite_inputs = {
        "load_current_a": load_current_a,
        "length_m": length_m,
        "wire_size_mm2": wire_size_mm2,
        "system_voltage": system_voltage,
        "power_factor": power_factor,
        "reactance_ohm_per_km": reactance_ohm_per_km,
        "conductor_temperature_c": conductor_temperature_c,
    }
    for field, value in finite_inputs.items():
        if not math.isfinite(float(value)):
            raise ValueError(f"{field} must be finite")

    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if system_voltage <= 0:
        raise ValueError("System voltage must be positive")
    if phases not in (1, 3):
        raise ValueError("Phases must be 1 or 3")
    if not 0 < power_factor <= 1:
        raise ValueError("Power factor must be in (0, 1]")
    if reactance_ohm_per_km < 0:
        raise ValueError("Reactance must be non-negative")
    if not -50.0 <= conductor_temperature_c <= 250.0:
        raise ValueError("Conductor temperature must be between -50 C and 250 C")

    if wire_size_mm2 not in RESISTANCE_TABLE:
        raise ValueError(
            f"Wire size {wire_size_mm2} mm2 not in resistance table; "
            f"available sizes: {sorted(RESISTANCE_TABLE.keys())}"
        )

    r_20_ohm_per_km = RESISTANCE_TABLE[wire_size_mm2]
    r_operating_ohm_per_km = r_20_ohm_per_km * (
        1.0
        + COPPER_TEMP_COEFFICIENT_PER_C
        * (conductor_temperature_c - 20.0)
    )
    sin_phi = math.sqrt(max(0.0, 1.0 - power_factor * power_factor))
    effective_impedance_ohm_per_km = (
        r_operating_ohm_per_km * power_factor
        + reactance_ohm_per_km * sin_phi
    )
    length_km = length_m / 1000.0

    phase_multiplier = 2.0 if phases == 1 else math.sqrt(3.0)
    vdrop_v = (
        phase_multiplier
        * load_current_a
        * effective_impedance_ohm_per_km
        * length_km
    )
    vdrop_pct = (vdrop_v / system_voltage) * 100.0
    limit_pct = VD_BRANCH_LIMIT_PCT
    within_limit = vdrop_pct <= limit_pct

    logger.debug(
        "VD: profile=%s I=%.2fA L=%.1fm wire=%.1fmm2 PF=%.3f "
        "Rop=%.4f X=%.4f -> %.4fV (%.2f%%) limit=%.1f%% within=%s",
        VOLTAGE_DROP_FORMULA_PROFILE,
        load_current_a,
        length_m,
        wire_size_mm2,
        power_factor,
        r_operating_ohm_per_km,
        reactance_ohm_per_km,
        vdrop_v,
        vdrop_pct,
        limit_pct,
        within_limit,
    )

    return (vdrop_v, vdrop_pct, within_limit, limit_pct)
