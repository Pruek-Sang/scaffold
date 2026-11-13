"""Direct frozen stair source and numeric protocol preservation checks."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.services.stair_surface_source import StairSurfaceError, _number, validate_stair_surfaces


@pytest.fixture
def actual_frozen_stair_source():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(body).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    architecture = json.loads(body)["runtime_snapshot"]["architecture_geometry"]
    shaft = deepcopy(architecture["ancillary_geometry"]["stair_shafts"][0])
    for dimension in ("x", "y", "width", "length"):
        shaft[dimension + "_mm"] = shaft[dimension + "_m"] * 1000.
    levels = {row["floor_number"]: row["level_z_m"] * 1000. for row in architecture["floors"]}
    return shaft, levels


def test_actual_frozen_stair_source_remains_identical_after_validation(actual_frozen_stair_source):
    shaft, levels = actual_frozen_stair_source
    before = deepcopy(shaft)
    result = validate_stair_surfaces(shaft, bottom_level_mm=levels[shaft["bottom_floor_number"]],
                                     top_level_mm=levels[shaft["top_floor_number"]])
    assert result is shaft["properties"]["stair_geometry"]
    assert shaft == before
    assert result["top_level_mm"] - result["bottom_level_mm"] == 3000.
    assert result["riser_count"] * result["rise_mm"] == pytest.approx(3000., abs=.001)


@pytest.mark.parametrize("missing", ("bottom", "top", "both"))
def test_actual_stair_missing_served_floor_level_is_source_error_not_type_error(actual_frozen_stair_source, missing):
    shaft, levels = actual_frozen_stair_source
    before = deepcopy(shaft)
    bottom = levels[shaft["bottom_floor_number"]] if missing == "top" else None
    top = levels[shaft["top_floor_number"]] if missing == "bottom" else None
    with pytest.raises(StairSurfaceError, match="levels: surface levels differ from served source floors"):
        validate_stair_surfaces(shaft, bottom_level_mm=bottom, top_level_mm=top)
    assert shaft == before


@pytest.mark.parametrize("value", [1, 1., "1", b"1", bytearray(b"1"), memoryview(b"1"), Decimal("1"), Fraction(1)])
def test_numeric_protocols_keep_exact_coordinate_value(value):
    assert _number(value, "actual.coordinate") == 1.
