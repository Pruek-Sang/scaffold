"""The preliminary surge protection: one choice for each service, its place in the drawn panel, and its price."""
from __future__ import annotations

import pymupdf
import pytest

from app.services.calculators import din_panel
from app.services.calculators.boq_budget import _equipment_lines
from app.services.calculators.public_price_reference import equipment_price_snapshot
from app.services.electrical_choices import SPD, SPD_PRICES, surge_protection
from app.services.generators.cad_quality import _check_electrical_sld_bytes
from app.services.generators.dxf_architectural_views import draw_electrical_sld_view
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_sld_presentation import fit_sld_symbols_to_paper
from app.services.generators.sld_generator import SLDGenerator
from tests.helpers.cad_system_readback import check_surge_diagram
from tests.unit.test_sld_reference_layout import _project


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


def _panel(phases: int, count: int = 13) -> dict:
    ids = [f"C-{n:02}" for n in range(1, count + 1)]
    if phases == 1:
        plan = din_panel.rail_layout({"L1": ids}, ("L1", "L1"), modules=18, main_modules=3)
    else:
        plan = din_panel.rail_layout({"A": ids[::3], "B": ids[1::3], "C": ids[2::3]}, (None, "A", "B", "C"),
                                     modules=18, main_modules=3)
    return {"phase_count": phases, "panel_basis": {"way_layout": plan}}


@pytest.mark.parametrize("phases, count, place", [
    (1, 13, {"row": 2, "first_module": 13, "last_module": 16, "spare_ways": [14, 15]}),
    (3, 23, {"row": 1, "first_module": 4, "last_module": 10, "spare_ways": []}),
    (1, 15, None),
])
def test_the_device_takes_free_modules_beside_each_other(phases, count, place):
    electrical = _panel(phases, count)
    surge = surge_protection(electrical)
    assert surge is not None and surge["place"] == place
    assert surge["total_modules"] == {1: 4, 3: 7}[phases]
    if place:
        taken = {(way["row"], way["start_module"] + n) for way in electrical["panel_basis"]["way_layout"]["ways"]
                 if not way["reserved"] for n in range(way["modules"])}
        assert not taken & {(place["row"], n) for n in range(place["first_module"], place["last_module"] + 1)}


def test_a_panel_without_a_drawn_rail_keeps_the_device_and_asks_for_a_box():
    surge = surge_protection({"phase_count": 1})
    assert surge is not None and surge["place"] is None
    _lines, gaps = _equipment_lines({"equipment_price_reference": equipment_price_snapshot()},
                                    {"electrical": {"surge_protection": surge}}, [], [])
    assert gaps == ["surge.enclosure"]
    assert surge_protection({}) is None


@pytest.mark.parametrize("phases", [1, 3])
def test_the_budget_bills_the_chosen_device_and_breaker_once(phases):
    calc = {"electrical": {"surge_protection": surge_protection(_panel(phases))}}
    lines, gaps = _equipment_lines({"equipment_price_reference": equipment_price_snapshot()}, calc, [], [])
    assert gaps == []
    assert {row["ref"]: (row["quantity"], float(price["material"]), price["vat_basis"]) for row, price, _ in lines} == {
        "surge.spd": (1, SPD_PRICES[SPD[phases]["model"]]["amount"], "ASSUMED_EXCLUDED"),
        "surge.breaker": (1, SPD_PRICES[SPD[phases]["breaker"]["model"]]["amount"], "ASSUMED_EXCLUDED")}
    for edition in (1, 2, 3):
        assert _equipment_lines({"equipment_price_reference": equipment_price_snapshot(edition)}, calc, [], []) == ([], [])


def test_the_choices_of_a_run_do_not_change_with_the_table():
    surge = surge_protection(_panel(1))
    assert surge is not None
    surge["breaker"]["amps"] = 1
    assert SPD[1]["breaker"]["amps"] == 40


@pytest.mark.asyncio
@pytest.mark.parametrize("solar", [{}, {"intent": "ready", "pv_kw": 7.42, "panel_count": 14}], ids=["plain", "solar"])
@pytest.mark.parametrize("phases, count", [(1, 13), (3, 23)])
async def test_the_device_is_on_the_bus_of_both_single_line_diagrams(phases, count, solar):
    source = _project(phases, count)
    electrical = source.calc_results["electrical"]
    electrical["circuits"][2]["type"] = "ventilation_fan"
    if solar:
        source.calc_results["solar"] = solar
    plain, _ = build_electrical_models(source)
    assert not [d for d in plain.devices if d.device_id.startswith("SPD")]
    surge = electrical["surge_protection"] = surge_protection({"phase_count": phases})
    topology, _ = build_electrical_models(source)
    assert {d.device_id for d in topology.devices} - {d.device_id for d in plain.devices} == {"SPD", "SPD-BREAKER"}
    with pymupdf.open(stream=(await SLDGenerator().generate(source)).content, filetype="pdf") as document:
        page = document[0]
        spans = [(s["text"].strip(), pymupdf.Rect(s["bbox"])) for b in page.get_text("dict")["blocks"]
                 for line in b.get("lines", []) for s in line["spans"] if s["text"].strip()]
        own = [(t, r) for t, r in spans if "SPD " in t]
        assert len(own) == 2 and surge["name"] in own[0][0] + own[1][0], own
        for text, rect in own:
            assert not [t for t, r in spans if t != text and (r & rect).get_area() > 0.2 * rect.get_area()], text
    space = CompositeAssembler()
    draw_electrical_sld_view(space.msp, topology, offset_x=0.0, offset_y=0.0, audit_tag="audit")
    fit_sld_symbols_to_paper(list(space.msp), 200.0)
    checks, errors = _check_electrical_sld_bytes(space.doc, 1, topology.to_payload())
    assert errors == [] and all(check["pass"] for check in checks)
    check_surge_diagram(space.msp, surge)
