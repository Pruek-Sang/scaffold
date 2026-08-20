"""DXF generator for convention-compliant floor plan drawings."""

from __future__ import annotations

import io
import logging
import math
import hashlib
import zipfile
import json
import uuid
from datetime import datetime, timezone
from typing import Any

import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.lldxf.const import DXFTableEntryError
from ezdxf.math import Vec2

from app.services.calculators.layout_engine import generate_layout
from app.services.calculators.opening_layout import (
    evaluate_circulation_connections,
)
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)
from app.services.generators.cross_artifact_verifier import (
    build_cross_artifact_verdict,
)
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    SYMBOL_REGISTRY,
    get_electrical_symbol,
)
from app.services.generators.drawing_sheet_scorecard import (
    build_auxiliary_sheet_scorecards,
)
from app.services.generators.dim_label_map_emit import build_dim_label_map
from app.services.generators.dxf_architectural_views import (
    ArchitecturalSheetView,
    draw_electrical_sld_view,
    draw_reflected_ceiling_view,
    draw_roof_plan_view,
    draw_sanitary_riser_view,
    draw_site_plan_view,
)
from app.services.generators.electrical_models import (
    ElectricalTopologyModel,
    build_electrical_models,
)
from app.services.generators.dxf_section_elevation_views import (
    draw_elevation_views,
    draw_section_views,
)
from app.services.generators.drawing_conventions import (
    A3_LANDSCAPE_MM,
    APPID_SCAFFOLD,
    CANONICAL_LAYER_SPECS,
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    LEGACY_LAYER_NAMES,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    canonical_sanitary_pipe_type,
    coerce_uuid,
    expand_plan_bounds_for_sheet_evidence,
    extract_orientation,
    floor_plan_drawing_title,
    floor_plan_sheet_number,
    north_arrow_rotation_deg,
    safe_float,
    safe_int,
    select_plan_drawing_scale,
    xdata_strings,
)

logger = logging.getLogger("scaffold.generators.dxf")


def _normalize_source_status(raw: str | None) -> str:
    """Normalize source_status to spec §5.2.2 values.

    Accepts legacy 'db_verified' → 'verified'.
    Returns 'needs_data' for None/empty/unknown.
    """
    if not raw:
        return "needs_data"
    if raw == "db_verified":
        return "verified"
    if raw in ("verified", "preliminary", "needs_data"):
        return raw
    return "needs_data"


def _manifest_status_for_rows(rows: list[Any]) -> str:
    """Summarize persisted discipline rows without upgrading their evidence."""
    if not rows:
        return "needs_data"
    raw_statuses = {
        str(
            getattr(row, "source_status", None)
            or (row.get("source_status") if isinstance(row, dict) else None)
            or "needs_data"
        ).lower()
        for row in rows
    }
    trusted = {"engineer_verified", "verified"}
    preliminary = {
        "calculated",
        "derived_preliminary",
        "preliminary",
        "profile_default",
        "user_provided",
    }
    if raw_statuses <= trusted:
        return "verified"
    if raw_statuses <= trusted | preliminary:
        return "preliminary"
    return "needs_data"


def _is_vertical_sanitary_riser(route: Any) -> bool:
    """Keep inter-floor plumbing out of a two-dimensional floor-plan viewport."""
    get_value = (
        route.get
        if isinstance(route, dict)
        else lambda key, default=None: getattr(route, key, default)
    )
    direction = str(get_value("direction_label", "") or "").strip().lower()
    if direction == "vertical riser":
        return True
    start_floor = get_value("start_floor_number")
    end_floor = get_value("end_floor_number")
    try:
        return (
            start_floor is not None
            and end_floor is not None
            and int(start_floor) != int(end_floor)
        )
    except (TypeError, ValueError):
        return False


def _requires_per_floor_riser_sheet(route: Any) -> bool:
    """Keep direct persisted risers available in every standalone floor file."""
    if not _is_vertical_sanitary_riser(route):
        return False
    source_ref = (
        route.get("source_ref")
        if isinstance(route, dict)
        else getattr(route, "source_ref", None)
    )
    if not isinstance(source_ref, dict):
        return False
    return source_ref.get("source_table") != "scaffold.sanitary_route_model"


def _floor_discipline_source_status(
    input_data: GeneratorInput,
    floor_number: int,
    architecture_status: str,
) -> dict[str, str]:
    composition = input_data.dxf_composition
    if composition is None:
        return {
            "architecture": architecture_status,
            "electrical": "needs_data",
            "sanitary": "needs_data",
            "civil": "needs_data",
        }
    devices = [
        device
        for device in composition.devices
        if device.floor_number in {None, floor_number}
    ]
    routes = [
        route
        for route in composition.routes
        if route.floor_number in {None, floor_number}
    ]
    fixtures = [
        fixture
        for fixture in composition.fixtures
        if fixture.floor_number in {None, floor_number}
    ]
    has_civil_geometry = bool(
        composition.site_boundary or composition.roof or composition.footings
    )
    return {
        "architecture": architecture_status,
        "electrical": _manifest_status_for_rows(devices),
        "sanitary": _manifest_status_for_rows([*fixtures, *routes]),
        "civil": "preliminary" if has_civil_geometry else "needs_data",
    }


def _floor_circulation_evidence(floor: Any) -> dict[str, int | str]:
    room_ids = [
        uuid.UUID(str(_item_value(room, "id")))
        for room in floor.rooms
        if _item_value(room, "id")
    ]
    connections: list[tuple[uuid.UUID, uuid.UUID]] = []
    for opening in floor.openings:
        if str(_item_value(opening, "opening_type", "")).lower() != "door":
            continue
        room_id = _item_value(opening, "room_id")
        connects_to = _item_value(opening, "connects_to_room_id")
        if room_id and connects_to:
            connections.append((uuid.UUID(str(room_id)), uuid.UUID(str(connects_to))))
    evidence = evaluate_circulation_connections(room_ids, connections)
    return {
        "status": evidence.status,
        "room_count": evidence.room_count,
        "connected_room_count": evidence.connected_room_count,
        "component_count": evidence.component_count,
    }


class _TempFloorLayout:
    """Lightweight floor layout data for model-notes drawing."""

    __slots__ = ("floor_name", "floor_number")

    def __init__(self, name: str, number: int) -> None:
        self.floor_name = name
        self.floor_number = number


class CompositeAssembler:
    """Manages the creation and configuration of a single composite DXF drawing."""

    def __init__(self) -> None:
        self.doc = ezdxf.new(dxfversion="AC1024")
        self.doc.header["$INSUNITS"] = 4  # millimeters
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LIMMIN"] = (0.0, 0.0)
        self.doc.header["$LIMMAX"] = A3_LANDSCAPE_MM
        self.msp = self.doc.modelspace()

        self._ensure_appid()
        self._ensure_linetypes()
        self._ensure_layers()
        self._ensure_dimstyles()
        self._ensure_blocks()

    def _ensure_appid(self) -> None:
        try:
            self.doc.appids.get(APPID_SCAFFOLD)
        except DXFTableEntryError:
            self.doc.appids.new(APPID_SCAFFOLD)

    # ── SCAFFOLD DIMSTYLE definitions (Hardening §6) ──────────────────
    SCAFFOLD_DIMSTYLE_DEFS: dict[str, dict[str, float | int | str]] = {
        "SCAFFOLD-DIM-PLAN-1-50": {
            "dimscale": 50,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-75": {
            "dimscale": 75,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-100": {
            "dimscale": 100,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-150": {
            "dimscale": 150,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-200": {
            "dimscale": 200,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-250": {
            "dimscale": 250,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-500": {
            "dimscale": 500,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-50": {
            "dimscale": 50,
            "dimtxt": 2.5,
            "dimasz": 3.0,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "CLOSEDFILLED",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-100": {
            "dimscale": 100,
            "dimtxt": 2.5,
            "dimasz": 3.0,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "CLOSEDFILLED",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-DETAIL-1-20": {
            "dimscale": 20,
            "dimtxt": 1.8,
            "dimasz": 1.8,
            "dimexo": 0.5,
            "dimexe": 1.0,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
    }

    def _ensure_dimstyles(self) -> None:
        """Create SCAFFOLD DIMSTYLE entries per Hardening §6 table."""
        from ezdxf import ARROWS

        for dim_name, attrs in self.SCAFFOLD_DIMSTYLE_DEFS.items():
            try:
                _ = self.doc.dimstyles.get(dim_name)
                continue  # already exists
            except DXFTableEntryError:
                pass
            dimstyle = self.doc.dimstyles.new(dim_name)
            for key, value in attrs.items():
                if key == "dimblk":
                    arrow_name = str(value)
                    # CLOSEDFILLED is the default AutoCAD arrow (empty string in dimblk)
                    if arrow_name == "CLOSEDFILLED":
                        dimstyle.dxf.dimblk = ""
                    else:
                        # Register the arrow block so the block handle can be resolved
                        ARROWS.create_block(self.doc.blocks, arrow_name)
                        dimstyle.dxf.dimblk = arrow_name
                else:
                    setattr(dimstyle.dxf, key, value)

    SCAFFOLD_LINETYPE_DEFS: dict[str, dict[str, Any]] = {
        "CENTER": {
            "description": "Center ____ _ ____",
            "pattern": [2.0, 1.25, -0.25, 0.25, -0.25],
        },
        "DASHED": {
            "description": "Dashed __ __ __ __ __",
            "pattern": [0.75, 0.5, -0.25],
        },
        "DASHED2": {
            "description": "Dashed (2x) __ __ __ __",
            "pattern": [1.5, 1.0, -0.5],
        },
        "HIDDEN": {
            "description": "Hidden __ __ __ __ __",
            "pattern": [0.375, 0.25, -0.125],
        },
    }

    def _ensure_linetypes(self) -> None:
        for lt_name, lt_attrs in self.SCAFFOLD_LINETYPE_DEFS.items():
            try:
                self.doc.linetypes.get(lt_name)
            except DXFTableEntryError:
                # ezdxf consumes the pattern values from dxfattribs. Keep the
                # class-level contract immutable across repeated export jobs.
                self.doc.linetypes.new(lt_name, dxfattribs=dict(lt_attrs))

    def _ensure_layers(self) -> None:
        for spec in CANONICAL_LAYER_SPECS:
            # ezdxf auto-creates "Defpoints" — handle both names
            if spec.name == "DEFPOINTS":
                try:
                    layer = self.doc.layers.get("Defpoints")
                    layer.dxf.color = spec.color
                    layer.dxf.lineweight = spec.lineweight
                    layer.description = spec.description
                except DXFTableEntryError:
                    pass
                continue
            try:
                layer = self.doc.layers.get(spec.name)
                layer.dxf.color = spec.color
                layer.dxf.linetype = spec.linetype
            except DXFTableEntryError:
                layer = self.doc.layers.new(
                    name=spec.name,
                    dxfattribs={"color": spec.color, "linetype": spec.linetype},
                )
            layer.dxf.lineweight = spec.lineweight
            if spec.name == "X-VPORT":
                layer.dxf.plot = 0
            layer.description = spec.description

    TITLEBLOCK_FIELD_DEFS: list[tuple[str, str, float, float, float]] = [
        # (tag, prompt, x_mm, y_mm, height_mm)
        ("PROJECT_CODE", "Project Code?", 8.0, 67.0, 3.0),
        ("PROJECT_NAME", "Project Name?", 8.0, 60.0, 3.5),
        ("SHEET_NUMBER", "Sheet Number?", 8.0, 53.0, 3.0),
        ("DRAWING_TITLE", "Drawing Title?", 8.0, 46.0, 3.5),
        ("SCALE", "Drawing Scale?", 8.0, 39.0, 3.0),
        ("DATE", "Date?", 8.0, 32.0, 3.0),
        ("AUDIT_TAG", "Audit Tag?", 8.0, 25.0, 2.5),
        ("DESIGN_RUN_ID", "Design Run ID?", 8.0, 19.0, 2.5),
        ("EXPORT_ID", "Export ID?", 8.0, 13.0, 2.5),
        ("SOURCE_STATUS", "Source Status?", 8.0, 7.0, 2.5),
        ("LOD_STATUS", "LOD Status?", 100.0, 67.0, 3.0),
    ]

    def _create_title_block_def(self) -> None:
        """Create the SCAFFOLD-TITLEBLOCK block with ATTDEF fields (Hardening §7)."""
        if self.doc.blocks.get("SCAFFOLD-TITLEBLOCK") is not None:
            return
        tbw = TITLE_BLOCK_WIDTH_MM
        tbh = TITLE_BLOCK_HEIGHT_MM
        blk = self.doc.blocks.new("SCAFFOLD-TITLEBLOCK")
        # Frame rectangle on X-TBLK (paperspace mm, lineweight 35)
        blk.add_lwpolyline(
            [
                (0, 0),
                (tbw, 0),
                (tbw, tbh),
                (0, tbh),
            ],
            close=True,
            dxfattribs={"layer": "X-TBLK"},
        )
        for tag, prompt, x, y, height in self.TITLEBLOCK_FIELD_DEFS:
            blk.add_attdef(
                tag=tag,
                insert=(x, y),
                text="",
                dxfattribs={
                    "layer": "X-TBLK",
                    "height": height,
                    "tag": tag,
                    "prompt": prompt,
                },
            )

    def _ensure_blocks(self) -> None:
        if self.doc.blocks.get("DOOR") is None:
            door_block = self.doc.blocks.new("DOOR")
            door_block.add_line((0, 0), (0, 500), dxfattribs={"layer": "0"})
            door_block.add_line((0, 500), (500, 500), dxfattribs={"layer": "0"})
            door_block.add_arc(
                center=(0, 0),
                radius=500,
                start_angle=0,
                end_angle=90,
                dxfattribs={"layer": "0"},
            )

        if self.doc.blocks.get("WINDOW") is None:
            win_block = self.doc.blocks.new("WINDOW")
            win_block.add_line((-300, 0), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 0), (-300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 100), (300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((300, 100), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 50), (300, 50), dxfattribs={"layer": "0"})

        symbol_scale = DXF_SYMBOL_UNIT_MM
        for definition in SYMBOL_REGISTRY.values():
            if self.doc.blocks.get(definition.dxf_block_name) is not None:
                continue
            block = self.doc.blocks.new(definition.dxf_block_name)
            for primitive in definition.primitives:
                if primitive.kind == "line" and len(primitive.points) == 2:
                    start, end = primitive.points
                    block.add_line(
                        (start[0] * symbol_scale, start[1] * symbol_scale),
                        (end[0] * symbol_scale, end[1] * symbol_scale),
                        dxfattribs={"layer": "0"},
                    )
                elif primitive.kind == "circle":
                    block.add_circle(
                        (0.0, 0.0),
                        primitive.radius * symbol_scale,
                        dxfattribs={"layer": "0"},
                    )
                elif primitive.kind == "rect":
                    half_width = primitive.width * symbol_scale / 2.0
                    half_height = primitive.height * symbol_scale / 2.0
                    block.add_lwpolyline(
                        (
                            (-half_width, -half_height),
                            (half_width, -half_height),
                            (half_width, half_height),
                            (-half_width, half_height),
                        ),
                        close=True,
                        dxfattribs={"layer": "0"},
                    )
                else:
                    raise ValueError(
                        f"Unsupported DXF electrical primitive {primitive.kind!r}."
                    )

        self._create_title_block_def()

    def add_anchor(
        self,
        point: tuple[float, float],
        audit_tag: str,
        floor_number: int,
        project_id: str,
        spec_id: str,
        design_run_id: str,
        export_id: str,
    ) -> None:
        """Add a DEFPOINTS anchor entity with metadata lineage XDATA."""
        marker = self.msp.add_point(point, dxfattribs={"layer": "A-ANNO"})
        marker.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, audit_tag),
                (1000, f"floor:{floor_number}"),
                (1000, f"project_id:{project_id}"),
                (1000, f"spec_id:{spec_id}"),
                (1000, f"design_run_id:{design_run_id}"),
                (1000, f"export_id:{export_id}"),
            ],
        )

    def write_buffer(self) -> bytes:
        buf = io.StringIO()
        self.doc.write(buf)
        return buf.getvalue().encode("utf-8")


