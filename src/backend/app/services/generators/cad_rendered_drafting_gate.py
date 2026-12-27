"""Rendered-sheet drafting gate for the Phase 28I CAD package.

The semantic and truth gates inspect DXF structure and source-linked values.
This module intentionally consumes a second evidence source: PNG pages rendered
from the delivered DXF by AutoCAD.  It never trusts a generator-declared score.
"""

from __future__ import annotations

from ezdxf.addons.drawing.properties import RenderContext

import io
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence, cast

import ezdxf
from ezdxf.path import make_path
import fitz
import numpy as np
from ezdxf import bbox, disassemble
from ezdxf.entities import Attrib, DXFGraphic
from ezdxf.lldxf.const import VSF_NON_RECTANGULAR_CLIPPING, VSF_PERSPECTIVE_MODE
from ezdxf.tools.text_size import WordSizeDetector, mtext_size
from ezdxf.tools.text_layout import LayoutAlignment

from app.services.generators.cad_truth_gate import (
    MINIMUM_DRAFTING_SCORE,
    CadDraftingSheetResult,
    _PLAN_SYMBOL_MARKERS,
    _plan_symbol_parts,
    expected_sheet_paper_contract,
)
from app.services.generators.cad_label_width import label_extents
from app.services.generators.cad_package_contract import (
    annotation_leader_crossings_allowed, annotation_source_outline_targets_allowed,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.cad_font_readback import (
    CadFontReadbackError, cad_font_profile_required, verify_cad_font_members,
)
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

_ISOLATED_PRESENTATION_KINDS = frozenset({
    "architecture_index", "electrical_basis", "sanitary_basis", "structural_basis",
    "building_elevations", "building_section", "electrical_single_line_diagram",
    "opening_schedule", "panel_load_schedule", "panel_protective_detail",
    "fixture_schedule", "pipe_route_schedule", "sanitary_riser_diagram", "schedule",
    # Power overviews/zones project their own source-backed context. Unlike
    # wet-room details, they must not borrow a second view's model ink.
    "power_plan",
})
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
    dimension_geometry_collision_count: int
    dimension_geometry_collision_examples: tuple[str, ...]
    dimension_graphics_error_count: int
    dimension_graphics_error_examples: tuple[str, ...]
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
    room_label_opening_overlap_count: int
    room_label_opening_overlap_examples: tuple[str, ...]
    room_leader_obstacle_overlap_count: int
    room_leader_obstacle_overlap_examples: tuple[str, ...]
    room_label_route_overlap_count: int
    room_label_route_overlap_examples: tuple[str, ...]
    room_label_dimension_overlap_count: int
    room_label_dimension_overlap_examples: tuple[str, ...]
    rcp_device_boundary_overlap_count: int
    rcp_device_boundary_overlap_examples: tuple[str, ...]
    rcp_device_annotation_error_count: int
    rcp_device_annotation_error_examples: tuple[str, ...]
    power_device_boundary_overlap_count: int
    power_device_boundary_overlap_examples: tuple[str, ...]
    power_device_annotation_error_count: int
    power_device_annotation_error_examples: tuple[str, ...]
    paper_callout_text_collision_count: int
    paper_callout_text_collision_examples: tuple[str, ...]
    paper_annotation_viewport_overlap_count: int
    paper_annotation_viewport_overlap_examples: tuple[str, ...]
    leader_count: int
    leader_intersection_count: int
    leader_intersection_examples: tuple[str, ...]
    leader_self_intersection_count: int
    leader_self_intersection_examples: tuple[str, ...]
    approved_leader_crossing_count: int
    leader_overlap_count: int
    leader_overlap_examples: tuple[str, ...]
    parallel_leader_ink_violation_count: int
    parallel_leader_ink_violation_examples: tuple[str, ...]
    leader_text_clearance_violation_count: int
    leader_text_clearance_violation_examples: tuple[str, ...]
    sld_symbol_count: int
    sld_connection_count: int
    sld_missing_label_count: int
    sld_empty_symbol_definition_count: int
    sld_invalid_symbol_recipe_count: int
    sld_symbol_label_overlap_count: int
    sld_wire_label_collision_count: int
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
    foreign_presentation_entity_count: int
    foreign_presentation_entity_examples: tuple[str, ...]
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
    if entity.dxftype() == "MTEXT" and mapping.get("recipe_id", "").startswith((
        "SCAFFOLD-PANEL-", "SCAFFOLD-SANITARY-SCHEDULE-",
    )):
        # Measure the exported entity with the DXF library's layout engine,
        # independently from the generator's font wrapping and row policy.
        actual = mtext_size(entity)
        return actual.total_width > zone_width + 0.01 or actual.total_height > zone_height + 0.01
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
        # ezdxf includes even unplotted ATTRIB text in an INSERT bounding box.
        if (entity.dxftype() == "INSERT"
                and {"SANITARY_FIXTURE", "DEVICE", *_PLAN_SYMBOL_MARKERS}.intersection(_xdata_values(entity))):
            visible = [a for a in entity.attribs if not a.is_invisible]
            extents = bbox.extents([*entity.virtual_entities(), *visible], fast=False)
        elif entity.dxftype() == "MTEXT":
            # A room name without a wrap width is one line. ezdxf would guess a narrow column.
            extents = label_extents(entity)
        else:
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


def _dimension_graphics(entity: Any) -> tuple[tuple[Any, ...], str | None]:
    """Read cached numeral ink without inventing a native rendering or hiding failure."""
    midpoint = entity.dxf.get("text_midpoint")
    if midpoint is None or not all(math.isfinite(v) for v in midpoint):
        return (), "missing_midpoint"
    block_name = entity.dxf.get("geometry")
    if not block_name or entity.doc is None or block_name not in entity.doc.blocks:
        return (), "missing_block"
    if not tuple(entity.doc.blocks[block_name]):
        return (), "empty_block"
    try:
        parts = tuple(entity.virtual_entities())
    except (ezdxf.DXFError, AttributeError, TypeError, ValueError) as error:
        return (), f"unreadable_cache:{type(error).__name__}:{error}"
    if not any(p.dxftype() in _TEXT_ENTITY_TYPES and _entity_text(p).strip()
               and _entity_bounds(p) is not None for p in parts):
        return parts, "missing_numeric"
    return parts, None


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
    twist = math.radians(float(viewport.dxf.get("view_twist_angle", 0.0)))
    target = viewport.dxf.view_target_point
    x = (point[0] - float(paper_center.x)) * scale + float(model_center.x)
    y = (point[1] - float(paper_center.y)) * scale + float(model_center.y)
    return (
        float(target.x) + x * math.cos(twist) + y * math.sin(twist),
        float(target.y) - x * math.sin(twist) + y * math.cos(twist),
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
    twist = math.radians(float(viewport.dxf.get("view_twist_angle", 0.0)))
    target = viewport.dxf.view_target_point
    cosine = math.cos(twist)
    sine = math.sin(twist)
    projected = []
    for x_value, y_value in (
        (bounds[0], bounds[1]),
        (bounds[0], bounds[3]),
        (bounds[2], bounds[1]),
        (bounds[2], bounds[3]),
    ):
        dx = x_value - float(target.x)
        dy = y_value - float(target.y)
        projected.append((dx * cosine - dy * sine - float(center.x),
                          dx * sine + dy * cosine - float(center.y)))
    min_x = min(point[0] for point in projected)
    max_x = max(point[0] for point in projected)
    min_y = min(point[1] for point in projected)
    max_y = max(point[1] for point in projected)
    return _bounds_outside(
        (min_x, min_y, max_x, max_y),
        (-view_width / 2.0, -view_height / 2.0, view_width / 2.0, view_height / 2.0),
        tolerance=tolerance,
    )


def _plotted_model_entities(
    document: Any, viewport: Any | None, entities: Sequence[Any],
) -> list[Any]:
    """Apply native plot state without dropping geometry outside the viewport."""
    if viewport is None:
        return []
    frozen_layers = {str(name).casefold() for name in viewport.frozen_layers}
    plotted: list[Any] = []
    for entity in entities:
        if entity.dxf.get("invisible", 0):
            continue
        layer_name = str(entity.dxf.get("layer", ""))
        if layer_name.casefold() in frozen_layers:
            continue
        layer = document.layers.get(layer_name)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.plot:
            continue
        plotted.append(entity)
    return plotted


def _plotted_plan_parts(document: Any, viewport: Any) -> list[Any]:
    """Read projected plan symbol geometry after checking the parent plot state."""
    parts = []
    for entity in _plotted_model_entities(document, viewport, tuple(document.modelspace())):
        if entity.dxftype() == "INSERT" and _PLAN_SYMBOL_MARKERS.intersection(_xdata_values(entity)):
            parts.extend(_plotted_model_entities(document, viewport, _plan_symbol_parts(entity)))
        else:
            parts.append(entity)
    return parts


def _visible_viewport_entities(document: Any, viewport: Any | None) -> list[Any]:
    """Return plotted model entities that a human can see on this sheet.

    Detail sheets intentionally reuse source-linked floor-plan context whose
    XDATA keeps the originating plan sheet ID. Readability must therefore
    follow viewport visibility, layer state, and geometry instead of treating
    ``cad_sheet_id`` as a rendering filter.
    """

    if viewport is None:
        return []
    visible: list[Any] = []
    for entity in _plotted_plan_parts(document, viewport):
        bounds = _entity_bounds(entity)
        if bounds is None or _entity_outside_viewport(bounds, viewport):
            continue
        visible.append(entity)
    return visible


def _presentation_isolation_metrics(
    sheet: Mapping[str, Any], visible_entities: Sequence[Any],
) -> dict[str, Any]:
    sheet_id = str(sheet.get("sheet_id") or "")
    foreign = [
        entity for entity in visible_entities
        if sheet.get("model_kind") in _ISOLATED_PRESENTATION_KINDS
        and _xdata_mapping(entity).get("cad_sheet_id") != sheet_id
    ]
    return {
        "foreign_presentation_entity_count": len(foreign),
        "foreign_presentation_entity_examples": tuple(
            f"{sheet_id}: {entity.dxftype()} handle={entity.dxf.handle} "
            f"layer={entity.dxf.layer} owner={_xdata_mapping(entity).get('cad_sheet_id', 'UNTAGGED')}"
            for entity in foreign[:12]
        ),
    }


def build_presentation_isolation_report(
    dxf_bytes: bytes, sheets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Cheap final-consumer readback of actual viewport ink ownership."""
    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    checks, errors = [], []
    for sheet in sheets:
        if sheet.get("model_kind") not in _ISOLATED_PRESENTATION_KINDS:
            continue
        sheet_id = str(sheet.get("sheet_id") or "")
        layout = document.layout(sheet_id)
        viewports = [v for v in layout.query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0]
        if len(viewports) != 1:
            errors.append(f"{sheet_id} IG-CRIT-VIEW-CONTAMINATION: requires one active viewport")
            continue
        viewport = viewports[0]
        direction = viewport.dxf.view_direction_vector
        if (int(viewport.dxf.flags) & (VSF_PERSPECTIVE_MODE | VSF_NON_RECTANGULAR_CLIPPING)
                or abs(direction.x) > 1e-9 or abs(direction.y) > 1e-9 or direction.z <= 0):
            errors.append(f"{sheet_id} IG-CRIT-VIEW-CONTAMINATION: unsupported viewport projection")
            continue
        metrics = _presentation_isolation_metrics(
            sheet, _visible_viewport_entities(document, viewport),
        )
        examples = list(metrics["foreign_presentation_entity_examples"])
        count = metrics["foreign_presentation_entity_count"]
        checks.append({"sheet_id": sheet_id, "foreign_presentation_entity_count": count,
                       "foreign_presentation_entity_examples": examples,
                       "verdict": "FAIL" if count else "PASS"})
        if count:
            errors.append(f"{sheet_id} IG-CRIT-VIEW-CONTAMINATION: count={count}; examples={examples}")
    return {"schema": "scaffold.presentation_isolation/1",
            "source_dxf_sha256": hashlib.sha256(dxf_bytes).hexdigest(),
            "checks": checks, "errors": errors, "verdict": "FAIL" if errors else "PASS"}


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
        "source_rcp_room": "room_boundary",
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
        or source_id != str(sheet.get("viewport_crop_source_id") or "")
        or len(bounds) != 4
        or not all(math.isfinite(value) for value in bounds)
        or bounds[0] >= bounds[2]
        or bounds[1] >= bounds[3]
        or _entity_outside_viewport(bounds, viewport)
    ):
        return None
    has_room_boundary = any(
        entity.dxftype() == "LWPOLYLINE"
        and (_xdata_mapping(entity).get("source_layer") == "A-ROOM"
             or crop_mode == "source_rcp_room" and "RCP_ROOM" in _xdata_values(entity))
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
        and (( _xdata_mapping(entity).get("callout_placement") == "paper_space_rail"
               and _xdata_mapping(entity).get("display_id"))
             or {"RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT", "RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT"}.intersection(_xdata_values(entity)))
    ]
    # INSERT is not itself text. Explicitly inspect its plotted attributes;
    # otherwise a long project name can collide with status while scoring 100.
    labels.extend(attribute for block in layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]')
                  for attribute in block.attribs if not attribute.dxf.get("invisible", 0))
    bounded_labels = [
        (entity, bounds, _xdata_mapping(entity))
        for entity in labels
        if (bounds := _entity_bounds(entity)) is not None
    ]
    collisions: list[str] = []
    for index, (left_entity, left_bounds, left_data) in enumerate(bounded_labels):
        for right_entity, right_bounds, right_data in bounded_labels[index + 1 :]:
            if (({"RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT"}.intersection(_xdata_values(left_entity))
                 and {"RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT"}.intersection(_xdata_values(right_entity))
                 and left_data.get("room_id") == right_data.get("room_id"))
                    or ({"RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT"}.intersection(_xdata_values(left_entity))
                        and {"RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT"}.intersection(_xdata_values(right_entity))
                        and left_data.get("device_id") == right_data.get("device_id"))):
                # One name/ceiling block has a measured 0.5 mm inter-line gap;
                # the separate 2 mm rule applies between different sources.
                horizontal_gap = max(right_bounds[0] - left_bounds[2], left_bounds[0] - right_bounds[2])
                vertical_gap = max(right_bounds[1] - left_bounds[3], left_bounds[1] - right_bounds[3])
                if max(horizontal_gap, vertical_gap) >= .5:
                    continue
                collisions.append(f"{_entity_text(left_entity)[:40]} / {_entity_text(right_entity)[:40]}")
                continue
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
                horizontal_gap = max(right_bounds[0] - left_bounds[2], left_bounds[0] - right_bounds[2])
                vertical_gap = max(right_bounds[1] - left_bounds[3], left_bounds[1] - right_bounds[3])
                if max(horizontal_gap, vertical_gap) < .5 - 1e-9:
                    collisions.append(f"{_entity_text(left_entity)[:40]} / {_entity_text(right_entity)[:40]}")
                continue
            # A printed 1 mm gap is technically non-overlapping but makes two
            # adjacent two-line callouts read as one. Require 2 mm clear space
            # between different source labels on the paper sheet.
            # SHX attribute glyphs in AutoCAD can exceed fallback font bounds.
            # Reserve 3mm between title fields; retain 2mm for paper callouts.
            left_gap = 1.5 if left_entity.dxftype() == "ATTRIB" else 1.0
            right_gap = 1.5 if right_entity.dxftype() == "ATTRIB" else 1.0
            expanded_left = (
                left_bounds[0] - left_gap,
                left_bounds[1] - left_gap,
                left_bounds[2] + left_gap,
                left_bounds[3] + left_gap,
            )
            expanded_right = (
                right_bounds[0] - right_gap,
                right_bounds[1] - right_gap,
                right_bounds[2] + right_gap,
                right_bounds[3] + right_gap,
            )
            if _overlap_ratio(expanded_left, expanded_right) <= 0.0:
                continue
            collisions.append(
                f"{_entity_text(left_entity)[:40]} / {_entity_text(right_entity)[:40]}"
            )
    return len(collisions), tuple(collisions[:12])


def _paper_north_annotation_collisions(layout: Any) -> tuple[int, tuple[str, ...]]:
    """Compare north ink with plotted text in both coordinate spaces."""
    north = [bounds for entity in layout if "WCS_NORTH" in _xdata_values(entity)
             if (bounds := _entity_bounds(entity)) is not None]
    collisions = []
    for entity in layout:
        if entity.dxftype() not in {"TEXT", "MTEXT"} or "WCS_NORTH" in _xdata_values(entity):
            continue
        bounds = _entity_bounds(entity)
        if bounds is not None and any(_bounds_overlap(bounds, part) for part in north):
            collisions.append(f"{_entity_text(entity)[:40]} / north marker")
    viewport = _active_viewport(layout)
    if not north or viewport is None:
        return len(collisions), tuple(collisions[:12])
    cx, cy = viewport.dxf.center.x, viewport.dxf.center.y
    clip = (cx-viewport.dxf.width/2, cy-viewport.dxf.height/2,
            cx+viewport.dxf.width/2, cy+viewport.dxf.height/2)
    matrix = viewport.get_transformation_matrix()
    for entity in _plotted_model_entities(layout.doc, viewport, tuple(layout.doc.modelspace())):
        if "WCS_NORTH" in _xdata_values(entity):
            continue
        texts = ([entity] if entity.dxftype() in {"TEXT", "MTEXT", "ATTRIB"} else
                 [part for part in _dimension_graphics(entity)[0] if part.dxftype() in {"TEXT", "MTEXT"}]
                 if entity.dxftype() == "DIMENSION" else
                 list(entity.attribs) if entity.dxftype() == "INSERT" else [])
        for text in texts:
            if text.dxf.get("invisible", 0) or (isinstance(text, Attrib) and text.is_invisible):
                continue
            projected = text.copy()
            projected.transform(matrix)
            bounds = _entity_bounds(projected)
            if bounds is None or not _bounds_overlap(bounds, clip):
                continue
            visible = (max(bounds[0], clip[0]), max(bounds[1], clip[1]),
                       min(bounds[2], clip[2]), min(bounds[3], clip[3]))
            if any(_bounds_overlap(visible, part) for part in north):
                collisions.append(f"{_entity_text(text)[:40]} / north marker (model {entity.dxf.handle})")
    return len(collisions), tuple(collisions[:12])


def _paper_domain_text_count(layout: Any) -> int:
    """Count only source-backed domain labels outside the model viewport."""

    return sum(
        entity.dxftype() in _TEXT_ENTITY_TYPES
        and ((
            _xdata_mapping(entity).get("callout_placement") == "paper_space_rail"
            and bool(_xdata_mapping(entity).get("fixture_id") or _xdata_mapping(entity).get("route_id"))
            and bool(_xdata_mapping(entity).get("display_id"))
        ) or (
            "ARCH_ROOM_CALLOUT" in _xdata_values(entity)
            and bool(_xdata_mapping(entity).get("room_id"))
            and _xdata_mapping(entity).get("room_label_field") in {"name", "area"}
        ) or (
            "POWER_DEVICE_CALLOUT" in _xdata_values(entity)
            and bool(_xdata_mapping(entity).get("device_id"))
            and _xdata_mapping(entity).get("device_label_field") in {"name", "reference"}
        ) or (
            "RCP_DEVICE_CALLOUT" in _xdata_values(entity)
            and bool(_xdata_mapping(entity).get("device_id"))
            and _xdata_mapping(entity).get("device_label_field") in {"name", "reference"}
        ) or (
            "RCP_ROOM_CALLOUT" in _xdata_values(entity)
            and bool(_xdata_mapping(entity).get("room_id"))
            and _xdata_mapping(entity).get("room_label_field") in {"name", "ceiling"}
        ))
        for entity in layout
    )


def _independent_power_bank_limits(document: Any, viewport: Any) -> tuple[float, float] | None:
    """Read the plotted source silhouette and numerical ink independently."""
    cx, cy = viewport.dxf.center.x, viewport.dxf.center.y
    clip = (cx-viewport.dxf.width/2, cy-viewport.dxf.height/2,
            cx+viewport.dxf.width/2, cy+viewport.dxf.height/2)
    matrix = viewport.get_transformation_matrix()
    intervals = []
    for entity in _plotted_plan_parts(document, viewport):
        source = _xdata_mapping(entity).get("source_layer") or str(entity.dxf.layer)
        parts = ([entity] if entity.dxftype() in _TEXT_ENTITY_TYPES else
                 [p for p in _dimension_graphics(entity)[0] if p.dxftype() in _TEXT_ENTITY_TYPES]
                 if entity.dxftype() == "DIMENSION" else
                 [entity] if source.startswith(("A-WALL", "A-DOOR", "A-WIND", "A-STAIR", "A-FIXT"))
                 or "DEVICE" in _xdata_values(entity) else [])
        for part in parts:
            b = _entity_bounds(part)
            if b is None:
                continue
            corners = [matrix.transform((x, y, 0.)) for x in (b[0], b[2]) for y in (b[1], b[3])]
            box = (min(p.x for p in corners), min(p.y for p in corners),
                   max(p.x for p in corners), max(p.y for p in corners))
            if box[2] < clip[0] or box[0] > clip[2] or box[3] < clip[1] or box[1] > clip[3]:
                continue
            intervals.append((max(clip[0], box[0]), min(clip[2], box[2])))
    if not intervals or min(a for a, _ in intervals) >= max(b for _, b in intervals):
        return None
    return min(a for a, _ in intervals), max(b for _, b in intervals)


def _paper_annotation_viewport_overlaps(
    layout: Any,
    viewport: Any | None,
    sheet: Mapping[str, Any] | None = None,
) -> tuple[int, tuple[str, ...]]:
    """Reject reserved-band annotation ink drawn over model-space content."""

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
        "RCP_ROOM_CALLOUT",
        "ARCH_ROOM_CALLOUT",
        "RCP_DEVICE_CALLOUT",
        "POWER_DEVICE_CALLOUT",
        "RCP_NOTE",
        "RCP_LEGEND",
        "RCP_MATERIAL_SCHEDULE",
    }
    overlaps: list[str] = []
    policy = (sheet or {}).get("viewport_policy") or {}
    local = (_independent_power_bank_limits(layout.doc, viewport)
             if (sheet or {}).get("model_kind") == "power_plan" and policy.get("local_source_annotation_banks") is True else None)
    for entity in layout:
        if entity.dxftype() not in _TEXT_ENTITY_TYPES:
            continue
        if not annotation_markers.intersection(_xdata_values(entity)):
            continue
        bounds = _entity_bounds(entity)
        if bounds is None or not _bounds_overlap(bounds, viewport_bounds):
            continue
        if local and {"POWER_DEVICE_CALLOUT", "ARCH_ROOM_CALLOUT", "RCP_ROOM_CALLOUT"}.intersection(_xdata_values(entity)):
            rail = float(policy.get("annotation_rail_width_mm", 0))
            in_side_bank = (bounds[0] >= viewport_bounds[0]-rail and bounds[2] <= local[0]-1
                            or bounds[0] >= local[1]+1 and bounds[2] <= viewport_bounds[2]+rail)
            if in_side_bank and viewport_bounds[1] <= bounds[1] <= bounds[3] <= viewport_bounds[3]:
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
    if entity.dxftype() not in {"LWPOLYLINE", "ARC"}:
        return ()
    points = ([(float(point.x), float(point.y)) for point in make_path(entity).flattening(.25)]
              if entity.dxftype() == "ARC" or entity.has_arc
              else [(float(point[0]), float(point[1])) for point in entity.get_points("xy")])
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


def _near_own_landing_gap(
    segments: Sequence[tuple[tuple[float, float], tuple[float, float]]], clearance: float,
) -> float | None:
    if len(segments) < 2:
        return None
    start, end = segments[-1]
    length = math.dist(start, end)
    if length <= 1e-7:
        return None
    ux, uy = (end[0]-start[0])/length, (end[1]-start[1])/length
    gaps = []
    for a, b in segments[:-1]:
        along = [(p[0]-start[0])*ux + (p[1]-start[1])*uy for p in (a, b)]
        across = [(p[0]-start[0])*uy - (p[1]-start[1])*ux for p in (a, b)]
        # The active junction is legal. Project into the tail's own axes so
        # the check is independent of viewport twist and world orientation.
        if (max(along) > 1e-7 and min(along) <= length+1e-7
                and max(across) >= -clearance and min(across) <= clearance):
            gaps.append(0. if min(across) <= 0. <= max(across) else min(map(abs, across)))
    return min(gaps) if gaps else None


def _callout_intersections(
    entities: Sequence[Any], *, own_landing_clearance_mm: float | None = None,
) -> tuple[int, int, tuple[str, ...], int, tuple[str, ...], int, tuple[str, ...]]:
    callouts: list[
        tuple[
            str,
            tuple[tuple[tuple[float, float], tuple[float, float]], ...],
        ]
    ] = []
    for entity in entities:
        markers = _xdata_values(entity)
        if not any(
            marker in {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT", "RCP_DEVICE_LEADER", "RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT"}
            for marker in markers
        ):
            continue
        mapping = _xdata_mapping(entity)
        semantic_id = str(mapping.get("fixture_id") or mapping.get("route_id") or mapping.get("device_id") or mapping.get("room_id") or "")
        segments = _polyline_segments(entity)
        if segments:
            callouts.append((semantic_id, segments))

    intersections = 0
    intersection_examples: list[str] = []
    self_intersections = 0
    self_intersection_examples: list[str] = []
    overlaps = 0
    overlap_examples: list[str] = []
    for left_index, (left_id, left_segments) in enumerate(callouts):
        self_crossing = False
        self_overlap = 0.0
        for index, segment in enumerate(left_segments):
            for other in left_segments[index + 1:]:
                self_crossing |= _proper_segment_intersection(segment, other)
                self_overlap = max(self_overlap, _collinear_segment_overlap_length(segment, other))
        if self_crossing:
            intersections += 1
            self_intersections += 1
            if len(self_intersection_examples) < 12:
                self_intersection_examples.append(f"{left_id or '?'} self crossing")
            if len(intersection_examples) < 12:
                intersection_examples.append(f"{left_id or '?'} self crossing")
        near_gap = (_near_own_landing_gap(left_segments, own_landing_clearance_mm)
                    if own_landing_clearance_mm is not None and own_landing_clearance_mm > 0.
                    and not self_crossing and self_overlap == 0. else None)
        if self_overlap > 0.0 or near_gap is not None:
            overlaps += 1
            if len(overlap_examples) < 12:
                if near_gap is not None:
                    assert own_landing_clearance_mm is not None
                    example = f"{left_id or '?'} self near landing ({near_gap/own_landing_clearance_mm:.3f} mm paper)"
                else:
                    example = f"{left_id or '?'} self overlap ({self_overlap:.0f} mm)"
                overlap_examples.append(example)
        for right_id, right_segments in callouts[left_index + 1 :]:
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

            overlap_length = 0.0
            # A shared target permits an endpoint touch, not an ambiguous trunk.
            for left_segment in left_segments:
                for right_segment in right_segments:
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
        self_intersections,
        tuple(self_intersection_examples),
    )


def _leader_text_clearance_errors(
    document: Any, layout: Any, viewport: Any, visible_model: Sequence[Any],
) -> tuple[str, ...]:
    """Read leader/numerical ink in paper coordinates without planner metadata."""
    markers = {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT",
               "POWER_DEVICE_CALLOUT", "RCP_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT"}
    transform = viewport.get_transformation_matrix()

    def paper_point(point: tuple[float, float], model: bool) -> tuple[float, float]:
        if not model:
            return point
        value = transform.transform((point[0], point[1], 0.))
        return float(value.x), float(value.y)

    texts, leaders, errors = [], [], []
    for model, entities in ((True, visible_model), (False, tuple(layout))):
        for entity in entities:
            if entity.dxftype() not in {*_TEXT_ENTITY_TYPES, "DIMENSION", "INSERT", "LINE", "LWPOLYLINE"}:
                continue
            if entity.dxf.layer not in document.layers:
                errors.append(f"CAD_LEADER_TEXT_CLEARANCE sheet={layout.name} "
                              f"unregistered_layer={entity.dxf.layer} handle={entity.dxf.handle}")
                continue
            layer = document.layers.get(entity.dxf.layer)
            if entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen() or not layer.dxf.get("plot", 1):
                continue
            if markers.intersection(_xdata_values(entity)):
                if entity.dxftype() == "LWPOLYLINE":
                    points = [paper_point((float(p[0]), float(p[1])), model) for p in entity.get_points("xy")]
                    if entity.closed and points:
                        points.append(points[0])
                elif entity.dxftype() == "LINE":
                    points = [paper_point((float(p.x), float(p.y)), model)
                              for p in (entity.dxf.start, entity.dxf.end)]
                else:
                    points = []
                if points:
                    data = _xdata_mapping(entity)
                    source = data.get("device_id") or data.get("fixture_id") or data.get("room_id") or data.get("route_id") or "?"
                    leaders.append((source, entity.dxf.handle,
                                    [(a, b) for a, b in zip(points, points[1:]) if math.dist(a, b) > 1e-9]))
            parts = ([entity] if entity.dxftype() in _TEXT_ENTITY_TYPES else
                     [part for part in _dimension_graphics(entity)[0] if part.dxftype() in _TEXT_ENTITY_TYPES]
                     if entity.dxftype() == "DIMENSION" else
                     list(entity.attribs) if entity.dxftype() == "INSERT" else [])
            for part in parts:
                if isinstance(part, Attrib) and part.is_invisible:
                    continue
                bounds = _entity_bounds(part)
                if bounds is None or part.dxf.get("invisible", 0) or not _entity_text(part).strip():
                    continue
                corners = [paper_point((x, y), model) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
                box = (min(p[0] for p in corners), min(p[1] for p in corners),
                       max(p[0] for p in corners), max(p[1] for p in corners))
                texts.append((entity.dxf.handle, _entity_text(part), box))
    for source, handle, segments in leaders:
        for text_handle, text, bounds in texts:
            # The cross-discipline rule is actual text obstruction. The power
            # reader separately retains its established1mm clearance contract.
            if any(_segment_intersects_expanded_bounds(segment, bounds, 0.) for segment in segments):
                errors.append(f"CAD_LEADER_TEXT_CLEARANCE sheet={layout.name} source={source} "
                              f"leader={handle} text_handle={text_handle} text={text[:60]!r} "
                              f"bounds={bounds} ink_overlap=true paper")
    return tuple(errors)


def _parallel_leader_ink_errors(entities: Sequence[Any], document: Any, paper_scale: float) -> tuple[str, ...]:
    """Measure real parallel spans independently of route-selection logic."""
    rows = []
    for entity in entities:
        if not {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT", "RCP_DEVICE_LEADER",
                "RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT",
                "ARCH_ROOM_CALLOUT"}.intersection(_xdata_values(entity)):
            continue
        if entity.dxftype() == "LWPOLYLINE":
            points = [(float(p[0]), float(p[1])) for p in entity.get_points("xy")]
            segments = tuple((a, b) for a, b in zip(points, points[1:]) if math.dist(a, b) > 1e-9)
        elif entity.dxftype() == "LINE":
            segments = (((float(entity.dxf.start.x), float(entity.dxf.start.y)),
                         (float(entity.dxf.end.x), float(entity.dxf.end.y))),)
        else:
            segments = _polyline_segments(entity)
        if not segments:
            continue
        data = _xdata_mapping(entity)
        owner = next((data[k] for k in ("fixture_id", "route_id", "device_id", "room_id") if data.get(k)), entity.dxf.handle)
        weight = entity.dxf.get("lineweight", -1)
        if weight == -1:
            weight = document.layers.get(entity.dxf.layer).dxf.lineweight
        if weight in {-1, -3}:
            weight = document.header.get("$LWDEFAULT", 25)
        if weight < 0:
            return (f"CAD_LEADER_LINEWEIGHT_UNRESOLVED source={owner}",)
        rows.append((owner, segments, weight / 100.))
    errors = []
    for index, (owner, segments, weight) in enumerate(rows):
        for other_owner, other_segments, other_weight in rows[index+1:]:
            if owner == other_owner:
                continue
            for a, b in segments:
                axis = 0 if abs(a[1]-b[1]) < 1e-7 else 1 if abs(a[0]-b[0]) < 1e-7 else None
                if axis is None:
                    continue
                for c, d in other_segments:
                    if abs(c[1-axis]-d[1-axis]) > 1e-7:
                        continue
                    span = (min(max(a[axis], b[axis]), max(c[axis], d[axis]))
                            - max(min(a[axis], b[axis]), min(c[axis], d[axis]))) * paper_scale
                    center = abs(a[1-axis]-c[1-axis]) * paper_scale
                    clear = center - (weight+other_weight)/2.
                    if span > .01 and (center < .5-1e-7 or clear < .3-1e-7):
                        errors.append(f"CAD_LEADER_PARALLEL_INK source={owner} other={other_owner} "
                                      f"axis={axis} center={center:.4f}mm clear={clear:.4f}mm span={span:.4f}mm paper")
                        break
                else:
                    continue
                break
    return tuple(errors)


def _rcp_device_annotation_errors(
    document: Any, sheet: Mapping[str, Any],
    device_labels: Mapping[str, str] | None = None,
) -> tuple[str, ...]:
    """Read actual label/leader geometry; no placement algorithm is reused."""
    if sheet.get("model_kind") != "lighting_rcp":
        return ()
    layout = document.layout(str(sheet["sheet_id"]))
    viewport = _active_viewport(layout)
    if viewport is None:
        return ("CAD_CALLOUT_TARGET_MISMATCH: missing RCP viewport",)
    model_entities = _visible_viewport_entities(document, viewport)
    symbols = {data["device_id"]: entity for entity in model_entities
               if entity.dxftype() in {"CIRCLE", "INSERT"}
               and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(_xdata_values(entity))
               and (data := _xdata_mapping(entity)).get("device_id")}
    errors = []
    for device_id, symbol in symbols.items():
        bounds = _entity_bounds(symbol)
        if bounds is None:
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: missing symbol bounds")
            continue
        anchor = ((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
        internal = [entity for entity in model_entities
                    if entity.dxftype() in _TEXT_ENTITY_TYPES
                    and _xdata_mapping(entity).get("device_id") == device_id
                    and {"RCP_LIGHT", "RCP_SWITCH"}.intersection(_xdata_values(entity))]
        external = [entity for entity in layout
                    if "RCP_DEVICE_CALLOUT" in _xdata_values(entity)
                    and _xdata_mapping(entity).get("device_id") == device_id]
        if internal:
            labels = internal
            leaders = [entity for entity in model_entities
                       if "RCP_DEVICE_LEADER" in _xdata_values(entity)
                       and _xdata_mapping(entity).get("device_id") == device_id]
            valid_inventory = len(labels) == 1 and len(leaders) == 1 and not external
            target = anchor
            tolerance = 1.0
        else:
            labels = [entity for entity in external if entity.dxftype() in _TEXT_ENTITY_TYPES]
            leaders = [entity for entity in external if entity.dxftype() == "LWPOLYLINE"]
            dots = [entity for entity in external if entity.dxftype() == "CIRCLE"]
            fields = [_xdata_mapping(label).get("device_label_field", "") for label in labels]
            expected_fields = (["reference"] if sheet.get("rcp_annotation_mode") == "linked_overview"
                               else ["name", "reference"])
            valid_inventory = sorted(fields) == expected_fields and len(leaders) == 1 and len(dots) == 1
            point = viewport.get_transformation_matrix().transform((*anchor, 0.0))
            target = (float(point.x), float(point.y))
            tolerance = .25
            if len(dots) == 1 and math.dist(target, (dots[0].dxf.center.x, dots[0].dxf.center.y)) > tolerance:
                errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: dot is not on actual symbol")
        if not valid_inventory:
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: labels={len(labels)} leaders={len(leaders)}")
            continue
        points = list(leaders[0].get_points("xy"))
        if len(points) < 2 or math.dist(target, points[0]) > tolerance:
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: wrong leader anchor")
            continue
        model_points = points if internal else [_paper_to_model(viewport, point) for point in points]
        crossed_devices = [other_id for other_id, other in symbols.items()
                           if other_id != device_id and (other_bounds := _entity_bounds(other)) is not None
                           and any(_segment_intersects_expanded_bounds(segment, other_bounds, 0.0)
                                   for segment in zip(model_points, model_points[1:], strict=False))]
        if crossed_devices:
            errors.append(f"CAD_CALLOUT_OBSTACLE_COLLISION device={device_id}: "
                          f"leader crosses devices={','.join(crossed_devices)}")
        if not internal and (abs(points[-1][1] - points[-2][1]) > .01
                             or abs(points[-1][0] - points[-2][0]) < 4.0 - .01):
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: "
                          "horizontal landing must be at least4mm")
        label_bounds = [_entity_bounds(label) for label in labels]
        if not all(label_bounds):
            errors.append(f"CAD_TEXT_LAYOUT_OVERFLOW device={device_id}: missing glyph bounds")
            continue
        landing = points[-1]
        landing_tolerance = 2.0 if not internal else 1.0
        if not any(math.dist(landing, (min(max(landing[0], box[0]), box[2]),
                                       min(max(landing[1], box[1]), box[3]))) <= landing_tolerance
                   for box in label_bounds if box is not None):
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: leader misses its glyph block")
        for label in labels:
            lines = _entity_text(label).splitlines()
            data = _xdata_mapping(label)
            if (internal or data.get("device_label_field") == "name") and sheet.get("rcp_annotation_mode") != "linked_overview":
                expected = "Lighting fixture" if "RCP_LIGHT" in _xdata_values(symbol) else "Switch"
                if not lines or lines[0] != expected:
                    errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: wrong device name")
            actual = lines[-1] if internal else (_entity_text(label) if data.get("device_label_field") == "reference" else None)
            expected_reference = (device_labels.get(device_id) if device_labels is not None
                                  else _xdata_mapping(symbol).get("circuit_id"))
            if actual is not None and actual != expected_reference:
                errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={device_id}: wrong source reference")
    return tuple(errors)


def _point_segment_distance(point: tuple[float, float], segment: tuple[tuple[float, float], tuple[float, float]]) -> float:
    start, end = segment
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_sq = dx * dx + dy * dy
    fraction = min(1., max(0., ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_sq)) if length_sq else 0.
    return math.dist(point, (start[0] + fraction * dx, start[1] + fraction * dy))


def _leader_obstructs_power_symbol(
    symbol: Any, segments: Sequence[Any], clearance: float, *, circle_clearance: float | None = None,
) -> bool:
    """Read actual primitive distances, independently of routing obstacles."""
    parts = list(symbol.virtual_entities())
    rings = [part for part in parts if part.dxftype() == "CIRCLE"]
    if len(rings) != 1 or any(part.dxftype() not in {"CIRCLE", "LINE"} for part in parts):
        bounds = _entity_bounds(symbol)
        return bounds is None or any(_segment_intersects_expanded_bounds(segment, bounds, clearance) for segment in segments)
    circle = rings[0]
    round_clearance = clearance if circle_clearance is None else circle_clearance
    center = (float(circle.dxf.center.x), float(circle.dxf.center.y))
    if any(_point_segment_distance(center, segment) <= float(circle.dxf.radius) + round_clearance for segment in segments):
        return True
    for part in parts:
        if part.dxftype() != "LINE":
            continue
        ink = ((float(part.dxf.start.x), float(part.dxf.start.y)), (float(part.dxf.end.x), float(part.dxf.end.y)))
        stroke_clearance = (round_clearance if all(math.dist(point, center) <= float(circle.dxf.radius)
                                                 for point in ink) else clearance)
        for segment in segments:
            if _proper_segment_intersection(segment, ink, tolerance=1e-9):
                return True
            if min(*(_point_segment_distance(point, segment) for point in ink),
                   *(_point_segment_distance(point, ink) for point in segment)) <= stroke_clearance:
                return True
    return False


def _power_device_annotation_errors(
    document: Any, sheet: Mapping[str, Any],
    device_labels: Mapping[str, str] | None = None,
    device_types: Mapping[str, str] | None = None,
) -> tuple[str, ...]:
    """Inspect serialized power names, identities and actual leader endpoints."""
    if sheet.get("model_kind") != "power_plan":
        return ()
    compact = sheet.get("power_annotation_mode") == "linked_overview"
    layout = document.layout(str(sheet["sheet_id"]))
    viewport = _active_viewport(layout)
    if viewport is None:
        return ("CAD_CALLOUT_TARGET_MISMATCH: missing power viewport",)
    visible = _visible_viewport_entities(document, viewport)
    symbols: dict[str, list[Any]] = {}
    for entity in visible:
        data = _xdata_mapping(entity)
        if entity.dxftype() == "INSERT" and "DEVICE" in _xdata_values(entity) and data.get("device_id"):
            symbols.setdefault(data["device_id"], []).append(entity)
    external = [entity for entity in layout if "POWER_DEVICE_CALLOUT" in _xdata_values(entity)]
    # Plotted notes and block attributes can obstruct a leader without any
    # SCAFFOLD metadata. Inspect actual ink, including the leader's own label.
    paper_text = [entity for entity in layout if entity.dxftype() in _TEXT_ENTITY_TYPES]
    paper_text.extend(attribute for block in layout.query("INSERT") for attribute in block.attribs
                      if not attribute.dxf.get("invisible", 0))
    paper_text_bounds = []
    invalid_paper_layers = []
    for entity in paper_text:
        if entity.dxf.layer not in document.layers:
            invalid_paper_layers.append(
                f"CAD_CALLOUT_TARGET_MISMATCH sheet={sheet['sheet_id']}: unregistered paper text layer"
                f" {entity.dxf.layer} handle={entity.dxf.handle}")
            continue
        layer = document.layers.get(entity.dxf.layer)
        if layer.is_off() or layer.is_frozen() or not layer.dxf.get("plot", 1):
            continue
        bounds = _entity_bounds(entity)
        if bounds is not None and _entity_text(entity).strip():
            paper_text_bounds.append((entity, bounds))
    orphaned = sorted({_xdata_mapping(entity).get("device_id", "MISSING") for entity in external} - symbols.keys())
    errors = [*invalid_paper_layers, *(f"CAD_CALLOUT_TARGET_MISMATCH device={identity}: external ink without a visible source symbol"
              for identity in orphaned)]
    vocabulary = {"switch": "Switch", "lighting_fixture": "Lighting fixture", "outlet": "Receptacle outlet",
                  "ac_unit": "Air-conditioning unit", "water_heater": "Water heater",
                  "water_pump": "Water pump", "ev_charger": "EV charger", "exhaust_fan": "Exhaust fan",
                  "solar_inverter": "Solar inverter", "electrical_load": "Electrical load", "panel_bus": "Panel bus"}
    view_height, paper_height = float(viewport.dxf.view_height), float(viewport.dxf.height)
    if not all(math.isfinite(value) and value > 0 for value in (view_height, paper_height)):
        return ("CAD_CALLOUT_TARGET_MISMATCH: invalid actual power viewport scale",)
    scale = view_height / paper_height
    left = float(viewport.dxf.center.x) - float(viewport.dxf.width) / 2
    right = left + float(viewport.dxf.width)
    bottom = float(viewport.dxf.center.y) - float(viewport.dxf.height) / 2
    top = bottom + float(viewport.dxf.height)
    policy = sheet.get("viewport_policy") or {}
    rail = float(policy.get("annotation_rail_width_mm", 0))
    bank_left, bank_right = left, right
    if policy.get("local_source_annotation_banks") is True:
        local = _independent_power_bank_limits(document, viewport)
        if local is None:
            return (f"CAD_BANK_NOT_LOCAL sheet={sheet['sheet_id']}: missing visible source body",)
        bank_left, bank_right = local
    bands = {
        "left": (left - rail, bottom, bank_left - 1, top),
        "right": (bank_right + 1, bottom, right + rail, top),
        "top": (left + 1, top + 1, right - 1,
                top + float(policy.get("top_annotation_band_height_mm", 0)) - 1),
        "bottom": (left + 1, bottom - float(policy.get("bottom_annotation_band_height_mm", 0)) + 1,
                   right - 1, bottom - 1),
    }
    side_order: dict[str, list[tuple[str, float, float]]] = {}
    local_stairs: dict[str, list[tuple[str, tuple[float, float, float, float], float]]] = {}
    for identity, rows in symbols.items():
        def reject(message: str) -> None:
            errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={identity}: {message}")

        if len(rows) != 1:
            reject("ambiguous source symbol inventory")
            continue
        symbol = rows[0]
        data = _xdata_mapping(symbol)
        source_type = device_types.get(identity) if device_types is not None else data.get("type", "")
        if device_types is not None and source_type is None:
            reject("symbol has no authoritative source device")
        is_switch = "switch" in str(source_type or "").casefold()
        if is_switch:
            if data.get("semantic_type") != "switch":
                reject("source switch misclassified as another device")
            parts = list(symbol.virtual_entities())
            rings = [part for part in parts if part.dxftype() == "CIRCLE"]
            strokes = [part for part in parts if part.dxftype() == "LINE"]
            valid = len(parts) == 2 and len(rings) == 1 and len(strokes) == 1
            if valid:
                ring, stroke = rings[0], strokes[0]
                center = ring.dxf.center
                valid = (abs(float(ring.dxf.radius) - 100.0) <= .01
                         and center.distance(symbol.dxf.insert) <= .01
                         and abs(center.distance(stroke.dxf.start) - math.sqrt(9800)) <= .01
                         and abs(center.distance(stroke.dxf.end) - math.sqrt(9800)) <= .01
                         and ((stroke.dxf.start + stroke.dxf.end) / 2).distance(center) <= .01)
            if not valid:
                reject("source switch missing its actual ring/diagonal stroke recipe")
        internal = [entity for entity in visible if entity.dxftype() in _TEXT_ENTITY_TYPES
                    and "DEVICE" in _xdata_values(entity)
                    and _xdata_mapping(entity).get("device_id") == identity]
        ink = [entity for entity in external if _xdata_mapping(entity).get("device_id") == identity]
        reference = device_labels.get(identity) if device_labels is not None else None
        if internal:
            if sheet.get("power_annotation_mode") == "full_detail":
                reject("enlarged device lacks its full-name independent paper leader")
            if len(internal) != 1 or ink:
                reject("duplicate or mixed internal/external labels")
                continue
            label = internal[0]
            if reference is not None and _entity_text(label) != reference:
                reject("wrong source reference")
            height = float(label.dxf.char_height if label.dxftype() == "MTEXT" else label.dxf.height)
            if height / scale < 2.5 - .001:
                reject("plotted internal label below2.5mm")
            continue
        labels = [entity for entity in ink if entity.dxftype() in _TEXT_ENTITY_TYPES]
        leaders = [entity for entity in ink if entity.dxftype() == "LWPOLYLINE"]
        dots = [entity for entity in ink if entity.dxftype() == "CIRCLE"]
        fields = [_xdata_mapping(entity).get("device_label_field") for entity in labels]
        expected_fields = ["reference"] if compact else ["name", "reference"]
        if sorted(field or "" for field in fields) != expected_fields or len(leaders) != 1 or len(dots) != 1:
            reject("missing/duplicate name, reference, leader or target dot")
            continue
        name = "Switch" if is_switch else vocabulary.get(data.get("semantic_type", ""))
        for label in labels:
            field = _xdata_mapping(label)["device_label_field"]
            wanted = name if field == "name" else reference
            if wanted is not None and _entity_text(label) != wanted:
                reject(f"wrong source {field}")
            if field == "name" and name is None:
                reject("unknown device vocabulary")
            height = float(label.dxf.char_height if label.dxftype() == "MTEXT" else label.dxf.height)
            primary = field == "name" or compact and field == "reference"
            if height < (3.0 if primary else 2.5) - .001 or float(label.dxf.get("rotation", 0)) % 360:
                reject("unreadable plotted label size or rotation")
            if label.dxf.layer not in document.layers:
                reject(f"label layer is unregistered: {label.dxf.layer}")
                continue
            layer = document.layers.get(label.dxf.layer)
            if layer.is_off() or layer.is_frozen() or not layer.dxf.get("plot", 1):
                reject("label ink is hidden")
        target = viewport.get_transformation_matrix().transform(symbol.dxf.insert)
        point = (float(target.x), float(target.y))
        # Infer the physical rail from serialized glyphs, not placement metadata.
        glyphs = [_entity_bounds(entity) for entity in labels]
        if all(box is not None for box in glyphs):
            boxes = [box for box in glyphs if box is not None]
            physical = (min(box[0] for box in boxes), min(box[1] for box in boxes),
                        max(box[2] for box in boxes), max(box[3] for box in boxes))
            side = ("top" if physical[1] >= top + 1 else "bottom" if physical[3] <= bottom - 1
                    else "left" if physical[2] <= bank_left - 1 else "right" if physical[0] >= bank_right + 1 else "")
            band = bands.get(side)
            if band is None or not (band[0] <= physical[0] <= physical[2] <= band[2]
                                    and band[1] <= physical[1] <= physical[3] <= band[3]):
                reject("glyphs outside the actual reserved band")
            if not side or any(_xdata_mapping(entity).get("callout_side") != side for entity in ink):
                reject("declared side disagrees with actual glyph location")
            name_label = next(entity for entity in labels if _xdata_mapping(entity)["device_label_field"]
                              == ("reference" if compact else "name"))
            name_box = _entity_bounds(name_label)
            if side and name_box is not None:
                axis = 0 if side in {"top", "bottom"} else 1
                side_order.setdefault(side, []).append((identity, point[axis],
                                                         (name_box[axis] + name_box[axis + 2]) / 2))
                if policy.get("local_source_annotation_banks") is True and side in {"left", "right"}:
                    height_key = "char_height" if name_label.dxftype() == "MTEXT" else "height"
                    local_stairs.setdefault(side, []).append((identity, name_box, float(name_label.dxf.get(height_key, 0.))))
        vertices = [tuple(point) for point in leaders[0].get_points("xy")]
        if len(vertices) < 2:
            reject("leader starts at the wrong source device")
            continue
        if any(a == b for a, b in zip(vertices, vertices[1:])):
            reject("zero-length leader segment")
        target_tolerance = min(.25, 1./scale)
        centred = math.dist(point, vertices[0]) <= target_tolerance
        outline_ring = None
        if (not centred and (annotation_source_outline_targets_allowed(sheet)
                or compact and str(sheet.get("sheet_id")) in {"E-201", "E-202"}
                and not sheet.get("viewport_crop_mode") and not sheet.get("viewport_crop"))):
            # Read actual delivered primitive ink, never a producer port list,
            # bounding box, target-policy tag or registry declaration.
            model_point = _paper_to_model(viewport, vertices[0])
            rings = []
            context = RenderContext(document)
            context.set_current_layout(layout)
            context.current_layout_properties.set_colors("#ffffff", fg="#000000")
            context.push_state(context.resolve_all(symbol))
            for part in symbol.virtual_entities():
                if part.dxftype() != "CIRCLE" or part.dxf.get("invisible", 0):
                    continue
                layer_name = context.resolve_layer(part)
                if layer_name not in document.layers or layer_name.casefold() in {str(name).casefold() for name in viewport.frozen_layers}:
                    continue
                layer = document.layers.get(layer_name)
                properties = context.resolve_all(part)
                if (not properties.is_visible or not layer.dxf.get("plot", 1)
                        or properties.color[:7].lower() == "#ffffff"
                        or len(properties.color) == 9 and properties.color[-2:] == "00"):
                    continue
                if (math.isfinite(float(part.dxf.radius)) and float(part.dxf.radius) > 0
                        and part.dxf.center.distance(symbol.dxf.insert) <= 1e-5
                        and tuple(part.dxf.extrusion) == (0., 0., 1.)):
                    rings.append(part)
            if rings:
                outer = max(rings, key=lambda part: part.dxf.radius)
                if abs(math.dist(model_point, (outer.dxf.center.x, outer.dxf.center.y))-float(outer.dxf.radius)) <= 1.:
                    outline_ring = outer
        if not centred and outline_ring is None:
            reject("leader starts at the wrong source device or unproven source outline")
            continue
        if math.dist(vertices[0], (dots[0].dxf.center.x, dots[0].dxf.center.y)) > target_tolerance:
            reject("target dot differs from the actual source insert/outline endpoint")
        if outline_ring is not None:
            own_center = (float(outline_ring.dxf.center.x), float(outline_ring.dxf.center.y))
            own_segments = tuple(zip([_paper_to_model(viewport, vertex) for vertex in vertices],
                                     [_paper_to_model(viewport, vertex) for vertex in vertices[1:]]))
            if any(_point_segment_distance(own_center, segment) < float(outline_ring.dxf.radius)-1. for segment in own_segments):
                reject("leader crosses its source outline")
        if abs(vertices[-1][1] - vertices[-2][1]) > .01 or abs(vertices[-1][0] - vertices[-2][0]) < 3.99:
            reject("horizontal landing shorter than4mm")
        label_bounds = [_entity_bounds(entity) for entity in labels]
        landing = vertices[-1]
        if not all(label_bounds) or not any(math.dist(landing, (min(max(landing[0], box[0]), box[2]),
                                                       min(max(landing[1], box[1]), box[3]))) <= 2.0
                                            for box in label_bounds if box is not None):
            reject("leader misses the measured glyph block")
        projected = [_paper_to_model(viewport, point) for point in vertices]
        if any(abs(a[0] - b[0]) > .01 and abs(a[1] - b[1]) > .01 for a, b in zip(vertices, vertices[1:])):
            reject("leader has a nonorthogonal segment")
        for text_entity, text_bounds in paper_text_bounds:
            if any(_segment_intersects_expanded_bounds(segment, text_bounds, 1.0)
                   for segment in zip(vertices, vertices[1:])):
                reject(f"sheet={sheet['sheet_id']} leader violates1mm clearance to paper text"
                       f" handle={text_entity.dxf.handle} text={_entity_text(text_entity)[:60]!r}")
        physical_clearance = abs(float(viewport.dxf.view_height) / float(viewport.dxf.height))
        circle_paper_clearance = .5 if compact and not sheet.get("viewport_crop_mode") and not sheet.get("viewport_crop") else 1.
        for other_id, other_rows in symbols.items():
            if other_id == identity:
                continue
            if any(_leader_obstructs_power_symbol(other, tuple(zip(projected, projected[1:])), physical_clearance,
                                                 circle_clearance=circle_paper_clearance*physical_clearance)
                   for other in other_rows):
                reject(f"leader violates paper clearance to actual device={other_id}"
                       f" (circle={circle_paper_clearance:g}mm; rectangular=1mm)")
    if policy.get("local_source_annotation_banks") is True:
        for entity in layout:
            if (entity.dxftype() not in _TEXT_ENTITY_TYPES
                    or not {"ARCH_ROOM_CALLOUT", "RCP_ROOM_CALLOUT"}.intersection(_xdata_values(entity))
                    or _xdata_mapping(entity).get("room_label_field") != "name"):
                continue
            box = _entity_bounds(entity)
            if box is None or not bottom <= box[1] <= box[3] <= top:
                continue
            side = "left" if box[2] <= bank_left-1 else "right" if box[0] >= bank_right+1 else ""
            if side:
                identity = _xdata_mapping(entity).get("room_id", "?")
                height_key = "char_height" if entity.dxftype() == "MTEXT" else "height"
                local_stairs.setdefault(side, []).append((identity, box, float(entity.dxf.get(height_key, 0.))))
    for side, records in local_stairs.items():
        ordered = sorted(records, key=lambda row: (-row[1][3], row[0]))
        edge = 2 if side == "left" else 0
        direction = -1. if side == "left" else 1.
        expected = bank_left-float(policy.get("annotation_rail_gutter_mm", 7.)) if side == "left" else bank_right+float(policy.get("annotation_rail_gutter_mm", 7.))
        if abs(ordered[0][1][edge]-expected) > 1.:
            errors.append(f"CAD_BANK_NOT_LOCAL sheet={sheet['sheet_id']} side={side} source={ordered[0][0]} "
                          f"edge={ordered[0][1][edge]:.3f} expected={expected:.3f} paper")
        run = 1
        for first, second in zip(ordered, ordered[1:]):
            step = direction*(second[1][edge]-first[1][edge])
            height = max(first[2], second[2])
            if step >= height-.01:
                run += 1
            elif (run >= 2 and first[1][1]-second[1][3] >= height+2.-.01
                  and abs(second[1][edge]-expected) <= 1.):
                run = 1
            else:
                errors.append(f"CAD_BANK_TEXT_STAIRCASE sheet={sheet['sheet_id']} side={side} "
                              f"sources={first[0]},{second[0]} step={step:.3f} minimum={height:.3f} paper")
        if len(ordered) > 1 and run == 1:
            errors.append(f"CAD_BANK_TEXT_STAIRCASE sheet={sheet['sheet_id']} side={side}: isolated final bank")
    for side, positions in side_order.items():
        for index, (identity, anchor, label) in enumerate(positions):
            for other_id, other_anchor, other_label in positions[index + 1:]:
                if abs(anchor - other_anchor) > .01 and (anchor - other_anchor) * (label - other_label) <= 0:
                    errors.append(f"CAD_CALLOUT_TARGET_MISMATCH device={identity}: four-side ordering"
                                  f" inverted on {side} against device={other_id}")
    return tuple(errors)


def _mtext_word_bounds(entity: Any) -> tuple[tuple[float, float, float, float], ...]:
    """Measure actual word columns in WCS, not the unused MText container width."""
    detector = WordSizeDetector()
    layout = detector.measure(entity)
    layout.place(align=LayoutAlignment(entity.dxf.attachment_point))
    detector.word_boxes().clear()
    layout.render()
    matrix = entity.ucs().matrix
    result = []
    for low, high in detector.word_boxes():
        corners = [matrix.transform((x, y, 0.0))
                   for x in (low.x, high.x) for y in (low.y, high.y)]
        bounds = (min(p.x for p in corners), min(p.y for p in corners),
                  max(p.x for p in corners), max(p.y for p in corners))
        if not all(math.isfinite(value) for value in bounds):
            raise ValueError(f"CAD_TEXT_WORD_BOUNDS_NONFINITE: {entity.dxf.handle}")
        result.append(bounds)
    return tuple(result)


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
            "sld_invalid_symbol_recipe_count": 0,
            "sld_symbol_label_overlap_count": 0,
            "sld_wire_label_collision_count": 0,
            "sld_disconnected_connection_count": 0,
            "sld_tight_branch_spacing_count": 0,
        }

    symbols: dict[str, Any] = {}
    labels: set[str] = set()
    connections: list[Any] = []
    empty_definitions = 0
    invalid_recipes = 0
    viewport = _active_viewport(document.layout(str(sheet.get("sheet_id") or "")))
    paper_ratio = (float(viewport.dxf.height) / float(viewport.dxf.view_height)
                   if viewport is not None and float(viewport.dxf.view_height) > 0 else 0.0)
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
            # Independent feature checks: never consult the generator's
            # primitive recipe or its declared paper-size metadata here.
            actual = list(entity.virtual_entities())
            lines = [part for part in actual if part.dxftype() == "LINE"]
            if semantic_type == "energy_meter":
                rings = [part for part in actual if part.dxftype() == "CIRCLE"]
                valid_ring = len(rings) == 1 and abs(2 * float(rings[0].dxf.radius) * paper_ratio - 8.0) <= 0.05
                stub_touches = 0
                if valid_ring:
                    ring = rings[0]
                    center, radius = ring.dxf.center, float(ring.dxf.radius)
                    for sign in (-1, 1):
                        target = (float(center.x), float(center.y) + sign * radius)
                        if any(math.dist((float(point.x), float(point.y)), target) <= 0.01
                               for line in lines for point in (line.dxf.start, line.dxf.end)):
                            stub_touches += 1
                if not valid_ring or stub_touches != 2:
                    invalid_recipes += 1
            elif semantic_type == "fuse":
                if not any(part.dxftype() == "LWPOLYLINE" and part.closed for part in actual) or len(lines) < 3:
                    invalid_recipes += 1
            elif semantic_type in {"branch_breaker", "main_breaker"}:
                unit = 3.0 if semantic_type == "branch_breaker" else 4.0
                tip_x = 0.45 if semantic_type == "branch_breaker" else 0.55
                trip_x = 0.2 if semantic_type == "branch_breaker" else 0.25
                origin = entity.dxf.insert
                observed = [tuple(((float(point.x) - float(origin.x)) * paper_ratio,
                                   (float(point.y) - float(origin.y)) * paper_ratio)
                                  for point in (line.dxf.start, line.dxf.end)) for line in lines]
                required = (
                    ((0.0, 1.0), (0.0, 0.3)),
                    ((-0.15, 0.3), (0.15, 0.3)),
                    ((0.0, 0.3), (tip_x, -0.35)),
                    ((-0.15, -0.45), (0.15, -0.45)),
                    ((trip_x, -0.05), (tip_x, -0.05)),
                    ((tip_x, -0.05), (tip_x, 0.2)),
                    ((0.0, -0.45), (0.0, -1.0)),
                )
                def present(expected: tuple[tuple[float, float], tuple[float, float]]) -> bool:
                    start, end = tuple((x * unit, y * unit) for x, y in expected)
                    return any((math.dist(start, a) <= 0.05 and math.dist(end, b) <= 0.05)
                               or (math.dist(start, b) <= 0.05 and math.dist(end, a) <= 0.05)
                               for a, b in observed)
                if not all(present(feature) for feature in required):
                    invalid_recipes += 1
        if semantic_type == "branch_breaker":
            insert = entity.dxf.insert
            branch_positions.append((float(insert.x), float(insert.y)))

    disconnected = 0
    for connection in connections:
        mapping = _xdata_mapping(connection)
        source = symbols.get(str(mapping.get("from_device_id") or ""))
        target_device = symbols.get(str(mapping.get("to_device_id") or ""))
        points = [
            (float(point[0]), float(point[1]))
            for point in connection.get_points("xy")
        ] if connection.dxftype() == "LWPOLYLINE" else []
        if source is None or target_device is None or len(points) < 2:
            disconnected += 1
            continue
        try:
            source_definition = get_electrical_symbol(
                str(_xdata_mapping(source).get("semantic_type") or "")
            )
            target_definition = get_electrical_symbol(
                str(_xdata_mapping(target_device).get("semantic_type") or "")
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
        target_point = target_device.matrix44().transform(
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
    label_symbol_overlaps = 0
    wire_label_collisions = 0
    for entity in entities:
        mapping = _xdata_mapping(entity)
        if "E_SLD_LABEL" not in _xdata_values(entity):
            continue
        device = symbols.get(str(mapping.get("topology_device_id") or ""))
        text_bounds = _entity_bounds(entity)
        symbol_bounds = _entity_bounds(device) if device is not None else None
        if text_bounds is not None and symbol_bounds is not None and _overlap_ratio(text_bounds, symbol_bounds) >= 0.10:
            label_symbol_overlaps += 1
        word_bounds = _mtext_word_bounds(entity) if entity.dxftype() == "MTEXT" else ()
        # An unmeasurable caption retains the earlier conservative box check.
        if not word_bounds and text_bounds is not None:
            word_bounds = (text_bounds,)
        if any(
            _segment_intersects_expanded_bounds(segment, bounds, 0.0)
            for bounds in word_bounds for connection in connections for segment in _polyline_segments(connection)
        ):
            wire_label_collisions += 1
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
        "sld_invalid_symbol_recipe_count": invalid_recipes,
        "sld_symbol_label_overlap_count": label_symbol_overlaps,
        "sld_wire_label_collision_count": wire_label_collisions,
        "sld_disconnected_connection_count": disconnected,
        "sld_tight_branch_spacing_count": tight_spacing,
    }


def _model_metrics(
    document: Any,
    sheet: Mapping[str, Any],
    device_labels: Mapping[str, str] | None = None,
    device_types: Mapping[str, str] | None = None,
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
    dimension_graphics_errors = []
    for dimension in _plotted_model_entities(document, viewport, entities):
        if dimension.dxftype() == "DIMENSION":
            _, error = _dimension_graphics(dimension)
            if error:
                mapping = _xdata_mapping(dimension)
                dimension_graphics_errors.append(
                    f"CAD_DIMENSION_GRAPHICS sheet={sheet_id} handle={dimension.dxf.handle} "
                    f"dim_id={mapping.get('dim_id', 'UNBOUND')} reason={error}")
    visible_entities = _visible_viewport_entities(document, viewport)
    # These views are independent diagrams/tables, unlike reused WCS details.
    # Inspect actual visible entities before checking ownership; never filter
    # foreign ink out of the rendered/readability evidence.
    presentation_isolation = _presentation_isolation_metrics(sheet, visible_entities)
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
    north_collision_count, north_collision_examples = _paper_north_annotation_collisions(layout)
    paper_callout_text_collision_count += north_collision_count
    paper_callout_text_collision_examples = (*paper_callout_text_collision_examples, *north_collision_examples)[:12]
    (
        paper_annotation_viewport_overlap_count,
        paper_annotation_viewport_overlap_examples,
    ) = _paper_annotation_viewport_overlaps(layout, viewport, sheet)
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
    # Hidden decoration has no clipped ink. Keep outside plotted geometry here;
    # the visible-entity reader intentionally excludes it and cannot prove clipping.
    for entity in _plotted_model_entities(document, viewport, entities):
        bounds = _entity_bounds(entity)
        clipped_dimension_text: list[str] = []
        if entity.dxftype() == "DIMENSION" and viewport is not None:
            for part in _dimension_graphics(entity)[0]:
                if part.dxftype() not in _TEXT_ENTITY_TYPES:
                    continue
                text_bounds = _entity_bounds(part)
                if text_bounds is None or _entity_outside_viewport(text_bounds, viewport):
                    clipped_dimension_text.append(_entity_text(part))
        if (
            viewport is not None and (clipped_dimension_text or (
                bounds is not None and _entity_outside_viewport(bounds, viewport)))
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
            if (sheet.get("viewport_crop_mode") in {"source_plan_zone", "source_rcp_room"}
                    and context_layer in {"A-STAIR", "A-STAIR-OVERHEAD"}
                    and entity.dxftype() in {"LINE", "LWPOLYLINE", "POLYLINE", "ARC"}):
                # A source-proven plan-zone may cut surrounding stair geometry;
                # never classify clipped stair text or unproven scopes as context.
                croppable_context = True
            if not clipped_dimension_text and bounds is not None and detail_crop_bounds is not None and croppable_context and _bounds_overlap(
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
                                f"dim_id={mapping['dim_id']}" if mapping.get("dim_id") else "",
                                f"clipped_numeric_text={'|'.join(clipped_dimension_text)}" if clipped_dimension_text else "",
                                f"bounds={','.join(f'{value:.1f}' for value in bounds)}" if bounds is not None else "bounds=unmeasurable",
                            )
                            if value
                        )
                    )
    dimension_text = []
    for dimension in visible_entities:
        if dimension.dxftype() != "DIMENSION":
            continue
        for part in _dimension_graphics(dimension)[0]:
            if part.dxftype() in _TEXT_ENTITY_TYPES:
                part.dxf.layer = dimension.dxf.layer
                dimension_text.append(part)
    for entity in [*visible_entities, *dimension_text]:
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
            marker in {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT", "RCP_DEVICE_LEADER"}
            for marker in _xdata_values(entity)
        )
        for segment in _polyline_segments(entity)
    ]
    if viewport is not None:
        callout_segments.extend(
            (_paper_to_model(viewport, start), _paper_to_model(viewport, end))
            for entity in layout.query("LWPOLYLINE")
            if {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT", "RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT"}.intersection(_xdata_values(entity))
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
    dimension_geometry_collision_examples = []
    for text in dimension_text:
        bounds = _entity_bounds(text)
        if bounds is None:
            continue
        if (any(_segment_intersects_expanded_bounds(segment, bounds, plotting_clearance)
                for segment in wall_segments)
                or any(_line_intersects_expanded_bounds(line, bounds, plotting_clearance)
                       for line in grid_lines)):
            dimension_geometry_collision_examples.append(_entity_text(text)[:60])
    dimension_geometry_collision_count = len(dimension_geometry_collision_examples)
    room_label_callout_clearance_violation_count = 0
    for text_entity, text_bounds in text_rows:
        if not {"ROOM", "RCP_ROOM"}.intersection(_xdata_values(text_entity)):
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
            or (
                sheet.get("model_kind") == "power_plan"
                and entity.dxftype() == "INSERT"
                and _xdata_mapping(entity).get("device_id")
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

    opening_bounds = [bounds for entity in visible_entities
                      if sheet.get("model_kind") == "floor_plan"
                      and str(entity.dxf.layer).startswith("A-DOOR")
                      and entity.dxftype() in {"LINE", "LWPOLYLINE", "ARC"}
                      if (bounds := _entity_bounds(entity)) is not None]
    room_label_opening_overlap_examples = [
        _entity_text(entity)[:60] for entity, bounds in text_rows
        if "ROOM" in _xdata_values(entity)
        and any(_bounds_overlap(bounds, opening) for opening in opening_bounds)
    ]
    room_leader_obstacle_overlap_examples = []
    if viewport is not None and sheet.get("model_kind") in {"floor_plan", "power_plan"}:
        for entity in layout.query("LWPOLYLINE"):
            if "ARCH_ROOM_CALLOUT" not in _xdata_values(entity):
                continue
            segments = [(_paper_to_model(viewport, a), _paper_to_model(viewport, b))
                        for a, b in _polyline_segments(entity)]
            if any(_segment_intersects_expanded_bounds(segment, bounds, 0.)
                   for segment in segments for bounds in (*fixture_bounds, *opening_bounds)):
                room_leader_obstacle_overlap_examples.append(_xdata_mapping(entity).get("room_id", "?"))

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

    rcp_boundaries: list[tuple[str, tuple[tuple[float, float], tuple[float, float]]]] = []
    for entity in visible_entities:
        if sheet.get("model_kind") == "lighting_rcp":
            if {"RCP_LIGHT", "RCP_SWITCH", "RCP_DEVICE_LEADER", "WCS_NORTH"}.intersection(_xdata_values(entity)):
                continue
        elif not {"RCP_ROOM", "RCP_DIMENSION"}.intersection(_xdata_values(entity)):
            continue
        if entity.dxftype() == "LINE":
            rcp_boundaries.append((entity.dxf.handle, (
                (float(entity.dxf.start.x), float(entity.dxf.start.y)),
                (float(entity.dxf.end.x), float(entity.dxf.end.y)),
            )))
        elif entity.dxftype() in {"LWPOLYLINE", "ARC"}:
            rcp_boundaries.extend((entity.dxf.handle, segment) for segment in _polyline_segments(entity))
            if entity.dxftype() == "LWPOLYLINE" and entity.closed and not entity.has_arc:
                points = list(entity.get_points("xy"))
                if len(points) > 1 and math.dist(points[-1], points[0]) > 1.:
                    rcp_boundaries.append((entity.dxf.handle, (tuple(points[-1]), tuple(points[0]))))
    rcp_device_annotation_errors = _rcp_device_annotation_errors(document, sheet, device_labels)
    rcp_device_boundary_overlap_examples: list[str] = []
    rcp_device_boundary_overlap_count = 0
    for entity, bounds in text_rows:
        if not {"RCP_LIGHT", "RCP_SWITCH"}.intersection(_xdata_values(entity)):
            continue
        crossed = [handle for handle, segment in rcp_boundaries
                   if _segment_intersects_expanded_bounds(segment, bounds, plotting_clearance)]
        if crossed:
            rcp_device_boundary_overlap_count += 1
            if len(rcp_device_boundary_overlap_examples) < 12:
                device_id = _xdata_mapping(entity).get("device_id", "MISSING")
                rcp_device_boundary_overlap_examples.append(
                    f"CAD_TEXT_GEOMETRY_COLLISION device={device_id} text={entity.dxf.handle} "
                    f"boundaries={','.join(crossed)} bounds={bounds}"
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

    power_device_boundary_overlap_examples: list[str] = []
    if sheet.get("model_kind") == "power_plan":
        # Read plotted host/dimension segments independently of the placement
        # planner. Text/text separation alone misses names crossing wall ink.
        power_boundaries: list[DXFGraphic] = []
        for entity in visible_entities:
            source_layer = _xdata_mapping(entity).get("source_layer") or str(entity.dxf.layer)
            if entity.dxftype() == "DIMENSION":
                power_boundaries.extend(part for part in _dimension_graphics(entity)[0]
                                        if part.dxftype() in {"LINE", "LWPOLYLINE", "ARC"})
            elif source_layer.startswith(("A-WALL", "A-DOOR", "A-WIND", "A-STAIR", "A-GRID")):
                power_boundaries.append(entity)
        for entity, bounds in text_rows:
            data = _xdata_mapping(entity)
            if "DEVICE" not in _xdata_values(entity) or not data.get("device_id"):
                continue
            crossed = []
            for boundary in power_boundaries:
                if boundary.dxftype() == "LINE":
                    intersects = _line_intersects_expanded_bounds(boundary, bounds, plotting_clearance)
                elif boundary.dxftype() == "LWPOLYLINE":
                    intersects = any(_segment_intersects_expanded_bounds(segment, bounds, plotting_clearance)
                                     for segment in _polyline_segments(boundary))
                elif boundary.dxftype() == "ARC":
                    path = ezdxf.path.make_path(boundary)
                    points = [(float(point.x), float(point.y)) for point in path.flattening(1.0)]
                    intersects = any(_segment_intersects_expanded_bounds((a, b), bounds, plotting_clearance)
                                     for a, b in zip(points, points[1:]))
                else:
                    continue
                if intersects:
                    crossed.append(str(boundary.dxf.handle or boundary.dxftype()))
            if crossed:
                power_device_boundary_overlap_examples.append(
                    f"CAD_TEXT_GEOMETRY_COLLISION device={data['device_id']} "
                    f"text={entity.dxf.handle} boundaries={','.join(crossed)} bounds={bounds}"
                )

    callout_entities = list(entities)
    if viewport is not None:
        for entity in layout.query("LWPOLYLINE"):
            if {"RCP_DEVICE_CALLOUT", "POWER_DEVICE_CALLOUT", "RCP_ROOM_CALLOUT", "ARCH_ROOM_CALLOUT",
                "SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT", "SANITARY_ROOM_CALLOUT"}.intersection(_xdata_values(entity)):
                projected = entity.copy()
                projected.set_points([_paper_to_model(viewport, (point[0], point[1]))
                                      for point in entity.get_points("xy")], format="xy")
                callout_entities.append(projected)
    (
        leader_count,
        leader_intersection_count,
        leader_examples,
        leader_overlap_count,
        leader_overlap_examples,
        leader_self_intersection_count,
        leader_self_intersection_examples,
    ) = _callout_intersections(callout_entities, own_landing_clearance_mm=(
        float(viewport.dxf.view_height)/max(float(viewport.dxf.height), 1.0)
        if viewport is not None else None
    ))
    spacing_errors: tuple[str, ...] = ()
    text_errors: tuple[str, ...] = ()
    if viewport is not None:
        paper_height, view_height = float(viewport.dxf.height), float(viewport.dxf.view_height)
        if not all(math.isfinite(value) and value > 0 for value in (paper_height, view_height)):
            spacing_errors = (f"CAD_VIEWPORT_SCALE_INVALID: sheet={sheet_id} "
                              f"paper_height={paper_height} view_height={view_height}",)
        else:
            spacing_errors = _parallel_leader_ink_errors(callout_entities, document, paper_height/view_height)
            text_errors = _leader_text_clearance_errors(document, layout, viewport, visible_entities)
    sld_metrics = _sld_geometry_metrics(document, entities, sheet)
    power_annotation_errors = _power_device_annotation_errors(document, sheet, device_labels, device_types)

    return {
        "text_count": len(text_rows) + paper_domain_text_count,
        "dimension_graphics_error_count": len(dimension_graphics_errors),
        "dimension_graphics_error_examples": tuple(dimension_graphics_errors[:12]),
        "paper_domain_text_count": paper_domain_text_count,
        "colliding_text_count": len(colliding_indices),
        "collision_pair_count": collision_pair_count,
        "collision_examples": tuple(collision_examples),
        "dimension_geometry_collision_count": dimension_geometry_collision_count,
        "dimension_geometry_collision_examples": tuple(dimension_geometry_collision_examples[:12]),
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
        "room_label_opening_overlap_count": len(room_label_opening_overlap_examples),
        "room_label_opening_overlap_examples": tuple(room_label_opening_overlap_examples[:12]),
        "room_leader_obstacle_overlap_count": len(room_leader_obstacle_overlap_examples),
        "room_leader_obstacle_overlap_examples": tuple(room_leader_obstacle_overlap_examples[:12]),
        "room_label_fixture_overlap_examples": tuple(
            room_label_fixture_overlap_examples
        ),
        "room_label_route_overlap_count": room_label_route_overlap_count,
        "room_label_route_overlap_examples": tuple(room_label_route_overlap_examples),
        "room_label_dimension_overlap_count": room_label_dimension_overlap_count,
        "room_label_dimension_overlap_examples": tuple(
            room_label_dimension_overlap_examples
        ),
        "rcp_device_boundary_overlap_count": rcp_device_boundary_overlap_count,
        "rcp_device_boundary_overlap_examples": tuple(rcp_device_boundary_overlap_examples),
        "rcp_device_annotation_error_count": len(rcp_device_annotation_errors),
        "rcp_device_annotation_error_examples": rcp_device_annotation_errors[:12],
        "power_device_boundary_overlap_count": len(power_device_boundary_overlap_examples),
        "power_device_boundary_overlap_examples": tuple(power_device_boundary_overlap_examples[:12]),
        "power_device_annotation_error_count": len(power_annotation_errors),
        "power_device_annotation_error_examples": power_annotation_errors[:12],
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
        "leader_self_intersection_count": leader_self_intersection_count,
        "leader_self_intersection_examples": leader_self_intersection_examples,
        "approved_leader_crossing_count": max(0, leader_intersection_count - leader_self_intersection_count)
            if annotation_leader_crossings_allowed(sheet) else 0,
        "leader_overlap_count": leader_overlap_count,
        "leader_overlap_examples": leader_overlap_examples,
        "parallel_leader_ink_violation_count": len(spacing_errors),
        "parallel_leader_ink_violation_examples": spacing_errors[:12],
        "leader_text_clearance_violation_count": len(text_errors),
        "leader_text_clearance_violation_examples": text_errors[:12],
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
        **presentation_isolation,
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
        or metrics.foreign_presentation_entity_count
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
    hard_leader_crossings = (metrics.leader_self_intersection_count
                            if annotation_leader_crossings_allowed(sheet) else metrics.leader_intersection_count)
    readability -= min(100.0, hard_leader_crossings * 25.0)
    readability -= min(5.0, metrics.approved_leader_crossing_count * .25)
    readability -= min(100.0, metrics.leader_overlap_count * 25.0)
    if metrics.text_count == 0:
        readability = 0.0
    if (
        metrics.colliding_text_count
        or metrics.dimension_geometry_collision_count
        or metrics.dimension_graphics_error_count
        or metrics.small_text_count
        or hard_leader_crossings
        or metrics.leader_overlap_count
        or metrics.parallel_leader_ink_violation_count
        or metrics.leader_text_clearance_violation_count
        or metrics.text_zone_overflow_count
        or metrics.missing_text_contract_count
        or metrics.truncated_schedule_cell_count
        or metrics.unreadable_text_rotation_count
        or metrics.room_label_grid_clearance_violation_count
        or metrics.room_label_callout_clearance_violation_count
        or metrics.room_label_wall_clearance_violation_count
        or metrics.room_label_source_mismatch_count
        or metrics.room_label_fixture_overlap_count
        or metrics.room_label_opening_overlap_count
        or metrics.room_leader_obstacle_overlap_count
        or metrics.room_label_route_overlap_count
        or metrics.room_label_dimension_overlap_count
        or metrics.rcp_device_boundary_overlap_count
        or metrics.rcp_device_annotation_error_count
        or metrics.power_device_boundary_overlap_count
        or metrics.power_device_annotation_error_count
        or metrics.paper_callout_text_collision_count
        or metrics.paper_annotation_viewport_overlap_count
        or metrics.viewport_clipped_entity_count
        or metrics.viewport_outside_printable_area_count
        or metrics.paper_clipped_entity_count
    ):
        readability = 0.0
    if (
        metrics.sld_missing_label_count
        or metrics.sld_symbol_label_overlap_count
        or metrics.sld_wire_label_collision_count
        or metrics.sld_tight_branch_spacing_count
    ):
        readability = 0.0

    sheet_id = str(sheet.get("sheet_id") or "")
    layout = document.layout(sheet_id)
    viewports = list(layout.query("VIEWPORT"))
    plot_style = str(layout.dxf.get("current_style_sheet", ""))
    plot_device = str(layout.dxf.get("plot_configuration_file", ""))
    plot_media = str(layout.dxf.get("paper_size", ""))
    plot_flags = int(layout.dxf.get("plot_layout_flags", 0))
    drafting = 100.0
    if plot_style.casefold() != "scaffold-mono.ctb":
        drafting -= 40.0
    if plot_device.casefold() != "autocad pdf (high quality print).pc3":
        drafting -= 30.0
    expected_paper = expected_sheet_paper_contract(sheet)
    if (expected_paper is None or plot_media != expected_paper[1]
            or any(not math.isclose(actual, expected, abs_tol=1e-6, rel_tol=0.)
                   for actual, expected in zip(
                       (float(layout.dxf.paper_width), float(layout.dxf.paper_height)),
                       expected_paper[0], strict=True))):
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
        or metrics.sld_invalid_symbol_recipe_count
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
    if cad_font_profile_required(package, bundle):
        try:
            verify_cad_font_members(bundle)
        except CadFontReadbackError as error:
            required_keys = {rendered_image_key(str(row.get("file_name") or ""), str(sheet.get("sheet_id") or ""))
                             for row in discipline_files if isinstance(row, Mapping)
                             for sheet in row.get("sheets", []) if isinstance(sheet, Mapping)}
            return {"schema": SCHEMA, "verdict": "FAIL", "minimum_sheet_score": 0.,
                    "minimum_category_score": 0., "required_minimum": MINIMUM_DRAFTING_SCORE,
                    "expected_sheet_count": len(required_keys), "evaluated_sheet_count": 0,
                    "sheets": [], "errors": [str(error)]}
    device_labels: dict[str, str] | None = None
    device_types: dict[str, str] | None = None
    source_devices: list[Mapping[str, Any]] = []
    source_composition: Mapping[str, Any] | None = None
    drawing_meta = manifest.get("drawing_set")
    if isinstance(drawing_meta, Mapping):
        try:
            path = str(drawing_meta["proofs"]["model"])
            content = bundle[path]
            if hashlib.sha256(content).hexdigest() != drawing_meta["proof_hashes"]["model"]:
                raise ValueError("DrawingSet proof hash mismatch for RCP device labels")
            source = json.loads(content)
            device_labels = {}
            device_types = {}
            for row in source["composition"]["devices"]:
                device_id = str(row["id"])
                if device_id in device_labels:
                    raise ValueError(f"Duplicate source device ID: {device_id}")
                device_labels[device_id] = str(row.get("label") or "Source code needs input")
                device_types[device_id] = str(row["device_type"])
            source_devices = source["composition"]["devices"]
            source_composition = source["composition"]
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"Unable to read independent RCP source labels: {exc}")

    for file_row in discipline_files:
        if not isinstance(file_row, Mapping):
            errors.append("CAD discipline contract contains a non-object row")
            continue
        file_name = str(file_row.get("file_name") or "")
        dxf_content = bundle.get(file_name)
        if dxf_content is None:
            errors.append(f"Missing contracted DXF bytes: {file_name}")
            continue
        document = _read_document(dxf_content)
        if file_row.get("discipline") == "electrical":
            assert isinstance(package, Mapping)
            from app.services.generators.cad_truth_gate import _verify_linked_power_overviews
            _verify_linked_power_overviews(document=document, file_name=file_name,
                devices=[row for row in source_devices
                         if row.get("device_type") not in {"light", "light_fixture", "lighting_fixture", "ceiling_light"}
                         and (row.get("properties") or {}).get("render_scope") != "electrical_sld"],
                sheets=[row for row in file_row.get("sheets", [])
                        if isinstance(row, Mapping) and row.get("model_kind") == "power_plan"],
                checks=[], errors=errors, composition=source_composition,
                building_rotation_deg=float((package.get("coordinate_system") or {}).get("building_rotation_deg", 0)))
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
                model = _model_metrics(document, sheet, device_labels, device_types)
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
            for code, count, examples in (
                ("IG-CRIT-TEXT-OVERLAP", metrics.collision_pair_count, metrics.collision_examples),
                ("IG-CRIT-DIMENSION-GEOMETRY", metrics.dimension_geometry_collision_count,
                 metrics.dimension_geometry_collision_examples),
                ("IG-CRIT-DIMENSION-GRAPHICS", metrics.dimension_graphics_error_count,
                 metrics.dimension_graphics_error_examples),
                ("IG-CRIT-POWER-ANNOTATION-GEOMETRY", metrics.power_device_boundary_overlap_count,
                 metrics.power_device_boundary_overlap_examples),
                ("IG-CRIT-POWER-ANNOTATION-TRUTH", metrics.power_device_annotation_error_count,
                 metrics.power_device_annotation_error_examples),
                ("IG-CRIT-TEXT-SIZE", metrics.small_text_count, ("plotted text below 2.5 mm",)),
                ("IG-CRIT-ANCHOR-CROSSING",
                 metrics.leader_self_intersection_count if annotation_leader_crossings_allowed(sheet)
                 else metrics.leader_intersection_count,
                 metrics.leader_self_intersection_examples if annotation_leader_crossings_allowed(sheet)
                 else metrics.leader_intersection_examples),
                ("IG-CRIT-ANCHOR-TRUNK", metrics.leader_overlap_count, metrics.leader_overlap_examples),
                ("IG-CRIT-LEADER-PARALLEL-INK", metrics.parallel_leader_ink_violation_count,
                 metrics.parallel_leader_ink_violation_examples),
                ("IG-CRIT-LEADER-TEXT", metrics.leader_text_clearance_violation_count,
                 metrics.leader_text_clearance_violation_examples),
                ("IG-CRIT-VIEW-CONTAMINATION", metrics.foreign_presentation_entity_count,
                 metrics.foreign_presentation_entity_examples),
            ):
                if count:
                    errors.append(f"{key} {code}: count={count}; examples={list(examples)}")
            sheet_payloads.append(
                {
                    "file_name": file_name,
                    "sheet_id": sheet_id,
                    "image_key": key,
                    "score": score,
                    "category_scores": category_scores,
                    "metrics": asdict(metrics),
                    "presentation_warnings": ([{"code": "CAD-ANNOTATION-CROSSING-APPROVED",
                        "count": metrics.approved_leader_crossing_count,
                        "examples": list(metrics.leader_intersection_examples)}]
                        if metrics.approved_leader_crossing_count else []),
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
