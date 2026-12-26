"""Synchronize calculation-owned MEP models into the DXF drawing handoff.

PDF/XLSX and DXF must consume the same semantic circuit, fixture, and route
identifiers. Persisted coordinates win when they can be matched to those
identifiers; otherwise this module derives an explicitly preliminary drafting
position from the source room geometry. No database rows are created here.
"""

from __future__ import annotations

import math
import uuid
from copy import deepcopy
from dataclasses import replace
from typing import Any, Iterable, Mapping, NotRequired, TypedDict

from app.services.cross_artifact_trace import (
    canonical_dxf_route_type,
    sanitary_slope_percent,
)
from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFRouteInput,
    GeneratorInput,
)
from app.services.generators.electrical_models import (
    ElectricalCircuitModel,
    ElectricalDeviceModel,
    ElectricalTopologyModel,
    build_electrical_models,
)
from app.services.generators.sanitary_route_model import (
    SanitaryFixture,
    SanitarySegment,
    build_sanitary_route_model,
    with_riser_labels,
)


_ENTITY_NAMESPACE = uuid.UUID("172a0a4b-f7e2-45ab-b0f9-1fc8ec7c8dc8")


class _ElectricalProjectionRef(TypedDict):
    source_table: str
    source_id: str
    source_field: str
    source_status: str
    source_model_hash: str
    calculation_source_ref: dict[str, object]
    placement_basis: NotRequired[str]
    room_id: NotRequired[str | None]


def synchronize_dxf_composition_with_mep(
    input_data: GeneratorInput,
) -> DXFCompositionInput | None:
    """Return a composition whose MEP entities match calculation models.

    The function is intentionally pure. It can be called by the export service
    and again by the DXF generator without changing IDs or coordinates.
    """

    composition = input_data.dxf_composition
    if composition is None:
        return None

    devices = list(composition.devices)
    fixtures = list(composition.fixtures)
    routes = list(composition.routes)

    if _has_electrical_source(input_data):
        topology, _schedule = build_electrical_models(input_data)
        topology_payload = topology.to_payload()
        devices = _map_electrical_devices(
            input_data,
            composition,
            topology,
            str(topology_payload["model_hash"]),
        )

    if _has_sanitary_source(input_data):
        route_model = build_sanitary_route_model(input_data)
        route_payload = route_model.to_payload()
        route_model_hash = str(route_payload["model_hash"])
        fixtures = _map_sanitary_fixtures(
            input_data,
            composition,
            route_model.fixtures,
            route_model_hash,
        )
        routes = _map_sanitary_routes(
            input_data,
            composition,
            with_riser_labels(route_model).segments,  # The marks of PIPE-LAYOUT and BOQ-SAN
            route_model_hash,
        )

    return replace(
        composition,
        devices=devices,
        fixtures=fixtures,
        routes=routes,
    )


