"""RF01.07 — missing, conflicting and unverified export lineage."""

from typing import Any

import pytest

from app.services.spec_version import verified_spec_version


def test_legacy_version_uses_bound_spec_without_rewriting_history() -> None:
    legacy: dict[str, Any] = {"project": {"version": 99}}
    assert verified_spec_version(legacy, 3) == 3
    assert legacy == {"project": {"version": 99}}
    assert verified_spec_version({"version": 3}, 3) == 3


@pytest.mark.parametrize("invalid", [None, True, "3", 3.0, 0, -1])
def test_missing_or_invalid_project_version_blocks_generation(invalid: object) -> None:
    with pytest.raises(ValueError, match="cannot be verified"):
        verified_spec_version({"version": 3}, invalid)


@pytest.mark.parametrize("other", [None, True, 1, 2, "3", 3.0, 4])
def test_contradictory_snapshot_is_quarantined(other: object) -> None:
    with pytest.raises(ValueError, match="conflicts"):
        verified_spec_version({"version": other}, 3)
