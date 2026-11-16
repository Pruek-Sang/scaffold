"""Verify diagnosed omissions in immutable actual archives, not arbitrary FAIL."""
from collections import Counter
from hashlib import sha256
import io
import json
import math
from zipfile import ZipFile

import ezdxf
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union


CODES = {"SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
         "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}


def data(entity):
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in str(tag.value)) if entity.has_xdata("SCAFFOLD") else {}


def is_plan_opening(entity):
    return entity.has_xdata("SCAFFOLD") and any(
        tag.code == 1000 and tag.value == "OPENING" for tag in entity.get_xdata("SCAFFOLD"))


def archived_wet_wall_context_gaps(package):
    """Measure omitted LINE context independently of the production truth reader."""
    with ZipFile(io.BytesIO(package)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        file, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                 if row["file_name"] == "P-SANITARY.dxf"]
        body = archive.read(file["file_name"])
        assert sha256(body).hexdigest() == file["sha256"]
        document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    parents = {row["floor_number"]: row["sheet_id"] for row in file["sheets"]
               if row["model_kind"] == "sanitary_plan" and row.get("viewport_crop_mode") is None}
    records = []
    for sheet in file["sheets"]:
        if sheet["model_kind"] != "wet_room_detail":
            continue
        identity = sheet["sheet_id"]
        parent = parents[sheet["floor_number"]]
        viewport, = [row for row in document.layout(identity).query("VIEWPORT")
                     if row.dxf.id > 1 and row.dxf.status > 0]
        binding = data(viewport)
        assert binding["viewport_crop_source_id"] == sheet["viewport_crop_source_id"]
        assert binding["viewport_crop_mode"] == "source_wet_room"
        frame = tuple(map(float, binding["viewport_crop_bounds_mm"].split(",")))
        provisional = tuple(map(float, binding["viewport_crop_source_bounds_mm"].split(",")))
        assert len(frame) == len(provisional) == 4 and all(math.isfinite(v) for v in (*frame, *provisional))
        assert frame[0] < frame[2] and frame[1] < frame[3]
        inverse = viewport.get_transformation_matrix()
        inverse.inverse()
        cx, cy = viewport.dxf.center.x, viewport.dxf.center.y
        dx, dy = viewport.dxf.width / 2, viewport.dxf.height / 2
        corners = [inverse.transform((x, y, 0)) for x, y in
                   ((cx-dx, cy-dy), (cx+dx, cy-dy), (cx+dx, cy+dy), (cx-dx, cy+dy))]
        region = box(*frame).intersection(Polygon([(point.x, point.y) for point in corners]))
        assert region.is_valid and region.area > 0
        exposed = region.difference(box(*provisional))
        source, target, handles = {}, {}, {}
        for entity in document.modelspace().query("LINE"):
            tags = data(entity)
            owner = tags.get("cad_sheet_id")
            if tags.get("source_layer") != "A-WALL" or owner not in {parent, identity}:
                continue
            if owner == identity:
                layer = document.layers.get(entity.dxf.layer)
                if (entity.dxf.layer in viewport.frozen_layers or layer.is_off()
                        or layer.is_frozen() or not layer.dxf.get("plot", 1)
                        or entity.dxf.get("invisible", 0)):
                    continue
            key = (tags.get("wall_id"), tags.get("room_id"))
            assert all(key), "ARCHIVED_WALL_CONTEXT_SOURCE_ID_MISSING"
            geometry = LineString([tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]]).intersection(region)
            if geometry.length <= 1e-5:
                continue
            group = source if owner == parent else target
            group.setdefault(key, []).append(geometry)
            if owner == parent:
                handles.setdefault(key, []).append((entity.dxf.handle, geometry))
        assert source, "ARCHIVED_WALL_CONTEXT_PARENT_EMPTY"
        for key, parts in source.items():
            expected = unary_union(parts)
            actual = unary_union(target.get(key, []))
            missing = expected.difference(actual.buffer(1e-6))
            if missing.length <= .01:
                continue
            assert math.isclose(missing.intersection(exposed).length, missing.length,
                                rel_tol=0, abs_tol=1e-5), "ARCHIVED_WALL_GAP_NOT_NEW_FINAL_CONTEXT"
            records.append({"sheet_id": identity, "parent_sheet_id": parent,
                "wall_id": key[0], "room_id": key[1], "missing_length_mm": missing.length,
                "missing_bounds_mm": tuple(missing.bounds), "frame_mm": frame,
                "scale": viewport.dxf.view_height / viewport.dxf.height,
                "source_handles": [handle for handle, geometry in handles[key]
                    if geometry.intersection(missing.buffer(1e-5)).length > .01]})
    return records


def assert_archived_wet_context_defects(package, truth):
    diagnosed = set()
    for gap in archived_wet_wall_context_gaps(package):
        key = f"P-SANITARY.dxf:{gap['sheet_id']}:detail_wcs_coordinate_parity"
        check, = [row for row in truth["checks"] if row["check"] == key]
        evidence = check["evidence"]
        assert check["pass"] is False and evidence["wall_context_matches"] is False
        assert evidence["final_crop_valid"] is True and evidence["final_crop_source"] == "active_viewport_xdata"
        assert tuple(evidence["final_crop_mm"]) == gap["frame_mm"]
        assert evidence["expected_wall_edges"] > evidence["plotted_wall_edges"]
        diagnosed.add(key)
    return diagnosed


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
    return expected | assert_archived_wet_context_defects(package, truth)
