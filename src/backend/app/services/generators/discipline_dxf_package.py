"""Build discipline DXFs from one already-validated DrawingSet handoff.

This is a transition projector for Phase 28I.  It reuses the source-linked
entities rendered by the legacy per-floor package, restores XDATA stripped by
``ezdxf.Importer``, and adds schedules from immutable model payloads.  No
engineering calculation or source inference belongs in this module.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence

import ezdxf
from ezdxf import bbox
from ezdxf.addons import Importer
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import Matrix44, Vec2

from app.services.generators.cad_package_contract import (
    CadDisciplineFileContract,
    CadPackageContract,
    CadSheetContract,
)
from app.services.generators.drawing_conventions import (
    A3_DRAWING_VIEWPORT_HEIGHT_MM,
    A3_DRAWING_VIEWPORT_WIDTH_MM,
    APPID_SCAFFOLD,
    CANONICAL_LAYER_BY_NAME,
    xdata_strings,
)


DISCIPLINE_PACKAGE_SCHEMA = "scaffold.cad_discipline_package/1"
SUPPORTED_SCALES = (20, 25, 50, 75, 100, 150, 200, 250, 500)
_PLAN_CONTEXT_LAYERS = {
    "A-WALL",
    "A-WALL-HATCH",
    "A-DOOR",
    "A-WIND",
    "A-ROOM",
    "A-DIMS",
    "A-FIXT",
    "A-ANNO",
    "A-GRID",
    "X-NORT",
}


class _Assembler(Protocol):
    doc: Any
    msp: Any

    def write_buffer(self) -> bytes: ...


PaperSpaceRenderer = Callable[..., None]
AssemblerFactory = Callable[[], _Assembler]


@dataclass(frozen=True)
class DisciplineDxfArtifact:
    discipline: str
    file_name: str
    content: bytes
    sha256: str
    final_status: str
    sheets: tuple[Mapping[str, Any], ...]

    def manifest_payload(self) -> dict[str, Any]:
        return {
            "schema": DISCIPLINE_PACKAGE_SCHEMA,
            "discipline": self.discipline,
            "file_name": self.file_name,
            "sha256": self.sha256,
            "bytes": len(self.content),
            "final_status": self.final_status,
            "sheet_count": len(self.sheets),
            "sheets": [dict(sheet) for sheet in self.sheets],
        }


@dataclass(frozen=True)
class _SourceGroup:
    floor_number: int
    layout_name: str
    document: Any
    entities: tuple[Any, ...]
    bounds: tuple[float, float, float, float]
    translation: tuple[float, float] = (0.0, 0.0)
    apply_wcs_rotation: bool = False


def _read_document(content: bytes) -> Any:
    return ezdxf.read(io.StringIO(content.decode("utf-8", errors="strict")))


def _rows(value: object) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, Mapping)]


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _xdata_values(entity: Any) -> list[str]:
    try:
        return [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
    except (ezdxf.DXFValueError, AttributeError):
        return []


def _xdata_value(entity: Any, key: str) -> str | None:
    prefix = f"{key}="
    return next(
        (value[len(prefix) :] for value in _xdata_values(entity) if value.startswith(prefix)),
        None,
    )


def _sheet_marker(entity: Any) -> str | None:
    return _xdata_value(entity, "sheet_layout")


def _geometry_set_translation(
    source_bounds: Sequence[tuple[float, float, float, float]],
    target_bounds: Sequence[tuple[float, float, float, float]],
    *,
    tolerance_mm: float = 1.0,
) -> tuple[float, float] | None:
    """Return one translation only when both complete geometry sets agree."""

    if not source_bounds or len(source_bounds) != len(target_bounds):
        return None
    translation = (
        min(bounds[0] for bounds in target_bounds)
        - min(bounds[0] for bounds in source_bounds),
        min(bounds[1] for bounds in target_bounds)
        - min(bounds[1] for bounds in source_bounds),
    )
    unmatched_targets = list(target_bounds)
    for source in source_bounds:
        translated = (
            source[0] + translation[0],
            source[1] + translation[1],
            source[2] + translation[0],
            source[3] + translation[1],
        )
        match_index = next(
            (
                index
                for index, target in enumerate(unmatched_targets)
                if all(
                    abs(actual - expected) <= tolerance_mm
                    for actual, expected in zip(translated, target, strict=True)
                )
            ),
            None,
        )
        if match_index is None:
            return None
        unmatched_targets.pop(match_index)
    return translation if not unmatched_targets else None


def _layout_wcs_translation(
    document: Any,
    entities: Sequence[Any],
    *,
    layout_name: str,
    anchor_markers: frozenset[str],
) -> tuple[float, float]:
    """Recover the legacy view offset from matching source room geometry."""

    base_rooms: dict[str, tuple[float, float, float, float]] = {}
    base_room_bounds: list[tuple[float, float, float, float]] = []
    # The floor renderer always emits one source-linked A-ROOM polygon.  An
    # A-WALL room outline only exists when the floor has no persisted wall
    # segments, so using A-WALL alone rejects valid source-driven drawings.
    for preferred_layer in ("A-ROOM", "A-WALL"):
        layer_bounds: list[tuple[float, float, float, float]] = []
        for entity in document.modelspace():
            room_id = _xdata_value(entity, "room_id")
            if (
                _sheet_marker(entity) is not None
                or entity.dxftype() != "LWPOLYLINE"
                or str(entity.dxf.get("layer", "")) != preferred_layer
            ):
                continue
            room_bounds = _entity_bounds((entity,))
            layer_bounds.append(room_bounds)
            if room_id and room_id not in base_rooms:
                base_rooms[room_id] = room_bounds
        if layer_bounds:
            base_room_bounds = layer_bounds
            break

    translations: list[tuple[float, float]] = []
    source_anchor_bounds: list[tuple[float, float, float, float]] = []
    for entity in entities:
        room_id = _xdata_value(entity, "room_id")
        if (
            entity.dxftype() != "LWPOLYLINE"
            or not (set(_xdata_values(entity)) & anchor_markers)
        ):
            continue
        source = _entity_bounds((entity,))
        source_anchor_bounds.append(source)
        if not room_id or room_id not in base_rooms:
            continue
        target = base_rooms[room_id]
        translations.append((target[0] - source[0], target[1] - source[1]))
    if not translations:
        geometry_translation = _geometry_set_translation(
            source_anchor_bounds,
            base_room_bounds,
        )
        if geometry_translation is None:
            raise ValueError(
                f"Source layout {layout_name} cannot be registered to floor-plan WCS"
            )
        return geometry_translation
    anchor = translations[0]
    if any(
        abs(candidate[0] - anchor[0]) > 1.0
        or abs(candidate[1] - anchor[1]) > 1.0
        for candidate in translations[1:]
    ):
        raise ValueError(
            f"Source layout {layout_name} has inconsistent room registration offsets"
        )
    return anchor


def _roof_wcs_translation(
    entities: Sequence[Any],
    drawing_set_payload: Mapping[str, Any],
) -> tuple[float, float]:
    """Recover a roof view's legacy offset from source plane vertices."""

    composition = _mapping(drawing_set_payload.get("composition"))
    roof = _mapping(composition.get("roof"))
    planes = _rows(roof.get("planes"))
    expected: dict[str, tuple[float, float, float, float]] = {}
    for index, plane in enumerate(planes):
        plane_id = str(
            _mapping(plane.get("source_ref")).get("source_id")
            or plane.get("id")
            or plane.get("label")
            or f"roof-{index + 1}"
        )
        vertices = plane.get("vertices")
        points = [
            (float(point[0]), float(point[1]))
            for point in vertices
            if isinstance(point, Sequence)
            and not isinstance(point, (str, bytes))
            and len(point) >= 2
        ] if isinstance(vertices, list) else []
        if points:
            expected[plane_id] = (
                min(point[0] for point in points),
                min(point[1] for point in points),
                max(point[0] for point in points),
                max(point[1] for point in points),
            )

    translations: list[tuple[float, float]] = []
    for entity in entities:
        # ROOF_PLANE also tags its source-linked annotation. Only the editable
        # plane boundary is a valid registration anchor; text extents are
        # layout-dependent and cannot define WCS.
        if (
            entity.dxftype() != "LWPOLYLINE"
            or "ROOF_PLANE" not in _xdata_values(entity)
        ):
            continue
        source_plane_id = _xdata_value(entity, "roof_plane_id")
        if not source_plane_id or source_plane_id not in expected:
            continue
        source_bounds = _entity_bounds((entity,))
        target_bounds = expected[source_plane_id]
        translations.append(
            (
                target_bounds[0] - source_bounds[0],
                target_bounds[1] - source_bounds[1],
            )
        )
    if not translations:
        raise ValueError("Roof plan cannot be registered to DrawingSet WCS")
    anchor = translations[0]
    if any(
        abs(candidate[0] - anchor[0]) > 1.0
        or abs(candidate[1] - anchor[1]) > 1.0
        for candidate in translations[1:]
    ):
        raise ValueError("Roof plan has inconsistent WCS registration offsets")
    return anchor


