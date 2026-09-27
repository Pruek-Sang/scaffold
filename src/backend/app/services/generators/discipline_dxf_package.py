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
from dataclasses import asdict, dataclass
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
    paper_source_status_label,
)
from app.services.generators.drawing_conventions import (
    A3_DRAWING_VIEWPORT_HEIGHT_MM,
    A3_DRAWING_VIEWPORT_WIDTH_MM,
    APPID_SCAFFOLD,
    CAD_VIEWPORT_FIT_PADDING,
    CANONICAL_LAYER_BY_NAME,
    DISCIPLINE_PACKAGE_LAYER_SCHEMA_VERSION,
    WET_ROOM_CONTEXT_MARGIN_MM,
    canonical_sanitary_pipe_type,
    xdata_strings,
)
from app.services.generators.sanitary_annotation_layout import (
    SanitaryPaperCallout,
    layout_sanitary_paper_callouts,
)


DISCIPLINE_PACKAGE_SCHEMA = "scaffold.cad_discipline_package/1"
SUPPORTED_SCALES = (20, 25, 50, 75, 100, 150, 200, 250, 500)
_MIN_PAPER_TEXT_HEIGHT_MM = 2.5
_MIN_SITE_PAPER_TEXT_HEIGHT_MM = 2.5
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

_DISCIPLINE_LAYER_TARGET_PREFIX = {
    "architecture": "A",
    "electrical": "E",
    "sanitary": "P",
    "structural": "S",
}
_DISCIPLINE_LAYER_LEGACY_SOURCE_PREFIX = {
    "sanitary": "S",
    "structural": "C",
}


def _layer_schema_payload(discipline: str) -> dict[str, str]:
    """Expose the layer migration contract with every discipline artifact."""

    payload = {
        "version": DISCIPLINE_PACKAGE_LAYER_SCHEMA_VERSION,
        "target_prefix": _DISCIPLINE_LAYER_TARGET_PREFIX[discipline],
        "compatibility_release": "legacy-floor-package-one-release",
    }
    legacy_prefix = _DISCIPLINE_LAYER_LEGACY_SOURCE_PREFIX.get(discipline)
    if legacy_prefix:
        payload["legacy_source_prefix"] = legacy_prefix
    return payload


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
            "layer_schema": _layer_schema_payload(self.discipline),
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
    viewport_bounds: tuple[float, float, float, float] | None = None
    viewport_crop_mode: str | None = None
    viewport_crop_source_id: str | None = None
    viewport_crop_source_kind: str | None = None


@dataclass(frozen=True)
class _PaperSanitaryCallout:
    kind: str
    source_id: str
    display_id: str
    anchor: tuple[float, float]
    fixture_type: str
    route_type: str
    room_id: str
    source_status: str
    display_name: str = ""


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


_FLOOR_SCOPED_MODEL_KINDS = frozenset(
    {
        "floor_plan",
        "lighting_rcp",
        "power_plan",
        "sanitary_plan",
        "sanitary_plan_zone",
        "wet_room_detail",
    }
)


_PRESENTATION_BAY_MODEL_KINDS = frozenset(
    {
        "architecture_index",
        "electrical_basis",
        "sanitary_basis",
        "structural_basis",
        "building_elevations",
        "building_section",
        "electrical_single_line_diagram",
        "opening_schedule",
        "panel_load_schedule",
        "fixture_schedule",
        "pipe_route_schedule",
        "sanitary_riser_diagram",
        "schedule",
    }
)


def _model_layer_name(base_layer: str, sheet: CadSheetContract) -> str:
    """Return a registered model layer without encoding a paper-sheet ID.

    Different physical levels occupy the same XY WCS plan coordinates. Their
    ``F<n>`` scope is therefore a controlled visibility qualifier, not an
    arbitrary sheet/room/component layer. Enlarged zones and details project
    selected source context a second time, so they receive a controlled view
    role qualifier. Repeated zone/detail viewports receive a compact ordinal so
    their source projections remain independently isolatable; the ordinal is a
    view role, not a room or component ID. Everything else uses the canonical
    discipline/system/function layer and records the sheet in XDATA.
    """

    normalized = "DEFPOINTS" if base_layer.lower() == "defpoints" else base_layer
    view_role = {
        "lighting_rcp": "RCP",
        "power_plan": "PWR",
        "site_plan": "SITE",
        "roof_plan": "ROOF",
    }.get(sheet.model_kind)
    if sheet.model_kind == "sanitary_plan_zone":
        match = re.fullmatch(
            r"F[1-9][0-9]*-Z0*([1-9][0-9]*)",
            sheet.viewport_crop_source_id or "",
        )
        if match is None:
            raise ValueError(
                f"{sheet.sheet_id} has an invalid sanitary plan-zone source ID"
            )
        view_role = f"ZONE{int(match.group(1)):02d}"
    elif sheet.model_kind == "wet_room_detail":
        try:
            detail_number = int(sheet.sheet_id.removeprefix("P-")) - 700
        except ValueError as error:
            raise ValueError(
                f"{sheet.sheet_id} has an invalid wet-room detail sheet ID"
            ) from error
        if detail_number < 1:
            raise ValueError(
                f"{sheet.sheet_id} has an invalid wet-room detail sheet ID"
            )
        view_role = f"DTL{detail_number:02d}"
    scoped = normalized
    if (
        sheet.floor_number is not None
        and sheet.model_kind in _FLOOR_SCOPED_MODEL_KINDS
    ):
        scoped = f"{normalized}-F{int(sheet.floor_number)}"
    return f"{scoped}-{view_role}" if view_role else scoped


def _discipline_target_base_layer(
    source_entity: Any,
    source_layer: str,
    discipline: str,
) -> str:
    """Map legacy source layers to the v2 discipline layer profile.

    This is deliberately a projection concern: the legacy floor DXFs continue
    to carry their existing layer names for one compatibility release, while
    the discipline handoff files communicate ownership unambiguously.  The
    returned layer never changes coordinates or the XDATA source identity.
    """

    normalized_source = source_layer.upper()
    if discipline == "sanitary":
        # Fixture callouts retain a fixture_id for traceability, but their
        # source layer marks them as annotations rather than fixture geometry.
        if normalized_source == "S-TEXT":
            return "P-ANNO"
        if normalized_source == "S-VENT":
            # Legacy source files encode a vent riser by layer even when the
            # older entity omitted redundant ``pipe_type`` XDATA. Its target
            # semantic layer is therefore unambiguous without inventing data.
            return "P-PIPE-VNT"
        if normalized_source == "S-PIPE":
            pipe_type = canonical_sanitary_pipe_type(
                _xdata_value(source_entity, "pipe_type")
                or _xdata_value(source_entity, "route_type")
                or ""
            )
            pipe_layer = {
                "CW": "P-PIPE-CW",
                "HW": "P-PIPE-HW",
                "DR": "P-PIPE-SAN",
                "VT": "P-PIPE-VNT",
            }.get(pipe_type)
            if pipe_layer is None:
                raise ValueError(
                    "Sanitary package cannot map a pipe with an unknown "
                    f"pipe_type: layer={source_layer}, "
                    f"route_id={_xdata_value(source_entity, 'route_id') or ''}"
                )
            return pipe_layer
        fixture_id = _xdata_value(source_entity, "fixture_id")
        if normalized_source == "S-FIXT" or fixture_id:
            return "P-FIXT"
        return {
            "S-RISER": "P-RISER",
        }.get(normalized_source, source_layer)

    if discipline == "structural":
        return {
            "C-GRID": "S-GRID",
            "C-COL": "S-COLS",
            "C-FOOT": "S-FOOT",
            "C-BEAM": "S-BEAM",
            "C-REBAR": "S-REBAR",
            "C-DIMS": "S-DIMS",
            "C-TEXT": "S-ANNO",
        }.get(normalized_source, source_layer)
    return source_layer


def _ensure_project_layer(
    target_document: Any,
    target_base_layer: str,
    target_layer_name: str,
) -> None:
    try:
        target_document.layers.get(target_layer_name)
        return
    except ezdxf.DXFTableEntryError:
        pass
    try:
        spec = CANONICAL_LAYER_BY_NAME[target_base_layer]
    except KeyError as error:
        raise ValueError(
            f"Discipline package cannot create unregistered layer base "
            f"{target_base_layer!r}"
        ) from error
    target_layer = target_document.layers.new(
        target_layer_name,
        dxfattribs={
            "color": spec.color,
            "linetype": spec.linetype,
            "lineweight": spec.lineweight,
            "plot": 1,
        },
    )
    target_layer.description = (
        "Phase 28I canonical projection "
        f"{target_base_layer}"
    )


