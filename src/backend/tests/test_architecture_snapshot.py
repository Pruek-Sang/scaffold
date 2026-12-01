from __future__ import annotations

import uuid
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.architecture_snapshot import (
    ARCHITECTURE_SNAPSHOT_KEY,
    build_architecture_geometry_snapshot,
    load_architecture_geometry_snapshot,
)
from app.services.calculators.roof_geometry import solve_rectangular_roof


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Pure snapshot tests do not require database role fixtures."""


@pytest.mark.parametrize("actual_surfaces", [False, True])
def test_stair_source_survives_snapshot_restore_and_export_without_aliasing(actual_surfaces: bool) -> None:
    from app.services.exports import _map_dxf_composition

    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    source_id = uuid.uuid4()
    properties = {"profile_version": "snapshot-test", "flights": [{"source_id": "flight-source"}]}
    if actual_surfaces:
        from app.services.calculators.stair_geometry import solve_u_stair
        properties["stair_geometry"] = solve_u_stair(
            bottom_level_mm=0, top_level_mm=3000, origin_y_mm=1125,
            available_width_mm=2400, available_length_mm=4200,
        )
    frozen = deepcopy(properties)
    stair = SimpleNamespace(id=source_id, project_id=project_id, floor_id=rooms[0].floor_id,
        shaft_label="ST-01", bottom_floor_number=1, top_floor_number=2,
        x_m=Decimal("0"), y_m=Decimal("1.125"), width_m=Decimal("2.4"),
        length_m=Decimal("4.2") if actual_surfaces else Decimal("3.6"),
        properties=properties, source_spec_id=spec_id, design_run_id=None,
        status="preliminary", source="engineer", confidence=None)
    payload = build_architecture_geometry_snapshot(project_id=project_id, spec_id=spec_id, design_run_id=run_id,
        rooms=rooms, boundaries=boundaries, walls=walls, openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"}, ancillary_geometry={"stair_shafts": [stair]})
    properties["flights"][0]["source_id"] = "changed-after-freeze"
    restored = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload}, project_id=project_id,
        spec_id=spec_id, design_run_id=run_id)
    source = restored.ancillary_geometry["stair_shafts"][0]
    composition = _map_dxf_composition(
        SimpleNamespace(id=run_id, project_id=project_id, spec_id=spec_id, input_snapshot={}),
        SimpleNamespace(id=project_id), [], restored.ancillary_geometry)
    mapped = composition.stair_shafts[0]
    assert mapped["id"] == str(source_id)
    assert (mapped["x_mm"], mapped["y_mm"], mapped["width_mm"], mapped["length_mm"]) == (
        0, 1125, 2400, 4200 if actual_surfaces else 3600)
    assert mapped["properties"] == frozen
    source.properties["flights"][0]["source_id"] = "changed-restored"
    assert mapped["properties"] == frozen
    mapped["properties"]["flights"][0]["source_id"] = "changed-renderer"
    assert payload["ancillary_geometry"]["stair_shafts"][0]["properties"] == frozen
    if actual_surfaces:
        mapped["properties"]["stair_geometry"]["flights"][0]["treads"].clear()
        assert payload["ancillary_geometry"]["stair_shafts"][0]["properties"] == frozen


def test_solved_roof_is_frozen_without_recalculation_or_loss_in_pdf_adapter() -> None:
    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from app.services.generators.geometry_loader import _parse_roof_planes
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    solved = solve_rectangular_roof(footprint_mm=[(0, 0), (10000, 0), (10000, 6000), (0, 6000)],
                                  roof_type="mono_pitch", slope_deg=20.0,
                                  eave_elevation_mm=6000.0, overhang_mm=0.0, slope_direction_deg=0.0)
    original = deepcopy(solved)
    trim = build_roof_edge_trim(solved, fascia_drop_mm=180, source_status="explicit_design_input")
    original_trim = deepcopy(trim)
    roof = SimpleNamespace(id=uuid.uuid4(), project_id=project_id, plane_label="R1", source_spec_id=spec_id,
                           design_run_id=None, properties={"solved_geometry": solved, "edge_trim": trim, "gaps": solved["gaps"]},
                           slope_deg=20, slope_direction_deg=0, eave_elevation_m=6,
                           ridge_elevation_m=solved["ridge_elevation_mm"]/1000, overhang_m=0,
                           material="metal_sheet", roof_type_code="mono_pitch", status="preliminary", source="ai")
    payload = build_architecture_geometry_snapshot(project_id=project_id, spec_id=spec_id, design_run_id=run_id,
        rooms=rooms, boundaries=boundaries, walls=walls, openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"}, ancillary_geometry={"roof_planes": [roof]})
    solved["faces"][0]["vertices_mm"][0][2] += 1000
    trim["faces"][0]["vertices_mm"][0][2] += 1000
    snapshot = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload}, project_id=project_id,
        spec_id=spec_id, design_run_id=run_id)
    restored = snapshot.ancillary_geometry["roof_planes"][0]
    assert restored.properties["solved_geometry"] == original
    pdf_roof = _parse_roof_planes({"roof_planes": payload["ancillary_geometry"]["roof_planes"]})[0]
    assert pdf_roof.solved_geometry == original
    assert pdf_roof.roof_type_code == "mono_pitch"
    assert pdf_roof.edge_trim == original_trim
    assert restored.properties["edge_trim"] == original_trim
    pdf_roof.edge_trim["faces"][0]["vertices_mm"][0][2] += 500
    restored.properties["edge_trim"]["fascia_drop_mm"] = 700
    assert payload["ancillary_geometry"]["roof_planes"][0]["properties"]["edge_trim"] == original_trim
    assert pdf_roof.gaps == tuple(original["gaps"])
    restored.properties["solved_geometry"]["faces"][0]["vertices_mm"][0][2] += 500
    assert payload["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"] == original


def _source_rows() -> tuple[
    uuid.UUID,
    uuid.UUID,
    uuid.UUID,
    list[SimpleNamespace],
    list[SimpleNamespace],
    list[SimpleNamespace],
    list[SimpleNamespace],
]:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    floor_id = uuid.uuid4()
    room_id = uuid.uuid4()
    floor = SimpleNamespace(
        id=floor_id,
        project_id=project_id,
        floor_number=1,
        name="Ground Floor",
        area_sqm=Decimal("12"),
        level_z_m=Decimal("0"),
        z_top_m=Decimal("0"),
        slab_thickness_m=Decimal("0.15"),
        status="preliminary",
        source_spec_id=spec_id,
    )
    room = SimpleNamespace(
        id=room_id,
        project_id=project_id,
        floor_id=floor_id,
        room_code="BED-01",
        name="Bedroom 1",
        room_type="bedroom",
        area_sqm=Decimal("12"),
        width_m=Decimal("4"),
        length_m=Decimal("3"),
        sort_order=1,
        status="preliminary",
        source="ai",
        confidence=Decimal("0.8"),
        source_spec_id=spec_id,
        floor=floor,
    )
    points = [(0, 0), (4, 0), (4, 3), (0, 3)]
    boundaries = [
        SimpleNamespace(
            id=uuid.uuid4(),
            room_id=room_id,
            project_id=project_id,
            floor_id=floor_id,
            vertex_order=index,
            x_m=Decimal(str(x)),
            y_m=Decimal(str(y)),
            is_arc_midpoint=False,
            source_spec_id=spec_id,
            design_run_id=None,
            status="preliminary",
            source="ai",
            confidence=Decimal("0.8"),
        )
        for index, (x, y) in enumerate(points, start=1)
    ]
    walls = [
        SimpleNamespace(
            id=uuid.uuid4(),
            room_id=room_id,
            project_id=project_id,
            floor_id=floor_id,
            segment_order=index,
            start_x_m=Decimal(str(start[0])),
            start_y_m=Decimal(str(start[1])),
            end_x_m=Decimal(str(end[0])),
            end_y_m=Decimal(str(end[1])),
            thickness_m=Decimal("0.15"),
            height_m=Decimal("2.8"),
            wall_type_code=None,
            is_exterior=True,
            is_structural=False,
            adjacent_wall_segment_id=None,
            finish_interior=None,
            finish_exterior=None,
            source_spec_id=spec_id,
            design_run_id=None,
            status="preliminary",
            source="ai",
            confidence=Decimal("0.8"),
        )
        for index, (start, end) in enumerate(
            zip(points, points[1:] + points[:1], strict=True),
            start=1,
        )
    ]
    openings = [
        SimpleNamespace(
            id=uuid.uuid4(),
            wall_segment_id=walls[0].id,
            room_id=room_id,
            project_id=project_id,
            floor_id=floor_id,
            opening_type="door",
            opening_subtype="entry_single_swing",
            width_m=Decimal("0.9"),
            height_m=Decimal("2.1"),
            sill_height_m=Decimal("0"),
            position_along_wall_m=Decimal("1"),
            swing_direction="in",
            swing_side="left",
            connects_to_room_id=None,
            properties={"source_status": "derived_preliminary"},
            source_spec_id=spec_id,
            design_run_id=None,
            status="preliminary",
            source="ai",
            confidence=Decimal("0.8"),
        )
    ]
    return (
        project_id,
        spec_id,
        run_id,
        [room],
        boundaries,
        walls,
        openings,
    )


def test_snapshot_round_trip_binds_geometry_to_design_run() -> None:
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    payload = build_architecture_geometry_snapshot(
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
        rooms=rooms,
        boundaries=boundaries,
        walls=walls,
        openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"},
    )

    snapshot = load_architecture_geometry_snapshot(
        {ARCHITECTURE_SNAPSHOT_KEY: payload},
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
    )

    assert snapshot is not None
    assert snapshot.lineage_by_room == {rooms[0].id: "run_snapshot"}
    assert all(row.design_run_id == run_id for row in snapshot.boundaries)
    assert all(row.design_run_id == run_id for row in snapshot.walls)
    assert all(row.design_run_id == run_id for row in snapshot.openings)


@pytest.mark.parametrize("stage", ["freeze", "restore"])
@pytest.mark.parametrize("collection", ["boundaries", "walls", "openings"])
@pytest.mark.parametrize("field", ["project_id", "source_spec_id", "floor_id", "room_id"])
def test_snapshot_rejects_geometry_row_outside_its_room_lineage(
    stage: str, collection: str, field: str,
) -> None:
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    geometry = {"boundaries": boundaries, "walls": walls, "openings": openings}
    row = geometry[collection][0]
    row_id = row.id
    parameters = dict(project_id=project_id, spec_id=spec_id, design_run_id=run_id,
                      rooms=rooms, boundaries=boundaries, walls=walls, openings=openings,
                      lineage_by_room={rooms[0].id: "baseline_room_unit"})
    diagnostic = rf"{collection} row {row_id}.*{field}"
    if stage == "freeze":
        setattr(row, field, uuid.uuid4())
        with pytest.raises(ValueError, match=diagnostic):
            build_architecture_geometry_snapshot(**parameters)
    else:
        payload = build_architecture_geometry_snapshot(**parameters)
        payload[collection][0][field] = str(uuid.uuid4())
        before = deepcopy(payload)
        with pytest.raises(ValueError, match=diagnostic):
            load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload},
                project_id=project_id, spec_id=spec_id, design_run_id=run_id)
        assert payload == before


def test_snapshot_wall_lineage_survives_two_floor_export_adapter() -> None:
    from app.services.exports import _map_dxf_composition

    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    _, _, _, upper_rooms, upper_boundaries, upper_walls, upper_openings = _source_rows()
    upper = upper_rooms[0]
    upper.floor.project_id = project_id
    upper.floor.source_spec_id = spec_id
    upper.floor.floor_number = 2
    upper.floor.level_z_m = Decimal("3")
    upper.floor.z_top_m = Decimal("3")
    upper.sort_order = 2
    for row in [upper, *upper_boundaries, *upper_walls, *upper_openings]:
        row.project_id = project_id
        row.source_spec_id = spec_id
    rooms += upper_rooms
    boundaries += upper_boundaries
    walls += upper_walls
    openings += upper_openings
    frozen = build_architecture_geometry_snapshot(project_id=project_id, spec_id=spec_id,
        design_run_id=run_id, rooms=rooms, boundaries=boundaries, walls=walls, openings=openings,
        lineage_by_room={room.id: "baseline_room_unit" for room in rooms})
    before = deepcopy(frozen)
    restored = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: frozen},
        project_id=project_id, spec_id=spec_id, design_run_id=run_id)
    export_rooms = [{"id": room.id, "floor_id": room.floor_id,
                     "floor_number": room.floor.floor_number,
                     "source_spec_id": room.source_spec_id,
                     "floor_source_spec_id": room.floor.source_spec_id,
                     "_floor_level_z_m": room.floor.level_z_m}
                    for room in restored.rooms]
    composition = _map_dxf_composition(
        SimpleNamespace(id=run_id, project_id=project_id, spec_id=spec_id, input_snapshot={}),
        SimpleNamespace(id=project_id), export_rooms,
        {"room_boundary_vertices": restored.boundaries,
         "wall_segments": restored.walls, "openings": restored.openings})
    assert len(composition.floors) == 2
    for floor in composition.floors:
        expected = [row for row in walls if row.floor_id == floor.floor_id]
        assert {row["id"] for row in floor.wall_segments} == {row.id for row in expected}
        assert len(floor.wall_segments) == 4
        for mapped, source in zip(floor.wall_segments, expected, strict=True):
            assert mapped["room_id"] == source.room_id
            assert mapped["source_spec_id"] == spec_id
            assert mapped["design_run_id"] == run_id
            for field in ("start_x", "start_y", "end_x", "end_y", "thickness", "height"):
                assert mapped[field + "_mm"] == float(getattr(source, field + "_m")) * 1000
        assert floor.level_z_mm == (floor.floor_number - 1) * 3000
    assert frozen == before


def test_opening_assembly_is_frozen_and_old_runs_do_not_gain_a_guessed_profile() -> None:
    from app.services.calculators.opening_layout import OpeningAssemblyProfile, OpeningSectionAssemblyProfile

    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    profile = OpeningAssemblyProfile("engineer-draft-door", "door", 60.0, 35.0, 50.0, 1, False).as_dict()
    openings[0].properties["assembly_profile"] = profile
    depth = OpeningSectionAssemblyProfile("owned-door-depth", "door", 100, 60, 35, 10,
        "explicit_design_input", "local-owned-selection").as_dict()
    openings[0].properties["section_assembly_profile"] = depth
    openings[0].catalog_ref = "OWNED-DOOR-V1"
    openings[0].properties["assembly_catalog_ref"] = {"code": "OWNED-DOOR-V1", "version": "1",
        "data_sha256": "c" * 64, "source_ref": "scaffold://tests/owned-door/v1"}
    payload = build_architecture_geometry_snapshot(project_id=project_id, spec_id=spec_id,
        design_run_id=run_id, rooms=rooms, boundaries=boundaries, walls=walls,
        openings=openings, lineage_by_room={rooms[0].id: "baseline_room_unit"})
    profile["frame_face_mm"] = 500.0
    depth["frame_depth_mm"] = 500.0
    restored = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload},
        project_id=project_id, spec_id=spec_id, design_run_id=run_id)
    assert restored.openings[0].properties["assembly_profile"]["frame_face_mm"] == 60.0
    assert restored.openings[0].width_m == Decimal("0.9")
    assert restored.openings[0].properties["section_assembly_profile"]["frame_depth_mm"] == 100
    assert restored.openings[0].catalog_ref == "OWNED-DOOR-V1"
    assert restored.openings[0].properties["assembly_catalog_ref"]["data_sha256"] == "c" * 64
    restored.openings[0].properties["assembly_profile"]["frame_face_mm"] = 700.0
    assert payload["openings"][0]["properties"]["assembly_profile"]["frame_face_mm"] == 60.0
    restored.openings[0].properties["section_assembly_profile"]["frame_depth_mm"] = 700
    assert payload["openings"][0]["properties"]["section_assembly_profile"]["frame_depth_mm"] == 100
    del payload["openings"][0]["properties"]["assembly_profile"]
    del payload["openings"][0]["properties"]["section_assembly_profile"]
    del payload["openings"][0]["catalog_ref"]
    legacy = load_architecture_geometry_snapshot({ARCHITECTURE_SNAPSHOT_KEY: payload},
        project_id=project_id, spec_id=spec_id, design_run_id=run_id)
    assert "assembly_profile" not in legacy.openings[0].properties
    assert "section_assembly_profile" not in legacy.openings[0].properties
    assert legacy.openings[0].catalog_ref is None


def test_snapshot_rejects_wrong_design_run_lineage() -> None:
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    payload = build_architecture_geometry_snapshot(
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
        rooms=rooms,
        boundaries=boundaries,
        walls=walls,
        openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"},
    )

    with pytest.raises(ValueError, match="design_run_id"):
        load_architecture_geometry_snapshot(
            {ARCHITECTURE_SNAPSHOT_KEY: payload},
            project_id=project_id,
            spec_id=spec_id,
            design_run_id=uuid.uuid4(),
        )


def test_snapshot_preserves_textual_ancillary_identifiers() -> None:
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    section_row_id = uuid.uuid4()
    payload = build_architecture_geometry_snapshot(
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
        rooms=rooms,
        boundaries=boundaries,
        walls=walls,
        openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"},
        ancillary_geometry={
            "section_lines": [
                SimpleNamespace(
                    id=section_row_id,
                    project_id=project_id,
                    section_id="A-A",
                    start_x_m=Decimal("0"),
                    start_y_m=Decimal("1.5"),
                    end_x_m=Decimal("4"),
                    end_y_m=Decimal("1.5"),
                    view_direction="looking_north",
                    properties={"source_status": "preliminary"},
                    source_spec_id=spec_id,
                    design_run_id=None,
                    status="preliminary",
                    source="ai",
                    confidence=Decimal("0.8"),
                )
            ]
        },
    )

    snapshot = load_architecture_geometry_snapshot(
        {ARCHITECTURE_SNAPSHOT_KEY: payload},
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
    )

    assert snapshot is not None
    section = snapshot.ancillary_geometry["section_lines"][0]
    assert section.id == section_row_id
    assert isinstance(section.id, uuid.UUID)
    assert section.project_id == project_id
    assert isinstance(section.project_id, uuid.UUID)
    assert section.section_id == "A-A"
    assert isinstance(section.section_id, str)


def test_snapshot_orders_site_vertices_before_freezing_run_geometry() -> None:
    project_id, spec_id, run_id, rooms, boundaries, walls, openings = _source_rows()
    coordinates = {
        1: (0, 0),
        2: (12, 0),
        3: (12, 16),
        4: (0, 16),
    }
    site_rows = [
        SimpleNamespace(
            id=uuid.uuid4(),
            project_id=project_id,
            vertex_order=order,
            x_m=Decimal(str(coordinates[order][0])),
            y_m=Decimal(str(coordinates[order][1])),
            is_curved=False,
            bearing_deg=None,
            distance_to_next_m=None,
            properties={},
            source_spec_id=spec_id,
            design_run_id=None,
            status="preliminary",
            source="ai",
            confidence=Decimal("0.8"),
        )
        for order in (3, 1, 4, 2)
    ]

    payload = build_architecture_geometry_snapshot(
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=run_id,
        rooms=rooms,
        boundaries=boundaries,
        walls=walls,
        openings=openings,
        lineage_by_room={rooms[0].id: "baseline_room_unit"},
        ancillary_geometry={"site_boundary_vertices": site_rows},
    )

    assert [
        row["vertex_order"]
        for row in payload["ancillary_geometry"]["site_boundary_vertices"]
    ] == [1, 2, 3, 4]
