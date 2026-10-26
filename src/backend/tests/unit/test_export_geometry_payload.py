"""Regression tests for DB geometry rows entering document generators."""

from __future__ import annotations

import uuid
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.exports import (
    _build_generator_input,
    _geometry_payload_from_loaded_rows,
    _map_dxf_composition,
    _resolve_dxf_conductor_profile,
)


def test_stair_adapter_preserves_multiple_source_shafts_and_freezes_properties() -> None:
    from dataclasses import asdict
    from app.services.generators.base import DXFCompositionInput

    project_id, spec_id, run_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    floor_ids = [uuid.uuid4(), uuid.uuid4()]
    rooms = [{"id": uuid.uuid4(), "floor_id": floor_id, "floor_number": index,
              "source_spec_id": spec_id, "floor_source_spec_id": spec_id}
             for index, floor_id in enumerate(floor_ids, 1)]
    run = SimpleNamespace(id=run_id, project_id=project_id, spec_id=spec_id, input_snapshot={})
    shafts = [SimpleNamespace(
        id=uuid.uuid4(), project_id=project_id, floor_id=floor_ids[0], shaft_label=label,
        bottom_floor_number=1, top_floor_number=2, x_m=Decimal(x), y_m=Decimal("0"),
        width_m=Decimal("2.4"), length_m=Decimal("3.6"),
        properties={"profile_version": "test-only", "gaps": ["STAIR_FLIGHTS_SOURCE_GAP"]},
        source_spec_id=spec_id, design_run_id=run_id, status="preliminary", source="engineer",
    ) for label, x in [("ST-02", "5.125"), ("ST-01", "0")]]
    frozen = deepcopy([row.properties for row in shafts])
    geometry = {"stair_shafts": shafts}
    first = _map_dxf_composition(run, SimpleNamespace(id=project_id), deepcopy(rooms), geometry)
    second = _map_dxf_composition(run, SimpleNamespace(id=project_id), deepcopy(rooms),
                                  {"stair_shafts": list(reversed(shafts))})
    assert first.stair_shaft is not None, "persisted stair source was silently discarded"
    assert first.stair_shafts == second.stair_shafts
    assert [row["shaft_label"] for row in first.stair_shafts] == ["ST-01", "ST-02"]
    assert [row["x_mm"] for row in first.stair_shafts] == [0.0, 5125.0]
    assert first.source_status == "preliminary"
    assert first.stair_shaft == first.stair_shafts[0]
    for mapped, source in zip(first.stair_shafts, reversed(shafts), strict=True):
        assert mapped["id"] == str(source.id)
        assert mapped["floor_id"] == str(floor_ids[0])
        assert (mapped["width_mm"], mapped["length_mm"], mapped["y_mm"]) == (2400.0, 3600.0, 0.0)
        assert (mapped["bottom_floor_number"], mapped["top_floor_number"]) == (1, 2)
        assert mapped["source_ref"]["source_id"] == str(source.id)
        assert mapped["source_ref"]["source_spec_id"] == str(spec_id)
        assert mapped["source_ref"]["design_run_id"] == str(run_id)
        assert mapped["source_status"] == "preliminary"
        assert "flights" not in mapped["properties"]

    serialized = asdict(first)
    parsed = DXFCompositionInput.from_dict(serialized)
    first.stair_shafts[0]["properties"]["gaps"].append("CHANGED_BY_CONSUMER")
    first.stair_shaft["properties"]["gaps"].append("LEGACY_CHANGED")
    assert [row.properties for row in shafts] == frozen
    assert second.stair_shafts[0]["properties"]["gaps"] == ["STAIR_FLIGHTS_SOURCE_GAP"]
    assert parsed.stair_shafts[0]["properties"]["gaps"] == ["STAIR_FLIGHTS_SOURCE_GAP"]
    parsed.stair_shafts[0]["properties"]["gaps"].append("PARSED_CHANGED")
    assert serialized["stair_shafts"][0]["properties"]["gaps"] == ["STAIR_FLIGHTS_SOURCE_GAP"]
    assert parsed.stair_shaft["properties"]["gaps"] == ["STAIR_FLIGHTS_SOURCE_GAP"]
    plural_only = deepcopy(serialized)
    plural_only.pop("stair_shaft")
    assert DXFCompositionInput.from_dict(plural_only).stair_shaft == serialized["stair_shafts"][0]
    singular_only = deepcopy(serialized)
    singular_only.pop("stair_shafts")
    restored = DXFCompositionInput.from_dict(singular_only)
    assert restored.stair_shafts == [serialized["stair_shaft"]]
    restored.stair_shafts[0]["properties"]["gaps"].append("PLURAL_EDIT")
    assert restored.stair_shaft["properties"]["gaps"] == ["STAIR_FLIGHTS_SOURCE_GAP"]


