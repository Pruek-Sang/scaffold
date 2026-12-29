"""Terrace edge, deck water and utility room details of A-11 (BIM124 B10A)."""
from __future__ import annotations

import copy
import io
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.terrace_deck import guard_bays, ponding_minutes, terrace_decks
from app.services.calculators.utility_room import utility_rooms
from app.services.generators.arch_furniture_layout import utility_counter
from app.services.generators.open_area_sheets import deck_notes, draw_open_area_sheets, utility_notes


def _room(key: str, floor: str, kind: str, box: tuple[float, float, float, float]) -> dict[str, Any]:
    x0, y0, x1, y1 = box
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    names = ("front", "right", "back", "left")
    return {
        "room": {"id": key, "floor_id": floor, "room_type": kind, "name": key.title()},
        "boundaries": [{"room_id": key, "vertex_order": i, "x_m": x, "y_m": y} for i, (x, y) in enumerate(corners)],
        "walls": [{"id": f"{key}-{name}", "floor_id": floor, "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0],
                   "end_y_m": b[1], "thickness_m": 0.1} for name, a, b in zip(names, corners, corners[1:] + corners[:1])]}


def _opening(key: str, room: str, wall: str, kind: str, start: float, width: float, height: float, sill: float,
             subtype: str = "single_swing", other: str | None = None) -> dict[str, Any]:
    return {"id": key, "room_id": room, "connects_to_room_id": other, "wall_segment_id": f"{room}-{wall}",
            "opening_type": kind, "opening_subtype": subtype, "position_along_wall_m": start, "width_m": width,
            "height_m": height, "sill_height_m": sill, "swing_side": "left" if kind == "door" else None,
            "swing_direction": "inward" if kind == "door" else None}


def _geometry(parts: list[dict[str, Any]], openings: list[dict[str, Any]], **ancillary: Any) -> dict[str, Any]:
    return {"floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15},
                       {"id": "f2", "floor_number": 2, "level_z_m": 3.0, "slab_thickness_m": 0.15}],
            "rooms": [p["room"] for p in parts], "boundaries": [b for p in parts for b in p["boundaries"]],
            "walls": [w for p in parts for w in p["walls"]], "openings": openings, "ancillary_geometry": ancillary}


def _beam(code: str, start: tuple[float, float], end: tuple[float, float], width: float) -> dict[str, Any]:
    return {"id": code, "beam_code": code, "floor_number": 2, "start_x_m": start[0], "start_y_m": start[1],
            "end_x_m": end[0], "end_y_m": end[1], "width_m": width, "depth_m": 0.5, "top_z_m": 3.0}


def _deck_house() -> dict[str, Any]:
    """A 4 x 4 m deck over a carport. The roof covers the last metre in front of the door."""
    roof = [[-1000.0, 3000.0, 6000.0], [5000.0, 3000.0, 6000.0], [5000.0, 9000.0, 7000.0], [-1000.0, 9000.0, 7000.0]]
    return _geometry(
        [_room("carport", "f1", "parking", (0, 0, 4, 4)), _room("deck", "f2", "terrace", (0, 0, 4, 4))],
        [_opening("edge", "deck", "front", "opening", 0.1, 3.8, 2.8, 0.2, "terrace_open_side"),
         _opening("door", "deck", "back", "door", 1.5, 0.9, 2.0, 0.0)],
        beams_v2=[_beam("B2-01", (0, 0), (4, 0), 0.15)], columns_v2=[],
        roof_planes=[{"id": "p", "properties": {
            "solved_geometry": {"boundary_mm": roof},
            "drainage_hydraulics": {"rainfall_intensity_mm_h": 150.0, "basis_ref": "station"}}}])


def test_deck_reports_the_water_that_the_curb_holds_back() -> None:
    (deck,) = terrace_decks(_deck_house())
    # 3.9 m inside the wall faces, and three of four metres without a roof.
    assert (deck["area_m2"], deck["clear_m2"], deck["open_to_sky_m2"]) == (16.0, 15.21, 12.0)
    assert deck["flow_lpm"] == 30.0  # 12 m2 x 150 mm/h / 60
    assert ponding_minutes(200, deck) == 101.4  # 3042 litres at 30 litres per minute
    codes = {row["code"]: row["value"] for row in deck["open"]}
    assert codes["water_over_sill"] == 200.0 and codes["no_step"] == 0.0 and codes["no_outlet"] == 30.0
    (edge,) = deck["edges"]
    assert (edge["curb_mm"], edge["guard_top_mm"], edge["opening_mm"]) == (200.0, 1100.0, 3800.0)
    assert (edge["bays"], edge["post_spacing_mm"], edge["beam"]["code"]) == (2, 1900.0, "B2-01")
    assert deck["below"] == ["Carport"]


