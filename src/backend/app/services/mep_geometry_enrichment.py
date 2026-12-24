"""Derive traceable electrical route lengths from design-run geometry."""

from __future__ import annotations

from copy import deepcopy
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Sequence

from app.services.calculators.conduit_sizer import select_conduit
from app.services.calculators.wire_sizer import (
    declared_minimum_branch_conductor_size,
    resolve_route_wire_sizing,
    select_protective_conductor_size,
)


def _value(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _route_lengths(
    panel: tuple[Decimal, Decimal],
    targets: Sequence[tuple[Decimal, Decimal]],
    floor_number: int,
    *,
    anchored: bool,
) -> tuple[float, float]:
    """Return the sizing distance and its centimetre readout for this basis."""
    rise = max(floor_number - 1, 0) * 3
    if not anchored:
        # Preserve the original min-corner estimate for runs without a
        # placed panel. This corner does not reflect with a wall anchor.
        px, py = float(panel[0]), float(panel[1])
        span = max(abs(float(x) - px) + abs(float(y) - py) for x, y in targets)
        estimated = max(1.0, span + rise)
        return estimated, round(estimated, 2)
    horizontal = max(abs(x - panel[0]) + abs(y - panel[1]) for x, y in targets)
    measured = max(Decimal(1), horizontal + rise)
    return float(measured), float(measured.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def enrich_mep_calculations_with_geometry(
    calc_results: dict[str, Any],
    *,
    rooms: Sequence[dict[str, Any]],
    geom_data: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return an export snapshot enriched only where run geometry proves a basis."""
    enriched = deepcopy(calc_results)
    electrical = enriched.get("electrical")
    if not isinstance(electrical, dict) or not isinstance(geom_data, dict):
        return enriched

    # Preserve half-centimetre ties on reflected plans. Use the recorded
    # decimal metres for distances and round only the reported length.
    vertices_by_room: dict[str, list[tuple[Decimal, Decimal]]] = {}
    for vertex in geom_data.get("room_boundary_vertices", []):
        room_id = str(_value(vertex, "room_id", ""))
        if not room_id:
            continue
        vertices_by_room.setdefault(room_id, []).append(
            (Decimal(str(_value(vertex, "x_m", 0.0))), Decimal(str(_value(vertex, "y_m", 0.0))))
        )
    if not vertices_by_room and "branch_devices" not in geom_data:
        return enriched

    centroids: dict[str, tuple[Decimal, Decimal]] = {
        room_id: (
            sum((point[0] for point in points), Decimal(0)) / len(points),
            sum((point[1] for point in points), Decimal(0)) / len(points),
        )
        for room_id, points in vertices_by_room.items()
        if points
    }
    all_points = [point for points in vertices_by_room.values() for point in points]
    panel = electrical.get("service_panel_placement")
    if isinstance(panel, dict) and panel.get("schema") == "scaffold.service_panel_placement/1":
        panel_point = (Decimal(str(panel["x_m"])), Decimal(str(panel["y_m"])))
        panel_basis = "frozen_ground_floor_wall_anchor"
    elif "branch_devices" in geom_data:
        raise ValueError("Missing branch panel")
    else:
        panel_point = (min(point[0] for point in all_points), min(point[1] for point in all_points))
        panel_basis = "derived_service_corner"
    floor_by_room = {str(room.get("id")): int(room.get("floor_number", 1) or 1) for room in rooms}
    voltage_ln = float(electrical.get("voltage_ln", 230.0) or 230.0)
    voltage_ll = float(electrical.get("voltage_ll", 400.0) or 400.0)

    devices: dict[str, list[dict[str, Any]]] = {}
    for device in geom_data.get("branch_devices", []):
        devices.setdefault(device["circuit_id"], []).append(device)
    circuits = electrical.get("circuits", [])
    if "branch_devices" in geom_data:
        keys = [c["circuit_id"] for c in circuits]
        if len(keys) != len(set(keys)) or devices.keys() != set(keys):
            raise ValueError(f"Branch circuit inventory mismatch {keys} / {sorted(devices)}")
    for circuit in circuits:
        if not isinstance(circuit, dict):
            continue
        cid = circuit.get("circuit_id")
        if devices and (circuit.get("type") in {"lighting", "receptacle"} or (
                electrical.get("branch_route_version") == 2 and cid not in electrical.get("unresolved_terminals", {}))):
            from app.services.calculators.branch_route import measure_branch

            if circuit.get("route_source_status") in {"user_provided", "engineer_verified"}:
                raise ValueError(f"{cid}: cannot replace a declared route")
            levels = {row["id"]: row["level_z_m"] for row in geom_data["floors"]}
            if not isinstance(panel, dict):
                raise ValueError(f"{cid}: missing service panel")
            route = measure_branch(
                circuit, panel, devices[circuit["circuit_id"]], levels, electrical.get("branch_run_levels"),
                electrical.get("branch_obstacles"))
            circuit["branch_route"] = route
            length = Decimal(str(route["longest_m"]))
            _size_route(
                circuit, float(length), float(length.quantize(Decimal(".01"), rounding=ROUND_HALF_EVEN)),
                voltage_ln, voltage_ll, panel_basis, route["schema"], list(circuit.get("room_ids") or []),
            )
            if circuit["ground_wire_mm2"] != circuit["wire_mm2"]:
                raise ValueError(f"{cid}: separate protective conductor takeoff required")
            continue
        if circuit.get("route_length_m") is not None:
            continue
        room_ids = [str(value) for value in circuit.get("room_ids", [])]
        targets = [centroids[room_id] for room_id in room_ids if room_id in centroids]
        route_target_room_ids = list(room_ids)
        spatial = circuit.get("spatial_placements", [])
        if spatial:
            targets = [(Decimal(str(row["x_m"])), Decimal(str(row["y_m"]))) for row in spatial]
            route_target_room_ids = []
        if not targets:
            floor_number = int(circuit.get("floor_number", 1) or 1)
            floor_room_ids = [room_id for room_id, floor in floor_by_room.items() if floor == floor_number]
            targets = [centroids[room_id] for room_id in floor_room_ids if room_id in centroids]
            route_target_room_ids = floor_room_ids
        if not targets:
            continue
        floor_number = int(circuit.get("floor_number", 1) or 1)
        route_length, reported_length = _route_lengths(
            panel_point, targets, floor_number, anchored=panel_basis == "frozen_ground_floor_wall_anchor"
        )
        _size_route(
            circuit, route_length, reported_length, voltage_ln, voltage_ll, panel_basis,
            "design_run_site_equipment_manhattan" if spatial else "design_run_room_boundary_manhattan",
            route_target_room_ids,
        )
    return enriched


def _size_route(
    circuit: dict[str, Any], route_length: float, reported_length: float, voltage_ln: float, voltage_ll: float,
    panel_basis: str, route_basis: str, route_target_room_ids: list[str],
) -> None:
    current = float(circuit.get("current_a", 0.0) or 0.0)
    wire_size = float(circuit.get("wire_mm2", 0.0) or 0.0)
    is_three_phase = int(circuit.get("poles", 1) or 1) >= 3
    if current <= 0 or wire_size <= 0:
        if circuit.get("branch_route"):
            raise ValueError(f"Missing sizing input {circuit['circuit_id']}")
        return
    raw_wire_source_status = circuit.get("wire_source_status")
    wire_source_status = (
        str(raw_wire_source_status) if raw_wire_source_status else "needs_data"
    )
    ampacity_derating_factor = float(
        circuit.get("ampacity_derating_factor", 1.0) or 1.0
    )
    derating_source_status = str(
        circuit.get("ampacity_derating_source_status") or "needs_data"
    )
    minimum_wire = declared_minimum_branch_conductor_size(circuit)
    wire_result = resolve_route_wire_sizing(
        current,
        length_m=route_length,
        requested_wire_size_mm2=(
            wire_size
            if wire_source_status in {"user_provided", "needs_data"}
            else minimum_wire
        ),
        wire_source_status=wire_source_status,
        phases=3 if is_three_phase else 1,
        system_voltage=voltage_ll if is_three_phase else voltage_ln,
        continuous=str(circuit.get("type") or "").lower() == "lighting",
        power_factor=float(circuit.get("power_factor", 1.0) or 1.0),
        reactance_ohm_per_km=float(
            circuit.get("reactance_ohm_per_km", 0.08) or 0.08
        ),
        conductor_temperature_c=float(
            circuit.get("conductor_temperature_c", 20.0) or 20.0
        ),
        ampacity_derating_factor=ampacity_derating_factor,
    )
    if minimum_wire is not None and wire_result.wire_size_mm2 < minimum_wire:
        raise ValueError(
            f"Circuit {circuit.get('circuit_id')}: selected wire is below declared minimum wire size"
        )
    wire_size = wire_result.wire_size_mm2
    circuit["minimum_wire_source_status"] = "declared" if minimum_wire is not None else "needs_data"
    circuit["wire_mm2"] = wire_size
    circuit["wire_source_status"] = wire_source_status
    circuit["wire_ampacity_status"] = (
        "FAIL"
        if not wire_result.ampacity_within_limit
        else "NEEDS_DATA"
        if derating_source_status == "needs_data"
        else "PASS"
    )
    circuit["ampacity_a"] = wire_result.ampacity_a
    circuit["effective_ampacity_a"] = wire_result.effective_ampacity_a
    ground_wire = select_protective_conductor_size(wire_size)
    conductor_count = int(
        circuit.get("conductor_count") or (5 if is_three_phase else 3)
    )
    minimum_conductor_count = 5 if is_three_phase else 3
    if conductor_count < minimum_conductor_count:
        raise ValueError(
            f"Circuit {circuit.get('circuit_id') or 'unknown'} has "
            f"conductor_count={conductor_count}; minimum is "
            f"{minimum_conductor_count}"
        )
    peak = (circuit.get("branch_route") or {}).get("peak_conductors", conductor_count)
    conduit_size, fill_pct, conduit_within_limit = select_conduit(
        [*[wire_size] * (peak - 1), ground_wire]
    )
    circuit["ground_wire_mm2"] = ground_wire
    circuit["conductor_count"] = conductor_count
    circuit["conduit_size_mm"] = conduit_size
    circuit["conduit_fill_pct"] = round(fill_pct, 2)
    circuit["conduit_within_limit"] = conduit_within_limit
    circuit["route_length_m"] = reported_length
    circuit["voltage_drop_pct"] = wire_result.voltage_drop_pct
    circuit["voltage_drop_status"] = (
        "PASS" if wire_result.voltage_drop_within_limit else "FAIL"
    )
    circuit["voltage_drop_limit_pct"] = wire_result.voltage_drop_limit_pct
    prior_source_status = str(circuit.get("source_status") or "needs_data")
    circuit["source_status"] = (
        prior_source_status
        if prior_source_status == "user_provided"
        else "derived_preliminary"
    )
    circuit["route_source_status"] = "derived_preliminary"
    circuit["voltage_drop_source_status"] = "calculated"
    source_ref = dict(circuit.get("source_ref") or {})
    source_ref.update(
        {
            "route_basis": route_basis,
            "route_target_room_ids": route_target_room_ids,
            "panel_basis": panel_basis,
            "wire_source_status": wire_source_status,
            "wire_sizing_basis": wire_result.sizing_basis,
            "ampacity_derating_factor": ampacity_derating_factor,
            "ampacity_derating_source_status": derating_source_status,
            "route_source_status": "derived_preliminary",
            "conductor_count": conductor_count,
            "voltage_drop_source_status": "calculated",
            "voltage_drop_formula_profile": circuit.get(
                "voltage_drop_formula_profile",
                "schneider-eig-steady-load-rx/1",
            ),
            "power_factor": circuit.get("power_factor", 1.0),
            "conductor_temperature_c": circuit.get(
                "conductor_temperature_c", 20.0
            ),
            "reactance_ohm_per_km": circuit.get(
                "reactance_ohm_per_km", 0.08
            ),
        }
    )
    circuit["source_ref"] = source_ref
