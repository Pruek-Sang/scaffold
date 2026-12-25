"""Market products inform an open eave gap. They never close it or change a price."""
from types import SimpleNamespace

import pytest

from app.services.calculators.eave_product_reference import EAVE_PRODUCTS, eave_product
from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
from app.services.generators import source_gap_evidence as evidence

RUN = "11111111-1111-4111-8111-111111111111"


def case(drop=200., fascia="ARCH-FASCIA-8", run=RUN):
    solved = solve_rectangular_roof(
        footprint_mm=[(0., 0.), (6000., 0.), (6000., 5000.), (0., 5000.)], roof_type="hip_roof",
        slope_deg=25., eave_elevation_mm=3000., overhang_mm=500.)
    trim = build_roof_edge_trim(solved, fascia_drop_mm=drop, source_status="profile_default")
    items = [{"ref": "fascia.roof-1", "code": fascia, "status": "PROVISIONAL", "unit": "m", "unit_price_thb": 165.},
             {"ref": "soffit.roof-1", "code": "ARCH-SOFFIT-V3", "status": "PROVISIONAL", "unit": "m2",
              "unit_price_thb": 500.}]
    data = SimpleNamespace(design_run_id=RUN, spec_json={"boq_budget": {"run": run, "items": items}}, calc_results={})
    plane = {"id": "roof-1", "properties": {"edge_trim": trim, "gaps": trim["gaps"]}}
    return data, {"roof": {"planes": [plane]}}


def test_priced_boards_name_a_product_and_keep_what_the_engineer_must_check():
    data, composition = case()
    before = [dict(row) for row in data.spec_json["boq_budget"]["items"]]
    fascia, soffit = evidence.eave_products(data, composition)
    assert (fascia["code"], soffit["code"]) == ("ARCH-FASCIA-8", "ARCH-SOFFIT-V3")
    for row in (fascia, soffit):
        assert row["status"] == "REFERENCE_ONLY" and "วิศวกร" in row["remaining"]
        assert row["guide_url"].startswith("https://") and all(model["checked"] for model in row["models"])
    assert data.spec_json["boq_budget"]["items"] == before


def test_a_product_leaves_the_gaps_open(monkeypatch):
    monkeypatch.setattr("app.services.calculators.roof_draft_design.read_draft_design", lambda plane: None)
    data, composition = case()
    review = evidence.review_source_gaps(data, {
        "lineage": {"design_run_id": RUN}, "validation": {"errors": []}, "composition": composition})
    assert [row["code"] for row in review.to_payload()["products"]] == ["ARCH-FASCIA-8", "ARCH-SOFFIT-V3"]
    assert not review.codes & {evidence.FASCIA_FIXING, evidence.SOFFIT, evidence.FOOTPRINT}


def test_another_board_or_run_gets_no_product():
    assert [row["part"] for row in evidence.eave_products(*case(drop=150.))] == ["soffit"]
    assert [row["part"] for row in evidence.eave_products(*case(fascia="ARCH-OTHER"))] == ["soffit"]
    with pytest.raises(evidence.EvidenceMismatch):
        evidence.eave_products(*case(run="another"))
    assert eave_product("ARCH-SOFFIT-V3", {"board": 6.}) is None


def test_every_reference_belongs_to_a_catalogue_row():
    from app.services.calculators.estimate_reference import preliminary_price_data

    assert EAVE_PRODUCTS.keys() <= preliminary_price_data()["rates"].keys()
