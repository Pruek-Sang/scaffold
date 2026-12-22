"""Measured paper-mm schedules from the frozen sanitary drawing composition.

No engineering values or catalog choices are inferred here. A source fixture
is already a singular instance; grouped quantities must be expanded upstream.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
import math
from typing import Any, Literal, Mapping, Sequence
import uuid

from app.services.generators.cad_font_profile import canonical_cad_font

from app.services.generators.cad_package_contract import paper_source_status_label
from app.services.generators.sanitary_annotation_layout import fixture_display_name

PROFILE = "SCAFFOLD-SANITARY-SCHEDULE-A3/1"
MODEL_PER_PAPER_MM = 100.0
BODY_LEFT, BODY_RIGHT, BODY_BOTTOM, BODY_TOP = 11.0, 409.0, 79.0, 286.0
TEXT_HEIGHT = 2.5
LINE_HEIGHT_FACTOR = 1.7


@dataclass(frozen=True)
class ScheduleColumn:
    field: str
    heading: str
    width: float
    numeric: bool = False


FIXTURE_COLUMNS = (
    ScheduleColumn("FIXTURE ID", "Fixture reference", 35),
    ScheduleColumn("TYPE", "Fixture name", 42),
    ScheduleColumn("FL", "Floor", 12, True),
    ScheduleColumn("ROOM", "Room", 65),
    ScheduleColumn("CATALOG", "Catalog selection", 80),
    ScheduleColumn("QTY", "Qty", 12, True),
    ScheduleColumn("D/S/V mm", "Drain / supply / vent (mm)", 48, True),
    ScheduleColumn("DFU", "DFU", 18, True),
    ScheduleColumn("WSFU", "WSFU", 18, True),
    ScheduleColumn("STATUS", "Source status", 68),
)
ROUTE_COLUMNS = (
    ScheduleColumn("PIPE ID", "Pipe reference", 35),
    ScheduleColumn("SYSTEM", "System", 55),
    ScheduleColumn("FL", "Floor", 12, True),
    ScheduleColumn("DN mm", "DN (mm)", 20, True),
    ScheduleColumn("SLOPE", "Slope (%)", 22, True),
    ScheduleColumn("FLOW", "Flow direction", 70),
    ScheduleColumn("MAT", "Material", 70),
    ScheduleColumn("STATUS", "Source status", 114),
)


@dataclass(frozen=True)
class ScheduleRow:
    source_id: str
    id_key: str
    values: tuple[str, ...]
    markers: tuple[str, ...]


@dataclass(frozen=True)
class ScheduleCell:
    x: float
    top: float
    width: float
    height: float
    lines: tuple[str, ...]
    field: str
    markers: tuple[str, ...] = ()
    alignment: Literal["left", "center"] = "left"
    text_height: float = TEXT_HEIGHT
    border: bool = True


@dataclass(frozen=True)
class SchedulePage:
    sheet_id: str
    model_kind: str
    title: str
    cells: tuple[ScheduleCell, ...]
    page_number: int
    page_count: int
    gap_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SanitarySchedulePresentation:
    profile: str
    source_model_hash: str
    pages: tuple[SchedulePage, ...]


def _rows(value: object) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, (list, tuple)) else []


def _number(value: object, *, connection: bool = False) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Invalid sanitary schedule number: {value!r}")
    if value == 0:
        return "-" if connection else "0"
    text = format(Decimal(str(value)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def catalog_display(value: object) -> str:
    if not value:
        return "Selection pending"
    text = str(value)
    try:
        uuid.UUID(text)
    except ValueError:
        return text
    # A database identifier is not a human product name. Preserve it in XDATA.
    return "Selected; name pending"


def schedule_rows(payload: Mapping[str, Any]) -> tuple[tuple[ScheduleRow, ...], tuple[ScheduleRow, ...]]:
    composition = payload.get("composition", {})
    if not isinstance(composition, Mapping):
        raise ValueError("Sanitary schedules require a drawing composition")
    room_names = {str(room["id"]): str(room.get("name") or room.get("room_type") or "")
                  for floor in _rows(composition.get("floors")) for room in _rows(floor.get("rooms"))
                  if room.get("id")}
    fixtures, routes = [], []
    for fixture in _rows(composition.get("fixtures")):
        fixture_id = str(fixture.get("fixture_id") or fixture.get("plumbing_fixture_id") or fixture.get("id") or "")
        room_id = str(fixture.get("room_id") or "")
        source = fixture.get("source_ref", {})
        reference = str(source.get("display_id") or "") if isinstance(source, Mapping) else ""
        if not fixture_id or not reference:
            raise ValueError(f"Fixture {fixture_id} has no model-owned display reference")
        sizes = "/".join(_number(fixture.get(key), connection=True)
                         for key in ("drain_size_mm", "supply_size_mm", "vent_size_mm"))
        if fixture.get("quantity", 1) != 1 or isinstance(fixture.get("quantity"), bool):
            raise ValueError(f"Fixture {fixture_id} is not a singular source instance")
        fixtures.append(ScheduleRow(fixture_id, "fixture_id", (
            reference, fixture_display_name(str(fixture.get("fixture_type") or "")),
            _number(fixture.get("floor_number")), room_names.get(room_id) or "Room source pending",
            catalog_display(fixture.get("catalog_ref")), "1", sizes,
            _number(fixture.get("dfu")), _number(fixture.get("wsfu")),
            paper_source_status_label(fixture.get("source_status")),
        ), (f"fixture_id={fixture_id}", f"room_id={room_id}", f"display_id={reference}",
            f"fixture_type={fixture.get('fixture_type', '')}", f"catalog_ref={fixture.get('catalog_ref') or ''}",
            f"connection_sizes_mm={sizes}", f"dfu={fixture.get('dfu')}", f"wsfu={fixture.get('wsfu')}")))
    system_names = {"supply": "Cold-water pipe", "supply_cold": "Cold-water pipe", "cold_water": "Cold-water pipe",
                    "supply_hot": "Hot-water pipe", "hot_water": "Hot-water pipe", "soil": "Soil pipe",
                    "drain": "Drainage pipe", "drainage": "Drainage pipe", "waste": "Waste pipe", "vent": "Vent pipe"}
    for route in _rows(composition.get("routes")):
        route_id = str(route.get("source_route_id") or route.get("route_id") or "")
        source = route.get("source_ref", {})
        reference = str(source.get("display_id") or "") if isinstance(source, Mapping) else ""
        if not route_id or not reference:
            raise ValueError(f"Route {route_id} has no model-owned display reference")
        system = str(route.get("route_type") or "")
        slope = route.get("slope_percent")
        routes.append(ScheduleRow(route_id, "route_id", (
            reference, system_names.get(system, system.replace("_", " ").title()),
            _number(route.get("floor_number")), _number(route.get("diameter_mm")),
            _number(slope), str(route.get("direction_label") or "Direction source pending"),
            str(route.get("material") or "Material source pending"), paper_source_status_label(route.get("source_status")),
        ), (f"route_id={route_id}", f"display_id={reference}", f"route_type={system}",
            f"slope_percent={'' if slope is None else slope}", f"direction_label={route.get('direction_label') or ''}")))
    for rows in (fixtures, routes):
        if len({row.source_id for row in rows}) != len(rows) or len({row.values[0] for row in rows}) != len(rows):
            raise ValueError("Sanitary schedule source contains duplicate identities or references")
    return tuple(fixtures), tuple(routes)


def _wrap(text: str, width: float, height: float) -> tuple[str, ...]:
    font = canonical_cad_font(height)
    available = width - 2.0
    lines = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if font.text_width(candidate) <= available:
                line = candidate
                continue
            if line:
                lines.append(line)
            line = ""
            # Preserve long catalog tokens without ellipsis or compressed glyphs.
            for character in word:
                if font.text_width(line + character) > available:
                    if not line:
                        raise ValueError(f"Sanitary schedule glyph cannot fit: {character!r}")
                    lines.append(line)
                    line = ""
                line += character
        lines.append(line)
    return tuple(lines)


def _row_cells(top: float, columns: Sequence[ScheduleColumn], values: Sequence[str],
               markers: tuple[str, ...], *, header: bool = False) -> tuple[list[ScheduleCell], float]:
    lines = [_wrap(value, column.width, TEXT_HEIGHT) for column, value in zip(columns, values, strict=True)]
    if not header:
        for column, content in zip(columns, lines, strict=True):
            if column.numeric and len(content) != 1:
                raise ValueError(f"Sanitary schedule {column.field} must fit on a single line at readable size: {markers}")
    height = max(9.0, max(len(line) for line in lines) * TEXT_HEIGHT * LINE_HEIGHT_FACTOR + 2.0)
    if height > BODY_TOP - BODY_BOTTOM - 60.0:
        raise ValueError(f"Sanitary schedule row cannot fit at readable size: {markers}")
    x = BODY_LEFT
    cells = []
    for column, content in zip(columns, lines, strict=True):
        cells.append(ScheduleCell(x, top, column.width, height, content, column.field,
                                 markers, "center" if header or column.numeric else "left"))
        x += column.width
    return cells, top - height


def _pages(base_id: str, kind: str, title: str, columns: Sequence[ScheduleColumn],
           rows: Sequence[ScheduleRow], note: str, gap_codes: tuple[str, ...]) -> list[SchedulePage]:
    note_lines = _wrap(note, BODY_RIGHT - BODY_LEFT, TEXT_HEIGHT)
    note_height = len(note_lines) * TEXT_HEIGHT * LINE_HEIGHT_FACTOR + 4.0
    limit = BODY_BOTTOM + note_height + 4.0
    pages: list[SchedulePage] = []

    def heading() -> tuple[list[ScheduleCell], float]:
        cells = [ScheduleCell(BODY_LEFT, BODY_TOP, BODY_RIGHT - BODY_LEFT, 12,
                              (title,), "SCHEDULE_TITLE", text_height=3.5, border=False)]
        header, next_y = _row_cells(BODY_TOP - 14, columns, [column.heading for column in columns],
                                    ("header=true",), header=True)
        return [*cells, *header], next_y

    def finish(cells: list[ScheduleCell]) -> None:
        cells.append(ScheduleCell(BODY_LEFT, BODY_BOTTOM + note_height, BODY_RIGHT - BODY_LEFT,
                                  note_height, note_lines, "SCHEDULE_NOTE", border=False))
        number = len(pages) + 1
        sheet_id = base_id if number == 1 else f"{base_id}-{number:02d}"
        pages.append(SchedulePage(sheet_id, kind, title, tuple(cells), number, 0, gap_codes))

    cells, y = heading()
    for row_number, row in enumerate(rows, 1):
        markers = (*row.markers, f"schedule_row={row_number}")
        candidate, next_y = _row_cells(y, columns, row.values, markers)
        if next_y < limit:
            finish(cells)
            cells, y = heading()
            candidate, next_y = _row_cells(y, columns, row.values, markers)
        if next_y < limit:
            raise ValueError(f"Sanitary schedule source row needs a larger declared sheet: {row.source_id}")
        cells.extend(candidate)
        y = next_y
    if not rows:
        cells.append(ScheduleCell(BODY_LEFT, y, BODY_RIGHT - BODY_LEFT, 10,
                                  ("No source items in this schedule",), "SCHEDULE_EMPTY", border=False))
    finish(cells)
    return [replace(page, page_count=len(pages)) for page in pages]


def _route_note(takeoff: Mapping[str, Any] | None) -> str:
    if takeoff is None:
        return ("Endpoint identities, plan / vertical / installed takeoff lengths and BOQ basis need source verification. "
                "Do not measure pipe quantities from this NTS schedule or riser diagram.")
    return (f"{takeoff['route_count']} XYZ centreline lengths, {takeoff['length_m']:.3f} m in total, reconcile with the "
            "provisional BOQ rows. The rate ASSUMES a 10% material allowance. Order lengths and site levels are pending. "
            "Do not measure pipe quantities from this NTS schedule or riser diagram.")


def build_sanitary_schedule_presentation(
    payload: Mapping[str, Any], *, route_takeoff: Mapping[str, Any] | None = None,
) -> SanitarySchedulePresentation:
    """`route_takeoff` is the evidence of a closed takeoff gap. Without it the original warning stays."""
    fixtures, routes = schedule_rows(payload)
    if route_takeoff is not None and route_takeoff["route_count"] != len(routes):
        raise ValueError("Sanitary takeoff evidence covers a different route inventory")
    catalog_pending = any(row.values[4] in {"Selection pending", "Selected; name pending"} for row in fixtures)
    room_pending = any(row.values[3] == "Room source pending" for row in fixtures)
    fixture_gaps = tuple(code for code, pending in (
        ("SANITARY_CATALOG_NAME_SOURCE_GAP", catalog_pending), ("SANITARY_FIXTURE_ROOM_SOURCE_GAP", room_pending)
    ) if pending)
    pages = _pages("P-601", "fixture_schedule", "FIXTURE SCHEDULE", FIXTURE_COLUMNS, fixtures,
                   "Each row is one source fixture instance. Pending catalog selections are not product or price approvals.",
                   fixture_gaps)
    pages.extend(_pages("P-602", "pipe_route_schedule", "PIPE ROUTE SCHEDULE", ROUTE_COLUMNS, routes,
        _route_note(route_takeoff),
        ("SANITARY_ROUTE_TAKEOFF_SOURCE_GAP",) if routes and route_takeoff is None else ()))
    return SanitarySchedulePresentation(PROFILE, str(payload.get("model_hash") or ""), tuple(pages))
