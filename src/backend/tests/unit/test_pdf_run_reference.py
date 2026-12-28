"""PR 183: an RS-<UUID> project must never supply the printed design run."""

import io
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import pymupdf
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.generators import artifact_render
from app.services.generators.artifact_render import (
    artifact_render_scope,
    design_run_source_time,
    render_source_date_label,
    render_source_time,
)
from app.services.generators.drawing_conventions import build_audit_tag
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.pdf_design_system import REPORT_MARGIN, make_report_page_decorator, short_audit_ref
from app.services.pilot_layout import canonical_muji_spans
from tests.unit.test_floor_plan_pdf_annotations import _floor, _source

PROJECT = "RS-1111aaaa-0000-4000-8000-000000000001"
RUN = UUID("2222bbbb-0000-4000-8000-000000000002")
OTHER_RUN = UUID("3333cccc-0000-4000-8000-000000000003")
EXPORT = UUID("4444dddd-0000-4000-8000-000000000004")
THAILAND = timezone(timedelta(hours=7))
BEFORE_THAI_MIDNIGHT = datetime(2026, 12, 26, 16, 59, tzinfo=timezone.utc)
THAI_MIDNIGHT = datetime(2026, 12, 26, 17, 0, tzinfo=timezone.utc)
LATER = datetime(2031, 5, 6, 7, 8, tzinfo=timezone.utc)


@pytest.mark.parametrize("export_id", [None, EXPORT])
@pytest.mark.parametrize("project", ["P-1", PROJECT, f"{PROJECT}:v1:run-{OTHER_RUN}"])
def test_reference_uses_the_run_field_not_another_uuid(project: str, export_id: UUID | None) -> None:
    tag = build_audit_tag(project, 12, RUN, export_id)
    assert short_audit_ref(tag) == "REF: 2222BBBB"
    assert short_audit_ref(build_audit_tag(project, 12, OTHER_RUN, export_id)) == "REF: 3333CCCC"


@pytest.mark.parametrize("name", ["Room swap left", "Long project name " * 6])
def test_owner_summary_keeps_full_project_in_metadata_and_name_clear_of_title_and_status(name: str) -> None:
    decorate = make_report_page_decorator(
        doc_code="OWNER-SUMMARY", doc_title_th="รายงานสรุปโครงการสำหรับเจ้าของบ้าน (Owner Summary)",
        project_name=name, project_code=PROJECT, short_ref="REF: 2222BBBB", status_label="PRELIMINARY",
    )
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=A4)
    for page_no in (1, 2):
        decorate(canvas, SimpleNamespace(pagesize=A4, page=page_no, keywords=["EDITION-2026", "PUBLIC-2570"]))
        canvas.showPage()
    canvas.save()
    with pymupdf.open(stream=output.getvalue(), filetype="pdf") as document:
        assert len(document) == 2
        assert PROJECT in document.metadata["keywords"]
        assert "EDITION-2026" in document.metadata["keywords"]
        assert "PUBLIC-2570" in document.metadata["keywords"]
        for page in document:
            assert PROJECT not in page.get_text()
            assert "REF: 2222BBBB" in page.get_text()
            spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
                     for s in line["spans"] if s["origin"][1] < 22 * mm]
            project, = [s for s in spans if "(RS-1111AAAA)" in s["text"]]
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


@pytest.fixture
def later_clock(monkeypatch):
    """A clock years after every Run here, so that a date read from it cannot pass for the time of the Run."""
    monkeypatch.setattr(artifact_render, "datetime", SimpleNamespace(now=lambda zone: LATER.astimezone(zone)))


