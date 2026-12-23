"""PUMP-CALC states the head of the house pipes and the head with the site pipes apart."""
import re

import pymupdf
import pytest

from app.services.calculators.pump_duty import match_duty
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pump_calculation_model import (
    PumpCalculationModelError,
    build_pump_calculation_model,
)
from tests.helpers.report_pump_roles import recompute_pump_input


async def _source(site=None, *, house_m=8.368):
    """A recorded calculation with a selected pump. `site` holds the frozen site works, or None for an older Run."""
    source = await recompute_pump_input(None, None)
    first = build_pump_calculation_model(source)
    flow, design = first.calculation_peak_flow_lpm, first.pump_head_m
    sanitary = source.calc_results["sanitary"]
    sanitary["pump_basis"]["duty"] = match_duty(flow, design)
    source.spec_json["pump_curve_edition"] = sanitary["pump_basis"]["duty"]["edition"]
    register = {"model_hash": "m1", "head_check": {
        "flow_lpm": flow, "design_m": design, "required_m": house_m, "lift_m": house_m - 4., "residual_m": 3.,
        "friction_m": .7, "local_loss_m": .3, "meets_design_head": house_m <= design,
        "assumptions": "TEST", "fixture_id": "FX-1"}}
    if site is not None:
        register["site_works"] = {"model_hash": "m1", "design_head_m": design, "missing": {}, **site}
    sanitary["route_measurements"] = register
    return source, design


async def _page(source):
    content = (await PumpCalcGenerator().generate(source)).content
    with pymupdf.open(stream=content, filetype="pdf") as document:
        assert len(document) == 2
        return " ".join(document[0].get_text().split())


def _heads(text):
    return re.findall(r"Hreq (\d+\.\d{3}) m · (WITHIN|EXCEEDS) DESIGN", text)


async def test_both_heads_within_design_are_printed_with_their_scope():
    source, _ = await _source({"head_with_site_feed_m": 9.125, "meets_design_head": True})
    text = await _page(source)
    assert _heads(text) == [("8.368", "WITHIN"), ("9.125", "WITHIN")]
    assert text.index("เฉพาะท่อในบ้าน") < text.index("8.368") < text.index("รวมท่อจากถังน้ำถึงบ้าน") < text.index("9.125")


async def test_a_total_over_design_is_not_hidden_by_the_house_pipes():
    _, design = await _source()
    total = design + 1.25
    source, _ = await _source({"head_with_site_feed_m": total, "meets_design_head": False})
    assert _heads(await _page(source)) == [("8.368", "WITHIN"), (f"{total:.3f}", "EXCEEDS")]
    model = build_pump_calculation_model(source)
    assert model.site_head["status"] == "EXCEEDS DESIGN" and model.engineer_review_required


async def test_missing_site_input_is_not_verified_and_names_the_reason():
    source, _ = await _source({"missing": {"water": "ไม่มีตำแหน่งมิเตอร์"}})
    text = await _page(source)
    assert _heads(text) == [("8.368", "WITHIN")]
    assert "NOT VERIFIED" in text and "ไม่มีตำแหน่งมิเตอร์" in text
    assert build_pump_calculation_model(source).engineer_review_required


async def test_an_older_run_says_that_site_pipes_are_not_included():
    source, _ = await _source()
    text = await _page(source)
    assert _heads(text) == [("8.368", "WITHIN")] and "NOT IN THIS RUN" in text
    assert "site_head" not in build_pump_calculation_model(source).to_payload()


@pytest.mark.parametrize("damage", [
    {"meets_design_head": False}, {"meets_design_head": None}, {"design_head_m": 999.},
    {"head_with_site_feed_m": 8.}, {"model_hash": "other"},
])
async def test_a_total_that_contradicts_its_run_is_refused(damage):
    source, _ = await _source({"head_with_site_feed_m": 9.125, "meets_design_head": True, **damage})
    with pytest.raises(PumpCalculationModelError):
        build_pump_calculation_model(source)
