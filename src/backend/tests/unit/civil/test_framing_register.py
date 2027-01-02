"""Column lines and floor framing of C4 against the frozen Civil V2 record (BIM124 B07A)."""
from __future__ import annotations

import copy
import io
import math
import re
from typing import Any

import openpyxl
import pymupdf
import pytest
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from app.services.calculators.civil_v2 import resolve_civil_v2_profile
from app.services.calculators.civil_v2.framing_register import (
    _bays, _open_edges, column_lines, floor_framing, has_framing,
)
from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_slab_panel
from app.services.calculators.civil_v2.slab_bays import design_slabs_for_bays
from app.services.generators.foundation_plan_generator import FoundationPlanGenerator
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from tests.helpers.column_readback import splice_m
from tests.unit.civil.test_civil_v2_documents_readback import _combined_footing_input, _make_v2_input


def _house() -> tuple[Any, dict[str, Any], dict[str, Any]]:
    source, bundle = _make_v2_input()
    return source, source.spec_json["architecture_geometry"], bundle


def _beam(code: str, axis: str, x1: float, y1: float, x2: float, y2: float) -> dict[str, Any]:
    return {"beam_code": code, "axis": axis, "start_x_m": x1, "start_y_m": y1,
            "end_x_m": x2, "end_y_m": y2, "width_m": 0.20}


def _ring() -> list[dict[str, Any]]:
    """One 6 x 7 m bay with a beam on every side."""
    return [_beam("B1", "X", 0, 0, 6, 0), _beam("B2", "X", 0, 7, 6, 7),
            _beam("B3", "Y", 0, 0, 0, 7), _beam("B4", "Y", 6, 0, 6, 7)]


GRIDS = [{"axis_direction": "X", "axis_label": "A", "position_m": 0}, {"axis_direction": "X", "axis_label": "B", "position_m": 6},
         {"axis_direction": "Y", "axis_label": "1", "position_m": 0}, {"axis_direction": "Y", "axis_label": "2", "position_m": 7}]


def _half_panels(profile: dict[str, Any], action: str = "one_way") -> list[dict[str, Any]]:
    """Two 3 x 7 m rooms share the bay without a beam between them."""
    panels = []
    for index, x in enumerate((0, 3), start=1):
        design = design_rc_slab_panel({
            "panel_id": f"S2-{index}", "room_code": str(index), "floor_number": 2, "action_type": action,
            "lx_m": 3, "ly_m": 7, "thickness_m": 0.15, "dead_kn": 5.5 * 21, "live_kn": 2.0 * 21}, profile)
        panels.append({"code": f"S2-{index}", "action": action, "design": design, "shape": box(x, 0, x + 3, 7)})
    return panels


def test_only_undesigned_short_columns_are_listed_as_work_outside_the_budget() -> None:
    from app.services.generators.unbilled_work import unbilled_work

    source, geometry, bundle = _house()
    source.calc_results["civil"]["civil_v2"] = bundle
    # A new Run designs and bills its pedestals. An older one has only the measured volume.
    assert not any(r["ref"] == "unbilled.short_column" for r in unbilled_work(source))
    assert bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]["pedestal"] > 0
    for pad in geometry["ancillary_geometry"]["foundations_v2"]:
        pad.pop("pedestals")
    lines = [line for line in column_lines(geometry, bundle) if line["pedestal_volume_m3"] > 0]
    row, = [r for r in unbilled_work(source) if r["ref"] == "unbilled.short_column"]
    assert lines and row["quantity"] == round(sum(line["pedestal_volume_m3"] for line in lines), 3)
    assert row["unit"] == "m3" and row["amount"] is None and len(row["source_ids"]) == len(lines)


