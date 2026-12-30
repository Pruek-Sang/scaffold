"""SW-03 stays clear of the kitchen on the way from the tank to the pump."""
import math
from itertools import pairwise
from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box

from tests.unit.test_sanitary_site_works import _source
from app.services.sanitary_site_works import SiteInputMissing, _Lot, _Site, design_site_works



def _site():
    site = object.__new__(_Site)
    site.lot = _Lot([{"vertex_order": i, "x_m": x, "y_m": y, "properties": {"is_road_frontage": i == 0}}
                     for i, (x, y) in enumerate(((0, 0), (16, 0), (16, 16), (0, 16)))])
    site.floor, site.wide, site.storey = 0.5, 1, {"id": "ground"}
    site.scene = {}
    site.router = SimpleNamespace(blocked_by=lambda *_: None)
    return site


def test_sw03_goes_around_a_kitchen_corner_and_keeps_both_connections():
    site = _site()
    # Measured endpoints of the reported MUJI segment. A synthetic corner cuts the old diagonal.
    outlet, pump = (9.805, 11.940, 0.65), (8.575, 13.825)
    site.walls = box(4, 5, 9.6, 13.5)
    assert LineString([outlet[:2], pump]).crosses(site.walls)
    points = site._suction_route(outlet, (10.12, 11.46), pump, 0.016, {"pipes": [], "nodes": []})
    assert points == [outlet, (9.805, 13.825, 0.65), (*pump, 0.65)]
    assert LineString(points).distance(site.walls) >= 0.026
    assert sum(math.dist(a, b) for a, b in pairwise(points)) == pytest.approx(3.115)


@pytest.mark.parametrize("hand", ["drawn", "mirrored"])
def test_suction_reaches_pump_at_level_from_tank_skin_and_is_measured(hand):
    source = _source(hand)
    works = design_site_works(*source)
    assert not works["missing"], works["missing"]
    nodes = {row["id"]: row for row in works["nodes"]}
    pipes = {row["id"]: row for row in works["pipes"]}
    line = pipes["SW-03"]
    tank, pump = nodes["WT-01"], nodes["PU-01"]
    assert (line["from"], line["to"], line["slope"]) == ("WT-01", "PU-01", None)
    points = line["points"]
    assert math.dist(points[0][:2], (tank["x_m"], tank["y_m"])) == pytest.approx(tank["diameter_m"] / 2, abs=0.0002)
    assert points[-1] == [pump["x_m"], pump["y_m"], pump["level_m"]]
    assert all(p[2] == pump["level_m"] for p in points)
    assert all((a[0] == b[0]) != (a[1] == b[1]) for a, b in pairwise(points))
    assert line["length_m"] == pytest.approx(sum(math.dist(a, b) for a, b in pairwise(points)), abs=0.00051)
    assert (pipes["SW-02"]["from"], pipes["SW-02"]["to"]) == ("WM-01", "WT-01")
    assert pipes["SW-04"]["points"][0] == [pump["x_m"], pump["y_m"], pump["level_out_m"]]


def test_suction_never_falls_back_to_a_diagonal_when_the_router_rejects_all_paths():
    site = _site()
    site.walls = box(4, 5, 9.6, 13.5)
    site.router = SimpleNamespace(blocked_by=lambda *_: "column")
    with pytest.raises(SiteInputMissing, match="SW-03"):
        site._suction_route((9.805, 11.94, 0.65), (10.12, 11.46), (8.575, 13.825), 0.016, {"pipes": [], "nodes": []})
