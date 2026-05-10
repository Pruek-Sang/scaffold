"""
Unit test conftest — overrides session-scoped DB fixtures.

Unit tests in this directory do NOT require database access.
The parent conftest.py has `seed_roles` (scope="session", autouse=True)
which depends on `test_engine` (a DB connection).  This conftest overrides
those fixtures with no-ops so that unit tests can run without a database.

The parent conftest's `_reset_rate_limiter` (autouse=True, function-scope)
is harmless — it only clears an in-memory dict — so we let it propagate.
"""

from __future__ import annotations

from typing import Any, AsyncIterator

import pytest_asyncio


@pytest_asyncio.fixture(scope="session", autouse=True)
async def seed_roles() -> AsyncIterator[list[dict[str, Any]]]:
    """No-op override — unit tests do not seed roles."""
    yield []
