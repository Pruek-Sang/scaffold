"""Actual producer handoff must bind crop metadata to the frame it plots."""
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
from ezdxf import bbox
from ezdxf.math import Matrix44
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.discipline_dxf_package import _render_discipline
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator
from app.services.generators.drawing_conventions import WET_ROOM_CONTEXT_MARGIN_MM


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_wet_crop_metadata_20261027.zip"


def _actual():
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == "5996ec8885bc57d4c3493cc7a276981c6b2b1d79994e4ff1dd0903dbbf34d426"
    with zipfile.ZipFile(io.BytesIO(body)) as outer:
        package, source = outer.read("package.zip"), outer.read("source-input.json")
    assert sha256(package).hexdigest() == "31dcfe7d0524bcdd585a83a3468d87e2a855bc3d3f5dae4b193284734035663b"
    assert sha256(source).hexdigest() == "89dde4d890e193458651fac17a20ac57e30eea8e9348d3797dab1d778d02c98a"
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    payload = json.loads(bundle["proofs/drawing_set_model.json"])
    original_contract = json.loads(bundle["proofs/cad_package_contract.json"])
    raw = json.loads(source)
    for key in ("project_id", "spec_id", "design_run_id"):
        assert str(raw[key]) == str(manifest[key])
    raw["export_id"] = manifest["export_id"]
    file, = [row for row in manifest["cad_package_contract"]["discipline_files"] if row["discipline"] == "sanitary"]
    summary, = [row for row in file["sheets"] if row["sheet_id"] == "P-702"]
    return bundle, payload, original_contract, GeneratorInput.from_dict(raw), summary


def test_original_metadata_mismatch_still_rejects_context_crop():
    bundle, _payload, _contract, _source, summary = _actual()
    doc = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
    view = gate._active_viewport(doc.layout(summary["sheet_id"]))
    entities = gate._visible_viewport_entities(doc, view)
    assert gate._source_crop_bounds(sheet=summary, viewport=view, entities=entities) is None
    metrics = gate._model_metrics(doc, summary, {})
    assert metrics["viewport_clipped_entity_count"] == 2
    assert all("LINE A-WALL" in row for row in metrics["viewport_clipped_entity_examples"])


