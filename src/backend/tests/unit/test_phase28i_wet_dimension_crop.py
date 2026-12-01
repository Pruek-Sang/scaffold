"""Exact failed API ink must fit final framing without changing measured truth."""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
from ezdxf import bbox
from ezdxf.math import Vec3
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_package_contract import CadViewportPolicy
from app.services.generators.discipline_dxf_package import _normalize_text_for_scale


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_wet_dimension_crop_20261026.zip"


def _actual():
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == "abc4bb60f81c54471fcca89c29a221fc54f25d597e6afb8bd71c86b6b99dd770"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        record = json.loads(archive.read("provenance.json"))
        data = archive.read(record["member"])
    assert record["scope"] == "EXACT_DOWNLOADED_API_DXF_NOT_NATIVE_OR_CLOUD"
    assert record["package_sha256"] == "0f2a8d78363953655f5ad14a61d7fd701f34cb06e6b2c37958d9038bd8c59151"
    assert sha256(data).hexdigest() == record["member_sha256"]
    doc = ezdxf.read(io.StringIO(data.decode("utf-8")))
    sheet = record["sheet"]
    entities = [entity for entity in doc.modelspace()
                if gate._xdata_mapping(entity).get("cad_sheet_id") == sheet["sheet_id"]]
    assert entities and sheet["model_kind"] == "wet_room_detail"
    return doc, sheet, entities


def _truth(entities):
    return {gate._xdata_mapping(entity)["dim_id"]: (
        tuple(entity.dxf.defpoint2), tuple(entity.dxf.defpoint3), entity.get_measurement(),
        tuple((tag.code, tag.value) for tag in entity.get_xdata("SCAFFOLD")),
    ) for entity in entities if entity.dxftype() == "DIMENSION"}


def _physical_geometry(entities):
    return {entity.dxf.handle: (
        entity.dxftype(), tuple(sorted((key, str(value)) for key, value in entity.dxf.all_existing_dxf_attribs().items())),
        tuple(entity.get_points()) if entity.dxftype() == "LWPOLYLINE" else (),
    ) for entity in entities if gate._xdata_mapping(entity).get("source_layer") in {
        "A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND", "A-FIXT", "S-FIXT"}}


def test_original_api_crop_is_still_rejected_not_reclassified_as_intentional_context():
    doc, sheet, _entities = _actual()
    metrics = gate._model_metrics(doc, sheet, {})
    assert metrics["viewport_clipped_entity_count"] == 1
    assert len(metrics["viewport_clipped_entity_examples"]) == 1
    assert metrics["viewport_clipped_entity_examples"][0].startswith("DIMENSION A-DIMS-")
    assert metrics["paper_clipped_entity_count"] == 0


@pytest.mark.parametrize("twist", (0, 90))
def test_actual_owned_wet_dimension_ink_is_included_in_final_frame(twist):
    doc, sheet, entities = _actual()
    original = _truth(entities)
    physical = _physical_geometry(entities)
    crop = tuple(sheet["viewport_crop"]["bounds_mm"])
    policy = CadViewportPolicy(**sheet["viewport_policy"])
    if twist == 0:
        policy = replace(policy, paper_format="A2", drawing_zone_width_mm=574., drawing_zone_height_mm=330.)
    policy = replace(policy, allowed_twists_deg=(twist,))
    frame, solution = _normalize_text_for_scale(entities, "1:25", viewport_policy=policy,
        viewport_bounds=crop, model_kind="wet_room_detail", sheet_context=sheet["sheet_id"])
    assert solution.scale == 25 and solution.twist_deg == twist
    assert len(original) == 2 and physical
    assert _truth(entities) == original and _physical_geometry(entities) == physical
    assert tuple(sheet["viewport_crop"]["bounds_mm"]) == crop
    # Source context margins may move out of view; owned geometry may not.
    for entity in entities:
        if gate._xdata_mapping(entity).get("source_layer") not in {"A-ROOM", "A-DOOR", "A-WIND", "A-FIXT", "S-FIXT"}:
            continue
        extent = bbox.extents([entity], fast=False)
        assert extent.has_data
        assert frame[0] <= extent.extmin.x and frame[1] <= extent.extmin.y
        assert frame[2] >= extent.extmax.x and frame[3] >= extent.extmax.y
    for dimension in (entity for entity in entities if entity.dxftype() == "DIMENSION"):
        extent = bbox.extents([dimension], fast=False)
        assert extent.has_data
        clearance = float(solution.scale)
        assert (frame[0] <= extent.extmin.x-clearance and frame[1] <= extent.extmin.y-clearance
                and frame[2] >= extent.extmax.x+clearance and frame[3] >= extent.extmax.y+clearance), (
            "WET_DIM_PROTECTED_INK_OUTSIDE_FRAME", twist, gate._xdata_mapping(dimension)["dim_id"],
            frame, tuple(extent.extmin), tuple(extent.extmax))
        style = doc.dimstyles.get(dimension.dxf.dimstyle)
        assert style.dxf.dimscale == 25 and style.dxf.dimtxt >= 2.5
    repeated = _normalize_text_for_scale(entities, "1:25", viewport_policy=policy,
        viewport_bounds=crop, model_kind="wet_room_detail", sheet_context=sheet["sheet_id"])
    assert repeated == (frame, solution) and _truth(entities) == original


