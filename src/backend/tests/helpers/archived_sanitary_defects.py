"""Verify diagnosed omissions in immutable actual archives, not arbitrary FAIL."""
from collections import Counter
from hashlib import sha256
import io
import json
from zipfile import ZipFile

import ezdxf


CODES = {"SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
         "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}


def data(entity):
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in str(tag.value)) if entity.has_xdata("SCAFFOLD") else {}


def is_plan_opening(entity):
    return entity.has_xdata("SCAFFOLD") and any(
        tag.code == 1000 and tag.value == "OPENING" for tag in entity.get_xdata("SCAFFOLD"))


def assert_archived_sanitary_defects(package, truth, *, expected_sheets, expected_openings):
    """Return only exact, source-demonstrated failed check identities."""
    assert expected_sheets and expected_openings and truth["verdict"] == "FAIL"
    with ZipFile(io.BytesIO(package)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        registry = manifest["drawing_set"]
        model_body = archive.read(registry["proofs"]["model"])
        assert sha256(model_body).hexdigest() == registry["proof_hashes"]["model"]
        composition = json.loads(model_body)["composition"]
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        sanitary, = [row for row in contract["files"] if row["discipline"] == "sanitary"]
        floor_documents = {}
        for floor in manifest["floors"]:
            body = archive.read(floor["dxf_file"])
            assert sha256(body).hexdigest() == floor["sha256"]
            floor_documents[floor["floor_number"]] = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
        body = archive.read("P-SANITARY.dxf")
        delivered, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                      if row["file_name"] == "P-SANITARY.dxf"]
        assert sha256(body).hexdigest() == delivered["sha256"]
        document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    sheets = {row["sheet_id"]: row for row in sanitary["sheets"]}
    assert set(sheets) == set(expected_sheets)
    assert not CODES.intersection(row["code"] for row in sanitary["gaps"])
    failed = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    expected = set()
    for identifier, sheet in sheets.items():
        fixtures = [row for row in composition["fixtures"]
                    if sheet.get("floor_number") is None or row["floor_number"] == sheet["floor_number"]]
        if sheet["model_kind"] == "wet_room_detail":
            fixtures = [row for row in fixtures if row["room_id"] == sheet["viewport_crop_source_id"]]
        assert fixtures and not CODES.intersection(sheet["gap_codes"])
        assert all(row["presentation"].get("host_status") in {None, "needs_engineer_input"}
                   for row in fixtures)
        key = f"P-SANITARY.dxf:{identifier}:fixture_installation_disclosure"
        evidence = failed[key]["evidence"]
        assert set(evidence["missing_gap_codes"]) == set(evidence["missing_blocking_ledger_codes"]) == CODES
        assert evidence["fixture_ids"] == sorted(row.get("fixture_id") or row["id"] for row in fixtures)
        expected.add(key)
    for sheet_id, opening_id in expected_openings:
        sheet = sheets[sheet_id]
        assert sheet["model_kind"] == "wet_room_detail"
        floor, = [row for row in composition["floors"] if row["floor_number"] == sheet["floor_number"]]
        opening, = [row for row in floor["openings"] if row["id"] == opening_id]
        assert opening["opening_type"] == "door" and opening["width_mm"] > 0
        assert sheet["viewport_crop_source_id"] in {opening["room_id"], opening["connects_to_room_id"]}
        source = [row for row in floor_documents[sheet["floor_number"]].modelspace()
                  if row.dxf.layer == "A-DOOR" and is_plan_opening(row) and data(row).get("opening_id") == opening_id]
        actual = [row for row in document.modelspace() if is_plan_opening(row)
                  and data(row).get("opening_id") == opening_id and data(row).get("cad_sheet_id") == sheet_id]
        assert Counter(row.dxftype() for row in source) == {"LINE": 2, "ARC": 1}
        assert Counter(row.dxftype() for row in actual) == {"LINE": 1}
        arc, = [row for row in source if row.dxftype() == "ARC"]
        assert abs(arc.dxf.radius-opening["width_mm"]) < 1e-6
        key = f"P-SANITARY.dxf:{sheet_id}:connected_opening:{opening_id}"
        assert failed[key]["evidence"]["issues"] == [
            "part inventory expected={'LINE': 2, 'ARC': 1}, actual={'LINE': 1}",
            "source leaf geometry missing/duplicate",
        ]
        expected.add(key)
    return expected
