"""Bearings of the roof members, the concrete ring beam and the sheets that list them (BIM124 B08A)."""
from __future__ import annotations

import copy
import io
import math
import uuid
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import openpyxl
import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.clearance_geometry import beam_drop_rows, split_ceiling
from app.services.calculators.roof_beam_boxes import beams_through_ceilings, box_roof_beams, roof_beam_bodies
from app.services.calculators.roof_structure import _ring_design
from app.services.calculators.roof_support_register import (
    openings_under_ring, plane_supports, roof_joints, roof_supports, roof_tie_beams, top_columns,
)
from app.services.generators.roof_frame_views import AZIMUTHS, frame_sets, project
from app.services.generators.roof_structure_tables import other_column_heads, structure_notes
from app.services.generators.roof_support_sheets import (
    DESIGN_SHEET, OPEN_TEXT, ROLES, SHEET_NAME, append_c200_comparison, c200_quote_rows,
    draw_roof_support_sheets, id_ranges, member_rows, open_rows, roof_support_book_sheet,
)
from tests.unit.civil.test_civil_v2_benchmarks import (
    _asymmetric_one_storey_gable_with_canopy, _l_shaped_hip_two_storey_house,
)


def _column(code: str, x: float, y: float, *, floor: int = 2, height: float = 3.0, stub: bool = False) -> dict[str, Any]:
    return {"id": f"id-{code}", "column_label": code, "floor_number": floor, "x_m": x, "y_m": y, "section_width_m": 0.2,
            "section_depth_m": 0.2, "z_bottom_m": 3.0 if floor == 2 else 0.0, "height_m": height,
            "properties": {"terrace_curb_stub": True} if stub else {}}


def _beam(code: str, ends: tuple[str, str], columns: dict[str, dict[str, Any]], *, floor: int = 2) -> dict[str, Any]:
    a, b = (columns[name] for name in ends)
    return {"id": f"id-{code}", "beam_code": code, "floor_number": floor, "start_x_m": a["x_m"], "start_y_m": a["y_m"],
            "end_x_m": b["x_m"], "end_y_m": b["y_m"], "storey_column_ids": [a["id"], b["id"]]}


def _lean_to(column_height: float = 3.0) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """A 4 x 3 m bay under one 1:2 slope. Two rafters bear on the low beam and on a steel beam at the high columns."""
    columns = {code: _column(code, x, y, height=column_height)
               for code, x, y in (("C1", 0, 0), ("C2", 4, 0), ("C3", 4, 3), ("C4", 0, 3))}
    columns["T1"] = _column("T1", 8, 0, stub=True, height=0.2)
    beams = [_beam("G-01", ("C1", "C2"), columns, floor=1)]
    beams += [_beam(f"B2-{i:02d}", ends, columns) for i, ends in enumerate(
        (("C2", "T1"), ("C1", "C2"), ("C2", "C3"), ("C4", "C3"), ("C1", "C4")), start=1)]
    corners = [(-500, -500, 5900), (4500, -500, 5900), (4500, 3500, 7900), (-500, 3500, 7900)]
    plane = {"id": "roof", "plane_label": "R1", "properties": {"solved_geometry": {
        "faces": [{"id": "F1", "vertices_mm": corners}], "boundary_mm": corners,
        "inputs": {"slope_deg": 26.56505117707799}}}}
    geometry = {"floors": [{"floor_number": 1}, {"floor_number": 2}], "ancillary_geometry": {
        "columns_v2": list(columns.values()), "beams_v2": beams, "roof_planes": [plane]}}

    def member(code: str, role: str, section: str, plies: int, a: list[float], b: list[float]) -> dict[str, Any]:
        return {"id": code, "role": role, "section": section, "plies": plies, "axis_mm": [a, b],
                "length_mm": sum((p - q) ** 2 for p, q in zip(a, b)) ** 0.5}

    design = {"steel_kg": 100.0, "members": [
        member("RF-A01", "rafter", "C125x50x20x2.3", 1, [1000, -500, 5800], [1000, 3500, 7800]),
        member("RF-A02", "rafter", "C125x50x20x2.3", 1, [3000, -500, 5800], [3000, 3500, 7800]),
        member("RB-S01", "ridge_side_beam", "C150x50x20x3.2", 2, [0, 3000, 7380.123], [4000, 3000, 7380.123]),
        member("PL-A01", "purlin", "C100x50x20x2.3", 1, [500, 1000, 6675.779], [3500, 1000, 6675.779]),
    ]}
    return geometry, plane, design


def _houses() -> list[tuple[str, dict[str, Any]]]:
    civil = {"civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground"}}
    gable = run_civil_v2_pipeline(spec=civil, architecture_geometry=_asymmetric_one_storey_gable_with_canopy())
    spec, geometry = _l_shaped_hip_two_storey_house()
    hip = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)
    return [
        ("gable", {"roof_review_version": 1, "architecture_geometry": gable["updated_geometry"]}),
        ("hip", {**spec, "roof_review_version": 1, "architecture_geometry": hip["updated_geometry"],
                 "hip_roof_framing": hip["roof_frame"]}),
    ]


