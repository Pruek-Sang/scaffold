"""PDF floor-plan generator for convention-compliant drawing sheets."""

from __future__ import annotations

import io
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import getAscentDescent
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.pdfgen.pathobject import PDFPathObject
from shapely.geometry import LineString, Polygon, box

from app.services.calculators.layout_engine import generate_layout
from app.services.generators.architectural_plan_geometry import (
    LineSegment,
    Point,
    opening_span,
    point_on_wall,
    wall_face_segments,
    wall_geometry,
    wall_key,
)
from app.services.generators.base import (
    DXFSiteBoundaryInput,
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.cad_package_contract import (
    MIN_RENDERABLE_OPENING_SPAN_MM,
    source_door_swing,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_TITLE,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    choose_sheet_orientation,
    coerce_uuid,
    extract_orientation,
    floor_plan_drawing_title,
    floor_plan_sheet_number,
    floor_plan_visual_bounds,
    paper_size_mm,
    paper_size_pt,
    safe_float,
    safe_int,
    select_plan_drawing_scale,
    visible_audit_tag,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_PRIMARY,
    SLATE_HEADER,
    SURFACE_ZEBRA,
    adaptive_sheet_viewport_mm,
    draw_door_window_elevation_cards,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    opening_schedule_groups,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

logger = logging.getLogger("scaffold.generators.floor_plan_pdf")

def _pdf_font_name(*, bold: bool = False) -> str:
    """Return Sarabun font when available, otherwise explicit Helvetica fallback."""
    return str(get_pdf_font_name(bold=bold))

# Room-type fill colours: muted architectural tones for white/light CAD sheets.
# Derived from the original dark-theme palette, lightened for print readability.
ROOM_COLORS: dict[str, tuple[float, float, float]] = {
    "living_room": (0.82, 0.87, 0.95),
    "dining": (0.82, 0.87, 0.95),
    "bedroom": (0.78, 0.84, 0.94),
    "master": (0.78, 0.84, 0.94),
    "kitchen": (0.94, 0.86, 0.80),
    "bathroom": (0.80, 0.92, 0.92),
    "study": (0.82, 0.87, 0.95),
    "roof": (0.90, 0.90, 0.93),
    "parking": (0.90, 0.90, 0.93),
    "stair": (0.92, 0.86, 0.82),
    "hallway": (0.90, 0.90, 0.93),
}
DEFAULT_ROOM_COLOR = (0.90, 0.90, 0.93)
ROOM_NAME_FONT_SIZE_PT = 13.0
ROOM_AREA_FONT_SIZE_PT = 10.5
ROOM_CAPTION_CLEARANCE_PT = 1.0
ROOM_CAPTION_SEARCH_STEP_PT = 4.0
SCALE_BAR_FONT_SIZE_PT = 10.5
TITLE_BLOCK_ROW_COUNT = 6
TITLE_BLOCK_FONT_SIZES_PT = (12.0, 11.0, 11.0, 11.0, 11.0, 10.5)


@dataclass(frozen=True)
class _DoorSwing:
    hinge: tuple[float, float]
    leaf_end: tuple[float, float]
    radius: float
    start_angle: float
    end_angle: float

    def clearance(self) -> Polygon:
        segments = math.ceil((self.end_angle - self.start_angle) / 5.0)
        step = (self.end_angle - self.start_angle) / segments
        # The circumscribed radius covers the printed arc between samples.
        radius = self.radius / math.cos(math.radians(step / 2.0))
        x, y = self.hinge
        angles = [math.radians(self.start_angle + i * step) for i in range(segments + 1)]
        return Polygon([self.hinge, *((x + radius * math.cos(a), y + radius * math.sin(a)) for a in angles)])


def _caption_center(
    center: tuple[float, float],
    text_bounds: tuple[float, float, float, float],
    room_outline: Polygon,
    door_clearances: tuple[Polygon, ...],
    wall_ink: tuple[LineString, ...],
) -> tuple[float, float]:
    def caption_at(x: float, y: float) -> Polygon:
        left, bottom, right, top = text_bounds
        return box(x + left, y + bottom, x + right, y + top)

    preferred_caption = caption_at(*center)
    if not any(door.intersects(preferred_caption) for door in door_clearances):
        return center

    obstacles = [shape for shape in (*door_clearances, *wall_ink) if shape.intersects(room_outline)]
    min_x, min_y, max_x, max_y = room_outline.bounds
    left, bottom, right, top = text_bounds

    def axis_positions(start: float, end: float, preferred: float) -> list[float]:
        if start > end:
            return []
        steps = max(1, math.ceil((end - start) / ROOM_CAPTION_SEARCH_STEP_PT))
        return [
            min(max(preferred, start), end),
            *(start + (end - start) * index / steps for index in range(steps + 1)),
        ]

    positions = sorted(
        (
            (x, y)
            for x in axis_positions(min_x - left, max_x - right, center[0])
            for y in axis_positions(min_y - bottom, max_y - top, center[1])
        ),
        key=lambda point: math.dist(center, point),
    )
    for x, y in positions:
        caption = caption_at(x, y)
        if room_outline.covers(caption) and not any(shape.intersects(caption) for shape in obstacles):
            return x, y
    return center


class FloorPlanPDFGenerator(BaseGenerator):
    """Generate a vector PDF floor plan for review and evidence packets."""

    def document_code(self) -> str:
        return "FLR-PLAN-PDF"

    def document_name(self) -> str:
        return "Floor Plan PDF"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate an adaptive A3 Portrait/Landscape GO-Engineering floor plan sheet per floor."""

        buf = io.BytesIO()
        floor_layouts = self._build_floor_layouts(input_data)
        if floor_layouts:
            max_w_mm = max(float(fl.total_width) * 1000.0 for fl in floor_layouts)
            max_h_mm = max(float(fl.total_length) * 1000.0 for fl in floor_layouts)
            sheet_orientation = choose_sheet_orientation(max_w_mm, max_h_mm)
        else:
            sheet_orientation = "landscape"
        page_size = paper_size_pt("A3", sheet_orientation)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        orientation = extract_orientation(input_data.spec_json)
        c.setTitle(f"{TITLE_BLOCK_TITLE} - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        drawing_scales: list[int] = []
        if not floor_layouts:
            self._draw_empty_sheet(c, page_size, input_data, audit_tag, orientation)
            drawing_scales.append(DEFAULT_DRAWING_SCALE)
        else:
            for index, floor_layout in enumerate(floor_layouts):
                if index > 0:
                    c.showPage()
                drawing_scales.append(
                    self._draw_floor_sheet(
                        c=c,
                        floor_layout=floor_layout,
                        page_size=page_size,
                        input_data=input_data,
                        audit_tag=audit_tag,
                        orientation=orientation,
                        is_prelim=self.is_preliminary(input_data.spec_json),
                        sheet_index=index + 1,
                        sheet_count=len(floor_layouts),
                        sheet_orientation=sheet_orientation,
                    )
                )

        c.save()
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())

        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "floor_count": len(floor_layouts),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_orientation": sheet_orientation,
                "sheet_size_mm": paper_size_mm("A3", sheet_orientation),
                "scale": "per_floor",
                "drawing_scales": drawing_scales,
                "orientation": orientation,
                "room_name_font_size_pt": ROOM_NAME_FONT_SIZE_PT,
                "room_area_font_size_pt": ROOM_AREA_FONT_SIZE_PT,
                "title_block_row_count": TITLE_BLOCK_ROW_COUNT,
            },
        )

    def _build_floor_layouts(self, input_data: GeneratorInput) -> list[Any]:
        if input_data.dxf_composition and input_data.dxf_composition.floors:
            return self._build_persisted_floor_layouts(input_data)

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
            key=lambda floor: (safe_int(floor.get("floor_number"), 1), str(floor.get("floor_name", ""))),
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

    def _build_persisted_floor_layouts(
        self,
        input_data: GeneratorInput,
    ) -> list[SimpleNamespace]:
        """Use the immutable design-run geometry shared by Canvas and DXF."""
        layouts: list[SimpleNamespace] = []
        assert input_data.dxf_composition is not None
        for floor in sorted(
            input_data.dxf_composition.floors,
            key=lambda item: item.floor_number,
        ):
            rooms: list[SimpleNamespace] = []
            for room in floor.rooms:
                width_m = safe_float(room.get("width_m"), 0.0)
                length_m = safe_float(room.get("length_m"), 0.0)
                x_m = safe_float(room.get("x"), 0.0)
                y_m = safe_float(room.get("y"), 0.0)
                boundary = room.get("boundary_vertices") or []
                boundary_points_mm: list[tuple[float, float]] = []
                if boundary:
                    xs: list[float] = []
                    ys: list[float] = []
                    for point in boundary:
                        if isinstance(point, dict):
                            x_point_m = safe_float(point.get("x_m"), 0.0)
                            y_point_m = safe_float(point.get("y_m"), 0.0)
                        elif isinstance(point, (list, tuple)) and len(point) >= 2:
                            # DXFCompositionInput serializes boundary tuples in
                            # millimeters, while API snapshots use x_m/y_m.
                            x_point_m = safe_float(point[0], 0.0) / 1000.0
                            y_point_m = safe_float(point[1], 0.0) / 1000.0
                        else:
                            continue
                        xs.append(x_point_m)
                        ys.append(y_point_m)
                        boundary_points_mm.append((x_point_m * 1000.0, y_point_m * 1000.0))
                    if xs and ys:
                        x_m = min(xs)
                        y_m = min(ys)
                        width_m = max(xs) - min(xs)
                        length_m = max(ys) - min(ys)
                if width_m <= 0 or length_m <= 0:
                    raise ValueError(
                        f"Floor {floor.floor_number} room {room.get('id')} "
                        "requires positive persisted dimensions"
                    )
                room_name = str(room.get("name") or "").strip()
                if not room_name:
                    raise ValueError(
                        f"Floor {floor.floor_number} contains a room without a name"
                    )
                rooms.append(
                    SimpleNamespace(
                        room_id=coerce_uuid(
                            room.get("id") or room_name,
                            f"floor-{floor.floor_number}:room",
                        ),
                        name=room_name,
                        room_type=str(
                            room.get("room_type")
                            or room.get("type")
                            or "unknown"
                        ),
                        x=x_m,
                        y=y_m,
                        width=width_m,
                        length=length_m,
                        area_m2=safe_float(
                            room.get("area_m2"),
                            width_m * length_m,
                        ),
                        boundary_points_mm=boundary_points_mm,
                    )
                )
            if not rooms:
                continue
            x_extents = [
                value for room in rooms for value in (room.x, room.x + room.width)
            ]
            y_extents = [
                value for room in rooms for value in (room.y, room.y + room.length)
            ]
            for wall in floor.wall_segments:
                for end in ("start", "end"):
                    x_extents.append(safe_float(wall.get(f"{end}_x_mm"), 0.0) / 1000.0)
                    y_extents.append(safe_float(wall.get(f"{end}_y_mm"), 0.0) / 1000.0)
            min_x = min(x_extents)
            min_y = min(y_extents)
            max_x = max(x_extents)
            max_y = max(y_extents)
            layouts.append(
                SimpleNamespace(
                    floor_id=floor.floor_id,
                    floor_name=f"Floor {floor.floor_number}",
                    floor_number=floor.floor_number,
                    rooms=rooms,
                    min_x=min_x,
                    min_y=min_y,
                    total_width=max_x - min_x,
                    total_length=max_y - min_y,
                    wall_segments=floor.wall_segments,
                    openings=floor.openings,
                )
            )
        return layouts

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        orientation: str,
    ) -> None:
        self._draw_sheet_background(c, page_size)
        c.setFont(_pdf_font_name(), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_size[0] / 2.0, page_size[1] / 2.0, "No floor plan data available")
        self._draw_north_arrow(c, page_size[0] - 55 * mm, page_size[1] - 45 * mm, orientation,
                               site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None)
        self._draw_title_block(c, page_size, input_data, audit_tag, "NO FLOOR", 1, 1)
        self._draw_scale_bar(c, page_size)

    def _draw_floor_sheet(
        self,
        c: pdf_canvas.Canvas,
        floor_layout: Any,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        orientation: str,
        is_prelim: bool,
        sheet_index: int,
        sheet_count: int,
        sheet_orientation: str = "landscape",
    ) -> int:
        page_w, page_h = page_size
        is_portrait = sheet_orientation == "portrait" or page_h > page_w
        orient_key = "portrait" if is_portrait else "landscape"

        min_x_m = safe_float(getattr(floor_layout, "min_x", 0.0), 0.0)
        min_y_m = safe_float(getattr(floor_layout, "min_y", 0.0), 0.0)
        total_w_mm = float(floor_layout.total_width) * 1000.0
        total_h_mm = float(floor_layout.total_length) * 1000.0
        visual_bounds = floor_plan_visual_bounds(
            (min_x_m*1000., min_y_m*1000.,
             (min_x_m+floor_layout.total_width)*1000., (min_y_m+floor_layout.total_length)*1000.),
            floor_number=floor_layout.floor_number,
            stair_sources=input_data.dxf_composition.stair_sources if input_data.dxf_composition else (),
        )

        plan_ratio = 0.56 if is_portrait else 0.70
        plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm(
            "A3", orient_key, plan_width_ratio=plan_ratio
        )
        # Reserve clean band for overall dims (left/top) + view title + 5m graphic scale bar
        scale = int(
            select_plan_drawing_scale(
                visual_bounds,
                viewport_width_mm=max(plan_w_mm - 8.0, 50.0),
                viewport_height_mm=max(plan_h_mm - 26.0, 50.0),
            )
        )

        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else "pass")
        sheet_tag = "A3P" if is_portrait else "A3L"
        plan_rect, panel_rect, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th=f"ผังพื้นชั้น {floor_layout.floor_number}",
            drawing_title_en=floor_plan_drawing_title(sheet_index, sheet_count),
            scale_text=f"1:{scale}",
            sheet_no=f"{floor_plan_sheet_number(sheet_index)} ({sheet_index}/{sheet_count})",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=plan_ratio,
            show_side_panel=True,
        )
        drawing_left, drawing_bottom, drawing_w, ph = plan_rect
        rp_x, rp_bot, rp_w, rp_h = panel_rect

        # GO Engineering View Title at top of Plan Zone
        drawing_top = draw_go_eng_view_title(
            c,
            drawing_left,
            drawing_bottom + ph,
            f"แปลนพื้นชั้น {floor_layout.floor_number}",
            floor_plan_drawing_title(sheet_index, sheet_count),
            f"1:{scale}",
            typo,
            max_width=drawing_w - 2.0 * mm,
        )
        # Reserve 15 mm at bottom of Plan Zone for Graphic Scale Bar
        scale_bar_band = 15.0 * mm
        plan_bottom = drawing_bottom + scale_bar_band
        drawing_h = drawing_top - plan_bottom

        paper_w = total_w_mm / scale * mm
        paper_h = total_h_mm / scale * mm
        # Leave 14 mm left for vertical overall dimension and 12 mm top for horizontal overall dimension
        origin_x = drawing_left + 14.0 * mm + max(0.0, (drawing_w - 16.0 * mm - paper_w) / 2.0)
        origin_y = plan_bottom + max(3.0 * mm, (drawing_h - 14.0 * mm - paper_h) / 2.0)

        self._draw_grid(c, origin_x, origin_y, total_w_mm, total_h_mm, scale)
        source_walls = list(getattr(floor_layout, "wall_segments", []))
        source_openings = list(getattr(floor_layout, "openings", [])) if source_walls else []

        def paper(point: Point) -> Point:
            return (
                origin_x + (point[0] - min_x_m * 1000.0) / scale * mm,
                origin_y + (point[1] - min_y_m * 1000.0) / scale * mm,
            )

        wall_faces = tuple(
            (paper(first), paper(second))
            for _wall, segments in wall_face_segments(source_walls, source_openings)
            for first, second in segments
        )
        door_swings = self._paper_door_swings(source_walls, source_openings, paper, scale)
        door_clearances = tuple(swing.clearance() for swing in door_swings.values())
        wall_ink = tuple(LineString(segment) for segment in wall_faces) if door_clearances else ()
        dimensioned_rooms = []
        for room in floor_layout.rooms:
            room_matches_overall = source_walls and all(
                math.isclose(value, expected, abs_tol=0.001)
                for value, expected in (
                    (room.x, min_x_m),
                    (room.y, min_y_m),
                    (room.width, floor_layout.total_width),
                    (room.length, floor_layout.total_length),
                )
            )
            if not room_matches_overall:
                dimensioned_rooms.append(room)
            self._draw_room(
                c,
                origin_x,
                origin_y,
                scale,
                room,
                min_x_m,
                min_y_m,
                draw_outline=not source_walls,
                source_walls=source_walls,
                door_clearances=door_clearances,
                wall_ink=wall_ink,
            )
        if source_walls:
            self._draw_source_walls_and_openings(
                c,
                source_walls,
                source_openings,
                paper,
                wall_faces,
                door_swings,
            )
        for room in dimensioned_rooms:
            self._draw_room_dimensions(c, room, origin_x, origin_y, min_x_m, min_y_m, scale)
        self._draw_overall_dimensions(
            c,
            origin_x,
            origin_y,
            paper_w,
            paper_h,
            total_w_mm,
            total_h_mm,
        )

        # Compact North Arrow placed cleanly in open bottom-right corner of Right Panel (never touches walls or border)
        self._draw_north_arrow(
            c,
            rp_x + rp_w - 18.0 * mm,
            rp_bot + 18.0 * mm,
            orientation,
            site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
        )

        # Right Detail & Schedule Panel (GO-Engineering Extra-Large >= 10.5 pt!)
        rp_top = rp_bot + rp_h
        next_y = rp_top

        opening_groups = opening_schedule_groups(source_openings)

        # 2. Room Area Schedule
        room_rows: list[list[str]] = []
        floor_total_area = 0.0
        for rm in floor_layout.rooms:
            area_v = float(getattr(rm, "area_m2", 0.0) or 0.0)
            floor_total_area += area_v
            room_rows.append([str(rm.name), f"{area_v:.2f}"])
        room_rows.append([f"รวมพื้นที่ ({len(floor_layout.rooms)} ห้อง)", f"{floor_total_area:.2f}"])
        next_y = draw_go_eng_panel_table(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title=f"ตารางพื้นที่ห้อง (ROOM AREA · ชั้น {floor_layout.floor_number})",
            headers=["ห้อง (ROOM)", "ตร.ม. (m²)"],
            rows=room_rows,
            typo=typo,
            col_ratios=[0.70, 0.30],
            right_align_cols={1},
            font_size=typo.min_label,
            min_y=rp_bot + 34.0 * mm,
            require_complete=True,
        )

        # 3. Opening Schedule (from REAL persisted openings when available)
        if opening_groups:
            op_rows = [
                [mark, subtype.replace("_", " ") or "—",
                 f"{width/1000:.3f} × {height/1000:.3f}" if width and height else "NEEDS DATA", str(qty)]
                for mark, _, subtype, width, height, qty in opening_groups
            ]
            next_y = draw_go_eng_panel_table(
                c, rp_x, next_y, rp_w, section_title="ตารางประตู-หน้าต่าง (OPENING SCHEDULE)",
                headers=["รหัส", "ชนิด", "ก×ส (ม.)", "จำนวน"], rows=op_rows, typo=typo,
                col_ratios=[0.14, 0.27, 0.40, 0.19], right_align_cols={3},
                font_size=typo.min_label, min_y=rp_bot + 34.0 * mm, require_complete=True,
            )

            next_y = draw_door_window_elevation_cards(
                c, rp_x, next_y, rp_w, groups=opening_groups, typo=typo, min_y=rp_bot + 65 * mm,
            )

        # 4. Wall Legend & Design Checks
        if next_y > rp_bot + 26.0 * mm:
            design_notes = [
                "เส้นทึบหนา: แนวผนังก่ออิฐ/ผนังโครงสร้างตามแบบจำลองจริง",
                "เส้นประเทา: ขอบเขตพื้นที่เปิดโล่งไม่มีผนังกั้น",
                "ตรวจสอบแนวเสา ระยะร่น และระดับพื้นก่อนเริ่มก่อสร้าง",
                "หน่วยความยาวเป็นมิลลิเมตร (mm) และพื้นที่เป็น ตร.ม. (m²)",
            ]
            draw_go_eng_panel_notes(
                c,
                rp_x,
                next_y,
                rp_w,
                section_title="ข้อกำหนดและสัญลักษณ์ (LEGEND & CHECKS)",
                notes=design_notes,
                typo=typo,
                font_size=typo.min_label,
                min_y=rp_bot + 2.0 * mm,
            )

        # Exact Physical 5m Graphic Scale Bar at bottom-left of Plan Zone
        self._draw_scale_bar(
            c,
            page_size,
            scale,
            x=drawing_left + 2.0 * mm,
            y=drawing_bottom + 7.5 * mm,
        )
        return scale

    def _draw_sheet_background(self, c: pdf_canvas.Canvas, page_size: tuple[float, float]) -> None:
        page_w, page_h = page_size
        inset = SHEET_MARGIN_MM * mm
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.9)
        c.roundRect(
            inset,
            inset,
            page_w - 2 * inset,
            page_h - 2 * inset,
            3.0 * mm,
            fill=0,
            stroke=1,
        )

    def _draw_grid(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        total_w_mm: float,
        total_h_mm: float,
        scale: int,
    ) -> None:
        c.setStrokeColorRGB(0.88, 0.88, 0.88)
        c.setLineWidth(0.25)
        step_mm = 1000.0
        for gx in range(0, int(total_w_mm) + int(step_mm), int(step_mm)):
            x = origin_x + (gx / scale) * mm
            c.line(x, origin_y, x, origin_y + (total_h_mm / scale) * mm)
        for gy in range(0, int(total_h_mm) + int(step_mm), int(step_mm)):
            y = origin_y + (gy / scale) * mm
            c.line(origin_x, y, origin_x + (total_w_mm / scale) * mm, y)

    def _draw_room(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        scale: int,
        room: Any,
        min_x_m: float = 0.0,
        min_y_m: float = 0.0,
        *,
        draw_outline: bool = True,
        source_walls: list[dict[str, Any]] | None = None,
        door_clearances: tuple[Polygon, ...] = (),
        wall_ink: tuple[LineString, ...] = (),
    ) -> None:
        rx_mm = float(room.x - min_x_m) * 1000.0
        ry_mm = float(room.y - min_y_m) * 1000.0
        rw_mm = float(room.width) * 1000.0
        rh_mm = float(room.length) * 1000.0

        rx = origin_x + (rx_mm / scale) * mm
        ry = origin_y + (ry_mm / scale) * mm
        rw = (rw_mm / scale) * mm
        rh = (rh_mm / scale) * mm

        fill_color = ROOM_COLORS.get(room.room_type, DEFAULT_ROOM_COLOR)
        c.setFillColorRGB(*fill_color)
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.75)
        boundary_points_mm = getattr(room, "boundary_points_mm", [])
        room_outline = box(rx, ry, rx + rw, ry + rh)
        if len(boundary_points_mm) >= 3:
            boundary_path = c.beginPath()
            paper_boundary = [
                (origin_x + (x_mm - min_x_m * 1000.0) / scale * mm,
                 origin_y + (y_mm - min_y_m * 1000.0) / scale * mm)
                for x_mm, y_mm in boundary_points_mm
            ]
            room_outline = Polygon(paper_boundary)
            for index, (x_point, y_point) in enumerate(paper_boundary):
                if index == 0:
                    boundary_path.moveTo(x_point, y_point)
                else:
                    boundary_path.lineTo(x_point, y_point)
            boundary_path.close()
            c.drawPath(boundary_path, fill=1, stroke=int(draw_outline))
        else:
            c.rect(rx, ry, rw, rh, fill=1, stroke=int(draw_outline))

        if source_walls and len(boundary_points_mm) >= 3:
            c.saveState()
            c.setStrokeColorRGB(0.48, 0.48, 0.48)
            c.setLineWidth(0.35)
            c.setDash(2.0, 1.5)
            for first, second in zip(
                boundary_points_mm,
                boundary_points_mm[1:] + boundary_points_mm[:1],
            ):
                if self._room_edge_follows_wall(first, second, source_walls):
                    continue
                first_x = origin_x + (first[0] - min_x_m * 1000.0) / scale * mm
                first_y = origin_y + (first[1] - min_y_m * 1000.0) / scale * mm
                second_x = origin_x + (second[0] - min_x_m * 1000.0) / scale * mm
                second_y = origin_y + (second[1] - min_y_m * 1000.0) / scale * mm
                c.line(first_x, first_y, second_x, second_y)
            c.restoreState()

        name_font = _pdf_font_name(bold=True)
        area_font = _pdf_font_name()
        max_text_w = max(rw - 4.0, 12.0)
        name_size = float(ROOM_NAME_FONT_SIZE_PT)
        name_lines = [room.name]
        if c.stringWidth(room.name, name_font, name_size) > max_text_w:
            words = room.name.split()
            if len(words) >= 2:
                mid = max(1, len(words) // 2)
                name_lines = [" ".join(words[:mid]), " ".join(words[mid:])]
            while name_size > 10.0 and max(c.stringWidth(ln, name_font, name_size) for ln in name_lines) > max_text_w:
                name_size -= 0.5
        area_text = f"{room.area_m2:.1f} m\u00b2"
        area_size = float(ROOM_AREA_FONT_SIZE_PT)
        while area_size > 10.0 and c.stringWidth(area_text, area_font, area_size) > max_text_w:
            area_size -= 0.5
        center = (rx + rw / 2.0, ry + rh / 2.0)
        name_offsets: tuple[float, ...]
        if len(name_lines) == 1:
            name_offsets = (5.0,)
            area_offset = -6.0
        else:
            line_gap = name_size + 1.5
            name_offsets = (line_gap * 0.75, -line_gap * 0.25)
            area_offset = -line_gap * 1.25
        if door_clearances and room_outline.is_valid:
            half_width = max(
                max(c.stringWidth(line, name_font, name_size) for line in name_lines),
                c.stringWidth(area_text, area_font, area_size),
            ) / 2.0 + ROOM_CAPTION_CLEARANCE_PT
            name_ascent, name_descent = getAscentDescent(name_font, name_size)
            area_ascent, area_descent = getAscentDescent(area_font, area_size)
            bottom = min(name_offsets[-1] + name_descent, area_offset + area_descent)
            top = max(name_offsets[0] + name_ascent, area_offset + area_ascent)
            center = _caption_center(
                center,
                (-half_width, bottom - ROOM_CAPTION_CLEARANCE_PT,
                 half_width, top + ROOM_CAPTION_CLEARANCE_PT),
                room_outline,
                door_clearances,
                wall_ink,
            )
        cx_room, cy_room = center
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(name_font, name_size)
        for line, offset in zip(name_lines, name_offsets, strict=True):
            c.drawCentredString(cx_room, cy_room + offset, line)
        c.setFont(area_font, area_size)
        c.drawCentredString(cx_room, cy_room + area_offset, area_text)

    @staticmethod
    def _draw_room_dimensions(
        c: pdf_canvas.Canvas, room: Any, origin_x: float, origin_y: float,
        min_x_m: float, min_y_m: float, scale: int,
    ) -> None:
        width_mm, length_mm = float(room.width) * 1000, float(room.length) * 1000
        left = origin_x + (float(room.x) - min_x_m) * 1000 / scale * mm
        bottom = origin_y + (float(room.y) - min_y_m) * 1000 / scale * mm
        width, height = width_mm / scale * mm, length_mm / scale * mm
        font = _pdf_font_name()
        font_size = 10.0
        ascent, descent = getAscentDescent(font, font_size)
        padding = 1.0
        for x, y, rotation, value in (
            (left + width / 2, bottom + height + 2.5, 0, width_mm),
            (left - 2.5, bottom + height / 2, 90, length_mm),
        ):
            label = f"{value:.0f} mm"
            c.saveState()
            c.translate(x, y)
            c.rotate(rotation)
            label_width = c.stringWidth(label, font, font_size)
            # Back the caption so a wall behind it cannot obscure the thin glyphs.
            c.setFillColorRGB(1, 1, 1)
            c.rect(
                -label_width / 2 - padding, descent - padding,
                label_width + 2 * padding, ascent - descent + 2 * padding,
                fill=1, stroke=0,
            )
            c.setFillColor(INK_PRIMARY)
            c.setFont(font, font_size)
            c.drawCentredString(0, 0, label)
            c.restoreState()

    @staticmethod
    def _room_edge_follows_wall(
        first: tuple[float, float],
        second: tuple[float, float],
        walls: list[dict[str, Any]],
    ) -> bool:
        edge_dx = second[0] - first[0]
        edge_dy = second[1] - first[1]
        edge_length = math.hypot(edge_dx, edge_dy)
        if edge_length <= MIN_RENDERABLE_OPENING_SPAN_MM:
            return True
        mid_x = (first[0] + second[0]) / 2.0
        mid_y = (first[1] + second[1]) / 2.0
        for wall in walls:
            start, _end, length, ux, uy = wall_geometry(wall)
            if abs(edge_dx * uy - edge_dy * ux) > edge_length * 0.01:
                continue
            distance = abs((mid_x - start[0]) * uy - (mid_y - start[1]) * ux)
            thickness = max(float(wall.get("thickness_mm", 150.0)), 20.0)
            if distance > thickness / 2.0 + 1.0:
                continue
            projected = (mid_x - start[0]) * ux + (mid_y - start[1]) * uy
            if -1.0 <= projected <= length + 1.0:
                return True
        return False

    @staticmethod
    def _paper_door_swings(
        walls: list[dict[str, Any]],
        openings: list[dict[str, Any]],
        paper: Callable[[Point], Point],
        scale: int,
    ) -> dict[int, _DoorSwing]:
        """Use the same persisted door geometry for plotting and caption clearance."""
        walls_by_id = {wall_key(wall.get("id")): wall for wall in walls}
        swings: dict[int, _DoorSwing] = {}
        for index, opening in enumerate(openings):
            if str(opening.get("opening_type") or "").casefold() != "door":
                continue
            host = walls_by_id.get(wall_key(opening.get("host_wall_segment_id")))
            swing = source_door_swing(opening)
            if host is None or swing is None:
                continue
            span_start, span_end = opening_span(host, opening)
            width_mm = span_end - span_start
            if width_mm <= MIN_RENDERABLE_OPENING_SPAN_MM:
                continue
            _start, _end, _length, ux, uy = wall_geometry(host)
            swing_side, swing_direction = swing
            first = point_on_wall(host, span_start)
            second = point_on_wall(host, span_end)
            hinge = first if swing_side == "left" else second
            closed_end = second if swing_side == "left" else first
            swing_sign = 1.0 if swing_direction == "inward" else -1.0
            leaf_end = (hinge[0] - uy * width_mm * swing_sign, hinge[1] + ux * width_mm * swing_sign)
            closed_angle = math.degrees(math.atan2(closed_end[1] - hinge[1], closed_end[0] - hinge[0])) % 360.0
            open_angle = math.degrees(math.atan2(leaf_end[1] - hinge[1], leaf_end[0] - hinge[0])) % 360.0
            start_angle, end_angle = sorted((closed_angle, open_angle))
            if end_angle - start_angle > 180.0:
                start_angle, end_angle = end_angle, start_angle + 360.0
            swings[index] = _DoorSwing(
                paper(hinge),
                paper(leaf_end),
                width_mm / scale * mm,
                start_angle,
                end_angle,
            )
        return swings

    def _draw_source_walls_and_openings(
        self,
        c: pdf_canvas.Canvas,
        walls: list[dict[str, Any]],
        openings: list[dict[str, Any]],
        paper: Callable[[Point], Point],
        wall_faces: tuple[LineSegment, ...],
        door_swings: dict[int, _DoorSwing],
    ) -> None:
        """Plot persisted wall faces and openings without inventing door swings."""

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.9)
        for first, second in wall_faces:
            c.line(*first, *second)

        walls_by_id = {wall_key(wall.get("id")): wall for wall in walls}
        for index, opening in enumerate(openings):
            host = walls_by_id.get(wall_key(opening.get("host_wall_segment_id")))
            if host is None:
                continue
            span_start, span_end = opening_span(host, opening)
            width_mm = span_end - span_start
            if width_mm <= MIN_RENDERABLE_OPENING_SPAN_MM:
                continue
            _start, _end, _length, ux, uy = wall_geometry(host)
            nx, ny = -uy, ux
            first = point_on_wall(host, span_start)
            second = point_on_wall(host, span_end)
            opening_type = str(opening.get("opening_type") or "").casefold()
            c.setLineWidth(0.6)
            if opening_type == "window":
                c.setStrokeColorRGB(0.0, 0.42, 0.58)
                thickness = max(float(host.get("thickness_mm", 150.0)), 20.0)
                for normal_offset in (-thickness / 3.0, 0.0, thickness / 3.0):
                    shifted_first = (first[0] + nx * normal_offset, first[1] + ny * normal_offset)
                    shifted_second = (second[0] + nx * normal_offset, second[1] + ny * normal_offset)
                    c.line(*paper(shifted_first), *paper(shifted_second))
                continue

            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.line(*paper(first), *paper(second))
            swing = door_swings.get(index)
            if swing is None:
                continue
            c.line(*swing.hinge, *swing.leaf_end)
            hinge_x, hinge_y = swing.hinge
            radius = swing.radius
            c.arc(
                hinge_x - radius, hinge_y - radius,
                hinge_x + radius, hinge_y + radius,
                startAng=swing.start_angle, extent=swing.end_angle - swing.start_angle,
            )

    def _draw_overall_dimensions(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        paper_w: float,
        paper_h: float,
        width_mm: float,
        length_mm: float,
    ) -> None:
        """Draw explicit overall dimensions used by the cross-artifact oracle."""
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.4)
        offset = 8.0 * mm
        c.line(
            origin_x,
            origin_y + paper_h + offset,
            origin_x + paper_w,
            origin_y + paper_h + offset,
        )
        c.line(
            origin_x - offset,
            origin_y,
            origin_x - offset,
            origin_y + paper_h,
        )
        c.setFont(_pdf_font_name(bold=True), 11.0)
        c.drawCentredString(
            origin_x + paper_w / 2.0,
            origin_y + paper_h + offset + 3.0,
            f"{width_mm:.0f} mm",
        )
        c.saveState()
        c.translate(origin_x - offset - 3.5, origin_y + paper_h / 2.0)
        c.rotate(90)
        c.drawCentredString(0.0, 0.0, f"{length_mm:.0f} mm")
        c.restoreState()

    def _draw_north_arrow(self, c: pdf_canvas.Canvas, x: float, y: float, orientation: str,
                          *, site_boundary: DXFSiteBoundaryInput | None = None) -> None:
        from app.services.generators.drawing_orientation import resolve_drawing_orientation
        rotation = resolve_drawing_orientation(orientation, site_boundary).north_arrow_deg
        angle = math.radians(rotation)
        size = 11.0 * mm
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1.2)
        c.circle(x, y, 7.5 * mm, fill=0, stroke=1)
        c.line(x, y, tip[0], tip[1])
        for head_angle in (angle + math.radians(150), angle - math.radians(150)):
            head = (
                tip[0] + math.cos(head_angle) * size * 0.35,
                tip[1] + math.sin(head_angle) * size * 0.35,
            )
            c.line(tip[0], tip[1], head[0], head[1])
        c.setFont(_pdf_font_name(bold=True), 11.0)
        c.drawCentredString(x + math.cos(angle) * (size + 4.0 * mm),
                            y + math.sin(angle) * (size + 4.0 * mm) - 1.5 * mm, "N")

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        floor_name: str,
        sheet_index: int,
        sheet_count: int,
        drawing_scale: int = DEFAULT_DRAWING_SCALE,
    ) -> None:
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        c.saveState()
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.8)
        c.roundRect(tb_x, tb_y, tb_w, tb_h, 2.0 * mm, fill=1, stroke=1)
        row_h = tb_h / TITLE_BLOCK_ROW_COUNT
        for row_index in range(1, TITLE_BLOCK_ROW_COUNT):
            y = tb_y + row_index * row_h
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.45)
            c.line(tb_x, y, tb_x + tb_w, y)

        # Subtle shaded header strip on top row
        c.setFillColor(SURFACE_ZEBRA)
        c.rect(tb_x + 0.5, tb_y + tb_h - row_h + 0.4, tb_w - 1.0, row_h - 0.8, fill=1, stroke=0)

        fields = [
            (
                f"ผังพื้น · {floor_plan_drawing_title(sheet_index, sheet_count)}",
                _pdf_font_name(bold=True),
                TITLE_BLOCK_FONT_SIZES_PT[0],
            ),
            (f"โครงการ / Project: {input_data.project_name or input_data.project_code or 'SCAFFOLD PROJECT'}", _pdf_font_name(), TITLE_BLOCK_FONT_SIZES_PT[1]),
            (f"ชั้น / Level: {floor_name}", _pdf_font_name(), TITLE_BLOCK_FONT_SIZES_PT[2]),
            (
                f"แผ่นที่ / SHEET {floor_plan_sheet_number(sheet_index)} "
                f"({sheet_index}/{sheet_count}) / DOC {self.document_code()}",
                _pdf_font_name(),
                TITLE_BLOCK_FONT_SIZES_PT[3],
            ),
            (
                f"มาตราส่วน / SCALE 1:{drawing_scale}",
                _pdf_font_name(bold=True),
                TITLE_BLOCK_FONT_SIZES_PT[4],
            ),
            (f"อ้างอิง / {visible_audit_tag(audit_tag)}", _pdf_font_name(), TITLE_BLOCK_FONT_SIZES_PT[5]),
        ]
        baselines = self._title_block_row_baselines(tb_y, tb_h, len(fields))
        for index, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColor(ACCENT_NAVY if index == 0 else INK_PRIMARY)
            c.drawString(tb_x + 4.0 * mm, baselines[index], str(text))
        c.restoreState()

    @staticmethod
    def _title_block_row_baselines(tb_y: float, tb_h: float, row_count: int) -> list[float]:
        """Return text baselines that stay inside the title-block rows."""
        if row_count <= 0:
            return []
        row_h = tb_h / row_count
        # ReportLab draws from the text baseline, so keep a modest bottom inset
        # while centering the text visually inside each row.
        baseline_inset = min(5.0 * mm, row_h * 0.42)
        return [
            tb_y + tb_h - (index + 1) * row_h + baseline_inset
            for index in range(row_count)
        ]

    def _draw_scale_bar(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        drawing_scale: int = DEFAULT_DRAWING_SCALE,
        *,
        x: float | None = None,
        y: float | None = None,
    ) -> None:
        page_w, _page_h = page_size
        if type(drawing_scale) is not int or drawing_scale <= 0:
            raise ValueError("Scale bar requires a positive integer drawing scale")
        bar_w = SCALE_BAR_MODEL_LENGTH_M * 1000.0 / drawing_scale * mm
        bar_h = 4.5 * mm
        bar_x = x if x is not None else page_w - (SHEET_MARGIN_MM + TITLE_BLOCK_WIDTH_MM) * mm
        bar_y = y if y is not None else (SHEET_MARGIN_MM + TITLE_BLOCK_HEIGHT_MM + 8.0) * mm
        segment_w = bar_w / SCALE_BAR_SEGMENTS

        c.setLineWidth(0.4)
        for index in range(SCALE_BAR_SEGMENTS):
            if index % 2 == 0:
                c.setFillColorRGB(0.05, 0.05, 0.05)
            else:
                c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            path = PDFPathObject(code=[f"n {bar_x + index * segment_w:.10f} {bar_y:.10f} {segment_w:.10f} {bar_h:.10f} re"])
            c.drawPath(path, fill=1, stroke=1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(_pdf_font_name(bold=True), SCALE_BAR_FONT_SIZE_PT)
        c.drawString(
            bar_x,
            bar_y - 5.2 * mm,
            f"0 1 2 3 4 {int(SCALE_BAR_MODEL_LENGTH_M)} m  SCALE 1:{drawing_scale}",
        )
