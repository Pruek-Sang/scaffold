"""Regression tests for DB geometry rows entering document generators."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

from app.services.exports import _build_generator_input


def test_build_generator_input_maps_db_geometry_for_a6_a7_x3() -> None:
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    roof_id = uuid.uuid4()
    floor_id = uuid.uuid4()

    design_run = SimpleNamespace(
        id=run_id,
        project_id=project_id,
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
    assert geo.source_status == "preliminary"
    assert len(geo.walls) == 1
    assert geo.section_lines[0].section_id == "A-A"
    assert geo.roof_planes[0].plane_label == "R1"
    assert geo.roof_planes[0].boundary_vertices == [(0.0, 0.0, 6.0)]
    assert geo.site_boundary[0].is_road_frontage is True
    assert geo.setback_rules.front_m == 3.0
