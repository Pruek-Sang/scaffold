"""Independent coverage checks on an actual generated full-floor RCP package."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators.cad_truth_gate import _verify_rcp_linked_overviews, verify_cad_package_truth
from app.services.generators.cad_rendered_drafting_gate import _active_viewport, _visible_viewport_entities
from tests.helpers.report_rcp_cad import data, markers


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_rcp_full_floor_generated_20261027.zip"
RED_FIXTURE = FIXTURE.with_name("phase28i_rcp_full_floor_truth_red_20261027.zip")


def actual_package(*, retained_red=False):
    body = (RED_FIXTURE if retained_red else FIXTURE).read_bytes()
    expected = ("804ce6e9251d2fb29bdcd7c0bb8a2745ed4891d73669d9a59c6ec86550703ce7" if retained_red
                else "a2c601df13d6542387505d281bb0316f7200a1396c6a214b1ab59f8adde5c865")
    assert sha256(body).hexdigest() == expected
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        model = json.loads(archive.read("proofs/drawing_set_model.json"))
        package_contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        contract = next(row for row in package_contract["files"] if row["discipline"] == "electrical")
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
    return body, document, model["composition"], contract


def test_actual_generated_full_floor_package_has_complete_independent_truth():
    body, document, composition, contract = actual_package()
    checks, errors = [], []
    _verify_rcp_linked_overviews(document=document, file_name="E-ELECTRICAL.dxf", composition=composition,
                                 contract=contract, checks=checks, errors=errors)
    assert checks and not errors, errors
    assert all(row["pass"] for row in checks)
    truth = verify_cad_package_truth(body)
    assert truth["verdict"] == "PASS", truth["errors"]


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
    symbol = next(entity for entity in document.modelspace() if entity.dxftype() == "CIRCLE"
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
