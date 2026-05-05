"""
Shared pytest fixtures for API integration tests.

Provides:
  - test_engine: Async SQLAlchemy engine pointed at the CI/local test DB.
  - test_session: AsyncSession for direct DB operations in tests.
  - test_user: A User record in admin.users (required by projects.owner_id FK).
  - async_client: httpx.AsyncClient wrapping the FastAPI app via ASGITransport.
  - auto_apply_migrations: Module-scoped fixture that runs Alembic upgrade head
    before tests in a module, then downgrades to base after.

Pattern:
  - Each test creates its own data and cleans up after itself.
  - The conftest ensures a test user exists (needed by all project-scoped routes).
  - DATABASE_URL is read from env var, falling back to a local CI default.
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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[3]  # tests/conftest.py → backend/ → src/ → SCAFFOLD root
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


# ---------------------------------------------------------------------------
# Engine & session fixtures (function-scoped for test isolation)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncIterator[AsyncEngine]:
    """Session-scoped async engine.

    Created once per test session and disposed at session teardown.
    """
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        pool_size=2,
        max_overflow=0,
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def test_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Function-scoped async session.

    Each test gets a fresh session.  The caller is responsible for
    committing or rolling back — we close the session at the end.
    """
    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()


# ---------------------------------------------------------------------------
# Alembic migration fixture (module-scoped)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module")
async def auto_apply_migrations() -> AsyncIterator[None]:
    """Module-scoped fixture that ensures migrations are at head.

    UPGRADE ONLY — does NOT downgrade after tests. Downgrading would
    destroy the database, which is unacceptable when running against
    a shared/test/production environment.
    
    This fixture is a no-op when running against a database that already
    has all migrations applied (idempotent upgrade).
    """
    sync_url = _make_sync_url(TEST_DATABASE_URL)

    import alembic.config
    from alembic import command

    alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
    cfg = alembic.config.Config(alembic_cfg_path)
    cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
    cfg.set_main_option("sqlalchemy.url", sync_url)

    # Upgrade to head (idempotent — no-op if already at head)
    command.upgrade(cfg, "head")
    yield
    # NO DOWNGRADE — do not destroy the database
    # Tests are responsible for their own cleanup


# ---------------------------------------------------------------------------
# Test user fixture
# ---------------------------------------------------------------------------

_TEST_USER_EMAIL = "test-integration@scaffold.dev"
_TEST_USER_PASSWORD_HASH = "$argon2id$v=19$m=65536,t=3,p=4$test"  # placeholder hash


@pytest_asyncio.fixture
async def test_user(test_session: AsyncSession) -> dict[str, Any]:
    """Create a test user in admin.users and return its id + email.

    Cleans up after itself by deleting the user on teardown.
    """
    from app.models.admin import User

    user = User(
        email=_TEST_USER_EMAIL,
        password_hash=_TEST_USER_PASSWORD_HASH,
        display_name="Test Integration User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    user_id: uuid.UUID = user.id

    yield {"id": user_id, "email": _TEST_USER_EMAIL}

    # Cleanup
    await test_session.delete(user)
    await test_session.commit()


# ---------------------------------------------------------------------------
# HTTP client fixture
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def async_client(
    test_engine: AsyncEngine,
) -> AsyncIterator[AsyncClient]:
    """Function-scoped httpx.AsyncClient with FRESH engine per test.

    Creates a NEW engine for each test to prevent asyncpg pool races.
    Patches app.core.database to use the fresh engine during the test.
    """
    # Late imports to avoid triggering app-level engine creation at import time
    from app.core import database as db_module
    from main import create_application

    # Create a fresh engine for this test (prevents pool race)
    fresh_engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        pool_size=2,
        max_overflow=0,
    )

    # Patch the engine
    original_engine = db_module._engine
    db_module._engine = fresh_engine

    # Patch get_db to use the fresh engine
    original_get_db = db_module.get_db

    factory = async_sessionmaker(
        bind=fresh_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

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

    # Dispose fresh engine
    await fresh_engine.dispose()


# ---------------------------------------------------------------------------
# Auth test fixtures (Phase 7 — Waves 2-5)
# ---------------------------------------------------------------------------


async def create_test_user(
    db: AsyncSession,
    email: str,
    password: str,
    role_name: str = "Project Owner",
) -> dict[str, Any]:
    """Create a user with hashed password and assigned role.

    Returns dict with 'id', 'email', 'password', 'display_name'.

    The caller is responsible for cleanup.
    """
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from sqlalchemy import select

    password_hash = hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        display_name=f"Test {email.split('@')[0]}",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    # Look up role
    stmt = select(Role).where(Role.name == role_name)
    result = await db.execute(stmt)
    role = result.scalars().first()

    if role:
        user_role = UserRole(user_id=user.id, role_id=role.id)
        db.add(user_role)

    await db.commit()
    await db.refresh(user)

    return {
        "id": user.id,
        "email": user.email,
        "password": password,
        "display_name": user.display_name,
    }


async def auth_headers(db: AsyncSession, user_id: uuid.UUID) -> dict[str, str]:
    """Create a valid JWT access token for the given user.

    Returns {'Authorization': 'Bearer <token>'} dict for httpx requests.
    """
    from app.auth.jwt import create_access_token
    from app.models.admin import User, UserRole
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(joinedload(User.user_roles).joinedload(UserRole.role))
    )
    result = await db.execute(stmt)
    user = result.unique().scalars().first()

    role_names: list[str] = []
    if user:
        role_names = [ur.role.name for ur in user.user_roles if ur.role]

    token = create_access_token(
        user_id=str(user_id),
        role_names=role_names,
    )
    return {"Authorization": f"Bearer {token}"}


