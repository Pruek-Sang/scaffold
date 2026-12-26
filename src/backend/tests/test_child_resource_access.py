"""
Tests for child-resource access isolation (design_run_id, export_id).

Covers:
  - GET /design-runs/{design_run_id}
  - GET /design-runs/{design_run_id}/calc-results
  - GET /design-runs/{design_run_id}/boq
  - POST /design-runs/{design_run_id}/exports
  - GET /design-runs/{design_run_id}/exports/{doc_code}
  - GET /design-runs/{design_run_id}/exports
  - GET /exports/{export_id}/download

User A creates project + design_run + export → can access all.
User B cannot access User A's design_run (404).
User B cannot access User A's export download (404).
User B cannot list User A's exports (404).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.current,
    pytest.mark.isolation,
]


# ── Helpers (no fixtures — self-contained for clarity) ───────────────────


async def _create_user(
    db: AsyncSession,
    email: str,
) -> dict[str, Any]:
    """Create a plain active user. Returns dict with id + email.

    The caller is responsible for committing so the user is visible
    to the app's separate sessions.
    """
    from app.models.admin import User

    user = User(
        email=email,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        display_name=f"Test {email.split('@')[0]}",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()
    return {"id": user.id, "email": user.email}


async def _make_project(db: AsyncSession, owner_id: uuid.UUID) -> dict[str, Any]:
    """Create a project owned by owner_id. Returns project dict."""
    from app.models.bim_core import Project

    code = f"CHILD-TEST-{uuid.uuid4().hex[:6]}"
    proj = Project(
        owner_id=owner_id,
        code=code,
        name=f"Child Access Test {code}",
        status="draft",
    )
    db.add(proj)
    await db.flush()
    return {
        "id": proj.id,
        "owner_id": proj.owner_id,
        "code": proj.code,
    }


async def _make_spec(db: AsyncSession, project_id: uuid.UUID) -> dict[str, Any]:
    """Create a project spec version. Returns spec dict."""
    from app.models.bim_core import ProjectSpec

    spec = ProjectSpec(
        project_id=project_id,
        version=1,
        spec_json={"test": True},
        status="draft",
        created_by=None,
    )
    db.add(spec)
    await db.flush()
    return {"id": spec.id, "project_id": spec.project_id}


async def _make_standard_profile(db: AsyncSession) -> dict[str, Any]:
    """Create a standard profile for FK references. Returns profile dict."""
    from app.models.catalog import StandardProfile

    profile = StandardProfile(
        name=f"test-profile-{uuid.uuid4().hex[:8]}",
        version="1.0",
        rules_json={"test": True},
        is_active=True,
    )
    db.add(profile)
    await db.flush()
    return {"id": profile.id}


async def _make_design_run(
    db: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    standard_profile_id: uuid.UUID,
) -> dict[str, Any]:
    """Create a pending design run. Returns run dict."""
    from app.models.run_results import DesignRun

    run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=standard_profile_id,
        status="completed",
        input_snapshot={"test": True},
    )
    db.add(run)
    await db.flush()
    return {"id": run.id, "project_id": run.project_id}


async def _make_export(
    db: AsyncSession,
    design_run_id: uuid.UUID,
    project_id: uuid.UUID,
) -> dict[str, Any]:
    """Create an export record. Returns export dict."""
    from app.models.drawing_export import Export

    export = Export(
        project_id=project_id,
        design_run_id=design_run_id,
        format="json",
        file_path="/tmp/test-export.json",
        content=b'{"test": true}',
    )
    db.add(export)
    await db.flush()
    return {"id": export.id, "design_run_id": export.design_run_id}


async def _auth_token(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> str:
    """Create a JWT access token for the given user. Returns token string."""
    from app.auth.jwt import create_access_token

    return create_access_token(user_id=str(user_id), role_names=[])


def _make_session_factory(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=bind,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def db_session(test_engine: AsyncEngine, auto_apply_migrations: None) -> AsyncIterator[AsyncSession]:
    """Per-test session (auto-rollback)."""
    factory = _make_session_factory(test_engine)
    async with factory() as session:
        try:
            yield session
        finally:
            await session.rollback()
            await session.close()


@pytest_asyncio.fixture
async def user_a(test_engine: AsyncEngine) -> dict[str, Any]:
    """User A — the resource owner.

    Uses its own dedicated session and commits so the user is visible
    to the app's separate sessions. Cleans up by deleting on teardown.
    """
    from app.models.admin import User

    factory = _make_session_factory(test_engine)
    user_data: dict[str, Any] = {}
    async with factory() as session:
        user = await _create_user(
            session,
            f"user-a-{uuid.uuid4().hex[:8]}@child-test.dev",
        )
        await session.commit()
        await session.refresh(
            await session.get(User, user["id"])
        )
        user_data = user
    yield user_data
    # Cleanup — swallow errors because the DB row may already be gone
    # (CASCADE deletes from project teardown, or test DB reset).
    try:
        async with factory() as session:
            u = await session.get(User, user_data["id"])
            if u:
                await session.delete(u)
                await session.commit()
    except Exception:
        pass  # teardown is best-effort


@pytest_asyncio.fixture
async def user_b(test_engine: AsyncEngine) -> dict[str, Any]:
    """User B — a different user with no access to User A's resources.

    Uses its own dedicated session and commits so the user is visible
    to the app's separate sessions. Cleans up by deleting on teardown.
    """
    from app.models.admin import User

    factory = _make_session_factory(test_engine)
    user_data: dict[str, Any] = {}
    async with factory() as session:
        user = await _create_user(
            session,
            f"user-b-{uuid.uuid4().hex[:8]}@child-test.dev",
        )
        await session.commit()
        await session.refresh(
            await session.get(User, user["id"])
        )
        user_data = user
    yield user_data
    # Cleanup — swallow errors because the DB row may already be gone
    try:
        async with factory() as session:
            u = await session.get(User, user_data["id"])
            if u:
                await session.delete(u)
                await session.commit()
    except Exception:
        pass  # teardown is best-effort


@pytest_asyncio.fixture
async def owned_resources(
    user_a: dict[str, Any],
    test_engine: AsyncEngine,
) -> dict[str, Any]:
    """Create a complete resource tree owned by User A.

    Uses a dedicated session and commits so resources are visible
    to the app's separate sessions. Cleans up by deleting on teardown.

    Returns:
        {
            "project_id": ...,
            "design_run_id": ...,
            "export_id": ...,
            "spec_id": ...,
        }
    """
    from app.models.bim_core import Project, ProjectSpec
    from app.models.drawing_export import Export
    from app.models.run_results import DesignRun

    factory = _make_session_factory(test_engine)
    resources: dict[str, Any] = {}
    async with factory() as session:
        proj = await _make_project(session, user_a["id"])
        spec = await _make_spec(session, proj["id"])
        profile = await _make_standard_profile(session)
        run = await _make_design_run(session, proj["id"], spec["id"], profile["id"])
        export = await _make_export(session, run["id"], proj["id"])
        await session.commit()
        resources = {
            "project_id": proj["id"],
            "design_run_id": run["id"],
            "export_id": export["id"],
            "spec_id": spec["id"],
        }
    yield resources
    # Cleanup in reverse dependency order — best-effort teardown
    try:
        async with factory() as session:
            for e in (await session.execute(
                select(Export).where(Export.id == resources["export_id"])
            )).scalars().all():
                await session.delete(e)
            for r in (await session.execute(
                select(DesignRun).where(DesignRun.id == resources["design_run_id"])
            )).scalars().all():
                await session.delete(r)
            for s in (await session.execute(
                select(ProjectSpec).where(ProjectSpec.id == resources["spec_id"])
            )).scalars().all():
                await session.delete(s)
            for p in (await session.execute(
                select(Project).where(Project.id == resources["project_id"])
            )).scalars().all():
                await session.delete(p)
            await session.commit()
    except Exception:
        pass  # teardown is best-effort


@pytest_asyncio.fixture
async def async_client(test_engine: AsyncEngine, auto_apply_migrations: None) -> AsyncIterator[AsyncClient]:
    """Same pattern as conftest.py — patched engine, fresh sessions per request."""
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


# ── Tests ──────────────────────────────────────────────────────────────────


async def _headers_for(db: AsyncSession, user: dict[str, Any]) -> dict[str, str]:
    token = await _auth_token(db, user["id"])
    return {"Authorization": f"Bearer {token}"}


class TestDesignRunAccess:
    """Design-run-level access isolation."""

    async def test_owner_can_get_design_run(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_a: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User A (owner) can GET their own design run."""
        headers = await _headers_for(db_session, user_a)
        resp = await async_client.get(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}",
            headers=headers,
        )
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:200]}"

    async def test_other_user_cannot_get_design_run(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 accessing User A's design run."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.get(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_other_user_cannot_get_calc_results(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 accessing User A's calc results."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.get(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}/calc-results",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_other_user_cannot_get_boq(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 accessing User A's BOQ."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.get(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}/boq",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"
        run_id = str(owned_resources["design_run_id"])
        resp = await async_client.post(
            f"/api/v1/design-runs/{run_id}/boq/optional?workbook=true",
            json={"run_id": run_id, "project_id": str(uuid.uuid4()), "spec_id": str(uuid.uuid4()),
                  "edition": "frozen", "rows": []},
            headers=headers,
        )
        assert resp.status_code == 404


class TestExportAccess:
    """Export-level access isolation."""

    async def test_other_user_cannot_list_exports(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 listing User A's exports."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.get(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}/exports",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_export_batch_status_is_scoped_to_the_project(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        test_engine: AsyncEngine,
        user_a: dict[str, Any],
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        from app.services.exports import ExportService

        run_id = owned_resources["design_run_id"]
        factory = _make_session_factory(test_engine)
        async with factory() as session:
            batch_id, claimed = await ExportService().claim_batch(session, run_id)
            assert claimed

        path = f"/api/v1/design-runs/{run_id}/exports/batches/{batch_id}"
        owner = await async_client.get(path, headers=await _headers_for(db_session, user_a))
        assert owner.status_code == 200
        assert owner.json()["batch_id"] == str(batch_id)
        outsider = await async_client.get(path, headers=await _headers_for(db_session, user_b))
        assert outsider.status_code == 404

    async def test_other_user_cannot_download_export(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 downloading User A's export."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.get(
            f"/api/v1/exports/{owned_resources['export_id']}/download",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_other_user_cannot_generate_all_exports(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 POSTing to generate all exports for User A's design run."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.post(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}/exports",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_other_user_cannot_generate_single_export(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_b: dict[str, Any],
        owned_resources: dict[str, Any],
    ) -> None:
        """User B gets 404 POSTing to generate a single export for User A's design run."""
        headers = await _headers_for(db_session, user_b)
        resp = await async_client.post(
            f"/api/v1/design-runs/{owned_resources['design_run_id']}/exports/structural-dwg",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"


class TestNotFoundScenarios:
    """Verify 404 for non-existent resources."""

    async def test_nonexistent_design_run_returns_404(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_a: dict[str, Any],
    ) -> None:
        """Non-existent design_run_id returns 404 (no access leak)."""
        fake_id = uuid.uuid4()
        headers = await _headers_for(db_session, user_a)
        resp = await async_client.get(
            f"/api/v1/design-runs/{fake_id}",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"

    async def test_nonexistent_export_returns_404(
        self,
        db_session: AsyncSession,
        async_client: AsyncClient,
        user_a: dict[str, Any],
    ) -> None:
        """Non-existent export_id returns 404."""
        fake_id = uuid.uuid4()
        headers = await _headers_for(db_session, user_a)
        resp = await async_client.get(
            f"/api/v1/exports/{fake_id}/download",
            headers=headers,
        )
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text[:200]}"
