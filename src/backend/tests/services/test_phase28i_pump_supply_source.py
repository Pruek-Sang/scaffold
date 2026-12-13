"""Nominal roles from actual captured input, not hydraulic sizing fixtures."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import pymupdf
import pytest

from app.services.calculators.orchestrator import calculate_house
from app.services.generators.pump_calc_generator import PumpCalcGenerator
from app.services.generators.pump_calculation_model import build_pump_calculation_model, PumpCalculationModelError
from tests.helpers.pdfa_validator import validate_pdfa_file
from tests.helpers.report_pump_roles import recompute_pump_input, pump_numeric_cell, verify_pump_arithmetic
from tests.semantic.test_future_document_quality import captured_pdf_source


async def test_frozen_fractional_main_cannot_bypass_nominal_schema():
    source = await recompute_pump_input(32, 20)
    source.calc_results["sanitary"]["route_constraints"]["main_supply_diameter_mm"] = 32.5
    with pytest.raises(PumpCalculationModelError, match="main_supply_diameter_mm"):
        build_pump_calculation_model(source)


@pytest.mark.parametrize("corruption", ["main_constraint", "main_basis", "branch_basis"])
async def test_rehashed_sanitary_evidence_still_rejects_disagreeing_nominal_roles(corruption):
    from app.services.calculators.evidence_contract import finalize_evidence_manifest, verify_evidence_contract
    from app.services.calculators.sanitary_document import resolve_sanitary_document_source, verify_sanitary_evidence_manifest
    from app.services.mep_design_basis import effective_mep_rules

    source = await recompute_pump_input(32, 20)
    resolved = resolve_sanitary_document_source(source.calc_results["sanitary"], effective_mep_rules(source.spec_json, "sanitary"))
    manifest = deepcopy(resolved["calculation_evidence_manifest"])
    assert verify_sanitary_evidence_manifest(manifest) == []
    entry, = manifest["entries"]
    constraints = entry["inputs"]["route_constraints"]
    if corruption == "main_constraint":
        constraints["main_supply_diameter_mm"] = 40
    else:
        role = "main" if corruption == "main_basis" else "branch"
        constraints["supply_input_roles"][role]["nominal_mm"] += 1
    manifest = finalize_evidence_manifest(manifest)
    assert verify_evidence_contract(manifest) == [], "The negative must not pass by only failing outer hash metadata"
    errors = verify_sanitary_evidence_manifest(manifest)
    assert any("supply_input_roles" in error and "reconcile" in error for error in errors), errors


@pytest.mark.parametrize("form", ["legacy", "nested", "wrapped", "equal_explicit", "legacy_explicit"])
async def test_actual_supply_roles_preserve_input_form_and_provenance(form):
    source = await recompute_pump_input(None, None)
    spec = deepcopy(source.spec_json)
    sanitary = spec["sanitary"]
    expected = 25 if form == "legacy" else 32
    if form != "legacy":
        value = {"value": 32, "unit": "mm", "source": "engineer_input"} if form == "wrapped" else 32
        sanitary["water_supply"] = {"pipe_size_main": value}
    if form == "equal_explicit":
        sanitary["water_supply.pipe_size_main"] = {"value": 32, "unit": "mm", "source": "engineer_input"}
    if form == "legacy_explicit":
        sanitary["water_supply"]["pipe_size_main"] = {"value": 25, "unit": "mm", "source": "system_default"}
        sanitary["water_supply.pipe_size_main"] = {"value": 32, "unit": "mm", "source": "engineer_input"}
    before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [] and spec == before
    constraints = result.sanitary["route_constraints"]
    assert constraints.get("main_supply_diameter_mm") == expected, "PUMP_MAIN_SOURCE_ROLE_MISSING"
    assert constraints["supply_diameter_mm"] == 20
    assert constraints["riser_supply_diameter_mm"] == 32
    roles = constraints.get("supply_input_roles", {})
    assert set(roles) == {"main", "branch", "riser"}, "PUMP_ROLE_PROVENANCE_MISSING"
    for role, value in (("main", expected), ("branch", 20), ("riser", 32)):
        assert roles[role]["nominal_mm"] == value
        assert roles[role]["input_path"] == f"sanitary.water_supply.pipe_size_{role}"
        assert roles[role]["unit"] == "mm"
    assert roles["main"]["source"] == ("system_default" if form == "legacy" else "engineer_input" if form in {"wrapped", "legacy_explicit"} else "explicit_design_input")


@pytest.mark.parametrize("invalid", [0, -1, True, 32.5, "nan", "bad", {"value": 32, "unit": "m"}, "conflict"])
async def test_actual_calculator_refuses_invalid_or_conflicting_main_input(invalid):
    source = await recompute_pump_input(None, None)
    spec = deepcopy(source.spec_json)
    spec["sanitary"]["water_supply"] = {"pipe_size_main": 32 if invalid == "conflict" else invalid}
    if invalid == "conflict":
        spec["sanitary"]["water_supply.pipe_size_main"] = {"value": 40, "unit": "mm", "source": "engineer_input"}
    before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.discipline_results["sanitary"] == "error", "INVALID_MAIN_INPUT_WAS_IGNORED"
    errors = [row["error"] for row in result.errors if row["discipline"] == "sanitary"]
    assert len(errors) == 1 and "SANITARY_SUPPLY_INPUT" in errors[0]
    assert result.sanitary == {} and spec == before


async def test_legacy_frozen_pump_does_not_backfill_main_from_unbound_spec(tmp_path: Path):
    fixture = Path(__file__).resolve().parents[1] / "fixtures/phase28i_floor_plate_actual_generator_input_20261106.json"
    source = captured_pdf_source(fixture.read_bytes())
    before = asdict(source)
    assert "main_supply_diameter_mm" not in source.calc_results["sanitary"]["route_constraints"]
    model = build_pump_calculation_model(source)
    assert model.pipe_sizes_mm["supply"] is None, "LEGACY_BRANCH_IS_NOT_A_MAIN"
    assert model.pipe_sizes_mm["branch_supply"] == 20
    assert model.pipe_sizes_mm["riser_supply"] == 25
    assert model.schema == "scaffold.pump_calculation_model/2"
    result = await PumpCalcGenerator().generate(source)
    path = tmp_path / "legacy-source-PUMP-CALC.pdf"
    path.write_bytes(result.content)
    validate_pdfa_file(path)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        rows = [page for page in document if "Pipe & Route Design Basis" in page.get_text()]
        assert len(rows) == 1
        text = " ".join(rows[0].get_text().split())
        assert "(Main supply) NEEDS INPUT" in text
        assert pump_numeric_cell(rows[0], "Supply branch")["value"] == "20"
        assert pump_numeric_cell(rows[0], "Supply riser")["value"] == "25"
        verify_pump_arithmetic(document, model, source)
        # Preserve the disclosure but remove only its distinct table-row label.
        notes_top = min((rect.y0 for rect in rows[0].search_for("Calculation Notes")), default=rows[0].rect.height)
        label, = [
            rect for rect in rows[0].search_for("Main supply")
            if rect.y1 <= notes_top and rect.x1 < rows[0].rect.width * .42
        ]
        rows[0].add_redact_annot(label, fill=(1, 1, 1))
        rows[0].apply_redactions()
        assert "MAIN SUPPLY NOMINAL SIZE NEEDS INPUT" in " ".join(
            " ".join(page.get_text().split()) for page in document
        )
        with pytest.raises(AssertionError, match="PUMP_LEGACY_MAIN_ROW_INVENTORY"):
            verify_pump_arithmetic(document, model, source)
    assert asdict(source) == before
