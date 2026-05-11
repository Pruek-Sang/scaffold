"""
DXF Generator — AutoCAD R2010 (AC1024) Compatible Floor Plans
==============================================================
Uses ezdxf to create DXF files from layout engine geometry.

Layers:
  - A-WALL: Room outlines (closed polylines)
  - A-ROOM-TEXT: Room labels (TEXT entities)
  - A-DIMS: Dimension lines
  - X-GRID: Grid lines
  - X-NORTH: North arrow

Units: millimeters
XDATA on every entity: appid="SCAFFOLD", object_id, type_code

อ้างอิง: AutoLISP Reference, DXF Reference R2010
"""

from __future__ import annotations

import io
import logging
import uuid
from typing import Any

import ezdxf
from ezdxf import colors as dxf_colors
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import Vec2

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.calculators.layout_engine import generate_layout

logger = logging.getLogger("scaffold.generators.dxf")

SCALE_FACTOR = 1000.0  # meters → mm
LAYER_CONFIG: list[dict[str, Any]] = [
    {"name": "A-WALL", "color": dxf_colors.WHITE, "linetype": "CONTINUOUS", "description": "Wall outlines"},
    {"name": "A-DIMS", "color": dxf_colors.CYAN, "linetype": "CONTINUOUS", "description": "Dimension lines"},
    {"name": "A-ROOM-TEXT", "color": dxf_colors.YELLOW, "linetype": "CONTINUOUS", "description": "Room labels"},
    {"name": "X-GRID", "color": dxf_colors.BLUE, "linetype": "DOT", "description": "Grid lines"},
    {"name": "X-NORTH", "color": dxf_colors.RED, "linetype": "CONTINUOUS", "description": "North arrow"},
]