def _restore_xdata(
    source_entity: Any,
    target_entity: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    source_layer: str,
    target_base_layer: str,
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
                f"target_base_layer={target_base_layer}",
                f"sheet_source_status={sheet.source_status}",
                f"coordinate_frame={coordinate_frame}",
                f"wcs_rotation_deg={wcs_rotation_deg:g}",
                "wcs_rotation_applied="
                + ("true" if coordinate_frame == "WCS" else "false"),
                *(
                    (f"floor_scope=F{int(sheet.floor_number)}",)
                    if sheet.floor_number is not None
                    and sheet.model_kind in _FLOOR_SCOPED_MODEL_KINDS
                    else ()
                ),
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
        # ``BaseLayout.__len__`` includes entities that an earlier sheet pass
        # has destroyed.  Projection must instead compare live graphics on
        # both sides, otherwise a valid import after callout extraction looks
        # like a silently dropped entity.
        before = len(list(target_modelspace))
        import_entity = source_entity
        source_handle = str(source_entity.dxf.get("handle", ""))
        if source_handle and source_handle in target_document.entitydb:
            # Legacy floor files are independent DXFs and can reuse AutoCAD
            # handles.  Importer preserves a handle on its copied entity, so a
            # duplicate would be silently omitted from the target EntityDB.
            # Clear only the transient copy's handle; source geometry and
            # lineage are restored from ``source_entity`` below.
            import_entity = source_entity.copy()
            import_entity.dxf.discard("handle")
        importer.import_entity(import_entity, target_modelspace)
        target_entities = list(target_modelspace)
        if len(target_entities) != before + 1:
            raise ValueError(
                f"Unsupported DXF entity during discipline projection: "
                f"{source_entity.dxftype()} on {source_layer}"
            )
        target_entity = target_entities[-1]
        target_base_layer = _discipline_target_base_layer(
            source_entity,
            source_layer,
            discipline,
        )
        target_layer = _model_layer_name(target_base_layer, sheet)
        _ensure_project_layer(
            target_document,
            target_base_layer,
            target_layer,
        )
        target_entity.dxf.layer = target_layer
        if group.translation != (0.0, 0.0):
            target_entity.transform(translation)
        if group.apply_wcs_rotation and building_rotation_deg:
            target_entity.transform(wcs_rotation)
            if source_entity.dxftype() in {"TEXT", "MTEXT"}:
                # Geometry follows the site bearing, while drafting text keeps
                # its authored reading direction. Otherwise south/east-facing
                # projects require the engineer to rotate the whole sheet.
                target_entity.dxf.rotation = float(
                    source_entity.dxf.get("rotation", 0.0)
                )
        _restore_xdata(
            source_entity,
            target_entity,
            sheet=sheet,
            discipline=discipline,
            source_layer=source_layer,
            target_base_layer=target_base_layer,
            coordinate_frame="WCS" if group.apply_wcs_rotation else "DRAWING_VIEW",
            wcs_rotation_deg=(
                building_rotation_deg if group.apply_wcs_rotation else 0.0
            ),
        )
        projected.append(target_entity)
        active_layers.add(target_layer)
    importer.finalize()
    return projected, active_layers


def _project_viewport_bounds(
    group: _SourceGroup,
    building_rotation_deg: float,
) -> tuple[float, float, float, float] | None:
    if group.viewport_bounds is None:
        return None
    x0, y0, x1, y1 = group.viewport_bounds
    translation = Matrix44.translate(*group.translation, 0.0)
    rotation = Matrix44.z_rotate(math.radians(-building_rotation_deg))
    points = [translation.transform((x, y, 0.0))
              for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    if group.apply_wcs_rotation:
        points = [rotation.transform(point) for point in points]
    return (min(point.x for point in points), min(point.y for point in points),
            max(point.x for point in points), max(point.y for point in points))


def _direct_layer(
    document: Any,
    base_layer: str,
    sheet: CadSheetContract,
) -> str:
    layer_name = _model_layer_name(base_layer, sheet)
    if layer_name not in document.layers:
        _ensure_project_layer(document, base_layer, layer_name)
    return layer_name


def _translate_bounds(
    bounds: tuple[float, float, float, float],
    translation: tuple[float, float],
) -> tuple[float, float, float, float]:
    return (
        bounds[0] + translation[0],
        bounds[1] + translation[1],
        bounds[2] + translation[0],
        bounds[3] + translation[1],
    )


def _presentation_bay_translation(
    sheet: CadSheetContract,
    sheet_index: int,
) -> tuple[float, float]:
    """Keep non-WCS diagrams readable without using sheet-named layers.

    Plans stay at their Brief-derived WCS. Diagrams, schedules, and title
    notes have paper-sheet coordinates rather than site coordinates, so they
    are placed in widely separated model-space bays and selected by their own
    paper-space viewport. The source sheet remains discoverable through
    ``cad_sheet_id`` XDATA.
    """

    if sheet.model_kind not in _PRESENTATION_BAY_MODEL_KINDS:
        return (0.0, 0.0)
    bay_size_mm = 100_000.0
    return (bay_size_mm * (sheet_index + 1), 0.0)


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
    crop_bounds: tuple[float, float, float, float] | None = None,
) -> tuple[list[Any], str]:
    """Draw a true-north marker in WCS after the plan geometry is rotated."""

    layer = _direct_layer(document, "X-NORT", sheet)
    symbol_scale = 1.0
    if crop_bounds is not None:
        # Keep the direction symbol in the detail's reserved context margin,
        # with an 8 mm paper stem and 3 mm label, not outside the cropped view.
        symbol_scale = float(sheet.scale.partition(":")[2]) / 100.0
        origin = (crop_bounds[2] - 1000.0 * symbol_scale,
                  crop_bounds[3] - 1800.0 * symbol_scale)
    else:
        origin = (bounds[2] + 900.0, bounds[3] - 900.0)
    length = 800.0 * symbol_scale
    tip = (origin[0], origin[1] + length)
    entities: list[Any] = []
    stem = modelspace.add_line(origin, tip, dxfattribs={"layer": layer})
    entities.append(stem)
    for end in (
        (tip[0] - 180.0 * symbol_scale, tip[1] - 260.0 * symbol_scale),
        (tip[0] + 180.0 * symbol_scale, tip[1] - 260.0 * symbol_scale),
    ):
        entities.append(
            modelspace.add_line(tip, end, dxfattribs={"layer": layer})
        )
    label = modelspace.add_text(
        "N",
        dxfattribs={"layer": layer, "height": 300.0 * symbol_scale},
    )
    label.set_placement(
        Vec2(tip[0], tip[1] + 280.0 * symbol_scale),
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
        # LEFT text is baseline-aligned: reserve its height above the baseline
        # before centering it between the row's top and bottom grid lines.
        y = top_y - row_index * row_height - (row_height + text_height) / 2.0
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
        "sanitary": "P-ANNO",
        "structural": "S-ANNO",
    }[discipline_contract.discipline]
    entities = []
    if not sheet.basis_note_rows:
        raise ValueError(f"{sheet.sheet_id}: missing contracted basis note rows")
    for index, row in enumerate(sheet.basis_note_rows):
        value = row.text
        entities.append(
            _draw_text(
                document,
                modelspace,
                value,
                (0.0, 17_000.0 - index * 500.0),
                height=250.0,
                base_layer=text_layer,
                marker=(
                    "ENGINEERING_GAP"
                    if row.gap_code
                    else "DISCIPLINE_BASIS"
                ),
                sheet=sheet,
                discipline=discipline_contract.discipline,
                extra=(
                    f"gap_code={row.gap_code}" if row.gap_code else "basis_source=cad_package_contract",
                    f"basis_source_note_index={row.source_note_index}",
                    f"basis_page_number={sheet.basis_page_number}",
                    f"basis_page_count={sheet.basis_page_count}",
                ),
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
            host_wall_id = str(opening.get("host_wall_segment_id") or "")
            opening_display_id = _schedule_display_id(opening_id, prefix="OP")
            host_wall_display_id = _schedule_display_id(host_wall_id, prefix="WL")
            rows.append(
                [
                    opening_display_id,
                    opening.get("opening_type") or "",
                    floor_number,
                    opening.get("width_mm") or "NEEDS DATA",
                    opening.get("height_mm") or "NEEDS DATA",
                    opening.get("sill_height_mm") or 0,
                    host_wall_display_id,
                ]
            )
            markers.append(
                [
                    f"opening_id={opening_id}",
                    f"opening_display_id={opening_display_id}",
                    f"host_wall_segment_id={host_wall_id}",
                    f"host_wall_display_id={host_wall_display_id}",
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


def _schedule_display_id(value: object, *, prefix: str) -> str:
    """Return a stable drafting ID while preserving the full source ID in XDATA."""

    raw = str(value or "").strip()
    if not raw:
        return "NEEDS DATA"
    if len(raw) <= 18 and re.fullmatch(r"[A-Za-z0-9-]+", raw):
        return raw.upper()
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}-{digest}"


def _fixture_display_id(fixture_id: str, fixture_type: str) -> str:
    suffix = re.search(r"-([0-9]+)$", fixture_id)
    number = suffix.group(1) if suffix else hashlib.sha256(
        fixture_id.encode("utf-8")
    ).hexdigest()[:4].upper()
    return f"FX-{_fixture_type_abbreviation(fixture_type)}-{number}"


def _route_display_id(route_id: str) -> str:
    normalized = route_id.strip().upper()
    if len(normalized) <= 12 and re.fullmatch(r"[A-Z0-9-]+", normalized):
        return normalized
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:8].upper()
    return f"RT-{digest}"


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
        display_id = str(_mapping(fixture.get("source_ref")).get("display_id") or "")
        if not display_id:
            raise ValueError(f"Fixture {fixture_id} has no model-owned display reference")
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
        display_id = str(_mapping(route.get("source_ref")).get("display_id") or "")
        if not display_id:
            raise ValueError(f"Route {route_id} has no model-owned display reference")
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


def _select_sanitary_entities(document: Any, allowed_layers: set[str]) -> tuple[Any, ...]:
    # Architectural room dimensions remain editable in A-ARCH. Repeating them
    # across the sanitary overlay places long extension lines over pipe labels.
    entities = tuple(
        entity for entity in _select_base_entities(document, allowed_layers)
        if str(entity.dxf.get("layer", "")) != "A-DIMS"
    )
    fixture_types_by_room = {
        (_xdata_value(entity, "room_id"), _xdata_value(entity, "fixture_type"))
        for entity in entities
        if str(entity.dxf.layer) == "S-FIXT" and _xdata_value(entity, "fixture_id")
        and _xdata_value(entity, "room_id") and _xdata_value(entity, "fixture_type")
    }
    return tuple(
        entity for entity in entities
        if not (
            str(entity.dxf.layer) == "A-FIXT"
            and _xdata_value(entity, "quantity_source") == "false"
            and (
                _xdata_value(entity, "room_id"),
                _xdata_value(entity, "presentation_fixture_type"),
            ) in fixture_types_by_room
        )
    )


def _sanitary_plan_zone_source(
    document: Any,
    crop_bounds: tuple[float, float, float, float],
) -> tuple[Any, ...]:
    allowed_layers = _PLAN_CONTEXT_LAYERS | {
        "S-PIPE",
        "S-FIXT",
        "S-RISER",
        "S-VENT",
        "S-TEXT",
    }
    source_entities = _select_sanitary_entities(document, allowed_layers)
    fixture_entities_by_id: dict[str, list[Any]] = {}
    for entity in source_entities:
        fixture_id = _xdata_value(entity, "fixture_id")
        if str(entity.dxf.get("layer", "")) == "S-FIXT" and fixture_id:
            fixture_entities_by_id.setdefault(fixture_id, []).append(entity)
    fixture_ids_fully_in_crop = {
        fixture_id
        for fixture_id, fixture_entities in fixture_entities_by_id.items()
        if (
            fixture_bounds := _entity_bounds(fixture_entities)
        )
        and crop_bounds[0] <= fixture_bounds[0]
        and crop_bounds[1] <= fixture_bounds[1]
        and fixture_bounds[2] <= crop_bounds[2]
        and fixture_bounds[3] <= crop_bounds[3]
    }
    room_ids_fully_in_crop = {
        room_id
        for entity in source_entities
        if entity.dxftype() == "LWPOLYLINE"
        and "ROOM" in _xdata_values(entity)
        and (room_id := _xdata_value(entity, "room_id"))
        and (room_bounds := _entity_bounds((entity,)))
        and crop_bounds[0] <= room_bounds[0]
        and crop_bounds[1] <= room_bounds[1]
        and room_bounds[2] <= crop_bounds[2]
        and room_bounds[3] <= crop_bounds[3]
    }
    selected = [
        entity
        for entity in source_entities
        if _bounds_overlap(_entity_bounds((entity,)), crop_bounds)
        and not (
            (fixture_id := _xdata_value(entity, "fixture_id"))
            and (
                str(entity.dxf.get("layer", "")) == "S-FIXT"
                or "SANITARY_FIXTURE_CALLOUT" in _xdata_values(entity)
            )
            and fixture_id not in fixture_ids_fully_in_crop
        )
        and not (
            str(entity.dxf.get("layer", "")) == "A-FIXT"
            and _xdata_value(entity, "room_id") not in room_ids_fully_in_crop
        )
        and not (
            entity.dxftype() in {"TEXT", "MTEXT"}
            and "ROOM" in _xdata_values(entity)
            and _xdata_value(entity, "room_id") not in room_ids_fully_in_crop
        )
    ]
    selected_callout_keys = {
        key
        for entity in selected
        if entity.dxftype() == "LWPOLYLINE"
        and set(_xdata_values(entity))
        & {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}
        and (key := _callout_key(entity)) is not None
    }
    selected_ids = {id(entity) for entity in selected}
    selected.extend(
        entity
        for entity in source_entities
        if id(entity) not in selected_ids
        and entity.dxftype() in {"TEXT", "MTEXT"}
        and _callout_key(entity) in selected_callout_keys
    )
    return tuple(selected)


def _bounds_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return not (
        first[2] < second[0]
        or first[0] > second[2]
        or first[3] < second[1]
        or first[1] > second[3]
    )


def _bounds_within(
    candidate: tuple[float, float, float, float],
    container: tuple[float, float, float, float],
) -> bool:
    """Require contextual detail geometry to fit the declared crop entirely."""

    return (
        container[0] <= candidate[0]
        and container[1] <= candidate[1]
        and candidate[2] <= container[2]
        and candidate[3] <= container[3]
    )


def _wet_room_detail_source(
    document: Any,
    room_id: str,
) -> tuple[tuple[Any, ...], tuple[float, float, float, float], str] | None:
    """Select the contracted source room, never an arbitrary first room."""

    allowed_layers = _PLAN_CONTEXT_LAYERS | {
        "S-PIPE",
        "S-FIXT",
        "S-RISER",
        "S-VENT",
    }
    entities = _select_sanitary_entities(document, allowed_layers)
    fixture_room_ids = {
        fixture_room_id
        for entity in entities
        if str(entity.dxf.get("layer", "")) == "S-FIXT"
        and (fixture_room_id := _xdata_value(entity, "room_id"))
    }
    room_candidates = [
        entity
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and str(entity.dxf.get("layer", "")) == "A-ROOM"
        and (_xdata_value(entity, "room_id") or "") in fixture_room_ids
        and _xdata_value(entity, "room_id") == room_id
    ]
    if not room_candidates:
        return None

    focus_room = min(
        room_candidates,
        key=lambda entity: (
            _xdata_value(entity, "room_id") or "",
            _entity_bounds((entity,)),
        ),
    )
    focus_room_id = _xdata_value(focus_room, "room_id") or ""
    room_bounds = _entity_bounds((focus_room,))
    context_bounds = (
        room_bounds[0] - WET_ROOM_CONTEXT_MARGIN_MM,
        room_bounds[1] - WET_ROOM_CONTEXT_MARGIN_MM,
        room_bounds[2] + WET_ROOM_CONTEXT_MARGIN_MM,
        room_bounds[3] + WET_ROOM_CONTEXT_MARGIN_MM,
    )
    focus_fixture_ids = {
        fixture_id
        for entity in entities
        if _xdata_value(entity, "room_id") == focus_room_id
        and (fixture_id := _xdata_value(entity, "fixture_id"))
    }
    contextual_layers = {
        "A-WALL",
        "A-WALL-HATCH",
        "A-DOOR",
        "A-WIND",
        "A-FIXT",
        "S-PIPE",
        "S-FIXT",
        "S-RISER",
        "S-VENT",
    }

    def belongs_to_detail(entity: Any) -> bool:
        room_id = _xdata_value(entity, "room_id")
        fixture_id = _xdata_value(entity, "fixture_id")
        layer = str(entity.dxf.get("layer", ""))
        if room_id == focus_room_id:
            if (
                layer == "A-ROOM"
                and entity.dxftype() in {"TEXT", "MTEXT"}
                and "ROOM" in _xdata_values(entity)
            ):
                # The sheet title names the selected room. Keeping the floor-plan
                # label in this smaller detail viewport only gives fixture leaders
                # another large text block to cross; the source boundary and room
                # ID remain preserved in geometry/XDATA.
                return False
            if layer in {"A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND"}:
                bounds = _entity_bounds((entity,))
                return not (
                    bounds[2] < context_bounds[0] or bounds[0] > context_bounds[2]
                    or bounds[3] < context_bounds[1] or bounds[1] > context_bounds[3]
                )
            return True
        if layer == "S-FIXT":
            return fixture_id in focus_fixture_ids
        if layer not in contextual_layers:
            return False
        # A neighboring fixture can touch the wet-room context with one edge
        # while most of its geometry belongs to another room.  Importing that
        # whole entity creates a clipped, misleading detail.  Context-only
        # geometry therefore has to fit the source-backed crop completely.
        return _bounds_within(_entity_bounds((entity,)), context_bounds)

    return (
        tuple(entity for entity in entities if belongs_to_detail(entity)),
        context_bounds,
        focus_room_id,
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
    if sheet.model_kind == "wet_room_detail" and document is not None:
        if sheet.viewport_crop_mode != "source_wet_room":
            raise ValueError(
                f"{sheet.sheet_id} must declare source_wet_room viewport cropping"
            )
        if not sheet.viewport_crop_source_id:
            raise ValueError(f"{sheet.sheet_id} must declare its source room")
        wet_room_source = _wet_room_detail_source(document, sheet.viewport_crop_source_id)
        if wet_room_source is None:
            raise ValueError(f"{sheet.sheet_id} contracted room is missing from source CAD")
        entities, viewport_bounds, focus_room_id = wet_room_source
        if sheet.viewport_crop_bounds_mm is not None:
            viewport_bounds = sheet.viewport_crop_bounds_mm
            entities = tuple(
                entity
                for entity in entities
                if _bounds_overlap(_entity_bounds((entity,)), viewport_bounds)
            )
            if not entities:
                raise ValueError(
                    f"{sheet.sheet_id} wet-room detail zone contains no source geometry"
                )
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=True,
                viewport_bounds=viewport_bounds,
                viewport_crop_mode=sheet.viewport_crop_mode,
                viewport_crop_source_id=focus_room_id,
                viewport_crop_source_kind="room_boundary",
            ),
        )
    if sheet.model_kind == "sanitary_plan_zone" and document is not None:
        if sheet.viewport_crop_mode != "source_plan_zone":
            raise ValueError(
                f"{sheet.sheet_id} must declare source_plan_zone viewport cropping"
            )
        if not sheet.viewport_crop_source_id or sheet.viewport_crop_bounds_mm is None:
            raise ValueError(f"{sheet.sheet_id} must declare source plan-zone bounds")
        entities = _sanitary_plan_zone_source(
            document,
            sheet.viewport_crop_bounds_mm,
        )
        if not entities:
            raise ValueError(f"{sheet.sheet_id} source plan zone contains no CAD geometry")
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=True,
                viewport_bounds=sheet.viewport_crop_bounds_mm,
                viewport_crop_mode=sheet.viewport_crop_mode,
                viewport_crop_source_id=sheet.viewport_crop_source_id,
                viewport_crop_source_kind="plan_zone",
            ),
        )
    if sheet.model_kind == "sanitary_plan" and document is not None:
        entities = _select_sanitary_entities(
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


@dataclass(frozen=True)
class _ViewportSolution:
    scale: int
    twist_deg: int
    geometry_fill_ratio: float


def _requested_scale(display_scale: str) -> int:
    if not display_scale.startswith("1:"):
        return 0
    try:
        return int(display_scale.split(":", 1)[1])
    except ValueError:
        return 0


def _select_viewport_solution(
    bounds: tuple[float, float, float, float],
    display_scale: str,
    *,
    viewport_policy: object | None = None,
    sheet_context: str | None = None,
) -> _ViewportSolution:
    """Choose a paper-space scale/twist from primary source geometry only."""

    width = max(bounds[2] - bounds[0], 1.0)
    height = max(bounds[3] - bounds[1], 1.0)
    supported_scales = tuple(
        int(scale)
        for scale in getattr(viewport_policy, "allowed_scales", ())
        if int(scale) in SUPPORTED_SCALES
    ) or SUPPORTED_SCALES
    allowed_twists = tuple(
        int(twist)
        for twist in getattr(viewport_policy, "allowed_twists_deg", (0,))
        if int(twist) in {0, 90}
    ) or (0,)
    preferred_scale = int(
        getattr(viewport_policy, "preferred_scale", 0) or _requested_scale(display_scale)
    )
    requested_scale = max(_requested_scale(display_scale), preferred_scale)
    paper_width = float(
        getattr(viewport_policy, "drawing_zone_width_mm", A3_DRAWING_VIEWPORT_WIDTH_MM)
    )
    annotation_rail_width = float(
        getattr(viewport_policy, "annotation_rail_width_mm", 0.0)
    )
    paper_width -= annotation_rail_width * 2.0
    if paper_width <= 0.0:
        raise ValueError("annotation rails leave no usable drawing viewport width")
    paper_height = float(
        getattr(viewport_policy, "drawing_zone_height_mm", A3_DRAWING_VIEWPORT_HEIGHT_MM)
    )
    paper_height -= float(
        getattr(viewport_policy, "bottom_annotation_band_height_mm", 0.0)
    )
    paper_height -= float(
        getattr(viewport_policy, "top_annotation_band_height_mm", 0.0)
    )
    if paper_height <= 0.0:
        raise ValueError("annotation bands leave no usable drawing viewport height")
    candidates: list[_ViewportSolution] = []
    for twist_deg in allowed_twists:
        model_width, model_height = (
            (height, width) if twist_deg == 90 else (width, height)
        )
        minimum = max(model_width / paper_width, model_height / paper_height) * CAD_VIEWPORT_FIT_PADDING
        for scale in supported_scales:
            if scale < max(minimum, requested_scale):
                continue
            fill_ratio = (model_width * model_height) / max(
                (paper_width * scale) * (paper_height * scale),
                1.0,
            )
            candidates.append(
                _ViewportSolution(scale, twist_deg, fill_ratio))
            break
    if candidates:
        return min(
            candidates,
            key=lambda value: (value.scale, -value.geometry_fill_ratio, value.twist_deg),
        )
    context = f"{sheet_context}: " if sheet_context else ""
    raise ValueError(
        f"{context}Sheet bounds {width:.0f} x {height:.0f} mm exceed supported "
        f"A3 scales; requested={display_scale}, allowed_scales={supported_scales}, "
        f"allowed_twists_deg={allowed_twists}, usable_paper_mm="
        f"{paper_width:.0f}x{paper_height:.0f}"
    )


def _required_scale(
    bounds: tuple[float, float, float, float],
    display_scale: str,
    *,
    viewport_policy: object | None = None,
) -> int:
    return _select_viewport_solution(
        bounds,
        display_scale,
        viewport_policy=viewport_policy,
    ).scale


def _normalize_text_for_scale(
    entities: Sequence[Any],
    display_scale: str,
    *,
    minimum_paper_height_mm: float = _MIN_PAPER_TEXT_HEIGHT_MM,
    viewport_policy: object | None = None,
    viewport_bounds: tuple[float, float, float, float] | None = None,
    sheet_context: str | None = None,
) -> tuple[tuple[float, float, float, float], _ViewportSolution]:
    """Keep model-space annotations legible at the final fitted scale."""

    bounds = viewport_bounds or _entity_bounds(entities)
    solution = _select_viewport_solution(
        bounds,
        display_scale,
        viewport_policy=viewport_policy,
        sheet_context=sheet_context,
    )
    scale = solution.scale
    for _attempt in range(len(SUPPORTED_SCALES) + 1):
        required_model_height = minimum_paper_height_mm * scale
        for entity in entities:
            entity_type = entity.dxftype()
            if entity_type == "TEXT":
                if float(entity.dxf.get("height", 0.0)) < required_model_height:
                    entity.dxf.height = required_model_height
            elif entity_type == "MTEXT":
                if float(entity.dxf.get("char_height", 0.0)) < required_model_height:
                    entity.dxf.char_height = required_model_height

        bounds = viewport_bounds or _entity_bounds(entities)
        next_solution = _select_viewport_solution(
            bounds,
            display_scale,
            viewport_policy=viewport_policy,
            sheet_context=sheet_context,
        )
        if next_solution == solution:
            return bounds, solution
        solution = next_solution
        scale = solution.scale

    raise ValueError("Sheet annotation scale did not converge")


def _set_text_position(
    entity: Any,
    position: tuple[float, float],
    *,
    align: TextEntityAlignment = TextEntityAlignment.LEFT,
) -> None:
    if entity.dxftype() == "TEXT":
        entity.set_placement(Vec2(*position), align=align)
    elif entity.dxftype() == "MTEXT":
        entity.set_location(Vec2(*position), rotation=0.0)


def _set_text_value(entity: Any, value: str) -> None:
    if entity.dxftype() == "MTEXT":
        entity.text = value
    else:
        entity.dxf.text = value


def _set_xdata_property(entity: Any, key: str, value: str) -> None:
    try:
        tags = [
            (int(tag.code), tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)
            if not str(tag.value).startswith(f"{key}=")
        ]
    except (ezdxf.DXFValueError, AttributeError):
        tags = []
    entity.set_xdata(
        APPID_SCAFFOLD,
        [*tags, *xdata_strings(f"{key}={value}")],
    )


def _obstacle_segments(
    entities: Sequence[Any],
) -> tuple[tuple[tuple[float, float], tuple[float, float]], ...]:
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for entity in entities:
        if entity.dxftype() == "LINE":
            segments.append(
                (
                    (float(entity.dxf.start.x), float(entity.dxf.start.y)),
                    (float(entity.dxf.end.x), float(entity.dxf.end.y)),
                )
            )
        elif entity.dxftype() == "LWPOLYLINE":
            points = [
                (float(point[0]), float(point[1]))
                for point in entity.get_points("xy")
            ]
            segments.extend(zip(points, points[1:], strict=False))
        elif entity.dxftype() == "DIMENSION":
            angle = float(entity.dxf.get("angle", -1.0)) % 180.0
            origin = entity.dxf.defpoint
            start = entity.dxf.get("defpoint2")
            end = entity.dxf.get("defpoint3")
            if start is None or end is None:
                continue
            if math.isclose(angle, 0.0, abs_tol=0.01):
                segments.append(
                    ((float(start.x), float(origin.y)),
                     (float(end.x), float(origin.y)))
                )
            elif math.isclose(angle, 90.0, abs_tol=0.01):
                segments.append(
                    ((float(origin.x), float(start.y)),
                     (float(origin.x), float(end.y)))
                )
    return tuple(segments)


def _segment_bbox_intersects(
    segment: tuple[tuple[float, float], tuple[float, float]],
    bounds: tuple[float, float, float, float],
    *,
    clearance: float,
) -> bool:
    left, bottom, right, top = bounds
    segment_left = min(segment[0][0], segment[1][0])
    segment_right = max(segment[0][0], segment[1][0])
    segment_bottom = min(segment[0][1], segment[1][1])
    segment_top = max(segment[0][1], segment[1][1])
    return not (
        segment_right < left - clearance
        or segment_left > right + clearance
        or segment_top < bottom - clearance
        or segment_bottom > top + clearance
    )


def _subtract_axis_intervals(
    start: float,
    end: float,
    excluded: Sequence[tuple[float, float]],
) -> tuple[tuple[float, float], ...]:
    low, high = sorted((start, end))
    clipped = sorted(
        (
            max(low, min(interval)),
            min(high, max(interval)),
        )
        for interval in excluded
        if max(interval) > low and min(interval) < high
    )
    merged: list[tuple[float, float]] = []
    for interval_start, interval_end in clipped:
        if interval_end - interval_start <= 1.0:
            continue
        if merged and interval_start <= merged[-1][1] + 1.0:
            merged[-1] = (merged[-1][0], max(merged[-1][1], interval_end))
        else:
            merged.append((interval_start, interval_end))

    visible: list[tuple[float, float]] = []
    cursor = low
    for interval_start, interval_end in merged:
        if interval_start - cursor > 1.0:
            visible.append((cursor, interval_start))
        cursor = max(cursor, interval_end)
    if high - cursor > 1.0:
        visible.append((cursor, high))
    if start <= end:
        return tuple(visible)
    return tuple((segment_end, segment_start) for segment_start, segment_end in reversed(visible))


def _gap_grid_lines_around_room_labels(
    entities: list[Any],
    *,
    clearance_mm: float,
) -> None:
    """Break orthogonal grid graphics around labels without changing grid lineage."""

    label_bounds = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "ROOM" in _xdata_values(entity)
        and str(entity.dxf.get("text", "")).strip()
    ]
    if not label_bounds:
        return

    for entity in tuple(entities):
        if entity.dxftype() != "LINE" or "GRID" not in _xdata_values(entity):
            continue
        start = (float(entity.dxf.start.x), float(entity.dxf.start.y))
        end = (float(entity.dxf.end.x), float(entity.dxf.end.y))
        segments: tuple[
            tuple[tuple[float, float], tuple[float, float]], ...
        ] = ()
        if math.isclose(start[1], end[1], abs_tol=1.0):
            excluded = [
                (bounds[0] - clearance_mm, bounds[2] + clearance_mm)
                for bounds in label_bounds
                if bounds[1] - clearance_mm <= start[1] <= bounds[3] + clearance_mm
            ]
            visible = _subtract_axis_intervals(start[0], end[0], excluded)
            segments = tuple(
                ((segment_start, start[1]), (segment_end, end[1]))
                for segment_start, segment_end in visible
            )
        elif math.isclose(start[0], end[0], abs_tol=1.0):
            excluded = [
                (bounds[1] - clearance_mm, bounds[3] + clearance_mm)
                for bounds in label_bounds
                if bounds[0] - clearance_mm <= start[0] <= bounds[2] + clearance_mm
            ]
            visible = _subtract_axis_intervals(start[1], end[1], excluded)
            segments = tuple(
                ((start[0], segment_start), (end[0], segment_end))
                for segment_start, segment_end in visible
            )
        if not segments or segments == ((start, end),):
            continue

        layout = entity.get_layout()
        entity.dxf.start = (*segments[0][0], 0.0)
        entity.dxf.end = (*segments[0][1], 0.0)
        for segment_start, segment_end in segments[1:]:
            segment_entity = entity.copy()
            segment_entity.dxf.start = (*segment_start, 0.0)
            segment_entity.dxf.end = (*segment_end, 0.0)
            layout.add_entity(segment_entity)
            entities.append(segment_entity)