def test_column_lines_follow_each_grid_from_footing_to_top() -> None:
    _, geometry, bundle = _house()
    frozen = copy.deepcopy((geometry, bundle))
    lines = column_lines(geometry, bundle)
    assert (geometry, bundle) == frozen
    columns = {c["column_label"]: c for c in geometry["ancillary_geometry"]["columns_v2"]}
    segments = [s for line in lines for s in line["segments"]]
    assert sorted(s["code"] for s in segments) == sorted(columns)
    assert len({s["column_id"] for s in segments}) == len(columns)
    assert len({line["grid"] for line in lines}) == len(lines)
    assert any(len(line["segments"]) == 2 for line in lines)
    footings = {f["footing_code"]: f for f in geometry["ancillary_geometry"]["foundations_v2"]}
    for line in lines:
        pad = footings[line["footing"]]
        assert pad["x_m"] < line["x_m"] < pad["x_m"] + pad["width_m"]
        assert pad["y_m"] < line["y_m"] < pad["y_m"] + pad["length_m"]
        assert line["level_gaps_m"] == []
        # Slab underside -0.15 m. The pad top lies 0.50 m lower, or 50 mm below the deepest beam that crosses it.
        soffits = [b["top_z_m"] - b["depth_m"] for b in geometry["ancillary_geometry"]["beams_v2"]
                   if b["floor_number"] == 1
                   and box(min(b["start_x_m"], b["end_x_m"]) - (.1 if b["axis"] == "Y" else 0),
                           min(b["start_y_m"], b["end_y_m"]) - (.1 if b["axis"] == "X" else 0),
                           max(b["start_x_m"], b["end_x_m"]) + (.1 if b["axis"] == "Y" else 0),
                           max(b["start_y_m"], b["end_y_m"]) + (.1 if b["axis"] == "X" else 0)).intersection(
                               box(pad["x_m"], pad["y_m"], pad["x_m"] + pad["width_m"], pad["y_m"] + pad["length_m"])).area > 1e-6]
        assert soffits and line["footing_top_m"] <= min(soffits) - 0.05 + 1e-6
        assert line["footing_top_m"] == -0.65 or line["footing_top_m"] > min(soffits) - 0.10 - 1e-6
        assert line["footing_top_assumed"] is True
        assert line["pedestal_height_m"] == pytest.approx(-0.15 - line["footing_top_m"])
        side = line["pedestal"]["side_m"]
        assert side >= 0.25 and line["pedestal"]["passed"]
        assert line["pedestal_volume_m3"] == pytest.approx(side ** 2 * line["pedestal_height_m"], abs=0.0001)
        for number, segment in enumerate(line["segments"]):
            source = columns[segment["code"]]
            last = number == len(line["segments"]) - 1
            lap = 0 if last else splice_m(segment["main"]["size_mm"], bundle["profile"]["materials"])
            assert segment["cut_length_m"] == pytest.approx(source["height_m"] + (-0.04 if last else lap), abs=0.001)
            assert (segment["embedment_m"] is None) is (number > 0) and segment["length_basis"] == "aci318-19"
    mass = sum(s[key]["weight_kg"] for s in segments for key in ("main", "tie"))
    assert mass == pytest.approx(sum(
        r["weight_kg"] for r in bundle["rebar_takeoff"]["rebar_rows"] if r["category"] == "column"))


@pytest.mark.parametrize(("change", "message"), [
    ("duplicate", "Duplicate column"), ("moved", "moves between storeys"), ("cut", "cut length"),
    ("footing", "needs one footing"), ("schedule", "bar schedule"),
])
def test_column_lines_reject_broken_identity_and_lengths(change: str, message: str) -> None:
    _, geometry, bundle = _house()
    ancillary = geometry["ancillary_geometry"]
    upper = next(c for c in ancillary["columns_v2"] if c["floor_number"] == 2)
    if change == "duplicate":
        upper["column_label"] = next(c for c in ancillary["columns_v2"] if c["floor_number"] == 1)["column_label"]
    elif change == "moved":
        upper["x_m"] += 0.05
    elif change == "footing":
        ancillary["foundations_v2"].pop()
    else:
        rows = bundle["rebar_takeoff"]["rebar_rows"]
        row = next(r for r in rows if "Column Main" in r["element"])
        if change == "cut":
            row["length_m"] += 0.10
        else:
            bundle["rebar_takeoff"]["rebar_rows"] = [r for r in rows if r["member_id"] != row["member_id"]]
    with pytest.raises(ValueError, match=message):
        column_lines(geometry, bundle)


