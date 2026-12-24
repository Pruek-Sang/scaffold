"""Stair levels, open edges and draft guards of A-11 (BIM124 B10B)."""
from __future__ import annotations

import io
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.stair_detail import stair_details
from app.services.calculators.stair_geometry import solve_u_stair
from app.services.generators.stair_detail_sheet import draw_stair_sheets, stair_notes


def _house(*, rotation: int = 0, mirror: bool = False, closed: bool = False, sill: float = 1.1) -> dict[str, Any]:
    """A walled two-storey stair: a door at the foot, a door beside the top landing and a window behind the turn."""
    stair = solve_u_stair(bottom_level_mm=0, top_level_mm=3200, origin_x_mm=1000, origin_y_mm=2000, rotation_deg=rotation,
                          mirror_x=mirror, default_framing_allowance_mm=110, default_guard_allowance_mm=50,
                          default_guard_post_setback_mm=25)
    box = stair["reservation_mm"]
    x0, y0, x1, y1 = box["x"], box["y"], box["x"] + box["width"], box["y"] + box["length"]
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sides = [LineString([a, b]) for a, b in zip(corners, corners[1:] + corners[:1])]
    middle = {r["id"]: Polygon([p[:2] for p in r["vertices_mm"]]).centroid for r in stair["landings"]}

    def beside(name: str, rank: int) -> int:
        return sorted(range(4), key=lambda i: sides[i].distance(middle[name]))[rank]

    walls = [{"id": f"{floor}-{i}", "floor_id": floor, "start_x_m": s.coords[0][0] / 1000, "start_y_m": s.coords[0][1] / 1000,
              "end_x_m": s.coords[1][0] / 1000, "end_y_m": s.coords[1][1] / 1000, "thickness_m": 0.15, "height_m": 3.05}
             for floor in ("f1", "f2") for i, s in enumerate(sides)]
    if closed:
        # A partition along the open side of the top landing.
        top = next(r for r in stair["landings"] if r["id"] == "LANDING-TOP")
        ring = Polygon([p[:2] for p in top["vertices_mm"]])
        edges = [LineString(pair) for pair in zip(ring.exterior.coords, ring.exterior.coords[1:])]
        edge = min(edges, key=lambda e: e.centroid.distance(middle["LANDING-BOTTOM"]))
        (ax, ay), (bx, by) = edge.coords
        walls.append({"id": "f2-partition", "floor_id": "f2", "start_x_m": ax / 1000, "start_y_m": ay / 1000,
                      "end_x_m": bx / 1000, "end_y_m": by / 1000, "thickness_m": 0.1, "height_m": 3.05})

    def opening(key: str, floor: str, side: int, at: Point, width: float, base: float, height: float,
                access: bool) -> dict[str, Any]:
        start = sides[side].project(at) / 1000 - width / 2
        return {"id": key, "wall_segment_id": f"{floor}-{side}", "position_along_wall_m": start, "width_m": width,
                "sill_height_m": base, "height_m": height, "opening_subtype": "stair_passage" if access else "sliding_window",
                "properties": {"stair_access": {"stair_shaft_id": "shaft"}} if access else {}}

    return {"floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0}, {"id": "f2", "floor_number": 2, "level_z_m": 3.2}],
            "walls": walls, "openings": [
                opening("foot", "f1", beside("LANDING-BOTTOM", 0), middle["LANDING-BOTTOM"], 1.0, 0.0, 3.0, True),
                opening("head", "f2", beside("LANDING-TOP", 1), middle["LANDING-TOP"], 1.0, 0.0, 3.0, True),
                opening("window", "f1", beside("LANDING-TURN", 0), middle["LANDING-TURN"], 1.8, sill, 1.5, False)],
            "ancillary_geometry": {"stair_shafts": [
                {"id": "shaft", "shaft_label": "STAIR-1", "properties": {"stair_geometry": stair}}]}}


