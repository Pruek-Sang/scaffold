"""Rendered-sheet drafting gate for the Phase 28I CAD package.

The semantic and truth gates inspect DXF structure and source-linked values.
This module intentionally consumes a second evidence source: PNG pages rendered
from the delivered DXF by AutoCAD.  It never trusts a generator-declared score.
"""

from __future__ import annotations

import io
import math
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence, cast

import ezdxf
import fitz
import numpy as np
from ezdxf import bbox, disassemble
from ezdxf.entities import Attrib

from app.services.generators.cad_truth_gate import (
    MINIMUM_DRAFTING_SCORE,
    CadDraftingSheetResult,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    get_electrical_symbol,
)


SCHEMA = "scaffold.cad_rendered_drafting_gate/1"
REQUIRED_CATEGORIES = (
    "composition",
    "readability",
    "drafting_conventions",
    "render_integrity",
    "editability",
)
_FORBIDDEN_PROXY_ENTITY_TYPES = {
    "DWFUNDERLAY",
    "IMAGE",
    "OLEFRAME",
    "PDFUNDERLAY",
    "UNDERLAY",
}
_TEXT_ENTITY_TYPES = {"ATTRIB", "MTEXT", "TEXT"}
_GEOMETRY_ENTITY_TYPES = {
    "ARC",
    "CIRCLE",
    "DIMENSION",
    "HATCH",
    "INSERT",
    "LINE",
    "LWPOLYLINE",
    "POLYLINE",
    "SOLID",
}


@dataclass(frozen=True)
class RenderedSheetMetrics:
    width_px: int
    height_px: int
    nonwhite_ratio: float
    content_nonwhite_ratio: float
    content_bbox_ratio: float
    edge_ink_ratio: float
    mean_ink_contrast: float
    dark_ink_share: float
    text_count: int
    paper_domain_text_count: int
    colliding_text_count: int
    collision_pair_count: int
    collision_examples: tuple[str, ...]
    room_label_grid_clearance_violation_count: int
    room_label_grid_clearance_examples: tuple[str, ...]
    room_label_callout_clearance_violation_count: int
    room_label_callout_clearance_examples: tuple[str, ...]
    room_label_wall_clearance_violation_count: int
    room_label_wall_clearance_examples: tuple[str, ...]
    room_label_source_mismatch_count: int
    room_label_source_mismatch_examples: tuple[str, ...]
    room_label_fixture_overlap_count: int
    room_label_fixture_overlap_examples: tuple[str, ...]
    room_label_route_overlap_count: int
    room_label_route_overlap_examples: tuple[str, ...]
    room_label_dimension_overlap_count: int
    room_label_dimension_overlap_examples: tuple[str, ...]
    paper_callout_text_collision_count: int
    paper_callout_text_collision_examples: tuple[str, ...]
    paper_annotation_viewport_overlap_count: int
    paper_annotation_viewport_overlap_examples: tuple[str, ...]
    leader_count: int
    leader_intersection_count: int
    leader_intersection_examples: tuple[str, ...]
    leader_overlap_count: int
    leader_overlap_examples: tuple[str, ...]
    sld_symbol_count: int
    sld_connection_count: int
    sld_missing_label_count: int
    sld_empty_symbol_definition_count: int
    sld_disconnected_connection_count: int
    sld_tight_branch_spacing_count: int
    small_text_count: int
    unreadable_text_rotation_count: int
    unreadable_text_rotation_examples: tuple[str, ...]
    text_zone_overflow_count: int
    missing_text_contract_count: int
    truncated_schedule_cell_count: int
    viewport_clipped_entity_count: int
    viewport_clipped_entity_examples: tuple[str, ...]
    intentional_detail_crop_entity_count: int
    viewport_outside_printable_area_count: int
    paper_clipped_entity_count: int
    paper_clipped_entity_examples: tuple[str, ...]
    editable_entity_count: int
    forbidden_proxy_count: int


def rendered_image_key(file_name: str, sheet_id: str) -> str:
    return f"{file_name}:{sheet_id}"


def _xdata_mapping(entity: Any) -> dict[str, str]:
    try:
        values = [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
    except (ezdxf.DXFValueError, AttributeError):
        return {}
    result: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            continue
        key, raw = value.split("=", 1)
        result[key] = raw
    return result


def _xdata_values(entity: Any) -> tuple[str, ...]:
    try:
        return tuple(str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD))
    except (ezdxf.DXFValueError, AttributeError):
        return ()


def _entity_text(entity: Any) -> str:
    return str(entity.dxf.get("text", "")).replace("\\P", "\n")


def _text_exceeds_declared_zone(entity: Any, mapping: Mapping[str, str]) -> bool:
    try:
        zone_width = float(mapping["text_zone_width_mm"])
        zone_height = float(mapping["text_zone_height_mm"])
    except (KeyError, TypeError, ValueError):
        return True
    char_height = float(
        entity.dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height", 0.0)
    )
    lines = _entity_text(entity).splitlines() or [""]
    glyph_width = char_height * 0.62
    declared_mtext_width = (
        float(entity.dxf.get("width", 0.0)) if entity.dxftype() == "MTEXT" else 0.0
    )
    wrap_width = declared_mtext_width if declared_mtext_width > 0 else zone_width
    estimated_width = min(
        max((len(line) for line in lines), default=0) * glyph_width,
        wrap_width,
    )
    wrapped_line_count = sum(
        max(1, math.ceil(len(line) * glyph_width / max(wrap_width, 1.0)))
        for line in lines
    )
    estimated_height = wrapped_line_count * char_height * 1.5
    return estimated_width > zone_width or estimated_height > zone_height


def _read_document(content: bytes) -> Any:
    return ezdxf.read(io.StringIO(content.decode("utf-8", errors="strict")))


def _decode_png(content: bytes) -> np.ndarray[Any, np.dtype[np.uint8]]:
    pixmap = fitz.Pixmap(content)
    channels = int(pixmap.n)
    if channels < 3:
        raise ValueError("Rendered CAD evidence must contain RGB pixels")
    pixels = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height,
        pixmap.width,
        channels,
    )
    return cast(np.ndarray[Any, np.dtype[np.uint8]], pixels[:, :, :3])


