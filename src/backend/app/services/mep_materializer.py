"""Persist design-run MEP calculation rows for source-consistent documents."""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Room
from app.models.discipline import (
    ElectricalCircuit,
    ElectricalCircuitLoad,
    ElectricalLoad,
    PlumbingFixture,
    PlumbingSegment,
)
from app.models.run_results import DesignRun
from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.sanitary_route_model import build_sanitary_route_model


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _room_for_record(record: dict[str, Any], rooms: Sequence[Room]) -> Room:
    room_by_id = {str(room.id): room for room in rooms}
    for room_id in record.get("room_ids", []):
        if str(room_id) in room_by_id:
            return room_by_id[str(room_id)]
    direct = record.get("room_id")
    if direct is not None and str(direct) in room_by_id:
        return room_by_id[str(direct)]
    floor_number = int(record.get("floor_number", 1) or 1)
    for room in rooms:
        if room.floor and int(room.floor.floor_number) == floor_number:
            return room
    if not rooms:
        raise ValueError("MEP materialization requires at least one persisted room.")
    return rooms[0]


def _segment_length(points: list[tuple[float, float]]) -> float:
    return float(sum(
        math.hypot(end[0] - start[0], end[1] - start[1])
        for start, end in zip(points, points[1:], strict=False)
    ))


def _slope_percent(label: str | None) -> float | None:
    if not label:
        return None
    if ":" in label:
        left, right = label.split(":", 1)
        try:
            return float(left) / float(right) * 100.0
        except (TypeError, ValueError, ZeroDivisionError):
            return None
    try:
        return float(label.rstrip("%"))
    except ValueError:
        return None


def _lineage(
    *,
    design_basis_hash: str,
    source_model_hash: str,
) -> dict[str, Any]:
    return {
        "design_basis_hash": design_basis_hash,
        "source_model_hash": source_model_hash,
        "requires_engineer_signoff": True,
        "engineer_signoff_status": "pending",
    }


def _room_payload(rooms: Sequence[Room]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(room.id),
            "name": room.name,
            "type": room.room_type,
            "floor_number": int(room.floor.floor_number) if room.floor else 1,
            "width": float(room.width_m) if room.width_m is not None else None,
            "length": float(room.length_m) if room.length_m is not None else None,
            "area_sqm": float(room.area_sqm) if room.area_sqm is not None else None,
        }
        for room in rooms
    ]


async def materialize_mep_results(
    db: AsyncSession,
    *,
    design_run: DesignRun,
    rooms: Sequence[Room],
    calc_results: dict[str, Any],
    design_basis_hash: str,
) -> dict[str, int]:
    """Atomically dual-write typed MEP rows from one immutable source snapshot."""
    async with db.begin_nested():
        return await _materialize_mep_results(
            db,
            design_run=design_run,
            rooms=rooms,
            calc_results=calc_results,
            design_basis_hash=design_basis_hash,
        )