def _is_source_north_marker(entity: Any, layout_name: str) -> bool:
    markers = set(_xdata_values(entity))
    if markers & {"NORTH", "SITE_NORTH"}:
        return True
    return (
        layout_name == "SITE-PLAN"
        and entity.dxftype() in {"TEXT", "MTEXT"}
        and str(entity.dxf.get("text", "")).strip().upper() == "N"
    )


def _viewport_bounds(document: Any, layout_name: str) -> tuple[float, float, float, float]:
    layout = document.layout(layout_name)
    viewport = next(
        (
            entity
            for entity in layout.query("VIEWPORT")
            if int(entity.dxf.get("status", 0)) > 0
            and int(entity.dxf.get("id", 0)) > 1
        ),
        None,
    )
    if viewport is None:
        raise ValueError(f"Source layout {layout_name} has no active custom viewport")
    center = viewport.dxf.view_center_point
    height = float(viewport.dxf.view_height)
    paper_height = max(float(viewport.dxf.height), 1.0)
    width = height * float(viewport.dxf.width) / paper_height
    return (
        float(center.x) - width / 2.0,
        float(center.y) - height / 2.0,
        float(center.x) + width / 2.0,
        float(center.y) + height / 2.0,
    )


def _entity_bounds(entities: Sequence[Any]) -> tuple[float, float, float, float]:
    if not entities:
        return (0.0, 0.0, 10_000.0, 7_000.0)
    extents = bbox.extents(entities, fast=True)
    if not extents.has_data:
        return (0.0, 0.0, 10_000.0, 7_000.0)
    return (
        float(extents.extmin.x),
        float(extents.extmin.y),
        float(extents.extmax.x),
        float(extents.extmax.y),
    )


def _union_bounds(
    values: Sequence[tuple[float, float, float, float]],
) -> tuple[float, float, float, float]:
    if not values:
        return (0.0, 0.0, 10_000.0, 7_000.0)
    return (
        min(row[0] for row in values),
        min(row[1] for row in values),
        max(row[2] for row in values),
        max(row[3] for row in values),
    )


def _sanitize_sheet_token(sheet_id: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", sheet_id.upper())[:16]


def _sheet_layer_name(source_layer: str, sheet_id: str) -> str:
    normalized = "DEFPOINTS" if source_layer.lower() == "defpoints" else source_layer
    return f"{normalized}-{_sanitize_sheet_token(sheet_id)}"


def _ensure_sheet_layer(
    source_document: Any,
    target_document: Any,
    source_layer_name: str,
    target_layer_name: str,
) -> None:
    try:
        target_document.layers.get(target_layer_name)
        return
    except ezdxf.DXFTableEntryError:
        pass
    source_lookup = (
        "Defpoints" if source_layer_name.upper() == "DEFPOINTS" else source_layer_name
    )
    source_layer = source_document.layers.get(source_lookup)
    target_layer = target_document.layers.new(
        target_layer_name,
        dxfattribs={
            "color": int(source_layer.dxf.get("color", 7)),
            "linetype": str(source_layer.dxf.get("linetype", "CONTINUOUS")),
            "lineweight": int(source_layer.dxf.get("lineweight", 0)),
            "plot": int(source_layer.dxf.get("plot", 1)),
        },
    )
    target_layer.description = (
        f"Phase 28I sheet projection of {source_layer_name}"
    )


def _restore_xdata(
    source_entity: Any,
    target_entity: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    source_layer: str,
    coordinate_frame: str,
    wcs_rotation_deg: float,
) -> None:
    try:
        source_tags = [
            (int(tag.code), tag.value)
            for tag in source_entity.get_xdata(APPID_SCAFFOLD)
        ]
    except (ezdxf.DXFValueError, AttributeError):
        source_tags = []
    target_entity.set_xdata(
        APPID_SCAFFOLD,
        [
            *source_tags,
            *xdata_strings(
                f"cad_sheet_id={sheet.sheet_id}",
                f"discipline={discipline}",
                f"source_layer={source_layer}",
                f"sheet_source_status={sheet.source_status}",
                f"coordinate_frame={coordinate_frame}",
                f"wcs_rotation_deg={wcs_rotation_deg:g}",
                "wcs_rotation_applied="
                + ("true" if coordinate_frame == "WCS" else "false"),
            ),
        ],
    )


def _project_group(
    target_document: Any,
    target_modelspace: Any,
    group: _SourceGroup,
    *,
    sheet: CadSheetContract,
    discipline: str,
    building_rotation_deg: float,
) -> tuple[list[Any], set[str]]:
    importer = Importer(group.document, target_document)
    importer.import_tables("*")
    projected: list[Any] = []
    active_layers: set[str] = set()
    translation = Matrix44.translate(group.translation[0], group.translation[1], 0.0)
    # ``building_rotation_deg`` is a clockwise bearing from north. DXF's
    # positive Z rotation is counter-clockwise, so the projector applies the
    # negative angle after recovering the source drawing origin.
    wcs_rotation = Matrix44.z_rotate(math.radians(-building_rotation_deg))
    for source_entity in group.entities:
        source_layer = str(source_entity.dxf.get("layer", "0"))
        if source_layer in {"0", "Defpoints", "DEFPOINTS"}:
            continue
        if group.apply_wcs_rotation and _is_source_north_marker(
            source_entity,
            group.layout_name,
        ):
            continue
        before = len(target_modelspace)
        importer.import_entity(source_entity, target_modelspace)
        target_entities = list(target_modelspace)
        if len(target_entities) != before + 1:
            raise ValueError(
                f"Unsupported DXF entity during discipline projection: "
                f"{source_entity.dxftype()} on {source_layer}"
            )
        target_entity = target_entities[-1]
        target_layer = _sheet_layer_name(source_layer, sheet.sheet_id)
        _ensure_sheet_layer(
            group.document,
            target_document,
            source_layer,
            target_layer,
        )
        target_entity.dxf.layer = target_layer
        if group.translation != (0.0, 0.0):
            target_entity.transform(translation)
        if group.apply_wcs_rotation and building_rotation_deg:
            target_entity.transform(wcs_rotation)
        _restore_xdata(
            source_entity,
            target_entity,
            sheet=sheet,
            discipline=discipline,
            source_layer=source_layer,
            coordinate_frame="WCS" if group.apply_wcs_rotation else "DRAWING_VIEW",
            wcs_rotation_deg=(
                building_rotation_deg if group.apply_wcs_rotation else 0.0
            ),
        )
        projected.append(target_entity)
        active_layers.add(target_layer)
    importer.finalize()
    return projected, active_layers


def _direct_layer(
    document: Any,
    base_layer: str,
    sheet: CadSheetContract,
) -> str:
    layer_name = _sheet_layer_name(base_layer, sheet.sheet_id)
    if layer_name not in document.layers:
        spec = CANONICAL_LAYER_BY_NAME[base_layer]
        layer = document.layers.new(
            layer_name,
            dxfattribs={
                "color": spec.color,
                "linetype": spec.linetype,
                "lineweight": spec.lineweight,
            },
        )
        layer.description = f"Phase 28I {sheet.sheet_id} {base_layer}"
    return layer_name


def _tag_direct_entity(
    entity: Any,
    *,
    marker: str,
    sheet: CadSheetContract,
    discipline: str,
    source_layer: str,
    extra: Sequence[object] = (),
) -> None:
    entity.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            marker,
            f"cad_sheet_id={sheet.sheet_id}",
            f"discipline={discipline}",
            f"source_layer={source_layer}",
            f"sheet_source_status={sheet.source_status}",
            *extra,
        ),
    )