def test_draft_fall_runs_from_the_door_to_outlets_clear_of_the_beams() -> None:
    (deck,) = terrace_decks(_deck_house())
    draft = deck["draft"]
    assert draft["fall_direction_xy"] == [0.0, -1.0]
    assert draft["outlets_mm"] == [[200.0, 200.0], [3800.0, 200.0]]
    assert (draft["fall_run_mm"], draft["fall_mm"]) == (3750.0, 37.5)
    assert (draft["finish_at_door_mm"], draft["finish_at_outlet_mm"]) == (2950.0, 2912.5)
    assert draft["slab_drop_mm"] == 127.5  # 50 step + 37.5 fall + 40 finish
    assert draft["waterproof_m2"] == 18.33  # 15.21 floor + 15.6 m of upstand, 0.2 high

    house = _deck_house()
    house["ancillary_geometry"]["beams_v2"].append(_beam("B2-02", (0, 0), (0, 4), 0.5))
    (moved,) = terrace_decks(house)
    # The beam face is at 250. The body needs 57 and 50 clear, so the first 25 mm step is 375.
    assert moved["draft"]["outlets_mm"] == [[375.0, 200.0], [3800.0, 200.0]]


def test_a_threshold_or_a_missing_curb_changes_the_findings() -> None:
    house = _deck_house()
    house["openings"][1]["sill_height_m"] = 0.25
    (raised,) = terrace_decks(house)
    assert not {"water_over_sill", "no_step"} & {row["code"] for row in raised["open"]}
    assert "no_outlet" not in {row["code"] for row in terrace_decks(house, frozenset({"deck"}))[0]["open"]}
    house["openings"].pop(0)
    assert terrace_decks(house) == []
    bare = _deck_house()
    bare["openings"].pop(1)
    (no_door,) = terrace_decks(bare)
    assert no_door["draft"] is None and no_door["below"] == [] and deck_notes(no_door)


def test_model_does_not_change_its_source() -> None:
    house = _deck_house()
    before = copy.deepcopy(house)
    terrace_decks(house)
    utility_rooms(house, [], [])
    assert house == before


@pytest.mark.parametrize(("length", "bays"), [(5560.0, 3), (3800.0, 2), (500.0, 1)])
def test_guard_bays_follow_the_drawn_posts(length: float, bays: int) -> None:
    assert guard_bays(length) == bays


DEVICES = [
    {"id": "d1", "label": "R-1", "device_type": "receptacle", "room_id": "utility", "x_mm": 700.0, "y_mm": 2000.0,
     "mounting_height_mm": 300.0},
    {"id": "d2", "label": "R-2", "device_type": "receptacle", "room_id": "utility", "x_mm": 700.0, "y_mm": 100.0,
     "mounting_height_mm": 300.0},
    {"id": "d3", "label": "R-3", "device_type": "receptacle", "room_id": "other", "x_mm": 700.0, "y_mm": 2000.0,
     "mounting_height_mm": 300.0}]
ROUTES = [
    {"route_id": "cold", "route_type": "supply_cold", "floor_number": 1, "diameter_mm": 20.0,
     "vertices": [{"x_mm": -500.0, "y_mm": 1000.0}, {"x_mm": 2000.0, "y_mm": 1000.0}]},
    {"route_id": "waste", "route_type": "drainage", "floor_number": 1, "diameter_mm": 50.0,
     "vertices": [{"x_mm": 1700.0, "y_mm": 0.0}, {"x_mm": 1700.0, "y_mm": 2000.0}]},
    {"route_id": "above", "route_type": "drainage", "floor_number": 2, "diameter_mm": 100.0,
     "vertices": [{"x_mm": 0.0, "y_mm": 1000.0}, {"x_mm": 1200.0, "y_mm": 1000.0}]}]


def _utility_house(*, side_doors: bool) -> dict[str, Any]:
    """A room of 1.2 x 2.2 m between wall centres, 1.1 x 2.1 m between faces."""
    doors = ([_opening("d-right", "utility", "right", "door", 0.65, 0.9, 2.0, 0.0),
              _opening("d-left", "utility", "left", "door", 0.65, 0.9, 2.0, 0.0)] if side_doors
             else [_opening("d-front", "utility", "front", "door", 0.15, 0.9, 2.0, 0.0)])
    if not side_doors:
        doors[0]["swing_direction"] = "outward"
    return _geometry([_room("utility", "f1", "utility", (0, 0, 1.2, 2.2))],
                     [*doors, _opening("w", "utility", "back", "window", 0.2, 0.8, 1.2, 0.9, "sliding")])


