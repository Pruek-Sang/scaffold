"""Future document-quality contracts from File 02.

The current suite already opens generated PDF, XLSX, DXF, and ZIP artifacts.
These cases capture the construction-ready semantic gates that are not yet safe
to make blocking in the current CI path.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.future, pytest.mark.golden_full]


@pytest.mark.skip(reason="GitHub #43: PDF/A validation is not wired into exports yet.")
def test_pdf_exports_validate_against_pdfa_profile() -> None:
    """Every discipline PDF should pass the selected archival PDF profile."""

    raise AssertionError(
        "Run PDF/A validation for owner, engineer, and contractor PDF artifacts."
    )


@pytest.mark.skip(reason="GitHub #43: door/window schedule exports are not complete yet.")
def test_architecture_door_and_window_schedules_match_brief() -> None:
    """Door and window schedule rows must match scenario room/program intent."""

    raise AssertionError(
        "Open schedule workbooks and compare door/window counts against scenarios.yaml."
    )


@pytest.mark.skip(reason="GitHub #43: formula-level workbook assertions are pending.")
def test_xlsx_exports_preserve_formulas_units_and_totals() -> None:
    """BOQ workbooks must preserve formulas, units, quantities, and totals."""

    raise AssertionError(
        "Load XLSX formulas and assert discipline totals reconcile to scenario outputs."
    )


@pytest.mark.skip(reason="GitHub #43: DXF round-trip CAD parser coverage is pending.")
def test_dxf_exports_round_trip_without_geometry_loss() -> None:
    """DXF files should reopen and retain layer, unit, and room geometry metadata."""

    raise AssertionError(
        "Reopen DXF output and compare geometry/layer counts to model-derived expectations."
    )


@pytest.mark.skip(reason="GitHub #43: package manifest checksums are pending.")
def test_zip_manifest_hashes_match_archive_entries() -> None:
    """ZIP manifest checksums must match the bytes of every archived artifact."""

    raise AssertionError(
        "Read manifest hashes and compare them against SHA-256 of each ZIP entry."
    )
