"""Future semantic tests for A6, A7, C4, X3 documents.

These documents are NEW in v1.1 (DoD §1.2) but their generators are planned
for M3/M3.5 milestones. These tests define WHAT the product must deliver
when generators are implemented.

Each test uses @pytest.mark.skip with explicit owner/rationale/unblock condition.
When the generator is built, the skip should be removed and the test should pass.

These tests serve as a SPEC that prevents scope creep and ensures quality
when the generators arrive.
"""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.future, pytest.mark.golden_full]

# ══════════════════════════════════════════════════════════════════════════
# A6 — Building Sections
# Planned: M3 (2026-09-15)
# ══════════════════════════════════════════════════════════════════════════


@pytest.mark.skip(
    reason="M3 (2026-09-15): needs section-cut logic + wall topology data. "
    "Owner: M3 milestone. Unblock: when section generator and wall intersection data are available.",
)
def test_a6_building_section_has_at_least_two_cuts() -> None:
    """A6: Building sections must show at least 2 distinct cutting-plane cuts
    (typically longitudinal and cross-section) to adequately describe internal
    vertical relationships.

    The section generator must:
    - Accept a cutting-plane definition (position, direction, elevation range).
    - Produce a section drawing with visible wall/floor/roof intersections.
    - Support multiple cutting planes.
    """
    raise AssertionError(
        "M3 (2026-09-15): A6 building section generator not yet implemented. "
        "When built, this test will verify section-cut count >= 2, "
        "cutting-plane orientation labels, and wall intersection visibility."
    )


@pytest.mark.skip(
    reason="M3 (2026-09-15): needs floor z_top_mm data in DB. "
    "Owner: M3 milestone. Unblock: when floor elevation data is stored and queryable.",
)
def test_a6_floor_levels_labeled_correctly() -> None:
    """A6: Each floor level in a building section must be labeled with its
    correct elevation (z_top_mm or relative height datum).

    The section generator must:
    - Query floor z_top_mm from the design database.
    - Render elevation labels at each floor cut line.
    - Use consistent datum (e.g., GL ± 0.000).
    """
    raise AssertionError(
        "M3 (2026-09-15): floor level labeling not yet implemented. "
        "When built, this test will verify z_top_mm labels exist for each floor "
        "and match expected elevation from the structural model."
    )


@pytest.mark.skip(
    reason="M3 (2026-09-15): needs wall thickness data from wall topology. "
    "Owner: M3 milestone. Unblock: when wall thickness is available in element properties.",
)
def test_a6_wall_thickness_shown() -> None:
    """A6: Section drawings must indicate wall thickness for each intersected
    wall segment.

    The section generator must:
    - Identify all walls intersecting the cutting plane.
    - Read wall thickness from element properties.
    - Render thickness dimension or annotation on the section.
    """
    raise AssertionError(
        "M3 (2026-09-15): wall thickness annotation not yet implemented. "
        "When built, this test will verify that intersected walls display "
        "thickness dimension in mm with correct values."
    )


@pytest.mark.skip(
    reason="M3 (2026-09-15): depends on C4 foundation data. "
    "Owner: M3 milestone. Unblock: when C4 foundation plan generator produces footing/grade-beam geometry.",
)
def test_a6_ground_line_and_foundation_visible() -> None:
    """A6: Section must show ground line and foundation profile (footing,
    grade beam, slab-on-grade) below the lowest floor.

    The section generator must:
    - Read foundation geometry from C4 generator output.
    - Render ground line with below-grade hatching.
    - Show foundation elements in the section cut.
    """
    raise AssertionError(
        "M3 (2026-09-15): ground line and foundation visibility not yet implemented. "
        "When built, this test will verify ground line, foundation profile, "
        "and below-grade hatching are visible in the section."
    )


