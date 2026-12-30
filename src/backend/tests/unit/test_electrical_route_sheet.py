"""The conduit follows one run per storey and one riser, and every document reads the same legs."""
from __future__ import annotations

import io
import uuid
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest
from openpyxl import Workbook
from reportlab.lib.pagesizes import A3, landscape, portrait
from reportlab.pdfgen import canvas
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.branch_route import ceiling_run_levels, measure_branch, segment_totals, verify_branch_routes
from app.services.electrical_clearance_review import (
    conduit_meets,
    conduits_below_ceiling,
    floor_openings,
    meet_limits,
    meet_summary,
    plan_anchors,
    water_axes,
)
from app.services.electrical_route_review import conduit_axes, route_holds, route_legs, routed_circuits
from app.services.generators.electrical_route_sheet import (
    SHEET_NAME,
    WAITING,
    _meet_sets,
    _name_spot,
    draw_route_page,
    electrical_route_book_sheet,
    route_pages,
)

NO_WATER: dict[str, Any] = {"pipes": [], "unchecked": [], "available": False}
PANEL = {"panel_id": "LP-1", "floor_id": "a", "x_m": 0.0, "y_m": 0.0, "mounting_height_m": 1.5}
FLOORS = [{"id": "a", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15},
          {"id": "b", "floor_number": 2, "level_z_m": 3.2, "slab_thickness_m": 0.15}]


def _device(uid: str, kind: str, circuit: str, floor: str, x: float, y: float, z: float, **extra: Any) -> dict[str, Any]:
    return {"id": uid, "label": uid, "type": kind, "circuit_id": circuit, "floor_id": floor,
            "x_m": x, "y_m": y, "mounting_height_m": z, **extra}


DEVICES = [
    _device("SW-1", "switch", "C-01", "a", 2, 0, 1.2, controlled_device_ids=["L-1", "L-2"]),
    _device("L-1", "light", "C-01", "a", 2, 2, 2.6),
    _device("L-2", "light", "C-01", "a", 5, 2, 2.6),
    _device("S-1", "receptacle", "C-02", "b", 4, 0, 0.3),
    _device("S-2", "receptacle", "C-02", "b", 4, 3, 0.3),
    _device("S-3", "receptacle", "C-02", "b", 8, 0, 0.3),
    _device("SW-3", "switch", "C-03", "b", 1, 0, 1.2, controlled_device_ids=["L-3"]),
    _device("L-3", "light", "C-03", "b", 1, 1, 2.7),
]


def _walls(floor: str) -> list[dict[str, Any]]:
    corners = [(0.0, 0.0), (8.0, 0.0), (8.0, 4.0), (0.0, 4.0)]
    return [{"floor_id": floor, "room_id": f"room-{floor}", "start_x_m": p[0], "start_y_m": p[1],
             "end_x_m": q[0], "end_y_m": q[1], "thickness_m": 0.1}
            for p, q in zip(corners, corners[1:] + corners[:1])]


def _beam(code: str, start: tuple[float, float], end: tuple[float, float]) -> dict[str, Any]:
    return {"id": code, "beam_code": code, "floor_number": 2, "start_x_m": start[0], "start_y_m": start[1],
            "end_x_m": end[0], "end_y_m": end[1], "width_m": 0.2, "depth_m": 0.45, "top_z_m": 3.2}


@pytest.fixture
def source() -> SimpleNamespace:
    runs = ceiling_run_levels(DEVICES, PANEL, FLOORS)
    levels = {f["id"]: f["level_z_m"] for f in FLOORS}
    circuits = []
    for cid, kind, count in (("C-01", "lighting", 2), ("C-02", "receptacle", 3), ("C-03", "lighting", 1)):
        circuit: dict[str, Any] = {"circuit_id": cid, "type": kind, "quantity": count, "conductor_count": 3,
                                   "conduit_size_mm": 20}
        circuit["branch_route"] = measure_branch(
            circuit, PANEL, [d for d in DEVICES if d["circuit_id"] == cid], levels, runs)
        circuit["route_length_m"] = round(circuit["branch_route"]["longest_m"], 2)
        circuits.append(circuit)
    electrical = {"service_panel_placement": PANEL, "coordination_devices": deepcopy(DEVICES), "circuits": circuits,
                  "branch_run_levels": runs, "branch_route_version": 1}
    geometry = {
        "design_run_id": str(uuid.UUID(int=4)), "floors": FLOORS, "walls": _walls("a") + _walls("b"),
        "rooms": [{"id": "room-a", "name": "Living Room"}, {"id": "room-b", "name": "Bedroom 1"}],
        # The first beam stands over the panel. The second only crosses above the lower run.
        "ancillary_geometry": {"beams_v2": [_beam("B2-01", (-1, 0), (8, 0)), _beam("B2-02", (4, 0.5), (4, 4))]},
    }
    return SimpleNamespace(calc_results={"electrical": electrical}, spec_json={"architecture_geometry": geometry},
                           project_name="Demo", project_code="P-1")


