"""Real SLD PDFs: source rows, paper text and actual schematic bus contacts."""
from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pymupdf
import pytest
import pytest_asyncio
from ezdxf import bbox

from app.services.generators.cad_quality import _check_electrical_sld_bytes
from app.services.generators.dxf_architectural_views import draw_electrical_sld_view
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.electrical_sld_presentation import fit_sld_symbols_to_paper
from app.services.generators.electrical_models import build_electrical_models

from tests.helpers.report_panel_cad import recompute_panel_input
from tests.helpers.report_sld_pdf import detail_rows, render_actual_sld, sld_branch_bus_contacts, sld_cap_metrics, spans, verify_sld_values
from tests.helpers.report_solar_sld import normalized, solar_warning_visibility, solar_warnings
from tests.helpers.report_sld_pdf import (embedded_cap_ratios, MM_PER_POINT, expected_sld_summary_notes,
                                         verify_sld_summary_pdf, verify_sld_summary_cad)


@pytest_asyncio.fixture
async def actual_sld(phase_count: int, tmp_path: Path, solar_intent: str | None):
    source = await recompute_panel_input(phase_count, solar_intent=solar_intent)
    document, topology = await render_actual_sld(source, tmp_path)
    yield source, document, topology
    document.close()


@pytest.fixture
def solar_intent() -> str | None:
    return None


