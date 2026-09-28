"""dim_label_map emission for SCAFFOLD DXF generation.

Generates a dim_label_map.json alongside dim_source_map during DXF
generation, mapping dim_id → label text and unit for PDF traceability.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from typing import Any


def verify_pdf_overall_dimensions(
    pdf_bytes: bytes,
    source_maps: dict[str, dict[str, Any]],
    floor_numbers: list[str],
) -> list[str]:
    """Check plotted overall dimension text, stroke, and scale per PDF page."""
    import pymupdf

    errors: list[str] = []
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except (pymupdf.FileDataError, ValueError) as exc:
        return [f"Floor-plan PDF cannot be opened: {exc}"]
    with document:
        if len(document) != len(floor_numbers):
            return [f"Floor-plan PDF has {len(document)} pages for {len(floor_numbers)} source floors"]
        for page_index, floor_number in enumerate(floor_numbers):
            page = document[page_index]
            page_text = page.get_text()
            if not re.search(
                rf"\bFLOOR PLAN\s*-\s*LEVEL\s+{re.escape(floor_number)}\b",
                page_text,
                re.IGNORECASE,
            ):
                errors.append(f"Floor {floor_number}: PDF floor title does not match source")
            source_entries = source_maps[floor_number].get("entries", [])
            by_id = {str(entry.get("dim_id")): entry for entry in source_entries}
            scale_values = {
                int(value)
                for value in re.findall(
                    r"\bSCALE\s+1:(\d+)\b", page_text, re.IGNORECASE
                )
            }
            if len(scale_values) != 1:
                errors.append(f"Floor {floor_number}: PDF scale is missing or ambiguous")
                continue
            scale = scale_values.pop()
            if scale <= 0:
                errors.append(f"Floor {floor_number}: PDF scale must be positive")
                continue

            strokes: list[tuple[float, float, float, float]] = []
            for drawing in page.get_drawings():
                if "s" not in str(drawing.get("type", "")):
                    continue
                for item in drawing.get("items", []):
                    if item[0] == "l":
                        first, last = item[1], item[2]
                        strokes.append((first.x, first.y, last.x, last.y))

            labels: list[tuple[float, Any, tuple[float, float]]] = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    label = "".join(span["text"] for span in line["spans"]).strip()
                    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm", label, re.IGNORECASE)
                    if match:
                        labels.append((float(match.group(1)), line["bbox"], line["dir"]))

            for axis in ("width", "length"):
                dim_id = f"floor-{floor_number}-overall-{axis}"
                source = by_id.get(dim_id)
                if source is None:
                    errors.append(f"Floor {floor_number}: source {dim_id} missing")
                    continue
                expected = float(source["expected_mm"])
                tolerance = float(source.get("tolerance_mm", 1.0))
                plotted: list[tuple[float, float, float]] = []
                for value, bbox, direction in labels:
                    x0, y0, x1, y1 = bbox
                    horizontal = axis == "width" and direction[0] > 0.98
                    vertical = axis == "length" and direction[1] < -0.98
                    if not (horizontal or vertical):
                        continue
                    for sx, sy, ex, ey in strokes:
                        if horizontal:
                            attached = (
                                abs(sy - ey) < 0.2 and 0 <= sy - y1 <= 3
                                and min(sx, ex) <= (x0 + x1) / 2 <= max(sx, ex)
                            )
                            extent = abs(ex - sx)
                            position = y0
                        else:
                            attached = (
                                abs(sx - ex) < 0.2 and 0 <= sx - x1 <= 3
                                and min(sy, ey) <= (y0 + y1) / 2 <= max(sy, ey)
                            )
                            extent = abs(ey - sy)
                            position = x0
                        if attached and extent > 20:
                            measured_mm = extent * 25.4 / 72 * scale
                            plotted.append((position, value, measured_mm))
                outermost = min((row[0] for row in plotted), default=None)
                valid = outermost is not None and any(
                    math.isclose(position, outermost, abs_tol=0.2)
                    and math.isclose(value, expected, abs_tol=tolerance)
                    and math.isclose(measured_mm, expected, abs_tol=tolerance)
                    for position, value, measured_mm in plotted
                )
                if not valid:
                    errors.append(
                        f"Floor {floor_number}: PDF overall dimension {axis} "
                        "label/stroke/scale does not match source"
                    )
    return errors


def build_dim_label_map(
    dim_source_entries: list[dict[str, Any]],
) -> tuple[bytes, str]:
    """Build dim_label_map.json bytes and its sha256 from dim_source_map entries.

    Each entry maps:
      dim_id → {"label_text": "<value_in_mm>", "unit": "mm"}

    Returns:
        Tuple of (json_bytes, sha256_hex).
    """
    entries: list[dict[str, Any]] = []
    for src_entry in dim_source_entries:
        dim_id = src_entry.get("dim_id", "")
        expected_mm = src_entry.get("expected_mm", 0.0)
        entries.append({
            "dim_id": dim_id,
            "label_text": f"{float(expected_mm):.0f}",
            "unit": "mm",
        })

    data: dict[str, Any] = {
        "schema": "scaffold.dim_label_map/1",
        "entry_count": len(entries),
        "entries": entries,
    }
    json_bytes = json.dumps(data, indent=2).encode("utf-8")
    sha256_hex = hashlib.sha256(json_bytes).hexdigest()
    return json_bytes, sha256_hex


def parse_dim_label_map(json_bytes: bytes) -> dict[str, dict[str, Any]]:
    """Parse dim_label_map.json and return {dim_id → entry} dict.

    Args:
        json_bytes: Raw bytes of dim_label_map.json.

    Returns:
        Dict mapping dim_id → {"label_text": str, "unit": str}.
    """
    data = json.loads(json_bytes)
    entries = data.get("entries", [])
    return {
        e["dim_id"]: {"label_text": e.get("label_text", ""), "unit": e.get("unit", "")}
        for e in entries
        if "dim_id" in e
    }


def extract_pdf_dimension_labels(
    pdf_bytes: bytes,
    dim_label_map: dict[str, dict[str, Any]],
    *,
    page_index: int | None = None,
) -> dict[str, float]:
    """Extract PDF dimension label values matching entries in dim_label_map.

    Scans PDF text for label_text values from dim_label_map and returns
    a dict of dim_id → parsed numeric value (in mm).

    Uses word-boundary-anchored matching to reduce false positives — the
    label must appear as a standalone number (e.g. `` 5000 `` is not a
    substring of ``15000  ``).  It also checks for ``{label_text} mm``
    (label followed by `` mm``) as a strong anchor.

    Args:
        pdf_bytes: Raw PDF bytes.
        dim_label_map: {dim_id: {"label_text": str, "unit": str}} from
            :func:`parse_dim_label_map`.

    Returns:
        Dict of dim_id → float value in mm.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    all_text = ""
    pages = reader.pages if page_index is None else [reader.pages[page_index]]
    for page in pages:
        all_text += (page.extract_text() or "") + "\n"

    result: dict[str, float] = {}
    for dim_id, entry in dim_label_map.items():
        label = entry.get("label_text", "")
        if not label:
            continue
        # WARNING 5: Use word-boundary anchored search to avoid substring
        # false positives (e.g. "5000" matching inside "15000").
        # Pattern: match label as a standalone number, optionally followed
        # by "mm" with optional whitespace.
        raw_text = " " + all_text.replace("\n", " ") + " "
        label_stripped = label.strip()
        # Primary: match label_text followed by "mm" (strong anchor)
        pattern_mm = re.compile(
            r"(?<!\d)" + re.escape(label_stripped) + r"(?!\d)\s*mm",
            re.IGNORECASE,
        )
        # Fallback: match label_text as standalone number (word boundary)
        pattern_standalone = re.compile(
            r"(?<!\d)" + re.escape(label_stripped) + r"(?!\d)",
        )
        if pattern_mm.search(raw_text):
            try:
                result[dim_id] = float(label_stripped.replace(",", ""))
            except (ValueError, TypeError):
                pass
        elif pattern_standalone.search(raw_text):
            # Weaker match — accept but note potential false positive
            try:
                result[dim_id] = float(label_stripped.replace(",", ""))
            except (ValueError, TypeError):
                pass
    return result