def _parts(source: SimpleNamespace) -> tuple[dict[str, Any], dict[str, Any]]:
    return source.calc_results["electrical"], source.spec_json["architecture_geometry"]


def test_run_level_stays_over_lamps_and_under_the_slab() -> None:
    assert ceiling_run_levels(DEVICES, PANEL, FLOORS) == {"a": 2.7, "b": 2.8}
    high = [{**d, "mounting_height_m": 2.98} if d["id"] == "L-1" else d for d in DEVICES]
    assert ceiling_run_levels(high, PANEL, FLOORS)["a"] == 3.0
    # A wired storey without a lamp level keeps the earlier layout for the whole Run.
    assert ceiling_run_levels([d for d in DEVICES if d["circuit_id"] != "C-03"], PANEL, FLOORS) == {}


def test_takeoff_counts_shared_conduit_once_and_every_conductor(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    lamps, sockets, upper = (c["branch_route"] for c in electrical["circuits"])
    assert sockets["path_lengths_m"] == pytest.approx({"S-1": 11.0, "S-2": 14.0, "S-3": 15.0})
    assert (sockets["conduit_m"], sockets["wire_m"]) == pytest.approx((23.0, 69.0))
    assert (sockets["shared_m"], sockets["individual_m"]) == pytest.approx((8.5, 14.5))
    assert sockets["riser"] == {"id": "ER-1", "from_z": 27000, "to_z": 60000, "conductors": 3}
    assert sockets["boxes"] == [[40000, 0, 60000]]
    # The feed and the switched wires share the drop to the switch: one conduit with six wires.
    assert lamps["path_lengths_m"] == pytest.approx({"L-1": 8.3, "L-2": 11.3})
    assert (lamps["conduit_m"], lamps["wire_m"], lamps["peak_conductors"]) == (
        pytest.approx(11.9), pytest.approx(40.2), 6)
    assert lamps["riser"] is None and upper["riser"]["id"] == "ER-1"
    for route in (lamps, sockets, upper):
        assert segment_totals(route["segments"]) == (route["conduit_m"], route["wire_m"], route["peak_conductors"])
        assert route["shared_m"] + route["individual_m"] == pytest.approx(route["conduit_m"])
        # A level conduit exists only on the run of a storey, never at socket height through a doorway.
        assert {s["from"][2] for s in route["segments"] if s["from"][2] == s["to"][2]} <= {27000, 60000}
    verify_branch_routes(electrical, geometry)


def test_replay_rejects_another_run_level(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    for stale in ({"a": 2.6, "b": 2.8}, {}):
        with pytest.raises(ValueError, match="run level"):
            verify_branch_routes({**electrical, "branch_run_levels": stale}, geometry)
    with pytest.raises(ValueError, match="stale branch route"):
        verify_branch_routes({k: v for k, v in electrical.items() if k != "branch_run_levels"}, geometry)


def test_legs_reach_every_device_from_the_panel(source: SimpleNamespace) -> None:
    electrical, _ = _parts(source)
    sockets = electrical["circuits"][1]
    legs = route_legs(sockets, electrical)
    assert [(leg["from"], leg["to"]) for leg in legs[:3]] == [
        ("LP-1", "ER-1 ล่าง"), ("ER-1 ล่าง", "ER-1 บน"), ("ER-1 บน", "JB-02-1")]
    assert [leg["length_m"] for leg in legs[:3]] == pytest.approx([1.2, 3.3, 4.0])
    assert {leg["to"]: leg["length_m"] for leg in legs[3:]} == pytest.approx({"S-1": 2.5, "S-2": 5.5, "S-3": 6.5})
    assert [leg["shared"] for leg in legs] == [True] * 3 + [False] * 3
    for circuit in electrical["circuits"]:
        rows = route_legs(circuit, electrical)
        assert sum(leg["length_m"] for leg in rows) == pytest.approx(circuit["branch_route"]["conduit_m"])
        reached = {name for leg in rows for name in (leg["from"], leg["to"])}
        assert set(circuit["branch_route"]["terminals"]) <= reached
    axes = conduit_axes(electrical)
    assert {row["layer"] for row in axes} == {"lighting", "power"} and axes[0]["points"][0] == [0.0, 0.0, 1.5]


def test_broken_or_earlier_routes_are_not_drawn(source: SimpleNamespace) -> None:
    electrical, _ = _parts(source)
    circuit = deepcopy(electrical["circuits"][1])
    circuit["branch_route"]["boxes"] = []
    with pytest.raises(ValueError, match="unnamed conduit end"):
        route_legs(circuit, electrical)
    levels = {f["id"]: f["level_z_m"] for f in FLOORS}
    earlier = {**circuit, "branch_route": measure_branch(
        circuit, PANEL, [d for d in DEVICES if d["circuit_id"] == "C-02"], levels)}
    assert "boxes" not in earlier["branch_route"] and earlier["branch_route"]["method"] == "provisional_zxy"
    source.calc_results["electrical"] = {**electrical, "circuits": [earlier]}
    assert routed_circuits(source.calc_results["electrical"]) == [] and route_pages(source) == []


def test_beams_in_the_way_are_listed_not_hidden(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    row, = meet_summary(conduit_meets(electrical, geometry, NO_WATER))
    assert (row["name"], row["circuits"], row["upright"], row["axis_inside"]) == ("B2-01", ["C-02", "C-03"], True, True)
    assert row["bottom_m"] == pytest.approx(2.75) and row["clearance_mm"] == pytest.approx(-10)
    slab, = floor_openings(electrical, geometry)
    assert (slab["floor_number"], slab["circuits"], slab["conduits"]) == (2, ["C-02", "C-03"], [(20.0, 2)])
    assert any("ER-1" in text for text in route_holds(electrical["circuits"], electrical))


def test_a_conduit_surface_counts_although_its_axis_is_clear(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    lamps = {**electrical, "circuits": electrical["circuits"][:1]}  # The level run is at 2.700 with a 10 mm radius.

    def meets(bottom: float) -> list[dict[str, Any]]:
        beam = {**_beam("B2-03", (-1, 0), (8, 0)), "depth_m": 3.2 - bottom}
        return conduit_meets(lamps, {**geometry, "ancillary_geometry": {"beams_v2": [beam]}}, NO_WATER)

    assert meets(2.72) == []
    touch, overlap, inside = (min(meets(z), key=lambda r: r["clearance_mm"]) for z in (2.71, 2.705, 2.6))
    assert (touch["clearance_mm"], touch["axis_inside"]) == (pytest.approx(0, abs=0.05), False)
    assert (overlap["clearance_mm"], overlap["axis_inside"]) == (pytest.approx(-5), False)
    assert inside["axis_inside"] and overlap["leg_id"] in {row["id"] for row in conduit_axes(lamps)}


def _pipe(uid: str, points: list[tuple[float, float, float]], size: float = 32.0, known: bool = True) -> dict[str, Any]:
    return {"id": uid, "system": "supply", "outside_mm": size, "outside_known": known, "points": points, "site": False}


def test_water_pipes_are_compared_in_three_dimensions(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    clear = {**geometry, "ancillary_geometry": {"beams_v2": []}}
    water = {"available": True, "unchecked": ["RISER-X"], "pipes": [
        _pipe("CROSS-ABOVE", [(1.0, -1.0, 2.9), (1.0, 1.0, 2.9)]),  # Crosses in plan, 200 mm higher.
        _pipe("CROSS-SKIN", [(1.0, -1.0, 2.725), (1.0, 1.0, 2.725)]),  # 25 mm between axes, 26 mm needed.
        _pipe("UPRIGHT", [(4.0, 3.0, 5.0), (4.0, 3.0, 7.0)], known=False),
    ]}
    rows = {row["name"]: row for row in meet_summary(conduit_meets(electrical, clear, water))}
    assert set(rows) == {"CROSS-SKIN", "UPRIGHT"}
    assert rows["CROSS-SKIN"]["clearance_mm"] == pytest.approx(-1) and rows["CROSS-SKIN"]["circuits"] == ["C-01"]
    assert rows["CROSS-SKIN"]["xyz_m"] == pytest.approx((1.0, 0.0, 2.7))
    limits = " ".join(meet_limits(water))
    assert "1 เส้น ยังไม่ได้เทียบ" in limits and "1 เส้นใช้ขนาดเรียก" in limits
    missing = water_axes(SimpleNamespace(calc_results={"electrical": electrical}))
    assert not missing["available"] and "ยังไม่ได้เทียบท่อน้ำ" in " ".join(meet_limits(missing))


@pytest.mark.parametrize("size", [landscape(A3), portrait(A3)])
def test_sheets_name_the_same_circuits_boxes_and_totals(source: SimpleNamespace, size: tuple[float, float]) -> None:
    pages = route_pages(source)
    assert [(p["kind"], [c["circuit_id"] for c in p["circuits"]]) for p in pages] == [
        ("plan", ["C-01"]), ("plan", ["C-03"]), ("plan", ["C-02"]), ("riser", ["C-01", "C-02", "C-03"]),
        ("meets", ["C-01", "C-02", "C-03"])]
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    scales = []
    for index, page in enumerate(pages, start=1):
        scales.append(draw_route_page(c, size, source, page, audit_tag="AUDIT", is_prelim=True, sheet_no=f"E-04 ({index}/5)"))
        c.showPage()
    c.save()
    assert all(scales[:3]) and scales[3:] == [None, None]
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        texts = [page.get_text() for page in pdf]
    assert "JB-01-1" in texts[0] and "LP-1" in texts[0]
    assert "JB-02-1" in texts[2] and "ER-1" in texts[2]
    for value in ("23.00", "69.00", "8.50", "14.50", "2x20", "+3.200"):
        assert value in texts[3], value
    for value in ("B2-01", "+2.750", "C-02 C-03", "-10.0"):
        assert value in " ".join(texts[4].split()), value


@pytest.mark.parametrize("size", [landscape(A3), portrait(A3)])
def test_riser_sums_net_conduit_by_size_without_repeating_shared_legs(source: SimpleNamespace, size) -> None:
    circuits = source.calc_results["electrical"]["circuits"]
    circuits[1]["conduit_size_mm"] = 25
    riser, = [page for page in route_pages(source) if page["kind"] == "riser"]
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    draw_route_page(c, size, source, riser, audit_tag="AUDIT", is_prelim=True, sheet_no="E-04")
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        lines = [s.strip() for s in pdf[0].get_text().splitlines()]
    for diameter, group in ((20, [circuits[0], circuits[2]]), (25, [circuits[1]])):
        routes = [row["branch_route"] for row in group]
        shared = sum(r["shared_m"] for r in routes)
        individual = sum(r["individual_m"] for r in routes)
        wire = sum(r["wire_m"] for r in routes)
        expected = [str(diameter), str(len(group)), f"{shared:.2f}", f"{individual:.2f}",
                    f"{shared + individual:.2f}", f"{wire:.2f}"]
        assert sum(lines[i:i + 6] == expected for i in range(len(lines))) == 1


def test_a_room_name_leaves_the_lamp_and_the_conduit_clear() -> None:
    room = box(0, 0, 120, 80)
    assert _name_spot(room, 20, LineString()) == (60, 40)
    lamp = unary_union([box(55, 35, 65, 45), LineString([(60, 40), (60, 80)])])
    x, y = _name_spot(room, 20, lamp)
    name = box(x - 20, y - 7, x + 20, y + 8)
    assert room.covers(name) and name.disjoint(lamp)
    # An L-shaped room keeps its name inside its own walls.
    corner = Polygon([(0, 0), (120, 0), (120, 80), (80, 80), (80, 30), (0, 30)])
    x, y = _name_spot(corner, 15, box(55, 35, 65, 45))
    assert corner.covers(box(x - 15, y - 7, x + 15, y + 8))
    # A room without a clear spot still shows its name in the middle.
    assert _name_spot(box(0, 0, 30, 12), 20, box(0, 0, 30, 12)) == (15, 6)


def test_many_meetings_share_sheets_without_losing_a_row() -> None:
    rows = [{"kind": "beam", "name": f"B2-{n:02d}", "circuits": [f"C-{i:02d}" for i in range(1, 22)]} for n in range(12)]
    sets = _meet_sets(rows)
    assert len(sets) > 1 and [row for part in sets for row in part] == rows
    assert _meet_sets([]) == [[]]


def test_boq_sheet_lists_legs_outside_the_price(source: SimpleNamespace) -> None:
    electrical, geometry = _parts(source)
    book = Workbook()
    electrical_route_book_sheet(book, electrical, geometry)
    rows = list(book[SHEET_NAME].iter_rows(values_only=True))
    legs = [r for r in rows if r[0] == "C-02" and r[12] in ("ร่วม", "เดี่ยว")]
    assert len(legs) == 6 and sum(r[6] for r in legs) == pytest.approx(23.0)
    assert any(r[:5] == ("JB-02-1", "C-02", 4.0, 0.0, 6.0) for r in rows)
    met = [r for r in rows if r[1] == "B2-01"]
    assert {r[0].split(":")[0] for r in met} == {"C-02", "C-03"} and all(r[3] == "B2-01" and r[7] <= 0 for r in met)
    assert any(r[:3] == ("ER-1", 2, 3.2) for r in rows)
    empty = Workbook()
    electrical_route_book_sheet(empty, {}, {})
    assert SHEET_NAME not in empty.sheetnames


@pytest.mark.parametrize("beams", [True, False], ids=["with-meetings", "clean"])
def test_pieces_below_a_ceiling_wait_for_coordination(source: SimpleNamespace, beams: bool) -> None:
    electrical, geometry = _parts(source)
    if not beams:
        geometry["ancillary_geometry"]["beams_v2"] = []
    # The lower storey runs at 2.700 m. Half of its room has a ceiling above that level.
    electrical["branch_obstacles"] = {"ceilings": [
        {"id": "f:1", "room_id": "room-a", "beam_id": None, "board_mm": 9, "box": [30000, 0, 0, 80000, 40000, 28090]}]}
    found = conduits_below_ceiling(electrical, geometry)
    assert found and {r["room"] for r in found} == {"Living Room"} and all(r["xyz_m"][2] == 2.7 for r in found)
    # The underside of the 32 mm envelope is 116 mm lower than the ceiling at 2.800 m.
    assert {r["below_ceiling_mm"] for r in found} == {116.0}
    # Each piece names both ends of its conduit and the nearest wall, so it can be found on site.
    assert all(r["from"] and r["to"] and r["wall"]["gap_mm"] >= 0 for r in found)
    geometry["walls"][0]["id"] = "wall-1"
    electrical["coordination_devices"][3].update(host_wall_id="wall-1", y_m=0.14)
    assert plan_anchors(electrical, geometry) == [("receptacle", 90, 1)]

    pages = [page for page in route_pages(source) if page["kind"] == "meets"]
    assert len(pages) == (2 if beams else 1)
    # A toilet is drawn as a tank and a bowl. The outlet behind both of them is one outlet.
    behind = [{"piece": "Water closet WC-1", "label": label, "level_m": 0.3} for label in ("R-C-07-1", "R-C-07-1", "R-C-07-2")]
    pages[-1]["covered"] = behind
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=landscape(A3))
    for page in pages:
        draw_route_page(c, landscape(A3), source, page, audit_tag="AUDIT", is_prelim=True, sheet_no="E-04")
        c.showPage()
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        texts = [" ".join(page.get_text().split()) for page in pdf]
    assert WAITING in texts[-1] and texts[-1].count("116.0") == len(found) and "90 มม." in texts[-1]
    assert [texts[-1].count(label) for label in ("R-C-07-1 (0.30)", "R-C-07-2 (0.30)")] == [1, 1]
    assert ("ไม่พบแนวท่อแตะตัวคานคอนกรีต" in " ".join(texts)) is not beams
    book = Workbook()
    electrical_route_book_sheet(book, electrical, geometry)
    rows = [r for r in book[SHEET_NAME].iter_rows(values_only=True) if r[8] == WAITING]
    assert all(str(r[11]).startswith("ผนัง ") for r in rows)
    assert [(r[0], r[2], r[7]) for r in rows] == [(r["leg_id"], r["room"], r["below_ceiling_mm"]) for r in found]


def test_a_run_without_ceilings_says_they_were_not_compared(source: SimpleNamespace) -> None:
    assert conduits_below_ceiling(*_parts(source)) is None
    page, = [page for page in route_pages(source) if page["kind"] == "meets"]
    assert any("ยังไม่ได้เทียบท่อกับผิวฝ้า" in text for text in page["limits"])
