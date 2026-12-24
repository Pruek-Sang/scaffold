"""PR 183: an RS-<UUID> project must never supply the printed design run."""

import re
from dataclasses import replace
from uuid import UUID

import pymupdf
import pytest

from app.services.generators.drawing_conventions import build_audit_tag
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.pdf_design_system import short_audit_ref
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
