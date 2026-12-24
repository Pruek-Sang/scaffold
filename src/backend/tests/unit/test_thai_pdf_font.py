"""Tone marks in PDF text stand clear of the upper vowel, and the text behind the page stays as typed."""
from __future__ import annotations

import io

import pymupdf
import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.thai_pdf_font import ThaiTTFont

TEXT = "ข้อมูลที่ต้องยืนยัน เบื้องต้น ชั้น 1 น้ำทิ้ง ไฟฟ้า ปั๊มน้ำ ฝั่ง สิทธิ์ C-01 +0.00"


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks need no database."""


def _page(text: str, font: str, width: float = 400) -> pymupdf.Page:
    body = io.BytesIO()
    canvas = Canvas(body, pagesize=(width, 100))
    canvas.setFont(font, 20)
    canvas.drawString(20, 40, text)
    canvas.save()
    return pymupdf.open(stream=body.getvalue(), filetype="pdf")[0]


def _highest_ink(text: str, font: str) -> int:
    """The first image row with ink, at four pixels to a point."""
    image = _page(text, font).get_pixmap(matrix=pymupdf.Matrix(4, 4), colorspace=pymupdf.csGRAY)
    return next(y for y in range(image.height)
                if min(image.samples[y * image.stride:y * image.stride + image.width]) < 128)


@pytest.mark.parametrize("bold", [False, True])
def test_a_tone_mark_stands_above_the_upper_vowel(bold: bool) -> None:
    font = get_pdf_font_name(bold=bold)
    assert isinstance(pdfmetrics.getFont(font), ThaiTTFont)
    # The raised mark is about 0.25 of the text size above the vowel, so it needs its own rows of ink.
    for both, vowel in (("ที่", "ที"), ("ชั้", "ชั"), ("พื้", "พื"), ("น้ำ", "นำ"), ("ปั๊", "ปั")):
        assert _highest_ink(vowel, font) - _highest_ink(both, font) >= 12, both
    # Without an upper vowel the mark keeps its own height.
    assert abs(_highest_ink("ต้อง", font) - _highest_ink("ที", font)) <= 2


def test_the_text_behind_the_page_stays_as_typed() -> None:
    font = get_pdf_font_name()
    # Text past the edge of the page is not read back, so the page is wider than the line.
    page = _page(TEXT, font, width=pdfmetrics.stringWidth(TEXT, font, 20) + 40)
    assert page.get_text().strip() == TEXT
    assert page.search_for("เบื้องต้น") and page.search_for("น้ำทิ้ง")
    shaped = pdfmetrics.getFont(font).shape(TEXT)
    assert shaped != TEXT and len(shaped) == len(TEXT)
    assert pdfmetrics.stringWidth(shaped, font, 20) == pytest.approx(pdfmetrics.stringWidth(TEXT, font, 20))
    assert pdfmetrics.getFont(font).shape("BOQ 12.50 ตาราง") == "BOQ 12.50 ตาราง"
