"""
Local conftest for calculator tests (pure stateless unit tests).

Overrides the project-global conftest which requires a live database.
Calculator tests need NO database — they are pure function tests.

This file disables autouse fixtures from tests/conftest.py by
overriding them with no-op versions.
"""

from __future__ import annotations

import pytest


# Override the session-scoped autouse fixture that triggers model loading.
# The global conftest's seed_roles tries to import models which requires a
# live database and migrates schema. Calculator tests don't need this.


@pytest.fixture(scope="session", autouse=True)
def seed_roles() -> None:
    """No-op override: calculator tests don't need database roles."""
    return None
