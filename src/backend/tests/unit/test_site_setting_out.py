"""B14A: distances to the lot line, set-out points, the drive and the drafted access marker of X3 and A1."""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pymupdf
import pytest
from reportlab.pdfgen import canvas
from shapely.geometry import Point, box

from app.services.calculators.site_setting_out import align_site_access, site_setting_out
from app.services.generators.base import DXFCompositionInput, DXFSiteBoundaryInput, GeneratorInput
from app.services.generators.site_setting_out_sheet import (
    draw_site_setting_out,
    read_site_setting_out,
    setting_out_notes,
)


def _wall(key: str, a: tuple[float, float], b: tuple[float, float]) -> dict:
    return {"id": key, "floor_id": "f1", "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0], "end_y_m": b[1],
            "thickness_m": 0.2}


def _geometry(*, reverse: bool = False) -> dict:
    """A 6 x 8 m frame at (2, 4) with a 2.5 m car opening from x = 2.5 to 5.0 m in the front wall."""
    front = _wall("front", (8, 4), (2, 4)) if reverse else _wall("front", (2, 4), (8, 4))
    return {
        "floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.3}],
        "walls": [front, _wall("back", (2, 12), (8, 12)), _wall("west", (2, 4), (2, 12)), _wall("east", (8, 4), (8, 12))],
        "openings": [{"id": "car", "wall_segment_id": "front", "opening_type": "opening",
                      "opening_subtype": "vehicle_open_front", "position_along_wall_m": 3.0 if reverse else 0.5,
                      "width_m": 2.5}],
        "ancillary_geometry": {
            "columns_v2": [{"column_label": name, "floor_number": 1, "x_m": x, "y_m": y}
                           for name, x, y in (("C-A1", 2, 4), ("C-B1", 8, 4), ("C-A2", 2, 12), ("C-B2", 8, 12), ("C-M", 5, 8))],
            "roof_planes": [{"id": "r", "properties": {}}],
            "roof_plane_boundary_vertices": [
                {"roof_plane_id": "r", "vertex_order": i, "x_m": x, "y_m": y}
                for i, (x, y) in enumerate([(1.5, 3.5), (8.5, 3.5), (8.5, 12.5), (1.5, 12.5)])]},
    }


def _site(vertices=((0, 0), (10000, 0), (10000, 20000), (0, 20000)), **marker) -> DXFSiteBoundaryInput:
    return DXFSiteBoundaryInput(
        vertices=[(float(x), float(y)) for x, y in vertices], road_frontage_edges=[(0, 1)],
        road_frontages=[{"start_vertex_index": 0, "end_vertex_index": 1, "road_width_m": 6.0,
                         "source_status": "derived_preliminary"}],
        setback_rules={"front_m": 3.0, "rear_m": 2.0, "left_m": 2.0, "right_m": 2.0},
        utility_connections=[
            {"feature_id": "utility-water-candidate", "feature_type": "water_service_candidate", "x_mm": 3000.0, "y_mm": 0.0},
            {"feature_id": "utility-electrical-candidate", "feature_type": "electrical_service_candidate", "x_mm": 9000.0,
             "y_mm": 0.0}],
        access_points=[{"feature_id": "frontage-access-candidate", "feature_type": "driveway_candidate", "x_mm": 5000.0,
                        "y_mm": 0.0, "source_status": "derived_preliminary", **marker}])


ENTRY = [("floor", box(5000, 3000, 7000, 3900))]


def test_the_drive_is_listed_as_work_outside_the_budget():
    from app.services.calculators.public_price_reference import unbilled_price_snapshot
    from app.services.generators.unbilled_work import unbilled_work

    source = SimpleNamespace(spec_json={"architecture_geometry": _geometry()}, calc_results={},
                             dxf_composition=SimpleNamespace(site_boundary=_site()))
    row, = unbilled_work(source)
    # 2.5 m wide from the lot line to the outer face of the front wall.
    assert (row["ref"], row["quantity"], row["unit"]) == ("unbilled.drive", 9.75, "m2")
    assert row["status"] == "EXCLUDED" and row["amount"] is None and "ยังไม่รวมในงบ" in row["reason"]
    # A Run with the rate book hands the same quantity to its budget.
    source.spec_json["unbilled_price_reference"] = unbilled_price_snapshot()
    priced, = unbilled_work(source)
    assert priced["status"] == "UNPRICED" and priced["quantity"] == row["quantity"] and "ตั้งราคากลางในงบแล้ว" in priced["reason"]
    source.dxf_composition = None
    assert unbilled_work(source) == []


