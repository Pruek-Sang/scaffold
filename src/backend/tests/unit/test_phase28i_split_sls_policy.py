"""Explicit physical SLS policy; legacy saved search remains unchanged."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_framing_search import (
    PHYSICAL_SPLIT_SLS,
    _member_screen,
)
from tests.unit.test_phase28i_split_serviceability import screen_fixture


@pytest.mark.parametrize(("local_mm", "absolute_mm", "expected", "ratio"), [
    (0., 12., "within_declared_member_bounds", .24),
    (6., 12., "rejected", 1.2),
    (0., 60., "rejected", 1.2),
    (5., 50., "within_declared_member_bounds", 1.),
    (5.00001, 50., "rejected", 1.000002),
])
def test_split_uses_distinct_limits_and_preserves_legacy(local_mm, absolute_mm, expected, ratio):
    report, declaration = screen_fixture()
    physical = report["multiport_reanalysis"]
    row = physical["members"][0]["combinations"]["G"]
    row["local_dx_range_m"] = [absolute_mm/1000.]*2
    row["relative_deflection_diagnostics"] = {"body_span_m": .5,
        "transverse_upper_bound_m": local_mm/1000.}
    physical["serviceability_diagnostics"] = {"cases":{"G":{"supports":{},"outboard_ports":{}}}}
    physical["thai_2567_serviceability"] = {"wind_increment_screen":{}}
    original = deepcopy(declaration)
    legacy = _member_screen({"roof":report}, declaration)
    declaration["serviceability"]["evaluation"] = PHYSICAL_SPLIT_SLS
    trial = _member_screen({"roof":report}, declaration)
    assert trial["status"] == expected
    assert trial["displacement_control"]["utilization"] == pytest.approx(ratio)
    assert trial["displacement_control_model"] == PHYSICAL_SPLIT_SLS
    assert not trial["split_serviceability_diagnostics"]["roof"]["capacity_approval"]
    assert _member_screen({"roof":report}, original) == legacy


def test_split_missing_current_physical_diagnostics_never_passes():
    report, declaration = screen_fixture()
    declaration["serviceability"]["evaluation"] = PHYSICAL_SPLIT_SLS
    with pytest.raises(ValueError, match="complete V4 physical displacement diagnostics"):
        _member_screen({"roof": report}, declaration)


def test_split_rejects_legacy_search_declaration():
    from app.services.calculators.roof_framing_search import validate_search_declaration

    _, declaration = screen_fixture()
    declaration["serviceability"]["evaluation"] = PHYSICAL_SPLIT_SLS
    with pytest.raises(ValueError, match="split criterion requires"):
        validate_search_declaration(declaration)
