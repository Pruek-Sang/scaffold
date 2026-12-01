"""Positive workflow inputs need area consistency and room-program capacity."""
import ast
from decimal import Decimal
from pathlib import Path
import re

import pytest

from app.services.calculators.room_program import build_residential_room_program
from tests.helpers.room_program_source_readback import minimum_approved_room_rectangles, room_strip_infeasibility
from tests.integration.test_phase28h_design_run_roundtrip import _BASE_BRIEF


def test_positive_brief_fixture_area_equals_its_declared_dimensions():
    area = re.search(r"land (\d+(?:\.\d+)?) sq\.wah", _BASE_BRIEF)
    width = re.search(r"width (\d+(?:\.\d+)?) m", _BASE_BRIEF)
    depth = re.search(r"depth (\d+(?:\.\d+)?) m", _BASE_BRIEF)
    assert area is not None and width is not None and depth is not None
    declared = Decimal(area[1]) * 4
    rectangle = Decimal(width[1]) * Decimal(depth[1])
    assert declared == rectangle, ("POSITIVE_BRIEF_CONTRADICTORY_SITE_AREA", declared, rectangle)


def test_positive_solar_price_workflow_fixture_has_room_capacity():
    width = Decimal(re.search(r"width (\d+(?:\.\d+)?) m", _BASE_BRIEF)[1]) - Decimal("4.15")
    depth = Decimal(re.search(r"depth (\d+(?:\.\d+)?) m", _BASE_BRIEF)[1]) - Decimal("5.15")
    for bedrooms, bathrooms in ((2, 1), (2, 2), (3, 3)):
        program = build_residential_room_program(floor_count=1, bedroom_count=bedrooms,
                                                bathroom_count=bathrooms, car_count=1)[0]
        certificate = room_strip_infeasibility(minimum_approved_room_rectangles(program), width, depth)
        assert certificate is None, ("POSITIVE_WORKFLOW_PHYSICALLY_INFEASIBLE", bedrooms, bathrooms, certificate)


@pytest.mark.parametrize("bedrooms,bathrooms,width,depth", [(2, 1, "7.85", "10.85"), (3, 2, "5.85", "14.85")])
def test_original_rejected_program_has_independent_exact_certificate(bedrooms, bathrooms, width, depth):
    program = build_residential_room_program(floor_count=1, bedroom_count=bedrooms,
                                            bathroom_count=bathrooms, car_count=1)[0]
    rows = minimum_approved_room_rectangles(program)
    certificate = room_strip_infeasibility(rows, width, depth)
    assert certificate is not None
    assert Decimal(certificate["demand_weighted_m"]) > Decimal(certificate["available_weighted_m"])
    assert set(certificate["weights"]) == {row["room_code"] for row in program}
    # Independently verify every horizontal subset, not only the search's claim.
    for mask in range(1, 1 << len(rows)):
        subset = [row for i, row in enumerate(rows) if mask & (1 << i)]
        if sum(row["width_m"] for row in subset) <= Decimal(width):
            assert sum(certificate["weights"][row["room_code"]] for row in subset) <= certificate["slice_capacity"]
    # Larger bounds invalidate this particular infeasibility proof; never call
    # absence of a certificate a complete accessible-layout/engineering proof.
    assert room_strip_infeasibility(rows, "11.85", "19.85") is None


def test_complete_source_integration_does_not_patch_core_generators():
    path = Path(__file__).resolve().parents[1] / "integration/test_phase28h_design_run_roundtrip.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                    and node.name == "test_phase28i_complete_source_brief_variation")
    assert "monkeypatch" not in {argument.arg for argument in function.args.args}, "CORE_GENERATOR_PATCH_POLICY"
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr in {"setattr", "patch", "patch_object"} for node in ast.walk(function)), (
                       "CORE_GENERATOR_PATCH_POLICY")


def test_complete_source_sites_are_explicit_and_preserve_scenario_intent():
    from tests.integration.test_phase28h_design_run_roundtrip import test_phase28i_complete_source_brief_variation

    mark, = [mark for mark in test_phase28i_complete_source_brief_variation.pytestmark if mark.name == "parametrize"]
    names = mark.args[0].split(",")
    cases = {row[0]: dict(zip(names, row, strict=True)) for row in mark.args[1]}
    assert set(cases) == {"one-floor-basic", "one-floor-wet-core", "two-floor-three-phase", "two-floor-solar"}
    for case, row in cases.items():
        assert row["land_area_sqw"]*4 == row["plot_width_m"]*row["plot_depth_m"], case
        expected_site = (100, 16, 25) if case == "one-floor-wet-core" else (50, 10, 20)
        assert tuple(row[key] for key in ("land_area_sqw", "plot_width_m", "plot_depth_m")) == expected_site
    wet = cases["one-floor-wet-core"]
    assert tuple(wet[key] for key in ("floors", "bedrooms", "bathrooms", "phases", "orientation", "roof", "solar", "variant")) == (
        1, 3, 2, 1, "east", "gable", "ready", "wet_core_left")
    programme = build_residential_room_program(floor_count=1, bedroom_count=3, bathroom_count=2, car_count=1)[0]
    assert room_strip_infeasibility(minimum_approved_room_rectangles(programme), "5.85", "14.85") is not None


def test_positive_setback_site_is_consistent_and_preserves_original_rejection_site():
    from tests.integration.test_phase28i_site_validation import SETBACK_POSITIVE_BRIEF, VALID_BRIEF

    for prompt, expected in ((VALID_BRIEF, ("50", "10", "20")), (SETBACK_POSITIVE_BRIEF, ("60", "10", "24"))):
        values = tuple(re.search(pattern, prompt)[1] for pattern in (
            r"land (\d+) sq\.wah", r"width (\d+) m", r"depth (\d+) m"))
        assert values == expected
        assert Decimal(values[0])*4 == Decimal(values[1])*Decimal(values[2])
    assert SETBACK_POSITIVE_BRIEF.replace("land 60 sq.wah width 10 m depth 24 m",
                                         "land 50 sq.wah width 10 m depth 20 m") == VALID_BRIEF
    assert Decimal("24")-Decimal("7")-Decimal("2.15") == Decimal("20")-Decimal("3")-Decimal("2.15")
