"""Independent distance, grade and evidence controls for the WCS pipe study."""
from copy import deepcopy
import math

import pytest
from shapely.geometry import Polygon

from app.services.bim_lapin.axis_distances import prism_distance, segment_distance
from app.services.bim_lapin.pilot_pipe_study import (
    _bands,
    _floor_design,
    _gravity,
    _pipes_in_proximity,
    _station,
)
from app.services.bim_lapin.pipe_axis_review import _Prism, _intersection
from tests.helpers.rf05_readback import assert_coplanar_band_targets, coplanar_band_conflicts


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


def test_station_projection_types_zero_length_and_real_zero_z():
    a, b = (0.0, 0.0, 0.0), (4.0, 0.0, 0.0)
    mid = _station(a, b, (2.0, 0.0, 0.0), 4.0)
    rev = _station(b, a, (1.0, 0.0, 0.0), 4.0)
    outside = _station(a, b, (-1.0, 3.0, 0.0), 4.0)
    diag = _station((1.0, 2.0, 0.0), (4.0, 6.0, 0.0), (2.5, 4.0, 3.0), 5.0)
    assert all(type(val) is float for val in (mid, rev, outside, diag))
    assert mid == pytest.approx(0.5)
    assert rev == pytest.approx(0.75)
    assert outside == pytest.approx(-0.25)
    assert diag == pytest.approx(0.5)
    for bad_length in (0.0, -1.0, math.nan, math.inf):
        with pytest.raises(ValueError, match="positive"):
            _station(a, b, a, bad_length)

    # Zero-length leg touching the interior of another pipe must not divide by zero.
    zero_leg = dict(id="Z", system="vent", dn_mm=50, points=[(2.0, 0.0, 1.0), (2.0, 0.0, 1.0)])
    span = dict(id="R", system="supply", dn_mm=20, points=[(0.0, 0.0, 1.0), (4.0, 0.0, 1.0)])
    zero_res = _pipes_in_proximity([zero_leg, span])
    assert zero_res["tested_leg_pairs"] == 1 and zero_res["missing_leg_pairs"] == 0
    zero_hit, = zero_res["nominal_candidates"]
    assert not zero_hit["shared_endpoint"] and zero_hit["axis_gap_m"] == pytest.approx(0.0)
    assert zero_hit["witnesses_m"] == [pytest.approx((2.0, 0.0, 1.0)), pytest.approx((2.0, 0.0, 1.0))]

    # Valid Z = 0.0 must be evaluated normally and never confused with missing Z.
    p_zero_a = dict(id="A", system="vent", dn_mm=50, points=[(0.0, 0.0, 0.0), (4.0, 0.0, 0.0)])
    p_zero_b = dict(id="B", system="supply", dn_mm=20, points=[(3.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
    real_zero = _pipes_in_proximity([p_zero_a, p_zero_b])
    assert real_zero["tested_leg_pairs"] == 1 and real_zero["missing_leg_pairs"] == 0
    hit_zero, = real_zero["nominal_candidates"]
    assert not hit_zero["shared_endpoint"] and hit_zero["axis_gap_m"] == pytest.approx(0.0)
    assert hit_zero["witnesses_m"] == [pytest.approx((2.0, 0.0, 0.0)), pytest.approx((2.0, 0.0, 0.0))]

    # Missing Z at one endpoint must stay missing and never substitute 0.0 or mutate input.
    missing_z = dict(id="M", system="vent", dn_mm=50, points=[(0.0, 0.0, 0.0), (4.0, 0.0, None)])
    original = deepcopy(missing_z)
    res_missing = _pipes_in_proximity([missing_z, p_zero_b])
    assert res_missing["tested_leg_pairs"] == 0 and res_missing["missing_leg_pairs"] == 1
    assert res_missing["nominal_candidates"] == []
    assert missing_z == original


def test_proximity_separates_partial_reversed_overlap_parallel_and_endpoint_plus_crossing():
    base = dict(id="A", system="vent", dn_mm=50, points=[(0.0, 0.0, 1.0), (4.0, 0.0, 1.0)])
    reversed_partial = dict(id="B", system="supply", dn_mm=20, points=[(3.0, 0.0, 1.0), (1.0, 0.0, 1.0)])
    for ordered in ([base, reversed_partial], [reversed_partial, base]):
        hit, = _pipes_in_proximity(ordered)["nominal_candidates"]
        assert not hit["shared_endpoint"]
        assert hit["axis_gap_m"] == pytest.approx(0.0)
        assert hit["status"] == "REVIEW_CONNECTION_OR_CONFLICT"
        assert hit["witnesses_m"] == [pytest.approx((2.0, 0.0, 1.0)), pytest.approx((2.0, 0.0, 1.0))]

    # Endpoint-only continuation (both bent and collinear) stays shared_endpoint=True.
    bent_end = dict(id="T", system="supply", dn_mm=20, points=[(4.0, 0.0, 1.0), (4.0, 2.0, 1.0)])
    collinear_end = dict(id="C", system="supply", dn_mm=20, points=[(4.0, 0.0, 1.0), (6.0, 0.0, 1.0)])
    for other in (bent_end, collinear_end):
        for ordered in ([base, other], [other, base]):
            hit, = _pipes_in_proximity(ordered)["nominal_candidates"]
            assert hit["shared_endpoint"] is True
            assert hit["axis_gap_m"] == pytest.approx(0.0)
            assert hit["status"] == "REVIEW_CONNECTION_OR_CONFLICT"
            assert hit["witnesses_m"] == [pytest.approx((4.0, 0.0, 1.0)), pytest.approx((4.0, 0.0, 1.0))]

    # Shared endpoint PLUS a second interior crossing must report the interior crossing in either order.
    loop = dict(
        id="L",
        system="supply",
        dn_mm=20,
        points=[(4.0, 0.0, 1.0), (4.0, 2.0, 1.0), (2.0, 2.0, 1.0), (2.0, -1.0, 1.0)],
    )
    for ordered, expected_legs in (([base, loop], [0, 2]), ([loop, base], [2, 0])):
        hit, = _pipes_in_proximity(ordered)["nominal_candidates"]
        assert not hit["shared_endpoint"]
        assert hit["legs"] == expected_legs
        assert hit["axis_gap_m"] == pytest.approx(0.0)
        assert hit["witnesses_m"] == [pytest.approx((2.0, 0.0, 1.0)), pytest.approx((2.0, 0.0, 1.0))]

    # Same XY footprint separated in Z (1 m > 0.035 m nominal radius sum) is not a contact.
    elevated = dict(id="H", system="supply", dn_mm=20, points=[(0.0, 0.0, 2.0), (4.0, 0.0, 2.0)])
    separated = _pipes_in_proximity([base, elevated])
    assert separated["tested_leg_pairs"] == 1 and separated["missing_leg_pairs"] == 0
    assert separated["nominal_candidates"] == []
    assert segment_distance((0.0, 0.0, 1.0), (4.0, 0.0, 1.0), (0.0, 0.0, 2.0), (4.0, 0.0, 2.0))[0] == pytest.approx(1.0)

    # Parallel axes separated by less than the nominal radius sum remain interior nominal candidates.
    near_parallel = dict(id="N", system="supply", dn_mm=20, points=[(0.0, 0.0, 1.02), (4.0, 0.0, 1.02)])
    near_hit, = _pipes_in_proximity([base, near_parallel])["nominal_candidates"]
    assert not near_hit["shared_endpoint"]
    assert near_hit["axis_gap_m"] == pytest.approx(0.02)
    assert near_hit["witnesses_m"][0][2] == pytest.approx(1.0)
    assert near_hit["witnesses_m"][1][2] == pytest.approx(1.02)


def _hip_floor2_coplanar_axes(*, mirror: bool, z: float) -> list[dict]:
    def pts(xy_list: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
        return [(14.5 - x if mirror else x, y, z) for x, y in xy_list]

    return [
        dict(id="SUPPLY-06", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=pts([(5.235, 13.475), (5.125, 13.475), (5.125, 13.375), (4.125, 13.375)])),
        dict(id="SUPPLY-07", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=pts([(5.235, 13.475), (5.125, 13.475), (5.125, 13.309), (2.985, 13.309)])),
        dict(id="SUPPLY-08", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=pts([(5.235, 13.475), (5.125, 13.475), (5.125, 12.253), (4.545, 12.253)])),
        dict(id="SUPPLY-10", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=pts([(5.235, 13.475), (6.661, 13.475), (6.661, 13.197), (7.817, 13.197)])),
        dict(id="VENT-06", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(4.125, 13.375), (2.275, 13.375), (2.275, 13.325), (2.235, 13.325)])),
        dict(id="VENT-07", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(2.985, 13.309), (2.275, 13.309), (2.275, 13.325), (2.235, 13.325)])),
        dict(id="VENT-08", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(4.545, 12.253), (2.275, 12.253), (2.275, 13.325), (2.235, 13.325)])),
        dict(id="VENT-10", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(7.817, 13.197), (6.661, 13.197), (6.661, 13.325), (2.235, 13.325)])),
        dict(id="VENT-12", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(7.675, 11.775), (6.661, 11.775), (6.661, 13.325), (2.235, 13.325)])),
        dict(id="VENT-ROOF-OFFSET", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=pts([(2.235, 13.325), (3.700, 13.325), (3.700, 12.825)])),
    ]


