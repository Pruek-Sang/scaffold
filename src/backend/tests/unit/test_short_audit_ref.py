"""The short reference printed on every sheet names the Run, not the project."""
import uuid

import pytest

from app.services.generators.drawing_conventions import build_audit_tag
from app.services.generators.pdf_design_system import short_audit_ref

RUN = uuid.UUID("8a699f35-0000-4000-8000-000000000001")
EXPORT = uuid.UUID("11111111-0000-4000-8000-000000000002")


@pytest.mark.parametrize("project", ["P-27d437", "RS-05ca1654-28ab-4271-bc63-b136e74b4b04"])
@pytest.mark.parametrize("export", [None, EXPORT])
def test_the_run_is_printed_even_when_the_project_code_holds_a_uuid(project, export):
    assert short_audit_ref(build_audit_tag(project, 3, RUN, export)) == "REF: 8A699F35"


def test_a_plain_run_id_and_other_text_keep_their_form():
    assert short_audit_ref(str(RUN)) == "REF: 8A699F35"
    assert short_audit_ref("RCP-SHEET") == "REF: RCP-SHEET"
    assert short_audit_ref(None) == "REF: SCAFFOLD"