def test_a_storey_gap_is_reported_with_its_size() -> None:
    _, geometry, bundle = _house()
    column = next(c for c in geometry["ancillary_geometry"]["columns_v2"] if c["floor_number"] == 2)
    column["z_bottom_m"] += 0.10
    line = next(x for x in column_lines(geometry, bundle) if len(x["segments"]) == 2 and x["level_gaps_m"])
    assert line["level_gaps_m"] == [0.10]
    assert column["column_label"] in {s["code"] for s in line["segments"]}


def test_floor_framing_reconciles_quantities_and_support_edges() -> None:
    _, geometry, bundle = _house()
    floors = floor_framing(geometry, bundle)
    totals = bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
    assert sum(f["beam_concrete_m3"] for f in floors) == pytest.approx(
        totals["grade_beam"] + totals["floor_beam"], abs=0.001)
    assert sum(f["slab_concrete_m3"] for f in floors) == pytest.approx(
        totals["suspended_slab"] + totals["slab_on_ground"], abs=0.001)
    codes = [p["code"] for f in floors for p in f["panels"]] + [b["code"] for f in floors for b in f["beams"]]
    assert len(codes) == len(set(codes)) == len(bundle["slab_designs"]) + len(bundle["beam_designs"])
    checked = 0
    for floor in floors:
        for panel in floor["panels"]:
            x0, y0, x1, y1 = panel["shape"].bounds
            expected = 0.0
            for axis, ends in (("X", ((x0, y0, x1, y0), (x0, y1, x1, y1))), ("Y", ((x0, y0, x0, y1), (x1, y0, x1, y1)))):
                if axis not in panel["bearing_axes"]:
                    continue
                strips = unary_union([
                    LineString([b["start_m"], b["end_m"]]).buffer(b["width_mm"] / 2000 + 1e-6, cap_style="flat")
                    for b in floor["beams"] if (b["start_m"][1] == b["end_m"][1]) == (axis == "X")])
                expected += sum(LineString([(a, b), (c, d)]).difference(strips).length for a, b, c, d in ends)
            assert sum(e["length_m"] for e in panel["open_edges"]) == pytest.approx(expected, abs=0.002), panel["code"]
            checked += 1
    assert checked == len(bundle["slab_designs"])
    # Ground beams sit below their slab. Floor beams share the slab depth, and new Runs bill that part once.
    assert bundle["rebar_takeoff"]["shared_concrete_deducted"] is True
    assert floors[0]["shared_concrete_m3"] == floors[1]["shared_concrete_m3"] == 0
    shared = [row["shared_m3"] for row in bundle["rebar_takeoff"]["concrete_rows"] if row["category"] == "suspended_slab"]
    assert sum(shared) > 0
    before = copy.deepcopy(bundle)
    del before["rebar_takeoff"]["shared_concrete_deducted"]
    old = floor_framing(geometry, before)
    assert old[0]["shared_concrete_m3"] == 0 < old[1]["shared_concrete_m3"]
    assert old[1]["shared_concrete_m3"] == pytest.approx(sum(shared), abs=0.02)


def test_open_edge_names_the_side_without_a_beam() -> None:
    edges = _open_edges(_ring(), box(0, 0, 3, 7), "XY")
    assert [(e["side"], e["length_m"]) for e in edges] == [("right", 7.0)]
    assert edges[0]["ends_m"] == ((3.0, 0.0), (3.0, 7.0))
    # A beam that stops short leaves only its own gap.
    short = [*_ring()[:3], _beam("B4", "Y", 6, 0, 6, 5)]
    assert [(e["side"], e["length_m"]) for e in _open_edges(short, box(0, 0, 6, 7), "XY")] == [("right", 2.0)]
    # A 0.60 m beam on another side does not lend its width to a 0.20 m beam that stands 0.15 m away.
    apart = [{**_ring()[0], "width_m": 0.60}, *_ring()[1:3], _beam("B4", "Y", 6.15, 0, 6.15, 7)]
    assert [(e["side"], e["length_m"]) for e in _open_edges(apart, box(0, 0, 6, 7), "XY")] == [("right", 7.0)]