def test_actual_sld_contract_reserves_readable_summary_paper():
    from tests.helpers.report_sanitary_cad import retained_sanitary_input
    from app.services.generators.cad_package_contract import _electrical_contract, cad_paper_size_mm
    composition = retained_sanitary_input()["model"]["composition"]
    floors = tuple(sorted(floor["floor_number"] for floor in composition["floors"]))
    contract = _electrical_contract(composition, floors)
    assert contract is not None
    sld, = [sheet for sheet in contract.sheets if sheet.model_kind == "electrical_single_line_diagram"]
    assert sld.scale == "NTS"
    assert cad_paper_size_mm(sld.viewport_policy) == (594., 420.), "SLD_SUMMARY_NINE_SOURCE_FIELDS_NEED_A2_PROFILE"
    from dataclasses import asdict
    from app.services.generators.cad_truth_gate import expected_sheet_paper_contract
    assert expected_sheet_paper_contract(asdict(sld)) == (
        (594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)"), "SLD_A2_SOURCE_PLOT_CONTRACT_NOT_RECOGNIZED"


def test_rendered_sld_a2_uses_declared_nts_with_a_fitted_viewport():
    from dataclasses import asdict
    from tests.helpers.report_sanitary_cad import retained_sanitary_input
    from app.services.generators.cad_package_contract import _electrical_contract
    from app.services.generators.cad_truth_gate import expected_sheet_paper_contract

    composition = retained_sanitary_input()["model"]["composition"]
    contract = _electrical_contract(composition, tuple(sorted(f["floor_number"] for f in composition["floors"])))
    assert contract is not None
    sheet, = [asdict(s) for s in contract.sheets if s.model_kind == "electrical_single_line_diagram"]
    del sheet["scale"]
    sheet.update(display_scale="NTS", requested_scale="NTS", viewport_scale="1:150", viewport_twist_deg=0)
    assert expected_sheet_paper_contract(sheet) == ((594., 420.), "ISO_full_bleed_A2_(594.00_x_420.00_MM)")
    for field, tampered in (("display_scale", "1:150"), ("requested_scale", "1:100"),
                           ("viewport_scale", "1:0"), ("viewport_twist_deg", 90),
                           ("viewport_crop", {"mode": "source_plan_zone"}),
                           ("viewport_crop_mode", "source_plan_zone")):
        assert expected_sheet_paper_contract({**sheet, field: tampered}) is None, field


@pytest.mark.parametrize("mutation", ["physical_scale", "wrong_kind", "crop", "a1", "a0", "scaled_policy", "rotated_policy", "fallback"])
def test_sld_a2_paper_approval_rejects_other_scopes(mutation):
    from dataclasses import asdict
    from tests.helpers.report_sanitary_cad import retained_sanitary_input
    from app.services.generators.cad_package_contract import _electrical_contract
    from app.services.generators.cad_truth_gate import expected_sheet_paper_contract
    composition = retained_sanitary_input()['model']['composition']
    contract = _electrical_contract(composition, tuple(sorted(f['floor_number'] for f in composition['floors'])))
    sheet, = [asdict(s) for s in contract.sheets if s.model_kind == 'electrical_single_line_diagram']
    if mutation == 'physical_scale':
        sheet['scale'] = '1:100'
    elif mutation == 'wrong_kind':
        sheet['model_kind'] = 'floor_plan'
    elif mutation == 'crop':
        sheet['viewport_crop_mode'] = 'source_plan_zone'
    elif mutation in {'a1', 'a0'}:
        sheet['viewport_policy']['paper_format'] = mutation.upper()
    elif mutation == 'scaled_policy':
        sheet['viewport_policy']['preferred_scale'] = 100
    elif mutation == 'rotated_policy':
        sheet['viewport_policy']['allowed_twists_deg'] = (90,)
    else:
        sheet['viewport_policy']['oversize_fallback'] = 'next_standard_scale'
    assert expected_sheet_paper_contract(sheet) is None, mutation


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("field", ["grounding.system", "grounding.earth_bar", "grounding.earth_electrode",
                                  "connected_power_kw", "demand_power_kw"])
async def test_actual_sld_cad_includes_source_grounding_and_real_power(actual_sld, field, tmp_path):
    _source, _pdf, topology = actual_sld
    assembler = CompositeAssembler()
    draw_electrical_sld_view(assembler.msp, topology, offset_x=0., offset_y=0., audit_tag="ACTUAL SLD SUMMARY")
    path = tmp_path / "actual-summary.dxf"
    assembler.doc.saveas(path)
    import ezdxf
    reopened = ezdxf.readfile(path)
    entities = list(reopened.modelspace())
    note, = [e for e in entities if e.dxftype() == "MTEXT"
             and any(tag.value == "E_SLD_NOTE" for tag in e.get_xdata("SCAFFOLD"))]
    body = bbox.extents([e for e in entities if e is not note], fast=False)
    assert bbox.extents([note], fast=False).extmin.y > body.extmax.y, "SLD_RAW_NOTE_OVERLAP"
    text = normalized(" ".join(entity.plain_text() for entity in reopened.modelspace().query("TEXT MTEXT")))
    expected = expected_sld_summary_notes(topology)[field]
    assert normalized(expected) in text, ("SLD_SOURCE_SUMMARY_MISSING_CAD", topology.phase_count, field, expected)


@pytest.mark.parametrize("phase_count", [1, 3])
async def test_actual_sld_pdf_summary_notes_are_complete_and_readable(actual_sld):
    _source, document, topology = actual_sld
    expected = expected_sld_summary_notes(topology)
    for page in document:
        if "SCAFFOLD - SINGLE LINE DIAGRAM" not in page.get_text():
            continue
        ratios = embedded_cap_ratios(document, page)
        # The actual grounding box is the only text in this right/lower region.
        notes = [span for span in spans(page) if span['origin'][0] * MM_PER_POINT > 325
                 and 148 < span['origin'][1] * MM_PER_POINT < 230]
        complete = normalized(" ".join(span['text'] for span in notes))
        for field, message in expected.items():
            assert normalized(message) in complete, ("SLD_SOURCE_SUMMARY_MISSING_PDF", field, message)
        bad = [(span['text'], span['size'] * ratios[span['font'].split('+')[-1]] * MM_PER_POINT)
               for span in notes if span['size'] * ratios[span['font'].split('+')[-1]] * MM_PER_POINT < 2.5]
        assert bad == [], ("SLD_SOURCE_SUMMARY_UNREADABLE_PDF", bad)


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("mode", ["missing", "white", "tiny", "clipped", "invisible"])
async def test_summary_pdf_reader_rejects_altered_real_note_ink(actual_sld, mode):
    _source, original, topology = actual_sld
    verify_sld_summary_pdf(original, topology)
    changed = pymupdf.open(stream=original.tobytes(), filetype="pdf")
    try:
        for page in changed:
            targets = [span for span in spans(page) if "System: " in span["text"]]
            for span in targets:
                rect = pymupdf.Rect(span["bbox"])
                page.add_redact_annot(rect)
                page.apply_redactions()
                if mode != "missing":
                    page.insert_text((-200., -200.) if mode == "clipped" else tuple(span["origin"]),
                        span["text"], fontsize=2 if mode == "tiny" else 10.2,
                        color=(1., 1., 1.) if mode == "white" else (0., 0., 0.),
                        render_mode=3 if mode == "invisible" else 0)
        with pytest.raises(AssertionError, match="SLD_SUMMARY_PDF_MISSING_OR_UNREADABLE"):
            verify_sld_summary_pdf(changed, topology)
    finally:
        changed.close()


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("mode", ["missing", "white", "tiny", "hidden"])
async def test_summary_cad_reader_rejects_altered_real_note_ink(actual_sld, mode):
    _source, _pdf, topology = actual_sld
    assembler = CompositeAssembler()
    draw_electrical_sld_view(assembler.msp, topology, offset_x=0., offset_y=0., audit_tag="ACTUAL SUMMARY CONTROL")
    entities = list(assembler.msp)
    verify_sld_summary_cad(assembler.doc, topology, entities, scale=50.)
    note, = [entity for entity in entities if entity.dxftype() == "MTEXT"
             and any(tag.value == "E_SLD_NOTE" for tag in entity.get_xdata("SCAFFOLD"))]
    if mode == "missing":
        note.text = note.text.replace(f"System: {topology.grounding['system']}", "")
    elif mode == "white":
        note.dxf.true_color = 0xFFFFFF
    elif mode == "tiny":
        note.dxf.char_height = 1.
    else:
        assembler.doc.layers.get(note.dxf.layer).off()
    with pytest.raises(AssertionError, match="SLD_SUMMARY_CAD_"):
        verify_sld_summary_cad(assembler.doc, topology, entities, scale=50.)


@pytest.mark.parametrize("phase_count", [1, 3])
async def test_long_source_summary_is_paginated_without_truncation(actual_sld):
    from dataclasses import replace
    from app.services.generators.sld_generator import SLDGenerator
    _source, _pdf, topology = actual_sld
    before = topology.to_payload()
    long_bar = " ".join([str(topology.grounding['earth_bar'])] * 500)
    variant = replace(topology, grounding={**topology.grounding, "earth_bar": long_bar})
    expected = expected_sld_summary_notes(variant)
    assert variant.summary_note_messages == expected and topology.to_payload() == before
    # Exercise the real source-note renderer through an actual calculator input.
    from copy import deepcopy
    basis = deepcopy(_source.mep_design_basis)
    basis.setdefault("effective_rules", {}).setdefault("electrical", {})["earth_bar"] = long_bar
    source = replace(_source, mep_design_basis=basis)
    result = await SLDGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        assert result.metadata["grounding_sheet_count"] > 1
        actual_topology, _ = build_electrical_models(source)
        assert actual_topology.grounding["earth_bar"] == long_bar
        verify_sld_summary_pdf(document, actual_topology)
        assert len(document) == result.metadata["sheet_count"]


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("field", ["connected_power_kw", "demand_power_kw"])
async def test_summary_real_power_is_bound_to_raw_calculated_watts(actual_sld, field):
    from dataclasses import replace
    source, document, topology = actual_sld
    changed = replace(topology, **{field: getattr(topology, field) + 1.})
    with pytest.raises(AssertionError, match="SLD_RAW_REAL_POWER_MISMATCH"):
        verify_sld_values(document, changed, source.calc_results['electrical'])


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("audit", ["values", "legibility", "bus_contacts"])
async def test_actual_sld_source_printed_values_and_geometry(actual_sld, tmp_path: Path, audit: str):
    source, document, topology = actual_sld
    values = verify_sld_values(document, topology, source.calc_results["electrical"])
    cap_metrics = sld_cap_metrics(document, topology)
    contacts = sld_branch_bus_contacts(document, topology)
    (tmp_path / "sld-readback.json").write_text(json.dumps({"values": values, "cap_metrics": cap_metrics,
        "bus_contacts": contacts, "audit": audit}, indent=2), encoding="utf-8")
    if audit == "legibility":
        failures = [row for row in cap_metrics if row["declared_cap_height_mm"] < 2.5 or not row["inside_page"]]
        assert failures == [], f"R16-E601-3/R16-X-1: SLD principal circuit labels below2.5paper mm embedded cap height or clipped: {failures}"
    elif audit == "bus_contacts":
        failures = [row for row in contacts if not row["connected"]]
        assert failures == [], f"R16-E601-3: actual printed branch paths do not contact their source panel bus: {failures}"


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [3])
@pytest.mark.parametrize("corruption,reason", [("missing_diagram", "R16-SLD_DIAGRAM_INVENTORY"),
    ("duplicate_diagram", "R16-SLD_DIAGRAM_INVENTORY"), ("wrong_detail_number", "R16-SLD_DETAIL_VALUE"),
    ("wrong_load_type", "R16-SLD_DETAIL_VALUE"), ("wrong_protection", "R16-SLD_DETAIL_VALUE")])
