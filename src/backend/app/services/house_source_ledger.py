"""Phase 27 service-layer source ledger and one-house manifest helpers.

The ledger is intentionally assembled from existing generator input data. It is
not a database migration and it is not a construction-grade certification. It is
the first shared source contract that later discipline waves must consume rather
than recomputing private document values.
"""

from __future__ import annotations

import json
import math
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any

from app.services.document_quality_contracts import (
    PHASE27_CURRENT_DOCUMENT_CODES,
    contract_payload_for_document,
    current_house_document_codes,
)

LEDGER_SCHEMA = "scaffold.house_source_ledger/1"
MANIFEST_SCHEMA = "scaffold.house_manifest/1"


@dataclass(frozen=True)
class LedgerSourceRef:
    """Trace for a value used by one or more documents."""

    source_table: str
    source_id: str
    source_field: str
    source_status: str

    def to_payload(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class ArchitectureLedger:
    floors: list[dict[str, Any]] = field(default_factory=list)
    rooms: list[dict[str, Any]] = field(default_factory=list)
    openings: list[dict[str, Any]] = field(default_factory=list)
    source_status: str = "needs_data"


@dataclass(frozen=True)
class ElectricalLedger:
    service_type: str | None = None
    panel_id: str | None = None
    meter: dict[str, Any] = field(default_factory=dict)
    main_breaker: dict[str, Any] = field(default_factory=dict)
    circuits: list[dict[str, Any]] = field(default_factory=list)
    source_status: str = "needs_data"


@dataclass(frozen=True)
class SanitaryLedger:
    fixtures: list[dict[str, Any]] = field(default_factory=list)
    pipe_routes: list[dict[str, Any]] = field(default_factory=list)
    riser_zones: list[dict[str, Any]] = field(default_factory=list)
    pump_basis: dict[str, Any] = field(default_factory=dict)
    route_constraints: dict[str, Any] = field(default_factory=dict)
    source_status: str = "needs_data"


@dataclass(frozen=True)
class StructuralLedger:
    members: list[dict[str, Any]] = field(default_factory=list)
    load_assumptions: dict[str, Any] = field(default_factory=dict)
    rebar: list[dict[str, Any]] = field(default_factory=list)
    source_status: str = "needs_data"


@dataclass(frozen=True)
class BOQLedger:
    items: list[dict[str, Any]] = field(default_factory=list)
    source_status: str = "needs_data"


@dataclass(frozen=True)
class HouseSourceLedger:
    schema: str
    ledger_version: str
    project_id: str
    spec_id: str
    project_name: str
    project_code: str
    design_run_id: str
    spec_version: int
    generated_at: str
    architecture: ArchitectureLedger
    electrical: ElectricalLedger
    sanitary: SanitaryLedger
    structural: StructuralLedger
    boq: BOQLedger
    source_status_summary: dict[str, str]

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _route_source_coordinate(value: Any, path: str) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{path}: invalid pipe source coordinate") from exc
    if isinstance(value, bool) or not math.isfinite(number):
        raise ValueError(f"{path}: pipe source coordinate must be finite numeric data")
    return number


def _prefer_float(primary: Any, fallback: Any) -> float | None:
    value = _to_float(primary)
    return value if value is not None else _to_float(fallback)


def _source_status(*, has_primary_source: bool, has_derived_source: bool = False) -> str:
    if has_primary_source:
        return "user_provided"
    if has_derived_source:
        return "derived_preliminary"
    return "needs_data"


def _canonical_source_status(value: Any, default: str = "needs_data") -> str:
    status = _stringify(value).lower() or default
    return {
        "verified": "engineer_verified",
        "preliminary": "derived_preliminary",
        "system_default": "profile_default",
    }.get(status, status)


def _aggregate_source_status(rows: list[dict[str, Any]]) -> str:
    """Return the least-certifying status represented by source-backed rows."""
    statuses: set[str] = set()
    for row in rows:
        source_ref = row.get("source_ref")
        ref_status = source_ref.get("source_status") if isinstance(source_ref, dict) else None
        statuses.add(_canonical_source_status(row.get("source_status") or ref_status))
    if not statuses or "needs_data" in statuses:
        return "needs_data"
    if statuses & {"derived_preliminary", "profile_default", "calculated"}:
        return "derived_preliminary"
    if statuses == {"engineer_verified"}:
        return "engineer_verified"
    return "user_provided"


def _complete_source_ref(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    required = ("source_table", "source_id", "source_field", "source_status")
    if not all(_stringify(value.get(key)).strip() for key in required):
        return None
    status = _canonical_source_status(value.get("source_status"))
    if status not in {
        "engineer_verified",
        "user_provided",
        "derived_preliminary",
        "profile_default",
        "calculated",
    }:
        return None
    return {
        "source_table": _stringify(value.get("source_table")).strip(),
        "source_id": _stringify(value.get("source_id")).strip(),
        "source_field": _stringify(value.get("source_field")).strip(),
        "source_status": status,
    }


def _extract_list(data: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    for key in keys:
        value = data.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def _calc_section(calc_results: dict[str, Any], *names: str) -> dict[str, Any]:
    for name in names:
        section = calc_results.get(name)
        if isinstance(section, dict):
            return section
    return {}


def _row_get(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _row_id(row: Any, fallback: str = "") -> str:
    return _stringify(_row_get(row, "id", fallback))


def _geom_list(geom_data: dict[str, Any] | None, key: str) -> list[Any]:
    if not isinstance(geom_data, dict):
        return []
    value = geom_data.get(key)
    return list(value) if isinstance(value, list) else []


def _geom_source_ref(
    *,
    table: str,
    row: Any,
    field: str,
) -> dict[str, str]:
    status = _canonical_source_status(
        _row_get(row, "status", "") or _row_get(row, "source", ""),
        default="needs_data",
    )
    return LedgerSourceRef(table, _row_id(row), field, status).to_payload()


def _route_vertices_by_route(geom_data: dict[str, Any] | None) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = {}
    for vertex in _geom_list(geom_data, "route_vertices"):
        route_id = _stringify(_row_get(vertex, "pipe_route_id", ""))
        if not route_id:
            continue
        grouped.setdefault(route_id, []).append(vertex)
    for vertices in grouped.values():
        vertices.sort(key=lambda item: int(_row_get(item, "vertex_order", 0) or 0))
    return grouped


def aggregate_geometry_source_status(rows: list[Any]) -> str:
    """Preserve the least-certifying status carried by DB geometry rows."""

    statuses = {
        _stringify(_row_get(row, "status", "needs_data")).strip().lower()
        for row in rows
    }
    if not statuses or statuses & {"", "missing", "needs_data", "unknown", "unverified"}:
        return "needs_data"
    if statuses & {
        "preliminary",
        "derived_preliminary",
        "profile_default",
        "system_default",
        "calculated",
    }:
        return "derived_preliminary"
    if "user_provided" in statuses:
        return "user_provided"
    if "verified" in statuses:
        return "engineer_verified"
    if statuses == {"engineer_verified"}:
        return "engineer_verified"
    return "needs_data"


def _build_architecture_ledger(
    rooms: list[dict[str, Any]],
    spec_json: dict[str, Any],
    geom_data: dict[str, Any] | None = None,
) -> ArchitectureLedger:
    vertices_by_room: dict[str, list[tuple[float, float]]] = {}
    vertex_rows_by_room: dict[str, list[Any]] = {}
    for vertex in _geom_list(geom_data, "room_boundary_vertices"):
        room_id = _stringify(_row_get(vertex, "room_id", ""))
        if room_id:
            vertex_rows_by_room.setdefault(room_id, []).append(vertex)
            vertices_by_room.setdefault(room_id, []).append(
                (
                    _to_float(_row_get(vertex, "x_m")) or 0.0,
                    _to_float(_row_get(vertex, "y_m")) or 0.0,
                )
            )
    floor_map: dict[str, dict[str, Any]] = {}
    room_rows: list[dict[str, Any]] = []
    for index, room in enumerate(rooms, start=1):
        room_id = _stringify(room.get("id") or room.get("room_id") or f"room-{index}")
        floor_id = _stringify(room.get("floor_id") or f"floor-{room.get('floor_number', 1)}")
        floor_number = int(room.get("floor_number") or 1)
        floor_map.setdefault(
            floor_id,
            {
                "floor_id": floor_id,
                "floor_number": floor_number,
                "floor_name": _stringify(room.get("floor_name") or f"Floor {floor_number}"),
                "source_ref": LedgerSourceRef("bim.floors", floor_id, "floor_number", "user_provided").to_payload(),
            },
        )
        width_m = _to_float(room.get("width_m") or room.get("width"))
        length_m = _to_float(room.get("length_m") or room.get("length"))
        boundary = vertices_by_room.get(room_id, [])
        x_m: float | None = None
        y_m: float | None = None
        if boundary:
            x_values = [point[0] for point in boundary]
            y_values = [point[1] for point in boundary]
            x_m, y_m = min(x_values), min(y_values)
            width_m = max(x_values) - x_m
            length_m = max(y_values) - y_m
        area_m2 = _to_float(room.get("area_m2") or room.get("area_sqm"))
        if area_m2 is None and width_m is not None and length_m is not None:
            area_m2 = width_m * length_m
        incoming_ref = room.get("source_ref")
        complete_incoming_ref = _complete_source_ref(incoming_ref)
        if boundary:
            room_source_ref = LedgerSourceRef(
                "bim.room_boundary_vertices",
                room_id,
                "boundary/geometry",
                aggregate_geometry_source_status(vertex_rows_by_room[room_id]),
            ).to_payload()
        else:
            dimensions_ready = (
                width_m is not None
                and length_m is not None
                and width_m > 0.0
                and length_m > 0.0
            )
            trusted_geometry_ref = complete_incoming_ref if dimensions_ready else None
            room_source_ref = LedgerSourceRef(
                _stringify(
                    trusted_geometry_ref.get("source_table")
                    if trusted_geometry_ref
                    else ""
                ),
                _stringify(
                    trusted_geometry_ref.get("source_id")
                    if trusted_geometry_ref
                    else ""
                ),
                _stringify(
                    trusted_geometry_ref.get("source_field")
                    if trusted_geometry_ref
                    else ""
                ),
                (
                    _canonical_source_status(
                        trusted_geometry_ref.get("source_status"),
                        "needs_data",
                    )
                    if trusted_geometry_ref
                    else "needs_data"
                ),
            ).to_payload()
        room_rows.append(
            {
                "room_id": room_id,
                "floor_id": floor_id,
                "floor_number": floor_number,
                "name": _stringify(room.get("name") or room.get("room_name")),
                "room_type": _stringify(room.get("room_type") or room.get("type")),
                "width_m": width_m,
                "length_m": length_m,
                "x_m": x_m,
                "y_m": y_m,
                "boundary_points": [{"x_m": x, "y_m": y} for x, y in boundary],
                "area_m2": area_m2,
                "source_ref": room_source_ref,
            }
        )

    openings = _extract_list(spec_json, "openings", "doors_windows", "door_windows")
    return ArchitectureLedger(
        floors=sorted(floor_map.values(), key=lambda item: (item["floor_number"], item["floor_id"])),
        rooms=room_rows,
        openings=openings,
        source_status=_aggregate_source_status(room_rows),
    )


def _build_electrical_ledger(calc_results: dict[str, Any], spec_json: dict[str, Any]) -> ElectricalLedger:
    electrical = _calc_section(calc_results, "electrical", "electric")
    circuits = _extract_list(electrical, "circuits", "circuit_loads", "panel_schedule")
    normalized: list[dict[str, Any]] = []
    for index, circuit in enumerate(circuits, start=1):
        circuit_id = _stringify(circuit.get("circuit_id") or circuit.get("id") or f"C-{index:02d}")
        normalized.append(
            {
                "circuit_id": circuit_id,
                "description": _stringify(circuit.get("description") or circuit.get("load_description") or circuit.get("name")),
                "load_va": _to_float(
                    circuit.get("load_va")
                    or circuit.get("connected_load_va")
                    or circuit.get("va")
                    or circuit.get("power_w")
                    or circuit.get("total_demand_w")
                ),
                "current_a": _to_float(circuit.get("current_a") or circuit.get("current")),
                "phase": _stringify(circuit.get("phase") or circuit.get("line") or ""),
                "breaker": (
                    circuit.get("breaker")
                    or circuit.get("breaker_rating")
                    or circuit.get("breaker_a")
                    or circuit.get("mcb_a")
                ),
                "wire": circuit.get("wire") or circuit.get("wire_size") or circuit.get("cable_size") or circuit.get("wire_mm2"),
                "ampacity_a": _to_float(circuit.get("ampacity_a")),
                "ampacity_derating_factor": _to_float(
                    circuit.get("ampacity_derating_factor")
                ),
                "ampacity_derating_source_status": _stringify(
                    circuit.get("ampacity_derating_source_status") or "needs_data"
                ),
                "effective_ampacity_a": _to_float(
                    circuit.get("effective_ampacity_a")
                ),
                "wire_ampacity_status": _stringify(
                    circuit.get("wire_ampacity_status") or "needs_data"
                ),
                "conduit": circuit.get("conduit") or circuit.get("conduit_size"),
                "load_type": _stringify(circuit.get("type") or circuit.get("load_type") or ""),
                "power_w": _to_float(circuit.get("power_w")),
                "connected_load_va": _to_float(circuit.get("connected_load_va") or circuit.get("load_va")),
                "demand_factor": _to_float(circuit.get("demand_factor")),
                "demand_load_va": _to_float(circuit.get("demand_load_va")),
                "poles": circuit.get("poles"),
                "floor_number": circuit.get("floor_number"),
                "room_ids": list(circuit.get("room_ids", [])) if isinstance(circuit.get("room_ids"), list) else [],
                "ground_wire_mm2": _to_float(circuit.get("ground_wire_mm2")),
                "conduit_size_mm": _to_float(circuit.get("conduit_size_mm")),
                "conduit_fill_pct": _to_float(circuit.get("conduit_fill_pct")),
                "conduit_within_limit": circuit.get("conduit_within_limit"),
                "route_length_m": _to_float(circuit.get("route_length_m")),
                "voltage_drop_pct": _to_float(circuit.get("voltage_drop_pct")),
                "voltage_drop_limit_pct": _to_float(
                    circuit.get("voltage_drop_limit_pct")
                ),
                "voltage_drop_source_status": _stringify(
                    circuit.get("voltage_drop_source_status") or "needs_data"
                ),
                "voltage_drop_formula_profile": _stringify(
                    circuit.get("voltage_drop_formula_profile") or ""
                ),
                "power_factor": _to_float(circuit.get("power_factor")),
                "conductor_temperature_c": _to_float(
                    circuit.get("conductor_temperature_c")
                ),
                "reactance_ohm_per_km": _to_float(
                    circuit.get("reactance_ohm_per_km")
                ),
                "wire_source_status": _stringify(
                    circuit.get("wire_source_status") or "needs_data"
                ),
                "requires_rcd": bool(circuit.get("requires_rcd", False)),
                "rcd_type": _stringify(circuit.get("rcd_type") or ""),
                "source_status": _stringify(circuit.get("source_status") or "calculated"),
                "utilization_pct": _to_float(circuit.get("utilization_pct")),
                "ic_ka": _to_float(circuit.get("ic_ka") or circuit.get("interrupting_capacity_ka")),
                "source_ref": {
                    **LedgerSourceRef(
                        "bim.calc_results",
                        circuit_id,
                        "electrical.circuits",
                        _stringify(circuit.get("source_status") or "calculated"),
                    ).to_payload(),
                    **(
                        dict(circuit["source_ref"])
                        if isinstance(circuit.get("source_ref"), dict)
                        else {}
                    ),
                },
            }
        )

    service_type = (
        electrical.get("service_type")
        or electrical.get("phase_system")
        or spec_json.get("electrical_service_type")
    )
    return ElectricalLedger(
        service_type=_stringify(service_type) if service_type is not None else None,
        panel_id=_stringify(electrical.get("panel_id") or electrical.get("panel") or "LP-1") if electrical or circuits else None,
        meter=dict(electrical.get("meter", {})) if isinstance(electrical.get("meter"), dict) else {},
        main_breaker=dict(electrical.get("main_breaker", {})) if isinstance(electrical.get("main_breaker"), dict) else {},
        circuits=normalized,
        source_status=_source_status(has_primary_source=bool(normalized), has_derived_source=bool(electrical)),
    )


def _build_sanitary_ledger(
    calc_results: dict[str, Any],
    spec_json: dict[str, Any],
    geom_data: dict[str, Any] | None = None,
) -> SanitaryLedger:
    sanitary = _calc_section(calc_results, "sanitary", "plumbing")
    fixtures = _extract_list(sanitary, "fixtures", "fixture_schedule")
    routes = _extract_list(sanitary, "pipe_routes", "routes", "segments")
    spec_fixtures = _extract_list(spec_json, "fixtures", "plumbing_fixtures")
    if not fixtures and spec_fixtures:
        fixtures = spec_fixtures

    calculated_fixtures_by_id = {
        _stringify(fixture.get("fixture_id") or fixture.get("id")): fixture
        for fixture in fixtures
        if isinstance(fixture, dict)
        and _stringify(fixture.get("fixture_id") or fixture.get("id"))
    }
    normalized_fixtures: list[dict[str, Any]] = []
    represented_fixture_ids: set[str] = set()
    for fixture in _geom_list(geom_data, "plumbing_fixture_placements"):
        properties = dict(_row_get(fixture, "properties", {}) or {})
        fixture_id = _stringify(properties.get("fixture_id") or _row_id(fixture))
        calculated = calculated_fixtures_by_id.get(fixture_id, {})
        fixture_type = _stringify(
            _row_get(fixture, "fixture_type", "")
            or calculated.get("fixture_type")
            or calculated.get("type")
            or calculated.get("name")
        )
        normalized_fixtures.append(
            {
                "fixture_id": fixture_id,
                "fixture_type": fixture_type,
                "room_id": _stringify(
                    _row_get(fixture, "room_id", "")
                    or calculated.get("room_id")
                ),
                "room_name": _stringify(
                    calculated.get("room_name") or calculated.get("room") or ""
                ),
                "floor_id": _stringify(_row_get(fixture, "floor_id", "")),
                "floor_number": calculated.get("floor_number"),
                "x_m": _to_float(_row_get(fixture, "x_m")),
                "y_m": _to_float(_row_get(fixture, "y_m")),
                "rotation_deg": _to_float(_row_get(fixture, "rotation_deg")),
                "supply_type": _stringify(_row_get(fixture, "supply_type", "")),
                "drain_diameter_mm": _prefer_float(
                    _row_get(fixture, "drain_size_mm"),
                    calculated.get("drain_diameter_mm") or calculated.get("drain_size_mm"),
                ),
                "wsfu": _to_float(calculated.get("wsfu")),
                "dfu": _to_float(calculated.get("dfu")),
                "supply_diameter_mm": _to_float(calculated.get("supply_diameter_mm")),
                "vent_diameter_mm": _to_float(calculated.get("vent_diameter_mm")),
                "slope_label": calculated.get("slope_label"),
                "source_status": _stringify(
                    _row_get(fixture, "status", "")
                    or calculated.get("source_status")
                    or "calculated"
                ),
                "properties": properties,
                "source_ref": _geom_source_ref(
                    table="bim.plumbing_fixture_placements",
                    row=fixture,
                    field="fixture_type/x_m/y_m",
                ),
            }
        )
        represented_fixture_ids.add(fixture_id)

    # The database may return identical placements in a different physical order after export.
    # Follow the frozen fixture schedule. Keep unlisted placements and duplicate-ID evidence.
    fixture_order = {key: index for index, key in enumerate(calculated_fixtures_by_id)}
    normalized_fixtures.sort(
        key=lambda item: (
            fixture_order.get(item["fixture_id"], len(fixture_order)),
            item["fixture_id"],
            item["source_ref"]["source_id"],
        )
    )

    for index, fixture in enumerate(fixtures, start=1):
        fixture_id = _stringify(fixture.get("fixture_id") or fixture.get("id") or f"FX-{index:02d}")
        if fixture_id in represented_fixture_ids:
            continue
        normalized_fixtures.append(
            {
                "fixture_id": fixture_id,
                "fixture_type": _stringify(fixture.get("fixture_type") or fixture.get("type") or fixture.get("name")),
                "room_id": _stringify(fixture.get("room_id") or ""),
                "room_name": _stringify(fixture.get("room_name") or fixture.get("room") or ""),
                "floor_number": fixture.get("floor_number"),
                "x_m": _to_float(fixture.get("x_m") or fixture.get("x")),
                "y_m": _to_float(fixture.get("y_m") or fixture.get("y")),
                "drain_diameter_mm": _to_float(fixture.get("drain_diameter_mm") or fixture.get("drain_size_mm")),
                "wsfu": _to_float(fixture.get("wsfu")),
                "dfu": _to_float(fixture.get("dfu")),
                "supply_diameter_mm": _to_float(fixture.get("supply_diameter_mm")),
                "vent_diameter_mm": _to_float(fixture.get("vent_diameter_mm")),
                "slope_label": fixture.get("slope_label"),
                "source_status": _stringify(fixture.get("source_status") or "calculated"),
                "source_ref": LedgerSourceRef(
                    "bim.calc_results",
                    fixture_id,
                    "sanitary.fixtures",
                    _stringify(fixture.get("source_status") or "calculated"),
                ).to_payload(),
            }
        )

    vertices_by_route = _route_vertices_by_route(geom_data)
    normalized_routes: list[dict[str, Any]] = []
    linked_segment_ids: set[str] = set()
    seen_route_ids: set[str] = set()
    for index, route in enumerate(_geom_list(geom_data, "pipe_routes"), start=1):
        route_id = _row_id(route, f"PR-{index:02d}")
        linked_segment_id = _row_get(route, "plumbing_segment_id")
        if linked_segment_id is not None:
            linked_segment_ids.add(_stringify(linked_segment_id))
        properties = dict(_row_get(route, "properties", {}) or {})
        points: list[dict[str, float | str | None]] = []
        for vertex_index, vertex in enumerate(vertices_by_route.get(route_id, [])):
            points.append(
                {
                    **{f"{axis}_m": _route_source_coordinate(
                        _row_get(vertex, f"{axis}_m"), f"Pipe route {route_id}.vertices[{vertex_index}].{axis}_m")
                       for axis in ("x", "y", "z")},
                    "role": _stringify(_row_get(vertex, "role", "")),
                }
            )
        if not points:
            points = [
                {
                    **{f"{axis}_m": _route_source_coordinate(
                        _row_get(route, f"start_{axis}_m"), f"Pipe route {route_id}.start_{axis}_m")
                       for axis in ("x", "y", "z")},
                    "role": "start",
                },
                {
                    **{f"{axis}_m": _route_source_coordinate(
                        _row_get(route, f"end_{axis}_m"), f"Pipe route {route_id}.end_{axis}_m")
                       for axis in ("x", "y", "z")},
                    "role": "end",
                },
            ]
        source_ref = _geom_source_ref(
            table="bim.pipe_routes",
            row=route,
            field="route_type/points/diameter/slope",
        )
        lineage = properties.get("lineage")
        if isinstance(lineage, dict) and lineage.get("source_model_hash"):
            source_ref["source_model_hash"] = _stringify(
                lineage["source_model_hash"]
            )
        normalized_routes.append(
            {
                "route_id": route_id,
                "route_type": _stringify(_row_get(route, "route_type", "")),
                "room_id": _stringify(_row_get(route, "room_id", "")),
                "floor_id": _stringify(_row_get(route, "floor_id", "")),
                "fixture_id": _stringify(properties.get("fixture_id") or ""),
                "points": points,
                "diameter_mm": _to_float(_row_get(route, "diameter_mm")),
                "material": _stringify(_row_get(route, "material", "")),
                "slope_percent": _to_float(_row_get(route, "slope_percent")),
                "direction_label": _stringify(
                    properties.get("direction_label")
                    or properties.get("direction")
                    or ""
                ),
                "floor_number": properties.get("floor_number"),
                "start_floor_number": properties.get("start_floor_number"),
                "end_floor_number": properties.get("end_floor_number"),
                "properties": properties,
                "source_ref": source_ref,
            }
        )
        seen_route_ids.add(route_id)
    for index, segment in enumerate(_geom_list(geom_data, "plumbing_segments"), start=1):
        persisted_segment_id = _row_id(segment, f"PS-{index:02d}")
        if persisted_segment_id in linked_segment_ids:
            continue
        properties = dict(_row_get(segment, "properties", {}) or {})
        flow_basis = dict(_row_get(segment, "flow_basis", {}) or {})
        raw_points = properties.get("points")
        points = list(raw_points) if isinstance(raw_points, list) else []
        route_id = _stringify(properties.get("segment_id") or persisted_segment_id)
        if route_id in seen_route_ids:
            continue
        source_ref = LedgerSourceRef(
            "bim.plumbing_segments",
            persisted_segment_id,
            "segment_type/points/diameter/slope",
            _stringify(_row_get(segment, "source_status", "needs_data")),
        ).to_payload()
        lineage = properties.get("lineage")
        if isinstance(lineage, dict) and lineage.get("source_model_hash"):
            source_ref["source_model_hash"] = _stringify(
                lineage["source_model_hash"]
            )
        normalized_routes.append(
            {
                "route_id": route_id,
                "route_type": _stringify(_row_get(segment, "segment_type", "")),
                "room_id": _stringify(_row_get(segment, "room_id", "")),
                "floor_id": _stringify(_row_get(segment, "floor_id", "")),
                "fixture_id": _stringify(properties.get("fixture_id") or ""),
                "floor_number": properties.get("floor_number"),
                "start_floor_number": properties.get("start_floor_number"),
                "end_floor_number": properties.get("end_floor_number"),
                "direction_label": _stringify(
                    flow_basis.get("direction")
                    or properties.get("direction_label")
                    or properties.get("direction")
                    or ""
                ),
                "points": points,
                "diameter_mm": _to_float(_row_get(segment, "diameter_mm")),
                "material": _stringify(_row_get(segment, "pipe_material", "")),
                "slope_percent": _to_float(_row_get(segment, "slope_percent")),
                "properties": properties,
                "source_ref": source_ref,
            }
        )
        seen_route_ids.add(route_id)
    # A PostgreSQL scan may return different batches first on the next read.
    # The materializer records the order of complete segments in the frozen
    # measurement register. Keep explicit routes first and never reorder points.
    measurements = _extract_list(_calc_section(sanitary, "route_measurements"), "rows")
    ordinal = {
        _stringify(row["segment_id"]): index
        for index, row in enumerate(measurements) if row.get("segment_id")
    }
    if ordinal and normalized_routes:
        normalized_routes.sort(key=lambda row: (
            row["source_ref"]["source_table"] != "bim.pipe_routes",
            ordinal.get(row["route_id"], len(measurements)),
            row["route_id"],
            row["source_ref"]["source_id"],
        ))
    if not normalized_routes:
        normalized_routes.extend(routes)

    riser_zones: list[dict[str, Any]] = []
    for index, zone in enumerate(_geom_list(geom_data, "riser_zones"), start=1):
        if _stringify(_row_get(zone, "discipline", "")).lower() != "sanitary":
            continue
        riser_zones.append(
            {
                "zone_id": _row_id(zone, f"RZ-{index:02d}"),
                "zone_label": _stringify(_row_get(zone, "zone_label", "Sanitary riser")),
                "discipline": _stringify(_row_get(zone, "discipline", "")),
                "floor_id": _stringify(_row_get(zone, "floor_id", "")),
                "x_m": _to_float(_row_get(zone, "x_m")),
                "y_m": _to_float(_row_get(zone, "y_m")),
                "width_m": _to_float(_row_get(zone, "width_m")),
                "depth_m": _to_float(_row_get(zone, "depth_m")),
                "properties": dict(_row_get(zone, "properties", {}) or {}),
                "source_ref": _geom_source_ref(
                    table="bim.riser_zones",
                    row=zone,
                    field="discipline/x_m/y_m",
                ),
            }
        )

    return SanitaryLedger(
        fixtures=normalized_fixtures,
        pipe_routes=normalized_routes,
        riser_zones=riser_zones,
        pump_basis=dict(sanitary.get("pump_basis", sanitary.get("pump", {}))) if isinstance(sanitary.get("pump_basis", sanitary.get("pump", {})), dict) else {},
        route_constraints=dict(sanitary.get("route_constraints", {})) if isinstance(sanitary.get("route_constraints"), dict) else {},
        source_status=_aggregate_source_status([*normalized_fixtures, *normalized_routes]),
    )


def _build_structural_ledger(calc_results: dict[str, Any]) -> StructuralLedger:
    structural = _calc_section(calc_results, "structural", "civil")
    members = _extract_list(structural, "members", "structural_members", "elements")
    rebar = _extract_list(structural, "rebar", "rebar_schedule", "bars")
    load_assumptions = structural.get("load_assumptions", structural.get("loads", {}))
    return StructuralLedger(
        members=members,
        load_assumptions=dict(load_assumptions) if isinstance(load_assumptions, dict) else {},
        rebar=rebar,
        source_status=_source_status(has_primary_source=bool(members or rebar), has_derived_source=bool(structural)),
    )


def _price_source_status(item: dict[str, Any]) -> str:
    unit_price = _to_float(item.get("unit_price_thb"))
    if unit_price is None:
        return "no_price_source"
    if unit_price == 0:
        return "no_price_source"
    return "verified"


def _build_boq_ledger(boq_items: list[dict[str, Any]]) -> BOQLedger:
    items: list[dict[str, Any]] = []
    for index, item in enumerate(boq_items, start=1):
        quantity = _to_float(item.get("quantity"))
        unit_price = _to_float(item.get("unit_price_thb"))
        amount = _to_float(item.get("total_price_thb"))
        if amount is None and quantity is not None and unit_price is not None:
            amount = quantity * unit_price
        source_status = _price_source_status(item)
        items.append(
            {
                "item_id": _stringify(item.get("id") or item.get("item_id") or f"BOQ-{index:04d}"),
                "discipline": _stringify(item.get("discipline")),
                "section": _stringify(item.get("section")),
                "description": _stringify(item.get("description")),
                "quantity": quantity,
                "unit": _stringify(item.get("unit")),
                "unit_price_thb": unit_price,
                "total_price_thb": amount,
                "price_source_status": source_status,
                "quantity_trace": item.get("quantity_trace", {}),
                "source_ref": LedgerSourceRef("bim.boq_items", _stringify(item.get("id") or index), "quantity/price", source_status).to_payload(),
            }
        )
    return BOQLedger(
        items=items,
        source_status=_source_status(has_primary_source=bool(items)),
    )


def _ledger_hash(payload: dict[str, Any]) -> str:
    stable_payload = deepcopy(payload)
    stable_payload.pop("generated_at", None)
    stable_payload.pop("ledger_hash", None)
    normalized = json.dumps(
        stable_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return sha256(normalized).hexdigest()


def build_house_source_ledger(
    *,
    project_id: uuid.UUID | str,
    project_name: str,
    project_code: str,
    design_run_id: uuid.UUID | str,
    spec_version: int,
    rooms: list[dict[str, Any]],
    calc_results: dict[str, Any],
    boq_items: list[dict[str, Any]],
    spec_json: dict[str, Any],
    geom_data: dict[str, Any] | None = None,
    spec_id: uuid.UUID | str | None = None,
    source_timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable service-layer ledger from existing data."""
    architecture = _build_architecture_ledger(rooms, spec_json, geom_data)
    electrical = _build_electrical_ledger(calc_results, spec_json)
    sanitary = _build_sanitary_ledger(calc_results, spec_json, geom_data)
    structural = _build_structural_ledger(calc_results)
    boq = _build_boq_ledger(boq_items)
    summary = {
        "architecture": architecture.source_status,
        "electrical": electrical.source_status,
        "sanitary": sanitary.source_status,
        "structural": structural.source_status,
        "boq": boq.source_status,
    }
    ledger = HouseSourceLedger(
        schema=LEDGER_SCHEMA,
        ledger_version="phase27-wave0",
        project_id=_stringify(project_id),
        spec_id=_stringify(spec_id),
        project_name=project_name,
        project_code=project_code,
        design_run_id=_stringify(design_run_id),
        spec_version=spec_version,
        generated_at=source_timestamp or _now_iso(),
        architecture=architecture,
        electrical=electrical,
        sanitary=sanitary,
        structural=structural,
        boq=boq,
        source_status_summary=summary,
    ).to_payload()
    ledger["ledger_hash"] = _ledger_hash(ledger)
    return ledger


def summarize_house_source_ledger(ledger: dict[str, Any]) -> dict[str, Any]:
    """Return compact source status and counts for export metadata."""
    architecture = ledger.get("architecture", {}) if isinstance(ledger.get("architecture"), dict) else {}
    electrical = ledger.get("electrical", {}) if isinstance(ledger.get("electrical"), dict) else {}
    sanitary = ledger.get("sanitary", {}) if isinstance(ledger.get("sanitary"), dict) else {}
    structural = ledger.get("structural", {}) if isinstance(ledger.get("structural"), dict) else {}
    boq = ledger.get("boq", {}) if isinstance(ledger.get("boq"), dict) else {}
    return {
        "schema": ledger.get("schema"),
        "ledger_version": ledger.get("ledger_version"),
        "ledger_hash": ledger.get("ledger_hash"),
        "source_status_summary": ledger.get("source_status_summary", {}),
        "counts": {
            "floors": len(architecture.get("floors", [])),
            "rooms": len(architecture.get("rooms", [])),
            "electrical_circuits": len(electrical.get("circuits", [])),
            "sanitary_fixtures": len(sanitary.get("fixtures", [])),
            "pipe_routes": len(sanitary.get("pipe_routes", [])),
            "structural_members": len(structural.get("members", [])),
            "rebar_rows": len(structural.get("rebar", [])),
            "boq_items": len(boq.get("items", [])),
        },
    }


def build_house_manifest(
    *,
    project_id: uuid.UUID | str,
    project_name: str,
    project_code: str,
    design_run_id: uuid.UUID | str,
    spec_version: int,
    house_ledger: dict[str, Any],
    document_codes: tuple[str, ...] = PHASE27_CURRENT_DOCUMENT_CODES,
    spec_id: uuid.UUID | str | None = None,
    source_timestamp: str | None = None,
) -> dict[str, Any]:
    """Build the one-house manifest skeleton before concrete export ids exist."""
    documents: list[dict[str, Any]] = []
    for code in document_codes:
        contract = contract_payload_for_document(code)
        documents.append(
            {
                "doc_code": code,
                "title": contract["title"],
                "format": contract["file_format"],
                "discipline": contract["discipline"],
                "status": "pending_export",
                "export_id": None,
                "file_hash_sha256": None,
                "source_ledgers": contract["source_ledgers"],
            }
        )
    return {
        "schema": MANIFEST_SCHEMA,
        "manifest_version": "phase27-wave0",
        "generated_at": source_timestamp or _now_iso(),
        "project_id": _stringify(project_id),
        "spec_id": _stringify(spec_id),
        "project_name": project_name,
        "project_code": project_code,
        "design_run_id": _stringify(design_run_id),
        "spec_version": spec_version,
        "ledger_schema": house_ledger.get("schema"),
        "ledger_hash": house_ledger.get("ledger_hash"),
        "source_snapshots": {
            "architecture_rooms": deepcopy(
                (
                    house_ledger.get("architecture", {}).get("rooms", [])
                    if isinstance(house_ledger.get("architecture"), dict)
                    else []
                )
            ),
        },
        "current_house_document_codes": list(current_house_document_codes()),
        "documents": documents,
    }


def bind_export_to_house_manifest(
    manifest: dict[str, Any],
    *,
    doc_code: str,
    export_id: uuid.UUID | str,
    file_format: str | None = None,
    file_hash_sha256: str | None = None,
) -> dict[str, Any]:
    """Return a copy of a manifest with one document bound to an export id."""
    contract = contract_payload_for_document(doc_code)
    bound = deepcopy(manifest)
    documents = bound.get("documents", [])
    if not isinstance(documents, list):
        raise ValueError("House manifest documents must be a list")
    if not any(isinstance(row, dict) and row.get("doc_code") == doc_code for row in documents):
        # Optional registered outputs are not part of the required-house skeleton.
        documents.append({
            "doc_code": doc_code,
            "title": contract["title"],
            "format": contract["file_format"],
            "discipline": contract["discipline"],
            "source_ledgers": contract["source_ledgers"],
            "file_hash_sha256": None,
        })
    bound["documents"] = documents
    if isinstance(documents, list):
        for document in documents:
            if isinstance(document, dict) and document.get("doc_code") == doc_code:
                document["status"] = "generated"
                document["export_id"] = _stringify(export_id)
                if file_format:
                    document["format"] = file_format
                if file_hash_sha256:
                    document["file_hash_sha256"] = file_hash_sha256
                break
    return bound


def export_file_hash(content: bytes | bytearray | memoryview | None) -> str | None:
    """Return SHA-256 for real export bytes."""
    if content is None:
        return None
    return sha256(bytes(content)).hexdigest()