def _wall_key(value: Any) -> str:
    return str(value or "")


def _item_value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _spec_number(spec_json: dict[str, Any], *path: str) -> float | None:
    value: Any = spec_json
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    if isinstance(value, dict) and "value" in value:
        value = value["value"]
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _room_boundary_points_mm(room: Any) -> list[tuple[float, float]]:
    raw_vertices = _item_value(room, "boundary_vertices", []) or []
    points: list[tuple[float, float]] = []
    for vertex in raw_vertices:
        if isinstance(vertex, dict):
            x_mm = vertex.get("x_mm", vertex.get("x", 0.0))
            y_mm = vertex.get("y_mm", vertex.get("y", 0.0))
        else:
            x_mm, y_mm = vertex[0], vertex[1]
        points.append((safe_float(x_mm, 0.0), safe_float(y_mm, 0.0)))
    if len(points) >= 3:
        return points

    x_m = safe_float(_item_value(room, "x", 0.0), 0.0)
    y_m = safe_float(_item_value(room, "y", 0.0), 0.0)
    width_m = safe_float(
        _item_value(room, "width_m", _item_value(room, "width")),
        0.0,
    )
    length_m = safe_float(
        _item_value(room, "length_m", _item_value(room, "length")),
        0.0,
    )
    if width_m <= 0 or length_m <= 0:
        raise ValueError(
            f"Room {_item_value(room, 'id', '')} has no positive source "
            "dimensions or persisted boundary"
        )
    x_mm = x_m * 1000.0
    y_mm = y_m * 1000.0
    width_mm = width_m * 1000.0
    length_mm = length_m * 1000.0
    return [
        (x_mm, y_mm),
        (x_mm + width_mm, y_mm),
        (x_mm + width_mm, y_mm + length_mm),
        (x_mm, y_mm + length_mm),
    ]


_COMPACT_ROOM_LABELS = {
    "bathroom": "Bath",
    "dining_room": "Dining",
    "hallway": "Hall",
    "living_room": "Living",
    "utility": "Utility",
}


def _room_label_for_width(room_name: str, room_type: str, width_mm: float) -> str:
    """Keep narrow-room labels readable without changing the source room name."""
    normalized_type = room_type.casefold().replace("-", "_").replace(" ", "_")
    estimated_width = max(len(room_name), 1) * 0.62 * 180.0
    if estimated_width <= max(width_mm - 360.0, 240.0):
        return room_name

    compact = _COMPACT_ROOM_LABELS.get(normalized_type)
    if compact is None:
        return room_name
    numeric_suffix = "".join(
        character for character in room_name if character.isdigit()
    )
    return f"{compact} {numeric_suffix}".strip()


