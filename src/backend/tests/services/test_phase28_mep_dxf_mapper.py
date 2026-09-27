"""Phase 28 MEP-to-DXF parity and variation oracles."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import re
import uuid
import zipfile
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import ezdxf
import pytest
from ezdxf import bbox
from openpyxl import load_workbook
from pypdf import PdfReader

from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.layout_engine import (
    generate_layout,
    select_layout_variant,
)
from app.services.calculators.room_program import build_residential_room_program
from app.services.cross_artifact_trace import (
    build_electrical_artifact_trace,
    build_engineer_package_parity,
    sanitary_slope_percent,
)
from app.services.design_runs import _attach_calculation_evidence
from app.services.generators.base import (
    DXFCompositionInput,
    DXFFloorInput,
    DXFFootingInput,
    DXFRoofInput,
    DXFSectionLineInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.cad_rendered_drafting_gate import _model_metrics
from app.services.generators.cad_truth_gate import (
    build_discipline_cad_truth_report,
)
from app.services.generators.dxf_generator import ArchitecturalDetailContributor, DXFGenerator
from app.services.generators.discipline_dxf_package import (
    _move_room_dimensions_outside_adjacent_rooms,
    _select_sanitary_entities,
    _wet_room_detail_source,
)
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.mep_dxf_mapper import (
    synchronize_dxf_composition_with_mep,
)
from app.services.generators.sanitary_route_model import (
    build_sanitary_route_model,
)
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.sld_generator import SLDGenerator
from app.services.mep_design_basis import build_mep_design_basis
from app.services.mep_geometry_enrichment import (
    enrich_mep_calculations_with_geometry,
)


@pytest.mark.asyncio
async def test_persisted_floor_pdf_and_dxf_share_overall_wall_bounds() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    dxf = await DXFGenerator().generate(input_data)
    pdf = await FloorPlanPDFGenerator().generate(input_data)

    report = verify_dxf_zip_quality(
        dxf.content,
        floor_plan_pdf_bytes=pdf.content,
    )
    assert report["verdict"] == "PASS", report.get("errors")


def test_room_dimension_moves_out_of_adjacent_room_without_changing_measurement() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    for marker, bounds in (
        ("object-5", (0.0, -6100.0, 2800.0, -3700.0)),
        ("object-6", (0.0, -3700.0, 3800.0, 0.0)),
    ):
        left, bottom, right, top = bounds
        room = msp.add_lwpolyline(
            [(left, bottom), (right, bottom), (right, top), (left, top)],
            close=True,
        )
        room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, marker)])
    dimension = msp.add_aligned_dim(
        (0.0, -3700.0), (2800.0, -3700.0), distance=300.0
    )
    dimension.render()
    dimension.dimension.set_xdata(
        "SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-5-length")]
    )
    measured_points = (
        dimension.dimension.dxf.defpoint2,
        dimension.dimension.dxf.defpoint3,
    )

    _move_room_dimensions_outside_adjacent_rooms(list(msp))

    assert dimension.dimension.dxf.defpoint.y == pytest.approx(-6400.0)
    assert (
        dimension.dimension.dxf.defpoint2,
        dimension.dimension.dxf.defpoint3,
    ) == measured_points


def test_sanitary_projection_preserves_unrelated_architectural_furniture() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    contributor = ArchitecturalDetailContributor()
    for room_id, room_type in (("kitchen-1", "kitchen"), ("bath-1", "bathroom")):
        contributor.contribute(
            msp, room_type=room_type, room_id=room_id,
            rx=0.0, ry=0.0, rw=4000.0, rh=3000.0, audit_tag="TEST",
        )
        boundary = msp.add_lwpolyline(
            [(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
            close=True, dxfattribs={"layer": "A-ROOM"},
        )
        boundary.set_xdata("SCAFFOLD", [(1000, f"room_id={room_id}")])
    for room_id, fixture_type in (("kitchen-1", "kitchen_sink"), ("bath-1", "water_closet")):
        fixture = msp.add_circle((0, 0), 100, dxfattribs={"layer": "S-FIXT"})
        fixture.set_xdata("SCAFFOLD", [
            (1000, f"fixture_id={room_id}-{fixture_type}"),
            (1000, f"room_id={room_id}"), (1000, f"fixture_type={fixture_type}"),
        ])
    selected = _select_sanitary_entities(document, {"A-FIXT", "S-FIXT"})
    kitchen = [e for e in selected if _xdata(e).get("room_id") == "kitchen-1" and e.dxf.layer == "A-FIXT"]
    bathroom = [e for e in selected if _xdata(e).get("room_id") == "bath-1" and e.dxf.layer == "A-FIXT"]
    assert len(kitchen) == 6, "Keep both counters and four stove rings; replace only the sink"
    assert len(bathroom) == 5, "A WC source must not suppress the shower or lavatory"
    assert sum(e.dxftype() == "CIRCLE" for e in kitchen) == 4
    assert sum(e.dxftype() == "LWPOLYLINE" for e in kitchen) == 2
    assert len([e for e in selected if e.dxf.layer == "S-FIXT"]) == 2
    # Wall ownership can span an entire facade. A room ID alone does not make
    # every facade segment relevant to its enlarged detail.
    outside_wall = msp.add_line((8000, 8000), (9000, 8000), dxfattribs={"layer": "A-WALL"})
    crossing_wall = msp.add_line((0, -4000), (0, 8000), dxfattribs={"layer": "A-WALL"})
    for wall in (outside_wall, crossing_wall):
        wall.set_xdata("SCAFFOLD", [(1000, "room_id=kitchen-1")])
    outside_window = msp.add_line((8000, 8100), (9000, 8100), dxfattribs={"layer": "A-WIND"})
    outside_window.set_xdata("SCAFFOLD", [(1000, "room_id=kitchen-1")])
    for room_id in ("kitchen-1", "bath-1"):
        detail = _wet_room_detail_source(document, room_id)
        assert detail is not None and detail[2] == room_id
        assert {_xdata(entity).get("room_id") for entity in detail[0]
                if entity.dxf.layer == "S-FIXT"} == {room_id}
        assert outside_wall not in detail[0]
        assert outside_window not in detail[0]
        if room_id == "kitchen-1":
            assert crossing_wall in detail[0], "Keep source wall geometry crossing the detail crop"


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure calculator/model tests independent from DB role seeding."""


def _one_phase_spec() -> dict[str, Any]:
    return {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "50000000-0000-0000-0000-000000000001",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000002",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }


def _three_phase_spec() -> dict[str, Any]:
    return {
        "floors": 2,
        "occupants": 5,
        "solar_intent": "installed",
        "solar_system_type": "on_grid",
        "has_solar": True,
        "solar": {
            "intent": "installed",
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": 60.0,
        },
        "rooms": [
            *_one_phase_spec()["rooms"],
            {
                "id": "50000000-0000-0000-0000-000000000003",
                "name": "Bedroom 2",
                "type": "bedroom",
                "floor_number": 2,
                "width": 3.8,
                "length": 4.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000004",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.4,
                "length": 3.0,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "line_voltage": 400, "phases": 3}},
    }


def _scenario_spec(
    *,
    floors: int,
    bedrooms: int,
    bathrooms: int,
    phases: int,
    solar_intent: str,
    layout_variant: str,
) -> dict[str, Any]:
    rooms: list[dict[str, Any]] = []

    def add_room(
        name: str,
        room_type: str,
        floor_number: int,
        width: float,
        length: float,
    ) -> None:
        index = len(rooms) + 1
        rooms.append(
            {
                "id": f"51000000-0000-0000-0000-{index:012d}",
                "name": name,
                "type": room_type,
                "floor_number": floor_number,
                "width": width,
                "length": length,
            }
        )

    add_room("Living", "living_room", 1, 4.6, 5.0)
    add_room("Kitchen", "kitchen", 1, 3.4, 3.6)
    for index in range(bedrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bedroom {index + 1}",
            "bedroom",
            floor_number,
            3.4 + (index % 2) * 0.3,
            3.8,
        )
    for index in range(bathrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bathroom {index + 1}",
            "bathroom",
            floor_number,
            2.2 + (index % 2) * 0.2,
            2.8,
        )

    spec: dict[str, Any] = {
        "floors": floors,
        "occupants": max(2, bedrooms * 2),
        "rooms": rooms,
        "program": {"layout_variant": {"value": layout_variant}},
        "electrical": {
            "supply": {
                "voltage": 230,
                "line_voltage": 400 if phases == 3 else 230,
                "phases": phases,
            }
        },
        "solar_intent": solar_intent,
        "solar_system_type": "on_grid",
        "has_solar": solar_intent == "installed",
    }
    if solar_intent != "none":
        spec["solar"] = {
            "intent": solar_intent,
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "roof_area_m2": 48.0 + floors * 12.0,
            "panel_watt": 550.0,
        }
    return spec


async def _input_from_spec(spec: dict[str, Any]) -> GeneratorInput:
    snapshot = deepcopy(spec)
    snapshot["standard_profile"] = {
        "id": "phase28-mep-dxf-test",
        "version": "1",
        "rules": {},
    }
    snapshot["mep_design_basis"] = build_mep_design_basis(snapshot)
    calculated = await calculate_house(spec)
    calc_results = calculated.to_dict()

    project_id = uuid.UUID("10000000-0000-0000-0000-000000000028")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000028")
    layout_variant = select_layout_variant(snapshot, project_id)
    floors: list[DXFFloorInput] = []
    rooms: list[dict[str, Any]] = []
    room_boundary_vertices: list[dict[str, Any]] = []
    building_width_mm = 0.0
    building_length_mm = 0.0
    for floor_number in range(1, int(spec["floors"]) + 1):
        floor_rooms: list[dict[str, Any]] = []
        floor_id = uuid.uuid5(project_id, f"floor-{floor_number}")
        source_floor_rooms = [
            room
            for room in spec["rooms"]
            if int(room["floor_number"]) == floor_number
        ]
        layout = generate_layout(
            [
                {
                    **source_room,
                    "width_m": float(source_room["width"]),
                    "length_m": float(source_room["length"]),
                    "area_m2": (
                        float(source_room["width"])
                        * float(source_room["length"])
                    ),
                }
                for source_room in source_floor_rooms
            ],
            floor_id,
            f"Floor {floor_number}",
            floor_number,
            variant=layout_variant,
        )
        source_by_id = {
            str(source_room["id"]): source_room
            for source_room in source_floor_rooms
        }
        for positioned in layout.rooms:
            source_room = source_by_id[str(positioned.room_id)]
            width_m = positioned.width
            length_m = positioned.length
            x_m = positioned.x
            y_m = positioned.y
            room = {
                **source_room,
                "room_type": source_room["type"],
                "width_m": width_m,
                "length_m": length_m,
                "x": x_m,
                "y": y_m,
                "boundary_vertices": [
                    (x_m * 1000.0, y_m * 1000.0),
                    ((x_m + width_m) * 1000.0, y_m * 1000.0),
                    (
                        (x_m + width_m) * 1000.0,
                        (y_m + length_m) * 1000.0,
                    ),
                    (x_m * 1000.0, (y_m + length_m) * 1000.0),
                ],
                "source_status": "derived_preliminary",
                "source_ref": {
                    "source_path": "spec_json.rooms",
                    "source_id": str(source_room["id"]),
                },
            }
            floor_rooms.append(room)
            rooms.append(room)
            room_boundary_vertices.extend(
                {
                    "room_id": str(source_room["id"]),
                    "x_m": x,
                    "y_m": y,
                }
                for x, y in (
                    (x_m, y_m),
                    (x_m + width_m, y_m),
                    (x_m + width_m, y_m + length_m),
                    (x_m, y_m + length_m),
                )
            )
        floor_width_mm = layout.total_width * 1000.0
        floor_length_mm = layout.total_length * 1000.0
        building_width_mm = max(building_width_mm, floor_width_mm)
        building_length_mm = max(building_length_mm, floor_length_mm)
        host_room_id = str(floor_rooms[0]["id"])
        wall_specs = (
            ("south", 0.0, 0.0, floor_width_mm, 0.0),
            ("east", floor_width_mm, 0.0, floor_width_mm, floor_length_mm),
            (
                "north",
                floor_width_mm,
                floor_length_mm,
                0.0,
                floor_length_mm,
            ),
            ("west", 0.0, floor_length_mm, 0.0, 0.0),
        )
        wall_segments: list[dict[str, Any]] = []
        wall_ids: dict[str, uuid.UUID] = {}
        for wall_name, start_x, start_y, end_x, end_y in wall_specs:
            wall_id = uuid.uuid5(floor_id, f"exterior-wall-{wall_name}")
            wall_ids[wall_name] = wall_id
            wall_segments.append(
                {
                    "id": wall_id,
                    "room_id": host_room_id,
                    "start_x_mm": start_x,
                    "start_y_mm": start_y,
                    "end_x_mm": end_x,
                    "end_y_mm": end_y,
                    "thickness_mm": 150.0,
                    "height_mm": 2_800.0,
                    "is_exterior": True,
                    "source_status": "derived_preliminary",
                    "source_ref": {
                        "source_path": (
                            f"layout.floor[{floor_number}].footprint"
                        ),
                        "source_id": str(wall_id),
                    },
                }
            )
        opening_width_mm = min(1_200.0, floor_width_mm / 4.0)
        opening_id = uuid.uuid5(floor_id, "south-window")
        floors.append(
            DXFFloorInput(
                floor_id=floor_id,
                floor_number=floor_number,
                level_z_mm=float((floor_number - 1) * 3_000),
                footprint=[
                    (0.0, 0.0),
                    (floor_width_mm, 0.0),
                    (floor_width_mm, floor_length_mm),
                    (0.0, floor_length_mm),
                ],
                rooms=floor_rooms,
                wall_segments=wall_segments,
                openings=[
                    {
                        "id": opening_id,
                        "room_id": host_room_id,
                        "host_wall_segment_id": wall_ids["south"],
                        "opening_type": "window",
                        "width_mm": opening_width_mm,
                        "height_mm": 1_200.0,
                        "sill_height_mm": 900.0,
                        "position_along_wall_mm": (
                            floor_width_mm - opening_width_mm
                        )
                        / 2.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": (
                                f"layout.floor[{floor_number}].openings"
                            ),
                            "source_id": str(opening_id),
                        },
                    }
                ],
                slab_thickness_mm=150.0,
            )
        )

    # Mirror the production Design Run boundary: route length, conductor sizing,
    # and voltage drop are derived from the persisted room geometry before any
    # PDF, XLSX, or DXF model is built.
    calc_results = enrich_mep_calculations_with_geometry(
        calc_results,
        rooms=rooms,
        geom_data={"room_boundary_vertices": room_boundary_vertices},
    )
    calc_results = _attach_calculation_evidence(calc_results, snapshot)

    input_data = GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 MEP House",
        project_code="P28-MEP",
        design_run_id=run_id,
        export_id=uuid.UUID("40000000-0000-0000-0000-000000000028"),
        spec_id=uuid.UUID("20000000-0000-0000-0000-000000000028"),
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        has_solar=bool(spec.get("has_solar")),
        spec_json=snapshot,
        mep_design_basis=snapshot["mep_design_basis"],
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile=f"phase28-mep-dxf-test:{layout_variant}",
            floor_count=len(floors),
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
            site_boundary=DXFSiteBoundaryInput(
                vertices=[
                    (-2_000.0, -3_000.0),
                    (building_width_mm + 2_000.0, -3_000.0),
                    (
                        building_width_mm + 2_000.0,
                        building_length_mm + 2_000.0,
                    ),
                    (-2_000.0, building_length_mm + 2_000.0),
                ],
                road_frontage_edges=[(0, 1)],
                road_frontages=[
                    {
                        "road_id": "road-south",
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "PUBLIC ROAD",
                        "road_width_m": 6.0,
                        "source_status": "profile_default",
                        "source_ref": {
                            "source_path": "test_profile.site.road_frontage",
                            "source_id": "road-south",
                        },
                    }
                ],
                utility_connections=[
                    {
                        "feature_id": "water-meter-1",
                        "feature_type": "water_meter",
                        "label": "WATER METER",
                        "x_mm": -1_500.0,
                        "y_mm": -2_500.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_utilities",
                            "source_id": "water-meter-1",
                        },
                    }
                ],
                access_points=[
                    {
                        "feature_id": "vehicle-gate-1",
                        "feature_type": "vehicle_gate",
                        "label": "VEHICLE ACCESS",
                        "x_mm": building_width_mm / 2.0,
                        "y_mm": -3_000.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_access",
                            "source_id": "vehicle-gate-1",
                        },
                    }
                ],
                drainage_routes=[
                    {
                        "feature_id": "site-drain-1",
                        "feature_type": "storm_drain",
                        "label": "SITE DRAIN TO PUBLIC DRAIN",
                        "points": [
                            (building_width_mm + 1_000.0, building_length_mm),
                            (building_width_mm + 1_000.0, -2_000.0),
                            (building_width_mm + 1_500.0, -3_000.0),
                        ],
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_drainage",
                            "source_id": "site-drain-1",
                        },
                    }
                ],
                setback_rules={
                    "front_m": 3.0,
                    "rear_m": 2.0,
                    "left_m": 2.0,
                    "right_m": 2.0,
                },
                source_status="derived_preliminary",
                source_ref={
                    "source_path": "layout.site_envelope",
                    "source_id": "site-envelope-1",
                },
            ),
            roof=DXFRoofInput(
                planes=[
                    {
                        "id": str(uuid.uuid5(project_id, "roof-plane-1")),
                        "label": "R1",
                        "roof_type_code": "hip_roof",
                        "slope_deg": 30.0,
                        "slope_direction_deg": 90.0,
                        "overhang_mm": 600.0,
                        "material": "concrete_tile",
                        "eave_elevation_mm": (
                            (len(floors) - 1) * 3_000.0 + 2_700.0
                        ),
                        "ridge_elevation_mm": (
                            (len(floors) - 1) * 3_000.0 + 4_500.0
                        ),
                        "vertices": [
                            (-600.0, -600.0),
                            (building_width_mm + 600.0, -600.0),
                            (
                                building_width_mm + 600.0,
                                building_length_mm + 600.0,
                            ),
                            (-600.0, building_length_mm + 600.0),
                        ],
                        "properties": {
                            "drainage_type": "gutter_downspout"
                        },
                        "downspout_positions": [
                            (-450.0, -450.0),
                            (building_width_mm + 450.0, -450.0),
                            (
                                building_width_mm + 450.0,
                                building_length_mm + 450.0,
                            ),
                            (-450.0, building_length_mm + 450.0),
                        ],
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.roof_envelope",
                            "source_id": "roof-plane-1",
                        },
                    }
                ]
            ),
            section_lines=[
                DXFSectionLineInput(
                    section_id="A-A",
                    start_x_mm=building_width_mm / 2.0,
                    start_y_mm=-500.0,
                    end_x_mm=building_width_mm / 2.0,
                    end_y_mm=building_length_mm + 500.0,
                    view_direction="NORTH",
                    source_status="derived_preliminary",
                    source_ref={
                        "source_path": "layout.section_lines",
                        "source_id": "A-A",
                    },
                ),
                DXFSectionLineInput(
                    section_id="B-B",
                    start_x_mm=-500.0,
                    start_y_mm=building_length_mm / 2.0,
                    end_x_mm=building_width_mm + 500.0,
                    end_y_mm=building_length_mm / 2.0,
                    view_direction="EAST",
                    source_status="derived_preliminary",
                    source_ref={
                        "source_path": "layout.section_lines",
                        "source_id": "B-B",
                    },
                ),
            ],
        ),
    )
    return replace(
        input_data,
        dxf_composition=synchronize_dxf_composition_with_mep(input_data),
    )