@pytest.fixture(scope="module")
def houses() -> dict[str, dict[str, Any]]:
    return dict(_houses())


def test_ring_beam_keeps_the_model_numbers_and_leaves_the_terrace_out() -> None:
    geometry, _, _ = _lean_to()
    ties = {tie["code"]: tie for tie in roof_tie_beams(geometry)}
    # B2-01 runs to a terrace stub, so RB-01 stays unused and the other codes do not move.
    assert list(ties) == ["RB-02", "RB-03", "RB-04", "RB-05"]
    first = ties["RB-02"]
    assert (first["columns"], first["top_m"], first["bottom_m"]) == (["C1", "C2"], 5.9, 5.6)
    assert (first["clear_m"], first["concrete_m3"], first["column_short_mm"]) == (3.8, 0.171, [0.0, 0.0])
    assert [c["code"] for c in top_columns(geometry)] == ["C1", "C2", "C3", "C4"]


def test_each_member_end_names_its_bearing_level_and_gap() -> None:
    geometry, plane, design = _lean_to()
    before = copy.deepcopy((geometry, plane, design))
    result = plane_supports(plane, design, roof_tie_beams(geometry), top_columns(geometry))
    assert (geometry, plane, design) == before
    members = {m["id"]: m for m in result["members"]}
    assert all(m["held"] for m in members.values())
    low, high = members["RF-A01"]["rests"]
    # The high ring beam is crossed 1.4 m below the rafter, so it is not listed as a bearing.
    assert (low["kind"], low["on"], low["gap_mm"], low["under_m"]) == ("tie_beam", "RB-02", 42.6, 5.9426)
    assert (high["kind"], high["on"], high["gap_mm"]) == ("member", "RB-S01", 0.0)
    assert members["RF-A01"]["spans_mm"] == [3354.1] and members["RF-A01"]["free_ends_mm"] == [559.0, 559.0]
    assert [(r["on"], r["gap_mm"]) for r in members["PL-A01"]["rests"]] == [("RF-A01", 0.0), ("RF-A02", 0.0)]
    assert members["PL-A01"]["spans_mm"] == [2000.0] and members["PL-A01"]["free_ends_mm"] == [500.0, 500.0]
    assert Counter(item["code"] for item in result["open"]) == {"stub_needed": 2, "post_needed": 2}
    assert {item["value_mm"] for item in result["open"] if item["code"] == "post_needed"} == {1305.1}
    rafters, = [g for g in result["groups"] if g["role"] == "rafter"]
    assert (rafters["count"], rafters["spacing_mm"], rafters["total_m"]) == (2, [2000.0, 2000.0], 8.944)


@pytest.mark.parametrize("change", ["column_head", "carrier_lost", "beam_lost", "number"])
def test_a_changed_bearing_is_reported(change: str) -> None:
    geometry, plane, design = _lean_to(4.5 if change == "column_head" else 3.0)
    ties, columns = roof_tie_beams(geometry), top_columns(geometry)
    if change == "carrier_lost":
        design["members"] = [m for m in design["members"] if m["id"] != "RB-S01"]
    elif change == "beam_lost":
        ties = [t for t in ties if t["code"] != "RB-02"]
    elif change == "number":
        design["members"][1]["id"] = "RF-A01"
        with pytest.raises(ValueError, match="numbers repeat"):
            plane_supports(plane, design, ties, columns)
        return
    found = plane_supports(plane, design, ties, columns)["open"]
    if change == "column_head":
        assert {(i["id"], i["on"], i["value_mm"]) for i in found if i["code"] == "column_in_member"} == {
            ("RB-S01", "C3", 194.9), ("RB-S01", "C4", 194.9)}
    else:
        assert {i["id"] for i in found if i["code"] == "no_support"} == {"RF-A01", "RF-A02"}


def test_both_roof_families_have_a_bearing_at_every_member(houses: dict[str, dict[str, Any]]) -> None:
    for name, spec in houses.items():
        frozen = copy.deepcopy(spec)
        roof = roof_supports(spec)
        assert spec == frozen and roof is not None
        assert roof["ring"]["closed"] and not roof["ring"]["free_ends"], name
        codes = {t["code"] for t in roof["ties"]}
        for plane in roof["planes"]:
            assert not [m["id"] for m in plane["members"] if not m["held"]], (name, plane["label"])
            assert {o["code"] for o in plane["open"]} <= OPEN_TEXT.keys()
            assert sum(g["count"] for g in plane["groups"]) == len(plane["members"])
            for member in plane["members"]:
                assert all(r["on"] in codes for r in member["rests"] if r["kind"] == "tie_beam")
        weight = sum(roof["ring"]["column_weight_kn"].values())
        assert weight == pytest.approx(roof["ring"]["weight_kn"], abs=0.05)
    hip, = roof_supports(houses["hip"])["planes"]
    transfer = houses["hip"]["hip_roof_framing"]["load_transfer"]
    assert [p["id"] for p in hip["posts"]] == [p["id"] for p in transfer["node_posts"]]
    design = {m["id"]: m for m in houses["hip"]["hip_roof_framing"]["members"]}
    assert {m["id"] for m in hip["members"]} == design.keys()
    bearing = set(transfer["bearing_upper_column_ids"])
    ids = {c["code"]: c["id"] for c in roof_supports(houses["hip"])["columns"]}
    assert {ids[r["on"]] for m in hip["members"] for r in m["rests"] if r["kind"] == "column"} <= bearing


