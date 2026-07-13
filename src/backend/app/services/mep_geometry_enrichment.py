"""Derive traceable electrical route lengths from design-run geometry."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Sequence

from app.services.calculators.voltage_drop import calculate_voltage_drop


def _value(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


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

    vertices_by_room: dict[str, list[tuple[float, float]]] = {}
    for vertex in geom_data.get("room_boundary_vertices", []):
        room_id = str(_value(vertex, "room_id", ""))
        if not room_id:
            continue
        vertices_by_room.setdefault(room_id, []).append(
            (float(_value(vertex, "x_m", 0.0)), float(_value(vertex, "y_m", 0.0)))
        )
    if not vertices_by_room:
        return enriched

    centroids = {
        room_id: (
            sum(point[0] for point in points) / len(points),
            sum(point[1] for point in points) / len(points),
        )
        for room_id, points in vertices_by_room.items()
        if points
    }
    all_points = [point for points in vertices_by_room.values() for point in points]
    panel_point = (min(point[0] for point in all_points), min(point[1] for point in all_points))
    floor_by_room = {str(room.get("id")): int(room.get("floor_number", 1) or 1) for room in rooms}
    voltage_ln = float(electrical.get("voltage_ln", 230.0) or 230.0)
    voltage_ll = float(electrical.get("voltage_ll", 400.0) or 400.0)

    for circuit in electrical.get("circuits", []):
        if not isinstance(circuit, dict) or circuit.get("route_length_m") is not None:
            continue
        room_ids = [str(value) for value in circuit.get("room_ids", [])]
        targets = [centroids[room_id] for room_id in room_ids if room_id in centroids]
        if not targets:
            floor_number = int(circuit.get("floor_number", 1) or 1)
            floor_room_ids = [room_id for room_id, floor in floor_by_room.items() if floor == floor_number]
            targets = [centroids[room_id] for room_id in floor_room_ids if room_id in centroids]
        if not targets:
            continue
        horizontal = max(
            abs(target[0] - panel_point[0]) + abs(target[1] - panel_point[1])
            for target in targets
        )
        floor_number = int(circuit.get("floor_number", 1) or 1)
        route_length = max(1.0, horizontal + max(floor_number - 1, 0) * 3.0)
        current = float(circuit.get("current_a", 0.0) or 0.0)
        wire_size = float(circuit.get("wire_mm2", 0.0) or 0.0)
        is_three_phase = int(circuit.get("poles", 1) or 1) >= 3
        if current <= 0 or wire_size <= 0:
            continue
        _vd_v, vd_pct, within_limit, limit_pct = calculate_voltage_drop(
            current,
            route_length,
            wire_size,
            phases=3 if is_three_phase else 1,
            system_voltage=voltage_ll if is_three_phase else voltage_ln,
        )
        circuit["route_length_m"] = round(route_length, 2)
        circuit["voltage_drop_pct"] = round(vd_pct, 3)
        circuit["voltage_drop_status"] = "PASS" if within_limit else "FAIL"
        circuit["voltage_drop_limit_pct"] = limit_pct
        circuit["source_status"] = "derived_preliminary"
        source_ref = dict(circuit.get("source_ref") or {})
        source_ref.update(
            {
                "route_basis": "design_run_room_boundary_manhattan",
                "panel_basis": "derived_service_corner",
                "source_status": "derived_preliminary",
            }
        )
        circuit["source_ref"] = source_ref
    return enriched
