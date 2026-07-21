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
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.cross_artifact_verifier import (
    build_cross_artifact_verdict,
)
from app.services.generators.dim_label_map_emit import build_dim_label_map
from app.services.generators.drawing_conventions import (
    A3_LANDSCAPE_MM,
    APPID_SCAFFOLD,
    CANONICAL_LAYER_SPECS,
    COARSE_SNAP_MM,
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    LEGACY_LAYER_NAMES,
    SCALE_BAR_LENGTH_MM,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_SHEET_NO,
    TITLE_BLOCK_TITLE,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    coerce_uuid,
    extract_orientation,
    meters_to_snapped_mm,
    north_arrow_rotation_deg,
    safe_float,
    safe_int,
    snap_mm,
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
            "dimscale": 50, "dimtxt": 125, "dimasz": 125, "dimexo": 31.25,
            "dimexe": 62.5, "dimdec": 0, "dimblk": "OBLIQUE",
            "dimtad": 1, "dimlunit": 2, "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-100": {
            "dimscale": 100, "dimtxt": 250, "dimasz": 250, "dimexo": 62.5,
            "dimexe": 125, "dimdec": 0, "dimblk": "OBLIQUE",
            "dimtad": 1, "dimlunit": 2, "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-50": {
            "dimscale": 50, "dimtxt": 125, "dimasz": 150, "dimexo": 31.25,
            "dimexe": 62.5, "dimdec": 0, "dimblk": "CLOSEDFILLED",
            "dimtad": 1, "dimlunit": 2, "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-100": {
            "dimscale": 100, "dimtxt": 250, "dimasz": 300, "dimexo": 62.5,
            "dimexe": 125, "dimdec": 0, "dimblk": "CLOSEDFILLED",
            "dimtad": 1, "dimlunit": 2, "dimzin": 8,
        },
        "SCAFFOLD-DIM-DETAIL-1-20": {
            "dimscale": 20, "dimtxt": 36, "dimasz": 36, "dimexo": 10,
            "dimexe": 20, "dimdec": 0, "dimblk": "OBLIQUE",
            "dimtad": 1, "dimlunit": 2, "dimzin": 8,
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
            "pattern": [0.5, -0.25],
        },
        "DASHED2": {
            "description": "Dashed (2x) __ __ __ __",
            "pattern": [1.0, -0.5],
        },
        "HIDDEN": {
            "description": "Hidden __ __ __ __ __",
            "pattern": [0.25, -0.125],
        },
    }

    def _ensure_linetypes(self) -> None:
        for lt_name, lt_attrs in self.SCAFFOLD_LINETYPE_DEFS.items():
            try:
                self.doc.linetypes.get(lt_name)
            except DXFTableEntryError:
                self.doc.linetypes.new(lt_name, dxfattribs=lt_attrs)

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
            layer.description = spec.description

    TITLEBLOCK_FIELD_DEFS: list[tuple[str, str, float, float, float]] = [
        # (tag, prompt, x_mm, y_mm, height_mm)
        ("PROJECT_CODE",  "Project Code?",             8.0,  67.0,  3.0),
        ("PROJECT_NAME",  "Project Name?",              8.0,  60.0,  3.5),
        ("SHEET_NUMBER",  "Sheet Number?",              8.0,  53.0,  3.0),
        ("DRAWING_TITLE", "Drawing Title?",             8.0,  46.0,  3.5),
        ("SCALE",         "Drawing Scale?",             8.0,  39.0,  3.0),
        ("DATE",          "Date?",                      8.0,  32.0,  3.0),
        ("AUDIT_TAG",     "Audit Tag?",                 8.0,  25.0,  2.0),
        ("DESIGN_RUN_ID", "Design Run ID?",             8.0,  19.0,  2.0),
        ("EXPORT_ID",     "Export ID?",                 8.0,  13.0,  2.0),
        ("SOURCE_STATUS", "Source Status?",             8.0,   7.0,  2.0),
        ("LOD_STATUS",    "LOD Status?",              100.0,  67.0,  3.0),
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
            door_block.add_arc(center=(0, 0), radius=500, start_angle=0, end_angle=90, dxfattribs={"layer": "0"})

        if self.doc.blocks.get("WINDOW") is None:
            win_block = self.doc.blocks.new("WINDOW")
            win_block.add_line((-300, 0), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 0), (-300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 100), (300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((300, 100), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 50), (300, 50), dxfattribs={"layer": "0"})

        self._create_title_block_def()

    def add_anchor(
        self,
        point: tuple[float, float],
        audit_tag: str,
        floor_number: int,
        building_id: str,
        export_id: str,
    ) -> None:
        """Add a DEFPOINTS anchor entity with metadata lineage XDATA."""
        marker = self.msp.add_point(point, dxfattribs={"layer": "A-ANNO"})
        marker.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, audit_tag),
                (1000, f"floor:{floor_number}"),
                (1000, f"building:{building_id}"),
                (1000, f"export_id:{export_id}"),
            ],
        )

    def write_buffer(self) -> bytes:
        buf = io.StringIO()
        self.doc.write(buf)
        return buf.getvalue().encode("utf-8")



