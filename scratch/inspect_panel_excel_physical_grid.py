"""Read actual Excel PDF strokes, independently of XLSX track encoding."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import pymupdf
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/backend"))
from app.services.generators.electrical_panel_presentation import build_panel_presentation
from app.services.generators.electrical_panel_native_proof import _native_glyphs
from app.services.generators.electrical_model_proof import check_workbook_panel_source


MM_PER_POINT = 25.4 / 72
LIMIT_MM = 0.25


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_workbook_binding(source_root: Path, printed_root: Path,
                              row: dict, model: dict) -> None:
    books = {}
    for key, base in (("source", source_root / "input"), ("cached", printed_root)):
        name = row[key]
        if Path(name).name != name:
            raise ValueError(f"CAD_NATIVE_WORKBOOK_BINDING: invalid {key} filename")
        path = base / name
        if digest(path) != row[f"{key}_sha256"]:
            raise ValueError(f"CAD_NATIVE_WORKBOOK_BINDING: {key} bytes differ")
        books[key] = load_workbook(path)
    try:
        errors = check_workbook_panel_source(books["source"], model)
        if errors:
            raise ValueError("CAD_NATIVE_WORKBOOK_BINDING: source: " + "; ".join(errors))
        if books["source"].sheetnames != books["cached"].sheetnames:
            raise ValueError("CAD_NATIVE_WORKBOOK_BINDING: cached worksheet inventory differs")
        # Excel omits default page-setup attributes when saving. Do not assign
        # them back to manufacture an oracle PASS; PDF ink proves physical layout.
        for source in books["source"]:
            cached = books["cached"][source.title]
            if source.sheet_state != cached.sheet_state:
                raise ValueError(f"CAD_NATIVE_WORKBOOK_BINDING: cached {source.title}: visibility differs")
            for cells in source:
                for cell in cells:
                    other = cached[cell.coordinate]
                    if cell.value != other.value or cell.number_format != other.number_format:
                        raise ValueError(f"CAD_NATIVE_WORKBOOK_BINDING: cached {source.title}/"
                                         f"{cell.coordinate}: value/formula/format differs")
            for cells in cached:
                for cell in cells:
                    if cell.value is not None and source[cell.coordinate].value != cell.value:
                        raise ValueError(f"CAD_NATIVE_WORKBOOK_BINDING: cached {source.title}/"
                                         f"{cell.coordinate}: unexpected content")
    finally:
        for book in books.values():
            book.close()


def strokes(page: pymupdf.Page) -> list[tuple[str, float, float, float, float]]:
    result = []
    for draw in page.get_drawings():
        if draw["type"] == "f" and draw.get("fill") is not None and max(draw["fill"]) < 0.2:
            for item in draw["items"]:
                if item[0] != "re":
                    continue
                rect = item[1]
                if rect.width <= 1 and rect.height > 1:
                    result.append(("x", (rect.x0 + rect.x1) / 2 * MM_PER_POINT,
                                   rect.y0 * MM_PER_POINT, rect.y1 * MM_PER_POINT,
                                   rect.width / 2 * MM_PER_POINT))
                elif rect.height <= 1 and rect.width > 1:
                    result.append(("y", (rect.y0 + rect.y1) / 2 * MM_PER_POINT,
                                   rect.x0 * MM_PER_POINT, rect.x1 * MM_PER_POINT,
                                   rect.height / 2 * MM_PER_POINT))
        if draw["type"] not in {"s", "fs"} or draw.get("color") is None:
            continue
        if min(draw["color"]) > 0.95 or draw.get("stroke_opacity", 1) < 0.95:
            continue
        for item in draw["items"]:
            lines = []
            if item[0] == "l":
                lines.append((item[1], item[2]))
            elif item[0] == "re":
                rect = item[1]
                lines.extend([(rect.tl, rect.tr), (rect.tr, rect.br),
                              (rect.br, rect.bl), (rect.bl, rect.tl)])
            for start, end in lines:
                if abs(start.x - end.x) < 0.01:
                    result.append(("x", start.x * MM_PER_POINT,
                                   min(start.y, end.y) * MM_PER_POINT,
                                   max(start.y, end.y) * MM_PER_POINT,
                                   draw["width"] / 2 * MM_PER_POINT))
                elif abs(start.y - end.y) < 0.01:
                    result.append(("y", start.y * MM_PER_POINT,
                                   min(start.x, end.x) * MM_PER_POINT,
                                   max(start.x, end.x) * MM_PER_POINT,
                                   draw["width"] / 2 * MM_PER_POINT))
    return result


def edge_error(lines: list[tuple[str, float, float, float, float]], axis: str,
               position: float, low: float, high: float) -> tuple[float, bool]:
    matching = [(coordinate, start, end) for direction, coordinate, start, end, _ in lines
                if direction == axis and abs(coordinate - position) <= LIMIT_MM
                and end >= low - LIMIT_MM and start <= high + LIMIT_MM]
    if not matching:
        return float("inf"), False
    intervals = [(start, end) for _, start, end in matching]
    # Excel emits butt-ended centre lines plus dark filled grid rectangles.
    # Include actual perpendicular ink at junctions, not an increased tolerance.
    intervals.extend((coordinate - half_width, coordinate + half_width)
                     for direction, coordinate, start, end, half_width in lines
                     if direction != axis and start - LIMIT_MM <= position <= end + LIMIT_MM
                     and low - LIMIT_MM <= coordinate <= high + LIMIT_MM)
    cursor = low
    for start, end in sorted(intervals):
        if end < cursor:
            continue
        if start > cursor + LIMIT_MM:
            return min(abs(position - value[0]) for value in matching), False
        cursor = max(cursor, end)
        if cursor >= high - LIMIT_MM:
            return min(abs(position - value[0]) for value in matching), True
    return min(abs(position - value[0]) for value in matching), False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--printed-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--numeric-ink", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Preserve prior metrology receipt")
    receipt = json.loads((args.printed_root / "excel-print-receipt.json").read_text(encoding="utf-8-sig"))
    results, errors, workbook_bindings = [], [], []
    for scenario, prefix in [("canonical", "PT-CAD-QC-001"), ("A", "PT-P28H-A")]:
        package = args.source_root / "input" / f"{prefix}_FLR-PLAN-DXF_local.zip"
        with zipfile.ZipFile(package) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            proof = archive.read(manifest["panel_schedule"]["proof"])
            if hashlib.sha256(proof).hexdigest() != manifest["panel_schedule"]["sha256"]:
                raise ValueError("Frozen panel source hash differs")
            model = json.loads(proof)
        # Shared paper-cell contract is the expected layout, not the quantizer
        # under test. This reader does not certify recipe/detail completeness.
        expected = build_panel_presentation(model, "Phase 28 MEP House")
        pdf = args.printed_root / f"{scenario}-LOAD-SCHEDULE.pdf"
        row = next(item for item in receipt["rows"] if item["pdf"] == pdf.name)
        if digest(pdf) != row["pdf_sha256"]:
            raise ValueError("Printed PDF hash differs")
        validate_workbook_binding(args.source_root, args.printed_root, row, model)
        workbook_bindings.append({"scenario": scenario, "source_sha256": row["source_sha256"],
                                  "cached_sha256": row["cached_sha256"],
                                  "source_model_hash": model["model_hash"]})
        with pymupdf.open(pdf) as doc:
            for printed_page in doc:
                dimensions = [printed_page.rect.width * MM_PER_POINT,
                              printed_page.rect.height * MM_PER_POINT]
                if max(abs(actual - expected) for actual, expected in zip(dimensions, [420, 297])) > LIMIT_MM:
                    errors.append({"code": "CAD_NATIVE_PAPER_SIZE", "scenario": scenario,
                                   "pdf_page": printed_page.number + 1, "expected_mm": [420, 297],
                                   "observed_mm": dimensions})
            for number, page in enumerate(expected.pages):
                actual = strokes(doc[number])
                maximum, checked = 0.0, 0
                numeric_checks = []
                glyphs = []
                if args.numeric_ink:
                    try:
                        glyphs = _native_glyphs(doc[number])
                    except (ValueError, KeyError) as exc:
                        errors.append({"code": "CAD_NATIVE_FONT_UNPROVEN", "scenario": scenario,
                                       "sheet": page.sheet_id, "reason": str(exc)})
                for cell in page.cells:
                    y = 297 - cell.top
                    for axis, position, low, high in [
                        ("x", cell.x, y, y + cell.height),
                        ("x", cell.x + cell.width, y, y + cell.height),
                        ("y", y, cell.x, cell.x + cell.width),
                        ("y", y + cell.height, cell.x, cell.x + cell.width),
                    ]:
                        error, covered = edge_error(actual, axis, position, low, high)
                        checked += 1
                        if not covered:
                            errors.append({"code": "CAD_PRINT_METROLOGY", "scenario": scenario,
                                           "sheet": page.sheet_id, "field": cell.field,
                                           "circuit_id": cell.circuit_id, "axis": axis,
                                           "expected_mm": position, "reason": "missing/displaced/broken grid edge"})
                        else:
                            maximum = max(maximum, error)
                    if args.numeric_ink and cell.numeric:
                        expected_bounds = [cell.x, y, cell.x + cell.width, y + cell.height]
                        bounds = []
                        for axis, position in zip(["x", "y", "x", "y"], expected_bounds):
                            positions = [coordinate for direction, coordinate, _, _, half_width in actual
                                         if direction == axis and half_width < 0.05
                                         and abs(coordinate - position) <= LIMIT_MM]
                            if not positions:
                                break
                            bounds.append(min(positions, key=lambda value: abs(value - position)))
                        identity = {"scenario": scenario, "sheet": page.sheet_id,
                                    "field": cell.field, "circuit_id": cell.circuit_id}
                        if len(bounds) != 4:
                            errors.append({**identity, "code": "CAD_NATIVE_CELL_GRID",
                                           "reason": "Actual numeric logical grid is unproven"})
                            continue
                        rect = pymupdf.Rect([value / MM_PER_POINT for value in bounds])
                        selected = sorted((glyph for glyph in glyphs if rect.contains(glyph["origin"])),
                                          key=lambda glyph: glyph["origin"][0])
                        text = "".join(glyph["text"] for glyph in selected).strip()
                        boxes = [glyph["ink"] for glyph in selected if glyph["ink"] is not None]
                        if text != cell.lines[0] or not boxes:
                            errors.append({**identity, "code": "CAD_NATIVE_CELL_TEXT",
                                           "expected": cell.lines[0], "observed": text})
                            continue
                        ink = pymupdf.Rect(min(box[0] for box in boxes), min(box[1] for box in boxes),
                                           max(box[2] for box in boxes), max(box[3] for box in boxes))
                        dx = ((ink.x0 + ink.x1) - (rect.x0 + rect.x1)) / 2 * MM_PER_POINT
                        dy = ((ink.y0 + ink.y1) - (rect.y0 + rect.y1)) / 2 * MM_PER_POINT
                        cap = min(glyph["cap_height_points"] for glyph in selected) * MM_PER_POINT
                        numeric_checks.append({**identity, "delta_mm": [dx, dy], "cap_height_mm": cap,
                                               "expected_text": cell.lines[0], "observed_text": text})
                        if max(abs(dx), abs(dy)) > 0.5:
                            errors.append({**identity, "code": "CAD_CELL_ALIGNMENT",
                                           "delta_mm": [dx, dy], "limit_mm": 0.5})
                        if cap < 2.5:
                            errors.append({**identity, "code": "CAD_TEXT_UNREADABLE",
                                           "cap_height_mm": cap, "minimum_mm": 2.5})
                results.append({"scenario": scenario, "sheet": page.sheet_id,
                                "edge_checks": checked, "maximum_edge_error_mm": maximum,
                                "numeric_ink_checks": numeric_checks,
                                "pdf_sha256": digest(pdf), "source_model_hash": model["model_hash"]})
    report = {"scope": "LOCAL_PANEL_GRID_AND_NUMERIC_INK" if args.numeric_ink else "LOCAL_PANEL_GRID_METROLOGY_ONLY", "limit_mm": LIMIT_MM,
              "verdict": "FAIL" if errors else "PASS", "results": results, "errors": errors,
              "workbook_bindings": workbook_bindings,
              "not_proven": (["glyph ink/centering"] if not args.numeric_ink else [])
              + ["descriptive text/occlusion", "support-sheet geometry", "live", "all-sheet completeness"]}
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report["verdict"], "sheets", len(results), "errors", len(errors))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
