"""Independent coverage checks on an actual generated full-floor RCP package."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest
from tests.helpers.archived_sanitary_defects import (
    archived_wet_wall_context_gaps, assert_archived_sanitary_defects, assert_archived_wet_context_defects,
)
from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.cad_truth_gate import _verify_rcp_linked_overviews, verify_cad_package_truth
from app.services.generators.cad_rendered_drafting_gate import _active_viewport, _visible_viewport_entities
from tests.helpers.report_rcp_cad import data, markers


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_rcp_full_floor_canonical_generated_20261028.zip"
LEGACY_FIXTURE = FIXTURE.with_name("phase28i_rcp_full_floor_generated_20261027.zip")
RED_FIXTURE = FIXTURE.with_name("phase28i_rcp_full_floor_truth_red_20261027.zip")


def actual_package(*, retained_red=False):
    body = (RED_FIXTURE if retained_red else FIXTURE).read_bytes()
    expected = ("804ce6e9251d2fb29bdcd7c0bb8a2745ed4891d73669d9a59c6ec86550703ce7" if retained_red
                else "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af")
    assert sha256(body).hexdigest() == expected
    if not retained_red:
        # Standalone geometry checks need the same verified font preflight as
        # the public full-package reader, not a producer's lingering font cache.
        verify_cad_font_package(body)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        model = json.loads(archive.read("proofs/drawing_set_model.json"))
        package_contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        contract = next(row for row in package_contract["files"] if row["discipline"] == "electrical")
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
    return body, document, model["composition"], contract


def test_canonical_generated_package_preserves_real_legacy_source_and_calculation_truth():
    assert sha256(LEGACY_FIXTURE.read_bytes()).hexdigest() == "a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865"
    with zipfile.ZipFile(LEGACY_FIXTURE) as legacy, zipfile.ZipFile(FIXTURE) as current:
        for name in ('proofs/drawing_set_model.json', 'proofs/calculation_truth_audit.json',
                     'proofs/electrical_topology_model.json', 'proofs/panel_schedule_model.json'):
            assert json.loads(legacy.read(name)) == json.loads(current.read(name)), name
        assert 'fonts/cad-font-profile.json' not in legacy.namelist()
        assert json.loads(current.read('proofs/cad_package_contract.json'))['schema'] == 'scaffold.cad_package_contract/2'


def test_archived_reader_names_the_actual_final_frame_wall_omission():
    body, _document, _composition, _contract = actual_package()
    truth = verify_cad_package_truth(body)
    diagnosed = assert_archived_sanitary_defects(body, truth,
        expected_sheets=set("P-000 P-201 P-211 P-212 P-202 P-213 P-401 P-601 P-602 P-602-02 P-701 P-702 P-703".split()),
        expected_openings=(("P-702", "c95464ed-5b0b-4a17-9ca6-218ccd5df00e"),
                           ("P-703", "a997ffe5-e030-4ed8-be53-fef22fea1fc4")))
    assert "P-SANITARY.dxf:P-702:detail_wcs_coordinate_parity" in diagnosed, (
        "ARCHIVED_READER_OMITS_INDEPENDENT_FINAL_FRAME_WALL_DEFECT", diagnosed)


@pytest.mark.parametrize("filename,digest,length,bounds,wall_id,room_id", [
    ("phase28i_floor_plate_api_one_floor_20261106.zip",
     "bfcf4b1ee1bc7731e3bef625d916b7c074de210afa5740f0f491562d4bfec350", 150., (3800., 6875., 3950., 6875.),
     "fbc445da-e4a2-498d-a7c3-1b56f9f67574", "44a99766-ee05-4b5e-aff0-dc89cdc1d428"),
    ("phase28i_rcp_full_floor_canonical_generated_20261028.zip",
     "fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af", 2000., (1872., 6900., 3872., 6900.),
     "29e25311-438d-45f4-84ac-3db1c9040b3a", "6c2715a0-8393-4780-93cd-ee7852da18a2"),
])
def test_archived_context_gap_has_exact_geometry_and_source_restoration_control(
    filename, digest, length, bounds, wall_id, room_id, tmp_path,
):
    path = FIXTURE.with_name(filename)
    original = path.read_bytes()
    assert sha256(original).hexdigest() == digest
    truth = verify_cad_package_truth(original)
    gap, = archived_wet_wall_context_gaps(original)
    assert gap["sheet_id"] == "P-702" and gap["parent_sheet_id"] == "P-201"
    assert (gap["wall_id"], gap["room_id"]) == (wall_id, room_id)
    assert gap["scale"] == 25. and gap["missing_length_mm"] == pytest.approx(length, abs=1e-4)
    assert gap["missing_bounds_mm"] == pytest.approx(bounds, abs=1e-4)
    key = "P-SANITARY.dxf:P-702:detail_wcs_coordinate_parity"
    assert assert_archived_wet_context_defects(original, truth) == {key}
    with zipfile.ZipFile(io.BytesIO(original)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    document = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8-sig")))
    layer = next(entity.dxf.layer for entity in document.modelspace()
                 if data(entity).get("cad_sheet_id") == gap["sheet_id"]
                 and data(entity).get("source_layer") == "A-WALL")
    assert len(gap["source_handles"]) == 1
    for handle in gap["source_handles"]:
        source = document.entitydb[handle]
        assert source.dxftype() == "LINE" and data(source)["cad_sheet_id"] == gap["parent_sheet_id"]
        restored = source.copy()
        restored.dxf.layer = layer
        restored.set_xdata("SCAFFOLD", [(tag.code, f"cad_sheet_id={gap['sheet_id']}"
            if tag.code == 1000 and str(tag.value).startswith("cad_sheet_id=") else tag.value)
            for tag in restored.get_xdata("SCAFFOLD")])
        document.modelspace().add_entity(restored)
    output = io.StringIO()
    document.write(output)
    bundle["P-SANITARY.dxf"] = output.getvalue().encode("utf-8")
    manifest = json.loads(bundle["manifest.json"])
    file, = [row for row in manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "P-SANITARY.dxf"]
    file["sha256"] = sha256(bundle["P-SANITARY.dxf"]).hexdigest()
    bundle["manifest.json"] = json.dumps(manifest).encode("utf-8")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in bundle.items():
            archive.writestr(name, body)
    control = stream.getvalue()
    (tmp_path / "source-wall-restoration-control-not-delivery.zip").write_bytes(control)
    assert archived_wet_wall_context_gaps(control) == []
    recomputed = verify_cad_package_truth(control)
    assert recomputed["verdict"] == "FAIL"
    assert assert_archived_wet_context_defects(control, recomputed) == set()
    with zipfile.ZipFile(io.BytesIO(original)) as before, zipfile.ZipFile(io.BytesIO(control)) as after:
        for name in ("proofs/drawing_set_model.json", "proofs/calculation_truth_audit.json", "proofs/standards_report.json"):
            assert before.read(name) == after.read(name)
    assert path.read_bytes() == original


def test_historical_full_floor_package_retains_rcp_but_exposes_missing_facades():
    body, document, composition, contract = actual_package()
    checks, errors = [], []
    _verify_rcp_linked_overviews(document=document, file_name="E-ELECTRICAL.dxf", composition=composition,
                                 contract=contract, checks=checks, errors=errors)
    assert checks and not errors, errors
    assert all(row["pass"] for row in checks)
    truth = verify_cad_package_truth(body)
    # This retained ZIP predates source-depth facade selection. Current normal
    # generation of its exact source is checked in test_phase28i_rcp_stair_coverage.
    assert truth["verdict"] == "FAIL"
    failed = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    sanitary_failures = assert_archived_sanitary_defects(body, truth,
        expected_sheets=set("P-000 P-201 P-211 P-212 P-202 P-213 P-401 P-601 P-602 P-602-02 P-701 P-702 P-703".split()),
        expected_openings=(("P-702", "c95464ed-5b0b-4a17-9ca6-218ccd5df00e"),
                           ("P-703", "a997ffe5-e030-4ed8-be53-fef22fea1fc4")))
    facade_failures = {
        f"A-ARCH.dxf:{kind}:{direction}"
        for direction in ("SOUTH", "NORTH", "WEST", "EAST")
        for kind in ("elevation_opening_projection", "elevation_joinery", "elevation_dimensions")
    } - {"A-ARCH.dxf:elevation_joinery:SOUTH"}
    foundation_failures = assert_archived_foundation_defects(body, truth)
    frontage = "A-ARCH.dxf:site_frontage_compass"
    assert failed[frontage]["evidence"]["issues"] == ["road 0-1: frontage/FRONT differ 180.000000 deg"]
    expected_failures = facade_failures | sanitary_failures | foundation_failures | {frontage}
    assert set(failed) == expected_failures, truth["errors"]
    assert len(truth["errors"]) == len(expected_failures)
    south, = [row for row in truth["checks"] if row["check"] == "A-ARCH.dxf:elevation_joinery:SOUTH"]
    assert south["pass"] and south["evidence"]["issues"] == south["evidence"]["source_profile_gaps"] == []
    assert south["evidence"]["expected_primitives"] == south["evidence"]["actual_primitives"] == 9
    assert south["evidence"]["source_unframed_openings"] == ["0ff58bab-aef8-54e2-9db0-93e549bf4409"]
    for direction, counts in {
        "SOUTH": (2, 1, 7, 2), "NORTH": (1, 0, 5, 2),
        "WEST": (6, 2, 8, 3), "EAST": (5, 1, 8, 2),
    }.items():
        evidence = failed[f"A-ARCH.dxf:elevation_opening_projection:{direction}"]["evidence"]
        assert tuple(evidence[key] for key in (
            "expected_openings", "actual_openings", "expected_walls", "actual_walls")) == counts
        assert any("missing actual source-visible contour" in issue for issue in evidence["issues"])
        dimensions = failed[f"A-ARCH.dxf:elevation_dimensions:{direction}"]["evidence"]
        assert (dimensions["expected"], dimensions["actual"]) == (3, 0)
        assert len(dimensions["issues"]) == 1
        assert all(f"elevation-{direction}-{suffix}" in dimensions["issues"][0]
                   for suffix in ("wall-span", "wall-height", "ffl-"))
        assert "unexpected=[], duplicate=0" in dimensions["issues"][0]


def test_actual_full_floor_rcp_has_no_plotted_foreign_projection():
    _, document, _, contract = actual_package()
    linked = next(row for row in contract["sheets"] if row["rcp_annotation_mode"] == "linked_overview")
    for sheet_id in (linked["sheet_id"], *linked["rcp_detail_sheet_ids"]):
        visible = _visible_viewport_entities(document, _active_viewport(document.layout(sheet_id)))
        foreign = [(e.dxftype(), e.dxf.layer, data(e).get("cad_sheet_id")) for e in visible
                   if markers(e) & {"RCP_LIGHT", "RCP_SWITCH", "RCP_DEVICE_LEADER"}
                   and data(e).get("cad_sheet_id") != sheet_id]
        assert not foreign, (sheet_id, foreign)


def test_retained_actual_red_package_still_exposes_foreign_projection():
    body, document, composition, contract = actual_package(retained_red=True)
    checks, errors = [], []
    _verify_rcp_linked_overviews(document=document, file_name="E-ELECTRICAL.dxf", composition=composition,
                                 contract=contract, checks=checks, errors=errors)
    assert errors and any("CAD_CALLOUT_TARGET_MISMATCH" in error for error in errors), errors
    assert verify_cad_package_truth(body)["verdict"] == "FAIL"


@pytest.mark.parametrize("mutation", ["missing_link", "duplicate_link", "wrong_mode", "wrong_model", "crop",
                                     "floor", "policy", "missing_scope", "actual_scale", "missing_stair",
                                     "duplicate_stair", "foreign_duplicate", "missing_name", "wrong_reference",
                                     "missing_room", "duplicate_room", "overview_mode"])
def test_actual_full_floor_rcp_reader_rejects_missing_or_ambiguous_device_and_room_coverage(mutation):
    _, document, composition, original = actual_package()
    contract = deepcopy(original)
    overview = next(row for row in contract["sheets"] if row["rcp_annotation_mode"] == "linked_overview")
    detail = next(row for row in contract["sheets"] if row["sheet_id"] in overview["rcp_detail_sheet_ids"])
    detail_id = detail["sheet_id"]
    stair_device = next(row for row in composition["devices"] if row.get("floor_number") == detail["floor_number"]
                        and row.get("device_type") == "light" and not row.get("room_id"))
    identity = str(stair_device["id"])
    symbol = next(entity for entity in document.modelspace() if entity.dxftype() in {"CIRCLE", "INSERT"}
                  and data(entity).get("cad_sheet_id") == detail_id and data(entity).get("device_id") == identity
                  and "RCP_LIGHT" in markers(entity))
    layout = document.layout(detail_id)
    if mutation == "missing_link":
        overview["rcp_detail_sheet_ids"] = []
    elif mutation == "duplicate_link":
        overview["rcp_detail_sheet_ids"].append(detail_id)
    elif mutation == "wrong_mode":
        detail["rcp_annotation_mode"] = "full"
    elif mutation == "wrong_model":
        detail["model_kind"] = "power_plan"
    elif mutation == "crop":
        detail["viewport_crop_bounds_mm"] = [0, 0, 1000, 1000]
    elif mutation == "floor":
        detail["floor_number"] += 1
    elif mutation == "policy":
        detail["viewport_policy"]["oversize_fallback"] = "fail_closed"
    elif mutation == "missing_scope":
        del detail["viewport_crop_bounds_mm"]
    elif mutation == "actual_scale":
        viewport = next(v for v in layout.query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
        viewport.dxf.view_height *= 1.1
    elif mutation == "missing_stair":
        document.modelspace().delete_entity(symbol)
    elif mutation == "duplicate_stair":
        document.modelspace().add_entity(symbol.copy())
    elif mutation == "foreign_duplicate":
        duplicate = symbol.copy()
        duplicate.set_xdata("SCAFFOLD", [(tag.code, "cad_sheet_id=FOREIGN" if tag.code == 1000
                                          and str(tag.value).startswith("cad_sheet_id=") else tag.value)
                                         for tag in duplicate.get_xdata("SCAFFOLD")])
        document.modelspace().add_entity(duplicate)
    elif mutation in {"missing_name", "wrong_reference"}:
        field = "name" if mutation == "missing_name" else "reference"
        label = next(e for e in layout.query("TEXT") if "RCP_DEVICE_CALLOUT" in markers(e)
                     and data(e).get("device_id") == identity and data(e).get("device_label_field") == field)
        if mutation == "missing_name":
            layout.delete_entity(label)
        else:
            label.dxf.text = "WRONG-CIRCUIT"
    elif mutation in {"missing_room", "duplicate_room"}:
        room = next(e for e in document.modelspace() if e.dxftype() == "LWPOLYLINE" and "RCP_ROOM" in markers(e)
                    and data(e).get("cad_sheet_id") == detail_id)
        if mutation == "missing_room":
            document.modelspace().delete_entity(room)
        else:
            document.modelspace().add_entity(room.copy())
    elif mutation == "overview_mode":
        overview["rcp_annotation_mode"] = "full_detail"
    checks, errors = [], []
    _verify_rcp_linked_overviews(document=document, file_name="E-ELECTRICAL.dxf", composition=composition,
                                 contract=contract, checks=checks, errors=errors)
    assert errors and any(not row["pass"] for row in checks), (mutation, checks)
