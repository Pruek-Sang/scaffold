"""Source-driven door and window schedule workbooks.

The schedules consume the materialized opening geometry shared with the
floor-plan DXF. They never infer rows from room counts or BOQ fallbacks.
"""

from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass
from typing import Any

from openpyxl import Workbook
from app.services.generators.xlsx_design_system import apply_xlsx_design_system
from app.services.generators.xlsx_formula_cache import cache_formula_results
from app.services.generators.workbook_serialization import write_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)


_HEADER_FILL = PatternFill("solid", fgColor="D9E1E8")
_SUBHEADER_FILL = PatternFill("solid", fgColor="F2F5F8")
_TITLE_FONT = Font(name="Sarabun", bold=True, size=16, color="111827")
_HEADER_FONT = Font(name="Sarabun", bold=True, size=10, color="111827")
_BODY_FONT = Font(name="Sarabun", size=10, color="111827")
_BORDER = Border(
    left=Side(style="thin", color="111827"),
    right=Side(style="thin", color="111827"),
    top=Side(style="thin", color="111827"),
    bottom=Side(style="thin", color="111827"),
)


@dataclass(frozen=True)
class _ScheduleSpec:
    document_code: str
    document_name: str
    sheet_name: str
    opening_type: str
    tag_prefix: str


@dataclass(frozen=True)
class _OpeningRow:
    tag: str
    type_mark: str
    opening_id: str
    floor_number: int
    room_name: str
    host_wall: str
    subtype: str
    width_mm: float
    height_mm: float
    sill_height_mm: float
    position_along_wall_mm: float
    swing: str
    source_status: str
    opens_into: str
    hand: str


