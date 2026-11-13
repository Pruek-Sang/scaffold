"""Real SLD PDFs: source rows, paper text and actual schematic bus contacts."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest
import pytest_asyncio
from ezdxf import bbox

from app.services.generators.cad_quality import _check_electrical_sld_bytes
from app.services.generators.dxf_architectural_views import draw_electrical_sld_view
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.electrical_sld_presentation import fit_sld_symbols_to_paper

from tests.helpers.report_panel_cad import recompute_panel_input
from tests.helpers.report_sld_pdf import detail_rows, render_actual_sld, sld_branch_bus_contacts, sld_cap_metrics, spans, verify_sld_values
from tests.helpers.report_solar_sld import normalized, solar_warning_visibility, solar_warnings


@pytest_asyncio.fixture
async def actual_sld(phase_count: int, tmp_path: Path, solar_intent: str | None):
    source = await recompute_panel_input(phase_count, solar_intent=solar_intent)
    document, topology = await render_actual_sld(source, tmp_path)
    yield source, document, topology
    document.close()


@pytest.fixture
def solar_intent() -> str | None:
    return None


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
    ("duplicate_diagram", "R16-SLD_DIAGRAM_INVENTORY"), ("wrong_detail_number", "R16-SLD_DETAIL_VALUE")])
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
            page = next(page for page in altered if "SLD Circuit Detail Schedule" in page.get_text())
            row = next(row for row in detail_rows(page, {c.circuit_id for c in topology.circuits})
                       if row["circuit_id"] == topology.circuits[0].circuit_id)
            cell = pymupdf.Rect(row["cells"][5])
            value = next(span for span in spans(page) if cell.contains(pymupdf.Point(span["origin"])))
            page.add_redact_annot(pymupdf.Rect(value["bbox"]))
            page.apply_redactions()
            page.insert_text(tuple(value["origin"]), "999999", fontsize=4.8)
        with pytest.raises(AssertionError, match=reason):
            verify_sld_values(altered, topology, source.calc_results["electrical"])
    finally:
        altered.close()


@pytest.mark.parametrize("phase_count", [1, 3])
@pytest.mark.parametrize("solar_intent", ["none", "ready", "installed"])
async def test_actual_sld_readable_text_has_usable_paper_space(actual_sld):
    _source, document, topology = actual_sld
    identities = {circuit.circuit_id for circuit in topology.circuits}
    errors = []
    for index, page in enumerate(document):
        if "SLD Circuit Detail Schedule" in page.get_text():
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