@pytest.mark.parametrize("field,value", [("x_m", None), ("y_m", float("nan")),
    ("width_m", 0), ("length_m", -1), ("width_m", True), ("x_m", 1e308),
    ("bottom_floor_number", 1.5), ("top_floor_number", 1)])
def test_stair_adapter_rejects_invalid_source_without_fabricated_defaults(field, value) -> None:
    project_id, spec_id = uuid.uuid4(), uuid.uuid4()
    run = SimpleNamespace(id=uuid.uuid4(), project_id=project_id, spec_id=spec_id, input_snapshot={})
    shaft = SimpleNamespace(id=uuid.uuid4(), project_id=project_id, floor_id=uuid.uuid4(),
        shaft_label="ST-01", bottom_floor_number=1, top_floor_number=2,
        x_m=0, y_m=0, width_m=2.4, length_m=3.6, properties={},
        source_spec_id=spec_id, design_run_id=run.id, status="preliminary", source="engineer")
    setattr(shaft, field, value)
    with pytest.raises(ValueError, match="[Ss]tair"):
        _map_dxf_composition(run, SimpleNamespace(id=project_id), [], {"stair_shafts": [shaft]})


@pytest.mark.parametrize("roof_type", ["hip_roof", "gable_roof", "mono_pitch"])
def test_dxf_roof_adapter_freezes_solved_detail_without_source_aliases(roof_type: str) -> None:
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
    from app.services.generators.geometry_loader import _parse_roof_planes, validate_frozen_roof_geometry

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
        roof_type=roof_type, slope_deg=30, eave_elevation_mm=6000, overhang_mm=500,
    )
    trim = build_roof_edge_trim(solved, fascia_drop_mm=180, source_status="explicit_design_input")
    properties = {"solved_geometry": solved, "edge_trim": trim, "gaps": list(trim["gaps"])}
    frozen = deepcopy(properties)
    roof_id, project_id, spec_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    plane = SimpleNamespace(
        id=roof_id, plane_label="R1", roof_type_code=roof_type, slope_deg=30,
        slope_direction_deg=solved["inputs"]["slope_direction_deg"],
        ridge_elevation_m=solved["ridge_elevation_mm"] / 1000,
        eave_elevation_m=6, overhang_m=0.5, material="concrete_tile",
        properties=properties, status="preliminary",
    )
    vertices = [SimpleNamespace(
        roof_plane_id=roof_id, vertex_order=index,
        x_m=point[0] / 1000, y_m=point[1] / 1000, z_m=point[2] / 1000,
    ) for index, point in enumerate(solved["boundary_mm"], 1)]
    run = SimpleNamespace(id=uuid.uuid4(), project_id=project_id, spec_id=spec_id, input_snapshot={})
    geometry = {"roof_planes": [plane], "roof_plane_boundary_vertices": vertices}
    first = _map_dxf_composition(run, SimpleNamespace(id=project_id), [], geometry)
    second = _map_dxf_composition(run, SimpleNamespace(id=project_id), [], geometry)
    pdf_roof = _parse_roof_planes(_geometry_payload_from_loaded_rows([], {}, geometry))[0]
    output = first.roof.planes[0]
    assert output["properties"] == frozen
    assert output["vertices"] == [tuple(point[:2]) for point in solved["boundary_mm"]]
    assert output["ridge_elevation_mm"] == solved["ridge_elevation_mm"]
    assert output["source_ref"]["source_id"] == str(roof_id)
    assert output["properties"]["solved_geometry"] == pdf_roof.solved_geometry
    assert output["properties"]["edge_trim"] == pdf_roof.edge_trim
    assert output["ridge_elevation_mm"] == pytest.approx(pdf_roof.ridge_elevation_m * 1000)
    validate_frozen_roof_geometry(output["properties"]["solved_geometry"], output["vertices"])

    # A consumer editing presentation must not mutate its source or sibling export.
    output["properties"]["edge_trim"]["fascia_drop_mm"] = 999
    assert plane.properties == frozen
    assert second.roof.planes[0]["properties"] == frozen
    assert pdf_roof.edge_trim == frozen["edge_trim"]
    plane.properties["solved_geometry"]["faces"][0]["vertices_mm"][0][2] += 1000
    plane.properties["gaps"].append("SOURCE_CHANGED_AFTER_EXPORT")
    assert output["properties"]["solved_geometry"] == frozen["solved_geometry"]
    assert output["properties"]["gaps"] == frozen["gaps"]
    assert second.roof.planes[0]["properties"] == frozen
    assert pdf_roof.solved_geometry == frozen["solved_geometry"]
    validate_frozen_roof_geometry(output["properties"]["solved_geometry"], output["vertices"])


