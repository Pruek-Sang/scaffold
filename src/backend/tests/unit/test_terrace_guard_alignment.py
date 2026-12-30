"""Terrace posts and cap rails share the IFC width axis for every guard direction."""
import pytest
from shapely.geometry import LineString

from app.services.generators.terrace_projection import terrace_parts, terrace_section


@pytest.mark.parametrize("ux,uy", [(1, 0), (-1, 0), (0, 1), (0, -1)])
@pytest.mark.parametrize("reverse", [False, True])
def test_terrace_guard_centred_on_reference_and_clipped_at_cut_start(ux, uy, reverse):
    guard = {"code": "GR-03", "kind": "terrace", "floor_id": "F2", "source_id": "edge",
             "line_m": [[5. - 2 * ux, 3. - 2 * uy, 3.4], [5. + 2 * ux, 3. + 2 * uy, 3.4]],
             "height_m": .9, "post": {"side_mm": 60., "bays": 4}, "infill": {"kind": "glass"}}
    parts = terrace_parts({"architecture_geometry": {"ancillary_geometry": {"guards_v2": [guard]}}})
    assert len(parts) == 14
    assert sum(part.style == "glass" for part in parts) == 4
    start = (5000., 3000.)
    end = (5000. + uy * 1000., 3000. - ux * 1000.)
    line = LineString([end, start] if reverse else [start, end])
    cuts = sorted(polygon.bounds for _, polygon in terrace_section(parts, line))
    assert len(cuts) == 2
    lo, hi = (970., 1000.) if reverse else (0., 30.)
    assert cuts[0] == pytest.approx((lo, 3400., hi, 4240.))
    assert cuts[1] == pytest.approx((lo, 4240., hi, 4300.))
