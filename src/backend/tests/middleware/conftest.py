"""Middleware test conftest — override DB-dependent fixtures.

The root conftest.py has seed_roles with autouse=True which tries to
connect to a PostgreSQL database. Middleware unit tests (rate_limit)
do NOT need a database, so we override with a no-op.
"""

from __future__ import annotations

from typing import Any
from collections.abc import AsyncIterator

import pytest


@pytest.fixture(scope="session", autouse=True)
async def seed_roles() -> AsyncIterator[list[dict[str, Any]]]:
    """No-op override — middleware tests do not need database seeding."""
    yield []
