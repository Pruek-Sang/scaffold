"""Canonical source points cannot split topology because of float-cell ties."""
from decimal import Decimal, ROUND_HALF_EVEN
import math

import pytest

from app.services.generators.sanitary_route_model import _route_vertex


@pytest.mark.parametrize("value", [3.075, 2.075, 2.325, 4.725])
def test_same_source_coordinate_has_one_floor_aware_connectivity_identity(value):
    expected = int((Decimal(str(value))/Decimal("0.05")).to_integral_value(rounding=ROUND_HALF_EVEN))
    before, after = math.nextafter(value, -math.inf), math.nextafter(value, math.inf)
    keys = [_route_vertex(1, (x, y)) for x, y in ((value, value), (before, after), (after, before))]
    assert keys == [(1, expected, expected)]*3, "PIPE_SAME_SOURCE_POINT_SPLIT_AT_FLOAT_GRID_TIE"
    assert _route_vertex(2, (value, value)) == (2, expected, expected)
    assert _route_vertex(1, (value+.1, value)) != keys[0], "PIPE_TRUE_SEPARATION_MUST_NOT_BE_HIDDEN"
