"""Numeric site inputs through real ORM/runtime and pure revision code, no mocks."""
from __future__ import annotations

from copy import deepcopy

from fastapi import HTTPException
import pytest

from app.models.bim_core import ProjectSpec
from app.services.runtime_spec import compile_runtime_house_spec
from app.services.brief_materialization import _derive_lot_dimensions, _site_design_intent
from app.services.spec_service import deep_merge, reconcile_site_dimension_edits


GROUPS = {
    "land_area_sqw": ("area_sqw", "lot_area", "area_sqwah", "land_area_sqw"),
    "front_setback_m": ("front_setback_m", "setback_front", "setback_front_m"),
    "back_setback_m": ("back_setback_m", "setback_rear", "setback_rear_m"),
    "side_setback_m": ("side_setback_m", "setback_side", "setback_side_m"),
}


def runtime(site):
    spec = ProjectSpec(spec_json={"site": deepcopy(site)})
    before = deepcopy(spec.spec_json)
    result = compile_runtime_house_spec(spec, [])
    assert spec.spec_json == before
    return result


@pytest.mark.parametrize("field", GROUPS)
@pytest.mark.parametrize("nested", [False, True])
def test_site_alias_preserves_leaf_and_metadata(field, nested):
    number = 53.75 if field == "land_area_sqw" else 2.75
    leaf = {"value": {"value": number, "status": "code_calculated"} if nested else number,
            "source": "engineer", "confidence": .97,
            "source_ref": "reviewed-project-input", "standard_ref": "project-profile-not-legal-approval"}
    value = getattr(runtime({GROUPS[field][-1]: leaf}), field)
    assert value.value == number
    assert value.provenance.model_dump(mode="json") == {
        "source": "engineer", "confidence": .97, "is_assumption": False,
        "source_ref": leaf["source_ref"], "standard_ref": leaf["standard_ref"]}


@pytest.mark.parametrize("field", GROUPS)
def test_conflicting_explicit_aliases_fail_before_calculation(field):
    aliases = GROUPS[field]
    site = {aliases[0]: {"value": 4., "source": "engineer", "confidence": .99},
            aliases[-1]: {"value": 5., "source": "user", "confidence": .9}}
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION") as error:
        runtime(site)
    assert field in str(error.value) and all(name in str(error.value) for name in (aliases[0], aliases[-1]))


@pytest.mark.parametrize("field", GROUPS)
def test_explicit_alias_overrides_assumption_but_not_another_explicit_number(field):
    aliases = GROUPS[field]
    value = getattr(runtime({aliases[0]: {"value": 80., "source": "system_default", "confidence": .5},
                             aliases[-1]: {"value": 3.75, "source": "user", "confidence": .87}}), field)
    assert value.value == 3.75 and value.provenance.source.value == "user"
    assert value.provenance.confidence == .87 and value.provenance.is_assumption is False


@pytest.mark.parametrize("field", ["land_area_sqw", "side_setback_m"])
@pytest.mark.parametrize("number", [True, float("nan"), float("inf"), -1.])
def test_invalid_numeric_site_input_is_not_a_valid_default_or_runtime(field, number):
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION") as error:
        runtime({GROUPS[field][0]: {"value": number, "source": "user", "confidence": 1.}})
    assert field in str(error.value)


@pytest.mark.parametrize("field", GROUPS)
def test_revision_reconciles_all_site_aliases_before_runtime(field):
    base = {"site": {name: {"value": 4., "source": "user", "confidence": .8} for name in GROUPS[field]}}
    before = deepcopy(base)
    leaf = {"value": 5.25, "source": "engineer", "confidence": .98, "source_ref": "revision-input"}
    edits = {f"site.{GROUPS[field][-1]}": leaf}
    revised = deep_merge(base, edits)
    reconcile_site_dimension_edits(revised, edits)
    assert base == before and edits == {f"site.{GROUPS[field][-1]}": leaf}
    assert all(revised["site"][name] == leaf for name in GROUPS[field])
    value = getattr(runtime(revised["site"]), field)
    assert value.value == 5.25 and value.provenance.source_ref == "revision-input"


@pytest.mark.parametrize("field", GROUPS)
def test_revision_rejects_conflicting_edited_aliases(field):
    edits = {f"site.{GROUPS[field][0]}": 4., f"site.{GROUPS[field][-1]}": 5.}
    revised = deep_merge({}, edits)
    before = deepcopy(revised)
    with pytest.raises(HTTPException) as error:
        reconcile_site_dimension_edits(revised, edits)
    assert error.value.status_code == 422 and "NEEDS_CLARIFICATION" in str(error.value.detail)
    assert revised == before


def test_missing_area_stays_assumption_and_zero_setback_is_explicit():
    result = runtime({"side_setback_m": {"value": 0., "source": "user", "confidence": 1.}})
    assert result.land_area_sqw.value == 80.
    assert result.land_area_sqw.provenance.source.value == "system_default"
    assert result.land_area_sqw.provenance.is_assumption is True
    assert result.side_setback_m.value == 0. and result.side_setback_m.provenance.is_assumption is False


def test_value_only_wrapper_does_not_gain_bare_scalar_confidence():
    assert runtime({"area_sqw": {"value": 51.25}}).land_area_sqw.provenance.confidence == .95
    assert runtime({"area_sqw": 51.25}).land_area_sqw.provenance.confidence == 1.


def test_materializer_area_alias_uses_same_explicit_source_as_runtime():
    site = {"lot_area": {"value": 80., "source": "system_default"},
            "area_sqw": {"value": 50., "source": "user"}, "lot_width": 10.}
    before = deepcopy(site)
    assert _derive_lot_dimensions({"site": site}) == (10., 20., "assumed_from_area")
    assert runtime(site).land_area_sqw.value == 50. and site == before


def test_materializer_width_alias_does_not_override_explicit_engineer_geometry():
    spec = {"site": {"plot_width_m": {"value": 10., "source": "engineer"},
                     "lot_width": {"value": 12., "source": "system_default"}, "lot_depth": 20.}}
    before = deepcopy(spec)
    assert _derive_lot_dimensions(spec) == (10., 20., "user_provided")
    assert spec == before


def test_materializer_setback_alias_agrees_with_runtime_before_clamping_limits():
    site = {"setback_side": {"value": 2., "source": "system_default"},
            "side_setback_m": {"value": 1.75, "source": "user"}}
    before = deepcopy(site)
    assert runtime(site).side_setback_m.value == 1.75
    rules = _site_design_intent({"site": site}, 10., 20.)["setback_rules"]
    assert rules["left_m"] == rules["right_m"] == 1.75 and site == before