class OpeningContributor:
    """Draws door and window inserts from database openings.

    NOTE: Current implementation places openings using position_along_wall_mm
    as raw X coordinate. Full host-wall interpolation requires wall_segments
    data to calculate actual (x, y) from position_along_wall + host wall geometry.
    This is tracked as a known M4 limitation — openings without wall_segment
    references will be placed at approximate positions.
    """

    def contribute(
        self,
        msp: Any,
        openings: list[dict[str, Any]],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        for op in openings:
            # Use position_along_wall_mm as approximate X position.
            # Full implementation would interpolate from host wall start/end points.
            op_x = offset_x + float(op.get("position_along_wall_mm", 0.0))
            op_y = offset_y + 0.0
            op_type = str(op.get("opening_type", "door")).upper()
            if "DOOR" in op_type:
                block_name = "DOOR"
                layer = "A-DOOR"
            else:
                block_name = "WINDOW"
                layer = "A-WIND"
            
            xdata = xdata_strings("OPENING", f"opening_id={op.get('id')}", audit_tag)
            ref = msp.add_blockref(block_name, (op_x, op_y), dxfattribs={"layer": layer})
            ref.set_xdata(APPID_SCAFFOLD, xdata)


class ElectricalContributor:
    """Draws electrical symbol points and text labels."""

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
            
            x_mm = float(getattr(dev, "x_mm", 0.0) if hasattr(dev, "x_mm") else dev.get("x_mm", 0.0))
            y_mm = float(getattr(dev, "y_mm", 0.0) if hasattr(dev, "y_mm") else dev.get("y_mm", 0.0))
            dx = offset_x + x_mm
            dy = offset_y + y_mm
            
            dev_type = str(getattr(dev, "device_type", "") if hasattr(dev, "device_type") else dev.get("device_type", ""))
            dev_id = str(getattr(dev, "id", "") if hasattr(dev, "id") else dev.get("id", ""))
            dev_label = str(getattr(dev, "label", "") if hasattr(dev, "label") else dev.get("label", ""))
            
            layer = "E-LIGHT" if "light" in dev_type.lower() else "E-POWER"
            xdata = xdata_strings("DEVICE", f"device_id={dev_id}", f"type={dev_type}", audit_tag)
            pt = msp.add_point((dx, dy), dxfattribs={"layer": layer})
            pt.set_xdata(APPID_SCAFFOLD, xdata)
            
            label_text = dev_label or dev_type.upper()[:4]
            lbl = msp.add_text(label_text, dxfattribs={"layer": layer, "height": 100})
            lbl.set_placement(Vec2(dx + 100, dy + 100))
            lbl.set_xdata(APPID_SCAFFOLD, xdata)


class SanitaryContributor:
    """Draw traceable sanitary routes from the persisted route model."""

    def contribute(
        self,
        msp: Any,
        routes: list[Any],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        floor_number: int,
    ) -> None:
        for route in routes:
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
            vertices = list(
                getattr(route, "vertices", [])
                if hasattr(route, "vertices")
                else route.get("vertices", [])
            )
            diameter_mm = float(
                getattr(route, "diameter_mm", 0.0)
                if hasattr(route, "diameter_mm")
                else route.get("diameter_mm", 0.0)
            )
            slope_percent = (
                getattr(route, "slope_percent", None)
                if hasattr(route, "slope_percent")
                else route.get("slope_percent")
            )
            source_status = str(
                getattr(route, "source_status", "needs_data")
                if hasattr(route, "source_status")
                else route.get("source_status", "needs_data")
            )
            material = str(
                getattr(route, "material", "")
                if hasattr(route, "material")
                else route.get("material", "")
            )
            route_label = (
                getattr(route, "label", None)
                if hasattr(route, "label")
                else route.get("label")
            )

            layer = "S-VENT" if "vent" in route_type.lower() else "S-PIPE"
            xdata = xdata_strings(
                "ROUTE",
                f"route_id={route_id}",
                f"type={route_type}",
                f"source_status={source_status}",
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
                    f"DN{diameter_mm:g}",
                ]
                if material:
                    label_parts.append(material.upper())
                if slope_percent is not None:
                    label_parts.append(f"S={float(slope_percent):g}%")
                midpoint = points[len(points) // 2]
                label = msp.add_text(
                    " ".join(label_parts),
                    dxfattribs={"layer": "S-TEXT", "height": 100},
                )
                label.set_placement(Vec2(midpoint[0] + 100, midpoint[1] + 100))
                label.set_xdata(APPID_SCAFFOLD, xdata)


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
        project_code = input_data.project_code
        spec_version = input_data.spec_version
        design_run_id = input_data.design_run_id
        export_id = input_data.export_id or uuid.uuid4()

        audit_tag = build_audit_tag(
            project_code,
            spec_version,
            design_run_id,
            export_id,
        )
        orientation = extract_orientation(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)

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
                    f_rooms.append({
                        "id": room.room_id,
                        "name": room.name,
                        "type": room.room_type,
                        "room_type": room.room_type,
                        "width_m": room.width,
                        "length_m": room.length,
                        "area_m2": room.area_m2,
                        "x": room.x,
                        "y": room.y
                    })
                floors.append(
                    DXFFloorInput(
                        floor_id=layout.floor_id,
                        floor_number=layout.floor_number,
                        level_z_mm=float((layout.floor_number - 1) * 3000.0),
                        footprint=[],
                        rooms=f_rooms,
                        wall_segments=[],
                        openings=[]
                    )
                )

        dxf_mode = input_data.spec_json.get("dxf_composition_mode", "mode_1")

        # Fallback if no floors generated
        if not floors:
            asm = CompositeAssembler()
            content = asm.write_buffer()
            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata={"floor_count": 0}
            )

        # If project has <= 1 floor, always output a single physical DXF file
        if len(floors) <= 1:
            asm = CompositeAssembler()
            floor = floors[0]
            object_counter = 0
            
            # calculate width/length
            total_w = 10000.0
            total_h = 10000.0
            if floor.rooms:
                max_x = max((float(r.get("x", 0.0)) + float(r.get("width_m", r.get("width", 3.0)))) for r in floor.rooms)
                max_y = max((float(r.get("y", 0.0)) + float(r.get("length_m", r.get("length", 4.0)))) for r in floor.rooms)
                total_w = meters_to_snapped_mm(max_x)
                total_h = meters_to_snapped_mm(max_y)

            self._draw_grid(asm.msp, total_w, total_h, 0.0, 0.0, audit_tag)
            for room in floor.rooms:
                object_counter += 1
                source_status = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
                self._draw_room(asm.msp, room, object_counter, 0.0, 0.0, audit_tag, source_status)
            
            # Draw actual openings if database has them
            if floor.openings:
                OpeningContributor().contribute(asm.msp, floor.openings, 0.0, 0.0, audit_tag)

            # Draw electrical devices and sanitary routes if present
            if input_data.dxf_composition:
                if input_data.dxf_composition.devices:
                    ElectricalContributor().contribute(asm.msp, input_data.dxf_composition.devices, 0.0, 0.0, audit_tag, floor.floor_number)
                if input_data.dxf_composition.routes:
                    SanitaryContributor().contribute(asm.msp, input_data.dxf_composition.routes, 0.0, 0.0, audit_tag, floor.floor_number)

            self._draw_north_arrow(asm.msp, total_w, total_h, 0.0, 0.0, orientation, audit_tag)

            self._draw_model_notes(asm.msp, _TempFloorLayout(f"Floor {floor.floor_number}", floor.floor_number), total_h, 0.0, 0.0, is_prelim, audit_tag)
            self._draw_paper_space(asm.doc, input_data, audit_tag, 1, design_run_id, export_id)
            asm.add_anchor((0.0, 0.0), audit_tag, floor.floor_number, str(design_run_id), str(export_id))

            content = asm.write_buffer()
            
            source_status_raw = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "floor_count": 1,
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{DEFAULT_DRAWING_SCALE}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
            }
                
            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata
            )

        elif dxf_mode == "mode_2":
            # Mode 2: Combined Side-by-side DXF in one drawing file
            asm = CompositeAssembler()
            object_counter = 0
            offset_x = 0.0

            for floor in floors:
                total_w = 10000.0
                total_h = 10000.0
                if floor.rooms:
                    max_x = max((float(r.get("x", 0.0)) + float(r.get("width_m", r.get("width", 3.0)))) for r in floor.rooms)
                    max_y = max((float(r.get("y", 0.0)) + float(r.get("length_m", r.get("length", 4.0)))) for r in floor.rooms)
                    total_w = meters_to_snapped_mm(max_x)
                    total_h = meters_to_snapped_mm(max_y)

                self._draw_grid(asm.msp, total_w, total_h, offset_x, 0.0, audit_tag)
                for room in floor.rooms:
                    object_counter += 1
                    source_status = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
                    self._draw_room(asm.msp, room, object_counter, offset_x, 0.0, audit_tag, source_status)

                if floor.openings:
                    OpeningContributor().contribute(asm.msp, floor.openings, offset_x, 0.0, audit_tag)

                if input_data.dxf_composition:
                    if input_data.dxf_composition.devices:
                        ElectricalContributor().contribute(asm.msp, input_data.dxf_composition.devices, offset_x, 0.0, audit_tag, floor.floor_number)
                    if input_data.dxf_composition.routes:
                        SanitaryContributor().contribute(asm.msp, input_data.dxf_composition.routes, offset_x, 0.0, audit_tag, floor.floor_number)

                self._draw_north_arrow(asm.msp, total_w, total_h, offset_x, 0.0, orientation, audit_tag)

                self._draw_model_notes(asm.msp, _TempFloorLayout(f"Floor {floor.floor_number}", floor.floor_number), total_h, offset_x, 0.0, is_prelim, audit_tag)
                asm.add_anchor((offset_x, 0.0), audit_tag, floor.floor_number, str(design_run_id), str(export_id))

                # Offset next floor: width + 5000mm spacing gap
                offset_x += total_w + 5000.0

            self._draw_paper_space(asm.doc, input_data, audit_tag, len(floors), design_run_id, export_id)
            content = asm.write_buffer()
            
            source_status_raw = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{DEFAULT_DRAWING_SCALE}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
            }
                
            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata
            )

        else:
            # Mode 1 Default: Zipped package of separate floor files
            zip_buffer = io.BytesIO()
            file_manifests = []
            object_counter = 0

            with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                for floor in floors:
                    asm = CompositeAssembler()

                    total_w = 10000.0
                    total_h = 10000.0
                    if floor.rooms:
                        max_x = max((float(r.get("x", 0.0)) + float(r.get("width_m", r.get("width", 3.0)))) for r in floor.rooms)
                        max_y = max((float(r.get("y", 0.0)) + float(r.get("length_m", r.get("length", 4.0)))) for r in floor.rooms)
                        total_w = meters_to_snapped_mm(max_x)
                        total_h = meters_to_snapped_mm(max_y)
                    raw_status = getattr(input_data.dxf_composition, "source_status", "needs_data") if input_data.dxf_composition else "needs_data"
                    normalized_status = _normalize_source_status(raw_status)

                    self._draw_grid(asm.msp, total_w, total_h, 0.0, 0.0, audit_tag)
                    dim_source_entries = []
                    for room in floor.rooms:
                        object_counter += 1
                        source_status = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
                        self._draw_room(asm.msp, room, object_counter, 0.0, 0.0, audit_tag, source_status)
                        # Build dim_source_map entry using same object_counter as _draw_dimensions
                        room_name = room.get("name", f"Room-{object_counter}")
                        width_m = float(room.get("width_m", room.get("width", 3.0)))
                        length_m = float(room.get("length_m", room.get("length", 4.0)))
                        room_source_path = f"dxf_composition.floors[{floor.floor_number}].rooms[{object_counter}]"
                        dim_source_entries.append({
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
                        })
                        dim_source_entries.append({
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
                        })

                    if floor.openings:
                        OpeningContributor().contribute(asm.msp, floor.openings, 0.0, 0.0, audit_tag)

                    if input_data.dxf_composition:
                        if input_data.dxf_composition.devices:
                            ElectricalContributor().contribute(asm.msp, input_data.dxf_composition.devices, 0.0, 0.0, audit_tag, floor.floor_number)
                        if input_data.dxf_composition.routes:
                            SanitaryContributor().contribute(asm.msp, input_data.dxf_composition.routes, 0.0, 0.0, audit_tag, floor.floor_number)

                    self._draw_north_arrow(asm.msp, total_w, total_h, 0.0, 0.0, orientation, audit_tag)

                    self._draw_model_notes(asm.msp, _TempFloorLayout(f"Floor {floor.floor_number}", floor.floor_number), total_h, 0.0, 0.0, is_prelim, audit_tag)
                    self._draw_paper_space(asm.doc, input_data, audit_tag, 1, design_run_id, export_id)
                    
                    asm.add_anchor((0.0, 0.0), audit_tag, floor.floor_number, str(design_run_id), str(export_id))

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
                    dim_map_path = f"proofs/dim_source_map_floor-{floor.floor_number}.json"
                    zf.writestr(dim_map_path, dim_map_json)
                    dim_map_sha = hashlib.sha256(dim_map_json).hexdigest()

                    # Write dim_label_map proof file (D3)
                    dim_label_json, dim_label_sha = build_dim_label_map(dim_source_entries)
                    dim_label_path = f"proofs/dim_label_map_floor-{floor.floor_number}.json"
                    zf.writestr(dim_label_path, dim_label_json)

                    file_manifests.append({
                        "floor_number": floor.floor_number,
                        "dxf_file": file_path,
                        "sha256": sha256_hash,
                        "bytes": len(floor_dxf_bytes),
                        "source_status": normalized_status,
                        "source_status_by_discipline": {
                            "architecture": normalized_status,
                            "electrical": "needs_data",
                            "sanitary": "needs_data",
                            "civil": "needs_data",
                        },
                        "proofs": {
                            "dim_source_map": dim_map_path,
                            "dim_label_map": dim_label_path,
                        },
                        "proof_hashes": {
                            "dim_source_map": dim_map_sha,
                            "dim_label_map": dim_label_sha,
                        },
                    })

                # Write manifest.json — aligned with DXF Composition Spec v2 §5.1.1
                building_id_str = str(input_data.dxf_composition.building_id) if input_data.dxf_composition else str(design_run_id)
                manifest = {
                    "schema": "scaffold.dxf.manifest/2",
                    "project_id": str(input_data.project_id),
                    "spec_version": input_data.spec_version,
                    "design_run_id": str(design_run_id),
                    "building_id": building_id_str,
                    "export_id": str(export_id),
                    "audit_tag": audit_tag,
                    "floor_count": len(floors),
                    "composition_mode": "per_floor",
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "floors": file_manifests,
                }
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))

            # Write cross_artifact_verdict.json (D5) — must read back from buffer
            # after closing the write context
            written_bytes = zip_buffer.getvalue()
            with zipfile.ZipFile(io.BytesIO(written_bytes), "r") as zf_read:
                bundle = {n: zf_read.read(n) for n in zf_read.namelist()}
            verdict_data = build_cross_artifact_verdict(manifest, bundle)
            # Re-open ZIP, re-write everything plus the verdict
            final_buf = io.BytesIO()
            with zipfile.ZipFile(final_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf_out:
                for name, data in bundle.items():
                    zf_out.writestr(name, data)
                zf_out.writestr(
                    "proofs/cross_artifact_verdict.json",
                    json.dumps(verdict_data, indent=2),
                )

            content = final_buf.getvalue()
            
            source_status_raw = getattr(input_data.dxf_composition, "source_status", None) if input_data.dxf_composition else None
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{DEFAULT_DRAWING_SCALE}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="zip",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata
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
            floor_number = safe_int(room.get("floor_number"), 1)
            floor_key = str(room.get("floor_id") or f"floor-{floor_number}")
            floor_entry = floors.setdefault(
                floor_key,
                {
                    "floor_id": coerce_uuid(room.get("floor_id") or floor_key, "floor"),
                    "floor_name": str(room.get("floor_name") or f"Floor {floor_number}"),
                    "floor_number": floor_number,
                    "rooms": [],
                },
            )
            width_m = safe_float(room.get("width_m"), 3.0)
            length_m = safe_float(room.get("length_m"), 4.0)
            name = str(room.get("name") or "Room")
            room_area = safe_float(
                room.get("area_m2"),
                area_by_name.get(name.casefold(), width_m * length_m),
            )
            if room_area <= 0:
                room_area = area_by_name.get(name.casefold(), width_m * length_m)
            floor_entry["rooms"].append(
                {
                    "id": coerce_uuid(room.get("id") or name, f"{floor_key}:room"),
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

    def _draw_grid(self, msp: Any, total_w: float, total_h: float, offset_x: float, offset_y: float, audit_tag: str) -> None:
        grid_step = 1000
        for gx in range(0, int(total_w) + grid_step, grid_step):
            line = msp.add_line((offset_x + float(gx), offset_y + 0.0), (offset_x + float(gx), offset_y + total_h), dxfattribs={"layer": "A-GRID"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("GRID", audit_tag))
        for gy in range(0, int(total_h) + grid_step, grid_step):
            line = msp.add_line((offset_x + 0.0, offset_y + float(gy)), (offset_x + total_w, offset_y + float(gy)), dxfattribs={"layer": "A-GRID"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("GRID", audit_tag))

    def _draw_room(self, msp: Any, room: Any, object_counter: int, offset_x: float, offset_y: float, audit_tag: str, source_status: str | None = None) -> None:
        rx = offset_x + meters_to_snapped_mm(room.x if hasattr(room, "x") else room.get("x", 0.0))
        ry = offset_y + meters_to_snapped_mm(room.y if hasattr(room, "y") else room.get("y", 0.0))
        
        width = room.width if hasattr(room, "width") else room.get("width_m", room.get("width", 3.0))
        length = room.length if hasattr(room, "length") else room.get("length_m", room.get("length", 4.0))
        room_id = room.room_id if hasattr(room, "room_id") else room.get("id", room.get("room_id", ""))
        room_name = room.name if hasattr(room, "name") else room.get("name", "Room")
        room_type = room.room_type if hasattr(room, "room_type") else room.get("type", room.get("room_type", "bedroom"))
        area_m2 = room.area_m2 if hasattr(room, "area_m2") else room.get("area_m2", 12.0)

        rw = max(COARSE_SNAP_MM, meters_to_snapped_mm(width))
        rh = max(COARSE_SNAP_MM, meters_to_snapped_mm(length))
        
        points = [
            Vec2(rx, ry),
            Vec2(snap_mm(rx + rw), ry),
            Vec2(snap_mm(rx + rw), snap_mm(ry + rh)),
            Vec2(rx, snap_mm(ry + rh)),
        ]
        xdata = xdata_strings(
            "ROOM",
            f"object-{object_counter}",
            f"room_id={room_id}",
            f"name={room_name}",
            f"type={room_type}",
            audit_tag,
        )

        wall = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-WALL"})
        wall.set_xdata(APPID_SCAFFOLD, xdata)
        area = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
        area.set_xdata(APPID_SCAFFOLD, xdata)

        cx = rx + rw / 2.0
        cy = ry + rh / 2.0
        room_label = room_type.upper()
        name_text = msp.add_text(room_label, dxfattribs={"layer": "A-ROOM", "height": 250})
        name_text.set_placement(Vec2(cx, cy + 150), align=TextEntityAlignment.CENTER)
        name_text.set_xdata(APPID_SCAFFOLD, xdata)

        area_text = msp.add_text(f"{area_m2:.1f} m\u00b2", dxfattribs={"layer": "A-ROOM", "height": 180})
        area_text.set_placement(Vec2(cx, cy - 150), align=TextEntityAlignment.CENTER)
        area_text.set_xdata(APPID_SCAFFOLD, xdata)
        self._draw_dimensions(msp, rx, ry, rw, rh, room, offset_x, offset_y, object_counter, audit_tag)

        # Fallback door/window mockups if openings are empty and source_status is not verified
        openings_list = getattr(room, "openings", room.get("openings", []) if isinstance(room, dict) else [])
        if not openings_list and source_status not in ("verified", "db_verified"):
            door_x = rx + rw * 0.3
            door = msp.add_blockref("DOOR", (door_x, ry), dxfattribs={"layer": "A-DOOR"})
            door.set_xdata(APPID_SCAFFOLD, xdata)
            door2 = msp.add_blockref("DOOR", (rx + rw * 0.6, ry), dxfattribs={"layer": "A-DOOR"})
            door2.set_xdata(APPID_SCAFFOLD, xdata)

            win_x = rx + rw * 0.4
            window = msp.add_blockref("WINDOW", (win_x, ry + rh), dxfattribs={"layer": "A-WIND"})
            window.set_xdata(APPID_SCAFFOLD, xdata)

    def _draw_dimensions(self, msp: Any, rx: float, ry: float, rw: float, rh: float, room: Any, offset_x: float, offset_y: float, object_counter: int = 0, audit_tag: str = "") -> None:
        dim_offset = 300.0
        dim_dimstyle = "SCAFFOLD-DIM-PLAN-1-50"
        room_width_dim_id = f"room-{object_counter}-width"
        room_length_dim_id = f"room-{object_counter}-length"
        p1 = (rx, ry + rh)
        p2 = (rx + rw, ry + rh)
        d = msp.add_aligned_dim(p1, p2, distance=dim_offset + rh, dxfattribs={"layer": "A-DIMS"})
        d.render()
        # DimStyleOverride wraps the DIMENSION entity; access .dimension for the real entity
        d.dimension.dxf.dimstyle = dim_dimstyle
        d.dimension.set_xdata(APPID_SCAFFOLD, xdata_strings("DIM", f"dim_id={room_width_dim_id}", audit_tag))

        p3 = (rx, ry)
        p4 = (rx, ry + rh)
        d2 = msp.add_aligned_dim(p3, p4, distance=rw + dim_offset, dxfattribs={"layer": "A-DIMS"})
        d2.render()
        d2.dimension.dxf.dimstyle = dim_dimstyle
        d2.dimension.set_xdata(APPID_SCAFFOLD, xdata_strings("DIM", f"dim_id={room_length_dim_id}", audit_tag))

        width = room.width if hasattr(room, "width") else room.get("width_m", room.get("width", 3.0))
        length = room.length if hasattr(room, "length") else room.get("length_m", room.get("length", 4.0))

        msp.add_text(f"{width:.2f} m", dxfattribs={"layer": "A-ANNO", "height": 180}).set_placement(
            Vec2(rx + rw / 2.0, ry + rh + dim_offset + 80), align=TextEntityAlignment.CENTER,
        )
        msp.add_text(f"{length:.2f} m", dxfattribs={"layer": "A-ANNO", "height": 180}).set_placement(
            Vec2(rx + rw + dim_offset + 150, ry + rh / 2.0), align=TextEntityAlignment.CENTER,
        )

    def _draw_north_arrow(self, msp: Any, total_w: float, total_h: float, offset_x: float, offset_y: float, orientation: str, audit_tag: str) -> None:
        rotation = north_arrow_rotation_deg(orientation)
        angle = math.radians(rotation)
        size = 800.0
        x = offset_x + max(1000.0, total_w - 1200.0)
        y = offset_y + max(1000.0, total_h - 1200.0)
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)
        base = (x, y)
        stem = msp.add_line(base, tip, dxfattribs={"layer": "X-NORT"})
        stem.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", f"orientation={orientation}", audit_tag))
        for head_angle in (angle + math.radians(150), angle - math.radians(150)):
            head = (
                tip[0] + math.cos(head_angle) * size * 0.35,
                tip[1] + math.sin(head_angle) * size * 0.35,
            )
            line = msp.add_line(tip, head, dxfattribs={"layer": "X-NORT"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))
        label = msp.add_text("N", dxfattribs={"layer": "X-NORT", "height": 300})
        label.set_placement(Vec2(tip[0], tip[1] + 250), align=TextEntityAlignment.CENTER)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))

    def _draw_model_notes(self, msp: Any, floor_layout: Any, total_h: float, offset_x: float, offset_y: float, is_prelim: bool, audit_tag: str) -> None:
        lines = [
            f"{floor_layout.floor_name} - origin at bottom-left building footprint",
            f"{CONVENTION_VERSION} / SCALE 1:{DEFAULT_DRAWING_SCALE}",
        ]
        if is_prelim:
            lines.append("PRELIMINARY - pending engineer sign-off")
        for index, text_value in enumerate(lines):
            text = msp.add_text(text_value, dxfattribs={"layer": "A-ANNO", "height": 220})
            text.set_placement(Vec2(offset_x, offset_y + total_h + 700.0 + (index * 350.0)), align=TextEntityAlignment.LEFT)
            text.set_xdata(APPID_SCAFFOLD, xdata_strings("NOTE", audit_tag))

    def _draw_paper_space(
        self,
        doc: Any,
        input_data: GeneratorInput,
        audit_tag: str,
        floor_count: int,
        design_run_id: uuid.UUID,
        export_id: uuid.UUID,
    ) -> None:
        psp = doc.layout("Layout1")
        try:
            psp.delete_all_entities()
        except AttributeError:
            logger.debug("Layout1 does not support delete_all_entities")

        sheet_w, _sheet_h = A3_LANDSCAPE_MM
        tb_x = sheet_w - SHEET_MARGIN_MM - TITLE_BLOCK_WIDTH_MM
        tb_y = SHEET_MARGIN_MM

        # Insert the SCAFFOLD-TITLEBLOCK block reference on X-TBLK (Hardening §7)
        block_ref = psp.add_blockref(
            "SCAFFOLD-TITLEBLOCK",
            insert=(tb_x, tb_y),
            dxfattribs={"layer": "X-TBLK"},
        )
        source_status_raw = (
            getattr(input_data.dxf_composition, "source_status", None)
            if input_data.dxf_composition else None
        )
        block_ref.add_auto_attribs({
            "PROJECT_CODE": input_data.project_code or "N/A",
            "PROJECT_NAME": input_data.project_name or "SCAFFOLD PROJECT",
            "SHEET_NUMBER": TITLE_BLOCK_SHEET_NO,
            "DRAWING_TITLE": TITLE_BLOCK_TITLE,
            "SCALE": f"1:{DEFAULT_DRAWING_SCALE}",
            "DATE": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "AUDIT_TAG": audit_tag,
            "DESIGN_RUN_ID": str(design_run_id),
            "EXPORT_ID": str(export_id),
            "SOURCE_STATUS": _normalize_source_status(source_status_raw),
            "LOD_STATUS": "LOD 200",
        })
        block_ref.set_xdata(APPID_SCAFFOLD, xdata_strings("TITLE_BLOCK", audit_tag))

        self._draw_scale_bar(psp, tb_x, tb_y + TITLE_BLOCK_HEIGHT_MM + 10.0, audit_tag)

    def _draw_scale_bar(self, psp: Any, x: float, y: float, audit_tag: str) -> None:
        segment_w = SCALE_BAR_LENGTH_MM / SCALE_BAR_SEGMENTS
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
            f"0 1 2 3 4 {int(SCALE_BAR_MODEL_LENGTH_M)} m  SCALE 1:{DEFAULT_DRAWING_SCALE}",
            dxfattribs={"layer": "X-SCBAR", "height": 3.0},
        )
        label.set_placement(Vec2(x, y - 5.0), align=TextEntityAlignment.LEFT)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))
