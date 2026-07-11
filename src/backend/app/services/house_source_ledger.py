"""Phase 27 service-layer source ledger and one-house manifest helpers.

The ledger is intentionally assembled from existing generator input data. It is
not a database migration and it is not a construction-grade certification. It is
the first shared source contract that later discipline waves must consume rather
than recomputing private document values.
"""

from __future__ import annotations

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


def _source_status(*, has_primary_source: bool, has_derived_source: bool = False) -> str:
    if has_primary_source:
        return "verified"
    if has_derived_source:
        return "preliminary"
    return "needs_data"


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
    status = _stringify(_row_get(row, "status", "")) or _stringify(_row_get(row, "source", "")) or "verified"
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


def _build_architecture_ledger(
    rooms: list[dict[str, Any]],
    spec_json: dict[str, Any],
) -> ArchitectureLedger:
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
                "source_ref": LedgerSourceRef("bim.floors", floor_id, "floor_number", "verified").to_payload(),
            },
        )
        width_m = _to_float(room.get("width_m") or room.get("width"))
        length_m = _to_float(room.get("length_m") or room.get("length"))
        area_m2 = _to_float(room.get("area_m2") or room.get("area_sqm"))
        if area_m2 is None and width_m is not None and length_m is not None:
            area_m2 = width_m * length_m
        room_rows.append(
            {
                "room_id": room_id,
                "floor_id": floor_id,
                "floor_number": floor_number,
                "name": _stringify(room.get("name") or room.get("room_name")),
                "room_type": _stringify(room.get("room_type") or room.get("type")),
                "width_m": width_m,
                "length_m": length_m,
                "area_m2": area_m2,
                "source_ref": LedgerSourceRef("bim.rooms", room_id, "geometry/program", "verified").to_payload(),
            }
        )

    openings = _extract_list(spec_json, "openings", "doors_windows", "door_windows")
    return ArchitectureLedger(
        floors=sorted(floor_map.values(), key=lambda item: (item["floor_number"], item["floor_id"])),
        rooms=room_rows,
        openings=openings,
        source_status=_source_status(has_primary_source=bool(room_rows)),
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
                "conduit": circuit.get("conduit") or circuit.get("conduit_size"),
                "load_type": _stringify(circuit.get("type") or circuit.get("load_type") or ""),
                "utilization_pct": _to_float(circuit.get("utilization_pct")),
                "ic_ka": _to_float(circuit.get("ic_ka") or circuit.get("interrupting_capacity_ka")),
                "source_ref": LedgerSourceRef("bim.calc_results", circuit_id, "electrical.circuits", "verified").to_payload(),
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

    normalized_fixtures: list[dict[str, Any]] = []
    for fixture in _geom_list(geom_data, "plumbing_fixture_placements"):
        fixture_id = _row_id(fixture)
        fixture_type = _stringify(_row_get(fixture, "fixture_type", ""))
        normalized_fixtures.append(
            {
                "fixture_id": fixture_id,
                "fixture_type": fixture_type,
                "room_id": _stringify(_row_get(fixture, "room_id", "")),
                "room_name": "",
                "floor_id": _stringify(_row_get(fixture, "floor_id", "")),
                "x_m": _to_float(_row_get(fixture, "x_m")),
                "y_m": _to_float(_row_get(fixture, "y_m")),
                "rotation_deg": _to_float(_row_get(fixture, "rotation_deg")),
                "supply_type": _stringify(_row_get(fixture, "supply_type", "")),
                "drain_diameter_mm": _to_float(_row_get(fixture, "drain_size_mm")),
                "properties": dict(_row_get(fixture, "properties", {}) or {}),
                "source_ref": _geom_source_ref(
                    table="bim.plumbing_fixture_placements",
                    row=fixture,
                    field="fixture_type/x_m/y_m",
                ),
            }
        )

    for index, fixture in enumerate(fixtures, start=1):
        fixture_id = _stringify(fixture.get("fixture_id") or fixture.get("id") or f"FX-{index:02d}")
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
                "source_ref": LedgerSourceRef("bim.calc_results", fixture_id, "sanitary.fixtures", "verified").to_payload(),
            }
        )

    vertices_by_route = _route_vertices_by_route(geom_data)
    normalized_routes: list[dict[str, Any]] = []
    for index, route in enumerate(_geom_list(geom_data, "pipe_routes"), start=1):
        route_id = _row_id(route, f"PR-{index:02d}")
        points: list[dict[str, float | str]] = []
        for vertex in vertices_by_route.get(route_id, []):
            points.append(
                {
                    "x_m": _to_float(_row_get(vertex, "x_m")) or 0.0,
                    "y_m": _to_float(_row_get(vertex, "y_m")) or 0.0,
                    "z_m": _to_float(_row_get(vertex, "z_m")) or 0.0,
                    "role": _stringify(_row_get(vertex, "role", "")),
                }
            )
        if not points:
            points = [
                {
                    "x_m": _to_float(_row_get(route, "start_x_m")) or 0.0,
                    "y_m": _to_float(_row_get(route, "start_y_m")) or 0.0,
                    "z_m": _to_float(_row_get(route, "start_z_m")) or 0.0,
                    "role": "start",
                },
                {
                    "x_m": _to_float(_row_get(route, "end_x_m")) or 0.0,
                    "y_m": _to_float(_row_get(route, "end_y_m")) or 0.0,
                    "z_m": _to_float(_row_get(route, "end_z_m")) or 0.0,
                    "role": "end",
                },
            ]
        normalized_routes.append(
            {
                "route_id": route_id,
                "route_type": _stringify(_row_get(route, "route_type", "")),
                "room_id": _stringify(_row_get(route, "room_id", "")),
                "floor_id": _stringify(_row_get(route, "floor_id", "")),
                "points": points,
                "diameter_mm": _to_float(_row_get(route, "diameter_mm")),
                "material": _stringify(_row_get(route, "material", "")),
                "slope_percent": _to_float(_row_get(route, "slope_percent")),
                "properties": dict(_row_get(route, "properties", {}) or {}),
                "source_ref": _geom_source_ref(
                    table="bim.pipe_routes",
                    row=route,
                    field="route_type/points/diameter/slope",
                ),
            }
        )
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
        source_status=_source_status(has_primary_source=bool(normalized_fixtures or normalized_routes), has_derived_source=bool(sanitary)),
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
    normalized = repr(payload).encode("utf-8", errors="replace")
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
) -> dict[str, Any]:
    """Build a JSON-serializable service-layer ledger from existing data."""
    architecture = _build_architecture_ledger(rooms, spec_json)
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
        project_name=project_name,
        project_code=project_code,
        design_run_id=_stringify(design_run_id),
        spec_version=spec_version,
        generated_at=_now_iso(),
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
        "generated_at": _now_iso(),
        "project_id": _stringify(project_id),
        "project_name": project_name,
        "project_code": project_code,
        "design_run_id": _stringify(design_run_id),
        "spec_version": spec_version,
        "ledger_schema": house_ledger.get("schema"),
        "ledger_hash": house_ledger.get("ledger_hash"),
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
    bound = deepcopy(manifest)
    documents = bound.get("documents", [])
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