def test_bay_check_compares_room_steel_with_the_span_between_beams() -> None:
    profile = resolve_civil_v2_profile({})
    panels = _half_panels(profile)
    assert {p["design"]["bar_spacing_mm"] for p in panels} == {300}
    bay, = _bays(_ring(), panels, [], GRIDS, profile)
    assert bay["bay"] == "A-B / 1-2" and (bay["short_m"], bay["long_m"]) == (6, 7)
    # qu = 1.4 x 5.5 + 1.7 x 2 = 11.1 kPa, coefficient 0.048 + 0.03 / 7, M = 20.89 kNm/m, As = 523 mm2/m.
    assert bay["moment_knm_m"] == pytest.approx(20.89, abs=0.02)
    assert bay["required_spacing_mm"] == 200 and bay["issued_spacing_mm"] == 300
    assert bay["status"] == "short"
    for panel in panels:
        panel["design"]["bar_spacing_mm"] = 200
    assert _bays(_ring(), panels, [], GRIDS, profile)[0]["status"] == "enough"
    assert _bays(_ring(), panels, [box(1, 1, 2, 4)], GRIDS, profile)[0]["status"] == "opening"
    assert _bays(_ring(), _half_panels(profile, "slab_on_ground"), [], GRIDS, profile)[0]["status"] == "ground"


def test_new_runs_issue_slab_steel_for_the_beam_bay() -> None:
    """Hand formulas for every bay under each suspended panel, with the frozen loads and materials."""
    _, geometry, bundle = _house()
    material = bundle["profile"]["materials"]
    fc, fy, cover = float(material["fc_mpa"]), float(material["fy_main_mpa"]), float(bundle["profile"]["covers_mm"]["slab"])
    rooms = {f"S{r['floor_number']}-{r['room_code']}": str(r["room_id"]) for r in bundle["framing"]["room_loads"]}
    corners: dict[str, list[tuple[float, float]]] = {}
    for vertex in geometry["boundaries"]:
        corners.setdefault(str(vertex["room_id"]), []).append((vertex["x_m"], vertex["y_m"]))
    changed = checked = 0
    for design in bundle["slab_designs"]:
        if design["action_type"] == "slab_on_ground":
            assert "design_span" not in design
            continue
        points = corners[rooms[design["panel_id"]]]
        room = box(min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))
        beams = [b for b in geometry["ancillary_geometry"]["beams_v2"] if b["floor_number"] == design["floor_number"]]
        xs = sorted({b["start_x_m"] for b in beams} | {b["end_x_m"] for b in beams})
        ys = sorted({b["start_y_m"] for b in beams} | {b["end_y_m"] for b in beams})
        area = math.pi * design["bar_diameter_mm"] ** 2 / 4 * 1000 / design["bar_spacing_mm"]
        depth = design["selected_thickness_mm"] - cover - design["bar_diameter_mm"] / 2
        capacity = 0.9 * area * fy * (depth - area * fy / (0.85 * fc * 1000) / 2) / 1e6
        assert design["phi_mn_knm_m"] == pytest.approx(capacity, abs=0.002)
        basis = design["design_span"]
        short, long = basis["short_m"], basis["long_m"]
        assert any(abs(short - span) < 0.002 for axis in (xs, ys) for a in axis for span in [b - a for b in axis])
        factor = 1 / 10 if long / short > 2 else 0.048 + 0.03 * (1 - short / long)
        lightest = min(float(d["qu_kpa"]) for d in bundle["slab_designs"] if d["floor_number"] == design["floor_number"])
        assert capacity >= factor * lightest * short ** 2 - 0.01, design["panel_id"]
        assert design["utilization"] <= 1 and design["passed"]
        assert design["bar_spacing_mm"] <= basis["room_bar_spacing_mm"]
        # The room keeps its own size, so concrete quantities and room codes do not move.
        assert sorted((design["lx_m"], design["ly_m"])) == pytest.approx(sorted((
            room.bounds[2] - room.bounds[0], room.bounds[3] - room.bounds[1])), abs=0.001)
        changed += basis["governs"]
        checked += 1
    assert checked and changed
    assert "short" not in {bay["status"] for floor in floor_framing(geometry, bundle) for bay in floor["bays"]}


