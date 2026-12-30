"""Entry steps on their own sheet, and one code list for every stair of a Run."""
from __future__ import annotations

import io
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.stair_components import entry_stairs, internal_stairs, stair_part_codes
from app.services.generators.entry_stair_sheet import draw_entry_sheets
from tests.unit.test_stair_details import _house


def _scene(ground: float, steps: list[float], platform: float = 0.48, angle: float = 0.0) -> dict[str, Any]:
    """An entry whose door is in the wall above the platform, 0.5 m right of its middle for a person outside."""
    side = {0.0: (1, 0, 0, -1), 90.0: (0, 1, 1, 0)}[angle]
    rx, ry, nx, ny = side
    part = {"floor_id": "f1", "angle_deg": angle, "width_m": 3.0}
    return {
        "ground_level_m": ground, "storeys": [{"id": "f1", "elevation_m": platform + 0.02}],
        "openings": [{"id": "door", "width_m": 0.9, "center_m": [0.5 * rx - 0.5 * nx, 0.5 * ry - 0.5 * ny]}],
        "entry_porch": [
            {**part, "id": "porch-slab-door", "center_m": [0, 0], "depth_m": 0.9,
             "z_bottom_m": ground, "height_m": platform - ground},
            *({**part, "id": f"porch-step-{n}-door", "center_m": [nx * (0.3 + 0.3 * n), ny * (0.3 + 0.3 * n)],
               "depth_m": 0.3, "z_bottom_m": ground, "height_m": top - ground} for n, top in enumerate(steps, 1)),
            {**part, "id": "porch-post-door", "center_m": [1, 0], "depth_m": 0.16, "z_bottom_m": platform, "height_m": 2.8},
        ]}


@pytest.mark.parametrize("angle", [0.0, 90.0])
def test_risers_add_up_to_the_height_between_ground_and_platform(angle: float) -> None:
    (row,) = entry_stairs(_scene(0.0, [0.32, 0.16], angle=angle))
    assert (row["code"], row["riser_count"], row["rises_m"]) == ("EN1", 3, [0.16, 0.16, 0.16])
    assert [s["code"] for s in row["steps"]] == ["EN1-STEP-1", "EN1-STEP-2"]
    assert row["door_offset_m"] == 2.0
    assert row["concrete_m3"] == round(3 * (0.9 * 0.48 + 0.3 * 0.32 + 0.3 * 0.16), 4)
    outside = [p for p in row["outline_m"] if abs(p[0] if angle else p[1]) == pytest.approx(1.05)]
    assert len(outside) == 2


def test_a_level_entry_has_no_steps_and_no_sheet() -> None:
    (row,) = entry_stairs(_scene(0.0, [], platform=0.0))
    assert (row["riser_count"], row["rises_m"], row["steps"]) == (0, [], [])
    (single,) = entry_stairs(_scene(-0.15, [], platform=0.0))
    assert (single["riser_count"], single["steps"]) == (1, [])
    assert entry_stairs(None) == entry_stairs({}) == []


def test_every_stair_part_of_the_model_has_one_code() -> None:
    house = _house()
    (row,) = internal_stairs(house)
    codes = stair_part_codes(house, _scene(0.0, [0.32, 0.16]))
    assert (row["code"], row["riser_count"]) == ("ST1", 18)
    assert codes["shaft:FLIGHT-1"] == "ST1-FLIGHT-1" and codes["shaft:LANDING-TURN"] == "ST1-LANDING-TURN"
    assert codes["porch-slab-door"] == "EN1-PLATFORM" and codes["porch-step-2-door"] == "EN1-STEP-2"
    assert len(set(codes.values())) == len(codes) and "porch-post-door" not in codes


def test_the_entry_sheet_prints_each_level_and_size() -> None:
    rows = entry_stairs(_scene(-0.1, [0.29, 0.09], platform=0.48))
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    c.drawString(20, 20, "cards")
    (page,) = draw_entry_sheets(c, landscape(A3), "audit", rows, project_name="Test", project_code="T", first_page=2)
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        assert len(doc) == 2 and page["page"] == 2
        text = " ".join(doc[1].get_text().split())
    for value in ("ENTRY STAIR DETAIL", "A-11/2", "-0.100", "+0.090", "+0.290", "+0.480", "3000", "EN1-STEP-2", "190 + 200 + 190"):
        assert value in text, value