def _map_electrical_devices(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    topology: ElectricalTopologyModel,
    model_hash: str,
) -> list[DXFDeviceInput]:
    circuits = topology.circuits
    existing_by_circuit: dict[str, list[DXFDeviceInput]] = {}
    for device in composition.devices:
        circuit_id = str(device.circuit_id or "").strip()
        if circuit_id:
            existing_by_circuit.setdefault(circuit_id, []).append(device)

    for circuit in circuits:
        if not existing_by_circuit.get(circuit.circuit_id):
            restored = _calculated_site_projection(input_data, composition, circuit, model_hash)
            if restored:
                existing_by_circuit[circuit.circuit_id] = restored

    mapped: list[DXFDeviceInput] = []
    circuit_counts_by_room: dict[tuple[int, str], int] = {}
    room_keys_by_circuit: dict[str, list[str]] = {}
    for circuit in circuits:
        quantity = _calculated_dedicated_quantity(circuit)
        rooms = list(dict.fromkeys(circuit.room_ids or [""]))
        room_keys_by_circuit[circuit.circuit_id] = (
            [rooms[index % len(rooms)] for index in range(quantity)] if quantity is not None else rooms
        )
        if existing_by_circuit.get(circuit.circuit_id):
            continue
        for room_key in room_keys_by_circuit[circuit.circuit_id]:
            key = (circuit.floor_number, room_key)
            circuit_counts_by_room[key] = circuit_counts_by_room.get(key, 0) + 1

    circuit_index_by_room: dict[tuple[int, str], int] = {}
    for circuit in circuits:
        source_ref: _ElectricalProjectionRef = {
            "source_table": "scaffold.electrical_topology_model",
            "source_id": circuit.circuit_id,
            "source_field": (
                "circuits.circuit_id/description/load_type/phase/poles/load_va/"
                "demand_load_va/current_a/breaker_type/breaker_a/ic_ka/"
                "wire_size_mm2/conductor_count/ground_wire_mm2/wire_label/"
                "conduit_label/conduit_size_mm/route_length_m/voltage_drop_pct/"
                "rcd_type/requires_rcd"
            ),
            "source_status": circuit.source_status,
            "source_model_hash": model_hash,
            "calculation_source_ref": dict(circuit.source_ref),
        }
        existing = existing_by_circuit.get(circuit.circuit_id, [])
        if existing:
            quantity = _calculated_dedicated_quantity(circuit)
            if quantity is not None:
                actual = sum(device.device_type == _device_type(circuit) for device in existing)
                if actual != quantity:
                    raise ValueError(
                        f"CAD_SOURCE_QUANTITY_MISMATCH: circuit {circuit.circuit_id} {_device_type(circuit)} "
                        f"expected={quantity} actual={actual}; regenerate the calculation-owned drawing projection"
                    )
            for device in existing:
                physical_floor: int | None = circuit.floor_number
                if device.properties.get("stair_shaft_id"):
                    rows = input_data.calc_results.get("electrical", {}).get("circuits", [])
                    matching = [row for row in rows if row.get("circuit_id") == circuit.circuit_id]
                    group = matching[0].get("stair_lighting_group") if len(matching) == 1 else None
                    if (not group or device.room_id is not None
                            or device.properties.get("control_group_id") != group.get("control_group_id")
                            or device.properties.get("stair_shaft_id") != group.get("stair_shaft_id")
                            or device.properties.get("stair_geometry_sha256") != group.get("stair_geometry_sha256")
                            or circuit.floor_number != group.get("owner_floor_number")):
                        raise ValueError(f"CAD_STAIR_SOURCE_SCOPE_CONFLICT: {device.id}")
                    locations = [row for row in group["floor_locations"]
                                 if row["floor_number"] == device.floor_number
                                 and row["landing_id"] == device.properties.get("landing_id")]
                    anchor_name = {"light": "light_anchor_m", "switch": "switch_anchor_m"}.get(device.device_type)
                    if len(locations) != 1 or anchor_name is None:
                        raise ValueError(f"CAD_STAIR_PHYSICAL_FLOOR_CONFLICT: {device.id}")
                    anchor = locations[0][anchor_name]
                    if device.properties.get("landing_wall_review") == "wall_face/1":
                        # The preliminary landing point remains part of the source. The routed
                        # terminal is the physical projection on its identified wall.
                        routed = [item for item in input_data.calc_results["electrical"]["coordination_devices"]
                                  if item["id"] == str(device.id) and item["type"] == "switch"
                                  and item["circuit_id"] == circuit.circuit_id
                                  and item["floor_id"] == locations[0]["floor_id"]
                                  and item["host_wall_id"] == device.host_wall_segment_id]
                        if (not device.host_wall_segment_id or device.device_type != "switch" or len(routed) != 1
                                or device.properties.get("planning_anchor_m") != anchor):
                            raise ValueError(f"CAD_STAIR_WALL_SOURCE_CONFLICT: {device.id}")
                        anchor = routed[0]
                    if (not math.isclose(device.x_mm, anchor["x_m"] * 1000, abs_tol=.001)
                            or not math.isclose(device.y_mm, anchor["y_m"] * 1000, abs_tol=.001)):
                        raise ValueError(f"CAD_STAIR_SOURCE_POSITION_CONFLICT: {device.id}")
                    physical_floor = device.floor_number
                projected_ref = source_ref
                if (device.source_ref.get("source_table") == source_ref["source_table"]
                        and device.source_ref.get("source_id") == circuit.circuit_id
                        and device.source_ref.get("placement_basis") == "deterministic_room_inset"):
                    projected_ref = {**source_ref, "source_status": "derived_preliminary",
                                     "placement_basis": "deterministic_room_inset",
                                     "room_id": device.room_id or None}
                persisted_ref = _original_persisted_source_ref(device.source_ref, projected_ref)
                mapped.append(
                    replace(
                        device,
                        label=device.label or circuit.circuit_id,
                        floor_number=physical_floor,
                        source_status=projected_ref["source_status"],
                        circuit_id=circuit.circuit_id,
                        circuit_no=circuit.circuit_no,
                        phase=circuit.phase,
                        breaker_a=circuit.breaker_a,
                        wire_size_mm2=circuit.wire_size_mm2,
                        conductor_count=circuit.conductor_count,
                        ground_wire_mm2=circuit.ground_wire_mm2,
                        load_va=circuit.load_va,
                        description=circuit.description,
                        load_type=circuit.load_type,
                        poles=circuit.poles,
                        current_a=circuit.current_a,
                        breaker_type=circuit.breaker_type,
                        ic_ka=circuit.ic_ka,
                        demand_factor=circuit.demand_factor,
                        demand_load_va=circuit.demand_load_va,
                        wire_label=circuit.wire_label,
                        conduit_label=circuit.conduit_label,
                        conduit_size_mm=circuit.conduit_size_mm,
                        route_length_m=circuit.route_length_m,
                        voltage_drop_pct=circuit.voltage_drop_pct,
                        rcd_type=circuit.rcd_type,
                        requires_rcd=circuit.requires_rcd,
                        source_ref={**projected_ref, **({"persisted_source_ref": persisted_ref}
                                                   if persisted_ref else {})},
                    )
                )
            continue

        instance_index_by_room: dict[str, int] = {}
        for room_key in room_keys_by_circuit[circuit.circuit_id]:
            instance_index = instance_index_by_room.get(room_key, 0)
            instance_index_by_room[room_key] = instance_index + 1
            key = (circuit.floor_number, room_key)
            circuit_index = circuit_index_by_room.get(key, 0)
            circuit_index_by_room[key] = circuit_index + 1
            x_mm, y_mm = _derived_room_point(
                composition.floors,
                floor_number=circuit.floor_number,
                room_id=room_key,
                index=circuit_index,
                count=circuit_counts_by_room[key],
            )
            mapped.append(
                DXFDeviceInput(
                    id=_semantic_uuid(
                        input_data.design_run_id,
                        "electrical-device",
                        f"{circuit.circuit_id}:{room_key or 'floor'}"
                        + (f":instance-{instance_index + 1}" if instance_index else ""),
                    ),
                    device_type=_device_type(circuit),
                    mounting=(
                        "ceiling"
                        if "light" in circuit.load_type.lower()
                        else "wall"
                    ),
                    x_mm=x_mm,
                    y_mm=y_mm,
                    label=circuit.circuit_id,
                    floor_number=circuit.floor_number,
                    room_id=room_key or None,
                    source_status="derived_preliminary",
                    circuit_id=circuit.circuit_id,
                    circuit_no=circuit.circuit_no,
                    phase=circuit.phase,
                    breaker_a=circuit.breaker_a,
                    wire_size_mm2=circuit.wire_size_mm2,
                    conductor_count=circuit.conductor_count,
                    ground_wire_mm2=circuit.ground_wire_mm2,
                    load_va=circuit.load_va,
                    description=circuit.description,
                    load_type=circuit.load_type,
                    poles=circuit.poles,
                    current_a=circuit.current_a,
                    breaker_type=circuit.breaker_type,
                    ic_ka=circuit.ic_ka,
                    demand_factor=circuit.demand_factor,
                    demand_load_va=circuit.demand_load_va,
                    wire_label=circuit.wire_label,
                    conduit_label=circuit.conduit_label,
                    conduit_size_mm=circuit.conduit_size_mm,
                    route_length_m=circuit.route_length_m,
                    voltage_drop_pct=circuit.voltage_drop_pct,
                    rcd_type=circuit.rcd_type,
                    requires_rcd=circuit.requires_rcd,
                    source_ref={
                        **source_ref,
                        "source_status": "derived_preliminary",
                        "placement_basis": "deterministic_room_inset",
                        "room_id": room_key or None,
                    },
                )
            )
    panels = [device for device in composition.devices if device.device_type == "distribution_panel"]
    electrical = input_data.calc_results.get("electrical") or {}
    panel = electrical.get("service_panel_placement")
    if isinstance(panel, dict):
        if len(panels) != 1:
            raise ValueError("CAD_SERVICE_PANEL_SOURCE_QUANTITY_MISMATCH")
        saved = panels[0]
        if (saved.floor_number != 1 or saved.label != topology.panel_id or saved.label != panel["panel_id"]
                or saved.room_id != panel["room_id"] or saved.host_wall_segment_id != panel["host_wall_segment_id"]
                or not math.isclose(saved.x_mm, 1000 * panel["x_m"], abs_tol=0.1)
                or not math.isclose(saved.y_mm, 1000 * panel["y_m"], abs_tol=0.1)):
            raise ValueError("CAD_SERVICE_PANEL_SOURCE_PLACEMENT_MISMATCH")
        mapped.append(saved)
    mapped.extend(
        _map_solar_topology_devices(
            input_data,
            composition,
            topology.devices,
            model_hash,
        )
    )
    return sorted(
        mapped,
        key=lambda device: (
            device.floor_number or 0,
            device.circuit_id or device.topology_device_id or "",
            str(device.id),
        ),
    )