def test_hip_upper_band_readback_matches_both_hands_and_pair_order():
    z = 5.0345
    band = dict(stacked_fit=False, reason="no_two_lane_band", free_band_m=-0.001, vent=z, supply=z)
    for mirror, expected_x in ((False, (5.125, 6.661, 3.700)), (True, (9.375, 7.839, 10.800))):
        axes = _hip_floor2_coplanar_axes(mirror=mirror, z=z)
        expected_targets = [
            (("SUPPLY-07", "supply"), ("VENT-10", "vent"), (1, 2), (expected_x[0], 13.325, z)),
            (("SUPPLY-10", "supply"), ("VENT-12", "vent"), (1, 1), (expected_x[1], 13.261, z)),
            (("SUPPLY-07", "supply"), ("VENT-ROOF-OFFSET", "vent"), (2, 1), (expected_x[2], 13.309, z)),
        ]
        shared_pairs = (
            (("SUPPLY-06", "supply"), ("VENT-06", "vent")),
            (("SUPPLY-07", "supply"), ("VENT-07", "vent")),
            (("SUPPLY-08", "supply"), ("VENT-08", "vent")),
        )
        for ordered_axes in (axes, list(reversed(axes))):
            study = {"axes": ordered_axes, "pipe_pairs": _pipes_in_proximity(ordered_axes)}
            conflicts = assert_coplanar_band_targets(
                study, "F2", band, expected_targets, shared_endpoint_pairs=shared_pairs,
            )
            assert len(conflicts) > 0
            assert all(not pair["shared_endpoint"] for pair in conflicts)
            reversed_targets = [
                (second_spec, first_spec, (legs[1], legs[0]), xyz)
                for first_spec, second_spec, legs, xyz in expected_targets
            ]
            assert_coplanar_band_targets(
                study, "F2", band, reversed_targets, shared_endpoint_pairs=shared_pairs,
            )


