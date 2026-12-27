"""Roof wind from the site province (มยผ. 1311-50), and its use by the draft roof framing."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from app.services.brief_configuration import FIELDS
from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.civil_v2.profile_v2 import THAI_SEISMIC_PROVINCE_PRESETS, resolve_civil_v2_profile
from app.services.calculators.province_basis import (
    BASIN_PROVINCES, PART_BASIN_PROVINCES, REGIONAL_RAIN, SEISMIC_MAX, design_rain, meter_load_excess, province_region,
    reference_wind_kpa, site_seismic,
)
from app.services.calculators.roof_draft_design import read_draft_design, with_draft_design
from app.services.calculators.roof_draft_drainage import (
    declared_rain, hip_declaration, is_hip_declaration, with_hip_gutters,
)
from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage
from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_declared_hip_roof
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


def test_every_province_has_each_value_and_the_reference_location_keeps_the_earlier_ones() -> None:
    for name in PROVINCE_GROUP:
        site = {"province": name}
        assert province_region(name) and reference_wind_kpa(site) >= 0.60
        record = site_seismic(site)
        assert record is not None and record["applied_to_frame"] is (record["status"] == "PRELIMINARY_PROVINCE_BASIS")
        assert (record["basin"] == "ALL") == (name in BASIN_PROVINCES) == (name not in SEISMIC_MAX)
    assert SEISMIC_MAX.keys() | BASIN_PROVINCES == PROVINCE_GROUP.keys() and PART_BASIN_PROVINCES <= SEISMIC_MAX.keys()
    for site in (None, {}, {"province": REFERENCE_PROVINCE}):
        assert reference_wind_kpa(site) == 0.60 and design_rain(site) is None
    assert site_seismic(None) is None and site_seismic({"province": "Atlantis"}) is None
    # 0.60 x (29 / 25)^2, 0.60 x 1.2^2 and 0.60 x 1.08^2, rounded up.
    assert [reference_wind_kpa({"province": p}) for p in ("เชียงใหม่", "ปัตตานี", "ภูเก็ต")] == [0.81, 0.87, 0.70]
    assert reference_wind_kpa({"province": "Atlantis"}) == 0.87
    assert design_rain({"province": "ระยอง"})[0] == 187.2 and design_rain({"province": "สงขลา"})[0] == 156.4
    assert design_rain({"province": "เชียงใหม่"}) is None


def test_seismic_values_of_a_province_reach_the_frame() -> None:
    record = site_seismic({"province": "เชียงใหม่"})
    # Ss 1.080 lies between the columns 1.0 and 1.25 of the table: Fa = 1.068, and S1 0.317 gives Fv = 1.766.
    assert record["sds_max_g"] == pytest.approx(1.068 * 1.080 * 2 / 3, abs=1e-3)
    assert record["sd1_max_g"] == pytest.approx(1.766 * 0.317 * 2 / 3, abs=1e-3)
    assert record["low_seismic_house_exemption"] is False and record["design_category"] == "ง"
    assert site_seismic({"province": "นครราชสีมา"})["low_seismic_house_exemption"] is True
    profile = resolve_civil_v2_profile({"site": {"province": "เชียงใหม่"}})
    assert profile["seismic"]["status"] == "PRELIMINARY_PROVINCE_BASIS" and profile["seismic"]["sds_g"] == record["sds_max_g"]
    assert profile["seismic"]["site_reference"] == record
    assert resolve_civil_v2_profile({"site": {}}) == resolve_civil_v2_profile({})
    for key, name in (("chiang_mai", "เชียงใหม่"), ("kanchanaburi", "กาญจนบุรี"), ("phuket", "ภูเก็ต"),
                      ("chonburi", "ชลบุรี"), ("khon_kaen", "ขอนแก่น")):
        values = site_seismic({"province": name})
        assert THAI_SEISMIC_PROVINCE_PRESETS[key]["sds_g"] >= values["sds_max_g"], name
        assert THAI_SEISMIC_PROVINCE_PRESETS[key]["sd1_g"] >= values["sd1_max_g"], name


def test_regional_rain_is_frozen_with_the_gutters_and_earlier_runs_still_replay() -> None:
    solved = solve_declared_hip_roof(
        footprint_mm=[(7875., 3075.), (12425., 3075.), (12425., 13925.),
                      (2075., 13925.), (2075., 8875.), (7875., 8875.)],
        roof_type="hip_roof", slope_deg=25., eave_elevation_mm=5368.665, overhang_mm=1000.)
    roof = {"id": "roof", "plane_label": "R1", "status": "preliminary", "source": "ai", "properties": {
        "solved_geometry": solved,
        "edge_trim": build_roof_edge_trim(solved, fascia_drop_mm=200, source_status="profile_default")}}
    bare = {"ancillary_geometry": {"roof_planes": [roof], "roof_plane_boundary_vertices": [
        {"roof_plane_id": "roof", "vertex_order": i, "x_m": x/1000, "y_m": y/1000, "z_m": z/1000}
        for i, (x, y, z) in enumerate(solved["boundary_mm"])]}}
    usual, east = hip_declaration(roof), hip_declaration(roof, rain=REGIONAL_RAIN["east"])
    assert usual["hydraulics"]["rainfall_intensity_mm_h"] == 150.0 and declared_rain(usual) is None
    assert east["hydraulics"]["rainfall_intensity_mm_h"] == 187.2 and declared_rain(east) == REGIONAL_RAIN["east"]
    assert is_hip_declaration(roof, usual) and is_hip_declaration(roof, east)
    forged = deepcopy(usual)
    forged["hydraulics"]["rainfall_intensity_mm_h"] = 100.0
    assert not is_hip_declaration(roof, forged)
    frozen = with_hip_gutters(bare, {"province": "ระยอง"})
    assert frozen != with_hip_gutters(bare) == with_hip_gutters(bare, {"province": "เชียงใหม่"})
    assert without_verified_eave_drainage(frozen) == bare


def test_wall_wind_of_the_province_reaches_gables_and_lintels(house: tuple[dict[str, Any], list[str]]) -> None:
    source, ids = house
    found = {}
    for province in (None, "ปัตตานี"):
        site = {"province": province} if province else {}
        out = run_civil_v2_pipeline(
            spec={"civil": {"soil_bearing_kpa": 80.0, "parking_slab_mode": "slab_on_ground"}, "site": site},
            architecture_geometry=with_draft_design(source, ids, site_wind(site)))
        found[province] = out["updated_geometry"]["ancillary_geometry"]["roof_structure_v2"]
    calm, strong = found[None], found["ปัตตานี"]
    assert "wall_wind_kpa" not in calm and strong["wall_wind_kpa"] == 0.87
    for low, high in zip(calm["gables"], strong["gables"], strict=True):
        assert high["post"]["load_kn_m"] == pytest.approx(low["post"]["load_kn_m"] * 0.87 / 0.60, abs=2e-3)
        assert high["passed"]
    assert strong["bracing"][0]["tension_kn"] == pytest.approx(calm["bracing"][0]["tension_kn"] * 0.87 / 0.60, abs=2e-3)
    assert all(row["passed"] for row in strong["bracing"])


def test_a_meter_below_the_load_names_the_utilities_to_ask() -> None:
    assert meter_load_excess("15(45) A 1P", 39.01) == [("กฟน.", 30.0), ("กฟภ.", 36.0)]
    assert meter_load_excess("15(45) A 1P", 33.0) == [("กฟน.", 30.0)]
    assert meter_load_excess("30(100) A 1P", 67.91) == meter_load_excess("-", 500.0) == []


def test_ground_without_a_report_stays_within_the_regulation() -> None:
    from app.services.calculators.civil_v2.profile_v2 import ASSUMED_PILE_SAFE_LOAD_KN
    from app.services.calculators.estimate_reference import preliminary_basis, regional_factors
    from app.services.calculators.province_basis import draft_bearing_kpa, no_report_pile_kn

    for code in regional_factors():
        basis = preliminary_basis(code, "full_rcbo_din_rail")
        for pile in (True, False):
            assert draft_bearing_kpa(basis["region"], basis["spread_bearing_kpa"], pile) == 50.0
    # Friction per metre of perimeter: 50 kN to 10 m, 95 kN to 15 m, then 13 kN for each metre.
    assert [round(no_report_pile_kn(1.0, length), 6) for length in (10.0, 15.0, 21.0)] == [50.0, 95.0, 173.0]
    assert ASSUMED_PILE_SAFE_LOAD_KN == 152.2
