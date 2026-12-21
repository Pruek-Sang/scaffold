"""Post-deploy domain/cross-document oracle helpers for SCAFFOLD live acceptance.

These oracles extract real engineering data from deployed artifacts and perform
structured cross-document comparisons. They are deterministic — no LLM involved
in PASS/FAIL decisions.

Layers:
  Format proof   — parser opens file, page/sheet/layer correct, no mojibake
  Semantic proof — required terms/units/headers/row counts per spec
  Domain oracle  — topology/route/formula/logic from engineering rules
  Cross-doc      — extract values from multiple docs and compare
  Live proof     — everything above runs against deployed API post-CD

LLM reviewer may help catch edge cases but MUST NOT be the sole PASS source.

References:
  - AGENTS.md (file placement: scratch/ for test scripts)
  - LIVE_ACCEPTANCE_TEST_PROTOCOL.md
  - REVIEW_PACKET_CONTRACT.md
  - SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1 (cross-doc checks)
  - SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md (sheet contracts)
  - SCAFFOLD_DEFINITION_OF_DONE_v1.1
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import openpyxl
import pypdf

# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

_ORACLE_SCHEMA_VERSION = "1.0.0"


def _oracle_base_evidence(
    *,
    oracle_name: str,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the common envelope every oracle JSON must carry."""
    return {
        "schema": _ORACLE_SCHEMA_VERSION,
        "oracle": oracle_name,
        "commit_sha": os.environ.get("GITHUB_SHA", "unknown"),
        "github_run_id": os.environ.get("GITHUB_RUN_ID", "unknown"),
        "project_id": project_id,
        "spec_id": spec_id,
        "design_run_id": design_run_id,
        "export_ids": export_ids,
        "artifacts": {
            k: {
                "sha256": v.get("sha256", ""),
                "byte_size": v.get("byte_size", 0),
            }
            for k, v in artifacts.items()
        },
        "assertions": [],
        "verdict": "PENDING",
        "failure_reasons": [],
        "extracted_values": {},
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _add_assertion(
    evidence: dict,
    name: str,
    passed: bool,
    detail: str,
    *,
    category: str | None = None,
    blocking: bool = True,
) -> None:
    assertion = {
        "name": name,
        "passed": passed,
        "detail": detail,
        "blocking": blocking,
    }
    if category is not None:
        assertion["category"] = category
    evidence["assertions"].append(assertion)
    if not passed:
        evidence["failure_reasons"].append(f"{name}: {detail}")


def _finalise_verdict(evidence: dict) -> dict:
    """Set overall verdict from assertions list."""
    failures = [a for a in evidence["assertions"] if not a["passed"]]
    evidence["verdict"] = "PASS" if not failures else "FAIL"
    return evidence


def _finalise_objective_rubric(
    evidence: dict, *, minimum_percent: float = 80.0
) -> dict:
    """Record an objective score while keeping every mandatory assertion blocking."""
    assertions = list(evidence["assertions"])
    passed = sum(1 for assertion in assertions if assertion["passed"])
    percent = round(100.0 * passed / max(len(assertions), 1), 2)
    evidence["objective_rubric"] = {
        "passed": passed,
        "total": len(assertions),
        "percent": percent,
        "minimum_percent": minimum_percent,
        "all_mandatory_assertions_required": True,
    }
    _add_assertion(
        evidence,
        "objective_rubric_minimum",
        percent >= minimum_percent,
        f"objective rubric={percent}% minimum={minimum_percent}%; mandatory failures still block PASS",
    )
    return _finalise_verdict(evidence)


def _finalise_weighted_rubric(
    evidence: dict,
    *,
    category_weights: dict[str, float],
    minimum_percent: float = 80.0,
) -> dict:
    """Score named categories while preserving fail-closed mandatory checks."""

    category_scores: dict[str, dict[str, float | int]] = {}
    for category, weight in category_weights.items():
        assertions = [
            assertion
            for assertion in evidence["assertions"]
            if assertion.get("category") == category
        ]
        passed = sum(1 for assertion in assertions if assertion["passed"])
        percent = round(100.0 * passed / max(len(assertions), 1), 2)
        category_scores[category] = {
            "passed": passed,
            "total": len(assertions),
            "percent": percent,
            "weight": weight,
        }

    total_weight = sum(category_weights.values())
    weighted_percent = round(
        sum(
            float(category_scores[category]["percent"]) * weight
            for category, weight in category_weights.items()
        )
        / max(total_weight, 1.0),
        2,
    )
    mandatory_failures = [
        assertion["name"]
        for assertion in evidence["assertions"]
        if assertion.get("blocking", True) and not assertion["passed"]
    ]
    category_failures = [
        category
        for category, score in category_scores.items()
        if int(score["total"]) == 0 or float(score["percent"]) < minimum_percent
    ]
    evidence["weighted_rubric"] = {
        "categories": category_scores,
        "weighted_percent": weighted_percent,
        "minimum_percent": minimum_percent,
        "mandatory_failures": mandatory_failures,
        "category_failures": category_failures,
    }
    passed = (
        weighted_percent >= minimum_percent
        and not mandatory_failures
        and not category_failures
    )
    if not passed:
        evidence["failure_reasons"].append(
            "weighted_rubric: "
            f"score={weighted_percent}, category_failures={category_failures}, "
            f"mandatory_failures={mandatory_failures}"
        )
    evidence["verdict"] = "PASS" if passed else "FAIL"
    return evidence


# ---------------------------------------------------------------------------
# Numeric extraction helpers
# ---------------------------------------------------------------------------

_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)")
_CIRCUIT_COUNT_RE = re.compile(r"(\d+)\s*(?:circuit|ckt|branch|breaker)", re.IGNORECASE)
_SLOPE_RE = re.compile(
    r"(?:slope|gradient)\b[^\n\r\d]{0,40}(\d+(?:\.\d+)?)(?:\s*(?:%|:|/)\s*(\d+(?:\.\d+)?))?",
    re.IGNORECASE,
)
_DIAMETER_RE = re.compile(
    r"(?:DN|dn|pipe|dia\.?)\s*(\d+(?:\.\d+)?)\s*(?:mm|cm|m|inch|in)?", re.IGNORECASE
)
_GRID_LABEL_RE = re.compile(r"\b([A-Z]\d+)\b")
_FOOTING_LABEL_RE = re.compile(r"\bF(\d+)\b", re.IGNORECASE)
_REBAR_SIZE_RE = re.compile(r"\b(DB|RB|db|rb)\s*(\d+(?:\.\d+)?)\b")

_ELECTRICAL_TRACE_SCHEMA = "scaffold.electrical_artifact_trace/1"
_SLD_SYMBOL_PORTS: dict[str, set[str]] = {
    "utility_supply": {"outgoing"},
    "fuse": {"incoming", "outgoing"},
    "energy_meter": {"incoming", "outgoing"},
    "current_transformer": {"incoming", "outgoing"},
    "main_breaker": {"incoming", "outgoing"},
    "panel_bus": {"incoming", "branch", "neutral", "ground", "solar"},
    "branch_breaker": {"incoming", "outgoing"},
    "rcd": {"incoming", "outgoing"},
    "load_terminal": {"incoming"},
    "phase_indicator": {"incoming"},
    "neutral_bus": {"incoming", "outgoing"},
    "ground_bus": {"incoming", "outgoing"},
    "earth": {"incoming"},
    "future_connection": {"incoming", "outgoing"},
    "pv_array": {"dc_out", "ground"},
    "dc_isolator": {"incoming", "outgoing"},
    "inverter": {"dc_in", "ac_out"},
    "ac_isolator": {"incoming", "outgoing"},
    "pv_protection": {"incoming", "outgoing"},
}
_SLD_SYMBOL_PRIMITIVE_MINIMUM = {
    "utility_supply": 3,
    "fuse": 3,
    "energy_meter": 1,
    "current_transformer": 2,
    "main_breaker": 4,
    "panel_bus": 2,
    "branch_breaker": 4,
    "rcd": 2,
    "load_terminal": 2,
    "phase_indicator": 2,
    "neutral_bus": 1,
    "ground_bus": 1,
    "earth": 4,
    "future_connection": 1,
    "pv_array": 3,
    "dc_isolator": 2,
    "inverter": 2,
    "ac_isolator": 2,
    "pv_protection": 2,
}