@pytest.mark.parametrize("reverse", [False, True])
def test_distances_points_and_drive(reverse):
    result = site_setting_out(_geometry(reverse=reverse), ENTRY, 0.0, _site())
    assert result["clear_mm"] == {
        "wall": {"front": 3900, "rear": 7900, "left": 1900, "right": 1900},
        "eave": {"front": 3500, "rear": 7500, "left": 1500, "right": 1500}, "entry": {"front": 3000}}
    assert {(row["part"], row["side"]) for row in result["over_rule"]} == {
        ("wall", "left"), ("wall", "right"), ("eave", "left"), ("eave", "right")}
    assert [(p["point"], p["column"], p["x_mm"], p["y_mm"]) for p in result["points"]] == [
        ("S1", "C-A1", 2000, 4000), ("S2", "C-B1", 8000, 4000), ("S3", "C-B2", 8000, 12000), ("S4", "C-A2", 2000, 12000)]
    assert result["checks_mm"] == {
        "S1-S2": 6000, "S1-S3": 10000, "S1-S4": 8000, "S2-S3": 8000, "S2-S4": 10000, "S3-S4": 6000}
    assert result["turn_deg"] == 0
    drive, = result["drives"]
    assert (drive["x_mm"], drive["width_mm"], drive["length_mm"], drive["rise_mm"]) == ([2500, 5000], 2500, 3900, 300)
    assert drive["slope_percent"] == 7.7 and drive["entry_overlap"] is False
    assert drive["services_in_lane"] == ["utility-water-candidate"]
    # The car opening is a gap in the drawn wall. The rest of the front wall stays.
    assert not result["walls"].covers(Point(3750, 4000)) and result["walls"].covers(Point(6500, 4000))


def test_points_are_measured_from_the_lot_corner():
    moved = _site([(1000, 500), (11000, 500), (11000, 20500), (1000, 20500)])
    result = site_setting_out(_geometry(), [], 0.0, moved)
    assert (result["points"][0]["x_mm"], result["points"][0]["y_mm"]) == (1000, 3500)
    assert result["clear_mm"]["wall"] == {"front": 3400, "rear": 8400, "left": 900, "right": 2900}
    assert "entry" not in result["clear_mm"]


def test_other_lot_shapes_are_left_out():
    assert site_setting_out(_geometry(), ENTRY, 0.0, _site([(0, 0), (10000, 0), (9000, 20000), (0, 20000)])) is None
    side_road = _site()
    side_road.road_frontages, side_road.road_frontage_edges = [], [(1, 2)]
    assert site_setting_out(_geometry(), ENTRY, 0.0, side_road) is None


def _sheet_source(site: DXFSiteBoundaryInput | None) -> GeneratorInput:
    return GeneratorInput(
        project_id=UUID(int=1), project_name="House", project_code="H-1",
        design_run_id=UUID(int=2), spec_version=1,
        spec_json={
            "architecture_geometry": _geometry(),
            "site": {"front_orientation": {"value": "east", "source": "user"}},
        },
        dxf_composition=DXFCompositionInput(
            building_id=UUID(int=3), profile="test", floor_count=1, stair_shaft=None,
            riser_zones=[], source_status="needs_data", site_boundary=site,
        ),
    )


def _render_sheet(source: GeneratorInput, result: dict[str, Any]) -> tuple[dict[str, Any], str]:
    stream = io.BytesIO()
    page = canvas.Canvas(stream)
    record = draw_site_setting_out(page, source, result, "tag", preliminary=True)
    page.save()
    # Retain only the synthetic test sheet for inspection on the document worker.
    import os
    from pathlib import Path
    if os.environ.get("GITHUB_REF") == "refs/heads/worker/codex/bim124-doc-followthrough" and source.spec_json.get("boq_budget"):
        Path("../../_worker_report/X-01-sample.pdf").write_bytes(stream.getvalue())
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        text = " ".join(pdf[0].get_text().split())
        assert len(pdf) == 1
    return record, text


def test_sheet_prints_the_numbers_it_read():
    site = _site()
    source = _sheet_source(site)
    result = site_setting_out(source.spec_json["architecture_geometry"], ENTRY, 0.0, site)
    assert result is not None
    result["entry"] = ENTRY
    record, text = _render_sheet(source, result)
    assert ["ทิศหน้าบ้าน", "ตะวันออก", "ผู้ใช้กรอก"] in record["sources"]
    assert ["ถนนหน้าแปลง", "6.00 ม.", "ค่าสมมติ"] in record["sources"]
    assert record["scale"] == 75 and "SCALE 1:75" in text and "X-01 (2/2)" in text
    for value in ("P1", "P4", "S4", "C-B2", "10.00 ม.", "20.00 ม.", "2.50 × 3.90 ม.", "+0.300 ม.", "3.90", "7.90"):
        assert value in text, value
    notes = setting_out_notes(result)
    assert any("ชัน 7.7%" in note for note in notes) and "ตรวจ: จุดต่อน้ำอยู่ในแนวทางรถ" in notes
    assert not {"walls", "roof", "entry"} & record.keys()
    # The section along the drive repeats the length, rise and slope measured on the plan.
    assert record["drive_section"] == {"opening_id": "car", "scale": 75, "run_mm": 3900, "rise_mm": 300}
    for value in ("รูปตัดตามแนวทางรถ 1:75", "ยกขึ้น 0.30 ม. ชัน 7.7%", "พื้น +0.300", "ดินร่าง +0.000 ม."):
        assert value in text, value