def test_the_drafted_hip_roof_stands_on_designed_beams_and_posts(houses: dict[str, dict[str, Any]]) -> None:
    geometry = houses["hip"]["architecture_geometry"]
    structure = geometry["ancillary_geometry"]["roof_structure_v2"]
    roof = roof_supports(houses["hip"])
    assert structure["passed"] and not structure["gaps"] and roof["structure"] == structure
    assert {o["code"] for p in roof["planes"] for o in p["open"]} <= {"no_tie_beam"}
    rings = {r["code"]: r for r in structure["ring_beams"]}
    steel = {t["code"]: t for t in structure["tie_beams"]}
    assert {t["code"]: (t["width_m"], t["depth_m"]) for t in roof["ties"]} == {
        code: (r["design"]["width_mm"] / 1000, r["design"]["depth_mm"] / 1000) for code, r in rings.items()}
    for post in structure["posts"]:
        # Each ridge node stands on a named beam and its load reaches the ring beams.
        assert post["on"] in rings or post["on"] in steel
        assert post["bottom_mm"] < post["top_mm"] and post["design"]["passed"]
    for tie in steel.values():
        push = next(p["actions_kn"]["dead_kn"] for p in structure["posts"] if p["on"] == tie["code"])
        own = tie["design"]["mass_kg_m"] * tie["length_mm"] * 9.80665e-6
        assert sum(p["actions_kn"]["dead_kn"] for code in tie["rings"] for p in rings[code]["points"]
                   if p["source"] == tie["code"]) == pytest.approx(push + own, abs=1e-3)
    # Column heads end at the ring top, and the weight of every ring beam goes on into the columns.
    heads = {c["id"]: c["z_bottom_m"] + c["height_m"] for c in geometry["ancillary_geometry"]["columns_v2"]}
    assert all(heads[key] == pytest.approx(level, abs=1e-3) for key, level in structure["column_tops_m"].items())
    assert sum(structure["column_dead_kn"].values()) == pytest.approx(sum(r["dead_kn"] for r in rings.values()), abs=1e-3)


def test_a_ring_beam_over_an_open_room_is_the_shallowest_that_passes(houses: dict[str, dict[str, Any]]) -> None:
    structure = houses["hip"]["architecture_geometry"]["ancillary_geometry"]["roof_structure_v2"]
    material = {"fc_mpa": 23.5, "fy_main_mpa": 390.0, "fy_tie_mpa": 235.0, "concrete_unit_weight_kn_m3": 24.0}
    load = [{"at_mm": 2275.0, "actions_kn": {"dead_kn": 6.0, "light_dead_kn": 4.0, "roof_live_kn": 6.0,
                                             "wind_down_kn": 2.0, "wind_uplift_kn": 6.0}}]
    plain = _ring_design(4350.0, 100.0, load, [], material, 40.0, 600.0)
    slim = _ring_design(4350.0, 100.0, load, [], material, 40.0, 600.0, 0.0)
    kept = _ring_design(4350.0, 100.0, load, [], material, 40.0, 600.0, 0.0, 300.0)
    # Less depth is never taken without strength, shear and deflection of its own.
    assert plain["passed"] and slim["passed"] and slim["depth_mm"] < plain["depth_mm"] <= kept["depth_mm"]
    assert max(slim["moment_kn_m"] / slim["moment_capacity_kn_m"], slim["shear_kn"] / slim["shear_capacity_kn"],
               slim["deflection_mm"] / slim["deflection_limit_mm"]) <= 1
    for ring in structure["ring_beams"]:
        room = ring.get("headroom")
        if room:
            assert room["target_met"] == (room["clear_m"] >= room["target_m"] - 1e-9)
        assert ring["bottom_mm"] == ring["top_mm"] - ring["design"]["depth_mm"]


