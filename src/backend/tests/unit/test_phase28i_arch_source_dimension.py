"""Actual retained opening spans: no mocked renderer or calculation."""
from copy import deepcopy
import math

import pytest

from app.services.generators.architectural_plan_geometry import opening_endpoints
from app.services.generators.base import DXFFloorInput
from tests.helpers.report_sanitary_cad import retained_sanitary_input


def actual_span():
    composition = retained_sanitary_input()["model"]["composition"]
    for payload in composition["floors"]:
        floor = DXFFloorInput.from_dict(payload)
        hosts = {str(row["id"]): row for row in floor.wall_segments}
        for opening in floor.openings:
            wall = hosts.get(str(opening.get("host_wall_segment_id")))
            if wall is not None:
                return deepcopy(wall), deepcopy(opening)
    pytest.fail("Retained real source has no hosted opening")


def test_actual_opening_source_start_width_and_coordinates_remain_exact():
    wall, opening = actual_span()
    before = deepcopy((wall, opening))
    first, second = opening_endpoints(wall, opening)
    start = float(wall["start_x_mm"]), float(wall["start_y_mm"])
    end = float(wall["end_x_mm"]), float(wall["end_y_mm"])
    length = math.dist(start, end)
    unit = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    offset, width = float(opening["position_along_wall_mm"]), float(opening["width_mm"])
    assert first == pytest.approx((start[0] + unit[0] * offset, start[1] + unit[1] * offset), abs=1e-9)
    assert second == pytest.approx((start[0] + unit[0] * (offset + width), start[1] + unit[1] * (offset + width)), abs=1e-9)
    assert math.dist(first, second) == pytest.approx(width, abs=1e-9)
    assert (wall, opening) == before


@pytest.mark.parametrize("field", ["start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm",
                                   "position_along_wall_mm", "width_mm"])
def test_actual_opening_missing_dimension_never_becomes_zero_or_partial_span(field):
    wall, opening = actual_span()
    target = opening if field in {"position_along_wall_mm", "width_mm"} else wall
    target[field] = None
    before = deepcopy((wall, opening))
    with pytest.raises(ValueError, match=f"Opening {opening['id']} has invalid host span:"):
        opening_endpoints(wall, opening)
    assert (wall, opening) == before
