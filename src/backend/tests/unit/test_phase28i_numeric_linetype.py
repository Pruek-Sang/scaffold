"""Source-phase and native quantization controls without fitted linetype phase."""
import pytest

from app.services.generators.cad_native_grid_proof import (
    _canonical_intervals, aligned_numeric_intervals,
)


def test_numeric_a_pattern_preserves_full_source_phase_after_crop():
    intervals = aligned_numeric_intervals(10., 1., 4., (1.25, -.25, .25, -.25), max_count=20)
    assert intervals == [(0., .125), (.375, 1.625), (1.875, 2.125), (2.375, 3.625), (3.875, 4.)]


def test_measured_positive_stroke_is_not_discarded_because_it_is_shorter_than_tolerance():
    intervals, duplicate = _canonical_intervals([(0., .031)], .05)
    assert intervals == [(0., .031)] and not duplicate


@pytest.mark.parametrize("expected,actual,bounds,passed,unresolved", [
    ([(0., 1.), (1.984, 2.)], [(0., 1.)], (0., 2.), True, [(1.984, 2.)]),
    ([(0., 1.), (1.948, 2.)], [(0., 1.)], (0., 2.), False, []),
    ([(0., 1.), (1.948, 2.)], [(0., 1.), (1.969, 2.)], (0., 2.), True, []),
    ([(0., 1.), (1.5, 1.516)], [(0., 1.)], (0., 2.), False, []),
    ([(0., 1.)], [(0., 1.), (1.984, 2.)], (0., 2.), False, []),
    ([(0., 1.), (1.25, 1.5)], [(0., 1.), (1.35, 1.6)], (0., 2.), False, []),
])
def test_boundary_uncertainty_never_hides_missing_resolved_or_interior_ink(expected, actual, bounds, passed, unresolved):
    from app.services.generators.cad_native_grid_proof import match_axis_intervals

    result, uncertain = match_axis_intervals(expected, actual, bounds, .05)
    assert result is passed
    assert uncertain == unresolved


@pytest.mark.parametrize("pattern", [(0., -.25), (1., 0.), (1., -.25, .25), (1., .25), (float("nan"), -.25)])
def test_unsupported_numeric_patterns_fail_closed(pattern):
    with pytest.raises(ValueError, match="unsupported"):
        aligned_numeric_intervals(100., 0., 50., pattern, max_count=200)


def test_fine_pattern_does_not_expand_beyond_actual_native_inventory():
    with pytest.raises(ValueError, match="inventory"):
        aligned_numeric_intervals(1e12, 0., 1e12, (1e-12, -1e-12), max_count=100)
