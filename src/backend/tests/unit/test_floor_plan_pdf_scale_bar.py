"""Measure actual paper vectors: a five-metre scale bar is not fixed 100 mm."""
from io import BytesIO

import pymupdf
import pytest
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator


@pytest.mark.parametrize("scale", [50, 75, 100, 150, 200, 250, 500])
def test_five_metre_bar_measures_five_thousand_model_mm_at_declared_scale(scale):
    stream = BytesIO()
    page_size = (1200., 850.)
    actual_canvas = canvas.Canvas(stream, pagesize=page_size)
    FloorPlanPDFGenerator()._draw_scale_bar(actual_canvas, page_size, drawing_scale=scale)
    actual_canvas.save()
    contents = PdfReader(BytesIO(stream.getvalue())).pages[0].get_contents()
    assert contents is not None
    rectangles_raw = [tuple(float(value) for value in args) for args, operation in contents.operations if operation == b"re"]
    assert len(rectangles_raw) == 5 and all(len(row) == 4 for row in rectangles_raw)
    serialized_width_mm = (max(row[0] + row[2] for row in rectangles_raw) - min(row[0] for row in rectangles_raw)) * 25.4 / 72.
    assert serialized_width_mm * scale == pytest.approx(5000., abs=.002), (
        "PDF_SCALE_BAR_PHYSICAL_LENGTH_MISMATCH", scale, serialized_width_mm, serialized_width_mm * scale)
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        rectangles = [item[1] for path in pdf[0].get_drawings() for item in path["items"] if item[0] == "re"]
        assert len(rectangles) == 5
        paper_width_mm = (max(rect.x1 for rect in rectangles) - min(rect.x0 for rect in rectangles)) * 25.4 / 72.
        # MuPDF uses float32 page coordinates; exact arithmetic above reads
        # serialized vectors, while this separately confirms displayed ink.
        assert paper_width_mm == pytest.approx(serialized_width_mm, abs=.0001)
        assert f"SCALE 1:{scale}" in pdf[0].get_text()
        words = pdf[0].get_text("words")
        labels = {int(word[4]): (word[0] + word[2]) / 2 for word in words if word[4].isdigit()}
        assert set(labels) == ({0, 5} if scale == 500 else set(range(6)))
        start, end = min(r.x0 for r in rectangles), max(r.x1 for r in rectangles)
        for tick, centre in labels.items():
            assert centre == pytest.approx(start + (end - start) * tick / 5, abs=0.3)
        assert all(0 <= word[0] < word[2] <= page_size[0] for word in words)
