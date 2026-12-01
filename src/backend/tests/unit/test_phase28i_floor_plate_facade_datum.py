"""Actual holed-floor API downloads must share the source facade datum."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators.cad_truth_gate import _verify_elevation_opening_projection, verify_cad_package_truth
from app.services.generators.cad_font_readback import verify_cad_font_package
from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects
from tests.helpers.archived_sanitary_defects import assert_archived_wet_context_defects


FIXTURES = Path(__file__).parents[1] / "fixtures"
CASES = (
    ("one-floor", "phase28i_floor_plate_api_one_floor_20261106.zip",
     "bfcf4b1ee1bc7731e3bef625d916b7c074de210afa5740f0f491562d4bfec350"),
    ("expanded", "phase28i_floor_plate_api_expanded_20261106.zip",
     "086865e437b4cacde1e598cdaf825f0b69ded7c04bc510ed07c7c64e4ae05e14"),
)
DIRECTIONS = ("SOUTH", "NORTH", "WEST", "EAST")
FAMILIES = ("elevation_opening_projection", "elevation_joinery", "elevation_dimensions",
            "elevation_storey_projection", "elevation_roof")


def tags(entity):
    return [str(tag.value) for tag in entity.get_xdata("SCAFFOLD")] if entity.has_xdata("SCAFFOLD") else []


@pytest.fixture(params=CASES, ids=[case[0] for case in CASES])
def downloaded_source(request):
    case, name, expected_sha = request.param
    path = FIXTURES / name
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected_sha
    verify_cad_font_package(raw)
    with ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None and len(archive.namelist()) == len(set(archive.namelist()))
        manifest = json.loads(archive.read("manifest.json"))
        registry = manifest["drawing_set"]
        model_body = archive.read(registry["proofs"]["model"])
        assert sha256(model_body).hexdigest() == registry["proof_hashes"]["model"]
        composition = json.loads(model_body)["composition"]
        body = archive.read("A-ARCH.dxf")
        contract, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                     if row["file_name"] == "A-ARCH.dxf"]
        assert sha256(body).hexdigest() == contract["sha256"]
    assert any(not floor["footprint"] and any(region["holes_m"] for region in
               floor["floor_plate_source"]["regions"]) for floor in composition["floors"])
    document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    audit = document.audit()
    assert not audit.errors and not audit.fixes
    return case, path, raw, composition, document


def inspect(document, composition):
    checks, errors = [], []
    _verify_elevation_opening_projection(document=document, file_name="A-ARCH.dxf",
        composition=composition, tolerance_mm=1.0, checks=checks, errors=errors)
    assert {row["check"] for row in checks} == {
        f"A-ARCH.dxf:{family}:{direction}" for family in FAMILIES for direction in DIRECTIONS}
    return checks, errors


def test_actual_full_profile_facade_reader_matches_every_delivered_feature(downloaded_source):
    case, path, raw, composition, document = downloaded_source
    checks, errors = inspect(document, composition)
    assert errors == [], f"FLOOR_PLATE_FACADE_DATUM {case}: {errors}"
    assert all(row["pass"] for row in checks)
    assert path.read_bytes() == raw


def test_raw_source_exterior_extrema_match_actual_four_ground_datums(downloaded_source):
    _case, path, raw, composition, document = downloaded_source
    points = []
    for floor in composition["floors"]:
        points.extend(floor["footprint"])
        for region in floor["floor_plate_source"]["regions"]:
            points.extend((point[0]*1000, point[1]*1000) for point in region["exterior_m"])
        for wall in floor["wall_segments"]:
            points.append((wall["start_x_mm"], wall["start_y_mm"]))
            points.append((wall["end_x_mm"], wall["end_y_mm"]))
    for direction in DIRECTIONS:
        axis = 0 if direction in {"NORTH", "SOUTH"} else 1
        expected = max(point[axis] for point in points)-min(point[axis] for point in points)
        ground, = [entity for entity in document.modelspace()
                   if "ELEVATION_GROUND" in tags(entity) and f"direction={direction}" in tags(entity)]
        assert ground.dxftype() == "LINE"
        assert ground.dxf.end.x-ground.dxf.start.x == pytest.approx(expected, abs=1e-6)
        assert ground.dxf.start.y == pytest.approx(ground.dxf.end.y, abs=1e-6)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("marker,family", [
    ("ELEVATION_GROUND", "elevation_opening_projection"),
    ("ELEVATION_OPENING", "elevation_opening_projection"),
    ("ELEVATION_SLAB", "elevation_storey_projection"),
    ("ELEVATION_GLAZING", "elevation_joinery"),
    ("ELEVATION_FASCIA", "elevation_roof"),
])
def test_saved_displaced_feature_still_fails_its_source_check(downloaded_source, tmp_path, marker, family):
    _case, path, raw, composition, document = downloaded_source
    target = next(entity for entity in document.modelspace() if marker in tags(entity))
    direction, = [tag.split("=", 1)[1] for tag in tags(target) if tag.startswith("direction=")]
    if marker == "ELEVATION_GROUND":
        end = target.dxf.end
        target.dxf.end = (end.x+100, end.y, end.z)
    else:
        target.translate(25, 0, 0)
    saved = tmp_path / "actual-displaced-feature.dxf"
    document.saveas(saved)
    reopened = ezdxf.readfile(saved)
    audit = reopened.audit()
    assert not audit.errors and not audit.fixes
    checks, errors = inspect(reopened, composition)
    failed = {row["check"] for row in checks if not row["pass"]}
    assert f"A-ARCH.dxf:{family}:{direction}" in failed, (marker, failed, errors)
    assert all(row["pass"] for row in checks if not row["check"].endswith(":"+direction))
    assert path.read_bytes() == raw


@pytest.mark.parametrize("mutation,message", [
    ("mapping", "Invalid floor plate source in elevation datum"),
    ("digest", "floor profile hash"),
    ("owner", "floor profile owner differs"),
])
def test_invalid_claimed_profile_cannot_fall_back_to_wall_centrelines(downloaded_source, mutation, message):
    _case, path, raw, original, document = downloaded_source
    composition = deepcopy(original)
    floor = next(floor for floor in composition["floors"] if not floor["footprint"])
    if mutation == "mapping":
        floor["floor_plate_source"] = []
    elif mutation == "digest":
        floor["floor_plate_source"]["profile_sha256"] = "0"*64
    else:
        floor["floor_plate_source"]["floor_id"] = "00000000-0000-0000-0000-000000000001"
    with pytest.raises(ValueError, match=message):
        inspect(document, composition)
    assert original != composition and path.read_bytes() == raw


def test_actual_download_preserves_facade_truth_and_rejects_undisclosed_installation_gaps(downloaded_source):
    case, path, raw, composition, _document = downloaded_source
    with ZipFile(io.BytesIO(raw)) as archive:
        assert json.loads(archive.read("proofs/cad_discipline_truth.json"))["verdict"] == "FAIL"
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        sanitary_document = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8-sig")))
        floor_document = ezdxf.read(io.StringIO(archive.read("dxf/floor-1.dxf").decode("utf-8-sig")))
    truth = verify_cad_package_truth(raw)
    sanitary, = [file for file in contract["files"] if file["discipline"] == "sanitary"]
    expected_failures = {
        f"P-SANITARY.dxf:{sheet['sheet_id']}:fixture_installation_disclosure"
        for sheet in sanitary["sheets"]
    }
    # The immutable one-floor download also predates the connected-door repair.
    missing_doors = {
        "8b4331b6-8c46-4d8f-aad9-8cb6ad7ea3f5",
        "8e22feef-df4f-4dfc-b9a3-23dabcaa8223",
    } if case == "one-floor" else set()
    for identifier in missing_doors:
        opening, = [opening for floor in composition["floors"] for opening in floor["openings"]
                    if opening["id"] == identifier]
        assert opening["width_mm"] == 900 and opening["opening_type"] == "door"
        assert opening["room_id"] != opening["connects_to_room_id"]
        source = [entity for entity in floor_document.modelspace()
                  if f"opening_id={identifier}" in tags(entity)]
        detail = [entity for entity in sanitary_document.modelspace()
                  if f"opening_id={identifier}" in tags(entity) and "cad_sheet_id=P-702" in tags(entity)]
        assert Counter(entity.dxftype() for entity in source) == {"LINE": 2, "ARC": 1}
        assert Counter(entity.dxftype() for entity in detail) == {"LINE": 1}
        expected_failures.add(f"P-SANITARY.dxf:P-702:connected_opening:{identifier}")
    assert truth["verdict"] == "FAIL"
    expected_failures |= assert_archived_foundation_defects(raw, truth)
    expected_failures |= assert_archived_wet_context_defects(raw, truth)
    failed = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    frontage = "A-ARCH.dxf:site_frontage_compass"
    assert failed[frontage]["evidence"]["issues"] == ["road 0-1: frontage/FRONT differ 180.000000 deg"]
    expected_failures.add(frontage)
    assert set(failed) == expected_failures, truth["errors"]
    facade = [row for row in truth["checks"]
              if any(f":{family}:" in row["check"] for family in FAMILIES)]
    assert len(facade) == 20 and all(row["pass"] for row in facade)
    assert len(truth["errors"]) == len(expected_failures)
    assert path.read_bytes() == raw
