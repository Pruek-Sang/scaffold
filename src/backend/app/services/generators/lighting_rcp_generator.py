"""PDF Lighting RCP Generator (E3) with source-linked fixtures and controls."""

from __future__ import annotations

import heapq
import io
import logging
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.document_labels import short_ids
from app.services.generators.base import (
    BaseGenerator,
    DXFDeviceInput,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    PLAN_DRAWING_SCALES,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    choose_sheet_orientation,
    paper_size_pt,
    select_plan_drawing_scale,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    RoomBoundary,
    load_geometry,
)
from app.services.generators.ceiling_zone_sheets import ceiling_zones, draw_ceiling_zone_sheets, zone_totals
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
from app.services.generators.lamp_position_sheets import draw_lamp_position_sheets, lamp_positions
from app.services.generators.ceiling_finish_model import (
    ceiling_tags,
    exposure_label,
    finish_grid_segments,
    read_ceiling_finish,
    validate_ceiling_finishes,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    GO_ENG_SIDEBAR_WIDTH_MM,
    ACCENT_NAVY,
    BORDER_LIGHT,
    BORDER_SUBTLE,
    DRAFTING_INK,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SURFACE_CARD,
    SURFACE_ZEBRA,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_dated_issue_footer,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_view_title,
    short_audit_ref,
)

logger = logging.getLogger("scaffold.generators.lighting_rcp_pdf")

MM_PER_M = 1000.0
BODY_TEXT_MM = 2.5
ROOM_TEXT_MM = 3.5
PaperPoint = tuple[float, float]
PaperBounds = tuple[float, float, float, float]
PaperSegment = tuple[PaperPoint, PaperPoint]
# A leader starts inside its own symbol, which can stand against a wall.
SYMBOL_CLEAR_MM = 3.2
# The switch leader starts at the apex, not the centre of a lamp.
SWITCH_TIP_CLEAR_MM = 0.6
# A clear leader also stays this far from every wall and door line, so rounding cannot make them touch.
LEADER_GAP_MM = 0.4
# The tag of a stair symbol is looked for this near to it first.
STAIR_TAG_REACH_MM = 16.0
# An A3 plan at this scale or larger is issued before a larger sheet is tried.
A3_PLAN_SCALE_LIMIT = 75


class RCPLayoutCapacityError(ValueError):
    """Readable annotations need more paper space; source errors are separate."""


@dataclass(frozen=True)
class _RCPFloorView:
    floor_number: int | None
    geometry: GeometryData
    rooms: list[dict[str, Any]]
    devices: list[DXFDeviceInput]


@dataclass(frozen=True)
class _PlacedLabel:
    lines: tuple[str, ...]
    font: str
    size: float
    ascent: float
    step: float
    bounds: PaperBounds
    anchor: PaperPoint
    leader: tuple[PaperSegment, ...]
    crossings: int


@dataclass(frozen=True)
class _RoomCaption:
    lines: list[str]
    height_mm: float
    shows_finish: bool = False
    is_key: bool = False
    # Fine captions may stand anywhere in the room, not only near its middle.
    fine: bool = False


class _SheetCanvas(pdf_canvas.Canvas):
    """ReportLab sizes a page when it is closed. `next_page_size` waits until the open page is closed."""

    next_page_size: tuple[float, float] | None = None

    def showPage(self) -> None:
        super().showPage()
        if self.next_page_size is not None:
            self.setPageSize(self.next_page_size)
            self.next_page_size = None


def _room_ceiling_tag(
    room_id: str,
    material_ref: str,
    finish_tags: dict[str, str],
    spec: dict[str, Any] | None,
) -> str:
    """Return CF1-M for humid rooms when ceiling split pricing is active (REF29), else base tag."""
    base_tag = finish_tags[material_ref]
    if not spec or not (spec.get("comparable_pricing_version") or spec.get("ceiling_price_reference")):
        return base_tag
    for row in spec.get("preliminary_ceiling_parameter_register") or ():
        if isinstance(row, dict) and str(row.get("room_id")) == str(room_id):
            src = row.get("catalog_source")
            src = src if isinstance(src, dict) else {}
            if src.get("environment") == "interior_humid" or src.get("board") == "MoistBloc":
                return base_tag if base_tag.endswith("-M") else f"{base_tag}-M"
    return base_tag


def _draw_zone_sheets(
    c: _SheetCanvas, page_size: tuple[float, float], sheet_size: str, audit_tag: str, zones: list[dict[str, Any]],
    *, project_name: str | None, project_code: str | None, split_priced: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    """Draw the ceiling zones and return their page records and paper orientation.

    A lighting plan on portrait paper can leave the zones a smaller scale, where a narrow eave has no place
    for its number. The same paper is then turned if that names more zones. Other pages keep their size.
    """
    def draw(target: pdf_canvas.Canvas, size: tuple[float, float]) -> list[dict[str, Any]]:
        return draw_ceiling_zone_sheets(target, size, sheet_size, audit_tag, zones,
                                        project_name=project_name, project_code=project_code,
                                        split_priced=split_priced)

    def unnamed(size: tuple[float, float]) -> int:
        trial = draw(pdf_canvas.Canvas(io.BytesIO(), pagesize=size), size)
        return sum(len(page["unlabelled"]) for page in trial)

    size = page_size
    if missing := unnamed(page_size):
        turned = (page_size[1], page_size[0])
        try:
            if unnamed(turned) < missing:
                size = turned
        except ValueError:
            pass  # The schedules do not fit the turned sheet.
    c.next_page_size = size
    pages = draw(c, size)
    c.next_page_size = page_size
    return pages, "portrait" if size[1] > size[0] else "landscape"


def _short_room_caption(room_name: str) -> str:
    words = room_name.split()
    if words and words[0].casefold() == "bathroom":
        return " ".join(["Bath", *words[1:]])
    if len(words) == 3 and words[0].casefold() == "hallway" and words[1].casefold() == "floor":
        return f"Hall {words[2]}"
    if len(words) > 1 and words[-1].casefold() == "room":
        return " ".join(words[:-1])
    return room_name


def _room_captions(
    room_name: str, finish_label: str | None, room_key: str, room_text_mm: float, tag_text_mm: float,
) -> list[_RoomCaption]:
    """Keep the full printed identity when doors or symbols interrupt a wide room."""
    captions = []
    if finish_label:
        captions.append(_RoomCaption([room_name, finish_label], room_text_mm, shows_finish=True))

    font = _font(bold=True)
    for name in dict.fromkeys((room_name, _short_room_caption(room_name))):
        words = name.split()
        # The room can be wider than the usable gap. A width-based line wrap alone misses it.
        # Keep "Floor 1" together when a break before it is possible.
        last_break = len(words) - 1
        if len(words) > 2 and words[-1].isdigit():
            last_break -= 1
        pairs = [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, last_break + 1)]
        stacked = min(pairs, key=lambda pair: max(pdfmetrics.stringWidth(s, font, 1) for s in pair),
                      default=None)
        for height in dict.fromkeys((room_text_mm, (room_text_mm + tag_text_mm) / 2, tag_text_mm)):
            if height in (room_text_mm, tag_text_mm):
                captions.append(_RoomCaption([name], height))
            captions.append(_RoomCaption([name], height, fine=True))
            if stacked:
                captions.append(_RoomCaption(stacked, height, fine=True))

    # Prefer a full-height caption (even a short one) to shrinking the room name to tag size.
    captions.sort(key=lambda caption: -caption.height_mm)
    # Tight rooms use a key matched to a full name in the register, never a leader through a wall.
    for height in dict.fromkeys((room_text_mm, tag_text_mm)):
        captions.append(_RoomCaption([room_key], height, is_key=True, fine=True))
    return captions


def _same_boundary(first: list[RoomBoundary], second: list[RoomBoundary]) -> bool:
    a = [(vertex.x_m, vertex.y_m) for vertex in first]
    b = [(vertex.x_m, vertex.y_m) for vertex in second]
    if len(a) > 1 and a[0] == a[-1]:
        a.pop()
    if len(b) > 1 and b[0] == b[-1]:
        b.pop()
    if len(a) != len(b):
        return False
    # Cyclic order/winding are presentation choices; coordinate drift is not.
    return any(all(math.dist(point, candidate[(index + offset) % len(b)]) <= .001
                   for index, point in enumerate(a))
               for candidate in (b, list(reversed(b))) for offset in range(len(b)))


def _rcp_floor_views(input_data: GeneratorInput, geo: GeometryData,
                     devices: list[DXFDeviceInput]) -> list[_RCPFloorView]:
    composition = input_data.dxf_composition
    boundaries = _group_vertices_by_room(geo.room_boundary_vertices)
    rooms = {str(room["id"]): dict(room) for room in input_data.rooms if room.get("id")}
    room_floors: dict[str, int | None] = {}
    floor_numbers: set[int] = set()
    if composition is not None and composition.floors:
        if (composition.floor_count != len(composition.floors)
                or len({floor.floor_number for floor in composition.floors}) != len(composition.floors)
                or len({floor.floor_id for floor in composition.floors}) != len(composition.floors)):
            raise ValueError("RCP_FLOOR_INVENTORY_CONFLICT")
        for floor in composition.floors:
            floor_numbers.add(floor.floor_number)
            if not floor.rooms:
                raise ValueError("RCP_FLOOR_ROOM_NEEDS_DATA")
            for room in floor.rooms:
                room_id = str(room.get("id") or "")
                if not room_id or room_id in room_floors:
                    raise ValueError("RCP_ROOM_FLOOR_CONFLICT")
                source_room = rooms.get(room_id, room)
                if (source_room.get("floor_number") is not None
                        and int(source_room["floor_number"]) != floor.floor_number):
                    raise ValueError("RCP_ROOM_FLOOR_CONFLICT")
                if (source_room.get("floor_id")
                        and str(source_room["floor_id"]) != str(floor.floor_id)):
                    raise ValueError("RCP_ROOM_FLOOR_CONFLICT")
                if (room.get("name") and source_room.get("name")
                        and str(room["name"]) != str(source_room["name"])):
                    raise ValueError("RCP_ROOM_NAME_CONFLICT")
                if ("ceiling_finish" in source_room
                        and source_room["ceiling_finish"] != room.get("ceiling_finish")):
                    raise ValueError(f"RCP_ROOM_FINISH_CONFLICT: room={room_id}")
                rooms[room_id] = {**room, **source_room}
                room_floors[room_id] = floor.floor_number
                raw = room.get("boundary_vertices") or []
                projected = [RoomBoundary(float(x) / MM_PER_M, float(y) / MM_PER_M, index, room_id)
                             for index, (x, y) in enumerate(raw)]
                existing = boundaries.get(room_id, [])
                if projected and existing and not _same_boundary(projected, existing):
                    raise ValueError("RCP_ROOM_GEOMETRY_CONFLICT")
                boundaries[room_id] = projected or existing
        if set(rooms) - set(room_floors) or set(boundaries) - set(room_floors):
            raise ValueError("RCP_ROOM_FLOOR_NEEDS_DATA")
    else:
        floor_by_id = {str(row["id"]): int(row["floor_number"])
                       for row in input_data.spec_json.get("floors", [])
                       if row.get("id") and row.get("floor_number") is not None}
        floor_numbers = {floor.floor_number for floor in geo.floors} | set(floor_by_id.values())
        floor_numbers.update(int(room["floor_number"]) for room in rooms.values()
                             if room.get("floor_number") is not None)
        floor_count = composition.floor_count if composition is not None else len(floor_numbers)
        if not floor_numbers and floor_count == 1:
            floor_numbers = {device.floor_number for device in devices if device.floor_number is not None} or {1}
        for room_id in boundaries:
            room = rooms.get(room_id, {})
            number = room.get("floor_number")
            floor_id = str(room.get("floor_id") or "")
            if floor_id and floor_by_id:
                if floor_id not in floor_by_id:
                    raise ValueError("RCP_ROOM_FLOOR_NEEDS_DATA")
                if number is not None and int(number) != floor_by_id[floor_id]:
                    raise ValueError("RCP_ROOM_FLOOR_CONFLICT")
                number = floor_by_id[floor_id]
            if number is None:
                if len(floor_numbers) > 1 or floor_count > 1:
                    raise ValueError("RCP_ROOM_FLOOR_NEEDS_DATA")
                number = next(iter(floor_numbers), None)
            room_floors[room_id] = int(number) if number is not None else None
        if floor_count > 1 and floor_count != len({value for value in room_floors.values() if value is not None}):
            raise ValueError("RCP_FLOOR_INVENTORY_NEEDS_DATA")
        if set(rooms) - set(boundaries):
            raise ValueError("RCP_ROOM_GEOMETRY_NEEDS_DATA")

    for vertices in boundaries.values():
        if len(vertices) < 3 or not all(math.isfinite(vertex.x_m) and math.isfinite(vertex.y_m) for vertex in vertices):
            raise ValueError("RCP_ROOM_GEOMETRY_NEEDS_DATA")
    device_by_id = {str(device.id): device for device in devices}
    if len(device_by_id) != len(devices):
        raise ValueError("RCP_DEVICE_ID_CONFLICT")
    stair_device_floors: dict[str, int] = {}
    if any(device.properties.get("stair_shaft_id") for device in devices):
        from app.services.generators.dxf_architectural_views import _rcp_devices_for_floor

        if composition is None:
            raise ValueError("RCP_STAIR_SOURCE_NEEDS_DATA")
        for floor in composition.floors:
            polygons = [(str(room["id"]), str(room.get("name", "")),
                         [(vertex.x_m * MM_PER_M, vertex.y_m * MM_PER_M)
                          for vertex in boundaries[str(room["id"])]]) for room in floor.rooms]
            for device in _rcp_devices_for_floor(floor, devices, polygons, composition.stair_sources):
                if device.properties.get("stair_shaft_id"):
                    stair_device_floors[str(device.id)] = floor.floor_number
    for device in devices:
        if device.properties.get("stair_shaft_id"):
            if str(device.id) not in stair_device_floors:
                raise ValueError("RCP_STAIR_FLOOR_NEEDS_DATA")
            continue
        room_id = str(device.room_id or "")
        if room_id not in room_floors:
            raise ValueError("RCP_DEVICE_ROOM_NEEDS_DATA")
        number = room_floors[room_id]
        if device.floor_number is not None and device.floor_number != number:
            raise ValueError("RCP_DEVICE_FLOOR_CONFLICT")
        if _is_switch(device):
            for controlled_id in device.properties.get("controlled_device_ids", []):
                target = device_by_id.get(str(controlled_id))
                if target is None or not _is_light(target):
                    raise ValueError("RCP_CONTROL_DEVICE_NEEDS_DATA")
                if room_floors.get(str(target.room_id or "")) != number:
                    raise ValueError("RCP_CONTROL_FLOOR_NEEDS_DETAIL")

    def room_order(room_id: str) -> tuple[float, float, float, str, str]:
        vertices = boundaries[room_id]
        left, right = min(v.x_m for v in vertices), max(v.x_m for v in vertices)
        bottom, top = min(v.y_m for v in vertices), max(v.y_m for v in vertices)
        return (min(right - left, top - bottom), bottom, left,
                str(rooms.get(room_id, {}).get("name") or ""), room_id)

    # Fresh Run IDs can differ with identical plans. Allocate tight rooms
    # first and use drawing coordinates and printed names to break ties.
    ordered_rooms = sorted(room_floors, key=room_order)
    return [_RCPFloorView(
        number,
        replace(geo, room_boundary_vertices=[vertex for room_id in ordered_rooms
                                            if room_floors[room_id] == number for vertex in boundaries[room_id]]),
        [rooms.get(room_id, {"id": room_id}) for room_id in ordered_rooms if room_floors[room_id] == number],
        sorted((device for device in devices
                if (stair_device_floors[str(device.id)] if str(device.id) in stair_device_floors
                    else room_floors[str(device.room_id)]) == number),
               key=lambda device: (device.y_mm, device.x_mm, device.label or "", str(device.id))),
    ) for number in sorted(set(room_floors.values()), key=lambda value: (value is None, value or 0))]