def _move_room_dimensions_outside_adjacent_rooms(entities: Sequence[Any]) -> None:
    boundaries = {
        marker: _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE" and "ROOM" in _xdata_values(entity)
        for marker in _xdata_values(entity)
        if re.fullmatch(r"object-\d+", marker)
    }
    if not boundaries:
        return

    for entity in entities:
        if entity.dxftype() != "DIMENSION":
            continue
        match = re.fullmatch(r"room-(\d+)-(?:width|length)", _xdata_value(entity, "dim_id") or "")
        if match is None:
            continue
        own_marker = f"object-{match.group(1)}"
        room = boundaries.get(own_marker)
        start = entity.dxf.get("defpoint2")
        end = entity.dxf.get("defpoint3")
        if room is None or start is None or end is None:
            continue
        origin = entity.dxf.defpoint
        angle = float(entity.dxf.get("angle", -1.0)) % 180.0
        horizontal = math.isclose(angle, 0.0, abs_tol=0.01)
        vertical = math.isclose(angle, 90.0, abs_tol=0.01)
        if horizontal:
            candidates = (room[1] - 300.0, room[3] + 300.0)
            current = float(origin.y)
        elif vertical:
            candidates = (room[0] - 300.0, room[2] + 300.0)
            current = float(origin.x)
        else:
            continue

        def segment_at(coordinate: float) -> tuple[tuple[float, float], tuple[float, float]]:
            if horizontal:
                return ((float(start.x), coordinate), (float(end.x), coordinate))
            return ((coordinate, float(start.y)), (coordinate, float(end.y)))

        selected = min(
            candidates,
            key=lambda coordinate: (
                sum(
                    _segment_bbox_intersects(
                        segment_at(coordinate), bounds, clearance=-50.0
                    )
                    for marker, bounds in boundaries.items()
                    if marker != own_marker
                ),
                abs(coordinate - current),
            ),
        )
        if math.isclose(selected, current, abs_tol=1.0):
            continue
        entity.dxf.defpoint = (
            selected if vertical else float(origin.x),
            selected if horizontal else float(origin.y),
            float(origin.z),
        )
        entity.render()


