"""No-op seed_roles override for geometry metadata tests.

These tests inspect SQLAlchemy metadata only — no DB connection needed.
"""

import pytest


@pytest.fixture(autouse=True)
def seed_roles():
    """No-op override — geometry metadata tests do not require DB."""
    return None