def _calculated_site_projection(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    circuit: ElectricalCircuitModel,
    model_hash: str,
) -> list[DXFDeviceInput]:
    """Restore missing site projections from frozen locations, never a room grid."""
    quantity = _calculated_dedicated_quantity(circuit)
    if quantity is None:
        return []
    rows = [row for row in _discipline_rows(input_data, "electrical", "circuits")
            if isinstance(row, dict) and str(row.get("circuit_id")) == circuit.circuit_id]
    if not any("spatial_placements" in row for row in rows):
        return []
    if len(rows) != 1:
        raise ValueError(f"CAD_SOURCE_SPATIAL_SOURCE_AMBIGUOUS: {circuit.circuit_id}")
    raw = rows[0]
    locations = raw["spatial_placements"]
    if not isinstance(locations, list) or any(not isinstance(row, dict) for row in locations):
        raise ValueError(f"CAD_SOURCE_SPATIAL_SOURCE_INVALID: {circuit.circuit_id}")
    if len(locations) != quantity or raw.get("quantity") != quantity:
        raise ValueError(f"CAD_SOURCE_SPATIAL_QUANTITY_MISMATCH: {circuit.circuit_id}")
    for location in locations:
        for key in ("x_m", "y_m"):
            value = location.get(key)
            try:
                valid = not isinstance(value, bool) and math.isfinite(float(value))
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"CAD_SOURCE_SPATIAL_POSITION_INVALID: {circuit.circuit_id}.{key}") from exc
            if not valid:
                raise ValueError(f"CAD_SOURCE_SPATIAL_POSITION_INVALID: {circuit.circuit_id}.{key}")

    from app.services.electrical_placement_model import build_electrical_placement_model

    placement = build_electrical_placement_model(
        design_run_id=input_data.design_run_id, circuits=[raw],
        rooms=input_data.rooms, source_model_hash=model_hash,
    )
    if placement.issues or len(placement.placements) != quantity:
        raise ValueError(f"CAD_SOURCE_SPATIAL_PROJECTION_INCOMPLETE: {circuit.circuit_id}: {placement.issues}")
    floors = {str(floor.floor_id): floor.floor_number for floor in composition.floors}
    restored = []
    for draft in placement.placements:
        draft_floor = floors.get(draft.floor_id) if draft.floor_id is not None else None
        if draft_floor != circuit.floor_number:
            raise ValueError(f"CAD_SOURCE_SPATIAL_FLOOR_MISMATCH: {circuit.circuit_id}: {draft.floor_id}")
        restored.append(DXFDeviceInput(
            id=draft.id, device_type=draft.device_type, mounting=draft.mounting,
            x_mm=draft.x_m * 1000.0, y_mm=draft.y_m * 1000.0,
            label=draft.label, floor_number=circuit.floor_number, room_id=draft.room_id,
            source_status=draft.source_status, circuit_id=circuit.circuit_id,
            properties=deepcopy(draft.properties),
        ))
    return restored


