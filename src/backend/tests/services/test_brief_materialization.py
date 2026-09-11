"""
Integration tests for ``materialize_brief_to_rooms`` — needs async DB session.
=============================================================================
Tests:
  1. Creates floors (2 floors for a 2-floor spec).
  2. Creates rooms.
  3. Idempotent (no duplicate rows on re-run).
  4. Does not overwrite confirmed rooms.
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import BriefMappingRun, Floor, Project, ProjectSpec, Room
from app.models.geometry_runtime import (
    Footing,
    Opening,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    RoomBoundaryVertex,
    SectionLineORM,
    SiteBoundaryVertex,
    StructuralColumn,
    StructuralGrid,
    WallSegment,
)
from app.models.admin import User
from app.services.brief_materialization import materialize_brief_to_rooms
from app.services.geometry_selection import load_atomic_room_geometry

# Mark all tests as asyncio
pytestmark = pytest.mark.asyncio


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def test_project(test_session: AsyncSession) -> Project:
    """Create a minimal project for testing. Includes a real User for FK."""
    user = User(
        id=uuid.uuid4(),
        email=f"mat-test-{uuid.uuid4().hex[:8]}@scaffold.test",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        display_name="Materialization Test User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.flush()

    project = Project(
        id=uuid.uuid4(),
        owner_id=user.id,
        code=f"test-{uuid.uuid4().hex[:8]}",
        name="Test Materialization Project",
        status="draft",
    )
    test_session.add(project)
    await test_session.flush()
    return project


@pytest_asyncio.fixture
async def test_spec_2floor(
    test_session: AsyncSession, test_project: Project
) -> ProjectSpec:
    """Create a 2-floor ProjectSpec."""
    spec = ProjectSpec(
        id=uuid.uuid4(),
        project_id=test_project.id,
        version=1,
        status="draft",
        lod_level=100,
        spec_json={
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
            "site": {
                "car_count": {"value": 1, "source": "user", "confidence": 1.0},
                "area_sqw": {"value": 80, "source": "user", "confidence": 1.0},
                "front_orientation": {
                    "value": "south",
                    "source": "user",
                    "confidence": 1.0,
                },
            },
            "roof": {
                "type": {"value": "hip_roof", "source": "user", "confidence": 1.0},
                "slope": {"value": 28, "source": "user", "confidence": 1.0},
                "material": {"value": "concrete_tile", "source": "user", "confidence": 1.0},
                "overhang_m": {"value": 0.45, "source": "user", "confidence": 1.0},
            },
        },
        source_type="brief_mode",
        created_by=test_project.owner_id,
        is_latest=True,
    )
    test_session.add(spec)
    await test_session.flush()
    return spec


@pytest_asyncio.fixture
async def test_spec_1floor(
    test_session: AsyncSession, test_project: Project
) -> ProjectSpec:
    """Create a 1-floor ProjectSpec."""
    spec = ProjectSpec(
        id=uuid.uuid4(),
        project_id=test_project.id,
        version=2,
        status="draft",
        lod_level=100,
        spec_json={
            "program": {
                "floor_count": {"value": 1, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 1, "source": "user", "confidence": 1.0},
            },
            "site": {
                "car_count": {"value": 0, "source": "user", "confidence": 1.0},
                "area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                "front_orientation": {
                    "value": "north",
                    "source": "user",
                    "confidence": 1.0,
                },
            },
        },
        source_type="brief_mode",
        created_by=test_project.owner_id,
        is_latest=True,
    )
    test_session.add(spec)
    await test_session.flush()
    return spec


# ── Tests ────────────────────────────────────────────────────────────────────


class TestBriefMaterialization:
    """Suite: materialize_brief_to_rooms() behaviour."""

    async def test_creates_floors(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create 2 Floor rows for a 2-floor spec."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 2
        assert summary.rooms_created > 0

        # Verify floors in DB
        stmt = (
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        result = await test_session.execute(stmt)
        floors = result.scalars().all()

        assert len(floors) == 2
        assert floors[0].floor_number == 1
        assert floors[0].name == "Ground Floor"
        assert floors[0].status == "preliminary"
        assert floors[0].source_spec_id == test_spec_2floor.id

        assert floors[1].floor_number == 2
        assert floors[1].name == "Floor 2"
        assert floors[1].status == "preliminary"

    async def test_creates_rooms(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create Room rows for each floor."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        assert summary.rooms_created > 0

        # Verify rooms in DB
        stmt = (
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        result = await test_session.execute(stmt)
        rooms = result.scalars().all()

        assert len(rooms) > 0

        # Check room properties on first room
        first = rooms[0]
        assert first.status == "preliminary"
        assert first.source == "ai"
        assert first.source_spec_id == test_spec_2floor.id
        assert first.source_mapping_run_id is None

        # Check that room types are populated correctly
        room_types = {r.room_type for r in rooms}
        assert "living_room" in room_types
        assert "bedroom" in room_types
        assert "bathroom" in room_types
        assert sum(room.room_type == "bedroom" for room in rooms) == 3
        assert sum(room.room_type == "bathroom" for room in rooms) == 2
        assert sum(room.room_type == "parking" for room in rooms) == 1

        # Verify geometry elements
        # Room boundaries
        stmt_rbv = select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.project_id == test_project.id
        )
        res_rbv = await test_session.execute(stmt_rbv)
        vertices = res_rbv.scalars().all()
        assert len(vertices) == len(rooms) * 4  # 4 vertices per room

        # Wall segments
        stmt_ws = select(WallSegment).where(WallSegment.project_id == test_project.id)
        res_ws = await test_session.execute(stmt_ws)
        walls = res_ws.scalars().all()
        assert len(walls) == len(rooms) * 4  # 4 wall segments per room

        # Openings
        stmt_op = select(Opening).where(Opening.project_id == test_project.id)
        res_op = await test_session.execute(stmt_op)
        openings = res_op.scalars().all()
        assert openings
        doors = [opening for opening in openings if opening.opening_type == "door"]
        windows = [opening for opening in openings if opening.opening_type == "window"]
        assert doors
        assert windows
        wall_by_id = {wall.id: wall for wall in walls}
        assert all(opening.wall_segment_id in wall_by_id for opening in openings)
        assert all(
            opening.connects_to_room_id is not None
            or opening.opening_subtype == "entry_single_swing"
            for opening in doors
        )
        assert all(wall_by_id[window.wall_segment_id].is_exterior for window in windows)
        assert all(
            opening.properties.get("source_rule", "").startswith("brief_room_topology")
            for opening in openings
        )

    async def test_room_program_changes_with_brief_counts_without_stale_rows(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        first_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        first_rooms = list(first_result.scalars().all())
        assert sum(room.room_type == "bedroom" for room in first_rooms) == 2
        assert sum(room.room_type == "bathroom" for room in first_rooms) == 1
        assert not any(room.room_type == "parking" for room in first_rooms)

        test_spec_1floor.spec_json["program"]["bedroom_count"]["value"] = 4
        test_spec_1floor.spec_json["program"]["bathroom_count"]["value"] = 2
        test_spec_1floor.spec_json["site"]["car_count"]["value"] = 2
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        second_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        second_rooms = list(second_result.scalars().all())
        assert sum(room.room_type == "bedroom" for room in second_rooms) == 4
        assert sum(room.room_type == "bathroom" for room in second_rooms) == 2
        parking = [room for room in second_rooms if room.room_type == "parking"]
        assert len(parking) == 1
        assert float(parking[0].width_m) == 6.0

    async def test_layout_variant_moves_preliminary_rooms_without_overlap(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        test_spec_1floor.spec_json["program"]["layout_variant"] = {
            "value": "wet_core_left",
            "source": "user",
            "confidence": 1.0,
        }
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        left_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == test_project.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        left_vertices = list(left_result.scalars().all())
        left_by_room: dict[uuid.UUID, list[tuple[float, float]]] = {}
        for vertex in left_vertices:
            left_by_room.setdefault(vertex.room_id, []).append(
                (float(vertex.x_m), float(vertex.y_m))
            )

        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                **test_spec_1floor.spec_json,
                "program": {
                    **test_spec_1floor.spec_json["program"],
                    "layout_variant": {
                        "value": "wet_core_right",
                        "source": "user",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_v2,
        )
        right_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.project_id == test_project.id)
            .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
        )
        right_vertices = list(right_result.scalars().all())
        right_by_room: dict[uuid.UUID, list[tuple[float, float]]] = {}
        for vertex in right_vertices:
            right_by_room.setdefault(vertex.room_id, []).append(
                (float(vertex.x_m), float(vertex.y_m))
            )

        assert left_by_room.keys() == right_by_room.keys()
        rooms_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        bathroom_ids = {
            room.id
            for room in rooms_result.scalars().all()
            if room.room_type in {"bathroom", "toilet", "wc", "restroom"}
        }
        assert bathroom_ids
        for side, boundaries in (("left", left_by_room), ("right", right_by_room)):
            all_x = [x for points in boundaries.values() for x, _ in points]
            center_x = (min(all_x) + max(all_x)) / 2
            for room_id in bathroom_ids:
                room_x = [x for x, _ in boundaries[room_id]]
                room_center = (min(room_x) + max(room_x)) / 2
                if side == "left":
                    assert room_center < center_x
                else:
                    assert room_center > center_x
        assert any(
            left_by_room[room_id] != right_by_room[room_id] for room_id in left_by_room
        )
        rectangles = []
        for points in right_by_room.values():
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            rectangles.append((min(xs), min(ys), max(xs), max(ys)))
        for index, first in enumerate(rectangles):
            for second in rectangles[index + 1 :]:
                assert (
                    first[2] <= second[0]
                    or second[2] <= first[0]
                    or first[3] <= second[1]
                    or second[3] <= first[1]
                )

    async def test_confirmed_wall_protects_the_whole_room_geometry_unit(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        room_result = await test_session.execute(
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        room = room_result.scalars().first()
        assert room is not None
        wall_result = await test_session.execute(
            select(WallSegment)
            .where(WallSegment.room_id == room.id)
            .order_by(WallSegment.segment_order)
        )
        wall = wall_result.scalars().first()
        assert wall is not None
        wall.status = "confirmed"
        wall.source = "engineer"
        vertex_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.room_id == room.id)
            .order_by(RoomBoundaryVertex.vertex_order)
        )
        before = [
            (float(vertex.x_m), float(vertex.y_m))
            for vertex in vertex_result.scalars().all()
        ]

        test_spec_1floor.spec_json["program"]["layout_variant"] = {
            "value": "wet_core_right",
            "source": "user",
            "confidence": 1.0,
        }
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        vertex_result = await test_session.execute(
            select(RoomBoundaryVertex)
            .where(RoomBoundaryVertex.room_id == room.id)
            .order_by(RoomBoundaryVertex.vertex_order)
        )
        after = [
            (float(vertex.x_m), float(vertex.y_m))
            for vertex in vertex_result.scalars().all()
        ]
        assert after == before

    async def test_repairs_incomplete_preliminary_geometry_without_losing_mapping_provenance(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        """A legacy preliminary room is rebuilt from its current Brief source."""
        mapping_run = BriefMappingRun(
            project_id=test_project.id,
            mapping_json={},
            unresolved_json=[],
            confidence_json={},
            status="confirmed",
            created_by=test_project.owner_id,
            resulting_project_spec_id=test_spec_1floor.id,
        )
        test_session.add(mapping_run)
        await test_session.flush()
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
            source_mapping_run_id=mapping_run.id,
        )

        room_result = await test_session.execute(
            select(Room)
            .where(Room.project_id == test_project.id)
            .order_by(Room.sort_order)
        )
        rooms = list(room_result.scalars().all())
        damaged_room = rooms[0]
        wall_result = await test_session.execute(
            select(WallSegment).where(WallSegment.room_id == damaged_room.id)
        )
        for wall in wall_result.scalars().all():
            await test_session.delete(wall)
        await test_session.flush()

        broken = await load_atomic_room_geometry(
            test_session,
            project_id=test_project.id,
            spec_id=test_spec_1floor.id,
            design_run_id=None,
            room_ids=[room.id for room in rooms],
        )
        assert broken.lineage_by_room[damaged_room.id] == "incomplete"

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
        )
        repaired = await load_atomic_room_geometry(
            test_session,
            project_id=test_project.id,
            spec_id=test_spec_1floor.id,
            design_run_id=None,
            room_ids=[room.id for room in rooms],
        )
        assert set(repaired.lineage_by_room.values()) == {"baseline_room_unit"}

        refreshed_rooms = (
            await test_session.execute(
                select(Room).where(Room.project_id == test_project.id)
            )
        ).scalars().all()
        assert all(room.source_mapping_run_id == mapping_run.id for room in refreshed_rooms)

    async def test_materializes_a6_a7_x3_geometry_sources(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Should create preliminary source rows for section, roof, and site documents."""

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        section_result = await test_session.execute(
            select(SectionLineORM).where(SectionLineORM.project_id == test_project.id)
        )
        sections = section_result.scalars().all()
        assert {section.section_id for section in sections} == {"A-A", "B-B"}
        assert all(section.status == "preliminary" for section in sections)

        roof_result = await test_session.execute(
            select(RoofPlane).where(RoofPlane.project_id == test_project.id)
        )
        roof_planes = roof_result.scalars().all()
        assert len(roof_planes) == 1
        assert roof_planes[0].plane_label == "R1"
        assert roof_planes[0].status == "preliminary"
        assert float(roof_planes[0].slope_deg) == 28.0
        assert float(roof_planes[0].overhang_m) == 0.45
        assert roof_planes[0].roof_type_code == "hip_roof"
        assert roof_planes[0].material == "concrete_tile"

        roof_vertex_result = await test_session.execute(
            select(RoofPlaneBoundaryVertex).where(
                RoofPlaneBoundaryVertex.project_id == test_project.id
            )
        )
        assert len(roof_vertex_result.scalars().all()) == 4

        site_result = await test_session.execute(
            select(SiteBoundaryVertex)
            .where(SiteBoundaryVertex.project_id == test_project.id)
            .order_by(SiteBoundaryVertex.vertex_order)
        )
        site_vertices = site_result.scalars().all()
        assert len(site_vertices) == 4
        assert site_vertices[0].properties["is_road_frontage"] is True
        assert site_vertices[0].properties["setback_rules"] == {
            "front_m": 3.0,
            "rear_m": 2.0,
            "left_m": 1.5,
            "right_m": 1.5,
        }
        assert {
            row["type"]
            for row in site_vertices[0].properties["utility_connections"]
        } == {"water_service_candidate", "electrical_service_candidate"}
        assert site_vertices[0].properties["access_points"][0]["source_status"] == (
            "derived_preliminary"
        )
        drainage = site_vertices[0].properties["drainage_routes"][0]
        assert drainage["source_status"] == "derived_preliminary"
        assert len(drainage["points"]) == 3
        assert all(
            "utility_connections" not in vertex.properties
            for vertex in site_vertices[1:]
        )
        assert all(vertex.status == "preliminary" for vertex in site_vertices)

        grid_result = await test_session.execute(
            select(StructuralGrid).where(StructuralGrid.project_id == test_project.id)
        )
        grids = grid_result.scalars().all()
        assert len(grids) == 4
        assert {grid.axis_direction for grid in grids} == {"X", "Y"}

        column_result = await test_session.execute(
            select(StructuralColumn).where(
                StructuralColumn.project_id == test_project.id
            )
        )
        columns = column_result.scalars().all()
        assert len(columns) == 4
        assert all(column.status == "preliminary" for column in columns)

        footing_result = await test_session.execute(
            select(Footing).where(Footing.project_id == test_project.id)
        )
        footings = footing_result.scalars().all()
        assert len(footings) == 4
        assert {footing.footing_type for footing in footings} == {"isolated"}
        assert all(float(footing.bearing_capacity_kpa or 0) > 0 for footing in footings)

    async def test_brief_geometry_is_spec_level_not_mapping_run_geometry(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """A BriefMappingRun UUID must never masquerade as a DesignRun UUID."""
        mapping_run = BriefMappingRun(
            project_id=test_project.id,
            mapping_json={},
            unresolved_json=[],
            confidence_json={},
            status="confirmed",
            created_by=test_project.owner_id,
            resulting_project_spec_id=test_spec_2floor.id,
        )
        test_session.add(mapping_run)
        await test_session.flush()

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=mapping_run.id,
        )

        geometry_models = (
            SectionLineORM,
            RoofPlane,
            SiteBoundaryVertex,
            StructuralGrid,
            StructuralColumn,
            Footing,
        )
        for model in geometry_models:
            result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            rows = result.scalars().all()
            assert rows, model.__name__
            assert all(row.source_spec_id == test_spec_2floor.id for row in rows)
            assert all(row.design_run_id is None for row in rows)

    async def test_idempotent(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Re-running materialization should not create duplicates."""
        # First run
        first = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Second run
        second = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Second run should create nothing new
        assert second.floors_created == 0
        assert second.rooms_created == 0
        assert second.rooms_preserved == 0

        # Total floors should still be 2
        stmt = select(Floor).where(Floor.project_id == test_project.id)
        result = await test_session.execute(stmt)
        assert len(result.scalars().all()) == first.floors_created

        for model in (StructuralGrid, StructuralColumn, Footing):
            row_result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            assert len(row_result.scalars().all()) == 4

    async def test_revised_spec_updates_preliminary_floor_source_data(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Inline LOD edits must rematerialize source data, not only the spec row."""

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        floor_result = await test_session.execute(
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        floors_v1 = floor_result.scalars().all()
        room_result = await test_session.execute(
            select(Room).where(Room.project_id == test_project.id)
        )
        rooms_v1 = room_result.scalars().all()
        assert floors_v1
        assert rooms_v1
        assert float(floors_v1[0].slab_thickness_m) == pytest.approx(0.15)

        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=2,
            status="draft",
            lod_level=100,
            spec_json={
                **test_spec_2floor.spec_json,
                "structure": {
                    "slab_thickness_mm": {
                        "value": 125,
                        "source": "owner_inline_edit",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="inline_edit",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()

        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_v2,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 0
        assert summary.floors_updated == 2
        assert summary.rooms_created == 0
        assert summary.rooms_updated == len(rooms_v1)

        floor_result = await test_session.execute(
            select(Floor)
            .where(Floor.project_id == test_project.id)
            .order_by(Floor.floor_number)
        )
        floors_v2 = floor_result.scalars().all()
        assert len(floors_v2) == len(floors_v1)
        assert all(floor.source_spec_id == spec_v2.id for floor in floors_v2)
        assert all(
            float(floor.slab_thickness_m) == pytest.approx(0.125) for floor in floors_v2
        )
        for model in (
            SiteBoundaryVertex,
            SectionLineORM,
            RoofPlane,
            StructuralGrid,
            StructuralColumn,
            Footing,
        ):
            geometry_result = await test_session.execute(
                select(model).where(model.project_id == test_project.id)
            )
            geometry_rows = list(geometry_result.scalars().all())
            assert geometry_rows, model.__name__
            assert all(row.source_spec_id == spec_v2.id for row in geometry_rows)

    async def test_does_not_overwrite_confirmed_rooms(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_2floor: ProjectSpec,
    ) -> None:
        """Rooms with status=confirmed should not be overwritten."""
        # First run to create floors
        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_2floor,
            source_mapping_run_id=None,
        )

        # Manually set one room to "confirmed"
        stmt = select(Room).where(Room.project_id == test_project.id).limit(1)
        result = await test_session.execute(stmt)
        confirmed_room = result.scalars().first()
        assert confirmed_room is not None
        original_room_code = confirmed_room.room_code
        confirmed_room.status = "confirmed"
        await test_session.flush()

        # Second run using a different spec version
        spec_v2 = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=2,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                    "bedroom_count": {"value": 4, "source": "user", "confidence": 1.0},
                    "bathroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                    "parking_count": {"value": 1, "source": "user", "confidence": 1.0},
                },
                "site": {
                    "area_sqw": {"value": 100, "source": "user", "confidence": 1.0},
                    "front_orientation": {
                        "value": "east",
                        "source": "user",
                        "confidence": 1.0,
                    },
                },
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_v2)
        await test_session.flush()

        second = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_v2,
            source_mapping_run_id=None,
        )

        # The confirmed room should be preserved
        assert second.rooms_preserved >= 1

        # Verify the confirmed room wasn't changed
        stmt = select(Room).where(Room.id == confirmed_room.id)
        result = await test_session.execute(stmt)
        reloaded = result.scalars().first()
        assert reloaded is not None
        assert reloaded.status == "confirmed"
        assert reloaded.room_code == original_room_code

    async def test_1floor_spec_creates_one_floor(
        self,
        test_session: AsyncSession,
        test_project: Project,
        test_spec_1floor: ProjectSpec,
    ) -> None:
        """A 1-floor spec should create exactly 1 floor."""
        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=test_spec_1floor,
            source_mapping_run_id=None,
        )

        assert summary.floors_created == 1
        assert summary.rooms_created > 0

        stmt = select(Floor).where(Floor.project_id == test_project.id)
        result = await test_session.execute(stmt)
        floors = result.scalars().all()
        assert len(floors) == 1
        assert floors[0].floor_number == 1

    async def test_legacy_program_car_parking_preserves_source_value(
        self,
        test_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Legacy canonical briefs must retain their sourced parking count."""
        from app.models.bim_core import Assumption, MissingInput

        spec = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": 1, "source": "user"},
                    "bedroom_count": {"value": 2, "source": "user"},
                    "bathroom_count": {"value": 1, "source": "user"},
                    "car_parking": {"value": 2, "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec)
        await test_session.flush()

        await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec,
        )

        parking_result = await test_session.execute(
            select(Room).where(
                Room.project_id == test_project.id,
                Room.source_spec_id == spec.id,
                Room.room_type == "parking",
            )
        )
        parking = parking_result.scalars().one()
        assert float(parking.width_m) == pytest.approx(6.0)
        assert float(parking.length_m) == pytest.approx(5.5)

        parking_assumption_count = await test_session.scalar(
            select(func.count())
            .select_from(Assumption)
            .where(
                Assumption.project_spec_id == spec.id,
                Assumption.field_path.in_(
                    (
                        "program.parking_count",
                        "program.car_parking",
                        "program.car_count",
                    )
                ),
            )
        )
        parking_missing_count = await test_session.scalar(
            select(func.count())
            .select_from(MissingInput)
            .where(
                MissingInput.project_spec_id == spec.id,
                MissingInput.field_path.in_(
                    (
                        "program.parking_count",
                        "program.car_parking",
                        "program.car_count",
                    )
                ),
            )
        )
        assert parking_assumption_count == 0
        assert parking_missing_count == 0

    async def test_numeric_coercion_and_validation(
        self,
        test_session: AsyncSession,
        test_project: Project,
    ) -> None:
        """Should support numeric coercion and raise NEEDS_CLARIFICATION on invalid strings."""
        from app.models.bim_core import Assumption, MissingInput

        # Case 1: Coercible string "2 floors" / "3 bedrooms"
        spec_coercible = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=3,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": "2 floors", "source": "user"},
                    "bedroom_count": {"value": "3 bedrooms", "source": "user"},
                    "bathroom_count": {"value": "2 bathrooms", "source": "user"},
                    "parking_count": {"value": "1 car", "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_coercible)
        await test_session.flush()

        summary = await materialize_brief_to_rooms(
            db=test_session,
            project=test_project,
            project_spec=spec_coercible,
        )
        assert summary.floors_created == 2

        # Case 2: Ambiguous/invalid string raises ValueError with NEEDS_CLARIFICATION
        spec_invalid = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=4,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": "สี่ชั้น", "source": "user"},
                }
            },
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_invalid)
        await test_session.flush()

        with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
            await materialize_brief_to_rooms(
                db=test_session,
                project=test_project,
                project_spec=spec_invalid,
            )

        # Case 3: Missing required fields are recorded, then materialization
        # fails instead of persisting a default house program.
        spec_missing = ProjectSpec(
            id=uuid.uuid4(),
            project_id=test_project.id,
            version=5,
            status="draft",
            lod_level=100,
            spec_json={},  # missing program keys
            source_type="brief_mode",
            created_by=test_project.owner_id,
            is_latest=True,
        )
        test_session.add(spec_missing)
        await test_session.flush()

        with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
            await materialize_brief_to_rooms(
                db=test_session,
                project=test_project,
                project_spec=spec_missing,
            )
        # Check assumptions/missing inputs database records.
        stmt_ass = select(Assumption).where(
            Assumption.project_spec_id == spec_missing.id
        )
        res_ass = await test_session.execute(stmt_ass)
        assumptions = res_ass.scalars().all()
        assert len(assumptions) == 4
        assert any(a.field_path == "program.floor_count" for a in assumptions)
        assert any(a.field_path == "program.bedroom_count" for a in assumptions)
        assert any(a.field_path == "program.bathroom_count" for a in assumptions)
        assert any(a.field_path == "program.parking_count" for a in assumptions)

        stmt_mi = select(MissingInput).where(
            MissingInput.project_spec_id == spec_missing.id
        )
        res_mi = await test_session.execute(stmt_mi)
        missing_inputs = res_mi.scalars().all()
        assert len(missing_inputs) == 4