def test_resolve_dxf_conductor_profile_preserves_and_repairs_legacy_rows() -> None:
    persisted = SimpleNamespace(
        poles=3,
        wire_size_mm2=Decimal("50.0"),
        ground_size_mm2=Decimal("25.0"),
    )
    assert _resolve_dxf_conductor_profile(
        persisted,
        {"conductor_count": 5, "ground_wire_mm2": 25.0},
    ) == (5, 25.0)

    legacy = SimpleNamespace(
        poles=1,
        wire_size_mm2=Decimal("2.5"),
        ground_size_mm2=None,
    )
    assert _resolve_dxf_conductor_profile(legacy, {}) == (3, 2.5)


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
            _floor_source_spec_id=spec_id,
            source_spec_id=spec_id,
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
                roof_type_code=None,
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


def test_dxf_composition_preserves_room_wall_and_opening_geometry() -> None:
    project_id = uuid.uuid4()
    run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    wall_id = uuid.uuid4()
    opening_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=run_id,
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"profile": "simple_house"},
    )
    project = SimpleNamespace(id=project_id, name="Geometry House", code="GH")
    rooms = [
        {
            "id": room_id,
            "name": "Living Room",
            "type": "living_room",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 99.0,
            "length_m": 99.0,
            "area_m2": 9801.0,
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
            "source_status": "preliminary",
        }
    ]
    boundary_rows = [
        SimpleNamespace(
            room_id=room_id,
            vertex_order=index,
            x_m=Decimal(str(x_m)),
            y_m=Decimal(str(y_m)),
            status="preliminary",
        )
        for index, (x_m, y_m) in enumerate(
            [(1.2, 0.8), (5.2, 0.8), (5.2, 3.8), (1.2, 3.8)],
            start=1,
        )
    ]
    wall = SimpleNamespace(
        id=wall_id,
        room_id=room_id,
        floor_id=floor_id,
        segment_order=1,
        start_x_m=Decimal("1.2"),
        start_y_m=Decimal("0.8"),
        end_x_m=Decimal("5.2"),
        end_y_m=Decimal("0.8"),
        thickness_m=Decimal("0.15"),
        height_m=Decimal("2.8"),
        wall_type_code="W-EXT-150",
        is_exterior=True,
        is_structural=False,
        adjacent_wall_segment_id=None,
        source_spec_id=spec_id,
        design_run_id=run_id,
        status="preliminary",
        source="brief_materialization",
    )
    opening = SimpleNamespace(
        id=opening_id,
        room_id=room_id,
        floor_id=floor_id,
        opening_type="door",
        opening_subtype="single_swing",
        width_m=Decimal("0.9"),
        height_m=Decimal("2.0"),
        sill_height_m=Decimal("0.0"),
        wall_segment_id=wall_id,
        position_along_wall_m=Decimal("1.0"),
        swing_direction="inward",
        swing_side="left",
        connects_to_room_id=None,
        source_spec_id=spec_id,
        design_run_id=run_id,
        status="preliminary",
        source="brief_materialization",
        properties={"derived": True},
    )

    composition = _map_dxf_composition(
        design_run,
        project,
        rooms,
        {
            "room_boundary_vertices": boundary_rows,
            "wall_segments": [wall],
            "openings": [opening],
            "electrical_device_placements": [],
            "plumbing_fixture_placements": [],
            "pipe_routes": [],
        },
    )

    floor = composition.floors[0]
    room = floor.rooms[0]
    assert room["boundary_vertices"] == [
        (1200.0, 800.0),
        (5200.0, 800.0),
        (5200.0, 3800.0),
        (1200.0, 3800.0),
    ]
    assert room["x"] == pytest.approx(1.2)
    assert room["y"] == pytest.approx(0.8)
    assert room["width_m"] == pytest.approx(4.0)
    assert room["length_m"] == pytest.approx(3.0)
    assert room["area_m2"] == pytest.approx(12.0)

    mapped_wall = floor.wall_segments[0]
    assert mapped_wall["id"] == wall_id
    assert mapped_wall["room_id"] == room_id
    assert mapped_wall["wall_type_code"] == "W-EXT-150"
    assert mapped_wall["source_spec_id"] == spec_id
    assert mapped_wall["design_run_id"] == run_id
    assert mapped_wall["start_x_mm"] == pytest.approx(1200.0)
    assert mapped_wall["end_x_mm"] == pytest.approx(5200.0)

    mapped_opening = floor.openings[0]
    assert mapped_opening["id"] == opening_id
    assert mapped_opening["room_id"] == room_id
    assert mapped_opening["host_wall_segment_id"] == wall_id
    assert mapped_opening["position_along_wall_mm"] == pytest.approx(1000.0)
    assert mapped_opening["width_mm"] == pytest.approx(900.0)
    assert mapped_opening["swing_direction"] == "inward"
    assert mapped_opening["source_spec_id"] == spec_id
    assert mapped_opening["design_run_id"] == run_id


