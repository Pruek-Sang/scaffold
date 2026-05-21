"""Current tests for File 01 fixture loading and scenario shape."""

from __future__ import annotations

import pytest

from tests.fixtures.loader import (
    get_scenario,
    load_flag_combinations,
    load_orientation_permutations,
    load_scenarios,
)


pytestmark = [pytest.mark.current, pytest.mark.golden_fast]


def test_loads_six_named_scenarios() -> None:
    scenarios = load_scenarios()

    assert set(scenarios) == {"A", "B", "C", "D", "E", "F"}
    assert scenarios["A"].name == "canonical_2f_3br_2bath_50sqwah_north"
    assert "OWNER-SUMMARY" in scenarios["A"].required_documents


def test_scenario_a_contains_locked_golden_values() -> None:
    scenario = get_scenario("A")

    assert scenario.expected_spec["program.floor_count.value"] == 2
    assert scenario.expected_spec["program.bedroom_count.value"] == 3
    assert scenario.expected_spec["program.bathroom_count.value"] == 2
    assert scenario.expected_spec["site.area_sqw.value"] == 50
    assert scenario.expected_spec["site.front_orientation.value"] == "north"
    assert scenario.expected_spec["budget.total_thb.value"] == 2500000


def test_orientation_permutations_cover_eight_directions() -> None:
    orientations = load_orientation_permutations()

    assert orientations == (
        "north",
        "northeast",
        "east",
        "southeast",
        "south",
        "southwest",
        "west",
        "northwest",
    )


def test_flag_combinations_cover_boolean_matrix() -> None:
    combinations = load_flag_combinations()
    ids = {str(item["id"]) for item in combinations}

    assert len(combinations) == 8
    assert {"baseline", "solar", "ev", "solar_ev_accessibility"}.issubset(ids)
    for item in combinations:
        assert {"has_solar", "has_ev", "accessibility"}.issubset(item)


def test_unknown_scenario_raises_clear_error() -> None:
    with pytest.raises(KeyError, match="Unknown scenario id"):
        get_scenario("Z")
