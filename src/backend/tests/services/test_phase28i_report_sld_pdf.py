"""Real SLD PDFs: source rows, paper text and actual schematic bus contacts."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest
import pytest_asyncio

from tests.helpers.report_panel_cad import recompute_panel_input
from tests.helpers.report_sld_pdf import detail_rows, render_actual_sld, sld_branch_bus_contacts, sld_cap_metrics, spans, verify_sld_values


@pytest_asyncio.fixture
async def actual_sld(phase_count: int, tmp_path: Path):
    source = await recompute_panel_input(phase_count)
    document, topology = await render_actual_sld(source, tmp_path)
    yield source, document, topology
    document.close()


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
