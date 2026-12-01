"""Replay byte-exact real API/native files; no replacement core or fake plot."""

import hashlib
import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pytest

from app.services.generators import cad_rendered_drafting_gate as gate
from app.services.generators.cad_native_scale_proof import build_native_scale_report
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import (
    _PaperSanitaryCallout, _draw_sanitary_paper_callouts, _reflow_sheet_annotations,
)


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_native_owners_20261020.zip"
FIXTURE_SHA = "be6c73a0815333d66315fe13378ef865d1b63cc12edfef6130a6bbb77873152a"


@pytest.fixture(scope="module")
def actual_files():
    data = FIXTURE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == FIXTURE_SHA
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    provenance = json.loads(files["provenance.json"])
    assert provenance["scope"] == "BYTE_EXACT_REAL_API_NATIVE_FIXTURE_NOT_ENGINEERING_APPROVAL"
    assert set(provenance["lineage"]) == {"project_id", "spec_id", "design_run_id", "export_id"}
    assert all(provenance["lineage"].values())
    for name, record in provenance["members"].items():
        assert hashlib.sha256(files[name]).hexdigest() == record["sha256"]
        assert len(files[name]) == record["bytes"]
    return files


def _document(data):
    return ezdxf.read(io.StringIO(data.decode("utf-8", errors="strict")))


def _serialize(document):
    stream = io.StringIO()
    document.write(stream)
    return stream.getvalue().encode("utf-8")


def _dimensions(entities):
    return {gate._xdata_mapping(entity)["dim_id"]: (
        tuple(entity.dxf.defpoint2), tuple(entity.dxf.defpoint3), entity.get_measurement(),
    ) for entity in entities if entity.dxftype() == "DIMENSION"}


def test_actual_architecture_reflow_respects_scale_derived_dimension_ink_clearance(actual_files):
    doc = _document(actual_files["A-ARCH.dxf"])
    viewport = gate._active_viewport(doc.layout("A-201"))
    denominator = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    sheet = next(sheet for file in json.loads(actual_files["manifest.json"])["cad_package_contract"]["discipline_files"]
                 for sheet in file["sheets"] if sheet["sheet_id"] == "A-201")
    assert denominator == float(sheet["viewport_scale"].split(":")[1])
    entities = gate._visible_viewport_entities(doc, viewport)
    before = _dimensions(entities)
    assert "room-2-width" in before and before["room-2-width"][2] == 2700.
    _reflow_sheet_annotations(entities, "floor_plan", clearance_mm=denominator,
                             architectural_room_callouts=[])
    reopened = _document(_serialize(doc))
    entities = gate._visible_viewport_entities(reopened, gate._active_viewport(reopened.layout("A-201")))
    assert _dimensions(entities) == before, "NAT1_SOURCE_DIMENSION_CHANGED"
    walls = [e for e in entities if e.dxf.layer.startswith("A-WALL")]
    grids = [e for e in entities if e.dxftype() == "LINE" and "GRID" in gate._xdata_values(e)]
    conflicts = []
    for dimension in (e for e in entities if e.dxftype() == "DIMENSION"):
        for text in dimension.virtual_entities():
            if text.dxftype() not in {"TEXT", "MTEXT"}:
                continue
            bounds = gate._entity_bounds(text)
            for obstacle in [*walls, *grids]:
                segments = ([(tuple(obstacle.dxf.start)[:2], tuple(obstacle.dxf.end)[:2])]
                            if obstacle.dxftype() == "LINE" else gate._polyline_segments(obstacle)
                            if obstacle.dxftype() == "LWPOLYLINE" else [])
                if any(gate._segment_intersects_expanded_bounds(segment, bounds, denominator)
                       for segment in segments):
                    conflicts.append((gate._xdata_mapping(dimension)["dim_id"],
                                      gate._entity_text(text), obstacle.dxf.handle, bounds))
    assert conflicts == [], f"NAT1_DIMENSION_WALL_GRID_CLEARANCE: {conflicts}"


def _sanitary_replay(files, sheet_id):
    doc = _document(files["P-SANITARY.dxf"])
    layout = doc.layout(sheet_id)
    raw = next(sheet for file in json.loads(files["cad_package_contract.json"])["files"]
               for sheet in file["sheets"] if sheet["sheet_id"] == sheet_id)
    sheet = CadSheetContract(**{**raw, "viewport_policy": CadViewportPolicy(**raw["viewport_policy"])})
    callouts = []
    for text in layout.query("TEXT"):
        tags = gate._xdata_mapping(text)
        if tags.get("callout_label_role") != "name":
            continue
        kind = "fixture" if "fixture_id" in tags else "room"
        callouts.append(_PaperSanitaryCallout(
            kind=kind, source_id=tags.get("fixture_id", tags.get("source_id")),
            display_id=tags["display_id"],
            anchor=(float(tags["source_anchor_x_mm"]), float(tags["source_anchor_y_mm"])),
            fixture_type=tags.get("fixture_type", "room"), route_type="", room_id=tags["room_id"],
            source_status=tags["source_status"], display_name=tags["visible_name"],
        ))
    assert callouts and len({row.source_id for row in callouts}) == len(callouts)
    for entity in list(layout):
        if set(gate._xdata_values(entity)) & {
            "SANITARY_ROOM_CALLOUT", "SANITARY_FIXTURE_CALLOUT", "SANITARY_FIXTURE_LEGEND",
            "SANITARY_PIPE_LEGEND", "SANITARY_PLAN_ROUTE_REFERENCE", "SANITARY_DETAIL_ROUTE_REFERENCE",
        }:
            layout.delete_entity(entity)
    return doc, sheet, tuple(callouts)


