"""Format-unit controls on one real pinned native page; not domain acceptance."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from tests.helpers.format_validators import validate_pdf_format


def native_a3_page() -> bytes:
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_actual_sanitary_native_20261104.pdf").read_bytes()
    assert sha256(raw).hexdigest() == "de40f6149d038d352c0753b12d78ee970570c7a1397ea434d974198982dd5206"
    reader = PdfReader(BytesIO(raw))
    assert len(reader.pages) == 15
    page = reader.pages[0]
    assert float(page.mediabox.width) == 1191.0 and float(page.mediabox.height) == 842.0
    writer = PdfWriter()
    writer.add_page(page)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_real_native_a3_format_control() -> None:
    validate_pdf_format(native_a3_page(), expected_paper_size="A3", check_font=None)


@pytest.mark.parametrize("declared", ["A2", "A1", "A0"])
def test_wrong_large_paper_cannot_bypass_format_validation(declared: str) -> None:
    with pytest.raises(AssertionError, match="paper dimensions"):
        validate_pdf_format(native_a3_page(), expected_paper_size=declared, check_font=None)


def test_unknown_declared_paper_fails_closed() -> None:
    with pytest.raises(ValueError, match="Unsupported PDF paper size"):
        validate_pdf_format(native_a3_page(), expected_paper_size="UNKNOWN", check_font=None)
