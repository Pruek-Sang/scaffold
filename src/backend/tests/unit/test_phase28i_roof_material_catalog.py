"""Reference-property controls; no product or engineering approval."""
import pytest

from app.services.calculators.roof_material_catalog import (
    CATALOG_VERSION, legacy_s355j2_comparison_minima,
    residential_material_defaults, s355j2_plate_reference, sd40_reference,
)
from app.services.calculators.roof_calculated_link_rating import (
    HEAD_STOCK, material_strength, lower_weld_capacities, shaft_capacities,
)
from tests.unit.test_phase28i_calculated_link_rating import declaration, plate


@pytest.mark.parametrize("size,fy,fu",[
    (3.,355.,470.),(16.,355.,470.),(16.0001,345.,470.),
    (40.,345.,470.),(40.0001,335.,470.),(63.,335.,470.),
    (63.0001,325.,470.),(80.,325.,470.),(80.0001,315.,470.),
    (100.,315.,470.),(100.0001,295.,450.),(150.,295.,450.),
    (150.0001,285.,450.),(200.,285.,450.),(200.0001,275.,450.),
    (250.,275.,450.),(250.0001,265.,450.),(400.,265.,450.),
])
def test_plate_reference_boundaries(size,fy,fu):
    row=s355j2_plate_reference(size)
    assert (row["fy_min_mpa"],row["fu_min_mpa"])==(fy,fu)
    assert row["product_form"]=="plate"
    assert row["catalog_version"]==CATALOG_VERSION
    assert row["actual_product_verified"] is False
    if size<=100.:
        assert legacy_s355j2_comparison_minima(size)==(fy,fu)
        old=material_strength(size)
        assert (old["fy_mpa"],old["fu_mpa"])==(fy,fu)
    else:
        with pytest.raises(ValueError,match="stock size"):
            material_strength(size)


@pytest.mark.parametrize("size",[0.,2.99,400.001,True,"20",float("nan"),float("inf")])
def test_unsupported_plate_dimension_fails_closed(size):
    with pytest.raises(ValueError,match="stock size"):
        s355j2_plate_reference(size)


def test_sd40_reference_is_not_b400():
    r=sd40_reference()
    m=residential_material_defaults()
    assert (r["fy_min_mpa"],r["fu_min_mpa"])==(390.,560.)
    assert r["actual_product_verified"] is False
    assert r["reference_table"]==7
    assert m["reinforcement_grade"]==r["grade"]
    assert m["reinforcement_fy_min_mpa"]==r["fy_min_mpa"]
    m["reinforcement_fy_min_mpa"]=400.
    assert residential_material_defaults()["reinforcement_fy_min_mpa"]==390.


def test_real_calculator_uses_shared_reference_values():
    d=declaration()
    shaft=shaft_capacities(d,300.)
    lower=lower_weld_capacities(d,plate())
    ref=s355j2_plate_reference(21.)
    assert shaft["material"]["fy_mpa"]==315.
    assert lower["parent_materials"][1]["fy_mpa"]==ref["fy_min_mpa"]==345.
    assert lower["parent_materials"][1]["fu_mpa"]==ref["fu_min_mpa"]==470.
    head=s355j2_plate_reference(400.)
    assert (HEAD_STOCK["fy_mpa"],HEAD_STOCK["fu_mpa"])==(head["fy_min_mpa"],head["fu_min_mpa"])
    assert HEAD_STOCK["reference"]==head["reference"]
