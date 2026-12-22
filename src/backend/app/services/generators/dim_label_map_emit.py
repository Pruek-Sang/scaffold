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

_PDF_ROOM_CENTER_TOLERANCE_PT = 3.0
_PDF_ROOM_EDGE_TOLERANCE_PT = 4.0
_PDF_RUN_TAG = re.compile(
    r"SCAFFOLD-RUN:[^\r\n]+?:v\d+:run-"
    r"([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})(?=:exp-|\s|$)",
    re.IGNORECASE | re.ASCII,
)
_PDF_SHORT_RUN_REF = re.compile(r"\bREF:\s*([\da-f]{8})\b", re.IGNORECASE | re.ASCII)


def verify_pdf_overall_dimensions(
    pdf_bytes: bytes,
    source_maps: dict[str, dict[str, Any]],
    floor_numbers: list[str],
    floor_models: dict[str, dict[str, Any]],
    *,
    expected_design_run_id: str | None = None,
) -> list[str]:
    """Check plotted dimensions and, when supplied, the CAD run identity."""
    import pymupdf

    errors: list[str] = []
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except (pymupdf.FileDataError, ValueError) as exc:
        return [f"Floor-plan PDF cannot be opened: {exc}"]
    with document:
        expected_run = {expected_design_run_id.lower()} if expected_design_run_id is not None else None
        expected_short_ref = {expected_design_run_id[:8].lower()} if expected_design_run_id is not None else None
        if expected_run is not None:
            subject = (document.metadata or {}).get("subject") or ""
            if {match.lower() for match in _PDF_RUN_TAG.findall(subject)} != expected_run:
                errors.append("Floor-plan PDF design run differs from CAD or is absent in document metadata")
        if len(document) != len(floor_numbers):
            return [*errors, f"Floor-plan PDF has {len(document)} pages for {len(floor_numbers)} source floors"]
        for page_index, floor_number in enumerate(floor_numbers):
            page = document[page_index]
            page_text = page.get_text()
            if expected_run is not None:
                legacy_refs = {match.lower() for match in _PDF_RUN_TAG.findall(page_text)}
                short_refs = {match.lower() for match in _PDF_SHORT_RUN_REF.findall(page_text)}
                # The full UUID is checked in the subject. On paper, newer
                # exports carry its short reference and older ones carry the full tag.
                if ((legacy_refs and legacy_refs != expected_run)
                        or (short_refs and short_refs != expected_short_ref)
                        or not (legacy_refs or short_refs)):
                    errors.append(f"Floor {floor_number}: PDF design run differs from CAD or is absent on the sheet")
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
            witnesses: list[tuple[float, float, float, float]] = []
            for drawing in page.get_drawings():
                if "s" not in str(drawing.get("type", "")):
                    continue
                for item in drawing.get("items", []):
                    if item[0] == "l":
                        first, last = item[1], item[2]
                        segment = (first.x, first.y, last.x, last.y)
                        color = drawing.get("color") or ()
                        if (math.isclose(drawing.get("width") or 0, 0.32, abs_tol=0.001)
                                and len(color) == 3 and math.dist(color, (0.24, 0.32, 0.40)) < 0.002):
                            witnesses.append(segment)
                        else:
                            strokes.append(segment)

            labels: list[tuple[float, Any, tuple[float, float]]] = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    label = "".join(span["text"] for span in line["spans"]).strip()
                    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm", label, re.IGNORECASE)
                    if match:
                        labels.append((float(match.group(1)), line["bbox"], line["dir"]))

            matched_strokes: dict[str, tuple[float, float, float, float]] = {}
            for axis in ("width", "length"):
                dim_id = f"floor-{floor_number}-overall-{axis}"
                source = by_id.get(dim_id)
                if source is None:
                    errors.append(f"Floor {floor_number}: source {dim_id} missing")
                    continue
                expected = float(source["expected_mm"])
                tolerance = float(source.get("tolerance_mm", 1.0))
                plotted: list[
                    tuple[float, float, float, tuple[float, float, float, float]]
                ] = []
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
                            plotted.append(
                                (position, value, measured_mm, (sx, sy, ex, ey))
                            )
                outermost = min((row[0] for row in plotted), default=None)
                matching = [
                    stroke
                    for position, value, measured_mm, stroke in plotted
                    if outermost is not None
                    and math.isclose(position, outermost, abs_tol=0.2)
                    and math.isclose(value, expected, abs_tol=tolerance)
                    and math.isclose(measured_mm, expected, abs_tol=tolerance)
                ]
                if not matching:
                    errors.append(
                        f"Floor {floor_number}: PDF overall dimension {axis} "
                        "label/stroke/scale does not match source"
                    )
                else:
                    matched_strokes[axis] = matching[0]
            if len(matched_strokes) == 2:
                floor_model = floor_models.get(floor_number)
                if floor_model is None:
                    errors.append(f"Floor {floor_number}: drawing model is missing")
                else:
                    errors.extend(
                        _pdf_room_dimension_errors(
                            floor_number, floor_model, labels, matched_strokes, scale,
                            by_id, witnesses,
                        )
                    )
    return errors