# ══════════════════════════════════════════════════════════════════════════
# A7 — Roof Plan
# Planned: M3.5 (2026-09-30)
# ══════════════════════════════════════════════════════════════════════════


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs roof geometry data from brief/spec. "
    "Owner: M3.5 milestone. Unblock: when roof type field is populated in design output.",
)
def test_a7_roof_type_indicated() -> None:
    """A7: Roof plan must indicate the roof type (e.g., gable, hip, flat, skillion)
    as determined from brief/spec.

    The roof plan generator must:
    - Read roof_type from project spec or brief mapping.
    - Render roof type label on the plan.
    - Use correct roof geometry for the type.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): roof type indication not yet implemented. "
        "When built, this test will verify roof type label matches the brief spec "
        "and roof geometry is consistent with the declared type."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs RoofConfig model with slope ratio data. "
    "Owner: M3.5 milestone. Unblock: when RoofConfig is added to design schema.",
)
def test_a7_slope_ratio_present() -> None:
    """A7: Roof plan must display the slope ratio (e.g., 4:12, 25°) or
    indicate 'flat' for zero-slope roofs.

    The roof plan generator must:
    - Calculate or retrieve roof slope from RoofConfig.
    - Render slope annotation (ratio or angle) on the plan.
    - Show slope arrows for sloped roofs.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): slope ratio display not yet implemented. "
        "When built, this test will verify slope ratio annotation is present "
        "and mathematically consistent with roof geometry."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs drainage calculation from roof area + rainfall data. "
    "Owner: M3.5 milestone. Unblock: when downspout sizing module is implemented.",
)
def test_a7_drainage_downspouts_shown() -> None:
    """A7: Roof plan must indicate downspout locations and gutter runs.

    The roof plan generator must:
    - Calculate minimum downspout count from roof area and local rainfall intensity.
    - Place downspouts at corners and mid-span (if span > threshold).
    - Show gutter flow direction arrows.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): drainage downspout layout not yet implemented. "
        "When built, this test will verify downspout locations, count >= 2, "
        "and flow direction arrows are present."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs material catalog with roofing options. "
    "Owner: M3.5 milestone. Unblock: when roofing materials are in the catalog.",
)
def test_a7_material_specified() -> None:
    """A7: Roof plan must specify the roofing material (e.g., concrete tile,
    metal sheet, asphalt shingle) from the material catalog.

    The roof plan generator must:
    - Read roof material from project spec or material catalog.
    - Render material label on the plan.
    - Use matching hatch pattern for the material type.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): roof material specification not yet implemented. "
        "When built, this test will verify material label matches catalog entry "
        "and hatch pattern corresponds to the specified material."
    )


# ══════════════════════════════════════════════════════════════════════════
# C4 — Foundation Plan
# Planned: M3.5 (2026-09-30)
# ══════════════════════════════════════════════════════════════════════════


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): depends on C1 structural calc output for footing sizing. "
    "Owner: M3.5 milestone. Unblock: when C1 structural calculator produces footing dimensions.",
)
def test_c4_footing_schedule_present() -> None:
    """C4: Foundation plan must include a footing schedule table with footing
    type, dimensions (width × depth), and reinforcement.

    The foundation plan generator must:
    - Read footing data from C1 structural calculation results.
    - Generate a schedule table with rows per unique footing type.
    - Include columns: type, width (mm), depth (mm), reinforcement.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): footing schedule not yet implemented. "
        "When built, this test will verify the schedule table has at least 1 row, "
        "with width, depth, and reinforcement columns populated."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs soil assumption data from site analysis. "
    "Owner: M3.5 milestone. Unblock: when soil bearing capacity field is added to project spec.",
)
def test_c4_soil_bearing_capacity_specified() -> None:
    """C4: Foundation plan must specify the assumed soil bearing capacity
    (e.g., 150 kN/m²) used for foundation design.

    The foundation plan generator must:
    - Read soil bearing capacity from project spec or site analysis.
    - Render the value as a note or label on the plan.
    - Add a note if using default assumption (e.g., 'assumed 120 kN/m²').
    """
    raise AssertionError(
        "M3.5 (2026-09-30): soil bearing capacity annotation not yet implemented. "
        "When built, this test will verify declared bearing capacity >= 80 kN/m² "
        "and the value is visible on the plan."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs engineer notes template for professional sign-off. "
    "Owner: M3.5 milestone. Unblock: when engineer notes module is implemented.",
)
def test_c4_engineer_supervision_note() -> None:
    """C4: Foundation plan must include a general note about licensed engineer
    supervision for foundation construction.

    The foundation plan generator must:
    - Generate a standard engineer supervision note.
    - Include space for engineer name, license number, and signature.
    - Reference applicable building codes (e.g., Thai Building Control Act).
    """
    raise AssertionError(
        "M3.5 (2026-09-30): engineer supervision note not yet implemented. "
        "When built, this test will verify the note contains engineer, license, "
        "and code reference fields."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs grade beam calculation from wall load data. "
    "Owner: M3.5 milestone. Unblock: when grade beam sizing module is implemented.",
)
def test_c4_grade_beams_shown() -> None:
    """C4: Foundation plan must show grade beam layout with dimensions.

    The foundation plan generator must:
    - Calculate grade beam positions from wall load paths.
    - Render grade beam outlines with width × depth annotation.
    - Show beam continuity at corners and intersections.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): grade beam layout not yet implemented. "
        "When built, this test will verify grade beam annotations, dimensions, "
        "and continuity at intersections."
    )