def _place_room_label_group(
    room_labels: Sequence[Any],
    room_bounds: tuple[float, float, float, float],
    obstacle_segments: Sequence[
        tuple[tuple[float, float], tuple[float, float]]
    ],
    occupied_bounds: Sequence[tuple[float, float, float, float]],
    *,
    clearance_mm: float,
    allow_external_band: bool,
    fit_to_room: bool,
) -> tuple[float, float, float, float] | None:
    ordered = sorted(
        room_labels,
        key=lambda entity: (
            "m2" in str(entity.dxf.get("text", "")).casefold()
            or "m²" in str(entity.dxf.get("text", "")).casefold(),
            str(entity.dxf.get("text", "")),
        ),
    )
    heights = [
        float(
            entity.dxf.get(
                "char_height" if entity.dxftype() == "MTEXT" else "height",
                250.0,
            )
        )
        for entity in ordered
    ]
    line_steps = [
        max(height * 1.45, 320.0 if fit_to_room else 420.0)
        for height in heights
    ]
    group_height = sum(line_steps)
    estimated_width = max(
        (
            max(len(str(entity.dxf.get("text", ""))), 1)
            * height
            * 0.62
            for entity, height in zip(ordered, heights, strict=True)
        ),
        default=500.0,
    )
    left, bottom, right, top = room_bounds
    room_width = max(right - left, 1.0)
    margin = (
        120.0
        if fit_to_room
        else min(max(max(heights, default=250.0) * 0.8, 120.0), room_width * 0.15)
    )
    x_candidates: tuple[float, ...] = (
        left + margin,
        left + clearance_mm,
        (left + right - estimated_width) / 2.0,
        right - clearance_mm - estimated_width,
        right - margin - estimated_width,
    )
    cursor_y = 0.0
    for entity, line_step in zip(ordered, line_steps, strict=True):
        _set_text_position(entity, (0.0, cursor_y))
        cursor_y -= line_step
    reference_bounds = _entity_bounds(ordered)
    min_x = left + margin - reference_bounds[0]
    max_x = right - margin - reference_bounds[2]
    if min_x <= max_x:
        x_candidates = (
            *x_candidates,
            *(min_x + (max_x - min_x) * step / 8 for step in range(9)),
        )
    min_y = bottom + margin - reference_bounds[1]
    max_y = top - margin - reference_bounds[3]
    fit_candidates = (
        tuple(min_y + (max_y - min_y) * step / 10 for step in range(11))
        if min_y <= max_y
        else ()
    )
    internal_y_candidates = (
        *fit_candidates,
        top - margin,
        top - clearance_mm,
        (bottom + top + group_height) / 2.0,
        bottom + clearance_mm + group_height,
        bottom + margin + group_height,
    )
    y_candidates = (
        *internal_y_candidates,
        *(
            (
                top + clearance_mm + group_height,
                bottom - clearance_mm,
            )
            if allow_external_band
            else ()
        ),
    )

    def score_position(
        anchor_x: float,
        anchor_y: float,
        required_clearance: float,
    ) -> tuple[float, float, float]:
        label_bounds = (
            reference_bounds[0] + anchor_x,
            reference_bounds[1] + anchor_y,
            reference_bounds[2] + anchor_x,
            reference_bounds[3] + anchor_y,
        )
        outside = (
            max(left + 120.0 - label_bounds[0], 0.0)
            + max(bottom + 120.0 - label_bounds[1], 0.0)
            + max(label_bounds[2] - right + 120.0, 0.0)
            + max(label_bounds[3] - top + 120.0, 0.0)
        )
        conflicts = sum(
            _segment_bbox_intersects(
                segment,
                label_bounds,
                clearance=required_clearance,
            )
            for segment in obstacle_segments
        )
        label_conflicts = sum(
            not (
                label_bounds[2] < occupied[0] - required_clearance
                or label_bounds[0] > occupied[2] + required_clearance
                or label_bounds[3] < occupied[1] - required_clearance
                or label_bounds[1] > occupied[3] + required_clearance
            )
            for occupied in occupied_bounds
        )
        edge_clearance = min(
            label_bounds[0] - left,
            right - label_bounds[2],
            label_bounds[1] - bottom,
            top - label_bounds[3],
        )
        conflict_score = float(conflicts + label_conflicts * 10)
        return (
            (conflict_score, outside, -edge_clearance)
            if allow_external_band
            else (outside, conflict_score, -edge_clearance)
        )

    best: tuple[tuple[float, float, float], tuple[float, float]] | None = None
    for anchor_y in y_candidates:
        for anchor_x in x_candidates:
            score = score_position(anchor_x, anchor_y, clearance_mm)
            if best is None or score < best[0]:
                best = (score, (anchor_x, anchor_y))

    if (
        fit_to_room
        and best is not None
        and best[0][1] > 0
        and min_x <= max_x
        and min_y <= max_y
    ):
        fine_clearance = min(clearance_mm, 40.0)
        fine_x = (
            *(min_x + step * 25.0 for step in range(int((max_x - min_x) / 25.0) + 1)),
            max_x,
        )
        fine_y = (
            *(min_y + step * 25.0 for step in range(int((max_y - min_y) / 25.0) + 1)),
            max_y,
        )
        for anchor_y in fine_y:
            for anchor_x in fine_x:
                score = score_position(anchor_x, anchor_y, fine_clearance)
                if score[1] == 0 and score[0] == 0:
                    best = (score, (anchor_x, anchor_y))
                    break
            if best[0][1] == 0:
                break

    if best is None:
        return None
    cursor_y = best[1][1]
    for entity, line_step in zip(ordered, line_steps, strict=True):
        _set_text_position(entity, (best[1][0], cursor_y))
        cursor_y -= line_step
    return _entity_bounds(ordered)


def _reflow_room_annotations(
    entities: Sequence[Any],
    *,
    clearance_mm: float,
    allow_external_band: bool = False,
    architecture_plan: bool = False,
) -> None:
    """Place room labels from their source boundary after WCS projection."""

    boundaries: dict[str, tuple[float, float, float, float]] = {}
    labels: dict[str, list[Any]] = {}
    for entity in entities:
        room_id = _xdata_value(entity, "room_id")
        if not room_id:
            continue
        markers = set(_xdata_values(entity))
        if entity.dxftype() == "LWPOLYLINE" and markers & {"ROOM", "RCP_ROOM"}:
            boundaries.setdefault(room_id, _entity_bounds((entity,)))
        elif entity.dxftype() in {"TEXT", "MTEXT"} and markers & {"ROOM", "RCP_ROOM"}:
            labels.setdefault(room_id, []).append(entity)

    obstacle_entities = [
        entity
        for entity in entities
        if (
            entity.dxftype() == "LINE"
            and "GRID" in _xdata_values(entity)
            and not architecture_plan
        )
        or set(_xdata_values(entity))
        & {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}
        or (
            _xdata_value(entity, "route_id")
            and str(entity.dxf.get("layer", "")).startswith("P-PIPE")
        )
        or (
            architecture_plan
            and str(entity.dxf.get("layer", "")).startswith("A-WALL")
            and entity.dxftype() in {"LINE", "LWPOLYLINE"}
        )
        or entity.dxftype() == "DIMENSION"
    ]
    obstacle_segments = _obstacle_segments(obstacle_entities)
    occupied_bounds: list[tuple[float, float, float, float]] = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and not (set(_xdata_values(entity)) & {"ROOM", "RCP_ROOM"})
        and str(entity.dxf.get("text", "")).strip()
    ]
    occupied_bounds.extend(
        _entity_bounds((entity,))
        for entity in entities
        if (
            (
                _xdata_value(entity, "fixture_id")
                and str(entity.dxf.get("layer", "")).startswith("P-FIXT")
            )
            or (
                architecture_plan
                and str(entity.dxf.get("layer", "")).startswith("A-FIXT")
                and _xdata_value(entity, "quantity_source") == "false"
            )
        )
        and entity.dxftype() not in {"TEXT", "MTEXT"}
    )
    room_order = sorted(
        labels,
        key=lambda room_id: (
            -(
                (boundaries.get(room_id, (0.0, 0.0, 0.0, 0.0))[2]
                - boundaries.get(room_id, (0.0, 0.0, 0.0, 0.0))[0])
                * (
                    boundaries.get(room_id, (0.0, 0.0, 0.0, 0.0))[3]
                    - boundaries.get(room_id, (0.0, 0.0, 0.0, 0.0))[1]
                )
            ),
            room_id,
        ),
    )
    for room_id in room_order:
        room_labels = labels[room_id]
        bounds = boundaries.get(room_id)
        if bounds is None:
            continue
        placed_bounds = _place_room_label_group(
            room_labels,
            bounds,
            obstacle_segments,
            occupied_bounds,
            clearance_mm=clearance_mm,
            allow_external_band=allow_external_band,
            fit_to_room=architecture_plan,
        )
        if placed_bounds is not None:
            occupied_bounds.append(placed_bounds)


