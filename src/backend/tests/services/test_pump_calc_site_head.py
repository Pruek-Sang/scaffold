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
from app.services.sanitary_site_works import SCHEMA
from tests.helpers.report_pump_roles import recompute_pump_input


async def _source(site=None, *, house_m=8.368, sizes=(None, None)):
    """A recorded calculation with a selected pump. `site` holds the frozen site works, or None for an older Run."""
    source = await recompute_pump_input(*sizes)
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
    assert "site_supply_mm" not in build_pump_calculation_model(source).to_payload()


async def _with_supply():
    names = ["CW-01", "WM-01", "WT-01", "PU-01", "IN-01"]
    pipes = [
        {"id": f"SW-{i + 1:02d}", "system": "supply", "from": names[i], "to": names[i + 1],
         "diameter_mm": size, "points": [[i, 0., 0.], [i + 1, 0., 0.]], "length_m": 1.}
        for i, size in enumerate([32, 32, 25, 25])
    ]
    source, _ = await _source({"head_with_site_feed_m": 9.125, "meets_design_head": True,
                               "schema": SCHEMA, "nodes": [{"id": n} for n in names], "pipes": pipes[::-1]},
                              sizes=(32, 20))
    return source, pipes


async def test_sn_pipe_marks_distinguish_the_utility_main_from_pump_discharge():
    source, _ = await _with_supply()
    model = build_pump_calculation_model(source)
    assert model.pipe_sizes_mm["supply"] == 32
    assert not any("SN ·" in note for note in model.source_notes)
    result = await PumpCalcGenerator().generate(source)
    sizes = {"SW-01": 32, "SW-02": 32, "SW-03": 25, "SW-04": 25}
    assert result.metadata["site_supply_mm"] == model.to_payload()["site_supply_mm"] == sizes
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        assert len(document) == 2
        text = " ".join(document[1].get_text().split())
        for mark, size in sizes.items():
            assert f"{mark} DN{size}" in text
        assert "(Main supply) 32" in text


async def test_sn_mismatch_keeps_both_sizes_and_flags_only_the_affected_stage():
    source, pipes = await _with_supply()
    old_hash = build_pump_calculation_model(source).to_payload()["model_hash"]
    pipes[1]["diameter_mm"] = 40
    model = build_pump_calculation_model(source)
    assert model.engineer_review_required and model.to_payload()["model_hash"] != old_hash
    assert model.site_supply_mm["SW-02"] == 40 and model.pipe_sizes_mm["supply"] == 32
    issue, = [note for note in model.source_notes if note.startswith("SN ·")]
    assert "SW-02 DN40" in issue and "DN32" in issue and "SW-04" not in issue
    result = await PumpCalcGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = " ".join(" ".join(page.get_text().split()) for page in document)
        assert "SW-02 DN40" in text and "DN32" in text and "SW-04 DN25" in text


@pytest.mark.parametrize("bad", [{"diameter_mm": True}, {"diameter_mm": 32.5}, {"to": "WT-01"}, {"system": "soil"}])
async def test_sn_bad_discharge_is_never_replaced_with_utility_size(bad):
    source, pipes = await _with_supply()
    pipes[3].update(bad)
    model = build_pump_calculation_model(source)
    assert "SW-04" not in model.site_supply_mm and model.site_supply_mm["SW-02"] == 32
    assert model.engineer_review_required and any("SW-04" in note for note in model.source_notes)


async def test_ambiguous_sn_register_cannot_supply_an_arbitrary_diameter():
    source, pipes = await _with_supply()
    pipes[3]["id"] = "SW-02"
    model = build_pump_calculation_model(source)
    assert not model.site_supply_mm and model.engineer_review_required
    assert any(note.startswith("SN ·") for note in model.source_notes)


@pytest.mark.parametrize("damage", [
    {"meets_design_head": False}, {"meets_design_head": None}, {"design_head_m": 999.},
    {"head_with_site_feed_m": 8.}, {"model_hash": "other"},
])
async def test_a_total_that_contradicts_its_run_is_refused(damage):
    source, _ = await _source({"head_with_site_feed_m": 9.125, "meets_design_head": True, **damage})
    with pytest.raises(PumpCalculationModelError):
        build_pump_calculation_model(source)