def _floor_bounds_mm(floor: Any) -> tuple[float, float, float, float]:
    points: list[tuple[float, float]] = []
    for room in floor.rooms:
        points.extend(_room_boundary_points_mm(room))
    for wall in floor.wall_segments:
        points.extend(
            [
                (
                    float(wall.get("start_x_mm", 0.0)),
                    float(wall.get("start_y_mm", 0.0)),
                ),
                (
                    float(wall.get("end_x_mm", 0.0)),
                    float(wall.get("end_y_mm", 0.0)),
                ),
            ]
        )
    if not points:
        return 0.0, 0.0, 10000.0, 10000.0
    min_x = min(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_x = max(point[0] for point in points)
    max_y = max(point[1] for point in points)
    if max_x - min_x <= 0.01 or max_y - min_y <= 0.01:
        raise ValueError(f"Floor {floor.floor_number} has degenerate geometry bounds")
    return min_x, min_y, max_x, max_y


def _floor_bounds_source_path(floor: Any, axis: str) -> str:
    """Describe the persisted coordinate collection used for an overall dim."""
    if any(_item_value(room, "boundary_vertices", []) for room in floor.rooms):
        coordinate = "x_m" if axis == "width" else "y_m"
        return (
            f"dxf_composition.floors[{floor.floor_number}]."
            f"rooms[*].boundary_vertices[*].{coordinate}:max-min"
        )
    if floor.wall_segments:
        coordinate = "x_mm" if axis == "width" else "y_mm"
        return (
            f"dxf_composition.floors[{floor.floor_number}]."
            f"wall_segments[*].start/end_{coordinate}:max-min"
        )
    coordinate = "x+width_m" if axis == "width" else "y+length_m"
    return f"dxf_composition.floors[{floor.floor_number}].rooms[*].{coordinate}:max-min"


def _sheet_model_bounds(
    bounds: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """Include generated dimensions, grids, north arrow, and notes in a sheet."""
    return expand_plan_bounds_for_sheet_evidence(bounds)


def _select_drawing_scale(
    bounds: tuple[float, float, float, float],
    *,
    viewport_width_mm: float = 400.0,
    viewport_height_mm: float = 187.0,
) -> int:
    """Select the smallest supported scale that fits the source model bounds."""
    return int(
        select_plan_drawing_scale(
            bounds,
            viewport_width_mm=viewport_width_mm,
            viewport_height_mm=viewport_height_mm,
        )
    )


def _wall_geometry(
    wall: dict[str, Any],
) -> tuple[tuple[float, float], tuple[float, float], float, float, float]:
    start = (
        float(wall.get("start_x_mm", 0.0)),
        float(wall.get("start_y_mm", 0.0)),
    )
    end = (
        float(wall.get("end_x_mm", 0.0)),
        float(wall.get("end_y_mm", 0.0)),
    )
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 0.01:
        raise ValueError(f"Wall {_wall_key(wall.get('id'))} has zero length")
    return start, end, length, dx / length, dy / length


def _point_on_wall(wall: dict[str, Any], distance_mm: float) -> tuple[float, float]:
    start, _end, length, ux, uy = _wall_geometry(wall)
    clamped = min(max(distance_mm, 0.0), length)
    return start[0] + (ux * clamped), start[1] + (uy * clamped)


def _project_point_to_wall(wall: dict[str, Any], point: tuple[float, float]) -> float:
    start, _end, length, ux, uy = _wall_geometry(wall)
    projected = ((point[0] - start[0]) * ux) + ((point[1] - start[1]) * uy)
    return min(max(projected, 0.0), length)


def _opening_span(wall: dict[str, Any], opening: dict[str, Any]) -> tuple[float, float]:
    _start, _end, length, _ux, _uy = _wall_geometry(wall)
    span_start = min(
        max(float(opening.get("position_along_wall_mm", 0.0)), 0.0),
        length,
    )
    span_end = min(
        span_start + max(float(opening.get("width_mm", 0.0)), 0.0),
        length,
    )
    return span_start, span_end


def _solid_wall_intervals(
    length_mm: float, opening_spans: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    merged: list[list[float]] = []
    for start, end in sorted(opening_spans):
        clipped_start = min(max(start, 0.0), length_mm)
        clipped_end = min(max(end, clipped_start), length_mm)
        if clipped_end - clipped_start <= 0.01:
            continue
        if merged and clipped_start <= merged[-1][1] + 0.01:
            merged[-1][1] = max(merged[-1][1], clipped_end)
        else:
            merged.append([clipped_start, clipped_end])

    intervals: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in merged:
        if start - cursor > 0.01:
            intervals.append((cursor, start))
        cursor = max(cursor, end)
    if length_mm - cursor > 0.01:
        intervals.append((cursor, length_mm))
    return intervals


class WallContributor:
    """Draw persisted wall faces and cut source-backed opening gaps."""

    def _opening_spans_by_wall(
        self,
        walls: list[dict[str, Any]],
        openings: list[dict[str, Any]],
    ) -> dict[str, list[tuple[float, float]]]:
        walls_by_id = {_wall_key(wall.get("id")): wall for wall in walls}
        spans: dict[str, list[tuple[float, float]]] = {}
        for opening in openings:
            host_id = _wall_key(opening.get("host_wall_segment_id"))
            host = walls_by_id.get(host_id)
            if host is None:
                logger.warning(
                    "Skipping wall gap for opening %s without host wall %s",
                    opening.get("id"),
                    host_id,
                )
                continue
            host_span = _opening_span(host, opening)
            spans.setdefault(host_id, []).append(host_span)

            adjacent_id = _wall_key(host.get("adjacent_wall_segment_id"))
            adjacent = walls_by_id.get(adjacent_id)
            if adjacent is None:
                continue
            first_point = _point_on_wall(host, host_span[0])
            second_point = _point_on_wall(host, host_span[1])
            projected = sorted(
                (
                    _project_point_to_wall(adjacent, first_point),
                    _project_point_to_wall(adjacent, second_point),
                )
            )
            spans.setdefault(adjacent_id, []).append((projected[0], projected[1]))
        return spans

    def contribute(
        self,
        msp: Any,
        walls: list[dict[str, Any]],
        openings: list[dict[str, Any]],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        spans_by_wall = self._opening_spans_by_wall(walls, openings)
        drawn_geometry: set[tuple[tuple[float, float], tuple[float, float], float]] = (
            set()
        )
        for wall in walls:
            wall_id = _wall_key(wall.get("id"))
            start, end, length, ux, uy = _wall_geometry(wall)
            thickness = max(float(wall.get("thickness_mm", 150.0)), 20.0)
            canonical_endpoints = tuple(
                sorted(
                    (
                        (round(start[0], 3), round(start[1], 3)),
                        (round(end[0], 3), round(end[1], 3)),
                    )
                )
            )
            geometry_key = (
                canonical_endpoints[0],
                canonical_endpoints[1],
                round(thickness, 3),
            )
            if geometry_key in drawn_geometry:
                continue
            drawn_geometry.add(geometry_key)
            nx, ny = -uy, ux
            xdata = xdata_strings(
                "WALL",
                f"wall_id={wall_id}",
                f"room_id={_wall_key(wall.get('room_id'))}",
                (f"adjacent_wall_id={_wall_key(wall.get('adjacent_wall_segment_id'))}"),
                f"source_status={wall.get('status') or 'needs_data'}",
                audit_tag,
            )
            for interval_start, interval_end in _solid_wall_intervals(
                length, spans_by_wall.get(wall_id, [])
            ):
                center_start = (
                    offset_x + start[0] + (ux * interval_start),
                    offset_y + start[1] + (uy * interval_start),
                )
                center_end = (
                    offset_x + start[0] + (ux * interval_end),
                    offset_y + start[1] + (uy * interval_end),
                )
                half = thickness / 2.0
                first_start = (
                    center_start[0] + (nx * half),
                    center_start[1] + (ny * half),
                )
                first_end = (
                    center_end[0] + (nx * half),
                    center_end[1] + (ny * half),
                )
                second_start = (
                    center_start[0] - (nx * half),
                    center_start[1] - (ny * half),
                )
                second_end = (
                    center_end[0] - (nx * half),
                    center_end[1] - (ny * half),
                )
                for line_start, line_end in (
                    (first_start, first_end),
                    (first_end, second_end),
                    (second_end, second_start),
                    (second_start, first_start),
                ):
                    entity = msp.add_line(
                        line_start,
                        line_end,
                        dxfattribs={"layer": "A-WALL"},
                    )
                    entity.set_xdata(APPID_SCAFFOLD, xdata)


class OpeningContributor:
    """Draw source-backed doors and windows on their persisted host walls."""

    def contribute(
        self,
        msp: Any,
        openings: list[dict[str, Any]],
        walls: list[dict[str, Any]],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        walls_by_id = {_wall_key(wall.get("id")): wall for wall in walls}
        for op in openings:
            host_id = _wall_key(op.get("host_wall_segment_id"))
            host = walls_by_id.get(host_id)
            if host is None:
                logger.warning(
                    "Skipping opening %s without persisted host wall %s",
                    op.get("id"),
                    host_id,
                )
                continue
            span_start, span_end = _opening_span(host, op)
            if span_end - span_start <= 0.01:
                logger.warning("Skipping zero-width opening %s", op.get("id"))
                continue
            _start, _end, _length, ux, uy = _wall_geometry(host)
            nx, ny = -uy, ux
            first = _point_on_wall(host, span_start)
            second = _point_on_wall(host, span_end)
            first = (first[0] + offset_x, first[1] + offset_y)
            second = (second[0] + offset_x, second[1] + offset_y)
            op_type = str(op.get("opening_type", "opening")).lower()
            xdata = xdata_strings(
                "OPENING",
                f"opening_id={op.get('id')}",
                f"host_wall_id={host_id}",
                f"room_id={_wall_key(op.get('room_id'))}",
                f"source_status={op.get('status') or 'needs_data'}",
                audit_tag,
            )

            if op_type == "door":
                swing_side = str(op.get("swing_side") or "left").lower()
                swing_direction = str(op.get("swing_direction") or "inward").lower()
                hinge = first if swing_side != "right" else second
                closed_end = second if swing_side != "right" else first
                swing_sign = 1.0 if swing_direction != "outward" else -1.0
                leaf_end = (
                    hinge[0] + (nx * (span_end - span_start) * swing_sign),
                    hinge[1] + (ny * (span_end - span_start) * swing_sign),
                )
                threshold = msp.add_line(first, second, dxfattribs={"layer": "A-DOOR"})
                leaf = msp.add_line(hinge, leaf_end, dxfattribs={"layer": "A-DOOR"})
                for entity in (threshold, leaf):
                    entity.set_xdata(APPID_SCAFFOLD, xdata)

                closed_angle = (
                    math.degrees(
                        math.atan2(closed_end[1] - hinge[1], closed_end[0] - hinge[0])
                    )
                    % 360.0
                )
                open_angle = (
                    math.degrees(
                        math.atan2(leaf_end[1] - hinge[1], leaf_end[0] - hinge[0])
                    )
                    % 360.0
                )
                start_angle, end_angle = sorted((closed_angle, open_angle))
                if end_angle - start_angle > 180.0:
                    start_angle, end_angle = end_angle, start_angle + 360.0
                arc = msp.add_arc(
                    hinge,
                    radius=span_end - span_start,
                    start_angle=start_angle,
                    end_angle=end_angle,
                    dxfattribs={"layer": "A-DOOR"},
                )
                arc.set_xdata(APPID_SCAFFOLD, xdata)
                continue

            layer = "A-WIND" if op_type == "window" else "A-DOOR"
            thickness = max(float(host.get("thickness_mm", 150.0)), 20.0)
            for normal_offset in (-thickness / 3.0, 0.0, thickness / 3.0):
                line = msp.add_line(
                    (
                        first[0] + (nx * normal_offset),
                        first[1] + (ny * normal_offset),
                    ),
                    (
                        second[0] + (nx * normal_offset),
                        second[1] + (ny * normal_offset),
                    ),
                    dxfattribs={"layer": layer},
                )
                line.set_xdata(APPID_SCAFFOLD, xdata)


class ArchitecturalDetailContributor:
    """Draw room-type plan symbols as an editable preliminary CAD baseline.

    These entities improve plan readability but never become quantity or
    engineering sources. Their XDATA marks that boundary explicitly.
    """

    @staticmethod
    def _rect(
        msp: Any,
        x: float,
        y: float,
        width: float,
        height: float,
        xdata: list[tuple[int, str]],
    ) -> int:
        entity = msp.add_lwpolyline(
            [
                (x, y),
                (x + width, y),
                (x + width, y + height),
                (x, y + height),
            ],
            close=True,
            dxfattribs={"layer": "A-FIXT"},
        )
        entity.set_xdata(APPID_SCAFFOLD, xdata)
        return 1

    @staticmethod
    def _line(
        msp: Any,
        start: tuple[float, float],
        end: tuple[float, float],
        xdata: list[tuple[int, str]],
    ) -> int:
        entity = msp.add_line(start, end, dxfattribs={"layer": "A-FIXT"})
        entity.set_xdata(APPID_SCAFFOLD, xdata)
        return 1

    @staticmethod
    def _circle(
        msp: Any,
        center: tuple[float, float],
        radius: float,
        xdata: list[tuple[int, str]],
    ) -> int:
        entity = msp.add_circle(
            center,
            radius=max(radius, 20.0),
            dxfattribs={"layer": "A-FIXT"},
        )
        entity.set_xdata(APPID_SCAFFOLD, xdata)
        return 1

    def contribute(
        self,
        msp: Any,
        *,
        room_type: str,
        room_id: str,
        rx: float,
        ry: float,
        rw: float,
        rh: float,
        audit_tag: str,
    ) -> int:
        normalized = room_type.casefold().replace("-", "_").replace(" ", "_")
        if min(rw, rh) < 900.0:
            return 0
        xdata = xdata_strings(
            "ARCH_DETAIL",
            f"room_id={room_id}",
            f"room_type={normalized}",
            "source_status=derived_preliminary",
            "quantity_source=false",
            audit_tag,
        )
        margin = min(max(min(rw, rh) * 0.08, 120.0), 320.0)
        count = 0

        if "bed" in normalized:
            bed_w = min(max(rw * 0.50, 900.0), 1800.0)
            bed_h = min(max(rh * 0.56, 1400.0), 2100.0)
            bx = rx + (rw - bed_w) / 2.0
            by = ry + (rh - bed_h) / 2.0
            count += self._rect(msp, bx, by, bed_w, bed_h, xdata)
            count += self._line(msp, (bx, by + bed_h), (bx + bed_w, by + bed_h), xdata)
            pillow_gap = bed_w * 0.08
            pillow_w = (bed_w - pillow_gap * 3.0) / 2.0
            pillow_h = min(360.0, bed_h * 0.18)
            count += self._rect(
                msp,
                bx + pillow_gap,
                by + bed_h - pillow_h - pillow_gap,
                pillow_w,
                pillow_h,
                xdata,
            )
            count += self._rect(
                msp,
                bx + pillow_gap * 2.0 + pillow_w,
                by + bed_h - pillow_h - pillow_gap,
                pillow_w,
                pillow_h,
                xdata,
            )
            return count

        if any(token in normalized for token in ("bath", "toilet", "wc")):
            zone_w = max(rw - (margin * 2.0), 600.0)
            zone_h = max(rh - (margin * 2.0), 600.0)
            toilet_center = (
                rx + margin + zone_w * 0.22,
                ry + margin + zone_h * 0.28,
            )
            count += self._circle(
                msp,
                toilet_center,
                min(zone_w, zone_h) * 0.10,
                xdata,
            )
            count += self._rect(
                msp,
                toilet_center[0] - min(zone_w * 0.11, 180.0),
                toilet_center[1] + min(zone_h * 0.10, 180.0),
                min(zone_w * 0.22, 360.0),
                min(zone_h * 0.12, 220.0),
                xdata,
            )
            shower_size = min(zone_w * 0.34, zone_h * 0.34, 900.0)
            shower_x = rx + rw - margin - shower_size
            shower_y = ry + margin
            count += self._rect(
                msp, shower_x, shower_y, shower_size, shower_size, xdata
            )
            count += self._line(
                msp,
                (shower_x, shower_y),
                (shower_x + shower_size, shower_y + shower_size),
                xdata,
            )
            count += self._line(
                msp,
                (shower_x + shower_size, shower_y),
                (shower_x, shower_y + shower_size),
                xdata,
            )
            vanity_w = min(zone_w * 0.30, 700.0)
            vanity_h = min(zone_h * 0.18, 450.0)
            vanity_x = rx + rw - margin - vanity_w
            vanity_y = ry + rh - margin - vanity_h
            count += self._rect(msp, vanity_x, vanity_y, vanity_w, vanity_h, xdata)
            count += self._circle(
                msp,
                (vanity_x + vanity_w / 2.0, vanity_y + vanity_h / 2.0),
                min(vanity_w, vanity_h) * 0.22,
                xdata,
            )
            return count

        if "kitchen" in normalized:
            counter_depth = min(max(min(rw, rh) * 0.14, 450.0), 650.0)
            count += self._rect(
                msp,
                rx + margin,
                ry + rh - margin - counter_depth,
                max(rw - margin * 2.0, 500.0),
                counter_depth,
                xdata,
            )
            count += self._rect(
                msp,
                rx + rw - margin - counter_depth,
                ry + margin,
                counter_depth,
                max(rh - margin * 2.0, 500.0),
                xdata,
            )
            sink_w = min(max(rw * 0.20, 450.0), 800.0)
            sink_h = counter_depth * 0.58
            sink_x = rx + margin + min(rw * 0.14, 600.0)
            sink_y = ry + rh - margin - counter_depth / 2.0 - sink_h / 2.0
            count += self._rect(msp, sink_x, sink_y, sink_w, sink_h, xdata)
            cook_x = rx + rw - margin - counter_depth / 2.0
            cook_y = ry + margin + min(rh * 0.24, 800.0)
            ring = min(counter_depth * 0.16, 90.0)
            for delta_x, delta_y in (
                (-ring * 1.3, -ring * 1.3),
                (ring * 1.3, -ring * 1.3),
                (-ring * 1.3, ring * 1.3),
                (ring * 1.3, ring * 1.3),
            ):
                count += self._circle(
                    msp, (cook_x + delta_x, cook_y + delta_y), ring, xdata
                )
            return count

        if "living" in normalized or "lounge" in normalized:
            sofa_w = min(max(rw * 0.46, 1200.0), 2400.0)
            sofa_h = min(max(rh * 0.16, 550.0), 850.0)
            count += self._rect(
                msp,
                rx + margin,
                ry + margin,
                sofa_w,
                sofa_h,
                xdata,
            )
            table_w = min(max(rw * 0.22, 600.0), 1100.0)
            table_h = min(max(rh * 0.16, 450.0), 800.0)
            count += self._rect(
                msp,
                rx + (rw - table_w) / 2.0,
                ry + (rh - table_h) / 2.0,
                table_w,
                table_h,
                xdata,
            )
            return count

        if "dining" in normalized:
            table_w = min(max(rw * 0.42, 1000.0), 1800.0)
            table_h = min(max(rh * 0.30, 700.0), 1100.0)
            tx = rx + (rw - table_w) / 2.0
            ty = ry + (rh - table_h) / 2.0
            count += self._rect(msp, tx, ty, table_w, table_h, xdata)
            chair_radius = min(table_h * 0.12, 130.0)
            for center in (
                (tx - margin * 0.45, ty + table_h / 2.0),
                (tx + table_w + margin * 0.45, ty + table_h / 2.0),
                (tx + table_w * 0.30, ty - margin * 0.45),
                (tx + table_w * 0.70, ty - margin * 0.45),
                (tx + table_w * 0.30, ty + table_h + margin * 0.45),
                (tx + table_w * 0.70, ty + table_h + margin * 0.45),
            ):
                count += self._circle(msp, center, chair_radius, xdata)
            return count

        if any(token in normalized for token in ("parking", "garage", "car")):
            car_w = min(max(rw * 0.52, 1700.0), 2400.0)
            car_h = min(max(rh * 0.62, 3200.0), 4800.0)
            cx = rx + (rw - car_w) / 2.0
            cy = ry + (rh - car_h) / 2.0
            count += self._rect(msp, cx, cy, car_w, car_h, xdata)
            wheel_r = min(car_w * 0.06, 120.0)
            for center in (
                (cx - wheel_r, cy + car_h * 0.24),
                (cx + car_w + wheel_r, cy + car_h * 0.24),
                (cx - wheel_r, cy + car_h * 0.76),
                (cx + car_w + wheel_r, cy + car_h * 0.76),
            ):
                count += self._circle(msp, center, wheel_r, xdata)
            return count

        if any(token in normalized for token in ("utility", "laundry")):
            cabinet_depth = min(max(min(rw, rh) * 0.18, 450.0), 650.0)
            count += self._rect(
                msp,
                rx + margin,
                ry + rh - margin - cabinet_depth,
                max(rw - margin * 2.0, 500.0),
                cabinet_depth,
                xdata,
            )
        return count


class ElectricalContributor:
    """Draw traceable electrical blocks from the shared circuit model."""

    def contribute(
        self,
        msp: Any,
        devices: list[Any],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        floor_number: int,
    ) -> None:
        for dev in devices:
            dev_floor = getattr(dev, "floor_number", None)
            if dev_floor is None and isinstance(dev, dict):
                dev_floor = dev.get("floor_number")
            if dev_floor != floor_number and dev_floor is not None:
                continue
            topology_device_id = (
                getattr(dev, "topology_device_id", None)
                if hasattr(dev, "topology_device_id")
                else dev.get("topology_device_id")
            )
            properties = (
                getattr(dev, "properties", {})
                if hasattr(dev, "properties")
                else dev.get("properties", {})
            )
            if topology_device_id or (
                isinstance(properties, dict)
                and properties.get("render_scope") == "electrical_sld"
            ):
                continue

            x_mm = float(
                getattr(dev, "x_mm", 0.0)
                if hasattr(dev, "x_mm")
                else dev.get("x_mm", 0.0)
            )
            y_mm = float(
                getattr(dev, "y_mm", 0.0)
                if hasattr(dev, "y_mm")
                else dev.get("y_mm", 0.0)
            )
            dx = offset_x + x_mm
            dy = offset_y + y_mm

            dev_type = str(
                getattr(dev, "device_type", "")
                if hasattr(dev, "device_type")
                else dev.get("device_type", "")
            )
            dev_id = str(
                getattr(dev, "id", "") if hasattr(dev, "id") else dev.get("id", "")
            )
            dev_label = str(
                getattr(dev, "label", "")
                if hasattr(dev, "label")
                else dev.get("label", "")
            )
            circuit_id = str(
                getattr(dev, "circuit_id", "")
                if hasattr(dev, "circuit_id")
                else dev.get("circuit_id", "")
            )
            phase = str(
                getattr(dev, "phase", "")
                if hasattr(dev, "phase")
                else dev.get("phase", "")
            )
            breaker_a = (
                getattr(dev, "breaker_a", None)
                if hasattr(dev, "breaker_a")
                else dev.get("breaker_a")
            )
            wire_size_mm2 = (
                getattr(dev, "wire_size_mm2", None)
                if hasattr(dev, "wire_size_mm2")
                else dev.get("wire_size_mm2")
            )
            conductor_count = (
                getattr(dev, "conductor_count", None)
                if hasattr(dev, "conductor_count")
                else dev.get("conductor_count")
            )
            ground_wire_mm2 = (
                getattr(dev, "ground_wire_mm2", None)
                if hasattr(dev, "ground_wire_mm2")
                else dev.get("ground_wire_mm2")
            )
            load_va = (
                getattr(dev, "load_va", None)
                if hasattr(dev, "load_va")
                else dev.get("load_va")
            )
            description = str(
                getattr(dev, "description", "")
                if hasattr(dev, "description")
                else dev.get("description", "")
            )
            load_type = str(
                getattr(dev, "load_type", "")
                if hasattr(dev, "load_type")
                else dev.get("load_type", "")
            )
            exact_values = {
                name: (
                    getattr(dev, name, None) if hasattr(dev, name) else dev.get(name)
                )
                for name in (
                    "poles",
                    "current_a",
                    "breaker_type",
                    "ic_ka",
                    "demand_factor",
                    "demand_load_va",
                    "wire_label",
                    "conduit_label",
                    "conduit_size_mm",
                    "route_length_m",
                    "voltage_drop_pct",
                    "rcd_type",
                    "requires_rcd",
                )
            }
            source_status = str(
                getattr(dev, "source_status", "needs_data")
                if hasattr(dev, "source_status")
                else dev.get("source_status", "needs_data")
            )
            source_ref = (
                getattr(dev, "source_ref", {})
                if hasattr(dev, "source_ref")
                else dev.get("source_ref", {})
            )
            source_ref = source_ref if isinstance(source_ref, dict) else {}

            layer = "E-LIGHT" if "light" in dev_type.lower() else "E-POWER"
            xdata = xdata_strings(
                "DEVICE",
                f"device_id={dev_id}",
                f"type={dev_type}",
                f"circuit_id={circuit_id}",
                f"phase={phase}",
                f"breaker_a={breaker_a if breaker_a is not None else ''}",
                f"wire_size_mm2={wire_size_mm2 if wire_size_mm2 is not None else ''}",
                f"conductor_count={conductor_count if conductor_count is not None else ''}",
                f"ground_wire_mm2={ground_wire_mm2 if ground_wire_mm2 is not None else ''}",
                f"load_va={load_va if load_va is not None else ''}",
                f"description={description}",
                f"load_type={load_type}",
                *(
                    f"{name}={value if value is not None else ''}"
                    for name, value in exact_values.items()
                ),
                f"source_status={source_status}",
                f"source_table={source_ref.get('source_table', '')}",
                f"source_id={source_ref.get('source_id', circuit_id)}",
                f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
                audit_tag,
            )

            semantic_source = f"{load_type} {dev_type}".strip().lower()
            if "light" in semantic_source:
                semantic_type = "lighting_fixture"
            elif any(token in semantic_source for token in ("recept", "outlet")):
                semantic_type = "outlet"
            elif any(
                token in semantic_source
                for token in ("air_condition", "air condition", "ac_", "a/c")
            ):
                semantic_type = "ac_unit"
            elif "heater" in semantic_source:
                semantic_type = "water_heater"
            elif "pump" in semantic_source:
                semantic_type = "water_pump"
            elif "ev" in semantic_source:
                semantic_type = "ev_charger"
            elif any(token in semantic_source for token in ("solar", "inverter", "pv")):
                semantic_type = "solar_inverter"
            else:
                semantic_type = "electrical_load"

            definition = get_electrical_symbol(semantic_type)
            symbol = msp.add_blockref(
                definition.dxf_block_name,
                (dx, dy),
                dxfattribs={"layer": layer},
            )
            symbol.set_xdata(
                APPID_SCAFFOLD,
                [*xdata, (1000, f"semantic_type={semantic_type}")],
            )

            label_text = dev_label or circuit_id or dev_type.upper()[:4]
            lbl = msp.add_text(label_text, dxfattribs={"layer": layer, "height": 100})
            lbl.set_placement(Vec2(dx + 100, dy + 100))
            lbl.set_xdata(
                APPID_SCAFFOLD,
                [*xdata, (1000, f"semantic_type={semantic_type}")],
            )


class SanitaryContributor:
    """Draw traceable sanitary fixtures and routes from persisted geometry."""

    @staticmethod
    def _rotate_point(
        x: float,
        y: float,
        angle_deg: float,
    ) -> tuple[float, float]:
        angle = math.radians(angle_deg)
        return (
            (x * math.cos(angle)) - (y * math.sin(angle)),
            (x * math.sin(angle)) + (y * math.cos(angle)),
        )

    def _draw_fixture(
        self,
        msp: Any,
        fixture: Any,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        persisted_fixture_id = str(getattr(fixture, "id", ""))
        fixture_id = str(getattr(fixture, "fixture_id", None) or persisted_fixture_id)
        fixture_type = str(getattr(fixture, "fixture_type", "fixture"))
        x = offset_x + float(getattr(fixture, "x_mm", 0.0))
        y = offset_y + float(getattr(fixture, "y_mm", 0.0))
        rotation = float(getattr(fixture, "rotation_deg", 0.0))
        source_ref = getattr(fixture, "source_ref", {})
        source_ref = source_ref if isinstance(source_ref, dict) else {}
        drain_size = getattr(fixture, "drain_size_mm", None)
        source_status = str(getattr(fixture, "source_status", "needs_data"))
        normalized_type = fixture_type.strip().lower().replace("-", "_")
        xdata = xdata_strings(
            "SANITARY_FIXTURE",
            f"fixture_id={fixture_id}",
            f"persisted_fixture_id={persisted_fixture_id}",
            f"fixture_type={fixture_type}",
            f"room_id={getattr(fixture, 'room_id', None) or ''}",
            f"catalog_ref={getattr(fixture, 'catalog_ref', None) or ''}",
            f"source_status={source_status}",
            f"source_table={source_ref.get('source_table', '')}",
            f"source_id={source_ref.get('source_id', fixture_id)}",
            f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
            audit_tag,
        )

        if normalized_type in {"toilet", "wc", "water_closet"}:
            half_width, half_depth = 250.0, 350.0
        elif normalized_type in {"shower", "shower_tray"}:
            half_width, half_depth = 450.0, 450.0
        elif normalized_type in {"lavatory", "basin", "sink", "kitchen_sink"}:
            half_width, half_depth = 300.0, 225.0
        elif normalized_type in {"floor_drain", "fd"}:
            half_width, half_depth = 100.0, 100.0
        else:
            half_width, half_depth = 250.0, 250.0

        local_outline = [
            (-half_width, -half_depth),
            (half_width, -half_depth),
            (half_width, half_depth),
            (-half_width, half_depth),
        ]
        outline = [
            tuple(
                base + delta
                for base, delta in zip(
                    (x, y),
                    self._rotate_point(px, py, rotation),
                    strict=True,
                )
            )
            for px, py in local_outline
        ]
        symbol = msp.add_lwpolyline(
            outline,
            close=True,
            dxfattribs={"layer": "S-FIXT"},
        )
        symbol.set_xdata(APPID_SCAFFOLD, xdata)
        drain = msp.add_circle(
            (x, y),
            max(45.0, min(half_width, half_depth) * 0.22),
            dxfattribs={"layer": "S-FIXT"},
        )
        drain.set_xdata(APPID_SCAFFOLD, xdata)

        label_parts = [fixture_type.upper()]
        if drain_size is not None:
            label_parts.append(f"DN{float(drain_size):g}")
        supply_type = getattr(fixture, "supply_type", None)
        if supply_type:
            label_parts.append(str(supply_type).upper())
        label = msp.add_text(
            " ".join(label_parts),
            dxfattribs={"layer": "S-TEXT", "height": 100},
        )
        label.set_placement(Vec2(x + half_width + 100.0, y))
        label.set_xdata(APPID_SCAFFOLD, xdata)

    def contribute(
        self,
        msp: Any,
        routes: list[Any],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        floor_number: int,
        *,
        fixtures: list[Any] | None = None,
    ) -> None:
        for fixture in fixtures or []:
            fixture_floor = getattr(fixture, "floor_number", None)
            if fixture_floor is None and isinstance(fixture, dict):
                fixture_floor = fixture.get("floor_number")
            if fixture_floor != floor_number and fixture_floor is not None:
                continue
            self._draw_fixture(msp, fixture, offset_x, offset_y, audit_tag)

        for route in routes:
            if _is_vertical_sanitary_riser(route):
                continue
            route_floor = getattr(route, "floor_number", None)
            if route_floor is None and isinstance(route, dict):
                route_floor = route.get("floor_number")
            if route_floor != floor_number and route_floor is not None:
                continue

            route_type = str(
                getattr(route, "route_type", "")
                if hasattr(route, "route_type")
                else route.get("route_type", "")
            )
            route_id = str(
                getattr(route, "route_id", "")
                if hasattr(route, "route_id")
                else route.get("route_id", "")
            )
            raw_source_route_id = (
                getattr(route, "source_route_id", "")
                if hasattr(route, "source_route_id")
                else route.get("source_route_id", "")
            )
            source_route_id = (
                str(raw_source_route_id) if raw_source_route_id else route_id
            )
            vertices = list(
                getattr(route, "vertices", [])
                if hasattr(route, "vertices")
                else route.get("vertices", [])
            )
            raw_diameter_mm = (
                getattr(route, "diameter_mm", None)
                if hasattr(route, "diameter_mm")
                else route.get("diameter_mm")
            )
            diameter_mm = (
                float(raw_diameter_mm) if raw_diameter_mm is not None else None
            )
            slope_percent = (
                getattr(route, "slope_percent", None)
                if hasattr(route, "slope_percent")
                else route.get("slope_percent")
            )
            source_status = (
                getattr(route, "source_status", None)
                if hasattr(route, "source_status")
                else route.get("source_status")
            )
            raw_material = (
                getattr(route, "material", None)
                if hasattr(route, "material")
                else route.get("material")
            )
            material = str(raw_material or "")
            route_label = (
                getattr(route, "label", None)
                if hasattr(route, "label")
                else route.get("label")
            )
            fixture_id = (
                getattr(route, "fixture_id", None)
                if hasattr(route, "fixture_id")
                else route.get("fixture_id")
            )
            source_ref = (
                getattr(route, "source_ref", {})
                if hasattr(route, "source_ref")
                else route.get("source_ref", {})
            )
            source_ref = source_ref if isinstance(source_ref, dict) else {}
            source_model_hash = str(source_ref.get("source_model_hash") or "")

            pipe_type = canonical_sanitary_pipe_type(route_type)
            layer = "S-VENT" if pipe_type == "VT" else "S-PIPE"
            xdata = xdata_strings(
                "ROUTE",
                f"route_id={source_route_id}",
                f"persisted_route_id={route_id}",
                f"type={route_type}",
                f"pipe_type={pipe_type}",
                f"diameter_mm={diameter_mm}",
                f"slope_percent={slope_percent}",
                f"fixture_id={fixture_id or ''}",
                f"source_status={source_status or 'needs_data'}",
                f"source_table={source_ref.get('source_table', '')}",
                f"source_id={source_ref.get('source_id', source_route_id)}",
                f"source_model_hash={source_model_hash}",
                audit_tag,
            )

            points: list[tuple[float, float]] = []
            for v in vertices:
                vx = offset_x + float(
                    v.get("x_mm", 0.0)
                    if isinstance(v, dict)
                    else getattr(v, "x_mm", 0.0)
                )
                vy = offset_y + float(
                    v.get("y_mm", 0.0)
                    if isinstance(v, dict)
                    else getattr(v, "y_mm", 0.0)
                )
                points.append((vx, vy))
            if len(points) >= 2:
                line = msp.add_lwpolyline(points, dxfattribs={"layer": layer})
                line.set_xdata(APPID_SCAFFOLD, xdata)
                label_parts = [
                    str(route_label or route_type).upper(),
                    f"DN{diameter_mm:g}" if diameter_mm is not None else "",
                ]
                if material:
                    label_parts.append(material.upper())
                if slope_percent is not None:
                    label_parts.append(f"S={float(slope_percent):g}%")
                midpoint = points[len(points) // 2]
                text = msp.add_text(
                    " ".join(part for part in label_parts if part),
                    dxfattribs={"layer": "S-TEXT", "height": 100},
                )
                text.set_placement(Vec2(midpoint[0] + 100, midpoint[1] + 100))
                text.set_xdata(APPID_SCAFFOLD, xdata)


class DXFGenerator(BaseGenerator):
    """Generate AutoCAD R2010 DXF floor plans."""

    def document_code(self) -> str:
        return "FLR-PLAN-DXF"

    def document_name(self) -> str:
        return "Floor Plan DXF (AutoCAD)"

    def file_format(self) -> str:
        """Static format hint. Actual format is set on GeneratorResult.file_format.

        Returns ``"dxf"`` as the default. When multi-floor Mode 1 is active,
        :meth:`generate` returns ``GeneratorResult(file_format="zip", ...)``.
        Consumers must use ``result.file_format``, not this method.
        """
        return "dxf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate DXF content with model geometry and paper-space evidence."""
        lineage = required_generator_lineage(input_data)
        if input_data.export_id is None:
            raise ValueError(
                "GeneratorInput.export_id is required for verifiable DXF generation"
            )
        project_code = input_data.project_code
        spec_version = input_data.spec_version
        design_run_id = input_data.design_run_id
        export_id = input_data.export_id

        audit_tag = build_audit_tag(
            project_code,
            spec_version,
            design_run_id,
            export_id,
        )
        orientation = extract_orientation(input_data.spec_json)

        # 1. Gather floor layout data
        floors = []
        if input_data.dxf_composition and input_data.dxf_composition.floors:
            floors = input_data.dxf_composition.floors
        else:
            floor_layouts = self._build_floor_layouts(input_data)
            from app.services.generators.base import DXFFloorInput

            for layout in floor_layouts:
                f_rooms = []
                for room in layout.rooms:
                    f_rooms.append(
                        {
                            "id": room.room_id,
                            "name": room.name,
                            "type": room.room_type,
                            "room_type": room.room_type,
                            "width_m": room.width,
                            "length_m": room.length,
                            "area_m2": room.area_m2,
                            "x": room.x,
                            "y": room.y,
                        }
                    )
                floors.append(
                    DXFFloorInput(
                        floor_id=layout.floor_id,
                        floor_number=layout.floor_number,
                        level_z_mm=float((layout.floor_number - 1) * 3000.0),
                        footprint=[],
                        rooms=f_rooms,
                        wall_segments=[],
                        openings=[],
                    )
                )

        dxf_mode = input_data.spec_json.get("dxf_composition_mode", "mode_1")

        if not floors:
            raise ValueError(
                "FLR-PLAN-DXF requires at least one source floor with room geometry"
            )

        # Renderer gate: validate and fingerprint the complete source handoff
        # before any DXF entity is emitted. The renderer consumes this model;
        # it does not repair invalid geometry or invent source lineage.
        drawing_set_model = build_drawing_set_model(
            input_data,
            floors_override=floors,
        )
        drawing_set_payload = drawing_set_model.to_payload()
        electrical_topology: ElectricalTopologyModel | None = None
        ledger = (
            input_data.house_ledger if isinstance(input_data.house_ledger, dict) else {}
        )
        electrical_sources = [
            input_data.calc_results.get("electrical"),
            ledger.get("electrical"),
        ]
        has_circuit_authority = any(
            isinstance(source, dict)
            and any(
                isinstance(source.get(key), list) and bool(source.get(key))
                for key in ("circuits", "circuit_loads", "panel_schedule")
            )
            for source in electrical_sources
        )
        if (
            has_circuit_authority
            and input_data.dxf_composition
            and any(
                device.circuit_id or device.topology_device_id
                for device in input_data.dxf_composition.devices
            )
        ):
            electrical_topology, _panel = build_electrical_models(input_data)
        electrical_topology_payload = (
            electrical_topology.to_payload()
            if electrical_topology is not None
            else None
        )

        # Mode 1 always carries its DXF files and machine-readable proofs in a
        # ZIP package, including one-floor projects. A raw physical DXF is only
        # the explicitly requested Mode 2 contract.
        if len(floors) <= 1 and dxf_mode == "mode_2":
            asm = CompositeAssembler()
            floor = floors[0]
            object_counter = 0
            architectural_detail_entity_count = 0

            min_x, min_y, max_x, max_y = _floor_bounds_mm(floor)
            total_w = max_x - min_x
            total_h = max_y - min_y
            paper_bounds = _sheet_model_bounds((min_x, min_y, max_x, max_y))
            drawing_scale = _select_drawing_scale(paper_bounds)

            self._draw_grid(asm.msp, total_w, total_h, min_x, min_y, audit_tag)
            self._draw_floor_plan_label(
                asm.msp,
                floor.floor_number,
                len(floors),
                total_w,
                total_h,
                min_x,
                min_y,
                audit_tag,
            )
            if floor.wall_segments:
                WallContributor().contribute(
                    asm.msp,
                    floor.wall_segments,
                    floor.openings,
                    0.0,
                    0.0,
                    audit_tag,
                )
            for room in floor.rooms:
                object_counter += 1
                architectural_detail_entity_count += self._draw_room(
                    asm.msp,
                    room,
                    object_counter,
                    0.0,
                    0.0,
                    audit_tag,
                    draw_wall_outline=not floor.wall_segments,
                    drawing_scale=drawing_scale,
                )
            self._draw_floor_dimensions(
                asm.msp,
                min_x,
                min_y,
                max_x,
                max_y,
                floor.floor_number,
                audit_tag,
                drawing_scale,
                floor,
            )

            if floor.openings:
                OpeningContributor().contribute(
                    asm.msp,
                    floor.openings,
                    floor.wall_segments,
                    0.0,
                    0.0,
                    audit_tag,
                )

            # Draw electrical devices and sanitary routes if present
            if input_data.dxf_composition:
                if input_data.dxf_composition.devices:
                    ElectricalContributor().contribute(
                        asm.msp,
                        input_data.dxf_composition.devices,
                        0.0,
                        0.0,
                        audit_tag,
                        floor.floor_number,
                    )
                if (
                    input_data.dxf_composition.routes
                    or input_data.dxf_composition.fixtures
                ):
                    SanitaryContributor().contribute(
                        asm.msp,
                        input_data.dxf_composition.routes,
                        0.0,
                        0.0,
                        audit_tag,
                        floor.floor_number,
                        fixtures=input_data.dxf_composition.fixtures,
                    )

            self._draw_north_arrow(
                asm.msp,
                total_w,
                total_h,
                min_x,
                min_y,
                orientation,
                audit_tag,
            )

            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                1,
                design_run_id,
                export_id,
                paper_bounds,
                drawing_scale,
                floor.floor_number,
            )
            auxiliary_sheets = self._draw_auxiliary_views(
                asm,
                input_data,
                [floor],
                audit_tag,
                design_run_id,
                export_id,
                orientation,
                start_offset_x=paper_bounds[2] + 5000.0,
                include_roof=True,
                include_site=True,
                electrical_topology=electrical_topology,
            )
            asm.add_anchor(
                (0.0, 0.0),
                audit_tag,
                floor.floor_number,
                lineage["project_id"],
                lineage["spec_id"],
                str(design_run_id),
                str(export_id),
            )

            content = asm.write_buffer()

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": 1,
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{drawing_scale}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "circulation": _floor_circulation_evidence(floor),
                "auxiliary_sheet_count": len(auxiliary_sheets),
                "auxiliary_sheets": auxiliary_sheets,
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

        elif dxf_mode == "mode_2":
            # Mode 2: Combined Side-by-side DXF in one drawing file
            asm = CompositeAssembler()
            object_counter = 0
            architectural_detail_entity_count = 0
            offset_x = 0.0
            mode_2_floor_bounds = [_floor_bounds_mm(floor) for floor in floors]
            combined_width = sum(
                max_x - min_x for min_x, _min_y, max_x, _max_y in mode_2_floor_bounds
            ) + (max(len(floors) - 1, 0) * 5000.0)
            combined_height = max(
                max_y - min_y for _min_x, min_y, _max_x, max_y in mode_2_floor_bounds
            )
            combined_bounds = (0.0, 0.0, combined_width, combined_height)
            paper_bounds = _sheet_model_bounds(combined_bounds)
            drawing_scale = _select_drawing_scale(paper_bounds)

            for floor, floor_bounds in zip(
                floors,
                mode_2_floor_bounds,
                strict=True,
            ):
                min_x, min_y, max_x, max_y = floor_bounds
                total_w = max_x - min_x
                total_h = max_y - min_y
                floor_offset_x = offset_x - min_x
                floor_offset_y = -min_y

                self._draw_grid(
                    asm.msp,
                    total_w,
                    total_h,
                    offset_x,
                    0.0,
                    audit_tag,
                )
                self._draw_floor_plan_label(
                    asm.msp,
                    floor.floor_number,
                    len(floors),
                    total_w,
                    total_h,
                    offset_x,
                    0.0,
                    audit_tag,
                )
                if floor.wall_segments:
                    WallContributor().contribute(
                        asm.msp,
                        floor.wall_segments,
                        floor.openings,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                    )
                for room in floor.rooms:
                    object_counter += 1
                    architectural_detail_entity_count += self._draw_room(
                        asm.msp,
                        room,
                        object_counter,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                        draw_wall_outline=not floor.wall_segments,
                        drawing_scale=drawing_scale,
                    )
                self._draw_floor_dimensions(
                    asm.msp,
                    offset_x,
                    0.0,
                    offset_x + total_w,
                    total_h,
                    floor.floor_number,
                    audit_tag,
                    drawing_scale,
                    floor,
                )

                if floor.openings:
                    OpeningContributor().contribute(
                        asm.msp,
                        floor.openings,
                        floor.wall_segments,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                    )

                if input_data.dxf_composition:
                    if input_data.dxf_composition.devices:
                        ElectricalContributor().contribute(
                            asm.msp,
                            input_data.dxf_composition.devices,
                            floor_offset_x,
                            floor_offset_y,
                            audit_tag,
                            floor.floor_number,
                        )
                    if (
                        input_data.dxf_composition.routes
                        or input_data.dxf_composition.fixtures
                    ):
                        SanitaryContributor().contribute(
                            asm.msp,
                            input_data.dxf_composition.routes,
                            floor_offset_x,
                            floor_offset_y,
                            audit_tag,
                            floor.floor_number,
                            fixtures=input_data.dxf_composition.fixtures,
                        )

                self._draw_north_arrow(
                    asm.msp, total_w, total_h, offset_x, 0.0, orientation, audit_tag
                )

                asm.add_anchor(
                    (offset_x, 0.0),
                    audit_tag,
                    floor.floor_number,
                    lineage["project_id"],
                    lineage["spec_id"],
                    str(design_run_id),
                    str(export_id),
                )

                # Offset next floor: width + 5000mm spacing gap
                offset_x += total_w + 5000.0

            auxiliary_sheets = self._draw_auxiliary_views(
                asm,
                input_data,
                floors,
                audit_tag,
                design_run_id,
                export_id,
                orientation,
                start_offset_x=paper_bounds[2] + 5000.0,
                include_roof=True,
                include_site=True,
                electrical_topology=electrical_topology,
            )
            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                len(floors),
                design_run_id,
                export_id,
                paper_bounds,
                drawing_scale,
                0,
            )
            content = asm.write_buffer()

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{drawing_scale}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "circulation": [
                    {
                        "floor_number": floor.floor_number,
                        **_floor_circulation_evidence(floor),
                    }
                    for floor in floors
                ],
                "auxiliary_sheet_count": len(auxiliary_sheets),
                "auxiliary_sheets": auxiliary_sheets,
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

        else:
            # Mode 1 Default: Zipped package of separate floor files
            zip_buffer = io.BytesIO()
            file_manifests: list[dict[str, Any]] = []
            object_counter = 0
            architectural_detail_entity_count = 0
            auxiliary_sheet_count = 0
            lowest_floor_number = min(floor.floor_number for floor in floors)
            highest_floor_number = max(floor.floor_number for floor in floors)

            drawing_set_model_json = json.dumps(
                drawing_set_payload,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            drawing_set_validation_json = json.dumps(
                drawing_set_model.validation.to_payload(),
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            drawing_set_source_map_json = json.dumps(
                drawing_set_model.source_map,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            electrical_topology_json = (
                json.dumps(
                    electrical_topology_payload,
                    indent=2,
                    sort_keys=True,
                ).encode("utf-8")
                if electrical_topology_payload is not None
                else None
            )
            drawing_set_proofs = {
                "model": "proofs/drawing_set_model.json",
                "validation": "proofs/drawing_set_validation.json",
                "source_map": "proofs/drawing_set_source_map.json",
            }
            drawing_set_proof_hashes = {
                "model": hashlib.sha256(drawing_set_model_json).hexdigest(),
                "validation": hashlib.sha256(drawing_set_validation_json).hexdigest(),
                "source_map": hashlib.sha256(drawing_set_source_map_json).hexdigest(),
            }

            with zipfile.ZipFile(
                zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED
            ) as zf:
                zf.writestr(
                    drawing_set_proofs["model"],
                    drawing_set_model_json,
                )
                zf.writestr(
                    drawing_set_proofs["validation"],
                    drawing_set_validation_json,
                )
                zf.writestr(
                    drawing_set_proofs["source_map"],
                    drawing_set_source_map_json,
                )
                if electrical_topology_json is not None:
                    zf.writestr(
                        "proofs/electrical_topology_model.json",
                        electrical_topology_json,
                    )
                for floor in floors:
                    asm = CompositeAssembler()

                    min_x, min_y, max_x, max_y = _floor_bounds_mm(floor)
                    total_w = max_x - min_x
                    total_h = max_y - min_y
                    paper_bounds = _sheet_model_bounds((min_x, min_y, max_x, max_y))
                    drawing_scale = _select_drawing_scale(paper_bounds)
                    raw_status = (
                        getattr(
                            input_data.dxf_composition, "source_status", "needs_data"
                        )
                        if input_data.dxf_composition
                        else "needs_data"
                    )
                    normalized_status = _normalize_source_status(raw_status)

                    self._draw_grid(
                        asm.msp,
                        total_w,
                        total_h,
                        min_x,
                        min_y,
                        audit_tag,
                    )
                    self._draw_floor_plan_label(
                        asm.msp,
                        floor.floor_number,
                        len(floors),
                        total_w,
                        total_h,
                        min_x,
                        min_y,
                        audit_tag,
                    )
                    if floor.wall_segments:
                        WallContributor().contribute(
                            asm.msp,
                            floor.wall_segments,
                            floor.openings,
                            0.0,
                            0.0,
                            audit_tag,
                        )
                    dim_source_entries = []
                    floor_detail_entity_count = 0
                    for room in floor.rooms:
                        object_counter += 1
                        floor_detail_entity_count += self._draw_room(
                            asm.msp,
                            room,
                            object_counter,
                            0.0,
                            0.0,
                            audit_tag,
                            draw_wall_outline=not floor.wall_segments,
                            drawing_scale=drawing_scale,
                        )
                        # Build dim_source_map entry using same object_counter as _draw_dimensions
                        room_name = str(_item_value(room, "name", "")).strip()
                        if not room_name:
                            raise ValueError(
                                f"Room {_item_value(room, 'id', '')} has no source name"
                            )
                        source_points = _room_boundary_points_mm(room)
                        source_x = [point[0] for point in source_points]
                        source_y = [point[1] for point in source_points]
                        width_m = (max(source_x) - min(source_x)) / 1000.0
                        length_m = (max(source_y) - min(source_y)) / 1000.0
                        room_source_path = f"dxf_composition.floors[{floor.floor_number}].rooms[{object_counter}]"
                        dim_source_entries.append(
                            {
                                "dim_id": f"room-{object_counter}-width",
                                "source": "brief",
                                "source_path": f"{room_source_path}.width_m",
                                "entity_type": "room",
                                "entity_name": room_name,
                                "axis": "width",
                                "value_m": width_m,
                                "expected_mm": width_m * 1000.0,
                                "tolerance_mm": 1.0,
                                "source_status": normalized_status,
                                "discipline": "architecture",
                            }
                        )
                        dim_source_entries.append(
                            {
                                "dim_id": f"room-{object_counter}-length",
                                "source": "brief",
                                "source_path": f"{room_source_path}.length_m",
                                "entity_type": "room",
                                "entity_name": room_name,
                                "axis": "length",
                                "value_m": length_m,
                                "expected_mm": length_m * 1000.0,
                                "tolerance_mm": 1.0,
                                "source_status": normalized_status,
                                "discipline": "architecture",
                            }
                        )

                    dim_source_entries.extend(
                        self._draw_floor_dimensions(
                            asm.msp,
                            min_x,
                            min_y,
                            max_x,
                            max_y,
                            floor.floor_number,
                            audit_tag,
                            drawing_scale,
                            floor,
                        )
                    )

                    if floor.openings:
                        OpeningContributor().contribute(
                            asm.msp,
                            floor.openings,
                            floor.wall_segments,
                            0.0,
                            0.0,
                            audit_tag,
                        )

                    if input_data.dxf_composition:
                        if input_data.dxf_composition.devices:
                            ElectricalContributor().contribute(
                                asm.msp,
                                input_data.dxf_composition.devices,
                                0.0,
                                0.0,
                                audit_tag,
                                floor.floor_number,
                            )
                        if (
                            input_data.dxf_composition.routes
                            or input_data.dxf_composition.fixtures
                        ):
                            SanitaryContributor().contribute(
                                asm.msp,
                                input_data.dxf_composition.routes,
                                0.0,
                                0.0,
                                audit_tag,
                                floor.floor_number,
                                fixtures=input_data.dxf_composition.fixtures,
                            )

                    self._draw_north_arrow(
                        asm.msp,
                        total_w,
                        total_h,
                        min_x,
                        min_y,
                        orientation,
                        audit_tag,
                    )

                    self._draw_paper_space(
                        asm.doc,
                        input_data,
                        audit_tag,
                        1,
                        design_run_id,
                        export_id,
                        paper_bounds,
                        drawing_scale,
                        floor.floor_number,
                    )

                    auxiliary_sheets = self._draw_auxiliary_views(
                        asm,
                        input_data,
                        [floor],
                        audit_tag,
                        design_run_id,
                        export_id,
                        orientation,
                        start_offset_x=paper_bounds[2] + 5000.0,
                        include_roof=floor.floor_number == highest_floor_number,
                        include_site=floor.floor_number == lowest_floor_number,
                        include_electrical=(floor.floor_number == lowest_floor_number),
                        electrical_topology=electrical_topology,
                        include_sanitary=(
                            floor.floor_number == lowest_floor_number
                            or (
                                input_data.dxf_composition is not None
                                and any(
                                    _requires_per_floor_riser_sheet(route)
                                    for route in input_data.dxf_composition.routes
                                )
                            )
                        ),
                        building_floors=floors,
                        include_sections=(floor.floor_number == lowest_floor_number),
                        include_elevations=(floor.floor_number == lowest_floor_number),
                    )
                    auxiliary_sheet_count += len(auxiliary_sheets)
                    asm.add_anchor(
                        (0.0, 0.0),
                        audit_tag,
                        floor.floor_number,
                        lineage["project_id"],
                        lineage["spec_id"],
                        str(design_run_id),
                        str(export_id),
                    )

                    floor_dxf_bytes = asm.write_buffer()
                    file_path = f"dxf/floor-{floor.floor_number}.dxf"
                    zf.writestr(file_path, floor_dxf_bytes)

                    # sha256
                    sha256_hash = hashlib.sha256(floor_dxf_bytes).hexdigest()

                    # Write dim_source_map proof file
                    dim_map_data = {
                        "schema": "scaffold.dim_source_map/1",
                        "floor_number": floor.floor_number,
                        "design_run_id": str(design_run_id),
                        "dim_count": len(dim_source_entries),
                        "entries": dim_source_entries,
                    }
                    dim_map_json = json.dumps(dim_map_data, indent=2).encode("utf-8")
                    dim_map_path = (
                        f"proofs/dim_source_map_floor-{floor.floor_number}.json"
                    )
                    zf.writestr(dim_map_path, dim_map_json)
                    dim_map_sha = hashlib.sha256(dim_map_json).hexdigest()

                    # Write dim_label_map proof file (D3)
                    dim_label_json, dim_label_sha = build_dim_label_map(
                        dim_source_entries
                    )
                    dim_label_path = (
                        f"proofs/dim_label_map_floor-{floor.floor_number}.json"
                    )
                    zf.writestr(dim_label_path, dim_label_json)

                    file_manifests.append(
                        {
                            "floor_number": floor.floor_number,
                            "dxf_file": file_path,
                            "sha256": sha256_hash,
                            "bytes": len(floor_dxf_bytes),
                            "source_status": normalized_status,
                            "drawing_scale": f"1:{drawing_scale}",
                            "architectural_detail_entity_count": floor_detail_entity_count,
                            "architectural_detail_source_status": "derived_preliminary",
                            "circulation": _floor_circulation_evidence(floor),
                            "auxiliary_sheets": auxiliary_sheets,
                            "source_status_by_discipline": _floor_discipline_source_status(
                                input_data,
                                floor.floor_number,
                                normalized_status,
                            ),
                            "proofs": {
                                "dim_source_map": dim_map_path,
                                "dim_label_map": dim_label_path,
                            },
                            "proof_hashes": {
                                "dim_source_map": dim_map_sha,
                                "dim_label_map": dim_label_sha,
                            },
                        }
                    )
                    architectural_detail_entity_count += floor_detail_entity_count

                # Write manifest.json — aligned with DXF Composition Spec v2 §5.1.1
                building_id_str = (
                    str(input_data.dxf_composition.building_id)
                    if input_data.dxf_composition
                    else str(design_run_id)
                )
                manifest = {
                    "schema": "scaffold.dxf.manifest/2",
                    "project_id": lineage["project_id"],
                    "spec_id": lineage["spec_id"],
                    "spec_version": input_data.spec_version,
                    "design_run_id": str(design_run_id),
                    "building_id": building_id_str,
                    "export_id": str(export_id),
                    "audit_tag": audit_tag,
                    "floor_count": len(floors),
                    "composition_mode": "per_floor",
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "drawing_set": {
                        "schema": drawing_set_model.schema,
                        "model_hash": drawing_set_model.model_hash,
                        "source_status": drawing_set_model.source_status,
                        "validation_status": (drawing_set_model.validation.status),
                        "proofs": drawing_set_proofs,
                        "proof_hashes": drawing_set_proof_hashes,
                    },
                    "electrical_topology": (
                        {
                            "schema": electrical_topology_payload["schema"],
                            "model_hash": electrical_topology_payload["model_hash"],
                            "proof": "proofs/electrical_topology_model.json",
                            "sha256": hashlib.sha256(
                                electrical_topology_json or b""
                            ).hexdigest(),
                            "device_count": len(
                                electrical_topology_payload.get("devices", [])
                            ),
                            "connection_count": len(
                                electrical_topology_payload.get("connections", [])
                            ),
                        }
                        if electrical_topology_payload is not None
                        else None
                    ),
                    "floors": file_manifests,
                    "auxiliary_sheet_count": auxiliary_sheet_count,
                }
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))

            # Write cross_artifact_verdict.json (D5) — must read back from buffer
            # after closing the write context
            written_bytes = zip_buffer.getvalue()
            with zipfile.ZipFile(io.BytesIO(written_bytes), "r") as zf_read:
                bundle = {n: zf_read.read(n) for n in zf_read.namelist()}
            scorecard_data = build_auxiliary_sheet_scorecards(manifest, bundle)
            scorecard_path = "proofs/drawing_sheet_scorecards.json"
            scorecard_bytes = json.dumps(
                scorecard_data,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            manifest["sheet_scorecards"] = {
                "schema": scorecard_data["schema"],
                "proof": scorecard_path,
                "sha256": hashlib.sha256(scorecard_bytes).hexdigest(),
                "sheet_count": scorecard_data["sheet_count"],
                "local_verdict": scorecard_data["local_verdict"],
                "final_verdict": scorecard_data["final_verdict"],
            }
            bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")
            bundle[scorecard_path] = scorecard_bytes
            verdict_data = build_cross_artifact_verdict(manifest, bundle)
            # Re-open ZIP, re-write everything plus the verdict
            final_buf = io.BytesIO()
            with zipfile.ZipFile(
                final_buf, "w", compression=zipfile.ZIP_DEFLATED
            ) as zf_out:
                for name, data in bundle.items():
                    zf_out.writestr(name, data)
                zf_out.writestr(
                    "proofs/cross_artifact_verdict.json",
                    json.dumps(verdict_data, indent=2),
                )

            content = final_buf.getvalue()

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": "per_floor",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "auxiliary_sheet_count": auxiliary_sheet_count,
                "auxiliary_sheets": [
                    sheet
                    for floor_manifest in file_manifests
                    for sheet in floor_manifest["auxiliary_sheets"]
                ],
                "sheet_scorecards_local_verdict": scorecard_data["local_verdict"],
                "sheet_scorecards_final_verdict": scorecard_data["final_verdict"],
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="zip",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

    def _build_floor_layouts(self, input_data: GeneratorInput) -> list[Any]:
        arch_data = input_data.calc_results.get("architecture", {})
        arch_rooms = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []
        area_by_name = {
            str(room.get("name", "")).casefold(): safe_float(room.get("area_m2"), 0.0)
            for room in arch_rooms
            if isinstance(room, dict)
        }

        floors: dict[str, dict[str, Any]] = {}
        for room in input_data.rooms:
            floor_number = safe_int(room.get("floor_number"), 0)
            floor_id = room.get("floor_id")
            room_id = room.get("id")
            if floor_number <= 0 or floor_id is None or room_id is None:
                raise ValueError(
                    "FLR-PLAN-DXF fallback rooms require floor_number, "
                    "floor_id, and room id lineage"
                )
            floor_key = str(floor_id)
            floor_entry = floors.setdefault(
                floor_key,
                {
                    "floor_id": coerce_uuid(floor_id, "floor"),
                    "floor_name": str(
                        room.get("floor_name") or f"Floor {floor_number}"
                    ),
                    "floor_number": floor_number,
                    "rooms": [],
                },
            )
            width_m = safe_float(room.get("width_m"), 0.0)
            length_m = safe_float(room.get("length_m"), 0.0)
            name = str(room.get("name") or "").strip()
            if width_m <= 0 or length_m <= 0 or not name:
                raise ValueError(
                    f"Room {room_id} requires a source name and positive dimensions"
                )
            room_area = safe_float(
                room.get("area_m2"),
                area_by_name.get(name.casefold(), width_m * length_m),
            )
            if room_area <= 0:
                room_area = area_by_name.get(name.casefold(), width_m * length_m)
            floor_entry["rooms"].append(
                {
                    "id": coerce_uuid(room_id, f"{floor_key}:room"),
                    "name": name,
                    "width_m": width_m,
                    "length_m": length_m,
                    "area_m2": room_area,
                    "type": str(room.get("type") or room.get("room_type") or "unknown"),
                }
            )

        floor_entries = sorted(
            floors.values(),
            key=lambda floor: (
                safe_int(floor.get("floor_number"), 1),
                str(floor.get("floor_name", "")),
            ),
        )
        return [
            generate_layout(
                rooms=floor["rooms"],
                floor_id=floor["floor_id"],
                floor_name=floor["floor_name"],
                floor_number=floor["floor_number"],
            )
            for floor in floor_entries
            if floor["rooms"]
        ]

    def _draw_grid(
        self,
        msp: Any,
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        """Draw three structural reference axes per direction, not a 1 m mesh."""
        # Keep bubbles visible at 1:50 on the locked A3 sheet while preserving
        # editable model-space axes. Larger extensions force a 10 x 8.5 m
        # residential plan to 1:75 or make Layout1 crop the lower grid tails.
        extension = 100.0
        x_positions = (0.0, total_w / 2.0, total_w)
        y_positions = (0.0, total_h / 2.0, total_h)
        for index, gx in enumerate(x_positions):
            axis = chr(ord("A") + index)
            x = offset_x + gx
            line = msp.add_line(
                (x, offset_y - extension),
                (x, offset_y + total_h + extension),
                dxfattribs={"layer": "A-GRID"},
            )
            xdata = xdata_strings("GRID", f"axis={axis}", audit_tag)
            line.set_xdata(APPID_SCAFFOLD, xdata)
            bubble = msp.add_circle(
                (x, offset_y + total_h + extension),
                radius=120.0,
                dxfattribs={"layer": "A-GRID"},
            )
            bubble.set_xdata(APPID_SCAFFOLD, xdata)
            label = msp.add_text(axis, dxfattribs={"layer": "A-GRID", "height": 150})
            label.set_placement(
                Vec2(x, offset_y + total_h + extension),
                align=TextEntityAlignment.MIDDLE_CENTER,
            )
            label.set_xdata(APPID_SCAFFOLD, xdata)
        for index, gy in enumerate(y_positions, start=1):
            y = offset_y + gy
            line = msp.add_line(
                (offset_x - extension, y),
                (offset_x + total_w + extension, y),
                dxfattribs={"layer": "A-GRID"},
            )
            xdata = xdata_strings("GRID", f"axis={index}", audit_tag)
            line.set_xdata(APPID_SCAFFOLD, xdata)
            bubble = msp.add_circle(
                (offset_x - extension, y),
                radius=120.0,
                dxfattribs={"layer": "A-GRID"},
            )
            bubble.set_xdata(APPID_SCAFFOLD, xdata)
            label = msp.add_text(
                str(index), dxfattribs={"layer": "A-GRID", "height": 150}
            )
            label.set_placement(
                Vec2(offset_x - extension, y),
                align=TextEntityAlignment.MIDDLE_CENTER,
            )
            label.set_xdata(APPID_SCAFFOLD, xdata)

    def _draw_floor_plan_label(
        self,
        msp: Any,
        floor_number: int,
        floor_count: int,
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        """Put the canonical sheet meaning in editable modelspace geometry."""
        title = floor_plan_drawing_title(floor_number, floor_count)
        label = msp.add_text(
            title,
            dxfattribs={"layer": "A-ANNO", "height": 180.0},
        )
        label.set_placement(
            Vec2(offset_x + (total_w / 2.0), offset_y + total_h + 150.0),
            align=TextEntityAlignment.MIDDLE_CENTER,
        )
        label.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "DRAWING_TITLE",
                f"floor={floor_number}",
                f"floor_count={floor_count}",
                audit_tag,
            ),
        )

    def _draw_room(
        self,
        msp: Any,
        room: Any,
        object_counter: int,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        *,
        draw_wall_outline: bool,
        drawing_scale: int,
    ) -> int:
        source_points = _room_boundary_points_mm(room)
        points = [
            Vec2(offset_x + point[0], offset_y + point[1]) for point in source_points
        ]
        min_x = min(point.x for point in points)
        min_y = min(point.y for point in points)
        max_x = max(point.x for point in points)
        max_y = max(point.y for point in points)
        rx = min_x
        ry = min_y
        rw = max_x - min_x
        rh = max_y - min_y
        if rw <= 0.01 or rh <= 0.01:
            raise ValueError(
                f"Room {_item_value(room, 'id', '')} has degenerate geometry"
            )

        room_id = _item_value(
            room,
            "room_id",
            _item_value(room, "id", ""),
        )
        room_name = str(_item_value(room, "name", "Room"))
        room_type = str(
            _item_value(
                room,
                "room_type",
                _item_value(room, "type", "unknown"),
            )
        )
        area_m2 = safe_float(_item_value(room, "area_m2", 0.0), 0.0)
        if area_m2 <= 0.0:
            area_m2 = (rw * rh) / 1_000_000.0
        xdata = xdata_strings(
            "ROOM",
            f"object-{object_counter}",
            f"room_id={room_id}",
            f"name={room_name}",
            f"type={room_type}",
            audit_tag,
        )

        if draw_wall_outline:
            wall = msp.add_lwpolyline(
                points,
                close=True,
                dxfattribs={"layer": "A-WALL"},
            )
            wall.set_xdata(APPID_SCAFFOLD, xdata)
        area = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
        area.set_xdata(APPID_SCAFFOLD, xdata)

        source_room_label = room_name or room_type.replace("_", " ").title()
        room_label = _room_label_for_width(source_room_label, room_type, rw)
        normalized_room_type = room_type.casefold().replace("-", "_").replace(" ", "_")
        compact_room = (
            normalized_room_type
            in {
                "bathroom",
                "kitchen",
                "utility",
            }
            or min(rw, rh) < 2500.0
        )
        available_label_width = max(rw - (620.0 if compact_room else 480.0), 240.0)
        estimated_character_width = max(len(room_label), 1) * 0.62
        name_height = min(
            150.0 if compact_room else 210.0,
            max(90.0, available_label_width / estimated_character_width),
        )
        name_text = msp.add_text(
            room_label,
            dxfattribs={"layer": "A-ROOM", "height": name_height},
        )
        label_x = rx + min(max(rw * 0.06, 140.0), 280.0)
        label_y = ry + rh - min(max(rh * 0.08, 220.0), 340.0)
        name_text.set_placement(
            Vec2(label_x, label_y),
            align=TextEntityAlignment.LEFT,
        )
        name_text.set_xdata(APPID_SCAFFOLD, xdata)

        area_text = msp.add_text(
            f"{area_m2:.1f} m2",
            dxfattribs={
                "layer": "A-ROOM",
                "height": min(170.0, max(90.0, name_height * 0.72)),
            },
        )
        area_text.set_placement(
            Vec2(label_x, label_y - max(170.0, name_height * 1.2)),
            align=TextEntityAlignment.LEFT,
        )
        area_text.set_xdata(APPID_SCAFFOLD, xdata)
        detail_count = ArchitecturalDetailContributor().contribute(
            msp,
            room_type=room_type,
            room_id=str(room_id),
            rx=rx,
            ry=ry,
            rw=rw,
            rh=rh,
            audit_tag=audit_tag,
        )
        self._draw_dimensions(
            msp,
            rx,
            ry,
            rw,
            rh,
            room,
            offset_x,
            offset_y,
            object_counter,
            audit_tag,
            drawing_scale,
        )
        return detail_count

    def _draw_dimensions(
        self,
        msp: Any,
        rx: float,
        ry: float,
        rw: float,
        rh: float,
        room: Any,
        offset_x: float,
        offset_y: float,
        object_counter: int = 0,
        audit_tag: str = "",
        drawing_scale: int = DEFAULT_DRAWING_SCALE,
    ) -> None:
        dim_offset = 300.0
        dim_dimstyle = f"SCAFFOLD-DIM-PLAN-1-{drawing_scale}"
        room_width_dim_id = f"room-{object_counter}-width"
        room_length_dim_id = f"room-{object_counter}-length"
        p1 = (rx, ry + rh)
        p2 = (rx + rw, ry + rh)
        d = msp.add_aligned_dim(
            p1,
            p2,
            distance=dim_offset,
            dimstyle=dim_dimstyle,
            dxfattribs={"layer": "A-DIMS"},
        )
        d.render()
        d.dimension.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings("DIM", f"dim_id={room_width_dim_id}", audit_tag),
        )

        p3 = (rx, ry)
        p4 = (rx, ry + rh)
        d2 = msp.add_aligned_dim(
            p3,
            p4,
            distance=dim_offset,
            dimstyle=dim_dimstyle,
            dxfattribs={"layer": "A-DIMS"},
        )
        d2.render()
        d2.dimension.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings("DIM", f"dim_id={room_length_dim_id}", audit_tag),
        )

    def _draw_floor_dimensions(
        self,
        msp: Any,
        min_x: float,
        min_y: float,
        max_x: float,
        max_y: float,
        floor_number: int,
        audit_tag: str,
        drawing_scale: int,
        floor: Any,
    ) -> list[dict[str, Any]]:
        """Draw overall footprint dimensions and return their source proof rows."""
        width_mm = max_x - min_x
        length_mm = max_y - min_y
        if width_mm <= 0 or length_mm <= 0:
            raise ValueError(
                f"Floor {floor_number} requires positive overall dimensions"
            )
        dimstyle = f"SCAFFOLD-DIM-PLAN-1-{drawing_scale}"
        dimension_specs = (
            (
                f"floor-{floor_number}-overall-width",
                (min_x, max_y),
                (max_x, max_y),
                300.0,
                "width",
                width_mm,
            ),
            (
                f"floor-{floor_number}-overall-length",
                (min_x, min_y),
                (min_x, max_y),
                -900.0,
                "length",
                length_mm,
            ),
        )
        proof_rows: list[dict[str, Any]] = []
        for dim_id, point_a, point_b, distance, axis, value_mm in dimension_specs:
            dimension = msp.add_aligned_dim(
                point_a,
                point_b,
                distance=distance,
                dimstyle=dimstyle,
                dxfattribs={"layer": "A-DIMS"},
            )
            dimension.render()
            dimension.dimension.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings("DIM", f"dim_id={dim_id}", audit_tag),
            )
            proof_rows.append(
                {
                    "dim_id": dim_id,
                    "source": "persisted_geometry",
                    "source_path": _floor_bounds_source_path(floor, axis),
                    "derivation": "coordinate_extrema:max-min",
                    "entity_type": "floor",
                    "entity_name": f"Floor {floor_number}",
                    "axis": axis,
                    "value_m": value_mm / 1000.0,
                    "expected_mm": value_mm,
                    "tolerance_mm": 1.0,
                    "source_status": "preliminary",
                    "discipline": "architecture",
                }
            )
        return proof_rows

    def _draw_north_arrow(
        self,
        msp: Any,
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        orientation: str,
        audit_tag: str,
    ) -> None:
        rotation = north_arrow_rotation_deg(orientation)
        angle = math.radians(rotation)
        size = 800.0
        # Keep the orientation symbol outside the room footprint. Placing it at
        # an arbitrary percentage of the plan caused it to land inside narrow
        # hallways and bathrooms when the Brief changed.
        x = offset_x + total_w + 1200.0
        y = offset_y + max(1200.0, total_h - 1200.0)
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)
        base = (x, y)
        stem = msp.add_line(base, tip, dxfattribs={"layer": "X-NORT"})
        stem.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings("NORTH", f"orientation={orientation}", audit_tag),
        )
        for head_angle in (angle + math.radians(150), angle - math.radians(150)):
            head = (
                tip[0] + math.cos(head_angle) * size * 0.35,
                tip[1] + math.sin(head_angle) * size * 0.35,
            )
            line = msp.add_line(tip, head, dxfattribs={"layer": "X-NORT"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))
        label = msp.add_text("N", dxfattribs={"layer": "X-NORT", "height": 300})
        label.set_placement(
            Vec2(tip[0], tip[1] + 250), align=TextEntityAlignment.CENTER
        )
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))

    def _draw_auxiliary_views(
        self,
        asm: CompositeAssembler,
        input_data: GeneratorInput,
        floors: list[Any],
        audit_tag: str,
        design_run_id: uuid.UUID,
        export_id: uuid.UUID,
        orientation: str,
        *,
        start_offset_x: float,
        include_roof: bool,
        include_site: bool,
        include_sanitary: bool = True,
        include_electrical: bool = True,
        building_floors: list[Any] | None = None,
        include_sections: bool = True,
        include_elevations: bool = True,
        electrical_topology: ElectricalTopologyModel | None = None,
    ) -> list[dict[str, Any]]:
        """Add source-driven auxiliary views and matching paper layouts."""

        composition = input_data.dxf_composition
        summaries: list[dict[str, Any]] = []
        views: list[ArchitecturalSheetView] = []
        cursor_x = start_offset_x
        ceiling_height_m = (
            _spec_number(input_data.spec_json, "architecture", "ceiling_height_m")
            or _spec_number(input_data.spec_json, "program", "ceiling_height_m")
            or _spec_number(input_data.spec_json, "engineering", "ceiling_height_m")
        )

        if include_electrical and electrical_topology is not None:
            electrical_view = draw_electrical_sld_view(
                asm.msp,
                electrical_topology,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            views.append(electrical_view)
            cursor_x = electrical_view.bounds[2] + 5000.0

        for floor in floors:
            view = draw_reflected_ceiling_view(
                asm.msp,
                floor,
                composition.devices if composition else [],
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                ceiling_height_m=ceiling_height_m,
            )
            if view is not None:
                views.append(view)
                cursor_x = view.bounds[2] + 5000.0

        if include_sanitary:
            sanitary_view = draw_sanitary_riser_view(
                asm.msp,
                composition.routes if composition else [],
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            if sanitary_view is not None:
                views.append(sanitary_view)
                cursor_x = sanitary_view.bounds[2] + 5000.0

        if include_roof:
            view = draw_roof_plan_view(
                asm.msp,
                composition.roof if composition else None,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            if view is not None:
                views.append(view)
                cursor_x = view.bounds[2] + 5000.0

        if include_site and floors:
            ground_floor = min(floors, key=lambda floor: floor.floor_number)
            view = draw_site_plan_view(
                asm.msp,
                composition.site_boundary if composition else None,
                ground_floor,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                orientation=orientation,
            )
            if view is not None:
                views.append(view)
                cursor_x = view.bounds[2] + 5000.0

        whole_building_floors = building_floors or floors
        if include_sections and composition and composition.section_lines:
            section_views = draw_section_views(
                asm.msp,
                whole_building_floors,
                composition.roof,
                composition.footings,
                composition.section_lines,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            views.extend(section_views)
            if section_views:
                cursor_x = section_views[-1].bounds[2] + 5000.0

        if include_elevations and composition:
            elevation_views = draw_elevation_views(
                asm.msp,
                whole_building_floors,
                composition.roof,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            views.extend(elevation_views)

        for view in views:
            drawing_scale = _select_drawing_scale(view.bounds)
            manifest_source_status = _normalize_source_status(view.source_status)
            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                1,
                design_run_id,
                export_id,
                view.bounds,
                drawing_scale,
                0,
                layout_name=view.layout_name,
                sheet_number=view.sheet_number,
                drawing_title=view.drawing_title,
                source_status=manifest_source_status,
            )
            summaries.append(
                {
                    "layout_name": view.layout_name,
                    "drawing_title": view.drawing_title,
                    "sheet_number": view.sheet_number,
                    "drawing_scale": f"1:{drawing_scale}",
                    "entity_count": view.entity_count,
                    "source_status": manifest_source_status,
                    "source_refs": list(view.source_refs),
                    "model_kind": view.model_kind,
                }
            )
        return summaries

    def _draw_paper_space(
        self,
        doc: Any,
        input_data: GeneratorInput,
        audit_tag: str,
        floor_count: int,
        design_run_id: uuid.UUID,
        export_id: uuid.UUID,
        model_bounds: tuple[float, float, float, float],
        drawing_scale: int,
        floor_number: int,
        *,
        layout_name: str = "Layout1",
        sheet_number: str | None = None,
        drawing_title: str | None = None,
        source_status: str | None = None,
    ) -> None:
        if layout_name in doc.layout_names_in_taborder():
            psp = doc.layout(layout_name)
        else:
            psp = doc.new_layout(layout_name)
        try:
            psp.delete_all_entities()
        except AttributeError:
            logger.debug("%s does not support delete_all_entities", layout_name)

        sheet_w, sheet_h = A3_LANDSCAPE_MM
        tb_x = sheet_w - SHEET_MARGIN_MM - TITLE_BLOCK_WIDTH_MM
        tb_y = SHEET_MARGIN_MM
        # Keep the drawing above the delivery information band. This mirrors
        # conventional construction sheets and preserves an exact viewport
        # scale without shrinking the plan into a narrow left column.
        viewport_bottom = tb_y + TITLE_BLOCK_HEIGHT_MM + SHEET_MARGIN_MM
        viewport_width = sheet_w - (2 * SHEET_MARGIN_MM)
        viewport_height = sheet_h - viewport_bottom - SHEET_MARGIN_MM
        min_x, min_y, max_x, max_y = model_bounds
        view_center = ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
        viewport = psp.add_viewport(
            center=(
                SHEET_MARGIN_MM + (viewport_width / 2.0),
                viewport_bottom + (viewport_height / 2.0),
            ),
            size=(viewport_width, viewport_height),
            view_center_point=view_center,
            view_height=viewport_height * float(drawing_scale),
            status=2,
            dxfattribs={"layer": "X-VPORT"},
        )
        viewport.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "VIEWPORT",
                f"scale=1:{drawing_scale}",
                f"floor_count={floor_count}",
                audit_tag,
            ),
        )

        # Insert the SCAFFOLD-TITLEBLOCK block reference on X-TBLK (Hardening §7)
        block_ref = psp.add_blockref(
            "SCAFFOLD-TITLEBLOCK",
            insert=(tb_x, tb_y),
            dxfattribs={"layer": "X-TBLK"},
        )
        source_status_raw = source_status or (
            getattr(input_data.dxf_composition, "source_status", None)
            if input_data.dxf_composition
            else None
        )
        block_ref.add_auto_attribs(
            {
                "PROJECT_CODE": input_data.project_code or "N/A",
                "PROJECT_NAME": input_data.project_name or "SCAFFOLD PROJECT",
                "SHEET_NUMBER": sheet_number
                or floor_plan_sheet_number(floor_number if floor_number > 0 else 1),
                "DRAWING_TITLE": drawing_title
                or floor_plan_drawing_title(
                    floor_number,
                    floor_count,
                ),
                "SCALE": f"1:{drawing_scale}",
                "DATE": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "AUDIT_TAG": audit_tag,
                "DESIGN_RUN_ID": str(design_run_id),
                "EXPORT_ID": str(export_id),
                "SOURCE_STATUS": _normalize_source_status(source_status_raw),
                "LOD_STATUS": "LOD 200",
            }
        )
        block_ref.set_xdata(APPID_SCAFFOLD, xdata_strings("TITLE_BLOCK", audit_tag))

        self._draw_scale_bar(
            psp,
            SHEET_MARGIN_MM,
            tb_y + 10.0,
            audit_tag,
            drawing_scale,
        )
        delivery_notes = [
            "MODEL ORIGIN: BOTTOM-LEFT BUILDING FOOTPRINT",
            f"{CONVENTION_VERSION} / SCALE 1:{drawing_scale}",
        ]
        if self.is_preliminary(input_data.spec_json):
            delivery_notes.append("PRELIMINARY - PENDING ENGINEER SIGN-OFF")
        for index, note_value in enumerate(delivery_notes):
            note = psp.add_text(
                note_value,
                dxfattribs={"layer": "X-TBLK", "height": 2.5},
            )
            note.set_placement(
                Vec2(SHEET_MARGIN_MM, tb_y + 58.0 - (index * 6.0)),
                align=TextEntityAlignment.LEFT,
            )
            note.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings("PAPER_NOTE", audit_tag),
            )

    def _draw_scale_bar(
        self,
        psp: Any,
        x: float,
        y: float,
        audit_tag: str,
        drawing_scale: int,
    ) -> None:
        total_width = (SCALE_BAR_MODEL_LENGTH_M * 1000.0) / drawing_scale
        segment_w = total_width / SCALE_BAR_SEGMENTS
        for index in range(SCALE_BAR_SEGMENTS):
            rect = psp.add_lwpolyline(
                [
                    Vec2(x + index * segment_w, y),
                    Vec2(x + (index + 1) * segment_w, y),
                    Vec2(x + (index + 1) * segment_w, y + 5.0),
                    Vec2(x + index * segment_w, y + 5.0),
                ],
                close=True,
                dxfattribs={"layer": "X-SCBAR"},
            )
            rect.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))
        label = psp.add_text(
            f"0 1 2 3 4 {int(SCALE_BAR_MODEL_LENGTH_M)} m  SCALE 1:{drawing_scale}",
            dxfattribs={"layer": "X-SCBAR", "height": 3.0},
        )
        label.set_placement(Vec2(x, y - 5.0), align=TextEntityAlignment.LEFT)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))