@pytest.mark.parametrize("model_kind", ("power_plan", "lighting_rcp"))
def test_wet_dimension_framing_does_not_silently_expand_other_crop_contracts(model_kind):
    _doc, sheet, entities = _actual()
    crop = tuple(sheet["viewport_crop"]["bounds_mm"])
    frame, solution = _normalize_text_for_scale(entities, "1:25",
        viewport_policy=CadViewportPolicy(**sheet["viewport_policy"]), viewport_bounds=crop,
        model_kind=model_kind, sheet_context="non-wet crop contract")
    assert frame == crop and solution.scale == 25


def test_actual_dimension_capacity_overflow_fails_instead_of_shrinking_or_hiding_ink():
    doc, sheet, entities = _actual()
    original = _truth(entities)
    dimension, = [row for row in entities if row.dxftype() == "DIMENSION"
                  and gate._xdata_mapping(row)["dim_id"].endswith("-length")]
    dimension.dxf.defpoint3 += Vec3(0., 100000., 0.)
    dimension.render()
    expected = _truth(entities)
    changed_id = gate._xdata_mapping(dimension)["dim_id"]
    assert expected[changed_id][2] == original[changed_id][2]+100000.
    stream = io.StringIO()
    doc.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual = [row for row in reopened.modelspace()
              if gate._xdata_mapping(row).get("cad_sheet_id") == sheet["sheet_id"]]
    assert _truth(actual) == expected
    physical = _physical_geometry(actual)
    with pytest.raises(ValueError) as overflow:
        _normalize_text_for_scale(actual, "1:25", viewport_policy=CadViewportPolicy(**sheet["viewport_policy"]),
            viewport_bounds=tuple(sheet["viewport_crop"]["bounds_mm"]),
            model_kind="wet_room_detail", sheet_context=sheet["sheet_id"])
    assert str(overflow.value) == f"CAD_DIMENSION_VIEWPORT_NO_CAPACITY: {changed_id}"
    assert _truth(actual) == expected and _physical_geometry(actual) == physical


def test_actual_pre_fit_lanes_are_resolved_at_final_scale_before_capacity_validation():
    path = FIXTURE.with_name("phase28i_wet_pre_fit_20261027.zip")
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "a9f8747b87c9e1d4dde3e0b806557b2469ce68e5b684204ddace3e7b08b5a0f1"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        record = json.loads(archive.read("provenance.json"))
        drawing = archive.read("actual-pre-fit.dxf")
    assert record["scope"] == "OBSERVED_REAL_SOURCE_SHEET_DIAGNOSTIC_NOT_API_NATIVE_OR_CLOUD"
    assert sha256(drawing).hexdigest() == record["dxf_sha256"]
    doc = ezdxf.read(io.StringIO(drawing.decode("utf-8")))
    entities = [doc.entitydb[handle] for handle in record["entity_handles"]]
    before, physical = _truth(entities), _physical_geometry(entities)
    assert len(before) == 2 and physical
    frame, solution = _normalize_text_for_scale(entities, record["display_scale"],
        viewport_policy=CadViewportPolicy(**record["viewport_policy"]),
        viewport_bounds=tuple(record["viewport_bounds"]), model_kind=record["model_kind"],
        sheet_context=record["sheet_context"])
    assert solution.scale == 25 and solution.twist_deg == 90
    assert _truth(entities) == before and _physical_geometry(entities) == physical
    assert frame[2]-frame[0] < record["bounds"][2]-record["bounds"][0]
    for entity in (row for row in entities if row.dxftype() == "DIMENSION"):
        extent = bbox.extents([entity], fast=False)
        assert extent.has_data
        assert frame[0] <= extent.extmin.x-25 and frame[1] <= extent.extmin.y-25
        assert frame[2] >= extent.extmax.x+25 and frame[3] >= extent.extmax.y+25
        assert doc.dimstyles.get(entity.dxf.dimstyle).dxf.dimscale == 25
