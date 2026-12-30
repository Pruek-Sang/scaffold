"""Outdoor units and their pipes: clearances, lengths, levels and both hands."""
from __future__ import annotations

import math
from copy import deepcopy

import pytest
from shapely.geometry import Polygon

from app.services import split_ac_layout as mech

# Room name, type, floor, and x0, y0, x1, y1 on a plan 8 m wide and 9 m deep.
PLAN = [
    ("Living", "living_room", 1, (0, 0, 8, 4)),
    ("Kitchen", "kitchen", 1, (0, 4, 4, 9)),
    ("Bath 1", "bathroom", 1, (4, 4, 6, 9)),
    ("Bed 1", "bedroom", 1, (6, 4, 8, 9)),
    ("Bed 2", "bedroom", 2, (0, 0, 8, 4)),
    ("Hall", "hallway", 2, (0, 4, 4, 9)),
    ("Bath 2", "bathroom", 2, (4, 4, 8, 9)),
]


def _house(mirror: bool = False, swap: dict[str, str] | None = None) -> dict:
    """Closed rooms on two floors, each with its own four walls as the Run stores them."""
    geometry: dict = {"floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0},
                                 {"id": "f2", "floor_number": 2, "level_z_m": 3.0}],
                      "rooms": [], "boundaries": [], "walls": [], "openings": []}
    for name, kind, floor, (x0, y0, x1, y1) in PLAN:
        if mirror:
            x0, x1 = 8 - x1, 8 - x0
        kind = (swap or {}).get(name, kind)
        geometry["rooms"].append({"id": name, "name": name, "room_type": kind, "floor_id": f"f{floor}"})
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for index, (x, y) in enumerate(corners):
            geometry["boundaries"].append({"room_id": name, "vertex_order": index, "x_m": x, "y_m": y})
            u, v = corners[(index + 1) % 4]
            outer = (x == u and x in (0, 8)) or (y == v and y in (0, 9))
            geometry["walls"].append({"id": f"{name}-{index}", "room_id": name, "floor_id": f"f{floor}",
                                      "start_x_m": x, "start_y_m": y, "end_x_m": u, "end_y_m": v,
                                      "thickness_m": 0.15, "is_exterior": outer})
    return geometry


def _site(margin: float = 2.0) -> list[dict]:
    m = margin
    corners = [(-m, -m), (8 + m, -m), (8 + m, 9 + m), (-m, 9 + m)]
    return [{"vertex_order": i, "x_m": x, "y_m": y, "properties": {"is_road_frontage": i == 0}}
            for i, (x, y) in enumerate(corners)]


def _units(mirror: bool = False) -> list[dict]:
    rows = [("Bed 1", "f1", "RKQ09YV2S", 7.0, 4.2), ("Bed 2", "f2", "RKQ12YV2S", 5.0, 3.8)]
    return [{"room_id": room, "floor_id": floor, "outdoor": model, "x_m": 8 - x if mirror else x, "y_m": y,
             "height_m": 2.3} for room, floor, model, x, y in rows]


@pytest.mark.parametrize("mirror", [False, True])
def test_outdoor_units_stand_clear_inside_the_lot(mirror):
    geometry = _house(mirror)
    before = deepcopy(geometry)
    units = mech.place_outdoor_units(geometry, _units(mirror), _site(), mirrored=mirror)
    assert geometry == before
    assert [unit["status"] for unit in units] == ["derived_preliminary"] * 2
    bodies = [Polygon(unit["footprint"]) for unit in units]
    house = Polygon([(-.075, -.075), (8.075, -.075), (8.075, 9.075), (-.075, 9.075)])
    lot = Polygon([(-2, -2), (10, -2), (10, 11), (-2, 11)])
    for unit, body in zip(units, bodies, strict=True):
        assert lot.covers(body) and body.distance(house) == pytest.approx(mech.REAR_M, abs=1e-3)
        pipe = unit["refrigerant"]
        assert pipe["length_m"] <= pipe["max_run_m"]
        assert pipe["length_m"] == pytest.approx(
            sum(math.dist(a, b) for a, b in zip(pipe["points"], pipe["points"][1:])), abs=2e-3)
        assert unit["faces_road"] is False
    assert bodies[0].distance(bodies[1]) >= mech.SIDE_M


@pytest.mark.parametrize("mirror", [False, True])
def test_an_outdoor_unit_never_stands_on_the_stairs(mirror):
    """The stair is indoors but is not a room, so the rooms alone leave a gap that looks like open ground."""
    geometry = _house(mirror)
    for key in ("rooms", "boundaries", "walls"):
        name = "id" if key == "rooms" else "room_id"
        geometry[key] = [row for row in geometry[key] if row[name] not in {"Bath 1", "Bath 2"}]
    stair = Polygon([(4, 4), (6, 4), (6, 9), (4, 9)]) if not mirror else Polygon([(2, 4), (4, 4), (4, 9), (2, 9)])
    x0, y0, x1, y1 = stair.bounds
    open_ground = mech.place_outdoor_units(geometry, _units(mirror), _site(), mirrored=mirror)
    geometry["ancillary_geometry"] = {"stair_shafts": [{
        "x_m": x0, "y_m": y0, "width_m": x1 - x0, "length_m": y1 - y0,
        "bottom_floor_number": 1, "top_floor_number": 2}]}
    units = mech.place_outdoor_units(geometry, _units(mirror), _site(), mirrored=mirror)
    assert any(Polygon(u["footprint"]).intersects(stair) for u in open_ground)
    assert [u["status"] for u in units] == ["derived_preliminary"] * 2
    assert all(Polygon(u["footprint"]).distance(stair) > 0 for u in units)