class DXFGenerator(BaseGenerator):
    """Generate AutoCAD DXF (R2010) floor plans."""

    def document_code(self) -> str:
        return "FLR-PLAN-DXF"

    def document_name(self) -> str:
        return "Floor Plan DXF (AutoCAD)"

    def file_format(self) -> str:
        return "dxf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate DXF file with floor plan geometry."""
        doc = ezdxf.new(dxfversion="AC1024")  # AutoCAD R2010
        msp = doc.modelspace()

        # ── Create layers ───────────────────────────────────────────────
        for lc in LAYER_CONFIG:
            layer = doc.layers.new(name=lc["name"], dxfattribs={
                "color": lc["color"],
                "linetype": lc["linetype"],
            })
            layer.description = lc["description"]

        # ── Set unit to millimeters ─────────────────────────────────────
        doc.header["$INSUNITS"] = 4  # Millimeters

        # ── Generate layouts for each floor ─────────────────────────────
        arch_data = input_data.calc_results.get("architecture", {})
        rooms_list = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []

        floor_rooms_map: dict[str, list[dict[str, Any]]] = {}
        for room in input_data.rooms:
            floor_id = str(room.get("floor_id", ""))
            if floor_id not in floor_rooms_map:
                floor_rooms_map[floor_id] = []
            matching = [r for r in rooms_list if r.get("name") == room.get("name")]
            room_area = float(matching[0].get("area_m2", 0)) if matching else 0
            floor_rooms_map[floor_id].append({
                "id": room.get("id"),
                "name": room.get("name", ""),
                "width_m": float(room.get("width_m", 3.0)),
                "length_m": float(room.get("length_m", 4.0)),
                "area_m2": room_area,
                "type": room.get("type", "unknown"),
            })

        # Register XDATA appid
        doc.appids.new("SCAFFOLD")

        is_prelim = self.is_preliminary(input_data.spec_json)
        object_counter = 0
        for floor in input_data.rooms:
            fid = str(floor.get("floor_id"))
            floor_rooms = floor_rooms_map.get(fid, [])
            if not floor_rooms:
                continue

            floor_name = floor.get("floor_name", f"Floor {floor.get('floor_number', 1)}")
            floor_number = floor.get("floor_number", 1)

            floor_layout = generate_layout(
                rooms=floor_rooms,
                floor_id=uuid.UUID(fid) if fid else uuid.uuid4(),
                floor_name=floor_name,
                floor_number=floor_number,
            )

            # ── Draw grid ───────────────────────────────────────────────
            grid_step = 1.0 * SCALE_FACTOR  # 1m grid
            total_w = floor_layout.total_width * SCALE_FACTOR
            total_h = floor_layout.total_length * SCALE_FACTOR

            for gx in range(0, int(total_w) + int(grid_step), int(grid_step)):
                p1: tuple[float, float] = (float(gx), 0.0)
                p2: tuple[float, float] = (float(gx), total_h)
                msp.add_line(p1, p2, dxfattribs={"layer": "X-GRID"})

            for gy in range(0, int(total_h) + int(grid_step), int(grid_step)):
                msp.add_line((0.0, float(gy)), (total_w, float(gy)), dxfattribs={"layer": "X-GRID"})

            # ── Draw rooms ──────────────────────────────────────────────
            for layout_room in floor_layout.rooms:
                object_counter += 1
                rx = layout_room.x * SCALE_FACTOR
                ry = layout_room.y * SCALE_FACTOR
                rw = layout_room.width * SCALE_FACTOR
                rh = layout_room.length * SCALE_FACTOR

                # Room outline as closed polyline (A-WALL layer)
                points = [
                    Vec2(rx, ry),
                    Vec2(rx + rw, ry),
                    Vec2(rx + rw, ry + rh),
                    Vec2(rx, ry + rh),
                ]
                polyline = msp.add_lwpolyline(
                    points,
                    close=True,
                    dxfattribs={"layer": "A-WALL"},
                )
                # XDATA tagging
                polyline.set_xdata(
                    "SCAFFOLD",
                    [(1005, str(object_counter)), (1000, layout_room.name), (1000, layout_room.room_type)],
                )

                # Room label (A-ROOM-TEXT layer)
                text_content = f"{layout_room.name}\n{layout_room.area_m2:.1f} m²"
                text = msp.add_text(
                    text_content,
                    dxfattribs={
                        "layer": "A-ROOM-TEXT",
                        "height": 250,  # 250mm text height
                    },
                )
                text.set_placement(
                    Vec2(rx + rw / 2, ry + rh / 2),
                    align=TextEntityAlignment.CENTER,
                )
                text.set_xdata(
                    "SCAFFOLD",
                    [(1005, str(object_counter)), (1000, layout_room.name), (1000, "LABEL")],
                )

                # ── Dimension lines (A-DIMS layer) ──────────────────────
                dim_offset = 300  # 300mm offset from wall
                # Width dimension (top)
                msp.add_line(
                    (rx, ry + rh + dim_offset),
                    (rx + rw, ry + rh + dim_offset),
                    dxfattribs={"layer": "A-DIMS"},
                )
                msp.add_line(
                    (rx, ry + rh),
                    (rx, ry + rh + dim_offset),
                    dxfattribs={"layer": "A-DIMS"},
                )
                msp.add_line(
                    (rx + rw, ry + rh),
                    (rx + rw, ry + rh + dim_offset),
                    dxfattribs={"layer": "A-DIMS"},
                )
                dim_text_w = msp.add_text(
                    f"{layout_room.width:.2f}m",
                    dxfattribs={"layer": "A-DIMS", "height": 180},
                )
                dim_text_w.set_placement(
                    Vec2(rx + rw / 2, ry + rh + dim_offset + 50),
                    align=TextEntityAlignment.CENTER,
                )

                # Length dimension (right)
                msp.add_line(
                    (rx + rw + dim_offset, ry),
                    (rx + rw + dim_offset, ry + rh),
                    dxfattribs={"layer": "A-DIMS"},
                )
                msp.add_line(
                    (rx + rw, ry),
                    (rx + rw + dim_offset, ry),
                    dxfattribs={"layer": "A-DIMS"},
                )
                msp.add_line(
                    (rx + rw, ry + rh),
                    (rx + rw + dim_offset, ry + rh),
                    dxfattribs={"layer": "A-DIMS"},
                )
                dim_text_l = msp.add_text(
                    f"{layout_room.length:.2f}m",
                    dxfattribs={"layer": "A-DIMS", "height": 180},
                )
                dim_text_l.set_placement(
                    Vec2(rx + rw + dim_offset + 100, ry + rh / 2),
                    align=TextEntityAlignment.CENTER,
                )

            # ── North arrow ─────────────────────────────────────────────
            na_x = total_w - 500
            na_y = total_h - 500
            na_size = 200
            # Arrow stem
            msp.add_line(
                (na_x, na_y), (na_x, na_y + na_size),
                dxfattribs={"layer": "X-NORTH"},
            )
            # Arrow head
            msp.add_line(
                (na_x, na_y + na_size), (na_x - na_size * 0.6, na_y + na_size * 0.7),
                dxfattribs={"layer": "X-NORTH"},
            )
            msp.add_line(
                (na_x, na_y + na_size), (na_x + na_size * 0.6, na_y + na_size * 0.7),
                dxfattribs={"layer": "X-NORTH"},
            )
            north_label = msp.add_text(
                "N",
                dxfattribs={"layer": "X-NORTH", "height": 250},
            )
            north_label.set_placement(
                Vec2(na_x, na_y + na_size + 100),
                align=TextEntityAlignment.CENTER,
            )

            # ── PRELIMINARY note in title block (when LOD < 300) ────────
            if is_prelim:
                prelim_text = msp.add_text(
                    "*** PRELIMINARY ***",
                    dxfattribs={"layer": "A-ROOM-TEXT", "height": 400},
                )
                prelim_text.set_placement(
                    Vec2(total_w / 2, total_h + 1000),
                    align=TextEntityAlignment.CENTER,
                )

        # ── Write to bytes ──────────────────────────────────────────────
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
                "layer_count": len(LAYER_CONFIG),
                "object_count": object_counter,
            },
        )