@pytest.mark.parametrize(("name", "height"), [("gable", 2900.0), ("hip", 2500.0)])
def test_every_roof_beam_below_a_ceiling_gets_a_box(houses: dict[str, dict[str, Any]], name: str, height: float) -> None:
    from app.services.generators.ceiling_finish_model import read_ceiling_finish, validate_beam_drops

    geometry = houses[name]["architecture_geometry"]
    top = max(geometry["floors"], key=lambda f: f["floor_number"])
    rooms = {r["id"]: r for r in geometry["rooms"] if r["floor_id"] == top["id"]}
    finishes = [{
        "schema": "scaffold.ceiling_finish/1", "finish_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, key)), "room_id": key,
        "floor_id": top["id"], "height_above_floor_mm": height, "material_ref": "BOARD", "source_status": "derived_preliminary",
        "pattern": {"kind": "plain"},
        "source_ref": {"source_id": geometry["spec_id"], "source_path": f"architecture.ceiling_finishes[{i}]"},
    } for i, key in enumerate(rooms)]
    declared = {"architecture": {"ceiling_finishes": copy.deepcopy(finishes)}, "brief_ceiling_targets": [
        {"room_id": key, "target_m": height / 1000} for key in rooms]}
    snapshot = {**copy.deepcopy(declared), "preliminary_ceiling_parameter_register": [
        {"room_id": key, "catalog_source": {"board_thickness_mm": 9}, "target_height_above_floor_mm": height, "target_met": True}
        for key in rooms]}
    pierced = {r["room_id"] for r in beams_through_ceilings(geometry, finishes)}
    # Every ring beam of the gable house stands in a wall. The hip house has steel and concrete across its rooms.
    assert bool(pierced) == (name == "hip")

    # A ceiling that the owner declared keeps its form, and its register names the beam in the way.
    box_roof_beams(geometry, declared)
    assert declared["architecture"]["ceiling_finishes"] == finishes
    assert {t["room_id"] for t in declared["brief_ceiling_targets"] if t["status"] == "MODELED_BELOW_TARGET"} == pierced
    assert all(("exposed_beam_height_m" in t) == (t["room_id"] in pierced) for t in declared["brief_ceiling_targets"])

    box_roof_beams(geometry, snapshot)
    done = snapshot["architecture"]["ceiling_finishes"]
    assert beams_through_ceilings(geometry, done) == []
    soffits = {b["id"]: 1000 * (b["top_z_m"] - b["depth_m"] - top["level_z_m"]) for b in roof_beam_bodies(geometry)}
    assert pierced <= {f["room_id"] for f in done if f.get("beam_drops")}
    for finish, parameter, target in zip(done, snapshot["preliminary_ceiling_parameter_register"],
                                         snapshot["brief_ceiling_targets"], strict=True):
        assert finish["height_above_floor_mm"] == height
        drops = finish.get("beam_drops") or []
        assert parameter["target_met"] == (not drops)
        assert target["status"] == ("MODELED_BELOW_TARGET" if drops else "MODELED_TARGET_REACHED")
        # 9 mm of board and 40 mm of lining gap stand between the beam and the room.
        assert all(d["height_above_floor_mm"] == pytest.approx(soffits[d["beam_id"]] - 49, abs=0.01) for d in drops)
        bound = read_ceiling_finish({**rooms[finish["room_id"]], "ceiling_finish": finish}, top["id"], spec_id=geometry["spec_id"])
        assert bound is not None
        validate_beam_drops({bound.room_id: bound}, geometry)
        if drops:
            assert parameter["drop_face_area_m2"] > 0
            wrong = replace(bound, drops=(replace(bound.drops[0], height_mm=bound.drops[0].height_mm - 100),))
            with pytest.raises(ValueError, match="DROP_BEAM"):
                validate_beam_drops({bound.room_id: wrong}, geometry)


def test_a_beam_inside_a_wall_needs_no_box_and_leaves_no_scrap_of_board() -> None:
    room = box(0, 0, 4000, 3000)
    walls = unary_union([box(-75, -75, 75, 3075), box(3925, -75, 4075, 3075), box(-75, -75, 4075, 75), box(-75, 2925, 4075, 3075)])
    beam = {"beam_code": "RB-01", "start_x_m": 0.0, "end_x_m": 4.0, "width_m": 0.15, "depth_m": 0.4, "top_z_m": 3.0}
    edge = {**beam, "id": str(uuid.uuid4()), "start_y_m": 0.0, "end_y_m": 0.0}
    near = {**beam, "id": str(uuid.uuid4()), "beam_code": "TB-01", "start_y_m": 2.85, "end_y_m": 2.85}

    def drops(hidden: Any) -> list[dict[str, Any]]:
        rows = beam_drop_rows(room, [edge, near], spec_id=str(uuid.uuid4()), room_id="room", floor_z_mm=0.0, ceiling_mm=2700.0,
                              board_mm=9.0, hidden=hidden)
        assert rows is not None
        return rows

    # A beam 10 mm above the board leaves it flat. Only the lining gap of a floor beam would lower it.
    high = {**near, "depth_m": 0.281}
    assert beam_drop_rows(room, [high], spec_id=str(uuid.uuid4()), room_id="room", floor_z_mm=0.0, ceiling_mm=2700.0,
                          board_mm=9.0, hidden=walls) == []
    # Floor beams keep their earlier rule: both edges are lowered, and a 26 mm scrap stays beside the second.
    assert [d["beam_code"] for d in sorted(drops(None), key=lambda d: d["beam_code"])] == ["RB-01", "TB-01"]
    only, = drops(walls)
    assert (only["beam_code"], only["height_above_floor_mm"]) == ("TB-01", 2551.0)
    assert Polygon(only["polygon_mm"]).bounds == (0.0, 2726.0, 4000.0, 3000.0)


