"""Actual A-301 contributor: source geometry parity and own-dimension bounds."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.generators.base import DXFRoofInput
from tests.helpers.report_rcp_cad import markers
from tests.helpers.report_roof_cad import render_actual_roof, verify_roof_source
from tests.helpers.report_sanitary_cad import retained_sanitary_input


@pytest.fixture
def actual_roof() -> DXFRoofInput:
    return DXFRoofInput.from_dict(retained_sanitary_input()["model"]["composition"]["roof"])


def test_actual_roof_faces_edges_area_and_dimension_values_match_source(actual_roof: DXFRoofInput, tmp_path: Path):
    document = render_actual_roof(actual_roof, tmp_path)
    result = verify_roof_source(document, actual_roof)
    (tmp_path / "roof-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def test_actual_roof_dimension_lines_do_not_cross_their_own_numeric_bounds(actual_roof: DXFRoofInput, tmp_path: Path):
    document = render_actual_roof(actual_roof, tmp_path)
    result = verify_roof_source(document, actual_roof)
    (tmp_path / "roof-readback.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    collisions = [row for plane in result["planes"] for row in plane["collisions"]]
    assert collisions == [], f"R16-A301-2: actual roof dimension line crosses its numerical text bounds: {collisions}"


@pytest.mark.parametrize("corruption,reason", [("face", "R16-ROOF_FACE_GEOMETRY"),
    ("edge", "R16-ROOF_EDGE_GEOMETRY"), ("number", "R16-ROOF_DIMENSION_VALUE"),
    ("missing_dimension", "R16-ROOF_DIMENSION_VALUE")])
def test_roof_reader_rejects_corrupted_real_output(actual_roof: DXFRoofInput, tmp_path: Path, corruption: str, reason: str):
    document = render_actual_roof(actual_roof, tmp_path)
    space = document.modelspace()
    if corruption == "face":
        face = next(row for row in space if "ROOF_FACE" in markers(row))
        points = list(face.get_points("xy"))
        points[0] = (points[0][0]+100, points[0][1])
        face.set_points(points, format="xy")
    elif corruption == "edge":
        edge = next(row for row in space if "ROOF_EAVE" in markers(row))
        edge.dxf.start = (edge.dxf.start.x+100, edge.dxf.start.y, 0)
    else:
        label = next(row for row in space if row.dxftype() == "TEXT" and "ROOF_DIMENSION" in markers(row))
        if corruption == "number":
            label.dxf.text = f"{float(label.dxf.text.split()[0])+1:.2f} m"
        else:
            space.delete_entity(label)
    with pytest.raises(AssertionError, match=reason):
        verify_roof_source(document, actual_roof)
