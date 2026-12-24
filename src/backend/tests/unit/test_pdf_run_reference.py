"""PR 183: an RS-<UUID> project must never supply the printed design run."""

import io
import re
from dataclasses import replace
from types import SimpleNamespace
from uuid import UUID

import pymupdf
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.drawing_conventions import build_audit_tag
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.pdf_design_system import REPORT_MARGIN, make_report_page_decorator, short_audit_ref
from app.services.pilot_layout import canonical_muji_spans
from tests.unit.test_floor_plan_pdf_annotations import _floor, _source

PROJECT = "RS-1111aaaa-0000-4000-8000-000000000001"
RUN = UUID("2222bbbb-0000-4000-8000-000000000002")
OTHER_RUN = UUID("3333cccc-0000-4000-8000-000000000003")
EXPORT = UUID("4444dddd-0000-4000-8000-000000000004")


@pytest.mark.parametrize("export_id", [None, EXPORT])
@pytest.mark.parametrize("project", ["P-1", PROJECT, f"{PROJECT}:v1:run-{OTHER_RUN}"])
def test_reference_uses_the_run_field_not_another_uuid(project: str, export_id: UUID | None) -> None:
    tag = build_audit_tag(project, 12, RUN, export_id)
    assert short_audit_ref(tag) == "REF: 2222BBBB"
    assert short_audit_ref(build_audit_tag(project, 12, OTHER_RUN, export_id)) == "REF: 3333CCCC"


@pytest.mark.parametrize("name", ["Room swap left", "Long project name " * 6])
def test_owner_summary_prints_full_project_clear_of_title_and_status(name: str) -> None:
    decorate = make_report_page_decorator(
        doc_code="OWNER-SUMMARY", doc_title_th="รายงานสรุปโครงการสำหรับเจ้าของบ้าน (Owner Summary)",
        project_name=name, project_code=PROJECT, short_ref="REF: 2222BBBB", status_label="PRELIMINARY",
    )
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4)
    for page_no in (1, 2):
        decorate(canvas, SimpleNamespace(pagesize=A4, page=page_no))
        canvas.showPage()
    canvas.save()
    with pymupdf.open(stream=output.getvalue(), filetype="pdf") as document:
        assert len(document) == 2
        for page in document:
            spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
                     for s in line["spans"] if s["origin"][1] < 22 * mm]
            project, = [s for s in spans if PROJECT in s["text"]]
            assert name.strip() in project["text"]
            box = pymupdf.Rect(project["bbox"])
            assert REPORT_MARGIN - 1 <= box.x0 < box.x1 <= A4[0] - REPORT_MARGIN + 1
            for other in spans:
                if other is not project:
                    assert not box.intersects(pymupdf.Rect(other["bbox"])), other["text"]


def test_standalone_run_and_empty_reference_are_still_supported() -> None:
    assert short_audit_ref(str(RUN)) == "REF: 2222BBBB"
    assert short_audit_ref(None) == "REF: SCAFFOLD"


@pytest.mark.parametrize("invalid", ["", ":run-2222bbbb", ":run-not-a-uuid"])
def test_invalid_tag_cannot_borrow_project_or_export_id(invalid: str) -> None:
    with pytest.raises(ValueError, match="design run"):
        short_audit_ref(f"SCAFFOLD-RUN:{PROJECT}:v12{invalid}:exp-{EXPORT}")


@pytest.mark.asyncio
@pytest.mark.parametrize(("run", "expected"), [(RUN, "2222BBBB"), (OTHER_RUN, "3333CCCC")])
async def test_muji_floor_pdf_prints_its_own_run_on_every_page(run: UUID, expected: str) -> None:
    floor = _floor(1, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)
    source = replace(_source([floor]), project_code=PROJECT, design_run_id=run, export_id=EXPORT)
    result = await FloorPlanPDFGenerator().generate(source)
    tag = build_audit_tag(PROJECT, source.spec_version, run, EXPORT)
    assert result.metadata["audit_tag"] == tag
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert pdf.page_count == 1
        assert tag in pdf.metadata["subject"]
        for page in pdf:
            refs = re.findall(r"\bREF:\s*([0-9A-F]{8})\b", page.get_text(), re.IGNORECASE)
            assert {ref.upper() for ref in refs} == {expected}
