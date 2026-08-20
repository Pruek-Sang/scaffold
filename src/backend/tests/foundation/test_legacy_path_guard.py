"""Guard the single source-driven design-run compilation path."""

from __future__ import annotations

import inspect

import pytest


pytestmark = [
    pytest.mark.current,
    pytest.mark.golden_fast,
]


def test_legacy_build_house_spec_is_removed() -> None:
    """Hardcoded fallback compilation must not return to runtime code."""
    from app.services import design_runs

    assert not hasattr(design_runs, "_build_house_spec"), (
        "Legacy _build_house_spec must stay removed; all design runs compile "
        "through compile_runtime_house_spec"
    )


def test_compile_runtime_house_spec_exists() -> None:
    """The active code path uses compile_runtime_house_spec."""
    from app.services import runtime_spec

    assert hasattr(runtime_spec, "compile_runtime_house_spec"), (
        "compile_runtime_house_spec must exist as the active path"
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
