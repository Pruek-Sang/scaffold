"""PDF floor-plan generator for convention-compliant drawing sheets."""

from __future__ import annotations

import io
import logging
import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Any

from app.services.calculators.layout_engine import generate_layout
from app.services.calculators.walk_clearance import walk_clearance
from app.services.generators.arch_furniture_layout import (
    build_room_furniture_layout,
    furniture_opening_clearance,
    opening_approach_zone,
)
from app.services.generators.architectural_plan_geometry import (
    LineSegment,
    Point,
    opening_span,
    point_on_wall,
    wall_face_segments,
    wall_geometry,
    wall_key,
)
from app.services.generators.document_labels import short_ids
from app.services.generators.base import (
    BaseGenerator,
    DXFSiteBoundaryInput,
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
from app.services.generators.floor_finish_codes import floor_code, floor_code_note
from app.services.generators.floor_plan_references import (
    car_space,
    draw_furniture_gaps,
    draw_sheet_index,
    elevation_pages,
    furniture_gaps,
    furniture_problems,
    furniture_sizes,
    index_entries,
    room_ceilings,
    section_view,
    walk_note,
)
from app.services.generators.floor_plan_setting_out import (
    CHAIN_FONT_PT,
    ROW_PT,
    SIDES,
    SideChain,
    chain_labels,
    columns_inside_rooms,
    entry_outlines,
    floor_columns,
    grid_chain,
    is_open_room,
    row_count,
    side_chains,
    stair_outlines,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_PRIMARY,
    SLATE_HEADER,
    SURFACE_ZEBRA,
    OpeningScheduleType,
    adaptive_sheet_viewport_mm,
    draw_dated_issue_footer,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    opening_marks,
    opening_schedule_type,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.stair_presentation import stair_plan_projection
from app.services.stair_surface_source import validate_stair_surfaces
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.pdfgen.pathobject import PDFPathObject
from shapely import STRtree, covers
from shapely.creation import box as line_boxes
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry

logger = logging.getLogger("scaffold.generators.floor_plan_pdf")


def _ceiling_note(targets: list[dict], ids: set[str]) -> str | None:
    """Only summarize the rooms drawn on this sheet. Parking has its own note."""
    rows = [r for r in targets if isinstance(r, dict) and str(r.get("room_id")) in ids
            and r.get("room_type") != "parking"]

    def valid(value: Any) -> bool:
        return type(value) in (float, int) and math.isfinite(value) and value > 0

    def span(values: list[float]) -> str:
        lo, hi = f"{min(values):.2f}", f"{max(values):.2f}"
        return lo if lo == hi else f"{lo}–{hi}"

    main = [r["modeled_height_m"] for r in rows if valid(r.get("modeled_height_m"))]
    if not main:
        return None
    note = f"ฝ้าหลัก {span(main)} ม."
    goals = [r["target_m"] for r in rows if valid(r.get("target_m"))]
    if len(goals) == len(rows):
        note += f" เป้า {span(goals)} ม."
    strips = [r["minimum_finish_height_m"] for r in rows if valid(r.get("minimum_finish_height_m"))
              and valid(r.get("modeled_height_m")) and r["minimum_finish_height_m"] < r["modeled_height_m"]]
    if strips:
        note += f" ใต้คาน {min(strips):.3f} ม."
    if any(r.get("status") == "MODELED_BELOW_TARGET" for r in rows):
        note += " ต่ำกว่าเป้า"
    return note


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
ROOM_NAME_LARGE_PT = 12.0
# Every size from the largest down to 7 pt, in half points.
ROOM_NAME_SIZES_PT = tuple(ROOM_NAME_FONT_SIZE_PT - step / 2 for step in range(13))
ROOM_AREA_FONT_SIZE_PT = 10.5
ROOM_CAPTION_CLEARANCE_PT = 1.5
ROOM_CAPTION_SEARCH_STEP_PT = 4.0
ROOM_CAPTION_TOUCH_GAP_PT = 0.05
# With the clearance of both labels this leaves a little more than one letter height between them.
ROOM_MARK_SIDE_GAP_PT = 9.0
SCALE_BAR_FONT_SIZE_PT = 10.5
TITLE_BLOCK_ROW_COUNT = 6
TITLE_BLOCK_FONT_SIZES_PT = (12.0, 11.0, 11.0, 11.0, 11.0, 10.5)


@dataclass(frozen=True)
class _PlanLabel:
    """One paper-space footprint shared by placement, knockout and leader routing."""

    text: str
    font: str
    size: float
    x: float
    y: float
    vertical: bool = False
    measured_edge: tuple[float, float] | None = None

    def footprint(self, padding: float = ROOM_CAPTION_CLEARANCE_PT) -> Polygon:
        half = stringWidth(self.text, self.font, self.size) / 2 + padding
        ascent, descent = getAscentDescent(self.font, self.size)
        if self.vertical:
            return box(self.x - ascent - padding, self.y - half, self.x - descent + padding, self.y + half)
        return box(self.x - half, self.y + descent - padding, self.x + half, self.y + ascent + padding)

    def draw(self, c: pdf_canvas.Canvas, *, knockout: bool = True) -> None:
        c.saveState()
        if knockout:
            left, bottom, right, top = self.footprint(0.7).bounds
            c.setFillColorRGB(1, 1, 1)
            c.rect(left, bottom, right - left, top - bottom, fill=1, stroke=0)
        c.translate(self.x, self.y)
        if self.vertical:
            c.rotate(90)
        c.setFillColor(INK_PRIMARY)
        c.setFont(self.font, self.size)
        c.drawCentredString(0, 0, self.text)
        c.restoreState()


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


@dataclass(frozen=True)
class _PlanOutside:
    """What stands around the plan on paper. Offsets are points from the plan edge."""

    chains: dict[str, SideChain]
    grid_lines: dict[str, tuple[float, ...]]
    opening_line: dict[str, float]
    grid_line: dict[str, float]
    overall: dict[str, float]
    bubble: dict[str, float]
    margins: tuple[float, float, float, float]
    columns: list[tuple[str, Polygon]]
    entry: dict[str, list[list[tuple[float, float]]]]
    notes: list[str] = field(default_factory=list)
    legend: list[str] = field(default_factory=list)
    record: dict[str, Any] = field(default_factory=dict)


def _caption_center(
    center: tuple[float, float],
    text_bounds: tuple[float, float, float, float],
    room_outline: Polygon,
    door_clearances: tuple[BaseGeometry, ...],
    wall_ink: tuple[BaseGeometry, ...],
) -> tuple[float, float] | None:
    def caption_at(x: float, y: float) -> Polygon:
        left, bottom, right, top = text_bounds
        return box(x + left, y + bottom, x + right, y + top)

    preferred_caption = caption_at(*center)
    obstacles = [shape for shape in (*door_clearances, *wall_ink) if shape.intersects(room_outline)]
    if room_outline.covers(preferred_caption) and not any(shape.intersects(preferred_caption) for shape in obstacles):
        return center

    min_x, min_y, max_x, max_y = room_outline.bounds
    left, bottom, right, top = text_bounds

    def axis_positions(start: float, end: float, preferred: float, edges: list[float]) -> list[float]:
        if start > end:
            return []
        steps = max(1, math.ceil((end - start) / ROOM_CAPTION_SEARCH_STEP_PT))
        return sorted({
            min(max(preferred, start), end),
            *(start + (end - start) * index / steps for index in range(steps + 1)),
            *(edge for edge in edges if start <= edge <= end),
        })

    # A narrow free interval between two wall faces can be smaller than the
    # search step. Include placements directly beside the printed obstacles.
    x_edges: list[float] = []
    y_edges: list[float] = []
    for shape in obstacles:
        x1, y1, x2, y2 = shape.bounds
        x_edges.extend((x1 - right - ROOM_CAPTION_TOUCH_GAP_PT, x2 - left + ROOM_CAPTION_TOUCH_GAP_PT))
        y_edges.extend((y1 - top - ROOM_CAPTION_TOUCH_GAP_PT, y2 - bottom + ROOM_CAPTION_TOUCH_GAP_PT))
    x_positions = axis_positions(min_x - left, max_x - right, center[0], x_edges)
    y_positions = axis_positions(min_y - bottom, max_y - top, center[1], y_edges)
    positions = sorted(
        ((x, y) for x in x_positions for y in y_positions),
        key=lambda point: math.dist(center, point),
    )
    occupied = STRtree(obstacles)
    for x, y in positions:
        caption = caption_at(x, y)
        if room_outline.covers(caption) and not occupied.query(caption, predicate="intersects").size:
            return x, y
    return None


def _apart_on_line(shape: BaseGeometry) -> BaseGeometry:
    """Widen a horizontal label by about one character, so that its neighbour never reads as the same number."""
    x0, y0, x1, y1 = shape.bounds
    return box(x0 - ROOM_MARK_SIDE_GAP_PT, y0, x1 + ROOM_MARK_SIDE_GAP_PT, y1) if x1 - x0 > y1 - y0 else shape


def _clear_position(
    center: tuple[float, float],
    block: Sequence[_PlanLabel],
    room_outline: Polygon,
    obstacles: Sequence[BaseGeometry],
) -> tuple[float, float] | None:
    """Move a block of lines to the nearest place where every line has its full clearance.

    Each line is checked by itself, so a short line may stand beside a door swing.
    """
    rects = [label.footprint().bounds for label in block]
    # The exact centre is the first candidate. Avoid a full grid for an unobstructed room.
    centred = [box(center[0] + lft, center[1] + low, center[0] + rgt, center[1] + high)
               for lft, low, rgt, high in rects]
    if all(room_outline.covers(rect) and not any(shape.intersects(rect) for shape in obstacles)
           for rect in centred):
        return center
    near = [shape for shape in obstacles if shape.intersects(room_outline)]

    def axis_positions(axis: int) -> list[float]:
        low, high = room_outline.bounds[axis], room_outline.bounds[axis + 2]
        start = low - min(rect[axis] for rect in rects)
        end = high - max(rect[axis + 2] for rect in rects)
        if start > end:
            return []
        steps = max(1, math.ceil((end - start) / ROOM_CAPTION_SEARCH_STEP_PT))
        edges = {
            round(edge, 2)
            for shape in near for rect in rects
            for edge in (shape.bounds[axis] - rect[axis + 2] - ROOM_CAPTION_TOUCH_GAP_PT,
                         shape.bounds[axis + 2] - rect[axis] + ROOM_CAPTION_TOUCH_GAP_PT)
        }
        return sorted({
            min(max(center[axis], start), end),
            *(start + (end - start) * index / steps for index in range(steps + 1)),
            *(edge for edge in edges if start <= edge <= end),
        })

    y_positions = axis_positions(1)
    positions = sorted(
        ((x, y) for x in axis_positions(0) for y in y_positions),
        key=lambda point: math.dist(center, point),
    )
    occupied = STRtree(near)
    for left, bottom, right, top in rects:
        if not positions:
            return None
        lines = line_boxes(
            [x + left for x, _ in positions], [y + bottom for _, y in positions],
            [x + right for x, _ in positions], [y + top for _, y in positions],
        )
        blocked = {int(index) for index in occupied.query(lines, predicate="intersects")[0]}
        inside = covers(room_outline, lines)
        positions = [point for index, point in enumerate(positions) if inside[index] and index not in blocked]
    return positions[0] if positions else None


def _caption_block(rows: Sequence[tuple[str, str, float]], side: int = 0) -> list[_PlanLabel]:
    """Stack lines around the origin: centred, or flush left (-1) or right (1)."""
    widths = [stringWidth(*row) for row in rows]
    metrics = [getAscentDescent(font, size) for _, font, size in rows]
    top = (sum(ascent - descent for ascent, descent in metrics) + len(rows) - 1.0) / 2
    block: list[_PlanLabel] = []
    for (text, font, size), width, (ascent, descent) in zip(rows, widths, metrics, strict=True):
        block.append(_PlanLabel(text, font, size, side * (max(widths) - width) / 2, top - ascent))
        top -= ascent - descent + 1.0
    return block


def _fit_room_caption(
    name_lines: Sequence[list[str]],
    area_text: str,
    center: tuple[float, float],
    room_outline: Polygon,
    *,
    fixed: Sequence[BaseGeometry],
    walk_labels: Sequence[BaseGeometry],
    dimensions: Sequence[BaseGeometry],
    furniture: Sequence[BaseGeometry],
) -> list[_PlanLabel] | None:
    """Fit the full room name at the largest size, on one line or split between words."""
    name_font, area_font = _pdf_font_name(bold=True), _pdf_font_name()

    def placed(block: list[_PlanLabel], near: tuple[float, float], blocked: Sequence[BaseGeometry]) -> list[_PlanLabel]:
        position = _clear_position(near, block, room_outline, blocked)
        if position is None:
            return []
        return [replace(label, x=label.x + position[0], y=label.y + position[1]) for label in block]

    def together(size: float, area_size: float, blocked: Sequence[BaseGeometry]) -> list[_PlanLabel]:
        for lines in name_lines:
            rows = [*((line, name_font, size) for line in lines), (area_text, area_font, area_size)]
            for side in (0, -1, 1):
                if labels := placed(_caption_block(rows, side), center, blocked):
                    return labels
        return []

    def apart(size: float, area_size: float, blocked: Sequence[BaseGeometry]) -> list[_PlanLabel]:
        for lines in name_lines:
            for side in (0, -1, 1) if len(lines) > 1 else (0,):
                name = placed(_caption_block([(line, name_font, size) for line in lines], side), center, blocked)
                if not name:
                    continue
                # The area stays in the same room, as near to its name as the free floor allows.
                near = (name[-1].x, name[-1].y - size)
                taken = [*blocked, *(label.footprint() for label in name)]
                if area := placed(_caption_block([(area_text, area_font, area_size)]), near, taken):
                    return [*name, *area]
        return []

    movable = [*fixed, *walk_labels]
    reserved = [*movable, *dimensions]
    large = [size for size in ROOM_NAME_SIZES_PT if size >= ROOM_NAME_LARGE_PT]
    # The name keeps off the furniture where the room has the floor for it.
    # After that, prefer moving a dimension over shrinking a legible name.
    tiers: list[Sequence[BaseGeometry]] = [reserved, movable]
    for blocked in [[*reserved, *furniture], *tiers] if furniture else tiers:
        for size in large:
            if labels := together(size, ROOM_AREA_FONT_SIZE_PT, blocked):
                return labels
    # A tight room: keep the area at a readable size, on its own if necessary.
    # Only the last pass may take the place of a walking width.
    passes = [tiers, [fixed]] if walk_labels else [tiers]
    for tiers in passes:
        for size in ROOM_NAME_SIZES_PT:
            smallest_area = 8.5 if size >= 9.0 else size - 0.5
            areas = [ROOM_AREA_FONT_SIZE_PT, *(pt for pt in (9.5, 8.5) if pt > smallest_area), smallest_area]
            # A short second line can clear a central obstruction only when flush to one edge.
            # Keep every alignment that the placement passes below can use.
            open_tiers = [blocked for blocked in tiers if any(
                placed(_caption_block([(line, name_font, size) for line in lines], side), center, blocked)
                for lines in name_lines
                for side in ((0, -1, 1) if len(lines) > 1 else (0,))
            )]
            for fit in (together, apart):
                for blocked in open_tiers:
                    for area_size in areas:
                        if labels := fit(size, area_size, blocked):
                            return labels
    return None


def compile_plan_scene(input_data: GeneratorInput) -> dict[str, Any] | None:
    """Compile the shared 3D model of this run, or nothing without a frozen geometry."""
    snapshot = input_data.spec_json
    geometry = snapshot.get("architecture_geometry") or snapshot.get("_architecture_geometry_snapshot")
    if not isinstance(geometry, dict) or not all(geometry.get(key) for key in ("floors", "rooms", "walls")):
        return None
    from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene

    return compile_bim_3d_scene(
        input_snapshot=snapshot, civil_calc=input_data.calc_results.get("civil"),
        design_run_id=str(input_data.design_run_id), spec_id=str(input_data.spec_id),
        project_name=input_data.project_name, project_code=input_data.project_code,
    )


def compile_plan_furniture(
    input_data: GeneratorInput, scene: dict[str, Any] | None = None,
) -> dict[int, list[dict[str, Any]]] | None:
    """Read the shared model furniture grouped by finished floor."""
    if scene is None:
        scene = compile_plan_scene(input_data)
    if scene is None:
        return None
    furniture_by_floor: dict[int, list[dict[str, Any]]] = {}
    for item in scene["furniture"]:
        furniture_by_floor.setdefault(item["floor_number"], []).append(item)
    return furniture_by_floor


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
        scene = compile_plan_scene(input_data) if floor_layouts else None
        furniture_by_floor = compile_plan_furniture(input_data, scene) if scene is not None else None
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
        setting_out: list[dict[str, Any]] = []
        geometry = (input_data.spec_json or {}).get("architecture_geometry")
        walks = walk_clearance(geometry, scene["furniture"]) if scene is not None and geometry else {}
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
                        furniture=(furniture_by_floor.get(floor_layout.floor_number, [])
                                   if furniture_by_floor is not None else None),
                        scene=scene,
                        setting_out=setting_out,
                        walk=walks.get(floor_layout.floor_number, []),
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
                "setting_out": setting_out,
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
        furniture: Sequence[dict[str, Any]] | None = None,
        scene: dict[str, Any] | None = None,
        setting_out: list[dict[str, Any]] | None = None,
        walk: Sequence[dict[str, Any]] = (),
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
            drawing_title_en=floor_plan_drawing_title(floor_layout.floor_number, sheet_count),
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
            floor_plan_drawing_title(floor_layout.floor_number, sheet_count),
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
        outside = self._plan_outside(input_data, floor_layout, scale, scene, (drawing_w, drawing_h))
        if (note := walk_note(walk)) is not None:
            outside.notes.insert(0, note)
        if furniture is not None:
            cars = car_space(floor_layout.rooms, list(getattr(floor_layout, "wall_segments", []) or []), outside.columns)
            outside.notes[1:1] = [*furniture_problems(floor_layout.rooms, furniture, outside.columns), *([cars] if cars else [])]
            if (sizes := furniture_sizes(furniture)) is not None:
                outside.legend.append(sizes)
        outside.record.update(notes=list(outside.notes), walk=list(walk))
        left, right, top, bottom = outside.margins
        origin_x = drawing_left + left + max(0.0, (drawing_w - left - right - paper_w) / 2.0)
        origin_y = plan_bottom + max(bottom, (drawing_h - top - paper_h + bottom) / 2.0)

        self._draw_grid(c, origin_x, origin_y, total_w_mm, total_h_mm, scale)
        source_walls = list(getattr(floor_layout, "wall_segments", []))
        source_openings = list(getattr(floor_layout, "openings", [])) if source_walls else []
        composition = input_data.dxf_composition
        from app.services.opening_register import classify_openings

        if composition is not None:
            project_rooms = [room for floor in composition.floors for room in floor.rooms]
            raw_openings = [opening for floor in composition.floors for opening in floor.openings]
        else:
            geometry = (input_data.spec_json or {}).get("architecture_geometry") or {}
            project_rooms = geometry.get("rooms") or input_data.rooms or []
            raw_openings = geometry.get("openings") or []
        source_openings = classify_openings(source_openings, project_rooms)
        project_openings = classify_openings(raw_openings, project_rooms)
        local_counts = Counter(key for opening in source_openings if (key := opening_schedule_type(opening)) is not None)
        project_types = [key for opening in project_openings if (key := opening_schedule_type(opening)) is not None]
        project_marks = opening_marks([*project_types, *local_counts])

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
        # A cut in a wall face contains glazing or the threshold. Keep the
        # complete wall band clear, even in a plan without any swing doors.
        wall_ink = tuple(
            LineString((paper(start), paper(end))).buffer(
                max(float(wall.get("thickness_mm") or 150.0), 20.0) / (2 * scale) * mm + 0.5
            )
            for wall in source_walls
            for start, end, *_ in (wall_geometry(wall),)
        )
        column_ink = tuple(Polygon([paper(point) for point in shape.exterior.coords]) for _label, shape in outside.columns)
        label_obstacles: list[BaseGeometry] = [*door_clearances, *wall_ink, *column_ink]
        annotation_frame = box(drawing_left + 1.5 * mm, plan_bottom, drawing_left + drawing_w - 1.5 * mm, drawing_top)
        captions: list[_PlanLabel] = []
        dimensioned_rooms = [
            room for room in floor_layout.rooms
            if not (
                source_walls
                and all(
                    math.isclose(value, expected, abs_tol=0.001)
                    for value, expected in (
                        (room.x, min_x_m),
                        (room.y, min_y_m),
                        (room.width, floor_layout.total_width),
                        (room.length, floor_layout.total_length),
                    )
                )
            )
        ]
        # Reserve proposed edge lanes while fitting room names. Re-check
        # every lane against the actual captions before any numbers are drawn.
        proposed = self._room_dimensions(
            dimensioned_rooms, origin_x, origin_y, min_x_m, min_y_m, scale, label_obstacles, annotation_frame,
        )
        room_dim_obstacles = tuple(label.footprint() for label in proposed)
        furniture_ink = tuple(
            box(*paper((1000 * float(item["x_m"]), 1000 * float(item["y_m"]))),
                *paper((1000 * (float(item["x_m"]) + item["width_m"]), 1000 * (float(item["y_m"]) + item["depth_m"]))))
            for item in furniture or ()
        )
        # A walking width has few places beside its gap. Find them on a scratch
        # canvas, so a larger room name does not push one onto a door or a wall.
        walk_spots = draw_furniture_gaps(
            pdf_canvas.Canvas(io.BytesIO()), furniture_gaps(walk), paper, _pdf_font_name(bold=True), label_obstacles,
        )
        floor_level = next((getattr(f, "level_z_mm", None) for f in composition.floors
                            if f.floor_number == floor_layout.floor_number), None) if composition else None
        frozen = (input_data.spec_json or {}).get("architecture_geometry") or {}
        if floor_level is None:
            level_m = next((f.get("level_z_m") for f in frozen.get("floors") or []
                            if f.get("floor_number") == floor_layout.floor_number), None)
            if level_m is not None:
                floor_level = float(level_m) * 1000
        wall_names = {"wall_brick_150_nonbearing": "W150", "wall_brick_100": "W100"}
        wall_tags: dict[str, set[str]] = {}
        for wall in frozen.get("walls") or source_walls:
            if mark := wall_names.get(wall.get("wall_type_code")):
                wall_tags.setdefault(str(wall.get("room_id")), set()).add(mark)
        from app.services.generators.wet_room_details import detail_for, floor_section

        register = (((input_data.calc_results or {}).get("sanitary") or {}).get("route_measurements") or {})
        room_references = {}
        wet_marks = set()
        level_marks: list[BaseGeometry] = []
        for room in floor_layout.rooms:
            room_key = str(room.room_id)
            room_marks = sorted(wall_tags.get(room_key, set()))
            if floor_level is not None:
                detail = detail_for(register, str(input_data.design_run_id), room_key, floor_layout.floor_number)
                section = floor_section(floor_level / 1000, detail)
                if section["finish_m"] is not None:
                    room_marks.insert(0, f"FFL {section['finish_m']:+.3f}")
                    wet_marks.add("FFL")
                elif section["concrete_m"] is not None:
                    room_marks.insert(0, f"RC {section['concrete_m']:+.3f}")
                    wet_marks.add("RC")
                else:
                    room_marks.insert(0, f"SL {floor_level / 1000:+.3f}")
            start = len(captions)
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
                wall_ink=(*wall_ink, *column_ink),
                dim_obstacles=room_dim_obstacles,
                furniture_ink=furniture_ink,
                walk_labels=walk_spots,
                captions=captions, room_marks=room_marks,
            )
            if room_marks:
                printed = {label.text for label in captions[start:]}
                level_marks.extend(_apart_on_line(label.footprint()) for label in captions[start:] if label.text in room_marks)
                room_references[room_key] = [mark for mark in room_marks if mark not in printed]
        text_obstacles: list[BaseGeometry] = [label.footprint() for label in captions]
        label_obstacles.extend(text_obstacles)
        # Plot the same presentation furniture as the model under plan linework.
        if source_walls:
            self._draw_floor_furniture(
                c,
                floor_layout.rooms,
                origin_x,
                origin_y,
                scale,
                min_x_m,
                min_y_m,
                source_openings,
                source_walls=source_walls,
                furniture=furniture,
            )
        self._draw_entry(c, outside, paper)
        if source_walls:
            self._draw_source_walls_and_openings(
                c,
                source_walls,
                source_openings,
                paper,
                wall_faces,
                door_swings,
            )
        c.saveState()
        c.setFillColorRGB(0.12, 0.16, 0.22)
        for shape in column_ink:
            x0, y0, x1, y1 = shape.bounds
            c.rect(x0, y0, x1 - x0, y1 - y0, fill=1, stroke=0)
        c.restoreState()
        if input_data.dxf_composition is not None:
            self._draw_source_stairs(c, input_data, floor_layout.floor_number, paper, scale, label_obstacles)
        # Reserve each walking width here. It is drawn after the dimension witnesses below.
        walk_taken = (*text_obstacles, *label_obstacles)
        walk_labels = draw_furniture_gaps(
            pdf_canvas.Canvas(io.BytesIO()), furniture_gaps(walk), paper, _pdf_font_name(bold=True), walk_taken,
        )
        text_obstacles.extend(walk_labels)
        label_obstacles.extend(walk_labels)
        # Structural Grid Lines & Bubbles + Section Cut Markers (P4-01 Thai BIM drafting)
        grid_bubbles = self._draw_structural_grid_bubbles(
            c, input_data, origin_x, origin_y, min_x_m, min_y_m, paper_w, paper_h, scale,
            pad_top=outside.bubble["top"], pad_left=outside.bubble["left"],
        )
        overall_dimensions: list[BaseGeometry] = self._draw_outside_chains(
            c, outside, (origin_x, origin_y, origin_x + paper_w, origin_y + paper_h), scale,
        )
        self._draw_overall_dimensions(
            c,
            origin_x,
            origin_y,
            paper_w,
            paper_h,
            total_w_mm,
            total_h_mm,
            overall_dimensions,
            offset_top=outside.overall["top"],
            offset_left=outside.overall["left"],
        )
        label_obstacles.extend(overall_dimensions)
        text_obstacles.extend(overall_dimensions)
        self._draw_section_cut_markers(
            c, input_data, origin_x, origin_y, min_x_m, min_y_m, paper_w, paper_h, scale,
            [*text_obstacles, *grid_bubbles], label_obstacles, annotation_frame,
        )
        dimensions = self._room_dimensions(
            dimensioned_rooms, origin_x, origin_y, min_x_m, min_y_m, scale, [*label_obstacles, *level_marks],
            annotation_frame,
        )
        # A moved number needs a visible witness to the exact edge it measures.
        # Draw below the text backings so the leader never strikes the digits.
        c.saveState()
        c.setLineWidth(0.32)
        c.setStrokeColorRGB(0.24, 0.32, 0.40)
        for dimension in dimensions:
            if dimension.measured_edge is None:
                raise ValueError("Room dimension has no measured edge")
            center = dimension.footprint().centroid
            c.line(*dimension.measured_edge, center.x, center.y)
        c.restoreState()
        # The backing of a walking width covers a witness that passes behind it.
        # Its own line stays below the room names and dimension numbers.
        draw_furniture_gaps(c, furniture_gaps(walk), paper, _pdf_font_name(bold=True), walk_taken)
        for caption in captions:
            bounds = caption.footprint()
            caption.draw(c, knockout=not any(bounds.intersects(wall) for wall in (*wall_ink, *door_clearances)))
        for dimension in dimensions:
            dimension.draw(c)
            bounds = dimension.footprint()
            text_obstacles.append(bounds)
            label_obstacles.append(bounds)
        if project_marks:
            for item in furniture or ():
                pos_x, pos_y = float(item["x_m"]), float(item["y_m"])
                x0, y0 = paper((1000 * pos_x, 1000 * pos_y))
                x1, y1 = paper((1000 * (pos_x + item["width_m"]), 1000 * (pos_y + item["depth_m"])))
                label_obstacles.append(box(x0, y0, x1, y1).boundary)
            self._draw_opening_marks(
                c, source_openings, source_walls, project_marks, paper, label_obstacles,
                annotation_frame, typo.min_label, text_obstacles,
            )

        composition = input_data.dxf_composition
        views = elevation_pages(composition.floors) if composition is not None else {}
        section_names = [str(line.section_id) for line in getattr(composition, "section_lines", None) or []]
        index_lines = index_entries(section_names, floor_layout.rooms, elevations=bool(views), stairs=bool(
            stair_outlines(composition.stair_sources if composition is not None else (), floor_layout.floor_number)))
        # Leave the full north symbol (18 mm inset, 15 mm reach plus its N) clear in every orientation.
        if composition is not None and draw_sheet_index(
            c, rp_x, rp_bot + 4.0 * mm, rp_w - 36.0 * mm, index_lines, views,
            (_pdf_font_name(), _pdf_font_name(bold=True)),
        ):
            outside.record["sheet_index"] = index_lines
            outside.record["elevation_pages"] = views
        else:
            outside.notes.append("ดูต่อ: A2 รูปด้าน A6 รูปตัด A-11 บานและบันได")
        outside.record["notes"] = list(outside.notes)

        # Compact North Arrow placed cleanly in open bottom-right corner of Right Panel (never touches walls or border)
        self._draw_north_arrow(
            c,
            rp_x + rp_w - 18.0 * mm,
            rp_bot + 18.0 * mm,
            orientation,
            site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
        )

        # The index occupies the bottom 34 mm. The rotated N can extend above it.
        panel_bottom = rp_bot + 37.0 * mm

        # Right Detail & Schedule Panel (GO-Engineering Extra-Large >= 10.5 pt!)
        rp_top = rp_bot + rp_h
        next_y = rp_top

        opening_groups = [
            (mark, key.kind, key.subtype, key.width_mm, key.height_mm, local_counts[key])
            for key, mark in project_marks.items() if local_counts[key]
        ]

        # 2. Room Area Schedule
        room_rows: list[list[str]] = []
        outside.record["schedule_references"] = {key: marks for key, marks in room_references.items() if marks}
        ceilings = room_ceilings(input_data)
        outside.record["ceilings"] = {str(rm.room_id): ceilings.get(str(rm.room_id), "-") for rm in floor_layout.rooms}
        floors_by_room = {str(rm.room_id): floor_code(getattr(rm, "room_type", None)) for rm in floor_layout.rooms}
        if ceilings:
            outside.record["floor_codes"] = floors_by_room
        floor_total_area = 0.0
        for rm in floor_layout.rooms:
            area_v = float(getattr(rm, "area_m2", 0.0) or 0.0)
            floor_total_area += area_v
            # Put remaining references in the room schedule when there is no free floor ink.
            name = " · ".join([str(rm.name), *room_references.get(str(rm.room_id), [])])
            room_rows.append([name, floors_by_room[str(rm.room_id)] or "-",
                              ceilings.get(str(rm.room_id), "-"), f"{area_v:.2f}"])
        room_rows.append([f"รวมพื้นที่ ({len(floor_layout.rooms)} ห้อง)", "", "", f"{floor_total_area:.2f}"])
        open_rooms = [rm for rm in floor_layout.rooms if is_open_room(rm)]
        if open_rooms and len(open_rooms) < len(floor_layout.rooms):
            open_area = sum(float(getattr(rm, "area_m2", 0.0) or 0.0) for rm in open_rooms)
            room_rows.append([f"· ห้องในบ้าน ({len(floor_layout.rooms) - len(open_rooms)} ห้อง)", "", "",
                              f"{floor_total_area - open_area:.2f}"])
            room_rows.append([f"· พื้นที่เปิด ({', '.join(str(rm.name) for rm in open_rooms)})", "", "", f"{open_area:.2f}"])
        if not ceilings:
            room_rows = [[name, area] for name, _code, _ceiling, area in room_rows]
        # The code is one word that cannot wrap, so its column never gets narrower than the word.
        code_ratio = max(0.09, (stringWidth("FL1", _pdf_font_name(), typo.min_label) + 7.0) / rp_w)
        next_y = draw_go_eng_panel_table(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title=f"ตารางพื้นที่ห้อง (ROOM AREA · ชั้น {floor_layout.floor_number})",
            headers=["ห้อง (ROOM)", "พื้น", "ฝ้า (ม.)", "ตร.ม. (m²)"] if ceilings else ["ห้อง (ROOM)", "ตร.ม. (m²)"],
            rows=room_rows,
            typo=typo,
            col_ratios=[0.465 - code_ratio, code_ratio, 0.335, 0.20] if ceilings else [0.70, 0.30],
            right_align_cols={3} if ceilings else {1},
            font_size=typo.min_label,
            min_y=panel_bottom,
            require_complete=True,
        )

        # 3. Opening Schedule (from REAL persisted openings when available)
        if opening_groups:
            op_rows = [
                [mark, subtype.replace("_", " ") or "—",
                 f"{width/1000:.3f} × {height/1000:.3f}" if width and height else "NEEDS DATA", str(qty)]
                for mark, _, subtype, width, height, qty in opening_groups
            ]
            # Use spare dimension-column width for long subtypes only if every size still fits.
            ratios = [0.14, 0.27, 0.40, 0.19]
            if (all(stringWidth(row[2], _pdf_font_name(), typo.min_label) <= rp_w * 0.31 - 6.0 for row in op_rows)
                    and any(stringWidth(row[1], _pdf_font_name(), typo.min_label) > rp_w * 0.27 - 6.0 for row in op_rows)):
                ratios = [0.14, 0.36, 0.31, 0.19]
            next_y = draw_go_eng_panel_table(
                c, rp_x, next_y, rp_w, section_title="ตารางประตู-หน้าต่าง (OPENING SCHEDULE)",
                headers=["รหัส", "ชนิด", "ก×ส (ม.)", "จำนวน"], rows=op_rows, typo=typo,
                col_ratios=ratios, right_align_cols={3},
                font_size=typo.min_label, min_y=panel_bottom, require_complete=True,
            )

        # 4. Wall Legend & Design Checks
        design_notes = list(outside.legend)
        if floor_level is not None:
            design_notes.append("SL ระดับชั้นอ้างอิง (ม.) ไม่รวมพื้นลด")
        if "FFL" in wet_marks:
            design_notes.append("FFL ระดับผิวสำเร็จหน้าประตู (ม.) ดูชั้นวัสดุใน PIPE-LAYOUT")
        if "RC" in wet_marks:
            design_notes.append("RC ระดับหลังพื้น คสล. (ม.) ไม่รวมชั้นวัสดุผิว")
        drawn_codes = sorted({code for r in floor_layout.rooms for code in wall_tags.get(str(r.room_id), ())})
        if drawn_codes:
            design_notes.append(" · ".join(f"{code} ผนังก่ออิฐ {code[1:]} มม." for code in drawn_codes))
        spec_json = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
        ceiling_targets = spec_json.get("brief_ceiling_targets")
        if isinstance(ceiling_targets, list) and ceiling_targets:
            ceiling_note = _ceiling_note(ceiling_targets, {str(r.room_id) for r in floor_layout.rooms})
            if ceiling_note:
                design_notes.append(ceiling_note)
        parking_cl = spec_json.get("brief_parking_clearance")
        if (isinstance(parking_cl, dict) and parking_cl.get("ceiling_target_m")
                and any(room.room_type == "parking" for room in floor_layout.rooms)):
            low_m = parking_cl.get("lowest_modeled_opening_or_ceiling_m")
            low_txt = f"{float(low_m):.2f} ม." if isinstance(low_m, (int, float)) else "รอตรวจ"
            label = "ระยะลอดโครงสร้าง" if parking_cl.get("vehicle_route") else "ช่องเปิดต่ำสุด"
            design_notes.append(
                f"ที่จอดรถ · เป้าฝ้า {float(parking_cl['ceiling_target_m']):.2f} ม. · {label} {low_txt}"
            )
        design_notes.append("ตรวจสอบแนวเสา ระยะร่น และระดับพื้นก่อนเริ่มก่อสร้าง")

        # Stay below the dimension lanes, entry, section badges and any displaced labels.
        clear_top = min([
            origin_y - max(bottom, 6.0 * mm),
            *(shape.bounds[1] for shape in label_obstacles if not shape.is_empty),
            *(paper(point)[1] for rings in outside.entry.values() for ring in rings for point in ring),
        ]) - mm
        scale_end = drawing_left + 2.0 * mm + SCALE_BAR_MODEL_LENGTH_M * 1000.0 / scale * mm
        key_left = scale_end + 7.0 * mm + stringWidth(
            f"m   SCALE 1:{scale}", _pdf_font_name(bold=True), SCALE_BAR_FONT_SIZE_PT,
        )
        key_right = drawing_left + drawing_w - 2.0 * mm
        outside.record["unprinted"] = self._draw_floor_notes(
            c, outside.notes, design_notes,
            panel=(rp_x, panel_bottom, rp_x + rp_w, next_y),
            below_plan=(drawing_left + 2.0 * mm, plan_bottom, key_right, clear_top),
            beside_scale=(key_left, drawing_bottom, key_right, min(plan_bottom, clear_top)),
            font_size=typo.min_label,
        )

        # Exact Physical 5m Graphic Scale Bar at bottom-left of Plan Zone
        self._draw_scale_bar(
            c,
            page_size,
            scale,
            x=drawing_left + 2.0 * mm,
            y=drawing_bottom + 7.5 * mm,
        )
        if setting_out is not None:
            setting_out.append(outside.record)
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
        wall_ink: tuple[BaseGeometry, ...] = (),
        dim_obstacles: tuple[BaseGeometry, ...] = (),
        furniture_ink: tuple[BaseGeometry, ...] = (),
        walk_labels: Sequence[BaseGeometry] = (),
        captions: list[_PlanLabel],
        room_marks: Sequence[str] = (),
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

        words = room.name.split()
        wrapped_lines: list[str] = [room.name]
        if len(words) >= 2:
            mid = max(1, len(words) // 2)
            wrapped_lines = [" ".join(words[:mid]), " ".join(words[mid:])]
        area_text = f"{room.area_m2:.1f} m\u00b2"
        center = (rx + rw / 2.0, ry + rh / 2.0)
        labels = _fit_room_caption(
            [[room.name], wrapped_lines] if len(words) >= 2 else [[room.name]], area_text, center, room_outline,
            fixed=(*door_clearances, *wall_ink), walk_labels=walk_labels,
            dimensions=dim_obstacles, furniture=furniture_ink,
        ) if room_outline.is_valid else None
        # Supplement, never displace or shrink, the measured name and area.
        if room_marks and labels:
            taken = [*door_clearances, *wall_ink, *walk_labels, *map(_apart_on_line, dim_obstacles), *furniture_ink,
                     *(label.footprint() for label in labels)]
            for mark in room_marks:
                block = _caption_block([(mark, _pdf_font_name(), ROOM_AREA_FONT_SIZE_PT)])
                near = labels[-1].x, labels[-1].y - 12.0
                if position := _clear_position(near, block, room_outline, taken):
                    label = replace(block[0], x=position[0], y=position[1] + block[0].y)
                    taken.append(label.footprint())
                    labels.append(label)
        if labels is None:
            # Preserve the original full-name fallback and flag the sheet for visual review.
            logger.warning("No clear floor-plan caption fit for %s at 1:%s, check placement", room.name, scale)
            name_font = _pdf_font_name(bold=True)
            max_text_w = max(rw - 4.0, 12.0)
            name_size = float(ROOM_NAME_FONT_SIZE_PT)
            while name_size > 7.5 and max(stringWidth(line, name_font, name_size) for line in wrapped_lines) > max_text_w:
                name_size -= 0.5
            area_font, area_size = _pdf_font_name(), float(ROOM_AREA_FONT_SIZE_PT)
            while area_size > 7.5 and stringWidth(area_text, area_font, area_size) > max_text_w:
                area_size -= 0.5
            rows = [*((line, name_font, name_size) for line in wrapped_lines), (area_text, area_font, area_size)]
            labels = [replace(label, x=label.x + center[0], y=label.y + center[1]) for label in _caption_block(rows)]
        captions.extend(labels)

    @staticmethod
    def _plan_outside(
        input_data: GeneratorInput, floor_layout: Any, scale: int, scene: dict[str, Any] | None,
        room: tuple[float, float],
    ) -> _PlanOutside:
        """Choose the dimension lanes around the plan and keep the plain sheet when they do not fit."""
        spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
        ancillary = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
        grids = ancillary.get("structural_grids_v2") or ancillary.get("structural_grids") or []
        composition = input_data.dxf_composition
        number = floor_layout.floor_number
        walls = list(getattr(floor_layout, "wall_segments", []) or [])
        # A layout made from room sizes alone has no stored origin.
        x0, y0 = (1000 * safe_float(getattr(floor_layout, axis, 0.0), 0.0) for axis in ("min_x", "min_y"))
        x1, y1 = x0 + 1000 * floor_layout.total_width, y0 + 1000 * floor_layout.total_length
        shafts = stair_outlines(composition.stair_sources if composition is not None else (), number)
        chains = side_chains(
            floor_layout.rooms, shafts, walls, list(getattr(floor_layout, "openings", []) or []) if walls else [],
            grids, (x0, y0, x1, y1),
        )
        columns = floor_columns(ancillary, number)
        lowest = composition is not None and number == min(floor.floor_number for floor in composition.floors)
        entry = entry_outlines(scene if lowest else None)
        per_mm = mm / scale
        font = _pdf_font_name()
        rows = {side: row_count(chain_labels(chain.points_mm, per_mm, font)) for side, chain in chains.items()}
        lines = {"top": grid_chain(grids, "X", x0, x1), "left": grid_chain(grids, "Y", y0, y1)}
        reach = {side: 0.0 for side in SIDES}
        for ring in (ring for kind in ("floor", "post") for ring in entry[kind]):
            for x, y in ring:
                for side, value in (("left", x0 - x), ("right", x - x1), ("top", y - y1), ("bottom", y0 - y)):
                    reach[side] = max(reach[side], value * per_mm)

        def lanes(with_entry: bool, with_chains: bool) -> _PlanOutside:
            beyond = reach if with_entry else dict.fromkeys(SIDES, 0.0)
            opening_line, grid_line, overall, bubble, margin = {}, {}, {}, {}, {}
            for side in SIDES:
                edge = 9.0 * mm if beyond[side] <= 0 else max(9.0 * mm, beyond[side] + 3.0 * mm)
                used = 0.0
                if with_chains and side in chains:
                    opening_line[side] = edge
                    used = edge + rows[side] * ROW_PT + 1.0 * mm
                if side in lines:
                    if with_chains and len(lines[side]) > 2:
                        grid_line[side] = max(used + 1.0 * mm, edge)
                        used = grid_line[side] + ROW_PT + 1.0 * mm
                    overall[side] = max(used + 1.0 * mm, 8.0 * mm if beyond[side] <= 0 else edge)
                    bubble[side] = overall[side] + 9.0 * mm
                    margin[side] = bubble[side] + 3.5 * mm
                else:
                    # Section badges stand outside the last chain.
                    margin[side] = max(used, beyond[side]) + 7.0 * mm if used or beyond[side] else 2.0 * mm
            return _PlanOutside(
                chains=chains if with_chains else {}, grid_lines=lines if with_chains else {},
                opening_line=opening_line, grid_line=grid_line, overall=overall, bubble=bubble,
                margins=(margin["left"], margin["right"], margin["top"], margin["bottom"]),
                columns=columns, entry=entry if with_entry else {"floor": [], "post": [], "above": []},
            )

        plan_w, plan_h = (x1 - x0) * per_mm, (y1 - y0) * per_mm
        result = _PlanOutside(
            chains={}, grid_lines={}, opening_line={}, grid_line={},
            overall={"top": 8.0 * mm, "left": 8.0 * mm}, bubble={"top": 17.0 * mm, "left": 17.0 * mm},
            margins=(14.0 * mm, 2.0 * mm, 14.0 * mm, 3.0 * mm), columns=columns,
            entry={"floor": [], "post": [], "above": []},
        )
        for with_entry in (True, False):
            candidate = lanes(with_entry, True)
            left, right, top, bottom = candidate.margins
            if plan_w + left + right <= room[0] and plan_h + top + bottom <= room[1]:
                result = candidate
                break
        level = next((floor.level_z_mm for floor in composition.floors if floor.floor_number == number), None) \
            if composition is not None else None
        # Setting-out notes take priority over supplementary legend and design text.
        notes = []
        inside = columns_inside_rooms(columns, floor_layout.rooms, walls)
        for label, name, gap in inside:
            notes.append(f"ตรวจ: เสา {label} ลอยใน {name} ห่างผนัง {gap:.0f} มม.")
        if level is not None:
            notes.append(f"พื้นชั้นนี้ {level / 1000:+.3f} ม. ระดับลดห้องน้ำดูแบบขยาย PIPE-LAYOUT")
        if composition is not None:
            codes = floor_code_note(
                (getattr(rm, "room_type", None) for rm in floor_layout.rooms),
                has_selection=bool((spec.get("architecture") or {}).get("floor_material_by_use")),
            ) if room_ceilings(input_data) else None
            notes.append(codes or "ตรวจรายการวัสดุพื้นและสถานะราคาใน BOQ-ARCH")
        if any(result.entry.values()):
            notes.append("ขั้นทางเข้าอ่านจากแบบ 3 มิติ ราคาดูงบทั้งหลัง")
        elif any(entry.values()):
            notes.append("ทางเข้ามีขั้นและฐาน ดูแผ่นวัสดุใน A2")
        skipped = [key for chain in result.chains.values() for key in chain.skipped_ids]
        if skipped:
            notes.append(f"ช่องที่ซ้อนหลังช่องอื่น {len(skipped)} ช่อง ดูตำแหน่งใน A-11")
        if shafts:
            notes.append("ช่องบันได " + ", ".join(
                f"{shape.bounds[2] - shape.bounds[0]:.0f} × {shape.bounds[3] - shape.bounds[1]:.0f} มม." for shape in shafts
            ) + " ไม่รวมในตารางพื้นที่")
        result.legend.extend(["เส้นทึบหนา: ผนัง", "เส้นประเทา: ขอบเขตพื้นที่เปิดโล่งไม่มีผนังกั้น"])
        if columns:
            result.legend.append("สี่เหลี่ยมทึบ: เสาโครงสร้าง")
        result.legend.append("เลขมี mm วัดกึ่งกลางผนัง")
        if result.chains or result.grid_line:
            result.legend.append("เลขรอบนอกไม่มีหน่วย: มม. ถึงแนวเสาและขอบช่อง")
        result.notes.extend(notes)
        result.record.update({
            "floor_number": number,
            "opening_chains": {side: {"points_mm": list(chain.points_mm), "opening_ids": list(chain.opening_ids),
                                      "skipped_ids": list(chain.skipped_ids)} for side, chain in result.chains.items()},
            "grid_chains": {side: list(points) for side, points in result.grid_lines.items() if side in result.grid_line},
            "columns": [label for label, _shape in columns],
            "columns_inside_rooms": [{"column": label, "room": name, "gap_mm": round(gap, 1)} for label, name, gap in inside],
            "notes": list(notes),
            "entry_parts": sum(len(rings) for rings in result.entry.values()),
        })
        return result

    @staticmethod
    def _draw_floor_notes(
        c: pdf_canvas.Canvas, notes: Sequence[str], extra: Sequence[str], *,
        panel: tuple[float, float, float, float],
        below_plan: tuple[float, float, float, float],
        beside_scale: tuple[float, float, float, float],
        font_size: float,
    ) -> list[str]:
        """Place complete notes in reading order. Each box is (left, bottom, right, top) in points."""
        font, bold = _pdf_font_name(), _pdf_font_name(bold=True)
        title = "ข้อกำหนดและสัญลักษณ์ (LEGEND & CHECKS)"
        left, bottom, right, top = panel
        heading = min(12.5, (right - left) / stringWidth(title, bold, 1.0))
        rule = top - 1.40 * heading
        body = (left + 2.0, bottom, right - 2.0, rule - 1.5)
        items = [*notes, *extra]

        def fit(size: float, *, pack_legend: bool = False) -> tuple[int, list[tuple[float, float, str]]]:
            # Sarabun spans about 1.30 em including the Thai marks and descenders.
            leading = 1.36 * size
            placed: list[tuple[float, float, str]] = []
            count = 0
            pending = sorted(extra, key=lambda text: -stringWidth(text, font, size)) if pack_legend else []
            for band in (body, below_plan, beside_scale):
                x, low, end, high = band
                width = end - x
                if width <= 0 or high - low < leading or (band is body and heading < 10.0):
                    continue
                lines: list[str] = []
                for item in (notes if pack_legend else items)[count:]:
                    label = f"• {item}"
                    # Share long rows below the drawing, but keep a wrapped note in one box.
                    if (lines and band is not body
                            and stringWidth(f"{lines[-1]}   {label}", font, size) <= width):
                        lines[-1] += f"   {label}"
                    else:
                        wrapped = simpleSplit(label, font, size, width)
                        if ((len(lines) + len(wrapped)) * leading > high - low
                                or any(stringWidth(line, font, size) > width for line in wrapped)):
                            break
                        lines.extend(wrapped)
                    count += 1
                # Once all setting-out notes are placed, fit independent legend entries
                # by measured width. Keep each entry intact, including its bullet.
                if pack_legend and count >= len(notes):
                    while pending and (len(lines) + 1) * leading <= high - low:
                        row = ""
                        for item in pending.copy():
                            candidate = f"{row}   • {item}" if row else f"• {item}"
                            if stringWidth(candidate, font, size) <= width:
                                row = candidate
                                pending.remove(item)
                                count += 1
                        if not row:
                            break
                        lines.append(row)
                placed.extend((x, high - 1.10 * size - i * leading, line) for i, line in enumerate(lines))
            return count, placed

        def fit_every_row(size: float) -> list[tuple[float, float, str]] | None:
            """Put each item, longest first, whole on the row that it fills best. This gives up the reading order."""
            leading, gap = 1.36 * size, stringWidth("   ", font, size)
            free: list[list[Any]] = []
            for band in (body, below_plan, beside_scale):
                x, low, end, high = band
                if end > x and not (band is body and heading < 10.0):
                    free += [[end - x + gap, x, high - 1.10 * size - i * leading, []] for i in range(int((high - low) / leading))]
            for item in sorted(items, key=lambda text: -stringWidth(text, font, size)):
                need = stringWidth(f"• {item}", font, size) + gap
                row = min((r for r in free if r[0] >= need), key=lambda r: r[0], default=None)
                if row is None:
                    return None
                row[0] -= need
                row[3].append(f"• {item}")
            return [(x, y, "   ".join(texts)) for _, x, y, texts in free if texts]

        size = max(10.0, font_size)
        count, rows = fit(size)
        if count < len(items):
            for trial in (size, 10.0):
                packed_count, packed_rows = fit(trial, pack_legend=True)
                if packed_count == len(items):
                    size, count, rows = trial, packed_count, packed_rows
                    break
        if count < len(items) and (every := fit_every_row(10.0)) is not None:
            size, count, rows = 10.0, len(items), every
        if count < len(items) and size > 10.0:
            compact_count, compact_rows = fit(10.0)
            if compact_count > count:
                size, count, rows = 10.0, compact_count, compact_rows
        if count < len(notes):
            raise ValueError(f"FLR-SETTING-OUT: only {count} of {len(notes)} notes fit at readable size")
        if count < len(items):
            logger.warning("Floor plan has no space for %d supplementary items", len(items) - count)

        c.saveState()
        if rows and rows[0][0] == body[0]:
            c.setFillColor(ACCENT_NAVY)
            c.setFont(bold, heading)
            c.drawString(left, top - 1.08 * heading, title)
            c.setStrokeColor(ACCENT_NAVY)
            c.setLineWidth(1.0)
            c.line(left, rule, right, rule)
        c.setFillColor(INK_PRIMARY)
        c.setFont(font, size)
        for x, y, line in rows:
            c.drawString(x, y, line)
        c.restoreState()
        return items[count:]

    @staticmethod
    def _draw_entry(c: pdf_canvas.Canvas, outside: _PlanOutside, paper: Callable[[Point], Point]) -> None:
        """Draw entry landing, steps, posts and the canopy edge above them."""
        c.saveState()
        c.setStrokeColorRGB(0.35, 0.40, 0.47)
        c.setLineWidth(0.4)
        for kind, rings in outside.entry.items():
            c.setDash([3.0, 2.0] if kind == "above" else [])
            c.setFillColorRGB(*((0.12, 0.16, 0.22) if kind == "post" else (0.96, 0.96, 0.97)))
            for ring in rings:
                path = c.beginPath()
                path.moveTo(*paper(ring[0]))
                for point in ring[1:]:
                    path.lineTo(*paper(point))
                path.close()
                c.drawPath(path, fill=0 if kind == "above" else 1, stroke=1)
        c.restoreState()

    @staticmethod
    def _draw_outside_chains(
        c: pdf_canvas.Canvas, outside: _PlanOutside, plan: tuple[float, float, float, float], scale: int,
    ) -> list[BaseGeometry]:
        """Draw the column and opening chains outside the plan and return the ink to keep clear."""
        font = _pdf_font_name()
        per_mm = mm / scale
        x0, y0, x1, y1 = plan
        ink: list[BaseGeometry] = []
        rows = [(side, chain.points_mm, outside.opening_line[side]) for side, chain in outside.chains.items()]
        rows += [(side, outside.grid_lines[side], offset) for side, offset in outside.grid_line.items()]
        c.saveState()
        c.setStrokeColorRGB(0.30, 0.36, 0.44)
        labels: list[_PlanLabel] = []
        for side, points, offset in rows:
            across = {"top": y1 + offset, "bottom": y0 - offset, "left": x0 - offset, "right": x1 + offset}[side]
            outward = 1 if side in {"top", "right"} else -1
            horizontal = side in {"top", "bottom"}
            base = x0 if horizontal else y0
            along = [base + (point - points[0]) * per_mm for point in points]
            c.setLineWidth(0.35)
            c.line(*((along[0], across, along[-1], across) if horizontal else (across, along[0], across, along[-1])))
            for value in along:
                c.setLineWidth(0.7)
                c.line(*((value - 2, across - 2, value + 2, across + 2) if horizontal
                         else (across - 2, value - 2, across + 2, value + 2)))
            ascent, descent = getAscentDescent(font, CHAIN_FONT_PT)
            baseline = (ascent + descent) / 2
            for label in chain_labels(points, per_mm, font):
                middle = across + outward * ((label.row + 0.5) * ROW_PT + 0.8)
                centre = base - points[0] * per_mm + label.centre
                drawn = (_PlanLabel(label.text, font, CHAIN_FONT_PT, centre, middle - baseline) if horizontal
                         else _PlanLabel(label.text, font, CHAIN_FONT_PT, middle + baseline, centre, vertical=True))
                labels.append(drawn)
                ink.append(drawn.footprint(0.7))
            ink.append(box(along[0], across - 2.5, along[-1], across + 2.5) if horizontal
                       else box(across - 2.5, along[0], across + 2.5, along[-1]))
        c.restoreState()
        for label_ink in labels:
            label_ink.draw(c, knockout=False)
        return ink

    @staticmethod
    def _draw_structural_grid_bubbles(
        c: pdf_canvas.Canvas,
        input_data: GeneratorInput,
        origin_x: float,
        origin_y: float,
        min_x_m: float,
        min_y_m: float,
        paper_w: float,
        paper_h: float,
        scale: int,
        *,
        pad_top: float = 17.0 * mm,
        pad_left: float = 17.0 * mm,
    ) -> list[BaseGeometry]:
        """Draw structural grid axes and their bubbles outside overall dimensions (P4-01).

        Return the room each bubble needs, so that a section badge keeps clear of its number.
        """
        spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
        anc = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
        raw_grids = anc.get("structural_grids_v2") or anc.get("structural_grids") or []
        if not raw_grids:
            return []
        c.saveState()
        r_bub = 3.0 * mm
        clear = r_bub + 1.0 * mm
        bubbles: list[BaseGeometry] = []
        font_b = _pdf_font_name(bold=True)
        for g in raw_grids:
            direction = str(g.get("axis_direction") or "").upper()
            label = str(g.get("axis_label") or "").strip()
            pos_m = g.get("position_m")
            if not label or pos_m is None:
                continue
            if direction == "X":
                gx = origin_x + ((float(pos_m) - min_x_m) * 1000.0 / scale) * mm
                if gx < origin_x - 3 * mm or gx > origin_x + paper_w + 3 * mm:
                    continue
                c.setStrokeColorRGB(0.45, 0.52, 0.62)
                c.setLineWidth(0.30)
                c.setDash([4.0, 2.0, 1.0, 2.0])
                c.line(gx, origin_y - 3.0 * mm, gx, origin_y + paper_h + pad_top - r_bub)
                c.setDash()
                by = origin_y + paper_h + pad_top
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setStrokeColor(ACCENT_NAVY)
                c.setLineWidth(0.7)
                c.circle(gx, by, r_bub, fill=1, stroke=1)
                bubbles.append(box(gx - clear, by - clear, gx + clear, by + clear))
                c.setFillColor(ACCENT_NAVY)
                c.setFont(font_b, 7.2)
                c.drawCentredString(gx, by - 2.3, label[:3])
            elif direction == "Y":
                gy = origin_y + ((float(pos_m) - min_y_m) * 1000.0 / scale) * mm
                if gy < origin_y - 3 * mm or gy > origin_y + paper_h + 3 * mm:
                    continue
                c.setStrokeColorRGB(0.45, 0.52, 0.62)
                c.setLineWidth(0.30)
                c.setDash([4.0, 2.0, 1.0, 2.0])
                c.line(origin_x - pad_left + r_bub, gy, origin_x + paper_w + 3.0 * mm, gy)
                c.setDash()
                bx = origin_x - pad_left
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setStrokeColor(ACCENT_NAVY)
                c.setLineWidth(0.7)
                c.circle(bx, gy, r_bub, fill=1, stroke=1)
                bubbles.append(box(bx - clear, gy - clear, bx + clear, gy + clear))
                c.setFillColor(ACCENT_NAVY)
                c.setFont(font_b, 7.2)
                c.drawCentredString(bx, gy - 2.3, label[:3])
        c.restoreState()
        return bubbles

    @staticmethod
    def _draw_section_cut_markers(
        c: pdf_canvas.Canvas,
        input_data: GeneratorInput,
        origin_x: float,
        origin_y: float,
        min_x_m: float,
        min_y_m: float,
        paper_w: float,
        paper_h: float,
        scale: int,
        dimensions: Sequence[BaseGeometry] = (),
        label_obstacles: list[BaseGeometry] | None = None,
        frame: Polygon | None = None,
    ) -> None:
        """Draw architectural section cut markers (A-A / B-B) along frozen section lines (P4-01)."""
        comp = input_data.dxf_composition
        if comp is None or not getattr(comp, "section_lines", None):
            return
        c.saveState()
        font_b = _pdf_font_name(bold=True)

        def draw_visible_cut(start: tuple[float, float], end: tuple[float, float]) -> None:
            # Keep the actual cut endpoints. Break only the printed stroke
            # where it would cross an overall dimension or a room caption.
            stroke: BaseGeometry = LineString((start, end))
            for obstacle in dimensions:
                # Include the leading around the bold overall measurements
                # and clearance for the end caps of the solid badge leaders.
                protected = obstacle.buffer(4.0, join_style=2)
                if stroke.intersects(protected):
                    stroke = stroke.difference(protected)
            for segment in getattr(stroke, "geoms", (stroke,)):
                if segment.geom_type == "LineString" and not segment.is_empty:
                    c.line(*segment.coords[0], *segment.coords[-1])

        for sec in comp.section_lines:
            sid = str(getattr(sec, "section_id", None) or (sec.get("section_id") if isinstance(sec, dict) else "A"))
            sx = getattr(sec, "start_x_mm", None) if not isinstance(sec, dict) else sec.get("start_x_mm")
            sy = getattr(sec, "start_y_mm", None) if not isinstance(sec, dict) else sec.get("start_y_mm")
            ex = getattr(sec, "end_x_mm", None) if not isinstance(sec, dict) else sec.get("end_x_mm")
            ey = getattr(sec, "end_y_mm", None) if not isinstance(sec, dict) else sec.get("end_y_mm")
            if sx is None or sy is None or ex is None or ey is None:
                continue
            x0 = origin_x + ((float(sx) - min_x_m * 1000.0) / scale) * mm
            y0 = origin_y + ((float(sy) - min_y_m * 1000.0) / scale) * mm
            x1 = origin_x + ((float(ex) - min_x_m * 1000.0) / scale) * mm
            y1 = origin_y + ((float(ey) - min_y_m * 1000.0) / scale) * mm
            radius = 2.6 * mm
            # Anchor section cut endpoints to the current floor's extent and strictly
            # inside the plan viewport frame so narrower upper-floor sheets never
            # project badges across empty margin into the right schedule panel.
            anchor_pad = 12.0 * mm
            clip_x0 = origin_x - anchor_pad
            clip_y0 = origin_y - anchor_pad
            clip_x1 = origin_x + paper_w + anchor_pad
            clip_y1 = origin_y + paper_h + anchor_pad
            if frame is not None:
                fx0, fy0, fx1, fy1 = frame.bounds
                inset = radius + 1.5 * mm
                if fx1 - fx0 > 2 * inset and fy1 - fy0 > 2 * inset:
                    clip_x0 = max(clip_x0, fx0 + inset)
                    clip_y0 = max(clip_y0, fy0 + inset)
                    clip_x1 = min(clip_x1, fx1 - inset)
                    clip_y1 = min(clip_y1, fy1 - inset)
            if clip_x1 > clip_x0 and clip_y1 > clip_y0:
                clipped = LineString([(x0, y0), (x1, y1)]).intersection(
                    box(clip_x0, clip_y0, clip_x1, clip_y1)
                )
                if clipped.is_empty or clipped.geom_type != "LineString" or clipped.length <= 1e-3:
                    continue
                (x0, y0), (x1, y1) = clipped.coords[0], clipped.coords[-1]
            c.setStrokeColor(ACCENT_NAVY)
            c.setLineWidth(0.65)
            c.setDash([6.0, 2.5, 1.5, 2.5])
            draw_visible_cut((x0, y0), (x1, y1))
            c.setDash()
            tag = sid.split("-")[0][:2].upper()
            view_text = sec.get("view_direction") if isinstance(sec, dict) else getattr(sec, "view_direction", "")
            look = section_view((x0, y0), (x1, y1), str(view_text or ""))
            for (mx, my), (other_x, other_y) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
                original = (mx, my)
                badge = box(mx - radius, my - radius, mx + radius, my + radius)
                length = math.dist(original, (other_x, other_y))
                needs_shift = (
                    any(obstacle.intersects(badge) for obstacle in dimensions)
                    or (frame is not None and not frame.covers(badge))
                )
                if length and needs_shift:
                    for distance in (3, 5, 7, 9, 11, 13, -3, -5, -7, -9, -11, -13):
                        candidate_x = original[0] + (original[0] - other_x) / length * distance * mm
                        candidate_y = original[1] + (original[1] - other_y) / length * distance * mm
                        candidate = box(candidate_x - radius, candidate_y - radius,
                                        candidate_x + radius, candidate_y + radius)
                        if (frame is None or frame.covers(candidate)) and not any(
                            obstacle.intersects(candidate) for obstacle in dimensions
                        ):
                            mx, my, badge = candidate_x, candidate_y, candidate
                            break
                    c.setStrokeColor(ACCENT_NAVY)
                    if (mx, my) != original:
                        draw_visible_cut(original, (mx, my))
                # The arrow behind the letter points the way the section is viewed.
                arrow = [(mx - look[1] * radius, my + look[0] * radius),
                         (mx + look[1] * radius, my - look[0] * radius),
                         (mx + look[0] * radius * 1.7, my + look[1] * radius * 1.7)]
                if label_obstacles is not None:
                    label_obstacles.append(badge.union(Polygon(arrow)))
                c.setFillColor(ACCENT_NAVY)
                path = c.beginPath()
                path.moveTo(*arrow[0])
                path.lineTo(*arrow[1])
                path.lineTo(*arrow[2])
                path.close()
                c.drawPath(path, fill=1, stroke=0)
                c.circle(mx, my, radius, fill=1, stroke=0)
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setFont(font_b, 10.5)
                c.drawCentredString(mx, my - 3.1, tag)
        c.restoreState()

    @staticmethod
    def _draw_floor_furniture(
        c: pdf_canvas.Canvas,
        rooms: Sequence[Any],
        origin_x: float,
        origin_y: float,
        scale: int,
        min_x_m: float,
        min_y_m: float,
        source_openings: Sequence[dict[str, Any]],
        *,
        source_walls: Sequence[dict[str, Any]] = (),
        furniture: Sequence[dict[str, Any]] | None = None,
    ) -> None:
        """Draw presentation furniture using the same source clearances as IFC."""
        hosts = {wall_key(wall.get("id")): wall for wall in source_walls}
        door_sweeps_m: list[Any] = []
        low_windows_m: list[Any] = []
        for op in source_openings if furniture is None else ():
            otype = str(op.get("opening_type") or "").lower()
            osub = str(op.get("opening_subtype") or "").lower()
            cx_mm = op.get("center_x_mm")
            cy_mm = op.get("center_y_mm")
            w_mm = op.get("width_mm")
            if cx_mm is None or cy_mm is None or w_mm is None:
                continue
            cx, cy = float(cx_mm) / 1000.0, float(cy_mm) / 1000.0
            width = float(w_mm) / 1000
            host = hosts.get(wall_key(op.get("host_wall_segment_id")))
            ux, uy = 1.0, 0.0
            wall_thickness_m = 0.0
            swing = source_door_swing(op)
            if host is not None:
                _, _, _, ux, uy = wall_geometry(host)
                start, end = opening_span(host, op)
                cx, cy = (coord / 1000 for coord in point_on_wall(host, (start + end) / 2))
                width = (end - start) / 1000
                wall_thickness_m = float(host.get("thickness_mm") or 0) / 1000
            sill = op.get("sill_height_mm")
            clearance = furniture_opening_clearance(
                otype, osub, (cx, cy), width, (ux, uy), *(swing if host is not None and swing else ("", "")),
                host_thickness_m=wall_thickness_m, sill_height_m=float(sill) / 1000 if sill is not None else None,
            )
            if clearance is not None:
                (low_windows_m if otype == "window" else door_sweeps_m).append(clearance)
            if otype == "door" and host is not None and width > 0:
                door_sweeps_m.append(opening_approach_zone((cx, cy), width, (ux, uy), wall_thickness_m))
        c.saveState()
        c.setStrokeColorRGB(0.55, 0.58, 0.62)
        c.setFillColorRGB(0.95, 0.96, 0.97)
        c.setLineWidth(0.32)
        outlines = [(item["x_m"], item["y_m"], item["width_m"], item["depth_m"], item["shape"])
                    for item in furniture or ()]
        for room in rooms:
            rid = str(getattr(room, "room_id", getattr(room, "id", "")))
            room_type = str(getattr(room, "room_type", ""))
            if furniture is not None and not any(token in room_type.lower() for token in ("parking", "garage", "car")):
                continue
            pieces = build_room_furniture_layout(
                room_id=rid,
                room_type=room_type,
                x_m=float(room.x),
                y_m=float(room.y),
                width_m=float(room.width),
                depth_m=float(room.length),
                door_sweeps_m=door_sweeps_m,
                low_window_clearances_m=low_windows_m,
            )
            outlines.extend((piece.x_m, piece.y_m, piece.width_m, piece.depth_m, piece.shape) for piece in pieces
                            if furniture is None or not piece.emit_in_3d)
        for x, y, width, depth, shape in outlines:
            px = origin_x + ((x - min_x_m) * 1000.0 / scale) * mm
            py = origin_y + ((y - min_y_m) * 1000.0 / scale) * mm
            pw = (width * 1000.0 / scale) * mm
            pd = (depth * 1000.0 / scale) * mm
            if pw < 0.4 or pd < 0.4:
                continue
            if shape == "circle":
                c.circle(px + pw / 2.0, py + pd / 2.0, min(pw, pd) / 2.0, fill=0, stroke=1)
            else:
                c.rect(px, py, pw, pd, fill=0, stroke=1)
        c.restoreState()

    @staticmethod
    def _room_dimensions(
        rooms: Sequence[Any],
        origin_x: float,
        origin_y: float,
        min_x_m: float,
        min_y_m: float,
        scale: int,
        obstacles: Sequence[BaseGeometry],
        frame: Polygon,
    ) -> list[_PlanLabel]:
        """Fit complete, full-size numbers parallel to the edges they measure."""
        font = _pdf_font_name()
        size = 10.0
        ascent, descent = getAscentDescent(font, size)
        baseline = (ascent + descent) / 2
        half_height = (ascent - descent) / 2 + ROOM_CAPTION_CLEARANCE_PT
        labels: list[_PlanLabel] = []
        occupied = list(obstacles)
        for room in rooms:
            width_mm, length_mm = float(room.width) * 1000, float(room.length) * 1000
            left = origin_x + (float(room.x) - min_x_m) * 1000 / scale * mm
            bottom = origin_y + (float(room.y) - min_y_m) * 1000 / scale * mm
            width, height = width_mm / scale * mm, length_mm / scale * mm
            for vertical, value, low, high, first in (
                (False, width_mm, left, left + width, bottom + height),
                (True, length_mm, bottom, bottom + height, left),
            ):
                text = f"{value:.0f} mm"
                half_length = stringWidth(text, font, size) / 2 + ROOM_CAPTION_CLEARANCE_PT
                midpoint = (low + high) / 2
                travel = max(0.0, (high - low) / 2 - half_length - 1.0)
                shifts = [0.0]
                for distance in range(4, math.ceil(travel) + 4, 4):
                    shifts.extend((min(distance, travel), -min(distance, travel)))
                # Stay on the measured top/left edge. A parallel opposite
                # edge could belong to a different room with the same span.
                anchor = (first, midpoint) if vertical else (midpoint, first)
                outward = -1 if vertical else 1
                index = STRtree(occupied)
                chosen = None
                for shift in shifts:
                    along = midpoint + shift
                    for gap in (4.5, 6.5, 9.0):
                        offset = outward * (half_height + gap)
                        for across in (first + offset, first - offset):
                            x, y = (across + baseline, along) if vertical else (along, across - baseline)
                            candidate = _PlanLabel(text, font, size, x, y, vertical)
                            footprint = candidate.footprint()
                            if frame.covers(footprint) and not index.query(footprint, predicate="intersects").size:
                                chosen = candidate
                                break
                        if chosen is not None:
                            break
                    if chosen is not None:
                        break
                if chosen is None:
                    # A narrow bay may have both edges occupied by swings.
                    # Keep the number in line with its own span in the margin.
                    fx0, fy0, fx1, fy1 = frame.bounds
                    hw, hh = (half_height, half_length) if vertical else (half_length, half_height)
                    lane = (box(fx0, midpoint - hh - travel - 0.1, fx1, midpoint + hh + travel + 0.1)
                            if vertical else
                            box(midpoint - hw - travel - 0.1, fy0, midpoint + hw + travel + 0.1, fy1))
                    position = None
                    if frame.covers(lane):
                        position = _caption_center(anchor, (-hw, -hh, hw, hh), lane, tuple(occupied), ())
                    if position is None:
                        position = _caption_center(anchor, (-hw, -hh, hw, hh), frame, tuple(occupied), ())
                    if position is None:
                        logger.warning("No clear floor-plan dimension lane for %s", text)
                        position = anchor
                    x, y = position
                    chosen = _PlanLabel(text, font, size, x + baseline if vertical else x,
                                        y if vertical else y - baseline, vertical)
                labels.append(replace(chosen, measured_edge=anchor))
                occupied.append(chosen.footprint())
        return labels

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

            if opening_type == "opening":
                c.saveState()
                c.setStrokeColorRGB(0.42, 0.47, 0.53)
                c.setDash(3.0, 2.0)
                c.line(*paper(first), *paper(second))
                c.restoreState()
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

    @staticmethod
    def _draw_opening_marks(
        c: pdf_canvas.Canvas, openings: Sequence[dict[str, Any]], walls: Sequence[dict[str, Any]],
        marks: dict[OpeningScheduleType, str], paper: Callable[[Point], Point],
        obstacles: list[BaseGeometry], frame: Polygon, size: float, text_obstacles: list[BaseGeometry],
    ) -> None:
        font = _pdf_font_name(bold=True)
        ascent, descent = getAscentDescent(font, size)
        half_height = (ascent - descent) / 2 + 2.0
        walls_by_id = {wall_key(wall.get("id")): wall for wall in walls}
        offsets = sorted(
            ((along, normal * sign) for along in (0, 6, -6, 13, -13, 20, -20, 27, -27, 34, -34, 48, -48)
             for normal in (*range(8, 31, 2), 36, 42, 50, 58, 68, 80, 100) for sign in (1, -1)),
            key=lambda offset: math.hypot(*offset),
        )
        for opening in openings:
            key = opening_schedule_type(opening)
            wall = walls_by_id.get(wall_key(opening.get("host_wall_segment_id")))
            if key is None or wall is None:
                continue
            start, end = opening_span(wall, opening)
            if end - start <= MIN_RENDERABLE_OPENING_SPAN_MM:
                continue
            mark = marks[key]
            half_width = c.stringWidth(mark, font, size) / 2 + 2.2
            anchor = paper(point_on_wall(wall, (start + end) / 2))
            _, _, _, ux, uy = wall_geometry(wall)
            placement = None
            occupied = STRtree(obstacles)
            protected = STRtree(text_obstacles)
            for along, normal in offsets:
                x = anchor[0] - normal * uy + along * ux
                y = anchor[1] + normal * ux + along * uy
                badge = box(x - half_width, y - half_height, x + half_width, y + half_height)
                if not frame.covers(badge) or occupied.query(badge.buffer(1.0), predicate="intersects").size:
                    continue
                # A clear badge alone is insufficient: the W/D leader can
                # still strike the intervening dimension or room name.
                leader = LineString((anchor, (x, y)))
                if not protected.query(leader, predicate="intersects").size:
                    placement = (x, y, badge)
                    break
            if placement is None:
                free_position = _caption_center(
                    anchor, (-half_width, -half_height, half_width, half_height), frame,
                    tuple(obstacles), (),
                )
                if free_position is None:
                    # In a saturated view, relax furniture and linework first.
                    # Keep the mark as well as the opening schedule entry.
                    free_position = _caption_center(
                        anchor, (-half_width, -half_height, half_width, half_height), frame,
                        tuple(text_obstacles), (),
                    )
                if free_position is None:
                    logger.warning("No clear floor-plan position for opening tag %s", mark)
                    free_position = anchor
                x, y = free_position
                placement = (x, y, box(x - half_width, y - half_height, x + half_width, y + half_height))
            x, y, badge = placement
            c.saveState()
            c.setLineWidth(0.45)
            c.setStrokeColor(ACCENT_NAVY)
            leader = LineString((anchor, (x, y)))
            visible: BaseGeometry = leader
            for index in protected.query(leader, predicate="intersects"):
                visible = visible.difference(text_obstacles[int(index)])
            for segment in getattr(visible, "geoms", (visible,)):
                if segment.geom_type == "LineString" and not segment.is_empty:
                    c.line(*segment.coords[0], *segment.coords[-1])
            c.setFillColorRGB(1, 1, 1)
            c.roundRect(x - half_width, y - half_height, 2 * half_width, 2 * half_height, 1.8, fill=1, stroke=1)
            c.setFont(font, size)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(x, y - (ascent + descent) / 2, mark)
            c.restoreState()
            text_obstacles.append(badge.buffer(1))
            obstacles.extend((text_obstacles[-1], visible))

    def _draw_source_stairs(
        self, c: pdf_canvas.Canvas, input_data: GeneratorInput, floor_number: int,
        paper: Callable[[Point], Point], scale: int,
        label_obstacles: list[BaseGeometry] | None = None,
    ) -> None:
        composition = input_data.dxf_composition
        if composition is None:
            return
        levels = {floor.floor_number: floor.level_z_mm for floor in composition.floors}
        for shaft in composition.stair_sources:
            lower, upper = shaft["bottom_floor_number"], shaft["top_floor_number"]
            if floor_number not in (lower, upper) or lower not in levels or upper not in levels:
                continue
            surfaces = validate_stair_surfaces(shaft, bottom_level_mm=levels[lower], top_level_mm=levels[upper])
            if surfaces is None:
                continue
            edges, travel, arrow, centre, _landing_id = stair_plan_projection(
                surfaces, upper=floor_number == upper, bottom_level_mm=levels[lower], drawing_scale=scale,
            )
            c.saveState()
            c.setStrokeColorRGB(0.19, 0.24, 0.28)
            c.setFillColorRGB(0.19, 0.24, 0.28)
            c.setLineWidth(0.18 * mm)
            for a, b, layer, _owners in edges:
                if layer == "A-STAIR-OVERHEAD":
                    c.setDash(0.8 * mm, 0.5 * mm)
                else:
                    c.setDash()
                c.line(*paper(a), *paper(b))
                if label_obstacles is not None:
                    label_obstacles.append(LineString((paper(a), paper(b))))
            c.setDash()
            c.setLineWidth(0.25 * mm)
            for a, b in [*zip(travel, travel[1:], strict=False), *arrow]:
                c.line(*paper(a), *paper(b))
            c.setFont(_pdf_font_name(bold=True), 3.0 * mm)
            x, y = paper(centre)
            c.drawCentredString(x, y, "DN" if floor_number == upper else "UP")
            c.restoreState()

    def _draw_overall_dimensions(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        paper_w: float,
        paper_h: float,
        width_mm: float,
        length_mm: float,
        label_obstacles: list[BaseGeometry] | None = None,
        *,
        offset_top: float = 8.0 * mm,
        offset_left: float = 8.0 * mm,
    ) -> None:
        """Draw explicit overall dimensions used by the cross-artifact oracle."""
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.4)
        if label_obstacles is not None:
            label_obstacles.extend((
                box(origin_x - 1, origin_y + paper_h + offset_top - 1,
                    origin_x + paper_w + 1, origin_y + paper_h + offset_top + 15),
                box(origin_x - offset_left - 13, origin_y - 1, origin_x - offset_left + 1, origin_y + paper_h + 1),
            ))
        c.line(
            origin_x,
            origin_y + paper_h + offset_top,
            origin_x + paper_w,
            origin_y + paper_h + offset_top,
        )
        c.line(
            origin_x - offset_left,
            origin_y,
            origin_x - offset_left,
            origin_y + paper_h,
        )
        font = _pdf_font_name(bold=True)
        _PlanLabel(f"{width_mm:.0f} mm", font, 11.0, origin_x + paper_w / 2.0,
                   origin_y + paper_h + offset_top + 4.0).draw(c)
        _PlanLabel(f"{length_mm:.0f} mm", font, 11.0, origin_x - offset_left - 4.0,
                   origin_y + paper_h / 2.0, vertical=True).draw(c)

    def _draw_north_arrow(self, c: pdf_canvas.Canvas, x: float, y: float, orientation: str,
                          *, site_boundary: DXFSiteBoundaryInput | None = None) -> None:
        from app.services.generators.drawing_orientation import (
            resolve_drawing_orientation,
        )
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
        draw_dated_issue_footer(c, page_w, SHEET_MARGIN_MM * mm, audit_tag)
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
            (f"โครงการ / Project: {short_ids(input_data.project_name or input_data.project_code or 'SCAFFOLD PROJECT')}", _pdf_font_name(), TITLE_BLOCK_FONT_SIZES_PT[1]),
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
        # Register the numerals to the actual bar. On small plots keep endpoint
        # labels only, so adjacent digits cannot touch at 1:500.
        baseline = bar_y - 5.2 * mm
        for tick in range(SCALE_BAR_SEGMENTS + 1):
            if tick not in (0, SCALE_BAR_SEGMENTS) and segment_w < 3.5 * mm:
                continue
            distance = tick * SCALE_BAR_MODEL_LENGTH_M / SCALE_BAR_SEGMENTS
            c.drawCentredString(bar_x + tick * segment_w, baseline, f"{distance:g}")
        c.drawString(bar_x + bar_w + 2 * mm, baseline, f"m   SCALE 1:{drawing_scale}")