# ══════════════════════════════════════════════════════════════════════════
# X3 — Site Plan
# Planned: M3.5 (2026-09-30)
# ══════════════════════════════════════════════════════════════════════════


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs lot polygon from brief land_area_sqw + shape. "
    "Owner: M3.5 milestone. Unblock: when lot boundary generator produces a polygonal boundary.",
)
def test_x3_lot_boundary_with_dimensions() -> None:
    """X3: Site plan must show the lot boundary with total area annotation and
    side dimensions.

    The site plan generator must:
    - Generate a lot polygon from brief data (land_area_sqw, front_orientation).
    - Annotate each boundary segment with length (m).
    - Display total lot area in sqw and m².
    """
    raise AssertionError(
        "M3.5 (2026-09-30): lot boundary display not yet implemented. "
        "When built, this test will verify boundary polygon has >= 3 sides, "
        "side dimensions are annotated, and total area matches brief."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs Thai Building Control Act setback rules DB. "
    "Owner: M3.5 milestone. Unblock: when setback rule engine is implemented.",
)
def test_x3_setback_compliance_table() -> None:
    """X3: Site plan must include a setback compliance table showing required
    vs. provided setbacks for front, rear, left, and right sides per Thai
    Building Control Act.

    The site plan generator must:
    - Query setback rules by zone type from the building control database.
    - Calculate provided setbacks from building footprint + lot boundary.
    - Generate a compliance table comparing required vs. provided values.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): setback compliance table not yet implemented. "
        "When built, this test will verify the compliance table has rows for "
        "front/rear/left/right with required vs. provided values."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs compass orientation data from brief. "
    "Owner: M3.5 milestone. Unblock: when compass rose module is implemented.",
)
def test_x3_north_arrow_present() -> None:
    """X3: Site plan must include a north arrow indicating true or magnetic north.

    The site plan generator must:
    - Read site orientation from brief mapping (front_orientation).
    - Render a compass rose or north arrow symbol.
    - Annotate with 'N' label at correct orientation.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): north arrow not yet implemented. "
        "When built, this test will verify north arrow is present and "
        "orientation matches front_orientation from brief."
    )


@pytest.mark.skip(
    reason="M3.5 (2026-09-30): needs driveway layout logic from parking + site access. "
    "Owner: M3.5 milestone. Unblock: when driveway path planner is implemented.",
)
def test_x3_driveway_shown() -> None:
    """X3: Site plan must show the driveway path from road frontage to the
    parking area.

    The site plan generator must:
    - Calculate driveway path from site access point (road side) to parking.
    - Render driveway with width annotation (minimum 3.5m for single car).
    - Show parking area with stall dimensions.
    """
    raise AssertionError(
        "M3.5 (2026-09-30): driveway path not yet implemented. "
        "When built, this test will verify driveway width >= 3.5m, "
        "path connects road to parking, and parking stall dimensions are shown."
    )
