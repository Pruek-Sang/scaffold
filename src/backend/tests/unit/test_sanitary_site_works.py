"""Water and drainage outside the house, checked by geometry that shares no code with the design."""
import io
import math
from copy import deepcopy
from dataclasses import replace
from itertools import pairwise
from types import SimpleNamespace

import fitz
import openpyxl
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas
from shapely.geometry import LineString, box

from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.site_works_sheet import (
    draw_site_profiles,
    draw_site_system_views,
    draw_site_works_sheet,
    site_works_sheet,
)
from app.services.sanitary_route_design import design_routes
from app.services.sanitary_site_works import (
    _Site, design_site_works, drafted_site_works, feed_head, grease_coordination, site_quantities, treatment_coordination,
)
from tests.unit.test_sanitary_route_design import _draft, _house

PAIRS = {"start_m", "end_m", "center_m"}
RINGS = {"exterior_m", "polygon_m", "vertices_wcs_m"}


def _mirror(value):
    """Reflect the test house about x = 4, the middle of its frame."""
    if isinstance(value, list):
        return [_mirror(row) for row in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in PAIRS:
            item = [8 - item[0], *item[1:]]
        elif key in RINGS:
            item = [[8 - p[0], *p[1:]] for p in item]
        elif key == "x_m":
            item = 8 - item
        else:
            item = _mirror(item)
        result[key] = item
    return result


def _source(hand):
    house = _house()
    house["storeys"][0]["floor_number"] = 1
    model = design_routes(_draft(), house)
    assert all(s.elevations_m for s in model.segments), model.source_notes
    model = replace(model, fixtures=[
        replace(f, fixture_type="kitchen_sink") if f.fixture_id == "LAV" else f for f in model.fixtures])
    lot = [(-4.0, -4.0), (9.0, -4.0), (9.0, 12.0), (-4.0, 12.0)]
    rows = [{"vertex_order": i, "x_m": x, "y_m": y, "properties": {"is_road_frontage": i == 1}}
            for i, (x, y) in enumerate(lot, 1)]
    rows[0]["properties"]["utility_connections"] = [
        {"type": "water_service_candidate", "x_m": 6.0, "y_m": -4.0},
        {"type": "electrical_service_candidate", "x_m": 7.0, "y_m": -4.0}]
    pump = {"x_m": 4.6, "y_m": 6.6, "equipment_model": "PUMP-A"}
    if hand == "mirrored":
        house, rows, pump = _mirror(house), _mirror(rows), _mirror(pump)
        model = replace(
            model, fixtures=[replace(f, x_m=8 - f.x_m) for f in model.fixtures],
            nodes=[replace(n, x_m=8 - n.x_m) for n in model.nodes],
            segments=[replace(s, points=[(8 - x, y) for x, y in s.points]) for s in model.segments])
    sanitary = {"tank": {"tank_unit_sizes_l": [1000]}, "septic": {"tank_unit_sizes_l": [1000], "volume_l": 950},
                "demand_basis": {"occupants": 4},
                "route_constraints": {"main_supply_diameter_mm": 25}}
    electrical = {"circuits": [{"load_type": "lighting"}, {"load_type": "pump", "spatial_placements": [pump]}]}
    return rows, house, None, model, sanitary, electrical


@pytest.fixture(scope="module", params=["drawn", "mirrored"])
def drafted(request):
    source = _source(request.param)
    works = design_site_works(*source)
    assert works["status"] == "DRAFTED" and works["missing"] == {}, works["missing"]
    return source, works


def _samples(points, step=0.05):
    for a, b in pairwise(points):
        count = max(1, math.ceil(math.dist(a, b) / step))
        for k in range(count + 1):
            yield tuple(p + (q - p) * k / count for p, q in zip(a, b, strict=True))


def test_drains_fall_through_every_chamber_to_the_road(drafted):
    (rows, _, _, model, *_), works = drafted
    drains = [p for p in works["pipes"] if p["system"] == "drain"]
    places = {n["id"]: n for n in works["nodes"]}
    main = next(s for s in model.segments if s.segment_id == "STACK-OUT-01")
    tank = places["ST-01"]
    assert tank["level_m"] == pytest.approx(main.elevations_m[-1], abs=0.001)
    assert math.dist(main.points[-1], (tank["x_m"], tank["y_m"])) == pytest.approx(tank["diameter_m"] / 2, abs=0.001)
    assert tank["level_out_m"] < tank["level_m"]
    assert [p["from"] for p in drains] == ["ST-01", *(p["to"] for p in drains[:-1])]
    assert drains[-1]["to"] == "OUT-01" and places["OUT-01"]["y_m"] == -4.0
    for pipe, after in zip(drains, [*drains[1:], None], strict=True):
        a, b = pipe["points"]
        run = math.dist(a[:2], b[:2])
        assert (a[2] - b[2]) / run == pytest.approx(0.01, abs=1e-5) and run <= 12
        assert b[2] == pytest.approx(places[pipe["to"]]["level_m"], abs=0.001)
        if after:
            assert after["points"][0] == b


def test_treatment_tank_states_its_basis_and_access(drafted):
    (rows, house, *_), works = drafted
    row, tank = works["treatment"], next(n for n in works["nodes"] if n["id"] == "ST-01")
    assert (row["occupants"], row["needed_l"], row["litres"]) == (4, 950, 1000)
    assert row["lid_m"] >= max(0.0, tank["top_m"]) and row["house_gap_m"] >= 0.3
    edges = [abs(tank[k] - v) for k in ("x_m", "y_m") for v in (min(r[k] for r in rows), max(r[k] for r in rows))]
    assert row["boundary_gap_m"] == pytest.approx(min(edges) - tank["diameter_m"] / 2, abs=0.002)
    assert row["boundary_gap_m"] >= 0.3
    # A neck above a buried top and clearance above assumed ground are different measurements.
    for top, lid, axis_gap, ground_gap in ((-0.225, 0.0, 225, 0), (0.002, 0.002, 0, 2)):
        sample = deepcopy(works)
        next(n for n in sample["nodes"] if n["id"] == "ST-01")["top_m"] = top
        sample["treatment"]["lid_m"] = lid
        result = treatment_coordination(sample)
        assert result["status"] == "HOLD" and result["volume_delta_l"] == 50
        assert result["lid_above_top_mm"] == axis_gap and result["lid_above_datum_mm"] == ground_gap
    sample["assumptions"].pop("ground_datum_m")
    assert "lid_above_datum_mm" not in treatment_coordination(sample)
    assert treatment_coordination({}) is None


def test_a_listed_tank_takes_the_size_of_its_product_and_another_volume_an_assumed_body(drafted):
    (*source, sanitary, electrical), works = drafted
    store, tank = ({n["id"]: n for n in works["nodes"]}[k] for k in ("WT-01", "ST-01"))
    assert (store["body_model"], store["diameter_m"], store["top_m"]) == (
        "DOS GREENERY 1000", 0.99, pytest.approx(store["bottom_m"] + 1.57))
    assert tank["body_model"] is None and tank["diameter_m"] == 1.2
    wanted = {**sanitary, "septic": {"tank_unit_sizes_l": [1500], "volume_l": 1400}}
    # Beside this house the wider tank leaves 0.37 m to the first chamber, which needs 0.60 m. The draft says so.
    tight = design_site_works(*source, wanted, electrical)
    assert tight["missing"] == {"drainage": "ไม่มีระยะจากถังบำบัดถึงบ่อตรวจแรก"} and "treatment" not in tight
    assert not any(n["system"] == "drain" for n in tight["nodes"])
    # Two more metres of side yard take the same tank, with the size and the gaps unchanged.
    rows, *rest = source
    edge = min((row["x_m"] for row in rows), key=lambda x: -abs(x - 4))
    wide = [{**row, "x_m": edge + math.copysign(2, edge - 4)} if row["x_m"] == edge else row for row in rows]
    larger = design_site_works(wide, *rest, wanted, electrical)
    assert not larger["missing"], larger["missing"]
    tank, chamber = ({n["id"]: n for n in larger["nodes"]}[k] for k in ("ST-01", "IC-01"))
    assert abs(tank["x_m"] - chamber["x_m"]) - tank["diameter_m"] / 2 >= 0.6
    # The shop sells the next size, which is wider than a cylinder of 1,500 litres.
    assert (tank["body_model"], tank["diameter_m"]) == ("DOS HERO 1600", 1.56)
    assert tank["top_m"] - tank["bottom_m"] == pytest.approx(1.41) and larger["treatment"]["litres"] == 1500
    assert treatment_coordination(larger)["different_body_volume"] is True
    assert treatment_coordination(larger)["volume_delta_l"] == 100
    assert larger["treatment"]["litres"] == 1500


def test_drains_move_away_from_a_rain_pit():
    source = _source("drawn")
    plain = design_site_works(*source)
    side = -1 if plain["drain_side"] == "left" else 1
    edge = -0.8 if side < 0 else 8.5
    source[1]["roof_details"] = [*(source[1].get("roof_details") or []), {
        "id": "PIT", "kind": "rain_pit", "origin_m": [edge, -1.0, 0.0], "direction_xy": [1.0, 0.0], "width_m": 0.3,
        "profile_sz_m": [[0, -0.6], [0.3, -0.6], [0.3, -0.1], [0, -0.1]]}]
    works = design_site_works(*source)
    assert "drainage" not in works["missing"], works["missing"]
    out, before = (next(n["x_m"] for n in w["nodes"] if n["id"] == "OUT-01") for w in (works, plain))
    assert (out - before) * side > 0.1
    for pipe in (p for p in works["pipes"] if p["system"] == "drain"):
        for x, y, _ in _samples(pipe["points"]):
            assert math.hypot(max(edge - x, 0, x - edge - 0.3), max(-1.3 - y, 0, y + 1.0)) > 0.3


def test_water_runs_from_the_meter_to_the_house_header(drafted):
    (_, _, _, model, *_), works = drafted
    water = [p for p in works["pipes"] if p["system"] == "supply"]
    assert [(p["from"], p["to"]) for p in water] == [
        ("CW-01", "WM-01"), ("WM-01", "WT-01"), ("WT-01", "PU-01"), ("PU-01", "IN-01")]
    assert [p["diameter_mm"] for p in water[:2]] == [25, 25] and {p["material"] for p in water[:2]} == {None}
    header = next(s for s in model.segments if s.segment_id == "SUPPLY-MAIN-01")
    axis = [(*p, z) for p, z in zip(header.points, header.elevations_m, strict=True)]
    end = water[-1]["points"][-1]
    assert min(math.dist(end, p) for p in _samples(axis, 0.01)) < 0.006
    assert water[-1]["material"] == header.material and water[-1]["diameter_mm"] == header.diameter_mm
    assert any(row["wall_m"] >= 0.099 for row in works["sleeves"])
    assert len(works["valves"]) == 4


def test_site_pipes_stay_in_the_lot_and_out_of_the_frame(drafted):
    (rows, house, *_), works = drafted
    xs, ys = [r["x_m"] for r in rows], [r["y_m"] for r in rows]
    boxes = []
    for key in ("columns", "pedestals"):
        boxes += [(r["x_m"], r["y_m"], r["width_m"] / 2, r["depth_m"] / 2, r["z_bottom_m"],
                   r["z_bottom_m"] + r["height_m"]) for r in house[key]]
    boxes += [(*r["center_m"], r["width_m"] / 2, r["length_m"] / 2, r["top_z_m"] - r["depth_m"], r["top_z_m"])
              for r in house["foundations"]]
    for pipe in works["pipes"]:
        for x, y, z in _samples(pipe["points"]):
            assert min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys), pipe["id"]
            assert not [b for b in boxes if abs(x - b[0]) < b[2] and abs(y - b[1]) < b[3] and b[4] < z < b[5]], pipe["id"]


