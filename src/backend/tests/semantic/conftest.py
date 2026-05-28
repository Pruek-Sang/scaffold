"""
Shared fixtures for Wave 4 Semantic Tests.

Provides:
  - canonical_brief fixture (from JSON)
  - test_user + test_project + test_spec setup via DB
  - complete_flow: materialize → design run → exports → download content

The tests call ExportService.generate_one() via API (synchronous) so that
all 16 generator types run and persist to the BYTEA column on bim.exports.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.bim_core import Project, ProjectSpec
from app.models.catalog import CatalogEntry, StandardProfile
from app.services.brief_materialization import materialize_brief_to_rooms
from app.services.design_runs import create_design_run, execute_design_run
from app.services.exports import ExportService

pytestmark = [
    # Mark all tests in this conftest's modules as asyncio
]

export_service = ExportService()


# ── Helper: DB auto-rollback session factory ────────────────────────────────


def _make_session_factory(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=bind,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def test_user(test_engine: AsyncEngine) -> dict[str, Any]:
    """Create a test user in its own committed session.

    Yields user dict, cleans up on teardown.
    """
    from app.models.admin import User

    factory = _make_session_factory(test_engine)
    email = f"semantic-{uuid.uuid4().hex[:8]}@scaffold-test.dev"
    user_data: dict[str, Any] = {}
    async with factory() as session:
        user = User(
            email=email,
            password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
            display_name="Semantic Test User",
            is_active=True,
            is_superuser=False,
        )
        session.add(user)
        await session.flush()
        await session.commit()
        user_data = {"id": user.id, "email": email}
    yield user_data
    # Cleanup
    try:
        async with factory() as session:
            u = await session.get(User, user_data["id"])
            if u:
                await session.delete(u)
                await session.commit()
    except Exception:
        pass


@pytest_asyncio.fixture
async def test_project(
    test_engine: AsyncEngine,
    test_user: dict[str, Any],
) -> dict[str, Any]:
    """Create a project owned by test_user in its own committed session."""
    from app.models.bim_core import Project as ProjectModel

    factory = _make_session_factory(test_engine)
    code = f"SEM-{uuid.uuid4().hex[:10]}"
    proj_data: dict[str, Any] = {}
    async with factory() as session:
        # Retry loop in case of unique code collision with stale DB data
        for _attempt in range(3):
            try:
                proj = ProjectModel(
                    owner_id=test_user["id"],
                    code=code,
                    name=f"Semantic Test {code}",
                    status="draft",
                )
                session.add(proj)
                await session.flush()
                break
            except Exception:
                await session.rollback()
                code = f"SEM-{uuid.uuid4().hex[:10]}"
        else:
            raise
        await session.commit()
        proj_data = {"id": proj.id, "owner_id": proj.owner_id, "code": code}
    yield proj_data
    # Cleanup — CASCADE handles related rows
    try:
        async with factory() as session:
            p = await session.get(ProjectModel, proj_data["id"])
            if p:
                await session.delete(p)
                await session.commit()
    except Exception:
        pass


@pytest_asyncio.fixture
async def test_spec(
    test_engine: AsyncEngine,
    test_project: dict[str, Any],
    test_user: dict[str, Any],
) -> dict[str, Any]:
    """Create a ProjectSpec matching the canonical brief, in its own session."""
    factory = _make_session_factory(test_engine)
    spec_data: dict[str, Any] = {}
    async with factory() as session:
        spec = ProjectSpec(
            project_id=test_project["id"],
            version=1,
            status="draft",
            lod_level=100,
            spec_json={
                "program": {
                    "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                    "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                    "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
                    "occupant_count": {"value": 4, "source": "user", "confidence": 1.0},
                    "car_parking": {"value": 1, "source": "user", "confidence": 1.0},
                },
                "site": {
                    "area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                    "front_orientation": {"value": "north", "source": "user", "confidence": 1.0},
                },
                "budget": {
                    "total_thb": {"value": 2500000, "source": "user", "confidence": 1.0},
                },
            },
            source_type="brief_mode",
            created_by=test_user["id"],
            is_latest=True,
        )
        session.add(spec)
        await session.flush()
        await session.commit()
        spec_data = {"id": spec.id, "project_id": spec.project_id, "version": 1}
    yield spec_data
    try:
        async with factory() as session:
            s = await session.get(ProjectSpec, spec_data["id"])
            if s:
                await session.delete(s)
                await session.commit()
    except Exception:
        pass


@pytest_asyncio.fixture
async def standard_profile(test_engine: AsyncEngine) -> dict[str, Any]:
    """Create an active StandardProfile for design run execution."""
    factory = _make_session_factory(test_engine)
    profile_data: dict[str, Any] = {}
    async with factory() as session:
        # Check if one already exists
        stmt = select(StandardProfile).where(
            StandardProfile.is_active.is_(True)  # type: ignore[attr-defined]
        ).limit(1)
        result = await session.execute(stmt)
        existing = result.scalars().first()
        if existing:
            profile_data = {"id": existing.id}
        else:
            profile = StandardProfile(
                name="Thai Residential Standard 2024",
                version="1.0",
                rules_json={"test": True},
                is_active=True,
            )
            session.add(profile)
            await session.flush()
            await session.commit()
            profile_data = {"id": profile.id}
    yield profile_data


@pytest_asyncio.fixture
async def catalog_entries(test_engine: AsyncEngine) -> dict[str, Any]:
    """Create catalog entries covering all disciplines and kinds used by BOQ.

    The BOQ generator in design_runs.py creates items for:
      - architecture / floor_finish
      - electrical / cable
      - boq / general  (fallback)
      - civil / general, sanitary / general, etc.

    We create one entry per (discipline, kind) pair so _find_catalog_entry
    always finds a match and never falls through to the auto-create path.
    """
    factory = _make_session_factory(test_engine)
    entry_ids: dict[str, uuid.UUID] = {}

    required_combos = [
        ("architecture", "floor_finish"),
        ("architecture", "general"),
        ("electrical", "cable"),
        ("electrical", "general"),
        ("boq", "general"),
        ("civil", "general"),
        ("sanitary", "general"),
        ("structural", "general"),
    ]

    async with factory() as session:
        for discipline, kind in required_combos:
            # Check if one already exists
            stmt = (
                select(CatalogEntry)
                .where(CatalogEntry.discipline == discipline)
                .where(CatalogEntry.kind == kind)
                .where(CatalogEntry.is_active.is_(True))  # type: ignore[attr-defined]
                .limit(1)
            )
            result = await session.execute(stmt)
            existing = result.scalars().first()
            if existing:
                entry_ids[f"{discipline}/{kind}"] = existing.id
            else:
                entry = CatalogEntry(
                    kind=kind,
                    code=f"sem-{discipline}-{kind}",
                    name=f"Test {discipline} {kind}",
                    description=f"Test catalog entry for {discipline}/{kind}",
                    unit="ea",
                    discipline=discipline,
                    is_active=True,
                )
                session.add(entry)
                await session.flush()
                entry_ids[f"{discipline}/{kind}"] = entry.id

        await session.commit()

    yield {"ids": entry_ids}


@pytest_asyncio.fixture
async def design_run(
    test_engine: AsyncEngine,
    test_project: dict[str, Any],
    test_spec: dict[str, Any],
    test_user: dict[str, Any],
    standard_profile: dict[str, Any],
    catalog_entries: dict[str, Any],
) -> dict[str, Any]:
    """Materialize rooms, create + execute a design run.

    This is the main setup fixture for all semantic tests.
    Returns dict with: project_id, spec_id, design_run_id.
    """
    factory = _make_session_factory(test_engine)
    run_data: dict[str, Any] = {}

    async with factory() as session:
        # 1. Load project and spec
        proj = await session.get(Project, test_project["id"])
        assert proj is not None
        spec = await session.get(ProjectSpec, test_spec["id"])
        assert spec is not None

        # 2. Materialize floors and rooms from spec
        await materialize_brief_to_rooms(
            db=session,
            project=proj,
            project_spec=spec,
            source_mapping_run_id=None,
        )

        # 3. Create + execute design run
        run = await create_design_run(
            db=session,
            project_id=test_project["id"],
            spec_id=test_spec["id"],
            user_id=test_user["id"],
        )
        # execute_design_run does its own commits internally
        # but we need to reload run after its own commit in execute
        run = await execute_design_run(db=session, design_run_id=run.id)

        run_data = {
            "project_id": test_project["id"],
            "spec_id": test_spec["id"],
            "design_run_id": run.id,
            "status": run.status,
        }

        # Commit all changes so they're visible to the API under test
        try:
            await session.commit()
        except Exception:
            await session.rollback()
            raise

    yield run_data

    # Cleanup — delete project cascades to all
    try:
        async with factory() as session:
            p = await session.get(Project, test_project["id"])
            if p:
                await session.delete(p)
                await session.commit()
    except Exception:
        pass


@pytest_asyncio.fixture
async def async_client(test_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """Patched httpx.AsyncClient — same pattern as conftest.py."""
    from app.core import database as db_module
    from main import create_application

    original_engine = db_module._engine
    original_get_db = db_module.get_db
    db_module._engine = test_engine

    factory = _make_session_factory(test_engine)

    async def _patched_get_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    db_module.get_db = _patched_get_db  # type: ignore[assignment]

    app = create_application()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    db_module._engine = original_engine
    db_module.get_db = original_get_db


async def _auth_token(db: AsyncSession, user_id: uuid.UUID) -> str:
    """Create a JWT access token for the given user."""
    from app.auth.jwt import create_access_token
    return create_access_token(user_id=str(user_id), role_names=[])


async def _headers_for(db: AsyncSession, user: dict[str, Any]) -> dict[str, str]:
    token = await _auth_token(db, user["id"])
    return {"Authorization": f"Bearer {token}"}
