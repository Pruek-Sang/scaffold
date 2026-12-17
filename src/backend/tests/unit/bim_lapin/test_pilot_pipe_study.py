"""Independent distance, grade and evidence controls for the WCS pipe study."""
from copy import deepcopy
import math

import pytest
from shapely.geometry import Polygon

from app.services.bim_lapin.axis_distances import prism_distance, segment_distance
from app.services.bim_lapin.pilot_pipe_study import _bands, _floor_design, _gravity, _pipes_in_proximity
from app.services.bim_lapin.pipe_axis_review import _Prism, _intersection


def test_metric_witness_over_void_and_inside_vertical_face():
    slab = _Prism("slabs", "S", Polygon([(0, 0), (4, 0), (4, 4), (0, 4)],
                                        [[(1, 1), (2, 1), (2, 2), (1, 2)]]), 2.8, 3.)
    for a, b, expected in [
        ((1.5, 1.5, 1.), (1.5, 1.5, 4.), .5),
        ((4.1, 2., 2.9), (5., 3., 2.9), .1),
        ((1.5, 2.5, 3.1), (1.5, 3., 3.1), .1),
        ((1., 1., 1.), (1., 1., 4.), 0.),
        ((-1., .5, 4.), (1., .5, 3.), 0.),
    ]:
        gap, p, q = prism_distance(a, b, slab, _intersection(a, b, slab))
        assert gap == pytest.approx(expected)
        assert math.dist(p, q) == pytest.approx(expected)
        assert math.dist(p, a) + math.dist(p, b) == pytest.approx(math.dist(a, b))


def test_skew_parallel_risers_and_grade_direction():
    a, b = (0., 0., 0.), (0., 0., 3.)
    assert segment_distance(a, b, (-1., .002, 1.), (2., .002, 1.))[0] == pytest.approx(.002)
    assert segment_distance(a, b, (0., .2, 4.), (0., .2, 2.))[0] == pytest.approx(.2)
    assert segment_distance(a, b, (0., 0., 4.), (0., 0., 5.))[0] == pytest.approx(1.)
    p = dict(id="DRAIN-01", slope="1:50", points=[(0, 0, None), (3, 4, None), (3, 7, None)])
    assert _gravity(p, "toward main stack") == pytest.approx([.16, .06, 0.])
    assert _gravity(p, "toward septic/tank") is None
    p.update(id="STACK-OUT-01", slope="1:100")
    assert _gravity(p, "toward septic/tank") == pytest.approx([0., -.05, -.08])
    p["slope"] = "1:0"
    assert _gravity(p, "toward septic/tank") is None


def test_preserve_partial_axis_and_missing_direction():
    floor = dict(id="floor", elevation_m=.5, storey_height_m=3.)
    scene = dict(slabs=[dict(id="slab", floor_id="floor", z_top_m=.5, thickness_m=.15)], openings=[])
    p = dict(id="DRAIN-01", system="drain", slope="1:50", points=[(0, 0, 0.), (3, 4, None)],
             basis="plan_projection_only", status="derived_preliminary", dn_mm=50)
    original = deepcopy(p)
    frozen = _floor_design(scene, floor, [p], {}, [])
    assert frozen["trunks"]["soil"]["reason"] == "preserve_supplied_route"
    assert original == p
    p["points"][0] = (0, 0, None)
    missing = _floor_design(scene, floor, [p], {"DRAIN-01": {}}, [])
    assert "reason" in missing["trunks"]["soil"] and p["points"][-1][2] is None
    plan = _floor_design(scene, floor, [p], {"DRAIN-01": {"direction_label": "toward main stack"}}, [])
    assert plan["trunks"]["soil"]["xyz_m"] == pytest.approx((3, 4, .225))
    assert p["vertex_status"] == ["inferred", "inferred"]
    assert "reason" in plan["band"]


def test_shallow_band_preserves_failed_stack_and_checks_shared_run():
    scene = {"openings": [dict(floor_id="F", id="D", opening_type="door", z_bottom_m=3., height_m=2.)]}
    floor = dict(id="F", elevation_m=3., storey_height_m=3.)
    ring = Polygon([(0, 0), (2, 0), (2, 1), (0, 1)])
    beam = _Prism("roof_tie_beams", "RB", ring, 5.069, 5.369)
    pipes = [dict(id="V", system="vent", dn_mm=50), dict(id="S", system="supply", dn_mm=20)]
    band = _bands(scene, floor, pipes, [beam])
    assert band["stacked_fit"] is False and band["free_band_m"] == pytest.approx(-.001)
    assert band["vent"] == band["supply"] == pytest.approx(5.0345)
    for p in pipes:
        z = band[p["system"]]
        p["points"] = [(0., 0., z), (1., 0., z)]
    hit, = _pipes_in_proximity(pipes)["nominal_candidates"]
    assert not hit["shared_endpoint"] and hit["witnesses_m"][0][0] == pytest.approx(.5)
    pipes[1]["points"] = [(0., 0., z), (0., 1., z)]
    assert _pipes_in_proximity(pipes)["nominal_candidates"][0]["shared_endpoint"]
    low = _Prism("roof_tie_beams", "RB", ring, 5.049, 5.349)
    assert "vent" not in _bands(scene, floor, pipes, [low])