def test_machine_does_not_fit_between_two_side_doors() -> None:
    (room,) = utility_rooms(_utility_house(side_doors=True), DEVICES, ROUTES)
    # The doors stand 650 from each end wall centre, so 600 is free. The search moves in steps of 25.
    assert room["clear_m2"] == 2.31
    for option in room["machine"].values():
        assert (option["depth_mm"], option["fits"], option["short_mm"]) == (600.0, False, 50.0)
    assert any("วางไม่ได้" in note for note in utility_notes(room))


def test_machine_fits_where_the_door_opens_outward() -> None:
    (room,) = utility_rooms(_utility_house(side_doors=False), DEVICES, ROUTES)
    for option in room["machine"].values():
        assert option["fits"] and option["short_mm"] == 0.0
        x0, y0, x1, y1 = option["box_mm"]
        assert (x1 - x0, y1 - y0) == (600.0, 650.0) and y1 == 2150.0
    # The door fills the front wall, so the counter leaves a back corner for the machine.
    (counter,) = room["counters"]
    assert counter["box_mm"][2] - counter["box_mm"][0] == pytest.approx(355)


@pytest.mark.parametrize(("start", "fits"), [(0.65, False), (0.725, True)])
def test_two_side_doors_leave_a_front_corner_once_they_start_behind_the_machine(start: float, fits: bool) -> None:
    house = _utility_house(side_doors=True)
    for opening in house["openings"]:
        if opening["opening_type"] == "door":
            # The left wall runs from the back to the front.
            opening["position_along_wall_m"] = start if opening["id"] == "d-right" else 2.2 - start - 0.9
    (room,) = utility_rooms(house, [], [])
    # Walls of 100 mm leave 675 clear in front of the doors, so only the shifted doors make room for 650.
    assert room["machine"]["with_counter"]["fits"] is fits
    (counter,) = room["counters"]
    assert counter["box_mm"][2] - counter["box_mm"][0] == pytest.approx(960)


@pytest.mark.parametrize("unit", [1.0, 1000.0])
def test_utility_counter_mirrors_with_the_house(unit: float) -> None:
    from shapely.affinity import scale
    from shapely.geometry import Polygon

    # An outward door across the front wall, with its hinge on the right.
    leaf = Polygon([(1.075, 0.0), (0.175, 0.0), (0.45, -0.64), (1.075, -0.9)])
    mirrored = scale(leaf, -1, 1, origin=(0.625, 0))
    left, low, width, depth = (v / unit for v in utility_counter(
        0, 0, 1.25 * unit, 2.15 * unit, [scale(leaf, unit, unit, origin=(0, 0))], unit=unit))
    other = [v / unit for v in utility_counter(
        0, 0, 1.25 * unit, 2.15 * unit, [scale(mirrored, unit, unit, origin=(0, 0))], unit=unit)]
    assert (left, width) == (pytest.approx(0.725), pytest.approx(0.405))
    assert other == pytest.approx([1.25 - left - width, low, width, depth])


@pytest.mark.parametrize("mirror", [False, True])
def test_hip_side_doors_move_together_for_the_machine(mirror: bool) -> None:
    from uuid import uuid4

    from app.services.calculators.layout_engine import RoomLayout
    from app.services.calculators.opening_layout import DerivedOpening
    from app.services.pilot_layout import _clear_washer_corner

    floor = uuid4()
    bath, utility, kitchen = (
        RoomLayout(uuid4(), kind, x, 1.0, width, 2.2, width * 2.2, kind, floor)
        for kind, x, width in (("bathroom", 0.0, 2.0), ("utility", 2.0, 1.25), ("kitchen", 3.25, 2.5)))
    rooms = {room.room_id: room for room in (bath, utility, kitchen)}

    def door(host: RoomLayout, other: RoomLayout) -> DerivedOpening:
        return DerivedOpening(host.room_id, 2, "door", "single_swing", 0.9, 2.0, 0.0, 0.65, other.room_id, "inward", "left")

    doors = [door(bath, utility), door(utility, kitchen)]
    if mirror:
        doors.reverse()
    moved = {op.room_id: (op.position_along_wall_m, op.width_m) for op in _clear_washer_corner(doors, rooms, {})}
    # The bathroom leaf becomes shorter, so that it does not reach the toilet.
    assert moved == {bath.room_id: (0.725, 0.8), utility.room_id: (0.725, 0.9)}
    # A stair or a column in the way of one door keeps both as they were.
    assert _clear_washer_corner(doors, rooms, {(utility.room_id, 2): [(1.6, 1.7)]}) == doors
    assert _clear_washer_corner(doors[:1], rooms, {}) == doors[:1]