def test_hip_upper_band_readback_rejects_distractors_when_target_removed():
    z = 5.0345
    band = dict(stacked_fit=False, reason="no_two_lane_band", free_band_m=-0.001, vent=z, supply=z)
    # Remove all Floor-2 vent/supply interior conflicts while keeping non-target distractors
    # that still have shared_endpoint=False (lower floor, same-system, cross-storey riser, shared-end only).
    distractor_axes = [
        # Lower-floor vent x supply crossing (wrong floor).
        dict(id="SUPPLY-F1", floor_id="F1", system="supply", dn_mm=20, cross_storey=False,
             points=[(0.0, 1.0, 2.5), (4.0, 1.0, 2.5)]),
        dict(id="VENT-F1", floor_id="F1", system="vent", dn_mm=50, cross_storey=False,
             points=[(2.0, 0.0, 2.5), (2.0, 2.0, 2.5)]),
        # Upper-floor same-system supply x supply overlap (wrong system pair).
        dict(id="SUPPLY-06", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=[(5.235, 13.475, z), (5.125, 13.475, z), (5.125, 13.375, z), (4.125, 13.375, z)]),
        dict(id="SUPPLY-DUP", floor_id="F2", system="supply", dn_mm=20, cross_storey=False,
             points=[(5.235, 13.475, z), (5.125, 13.475, z), (5.125, 13.400, z)]),
        # Upper-floor same-system vent x vent overlap (wrong system pair) + shared endpoint with SUPPLY-06.
        dict(id="VENT-06", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=[(4.125, 13.375, z), (2.275, 13.375, z), (2.275, 13.325, z), (2.235, 13.325, z)]),
        dict(id="VENT-DUP", floor_id="F2", system="vent", dn_mm=50, cross_storey=False,
             points=[(3.500, 13.375, z), (2.275, 13.375, z)]),
        # Cross-storey vertical riser touching SUPPLY-06 interior (cross_storey must be excluded).
        dict(id="VENT-RISER-01", floor_id="F2", system="vent", dn_mm=50, cross_storey=True,
             points=[(4.600, 13.375, 2.5), (4.600, 13.375, 5.5)]),
    ]
    study = {"axes": distractor_axes, "pipe_pairs": _pipes_in_proximity(distractor_axes)}
    # Distractors produce non-endpoint candidates across the scene (which fooled the old any() check).
    assert any(not pair["shared_endpoint"] for pair in study["pipe_pairs"]["nominal_candidates"])
    assert coplanar_band_conflicts(study, "F2", band) == []
    with pytest.raises(AssertionError):
        assert_coplanar_band_targets(
            study,
            "F2",
            band,
            [(("SUPPLY-07", "supply"), ("VENT-10", "vent"), (1, 2), (5.125, 13.325, z))],
        )

    # Swapping system on SUPPLY-07 <-> VENT-10 while keeping identical IDs, floor, legs,
    # and coordinates still satisfies {vent, supply} as a set, so per-pipe binding must reject it.
    for mirror, expected_x in ((False, 5.125), (True, 9.375)):
        swapped_axes = _hip_floor2_coplanar_axes(mirror=mirror, z=z)
        for ax in swapped_axes:
            if ax["id"] == "SUPPLY-07":
                ax["system"] = "vent"
            elif ax["id"] == "VENT-10":
                ax["system"] = "supply"
        swapped_study = {"axes": swapped_axes, "pipe_pairs": _pipes_in_proximity(swapped_axes)}
        assert any(
            frozenset(p["pipe_ids"]) == frozenset(("SUPPLY-07", "VENT-10"))
            for p in coplanar_band_conflicts(swapped_study, "F2", band)
        )
        with pytest.raises(AssertionError):
            assert_coplanar_band_targets(
                swapped_study,
                "F2",
                band,
                [(("SUPPLY-07", "supply"), ("VENT-10", "vent"), (1, 2), (expected_x, 13.325, z))],
            )

    # Swapping system on a shared-endpoint pair (SUPPLY-06 <-> VENT-06) must also fail.
    swapped_shared_axes = _hip_floor2_coplanar_axes(mirror=False, z=z)
    for ax in swapped_shared_axes:
        if ax["id"] == "SUPPLY-06":
            ax["system"] = "vent"
        elif ax["id"] == "VENT-06":
            ax["system"] = "supply"
    swapped_shared_study = {
        "axes": swapped_shared_axes,
        "pipe_pairs": _pipes_in_proximity(swapped_shared_axes),
    }
    with pytest.raises(AssertionError):
        assert_coplanar_band_targets(
            swapped_shared_study,
            "F2",
            band,
            [(("SUPPLY-07", "supply"), ("VENT-10", "vent"), (1, 2), (5.125, 13.325, z))],
            shared_endpoint_pairs=((("SUPPLY-06", "supply"), ("VENT-06", "vent")),),
        )

    # Corrupted leg index, wrong witness Z, or endpoint-only pair marked shared_endpoint=False must fail.
    hip_axes = _hip_floor2_coplanar_axes(mirror=False, z=z)
    valid_study = {"axes": hip_axes, "pipe_pairs": _pipes_in_proximity(hip_axes)}

    bad_legs = deepcopy(valid_study)
    target = next(
        p for p in bad_legs["pipe_pairs"]["nominal_candidates"]
        if frozenset(p["pipe_ids"]) == frozenset(("SUPPLY-07", "VENT-10"))
    )
    target["legs"] = [target["legs"][1], target["legs"][0]]
    with pytest.raises(AssertionError):
        coplanar_band_conflicts(bad_legs, "F2", band)

    bad_z = deepcopy(valid_study)
    target_z = next(
        p for p in bad_z["pipe_pairs"]["nominal_candidates"]
        if frozenset(p["pipe_ids"]) == frozenset(("SUPPLY-07", "VENT-10"))
    )
    target_z["witnesses_m"] = [(5.125, 13.325, z - 0.1), (5.125, 13.325, z - 0.1)]
    with pytest.raises(AssertionError):
        coplanar_band_conflicts(bad_z, "F2", band)

    bad_shared = deepcopy(valid_study)
    shared = next(
        p for p in bad_shared["pipe_pairs"]["nominal_candidates"]
        if frozenset(p["pipe_ids"]) == frozenset(("SUPPLY-06", "VENT-06"))
    )
    shared["shared_endpoint"] = False
    with pytest.raises(AssertionError):
        coplanar_band_conflicts(bad_shared, "F2", band)
