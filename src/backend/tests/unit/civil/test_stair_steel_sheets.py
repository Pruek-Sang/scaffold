"""C4 stair bars against the frozen strip design and the bar schedule."""
from __future__ import annotations

import io
import math
from typing import Any

import pymupdf
import pytest
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Polygon

from app.services.calculators.civil_v2.pipeline import run_civil_v2_pipeline
from app.services.generators.stair_steel_sheets import stair_steel, stair_steel_metadata, stair_steel_sheets
from app.services.generators.structural_framing_sheets import draw_framing_sheet, framing_sheets
from tests.unit.civil.test_civil_v2_documents_readback import _make_v2_input
from tests.unit.civil.test_rc_detailing_and_supports import _run, _stair_house


@pytest.fixture(scope="module", params=[False, True])
def house(request: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    out = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=_stair_house(request.param))
    return out["updated_geometry"], out["civil_v2"]


def test_every_piece_lies_in_the_concrete_and_adds_up_to_the_scheduled_bar(house: Any) -> None:
    stair, = stair_steel(*house)
    assert [f["shape"]["rises"] for f in stair["flights"]] == [True, False]
    for flight in stair["flights"]:
        shape, strip = flight["shape"], flight["strip"]
        body = Polygon(shape["outline"])
        assert body.is_valid
        # The drawn section is the designed volume, measured apart from the landing edge below the fold.
        assert body.area * strip["width_m"] == pytest.approx(flight["design"]["concrete_m3"], rel=0.06)
        for piece in shape["pieces"]:
            straight = piece["points"][1:] if piece["part"] == "B" else piece["points"][2:]
            start = shape["start_m"] + 0.001
            inside = [p for p in straight if p[0] >= start]
            assert body.buffer(1e-6).covers(LineString(inside)), (flight["code"], piece["part"], piece["face"])
        assert sum(flight["cut_m"].values()) == pytest.approx(flight["main"]["length_m"], abs=0.0015)
        assert 2 * flight["each_face"] == flight["main"]["qty"]


def test_bars_cross_only_at_the_inside_corner(house: Any) -> None:
    stair, = stair_steel(*house)
    for flight in stair["flights"]:
        shape = flight["shape"]
        assert shape["inside"] == ("bottom" if shape["rises"] else "top")
        for piece in (p for p in shape["pieces"] if p["part"] == "A"):
            other = {"bottom": "top", "top": "bottom"}[piece["face"]]
            face = other if piece["face"] == shape["inside"] else piece["face"]
            assert piece["points"][-1][1] == pytest.approx(shape["levels"][face])


def test_sheets_name_each_schedule_row_once(house: Any) -> None:
    geometry, bundle = house
    sheets = stair_steel_sheets(geometry, bundle)
    assert [s["kind"] for s in sheets] == ["stair_sections", "stair_bends"]
    rows = [r for r in bundle["rebar_takeoff"]["rebar_rows"] if r["category"] == "stair"]
    shown = stair_steel_metadata(sheets[1])
    assert sorted(r["no"] for r in shown) == sorted(r["no"] for r in rows)
    assert math.fsum(r["weight_kg"] for r in shown) == pytest.approx(math.fsum(r["weight_kg"] for r in rows))


def test_printed_sheets_carry_the_schedule_numbers(house: Any) -> None:
    geometry, bundle = house
    source, _ = _make_v2_input()
    every = framing_sheets(geometry, bundle)
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer)
    for number, sheet in enumerate(every, start=1):
        if sheet["id"].startswith("S-13"):
            draw_framing_sheet(c, source, "SCF-TEST", "PRELIMINARY", sheet, number, len(every))
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as document:
        sections, bends = (" ".join(page.get_text().split()) for page in list(document)[1:])
    for row in (r for r in bundle["rebar_takeoff"]["rebar_rows"] if r["category"] == "stair"):
        assert f"({row['no']})" in sections
        assert f"{row['length_m']:.3f}" in bends and f"{row['weight_kg']:.2f}" in bends


def test_a_stair_without_a_design_gets_no_steel_sheet() -> None:
    bundle, model = _run(soil_bearing_kpa=80.0)
    assert stair_steel_sheets({"ancillary_geometry": model}, bundle) == []