async def test_sld_pdf_reader_rejects_altered_actual_output(actual_sld, corruption: str, reason: str):
    source, original, topology = actual_sld
    verify_sld_values(original, topology, source.calc_results["electrical"])
    altered = pymupdf.open(stream=original.tobytes(), filetype="pdf")
    try:
        if corruption in {"missing_diagram", "duplicate_diagram"}:
            page = altered[0]
            target = next(span for span in spans(page) if span["text"].startswith(topology.circuits[0].circuit_id+" "))
            if corruption == "missing_diagram":
                page.add_redact_annot(pymupdf.Rect(target["bbox"]))
                page.apply_redactions()
            else:
                page.insert_text((40, 100), target["text"], fontsize=8)
        else:
            circuit_id = (
                next(c.circuit_id for c in topology.circuits if c.requires_rcd and c.rcd_type.startswith("RCBO"))
                if corruption == "wrong_protection" else topology.circuits[0].circuit_id
            )
            page, row = next(
                (page, row) for page in altered if "SLD Circuit Detail Schedule" in page.get_text()
                for row in detail_rows(page, {circuit_id})
            )
            column = {"wrong_protection": 8, "wrong_load_type": 2, "wrong_detail_number": 5}[corruption]
            cell = pymupdf.Rect(row["cells"][column])
            value = next(span for span in spans(page) if cell.contains(pymupdf.Point(span["origin"])))
            page.add_redact_annot(pymupdf.Rect(value["bbox"]))
            page.apply_redactions()
            replacement = {"wrong_protection": "MCB 10A", "wrong_detail_number": "999999",
                           "wrong_load_type": "pump" if row["values"][2] != "pump" else "lighting"}[corruption]
            page.insert_text(tuple(value["origin"]), replacement, fontsize=4.8)
        with pytest.raises(AssertionError, match=reason):
            verify_sld_values(altered, topology, source.calc_results["electrical"])
    finally:
        altered.close()


