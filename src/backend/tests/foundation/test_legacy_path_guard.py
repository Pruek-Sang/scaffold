"""Legacy path guard — verify the active design-run code path
uses compile_runtime_house_spec() and does NOT fall through to
the legacy _build_house_spec() with hardcoded defaults.

The legacy _build_house_spec() at app.services.design_runs has
hardcoded orientation: "south" and land_area_sqw: 80.0. The active
execute_design_run() path calls compile_runtime_house_spec() from
app.services.runtime_spec instead. This test guards against regression.
"""

from __future__ import annotations

import inspect

import pytest


pytestmark = [
    pytest.mark.current,
    pytest.mark.golden_fast,
]


def test_legacy_build_house_spec_still_exists() -> None:
    """Legacy function must still exist for backwards-compat awareness."""
    from app.services import design_runs

    assert hasattr(design_runs, "_build_house_spec"), (
        "Legacy _build_house_spec function must exist "
        "(backwards compat awareness)"
    )


def test_compile_runtime_house_spec_exists() -> None:
    """The active code path uses compile_runtime_house_spec."""
    from app.services import runtime_spec

    assert hasattr(runtime_spec, "compile_runtime_house_spec"), (
        "compile_runtime_house_spec must exist as the active path"
    )


def test_legacy_function_contains_hardcoded_defaults() -> None:
    """Verify the legacy function still has the known hardcoded defaults.

    This confirms we know what we're guarding against.
    """
    from app.services.design_runs import _build_house_spec

    source = inspect.getsource(_build_house_spec)
    assert '"south"' in source, (
        "Legacy _build_house_spec must still have hardcoded 'south' orientation"
    )
    assert "land_area_sqw" in source, (
        "Legacy _build_house_spec must still reference land_area_sqw"
    )


def test_execute_design_run_imports_runtime_spec_not_legacy() -> None:
    """Verify execute_design_run() imports compile_runtime_house_spec.

    The active code path must use the runtime spec adapter, not the
    legacy _build_house_spec with hardcoded defaults.
    """
    from app.services import design_runs

    source = inspect.getsource(design_runs.execute_design_run)

    # Must import and call compile_runtime_house_spec
    assert "compile_runtime_house_spec" in source, (
        "execute_design_run must reference compile_runtime_house_spec"
    )

    # Must NOT call _build_house_spec (no fallback to legacy path)
    assert "_build_house_spec" not in source, (
        "execute_design_run must NOT fall through to _build_house_spec; "
        "uses compile_runtime_house_spec instead"
    )


def test_hardcoded_orientation_is_south_land_is_80() -> None:
    """Confirm the exact values in the legacy defaults that we guard against."""
    from app.services.design_runs import _build_house_spec

    source = inspect.getsource(_build_house_spec)
    assert '"south"' in source, "Legacy orientation default is 'south'"
    assert "80.0" in source, "Legacy land_area_sqw default is 80.0"