@pytest.mark.asyncio
async def test_brief_variation_changes_mep_entities_and_model_hashes() -> None:
    one_phase = await _input_from_spec(_one_phase_spec())
    three_phase = await _input_from_spec(_three_phase_spec())
    assert one_phase.dxf_composition is not None
    assert three_phase.dxf_composition is not None

    one_topology, _ = build_electrical_models(one_phase)
    three_topology, _ = build_electrical_models(three_phase)
    one_route = build_sanitary_route_model(one_phase)
    three_route = build_sanitary_route_model(three_phase)

    assert one_topology.phase_count == 1
    assert three_topology.phase_count == 3
    assert {
        device.phase
        for device in three_phase.dxf_composition.devices
        if device.circuit_id
    } <= {
        "A",
        "B",
        "C",
    }
    assert len(three_phase.dxf_composition.devices) > len(
        one_phase.dxf_composition.devices
    )
    assert len(three_phase.dxf_composition.fixtures) > len(
        one_phase.dxf_composition.fixtures
    )
    assert (
        one_topology.to_payload()["model_hash"]
        != (three_topology.to_payload()["model_hash"])
    )
    assert (
        one_route.to_payload()["model_hash"] != (three_route.to_payload()["model_hash"])
    )


@pytest.mark.asyncio
async def test_drawing_set_rejects_missing_mep_semantic_entities() -> None:
    input_data = await _input_from_spec(_one_phase_spec())
    composition = input_data.dxf_composition
    assert composition is not None

    removed_circuit_id = next(
        str(device.circuit_id)
        for device in reversed(composition.devices)
        if device.circuit_id
    )
    broken_device_rows = [
        device
        for device in composition.devices
        if str(device.circuit_id or "") != removed_circuit_id
    ]
    for field_name, broken_rows, expected_code in (
        ("devices", broken_device_rows, "electrical_circuit_parity"),
        ("fixtures", list(composition.fixtures[:-1]), "sanitary_fixture_parity"),
        ("routes", list(composition.routes[:-1]), "sanitary_route_parity"),
    ):
        broken_composition = replace(
            composition,
            **{field_name: broken_rows},
        )
        with pytest.raises(DrawingSetModelError, match=expected_code):
            build_drawing_set_model(
                replace(input_data, dxf_composition=broken_composition)
            )