def _draw_wcs_north_arrow(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    bounds: tuple[float, float, float, float],
    building_rotation_deg: float,
) -> tuple[list[Any], str]:
    """Draw a true-north marker in WCS after the plan geometry is rotated."""

    layer = _direct_layer(document, "X-NORT", sheet)
    origin = (bounds[2] + 900.0, bounds[3] - 900.0)
    length = 800.0
    tip = (origin[0], origin[1] + length)
    entities: list[Any] = []
    stem = modelspace.add_line(origin, tip, dxfattribs={"layer": layer})
    entities.append(stem)
    for end in (
        (tip[0] - 180.0, tip[1] - 260.0),
        (tip[0] + 180.0, tip[1] - 260.0),
    ):
        entities.append(
            modelspace.add_line(tip, end, dxfattribs={"layer": layer})
        )
    label = modelspace.add_text(
        "N",
        dxfattribs={"layer": layer, "height": 300.0},
    )
    label.set_placement(
        Vec2(tip[0], tip[1] + 280.0),
        align=TextEntityAlignment.CENTER,
    )
    entities.append(label)
    components = ("stem", "head", "head", "label")
    for entity, component in zip(entities, components, strict=True):
        _tag_direct_entity(
            entity,
            marker="WCS_NORTH",
            sheet=sheet,
            discipline=discipline,
            source_layer="X-NORT",
            extra=(
                "coordinate_frame=WCS",
                f"wcs_rotation_deg={building_rotation_deg:g}",
                "wcs_rotation_applied=true",
                "north_vector=0,1",
                f"north_component={component}",
            ),
        )
    return entities, layer


def _draw_text(
    document: Any,
    modelspace: Any,
    text: str,
    insert: tuple[float, float],
    *,
    height: float,
    base_layer: str,
    marker: str,
    sheet: CadSheetContract,
    discipline: str,
    extra: Sequence[object] = (),
) -> Any:
    layer = _direct_layer(document, base_layer, sheet)
    entity = modelspace.add_text(
        text,
        dxfattribs={"layer": layer, "height": height},
    )
    entity.set_placement(Vec2(*insert), align=TextEntityAlignment.LEFT)
    _tag_direct_entity(
        entity,
        marker=marker,
        sheet=sheet,
        discipline=discipline,
        source_layer=base_layer,
        extra=extra,
    )
    return entity


def _draw_table(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    title: str,
    columns: Sequence[tuple[str, float]],
    rows: Sequence[Sequence[object]],
    row_markers: Sequence[Sequence[object]] | None = None,
    base_layer: str,
    text_layer: str,
    origin: tuple[float, float] = (0.0, 0.0),
    row_height: float = 700.0,
    text_height: float = 250.0,
    title_text_height: float = 450.0,
) -> tuple[tuple[float, float, float, float], int, set[str]]:
    origin_x, origin_y = origin
    title_height = 900.0
    total_width = sum(width for _name, width in columns)
    total_rows = max(len(rows), 1) + 1
    top_y = origin_y + title_height + total_rows * row_height
    line_layer = _direct_layer(document, base_layer, sheet)
    active_layers = {line_layer, _direct_layer(document, text_layer, sheet)}
    entity_count = 0
    generated_entities: list[Any] = []

    title_entity = _draw_text(
        document,
        modelspace,
        title,
        (origin_x, top_y + 450.0),
        height=title_text_height,
        base_layer=text_layer,
        marker="SCHEDULE_TITLE",
        sheet=sheet,
        discipline=discipline,
    )
    if title_entity is not None:
        generated_entities.append(title_entity)
    entity_count += 1 if title_entity is not None else 0
    for row_index in range(total_rows + 1):
        y = top_y - row_index * row_height
        line = modelspace.add_line(
            (origin_x, y),
            (origin_x + total_width, y),
            dxfattribs={"layer": line_layer},
        )
        _tag_direct_entity(
            line,
            marker="SCHEDULE_GRID",
            sheet=sheet,
            discipline=discipline,
            source_layer=base_layer,
        )
        generated_entities.append(line)
        entity_count += 1
    cursor_x = origin_x
    for _column_name, width in columns:
        line = modelspace.add_line(
            (cursor_x, top_y),
            (cursor_x, top_y - total_rows * row_height),
            dxfattribs={"layer": line_layer},
        )
        _tag_direct_entity(
            line,
            marker="SCHEDULE_GRID",
            sheet=sheet,
            discipline=discipline,
            source_layer=base_layer,
        )
        generated_entities.append(line)
        cursor_x += width
        entity_count += 1
    line = modelspace.add_line(
        (origin_x + total_width, top_y),
        (origin_x + total_width, top_y - total_rows * row_height),
        dxfattribs={"layer": line_layer},
    )
    _tag_direct_entity(
        line,
        marker="SCHEDULE_GRID",
        sheet=sheet,
        discipline=discipline,
        source_layer=base_layer,
    )
    generated_entities.append(line)
    entity_count += 1

    def add_cells(values: Sequence[object], row_index: int, markers: Sequence[object]) -> None:
        nonlocal entity_count
        x = origin_x
        y = top_y - row_index * row_height - (row_height - text_height) / 2.0
        for column_index, (value, (column_name, width)) in enumerate(
            zip(values, columns, strict=False)
        ):
            source_display = str(value)
            display = source_display
            # SHX/TrueType glyphs can approach 0.8 x text height.  A tighter
            # estimate prevents a cell value from visually entering its next
            # column after AutoCAD font substitution.
            available_width = max(width - 500.0, text_height * 4.0)
            max_chars = max(int(available_width / (text_height * 0.9)), 4)
            was_truncated = len(display) > max_chars
            if was_truncated:
                display = display[: max_chars - 3] + "..."
            cell_entity = _draw_text(
                document,
                modelspace,
                display,
                (x + 120.0, y),
                height=text_height,
                base_layer=text_layer,
                marker="SCHEDULE_CELL",
                sheet=sheet,
                discipline=discipline,
                extra=(
                    *markers,
                    "cad_text_contract=true",
                    f"text_zone_width_mm={available_width:g}",
                    f"text_zone_height_mm={row_height:g}",
                    f"schedule_row={row_index}",
                    f"schedule_column={column_index}",
                    f"schedule_field={column_name}",
                    f"display_text_length={len(display)}",
                    f"source_text_length={len(source_display)}",
                    f"display_truncated={'true' if was_truncated else 'false'}",
                ),
            )
            if cell_entity is not None:
                generated_entities.append(cell_entity)
            x += width
            entity_count += 1

    add_cells([name for name, _width in columns], 0, ("header=true",))
    for index, row in enumerate(rows, start=1):
        markers = row_markers[index - 1] if row_markers else ()
        add_cells(row, index, markers)
    return (
        _entity_bounds(generated_entities),
        entity_count,
        active_layers,
    )