async def _issue(run: UUID, created: datetime | None, finished: datetime | None) -> dict[str, object]:
    """Print the floor sheet of one Run inside the scope that the export service opens, and read it back."""
    floor = _floor(1, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)
    source = replace(_source([floor]), project_code=PROJECT, design_run_id=run, export_id=EXPORT)
    with artifact_render_scope(design_run_source_time(created, finished), EXPORT):
        result = await FloorPlanPDFGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        text = "\n".join(page.get_text() for page in pdf)
        return {
            "refs": set(re.findall(r"\bREF:\s*([0-9A-F]{8})\b", text)),
            "dates": set(re.findall(r"\b\d{2} [A-Z]{3} \d{4}\b", text)),
            "stamps": {pdf.metadata["creationDate"], pdf.metadata["modDate"]},
            "text": text,
            "drawings": [page.get_drawings() for page in pdf],
        }


def _expected(reference: str, source_time: datetime) -> dict[str, object]:
    """The printed day and the metadata follow the source time of the Run in UTC."""
    return {"refs": {reference}, "dates": {source_time.strftime("%d %b %Y").upper()},
            "stamps": {source_time.strftime("D:%Y%m%d%H%M%S+00'00'")}}


@pytest.mark.parametrize(("created", "finished", "expected"), [
    pytest.param(BEFORE_THAI_MIDNIGHT, THAI_MIDNIGHT, THAI_MIDNIGHT, id="finish"),
    pytest.param(THAI_MIDNIGHT, THAI_MIDNIGHT, THAI_MIDNIGHT, id="same-instant"),
    pytest.param(None, THAI_MIDNIGHT, THAI_MIDNIGHT, id="finish-only"),
    pytest.param(THAI_MIDNIGHT, None, THAI_MIDNIGHT, id="no-finish"),
    pytest.param(THAI_MIDNIGHT, BEFORE_THAI_MIDNIGHT, THAI_MIDNIGHT, id="finish-before-creation"),
    pytest.param(None, None, None, id="no-record"),
])
def test_source_time_is_a_valid_finish_or_the_creation(created, finished, expected) -> None:
    for created_zone in (timezone.utc, THAILAND):
        for finished_zone in (timezone.utc, THAILAND):
            actual = design_run_source_time(
                created.astimezone(created_zone) if created else None,
                finished.astimezone(finished_zone) if finished else None,
            )
            assert actual == expected
            assert actual is None or actual.utcoffset() == timedelta(0)


@pytest.mark.asyncio
@pytest.mark.parametrize("finished", [BEFORE_THAI_MIDNIGHT, THAI_MIDNIGHT], ids=["1659-utc", "1700-utc"])
async def test_reissue_keeps_the_time_and_reference_of_the_run(later_clock, finished: datetime) -> None:
    created = finished - timedelta(minutes=5)
    first = await _issue(RUN, created, finished)
    assert first.items() >= _expected("2222BBBB", finished).items()
    assert await _issue(RUN, created, finished) == first
    assert await _issue(RUN, created.astimezone(THAILAND), finished.astimezone(THAILAND)) == first


@pytest.mark.asyncio
async def test_source_time_does_not_leak_into_the_next_run(later_clock) -> None:
    def outside() -> bool:
        return (artifact_render.current_artifact_render.get() is None and render_source_time() == LATER
                and render_source_date_label() == "Generated")

    assert outside()
    first = await _issue(RUN, BEFORE_THAI_MIDNIGHT, THAI_MIDNIGHT)
    assert outside()
    # This Run was created on the next UTC day and its recorded finish is older, so its creation is printed.
    next_day = THAI_MIDNIGHT + timedelta(days=1)
    other = await _issue(OTHER_RUN, next_day, THAI_MIDNIGHT)
    assert outside()
    assert first.items() >= _expected("2222BBBB", THAI_MIDNIGHT).items()
    assert other.items() >= _expected("3333CCCC", next_day).items()
    assert await _issue(RUN, BEFORE_THAI_MIDNIGHT, THAI_MIDNIGHT) == first

    with artifact_render_scope(THAI_MIDNIGHT, EXPORT):
        with pytest.raises(RuntimeError, match="failed render"):
            with artifact_render_scope(next_day, EXPORT):
                assert render_source_time() == next_day
                raise RuntimeError("failed render")
        assert render_source_time() == THAI_MIDNIGHT and render_source_date_label() == "Design source"
    assert outside()