@pytest.mark.asyncio
async def test_dxf_xdata_reconciles_with_calculation_models() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, _ = build_electrical_models(input_data)
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        docs = [
            ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for name in bundle.namelist()
            if name.endswith(".dxf")
        ]

    electrical_ids = {
        value
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
        for key, value in _xdata(entity).items()
        if key == "circuit_id" and value
    }
    electrical_xdata = [
        _xdata(entity)
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
    ]
    fixture_ids = {
        data["fixture_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) == "S-FIXT"
        for data in [_xdata(entity)]
        if data.get("fixture_id")
    }
    route_ids = {
        data["route_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"S-PIPE", "S-VENT"}
        for data in [_xdata(entity)]
        if data.get("route_id")
    }

    assert electrical_ids == {circuit.circuit_id for circuit in topology.circuits}
    circuit_by_id = {circuit.circuit_id: circuit for circuit in topology.circuits}
    assert all(
        int(data["conductor_count"])
        == circuit_by_id[data["circuit_id"]].conductor_count
        and float(data["ground_wire_mm2"])
        == circuit_by_id[data["circuit_id"]].ground_wire_mm2
        for data in electrical_xdata
    )
    assert fixture_ids == {fixture.fixture_id for fixture in route_model.fixtures}
    assert route_ids == {segment.segment_id for segment in route_model.segments}
    assert all(
        _xdata(entity).get("source_model_hash")
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", ""))
        in {"E-LIGHT", "E-POWER", "S-FIXT", "S-PIPE", "S-VENT"}
    )
    quality = verify_dxf_zip_quality(generated.content)
    assert quality["errors"] == []

    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
    sanitary_sheets = [
        sheet
        for floor in manifest["floors"]
        for sheet in floor["auxiliary_sheets"]
        if sheet["layout_name"] == "SAN-RISER"
    ]
    assert len(sanitary_sheets) == 1
    sanitary_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "SAN-RISER"
    )
    assert sanitary_score["score"] >= 80.0
    assert sanitary_score["local_verdict"] == "PASS"
    assert quality["verdict"] == "NEEDS_EVIDENCE"
    semantic_checks = {
        str(check.get("check")): check
        for check in quality["checks"]
        if check.get("check")
        in {
            "electrical_circuit_source_xdata",
            "sanitary_pipe_type_xdata",
            "sanitary_fixture_source_xdata",
        }
    }
    assert set(semantic_checks) == {
        "electrical_circuit_source_xdata",
        "sanitary_pipe_type_xdata",
        "sanitary_fixture_source_xdata",
    }
    assert all(check["pass"] for check in semantic_checks.values())


@pytest.mark.asyncio
async def test_discipline_package_projects_one_source_model_without_cross_discipline_leakage() -> (
    None
):
    input_data = await _input_from_spec(_three_phase_spec())
    topology, _panel = build_electrical_models(input_data)
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        names = set(bundle.namelist())
        manifest = json.loads(bundle.read("manifest.json"))
        discipline_bytes = {
            file_name: bundle.read(file_name)
            for file_name in (
                "A-ARCH.dxf",
                "E-ELECTRICAL.dxf",
                "P-SANITARY.dxf",
            )
        }
        documents = {
            file_name: ezdxf.read(
                io.StringIO(file_bytes.decode("utf-8"))
            )
            for file_name, file_bytes in discipline_bytes.items()
        }
        legacy_floor_documents = {
            floor_number: ezdxf.read(
                io.StringIO(
                    bundle.read(f"dxf/floor-{floor_number}.dxf").decode("utf-8")
                )
            )
            for floor_number in (1, 2)
        }
        cross_trace = json.loads(bundle.read("cross-artifact-trace.json"))
        standards_root = bundle.read("standards-report.json")
        standards_proof = bundle.read("proofs/standards_report.json")
        gap_pdf = bundle.read("assumptions-and-gaps.pdf")
        dws = bundle.read("SCAFFOLD.dws")
        ctb = bundle.read("plot-styles/SCAFFOLD-MONO.ctb")

    assert {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
        "dxf/floor-1.dxf",
        "dxf/floor-2.dxf",
        "cross-artifact-trace.json",
        "standards-report.json",
        "assumptions-and-gaps.pdf",
        "SCAFFOLD.dws",
        "plot-styles/SCAFFOLD-MONO.ctb",
    } <= names
    assert "S-STRUCTURAL-PRELIM.dxf" not in names
    package = manifest["cad_package_contract"]
    assert package["delivery_status"] == (
        "DISCIPLINE_PACKAGE_TRUTH_VERIFIED_NEEDS_DRAFTING_NATIVE_HUMAN_LIVE"
    )
    assert manifest["cad_truth_gate"]["verdict"] == "PASS"
    assert manifest["cad_truth_gate"]["truth_score"] == 100.0
    assert manifest["cad_acceptance"]["verdict"] == "NEEDS_EVIDENCE"
    assert cross_trace["status"] == "NEEDS_EXPORT_REGISTRY_EVIDENCE"
    assert cross_trace["lineage"]["design_run_id"] == str(input_data.design_run_id)
    assert cross_trace["entries"]
    assert standards_root == standards_proof
    assert gap_pdf.startswith(b"%PDF")
    assert dws.startswith(b"AC10")
    assert ctb.startswith(b"PIAFILEVERSION_2.0,CTBVER1")
    assert {
        row["file_name"] for row in package["discipline_files"]
    } == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    }
    assert all(
        row["sha256"]
        == hashlib.sha256(discipline_bytes[row["file_name"]]).hexdigest()
        for row in package["discipline_files"]
    )
    sanitary_manifest = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    assert any(
        entity.dxftype() == "DIMENSION"
        for entity in documents["A-ARCH.dxf"].modelspace()
    )
    assert not any(
        _xdata(entity).get("source_layer") == "A-DIMS"
        for entity in documents["P-SANITARY.dxf"].modelspace()
    )
    architecture_manifest = next(
        row for row in package["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    for sheet in architecture_manifest["sheets"]:
        if sheet["model_kind"] == "floor_plan":
            metrics = _model_metrics(documents["A-ARCH.dxf"], sheet)
            assert metrics["room_label_dimension_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_fixture_overlap_count"] == 0, sheet["sheet_id"]
    assert sanitary_manifest["layer_schema"]["version"] == "SCAFFOLD-LAYER-V2"
    assert sanitary_manifest["layer_schema"]["target_prefix"] == "P"
    assert sanitary_manifest["layer_schema"]["legacy_source_prefix"] == "S"
    sanitary_plan_sheet = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-201"
    )
    sanitary_viewport = next(
        viewport for viewport in documents["P-SANITARY.dxf"].layout("P-201").query("VIEWPORT")
        if int(viewport.dxf.get("id", 0)) > 1
    )
    assert any(layer.startswith("A-FIXT-") for layer in sanitary_viewport.frozen_layers)
    assert "P-FIXT-F1" not in sanitary_viewport.frozen_layers
    sanitary_model = documents["P-SANITARY.dxf"].modelspace()
    room_sources = {
        _xdata(entity)["room_id"]: _xdata(entity)["name"]
        for entity in sanitary_model
        if entity.dxftype() == "LWPOLYLINE"
        and _xdata(entity).get("cad_sheet_id") == "P-201"
        and _has_xdata_marker(entity, "ROOM")
    }
    room_paper_names = {
        _xdata(entity)["room_id"]: entity.dxf.text
        for entity in documents["P-SANITARY.dxf"].layout("P-201")
        if entity.dxftype() == "TEXT"
        and _has_xdata_marker(entity, "SANITARY_ROOM_CALLOUT")
        and _xdata(entity).get("callout_label_role") == "name"
    }
    assert room_paper_names == room_sources
    assert not any(
        entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "P-201"
        and _has_xdata_marker(entity, "ROOM")
        for entity in sanitary_model
    )
    electrical_viewport = next(
        viewport for viewport in documents["E-ELECTRICAL.dxf"].layout("E-201").query("VIEWPORT")
        if int(viewport.dxf.get("id", 0)) > 1
    )
    assert any(layer.startswith("A-FIXT-") for layer in electrical_viewport.frozen_layers)
    assert "E-LITE-F1" not in electrical_viewport.frozen_layers
    for sheet in sanitary_manifest["sheets"]:
        if sheet["model_kind"] in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
            metrics = _model_metrics(documents["P-SANITARY.dxf"], sheet)
            assert metrics["room_label_source_mismatch_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_fixture_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_route_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_dimension_overlap_count"] == 0, sheet["sheet_id"]
    wet_room_sheet = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-701"
    )
    assert wet_room_sheet["requested_scale"] == "1:25"
    assert wet_room_sheet["viewport_scale"] == "1:25"
    assert wet_room_sheet["viewport_policy"]["drawing_zone_width_mm"] == 260.0
    assert wet_room_sheet["viewport_policy"]["annotation_rail_width_mm"] == 46.0
    assert wet_room_sheet["viewport_policy"]["top_annotation_band_height_mm"] == 20.0
    assert wet_room_sheet["viewport_policy"]["bottom_annotation_band_height_mm"] == 20.0
    assert wet_room_sheet["entity_count"] < sanitary_plan_sheet["entity_count"]
    assert wet_room_sheet["viewport_crop"]["mode"] == "source_wet_room"
    assert wet_room_sheet["viewport_crop"]["source_kind"] == "room_boundary"
    assert wet_room_sheet["viewport_crop"]["source_id"]
    detail_sheets = [sheet for sheet in sanitary_manifest["sheets"] if sheet["model_kind"] == "wet_room_detail"]
    assert {sheet["viewport_crop"]["source_id"] for sheet in detail_sheets} == {
        fixture.room_id for fixture in route_model.fixtures
    }, "Each source-backed wet room needs its own detail, not just the first room"
    assert all(sheet["viewport_scale"] == "1:25" for sheet in detail_sheets)

    architecture = documents["A-ARCH.dxf"]
    electrical = documents["E-ELECTRICAL.dxf"]
    sanitary = documents["P-SANITARY.dxf"]
    wet_room_viewport = next(
        viewport
        for viewport in sanitary.layout("P-701").query("VIEWPORT")
        if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
    )
    wet_room_viewport_data = _xdata(wet_room_viewport)
    assert wet_room_viewport_data["viewport_crop_mode"] == "source_wet_room"
    assert wet_room_viewport_data["viewport_crop_source_kind"] == "room_boundary"
    assert wet_room_viewport_data["viewport_crop_source_id"] == wet_room_sheet[
        "viewport_crop"
    ]["source_id"]
    assert float(wet_room_viewport.dxf.width) == 168.0
    assert not [
        _xdata(entity)
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and _xdata(entity).get("room_id")
        and _xdata(entity).get("room_id")
        != wet_room_viewport_data["viewport_crop_source_id"]
    ]
    assert not [
        _xdata(entity)
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and _xdata(entity).get("source_layer") == "S-TEXT"
    ]
    assert not [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and entity.dxftype() in {"TEXT", "MTEXT"}
        and _has_xdata_marker(entity, "ROOM")
    ], (
        "The wet-room title already names the room; repeating the source room label "
        "inside the 1:25 viewport lets fixture leaders cross human-readable text"
    )
    wet_room_paper_callout_tags = [
        _xdata(entity)
        for entity in sanitary.layout("P-701")
        if entity.dxftype() in {"TEXT", "LWPOLYLINE"}
        and _has_xdata_marker(entity, "SANITARY_FIXTURE_CALLOUT")
    ]
    # Each source-backed fixture prints a human-readable name, its secondary
    # schedule reference, and one leader.  These remain one semantic callout.
    assert len(wet_room_paper_callout_tags) == 12
    assert all(
        tags["callout_placement"] == "paper_space_rail"
        for tags in wet_room_paper_callout_tags
    )
    wet_room_viewport_left = float(wet_room_viewport.dxf.center.x) - (
        float(wet_room_viewport.dxf.width) / 2.0
    )
    wet_room_viewport_right = float(wet_room_viewport.dxf.center.x) + (
        float(wet_room_viewport.dxf.width) / 2.0
    )
    wet_room_rail_labels = [
        entity
        for entity in sanitary.layout("P-701").query("TEXT")
        if _xdata(entity).get("callout_placement") == "paper_space_rail"
        and _xdata(entity).get("display_id")
    ]
    assert wet_room_rail_labels
    wet_room_viewport_bottom = float(wet_room_viewport.dxf.center.y) - (
        float(wet_room_viewport.dxf.height) / 2.0
    )
    wet_room_viewport_top = float(wet_room_viewport.dxf.center.y) + (
        float(wet_room_viewport.dxf.height) / 2.0
    )
    assert all(
        float(entity.dxf.insert.x) < wet_room_viewport_left
        or float(entity.dxf.insert.x) > wet_room_viewport_right
        or float(entity.dxf.insert.y) < wet_room_viewport_bottom
        or float(entity.dxf.insert.y) > wet_room_viewport_top
        for entity in wet_room_rail_labels
    )
    assert not any(
        entity.has_xdata("SCAFFOLD")
        and _has_xdata_marker(entity, "SANITARY_ROUTE_CALLOUT")
        for entity in sanitary.layout("P-701")
    )
    assert len(wet_room_viewport_data["viewport_crop_bounds_mm"].split(",")) == 4
    legacy_floor_xdata = [
        _xdata(entity)
        for document in legacy_floor_documents.values()
        for entity in document.modelspace()
    ]
    assert {
        data["circuit_id"]
        for data in legacy_floor_xdata
        if data.get("circuit_id")
    } == {circuit.circuit_id for circuit in topology.circuits}
    assert {
        data["fixture_id"]
        for data in legacy_floor_xdata
        if data.get("fixture_id")
    } == {fixture.fixture_id for fixture in route_model.fixtures}
    assert {
        data["route_id"]
        for data in legacy_floor_xdata
        if data.get("route_id")
    } == {segment.segment_id for segment in route_model.segments}
    for floor_document in legacy_floor_documents.values():
        active_custom_viewports = [
            viewport
            for viewport in floor_document.layout("Layout1").query("VIEWPORT")
            if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
        ]
        assert len(active_custom_viewports) == 1
        expected_frozen_layers = {
            layer.dxf.name
            for layer in floor_document.layers
            if str(layer.dxf.name).startswith(("E-", "S-"))
        }
        assert set(active_custom_viewports[0].frozen_layers) == expected_frozen_layers
        model_layers = {
            str(entity.dxf.get("layer", ""))
            for entity in floor_document.modelspace()
        }
        assert any(layer.startswith("E-") for layer in model_layers)
        assert any(layer.startswith("S-") for layer in model_layers)
    assert {
        "A-000",
        "A-101",
        "A-201",
        "A-202",
        "A-301",
        "A-401",
        "A-501",
        "A-502",
        "A-601",
    } <= set(architecture.layout_names_in_taborder())
    assert {
        "E-000",
        "E-101",
        "E-102",
        "E-201",
        "E-202",
        "E-601",
        "E-602",
    } <= set(electrical.layout_names_in_taborder())
    assert {
        "P-000",
        "P-201",
        "P-202",
        "P-401",
        "P-601",
        "P-602",
    } <= set(sanitary.layout_names_in_taborder())
    for document, sheet_pairs in (
        (architecture, (("A-101", "A-301"),)),
        (electrical, (("E-101", "E-201"), ("E-102", "E-202"))),
    ):
        for left_sheet_id, right_sheet_id in sheet_pairs:
            left_layers = {
                str(entity.dxf.layer)
                for entity in document.modelspace()
                if _xdata(entity).get("cad_sheet_id") == left_sheet_id
            }
            right_layers = {
                str(entity.dxf.layer)
                for entity in document.modelspace()
                if _xdata(entity).get("cad_sheet_id") == right_sheet_id
            }
            assert left_layers
            assert right_layers
            assert left_layers.isdisjoint(right_layers), (
                f"{left_sheet_id} and {right_sheet_id} must be isolatable by layer"
            )

    for electrical_sheet_id in ("E-201", "E-202"):
        electrical_sheet = next(
            sheet
            for sheet in next(
                file_contract
                for file_contract in package["discipline_files"]
                if file_contract["file_name"] == "E-ELECTRICAL.dxf"
            )["sheets"]
            if sheet["sheet_id"] == electrical_sheet_id
        )
        assert _model_metrics(electrical, electrical_sheet)["collision_pair_count"] == 0
    for document in documents.values():
        paper_layouts = [
            layout for layout in document.layouts if layout.name != "Model"
        ]
        assert [layout.block_record_name for layout in paper_layouts] == [
            "*Paper_Space",
            *[
                f"*Paper_Space{index}"
                for index in range(len(paper_layouts) - 1)
            ],
        ]
        for layout in paper_layouts:
            assert float(layout.dxf.paper_width) == 420.0
            assert float(layout.dxf.paper_height) == 297.0
            assert float(layout.dxf.left_margin) == 10.0
            assert float(layout.dxf.right_margin) == 10.0
            assert float(layout.dxf.top_margin) == 10.0
            assert float(layout.dxf.bottom_margin) == 10.0
            assert float(layout.dxf.plot_origin_x_offset) == -10.0
            assert float(layout.dxf.plot_origin_y_offset) == -10.0
            viewport_states = [
                (
                    int(viewport.dxf.id),
                    int(viewport.dxf.status),
                    str(viewport.dxf.layer),
                )
                for viewport in layout.query("VIEWPORT")
            ]
            assert (1, 1, "0") in viewport_states
            assert any(
                viewport_id > 1 and status > 0
                for viewport_id, status, _layer in viewport_states
            )
            for viewport in layout.query("VIEWPORT"):
                if int(viewport.dxf.id) <= 1 or int(viewport.dxf.status) <= 0:
                    continue
                center = viewport.dxf.center
                assert float(center.x) - float(viewport.dxf.width) / 2.0 >= 10.0
                assert float(center.x) + float(viewport.dxf.width) / 2.0 <= 410.0
                assert float(center.y) - float(viewport.dxf.height) / 2.0 >= 10.0
                assert float(center.y) + float(viewport.dxf.height) / 2.0 <= 287.0

    electrical_xdata = [
        _xdata(entity)
        for entity in electrical.modelspace()
    ]
    sanitary_xdata = [
        _xdata(entity)
        for entity in sanitary.modelspace()
    ]
    assert {
        data["direction"]
        for entity in architecture.modelspace().query("TEXT")
        for data in [_xdata(entity)]
        if data.get("cad_sheet_id") == "A-401"
        and data.get("direction")
        and _has_xdata_marker(entity, "ELEVATION_TITLE")
    } == {"SOUTH", "NORTH", "WEST", "EAST"}

    opening_schedule_entities = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-601"
        and _xdata(entity).get("schedule_field")
        and _xdata(entity).get("opening_id")
    ]
    assert opening_schedule_entities
    assert all(
        _xdata(entity).get("display_truncated") == "false"
        and "..." not in str(entity.dxf.text)
        for entity in opening_schedule_entities
    )
    opening_id_cells = [
        (str(entity.dxf.text), _xdata(entity))
        for entity in opening_schedule_entities
        if _xdata(entity).get("schedule_field") == "OPENING ID"
    ]
    host_wall_cells = [
        (str(entity.dxf.text), _xdata(entity))
        for entity in opening_schedule_entities
        if _xdata(entity).get("schedule_field") == "HOST WALL"
    ]
    assert opening_id_cells and host_wall_cells
    assert all(
        text == data["opening_display_id"]
        and data["opening_id"] != data["opening_display_id"]
        for text, data in opening_id_cells
    )
    assert all(
        text == data["host_wall_display_id"]
        and data["host_wall_segment_id"] != data["host_wall_display_id"]
        for text, data in host_wall_cells
    )
    assert {
        data["circuit_id"]
        for data in electrical_xdata
        if data.get("circuit_id")
    } == {circuit.circuit_id for circuit in topology.circuits}
    assert {
        data["fixture_id"]
        for data in sanitary_xdata
        if data.get("fixture_id")
    } == {fixture.fixture_id for fixture in route_model.fixtures}
    assert {
        data["route_id"]
        for data in sanitary_xdata
        if data.get("route_id")
    } == {segment.segment_id for segment in route_model.segments}
    source_pipe_entities = [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("source_layer") in {"S-PIPE", "S-VENT"}
    ]
    assert source_pipe_entities
    expected_layer_base_by_pipe_type = {
        "CW": "P-PIPE-CW",
        "HW": "P-PIPE-HW",
        "DR": "P-PIPE-SAN",
        "VT": "P-PIPE-VNT",
    }
    sanitary_model_kind_by_sheet_id = {
        sheet["sheet_id"]: sheet["model_kind"]
        for sheet in sanitary_manifest["sheets"]
    }
    sanitary_sheet_by_id = {
        sheet["sheet_id"]: sheet for sheet in sanitary_manifest["sheets"]
    }

    def expected_view_role(sheet_id: str, model_kind: str) -> str | None:
        if model_kind == "sanitary_plan_zone":
            source_id = sanitary_sheet_by_id[sheet_id]["viewport_crop_source_id"]
            zone_number = int(str(source_id).rsplit("Z", 1)[1])
            return f"ZONE{zone_number:02d}"
        if model_kind == "wet_room_detail":
            detail_number = int(sheet_id.removeprefix("P-")) - 700
            return f"DTL{detail_number:02d}"
        return None

    def expected_pipe_layer(entity: Any) -> str:
        data = _xdata(entity)
        layer = expected_layer_base_by_pipe_type[data["pipe_type"]]
        floor_scope = data.get("floor_scope")
        if not floor_scope:
            return layer
        model_kind = sanitary_model_kind_by_sheet_id[data["cad_sheet_id"]]
        view_role = expected_view_role(data["cad_sheet_id"], model_kind)
        return f"{layer}-{floor_scope}{f'-{view_role}' if view_role else ''}"

    pipe_layer_mismatches = [
        {
            "entity_type": entity.dxftype(),
            "target_layer": str(entity.dxf.layer),
            "pipe_type": _xdata(entity).get("pipe_type"),
            "route_id": _xdata(entity).get("route_id"),
            "floor_scope": _xdata(entity).get("floor_scope"),
        }
        for entity in source_pipe_entities
        if str(entity.dxf.layer) != expected_pipe_layer(entity)
    ]
    assert not pipe_layer_mismatches
    source_fixture_entities = [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("source_layer") == "S-FIXT"
    ]
    assert source_fixture_entities

    def expected_fixture_layer(entity: Any) -> str:
        data = _xdata(entity)
        model_kind = sanitary_model_kind_by_sheet_id[data["cad_sheet_id"]]
        view_role = expected_view_role(data["cad_sheet_id"], model_kind)
        return (
            f"P-FIXT-{data['floor_scope']}"
            f"{f'-{view_role}' if view_role else ''}"
        )

    assert all(
        str(entity.dxf.layer) == expected_fixture_layer(entity)
        for entity in source_fixture_entities
    )
    floor_scoped_plan_entities = [
        entity
        for entity in (*source_pipe_entities, *source_fixture_entities)
        if _xdata(entity).get("floor_scope")
    ]
    assert floor_scoped_plan_entities
    assert all(
        re.fullmatch(r"F[1-9][0-9]*", _xdata(entity)["floor_scope"])
        for entity in floor_scoped_plan_entities
    )
    assert all(
        _xdata(entity).get("cad_sheet_id") == "P-401"
        for entity in source_pipe_entities
        if not _xdata(entity).get("floor_scope")
    ), "Only the inter-floor riser diagram may use the unscoped P pipe layer"
    model_layer_names = {
        str(entity.dxf.layer)
        for document in (architecture, electrical, sanitary)
        for entity in document.modelspace()
    }
    assert not {
        layer
        for layer in model_layer_names
        if re.search(r"-(?:A|E|P|S)[0-9]{3,}$", layer)
    }, "Model-space layers must not encode paper-sheet IDs"
    assert not any(
        str(entity.dxf.layer).startswith("S-")
        for entity in sanitary.modelspace()
    )

    fixture_schedule_entities = [
        entity
        for entity in sanitary.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "P-601"
        and _xdata(entity).get("schedule_field")
    ]
    route_schedule_entities = [
        entity
        for entity in sanitary.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "P-602"
        and _xdata(entity).get("schedule_field")
    ]
    assert fixture_schedule_entities
    assert route_schedule_entities
    assert all(
        _xdata(entity).get("display_truncated") == "false"
        and "..." not in str(entity.dxf.text)
        for entity in (*fixture_schedule_entities, *route_schedule_entities)
    )

    fixture_id_cells = {
        data["fixture_id"]: (str(entity.dxf.text), data["display_id"])
        for entity in fixture_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "FIXTURE ID" and data.get("fixture_id")
    }
    assert set(fixture_id_cells) == {
        fixture.fixture_id for fixture in route_model.fixtures
    }
    assert all(display_text == display_id for display_text, display_id in fixture_id_cells.values())

    fixture_room_cells = {
        data["fixture_id"]: str(entity.dxf.text)
        for entity in fixture_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "ROOM" and data.get("fixture_id")
    }
    assert fixture_room_cells == {
        fixture.fixture_id: fixture.room_name for fixture in route_model.fixtures
    }

    expected_slope_text = {
        segment.segment_id: (
            f"{sanitary_slope_percent(segment.slope_label):g}%"
            if sanitary_slope_percent(segment.slope_label) is not None
            else "-"
        )
        for segment in route_model.segments
    }
    slope_cells = {
        data["route_id"]: str(entity.dxf.text)
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "SLOPE" and data.get("route_id")
    }
    assert slope_cells == expected_slope_text

    direction_display = {
        "toward main stack": "TO STACK",
        "toward septic/tank": "TO SEPTIC",
        "to fixture": "TO FIXTURE",
        "vent to roof": "TO ROOF",
        "vertical riser": "RISER",
    }
    flow_cells = {
        data["route_id"]: str(entity.dxf.text)
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "FLOW" and data.get("route_id")
    }
    assert flow_cells == {
        segment.segment_id: direction_display.get(
            segment.direction_label,
            segment.direction_label,
        )
        for segment in route_model.segments
    }

    schedule_route_ids = {
        data["route_id"]
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "PIPE ID" and data.get("route_id")
    }
    assert schedule_route_ids == {
        segment.segment_id for segment in route_model.segments
    }
    expected_plan_route_ids = {
        segment.segment_id
        for segment in route_model.segments
        if segment.floor_number is not None
    }
    expected_plan_fixture_ids = {
        fixture.fixture_id
        for fixture in route_model.fixtures
        if fixture.floor_number is not None
    }

    def paper_xdata(entity: Any) -> dict[str, str]:
        try:
            return _xdata(entity)
        except ezdxf.DXFValueError:
            return {}

    paper_callout_pairs = [
        (entity, paper_xdata(entity))
        for sheet_id in ("P-201", "P-202")
        for entity in sanitary.layout(sheet_id)
        if paper_xdata(entity).get("callout_placement") == "paper_space_rail"
    ]
    paper_route_labels = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() in {"TEXT", "MTEXT"} and data.get("route_id")
    ]
    paper_fixture_labels = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() in {"TEXT", "MTEXT"} and data.get("fixture_id")
    ]
    assert paper_route_labels == []
    assert {data["fixture_id"] for _entity, data in paper_fixture_labels} == expected_plan_fixture_ids
    fixture_reference_labels = {
        data["fixture_id"]: str(entity.dxf.text)
        for entity, data in paper_fixture_labels
        if data.get("callout_label_role") == "reference"
    }
    fixture_name_labels = {
        data["fixture_id"]: str(entity.dxf.text)
        for entity, data in paper_fixture_labels
        if data.get("callout_label_role") == "name"
    }
    # The code is still the exact schedule join key, but it is secondary to a
    # readable fixture name in the plotted drawing.
    assert fixture_reference_labels == {
        source_id: cell[0] for source_id, cell in fixture_id_cells.items()
    }
    assert set(fixture_name_labels) == expected_plan_fixture_ids
    assert all(
        name and name != fixture_reference_labels[fixture_id]
        for fixture_id, name in fixture_name_labels.items()
    )
    route_reference_notes = [
        entity
        for sheet_id in ("P-201", "P-202")
        for entity in sanitary.layout(sheet_id).query("TEXT MTEXT")
        if _has_xdata_marker(entity, "SANITARY_PLAN_ROUTE_REFERENCE")
    ]
    assert route_reference_notes
    assert all(
        "SEE P-602" in str(entity.dxf.get("text", ""))
        for entity in route_reference_notes
    )
    assert expected_plan_route_ids <= schedule_route_ids
    fixture_types = {(fixture.room_id, fixture.fixture_type) for fixture in route_model.fixtures}
    assert not [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") in {"P-201", "P-202", "P-701"}
        and _xdata(entity).get("source_layer") == "A-FIXT"
        and (
            _xdata(entity).get("room_id"),
            _xdata(entity).get("presentation_fixture_type"),
        ) in fixture_types
        and _xdata(entity).get("quantity_source") == "false"
    ], "Decorative architecture fixtures duplicate the ledger-backed sanitary inventory"
    assert all(
        data.get("callout_display_status") == "paper_rail"
        and str(data.get("display_id", "")).startswith("L0")
        and data.get("callout_label_role") in {"name", "reference"}
        for entity, data in (*paper_route_labels, *paper_fixture_labels)
    )
    paper_leaders = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() == "LWPOLYLINE"
        and (data.get("route_id") or data.get("fixture_id"))
    ]
    assert not [
        data["route_id"] for _entity, data in paper_leaders if data.get("route_id")
    ]
    assert {
        data["fixture_id"] for _entity, data in paper_leaders if data.get("fixture_id")
    } == expected_plan_fixture_ids
    assert all(
        len(list(entity.get_points("xy"))) >= 2
        and data.get("display_id")
        and data.get("source_status")
        for entity, data in paper_leaders
    )
    assert all(
        any(
            "FIXTURE KEY: WC WATER CLOSET" in str(entity.dxf.text)
            for entity in sanitary.layout(sheet_id).query("TEXT")
        )
        for sheet_id in ("P-201", "P-202")
    )
    assert all(
        any(
            "PIPE KEY: CW COLD WATER | DR DRAINAGE | VT VENT"
            in str(entity.dxf.text)
            for entity in sanitary.layout(sheet_id).query("TEXT")
        )
        for sheet_id in ("P-201", "P-202")
    )
    for sheet_id in ("P-201", "P-202"):
        sheet_viewport = next(
            viewport
            for viewport in sanitary.layout(sheet_id).query("VIEWPORT")
            if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
        )
        sheet_viewport_left = float(sheet_viewport.dxf.center.x) - (
            float(sheet_viewport.dxf.width) / 2.0
        )
        sheet_viewport_right = float(sheet_viewport.dxf.center.x) + (
            float(sheet_viewport.dxf.width) / 2.0
        )
        sheet_viewport_bottom = float(sheet_viewport.dxf.center.y) - (
            float(sheet_viewport.dxf.height) / 2.0
        )
        sheet_viewport_top = float(sheet_viewport.dxf.center.y) + (
            float(sheet_viewport.dxf.height) / 2.0
        )
        paper_text = list(sanitary.layout(sheet_id).query("TEXT"))
        rail_labels = [
            entity
            for entity in paper_text
            if paper_xdata(entity).get("callout_placement") == "paper_space_rail"
            and paper_xdata(entity).get("display_id")
        ]
        legend_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(("FIXTURE KEY:", "PIPE KEY:"))
        ]
        assert rail_labels and legend_rows
        assert all(
            float(entity.dxf.insert.x) < sheet_viewport_left
            or float(entity.dxf.insert.x) > sheet_viewport_right
            or float(entity.dxf.insert.y) < sheet_viewport_bottom
            or float(entity.dxf.insert.y) > sheet_viewport_top
            for entity in rail_labels
        )
        sheet_leaders = [
            entity
            for entity, data in paper_callout_pairs
            if entity.dxftype() == "LWPOLYLINE"
            and data.get("cad_sheet_id") == sheet_id
            and data.get("display_id")
        ]
        assert all(
            (float(list(entity.get_points("xy"))[-1][0]) < sheet_viewport_left)
            or (float(list(entity.get_points("xy"))[-1][0]) > sheet_viewport_right)
            or (float(list(entity.get_points("xy"))[-1][1]) < sheet_viewport_bottom)
            or (float(list(entity.get_points("xy"))[-1][1]) > sheet_viewport_top)
            for entity in sheet_leaders
        )
        legend_top = max(
            float(entity.dxf.insert.y) + float(entity.dxf.height)
            for entity in legend_rows
        )
        assert min(float(entity.dxf.insert.y) for entity in rail_labels) >= (
            legend_top + 2.5
        )
        contract_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(
                ("NOT FOR CONSTRUCTION", "SOURCE:", "GAPS:")
            )
        ]
        delivery_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(
                ("WCS ORIGIN", "SCAFFOLD-BIM", "PRELIMINARY")
            )
        ]
        assert len(contract_rows) == 3
        assert len(delivery_rows) == 3
        assert max(float(entity.dxf.insert.y) for entity in delivery_rows) <= 42.0
        assert min(float(entity.dxf.insert.y) for entity in contract_rows) >= 48.0
    assert not [
        entity
        for entity in sanitary.modelspace().query("TEXT MTEXT LWPOLYLINE")
        if _xdata(entity).get("cad_sheet_id") in {"P-201", "P-202"}
        and _xdata(entity).get("callout_display_status")
    ]
    sanitary_contract = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    route_schedule_contract = next(
        row for row in sanitary_contract["sheets"] if row["sheet_id"] == "P-602"
    )
    assert route_schedule_contract["viewport_scale"] == "1:150"
    assert min(float(entity.dxf.height) / 150.0 for entity in route_schedule_entities) >= 2.0
    schedule_rules = [
        entity for entity in sanitary.modelspace().query("LINE")
        if _xdata(entity).get("cad_sheet_id") == "P-602"
        and _has_xdata_marker(entity, "SCHEDULE_GRID")
        and abs(entity.dxf.start.y - entity.dxf.end.y) < 0.001
    ]
    for cell in route_schedule_entities:
        if not _has_xdata_marker(cell, "SCHEDULE_CELL"):
            continue
        x, baseline = float(cell.dxf.insert.x), float(cell.dxf.insert.y)
        assert not any(
            min(rule.dxf.start.x, rule.dxf.end.x) <= x <= max(rule.dxf.start.x, rule.dxf.end.x)
            and baseline <= rule.dxf.start.y <= baseline + float(cell.dxf.height)
            for rule in schedule_rules
        ), f"Schedule grid crosses printed cell {cell.dxf.text!r}"
    architecture_contract = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row for row in architecture_contract["sheets"] if row["sheet_id"] == "A-101"
    )
    elevation_contract = next(
        row for row in architecture_contract["sheets"] if row["sheet_id"] == "A-401"
    )
    assert site_contract["viewport_scale"] == "1:100"
    site_dimension_labels = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-101"
        and _has_xdata_marker(entity, "SITE_DIMENSION")
    ]
    assert len(site_dimension_labels) == 2
    assert min(float(entity.dxf.height) / 100.0 for entity in site_dimension_labels) >= 2.5
    elevation_scale = int(elevation_contract["viewport_scale"].split(":", 1)[1])
    elevation_titles = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-401"
        and _has_xdata_marker(entity, "ELEVATION_TITLE")
    ]
    assert len(elevation_titles) == 4
    assert min(
        float(entity.dxf.height) / elevation_scale for entity in elevation_titles
    ) >= 2.5
    assert not any(
        str(entity.dxf.get("layer", "")).startswith("S-")
        for entity in electrical.modelspace()
    )
    assert not any(
        str(entity.dxf.get("layer", "")).startswith("E-")
        for entity in sanitary.modelspace()
    )
    assert all(
        data.get("cad_sheet_id") and data.get("source_layer")
        for document in documents.values()
        for entity in document.modelspace()
        for data in [_xdata(entity)]
    )
    assert all(
        document.dxfversion >= "AC1024"
        and document.header.get("$INSUNITS") == 4
        and not list(document.audit().errors)
        for document in documents.values()
    )