def test_buried_main_goes_round_the_house_instead_of_under_the_rooms():
    from shapely.geometry import LineString, box
    from app.services.sanitary_site_works import _Site

    site = object.__new__(_Site)
    site.water_s = 1.0
    site.floor = 0.4
    site.house = box(2, 2, 8, 9)
    site.lot = SimpleNamespace(depth=12.0, world=list)
    site.router = SimpleNamespace(blocked_by=lambda *_: None)
    site.drains, site.treatment = [], None
    # A tank on the far side used to send the last buried leg through the building.
    points = site._incoming(10.0, 6.0, 1.0, 1.0, 1.2, 0.015)
    assert points and all(p[2] < 0 for p in points[:-2])
    assert LineString([p[:2] for p in points[:-2]]).disjoint(site.house)
    assert points[-1][:2] == (9.5, 6.0)
    # Reject a route when the treatment tank closes the only approach.
    site.treatment = box(0.5, 0.5, 1.5, 1.5)
    assert site._incoming(10.0, 6.0, 1.0, 1.0, 1.2, 0.015) is None


@pytest.mark.parametrize("side", [1, -1], ids=["tank-right", "tank-left"])
def test_the_tank_joins_the_pump_outside_the_house_walls(side):
    """The tank stands beside the kitchen and the pump behind it, so the straight pipe would pass the kitchen."""
    house = box(-4.0, 0.0, 0.0, 6.0) if side > 0 else box(0.0, 0.0, 4.0, 6.0)
    site = SimpleNamespace(
        scene={"openings": []}, floor=0.5, storey={"id": "f"}, walls=house.exterior.buffer(0.075, cap_style="square"),
        lot=SimpleNamespace(local=lambda x, y: (x, y), world=lambda points: list(points)),
        router=SimpleNamespace(blocked_by=lambda *_: None))
    tank, pump = (side * 0.95, 4.0), (-side * 0.55, 6.4)
    points = _Site._suction(site, tank, pump, 0.99, 0.021)
    assert points[-1][:2] == pump and {p[2] for p in points} == {0.65}
    assert math.dist(points[0][:2], tank) == pytest.approx(0.495)
    assert len(points) == 3 and LineString([p[:2] for p in points]).distance(site.walls) > 0.021
    # A tank and a pump on the same side keep the short straight pipe.
    assert len(_Site._suction(site, (-side * 0.55, 7.5), pump, 0.99, 0.021)) == 2


