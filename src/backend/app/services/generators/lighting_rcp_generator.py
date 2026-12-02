"""PDF Lighting RCP Generator (E3) with source-linked fixtures and controls."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import dataclass, replace
from typing import Any

from reportlab.lib.pagesizes import A0, A1, A2, A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    DXFDeviceInput,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    select_plan_drawing_scale,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    RoomBoundary,
    load_geometry,
)
from app.services.generators.electrical_symbol_registry import lighting_plan_device_kind
from app.services.generators.ceiling_finish_model import read_ceiling_finish, validate_ceiling_finishes, finish_grid_segments
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

logger = logging.getLogger("scaffold.generators.lighting_rcp_pdf")

MM_PER_M = 1000.0
BODY_TEXT_MM = 2.5
ROOM_TEXT_MM = 3.5
PaperPoint = tuple[float, float]
PaperBounds = tuple[float, float, float, float]
PaperSegment = tuple[PaperPoint, PaperPoint]


class RCPLayoutCapacityError(ValueError):
    """Readable annotations need more paper space; source errors are separate."""


@dataclass(frozen=True)
class _RCPFloorView:
    floor_number: int | None
    geometry: GeometryData
    rooms: list[dict[str, Any]]
    devices: list[DXFDeviceInput]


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


def _label_leader(anchor: PaperPoint, bounds: PaperBounds,
                  occupied: list[PaperBounds],
                  existing_segments: list[PaperSegment] | None = None) -> list[PaperSegment] | None:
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
    for elbow in ((landing[0], y), (x, landing[1])):
        vertices = (anchor, elbow, landing)
        route = [(start, end) for start, end in zip(vertices, vertices[1:])
                 if start != end]
        if any(_segments_share_length(segment, previous)
               for segment in route for previous in existing_segments or []):
            continue
        if not any(_segment_crosses_bounds(segment, (box[0] - mm, box[1] - mm,
                                                     box[2] + mm, box[3] + mm))
                   for segment in route for box in obstacles):
            return route
    return None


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


class LightingRCPGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing reflected ceiling plan with lighting fixtures."""

    def document_code(self) -> str:
        return "E3"

    def document_name(self) -> str:
        return "Lighting RCP (Reflected Ceiling Plan)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        failures = []
        for sheet_size, paper in (("A3", A3), ("A2", A2), ("A1", A1), ("A0", A0)):
            try:
                return await self._generate_on_sheet(input_data, sheet_size, landscape(paper))
            except RCPLayoutCapacityError as error:
                failures.append(f"{sheet_size}: {error}")
        raise RCPLayoutCapacityError("RCP needs partitioned detail sheets; " + " | ".join(failures))

    async def _generate_on_sheet(
        self, input_data: GeneratorInput, sheet_size: str, page_size: tuple[float, float],
    ) -> GeneratorResult:
        buf = io.BytesIO()
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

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
        finish_tags = {material: f"CF{number}" for number, material in enumerate(
            sorted({finish.material_ref for finish in finishes.values()}), 1,
        )}
        if any(str(room["id"]) not in finishes for view in views for room in view.rooms):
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
            )
            pages.append({"sheet_index": index, "floor_number": view.floor_number,
                          "drawing_scale": drawing_scale,
                          "room_ids": [str(room["id"]) for room in view.rooms],
                          "device_ids": [str(device.id) for device in view.devices]})
        scales = {page["drawing_scale"] for page in pages}
        if finish_tags:
            self._draw_ceiling_material_register(c, page_size, finish_tags)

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
                "drawing_scale": next(iter(scales)) if len(scales) == 1 else None,
                "pages": pages,
                "ceiling_finish_ids": sorted(finish.finish_id for finish in finishes.values()),
                "ceiling_finish_tags": finish_tags,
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

    def _draw_plan_label(
        self, c: pdf_canvas.Canvas, *, lines: list[str], anchor: PaperPoint,
        allowed: PaperBounds, height_mm: float,
        occupied: list[PaperBounds], segments: list[PaperSegment],
        room_label: bool = False,
        fallback_allowed: PaperBounds | None = None,
        wall_segments: list[PaperSegment] | None = None,
    ) -> None:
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
        if room_label:
            candidates = [
                (allowed[0] + (allowed[2] - allowed[0]) * x / 10,
                 allowed[1] + (allowed[3] - allowed[1]) * y / 10)
                for x in range(1, 10) for y in range(1, 10)
            ]
            candidates.sort(key=lambda point: ((point[0] - anchor[0]) ** 2 + (point[1] - anchor[1]) ** 2, point))
        else:
            candidates = [(anchor[0] + dx * radius * mm, anchor[1] + dy * radius * mm)
                           for radius in (8, 12, 18, 25, 35)
                           for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))]
            available_w = allowed[2] - allowed[0] - width - 2 * mm
            available_h = allowed[3] - allowed[1] - height - 2 * mm
            if available_w >= 0 and available_h >= 0:
                steps_x = max(1, int(available_w / (5 * mm)))
                steps_y = max(1, int(available_h / (5 * mm)))
                fallback = [(allowed[0] + mm + width / 2 + available_w * x / steps_x,
                             allowed[1] + mm + height / 2 + available_h * y / steps_y)
                            for x in range(steps_x + 1) for y in range(steps_y + 1)]
                fallback.sort(key=lambda point: ((point[0] - anchor[0]) ** 2
                                                  + (point[1] - anchor[1]) ** 2, point))
                candidates.extend(fallback)
        # When placing fallback labels outside tight rooms, prefer positions
        # that do not cross room boundary wall lines first.
        candidate_passes: list[bool] = [True, False] if wall_segments else [False]
        for avoid_walls in candidate_passes:
            for x, y in candidates:
                bounds = (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
                if not (allowed[0] + mm <= bounds[0] and allowed[1] + mm <= bounds[1]
                        and bounds[2] <= allowed[2] - mm and bounds[3] <= allowed[3] - mm):
                    continue
                if any(_overlaps(bounds, obstacle, clearance=2.0 * mm) for obstacle in occupied):
                    continue
                expanded = (bounds[0] - mm, bounds[1] - mm, bounds[2] + mm, bounds[3] + mm)
                if any(_segment_crosses_bounds(segment, expanded) for segment in segments):
                    continue
                if avoid_walls and wall_segments and any(
                    _segment_crosses_bounds(wseg, expanded) for wseg in wall_segments
                ):
                    continue
                leader = [] if room_label else _label_leader(anchor, bounds, occupied, segments)
                if leader is None:
                    continue
                c.saveState()
                if leader:
                    c.setStrokeColorRGB(0.25, 0.25, 0.25)
                    c.setLineWidth(0.15 * mm)
                    for start, end in leader:
                        c.line(*start, *end)
                    c.setFillColorRGB(0.25, 0.25, 0.25)
                    c.circle(*anchor, 0.35 * mm, fill=1, stroke=0)
                    segments.extend(leader)
                c.setFont(font, size)
                c.setFillColorRGB(0.1, 0.1, 0.1)
                baseline = bounds[3] - ascent
                for line in wrapped:
                    c.drawString(bounds[0], baseline, line)
                    baseline -= step
                c.restoreState()
                occupied.append(bounds)
                return
        if fallback_allowed is not None and fallback_allowed != allowed:
            return self._draw_plan_label(
                c, lines=lines, anchor=anchor, allowed=fallback_allowed, height_mm=height_mm,
                occupied=occupied, segments=segments, wall_segments=wall_segments,
            )
        raise RCPLayoutCapacityError(
            "RCP labels cannot fit readably; source needs a detail/continuation view: "
            f"lines={lines!r} height_mm={height_mm:g} allowed={allowed!r} "
            f"occupied={len(occupied)} segments={len(segments)}"
        )

    def _draw_ceiling_material_register(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float], finish_tags: dict[str, str],
    ) -> None:
        width, height = page_size
        left = SHEET_MARGIN_MM * mm
        font = _font()
        size = _paper_font_size(font, BODY_TEXT_MM)
        code_col = left + 32 * mm
        row_pitch = 8 * mm
        y = 0.
        for material, tag in finish_tags.items():
            lines = simpleSplit(material, font, size, width - left - code_col)
            if y - len(lines) * row_pitch < left:
                c.showPage()
                y = height - left - 10 * mm
                bold = _font(bold=True)
                c.setFont(bold, _paper_font_size(bold, ROOM_TEXT_MM))
                c.drawString(left, y, "E3 · CEILING MATERIAL REGISTER")
                y -= 12 * mm
                c.setFont(font, size)
                c.drawString(left, y, "PRELIMINARY · NOT FOR CONSTRUCTION")
                y -= row_pitch
                c.drawString(left, y, "Plan tag")
                c.drawString(code_col, y, "Specified material reference")
                y -= row_pitch
            c.drawString(left, y, tag)
            for line in lines:
                c.drawString(code_col, y, line)
                y -= row_pitch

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
    ) -> int | None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)

        margin = SHEET_MARGIN_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        draw_left = margin
        draw_right = page_w - margin
        draw_bottom = margin + tb_h + 25.0 * mm
        draw_top = page_h - margin - 40.0 * mm
        draw_w = draw_right - draw_left
        draw_h = draw_top - draw_bottom

        # Determine plan extents from room boundary vertices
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
        drawing_scale = select_plan_drawing_scale(
            (min_x * MM_PER_M, min_y * MM_PER_M,
             max_x * MM_PER_M, max_y * MM_PER_M),
            viewport_width_mm=draw_w / mm - 40.0,
            viewport_height_mm=draw_h / mm - 40.0,
        )
        plan_scale = MM_PER_M * mm / drawing_scale
        origin_x = draw_left + (draw_w - (max_x - min_x) * plan_scale) / 2.0
        origin_y = draw_bottom + (draw_h - (max_y - min_y) * plan_scale) / 2.0

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + (x_m - min_x) * plan_scale
            py = origin_y + (y_m - min_y) * plan_scale
            return px, py

        # Group room boundary vertices by room_id
        room_verts: dict[str, list[RoomBoundary]] = {}
        for v in geo.room_boundary_vertices:
            rid = getattr(v, "room_id", "default")
            if rid not in room_verts:
                room_verts[rid] = []
            room_verts[rid].append(v)

        for rid in room_verts:
            room_verts[rid].sort(key=lambda x: x.vertex_order)

        # Build a room lookup by id
        room_by_id: dict[str, dict[str, Any]] = {}
        for rm in input_data.rooms:
            rid_str = str(rm.get("id", ""))
            if rid_str:
                room_by_id[rid_str] = rm
        floor_ids = {str(room["id"]): floor.floor_id for floor in input_data.dxf_composition.floors
                     for room in floor.rooms} if input_data.dxf_composition else {}
        finishes = {identity: finish for identity, room in room_by_id.items()
                    if (finish := read_ceiling_finish(room, floor_ids.get(identity), spec_id=input_data.spec_id)) is not None}

        light_devices = [device for device in devices if _is_light(device)]
        switch_devices = [device for device in devices if _is_switch(device)]
        light_by_id = {str(device.id): device for device in light_devices}
        occupied = []
        for device in light_devices + switch_devices:
            x, y = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            occupied.append((x - 3 * mm, y - 3 * mm, x + 3 * mm, y + 3 * mm))
        control_segments = []
        for switch in switch_devices:
            controlled_ids = switch.properties.get("controlled_device_ids", [])
            if not isinstance(controlled_ids, list):
                continue
            for controlled_id in controlled_ids:
                light = light_by_id.get(str(controlled_id))
                if light is not None:
                    control_segments.append((_to_pdf(switch.x_mm / MM_PER_M, switch.y_mm / MM_PER_M),
                                             _to_pdf(light.x_mm / MM_PER_M, light.y_mm / MM_PER_M)))

        # Collect paper-space room boundary segments so fallback labels avoid
        # straddling dividing walls.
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

        # Reserve room labels before device leaders consume the shared space.
        room_label_regions: dict[str, tuple[PaperPoint, PaperBounds]] = {}
        for rid, verts in room_verts.items():
            if len(verts) < 3:
                continue

            # Draw room outline
            c.setStrokeColorRGB(0.2, 0.2, 0.2)
            c.setLineWidth(0.4)
            p = c.beginPath()
            px0, py0 = _to_pdf(verts[0].x_m, verts[0].y_m)
            p.moveTo(px0, py0)
            for v in verts[1:]:
                px, py = _to_pdf(v.x_m, v.y_m)
                p.lineTo(px, py)
            p.close()
            c.drawPath(p, fill=0, stroke=1)

            # Determine room name from input_data.rooms by matching room_id
            rm_match = room_by_id.get(str(rid))
            room_name = str((rm_match or {}).get("name") or "Room name needs input")

            # Label room
            cx = sum(v.x_m for v in verts) / len(verts)
            cy = sum(v.y_m for v in verts) / len(verts)
            cpx, cpy = _to_pdf(cx, cy)
            room_left, room_bottom = _to_pdf(min(v.x_m for v in verts), min(v.y_m for v in verts))
            room_right, room_top = _to_pdf(max(v.x_m for v in verts), max(v.y_m for v in verts))
            label_area = (room_left, room_bottom, room_right, room_top)
            room_label_regions[rid] = ((cpx, cpy), label_area)
            finish = finishes.get(str(rid))
            finish_label = f"CLG {finish.height_mm / 1000:.2f}m · {finish_tags[finish.material_ref]}" if finish else ""
            self._draw_plan_label(c, lines=[room_name, finish_label] if finish else [room_name], anchor=(cpx, cpy), allowed=label_area,
                                  height_mm=ROOM_TEXT_MM, occupied=occupied,
                                  segments=control_segments, room_label=True,
                                  fallback_allowed=(draw_left, draw_bottom, draw_right, draw_top))

        for rid, ((cpx, cpy), label_area) in room_label_regions.items():
            room_lights = [
                device
                for device in light_devices
                if str(device.room_id or "") == str(rid)
            ]
            for device in room_lights:
                fpx, fpy = _to_pdf(
                    device.x_mm / MM_PER_M,
                    device.y_mm / MM_PER_M,
                )
                c.setFillColorRGB(0.95, 0.85, 0.2)
                c.setStrokeColorRGB(0.3, 0.3, 0.1)
                c.setLineWidth(0.4)
                c.circle(fpx, fpy, 3.0 * mm, fill=1, stroke=1)
                self._draw_plan_label(c, lines=["Lighting fixture", device.label or "UNNAMED SOURCE",
                                               str(device.circuit_id or "CIRCUIT NEEDS INPUT")],
                                      anchor=(fpx, fpy), allowed=label_area, height_mm=BODY_TEXT_MM,
                                      occupied=occupied, segments=control_segments,
                                      fallback_allowed=(draw_left, draw_bottom, draw_right, draw_top))

            if not room_lights:
                self._draw_plan_label(c, lines=["LIGHTING PLACEMENT NEEDS DATA"],
                                      anchor=(cpx, cpy), allowed=label_area, height_mm=BODY_TEXT_MM,
                                      occupied=occupied, segments=control_segments)

            room_switches = [
                device
                for device in switch_devices
                if str(device.room_id or "") == str(rid)
            ]
            for switch in room_switches:
                spx, spy = _to_pdf(
                    switch.x_mm / MM_PER_M,
                    switch.y_mm / MM_PER_M,
                )
                c.setFillColorRGB(0.3, 0.3, 0.3)
                c.setLineWidth(0.3)
                p = c.beginPath()
                p.moveTo(spx, spy)
                p.lineTo(spx - 2.0 * mm, spy - 3.0 * mm)
                p.lineTo(spx + 2.0 * mm, spy - 3.0 * mm)
                p.close()
                c.drawPath(p, fill=1, stroke=1)
                self._draw_plan_label(c, lines=["Switch", switch.label or "UNNAMED SOURCE"],
                                      anchor=(spx, spy), allowed=label_area, height_mm=BODY_TEXT_MM,
                                      occupied=occupied, segments=control_segments,
                                      fallback_allowed=(draw_left, draw_bottom, draw_right, draw_top),
                                      wall_segments=room_wall_segments)

                properties = (
                    switch.properties if isinstance(switch.properties, dict) else {}
                )
                controlled_ids = properties.get("controlled_device_ids", [])
                if not isinstance(controlled_ids, list):
                    controlled_ids = []
                for controlled_id in controlled_ids:
                    controlled = light_by_id.get(str(controlled_id))
                    if controlled is None:
                        continue
                    lpx, lpy = _to_pdf(
                        controlled.x_mm / MM_PER_M,
                        controlled.y_mm / MM_PER_M,
                    )
                    c.setStrokeColorRGB(0.35, 0.35, 0.35)
                    c.setLineWidth(0.2)
                    c.setDash(1, 2)
                    c.line(spx, spy, lpx, lpy)
                    c.setDash()

        all_source_devices = {str(device.id): device for device in input_data.dxf_composition.devices} if input_data.dxf_composition else {}
        for device in devices:
            if not device.properties.get("stair_shaft_id"):
                continue
            px, py = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            c.setStrokeColorRGB(.2, .2, .2)
            c.setFillColorRGB(.95, .85, .2) if _is_light(device) else c.setFillColorRGB(.3, .3, .3)
            c.setLineWidth(.4)
            if _is_light(device):
                c.circle(px, py, 3 * mm, fill=1, stroke=1)
            else:
                symbol = c.beginPath()
                symbol.moveTo(px, py)
                symbol.lineTo(px - 2 * mm, py - 3 * mm)
                symbol.lineTo(px + 2 * mm, py - 3 * mm)
                symbol.close()
                c.drawPath(symbol, fill=1, stroke=1)
            lines = ["Lighting fixture" if _is_light(device) else "Switch", device.label or "UNNAMED SOURCE"]
            if _is_switch(device):
                for target_id in device.properties["controlled_device_ids"]:
                    target = all_source_devices[str(target_id)]
                    if target.floor_number != floor_number:
                        lines.append(f"TO {target.label} / FLOOR {target.floor_number}")
                    else:
                        tx, ty = _to_pdf(target.x_mm / MM_PER_M, target.y_mm / MM_PER_M)
                        c.setDash(1, 2)
                        c.line(px, py, tx, ty)
                        c.setDash()
            self._draw_plan_label(c, lines=lines, anchor=(px, py),
                                  allowed=(draw_left, draw_bottom, draw_right, draw_top),
                                  height_mm=BODY_TEXT_MM, occupied=occupied, segments=control_segments)

        # Legend
        if finishes:
            from shapely.geometry import LineString, box
            from shapely.ops import unary_union

            # Clip decorative grid ink around actual placed text/symbol boxes.
            masks = unary_union([box(a-mm*.5, b-mm*.5, d+mm*.5, e+mm*.5) for a, b, d, e in occupied])
            c.setLineWidth(.13 * mm)
            c.setStrokeColorRGB(.55, .55, .55)
            for rid, finish in finishes.items():
                points = [(v.x_m * MM_PER_M, v.y_m * MM_PER_M) for v in room_verts.get(rid, [])]
                if not points:
                    continue
                for start, end in finish_grid_segments(finish, points):
                    ink = LineString((_to_pdf(start[0]/MM_PER_M, start[1]/MM_PER_M),
                                      _to_pdf(end[0]/MM_PER_M, end[1]/MM_PER_M))).difference(masks)
                    for part in (ink.geoms if hasattr(ink, "geoms") else (ink,)):
                        if part.geom_type == "LineString" and part.length > 1e-8:
                            c.line(*part.coords[0], *part.coords[-1])
        legend_x = draw_left + 5.0 * mm
        legend_y = margin + tb_h + 20.0 * mm
        c.setFont(_font(), _paper_font_size(_font(), BODY_TEXT_MM))
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(legend_x, legend_y, "Lighting fixture / switch - source-linked positions")
        c.drawString(
            legend_x,
            legend_y - 14.0 * mm,
            "CEILING FINISH / GRID NOT SPECIFIED - NO GRID ASSUMED" if set(room_by_id) - set(finishes) else
            "CEILING FINISHES - SEE CF TAGS AND MATERIAL REGISTER",
        )
        c.drawString(
            legend_x,
            legend_y - 7.0 * mm,
            "Host wall, mounting, lumen and ceiling specification require engineer review",
        )

        # Title block
        self._draw_title_block(
            c,
            page_size,
            input_data,
            audit_tag,
            f"LIGHTING RCP - LEVEL {floor_number}" if floor_number is not None else "LIGHTING RCP - LEVEL NEEDS INPUT",
            sheet_index,
            sheet_count,
            source_status=source_status,
            drawing_scale=drawing_scale,
        )

        # Info text
        c.setFont(_font(), _paper_font_size(_font(), BODY_TEXT_MM))
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm,
            20.0 * mm,
            f"SCAFFOLD / SCALE 1:{drawing_scale} / SEE TITLE AND SOURCE GAPS",
        )

        # Watermarks
        self._draw_source_status_watermark(c, page_size, source_status)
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
                input_data.project_name
                or input_data.project_code
                or "SCAFFOLD PROJECT",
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
