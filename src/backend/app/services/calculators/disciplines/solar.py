"""Solar generation and equipment for the calculated electrical demand."""
from __future__ import annotations

import math
from typing import Any

from ..house_result import HouseCalculationResult


def _ac_hours(raw: Any, identities: set[str]) -> float:
    """Resolve one schedule per circuit even when multiple references are supplied."""
    if isinstance(raw, dict):
        values = [raw[key] for key in sorted(identities.intersection(raw))]
    else:
        values = [raw]
    try:
        hours = [float(value) for value in values]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid Solar AC hours/day.") from exc
    if any(not math.isfinite(value) or not 0 <= value <= 24 for value in hours):
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid Solar AC hours/day.")
    if len(set(hours)) > 1:
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: conflicting Solar AC hours/day for "
            + ", ".join(sorted(identities))
        )
    return hours[0] if hours else 8.0


def _calc_solar(
    spec: dict[str, Any],
    calculation_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Size preliminary Solar provision from authoritative circuit energy."""
    from app.services.calculators.solar import (
        inverter_sizing,
        mppt_check,
        panel_count,
        pv_size_kw,
        roof_area_required,
        string_voc,
    )

    solar_spec = spec.get("solar", {})
    solar_spec = solar_spec if isinstance(solar_spec, dict) else {}
    intent = (
        str(
            spec.get("solar_intent")
            or solar_spec.get("intent")
            or ("installed" if spec.get("has_solar") else "none")
        )
        .strip()
        .lower()
    )
    system_type = (
        str(spec.get("solar_system_type") or solar_spec.get("system_type") or "on_grid")
        .strip()
        .lower()
    )
    if intent not in {"none", "ready", "installed"}:
        raise ValueError(f"Solar intent is invalid: {intent!r}")
    if system_type not in {"on_grid", "off_grid"}:
        raise ValueError(f"Solar system_type is invalid: {system_type!r}")
    if intent == "none":
        return {
            "intent": intent,
            "system_type": system_type,
            "installed": False,
            "skipped": True,
            "warnings": [],
        }
    if system_type == "off_grid":
        required = ("critical_load_ids", "autonomy_hours", "battery")
        missing = [key for key in required if not solar_spec.get(key)]
        if missing:
            raise ValueError(
                "NEEDS_ENGINEER_INPUT: off-grid Solar requires " + ", ".join(missing)
            )

    warnings: list[str] = []
    circuits = calculation_result.electrical.get("circuits", [])
    if not isinstance(circuits, list) or not circuits:
        return {
            "intent": intent,
            "system_type": system_type,
            "installed": intent == "installed",
            "calculation_status": "NEEDS_ELECTRICAL_RESULT",
            "target_loads": [],
            "warnings": [
                "Solar sizing was not performed because the authoritative "
                "electrical circuit result is unavailable."
            ],
        }
    target_ids = {
        str(value) for value in solar_spec.get("target_load_ids", []) if value
    }
    hours_input = solar_spec.get("ac_hours_per_day", 8.0)
    target_loads: list[dict[str, Any]] = []
    daily_kwh = 0.0
    matched_ids: set[str] = set()
    for circuit in circuits:
        if not isinstance(circuit, dict) or circuit.get("type") != "air_conditioner":
            continue
        identities = {
            str(circuit[key]) for key in ("load_id", "circuit_id", "name") if circuit.get(key)
        }
        if target_ids and identities.isdisjoint(target_ids):
            continue
        duplicate_targets = identities & matched_ids
        if duplicate_targets:
            raise ValueError(
                "NEEDS_ENGINEER_INPUT: ambiguous Solar target_load_ids: "
                + ", ".join(sorted(duplicate_targets))
            )
        hours = _ac_hours(hours_input, identities)
        energy = float(circuit["power_w"]) * hours / 1000.0
        load_id = str(circuit.get("load_id") or circuit["circuit_id"])
        target_loads.append(
            {
                "load_id": load_id,
                "circuit_id": str(circuit["circuit_id"]),
                "type": "air_conditioner",
                "power_w": float(circuit["power_w"]),
                "hours_per_day": hours,
                "daily_kwh": round(energy, 4),
                "source_ref": "electrical.circuits",
            }
        )
        matched_ids.update(identities & target_ids)
        daily_kwh += energy
    unmatched = target_ids - matched_ids
    if unmatched:
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: Solar target_load_ids do not match calculated AC circuits: "
            + ", ".join(sorted(unmatched))
        )

    ev_circuit = next(
        (
            circuit
            for circuit in circuits
            if isinstance(circuit, dict) and circuit.get("type") == "ev_charger"
        ),
        None,
    )
    if ev_circuit is not None:
        ev_input = solar_spec.get("ev_kwh_per_day")
        ev_kwh = 14.0 if ev_input is None else float(ev_input)
        if not math.isfinite(ev_kwh) or ev_kwh < 0:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: Solar EV kWh/day is invalid: {ev_kwh}")
        target_loads.append(
            {
                "load_id": "EV-CHARGER",
                "circuit_id": str(ev_circuit["circuit_id"]),
                "type": "ev_charger",
                "power_w": float(ev_circuit["power_w"]),
                "daily_kwh": round(ev_kwh, 4),
                "source_ref": "solar.ev_kwh_per_day",
            }
        )
        daily_kwh += ev_kwh
    if daily_kwh <= 0:
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: Solar ready/installed requires AC target loads "
            "or EV daily energy."
        )

    def positive_input(key: str, fallback: float, maximum: float | None = None) -> float:
        raw = solar_spec.get(key)
        if raw is None:
            return fallback
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: invalid solar {key}.") from exc
        if not math.isfinite(value) or value <= 0 or (maximum is not None and value > maximum):
            raise ValueError(f"NEEDS_ENGINEER_INPUT: invalid solar {key}.")
        return value

    peak_sun_hours = positive_input("peak_sun_hours", 5.0, 24.0)
    derate = positive_input("derate", 0.8, 1.0)
    pv = pv_size_kw(daily_kwh, peak_sun_hours, derate)

    # Panel count
    panel_watt = positive_input("panel_watt", 550.0)
    panels = panel_count(pv, panel_watt)

    # Roof area
    roof_req = roof_area_required(panels)

    # Check against available roof: prefer explicit solar_spec input, otherwise
    # derive from solved roof planes or building footprint before falling back.
    explicit_roof_area = solar_spec.get("roof_area_m2")
    if explicit_roof_area is not None:
        try:
            available_roof = float(explicit_roof_area)
        except (ValueError, TypeError) as exc:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid solar roof_area_m2.") from exc
        if not math.isfinite(available_roof) or available_roof <= 0:
            raise ValueError("NEEDS_ENGINEER_INPUT: invalid solar roof_area_m2.")
        roof_area_source = "explicit"
    else:
        roof_area_source = "roof_planes"
        derived_roof_area = 0.0
        arch_geo = spec.get("architecture_geometry")
        if isinstance(arch_geo, dict):
            roof_planes = arch_geo.get("roof_planes") or (arch_geo.get("ancillary_geometry") or {}).get("roof_planes") or []
            for rp in roof_planes:
                if not isinstance(rp, dict):
                    continue
                properties = rp.get("properties") or {}
                # A separately supported carport is not part of the house roof load basis.
                if rp.get("open_sided_canopy") or properties.get("open_sided_canopy"):
                    continue
                solved = rp.get("solved_geometry") or properties.get("solved_geometry")
                if isinstance(solved, dict):
                    value = solved.get("surface_area_m2")
                    if value is None:
                        value = solved.get("plan_area_m2")
                    if value is not None:
                        try:
                            area = float(value)
                        except (TypeError, ValueError) as exc:
                            raise ValueError("NEEDS_ENGINEER_INPUT: invalid roof plane area.") from exc
                        if not math.isfinite(area) or area <= 0:
                            raise ValueError("NEEDS_ENGINEER_INPUT: invalid roof plane area.")
                        derived_roof_area += area
        if derived_roof_area <= 0:
            arch_res = calculation_result.architecture if isinstance(calculation_result.architecture, dict) else {}
            footprint_m2 = float(arch_res.get("footprint_m2") or 0.0)
            if footprint_m2 <= 0:
                gfa_m2 = float(arch_res.get("gfa_m2") or 0.0)
                floors = max(int(arch_res.get("floor_count") or spec.get("floors") or 1), 1)
                if gfa_m2 > 0:
                    footprint_m2 = gfa_m2 / floors
            if footprint_m2 > 0:
                # Include typical 15% eave overhang / slope allowance
                derived_roof_area = round(footprint_m2 * 1.15, 2)
                roof_area_source = "estimated_footprint"
            else:
                roof_area_source = "fallback"
        available_roof = derived_roof_area if derived_roof_area > 0 else 30.0
    if roof_req["required_m2"] > available_roof:
        warnings.append(
            f"Roof area required {roof_req['required_m2']:.1f}m² "
            f"exceeds available {available_roof:.1f}m²"
        )

    # Inverter
    inv = inverter_sizing(pv)

    # The preliminary component defaults limit cold Voc to 600 V at
    # 51.75 V per panel, which governs over the 500 V MPPT upper limit.
    explicit_series = solar_spec.get("panels_per_string")
    if explicit_series is not None and int(explicit_series) >= 1:
        series = int(explicit_series)
        full_strings, remainder = divmod(panels, series)
        string_panels = [series] * full_strings
        if remainder:
            string_panels.append(remainder)
    else:
        max_series = 11
        string_count = math.ceil(panels / max_series)
        series, extra_panels = divmod(panels, string_count)
        string_panels = [series + 1] * extra_panels + [series] * (string_count - extra_panels)

    # Cold Voc is highest on the longest string. The shortest string can
    # fall below the inverter MPPT minimum even if the longest passes.
    longest = string_panels[0]
    voc = string_voc(longest)
    mppt = mppt_check(longest)
    shortest = string_panels[-1]
    if shortest != longest:
        shortest_mppt = mppt_check(shortest)
        if not shortest_mppt["within_range"]:
            if mppt["within_range"]:
                mppt = shortest_mppt
            elif shortest_mppt["warning"] != mppt["warning"]:
                warnings.append(shortest_mppt["warning"])

    return {
        "intent": intent,
        "system_type": system_type,
        "installed": intent == "installed",
        "calculation_status": "calculated",
        "reserved_panel_space": True,
        "reserved_conduit": True,
        "target_daily_kwh": round(daily_kwh, 4),
        "target_loads": target_loads,
        "peak_sun_hours": peak_sun_hours,
        "derate": derate,
        "panel_watt": panel_watt,
        "pv_kw": round(pv, 2),
        "panel_count": panels,
        "string_count": len(string_panels),
        "string_panel_counts": string_panels,
        "panels_per_string": longest,
        "available_roof_m2": round(available_roof, 2),
        "roof_area_source": roof_area_source,
        "roof_area": roof_req,
        "inverter": inv,
        "string_voc": voc,
        "mppt": mppt,
        "daily_kwh": round(daily_kwh, 2),
        "formula_profile_ids": [
            "solar_target_energy_from_circuits@1",
            "solar_pv_size_psh_derate@1",
        ],
        "source_status": "derived_preliminary",
        "warnings": warnings,
    }
