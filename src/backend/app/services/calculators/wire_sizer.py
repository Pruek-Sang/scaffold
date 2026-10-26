"""
Wire Sizing Calculator
======================
Performs wire size selection per มอก. 11 and วสท. 2001-56.

Load current calculation and wire ampacity selection for copper THW
conductors in conduit at 30°C ambient temperature.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass

from app.services.calculators.constants import AMPACITY_TABLE
from app.services.calculators.voltage_drop import calculate_voltage_drop

logger = logging.getLogger("scaffold.calculators.wire_sizer")


@dataclass(frozen=True)
class RouteWireSizingResult:
    """Resolved conductor and compliance evidence for a routed branch circuit."""

    wire_size_mm2: float
    ampacity_a: float
    ampacity_derating_factor: float
    effective_ampacity_a: float
    ampacity_within_limit: bool
    voltage_drop_pct: float
    voltage_drop_within_limit: bool
    voltage_drop_limit_pct: float
    sizing_basis: str


def _require_finite(**values: float) -> None:
    for field, value in values.items():
        if not math.isfinite(float(value)):
            raise ValueError(f"{field} must be finite")


def select_protective_conductor_size(phase_wire_size_mm2: float) -> float:
    """Return the minimum standard PE conductor for a copper phase conductor.

    The profile follows the PEA branch-circuit table: PE equals the phase
    conductor through 10 mm2, is 16 mm2 for 16-35 mm2 phase conductors, and is
    at least half the phase conductor above 35 mm2. Non-standard half sizes are
    rounded up to the next conductor size supported by the calculation profile.
    """

    _require_finite(phase_wire_size_mm2=phase_wire_size_mm2)
    if phase_wire_size_mm2 <= 0:
        raise ValueError("Phase conductor size must be positive")
    if phase_wire_size_mm2 not in AMPACITY_TABLE:
        raise ValueError(
            f"Phase conductor {phase_wire_size_mm2:g} mm2 is not in the "
            "standard conductor table"
        )

    if phase_wire_size_mm2 <= 10.0:
        required_mm2 = phase_wire_size_mm2
    elif phase_wire_size_mm2 <= 35.0:
        required_mm2 = 16.0
    else:
        required_mm2 = phase_wire_size_mm2 / 2.0

    for standard_mm2 in sorted(AMPACITY_TABLE):
        if standard_mm2 >= required_mm2:
            return standard_mm2
    raise ValueError(
        f"No standard protective conductor satisfies {required_mm2:g} mm2"
    )

# ── Load Current Calculation ──────────────────────────────────────────────


def resolve_minimum_branch_conductor_size(
    load_type: str,
    profile: dict[str, object],
) -> float:
    """Resolve the profile-owned conductor floor for a branch load class."""

    raw_mapping = profile.get("minimum_branch_wire_mm2_by_load_type")
    mapping = raw_mapping if isinstance(raw_mapping, dict) else {}
    canonical_load_type = str(load_type or "default").strip().lower()
    raw_minimum = mapping.get(canonical_load_type, mapping.get("default", 1.5))
    if isinstance(raw_minimum, bool) or not isinstance(
        raw_minimum, (int, float, str)
    ):
        raise ValueError(
            "minimum_branch_wire_mm2_by_load_type values must be numeric"
        )
    minimum_mm2 = float(raw_minimum)
    _require_finite(minimum_branch_wire_mm2=minimum_mm2)
    if minimum_mm2 <= 0 or minimum_mm2 not in AMPACITY_TABLE:
        raise ValueError(
            "minimum_branch_wire_mm2_by_load_type must resolve to a positive "
            f"standard conductor size; {canonical_load_type!r} resolved to "
            f"{minimum_mm2:g} mm2"
        )
    return minimum_mm2


def declared_minimum_branch_conductor_size(
    circuit: Mapping[str, object],
    profile: dict[str, object] | None = None,
) -> float | None:
    """Reconcile known source declarations without inventing a legacy minimum."""
    declarations = [circuit.get("minimum_wire_size_mm2")]
    source_ref = circuit.get("source_ref")
    if isinstance(source_ref, Mapping):
        declarations.append(source_ref.get("minimum_wire_size_mm2"))
    if profile is not None:
        mapping = profile.get("minimum_branch_wire_mm2_by_load_type")
        load_type = str(circuit.get("type") or circuit.get("load_type") or "default").strip().lower()
        if isinstance(mapping, dict) and (load_type in mapping or "default" in mapping):
            declarations.append(resolve_minimum_branch_conductor_size(load_type, profile))
    known = []
    for raw in declarations:
        if raw is None:
            continue
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError("Declared minimum wire size must be numeric")
        try:
            value = float(raw)
        except ValueError as error:
            raise ValueError("Declared minimum wire size must be numeric") from error
        if not math.isfinite(value) or value <= 0 or value not in AMPACITY_TABLE:
            raise ValueError("Declared minimum wire size must be a finite positive standard conductor")
        known.append(value)
    if len(set(known)) > 1:
        raise ValueError("Conflicting minimum wire size declarations in circuit/source_ref/profile")
    return known[0] if known else None


def calculate_load_current(
    power_w: float,
    voltage: float = 220.0,
    pf: float = 0.85,
    phases: int = 1,
) -> float:
    """Calculate load current from power, voltage, power factor, and phase.

    Single-phase formula (วสท. 2001-56):
        I = P / (V × PF)

    Three-phase formula (วสท. 2001-56):
        I = P / (√3 × V × PF)

    Args:
        power_w: Load power in watts. Must be non-negative.
        voltage: System voltage in volts. Must be positive. Default 220 V.
        pf: Power factor. Must be in (0, 1]. Default 0.85.
        phases: Number of phases (1 or 3). Default 1.

    Returns:
        Load current in amperes.

    Raises:
        ValueError: If any parameter is out of valid range.

    อ้างอิง: วสท. 2001-56
    """
    _require_finite(power_w=power_w, voltage=voltage, pf=pf)
    if voltage <= 0:
        raise ValueError("Voltage must be positive")
    if pf <= 0 or pf > 1:
        raise ValueError("Power factor must be in (0, 1]")
    if power_w < 0:
        raise ValueError("Power must be non-negative")

    if phases == 1:
        return power_w / (voltage * pf)
    elif phases == 3:
        return power_w / (math.sqrt(3.0) * voltage * pf)
    else:
        raise ValueError("Phases must be 1 or 3")


# ── Wire Size Selection ───────────────────────────────────────────────────


def select_wire_size(
    load_current_a: float,
    continuous: bool = False,
    ampacity_derating_factor: float = 1.0,
) -> tuple[float, float]:
    """Select the smallest wire whose ampacity meets or exceeds the load current.

    If continuous=True, applies a 1.25 continuous load factor to the
    current before wire selection per วสท. 2001-56 §4.6.

    Iterates over standard wire sizes in ascending order and returns the
    first size with ampacity >= load_current_a (adjusted if continuous).

    Args:
        load_current_a: Calculated load current in amperes. Must be non-negative.
        continuous: Whether the load is continuous (>=3 hours). Default False.
            If True, multiplies load_current_a by 1.25 before selection.

    Returns:
        Tuple of (wire_size_mm2, ampacity_a).

    Raises:
        ValueError: If the input is invalid or the standard conductor table
            cannot satisfy the adjusted load current.

    อ้างอิง: มอก. 11 Table 2; วสท. 2001-56 §4.6 (continuous load)
    """
    _require_finite(
        load_current_a=load_current_a,
        ampacity_derating_factor=ampacity_derating_factor,
    )
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if not 0 < ampacity_derating_factor <= 1:
        raise ValueError("ampacity_derating_factor must be in (0, 1]")

    adjusted = load_current_a * 1.25 if continuous else load_current_a
    logger.debug(
        "select_wire_size: load_current_a=%s, continuous=%s, adjusted=%s",
        load_current_a,
        continuous,
        adjusted,
    )

    for size_mm2 in sorted(AMPACITY_TABLE.keys()):
        if AMPACITY_TABLE[size_mm2] * ampacity_derating_factor >= adjusted:
            logger.debug(
                "Selected wire %s mm² (ampacity=%s A) for load=%s A",
                size_mm2,
                AMPACITY_TABLE[size_mm2],
                load_current_a,
            )
            return (size_mm2, AMPACITY_TABLE[size_mm2])

    largest = max(AMPACITY_TABLE)
    raise ValueError(
        "No standard conductor satisfies the adjusted load current "
        f"{adjusted:g} A; largest table entry is {largest:g} mm2 with "
        f"{AMPACITY_TABLE[largest]:g} A base ampacity"
    )


def select_wire_size_for_voltage_drop(
    load_current_a: float,
    *,
    length_m: float,
    minimum_wire_size_mm2: float | None = None,
    phases: int = 1,
    system_voltage: float = 220.0,
    continuous: bool = False,
    power_factor: float = 1.0,
    reactance_ohm_per_km: float = 0.08,
    conductor_temperature_c: float = 20.0,
    ampacity_derating_factor: float = 1.0,
) -> tuple[float, float, float, bool]:
    """Select the smallest standard conductor that passes ampacity and branch VD.

    The ampacity result is the lower bound. When route length is known, larger
    standard conductors are evaluated in ascending order until the calculated
    branch voltage drop is within the standard limit.
    """
    finite_values = {
        "load_current_a": load_current_a,
        "length_m": length_m,
        "system_voltage": system_voltage,
        "power_factor": power_factor,
        "reactance_ohm_per_km": reactance_ohm_per_km,
        "conductor_temperature_c": conductor_temperature_c,
        "ampacity_derating_factor": ampacity_derating_factor,
    }
    if minimum_wire_size_mm2 is not None:
        finite_values["minimum_wire_size_mm2"] = minimum_wire_size_mm2
    _require_finite(**finite_values)
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if minimum_wire_size_mm2 is not None and minimum_wire_size_mm2 <= 0:
        raise ValueError("minimum_wire_size_mm2 must be positive")
    if not 0 < ampacity_derating_factor <= 1:
        raise ValueError("ampacity_derating_factor must be in (0, 1]")

    try:
        ampacity_wire, _ampacity = select_wire_size(
            load_current_a,
            continuous=continuous,
            ampacity_derating_factor=ampacity_derating_factor,
        )
    except ValueError as exc:
        raise ValueError(
            "No standard conductor satisfies the adjusted branch-circuit "
            f"ampacity: {exc}"
        ) from exc
    lower_bound = max(ampacity_wire, minimum_wire_size_mm2 or 0.0)
    adjusted_current = load_current_a * 1.25 if continuous else load_current_a
    candidates = [
        size
        for size in sorted(AMPACITY_TABLE)
        if (
            size >= lower_bound
            and AMPACITY_TABLE[size] * ampacity_derating_factor >= adjusted_current
        )
    ]
    if not candidates:
        raise ValueError(
            "No standard conductor satisfies the adjusted branch-circuit ampacity"
        )

    for wire_size in candidates:
        _drop_v, drop_pct, within_limit, _limit_pct = calculate_voltage_drop(
            load_current_a,
            length_m,
            wire_size,
            phases=phases,
            system_voltage=system_voltage,
            power_factor=power_factor,
            reactance_ohm_per_km=reactance_ohm_per_km,
            conductor_temperature_c=conductor_temperature_c,
        )
        result = (
            wire_size,
            AMPACITY_TABLE[wire_size],
            round(drop_pct, 3),
            within_limit,
        )
        if within_limit:
            return result

    raise ValueError(
        "No standard conductor satisfies branch-circuit voltage drop for the route"
    )


def resolve_route_wire_sizing(
    load_current_a: float,
    *,
    length_m: float,
    requested_wire_size_mm2: float | None = None,
    wire_source_status: str = "derived_preliminary",
    phases: int = 1,
    system_voltage: float = 220.0,
    continuous: bool = False,
    power_factor: float = 1.0,
    reactance_ohm_per_km: float = 0.08,
    conductor_temperature_c: float = 20.0,
    ampacity_derating_factor: float = 1.0,
) -> RouteWireSizingResult:
    """Resolve a routed conductor without overwriting an engineer-provided size.

    User-provided wire sizes are verified in place and may return a failing
    ampacity or voltage-drop result. Derived sizes are increased through the
    standard conductor table until both ampacity and voltage drop pass.
    """
    finite_values = {
        "load_current_a": load_current_a,
        "length_m": length_m,
        "system_voltage": system_voltage,
        "power_factor": power_factor,
        "reactance_ohm_per_km": reactance_ohm_per_km,
        "conductor_temperature_c": conductor_temperature_c,
        "ampacity_derating_factor": ampacity_derating_factor,
    }
    if requested_wire_size_mm2 is not None:
        finite_values["requested_wire_size_mm2"] = requested_wire_size_mm2
    _require_finite(**finite_values)
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if wire_source_status not in {
        "user_provided",
        "needs_data",
        "derived_preliminary",
        "calculated",
        "profile_default",
    }:
        raise ValueError(f"Unsupported wire_source_status={wire_source_status!r}")
    if not 0 < ampacity_derating_factor <= 1:
        raise ValueError("ampacity_derating_factor must be in (0, 1]")
    preserve_requested_wire = wire_source_status in {"user_provided", "needs_data"}
    if preserve_requested_wire:
        if requested_wire_size_mm2 is None:
            raise ValueError("A user-provided wire requires requested_wire_size_mm2")
        wire_size = float(requested_wire_size_mm2)
        if wire_size not in AMPACITY_TABLE:
            raise ValueError(f"Wire size {wire_size:g} mm2 is not a supported standard size")
        adjusted_current = load_current_a * 1.25 if continuous else load_current_a
        ampacity = AMPACITY_TABLE[wire_size]
        effective_ampacity = ampacity * ampacity_derating_factor
        _drop_v, drop_pct, within_limit, limit_pct = calculate_voltage_drop(
            load_current_a,
            length_m,
            wire_size,
            phases=phases,
            system_voltage=system_voltage,
            power_factor=power_factor,
            reactance_ohm_per_km=reactance_ohm_per_km,
            conductor_temperature_c=conductor_temperature_c,
        )
        return RouteWireSizingResult(
            wire_size_mm2=wire_size,
            ampacity_a=ampacity,
            ampacity_derating_factor=ampacity_derating_factor,
            effective_ampacity_a=round(effective_ampacity, 3),
            ampacity_within_limit=effective_ampacity >= adjusted_current,
            voltage_drop_pct=round(drop_pct, 3),
            voltage_drop_within_limit=within_limit,
            voltage_drop_limit_pct=limit_pct,
            sizing_basis=(
                "user_provided_wire_verified"
                if wire_source_status == "user_provided"
                else "unverified_wire_provenance_preserved"
            ),
        )

    wire_size, ampacity, _drop_pct, _within_limit = select_wire_size_for_voltage_drop(
        load_current_a,
        length_m=length_m,
        minimum_wire_size_mm2=requested_wire_size_mm2,
        phases=phases,
        system_voltage=system_voltage,
        continuous=continuous,
        power_factor=power_factor,
        reactance_ohm_per_km=reactance_ohm_per_km,
        conductor_temperature_c=conductor_temperature_c,
        ampacity_derating_factor=ampacity_derating_factor,
    )
    adjusted_current = load_current_a * 1.25 if continuous else load_current_a
    _drop_v, verified_drop_pct, verified_within_limit, limit_pct = calculate_voltage_drop(
        load_current_a,
        length_m,
        wire_size,
        phases=phases,
        system_voltage=system_voltage,
        power_factor=power_factor,
        reactance_ohm_per_km=reactance_ohm_per_km,
        conductor_temperature_c=conductor_temperature_c,
    )
    return RouteWireSizingResult(
        wire_size_mm2=wire_size,
        ampacity_a=ampacity,
        ampacity_derating_factor=ampacity_derating_factor,
        effective_ampacity_a=round(
            ampacity * ampacity_derating_factor,
            3,
        ),
        ampacity_within_limit=(
            ampacity * ampacity_derating_factor >= adjusted_current
        ),
        voltage_drop_pct=round(verified_drop_pct, 3),
        voltage_drop_within_limit=verified_within_limit,
        voltage_drop_limit_pct=limit_pct,
        sizing_basis="ampacity_and_voltage_drop",
    )