def _map_solar_topology_devices(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    topology_devices: list[ElectricalDeviceModel],
    model_hash: str,
) -> list[DXFDeviceInput]:
    """Project calculated Solar devices into the editable E-SLD contract.

    These rows are semantic diagram entities, not floor-plan placements.  The
    dedicated E-SLD renderer lays them out from topology ports; the coordinates
    here only preserve a deterministic service-zone anchor for the DrawingSet.
    """

    solar_devices = [
        device
        for device in topology_devices
        if device.device_id.startswith("PV-")
    ]
    if not solar_devices:
        return []

    floor_number = min(
        (floor.floor_number for floor in composition.floors),
        default=1,
    )
    anchor_x, anchor_y = _derived_room_point(
        composition.floors,
        floor_number=floor_number,
        room_id="",
        index=0,
        count=1,
    )
    mapped: list[DXFDeviceInput] = []
    for index, device in enumerate(solar_devices):
        source_status = str(device.source_status or "needs_data")
        mapped.append(
            DXFDeviceInput(
                id=_semantic_uuid(
                    input_data.design_run_id,
                    "electrical-topology-device",
                    device.device_id,
                ),
                device_type=device.semantic_type,
                mounting="diagram",
                x_mm=anchor_x + index * 500.0,
                y_mm=anchor_y,
                label=device.label,
                floor_number=floor_number,
                source_status=source_status,
                topology_device_id=device.device_id,
                semantic_type=device.semantic_type,
                properties={
                    **dict(device.attributes),
                    "render_scope": "electrical_sld",
                },
                source_ref={
                    "source_table": "scaffold.electrical_topology_model",
                    "source_id": device.device_id,
                    "source_field": "devices.device_id/semantic_type/attributes",
                    "source_status": source_status,
                    "source_model_hash": model_hash,
                    "calculation_source_ref": dict(device.source_ref),
                },
            )
        )
    return mapped