def _reflow_rcp_annotations(entities: Sequence[Any]) -> None:
    room_boundaries = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and "RCP_ROOM" in _xdata_values(entity)
    ]
    if not room_boundaries:
        return
    plan_bounds = _union_bounds(room_boundaries)
    legend_rows = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and set(_xdata_values(entity)) & {"RCP_LEGEND", "RCP_MATERIAL_SCHEDULE"}
    ]
    legend_rows.sort(
        key=lambda entity: (
            "RCP_LEGEND" not in _xdata_values(entity),
            str(entity.dxf.get("text", "")),
        )
    )
    legend_x = plan_bounds[2] + 1_500.0
    legend_y = plan_bounds[3]
    for index, entity in enumerate(legend_rows):
        _set_text_position(entity, (legend_x, legend_y - index * 650.0))

    note_rows = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "RCP_NOTE" in _xdata_values(entity)
    ]
    for index, entity in enumerate(note_rows):
        _set_text_position(
            entity,
            (plan_bounds[0], plan_bounds[3] + 1_000.0 + index * 650.0),
        )


def _reflow_rcp_device_annotations(entities: Sequence[Any]) -> None:
    room_label_bounds = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "RCP_ROOM" in _xdata_values(entity)
    ]
    symbols: dict[str, Any] = {}
    for entity in entities:
        if entity.dxftype() not in {"CIRCLE", "INSERT"}:
            continue
        device_id = _xdata_value(entity, "device_id")
        if device_id and set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH"}:
            symbols.setdefault(device_id, entity)

    labels = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH"}
        and _xdata_value(entity, "device_id") in symbols
    ]
    occupied: list[tuple[float, float, float, float]] = []
    offsets = (
        (400.0, 300.0),
        (-400.0, 300.0),
        (400.0, -300.0),
        (-400.0, -300.0),
        (650.0, 0.0),
        (-650.0, 0.0),
        (0.0, 650.0),
        (0.0, -650.0),
    )
    for label in sorted(labels, key=lambda entity: _xdata_value(entity, "device_id") or ""):
        device_id = _xdata_value(label, "device_id")
        if not device_id:
            raise ValueError("RCP device annotation has no source device ID")
        symbol_bounds = _entity_bounds((symbols[device_id],))
        anchor = (
            (symbol_bounds[0] + symbol_bounds[2]) / 2.0,
            (symbol_bounds[1] + symbol_bounds[3]) / 2.0,
        )
        candidates: list[
            tuple[tuple[int, int, int], tuple[float, float], TextEntityAlignment]
        ] = []
        for index, offset in enumerate(offsets):
            position = (anchor[0] + offset[0], anchor[1] + offset[1])
            align = (
                TextEntityAlignment.RIGHT
                if offset[0] < 0.0
                else TextEntityAlignment.LEFT
            )
            _set_text_position(label, position, align=align)
            bounds = _entity_bounds((label,))
            room_conflicts = sum(
                not (
                    bounds[2] < room_bounds[0] - 100.0
                    or bounds[0] > room_bounds[2] + 100.0
                    or bounds[3] < room_bounds[1] - 100.0
                    or bounds[1] > room_bounds[3] + 100.0
                )
                for room_bounds in room_label_bounds
            )
            label_conflicts = sum(
                not (
                    bounds[2] < placed[0] - 100.0
                    or bounds[0] > placed[2] + 100.0
                    or bounds[3] < placed[1] - 100.0
                    or bounds[1] > placed[3] + 100.0
                )
                for placed in occupied
            )
            candidates.append(
                ((room_conflicts, label_conflicts, index), position, align)
            )
        _score, position, align = min(candidates, key=lambda row: row[0])
        _set_text_position(label, position, align=align)
        occupied.append(_entity_bounds((label,)))


def _callout_key(entity: Any) -> tuple[str, str] | None:
    route_id = _xdata_value(entity, "route_id")
    if route_id:
        return ("route", route_id)
    fixture_id = _xdata_value(entity, "fixture_id")
    if fixture_id:
        return ("fixture", fixture_id)
    return None


def _detach_sanitary_paper_callouts(
    entities: Sequence[Any],
    *,
    include_route_callouts: bool = True,
) -> tuple[_PaperSanitaryCallout, ...]:
    """Move source-linked sanitary callouts out of Model Space for plotting.

    The source fixture and pipe entities remain untouched.  Only the labels
    and leaders are replaced with Paper Space annotations so they cannot force
    an otherwise valid plan into a smaller viewport scale.
    """

    labels = {
        key: entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and str(entity.dxf.get("layer", "")).startswith("P-ANNO")
        and _xdata_value(entity, "source_layer") == "S-TEXT"
        and (key := _callout_key(entity)) is not None
    }
    callouts: list[_PaperSanitaryCallout] = []
    to_remove: list[Any] = []
    for leader in entities:
        if leader.dxftype() != "LWPOLYLINE":
            continue
        markers = set(_xdata_values(leader))
        if not markers & {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}:
            continue
        key = _callout_key(leader)
        points = list(leader.get_points("xy"))
        if key is None or not points:
            continue
        label = labels.get(key)
        # A cropped wet-room detail can contain the leader origin while the
        # source label is intentionally outside the crop.  Remove that copied
        # leader anyway: keeping it makes a false, unreadable paper-space
        # graphic.  Its source-linked identity still comes from the leader
        # XDATA and is retained in the route schedule/model geometry.
        to_remove.append(leader)
        if label is not None:
            to_remove.append(label)
        if key[0] == "route" and not include_route_callouts:
            continue
        anchor = (float(points[0][0]), float(points[0][1]))
        callouts.append(
            _PaperSanitaryCallout(
                kind=key[0],
                source_id=key[1],
                display_id=_xdata_value(label, "display_id") or _xdata_value(leader, "display_id") or "",
                anchor=anchor,
                fixture_type=(
                    _xdata_value(label, "fixture_type")
                    or _xdata_value(leader, "fixture_type")
                    or "fixture"
                ),
                route_type=(
                    _xdata_value(label, "type")
                    or _xdata_value(label, "pipe_type")
                    or _xdata_value(leader, "type")
                    or _xdata_value(leader, "pipe_type")
                    or "route"
                ),
                room_id=(
                    _xdata_value(label, "room_id")
                    or _xdata_value(leader, "room_id")
                    or ""
                ),
                source_status=(
                    _xdata_value(label, "source_status")
                    or _xdata_value(leader, "source_status")
                    or "needs_engineer_input"
                ),
            )
        )

    removed_ids: set[int] = set()
    for entity in to_remove:
        if id(entity) in removed_ids:
            continue
        removed_ids.add(id(entity))
        entity.destroy()
    return tuple(sorted(callouts, key=lambda item: (item.kind, item.source_id)))


def _detach_sanitary_room_callouts(
    entities: Sequence[Any],
    *,
    viewport_bounds: tuple[float, float, float, float] | None,
) -> tuple[_PaperSanitaryCallout, ...]:
    """Move source room names to the same rails as fixture labels on P plans."""

    boundaries: dict[str, tuple[float, float, float, float]] = {}
    labels: dict[str, list[Any]] = {}
    for entity in entities:
        room_id = _xdata_value(entity, "room_id")
        if not room_id or "ROOM" not in _xdata_values(entity):
            continue
        if entity.dxftype() == "LWPOLYLINE":
            boundaries.setdefault(room_id, _entity_bounds((entity,)))
        elif entity.dxftype() in {"TEXT", "MTEXT"}:
            labels.setdefault(room_id, []).append(entity)
    if not boundaries:
        return ()
    reference = viewport_bounds or _union_bounds(tuple(boundaries.values()))
    callouts: list[_PaperSanitaryCallout] = []
    for room_id, bounds in sorted(boundaries.items()):
        room_labels = labels.get(room_id, [])
        if not room_labels:
            continue
        name = _xdata_value(room_labels[0], "name") or ""
        area = next(
            (
                str(entity.dxf.get("text", ""))
                for entity in room_labels
                if "m2" in str(entity.dxf.get("text", "")).casefold()
                or "m²" in str(entity.dxf.get("text", "")).casefold()
            ),
            "AREA NEEDS INPUT",
        )
        if not name:
            continue
        center_x = (bounds[0] + bounds[2]) / 2.0
        center_y = (bounds[1] + bounds[3]) / 2.0
        if viewport_bounds is not None and not (
            viewport_bounds[0] <= center_x <= viewport_bounds[2]
            and viewport_bounds[1] <= center_y <= viewport_bounds[3]
        ):
            continue
        edges = (
            (bounds[0] - reference[0], (bounds[0], center_y)),
            (reference[2] - bounds[2], (bounds[2], center_y)),
            (reference[3] - bounds[3], (center_x, bounds[3])),
            (bounds[1] - reference[1], (center_x, bounds[1])),
        )
        anchor = min(edges, key=lambda item: item[0])[1]
        callouts.append(
            _PaperSanitaryCallout(
                kind="room",
                source_id=room_id,
                display_id=area,
                anchor=anchor,
                fixture_type="room",
                route_type="",
                room_id=room_id,
                source_status=_xdata_value(room_labels[0], "source_status") or "needs_data",
                display_name=name,
            )
        )
        for entity in room_labels:
            entity.destroy()
    return tuple(callouts)


def _wet_room_fixture_paper_callouts(
    entities: Sequence[Any],
) -> tuple[_PaperSanitaryCallout, ...]:
    """Build wet-room fixture callouts from projected geometry, never copied text.

    A detail sheet may crop a source room while original S-TEXT labels and
    leaders live in a whole-floor annotation lane.  Rebuilding the four
    fixture callouts from the P-FIXT entities keeps the plotted detail tied to
    its source geometry without importing off-sheet annotations.
    """

    by_fixture_id: dict[str, _PaperSanitaryCallout] = {}
    for entity in entities:
        if not str(entity.dxf.get("layer", "")).startswith("P-FIXT"):
            continue
        fixture_id = _xdata_value(entity, "fixture_id")
        bounds = _entity_bounds((entity,)) if fixture_id else None
        if not fixture_id or bounds is None or fixture_id in by_fixture_id:
            continue
        by_fixture_id[fixture_id] = _PaperSanitaryCallout(
            kind="fixture",
            source_id=fixture_id,
            display_id=_xdata_value(entity, "display_id") or "",
            anchor=((bounds[0] + bounds[2]) / 2.0, (bounds[1] + bounds[3]) / 2.0),
            fixture_type=_xdata_value(entity, "fixture_type") or "fixture",
            route_type="",
            room_id=_xdata_value(entity, "room_id") or "",
            source_status=_xdata_value(entity, "source_status") or "needs_engineer_input",
        )
    return tuple(sorted(by_fixture_id.values(), key=lambda item: item.source_id))


def _paper_space_point(viewport: Any, point: tuple[float, float]) -> tuple[float, float]:
    """Project one WCS point into an unrotated paper-space annotation point."""

    model_center = viewport.dxf.view_center_point
    paper_center = viewport.dxf.center
    model_per_paper_mm = float(viewport.dxf.view_height) / max(
        float(viewport.dxf.height),
        1.0,
    )
    twist = float(viewport.dxf.get("view_twist_angle", 0.0))
    delta_x = float(point[0]) - float(model_center.x)
    delta_y = float(point[1]) - float(model_center.y)
    view_x = delta_x * math.cos(twist) + delta_y * math.sin(twist)
    view_y = -delta_x * math.sin(twist) + delta_y * math.cos(twist)
    return (
        float(paper_center.x) + view_x / model_per_paper_mm,
        float(paper_center.y) + view_y / model_per_paper_mm,
    )


def _move_north_markers_to_paper(
    entities: Sequence[Any], modelspace: Any, layout: Any, viewport: Any,
) -> None:
    """Keep each sheet's orientation annotation out of other model views."""

    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    for entity in entities:
        if "WCS_NORTH" not in _xdata_values(entity):
            continue
        projected = entity.copy()
        projected.dxf.layer = "X-NORT"
        if projected.dxftype() == "LINE":
            projected.dxf.start = _paper_space_point(
                viewport, (entity.dxf.start.x, entity.dxf.start.y)
            )
            projected.dxf.end = _paper_space_point(
                viewport, (entity.dxf.end.x, entity.dxf.end.y)
            )
        elif projected.dxftype() == "TEXT":
            projected.dxf.height = float(entity.dxf.height) / scale
            projected.set_placement(
                Vec2(*_paper_space_point(
                    viewport, (entity.dxf.insert.x, entity.dxf.insert.y)
                )),
                align=TextEntityAlignment.CENTER,
            )
        else:
            raise ValueError(f"Unsupported north marker: {projected.dxftype()}")
        projected.set_xdata(APPID_SCAFFOLD, [
            (tag.code, "coordinate_frame=PAPER_SPACE"
             if str(tag.value).startswith("coordinate_frame=") else tag.value)
            for tag in entity.get_xdata(APPID_SCAFFOLD)
        ])
        layout.add_entity(projected)
        modelspace.delete_entity(entity)