@pytest.mark.parametrize("phase_count", [1, 3])
async def test_sld_title_block_keeps_full_project_code_and_unique_sheet_numbers(phase_count, tmp_path):
    project_code = "L2ALL-1795947681-" + "W" * 33
    assert len(project_code) == 50
    source = await recompute_panel_input(phase_count)
    document, topology = await render_actual_sld(replace(source, project_code=project_code), tmp_path)
    rows_per_schedule = []
    try:
        for sheet_number, page in enumerate(document, 1):
            mm = 1 / MM_PER_POINT
            x = 16 * mm
            table_width = page.rect.width - 2 * x
            cell_top = page.rect.height - (16 + 28 * 0.52) * mm
            cell_bottom = page.rect.height - 16 * mm
            project_cell = pymupdf.Rect(x, cell_top, x + table_width * 0.18, cell_bottom)
            sheet_cell = pymupdf.Rect(x + table_width * 0.88, cell_top, page.rect.width - x, cell_bottom)
            values = [span for span in spans(page) if project_cell.contains(pymupdf.Point(span["origin"]))]
            assert "".join(span["text"] for span in values) == project_code, sheet_number
            assert all(project_cell.contains(pymupdf.Rect(span["bbox"])) for span in values), sheet_number
            sheets = [span["text"] for span in spans(page) if sheet_cell.contains(pymupdf.Point(span["origin"]))]
            assert sheets == [f"E-SLD-{sheet_number}"]
            text = page.get_text()
            if "SLD Circuit Detail Schedule" in text:
                match = re.search(r"(\d+) on sheet \((\d+) total\)", text)
                assert match, sheet_number
                rows, total = map(int, match.groups())
                assert total == len(topology.circuits)
                rows_per_schedule.append(rows)
        assert len(rows_per_schedule) >= 2
        assert sum(rows_per_schedule) == len(topology.circuits)
    finally:
        document.close()


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("solar_intent", ["none", "ready", "installed"])
async def test_actual_sld_readable_text_has_usable_paper_space(actual_sld):
    _source, document, topology = actual_sld
    identities = {circuit.circuit_id for circuit in topology.circuits}
    errors = []
    for index, page in enumerate(document):
        page_text = page.get_text()
        labels = page.search_for(f"PANEL {topology.panel_id} BUS")
        if "SCAFFOLD - SINGLE LINE DIAGRAM" in page_text and len(labels) != 1:
            errors.append((index + 1, "MISSING_OR_DUPLICATE_PANEL_BUS_LABEL"))
        for label in labels:
            for drawing in page.get_drawings():
                for command in drawing["items"]:
                    if command[0] != "l":
                        continue
                    start, end = command[1:]
                    if pymupdf.Rect(
                        min(start.x, end.x) - .1, min(start.y, end.y) - .1,
                        max(start.x, end.x) + .1, max(start.y, end.y) + .1,
                    ).intersects(label + (.5, .5, -.5, -.5)):
                        errors.append((index + 1, "PANEL_BUS_LABEL_ON_WIRE", tuple(label)))
        if "SLD Circuit Detail Schedule" in page_text:
            for row in detail_rows(page, identities):
                for field, bounds in enumerate(row["cells"]):
                    cell = pymupdf.Rect(bounds)
                    for span in spans(page):
                        if span["text"].strip() and cell.contains(pymupdf.Point(span["origin"])) and not (cell + (-.05, -.05, .05, .05)).contains(pymupdf.Rect(span["bbox"])):
                            errors.append((index + 1, row["circuit_id"], field, span["text"], "CELL_CLIP"))
        ink = [span for span in spans(page) if span["text"].strip()]
        for position, left in enumerate(ink):
            for right in ink[position + 1:]:
                overlap = pymupdf.Rect(left["bbox"]) & pymupdf.Rect(right["bbox"])
                if overlap.width > .15 and overlap.height > .15:
                    errors.append((index + 1, left["text"], right["text"], tuple(overlap), "TEXT_OVERLAP"))
    assert errors == [], f"R16-SLD_PAPER_TEXT_SPACE: {errors}"


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("solar_intent", ["ready", "installed"])
async def test_same_source_sld_cad_and_pdf_keep_all_limitations(actual_sld, tmp_path):
    source, document, topology = actual_sld
    assembler = CompositeAssembler()
    draw_electrical_sld_view(assembler.msp, topology, offset_x=0., offset_y=0., audit_tag="LOCAL REAL SLD COMPONENT")
    assembler.doc.saveas(tmp_path / "SLD-COMPONENT-NOT-FULL-PACKAGE.dxf")
    _checks, errors = _check_electrical_sld_bytes(assembler.doc, 1, topology.to_payload())
    assert errors == [], errors
    values = verify_sld_values(document, topology, source.calc_results["electrical"])
    cad_text = normalized(" ".join(entity.plain_text() for entity in assembler.msp.query("TEXT MTEXT")))
    expected = solar_warnings(source.calc_results["solar"])
    assert len(expected) == 3
    pdf = solar_warning_visibility(document, source.calc_results["solar"])
    assert all(row["present_in_page_text"] and row["readable_inside_page"] for row in pdf), pdf
    missing = [row for row in expected if normalized(row["message"]) not in cad_text]
    (tmp_path / "cad-pdf-content-parity.json").write_text(json.dumps({
        "scope": "ACTUAL_RECOMPUTED_COMPONENTS_NOT_FULL_PACKAGE_API_OR_CLOUD",
        "phase_count": topology.phase_count, "values": values, "missing_cad_limitations": missing,
        "device_ids": sorted(device.device_id for device in topology.devices),
        "connection_ids": sorted(edge.connection_id for edge in topology.connections)}, indent=2), encoding="utf-8")
    assert missing == [], f"SLD_CAD_WEB_CONTENT_PARITY: missing source limitations: {missing}"


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("solar_intent", ["installed"])
@pytest.mark.parametrize("scale", [100., 250., 500.])
async def test_sld_limitation_header_has_its_own_measured_paper_band(actual_sld, scale):
    _source, _pdf, topology = actual_sld
    assembler = CompositeAssembler()
    draw_electrical_sld_view(assembler.msp, topology, offset_x=0., offset_y=0., audit_tag="REAL HEADER BAND")
    entities = list(assembler.msp)
    for entity in assembler.msp.query("MTEXT"):
        entity.dxf.char_height = max(float(entity.dxf.char_height), 2.5 * scale)
    fit_sld_symbols_to_paper(entities, scale)
    notes = [entity for entity in assembler.msp.query("MTEXT")
             if any(tag.value == "E_SLD_NOTE" for tag in entity.get_xdata("SCAFFOLD"))]
    assert len(notes) == 1
    others = [entity for entity in entities if entity is not notes[0]]
    header = bbox.extents(notes, fast=True)
    drawing = bbox.extents(others, fast=True)
    assert header.extmin.y >= drawing.extmax.y + scale, (
        "SLD_DISCLOSURE_BAND_OVERLAPS_DRAWING", topology.phase_count, scale,
        float(header.extmin.y), float(drawing.extmax.y))