def _basis_lines(
    discipline_contract: CadDisciplineFileContract,
    package_contract: CadPackageContract,
) -> list[str]:
    coordinate = package_contract.coordinate_system
    lines = [
        f"DISCIPLINE: {discipline_contract.discipline.upper()}",
        f"DESIGN RUN: {package_contract.lineage['design_run_id']}",
        f"SPEC: {package_contract.lineage['spec_id']}",
        f"EXPORT: {package_contract.lineage['export_id']}",
        f"DRAWING MODEL: {package_contract.drawing_model_hash}",
        f"WCS: X={coordinate.x_axis}, Y={coordinate.y_axis}, {coordinate.units}",
        f"ORIENTATION: {coordinate.orientation} ({coordinate.source_status})",
        f"SOURCE STATUS: {package_contract.source_status}",
        "CALCULATION PROOF: proofs/calculation_truth_audit.json",
    ]
    lines.extend(
        f"STANDARD: {standard.authority_id} / {standard.version} / {standard.activation_status}"
        for standard in discipline_contract.standards
    )
    lines.extend(
        f"GAP: {gap.code} / {gap.message}"
        for gap in discipline_contract.gaps
    )
    lines.append("NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED")
    return lines


def _draw_basis_sheet(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    discipline_contract: CadDisciplineFileContract,
    package_contract: CadPackageContract,
) -> tuple[tuple[float, float, float, float], int, set[str]]:
    text_layer = {
        "architecture": "A-ANNO",
        "electrical": "E-TEXT",
        "sanitary": "S-TEXT",
        "structural": "C-TEXT",
    }[discipline_contract.discipline]
    entities = []
    lines = _basis_lines(discipline_contract, package_contract)
    for index, value in enumerate(lines):
        entities.append(
            _draw_text(
                document,
                modelspace,
                value,
                (0.0, 15_000.0 - index * 700.0),
                height=320.0 if index else 500.0,
                base_layer=text_layer,
                marker=(
                    "ENGINEERING_GAP"
                    if value.startswith("GAP:")
                    else "DISCIPLINE_BASIS"
                ),
                sheet=sheet,
                discipline=discipline_contract.discipline,
                extra=(
                    f"gap_code={value.split(':', 1)[1].split('/', 1)[0].strip()}"
                    if value.startswith("GAP:")
                    else "basis_source=cad_package_contract"
                ,),
            )
        )
    return (
        _entity_bounds(entities),
        len(entities),
        {_direct_layer(document, text_layer, sheet)},
    )


def _floor_row(
    drawing_set_payload: Mapping[str, Any],
    floor_number: int,
) -> Mapping[str, Any]:
    composition = _mapping(drawing_set_payload.get("composition"))
    return next(
        (
            row
            for row in _rows(composition.get("floors"))
            if int(row.get("floor_number") or 0) == floor_number
        ),
        {},
    )


def _opening_schedule_rows(
    drawing_set_payload: Mapping[str, Any],
) -> tuple[list[list[object]], list[list[object]]]:
    rows: list[list[object]] = []
    markers: list[list[object]] = []
    for floor in _rows(_mapping(drawing_set_payload.get("composition")).get("floors")):
        floor_number = int(floor.get("floor_number") or 0)
        for opening in _rows(floor.get("openings")):
            opening_id = str(opening.get("id") or "")
            rows.append(
                [
                    opening_id,
                    opening.get("opening_type") or "",
                    floor_number,
                    opening.get("width_mm") or "NEEDS DATA",
                    opening.get("height_mm") or "NEEDS DATA",
                    opening.get("sill_height_mm") or 0,
                    opening.get("host_wall_segment_id") or "",
                ]
            )
            markers.append(
                [
                    f"opening_id={opening_id}",
                    f"source_status={opening.get('source_status') or 'needs_engineer_input'}",
                ]
            )
    return rows, markers


def _panel_schedule_rows(
    electrical_topology: Mapping[str, Any] | None,
) -> tuple[list[list[object]], list[list[object]]]:
    rows: list[list[object]] = []
    markers: list[list[object]] = []
    for circuit in _rows(_mapping(electrical_topology).get("circuits")):
        circuit_id = str(circuit.get("circuit_id") or "")
        rows.append(
            [
                circuit_id,
                circuit.get("description") or "",
                circuit.get("phase") or "",
                circuit.get("poles") or "",
                circuit.get("load_va") or 0,
                circuit.get("demand_load_va") or 0,
                circuit.get("current_a") or 0,
                circuit.get("breaker_a") or 0,
                circuit.get("ic_ka") or 0,
                circuit.get("wire_label") or "",
                circuit.get("conduit_label") or "",
                circuit.get("voltage_drop_pct") or 0,
            ]
        )
        markers.append(
            [
                f"circuit_id={circuit_id}",
                f"source_model_hash={_mapping(electrical_topology).get('model_hash') or ''}",
            ]
        )
    return rows, markers


def _human_readable_cad_id(value: object) -> str:
    """Keep schedules scannable while the complete global ID stays in XDATA."""

    raw = str(value or "").strip()
    if len(raw) <= 18:
        return raw
    prefix_match = re.match(r"[A-Za-z]+", raw)
    if prefix_match:
        prefix = prefix_match.group(0).upper()
        compact = re.sub(r"[^A-Za-z0-9]", "", raw)
        return f"{prefix}-{compact[-8:]}"
    return f"ID-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:8].upper()}"


def _fixture_display_id(fixture_id: str, fixture_type: str) -> str:
    suffix = re.search(r"-([0-9]+)$", fixture_id)
    number = suffix.group(1) if suffix else hashlib.sha256(
        fixture_id.encode("utf-8")
    ).hexdigest()[:4].upper()
    return f"FX-{_fixture_type_abbreviation(fixture_type)}-{number}"


def _route_display_id(route_id: str) -> str:
    normalized = route_id.strip().upper()
    if len(normalized) <= 24 and re.fullmatch(r"[A-Z0-9-]+", normalized):
        return normalized
    return _human_readable_cad_id(normalized)


