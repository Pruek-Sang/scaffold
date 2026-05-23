"""Phase 23.6 future-contract tests — NEVER run in CI.

This file is excluded from CI via pytest.ini addopts --ignore.
It documents the expected contracts for generators that do not yet exist,
so that when Phase 23.6 or Migration 020 implements them, these tests
provide the acceptance criteria.

Run manually with:
    py -3 -m pytest tests/semantic/test_phase_23_6_contracts.py -v --override-ini="addopts="
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.future]


# ── Phase 23.6: New generators (C4, X2, X3) ─────────────────────────────────


class TestC4FoundationSchedule:
    """C4 Foundation Schedule — Phase 23.6 target.

    Requires: foundation/soil data from Layer 5 calculator output.
    Current status: NO_GEN — no generator code exists.
    """

    def test_c4_foundation_schedule_exists(self) -> None:
        """C4 must produce a foundation schedule document with soil data."""
        pytest.skip("Phase 23.6: New generator C4 — foundation schedule table")


class TestX2ValidationReport:
    """X2 Validation Report — Phase 23.6 target.

    Requires: validation engine that aggregates all discipline outputs.
    Current status: NO_GEN — no generator code exists.
    """

    def test_x2_validation_report_exists(self) -> None:
        """X2 must produce a validation report checking all 22 doc codes."""
        pytest.skip("Phase 23.6: New generator X2 — validation engine + report")

    def test_x2_lists_pass_fail_per_document(self) -> None:
        """X2 must show per-document pass/fail status."""
        pytest.skip("Phase 23.6: X2 per-document validation results")


class TestX3SitePlan:
    """X3 Site Plan — Phase 23.6 target.

    Requires: site boundary/lot polygon data.
    Current status: NO_GEN — no generator code exists.
    """

    def test_x3_site_plan_exists(self) -> None:
        """X3 must produce a rectangular site plan with setback compliance."""
        pytest.skip("Phase 23.6: New generator X3 — site plan generator")

    def test_x3_shows_setback_lines(self) -> None:
        """X3 must draw setback lines for front/side/rear per Thai regulations."""
        pytest.skip("Phase 23.6: X3 setback compliance drawing")


# ── Phase 23.6: Generator enrichment ────────────────────────────────────────


class TestE2PhaseSplit:
    """E2 Load Schedule phase split — Phase 23.6 target.

    Requires: calculator change to emit service type (1ph vs 3ph) and phase columns.
    Current status: HAS_GEN_SHALLOW — schedule generator exists but no phase columns.
    """

    def test_e2_has_service_type_declaration(self) -> None:
        """E2 must declare service type (single-phase vs three-phase)."""
        pytest.skip("Phase 23.6: E2 phase split — service type 1ph/3ph")

    def test_e2_has_phase_column_when_3ph(self) -> None:
        """E2 must show L1/L2/L3 columns when service is three-phase."""
        pytest.skip("Phase 23.6: E2 phase split — L1/L2/L3 columns")


# ── Migration 020: Blocked generators (need geometry runtime model) ─────────


class TestA2Elevation:
    """A2 Elevation — Migration 020 target (BLOCKED).

    Requires: building massing model — wall/opening geometry not yet in data model.
    Current status: NO_GEN — blocked by Migration 020 Opening Model.
    """

    def test_a2_elevation_exists(self) -> None:
        """A2 must produce a massing-based elevation with FFL + height dims."""
        pytest.skip("Migration 020: A2 elevation needs building massing model — no wall/opening data")


class TestA6BuildingSections:
    """A6 Building Sections — Migration 020 target (BLOCKED).

    Requires: section-cut logic + wall topology.
    Current status: NO_GEN — blocked by Migration 020.
    """

    def test_a6_section_exists(self) -> None:
        """A6 must produce building sections from section-cut geometry."""
        pytest.skip("Migration 020: A6 needs section-cut logic + wall topology")


class TestA7RoofPlan:
    """A7 Roof Plan — Migration 020 target (BLOCKED).

    Requires: roof geometry data.
    Current status: NO_GEN — blocked by Migration 020.
    """

    def test_a7_roof_plan_exists(self) -> None:
        """A7 must produce a roof plan from roof geometry data."""
        pytest.skip("Migration 020: A7 needs roof geometry model")


class TestE3LightingRCP:
    """E3 Lighting RCP — Migration 020 target (BLOCKED).

    Requires: fixture placement + ceiling grid data.
    Current status: NO_GEN — blocked by Migration 020.
    """

    def test_e3_lighting_rcp_exists(self) -> None:
        """E3 must produce a reflected ceiling plan with lighting layout."""
        pytest.skip("Migration 020: E3 needs fixture placement + ceiling grid data")


class TestE4ReceptaclePlan:
    """E4 Receptacle Plan — Migration 020 target (BLOCKED).

    Requires: outlet placement data.
    Current status: NO_GEN — blocked by Migration 020.
    """

    def test_e4_receptacle_plan_exists(self) -> None:
        """E4 must produce a receptacle plan with outlet locations."""
        pytest.skip("Migration 020: E4 needs outlet placement data")
