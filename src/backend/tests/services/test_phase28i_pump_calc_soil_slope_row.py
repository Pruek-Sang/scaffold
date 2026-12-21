"""F-153-01 (#153): PUMP-CALC prints the soil slope from the soil rule of its own source.

The waste and soil rows of section 5 are read separately from the rendered PDF,
inside each row's own band, so a matching slope elsewhere on the page cannot pass.
"""
from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

import pymupdf
import pytest

from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pump_calculation_model import (
    PumpCalculationModelError,
    build_pump_calculation_model,
)
from app.services.mep_design_basis import sanitary_slope_for_diameter
from tests.helpers.report_pump_roles import recompute_pump_input, verify_pump_arithmetic
from tests.semantic.test_future_document_quality import captured_pdf_source

_SLOPE = re.compile(r"1:\d+(?:\.\d+)?")
_ROW_LABELS = ("(Waste", "(Soil", "(Vent)")


async def _rendered_rows(source) -> dict[str, list[str]]:
    """Slope tokens and NEEDS INPUT markers per row of the Pipe & Route Design Basis table."""
    content = (await PumpCalcGenerator().generate(source)).content
    with pymupdf.open(stream=content, filetype="pdf") as document:
        pages = [page for page in document if "Pipe & Route Design Basis" in page.get_text()]
        assert len(pages) == 1, "PUMP_PIPE_BASIS_PAGE"
        page = pages[0]
        words = page.get_text("words")
        anchors = {}
        for label in _ROW_LABELS:
            hits = [w for w in words if w[4] == label and w[0] < page.rect.width * .42]
            assert len(hits) == 1, ("PUMP_PIPE_BASIS_ROW_LABEL", label, len(hits))
            anchors[label] = hits[0]
        waste, soil, vent = (anchors[label] for label in _ROW_LABELS)
        assert waste[1] < soil[1] < vent[1], "PUMP_PIPE_BASIS_ROW_ORDER"
        center_w, center_s, center_v = ((w[1] + w[3]) / 2 for w in (waste, soil, vent))
        bands = {
            "waste": (center_w - (center_s - center_w) / 2, (center_w + center_s) / 2),
            "soil": ((center_w + center_s) / 2, (center_s + center_v) / 2),
        }
        rows: dict[str, list[str]] = {}
        for name, (top, bottom) in bands.items():
            label = waste if name == "waste" else soil
            cells = [w[4] for w in words if w[0] > label[2] and top <= (w[1] + w[3]) / 2 < bottom]
            rows[name] = [t for t in cells if _SLOPE.fullmatch(t)]
            if "NEEDS INPUT" in " ".join(cells):
                rows[name].append("NEEDS INPUT")
        return rows


def _constraints(source) -> dict:
    return source.calc_results["sanitary"]["route_constraints"]


def _pump_identity(model) -> dict:
    return {key: value for key, value in asdict(model).items()
            if key in {"calculation_peak_flow_lpm", "pump_flow_m3_s", "pump_head_m", "pump_power_w",
                       "duty", "head_check", "pipe_sizes_mm", "minimum_slope", "total_wsfu", "total_dfu",
                       "fixture_count", "tank_installed_l"}}


async def test_recorded_run_prints_waste_and_soil_slopes_from_their_own_rules():
    source = await recompute_pump_input(None, None)
    constraints = _constraints(source)
    expected_soil = sanitary_slope_for_diameter(constraints, constraints["soil_diameter_mm"])
    assert constraints["soil_slope_label"] == expected_soil, "fixture must carry the drawn soil rule"
    assert expected_soil != constraints["minimum_slope"], "fixture must distinguish soil from waste"
    rows = await _rendered_rows(source)
    assert rows["waste"] == [constraints["minimum_slope"]], ("PUMP_WASTE_SLOPE_ROW", rows)
    assert rows["soil"] == [expected_soil], ("PUMP_SOIL_SLOPE_ROW", rows)
    model = build_pump_calculation_model(source)
    content = (await PumpCalcGenerator().generate(source)).content
    with pymupdf.open(stream=content, filetype="pdf") as document:
        verify_pump_arithmetic(document, model, source)


@pytest.mark.parametrize("soil_rule,waste_rule", [("1:120", "1:50"), ("1:80", "1:40")], ids=["soil-1:120", "soil-1:80-waste-1:40"])
async def test_changed_valid_rules_reach_each_row_without_hardcoding(soil_rule: str, waste_rule: str):
    source = await recompute_pump_input(None, None)
    baseline = build_pump_calculation_model(source)
    constraints = _constraints(source)
    size = str(constraints["soil_diameter_mm"])
    constraints["slope_by_diameter_mm"] = {**constraints["slope_by_diameter_mm"], size: soil_rule}
    constraints["soil_slope_label"] = soil_rule
    constraints["minimum_slope"] = waste_rule
    rows = await _rendered_rows(source)
    assert rows == {"waste": [waste_rule], "soil": [soil_rule]}, rows
    changed = build_pump_calculation_model(source)
    assert {**_pump_identity(changed), "minimum_slope": None} == {**_pump_identity(baseline), "minimum_slope": None}


