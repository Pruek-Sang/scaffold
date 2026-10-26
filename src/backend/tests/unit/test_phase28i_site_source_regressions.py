"""Report site contracts against real source adapters, without ORM mocks."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any
import uuid

import pytest

from app.models.bim_core import ProjectSpec
from app.services.brief_materialization import _derive_lot_dimensions, _site_design_intent
from app.services.runtime_spec import compile_runtime_house_spec


_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_project_spec_input.json"


@pytest.fixture
def recorded_project_spec() -> ProjectSpec:
    raw = _FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "96f72ca63013da313796d17b66a7f933b31de7c4481df1a0905cc14072754b53"
    record = json.loads(raw)
    assert set(record) == {"schema", "provenance", "prompt", "version", "spec_json"}
    assert record["schema"] == "scaffold.recorded_project_spec_test_input/1"
    return ProjectSpec(id=uuid.UUID(record["provenance"]["spec_id"]),
        project_id=uuid.UUID(record["provenance"]["project_id"]),
        version=record["version"], spec_json=deepcopy(record["spec_json"]))


def test_r16_a101_runtime_retains_recorded_explicit_lot_area(recorded_project_spec: ProjectSpec) -> None:
    spec = recorded_project_spec
    expected = spec.spec_json["site"]["lot_area"]
    before = deepcopy(spec.spec_json)
    runtime = compile_runtime_house_spec(spec, [])
    assert spec.spec_json == before
    assert runtime.land_area_sqw.value == expected["value"], (
        "R16-A101-1/R16-X-1: explicit recorded lot area lost at runtime adapter",
        expected, runtime.land_area_sqw.model_dump(mode="json"))
    assert runtime.land_area_sqw.provenance.source.value == expected["source"]
    assert runtime.land_area_sqw.provenance.is_assumption is False


@pytest.mark.parametrize("alias", ["lot_area", "area_sqwah", "land_area_sqw", "area_sqw"])
@pytest.mark.parametrize("source", ["user", "engineer"])
def test_r16_a101_runtime_area_alias_and_provenance(alias: str, source: str) -> None:
    # These are permissible user/engineer spec inputs, not invented engine results.
    spec = ProjectSpec(spec_json={"site": {alias: {"value": 51.25, "source": source, "confidence": 0.97}}})
    runtime = compile_runtime_house_spec(spec, [])
    assert runtime.land_area_sqw.value == 51.25, (
        f"R16-A101-1: {alias} must not fall back to80", runtime.land_area_sqw.model_dump(mode="json"))
    assert runtime.land_area_sqw.provenance.source.value == source
    assert runtime.land_area_sqw.provenance.confidence == 0.97
    assert runtime.land_area_sqw.provenance.is_assumption is False


@pytest.mark.parametrize("runtime_field,spec_field", [
    ("front_setback_m", "setback_front"), ("back_setback_m", "setback_rear"),
    ("side_setback_m", "setback_side"),
])
def test_r16_a101_runtime_retains_recorded_setback_values_and_provenance(
    recorded_project_spec: ProjectSpec, runtime_field: str, spec_field: str,
) -> None:
    leaf = recorded_project_spec.spec_json["site"][spec_field]
    value: Any = leaf["value"]
    while isinstance(value, dict) and "value" in value:
        value = value["value"]
    result = getattr(compile_runtime_house_spec(recorded_project_spec, []), runtime_field)
    assert result.value == value and result.provenance.source.value == leaf["source"], (
        f"R16-A101-1: {spec_field} value/provenance lost at runtime", leaf, result.model_dump(mode="json"))
    assert result.provenance.is_assumption is False


@pytest.mark.parametrize("width,depth,area_sqw", [(12.0, 16.0, 50.0), (10.0, 20.0, 51.0)])
def test_r16_a101_conflicting_explicit_site_area_requires_clarification(
    width: float, depth: float, area_sqw: float,
) -> None:
    spec = {"site": {"lot_width": width, "lot_depth": depth, "lot_area": area_sqw}}
    assert width * depth != area_sqw * 4.0
    with pytest.raises(ValueError, match=r"(?i)(area|clarif|conflict|inconsisten)"):
        _derive_lot_dimensions(spec)


@pytest.mark.parametrize("field,expected_sides,value", [
    ("front_setback_m", ["front_m"], 7.0),
    ("back_setback_m", ["rear_m"], 5.0),
    ("side_setback_m", ["left_m", "right_m"], 3.0),
])
def test_r16_a101_explicit_setback_not_clamped_as_default(
    field: str, expected_sides: list[str], value: float,
) -> None:
    spec = {"site": {field: {"value": value, "source": "user", "confidence": 1.0}}}
    before = deepcopy(spec)
    result = _site_design_intent(spec, 10.0, 20.0)
    assert spec == before
    actual = {side: result["setback_rules"][side] for side in expected_sides}
    assert actual == dict.fromkeys(expected_sides, value), (
        "R16-A101-1: materializer silently clamped explicit setback, not a default", field, actual, value)
