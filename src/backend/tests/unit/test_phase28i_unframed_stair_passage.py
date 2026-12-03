"""Actual stair passages are not missing joinery or arbitrary profile exemptions."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.calculators import stair_access
from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import _architecture_contract
from app.services.generators.cad_truth_gate import build_discipline_cad_truth_report, verify_cad_package_truth
from app.services.generators.dxf_generator import DXFGenerator
from app.services.generators.elevation_generator import ElevationGenerator
from app.services.generators.opening_assembly_geometry import opening_facade_detail
from tests.helpers.report_rcp_cad import data, markers


FIXTURES = Path(__file__).parents[1] / "fixtures"
SOURCE = FIXTURES / "phase28i_actual_complete_power_source_20261029.json"
SAVED = FIXTURES / "phase28i_elevation_dimension_native_source_20261105.zip"
SOURCE_SHA = "cc5026434bdf196713df1465374cbf3d735aa74de151d3fffa4dd0bc21ab2a2d"
PACKAGE_SHA = "4cb839e2b024346c2d5ed3e3a5025bd85e76ce0f4b8168d3d155d59468d0b4dc"
PASSAGES = frozenset(("86a3dba8-c965-5f61-9798-746b77e42253", "8a687c05-9b41-5e4a-aad1-4d23ac38929f"))


def actual():
    raw = SOURCE.read_bytes()
    assert sha256(raw).hexdigest() == SOURCE_SHA
    return json.loads(raw)


def openings(source):
    return [opening for floor in source["dxf_composition"]["floors"] for opening in floor["openings"]]


def actual_input():
    source = actual()
    record = json.loads((FIXTURES / "phase28i_actual_complete_power_source_20261029.provenance.json").read_bytes())
    assert record["source_sha256"] == SOURCE_SHA
    with ZipFile(SAVED) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    for key in ("project_id", "spec_id", "design_run_id"):
        assert source[key] == manifest[key]
    assert source["export_id"] is None
    assert record["original_export_id"] == manifest["export_id"]
    source["export_id"] = manifest["export_id"]
    return GeneratorInput.from_dict(source)


def validate(source):
    function = getattr(stair_access, "validate_stair_passage_drawing_sources", None)
    assert callable(function), "MISSING_SOURCE_BOUND_STAIR_PASSAGE_DRAWING_VALIDATOR"
    composition = source["dxf_composition"]
    return function(composition["floors"], composition["stair_shafts"])


def test_actual_open_passages_require_complete_source_and_preserve_pending_review():
    source = actual()
    before = deepcopy(source)
    assert validate(source) == PASSAGES
    assert source == before
    for opening in openings(source):
        if opening["id"] in PASSAGES:
            assert (opening["width_mm"], opening["height_mm"], opening["sill_height_mm"]) == (1000, 2800, 0)
            metadata = opening["properties"]["stair_access"]
            assert metadata["review_status"] == "needs_engineer_review"
            assert metadata["structural_approval"] == "not_provided"


def test_package_section_does_not_require_joinery_on_validated_unframed_passages():
    from math import hypot

    from app.services.generators.architectural_plan_geometry import opening_endpoints, section_wall_projection
    from app.services.generators.base import DXFFloorInput
    from app.services.generators.opening_assembly_geometry import SECTION_ASSEMBLY_GAP

    composition = actual()["dxf_composition"]
    floors = composition["floors"]
    for floor in floors:
        floor["openings"] = [opening for opening in floor["openings"] if opening["id"] in PASSAGES]
    floor = floors[0]
    passage, = floor["openings"]
    host = next(wall for wall in floor["wall_segments"] if wall["id"] == passage["host_wall_segment_id"])
    a, b = opening_endpoints(host, passage)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    mid = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    offset = -dy * 500 / length, dx * 500 / length
    start, end = (mid[0] - offset[0], mid[1] - offset[1]), (mid[0] + offset[0], mid[1] + offset[1])
    composition["section_lines"] = [{"section_id": "A-A", "start_x_mm": start[0], "start_y_mm": start[1],
                                      "end_x_mm": end[0], "end_y_mm": end[1], "view_direction": "looking_east"}]
    projected = section_wall_projection(DXFFloorInput.from_dict(floor), start, end)[1]
    assert any(item.opening_id == passage["id"] and item.cut_bounds is not None for item in projected)
    contract = _architecture_contract(composition, (1, 2))
    section = next(sheet for sheet in contract.sheets if sheet.sheet_id == "A-501")
    assert SECTION_ASSEMBLY_GAP not in section.gap_codes
    assert "ARCH_STAIR_DETAIL_SOURCE_GAP" in section.gap_codes


@pytest.mark.parametrize("identity", sorted(PASSAGES))
@pytest.mark.parametrize("mutation", (
    "missing_metadata", "wrong_subtype", "wrong_type", "wrong_rule", "wrong_schema",
    "hash", "landing", "served_floor", "shaft", "structural_host", "width", "boolean_width",
    "offset", "private_room", "face_profile", "depth_profile", "duplicate_host",
))
def test_actual_passage_cannot_bypass_source_validation(identity, mutation):
    source = actual()
    target = next(row for row in openings(source) if row["id"] == identity)
    properties = target["properties"]
    metadata = properties["stair_access"]
    floor = next(f for f in source["dxf_composition"]["floors"] if f["floor_id"] == target["floor_id"])
    host = next(w for w in floor["wall_segments"] if w["id"] == target["host_wall_segment_id"])
    if mutation == "missing_metadata":
        del properties["stair_access"]
    elif mutation == "wrong_subtype":
        target["opening_subtype"] = "unrelated"
    elif mutation == "wrong_type":
        target["opening_type"] = "window"
    elif mutation == "wrong_rule":
        properties["source_rule"] = "unrelated"
    elif mutation == "wrong_schema":
        metadata["schema"] = "unrelated"
    elif mutation == "hash":
        metadata["stair_geometry_sha256"] = "0"*64
    elif mutation == "landing":
        metadata["landing_id"] = "unrelated"
    elif mutation == "served_floor":
        metadata["served_floor_id"] = "unrelated"
    elif mutation == "shaft":
        metadata["stair_shaft_id"] = "unrelated"
    elif mutation == "structural_host":
        host["is_structural"] = True
    elif mutation == "width":
        target["width_mm"] += 1
    elif mutation == "boolean_width":
        target["width_mm"] = True
    elif mutation == "offset":
        target["position_along_wall_mm"] += 10
    elif mutation == "private_room":
        next(r for r in floor["rooms"] if r["id"] == target["room_id"])["room_type"] = "bedroom"
    elif mutation in {"face_profile", "depth_profile"}:
        properties["assembly_profile" if mutation == "face_profile" else "section_assembly_profile"] = {"foreign": True}
    else:
        floor["wall_segments"].append(deepcopy(host))
    function = getattr(stair_access, "validate_stair_passage_drawing_sources", None)
    assert callable(function), "MISSING_SOURCE_BOUND_STAIR_PASSAGE_DRAWING_VALIDATOR"
    before = deepcopy(source)
    with pytest.raises(ValueError, match="STAIR_ACCESS_SOURCE") as error:
        function(source["dxf_composition"]["floors"], source["dxf_composition"]["stair_shafts"])
    assert identity in str(error.value)
    assert source == before


def test_unknown_profile_none_does_not_become_an_unframed_passage():
    source = actual()
    identity = sorted(PASSAGES)[0]
    target = next(row for row in openings(source) if row["id"] == identity)
    for key in ("stair_access", "source_rule"):
        del target["properties"][key]
    target["opening_subtype"] = "unclassified"
    assert validate(source) == PASSAGES-{identity}
    assert opening_facade_detail(target, (0, 0, 1000, 2800)) is None


@pytest.mark.parametrize("invalid_id", (None, False, "", "not-a-uuid"))
def test_explicit_passage_without_valid_source_identity_is_rejected(invalid_id):
    source = actual()
    target = next(row for row in openings(source) if row["id"] == sorted(PASSAGES)[0])
    target["id"] = invalid_id
    before = deepcopy(source)
    with pytest.raises(ValueError, match="STAIR_ACCESS_SOURCE"):
        validate(source)
    assert source == before


@pytest.mark.parametrize("mutation", ("missing", "corrupt", "mismatched"))
def test_real_door_window_profile_contract_is_not_waived(mutation):
    opening = next(row for row in openings(actual()) if row.get("properties", {}).get("assembly_profile"))
    before = deepcopy(opening)
    bounds = (0, 0, opening["width_mm"], opening["height_mm"])
    assert opening_facade_detail(opening, bounds) is not None
    if mutation == "missing":
        del opening["properties"]["assembly_profile"]
        assert opening_facade_detail(opening, bounds) is None
    else:
        if mutation == "corrupt":
            opening["properties"]["assembly_profile"]["checksum"] = "0"*64
        else:
            opening["opening_type"] = "door" if opening["opening_type"] == "window" else "window"
        with pytest.raises(ValueError):
            opening_facade_detail(opening, bounds)
    assert SOURCE_SHA == sha256(SOURCE.read_bytes()).hexdigest()
    assert before["id"] == opening["id"]


def test_saved_actual_reader_identifies_false_unframed_gap_without_rewriting_capture():
    content = SAVED.read_bytes()
    assert sha256(content).hexdigest() == PACKAGE_SHA
    result = verify_cad_package_truth(content)
    row, = [r for r in result["checks"] if r["check"] == "A-ARCH.dxf:elevation_joinery:SOUTH"]
    assert row["evidence"]["source_profile_gaps"] == []
    assert row["evidence"]["source_unframed_openings"] == ["86a3dba8-c965-5f61-9798-746b77e42253"]
    assert row["pass"] is False, "The saved false missing-frame note must not be certified"
    assert "false opening assembly gap" in ";".join(row["evidence"]["issues"])
    assert sha256(SAVED.read_bytes()).hexdigest() == PACKAGE_SHA


@pytest.mark.parametrize("marker", ("ELEVATION_FRAME_INNER", "ELEVATION_PANE", "ELEVATION_LEAF",
                                   "ELEVATION_GLAZING", "ELEVATION_RECESS_TONE"))
def test_independent_reader_rejects_invented_joinery_on_actual_open_passage(marker):
    with ZipFile(SAVED) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    document = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
    aperture, = [e for e in document.modelspace() if "ELEVATION_OPENING" in markers(e)
                  and data(e).get("direction") == "SOUTH" and data(e).get("opening_id") in PASSAGES]
    points = list(aperture.get_points("xy"))
    if marker == "ELEVATION_GLAZING":
        entity = document.modelspace().add_line(points[0], points[2], dxfattribs={"layer": "A-OPEN-GLAZ"})
    elif marker == "ELEVATION_RECESS_TONE":
        entity = document.modelspace().add_hatch(dxfattribs={"layer": "A-OPEN-TONE"})
        entity.set_solid_fill()
        entity.paths.add_polyline_path(points, is_closed=True)
    else:
        entity = document.modelspace().add_lwpolyline(points, close=True, dxfattribs={"layer": "A-OPEN-FRAME"})
    entity.set_xdata("SCAFFOLD", [(tag.code, marker if tag.value == "ELEVATION_OPENING" else tag.value)
                                  for tag in aperture.get_xdata("SCAFFOLD")])
    output = io.StringIO()
    document.write(output)
    result = build_discipline_cad_truth_report(manifest, {**bundle, "A-ARCH.dxf": output.getvalue().encode()})
    row, = [r for r in result["checks"] if r["check"] == "A-ARCH.dxf:elevation_joinery:SOUTH"]
    assert row["pass"] is False
    assert any(data(aperture)["opening_id"] in issue and "invented joinery" in issue
               for issue in row["evidence"]["issues"])


@pytest.mark.asyncio
async def test_actual_normal_cad_and_pdf_keep_unframed_apertures_without_false_joinery(tmp_path):
    source = actual_input()
    before = asdict(source)
    result = await DXFGenerator().generate(source)
    (tmp_path / "unframed-package.zip").write_bytes(result.content)
    pdf = await ElevationGenerator().generate(source)
    (tmp_path / "unframed-elevations.pdf").write_bytes(pdf.content)
    truth = verify_cad_package_truth(result.content)
    assert truth["verdict"] == "PASS", truth["errors"]
    joinery = [row for row in truth["checks"] if ":elevation_joinery:" in row["check"]]
    section, = [r for r in truth["checks"] if r["check"] == "A-ARCH.dxf:section_joinery:B-B"]
    observed = {
        "facade_missing_profiles": {r["check"].rsplit(":", 1)[1]: r["evidence"]["source_profile_gaps"] for r in joinery},
        "section_passage_gaps": sorted(set(section["evidence"]["source_gaps"]) & PASSAGES),
        "pdf_false_frame_gap": "OPENING_ASSEMBLY_MISSING" in pdf.metadata["gaps"],
    }
    assert observed == {"facade_missing_profiles": {d: [] for d in ("SOUTH", "NORTH", "WEST", "EAST")},
                        "section_passage_gaps": [], "pdf_false_frame_gap": False}
    with ZipFile(io.BytesIO(result.content)) as archive, ZipFile(SAVED) as old:
        for member in ("proofs/drawing_set_model.json", "proofs/drawing_set_source_map.json",
                       "proofs/standards_report.json", "proofs/calculation_truth_audit.json"):
            assert archive.read(member) == old.read(member), member
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode()))
    assert len(joinery) == 4 and all(row["pass"] and not row["evidence"]["source_profile_gaps"] for row in joinery), joinery
    south, = [r for r in joinery if r["check"].endswith(":SOUTH")]
    assert south["evidence"]["source_unframed_openings"] == ["86a3dba8-c965-5f61-9798-746b77e42253"]
    assert not [e for e in document.modelspace() if "ELEVATION_DETAIL_GAP" in markers(e)]
    assert {data(e)["opening_id"] for e in document.modelspace() if "ELEVATION_OPENING" in markers(e)
            and data(e).get("opening_id") in PASSAGES} == {"86a3dba8-c965-5f61-9798-746b77e42253"}
    assert section["pass"] and not (set(section["evidence"]["source_gaps"]) & PASSAGES)
    assert section["evidence"]["source_gaps"] == ["2f2f60a0-5164-4e81-8b58-9eb1705f0807"]
    assert "OPENING_ASSEMBLY_MISSING" not in pdf.metadata["gaps"]
    import pymupdf
    with pymupdf.open(stream=pdf.content, filetype="pdf") as pages:
        assert len(pages) == 4 and not pages.is_repaired
        assert all("Opening assembly missing" not in page.get_text() for page in pages)
    assert asdict(source) == before
    assert sha256(SOURCE.read_bytes()).hexdigest() == SOURCE_SHA