def _draw_sanitary_paper_callouts(
    layout: Any,
    *,
    sheet: CadSheetContract,
    callouts: Sequence[_PaperSanitaryCallout],
    viewport: Any,
    audit_tag: str,
) -> None:
    """Draw source-linked fixture callouts in deterministic paper-space rails."""

    if not callouts or sheet.floor_number is None:
        return
    paper_points = {
        (callout.kind, callout.source_id): _paper_space_point(viewport, callout.anchor)
        for callout in callouts
    }
    viewport_center = viewport.dxf.center
    viewport_left = float(viewport_center.x) - float(viewport.dxf.width) / 2.0
    viewport_right = float(viewport_center.x) + float(viewport.dxf.width) / 2.0
    viewport_bottom = float(viewport_center.y) - float(viewport.dxf.height) / 2.0
    viewport_top = float(viewport_center.y) + float(viewport.dxf.height) / 2.0
    rail_gutter = float(
        getattr(sheet.viewport_policy, "annotation_rail_gutter_mm", 7.0)
    )
    annotation_band_height = float(
        getattr(sheet.viewport_policy, "bottom_annotation_band_height_mm", 0.0)
    )
    top_annotation_band_height = float(
        getattr(sheet.viewport_policy, "top_annotation_band_height_mm", 0.0)
    )
    required_annotation_height = 17.0
    if annotation_band_height < required_annotation_height:
        raise ValueError(
            f"{sheet.sheet_id} requires a {required_annotation_height:g} mm "
            "Paper Space annotation band"
        )

    source_callouts: list[SanitaryPaperCallout] = []
    callout_by_source_id: dict[str, _PaperSanitaryCallout] = {}
    for callout in callouts:
        if callout.kind not in {"fixture", "room"}:
            continue
        if not callout.display_id:
            raise ValueError(
                f"{sheet.sheet_id}: {callout.source_id} has no model-owned display reference"
            )
        source_callouts.append(
            SanitaryPaperCallout(
                source_id=callout.source_id,
                display_id=callout.display_id,
                fixture_type=callout.fixture_type,
                anchor=paper_points[(callout.kind, callout.source_id)],
                display_name_override=callout.display_name or None,
            )
        )
        callout_by_source_id[callout.source_id] = callout
    placements = layout_sanitary_paper_callouts(
        source_callouts,
        viewport_bounds=(viewport_left, viewport_bottom, viewport_right, viewport_top),
        rail_gutter_mm=rail_gutter,
        vertical_rail_width_mm=float(
            getattr(sheet.viewport_policy, "annotation_rail_width_mm", 0.0)
        ),
        top_annotation_band_height_mm=top_annotation_band_height,
        bottom_annotation_band_height_mm=annotation_band_height,
    )

    alignment_by_name = {
        "left": TextEntityAlignment.LEFT,
        "right": TextEntityAlignment.RIGHT,
        "center": TextEntityAlignment.CENTER,
    }
    for placement in placements:
        source = callout_by_source_id[placement.callout.source_id]
        xdata = xdata_strings(
            (
                "SANITARY_ROOM_CALLOUT"
                if source.kind == "room"
                else "SANITARY_FIXTURE_CALLOUT"
            ),
            f"cad_sheet_id={sheet.sheet_id}",
            (
                f"fixture_id={source.source_id}"
                if source.kind == "fixture"
                else f"source_id={source.source_id}"
            ),
            (
                f"fixture_type={source.fixture_type}"
                if source.kind == "fixture"
                else "room_label=true"
            ),
            f"room_id={source.room_id}",
            f"source_status={source.source_status}",
            "callout_display_status=paper_rail",
            "callout_placement=paper_space_rail",
            f"callout_side={placement.side}",
            f"display_id={placement.callout.display_id}",
            f"visible_name={placement.callout.display_name}",
            f"source_anchor_x_mm={source.anchor[0]:.3f}",
            f"source_anchor_y_mm={source.anchor[1]:.3f}",
            audit_tag,
        )
        leader = layout.add_lwpolyline(
            placement.leader_points,
            dxfattribs={"layer": "P-ANNO"},
        )
        leader.set_xdata(APPID_SCAFFOLD, xdata)
        endpoint = layout.add_circle(
            placement.leader_points[0],
            radius=0.55,
            dxfattribs={"layer": "P-ANNO"},
        )
        endpoint.set_xdata(
            APPID_SCAFFOLD,
            [*xdata, (1000, "callout_endpoint=dot")],
        )
        for text, position, height, role in (
            (placement.callout.display_name, placement.primary_position, 3.0, "name"),
            (placement.callout.display_id, placement.secondary_position, 2.5, "reference"),
        ):
            label = layout.add_text(
                text,
                dxfattribs={"layer": "P-ANNO", "height": height},
            )
            label.set_placement(
                Vec2(*position),
                align=alignment_by_name[placement.text_alignment],
            )
            label.set_xdata(
                APPID_SCAFFOLD,
                [*xdata, (1000, f"callout_label_role={role}")],
            )
    annotation_y = viewport_bottom - annotation_band_height + 2.5
    legend = layout.add_text(
        "FIXTURE KEY: WC WATER CLOSET | LAV LAVATORY | SHR SHOWER | FD FLOOR DRAIN | KS KITCHEN SINK",
        dxfattribs={"layer": "P-ANNO", "height": 2.5},
    )
    legend.set_placement(Vec2(viewport_left + rail_gutter, annotation_y))
    legend.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SANITARY_FIXTURE_LEGEND",
            f"cad_sheet_id={sheet.sheet_id}",
            "callout_placement=paper_space_rail",
            audit_tag,
        ),
    )
    pipe_legend = layout.add_text(
        "PIPE KEY: CW COLD WATER | DR DRAINAGE | VT VENT | HW HOT WATER | L LEVEL | R RISER LEVELS",
        dxfattribs={"layer": "P-ANNO", "height": 2.5},
    )
    pipe_legend.set_placement(
        Vec2(viewport_left + rail_gutter, annotation_y + 5.0)
    )
    pipe_legend.set_xdata(
        APPID_SCAFFOLD,
        xdata_strings(
            "SANITARY_PIPE_LEGEND",
            f"cad_sheet_id={sheet.sheet_id}",
            "callout_placement=paper_space_rail",
            audit_tag,
        ),
    )
    if sheet.model_kind in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
        # Dense coordination views keep fixture references at the point of
        # work. Route IDs, diameters, and slopes remain exact in their dedicated
        # schedule instead of becoming a bundle of leaders across the plan.
        route_note = layout.add_text(
            "ROUTE IDs, DIAMETERS AND SLOPES: SEE P-602 PIPE ROUTE SCHEDULE",
            dxfattribs={"layer": "P-ANNO", "height": 2.5},
        )
        route_note.set_placement(
            Vec2(viewport_left + rail_gutter, annotation_y + 10.0)
        )
        route_note.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                (
                    "SANITARY_DETAIL_ROUTE_REFERENCE"
                    if sheet.model_kind == "wet_room_detail"
                    else "SANITARY_PLAN_ROUTE_REFERENCE"
                ),
                f"cad_sheet_id={sheet.sheet_id}",
                "callout_placement=paper_space_rail",
                audit_tag,
            ),
        )


def _point_within_expanded_bounds(
    point: tuple[float, float],
    bounds: tuple[float, float, float, float],
    *,
    clearance: float,
) -> bool:
    return (
        bounds[0] - clearance <= point[0] <= bounds[2] + clearance
        and bounds[1] - clearance <= point[1] <= bounds[3] + clearance
    )


def _sanitary_route_lane_candidates(
    route_type: str,
    anchor: tuple[float, float],
    plan_bounds: tuple[float, float, float, float],
) -> list[tuple[float, tuple[float, float], TextEntityAlignment]]:
    left, bottom, right, top = plan_bounds
    lane_offsets = (0.0, -600.0, 600.0, -1_200.0, 1_200.0)
    candidates: list[
        tuple[float, tuple[float, float], TextEntityAlignment]
    ] = []
    for offset in lane_offsets:
        if route_type in {"drain", "soil", "waste"}:
            position = (
                left - 700.0,
                min(max(anchor[1] + offset, bottom), top),
            )
            align = TextEntityAlignment.RIGHT
        elif route_type.startswith("supply") or route_type in {"cw", "hw"}:
            position = (
                min(max(anchor[0] + offset, left), right),
                top + 700.0,
            )
            align = TextEntityAlignment.CENTER
        elif route_type in {"vent", "vt"}:
            position = (
                right + 700.0,
                min(max(anchor[1] + offset, bottom), top),
            )
            align = TextEntityAlignment.LEFT
        else:
            position = (
                left - 700.0,
                min(max(anchor[1] + offset, bottom), top),
            )
            align = TextEntityAlignment.RIGHT
        candidates.append((math.dist(anchor, position), position, align))
    return candidates


