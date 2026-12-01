"""Actual clipped API floor, real projection and independent measured text bounds."""
from copy import deepcopy
from dataclasses import fields, replace
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
from ezdxf import bbox
import pytest

from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import _project_group, _project_viewport_bounds, _sheet_source_groups


def actual_source():
    raw = (Path(__file__).parents[1]/"fixtures/phase28i_stair_direction_clip_20261024.zip").read_bytes()
    assert sha256(raw).hexdigest() == "325b87e06f6b43d7cf956865ac6c0bdcae8f718219736513ae44f2964116f43e"
    with ZipFile(io.BytesIO(raw)) as archive:
        capture = json.loads(archive.read("capture.json"))
        source = archive.read("floor-2.dxf")
    assert capture["scope"] == "ACTUAL_API_NATIVE_CLIPPED_STAIR_DIRECTION_CONTEXT"
    assert sha256(source).hexdigest() == capture["source_floor_sha256"]
    data = capture["sheet"]
    data["viewport_policy"] = CadViewportPolicy(**data["viewport_policy"])
    names = {field.name for field in fields(CadSheetContract)}
    assert not (set(data)-names), "Unexpected serialized contract fields"
    return ezdxf.read(io.StringIO(source.decode("utf-8-sig"))), CadSheetContract(**{
        key: value for key, value in data.items() if key in names})


def tags(entity):
    return [str(tag.value) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000] if entity.has_xdata("SCAFFOLD") else []


def test_actual_clipped_direction_is_readable_inside_crop_and_actual_landing():
    document, sheet = actual_source()
    original = next(entity for entity in document.modelspace() if "stair_role=direction_label" in tags(entity))
    before = deepcopy(original.dxf.all_existing_dxf_attribs())
    group, = _sheet_source_groups(sheet, "electrical", {2: document}, {})
    labels = [entity for entity in group.entities if "stair_role=direction_label" in tags(entity)]
    assert len(labels) == 1 and labels[0].dxf.text == original.dxf.text == "DN"
    label = labels[0]
    ink = bbox.extents([label], fast=False)
    assert ink.has_data
    left, bottom, right, top = sheet.viewport_crop_bounds_mm
    margin = .5*sheet.viewport_policy.preferred_scale
    assert bottom+margin <= ink.extmin.y and ink.extmax.y <= top-margin, "DN_CLIPPED_BY_ACTUAL_POWER_ZONE"
    assert left+margin <= ink.extmin.x and ink.extmax.x <= right-margin
    # Captured real source top landing; independent of the reflow implementation.
    assert 5075+margin <= ink.extmin.x and ink.extmax.x <= 6075-margin
    assert 6575+margin <= ink.extmin.y and ink.extmax.y <= 7575-margin
    assert label.dxf.height == original.dxf.height and label.dxf.style == original.dxf.style
    assert original.dxf.all_existing_dxf_attribs() == before, "SOURCE_FLOOR_ANNOTATION_MUTATED"
    assert "stair_id="+next(tag.split("=", 1)[1] for tag in tags(original) if tag.startswith("stair_id=")) in tags(label)
    originals = {entity.dxf.handle: entity for entity in document.modelspace()}
    for entity in group.entities:
        if entity.dxftype() in {"LINE", "LWPOLYLINE", "INSERT"}:
            assert entity is originals[entity.dxf.handle], "CONTEXT_REFLOW_MOVED_GEOMETRY_OR_DEVICES"


def test_direction_context_with_too_little_visible_landing_fails_not_hides():
    document, sheet = actual_source()
    tiny = replace(sheet, viewport_crop_bounds_mm=(1475., 7180., 8475., 7200.))
    with pytest.raises(ValueError, match="STAIR_CONTEXT_LABEL_NO_CAPACITY"):
        _sheet_source_groups(tiny, "electrical", {2: document}, {})