def _paper_font_size(font: str, height_mm: float) -> float:
    cap_height = getattr(pdfmetrics.getFont(font).face, "capHeight", None)
    if cap_height is None or cap_height <= 0:
        raise ValueError("RCP font has no measurable capital height")
    return height_mm * float(mm) * 1000.0 / float(cap_height)


def _overlaps(first: PaperBounds, second: PaperBounds, clearance: float = 0) -> bool:
    return not (first[2] + clearance <= second[0] or second[2] + clearance <= first[0]
                or first[3] + clearance <= second[1] or second[3] + clearance <= first[1])


def _segment_crosses_bounds(segment: PaperSegment, bounds: PaperBounds) -> bool:
    # Slab clipping tests the actual segment, not its potentially large envelope.
    start, end = segment
    # Reject disjoint boxes before the slab test on dense control paths.
    x0, y0 = start
    x1, y1 = end
    if ((x0 < bounds[0] and x1 < bounds[0]) or (x0 > bounds[2] and x1 > bounds[2])
            or (y0 < bounds[1] and y1 < bounds[1]) or (y0 > bounds[3] and y1 > bounds[3])):
        return False
    lower, upper = 0.0, 1.0
    for axis in range(2):
        delta = end[axis] - start[axis]
        if abs(delta) < 1e-12:
            if not bounds[axis] <= start[axis] <= bounds[axis + 2]:
                return False
            continue
        entry, leave = sorted(((bounds[axis] - start[axis]) / delta,
                               (bounds[axis + 2] - start[axis]) / delta))
        lower, upper = max(lower, entry), min(upper, leave)
        if lower > upper:
            return False
    return True


def _segments_share_length(first: PaperSegment, second: PaperSegment) -> bool:
    a, b = first
    c, d = second
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length <= 1e-9:
        return False
    if any(abs(dx * (point[1] - a[1]) - dy * (point[0] - a[0])) / length > 1e-7
           for point in (c, d)):
        return False
    low, high = sorted(((point[0] - a[0]) * dx / length + (point[1] - a[1]) * dy / length
                        for point in (c, d)))
    return min(length, high) - max(0.0, low) > 1e-7


def _segments_meet(first: PaperSegment, second: PaperSegment) -> bool:
    """Crossing, touching and running along each other all count."""
    for axis in (0, 1):
        if (max(first[0][axis], first[1][axis]) < min(second[0][axis], second[1][axis])
                or max(second[0][axis], second[1][axis]) < min(first[0][axis], first[1][axis])):
            return False

    def side(line: PaperSegment, point: PaperPoint) -> float:
        (x0, y0), (x1, y1) = line
        return (x1 - x0) * (point[1] - y0) - (y1 - y0) * (point[0] - x0)

    return (side(first, second[0]) * side(first, second[1]) <= 0
            and side(second, first[0]) * side(second, first[1]) <= 0)


def _leader_crossings(route: Sequence[PaperSegment], barriers: Sequence[PaperSegment],
                      clear: float = 0.0) -> int:
    """Count the walls and door lines that a leader meets after its first `clear` points."""
    count, walked = 0, 0.0
    for start, end in route:
        length = math.dist(start, end)
        if walked + length <= clear:
            walked += length
            continue
        if walked < clear:
            share = (clear - walked) / length
            start = (start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share)
        walked += length
        count += sum(_segments_meet((start, end), barrier) for barrier in barriers)
    return count


def _point_segment_distance(point: PaperPoint, segment: PaperSegment) -> float:
    (x0, y0), (x1, y1) = segment
    dx, dy = x1 - x0, y1 - y0
    square = dx * dx + dy * dy
    share = min(1.0, max(0.0, ((point[0] - x0) * dx + (point[1] - y0) * dy) / square)) if square else 0.0
    return math.hypot(point[0] - x0 - share * dx, point[1] - y0 - share * dy)


def _keep_lamp_clear(c: pdf_canvas.Canvas, centre: PaperPoint, page_size: PaperPoint) -> None:
    """Knock out a 6 mm lamp and a small gap from the current stroke or fill only."""
    mask = c.beginPath()
    mask.rect(0, 0, *page_size)
    mask.circle(*centre, SYMBOL_CLEAR_MM * mm)
    c.clipPath(mask, fill=0, stroke=0, fillMode=0)


def _draw_switch_symbol(
    c: pdf_canvas.Canvas, apex: PaperPoint, lamps: Sequence[PaperPoint], page_size: PaperPoint,
) -> None:
    """Separate a switch base from an adjacent lamp, keeping the source apex and leader."""
    x, y = apex
    base = ((x - 2 * mm, y - 3 * mm), (x + 2 * mm, y - 3 * mm))
    c.saveState()
    for lamp in lamps:
        # Only trim the edge facing a nearby lamp. Never mask the switch itself.
        if (lamp[1] < base[0][1] and _point_segment_distance(lamp, base) < SYMBOL_CLEAR_MM * mm
                and math.dist(lamp, (x, y - 1.5 * mm)) > SYMBOL_CLEAR_MM * mm):
            _keep_lamp_clear(c, lamp, page_size)
    symbol = c.beginPath()
    symbol.moveTo(x, y)
    symbol.lineTo(*base[0])
    symbol.lineTo(*base[1])
    symbol.close()
    c.drawPath(symbol, fill=1, stroke=1)
    c.restoreState()


def _draw_control_path(
    c: pdf_canvas.Canvas, points: Sequence[PaperPoint], other_lamps: Sequence[PaperPoint], page_size: PaperPoint,
    leaders: Sequence[PaperSegment] = (),
) -> None:
    """Preserve the stored curve and its endpoint. Leave a gap at unrelated lamps on paper."""
    path = c.beginPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    c.saveState()
    for lamp in other_lamps:
        if any(_point_segment_distance(lamp, segment) < SYMBOL_CLEAR_MM * mm
               for segment in zip(points, points[1:])):
            _keep_lamp_clear(c, lamp, page_size)
    # A tight hall can force the control curve across a solid tag leader.
    # Lift only the dashed ink there, keeping both device connections and
    # the dash phase of the source curve intact.
    for start, end in leaders:
        length = math.dist(start, end)
        if not length or not any(_segments_meet((start, end), segment)
                                 for segment in zip(points, points[1:])):
            continue
        dx, dy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
        gap = 0.55 * mm
        # Preserve the common origin of a leader and its own control.
        inset = SYMBOL_CLEAR_MM * mm if start in (points[0], points[-1]) else 0.0
        if length <= inset:
            continue
        x, y = start[0] + inset * dx, start[1] + inset * dy
        nx, ny = -dy * gap, dx * gap
        mask = c.beginPath()
        mask.rect(0, 0, *page_size)
        mask.moveTo(x + nx, y + ny)
        mask.lineTo(end[0] + nx, end[1] + ny)
        mask.lineTo(end[0] - nx, end[1] - ny)
        mask.lineTo(x - nx, y - ny)
        mask.close()
        c.clipPath(mask, fill=0, stroke=0, fillMode=0)
    c.setStrokeColorRGB(0.28, 0.28, 0.28)
    c.setLineWidth(0.55)
    c.setDash(2.4, 1.6)
    c.drawPath(path)
    c.restoreState()


def _leader_is_clear(route: Sequence[PaperSegment], barriers: Sequence[PaperSegment], clear: float = 0.0) -> bool:
    """Tell whether a leader keeps its gap to every wall and door line after its first `clear` points."""
    walked = 0.0
    for start, end in route:
        length = math.dist(start, end)
        if walked + length <= clear:
            walked += length
            continue
        if walked < clear:
            share = (clear - walked) / length
            start = (start[0] + (end[0] - start[0]) * share, start[1] + (end[1] - start[1]) * share)
        walked += length
        for barrier in barriers:
            if _segments_meet((start, end), barrier) or min(
                _point_segment_distance(start, barrier), _point_segment_distance(end, barrier),
                _point_segment_distance(barrier[0], (start, end)), _point_segment_distance(barrier[1], (start, end)),
            ) < LEADER_GAP_MM * mm:
                return False
    return True


class _LeaderGrid:
    """Right-angle leader routes from one symbol around walls, door swings and other labels.

    The grid has a 1 mm pitch and starts at the symbol. Short routes with few bends win.
    """

    STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
    BEND_COST = 8
    # Running along a control curve or another leader is possible, but reads badly.
    SHARED_COST = 3
    LONGEST = 70

    def __init__(self, anchor: PaperPoint, area: PaperBounds, boxes: Sequence[PaperBounds],
                 segments: Sequence[PaperSegment], barriers: Sequence[PaperSegment], clear: float) -> None:
        self.anchor, self.boxes, self.segments, self.barriers = anchor, boxes, segments, barriers
        self.clear = clear
        x, y = anchor
        self.limits = (math.ceil((area[0] - x) / mm), math.ceil((area[1] - y) / mm),
                       math.floor((area[2] - x) / mm), math.floor((area[3] - y) / mm))
        boxed = {cell for box in boxes for cell in self._cells(box, 1.0)}
        blocked = boxed | {cell for barrier in barriers for cell in self._cells_near(barrier)}
        shared = {cell for segment in segments for cell in self._cells_near(segment)}
        self.previous: dict[tuple[tuple[int, int], tuple[int, int]], Any] = {}
        # Cheapest arrival at each cell: cost and direction.
        self.reached: dict[tuple[int, int], tuple[int, tuple[int, int]]] = {}
        first = math.ceil(clear / mm)
        queue: list[tuple[int, tuple[int, int], tuple[int, int], Any]] = [
            (first, (dx * first, dy * first), (dx, dy), None) for dx, dy in self.STEPS
            # The leader leaves its symbol in a straight line. Only other labels can block it there.
            if not any((dx * step, dy * step) in boxed for step in range(1, first))]
        heapq.heapify(queue)
        while queue:
            cost, cell, direction, origin = heapq.heappop(queue)
            if ((cell, direction) in self.previous or cell in blocked or cost > self.LONGEST
                    or not self.limits[0] <= cell[0] <= self.limits[2]
                    or not self.limits[1] <= cell[1] <= self.limits[3]):
                continue
            self.previous[cell, direction] = origin
            self.reached.setdefault(cell, (cost, direction))
            for step in self.STEPS:
                if step == (-direction[0], -direction[1]):
                    continue
                target = (cell[0] + step[0], cell[1] + step[1])
                extra = (self.BEND_COST if step != direction else 0) + (self.SHARED_COST if target in shared else 0)
                heapq.heappush(queue, (cost + 1 + extra, target, step, (cell, direction)))

    def _cells(self, box: PaperBounds, margin_mm: float) -> list[tuple[int, int]]:
        x, y = self.anchor
        left, bottom, right, top = self.limits
        return [(i, j)
                for i in range(max(left, math.ceil((box[0] - x) / mm - margin_mm)),
                               min(right, math.floor((box[2] - x) / mm + margin_mm)) + 1)
                for j in range(max(bottom, math.ceil((box[1] - y) / mm - margin_mm)),
                               min(top, math.floor((box[3] - y) / mm + margin_mm)) + 1)]

    def _cells_near(self, segment: PaperSegment, reach_mm: float = 0.6) -> list[tuple[int, int]]:
        # Two neighbouring cells are 1 mm apart, so a line between them is near at least one.
        (x0, y0), (x1, y1) = segment
        area = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        return [cell for cell in self._cells(area, reach_mm)
                if _point_segment_distance(self._point(cell), segment) <= reach_mm * mm]

    def _point(self, cell: tuple[int, int]) -> PaperPoint:
        return self.anchor[0] + cell[0] * mm, self.anchor[1] + cell[1] * mm

    def route(self, bounds: PaperBounds) -> list[PaperSegment] | None:
        """Return a leader that ends 1 to 2 mm beside the label, or None."""
        near = (bounds[0] - 0.95 * mm, bounds[1] - 0.95 * mm, bounds[2] + 0.95 * mm, bounds[3] + 0.95 * mm)
        ends = []
        for cell in self._cells(bounds, 2.0):
            x, y = self._point(cell)
            if (cell in self.reached and not (near[0] < x < near[2] and near[1] < y < near[3])
                    and (bounds[0] <= x <= bounds[2] or bounds[1] <= y <= bounds[3])):
                ends.append((self.reached[cell][0], cell))
        inner = (bounds[0] - 0.5 * mm, bounds[1] - 0.5 * mm, bounds[2] + 0.5 * mm, bounds[3] + 0.5 * mm)
        for _, cell in sorted(ends)[:6]:
            state: Any = (cell, self.reached[cell][1])
            corners = [cell]
            while (origin := self.previous[state]) is not None:
                if origin[1] != state[1]:
                    corners.append(origin[0])
                state = origin
            points = [self.anchor, *(self._point(corner) for corner in reversed(corners))]
            leader = [(start, end) for start, end in zip(points, points[1:]) if start != end]
            if (any(_segment_crosses_bounds(segment, inner) for segment in leader)
                    or any(_segment_crosses_bounds(segment, (box[0] - mm, box[1] - mm, box[2] + mm, box[3] + mm))
                           for segment in leader for box in self.boxes)
                    or any(_segments_share_length(segment, other) for segment in leader for other in self.segments)
                    or not _leader_is_clear(leader, self.barriers, self.clear)):
                continue
            return leader
        return None