def _direction_abbreviation(value: object) -> str:
    normalized = str(value or "").strip().casefold()
    return {
        "toward main stack": "TO STACK",
        "toward septic/tank": "TO SEPTIC",
        "to fixture": "TO FIXTURE",
        "vent to roof": "TO ROOF",
        "vertical riser": "RISER",
    }.get(normalized, str(value or ""))


def _number_display(value: object, *, suffix: str = "") -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return f"{float(value):g}{suffix}"
    return f"{value}{suffix}"


def _positive_number_display(value: object) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _number_display(value) if float(value) > 0 else "-"
    return _number_display(value)


def _fixture_type_abbreviation(value: object) -> str:
    normalized = str(value or "").strip().casefold().replace("-", "_").replace(" ", "_")
    return {
        "water_closet": "WC",
        "toilet": "WC",
        "lavatory": "LAV",
        "wash_basin": "LAV",
        "shower": "SHR",
        "floor_drain": "FD",
        "kitchen_sink": "KS",
        "sink": "SINK",
    }.get(normalized, str(value or ""))


def _route_type_abbreviation(value: object) -> str:
    normalized = str(value or "").strip().casefold().replace("-", "_").replace(" ", "_")
    return {
        "supply": "CWS",
        "supply_cold": "CWS",
        "cold_water": "CWS",
        "drain": "SAN",
        "drainage": "SAN",
        "soil": "SOIL",
        "waste": "WASTE",
        "vent": "VENT",
    }.get(normalized, str(value or ""))


def _source_status_abbreviation(value: object) -> str:
    normalized = str(value or "").strip().casefold().replace("-", "_").replace(" ", "_")
    return {
        "calculated": "CALC",
        "explicit_design_input": "INPUT",
        "profile_default": "DEFAULT",
        "derived_preliminary": "PRELIM",
        "needs_engineer_input": "GAP",
    }.get(normalized, str(value or ""))


def _fixture_pipe_schedule_rows(
    drawing_set_payload: Mapping[str, Any],
) -> tuple[
    list[list[object]],
    list[list[object]],
    list[list[object]],
    list[list[object]],
]:
    composition = _mapping(drawing_set_payload.get("composition"))
    room_names = {
        str(room.get("id") or ""): str(room.get("name") or room.get("room_type") or "")
        for floor in _rows(composition.get("floors"))
        for room in _rows(floor.get("rooms"))
        if room.get("id")
    }
    fixture_rows: list[list[object]] = []
    fixture_markers: list[list[object]] = []
    route_rows: list[list[object]] = []
    route_markers: list[list[object]] = []
    for fixture in _rows(composition.get("fixtures")):
        fixture_id = str(
            fixture.get("fixture_id")
            or fixture.get("plumbing_fixture_id")
            or fixture.get("id")
            or ""
        )
        room_id = str(fixture.get("room_id") or "")
        fixture_type = str(fixture.get("fixture_type") or "")
        display_id = _fixture_display_id(fixture_id, fixture_type)
        connection_sizes = "/".join(
            _positive_number_display(fixture.get(field_name))
            for field_name in ("drain_size_mm", "supply_size_mm", "vent_size_mm")
        )
        fixture_rows.append(
            [
                display_id,
                _fixture_type_abbreviation(fixture_type),
                _number_display(fixture.get("floor_number")),
                room_names.get(room_id) or _human_readable_cad_id(room_id),
                connection_sizes,
                _number_display(fixture.get("dfu")),
                _number_display(fixture.get("wsfu")),
                _source_status_abbreviation(fixture.get("source_status")),
            ]
        )
        fixture_markers.append(
            [
                f"fixture_id={fixture_id}",
                f"room_id={room_id}",
                f"display_id={display_id}",
                f"fixture_type={fixture_type}",
                f"connection_sizes_mm={connection_sizes}",
                f"dfu={fixture.get('dfu')}",
                f"wsfu={fixture.get('wsfu')}",
            ]
        )
    for route in _rows(composition.get("routes")):
        route_id = str(route.get("source_route_id") or route.get("route_id") or "")
        display_id = _route_display_id(route_id)
        route_type = str(route.get("route_type") or "")
        slope_percent = route.get("slope_percent")
        direction_label = str(route.get("direction_label") or "")
        route_rows.append(
            [
                display_id,
                _route_type_abbreviation(route_type),
                _number_display(route.get("floor_number")),
                _number_display(route.get("diameter_mm")),
                _number_display(slope_percent, suffix="%"),
                _direction_abbreviation(direction_label),
                route.get("material") or "",
                _source_status_abbreviation(route.get("source_status")),
            ]
        )
        route_markers.append(
            [
                f"route_id={route_id}",
                f"display_id={display_id}",
                f"route_type={route_type}",
                f"slope_percent={'' if slope_percent is None else slope_percent}",
                f"direction_label={direction_label}",
            ]
        )
    return fixture_rows, fixture_markers, route_rows, route_markers


def _select_base_entities(document: Any, allowed_layers: set[str]) -> tuple[Any, ...]:
    return tuple(
        entity
        for entity in document.modelspace()
        if _sheet_marker(entity) is None
        and "DRAWING_TITLE" not in _xdata_values(entity)
        and str(entity.dxf.get("layer", "")) in allowed_layers
    )


def _select_layout_entities(document: Any, layout_name: str) -> tuple[Any, ...]:
    return tuple(
        entity
        for entity in document.modelspace()
        if _sheet_marker(entity) == layout_name
    )


def _find_source_layout(
    documents: Mapping[int, Any],
    layout_name: str,
) -> tuple[int, Any] | None:
    for floor_number, document in sorted(documents.items()):
        if layout_name in document.layout_names_in_taborder():
            return floor_number, document
    return None