def test_power_zone_contract_keeps_actual_direction_landing_complete():
    from app.services.generators.cad_package_contract import _power_zone_stair_context

    document, sheet = actual_source()
    original = next(entity for entity in document.modelspace() if "stair_role=direction_label" in tags(entity))
    owners = {tag for tag in tags(original) if tag.startswith(("stair_id=", "surface_id="))}
    edges = [row for row in document.modelspace() if row.dxftype() == "LINE"
             and "stair_role=surface_edge" in tags(row) and owners <= set(tags(row))]
    xs = [point.x for edge in edges for point in (edge.dxf.start, edge.dxf.end)]
    ys = [point.y for edge in edges for point in (edge.dxf.start, edge.dxf.end)]
    landing = (min(xs), min(ys), max(xs), max(ys))
    before = deepcopy(original.dxf.all_existing_dxf_attribs())
    crop, policy = _power_zone_stair_context(sheet.viewport_crop_bounds_mm,
        sheet.viewport_policy, (landing,), building_rotation_deg=0.)
    assert crop[0] <= sheet.viewport_crop_bounds_mm[0] and crop[1] <= sheet.viewport_crop_bounds_mm[1]
    assert crop[2] >= sheet.viewport_crop_bounds_mm[2] and crop[3] >= sheet.viewport_crop_bounds_mm[3]
    margin = .5*policy.preferred_scale
    assert crop[0] <= landing[0]-margin and crop[1] <= landing[1]-margin
    assert crop[2] >= landing[2]+margin and crop[3] >= landing[3]+margin
    group, = _sheet_source_groups(replace(sheet, viewport_crop_bounds_mm=crop, viewport_policy=policy),
        "electrical", {2: document}, {})
    label, = [row for row in group.entities if "stair_role=direction_label" in tags(row)]
    assert (label.dxf.text, label.dxf.height, label.dxf.style) == (
        original.dxf.text, original.dxf.height, original.dxf.style)
    assert original.dxf.all_existing_dxf_attribs() == before
    disjoint = (landing[2]+100., landing[3]+100., landing[2]+500., landing[3]+500.)
    assert _power_zone_stair_context(disjoint, sheet.viewport_policy, (landing,),
        building_rotation_deg=0.) == (disjoint, sheet.viewport_policy)