def test_two_rooms_in_one_bay_get_the_same_bay_steel() -> None:
    profile = resolve_civil_v2_profile({})
    rooms = {"r1": (0, 3), "r2": (3, 6)}
    boundaries = [{"room_id": room, "vertex_order": i, "x_m": x, "y_m": y}
                  for room, (a, b) in rooms.items() for i, (x, y) in enumerate(((a, 0), (b, 0), (b, 7), (a, 7)))]
    sources = [{"panel_id": f"S2-{i}", "room_id": room, "room_code": str(i), "floor_number": 2, "action_type": "one_way",
                "lx_m": 3, "ly_m": 7, "thickness_m": 0.15, "dead_kn": 5.5 * 21, "live_kn": 2.0 * 21}
               for i, room in enumerate(rooms, start=1)]
    before = [design_rc_slab_panel(source, profile) for source in sources]
    frozen = copy.deepcopy(before)
    framing = {"slab_panels": sources, "grids": GRIDS, "beams": [dict(b, floor_number=2) for b in _ring()]}
    geometry = {"floors": [{"floor_number": 1}, {"floor_number": 2}], "boundaries": boundaries}
    after = design_slabs_for_bays(before, framing, geometry, profile)
    assert before == frozen
    assert [row["bar_spacing_mm"] for row in before] == [300, 300]
    assert [row["bar_spacing_mm"] for row in after] == [200, 200]
    assert all(row["design_span"]["bay"] == "A-B / 1-2" and row["design_span"]["governs"] for row in after)
    assert all(row["mu_neg_knm_m"] == pytest.approx(20.89, abs=0.02) for row in after)
    # A beam on the shared room edge brings back the room span.
    framing["beams"].append(dict(_beam("B5", "Y", 3, 0, 3, 7), floor_number=2))
    split = design_slabs_for_bays(before, framing, geometry, profile)
    assert [row["bar_spacing_mm"] for row in split] == [300, 300]
    assert not any(row["design_span"]["governs"] for row in split)
    # A panel without a drawn boundary keeps its own design.
    assert design_slabs_for_bays(before, framing, {**geometry, "boundaries": []}, profile) == before


@pytest.mark.asyncio
async def test_calculation_report_lists_beam_and_slab_checks() -> None:
    source, geometry, bundle = _house()
    source = _combined_footing_input({"updated_geometry": geometry, "civil_v2": bundle})
    result = await StructuralCalcGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = " ".join(" ".join(page.get_text().split()) for page in document)
    checks = text.split("Beam checks, simple span", 1)[1]
    beams, slabs = checks.split("Suspended slab checks between real beams", 1)
    for beam in bundle["beam_designs"]:
        assert beam["beam_code"] in beams and f"{beam['mu_knm']:.2f} / {beam['phi_mn_knm']:.2f}" in beams
    for slab in bundle["slab_designs"]:
        if "design_span" in slab:
            assert f"{max(slab['mu_pos_knm_m'], slab['mu_neg_knm_m']):.2f} / {slab['phi_mn_knm_m']:.2f}" in slabs
            assert f"DB12@{slab['bar_spacing_mm']}" in slabs


def test_stair_opening_is_cut_and_its_free_edges_are_listed() -> None:
    _, geometry, bundle = _house()
    geometry["ancillary_geometry"]["stair_shafts"] = [
        {"x_m": 6.5, "y_m": 9.5, "width_m": 1.0, "length_m": 2.0, "bottom_floor_number": 1, "top_floor_number": 2}]
    ground, upper = floor_framing(geometry, bundle)
    assert ground["voids"] == []
    void, = upper["voids"]
    assert void["area_m2"] == 2.0
    assert sum(e["length_m"] for e in void["open_edges"]) == pytest.approx(6.0)
    hall = next(p for p in upper["panels"] if p["code"] == "S2-HALL-02")
    assert hall["void_m2"] == 2.0
    assert "opening" in {b["status"] for b in upper["bays"]}


