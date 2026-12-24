"""Deterministic, editable fixture contours; not manufacturer shop drawings."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from app.services.sanitary_fixture_profile import (
    PROFILE_ID as PROFILE_ID,
    RECIPE_ID as RECIPE_ID,
    PRELIMINARY_ENVELOPES as PRELIMINARY_ENVELOPES,
    ALIASES as ALIASES,
    canonical_fixture_type as canonical_fixture_type,
    resolve_fixture_presentation as resolve_fixture_presentation,
)


# XDATA remains the immutable export snapshot. These editable fields belong to
# each INSERT. WIDTH_MM and DEPTH_MM describe the drawn reservation, not the SKU.
FIXTURE_ATTRS = {
    "ITEM_ID": "fixture_id", "SOURCE_ID": "source_id", "TAG": "display_id",
    "TYPE": "fixture_type", "MODEL": "model", "FLOOR": "floor_number",
    "ROOM": "room_id", "STATUS": "source_status", "REV": "rev",
    "WIDTH_MM": "footprint_width_mm", "DEPTH_MM": "footprint_depth_mm",
    "FOOTPRINT_STATUS": "footprint_status", "DRAIN_MM": "drain_size_mm",
    "SUPPLY_MM": "supply_size_mm", "VENT_MM": "vent_size_mm",
}
_SYMBOLS = {"water_closet": "WC", "lavatory": "LAV", "kitchen_sink": "SINK",
            "shower": "SHOWER", "floor_drain": "FD"}


def fixture_block_name(fixture_type: str, presentation: Mapping[str, Any]) -> str:
    """One native local shape per kind and exact metric footprint, independent of handedness."""
    symbol = _SYMBOLS[canonical_fixture_type(fixture_type)]

    def dimension(key: str) -> str:
        value = float(presentation[key])
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid fixture footprint {key}")
        # Keep distinct fractional reservations distinct even beyond six significant digits.
        return str(value).removesuffix(".0")

    return f"SC_P_{symbol}_{dimension('width_mm')}x{dimension('depth_mm')}"


def _insert_fixture(space: Any, fixture_type: str, presentation: Mapping[str, Any],
                    center: tuple[float, float], rotation_deg: float, layer: str,
                    xdata: list[tuple[int, Any]]) -> Any:
    from app.services.generators.dxf_instance_attributes import add_properties

    name = fixture_block_name(fixture_type, presentation)
    blocks = space.doc.blocks
    block = blocks.get(name)
    if block is None:
        block = blocks.new(name, base_point=(0, 0))
        # Layer zero, BYLAYER and a local origin let AutoCAD inherit the
        # INSERT's plot properties. Never put room, sheet or item data here.
        draw_fixture_contours(block, fixture_type=fixture_type, presentation=presentation,
                              center=(0., 0.), rotation_deg=0., layer="0", xdata=[])
    instance = space.add_blockref(name, center, dxfattribs={"layer": layer, "rotation": rotation_deg})
    instance.set_xdata("SCAFFOLD", [*xdata, (1000, f"recipe_id={RECIPE_ID}")])
    add_properties(instance, FIXTURE_ATTRS, xdata, float(presentation["width_mm"]), float(presentation["depth_mm"]))
    return instance


def draw_fixture_contours(space: Any, *, fixture_type: str, presentation: Mapping[str, Any],
                          center: tuple[float, float], rotation_deg: float,
                          layer: str, xdata: list[tuple[int, Any]], as_block: bool = False) -> list[Any]:
    """Draw the local contours or place one instance on a document-backed layout."""
    if as_block and getattr(space, "doc", None) is not None:
        return [_insert_fixture(space, fixture_type, presentation, center, rotation_deg, layer, xdata)]
    kind = canonical_fixture_type(fixture_type)
    width, depth = float(presentation["width_mm"]), float(presentation["depth_mm"])
    angle = math.radians(rotation_deg)
    c, s = math.cos(angle), math.sin(angle)
    entities: list[Any] = []

    def point(x: float, y: float) -> tuple[float, float]:
        return (center[0] + x * width * c - y * depth * s,
                center[1] + x * width * s + y * depth * c)

    def tag(entity: Any, role: str) -> None:
        entity.set_xdata("SCAFFOLD", [*xdata, (1000, f"contour_role={role}"),
                                      (1000, f"recipe_id={RECIPE_ID}")])
        entities.append(entity)

    def poly(vertices: list[tuple[float, float, float]], role: str, *, closed: bool = True) -> None:
        transformed = [(*point(x, y), bulge) for x, y, bulge in vertices]
        tag(space.add_lwpolyline(transformed, format="xyb", close=closed,
                                 dxfattribs={"layer": layer}), role)

    def rect(left: float, bottom: float, right: float, top: float, role: str) -> None:
        poly([(left, bottom, 0), (right, bottom, 0), (right, top, 0), (left, top, 0)], role)

    def line(start: tuple[float, float], end: tuple[float, float], role: str) -> None:
        tag(space.add_line(point(*start), point(*end), dxfattribs={"layer": layer}), role)

    def oval(left: float, bottom: float, right: float, top: float, role: str) -> None:
        # Quarter-arc contours are native bulged polylines, not raster decoration.
        radius = min((right - left) * width, (top - bottom) * depth) * 0.49
        rx, ry = radius / width, radius / depth
        q = math.tan(math.pi / 8)
        poly([(left + rx, bottom, 0), (right - rx, bottom, q),
              (right, bottom + ry, 0), (right, top - ry, q),
              (right - rx, top, 0), (left + rx, top, q),
              (left, top - ry, 0), (left, bottom + ry, q)], role)

    # The existing route endpoint/reference stays at the exact source anchor.
    tag(space.add_circle(center, min(width, depth) * 0.075,
                         dxfattribs={"layer": layer}), "source_connection_reference")
    if kind == "water_closet":
        oval(-0.5, -0.5, 0.5, 0.25, "bowl_outer")
        oval(-0.36, -0.38, 0.36, 0.15, "seat_inner")
        rect(-0.5, 0.25, 0.5, 0.5, "cistern")
        line((0.25, 0.40), (0.38, 0.40), "flush_mark")
    elif kind in {"lavatory", "kitchen_sink"}:
        oval(-0.5, -0.5, 0.5, 0.5, "rim_outer")
        oval(-0.36, -0.35, 0.36, 0.27, "bowl_inner")
        line((0, 0.44), (0, 0.28), "tap_stem")
        line((-0.08, 0.36), (0.08, 0.36), "tap_handle")
        if kind == "kitchen_sink":
            line((-0.43, -0.22), (-0.43, 0.22), "sink_rim_mark")
    elif kind == "shower":
        rect(-0.5, -0.5, 0.5, 0.5, "tray")
        line((0, 0.5), (0, 0.29), "shower_arm")
        head_center = point(0, 0.29)
        tag(space.add_arc(head_center, min(width, depth) * 0.10,
                          start_angle=180 + rotation_deg, end_angle=360 + rotation_deg,
                          dxfattribs={"layer": layer}), "shower_head")
        for x in (-0.06, 0, 0.06):
            line((x, 0.18), (x, 0.11), "spray_notation")
    elif kind == "floor_drain":
        rect(-0.5, -0.5, 0.5, 0.5, "grating_frame")
        for value in (-0.25, 0.25):
            line((value, -0.5), (value, 0.5), "grating")
            line((-0.5, value), (0.5, value), "grating")
    else:
        raise ValueError(f"Unsupported sanitary contour: {kind}")
    return entities