def test_buried_water_keeps_its_height_over_every_drain(drafted):
    (_, _, _, model, *_), works = drafted
    incoming = works["pipes"][[p["id"] for p in works["pipes"]].index("SW-02")]
    low = [p for p in _samples(incoming["points"], 0.1) if p[2] < -0.34]
    drains = [p["points"] for p in works["pipes"] if p["system"] == "drain"]
    drains += [[(*p, z) for p, z in zip(s.points, s.elevations_m, strict=True)]
               for s in model.segments if s.system_class in {"soil", "drain"}]
    for axis in drains:
        for d in _samples(axis, 0.1):
            assert all(math.dist(p[:2], d[:2]) > 0.24 or p[2] - d[2] >= 0.3 for p in low)


def test_the_other_hand_is_the_mirror_image():
    drawn, mirrored = (design_site_works(*_source(hand)) for hand in ("drawn", "mirrored"))
    assert {drawn["drain_side"], mirrored["drain_side"]} == {"left", "right"}
    for a, b in zip(drawn["nodes"], mirrored["nodes"], strict=True):
        assert (a["id"], a["level_m"]) == (b["id"], b["level_m"])
        assert (8 - a["x_m"], a["y_m"]) == pytest.approx((b["x_m"], b["y_m"]), abs=0.002)
    assert [p["length_m"] for p in drawn["pipes"]] == pytest.approx([p["length_m"] for p in mirrored["pipes"]], abs=0.002)


