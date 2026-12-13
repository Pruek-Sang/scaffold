"""A shared door belongs in the detail of either connected source room."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import uuid

import ezdxf
from ezdxf import bbox
import pytest
from zipfile import ZipFile

from app.services.generators.cad_package_contract import (
    build_cad_package_contract, usable_cad_viewport_size_mm,
)
from app.services.generators.discipline_dxf_package import _sheet_source_groups
from app.services.generators.drawing_conventions import CAD_VIEWPORT_FIT_PADDING
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from app.services.generators.cad_truth_gate import _verify_connected_wet_openings


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_wet_shared_door_actual_20261106.zip"
SHA = "455df66b808aa84db67dad531e02e7ee36b09e2dc793734faa2478980e7348ce"


def read_source():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == SHA
    with ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        registry = manifest["drawing_set"]
        model_body = archive.read(registry["proofs"]["model"])
        assert sha256(model_body).hexdigest() == registry["proof_hashes"]["model"]
        model = json.loads(model_body)
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
    return raw, manifest, model, contract


def connected_cases():
    _raw, _manifest, model, contract = read_source()
    floors = {row["floor_number"]: row for row in model["composition"]["floors"]}
    sanitary, = [row for row in contract["files"] if row["discipline"] == "sanitary"]
    cases = []
    for sheet in sanitary["sheets"]:
        if sheet["model_kind"] != "wet_room_detail":
            continue
        for opening in floors[sheet["floor_number"]]["openings"]:
            if (opening["opening_type"] == "door" and sheet["viewport_crop_source_id"] in
                    {opening["room_id"], opening.get("connects_to_room_id")}):
                cases.append((sheet["sheet_id"], sheet["floor_number"], opening["id"]))
    assert cases and len(cases) == len(set(cases))
    return tuple(cases)


CASES = connected_cases()


def tags(entity):
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in str(tag.value)) if entity.has_xdata("SCAFFOLD") else {}


def parts(document, opening_id, sheet_id=None):
    return [entity for entity in document.modelspace() if tags(entity).get("opening_id") == opening_id
            and (sheet_id is None or tags(entity).get("cad_sheet_id") == sheet_id)]


@pytest.fixture(scope="module")
def actual_documents():
    raw, manifest, model, contract = read_source()
    with ZipFile(io.BytesIO(raw)) as archive:
        documents = {row["floor_number"]: ezdxf.read(io.StringIO(archive.read(row["dxf_file"]).decode("utf-8-sig")))
                     for row in manifest["floors"]}
        sanitary = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8-sig")))
    return raw, model, contract, documents, sanitary


@pytest.mark.parametrize("sheet_id,floor_number,opening_id", CASES,
                         ids=[f"{row[0]}-{row[2][:8]}" for row in CASES])
def test_current_source_group_preserves_actual_connected_opening_assembly(
    actual_documents, sheet_id, floor_number, opening_id,
):
    raw, model, contract, documents, sanitary = actual_documents
    before = deepcopy(model)
    floor, = [row for row in model["composition"]["floors"] if row["floor_number"] == floor_number]
    source, = [row for row in floor["openings"] if row["id"] == opening_id]
    original = parts(documents[floor_number], opening_id)
    expected = Counter(entity.dxftype() for entity in original)
    assert expected == {"LINE": 2, "ARC": 1}, (sheet_id, opening_id, expected)
    arc, = [entity for entity in original if entity.dxftype() == "ARC"]
    assert arc.dxf.radius == pytest.approx(source["width_mm"], abs=1e-6)
    overview = parts(sanitary, opening_id, f"P-{200+floor_number}")
    assert Counter(entity.dxftype() for entity in overview) == expected
    coordinate = contract["coordinate_system"]
    package = build_cad_package_contract(model, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"], lineage_override=contract["lineage"])
    file, = [row for row in package.files if row.discipline == "sanitary"]
    sheet, = [row for row in file.sheets if row.sheet_id == sheet_id]
    group, = _sheet_source_groups(sheet, "sanitary", documents, model)
    detail = [entity for entity in group.entities if tags(entity).get("opening_id") == opening_id]
    actual = Counter(entity.dxftype() for entity in detail)
    assert actual == expected, (
        f"BC10_CONNECTED_OPENING_PARTS:{sheet_id}:{opening_id}:"
        f"room={source['room_id']}:connects_to={source.get('connects_to_room_id')}:"
        f"expected={dict(expected)}:actual={dict(actual)}"
    )
    measured = bbox.extents(original, fast=False)
    assert group.viewport_bounds is not None
    left, bottom, right, top = group.viewport_bounds
    assert left <= measured.extmin.x and bottom <= measured.extmin.y
    assert right >= measured.extmax.x and top >= measured.extmax.y
    sizes = sorted((right-left, top-bottom))
    paper = sorted(usable_cad_viewport_size_mm(sheet.viewport_policy))
    assert all(size*CAD_VIEWPORT_FIT_PADDING <= dimension*25
               for size, dimension in zip(sizes, paper, strict=True)), (sheet_id, sizes, paper)
    assert model == before and FIXTURE.read_bytes() == raw


def test_archived_original_retains_exact_missing_connected_parts(actual_documents):
    raw, _model, _contract, documents, sanitary = actual_documents
    missing = set()
    for sheet_id, floor_number, opening_id in CASES:
        expected = Counter(entity.dxftype() for entity in parts(documents[floor_number], opening_id))
        actual = Counter(entity.dxftype() for entity in parts(sanitary, opening_id, sheet_id))
        if actual != expected:
            assert actual == {"LINE": 1} and expected == {"LINE": 2, "ARC": 1}
            missing.add((sheet_id, opening_id))
    assert missing == {
        ("P-701", "63cb5b21-1cd1-4b0c-9f80-292ff92c943a"),
        ("P-701", "f3b15008-54ad-4cc5-a5c9-37aac79e69ed"),
        ("P-702", "2513de36-524d-493f-8793-9a09c03d1533"),
    }
    assert FIXTURE.read_bytes() == raw


def test_current_truth_reader_rejects_incomplete_actual_shared_doors(actual_documents):
    from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects
    raw, _model, contract, _documents, _sanitary = actual_documents
    truth = verify_cad_package_truth(raw)
    expected = {
        "P-SANITARY.dxf:P-701:connected_opening:63cb5b21-1cd1-4b0c-9f80-292ff92c943a",
        "P-SANITARY.dxf:P-701:connected_opening:f3b15008-54ad-4cc5-a5c9-37aac79e69ed",
        "P-SANITARY.dxf:P-702:connected_opening:2513de36-524d-493f-8793-9a09c03d1533",
    }
    assert truth["verdict"] == "FAIL", "BC10_FALSE_COMPLETE_CONNECTED_OPENINGS_ACCEPTED"
    expected |= assert_archived_foundation_defects(raw, truth)
    failures = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    frontage = "A-ARCH.dxf:site_frontage_compass"
    assert failures[frontage]["evidence"]["issues"] == ["road 0-1: frontage/FRONT differ 180.000000 deg"]
    # These four archived sheets show the raw codes. Verify both the immutable
    # paper-space text and the current human-readable expectation independently.
    notes = (
        ("A-ARCH.dxf", ("A-201", "A-202"), "ARCH_STAIR_DETAIL_SOURCE_GAP"),
        ("E-ELECTRICAL.dxf", ("E-101", "E-102"), "CEILING_FINISH_SOURCE_GAP"),
    )
    with ZipFile(io.BytesIO(raw)) as archive:
        for filename, sheets, code in notes:
            doc = ezdxf.read(io.StringIO(archive.read(filename).decode("utf-8-sig")))
            for sheet_id in sheets:
                source, = [
                    sheet for drawing in contract["files"] for sheet in drawing["sheets"]
                    if sheet["sheet_id"] == sheet_id
                ]
                assert source["gap_codes"] == [code]
                layout = doc.layout(sheet_id)
                text = [e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()
                        for e in layout.query("TEXT MTEXT")]
                text.extend(a.dxf.text for block in layout.query("INSERT") for a in block.attribs)
                assert [line for line in text if "GAPS:" in line] == ["GAPS: " + code]
                check = f"{filename}:{sheet_id}:visible_source_gaps"
                assert failures[check]["evidence"] == {"expected_gap_note": "GAPS: " + code.replace("_", " ")}
                expected.add(check)
    assert set(failures) == expected | {frontage}, truth["errors"]
    assert FIXTURE.read_bytes() == raw


@pytest.fixture(scope="module")
def current_sanitary_artifact(actual_documents, tmp_path_factory):
    from app.services.document_quality_contracts import contract_payload_for_document
    from app.services.house_source_ledger import bind_export_to_house_manifest
    from app.services.generators.base import GeneratorInput
    from app.services.generators.discipline_dxf_package import _render_discipline
    from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
    from app.services.generators.drawing_conventions import build_audit_tag
    from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation

    raw, model, old_contract, documents, _sanitary = actual_documents
    source_path = FIXTURE.with_name("phase28i_floor_plate_actual_generator_input_20261106.json")
    body = source_path.read_bytes()
    assert sha256(body).hexdigest() == "ea95ac3657fe1c3751ea5f5d9e0f23b98598ac39f792dc4a0a413ba2e976c9df"
    source = GeneratorInput.from_dict(json.loads(body))
    original = deepcopy(source)
    export_id = uuid.UUID(old_contract["lineage"]["export_id"])
    prepared = replace(source, export_id=export_id,
        document_contract=contract_payload_for_document("FLR-PLAN-DXF"),
        house_manifest=bind_export_to_house_manifest(source.house_manifest,
            doc_code="FLR-PLAN-DXF", export_id=export_id))
    presentation = build_sanitary_schedule_presentation(model)
    coordinate = old_contract["coordinate_system"]
    package = build_cad_package_contract(model, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"], lineage_override=old_contract["lineage"],
        sanitary_presentation=presentation)
    sanitary, = [row for row in package.files if row.discipline == "sanitary"]
    artifact = _render_discipline(discipline_contract=sanitary, package_contract=package,
        drawing_set_payload=model, electrical_topology=None, source_documents=documents,
        input_data=prepared, audit_tag=build_audit_tag(prepared.project_code, prepared.spec_version,
            prepared.design_run_id, prepared.export_id), assembler_factory=CompositeAssembler,
        draw_paper_space=DXFGenerator()._draw_paper_space, sanitary_presentation=presentation)
    output = tmp_path_factory.mktemp("actual-sanitary-shared-door")
    (output / artifact.file_name).write_bytes(artifact.content)
    (output / "cad_package_contract.json").write_text(json.dumps(package.to_payload(), indent=2), encoding="utf-8")
    (output / "sanitary-sheets.json").write_text(json.dumps(artifact.sheets, indent=2), encoding="utf-8")
    assert source == original and source_path.read_bytes() == body and FIXTURE.read_bytes() == raw
    return artifact, package


@pytest.mark.parametrize("sheet_id,floor_number,opening_id", CASES,
                         ids=[f"{row[0]}-{row[2][:8]}" for row in CASES])
def test_real_current_sanitary_projection_delivers_all_connected_parts(
    actual_documents, current_sanitary_artifact, sheet_id, floor_number, opening_id,
):
    _raw, _model, _contract, documents, _old = actual_documents
    artifact, _package = current_sanitary_artifact
    document = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
    original = parts(documents[floor_number], opening_id)
    delivered = parts(document, opening_id, sheet_id)
    assert Counter(entity.dxftype() for entity in delivered) == Counter(entity.dxftype() for entity in original)
    from app.services.generators.cad_truth_gate import _sanitary_part_plot_failure

    issues = [_sanitary_part_plot_failure(document, entity, sheet_id) for entity in delivered]
    assert issues == [None]*len(original), (sheet_id, opening_id, issues)


def read_current_opening_truth(document, package, model, rotation=0.0):
    sanitary, = [file for file in package.to_payload()["files"] if file["discipline"] == "sanitary"]
    checks, errors = [], []
    physical_rotation = package.coordinate_system.building_rotation_deg + rotation
    _verify_connected_wet_openings(document=document, file_name="P-SANITARY.dxf",
        composition=model["composition"], contract=sanitary, building_rotation_deg=physical_rotation,
        tolerance_mm=1.0, checks=checks, errors=errors)
    return checks, errors


@pytest.mark.parametrize("rotation", (0.0, 37.0, 90.0, 180.0, 270.0))
def test_source_derived_wcs_controls_preserve_real_opening_geometry(
    actual_documents, current_sanitary_artifact, rotation,
):
    from ezdxf.math import Matrix44
    import math

    _raw, model, _contract, _source_docs, _old = actual_documents
    before = deepcopy(model)
    artifact, package = current_sanitary_artifact
    document = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
    # Display-only transformations of real delivered geometry; not an alternate API project.
    matrix = Matrix44.z_rotate(math.radians(-rotation))
    for entity in document.modelspace():
        entity.transform(matrix)
    for layout in document.layouts:
        for viewport in layout.query("VIEWPORT"):
            if viewport.dxf.id > 1:
                viewport.dxf.view_twist_angle += rotation
    checks, errors = read_current_opening_truth(document, package, model, rotation)
    assert errors == [], (rotation, errors)
    expected = {f"P-SANITARY.dxf:{sheet_id}:connected_opening:{opening_id}"
                for sheet_id, _floor, opening_id in CASES}
    actual = {row["check"] for row in checks if ":connected_opening:" in row["check"]}
    assert expected <= actual
    assert all(row["pass"] for row in checks)
    assert model == before


@pytest.mark.parametrize("mutation", (
    "missing_leaf", "missing_swing", "shift_leaf", "wrong_radius", "long_sweep",
    "hidden_leaf", "viewport_frozen", "clipped_view", "wrong_opening_owner",
))
def test_saved_reopened_source_opening_corruptions_fail_the_exact_instance(
    actual_documents, current_sanitary_artifact, tmp_path, mutation,
):
    _raw, model, _contract, _source_docs, _old = actual_documents
    artifact, package = current_sanitary_artifact
    document = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
    sheet_id, floor_number, opening_id = next(row for row in CASES if row[0] == "P-702")
    selected = parts(document, opening_id, sheet_id)
    arc, = [entity for entity in selected if entity.dxftype() == "ARC"]
    floor, = [row for row in model["composition"]["floors"] if row["floor_number"] == floor_number]
    opening, = [row for row in floor["openings"] if row["id"] == opening_id]
    wall, = [row for row in floor["wall_segments"] if row["id"] == opening["host_wall_segment_id"]]
    dx, dy = wall["end_x_mm"]-wall["start_x_mm"], wall["end_y_mm"]-wall["start_y_mm"]
    leaf, = [entity for entity in selected if entity.dxftype() == "LINE"
             and abs((entity.dxf.end.x-entity.dxf.start.x)*dx
                     +(entity.dxf.end.y-entity.dxf.start.y)*dy) < 1e-6]
    viewport, = [row for row in document.layout(sheet_id).query("VIEWPORT") if row.dxf.id > 1]
    if mutation == "missing_leaf":
        document.modelspace().delete_entity(leaf)
    elif mutation == "missing_swing":
        document.modelspace().delete_entity(arc)
    elif mutation == "shift_leaf":
        leaf.translate(25.0, 0, 0)
    elif mutation == "wrong_radius":
        arc.dxf.radius += 50.0
    elif mutation == "long_sweep":
        arc.dxf.end_angle += 180.0
    elif mutation == "hidden_leaf":
        leaf.dxf.invisible = 1
    elif mutation == "viewport_frozen":
        viewport.frozen_layers = [*viewport.frozen_layers, leaf.dxf.layer]
    elif mutation == "clipped_view":
        viewport.dxf.view_center_point = (100000., 100000.)
    else:
        leaf.set_xdata("SCAFFOLD", [(tag.code, "opening_id=foreign-opening" if tag.code == 1000
            and str(tag.value).startswith("opening_id=") else tag.value) for tag in leaf.get_xdata("SCAFFOLD")])
    saved = tmp_path / "actual-opening-edited.dxf"
    document.saveas(saved)
    reopened = ezdxf.readfile(saved)
    audit = reopened.audit()
    assert not audit.errors and not audit.fixes
    checks, errors = read_current_opening_truth(reopened, package, model)
    target, = [row for row in checks if row["check"] == f"P-SANITARY.dxf:{sheet_id}:connected_opening:{opening_id}"]
    assert target["pass"] is False and target["evidence"]["issues"], (mutation, target, errors)
    assert all(row["pass"] for row in checks if row["check"].startswith("P-SANITARY.dxf:P-703:"))


def test_expanded_source_context_does_not_import_foreign_fixtures(actual_documents):
    raw, model, old_contract, documents, _old = actual_documents
    coordinate = old_contract["coordinate_system"]
    package = build_cad_package_contract(model, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"], lineage_override=old_contract["lineage"])
    sanitary, = [row for row in package.files if row.discipline == "sanitary"]
    for sheet in sanitary.sheets:
        if sheet.model_kind != "wet_room_detail":
            continue
        group, = _sheet_source_groups(sheet, "sanitary", documents, model)
        actual = {tags(entity).get("fixture_id") for entity in group.entities if entity.dxf.layer == "S-FIXT"}
        expected = {row["fixture_id"] for row in model["composition"]["fixtures"]
                    if row["room_id"] == sheet.viewport_crop_source_id and row["floor_number"] == sheet.floor_number}
        assert actual == expected, (sheet.sheet_id, actual, expected)
    assert FIXTURE.read_bytes() == raw