def test_the_other_hand_gives_the_mirrored_layout():
    left = mech.place_outdoor_units(_house(), _units(), _site())
    right = mech.place_outdoor_units(_house(True), _units(True), _site(), mirrored=True)
    for one, two in zip(left, right, strict=True):
        assert (8 - one["x_m"], one["y_m"]) == pytest.approx((two["x_m"], two["y_m"]), abs=1e-3)
        assert one["refrigerant"]["length_m"] == pytest.approx(two["refrigerant"]["length_m"], abs=2e-3)


def test_pipes_start_at_the_indoor_unit_and_the_drain_always_falls():
    units = _units()
    for unit, source in zip(mech.place_outdoor_units(_house(), units, _site()), units, strict=True):
        level = 3.0 if source["floor_id"] == "f2" else 0.0
        assert unit["refrigerant"]["points"][0] == pytest.approx([source["x_m"], source["y_m"], level + 2.3])
        heights = [point[2] for point in unit["condensate"]["points"]]
        assert all(a > b for a, b in zip(heights, heights[1:]))


@pytest.mark.parametrize("mirror", [False, True])
def test_pipes_pass_under_the_wall_beam_and_beside_the_column(mirror):
    def beam(code, x0, y0, x1, y1):
        return {"id": code, "beam_code": code, "floor_number": 2, "start_x_m": x0, "start_y_m": y0, "end_x_m": x1,
                "end_y_m": y1, "width_m": 0.25, "depth_m": 0.5, "top_z_m": 3.0}

    geometry = _house(mirror)
    # The beams are wider than the walls. A column stands where each pipe would leave its room.
    geometry["ancillary_geometry"] = {
        "beams_v2": [beam("B-S", 0, 0, 8, 0), beam("B-E", 8, 0, 8, 9), beam("B-W", 0, 0, 0, 9), beam("B-N", 0, 9, 8, 9)],
        "columns_v2": [{"id": f"C-{k}", "column_label": f"C-{k}", "x_m": 8 - x if mirror else x, "y_m": y, "z_bottom_m": z,
                        "height_m": 3.0, "section_width_m": 0.2, "section_depth_m": 0.2}
                       for k, (x, y, z) in enumerate([(8, 4.2, 0.0), (5, 0, 3.0)])]}
    structure = mech._Structure(geometry)
    units = mech.place_outdoor_units(geometry, _units(mirror), _site(), mirrored=mirror)
    assert [unit["status"] for unit in units] == ["derived_preliminary"] * 2
    for unit in units:
        assert unit["structure_meets"] == []
        for system in ("refrigerant", "condensate"):
            assert structure.met(unit[system]["points"]) == set()
        heights = [point[2] for point in unit["condensate"]["points"]]
        assert all(a > b for a, b in zip(heights, heights[1:]))


def test_a_narrow_side_gap_or_unknown_model_is_not_guessed():
    units = mech.place_outdoor_units(_house(), _units(), _site(margin=0.4))
    assert all(unit["status"] == "needs_data" and unit["reason"] for unit in units)
    unknown = [{**_units()[0], "outdoor": "unselected_split_cdu"}]
    assert mech.place_outdoor_units(_house(), unknown, _site())[0]["status"] == "needs_data"


def test_a_long_run_is_refused_instead_of_drawn():
    far = [{**_units()[1], "x_m": 0.2, "y_m": 0.2}]
    blocks = [Polygon([(-2, -2), (10, -2), (10, 6), (-2, 6)]), Polygon([(-2, 5), (5, 5), (5, 11), (-2, 11)])]
    unit, = mech.place_outdoor_units(_house(), far, _site(), occupied=blocks)
    assert unit["status"] == "needs_data"


def test_the_layout_reads_the_placed_units_and_reports_a_missing_lot():
    from types import SimpleNamespace

    geometry = {**_house(), "ancillary_geometry": {"site_boundary_vertices": _site()}}
    indoor = [SimpleNamespace(device_type="air_conditioner", room_id=u["room_id"], x_m=u["x_m"], y_m=u["y_m"],
                              properties={"mounting_height_m": u["height_m"]}) for u in _units()]
    rooms = [{"room_id": u["room_id"], "reference_equipment": {"outdoor": u["outdoor"]}} for u in _units()]
    result = mech.split_ac_layout(geometry, indoor, rooms, None, run_id="run")
    assert result["units"] == mech.place_outdoor_units(geometry, _units(), _site())
    assert result["installation_verified"] is False and result["holds"]
    bare = mech.split_ac_layout(_house(), indoor, rooms, None, run_id="run")
    assert bare["units"] == [] and bare["missing"]
    assert mech.split_ac_layout(geometry, indoor, [], None, run_id="run") is None