class DoorWindowScheduleGenerator(BaseGenerator):
    """Generate A3/A4 workbooks from the DesignRun opening source."""

    _SPECS: dict[str, _ScheduleSpec] = {
        "A3": _ScheduleSpec("A3", "Door Schedule", "DOOR-SCHEDULE", "door", "D"),
        "A4": _ScheduleSpec("A4", "Window Schedule", "WINDOW-SCHEDULE", "window", "W"),
    }

    def __init__(self, document_code: str) -> None:
        try:
            self._spec = self._SPECS[document_code]
        except KeyError as exc:
            raise ValueError(f"Unknown door/window schedule code: {document_code}") from exc

    def document_code(self) -> str:
        return self._spec.document_code

    def document_name(self) -> str:
        return self._spec.document_name

    def file_format(self) -> str:
        return "xlsx"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        lineage = required_generator_lineage(input_data)
        rows = self._collect_rows(input_data)
        if not rows:
            raise ValueError(
                f"{self._spec.document_code} requires materialized "
                f"{self._spec.opening_type} opening geometry; no matching openings found"
            )

        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = self._spec.sheet_name
        worksheet.sheet_properties.tabColor = "5B9BD5"
        self._write_schedule(worksheet, rows, header)
        apply_xlsx_design_system(
            worksheet,
            header_row=5,
            preserve_widths=True,
            title_rows=(1,),
            landscape=True,
        )
        # Fourteen columns scaled to an A4 sheet leave the opening marks too small to read.
        worksheet.page_setup.paperSize = worksheet.PAPERSIZE_A3
        self._write_metadata(workbook, rows, lineage, header)

        content_buffer = io.BytesIO()
        write_workbook(workbook, content_buffer)
        content = cache_formula_results(content_buffer.getvalue(), {worksheet.title: {f"F{6 + len(rows)}": len(rows)}})
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                **lineage,
                "opening_count": len(rows),
                "opening_ids": [row.opening_id for row in rows],
                "source_model": "dxf_composition.openings",
                "source_status": self._aggregate_source_status(rows),
            },
        )

    def _collect_rows(self, input_data: GeneratorInput) -> list[_OpeningRow]:
        composition = input_data.dxf_composition
        if composition is None:
            raise ValueError(
                f"{self._spec.document_code} requires dxf_composition opening geometry"
            )

        from app.services.opening_register import (
            classify_openings,
            door_hand,
            opening_marks,
            opening_numbers,
            opening_schedule_type,
        )
        collected: list[dict[str, Any]] = []
        for floor in composition.floors:
            rooms_by_id = {str(room.get("id")): room for room in floor.rooms}
            walls_by_id = {
                str(wall.get("id")): self._wall_label(floor.floor_number, wall, index)
                for index, wall in enumerate(floor.wall_segments, start=1)
            }
            walls = {str(wall.get("id")): wall for wall in floor.wall_segments}
            for opening in classify_openings(floor.openings, floor.rooms):
                if str(opening.get("opening_type", "")).lower() != self._spec.opening_type:
                    continue
                opening_id = str(opening.get("id") or "")
                if not opening_id:
                    raise ValueError(
                        f"{self._spec.document_code} opening is missing its source id"
                    )
                key = opening_schedule_type(opening)
                if key is None:
                    continue
                room = rooms_by_id.get(str(opening.get("room_id")))
                host_wall_id = str(opening.get("host_wall_segment_id") or "")
                side, direction = str(opening.get("swing_side") or ""), str(opening.get("swing_direction") or "")
                hinged = side in {"left", "right"} and direction in {"inward", "outward"}
                into = rooms_by_id.get(str(opening.get("connects_to_room_id"))) if direction == "outward" else room
                collected.append(
                    {
                        "opening_id": opening_id,
                        "floor_number": floor.floor_number,
                        "room_name": str(room.get("name")) if room else "UNASSIGNED",
                        "host_wall": walls_by_id.get(host_wall_id, "UNASSIGNED"),
                        "subtype": str(opening.get("opening_subtype") or "unspecified"),
                        "width_mm": self._positive_dimension(opening, "width_mm", opening_id),
                        "height_mm": self._positive_dimension(opening, "height_mm", opening_id),
                        "sill_height_mm": float(opening.get("sill_height_mm") or 0.0),
                        "position_along_wall_mm": float(
                            opening.get("position_along_wall_mm") or 0.0
                        ),
                        "swing": self._swing_label(opening),
                        "source_status": str(
                            opening.get("source_status")
                            or opening.get("status")
                            or "needs_data"
                        ),
                        "requested_tag": self._requested_tag(opening),
                        "type_key": key,
                        "centre": self._centre(walls.get(host_wall_id) or {}, opening),
                        "opens_into": str(into["name"]) if hinged and into and into.get("name") else "-",
                        "hand": {"left": "ซ้าย", "right": "ขวา"}[door_hand(side, direction)] if hinged else "-",
                    }
                )

        # The same numbers as the plans of A-11 and the lintel table of A-24.
        numbers = opening_numbers({
            item["opening_id"]: (self._spec.opening_type, int(item["floor_number"]),
                                 item["centre"][0], item["centre"][1]) for item in collected})
        collected.sort(key=lambda item: numbers[item["opening_id"]])
        marks = opening_marks([row["type_key"] for row in collected])
        requested_tags = [item["requested_tag"] for item in collected if item["requested_tag"]]
        if len(requested_tags) != len(set(requested_tags)):
            raise ValueError(f"{self._spec.document_code} contains duplicate schedule_tag values")
        rows: list[_OpeningRow] = []
        for item in collected:
            tag = item["requested_tag"] or numbers[item["opening_id"]]
            rows.append(
                _OpeningRow(
                    tag=str(tag),
                    type_mark=marks[item["type_key"]],
                    opening_id=str(item["opening_id"]),
                    floor_number=int(item["floor_number"]),
                    room_name=str(item["room_name"]),
                    host_wall=str(item["host_wall"]),
                    subtype=str(item["subtype"]),
                    width_mm=float(item["width_mm"]),
                    height_mm=float(item["height_mm"]),
                    sill_height_mm=float(item["sill_height_mm"]),
                    position_along_wall_mm=float(item["position_along_wall_mm"]),
                    swing=str(item["swing"]),
                    source_status=str(item["source_status"]),
                    opens_into=str(item["opens_into"]),
                    hand=str(item["hand"]),
                )
            )
        return rows

    def _write_schedule(
        self,
        worksheet: Any,
        rows: list[_OpeningRow],
        header: dict[str, Any],
    ) -> None:
        worksheet.merge_cells("A1:N1")
        title = worksheet["A1"]
        title.value = self.document_name().upper()
        title.font = _TITLE_FONT
        title.fill = _HEADER_FILL
        title.alignment = Alignment(horizontal="center", vertical="center")
        worksheet.row_dimensions[1].height = 26

        project_values = (
            ("PROJECT", header["project_name"]),
            ("PROJECT CODE", header["project_code"]),
            ("DOCUMENT", self.document_code()),
            ("SPEC VERSION", header["spec_version"]),
        )
        for column, (label, value) in enumerate(project_values, start=1):
            label_cell = worksheet.cell(row=3, column=column * 3 - 2, value=label)
            label_cell.font = _HEADER_FONT
            label_cell.fill = _SUBHEADER_FILL
            label_cell.border = _BORDER
            value_cell = worksheet.cell(row=3, column=column * 3 - 1, value=value)
            value_cell.font = _BODY_FONT
            value_cell.border = _BORDER
            value_cell.alignment = Alignment(vertical="center", wrap_text=True)
            worksheet.merge_cells(
                start_row=3,
                start_column=column * 3 - 1,
                end_row=3,
                end_column=column * 3,
            )

        columns = (
            "เลขบาน",
            "Floor",
            "Room",
            "Host Wall",
            "Type",
            "Width (mm)",
            "Height (mm)",
            "Sill (mm)",
            "Position (mm)",
            "Swing",
            "Source Status",
            "ชนิดตามแปลน",
            "เปิดเข้าห้อง",
            "มือบาน (มองจากด้านที่บานเปิดเข้าหา)",
        )
        for column, label in enumerate(columns, start=1):
            cell = worksheet.cell(row=5, column=column, value=label)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.border = _BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        subtypes = {
            "single_swing": "บานเปิดเดี่ยว (Single Swing)",
            "entry_single_swing": "บานเปิดเดี่ยวทางเข้า (Entry Single Swing)",
            "sliding": "บานเลื่อน (Sliding)",
        }
        for row_number, row in enumerate(rows, start=6):
            values = (
                row.tag,
                row.floor_number,
                row.room_name,
                row.host_wall,
                subtypes.get(row.subtype, row.subtype.replace("_", " ").title()),
                row.width_mm,
                row.height_mm,
                row.sill_height_mm,
                row.position_along_wall_mm,
                row.swing,
                row.source_status.replace("_", " ").title(),
                row.type_mark,
                row.opens_into,
                row.hand,
            )
            for column, value in enumerate(values, start=1):
                cell = worksheet.cell(row=row_number, column=column, value=value)
                cell.font = _BODY_FONT
                cell.border = _BORDER
                cell.alignment = Alignment(vertical="center", wrap_text=column in {3, 5, 10, 11, 13})
                if column in {6, 7, 8, 9}:
                    cell.number_format = "#,##0"

        total_row = 6 + len(rows)
        worksheet.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=5)
        total_label = worksheet.cell(row=total_row, column=1, value="TOTAL OPENINGS")
        total_label.font = _HEADER_FONT
        total_label.fill = _SUBHEADER_FILL
        total_label.border = _BORDER
        total_label.alignment = Alignment(horizontal="right")
        total_count = worksheet.cell(
            row=total_row,
            column=6,
            value=f"=COUNTA(A6:A{total_row - 1})",
        )
        total_count.font = _HEADER_FONT
        total_count.fill = _SUBHEADER_FILL
        total_count.border = _BORDER
        total_count.alignment = Alignment(horizontal="center")

        worksheet.freeze_panes = "A6"
        worksheet.auto_filter.ref = f"A5:N{5 + len(rows)}"
        worksheet.row_dimensions[3].height = 36
        worksheet.row_dimensions[5].height = 48
        for i in range(6, total_row):
            worksheet.row_dimensions[i].height = 40
            worksheet.cell(i, 2).number_format = "0"
        total_count.number_format = "0"
        widths = (14, 11, 22, 24, 26, 12, 12, 11, 14, 16, 16, 14, 21, 21)
        for column, width in enumerate(widths, start=1):
            worksheet.column_dimensions[chr(64 + column)].width = width
        worksheet.sheet_view.showGridLines = False

    def _write_metadata(
        self,
        workbook: Workbook,
        rows: list[_OpeningRow],
        lineage: dict[str, str],
        header: dict[str, Any],
    ) -> None:
        worksheet = workbook.create_sheet("metadata")
        worksheet.sheet_state = "hidden"
        metadata = {
            **lineage,
            "document_code": self.document_code(),
            "audit_tag": str(header["audit_tag"]),
            "generated_at": str(header["generated_at"]),
            "source_model": "dxf_composition.openings",
            "opening_type": self._spec.opening_type,
            "opening_count": str(len(rows)),
            "opening_ids": json.dumps([row.opening_id for row in rows]),
            "opening_type_marks": json.dumps({row.opening_id: row.type_mark for row in rows}, sort_keys=True),
            "source_status": self._aggregate_source_status(rows),
        }
        for row_number, (key, value) in enumerate(metadata.items(), start=1):
            worksheet.cell(row=row_number, column=1, value=key)
            worksheet.cell(row=row_number, column=2, value=value)

    @staticmethod
    def _positive_dimension(opening: dict[str, Any], field: str, opening_id: str) -> float:
        raw_value = opening.get(field)
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float, str)):
            raise ValueError(f"Opening {opening_id} has invalid {field}")
        try:
            value = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Opening {opening_id} has invalid {field}") from exc
        if value <= 0:
            raise ValueError(f"Opening {opening_id} must have positive {field}")
        return value

    @staticmethod
    def _wall_label(floor_number: int, wall: dict[str, Any], index: int) -> str:
        raw_type = str(wall.get("wall_type_code") or "WALL").strip().lower()
        segment_order = int(wall.get("segment_order") or index)
        if "brick" in raw_type and "150" in raw_type:
            wall_desc = "ผนังก่ออิฐ 150 มม."
        elif "brick" in raw_type and "100" in raw_type:
            wall_desc = "ผนังก่ออิฐ 100 มม."
        elif "aac" in raw_type or "lightweight" in raw_type:
            wall_desc = "ผนังอิฐมวลเบา"
        elif "rc" in raw_type or "concrete" in raw_type:
            wall_desc = "ผนัง ค.ส.ล."
        elif "partition" in raw_type or "drywall" in raw_type:
            wall_desc = "ผนังเบา"
        else:
            wall_desc = "ผนัง"
        return f"ชั้น {floor_number} · {wall_desc} ด้าน {segment_order}"

    @staticmethod
    def _centre(wall: dict[str, Any], opening: dict[str, Any]) -> tuple[float, float]:
        """Centre of the opening in plan. A source without wall coordinates is ordered along its wall."""
        middle = float(opening.get("position_along_wall_mm") or 0) + float(opening.get("width_mm") or 0) / 2
        values = [wall.get(key) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm")]
        if any(value is None for value in values):
            return middle, 0.0
        ax, ay, bx, by = (float(value) for value in values if value is not None)
        length = math.dist((ax, ay), (bx, by)) or 1.0
        return ax + (bx - ax) * middle / length, ay + (by - ay) * middle / length

    @staticmethod
    def _swing_label(opening: dict[str, Any]) -> str:
        direction = opening.get("swing_direction")
        side = opening.get("swing_side")
        return " ".join(str(value) for value in (direction, side) if value) or "N/A"

    def _requested_tag(self, opening: dict[str, Any]) -> str | None:
        properties = opening.get("properties")
        raw_tag = properties.get("schedule_tag") if isinstance(properties, dict) else None
        if raw_tag is None:
            return None
        tag = str(raw_tag).strip().upper()
        if not tag.startswith(self._spec.tag_prefix):
            raise ValueError(
                f"Opening {opening.get('id')} schedule_tag '{tag}' does not match "
                f"{self._spec.opening_type} prefix {self._spec.tag_prefix}"
            )
        return tag

    @staticmethod
    def _aggregate_source_status(rows: list[_OpeningRow]) -> str:
        statuses = {row.source_status for row in rows}
        if statuses <= {"verified", "engineer_verified"}:
            return "verified"
        if "needs_data" in statuses:
            return "needs_data"
        return "preliminary"
