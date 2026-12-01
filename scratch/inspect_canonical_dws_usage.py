"""Independently verify native DWS usage text, physical scale and font outlines."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

import pymupdf
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont


def inspect(pdf_body: bytes, receipt: dict[str, object], font_body: bytes) -> dict[str, object]:
    errors: list[str] = []
    if hashlib.sha256(pdf_body).hexdigest() != receipt["pdf_sha256"]:
        errors.append("DWS_USAGE_PDF_HASH_MISMATCH")
    if hashlib.sha256(font_body).hexdigest() != "226d4f368fbc0457990ddef2692679badfd2c1a4e89e5ac4d43c10ba7743b2f1":
        errors.append("DWS_USAGE_CANONICAL_FONT_HASH_MISMATCH")
    document = pymupdf.open(stream=pdf_body, filetype="pdf")
    if len(document) != 1:
        return {"verdict": "FAIL", "errors": [*errors, "DWS_USAGE_PAGE_COUNT"]}
    page = document[0]
    mm_per_pt = 25.4 / 72
    # Native PDF page dimensions are rounded to whole PDF points (<0.353mm).
    for actual, expected in zip((page.rect.width, page.rect.height), receipt["paper_mm"], strict=True):
        if abs(actual * mm_per_pt - expected) > 0.25:
            errors.append("DWS_USAGE_PAPER_SIZE_MISMATCH")
    spans = [span for block in page.get_text("dict")["blocks"] if "lines" in block
             for line in block["lines"] for span in line["spans"]]
    expected_rows = receipt["expected_texts"]
    if sorted(span["text"] for span in spans) != sorted(row["text"] for row in expected_rows):
        errors.append("DWS_USAGE_TEXT_INVENTORY_MISMATCH")
    source = TTFont(io.BytesIO(font_body))
    fonts = page.get_fonts(full=True)
    outlines_checked = 0
    if len(fonts) != 1 or fonts[0][3] != "Sarabun-Regular":
        errors.append("DWS_USAGE_NATIVE_FACE_MISMATCH")
    else:
        embedded = TTFont(io.BytesIO(document.extract_font(fonts[0][0])[3]))
        source_map, actual_map = source.getBestCmap(), embedded.getBestCmap()
        source_glyphs, actual_glyphs = source.getGlyphSet(), embedded.getGlyphSet()
        if embedded["head"].unitsPerEm != source["head"].unitsPerEm:
            errors.append("DWS_USAGE_FONT_UNITS_MISMATCH")
        for codepoint in sorted({ord(char) for row in expected_rows for char in row["text"]}):
            if codepoint not in source_map or codepoint not in actual_map:
                errors.append(f"DWS_USAGE_GLYPH_MISSING: U+{codepoint:04X}")
                continue
            expected_pen = DecomposingRecordingPen(source_glyphs)
            actual_pen = DecomposingRecordingPen(actual_glyphs)
            source_glyphs[source_map[codepoint]].draw(expected_pen)
            actual_glyphs[actual_map[codepoint]].draw(actual_pen)
            if expected_pen.value != actual_pen.value:
                errors.append(f"DWS_USAGE_GLYPH_OUTLINE_MISMATCH: U+{codepoint:04X}")
            outlines_checked += 1
        for row in expected_rows:
            matches = [span for span in spans if span["text"] == row["text"]]
            if len(matches) != 1:
                continue
            span = matches[0]
            x_mm = span["origin"][0] * mm_per_pt
            y_mm = (page.rect.height - span["origin"][1]) * mm_per_pt
            cap_mm = span["size"] * embedded["OS/2"].sCapHeight / embedded["head"].unitsPerEm * mm_per_pt
            for key, actual in (("x_mm", x_mm), ("y_mm", y_mm), ("cap_height_mm", cap_mm)):
                if abs(actual - row[key]) > 0.02:
                    errors.append(f"DWS_USAGE_PHYSICAL_GEOMETRY_MISMATCH: {row['style']}/{key}")
        embedded.close()
    source.close()
    document.close()
    return {"schema": "scaffold.native_dws_usage_readback/1",
            "scope": "ACTUAL_LOCAL_DWS_USAGE_NOT_RELEASE_PROOF",
            "verdict": "FAIL" if errors else "PASS", "errors": errors,
            "text_rows": len(expected_rows), "glyph_outlines_checked": outlines_checked}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Preserve earlier receipts; require fresh output")
    receipt = json.loads((args.root / "usage-receipt.json").read_text(encoding="utf-8-sig"))
    result = inspect((args.root / "dws-style-usage.pdf").read_bytes(), receipt, args.font.read_bytes())
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