@pytest.mark.asyncio
async def test_c4_prints_every_column_beam_and_panel_on_its_own_sheet() -> None:
    source, geometry, bundle = _house()
    result = await FoundationPlanGenerator().generate(source)
    register = result.metadata["framing_register"]
    pages: dict[str, str] = {}
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        for page in document:
            text = " ".join(page.get_text().split())
            found = re.search(r"\b([CS]-[A-Z0-9-]+) \((\d+)/(\d+)\)", text)
            assert found, text[:200]
            assert (int(found[2]), int(found[3])) == (page.number + 1, len(document))
            assert found[1] not in pages
            pages[found[1]] = text
    assert set(register["sheets"]) <= set(pages) and set(result.metadata["detail_sheets"]) <= set(pages)
    ancillary = geometry["ancillary_geometry"]
    table = " ".join(text for name, text in pages.items() if name.startswith("S-14-T"))
    drawing = " ".join(text for name, text in pages.items() if name.startswith("S-14-0"))
    for column in ancillary["columns_v2"]:
        assert column["column_label"] in table.split() and column["column_label"] in drawing.split()
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        if row["category"] == "column":
            assert f"{row['length_m']:.3f}" in table or row["size_mm"] == 9
    assert "วิศวกร" in table
    for beam in ancillary["beams_v2"]:
        assert beam["beam_code"] in pages[f"S-07-F{beam['floor_number']}"]
    for design in bundle["slab_designs"]:
        checks = " ".join(t for name, t in pages.items() if name.startswith(f"S-07-F{design['floor_number']}-T"))
        assert design["panel_id"] in checks
    assert [c for line in register["column_lines"] for c in line["columns"]]


@pytest.mark.asyncio
async def test_rebar_schedule_states_the_designed_column_lap() -> None:
    source, _, bundle = _house()
    result = await ScheduleGenerator(schedule_type="REBAR-SCHEDULE").generate(source)
    book = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    sheet = book.active
    notes = {row[0]: row[7] for row in sheet.iter_rows(values_only=True) if isinstance(row[0], int)}
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        if row["category"] == "column" and row["size_mm"] != 9 and row["lap_m"]:
            assert row["lap_m"] == splice_m(row["size_mm"], bundle["profile"]["materials"])
            assert f"{row['lap_m']:.2f}" in notes[row["no"]] and "ประมาณ" not in notes[row["no"]]
    basis = dict((row[0], row[1]) for row in book["metadata"].iter_rows(values_only=True))
    assert "318" in basis["rebar_length_basis"]


def test_older_runs_without_levels_keep_their_sheets() -> None:
    _, geometry, bundle = _house()
    assert has_framing(geometry, bundle)
    for beam in geometry["ancillary_geometry"]["beams_v2"]:
        beam.pop("top_z_m")
    assert not has_framing(geometry, bundle)


def test_slab_plan_gives_each_bar_set_the_length_of_its_own_direction() -> None:
    """The takeoff counts short and long bars. The plan prints them by the direction in which they lie."""
    from app.services.generators.structural_steel_sheets import slab_bars

    _, geometry, bundle = _house()
    floors = floor_framing(geometry, bundle)
    turned = 0
    for floor in floors:
        for panel in slab_bars(floor, bundle):
            if panel["shape"] is None:
                continue
            a, b, d, e = panel["shape"].bounds
            added = panel["x"].get("extension_m", 0.0)
            assert panel["x"]["length_m"] == pytest.approx(d - a + added, abs=0.03), panel["code"]
            assert panel["y"]["length_m"] == pytest.approx(e - b + added, abs=0.03), panel["code"]
            assert {panel["x"]["no"], panel["y"]["no"]} == {
                r["no"] for r in bundle["rebar_takeoff"]["rebar_rows"] if r["member_id"] == panel["code"] and r["category"] == "slab"}
            turned += "Slab Dist Y" in panel["x"]["element"]
    assert turned  # At least one panel is longer from left to right, so the case is not empty.