def _sheet_source_groups(
    sheet: CadSheetContract,
    discipline: str,
    documents: Mapping[int, Any],
    drawing_set_payload: Mapping[str, Any],
) -> tuple[_SourceGroup, ...]:
    floor_number = sheet.floor_number or min(documents)
    document = documents.get(floor_number)
    if sheet.model_kind == "floor_plan" and document is not None:
        entities = _select_base_entities(document, _PLAN_CONTEXT_LAYERS)
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=True,
            ),
        )
    if sheet.model_kind == "power_plan" and document is not None:
        entities = _select_base_entities(
            document,
            _PLAN_CONTEXT_LAYERS | {"E-POWER", "E-CIRC", "E-PANEL", "E-TEXT"},
        )
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=True,
            ),
        )
    if sheet.model_kind in {"sanitary_plan", "wet_room_detail"} and document is not None:
        entities = _select_base_entities(
            document,
            _PLAN_CONTEXT_LAYERS | {"S-PIPE", "S-FIXT", "S-RISER", "S-VENT", "S-TEXT"},
        )
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=sheet.model_kind == "sanitary_plan",
            ),
        )

    layout_names: list[str] = []
    if sheet.model_kind == "lighting_rcp":
        layout_names = [f"RCP-F{floor_number}"]
    elif sheet.model_kind == "electrical_single_line_diagram":
        layout_names = ["E-SLD"]
    elif sheet.model_kind == "sanitary_riser_diagram":
        layout_names = ["SAN-RISER"]
    elif sheet.model_kind == "site_plan":
        layout_names = ["SITE-PLAN"]
    elif sheet.model_kind == "roof_plan":
        layout_names = ["ROOF-PLAN"]
    elif sheet.model_kind == "building_section":
        section_layouts = sorted(
            {
                name
                for source in documents.values()
                for name in source.layout_names_in_taborder()
                if name.startswith("SECTION-")
            }
        )
        try:
            index = max(int(sheet.sheet_number.removeprefix("A-50")) - 1, 0)
        except ValueError:
            index = 0
        if index < len(section_layouts):
            layout_names = [section_layouts[index]]
    elif sheet.model_kind == "building_elevations":
        layout_names = [
            "ELEV-SOUTH",
            "ELEV-NORTH",
            "ELEV-WEST",
            "ELEV-EAST",
        ]

    groups: list[_SourceGroup] = []
    for layout_name in layout_names:
        found = _find_source_layout(documents, layout_name)
        if found is None:
            continue
        source_floor, source_document = found
        entities = _select_layout_entities(source_document, layout_name)
        apply_wcs_rotation = sheet.model_kind in {
            "lighting_rcp",
            "site_plan",
            "roof_plan",
        }
        if sheet.model_kind == "lighting_rcp":
            translation = _layout_wcs_translation(
                source_document,
                entities,
                layout_name=layout_name,
                anchor_markers=frozenset({"RCP_ROOM"}),
            )
        elif sheet.model_kind == "site_plan":
            translation = _layout_wcs_translation(
                source_document,
                entities,
                layout_name=layout_name,
                anchor_markers=frozenset({"SITE_BUILDING_ROOM"}),
            )
        elif sheet.model_kind == "roof_plan":
            translation = _roof_wcs_translation(entities, drawing_set_payload)
        else:
            translation = (0.0, 0.0)
        groups.append(
            _SourceGroup(
                source_floor,
                layout_name,
                source_document,
                entities,
                _entity_bounds(entities),
                translation,
                apply_wcs_rotation,
            )
        )
    if sheet.model_kind == "building_elevations" and len(groups) > 1:
        cell_width = max(group.bounds[2] - group.bounds[0] for group in groups) + 2_000.0
        cell_height = max(group.bounds[3] - group.bounds[1] for group in groups) + 2_000.0
        targets = (
            (0.0, cell_height),
            (cell_width, cell_height),
            (0.0, 0.0),
            (cell_width, 0.0),
        )
        arranged: list[_SourceGroup] = []
        for group, target_center in zip(groups, targets, strict=False):
            source_center = (
                (group.bounds[0] + group.bounds[2]) / 2.0,
                (group.bounds[1] + group.bounds[3]) / 2.0,
            )
            arranged.append(
                _SourceGroup(
                    group.floor_number,
                    group.layout_name,
                    group.document,
                    group.entities,
                    group.bounds,
                    (
                        target_center[0] - source_center[0],
                        target_center[1] - source_center[1],
                    ),
                    False,
                )
            )
        return tuple(arranged)
    return tuple(groups)


def _required_scale(
    bounds: tuple[float, float, float, float],
    display_scale: str,
) -> int:
    width = max(bounds[2] - bounds[0], 1.0)
    height = max(bounds[3] - bounds[1], 1.0)
    minimum = max(
        width / A3_DRAWING_VIEWPORT_WIDTH_MM,
        height / A3_DRAWING_VIEWPORT_HEIGHT_MM,
    ) * 1.05
    requested = 0
    if display_scale.startswith("1:"):
        try:
            requested = int(display_scale.split(":", 1)[1])
        except ValueError:
            requested = 0
    for scale in SUPPORTED_SCALES:
        if scale >= max(minimum, requested):
            return scale
    raise ValueError(
        f"Sheet bounds {width:.0f} x {height:.0f} mm exceed supported A3 scales"
    )


def _set_titleblock_scale(layout: Any, display_scale: str) -> None:
    for insert in layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'):
        attribute = insert.get_attrib("SCALE")
        if attribute is not None:
            attribute.dxf.text = display_scale


def _annotate_paper_contract(
    layout: Any,
    *,
    sheet: CadSheetContract,
    package_contract: CadPackageContract,
    discipline_contract: CadDisciplineFileContract,
) -> None:
    gap_note = (
        "GAPS: " + ", ".join(sheet.gap_codes)
        if sheet.gap_codes
        else "GAPS: NONE DECLARED"
    )
    notes = (
        (12.0, 84.0, sheet.watermark, 3.2, 1),
        (12.0, 78.0, f"SOURCE: {sheet.source_status}", 2.2, 7),
        (12.0, 72.0, gap_note, 2.0, 7),
        (
            112.0,
            84.0,
            f"SPEC V{package_contract.lineage.get('spec_version', 'SEE MANIFEST')}",
            2.2,
            7,
        ),
        (112.0, 78.0, f"MODEL {package_contract.drawing_model_hash[:16]}", 2.2, 7),
        (112.0, 72.0, "FORMULAS: CALC-TRUTH.JSON", 2.0, 7),
        (112.0, 66.0, "STANDARDS: STANDARDS-REPORT.JSON", 2.0, 7),
    )
    for x, y, value, height, color in notes:
        text = layout.add_text(
            value,
            dxfattribs={
                "layer": "X-TBLK",
                "height": height,
                "color": color,
            },
        )
        text.set_placement(
            Vec2(x, y),
            align=TextEntityAlignment.LEFT,
        )
        text.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "CAD_SHEET_CONTRACT",
                f"cad_sheet_id={sheet.sheet_id}",
                f"discipline={discipline_contract.discipline}",
                f"drawing_model_hash={package_contract.drawing_model_hash}",
                f"project_id={package_contract.lineage['project_id']}",
                f"spec_id={package_contract.lineage['spec_id']}",
                f"design_run_id={package_contract.lineage['design_run_id']}",
                f"export_id={package_contract.lineage['export_id']}",
                f"spec_version={package_contract.lineage.get('spec_version', '')}",
                "formula_manifest=proofs/calculation_truth_audit.json",
                "standards_versions=proofs/standards_report.json",
            ),
        )