def test_drive_note_tracks_only_the_budget_for_this_plan():
    from app.services.calculators.boq_budget import build_budget
    from app.services.calculators.public_price_reference import bundled_snapshot, unbilled_price_snapshot
    from app.services.generators.unbilled_work import unbilled_work

    site = _site()
    source = _sheet_source(site)
    result = site_setting_out(source.spec_json["architecture_geometry"], ENTRY, 0.0, site)
    assert result is not None
    result["entry"] = ENTRY
    _, legacy = _render_sheet(source, result)
    assert "ทางรถยังไม่รวมในงบ" in legacy

    spec = source.spec_json
    spec.update(public_price_reference=bundled_snapshot(), unbilled_price_reference=unbilled_price_snapshot())
    drive, = unbilled_work(source)
    assert drive["ref"] == "unbilled.drive" and drive["quantity"] == 9.75
    budget = build_budget(source, {
        "conflicts": [], "unmatched_ids": [], "prices": [], "pending": [], "scope": [drive], "priced_total_thb": 0,
    })
    spec["boq_budget"] = budget
    row, = budget["items"]
    assert row["total_price_thb"] == 9.75 * row["unit_price_thb"] > 0
    record, text = _render_sheet(source, result)
    assert "รวมทางรถ 9.75 ตร.ม. ในงบเบื้องต้น" in text and "ทางรถยังไม่รวมในงบ" not in text
    assert any("รวมทางรถ 9.75" in note for note in record["notes"])
    assert "ยังไม่มีแบบทางเท้า" in text and record["drive_section"]["run_mm"] == 3900

    for stale in (None, dict(budget, run=str(UUID(int=3))), dict(budget, items=[dict(row, quantity=10)]),
                  dict(budget, items=[dict(row, unit="m")]), dict(budget, items=[dict(row, total_price_thb=0)]),
                  dict(budget, items=[row, row])):
        spec["boq_budget"] = stale
        notes = setting_out_notes(result, source=source)
        assert any("ตรวจงบทางรถ" in note for note in notes)
    spec.update(boq_budget=budget, engineer_overrides={"changed": True})
    assert any("ตรวจงบทางรถ" in note for note in setting_out_notes(result, source=source))


@pytest.mark.parametrize("missing", ["composition", "boundary", "frontage"])
def test_sheet_does_not_invent_road_width_or_services(missing):
    site = _site()
    site.road_frontages = []
    site.utility_connections = []
    source = _sheet_source(site if missing == "frontage" else None)
    if missing == "composition":
        source.dxf_composition = None
    # An existing placement can still be drawn when its optional source data is unavailable.
    result = site_setting_out(source.spec_json["architecture_geometry"], ENTRY, 0.0, site)
    assert result is not None
    result["entry"] = ENTRY
    record, text = _render_sheet(source, result)
    labels = "".join(text.split())
    assert "ถนนหน้าแปลงรอความกว้าง" in labels
    assert "จุดต่อน้ำ" not in labels and "จุดต่อไฟ" not in labels
    if missing == "frontage":
        assert ["ถนนหน้าแปลง", "–", "ยังไม่มีข้อมูล"] in record["sources"]
    else:
        assert record["sources"] == []
        assert read_site_setting_out(source) is None


def _floor(**opening) -> SimpleNamespace:
    return SimpleNamespace(
        floor_number=1,
        wall_segments=[{"id": "front", "start_x_mm": 8000, "start_y_mm": 4000, "end_x_mm": 2000, "end_y_mm": 4000}],
        openings=[{"id": "car", "opening_subtype": "vehicle_open_front", "host_wall_segment_id": "front",
                   "position_along_wall_mm": 3000, "width_mm": 2500, **opening}])


def test_drafted_access_marker_moves_in_front_of_the_car_opening():
    site = _site()
    align_site_access(site, [_floor()])
    marker, = site.access_points
    assert (marker["x_mm"], marker["y_mm"]) == (3750, 0)
    assert marker["source_ref"]["aligned_to_opening_id"] == "car"


@pytest.mark.parametrize(("marker", "opening"), [
    ({"source_status": "user_provided"}, {}),
    ({"requested_side_from_road": "right"}, {}),
    ({}, {"opening_subtype": "single_swing"}),
    ({}, {"host_wall_segment_id": "missing"}),
])
def test_access_marker_stays_where_someone_put_it(marker, opening):
    site = _site(**marker)
    align_site_access(site, [_floor(**opening)])
    assert site.access_points[0]["x_mm"] == 5000 and "source_ref" not in site.access_points[0]