@pytest.mark.parametrize("x0", [2.075, 8.065, 6.435, 7.875], ids=str)
def test_a_box_from_wall_to_wall_has_one_vertical_face_in_any_position(x0: float) -> None:
    corners = [(x0, 11.275), (x0 + 4.36, 11.275), (x0 + 4.36, 13.925), (x0, 13.925)]
    room = Polygon([(x * 1000, y * 1000) for x, y in corners])
    left, right = round(x0 * 1000, 3), round((x0 + 4.36) * 1000, 3)
    row = {"drop_id": "d", "height_above_floor_mm": 2584.0,
           "polygon_mm": [[left, 11275.0], [right, 11275.0], [right, 11486.5], [left, 11486.5]]}
    main, face = split_ceiling(room, [row], 2700.0)
    assert face == pytest.approx(4360 * 116, abs=1) and main.area == pytest.approx(4360 * (2650 - 211.5), abs=1)


def test_runs_without_the_review_or_the_column_register_stay_as_issued(houses: dict[str, dict[str, Any]]) -> None:
    spec = houses["gable"]
    assert roof_supports({**spec, "roof_review_version": 0}) is None
    old = copy.deepcopy(spec)
    old["architecture_geometry"]["ancillary_geometry"]["columns_v2"][0].pop("column_label")
    assert roof_supports(old) is None
    assert roof_supports({}) is None


def _roof(label: str, x0: float, x1: float, y0: float, y1: float, levels: tuple[float, float]) -> dict[str, Any]:
    """One plane that rises along x from the first level to the second."""
    corners = [[x0, y0, levels[0]], [x1, y0, levels[1]], [x1, y1, levels[1]], [x0, y1, levels[0]]]
    return {"plane_label": label, "properties": {"solved_geometry": {"faces": [{"id": "F1", "vertices_mm": corners}]}}}


def test_joint_between_two_roofs_reports_the_step_along_the_shared_edge() -> None:
    main = _roof("R1", 3000, 9000, 0, 6000, (3400, 3400))
    corners = main["properties"]["solved_geometry"]["faces"][0]["vertices_mm"]
    for corner in corners[2:]:
        corner[2] = 6400  # The verge rises 0.5 m for each metre of y.
    low = _roof("R2-CARPORT", 0, 3000, 1000, 5000, (3300, 3500))
    joint, = roof_joints([low, main])
    assert joint == {"upper": "R1", "lower": "R2-CARPORT", "length_m": 4.0, "gap_mm": 0.0, "step_mm": [400.0, 2400.0],
                     "low_end_mm": [3000.0, 1000.0], "high_end_mm": [3000.0, 5000.0]}
    raised = _roof("R2-CARPORT", 0, 3000, 1000, 5000, (4200, 4400))
    assert roof_joints([raised, main])[0]["step_mm"] == [-500.0, 1500.0]
    assert roof_joints([_roof("R2-CARPORT", 0, 2500, 1000, 5000, (3300, 3500)), main]) == []


@pytest.mark.parametrize("height,clear", [(1.2, 300.0), (1.6, -100.0)])
def test_opening_heads_are_measured_against_the_ring_beam_above(height: float, clear: float) -> None:
    geometry, _, _ = _lean_to()
    geometry["floors"] = [{"id": "f1", "floor_number": 1, "level_z_m": 0.0}, {"id": "f2", "floor_number": 2, "level_z_m": 3.0}]
    geometry["walls"] = [
        {"id": "w1", "floor_id": "f2", "start_x_m": 0, "start_y_m": 0, "end_x_m": 4, "end_y_m": 0, "thickness_m": 0.15},
        {"id": "w2", "floor_id": "f2", "start_x_m": 0, "start_y_m": 1.5, "end_x_m": 4, "end_y_m": 1.5, "thickness_m": 0.15}]
    geometry["openings"] = [
        {"id": f"o-{wall}-{floor}", "wall_segment_id": wall, "floor_id": floor, "opening_type": "window", "width_m": 1.0,
         "position_along_wall_m": 1.0, "sill_height_m": 1.1, "height_m": height} for wall, floor in
        (("w1", "f2"), ("w2", "f2"), ("w1", "f1"))]
    row, = openings_under_ring(geometry, roof_tie_beams(geometry))
    assert (row["id"], row["code"], row["beam"], row["clear_mm"]) == ("o-w1-f2", "W01", "RB-02", clear)


