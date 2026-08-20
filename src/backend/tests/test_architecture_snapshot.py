from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services.architecture_snapshot import (
    ARCHITECTURE_SNAPSHOT_KEY,
    build_architecture_geometry_snapshot,
    load_architecture_geometry_snapshot,
)


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Pure snapshot tests do not require database role fixtures."""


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
