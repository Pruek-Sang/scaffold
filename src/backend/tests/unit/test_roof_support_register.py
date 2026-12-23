"""Bearings of the roof members, the concrete ring beam and the sheets that list them (BIM124 B08A)."""
from __future__ import annotations

import copy
import io
from collections import Counter
from types import SimpleNamespace
from typing import Any

import openpyxl
import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.roof_support_register import plane_supports, roof_supports, roof_tie_beams, top_columns
from app.services.generators.roof_support_sheets import (
    OPEN_TEXT, SHEET_NAME, draw_roof_support_sheets, id_ranges, member_rows, open_rows, roof_support_book_sheet,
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


def test_runs_without_the_review_or_the_column_register_stay_as_issued(houses: dict[str, dict[str, Any]]) -> None:
    spec = houses["gable"]
    assert roof_supports({**spec, "roof_review_version": 0}) is None
    old = copy.deepcopy(spec)
    old["architecture_geometry"]["ancillary_geometry"]["columns_v2"][0].pop("column_label")
    assert roof_supports(old) is None
    assert roof_supports({}) is None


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
    data: Any = SimpleNamespace(spec_json=houses[name], project_name="Roof", project_code="RF")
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
    ring, = [s for s in record["sheets"] if s["kind"] == "ties"]
    assert all(words[ring["page"]].count(t["code"]) >= 2 for t in roof["ties"])


def test_workbook_sheet_lists_quantities_apart_from_prices(houses: dict[str, dict[str, Any]]) -> None:
    for spec in houses.values():
        roof = roof_supports(spec)
        book = openpyxl.Workbook()
        roof_support_book_sheet(book, SimpleNamespace(spec_json=spec))  # type: ignore[arg-type]
        rows = list(book[SHEET_NAME].iter_rows(values_only=True))
        assert "ไม่รวมในราคา" in rows[0][0]
        listed = {row[0]: row for row in rows if row[0]}
        assert sum(listed[t["code"]][6] for t in roof["ties"]) == pytest.approx(roof["ring"]["concrete_m3"], abs=0.001)
        assert sum(row[6] for row in rows if row[0] == "น้ำหนักเหล็กสุทธิ (กก.)") == pytest.approx(
            sum(p["steel_kg"] for p in roof["planes"]))
        assert len([row for row in rows if row[5] in {text[1] for text in OPEN_TEXT.values()}]) == len(open_rows(roof))
        empty = openpyxl.Workbook()
        roof_support_book_sheet(empty, SimpleNamespace(spec_json={}))  # type: ignore[arg-type]
        assert SHEET_NAME not in empty.sheetnames