async def _materialize_mep_results(
    db: AsyncSession,
    *,
    design_run: DesignRun,
    rooms: Sequence[Room],
    calc_results: dict[str, Any],
    design_basis_hash: str,
) -> dict[str, int]:
    room_payload = _room_payload(rooms)
    electrical = calc_results.get("electrical", {})
    sanitary = calc_results.get("sanitary", {})
    circuits = electrical.get("circuits", []) if isinstance(electrical, dict) else []
    fixtures = sanitary.get("fixtures", []) if isinstance(sanitary, dict) else []
    wet_room_types = {"bathroom", "toilet", "wc", "restroom", "kitchen", "pantry"}
    has_sanitary_source = bool(fixtures) or any(
        str(room.room_type).lower() in wet_room_types for room in rooms
    )
    generator_input = GeneratorInput(
        project_id=design_run.project_id,
        project_name="",
        project_code="",
        design_run_id=design_run.id,
        spec_version=1,
        rooms=room_payload,
        calc_results=calc_results,
        house_ledger={
            "architecture": {"rooms": room_payload},
            "electrical": electrical if isinstance(electrical, dict) else {},
            "sanitary": sanitary if isinstance(sanitary, dict) else {},
        },
    )
    electrical_model_hash = ""
    if circuits:
        topology_model, _panel_model = build_electrical_models(generator_input)
        electrical_model_hash = str(topology_model.to_payload()["model_hash"])
    route_model = build_sanitary_route_model(generator_input) if has_sanitary_source else None
    sanitary_model_hash = (
        str(route_model.to_payload()["model_hash"]) if route_model is not None else ""
    )

    circuit_ids = select(ElectricalCircuit.id).where(
        ElectricalCircuit.design_run_id == design_run.id
    )
    await db.execute(
        delete(ElectricalCircuitLoad).where(
            ElectricalCircuitLoad.circuit_id.in_(circuit_ids)
        )
    )
    for model in (ElectricalCircuit, ElectricalLoad, PlumbingFixture, PlumbingSegment):
        await db.execute(delete(model).where(model.design_run_id == design_run.id))

    electrical_count = 0
    for row in (item for item in circuits if isinstance(item, dict)):
        room = _room_for_record(row, rooms)
        load = ElectricalLoad(
            project_id=design_run.project_id,
            room_id=room.id,
            floor_id=room.floor_id,
            design_run_id=design_run.id,
            load_type=str(row.get("type") or "general"),
            quantity=1,
            source="calculator",
            load_code=str(row.get("circuit_id") or ""),
            name=str(row.get("description") or row.get("name") or "Electrical load"),
            connected_load_w=_decimal(row.get("power_w")),
            connected_load_va=_decimal(row.get("connected_load_va")),
            demand_factor=_decimal(row.get("demand_factor")),
            demand_load_va=_decimal(row.get("demand_load_va")),
            voltage_v=_decimal(electrical.get("voltage_ln", 230)),
            phase=str(row.get("phase") or "L1"),
            power_factor=_decimal(row.get("power_factor", 0.85)),
            is_dedicated=bool(row.get("type") in {"water_heater", "air_conditioner", "pump", "ev_charger"}),
            requires_rcd=bool(row.get("requires_rcd", False)),
            source_status=str(row.get("source_status") or "needs_data"),
            properties={
                "source_ref": row.get("source_ref", {}),
                "room_ids": row.get("room_ids", []),
                "lineage": _lineage(
                    design_basis_hash=design_basis_hash,
                    source_model_hash=electrical_model_hash,
                ),
            },
        )
        db.add(load)
        await db.flush()
        circuit = ElectricalCircuit(
            project_id=design_run.project_id,
            room_id=room.id,
            floor_id=room.floor_id,
            design_run_id=design_run.id,
            circuit_label=str(row.get("circuit_id") or f"C-{electrical_count + 1:02d}"),
            circuit_type=str(row.get("type") or "general"),
            breaker_amps=int(float(row.get("breaker_a") or row.get("mcb_a") or 0)),
            cable_spec=f"{row.get('wire_mm2', 0)} mm2 Cu",
            panel_id=str(electrical.get("panel_id") or "LP-1"),
            phase=str(row.get("phase") or "L1"),
            poles=int(row.get("poles", 1) or 1),
            connected_load_va=_decimal(row.get("connected_load_va")),
            demand_load_va=_decimal(row.get("demand_load_va")),
            wire_size_mm2=_decimal(row.get("wire_mm2")),
            ground_size_mm2=_decimal(row.get("ground_wire_mm2")),
            conduit_size_mm=_decimal(row.get("conduit_size_mm")),
            conduit_fill_pct=_decimal(row.get("conduit_fill_pct")),
            conduit_within_limit=row.get("conduit_within_limit"),
            route_length_m=_decimal(row.get("route_length_m")),
            voltage_drop_pct=_decimal(row.get("voltage_drop_pct")),
            rcd_type=str(row.get("rcd_type") or "MCB"),
            interrupting_capacity_ka=_decimal(row.get("ic_ka", 6.0)),
            source_status=str(row.get("source_status") or "needs_data"),
            result_json={
                **dict(row),
                "lineage": _lineage(
                    design_basis_hash=design_basis_hash,
                    source_model_hash=electrical_model_hash,
                ),
            },
        )
        db.add(circuit)
        await db.flush()
        db.add(ElectricalCircuitLoad(circuit_id=circuit.id, load_id=load.id))
        electrical_count += 1

    fixture_count = 0
    for row in (item for item in fixtures if isinstance(item, dict)):
        room = _room_for_record(row, rooms)
        db.add(
            PlumbingFixture(
                project_id=design_run.project_id,
                room_id=room.id,
                floor_id=room.floor_id,
                design_run_id=design_run.id,
                fixture_type=str(row.get("fixture_type") or "unknown"),
                quantity=1,
                source="calculator",
                fixture_code=str(row.get("fixture_id") or f"FX-{fixture_count + 1:03d}"),
                wsfu=_decimal(row.get("wsfu")),
                dfu=_decimal(row.get("dfu")),
                supply_size_mm=_decimal(row.get("supply_diameter_mm")),
                drain_size_mm=_decimal(row.get("drain_diameter_mm")),
                vent_size_mm=_decimal(row.get("vent_diameter_mm")),
                source_status=str(row.get("source_status") or "needs_data"),
                properties={
                    "source_ref": row.get("source_ref", {}),
                    "slope_label": row.get("slope_label"),
                    "lineage": _lineage(
                        design_basis_hash=design_basis_hash,
                        source_model_hash=sanitary_model_hash,
                    ),
                },
            )
        )
        fixture_count += 1

    segment_count = 0
    if route_model is not None:
        fixture_rooms = {fixture.fixture_id: fixture.room_id for fixture in route_model.fixtures}
        for segment in route_model.segments:
            room = _room_for_record(
                {"room_id": fixture_rooms.get(segment.fixture_id or "")},
                rooms,
            )
            db.add(
                PlumbingSegment(
                    project_id=design_run.project_id,
                    room_id=room.id,
                    floor_id=room.floor_id,
                    design_run_id=design_run.id,
                    pipe_material=segment.material,
                    diameter_mm=_decimal(segment.diameter_mm) or Decimal("0"),
                    length_m=_decimal(round(_segment_length(segment.points), 3)) or Decimal("0"),
                    segment_type=segment.system_class,
                    slope_percent=_decimal(_slope_percent(segment.slope_label)),
                    flow_basis={
                        "fixture_id": segment.fixture_id,
                        "direction": segment.direction_label,
                        "lineage": _lineage(
                            design_basis_hash=design_basis_hash,
                            source_model_hash=sanitary_model_hash,
                        ),
                    },
                    source_status=segment.source_status,
                    properties={
                        "segment_id": segment.segment_id,
                        "label": segment.label,
                        "fixture_id": segment.fixture_id,
                        "floor_number": segment.floor_number,
                        "start_floor_number": segment.start_floor_number,
                        "end_floor_number": segment.end_floor_number,
                        "points": [
                            {"x_m": point[0], "y_m": point[1]}
                            for point in segment.points
                        ],
                        "source_ref": segment.source_ref,
                        "lineage": _lineage(
                            design_basis_hash=design_basis_hash,
                            source_model_hash=sanitary_model_hash,
                        ),
                    },
                )
            )
            segment_count += 1

    await db.flush()
    return {
        "electrical_circuits": electrical_count,
        "sanitary_fixtures": fixture_count,
        "sanitary_segments": segment_count,
    }