def test_the_ring_beam_note_names_every_column_head_at_another_level(houses: dict[str, dict[str, Any]]) -> None:
    for name, spec in houses.items():
        roof = roof_supports(spec)
        structure = roof["structure"]
        codes = {c["id"]: c["code"] for c in roof["columns"]}
        rings = structure["ring_beams"]
        note = next(n for n in structure_notes(roof) if "หัวเสาคอนกรีตหยุด" in n)
        listed = note.partition("ยกเว้น")[2]
        for key, top in structure["column_tops_m"].items():
            at_ring = any(key in r["column_ids"] and abs(r["top_mm"] / 1000 - top) <= 0.001 for r in rings)
            assert (codes[key] in listed.split()) == (not at_ring), (name, codes[key], note)
            assert at_ring or f"{top:+.3f}" in listed
        # One head above its ring beam is named even where the design has none.
        raised = copy.deepcopy(roof)
        key = rings[0]["column_ids"][0]
        raised["structure"]["column_tops_m"][key] = 9.876
        assert f"{codes[key]} +9.876 ม." in other_column_heads(raised)
        # A run issued before the column heads were stored keeps its note.
        del raised["structure"]["column_tops_m"]
        assert other_column_heads(raised) == "" and "ยกเว้น" not in " ".join(structure_notes(raised))