def _clearance(house: dict[str, Any], shaft: str = "shaft") -> dict[str, Any]:
    stair = house["ancillary_geometry"]["stair_shafts"][0]["properties"]["stair_geometry"]
    surfaces = [*stair["landings"], *(t for f in stair["flights"] for t in f["treads"])]
    x, y, _ = stair["landings"][0]["vertices_mm"][0]
    return {"shaft_id": shaft, "measured_mm": 2650.0, "minimum_mm": 1900.0, "status": "PASS",
            "surfaces": [{"surface_id": s["id"], "clear_mm": 2650.0 + i} for i, s in enumerate(surfaces)],
            "lowest": {"surface_id": "LANDING-BOTTOM", "kind": "beam", "clear_mm": 2650.0, "xyz_mm": [x, y, 2650.0]}}


def test_every_step_has_one_level_and_the_sum_is_the_storey() -> None:
    house = _house()
    (row,) = stair_details(house, _clearance(house))
    assert [s["number"] for s in row["steps"]] == list(range(1, 19))
    assert [s["level_mm"] for s in row["steps"]] == pytest.approx([3200 / 18 * n for n in range(1, 19)])
    assert (row["steps"][8]["surface_id"], row["steps"][17]["surface_id"]) == ("LANDING-TURN", "LANDING-TOP")
    assert all(s["headroom_mm"] >= 2650 for s in row["steps"])
    assert row["rail"] == {"height_mm": 900.0, "count": 4, "gap_mm": 240.0, "length_m": 10.08}
    assert row["quantity"]["tread_m2"] == 4.58 and row["quantity"]["riser_m2"] == 3.52
    assert row["under_landing_mm"] == 1450.0


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("mirror", [False, True])
def test_open_landing_edge_and_low_window_are_found_in_every_position(rotation: int, mirror: bool) -> None:
    (row,) = stair_details(_house(rotation=rotation, mirror=mirror))
    (edge,) = row["edges"]
    assert (edge["at"], edge["drop_mm"]) == ("LANDING-TOP", 3200.0) and edge["length_mm"] == pytest.approx(924, abs=1)
    (window,) = row["windows"]
    assert window["above_landing_mm"] == -500.0 and window["slab_crosses"]
    assert [p["clear_mm"] for p in row["passages"]] == [1000.0, 925.0]
    assert [r["code"] for r in row["open"]] == [
        "edge_guard", "window_guard", "rail_gap", "narrow_access", "headroom", "structure", "not_in_bill"]


def test_a_partition_and_a_high_window_need_no_guard() -> None:
    (row,) = stair_details(_house(closed=True, sill=2.75))
    codes = {r["code"] for r in row["open"]}
    assert row["edges"] == [] and not codes & {"edge_guard", "window_guard"}


def test_headroom_of_another_stair_is_not_used() -> None:
    house = _house()
    (row,) = stair_details(house, _clearance(house, shaft="other"))
    assert row["headroom"]["measured_mm"] is None and all(s["headroom_mm"] is None for s in row["steps"])


def test_single_storey_house_has_no_stair_sheet() -> None:
    house = _house()
    house["ancillary_geometry"] = {}
    assert stair_details(house) == []


def test_sheet_prints_all_levels_and_the_missing_guards() -> None:
    house = _house()
    rows = stair_details(house, _clearance(house))
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    c.drawString(20, 20, "cards")
    pages = draw_stair_sheets(c, landscape(A3), "audit", rows, project_name="Test", project_code="T", first_page=2)
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        assert len(doc) == 2
        text = " ".join(doc[1].get_text().split())
    for step in rows[0]["steps"]:
        assert f"{step['level_mm'] / 1000:+.3f}" in text
    for value in ("STAIR SECTION", "STAIR PLAN", "RAIL FOOT", "A-11/2", "2650", "4240", "2520", "8 × 260 = 2080"):
        assert value in text, value
    assert pages[0]["page"] == 2 and pages[0]["shaft_id"] == "shaft" and len(pages[0]["steps"]) == 18
    assert any("500" in note for note in stair_notes(rows[0]))
