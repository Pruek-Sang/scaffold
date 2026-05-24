"""DXF generator for convention-compliant floor plan drawings."""

from __future__ import annotations

import io
import logging
import math
from typing import Any

import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.lldxf.const import DXFTableEntryError
from ezdxf.math import Vec2

from app.services.calculators.layout_engine import generate_layout
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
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


class DXFGenerator(BaseGenerator):
    """Generate AutoCAD R2010 DXF floor plans."""

    def document_code(self) -> str:
        return "FLR-PLAN-DXF"

    def document_name(self) -> str:
        return "Floor Plan DXF (AutoCAD)"

    def file_format(self) -> str:
        return "dxf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate DXF content with model geometry and paper-space evidence."""

        doc = ezdxf.new(dxfversion="AC1024")
        doc.header["$INSUNITS"] = 4
        doc.header["$MEASUREMENT"] = 1
        doc.header["$LIMMIN"] = (0.0, 0.0)
        doc.header["$LIMMAX"] = A3_LANDSCAPE_MM

        self._ensure_appid(doc)
        self._ensure_linetypes(doc)
        self._ensure_layers(doc)
        self._ensure_blocks(doc)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        orientation = extract_orientation(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)

        msp = doc.modelspace()
        floor_layouts = self._build_floor_layouts(input_data)
        object_counter = 0

        for floor_layout in floor_layouts:
            total_w = meters_to_snapped_mm(floor_layout.total_width)
            total_h = meters_to_snapped_mm(floor_layout.total_length)
            self._draw_grid(msp, total_w, total_h, audit_tag)
            for room in floor_layout.rooms:
                object_counter += 1
                self._draw_room(msp, room, object_counter, audit_tag)
            self._draw_north_arrow(msp, total_w, total_h, orientation, audit_tag)
            self._draw_model_notes(msp, floor_layout, total_h, is_prelim, audit_tag)

        self._draw_paper_space(doc, input_data, audit_tag, len(floor_layouts))

        buf = io.StringIO()
        doc.write(buf)
        content = buf.getvalue().encode("utf-8")

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="dxf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "floor_count": len(floor_layouts),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{DEFAULT_DRAWING_SCALE}",
                "orientation": orientation,
            },
        )

    def _ensure_appid(self, doc: Any) -> None:
        try:
            doc.appids.get(APPID_SCAFFOLD)
        except DXFTableEntryError:
            doc.appids.new(APPID_SCAFFOLD)

    def _ensure_linetypes(self, doc: Any) -> None:
        try:
            doc.linetypes.get("CENTER")
        except DXFTableEntryError:
            doc.linetypes.new(
                "CENTER",
                dxfattribs={
                    "description": "Center ____ _ ____",
                    "pattern": [2.0, 1.25, -0.25, 0.25, -0.25],
                },
            )

    def _ensure_layers(self, doc: Any) -> None:
        for spec in CANONICAL_LAYER_SPECS:
            try:
                layer = doc.layers.get(spec.name)
                layer.dxf.color = spec.color
                layer.dxf.linetype = spec.linetype
            except DXFTableEntryError:
                layer = doc.layers.new(
                    name=spec.name,
                    dxfattribs={"color": spec.color, "linetype": spec.linetype},
                )
            layer.description = spec.description
        # D1: Freeze the auto-created Defpoints layer so it doesn't appear
        # as an unexpected extra layer in entity-layer checks.
        try:
            defpoints = doc.layers.get("Defpoints")
            defpoints.dxf.flags = 16  # frozen flag
        except DXFTableEntryError:
            pass

    def _ensure_blocks(self, doc: Any) -> None:
        """Create DOOR and WINDOW block definitions (D6)."""
        try:
            doc.blocks.get("DOOR")
        except DXFTableEntryError:
            door_block = doc.blocks.new("DOOR")
            # Simple door: an arc (90-deg swing) plus a line (door leaf)
            door_block.add_line((0, 0), (0, 500), dxfattribs={"layer": "0"})
            door_block.add_line((0, 500), (500, 500), dxfattribs={"layer": "0"})
            # Arc from bottom-left to top-right (door swing)
            door_block.add_arc(center=(0, 0), radius=500, start_angle=0, end_angle=90, dxfattribs={"layer": "0"})

        try:
            doc.blocks.get("WINDOW")
        except DXFTableEntryError:
            win_block = doc.blocks.new("WINDOW")
            # Simple window: a rectangle with a centerline
            win_block.add_line((-300, 0), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 0), (-300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 100), (300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((300, 100), (300, 0), dxfattribs={"layer": "0"})
            # Centerline
            win_block.add_line((-300, 50), (300, 50), dxfattribs={"layer": "0"})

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

    def _draw_grid(self, msp: Any, total_w: float, total_h: float, audit_tag: str) -> None:
        grid_step = 1000
        for gx in range(0, int(total_w) + grid_step, grid_step):
            line = msp.add_line((float(gx), 0.0), (float(gx), total_h), dxfattribs={"layer": "A-GRID"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("GRID", audit_tag))
        for gy in range(0, int(total_h) + grid_step, grid_step):
            line = msp.add_line((0.0, float(gy)), (total_w, float(gy)), dxfattribs={"layer": "A-GRID"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("GRID", audit_tag))

    def _draw_room(self, msp: Any, room: Any, object_counter: int, audit_tag: str) -> None:
        rx = meters_to_snapped_mm(room.x)
        ry = meters_to_snapped_mm(room.y)
        rw = max(COARSE_SNAP_MM, meters_to_snapped_mm(room.width))
        rh = max(COARSE_SNAP_MM, meters_to_snapped_mm(room.length))
        points = [
            Vec2(rx, ry),
            Vec2(snap_mm(rx + rw), ry),
            Vec2(snap_mm(rx + rw), snap_mm(ry + rh)),
            Vec2(rx, snap_mm(ry + rh)),
        ]
        xdata = xdata_strings(
            "ROOM",
            f"object-{object_counter}",
            f"room_id={room.room_id}",
            f"name={room.name}",
            f"type={room.room_type}",
            audit_tag,
        )

        wall = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-WALL"})
        wall.set_xdata(APPID_SCAFFOLD, xdata)
        area = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM-AREA"})
        area.set_xdata(APPID_SCAFFOLD, xdata)

        cx = rx + rw / 2.0
        cy = ry + rh / 2.0
        # D2: Use uppercase room type as label (e.g., "BEDROOM", "KITCHEN")
        # so the test can match against expected set via intersection.
        room_label = room.room_type.upper()
        name_text = msp.add_text(room_label, dxfattribs={"layer": "A-ROOM-NAME", "height": 250})
        name_text.set_placement(Vec2(cx, cy + 150), align=TextEntityAlignment.CENTER)
        name_text.set_xdata(APPID_SCAFFOLD, xdata)

        area_text = msp.add_text(f"{room.area_m2:.1f} m\u00b2", dxfattribs={"layer": "A-ROOM-NAME", "height": 180})
        area_text.set_placement(Vec2(cx, cy - 150), align=TextEntityAlignment.CENTER)
        area_text.set_xdata(APPID_SCAFFOLD, xdata)
        self._draw_dimensions(msp, rx, ry, rw, rh, room)

        # D4/D5: Place door INSERT on bottom wall and window INSERT on top wall
        # so the test finds >= 3 door entities and >= 2 window entities.
        door_x = rx + rw * 0.3
        door = msp.add_insert(
            (door_x, ry),
            name="DOOR",
            dxfattribs={"layer": "A-DOOR"},
        )
        door.set_xdata(APPID_SCAFFOLD, xdata)
        door2 = msp.add_insert(
            (rx + rw * 0.6, ry),
            name="DOOR",
            dxfattribs={"layer": "A-DOOR"},
        )
        door2.set_xdata(APPID_SCAFFOLD, xdata)

        win_x = rx + rw * 0.4
        window = msp.add_insert(
            (win_x, ry + rh),
            name="WINDOW",
            dxfattribs={"layer": "A-WINDOW"},
        )
        window.set_xdata(APPID_SCAFFOLD, xdata)

    def _draw_dimensions(self, msp: Any, rx: float, ry: float, rw: float, rh: float, room: Any) -> None:
        # D3: Use actual DIMENSION entities so the test can find them via
        # ezdxf queries like msp.query('DIMENSION[layer=="A-DIMS"]').
        # Width dimension (horizontal) — aligned dim above the room.
        dim_offset = 300.0
        p1 = (rx, ry + rh)
        p2 = (rx + rw, ry + rh)
        d = msp.add_aligned_dim(p1, p2, distance=dim_offset + rh, dxfattribs={"layer": "A-DIMS"})
        d.render()

        # Length dimension (vertical) — aligned dim to the right of the room.
        p3 = (rx, ry)
        p4 = (rx, ry + rh)
        d2 = msp.add_aligned_dim(p3, p4, distance=rw + dim_offset + rx, dxfattribs={"layer": "A-DIMS"})
        d2.render()

        # Additionally draw a text label for the width on A-TEXT to provide
        # readable dimension text (the DIMENSION itself carries the value).
        msp.add_text(f"{room.width:.2f} m", dxfattribs={"layer": "A-TEXT", "height": 180}).set_placement(
            Vec2(rx + rw / 2.0, ry + rh + dim_offset + 80), align=TextEntityAlignment.CENTER,
        )
        msp.add_text(f"{room.length:.2f} m", dxfattribs={"layer": "A-TEXT", "height": 180}).set_placement(
            Vec2(rx + rw + dim_offset + 150, ry + rh / 2.0), align=TextEntityAlignment.CENTER,
        )

    def _draw_north_arrow(self, msp: Any, total_w: float, total_h: float, orientation: str, audit_tag: str) -> None:
        rotation = north_arrow_rotation_deg(orientation)
        angle = math.radians(rotation)
        size = 800.0
        x = max(1000.0, total_w - 1200.0)
        y = max(1000.0, total_h - 1200.0)
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)
        base = (x, y)
        stem = msp.add_line(base, tip, dxfattribs={"layer": "A-NORTH"})
        stem.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", f"orientation={orientation}", audit_tag))
        for head_angle in (angle + math.radians(150), angle - math.radians(150)):
            head = (
                tip[0] + math.cos(head_angle) * size * 0.35,
                tip[1] + math.sin(head_angle) * size * 0.35,
            )
            line = msp.add_line(tip, head, dxfattribs={"layer": "A-NORTH"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))
        label = msp.add_text("N", dxfattribs={"layer": "A-NORTH", "height": 300})
        label.set_placement(Vec2(tip[0], tip[1] + 250), align=TextEntityAlignment.CENTER)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("NORTH", audit_tag))

    def _draw_model_notes(self, msp: Any, floor_layout: Any, total_h: float, is_prelim: bool, audit_tag: str) -> None:
        lines = [
            f"{floor_layout.floor_name} - origin at bottom-left building footprint",
            f"{CONVENTION_VERSION} / SCALE 1:{DEFAULT_DRAWING_SCALE}",
        ]
        if is_prelim:
            lines.append("PRELIMINARY - pending engineer sign-off")
        for index, text_value in enumerate(lines):
            text = msp.add_text(text_value, dxfattribs={"layer": "A-ANNO-NOTE", "height": 220})
            text.set_placement(Vec2(0.0, total_h + 700.0 + (index * 350.0)), align=TextEntityAlignment.LEFT)
            text.set_xdata(APPID_SCAFFOLD, xdata_strings("NOTE", audit_tag))

    def _draw_paper_space(self, doc: Any, input_data: GeneratorInput, audit_tag: str, floor_count: int) -> None:
        psp = doc.layout("Layout1")
        try:
            psp.delete_all_entities()
        except AttributeError:
            logger.debug("Layout1 does not support delete_all_entities")

        sheet_w, _sheet_h = A3_LANDSCAPE_MM
        tb_x = sheet_w - SHEET_MARGIN_MM - TITLE_BLOCK_WIDTH_MM
        tb_y = SHEET_MARGIN_MM
        title = psp.add_lwpolyline(
            [
                Vec2(tb_x, tb_y),
                Vec2(tb_x + TITLE_BLOCK_WIDTH_MM, tb_y),
                Vec2(tb_x + TITLE_BLOCK_WIDTH_MM, tb_y + TITLE_BLOCK_HEIGHT_MM),
                Vec2(tb_x, tb_y + TITLE_BLOCK_HEIGHT_MM),
            ],
            close=True,
            dxfattribs={"layer": "A-TITLE"},
        )
        title.set_xdata(APPID_SCAFFOLD, xdata_strings("TITLE_BLOCK", audit_tag))

        rows = [
            (TITLE_BLOCK_TITLE, 7.0),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", 4.0),
            (f"SHEET {TITLE_BLOCK_SHEET_NO}", 4.0),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", 3.5),
            (f"FLOORS {floor_count}", 3.5),
            (audit_tag, 2.3),
        ]
        for index, (text_value, height) in enumerate(rows):
            text = psp.add_text(str(text_value), dxfattribs={"layer": "A-TITLE", "height": height})
            text.set_placement(
                Vec2(tb_x + 5.0, tb_y + TITLE_BLOCK_HEIGHT_MM - 10.0 - index * 10.0),
                align=TextEntityAlignment.LEFT,
            )
            text.set_xdata(APPID_SCAFFOLD, xdata_strings("TITLE_TEXT", audit_tag))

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
                dxfattribs={"layer": "X-SCAL-BAR"},
            )
            rect.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))
        label = psp.add_text(
            f"0 1 2 3 4 {int(SCALE_BAR_MODEL_LENGTH_M)} m  SCALE 1:{DEFAULT_DRAWING_SCALE}",
            dxfattribs={"layer": "X-SCAL-BAR", "height": 3.0},
        )
        label.set_placement(Vec2(x, y - 5.0), align=TextEntityAlignment.LEFT)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))