@pytest.mark.parametrize("solar_intent,ct_required", [("none", False), ("none", True),
                                                     ("ready", False), ("installed", False)])
async def test_actual_sld_wire_checks_use_glyphs_not_blank_columns(solar_intent, ct_required, tmp_path):
    """Same four calculator sources as the full-package regression, component only."""
    from dataclasses import asdict, replace
    import io
    import ezdxf
    from app.services.generators.cad_package_contract import build_cad_package_contract
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics
    from app.services.generators.discipline_dxf_package import _render_discipline
    from app.services.generators.drawing_conventions import build_audit_tag
    from app.services.generators.drawing_set_model import build_drawing_set_model
    from app.services.generators.dxf_generator import DXFGenerator
    from app.services.generators.mep_dxf_mapper import synchronize_dxf_composition_with_mep
    from tests.services.test_phase28_mep_dxf_mapper import _input_from_spec, _scenario_spec

    source = await _input_from_spec(_scenario_spec(floors=1, bedrooms=3, bathrooms=2,
        phases=3, solar_intent=solar_intent, layout_variant="wet_core_left"))
    if ct_required:
        source.mep_design_basis["effective_rules"]["electrical"]["service_equipment"] = {
            "profile_id": "test-ct-service/1", "metering_type": "ct",
            "incoming_fuse_required": True, "phase_indicator_required": True,
            "main_breaker_type": "MCCB", "main_breaker_poles": 4,
        }
        source.dxf_composition = synchronize_dxf_composition_with_mep(source)
    original = asdict(source)
    model = build_drawing_set_model(source).to_payload()
    contract = build_cad_package_contract(model, orientation="north")
    electrical, = [row for row in contract.files if row.discipline == "electrical"]
    sheet, = [row for row in electrical.sheets if row.sheet_id == "E-601"]
    topology, _panel = build_electrical_models(source)
    audit = build_audit_tag(source.project_code, source.spec_version, source.design_run_id, source.export_id)
    assembler = CompositeAssembler()
    draw_electrical_sld_view(assembler.msp, topology, offset_x=0., offset_y=0., audit_tag=audit)
    assembler.doc.layouts.new("E-SLD")
    artifact = _render_discipline(discipline_contract=replace(electrical, sheets=(sheet,)),
        package_contract=contract, drawing_set_payload=model, electrical_topology=topology.to_payload(),
        source_documents={1: assembler.doc}, input_data=source, audit_tag=audit,
        assembler_factory=CompositeAssembler, draw_paper_space=DXFGenerator()._draw_paper_space)
    assert asdict(source) == original
    (tmp_path / "SLD-COMPONENT-NOT-FULL-PACKAGE.dxf").write_bytes(artifact.content)
    document = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
    summary, = artifact.sheets
    metrics = _model_metrics(document, summary)
    assert metrics["sld_symbol_count"] == len(topology.devices)
    assert metrics["sld_connection_count"] == len(topology.connections)
    assert metrics["sld_disconnected_connection_count"] == metrics["sld_invalid_symbol_recipe_count"] == 0
    assert metrics["sld_wire_label_collision_count"] == 0, "SLD_BLANK_COLUMN_IS_NOT_GLYPH_INK"
    from shapely.geometry import LineString, box
    from app.services.generators.cad_font_profile import canonical_cad_font

    def data(entity):
        return dict(str(t.value).split("=", 1) for t in entity.get_xdata("SCAFFOLD")
                    if t.code == 1000 and "=" in str(t.value)) if entity.has_xdata("SCAFFOLD") else {}

    caption, = [e for e in document.modelspace().query("MTEXT") if data(e).get("semantic_type") == "panel_bus"]
    assert caption.dxf.attachment_point == 1 and caption.get_rotation() == 0.0
    assert "\n" not in caption.plain_text()
    font = canonical_cad_font(float(caption.dxf.char_height))
    x, y, _ = caption.dxf.insert
    ink = box(x, y-caption.dxf.char_height, x+font.text_width(caption.plain_text()), y)
    nominal = bbox.extents([caption])
    column = box(nominal.extmin.x, nominal.extmin.y, nominal.extmax.x, nominal.extmax.y)
    segments = [LineString([a[:2], b[:2]]) for e in document.modelspace().query("LWPOLYLINE")
                if data(e).get("connection_id") for points in [list(e.get_points("xy"))]
                for a, b in zip(points, points[1:])]
    blank, = [segment for segment in segments if segment.length > caption.dxf.char_height
              and segment.intersects(column) and not segment.intersects(ink)][:1]
    center = blank.interpolate(.5, normalized=True)
    word_width = font.text_width(caption.plain_text().split()[0])
    for angle in (0.0, 90.0, 180.0, 270.0):
        changed = ezdxf.read(io.StringIO(artifact.content.decode("utf-8-sig")))
        target, = [e for e in changed.modelspace().query("MTEXT") if data(e).get("semantic_type") == "panel_bus"]
        target.set_location((0., 0.), rotation=angle, attachment_point=1)
        offset = target.ucs().to_wcs((word_width/2, -target.dxf.char_height/2, 0.))
        target.set_location((center.x-offset.x, center.y-offset.y), rotation=angle, attachment_point=1)
        corrupted = _model_metrics(changed, summary)
        assert corrupted["sld_wire_label_collision_count"] == 1, ("SLD_REAL_GLYPH_WIRE_COLLISION_MISSED", solar_intent, ct_required, angle)


@pytest.mark.asyncio
@pytest.mark.parametrize("phase_count", [3])
@pytest.mark.parametrize("solar_intent", ["installed"])
async def test_pv_labels_clear_distribution_bus_on_every_schematic(actual_sld):
    """The installed PV bank must stay clear of horizontal distribution wiring."""
    _, document, _ = actual_sld
    checked = 0
    for page in document:
        words = [w for w in page.get_text("words") if w[4] in {"INVERTER", "PROTECTION"}]
        if not words:
            continue
        wires = [
            (a, b) for path in page.get_drawings() for kind, *points in path["items"]
            if kind == "l" for a, b in [points]
            if abs(a.y - b.y) < .01 and abs(b.x - a.x) > 30
        ]
        if not wires:
            continue
        for word in words:
            left, top, right, bottom = word[:4]
            if bottom - top < right - left:
                continue
            checked += 1
            for a, b in wires:
                assert not (
                    min(a.x, b.x) < right and max(a.x, b.x) > left and top < a.y < bottom
                ), (page.number, word, a, b)
    assert checked, "Expected vertically labelled PV equipment"
