"""
Golden Validator Tests — Phase F
=================================
Runs all 81 validator checks from the 6 validator modules against the
``thai_residential_small`` golden case.

Test markers
------------
- ``golden_fast`` — Quick-loading tests (fixture loading + metric validation)
- ``golden_full``  — Full validator logic execution

Reference: SCAFFOLD Artifact Golden Test Strategy v1.1, Phase F
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.golden.validators.dxf_validator import validate_dxf
from tests.golden.validators.bim_validator import validate_bim
from tests.golden.validators.xlsx_validator import validate_xlsx
from tests.golden.validators.pdf_validator import validate_pdf
from tests.golden.validators.load_validator import validate_load
from tests.golden.validators.cross_artifact import validate_cross_artifact


# ═══════════════════════════════════════════════════════════════════════════
# DXF Validator — 18 tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_fast
class TestDXFValidator:
    """Run all 18 DXF validator checks in metrics-only mode."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_dxf(
            None,
            thai_residential_small["expected_dxf_metrics"],
            thai_residential_small["expected_cair"],
        )

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_dxf_01_file_validity(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-01").passed, self._get(results, "DXF-01").message

    def test_dxf_02_units(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-02").passed, self._get(results, "DXF-02").message

    def test_dxf_03_layers(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-03").passed, self._get(results, "DXF-03").message

    def test_dxf_04_blocks(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-04").passed, self._get(results, "DXF-04").message

    def test_dxf_05_xdata(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-05").passed, self._get(results, "DXF-05").message

    def test_dxf_06_entity_counts(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-06").passed, self._get(results, "DXF-06").message

    def test_dxf_07_coordinate_tolerance(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-07").passed, self._get(results, "DXF-07").message

    def test_dxf_08_wall_closure(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-08").passed, self._get(results, "DXF-08").message

    def test_dxf_09_room_polygon(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-09").passed, self._get(results, "DXF-09").message

    def test_dxf_10_skew_alignment(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-10").passed, self._get(results, "DXF-10").message

    def test_dxf_11_symbol_placement(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-11").passed, self._get(results, "DXF-11").message

    def test_dxf_12_no_duplicates(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-12").passed, self._get(results, "DXF-12").message

    def test_dxf_13_round_trip(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-13").passed, self._get(results, "DXF-13").message

    def test_dxf_14_layer_convention(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-14").passed, self._get(results, "DXF-14").message

    def test_dxf_15_thai_font(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-15").passed, self._get(results, "DXF-15").message

    def test_dxf_16_door_swing(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-16").passed, self._get(results, "DXF-16").message

    def test_dxf_17_paper_space(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-17").passed, self._get(results, "DXF-17").message

    def test_dxf_18_dimension_accuracy(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "DXF-18").passed, self._get(results, "DXF-18").message


# ═══════════════════════════════════════════════════════════════════════════
# BIM Validator — 14 tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_fast
class TestBIMValidator:
    """Run all 14 BIM validator checks."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_bim(
            thai_residential_small["expected_bim_metrics"],
            thai_residential_small["expected_cair"],
        )

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_bim_01_rooms_present(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-01").passed, self._get(results, "BIM-01").message

    def test_bim_02_components_per_room(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-02").passed, self._get(results, "BIM-02").message

    def test_bim_03_id_uniqueness(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-03").passed, self._get(results, "BIM-03").message

    def test_bim_04_parent_child_valid(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-04").passed, self._get(results, "BIM-04").message

    def test_bim_05_host_validation(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-05").passed, self._get(results, "BIM-05").message

    def test_bim_06_source_confidence(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-06").passed, self._get(results, "BIM-06").message

    def test_bim_07_unknown_flag(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-07").passed, self._get(results, "BIM-07").message

    def test_bim_08_quantity_totals(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-08").passed, self._get(results, "BIM-08").message

    def test_bim_09_no_duplicates(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-09").passed, self._get(results, "BIM-09").message

    def test_bim_10_cross_artifact_count(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-10").passed, self._get(results, "BIM-10").message

    def test_bim_11_discipline_coverage(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-11").passed, self._get(results, "BIM-11").message

    def test_bim_12_circuit_ids(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-12").passed, self._get(results, "BIM-12").message

    def test_bim_13_clash_detection(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-13").passed, self._get(results, "BIM-13").message

    def test_bim_14_code_clearance(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "BIM-14").passed, self._get(results, "BIM-14").message


# ═══════════════════════════════════════════════════════════════════════════
# XLSX Validator — 13 tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_fast
class TestXLSXValidator:
    """Run all 13 XLSX validator checks in metrics-only mode."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_xlsx(
            None,
            thai_residential_small["expected_xlsx_metrics"],
            thai_residential_small["expected_cair"],
        )

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_xlsx_01_file_opens(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-01").passed, self._get(results, "XLSX-01").message

    def test_xlsx_02_sheet_names(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-02").passed, self._get(results, "XLSX-02").message

    def test_xlsx_03_headers(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-03").passed, self._get(results, "XLSX-03").message

    def test_xlsx_04_cell_values(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-04").passed, self._get(results, "XLSX-04").message

    def test_xlsx_05_formulas(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-05").passed, self._get(results, "XLSX-05").message

    def test_xlsx_06_number_format(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-06").passed, self._get(results, "XLSX-06").message

    def test_xlsx_07_audit_sheet(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-07").passed, self._get(results, "XLSX-07").message

    def test_xlsx_08_boq_total(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-08").passed, self._get(results, "XLSX-08").message

    def test_xlsx_09_boq_quantity(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-09").passed, self._get(results, "XLSX-09").message

    def test_xlsx_10_normalization(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-10").passed, self._get(results, "XLSX-10").message

    def test_xlsx_11_subtotals(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-11").passed, self._get(results, "XLSX-11").message

    def test_xlsx_12_thai_vat(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-12").passed, self._get(results, "XLSX-12").message

    def test_xlsx_13_catalog_refs(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XLSX-13").passed, self._get(results, "XLSX-13").message


# ═══════════════════════════════════════════════════════════════════════════
# PDF Validator — 12 tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_fast
class TestPDFValidator:
    """Run all 12 PDF validator checks in metrics-only mode."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_pdf(
            None,
            thai_residential_small["expected_pdf_metrics"],
            thai_residential_small["expected_cair"],
        )

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_pdf_01_file_opens(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-01").passed, self._get(results, "PDF-01").message

    def test_pdf_02_pdfa_compliance(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-02").passed, self._get(results, "PDF-02").message

    def test_pdf_03_text_extraction(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-03").passed, self._get(results, "PDF-03").message

    def test_pdf_04_metadata(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-04").passed, self._get(results, "PDF-04").message

    def test_pdf_05_page_count(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-05").passed, self._get(results, "PDF-05").message

    def test_pdf_06_table_data(self, thai_residential_small: dict[str, Any]) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-06").passed, self._get(results, "PDF-06").message

    def test_pdf_07_visual_regression(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-07").passed, self._get(results, "PDF-07").message

    def test_pdf_08_signature_blocks(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-08").passed, self._get(results, "PDF-08").message

    def test_pdf_09_security_scan(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-09").passed, self._get(results, "PDF-09").message

    def test_pdf_10_toc_sections(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-10").passed, self._get(results, "PDF-10").message

    def test_pdf_11_accessibility(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-11").passed, self._get(results, "PDF-11").message

    def test_pdf_12_threat_scan(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "PDF-12").passed, self._get(results, "PDF-12").message


# ═══════════════════════════════════════════════════════════════════════════
# Load Validator — 14 tests (SAFETY CRITICAL)
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_full
class TestLoadValidator:
    """Run all 14 load validator checks (safety critical)."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_load(thai_residential_small["expected_cair"])

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_load_01_calculation_values(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-01").passed, self._get(results, "LOAD-01").message

    def test_load_02_audit_trail(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-02").passed, self._get(results, "LOAD-02").message

    def test_load_03_unit_consistency(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-03").passed, self._get(results, "LOAD-03").message

    def test_load_04_monotonicity(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-04").passed, self._get(results, "LOAD-04").message

    def test_load_05_rounding_policy(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-05").passed, self._get(results, "LOAD-05").message

    def test_load_06_wire_size(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-06").passed, self._get(results, "LOAD-06").message

    def test_load_07_voltage_drop(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-07").passed, self._get(results, "LOAD-07").message

    def test_load_08_demand_factor(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-08").passed, self._get(results, "LOAD-08").message

    def test_load_09_diversity(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-09").passed, self._get(results, "LOAD-09").message

    def test_load_10_spare_capacity(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-10").passed, self._get(results, "LOAD-10").message

    def test_load_11_conduit_fill(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-11").passed, self._get(results, "LOAD-11").message

    def test_load_12_neutral_sizing(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-12").passed, self._get(results, "LOAD-12").message

    def test_load_13_grounding(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-13").passed, self._get(results, "LOAD-13").message

    def test_load_14_sc_current(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "LOAD-14").passed, self._get(results, "LOAD-14").message


# ═══════════════════════════════════════════════════════════════════════════
# Cross-Artifact Validator — 10 tests
# ═══════════════════════════════════════════════════════════════════════════


@pytest.mark.golden_full
class TestCrossArtifactValidator:
    """Run all 10 cross-artifact consistency checks."""

    def _validate(self, thai_residential_small: dict[str, Any]):
        return validate_cross_artifact(
            thai_residential_small["expected_cair"],
            thai_residential_small["expected_dxf_metrics"],
            thai_residential_small["expected_bim_metrics"],
            thai_residential_small["expected_xlsx_metrics"],
            thai_residential_small["expected_pdf_metrics"],
            thai_residential_small["expected_boq_metrics"],
        )

    def _get(self, results, check_id: str):
        return next(r for r in results if r.check_id == check_id)

    def test_xart_01_room_count(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-01").passed, self._get(results, "XART-01").message

    def test_xart_02_component_count(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-02").passed, self._get(results, "XART-02").message

    def test_xart_03_area_totals(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-03").passed, self._get(results, "XART-03").message

    def test_xart_04_cost_totals(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-04").passed, self._get(results, "XART-04").message

    def test_xart_05_floor_count(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-05").passed, self._get(results, "XART-05").message

    def test_xart_06_engineering_params(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-06").passed, self._get(results, "XART-06").message

    def test_xart_07_circuit_ids(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-07").passed, self._get(results, "XART-07").message

    def test_xart_08_component_positions(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-08").passed, self._get(results, "XART-08").message

    def test_xart_09_spec_versions(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-09").passed, self._get(results, "XART-09").message

    def test_xart_10_boq_traceability(
        self, thai_residential_small: dict[str, Any]
    ) -> None:
        results = self._validate(thai_residential_small)
        assert self._get(results, "XART-10").passed, self._get(results, "XART-10").message
