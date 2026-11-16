"""Real immutable roof replay across Python versions, with no engine substitutes."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import pytest

from app.services.calculators.roof_geometry import solve_rectangular_roof, validate_roof_edge_trim


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def actual_roof():
    body = (ROOT / "src/backend/tests/fixtures/phase28i_e201_actual_budget_source_20261107.zip").read_bytes()
    assert sha256(body).hexdigest() == "e5d282f573a4357212f26cc9b213741380f223d7fa2134433e581681f9c7a88f"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        package = archive.read("before-package.zip")
        assert sha256(package).hexdigest() == provenance["members_sha256"]["before-package.zip"]
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
    plane, = model["composition"]["roof"]["planes"]
    return plane["properties"]["solved_geometry"], plane["properties"]["edge_trim"]


def test_actual_frozen_v1_roof_replay_is_bit_exact_on_this_runtime(actual_roof):
    frozen, _trim = actual_roof
    before = deepcopy(frozen)
    actual = solve_rectangular_roof(roof_type=frozen["roof_family"], **frozen["inputs"])
    assert actual == frozen, "ROOF_V1_RUNTIME_DEPENDENT_FLOAT_SUM_OR_HASH"
    assert frozen == before


def test_actual_frozen_fascia_contract_remains_valid_without_source_changes(actual_roof):
    frozen, trim = actual_roof
    before = deepcopy((frozen, trim))
    assert validate_roof_edge_trim(trim, frozen) is trim
    assert (frozen, trim) == before


@pytest.mark.parametrize("offset", [(0., 0.), (10000., 0.), (60000., 0.),
                                  (100000., -30000.), (-82500., 42750.)])
def test_actual_frozen_roof_slope_ink_retains_ordered_v1_coordinates(tmp_path, offset):
    import ezdxf

    from app.services.generators.base import DXFRoofInput
    from app.services.generators.dxf_architectural_views import draw_roof_plan_view

    body = (ROOT / "src/backend/tests/fixtures/phase28i_e201_actual_budget_source_20261107.zip").read_bytes()
    assert sha256(body).hexdigest() == "e5d282f573a4357212f26cc9b213741380f223d7fa2134433e581681f9c7a88f"
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        provenance = json.loads(archive.read("provenance.json"))
        raw = archive.read("source-input.json")
        assert sha256(raw).hexdigest() == provenance["members_sha256"]["source-input.json"]
    roof = DXFRoofInput(**json.loads(raw)["dxf_composition"]["roof"])
    before = deepcopy(roof)
    document = ezdxf.new("R2018")
    document.appids.new("SCAFFOLD")
    view = draw_roof_plan_view(document.modelspace(), roof, offset_x=offset[0], offset_y=offset[1],
                               audit_tag="ACTUAL_IMMUTABLE_ROOF_RUNTIME_COORDINATE_CONTROL")
    assert view is not None and roof == before
    path = tmp_path / "actual-roof-runtime.dxf"
    document.saveas(path)
    reopened = ezdxf.readfile(path)
    expected = {}
    for plane in roof.planes:
        solved = plane["properties"]["solved_geometry"]
        length = min(solved["plan_dimensions_mm"]) * .12
        for face in solved["faces"]:
            # Independently spell out the frozen v1 left-to-right additions.
            x = y = 0.
            for point in face["vertices_mm"]:
                x += point[0] + offset[0]
                y += point[1] + offset[1]
            start = (x / len(face["vertices_mm"]), y / len(face["vertices_mm"]), 0.)
            fx, fy = face["fall_direction_xy"]
            end = (start[0] + fx * length, start[1] + fy * length, 0.)
            expected[(str(plane["id"]), face["id"], "ROOF_SLOPE")] = [(start, end)]
            expected[(str(plane["id"]), face["id"], "ROOF_SLOPE_HEAD")] = [
                (end, (end[0] - fx * 160 + fy * sign * 80,
                       end[1] - fy * 160 - fx * sign * 80, 0.)) for sign in (-1., 1.)]
    for actual_document in (document, reopened):
        actual = {}
        for entity in actual_document.modelspace():
            tags = [str(t.value) for t in entity.get_xdata("SCAFFOLD")] if entity.has_xdata("SCAFFOLD") else []
            marker = next((tag for tag in tags if tag in {"ROOF_SLOPE", "ROOF_SLOPE_HEAD"}), None)
            if marker is None:
                continue
            data = dict(tag.split("=", 1) for tag in tags if "=" in tag)
            assert entity.dxftype() == "LINE"
            actual.setdefault((data["roof_plane_id"], data["roof_face_id"], marker), []).append(
                (tuple(entity.dxf.start), tuple(entity.dxf.end)))
        assert actual.keys() == expected.keys()
        for identity, coordinates in expected.items():
            assert actual[identity] == coordinates, ("ROOF_SLOPE_RUNTIME_DEPENDENT_CENTROID", identity,
                                                       actual[identity], coordinates)
    assert roof == before


@pytest.mark.parametrize("change", ["roof_total", "roof_hash", "trim_drop", "trim_quantity", "trim_face", "trim_binding"])
def test_actual_roof_or_fascia_corruption_is_still_rejected(actual_roof, change):
    roof, trim = deepcopy(actual_roof)
    if change == "roof_total":
        roof["surface_area_m2"] += 1.
    elif change == "roof_hash":
        roof["geometry_sha256"] = "0" * 64
    elif change == "trim_drop":
        trim["fascia_drop_mm"] += 1.
    elif change == "trim_quantity":
        trim["quantities"]["fascia_length_m"] += 1.
    elif change == "trim_face":
        trim["faces"][0]["vertices_mm"][0][2] += 1.
    else:
        trim["roof_geometry_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="NEEDS_ENGINEER_INPUT"):
        validate_roof_edge_trim(trim, roof)
