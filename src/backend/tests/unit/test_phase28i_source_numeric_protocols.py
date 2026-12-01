"""Numeric transport compatibility at actual source-validation boundaries."""
from decimal import Decimal
from fractions import Fraction

import pytest

from app.services.calculators import stair_access, stair_geometry
from app.services.generators import ceiling_finish_model
from app.services.site_spec_fields import resolve_site_numeric_leaf


def read_source(reader, value):
    if reader == "stair":
        return stair_geometry._finite(value, "source_coordinate")
    if reader == "access":
        return stair_access._number(value)
    if reader == "finish":
        return ceiling_finish_model._number(value, "SOURCE_COORDINATE", "protocol-boundary")
    result = resolve_site_numeric_leaf({"site": {"plot_width_m": value}}, "plot_width_m")
    return result[1]["value"] if result is not None else None


@pytest.mark.parametrize("reader", ("stair", "access", "finish", "site"))
@pytest.mark.parametrize("value", (1, 1., "1", b"1", bytearray(b"1"), memoryview(b"1"), Decimal("1"), Fraction(1)))
def test_numeric_source_protocols_preserve_value(reader, value):
    assert read_source(reader, value) == 1.


@pytest.mark.parametrize("reader", ("stair", "access", "finish", "site"))
@pytest.mark.parametrize("value", (True, float("nan"), float("inf"), "not_numeric", 10**1000, {"x": 1}))
def test_invalid_source_never_becomes_zero_or_an_inferred_coordinate(reader, value):
    with pytest.raises(ValueError):
        read_source(reader, value)


@pytest.mark.parametrize("reader", ("stair", "access", "finish"))
def test_required_source_coordinate_cannot_be_absent(reader):
    with pytest.raises(ValueError):
        read_source(reader, None)


def test_optional_absent_site_dimension_stays_absent_not_zero():
    assert read_source("site", None) is None