def _reflow_sanitary_callouts(entities: Sequence[Any]) -> None:
    room_boundaries_by_id = {
        room_id: _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and "ROOM" in _xdata_values(entity)
        and (room_id := _xdata_value(entity, "room_id"))
    }
    room_boundaries = list(room_boundaries_by_id.values())
    if not room_boundaries:
        return
    plan_bounds = _union_bounds(room_boundaries)
    labels = {
        key: entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and str(entity.dxf.get("layer", "")).startswith("P-ANNO")
        and _xdata_value(entity, "source_layer") == "S-TEXT"
        and (key := _callout_key(entity)) is not None
    }
    leaders: list[tuple[tuple[str, str], Any, tuple[float, float]]] = []
    for entity in entities:
        if entity.dxftype() != "LWPOLYLINE":
            continue
        markers = set(_xdata_values(entity))
        if not markers & {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}:
            continue
        key = _callout_key(entity)
        points = list(entity.get_points("xy"))
        if key is None or not points or key not in labels:
            continue
        leaders.append(
            (key, entity, (float(points[0][0]), float(points[0][1])))
        )
    if not leaders:
        return

    room_label_bounds = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "ROOM" in _xdata_values(entity)
    ]
    fixed_text_bounds = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _callout_key(entity) is None
    ]
    displayed_leaders: list[
        tuple[tuple[str, str], Any, tuple[float, float]]
    ] = []
    route_leaders_by_type: dict[
        str,
        list[tuple[tuple[str, str], Any, tuple[float, float]]],
    ] = {}
    for key, leader, anchor in sorted(leaders, key=lambda row: row[0]):
        if key[0] == "fixture":
            displayed_leaders.append((key, leader, anchor))
            continue
        label = labels[key]
        route_type = (
            _xdata_value(label, "type")
            or _xdata_value(label, "pipe_type")
            or "route"
        ).casefold()
        route_leaders_by_type.setdefault(route_type, []).append(
            (key, leader, anchor)
        )
    for route_type in sorted(route_leaders_by_type):
        route_leaders = route_leaders_by_type[route_type]
        representative = min(
            route_leaders,
            key=lambda row: (
                min(
                    sum(
                        _segment_bbox_intersects(
                            (row[2], position),
                            bounds,
                            clearance=120.0,
                        )
                        for bounds in room_label_bounds
                    )
                    for _radius, position, _align in (
                        _sanitary_route_lane_candidates(
                            route_type,
                            row[2],
                            plan_bounds,
                        )
                    )
                ),
                sum(
                    _point_within_expanded_bounds(
                        row[2],
                        bounds,
                        clearance=120.0,
                    )
                    for bounds in room_label_bounds
                ),
                sum(
                    _point_within_expanded_bounds(
                        row[2],
                        bounds,
                        clearance=120.0,
                    )
                    for bounds in fixed_text_bounds
                ),
                row[0][1],
            ),
        )
        displayed_leaders.append(representative)
        for key, leader, anchor in route_leaders:
            if key == representative[0]:
                continue
            label = labels[key]
            _set_text_value(label, "")
            leader.set_points((anchor, anchor))
            _set_xdata_property(
                label,
                "callout_display_status",
                "schedule_only",
            )
            _set_xdata_property(
                leader,
                "callout_display_status",
                "schedule_only",
            )
    leaders = displayed_leaders

    occupied_label_bounds: list[tuple[float, float, float, float]] = []
    placed_segments: list[
        tuple[tuple[float, float], tuple[float, float]]
    ] = []
    ordered = sorted(leaders, key=lambda row: (row[0], row[2][1], row[2][0]))
    angle_steps = (45.0, 135.0, -45.0, -135.0, 0.0, 90.0, 180.0, -90.0)
    for index, (key, leader, anchor) in enumerate(ordered):
        label = labels[key]
        display_id = (
            _route_display_id(key[1])
            if key[0] == "route"
            else _fixture_display_id(
                key[1],
                _xdata_value(label, "fixture_type") or "fixture",
            )
        )
        _set_text_value(label, display_id)
        candidate_positions: list[
            tuple[float, tuple[float, float], TextEntityAlignment]
        ] = []
        fixture_type = (
            _xdata_value(label, "fixture_type")
            or _xdata_value(leader, "fixture_type")
            or ""
        ).casefold()
        inline_fixture_tag = key[0] == "fixture" and fixture_type == "floor_drain"
        fixture_room_bounds = room_boundaries_by_id.get(
            _xdata_value(label, "room_id")
            or _xdata_value(leader, "room_id")
            or ""
        )
        if inline_fixture_tag:
            for radius in (350.0, 600.0, 850.0):
                for angle_offset in range(len(angle_steps)):
                    angle_deg = angle_steps[(index + angle_offset) % len(angle_steps)]
                    angle = math.radians(angle_deg)
                    candidate_positions.append(
                        (
                            radius,
                            (
                                anchor[0] + math.cos(angle) * radius,
                                anchor[1] + math.sin(angle) * radius,
                            ),
                            TextEntityAlignment.CENTER,
                        )
                    )
        elif key[0] == "fixture" and fixture_room_bounds is not None:
            left, bottom, right, top = fixture_room_bounds
            for radius in (350.0, 650.0, 950.0):
                for lane_offset in (0.0, -400.0, 400.0, -800.0, 800.0):
                    side_y = min(
                        max(anchor[1] + lane_offset, bottom),
                        top,
                    )
                    candidate_positions.extend(
                        (
                            (
                                radius,
                                (left - radius, side_y),
                                TextEntityAlignment.RIGHT,
                            ),
                            (
                                radius,
                                (right + radius, side_y),
                                TextEntityAlignment.LEFT,
                            ),
                        )
                    )
                candidate_positions.extend(
                    (
                        (
                            radius,
                            (min(max(anchor[0], left), right), top + radius),
                            TextEntityAlignment.CENTER,
                        ),
                        (
                            radius,
                            (min(max(anchor[0], left), right), bottom - radius),
                            TextEntityAlignment.CENTER,
                        ),
                    )
                )
        else:
            route_type = (
                _xdata_value(label, "type")
                or _xdata_value(label, "pipe_type")
                or "route"
            ).casefold()
            if key[0] == "route":
                candidate_positions.extend(
                    _sanitary_route_lane_candidates(
                        route_type,
                        anchor,
                        plan_bounds,
                    )
                )
            else:
                for radius in (550.0, 900.0, 1_300.0, 1_750.0):
                    for angle_offset in range(len(angle_steps)):
                        angle_deg = angle_steps[
                            (index + angle_offset) % len(angle_steps)
                        ]
                        angle = math.radians(angle_deg)
                        candidate_positions.append(
                            (
                                radius,
                                (
                                    anchor[0] + math.cos(angle) * radius,
                                    anchor[1] + math.sin(angle) * radius,
                                ),
                                TextEntityAlignment.CENTER,
                            )
                        )

        candidate_rows: list[
            tuple[
                tuple[int, int, int, int, int, float, int],
                tuple[float, float],
                TextEntityAlignment,
            ]
        ] = []
        for candidate_index, (radius, position, align) in enumerate(
            candidate_positions
        ):
                _set_text_position(
                    label,
                    position,
                    align=align,
                )
                label_bounds = _entity_bounds((label,))
                segment = (anchor, position)
                room_conflicts = sum(
                    (
                        not inline_fixture_tag
                        and _segment_bbox_intersects(
                            segment,
                            bounds,
                            clearance=120.0,
                        )
                    )
                    or not (
                        label_bounds[2] < bounds[0] - 120.0
                        or label_bounds[0] > bounds[2] + 120.0
                        or label_bounds[3] < bounds[1] - 120.0
                        or label_bounds[1] > bounds[3] + 120.0
                    )
                    for bounds in room_label_bounds
                )
                label_conflicts = sum(
                    not (
                        label_bounds[2] < bounds[0] - 120.0
                        or label_bounds[0] > bounds[2] + 120.0
                        or label_bounds[3] < bounds[1] - 120.0
                        or label_bounds[1] > bounds[3] + 120.0
                    )
                    for bounds in occupied_label_bounds
                )
                fixed_text_conflicts = sum(
                    not (
                        label_bounds[2] < bounds[0] - 120.0
                        or label_bounds[0] > bounds[2] + 120.0
                        or label_bounds[3] < bounds[1] - 120.0
                        or label_bounds[1] > bounds[3] + 120.0
                    )
                    for bounds in fixed_text_bounds
                )
                leader_conflicts = (
                    0
                    if inline_fixture_tag
                    else sum(
                        _segment_bbox_intersects(
                            segment,
                            (
                                min(placed[0][0], placed[1][0]),
                                min(placed[0][1], placed[1][1]),
                                max(placed[0][0], placed[1][0]),
                                max(placed[0][1], placed[1][1]),
                            ),
                            clearance=40.0,
                        )
                        for placed in placed_segments
                    )
                )
                outside = sum(
                    (
                        position[0] < plan_bounds[0],
                        position[0] > plan_bounds[2],
                        position[1] < plan_bounds[1],
                        position[1] > plan_bounds[3],
                    )
                )
                candidate_rows.append(
                    (
                        (
                            room_conflicts,
                            fixed_text_conflicts,
                            label_conflicts,
                            leader_conflicts,
                            outside,
                            radius,
                            candidate_index,
                        ),
                        position,
                        align,
                    )
                )
        _score, best_position, best_align = min(
            candidate_rows,
            key=lambda row: row[0],
        )
        _set_text_position(
            label,
            best_position,
            align=best_align,
        )
        if key[0] == "fixture":
            leader.set_points(
                (anchor, anchor) if inline_fixture_tag else (anchor, best_position)
            )
            fixture_status = (
                "inline_fixture_tag"
                if inline_fixture_tag
                else "visible_fixture_tag"
            )
            _set_xdata_property(
                label,
                "callout_display_status",
                fixture_status,
            )
            _set_xdata_property(
                leader,
                "callout_display_status",
                fixture_status,
            )
        else:
            leader.set_points((anchor, best_position))
            _set_xdata_property(
                label,
                "callout_display_status",
                "visible_representative",
            )
            _set_xdata_property(
                leader,
                "callout_display_status",
                "visible_representative",
            )
        occupied_label_bounds.append(_entity_bounds((label,)))
        if not inline_fixture_tag:
            placed_segments.append((anchor, best_position))


def _reflow_site_annotations(entities: Sequence[Any]) -> None:
    boundaries = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and "SITE_BOUNDARY" in _xdata_values(entity)
    ]
    if not boundaries:
        return
    left, bottom, right, top = _union_bounds(boundaries)
    marker_positions = {
        "SITE_BOUNDARY": (left, top + 1_000.0),
        "SITE_NOTE": (left, top + 2_000.0),
        "SITE_FEATURES_NEEDS_DATA": (left, top + 3_000.0),
        "SITE_ACCESS": ((left + right) / 2.0, bottom + 1_000.0),
    }
    for entity in entities:
        if entity.dxftype() not in {"TEXT", "MTEXT"}:
            continue
        markers = set(_xdata_values(entity))
        marker = next((name for name in marker_positions if name in markers), None)
        if marker is None:
            continue
        align = (
            TextEntityAlignment.CENTER
            if marker in {"ROAD_FRONTAGE", "SITE_ACCESS"}
            else TextEntityAlignment.LEFT
        )
        _set_text_position(entity, marker_positions[marker], align=align)

    road_notes = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "ROAD_FRONTAGE" in _xdata_values(entity)
    ]
    road_notes.sort(
        key=lambda entity: (
            _xdata_value(entity, "road_id") or "",
            _xdata_value(entity, "edge") or "",
        )
    )
    for index, entity in enumerate(road_notes):
        _set_text_position(
            entity,
            (left - 1_000.0, bottom + 1_000.0 + index * 1_000.0),
            align=TextEntityAlignment.RIGHT,
        )

    # Service and setback labels use a deterministic external rail so they do
    # not compete with dimensions or each other after WCS rotation.
    service_notes = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and set(_xdata_values(entity))
        & {"SITE_UTILITY", "SITE_DRAINAGE", "SITE_SETBACK"}
    ]
    service_notes.sort(
        key=lambda entity: (
            (
                2
                if "SITE_SETBACK" in _xdata_values(entity)
                else 1
                if "SITE_DRAINAGE" in _xdata_values(entity)
                else 0
            ),
            _xdata_value(entity, "feature_type") or "",
            _xdata_value(entity, "feature_id") or "",
        )
    )
    for index, entity in enumerate(service_notes):
        _set_text_position(
            entity,
            (right + 1_000.0, top - 1_000.0 - index * 1_000.0),
            align=TextEntityAlignment.LEFT,
        )


def _reflow_roof_annotations(entities: Sequence[Any]) -> None:
    planes = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and "ROOF_PLANE" in _xdata_values(entity)
    ]
    if not planes:
        return
    left, _bottom, _right, top = _union_bounds(planes)
    roof_notes = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and set(_xdata_values(entity)) & {"ROOF_PLANE", "ROOF_AREA"}
    ]
    roof_notes.sort(key=lambda entity: "ROOF_AREA" in _xdata_values(entity))
    for index, entity in enumerate(roof_notes):
        _set_text_position(entity, (left + 500.0, top - 800.0 - index * 900.0))


def _reflow_power_annotations(entities: Sequence[Any]) -> None:
    room_label_bounds = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "ROOM" in _xdata_values(entity)
    ]
    symbols = {
        device_id: entity
        for entity in entities
        if entity.dxftype() == "INSERT"
        and (device_id := _xdata_value(entity, "device_id"))
    }
    labels = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and "DEVICE" in _xdata_values(entity)
        and _xdata_value(entity, "device_id") in symbols
    ]
    occupied: list[tuple[float, float, float, float]] = []
    offsets = (
        (350.0, 350.0),
        (-350.0, 350.0),
        (350.0, -350.0),
        (-350.0, -350.0),
        (700.0, 0.0),
        (-700.0, 0.0),
        (0.0, 700.0),
        (0.0, -700.0),
    )
    for label in sorted(labels, key=lambda entity: _xdata_value(entity, "device_id") or ""):
        device_id = _xdata_value(label, "device_id")
        if not device_id:
            raise ValueError("Power device annotation has no source device ID")
        symbol = symbols[device_id]
        insertion = symbol.dxf.insert
        candidates: list[
            tuple[tuple[int, int, int], tuple[float, float], TextEntityAlignment]
        ] = []
        for index, offset in enumerate(offsets):
            position = (float(insertion.x) + offset[0], float(insertion.y) + offset[1])
            align = (
                TextEntityAlignment.RIGHT
                if offset[0] < 0.0
                else TextEntityAlignment.LEFT
            )
            _set_text_position(label, position, align=align)
            bounds = _entity_bounds((label,))
            room_conflicts = sum(
                not (
                    bounds[2] < room_bounds[0] - 100.0
                    or bounds[0] > room_bounds[2] + 100.0
                    or bounds[3] < room_bounds[1] - 100.0
                    or bounds[1] > room_bounds[3] + 100.0
                )
                for room_bounds in room_label_bounds
            )
            label_conflicts = sum(
                not (
                    bounds[2] < placed[0] - 100.0
                    or bounds[0] > placed[2] + 100.0
                    or bounds[3] < placed[1] - 100.0
                    or bounds[1] > placed[3] + 100.0
                )
                for placed in occupied
            )
            candidates.append(
                ((room_conflicts, label_conflicts, index), position, align)
            )
        _score, position, align = min(candidates, key=lambda row: row[0])
        _set_text_position(label, position, align=align)
        occupied.append(_entity_bounds((label,)))