# ── Fixture-based auth helpers (TD-007) ────────────────────────────────

_AUTH_USER_PASSWORD = "AuthTest123!"


@pytest_asyncio.fixture
async def auth_user(test_engine: AsyncEngine) -> dict[str, Any]:
    """Create a fully-seeded auth test user with Project Owner role.

    Uses its own isolated session to avoid pool races.
    Uses explicit try/finally instead of yield-inside-async-with to
    prevent event loop mismatch (RuntimeError: Task got Future attached
    to a different loop).

    Returns dict with id, email, password (plaintext for login), display_name.
    Cleans up after itself via fixture teardown.
    """
    import uuid as _uuid
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from sqlalchemy import select

    email = f"auth-test-{_uuid.uuid4().hex[:8]}@scaffold-test.dev"
    password = _AUTH_USER_PASSWORD

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    user_data: dict[str, Any] = {}
    user_id: Any = None

    try:
        async with factory() as session:
            # Create user with real argon2id hash
            user = User(
                email=email,
                password_hash=hash_password(password),
                display_name=f"Auth Test {email[:12]}",
                is_active=True,
                is_superuser=False,
            )
            session.add(user)
            await session.flush()

            # Look up Project Owner role
            stmt = select(Role).where(Role.name == "Project Owner")
            result = await session.execute(stmt)
            role = result.scalars().first()

            if role:
                user_role = UserRole(user_id=user.id, role_id=role.id)
                session.add(user_role)

            await session.commit()
            await session.refresh(user)

            user_data = {
                "id": user.id,
                "email": email,
                "password": password,
                "display_name": user.display_name,
            }
            user_id = user.id

        yield user_data
    finally:
        if user_id is not None:
            async with factory() as session:
                from sqlalchemy import select as sqla_select
                stmt = sqla_select(User).where(User.id == user_id)
                result = await session.execute(stmt)
                u = result.scalars().first()
                if u:
                    await session.delete(u)
                    await session.commit()


@pytest_asyncio.fixture
async def auth_headers_fixture(
    test_engine: AsyncEngine,
    auth_user: dict[str, Any],
) -> dict[str, str]:
    """Return Authorization header dict for the auth_user.

    Uses its own isolated session (from test_engine) to avoid pool races.
    """
    from app.auth.jwt import create_access_token
    from app.models.admin import User, UserRole
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    user_id = auth_user["id"]

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with factory() as session:
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(joinedload(User.user_roles).joinedload(UserRole.role))
        )
        result = await session.execute(stmt)
        user = result.unique().scalars().first()

        role_names: list[str] = []
        if user:
            role_names = [ur.role.name for ur in user.user_roles if ur.role]

        token = create_access_token(
            user_id=str(user_id),
            role_names=role_names,
        )
        return {"Authorization": f"Bearer {token}"}


async def get_auth_client(
    test_engine: AsyncEngine,
    token_headers: dict[str, str] | None = None,
) -> AsyncClient:
    """Create an httpx AsyncClient with optional auth headers.

    Usage:
        client = await get_auth_client(test_engine, token_headers)
    """
    from app.core import database as db_module
    from main import create_application

    original_engine = db_module._engine
    db_module._engine = test_engine

    original_get_db = db_module.get_db

    async def _patched_get_db() -> AsyncIterator[AsyncSession]:
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    db_module.get_db = _patched_get_db

    app = create_application()

    headers: dict[str, str] = {}
    if token_headers:
        headers.update(token_headers)

    client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
    )

    # Store originals for potential restore (not needed for test scope)
    return client