@pytest.mark.parametrize("mirror", [False, True])
def test_hip_bathroom_window_stands_behind_the_soil_pipe(mirror: bool) -> None:
    from uuid import uuid4

    from app.services.calculators.layout_engine import RoomLayout
    from app.services.pilot_layout import canonical_hip_spans, hip_openings

    floor = uuid4()
    width, depth = 10.35, 10.85
    rooms = [RoomLayout(uuid4(), name, width - right if mirror else left, front, round(right - left, 4),
                        round(back - front, 4), (right - left) * (back - front), kind, floor)
             for _, name, kind, left, front, right, back in canonical_hip_spans(width, depth, 5.8, 5.8, (2.52, 4.24))[0]]
    bath, = (room for room in rooms if room.room_type == "bathroom")
    side = 2 if mirror else 4

    def window(reserved: dict[Any, Any]) -> tuple[float, str | None]:
        rows = hip_openings(rooms, reserved, mirror, ground=True, frontage=0.0, height=2.4, partitions=None, targets=None,
                            fixed_frame=True)
        found, = (op for op in rows if op.room_id == bath.room_id and op.opening_type == "window")
        assert (found.wall_order, found.width_m, found.height_m, found.sill_height_m) == (side, 0.6, 0.6, 1.5)
        start = found.position_along_wall_m
        front = start if mirror else bath.length - start - found.width_m
        return round(front, 4), found.source_rule

    front, rule = window({})
    # The soil pipe stands at mid-wall, 1.10 m, or nearer the front. Its 114 mm body ends 43 mm before the window.
    assert front == pytest.approx(1.10 + 0.10) and rule == "SC-2F-HIP/soil-stack-window-v1"
    assert front - (1.10 + 0.057) == pytest.approx(0.043)
    corner = (2.055, 2.2) if mirror else (0.0, 0.145)
    assert window({(bath.room_id, side): [corner]})[0] == front
    # Where a reservation takes the back part of the wall, the window keeps the place it had.
    kept = (1.6, 2.2) if mirror else (0.0, 0.6)
    assert window({(bath.room_id, side): [kept]})[1] != rule


def test_utility_room_lists_its_own_devices_and_pipes_only() -> None:
    (room,) = utility_rooms(_utility_house(side_doors=True), DEVICES, ROUTES)
    assert [(d["id"], d["behind_counter"]) for d in room["devices"]] == [("d1", True), ("d2", False)]
    nearest = {p["system"]: (p["route_id"], p["distance_mm"]) for p in room["nearest_pipes"]}
    assert nearest == {"supply": ("cold", 0.0), "drain": ("waste", 500.0)}
    assert [(p["route_id"], p["line_mm"]) for p in room["pipes"]] == [("cold", [[0.0, 1000.0], [1200.0, 1000.0]])]
    notes = " ".join(utility_notes(room))
    assert "R-1 อยู่หลังเคาน์เตอร์" in notes and "ด้านบนเป็นหน้าต่าง" in notes and "R-2" not in notes


@pytest.mark.parametrize(("main", "branch"), [("a1", "b2"), ("b2", "a1")])
def test_largest_of_the_pipes_in_a_room_is_named_whatever_its_id(main: str, branch: str) -> None:
    routes = [{**ROUTES[0], "route_id": branch}, {**ROUTES[0], "route_id": main, "diameter_mm": 32.0}]
    (room,) = utility_rooms(_utility_house(side_doors=True), DEVICES, routes)
    assert [(p["route_id"], p["dn_mm"], p["distance_mm"]) for p in room["nearest_pipes"]] == [(main, 32.0, 0.0)]


def _draw(decks: list[dict[str, Any]], rooms: list[dict[str, Any]], total: int) -> tuple[list[dict[str, Any]], list[str]]:
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    c.drawString(20, 20, "cards")
    pages = draw_open_area_sheets(c, landscape(A3), "audit", decks, rooms, project_name="Test", project_code="T",
                                  first_page=2, total=total)
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        return pages, [" ".join(page.get_text().split()) for page in doc]


def test_sheets_show_levels_and_keep_their_page_numbers() -> None:
    decks = terrace_decks(_deck_house())
    rooms = utility_rooms(_utility_house(side_doors=True), DEVICES, ROUTES)
    pages, texts = _draw(decks, rooms, 3)
    assert [(p["page"], p["kind"]) for p in pages] == [(2, "terrace"), (3, "utility")] and len(texts) == 3
    for token in ("TERRACE PLAN", "+3.200", "+4.100", "B2-01", "DN100", "+2.950", "1100"):
        assert token in texts[1], token
    for token in ("R-1", "R-2", "DN20", "DN50", "600×600", "850", "900"):
        assert token in texts[2], token
    assert pages[0]["opening_ids"] == ["edge"] and pages[1]["behind_counter"] == ["d1"]
    with pytest.raises(ValueError, match="sheet count"):
        _draw(decks, rooms, 4)
    assert _draw([], [], 1) == ([], ["cards"])
