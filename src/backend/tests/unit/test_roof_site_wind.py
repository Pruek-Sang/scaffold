"""Roof wind from the site province (มยผ. 1311-50), and its use by the draft roof framing."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from app.services.brief_configuration import FIELDS
from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.roof_draft_design import read_draft_design, with_draft_design
from app.services.calculators.roof_site_wind import PROVINCE_GROUP, REFERENCE_PROVINCE, site_wind
from tests.unit.civil.test_civil_v2_benchmarks import (
    _asymmetric_one_storey_gable_with_canopy, _l_shaped_hip_two_storey_house,
)


@pytest.mark.parametrize("site,group,speed,factor", [
    ({"province": "กรุงเทพมหานคร"}, "1", 25.0, 1.0),
    ({"province": "ชลบุรี"}, "1", 25.0, 1.0),
    ({"province": {"value": "เชียงใหม่", "source": "user"}}, "3", 29.0, 1.0),
    ({"province": "จังหวัดภูเก็ต"}, "4B", 25.0, 1.08),
    ({"province": "ปัตตานี"}, "4A", 25.0, 1.2),
    ({"province": "ตาก"}, "2", 27.0, 1.0),
    ({"province": "ตาก", "district": "อุ้งผาง"}, "1", 25.0, 1.0),
    ({"province": "นครศรีธรรมราช"}, "4A", 25.0, 1.2),
    ({"province": "นครศรีธรรมราช", "district": "ทุ่งสง"}, "4B", 25.0, 1.08),
])
def test_speed_group_follows_the_table_of_the_standard(
    site: dict[str, Any], group: str, speed: float, factor: float,
) -> None:
    record = site_wind(site)
    assert (record["group"], record["v50_m_s"], record["typhoon_factor"]) == (group, speed, factor)
    assert record["status"] == "PROVINCE_SUPPLIED" and record["engineer_hold"] is True and record["terrain"] == "A"


def test_missing_location_is_a_stated_assumption_and_an_unknown_one_takes_the_strongest_wind() -> None:
    assumed = site_wind(None)
    assert assumed["province"] == REFERENCE_PROVINCE and assumed["status"] == "ASSUMED_REFERENCE_LOCATION"
    assert "not a surveyed site" in assumed["note"] and assumed["engineer_hold"] is True
    unknown = site_wind({"province": "Atlantis"})
    assert unknown["status"] == "UNKNOWN_PROVINCE" and unknown["v50_m_s"] * unknown["typhoon_factor"] == 30.0
    # The Brief offers every province of the calculator and starts with the reference location.
    choices = [value for value, _ in FIELDS["site.province"][3]]
    assert choices[0] == REFERENCE_PROVINCE and set(choices) == PROVINCE_GROUP.keys() and len(choices) == 77


@pytest.fixture(scope="module")
def house() -> tuple[dict[str, Any], list[str]]:
    source = deepcopy(_asymmetric_one_storey_gable_with_canopy())
    source.pop("roof_draft_design_basis")
    planes = source["ancillary_geometry"]["roof_planes"]
    for plane in planes:
        plane["properties"].pop("structure_layout")
        plane["properties"].pop("draft_design")
    return source, [plane["id"] for plane in planes]


def _designs(geometry: dict[str, Any]) -> list[dict[str, Any]]:
    assert not geometry["roof_draft_design_basis"]["unresolved"]
    planes = geometry["ancillary_geometry"]["roof_planes"]
    # Reading solves the frame again from the stored inputs and rejects any difference.
    found = [read_draft_design(plane) for plane in planes]
    assert all(found)
    return [design for design in found if design]


def test_a_design_without_a_site_keeps_the_earlier_wind(house: tuple[dict[str, Any], list[str]]) -> None:
    source, ids = house
    for design in _designs(with_draft_design(source, ids)):
        assert (design["basis"]["wind_down_kpa"], design["basis"]["wind_uplift_kpa"]) == (0.30, 0.90)
        assert "wind" not in design["basis"] and not any("wind_kpa" in check for check in design["checks"])


def test_reference_location_pressure_matches_a_hand_calculation(house: tuple[dict[str, Any], list[str]]) -> None:
    source, ids = house
    gable, canopy = _designs(with_draft_design(source, ids, site_wind(None)))
    # q = 0.5 x 1.25 x 25^2 = 390.6 Pa. Ce at the least height of 6 m is 0.6^0.2 = 0.903.
    pressure = 0.390625 * 0.6 ** 0.2
    for design, internal in ((gable, 0.6), (canopy, 1.4)):
        wind = design["basis"]["wind"]
        assert wind["q_kpa"] == pytest.approx(0.3906, abs=1e-4)
        assert wind["effective_q_kpa"] == pytest.approx(pressure, abs=2e-4)
        # Figure ข.1 gives a suction of 2.0. The printed value is rounded up to 0.01 kPa.
        assert 0 <= design["basis"]["wind_uplift_kpa"] - (2.0 + internal) * pressure <= 0.0101
        assert design["basis"]["wind_uplift_kpa"] >= 0.90
        assert wind["site"]["status"] == "ASSUMED_REFERENCE_LOCATION"


def test_verge_rafters_are_checked_for_the_overhang_they_carry(house: tuple[dict[str, Any], list[str]]) -> None:
    source, ids = house
    gable, _ = _designs(with_draft_design(source, ids, site_wind(None)))
    checks = {check["role"]: check for check in gable["checks"]}
    inner, verge = checks["rafter_link"], checks["rafter_link_verge"]
    assert verge["wind_kpa"][1] > inner["wind_kpa"][1]
    assert verge["plies"] >= inner["plies"] and all(check["passes"] for check in gable["checks"])
    rafters = [member for member in gable["members"] if member["role"] == "rafter"]
    assert {member["plies"] for member in rafters} == {inner["plies"], verge["plies"]}


def test_a_stronger_province_changes_the_wind_and_still_finds_passing_members(
    house: tuple[dict[str, Any], list[str]],
) -> None:
    source, ids = house
    calm = _designs(with_draft_design(source, ids, site_wind(None)))
    strong = _designs(with_draft_design(source, ids, site_wind({"province": "ปัตตานี"})))
    for low, high in zip(calm, strong, strict=True):
        ratio = high["basis"]["wind"]["q_kpa"] / low["basis"]["wind"]["q_kpa"]
        assert ratio == pytest.approx(1.2 ** 2, abs=1e-3)
        assert high["basis"]["wind_uplift_kpa"] > low["basis"]["wind_uplift_kpa"]
        assert all(check["passes"] for check in high["checks"])


def test_changed_location_in_a_stored_design_is_rejected(house: tuple[dict[str, Any], list[str]]) -> None:
    source, ids = house
    stored = with_draft_design(source, ids, site_wind({"province": "ปัตตานี"}))
    plane = deepcopy(stored["ancillary_geometry"]["roof_planes"][0])
    plane["properties"]["draft_design"]["basis"]["wind"]["site"] = site_wind(None)
    with pytest.raises(ValueError):
        read_draft_design(plane)


def test_hip_frame_reads_the_province_of_the_brief() -> None:
    uplift = {}
    for province in (None, "เชียงใหม่"):
        spec, geometry = _l_shaped_hip_two_storey_house()
        if province:
            spec["site"] = {"province": {"value": province, "source": "user"}}
        out = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)
        basis = out["roof_frame"]["basis"]
        assert basis["wind"]["site"]["province"] == (province or REFERENCE_PROVINCE)
        assert all(check["passes"] for check in out["roof_frame"]["checks"])
        area = geometry["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"]["plan_area_m2"]
        applied = out["civil_v2"]["framing"]["roof_distribution"]["applied_kn"]
        # Columns and footings take the wind of the main members.
        assert applied["wind_uplift_kn"] == pytest.approx(basis["wind_uplift_kpa"] * area, abs=1e-5)
        uplift[province] = basis["wind_uplift_kpa"]
    assert uplift["เชียงใหม่"] > uplift[None] >= 0.90
