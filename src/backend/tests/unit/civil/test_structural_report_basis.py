"""Cross-check the cover, member register, load sheet and validation notes against the same Run."""
from copy import deepcopy

import pymupdf
import pytest

from app.services.calculators.civil_v2.slab_bays import _demand
from app.services.generators.load_combination_generator import LoadCombinationGenerator
from app.services.generators.structural_basis_register import floor_load_basis, floor_load_rows
from app.services.generators.structural_calc_generator import StructuralCalcGenerator
from app.services.generators.validation_report_generator import ValidationReportGenerator, _current_civil_note
from tests.unit.civil.test_civil_v2_documents_readback import _combined_footing_input, _make_v2_input


def test_equal_minimum_steel_uses_maximum_moment_before_selecting_the_bay():
    panel = {"passed": True, "as_req_mm2_m": 270, "mu_pos_knm_m": 2.7, "mu_neg_knm_m": 3.0}
    bay = {**panel, "mu_neg_knm_m": 7.2}
    assert _demand(bay) > _demand(panel)
    assert _demand({**panel, "mu_pos_knm_m": 8.0}) > _demand(bay)
    assert _demand({**panel, "passed": False}) > _demand(bay)
    assert _demand({**panel, "as_req_mm2_m": 271}) > _demand(bay)


def test_cover_keeps_v2_materials_soil_and_unknowns_separate_from_legacy():
    civil = {"materials": {"concrete_grade_ksc": 200, "steel_grade": "SD30"},
             "footing": {"soil_bearing_kpa": 50, "soil_test_required": False}}
    assert StructuralCalcGenerator._cover_profile(civil) == ("200 KSC", "SD30", "50 kPa", False)
    civil["civil_v2"] = {"profile": {"materials": {"concrete_grade_ksc": 240, "main_rebar_grade": "SD40"},
                                     "soil": {"allowable_bearing_kpa": 80}}}
    assert StructuralCalcGenerator._cover_profile(civil) == ("240 KSC", "SD40", "80 kPa", True)
    civil["civil_v2"] = {"profile": {}}
    assert StructuralCalcGenerator._cover_profile(civil) == ("HOLD", "HOLD", "HOLD", True)


def test_allowance_is_disclosed_per_room_and_does_not_change_d():
    plain = {"room_type": "hallway", "dead_load_kn_m2": 12.3, "live_load_kn_m2": 2.0,
             "support_path": "suspended_slab", "partition_deduplicated": True}
    inputs = {"framing": {"room_loads": [plain, {**plain, "provisional_wall_dead_kn": 14.4}]}}
    initial = deepcopy(inputs)
    rows = floor_load_rows(inputs)
    assert len(rows) == 2 and "ผนัง 14.4 kN/ห้อง" in rows[1][0]
    assert "ค่าเผื่อผนังรายห้อง" in floor_load_basis(inputs)
    assert [r[1] for r in rows] == ["12.300", "12.300"]
    assert inputs == initial


def test_x2_preserves_unknown_roof_positions_and_genuine_bearing_failures():
    hvac = "HVAC outdoor unit roof load ~2.20 kN — verify roof structural capacity"
    tank = "Water tank load 14.4 kN exceeds 10 kN — engineer review required for roof placement"
    foundation = "Preliminary foundation bearing at 50 kPa assumed gross allowable pressure."
    ground = {"equipment_loads": {"hvac": {"units": [{"placement": "ground_bracket"}]},
                                  "water_tank": {"placement": "ground_pad"}},
              "foundations": [{"foundation_type": "pile_cap"}]}
    assert "ที่พื้น" in _current_civil_note(hvac, ground)
    assert "14.4 kN" in _current_civil_note(tank, ground) and "roof" not in _current_civil_note(tank, ground)
    assert "บนเสาเข็ม 1" in _current_civil_note(foundation, ground)
    assert "50 kPa" not in _current_civil_note(foundation, ground)
    for warning in (hvac, tank, foundation):
        assert _current_civil_note(warning, {}) == warning
    mixed = deepcopy(ground)
    mixed["equipment_loads"]["hvac"]["units"].append({"placement": "roof_frame"})
    mixed["equipment_loads"]["water_tank"]["placement"] = "roof_frame"
    for warning in (hvac, tank, "Allowable bearing capacity 35 kPa is very low"):
        assert _current_civil_note(warning, mixed) == warning
    warning = "Draft grade-beam bearing screen: 2/5 pads above the assumed 50 kPa"
    assert warning in _current_civil_note(warning, ground)


@pytest.mark.asyncio
async def test_v2_same_run_real_pdf_values():
    seed, v2 = _make_v2_input()
    source = _combined_footing_input({"updated_geometry": seed.spec_json["architecture_geometry"], "civil_v2": v2})
    civil = source.calc_results["civil"]
    civil["warnings"].append("Preliminary foundation bearing at 50 kPa assumed gross allowable pressure.")
    original = deepcopy(civil)
    output = {}
    for generator in (StructuralCalcGenerator(), LoadCombinationGenerator(), ValidationReportGenerator()):
        result = await generator.generate(source)
        with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
            output[generator.document_code()] = [" ".join(page.get_text().split()) for page in pdf]
    assert original == civil
    cover = output["STR-CALC"][0]
    eq = v2["framing"]["equilibrium"]
    assert f"D {eq['applied_dead_kn']:.1f} kN" in cover
    assert f"L {eq['applied_live_kn']:.1f} kN" in cover
    assert "V1 (U2)" not in cover and "Soil profile V2" in cover
    assert "Preliminary foundation bearing at 50 kPa" not in " ".join(output["X2"])
    assert "STR-CALC" in " ".join(output["C3"])
    checks = " ".join(output["STR-CALC"]).split("Suspended slab checks between real beams", 1)[1]
    for row in v2["slab_designs"]:
        if basis := row.get("design_span"):
            a, b = ((basis["short_m"], basis["long_m"]) if basis["governs"]
                    else sorted((row["lx_m"], row["ly_m"])))
            assert f"{a:.2f} x {b:.2f}" in checks