def test_dxf_composition_uses_calculated_plumbing_segments_when_routes_absent() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    segment_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project_id,
        spec_id=spec_id,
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
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
            "source_status": "preliminary",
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
            "start_floor_number": 1,
            "end_floor_number": 2,
            "points": [
                {"x_m": 1.0, "y_m": 1.0},
                {"x_m": 1.0, "y_m": 2.0},
                {"x_m": 1.5, "y_m": 2.0},
            ],
        },
        flow_basis={"direction": "vertical riser"},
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
    assert route.direction_label == "vertical riser"
    assert route.start_floor_number == 1
    assert route.end_floor_number == 2
    assert [point["role"] for point in route.vertices] == ["start", "turn", "end"]
    assert route.vertices[2]["x_mm"] == 1500.0


def test_dxf_composition_preserves_all_persisted_route_vertices() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    route_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"profile": "simple_house"},
    )
    project = SimpleNamespace(id=project_id, name="Route Vertices", code="RV")
    rooms = [
        {
            "id": uuid.uuid4(),
            "name": "Bathroom",
            "type": "bathroom",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 2.4,
            "length_m": 3.0,
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
            "source_status": "preliminary",
        }
    ]
    route = SimpleNamespace(
        id=route_id,
        floor_id=floor_id,
        route_type="drain",
        diameter_mm=Decimal("100"),
        slope_percent=Decimal("1"),
        start_x_m=Decimal("99"),
        start_y_m=Decimal("99"),
        start_z_m=Decimal("0"),
        end_x_m=Decimal("100"),
        end_y_m=Decimal("100"),
        end_z_m=Decimal("0"),
        material="PVC",
        status="engineer_verified",
    )
    vertices = [
        SimpleNamespace(
            pipe_route_id=route_id,
            vertex_order=index,
            role=role,
            x_m=Decimal(str(x_m)),
            y_m=Decimal(str(y_m)),
            z_m=Decimal("0"),
        )
        for index, (role, x_m, y_m) in enumerate(
            [
                ("start", 1.0, 1.0),
                ("turn", 1.0, 2.0),
                ("turn", 2.0, 2.0),
                ("end", 2.0, 3.0),
            ],
            start=1,
        )
    ]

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
            "pipe_routes": [route],
            "route_vertices": vertices,
            "plumbing_segments": [],
        },
    )

    mapped = composition.routes[0]
    assert [point["role"] for point in mapped.vertices] == [
        "start",
        "turn",
        "turn",
        "end",
    ]
    assert [(point["x_mm"], point["y_mm"]) for point in mapped.vertices] == [
        (1000.0, 1000.0),
        (1000.0, 2000.0),
        (2000.0, 2000.0),
        (2000.0, 3000.0),
    ]
    assert mapped.source_status == "engineer_verified"


