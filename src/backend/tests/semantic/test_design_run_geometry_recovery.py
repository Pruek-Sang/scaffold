"""Real-DB regression coverage for legacy Brief geometry recovery."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.bim_core import Project, ProjectSpec, Room
from app.models.geometry_runtime import Opening, WallSegment
from app.services.architecture_snapshot import ARCHITECTURE_SNAPSHOT_KEY
from app.services.brief_materialization import materialize_brief_to_rooms
from app.services.design_runs import create_design_run, execute_design_run


pytestmark = [pytest.mark.current, pytest.mark.golden_fast, pytest.mark.asyncio]


async def test_design_run_repairs_legacy_preliminary_room_geometry(
    test_engine: AsyncEngine,
    test_project: dict[str, Any],
    test_spec: dict[str, Any],
    test_user: dict[str, Any],
    standard_profile: dict[str, Any],
    catalog_entries: dict[str, Any],
) -> None:
    """A design run restores Brief-owned geometry before calculation, not after."""
    del standard_profile, catalog_entries
    session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as session:
        project = await session.get(Project, test_project["id"])
        spec = await session.get(ProjectSpec, test_spec["id"])
        assert project is not None
        assert spec is not None

        await materialize_brief_to_rooms(
            db=session,
            project=project,
            project_spec=spec,
        )
        rooms = list(
            (
                await session.execute(
                    select(Room)
                    .where(
                        Room.project_id == project.id,
                        Room.source_spec_id == spec.id,
                    )
                    .order_by(Room.sort_order)
                )
            ).scalars().all()
        )
        assert rooms

        damaged_room = rooms[0]
        walls = list(
            (
                await session.execute(
                    select(WallSegment).where(WallSegment.room_id == damaged_room.id)
                )
            ).scalars().all()
        )
        assert walls
        for wall in walls:
            await session.delete(wall)
        await session.flush()

        run = await create_design_run(
            db=session,
            project_id=project.id,
            spec_id=spec.id,
            user_id=test_user["id"],
        )
        completed_run = await execute_design_run(db=session, design_run_id=run.id)

        assert completed_run.status == "completed"
        snapshot = completed_run.input_snapshot[ARCHITECTURE_SNAPSHOT_KEY]
        assert all(
            lineage != "incomplete"
            for lineage in snapshot["lineage_by_room"].values()
        )
        assert len(snapshot["walls"]) >= len(rooms) * 4


async def test_design_run_repairs_legacy_preliminary_openings_from_brief(
    test_engine: AsyncEngine,
    test_project: dict[str, Any],
    test_spec: dict[str, Any],
    test_user: dict[str, Any],
    standard_profile: dict[str, Any],
    catalog_entries: dict[str, Any],
) -> None:
    """Complete legacy walls must not hide a missing residential entry door."""

    del standard_profile, catalog_entries
    session_factory = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as session:
        project = await session.get(Project, test_project["id"])
        spec = await session.get(ProjectSpec, test_spec["id"])
        assert project is not None
        assert spec is not None

        await materialize_brief_to_rooms(
            db=session,
            project=project,
            project_spec=spec,
        )
        openings = list(
            (
                await session.execute(
                    select(Opening).where(Opening.project_id == project.id)
                )
            ).scalars().all()
        )
        assert any(opening.opening_type == "door" for opening in openings)
        for opening in openings:
            await session.delete(opening)
        await session.flush()

        run = await create_design_run(
            db=session,
            project_id=project.id,
            spec_id=spec.id,
            user_id=test_user["id"],
        )
        completed_run = await execute_design_run(db=session, design_run_id=run.id)

        assert completed_run.status == "completed"
        snapshot = completed_run.input_snapshot[ARCHITECTURE_SNAPSHOT_KEY]
        assert any(
            opening["opening_type"] == "door"
            and opening["source"] == "ai"
            and opening["status"] == "preliminary"
            and opening["properties"]["source_status"] == "derived_preliminary"
            for opening in snapshot["openings"]
        )
        assert any(
            opening["opening_type"] == "window"
            for opening in snapshot["openings"]
        )