def _draw_schedule_for_sheet(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    drawing_set_payload: Mapping[str, Any],
    electrical_topology: Mapping[str, Any] | None,
) -> tuple[tuple[float, float, float, float], int, set[str]] | None:
    if sheet.model_kind == "opening_schedule":
        rows, markers = _opening_schedule_rows(drawing_set_payload)
        return _draw_table(
            document,
            modelspace,
            sheet=sheet,
            discipline=discipline,
            title=sheet.drawing_title,
            columns=(
                ("OPENING ID", 5_500.0),
                ("TYPE", 3_500.0),
                ("FLOOR", 2_000.0),
                ("WIDTH mm", 3_000.0),
                ("HEIGHT mm", 3_000.0),
                ("SILL mm", 3_000.0),
                ("HOST WALL", 6_000.0),
            ),
            rows=rows,
            row_markers=markers,
            base_layer="A-DIMS",
            text_layer="A-ANNO",
        )
    if sheet.model_kind == "panel_load_schedule":
        rows, markers = _panel_schedule_rows(electrical_topology)
        return _draw_table(
            document,
            modelspace,
            sheet=sheet,
            discipline=discipline,
            title=sheet.drawing_title,
            columns=(
                ("CKT", 2_200.0),
                ("DESCRIPTION", 6_500.0),
                ("PH", 1_500.0),
                ("P", 1_200.0),
                ("LOAD VA", 2_300.0),
                ("DEM VA", 2_300.0),
                ("A", 1_800.0),
                ("AT", 1_800.0),
                ("IC kA", 1_800.0),
                ("WIRE", 5_500.0),
                ("CONDUIT", 3_500.0),
                ("VD %", 1_800.0),
            ),
            rows=rows,
            row_markers=markers,
            base_layer="E-PANEL",
            text_layer="E-TEXT",
        )
    if sheet.model_kind in {"fixture_schedule", "pipe_route_schedule"}:
        fixture_rows, fixture_markers, route_rows, route_markers = (
            _fixture_pipe_schedule_rows(drawing_set_payload)
        )
        if sheet.model_kind == "fixture_schedule":
            return _draw_table(
                document,
                modelspace,
                sheet=sheet,
                discipline=discipline,
                title="FIXTURE SCHEDULE",
                columns=(
                    ("FIXTURE ID", 2_800.0),
                    ("TYPE", 1_800.0),
                    ("FL", 1_000.0),
                    ("ROOM", 3_200.0),
                    ("D/S/V mm", 2_700.0),
                    ("DFU", 1_200.0),
                    ("WSFU", 1_300.0),
                    ("STATUS", 2_400.0),
                ),
                rows=fixture_rows,
                row_markers=fixture_markers,
                base_layer="S-PIPE",
                text_layer="S-TEXT",
                row_height=700.0,
                text_height=250.0,
                title_text_height=450.0,
            )
        midpoint = (len(route_rows) + 1) // 2
        route_groups = (
            (route_rows[:midpoint], route_markers[:midpoint]),
            (route_rows[midpoint:], route_markers[midpoint:]),
        )
        table_specs = [
            (
                "PIPE ROUTE SCHEDULE 1/2",
                (
                    ("PIPE ID", 7_000.0),
                    ("SYSTEM", 2_500.0),
                    ("FL", 1_000.0),
                    ("DN mm", 2_200.0),
                    ("SLOPE", 2_000.0),
                    ("FLOW", 3_500.0),
                    ("MAT", 1_600.0),
                    ("STATUS", 2_500.0),
                ),
                route_groups[0][0],
                route_groups[0][1],
            ),
            (
                "PIPE ROUTE SCHEDULE 2/2",
                (
                    ("PIPE ID", 7_000.0),
                    ("SYSTEM", 2_500.0),
                    ("FL", 1_000.0),
                    ("DN mm", 2_200.0),
                    ("SLOPE", 2_000.0),
                    ("FLOW", 3_500.0),
                    ("MAT", 1_600.0),
                    ("STATUS", 2_500.0),
                ),
                route_groups[1][0],
                route_groups[1][1],
            ),
        ]
        table_results = []
        previous_bottom: float | None = None
        for title, columns, rows, markers in table_specs:
            total_rows = max(len(rows), 1) + 1
            origin_y = (
                0.0
                if previous_bottom is None
                else previous_bottom - 700.0 - (2_400.0 + total_rows * 700.0)
            )
            result = _draw_table(
                document,
                modelspace,
                sheet=sheet,
                discipline=discipline,
                title=title,
                columns=columns,
                rows=rows,
                row_markers=markers,
                base_layer="S-PIPE",
                text_layer="S-TEXT",
                origin=(0.0, origin_y),
                row_height=700.0,
                text_height=300.0,
                title_text_height=450.0,
            )
            table_results.append(result)
            previous_bottom = result[0][1]
        return (
            _union_bounds(tuple(result[0] for result in table_results)),
            sum(result[1] for result in table_results),
            set().union(*(result[2] for result in table_results)),
        )
    return None


def _draw_structural_preliminary(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    drawing_set_payload: Mapping[str, Any],
) -> tuple[tuple[float, float, float, float], int, set[str]]:
    composition = _mapping(drawing_set_payload.get("composition"))
    footings = _rows(_mapping(composition.get("footings")).get("footings"))
    active_layers = {
        _direct_layer(document, "C-FOOT", sheet),
        _direct_layer(document, "C-TEXT", sheet),
    }
    entity_count = 0
    bounds: list[tuple[float, float, float, float]] = []
    for index, footing in enumerate(footings, start=1):
        footing_id = str(footing.get("id") or footing.get("footing_id") or index)
        x_value = footing.get("x_mm")
        y_value = footing.get("y_mm")
        width = footing.get("width_mm")
        length = footing.get("length_mm")
        if (
            isinstance(x_value, (int, float))
            and isinstance(y_value, (int, float))
            and isinstance(width, (int, float))
            and isinstance(length, (int, float))
        ):
            x = float(x_value)
            y = float(y_value)
            half_w = float(width) / 2.0
            half_l = float(length) / 2.0
            layer = _direct_layer(document, "C-FOOT", sheet)
            entity = modelspace.add_lwpolyline(
                (
                    (x - half_w, y - half_l),
                    (x + half_w, y - half_l),
                    (x + half_w, y + half_l),
                    (x - half_w, y + half_l),
                ),
                close=True,
                dxfattribs={"layer": layer},
            )
            _tag_direct_entity(
                entity,
                marker="STRUCTURAL_FOOTING_SOURCE",
                sheet=sheet,
                discipline="structural",
                source_layer="C-FOOT",
                extra=(
                    f"footing_id={footing_id}",
                    f"source_status={footing.get('source_status') or 'needs_engineer_input'}",
                ),
            )
            bounds.append((x - half_w, y - half_l, x + half_w, y + half_l))
            entity_count += 1
        else:
            _draw_text(
                document,
                modelspace,
                f"{footing_id}: PLAN COORDINATES NEED ENGINEER INPUT",
                (0.0, 8_000.0 - index * 700.0),
                height=300.0,
                base_layer="C-TEXT",
                marker="ENGINEERING_GAP",
                sheet=sheet,
                discipline="structural",
                extra=(
                    "STRUCTURAL_PRELIMINARY_ONLY",
                    "gap_code=STRUCTURAL_PRELIMINARY_ONLY",
                    f"footing_id={footing_id}",
                ),
            )
            bounds.append((0.0, 0.0, 20_000.0, 10_000.0))
            entity_count += 1
    if not footings:
        _draw_text(
            document,
            modelspace,
            "NO SOURCE-PROVEN FOOTING GEOMETRY",
            (0.0, 7_000.0),
            height=400.0,
            base_layer="C-TEXT",
            marker="ENGINEERING_GAP",
            sheet=sheet,
            discipline="structural",
            extra=("gap_code=STRUCTURAL_SOURCE_GAP",),
        )
        bounds.append((0.0, 0.0, 20_000.0, 10_000.0))
        entity_count += 1
    return _union_bounds(bounds), entity_count, active_layers