async def test_changed_soil_diameter_uses_the_rule_for_that_diameter():
    source = await recompute_pump_input(None, None)
    constraints = _constraints(source)
    constraints["slope_by_diameter_mm"] = {"50": "1:50", "100": "1:100", "150": "1:200"}
    constraints["soil_diameter_mm"] = 150
    constraints["soil_slope_label"] = "1:200"
    rows = await _rendered_rows(source)
    assert rows["soil"] == ["1:200"], rows


async def test_legacy_source_without_label_resolves_the_frozen_diameter_rule():
    source = await recompute_pump_input(None, None)
    constraints = _constraints(source)
    expected = sanitary_slope_for_diameter(constraints, constraints["soil_diameter_mm"])
    del constraints["soil_slope_label"]
    rows = await _rendered_rows(source)
    assert rows["soil"] == [expected], rows


async def test_legacy_source_with_label_only_preserves_its_frozen_slope():
    source = await recompute_pump_input(None, None)
    constraints = _constraints(source)
    constraints.pop("slope_by_diameter_mm")
    constraints["soil_slope_label"] = "1:112.5"
    assert (await _rendered_rows(source))["soil"] == ["1:112.5"]


@pytest.mark.parametrize("damage", ["no-rule", "empty-rule", "blank-label", "no-threshold"])
async def test_missing_soil_rule_prints_needs_input_and_never_reuses_waste(damage: str):
    source = await recompute_pump_input(None, None)
    baseline = build_pump_calculation_model(source)
    constraints = _constraints(source)
    constraints.pop("soil_slope_label")
    if damage == "no-rule":
        constraints.pop("slope_by_diameter_mm", None)
    elif damage == "empty-rule":
        constraints["slope_by_diameter_mm"] = {}
    elif damage == "no-threshold":
        constraints["slope_by_diameter_mm"] = {"250": "1:180"}
    else:
        constraints["slope_by_diameter_mm"] = {}
        constraints["soil_slope_label"] = "  "
    model = build_pump_calculation_model(source)
    assert model.engineer_review_required
    assert any(note.startswith("SOIL SLOPE NEEDS INPUT") for note in model.source_notes)
    assert _pump_identity(model) == _pump_identity(baseline)
    rows = await _rendered_rows(source)
    assert rows["soil"] == ["NEEDS INPUT"], ("PUMP_SOIL_SLOPE_MUST_NOT_BORROW_WASTE", rows)
    assert rows["waste"] == [constraints["minimum_slope"]], rows


@pytest.mark.parametrize("bad", [
    {"soil_slope_label": "1:60"},
    {"soil_slope_label": "steep"},
    {"soil_slope_label": 100},
    {"slope_by_diameter_mm": {"100": "level"}},
    {"soil_slope_label": "1:0", "slope_by_diameter_mm": {}},
    {"soil_slope_label": None, "slope_by_diameter_mm": {"100": "1:0.0"}},
    {"slope_by_diameter_mm": ["1:100"]},
    {"slope_by_diameter_mm": {"50": "1:100", "100": ""}},
], ids=[
    "conflicting-rule", "text-label", "numeric-label", "invalid-rule",
    "zero-label", "zero-rule", "invalid-map", "empty-value",
])
async def test_conflicting_or_malformed_soil_slope_is_rejected(bad: dict):
    source = await recompute_pump_input(None, None)
    _constraints(source).update(deepcopy(bad))
    with pytest.raises(PumpCalculationModelError, match="soil_slope|slope_by_diameter_mm"):
        build_pump_calculation_model(source)


async def test_captured_legacy_generator_input_keeps_its_drawn_soil_slope():
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    source = captured_pdf_source(fixture.read_bytes())
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    constraints = _constraints(source)
    rows = await _rendered_rows(source)
    assert rows["soil"] == [constraints["soil_slope_label"]], rows
    assert rows["waste"] == [constraints["minimum_slope"]], rows
    assert json.dumps(asdict(source), sort_keys=True, default=str) == before


async def test_model_records_soil_slope_in_payload_and_metadata():
    source = await recompute_pump_input(None, None)
    model = build_pump_calculation_model(source)
    assert model.to_payload()["soil_slope"] == _constraints(source)["soil_slope_label"]
    legacy = replace(model, soil_slope=None)
    assert "soil_slope" not in legacy.to_payload()
    result = await PumpCalcGenerator().generate(source)
    assert result.metadata["soil_slope"] == _constraints(source)["soil_slope_label"]
