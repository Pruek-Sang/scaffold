"""
Shared fixtures for integration tests — CI PG service container.

ISOLATION MODEL
===============
Same as parent conftest: NullPool, separate sessions for test vs app,
auto-rollback, module-scoped migration.

Provides:
  - test_engine: Session-scoped async engine with NullPool.
  - test_session: Function-scoped AsyncSession with auto-rollback.
  - async_client: httpx.AsyncClient with patched FastAPI app.
  - auth_user: Test user in its own committed session (visible to app).
  - auth_headers_fixture: JWT headers (pure CPU, no DB).
  - auto_apply_migrations: Module-scoped Alembic upgrade head.
  - seed_roles: Session-scoped role seeder (real DB, committed).
"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[4]
MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"

# ---------------------------------------------------------------------------
# Database URL resolution
# ---------------------------------------------------------------------------
TEST_DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci",
)


def _make_sync_url(async_url: str) -> str:
    """Convert an asyncpg URL to a synchronous psycopg2 URL for Alembic."""
    return re.sub(r"\+asyncpg", "", async_url)


def _make_session_factory(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create a standard session factory for tests."""
    return async_sessionmaker(
        bind=bind,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


# ---------------------------------------------------------------------------
# Rate limiter reset (autouse — clears slowapi in-memory state between tests)
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    """Clear slowapi's in-memory rate limit storage between tests."""
    try:
        from app.middleware.rate_limit import limiter  # type: ignore[import-untyped]

        storage = getattr(limiter, "_storage", None)
        if storage and hasattr(storage, "storage"):
            storage.storage.clear()
        if hasattr(limiter, "reset"):
            limiter.reset()
    except ImportError:
        pass
    yield  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Engine fixture (session-scoped, NullPool — no stale connections)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncIterator[AsyncEngine]:
    """Session-scoped async engine with NullPool."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        poolclass=NullPool,
    )
    yield engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# test_session — auto-rollback, for test assertions only
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def test_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Function-scoped session for test assertions. Auto-rollbacks on teardown."""
    factory = _make_session_factory(test_engine)
    async with factory() as session:
        try:
            yield session
        finally:
            await session.rollback()
            await session.close()


# ---------------------------------------------------------------------------
# Alembic migration fixture (module-scoped)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module")
async def auto_apply_migrations() -> AsyncIterator[None]:
    """Module-scoped fixture that ensures migrations are at head.

    UPGRADE ONLY — does NOT downgrade after tests.
    """
    sync_url = _make_sync_url(TEST_DATABASE_URL)

    import alembic.config
    from alembic import command

    alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
    cfg = alembic.config.Config(alembic_cfg_path)
    cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
    cfg.set_main_option("sqlalchemy.url", sync_url)

    command.upgrade(cfg, "head")
    yield
    # NO DOWNGRADE


# ---------------------------------------------------------------------------
# seed_roles — session-scoped, committed, real DB seeder
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session", autouse=True)
async def seed_roles(test_engine: AsyncEngine) -> AsyncIterator[list[dict[str, Any]]]:
    """Seed essential roles into admin.roles if they don't exist.

    Session-scoped + autouse — runs ONCE per test session.
    Uses savepoints for atomic upsert.
    """
    from app.models.admin import Role
    from sqlalchemy import select

    roles_to_seed = [
        {"name": "Project Owner", "description": "Project owner — full CRUD on own projects"},
        {"name": "Engineer", "description": "Licensed engineer — can fill engineer-only fields and sign off"},
        {"name": "Contractor", "description": "Contractor — read-only access to assigned projects"},
    ]

    factory = _make_session_factory(test_engine)
    created_roles: list[dict[str, Any]] = []

    async with factory() as session:
        for role_data in roles_to_seed:
            try:
                async with session.begin_nested():
                    role = Role(**role_data)
                    session.add(role)
                    await session.flush()
                    created_roles.append({"id": role.id, "name": role.name})
            except IntegrityError:
                stmt = select(Role).where(Role.name == role_data["name"])
                result = await session.execute(stmt)
                existing = result.scalars().first()
                if existing:
                    created_roles.append({"id": existing.id, "name": existing.name})
        await session.commit()

    yield created_roles
    # No cleanup — roles are reference data


# ---------------------------------------------------------------------------
# Test user fixture
# ---------------------------------------------------------------------------

_AUTH_USER_PASSWORD = "AuthTest123!"


@pytest_asyncio.fixture
async def auth_user(
    test_engine: AsyncEngine,
    seed_roles: list[dict[str, Any]],
) -> dict[str, Any]:
    """Create a fully-seeded auth test user with Project Owner role.

    Uses its OWN session (separate from test_session and async_client).
    Commits the user so it's visible to the app via async_client.
    Cleans up by deleting the user on teardown.
    """
    import uuid as _uuid
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from sqlalchemy import select

    email = f"auth-int-{_uuid.uuid4().hex[:8]}@scaffold-int.dev"
    password = _AUTH_USER_PASSWORD

    factory = _make_session_factory(test_engine)

    user_data: dict[str, Any] = {}
    user_id: Any = None

    try:
        async with factory() as session:
            user = User(
                email=email,
                password_hash=hash_password(password),
                display_name=f"Int Test {email[:12]}",
                is_active=True,
                is_superuser=False,
            )
            session.add(user)
            await session.flush()

            stmt = select(Role).where(Role.name == "Project Owner")
            result = await session.execute(stmt)
            role = result.scalars().first()

            role_names: list[str] = []
            if role:
                user_role = UserRole(user_id=user.id, role_id=role.id)
                session.add(user_role)
                role_names = [role.name]

            await session.commit()
            await session.refresh(user)

            user_data = {
                "id": user.id,
                "email": email,
                "password": password,
                "display_name": user.display_name,
                "role_names": role_names,
            }
            user_id = user.id

        yield user_data
    finally:
        if user_id is not None:
            async with factory() as session:
                # Delete projects owned by this user first (RESTRICT FK)
                from app.models.bim_core import Project

                proj_stmt = select(Project).where(Project.owner_id == user_id)
                proj_result = await session.execute(proj_stmt)
                for proj in proj_result.scalars().all():
                    await session.delete(proj)
                await session.flush()  # Ensure project deletes are flushed before user delete

                stmt = select(User).where(User.id == user_id)
                result = await session.execute(stmt)
                u = result.scalars().first()
                if u:
                    await session.delete(u)
                await session.commit()


# ---------------------------------------------------------------------------
# Auth headers fixture (pure CPU, no DB)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def auth_headers_fixture(
    auth_user: dict[str, Any],
) -> dict[str, str]:
    """Return Authorization header dict for the auth_user."""
    from app.auth.jwt import create_access_token

    user_id = auth_user["id"]
    role_names: list[str] = auth_user.get("role_names", [])

    token = create_access_token(
        user_id=str(user_id),
        role_names=role_names,
    )
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# HTTP client fixture — SEPARATE sessions for app (no sharing)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def async_client(
    test_engine: AsyncEngine,
) -> AsyncIterator[AsyncClient]:
    """Function-scoped httpx.AsyncClient that talks to the FastAPI app
    via ASGITransport (no server required).

    The app's get_db dependency creates a FRESH session per request (not
    shared with test_session). This avoids asyncpg's "another operation is
    in progress" error.
    """
    from app.core import database as db_module
    from main import create_application

    # Patch the engine so the app uses our test engine
    original_engine = db_module._engine
    db_module._engine = test_engine

    # Patch get_db to create fresh sessions per request
    original_get_db = db_module.get_db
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

    # Restore originals
    db_module._engine = original_engine
    db_module.get_db = original_get_db