def test_missing_input_names_its_reason_and_keeps_the_other_system():
    rows, house, panel, model, sanitary, electrical = _source("drawn")
    works = design_site_works(rows, house, panel, model, sanitary, {"circuits": []})
    assert works["status"] == "PARTIAL" and set(works["missing"]) == {"water"} and "ปั๊ม" in works["missing"]["water"]
    assert {p["system"] for p in works["pipes"]} == {"drain"}
    two = {**sanitary, "septic": {"tank_unit_sizes_l": [1000, 1000]}}
    works = design_site_works(rows, house, panel, model, two, electrical)
    assert set(works["missing"]) == {"drainage"} and {p["system"] for p in works["pipes"]} == {"supply"}
    no_road = deepcopy(rows)
    no_road[0]["properties"]["is_road_frontage"] = False
    skewed = deepcopy(rows)
    skewed[2]["x_m"] += 1.0
    flat = replace(model, segments=[replace(s, elevations_m=[]) for s in model.segments])
    for lot, pipes in ((no_road, model), (skewed, model), ([], model), (rows, flat)):
        works = design_site_works(lot, house, panel, pipes, sanitary, electrical)
        assert works["status"] == "NEEDS_INPUT" and works["pipes"] == [] and set(works["missing"]) == {"drainage", "water"}