def test_a_beam_hook_shorter_than_the_code_length_is_an_open_item() -> None:
    from app.services.calculators.civil_v2.rc_detailing import hook_development_mm, short_hooks
    from app.services.generators.structural_basis_register import pending_rows

    _, _, bundle = _house()
    material = bundle["profile"]["materials"]
    rows = short_hooks(bundle)
    hooked = {str(r["member_id"]): min(1000 * e["embedment_m"] for e in r["ends"] if e["kind"] == "hook")
              for r in bundle["rebar_takeoff"]["rebar_rows"] if any(e["kind"] == "hook" for e in r.get("ends") or ())}
    sizes = {str(r["member_id"]): r["size_mm"] for r in bundle["rebar_takeoff"]["rebar_rows"] if r.get("ends")}
    assert {r["code"] for r in rows} == {c for c, mm in hooked.items() if mm < hook_development_mm(sizes[c], material)}
    assert rows and all(r["embedment_mm"] < r["required_mm"] for r in rows)
    item, = [r for r in pending_rows(bundle) if r[0] == "ปลายงอเหล็กคานในจุดรับ"]
    assert item[1].startswith(f"{len(rows)} คาน")
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        for end in row.get("ends") or ():
            end["embedment_m"] = 2.0
    assert short_hooks(bundle) == [] and not [r for r in pending_rows(bundle) if r[0] == item[0]]
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        row.pop("ends", None)
    assert short_hooks(bundle) == []  # An older Run says nothing about its ends.


async def test_validation_report_lists_comparisons_and_engineer_decisions() -> None:
    from app.services.calculators.engineering_adjudication_register import (
        build_cross_file_reconciliation, build_engineer_adjudication_packets, cross_file_table_rows,
    )
    from app.services.generators.validation_report_generator import ValidationReportGenerator
    from tests.helpers.text_overlap import covered_words

    source, _, bundle = _house()
    checks = {c["ref"]: c for c in build_cross_file_reconciliation(source)}
    assert set(checks) == {"REF01", "REF02", "REF17/33", "REF20", "REF22", "REF28", "REF34"}
    assert checks["REF02"]["outcome"] == "NOT_CHECKED"
    assert all(row[5].startswith("ตรวจไม่ได้") for row in cross_file_table_rows([checks["REF02"]]))
    packets = {p["id"]: p for p in build_engineer_adjudication_packets(source)}
    assert len([k for k in packets if k.startswith("REF30-")]) == 13 and all("HOLD" in p["sheets_status"] for p in packets.values())
    assert f"{float(bundle['profile']['soil']['allowable_bearing_kpa'])} kPa" in packets["REF30-11"]["reference"]
    used = max(c["utilization"] for c in bundle["column_designs"] if c["column_label"].split("-F")[0] == "C-A1")
    assert f"ใช้ {100 * used:.1f}%" in packets["REF30-05"]["reference"]
    near = {b["beam_code"] for b in bundle["beam_designs"]
            if max(b["flexure_utilization"], b["shear_utilization"], b["deflection_mm"] / b["deflection_limit_mm"]) >= 0.95}
    assert not near or f"{100 * 0.95:.0f}%" in packets["STR-NEAR"]["reference"]
    raw = (await ValidationReportGenerator().generate(source)).content
    with pymupdf.open(stream=raw, filetype="pdf") as document:
        text = " ".join("".join(page.get_text() for page in document).split())
        assert covered_words(document) == []
    assert "3.2" in text and "3.3" in text and all(ref in text for ref in (*checks, "REF27", "REF44"))


