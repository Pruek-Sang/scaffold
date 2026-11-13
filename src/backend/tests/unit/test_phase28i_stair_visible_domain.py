"""Saved real API stairs: crop eligibility is not full-view inventory."""
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import ezdxf
from ezdxf.math import Matrix44
import pytest
from shapely.geometry import LineString, box

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_package_contract import CadViewportPolicy
from app.services.generators.cad_quality import _check_drawing_set_proofs
from app.services.generators.discipline_dxf_package import _normalize_text_for_scale
from app.services.generators.stair_plan_proof import check_stair_plan_ink


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_solar_roof_actual_api_20261029.zip"
SOURCE_SHA = "1e6a6071bb9e53e2d03d613250f3697a362c927aebd6ada9274cbc7858fbab24"


def tags(entity):
    return {str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000} if entity.has_xdata("SCAFFOLD") else set()


@pytest.fixture(scope="module")
def actual():
    content = FIXTURE.read_bytes()
    assert sha256(content).hexdigest() == SOURCE_SHA
    assert verify_cad_font_package(content)["profile_id"] == "sarabun-regular-1.000"
    with ZipFile(io.BytesIO(content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    model_bytes = bundle[manifest["drawing_set"]["proofs"]["model"]]
    assert sha256(model_bytes).hexdigest() == manifest["drawing_set"]["proof_hashes"]["model"]
    composition = json.loads(model_bytes)["composition"]
    shafts = composition["stair_shafts"]
    assert len(shafts) == 1 and shafts[0]["properties"]["stair_geometry"]["riser_count"] == 17
    electrical, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["discipline"] == "electrical"]
    return bundle, manifest, shafts, electrical


def stair_errors(actual, document=None):
    original, source_manifest, _, electrical = actual
    manifest, bundle = deepcopy(source_manifest), dict(original)
    if document is not None:
        stream = io.StringIO()
        document.write(stream)
        replacement = stream.getvalue().encode()
        bundle[electrical["file_name"]] = replacement
        record, = [f for f in manifest["cad_package_contract"]["discipline_files"] if f["discipline"] == "electrical"]
        record["sha256"] = sha256(replacement).hexdigest()
        bundle["manifest.json"] = json.dumps(manifest).encode()
    checks, _ = _check_drawing_set_proofs(manifest, bundle)
    check, = [row for row in checks if row["check"] == "stair_visible_source_parity"]
    assert check["pass"] is (not check["errors"])
    return check["errors"]


@pytest.fixture(scope="module")
def historical_errors(actual):
    return stair_errors(actual)


@pytest.mark.parametrize("identity", ["E-201-Z01", "E-201-Z02", "E-201-Z03", "E-202-Z01", "E-202-Z02"])
def test_actual_crops_require_only_source_visible_geometry(actual, historical_errors, identity):
    _, _, shafts, electrical = actual
    sheet, = [s for s in electrical["sheets"] if s["sheet_id"] == identity]
    crop = box(*sheet["viewport_crop_bounds_mm"])
    geometry = shafts[0]["properties"]["stair_geometry"]
    source_edges = [LineString(sorted({tuple(p[:2]) for p in r["vertices_mm"]}))
                    for f in geometry["flights"] for r in f["risers"]]
    visible = sum(edge.intersection(crop).length > .01 for edge in source_edges)
    if identity.endswith("Z01"):
        assert visible == 0
    else:
        assert 0 < visible <= geometry["riser_count"]
    errors = [e for e in historical_errors if f" {identity} / " in e]
    # Actual old heads are genuinely oversized on Z02. Keep this defect RED;
    # only false off-crop requirements should disappear from this reader.
    expected_heads = 2 if identity.endswith("Z02") else 0
    assert len(errors) == expected_heads and all("arrowhead is detached, reversed or unreadable" in e for e in errors), errors


@pytest.mark.parametrize("floor", [1, 2])
@pytest.mark.parametrize("scale", [25, 50, 100])
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_final_scale_normalization_fits_captured_heads_without_changing_stair(actual, floor, scale, rotation):
    bundle, manifest, _, _ = actual
    row, = [f for f in manifest["floors"] if f["floor_number"] == floor]
    document = ezdxf.read(io.StringIO(bundle[row["dxf_file"]].decode()))
    entities = [e for e in document.modelspace() if "entity_type=stair_plan" in tags(e)]
    assert len(entities) >= 60
    matrix = Matrix44.z_rotate(math.radians(rotation))
    for entity in entities:
        entity.transform(matrix)
    edges = {e.dxf.handle: (tuple(e.dxf.start), tuple(e.dxf.end)) for e in entities if "stair_role=surface_edge" in tags(e)}
    arrow, = [e for e in entities if "stair_role=travel_arrow" in tags(e)]
    path = tuple(arrow.get_points("xy"))
    policy = CadViewportPolicy(preferred_scale=scale, allowed_scales=(scale,),
        paper_format="A1", drawing_zone_width_mm=700., drawing_zone_height_mm=500.)
    _, solution = _normalize_text_for_scale(entities, f"1:{scale}", viewport_policy=policy)
    assert solution.scale == scale
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    observed = [e for e in reopened.modelspace() if "entity_type=stair_plan" in tags(e)]
    actual_edges = {e.dxf.handle: (tuple(e.dxf.start), tuple(e.dxf.end)) for e in observed if "stair_role=surface_edge" in tags(e)}
    assert actual_edges == edges, "Presentation must not move step/landing source geometry"
    actual_arrow, = [e for e in observed if "stair_role=travel_arrow" in tags(e)]
    assert tuple(actual_arrow.get_points("xy")) == path
    heads = [e for e in observed if "stair_role=arrowhead" in tags(e)]
    assert len(heads) == 2
    direction = (path[-1][0]-path[-2][0], path[-1][1]-path[-2][1])
    sides = []
    for head in heads:
        assert tuple(head.dxf.start)[:2] == path[-1]
        vector = (head.dxf.end.x-path[-1][0], head.dxf.end.y-path[-1][1])
        assert .25 <= math.hypot(*vector)/scale <= 3., "HEAD_SIZE_NOT_FITTED_TO_FINAL_PAPER_SCALE"
        assert sum(vector[i]*direction[i] for i in (0, 1)) < 0
        sides.append(direction[0]*vector[1]-direction[1]*vector[0])
    assert sides[0]*sides[1] < 0
    assert sha256(FIXTURE.read_bytes()).hexdigest() == SOURCE_SHA


@pytest.mark.parametrize("mutation,marker", [
    ("missing_step", "R-003"), ("moved_step", "R-003"), ("hidden_step", "hidden/nonplotting"),
    ("missing_arrow", "travel arrow"), ("reversed_arrow", "travel arrow"),
    ("missing_head", "arrowhead"), ("wrong_direction", "DN label"),
    ("missing_all", "missing actual stair ink"), ("clipped_label", "clipped by source viewport"),
])
def test_actual_visible_corruption_still_fails_with_source_and_sheet(actual, mutation, marker):
    bundle, _, _, electrical = actual
    document = ezdxf.read(io.StringIO(bundle[electrical["file_name"]].decode()))
    identity = "E-202-Z02"
    ink = [e for e in document.modelspace() if f"cad_sheet_id={identity}" in tags(e)]
    if mutation in {"missing_step", "moved_step", "hidden_step"}:
        step, = [e for e in ink if "surface_id=R-003" in tags(e) and e.dxftype() == "LINE"]
        if mutation == "missing_step":
            document.modelspace().delete_entity(step)
        elif mutation == "moved_step":
            step.dxf.start += (25., 0., 0.)
        else:
            step.dxf.invisible = 1
    elif mutation in {"missing_arrow", "reversed_arrow"}:
        arrow, = [e for e in ink if "stair_role=travel_arrow" in tags(e)]
        if mutation == "missing_arrow":
            document.modelspace().delete_entity(arrow)
        else:
            arrow.set_points(list(reversed(list(arrow.get_points("xy")))), format="xy")
    elif mutation == "missing_head":
        head = next(e for e in ink if "stair_role=arrowhead" in tags(e))
        document.modelspace().delete_entity(head)
    elif mutation in {"wrong_direction", "clipped_label"}:
        label, = [e for e in ink if "stair_role=direction_label" in tags(e)]
        assert label.dxf.text == "DN"
        if mutation == "wrong_direction":
            label.dxf.text = "UP"
        else:
            label.translate(0., 4000., 0.)
    else:
        assert mutation == "missing_all"
        for entity in ink:
            if "entity_type=stair_plan" in tags(entity):
                document.modelspace().delete_entity(entity)
    errors = stair_errors(actual, document)
    assert any(f" {identity} / " in e and marker in e for e in errors), errors


@pytest.mark.parametrize("rotation", [90., 180., 270.])
def test_reader_uses_hash_bound_coordinate_contract_not_absent_summary_field(actual, rotation):
    original, source_manifest, _, _ = actual
    manifest, bundle = deepcopy(source_manifest), dict(original)
    registry = manifest["cad_package_contract"]
    assert "coordinate_system" not in registry, "Actual API summary does not contain full contract fields"
    contract_path = registry["proofs"]["package_contract"]
    contract = json.loads(bundle[contract_path])
    assert contract["coordinate_system"]["building_rotation_deg"] == 0
    contract["coordinate_system"]["building_rotation_deg"] = rotation
    bundle[contract_path] = json.dumps(contract).encode()
    registry["proof_hashes"]["package_contract"] = sha256(bundle[contract_path]).hexdigest()
    matrix = Matrix44.z_rotate(math.radians(-rotation))
    # Controlled delivered-ink/contract transform, not an assertion that this
    # mutation constitutes a new complete API export or engineering source.
    for file in registry["discipline_files"]:
        document = ezdxf.read(io.StringIO(bundle[file["file_name"]].decode()))
        for sheet in file["sheets"]:
            if sheet["model_kind"] not in {"floor_plan", "power_plan", "sanitary_plan"}:
                continue
            dx, dy = sheet["presentation_bay_translation_mm"]
            for entity in document.modelspace():
                values = tags(entity)
                if f"cad_sheet_id={sheet['sheet_id']}" not in values or "entity_type=stair_plan" not in values:
                    continue
                entity.translate(-dx, -dy, 0.)
                entity.transform(matrix)
                entity.translate(dx, dy, 0.)
                if entity.dxftype() == "TEXT":
                    entity.dxf.rotation = 0.
        stream = io.StringIO()
        document.write(stream)
        bundle[file["file_name"]] = stream.getvalue().encode()
        file["sha256"] = sha256(bundle[file["file_name"]]).hexdigest()
    checks, _ = _check_drawing_set_proofs(manifest, bundle)
    check, = [row for row in checks if row["check"] == "stair_visible_source_parity"]
    assert not check["pass"], "Historical oversized heads must remain rejected"
    assert len(check["errors"]) == 4 and all("arrowhead is detached, reversed or unreadable" in e for e in check["errors"]), check


@pytest.mark.parametrize("crop", [(0., 0., 0., 1000.), (0., 1000., 1000., 0.), (0., 0., math.nan, 1000.)])
def test_invalid_source_crop_cannot_hide_missing_stair(actual, crop):
    _, _, shafts, _ = actual
    document = ezdxf.new()
    errors = check_stair_plan_ink(document, shafts, floor_number=1, scale=50,
                                 sheet_id="invalid-crop-control", source_crop_bounds_mm=crop)
    assert errors == ["CAD_STAIR_PLAN: invalid-crop-control: invalid source crop bounds"]


def test_untrusted_coordinate_contract_hash_cannot_silently_default_to_north(actual):
    original, source_manifest, _, _ = actual
    manifest, bundle = deepcopy(source_manifest), dict(original)
    path = manifest["cad_package_contract"]["proofs"]["package_contract"]
    contract = json.loads(bundle[path])
    contract["coordinate_system"]["building_rotation_deg"] = 90
    bundle[path] = json.dumps(contract).encode()
    checks, _ = _check_drawing_set_proofs(manifest, bundle)
    check, = [row for row in checks if row["check"] == "stair_visible_source_parity"]
    assert not check["pass"]
    assert any("stair coordinate contract hash mismatch" in e for e in check["errors"]), check
