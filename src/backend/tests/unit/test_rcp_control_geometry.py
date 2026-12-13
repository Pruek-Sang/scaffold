"""Geometry-unit variants; real engineering/API source tests live separately."""

from copy import deepcopy
import math

from ezdxf.entities import LWPolyline
from ezdxf.path import make_path
import pytest
from shapely.geometry import LineString, Point, Polygon

from app.services.generators.rcp_control_geometry import (
    DOOR_CONTROL_CLEARANCE_MM,
    control_curve_vertices,
    door_clear_control_vertices,
)


def test_door_detour_batched_graph_preserves_scalar_tie_order_and_relocation():
    # Reference vertices captured before batching the identical clearance predicates.
    ring = [(0., 0.), (4800., 0.), (4800., 3200.), (0., 3200.)]
    route = door_clear_control_vertices(
        (220., 1600.), (2400., 1600.), ring, sweeps=[Point(2400., 1600.).buffer(710.)],
        protected_symbols=[((1200. * i, 3200. * .23), 95.) for i in (1, 2, 3)], relocate_light=True,
    )
    assert route == ((220., 1600., .25), (1784., 2174., 0.))
    assert door_clear_control_vertices(
        (220., 450.), (550., 450.), [(0., 0.), (1100., 0.), (1100., 900.), (0., 900.)],
        sweeps=[Point(550., 450.).buffer(198.)], protected_symbols=[((550., 207.), 95.)], relocate_light=True,
    ) == ((220., 450., 0.), (484., 679., 0.), (679., 679., -.25), (874., 354., 0.))


@pytest.mark.parametrize("door_y,radius", [(1125, 150), (1500, 850)])
def test_door_detour_preserves_checked_arc_and_both_anchors(door_y, radius):
    ring = [(0., 0.), (4000., 0.), (4000., 3000.), (0., 3000.)]
    a, b = (500., 1500.), (3500., 1500.)
    sweep = Point(2000., door_y).buffer(radius)
    vertices = door_clear_control_vertices(a, b, ring, sweeps=[sweep], protected_symbols=[])
    assert vertices[0][:2] == a and vertices[-1][:2] == b
    assert any(bulge for _, _, bulge in vertices)
    entity = LWPolyline.new()
    entity.set_points(vertices, format="xyb")
    ink = LineString([tuple(p)[:2] for p in make_path(entity).flattening(.05)])
    assert ink.is_simple and Polygon(ring).covers(ink)
    assert ink.distance(sweep) >= DOOR_CONTROL_CLEARANCE_MM
    assert not door_clear_control_vertices(a, b, ring, sweeps=[Point(a).buffer(120)], protected_symbols=[])


@pytest.mark.parametrize("shape", ["rectangle", "concave_u"])
@pytest.mark.parametrize("turns", range(4))
def test_editable_arc_recipe_is_deterministic_and_source_contained(shape, turns):
    ring = ([(0., 0.), (4000., 0.), (4000., 4000.), (0., 4000.)] if shape == "rectangle" else
            [(0., 0.), (4000., 0.), (4000., 4000.), (3000., 4000.), (3000., 1000.),
             (1000., 1000.), (1000., 4000.), (0., 4000.)])
    a, b = ((500., 500.), (3500., 3500.)) if shape == "rectangle" else ((500., 3500.), (3500., 3500.))
    theta = turns*math.pi/2

    def rotate(point):
        return (point[0]*math.cos(theta)-point[1]*math.sin(theta)+125.5,
                point[0]*math.sin(theta)+point[1]*math.cos(theta)-87.25)

    a, b, ring = rotate(a), rotate(b), [rotate(point) for point in ring]
    before = deepcopy((a, b, ring))
    vertices = control_curve_vertices(a, b, ring)
    assert vertices == control_curve_vertices(a, b, ring)
    assert vertices == control_curve_vertices(a, b, list(reversed(ring)))
    assert vertices[0][:2] == a and vertices[-1][:2] == b
    assert all(value[2] != 0 for value in vertices[:-1]) and vertices[-1][2] == 0
    if shape == "concave_u":
        assert len(vertices) > 2, "Concave source must not be crossed by a direct chord"
    entity = LWPolyline.new()
    entity.set_points(vertices, format="xyb")
    ink = LineString([tuple(point)[:2] for point in make_path(entity).flattening(.01)])
    assert ink.is_simple and Polygon(ring).buffer(1.).covers(ink)
    assert (a, b, ring) == before


def test_symbol_clearance_uses_real_curve_not_endpoint_chord():
    a, b = (0., 2000.), (4000., 2000.)
    ring = [(0., 0.), (4000., 0.), (4000., 4000.), (0., 4000.)]
    protected = [((2000., 1500.), 120.)]
    vertices = control_curve_vertices(a, b, ring, protected_symbols=protected)
    entity = LWPolyline.new()
    entity.set_points(vertices, format="xyb")
    ink = LineString([tuple(point)[:2] for point in make_path(entity).flattening(.01)])
    assert ink.distance(Point(protected[0][0])) >= 145.


@pytest.mark.parametrize("invalid", ["same_anchor", "outside", "invalid_ring"])
def test_invalid_source_has_explicit_failure_not_straight_fallback(invalid):
    a, b = (0., 2000.), (4000., 2000.)
    ring = [(0., 0.), (4000., 0.), (4000., 4000.), (0., 4000.)]
    if invalid == "same_anchor":
        b = a
    elif invalid == "outside":
        a = (-100., 2000.)
    else:
        ring = [(0., 0.), (4000., 4000.), (4000., 0.), (0., 4000.)]
    with pytest.raises(ValueError, match="RCP_CONTROL_(CURVE_INVALID_SOURCE|ANCHOR_OUTSIDE_SOURCE_ROOM|ROOM_POLYGON_INVALID)"):
        control_curve_vertices(a, b, ring)