def _pixel_metrics(content: bytes) -> dict[str, float | int]:
    pixels = _decode_png(content)
    height, width, _channels = pixels.shape
    luminance = (
        pixels[:, :, 0].astype(np.float32) * 0.2126
        + pixels[:, :, 1].astype(np.float32) * 0.7152
        + pixels[:, :, 2].astype(np.float32) * 0.0722
    )
    ink = luminance < 247.0
    dark = luminance < 180.0
    nonwhite_ratio = float(np.mean(ink))
    content_height = max(int(height * 0.82), 1)
    content_ink = ink[:content_height, :]
    content_nonwhite_ratio = float(np.mean(content_ink))
    occupied = np.argwhere(content_ink)
    if occupied.size:
        y_min, x_min = occupied.min(axis=0)
        y_max, x_max = occupied.max(axis=0)
        content_bbox_ratio = float(
            ((y_max - y_min + 1) * (x_max - x_min + 1))
            / (content_height * width)
        )
    else:
        content_bbox_ratio = 0.0
    edge = max(2, min(width, height) // 250)
    edge_mask = np.zeros_like(ink)
    edge_mask[:edge, :] = True
    edge_mask[-edge:, :] = True
    edge_mask[:, :edge] = True
    edge_mask[:, -edge:] = True
    edge_ink_ratio = float(np.mean(ink[edge_mask]))
    if np.any(ink):
        mean_ink_contrast = float(np.mean(255.0 - luminance[ink]))
        dark_ink_share = float(np.sum(dark & ink) / np.sum(ink))
    else:
        mean_ink_contrast = 0.0
        dark_ink_share = 0.0
    return {
        "width_px": int(width),
        "height_px": int(height),
        "nonwhite_ratio": round(nonwhite_ratio, 6),
        "content_nonwhite_ratio": round(content_nonwhite_ratio, 6),
        "content_bbox_ratio": round(content_bbox_ratio, 6),
        "edge_ink_ratio": round(edge_ink_ratio, 6),
        "mean_ink_contrast": round(mean_ink_contrast, 3),
        "dark_ink_share": round(dark_ink_share, 6),
    }


def _entity_bounds(entity: Any) -> tuple[float, float, float, float] | None:
    try:
        extents = bbox.extents([entity], fast=False)
    except (ezdxf.DXFError, AttributeError, TypeError, ValueError):
        return None
    if not extents.has_data:
        return None
    values = (
        float(extents.extmin.x),
        float(extents.extmin.y),
        float(extents.extmax.x),
        float(extents.extmax.y),
    )
    if not all(math.isfinite(value) for value in values):
        return None
    # Axis-aligned LINE entities have zero width or height, not missing
    # geometry. They still need clipping checks; text overlap handles area.
    return values


def _overlap_ratio(
    left: tuple[float, float, float, float],
    right: tuple[float, float, float, float],
) -> float:
    width = max(0.0, min(left[2], right[2]) - max(left[0], right[0]))
    height = max(0.0, min(left[3], right[3]) - max(left[1], right[1]))
    intersection = width * height
    if intersection <= 0.0:
        return 0.0
    left_area = (left[2] - left[0]) * (left[3] - left[1])
    right_area = (right[2] - right[0]) * (right[3] - right[1])
    return intersection / max(min(left_area, right_area), 1.0)


def _scale_denominator(sheet: Mapping[str, Any]) -> float:
    raw = str(sheet.get("viewport_scale") or "1:100")
    try:
        return max(float(raw.split(":", 1)[1]), 1.0)
    except (IndexError, ValueError):
        return 100.0


def _active_viewport(layout: Any) -> Any | None:
    return next(
        (
            viewport
            for viewport in layout.query("VIEWPORT")
            if int(viewport.dxf.get("id", 0)) > 1
            and int(viewport.dxf.get("status", 0)) > 0
        ),
        None,
    )


def _paper_to_model(viewport: Any, point: tuple[float, float]) -> tuple[float, float]:
    paper_center = viewport.dxf.center
    model_center = viewport.dxf.view_center_point
    scale = float(viewport.dxf.view_height) / max(float(viewport.dxf.height), 1.0)
    twist = float(viewport.dxf.get("view_twist_angle", 0.0))
    x = (point[0] - float(paper_center.x)) * scale
    y = (point[1] - float(paper_center.y)) * scale
    return (
        float(model_center.x) + x * math.cos(twist) - y * math.sin(twist),
        float(model_center.y) + x * math.sin(twist) + y * math.cos(twist),
    )


def _entity_outside_viewport(
    bounds: tuple[float, float, float, float],
    viewport: Any,
    *,
    tolerance: float = 1.0,
) -> bool:
    """Check model bounds in the viewport coordinate system.

    A Paper Space viewport may be twisted. Comparing an axis-aligned WCS box
    with an axis-aligned view box then creates false clipping failures for a
    valid 90 degree plan. Project all four entity corners around the viewport
    center before applying the printable tolerance.
    """

    center = viewport.dxf.view_center_point
    view_height = float(viewport.dxf.view_height)
    paper_height = max(float(viewport.dxf.height), 1.0)
    view_width = view_height * float(viewport.dxf.width) / paper_height
    twist = float(viewport.dxf.get("view_twist_angle", 0.0))
    cosine = math.cos(twist)
    sine = math.sin(twist)
    projected = []
    for x_value, y_value in (
        (bounds[0], bounds[1]),
        (bounds[0], bounds[3]),
        (bounds[2], bounds[1]),
        (bounds[2], bounds[3]),
    ):
        dx = x_value - float(center.x)
        dy = y_value - float(center.y)
        projected.append((dx * cosine + dy * sine, -dx * sine + dy * cosine))
    min_x = min(point[0] for point in projected)
    max_x = max(point[0] for point in projected)
    min_y = min(point[1] for point in projected)
    max_y = max(point[1] for point in projected)
    return _bounds_outside(
        (min_x, min_y, max_x, max_y),
        (-view_width / 2.0, -view_height / 2.0, view_width / 2.0, view_height / 2.0),
        tolerance=tolerance,
    )


def _visible_viewport_entities(document: Any, viewport: Any | None) -> list[Any]:
    """Return plotted model entities that a human can see on this sheet.

    Detail sheets intentionally reuse source-linked floor-plan context whose
    XDATA keeps the originating plan sheet ID. Readability must therefore
    follow viewport visibility, layer state, and geometry instead of treating
    ``cad_sheet_id`` as a rendering filter.
    """

    if viewport is None:
        return []
    frozen_layers = {str(name).casefold() for name in viewport.frozen_layers}
    visible: list[Any] = []
    for entity in document.modelspace():
        if entity.dxf.get("invisible", 0):
            continue
        layer_name = str(entity.dxf.get("layer", ""))
        if layer_name.casefold() in frozen_layers:
            continue
        layer = document.layers.get(layer_name)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
            continue
        bounds = _entity_bounds(entity)
        if bounds is None or _entity_outside_viewport(bounds, viewport):
            continue
        visible.append(entity)
    return visible


def _source_crop_bounds(
    *,
    sheet: Mapping[str, Any],
    viewport: Any | None,
    entities: Sequence[Any],
) -> tuple[float, float, float, float] | None:
    """Return a source-proven crop scope that a rendered sheet may use.

    The semantic truth gate performs the authoritative full proof.  This
    independent rendered gate repeats the minimum evidence so a DXF cannot
    simply tag any clipped viewport as a detail and obtain a readability pass.
    """

    crop_mode = str(sheet.get("viewport_crop_mode") or "")
    expected_source_kind = {
        "source_wet_room": "room_boundary",
        "source_plan_zone": "plan_zone",
    }.get(crop_mode)
    if viewport is None or expected_source_kind is None:
        return None
    metadata = _xdata_mapping(viewport)
    source_id = str(metadata.get("viewport_crop_source_id") or "")
    raw_bounds = str(metadata.get("viewport_crop_bounds_mm") or "")
    try:
        bounds = tuple(float(value) for value in raw_bounds.split(","))
    except ValueError:
        return None
    if (
        metadata.get("viewport_crop_mode") != crop_mode
        or metadata.get("viewport_crop_source_kind") != expected_source_kind
        or not source_id
        or len(bounds) != 4
        or bounds[0] >= bounds[2]
        or bounds[1] >= bounds[3]
        or _entity_outside_viewport(bounds, viewport)
    ):
        return None
    has_room_boundary = any(
        entity.dxftype() == "LWPOLYLINE"
        and _xdata_mapping(entity).get("source_layer") == "A-ROOM"
        and (
            crop_mode == "source_plan_zone"
            or _xdata_mapping(entity).get("room_id") == source_id
        )
        for entity in entities
    )
    has_sanitary_fixture = any(
        bool(_xdata_mapping(entity).get("fixture_id"))
        and _xdata_mapping(entity).get("room_id") == source_id
        and str(entity.dxf.get("layer", "")).startswith("P-FIXT")
        for entity in entities
    )
    if crop_mode == "source_wet_room":
        return bounds if has_room_boundary and has_sanitary_fixture else None

    contract_bounds = sheet.get("viewport_crop_bounds_mm")
    raw_source_bounds = str(metadata.get("viewport_crop_source_bounds_mm") or "")
    try:
        source_bounds = tuple(float(value) for value in raw_source_bounds.split(","))
    except ValueError:
        return None
    source_bounds_match = (
        isinstance(contract_bounds, (list, tuple))
        and len(contract_bounds) == 4
        and len(source_bounds) == 4
        and all(
            abs(float(expected) - actual) <= 1.0
            for expected, actual in zip(contract_bounds, source_bounds, strict=True)
        )
    )
    return bounds if has_room_boundary and source_bounds_match else None


def _bounds_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return not (
        first[2] < second[0]
        or first[0] > second[2]
        or first[3] < second[1]
        or first[1] > second[3]
    )


def _paper_callout_text_collisions(layout: Any) -> tuple[int, tuple[str, ...]]:
    """Detect collisions in Paper Space annotation rails, not just model text."""

    labels = [
        entity
        for entity in layout
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata_mapping(entity).get("callout_placement") == "paper_space_rail"
        and _xdata_mapping(entity).get("display_id")
    ]
    bounded_labels = [
        (entity, bounds, _xdata_mapping(entity))
        for entity in labels
        if (bounds := _entity_bounds(entity)) is not None
    ]
    collisions: list[str] = []
    for index, (left_entity, left_bounds, left_data) in enumerate(bounded_labels):
        for right_entity, right_bounds, right_data in bounded_labels[index + 1 :]:
            # A human-readable fixture name and its secondary reference code
            # are a single two-line callout. They may share a vertical label
            # block but must never suppress a collision with another source.
            if (
                (
                    left_data.get("fixture_id")
                    and left_data.get("fixture_id") == right_data.get("fixture_id")
                )
                or (
                    left_data.get("room_label") == "true"
                    and left_data.get("room_id")
                    and left_data.get("room_id") == right_data.get("room_id")
                )
            ) and (
                left_data.get("callout_label_role")
                and right_data.get("callout_label_role")
            ):
                continue
            # A printed 1 mm gap is technically non-overlapping but makes two
            # adjacent two-line callouts read as one. Require 2 mm clear space
            # between different source labels on the paper sheet.
            expanded_left = (
                left_bounds[0] - 1.0,
                left_bounds[1] - 1.0,
                left_bounds[2] + 1.0,
                left_bounds[3] + 1.0,
            )
            expanded_right = (
                right_bounds[0] - 1.0,
                right_bounds[1] - 1.0,
                right_bounds[2] + 1.0,
                right_bounds[3] + 1.0,
            )
            if _overlap_ratio(expanded_left, expanded_right) <= 0.02:
                continue
            collisions.append(
                f"{_entity_text(left_entity)[:40]} / {_entity_text(right_entity)[:40]}"
            )
    return len(collisions), tuple(collisions[:12])


def _paper_domain_text_count(layout: Any) -> int:
    """Count only source-backed domain labels outside the model viewport."""

    return sum(
        entity.dxftype() in _TEXT_ENTITY_TYPES
        and _xdata_mapping(entity).get("callout_placement") == "paper_space_rail"
        and bool(
            _xdata_mapping(entity).get("fixture_id")
            or _xdata_mapping(entity).get("route_id")
        )
        and bool(_xdata_mapping(entity).get("display_id"))
        for entity in layout
    )


def _paper_annotation_viewport_overlaps(
    layout: Any,
    viewport: Any | None,
) -> tuple[int, tuple[str, ...]]:
    """Reject sanitary keys or route notes drawn over model-space content."""

    if viewport is None:
        return 0, ()
    center = viewport.dxf.center
    viewport_bounds = (
        float(center.x) - float(viewport.dxf.width) / 2.0,
        float(center.y) - float(viewport.dxf.height) / 2.0,
        float(center.x) + float(viewport.dxf.width) / 2.0,
        float(center.y) + float(viewport.dxf.height) / 2.0,
    )
    annotation_markers = {
        "SANITARY_FIXTURE_LEGEND",
        "SANITARY_PIPE_LEGEND",
        "SANITARY_PLAN_ROUTE_REFERENCE",
        "SANITARY_DETAIL_ROUTE_REFERENCE",
    }
    overlaps: list[str] = []
    for entity in layout:
        if entity.dxftype() not in _TEXT_ENTITY_TYPES:
            continue
        if not annotation_markers.intersection(_xdata_values(entity)):
            continue
        bounds = _entity_bounds(entity)
        if bounds is None or not _bounds_overlap(bounds, viewport_bounds):
            continue
        overlaps.append(_entity_text(entity)[:80])
    return len(overlaps), tuple(overlaps[:12])


def _paper_content_clipping(layout: Any) -> tuple[int, tuple[str, ...]]:
    """Inspect plotted primitives, including block text, in printable coordinates."""

    origin_x = float(layout.dxf.left_margin) + float(layout.dxf.plot_origin_x_offset)
    origin_y = float(layout.dxf.bottom_margin) + float(layout.dxf.plot_origin_y_offset)
    printable = (
        float(layout.dxf.left_margin), float(layout.dxf.bottom_margin),
        float(layout.dxf.paper_width) - float(layout.dxf.right_margin),
        float(layout.dxf.paper_height) - float(layout.dxf.top_margin),
    )
    clipped: list[str] = []
    for entity in disassemble.recursive_decompose(
        entity for entity in layout
        if entity.dxftype() != "VIEWPORT" and not entity.dxf.get("invisible", 0)
    ):
        if (
            entity.dxftype() not in _GEOMETRY_ENTITY_TYPES | _TEXT_ENTITY_TYPES
            or entity.dxf.get("invisible", 0)
            or (isinstance(entity, Attrib) and entity.is_invisible)
        ):
            continue
        layer = layout.doc.layers.get(entity.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
            continue
        bounds = _entity_bounds(entity)
        if bounds is None:
            continue
        physical_bounds = (
            bounds[0] + origin_x, bounds[1] + origin_y,
            bounds[2] + origin_x, bounds[3] + origin_y,
        )
        if _bounds_outside(physical_bounds, printable, tolerance=0.1):
            label = _entity_text(entity)[:60] if entity.dxftype() in _TEXT_ENTITY_TYPES else ""
            clipped.append(f"{entity.dxftype()} {label} {physical_bounds}")
    return len(clipped), tuple(clipped[:12])


def _bounds_outside(
    inner: tuple[float, float, float, float],
    outer: tuple[float, float, float, float],
    *,
    tolerance: float = 1.0,
) -> bool:
    return (
        inner[0] < outer[0] - tolerance
        or inner[1] < outer[1] - tolerance
        or inner[2] > outer[2] + tolerance
        or inner[3] > outer[3] + tolerance
    )


def _segment_intersects_expanded_bounds(
    segment: tuple[tuple[float, float], tuple[float, float]],
    bounds: tuple[float, float, float, float],
    clearance: float,
) -> bool:
    """Return whether a segment enters a text box plus plotting clearance."""

    start, end = segment
    x_min = bounds[0] - clearance
    y_min = bounds[1] - clearance
    x_max = bounds[2] + clearance
    y_max = bounds[3] + clearance
    x1, y1 = float(start[0]), float(start[1])
    dx = float(end[0]) - x1
    dy = float(end[1]) - y1
    lower = 0.0
    upper = 1.0
    for direction, distance in (
        (-dx, x1 - x_min),
        (dx, x_max - x1),
        (-dy, y1 - y_min),
        (dy, y_max - y1),
    ):
        if abs(direction) <= 1e-9:
            if distance < 0.0:
                return False
            continue
        ratio = distance / direction
        if direction < 0.0:
            lower = max(lower, ratio)
        else:
            upper = min(upper, ratio)
        if lower > upper:
            return False
    return True


def _line_intersects_expanded_bounds(
    entity: Any,
    bounds: tuple[float, float, float, float],
    clearance: float,
) -> bool:
    if entity.dxftype() != "LINE":
        return False
    start = entity.dxf.start
    end = entity.dxf.end
    return _segment_intersects_expanded_bounds(
        ((float(start.x), float(start.y)), (float(end.x), float(end.y))),
        bounds,
        clearance,
    )


def _polyline_segments(
    entity: Any,
) -> tuple[tuple[tuple[float, float], tuple[float, float]], ...]:
    if entity.dxftype() != "LWPOLYLINE":
        return ()
    points = [
        (float(point[0]), float(point[1]))
        for point in entity.get_points("xy")
    ]
    return tuple(
        (start, end)
        for start, end in zip(points, points[1:], strict=False)
        if math.dist(start, end) > 1.0
    )


def _proper_segment_intersection(
    left: tuple[tuple[float, float], tuple[float, float]],
    right: tuple[tuple[float, float], tuple[float, float]],
    *,
    tolerance: float = 1.0,
) -> bool:
    """Detect an interior crossing while allowing shared callout endpoints."""

    if any(
        math.dist(left_point, right_point) <= tolerance
        for left_point in left
        for right_point in right
    ):
        return False

    def cross(
        first: tuple[float, float],
        second: tuple[float, float],
        third: tuple[float, float],
    ) -> float:
        return (second[0] - first[0]) * (third[1] - first[1]) - (
            second[1] - first[1]
        ) * (third[0] - first[0])

    left_a, left_b = left
    right_a, right_b = right
    first = cross(left_a, left_b, right_a)
    second = cross(left_a, left_b, right_b)
    third = cross(right_a, right_b, left_a)
    fourth = cross(right_a, right_b, left_b)
    return (
        first * second < -(tolerance**2)
        and third * fourth < -(tolerance**2)
    )


def _collinear_segment_overlap_length(
    left: tuple[tuple[float, float], tuple[float, float]],
    right: tuple[tuple[float, float], tuple[float, float]],
    *,
    tolerance: float = 1.0,
) -> float:
    """Return interior collinear overlap length, excluding endpoint touches."""

    left_a, left_b = left
    right_a, right_b = right
    vector_x = left_b[0] - left_a[0]
    vector_y = left_b[1] - left_a[1]
    left_length = math.hypot(vector_x, vector_y)
    right_length = math.dist(right_a, right_b)
    if left_length <= tolerance or right_length <= tolerance:
        return 0.0

    unit_x = vector_x / left_length
    unit_y = vector_y / left_length
    right_vector_x = right_b[0] - right_a[0]
    right_vector_y = right_b[1] - right_a[1]
    parallel_offset = abs(
        unit_x * right_vector_y - unit_y * right_vector_x
    )
    if parallel_offset > tolerance:
        return 0.0

    line_offset = abs(
        unit_x * (right_a[1] - left_a[1])
        - unit_y * (right_a[0] - left_a[0])
    )
    if line_offset > tolerance:
        return 0.0

    right_projection_a = (
        (right_a[0] - left_a[0]) * unit_x
        + (right_a[1] - left_a[1]) * unit_y
    )
    right_projection_b = (
        (right_b[0] - left_a[0]) * unit_x
        + (right_b[1] - left_a[1]) * unit_y
    )
    overlap_start = max(0.0, min(right_projection_a, right_projection_b))
    overlap_end = min(
        left_length,
        max(right_projection_a, right_projection_b),
    )
    overlap_length = overlap_end - overlap_start
    return overlap_length if overlap_length > tolerance else 0.0


def _callout_intersections(
    entities: Sequence[Any],
) -> tuple[int, int, tuple[str, ...], int, tuple[str, ...]]:
    callouts: list[
        tuple[
            str,
            tuple[tuple[tuple[float, float], tuple[float, float]], ...],
            tuple[float, float],
        ]
    ] = []
    for entity in entities:
        markers = _xdata_values(entity)
        if not any(
            marker in {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}
            for marker in markers
        ):
            continue
        mapping = _xdata_mapping(entity)
        semantic_id = str(mapping.get("fixture_id") or mapping.get("route_id") or "")
        segments = _polyline_segments(entity)
        if segments:
            callouts.append((semantic_id, segments, segments[0][0]))

    intersections = 0
    intersection_examples: list[str] = []
    overlaps = 0
    overlap_examples: list[str] = []
    for left_index, (left_id, left_segments, left_source) in enumerate(callouts):
        for right_id, right_segments, right_source in callouts[left_index + 1 :]:
            if not any(
                _proper_segment_intersection(left_segment, right_segment)
                for left_segment in left_segments
                for right_segment in right_segments
            ):
                pass
            else:
                intersections += 1
                if len(intersection_examples) < 12:
                    intersection_examples.append(
                        f"{left_id or '?'} <> {right_id or '?'}"
                    )

            same_source = math.dist(left_source, right_source) <= 1.0
            overlap_length = 0.0
            for left_segment_index, left_segment in enumerate(left_segments):
                for right_segment_index, right_segment in enumerate(right_segments):
                    if (
                        same_source
                        and left_segment_index == 0
                        and right_segment_index == 0
                    ):
                        continue
                    overlap_length = max(
                        overlap_length,
                        _collinear_segment_overlap_length(
                            left_segment,
                            right_segment,
                        ),
                    )
            if overlap_length <= 0.0:
                continue
            overlaps += 1
            if len(overlap_examples) < 12:
                overlap_examples.append(
                    f"{left_id or '?'} <> {right_id or '?'} "
                    f"({overlap_length:.0f} mm)"
                )
    return (
        len(callouts),
        intersections,
        tuple(intersection_examples),
        overlaps,
        tuple(overlap_examples),
    )


def _sld_geometry_metrics(
    document: Any,
    entities: Sequence[Any],
    sheet: Mapping[str, Any],
) -> dict[str, int]:
    if sheet.get("model_kind") != "electrical_single_line_diagram":
        return {
            "sld_symbol_count": 0,
            "sld_connection_count": 0,
            "sld_missing_label_count": 0,
            "sld_empty_symbol_definition_count": 0,
            "sld_disconnected_connection_count": 0,
            "sld_tight_branch_spacing_count": 0,
        }

    symbols: dict[str, Any] = {}
    labels: set[str] = set()
    connections: list[Any] = []
    empty_definitions = 0
    branch_positions: list[tuple[float, float]] = []
    for entity in entities:
        values = _xdata_values(entity)
        mapping = _xdata_mapping(entity)
        if "E_SLD_LABEL" in values:
            labels.add(str(mapping.get("topology_device_id") or ""))
            continue
        if "E_SLD_CONNECTION" in values:
            connections.append(entity)
            continue
        if entity.dxftype() != "INSERT" or not any(
            value.startswith("E_SLD_") for value in values
        ):
            continue
        device_id = str(mapping.get("topology_device_id") or "")
        semantic_type = str(mapping.get("semantic_type") or "")
        if not device_id or not semantic_type:
            continue
        symbols[device_id] = entity
        try:
            block = document.blocks.get(str(entity.dxf.name))
        except ezdxf.DXFTableEntryError:
            empty_definitions += 1
        else:
            if not any(
                block_entity.dxftype() in _GEOMETRY_ENTITY_TYPES
                for block_entity in block
            ):
                empty_definitions += 1
        if semantic_type == "branch_breaker":
            insert = entity.dxf.insert
            branch_positions.append((float(insert.x), float(insert.y)))

    disconnected = 0
    for connection in connections:
        mapping = _xdata_mapping(connection)
        source = symbols.get(str(mapping.get("from_device_id") or ""))
        target = symbols.get(str(mapping.get("to_device_id") or ""))
        points = [
            (float(point[0]), float(point[1]))
            for point in connection.get_points("xy")
        ] if connection.dxftype() == "LWPOLYLINE" else []
        if source is None or target is None or len(points) < 2:
            disconnected += 1
            continue
        try:
            source_definition = get_electrical_symbol(
                str(_xdata_mapping(source).get("semantic_type") or "")
            )
            target_definition = get_electrical_symbol(
                str(_xdata_mapping(target).get("semantic_type") or "")
            )
            source_port = next(
                port
                for port in source_definition.ports
                if port.name == mapping.get("from_port")
            )
            target_port = next(
                port
                for port in target_definition.ports
                if port.name == mapping.get("to_port")
            )
        except (StopIteration, ValueError):
            disconnected += 1
            continue
        source_point = source.matrix44().transform(
            (
                source_port.x * DXF_SYMBOL_UNIT_MM,
                source_port.y * DXF_SYMBOL_UNIT_MM,
                0.0,
            )
        )
        target_point = target.matrix44().transform(
            (
                target_port.x * DXF_SYMBOL_UNIT_MM,
                target_port.y * DXF_SYMBOL_UNIT_MM,
                0.0,
            )
        )
        if (
            math.dist(points[0], (float(source_point.x), float(source_point.y))) > 1.0
            or math.dist(points[-1], (float(target_point.x), float(target_point.y))) > 1.0
        ):
            disconnected += 1

    denominator = _scale_denominator(sheet)
    tight_spacing = 0
    rows: dict[int, list[float]] = {}
    for x, y in branch_positions:
        rows.setdefault(round(y), []).append(x)
    for branch_x_positions in rows.values():
        sorted_x_positions = sorted(branch_x_positions)
        for left, right in zip(
            sorted_x_positions,
            sorted_x_positions[1:],
            strict=False,
        ):
            if (right - left) / denominator < 18.0:
                tight_spacing += 1

    return {
        "sld_symbol_count": len(symbols),
        "sld_connection_count": len(connections),
        "sld_missing_label_count": len(set(symbols) - labels),
        "sld_empty_symbol_definition_count": empty_definitions,
        "sld_disconnected_connection_count": disconnected,
        "sld_tight_branch_spacing_count": tight_spacing,
    }


def _model_metrics(
    document: Any,
    sheet: Mapping[str, Any],
) -> dict[str, Any]:
    sheet_id = str(sheet.get("sheet_id") or "")
    entities = [
        entity
        for entity in document.modelspace()
        if _xdata_mapping(entity).get("cad_sheet_id") == sheet_id
    ]
    text_rows: list[tuple[Any, tuple[float, float, float, float]]] = []
    denominator = _scale_denominator(sheet)
    small_text_count = 0
    unreadable_text_rotation_count = 0
    unreadable_text_rotation_examples: list[str] = []
    text_zone_overflow_count = 0
    missing_text_contract_count = 0
    truncated_schedule_cell_count = 0
    layout = document.layout(sheet_id)
    viewport = _active_viewport(layout)
    visible_entities = _visible_viewport_entities(document, viewport)
    detail_crop_bounds = _source_crop_bounds(
        sheet=sheet,
        viewport=viewport,
        entities=entities,
    )
    room_label_source_mismatch_examples: list[str] = []
    if sheet.get("model_kind") in {"sanitary_plan", "sanitary_plan_zone"}:
        source_rooms: dict[str, str] = {}
        for entity in visible_entities:
            if entity.dxftype() != "LWPOLYLINE" or "ROOM" not in _xdata_values(entity):
                continue
            data = _xdata_mapping(entity)
            if data.get("cad_sheet_id") != sheet_id or not data.get("room_id"):
                continue
            if sheet.get("model_kind") == "sanitary_plan_zone" and detail_crop_bounds:
                bounds = _entity_bounds(entity)
                if bounds is None:
                    continue
                center_x = (bounds[0] + bounds[2]) / 2.0
                center_y = (bounds[1] + bounds[3]) / 2.0
                if not (
                    detail_crop_bounds[0] <= center_x <= detail_crop_bounds[2]
                    and detail_crop_bounds[1] <= center_y <= detail_crop_bounds[3]
                ):
                    continue
            source_rooms[data["room_id"]] = data.get("name", "")
        paper_rooms = {
            data["room_id"]: _entity_text(entity)
            for entity in layout.query("TEXT")
            if "SANITARY_ROOM_CALLOUT" in _xdata_values(entity)
            and (data := _xdata_mapping(entity)).get("callout_label_role") == "name"
            and data.get("room_id")
        }
        room_label_source_mismatch_examples = [
            f"{room_id}: {paper_rooms.get(room_id)!r} != {name!r}"
            for room_id, name in sorted(source_rooms.items())
            if paper_rooms.get(room_id) != name
        ]
        room_label_source_mismatch_examples.extend(
            f"{room_id}: unexpected room label"
            for room_id in sorted(paper_rooms.keys() - source_rooms.keys())
        )
    room_label_source_mismatch_count = len(room_label_source_mismatch_examples)
    paper_domain_text_count = _paper_domain_text_count(layout)
    (
        paper_callout_text_collision_count,
        paper_callout_text_collision_examples,
    ) = _paper_callout_text_collisions(layout)
    (
        paper_annotation_viewport_overlap_count,
        paper_annotation_viewport_overlap_examples,
    ) = _paper_annotation_viewport_overlaps(layout, viewport)
    paper_clipped_entity_count, paper_clipped_entity_examples = _paper_content_clipping(layout)
    viewport_clipped_entity_count = 0
    viewport_clipped_entity_examples: list[str] = []
    intentional_detail_crop_entity_count = 0
    viewport_outside_printable_area_count = 0
    if viewport is not None:
        center = viewport.dxf.center
        origin_x = float(layout.dxf.left_margin) + float(layout.dxf.plot_origin_x_offset)
        origin_y = float(layout.dxf.bottom_margin) + float(layout.dxf.plot_origin_y_offset)
        viewport_paper_bounds = (
            float(center.x) - float(viewport.dxf.width) / 2.0 + origin_x,
            float(center.y) - float(viewport.dxf.height) / 2.0 + origin_y,
            float(center.x) + float(viewport.dxf.width) / 2.0 + origin_x,
            float(center.y) + float(viewport.dxf.height) / 2.0 + origin_y,
        )
        printable_bounds = (
            float(layout.dxf.left_margin),
            float(layout.dxf.bottom_margin),
            float(layout.dxf.paper_width) - float(layout.dxf.right_margin),
            float(layout.dxf.paper_height) - float(layout.dxf.top_margin),
        )
        if _bounds_outside(viewport_paper_bounds, printable_bounds, tolerance=0.1):
            viewport_outside_printable_area_count = 1
    for entity in entities:
        bounds = _entity_bounds(entity)
        if (
            bounds is not None
            and viewport is not None
            and _entity_outside_viewport(bounds, viewport)
        ):
            context_layer = _xdata_mapping(entity).get("source_layer", "")
            croppable_layers = {
                "A-ROOM",
                "A-WALL",
                "A-WALL-HATCH",
                "A-DOOR",
                "A-WIND",
                "S-PIPE",
                "S-VENT",
                "S-RISER",
            }
            if sheet.get("viewport_crop_mode") == "source_plan_zone":
                croppable_layers.update(
                    {"A-ROOM", "A-DOOR", "A-WIND", "A-DIMS", "A-GRID"}
                )
            croppable_context = context_layer in croppable_layers or context_layer.startswith(
                ("S-PIPE-", "P-PIPE-")
            )
            if detail_crop_bounds is not None and croppable_context and _bounds_overlap(
                bounds,
                detail_crop_bounds,
            ):
                intentional_detail_crop_entity_count += 1
            else:
                viewport_clipped_entity_count += 1
                if len(viewport_clipped_entity_examples) < 12:
                    mapping = _xdata_mapping(entity)
                    viewport_clipped_entity_examples.append(
                        " ".join(
                            value
                            for value in (
                                entity.dxftype(),
                                str(entity.dxf.get("layer", "")),
                                (
                                    f"source_layer={mapping.get('source_layer', '')}"
                                    if mapping.get("source_layer")
                                    else ""
                                ),
                                mapping.get("fixture_id", ""),
                                mapping.get("route_id", ""),
                                mapping.get("room_id", ""),
                                f"bounds={','.join(f'{value:.1f}' for value in bounds)}",
                            )
                            if value
                        )
                    )
    for entity in visible_entities:
        bounds = _entity_bounds(entity)
        if entity.dxftype() not in _TEXT_ENTITY_TYPES:
            continue
        if bounds is None:
            continue
        text_rows.append((entity, bounds))
        model_height = float(
            entity.dxf.get(
                "char_height" if entity.dxftype() == "MTEXT" else "height",
                0.0,
            )
        )
        paper_height_mm = model_height / denominator
        if paper_height_mm and paper_height_mm < 2.5:
            small_text_count += 1

    # Contract tampering remains a hard failure even when a changed entity is
    # outside the active viewport or placed on a frozen layer. Visibility is
    # relevant to collision/readability metrics, not to source truth.
    for entity in entities:
        if entity.dxftype() not in _TEXT_ENTITY_TYPES:
            continue
        rotation = float(entity.dxf.get("rotation", 0.0)) % 360.0
        if 95.0 < rotation < 275.0:
            unreadable_text_rotation_count += 1
            if len(unreadable_text_rotation_examples) < 12:
                unreadable_text_rotation_examples.append(
                    f"{_entity_text(entity)[:60]} ({rotation:g} deg)"
                )
        values = _xdata_values(entity)
        needs_contract = "SCHEDULE_CELL" in values or "E_SLD_LABEL" in values
        if needs_contract:
            mapping = _xdata_mapping(entity)
            if (
                "SCHEDULE_CELL" in values
                and mapping.get("display_truncated") == "true"
            ):
                truncated_schedule_cell_count += 1
            if mapping.get("cad_text_contract") != "true":
                missing_text_contract_count += 1
            elif _text_exceeds_declared_zone(entity, mapping):
                text_zone_overflow_count += 1

    colliding_indices: set[int] = set()
    collision_pair_count = 0
    collision_examples: list[str] = []
    for left_index, (_left_entity, left_bounds) in enumerate(text_rows):
        for right_index in range(left_index + 1, len(text_rows)):
            right_entity, right_bounds = text_rows[right_index]
            ratio = _overlap_ratio(left_bounds, right_bounds)
            if ratio < 0.12:
                continue
            collision_pair_count += 1
            colliding_indices.update((left_index, right_index))
            if len(collision_examples) < 12:
                left_text = str(
                    _left_entity.dxf.get(
                        "text" if _left_entity.dxftype() != "MTEXT" else "text",
                        "",
                    )
                ).replace("\\P", " / ")
                right_text = str(
                    right_entity.dxf.get(
                        "text" if right_entity.dxftype() != "MTEXT" else "text",
                        "",
                    )
                ).replace("\\P", " / ")
                collision_examples.append(
                    f"{left_text[:60]} <> {right_text[:60]} ({ratio:.2f})"
                )

    grid_lines = [
        entity
        for entity in visible_entities
        if entity.dxftype() == "LINE" and "GRID" in _xdata_values(entity)
    ]
    room_label_grid_clearance_examples: list[str] = []
    room_label_grid_clearance_violation_count = 0
    plotting_clearance = denominator
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if not any(
            _line_intersects_expanded_bounds(
                grid_line,
                text_bounds,
                plotting_clearance,
            )
            for grid_line in grid_lines
        ):
            continue
        room_label_grid_clearance_violation_count += 1
        if len(room_label_grid_clearance_examples) < 12:
            room_label_grid_clearance_examples.append(_entity_text(text_entity)[:60])

    callout_segments = [
        segment
        for entity in entities
        if any(
            marker in {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}
            for marker in _xdata_values(entity)
        )
        for segment in _polyline_segments(entity)
    ]
    if viewport is not None:
        callout_segments.extend(
            (_paper_to_model(viewport, start), _paper_to_model(viewport, end))
            for entity in layout.query("LWPOLYLINE")
            if "SANITARY_FIXTURE_CALLOUT" in _xdata_values(entity)
            for start, end in _polyline_segments(entity)
        )
    wall_segments = []
    for entity in visible_entities:
        if not str(entity.dxf.get("layer", "")).startswith("A-WALL"):
            continue
        if entity.dxftype() == "LINE":
            wall_segments.append((
                (float(entity.dxf.start.x), float(entity.dxf.start.y)),
                (float(entity.dxf.end.x), float(entity.dxf.end.y)),
            ))
        elif entity.dxftype() == "LWPOLYLINE":
            wall_segments.extend(_polyline_segments(entity))
    room_label_callout_clearance_examples: list[str] = []
    room_label_callout_clearance_violation_count = 0
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if not any(
            _segment_intersects_expanded_bounds(
                segment,
                text_bounds,
                plotting_clearance,
            )
            for segment in callout_segments
        ):
            continue
        room_label_callout_clearance_violation_count += 1
        if len(room_label_callout_clearance_examples) < 12:
            room_label_callout_clearance_examples.append(
                _entity_text(text_entity)[:60]
            )

    room_label_wall_clearance_examples: list[str] = []
    room_label_wall_clearance_violation_count = 0
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if not any(
            _segment_intersects_expanded_bounds(
                segment, text_bounds, plotting_clearance,
            )
            for segment in wall_segments
        ):
            continue
        room_label_wall_clearance_violation_count += 1
        if len(room_label_wall_clearance_examples) < 12:
            room_label_wall_clearance_examples.append(_entity_text(text_entity)[:60])

    fixture_entities = [
        entity
        for entity in visible_entities
        if (
            (
                str(entity.dxf.get("layer", "")).startswith("P-FIXT")
                and _xdata_mapping(entity).get("fixture_id")
            )
            or (
                str(entity.dxf.get("layer", "")).startswith("A-FIXT")
                and _xdata_mapping(entity).get("quantity_source") == "false"
            )
        )
        and entity.dxftype() not in _TEXT_ENTITY_TYPES
    ]
    fixture_bounds = [
        bounds
        for entity in fixture_entities
        if (bounds := _entity_bounds(entity)) is not None
    ]
    fixture_segments = [
        segment
        for entity in fixture_entities
        for segment in _polyline_segments(entity)
    ]
    room_label_fixture_overlap_examples: list[str] = []
    room_label_fixture_overlap_count = 0
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if (
            any(_overlap_ratio(text_bounds, bounds) >= 0.12 for bounds in fixture_bounds)
            or any(
                _line_intersects_expanded_bounds(entity, text_bounds, 0.0)
                for entity in fixture_entities
            )
            or any(
                _segment_intersects_expanded_bounds(segment, text_bounds, 0.0)
                for segment in fixture_segments
            )
        ):
            room_label_fixture_overlap_count += 1
            if len(room_label_fixture_overlap_examples) < 12:
                room_label_fixture_overlap_examples.append(
                    _entity_text(text_entity)[:60]
                )

    route_entities = [
        entity
        for entity in visible_entities
        if str(entity.dxf.get("layer", "")).startswith("P-PIPE")
        and _xdata_mapping(entity).get("route_id")
    ]
    route_segments = [
        segment
        for entity in route_entities
        for segment in _polyline_segments(entity)
    ]
    room_label_route_overlap_examples: list[str] = []
    room_label_route_overlap_count = 0
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if (
            any(
                _line_intersects_expanded_bounds(entity, text_bounds, 0.0)
                for entity in route_entities
            )
            or any(
                _segment_intersects_expanded_bounds(segment, text_bounds, 0.0)
                for segment in route_segments
            )
        ):
            room_label_route_overlap_count += 1
            if len(room_label_route_overlap_examples) < 12:
                room_label_route_overlap_examples.append(
                    _entity_text(text_entity)[:60]
                )

    dimension_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    # An unrendered DIMENSION has no ezdxf bbox, but AutoCAD still plots its
    # dimension line. Inspect sheet-scoped DXF defpoints independently.
    frozen_layers = (
        {str(name).casefold() for name in viewport.frozen_layers}
        if viewport is not None
        else set()
    )
    for entity in entities:
        if entity.dxftype() != "DIMENSION":
            continue
        layer_name = str(entity.dxf.get("layer", "0"))
        layer = document.layers.get(layer_name)
        if (
            viewport is None
            or entity.dxf.get("invisible", 0)
            or layer_name.casefold() in frozen_layers
            or layer.is_off()
            or layer.is_frozen()
            or not layer.dxf.plot
        ):
            continue
        start = entity.dxf.get("defpoint2")
        end = entity.dxf.get("defpoint3")
        if start is None or end is None:
            continue
        origin = entity.dxf.defpoint
        angle = float(entity.dxf.get("angle", -1.0)) % 180.0
        if math.isclose(angle, 0.0, abs_tol=0.01):
            segment = (
                (float(start.x), float(origin.y)),
                (float(end.x), float(origin.y)),
            )
        elif math.isclose(angle, 90.0, abs_tol=0.01):
            segment = (
                (float(origin.x), float(start.y)),
                (float(origin.x), float(end.y)),
            )
        else:
            continue
        segment_bounds = (
            min(segment[0][0], segment[1][0]),
            min(segment[0][1], segment[1][1]),
            max(segment[0][0], segment[1][0]),
            max(segment[0][1], segment[1][1]),
        )
        if not _entity_outside_viewport(segment_bounds, viewport):
            dimension_segments.append(segment)
    room_label_dimension_overlap_examples: list[str] = []
    room_label_dimension_overlap_count = 0
    for text_entity, text_bounds in text_rows:
        if "ROOM" not in _xdata_values(text_entity):
            continue
        if any(
            _segment_intersects_expanded_bounds(segment, text_bounds, 0.0)
            for segment in dimension_segments
        ):
            room_label_dimension_overlap_count += 1
            if len(room_label_dimension_overlap_examples) < 12:
                room_label_dimension_overlap_examples.append(
                    _entity_text(text_entity)[:60]
                )

    (
        leader_count,
        leader_intersection_count,
        leader_examples,
        leader_overlap_count,
        leader_overlap_examples,
    ) = _callout_intersections(entities)
    sld_metrics = _sld_geometry_metrics(document, entities, sheet)

    return {
        "text_count": len(text_rows) + paper_domain_text_count,
        "paper_domain_text_count": paper_domain_text_count,
        "colliding_text_count": len(colliding_indices),
        "collision_pair_count": collision_pair_count,
        "collision_examples": tuple(collision_examples),
        "room_label_grid_clearance_violation_count": (
            room_label_grid_clearance_violation_count
        ),
        "room_label_grid_clearance_examples": tuple(
            room_label_grid_clearance_examples
        ),
        "room_label_callout_clearance_violation_count": (
            room_label_callout_clearance_violation_count
        ),
        "room_label_callout_clearance_examples": tuple(
            room_label_callout_clearance_examples
        ),
        "room_label_wall_clearance_violation_count": (
            room_label_wall_clearance_violation_count
        ),
        "room_label_wall_clearance_examples": tuple(
            room_label_wall_clearance_examples
        ),
        "room_label_source_mismatch_count": room_label_source_mismatch_count,
        "room_label_source_mismatch_examples": tuple(
            room_label_source_mismatch_examples[:12]
        ),
        "room_label_fixture_overlap_count": room_label_fixture_overlap_count,
        "room_label_fixture_overlap_examples": tuple(
            room_label_fixture_overlap_examples
        ),
        "room_label_route_overlap_count": room_label_route_overlap_count,
        "room_label_route_overlap_examples": tuple(room_label_route_overlap_examples),
        "room_label_dimension_overlap_count": room_label_dimension_overlap_count,
        "room_label_dimension_overlap_examples": tuple(
            room_label_dimension_overlap_examples
        ),
        "paper_callout_text_collision_count": paper_callout_text_collision_count,
        "paper_callout_text_collision_examples": paper_callout_text_collision_examples,
        "paper_annotation_viewport_overlap_count": (
            paper_annotation_viewport_overlap_count
        ),
        "paper_annotation_viewport_overlap_examples": (
            paper_annotation_viewport_overlap_examples
        ),
        "leader_count": leader_count,
        "leader_intersection_count": leader_intersection_count,
        "leader_intersection_examples": leader_examples,
        "leader_overlap_count": leader_overlap_count,
        "leader_overlap_examples": leader_overlap_examples,
        **sld_metrics,
        "small_text_count": small_text_count,
        "unreadable_text_rotation_count": unreadable_text_rotation_count,
        "unreadable_text_rotation_examples": tuple(
            unreadable_text_rotation_examples
        ),
        "text_zone_overflow_count": text_zone_overflow_count,
        "missing_text_contract_count": missing_text_contract_count,
        "truncated_schedule_cell_count": truncated_schedule_cell_count,
        "viewport_clipped_entity_count": viewport_clipped_entity_count,
        "viewport_clipped_entity_examples": tuple(
            viewport_clipped_entity_examples
        ),
        "intentional_detail_crop_entity_count": intentional_detail_crop_entity_count,
        "viewport_outside_printable_area_count": viewport_outside_printable_area_count,
        "paper_clipped_entity_count": paper_clipped_entity_count,
        "paper_clipped_entity_examples": paper_clipped_entity_examples,
        "editable_entity_count": sum(
            entity.dxftype() in _GEOMETRY_ENTITY_TYPES | _TEXT_ENTITY_TYPES
            for entity in visible_entities
        ),
        "forbidden_proxy_count": sum(
            entity.dxftype() in _FORBIDDEN_PROXY_ENTITY_TYPES
            for entity in visible_entities
        ),
    }


def _category_scores(
    *,
    document: Any,
    sheet: Mapping[str, Any],
    metrics: RenderedSheetMetrics,
) -> dict[str, float]:
    composition = 100.0
    if metrics.content_nonwhite_ratio < 0.0015:
        composition -= 70.0
    elif metrics.content_nonwhite_ratio < 0.003:
        composition -= 30.0
    if metrics.content_bbox_ratio < 0.18:
        composition -= 50.0
    elif metrics.content_bbox_ratio < 0.32:
        composition -= 25.0
    if metrics.edge_ink_ratio > 0.20:
        composition -= 25.0
    if (
        metrics.viewport_clipped_entity_count
        or metrics.viewport_outside_printable_area_count
        or metrics.paper_clipped_entity_count
    ):
        composition = 0.0
    if sheet.get("model_kind") == "electrical_single_line_diagram" and (
        metrics.sld_symbol_count < 2 or metrics.sld_connection_count < 1
    ):
        composition = 0.0

    readability = 100.0
    collision_rate = metrics.colliding_text_count / max(metrics.text_count, 1)
    readability -= min(90.0, collision_rate * 160.0)
    readability -= min(
        35.0,
        metrics.collision_pair_count / max(metrics.text_count, 1) * 50.0,
    )
    readability -= min(
        30.0,
        metrics.small_text_count / max(metrics.text_count, 1) * 100.0,
    )
    readability -= min(100.0, metrics.leader_intersection_count * 25.0)
    readability -= min(100.0, metrics.leader_overlap_count * 25.0)
    if metrics.text_count == 0:
        readability = 0.0
    if (
        metrics.text_zone_overflow_count
        or metrics.missing_text_contract_count
        or metrics.truncated_schedule_cell_count
        or metrics.unreadable_text_rotation_count
        or metrics.room_label_grid_clearance_violation_count
        or metrics.room_label_callout_clearance_violation_count
        or metrics.room_label_wall_clearance_violation_count
        or metrics.room_label_source_mismatch_count
        or metrics.room_label_fixture_overlap_count
        or metrics.room_label_route_overlap_count
        or metrics.room_label_dimension_overlap_count
        or metrics.paper_callout_text_collision_count
        or metrics.paper_annotation_viewport_overlap_count
        or metrics.viewport_clipped_entity_count
        or metrics.viewport_outside_printable_area_count
        or metrics.paper_clipped_entity_count
    ):
        readability = 0.0
    if (
        metrics.sld_missing_label_count
        or metrics.sld_tight_branch_spacing_count
    ):
        readability = 0.0

    sheet_id = str(sheet.get("sheet_id") or "")
    layout = document.layout(sheet_id)
    viewports = list(layout.query("VIEWPORT"))
    plot_style = str(layout.dxf.get("current_style_sheet", ""))
    plot_device = str(layout.dxf.get("plot_configuration_file", ""))
    plot_flags = int(layout.dxf.get("plot_layout_flags", 0))
    drafting = 100.0
    if plot_style.casefold() != "scaffold-mono.ctb":
        drafting -= 40.0
    if plot_device.casefold() != "dwg to pdf.pc3":
        drafting -= 30.0
    if not bool(plot_flags & layout.PLOT_PLOTSTYLES):
        drafting -= 30.0
    if not any(
        int(viewport.dxf.get("id", 0)) > 1
        and int(viewport.dxf.get("status", 0)) > 0
        for viewport in viewports
    ):
        drafting -= 60.0
    if (
        metrics.sld_empty_symbol_definition_count
        or metrics.sld_disconnected_connection_count
    ):
        drafting = 0.0

    render_integrity = 100.0
    if metrics.width_px < 1000 or metrics.height_px < 700:
        render_integrity -= 45.0
    if metrics.nonwhite_ratio < 0.002:
        render_integrity -= 70.0
    if metrics.mean_ink_contrast < 35.0:
        render_integrity -= 45.0
    if metrics.dark_ink_share < 0.12:
        render_integrity -= 35.0

    editability = 100.0
    if metrics.forbidden_proxy_count:
        editability -= min(100.0, metrics.forbidden_proxy_count * 50.0)
    if metrics.editable_entity_count < 5:
        editability -= 70.0

    return {
        "composition": round(max(0.0, composition), 2),
        "readability": round(max(0.0, readability), 2),
        "drafting_conventions": round(max(0.0, drafting), 2),
        "render_integrity": round(max(0.0, render_integrity), 2),
        "editability": round(max(0.0, editability), 2),
    }


def build_rendered_cad_drafting_report(
    manifest: Mapping[str, Any],
    bundle: Mapping[str, bytes],
    rendered_images: Mapping[str, bytes],
) -> dict[str, Any]:
    """Evaluate every contracted sheet from exact DXF and AutoCAD PNG bytes."""

    package = manifest.get("cad_package_contract")
    discipline_files = (
        package.get("discipline_files", []) if isinstance(package, Mapping) else []
    )
    expected_keys: set[str] = set()
    errors: list[str] = []
    sheet_payloads: list[dict[str, Any]] = []
    sheet_results: list[CadDraftingSheetResult] = []

    for file_row in discipline_files:
        if not isinstance(file_row, Mapping):
            errors.append("CAD discipline contract contains a non-object row")
            continue
        file_name = str(file_row.get("file_name") or "")
        content = bundle.get(file_name)
        if content is None:
            errors.append(f"Missing contracted DXF bytes: {file_name}")
            continue
        document = _read_document(content)
        for sheet in file_row.get("sheets", []):
            if not isinstance(sheet, Mapping):
                errors.append(f"{file_name} contains a non-object sheet contract")
                continue
            sheet_id = str(sheet.get("sheet_id") or "")
            key = rendered_image_key(file_name, sheet_id)
            expected_keys.add(key)
            image_bytes = rendered_images.get(key)
            if image_bytes is None:
                errors.append(f"Missing AutoCAD-rendered PNG for {key}")
                continue
            try:
                pixel = _pixel_metrics(image_bytes)
                model = _model_metrics(document, sheet)
                metrics_payload: dict[str, Any] = dict(pixel)
                metrics_payload.update(model)
                metrics = RenderedSheetMetrics(**metrics_payload)
                category_scores = _category_scores(
                    document=document,
                    sheet=sheet,
                    metrics=metrics,
                )
            except (ezdxf.DXFError, RuntimeError, TypeError, ValueError) as exc:
                errors.append(f"Unable to evaluate {key}: {exc}")
                continue
            score = round(sum(category_scores.values()) / len(category_scores), 2)
            result = CadDraftingSheetResult(
                sheet_id=sheet_id,
                score=score,
                category_scores=category_scores,
                evidence_refs=(key,),
            )
            sheet_results.append(result)
            failed_categories = [
                category
                for category in REQUIRED_CATEGORIES
                if category_scores[category] < MINIMUM_DRAFTING_SCORE
            ]
            if score < MINIMUM_DRAFTING_SCORE or failed_categories:
                errors.append(
                    f"{key} drafting gate failed: score={score:g}, "
                    f"categories={failed_categories}"
                )
            sheet_payloads.append(
                {
                    "file_name": file_name,
                    "sheet_id": sheet_id,
                    "image_key": key,
                    "score": score,
                    "category_scores": category_scores,
                    "metrics": asdict(metrics),
                    "verdict": (
                        "PASS"
                        if score >= MINIMUM_DRAFTING_SCORE
                        and not failed_categories
                        else "FAIL"
                    ),
                }
            )

    actual_keys = set(rendered_images)
    unexpected_keys = sorted(actual_keys - expected_keys)
    if unexpected_keys:
        errors.append(f"Unexpected rendered sheet evidence: {unexpected_keys}")
    missing_keys = sorted(expected_keys - actual_keys)
    if missing_keys:
        errors.append(f"Rendered sheet set is incomplete: {missing_keys}")
    if not expected_keys:
        errors.append("CAD package has no contracted discipline sheets")

    min_score = min((result.score for result in sheet_results), default=0.0)
    min_category_score = min(
        (
            score
            for result in sheet_results
            for score in result.category_scores.values()
        ),
        default=0.0,
    )
    return {
        "schema": SCHEMA,
        "verdict": "PASS" if not errors else "FAIL",
        "minimum_sheet_score": min_score,
        "minimum_category_score": min_category_score,
        "required_minimum": MINIMUM_DRAFTING_SCORE,
        "expected_sheet_count": len(expected_keys),
        "evaluated_sheet_count": len(sheet_results),
        "sheets": sheet_payloads,
        "errors": errors,
    }
