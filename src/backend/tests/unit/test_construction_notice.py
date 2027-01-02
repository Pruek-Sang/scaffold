"""Every kind of file the product writes says that it is not for construction."""

import ast
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from openpyxl import Workbook

from tests.helpers.construction_notice import places_without_notice

SERVICES = Path(__file__).resolve().parents[2] / "app/services"


def test_shared_report_page_prints_the_notice_clear_of_its_other_text():
    import pymupdf
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    from app.services.generators.pdf_design_system import REPORT_MARGIN, build_report_styles, make_report_page_decorator

    buffer = BytesIO()
    # The caller chooses the status label. The notice may not depend on it.
    decorator = make_report_page_decorator(
        doc_code="C3", doc_title_th="ตารางแรงรวม", project_name="บ้านทดสอบ", project_code="P-1",
        short_ref="REF: 72770B65", status_label="ผ่าน")
    text = Paragraph("เนื้อหา", build_report_styles()["body"])
    SimpleDocTemplate(buffer, leftMargin=REPORT_MARGIN, rightMargin=REPORT_MARGIN).build(
        [text, PageBreak(), text], onFirstPage=decorator, onLaterPages=decorator)
    assert places_without_notice(buffer.getvalue()) == []
    with pymupdf.open(stream=buffer.getvalue()) as document:
        assert len(document) == 2
        for page in document:
            lines = [line for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]
            boxes = {"".join(span["text"] for span in line["spans"]): pymupdf.Rect(line["bbox"]) for line in lines}
            notice, = (box for words, box in boxes.items() if "NOT FOR CONSTRUCTION" in words)
            assert page.rect.contains(notice)
            baselines = [line["spans"][0]["origin"][1] for line in lines]
            mine = next(line["spans"][0]["origin"][1] for line in lines
                        if "NOT FOR CONSTRUCTION" in line["spans"][0]["text"])
            assert all(abs(other - mine) >= 11 for other in baselines if other != mine)


def test_every_sheet_of_a_workbook_prints_the_notice():
    from app.services.generators.workbook_serialization import write_workbook

    book = Workbook()
    book.active["A1"] = "รายการ"
    book.create_sheet("รายละเอียด")
    buffer = BytesIO()
    write_workbook(book, buffer)
    assert places_without_notice(buffer.getvalue()) == []
    plain = BytesIO()
    Workbook().save(plain)
    assert places_without_notice(plain.getvalue()) == ["Sheet"]


def test_review_files_and_the_package_cover_print_the_notice():
    from uuid import uuid4

    from app.services.generators.audit_pack_generator import AuditPackPDFGenerator, SimpleReviewPDFGenerator
    from app.services.package_bundles import _generate_cover_pdf

    pack = AuditPackPDFGenerator().generate(SimpleNamespace(
        project_name="บ้าน", project_code="P-1", spec_version=1, design_run_id="R", change_history=[], signoff_log=[],
        validation_summary={}, export_list=[]))
    note = SimpleReviewPDFGenerator().generate(title="Review", project_name="บ้าน", rows=[])
    assert places_without_notice(pack) == places_without_notice(note) == []
    for audience in ("preview", "owner", "engineer", "contractor"):
        cover = _generate_cover_pdf("บ้าน", "P-1", audience, uuid4(), ("C3",))
        assert places_without_notice(cover) == [], audience


def test_the_shared_drawing_frame_prints_the_notice_in_both_directions():
    from reportlab.pdfgen.canvas import Canvas

    from app.services.generators.pdf_design_system import draw_go_eng_hybrid_sheet_chrome

    for width, height in ((1191, 842), (842, 1191)):
        buffer = BytesIO()
        page = Canvas(buffer, pagesize=(width, height))
        draw_go_eng_hybrid_sheet_chrome(
            page, width, height, project_name="บ้านทดสอบ", project_code="P-1", drawing_title_th="ผัง",
            drawing_title_en="PLAN", scale_text="1:100", sheet_no="A-1", status_text="ผ่าน")
        page.save()
        assert places_without_notice(buffer.getvalue()) == [], (width, height)


def test_no_writer_goes_around_the_shared_notice():
    """A new PDF or workbook writer has to use one of the shared texts below."""
    shared = {"CONSTRUCTION_NOTICE", "make_report_page_decorator", "draw_dated_issue_footer",
              "draw_ingetrazo_sheet_frame", "draw_go_eng_hybrid_sheet_chrome", "write_workbook"}
    missing = []
    for path in sorted(SERVICES.rglob("*.py")):
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        writes = {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                  for node in ast.walk(tree) if isinstance(node, ast.Call)}
        if not writes & {"SimpleDocTemplate", "Canvas", "Workbook"}:
            continue
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        if not names & shared and "NOT FOR CONSTRUCTION" not in source:
            missing.append(path.name)
    assert missing == []