def _room_leader_anchor(
    center: PaperPoint, outline: list[PaperPoint], occupied: list[PaperBounds],
) -> PaperPoint:
    """Choose an interior target for an external room caption, never a device."""
    from shapely.geometry import Point, Polygon, box
    from shapely.ops import unary_union

    room = Polygon(outline)
    if not room.is_valid or room.is_empty:
        raise RCPLayoutCapacityError("Invalid room outline for RCP callout")
    # A room has no target symbol. Unlike a fixture leader, its dot must
    # clear all occupied boxes, including ones containing the centroid.
    pad = (1.0 + 0.35) * mm  # leader clearance plus the target dot radius
    safe = room.buffer(-pad)
    if occupied:
        safe = safe.difference(unary_union([
            box(left - pad, bottom - pad, right + pad, top + pad)
            for left, bottom, right, top in occupied
        ]))
    if safe.is_empty or safe.area <= 0:
        raise RCPLayoutCapacityError("RCP room has no clear interior callout target")
    if safe.contains(Point(center)):
        return center
    target = safe.representative_point()
    return float(target.x), float(target.y)


def _room_note_anchor(
    center: PaperPoint, outline: list[PaperPoint], occupied: list[PaperBounds],
) -> PaperPoint:
    """Choose the target of a note about the whole room. A full room keeps an interior point."""
    for taken in (occupied, []):
        try:
            return _room_leader_anchor(center, outline, taken)
        except RCPLayoutCapacityError:
            continue
    return center


def _label_leader(anchor: PaperPoint, bounds: PaperBounds,
                  occupied: list[PaperBounds],
                  existing_segments: list[PaperSegment] | None = None,
                  barriers: Sequence[PaperSegment] = (), clear: float = 0.0) -> list[PaperSegment] | None:
    x, y = anchor
    if x < bounds[0]:
        landing = (bounds[0] - mm, min(max(y, bounds[1]), bounds[3]))
    elif x > bounds[2]:
        landing = (bounds[2] + mm, min(max(y, bounds[1]), bounds[3]))
    elif y < bounds[1]:
        landing = (x, bounds[1] - mm)
    else:
        landing = (x, bounds[3] + mm)
    # The source symbol is the leader target, not a routing obstacle.
    obstacles = [box for box in occupied
                 if not (box[0] <= x <= box[2] and box[1] <= y <= box[3])]
    # Retain orthogonal leaders where possible. A direct leader can clear
    # both blocked elbows in a narrow hall without crossing another label.
    best: tuple[tuple[float, int], list[PaperSegment]] | None = None
    for vertices in (
        (anchor, (landing[0], y), landing),
        (anchor, (x, landing[1]), landing),
        (anchor, landing),
    ):
        route = [(start, end) for start, end in zip(vertices, vertices[1:])
                 if start != end]
        if any(_segments_share_length(segment, previous)
               for segment in route for previous in existing_segments or []):
            continue
        if not any(_segment_crosses_bounds(segment, (box[0] - mm, box[1] - mm,
                                                     box[2] + mm, box[3] + mm))
                   for segment in route for box in obstacles):
            # A door or wall always takes priority over a dashed control curve.
            # Ignore the shared start of a control and its own device leader.
            barrier_cost = (0.0 if _leader_is_clear(route, barriers, clear)
                            else _leader_crossings(route, barriers, clear) or 0.5)
            rank = barrier_cost, _leader_crossings(route, existing_segments or (), clear)
            if rank == (0, 0):
                return route
            if best is None or rank < best[0]:
                best = rank, route
    return best[1] if best else None


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _group_vertices_by_room(
    vertices: list[RoomBoundary],
) -> dict[str, list[RoomBoundary]]:
    """Group boundary vertices by room_id."""
    groups: dict[str, list[RoomBoundary]] = {}
    for v in vertices:
        rid = getattr(v, "room_id", "default")
        if rid not in groups:
            groups[rid] = []
        groups[rid].append(v)
    # Sort each group by vertex_order
    for rid in groups:
        groups[rid].sort(key=lambda x: x.vertex_order)
    return groups


def _is_light(device: DXFDeviceInput) -> bool:
    return lighting_plan_device_kind(device.device_type) == "lighting_fixture"


def _is_switch(device: DXFDeviceInput) -> bool:
    return lighting_plan_device_kind(device.device_type) == "switch"


def _tagged_lights(devices: list[DXFDeviceInput]) -> list[DXFDeviceInput]:
    """Lamp order of one floor. The position in this list is the L tag on every E3 sheet."""
    return sorted(filter(_is_light, devices), key=lambda d: (round(d.x_mm, 2), round(d.y_mm, 2), d.label or ""))


def _device_source_status(devices: list[DXFDeviceInput]) -> str:
    statuses = {(device.source_status or "needs_data").casefold() for device in devices}
    if not statuses or "needs_data" in statuses:
        return "needs_data"
    if statuses <= {"verified", "engineer_verified"}:
        return "verified"
    if statuses <= {
        "verified",
        "engineer_verified",
        "preliminary",
        "derived_preliminary",
        "profile_default",
        "calculated",
        "user_provided",
    }:
        return "preliminary"
    return "needs_data"


def _rcp_sheet_candidates(input_data: GeneratorInput) -> tuple[tuple[str, str], ...]:
    """Choose portrait-first candidates for narrow/deep plans and landscape-first otherwise."""
    xs: list[float] = []
    ys: list[float] = []
    if input_data.dxf_composition and input_data.dxf_composition.floors:
        for floor in input_data.dxf_composition.floors:
            for room in floor.rooms:
                for pt in room.get("boundary_vertices") or []:
                    if isinstance(pt, dict):
                        if "x_mm" in pt and "y_mm" in pt:
                            xs.append(float(pt["x_mm"]))
                            ys.append(float(pt["y_mm"]))
                        elif "x_m" in pt and "y_m" in pt:
                            xs.append(float(pt["x_m"]) * MM_PER_M)
                            ys.append(float(pt["y_m"]) * MM_PER_M)
                    elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                        vx, vy = float(pt[0]), float(pt[1])
                        if abs(vx) <= 200.0 and abs(vy) <= 200.0:
                            vx, vy = vx * MM_PER_M, vy * MM_PER_M
                        xs.append(vx)
                        ys.append(vy)
    if not xs:
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        xs = [v.x_m * MM_PER_M for v in geo.room_boundary_vertices]
        ys = [v.y_m * MM_PER_M for v in geo.room_boundary_vertices]
    orient = choose_sheet_orientation(max(xs) - min(xs), max(ys) - min(ys)) if xs and ys else "landscape"
    if orient == "portrait":
        return (
            ("A3", "portrait"),
            ("A2", "portrait"),
            ("A2", "landscape"),
            ("A1", "portrait"),
            ("A1", "landscape"),
            ("A0", "landscape"),
        )
    return (
        ("A3", "landscape"),
        ("A3", "portrait"),
        ("A2", "landscape"),
        ("A2", "portrait"),
        ("A1", "landscape"),
        ("A0", "landscape"),
    )


def _sheet_name_from_page_size(page_size: tuple[float, float]) -> tuple[str, str]:
    short_mm = min(page_size[0], page_size[1]) / mm
    orient = "portrait" if page_size[1] > page_size[0] else "landscape"
    if short_mm <= 310.0:
        return "A3", orient
    if short_mm <= 435.0:
        return "A2", orient
    if short_mm <= 610.0:
        return "A1", orient
    return "A0", orient


class LightingRCPGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing reflected ceiling plan with lighting fixtures."""

    def document_code(self) -> str:
        return "E3"

    def document_name(self) -> str:
        return "Lighting RCP (Reflected Ceiling Plan)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        from app.services.generators.floor_plan_pdf_generator import compile_plan_furniture

        furniture_by_floor = compile_plan_furniture(input_data)
        failures: list[str] = []
        portrait_a3: GeneratorResult | None = None
        for sheet_size, orientation in _rcp_sheet_candidates(input_data):
            try:
                result = await self._generate_on_sheet(
                    input_data, sheet_size, paper_size_pt(sheet_size, orientation),
                    furniture_by_floor=furniture_by_floor,
                )
            except RCPLayoutCapacityError as error:
                failures.append(f"{sheet_size}-{orientation}: {error}")
                if portrait_a3 is not None:
                    return portrait_a3
                continue
            # Say why a smaller sheet was not used.
            result.metadata["skipped_sheets"] = failures
            scales = [row["drawing_scale"] for row in result.metadata["pages"] if row["drawing_scale"] is not None]
            if (sheet_size, orientation) == ("A3", "portrait") and max(scales, default=50) > A3_PLAN_SCALE_LIMIT:
                portrait_a3 = result
                continue
            if portrait_a3 is not None and max(scales, default=50) > 50:
                return portrait_a3
            return result
        raise RCPLayoutCapacityError("RCP needs partitioned detail sheets; " + " | ".join(failures))

    async def _generate_on_sheet(
        self, input_data: GeneratorInput, sheet_size: str, page_size: tuple[float, float],
        *, furniture_by_floor: dict[int, list[dict[str, Any]]] | None = None,
    ) -> GeneratorResult:
        # Fail closed immediately if the active PDF font lacks measurable cap height.
        _paper_font_size(_font(bold=True), ROOM_TEXT_MM)
        _paper_font_size(_font(), BODY_TEXT_MM)
        sheet_orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
        buf = io.BytesIO()
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        c = _SheetCanvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Lighting RCP - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        is_prelim = self.is_preliminary(input_data.spec_json)
        devices = (
            list(input_data.dxf_composition.devices)
            if input_data.dxf_composition is not None
            else []
        )
        devices = [device for device in devices if _is_light(device) or _is_switch(device)]
        views = _rcp_floor_views(input_data, geo, devices)
        light_devices = [device for device in devices if _is_light(device)]
        switch_devices = [device for device in devices if _is_switch(device)]
        source_status = self._compute_source_status(
            {
                "rooms": len(input_data.rooms) > 0,
                "room_boundary_vertices": len(geo.room_boundary_vertices) > 0,
                "lighting_placements": len(light_devices) > 0,
                "switch_placements": len(switch_devices) > 0,
            },
            geo=geo,
        )
        device_status = _device_source_status(light_devices + switch_devices)
        if source_status == "verified" and device_status != "verified":
            source_status = device_status
        elif source_status == "preliminary" and device_status == "needs_data":
            source_status = "needs_data"
        finishes = validate_ceiling_finishes(input_data.dxf_composition.floors, spec_id=input_data.spec_id,
                                            spec_json=input_data.spec_json) if input_data.dxf_composition else {}
        finish_tags = ceiling_tags(finishes)
        if any(str(room["id"]) not in finishes and not exposure_label(room) for view in views for room in view.rooms):
            source_status = "needs_data"
        elif source_status == "verified":
            # A supplied design is not a signed installation or finish approval.
            source_status = "preliminary"

        pages: list[dict[str, Any]] = []
        if not views:
            self._draw_empty_sheet(
                c,
                page_size,
                input_data,
                audit_tag,
                is_prelim,
                source_status,
            )
        for index, view in enumerate(views, start=1):
            if index > 1:
                c.showPage()
            furniture = None
            if furniture_by_floor is not None:
                furniture = furniture_by_floor.get(view.floor_number, []) if view.floor_number is not None else []
            label_report: dict[str, Any] = {}
            drawing_scale = self._draw_rcp_sheet(
                c=c,
                page_size=page_size,
                input_data=replace(input_data, rooms=view.rooms),
                audit_tag=audit_tag,
                is_prelim=is_prelim,
                source_status=source_status,
                geo=view.geometry,
                devices=view.devices,
                floor_number=view.floor_number,
                sheet_index=index,
                sheet_count=len(views),
                finish_tags=finish_tags,
                furniture=furniture,
                label_report=label_report,
            )
            pages.append({"sheet_index": index, "floor_number": view.floor_number,
                          "drawing_scale": drawing_scale,
                          "room_ids": [str(room["id"]) for room in view.rooms],
                          "device_ids": [str(device.id) for device in view.devices],
                          **label_report})
        scales = {page["drawing_scale"] for page in pages}
        zone_report: dict[str, Any] | None = None
        parameters = input_data.spec_json.get("preliminary_ceiling_parameter_register")
        if finishes and parameters and input_data.dxf_composition is not None:
            # The register stays the last page. Zone sheets stand between it and the lamp plans.
            zones = ceiling_zones(input_data.dxf_composition, finishes, finish_tags, parameters, [
                {"id": str(d.id), "floor_number": d.floor_number, "x_mm": d.x_mm, "y_mm": d.y_mm, "mounting": d.mounting}
                for d in light_devices])
            try:
                split_priced = bool(
                    input_data.spec_json.get("comparable_pricing_version")
                    or input_data.spec_json.get("ceiling_price_reference")
                )
                zone_pages, zone_orientation = _draw_zone_sheets(
                    c, page_size, sheet_size, audit_tag, zones,
                    project_name=input_data.project_name, project_code=input_data.project_code,
                    split_priced=split_priced)
            except ValueError as error:
                raise RCPLayoutCapacityError(str(error)) from error
            zone_report = {"pages": zone_pages, "sheet_orientation": zone_orientation, "totals": [
                {**row, "bill_m2": round(row["bill_m2"], 4), "clear_m2": round(row["clear_m2"], 4)}
                for row in zone_totals(zones)]}
        lamp_pages: list[dict[str, Any]] = []
        if finishes and parameters and input_data.dxf_composition is not None:
            lamps = [{"id": str(d.id), "tag": f"L{index}", "label": d.label or "-", "room_id": d.room_id,
                      "floor_number": view.floor_number, "x_mm": d.x_mm, "y_mm": d.y_mm, "mounting": d.mounting}
                     for view in views for index, d in enumerate(_tagged_lights(view.devices), start=1)]
            try:
                lamp_pages = draw_lamp_position_sheets(
                    c, page_size, sheet_size, audit_tag, lamp_positions(input_data.dxf_composition, lamps),
                    project_name=input_data.project_name, project_code=input_data.project_code)
            except ValueError as error:
                raise RCPLayoutCapacityError(str(error)) from error
        if finish_tags:
            self._draw_ceiling_material_register(
                c, page_size, finish_tags, audit_tag, views=views, finishes=finishes, spec=input_data.spec_json,
                lighting=(input_data.calc_results.get("electrical") or {}).get("lighting_review"),
                run_on=True,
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
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": sheet_size,
                "sheet_orientation": sheet_orientation,
                "drawing_scale": next(iter(scales)) if len(scales) == 1 else None,
                "pages": pages,
                "ceiling_finish_ids": sorted(finish.finish_id for finish in finishes.values()),
                "ceiling_finish_tags": finish_tags,
                **({"ceiling_zones": zone_report} if zone_report else {}),
                **({"lamp_positions": lamp_pages} if lamp_pages else {}),
                "source_status": source_status,
                "fixture_count": len(light_devices),
                "switch_count": len(switch_devices),
                "device_ids": sorted(str(device.id) for device in devices),
                "circuit_ids": sorted(
                    {str(device.circuit_id) for device in devices if device.circuit_id}
                ),
                "source_model_hashes": sorted(
                    {
                        str(device.source_ref.get("source_model_hash"))
                        for device in devices
                        if isinstance(device.source_ref, dict)
                        and device.source_ref.get("source_model_hash")
                    }
                ),
                "placement_model_hashes": sorted(
                    {
                        str(device.properties.get("placement_model_hash"))
                        for device in devices
                        if isinstance(device.properties, dict)
                        and device.properties.get("placement_model_hash")
                    }
                ),
            },
        )

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool = False,
        source_status: str = "needs_data",
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)
        c.setFont(_font(), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No RCP data available")
        c.setFont(_font(), _paper_font_size(_font(), BODY_TEXT_MM))
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(
            SHEET_MARGIN_MM * mm,
            12.0 * mm,
            "Units: dimensions in mm.",
        )
        self._draw_title_block(
            c,
            page_size,
            input_data,
            audit_tag,
            "NO DATA",
            1,
            1,
            source_status=source_status,
        )
        self._draw_source_status_watermark(c, page_size, source_status)

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        page_w, page_h = page_size
        c.saveState()
        c.setFont(_font(bold=True), _paper_font_size(_font(bold=True), 3.0))
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(SHEET_MARGIN_MM * mm, page_h - 20.0 * mm,
                     "PRELIMINARY - NOT FOR CONSTRUCTION")
        c.setFont(_font(), _paper_font_size(_font(), BODY_TEXT_MM))
        c.drawString(SHEET_MARGIN_MM * mm, page_h - 28.0 * mm,
                     f"SOURCE STATUS: {source_status.upper()} - ENGINEER REVIEW REQUIRED")
        c.restoreState()

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColorRGB(0.7, 0.7, 0.7)
        c.setLineWidth(0.5)
        c.rect(
            SHEET_MARGIN_MM * mm,
            SHEET_MARGIN_MM * mm,
            page_w - 2 * SHEET_MARGIN_MM * mm,
            page_h - 2 * SHEET_MARGIN_MM * mm,
            fill=0,
            stroke=1,
        )

    def _find_plan_label(
        self, *, lines: list[str], anchor: PaperPoint,
        allowed: PaperBounds, height_mm: float,
        occupied: list[PaperBounds], segments: list[PaperSegment],
        room_label: bool = False,
        room_label_leader: bool = False,
        wall_segments: list[PaperSegment] | None = None,
        label_obstacles: list[PaperSegment] | None = None,
        other_rooms: list[list[PaperPoint]] | None = None,
        leader_barriers: Sequence[PaperSegment] = (),
        clear_only: bool = False,
        fine: bool = False,
        detour: bool = False,
        near: PaperPoint | None = None,
        room: Sequence[PaperPoint] | None = None,
        symbol: bool = True,
        switch: bool = False,
    ) -> _PlacedLabel | None:
        """Find a readable place in `allowed` without drawing. The fewest leader crossings win, then the nearest.

        `clear_only` refuses a leader that meets a barrier. `detour` also tries routes with more bends.

        `allowed` is a rectangle. `room` also keeps the label inside a room of any shape.
        Without a `symbol` at the anchor, the leader counts crossings from its first point.
        """
        from shapely import prepare
        from shapely.geometry import Polygon, box
        from shapely.ops import unary_union

        # A name printed inside another room reads as the name of that room, even with a leader.
        elsewhere = unary_union([Polygon(outline).buffer(0) for outline in other_rooms or []])
        room_area = Polygon(room).buffer(1e-3, join_style="mitre") if room else None
        if room_area is not None:
            if room_area.covers(box(*allowed)):
                room_area = None  # The rectangle check is enough.
            else:
                prepare(room_area)
        font = _font(bold=room_label)
        size = _paper_font_size(font, height_mm)
        max_width = min(75.0 * mm, allowed[2] - allowed[0] - 4.0 * mm)
        if max_width <= 0:
            raise RCPLayoutCapacityError("RCP label needs an enlarged detail view")
        wrapped = [line for text in lines for line in simpleSplit(text, font, size, max_width)]
        ascent, descent = pdfmetrics.getAscentDescent(font, size)
        width = max(pdfmetrics.stringWidth(line, font, size) for line in wrapped)
        step = ascent - descent + 1.0 * mm
        height = ascent - descent + (len(wrapped) - 1) * step
        origin = near or anchor
        inside_only = room_label and not room_label_leader

        def grid(pitch: float) -> list[PaperPoint]:
            available_w = allowed[2] - allowed[0] - width - 2 * mm
            available_h = allowed[3] - allowed[1] - height - 2 * mm
            if available_w < 0 or available_h < 0:
                return []
            steps_x = max(1, int(available_w / pitch))
            steps_y = max(1, int(available_h / pitch))
            points = [(allowed[0] + mm + width / 2 + available_w * x / steps_x,
                       allowed[1] + mm + height / 2 + available_h * y / steps_y)
                      for x in range(steps_x + 1) for y in range(steps_y + 1)]
            return sorted(points, key=lambda point: ((point[0] - origin[0]) ** 2
                                                     + (point[1] - origin[1]) ** 2, point))

        if fine:
            candidates = grid((1 if min(allowed[2] - allowed[0], allowed[3] - allowed[1]) < 40 * mm else 2) * mm)
        elif inside_only:
            candidates = [
                (allowed[0] + (allowed[2] - allowed[0]) * x / 10,
                 allowed[1] + (allowed[3] - allowed[1]) * y / 10)
                for x in range(1, 10) for y in range(1, 10)
            ]
            candidates.sort(key=lambda point: ((point[0] - origin[0]) ** 2 + (point[1] - origin[1]) ** 2, point))
        else:
            candidates = [(anchor[0] + dx * radius * mm, anchor[1] + dy * radius * mm)
                           for radius in (8, 12, 18, 25, 35)
                           for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))]
            candidates.extend(grid(5 * mm))
        # Every simple leader starts at the anchor. When the anchor stands in the clearance of another symbol,
        # all of them are refused, so no place on the page needs a look.
        if not inside_only and not detour and any(
                area[0] - mm <= anchor[0] <= area[2] + mm and area[1] - mm <= anchor[1] <= area[3] + mm
                and not (area[0] <= anchor[0] <= area[2] and area[1] <= anchor[1] <= area[3]) for area in occupied):
            return None
        # Labels and leaders stay between the anchor and the allowed area. Ink further away cannot matter.
        reach = (min(allowed[0], anchor[0]) - 4 * mm, min(allowed[1], anchor[1]) - 4 * mm,
                 max(allowed[2], anchor[0]) + 4 * mm, max(allowed[3], anchor[1]) + 4 * mm)

        def within_reach(rows: Sequence[PaperSegment] | None) -> list[PaperSegment]:
            return [row for row in rows or () if _segment_crosses_bounds(row, reach)]

        occupied = [area for area in occupied if _overlaps(area, reach)]
        segments, walls = within_reach(segments), within_reach(wall_segments)
        obstacles, barriers = within_reach(label_obstacles), within_reach(leader_barriers)
        clear = SYMBOL_CLEAR_MM * mm if symbol and not room_label else 0.0
        if switch and any(_point_segment_distance(anchor, line) <= clear + LEADER_GAP_MM * mm
                          for line in obstacles):
            clear = SWITCH_TIP_CLEAR_MM * mm
        grid_routes: _LeaderGrid | None = None
        # When placing fallback labels outside tight rooms, prefer positions
        # that do not cross room boundary wall lines first.
        candidate_passes = [(False, True), (False, False)] if wall_segments else [(False, False)]
        if not elsewhere.is_empty:
            candidate_passes.insert(0, (True, bool(wall_segments)))
        for avoid_rooms, avoid_walls in candidate_passes:
            best: _PlacedLabel | None = None
            best_rank: tuple[int, int] | None = None
            clear_choices = 0
            for x, y in candidates:
                bounds = (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
                if not (allowed[0] + mm <= bounds[0] + 1e-6 and allowed[1] + mm <= bounds[1] + 1e-6
                        and bounds[2] <= allowed[2] - mm + 1e-6 and bounds[3] <= allowed[3] - mm + 1e-6):
                    continue
                if any(_overlaps(bounds, obstacle, clearance=2.0 * mm) for obstacle in occupied):
                    continue
                expanded = (bounds[0] - mm, bounds[1] - mm, bounds[2] + mm, bounds[3] + mm)
                if room_area is not None and not room_area.covers(box(*expanded)):
                    continue
                if any(_segment_crosses_bounds(segment, expanded) for segment in segments):
                    continue
                if any(_segment_crosses_bounds(segment, expanded) for segment in obstacles):
                    continue
                if avoid_walls and any(_segment_crosses_bounds(segment, expanded) for segment in walls):
                    continue
                if avoid_rooms and elsewhere.intersects(box(*expanded)):
                    continue
                leader = [] if inside_only else _label_leader(anchor, bounds, occupied, segments, barriers, clear)
                if detour and clear and (leader is None or not _leader_is_clear(leader, barriers, clear)):
                    if grid_routes is None:
                        grid_routes = _LeaderGrid(anchor, allowed, [
                            area for area in occupied
                            if not (area[0] <= anchor[0] <= area[2] and area[1] <= anchor[1] <= area[3])
                        ], segments, barriers, clear)
                    leader = grid_routes.route(bounds)
                if leader is None or clear_only and not _leader_is_clear(leader, barriers, clear):
                    continue
                crossings = _leader_crossings(leader, barriers, clear)
                # Keep wall/door counts separate in the sheet report. A control
                # crossing only breaks ties between otherwise valid tag positions.
                rank = crossings, _leader_crossings(leader, segments, clear) if symbol and not room_label else 0
                if best_rank is None or rank < best_rank:
                    best_rank = rank
                    best = _PlacedLabel(tuple(wrapped), font, size, ascent, step, bounds, anchor,
                                        tuple(leader), crossings)
                if not crossings:
                    # Try at most one ring of viable alternatives on a crowded sheet.
                    clear_choices += 1
                    if not rank[1] or clear_choices >= 8:
                        break
            if best is not None:
                return best
        return None

    @staticmethod
    def _reserve_label(label: _PlacedLabel, occupied: list[PaperBounds], segments: list[PaperSegment]) -> None:
        occupied.append(label.bounds)
        segments.extend(label.leader)

    @staticmethod
    def _draw_placed_label(c: pdf_canvas.Canvas, label: _PlacedLabel) -> None:
        c.saveState()
        if label.leader:
            c.setStrokeColorRGB(0.25, 0.25, 0.25)
            c.setLineWidth(0.15 * mm)
            for start, end in label.leader:
                c.line(*start, *end)
            c.setFillColorRGB(0.25, 0.25, 0.25)
            c.circle(*label.anchor, 0.35 * mm, fill=1, stroke=0)
        c.setFont(label.font, label.size)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        baseline = label.bounds[3] - label.ascent
        for line in label.lines:
            c.drawString(label.bounds[0], baseline, line)
            baseline -= label.step
        c.restoreState()

    def _draw_plan_label(
        self, c: pdf_canvas.Canvas, *, lines: list[str], anchor: PaperPoint,
        allowed: PaperBounds, height_mm: float,
        occupied: list[PaperBounds], segments: list[PaperSegment],
        room_label: bool = False,
        room_label_leader: bool = False,
        fallback_allowed: PaperBounds | None = None,
        wall_segments: list[PaperSegment] | None = None,
        label_obstacles: list[PaperSegment] | None = None,
        other_rooms: list[list[PaperPoint]] | None = None,
        leader_barriers: Sequence[PaperSegment] = (),
        room: Sequence[PaperPoint] | None = None,
        symbol: bool = True,
        switch: bool = False,
    ) -> _PlacedLabel:
        def find(area: PaperBounds, *, clear_only: bool = False, fine: bool = False,
                 detour: bool = False) -> _PlacedLabel | None:
            return self._find_plan_label(
                lines=lines, anchor=anchor, allowed=area, height_mm=height_mm, occupied=occupied,
                segments=segments, room_label=room_label, room_label_leader=room_label_leader,
                wall_segments=wall_segments, label_obstacles=label_obstacles, other_rooms=other_rooms,
                leader_barriers=leader_barriers, clear_only=clear_only, fine=fine, detour=detour,
                # Only the fallback area reaches outside the room.
                room=room if area == allowed else None, symbol=symbol, switch=switch,
            )

        placed: _PlacedLabel | None = None
        if leader_barriers:
            # Search the whole room for a clear leader before one that crosses a door or a wall.
            placed = find(allowed, clear_only=True)
            if placed is None and fallback_allowed is not None:
                placed = (find(allowed, clear_only=True, fine=True)
                          or find(allowed, clear_only=True, fine=True, detour=True)
                          # A switch on a wall can have its only clear place on the other side of that wall.
                          or find(fallback_allowed, clear_only=True)
                          or find(fallback_allowed, clear_only=True, fine=True)
                          or find(allowed, fine=True))
        placed = placed or find(allowed)
        if placed is None and fallback_allowed is not None and fallback_allowed != allowed:
            placed = find(fallback_allowed)
        if placed is None:
            raise RCPLayoutCapacityError(
                "RCP labels cannot fit readably; source needs a detail/continuation view: "
                f"lines={lines!r} height_mm={height_mm:g} allowed={allowed!r} "
                f"occupied={len(occupied)} segments={len(segments)}"
            )
        self._reserve_label(placed, occupied, segments)
        self._draw_placed_label(c, placed)
        return placed

    def _plan_room_caption(
        self, captions: Sequence[_RoomCaption], *, anchor: PaperPoint, allowed: PaperBounds,
        occupied: list[PaperBounds], segments: list[PaperSegment],
        door_lines: list[PaperSegment], wall_lines: list[PaperSegment],
        tags: Sequence[tuple[str, PaperPoint, bool]], tag_height_mm: float,
        room: Sequence[PaperPoint] | None = None,
    ) -> tuple[_RoomCaption, _PlacedLabel, dict[str, _PlacedLabel]] | None:
        """Take the first caption that leaves every device tag of the room a clear place in the room.

        `tags` holds the text, the symbol position and whether the symbol is a switch.
        The result also holds the places found for these tags. A tag without a clear place is not in it.
        `allowed` is the box around `room`. An L-shaped room does not fill it.
        """
        from shapely.geometry import Point, Polygon

        barriers = [*wall_lines, *door_lines]
        area = Polygon(room).buffer(1e-3) if room else None
        # A stair symbol can stand in the box but outside the room. Its tag is not bound to the room.
        homes = {text: room if area is not None and area.covers(Point(point)) else None for text, point, _ in tags}

        def tag_place(row: tuple[str, PaperPoint, bool], used: list[PaperBounds],
                      lines: list[PaperSegment]) -> _PlacedLabel | None:
            text, point, is_switch = row
            for fine, detour in ((False, False), (True, False), (True, True)):
                tag = self._find_plan_label(
                    lines=[text], anchor=point, allowed=allowed, height_mm=tag_height_mm,
                    occupied=used, segments=lines, label_obstacles=door_lines, switch=is_switch,
                    wall_segments=wall_lines if is_switch else None,
                    leader_barriers=barriers, clear_only=True, fine=fine, detour=detour, room=homes[text],
                )
                if tag is not None:
                    return tag
            return None

        # Some symbols leave no clear way out even in a room without a name or other tags.
        # Another order or caption cannot help them, so they are searched once and then left out.
        without_place: dict[str, bool] = {}

        def never_fits(row: tuple[str, PaperPoint, bool]) -> bool:
            if row[0] not in without_place:
                without_place[row[0]] = tag_place(row, list(occupied), list(segments)) is None
            return without_place[row[0]]

        def place_tags(label: _PlacedLabel) -> dict[str, _PlacedLabel]:
            order = [row for row in tags if not without_place.get(row[0])]
            moved: set[str] = set()
            most: dict[str, _PlacedLabel] = {}
            while True:
                used, lines = [*occupied, label.bounds], list(segments)
                placed: dict[str, _PlacedLabel] = {}
                for row in order:
                    tag = tag_place(row, used, lines)
                    if tag is not None:
                        self._reserve_label(tag, used, lines)
                        placed[row[0]] = tag
                if len(placed) > len(most):
                    most = placed
                order = [row for row in order if row[0] in placed or not never_fits(row)]
                # The tag with the fewest places goes first. Each tag moves to the front once.
                late = next((row for row in order if row[0] not in placed and row[0] not in moved), None)
                if late is None:
                    return most
                moved.add(late[0])
                order.remove(late)
                order.insert(0, late)

        left, bottom, right, top = allowed
        corners = [(left, top), (right, top), (left, bottom), (right, bottom)]
        best: tuple[_RoomCaption, _PlacedLabel, dict[str, _PlacedLabel]] | None = None
        tried: set[PaperBounds] = set()
        for index, caption in enumerate(captions):
            for near in (anchor, *corners) if caption.fine else (anchor,):
                try:
                    label = self._find_plan_label(
                        lines=caption.lines, anchor=anchor, allowed=allowed, height_mm=caption.height_mm,
                        occupied=occupied, segments=segments, room_label=True,
                        label_obstacles=door_lines, fine=caption.fine, near=near, room=room,
                    )
                except RCPLayoutCapacityError:
                    label = None
                if label is None:
                    break
                # The device search depends on the occupied rectangle, not how the words wrapped.
                if label.bounds in tried:
                    continue
                tried.add(label.bounds)
                placed = place_tags(label)
                if best is None or len(placed) > len(best[2]):
                    best = caption, label, placed
                if len(placed) == len(tags) - sum(without_place.values()):
                    # A small key can free a route for the last switch. Freeze those routes and
                    # try larger names in the remaining gaps before accepting the key.
                    if caption.is_key and len(placed) == len(tags) and placed:
                        used, lines = list(occupied), list(segments)
                        for tag in placed.values():
                            self._reserve_label(tag, used, lines)
                        for full in captions[:index]:
                            if not full.fine or full.is_key:
                                continue
                            larger = self._find_plan_label(
                                lines=full.lines, anchor=anchor, allowed=allowed, height_mm=full.height_mm,
                                occupied=used, segments=lines, room_label=True,
                                label_obstacles=door_lines, fine=True, room=room,
                            )
                            if larger is not None:
                                return full, larger, placed
                    return best
        return best

    def _draw_ceiling_material_register(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float], finish_tags: dict[str, str], audit_tag: str,
        *, views: list[_RCPFloorView] | None = None, finishes: dict[str, Any] | None = None,
        spec: dict[str, Any] | None = None, lighting: dict[str, Any] | None = None, run_on: bool = False,
    ) -> None:
        width, height = page_size
        typo = SheetTypography.for_page(page_size)
        k = typo.scale_factor
        left = (SHEET_MARGIN_MM + 4.0) * mm
        font = _font()
        bold = _font(bold=True)
        size = max(_paper_font_size(font, BODY_TEXT_MM * k), typo.min_label)
        head_size = max(_paper_font_size(bold, ROOM_TEXT_MM * k), typo.section_heading)
        code_col = left + 36.0 * k * mm
        row_pitch = size * 1.55
        y = 0.0
        # The issued plan keeps its A3 sheet, so its register may take another page. Without `run_on`,
        # a crowded A3 register asks for the next sheet size.
        run_on = run_on or _sheet_name_from_page_size(page_size)[0] != "A3"

        def open_page(title: str = "E3 · CEILING MATERIAL REGISTER") -> None:
            nonlocal y
            c.showPage()
            self._draw_sheet_background(c, page_size)
            draw_dated_issue_footer(c, width, left, audit_tag, _paper_font_size(font, BODY_TEXT_MM))
            y = height - left - 10.0 * k * mm
            c.setFillColor(INK_PRIMARY)
            c.setFont(bold, head_size)
            c.drawString(left, y, title)
            c.setFont(font, size)
            c.drawRightString(width - left, y, f"{short_audit_ref(audit_tag)} · หน้า {c.getPageNumber()}")
            y -= head_size * 1.55
            c.setFont(bold, size)
            c.setFillColor(INK_SECONDARY)
            c.drawString(left, y, "PRELIMINARY · NOT FOR CONSTRUCTION")
            y -= row_pitch * 1.2

        def continue_page(reason: str) -> None:
            if not run_on:
                raise RCPLayoutCapacityError(reason)
            open_page("E3 · CEILING MATERIAL REGISTER (CONTINUED)")

        from app.services.generators.thai_boq_forms import CATALOG_TH
        split_active = bool(spec and (spec.get("comparable_pricing_version") or spec.get("ceiling_price_reference")))
        humid_materials: set[str] = set()
        if split_active and finishes and spec:
            for rid, fin in finishes.items():
                if _room_ceiling_tag(str(rid), fin.material_ref, finish_tags, spec).endswith("-M"):
                    humid_materials.add(fin.material_ref)
        register_entries: list[tuple[str, str]] = []
        for material, tag in finish_tags.items():
            description = CATALOG_TH.get(material)
            if split_active and material in humid_materials:
                dry_desc = description or "ฝ้ายิปซัมบอร์ดธรรมดา 9 มม. โครงคร่าว C-Line (ส่วนแห้ง)"
                register_entries.append((tag, f"{material} (CEIL-GYP9-STD) · {dry_desc}"))
                register_entries.append((
                    f"{tag}-M",
                    f"{material} (CEIL-GYP9-MOIST) · ฝ้ายิปซัมบอร์ดทนชื้น 9 มม. MoistBloc โครงคร่าว C-Line (ห้องชื้น)",
                ))
            else:
                label = f"{material} · {description}" if description and description != material else material
                register_entries.append((tag, label))
        for tag, label in register_entries:
            # Keep the source key visible for a lossless E3-to-BOQ join.
            lines = simpleSplit(label, font, size, max(width - left - code_col, 40.0))
            if y - len(lines) * row_pitch < left + 10.0 * mm:
                open_page()
                c.setFillColor(INK_PRIMARY)
                c.drawString(left, y, "Plan tag")
                c.drawString(code_col, y, "Specified material reference")
                y -= row_pitch
                c.setFont(font, size)
            c.setFont(bold, size)
            c.setFillColor(ACCENT_NAVY)
            c.drawString(left, y, tag)
            c.setFont(font, size)
            c.setFillColor(INK_PRIMARY)
            for line in lines:
                c.drawString(code_col, y, line)
                y -= row_pitch

        columns = [0., .07, .32, .51, .63, .74, .84]
        headings: list[str] = []

        def draw_row(fields: list[str], *, heading: bool = False, shade: bool = False) -> None:
            nonlocal y
            if heading:
                headings[:] = fields
            # A heading never stays alone at the foot of a page.
            if y < left + row_pitch * (3 if heading and run_on else 1):
                continue_page("E3 ceiling register exceeds paper height")
                if not heading:
                    draw_row(list(headings), heading=True)
            if shade:
                c.setFillColor(SURFACE_ZEBRA)
                c.rect(left, y - size * .37, width - 2 * left, row_pitch, fill=1, stroke=0)
            c.setFillColor(ACCENT_NAVY if heading else INK_PRIMARY)
            face = bold if heading else font
            c.setFont(face, size)
            offsets = [left + v * (width - 2 * left) for v in columns + [1.]]
            for i, text in enumerate(fields):
                if pdfmetrics.stringWidth(text, face, size) > offsets[i+1] - offsets[i] - 2 * mm:
                    raise RCPLayoutCapacityError("E3 ceiling register exceeds column width")
                c.drawString(offsets[i] + mm, y, text)
            y -= row_pitch

        def lighting_table() -> None:
            nonlocal y
            if not lighting or not views:
                return
            rooms = {str(room["id"]): (str(view.floor_number), room["name"]) for view in views for room in view.rooms}
            profiles = {p["code"]: p for p in lighting["profiles"]}
            rows = []
            for zone in lighting["zones"]:
                key = zone["zone_id"]
                if key in rooms:
                    level, name = rooms[key]
                else:
                    level, name = str(zone.get("floor_number", "-")), key
                if "floor_number" in zone and level != str(zone["floor_number"]):
                    raise ValueError(f"E3 lighting floor mismatch for {key}")
                profile = profiles[zone["reference_code"]]
                rows.append([level, name, profile["model"].split()[1], str(len(zone["device_ids"])),
                             f"{zone['mean_lux']:.1f}", f"{zone['target_lux']:.1f}",
                             "LOW" if zone["status"] == "BELOW_TARGET" else "MET"])
            y -= row_pitch * .7
            draw_row(["Level", "Direct floor light", "Optics", "Count", "Avg lx", "Goal lx", "Screen"], heading=True)
            for i, row in enumerate(sorted(rows)):
                draw_row(row, shade=i % 2 == 0)
            c.setFont(font, size)
            c.setFillColor(INK_SECONDARY)
            codes = "   /   ".join(
                f"{p['model'].split()[1]} {p['flux_lm']} lm "
                + "x".join(str(a) for a in p.get("spread_deg", [p["beam_deg"]])) + " deg"
                for p in profiles.values()
            )
            ies_models = [p["model"].split()[1] for p in profiles.values() if p.get("ies")]
            optics = f"IES {', '.join(ies_models)}, others estimated" if ies_models else "approximate beam"
            if any(p.get("spread_deg") for p in profiles.values()):
                optics += ", lower 0/90 deg mean"
            for note in (f"PROVISIONAL 12 W   /   {codes}",
                         f"Direct light only, 0.5 m grid, {optics}. Below target {len(lighting['below_target'])}, "
                         f"zones without fixtures {len(lighting['unlit_zones'])}."):
                for ln in simpleSplit(note, font, size, width - 2 * left):
                    if y < left:
                        continue_page("E3 illuminance register exceeds paper height")
                        c.setFont(font, size)
                        c.setFillColor(INK_SECONDARY)
                    c.drawString(left, y, ln)
                    y -= row_pitch

        if not spec or spec.get("hip_ceiling_review_version") != 1 or not views or not finishes:
            lighting_table()
            return
        targets = {row["room_id"]: row for row in spec["brief_ceiling_targets"]}
        params = {row["room_id"]: row for row in spec["preliminary_ceiling_parameter_register"]}
        y -= row_pitch
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, head_size)
        c.drawString(left, y, "E3 · CEILING COORDINATION   /   mm ABOVE FINISHED FLOOR")
        y -= row_pitch * 1.6
        parking = spec.get("brief_parking_clearance") or {}
        strips: list[list[str]] = []
        draw_row(["Level", "Room", "Finish / zone", "Target", "Draft", "Below", "Source"], heading=True)
        for view in views:
            for i, room in enumerate(sorted(view.rooms, key=lambda r: r["name"])):
                rid = str(room["id"])
                finish = finishes.get(rid)
                row = targets.get(rid, {})
                target = row["target_m"] * 1000 if row else None
                basis = {"draft_default": "Default", "brief": "Brief"}.get(row.get("target_source"), "-")
                if finish:
                    data = params[rid]["catalog_source"]
                    kind = "humid" if data["environment"] == "interior_humid" else "dry"
                    room_tag = _room_ceiling_tag(rid, finish.material_ref, finish_tags, spec)
                    label = f"{room_tag} / {kind}"
                    value = f"{finish.height_mm:.0f}"
                    if finish.drops:
                        value += f"/{min(drop.height_mm for drop in finish.drops):.0f}"
                        for drop in sorted(finish.drops, key=lambda d: (d.beam_code, d.drop_id)):
                            strips.append([str(view.floor_number), room["name"], drop.beam_code or "-",
                                           f"{finish.height_mm:.0f}", f"{drop.height_mm:.0f}",
                                           f"{finish.height_mm - drop.height_mm:.0f}", drop.beam_id[:8]])
                    lowest_mm = min([finish.height_mm, *(drop.height_mm for drop in finish.drops)])
                    below = f"{max(0., target - lowest_mm):.0f}" if target is not None else "-"
                else:
                    label = exposure_label(room) or "REVIEW"
                    value = below = "-"
                    if label == "EXPOSED SLAB" and parking.get("exposed_slab_height_m") is not None:
                        slab = parking["exposed_slab_height_m"] * 1000
                        value = f"{slab:.0f}"
                        if target is not None:
                            below = f"{max(0., target - slab):.0f}"
                draw_row([str(view.floor_number), room["name"], label,
                          f"{target:.0f}" if target is not None else "-", value, below, basis], shade=i % 2 == 0)
            y -= row_pitch * .4
        if strips:
            draw_row(["Level", "Room", "Beam", "Main", "Strip", "Drop", "Beam ID"], heading=True)
            for i, fields in enumerate(strips):
                draw_row(fields, shade=i % 2 == 0)
            y -= row_pitch * .5
        c.setFont(font, size)
        c.setFillColor(INK_SECONDARY)
        vehicle = parking.get("vehicle_route") or {}
        route_notes = []
        if vehicle.get("minimum_mm") is not None and vehicle.get("lowest"):
            lowest = vehicle["lowest"]
            control = lowest.get("code") or f"opening {str(lowest['obstacle_id'])[:8]}"
            route_notes.append(f"Vehicle route (frame only) / required {vehicle['required_mm']:g} mm / "
                               f"minimum {vehicle['minimum_mm']:g} mm at {control} / {vehicle['status']}")
        for note in (
            *route_notes,
            "Below = shortfall at lowest finish vs target. Check soffits, headroom and services.",
            "Board pair = main / lowest beam strip (mm). Parking slab target and vehicle clearance are separate.",
            "CF tags identify the allowance. Verify moisture resistance, suspension, board and fixing specification.",
        ):
            for part in simpleSplit(note, font, size, width - 2 * left):
                if y < left:
                    continue_page("E3 register notes exceed paper height")
                    c.setFont(font, size)
                    c.setFillColor(INK_SECONDARY)
                c.drawString(left, y, part)
                y -= row_pitch

        lighting_table()

    def _draw_rcp_schedule_and_notes(
        self,
        c: pdf_canvas.Canvas,
        panel_rect: tuple[float, float, float, float],
        *,
        device_rows: list[tuple[str, str, str]],
        room_notes: list[str],
        finishes: dict[str, Any],
        room_by_id: dict[str, dict[str, Any]],
        switch_heights: dict[str, float | None],
        control_notes: list[str],
        typo: SheetTypography,
    ) -> None:
        px, py_bot, pw, ph = panel_rect
        if pw < 35.0 * mm or ph < 40.0 * mm:
            raise RCPLayoutCapacityError("RCP schedule panel area too narrow for readable table")
        k = typo.scale_factor
        reg = _font()
        bold = _font(bold=True)
        fs = max(typo.min_label, _paper_font_size(reg, BODY_TEXT_MM * k))
        sec_fs = typo.section_heading
        line_h = fs * 1.44
        cur_y = py_bot + ph

        c.saveState()
        c.setFont(bold, sec_fs)
        c.setFillColor(ACCENT_NAVY)
        title_txt = "LIGHTING FIXTURE & SWITCH SCHEDULE"
        while len(title_txt) > 10 and c.stringWidth(title_txt, bold, sec_fs) > pw - 2.0:
            title_txt = title_txt[:-2] + "…"
        c.drawString(px, cur_y - sec_fs, title_txt)
        cur_y -= sec_fs * 1.40
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.0)
        c.line(px, cur_y, px + pw, cur_y)
        cur_y -= 2.5 * k * mm

        hdr_h = fs * 1.72
        if cur_y - hdr_h < py_bot:
            c.restoreState()
            raise RCPLayoutCapacityError("RCP schedule header cannot fit in panel")
        col_tag_w = max(14.0 * k * mm, pw * 0.14)
        col_id_w = pw * 0.50
        col_meta_w = pw - col_tag_w - col_id_w
        table_top = cur_y
        c.setFillColor(SLATE_HEADER)
        c.rect(px, cur_y - hdr_h, pw, hdr_h, fill=1, stroke=0)
        c.setFont(bold, fs)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        ty = cur_y - hdr_h + (hdr_h - fs * 0.72) / 2.0
        c.drawString(px + 2.5, ty, "TAG")
        c.drawString(px + col_tag_w + 2.5, ty, "DEVICE ID")
        c.drawString(px + col_tag_w + col_id_w + 2.5, ty, "ROOM / CKT")
        cur_y -= hdr_h

        ceiling_note = (
            "CEILING FINISH / GRID NOT SPECIFIED - NO GRID ASSUMED"
            if any(key not in finishes and not exposure_label(room) for key, room in room_by_id.items())
            else "SEE CF TAGS / EXPOSED ZONES HAVE NO SUSPENDED CEILING"
            if any(exposure_label(room) for room in room_by_id.values())
            else "CEILING FINISHES - SEE CF TAGS AND MATERIAL REGISTER"
        )
        height_groups: dict[float, list[str]] = {}
        for tag, height in switch_heights.items():
            if height is not None and math.isfinite(height) and height > 0:
                height_groups.setdefault(height, []).append(tag)
        if len(height_groups) == 1 and sum(map(len, height_groups.values())) == len(switch_heights):
            (height,) = height_groups
            mounting_notes = [f"Switch mounting height: +{height / MM_PER_M:g} m AFFL (all S tags)"]
        else:
            mounting_notes = [
                f"{', '.join(tags)}: switch mounting +{height / MM_PER_M:g} m AFFL"
                for height, tags in sorted(height_groups.items())
            ]
            if sum(map(len, height_groups.values())) < len(switch_heights):
                mounting_notes.append(
                    "Switch mounting height needs input" if not height_groups
                    else "Unlisted switch mounting heights need input"
                )
        notes = [
            "L# = Lighting fixture · S# = Switch",
            *control_notes,
            ceiling_note,
            *room_notes,
            *mounting_notes,
            "Host wall, lumen & ceiling spec require engineer review",
            "TRACE: SEE PDF METADATA",
        ]
        # Match compact in-plan R numbers to the bold full names on the same sheet.
        wrapped_notes: list[tuple[str, str]] = []
        for note in notes:
            key, sep, _ = note.partition(" / ")
            font = bold if sep and key.startswith("R") and key[1:].isdigit() else reg
            wrapped_notes.extend((line, font) for line in simpleSplit(note, font, fs, max(pw - 4.0, 20.0)))
        notes_reserve = sec_fs * 1.45 + 6.0 * k * mm + len(wrapped_notes) * line_h + 2.0 * mm
        min_table_y = py_bot + notes_reserve

        # Measure wrapped rows before painting. On dense floors consume
        # spare row padding first, keeping the scaled type and line spacing.
        rows = []
        for tag, full_label, room_ckt in device_rows:
            id_lines = simpleSplit(full_label, reg, fs, max(col_id_w - 5.0, 20.0)) or [full_label]
            meta_lines = simpleSplit(room_ckt, reg, fs, max(col_meta_w - 5.0, 20.0)) or [room_ckt]
            if any(c.stringWidth(ln, reg, fs) > col_id_w - 3.0 for ln in id_lines):
                c.restoreState()
                raise RCPLayoutCapacityError(f"RCP device ID {full_label!r} wider than column at >=10pt")
            n_lines = max(len(id_lines), len(meta_lines), 1)
            rows.append((tag, id_lines, meta_lines, n_lines * line_h))
        spare = cur_y - min_table_y - sum(row[3] for row in rows)
        padding = min(2.5 * k, max(0.5 * k, spare / max(1, len(rows)) - 0.01))
        for r_idx, (tag, id_lines, meta_lines, text_height) in enumerate(rows):
            row_h = text_height + padding
            if cur_y - row_h < min_table_y:
                c.restoreState()
                raise RCPLayoutCapacityError(f"RCP schedule needs larger sheet ({len(device_rows)} devices)")
            if r_idx % 2 == 1:
                c.setFillColor(SURFACE_ZEBRA)
                c.rect(px, cur_y - row_h, pw, row_h, fill=1, stroke=0)
            c.setStrokeColor(BORDER_LIGHT)
            c.setLineWidth(0.4)
            c.line(px, cur_y - row_h, px + pw, cur_y - row_h)
            base_y = cur_y - fs * 1.12
            c.setFont(bold, fs)
            c.setFillColor(ACCENT_NAVY)
            c.drawString(px + 2.5, base_y, tag)
            c.setFont(reg, fs)
            c.setFillColor(INK_PRIMARY)
            for li, ln in enumerate(id_lines):
                c.drawString(px + col_tag_w + 2.5, base_y - li * line_h, ln)
            for li, ln in enumerate(meta_lines):
                c.drawString(px + col_tag_w + col_id_w + 2.5, base_y - li * line_h, ln)
            cur_y -= row_h

        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.6)
        c.rect(px, cur_y, pw, table_top - cur_y, fill=0, stroke=1)
        cur_y -= 4.5 * k * mm

        c.setFont(bold, sec_fs)
        c.setFillColor(ACCENT_NAVY)
        c.drawString(px, cur_y - sec_fs, "LEGEND & NOTES (สัญลักษณ์และหมายเหตุ)")
        cur_y -= sec_fs * 1.40
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.0)
        c.line(px, cur_y, px + pw, cur_y)
        cur_y -= line_h

        c.setFillColor(INK_PRIMARY)
        for ln, font in wrapped_notes:
            c.setFont(font, fs)
            if cur_y < py_bot + 0.5 * mm:
                c.restoreState()
                raise RCPLayoutCapacityError("RCP notes exceed panel height at readable size")
            c.drawString(px + 2.0, cur_y, ln)
            cur_y -= line_h
        c.restoreState()

    def _draw_rcp_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        devices: list[DXFDeviceInput],
        finish_tags: dict[str, str],
        floor_number: int | None = None,
        sheet_index: int = 1,
        sheet_count: int = 1,
        furniture: list[dict[str, Any]] | None = None,
        label_report: dict[str, Any] | None = None,
    ) -> int | None:
        page_w, page_h = page_size
        sheet_size_name, sheet_orient = _sheet_name_from_page_size(page_size)
        is_portrait = sheet_orient == "portrait"
        typo = SheetTypography.for_page(page_size)
        k = typo.scale_factor

        all_x = [v.x_m for v in geo.room_boundary_vertices]
        all_y = [v.y_m for v in geo.room_boundary_vertices]
        if not all_x:
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status
            )
            return None

        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)
        model_w_m = max(max_x - min_x, 0.5)
        model_h_m = max(max_y - min_y, 0.5)

        ultra_wide_landscape = (not is_portrait) and (model_w_m > model_h_m * 2.2)
        plan_ratio = 0.56 if is_portrait else 0.58
        plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm(
            sheet_size_name, sheet_orient, plan_width_ratio=plan_ratio
        )
        if ultra_wide_landscape:
            inset = SHEET_MARGIN_MM
            full_body_w = (page_w / mm) - 2.0 * inset - GO_ENG_SIDEBAR_WIDTH_MM * k - 8.0 * k
            strip_h = plan_h_mm * 0.52
            vp_w_mm = max(full_body_w - 4.0 * k, 40.0)
            vp_h_mm = max(strip_h - 14.0 * k, 30.0)
        else:
            # The scale choice adds its own 5 % margin. A narrow portrait column has no width to spare twice.
            vp_w_mm = max(plan_w_mm - (0.0 if is_portrait else 10.0 * k), 40.0)
            vp_h_mm = max(plan_h_mm - 18.0 * k, 40.0)

        if ultra_wide_landscape:
            drawing_scale = next((scale for scale in PLAN_DRAWING_SCALES
                                  if model_w_m * MM_PER_M / scale <= vp_w_mm + 1e-6
                                  and model_h_m * MM_PER_M / scale <= vp_h_mm), None)
            if drawing_scale is None:
                raise RCPLayoutCapacityError("RCP does not fit the wide plan viewport")
        else:
            try:
                drawing_scale = select_plan_drawing_scale(
                    (min_x * MM_PER_M, min_y * MM_PER_M,
                     max_x * MM_PER_M, max_y * MM_PER_M),
                    viewport_width_mm=vp_w_mm, viewport_height_mm=vp_h_mm,
                )
            except ValueError as exc:
                raise RCPLayoutCapacityError(str(exc)) from exc

        level_en = (
            f"LIGHTING RCP - LEVEL {floor_number}"
            if floor_number is not None
            else "LIGHTING RCP - LEVEL NEEDS INPUT"
        )
        level_th = (
            f"แปลนฝ้าและแสงสว่าง ชั้น {floor_number}"
            if floor_number is not None
            else "แปลนฝ้าและแสงสว่าง"
        )
        sheet_tag = f"{sheet_size_name}{'P' if is_portrait else 'L'}"
        plan_rect, panel_rect, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th=level_th,
            drawing_title_en=level_en,
            scale_text=f"1:{drawing_scale}",
            sheet_no=f"E-03 ({sheet_index}/{sheet_count})",
            sheet_tag=sheet_tag,
            status_text=("รอข้อมูลเพิ่มเติม · ห้ามใช้ก่อสร้าง" if source_status == "needs_data"
                         else "PRELIMINARY - NOT FOR CONSTRUCTION"),
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=plan_ratio,
            show_side_panel=not ultra_wide_landscape,
        )

        px, py_bot, pw, ph = plan_rect
        if ultra_wide_landscape:
            sched_h = ph * 0.44
            sched_rect = (px, py_bot, pw, sched_h - 3.0 * k * mm)
            draw_left = px
            draw_bottom = py_bot + sched_h
            draw_right = px + pw
            draw_top = py_bot + ph
        else:
            sched_rect = panel_rect
            draw_left = px
            draw_bottom = py_bot
            draw_right = px + pw
            draw_top = py_bot + ph

        draw_top = draw_go_eng_view_title(
            c, draw_left, draw_top, level_th, level_en, f"1:{drawing_scale}", typo,
            max_width=(draw_right - draw_left) - 2.0 * mm,
        )
        draw_w = draw_right - draw_left
        draw_h = draw_top - draw_bottom

        plan_scale = MM_PER_M * mm / drawing_scale
        origin_x = draw_left + (draw_w - (max_x - min_x) * plan_scale) / 2.0
        origin_y = draw_bottom + (draw_h - (max_y - min_y) * plan_scale) / 2.0

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            return (
                origin_x + (x_m - min_x) * plan_scale,
                origin_y + (y_m - min_y) * plan_scale,
            )

        room_verts: dict[str, list[RoomBoundary]] = {}
        for v in geo.room_boundary_vertices:
            rid = getattr(v, "room_id", "default")
            room_verts.setdefault(rid, []).append(v)
        for rid in room_verts:
            room_verts[rid].sort(key=lambda x: x.vertex_order)

        room_by_id: dict[str, dict[str, Any]] = {}
        for rm in input_data.rooms:
            rid_str = str(rm.get("id", ""))
            if rid_str:
                room_by_id[rid_str] = rm
        floor_ids = (
            {str(room["id"]): floor.floor_id for floor in input_data.dxf_composition.floors for room in floor.rooms}
            if input_data.dxf_composition
            else {}
        )
        finishes = {
            identity: finish
            for identity, room in room_by_id.items()
            if (finish := read_ceiling_finish(room, floor_ids.get(identity), spec_id=input_data.spec_id)) is not None
        }

        light_devices = _tagged_lights(devices)
        switch_devices = sorted(
            [device for device in devices if _is_switch(device)],
            key=lambda d: (round(d.x_mm, 2), round(d.y_mm, 2), d.label or ""),
        )
        light_tag_by_id = {str(d.id): f"L{idx}" for idx, d in enumerate(light_devices, start=1)}
        switch_tag_by_id = {str(d.id): f"S{idx}" for idx, d in enumerate(switch_devices, start=1)}
        light_by_id = {str(device.id): device for device in light_devices}
        lamp_points = {key: _to_pdf(d.x_mm / MM_PER_M, d.y_mm / MM_PER_M) for key, d in light_by_id.items()}
        lamp_centres = list(lamp_points.values())

        composition = input_data.dxf_composition
        floor_source = next((floor for floor in composition.floors if floor.floor_number == floor_number),
                            None) if composition else None
        floor_layout = None
        door_ink: list[PaperSegment] = []
        if floor_source is not None:
            from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator

            def paper_point(point: tuple[float, float]) -> PaperPoint:
                return _to_pdf(point[0] / MM_PER_M, point[1] / MM_PER_M)

            plan = FloorPlanPDFGenerator()
            floor_layout = next((layout for layout in plan._build_persisted_floor_layouts(input_data)
                                 if layout.floor_number == floor_number), None)
            swings = plan._paper_door_swings(floor_source.wall_segments, floor_source.openings,
                                            paper_point, drawing_scale)
            c.saveState()
            c.setStrokeGray(0.72)
            c.setLineWidth(0.35)
            for swing in swings.values():
                hx, hy = swing.hinge
                c.line(hx, hy, *swing.leaf_end)
                c.arc(hx - swing.radius, hy - swing.radius, hx + swing.radius, hy + swing.radius,
                      startAng=swing.start_angle, extent=swing.end_angle - swing.start_angle)
                count = max(1, math.ceil(abs(swing.end_angle - swing.start_angle) / 5))
                angles = (
                    math.radians(swing.start_angle + i * (swing.end_angle - swing.start_angle) / count)
                    for i in range(count + 1)
                )
                arc = [(hx + swing.radius * math.cos(angle), hy + swing.radius * math.sin(angle))
                       for angle in angles]
                door_ink.append((swing.hinge, swing.leaf_end))
                door_ink.extend(zip(arc, arc[1:]))
            c.restoreState()

        occupied: list[PaperBounds] = []
        for device in light_devices + switch_devices:
            dx, dy = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            occupied.append((dx - 3.2 * mm, dy - 3.2 * mm, dx + 3.2 * mm, dy + 3.2 * mm))

        control_segments: list[PaperSegment] = []
        control_paths: dict[tuple[str, str], list[PaperPoint]] = {}
        unresolved_controls: list[str] = []
        for switch in switch_devices:
            controlled_ids = switch.properties.get("controlled_device_ids", [])
            if not isinstance(controlled_ids, list):
                continue
            for controlled_id in controlled_ids:
                light = light_by_id.get(str(controlled_id))
                if light is None:
                    continue
                points = [_to_pdf(d.x_mm / MM_PER_M, d.y_mm / MM_PER_M) for d in (switch, light)]
                boundary = [(v.x_m * MM_PER_M, v.y_m * MM_PER_M)
                            for v in room_verts.get(str(switch.room_id), ())]
                if switch.properties.get("stair_shaft_id") and floor_source and composition:
                    from app.services.generators.dxf_architectural_views import _stair_device_polygon

                    boundary = _stair_device_polygon(floor_source, switch, composition.stair_sources)
                if boundary:
                    if str(light.room_id) != str(switch.room_id):
                        raise ValueError("RCP control links different source rooms")
                    from ezdxf.entities import LWPolyline
                    from ezdxf.path import make_path
                    from app.services.generators.rcp_control_geometry import (
                        CONTROL_FLATTENING_MM, RCP_LIGHT_RADIUS_MM, RCP_SWITCH_RADIUS_MM,
                        control_curve_vertices, saved_control_vertices,
                    )
                    start, end = (switch.x_mm, switch.y_mm), (light.x_mm, light.y_mm)
                    vertices = saved_control_vertices(switch.properties, str(controlled_id), start, end)
                    if vertices is None:
                        vertices = control_curve_vertices(
                            start, end, boundary,
                            protected_symbols=[((d.x_mm, d.y_mm), RCP_SWITCH_RADIUS_MM if _is_switch(d)
                                                else RCP_LIGHT_RADIUS_MM) for d in light_devices + switch_devices
                                               if d.id not in (switch.id, light.id)],
                        )
                    if not vertices:
                        unresolved_controls.append(f"{switch.label} > {light.label}: REVIEW DOOR CLEARANCE")
                        continue
                    curve = LWPolyline.new()
                    curve.set_points(vertices, format="xyb")
                    points = [_to_pdf(v.x / MM_PER_M, v.y / MM_PER_M)
                              for v in make_path(curve).flattening(CONTROL_FLATTENING_MM)]
                control_paths[str(switch.id), str(light.id)] = points
                control_segments.extend(zip(points, points[1:]))

        tag_leaders: list[PaperSegment] = []

        def draw_control(switch_id: str, light_id: str) -> None:
            points = control_paths.get((switch_id, light_id))
            if not points:
                return
            _draw_control_path(c, points, [p for key, p in lamp_points.items() if key != light_id],
                               page_size, tag_leaders)

        sources = {str(d.id): d for d in (input_data.dxf_composition.devices if input_data.dxf_composition else devices)}
        # A lamp of two switches needs two-way switches. The stair pair can stand on two floors.
        operated = Counter(str(target) for device in sources.values() if _is_switch(device)
                           for target in (device.properties or {}).get("controlled_device_ids") or [])

        def control_group(switch: DXFDeviceInput) -> str:
            """Lamps of one switch, by drawing tag, or by device ID when the lamp is on another floor."""
            targets = [str(t) for t in (switch.properties or {}).get("controlled_device_ids") or []]
            here = sorted((light_tag_by_id[t] for t in targets if t in light_tag_by_id), key=lambda tag: int(tag[1:]))
            away = [f"{sources[t].label} / FLOOR {sources[t].floor_number}" for t in targets
                    if t in sources and t not in light_tag_by_id]
            ways = "2-WAY " if any(operated[t] > 1 for t in targets) else ""
            return f"{ways}> {' + '.join(filter(None, [' '.join(here), *away]))}" if here or away else "> NO LIGHT"

        room_wall_segments: list[PaperSegment] = []
        for verts in room_verts.values():
            if len(verts) < 3:
                continue
            pts = [_to_pdf(v.x_m, v.y_m) for v in verts]
            for idx in range(len(pts)):
                p1 = pts[idx]
                p2 = pts[(idx + 1) % len(pts)]
                if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-3:
                    room_wall_segments.append((p1, p2))

        room_text_mm = max(ROOM_TEXT_MM * k, 3.55 * k)
        tag_text_mm = max(BODY_TEXT_MM * k, 2.65 * k)

        leader_barriers = [*room_wall_segments, *door_ink]
        crossed: list[dict[str, Any]] = []

        def note_crossings(label: _PlacedLabel) -> None:
            if label.crossings:
                crossed.append({"label": " ".join(label.lines), "crossings": label.crossings})

        planned_tags: dict[str, _PlacedLabel] = {}

        def draw_tag(tag: str, point: PaperPoint, **search: Any) -> None:
            label = planned_tags.get(tag)
            if label is None:
                label = self._draw_plan_label(
                    c, lines=[tag], anchor=point, height_mm=tag_text_mm, occupied=occupied, segments=control_segments,
                    fallback_allowed=(draw_left, draw_bottom, draw_right, draw_top), leader_barriers=leader_barriers,
                    **search)
            else:
                self._draw_placed_label(c, label)
            tag_leaders.extend(label.leader)
            note_crossings(label)

        room_keys: dict[str, str] = {}
        room_label_regions: dict[str, tuple[PaperPoint, PaperBounds, list[PaperPoint]]] = {}
        room_notes: list[str] = unresolved_controls
        for rid, verts in room_verts.items():
            if len(verts) < 3:
                continue
            c.setStrokeColorRGB(0.2, 0.2, 0.2)
            c.setLineWidth(0.5)
            p = c.beginPath()
            px0, py0 = _to_pdf(verts[0].x_m, verts[0].y_m)
            p.moveTo(px0, py0)
            for v in verts[1:]:
                p.lineTo(*_to_pdf(v.x_m, v.y_m))
            p.close()
            c.drawPath(p, fill=0, stroke=1)

            rm_match = room_by_id.get(str(rid))
            room_name = str((rm_match or {}).get("name") or "Room name needs input")
            cx = sum(v.x_m for v in verts) / len(verts)
            cy = sum(v.y_m for v in verts) / len(verts)
            cpx, cpy = _to_pdf(cx, cy)
            room_left, room_bottom = _to_pdf(min(v.x_m for v in verts), min(v.y_m for v in verts))
            room_right, room_top = _to_pdf(max(v.x_m for v in verts), max(v.y_m for v in verts))
            label_area = (room_left, room_bottom, room_right, room_top)
            room_outline = [_to_pdf(v.x_m, v.y_m) for v in verts]
            room_label_regions[rid] = ((cpx, cpy), label_area, room_outline)
            finish = finishes.get(str(rid))
            if finish:
                digits = 2 if math.isclose(finish.height_mm % 10, 0., abs_tol=.0001) else 3
                room_tag = _room_ceiling_tag(str(rid), finish.material_ref, finish_tags, input_data.spec_json)
                finish_label = f"CLG {finish.height_mm / 1000:.{digits}f}m · {room_tag}"
            else:
                finish_label = exposure_label(rm_match or {})
            room_key = f"R{len(room_keys) + 1}"
            captions = _room_captions(room_name, finish_label, room_key, room_text_mm, tag_text_mm)
            tags = [
                (names[str(device.id)], point, _is_switch(device))
                for names, group in ((light_tag_by_id, light_devices), (switch_tag_by_id, switch_devices))
                for device in group
                for point in [_to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)]
                # A light outside the front door has no place in the room. Its tag is placed beside it later.
                if names[str(device.id)] not in planned_tags and not (_is_light(device) and device.mounting == "wall")
                and (room_left <= point[0] <= room_right and room_bottom <= point[1] <= room_top
                    if device.properties.get("stair_shaft_id") else str(device.room_id or "") == str(rid))
            ]
            planned = self._plan_room_caption(
                captions, anchor=(cpx, cpy), allowed=label_area, occupied=occupied, segments=control_segments,
                door_lines=door_ink, wall_lines=room_wall_segments, tags=tags, tag_height_mm=tag_text_mm,
                room=room_outline,
            )
            if planned is not None:
                caption, label, placed_tags = planned
                self._draw_placed_label(c, label)
                # Later rooms and tags keep clear of these places. The tags are drawn over their symbols below.
                for reserved in (label, *placed_tags.values()):
                    self._reserve_label(reserved, occupied, control_segments)
                planned_tags.update(placed_tags)
                if caption.is_key:
                    room_keys[room_key] = room_name
                    room_notes.append(" / ".join(filter(None, [room_key, room_name, finish_label])))
                elif not caption.shows_finish and finish_label:
                    room_notes.append(f"{room_name} / {finish_label}")
                elif not caption.shows_finish and " ".join(caption.lines) != room_name:
                    room_notes.append(f"{' '.join(caption.lines)} / {room_name}")
            else:
                caption_target = _room_leader_anchor((cpx, cpy), room_outline, occupied)
                note_crossings(self._draw_plan_label(
                    c, lines=[room_name], anchor=caption_target,
                    allowed=(draw_left, draw_bottom, draw_right, draw_top),
                    height_mm=tag_text_mm, occupied=occupied, segments=control_segments,
                    room_label=True, room_label_leader=True, wall_segments=room_wall_segments,
                    label_obstacles=door_ink,
                    other_rooms=[[_to_pdf(v.x_m, v.y_m) for v in outline] for other, outline in room_verts.items()
                                 if other != rid and len(outline) >= 3],
                    leader_barriers=leader_barriers,
                ))
                if finish_label:
                    room_notes.append(f"{room_name} / {finish_label}")

        schedule_rows: list[tuple[str, str, str]] = []
        for rid, (center, label_area, room_outline) in room_label_regions.items():
            rm_name = str((room_by_id.get(str(rid)) or {}).get("name") or "Room")
            room_lights = [d for d in light_devices if str(d.room_id or "") == str(rid)]
            for device in room_lights:
                fpx, fpy = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
                c.setFillColor(SURFACE_CARD)
                c.setStrokeColor(DRAFTING_INK)
                c.setLineWidth(0.45)
                c.circle(fpx, fpy, 3.0 * mm, fill=1, stroke=1)
                tag = light_tag_by_id[str(device.id)]
                ckt_str = str(device.circuit_id or "CKT")
                outside = device.mounting == "wall"
                schedule_rows.append((tag, device.label or "UNNAMED SOURCE",
                                      f"{'Entrance wall' if outside else rm_name} / {ckt_str}"))
                if outside:
                    reach = STAIR_TAG_REACH_MM * mm
                    draw_tag(tag, (fpx, fpy), label_obstacles=[*door_ink, *room_wall_segments],
                             allowed=(max(draw_left, fpx - reach), max(draw_bottom, fpy - reach),
                                      min(draw_right, fpx + reach), min(draw_top, fpy + reach)))
                else:
                    draw_tag(tag, (fpx, fpy), allowed=label_area, label_obstacles=door_ink, room=room_outline)

            if not room_lights:
                note_crossings(self._draw_plan_label(
                    c,
                    lines=["LIGHTING NEEDS DATA"],
                    anchor=_room_note_anchor(center, room_outline, occupied),
                    allowed=label_area,
                    height_mm=tag_text_mm,
                    occupied=occupied,
                    segments=control_segments,
                    label_obstacles=door_ink,
                    fallback_allowed=(draw_left, draw_bottom, draw_right, draw_top),
                    leader_barriers=leader_barriers,
                    room=room_outline,
                    symbol=False,
                ))

            room_switches = [d for d in switch_devices if str(d.room_id or "") == str(rid)]
            for switch in room_switches:
                spx, spy = _to_pdf(switch.x_mm / MM_PER_M, switch.y_mm / MM_PER_M)
                c.setFillColor(DRAFTING_INK)
                c.setStrokeColor(DRAFTING_INK)
                c.setLineWidth(0.3)
                _draw_switch_symbol(c, (spx, spy), lamp_centres, page_size)
                tag = switch_tag_by_id[str(switch.id)]
                schedule_rows.append((tag, switch.label or "UNNAMED SOURCE", f"{rm_name} {control_group(switch)}"))
                draw_tag(tag, (spx, spy), allowed=label_area, label_obstacles=door_ink, switch=True,
                         wall_segments=room_wall_segments, room=room_outline)

                properties = switch.properties if isinstance(switch.properties, dict) else {}
                controlled_ids = properties.get("controlled_device_ids", [])
                if not isinstance(controlled_ids, list):
                    controlled_ids = []
                for controlled_id in controlled_ids:
                    controlled = light_by_id.get(str(controlled_id))
                    if controlled is None:
                        continue
                    draw_control(str(switch.id), str(controlled.id))

        all_source_devices = (
            {str(device.id): device for device in input_data.dxf_composition.devices}
            if input_data.dxf_composition
            else {}
        )
        for device in devices:
            if not device.properties.get("stair_shaft_id"):
                continue
            px_d, py_d = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            c.setStrokeColor(DRAFTING_INK)
            c.setFillColor(SURFACE_CARD if _is_light(device) else DRAFTING_INK)
            c.setLineWidth(0.45)
            if _is_light(device):
                c.circle(px_d, py_d, 3.0 * mm, fill=1, stroke=1)
                tag = light_tag_by_id[str(device.id)]
            else:
                _draw_switch_symbol(c, (px_d, py_d), lamp_centres, page_size)
                tag = switch_tag_by_id[str(device.id)]
            extra_note = "Stairwell"
            if _is_switch(device):
                extra_note = f"Stairwell {control_group(device)}"
                for target_id in device.properties.get("controlled_device_ids", []):
                    target = all_source_devices[str(target_id)]
                    if target.floor_number == floor_number:
                        draw_control(str(device.id), str(target.id))
            schedule_rows.append((tag, device.label or "UNNAMED SOURCE", extra_note))
            reach = STAIR_TAG_REACH_MM * mm
            draw_tag(tag, (px_d, py_d), label_obstacles=[*door_ink, *room_wall_segments], switch=_is_switch(device),
                     allowed=(max(draw_left, px_d - reach), max(draw_bottom, py_d - reach),
                              min(draw_right, px_d + reach), min(draw_top, py_d + reach)))

        if finishes or floor_layout is not None:
            from shapely import get_parts
            from shapely.geometry import LineString, Polygon, box
            from shapely.ops import unary_union

            masks = unary_union([box(a - mm * 0.5, b - mm * 0.5, d + mm * 0.5, e + mm * 0.5) for a, b, d, e in occupied])

            if floor_layout is not None and floor_source is not None:
                # Retain the furniture underlay while keeping symbol and text
                # geometry clear. Door swings were drawn separately above.
                path = c.beginPath()
                visible = box(draw_left, draw_bottom, draw_right, draw_top).difference(masks)
                for region in get_parts(visible):
                    if isinstance(region, Polygon):
                        for ring in (region.exterior, *region.interiors):
                            start, *points = ring.coords
                            path.moveTo(*start)
                            for point in points:
                                path.lineTo(*point)
                            path.close()
                if not visible.is_empty:
                    c.saveState()
                    c.clipPath(path, stroke=0, fill=0, fillMode=0)
                    plan._draw_floor_furniture(
                        c, floor_layout.rooms, origin_x, origin_y, drawing_scale, min_x, min_y, floor_source.openings,
                        source_walls=floor_source.wall_segments, furniture=furniture,
                    )
                    c.restoreState()

            c.setLineWidth(0.13 * mm)
            c.setStrokeColorRGB(0.55, 0.55, 0.55)
            for rid, finish in finishes.items():
                points = [(v.x_m * MM_PER_M, v.y_m * MM_PER_M) for v in room_verts.get(rid, [])]
                if not points:
                    continue
                outlines = [(a, b) for drop in finish.drops
                            for a, b in zip(drop.outline_mm, drop.outline_mm[1:] + drop.outline_mm[:1])]
                for start, end in (*finish_grid_segments(finish, points), *outlines):
                    ink = LineString(
                        (
                            _to_pdf(start[0] / MM_PER_M, start[1] / MM_PER_M),
                            _to_pdf(end[0] / MM_PER_M, end[1] / MM_PER_M),
                        )
                    ).difference(masks)
                    for part in (ink.geoms if hasattr(ink, "geoms") else (ink,)):
                        if part.geom_type == "LineString" and part.length > 1e-8:
                            c.line(*part.coords[0], *part.coords[-1])

        unswitched = [light_tag_by_id[str(d.id)] for d in light_devices if not operated[str(d.id)]]
        self._draw_rcp_schedule_and_notes(
            c,
            sched_rect,
            device_rows=schedule_rows,
            room_notes=room_notes,
            finishes=finishes,
            room_by_id=room_by_id,
            switch_heights={switch_tag_by_id[str(device.id)]: device.mounting_height_mm for device in switch_devices},
            control_notes=[
                f"{len(light_devices)} lights · {len(switch_devices)} switches · S > L = switch controls light",
                "Dashed curve = control only, not a conduit route" + (
                    " (conduit: E-04)" if ((input_data.calc_results or {}).get("electrical") or {}).get(
                        "branch_run_levels") else ""),
                *([f"NO SWITCH: {' '.join(unswitched)}"] if unswitched else []),
                *(["Entrance wall light: outdoor type, IP rating by engineer"]
                  if any(d.mounting == "wall" for d in light_devices) else []),
                *(["R# = Room name key"] if room_keys else []),
            ],
            typo=typo,
        )
        if label_report is not None:
            label_report.update(leader_crossings=crossed, room_keys=room_keys)
        return drawing_scale

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        view_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
        drawing_scale: int | None = None,
    ) -> None:
        page_w, _page_h = page_size
        draw_dated_issue_footer(c, page_w, SHEET_MARGIN_MM * mm, audit_tag, _paper_font_size(_font(), BODY_TEXT_MM))
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        fields = [
            ("LIGHTING RCP (E3)", _font(bold=True), _paper_font_size(_font(bold=True), 3.0)),
            (
                short_ids(input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT"),
                _font(),
                _paper_font_size(_font(), BODY_TEXT_MM),
            ),
            (view_name, _font(), _paper_font_size(_font(), BODY_TEXT_MM)),
            (f"SHEET E-03 ({sheet_index}/{sheet_count})", _font(), _paper_font_size(_font(), BODY_TEXT_MM)),
            (f"SCALE 1:{drawing_scale}" if drawing_scale else "SCALE NTS", _font(), _paper_font_size(_font(), BODY_TEXT_MM)),
            (f"STATUS: {source_status.upper()}", _font(), _paper_font_size(_font(), BODY_TEXT_MM)),
            ("TRACE: SEE PDF METADATA", _font(), _paper_font_size(_font(), BODY_TEXT_MM)),
        ]
        rows = [(line, font, size) for text, font, size in fields
                for line in simpleSplit(str(text), font, size, tb_w - 8.0 * mm)]
        row_height = (tb_h - 10.0 * mm) / len(rows)
        if row_height < 4.5 * mm:
            raise ValueError("RCP title fields exceed the readable title-block area")
        for idx, (text, font, size) in enumerate(rows):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            baseline = tb_y + tb_h - 6.0 * mm - idx * row_height
            c.drawString(
                tb_x + 4.0 * mm, baseline, text,
            )
            if idx < len(rows) - 1:
                y = baseline - 1.5 * mm
                c.line(tb_x, y, tb_x + tb_w, y)