def _render_discipline(
    *,
    discipline_contract: CadDisciplineFileContract,
    package_contract: CadPackageContract,
    drawing_set_payload: Mapping[str, Any],
    electrical_topology: Mapping[str, Any] | None,
    source_documents: Mapping[int, Any],
    input_data: Any,
    audit_tag: str,
    assembler_factory: AssemblerFactory,
    draw_paper_space: PaperSpaceRenderer,
) -> DisciplineDxfArtifact:
    assembler = assembler_factory()
    document = assembler.doc
    modelspace = assembler.msp
    sheet_layers: dict[str, set[str]] = {}
    sheet_summaries: list[dict[str, Any]] = []

    if (
        discipline_contract.sheets
        and "Layout1" in document.layout_names_in_taborder()
    ):
        first_sheet_id = discipline_contract.sheets[0].sheet_id
        if first_sheet_id not in document.layout_names_in_taborder():
            # Reuse the canonical default paper space. Deleting Layout1 after
            # creating sheets leaves a gap at *Paper_Space0, which AutoCAD then
            # plots as blank layouts even though ezdxf can still enumerate them.
            document.layouts.rename("Layout1", first_sheet_id)

    for sheet in discipline_contract.sheets:
        direct = None
        if sheet.model_kind.endswith("_basis") or sheet.model_kind == "architecture_index":
            direct = _draw_basis_sheet(
                document,
                modelspace,
                sheet=sheet,
                discipline_contract=discipline_contract,
                package_contract=package_contract,
            )
        if direct is None:
            direct = _draw_schedule_for_sheet(
                document,
                modelspace,
                sheet=sheet,
                discipline=discipline_contract.discipline,
                drawing_set_payload=drawing_set_payload,
                electrical_topology=electrical_topology,
            )
        if direct is None and sheet.model_kind == "foundation_preliminary":
            direct = _draw_structural_preliminary(
                document,
                modelspace,
                sheet=sheet,
                drawing_set_payload=drawing_set_payload,
            )

        projected_entities: list[Any] = []
        active_layers: set[str] = set()
        projected_bounds: list[tuple[float, float, float, float]] = []
        if direct is None:
            groups = _sheet_source_groups(
                sheet,
                discipline_contract.discipline,
                source_documents,
                drawing_set_payload,
            )
            for group in groups:
                entities, layers = _project_group(
                    document,
                    modelspace,
                    group,
                    sheet=sheet,
                    discipline=discipline_contract.discipline,
                    building_rotation_deg=(
                        package_contract.coordinate_system.building_rotation_deg
                    ),
                )
                projected_entities.extend(entities)
                active_layers.update(layers)
                if entities:
                    projected_bounds.append(_entity_bounds(entities))
            if not projected_entities:
                gap_layer = {
                    "architecture": "A-ANNO",
                    "electrical": "E-TEXT",
                    "sanitary": "S-TEXT",
                    "structural": "C-TEXT",
                }[discipline_contract.discipline]
                _draw_text(
                    document,
                    modelspace,
                    f"{sheet.drawing_title}: SOURCE GEOMETRY NOT AVAILABLE",
                    (0.0, 7_000.0),
                    height=400.0,
                    base_layer=gap_layer,
                    marker="ENGINEERING_GAP",
                    sheet=sheet,
                    discipline=discipline_contract.discipline,
                    extra=("gap_code=SOURCE_GEOMETRY_NOT_AVAILABLE",),
                )
                active_layers.add(_direct_layer(document, gap_layer, sheet))
                projected_bounds.append((0.0, 0.0, 20_000.0, 10_000.0))
            model_bounds = _union_bounds(projected_bounds)
            if any(group.apply_wcs_rotation for group in groups):
                north_entities, north_layer = _draw_wcs_north_arrow(
                    document,
                    modelspace,
                    sheet=sheet,
                    discipline=discipline_contract.discipline,
                    bounds=model_bounds,
                    building_rotation_deg=(
                        package_contract.coordinate_system.building_rotation_deg
                    ),
                )
                projected_entities.extend(north_entities)
                active_layers.add(north_layer)
                model_bounds = _union_bounds(
                    (model_bounds, _entity_bounds(north_entities))
                )
            entity_count = len(projected_entities) or 1
        else:
            model_bounds, entity_count, active_layers = direct

        actual_scale = _required_scale(model_bounds, sheet.scale)
        draw_paper_space(
            document,
            input_data,
            audit_tag,
            1,
            input_data.design_run_id,
            input_data.export_id,
            model_bounds,
            actual_scale,
            sheet.floor_number or 0,
            layout_name=sheet.sheet_id,
            sheet_number=sheet.sheet_number,
            drawing_title=sheet.drawing_title,
            source_status=sheet.source_status,
        )
        layout = document.layout(sheet.sheet_id)
        display_scale = "NTS" if sheet.scale == "NTS" else f"1:{actual_scale}"
        _set_titleblock_scale(layout, display_scale)
        _annotate_paper_contract(
            layout,
            sheet=sheet,
            package_contract=package_contract,
            discipline_contract=discipline_contract,
        )
        sheet_layers[sheet.sheet_id] = active_layers
        sheet_summaries.append(
            {
                "sheet_id": sheet.sheet_id,
                "sheet_number": sheet.sheet_number,
                "drawing_title": sheet.drawing_title,
                "model_kind": sheet.model_kind,
                "floor_number": sheet.floor_number,
                "display_scale": display_scale,
                "requested_scale": sheet.scale,
                "viewport_scale": f"1:{actual_scale}",
                "entity_count": entity_count,
                "source_status": sheet.source_status,
                "gap_codes": list(sheet.gap_codes),
                "active_layers": sorted(active_layers),
            }
        )

    all_sheet_layers = set().union(*sheet_layers.values()) if sheet_layers else set()
    for sheet_id, active_layers in sheet_layers.items():
        layout = document.layout(sheet_id)
        for viewport in layout.query("VIEWPORT"):
            if (
                int(viewport.dxf.get("status", 0)) > 0
                and int(viewport.dxf.get("id", 0)) > 1
            ):
                viewport.frozen_layers = sorted(all_sheet_layers - active_layers)
                viewport.set_xdata(
                    APPID_SCAFFOLD,
                    [
                        *[(tag.code, tag.value) for tag in viewport.get_xdata(APPID_SCAFFOLD)],
                        *xdata_strings(
                            f"cad_sheet_id={sheet_id}",
                            f"frozen_sheet_layer_count={len(all_sheet_layers - active_layers)}",
                        ),
                    ],
                )
    content = assembler.write_buffer()
    return DisciplineDxfArtifact(
        discipline=discipline_contract.discipline,
        file_name=discipline_contract.file_name,
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
        final_status=discipline_contract.final_status,
        sheets=tuple(sheet_summaries),
    )


def build_discipline_dxf_artifacts(
    *,
    legacy_floor_bytes: Mapping[int, bytes],
    package_contract: CadPackageContract,
    drawing_set_payload: Mapping[str, Any],
    electrical_topology: Mapping[str, Any] | None,
    input_data: Any,
    audit_tag: str,
    assembler_factory: AssemblerFactory,
    draw_paper_space: PaperSpaceRenderer,
) -> tuple[DisciplineDxfArtifact, ...]:
    """Render available discipline files while keeping legacy floor files."""

    if not legacy_floor_bytes:
        raise ValueError("Discipline projection requires legacy source DXF bytes")
    documents = {
        int(floor_number): _read_document(content)
        for floor_number, content in legacy_floor_bytes.items()
    }
    return tuple(
        _render_discipline(
            discipline_contract=discipline_contract,
            package_contract=package_contract,
            drawing_set_payload=drawing_set_payload,
            electrical_topology=electrical_topology,
            source_documents=documents,
            input_data=input_data,
            audit_tag=audit_tag,
            assembler_factory=assembler_factory,
            draw_paper_space=draw_paper_space,
        )
        for discipline_contract in package_contract.files
    )
