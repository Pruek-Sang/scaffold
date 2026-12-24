"""Actual retained CAD/current writer and independent sanitary report checks."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.generators.cad_rendered_drafting_gate import _paper_callout_text_collisions
from tests.helpers.report_sanitary_cad import (
    monochrome_pipe_signatures, own_label_pairs, read_sanitary_document,
    replay_actual_sanitary_callout_writer, replay_current_pipe_style_producer,
    retained_sanitary_input, tags, verify_overview_pipe_source,
)


@pytest.fixture
def actual_input():
    return retained_sanitary_input()


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_retained_report_cad_reproduces_own_name_area_overlap(actual_input, sheet_id: str, tmp_path: Path):
    """Historical defect control, not an expectation that immutable history heals."""
    document = read_sanitary_document(actual_input)
    pairs = own_label_pairs(document.layout(sheet_id))
    kitchen = [row for row in pairs if row["owner_kind"] == "room" and row["name"] == "Kitchen"]
    assert len(kitchen) == 1 and kitchen[0]["reference"] == "9.0 m2"
    assert kitchen[0]["overlap_area_mm2"] > 0 and kitchen[0]["vertical_overlap_mm"] > 0
    (tmp_path / "historical-label-bounds.json").write_text(json.dumps(pairs, indent=2), encoding="utf-8")


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_current_actual_writer_separates_own_name_area_glyph_bounds(actual_input, sheet_id: str, tmp_path: Path):
    document = replay_actual_sanitary_callout_writer(actual_input, sheet_id, tmp_path / f"writer-replay-{sheet_id}.dxf")
    pairs = own_label_pairs(document.layout(sheet_id))
    overlaps = [row for row in pairs if row["overlap_area_mm2"] > 1e-8]
    (tmp_path / "writer-label-bounds.json").write_text(json.dumps(pairs, indent=2), encoding="utf-8")
    assert overlaps == [], f"R16-P201-1/R16-P211-1: current writer overlaps its own room/fixture labels in paper mm: {overlaps}"


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_current_reader_detects_retained_own_name_area_overlap(actual_input, sheet_id: str):
    document = read_sanitary_document(actual_input)
    layout = document.layout(sheet_id)
    overlaps = [row for row in own_label_pairs(layout) if row["overlap_area_mm2"] > 1e-8]
    assert len(overlaps) > 0, "The retained source must independently reproduce the reported overlap"
    count, diagnostics = _paper_callout_text_collisions(layout)
    expected = overlaps[0]
    assert count >= len(overlaps) and any(expected["name"] in text and expected["reference"] in text for text in diagnostics), (
        "R16-P201-1/R16-P211-1: reader exempted actual same-owner text overlap", overlaps, count, diagnostics)


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_current_reader_rejects_forced_fixture_name_reference_overlap(actual_input, sheet_id: str):
    document = read_sanitary_document(actual_input)
    layout = document.layout(sheet_id)
    pairs = own_label_pairs(layout)
    fixture = next(row for row in pairs if row["owner_kind"] == "fixture")
    primary = document.entitydb[fixture["name_handle"]]
    secondary = document.entitydb[fixture["reference_handle"]]
    # Corrupt only an isolated real-output copy; never save/publish it as output.
    alignment, position, end = primary.get_placement()
    secondary.set_placement(position, end, alignment)
    forced = next(row for row in own_label_pairs(layout) if row["owner_id"] == fixture["owner_id"])
    assert forced["overlap_area_mm2"] > 0
    count, diagnostics = _paper_callout_text_collisions(layout)
    assert count > 0 and any(fixture["name"] in text and fixture["reference"] in text for text in diagnostics), (
        "R16-P201-1/R16-P211-1: reader exempted same-fixture reference collision", forced, count, diagnostics)


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_current_cold_water_and_drain_have_distinct_monochrome_ink(actual_input, sheet_id: str):
    signatures = monochrome_pipe_signatures(replay_current_pipe_style_producer(actual_input, sheet_id), sheet_id)
    assert {"CW", "DR", "VT"} <= set(signatures)
    assert signatures["CW"] != signatures["DR"], (
        "R16-P201211-2: cold-water and drainage differ only by color, not actual dash pattern/weight", sheet_id, signatures)


@pytest.mark.parametrize("sheet_id", ["P-201", "P-211"])
def test_actual_vent_and_drain_monochrome_distinction_control(actual_input, sheet_id: str):
    signatures = monochrome_pipe_signatures(replay_current_pipe_style_producer(actual_input, sheet_id), sheet_id)
    assert signatures["VT"][0] and signatures["VT"] != signatures["DR"]


@pytest.mark.parametrize("sheet_id,floor_number", [("P-201", 1), ("P-202", 2)])
def test_retained_actual_overview_pipe_geometry_matches_bound_source(
    actual_input, sheet_id: str, floor_number: int, tmp_path: Path,
):
    record = verify_overview_pipe_source(actual_input, read_sanitary_document(actual_input), sheet_id, floor_number)
    (tmp_path / "overview-source-parity.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


@pytest.mark.parametrize("corruption,reason", [("vertex", "R16-PIPE_VERTEX"),
    ("missing_route", "R16-PIPE_INVENTORY"), ("missing_riser", "R16-RISER_INVENTORY")])
def test_sanitary_pipe_oracle_rejects_corrupted_real_output(actual_input, corruption: str, reason: str):
    document = read_sanitary_document(actual_input)
    if corruption == "missing_riser":
        line = next(entity for entity in document.modelspace().query("LINE")
                    if tags(entity).get("cad_sheet_id") == "P-401" and tags(entity).get("route_id"))
        document.modelspace().delete_entity(line)
    else:
        pipe = next(entity for entity in document.modelspace().query("LWPOLYLINE")
                    if tags(entity).get("cad_sheet_id") == "P-201" and str(entity.dxf.layer).startswith("P-PIPE-"))
        if corruption == "missing_route":
            document.modelspace().delete_entity(pipe)
        else:
            points = list(pipe.get_points("xy"))
            points[0] = (points[0][0] + 25, points[0][1])
            pipe.set_points(points, format="xy")
    with pytest.raises(AssertionError, match=reason):
        verify_overview_pipe_source(actual_input, document, "P-201", 1)
