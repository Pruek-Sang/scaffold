"""Regression tests for DB geometry rows entering document generators."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

from app.services.exports import _build_generator_input, _map_dxf_composition


def test_build_generator_input_maps_db_geometry_for_a6_a7_x3() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    roof_id = uuid.uuid4()
    floor_id = uuid.uuid4()

    design_run = SimpleNamespace(
        id=run_id,
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={
            "version": 1,
            "site": {
                "setback_front": {"value": 3.0},
                "setback_side": {"value": 2.0},
                "setback_rear": {"value": 2.0},
            },
        },
    )
    project = SimpleNamespace(id=project_id, name="Geometry Source Test", code="GST")
    rooms = [
        SimpleNamespace(
            id=uuid.uuid4(),
            name="Living Room",
            room_type="living_room",
            width_m=Decimal("4.0"),
            length_m=Decimal("5.0"),
            area_sqm=Decimal("20.0"),
            floor_id=floor_id,
            _floor_number=1,
            _floor_name="Ground Floor",
            _floor_status="preliminary",
            status="preliminary",
        )
    ]
    geom_data = {
        "wall_segments": [
            SimpleNamespace(
                id=uuid.uuid4(),
                start_x_m=Decimal("0.0"),
                start_y_m=Decimal("0.0"),
                end_x_m=Decimal("4.0"),
                end_y_m=Decimal("0.0"),
                thickness_m=Decimal("0.15"),
                height_m=Decimal("2.8"),
                is_exterior=True,
                floor_id=floor_id,
                status="preliminary",
            )
        ],
        "section_lines": [
            SimpleNamespace(
                section_id="A-A",
                start_x_m=Decimal("0.0"),
                start_y_m=Decimal("2.5"),
                end_x_m=Decimal("4.0"),
                end_y_m=Decimal("2.5"),
                view_direction="looking_north",
                status="preliminary",
            )
        ],
        "roof_planes": [
            SimpleNamespace(
                id=roof_id,
                plane_label="R1",
                slope_deg=Decimal("25.0"),
                slope_direction_deg=Decimal("90.0"),
                ridge_elevation_m=Decimal("6.8"),
                eave_elevation_m=Decimal("6.0"),
                overhang_m=Decimal("0.6"),
                material="metal_sheet",
                properties={"drainage_type": "gutter_downspout"},
                status="preliminary",
            )
        ],
        "roof_plane_boundary_vertices": [
            SimpleNamespace(
                roof_plane_id=roof_id,
                vertex_order=1,
                x_m=Decimal("0.0"),
                y_m=Decimal("0.0"),
                z_m=Decimal("6.0"),
                status="preliminary",
            )
        ],
        "site_boundary_vertices": [
            SimpleNamespace(
                vertex_order=1,
                x_m=Decimal("0.0"),
                y_m=Decimal("0.0"),
                properties={"is_road_frontage": True},
                status="preliminary",
            )
        ],
        "room_boundary_vertices": [],
        "openings": [],
        "footings": [],
        "grade_beams": [],
    }

    gen_input = _build_generator_input(
        design_run,
        project,
        rooms,
        calc_results=[],
        boq_items=[],
        geom_data=geom_data,
    )

    dxf_comp = gen_input.dxf_composition
    assert dxf_comp is not None
    assert dxf_comp.building_id == project_id
    assert dxf_comp.building_id != run_id
    assert dxf_comp.source_status == "preliminary"

    geo = gen_input.geometry_data
    assert geo is not None
    assert geo.source_status == "derived_preliminary"
    assert geo.is_db_backed is True
    assert geo.db_row_statuses["floors"] == "derived_preliminary"
    assert geo.db_row_statuses["wall_segments"] == "derived_preliminary"
    assert geo.db_row_statuses["section_lines"] == "derived_preliminary"
    assert geo.db_row_statuses["roof_planes"] == "derived_preliminary"
    assert (
        geo.db_row_statuses["roof_plane_boundary_vertices"]
        == "derived_preliminary"
    )
    assert len(geo.walls) == 1
    assert geo.section_lines[0].section_id == "A-A"
    assert geo.roof_planes[0].plane_label == "R1"
    assert geo.roof_planes[0].boundary_vertices == [(0.0, 0.0, 6.0)]
    assert geo.site_boundary[0].is_road_frontage is True
    assert geo.setback_rules.front_m == 3.0
    assert gen_input.spec_id == spec_id
    assert gen_input.house_ledger["spec_id"] == str(spec_id)
    assert gen_input.house_manifest["spec_id"] == str(spec_id)


def test_dxf_composition_uses_calculated_plumbing_segments_when_routes_absent() -> None:
    project_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    segment_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project_id,
        input_snapshot={"profile": "simple_house"},
    )
    project = SimpleNamespace(id=project_id, name="Route Source", code="RS")
    rooms = [
        {
            "id": uuid.uuid4(),
            "name": "Bathroom",
            "type": "bathroom",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 2.4,
            "length_m": 3.0,
        }
    ]
    segment = SimpleNamespace(
        id=segment_id,
        floor_id=floor_id,
        segment_type="vent",
        diameter_mm=Decimal("50"),
        slope_percent=None,
        pipe_material="PVC",
        source_status="derived_preliminary",
        properties={
            "label": "Vent to roof",
            "points": [
                {"x_m": 1.0, "y_m": 1.0},
                {"x_m": 1.0, "y_m": 2.0},
                {"x_m": 1.5, "y_m": 2.0},
            ],
        },
    )

    composition = _map_dxf_composition(
        design_run,
        project,
        rooms,
        {
            "room_boundary_vertices": [],
            "wall_segments": [],
            "openings": [],
            "electrical_device_placements": [],
            "plumbing_fixture_placements": [],
            "pipe_routes": [],
            "plumbing_segments": [segment],
        },
    )

    assert composition.source_status == "preliminary"
    assert len(composition.routes) == 1
    route = composition.routes[0]
    assert route.route_id == segment_id
    assert route.route_type == "vent"
    assert route.diameter_mm == 50.0
    assert route.floor_number == 1
    assert route.material == "PVC"
    assert route.source_status == "derived_preliminary"
    assert route.label == "Vent to roof"
    assert [point["role"] for point in route.vertices] == ["start", "turn", "end"]
    assert route.vertices[2]["x_mm"] == 1500.0


def test_build_generator_input_maps_c4_structural_source_data() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    grid_x_id = uuid.uuid4()
    grid_y_id = uuid.uuid4()
    column_id = uuid.uuid4()

    design_run = SimpleNamespace(
        id=run_id,
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"version": 1},
    )
    project = SimpleNamespace(id=project_id, name="C4 Source Test", code="C4S")
    rooms = [
        SimpleNamespace(
            id=uuid.uuid4(),
            name="Living Room",
            room_type="living_room",
            width_m=Decimal("4.0"),
            length_m=Decimal("5.0"),
            area_sqm=Decimal("20.0"),
            floor_id=floor_id,
            _floor_number=1,
            _floor_name="Ground Floor",
            _floor_status="preliminary",
            status="preliminary",
        )
    ]
    geom_data = {
        "room_boundary_vertices": [],
        "wall_segments": [],
        "openings": [],
        "electrical_device_placements": [],
        "plumbing_fixture_placements": [],
        "pipe_routes": [],
        "site_boundary_vertices": [],
        "roof_planes": [],
        "roof_plane_boundary_vertices": [],
        "grade_beams": [],
        "section_lines": [],
        "stair_shafts": [],
        "riser_zones": [],
        "route_vertices": [],
        "structural_grids": [
            SimpleNamespace(
                id=grid_x_id,
                axis_label="A",
                axis_direction="X",
                position_m=Decimal("0.0"),
                status="preliminary",
            ),
            SimpleNamespace(
                id=grid_y_id,
                axis_label="1",
                axis_direction="Y",
                position_m=Decimal("0.0"),
                status="preliminary",
            ),
        ],
        "columns": [
            SimpleNamespace(
                id=column_id,
                column_label="C-A1",
                x_m=Decimal("0.0"),
                y_m=Decimal("0.0"),
                section_width_m=Decimal("0.20"),
                section_depth_m=Decimal("0.20"),
                status="preliminary",
            )
        ],
        "footings": [
            SimpleNamespace(
                id=uuid.uuid4(),
                column_id=column_id,
                wall_segment_id=None,
                footing_type="isolated",
                footing_type_code="F1",
                x_m=Decimal("-0.6"),
                y_m=Decimal("-0.6"),
                width_m=Decimal("1.20"),
                length_m=Decimal("1.20"),
                depth_m=Decimal("0.30"),
                bearing_capacity_kpa=Decimal("150.00"),
                properties={"soil_type": "assumed_stiff_clay"},
                status="preliminary",
            )
        ],
    }

    gen_input = _build_generator_input(
        design_run,
        project,
        rooms,
        calc_results=[],
        boq_items=[],
        geom_data=geom_data,
    )

    assert gen_input.dxf_composition is not None
    assert gen_input.dxf_composition.source_status == "preliminary"

    geo = gen_input.geometry_data
    assert geo is not None
    assert geo.source_status == "derived_preliminary"
    assert geo.is_db_backed is True
    assert geo.db_row_statuses["floors"] == "derived_preliminary"
    assert geo.db_row_statuses["structural_grids"] == "derived_preliminary"
    assert geo.db_row_statuses["columns"] == "derived_preliminary"
    assert geo.db_row_statuses["footings"] == "derived_preliminary"
    assert len(geo.structural_grids) == 2
    assert len(geo.columns) == 1
    assert len(geo.footings) == 1
    assert geo.structural_grids[0].axis_label == "A"
    assert geo.columns[0].column_label == "C-A1"
    assert geo.footings[0].footing_type_code == "F1"
    assert geo.footings[0].bearing_capacity_kpa == 150.0
    assert gen_input.spec_id == spec_id
    assert gen_input.house_ledger["spec_id"] == str(spec_id)
    assert gen_input.house_manifest["spec_id"] == str(spec_id)