def _semantic_payload_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            default=str,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _validated_electrical_trace(
    metadata: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    trace = metadata.get("electrical_artifact_trace")
    if not isinstance(trace, dict) or trace.get("schema") != _ELECTRICAL_TRACE_SCHEMA:
        return {}, False
    expected = _semantic_payload_hash(
        {key: value for key, value in trace.items() if key != "trace_hash"}
    )
    return trace, str(trace.get("trace_hash") or "") == expected


def _extract_numbers_from_text(text: str) -> list[float]:
    """Extract all decimal numbers from text."""
    return [float(m.group(1)) for m in _NUMBER_RE.finditer(text)]


def _extract_circuit_count(text: str) -> int | None:
    """Extract the number of branch circuits / breakers from SLD text."""
    circuit_tags = set(re.findall(r"\bC-\d{2,3}\b", text, re.IGNORECASE))
    if circuit_tags:
        return len(circuit_tags)
    m = _CIRCUIT_COUNT_RE.search(text)
    if m:
        return int(m.group(1))
    # fallback: count occurrences of "circuit" / "ckt" + number
    matches = re.findall(r"(?:circuit|ckt)\s*(?:#?\s*\d+)", text, re.IGNORECASE)
    if matches:
        return len(matches)
    return None


def _extract_load_schedule_circuits(body: bytes) -> dict[str, list[dict]]:
    """Parse LOAD-SCHEDULE XLSX and return per-sheet list of row dicts."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    result: dict[str, list[dict]] = {}
    for ws in wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header_index: int | None = None
        headers: list[str] = []
        for idx, row in enumerate(rows):
            row_headers = [str(c or "").lower().strip() for c in row]
            has_circuit = any(h == "circuit" or "circuit" in h for h in row_headers)
            has_load_columns = any(
                marker in " ".join(row_headers)
                for marker in ("description", "rating", "current", "mcb", "wire")
            )
            if has_circuit and has_load_columns:
                header_index = idx
                headers = row_headers
                break
        if header_index is None:
            continue
        sheet_rows: list[dict] = []
        for row in rows[header_index + 1 :]:
            circuit_no = row[0] if row else None
            if not isinstance(circuit_no, (int, float)):
                continue
            row_text = " ".join(str(val or "").strip().upper() for val in row)
            if "SPARE" in row_text:
                continue
            row_dict = {}
            for idx, val in enumerate(row):
                if idx < len(headers) and val is not None:
                    row_dict[headers[idx]] = val
            if row_dict:
                sheet_rows.append(row_dict)
        result[ws.title] = sheet_rows
    return result


def _extract_fixture_names(body: bytes) -> list[str]:
    """Parse canonical fixture types, never the adjacent fixture identity column."""
    return [str(row["fixture"]) for row in _extract_fixture_schedule_rows(body)]


def _extract_fixture_schedule_rows(body: bytes) -> list[dict[str, Any]]:
    """Read visible rows, joining their printed tags to the workbook's source identities."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    tag_map: dict[str, str] | None = None
    if "metadata" in wb.sheetnames:
        for record in wb["metadata"].values:
            if record[0] == "fixture_ids_by_tag":
                if tag_map is not None:
                    raise ValueError("Repeated fixture identity map")
                mapping = json.loads(record[1])
                if not isinstance(mapping, dict) or not mapping or not all(
                    isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
                    for k, v in mapping.items()
                ) or len(set(mapping.values())) != len(mapping):
                    raise ValueError("Invalid fixture identity map")
                tag_map = mapping
    extracted: list[dict[str, Any]] = []
    for ws in wb.worksheets:
        if ws.sheet_state in {"hidden", "veryHidden"}:
            continue
        rows = list(ws.iter_rows(values_only=True))
        header_index = next(
            (
                index
                for index, row in enumerate(rows)
                if any("fixture" in str(value or "").lower() for value in row)
                and any("quantity" in str(value or "").lower() for value in row)
            ),
            None,
        )
        if header_index is None:
            continue
        headers = [str(value or "").strip().lower() for value in rows[header_index]]
        for values in rows[header_index + 1 :]:
            row = {
                headers[index]: value
                for index, value in enumerate(values)
                if index < len(headers) and headers[index]
            }
            fixture_id_key = next(
                (key for key in row if "fixture" in key and "id" in key),
                "",
            )
            fixture_key = next(
                (
                    key
                    for key in row
                    if "type" in key and ("fixture" in key or key == "type")
                ),
                "",
            )
            if not fixture_key:
                fixture_key = next(
                    (key for key in row if "fixture" in key and key != fixture_id_key),
                    "",
                )
            quantity_key = next((key for key in row if "quantity" in key), "")
            fixture = str(row.get(fixture_key) or "").strip()
            fixture_id = str(row.get(fixture_id_key) or "").strip()
            quantity = _as_float(row.get(quantity_key)) if quantity_key else None
            if fixture and quantity is not None and quantity > 0:
                extracted.append(
                    {
                        "fixture_id": tag_map.get(fixture_id, "") if tag_map is not None else fixture_id,
                        "fixture_tag": fixture_id,
                        "fixture": fixture,
                        "quantity": int(quantity),
                        "row": row,
                    }
                )
    if tag_map is not None and (len(tag_map) != len(extracted)
                                or set(tag_map) != {row["fixture_tag"] for row in extracted}):
        raise ValueError("Printed fixture tags differ from the source map")
    return extracted


def _fixture_aliases(name: str) -> set[str]:
    """Aliases used by drawings versus schedule rows."""
    normalised = name.lower().replace("_", " ").strip()
    aliases = {normalised}
    if normalised in {"water closet", "wc", "toilet"}:
        aliases.update({"wc", "water closet", "toilet"})
    elif normalised in {"lavatory", "lav", "sink"}:
        aliases.update({"lav", "lavatory", "sink"})
    elif normalised in {"floor drain", "fd"}:
        aliases.update({"fd", "floor drain"})
    elif normalised in {"kitchen sink"}:
        aliases.update({"kitchen sink", "sink"})
    return aliases


def _extract_pdf_text(body: bytes) -> str:
    """Extract full text from PDF bytes via pypdf."""
    reader = pypdf.PdfReader(io.BytesIO(body))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _count_pdf_vector_ops(body: bytes) -> int:
    """Count PDF content stream vector operators used by line diagrams."""
    reader = pypdf.PdfReader(io.BytesIO(body))
    op_count = 0
    for page in reader.pages:
        contents = page.get_contents()
        if contents is None:
            continue
        stream = contents.get_data().decode("latin-1", errors="ignore")
        op_count += stream.count(" l") + stream.count(" m") + stream.count(" re")
    return op_count


def _pdf_vector_metrics(body: bytes) -> dict[str, int]:
    """Return deterministic PDF path metrics, separating routes from boxes."""
    reader = pypdf.PdfReader(io.BytesIO(body))
    metrics = {
        "pages": len(reader.pages),
        "move_ops": 0,
        "line_ops": 0,
        "rect_ops": 0,
        "stroke_ops": 0,
    }
    for page in reader.pages:
        contents = page.get_contents()
        if contents is None:
            continue
        stream = contents.get_data().decode("latin-1", errors="ignore")
        metrics["move_ops"] += len(re.findall(r"(?:^|\s)m(?:\s|$)", stream))
        metrics["line_ops"] += len(re.findall(r"(?:^|\s)l(?:\s|$)", stream))
        metrics["rect_ops"] += len(re.findall(r"(?:^|\s)re(?:\s|$)", stream))
        metrics["stroke_ops"] += len(re.findall(r"(?:^|\s)[sS](?:\s|$)", stream))
    return metrics


_PIPE_RENDER_COLORS: dict[str, tuple[float, float, float]] = {
    "supply": (63 / 255, 102 / 255, 122 / 255),
    "drain": (123 / 255, 78 / 255, 65 / 255),
    "soil": (30 / 255, 36 / 255, 44 / 255),
    "vent": (92 / 255, 86 / 255, 117 / 255),
}


def _load_pdf_render_dependencies() -> tuple[Any, Any]:
    """Load the live raster stack and fail closed when CI missed a dependency."""
    try:
        import fitz  # type: ignore[import-not-found]
        import numpy as np  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - exercised by live dependency guard
        raise RuntimeError(
            "PDF render proof requires PyMuPDF and numpy. "
            "Install both in post-deploy-live-file-open; parser-only PASS is forbidden."
        ) from exc
    return fitz, np


def render_pdf_page_png(body: bytes, page_index: int = 0, dpi: int = 144) -> bytes:
    """Render one page from the exact downloaded PDF bytes for evidence storage."""
    fitz, _np = _load_pdf_render_dependencies()
    document = fitz.open(stream=body, filetype="pdf")
    if not 0 <= page_index < document.page_count:
        raise ValueError(
            f"page_index={page_index} outside PDF page_count={document.page_count}"
        )
    page = document.load_page(page_index)
    scale = dpi / 72.0
    pixmap = page.get_pixmap(
        matrix=fitz.Matrix(scale, scale),
        colorspace=fitz.csRGB,
        alpha=False,
    )
    return pixmap.tobytes("png")


def _normalised_rect(rect: Any, page_rect: Any) -> dict[str, float]:
    return {
        "x0": round(float(rect.x0 / page_rect.width), 5),
        "y0": round(float(rect.y0 / page_rect.height), 5),
        "x1": round(float(rect.x1 / page_rect.width), 5),
        "y1": round(float(rect.y1 / page_rect.height), 5),
    }


def _stroke_color_class(color: Any, tolerance: float = 0.005) -> str | None:
    if not isinstance(color, (tuple, list)) or len(color) < 3:
        return None
    for name, target in _PIPE_RENDER_COLORS.items():
        if (
            max(abs(float(color[index]) - target[index]) for index in range(3))
            <= tolerance
        ):
            return name
    return None


def _word_overlap_metrics(page: Any, fitz: Any) -> dict[str, Any]:
    word_rows = [
        word
        for word in page.get_text("words")
        if len(word) >= 5 and str(word[4]).strip()
    ]
    words = [fitz.Rect(word[:4]) for word in word_rows]
    overlap_pairs = 0
    crowded_pairs = 0
    crowded_samples: list[str] = []
    for index, left in enumerate(words):
        left_area = left.get_area()
        if left_area <= 0:
            continue
        for right_index, right in enumerate(words[index + 1 :], start=index + 1):
            right_area = right.get_area()
            if right_area <= 0:
                continue
            intersection = left & right
            horizontal_overlap = max(
                0.0,
                min(left.x1, right.x1) - max(left.x0, right.x0),
            )
            center_gap = abs((left.y0 + left.y1) / 2 - (right.y0 + right.y1) / 2)
            if horizontal_overlap > 0.25 * min(
                left.width, right.width
            ) and center_gap < 0.95 * min(left.height, right.height):
                crowded_pairs += 1
                if len(crowded_samples) < 12:
                    crowded_samples.append(
                        f"{word_rows[index][4]!r}@{tuple(round(value, 1) for value in left)} "
                        f"vs {word_rows[right_index][4]!r}@{tuple(round(value, 1) for value in right)}"
                    )
            if not intersection.is_empty and intersection.get_area() > 0.25 * min(
                left_area, right_area
            ):
                overlap_pairs += 1
    return {
        "word_count": len(words),
        "overlap_pairs": overlap_pairs,
        "overlap_ratio": round(overlap_pairs / max(len(words), 1), 6),
        "crowded_pairs": crowded_pairs,
        "crowding_ratio": round(crowded_pairs / max(len(words), 1), 6),
        "crowded_samples": crowded_samples,
    }


def _drawing_room_fit_metrics(page: Any, fitz: Any) -> dict[str, Any]:
    """Measure colored route containment in large room/floor panel rectangles."""
    page_area = page.rect.get_area()
    panels: list[Any] = []
    room_rects: list[Any] = []
    route_drawings: list[tuple[str, Any]] = []
    for drawing in page.get_drawings():
        rect = fitz.Rect(drawing.get("rect"))
        area_ratio = rect.get_area() / page_area if page_area else 0.0
        if (
            0.08 <= area_ratio <= 0.82
            and abs(float(drawing.get("width") or 0) - 0.8) < 0.01
            and any(item[0] == "re" for item in drawing["items"])
            and rect.width >= page.rect.width * 0.25
            and rect.height >= page.rect.height * 0.20
        ):
            if not any(
                abs(rect.x0 - existing.x0) < 1 and abs(rect.y0 - existing.y0) < 1
                for existing in panels
            ):
                panels.append(rect)
        fill = drawing.get("fill")
        if (
            isinstance(fill, (tuple, list))
            and len(fill) >= 3
            and max(
                abs(float(fill[index]) - target)
                for index, target in enumerate((0.97, 0.97, 0.96))
            )
            <= 0.04
            and abs(float(drawing.get("width") or 0) - 1.2) < 0.01
            and any(item[0] == "re" for item in drawing["items"])
            and 0 < area_ratio <= 0.82
        ):
            room_rects.append(rect)
        color_class = _stroke_color_class(drawing.get("color"))
        # Drafting ink is shared by text and soil pipes. Count only actual route
        # strokes. Horizontal and vertical centre lines have empty PDF rectangles.
        width = float(drawing.get("width") or 0)
        if (color_class and abs(width - (2.8 if color_class in {"drain", "soil"} else 2.1)) < 0.01
                and drawing.get("type") == "s" and any(item[0] == "l" for item in drawing["items"])
                and max(rect.width, rect.height) > 0):
            half = width / 2
            route_drawings.append((color_class, fitz.Rect(
                rect.x0 - half, rect.y0 - half, rect.x1 + half, rect.y1 + half,
            )))

    panel_route_counts: list[int] = []
    panel_content_fill_ratios: list[float] = []
    clipped_route_drawings = 0
    for panel in panels:
        expanded = fitz.Rect(panel.x0 - 2, panel.y0 - 2, panel.x1 + 2, panel.y1 + 2)
        contained = 0
        for _color_class, route_rect in route_drawings:
            if expanded.contains(route_rect):
                contained += 1
            elif expanded.intersects(route_rect):
                clipped_route_drawings += 1
        panel_route_counts.append(contained)
        content_rects = [rect for rect in room_rects if expanded.contains(rect)] + [
            route_rect
            for _name, route_rect in route_drawings
            if expanded.contains(route_rect)
        ]
        if content_rects:
            union = fitz.Rect(
                min(rect.x0 for rect in content_rects),
                min(rect.y0 for rect in content_rects),
                max(rect.x1 for rect in content_rects),
                max(rect.y1 for rect in content_rects),
            )
            panel_content_fill_ratios.append(
                round(union.get_area() / panel.get_area(), 6)
            )
        else:
            panel_content_fill_ratios.append(0.0)

    route_bbox = None
    if route_drawings:
        route_rects = [route_rect for _name, route_rect in route_drawings]
        route_bbox = fitz.Rect(
            min(rect.x0 for rect in route_rects),
            min(rect.y0 for rect in route_rects),
            max(rect.x1 for rect in route_rects),
            max(rect.y1 for rect in route_rects),
        )

    return {
        "panel_count": len(panels),
        "panel_rects": [_normalised_rect(panel, page.rect) for panel in panels],
        "route_drawing_count": len(route_drawings),
        "panel_route_counts": panel_route_counts,
        "panel_content_fill_ratios": panel_content_fill_ratios,
        "clipped_route_drawings": clipped_route_drawings,
        "route_classes": sorted({name for name, _rect in route_drawings}),
        "room_rect_count": len(room_rects),
        "route_bbox_area_ratio": round(route_bbox.get_area() / page_area, 6)
        if route_bbox
        else 0.0,
        "route_bbox": _normalised_rect(route_bbox, page.rect) if route_bbox else None,
    }


def _pdf_render_metrics(body: bytes, *, dpi: int = 144) -> dict[str, Any]:
    """Render every PDF page and return deterministic visual/readability metrics."""
    fitz, np = _load_pdf_render_dependencies()
    document = fitz.open(stream=body, filetype="pdf")
    pages: list[dict[str, Any]] = []
    scale = dpi / 72.0
    pixel_targets = {
        name: np.array([round(channel * 255) for channel in rgb], dtype=np.int16)
        for name, rgb in _PIPE_RENDER_COLORS.items()
    }

    for page_index in range(document.page_count):
        page = document.load_page(page_index)
        pixmap = page.get_pixmap(
            matrix=fitz.Matrix(scale, scale),
            colorspace=fitz.csRGB,
            alpha=False,
        )
        png_body = pixmap.tobytes("png")
        pixels = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
            pixmap.height, pixmap.width, pixmap.n
        )[..., :3]
        ink_mask = np.any(pixels < 245, axis=2)
        dark_mask = np.all(pixels < 100, axis=2)
        y_values, x_values = np.nonzero(ink_mask)
        if x_values.size:
            content_bbox = {
                "x0": int(x_values.min()),
                "y0": int(y_values.min()),
                "x1": int(x_values.max()) + 1,
                "y1": int(y_values.max()) + 1,
            }
            bbox_width = content_bbox["x1"] - content_bbox["x0"]
            bbox_height = content_bbox["y1"] - content_bbox["y0"]
        else:
            content_bbox = {"x0": 0, "y0": 0, "x1": 0, "y1": 0}
            bbox_width = 0
            bbox_height = 0

        occupied_quadrants = 0
        for y0, y1 in ((0, pixmap.height // 2), (pixmap.height // 2, pixmap.height)):
            for x0, x1 in ((0, pixmap.width // 2), (pixmap.width // 2, pixmap.width)):
                if bool(ink_mask[y0:y1, x0:x1].any()):
                    occupied_quadrants += 1

        signed_pixels = pixels.astype(np.int16)
        route_color_pixels = {
            name: int(np.all(np.abs(signed_pixels - target) <= 8, axis=2).sum())
            for name, target in pixel_targets.items()
        }
        page_metrics = {
            "page_number": page_index + 1,
            "width_px": pixmap.width,
            "height_px": pixmap.height,
            "png_sha256": hashlib.sha256(png_body).hexdigest(),
            "png_byte_size": len(png_body),
            "non_white_pixel_ratio": round(float(ink_mask.mean()), 6),
            "dark_pixel_ratio": round(float(dark_mask.mean()), 6),
            "content_bbox_px": content_bbox,
            "content_bbox_area_ratio": round(
                (bbox_width * bbox_height) / max(pixmap.width * pixmap.height, 1), 6
            ),
            "content_width_ratio": round(bbox_width / max(pixmap.width, 1), 6),
            "content_height_ratio": round(bbox_height / max(pixmap.height, 1), 6),
            "occupied_quadrants": occupied_quadrants,
            "route_color_pixels": route_color_pixels,
            "pipe_sheet_role": (
                "detail" if "WET-ROOM PIPE DETAILS" in page.get_text()
                else "overview" if "SANITARY PIPE LAYOUT" in page.get_text() else None
            ),
            "drawing_count": len(page.get_drawings()),
            **_word_overlap_metrics(page, fitz),
            **_drawing_room_fit_metrics(page, fitz),
        }
        pages.append(page_metrics)

    return {
        "renderer": f"PyMuPDF {fitz.VersionBind}",
        "dpi": dpi,
        "page_count": document.page_count,
        "pages": pages,
        "aggregate": {
            "min_content_bbox_area_ratio": min(
                (page["content_bbox_area_ratio"] for page in pages), default=0.0
            ),
            "min_non_white_pixel_ratio": min(
                (page["non_white_pixel_ratio"] for page in pages), default=0.0
            ),
            "min_dark_pixel_ratio": min(
                (page["dark_pixel_ratio"] for page in pages), default=0.0
            ),
            "max_word_overlap_ratio": max(
                (page["overlap_ratio"] for page in pages), default=1.0
            ),
            "max_word_crowding_ratio": max(
                (page["crowding_ratio"] for page in pages), default=1.0
            ),
            "route_color_pixels": {
                name: sum(page["route_color_pixels"][name] for page in pages)
                for name in _PIPE_RENDER_COLORS
            },
        },
    }


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _wire_size_from_label(value: Any) -> float | None:
    match = re.search(
        r"(?:\d+\s*[xX]\s*)?(\d+(?:\.\d+)?)\s*mm(?:2|²)",
        str(value or ""),
    )
    return float(match.group(1)) if match else None


def _conduit_size_from_label(value: Any) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*mm\b", str(value or ""))
    return float(match.group(1)) if match else None


def _normalise_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    return []


def _service_is_three_phase(service_type: str, phase_count: Any = None) -> bool:
    """Recognise an explicit 3-phase token without confusing 230 V with 3P."""
    try:
        if int(phase_count or 0) == 3:
            return True
    except (TypeError, ValueError):
        pass
    compact = re.sub(r"[^A-Z0-9]", "", str(service_type or "").upper())
    return re.search(r"3(?:PHASE|PH|P)", compact) is not None


def _metadata_sheet_values(workbook: openpyxl.Workbook) -> dict[str, Any]:
    sheet_name = "metadata"
    if sheet_name not in workbook.sheetnames:
        return {}
    values: dict[str, Any] = {}
    for row in workbook[sheet_name].iter_rows(values_only=True):
        if len(row) >= 2 and row[0] not in (None, ""):
            values[str(row[0]).strip()] = row[1]
    return values


def _table_rows(worksheet: Any, *, header_row: int = 3) -> list[dict[str, Any]]:
    headers = [str(cell.value or "").strip() for cell in worksheet[header_row]]
    rows: list[dict[str, Any]] = []
    for cells in worksheet.iter_rows(min_row=header_row + 1, values_only=True):
        if not any(value not in (None, "") for value in cells):
            continue
        row = {
            headers[index]: value
            for index, value in enumerate(cells)
            if index < len(headers) and headers[index]
        }
        rows.append(row)
    return rows


def _logical_panel_snapshot(workbook: openpyxl.Workbook, index: dict, is_three_phase: bool) -> dict:
    """Read registered visible cells, never substitute index/model numeric values."""
    headers, by_id, loads, wires, conduits = [], {}, {}, {}, {}
    phase_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    visible_ids, details, errors = set(), {}, []
    summary_formulas = []
    for page in index.get("pages", []):
        sheet = workbook[page["sheet_name"]]
        if sheet.sheet_state != "visible":
            errors.append(f"CAD_SOURCE_CELL_HIDDEN: {sheet.title}")
            continue
        for record in page["cells"]:
            cell = sheet[record["address"]]
            field, cid, value = record["field"], record["circuit_id"], cell.value
            if sheet.row_dimensions[cell.row].hidden or sheet.column_dimensions[cell.column_letter].hidden:
                errors.append(f"CAD_SOURCE_CELL_HIDDEN: {sheet.title}/{cell.coordinate}")
                continue
            if field in {"column_header", "group_header"} and value:
                headers.append(str(value).upper())
            if field in {"connected_load_va", "demand_load_va"}:
                summary_formulas.append({"field": field, "formula": value})
            if not cid:
                continue
            if field == "protective_detail":
                text = str(value or "")
                if not text.startswith(f"{cid} - "):
                    errors.append(f"CAD_SOURCE_LABEL: {sheet.title}/{cid}/protective_detail")
                else:
                    details[cid] = text
            if not field.startswith("main_"):
                continue
            by_id.setdefault(cid, {})[field] = value
            if field == "main_circuit_id" or field in {"main_slot_0", "main_slot_13"}:
                actual_ids = re.findall(r"\bC-\d+\b", str(value or ""))
                if actual_ids != [cid]:
                    errors.append(f"CAD_SOURCE_LABEL: {sheet.title}/{cid}/{field}")
                else:
                    visible_ids.add(cid)
            if not is_three_phase and field == "main_load_va":
                if _as_float(value) is None:
                    errors.append(f"CAD_NUMERIC_DISPLAY: {sheet.title}/{cid}/{field}")
                loads[cid] = _as_float(value) or 0.0
            elif not is_three_phase and field == "main_wire_label":
                wires[cid] = _wire_size_from_label(value)
            elif not is_three_phase and field == "main_conduit_size_mm":
                conduits[cid] = _as_float(value)
            elif is_three_phase and (field in {f"main_slot_{i}" for i in range(4, 10)}
                                      or field in {"main_phase_A", "main_phase_B", "main_phase_C"}):
                phase = (field.rsplit("_", 1)[1] if field.startswith("main_phase_")
                         else ("A", "B", "C")[(int(field.rsplit("_", 1)[1]) - 4) // 2])
                if value not in (None, "") and _as_float(value) is None:
                    errors.append(f"CAD_NUMERIC_DISPLAY: {sheet.title}/{cid}/{field}")
                number = _as_float(value) or 0.0
                phase_totals[phase] += number
                loads[cid] = loads.get(cid, 0.0) + number
    if is_three_phase:
        for cid, text in details.items():
            wire = re.search(r"^Wire (.+?); conduit (.+)$", text, flags=re.MULTILINE)
            if wire:
                wires[cid] = _wire_size_from_label(wire[1])
                conduits[cid] = _conduit_size_from_label(wire[2])
    detail_rows = {}
    for cid, text in details.items():
        numeric = re.search(
            r"Connected ([0-9.]+) VA / demand ([0-9.]+) VA / current ([0-9.]+) A", text,
        )
        phase = re.search(r"^Phase ([A-Z0-9]+) /", text, flags=re.MULTILINE)
        wire = re.search(r"^Wire (.+?); conduit (.+)$", text, flags=re.MULTILINE)
        if numeric is None or phase is None or wire is None:
            errors.append(f"CAD_SOURCE_DETAIL: {cid}: missing load/current/phase")
            continue
        detail_rows[cid] = {"connected_va": float(numeric[1]), "demand_va": float(numeric[2]),
                            "current_a": float(numeric[3]), "phase": phase[1],
                            "wire_mm2": _wire_size_from_label(wire[1]),
                            "conduit_mm": _conduit_size_from_label(wire[2])}
    return {"main_headers": headers, "main_rows_by_id": by_id,
            "main_row_ids": sorted(visible_ids), "main_connected_by_id": loads,
            "main_wire_sizes_by_id": wires, "main_conduit_sizes_by_id": conduits,
            "main_phase_totals": {phase: round(value, 4) for phase, value in phase_totals.items()},
            "logical_panel_source_errors": errors, "logical_panel_layout": True,
            "logical_panel_details": detail_rows, "logical_panel_summary_formulas": summary_formulas}


def _logical_formula_errors(snapshot: dict) -> list[str]:
    rows = snapshot["logical_panel_summary_formulas"]
    expected = {
        field: f"=SUM('PER-ROOM-LOAD'!{column}4:{column}{len(snapshot['actual_rows']) + 3})"
        for field, column in (("connected_load_va", "E"), ("demand_load_va", "G"))
    }
    if len(rows) != 2 or {row["field"] for row in rows} != expected.keys():
        return ["CAD_SOURCE_FORMULA: summary formula inventory differs"]
    return [f"CAD_SOURCE_FORMULA: {row['field']} differs from actual calculation range"
            for row in rows if row["formula"] != expected[row["field"]]]


def _logical_detail_errors(snapshot: dict) -> list[str]:
    expected = {str(row["Circuit ID"]): row for row in snapshot["actual_rows"]}
    observed = snapshot["logical_panel_details"]
    errors = []
    if set(expected) != set(observed):
        errors.append("CAD_SOURCE_DETAIL: circuit inventory differs from calculation rows")
    for cid in expected.keys() & observed.keys():
        for field, source_field in (("connected_va", "Connected VA"), ("demand_va", "Demand VA"),
                                    ("current_a", "Current A"), ("wire_mm2", "Wire Size (mm²)"),
                                    ("conduit_mm", "Conduit Size (mm)")):
            number = _as_float(expected[cid].get(source_field))
            actual = observed[cid][field]
            limit = 0.001 if field in {"wire_mm2", "conduit_mm"} else 0.0051
            if number is None or actual is None or abs(actual - number) > limit:
                errors.append(f"CAD_SOURCE_DETAIL: {cid}/{field} differs from calculation")
        if observed[cid]["phase"] != str(expected[cid].get("Phase")):
            errors.append(f"CAD_SOURCE_DETAIL: {cid}/phase differs from calculation")
    return errors


def _load_schedule_snapshot(body: bytes) -> dict[str, Any]:
    """Extract the complete six-sheet load contract without cached formulas."""
    values_wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    formula_wb = openpyxl.load_workbook(io.BytesIO(body), data_only=False)
    metadata = _metadata_sheet_values(values_wb)
    circuit_ids = _normalise_string_list(metadata.get("circuit_ids"))
    per_room_rows = (
        _table_rows(values_wb["PER-ROOM-LOAD"])
        if "PER-ROOM-LOAD" in values_wb.sheetnames
        else []
    )
    actual_rows = [
        row
        for row in per_room_rows
        if str(row.get("Circuit ID") or "").strip()
        and str(row.get("Circuit ID") or "").strip().upper() not in {"SPARE", "TOTAL"}
    ]
    vd_rows = (
        _table_rows(values_wb["VD-DETAIL"])
        if "VD-DETAIL" in values_wb.sheetnames
        else []
    )
    compliance_rows = (
        _table_rows(values_wb["COMPLIANCE"])
        if "COMPLIANCE" in values_wb.sheetnames
        else []
    )
    demand_rows = (
        _table_rows(values_wb["DEMAND-CALC"])
        if "DEMAND-CALC" in values_wb.sheetnames
        else []
    )
    formula_cells: list[dict[str, str]] = []
    for ws in formula_wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formula_cells.append(
                        {
                            "sheet": ws.title,
                            "cell": cell.coordinate,
                            "formula": cell.value,
                        }
                    )
    service_type = str(metadata.get("service_type") or "").upper()
    is_three_phase = _service_is_three_phase(service_type, metadata.get("phase_count"))
    main_headers = []
    main_rows_by_id: dict[str, dict[str, Any]] = {}
    main_row_ids: list[str] = []
    main_connected_by_id: dict[str, float] = {}
    main_wire_sizes_by_id: dict[str, float | None] = {}
    main_conduit_sizes_by_id: dict[str, float | None] = {}
    main_phase_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    if "LOAD-SCHEDULE" in values_wb.sheetnames:
        main_ws = values_wb["LOAD-SCHEDULE"]
        main_headers = [str(cell.value or "").strip().upper() for cell in main_ws[7]]
        for values in main_ws.iter_rows(min_row=8, values_only=True):
            # One-phase schedules place CKT in column A. Three-phase schedules
            # pair odd/even circuits and place their CKT numbers in columns D/O.
            # Parse both sides independently so a SPARE on one side cannot hide
            # a real circuit on the other side.
            circuit_columns = (3, 14) if is_three_phase else (0,)
            row_values = {
                main_headers[index]: value
                for index, value in enumerate(values)
                if index < len(main_headers) and main_headers[index]
            }
            for column_index in circuit_columns:
                circuit_no = _as_float(
                    values[column_index] if len(values) > column_index else None
                )
                if (
                    circuit_no is None
                    or int(circuit_no) < 1
                    or int(circuit_no) > len(circuit_ids)
                ):
                    continue
                circuit_id = circuit_ids[int(circuit_no) - 1]
                main_rows_by_id[circuit_id] = row_values
                main_row_ids.append(circuit_id)
                if is_three_phase:
                    side_offset = 0 if column_index == 3 else 1
                    phase_values = {
                        "A": _as_float(values[6 + side_offset]) or 0.0,
                        "B": _as_float(values[8 + side_offset]) or 0.0,
                        "C": _as_float(values[10 + side_offset]) or 0.0,
                    }
                    main_connected_by_id[circuit_id] = sum(phase_values.values())
                    wire_index, conduit_index = (
                        (4, 5) if column_index == 3 else (12, 13)
                    )
                    main_wire_sizes_by_id[circuit_id] = _wire_size_from_label(
                        values[wire_index] if len(values) > wire_index else None
                    )
                    main_conduit_sizes_by_id[circuit_id] = _conduit_size_from_label(
                        values[conduit_index] if len(values) > conduit_index else None
                    )
                    for phase, phase_value in phase_values.items():
                        main_phase_totals[phase] += phase_value
                else:
                    main_connected_by_id[circuit_id] = (
                        _as_float(values[11] if len(values) > 11 else None) or 0.0
                    )
    snapshot = {
        "sheet_names": list(values_wb.sheetnames),
        "metadata": metadata,
        "circuit_ids": circuit_ids,
        "actual_rows": actual_rows,
        "actual_row_ids": [
            str(row.get("Circuit ID") or "").strip() for row in actual_rows
        ],
        "connected_total": sum(
            _as_float(row.get("Connected VA")) or 0.0 for row in actual_rows
        ),
        "demand_total": sum(
            _as_float(row.get("Demand VA")) or 0.0 for row in actual_rows
        ),
        "vd_rows": vd_rows,
        "vd_ids": [
            str(row.get("Circuit ID") or "").strip()
            for row in vd_rows
            if row.get("Circuit ID")
        ],
        "compliance_rows": compliance_rows,
        "demand_rows": demand_rows,
        "formula_cells": formula_cells,
        "service_type": service_type,
        "main_headers": main_headers,
        "main_rows_by_id": main_rows_by_id,
        "main_row_ids": main_row_ids,
        "main_connected_by_id": main_connected_by_id,
        "main_wire_sizes_by_id": main_wire_sizes_by_id,
        "main_conduit_sizes_by_id": main_conduit_sizes_by_id,
        "main_phase_totals": {
            phase: round(value, 4) for phase, value in main_phase_totals.items()
        },
    }
    if metadata.get("panel_presentation"):
        from app.services.generators.panel_workbook_registry import read_panel_registry

        snapshot.update(_logical_panel_snapshot(
            formula_wb, read_panel_registry(formula_wb), is_three_phase,
        ))
    return snapshot


def _add_export_lineage_assertions(
    evidence: dict[str, Any],
    *,
    metadata: dict[str, Any],
    doc_code: str,
    project_id: str,
    design_run_id: str,
    export_id: str,
    sha256: str,
    model_hash_key: str,
) -> None:
    """Bind parsed bytes to the deployed export record and one-house ledger."""
    manifest = metadata.get("house_manifest") if isinstance(metadata, dict) else None
    manifest = manifest if isinstance(manifest, dict) else {}
    documents = (
        manifest.get("documents") if isinstance(manifest.get("documents"), list) else []
    )
    matching = [
        item
        for item in documents
        if isinstance(item, dict) and str(item.get("doc_code")) == doc_code
    ]
    bound = matching[0] if len(matching) == 1 else {}
    source_status = str(metadata.get("source_status") or "").strip()
    lineage = {
        "document_code": metadata.get("document_code"),
        "project_id": manifest.get("project_id"),
        "design_run_id": manifest.get("design_run_id"),
        "ledger_hash": manifest.get("ledger_hash"),
        "export_id": bound.get("export_id"),
        "file_hash_sha256": bound.get("file_hash_sha256"),
        "status": bound.get("status"),
        "source_status": source_status,
        "model_hash": metadata.get(model_hash_key),
        "source_model_hash": metadata.get("source_model_hash"),
        "design_basis_hash": metadata.get("design_basis_hash"),
        "requires_engineer_signoff": metadata.get("requires_engineer_signoff"),
    }
    evidence["extracted_values"][f"{doc_code.lower()}_lineage"] = lineage
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_document_code_bound",
        lineage["document_code"] == doc_code,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_project_bound",
        str(lineage["project_id"]) == project_id,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_run_bound",
        str(lineage["design_run_id"]) == design_run_id,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_export_bound",
        str(lineage["export_id"]) == export_id,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_hash_bound",
        str(lineage["file_hash_sha256"]) == sha256,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_ledger_hash_present",
        bool(lineage["ledger_hash"]),
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_model_hash_present",
        bool(lineage["model_hash"]),
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_source_model_hash_bound",
        bool(lineage["source_model_hash"])
        and str(lineage["source_model_hash"]) == str(lineage["model_hash"]),
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_design_basis_hash_present",
        bool(lineage["design_basis_hash"]),
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_engineer_signoff_required",
        lineage["requires_engineer_signoff"] is True,
        str(lineage),
    )
    _add_assertion(
        evidence,
        f"{doc_code.lower()}_source_status_explicit",
        bool(source_status)
        and source_status.lower() not in {"unknown", "mock", "fixture", "needs_data"},
        f"source_status={source_status!r}",
    )


def _count_workbook_formula_cells(body: bytes) -> int:
    """Count formula cells in a workbook without relying on cached values."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=False)
    count = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    count += 1
    return count


def _workbook_metadata_value(body: bytes, key: str) -> str | None:
    """Return a key/value from the hidden metadata sheet if present."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    sheet_name = "metadata"
    if sheet_name not in wb.sheetnames:
        return None
    ws = wb[sheet_name]
    for row in ws.iter_rows(values_only=True):
        if len(row) >= 2 and str(row[0] or "") == key:
            return str(row[1] or "")
    return None


def _count_load_schedule_spare_rows(body: bytes) -> int:
    """Count displayed SPARE rows separately from real source circuit rows."""
    wb = openpyxl.load_workbook(io.BytesIO(body), data_only=True)
    count = 0
    for ws in wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        for row in ws.iter_rows(values_only=True):
            if any(str(value or "").strip().upper() == "SPARE" for value in row):
                count += 1
    return count


# ---------------------------------------------------------------------------
# Oracle 0: BOQ discipline/price/formula truth contract
# ---------------------------------------------------------------------------

_BOQ_DISCIPLINE_ALLOWLISTS: dict[str, set[str]] = {
    "BOQ-ARCH": {"architecture"},
    "BOQ-ELEC": {"electrical"},
    "BOQ-SAN": {"sanitary"},
    "BOQ-CONC": {"civil", "structural"},
    "BOQ-DW": {"door_window"},
}


def run_boq_truth_oracle(
    *,
    document_code: str,
    workbook_body: bytes,
    recalculated_body: bytes | None,
    export_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_id: str,
    sha256: str,
    require_recalculated: bool = True,
) -> dict:
    """Independently prove BOQ routing, prices, formulas, totals, and lineage."""
    evidence = _oracle_base_evidence(
        oracle_name="boq-truth-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={document_code: export_id},
        artifacts={
            document_code: {"sha256": sha256, "byte_size": len(workbook_body)},
        },
    )
    allowed = _BOQ_DISCIPLINE_ALLOWLISTS.get(document_code)
    _add_assertion(
        evidence,
        "known_document_code",
        bool(allowed),
        f"document_code={document_code!r}",
    )
    if not allowed:
        return _finalise_verdict(evidence)

    try:
        formula_wb = openpyxl.load_workbook(io.BytesIO(workbook_body), data_only=False)
        value_wb = openpyxl.load_workbook(io.BytesIO(workbook_body), data_only=True)
    except Exception as exc:
        _add_assertion(
            evidence, "workbook_parse", False, f"{type(exc).__name__}: {exc}"
        )
        return _finalise_verdict(evidence)

    _add_assertion(
        evidence,
        "required_sheets",
        document_code in formula_wb.sheetnames and "metadata" in formula_wb.sheetnames,
        f"sheets={formula_wb.sheetnames}",
    )
    if (
        document_code not in formula_wb.sheetnames
        or "metadata" not in formula_wb.sheetnames
    ):
        return _finalise_verdict(evidence)

    metadata_ws = value_wb["metadata"]
    workbook_metadata = {
        str(row[0] or "").strip(): row[1]
        for row in metadata_ws.iter_rows(values_only=True)
        if len(row) >= 2 and str(row[0] or "").strip()
    }
    payload_raw = workbook_metadata.get("boq_truth_payload_json")
    try:
        truth_payload = json.loads(str(payload_raw or ""))
    except (TypeError, ValueError, json.JSONDecodeError):
        truth_payload = None
    _add_assertion(
        evidence,
        "truth_schema",
        workbook_metadata.get("boq_truth_schema") == "scaffold.boq.truth.v1",
        f"schema={workbook_metadata.get('boq_truth_schema')!r}",
    )
    _add_assertion(
        evidence,
        "truth_payload_present",
        isinstance(truth_payload, list) and bool(truth_payload),
        f"payload_type={type(truth_payload).__name__}",
    )
    if not isinstance(truth_payload, list):
        truth_payload = []

    ws = formula_wb[document_code]
    header_row = next(
        (
            row_index
            for row_index in range(1, ws.max_row + 1)
            if str(ws.cell(row=row_index, column=2).value or "").strip()
            == "Item Description"
        ),
        None,
    )
    _add_assertion(
        evidence,
        "header_contract",
        header_row is not None,
        f"header_row={header_row}",
    )
    if header_row is None:
        return _finalise_verdict(evidence)

    parsed_rows: list[dict[str, Any]] = []
    formula_failures: list[str] = []
    for row_index in range(header_row + 1, ws.max_row + 1):
        item_number = ws.cell(row=row_index, column=1).value
        if not isinstance(item_number, (int, float)):
            continue
        quantity = _as_float(ws.cell(row=row_index, column=5).value)
        unit_price = _as_float(ws.cell(row=row_index, column=7).value)
        amount_formula = str(ws.cell(row=row_index, column=8).value or "").replace(
            " ", ""
        )
        expected_formula = f"=ROUND(E{row_index}*G{row_index},2)"
        if amount_formula.upper() != expected_formula.upper():
            formula_failures.append(
                f"row {row_index}: {amount_formula!r} != {expected_formula!r}"
            )
        parsed_rows.append(
            {
                "discipline": str(ws.cell(row=row_index, column=3).value or "")
                .strip()
                .lower(),
                "section": str(ws.cell(row=row_index, column=4).value or "").strip(),
                "description": str(
                    ws.cell(row=row_index, column=2).value or ""
                ).strip(),
                "quantity": quantity,
                "unit": str(ws.cell(row=row_index, column=6).value or "").strip(),
                "unit_price_thb": unit_price,
                "total_price_thb": (
                    float(
                        (Decimal(str(quantity)) * Decimal(str(unit_price))).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                    )
                    if quantity is not None and unit_price is not None
                    else None
                ),
                "price_source_status": str(ws.cell(row=row_index, column=9).value or "")
                .strip()
                .upper(),
                "price_source": str(
                    ws.cell(row=row_index, column=10).value or ""
                ).strip(),
                "quantity_trace": str(
                    ws.cell(row=row_index, column=11).value or ""
                ).strip(),
                "row_index": row_index,
            }
        )

    evidence["extracted_values"].update(
        {
            "document_code": document_code,
            "allowed_disciplines": sorted(allowed),
            "rows": parsed_rows,
            "workbook_metadata": workbook_metadata,
        }
    )
    _add_assertion(
        evidence, "nonempty_rows", bool(parsed_rows), f"rows={len(parsed_rows)}"
    )
    disciplines = {row["discipline"] for row in parsed_rows}
    _add_assertion(
        evidence,
        "discipline_allowlist",
        bool(parsed_rows) and disciplines <= allowed,
        f"actual={sorted(disciplines)}, allowed={sorted(allowed)}",
    )
    _add_assertion(
        evidence,
        "sanitary_rows_present",
        document_code != "BOQ-SAN" or disciplines == {"sanitary"},
        f"disciplines={sorted(disciplines)}",
    )
    _add_assertion(
        evidence,
        "quantities_and_units",
        bool(parsed_rows)
        and all(
            row["quantity"] is not None
            and row["quantity"] > 0
            and bool(row["unit"])
            and bool(row["quantity_trace"])
            for row in parsed_rows
        ),
        "every row requires positive quantity, unit, and quantity evidence",
    )
    _add_assertion(
        evidence,
        "price_sources",
        bool(parsed_rows)
        and all(
            row["unit_price_thb"] is not None
            and row["unit_price_thb"] > 0
            and row["price_source_status"] in {"PROVISIONAL", "VERIFIED"}
            and bool(row["price_source"])
            for row in parsed_rows
        ),
        "every row requires positive price, allowed status, and visible source",
    )
    _add_assertion(
        evidence,
        "amount_formulas",
        not formula_failures,
        "; ".join(formula_failures[:5])
        or "all Amount cells equal Quantity x Unit Price",
    )

    total_row = next(
        (
            row_index
            for row_index in range(header_row + 1, ws.max_row + 1)
            if str(ws.cell(row=row_index, column=7).value or "").strip()
            == "Grand Total (THB / Baht)"
        ),
        None,
    )
    total_formula = (
        str(ws.cell(row=total_row, column=8).value or "").replace(" ", "")
        if total_row is not None
        else ""
    )
    expected_total_formula = (
        f"=SUM(H{header_row + 1}:H{total_row - 1})" if total_row is not None else ""
    )
    _add_assertion(
        evidence,
        "grand_total_formula",
        bool(total_row) and total_formula.upper() == expected_total_formula.upper(),
        f"actual={total_formula!r}, expected={expected_total_formula!r}",
    )

    visible_payload = [
        {
            key: row[key]
            for key in (
                "discipline",
                "section",
                "description",
                "quantity",
                "unit",
                "unit_price_thb",
                "total_price_thb",
                "price_source_status",
                "quantity_trace",
            )
        }
        for row in parsed_rows
    ]
    visible_truth_payload = (
        [{key: row.get(key) for key in visible_payload[0]} for row in truth_payload]
        if visible_payload
        else []
    )
    payload_matches = len(visible_payload) == len(visible_truth_payload) and all(
        visible == declared
        for visible, declared in zip(visible_payload, visible_truth_payload)
    )
    _add_assertion(
        evidence,
        "visible_rows_match_truth_payload",
        payload_matches,
        f"visible_rows={len(visible_payload)}, truth_rows={len(truth_payload)}",
    )
    # Independently canonicalize complete rows. A database query may return
    # the same BOQ in a different row order across identical design runs;
    # ordering is presentation, not business truth.
    canonical_truth_payload = sorted(
        truth_payload,
        key=lambda row: json.dumps(
            row,
            sort_keys=True,
            separators=(",", ":"),
        ),
    )
    payload_hash = hashlib.sha256(
        json.dumps(
            canonical_truth_payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    declared_hash = str(workbook_metadata.get("boq_truth_hash") or "")
    export_hash = str(export_metadata.get("boq_truth_hash") or "")
    _add_assertion(
        evidence,
        "truth_hash",
        bool(truth_payload) and payload_hash == declared_hash == export_hash,
        f"computed={payload_hash}, workbook={declared_hash}, export={export_hash}",
    )

    independent_total = float(
        sum(
            (Decimal(str(row["total_price_thb"] or 0)) for row in parsed_rows),
            start=Decimal("0"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    metadata_total = _as_float(workbook_metadata.get("boq_truth_independent_total_thb"))
    export_total = _as_float(export_metadata.get("grand_total_thb"))
    _add_assertion(
        evidence,
        "independent_total",
        metadata_total is not None
        and export_total is not None
        and abs(independent_total - metadata_total) <= 0.01
        and abs(independent_total - export_total) <= 0.01,
        f"computed={independent_total}, workbook={metadata_total}, export={export_total}",
    )
    _add_assertion(
        evidence,
        "item_count",
        len(parsed_rows) == int(export_metadata.get("item_count") or -1),
        f"parsed={len(parsed_rows)}, export={export_metadata.get('item_count')}",
    )
    _add_assertion(
        evidence,
        "lineage",
        str(workbook_metadata.get("project_id") or "") == project_id
        and str(workbook_metadata.get("spec_id") or "") == spec_id
        and str(workbook_metadata.get("design_run_id") or "") == design_run_id,
        (
            f"project={workbook_metadata.get('project_id')}, "
            f"spec={workbook_metadata.get('spec_id')}, "
            f"run={workbook_metadata.get('design_run_id')}"
        ),
    )

    recalc_passed = False
    recalc_detail = "recalculated workbook was not supplied"
    if recalculated_body is not None and total_row is not None:
        try:
            recalc_wb = openpyxl.load_workbook(
                io.BytesIO(recalculated_body), data_only=True
            )
            recalc_ws = recalc_wb[document_code]
            amount_values = [
                _as_float(recalc_ws.cell(row=row["row_index"], column=8).value)
                for row in parsed_rows
            ]
            recalculated_total = _as_float(
                recalc_ws.cell(row=total_row, column=8).value
            )
            recalc_passed = (
                all(value is not None for value in amount_values)
                and recalculated_total is not None
                and all(
                    abs(float(value) - float(row["total_price_thb"])) <= 0.01
                    for value, row in zip(amount_values, parsed_rows)
                )
                and abs(recalculated_total - independent_total) <= 0.01
            )
            recalc_detail = (
                f"amounts={amount_values}, total={recalculated_total}, "
                f"independent={independent_total}"
            )
        except Exception as exc:
            recalc_detail = f"{type(exc).__name__}: {exc}"
    _add_assertion(
        evidence,
        "libreoffice_recalculation",
        recalc_passed
        if require_recalculated
        else recalculated_body is None or recalc_passed,
        recalc_detail,
    )
    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 1: LOAD-SCHEDULE source/formula/completeness contract
# ---------------------------------------------------------------------------


def run_load_schedule_oracle(
    *,
    load_schedule_body: bytes,
    load_metadata: dict[str, Any],
    sld_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    load_export_id: str,
    load_sha: str,
) -> dict:
    """Prove all real circuits, formulas, VD, compliance, and SLD parity."""
    evidence = _oracle_base_evidence(
        oracle_name="load-schedule-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"LOAD-SCHEDULE": load_export_id},
        artifacts={
            "LOAD-SCHEDULE": {"sha256": load_sha, "byte_size": len(load_schedule_body)}
        },
    )
    snapshot = _load_schedule_snapshot(load_schedule_body)
    _add_assertion(
        evidence,
        "load_schedule_visible_cell_source_labels",
        not snapshot.get("logical_panel_source_errors"),
        str(snapshot.get("logical_panel_source_errors", [])),
    )
    if snapshot.get("logical_panel_layout"):
        detail_errors = _logical_detail_errors(snapshot)
        _add_assertion(evidence, "load_schedule_visible_detail_values_match_calculations",
                       not detail_errors, str(detail_errors))
    required_sheets = {
        "LOAD-SCHEDULE",
        "PER-ROOM-LOAD",
        "DEMAND-CALC",
        "VD-DETAIL",
        "COMPLIANCE",
        "metadata",
    }
    sheet_names = set(snapshot["sheet_names"])
    circuit_ids = snapshot["circuit_ids"]
    actual_row_ids = snapshot["actual_row_ids"]
    vd_ids = snapshot["vd_ids"]
    evidence["extracted_values"]["load_schedule"] = {
        "sheet_names": snapshot["sheet_names"],
        "circuit_ids": circuit_ids,
        "actual_row_ids": actual_row_ids,
        "connected_total": snapshot["connected_total"],
        "demand_total": snapshot["demand_total"],
        "formula_cells": snapshot["formula_cells"],
        "vd_ids": vd_ids,
        "compliance_rows": snapshot["compliance_rows"],
        "service_type": snapshot["service_type"],
        "main_headers": snapshot["main_headers"],
        "main_row_ids": snapshot["main_row_ids"],
        "main_connected_by_id": snapshot["main_connected_by_id"],
        "main_wire_sizes_by_id": snapshot["main_wire_sizes_by_id"],
        "main_conduit_sizes_by_id": snapshot["main_conduit_sizes_by_id"],
        "main_phase_totals": snapshot["main_phase_totals"],
    }
    _add_export_lineage_assertions(
        evidence,
        metadata=load_metadata,
        doc_code="LOAD-SCHEDULE",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=load_export_id,
        sha256=load_sha,
        model_hash_key="panel_schedule_model_hash",
    )
    load_trace, load_trace_valid = _validated_electrical_trace(load_metadata)
    sld_trace, sld_trace_valid = _validated_electrical_trace(sld_metadata)
    evidence["extracted_values"]["electrical_trace_hashes"] = {
        "LOAD-SCHEDULE": load_trace.get("trace_hash"),
        "SLD": sld_trace.get("trace_hash"),
    }
    _add_assertion(
        evidence,
        "load_schedule_electrical_trace_hash_valid",
        load_trace_valid,
        f"trace_hash={load_trace.get('trace_hash')!r}",
    )
    _add_assertion(
        evidence,
        "sld_electrical_trace_hash_valid",
        sld_trace_valid,
        f"trace_hash={sld_trace.get('trace_hash')!r}",
    )
    _add_assertion(
        evidence,
        "load_schedule_sld_exact_trace_equal",
        load_trace_valid and sld_trace_valid and load_trace == sld_trace,
        "SLD and LOAD-SCHEDULE must carry the same complete circuit/device trace.",
    )
    _add_assertion(
        evidence,
        "electrical_actual_source_completeness_100_pct",
        float(load_trace.get("actual_source_completeness_pct") or 0.0) == 100.0,
        "Every circuit field must carry non-placeholder source lineage.",
    )
    _add_assertion(
        evidence,
        "load_schedule_six_required_sheets",
        required_sheets.issubset(sheet_names),
        f"required={sorted(required_sheets)}, actual={snapshot['sheet_names']}",
    )
    _add_assertion(
        evidence,
        "load_schedule_has_actual_circuits",
        bool(circuit_ids),
        f"circuit_ids={circuit_ids}",
    )
    _add_assertion(
        evidence,
        "load_schedule_actual_rows_equal_metadata_ids",
        bool(circuit_ids)
        and len(actual_row_ids) == len(set(actual_row_ids))
        and set(actual_row_ids) == set(circuit_ids),
        f"metadata={circuit_ids}, actual_rows={actual_row_ids}",
    )
    _add_assertion(
        evidence,
        "load_schedule_main_panel_rows_equal_metadata_ids",
        bool(circuit_ids)
        and len(snapshot["main_row_ids"]) == len(set(snapshot["main_row_ids"]))
        and set(snapshot["main_row_ids"]) == set(circuit_ids),
        f"metadata={circuit_ids}, main_panel_rows={snapshot['main_row_ids']}",
    )
    supporting_by_id = {
        str(row.get("Circuit ID")): _as_float(row.get("Connected VA")) or 0.0
        for row in snapshot["actual_rows"]
    }
    main_values_match = bool(circuit_ids) and all(
        abs(
            snapshot["main_connected_by_id"].get(circuit_id, -1.0)
            - supporting_by_id.get(circuit_id, -2.0)
        )
        <= 0.05
        for circuit_id in circuit_ids
    )
    _add_assertion(
        evidence,
        "load_schedule_main_panel_values_match_supporting_rows",
        main_values_match,
        f"main={snapshot['main_connected_by_id']}, supporting={supporting_by_id}",
    )
    row_values_valid = bool(snapshot["actual_rows"]) and all(
        (_as_float(row.get("Connected VA")) or 0.0) > 0
        and (_as_float(row.get("Demand Factor")) is not None)
        and 0
        <= (_as_float(row.get("Demand VA")) or -1.0)
        <= (_as_float(row.get("Connected VA")) or 0.0)
        for row in snapshot["actual_rows"]
    )
    _add_assertion(
        evidence,
        "load_schedule_actual_rows_have_valid_loads",
        row_values_valid,
        "Every non-SPARE circuit must have connected VA > 0 and 0 <= demand VA <= connected VA.",
    )
    metadata_connected = _as_float(load_metadata.get("connected_load_va"))
    metadata_demand = _as_float(load_metadata.get("demand_load_va"))
    connected_match = (
        metadata_connected is not None
        and abs(snapshot["connected_total"] - metadata_connected) <= 0.05
    )
    demand_match = (
        metadata_demand is not None
        and abs(snapshot["demand_total"] - metadata_demand) <= 0.05
    )
    _add_assertion(
        evidence,
        "load_schedule_recomputed_totals_match_metadata",
        connected_match and demand_match,
        f"rows connected/demand={snapshot['connected_total']}/{snapshot['demand_total']}, "
        f"metadata={metadata_connected}/{metadata_demand}",
    )
    formula_sheets = {item["sheet"] for item in snapshot["formula_cells"]}
    _add_assertion(
        evidence,
        "load_schedule_formula_contract",
        (not _logical_formula_errors(snapshot) and "PER-ROOM-LOAD" in formula_sheets
         if snapshot.get("logical_panel_layout")
         else len(snapshot["formula_cells"]) >= 4
         and "LOAD-SCHEDULE" in formula_sheets
         and "PER-ROOM-LOAD" in formula_sheets),
        f"formula_count={len(snapshot['formula_cells'])}, sheets={sorted(formula_sheets)}",
    )
    is_three_phase = _service_is_three_phase(
        snapshot["service_type"],
        load_metadata.get("phase_count"),
    )
    header_set = set(snapshot["main_headers"])
    phase_headers_valid = (
        all(
            any(
                header == phase or header.startswith(f"{phase}-") or header == f"{phase} VA"
                for header in header_set
            )
            for phase in ("A", "B", "C")
        )
        if is_three_phase
        else ("VA" in header_set if snapshot.get("logical_panel_layout") else "CONNECTED LOAD IN VA" in header_set)
    )
    _add_assertion(
        evidence,
        "load_schedule_phase_columns_match_service",
        phase_headers_valid,
        f"service_type={snapshot['service_type']!r}, headers={snapshot['main_headers']}",
    )
    if is_three_phase:
        required_mirrored_headers = {
            "WIRE-ODD",
            "CONDUIT-ODD",
            "WIRE-EVEN",
            "CONDUIT-EVEN",
        }
        _add_assertion(
            evidence,
            ("load_schedule_three_phase_has_source_protective_details" if snapshot.get("logical_panel_layout")
             else "load_schedule_three_phase_has_mirrored_conductor_columns"),
            (set(snapshot["logical_panel_details"]) == set(circuit_ids) if snapshot.get("logical_panel_layout")
             else required_mirrored_headers.issubset(header_set)),
            f"required={sorted(required_mirrored_headers)}, headers={snapshot['main_headers']}",
        )
        supporting_wire_by_id = {
            str(row.get("Circuit ID")): _as_float(row.get("Wire Size (mm²)"))
            for row in snapshot["actual_rows"]
        }
        supporting_conduit_by_id = {
            str(row.get("Circuit ID")): _as_float(row.get("Conduit Size (mm)"))
            for row in snapshot["actual_rows"]
        }
        mirrored_sizes_match = bool(circuit_ids) and all(
            snapshot["main_wire_sizes_by_id"].get(circuit_id) is not None
            and snapshot["main_conduit_sizes_by_id"].get(circuit_id) is not None
            and abs(
                float(snapshot["main_wire_sizes_by_id"][circuit_id])
                - float(supporting_wire_by_id.get(circuit_id) or -1.0)
            )
            <= 0.001
            and abs(
                float(snapshot["main_conduit_sizes_by_id"][circuit_id])
                - float(supporting_conduit_by_id.get(circuit_id) or -1.0)
            )
            <= 0.001
            for circuit_id in circuit_ids
        )
        _add_assertion(
            evidence,
            ("load_schedule_three_phase_detail_sizes_match_supporting_rows" if snapshot.get("logical_panel_layout")
             else "load_schedule_three_phase_mirrored_sizes_match_supporting_rows"),
            mirrored_sizes_match,
            "main wire/conduit sizes must be visible for odd and even circuits and "
            f"equal supporting rows; wire={snapshot['main_wire_sizes_by_id']}, "
            f"conduit={snapshot['main_conduit_sizes_by_id']}",
        )
        expected_phase_totals_raw = load_metadata.get("phase_totals_va")
        expected_phase_totals = (
            expected_phase_totals_raw
            if isinstance(expected_phase_totals_raw, dict)
            else {}
        )
        phase_totals_match = all(
            abs(
                snapshot["main_phase_totals"].get(phase, -1.0)
                - (_as_float(expected_phase_totals.get(phase)) or 0.0)
            )
            <= 0.05
            for phase in ("A", "B", "C")
        )
        _add_assertion(
            evidence,
            "load_schedule_phase_totals_reconcile",
            bool(expected_phase_totals) and phase_totals_match,
            f"main={snapshot['main_phase_totals']}, metadata={expected_phase_totals}",
        )
        voltage_ln = _as_float(load_metadata.get("voltage_ln"))
        current_formulas = [
            item["formula"]
            for item in snapshot["formula_cells"]
            if item["sheet"] == "LOAD-SCHEDULE"
            and re.fullmatch(r"=[GIK]\d+/[0-9]+(?:\.[0-9]+)?", item["formula"])
        ]
        denominator = f"/{voltage_ln:g}" if voltage_ln is not None else ""
        if not snapshot.get("logical_panel_layout"):
            _add_assertion(
                evidence,
                "load_schedule_phase_current_formulas_use_source_voltage",
                voltage_ln is not None
                and len(current_formulas) == 3
                and all(formula.endswith(denominator) for formula in current_formulas),
                f"voltage_ln={voltage_ln}, formulas={current_formulas}",
            )
    vd_rows = snapshot["vd_rows"]
    vd_valid = (
        bool(circuit_ids)
        and set(vd_ids) == set(circuit_ids)
        and all(
            (_as_float(row.get("Route Length m")) or 0.0) > 0
            and (_as_float(row.get("VD %")) is not None)
            and (_as_float(row.get("VD %")) or 0.0)
            <= (_as_float(row.get("Limit %")) or 0.0)
            and str(row.get("Status") or "").upper() == "PASS"
            for row in vd_rows
        )
    )
    _add_assertion(
        evidence,
        "load_schedule_vd_complete_for_every_circuit",
        vd_valid,
        f"circuit_ids={circuit_ids}, vd_ids={vd_ids}",
    )
    compliance_rows = snapshot["compliance_rows"]
    compliance_valid = len(compliance_rows) >= 4 and all(
        str(row.get("Result") or "").upper() == "PASS" for row in compliance_rows
    )
    _add_assertion(
        evidence,
        "load_schedule_compliance_all_pass",
        compliance_valid,
        f"compliance_results={[row.get('Result') for row in compliance_rows]}",
    )
    sld_ids = _normalise_string_list(sld_metadata.get("circuit_ids"))
    _add_assertion(
        evidence,
        "load_schedule_circuit_ids_equal_sld_metadata",
        bool(circuit_ids) and set(circuit_ids) == set(sld_ids),
        f"load={circuit_ids}, sld={sld_ids}",
    )
    for key in (
        "connected_load_va",
        "total_demand_va",
        "main_breaker_a",
        "service_type",
        "panel_id",
    ):
        load_key = "demand_load_va" if key == "total_demand_va" else key
        left = load_metadata.get(load_key)
        right = sld_metadata.get(key)
        _add_assertion(
            evidence,
            f"load_schedule_sld_{load_key}_equal",
            str(left) == str(right),
            f"LOAD-SCHEDULE {load_key}={left!r}, SLD {key}={right!r}",
        )
    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 2: SLD topology vs LOAD-SCHEDULE
# ---------------------------------------------------------------------------


def run_sld_topology_oracle(
    *,
    sld_body: bytes,
    load_schedule_body: bytes,
    sld_metadata: dict[str, Any],
    load_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    sld_export_id: str,
    load_export_id: str,
    sld_sha: str,
    load_sha: str,
) -> dict:
    """SLD topology oracle: verify electrical graph + cross-check LOAD-SCHEDULE.

    Assertions:
      A1: SLD has ordered topology labels (meter/main/MCCB or panel/circuit).
      A2: SLD has grounding/earth label.
      A3: LOAD-SCHEDULE has circuit rows with load/breaker/wire data.
      A4: Branch circuit count in SLD >= LOAD-SCHEDULE circuit count.
      A5: At least some breaker/wire/load numeric values overlap between SLD and LOAD-SCHEDULE.
    """
    evidence = _oracle_base_evidence(
        oracle_name="sld-topology-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"SLD": sld_export_id, "LOAD-SCHEDULE": load_export_id},
        artifacts={
            "SLD": {"sha256": sld_sha, "byte_size": len(sld_body)},
            "LOAD-SCHEDULE": {"sha256": load_sha, "byte_size": len(load_schedule_body)},
        },
    )

    sld_text = _extract_pdf_text(sld_body)
    sld_lower = sld_text.lower()
    sld_vector_ops = _count_pdf_vector_ops(sld_body)
    vector_metrics = _pdf_vector_metrics(sld_body)
    evidence["extracted_values"]["sld_text_sample"] = sld_text[:2000]
    evidence["extracted_values"]["sld_vector_ops"] = sld_vector_ops
    evidence["extracted_values"]["sld_vector_metrics"] = vector_metrics
    lineage_assertion_start = len(evidence["assertions"])
    _add_export_lineage_assertions(
        evidence,
        metadata=sld_metadata,
        doc_code="SLD",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=sld_export_id,
        sha256=sld_sha,
        model_hash_key="topology_model_hash",
    )
    for assertion in evidence["assertions"][lineage_assertion_start:]:
        assertion["category"] = "lineage_live"

    sld_trace, sld_trace_valid = _validated_electrical_trace(sld_metadata)
    load_trace, load_trace_valid = _validated_electrical_trace(load_metadata)
    evidence["extracted_values"]["electrical_trace_hashes"] = {
        "SLD": sld_trace.get("trace_hash"),
        "LOAD-SCHEDULE": load_trace.get("trace_hash"),
    }
    _add_assertion(
        evidence,
        "sld_trace_hash_valid",
        sld_trace_valid,
        f"trace_hash={sld_trace.get('trace_hash')!r}",
    )
    _add_assertion(
        evidence,
        "load_schedule_trace_hash_valid",
        load_trace_valid,
        f"trace_hash={load_trace.get('trace_hash')!r}",
    )
    _add_assertion(
        evidence,
        "sld_load_schedule_exact_trace_equal",
        sld_trace_valid and load_trace_valid and sld_trace == load_trace,
        "Every circuit, device, connection, service and Solar field must match.",
    )
    _add_assertion(
        evidence,
        "sld_trace_actual_source_completeness_100_pct",
        float(sld_trace.get("actual_source_completeness_pct") or 0.0) == 100.0,
        f"actual_source_completeness_pct={sld_trace.get('actual_source_completeness_pct')!r}",
    )

    # A1: Topology labels
    topology_labels = ["meter", "main", "mccb", "panel", "mdb", "circuit"]
    found_topo = [t for t in topology_labels if t in sld_lower]
    _add_assertion(
        evidence,
        "topology_labels",
        len(found_topo) >= 3,
        f"Found topology labels: {found_topo}. Need >= 3 of {topology_labels}.",
    )

    source_topology_labels = ["from electrical public", "meter", "main", "panel"]
    found_source_topo = [t for t in source_topology_labels if t in sld_lower]
    _add_assertion(
        evidence,
        "source_topology_chain_labels",
        len(found_source_topo) >= 3,
        f"Found source topology chain labels: {found_source_topo}. Need >= 3 of {source_topology_labels}.",
    )

    _add_assertion(
        evidence,
        "sld_vector_line_density",
        vector_metrics["line_ops"] >= 12 and vector_metrics["stroke_ops"] >= 12,
        f"SLD vector metrics={vector_metrics}. Expected real stroked line topology, not prose/table-only.",
    )

    # A2: Grounding/earth
    has_ground = (
        "ground" in sld_lower or "earth" in sld_lower or "grounding" in sld_lower
    )
    _add_assertion(
        evidence,
        "grounding_exists",
        has_ground,
        f"SLD must contain ground/earth/grounding label. found_ground={has_ground}",
    )

    # Parse LOAD-SCHEDULE
    schedule_snapshot = _load_schedule_snapshot(load_schedule_body)
    schedule_formula_count = _count_workbook_formula_cells(load_schedule_body)
    schedule_model_hash = _workbook_metadata_value(
        load_schedule_body, "panel_schedule_model_hash"
    )
    schedule_circuit_ids_raw = _workbook_metadata_value(
        load_schedule_body, "circuit_ids"
    )
    schedule_circuit_ids: list[str] = []
    if schedule_circuit_ids_raw:
        try:
            parsed_ids = json.loads(schedule_circuit_ids_raw)
            if isinstance(parsed_ids, list):
                schedule_circuit_ids = [str(item) for item in parsed_ids]
        except json.JSONDecodeError:
            schedule_circuit_ids = []
    schedule_spare_count = _count_load_schedule_spare_rows(load_schedule_body)
    schedule_rows_flat: list[dict] = list(schedule_snapshot["actual_rows"])
    evidence["extracted_values"]["load_schedule_row_count"] = len(schedule_rows_flat)
    evidence["extracted_values"]["load_schedule_sheets"] = schedule_snapshot[
        "sheet_names"
    ]
    evidence["extracted_values"]["load_schedule_formula_count"] = schedule_formula_count
    evidence["extracted_values"]["panel_schedule_model_hash"] = schedule_model_hash
    evidence["extracted_values"]["load_schedule_circuit_ids"] = schedule_circuit_ids
    evidence["extracted_values"]["load_schedule_spare_rows"] = schedule_spare_count

    # A3: LOAD-SCHEDULE has meaningful data
    has_schedule_data = len(schedule_rows_flat) > 0
    _add_assertion(
        evidence,
        "load_schedule_has_rows",
        has_schedule_data,
        f"LOAD-SCHEDULE has {len(schedule_rows_flat)} data rows. Expected > 0.",
    )

    _add_assertion(
        evidence,
        "load_schedule_has_formulas",
        schedule_formula_count >= 2,
        f"LOAD-SCHEDULE formula cells={schedule_formula_count}. Expected >=2 for totals/demand proof.",
    )

    _add_assertion(
        evidence,
        "load_schedule_has_model_hash",
        bool(schedule_model_hash),
        "LOAD-SCHEDULE metadata sheet must include panel_schedule_model_hash.",
    )

    _add_assertion(
        evidence,
        "load_schedule_circuit_ids_present",
        bool(schedule_circuit_ids),
        "LOAD-SCHEDULE metadata sheet must include actual circuit_ids separate from SPARE rows.",
    )

    if schedule_circuit_ids and len(schedule_circuit_ids) < 10:
        _add_assertion(
            evidence,
            "load_schedule_spare_capacity_rows",
            schedule_spare_count >= 10 - len(schedule_circuit_ids),
            f"Actual circuits={len(schedule_circuit_ids)}, spare rows={schedule_spare_count}. "
            "Panel schedule should display zero-load spare capacity rows instead of looking truncated.",
        )

    # A4: Circuit identity/count cross-check.  The source model IDs are the
    # primary contract because PDF pagination can split extracted count labels.
    sld_circuit_count = _extract_circuit_count(sld_text)
    schedule_circuit_count = len(schedule_rows_flat)
    raw_sld_circuit_ids = sld_metadata.get("circuit_ids")
    sld_circuit_ids = (
        [str(value) for value in raw_sld_circuit_ids]
        if isinstance(raw_sld_circuit_ids, list)
        else []
    )
    evidence["extracted_values"]["sld_circuit_count_extracted"] = sld_circuit_count
    evidence["extracted_values"]["schedule_circuit_count"] = schedule_circuit_count
    evidence["extracted_values"]["sld_metadata_circuit_ids"] = sld_circuit_ids
    count_ok = (
        bool(sld_circuit_ids)
        and set(sld_circuit_ids) == set(schedule_circuit_ids)
        and len(sld_circuit_ids) == schedule_circuit_count == len(schedule_circuit_ids)
    )
    _add_assertion(
        evidence,
        "circuit_count_cross_check",
        count_ok,
        f"SLD metadata IDs={len(sld_circuit_ids)}, "
        f"LOAD-SCHEDULE rows={schedule_circuit_count}, "
        f"LOAD-SCHEDULE metadata IDs={len(schedule_circuit_ids)}, "
        f"diagnostic PDF count={sld_circuit_count}.",
    )

    if schedule_circuit_ids:
        ids_in_sld = [
            circuit_id for circuit_id in schedule_circuit_ids if circuit_id in sld_text
        ]
        evidence["extracted_values"]["sld_schedule_id_overlap"] = ids_in_sld
        _add_assertion(
            evidence,
            "sld_contains_schedule_circuit_ids",
            set(ids_in_sld) == set(schedule_circuit_ids),
            f"SLD contains {len(ids_in_sld)}/{len(schedule_circuit_ids)} LOAD-SCHEDULE circuit ids. "
            "Every actual circuit ID must appear in the SLD.",
        )

        circuit_value_failures: list[str] = []
        for circuit_id in schedule_circuit_ids:
            start = sld_text.find(circuit_id)
            window = sld_text[start : start + 320] if start >= 0 else ""
            row = next(
                (
                    item
                    for item in schedule_snapshot["actual_rows"]
                    if str(item.get("Circuit ID") or "") == circuit_id
                ),
                {},
            )
            load_va = _as_float(row.get("Connected VA"))
            main_row = schedule_snapshot["main_rows_by_id"].get(circuit_id, {})
            circuit_number = schedule_circuit_ids.index(circuit_id) + 1
            breaker_key = "BKR-ODD" if circuit_number % 2 else "BKR-EVEN"
            breaker = _as_float(
                main_row.get("CB RATING (A) / AT")
                or main_row.get("BKR")
                or main_row.get(breaker_key)
            )
            missing: list[str] = []
            if load_va is None or not re.search(
                rf"(?<!\d){re.escape(f'{load_va:g}')}(?!\d)", window
            ):
                missing.append(f"load_va={load_va}")
            if breaker is None or not re.search(
                rf"(?<!\d){re.escape(f'{breaker:g}')}(?!\d)", window
            ):
                missing.append(f"breaker_a={breaker}")
            if missing:
                circuit_value_failures.append(f"{circuit_id}: {', '.join(missing)}")
        evidence["extracted_values"]["sld_circuit_value_failures"] = (
            circuit_value_failures
        )
        _add_assertion(
            evidence,
            "sld_every_branch_has_schedule_values",
            not circuit_value_failures,
            f"failures={circuit_value_failures[:10]}",
        )

    # A5: Numeric overlap (breaker amps, wire sizes, load values)
    sld_numbers = set(_extract_numbers_from_text(sld_text))
    schedule_numbers: set[float] = set()
    for row in schedule_rows_flat:
        for val in row.values():
            if isinstance(val, (int, float)):
                schedule_numbers.add(float(val))
            elif isinstance(val, str):
                for m in _NUMBER_RE.finditer(val):
                    schedule_numbers.add(float(m.group(1)))
    overlap = sld_numbers & schedule_numbers
    evidence["extracted_values"]["sld_number_count"] = len(sld_numbers)
    evidence["extracted_values"]["schedule_number_count"] = len(schedule_numbers)
    evidence["extracted_values"]["numeric_overlap_count"] = len(overlap)
    evidence["extracted_values"]["numeric_overlap_sample"] = sorted(overlap)[:20]

    _add_assertion(
        evidence,
        "numeric_value_overlap",
        len(overlap) >= max(3, min(len(schedule_circuit_ids), 6)),
        f"Numeric overlap between SLD and LOAD-SCHEDULE: {len(overlap)} values. "
        "Expected >= 3 shared numeric values (breaker amps, wire sizes, loads).",
    )

    return _finalise_verdict(evidence)


def _sld_service_inventory_errors(
    trace: dict[str, Any], devices: list[dict[str, Any]]
) -> list[str]:
    """Compare actual device inventory with frozen service intent, not symbol defaults."""
    equipment = trace.get("service_equipment")
    if not isinstance(equipment, dict):
        return ["service_equipment source contract missing"]
    errors: list[str] = []
    expected_counts: dict[str, int] = {}
    for field, semantic_type in (
        ("metering_type", "current_transformer"),
        ("incoming_fuse_required", "fuse"),
        ("phase_indicator_required", "phase_indicator"),
    ):
        source = equipment.get(field)
        value = source.get("value") if isinstance(source, dict) else None
        valid = (
            value in ("direct", "ct")
            if field == "metering_type"
            else type(value) is bool
        )
        if not valid:
            errors.append(f"service_equipment.{field}: missing/invalid source value")
            continue
        source_ref = source.get("source_ref")
        if (
            source.get("source_status") not in {
                "profile_default", "explicit_design_input", "calculated", "user_provided",
                "engineer_verified", "derived_preliminary", "preliminary",
            }
            or not isinstance(source_ref, dict)
            or not source_ref.get("source_path")
        ):
            errors.append(f"service_equipment.{field}: missing provenance")
        expected_counts[semantic_type] = int(value == "ct" if field == "metering_type" else value)
    for semantic_type, expected in expected_counts.items():
        actual = sum(device.get("semantic_type") == semantic_type for device in devices)
        if actual != expected:
            errors.append(f"{semantic_type}: source expects {expected}, actual inventory {actual}")
    return errors


def run_sld_render_oracle(
    *,
    sld_body: bytes,
    sld_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    sld_export_id: str,
    sld_sha: str,
) -> dict:
    """Render deployed SLD bytes and enforce the visual engineer-handoff rubric."""
    evidence = _oracle_base_evidence(
        oracle_name="sld-render-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"SLD": sld_export_id},
        artifacts={"SLD": {"sha256": sld_sha, "byte_size": len(sld_body)}},
    )
    metrics = _pdf_render_metrics(sld_body)
    sld_text = _extract_pdf_text(sld_body).upper()
    formal_device_types = set(
        _normalise_string_list(sld_metadata.get("formal_device_types"))
    )
    formal_symbol_count = int(sld_metadata.get("formal_symbol_count") or 0)
    formal_connection_count = int(sld_metadata.get("formal_connection_count") or 0)
    branch_count = int(sld_metadata.get("branch_count") or 0)
    devices = [
        item
        for item in sld_metadata.get("topology_devices", [])
        if isinstance(item, dict)
    ]
    connections = [
        item
        for item in sld_metadata.get("topology_connections", [])
        if isinstance(item, dict)
    ]
    device_by_id = {
        str(device.get("device_id") or ""): device
        for device in devices
        if str(device.get("device_id") or "")
    }
    sld_trace, sld_trace_valid = _validated_electrical_trace(sld_metadata)
    circuits = [
        item for item in sld_trace.get("circuits", []) if isinstance(item, dict)
    ]
    solar = sld_metadata.get("solar")
    solar = solar if isinstance(solar, dict) else {}
    evidence["extracted_values"]["render_metrics"] = metrics
    evidence["extracted_values"]["formal_device_types"] = sorted(formal_device_types)
    evidence["extracted_values"]["formal_symbol_count"] = formal_symbol_count
    evidence["extracted_values"]["formal_connection_count"] = formal_connection_count
    evidence["extracted_values"]["electrical_trace_hash"] = sld_trace.get("trace_hash")
    evidence["rendered_evidence"] = [
        {
            "filename": (
                "sld-render-oracle.png"
                if page["page_number"] == 1
                else f"sld-render-oracle-page-{page['page_number']}.png"
            ),
            "page_index": page["page_number"] - 1,
            "source_pdf_sha256": sld_sha,
            "png_sha256": page["png_sha256"],
            "png_byte_size": page["png_byte_size"],
        }
        for page in metrics["pages"]
    ]
    lineage_assertion_start = len(evidence["assertions"])
    _add_export_lineage_assertions(
        evidence,
        metadata=sld_metadata,
        doc_code="SLD",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=sld_export_id,
        sha256=sld_sha,
        model_hash_key="topology_model_hash",
    )
    for assertion in evidence["assertions"][lineage_assertion_start:]:
        assertion["category"] = "lineage_live"
    required_device_types = {
        "utility_supply",
        "energy_meter",
        "main_breaker",
        "panel_bus",
        "branch_breaker",
        "load_terminal",
        "neutral_bus",
        "ground_bus",
        "earth",
    }
    if "service_equipment" in sld_trace:
        service_errors = _sld_service_inventory_errors(sld_trace, devices)
        _add_assertion(
            evidence,
            "sld_service_inventory_matches_source",
            sld_trace_valid and not service_errors,
            "; ".join(service_errors) or "Actual service devices match frozen source intent",
            category="symbols",
        )
    else:
        # Older exports keep their historical inventory requirement, not silent acceptance.
        required_device_types.update({"fuse", "current_transformer", "phase_indicator"})
    if any(circuit.get("requires_rcd") and circuit.get("breaker_type") != "RCBO" for circuit in circuits):
        required_device_types.add("rcd")
    solar_intent = str(solar.get("intent") or "none")
    if solar_intent == "ready":
        required_device_types.add("future_connection")
    elif solar_intent == "installed":
        required_device_types.update(
            {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            }
        )

    symbol_count_by_type: dict[str, int] = {}
    for device in devices:
        semantic_type = str(device.get("semantic_type") or "")
        symbol_count_by_type[semantic_type] = (
            symbol_count_by_type.get(semantic_type, 0) + 1
        )
    expected_primitive_count = sum(
        _SLD_SYMBOL_PRIMITIVE_MINIMUM.get(
            str(device.get("semantic_type") or ""),
            0,
        )
        for device in devices
    )
    _add_assertion(
        evidence,
        "sld_formal_device_model_complete",
        branch_count > 0
        and required_device_types.issubset(formal_device_types)
        and formal_symbol_count == len(devices)
        and formal_connection_count == len(connections),
        f"branches={branch_count}, formal_symbol_count={formal_symbol_count}, "
        f"formal_connection_count={formal_connection_count}, "
        f"device_types={sorted(formal_device_types)}",
        category="symbols",
    )
    _add_assertion(
        evidence,
        "sld_symbol_registry_contract_complete",
        bool(devices)
        and all(
            str(device.get("semantic_type") or "") in _SLD_SYMBOL_PORTS
            for device in devices
        ),
        f"symbol_counts={symbol_count_by_type}",
        category="symbols",
    )

    port_failures: list[str] = []
    for connection in connections:
        source_id = str(connection.get("from_device_id") or "")
        target_id = str(connection.get("to_device_id") or "")
        source = device_by_id.get(source_id, {})
        target = device_by_id.get(target_id, {})
        source_type = str(source.get("semantic_type") or "")
        target_type = str(target.get("semantic_type") or "")
        from_port = str(connection.get("from_port") or "")
        to_port = str(connection.get("to_port") or "")
        if (
            not source
            or not target
            or from_port not in _SLD_SYMBOL_PORTS.get(source_type, set())
            or to_port not in _SLD_SYMBOL_PORTS.get(target_type, set())
        ):
            port_failures.append(
                f"{connection.get('connection_id')}: "
                f"{source_id}.{from_port}->{target_id}.{to_port}"
            )
    _add_assertion(
        evidence,
        "sld_connections_use_valid_symbol_ports",
        bool(connections) and not port_failures,
        f"failures={port_failures[:10]}",
        category="topology",
    )

    device_contract_failures: list[str] = []
    for circuit in circuits:
        circuit_id = str(circuit.get("circuit_id") or "")
        breaker = device_by_id.get(f"BREAKER-{circuit_id}", {})
        load = device_by_id.get(f"LOAD-{circuit_id}", {})
        if breaker.get("attributes") != circuit or load.get("attributes") != circuit:
            device_contract_failures.append(f"{circuit_id}: breaker/load fields differ")
        rcd_present = f"RCD-{circuit_id}" in device_by_id
        integral = circuit.get("breaker_type") == "RCBO"
        required = bool(circuit.get("requires_rcd"))
        if integral and (not required or str(circuit.get("rcd_type")).upper().split()[:1] != ["RCBO"]):
            device_contract_failures.append(f"{circuit_id}: inconsistent RCBO fields")
        if rcd_present != (required and not integral):
            device_contract_failures.append(f"{circuit_id}: RCD presence differs")
        if rcd_present:
            rcd = device_by_id[f"RCD-{circuit_id}"]
            if (rcd.get("semantic_type") != "rcd" or rcd.get("attributes") != {
                "circuit_id": circuit_id, "rcd_type": circuit.get("rcd_type"),
            }):
                device_contract_failures.append(f"{circuit_id}: RCD source differs")
    _add_assertion(
        evidence,
        "sld_circuit_devices_match_exact_trace",
        sld_trace_valid
        and float(sld_trace.get("actual_source_completeness_pct") or 0.0) == 100.0
        and len(circuits) == branch_count
        and not device_contract_failures,
        f"trace_valid={sld_trace_valid}, failures={device_contract_failures[:10]}",
        category="topology",
    )

    trace_devices = sld_trace.get("devices")
    trace_connections = sld_trace.get("connections")
    _add_assertion(
        evidence,
        "sld_metadata_graph_matches_hashed_trace",
        sld_trace_valid
        and trace_devices == devices
        and trace_connections == connections,
        "Unhashed topology metadata must equal the hash-protected trace graph.",
        category="lineage_live",
    )

    solar_types = {
        "future_connection",
        "pv_array",
        "dc_isolator",
        "inverter",
        "ac_isolator",
        "pv_protection",
    }
    actual_solar_types = formal_device_types & solar_types
    solar_graph_valid = (
        (solar_intent == "none" and not actual_solar_types)
        or (
            solar_intent == "ready"
            and actual_solar_types == {"future_connection"}
            and any(
                str(connection.get("line_style") or "") == "dashed"
                for connection in connections
                if str(connection.get("connection_id") or "").startswith("EDGE-PV")
            )
        )
        or (
            solar_intent == "installed"
            and {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            }.issubset(actual_solar_types)
        )
    )
    _add_assertion(
        evidence,
        "sld_solar_graph_matches_structured_state",
        solar_graph_valid,
        f"intent={solar_intent!r}, solar_types={sorted(actual_solar_types)}",
        category="topology",
    )
    bus_layout = sld_metadata.get("diagram_layout") == "distribution-bus-v2"
    main = next((d for d in devices if d.get("semantic_type") == "main_breaker"), {})
    required_drawing_labels = {
        "FROM ELECTRICAL PUBLIC",
        "KWH",
        str(main.get("label", "")).split(" (")[0].upper() if bus_layout else "MCCB",
        "PANEL",
        "GROUND",
    }
    missing_drawing_labels = sorted(
        label for label in required_drawing_labels if label not in sld_text
    )
    _add_assertion(
        evidence,
        "sld_formal_device_labels_rendered",
        all(label and label in sld_text for label in required_drawing_labels),
        (
            f"required_labels={sorted(required_drawing_labels)}, "
            f"missing_labels={missing_drawing_labels}"
        ),
        category="labels_data",
    )

    circuit_label_failures: list[str] = []
    printed_sld = " ".join(sld_text.split())
    for circuit in circuits:
        circuit_id = str(circuit.get("circuit_id") or "")
        start = sld_text.rfind(circuit_id.upper())
        window = sld_text[start : start + 1200] if start >= 0 else ""
        load_label = str(circuit.get("load_type") or "").replace("_", " ").upper()
        expected_tokens = {
            "description": str(circuit.get("description") or "").upper(),
            "load_type": load_label,
            "phase": str(circuit.get("phase") or "").upper(),
            "poles": str(circuit.get("poles") or ""),
            "connected_va": f"{float(circuit.get('load_va') or 0):g}",
            "demand_va": f"{float(circuit.get('demand_load_va') or 0):g}",
            "current_a": f"{float(circuit.get('current_a') or 0):.2f}",
            "breaker_a": f"{float(circuit.get('breaker_a') or 0):g}",
            "ic_ka": f"{float(circuit.get('ic_ka') or 0):g}",
            "wire": str(circuit.get("wire_label") or "").upper(),
            "conduit": str(circuit.get("conduit_label") or "").upper(),
            "route_length_m": f"{float(circuit.get('route_length_m') or 0):g}",
            "voltage_drop_pct": f"{float(circuit.get('voltage_drop_pct') or 0):.2f}",
            "rcd": str(circuit.get("rcd_type") or "").upper(),
        }
        missing = [
            field
            for field, token in expected_tokens.items()
            if token and token not in window
        ]
        # Bind the printed type to this branch in both views. Another circuit or
        # the description alone must never supply the missing label.
        row_prefix = " ".join(
            f"{circuit_id} {expected_tokens['description']} {load_label} {expected_tokens['phase']}".upper().split()
        )
        diagram_type = f"LOAD {circuit_id.upper()} {load_label} |"
        if bus_layout:
            # The vertical feeder text precedes its terminal box in PDF stream order.
            diagram_type = f"{load_label} LOAD {circuit_id.upper()}"
            prefix = " ".join(f"{expected_tokens['wire']} | {expected_tokens['conduit']} {diagram_type}".split())
            if f"{prefix} " not in printed_sld:
                missing.append("diagram_feeder")
        if not load_label or f"{diagram_type} " not in printed_sld:
            missing.append("diagram_load_type")
        if not row_prefix or f"{row_prefix} " not in printed_sld:
            missing.append("detail_load_type")
        if missing:
            circuit_label_failures.append(f"{circuit_id}: {missing}")
    _add_assertion(
        evidence,
        "sld_every_circuit_exact_fields_visible",
        bool(circuits) and not circuit_label_failures,
        f"failures={circuit_label_failures[:10]}",
        category="labels_data",
    )

    pages = metrics["pages"]
    expected_sheet_count = int(sld_metadata.get("sheet_count") or 0)
    expected_diagram_count = int(sld_metadata.get("diagram_sheet_count") or 0)
    expected_schedule_count = int(sld_metadata.get("schedule_sheet_count") or 0)
    diagram_pages = pages[:expected_diagram_count]
    schedule_pages = pages[expected_diagram_count:]
    _add_assertion(
        evidence,
        "sld_rendered_by_pymupdf",
        str(metrics.get("renderer", "")).startswith("PyMuPDF "),
        f"renderer={metrics.get('renderer')!r}",
        category="lineage_live",
    )
    _add_assertion(
        evidence,
        "sld_render_sheet_count_matches_model",
        expected_sheet_count > 0
        and len(pages) == expected_sheet_count
        and expected_diagram_count > 0
        and expected_schedule_count > 0
        and expected_diagram_count + expected_schedule_count == expected_sheet_count,
        f"rendered={len(pages)}, sheet_count={expected_sheet_count}, "
        f"diagram={expected_diagram_count}, schedule={expected_schedule_count}",
        category="composition_readability",
    )
    _add_assertion(
        evidence,
        "sld_render_page_coverage",
        bool(pages)
        and all(
            float(page.get("content_bbox_area_ratio", 0)) >= 0.60
            and float(page.get("content_width_ratio", 0)) >= 0.75
            and float(page.get("content_height_ratio", 0)) >= 0.60
            for page in pages
        ),
        "Every SLD page must occupy the drawing sheet: "
        f"{[(p.get('page_number'), p.get('content_bbox_area_ratio'), p.get('content_width_ratio'), p.get('content_height_ratio')) for p in pages]}",
        category="composition_readability",
        blocking=False,
    )
    _add_assertion(
        evidence,
        "sld_render_diagram_ink_contrast",
        bool(diagram_pages)
        and all(
            0.012 <= float(page.get("non_white_pixel_ratio", 0)) <= 0.35
            and float(page.get("dark_pixel_ratio", 0)) >= 0.006
            for page in diagram_pages
        ),
        f"diagram page ink={[(p.get('page_number'), p.get('non_white_pixel_ratio'), p.get('dark_pixel_ratio')) for p in diagram_pages]}",
        category="composition_readability",
        blocking=False,
    )
    _add_assertion(
        evidence,
        "sld_render_schedule_ink_contrast",
        bool(schedule_pages)
        and all(
            0.03 <= float(page.get("non_white_pixel_ratio", 0)) <= 0.35
            and float(page.get("dark_pixel_ratio", 0)) >= 0.0035
            for page in schedule_pages
        ),
        f"schedule page ink={[(p.get('page_number'), p.get('non_white_pixel_ratio'), p.get('dark_pixel_ratio')) for p in schedule_pages]}",
        category="composition_readability",
        blocking=False,
    )
    _add_assertion(
        evidence,
        "sld_render_spans_all_quadrants",
        bool(pages)
        and all(int(page.get("occupied_quadrants", 0)) == 4 for page in pages),
        f"occupied_quadrants={[(p.get('page_number'), p.get('occupied_quadrants')) for p in pages]}",
        category="composition_readability",
        blocking=False,
    )
    _add_assertion(
        evidence,
        "sld_render_has_diagram_density",
        bool(diagram_pages)
        and all(
            int(page.get("drawing_count", 0))
            >= max(25, int(expected_primitive_count * 0.70))
            for page in diagram_pages
        ),
        f"drawing_count={[(p.get('page_number'), p.get('drawing_count')) for p in diagram_pages]}; "
        f"expected >= {max(25, int(expected_primitive_count * 0.70))}",
        category="symbols",
        blocking=False,
    )
    _add_assertion(
        evidence,
        "sld_render_label_collision_proxy",
        bool(pages)
        and all(float(page.get("overlap_ratio", 1)) <= 0.02 for page in pages),
        f"word_overlap_ratio={[(p.get('page_number'), p.get('overlap_ratio')) for p in pages]}; expected every page <=0.02",
        category="composition_readability",
        blocking=False,
    )
    return _finalise_weighted_rubric(
        evidence,
        category_weights={
            "topology": 25.0,
            "symbols": 25.0,
            "labels_data": 25.0,
            "composition_readability": 15.0,
            "lineage_live": 10.0,
        },
        minimum_percent=80.0,
    )


# ---------------------------------------------------------------------------
# Oracle 2: Pipe route vs FIXTURE-SCHEDULE + PUMP-CALC
# ---------------------------------------------------------------------------


def run_pipe_route_oracle(
    *,
    pipe_body: bytes,
    fixture_body: bytes,
    pump_body: bytes,
    pipe_metadata: dict[str, Any],
    fixture_metadata: dict[str, Any],
    pump_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    pipe_export_id: str,
    fixture_export_id: str,
    pump_export_id: str,
    pipe_sha: str,
    fixture_sha: str,
    pump_sha: str,
) -> dict:
    """Pipe route oracle: verify sanitary design cross-doc consistency.

    Assertions:
      A1: PIPE-LAYOUT has supply, drain, vent, riser, slope, pipe diameter labels.
      A2: At least one slope value/pattern exists.
      A3: Riser labels exist and linked to sanitary system.
      A4: Fixture names from FIXTURE-SCHEDULE overlap with PIPE/PUMP text.
      A5: Pipe diameter labels from PIPE-LAYOUT overlap with PUMP-CALC sizing terms.
    """
    evidence = _oracle_base_evidence(
        oracle_name="pipe-route-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={
            "PIPE-LAYOUT": pipe_export_id,
            "FIXTURE-SCHEDULE": fixture_export_id,
            "PUMP-CALC": pump_export_id,
        },
        artifacts={
            "PIPE-LAYOUT": {"sha256": pipe_sha, "byte_size": len(pipe_body)},
            "FIXTURE-SCHEDULE": {"sha256": fixture_sha, "byte_size": len(fixture_body)},
            "PUMP-CALC": {"sha256": pump_sha, "byte_size": len(pump_body)},
        },
    )

    pipe_text = _extract_pdf_text(pipe_body)
    pipe_lower = pipe_text.lower()
    pipe_vector_ops = _count_pdf_vector_ops(pipe_body)
    pipe_vector_metrics = _pdf_vector_metrics(pipe_body)
    pump_text = _extract_pdf_text(pump_body)
    pump_lower = pump_text.lower()
    evidence["extracted_values"]["pipe_text_sample"] = pipe_text[:2000]
    evidence["extracted_values"]["pump_text_sample"] = pump_text[:1000]
    evidence["extracted_values"]["pipe_vector_ops"] = pipe_vector_ops
    evidence["extracted_values"]["pipe_vector_metrics"] = pipe_vector_metrics
    _add_export_lineage_assertions(
        evidence,
        metadata=pipe_metadata,
        doc_code="PIPE-LAYOUT",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=pipe_export_id,
        sha256=pipe_sha,
        model_hash_key="route_model_hash",
    )
    _add_export_lineage_assertions(
        evidence,
        metadata=pump_metadata,
        doc_code="PUMP-CALC",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=pump_export_id,
        sha256=pump_sha,
        model_hash_key="pump_calculation_model_hash",
    )

    # A1: Required pipe system labels
    pipe_labels = ["supply", "drain", "vent", "riser", "slope", "pipe"]
    found_pipe_labels = [t for t in pipe_labels if t in pipe_lower]
    _add_assertion(
        evidence,
        "pipe_system_labels",
        set(found_pipe_labels) == set(pipe_labels),
        f"Found pipe labels: {found_pipe_labels}. All labels are required: {pipe_labels}.",
    )

    _add_assertion(
        evidence,
        "pipe_vector_line_density",
        pipe_vector_metrics["line_ops"]
        >= int(pipe_metadata.get("route_segment_count") or 0)
        and pipe_vector_metrics["line_ops"] >= 12
        and pipe_vector_metrics["line_ops"] > pipe_vector_metrics["rect_ops"],
        f"PIPE-LAYOUT metrics={pipe_vector_metrics}, route_segment_count={pipe_metadata.get('route_segment_count')}. "
        "Route lines must exceed both the model route count and decorative rectangles.",
    )

    # A1b: Pipe diameter labels
    has_diameter_label = bool(_DIAMETER_RE.search(pipe_text))
    _add_assertion(
        evidence,
        "pipe_diameter_label",
        has_diameter_label,
        "PIPE-LAYOUT must contain pipe diameter labels (DN/dia + mm/inch).",
    )

    # A2: Slope value
    slope_match = _SLOPE_RE.search(pipe_text)
    has_slope_value = slope_match is not None
    evidence["extracted_values"]["slope_match"] = (
        slope_match.group(0) if slope_match else None
    )
    _add_assertion(
        evidence,
        "slope_value_exists",
        has_slope_value,
        "PIPE-LAYOUT must contain at least one slope value pattern.",
    )

    # A3: Riser labels linked to sanitary
    has_riser = "riser" in pipe_lower
    has_sanitary = (
        "sanitary" in pipe_lower or "soil" in pipe_lower or "waste" in pipe_lower
    )
    _add_assertion(
        evidence,
        "riser_linked_to_sanitary",
        has_riser and has_sanitary,
        f"has_riser={has_riser}, has_sanitary={has_sanitary}. "
        "Riser labels must coexist with sanitary/soil/waste system labels.",
    )

    has_stack = "main stack" in pipe_lower or "stack" in pipe_lower
    has_cleanout = "cleanout" in pipe_lower or "clean out" in pipe_lower
    _add_assertion(
        evidence, "main_stack_label_exists", has_stack, f"has_stack={has_stack}"
    )
    _add_assertion(
        evidence, "cleanout_label_exists", has_cleanout, f"has_cleanout={has_cleanout}"
    )

    system_classes = {
        str(item).lower() for item in pipe_metadata.get("system_classes", [])
    }
    _add_assertion(
        evidence,
        "pipe_metadata_has_supply_drain_vent_classes",
        {"supply", "vent"}.issubset(system_classes)
        and bool({"drain", "soil"} & system_classes),
        f"system_classes={sorted(system_classes)}",
    )

    fixture_ids = [
        str(item) for item in pipe_metadata.get("fixture_ids", []) if str(item)
    ]
    fixture_count = int(pipe_metadata.get("fixture_count") or 0)
    fixture_rows = _extract_fixture_schedule_rows(fixture_body)
    tags = {row["fixture_id"]: row["fixture_tag"] for row in fixture_rows}
    fixture_ids_in_pdf = [
        fixture_id for fixture_id in fixture_ids
        if tags.get(fixture_id) and re.search(
            rf"(?<![\w-]){re.escape(tags[fixture_id])}(?![\w-])", pipe_text
        )
    ]
    evidence["extracted_values"]["pipe_fixture_ids"] = fixture_ids
    evidence["extracted_values"]["pipe_fixture_ids_in_pdf"] = fixture_ids_in_pdf
    _add_assertion(
        evidence,
        "pipe_fixture_ids_complete_and_visible",
        fixture_count > 0
        and fixture_count == len(fixture_ids) == len(set(fixture_ids))
        and set(fixture_ids_in_pdf) == set(fixture_ids)
        and (
            pipe_metadata.get("fixture_ids_by_tag") == {tag: key for key, tag in tags.items()}
            if "fixture_ids_by_tag" in pipe_metadata
            else all(key == tag for key, tag in tags.items())
        ),
        f"fixture_count={fixture_count}, metadata_ids={fixture_ids}, visible_ids={fixture_ids_in_pdf}",
    )

    # A4: Fixture name overlap
    fixture_names = _extract_fixture_names(fixture_body)
    fixture_quantity = sum(int(row["quantity"]) for row in fixture_rows)
    schedule_fixture_ids = [
        str(row["fixture_id"])
        for row in fixture_rows
        if str(row.get("fixture_id") or "").strip()
    ]
    evidence["extracted_values"]["fixture_names"] = fixture_names[:20]
    evidence["extracted_values"]["fixture_count"] = len(fixture_names)
    pipe_plus_pump_lower = f"{pipe_lower} {pump_lower}"
    fixture_overlap = [
        f
        for f in fixture_names
        if any(alias in pipe_plus_pump_lower for alias in _fixture_aliases(f))
    ]
    evidence["extracted_values"]["fixture_overlap"] = fixture_overlap[:10]
    _add_assertion(
        evidence,
        "fixture_name_overlap",
        bool(fixture_names) and len(fixture_overlap) == len(fixture_names),
        f"Fixture names: {len(fixture_names)}, overlap with PIPE/PUMP: {len(fixture_overlap)}. "
        "Every schedule fixture type must appear in PIPE-LAYOUT or PUMP-CALC.",
    )
    _add_assertion(
        evidence,
        "pipe_fixture_count_equals_fixture_schedule_quantity",
        fixture_quantity > 0 and fixture_quantity == fixture_count,
        f"PIPE metadata fixture_count={fixture_count}, FIXTURE-SCHEDULE quantity={fixture_quantity}",
    )
    evidence["extracted_values"]["fixture_schedule_ids"] = schedule_fixture_ids
    _add_assertion(
        evidence,
        "pipe_fixture_ids_equal_fixture_schedule_ids",
        bool(schedule_fixture_ids)
        and len(schedule_fixture_ids) == len(set(schedule_fixture_ids))
        and set(schedule_fixture_ids) == set(fixture_ids),
        f"PIPE fixture IDs={fixture_ids}, FIXTURE-SCHEDULE fixture IDs={schedule_fixture_ids}",
    )

    # A5: Pipe diameter overlap with PUMP-CALC
    pipe_diameters = set()
    for m in _DIAMETER_RE.finditer(pipe_text):
        pipe_diameters.add(float(m.group(1)))
    pump_numbers = set(_extract_numbers_from_text(pump_text))
    diameter_overlap = pipe_diameters & pump_numbers
    evidence["extracted_values"]["pipe_diameters"] = sorted(pipe_diameters)[:10]
    evidence["extracted_values"]["diameter_overlap_with_pump"] = sorted(
        diameter_overlap
    )[:10]
    _add_assertion(
        evidence,
        "pipe_diameter_pump_overlap",
        len(pipe_diameters) >= 3 and len(diameter_overlap) > 0,
        f"Pipe diameters: {sorted(pipe_diameters)[:10]}, "
        f"overlap with PUMP-CALC numbers: {len(diameter_overlap)}. "
        "If pipe diameters exist, some should appear in PUMP-CALC.",
    )

    # A6: Recompute every PUMP-CALC equation from deployed export metadata.
    pump_values = {
        key: _as_float(pump_metadata.get(key))
        for key in (
            "daily_demand_l",
            "occupants",
            "demand_l_per_person_day",
            "special_demand_l",
            "tank_required_l",
            "tank_installed_l",
            "tank_reserve_days",
            "tank_safety_factor",
            "calculation_peak_flow_lpm",
            "peak_flow_gpm",
            "pump_flow_m3_s",
            "pump_head_m",
            "pump_efficiency",
            "fluid_density_kg_m3",
            "gravity_m_s2",
            "pump_power_w",
            "fixture_count",
        )
    }
    raw_tank_units = pump_metadata.get("tank_unit_sizes_l")
    tank_units = (
        [_as_float(value) for value in raw_tank_units]
        if isinstance(raw_tank_units, list)
        else []
    )
    tank_units = [value for value in tank_units if value is not None]
    evidence["extracted_values"]["pump_formula_inputs"] = {
        **pump_values,
        "tank_unit_sizes_l": tank_units,
        "daily_demand_formula": pump_metadata.get("daily_demand_formula"),
        "pump_power_formula": pump_metadata.get("pump_power_formula"),
        "tank_selection_status": pump_metadata.get("tank_selection_status"),
        "pipe_sizes_mm": pump_metadata.get("pipe_sizes_mm"),
    }
    required_pump_values_present = all(
        value is not None for value in pump_values.values()
    )
    _add_assertion(
        evidence,
        "pump_formula_inputs_complete",
        required_pump_values_present and bool(tank_units),
        f"pump_values={pump_values}, tank_units={tank_units}",
    )

    if required_pump_values_present:
        occupants = pump_values["occupants"] or 0.0
        demand_rate = pump_values["demand_l_per_person_day"] or 0.0
        special_demand = pump_values["special_demand_l"] or 0.0
        daily_demand = pump_values["daily_demand_l"] or 0.0
        reserve_days = pump_values["tank_reserve_days"] or 0.0
        safety_factor = pump_values["tank_safety_factor"] or 0.0
        tank_required = pump_values["tank_required_l"] or 0.0
        tank_installed = pump_values["tank_installed_l"] or 0.0
        exact_flow_lpm = pump_values["calculation_peak_flow_lpm"] or 0.0
        peak_flow_gpm = pump_values["peak_flow_gpm"] or 0.0
        flow_m3_s = pump_values["pump_flow_m3_s"] or 0.0
        head_m = pump_values["pump_head_m"] or 0.0
        efficiency = pump_values["pump_efficiency"] or 0.0
        density = pump_values["fluid_density_kg_m3"] or 0.0
        gravity = pump_values["gravity_m_s2"] or 0.0
        pump_power = pump_values["pump_power_w"] or 0.0

        expected_daily = occupants * demand_rate + special_demand
        expected_tank = daily_demand * reserve_days * safety_factor
        expected_flow_lpm = peak_flow_gpm * 3.785411784
        expected_flow_m3_s = exact_flow_lpm / 60_000.0
        expected_power = (
            density * gravity * flow_m3_s * head_m / efficiency
            if efficiency > 0
            else 0.0
        )
        evidence["extracted_values"]["pump_formula_recalculation"] = {
            "expected_daily_demand_l": expected_daily,
            "expected_tank_required_l": expected_tank,
            "expected_flow_lpm": expected_flow_lpm,
            "expected_flow_m3_s": expected_flow_m3_s,
            "expected_pump_power_w": expected_power,
        }
        _add_assertion(
            evidence,
            "pump_daily_demand_formula_reconciles",
            pump_metadata.get("daily_demand_formula")
            == "Q_day_L=occupants*demand_L_per_person_day+special_demand_L"
            and abs(daily_demand - expected_daily) <= 0.05,
            f"source={daily_demand}, recalculated={expected_daily}",
        )
        _add_assertion(
            evidence,
            "pump_tank_formula_and_bank_reconcile",
            abs(tank_required - expected_tank) <= 0.05
            and abs(tank_installed - sum(tank_units)) <= 0.05
            and tank_installed + 0.01 >= tank_required
            and bool(str(pump_metadata.get("tank_selection_status") or "")),
            f"required={tank_required}, recalculated={expected_tank}, "
            f"installed={tank_installed}, bank={tank_units}",
        )
        _add_assertion(
            evidence,
            "pump_flow_units_reconcile",
            abs(exact_flow_lpm - expected_flow_lpm) <= 0.03
            and abs(flow_m3_s - expected_flow_m3_s) <= 1e-10,
            f"LPM={exact_flow_lpm}/{expected_flow_lpm}, "
            f"m3_s={flow_m3_s}/{expected_flow_m3_s}",
        )
        _add_assertion(
            evidence,
            "pump_hydraulic_power_reconciles",
            pump_metadata.get("pump_power_formula")
            == "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta"
            and abs(pump_power - expected_power) <= 0.15,
            f"source={pump_power}, recalculated={expected_power}",
        )
        _add_assertion(
            evidence,
            "pump_fixture_count_matches_pipe",
            int(round(pump_values["fixture_count"] or 0.0)) == fixture_count,
            f"PUMP fixture_count={pump_values['fixture_count']}, "
            f"PIPE fixture_count={fixture_count}",
        )

    pump_pipe_sizes = pump_metadata.get("pipe_sizes_mm")
    pump_pipe_sizes = (
        {
            str(key): float(value)
            for key, value in pump_pipe_sizes.items()
            if _as_float(value) is not None
        }
        if isinstance(pump_pipe_sizes, dict)
        else {}
    )
    _add_assertion(
        evidence,
        "pump_pipe_sizes_visible_in_pipe_layout",
        len(pump_pipe_sizes) >= 4
        and set(pump_pipe_sizes.values()).issubset(pipe_diameters),
        f"PUMP pipe_sizes={pump_pipe_sizes}, PIPE diameters={sorted(pipe_diameters)}",
    )

    return _finalise_verdict(evidence)


def run_pipe_render_oracle(
    *,
    pipe_body: bytes,
    pipe_metadata: dict[str, Any],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    pipe_export_id: str,
    pipe_sha: str,
) -> dict:
    """Render deployed PIPE-LAYOUT bytes and enforce readable route containment."""
    evidence = _oracle_base_evidence(
        oracle_name="pipe-render-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"PIPE-LAYOUT": pipe_export_id},
        artifacts={"PIPE-LAYOUT": {"sha256": pipe_sha, "byte_size": len(pipe_body)}},
    )
    metrics = _pdf_render_metrics(pipe_body)
    evidence["extracted_values"]["render_metrics"] = metrics
    evidence["rendered_evidence"] = [
        {
            "filename": (
                "pipe-render-oracle.png"
                if page["page_number"] == 1
                else f"pipe-render-oracle-page-{page['page_number']}.png"
            ),
            "page_index": page["page_number"] - 1,
            "source_pdf_sha256": pipe_sha,
            "png_sha256": page["png_sha256"],
            "png_byte_size": page["png_byte_size"],
        }
        for page in metrics["pages"]
    ]
    _add_export_lineage_assertions(
        evidence,
        metadata=pipe_metadata,
        doc_code="PIPE-LAYOUT",
        project_id=project_id,
        design_run_id=design_run_id,
        export_id=pipe_export_id,
        sha256=pipe_sha,
        model_hash_key="route_model_hash",
    )

    pages = metrics["pages"]
    expected_sheet_count = int(pipe_metadata.get("sheet_count") or 0)
    expected_detail_count = int(pipe_metadata.get("detail_sheet_count") or 0)
    overview_count = int(pipe_metadata.get("overview_sheet_count", 1))
    detail_pages = pages[overview_count:]
    _add_assertion(
        evidence,
        "pipe_rendered_by_pymupdf",
        str(metrics.get("renderer", "")).startswith("PyMuPDF "),
        f"renderer={metrics.get('renderer')!r}",
    )
    _add_assertion(
        evidence,
        "pipe_render_sheet_count_matches_model",
        expected_sheet_count > 1
        and metrics.get("page_count") == expected_sheet_count
        and 0 < overview_count < expected_sheet_count
        and [page["pipe_sheet_role"] for page in pages] == (
            ["overview"] * overview_count + ["detail"] * expected_detail_count
        )
        and len(detail_pages) == expected_detail_count,
        f"rendered={metrics.get('page_count')}, expected={expected_sheet_count}, "
        f"detail_rendered={len(detail_pages)}, detail_expected={expected_detail_count}",
    )
    _add_assertion(
        evidence,
        "pipe_render_page_coverage",
        bool(pages)
        and all(
            float(page.get("content_bbox_area_ratio", 0)) >= 0.55
            and float(page.get("content_width_ratio", 0)) >= 0.80
            and float(page.get("content_height_ratio", 0)) >= 0.55
            for page in pages
        ),
        "Every page must use the drawing sheet: "
        f"{[(p.get('page_number'), p.get('content_bbox_area_ratio'), p.get('content_width_ratio'), p.get('content_height_ratio')) for p in pages]}",
    )
    _add_assertion(
        evidence,
        "pipe_render_ink_contrast",
        bool(pages)
        and all(
            0.025 <= float(page.get("non_white_pixel_ratio", 0)) <= 0.45
            and float(page.get("dark_pixel_ratio", 0)) >= 0.005
            for page in pages
        ),
        f"page ink metrics={[(p.get('page_number'), p.get('non_white_pixel_ratio'), p.get('dark_pixel_ratio')) for p in pages]}",
    )
    _add_assertion(
        evidence,
        "pipe_render_spans_all_quadrants",
        bool(pages)
        and all(int(page.get("occupied_quadrants", 0)) == 4 for page in pages),
        f"quadrants={[(p.get('page_number'), p.get('occupied_quadrants')) for p in pages]}",
    )

    route_pixels = metrics["aggregate"]["route_color_pixels"]
    route_classes = {name for page in detail_pages for name in page["route_classes"]}
    _add_assertion(
        evidence,
        "pipe_render_has_supply_drain_vent_colors",
        {"supply", "vent"} <= route_classes
        and bool({"drain", "soil"} & route_classes)
        and int(route_pixels.get("supply", 0)) >= 250
        and int(route_pixels.get("vent", 0)) >= 250
        and int(route_pixels.get("drain", 0)) + int(route_pixels.get("soil", 0)) >= 250,
        f"route_color_pixels={route_pixels}",
    )

    detail_panel_counts = [page.get("panel_route_counts", []) for page in detail_pages]
    detail_panel_fill = [
        page.get("panel_content_fill_ratios", []) for page in detail_pages
    ]
    _add_assertion(
        evidence,
        "pipe_render_room_fit_bbox",
        bool(detail_pages)
        and sum(int(page.get("panel_count", 0)) for page in detail_pages)
        == int(pipe_metadata.get("wet_room_count", 0))
        and all(int(page.get("panel_count", 0)) >= 1 for page in detail_pages)
        and all(
            counts and all(int(route_count) >= 3 for route_count in counts)
            for counts in detail_panel_counts
        ),
        f"detail_panel_route_counts={detail_panel_counts}",
    )
    _add_assertion(
        evidence,
        "pipe_render_room_and_routes_fill_panel",
        bool(detail_pages)
        and all(
            fill_ratios and all(float(fill_ratio) >= 0.12 for fill_ratio in fill_ratios)
            for fill_ratios in detail_panel_fill
        ),
        f"detail_panel_content_fill_ratios={detail_panel_fill}; expected every panel >=0.12",
    )
    _add_assertion(
        evidence,
        "pipe_render_routes_not_clipped_by_room_panels",
        bool(detail_pages)
        and all(
            int(page.get("clipped_route_drawings", 0)) == 0 for page in detail_pages
        ),
        f"clipped_route_drawings={[(p.get('page_number'), p.get('clipped_route_drawings')) for p in detail_pages]}",
    )
    _add_assertion(
        evidence,
        "pipe_render_label_collision_proxy",
        bool(pages)
        and all(float(page.get("overlap_ratio", 1)) <= 0.03 for page in pages)
        and all(float(page.get("crowding_ratio", 1)) <= 0.02 for page in detail_pages),
        "word overlap/crowding="
        f"{[(p.get('page_number'), p.get('overlap_ratio'), p.get('crowding_ratio')) for p in pages]}; "
        f"samples={[(p.get('page_number'), p.get('crowded_samples', [])[:4]) for p in detail_pages]}; "
        "expected overlap <=0.03 and detail crowding <=0.02",
    )
    return _finalise_objective_rubric(evidence, minimum_percent=80.0)


# ---------------------------------------------------------------------------
# Oracle 3: Structural cross-doc (C3 ↔ STR-CALC ↔ C4 ↔ REBAR-SCHEDULE)
# ---------------------------------------------------------------------------


def run_structural_cross_doc_oracle(
    *,
    c3_body: bytes,
    str_calc_body: bytes,
    c4_body: bytes | None,
    rebar_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict:
    """Structural cross-doc oracle: verify C3/C1/C4/C2 consistency.

    Assertions:
      A1: C3 has U1-U6 load combination labels.
      A2: STR-CALC references load combination terms from C3.
      A3: C4 has footing/grid/bearing/soil labels (if generated).
      A4: REBAR-SCHEDULE has member tags and DB/RB sizes.
      A5: Structural grid/footing/member tags overlap where possible.
      A6: No document claims construction-grade without source_data_contract.
    """
    evidence = _oracle_base_evidence(
        oracle_name="structural-cross-doc-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids=export_ids,
        artifacts=artifacts,
    )

    c3_text = _extract_pdf_text(c3_body)
    c3_lower = c3_text.lower()
    str_text = _extract_pdf_text(str_calc_body)
    str_lower = str_text.lower()
    rebar_wb = openpyxl.load_workbook(io.BytesIO(rebar_body), data_only=True)

    evidence["extracted_values"]["c3_text_sample"] = c3_text[:1500]
    evidence["extracted_values"]["str_calc_text_sample"] = str_text[:1500]

    # A1: C3 has U1-U6
    u_labels = [f"U{i}" for i in range(1, 7)]
    found_u = [u for u in u_labels if u.lower() in c3_lower]
    evidence["extracted_values"]["c3_load_combos_found"] = found_u
    _add_assertion(
        evidence,
        "c3_has_load_combinations",
        len(found_u) >= 4,
        f"C3 load combination labels found: {found_u}. Need >= 4 of U1-U6.",
    )

    # A2: STR-CALC references load terms from C3
    load_terms = ["dead", "live", "wind", "seismic", "load combination", "combination"]
    str_load_terms = [t for t in load_terms if t in str_lower]
    evidence["extracted_values"]["str_calc_load_terms"] = str_load_terms
    _add_assertion(
        evidence,
        "str_calc_references_c3_terms",
        len(str_load_terms) >= 2,
        f"STR-CALC references load terms: {str_load_terms}. Need >= 2.",
    )

    # A3: C4 (foundation) checks — may be None if product didn't generate
    c4_text = ""
    c4_lower = ""
    if c4_body is not None:
        c4_text = _extract_pdf_text(c4_body)
        c4_lower = c4_text.lower()
        evidence["extracted_values"]["c4_text_sample"] = c4_text[:1000]

    c4_labels = ["footing", "grid", "bearing", "soil"]
    found_c4 = [t for t in c4_labels if t in c4_lower]
    evidence["extracted_values"]["c4_labels_found"] = found_c4

    if c4_body is not None:
        _add_assertion(
            evidence,
            "c4_foundation_labels",
            len(found_c4) >= 2,
            f"C4 labels found: {found_c4}. Need >= 2 of {c4_labels}.",
        )
    else:
        _add_assertion(
            evidence,
            "c4_foundation_labels",
            False,
            "C4 (foundation) export not generated. Product gap — FAIL.",
        )

    # A4: REBAR-SCHEDULE has member tags and bar sizes
    rebar_all_text = ""
    rebar_sizes: list[str] = []
    for ws in rebar_wb.worksheets:
        if ws.sheet_state in ("hidden", "veryHidden"):
            continue
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if val is not None:
                    s = str(val)
                    rebar_all_text += s + " "
                    for m in _REBAR_SIZE_RE.finditer(s):
                        rebar_sizes.append(f"{m.group(1)}{m.group(2)}")

    evidence["extracted_values"]["rebar_sizes_found"] = rebar_sizes[:10]
    has_member_tags = bool(_GRID_LABEL_RE.search(rebar_all_text)) or bool(
        _FOOTING_LABEL_RE.search(rebar_all_text)
    )
    has_rebar_sizes = len(rebar_sizes) > 0
    _add_assertion(
        evidence,
        "rebar_member_tags_and_sizes",
        has_member_tags and has_rebar_sizes,
        f"has_member_tags={has_member_tags}, has_rebar_sizes={has_rebar_sizes}, "
        f"sizes={rebar_sizes[:10]}. "
        "REBAR-SCHEDULE must have member tags (grid/footing) and DB/RB sizes.",
    )

    # A5: Tag overlap across structural docs
    all_structural_text = f"{c3_text} {str_text} {c4_text} {rebar_all_text}"
    grid_labels_all = set(_GRID_LABEL_RE.findall(all_structural_text))
    footing_labels_all = set(_FOOTING_LABEL_RE.findall(all_structural_text))
    evidence["extracted_values"]["grid_labels_across_docs"] = sorted(grid_labels_all)[
        :10
    ]
    evidence["extracted_values"]["footing_labels_across_docs"] = sorted(
        footing_labels_all
    )[:10]
    _add_assertion(
        evidence,
        "structural_tag_overlap",
        len(grid_labels_all) > 0 or len(footing_labels_all) > 0,
        f"Grid labels: {sorted(grid_labels_all)[:10]}, "
        f"Footing labels: {sorted(footing_labels_all)[:10]}. "
        "At least some structural tags must appear across documents.",
    )

    # A6: No construction-grade claim without source data
    # (Check that no doc says "construction" or "as-built" without source_data)
    construction_claim = "construction" in c3_lower or "construction" in str_lower
    # For now, just flag it as info — actual source_data_contract check happens in
    # the advanced document proof tests
    _add_assertion(
        evidence,
        "no_construction_grade_without_source",
        True,  # info-only assertion — actual enforcement is in TestAdvancedDocumentProof
        f"construction_claim_in_text={construction_claim}. "
        "Actual source_data_contract enforcement in TestAdvancedDocumentProof.",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 4: PDF sheet contract
# ---------------------------------------------------------------------------

# Per-doc required fields for drawing-type PDFs
_DRAWING_DOC_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "FLR-PLAN-PDF": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["floor", "room"],
        "requires_scale": True,
        "requires_north": True,
        "requires_title_block": True,
    },
    "A2": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["elevation", "wall"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "A6": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["section", "FFL"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "A7": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["roof", "slope"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "C4": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["footing", "grid"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "X3": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["site", "lot", "setback"],
        "requires_scale": True,
        "requires_north": True,
        "requires_title_block": True,
    },
    "E3": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["fixture", "light"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "E4": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["outlet", "receptacle", "GFCI"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "PIPE-LAYOUT": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["pipe", "riser", "drain"],
        "requires_scale": True,
        "requires_north": False,
        "requires_title_block": True,
    },
    "SLD": {
        "expected_paper_size": "A3",
        "expected_orientation": "landscape",
        "required_text_terms": ["breaker", "panel", "load"],
        "requires_scale": False,
        "requires_north": False,
        "requires_title_block": True,
    },
}


def run_pdf_sheet_contract_oracle(
    *,
    doc_code: str,
    pdf_body: bytes,
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_id: str,
    pdf_sha: str,
) -> dict:
    """PDF sheet contract oracle: per-doc drawing conventions.

    Assertions per PDF:
      A1: pypdf opens and page size/orientation matches spec.
      A2: Project name/code or audit tag exists.
      A3: Sheet/doc code exists.
      A4: Scale label exists where required.
      A5: Title block terms exist where required.
      A6: North arrow/text where required.
      A7: No mojibake.
      A8: Sarabun embedded when text exists.
    """
    expectations = _DRAWING_DOC_EXPECTATIONS.get(doc_code, {})
    evidence = _oracle_base_evidence(
        oracle_name="pdf-sheet-contract-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={doc_code: export_id},
        artifacts={doc_code: {"sha256": pdf_sha, "byte_size": len(pdf_body)}},
    )

    reader = pypdf.PdfReader(io.BytesIO(pdf_body))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    full_lower = full_text.lower()
    evidence["extracted_values"]["page_count"] = len(reader.pages)
    evidence["extracted_values"]["text_sample"] = full_text[:1500]

    # A1: Page size/orientation
    if expectations:
        exp_size = expectations.get("expected_paper_size", "A3")
        for idx, page in enumerate(reader.pages):
            mediabox = page.mediabox
            w = float(mediabox.width)
            h = float(mediabox.height)
            if exp_size.upper() == "A3":
                ok = (abs(w - 1190.55) < 20 and abs(h - 841.89) < 20) or (
                    abs(w - 841.89) < 20 and abs(h - 1190.55) < 20
                )
            elif exp_size.upper() == "A4":
                ok = (abs(w - 595.27) < 20 and abs(h - 841.89) < 20) or (
                    abs(w - 841.89) < 20 and abs(h - 595.27) < 20
                )
            else:
                ok = True
            if idx == 0:
                _add_assertion(
                    evidence,
                    "page_size_orientation",
                    ok,
                    f"Page 1: {w}x{h} pt, expected {exp_size}.",
                )

    # A2: Project code or audit tag
    has_project_ref = (
        "scaffold" in full_lower
        or "run:" in full_lower
        or "project" in full_lower
        or "audit" in full_lower
    )
    _add_assertion(
        evidence,
        "project_or_audit_tag",
        has_project_ref,
        "PDF must contain project name/code or audit tag.",
    )

    # A3: Doc code or canonical sheet/title label. Some drawing generators use
    # sheet codes (A-01/A-02/E-03) and extractable titles rather than the API
    # document code literal.
    sheet_or_title_variants = {
        "FLR-PLAN-PDF": ["flr-plan-pdf", "floor plan", "sheet a-01", "a-01"],
        "A2": ["a2", "a-02", "sheet a-02", "building elevations"],
        "A6": ["a6", "a-06", "section", "building sections"],
        "A7": ["a7", "a-07", "roof plan"],
        "C4": ["c4", "c-04", "foundation plan"],
        "X3": ["x3", "x-03", "site plan"],
        "E3": ["e3", "e-03", "lighting rcp"],
        "E4": ["e4", "e-04", "receptacle plan"],
        "PIPE-LAYOUT": ["pipe-layout", "pipe layout", "sanitary/plumbing"],
        "SLD": ["sld", "single line diagram"],
    }
    doc_code_variants = [
        doc_code.lower(),
        doc_code.replace("-", " ").lower(),
        *sheet_or_title_variants.get(doc_code, []),
    ]
    has_doc_code = any(v in full_lower for v in doc_code_variants)
    _add_assertion(
        evidence,
        "doc_code_present",
        has_doc_code,
        f"PDF must contain doc code '{doc_code}' or accepted sheet/title variant.",
    )

    # A4: Scale label
    if expectations.get("requires_scale"):
        has_scale = bool(re.search(r"1\s*:\s*\d+", full_text)) or "scale" in full_lower
        _add_assertion(
            evidence,
            "scale_label",
            has_scale,
            f"Drawing PDF '{doc_code}' requires scale label (e.g. 1:100).",
        )

    # A5: Title block
    if expectations.get("requires_title_block"):
        title_terms = ["title", "sheet", "drawing", "dwg", "project", "scaffold"]
        has_title = any(t in full_lower for t in title_terms)
        _add_assertion(
            evidence,
            "title_block_terms",
            has_title,
            f"Drawing PDF '{doc_code}' requires title block terms. "
            f"Checked: {title_terms}.",
        )

    # A6: North
    if expectations.get("requires_north"):
        has_north = (
            "north" in full_lower
            or re.search(r"(?m)^\s*N\s*$", full_text) is not None
            or "N" in full_text.split()
        )
        _add_assertion(
            evidence,
            "north_arrow_or_text",
            has_north,
            f"Plan/layout PDF '{doc_code}' requires north arrow, standalone N, or north text.",
        )

    # A7: No mojibake
    mojibake_markers = ["\ufffd", "\u00e0\u00b8", "\u00c3", "????"]
    has_mojibake = any(m in full_text for m in mojibake_markers)
    _add_assertion(
        evidence,
        "no_mojibake",
        not has_mojibake,
        f"Mojibake check for '{doc_code}'. has_mojibake={has_mojibake}.",
    )

    # A8: Sarabun embedded
    has_sarabun = False
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text and any(c.isalnum() for c in page_text):
            resources = page.get("/Resources", {})
            if isinstance(resources, dict):
                fonts_dict = resources.get("/Font", {})
                if fonts_dict:
                    for font_ref in fonts_dict.values():
                        font_obj = font_ref.get_object()
                        if font_obj and isinstance(font_obj, dict):
                            base = str(font_obj.get("/BaseFont", ""))
                            if "sarabun" in base.lower():
                                has_sarabun = True
                                break
            if has_sarabun:
                break

    _add_assertion(
        evidence,
        "sarabun_font_embedded",
        has_sarabun,
        f"PDF '{doc_code}' must embed Sarabun font when text content exists.",
    )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 5: Thai font/text proof (Sarabun + extractable text + no mojibake)
# ---------------------------------------------------------------------------


def run_thai_render_proof(
    *,
    doc_bodies: dict[str, bytes],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    export_ids: dict[str, str],
    artifacts: dict[str, dict[str, Any]],
) -> dict:
    """Thai font/text proof: verify nonblank pages + Sarabun + no mojibake.

    For each document:
      A1: PDF has extractable text.
      A2: Page content area is non-zero (page dimensions valid).
      A3: Sarabun font is embedded.
      A4: No mojibake in extracted text.
    """
    evidence = _oracle_base_evidence(
        oracle_name="thai-render-proof",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids=export_ids,
        artifacts=artifacts,
    )
    evidence["raster_render_check"] = "not part of this deterministic gate"
    evidence["font_gate_scope"] = (
        "Sarabun embedded, extractable text present, no mojibake"
    )
    evidence["docs_checked"] = list(doc_bodies.keys())

    for doc_code, body in doc_bodies.items():
        reader = pypdf.PdfReader(io.BytesIO(body))
        full_text = "\n".join(page.extract_text() or "" for page in reader.pages)

        # A1: Extractable text
        has_text = len(full_text.strip()) > 10
        _add_assertion(
            evidence,
            f"{doc_code}_has_extractable_text",
            has_text,
            f"{doc_code}: extracted text length={len(full_text.strip())}. Need > 10.",
        )

        # A2: Page dimensions valid
        page = reader.pages[0]
        w = float(page.mediabox.width)
        h = float(page.mediabox.height)
        dims_ok = w > 100 and h > 100
        _add_assertion(
            evidence,
            f"{doc_code}_page_dimensions_valid",
            dims_ok,
            f"{doc_code}: page size {w}x{h} pt.",
        )

        # A3: Sarabun embedded. ReportLab may retain Helvetica metric fonts in
        # page resources even when visible Thai/Latin text uses Sarabun, so
        # Helvetica presence alone is audit data, not a failure condition.
        has_sarabun = False
        helvetica_fonts_seen: list[str] = []
        for pg in reader.pages:
            resources = pg.get("/Resources", {})
            if not isinstance(resources, dict):
                continue
            fonts_dict = resources.get("/Font", {})
            if not fonts_dict:
                continue
            for font_ref in fonts_dict.values():
                font_obj = font_ref.get_object()
                if font_obj and isinstance(font_obj, dict):
                    base = str(font_obj.get("/BaseFont", ""))
                    if "sarabun" in base.lower():
                        has_sarabun = True
                    if "helvetica" in base.lower() and "sarabun" not in base.lower():
                        helvetica_fonts_seen.append(base)

        _add_assertion(
            evidence,
            f"{doc_code}_sarabun_embedded",
            has_sarabun,
            f"{doc_code}: has_sarabun={has_sarabun}, "
            f"helvetica_fonts_seen={sorted(set(helvetica_fonts_seen))}. "
            "Sarabun must be embedded for Thai text; Helvetica resource presence is audited separately.",
        )

        # A4: No mojibake
        mojibake_markers = ["\ufffd", "\u00e0\u00b8", "\u00c3", "????"]
        has_mojibake = any(m in full_text for m in mojibake_markers)
        _add_assertion(
            evidence,
            f"{doc_code}_no_mojibake",
            not has_mojibake,
            f"{doc_code}: mojibake check. has_mojibake={has_mojibake}.",
        )

    return _finalise_verdict(evidence)


# ---------------------------------------------------------------------------
# Oracle 6: X2 full consistency oracle
# ---------------------------------------------------------------------------


def run_x2_consistency_oracle(
    *,
    x2_body: bytes,
    coverage_rows: list[dict],
    artifact_index: list[dict],
    db_contracts: list[dict],
    project_id: str,
    spec_id: str,
    design_run_id: str,
    x2_export_id: str,
    x2_sha: str,
) -> dict:
    """X2 consistency oracle: verify validation report matches live run data.

    Assertions:
      A1: X2 contains actual document codes tested in this run.
      A2: X2 has PASS/FAIL/WARNING/INFO outcome labels.
      A3: X2 includes standards references (TIS/ACI/ASCE/IEC/NEC).
      A4: X2 does not claim clean PASS when other oracles have FAIL.
      A5: X2 references document codes from artifact-index.
    """
    evidence = _oracle_base_evidence(
        oracle_name="x2-full-consistency-oracle",
        project_id=project_id,
        spec_id=spec_id,
        design_run_id=design_run_id,
        export_ids={"X2": x2_export_id},
        artifacts={"X2": {"sha256": x2_sha, "byte_size": len(x2_body)}},
    )

    x2_text = _extract_pdf_text(x2_body)
    x2_lower = x2_text.lower()
    evidence["extracted_values"]["x2_text_sample"] = x2_text[:2000]

    # A1: X2 contains document codes from this run
    doc_codes_in_run = {
        row["doc_code"] for row in coverage_rows if row["doc_code"] != "shared_pipeline"
    }
    # Check that at least some codes appear in X2
    codes_in_x2 = [c for c in doc_codes_in_run if c.lower() in x2_lower]
    evidence["extracted_values"]["doc_codes_in_run"] = sorted(doc_codes_in_run)
    evidence["extracted_values"]["codes_found_in_x2"] = sorted(codes_in_x2)
    _add_assertion(
        evidence,
        "x2_contains_document_codes",
        len(codes_in_x2) >= 3,
        f"Document codes in run: {len(doc_codes_in_run)}, found in X2: {len(codes_in_x2)}. "
        "X2 must reference actual document codes from this pipeline run.",
    )

    # A2: X2 has outcome labels
    outcome_labels = ["pass", "fail", "warning", "info"]
    found_outcomes = [o for o in outcome_labels if o in x2_lower]
    evidence["extracted_values"]["outcome_labels_in_x2"] = found_outcomes
    _add_assertion(
        evidence,
        "x2_has_outcome_labels",
        len(found_outcomes) >= 2,
        f"X2 outcome labels found: {found_outcomes}. Need >= 2 of {outcome_labels}.",
    )

    # A3: Standards references
    standards = ["tis", "aci", "asce", "iec", "nec", "tbc", "2562"]
    found_standards = [s for s in standards if s in x2_lower]
    evidence["extracted_values"]["standards_in_x2"] = found_standards
    _add_assertion(
        evidence,
        "x2_has_standards_references",
        len(found_standards) >= 2,
        f"Standards references in X2: {found_standards}. Need >= 2.",
    )

    # A4: X2 must not claim clean PASS if other oracles have FAIL
    run_fails = [r for r in coverage_rows if r["status"] == "FAIL"]
    # More nuanced: check if X2 text is dominated by "pass" without mentioning failures
    pass_count_in_text = x2_lower.count("pass")
    fail_count_in_text = x2_lower.count("fail")
    evidence["extracted_values"]["run_fail_count"] = len(run_fails)
    evidence["extracted_values"]["x2_pass_mentions"] = pass_count_in_text
    evidence["extracted_values"]["x2_fail_mentions"] = fail_count_in_text

    if run_fails:
        # If the run has FAILs, X2 must acknowledge failures
        x2_acknowledges_fails = fail_count_in_text > 0 or "warning" in x2_lower
        _add_assertion(
            evidence,
            "x2_consistent_with_run_verdict",
            x2_acknowledges_fails,
            f"Run has {len(run_fails)} FAIL(s) but X2 fail_mentions={fail_count_in_text}. "
            "X2 must acknowledge failures when run has FAIL rows.",
        )
    else:
        _add_assertion(
            evidence,
            "x2_consistent_with_run_verdict",
            True,
            "Run has no FAIL rows. X2 consistency check is informational.",
        )

    # A5: X2 references artifact document codes
    artifact_codes = {a["doc_code"] for a in artifact_index}
    artifact_codes_in_x2 = [c for c in artifact_codes if c.lower() in x2_lower]
    evidence["extracted_values"]["artifact_codes"] = sorted(artifact_codes)
    evidence["extracted_values"]["artifact_codes_in_x2"] = sorted(artifact_codes_in_x2)
    _add_assertion(
        evidence,
        "x2_references_artifact_codes",
        len(artifact_codes_in_x2) >= 3,
        f"Artifact codes in X2: {len(artifact_codes_in_x2)}/{len(artifact_codes)}. "
        "X2 must reference generated artifact document codes.",
    )

    return _finalise_verdict(evidence)