def _map_sanitary_fixtures(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    model_fixtures: list[SanitaryFixture],
    model_hash: str,
) -> list[DXFFixtureInput]:
    existing_by_semantic_id = {
        str(fixture.fixture_id): fixture
        for fixture in composition.fixtures
        if fixture.fixture_id
    }
    mapped: list[DXFFixtureInput] = []
    for fixture in model_fixtures:
        existing = existing_by_semantic_id.get(fixture.fixture_id)
        if (existing is not None and existing.catalog_ref and fixture.catalog_ref
                and str(existing.catalog_ref) != fixture.catalog_ref):
            raise ValueError(f"Sanitary fixture {fixture.fixture_id} has conflicting catalog sources")
        source_ref = {
            "source_table": "scaffold.sanitary_route_model",
            "source_id": fixture.fixture_id,
            "source_field": "fixtures.fixture_id/type/room/coordinate/diameter",
            "display_id": fixture.display_id,
            "source_status": fixture.source_status,
            "source_model_hash": model_hash,
            "calculation_source_ref": dict(fixture.source_ref),
            "presentation_source": dict(fixture.presentation),
        }
        if existing is not None:
            persisted_ref = _original_persisted_source_ref(existing.source_ref, source_ref)
            mapped.append(
                replace(
                    existing,
                    fixture_id=fixture.fixture_id,
                    fixture_type=fixture.fixture_type,
                    x_mm=fixture.x_m * 1000.0,
                    y_mm=fixture.y_m * 1000.0,
                    floor_number=fixture.floor_number,
                    room_id=fixture.room_id,
                    drain_size_mm=float(fixture.drain_diameter_mm),
                    supply_size_mm=float(fixture.supply_diameter_mm),
                    vent_size_mm=float(fixture.vent_diameter_mm),
                    dfu=float(fixture.dfu),
                    wsfu=float(fixture.wsfu),
                    slope_label=fixture.slope_label,
                    source_status=fixture.source_status,
                    presentation=dict(fixture.presentation),
                    catalog_ref=fixture.catalog_ref or existing.catalog_ref,
                    source_ref={**source_ref, **({"persisted_source_ref": persisted_ref}
                                                if persisted_ref is not None else {})},
                )
            )
            continue
        mapped.append(
            DXFFixtureInput(
                id=_semantic_uuid(
                    input_data.design_run_id,
                    "sanitary-fixture",
                    fixture.fixture_id,
                ),
                fixture_id=fixture.fixture_id,
                fixture_type=fixture.fixture_type,
                x_mm=fixture.x_m * 1000.0,
                y_mm=fixture.y_m * 1000.0,
                floor_number=fixture.floor_number,
                room_id=fixture.room_id,
                drain_size_mm=float(fixture.drain_diameter_mm),
                supply_size_mm=float(fixture.supply_diameter_mm),
                vent_size_mm=float(fixture.vent_diameter_mm),
                dfu=float(fixture.dfu),
                wsfu=float(fixture.wsfu),
                slope_label=fixture.slope_label,
                source_status=fixture.source_status,
                presentation=dict(fixture.presentation),
                rotation_deg=float(fixture.presentation.get("rotation_deg", 0.0)),
                source_ref=source_ref,
                catalog_ref=fixture.catalog_ref,
            )
        )
    return sorted(mapped, key=lambda fixture: (fixture.floor_number or 0, fixture.fixture_id or ""))