def test_documents_reject_changed_works(drafted):
    _, works = drafted
    register = {"model_hash": "m", "site_works": {**works, "model_hash": "m"}}
    assert drafted_site_works(register) is register["site_works"]
    assert drafted_site_works({"model_hash": "m"}) is None
    changes = (lambda w: w.update(model_hash="other"), lambda w: w["pipes"][0].update(length_m=99.0),
               lambda w: w["nodes"].pop(), lambda w: w["pipes"].append(w["pipes"][0]))
    for change in changes:
        broken = deepcopy(register)
        change(broken["site_works"])
        with pytest.raises(ValueError):
            drafted_site_works(broken)


def test_quantities_keep_systems_apart_and_out_of_the_price(drafted):
    _, works = drafted
    totals = site_quantities(works)
    for system in ("drain", "supply"):
        measured = sum(math.dist(a, b) for p in works["pipes"] if p["system"] == system for a, b in pairwise(p["points"]))
        assert sum(row[4] for row in totals if row[0] == system) == pytest.approx(measured, abs=0.005)
    assert sum(row[3] for row in totals) == len(works["pipes"])
    book = openpyxl.Workbook()
    site_works_sheet(book, works)
    cells = [row for row in book["ระบบนอกบ้านรอตรวจ"].values]
    assert "ราคาดูงบทั้งหลัง" in cells[0][0]
    listed = {row[0]: row for row in cells if row[0] in {p["id"] for p in works["pipes"]}}
    assert {key: row[6] for key, row in listed.items()} == {p["id"]: p["length_m"] for p in works["pipes"]}
    assert {row[0] for row in cells} >= {n["id"] for n in works["nodes"]}
    assert not any("บาท" in str(value) for row in cells for value in row if value)
    from app.services.calculators.public_price_reference import equipment_price_snapshot

    before = deepcopy(works)
    assumption = equipment_price_snapshot()
    screen = grease_coordination(works)
    assert screen["status"] == "HOLD" and screen["connections"] == [("GT-01", "LAV")]
    assert screen["basis"] == assumption["version"]
    assert {equipment_price_snapshot(i)["grease_trap"]["litres"] for i in range(1, 6)} == {30}
    assert screen["assumed_l_per_sink"] == assumption["grease_trap"]["litres"] == 30
    assert screen["drainage_unit_lps"] == 0.8 and screen["volume_equivalent_s"] == 37.5
    text = " ".join(str(row[0]) for row in cells)
    assert "GT-01 ซิงก์ LAV" in text and "37.5 วินาที" in text and "ห้ามใช้เป็นเวลากัก" in text
    assert "ดินสมมติ" in text and "ทางเข้าซ่อม" in text and "ยังไม่ทราบระยะพ้นน้ำท่วม" in text
    gt = next(n for n in works["nodes"] if n["kind"] == "grease_trap")
    assert grease_coordination({"nodes": []}) is None
    assert "reason" in grease_coordination({"nodes": [gt, {**gt, "id": "GT-02"}]})
    second = {**gt, "id": "GT-02", "fixture_id": "sink-2"}
    multi = grease_coordination({"nodes": [gt, second]})
    assert len(multi["connections"]) == 2 and multi["volume_equivalent_s"] == 37.5
    assert before == works
    sized = {"nodes": [gt], "treatment": {"occupants": 6}}
    assert [grease_coordination({**sized, "treatment": {"occupants": n}})["guidance_l"] for n in (4, 5, 6, 10, 11, None)] == [
        170.0, 170.0, 340.0, 340.0, None, None]
    assert [grease_coordination({**sized, "treatment": {"occupants": n}})["household_l"] for n in (4, 5, 6, 10, 11)] == [
        15.0, 15.0, 30.0, 30.0, None]


