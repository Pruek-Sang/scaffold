"""Generate a source-traceable AutoLISP helper for SCAFFOLD floor plans.

The DXF export remains the canonical CAD deliverable.  This helper consumes
the same room geometry sources and provides repeatable setup, draw, label,
dimension, and zoom commands for an engineer continuing the drawing in
AutoCAD.  It never calculates a different floor plan inside the renderer.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any

from app.services.calculators.layout_engine import generate_layout
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult

MM_PER_M = 1000.0
TEXT_HEIGHT_MM = 250.0
DIM_TEXT_HEIGHT_MM = 150.0
DIM_OFFSET_MM = 300.0

CANONICAL_LAYERS: tuple[tuple[str, int, str], ...] = (
    ("A-WALL", 7, "CONTINUOUS"),
    ("A-DOOR", 4, "CONTINUOUS"),
    ("A-WIND", 5, "CONTINUOUS"),
    ("A-ROOM", 3, "CONTINUOUS"),
    ("A-ANNO", 7, "CONTINUOUS"),
    ("A-DIMS", 3, "CONTINUOUS"),
    ("A-GRID", 4, "CENTER"),
    ("X-NORT", 7, "CONTINUOUS"),
    ("X-TBLK", 7, "CONTINUOUS"),
    ("X-SCBAR", 7, "CONTINUOUS"),
    ("X-VPORT", 7, "CONTINUOUS"),
    ("S-RISER", 1, "CONTINUOUS"),
)


@dataclass(frozen=True)
class AutoLISPRoom:
    """A room positioned in millimetres for deterministic LSP rendering."""

    room_id: str
    floor_number: int
    name: str
    room_type: str
    x_mm: float
    y_mm: float
    width_mm: float
    length_mm: float
    source_status: str
    source_path: str


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _strict_float(value: Any) -> float | None:
    """Parse required geometry without manufacturing zero coordinates."""

    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _uuid(value: Any, seed: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold:autolisp:{seed}")


def _lisp_string(value: Any) -> str:
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"')


def _room_id(room: dict[str, Any], index: int) -> str:
    return str(room.get("id") or room.get("room_id") or f"room-{index}")


def _room_dimensions_m(room: dict[str, Any]) -> tuple[float, float] | None:
    width = _strict_float(room.get("width_m", room.get("width")))
    length = _strict_float(room.get("length_m", room.get("length")))
    if width is None or length is None or width <= 0.0 or length <= 0.0:
        return None
    return width, length


def _room_source(
    room: dict[str, Any],
) -> tuple[str, str] | None:
    if not _has_complete_source_ref(room):
        return None
    source_ref = room.get("source_ref")
    assert isinstance(source_ref, dict)
    status = str(source_ref["source_status"])
    path = ":".join(
        str(source_ref[key])
        for key in ("source_table", "source_id", "source_field")
    )
    return status, path


def _source_status_is_usable(status: str) -> bool:
    return status.strip().casefold() not in {
        "",
        "missing",
        "needs_data",
        "none",
        "unknown",
        "unverified",
    }


def _source_ref_declares_geometry(room: dict[str, Any]) -> bool:
    source_ref = room.get("source_ref")
    if not isinstance(source_ref, dict):
        return False
    table = str(source_ref.get("source_table") or "").strip().casefold()
    field = str(source_ref.get("source_field") or "").strip().casefold()
    return table == "bim.room_boundary_vertices" or any(
        token in field for token in ("boundary", "geometry", "position")
    )


def _has_complete_source_ref(room: dict[str, Any]) -> bool:
    source_ref = room.get("source_ref")
    return bool(
        isinstance(source_ref, dict)
        and all(
            str(source_ref.get(key) or "").strip()
            for key in (
                "source_table",
                "source_id",
                "source_field",
                "source_status",
            )
        )
    )


def _has_explicit_geometry(room: dict[str, Any]) -> bool:
    vertices = room.get("boundary_vertices") or room.get("boundary_points") or []
    return _source_ref_declares_geometry(room) or bool(vertices) or any(
        room.get(key) is not None for key in ("x_m", "x", "y_m", "y")
    )


def _boundary_bbox_mm(room: dict[str, Any]) -> tuple[float, float, float, float] | None:
    vertices = room.get("boundary_vertices") or room.get("boundary_points") or []
    if not isinstance(vertices, (list, tuple)) or len(vertices) < 3:
        return None
    points: list[tuple[float, float]] = []
    for vertex in vertices:
        if isinstance(vertex, dict):
            if "x_mm" in vertex and "y_mm" in vertex:
                x_value = _strict_float(vertex.get("x_mm"))
                y_value = _strict_float(vertex.get("y_mm"))
                multiplier = 1.0
            elif "x_m" in vertex and "y_m" in vertex:
                x_value = _strict_float(vertex.get("x_m"))
                y_value = _strict_float(vertex.get("y_m"))
                multiplier = MM_PER_M
            else:
                return None
        elif isinstance(vertex, (list, tuple)) and len(vertex) >= 2:
            # DXFCompositionInput stores boundary vertices in millimetres.
            x_value = _strict_float(vertex[0])
            y_value = _strict_float(vertex[1])
            multiplier = 1.0
        else:
            return None
        if x_value is None or y_value is None:
            return None
        points.append((x_value * multiplier, y_value * multiplier))
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def _positioned_room(
    room: dict[str, Any],
    *,
    index: int,
    floor_number: int,
    source_status: str,
    source_path: str,
) -> AutoLISPRoom | None:
    vertices = room.get("boundary_vertices") or room.get("boundary_points") or []
    bbox = _boundary_bbox_mm(room) if vertices else None
    if vertices and bbox is None:
        return None
    if bbox is not None:
        x_mm, y_mm, width_mm, length_mm = bbox
    else:
        x_value = room.get("x_m", room.get("x"))
        y_value = room.get("y_m", room.get("y"))
        x_m = _strict_float(x_value)
        y_m = _strict_float(y_value)
        if x_m is None or y_m is None:
            return None
        dimensions = _room_dimensions_m(room)
        if dimensions is None:
            return None
        width_m, length_m = dimensions
        x_mm = x_m * MM_PER_M
        y_mm = y_m * MM_PER_M
        width_mm = width_m * MM_PER_M
        length_mm = length_m * MM_PER_M
    if width_mm <= 0.0 or length_mm <= 0.0:
        return None
    return AutoLISPRoom(
        room_id=_room_id(room, index),
        floor_number=floor_number,
        name=str(room.get("name") or room.get("room_name") or f"Room {index}"),
        room_type=str(room.get("type") or room.get("room_type") or "unknown"),
        x_mm=x_mm,
        y_mm=y_mm,
        width_mm=width_mm,
        length_mm=length_mm,
        source_status=source_status,
        source_path=source_path,
    )


def _derived_floor_rooms(
    rooms: list[dict[str, Any]],
    *,
    floor_number: int,
    floor_name: str,
    floor_id: Any,
) -> list[AutoLISPRoom]:
    prepared: list[dict[str, Any]] = []
    source_by_id: dict[str, tuple[str, str]] = {}
    for index, room in enumerate(rooms, start=1):
        if _has_explicit_geometry(room):
            # A supplied-but-invalid geometry source must not be replaced with
            # a prettier deterministic layout. The positioned path owns it.
            return []
        dimensions = _room_dimensions_m(room)
        if dimensions is None:
            return []
        width_m, length_m = dimensions
        room_uuid = _uuid(
            room.get("id") or room.get("room_id"), f"{floor_number}:{index}"
        )
        room_source = _room_source(room)
        if room_source is None:
            return []
        room_status, room_path = room_source
        if not _source_status_is_usable(room_status):
            return []
        source_by_id[str(room_uuid)] = (room_status, room_path)
        prepared.append(
            {
                "id": room_uuid,
                "name": room.get("name") or room.get("room_name") or f"Room {index}",
                "type": room.get("type") or room.get("room_type") or "unknown",
                "width_m": width_m,
                "length_m": length_m,
                "area_m2": _float(room.get("area_m2"), width_m * length_m),
            }
        )
    if not prepared:
        return []
    layout = generate_layout(
        rooms=prepared,
        floor_id=_uuid(floor_id, f"floor:{floor_number}"),
        floor_name=floor_name,
        floor_number=floor_number,
    )
    return [
        AutoLISPRoom(
            room_id=str(room.room_id),
            floor_number=floor_number,
            name=room.name,
            room_type=room.room_type,
            x_mm=room.x * MM_PER_M,
            y_mm=room.y * MM_PER_M,
            width_mm=room.width * MM_PER_M,
            length_mm=room.length * MM_PER_M,
            source_status="derived_preliminary",
            source_path="layout_engine<-" + source_by_id[str(room.room_id)][1],
        )
        for room in layout.rooms
    ]


def _normalize_floor(
    rooms: list[dict[str, Any]],
    *,
    floor_number: int,
) -> list[AutoLISPRoom]:
    positioned: list[AutoLISPRoom] = []
    for index, room in enumerate(rooms, start=1):
        room_source = _room_source(room)
        if room_source is None:
            return []
        room_status, room_path = room_source
        if not _source_status_is_usable(room_status):
            return []
        positioned_room = _positioned_room(
            room,
            index=index,
            floor_number=floor_number,
            source_status=room_status,
            source_path=room_path,
        )
        if positioned_room is None:
            return []
        positioned.append(positioned_room)
    return positioned


def build_autolisp_rooms(input_data: GeneratorInput) -> list[AutoLISPRoom]:
    """Resolve room geometry using the same source precedence as CAD exports."""

    composition = input_data.dxf_composition
    composition_has_geometry = bool(
        composition is not None
        and any(
            _has_explicit_geometry(room)
            for floor in composition.floors
            for room in floor.rooms
        )
    )
    if composition is not None and composition.floors and composition_has_geometry:
        resolved: list[AutoLISPRoom] = []
        valid_source = True
        for floor in composition.floors:
            positioned_floor_rooms = _normalize_floor(
                list(floor.rooms),
                floor_number=int(floor.floor_number),
            )
            if (
                len(positioned_floor_rooms) != len(floor.rooms)
                or not positioned_floor_rooms
            ):
                return []
            resolved.extend(positioned_floor_rooms)
        if valid_source and resolved:
            return resolved

    ledger_rooms = input_data.house_ledger.get("architecture", {}).get("rooms", [])
    ledger_has_geometry = bool(
        isinstance(ledger_rooms, list)
        and any(_has_explicit_geometry(room) for room in ledger_rooms)
    )
    if isinstance(ledger_rooms, list) and ledger_rooms and ledger_has_geometry:
        resolved = []
        valid_source = True
        floor_numbers = sorted(
            {_safe_floor_number(room.get("floor_number")) for room in ledger_rooms}
        )
        for floor_number in floor_numbers:
            ledger_floor_rows = [
                room
                for room in ledger_rooms
                if _safe_floor_number(room.get("floor_number")) == floor_number
            ]
            positioned_ledger_rooms = _normalize_floor(
                ledger_floor_rows,
                floor_number=floor_number,
            )
            if (
                len(positioned_ledger_rooms) != len(ledger_floor_rows)
                or not positioned_ledger_rooms
            ):
                return []
            resolved.extend(positioned_ledger_rooms)
        if valid_source and resolved:
            return resolved

    derived_sources: list[list[dict[str, Any]]] = []
    if isinstance(ledger_rooms, list) and ledger_rooms:
        derived_sources.append(ledger_rooms)
    if input_data.rooms:
        derived_sources.append(input_data.rooms)

    for candidate_rooms in derived_sources:
        resolved = []
        valid_source = True
        floor_numbers = sorted(
            {_safe_floor_number(room.get("floor_number")) for room in candidate_rooms}
        )
        for floor_number in floor_numbers:
            candidate_floor_rows = [
                room
                for room in candidate_rooms
                if _safe_floor_number(room.get("floor_number")) == floor_number
            ]
            derived_floor_rooms = _derived_floor_rooms(
                candidate_floor_rows,
                floor_number=floor_number,
                floor_name=str(
                    candidate_floor_rows[0].get("floor_name")
                    or f"Floor {floor_number}"
                ),
                floor_id=candidate_floor_rows[0].get("floor_id"),
            )
            if (
                len(derived_floor_rooms) != len(candidate_floor_rows)
                or not derived_floor_rooms
            ):
                valid_source = False
                break
            resolved.extend(derived_floor_rooms)
        if valid_source and resolved:
            return resolved
    return []


def _safe_floor_number(value: Any) -> int:
    try:
        return max(int(value or 1), 1)
    except (TypeError, ValueError):
        return 1


class AutoLISPGenerator(BaseGenerator):
    """Generate an engineer-facing helper from canonical room geometry."""

    def document_code(self) -> str:
        return "AUTOLISP"

    def document_name(self) -> str:
        return "AutoLISP Script (AutoCAD Helper)"

    def file_format(self) -> str:
        return "lsp"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        rooms = build_autolisp_rooms(input_data)
        if not rooms:
            raise ValueError(
                "AUTOLISP requires room geometry; refusing placeholder output"
            )

        source_paths = sorted({room.source_path for room in rooms})
        statuses = sorted({room.source_status for room in rooms})
        lsp_lines = self._header(input_data, source_paths, statuses)
        lsp_lines.extend(self._layer_setup())
        lsp_lines.extend(self._room_data(rooms))
        lsp_lines.extend(self._commands())
        content = "\n".join(lsp_lines).encode("utf-8")
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "role": "cad_helper",
                "canonical_cad_output": "FLR-PLAN-DXF",
                "spec_id": str(input_data.spec_id or ""),
                "autocad_runtime_status": "NOT_EXECUTED",
                "validation_scope": "static_lsp_and_source_lineage",
                "room_count": len(rooms),
                "floor_count": len({room.floor_number for room in rooms}),
                "layer_count": len(CANONICAL_LAYERS),
                "drawing_units": "millimeters",
                "source_paths": source_paths,
                "source_statuses": statuses,
            },
        )

    @staticmethod
    def _header(
        input_data: GeneratorInput,
        source_paths: list[str],
        statuses: list[str],
    ) -> list[str]:
        return [
            ";; ============================================================",
            ";; SCAFFOLD AutoLISP CAD Helper",
            ";; Canonical drawing: FLR-PLAN-DXF",
            f";; Project: {_lisp_string(input_data.project_name)}",
            f";; Project Code: {_lisp_string(input_data.project_code)}",
            f";; Project ID: {input_data.project_id}",
            f";; Design Run ID: {input_data.design_run_id}",
            f";; Spec ID: {input_data.spec_id or ''}",
            f";; Spec Version: {input_data.spec_version}",
            f";; Export ID: {input_data.export_id or 'pending'}",
            f";; Geometry Sources: {', '.join(source_paths)}",
            f";; Source Statuses: {', '.join(statuses)}",
            ";; AutoCAD Runtime Status: NOT_EXECUTED",
            ";; Validation Scope: static_lsp_and_source_lineage",
            ";; Units: millimeters",
            ";; ============================================================",
            "(vl-load-com)",
            "",
        ]

    @staticmethod
    def _layer_setup() -> list[str]:
        lines = [
            "(defun scaffold:linetype-or-continuous (name / )",
            '  (if (tblsearch "LTYPE" name) name "CONTINUOUS"))',
            "",
            "(defun scaffold:create-layer (name color ltype / )",
            '  (if (not (tblsearch "LAYER" name))',
            '    (entmake (list (cons 0 "LAYER")',
            '                   (cons 100 "AcDbSymbolTableRecord")',
            '                   (cons 100 "AcDbLayerTableRecord")',
            "                   (cons 2 name) (cons 70 0)",
            "                   (cons 62 color)",
            "                   (cons 6 (scaffold:linetype-or-continuous ltype)))))",
            "  (princ))",
            "",
            "(defun scaffold:set-layer-plot (name plottable / layers layer)",
            "  (setq layers (vla-get-Layers (vla-get-ActiveDocument (vlax-get-acad-object))))",
            "  (setq layer (vla-Item layers name))",
            "  (vla-put-Plottable layer plottable)",
            "  (princ))",
            "",
            "(defun c:SCAFFOLD-SETUP ( / )",
        ]
        for name, color, linetype in CANONICAL_LAYERS:
            lines.append(f'  (scaffold:create-layer "{name}" {color} "{linetype}")')
        lines.extend(
            [
                '  (scaffold:set-layer-plot "X-VPORT" :vlax-false)',
                '  (setvar "INSUNITS" 4)',
                '  (princ "\\nSCAFFOLD layers and millimetre units ready.\\n")',
                "  (princ))",
                "",
            ]
        )
        return lines

    @staticmethod
    def _room_data(rooms: list[AutoLISPRoom]) -> list[str]:
        lines = [
            ";; Room rows: floor id x_mm y_mm width_mm length_mm name type source_status source_path",
            "(setq *scaffold-rooms* '(",
        ]
        for room in rooms:
            lines.append(
                "  ("
                f'{room.floor_number} "{_lisp_string(room.room_id)}" '
                f"{room.x_mm:.3f} {room.y_mm:.3f} "
                f"{room.width_mm:.3f} {room.length_mm:.3f} "
                f'"{_lisp_string(room.name)}" "{_lisp_string(room.room_type)}" '
                f'"{_lisp_string(room.source_status)}" "{_lisp_string(room.source_path)}")'
            )
        lines.extend(("))", ""))
        return lines

    @staticmethod
    def _commands() -> list[str]:
        return [
            "(defun scaffold:room-polyline (x y w h / entity)",
            '  (setq entity (entmakex (list (cons 0 "LWPOLYLINE") (cons 100 "AcDbEntity")',
            '    (cons 8 "A-WALL") (cons 100 "AcDbPolyline") (cons 90 4) (cons 70 1)',
            "    (cons 10 (list x y)) (cons 10 (list (+ x w) y))",
            "    (cons 10 (list (+ x w) (+ y h))) (cons 10 (list x (+ y h))))))",
            "  entity)",
            "",
            "(defun scaffold:text (x y height value layer / )",
            '  (entmakex (list (cons 0 "TEXT") (cons 100 "AcDbEntity") (cons 8 layer)',
            '    (cons 100 "AcDbText") (cons 10 (list x y 0.0)) (cons 40 height)',
            "    (cons 1 value) (cons 50 0.0)))",
            "  (princ))",
            "",
            "(defun scaffold:line (x1 y1 x2 y2 layer / )",
            '  (entmakex (list (cons 0 "LINE") (cons 100 "AcDbEntity") (cons 8 layer)',
            '    (cons 100 "AcDbLine") (cons 10 (list x1 y1 0.0))',
            "    (cons 11 (list x2 y2 0.0))))",
            "  (princ))",
            "",
            "(defun c:SCAFFOLD-DRAW ( / r floor room-id x y w h name room-type status source cx cy )",
            "  (c:SCAFFOLD-SETUP)",
            "  (foreach r *scaffold-rooms*",
            "    (setq floor (nth 0 r) room-id (nth 1 r) x (nth 2 r) y (nth 3 r)",
            "          w (nth 4 r) h (nth 5 r) name (nth 6 r) room-type (nth 7 r)",
            "          status (nth 8 r) source (nth 9 r))",
            "    (scaffold:room-polyline x y w h)",
            "    (setq cx (+ x (/ w 2.0)) cy (+ y (/ h 2.0)))",
            f'    (scaffold:text cx cy {TEXT_HEIGHT_MM:.1f} name "A-ROOM")',
            f"    (scaffold:text x (+ y h {TEXT_HEIGHT_MM:.1f}) {DIM_TEXT_HEIGHT_MM:.1f}",
            '      (strcat "F" (itoa floor) " | " room-id " | " status) "A-ANNO"))',
            '  (princ "\\nSCAFFOLD source-driven rooms drawn.\\n")',
            "  (princ))",
            "",
            "(defun c:SCAFFOLD-LABEL ( / r x y w h name )",
            "  (foreach r *scaffold-rooms*",
            "    (setq x (nth 2 r) y (nth 3 r) w (nth 4 r) h (nth 5 r) name (nth 6 r))",
            f'    (scaffold:text (+ x (/ w 2.0)) (+ y (/ h 2.0)) {TEXT_HEIGHT_MM:.1f} name "A-ROOM"))',
            "  (princ))",
            "",
            "(defun c:SCAFFOLD-DIM ( / r x y w h )",
            "  (foreach r *scaffold-rooms*",
            "    (setq x (nth 2 r) y (nth 3 r) w (nth 4 r) h (nth 5 r))",
            f'    (scaffold:line x (+ y h {DIM_OFFSET_MM:.1f}) (+ x w) (+ y h {DIM_OFFSET_MM:.1f}) "A-DIMS")',
            f"    (scaffold:text (+ x (/ w 2.0)) (+ y h {DIM_OFFSET_MM + DIM_TEXT_HEIGHT_MM:.1f}) {DIM_TEXT_HEIGHT_MM:.1f}",
            '      (strcat (rtos (/ w 1000.0) 2 2) " m") "A-DIMS")',
            f'    (scaffold:line (+ x w {DIM_OFFSET_MM:.1f}) y (+ x w {DIM_OFFSET_MM:.1f}) (+ y h) "A-DIMS")',
            f"    (scaffold:text (+ x w {DIM_OFFSET_MM + DIM_TEXT_HEIGHT_MM:.1f}) (+ y (/ h 2.0)) {DIM_TEXT_HEIGHT_MM:.1f}",
            '      (strcat (rtos (/ h 1000.0) 2 2) " m") "A-DIMS"))',
            "  (princ))",
            "",
            '(defun c:SCAFFOLD-ZOOM ( / ) (vl-cmdf "_.ZOOM" "_E") (command "_.REGEN") (princ))',
            '(princ "\\nSCAFFOLD helper loaded: SCAFFOLD-SETUP, SCAFFOLD-DRAW, SCAFFOLD-LABEL, SCAFFOLD-DIM, SCAFFOLD-ZOOM.\\n")',
            "(princ)",
        ]