@pytest.mark.parametrize("rule", [None, "scaffold.edge_hook/1"], ids=["first-section", "hook-section"])
def test_a_column_that_grows_for_a_hook_stays_out_of_the_drafted_roof_steel(rule: str | None) -> None:
    from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG

    civil = {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground", **({"edge_hook_rule": rule} if rule else {})}
    result = run_civil_v2_pipeline(spec={"civil": civil}, architecture_geometry=_asymmetric_one_storey_gable_with_canopy())
    designs = {c["column_label"]: c for c in result["civil_v2"]["column_designs"]}
    spec = {"roof_review_version": 1, "architecture_geometry": result["updated_geometry"]}
    roof = roof_supports(spec)
    assert [item for plane in roof["planes"] for item in plane["open"]] == []
    grown = {k for k, c in designs.items() if (c["width_mm"], c["depth_mm"]) != (200, 200)}
    assert bool(grown) == bool(rule)
    # The carport beam lies in the face of one column. That side stays, and the register asks the engineer about its hook.
    assert {k: c["hook_side_blocked_mm"] for k, c in designs.items() if c.get("hook_side_blocked_mm")} == (
        {"C-C1": [0, 250]} if rule else {})
    # Measured again in plan and height, without the register: no column head shares space with a roof member.
    geometry = result["updated_geometry"]["ancillary_geometry"]
    tops = roof["structure"]["column_tops_m"]
    compared = 0
    for plane in geometry["roof_planes"]:
        for member in plane["properties"]["draft_design"]["members"]:
            section, (a, b) = PURLIN_CATALOG[member["section"]], member["axis_mm"]
            line = LineString([a[:2], b[:2]])
            body = line.buffer(section.flange_mm * member["plies"] / 2, cap_style="flat")
            for column in geometry["columns_v2"]:
                x, y = 1000 * column["x_m"], 1000 * column["y_m"]
                w, d = (500 * column[k] for k in ("section_width_m", "section_depth_m"))
                shared = body.intersection(box(x - w, y - d, x + w, y + d))
                if shared.area <= 1:
                    continue
                compared += 1
                slope = (b[2] - a[2]) / line.length
                axis = min(a[2] + slope * line.project(Point(p)) for p in shared.exterior.coords)
                soffit = axis - section.depth_mm / 2 * math.hypot(1, slope)
                assert 1000 * tops[column["id"]] <= soffit + 1, (member["id"], column["column_label"])
    assert compared


def test_views_show_every_part_once_from_opposite_sides(houses: dict[str, dict[str, Any]]) -> None:
    assert abs(AZIMUTHS[0] - AZIMUTHS[1]) == 180
    # A viewer in the south-west sees east on the right, and the south-west corner in front.
    east, north, origin = (project(p, 225.0) for p in ((1000, 0, 0), (0, 1000, 0), (0, 0, 0)))
    assert east[0] > origin[0] > north[0] and origin[2] > max(east[2], north[2])
    for spec in houses.values():
        roof = roof_supports(spec)
        sets = frame_sets(roof, ROLES)
        assert [s["number"] for s in sets] == list(range(1, len(sets) + 1))
        assert len({(s["kind"], s["roof"], s["name"]) for s in sets}) == len(sets)  # No two rows of the key read the same.
        steel = Counter(i["id"] for s in sets if s["kind"] in {"support", "rafter", "purlin"} for i in s["items"])
        assert steel == Counter(m["id"] for p in roof["planes"] for m in p["members"])
        total = sum(s["total_m"] for s in sets if s["kind"] in {"support", "rafter", "purlin"})
        assert total == pytest.approx(sum(g["total_m"] for p in roof["planes"] for g in p["groups"]), abs=0.05)
        assert next(s for s in sets if s["kind"] == "tie")["count"] == len(roof["ties"])
        assert next(s for s in sets if s["kind"] == "column")["count"] == len(roof["columns"])


def test_equal_neighbours_share_a_row_and_no_number_is_lost(houses: dict[str, dict[str, Any]]) -> None:
    assert id_ranges(["HF-004", "HF-002", "HF-003", "HF-009"]) == "HF-002 ถึง HF-004, HF-009"
    assert id_ranges(["RF-H01", "RF-L01", "RF-L02"]) == "RF-H01, RF-L01 ถึง RF-L02"
    for spec in houses.values():
        for plane in roof_supports(spec)["planes"]:
            rows = member_rows(plane)
            assert sum(int(row[3]) for row in rows) == len(plane["members"])


@pytest.mark.parametrize("name", ["gable", "hip"])
@pytest.mark.parametrize("size", [(297 * mm, 420 * mm), (420 * mm, 297 * mm)])
def test_sheets_print_every_number_or_name_the_missing_one(
    houses: dict[str, dict[str, Any]], name: str, size: tuple[float, float],
) -> None:
    data: Any = SimpleNamespace(spec_json=houses[name], project_name="Roof", project_code="RF", calc_results={}, dxf_composition=None)
    buffer = io.BytesIO()
    canvas = pdf_canvas.Canvas(buffer, pagesize=size)
    canvas.drawString(20, 20, "existing page")
    record = draw_roof_support_sheets(canvas, size, "TAG", data)
    canvas.save()
    roof = roof_supports(houses[name])
    assert record is not None and roof is not None
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as document:
        assert len(document) == 1 + len(record["sheets"])
        assert all(page.rect.width == pytest.approx(size[0], abs=1) for page in document)
        words = {i + 1: page.get_text().split() for i, page in enumerate(document)}
    for plane in roof["planes"]:
        sheets = {s["kind"]: s for s in record["sheets"] if s["roof"] == plane["label"]}
        assert {"rafter", "purlin", "members"} <= sheets.keys()
        for member in plane["members"]:
            sheet = sheets["purlin" if member["layer"] == "purlin" else "rafter"]
            label = member["id"] if member["layer"] == "support" else member["id"].split("-", 1)[1]
            assert label in words[sheet["page"]] or member["id"] in sheet["unlabelled"]
    views, = [s for s in record["sheets"] if s["kind"] == "views"]
    parts = sum(s["count"] for s in views["sets"])
    assert [v["lines"] for v in views["views"]] == [parts, parts]
    assert len({v["from_column"] for v in views["views"]}) == 2
    assert all(words[views["page"]].count(c["code"]) >= 2 for c in roof["columns"])
    ring, = [s for s in record["sheets"] if s["kind"] == "ties"]
    assert all(words[ring["page"]].count(t["code"]) >= 2 for t in roof["ties"])


def _check_c200_quote_lengths_and_gauges() -> None:
    section = "C200x75x20x2.3"
    members = [
        dict(id="RB-S01", section=section, length_mm=7200, plies=2),
        dict(id="EB-01", section=section, length_mm=5596, plies=2),
        dict(id="at-limit", section=section, length_mm=6000, plies=1),
        dict(id="over-limit", section=section, length_mm=6000.1, plies=1),
        dict(id="other", section="C200x75x20x3.2", length_mm=5596, plies=2),
        dict(id="other-lip", section="C200x75x25x2.3", length_mm=5596, plies=2),
    ]
    rows = list(c200_quote_rows({"planes": [{"label": "R1", "members": members}]}))
    assert [r[0] for r in rows] == ["ขอราคา RB-S01", "ขอราคา EB-01", "ขอราคา at-limit", "ขอราคา over-limit"]
    assert rows[0][3:6] == (2, 7200, 14.4)
    assert rows[1][3:6] == (2, 5596, 11.192)
    assert ["ชิ้นยาวเต็ม" in r[6] for r in rows] == [True, False, False, True]
    assert all(r[7] == "รอใบเสนอราคา" for r in rows)
    book = openpyxl.Workbook()
    sheet = book.active
    sheet["K7"] = "งบต่อหน่วย (บาท)"
    sheet["L7"] = "งบรายการ (บาท)"
    sheet["I10"] = "=SUM(I8:I9)"
    append_c200_comparison(sheet, rows)
    stream = io.BytesIO()
    book.save(stream)
    stream.seek(0)
    saved = openpyxl.load_workbook(stream).active
    assert saved["I10"].value == "=SUM(I8:I9)"
    assert "wongguru.com/content/7325/" in saved["B13"].hyperlink.target
    assert "RB-S01" in saved["B14"].value and "ห้ามสมมติรอยต่อ" in saved["B14"].value
    assert "EB-01" in saved["B15"].value and "ค่าตัด" in saved["B15"].value
    assert "3,002.82" in saved["J14"].value and "2,333.86" in saved["J15"].value
    assert "$L$17" in str(saved.print_area)
    for row in list(saved.values)[13:]:
        assert all(row[i] is None for i in (4, 5, 6, 7, 8, 10, 11))
        assert "รอใบเสนอราคา" in row[9]


def test_workbook_sheet_lists_quantities_apart_from_prices(houses: dict[str, dict[str, Any]]) -> None:
    _check_c200_quote_lengths_and_gauges()
    for spec in houses.values():
        roof = roof_supports(spec)
        book = openpyxl.Workbook()
        roof_support_book_sheet(book, SimpleNamespace(spec_json=spec))  # type: ignore[arg-type]
        rows = list(book[SHEET_NAME].iter_rows(values_only=True))
        assert "ราคาดูงบทั้งหลัง" in rows[0][0]
        expected = {(p["label"], f"ขอราคา {m['id']}"): (m["plies"], m["length_mm"])
                    for p in roof["planes"] for m in p["members"] if m["section"] == "C200x75x20x2.3"}
        quotes = [r for r in rows if r[7] == "รอใบเสนอราคา"]
        assert len(quotes) == len(expected)
        assert {(r[1], r[0]): r[3:5] for r in quotes} == expected
        listed = {row[0]: row for row in rows if row[0]}
        assert sum(listed[t["code"]][6] for t in roof["ties"]) == pytest.approx(roof["ring"]["concrete_m3"], abs=0.001)
        assert sum(row[6] for row in rows if row[0] == "น้ำหนักเหล็กสุทธิ (กก.)") == pytest.approx(
            sum(p["steel_kg"] for p in roof["planes"]))
        assert len([row for row in rows if row[5] in {text[1] for text in OPEN_TEXT.values()}]) == len(open_rows(roof))
        structure = roof.get("structure")
        assert (DESIGN_SHEET in book.sheetnames) == bool(structure)
        if structure:
            printed = {str(value) for row in book[DESIGN_SHEET].iter_rows(values_only=True) for value in row if value}
            assert {r["code"] for key in ("ring_beams", "tie_beams", "posts") for r in structure[key]} <= {
                word for text in printed for word in text.replace(",", " ").split()}
        empty = openpyxl.Workbook()
        roof_support_book_sheet(empty, SimpleNamespace(spec_json={}))  # type: ignore[arg-type]
        assert SHEET_NAME not in empty.sheetnames


def test_ring_beam_sheet_and_budget_state_the_same_steel(houses: dict[str, dict[str, Any]]) -> None:
    """C4 prints the bars of the RB beams that the budget bills once, apart from the bar schedule (REF06)."""
    from app.services.calculators.civil_v2 import resolve_civil_v2_profile
    from app.services.generators.structural_steel_sheets import gable_steel_kg, ring_rows
    from app.services.generators.unbilled_work import _roof_structure

    for name, spec in houses.items():
        geometry = spec["architecture_geometry"]
        profile = resolve_civil_v2_profile(spec)
        rings = ring_rows(geometry, {"profile": profile})
        frozen = geometry["ancillary_geometry"]["roof_structure_v2"]["ring_beams"]
        assert [r["code"] for r in rings] == [r["code"] for r in frozen] and rings, name
        billed = _roof_structure(SimpleNamespace(calc_results={"civil": {"civil_v2": {"profile": profile}}}), geometry)["bars"]  # type: ignore[arg-type]
        assert sum(r["kg"] for r in rings) + gable_steel_kg(geometry) == pytest.approx(sum(kg for _, kg in billed)), name


def test_roof_braces_have_their_own_codes_and_end_on_the_rafters(houses: dict[str, dict[str, Any]]) -> None:
    ancillary = houses["gable"]["architecture_geometry"]["ancillary_geometry"]
    plane = next(p for p in ancillary["roof_planes"] if p["plane_label"] == "R1")
    row, = ancillary["roof_structure_v2"]["bracing"]
    rafters = [m["axis_mm"] for m in plane["properties"]["draft_design"]["members"] if m["role"] == "rafter"]
    corners = [(round(x, 1), round(y, 1)) for axis in rafters for x, y, *_ in (axis[0], axis[-1])]
    assert [r["code"] for r in row["rods"]] == [f"BR-{n:02d}" for n in range(1, row["count"] + 1)]
    for rod in row["rods"]:
        assert tuple(rod["start_mm"]) in corners and tuple(rod["end_mm"]) in corners
        assert abs(rod["start_mm"][0] - rod["end_mm"][0]) == pytest.approx(row["bay_mm"], abs=1)
    assert not {r["code"] for r in row["rods"]} & {r["code"] for r in ancillary["roof_structure_v2"]["ring_beams"]}
    assert houses["hip"]["architecture_geometry"]["ancillary_geometry"]["roof_structure_v2"]["bracing"] == []
