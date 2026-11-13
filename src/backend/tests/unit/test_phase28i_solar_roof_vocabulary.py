"""Actual API negative: supported solar material cannot erase roof detail."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.base import DXFCompositionInput
from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.dxf_architectural_views import draw_roof_plan_view
from app.services.generators.dxf_section_elevation_views import draw_elevation_views
from app.services.generators.roof_material_presentation import roof_covering_recipe


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_solar_roof_actual_api_20261029.zip"
SHA256 = "1e6a6071bb9e53e2d03d613250f3697a362c927aebd6ada9274cbc7858fbab24"
EYES = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}


@pytest.fixture(scope="module")
def actual_source():
    content = FIXTURE.read_bytes()
    assert hashlib.sha256(content).hexdigest() == SHA256
    assert verify_cad_font_package(content)["profile_id"] == "sarabun-regular-1.000"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model_bytes = archive.read(manifest["drawing_set"]["proofs"]["model"])
        assert hashlib.sha256(model_bytes).hexdigest() == manifest["drawing_set"]["proof_hashes"]["model"]
        composition = json.loads(model_bytes)["composition"]
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    planes = composition["roof"]["planes"]
    assert len(planes) == 1 and planes[0]["material"] == "metal_sheet_solar_ready"
    assert not tagged(document, "ELEVATION_ROOF_COVERING"), "Retain actual pre-fix failure bytes"
    return content, composition


def tagged(document, marker):
    return [entity for entity in document.modelspace() if entity.has_xdata("SCAFFOLD")
            and marker in {str(tag.value) for tag in entity.get_xdata("SCAFFOLD")}]


@pytest.fixture(scope="module")
def historical_truth(actual_source):
    return verify_cad_package_truth(actual_source[0])


@pytest.mark.parametrize("direction", EYES)
def test_independent_reader_rejects_missing_known_solar_covering_faces(actual_source, historical_truth, direction):
    _, composition = actual_source
    eye = EYES[direction]
    expected = {face["id"] for plane in composition["roof"]["planes"]
                for face in plane["properties"]["solved_geometry"]["faces"]
                if sum(face["normal"][axis] * eye[axis] for axis in (0, 1)) > 1e-9}
    checks = [row for row in historical_truth["checks"] if row["check"] == f"A-ARCH.dxf:elevation_roof:{direction}"]
    assert len(checks) == 1
    assert checks[0]["pass"] is (not expected), checks[0]
    if expected:
        assert any("covering inventory" in error and direction in error for error in historical_truth["errors"]), historical_truth["errors"]


@pytest.mark.parametrize("view", ["plan", "elevation"])
def test_actual_solar_source_draws_each_required_roof_face_without_source_change(actual_source, view):
    _, original = actual_source
    raw = deepcopy(original)
    before = json.dumps(raw, sort_keys=True)
    source = DXFCompositionInput.from_dict(raw)
    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    if view == "plan":
        draw_roof_plan_view(document.modelspace(), source.roof, offset_x=0, offset_y=0, audit_tag="actual-api-roof-replay")
    else:
        draw_elevation_views(document.modelspace(), source.floors, source.roof,
                             offset_x=0, offset_y=0, audit_tag="actual-api-roof-replay",
                             stair_shafts=source.stair_shafts)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    marker = "ROOF_MATERIAL" if view == "plan" else "ELEVATION_ROOF_COVERING"
    actual = tagged(reopened, marker)
    faces = [face for plane in raw["roof"]["planes"] for face in plane["properties"]["solved_geometry"]["faces"]]
    expected_count = len(faces) if view == "plan" else sum(
        sum(face["normal"][axis] * eye[axis] for axis in (0, 1)) > 1e-9 for face in faces for eye in EYES.values())
    assert expected_count > 0 and len(actual) == expected_count
    assert all(entity.dxftype() == "HATCH" and entity.dxf.pattern_name == "SCAFFOLD_METAL_SEAMS" for entity in actual)
    assert not tagged(reopened, "ELEVATION_ROOF_MATERIAL_GAP")
    assert before == json.dumps(raw, sort_keys=True), "Covering notation cannot rewrite source geometry or quantities"


@pytest.mark.parametrize("unknown", ["metal_sheet_solar_ready_unknown", "metal_sheet_solar_ready/unknown"])
def test_unknown_material_cannot_borrow_known_solar_profile_by_prefix(unknown):
    assert roof_covering_recipe(unknown) is None