def test_complete_landing_paper_expansion_is_explicitly_recognized():
    from app.services.generators.cad_package_contract import _power_zone_stair_context
    from app.services.generators.cad_truth_gate import expected_sheet_paper_contract
    from dataclasses import asdict

    _document, sheet = actual_source()
    # A smaller available drawing band is a controlled paper-capacity mutation,
    # not a change to any source landing or floor geometry.
    policy = replace(sheet.viewport_policy, drawing_zone_height_mm=60., allowed_scales=(50,))
    bounds, expanded = _power_zone_stair_context(sheet.viewport_crop_bounds_mm, policy,
        ((5075., 6575., 6075., 7575.),), building_rotation_deg=0.)
    assert expanded.paper_format == "A2" and expanded.allowed_scales == (50,)
    declared = asdict(replace(sheet, viewport_crop_bounds_mm=bounds, viewport_policy=expanded))
    assert expected_sheet_paper_contract(declared) == (
        (594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)")
    for field, value in (("model_kind", "lighting_rcp"), ("floor_number", None),
                         ("viewport_crop_mode", None), ("viewport_crop_source_id", "F99-POWER-Z01"),
                         ("viewport_crop_bounds_mm", None), ("scale", "1:100")):
        assert expected_sheet_paper_contract({**declared, field: value}) is None, field


@pytest.mark.parametrize("rotation", [0., 90., 180., 270.])
def test_actual_projected_direction_text_stays_complete_after_building_rotation(rotation):
    document, sheet = actual_source()
    # Controlled capacity mutation: a horizontal glyph needs its full width,
    # even after the building rotates. Source geometry/height remain unchanged.
    left, _bottom, right, top = sheet.viewport_crop_bounds_mm
    sheet = replace(sheet, viewport_crop_bounds_mm=(left, 7000., right, top))
    group, = _sheet_source_groups(sheet, "electrical", {2: document}, {})
    target = ezdxf.new()
    target.appids.new("SCAFFOLD")
    entities, _layers = _project_group(target, target.modelspace(), group,
        sheet=sheet, discipline="electrical", building_rotation_deg=rotation)
    labels = [row for row in entities if "stair_role=direction_label" in tags(row)]
    assert len(labels) == 1
    ink = bbox.extents(labels, fast=False)
    left, bottom, right, top = _project_viewport_bounds(group, rotation)
    assert left <= ink.extmin.x and ink.extmax.x <= right, "WCS_DIRECTION_TEXT_CLIPPED_X"
    assert bottom <= ink.extmin.y and ink.extmax.y <= top, "WCS_DIRECTION_TEXT_CLIPPED_Y"


@pytest.mark.parametrize("rotation", [90., 270.])
def test_north_crop_with_insufficient_rotated_glyph_width_fails_closed(rotation):
    document, sheet = actual_source()
    group, = _sheet_source_groups(sheet, "electrical", {2: document}, {})
    target = ezdxf.new()
    target.appids.new("SCAFFOLD")
    with pytest.raises(ValueError, match="STAIR_CONTEXT_LABEL_NO_CAPACITY"):
        _project_group(target, target.modelspace(), group,
            sheet=sheet, discipline="electrical", building_rotation_deg=rotation)


def test_actual_direction_avoids_device_ink_without_changing_source_or_glyph():
    from app.services.generators.stair_presentation import reflow_direction_label_in_crop

    document, sheet = actual_source()
    original = next(entity for entity in document.modelspace() if "stair_role=direction_label" in tags(entity))
    original_state = deepcopy(original.dxf.all_existing_dxf_attribs())
    # Use the whole actual source landing for the positive ink-capacity case;
    # the old cropped395mm strip genuinely cannot host this additional obstacle.
    crop = (5075., 6575., 6075., 7575.)
    current = reflow_direction_label_in_crop(original, document.modelspace(), crop, 50)
    ink = bbox.extents([current], fast=False)
    cx, cy = (ink.extmin.x+ink.extmax.x)/2, (ink.extmin.y+ink.extmax.y)/2
    obstacle = (cx-30, cy-30, cx+30, cy+30)
    moved = reflow_direction_label_in_crop(current, document.modelspace(), crop, 50,
        obstacle_bounds=(obstacle,))
    actual = bbox.extents([moved], fast=False)
    gap = 50.
    assert (actual.extmax.x < obstacle[0]-gap or actual.extmin.x > obstacle[2]+gap
        or actual.extmax.y < obstacle[1]-gap or actual.extmin.y > obstacle[3]+gap)
    assert 5075+25 <= actual.extmin.x and actual.extmax.x <= 6075-25
    assert 6575+25 <= actual.extmin.y and actual.extmax.y <= 7575-25
    assert (moved.dxf.text, moved.dxf.height, moved.dxf.style) == (
        original.dxf.text, original.dxf.height, original.dxf.style)
    assert original.dxf.all_existing_dxf_attribs() == original_state


def test_direction_collision_without_room_does_not_hide_or_shrink_text():
    from app.services.generators.stair_presentation import reflow_direction_label_in_crop

    document, sheet = actual_source()
    original = next(entity for entity in document.modelspace() if "stair_role=direction_label" in tags(entity))
    before = deepcopy(original.dxf.all_existing_dxf_attribs())
    with pytest.raises(ValueError, match="STAIR_CONTEXT_LABEL_NO_CAPACITY"):
        reflow_direction_label_in_crop(original, document.modelspace(), sheet.viewport_crop_bounds_mm, 50,
            obstacle_bounds=((5075., 6575., 6075., 7575.),))
    assert original.dxf.all_existing_dxf_attribs() == before