@pytest.mark.asyncio
async def test_discipline_plan_entities_apply_brief_bearing_to_wcs() -> None:
    spec = _three_phase_spec()
    spec["orientation"] = "east"
    input_data = await _input_from_spec(spec)
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        bundle = {name: package.read(name) for name in package.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    package_contract = json.loads(bundle["proofs/cad_package_contract.json"])
    coordinate = package_contract["coordinate_system"]
    assert coordinate == {
        "units": "millimeters",
        "x_axis": "EAST",
        "y_axis": "NORTH",
        "origin": [0.0, 0.0, 0.0],
        "orientation": "east",
        "building_rotation_deg": 90.0,
        "source_status": "explicit_design_input",
        "export_tolerance_mm": 1.0,
    }

    report = build_discipline_cad_truth_report(manifest, bundle)
    assert report["verdict"] == "PASS", report["errors"]
    assert any(
        check["check"] == "P-SANITARY.dxf:plan_entities_registered_in_wcs"
        and check["pass"]
        for check in report["checks"]
    )

    sanitary = ezdxf.read(
        io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    source_fixture = input_data.dxf_composition.fixtures[0]
    fixture_entity = next(
        entity
        for entity in sanitary.modelspace().query("CIRCLE")
        if _xdata(entity).get("fixture_id") == source_fixture.fixture_id
        and _xdata(entity).get("cad_sheet_id")
        == f"P-20{source_fixture.floor_number}"
    )
    fixture_center = fixture_entity.dxf.center
    assert float(fixture_center.x) == pytest.approx(
        float(source_fixture.y_mm), abs=1.0
    )
    assert float(fixture_center.y) == pytest.approx(
        -float(source_fixture.x_mm), abs=1.0
    )
    assert _xdata(fixture_entity)["coordinate_frame"] == "WCS"
    assert _xdata(fixture_entity)["wcs_rotation_deg"] == "90"

    detail_sheets = [
        row for file_contract in package_contract["files"]
        if file_contract["file_name"] == "P-SANITARY.dxf"
        for row in file_contract["sheets"] if row["model_kind"] == "wet_room_detail"
    ]
    for detail in detail_sheets:
        source_id = detail["viewport_crop_source_id"]
        expected = {
            fixture.fixture_id: (float(fixture.y_mm), -float(fixture.x_mm))
            for fixture in input_data.dxf_composition.fixtures if fixture.room_id == source_id
        }
        actual = {
            _xdata(entity)["fixture_id"]: entity
            for entity in sanitary.modelspace().query("CIRCLE")
            if _xdata(entity).get("cad_sheet_id") == detail["sheet_id"]
            and _xdata(entity).get("fixture_id")
        }
        assert actual.keys() == expected.keys()
        for fixture_id, entity in actual.items():
            assert (entity.dxf.center.x, entity.dxf.center.y) == pytest.approx(
                expected[fixture_id], abs=1.0
            ), "Wet-room details must retain the same WCS as their parent plan"
        viewport = next(vp for vp in sanitary.layout(detail["sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0)
        layout = sanitary.layout(detail["sheet_id"])
        assert layout.dxf.plot_origin_x_offset == pytest.approx(-layout.dxf.left_margin)
        assert layout.dxf.plot_origin_y_offset == pytest.approx(-layout.dxf.bottom_margin)
        assert (
            layout.dxf.top_margin, layout.dxf.right_margin,
            layout.dxf.bottom_margin, layout.dxf.left_margin,
        ) == pytest.approx((10.0, 10.0, 10.0, 10.0))
        crop = tuple(float(value) for value in _xdata(viewport)["viewport_crop_bounds_mm"].split(","))
        room = next(entity for entity in sanitary.modelspace().query("LWPOLYLINE")
                    if _xdata(entity).get("cad_sheet_id") == detail["sheet_id"]
                    and _xdata(entity).get("source_layer") == "A-ROOM"
                    and _xdata(entity).get("room_id") == source_id)
        assert all(crop[0] <= x <= crop[2] and crop[1] <= y <= crop[3]
                   for x, y in room.get_points("xy"))

    north_stems = [
        entity
        for layout in sanitary.layouts if layout.name != "Model"
        for entity in layout.query("LINE")
        if _xdata(entity).get("north_component") == "stem"
    ]
    assert not [entity for entity in sanitary.modelspace()
                if _has_xdata_marker(entity, "WCS_NORTH")]
    sanitary_plan_sheets = {
        row["sheet_id"]
        for file_contract in package_contract["files"]
        if file_contract["file_name"] == "P-SANITARY.dxf"
        for row in file_contract["sheets"]
        if row["model_kind"]
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    }
    assert {_xdata(entity)["cad_sheet_id"] for entity in north_stems} == (
        sanitary_plan_sheets
    )
    assert len(north_stems) == len(sanitary_plan_sheets)
    for stem in north_stems:
        viewport = next(vp for vp in sanitary.layout(_xdata(stem)["cad_sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1)
        twist = float(viewport.dxf.view_twist_angle)
        dx, dy = stem.dxf.end.x - stem.dxf.start.x, stem.dxf.end.y - stem.dxf.start.y
        # Undo paper-space twist; the printed vector must still be true north.
        assert dx * math.cos(twist) - dy * math.sin(twist) == pytest.approx(0, abs=1e-6)
        assert dx * math.sin(twist) + dy * math.cos(twist) > 0
    for detail in detail_sheets:
        viewport = next(vp for vp in sanitary.layout(detail["sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0)
        stem = next(entity for entity in north_stems if _xdata(entity)["cad_sheet_id"] == detail["sheet_id"])
        center, width, height = viewport.dxf.center, viewport.dxf.width, viewport.dxf.height
        assert all(center.x - width / 2 <= point.x <= center.x + width / 2
                   and center.y - height / 2 <= point.y <= center.y + height / 2
                   for point in (stem.dxf.start, stem.dxf.end)), "Detail north must be visible on paper"

    tampered_bundle = dict(bundle)
    tampered_manifest = deepcopy(manifest)
    tags = [
        (
            tag.code,
            "wcs_rotation_deg=0"
            if str(tag.value).startswith("wcs_rotation_deg=")
            else tag.value,
        )
        for tag in fixture_entity.get_xdata("SCAFFOLD")
    ]
    fixture_entity.set_xdata("SCAFFOLD", tags)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(
        row
        for row in tampered_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(
        tampered_manifest,
        tampered_bundle,
    )
    assert tampered_report["verdict"] == "FAIL"
    assert any(
        "declared WCS rotation" in error
        for error in tampered_report["errors"]
    )

    # A correct plan copy must not hide a displaced detail copy of the fixture.
    sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
    detail_fixture = next(entity for entity in sanitary.modelspace().query("CIRCLE")
                          if _xdata(entity).get("cad_sheet_id") == detail_sheets[0]["sheet_id"]
                          and _xdata(entity).get("fixture_id"))
    detail_fixture.translate(25.0, 0.0, 0.0)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(row for row in tampered_manifest["cad_package_contract"]["discipline_files"]
         if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(tampered_manifest, tampered_bundle)
    assert tampered_report["verdict"] == "FAIL"
    assert any("fixture positions differ" in error for error in tampered_report["errors"])

    sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
    room = next(entity for entity in sanitary.modelspace().query("LWPOLYLINE")
                if _xdata(entity).get("cad_sheet_id") == detail_sheets[0]["sheet_id"]
                and _xdata(entity).get("source_layer") == "A-ROOM")
    room.translate(25.0, 0.0, 0.0)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(row for row in tampered_manifest["cad_package_contract"]["discipline_files"]
         if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(tampered_manifest, tampered_bundle)
    assert tampered_report["verdict"] == "FAIL"
    assert any("detail architectural context differs" in error for error in tampered_report["errors"])


@pytest.mark.asyncio
async def test_site_annotations_follow_final_rotated_viewport_scale() -> None:
    spec = _scenario_spec(
        floors=2,
        bedrooms=4,
        bathrooms=3,
        phases=3,
        solar_intent="ready",
        layout_variant="wet_core_right",
    )
    spec["orientation"] = "east"
    generated = await DXFGenerator().generate(await _input_from_spec(spec))

    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        architecture = ezdxf.read(
            io.StringIO(package.read("A-ARCH.dxf").decode("utf-8"))
        )

    architecture_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row
        for row in architecture_contract["sheets"]
        if row["sheet_id"] == "A-101"
    )
    scale = int(site_contract["viewport_scale"].split(":", 1)[1])
    # The smaller title/information band makes 1:100 fit after the final WCS
    # rotation. It is more legible than the former 1:150 fallback; retain the
    # meaningful contract: a supported scale with 2.5 mm plotted text.
    assert scale in {100, 150, 200, 250, 500}
    site_text_entities = [
        entity
        for entity in architecture.modelspace()
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "A-101"
    ]
    assert site_text_entities
    assert min(
        float(
            entity.dxf.get(
                "char_height" if entity.dxftype() == "MTEXT" else "height",
                0.0,
            )
        )
        / scale
        for entity in site_text_entities
    ) >= 2.5
    assert all(
        not (95.0 < (float(entity.dxf.get("rotation", 0.0)) % 360.0) < 275.0)
        for entity in site_text_entities
    )


@pytest.mark.asyncio
async def test_site_annotation_lanes_separate_multiple_frontages_and_services() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    site = input_data.dxf_composition.site_boundary
    assert site is not None
    site.road_frontages = [
        {
            "road_id": "edge-0-1",
            "start_vertex_index": 0,
            "end_vertex_index": 1,
            "road_name": "ROAD FRONTAGE",
            "road_width_m": None,
            "source_status": "needs_data",
        },
        {
            "road_id": "edge-1-2",
            "start_vertex_index": 1,
            "end_vertex_index": 2,
            "road_name": "ROAD FRONTAGE",
            "road_width_m": None,
            "source_status": "needs_data",
        },
    ]
    site.utility_connections = [
        {
            "feature_id": "utility-water-candidate",
            "feature_type": "water_service_candidate",
            "label": "PRELIMINARY WATER CONNECTION",
            "x_mm": 1_953.0,
            "y_mm": 80.0,
            "source_status": "derived_preliminary",
        },
        {
            "feature_id": "utility-electrical-candidate",
            "feature_type": "electrical_service_candidate",
            "label": "PRELIMINARY ELECTRICAL CONNECTION",
            "x_mm": 10_038.0,
            "y_mm": 80.0,
            "source_status": "derived_preliminary",
        },
    ]

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        architecture = ezdxf.read(
            io.StringIO(package.read("A-ARCH.dxf").decode("utf-8"))
        )
    architecture_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row
        for row in architecture_contract["sheets"]
        if row["sheet_id"] == "A-101"
    )

    metrics = _model_metrics(architecture, site_contract)
    assert metrics["collision_pair_count"] == 0, metrics["collision_examples"]
    assert metrics["text_zone_overflow_count"] == 0


@pytest.mark.asyncio
async def test_structural_preliminary_plan_exposes_source_limits_on_the_sheet() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    source_footings = [
        {
            "id": f"65000000-0000-0000-0000-{index:012d}",
            "column_id": f"66000000-0000-0000-0000-{index:012d}",
            "footing_type": "isolated",
            "x_mm": x_mm,
            "y_mm": y_mm,
            "width_mm": 1_200.0,
            "length_mm": 1_200.0,
            "depth_mm": 300.0,
            "source_status": "preliminary",
        }
        for index, (x_mm, y_mm) in enumerate(
            (
                (-600.0, -600.0),
                (9_400.0, -600.0),
                (-600.0, 8_400.0),
                (9_400.0, 8_400.0),
            ),
            start=1,
        )
    ]
    input_data.dxf_composition.footings = DXFFootingInput(footings=source_footings)
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        structural = ezdxf.read(
            io.StringIO(
                package.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8")
            )
        )
    structural_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "S-STRUCTURAL-PRELIM.dxf"
    )
    foundation_contract = next(
        row
        for row in structural_contract["sheets"]
        if row["sheet_id"] == "S-101"
    )
    visible_notes = [
        entity.dxf.text
        for entity in structural.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "S-101"
    ]

    assert any("PRELIMINARY" in value for value in visible_notes)
    assert any("NEEDS ENGINEER INPUT" in value for value in visible_notes)
    metrics = _model_metrics(structural, foundation_contract)
    assert metrics["text_count"] >= 2
    assert metrics["editable_entity_count"] >= 5

    footing_labels = {
        _xdata(entity)["footing_id"]: entity.dxf.text
        for entity in structural.modelspace().query("TEXT")
        if _has_xdata_marker(entity, "STRUCTURAL_FOOTING_LABEL")
    }
    reversed_input = await _input_from_spec(_three_phase_spec())
    reversed_input.dxf_composition.footings = DXFFootingInput(
        footings=list(reversed(source_footings))
    )
    reversed_generated = await DXFGenerator().generate(reversed_input)
    with zipfile.ZipFile(io.BytesIO(reversed_generated.content)) as package:
        reversed_structural = ezdxf.read(
            io.StringIO(
                package.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8")
            )
        )
    reversed_labels = {
        _xdata(entity)["footing_id"]: entity.dxf.text
        for entity in reversed_structural.modelspace().query("TEXT")
        if _has_xdata_marker(entity, "STRUCTURAL_FOOTING_LABEL")
    }
    assert reversed_labels == footing_labels


@pytest.mark.asyncio
async def test_discipline_truth_gate_reads_delivered_bytes_and_rejects_tampering() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        bundle = {name: package.read(name) for name in package.namelist()}
    manifest = json.loads(bundle["manifest.json"])

    report = build_discipline_cad_truth_report(manifest, bundle)
    assert report["verdict"] == "PASS", report["errors"]
    assert report["truth_score"] == 100.0
    assert {row["file_name"] for row in report["files"]} == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    }
    assert all(row["verdict"] == "PASS" for row in report["files"])

    drawing_set_proof = json.loads(bundle["proofs/drawing_set_model.json"])
    assert drawing_set_proof["lineage"] == {
        key: manifest[key]
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }

    for mutation in (
        "alias_text",
        "alias_metadata",
        "human_name",
        "gap_caption",
        "context_geometry",
    ):
        alias_bundle = dict(bundle)
        alias_manifest = deepcopy(manifest)
        sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
        if mutation == "context_geometry":
            context = next(entity for entity in sanitary.modelspace()
                           if _xdata(entity).get("cad_sheet_id") == "P-201"
                           and _xdata(entity).get("source_layer") == "A-FIXT"
                           and not _xdata(entity).get("presentation_fixture_type"))
            sanitary.modelspace().delete_entity(context)
        elif mutation == "gap_caption":
            label = next(entity for entity in sanitary.layout("P-201").query("TEXT")
                         if str(entity.dxf.text).startswith("GAPS:"))
            assert "ARCH_DOOR_SOURCE_GAP" in str(label.dxf.text)
            label.dxf.text = "GAPS: NONE DECLARED"
        else:
            role = "name" if mutation == "human_name" else "reference"
            label = next(
                entity for entity in sanitary.layout("P-201").query("TEXT")
                if _xdata(entity).get("fixture_id")
                and _xdata(entity).get("display_id")
                and _xdata(entity).get("callout_label_role") == role
            )
            label.dxf.text = "Wrong fixture name" if mutation == "human_name" else "L01-LAV-99"
        if mutation == "alias_metadata":
            label.set_xdata("SCAFFOLD", [
                (tag.code, "display_id=L01-LAV-99" if str(tag.value).startswith("display_id=") else tag.value)
                for tag in label.get_xdata("SCAFFOLD")
            ])
        stream = io.StringIO()
        sanitary.write(stream)
        alias_bundle["P-SANITARY.dxf"] = stream.getvalue().encode("utf-8")
        next(row for row in alias_manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(alias_bundle["P-SANITARY.dxf"]).hexdigest()
        alias_report = build_discipline_cad_truth_report(alias_manifest, alias_bundle)
        assert alias_report["verdict"] == "FAIL"
        expected_error = {
            "gap_caption": "gap note",
            "context_geometry": "architectural context",
            "human_name": "fixture name",
        }.get(mutation, "printed reference")
        assert any(expected_error in error for error in alias_report["errors"])

    missing_support_bundle = dict(bundle)
    missing_support_bundle.pop("cross-artifact-trace.json")
    missing_support_report = build_discipline_cad_truth_report(
        manifest,
        missing_support_bundle,
    )
    assert missing_support_report["verdict"] == "FAIL"
    assert any(
        "support files" in error.lower()
        for error in missing_support_report["errors"]
    )

    ctb_bundle = dict(bundle)
    ctb_bundle["plot-styles/SCAFFOLD-MONO.ctb"] = b"not-a-native-ctb"
    ctb_report = build_discipline_cad_truth_report(manifest, ctb_bundle)
    assert ctb_report["verdict"] == "FAIL"
    assert any("dws/ctb" in error.lower() for error in ctb_report["errors"])

    riser_bundle = dict(bundle)
    riser_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(riser_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    riser_line = next(
        entity
        for entity in sanitary.modelspace().query("LINE")
        if _has_xdata_marker(entity, "SANITARY_RISER")
        and _xdata(entity).get("route_id")
    )
    sanitary.modelspace().delete_entity(riser_line)
    stream = io.StringIO()
    sanitary.write(stream)
    riser_bytes = stream.getvalue().encode("utf-8")
    riser_bundle["P-SANITARY.dxf"] = riser_bytes
    next(
        row
        for row in riser_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(riser_bytes).hexdigest()
    riser_report = build_discipline_cad_truth_report(riser_manifest, riser_bundle)
    assert riser_report["verdict"] == "FAIL"
    assert any("riser route coverage" in error.lower() for error in riser_report["errors"])

    hash_manifest = deepcopy(manifest)
    hash_manifest["cad_package_contract"]["discipline_files"][0]["sha256"] = "0" * 64
    hash_report = build_discipline_cad_truth_report(hash_manifest, bundle)
    assert hash_report["verdict"] == "FAIL"
    assert any("sha256" in error.lower() for error in hash_report["errors"])

    circuit_bundle = dict(bundle)
    circuit_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(circuit_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    circuit_entity = next(
        entity
        for entity in electrical.modelspace()
        if _xdata(entity).get("circuit_id")
    )
    circuit_tags = [
        (
            tag.code,
            "circuit_id=TAMPERED-CIRCUIT"
            if str(tag.value).startswith("circuit_id=")
            else tag.value,
        )
        for tag in circuit_entity.get_xdata("SCAFFOLD")
    ]
    circuit_entity.set_xdata("SCAFFOLD", circuit_tags)
    circuit_stream = io.StringIO()
    electrical.write(circuit_stream)
    circuit_bytes = circuit_stream.getvalue().encode("utf-8")
    circuit_bundle["E-ELECTRICAL.dxf"] = circuit_bytes
    next(
        row
        for row in circuit_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(circuit_bytes).hexdigest()
    circuit_report = build_discipline_cad_truth_report(
        circuit_manifest,
        circuit_bundle,
    )
    assert circuit_report["verdict"] == "FAIL"
    assert any("circuit" in error.lower() for error in circuit_report["errors"])

    breaker_bundle = dict(bundle)
    breaker_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(breaker_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    breaker_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype() == "INSERT"
        and _xdata(entity).get("breaker_a")
    )
    breaker_tags = [
        (
            tag.code,
            "breaker_a=999"
            if str(tag.value).startswith("breaker_a=")
            else tag.value,
        )
        for tag in breaker_entity.get_xdata("SCAFFOLD")
    ]
    breaker_entity.set_xdata("SCAFFOLD", breaker_tags)
    breaker_stream = io.StringIO()
    electrical.write(breaker_stream)
    breaker_bytes = breaker_stream.getvalue().encode("utf-8")
    breaker_bundle["E-ELECTRICAL.dxf"] = breaker_bytes
    next(
        row
        for row in breaker_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(breaker_bytes).hexdigest()
    breaker_report = build_discipline_cad_truth_report(
        breaker_manifest,
        breaker_bundle,
    )
    assert breaker_report["verdict"] == "FAIL"
    assert any("breaker_a" in error for error in breaker_report["errors"])

    slope_bundle = dict(bundle)
    slope_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(slope_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    slope_entity = next(
        entity
        for entity in sanitary.modelspace().query("LWPOLYLINE")
        if _xdata(entity).get("route_id")
        and _xdata(entity).get("slope_percent")
    )
    slope_tags = [
        (
            tag.code,
            "slope_percent=99"
            if str(tag.value).startswith("slope_percent=")
            else tag.value,
        )
        for tag in slope_entity.get_xdata("SCAFFOLD")
    ]
    slope_entity.set_xdata("SCAFFOLD", slope_tags)
    slope_stream = io.StringIO()
    sanitary.write(slope_stream)
    slope_bytes = slope_stream.getvalue().encode("utf-8")
    slope_bundle["P-SANITARY.dxf"] = slope_bytes
    next(
        row
        for row in slope_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(slope_bytes).hexdigest()
    slope_report = build_discipline_cad_truth_report(slope_manifest, slope_bundle)
    assert slope_report["verdict"] == "FAIL"
    assert any("slope_percent" in error for error in slope_report["errors"])

    crop_bundle = dict(bundle)
    crop_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(crop_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    wet_room_viewport = next(
        viewport
        for viewport in sanitary.layout("P-701").query("VIEWPORT")
        if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
    )
    crop_tags = [
        (
            tag.code,
            "viewport_crop_mode=untrusted"
            if str(tag.value).startswith("viewport_crop_mode=")
            else tag.value,
        )
        for tag in wet_room_viewport.get_xdata("SCAFFOLD")
    ]
    wet_room_viewport.set_xdata("SCAFFOLD", crop_tags)
    crop_stream = io.StringIO()
    sanitary.write(crop_stream)
    crop_bytes = crop_stream.getvalue().encode("utf-8")
    crop_bundle["P-SANITARY.dxf"] = crop_bytes
    next(
        row
        for row in crop_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(crop_bytes).hexdigest()
    crop_report = build_discipline_cad_truth_report(crop_manifest, crop_bundle)
    assert crop_report["verdict"] == "FAIL"
    assert any("crop is not visible" in error.lower() for error in crop_report["errors"])

    annotation_bundle = dict(bundle)
    annotation_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(annotation_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    annotation_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "E-201"
        and _xdata(entity).get("room_id")
    )
    annotation_entity.translate(10.0, 0.0, 0.0)
    annotation_stream = io.StringIO()
    electrical.write(annotation_stream)
    annotation_bytes = annotation_stream.getvalue().encode("utf-8")
    annotation_bundle["E-ELECTRICAL.dxf"] = annotation_bytes
    next(
        row
        for row in annotation_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(annotation_bytes).hexdigest()
    annotation_report = build_discipline_cad_truth_report(
        annotation_manifest,
        annotation_bundle,
    )
    assert annotation_report["verdict"] == "PASS", annotation_report["errors"]

    coordinate_bundle = dict(bundle)
    coordinate_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(coordinate_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    context_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype()
        in {"ARC", "CIRCLE", "ELLIPSE", "INSERT", "LINE", "LWPOLYLINE", "POLYLINE", "SPLINE"}
        and _xdata(entity).get("cad_sheet_id") == "E-201"
        and _xdata(entity).get("room_id")
    )
    context_entity.translate(10.0, 0.0, 0.0)
    coordinate_stream = io.StringIO()
    electrical.write(coordinate_stream)
    coordinate_bytes = coordinate_stream.getvalue().encode("utf-8")
    coordinate_bundle["E-ELECTRICAL.dxf"] = coordinate_bytes
    next(
        row
        for row in coordinate_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(coordinate_bytes).hexdigest()
    coordinate_report = build_discipline_cad_truth_report(
        coordinate_manifest,
        coordinate_bundle,
    )
    assert coordinate_report["verdict"] == "FAIL"
    assert any(
        "differs from a-arch" in error.lower()
        for error in coordinate_report["errors"]
    ), coordinate_report["errors"]

    layout_bundle = dict(bundle)
    layout_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(layout_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    sanitary.layouts.delete("P-202")
    layout_stream = io.StringIO()
    sanitary.write(layout_stream)
    layout_bytes = layout_stream.getvalue().encode("utf-8")
    layout_bundle["P-SANITARY.dxf"] = layout_bytes
    next(
        row
        for row in layout_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(layout_bytes).hexdigest()
    layout_report = build_discipline_cad_truth_report(layout_manifest, layout_bundle)
    assert layout_report["verdict"] == "FAIL"
    assert any("P-202" in error for error in layout_report["errors"])

    visible_lineage_bundle = dict(bundle)
    visible_lineage_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(visible_lineage_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    leaked_lineage = electrical.layout("E-201").add_text(
        "30000000-0000-0000-0000-000000000028",
        dxfattribs={"height": 2.5, "layer": "X-NOTE"},
    )
    leaked_lineage.set_placement((10.0, 10.0))
    lineage_stream = io.StringIO()
    electrical.write(lineage_stream)
    lineage_bytes = lineage_stream.getvalue().encode("utf-8")
    visible_lineage_bundle["E-ELECTRICAL.dxf"] = lineage_bytes
    next(
        row
        for row in visible_lineage_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(lineage_bytes).hexdigest()
    visible_lineage_report = build_discipline_cad_truth_report(
        visible_lineage_manifest,
        visible_lineage_bundle,
    )
    assert visible_lineage_report["verdict"] == "FAIL"
    assert any(
        "raw uuid/hash lineage" in error.lower()
        for error in visible_lineage_report["errors"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("solar_intent", "expected_solar_types"),
    [
        ("none", set()),
        ("ready", {"future_connection"}),
        (
            "installed",
            {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
        ),
    ],
)
async def test_dxf_sld_uses_the_same_topology_symbols_and_connections(
    solar_intent: str,
    expected_solar_types: set[str],
) -> None:
    input_data = await _input_from_spec(
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent=solar_intent,
            layout_variant="wet_core_left",
        )
    )
    topology, _panel = build_electrical_models(input_data)
    topology_payload = topology.to_payload()
    expected_devices = {
        device.device_id: device.semantic_type for device in topology.devices
    }
    expected_connections = {
        connection.connection_id for connection in topology.connections
    }
    assert {
        device.semantic_type
        for device in topology.devices
        if device.device_id.startswith("PV-")
    } == expected_solar_types

    composition = input_data.dxf_composition
    assert composition is not None
    mapped_solar = {
        str(device.topology_device_id): str(device.semantic_type)
        for device in composition.devices
        if device.topology_device_id
    }
    expected_solar_devices = {
        device_id: semantic_type
        for device_id, semantic_type in expected_devices.items()
        if device_id.startswith("PV-")
    }
    assert mapped_solar == expected_solar_devices

    generated = await DXFGenerator().generate(input_data)
    actual_devices: dict[str, tuple[str, str]] = {}
    actual_connections: set[str] = set()
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
        electrical_sheets = [
            sheet
            for floor in manifest["floors"]
            for sheet in floor["auxiliary_sheets"]
            if sheet["layout_name"] == "E-SLD"
        ]
        assert len(electrical_sheets) == 1
        legacy_document = ezdxf.read(
            io.StringIO(bundle.read("dxf/floor-1.dxf").decode("utf-8"))
        )
        legacy_layout = legacy_document.layout("E-SLD")
        legacy_viewport = next(
            viewport
            for viewport in legacy_layout.query("VIEWPORT")
            if int(viewport.dxf.get("status", 0)) > 0
            and str(viewport.dxf.get("layer", "")) == "X-VPORT"
        )
        legacy_entities = [
            entity
            for entity in legacy_document.modelspace()
            if _xdata(entity).get("sheet_layout") == "E-SLD"
        ]
        legacy_extents = bbox.extents(legacy_entities, fast=True)
        legacy_center = legacy_viewport.dxf.view_center_point
        legacy_half_height = float(legacy_viewport.dxf.view_height) / 2.0
        legacy_half_width = legacy_half_height * (
            float(legacy_viewport.dxf.width) / float(legacy_viewport.dxf.height)
        )
        assert legacy_extents.has_data
        assert float(legacy_extents.extmin.x) >= (
            float(legacy_center.x) - legacy_half_width - 1.0
        )
        assert float(legacy_extents.extmax.x) <= (
            float(legacy_center.x) + legacy_half_width + 1.0
        )
        assert float(legacy_extents.extmin.y) >= (
            float(legacy_center.y) - legacy_half_height - 1.0
        )
        assert float(legacy_extents.extmax.y) <= (
            float(legacy_center.y) + legacy_half_height + 1.0
        )
        discipline_contract = next(
            item
            for item in manifest["cad_package_contract"]["discipline_files"]
            if item["file_name"] == "E-ELECTRICAL.dxf"
        )
        discipline_document = ezdxf.read(
            io.StringIO(bundle.read("E-ELECTRICAL.dxf").decode("utf-8"))
        )
        sld_contract = next(
            sheet for sheet in discipline_contract["sheets"]
            if sheet["sheet_id"] == "E-601"
        )
        assert _model_metrics(
            discipline_document, sld_contract,
        )["collision_pair_count"] == 0
        sld_layout = discipline_document.layout("E-601")
        assert not list(sld_layout.query('*[layer=="X-SCBAR"]'))
        assert any(
            "SCALE NTS" in str(entity.dxf.get("text", ""))
            for entity in sld_layout.query("TEXT")
        )
        for name in bundle.namelist():
            if not name.endswith(".dxf"):
                continue
            document = ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for entity in document.modelspace():
                data = _xdata(entity)
                topology_device_id = data.get("topology_device_id")
                if topology_device_id and entity.dxftype() == "INSERT":
                    actual_devices[topology_device_id] = (
                        str(data.get("semantic_type") or ""),
                        str(entity.dxf.name),
                    )
                connection_id = data.get("connection_id")
                if connection_id:
                    actual_connections.add(connection_id)

    assert set(actual_devices) == set(expected_devices)
    assert {
        device_id: semantic_type
        for device_id, (semantic_type, _block_name) in actual_devices.items()
    } == expected_devices
    assert all(block_name.startswith("SCAFFOLD-E-") for _, block_name in actual_devices.values())
    assert actual_connections == expected_connections
    assert all(
        _xdata_source_hash == str(topology_payload["model_hash"])
        for _xdata_source_hash in {
            str(device.source_ref.get("source_model_hash") or "")
            for device in composition.devices
            if device.topology_device_id
        }
    )
    electrical_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "E-SLD"
    )
    assert electrical_score["score"] >= 80.0
    assert electrical_score["local_verdict"] == "PASS"


@pytest.mark.asyncio
async def test_engineer_artifacts_share_exact_mep_trace() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    sld = await SLDGenerator().generate(input_data)
    load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
    pipe = await PipeLayoutGenerator().generate(input_data)
    dxf = await DXFGenerator().generate(input_data)
    fixture_schedule = await ScheduleGenerator("FIXTURE-SCHEDULE").generate(input_data)
    route_model = build_sanitary_route_model(input_data)
    expected_aliases = {fixture.fixture_id: fixture.display_id for fixture in route_model.fixtures}
    assert len(set(expected_aliases.values())) == len(expected_aliases)
    workbook = load_workbook(io.BytesIO(fixture_schedule.content), data_only=False)
    actual_aliases = {
        row[1]: row[9]
        for row in workbook.active.iter_rows(values_only=True)
        if len(row) >= 10 and row[1] in expected_aliases
    }
    assert actual_aliases == expected_aliases
    pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pipe.content)).pages)
    assert all(alias in pdf_text for alias in expected_aliases.values())
    assert "SOIL DN100 [DERIVED DRAFT] slope 1:100" in pdf_text
    assert "DRAIN DN50 [DERIVED DRAFT] slope 1:50" in pdf_text
    with zipfile.ZipFile(io.BytesIO(dxf.content)) as archive:
        sanitary_dxf = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8")))
    dxf_aliases = {
        _xdata(entity)["fixture_id"]: str(entity.dxf.text)
        for layout in sanitary_dxf.layouts for entity in layout
        if entity.dxftype() == "TEXT"
        and _xdata(entity).get("fixture_id") in expected_aliases
        and _xdata(entity).get("schedule_field") == "FIXTURE ID"
    }
    assert dxf_aliases == expected_aliases

    export_map = {
        "SLD": _export_for_parity(input_data, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
        "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "PASS", proof["errors"]
    assert proof["actual_source_completeness"] == {
        "electrical_pct": 100.0,
        "sanitary_pct": 100.0,
        "overall_pct": 100.0,
    }
    assert proof["proof_hash"]
    assert all(check["pass"] for check in proof["checks"])


@pytest.mark.asyncio
async def test_electrical_completeness_rejects_missing_rendered_value() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, panel = build_electrical_models(input_data)
    broken_topology_circuits = list(topology.circuits)
    broken_panel_circuits = list(panel.circuits)
    broken_topology_circuits[0] = replace(
        broken_topology_circuits[0],
        breaker_a=None,
    )
    broken_panel_circuits[0] = replace(
        broken_panel_circuits[0],
        breaker_a=None,
    )

    trace = build_electrical_artifact_trace(
        replace(topology, circuits=broken_topology_circuits),
        replace(panel, circuits=broken_panel_circuits),
    )

    assert trace["actual_source_completeness_pct"] < 100.0


@pytest.mark.asyncio
async def test_engineer_parity_rejects_valid_trace_from_other_brief() -> None:
    three_phase = await _input_from_spec(_three_phase_spec())
    one_phase = await _input_from_spec(_one_phase_spec())
    sld = await SLDGenerator().generate(three_phase)
    load_from_other_brief = await ScheduleGenerator("LOAD-SCHEDULE").generate(
        one_phase
    )
    pipe = await PipeLayoutGenerator().generate(three_phase)
    dxf = await DXFGenerator().generate(three_phase)

    export_map = {
        "SLD": _export_for_parity(three_phase, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(
            three_phase,
            load_from_other_brief,
            2,
        ),
        "PIPE-LAYOUT": _export_for_parity(three_phase, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(three_phase, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "FAIL"
    assert "SLD and LOAD-SCHEDULE electrical traces differ" in proof["errors"]


@pytest.mark.asyncio
async def test_phase28_house_variation_matrix_is_source_driven() -> None:
    scenarios = (
        _scenario_spec(
            floors=1,
            bedrooms=2,
            bathrooms=1,
            phases=1,
            solar_intent="none",
            layout_variant="area_rows",
        ),
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=1,
            solar_intent="ready",
            layout_variant="wet_core_left",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent="none",
            layout_variant="wet_core_right",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=4,
            bathrooms=3,
            phases=3,
            solar_intent="installed",
            layout_variant="area_rows",
        ),
    )
    model_signatures: set[tuple[str, str, str]] = set()

    for scenario_index, spec in enumerate(scenarios, start=1):
        spec["orientation"] = ("north", "east", "south", "west")[scenario_index - 1]
        input_data = await _input_from_spec(spec)
        topology, _panel = build_electrical_models(input_data)
        route_model = build_sanitary_route_model(input_data)
        drawing_set = build_drawing_set_model(input_data)
        sld = await SLDGenerator().generate(input_data)
        load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
        pipe = await PipeLayoutGenerator().generate(input_data)
        dxf = await DXFGenerator().generate(input_data)
        export_map = {
            "SLD": _export_for_parity(input_data, sld, 1),
            "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
            "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
            "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
        }
        parity = build_engineer_package_parity(export_map)

        assert topology.phase_count == int(
            spec["electrical"]["supply"]["phases"]
        )
        expected_solar_types = {
            "none": set(),
            "ready": {"future_connection"},
            "installed": {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
        }[str(spec["solar_intent"])]
        actual_solar_types = {
            device.semantic_type
            for device in topology.devices
            if device.device_id.startswith("PV-")
        }
        assert actual_solar_types == expected_solar_types
        assert sld.metadata["circuit_count"] == load.metadata["circuit_count"]
        assert pipe.metadata["fixture_count"] == len(route_model.fixtures)
        assert parity["verdict"] == "PASS", {
            "scenario": scenario_index,
            "errors": parity["errors"],
        }
        assert parity["actual_source_completeness"]["overall_pct"] == 100.0

        with zipfile.ZipFile(io.BytesIO(dxf.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            scorecards = json.loads(
                bundle.read("proofs/drawing_sheet_scorecards.json")
            )
            cad_truth = json.loads(bundle.read("proofs/cad_discipline_truth.json"))
            architecture_document = ezdxf.read(
                io.StringIO(bundle.read("A-ARCH.dxf").decode("utf-8"))
            )
            sanitary_document = ezdxf.read(
                io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
            )
        architecture_file = next(
            file for file in manifest["cad_package_contract"]["discipline_files"]
            if file["file_name"] == "A-ARCH.dxf"
        )
        for sheet in architecture_file["sheets"]:
            if sheet["model_kind"] == "floor_plan":
                metrics = _model_metrics(architecture_document, sheet)
                assert metrics["room_label_dimension_overlap_count"] == 0, (
                    scenario_index, sheet["sheet_id"]
                )
                assert metrics["room_label_fixture_overlap_count"] == 0, (
                    scenario_index, sheet["sheet_id"]
                )
        details = [sheet for file in manifest["cad_package_contract"]["discipline_files"]
                   for sheet in file["sheets"] if sheet["model_kind"] == "wet_room_detail"]
        assert {sheet["viewport_crop"]["source_id"] for sheet in details} == {
            fixture.room_id for fixture in route_model.fixtures
        }
        assert all(sheet["viewport_scale"] == "1:25" for sheet in details)
        sanitary_file = next(
            file
            for file in manifest["cad_package_contract"]["discipline_files"]
            if file["file_name"] == "P-SANITARY.dxf"
        )
        sanitary_zones = [
            sheet
            for sheet in sanitary_file["sheets"]
            if sheet["model_kind"] == "sanitary_plan_zone"
        ]
        for overview in (
            sheet
            for sheet in sanitary_file["sheets"]
            if sheet["model_kind"] == "sanitary_plan"
        ):
            floor_zones = [
                zone
                for zone in sanitary_zones
                if zone["floor_number"] == overview["floor_number"]
            ]
            if overview["viewport_scale"] != "1:50":
                assert floor_zones
                assert all(zone["viewport_scale"] == "1:50" for zone in floor_zones)
                assert all(zone["viewport_twist_deg"] == 0 for zone in floor_zones)
                for zone in floor_zones:
                    metrics = _model_metrics(sanitary_document, zone)
                    assert metrics["viewport_clipped_entity_count"] == 0, {
                        "scenario": scenario_index,
                        "sheet_id": zone["sheet_id"],
                        "metrics": metrics,
                    }
                    assert metrics["collision_pair_count"] == 0, {
                        "scenario": scenario_index,
                        "sheet_id": zone["sheet_id"],
                        "metrics": metrics,
                    }
        assert cad_truth["verdict"] == "PASS", {"scenario": scenario_index, "errors": cad_truth["errors"]}
        assert scorecards["local_verdict"] == "PASS"
        assert all(
            float(scorecard["score"]) >= 80.0
            for scorecard in scorecards["scorecards"]
        )
        model_signatures.add(
            (
                str(topology.to_payload()["model_hash"]),
                str(route_model.to_payload()["model_hash"]),
                drawing_set.model_hash,
            )
        )

    assert len(model_signatures) == len(scenarios)


@pytest.mark.asyncio
async def test_live_scenario_b_room_program_fits_readable_sanitary_scales() -> None:
    """Protect the exact 2-floor room-program shape that failed live export."""
    spec = _scenario_spec(
        floors=2,
        bedrooms=2,
        bathrooms=2,
        phases=1,
        solar_intent="none",
        layout_variant="wet_core_right",
    )
    room_program = build_residential_room_program(
        floor_count=2,
        bedroom_count=2,
        bathroom_count=2,
        car_count=1,
    )
    spec["rooms"] = [
        {
            "id": f"52000000-0000-0000-0000-{index:012d}",
            "name": room["name"],
            "type": room["room_type"],
            "floor_number": room["floor_number"],
            "width": room["width_m"],
            "length": room["length_m"],
        }
        for index, room in enumerate(
            (room for floor_rooms in room_program for room in floor_rooms), start=1
        )
    ]
    spec["orientation"] = "east"

    generated = await DXFGenerator().generate(await _input_from_spec(spec))
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        sanitary_document = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )
    sanitary = next(
        file
        for file in manifest["cad_package_contract"]["discipline_files"]
        if file["file_name"] == "P-SANITARY.dxf"
    )
    sheets = sanitary["sheets"]
    overviews = [
        sheet for sheet in sheets if sheet["model_kind"] == "sanitary_plan"
    ]
    zones = [
        sheet for sheet in sheets if sheet["model_kind"] == "sanitary_plan_zone"
    ]
    details = [
        sheet for sheet in sheets if sheet["model_kind"] == "wet_room_detail"
    ]

    assert {sheet["floor_number"] for sheet in overviews} == {1, 2}
    assert all(
        sheet["viewport_scale"] in {"1:50", "1:75", "1:100"}
        for sheet in overviews
    )
    assert all(sheet["viewport_scale"] == "1:50" for sheet in zones)
    assert all(sheet["viewport_scale"] == "1:25" for sheet in details)
    assert all(
        float(sheet["viewport_policy"]["bottom_annotation_band_height_mm"])
        >= 17.0
        for sheet in [*overviews, *zones, *details]
    )
    zone_layer_sets = [set(sheet["active_layers"]) for sheet in zones]
    assert all(
        left.isdisjoint(right)
        for index, left in enumerate(zone_layer_sets)
        for right in zone_layer_sets[index + 1 :]
    )
    for overview in overviews:
        assert _model_metrics(sanitary_document, overview)[
            "paper_annotation_viewport_overlap_count"
        ] == 0
        if overview["viewport_scale"] != "1:50":
            assert any(
                zone["floor_number"] == overview["floor_number"] for zone in zones
            )
    for sheet in [*zones, *details]:
        assert _model_metrics(sanitary_document, sheet)[
            "paper_annotation_viewport_overlap_count"
        ] == 0


@pytest.mark.asyncio
async def test_layout_variant_changes_geometry_without_recalculating_loads() -> None:
    base = _scenario_spec(
        floors=1,
        bedrooms=3,
        bathrooms=2,
        phases=1,
        solar_intent="none",
        layout_variant="area_rows",
    )
    inputs: list[GeneratorInput] = []
    for variant in ("area_rows", "wet_core_left", "wet_core_right"):
        candidate = deepcopy(base)
        candidate["program"]["layout_variant"]["value"] = variant
        inputs.append(await _input_from_spec(candidate))

    topologies = [build_electrical_models(item)[0] for item in inputs]
    topology_hashes = {
        str(topology.to_payload()["model_hash"])
        for topology in topologies
    }
    load_signatures = {
        (
            topology.connected_load_va,
            topology.demand_load_va,
            tuple(
                (circuit.circuit_id, circuit.load_va, circuit.demand_load_va)
                for circuit in topology.circuits
            ),
        )
        for topology in topologies
    }
    route_signatures = {
        tuple(
            (circuit.circuit_id, circuit.route_length_m, circuit.voltage_drop_pct)
            for circuit in topology.circuits
        )
        for topology in topologies
    }
    route_hashes = {
        str(build_sanitary_route_model(item).to_payload()["model_hash"])
        for item in inputs
    }
    drawing_hashes = {
        build_drawing_set_model(item).model_hash
        for item in inputs
    }

    assert len(load_signatures) == 1
    assert len(route_signatures) == 3
    assert len(topology_hashes) == 3
    assert len(route_hashes) == 3
    assert len(drawing_hashes) == 3

    repeated = await _input_from_spec(base)
    assert (
        build_drawing_set_model(repeated).model_hash
        == build_drawing_set_model(inputs[0]).model_hash
    )


@pytest.mark.asyncio
async def test_oversized_sanitary_plan_emits_source_backed_enlarged_zones_at_1_50() -> None:
    input_data = await _input_from_spec(
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=1,
            solar_intent="ready",
            layout_variant="area_rows",
        )
    )
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        sanitary = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )

    sanitary_manifest = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    overview = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-201"
    )
    assert overview["viewport_scale"] in {"1:75", "1:100"}

    zones = [
        row
        for row in sanitary_manifest["sheets"]
        if row["model_kind"] == "sanitary_plan_zone"
    ]
    assert zones
    assert all(row["requested_scale"] == "1:50" for row in zones)
    assert all(row["viewport_scale"] == "1:50" for row in zones)
    assert all(row["viewport_twist_deg"] == 0 for row in zones)
    assert all(row["viewport_crop"]["mode"] == "source_plan_zone" for row in zones)
    assert all(row["viewport_crop"]["source_kind"] == "plan_zone" for row in zones)
    assert all(row["viewport_crop"]["source_id"] for row in zones)
    assert all(len(row["viewport_crop"]["bounds_mm"]) == 4 for row in zones)

    zone_ids = {row["sheet_id"] for row in zones}
    zone_fixture_ids = {
        data["fixture_id"]
        for entity in sanitary.modelspace()
        for data in [_xdata(entity)]
        if data.get("cad_sheet_id") in zone_ids and data.get("fixture_id")
    }
    assert zone_fixture_ids == {
        fixture.fixture_id
        for fixture in route_model.fixtures
        if fixture.floor_number == 1
    }

    for plan_sheet in [overview, *zones]:
        plan_layout = sanitary.layout(plan_sheet["sheet_id"])
        assert not any(
            entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_ROUTE_CALLOUT")
            for entity in plan_layout
        )
        assert any(
            entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_PLAN_ROUTE_REFERENCE")
            and "SEE P-602" in str(entity.dxf.get("text", ""))
            for entity in plan_layout.query("TEXT")
        )

    for zone in zones:
        zone_entities = [
            entity
            for entity in sanitary.modelspace()
            if _xdata(entity).get("cad_sheet_id") == zone["sheet_id"]
        ]
        assert any(
            _xdata(entity).get("fixture_id") or _xdata(entity).get("route_id")
            for entity in zone_entities
        ), f'{zone["sheet_id"]} is an empty sanitary coordination zone'
        metrics = _model_metrics(sanitary, zone)
        assert metrics["text_count"] >= 2, {
            "sheet_id": zone["sheet_id"],
            "metrics": metrics,
        }
        assert metrics["viewport_clipped_entity_count"] == 0, (
            f'{zone["sheet_id"]} crop={zone["viewport_crop"]["bounds_mm"]}: '
            f'{metrics["viewport_clipped_entity_examples"]}'
        )
        assert metrics["collision_pair_count"] == 0, {
            "sheet_id": zone["sheet_id"],
            "metrics": metrics,
        }
        viewport = next(
            entity
            for entity in sanitary.layout(zone["sheet_id"]).query("VIEWPORT")
            if int(entity.dxf.id) > 1 and int(entity.dxf.status) > 0
        )
        viewport_data = _xdata(viewport)
        assert viewport_data["viewport_crop_mode"] == "source_plan_zone"
        assert viewport_data["viewport_crop_source_kind"] == "plan_zone"
        assert viewport_data["viewport_crop_source_id"] == zone["viewport_crop"][
            "source_id"
        ]


@pytest.mark.asyncio
async def test_oversized_wet_room_subdivides_into_fixture_backed_details_at_1_25() -> None:
    spec = _one_phase_spec()
    wet_room = next(room for room in spec["rooms"] if room["type"] == "bathroom")
    wet_room["width"] = 16.0
    wet_room["length"] = 10.0
    input_data = await _input_from_spec(spec)
    assert input_data.dxf_composition is not None

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        engineering_gaps = json.loads(
            bundle.read("proofs/engineering_gaps.json")
        )["gaps"]
        sanitary = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )

    sanitary_manifest = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    details = [
        row
        for row in sanitary_manifest["sheets"]
        if row["model_kind"] == "wet_room_detail"
        and row["viewport_crop"]["source_id"] == wet_room["id"]
    ]
    assert len(details) >= 2, "An oversized wet room must be split, not omitted or reduced"
    assert all(row["requested_scale"] == "1:25" for row in details)
    assert all(row["viewport_scale"] == "1:25" for row in details)
    assert all(row["viewport_crop"]["mode"] == "source_wet_room" for row in details)
    assert all(len(row["viewport_crop"]["bounds_mm"]) == 4 for row in details)
    assert len({tuple(row["viewport_crop"]["bounds_mm"]) for row in details}) == len(
        details
    )
    assert not any(
        str(gap["code"]).startswith("SANITARY_DETAIL_PAPER_LIMIT")
        and str(gap.get("source_path") or "").endswith(f"[id={wet_room['id']}]")
        for gap in engineering_gaps
    )

    fixtures = [
        fixture
        for fixture in input_data.dxf_composition.fixtures
        if fixture.room_id == wet_room["id"]
    ]
    assert fixtures
    detail_bounds = [tuple(row["viewport_crop"]["bounds_mm"]) for row in details]
    assert all(
        any(
            bounds[0] <= float(fixture.x_mm) <= bounds[2]
            and bounds[1] <= float(fixture.y_mm) <= bounds[3]
            for bounds in detail_bounds
        )
        for fixture in fixtures
    ), "Every source fixture must be visible in at least one 1:25 detail zone"

    for detail in details:
        bounds = tuple(detail["viewport_crop"]["bounds_mm"])
        expected_ids = {
            fixture.fixture_id
            for fixture in fixtures
            if bounds[0] <= float(fixture.x_mm) <= bounds[2]
            and bounds[1] <= float(fixture.y_mm) <= bounds[3]
        }
        assert expected_ids
        actual_ids = {
            _xdata(entity).get("fixture_id")
            for entity in sanitary.layout(detail["sheet_id"])
            if entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_FIXTURE_CALLOUT")
            and _xdata(entity).get("fixture_id")
        }
        assert actual_ids == expected_ids, {
            "sheet_id": detail["sheet_id"],
            "expected": sorted(expected_ids),
            "actual": sorted(actual_ids),
        }

def _export_for_parity(
    input_data: GeneratorInput,
    result: Any,
    ordinal: int,
) -> SimpleNamespace:
    basis_hash = str(input_data.mep_design_basis["design_basis_hash"])
    return SimpleNamespace(
        id=uuid.uuid5(input_data.export_id, f"parity-{ordinal}"),
        design_run_id=input_data.design_run_id,
        format=result.file_format,
        content=result.content,
        export_metadata={
            **result.metadata,
            "design_basis_hash": basis_hash,
            "source_model_hash": (
                result.metadata.get("topology_model_hash")
                or result.metadata.get("panel_schedule_model_hash")
                or result.metadata.get("route_model_hash")
                or result.metadata.get("drawing_set_model_hash")
            ),
        },
    )


def _xdata(entity: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    for code, raw_value in entity.get_xdata("SCAFFOLD"):
        if code != 1000 or "=" not in str(raw_value):
            continue
        key, value = str(raw_value).split("=", 1)
        values[key] = value
    return values


def _has_xdata_marker(entity: Any, marker: str) -> bool:
    return any(
        code == 1000 and str(raw_value) == marker
        for code, raw_value in entity.get_xdata("SCAFFOLD")
    )


if __name__ == "__main__":
    asyncio.run(_input_from_spec(_one_phase_spec()))
