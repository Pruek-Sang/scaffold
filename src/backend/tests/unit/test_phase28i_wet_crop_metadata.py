"""Actual producer handoff must bind crop metadata to the frame it plots."""
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import ezdxf

from app.services.generators.base import GeneratorInput
from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.discipline_dxf_package import _render_discipline
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator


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
    assert tuple(summary["viewport_crop"]["source_bounds_mm"]) == tuple(original["viewport_crop"]["bounds_mm"])
    assert all(abs(left-right) <= .001 for left, right in zip(actual_crop, summary["viewport_crop"]["bounds_mm"], strict=True))
    originals = {gate._xdata_mapping(row).get("dim_id"): row for row in floor.modelspace().query("DIMENSION")}
    dimensions = [row for row in entities if row.dxftype() == "DIMENSION"]
    assert len(dimensions) == 2
    for dimension in dimensions:
        original_dimension = originals[gate._xdata_mapping(dimension)["dim_id"]]
        assert dimension.get_measurement() == original_dimension.get_measurement()
        assert tuple(dimension.dxf.defpoint2) == tuple(original_dimension.dxf.defpoint2)
        assert tuple(dimension.dxf.defpoint3) == tuple(original_dimension.dxf.defpoint3)
        style = doc.dimstyles.get(dimension.dxf.dimstyle)
        assert style.dxf.dimscale == 25 and style.dxf.dimtxt >= 2.5
