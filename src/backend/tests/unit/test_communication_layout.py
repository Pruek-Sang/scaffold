"""Internet, television, WiFi and camera points: places, lengths, both hands, and one count in every output."""
from __future__ import annotations

import copy
import io
import math
from collections import Counter
from types import SimpleNamespace

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape, portrait
from reportlab.pdfgen import canvas
from shapely.geometry import LineString, Point, Polygon

from app.services.bim_lapin import compile_bim_3d_scene, render_ifc4_step
from app.services.bim_lapin.scene_compiler import coordination_layers
from app.services.calculators.boq_budget import _equipment_lines
from app.services.calculators.conduit_detour import bodies_crossed, conduit_rows
from app.services.calculators.public_price_reference import equipment_price_snapshot
from app.services.communication_layout import communication_layout, scope_note
from app.services.generators.communication_sheet import communication_pages, draw_communication_page
from tests.unit.test_split_ac_layout import PLAN, _house, _site

RUN = "11111111-1111-4111-8111-111111111111"
SPEC = "22222222-2222-4222-8222-222222222222"


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


def _source(mirror: bool = False, swap: dict[str, str] | None = None) -> tuple[dict, list[dict]]:
    """The two storey house with an outside door, a window, and an outlet and a light in every room."""
    geometry = _house(mirror, swap)
    geometry.update(design_run_id=RUN, spec_id=SPEC, pilot_layout={"mirror_x": mirror},
                    ancillary_geometry={"site_boundary_vertices": _site()})
    door_at, window_at = (6.1, 2.0) if mirror else (1.0, 5.0)
    geometry["openings"] = [
        {"id": "front", "floor_id": "f1", "wall_segment_id": "Living-0", "opening_type": "door",
         "position_along_wall_m": door_at, "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0},
        {"id": "view", "floor_id": "f1", "wall_segment_id": "Living-0", "opening_type": "window",
         "position_along_wall_m": window_at, "width_m": 1.0, "height_m": 1.2, "sill_height_m": 0.9}]
    devices = []
    for name, _kind, floor, (x0, y0, x1, y1) in PLAN:
        across = 8 - (x0 + x1) / 2 if mirror else (x0 + x1) / 2
        common = {"room_id": name, "floor_id": f"f{floor}", "circuit_id": "C-01"}
        devices += [{**common, "id": f"out-{name}", "type": "receptacle", "x_m": across, "y_m": y1 - 0.1,
                     "mounting_height_m": 0.3},
                    {**common, "id": f"lamp-{name}", "type": "light", "x_m": across, "y_m": (y0 + y1) / 2,
                     "mounting_height_m": 2.6}]
    return geometry, devices


def _layout(mirror: bool = False, swap: dict[str, str] | None = None, columns: tuple = ()) -> tuple[dict, list[dict], dict]:
    geometry, devices = _source(mirror, swap)
    before = copy.deepcopy((geometry, devices))
    layout = communication_layout(geometry, devices, run_id=RUN, columns=columns)
    assert layout is not None and (geometry, devices) == before
    return geometry, devices, layout


@pytest.mark.parametrize("mirror", [False, True])
def test_points_stand_clear_in_their_rooms_and_each_length_is_its_path(mirror):
    geometry, devices, layout = _layout(mirror)
    assert layout["gaps"] == [] and "missing" not in layout
    assert layout["quantities"]["points"] == {"data_tv": 3, "wifi": 2, "cctv": 1, "entry": 1}
    rack = layout["rack"]
    assert rack["room_id"] == "Living"
    shapes = {name: Polygon([(8 - x if mirror else x, y) for x, y in ((a, b), (c, b), (c, d), (a, d))])
              for name, _kind, _floor, (a, b, c, d) in PLAN}
    openings = LineString([(6.1, 0), (7.0, 0)] if mirror else [(1.0, 0), (1.9, 0)])
    outlets = [(d["x_m"], d["y_m"], d["floor_id"]) for d in devices if d["type"] == "receptacle"]
    for point in layout["points"]:
        spot = (point["x_m"], point["y_m"])
        inside = shapes[point["room_id"]].covers(Point(spot))
        assert inside == (point["kind"] not in {"cctv", "entry"}), point
        if point["kind"] == "data_tv":
            near = min(math.dist(spot, (x, y)) for x, y, floor in outlets if floor == point["floor_id"])
            assert 0.25 - 1e-6 <= near <= 1.5
            assert openings.distance(Point(spot)) > 0.10 or point["floor_id"] == "f2"
        path = point["path"]
        assert path[0][:2] == [rack["x_m"], rack["y_m"]] and path[-1][:2] == list(spot)
        assert point["length_m"] == pytest.approx(sum(math.dist(a, b) for a, b in zip(path, path[1:])), abs=6e-4)
        level = 0 if point["floor_id"] == "f1" else 3
        assert path[-1][2] == pytest.approx(level + point["height_m"])
    totals = layout["quantities"]
    assert totals["cables"] == 9
    assert totals["cable_m"] == pytest.approx(sum(p["length_m"] * p["cables"] for p in layout["points"]), abs=0.06)


def test_the_other_hand_mirrors_every_point():
    _g, _d, left = _layout(False)
    _g, _d, right = _layout(True)
    for one, other in zip([left["rack"], *left["points"]], [right["rack"], *right["points"]], strict=True):
        assert (one["mark"], one["room_id"], one["height_m"]) == (other["mark"], other["room_id"], other["height_m"])
        assert (8 - one["x_m"], one["y_m"]) == pytest.approx((other["x_m"], other["y_m"]), abs=0.011)
    assert left["quantities"]["points"] == right["quantities"]["points"]


def test_points_follow_a_room_swap_and_keep_off_a_column():
    _g, _d, base = _layout()
    _g, _d, swapped = _layout(swap={"Bed 2": "hallway", "Hall": "bedroom"})
    assert {p["room_id"] for p in base["points"] if p["kind"] == "data_tv"} == {"Living", "Bed 1", "Bed 2"}
    assert {p["room_id"] for p in swapped["points"] if p["kind"] == "data_tv"} == {"Living", "Bed 1", "Hall"}
    point, = (p for p in base["points"] if p["room_id"] == "Bed 1")
    _g, _d, moved = _layout(columns=((point["x_m"], point["y_m"]),))
    again, = (p for p in moved["points"] if p["room_id"] == "Bed 1")
    assert math.dist((point["x_m"], point["y_m"]), (again["x_m"], again["y_m"])) > 0.15


@pytest.mark.parametrize("mirror", [False, True])
def test_the_internet_line_reaches_the_road_wall_clear_of_the_openings(mirror):
    geometry, _devices, layout = _layout(mirror)
    entry, = (p for p in layout["points"] if p["kind"] == "entry")
    camera, = (p for p in layout["points"] if p["kind"] == "cctv")
    spot = entry["x_m"], entry["y_m"]
    assert entry["y_m"] == pytest.approx(-0.165) and entry["cables"] == 0 and entry["mark"] == "NET-01"
    for low, high in ([(6.1, 7.0), (2.0, 3.0)] if mirror else [(1.0, 1.9), (5.0, 6.0)]):
        assert not low - 0.3 < spot[0] < high + 0.3
    assert math.dist(spot, (camera["x_m"], camera["y_m"])) >= 0.5
    road, wall = entry["drop"]["path"]
    assert (road, wall) == ([spot[0], -2.0, 5.5], [*spot, 2.6]) and entry["drop"]["over_house"] is False
    geometry["ancillary_geometry"]["site_boundary_vertices"] = []
    without = communication_layout(geometry, _devices, run_id=RUN)
    assert [g["kind"] for g in without["gaps"]] == ["entry"] and without["quantities"]["points"]["entry"] == 0


@pytest.mark.parametrize("door", [False, True])
def test_a_camera_in_the_car_space_hangs_above_the_vehicle(door):
    geometry, devices = _source(swap={"Bed 1": "parking"})
    if door:
        geometry["openings"].append({
            "id": "car", "floor_id": "f1", "wall_segment_id": "Living-2", "opening_type": "door",
            "position_along_wall_m": 0.5, "width_m": 0.9, "height_m": 2.1, "sill_height_m": 0.0})
    layout = communication_layout(geometry, devices, run_id=RUN)
    cameras = [p for p in layout["points"] if p["kind"] == "cctv"]
    assert sorted((p["y_m"] > 1, p["height_m"], p["watches"]) for p in cameras) == [
        (False, 2.5, "door"), (True, 2.7, "door" if door else "car")]


def test_a_conduit_goes_around_a_beam_and_a_pipe_of_the_run():
    geometry, devices, base = _layout()
    target = next(p for p in base["points"] if p["room_id"] == "Bed 1")
    (ax, ay, az), (bx, by, _bz) = next(
        (a, b) for a, b in zip(target["path"], target["path"][1:]) if a[2] == b[2] and math.dist(a, b) > 1)
    x, y = (ax + bx) / 2, (ay + by) / 2
    box = [round(v * 10000) for v in (x - 0.1, y - 0.1, az - 0.05, x + 0.1, y + 0.1, az + 0.05)]
    frozen = {"schema": "scaffold.branch_obstacles/1", "ticks_per_mm": 10, "envelope_mm": 32.0, "gap_mm": 8.0,
              "area": None, "rows": [{"kind": "pipe", "id": "P-1", "box": box}]}
    assert bodies_crossed(target["path"], frozen) == [{"kind": "pipe", "id": "P-1"}]
    moved = communication_layout(geometry, devices, run_id=RUN, obstacles=frozen)
    again = next(p for p in moved["points"] if p["room_id"] == "Bed 1")
    assert again["crosses"] == [] and again["length_m"] > target["length_m"]
    assert again["path"][0] == target["path"][0] and again["path"][-1] == target["path"][-1]


@pytest.mark.parametrize("mirror", [False, True])
def test_the_conduits_keep_below_and_off_the_power_conduits(mirror):
    geometry, devices = _source(mirror)
    levels = {"f1": 2.7, "f2": 2.7}
    alone = communication_layout(geometry, devices, run_id=RUN, run_levels=levels)
    # A circuit on the same lines as every conduit, and its drop to a lamp in the way of one of them.
    legs = [sorted((a, b)) for p in alone["points"] for a, b in zip(p["path"], p["path"][1:]) if a[2] == b[2]]
    (ax, ay, az), (bx, by, _z) = max(legs, key=lambda leg: math.dist(*leg))
    legs.append([[(ax + bx) / 2, (ay + by) / 2, az - 0.3], [(ax + bx) / 2, (ay + by) / 2, az]])
    ticks = [{"from": [round(v * 10000) for v in a], "to": [round(v * 10000) for v in b]} for a, b in legs]
    circuits = [{"circuit_id": "C-01", "branch_route": {"ticks_per_m": 10000, "segments": ticks}}, {"circuit_id": "C-02"}]
    power = {"rows": conduit_rows(circuits)}
    assert any(bodies_crossed(p["path"], power) for p in alone["points"])
    layout = communication_layout(geometry, devices, run_id=RUN, run_levels=levels, circuits=circuits)
    assert [(p["id"], p["x_m"], p["y_m"]) for p in layout["points"]] == [(p["id"], p["x_m"], p["y_m"]) for p in alone["points"]]
    for point, before in zip(layout["points"], alone["points"], strict=True):
        assert point["crosses"] == [] and not bodies_crossed(point["path"], power), point["mark"]
        assert (point["path"][0], point["path"][-1]) == (before["path"][0], before["path"][-1])
    circuits[0]["branch_route"]["ticks_per_m"] = 1000
    with pytest.raises(ValueError, match="Unknown unit"):
        communication_layout(geometry, devices, run_id=RUN, run_levels=levels, circuits=circuits)


def test_a_room_without_an_outlet_and_a_floor_without_a_ceiling_keep_a_reason():
    geometry, devices = _source()
    devices = [d for d in devices if d["id"] not in {"out-Bed 1", "lamp-Bed 2", "lamp-Hall", "lamp-Bath 2"}]
    layout = communication_layout(geometry, devices, run_id=RUN)
    assert {(g["kind"], g["room_id"]) for g in layout["gaps"]} == {("data_tv", "Bed 1"), ("wifi", None)}
    assert layout["quantities"]["cable_m"] is None
    lines, gaps = _equipment_lines({"equipment_price_reference": equipment_price_snapshot()},
                                   {"electrical": {"communication_layout": layout}}, [], [])
    assert lines == [] and gaps == ["communication"]
    assert communication_layout(geometry, [d for d in devices if d["type"] == "light"], run_id=RUN) is None


def _input(mirror: bool = False) -> SimpleNamespace:
    geometry, devices, layout = _layout(mirror)
    return SimpleNamespace(project_name="Test", project_code="P", spec_json={"architecture_geometry": geometry},
                           calc_results={"electrical": {"communication_layout": layout, "coordination_devices": devices}})


@pytest.mark.parametrize("size", [landscape(A3), portrait(A3)])
@pytest.mark.parametrize("mirror", [False, True])
def test_the_plans_and_the_riser_name_every_point(size, mirror):
    source = _input(mirror)
    layout = source.calc_results["electrical"]["communication_layout"]
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    scales = []
    for page in communication_pages(source):
        scales.append(draw_communication_page(c, size, source, page, audit_tag="tag", is_prelim=True, sheet_no="E-04"))
        c.showPage()
    c.save()
    assert scales[0] and scales[1] and scales[2] is None
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        texts = [page.get_text() for page in pdf]
    assert ["COMMUNICATION PLAN L1" in texts[0], "COMMUNICATION PLAN L2" in texts[1], "COMMUNICATION RISER" in texts[2]] == [True] * 3
    words = [Counter(text.split()) for text in texts]
    for point in layout["points"]:
        own = 0 if point["floor_id"] == "f1" else 1
        assert (words[own][point["mark"]], words[1 - own][point["mark"]], words[2][point["mark"]]) == (2, 0, 1)
    # The upper plan names the rack where its conduits come up, and once in the notes.
    assert (words[0]["RK-01"], words[1]["RK-01"], words[2]["RK-01"]) == (2, 2, 1)


def test_an_earlier_run_has_no_page_and_no_price():
    source = _input()
    source.calc_results = {"electrical": {}}
    assert communication_pages(source) == []
    assert _equipment_lines({"equipment_price_reference": equipment_price_snapshot()}, source.calc_results, [], []) == ([], [])


def test_the_budget_bills_the_drawn_points_once_and_an_earlier_book_does_not():
    *_rest, layout = _layout()
    calc, totals = {"electrical": {"communication_layout": layout}}, layout["quantities"]
    lines, gaps = _equipment_lines({"equipment_price_reference": equipment_price_snapshot()}, calc, [], [])
    billed = {}
    for row, price, _ in lines:
        key = row["ref"].removeprefix("communication.")
        assert key not in billed
        if key in {"work", "work_extra"}:
            assert price["material"] == 0 and price["labor"] > 0
        else:
            assert price["labor"] == 0 and price["material"] > 0
        billed[key] = (row["quantity"], float(price["material"] + price["labor"]))
    extra = sum(max(0, p["length_m"] - 20) for p in layout["points"] if p["kind"] != "entry")
    expected = {"rack": (1, 2500), "outlet": (3, 814), "cable": (totals["cable_with_spare_m"], 18.03),
                "conduit": (totals["conduit_m"], 15.41), "work": (6, 1500)}
    if extra:
        expected["work_extra"] = (pytest.approx(extra), 20)
    assert gaps == [] and billed == expected
    prior = equipment_price_snapshot(4)
    old, old_gaps = _equipment_lines({"equipment_price_reference": prior}, calc, [], [])
    assert not old_gaps and prior["communication"]["conduit"]["length_amount"] == 62
    old_rows = {r["ref"]: (r["quantity"], float(p["material"]), float(p["labor"])) for r, p, _ in old}
    assert old_rows["communication.work"] == (7, 1500, 0)
    assert old_rows["communication.conduit"] == (totals["conduit_m"], 21.23, 0)
    for edition in (1, 2, 3):
        book = equipment_price_snapshot(edition)
        assert "communication" not in book
        assert _equipment_lines({"equipment_price_reference": book}, calc, [], []) == ([], [])
    assert "6" not in scope_note(None, "DATA") and scope_note(layout, "EV") == ""
    assert "1 จุด" in scope_note(layout, "CCTV") and "งบรวมตู้" in scope_note(layout, "DATA", priced=True)


def test_the_provider_entry_does_not_add_cat6_work_or_hide_a_missing_point():
    from app.services.communication_layout import quantities

    *_rest, layout = _layout()
    spec = {"equipment_price_reference": equipment_price_snapshot()}
    calc = {"electrical": {"communication_layout": layout}}
    entry = next(p for p in layout["points"] if p["kind"] == "entry")
    entry["length_m"] = 50.0
    wired = [p for p in layout["points"] if p["kind"] != "entry"]
    for point in wired:
        point["length_m"] = 20.0
    wired[0]["length_m"] = 21.0
    layout["quantities"] = quantities(layout["points"])
    lines, gaps = _equipment_lines(spec, calc, [], [])
    assert not gaps
    assert [r["quantity"] for r, _, _ in lines if r["ref"] == "communication.work_extra"] == [1.0]
    outlets = [p for p in wired if p["kind"] == "data_tv"]
    layout.update(points=[entry, *outlets[:2]], gaps=[{"kind": "wifi"}])
    layout["quantities"] = quantities(layout["points"])
    lines, gaps = _equipment_lines(spec, calc, [], [])
    assert gaps == ["communication", "communication.work.minimum_three_points"]
    assert not any(r["ref"].startswith("communication.work") for r, _, _ in lines)
    note = scope_note(layout, "DATA", priced=True, below_minimum=True)
    assert "งบรวมตู้" not in note and "ยังวางจุดสื่อสารไม่ครบ" in note and "น้อยกว่า 3 จุด" in note
    assert "งบรวมตู้" not in scope_note(layout, "DATA", priced=True)


def _scene(geometry: dict, layout: dict | None, **extra: object) -> dict:
    return compile_bim_3d_scene(design_run_id=RUN, spec_id=SPEC, project_name="Test", project_code="P",
                                input_snapshot={"architecture_geometry": geometry}, communication=layout, **extra)


def test_the_viewer_and_the_ifc_hold_the_same_points_and_conduits():
    geometry, _devices, layout = _layout()
    scene = _scene(geometry, layout)
    layers = coordination_layers(scene)
    marks = [layout["rack"]["mark"], *(p["mark"] for p in layout["points"])]
    assert [p["id"] for p in layers["communication_points"]] == marks
    entry, = (p for p in layout["points"] if p["kind"] == "entry")
    assert {r["id"]: (r["length_m"], r["cables"]) for r in layers["communication_routes"]} == {
        f"{p['mark']}:CD": (p["length_m"], p["cables"]) for p in layout["points"]} | {
        "NET-01:DROP": (entry["drop"]["length_m"], 0)}
    text = render_ifc4_step(scene)
    assert [text.count(f"={name}(") for name in (
        "IFCOUTLET", "IFCCOMMUNICATIONSAPPLIANCE", "IFCAUDIOVISUALAPPLIANCE", "IFCJUNCTIONBOX",
        "IFCCABLECARRIERSEGMENT", "IFCCABLESEGMENT")] == [3, 3, 1, 1, 7, 1]
    assert ".DATAOUTLET." in text and ".CAMERA." in text
    assert "communication_points" not in coordination_layers(_scene(geometry, None))


@pytest.mark.parametrize("change, message", [
    (lambda layout: layout.update(run_id="other"), "another run"),
    (lambda layout: layout["points"][0].update(room_id="other"), "AP-01 does not belong to this house"),
    (lambda layout: layout["points"][0].update(length_m=99), "Invalid conduit of AP-01"),
])
def test_a_layout_that_does_not_fit_the_run_is_refused(change, message):
    geometry, _devices, layout = _layout()
    change(layout)
    with pytest.raises(ValueError, match=message):
        _scene(geometry, layout)