def _map_sanitary_routes(
    input_data: GeneratorInput,
    composition: DXFCompositionInput,
    segments: list[SanitarySegment],
    model_hash: str,
) -> list[DXFRouteInput]:
    existing_by_semantic_id = {
        str(route.source_route_id): route
        for route in composition.routes
        if route.source_route_id
    }
    mapped: list[DXFRouteInput] = []
    for segment in segments:
        existing = existing_by_semantic_id.get(segment.segment_id)
        route_id = (
            existing.route_id
            if existing is not None
            else _semantic_uuid(
                input_data.design_run_id,
                "sanitary-route",
                segment.segment_id,
            )
        )
        source_ref = {
            "source_table": "scaffold.sanitary_route_model",
            "source_id": segment.segment_id,
            "source_field": "segments.system_class/points/elevations_m/diameter/slope/fixture_id",
            "display_id": segment.display_id,
            "source_status": segment.source_status,
            "source_model_hash": model_hash,
            "calculation_source_ref": dict(segment.source_ref),
        }
        if existing is not None:
            persisted_ref = _original_persisted_source_ref(existing.source_ref, source_ref)
            if persisted_ref is not None:
                source_ref["persisted_source_ref"] = persisted_ref
        vertices: list[dict[str, float | str]] = []
        for index, point in enumerate(segment.points):
            vertex: dict[str, float | str] = {
                "role": "start" if index == 0 else "end" if index == len(segment.points) - 1 else "turn",
                "x_mm": point[0] * 1000.0,
                "y_mm": point[1] * 1000.0,
            }
            elevation = segment.elevations_m[index] if segment.elevations_m else None
            if elevation is not None:
                vertex["z_mm"] = elevation * 1000.0
            vertices.append(vertex)
        mapped.append(
            DXFRouteInput(
                route_id=route_id,
                source_route_id=segment.segment_id,
                route_type=canonical_dxf_route_type(segment.system_class),
                diameter_mm=float(segment.diameter_mm),
                slope_percent=sanitary_slope_percent(segment.slope_label),
                vertices=vertices,
                floor_number=segment.floor_number,
                material=segment.material,
                label=segment.label,
                fixture_id=segment.fixture_id,
                direction_label=segment.direction_label,
                start_floor_number=segment.start_floor_number,
                end_floor_number=segment.end_floor_number,
                source_status=segment.source_status,
                source_ref=source_ref,
            )
        )
    return sorted(mapped, key=lambda route: (route.floor_number or 0, route.source_route_id or ""))


def _derived_room_point(
    floors: Iterable[DXFFloorInput],
    *,
    floor_number: int,
    room_id: str,
    index: int,
    count: int,
) -> tuple[float, float]:
    floor = next(
        (candidate for candidate in floors if candidate.floor_number == floor_number),
        None,
    )
    if floor is None:
        raise ValueError(f"Electrical circuit references missing floor {floor_number}.")
    room = next(
        (
            candidate
            for candidate in floor.rooms
            if str(_value(candidate, "id") or "") == room_id
        ),
        floor.rooms[0] if floor.rooms else None,
    )
    if room is None:
        raise ValueError(
            f"Electrical circuit on floor {floor_number} has no room geometry."
        )
    min_x, min_y, max_x, max_y = _room_bounds_mm(room)
    columns = max(1, math.ceil(math.sqrt(max(count, 1))))
    rows = max(1, math.ceil(max(count, 1) / columns))
    column = index % columns
    row = index // columns
    return (
        min_x + ((column + 1) / (columns + 1)) * (max_x - min_x),
        min_y + ((row + 1) / (rows + 1)) * (max_y - min_y),
    )