@pytest.mark.parametrize("sheet_id", ["P-201", "P-202"])
def test_actual_sanitary_names_fit_declared_printable_paper_without_changing_source(actual_files, sheet_id):
    doc, sheet, callouts = _sanitary_replay(actual_files, sheet_id)
    model_before = [str(e.dxf.all_existing_dxf_attribs()) for e in doc.modelspace()]
    layout = doc.layout(sheet_id)
    viewport = gate._active_viewport(layout)
    ratio = viewport.dxf.view_height / viewport.dxf.height
    _draw_sanitary_paper_callouts(layout, sheet=sheet, callouts=callouts,
                                 viewport=viewport, audit_tag="ACTUAL_SOURCE_OWNER_REPLAY")
    reopened = _document(_serialize(doc))
    paper = reopened.layout(sheet_id)
    view = gate._active_viewport(paper)
    assert view.dxf.view_height / view.dxf.height == ratio
    assert [str(e.dxf.all_existing_dxf_attribs()) for e in doc.modelspace()] == model_before
    labels = [e for e in paper.query("TEXT") if gate._xdata_mapping(e).get("callout_label_role")]
    assert len(labels) == 2 * len(callouts)
    expected = {row.source_id: row for row in callouts}
    for label in labels:
        tags = gate._xdata_mapping(label)
        source = expected[tags.get("fixture_id", tags.get("source_id"))]
        assert (float(tags["source_anchor_x_mm"]), float(tags["source_anchor_y_mm"])) == source.anchor
        assert label.dxf.text == (source.display_name if tags["callout_label_role"] == "name" else source.display_id)
        assert label.dxf.height == (3. if tags["callout_label_role"] == "name" else 2.5)
        x0, y0, x1, y1 = gate._entity_bounds(label)
        assert 10. <= x0 <= x1 <= 410. and 65. <= y0 <= y1 <= 287., (
            f"NAT2_PRINTABLE_NAME_EXTENT: {sheet_id} {label.dxf.text!r} {(x0, y0, x1, y1)}")


def _electrical_sheets(files):
    return next(file["sheets"] for file in json.loads(files["manifest.json"])["cad_package_contract"]["discipline_files"]
                if file["file_name"] == "E-ELECTRICAL.dxf")


def test_actual_native_twenty_pages_measure_visible_and_overhead_stairs_separately(actual_files):
    report = build_native_scale_report(actual_files["E-ELECTRICAL.dxf"],
                                       actual_files["E-ELECTRICAL-native.pdf"], _electrical_sheets(actual_files))
    assert len(report["checks"]) == 20
    assert report["verdict"] == "PASS", report["errors"]
    measured = next(row for row in report["model_checks"] if row["sheet_id"] == "E-201-Z02"
                    and row["check"] == "native_model_stair_overhead_projection")
    assert measured["pass"] and measured["tolerance_mm"] == .05
    assert sorted(row["expected_length_mm"] for row in measured["measurements"]) == pytest.approx([20., 20., 44.])
    assert {row["source_handle"] for row in measured["measurements"]} == {"F28", "F2A", "F2B"}
    assert all(row["pass"] and row["endpoint_error_mm"] <= .05 for row in measured["measurements"])


@pytest.mark.parametrize("mutation", ["erase", "translate", "rescale"])
def test_actual_overhead_geometry_corruption_is_not_hidden_by_normal_stair_applicability(actual_files, mutation):
    baseline = build_native_scale_report(actual_files["E-ELECTRICAL.dxf"],
        actual_files["E-ELECTRICAL-native.pdf"], _electrical_sheets(actual_files))
    intact = [row for row in baseline["model_checks"] if row["sheet_id"] == "E-201-Z02"
              and row["check"] == "native_model_stair_overhead_projection"]
    assert len(intact) == 1 and intact[0]["pass"], (
        f"NAT3_NEGATIVE_CONTROL_REQUIRES_VALID_INTACT_BASELINE: {intact}")
    doc = _document(actual_files["E-ELECTRICAL.dxf"])
    stairs = [e for e in doc.modelspace().query("LINE") if e.dxf.layer == "A-STAIR-OVERHEAD-F1-PWRZONE02"]
    assert {e.dxf.handle for e in stairs} == {"F28", "F2A", "F2B"}
    for entity in stairs:
        if mutation == "erase":
            doc.modelspace().delete_entity(entity)
        elif mutation == "translate":
            entity.translate(250., 250., 0.)
        else:
            entity.scale(1.1, 1.1, 1.)
    report = build_native_scale_report(_serialize(doc), actual_files["E-ELECTRICAL-native.pdf"],
                                       _electrical_sheets(actual_files))
    checks = [row for row in report["model_checks"] if row["sheet_id"] == "E-201-Z02"
              and row["check"] == "native_model_stair_overhead_projection"]
    assert len(checks) == 1, f"NAT3_OVERHEAD_INVENTORY_UNMEASURED: {report['errors']}"
    assert not checks[0]["pass"] and report["verdict"] == "FAIL"
    assert any("CAD_NATIVE_MODEL_" in error for error in checks[0]["errors"])