def test_dxf_composition_maps_persisted_plumbing_fixture_source() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    fixture_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"profile": "simple_house"},
    )
    project = SimpleNamespace(id=project_id, name="Fixture House", code="FX")
    rooms = [
        {
            "id": uuid.uuid4(),
            "name": "Bathroom",
            "type": "bathroom",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 2.5,
            "length_m": 3.0,
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
            "source_status": "preliminary",
        }
    ]
    fixture = SimpleNamespace(
        id=fixture_id,
        floor_id=floor_id,
        room_id=rooms[0]["id"],
        plumbing_fixture_id=uuid.uuid4(),
        fixture_type="toilet",
        x_m=Decimal("1.2"),
        y_m=Decimal("1.4"),
        rotation_deg=Decimal("90"),
        catalog_ref="SAN-WC-01",
        supply_type="cold_water",
        drain_size_mm=100,
        status="engineer_verified",
        source="db",
        properties={"lineage": {"source_model_hash": "fixture-model-sha256"}},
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
            "plumbing_fixture_placements": [fixture],
            "pipe_routes": [],
            "plumbing_segments": [],
        },
    )

    mapped = composition.fixtures[0]
    assert mapped.id == fixture_id
    assert (mapped.x_mm, mapped.y_mm, mapped.rotation_deg) == (1200.0, 1400.0, 90.0)
    assert mapped.floor_number == 1
    assert mapped.catalog_ref == "SAN-WC-01"
    assert mapped.drain_size_mm == 100.0
    assert mapped.source_status == "engineer_verified"
    assert mapped.source_ref == {
        "source_table": "bim.plumbing_fixture_placements",
        "source_id": str(fixture_id),
        "source_field": (
            "fixture_type/x_m/y_m/rotation_deg/catalog_ref/"
            "supply_type/drain_size_mm"
        ),
        "source_model_hash": "fixture-model-sha256",
    }


def test_dxf_composition_maps_brief_setbacks_into_site_source() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    design_run = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=project_id,
        spec_id=spec_id,
        input_snapshot={"profile": "simple_house"},
    )
    project = SimpleNamespace(id=project_id, name="Setback House", code="SB")
    rooms = [
        {
            "id": uuid.uuid4(),
            "name": "Living",
            "type": "living_room",
            "floor_id": floor_id,
            "floor_number": 1,
            "width_m": 4.0,
            "length_m": 5.0,
            "source_spec_id": spec_id,
            "floor_source_spec_id": spec_id,
            "source_status": "preliminary",
        }
    ]
    persisted_site_intent = {
        "setback_rules": {
            "front_m": 3.0,
            "rear_m": 2.0,
            "left_m": 1.5,
            "right_m": 1.5,
        },
        "utility_connections": [
            {
                "id": "utility-water-candidate",
                "type": "water_service_candidate",
                "x_m": 1.8,
                "y_m": 0.0,
                "source_status": "derived_preliminary",
            }
        ],
        "access_points": [
            {
                "id": "frontage-access-candidate",
                "type": "driveway_candidate",
                "x_m": 6.0,
                "y_m": 0.0,
                "source_status": "derived_preliminary",
            }
        ],
        "drainage_routes": [
            {
                "id": "site-drainage-candidate",
                "type": "surface_drainage_candidate",
                "points": [
                    {"x_m": 10.5, "y_m": 16.0},
                    {"x_m": 10.5, "y_m": 3.0},
                    {"x_m": 10.8, "y_m": 0.0},
                ],
                "source_status": "derived_preliminary",
            }
        ],
    }
    site_rows = [
        SimpleNamespace(
            id=uuid.uuid4(),
            vertex_order=index,
            x_m=Decimal(str(x_m)),
            y_m=Decimal(str(y_m)),
            status="user_provided",
            properties={
                "is_road_frontage": index == 0,
                **(persisted_site_intent if index == 0 else {}),
            },
        )
        for index, (x_m, y_m) in enumerate(
            [(0, 0), (12, 0), (12, 18), (0, 18)]
        )
    ]

    composition = _map_dxf_composition(
        design_run,
        project,
        rooms,
        {"site_boundary_vertices": site_rows},
        {
            "site": {
                "setback_front": {"value": 3.0},
                "setback_rear": 2.0,
                "setback_side": 1.5,
            }
        },
    )

    assert composition.site_boundary is not None
    assert composition.site_boundary.setback_rules == {
        "front_m": 3.0,
        "rear_m": 2.0,
        "left_m": 1.5,
        "right_m": 1.5,
    }
    assert composition.site_boundary.road_frontage_edges == [(0, 1)]
    assert len(composition.site_boundary.utility_connections) == 1
    assert composition.site_boundary.utility_connections[0]["x_mm"] == 1800.0
    assert len(composition.site_boundary.access_points) == 1
    assert composition.site_boundary.access_points[0]["x_mm"] == 6000.0
    assert len(composition.site_boundary.drainage_routes) == 1
    assert composition.site_boundary.drainage_routes[0]["points"][-1] == (
        10800.0,
        0.0,
    )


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
            _floor_source_spec_id=spec_id,
            source_spec_id=spec_id,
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