@pytest.mark.parametrize("house", ["gable", "piles"])
def test_the_edge_hook_rule_fits_the_hooks_or_names_the_column_that_cannot_grow(house: str) -> None:
    from app.services.calculators.civil_v2 import run_civil_v2_pipeline
    from app.services.calculators.civil_v2.rc_detailing import confined_hook_mm, short_hooks
    from app.services.generators.structural_basis_register import pending_rows
    from tests.unit.civil.test_civil_v2_benchmarks import (
        _asymmetric_one_storey_gable_with_canopy, _synthetic_two_storey_house,
    )

    geometry = _asymmetric_one_storey_gable_with_canopy() if house == "gable" else _synthetic_two_storey_house()
    civil = {"soil_bearing_kpa": 80.0} if house == "gable" else {
        "soil_bearing_kpa": 50.0, "foundation_mode": "pile_cap", "pile_capacity_kn": 80.0}
    old = run_civil_v2_pipeline(spec={"civil": civil}, architecture_geometry=geometry)["civil_v2"]
    assert "edge_hook_rule" not in old["profile"]["framing_policy"]  # A Run from before the rule keeps its numbers.
    result = run_civil_v2_pipeline(
        spec={"civil": {**civil, "edge_hook_rule": "scaffold.edge_hook/1"}}, architecture_geometry=geometry)
    bundle = result["civil_v2"]
    material, beams = bundle["profile"]["materials"], {b["beam_code"]: b for b in bundle["beam_designs"]}
    # 390 x 1.25 x 0.824 / (23 x 4.851) x db^1.5, and never under 150 mm.
    assert [confined_hook_mm(dia, material) for dia in (12, 16, 20)] == [150, 240, 330]

    columns = {(str(c["stack_id"]), int(c["floor_number"])): c for c in bundle["column_designs"]}
    frame = {b["beam_code"]: b for b in result["updated_geometry"]["ancillary_geometry"]["beams_v2"]}
    checked, short = 0, set()
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        if not row.get("ends"):
            continue
        beam, design = frame[row["member_id"]], beams[row["member_id"]]
        for stack, end in zip(beam["support_stack_ids"], row["ends"], strict=True):
            if end["kind"] != "hook":
                continue
            column = columns[str(stack), max(1, int(beam["floor_number"]) - 1)]
            side = column["width_mm" if beam["axis"] == "X" else "depth_mm"]
            dia, face = row["size_mm"], max(design["top_bar_count"], design["bottom_bar_count"])
            inner = side - 40 - 9 - (math.ceil(face / 2) - 1) * (dia + 25)
            assert (end["inner_row_mm"], end["required_mm"]) == (inner, confined_hook_mm(dia, material))
            # Ties through the joint: no more than eight bar diameters apart, with 0.4 of the hooked steel.
            assert column["tie_spacing_mm"] <= 8 * dia
            legs = 2 * math.pi * 4.5 ** 2 * (math.floor((min(1000 * design["depth_m"], 15 * dia + 50)) / column["tie_spacing_mm"]) + 1)
            assert legs >= 0.4 * face * math.pi * dia ** 2 / 4, (row["member_id"], legs)
            checked += 1
            if inner < end["required_mm"]:
                short.add(row["member_id"])
                assert any(c.get("hook_side_blocked_mm") for c in bundle["column_designs"] if c["stack_id"] == column["stack_id"])
    # A span between two columns ends at the faces of the sections that the rule chose.
    for beam in frame.values():
        if all(beam["support_stack_ids"]):
            way = "width_mm" if beam["axis"] == "X" else "depth_mm"
            held = [columns[str(s), max(1, int(beam["floor_number"]) - 1)][way] / 2000 for s in beam["support_stack_ids"]]
            centre = math.dist((beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"]))
            assert beam["clear_length_m"] == pytest.approx(centre - sum(held), abs=0.002), beam["beam_code"]
    assert checked and short == {r["code"] for r in short_hooks(bundle)}
    # The carport beam of the gable house lies against C-C1, so that column cannot grow for GB-13.
    assert (short == {"GB-13"} if house == "gable" else len(short) <= 3) and len(short_hooks(old)) > 10
    assert all(r["passed"] for key in ("beam_designs", "column_designs", "foundations") for r in bundle[key])
    # The grade beam hooks reach into the pedestal, so its ties are as close as those of the column.
    ground = {c["column_label"]: c["tie_spacing_mm"] for c in bundle["column_designs"] if c["floor_number"] == 1}
    assert all(p["tie_spacing_mm"] == min(150, ground[p["column_label"]]) for f in bundle["foundations"] for p in f["pedestals"])
    titles = [r[0] for r in pending_rows(bundle)]
    assert "ปลอกในจุดต่อที่เสาริม" in titles and ("ปลายงอเหล็กคานในจุดรับ" in titles) is bool(short)
    with pytest.raises(ValueError, match="edge hook rule"):
        run_civil_v2_pipeline(spec={"civil": {"edge_hook_rule": "other"}}, architecture_geometry=geometry)