def _reflow_sheet_annotations(
    entities: list[Any],
    model_kind: str,
    *,
    clearance_mm: float,
) -> None:
    if model_kind == "floor_plan":
        _move_room_dimensions_outside_adjacent_rooms(entities)
    _reflow_room_annotations(
        entities,
        clearance_mm=clearance_mm,
        architecture_plan=model_kind == "floor_plan",
    )
    if model_kind == "lighting_rcp":
        _reflow_rcp_annotations(entities)
        _reflow_rcp_device_annotations(entities)
    if model_kind == "power_plan":
        _reflow_power_annotations(entities)
    if model_kind in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
        _reflow_sanitary_callouts(entities)
        _reflow_room_annotations(
            entities,
            clearance_mm=clearance_mm,
            allow_external_band=True,
        )
    if model_kind == "site_plan":
        _reflow_site_annotations(entities)
    if model_kind == "roof_plan":
        _reflow_roof_annotations(entities)
    _gap_grid_lines_around_room_labels(
        entities,
        clearance_mm=clearance_mm + 5.0,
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
    if len(sheet.gap_codes) > 1:
        gap_note = f"GAPS: {len(sheet.gap_codes)} - SEE ASSUMPTIONS PDF"
    else:
        gap_note = "GAPS: " + (sheet.gap_codes[0] if sheet.gap_codes else "NONE DECLARED")
    notes = (
        (12.0, 60.0, sheet.watermark, 3.2, 1),
        (12.0, 54.0, f"SOURCE: {paper_source_status_label(sheet.source_status)}", 2.5, 7),
        (12.0, 48.0, gap_note, 2.5, 7),
        (
            112.0,
            60.0,
            f"SPEC V{package_contract.lineage.get('spec_version', 'SEE MANIFEST')}",
            2.5,
            7,
        ),
        (112.0, 54.0, "MODEL: SOURCE-LINKED", 2.5, 7),
        (112.0, 48.0, "TRACE: SEE MANIFEST / XDATA", 2.5, 7),
        (112.0, 42.0, "FORMULAS: CALC-TRUTH.JSON", 2.5, 7),
        (112.0, 36.0, "STANDARDS: STANDARDS-REPORT.JSON", 2.5, 7),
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
                base_layer="P-ANNO",
                text_layer="P-ANNO",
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
                    ("PIPE ID", 5_000.0),
                    ("SYSTEM", 3_000.0),
                    ("FL", 1_500.0),
                    ("DN mm", 2_500.0),
                    ("SLOPE", 2_500.0),
                    ("FLOW", 4_500.0),
                    ("MAT", 1_600.0),
                    ("STATUS", 3_000.0),
                ),
                route_groups[0][0],
                route_groups[0][1],
            ),
            (
                "PIPE ROUTE SCHEDULE 2/2",
                (
                    ("PIPE ID", 5_000.0),
                    ("SYSTEM", 3_000.0),
                    ("FL", 1_500.0),
                    ("DN mm", 2_500.0),
                    ("SLOPE", 2_500.0),
                    ("FLOW", 4_500.0),
                    ("MAT", 1_600.0),
                    ("STATUS", 3_000.0),
                ),
                route_groups[1][0],
                route_groups[1][1],
            ),
        ]
        table_results = []
        origin_x = 0.0
        for title, columns, rows, markers in table_specs:
            result = _draw_table(
                document,
                modelspace,
                sheet=sheet,
                discipline=discipline,
                title=title,
                columns=columns,
                rows=rows,
                row_markers=markers,
                base_layer="P-ANNO",
                text_layer="P-ANNO",
                origin=(origin_x, 0.0),
                row_height=900.0,
                text_height=400.0,
                title_text_height=500.0,
            )
            table_results.append(result)
            origin_x += sum(width for _name, width in columns) + 2_000.0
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
    footings = sorted(
        _rows(_mapping(composition.get("footings")).get("footings")),
        key=lambda footing: (
            not isinstance(footing.get("y_mm"), (int, float)),
            float(footing.get("y_mm") or 0.0),
            not isinstance(footing.get("x_mm"), (int, float)),
            float(footing.get("x_mm") or 0.0),
            str(footing.get("id") or footing.get("footing_id") or ""),
        ),
    )
    active_layers = {
        _direct_layer(document, "S-FOOT", sheet),
        _direct_layer(document, "S-ANNO", sheet),
    }
    entity_count = 0
    bounds: list[tuple[float, float, float, float]] = []
    coordinate_bounds: list[tuple[float, float, float, float]] = []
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
            layer = _direct_layer(document, "S-FOOT", sheet)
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
                source_layer="S-FOOT",
                extra=(
                    f"footing_id={footing_id}",
                    f"source_status={footing.get('source_status') or 'needs_engineer_input'}",
                ),
            )
            bounds.append((x - half_w, y - half_l, x + half_w, y + half_l))
            coordinate_bounds.append(
                (x - half_w, y - half_l, x + half_w, y + half_l)
            )
            entity_count += 1
            _draw_text(
                document,
                modelspace,
                f"F{index:02d}",
                (x, y),
                height=250.0,
                base_layer="S-ANNO",
                marker="STRUCTURAL_FOOTING_LABEL",
                sheet=sheet,
                discipline="structural",
                extra=(
                    f"footing_id={footing_id}",
                    "display_id_source=deterministic_sheet_order",
                ),
            )
            entity_count += 1
        else:
            _draw_text(
                document,
                modelspace,
                f"{footing_id}: PLAN COORDINATES NEED ENGINEER INPUT",
                (0.0, 8_000.0 - index * 700.0),
                height=300.0,
                base_layer="S-ANNO",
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
    if coordinate_bounds:
        left, _bottom, _right, top = _union_bounds(coordinate_bounds)
        note_rows = (
            "PRELIMINARY FOOTING LOCATIONS - NOT FOR CONSTRUCTION",
            "COLUMN, LOAD, MATERIAL AND SOIL BASIS NEEDS ENGINEER INPUT",
        )
        for note_index, note_value in enumerate(note_rows):
            y = top + 1_000.0 + note_index * 600.0
            _draw_text(
                document,
                modelspace,
                note_value,
                (left, y),
                height=300.0,
                base_layer="S-ANNO",
                marker="ENGINEERING_GAP",
                sheet=sheet,
                discipline="structural",
                extra=(
                    "STRUCTURAL_PRELIMINARY_ONLY",
                    "gap_code=STRUCTURAL_PRELIMINARY_ONLY",
                ),
            )
            bounds.append((left, y, left + len(note_value) * 210.0, y + 300.0))
            entity_count += 1
    if not footings:
        _draw_text(
            document,
            modelspace,
            "NO SOURCE-PROVEN FOOTING GEOMETRY",
            (0.0, 7_000.0),
            height=400.0,
            base_layer="S-ANNO",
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

    for sheet_index, sheet in enumerate(discipline_contract.sheets):
        # Entity extraction later uses the iterable of live graphics. Keep the
        # cursor in that same coordinate space because earlier sanitary sheets
        # may have removed model-space callouts before this sheet is built.
        sheet_entity_start = len(list(modelspace))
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
        viewport_bounds: tuple[float, float, float, float] | None = None
        viewport_crop: dict[str, Any] | None = None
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
                    group_viewport_bounds = _project_viewport_bounds(
                        group, package_contract.coordinate_system.building_rotation_deg,
                    )
                    projected_bounds.append(group_viewport_bounds or _entity_bounds(entities))
                    if group_viewport_bounds is not None:
                        viewport_bounds = group_viewport_bounds
                    if group.viewport_crop_mode is not None:
                        if group_viewport_bounds is None or not group.viewport_crop_source_id:
                            raise ValueError(
                                f"{sheet.sheet_id} crop metadata is incomplete"
                            )
                        viewport_crop = {
                            "mode": group.viewport_crop_mode,
                            "bounds_mm": group_viewport_bounds,
                            "source_kind": group.viewport_crop_source_kind,
                            "source_id": group.viewport_crop_source_id,
                            "source_bounds_mm": sheet.viewport_crop_bounds_mm,
                        }
            if not projected_entities:
                gap_layer = {
                    "architecture": "A-ANNO",
                    "electrical": "E-TEXT",
                    "sanitary": "P-ANNO",
                    "structural": "S-ANNO",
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
                    crop_bounds=viewport_bounds,
                )
                projected_entities.extend(north_entities)
                active_layers.add(north_layer)
                model_bounds = _union_bounds(
                    (model_bounds, _entity_bounds(north_entities))
                )
            entity_count = len(projected_entities) or 1
        else:
            model_bounds, entity_count, active_layers = direct

        sheet_entities = list(modelspace)[sheet_entity_start:]
        presentation_translation = _presentation_bay_translation(sheet, sheet_index)
        if presentation_translation != (0.0, 0.0):
            translation = Matrix44.translate(*presentation_translation, 0.0)
            for entity in sheet_entities:
                entity.transform(translation)
            model_bounds = _translate_bounds(model_bounds, presentation_translation)
            if viewport_bounds is not None:
                viewport_bounds = _translate_bounds(
                    viewport_bounds,
                    presentation_translation,
                )
        paper_callouts: tuple[_PaperSanitaryCallout, ...] = ()
        if sheet.model_kind in {"sanitary_plan", "sanitary_plan_zone"}:
            paper_callouts = _detach_sanitary_paper_callouts(
                sheet_entities,
                include_route_callouts=False,
            )
            if sheet.model_kind == "sanitary_plan_zone" and viewport_bounds is not None:
                paper_callouts = tuple(
                    callout
                    for callout in paper_callouts
                    if (
                        viewport_bounds[0] <= callout.anchor[0] <= viewport_bounds[2]
                        and viewport_bounds[1] <= callout.anchor[1] <= viewport_bounds[3]
                    )
                )
            paper_callouts = (
                *paper_callouts,
                *_detach_sanitary_room_callouts(
                    [entity for entity in sheet_entities if entity.is_alive],
                    viewport_bounds=viewport_bounds,
                ),
            )
            sheet_entities = [
                entity
                for entity in sheet_entities
                if bool(getattr(entity, "is_alive", True))
            ]
        elif sheet.model_kind == "wet_room_detail":
            paper_callouts = _wet_room_fixture_paper_callouts(sheet_entities)
            if viewport_bounds is not None:
                paper_callouts = tuple(
                    callout
                    for callout in paper_callouts
                    if (
                        viewport_bounds[0] <= callout.anchor[0] <= viewport_bounds[2]
                        and viewport_bounds[1] <= callout.anchor[1] <= viewport_bounds[3]
                    )
                )
            if sheet_entities and viewport_bounds is None:
                model_bounds = _entity_bounds(sheet_entities)
            entity_count = len(sheet_entities) or 1
        if sheet_entities:
            _reflow_sheet_annotations(
                sheet_entities,
                sheet.model_kind,
                clearance_mm=200.0,
            )
            minimum_paper_height = (
                _MIN_SITE_PAPER_TEXT_HEIGHT_MM
                if sheet.model_kind == "site_plan"
                else _MIN_PAPER_TEXT_HEIGHT_MM
            )
            model_bounds, viewport_solution = _normalize_text_for_scale(
                sheet_entities,
                sheet.scale,
                minimum_paper_height_mm=minimum_paper_height,
                viewport_policy=sheet.viewport_policy,
                viewport_bounds=viewport_bounds,
                sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
            )
            _reflow_sheet_annotations(
                sheet_entities,
                sheet.model_kind,
                clearance_mm=float(viewport_solution.scale),
            )
            model_bounds, viewport_solution = _normalize_text_for_scale(
                sheet_entities,
                sheet.scale,
                minimum_paper_height_mm=minimum_paper_height,
                viewport_policy=sheet.viewport_policy,
                viewport_bounds=viewport_bounds,
                sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
            )
        else:
            viewport_solution = _select_viewport_solution(
                model_bounds,
                sheet.scale,
                viewport_policy=sheet.viewport_policy,
                sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
            )
        actual_scale = viewport_solution.scale
        display_scale = "NTS" if sheet.scale == "NTS" else f"1:{actual_scale}"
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
            viewport_policy={
                **(
                    asdict(sheet.viewport_policy)
                    if sheet.viewport_policy is not None
                    else {}
                ),
                "display_scale": display_scale,
            },
            viewport_twist_deg=viewport_solution.twist_deg,
            viewport_crop=viewport_crop,
        )
        layout = document.layout(sheet.sheet_id)
        viewport = next(
            entity for entity in layout.query("VIEWPORT")
            if int(entity.dxf.get("id", 0)) > 1
            and int(entity.dxf.get("status", 0)) > 0
        )
        _move_north_markers_to_paper(sheet_entities, modelspace, layout, viewport)
        active_layers = {
            str(entity.dxf.layer) for entity in sheet_entities if entity.is_alive
        }
        _set_titleblock_scale(layout, display_scale)
        _annotate_paper_contract(
            layout,
            sheet=sheet,
            package_contract=package_contract,
            discipline_contract=discipline_contract,
        )
        if paper_callouts:
            viewport = next(
                (
                    entity
                    for entity in layout.query("VIEWPORT")
                    if int(entity.dxf.get("id", 0)) > 1
                    and int(entity.dxf.get("status", 0)) > 0
                ),
                None,
            )
            if viewport is None:
                raise ValueError(f"{sheet.sheet_id} is missing its paper-space viewport")
            _draw_sanitary_paper_callouts(
                layout,
                sheet=sheet,
                callouts=paper_callouts,
                viewport=viewport,
                audit_tag=audit_tag,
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
                "viewport_twist_deg": viewport_solution.twist_deg,
                "geometry_fill_ratio": round(viewport_solution.geometry_fill_ratio, 6),
                "viewport_policy": (
                    asdict(sheet.viewport_policy)
                    if sheet.viewport_policy is not None
                    else None
                ),
                "viewport_crop": viewport_crop,
                "viewport_crop_mode": sheet.viewport_crop_mode,
                "viewport_crop_source_id": sheet.viewport_crop_source_id,
                "viewport_crop_bounds_mm": sheet.viewport_crop_bounds_mm,
                "entity_count": entity_count,
                "source_status": sheet.source_status,
                "gap_codes": list(sheet.gap_codes),
                "active_layers": sorted(active_layers),
                "presentation_bay_translation_mm": list(presentation_translation),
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
                frozen_layers = all_sheet_layers - active_layers
                if discipline_contract.discipline in {"sanitary", "electrical"}:
                    frozen_layers |= {
                        layer for layer in active_layers
                        if layer.startswith("A-FIXT-")
                    }
                viewport.frozen_layers = sorted(frozen_layers)
                viewport.set_xdata(
                    APPID_SCAFFOLD,
                    [
                        *[(tag.code, tag.value) for tag in viewport.get_xdata(APPID_SCAFFOLD)],
                        *xdata_strings(
                            f"cad_sheet_id={sheet_id}",
                            f"frozen_sheet_layer_count={len(frozen_layers)}",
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