def _room_bounds_mm(room: dict[str, Any]) -> tuple[float, float, float, float]:
    vertices = room.get("boundary_vertices") or []
    if vertices:
        xs: list[float] = []
        ys: list[float] = []
        for point in vertices:
            if isinstance(point, dict):
                xs.append(float(point["x_m"]) * 1000)
                ys.append(float(point["y_m"]) * 1000)
            else:
                xs.append(float(point[0]))
                ys.append(float(point[1]))
        return min(xs), min(ys), max(xs), max(ys)
    x = float(room.get("x") or 0) * 1000
    y = float(room.get("y") or 0) * 1000
    width = float(room.get("width_m") or room.get("width") or 0) * 1000
    length = float(room.get("length_m") or room.get("length") or 0) * 1000
    return x, y, x + width, y + length


def _pdf_room_dimension_errors(
    floor_number: str,
    floor_model: dict[str, Any],
    labels: list[tuple[float, Any, tuple[float, float]]],
    strokes: dict[str, tuple[float, float, float, float]],
    scale: int,
    source_dimensions: dict[str, dict[str, Any]],
    witnesses: list[tuple[float, float, float, float]],
) -> list[str]:
    rooms = floor_model.get("rooms") or []
    if not rooms:
        return [f"Floor {floor_number}: drawing model has no rooms"]
    room_bounds = [_room_bounds_mm(room) for room in rooms]
    xs = [value for left, _, right, _ in room_bounds for value in (left, right)]
    ys = [value for _, bottom, _, top in room_bounds for value in (bottom, top)]
    walls = floor_model.get("wall_segments") or []
    for wall in walls:
        xs.extend((float(wall["start_x_mm"]), float(wall["end_x_mm"])))
        ys.extend((float(wall["start_y_mm"]), float(wall["end_y_mm"])))
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    errors: list[str] = []
    for axis, actual in (("width", max_x - min_x), ("length", max_y - min_y)):
        source = source_dimensions[f"floor-{floor_number}-overall-{axis}"]
        if not math.isclose(actual, float(source["expected_mm"]), abs_tol=1):
            errors.append(f"Floor {floor_number}: drawing model overall {axis} differs from source")

    width_stroke = strokes["width"]
    length_stroke = strokes["length"]
    paper_left = min(width_stroke[0], width_stroke[2])
    paper_bottom = max(length_stroke[1], length_stroke[3])
    points_per_model_mm = 72 / 25.4 / scale
    unused = set(range(len(witnesses)))
    claimed: set[int] = set()

    def linked(anchor_x: float, anchor_y: float, expected: float, *, vertical: bool) -> bool:
        # Independently reconstruct the edge in PDF points from the frozen
        # source. Require actual plotted ink to connect it to one unique label.
        for index in sorted(unused):
            sx, sy, ex, ey = witnesses[index]
            if math.hypot(sx - anchor_x, sy - anchor_y) > 0.2:
                continue
            for number, (value, bbox, direction) in enumerate(labels):
                if number in claimed or not math.isclose(value, expected, abs_tol=1):
                    continue
                if not (direction[1] < -0.98 if vertical else direction[0] > 0.98):
                    continue
                dx = abs((bbox[0] + bbox[2]) / 2 - ex)
                dy = abs((bbox[1] + bbox[3]) / 2 - ey)
                # PDF font ink and font leading differ along the short axis.
                along, across = (dy, dx) if vertical else (dx, dy)
                if along <= 0.5 and across <= 2.0:
                    unused.remove(index)
                    claimed.add(number)
                    return True
        return False

    for room, (left, bottom, right, top) in zip(rooms, room_bounds, strict=True):
        if walls and all(
            math.isclose(actual, expected, abs_tol=1)
            for actual, expected in zip(
                (left, bottom, right, top), (min_x, min_y, max_x, max_y), strict=True
            )
        ):
            continue
        paper_x = paper_left + (left - min_x) * points_per_model_mm
        paper_top = paper_bottom - (top - min_y) * points_per_model_mm
        room_width = right - left
        room_length = top - bottom
        expected_width_x = paper_x + room_width * points_per_model_mm / 2
        expected_length_y = paper_top + room_length * points_per_model_mm / 2
        if witnesses:
            width_found = linked(expected_width_x, paper_top, room_width, vertical=False)
            length_found = linked(paper_x, expected_length_y, room_length, vertical=True)
        else:
            # Archived sheets without witness strokes use the original limits.
            width_found = any(
                direction[0] > 0.98
                and math.isclose(value, room_width, abs_tol=1)
                and abs((bbox[0] + bbox[2]) / 2 - expected_width_x) <= _PDF_ROOM_CENTER_TOLERANCE_PT
                and abs(bbox[3] - paper_top) <= _PDF_ROOM_EDGE_TOLERANCE_PT
                for value, bbox, direction in labels
            )
            length_found = any(
                direction[1] < -0.98
                and math.isclose(value, room_length, abs_tol=1)
                and abs(bbox[2] - paper_x) <= _PDF_ROOM_EDGE_TOLERANCE_PT
                and abs((bbox[1] + bbox[3]) / 2 - expected_length_y) <= _PDF_ROOM_CENTER_TOLERANCE_PT
                for value, bbox, direction in labels
            )
        for axis, found in (("width", width_found), ("length", length_found)):
            if not found:
                errors.append(
                    f"Floor {floor_number}: PDF room dimension {axis} missing at "
                    f"source room {room.get('id') or room.get('name')}"
                )
    if unused:
        errors.append(f"Floor {floor_number}: unmatched PDF room dimension leaders")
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