def test_head_check_includes_the_tank_and_pump_pipes(drafted):
    _, works = drafted
    check = {"required_m": 10.0, "design_m": 12.0, "flow_lpm": 60.0, "assumed_inlet_length_m": 0.0}
    result = feed_head(works, check)
    assert 10.0 < result["head_with_site_feed_m"] and result["meets_design_head"] == (
        result["head_with_site_feed_m"] <= 12.0)
    assert feed_head(works, {**check, "design_m": 10.0})["meets_design_head"] is False
    assert feed_head(works, None) == {} and feed_head({"pipes": []}, check) == {}


@pytest.mark.parametrize("size", [A3, landscape(A3)])
def test_sheets_print_every_code_level_and_length(drafted, size):
    (rows, house, _, model, *_), works = drafted
    walls = [{"floor_id": "F1", "start_x_m": w["start_m"][0], "start_y_m": w["start_m"][1],
              "end_x_m": w["end_m"][0], "end_y_m": w["end_m"][1]} for w in house["walls"]]
    source = SimpleNamespace(project_name="Test", project_code="T-1", spec_json={"architecture_geometry": {
        "floors": [{"id": "F1", "floor_number": 1, "level_z_m": 0.5}], "walls": walls,
        "ancillary_geometry": {"site_boundary_vertices": rows}}})
    generator, header, buffer = PipeLayoutGenerator(), {"audit_tag": "audit"}, io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    draw_site_works_sheet(generator, c, *size, source, works, header, True, sheet_number=5, segments=model.segments)
    c.showPage()
    draw_site_system_views(generator, c, *size, source, works, model.segments, header, True, sheet_number=6)
    c.showPage()
    draw_site_profiles(generator, c, *size, source, works, header, True, sheet_number=7)
    c.save()
    with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        plan, views, profile = (" ".join(page.get_text().split()) for page in pdf)
        assert "/ GT-01" in plan and "/ ST-01" in plan
        main = next(seg for seg in model.segments if seg.segment_id == "STACK-OUT-01")
        cover = -max(main.elevations_m) - main.diameter_mm / 2000
        assert works["shallowest_drain_cover_m"] == pytest.approx(cover, abs=0.00051)
        assert f"{cover:.3f}" in plan
    for node in works["nodes"]:
        assert node["id"] in plan and f"{node['level_m']:+.3f}" in plan
        assert views.count(node["id"]) == 2
    for pipe in works["pipes"]:
        assert pipe["id"] in plan and f"{pipe['length_m']:.3f}" in plan
    for code in ("ST-01", "OUT-01", "WT-01", "PU-01", "IN-01", "SL-01", "V-02", "V-03", "V-04"):
        assert code in profile, code
    assert "HOLD" in views and "HOLD" in profile
