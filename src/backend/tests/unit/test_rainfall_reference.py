"""Published rain tests a drafted route. It never changes the design rain or rates a receiver."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.services.calculators.rainfall_reference import RAIN_REFERENCES, rain_check, rain_intensity
from app.services.generators import roof_drainage_model as model
from app.services.generators import source_gap_evidence as evidence

RUN = "11111111-1111-4111-8111-111111111111"


def report(area=40., gutter=150.):
    flow = area * 150 / 60
    network = model.RoofConveyanceChecks(
        gutters=(model.RoofRatedConveyance("G-1", flow, gutter, "Manning"),),
        runs=(model.RoofRatedConveyance("RW-1", flow, 360., "Manning", "PIT-1"),),
        receivers=(model.RoofReceiverDemand("PIT-1", ("RW-1",), flow),))
    return model.RoofDrainageHydraulics("roof-1", "a", "b", 150., 1., "draft", (
        model.RoofOutletCapacityCheck("DP-1", area, flow, 350., "weir"),), network)


def test_the_formula_reproduces_the_published_curve():
    # The chart of the study reads about 100 mm/h for 2 years and 250 mm/h for 500 years at 15 minutes.
    assert rain_intensity("central_bkk", 10, 15) == pytest.approx(146.65, abs=.05)
    assert rain_intensity("central_bkk", 500, 15) == pytest.approx(253.6, abs=.1)
    assert rain_intensity("central_bkk", 10, 5) > rain_intensity("central_bkk", 10, 15)
    with pytest.raises(ValueError):
        rain_intensity("central_bkk", 1, 15)


def test_the_weakest_item_sets_the_limit_and_short_storms_can_fail():
    check = rain_check(report(), "central_bkk")
    assert (check["weakest"], check["limit_mm_h"]) == ("G-1", pytest.approx(225.))
    assert all(row["passes"] for row in check["storms"]) and check["record_passes"]
    assert not check["short_passes"]
    small = rain_check(report(gutter=100.), "central_bkk")
    assert [row["years"] for row in small["storms"] if row["passes"]] == [2, 5, 10]
    assert not small["record_passes"]


def test_a_receiver_stays_unrated_and_gets_the_flow_to_check():
    check = rain_check(report(), "central_bkk")
    pit, = check["receivers"]
    assert not pit["rated"] and pit["flow_lpm"] == pytest.approx(40 * check["receiver_mm_h"] / 60)
    assert check["design_mm_h"] == 150 and check["status"] == "REFERENCE_ONLY"
    assert rain_check(replace(report(), conveyance=None), "central_bkk")["receivers"] == []


def test_only_a_region_with_a_published_formula_is_checked(monkeypatch):
    monkeypatch.setattr(model, "validate_roof_drainage_layout", lambda plane: None)
    monkeypatch.setattr(model, "validate_roof_drainage_hydraulics", lambda plane, layout: report())
    monkeypatch.setattr("app.services.calculators.roof_draft_design.read_draft_design", lambda plane: None)
    composition = {"roof": {"planes": [{"id": "roof-1", "label": "R1", "properties": {"drainage_hydraulics": {}}},
                                       {"id": "roof-2", "properties": {}}]}}

    def data(code, **site):
        return SimpleNamespace(design_run_id=RUN, calc_results={},
                               spec_json={"preliminary_basis": {"region": {"region_code": code}}, "site": site})

    assert len(evidence.roof_rain(data("central_bkk"), composition)) == 1
    assert evidence.roof_rain(data("north"), composition) == ()
    # The wind of the roof follows the province of the Brief, so Bangkok rain must not judge a house elsewhere.
    assert len(evidence.roof_rain(data("central_bkk", province="กทม."), composition)) == 1
    assert evidence.roof_rain(data("central_bkk", province="เชียงใหม่"), composition) == ()
    assert evidence.roof_rain(SimpleNamespace(spec_json={}), composition) == ()
    review = evidence.review_source_gaps(data("central_bkk"), {
        "lineage": {"design_run_id": RUN}, "validation": {"errors": []}, "composition": composition})
    row = review.to_payload()["rain"][0]
    assert (row["roof"], row["weakest"]) == ("R1", "G-1")
    assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" not in review.codes


def test_every_reference_is_a_region_of_the_brief():
    from app.services.calculators.estimate_reference import preliminary_basis

    for code, row in RAIN_REFERENCES.items():
        assert preliminary_basis(code, "full_rcbo_din_rail")["region"]["region_code"] == code
        assert row["source_url"].startswith("https://")