def _room_bounds_mm(room: Any) -> tuple[float, float, float, float]:
    vertices = _value(room, "boundary_vertices", [])
    points = [
        (float(point[0]), float(point[1]))
        for point in vertices
        if isinstance(point, (list, tuple)) and len(point) >= 2
    ]
    if points:
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        return min(xs), min(ys), max(xs), max(ys)
    x_m = float(_value(room, "x", 0.0) or 0.0)
    y_m = float(_value(room, "y", 0.0) or 0.0)
    width_m = float(_value(room, "width_m", 0.0) or 0.0)
    length_m = float(_value(room, "length_m", 0.0) or 0.0)
    if width_m <= 0 or length_m <= 0:
        raise ValueError("Room geometry cannot place an electrical circuit symbol.")
    return (
        x_m * 1000.0,
        y_m * 1000.0,
        (x_m + width_m) * 1000.0,
        (y_m + length_m) * 1000.0,
    )


def _device_type(circuit: ElectricalCircuitModel) -> str:
    if circuit.load_type == "ventilation_fan":
        return "ventilation_fan"
    text = f"{circuit.load_type} {circuit.description}".lower()
    for keyword, device_type in (
        ("light", "light_fixture"),
        ("receptacle", "receptacle"),
        ("outlet", "receptacle"),
        ("pump", "pump"),
        ("motor", "motor"),
        ("heater", "water_heater"),
        ("air", "air_conditioner"),
        ("hvac", "air_conditioner"),
        ("ev", "ev_charger"),
        ("solar", "solar_inverter"),
    ):
        if keyword in text:
            return device_type
    return "electrical_load"


def _original_persisted_source_ref(prior: dict[str, Any], current: Mapping[str, object]) -> dict[str, Any] | None:
    """Remove only identical projection wrappers; retain actual source history."""
    seen = set()
    while {key: value for key, value in prior.items() if key != "persisted_source_ref"} == current:
        if id(prior) in seen:
            raise ValueError("CAD_SOURCE_PROVENANCE_CYCLE: repeated projection reference")
        seen.add(id(prior))
        if "persisted_source_ref" not in prior:
            return None
        parent = prior["persisted_source_ref"]
        if not isinstance(parent, dict):
            raise ValueError("CAD_SOURCE_PROVENANCE_INVALID: persisted source reference must be an object")
        prior = parent
    return dict(prior)


def _calculated_dedicated_quantity(circuit: ElectricalCircuitModel) -> int | None:
    """Served rooms do not multiply a calculated physical equipment count."""
    if _device_type(circuit) not in {"pump", "motor", "water_heater", "air_conditioner", "ev_charger",
                                     "ventilation_fan"}:
        return None
    raw = circuit.source_ref.get("quantity")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = math.nan
    if isinstance(raw, bool) or not math.isfinite(value) or value < 1 or not value.is_integer():
        raise ValueError(f"CAD_SOURCE_QUANTITY_INVALID: circuit {circuit.circuit_id} requires a positive whole count")
    return int(value)


def _semantic_uuid(run_id: uuid.UUID, entity_type: str, semantic_id: str) -> uuid.UUID:
    return uuid.uuid5(_ENTITY_NAMESPACE, f"{run_id}:{entity_type}:{semantic_id}")


def _has_electrical_source(input_data: GeneratorInput) -> bool:
    return bool(_discipline_rows(input_data, "electrical", "circuits"))


def _has_sanitary_source(input_data: GeneratorInput) -> bool:
    return bool(_discipline_rows(input_data, "sanitary", "fixtures"))


def _discipline_rows(
    input_data: GeneratorInput,
    discipline: str,
    key: str,
) -> list[Any]:
    for source in (input_data.calc_results, input_data.house_ledger):
        raw_discipline = source.get(discipline) if isinstance(source, dict) else None
        rows = raw_discipline.get(key) if isinstance(raw_discipline, dict) else None
        if isinstance(rows, list) and rows:
            return rows
    return []


def _value(entity: Any, key: str, default: Any = None) -> Any:
    if isinstance(entity, dict):
        return entity.get(key, default)
    return getattr(entity, key, default)


__all__ = ["synchronize_dxf_composition_with_mep"]
