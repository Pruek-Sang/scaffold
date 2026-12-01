"""Geometry readers must retain declared setback numbers rather than defaults."""
from dataclasses import asdict
import asyncio
import uuid

import pytest
import pymupdf

from app.services.generators.base import GeneratorInput
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.site_plan_generator import SitePlanGenerator
from tests.helpers.report_site_footprint import recorded_payload


@pytest.mark.parametrize("rules", [
    {"front_m": 3., "rear_m": 2., "left_m": 2., "right_m": 2.},
    {"front_m": 3.125, "rear_m": 1.75, "left_m": 0., "right_m": 2.625},
])
def test_boundary_source_rules_reach_typed_geometry_unchanged(rules):
    data = {"site_boundary_vertices": [{"vertex_order": index, "x_m": x, "y_m": y,
        "properties": {"setback_rules": dict(rules)}} for index, (x, y) in enumerate(((0., 0.), (11., 0.), (11., 20.), (0., 20.)), 1)]}
    assert asdict(load_geometry(data).setback_rules) == rules, "X3_BOUNDARY_SETBACKS_REPLACED_WITH_DEFAULT4M"


@pytest.mark.parametrize("other_source", ["project", "second_vertex"])
def test_contradictory_declared_setbacks_fail_instead_of_choosing_a_convenient_source(other_source):
    rules = {"front_m": 3., "rear_m": 2., "left_m": 2., "right_m": 2.}
    data = {"site_boundary_vertices": [{"properties": {"setback_rules": rules}}]}
    if other_source == "project":
        data["project"] = {"properties": {"setback_rules": {**rules, "front_m": 6.}}}
    else:
        data["site_boundary_vertices"].append({"properties": {"setback_rules": {**rules, "front_m": 6.}}})
    with pytest.raises(ValueError, match="SETBACK_SOURCE_CONFLICT.*front_m"):
        load_geometry(data)


@pytest.mark.parametrize("invalid", [-1., float("nan"), float("inf"), True])
def test_invalid_declared_setback_never_becomes_a_plotted_default(invalid):
    with pytest.raises(ValueError, match="SETBACK_SOURCE_INVALID.*front_m"):
        load_geometry({"site_boundary_vertices": [{"properties": {"setback_rules": {"front_m": invalid}}}]})


def test_actual_pdf_keeps_fractional_source_setback_labels(tmp_path):
    _, payload = recorded_payload()
    rules = {"front_m": 3.125, "rear_m": 1.75, "left_m": 0., "right_m": 2.625}
    payload["project"]["properties"]["setback_rules"] = rules
    for row in payload["site_boundary_vertices"]:
        row.setdefault("properties", {})["setback_rules"] = rules
    source = GeneratorInput(project_id=uuid.uuid4(), design_run_id=uuid.uuid4(),
        project_name="Fractional source rules", spec_version=1,
        project_code="FRACTIONAL-SOURCE", spec_json=payload, geometry_data=load_geometry(payload))
    result = asyncio.run(SitePlanGenerator().generate(source))
    (tmp_path / "fractional-setbacks.pdf").write_bytes(result.content)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
    for expected in ("Front Setback 3.125m", "Rear Setback 1.75m", "Left Setback 0m", "Right Setback 2.625m"):
        assert expected in text, f"X3_SETBACK_LABEL_ROUNDED_AWAY_SOURCE_PRECISION: {expected}; actual {text}"