def test_actual_wet_component_declares_visible_frame_and_preserves_source_crop():
    bundle, payload, original_contract, source, original = _actual()
    coordinate = original_contract["coordinate_system"]
    contract = build_cad_package_contract(payload, orientation=coordinate["orientation"],
        orientation_source_status=coordinate["source_status"], lineage_override=original_contract["lineage"])
    sanitary, = [row for row in contract.files if row.discipline == "sanitary"]
    sheet, = [row for row in sanitary.sheets if row.sheet_id == original["sheet_id"]]
    floor = ezdxf.read(io.StringIO(bundle["dxf/floor-1.dxf"].decode("utf-8")))
    audit_tag = floor.rootdict["SCAFFOLD_LINEAGE_F1"].tags[0].value
    before = json.dumps(asdict(source), sort_keys=True, default=str)
    contract_before = contract.to_payload()
    artifact = _render_discipline(discipline_contract=replace(sanitary, sheets=(sheet,)),
        package_contract=contract, drawing_set_payload=payload,
        electrical_topology=json.loads(bundle["proofs/electrical_topology_model.json"]),
        source_documents={1: floor}, input_data=source, audit_tag=audit_tag,
        assembler_factory=CompositeAssembler, draw_paper_space=DXFGenerator()._draw_paper_space)
    assert before == json.dumps(asdict(source), sort_keys=True, default=str)
    assert contract.to_payload() == contract_before
    doc = ezdxf.read(io.StringIO(artifact.content.decode("utf-8")))
    summary, = artifact.sheets
    metrics = gate._model_metrics(doc, summary, {})
    assert metrics["viewport_clipped_entity_count"] == 0, metrics["viewport_clipped_entity_examples"]
    view = gate._active_viewport(doc.layout(sheet.sheet_id))
    assert view.dxf.view_height/view.dxf.height == 25.
    entities = gate._visible_viewport_entities(doc, view)
    actual_crop = gate._source_crop_bounds(sheet=summary, viewport=view, entities=entities)
    assert actual_crop is not None
    room, = [row for row in floor.modelspace() if row.dxftype() == "LWPOLYLINE"
             and row.dxf.layer == "A-ROOM" and gate._xdata_mapping(row).get("room_id") == sheet.viewport_crop_source_id]
    room_bounds = bbox.extents([room], fast=False)
    expected = [room_bounds.extmin.x-WET_ROOM_CONTEXT_MARGIN_MM,
                room_bounds.extmin.y-WET_ROOM_CONTEXT_MARGIN_MM,
                room_bounds.extmax.x+WET_ROOM_CONTEXT_MARGIN_MM,
                room_bounds.extmax.y+WET_ROOM_CONTEXT_MARGIN_MM]
    source_floor, = [row for row in payload["composition"]["floors"] if row["floor_number"] == sheet.floor_number]
    connected = [opening for opening in source_floor["openings"] if opening["opening_type"] == "door"
                 and sheet.viewport_crop_source_id in {opening["room_id"], opening.get("connects_to_room_id")}]
    assert len(connected) == 1
    for opening in connected:
        parts = [row for row in floor.modelspace() if row.dxf.layer == "A-DOOR"
                 and row.has_xdata("SCAFFOLD")
                 and any(tag.code == 1000 and tag.value == "OPENING" for tag in row.get_xdata("SCAFFOLD"))
                 and gate._xdata_mapping(row).get("opening_id") == opening["id"]]
        assert sorted(row.dxftype() for row in parts) == ["ARC", "LINE", "LINE"]
        bounds = bbox.extents(parts, fast=False)
        expected = [min(expected[0], bounds.extmin.x), min(expected[1], bounds.extmin.y),
                    max(expected[2], bounds.extmax.x), max(expected[3], bounds.extmax.y)]
    assert expected[0] == 4275.0 and expected[0] < original["viewport_crop"]["bounds_mm"][0]
    world = Matrix44.z_rotate(math.radians(-contract.coordinate_system.building_rotation_deg))
    context = tuple(world.transform((x, y, 0)) for x in (expected[0], expected[2]) for y in (expected[1], expected[3]))
    world_bounds = (min(p.x for p in context), min(p.y for p in context), max(p.x for p in context), max(p.y for p in context))
    assert summary["viewport_crop"]["source_bounds_mm"] == pytest.approx(world_bounds, rel=0, abs=1e-6)
    assert actual_crop == pytest.approx(summary["viewport_crop"]["bounds_mm"], rel=0, abs=.001)

    # The plotted frame can trim unoccupied planning margins. Independently
    # require the actual room outline and all of its source door ink to fit.
    source_door = [part.copy() for part in parts]
    room_outline = room.copy()
    for entity in [room_outline, *source_door]:
        entity.transform(world)
    required_ink = bbox.extents([room_outline, *source_door], fast=False)
    left, bottom, right, top = actual_crop
    assert left - 1e-6 <= required_ink.extmin.x <= required_ink.extmax.x <= right + 1e-6
    assert bottom - 1e-6 <= required_ink.extmin.y <= required_ink.extmax.y <= top + 1e-6
    plotted_door = [row for row in entities if gate._xdata_mapping(row).get("opening_id") == connected[0]["id"]]
    assert sorted(row.dxftype() for row in plotted_door) == ["ARC", "LINE", "LINE"]
    expected_door_bounds = bbox.extents(source_door, fast=False)
    plotted_door_bounds = bbox.extents(plotted_door, fast=False)
    assert tuple(plotted_door_bounds.extmin) == pytest.approx(tuple(expected_door_bounds.extmin), rel=0, abs=1e-6)
    assert tuple(plotted_door_bounds.extmax) == pytest.approx(tuple(expected_door_bounds.extmax), rel=0, abs=1e-6)
    originals = {gate._xdata_mapping(row).get("dim_id"): row for row in floor.modelspace().query("DIMENSION")}
    dimensions = [row for row in entities if row.dxftype() == "DIMENSION"]
    assert len(dimensions) == 2
    for dimension in dimensions:
        original_dimension = originals[gate._xdata_mapping(dimension)["dim_id"]]
        assert dimension.get_measurement() == pytest.approx(original_dimension.get_measurement(), rel=0, abs=1e-7)
        assert tuple(dimension.dxf.defpoint2) == pytest.approx(tuple(world.transform(original_dimension.dxf.defpoint2)), rel=0, abs=1e-6)
        assert tuple(dimension.dxf.defpoint3) == pytest.approx(tuple(world.transform(original_dimension.dxf.defpoint3)), rel=0, abs=1e-6)
        style = doc.dimstyles.get(dimension.dxf.dimstyle)
        assert style.dxf.dimscale == 25 and style.dxf.dimtxt >= 2.5
