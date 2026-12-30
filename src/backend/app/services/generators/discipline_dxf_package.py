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
from dataclasses import asdict, dataclass, replace
from typing import Any, Callable, Iterator, Mapping, Protocol, Sequence, TypedDict

import ezdxf
import numpy as np
from ezdxf.path import make_path
from ezdxf import bbox
from ezdxf.addons import Importer
from ezdxf.addons.drawing.properties import RenderContext
from ezdxf.blkrefs import BlockReferenceCounter
from ezdxf.enums import TextEntityAlignment
from ezdxf.entities import DXFGraphic, MText, get_font_name
from ezdxf.fonts import fonts
from ezdxf.math import Matrix44, Vec2

from app.services.generators.base import GeneratorInput
from app.services.generators.cad_package_contract import (
    CadDisciplineFileContract,
    CadPackageContract,
    CadSheetContract,
    CadViewportPolicy,
    paper_source_status_label,
    usable_cad_viewport_size_mm,
    annotation_legend_vertical_layout,
    wet_room_source_context,
)
from app.services.generators.cad_font_profile import apply_cad_font_style, canonical_cad_font, cad_callout_vertical_metrics
from app.services.generators.dxf_instance_attributes import (
    FOOTING_ATTRS, add_properties, center_grid_axis, place_symbol, show_tag, spec_revision,
)
from app.services.generators.opening_marks import print_opening_marks
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    CAD_VIEWPORT_FIT_PADDING,
    CANONICAL_LAYER_BY_NAME,
    DISCIPLINE_PACKAGE_LAYER_SCHEMA_VERSION,
    canonical_sanitary_pipe_type,
    xdata_strings,
)
from app.services.generators.sanitary_annotation_layout import (
    sanitary_leader_request,
    AnnotationSide,
    SanitaryPaperCallout,
    SanitaryPaperCalloutPlacement,
    layout_sanitary_paper_callouts,
    reflow_conflicted_paper_callouts,
)
from app.services.generators.orthogonal_annotation_route import (
    _FixedInkIndex,
    Bounds, Point, Route,
    AnnotationJointPlanningExceeded,
    AnnotationRouteRequest,
    AnnotationSearchBudget,
    CircularAnnotationObstacle,
    CircularAnnotationSource,
    horizontal_landing_route_hints,
    measure_annotation_rail_travel,
    route_orthogonal_annotation,
    route_orthogonal_annotations,
)
from app.services.generators.electrical_sld_presentation import fit_sld_symbols_to_paper
from app.services.generators.power_annotation_layout import (
    PowerLabelCandidate, PowerLabelRequest, PowerLabelLayoutOverflow,
    place_power_labels, plan_power_labels_with_rails,
)
from app.services.generators.electrical_symbol_registry import get_electrical_symbol
from app.services.generators.dxf_section_elevation_views import (
    fit_elevation_gap_notes,
    fit_elevation_dimension_lanes,
    fit_section_gap_notes,
)
from app.services.generators.roof_drainage_model import OUTLET_CAPACITY_MARKER
from app.services.calculators.roof_coverage_source import NOTE as ROOF_COVERAGE_NOTE, OUTLINE as ROOF_COVERAGE_OUTLINE
from app.services.generators.roof_material_presentation import (
    fit_roof_covering_hatch_to_paper, transform_roof_covering_hatch,
)
from app.services.generators.electrical_panel_presentation import (
    PanelPage, PanelPresentation, PANEL_MODEL_PER_PAPER_MM, panel_cad_text,
)
from app.services.generators.sanitary_schedule_presentation import (
    MODEL_PER_PAPER_MM as SANITARY_SCHEDULE_SCALE,
    SanitarySchedulePresentation, SchedulePage, build_sanitary_schedule_presentation,
    schedule_rows,
)


DISCIPLINE_PACKAGE_SCHEMA = "scaffold.cad_discipline_package/1"
SUPPORTED_SCALES = (20, 25, 50, 75, 100, 150, 200, 250, 500)
_MIN_PAPER_TEXT_HEIGHT_MM = 2.5
_MIN_SITE_PAPER_TEXT_HEIGHT_MM = 2.5


class _RcpRoomLabelFitError(ValueError):
    """Valid source text requires an external annotation reservation."""


@dataclass(frozen=True)
class _RcpRoomPaperCallout:
    room_id: str
    name: str
    ceiling: str
    anchor: tuple[float, float]
    source_tags: tuple[tuple[int, Any], ...]
    anchor_candidates: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class _ArchitecturalRoomPaperCallout:
    room_id: str
    name: str
    area: str
    anchor: tuple[float, float]
    source_tags: tuple[tuple[int, Any], ...]
    anchor_candidates: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class _RcpDevicePaperCallout:
    device_id: str
    name: str
    reference: str
    anchor: tuple[float, float]
    source_tags: tuple[tuple[int, Any], ...]
    compact_reference: bool = False


@dataclass(frozen=True)
class _PowerDevicePaperCallout(_RcpDevicePaperCallout):
    """A power label retains its device identity, not an RCP classification."""
    compact_reference: bool = False

_PLAN_CONTEXT_LAYERS = {
    "A-WALL",
    "A-WALL-HATCH",
    "A-DOOR",
    "A-WIND",
    "A-ROOM",
    "A-STAIR",
    "A-STAIR-OVERHEAD",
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

    def write_buffer(self, *, input_data: GeneratorInput | None = None) -> bytes: ...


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
    left, bottom, right, top = viewport.get_modelspace_limits()
    return float(left), float(bottom), float(right), float(top)


def _rcp_text_style(document: Any) -> str:
    """Pin the native face to the same regular font used by layout metrics."""
    return apply_cad_font_style(document, "SCAFFOLD-RCP-REGULAR")


def _is_fixture_insert(entity: Any) -> bool:
    return "SANITARY_FIXTURE" in _xdata_values(entity) if entity.dxftype() == "INSERT" else False


def _is_item_insert(entity: Any) -> bool:
    return entity.dxftype() == "INSERT" and bool(
        {"SANITARY_FIXTURE", "DEVICE", "OPENING", "STRUCTURAL_COLUMN_SOURCE", "STRUCTURAL_FOOTING_SOURCE",
         "ARCH_DETAIL", "RCP_LIGHT", "RCP_SWITCH", "GRID"}.intersection(_xdata_values(entity))
    )


def _opening_parts(entity: Any) -> Iterator[Any]:
    """Measure the separate outlines of one plan symbol in WCS without exploding the INSERT."""
    if entity.dxftype() == "INSERT" and {"OPENING", "ARCH_DETAIL", "GRID"}.intersection(_xdata_values(entity)):
        yield from entity.virtual_entities()
    else:
        yield entity


def _plotted_geometry(entities: Sequence[Any]) -> Iterator[Any]:
    for entity in entities:
        if _is_item_insert(entity):
            # bbox.extents normally includes even invisible ATTRIB strings.
            # Measure the transformed ink for crops, scales and label clearance,
            # leaving the editable INSERT intact in Model Space.
            yield from entity.virtual_entities()
            yield from (attr for attr in entity.attribs
                        if not attr.is_invisible and not attr.dxf.get("invisible", 0))
        else:
            yield entity


def _entity_bounds(entities: Sequence[Any], *, fast: bool = True) -> tuple[float, float, float, float]:
    if not entities:
        return (0.0, 0.0, 10_000.0, 7_000.0)
    extents = bbox.extents(_plotted_geometry(entities), fast=fast)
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
        "civil_v2_detail",
        "architecture_index",
        "electrical_basis",
        "sanitary_basis",
        "structural_basis",
        "building_elevations",
        "building_section",
        "electrical_single_line_diagram",
        "opening_schedule",
        "panel_load_schedule",
        "panel_protective_detail",
        "fixture_schedule",
        "pipe_route_schedule",
        "sanitary_riser_diagram",
        "schedule",
    }
)


def _required_viewport_policy(sheet: CadSheetContract) -> CadViewportPolicy:
    policy = sheet.viewport_policy
    if policy is None:
        raise ValueError(f"{sheet.sheet_id}: viewport policy is required")
    return policy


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
        "civil_v2_ring_plan": "ROOF",
    }.get(sheet.model_kind)
    if (sheet.model_kind == "lighting_rcp" and sheet.rcp_annotation_mode == "full_detail"
            and _required_viewport_policy(sheet).oversize_fallback == "full_floor_rcp_detail"):
        view_role = "RCPFULLDETAIL"
    elif sheet.model_kind == "lighting_rcp" and sheet.viewport_crop_mode == "source_rcp_room":
        match = re.fullmatch(r"E-1[0-9]+-R([0-9]+)", sheet.sheet_id)
        if match is None:
            raise ValueError(f"{sheet.sheet_id}: invalid RCP room detail ID")
        view_role = f"RCPDETAIL{int(match.group(1)):02d}"
    elif sheet.model_kind == "power_plan" and sheet.viewport_crop_mode == "source_plan_zone":
        match = re.fullmatch(
            r"F([1-9][0-9]*)-POWER-Z0*([1-9][0-9]*)",
            sheet.viewport_crop_source_id or "",
        )
        if match is None or int(match.group(1)) != sheet.floor_number:
            raise ValueError(
                f"{sheet.sheet_id} has an invalid power plan-zone source ID"
            )
        view_role = f"PWRZONE{int(match.group(2)):02d}"
    elif sheet.model_kind == "sanitary_plan_zone":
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
    if sheet.floor_number is not None and (
        sheet.model_kind in _FLOOR_SCOPED_MODEL_KINDS or sheet.model_kind == "civil_v2_beam_plan"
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
                # Floor master, overview, zones and details describe the same
                # item. A view is never an extra quantity for the BOQ.
                *(("quantity_source=false", f"view_role={sheet.model_kind}")
                  if _is_item_insert(source_entity) else ()),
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


def _import_item_definition(importer: Importer, name: str) -> None:
    """Share one metric definition across all sheets without sharing instance data."""
    source = importer.source.blocks[name]
    existing = name in importer.target.blocks
    # Without this registration finalize() renames a reused symbol per group.
    # Importer copies ATTDEFs and geometry, but drops block units and XDATA.
    target = importer.target.blocks[importer.import_block(name, rename=False)]
    if not existing:
        target.units = source.units
    if (target.block is None or source.block is None or target.units != source.units
            or target.block.dxf.base_point != source.block.dxf.base_point):
        raise ValueError(f"Conflicting item block coordinates for {name}")
    for original, copy in zip(source, target, strict=True):
        if original.dxftype() != copy.dxftype():
            raise ValueError(f"Incompatible item block geometry for {name}")
        if original.dxftype() == "ATTDEF" and (
            original.dxf.tag != copy.dxf.tag or original.dxf.flags != copy.dxf.flags
        ):
            raise ValueError(f"Incompatible item attribute definition for {name}")
        if not existing and original.has_xdata(APPID_SCAFFOLD):
            # Only the generic contour role and recipe belong in this block.
            copy.set_xdata(APPID_SCAFFOLD, original.get_xdata(APPID_SCAFFOLD))
        if existing and _xdata_values(original) != _xdata_values(copy):
            raise ValueError(f"Conflicting item contour recipe for {name}")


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
    for name in dict.fromkeys(entity.dxf.name for entity in group.entities if _is_item_insert(entity)):
        _import_item_definition(importer, name)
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
        # Importer appends one graphic to the target layout on success.
        # Both indexed length and lookup include destroyed slots, so check only
        # the appended slot and its liveness. Earlier sheets may leave dead slots.
        before = len(target_modelspace)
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
        if len(target_modelspace) != before + 1 or not target_modelspace[before].is_alive:
            raise ValueError(
                f"Unsupported DXF entity during discipline projection: "
                f"{source_entity.dxftype()} on {source_layer}"
            )
        target_entity = target_modelspace[before]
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
        if _is_item_insert(source_entity):
            # Importer copies each INSERT's attached ATTRIBs. Leave layer 0
            # inherited and remap explicit floor layers, including the SEQEND.
            # INSERT.transform below moves its own attributes exactly once.
            for part in target_entity.all_sub_entities():
                if part.dxf.layer == source_layer:
                    part.dxf.layer = target_layer
        is_roof_covering = (source_entity.dxftype() == "HATCH"
                            and "ROOF_MATERIAL" in _xdata_values(source_entity))
        if group.translation != (0.0, 0.0):
            if is_roof_covering:
                transform_roof_covering_hatch(target_entity, translation)
            else:
                target_entity.transform(translation)
        if group.apply_wcs_rotation and building_rotation_deg:
            if is_roof_covering:
                transform_roof_covering_hatch(target_entity, wcs_rotation)
            else:
                target_entity.transform(wcs_rotation)
            if source_entity.dxftype() in {"TEXT", "MTEXT"}:
                # Geometry follows the site bearing, while drafting text keeps
                # its authored reading direction. Otherwise south/east-facing
                # projects require the engineer to rotate the whole sheet.
                target_entity.dxf.rotation = float(
                    source_entity.dxf.get("rotation", 0.0)
                )
            elif source_entity.dxftype() == "INSERT" and "GRID" in _xdata_values(source_entity):
                for attribute in target_entity.attribs:
                    attribute.dxf.rotation = 0.0
                    if attribute.dxf.tag == "AXIS":
                        center_grid_axis(attribute, target_entity.dxf.insert)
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
    for entity in projected:
        if entity.dxftype() == "DIMENSION":
            # Importer intentionally drops anonymous dimension geometry.
            # Rebuild from the transformed definition points and actual style;
            # do not rely on a viewer to repair missing numerical labels.
            # Copied virtual content otherwise masks later rebuilt text bounds.
            entity.virtual_block_content = None
            entity.render()
    if sheet.model_kind == "power_plan" and group.viewport_bounds is not None:
        from app.services.generators.stair_presentation import reflow_direction_label_in_crop

        x0, y0, x1, y1 = group.viewport_bounds
        corners = [translation.transform((x, y, 0.)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        if group.apply_wcs_rotation:
            corners = [wcs_rotation.transform(point) for point in corners]
        crop = _project_viewport_bounds(group, building_rotation_deg)
        if crop is None:
            raise ValueError(f"{sheet.sheet_id}: projected source crop is required")
        for entity in projected:
            reflow_direction_label_in_crop(entity, projected, crop,
                _required_viewport_policy(sheet).preferred_scale or 50,
                crop_polygon=[(point.x, point.y) for point in corners], in_place=True)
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


def _complete_wet_room_final_context(
    document: Any,
    modelspace: Any,
    groups: Sequence[_SourceGroup],
    *,
    sheet: CadSheetContract,
    discipline: str,
    bounds: tuple[float, float, float, float],
    building_rotation_deg: float,
    presentation_translation: tuple[float, float],
) -> tuple[list[Any], set[str], tuple[_SourceGroup, ...]]:
    """Revisit real physical context and retain its source identity for closure."""
    added: list[Any] = []
    layers: set[str] = set()
    completed_groups: list[_SourceGroup] = []
    for group in groups:
        retained = {id(entity) for entity in group.entities}
        sources = _select_sanitary_entities(
            group.document, {"A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND"},
        )
        matrix = Matrix44.chain(
            Matrix44.translate(*group.translation, 0.0),
            Matrix44.z_rotate(math.radians(-building_rotation_deg if group.apply_wcs_rotation else 0.0)),
            Matrix44.translate(*presentation_translation, 0.0),
        )
        selected = []
        joinery: dict[str, list[tuple[Any, tuple[float, float, float, float]]]] = {}
        for entity in sources:
            projected = entity.copy()
            projected.transform(matrix)
            entity_bounds = _entity_bounds((projected,))
            if entity.dxf.layer in {"A-WALL", "A-WALL-HATCH"}:
                if id(entity) not in retained and _bounds_overlap(entity_bounds, bounds):
                    selected.append(entity)
            elif opening_id := _xdata_value(entity, "opening_id"):
                joinery.setdefault(opening_id, []).append((entity, entity_bounds))
        # Do not import a partial neighboring door/window merely because one
        # primitive touches the new margin. Preserve its complete source symbol.
        for parts in joinery.values():
            if all(_bounds_within(part_bounds, bounds) for _, part_bounds in parts):
                selected.extend(entity for entity, _ in parts if id(entity) not in retained)
        completed_groups.append(replace(group, entities=(*group.entities, *selected)))
        if not selected:
            continue
        projected, projected_layers = _project_group(
            document, modelspace, replace(group, entities=tuple(selected)),
            sheet=sheet, discipline=discipline, building_rotation_deg=building_rotation_deg,
        )
        if presentation_translation != (0.0, 0.0):
            translation = Matrix44.translate(*presentation_translation, 0.0)
            for entity in projected:
                entity.transform(translation)
        added.extend(projected)
        layers.update(projected_layers)
    return added, layers, tuple(completed_groups)


def _presentation_bay_translation(
    sheet: CadSheetContract,
    sheet_index: int,
    model_bounds: tuple[float, float, float, float],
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
    # Legacy source diagrams already carry cursor offsets. Adding a bay to
    # those offsets can place a riser inside the next shared-layer schedule.
    # Rebase the presentation only; relative geometry and WCS plans stay intact.
    center_x = (model_bounds[0] + model_bounds[2]) / 2.0
    center_y = (model_bounds[1] + model_bounds[3]) / 2.0
    return (bay_size_mm * (sheet_index + 1) - center_x, -center_y)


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
    from app.services.opening_register import classify_openings, opening_marks, opening_schedule_type

    floors = _rows(_mapping(drawing_set_payload.get("composition")).get("floors"))
    classified = [
        (int(floor.get("floor_number") or 0), classify_openings(_rows(floor.get("openings")), _rows(floor.get("rooms"))))
        for floor in floors
    ]
    marks = opening_marks([key for _, openings in classified for opening in openings
                           if (key := opening_schedule_type(opening)) is not None])
    for floor_number, openings in classified:
        for opening in openings:
            key = opening_schedule_type(opening)
            mark = marks[key] if key is not None else ""
            opening_id = str(opening.get("id") or "")
            host_wall_id = str(opening.get("host_wall_segment_id") or "")
            opening_display_id = _schedule_display_id(opening_id, prefix="OP")
            host_wall_display_id = _schedule_display_id(host_wall_id, prefix="WL")
            rows.append(
                [
                    opening_display_id,
                    mark,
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
                    *([f"type_mark={mark}"] if mark else []),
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


def _number_display(value: object, *, suffix: str = "") -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        return f"{float(value):g}{suffix}"
    return f"{value}{suffix}"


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


def _fixture_pipe_schedule_rows(
    drawing_set_payload: Mapping[str, Any],
) -> tuple[
    list[list[object]],
    list[list[object]],
    list[list[object]],
    list[list[object]],
]:
    fixtures, routes = schedule_rows(drawing_set_payload)
    return ([list(row.values) for row in fixtures], [list(row.markers) for row in fixtures],
            [list(row.values) for row in routes], [list(row.markers) for row in routes])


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


def _complete_sanitary_fixture_ids(
    source_entities: Sequence[Any],
    crop_bounds: tuple[float, float, float, float],
) -> set[str]:
    fixture_entities_by_id: dict[str, list[Any]] = {}
    for entity in source_entities:
        fixture_id = _xdata_value(entity, "fixture_id")
        if str(entity.dxf.get("layer", "")) == "S-FIXT" and fixture_id:
            fixture_entities_by_id.setdefault(fixture_id, []).append(entity)
    return {
        fixture_id
        for fixture_id, fixture_entities in fixture_entities_by_id.items()
        if (
            fixture_bounds := _entity_bounds(fixture_entities)
        )
        and crop_bounds[0]-1e-6 <= fixture_bounds[0]
        and crop_bounds[1]-1e-6 <= fixture_bounds[1]
        and fixture_bounds[2] <= crop_bounds[2]+1e-6
        and fixture_bounds[3] <= crop_bounds[3]+1e-6
    }


def _sanitary_plan_zone_source(
    document: Any,
    crop_bounds: tuple[float, float, float, float],
) -> tuple[Any, ...]:
    allowed_layers = _PLAN_CONTEXT_LAYERS | {"S-PIPE", "S-FIXT", "S-RISER", "S-VENT", "S-TEXT"}
    source_entities = _select_sanitary_entities(document, allowed_layers)
    from shapely.geometry import LineString, box

    fixture_ids_fully_in_crop = _complete_sanitary_fixture_ids(source_entities, crop_bounds)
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
    clip = box(*crop_bounds)
    visible_partial_outlines: set[str] = set()
    if not room_ids_fully_in_crop:
        for entity in source_entities:
            if (entity.dxftype() != "LWPOLYLINE" or str(entity.dxf.layer) != "A-ROOM"
                    or "ROOM" not in _xdata_values(entity)):
                continue
            points = list(entity.get_points("xy"))
            room_id = _xdata_value(entity, "room_id")
            if room_id and len(points) >= 3 and LineString([*points, points[0]]).intersection(clip).length > 0:
                visible_partial_outlines.add(room_id)
    selected = [
        entity
        for entity in source_entities
        if _overlaps_crop(entity, crop_bounds)
        and not (
            (fixture_id := _xdata_value(entity, "fixture_id"))
            and (
                str(entity.dxf.get("layer", "")) == "S-FIXT"
                or "SANITARY_FIXTURE_CALLOUT" in _xdata_values(entity)
                or (entity.dxftype() in {"TEXT", "MTEXT"}
                    and "SANITARY_FIXTURE" in _xdata_values(entity))
            )
            and fixture_id not in fixture_ids_fully_in_crop
        )
        and not (
            str(entity.dxf.get("layer", "")) == "A-FIXT"
            and _xdata_value(entity, "room_id") not in room_ids_fully_in_crop
        )
        and not (
            # Partial rooms provide necessary editable wall/room context.
            # Their paper labels still belong only to a complete room.
            (entity.dxftype() in {"TEXT", "MTEXT"}
             or (entity.dxftype() == "LWPOLYLINE" and str(entity.dxf.get("layer", "")) == "A-ROOM"
                 and _xdata_value(entity, "room_id") not in visible_partial_outlines))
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


def _overlaps_crop(entity: Any, crop: Bounds) -> bool:
    # A crop between two jambs can intersect the combined box but neither
    # jamb. Keep the entire editable opening if any original part overlaps.
    return any(_bounds_overlap(_entity_bounds((part,)), crop) for part in _opening_parts(entity))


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
    *,
    floor_source: Mapping[str, Any] | None = None,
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
    context_bounds, connected_openings = wet_room_source_context(room_bounds, room_id, floor_source)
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
        if layer == "A-DOOR" and _xdata_value(entity, "opening_id") in connected_openings:
            return True
        # Facade ownership is not room containment. Keep source wall ink that
        # crosses this crop; the viewport clips it without changing the model.
        if layer in {"A-WALL", "A-WALL-HATCH"}:
            return _bounds_overlap(_entity_bounds((entity,)), context_bounds)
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
            if layer in {"A-DOOR", "A-WIND"}:
                return _overlaps_crop(entity, context_bounds)
            return True
        if layer == "S-FIXT":
            return fixture_id in focus_fixture_ids
        if layer not in contextual_layers:
            return False
        # A neighboring fixture can touch the wet-room context with one edge
        # while most of its geometry belongs to another room.  Importing that
        # whole entity creates a clipped, misleading detail. Unlike continuous
        # walls, these context objects must fit the source crop completely.
        return _bounds_within(_entity_bounds((entity,)), context_bounds)

    # Detail dimensions retain their original measured geometry and lineage;
    # the overview selector intentionally suppresses this layer.
    owner_markers = {marker for marker in _xdata_values(focus_room)
                     if re.fullmatch(r"object-\d+", marker)}
    if len(owner_markers) > 1:
        raise ValueError(f"Wet-room dimension owner is ambiguous: {focus_room_id}")
    dimension_ids = {
        f"room-{marker.removeprefix('object-')}-{axis}"
        for marker in owner_markers for axis in ("width", "length")
    }
    owned_dimensions = tuple(
        entity for entity in _select_base_entities(document, {"A-DIMS"})
        if entity.dxftype() == "DIMENSION" and _xdata_value(entity, "dim_id") in dimension_ids
    )
    return (
        tuple(entity for entity in entities if belongs_to_detail(entity)) + owned_dimensions,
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
        crop = sheet.viewport_crop_bounds_mm
        if crop is not None and sheet.viewport_crop_mode is None:
            raise ValueError(f"{sheet.sheet_id} power crop bounds need a source crop mode")
        if sheet.viewport_crop_mode is not None:
            if sheet.viewport_crop_mode != "source_plan_zone" or crop is None or not sheet.viewport_crop_source_id:
                raise ValueError(f"{sheet.sheet_id} power zone needs explicit source crop bounds")
            if (len(crop) != 4 or not all(math.isfinite(value) for value in crop)
                    or crop[0] >= crop[2] or crop[1] >= crop[3]):
                raise ValueError(f"{sheet.sheet_id} power zone has invalid source crop bounds")
            def contained(entity: Any) -> bool:
                bounds = _entity_bounds((entity,))
                return (crop[0] <= bounds[0] and crop[1] <= bounds[1]
                        and bounds[2] <= crop[2] and bounds[3] <= crop[3])

            complete_devices = {identity for entity in entities if entity.dxftype() == "INSERT"
                                and (identity := _xdata_value(entity, "device_id")) and contained(entity)}
            complete_rooms = {_xdata_value(entity, "room_id") for entity in entities
                              if entity.dxftype() == "LWPOLYLINE"
                              and str(entity.dxf.layer) == "A-ROOM" and contained(entity)}
            room_boundaries = [entity for entity in entities if entity.dxftype() == "LWPOLYLINE"
                               and str(entity.dxf.layer) == "A-ROOM"]
            complete_floor_owner = bool(room_boundaries) and all(contained(entity) for entity in room_boundaries)
            room_dimension_owners: dict[str, str] = {}
            for entity in entities:
                if entity.dxftype() != "LWPOLYLINE" or str(entity.dxf.layer) != "A-ROOM":
                    continue
                room_id = _xdata_value(entity, "room_id")
                for marker in _xdata_values(entity):
                    if not re.fullmatch(r"object-\d+", marker) or not room_id:
                        continue
                    if marker in room_dimension_owners and room_dimension_owners[marker] != room_id:
                        raise ValueError(f"{sheet.sheet_id} room dimension has ambiguous source owner: {marker}")
                    room_dimension_owners[marker] = room_id

            def complete_dimension_owner(entity: Any) -> bool:
                if entity.dxftype() != "DIMENSION":
                    return True
                identity = _xdata_value(entity, "dim_id") or ""
                overall = re.fullmatch(r"floor-(\d+)-overall-(?:width|length)", identity)
                if overall is not None:
                    if int(overall.group(1)) != floor_number:
                        raise ValueError(f"{sheet.sheet_id} overall dimension has a different floor owner: {identity}")
                    return complete_floor_owner
                match = re.fullmatch(r"room-(\d+)-(?:width|length)", identity)
                if match is None:
                    return True
                owner = room_dimension_owners.get(f"object-{match.group(1)}")
                if owner is None:
                    raise ValueError(f"{sheet.sheet_id} room dimension has no source owner: {_xdata_value(entity, 'dim_id')}")
                # A partial room retains physical wall context, not a full-room
                # numeric annotation whose owner cannot be seen in this zone.
                return owner in complete_rooms

            entities = tuple(entity for entity in entities
                             if _overlaps_crop(entity, crop)
                             and complete_dimension_owner(entity)
                             and (not _xdata_value(entity, "device_id")
                                  or _xdata_value(entity, "device_id") in complete_devices)
                             and (entity.dxftype() not in {"TEXT", "MTEXT"}
                                  or not _xdata_value(entity, "room_id")
                                  or _xdata_value(entity, "room_id") in complete_rooms))
            if not entities:
                raise ValueError(f"{sheet.sheet_id} power zone has no source geometry")
            from app.services.generators.stair_presentation import reflow_direction_label_in_crop

            entities = tuple(reflow_direction_label_in_crop(entity, document.modelspace(), crop,
                _required_viewport_policy(sheet).preferred_scale or 50) for entity in entities)
        return (
            _SourceGroup(
                floor_number,
                "Layout1",
                document,
                entities,
                _entity_bounds(entities),
                apply_wcs_rotation=True,
                viewport_bounds=crop,
                viewport_crop_mode=sheet.viewport_crop_mode,
                viewport_crop_source_id=sheet.viewport_crop_source_id,
                viewport_crop_source_kind="plan_zone" if crop is not None else None,
            ),
        )
    if sheet.model_kind == "wet_room_detail" and document is not None:
        if sheet.viewport_crop_mode != "source_wet_room":
            raise ValueError(
                f"{sheet.sheet_id} must declare source_wet_room viewport cropping"
            )
        if not sheet.viewport_crop_source_id:
            raise ValueError(f"{sheet.sheet_id} must declare its source room")
        floor_source = next((row for row in _rows(_mapping(drawing_set_payload.get("composition")).get("floors"))
                             if row.get("floor_number") == floor_number), None)
        wet_room_source = _wet_room_detail_source(document, sheet.viewport_crop_source_id,
                                                 floor_source=floor_source)
        if wet_room_source is None:
            raise ValueError(f"{sheet.sheet_id} contracted room is missing from source CAD")
        entities, viewport_bounds, focus_room_id = wet_room_source
        if sheet.viewport_crop_bounds_mm is not None:
            viewport_bounds = sheet.viewport_crop_bounds_mm
            full_fixture_ids = _complete_sanitary_fixture_ids(entities, viewport_bounds)
            entities = tuple(
                entity
                for entity in entities
                if _overlaps_crop(entity, viewport_bounds)
                and not (
                    (fixture_id := _xdata_value(entity, "fixture_id"))
                    and (str(entity.dxf.get("layer", "")) == "S-FIXT"
                         or "SANITARY_FIXTURE_CALLOUT" in _xdata_values(entity))
                    and fixture_id not in full_fixture_ids
                )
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
            if sheet.viewport_crop_mode == "source_rcp_room":
                if not sheet.viewport_crop_bounds_mm or not sheet.viewport_crop_source_id:
                    raise ValueError(f"{sheet.sheet_id}: missing RCP room crop authority")
                entities = tuple(entity for entity in entities
                                 if _xdata_value(entity, "room_id") == sheet.viewport_crop_source_id)
                if not any("RCP_ROOM" in _xdata_values(entity) for entity in entities):
                    raise ValueError(f"{sheet.sheet_id}: source RCP room boundary missing")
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
                viewport_bounds=(
                    _translate_bounds(sheet.viewport_crop_bounds_mm, (-translation[0], -translation[1]))
                    if sheet.viewport_crop_mode == "source_rcp_room" and sheet.viewport_crop_bounds_mm else None),
                viewport_crop_mode=sheet.viewport_crop_mode,
                viewport_crop_source_id=sheet.viewport_crop_source_id,
                viewport_crop_source_kind="room_boundary" if sheet.viewport_crop_mode == "source_rcp_room" else None,
            )
        )
        if sheet.model_kind == "lighting_rcp":
            # Host ink is already in floor WCS; the legacy ceiling view offset
            # applies only to ceiling entities, never to source walls/openings.
            host_entities = tuple(entity for entity in _select_base_entities(source_document, {
                "A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND",
                "A-STAIR", "A-STAIR-OVERHEAD",
            }) if entity.dxftype() not in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION"})
            if sheet.viewport_crop_mode == "source_rcp_room" and sheet.viewport_crop_bounds_mm:
                host_entities = tuple(entity for entity in host_entities
                                      if _overlaps_crop(entity, sheet.viewport_crop_bounds_mm))
            if host_entities:
                groups.append(_SourceGroup(
                    source_floor, "Layout1", source_document, host_entities,
                    _entity_bounds(host_entities), apply_wcs_rotation=True,
                ))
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


def _fit_plan_label_rails(viewport: Any, bounds: Bounds, solution: _ViewportSolution,
                           max_fill: float) -> _ViewportSolution:
    """Remove empty side margins without changing the scale, rotation or paper centre."""
    project = viewport.get_transformation_matrix()
    cx = float(viewport.dxf.center.x)
    half = max(abs(project.transform((x, y, 0)).x - cx)
               for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3]))
    old_width = float(viewport.dxf.width)
    width = max(2. * half * CAD_VIEWPORT_FIT_PADDING, old_width * solution.geometry_fill_ratio / max_fill)
    if not 0 < width < old_width:
        return solution
    viewport.dxf.width = width
    return replace(solution, geometry_fill_ratio=solution.geometry_fill_ratio * old_width / width)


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
    paper_width, paper_height = usable_cad_viewport_size_mm(viewport_policy)
    if paper_width <= 0.0:
        raise ValueError("annotation rails leave no usable drawing viewport width")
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
        f"{getattr(viewport_policy, 'paper_format', 'A3')} scales; requested={display_scale}, allowed_scales={supported_scales}, "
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


def _fit_sanitary_north_to_final_ink(
    entities: Sequence[Any], model_kind: str | None,
    viewport_bounds: tuple[float, float, float, float] | None,
) -> None:
    """Detached paper callouts must not leave north at their old model extents."""
    if model_kind != "sanitary_plan" or viewport_bounds is not None:
        return
    north = [entity for entity in entities if "WCS_NORTH" in _xdata_values(entity)]
    physical = [entity for entity in entities if entity not in north]
    if not north or not physical:
        return
    stems = [entity for entity in north if _xdata_value(entity, "north_component") == "stem"
             and entity.dxftype() == "LINE"]
    if len(stems) != 1:
        raise ValueError("SANITARY_NORTH_STEM_SOURCE_CONFLICT")
    bounds = _entity_bounds(physical)
    origin = stems[0].dxf.start
    dx, dy = bounds[2] + 900.0 - origin.x, bounds[3] - 900.0 - origin.y
    if dx or dy:
        matrix = Matrix44.translate(dx, dy, 0.)
        for entity in north:
            entity.transform(matrix)


def _wet_room_dimension_frame_bounds(
    entities: Sequence[Any],
    crop: tuple[float, float, float, float],
    scale: float,
) -> tuple[float, float, float, float]:
    if not any(entity.dxftype() == "DIMENSION" for entity in entities):
        return crop
    protected = [entity for entity in entities
                 if entity.dxftype() == "DIMENSION" or _xdata_value(entity, "source_layer") in {
                     "A-ROOM", "A-DOOR", "A-WIND", "A-FIXT", "S-FIXT"}]
    left, bottom, right, top = _entity_bounds(protected)
    left, bottom, right, top = left-scale, bottom-scale, right+scale, top+scale
    width, height = max(crop[2]-crop[0], right-left), max(crop[3]-crop[1], top-bottom)
    # Keep source-owned ink complete; blank context margins may shift instead.
    center_x = min(max((crop[0]+crop[2])/2, right-width/2), left+width/2)
    center_y = min(max((crop[1]+crop[3])/2, top-height/2), bottom+height/2)
    return (math.nextafter(center_x-width/2, -math.inf), math.nextafter(center_y-height/2, -math.inf),
            math.nextafter(center_x+width/2, math.inf), math.nextafter(center_y+height/2, math.inf))


def _normalize_text_for_scale(
    entities: Sequence[Any],
    display_scale: str,
    *,
    minimum_paper_height_mm: float = _MIN_PAPER_TEXT_HEIGHT_MM,
    viewport_policy: object | None = None,
    viewport_bounds: tuple[float, float, float, float] | None = None,
    sheet_context: str | None = None,
    model_kind: str | None = None,
    preserve_frozen_roof_dimensions: bool = False,
    power_callouts: list[_PowerDevicePaperCallout] | None = None,
    power_annotation_mode: str = "full",
    power_detail_targets: Mapping[str, str] | None = None,
) -> tuple[tuple[float, float, float, float], _ViewportSolution]:
    """Keep model-space annotations legible at the final fitted scale."""

    preferred_scale = getattr(viewport_policy, "preferred_scale", None)
    if model_kind == "building_elevations" and preferred_scale:
        # Auxiliary previews may have fitted these notes to another paper.
        # Reset source-linked lanes before their provisional extents choose
        # (or reject) the discipline sheet's declared physical scale.
        _fit_elevation_presentation(entities, float(preferred_scale))
    if viewport_bounds is None and any(
        entity.dxftype() == "LWPOLYLINE" and "ROOF_PLANE" in _xdata_values(entity)
        and _xdata_value(entity, "geometry_sha256") for entity in entities
    ):
        # The source's provisional note positions are not the final note rail.
        # Fit that rail before choosing a scale; then validate all real extents.
        primary_entities = [entity for entity in entities
                            if not set(_xdata_values(entity)) & set(_FROZEN_ROOF_NOTE_MARKERS)]
        primary_solution = _select_viewport_solution(
            _entity_bounds(primary_entities), display_scale,
            viewport_policy=viewport_policy, sheet_context=sheet_context,
        )
        _fit_frozen_roof_notes(entities, float(primary_solution.scale), usable_cad_viewport_size_mm(viewport_policy))
    _fit_sanitary_north_to_final_ink(entities, model_kind, viewport_bounds)
    bounds = viewport_bounds or _entity_bounds(entities)
    solution = _select_viewport_solution(
        bounds,
        display_scale,
        viewport_policy=viewport_policy,
        sheet_context=sheet_context,
    )
    scale = solution.scale
    for _attempt in range(len(SUPPORTED_SCALES) + 1):
        for entity in entities:
            is_room_name = (("RCP_ROOM" in _xdata_values(entity)
                             and _xdata_value(entity, "room_label_field") != "ceiling")
                            or ("ROOM" in _xdata_values(entity)
                                and _xdata_value(entity, "room_label_field") == "name"))
            is_device_name = bool({"RCP_LIGHT", "RCP_SWITCH"}.intersection(_xdata_values(entity)))
            paper_height = (max(minimum_paper_height_mm, 3.5) if is_room_name
                            else max(minimum_paper_height_mm, 3.0) if is_device_name
                            else minimum_paper_height_mm)
            required_model_height = paper_height * scale
            entity_type = entity.dxftype()
            if entity_type == "TEXT":
                if float(entity.dxf.get("height", 0.0)) < required_model_height:
                    entity.dxf.height = required_model_height
            elif entity_type == "INSERT" and "GRID" in _xdata_values(entity):
                for attribute in entity.attribs:
                    attribute.dxf.height = max(float(attribute.dxf.height), required_model_height)
                    if attribute.dxf.tag == "AXIS":
                        center_grid_axis(attribute, entity.dxf.insert)
            elif entity_type == "MTEXT":
                if float(entity.dxf.get("char_height", 0.0)) < required_model_height:
                    entity.dxf.char_height = required_model_height
            elif entity_type == "DIMENSION":
                style_name = f"SCAFFOLD-DIM-PLAN-1-{scale}"
                if entity.dxf.dimstyle.startswith("SCAFFOLD-DIM-PLAN-1-"):
                    if style_name not in entity.doc.dimstyles:
                        raise ValueError(f"{sheet_context}: missing dimension style {style_name}")
                    if entity.dxf.dimstyle != style_name:
                        entity.dxf.dimstyle = style_name
                        entity.render()
                # Dimension cache rotation must remain readable after the
                # paper viewport twist; measured definition points stay fixed.
                labels = [part for part in entity.virtual_entities()
                          if part.dxftype() == "MTEXT"]
                if len(labels) == 1:
                    model_angle = labels[0].get_rotation()
                    paper_angle = (model_angle + solution.twist_deg) % 360.0
                    if 90.0 < paper_angle < 270.0:
                        entity.dxf.text_rotation = (model_angle + 180.0) % 360.0
                        entity.render()

        if any(_xdata_value(entity, "sheet_layout") == "E-SLD" for entity in entities):
            fit_sld_symbols_to_paper(entities, float(scale))

        from app.services.generators.stair_presentation import fit_stair_arrowheads_to_paper

        fit_stair_arrowheads_to_paper(entities, float(scale))
        _fit_elevation_presentation(entities, float(scale))
        section_layouts = sorted({str(_xdata_value(entity, "sheet_layout"))
            for entity in entities
            if str(_xdata_value(entity, "sheet_layout")).startswith("SECTION-")})
        for layout_name in section_layouts:
            fit_section_gap_notes([entity for entity in entities
                if _xdata_value(entity, "sheet_layout") == layout_name], float(scale))
        _fit_frozen_roof_dimensions(
            entities, float(scale), solution.twist_deg,
            preserve_frozen_dimensions=preserve_frozen_roof_dimensions,
        )
        _fit_frozen_roof_notes(entities, float(scale), usable_cad_viewport_size_mm(viewport_policy))
        for entity in entities:
            if entity.dxftype() == "HATCH" and "ROOF_MATERIAL" in _xdata_values(entity):
                fit_roof_covering_hatch_to_paper(entity, float(scale))

        if model_kind == "power_plan":
            _reflow_power_annotations(entities, paper_callouts=power_callouts,
                                     annotation_mode=power_annotation_mode, detail_targets=power_detail_targets)
            entities = [entity for entity in entities if entity.is_alive]
            if viewport_bounds is not None:
                paper_width, paper_height = usable_cad_viewport_size_mm(viewport_policy)
                if solution.twist_deg == 90:
                    paper_width, paper_height = paper_height, paper_width
                center_x = (viewport_bounds[0] + viewport_bounds[2]) / 2
                center_y = (viewport_bounds[1] + viewport_bounds[3]) / 2
                numeric_frame = (center_x-paper_width*scale/2, center_y-paper_height*scale/2,
                                 center_x+paper_width*scale/2, center_y+paper_height*scale/2)
                _move_room_dimensions_outside_adjacent_rooms(
                    entities, text_clearance_mm=float(scale), device_clearance_mm=float(scale),
                    numeric_viewport_bounds=numeric_frame)
            from app.services.generators.stair_presentation import reflow_direction_label_in_crop

            labels = [row for row in entities if "stair_role=direction_label" in _xdata_values(row)]
            if labels:
                fixed_text = [part for row in entities if row not in labels for part in (
                    [row] if row.dxftype() in {"TEXT", "MTEXT"} else
                    [part for part in row.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}]
                    if row.dxftype() == "DIMENSION" else [])]
                devices = [row for row in entities if row.dxftype() == "INSERT"
                           and "DEVICE" in _xdata_values(row)]
                obstacles = tuple(_entity_bounds((row,)) for row in (*fixed_text, *devices))
                for label in labels:
                    reflow_direction_label_in_crop(label, entities, viewport_bounds or _entity_bounds(entities),
                        scale, in_place=True, obstacle_bounds=(*obstacles,
                            *(_entity_bounds((other,)) for other in labels if other is not label)))

        _fit_sanitary_north_to_final_ink(entities, model_kind, viewport_bounds)
        bounds = viewport_bounds or _entity_bounds(entities)
        if model_kind == "wet_room_detail" and viewport_bounds is not None:
            # Provisional lanes must not decide capacity before final glyph sizing.
            paper_width, paper_height = usable_cad_viewport_size_mm(viewport_policy)
            if solution.twist_deg == 90:
                paper_width, paper_height = paper_height, paper_width
            center_x = (viewport_bounds[0] + viewport_bounds[2]) / 2
            center_y = (viewport_bounds[1] + viewport_bounds[3]) / 2
            half_width = paper_width * scale / CAD_VIEWPORT_FIT_PADDING / 2
            half_height = paper_height * scale / CAD_VIEWPORT_FIT_PADDING / 2
            numeric_frame = (center_x-half_width, center_y-half_height,
                             center_x+half_width, center_y+half_height)
            _move_room_dimensions_outside_adjacent_rooms(entities, text_clearance_mm=float(scale),
                numeric_viewport_bounds=numeric_frame)
            bounds = _wet_room_dimension_frame_bounds(entities, viewport_bounds, float(scale))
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


def _fit_elevation_presentation(entities: Sequence[Any], scale: float) -> None:
    """Reserve actual final-font extents between the four orthographic views."""
    groups = [
        [entity for entity in entities
         if _xdata_value(entity, "sheet_layout") == f"ELEV-{direction}"]
        for direction in ("SOUTH", "NORTH", "WEST", "EAST")
    ]
    groups = [group for group in groups if group]
    for group in groups:
        fit_elevation_dimension_lanes(group, scale)
        ground = next((entity for entity in group
                       if "ELEVATION_GROUND" in _xdata_values(entity)), None)
        if ground is None:
            continue
        levels = {str(_xdata_value(entity, "floor_id")): float(entity.dxf.start.y)
                  for entity in group if entity.dxftype() == "LINE"
                  and "ELEVATION_LEVEL" in _xdata_values(entity)}
        edge_x = float(ground.dxf.end.x)
        for entity in group:
            level_y = levels.get(str(_xdata_value(entity, "floor_id")))
            if level_y is None:
                continue
            if "ELEVATION_LEVEL_LABEL" in _xdata_values(entity):
                _set_text_position(entity, (edge_x + 5.0 * scale, level_y + scale))
            elif "ELEVATION_LEVEL_DATUM" in _xdata_values(entity):
                entity.set_points([(edge_x + 2.0 * scale, level_y),
                                   (edge_x + 4.0 * scale, level_y + scale),
                                   (edge_x + 4.0 * scale, level_y - scale)], format="xy")
        fit_elevation_gap_notes(group, scale)
    if len(groups) <= 1:
        return
    bounds = [_entity_bounds(group) for group in groups]
    origin_x = min(bound[0] for bound in bounds)
    origin_y = min(bound[1] for bound in bounds)
    cell_width = max(bound[2] - bound[0] for bound in bounds) + 10.0 * scale
    cell_height = max(bound[3] - bound[1] for bound in bounds) + 10.0 * scale
    for index, (group, bound) in enumerate(zip(groups, bounds)):
        target_x = origin_x + (index % 2) * cell_width
        target_y = origin_y + (1 - index // 2) * cell_height
        translation = Matrix44.translate(target_x - bound[0], target_y - bound[1], 0.0)
        for entity in group:
            if entity.dxftype() == "HATCH" and "ROOF_MATERIAL" in _xdata_values(entity):
                transform_roof_covering_hatch(entity, translation)
            else:
                entity.transform(translation)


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
    for entity in (part for source in entities for part in _opening_parts(source)):
        if entity.dxftype() == "ARC" or (entity.dxftype() == "LWPOLYLINE" and entity.has_arc):
            points = [(float(point.x), float(point.y)) for point in make_path(entity).flattening(.25)]
            segments.extend(zip(points, points[1:], strict=False))
        elif entity.dxftype() == "LINE":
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
            if entity.closed and points:
                points.append(points[0])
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


def _segment_boxes(segments: Sequence[tuple[tuple[float, float], tuple[float, float]]]) -> Any:
    """Left, bottom, right and top of every segment, for _count_segment_conflicts."""
    ends = np.array(segments, dtype=float).reshape(-1, 2, 2)
    return np.concatenate((ends.min(axis=1), ends.max(axis=1)), axis=1)


def _count_segment_conflicts(
    boxes: Any, bounds: tuple[float, float, float, float], *, clearance: float,
) -> int:
    """Count what _segment_bbox_intersects accepts. A room label tries thousands of positions."""
    left, bottom, right, top = bounds
    return int(np.count_nonzero(~(
        (boxes[:, 2] < left - clearance)
        | (boxes[:, 0] > right + clearance)
        | (boxes[:, 3] < bottom - clearance)
        | (boxes[:, 1] > top + clearance)
    )))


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
    label_bounds.extend(
        _entity_bounds((part,))
        for entity in entities if entity.dxftype() == "DIMENSION"
        for part in entity.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}
    )
    _gap_grid_ink(entities, label_bounds, clearance_mm)


def _gap_power_grid_at_paper_tags(entities: list[Any], layout: Any, viewport: Any) -> None:
    """Project the final device captions back into this sheet's own model grid."""
    inverse = viewport.get_transformation_matrix()
    inverse.inverse()
    boxes: list[Bounds] = []
    for tag in layout:
        if tag.dxftype() != "TEXT" or "DEVICE" not in _xdata_values(tag) or not tag.dxf.text.strip():
            continue
        bounds = _entity_bounds((tag,))
        corners = [inverse.transform((x, y, 0)) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        boxes.append((min(v.x for v in corners), min(v.y for v in corners),
                      max(v.x for v in corners), max(v.y for v in corners)))
    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    _gap_grid_ink(entities, boxes, 0.5 * scale)


def _gap_grid_ink(entities: list[Any], label_bounds: Sequence[Bounds], clearance_mm: float) -> None:
    if not label_bounds:
        return

    for entity in tuple(entities):
        if not entity.is_alive or entity.dxftype() != "LINE" or "GRID" not in _xdata_values(entity):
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
        entity.set_xdata(APPID_SCAFFOLD, [
            *[(tag.code, tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)],
            (1000, "GRID_GAP_SEGMENT"),
        ])
        for segment_start, segment_end in segments[1:]:
            segment_entity = entity.copy()
            segment_entity.dxf.start = (*segment_start, 0.0)
            segment_entity.dxf.end = (*segment_end, 0.0)
            layout.add_entity(segment_entity)
            entities.append(segment_entity)


def _move_room_dimensions_outside_adjacent_rooms(
    entities: Sequence[Any], *, text_clearance_mm: float = 50.0,
    device_clearance_mm: float | None = None,
    numeric_viewport_bounds: Bounds | None = None,
) -> None:
    if not math.isfinite(text_clearance_mm) or text_clearance_mm <= 0.0:
        raise ValueError("Invalid dimension text source clearance")
    if device_clearance_mm is not None and (
        not math.isfinite(device_clearance_mm) or device_clearance_mm <= 0.0
    ):
        raise ValueError("Invalid power dimension source clearance")
    if numeric_viewport_bounds is not None and (
        len(numeric_viewport_bounds) != 4 or not all(math.isfinite(v) for v in numeric_viewport_bounds)
        or numeric_viewport_bounds[0] >= numeric_viewport_bounds[2]
        or numeric_viewport_bounds[1] >= numeric_viewport_bounds[3]
    ):
        raise ValueError("Invalid numeric dimension viewport")
    boundaries = {
        marker: _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE" and "ROOM" in _xdata_values(entity)
        for marker in _xdata_values(entity)
        if re.fullmatch(r"object-\d+", marker)
    }
    if not boundaries:
        return
    outer = _union_bounds(tuple(boundaries.values()))
    wall_bounds = [_entity_bounds((entity,)) for entity in entities
                   if _xdata_value(entity, "source_layer") in {"A-WALL", "A-WALL-HATCH", "A-STAIR", "A-STAIR-OVERHEAD"}]
    grid_line_bounds = [
        _entity_bounds((entity,)) for entity in entities
        if entity.dxftype() == "LINE" and _xdata_value(entity, "source_layer") == "A-GRID"
    ]
    fixed_ink_bounds = [
        _entity_bounds((entity,)) for entity in entities
        if (entity.dxftype() in {"TEXT", "MTEXT"}
            and not set(_xdata_values(entity)) & {"ROOM", "RCP_ROOM"})
        or (entity.dxftype() in {"CIRCLE", "INSERT"} and "GRID" in _xdata_values(entity))
    ]
    device_bounds = [
        _entity_bounds((entity,)) for entity in entities
        if device_clearance_mm is not None and entity.dxftype() in {"CIRCLE", "INSERT"}
        and "DEVICE" in _xdata_values(entity) and _xdata_value(entity, "device_id")
    ]
    dimension_ink = {
        entity.dxf.handle: [_entity_bounds((part,)) for part in entity.virtual_entities()
                            if part.dxftype() in {"TEXT", "MTEXT"}]
        for entity in entities if entity.dxftype() == "DIMENSION"
    }
    block_references: dict[Any, BlockReferenceCounter] = {}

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
        clearance = text_clearance_mm
        offsets = (300.0, 600.0, 900.0)
        if text_clearance_mm > 0.0:
            # Keep the same bounded candidate count, but separate dimension lanes
            # by their actual plotted glyph span plus the1mm paper buffers.
            axis = 0 if vertical else 1
            span = max((box[axis+2]-box[axis] for box in dimension_ink[entity.dxf.handle]), default=250.0)
            step = max(300.0, span+2*clearance)
            offsets = (300.0, 300.0+step, 300.0+2*step)
        if horizontal:
            candidates = tuple(coordinate for offset in offsets
                               for coordinate in (room[1] - offset, room[3] + offset,
                                                  outer[1] - offset, outer[3] + offset))
            current = float(origin.y)
        elif vertical:
            candidates = tuple(coordinate for offset in offsets
                               for coordinate in (room[0] - offset, room[2] + offset,
                                                  outer[0] - offset, outer[2] + offset))
            current = float(origin.x)
        else:
            continue

        def segment_at(coordinate: float) -> tuple[tuple[float, float], tuple[float, float]]:
            if horizontal:
                return ((float(start.x), coordinate), (float(end.x), coordinate))
            return ((coordinate, float(start.y)), (coordinate, float(end.y)))

        other_ink = [*fixed_ink_bounds, *(box for handle, boxes in dimension_ink.items()
                                       if handle != entity.dxf.handle for box in boxes)]
        ordered_candidates = sorted(set(candidates), key=lambda value: (abs(value-current), value))
        glyphs = dimension_ink[entity.dxf.handle]
        if glyphs:
            # Fixed lanes are not exhaustive. Two analytically exterior bands
            # keep the whole glyph and ruler beyond every occupied source box.
            axis = 0 if vertical else 1
            occupied = [*wall_bounds, *other_ink, *device_bounds, *boundaries.values()]
            relative_low = min(box[axis]-current for box in glyphs)
            relative_high = max(box[axis+2]-current for box in glyphs)
            margin = max(clearance, device_clearance_mm or 0.0) + 1e-6
            outboard = (
                min(box[axis] for box in occupied)-margin-max(relative_high, 0.0),
                max(box[axis+2] for box in occupied)+margin-min(relative_low, 0.0),
            )
            ordered_candidates.extend(coordinate for coordinate in sorted(outboard,
                key=lambda value: (abs(value-current), value)) if coordinate not in ordered_candidates)
        if numeric_viewport_bounds is not None and glyphs:
            axis = 0 if vertical else 1
            margin = clearance + 1e-6
            lower = numeric_viewport_bounds[axis] + margin - min(box[axis]-current for box in glyphs)
            upper = numeric_viewport_bounds[axis+2] - margin - max(box[axis+2]-current for box in glyphs)
            if lower > upper:
                raise ValueError(f"CAD_DIMENSION_VIEWPORT_NO_CAPACITY: {_xdata_value(entity, 'dim_id')}")
            # Reuse bounded lanes; clamp annotation position,never measured geometry.
            ordered_candidates = sorted({min(max(value, lower), upper) for value in ordered_candidates},
                                        key=lambda value: (abs(value-current), value))
        scores = []
        original_block = entity.get_geometry_block()
        if original_block is not None:
            if entity.doc not in block_references:
                block_references[entity.doc] = BlockReferenceCounter(entity.doc)
            if block_references[entity.doc].by_name(original_block.name) != 1:
                original_block = None
        for coordinate in ordered_candidates:
            entity.dxf.defpoint = (
                coordinate if vertical else float(origin.x),
                coordinate if horizontal else float(origin.y), float(origin.z),
            )
            entity.render()
            text_bounds = [_entity_bounds((part,)) for part in entity.virtual_entities()
                           if part.dxftype() in {"TEXT", "MTEXT"}]
            wall_conflicts = sum(
                _segment_bbox_intersects(((box[0], box[1]), (box[2], box[3])), wall, clearance=clearance)
                for box in text_bounds for wall in (*wall_bounds, *grid_line_bounds)
            )
            ink_conflicts = sum(
                _segment_bbox_intersects(((box[0], box[1]), (box[2], box[3])), occupied, clearance=clearance)
                for box in text_bounds for occupied in other_ink
            ) + sum(_segment_bbox_intersects(segment_at(coordinate), occupied, clearance=clearance)
                    for occupied in other_ink)
            # Keep native dimension glyphs clear of fixed device geometry and
            # its source point at the actual paper routing clearance.
            device_conflicts = sum(
                _segment_bbox_intersects(((box[0], box[1]), (box[2], box[3])), device,
                                         clearance=device_clearance_mm or 0.0)
                for box in text_bounds for device in device_bounds
            )
            clipped_numbers = sum(not (
                numeric_viewport_bounds[0]+clearance <= box[0]
                and numeric_viewport_bounds[1]+clearance <= box[1]
                and box[2] <= numeric_viewport_bounds[2]-clearance
                and box[3] <= numeric_viewport_bounds[3]-clearance
            ) for box in text_bounds) if numeric_viewport_bounds is not None else 0
            scores.append((
                (clipped_numbers, device_conflicts, wall_conflicts + ink_conflicts, sum(
                    _segment_bbox_intersects(
                        segment_at(coordinate), bounds, clearance=-50.0
                    )
                    for marker, bounds in boundaries.items()
                    if marker != own_marker
                ), abs(coordinate - current)), coordinate))
            # Candidate blocks are temporary ink measurements, not delivered CAD.
            entity.doc.blocks.delete_block(entity.dxf.geometry, safe=False)
            if scores[-1][0][:4] == (0, 0, 0, 0):
                break
        _score, selected = min(scores)
        if _score[0]:
            raise ValueError(f"CAD_DIMENSION_VIEWPORT_NO_CAPACITY: {_xdata_value(entity, 'dim_id')}")
        entity.dxf.defpoint = (
            selected if vertical else float(origin.x),
            selected if horizontal else float(origin.y),
            float(origin.z),
        )
        entity.render()
        if grid_line_bounds:
            rendered_boxes = [
                _entity_bounds((part,)) for part in entity.virtual_entities()
                if part.dxftype() in {"TEXT", "MTEXT"}
            ]
            hits_grid = any(
                _segment_bbox_intersects(((box[0], box[1]), (box[2], box[3])), grid_box, clearance=clearance)
                for box in rendered_boxes for grid_box in grid_line_bounds
            )
            if hits_grid and rendered_boxes:
                base_mid = entity.dxf.text_midpoint
                span_along = (
                    abs(float(end.x) - float(start.x)) if horizontal else abs(float(end.y) - float(start.y))
                )
                max_slide = max(0.0, span_along * 0.35)
                slide_candidates = [
                    d for step in (450.0, 700.0, 950.0, 1250.0, 1600.0)
                    if step <= max_slide
                    for d in (step, -step)
                ]
                for delta in slide_candidates:
                    nx = float(base_mid.x) + (delta if horizontal else 0.0)
                    ny = float(base_mid.y) + (delta if vertical else 0.0)
                    ov = entity.override()
                    ov.set_location((nx, ny), leader=False)
                    ov.render()
                    cand_boxes = [
                        _entity_bounds((part,)) for part in entity.virtual_entities()
                        if part.dxftype() in {"TEXT", "MTEXT"}
                    ]
                    in_vp = (
                        numeric_viewport_bounds is None
                        or all(
                            numeric_viewport_bounds[0] + clearance <= b[0]
                            and numeric_viewport_bounds[1] + clearance <= b[1]
                            and b[2] <= numeric_viewport_bounds[2] - clearance
                            and b[3] <= numeric_viewport_bounds[3] - clearance
                            for b in cand_boxes
                        )
                    )
                    bad_hit = any(
                        _segment_bbox_intersects(((b[0], b[1]), (b[2], b[3])), occ, clearance=clearance)
                        for b in cand_boxes
                        for occ in (*grid_line_bounds, *wall_bounds, *other_ink)
                    ) or any(
                        _segment_bbox_intersects(((b[0], b[1]), (b[2], b[3])), dev, clearance=device_clearance_mm or 0.0)
                        for b in cand_boxes
                        for dev in device_bounds
                    )
                    if in_vp and not bad_hit:
                        break
                else:
                    # Restore un-shifted render if no clean slide found
                    entity.dxf.dimtype = int(entity.dxf.get("dimtype", 0)) & ~128
                    entity.render()
        if original_block is not None:
            # Keep the uniquely owned cache and discard the temporary container.
            # Dimension render gives the new ink its own anonymous block.
            rendered = entity.get_geometry_block()
            original_block.delete_all_entities()
            for part in list(rendered):
                rendered.move_to_layout(part, original_block)
            entity.dxf.geometry = original_block.name
            entity.doc.blocks.delete_block(rendered.name, safe=False)
        dimension_ink[entity.dxf.handle] = [
            _entity_bounds((part,)) for part in entity.virtual_entities()
            if part.dxftype() in {"TEXT", "MTEXT"}
        ]


def _room_ink_bounds(entities: Sequence[Any]) -> tuple[float, float, float, float]:
    """Match the reader for unlimited-width MTEXT instead of guessing a wrap."""
    from app.services.generators.cad_label_width import label_extents

    boxes = []
    for entity in entities:
        ext = label_extents(entity)
        if not ext.has_data:
            return _entity_bounds(entities)
        right = ext.extmax.x
        if (entity.dxftype() == "MTEXT" and entity.dxf.layer.endswith("-PWR")
                and entity.dxf.attachment_point == 1 and _xdata_value(entity, "room_label_field") == "name"
                and not entity.dxf.get("rotation", 0.) and not entity.dxf.hasattr("text_direction")):
            # Allow wider fallback glyphs on CAD readers without the drawing font.
            longest = max(map(len, entity.plain_text().splitlines()), default=0)
            right = max(right, entity.dxf.insert.x + longest * entity.dxf.char_height * .85)
        boxes.append((ext.extmin.x, ext.extmin.y, right, ext.extmax.y))
    return _union_bounds(boxes)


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
    require_clear_placement: bool = False,
    departure_options: Sequence[Sequence[
        tuple[tuple[float, float], tuple[float, float]]
    ]] = (),
) -> tuple[float, float, float, float] | None:
    ordered = sorted(
        room_labels,
        key=lambda entity: (
            _xdata_value(entity, "room_label_field") == "ceiling",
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
    if fit_to_room or any(
        entity.dxftype() == "MTEXT" and "\n" in entity.plain_text()
        for entity in ordered
    ):
        # Wrapped room names occupy several lines; the following ceiling row
        # must clear their actual font extents, not a single-line estimate.
        for entity in ordered:
            _set_text_position(entity, (0.0, 0.0))
        ink_bounds = [_room_ink_bounds((entity,)) for entity in ordered]
        for index in range(len(ordered) - 1):
            line_steps[index] = max(
                line_steps[index],
                ink_bounds[index + 1][3] - ink_bounds[index][1] + clearance_mm,
            )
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
        max(120.0, clearance_mm + 5.0)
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
    reference_bounds = _room_ink_bounds(ordered)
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

    obstacle_boxes = _segment_boxes(obstacle_segments)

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
        inset = margin if fit_to_room else 120.0
        outside = (
            max(left + inset - label_bounds[0], 0.0)
            + max(bottom + inset - label_bounds[1], 0.0)
            + max(label_bounds[2] - right + inset, 0.0)
            + max(label_bounds[3] - top + inset, 0.0)
        )
        conflicts = _count_segment_conflicts(obstacle_boxes, label_bounds, clearance=required_clearance)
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
        # Preserve one already-clear exit per source, not every possible ray.
        # This is a local access constraint; the final joint leader gate still
        # has to prove complete non-crossing paths to the paper rails.
        conflict_score += 10.0 * sum(
            all(_segment_bbox_intersects(segment, label_bounds,
                                         clearance=required_clearance)
                for segment in options)
            for options in departure_options
        )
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
        fine_clearance = clearance_mm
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
    if require_clear_placement and (best[0][0] > 0 or best[0][1] > 0):
        raise _RcpRoomLabelFitError("RCP room label needs an enlarged detail; no readable placement clears its source geometry")
    cursor_y = best[1][1]
    for entity, line_step in zip(ordered, line_steps, strict=True):
        _set_text_position(entity, (best[1][0], cursor_y))
        cursor_y -= line_step
    return _room_ink_bounds(ordered)


def _reflow_room_annotations(
    entities: Sequence[Any],
    *,
    clearance_mm: float,
    allow_external_band: bool = False,
    architecture_plan: bool = False,
    ceiling_plan: bool = False,
    power_plan: bool = False,
    rcp_room_callouts: list[_RcpRoomPaperCallout] | None = None,
    architectural_room_callouts: list[_ArchitecturalRoomPaperCallout] | None = None,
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
            and not power_plan
        )
        or set(_xdata_values(entity))
        & {"SANITARY_FIXTURE_CALLOUT", "SANITARY_ROUTE_CALLOUT"}
        or (
            _xdata_value(entity, "route_id")
            and str(entity.dxf.get("layer", "")).startswith("P-PIPE")
        )
        or (
            (architecture_plan or ceiling_plan or power_plan)
            and str(entity.dxf.get("layer", "")).startswith("A-WALL")
            and entity.dxftype() in {"LINE", "LWPOLYLINE"}
        )
        or entity.dxftype() == "DIMENSION"
        or (ceiling_plan and "RCP_CONTROL" in _xdata_values(entity))
    ]
    if architecture_plan:
        # Native dimension witness lines can extend across a neighbouring room.
        # Use plotted geometry to respect suppressed lines and measured offsets.
        obstacle_entities.extend(
            part for dimension in entities if dimension.dxftype() == "DIMENSION"
            for part in dimension.virtual_entities() if part.dxftype() == "LINE"
        )
    obstacle_segments = _obstacle_segments(obstacle_entities)
    occupied_bounds: list[tuple[float, float, float, float]] = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and not (set(_xdata_values(entity)) & {"ROOM", "RCP_ROOM"})
        and not (ceiling_plan and set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH"})
        and not (power_plan and "DEVICE" in _xdata_values(entity)
                 and _xdata_value(entity, "device_id"))
        and str(entity.dxf.get("text", "")).strip()
    ]
    # The dimension line alone omits the plotted number beside it.
    occupied_bounds.extend(
        _entity_bounds((part,)) for entity in entities if entity.dxftype() == "DIMENSION"
        for part in entity.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}
    )
    occupied_bounds.extend(
        _entity_bounds((part,))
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
            or ((architecture_plan or ceiling_plan or power_plan)
                and str(entity.dxf.get("layer", "")).startswith("A-DOOR")
                and entity.dxftype() in {"ARC", "LINE", "LWPOLYLINE", "INSERT"})
            or (ceiling_plan and set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH"})
            or (power_plan and entity.dxftype() == "INSERT"
                and _xdata_value(entity, "device_id"))
        )
        and entity.dxftype() not in {"TEXT", "MTEXT"}
        for part in _opening_parts(entity)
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
        departure_options = []
        if power_plan:
            for symbol in entities:
                if symbol.dxftype() != "INSERT" or not _xdata_value(symbol, "device_id"):
                    continue
                insertion = symbol.dxf.insert
                anchor = (float(insertion.x), float(insertion.y))
                if not (bounds[0] <= anchor[0] <= bounds[2]
                        and bounds[1] <= anchor[1] <= bounds[3]):
                    continue
                own_bounds = _entity_bounds((symbol,))
                own_index = occupied_bounds.index(own_bounds)
                other_ink = [*occupied_bounds[:own_index], *occupied_bounds[own_index + 1:]]
                exits = ((bounds[0], anchor[1]), (bounds[2], anchor[1]),
                         (anchor[0], bounds[1]), (anchor[0], bounds[3]))
                options = tuple((anchor, exit_point) for exit_point in exits
                                if exit_point != anchor and not any(
                                    _segment_bbox_intersects((anchor, exit_point), box,
                                                             clearance=clearance_mm)
                                    for box in other_ink))
                # Absence of a straight ray is not proof that a bent route is
                # impossible. Only proven rays constrain this local placement.
                if options:
                    departure_options.append(options)
        try:
            if ceiling_plan:
                _wrap_rcp_room_labels(room_labels, room_id, bounds,
                                      inset_mm=max(120.0, clearance_mm + 5.0))
            placed_bounds = _place_room_label_group(
                room_labels, bounds, obstacle_segments, occupied_bounds,
                clearance_mm=clearance_mm, allow_external_band=allow_external_band,
                fit_to_room=architecture_plan or ceiling_plan or power_plan,
                require_clear_placement=ceiling_plan or architecture_plan or power_plan,
                departure_options=departure_options,
            )
        except _RcpRoomLabelFitError as exc:
            if power_plan and architectural_room_callouts is None:
                raise ValueError(
                    f"POWER_ROOM_LABEL_NEEDS_DETAIL: room={room_id}; bounds={bounds}; "
                    f"labels={[label.dxf.get('text', '') for label in room_labels]}; "
                    f"obstacles={[box for box in occupied_bounds if _bounds_overlap(box, bounds)]}"
                ) from exc
            if (architecture_plan or power_plan) and architectural_room_callouts is not None:
                _defer_architectural_room_label(room_labels, room_id, boundaries,
                    architectural_room_callouts, next(entity for entity in entities
                        if entity.dxftype() == "LWPOLYLINE" and "ROOM" in _xdata_values(entity)
                        and _xdata_value(entity, "room_id") == room_id))
                continue
            if rcp_room_callouts is None:
                raise
            boundary = next(entity for entity in entities
                            if entity.dxftype() == "LWPOLYLINE"
                            and _xdata_value(entity, "room_id") == room_id
                            and "RCP_ROOM" in _xdata_values(entity))
            _defer_rcp_room_label(room_labels, boundary, boundaries, rcp_room_callouts)
            continue
        if placed_bounds is not None:
            occupied_bounds.append(placed_bounds)


def _wrap_rcp_room_labels(room_labels: Sequence[Any], room_id: str,
                          bounds: tuple[float, float, float, float], *,
                          inset_mm: float = 120.0) -> None:
    """Measure each room label horizontally after its source WCS projection."""

    available_width = bounds[2] - bounds[0] - 2 * inset_mm
    if available_width <= 0:
        raise _RcpRoomLabelFitError("RCP room has no readable internal annotation area")
    for label in room_labels:
        if label.dxftype() != "MTEXT":
            continue
        # Text remains horizontal after WCS rotation; remeasure its column.
        font = fonts.make_font(get_font_name(label), float(label.dxf.char_height))
        lines: list[str] = []
        for paragraph in label.plain_text().splitlines():
            line = ""
            for word in paragraph.split():
                if font.text_width(word) > available_width:
                    raise _RcpRoomLabelFitError(
                        "RCP room name needs an external label at readable text height: "
                        f"room={room_id}, word={word!r}, required_width_mm="
                        f"{font.text_width(word):.1f}, available_width_mm={available_width:.1f}, "
                        f"text_height_mm={label.dxf.char_height:.1f}"
                    )
                candidate = f"{line} {word}".strip()
                if line and font.text_width(candidate) > available_width:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            lines.append(line)
        label.text = r"\P".join(lines)
        # Empty column space is not ink and must not block the entire room.
        label.dxf.width = min(available_width, max(font.text_width(line) for line in lines)
                              + float(label.dxf.char_height) * .1)


def _wrap_architectural_room_names(entities: list[Any], clearance_mm: float,
                                  callouts: list[_ArchitecturalRoomPaperCallout] | None = None) -> None:
    boundaries: dict[str, Bounds] = {}
    for boundary in entities:
        if boundary.dxftype() != "LWPOLYLINE" or "ROOM" not in _xdata_values(boundary):
            continue
        boundary_room_id = _xdata_value(boundary, "room_id")
        if not boundary_room_id:
            raise ValueError(f"ARCH_ROOM_LABEL_MISSING_SOURCE: handle={boundary.dxf.handle}; room_id is required")
        boundaries[boundary_room_id] = _entity_bounds((boundary,))
    external_rooms: set[str] = set()
    for index, entity in enumerate(entities):
        if entity.dxftype() not in {"TEXT", "MTEXT"} or "ROOM" not in _xdata_values(entity):
            continue
        room_id = _xdata_value(entity, "room_id")
        if not room_id or room_id not in boundaries:
            continue
        value = entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
        if re.fullmatch(r"[\d.]+\s*m2", value.strip()):
            _set_xdata_property(entity, "room_label_field", "area")
            continue
        source_name = _xdata_value(entity, "name") or value
        style = apply_cad_font_style(entity.doc, "SCAFFOLD-ROOM-REGULAR")
        if entity.dxftype() == "TEXT":
            replacement = entity.doc.modelspace().add_mtext(source_name, dxfattribs={
                "layer": entity.dxf.layer, "style": style,
                "color": entity.dxf.get("color", 256), "char_height": entity.dxf.height,
            })
            replacement.set_xdata(APPID_SCAFFOLD, [(tag.code, tag.value)
                                                  for tag in entity.get_xdata(APPID_SCAFFOLD)])
            entity.destroy()
            entities[index] = entity = replacement
        else:
            entity.text = source_name
            entity.dxf.style = style
        _set_xdata_property(entity, "room_label_field", "name")
        _set_xdata_property(entity, "room_label_value", source_name)
        try:
            _wrap_rcp_room_labels([entity], room_id or "", boundaries[room_id],
                                  inset_mm=max(150.0, clearance_mm + 100.0))
        except _RcpRoomLabelFitError as exc:
            if callouts is None:
                raise ValueError(f"ARCH_ROOM_LABEL_NEEDS_DETAIL: room={room_id}; {exc}") from exc
            external_rooms.add(room_id)
    for room_id in sorted(external_rooms):
        if callouts is None:
            raise ValueError(f"ARCH_ROOM_LABEL_NEEDS_DETAIL: room={room_id}; external collector is required")
        room_labels = [entity for entity in entities if entity.dxftype() in {"TEXT", "MTEXT"}
                       and "ROOM" in _xdata_values(entity) and _xdata_value(entity, "room_id") == room_id]
        _defer_architectural_room_label(room_labels, room_id, boundaries, callouts,
            next(entity for entity in entities if entity.dxftype() == "LWPOLYLINE"
                 and "ROOM" in _xdata_values(entity) and _xdata_value(entity, "room_id") == room_id))
    entities[:] = [entity for entity in entities if entity.is_alive]


def _defer_architectural_room_label(labels: Sequence[Any], room_id: str,
                                   room_bounds: Mapping[str, tuple[float, float, float, float]],
                                   callouts: list[_ArchitecturalRoomPaperCallout], boundary: Any) -> None:
    name = next((label for label in labels if _xdata_value(label, "room_label_field") == "name"), None)
    areas = [label for label in labels if label is not name]
    if name is None or len(areas) != 1:
        raise ValueError(f"ARCH_ROOM_LABEL_SOURCE_NEEDS_DATA: room={room_id}")
    area = areas[0].plain_text() if areas[0].dxftype() == "MTEXT" else str(areas[0].dxf.text)
    if re.fullmatch(r"[\d.]+\s*m2", area.strip()) is None:
        raise ValueError(f"ARCH_ROOM_LABEL_AREA_NEEDS_DATA: room={room_id}")
    outer = _union_bounds(tuple(room_bounds.values()))
    points = [(float(x), float(y)) for x, y in boundary.get_points("xy")]
    anchors = tuple((a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)
                    for fraction in (.5, .25, .75)
                    for a, b in zip(points, (*points[1:], points[0]), strict=True))
    anchor = min(anchors, key=lambda point: (min(point[0] - outer[0], outer[2] - point[0],
                                               point[1] - outer[1], outer[3] - point[1]), point))
    callouts.append(_ArchitecturalRoomPaperCallout(
        room_id=room_id, name=_xdata_value(name, "room_label_value") or "",
        area=area, anchor=anchor,
        source_tags=tuple((tag.code, tag.value) for tag in name.get_xdata(APPID_SCAFFOLD)),
        anchor_candidates=anchors,
    ))
    for label in labels:
        label.destroy()


def _defer_rcp_room_label(labels: Sequence[Any], boundary: Any,
                          room_bounds: Mapping[str, tuple[float, float, float, float]],
                          callouts: list[_RcpRoomPaperCallout]) -> None:
    fields = {_xdata_value(label, "room_label_field"): label for label in labels}
    if set(fields) != {"name", "ceiling"}:
        raise ValueError("RCP external room label requires both source fields")
    values = {field: _xdata_value(label, "room_label_value") for field, label in fields.items()}
    if not all(values.values()):
        raise ValueError("RCP external room label is missing its unwrapped source text")
    outer = _union_bounds(tuple(room_bounds.values()))
    points = [(float(x), float(y)) for x, y in boundary.get_points("xy")]
    edge_midpoints = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                      for a, b in zip(points, (*points[1:], points[0]), strict=True)]
    anchor = min(edge_midpoints, key=lambda p: (
        min(p[0] - outer[0], outer[2] - p[0], p[1] - outer[1], outer[3] - p[1]), p,
    ))
    anchors = tuple((a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)
                    for a, b in zip(points, (*points[1:], points[0]), strict=True)
                    for fraction in (.5, .25, .75))
    callouts.append(_RcpRoomPaperCallout(
        room_id=_xdata_value(boundary, "room_id") or "",
        name=str(values["name"]), ceiling=str(values["ceiling"]), anchor=anchor,
        source_tags=tuple((tag.code, tag.value) for tag in fields["name"].get_xdata(APPID_SCAFFOLD)),
        anchor_candidates=anchors,
    ))
    for label in labels:
        label.destroy()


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


def _reflow_rcp_device_annotations(
    entities: list[Any],
    *,
    paper_callouts: list[_RcpDevicePaperCallout] | None = None,
    annotation_mode: str = "full",
    detail_targets: Mapping[str, str] | None = None,
) -> None:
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
    movable_handles = {entity.dxf.handle for entity in labels}
    fixed_text_bounds = [
        _entity_bounds((entity,)) for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and entity.dxf.handle not in movable_handles
    ]
    # Only text and leaders move during this pass. Measuring every INSERT for
    # every candidate used to re-expand the same block thousands of times.
    symbol_boxes = {key: _entity_bounds((symbol,)) for key, symbol in symbols.items()}
    fixed_bounds = [*fixed_text_bounds, *symbol_boxes.values()]
    boundaries = {
        _xdata_value(entity, "room_id"): _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE" and "RCP_ROOM" in _xdata_values(entity)
    }
    # All projected non-device edges are obstacles; visibility is controlled
    # by the existing sheet projector, not by optional RCP semantic markers.
    edge_entities = [
        entity for entity in entities
        if not set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH", "WCS_NORTH", "RCP_DEVICE_LEADER"}
    ]
    fixed_segments = list(_obstacle_segments(edge_entities))
    for entity in edge_entities:
        if entity.dxftype() == "LWPOLYLINE" and entity.closed:
            points = list(entity.get_points("xy"))
            if len(points) > 1:
                fixed_segments.append((tuple(points[-1]), tuple(points[0])))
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
        compact = annotation_mode == "linked_overview"
        if compact:
            reference = label.plain_text().splitlines()[-1]
            target = (detail_targets or {}).get(device_id)
            if not target:
                raise ValueError(f"RCP {device_id}: missing full-name detail")
            if label.dxftype() == "MTEXT":
                label.text = reference
            else:
                label.dxf.text = reference
            _set_xdata_property(label, "detail_sheet_id", target)
        symbol_bounds = symbol_boxes[device_id]
        anchor = (
            (symbol_bounds[0] + symbol_bounds[2]) / 2.0,
            (symbol_bounds[1] + symbol_bounds[3]) / 2.0,
        )
        room_bounds = boundaries.get(_xdata_value(label, "room_id"))
        if label.dxftype() == "MTEXT":
            font = fonts.make_font(get_font_name(label), float(label.dxf.char_height))
            label.dxf.width = max(font.text_width(line) for line in label.plain_text().splitlines()) + float(label.dxf.char_height)
            label.dxf.attachment_point = 1
        _set_text_position(label, (0.0, 0.0))
        reference = _entity_bounds((label,))
        positions = [(anchor[0] + x, anchor[1] + y, x < 0) for x, y in offsets]
        if room_bounds is not None:
            min_x = room_bounds[0] + 150.0 - reference[0]
            max_x = room_bounds[2] - 150.0 - reference[2]
            min_y = room_bounds[1] + 150.0 - reference[1]
            max_y = room_bounds[3] - 150.0 - reference[3]
            if min_x <= max_x and min_y <= max_y:
                positions.extend((min_x + (max_x - min_x) * x / 8,
                                  min_y + (max_y - min_y) * y / 8, False)
                                 for x in range(9) for y in range(9))
        obstacles = (*fixed_bounds, *occupied)
        leader_obstacles = [box for key, box in symbol_boxes.items() if key != device_id]
        leader_obstacles.extend((*fixed_text_bounds, *occupied))
        candidates = []
        for x, y, right_aligned in positions:
            position = (x, y)
            align = (
                TextEntityAlignment.RIGHT
                if right_aligned
                else TextEntityAlignment.LEFT
            )
            if label.dxftype() == "MTEXT":
                label.dxf.attachment_point = 3 if right_aligned else 1
            _set_text_position(label, position, align=align)
            bounds = _entity_bounds((label,))
            if room_bounds is None or not _bounds_within(bounds, (
                room_bounds[0] + 100.0, room_bounds[1] + 100.0,
                room_bounds[2] - 100.0, room_bounds[3] - 100.0,
            )):
                continue
            if any(
                not (
                    bounds[2] < obstacle[0] - 100.0
                    or bounds[0] > obstacle[2] + 100.0
                    or bounds[3] < obstacle[1] - 100.0
                    or bounds[1] > obstacle[3] + 100.0
                )
                for obstacle in obstacles
            ) or any(_segment_bbox_intersects(segment, bounds, clearance=100.0)
                     for segment in fixed_segments):
                continue
            landing = (min(max(anchor[0], bounds[0]), bounds[2]),
                       min(max(anchor[1], bounds[1]), bounds[3]))
            route = (anchor, landing)
            if not any(_segment_bbox_intersects(route, obstacle, clearance=25.0)
                       for obstacle in leader_obstacles):
                candidates.append((math.dist(anchor, landing), position, align, route))
        if not candidates:
            if paper_callouts is None:
                raise ValueError(f"CAD_TEXT_LAYOUT_OVERFLOW: RCP device {device_id} needs a clear annotation band")
            lines = label.plain_text().splitlines()
            paper_callouts.append(_RcpDevicePaperCallout(
                device_id=device_id, name=lines[0], reference=" / ".join(lines[1:]),
                anchor=anchor,
                source_tags=tuple((tag.code, tag.value) for tag in label.get_xdata(APPID_SCAFFOLD)),
                compact_reference=compact,
            ))
            for entity in entities:
                if "RCP_DEVICE_LEADER" in _xdata_values(entity) and _xdata_value(entity, "device_id") == device_id:
                    entity.destroy()
            label.destroy()
            continue
        _distance, position, align, route = min(candidates, key=lambda row: row[0])
        if label.dxftype() == "MTEXT":
            label.dxf.attachment_point = 3 if align == TextEntityAlignment.RIGHT else 1
        _set_text_position(label, position, align=align)
        occupied.append(_entity_bounds((label,)))
        existing = next((entity for entity in entities
                         if "RCP_DEVICE_LEADER" in _xdata_values(entity)
                         and _xdata_value(entity, "device_id") == device_id), None)
        if existing is None:
            existing = label.get_layout().add_lwpolyline(route, dxfattribs={"layer": label.dxf.layer})
            existing.set_xdata(APPID_SCAFFOLD, [
                *((tag.code, tag.value) for tag in label.get_xdata(APPID_SCAFFOLD)
                  if tag.value not in {"RCP_LIGHT", "RCP_SWITCH"}),
                *xdata_strings("RCP_DEVICE_LEADER"),
            ])
            entities.append(existing)
        else:
            existing.set_points(route, format="xy")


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
    # A moved or cropped INSERT owns its paper anchor even when the original
    # floor leader is elsewhere. Retain the leader path for legacy linework.
    callouts = list(_wet_room_fixture_paper_callouts([e for e in entities if _is_fixture_insert(e)]))
    block_keys = {(callout.kind, callout.source_id) for callout in callouts}
    to_remove = [label for key, label in labels.items() if key in block_keys]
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
        if key in block_keys or (key[0] == "route" and not include_route_callouts):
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
    """Build fixture callouts from projected geometry, never copied text.

    A detail sheet may crop a source room while original S-TEXT labels and
    leaders live in a whole-floor annotation lane.  Rebuilding the
    fixture callouts from the P-FIXT entities keeps the plotted detail tied to
    its source geometry without importing off-sheet annotations.
    """

    by_fixture_id: dict[str, _PaperSanitaryCallout] = {}
    for entity in entities:
        if not str(entity.dxf.get("layer", "")).startswith("P-FIXT"):
            continue
        fixture_id = _xdata_value(entity, "fixture_id")
        if not fixture_id or fixture_id in by_fixture_id:
            continue
        if _is_fixture_insert(entity):
            # The connection reference is the insertion point. The centre of
            # rotated, asymmetric fixture ink can be elsewhere.
            point = entity.ocs().to_wcs(entity.dxf.insert)
            anchor = (float(point.x), float(point.y))
        else:
            bounds = _entity_bounds((entity,))
            anchor = ((bounds[0] + bounds[2]) / 2.0, (bounds[1] + bounds[3]) / 2.0)
        by_fixture_id[fixture_id] = _PaperSanitaryCallout(
            kind="fixture",
            source_id=fixture_id,
            display_id=_xdata_value(entity, "display_id") or "",
            anchor=anchor,
            fixture_type=_xdata_value(entity, "fixture_type") or "fixture",
            route_type="",
            room_id=_xdata_value(entity, "room_id") or "",
            source_status=_xdata_value(entity, "source_status") or "needs_engineer_input",
        )
    return tuple(sorted(by_fixture_id.values(), key=lambda item: item.source_id))


def _paper_space_point(viewport: Any, point: tuple[float, float]) -> tuple[float, float]:
    """Use the DXF library's native degree/DCS/target transform for top views."""
    transformed = viewport.get_transformation_matrix().transform((*point, 0.0))
    return (float(transformed.x), float(transformed.y))


def _power_symbol_routing_circle(entity: Any, viewport: Any) -> CircularAnnotationObstacle | None:
    """Enclose actual round block ink; unsupported geometry keeps its box."""
    if entity.dxftype() != "INSERT":
        return None
    parts = list(entity.virtual_entities())
    rings = [part for part in parts if part.dxftype() == "CIRCLE"]
    if len(rings) != 1 or any(part.dxftype() not in {"CIRCLE", "LINE"} for part in parts):
        return None
    ring = rings[0]
    center = _paper_space_point(viewport, (ring.dxf.center.x, ring.dxf.center.y))
    edge_x = _paper_space_point(viewport, (ring.dxf.center.x + ring.dxf.radius, ring.dxf.center.y))
    edge_y = _paper_space_point(viewport, (ring.dxf.center.x, ring.dxf.center.y + ring.dxf.radius))
    radius = math.dist(center, edge_x)
    if abs(radius - math.dist(center, edge_y)) > 1e-6:
        return None
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("Invalid actual power symbol circle")
    for part in parts:
        if part.dxftype() == "LINE":
            for point in (part.dxf.start, part.dxf.end):
                radius = max(radius, math.dist(center, _paper_space_point(viewport, (point.x, point.y))))
    return CircularAnnotationObstacle(center, radius)


@dataclass(frozen=True)
class _CalloutRoutingInk:
    text: tuple[tuple[float, float, float, float], ...]
    architecture: tuple[tuple[float, float, float, float], ...]
    symbol_bounds: dict[str, tuple[float, float, float, float]]
    symbol_circles: dict[str, CircularAnnotationObstacle]
    internal_leaders: tuple[tuple[float, float, float, float], ...]
    room_edges: tuple[Bounds, ...] = ()


def _overview_routing_ink(ink: _CalloutRoutingInk, sheet: CadSheetContract) -> _CalloutRoutingInk:
    compact = ((sheet.model_kind == "power_plan" and sheet.power_annotation_mode == "linked_overview")
               or (sheet.model_kind == "lighting_rcp" and sheet.rcp_annotation_mode == "linked_overview"))
    if not compact or sheet.viewport_crop_mode:
        return ink
    # Human-approved paper buffer only; actual radius and all rectangular ink stay unchanged.
    return replace(ink, symbol_circles={key: replace(circle, clearance_mm=.5)
                                      for key, circle in ink.symbol_circles.items()})


def _power_circle_outline_targets(symbol: Any, viewport: Any) -> tuple[tuple[tuple[float, float], ...], CircularAnnotationObstacle | None]:
    """Actual ring ports only; an enclosing routing box is not symbol ink."""
    document = symbol.doc
    if symbol.dxf.get("invisible", 0):
        return (), None
    context = RenderContext(document)
    context.set_current_layout(viewport.get_layout())
    context.current_layout_properties.set_colors("#ffffff", fg="#000000")
    context.push_state(context.resolve_all(symbol))
    rings = []
    for part in symbol.virtual_entities():
        if part.dxftype() != "CIRCLE" or part.dxf.get("invisible", 0):
            continue
        layer_name = context.resolve_layer(part)
        if layer_name not in document.layers or layer_name.casefold() in {str(name).casefold() for name in viewport.frozen_layers}:
            continue
        layer = document.layers.get(layer_name)
        properties = context.resolve_all(part)
        if (not properties.is_visible or not layer.dxf.get("plot", 1)
                or properties.color[:7].lower() == "#ffffff"
                or len(properties.color) == 9 and properties.color[-2:] == "00"):
            continue
        radius = float(part.dxf.radius)
        if (not math.isfinite(radius) or radius <= 0 or part.dxf.center.distance(symbol.dxf.insert) > 1e-5
                or tuple(part.dxf.extrusion) != (0., 0., 1.)):
            continue
        rings.append(part)
    if not rings:
        return (), None
    ring = max(rings, key=lambda part: part.dxf.radius)
    center = _paper_space_point(viewport, (ring.dxf.center.x, ring.dxf.center.y))
    ports = tuple(_paper_space_point(viewport, (
        ring.dxf.center.x + ring.dxf.radius * math.cos(index*math.pi/4),
        ring.dxf.center.y + ring.dxf.radius * math.sin(index*math.pi/4),
    )) for index in range(8))
    radii = [math.dist(point, center) for point in ports]
    if max(radii) - min(radii) > 1e-7:
        return (), None
    return ports, CircularAnnotationObstacle(center, radii[0])


def _hidden_discipline_context_layers(discipline: str, layers: set[str]) -> set[str]:
    """Use the same schematic-furniture plot policy before and after annotation."""
    return ({name for name in layers if name.startswith("A-FIXT-")}
            if discipline in {"sanitary", "electrical"} else set())


def _local_power_bank_limits(layout: Any, sheet: CadSheetContract, viewport: Any,
                             view_bounds: tuple[float, float, float, float]) -> tuple[float, float]:
    """Bound visible source host/device and numerical ink, not blank margins."""
    boxes = []
    frozen = {str(name).casefold() for name in viewport.frozen_layers}
    for entity in layout.doc.modelspace():
        if _xdata_value(entity, "cad_sheet_id") != sheet.sheet_id:
            continue
        layer = layout.doc.layers.get(entity.dxf.layer)
        if (entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen()
                or not layer.dxf.get("plot", 1) or str(entity.dxf.layer).casefold() in frozen):
            continue
        source_layer = _xdata_value(entity, "source_layer") or str(entity.dxf.layer)
        parts = ([entity] if entity.dxftype() in {"TEXT", "MTEXT"} else
                 [p for p in entity.virtual_entities() if p.dxftype() in {"TEXT", "MTEXT"}]
                 if entity.dxftype() == "DIMENSION" else
                 list(_opening_parts(entity)) if source_layer.startswith(("A-WALL", "A-DOOR", "A-WIND", "A-STAIR", "A-FIXT"))
                 or "DEVICE" in _xdata_values(entity) else [])
        # Visible grid tags are plotted text even when the grid strokes are
        # excluded from the power plan silhouette. Measure them in WCS.
        if entity.dxftype() == "INSERT" and {"GRID", "OPENING", "ARCH_DETAIL"}.intersection(_xdata_values(entity)):
            for attr in entity.attribs:
                if attr.is_invisible or attr.dxf.get("invisible", 0):
                    continue
                attr_layer = layout.doc.layers.get(attr.dxf.layer)
                if (attr_layer.is_off() or attr_layer.is_frozen() or not attr_layer.dxf.get("plot", 1)
                        or str(attr.dxf.layer).casefold() in frozen):
                    continue
                parts.append(attr)
        for part in parts:
            b = _entity_bounds((part,))
            points = [_paper_space_point(viewport, (x, y)) for x in (b[0], b[2]) for y in (b[1], b[3])]
            box = (min(p[0] for p in points), min(p[1] for p in points),
                   max(p[0] for p in points), max(p[1] for p in points))
            if box[2] < view_bounds[0] or box[0] > view_bounds[2] or box[3] < view_bounds[1] or box[1] > view_bounds[3]:
                continue
            boxes.append((max(view_bounds[0], box[0]), min(view_bounds[2], box[2])))
    if not boxes or min(b[0] for b in boxes) >= max(b[1] for b in boxes):
        raise ValueError(f"{sheet.sheet_id}: no visible source body for local annotation banks")
    return min(b[0] for b in boxes), max(b[1] for b in boxes)


def _paper_annotation_text(layout: Any) -> tuple[DXFGraphic, ...]:
    texts: list[DXFGraphic] = []
    for entity in layout:
        parts = ([entity] if entity.dxftype() in {"TEXT", "MTEXT", "ATTRIB"} else
                 [part for part in entity.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}]
                 if entity.dxftype() == "DIMENSION" else
                 list(entity.attribs) if entity.dxftype() == "INSERT" else [])
        texts.extend(part for part in parts if not part.dxf.get("invisible", 0)
                     and not (part.dxftype() == "ATTRIB" and part.is_invisible))
    return tuple(texts)


def _paper_north_marker_bounds(layout: Any) -> tuple[float, float, float, float] | None:
    components = [entity for entity in layout if "WCS_NORTH" in _xdata_values(entity)]
    if not components:
        return None
    bounds = [_entity_bounds((entity,)) for entity in components]
    return (min(box[0] for box in bounds), min(box[1] for box in bounds),
            max(box[2] for box in bounds), max(box[3] for box in bounds))


def _discard_unseen_grid_gap_segments(entities: list[Any], viewport: Any) -> None:
    center = viewport.dxf.center
    view = (float(center.x) - float(viewport.dxf.width) / 2,
            float(center.y) - float(viewport.dxf.height) / 2,
            float(center.x) + float(viewport.dxf.width) / 2,
            float(center.y) + float(viewport.dxf.height) / 2)
    for entity in tuple(entities):
        if not entity.is_alive or "GRID_GAP_SEGMENT" not in _xdata_values(entity):
            continue
        bounds = _entity_bounds((entity,))
        corners = [_paper_space_point(viewport, (x, y))
                   for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        paper = (min(point[0] for point in corners), min(point[1] for point in corners),
                 max(point[0] for point in corners), max(point[1] for point in corners))
        if not _bounds_overlap(paper, view):
            entity.get_layout().delete_entity(entity)
            entities.remove(entity)


def _segment_ink_bounds(a: tuple[float, float], b: tuple[float, float]) -> Iterator[Bounds]:
    """Cover a slanted line with short boxes, so its empty bounding rectangle stays routable."""
    slanted = min(abs(a[0] - b[0]), abs(a[1] - b[1])) > .01
    count = max(1, math.ceil(math.dist(a, b) / 2.)) if slanted else 1
    for index in range(count):
        (x0, y0), (x1, y1) = (
            (a[0] + (b[0] - a[0]) * step / count, a[1] + (b[1] - a[1]) * step / count)
            for step in (index, index + 1))
        yield min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _rcp_room_edges(entity: Any, viewport: Any) -> Iterator[Bounds]:
    """Project room axes and wall faces as crossable lines in paper millimetres."""
    if entity.dxftype() == "LWPOLYLINE" and "RCP_ROOM" in _xdata_values(entity):
        vertices = [_paper_space_point(viewport, (float(x), float(y))) for x, y in entity.get_points("xy")]
        vertices.extend(vertices[:1])
    elif entity.dxftype() == "LINE" and entity.dxf.layer.startswith("A-WALL"):
        vertices = [_paper_space_point(viewport, (p.x, p.y)) for p in (entity.dxf.start, entity.dxf.end)]
    else:
        return
    for (x0, y0), (x1, y1) in zip(vertices, vertices[1:], strict=False):
        # A quarter turn can leave a tiny projection residue. A diagonal
        # cannot share a segment with an orthogonal leader.
        if abs(x0 - x1) < 1e-7 and abs(y0 - y1) > 1e-7:
            yield x0, min(y0, y1), x0, max(y0, y1)
        elif abs(y0 - y1) < 1e-7 and abs(x0 - x1) > 1e-7:
            yield min(x0, x1), y0, max(x0, x1), y0


def _collect_callout_routing_ink(layout: Any, sheet: CadSheetContract, viewport: Any) -> _CalloutRoutingInk:
    """Project existing fixed ink once, before allocating any new paper labels."""
    device_plan = sheet.model_kind in {"lighting_rcp", "power_plan"}
    text_boxes: list[tuple[float, float, float, float]] = []
    architecture: list[tuple[float, float, float, float]] = []
    internal_leaders: list[tuple[float, float, float, float]] = []
    symbol_bounds: dict[str, tuple[float, float, float, float]] = {}
    symbol_circles: dict[str, CircularAnnotationObstacle] = {}

    def paper_bounds(entity: Any) -> tuple[float, float, float, float]:
        # Unlimited-width room names are single lines, even when ezdxf estimates a wrap.
        room = (sheet.model_kind == "power_plan" and entity.dxftype() == "MTEXT"
                and _xdata_value(entity, "room_label_field") == "name")
        bounds = _room_ink_bounds((entity,)) if room else _entity_bounds((entity,))
        corners = [_paper_space_point(viewport, (x, y))
                   for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        return (min(p[0] for p in corners), min(p[1] for p in corners),
                max(p[0] for p in corners), max(p[1] for p in corners))

    room_text_groups: dict[str, list[tuple[float, float, float, float]]] = {}
    room_edges: set[Bounds] = set()
    for entity in layout.doc.modelspace():
        if _xdata_value(entity, "cad_sheet_id") != sheet.sheet_id:
            continue
        if sheet.model_kind == "lighting_rcp":
            room_edges.update(_rcp_room_edges(entity, viewport))
        local_power = sheet.model_kind == "power_plan" and bool(sheet.viewport_policy and sheet.viewport_policy.local_source_annotation_banks)
        if local_power:
            layer = layout.doc.layers.get(entity.dxf.layer)
            if (entity.dxf.get("invisible", 0) or layer.is_off() or layer.is_frozen()
                    or not layer.dxf.get("plot", 1) or entity.dxf.layer in viewport.frozen_layers):
                continue
        if device_plan:
            if (entity.dxftype() in {"CIRCLE", "INSERT"}
                    and set(_xdata_values(entity)) & {"RCP_LIGHT", "RCP_SWITCH", "DEVICE"}
                    and (device_id := _xdata_value(entity, "device_id"))):
                circle = _power_symbol_routing_circle(entity, viewport) if sheet.model_kind == "power_plan" else None
                if circle is not None:
                    symbol_circles[device_id] = circle
                else:
                    symbol_bounds[device_id] = paper_bounds(entity)
            if "RCP_DEVICE_LEADER" in _xdata_values(entity):
                for start, end in _obstacle_segments((entity,)):
                    a, b = _paper_space_point(viewport, start), _paper_space_point(viewport, end)
                    if math.dist(a, b) > .01:
                        internal_leaders.extend(_segment_ink_bounds(a, b))
        texts = ([entity] if entity.dxftype() in {"TEXT", "MTEXT"} else
                 [row for row in entity.virtual_entities() if row.dxftype() in {"TEXT", "MTEXT"}]
                 if entity.dxftype() == "DIMENSION" else
                 [row for row in entity.attribs if not row.is_invisible]
                 if entity.dxftype() == "INSERT" else [])
        if ((str(entity.dxf.layer).startswith(("A-FIXT", "A-DOOR"))
                or sheet.model_kind == "power_plan" and entity.dxftype() == "INSERT"
                and _xdata_value(entity, "device_id")) and entity.dxftype() not in {"TEXT", "MTEXT"}
                and _xdata_value(entity, "device_id") not in symbol_circles):
            architecture.extend(paper_bounds(part) for part in _opening_parts(entity))
        for text in texts:
            bounds = paper_bounds(text)
            if sheet.model_kind in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"} or local_power:
                left = float(viewport.dxf.center.x)-float(viewport.dxf.width)/2
                bottom = float(viewport.dxf.center.y)-float(viewport.dxf.height)/2
                right, top = left+float(viewport.dxf.width), bottom+float(viewport.dxf.height)
                if not _bounds_overlap(bounds, (left, bottom, right, top)):
                    continue
                bounds = (max(left, bounds[0]), max(bottom, bounds[1]),
                          min(right, bounds[2]), min(top, bounds[3]))
            text_boxes.append(bounds)
            if sheet.model_kind == "power_plan" and "ROOM" in _xdata_values(entity):
                rid = _xdata_value(entity, "room_id") or next(
                    (m for m in _xdata_values(entity) if re.fullmatch(r"object-\d+", m)),
                    "",
                )
                if rid:
                    room_text_groups.setdefault(rid, []).append(bounds)
    for boxes in room_text_groups.values():
        if len(boxes) >= 2:
            ux0 = min(b[0] for b in boxes) - 0.5
            uy0 = min(b[1] for b in boxes) - 0.5
            ux1 = max(b[2] for b in boxes) + 0.5
            uy1 = max(b[3] for b in boxes) + 0.5
            text_boxes.append((ux0, uy0, ux1, uy1))
    # Paper dimensions, scale notes and title-block attributes already occupy
    # paper coordinates. Their cached numerical ink is as binding as model ink.
    text_boxes.extend(_entity_bounds((text,)) for text in _paper_annotation_text(layout))
    north_bounds = _paper_north_marker_bounds(layout)
    if north_bounds is not None:
        text_boxes.append(north_bounds)
    return _CalloutRoutingInk(tuple(text_boxes), tuple(architecture), symbol_bounds,
                              symbol_circles, tuple(internal_leaders), tuple(sorted(room_edges)))


def _detach_rcp_paper_notes(entities: Sequence[Any], modelspace: Any) -> tuple[Any, ...]:
    """Separate source sheet notes from the geometry used to choose scale."""
    notes = []
    for entity in entities:
        if entity.dxftype() in {"TEXT", "MTEXT"} and set(_xdata_values(entity)) & {
            "RCP_NOTE", "RCP_LEGEND", "RCP_MATERIAL_SCHEDULE",
        }:
            notes.append(entity.copy())
            modelspace.delete_entity(entity)
    return tuple(notes)


def _draw_rcp_paper_notes(layout: Any, sheet: CadSheetContract,
                          notes: Sequence[Any], viewport: Any) -> None:
    """Draw editable, measured source notes only in the reserved paper bands."""
    document = layout.doc
    style = _rcp_text_style(document)
    left = float(viewport.dxf.center.x) - float(viewport.dxf.width) / 2.0
    bottom = float(viewport.dxf.center.y) - float(viewport.dxf.height) / 2.0
    top = bottom + float(viewport.dxf.height)
    width = float(viewport.dxf.width) - 4.0
    policy = sheet.viewport_policy
    if policy is None or width <= 0.0:
        raise ValueError(f"{sheet.sheet_id} has no RCP paper-note reservation")
    groups = (
        ([row for row in notes if "RCP_NOTE" in _xdata_values(row)],
         top + policy.top_annotation_band_height_mm - 2.0, top + 1.0),
        (sorted((row for row in notes if "RCP_NOTE" not in _xdata_values(row)),
                key=lambda row: int(_xdata_value(row, "row") or 0)),
         bottom - 2.0, bottom - policy.bottom_annotation_band_height_mm + policy.bottom_legend_reserved_height_mm + 1.0),
    )
    for rows, cursor, lower_limit in groups:
        for row in rows:
            height = 3.0 if "RCP_LEGEND" in _xdata_values(row) else 2.5
            font = canonical_cad_font(height)
            lines: list[str] = []
            for paragraph in row.plain_text().splitlines():
                line = ""
                for word in paragraph.split():
                    if font.text_width(word) > width:
                        raise ValueError(f"{sheet.sheet_id} RCP note word exceeds the paper band")
                    candidate = f"{line} {word}".strip()
                    if line and font.text_width(candidate) > width:
                        lines.append(line)
                        line = word
                    else:
                        line = candidate
                lines.append(line)
            escaped = [line.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
                       for line in lines]
            text = layout.add_mtext(r"\P".join(escaped), dxfattribs={
                "layer": "E-TEXT", "style": style, "char_height": height,
                "width": width, "insert": (left + 2.0, cursor), "attachment_point": 1,
            })
            text.set_xdata(APPID_SCAFFOLD, [
                (tag.code, "coordinate_frame=PAPER_SPACE"
                 if str(tag.value).startswith("coordinate_frame=") else tag.value)
                for tag in row.get_xdata(APPID_SCAFFOLD)
            ])
            bounds = _entity_bounds((text,))
            if bounds[1] < lower_limit or bounds[2] > left + width + 2.0 + .01:
                raise ValueError(f"{sheet.sheet_id} RCP notes need a readable continuation sheet")
            cursor = bounds[1] - 1.5


class _JointPlanOptions(TypedDict, total=False):
    leader_trunk_tolerance_mm: float
    max_plan_attempts: int


@dataclass
class _PowerPaperPlanningContext:
    search_budget: AnnotationSearchBudget
    max_plan_attempts: int = 8
    # Lighting keeps its plain rails until a source has no clear path to them.
    measure_travel: bool = True
    side_travel_costs: Mapping[str, Mapping[AnnotationSide, float]] | None = None
    device_paper_anchors: Mapping[str, tuple[tuple[float, float], ...]] | None = None
    device_outline_circles: Mapping[str, CircularAnnotationObstacle] | None = None
    fixed_ink: _CalloutRoutingInk | None = None
    prepared_placements: tuple[SanitaryPaperCalloutPlacement, ...] | None = None
    placements: tuple[SanitaryPaperCalloutPlacement, ...] = ()
    relayout: Callable[[Mapping[str, Mapping[AnnotationSide, float]]], tuple[SanitaryPaperCalloutPlacement, ...]] | None = None


def _reflow_rcp_dimension_labels(layout: Any, sheet: CadSheetContract, viewport: Any) -> None:
    """Keep the numerical dimensions off device targets without moving dimension lines."""
    def paper_bounds(entity: Any) -> Bounds:
        x1, y1, x2, y2 = _entity_bounds((entity,))
        corners = [_paper_space_point(viewport, (x, y)) for x in (x1, x2) for y in (y1, y2)]
        return (min(p[0] for p in corners), min(p[1] for p in corners),
                max(p[0] for p in corners), max(p[1] for p in corners))

    def expanded(bounds: Bounds) -> Bounds:
        return bounds[0] - 1., bounds[1] - 1., bounds[2] + 1., bounds[3] + 1.

    entities = [row for row in layout.doc.modelspace() if _xdata_value(row, "cad_sheet_id") == sheet.sheet_id]
    symbols = [paper_bounds(row) for row in entities if row.dxftype() in {"INSERT", "CIRCLE"}
               and {"RCP_SWITCH", "RCP_LIGHT"}.intersection(_xdata_values(row))]
    if not symbols:
        return
    text = {row: paper_bounds(row) for row in entities if row.dxftype() in {"TEXT", "MTEXT"}}
    cx, cy = float(viewport.dxf.center.x), float(viewport.dxf.center.y)
    half_w, half_h = float(viewport.dxf.width) / 2, float(viewport.dxf.height) / 2
    limits = (cx - half_w, cy - half_h, cx + half_w, cy + half_h)
    origin = _paper_space_point(viewport, (0., 0.))
    for row, bounds in text.items():
        if "RCP_DIMENSION" not in _xdata_values(row) or not any(
            _bounds_overlap(expanded(bounds), ink) for ink in symbols
        ):
            continue
        angle = math.radians(float(row.dxf.get("rotation", 0.)))
        axis = (math.cos(angle), math.sin(angle))
        for paper_shift in (4., -4., 8., -8., 12., -12., 16., -16., 24., -24.):
            tip = _paper_space_point(viewport, axis)
            size = math.dist(origin, tip)
            distance = paper_shift / size
            dx, dy = ((tip[0] - origin[0]) * distance, (tip[1] - origin[1]) * distance)
            moved = (bounds[0] + dx, bounds[1] + dy, bounds[2] + dx, bounds[3] + dy)
            if _bounds_within(moved, limits) and not any(
                _bounds_overlap(expanded(moved), ink)
                for ink in (*symbols, *(box for other, box in text.items() if other is not row))
            ):
                row.translate(axis[0] * distance, axis[1] * distance, 0.)
                text[row] = moved
                break


def _draw_rcp_room_paper_callouts(
    layout: Any, sheet: CadSheetContract,
    callouts: Sequence[_RcpRoomPaperCallout | _ArchitecturalRoomPaperCallout], viewport: Any,
    device_callouts: Sequence[_RcpDevicePaperCallout] = (),
) -> None:
    if sheet.model_kind == "lighting_rcp":
        _reflow_rcp_dimension_labels(layout, sheet, viewport)
    lighting = sheet.model_kind == "lighting_rcp"
    if not (lighting or sheet.model_kind == "power_plan") or not (callouts or device_callouts):
        _draw_rcp_room_paper_callout_attempt(layout, sheet, callouts, viewport, device_callouts)
        return
    context = _PowerPaperPlanningContext(AnnotationSearchBudget(), measure_travel=not lighting)
    existing_handles = {entity.dxf.handle for entity in layout}

    def discard_attempt_ink() -> None:
        for entity in list(layout):
            if entity.dxf.handle not in existing_handles:
                layout.delete_entity(entity)

    # Reallocate the existing24 plans to changed layouts, not fresh budgets.
    # A completed joint failure may move text; exhaustion/invalid source may not.
    allocations = (24, 8, 8) if lighting else (2, 6, 8, 8)
    allocated = 0
    try:
        for index, limit in enumerate(allocations):
            context.max_plan_attempts = limit
            allocated += limit
            try:
                _draw_rcp_room_paper_callout_attempt(layout, sheet, callouts, viewport, device_callouts,
                                                    _context=context)
                return
            except AnnotationJointPlanningExceeded as error:
                discard_attempt_ink()
                context.search_budget.check("rail_reflow", error.source_id)
                if index == len(allocations)-1:
                    raise ValueError(f"{sheet.sheet_id}: {error}; layout_reflows={index}; "
                                     f"joint_plan_allocation={allocated}/{sum(allocations)}") from error
                if not context.measure_travel:
                    context.measure_travel = True
                    continue
                assert context.relayout is not None and context.side_travel_costs is not None
                replacement = reflow_conflicted_paper_callouts(context.placements,
                    context.side_travel_costs, error.feedback_source_ids, relayout=context.relayout)
                context.search_budget.check("rail_reflow_complete", error.source_id)
                if replacement is None:
                    raise ValueError(f"{sheet.sheet_id}: {error}; no remaining measured rail layout; "
                                     f"joint_plan_allocation={allocated}/{sum(allocations)}") from error
                context.side_travel_costs = replacement.side_travel_costs_mm
                context.prepared_placements = replacement.placements
    except ValueError:
        discard_attempt_ink()
        raise


def _draw_rcp_room_paper_callout_attempt(
    layout: Any, sheet: CadSheetContract,
    callouts: Sequence[_RcpRoomPaperCallout | _ArchitecturalRoomPaperCallout], viewport: Any,
    device_callouts: Sequence[_RcpDevicePaperCallout] = (),
    *, _context: _PowerPaperPlanningContext | None = None,
) -> None:
    """Allocate room and device labels together on the same reserved rails."""

    if not callouts and not device_callouts:
        return
    device_plan = sheet.model_kind in {"lighting_rcp", "power_plan"}
    four_sided_power = sheet.model_kind == "power_plan"
    architecture_plan = sheet.model_kind == "floor_plan"
    joint_plan = device_plan or architecture_plan
    search_budget = _context.search_budget if _context is not None else AnnotationSearchBudget() if joint_plan else None
    policy = sheet.viewport_policy
    if policy is None:
        raise ValueError(f"{sheet.sheet_id} has no RCP room-label reservation")
    cx, cy = float(viewport.dxf.center.x), float(viewport.dxf.center.y)
    half_width, half_height = float(viewport.dxf.width) / 2, float(viewport.dxf.height) / 2
    view_bounds = (cx - half_width, cy - half_height, cx + half_width, cy + half_height)
    rcp_routing_bounds = (view_bounds[0]-policy.annotation_rail_width_mm+1., view_bounds[1]+1.,
                          view_bounds[2]+policy.annotation_rail_width_mm-1., view_bounds[3]-1.)
    local_banks = (_local_power_bank_limits(layout, sheet, viewport, view_bounds)
                   if four_sided_power and policy.local_source_annotation_banks else None)
    travel_bounds = (local_banks[0], view_bounds[1], local_banks[1], view_bounds[3]) if local_banks else view_bounds
    sources: dict[str, _RcpRoomPaperCallout | _ArchitecturalRoomPaperCallout | _RcpDevicePaperCallout] = {
        **{row.room_id: row for row in callouts},
        **{row.device_id: row for row in device_callouts},
    }
    if len(sources) != len(callouts) + len(device_callouts):
        raise ValueError(f"{sheet.sheet_id} duplicated an external source label")
    fixed_ink = (_context.fixed_ink if _context is not None else None)
    if fixed_ink is None:
        fixed_ink = _collect_callout_routing_ink(layout, sheet, viewport)
        fixed_ink = _overview_routing_ink(fixed_ink, sheet)
        if _context is not None:
            _context.fixed_ink = fixed_ink
    side_travel_costs: Mapping[str, Mapping[AnnotationSide, float]] | None = None
    device_paper_anchors: dict[str, tuple[tuple[float, float], ...]] = {}
    device_outline_circles: dict[str, CircularAnnotationObstacle] = {}
    if four_sided_power or device_plan and _context is not None and _context.measure_travel:
        # New labels are not yet present. Measure only static source ink; the
        # complete joint gate later adds real text, landings and all leaders.
        existing_paper_ink = [_entity_bounds((entity,)) for entity in layout
                              if entity.dxftype() in {"TEXT", "MTEXT"}]
        north_bounds = _paper_north_marker_bounds(layout)
        if north_bounds is not None:
            existing_paper_ink.append(north_bounds)
        # Staggered labels use the reserved side band, not one shared gutter
        # column. Routing and measured label seals must permit the same band.
        routing_bounds = (view_bounds[0] - policy.annotation_rail_width_mm + 1.0,
                          view_bounds[1] - policy.bottom_annotation_band_height_mm + 1.,
                          view_bounds[2] + policy.annotation_rail_width_mm - 1.0,
                          view_bounds[3] + policy.top_annotation_band_height_mm - 1.)
        if not four_sided_power:
            routing_bounds = rcp_routing_bounds
        measured_side_travel_costs: dict[str, dict[AnnotationSide, float]] = {}
        side_travel_costs = measured_side_travel_costs
        cached_costs = _context.side_travel_costs if _context is not None else None
        if cached_costs is not None:
            if _context is None:
                raise ValueError(f"{sheet.sheet_id}: cached rail costs require their source context")
            side_travel_costs = cached_costs
            device_paper_anchors.update(_context.device_paper_anchors or {})
            device_outline_circles.update(_context.device_outline_circles or {})
        for identity, source in (sources.items() if cached_costs is None else ()):
            obstacles = [*fixed_ink.text, *existing_paper_ink]
            if isinstance(source, (_ArchitecturalRoomPaperCallout, _RcpRoomPaperCallout)):
                obstacles.extend(fixed_ink.architecture)
            if not isinstance(source, _ArchitecturalRoomPaperCallout):
                obstacles.extend((*fixed_ink.internal_leaders,
                                  *(box for key, box in fixed_ink.symbol_bounds.items() if key != identity)))
            source_anchors = (source.anchor_candidates if isinstance(source, (_ArchitecturalRoomPaperCallout, _RcpRoomPaperCallout))
                              and source.anchor_candidates else (source.anchor,))
            paper_anchors = tuple(_paper_space_point(viewport, point) for point in source_anchors)
            try:
                costs = measure_annotation_rail_travel(
                    paper_anchors,
                    viewport_bounds=travel_bounds, bounds=routing_bounds, obstacles=obstacles,
                    circular_obstacles=tuple(circle for key, circle in fixed_ink.symbol_circles.items() if key != identity),
                    search_budget=search_budget, source_id=identity,
                )
            except ValueError as error:
                raise ValueError(f"{sheet.sheet_id} source {identity}: static rail travel inconclusive: {error}") from error
            if (not any(math.isfinite(value) for value in costs.values())
                    and isinstance(source, _PowerDevicePaperCallout)
                    and (policy.allow_annotation_outline_targets
                         or sheet.power_annotation_mode == "linked_overview" and sheet.sheet_id in {"E-201", "E-202"}
                         and source.compact_reference)):
                symbols = [entity for entity in layout.doc.modelspace().query("INSERT")
                           if _xdata_value(entity, "device_id") == identity
                           and _xdata_value(entity, "cad_sheet_id") == sheet.sheet_id
                           and "DEVICE" in _xdata_values(entity)]
                if len(symbols) == 1:
                    ports, circle = _power_circle_outline_targets(symbols[0], viewport)
                    ports = tuple(point for point in ports if view_bounds[0] <= point[0] <= view_bounds[2]
                                  and view_bounds[1] <= point[1] <= view_bounds[3])
                    if ports and circle is not None:
                        paper_anchors = (*paper_anchors, *ports)
                        try:
                            costs = measure_annotation_rail_travel(
                                paper_anchors, viewport_bounds=travel_bounds, bounds=routing_bounds, obstacles=obstacles,
                                circular_obstacles=tuple(value for key, value in fixed_ink.symbol_circles.items() if key != identity),
                                source_outline=CircularAnnotationSource(circle.center, circle.radius),
                                search_budget=search_budget, source_id=identity,
                            )
                        except ValueError as error:
                            raise ValueError(f"{sheet.sheet_id} source {identity}: outline rail travel inconclusive: {error}") from error
                        device_outline_circles[identity] = circle
            if not four_sided_power:
                costs["top"] = costs["bottom"] = math.inf
            if isinstance(source, _RcpDevicePaperCallout):
                device_paper_anchors[identity] = paper_anchors
            if not any(math.isfinite(value) for value in costs.values()):
                raise ValueError(f"{sheet.sheet_id} source {identity} needs a source-backed detail: no clear static rail path")
            measured_side_travel_costs[identity] = costs
        if _context is not None and cached_costs is None:
            _context.side_travel_costs = side_travel_costs
            _context.device_paper_anchors = device_paper_anchors
            _context.device_outline_circles = device_outline_circles
    def room_paper_anchor(row: _RcpRoomPaperCallout | _ArchitecturalRoomPaperCallout) -> tuple[float, float]:
        if not isinstance(row, _ArchitecturalRoomPaperCallout):
            return _paper_space_point(viewport, row.anchor)
        points = [_paper_space_point(viewport, point) for point in row.anchor_candidates]
        return min(points, key=lambda point: min(point[0] - view_bounds[0], view_bounds[2] - point[0]))

    measured_widths = {
        identity: max(canonical_cad_font(3.0 if isinstance(row, _RcpDevicePaperCallout) else 3.5)
                      .text_width(row.name), 0.0 if isinstance(row, _RcpDevicePaperCallout) and row.compact_reference
                      else canonical_cad_font(2.5).text_width(
                          row.reference if isinstance(row, _RcpDevicePaperCallout) else
                          row.area if isinstance(row, _ArchitecturalRoomPaperCallout) else row.ceiling)) + 2.0
        for identity, row in sources.items()
    }
    measured_vertical_bounds = {}
    secondary_pitches = {}
    measured_pitch = sheet.model_kind == "lighting_rcp" or four_sided_power and any(
        isinstance(row, _PowerDevicePaperCallout) and row.compact_reference for row in sources.values())
    if sources:
        for identity, row in sources.items():
            compact = isinstance(row, _RcpDevicePaperCallout) and row.compact_reference
            envelope, pitch = cad_callout_vertical_metrics(
                3.0 if isinstance(row, _RcpDevicePaperCallout) else 3.5, compact=compact)
            secondary_pitches[identity] = pitch
            # Protect the actual one/two-line envelope, with paper rounding
            # slack, rather than reserving a hidden second line for codes.
            measured_vertical_bounds[identity] = envelope
    paper_callouts = [SanitaryPaperCallout(
            source_id=row.room_id, display_id=row.area if isinstance(row, _ArchitecturalRoomPaperCallout) else row.ceiling, fixture_type="room",
            anchor=room_paper_anchor(row), display_name_override=row.name,
        ) for row in callouts] + [SanitaryPaperCallout(
            source_id=row.device_id, display_id=row.reference, fixture_type="device",
            anchor=_paper_space_point(viewport, row.anchor), display_name_override=row.name,
        ) for row in device_callouts]

    occupied_label_text = (list(fixed_ink.text) if local_banks else
                           [_entity_bounds((text,)) for text in _paper_annotation_text(layout)])
    if not local_banks and (north_bounds := _paper_north_marker_bounds(layout)) is not None:
        occupied_label_text.append(north_bounds)

    room_pitch = 11.0
    room_gap = 0.0
    if architecture_plan and measured_vertical_bounds:
        room_gap = canonical_cad_font(3.5).text_width("--")
        envelope_height = max(hi - lo for lo, hi in measured_vertical_bounds.values())
        room_pitch = max(room_pitch, envelope_height + room_gap)

        # Rooms aligned on one row should fan out above and below the
        # nearest room. This affects label order only, never the source ports.
        rows_by_level: dict[tuple[bool, float], list[int]] = {}
        for index, note in enumerate(paper_callouts):
            rows_by_level.setdefault((note.anchor[0] < cx, round(note.anchor[1], 3)), []).append(index)
        for (left_side, _), indices in rows_by_level.items():
            indices.sort(key=lambda k: paper_callouts[k].anchor[0], reverse=not left_side)
            for rank, k in enumerate(indices[1:], 1):
                note = paper_callouts[k]
                offset = ((rank + 1) // 2) * room_pitch * (1 if rank % 2 else -1)
                paper_callouts[k] = replace(note, anchor=(note.anchor[0], note.anchor[1] + offset))

    def relayout(costs: Mapping[str, Mapping[AnnotationSide, float]] | None) -> tuple[SanitaryPaperCalloutPlacement, ...]:
        return layout_sanitary_paper_callouts(
            paper_callouts,
            viewport_bounds=view_bounds,
            rail_gutter_mm=policy.annotation_rail_gutter_mm,
            vertical_rail_width_mm=policy.annotation_rail_width_mm,
            # RCP notes own their bands; power labels have separate reservations.
            top_annotation_band_height_mm=policy.top_annotation_band_height_mm if four_sided_power else 0.0,
            bottom_annotation_band_height_mm=policy.bottom_annotation_band_height_mm if four_sided_power else 0.0,
            # The canonical measured envelope preserves the two-line clearance.
            label_height_mm=3.5, label_step_mm=None if measured_pitch else room_pitch,
            follow_anchor_y=four_sided_power or bool(callouts) and all(isinstance(row, _ArchitecturalRoomPaperCallout) for row in callouts),
            measured_label_widths_mm=measured_widths,
            measured_label_vertical_bounds_mm=measured_vertical_bounds,
            allow_horizontal_reflow=four_sided_power,
            # Reserve selected landing ink, not all unused alternatives.
            horizontal_label_gap_mm=8.0 if four_sided_power else 2.0,
            prioritize_nearest_boundary=four_sided_power,
            side_travel_costs_mm=costs,
            staircase_step_mm=0.5 if four_sided_power or sheet.rcp_annotation_mode == "linked_overview" else 0.0,
            vertical_bank_bounds_mm=local_banks,
            fixed_text_bounds_mm=tuple(occupied_label_text) if four_sided_power or architecture_plan else (),
            bottom_text_offset_mm=max(policy.bottom_legend_reserved_height_mm-15.0, 0.0) if four_sided_power else 0.0,
        )
    placements = _context.prepared_placements if _context is not None else None
    if placements is None:
        placements = relayout(side_travel_costs)
    if _context is not None:
        _context.prepared_placements = None
        _context.placements = placements
        _context.relayout = relayout
    style = _rcp_text_style(layout.doc)
    # Model text is clipped by the viewport and cannot occupy an outside bank.
    occupied = list(occupied_label_text)
    pending_leaders = []
    alternative_landings: dict[str, tuple[tuple[tuple[float, float], tuple[float, float]], ...]] = {}
    side_opposite_landings: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {}
    for placement in placements:
        # The same measured two-line envelope was reserved before routing.
        placement = replace(placement, secondary_position=(
            placement.secondary_position[0],
            placement.primary_position[1] - secondary_pitches[placement.callout.source_id],
        ))
        source = sources[placement.callout.source_id]
        is_device = isinstance(source, _RcpDevicePaperCallout)
        compact = isinstance(source, _RcpDevicePaperCallout) and source.compact_reference
        is_architecture = isinstance(source, _ArchitecturalRoomPaperCallout)
        annotation_layer = "A-ANNO" if is_architecture else "E-TEXT"
        _ensure_project_layer(layout.doc, annotation_layer, annotation_layer)
        secondary = (source.reference if isinstance(source, _RcpDevicePaperCallout) else
                     source.area if isinstance(source, _ArchitecturalRoomPaperCallout) else source.ceiling)
        tags = [
            (code, value) for code, value in source.source_tags
            if not str(value).startswith(("coordinate_frame=", "room_label_field=", "room_label_value="))
        ]
        tags.extend(xdata_strings(
            "ARCH_ROOM_CALLOUT" if is_architecture else
            "POWER_DEVICE_CALLOUT" if isinstance(source, _PowerDevicePaperCallout) else
            "RCP_DEVICE_CALLOUT" if is_device else "RCP_ROOM_CALLOUT",
            f"cad_sheet_id={sheet.sheet_id}",
            "coordinate_frame=PAPER_SPACE", f"callout_side={placement.side}",
            f"source_anchor_x_mm={source.anchor[0]:.3f}",
            f"source_anchor_y_mm={source.anchor[1]:.3f}",
        ))
        source_text_bounds = []
        for value, position, height, field in (
            (source.name, placement.primary_position, 3.0 if is_device else 3.5, "reference" if compact else "name"),
            (secondary, placement.secondary_position, 2.5,
             "detail" if compact else "reference" if is_device else "area" if is_architecture else "ceiling"),
        ):
            if compact and field == "detail":
                continue
            label = layout.add_text(value, dxfattribs={
                "layer": annotation_layer, "style": style, "height": height,
            })
            label.set_placement(Vec2(*position), align=(
                TextEntityAlignment.RIGHT if placement.side == "left" else
                TextEntityAlignment.CENTER if placement.side in {"top", "bottom"} else TextEntityAlignment.LEFT
            ))
            label.set_xdata(APPID_SCAFFOLD, [*tags, (1000, f"{'device' if is_device else 'room'}_label_field={field}")])
            bounds = _entity_bounds((label,))
            rail = (
                view_bounds[0] - policy.annotation_rail_width_mm, view_bounds[1],
                (local_banks[0] if local_banks else view_bounds[0]) - 1.0, view_bounds[3],
            ) if placement.side == "left" else (
                (local_banks[1] if local_banks else view_bounds[2]) + 1.0, view_bounds[1],
                view_bounds[2] + policy.annotation_rail_width_mm, view_bounds[3],
            ) if placement.side == "right" else (
                view_bounds[0] + 1.0, view_bounds[3] + 1.0,
                view_bounds[2] - 1.0, view_bounds[3] + policy.top_annotation_band_height_mm - 1.0,
            ) if placement.side == "top" else (
                view_bounds[0] + 1.0, view_bounds[1] - policy.bottom_annotation_band_height_mm + 1.0,
                view_bounds[2] - 1.0, view_bounds[1] - 1.0,
            )
            if not _bounds_within(bounds, rail) or any(
                _bounds_overlap(bounds, other) for other in occupied
            ):
                raise ValueError(f"{sheet.sheet_id} source {placement.callout.source_id} needs a readable label continuation")
            occupied.append(bounds)
            source_text_bounds.append(_entity_bounds((label,), fast=False) if device_plan else bounds)
        if placement.side in {"top", "bottom"}:
            # Approach the measured left edge of this two-line glyph block;
            # retain a separate horizontal landing instead of a shared trunk.
            left_bounds = min(source_text_bounds, key=lambda box: box[0])
            right_bounds = max(source_text_bounds, key=lambda box: box[2])
            landing = (left_bounds[0] - 1.5, (left_bounds[1] + left_bounds[3]) / 2.0)
            placement = replace(placement, leader_points=(placement.leader_points[0], landing))
            if device_plan:
                # Let the joint route choose the other measured glyph edge.
                # A compulsory west-to-east landing can fence a source on the
                # right; text, source coordinates and plotted heights stay put.
                opposite = (right_bounds[2] + 1.5, (right_bounds[1]+right_bounds[3])/2)
                alternative_landings[placement.callout.source_id] = (
                    ((opposite[0] + 4.0, opposite[1]), opposite),
                )
        elif four_sided_power and is_device:
            # A compact label has no second baseline; both variants must land
            # beside measured reference glyphs, not the old two-line template.
            reference_bounds = source_text_bounds[-1]
            landing = ((reference_bounds[2]+1.5 if placement.side == "left" else reference_bounds[0]-1.5),
                       (reference_bounds[1]+reference_bounds[3])/2)
            placement = replace(placement, leader_points=(placement.leader_points[0], landing))
        if placement.side in {"left", "right"} and (
            sheet.model_kind == "lighting_rcp" or (four_sided_power and is_device)
        ):
            outer = min(source_text_bounds, key=lambda box: box[0]) if placement.side == "left" else max(
                source_text_bounds, key=lambda box: box[2])
            direction = -1.0 if placement.side == "left" else 1.0
            outer_x = outer[0] if direction < 0.0 else outer[2]
            y = (outer[1] + outer[3]) / 2.0
            side_opposite_landings[placement.callout.source_id] = (
                (outer_x + direction * 5.5, y), (outer_x + direction * 1.5, y),
            )
        geometric_tags = [(code, value) for code, value in tags
                          if value not in {"RCP_LIGHT", "RCP_SWITCH", "DEVICE"}] if is_device else tags
        pending_leaders.append((placement, geometric_tags, annotation_layer))

    if device_plan:
        # Route fixed device targets in rail order before flexible room-edge
        # targets; UUID ordering can fence in a later device with earlier lines.
        pending_leaders.sort(key=lambda row: (
            not isinstance(sources[row[0].callout.source_id], _RcpDevicePaperCallout),
            row[0].side,
            row[0].callout.anchor[0] if row[0].side in {"top", "bottom"} else -row[0].callout.anchor[1],
            row[0].callout.anchor[1] if row[0].side in {"top", "bottom"} else row[0].callout.anchor[0],
            row[0].callout.display_name, row[0].callout.display_id,
        ))

    model_text_bounds = fixed_ink.text
    architecture_obstacles = fixed_ink.architecture
    rcp_symbol_bounds = fixed_ink.symbol_bounds
    rcp_symbol_circles = fixed_ink.symbol_circles
    rcp_internal_leader_bounds = fixed_ink.internal_leaders
    # Use the same tight glyph outline for the landing and routing clearance.
    paper_labels = [(entity, _entity_bounds((entity,), fast=not device_plan)) for entity in layout
                    if entity.dxftype() in {"TEXT", "MTEXT"}]
    rcp_landing_bounds = {
        placement.callout.source_id: (
            min(placement.leader_points[-1][0], placement.leader_points[-1][0]
                + (4.0 if placement.side == "left" else -4.0)),
            placement.leader_points[-1][1],
            max(placement.leader_points[-1][0], placement.leader_points[-1][0]
                + (4.0 if placement.side == "left" else -4.0)),
            placement.leader_points[-1][1],
        ) for placement, _, _ in pending_leaders
        if not (four_sided_power and placement.side in {"top", "bottom"})
    } if device_plan else {}
    routed_leader_bounds: list[tuple[float, float, float, float]] = []
    joint_requests: list[AnnotationRouteRequest] = []
    planned_points: dict[str, tuple[tuple[float, float], ...]] = {}
    for index, (placement, geometric_tags, annotation_layer) in enumerate(pending_leaders):
        source_id = placement.callout.source_id
        obstacles = [*model_text_bounds, *(bounds for entity, bounds in paper_labels
                     if sheet.model_kind == "power_plan"
                     or source_id not in {_xdata_value(entity, "room_id"), _xdata_value(entity, "device_id")})]
        source = sources[source_id]
        if isinstance(source, _ArchitecturalRoomPaperCallout):
            obstacles.extend((*routed_leader_bounds, *architecture_obstacles))
        elif device_plan:
            # Room leaders must clear the projected leaves and swing arcs
            # as well as the symbols and landings reserved below.
            if isinstance(source, _RcpRoomPaperCallout):
                obstacles.extend(architecture_obstacles)
            # Reserve every other target before routing, including targets
            # and horizontal landings whose leaders have not been routed.
            obstacles.extend((*routed_leader_bounds, *rcp_internal_leader_bounds,
                              *(bounds for key, bounds in rcp_symbol_bounds.items() if key != source_id),
                              *(bounds for key, bounds in rcp_landing_bounds.items() if key != source_id)))
        anchors = ([_paper_space_point(viewport, point) for point in source.anchor_candidates]
                   if isinstance(source, (_ArchitecturalRoomPaperCallout, _RcpRoomPaperCallout))
                   and source.anchor_candidates else list(device_paper_anchors.get(source_id, (placement.leader_points[0],))))
        landing = placement.leader_points[-1]
        landing_start = (landing[0] + (4.0 if placement.side == "left" else -4.0), landing[1])
        if source_id in side_opposite_landings and (
            # A long label can fill its rail and leave no room for a landing on the outside.
            all(rcp_routing_bounds[0] <= x <= rcp_routing_bounds[2] and rcp_routing_bounds[1] <= y <= rcp_routing_bounds[3]
                for x, y in side_opposite_landings[source_id])
            if sheet.model_kind == "lighting_rcp"
            else not _FixedInkIndex(obstacles, 1.0).clear((landing_start, landing))
        ):
            # Approach the outside glyph edge when fixed ink or corridor approach fences the plan-side landing.
            alternative_landings[source_id] = (side_opposite_landings[source_id],)
        corridor_x = (view_bounds[0] - .75 - index * .2 if placement.side == "left"
                      else view_bounds[2] + .75 + index * .2)
        if four_sided_power and placement.side in {"left", "right"}:
            # A hint must approach the active landing start from the plan side.
            # An outside corridor would retrace the reserved four-mm landing.
            corridor_x = (max(corridor_x, landing_start[0]) if placement.side == "left"
                          else min(corridor_x, landing_start[0]))
        # Same rectangle-only prefilter; source rings stay with the joint gate.
        candidate_ink = _FixedInkIndex(obstacles, 1.0)
        candidates: list[tuple[float, Route]] = []
        own_circle = device_outline_circles.get(source_id)
        source_outline = (CircularAnnotationSource(own_circle.center, own_circle.radius)
                          if own_circle is not None else None)
        for anchor in anchors:
            if four_sided_power:
                for measured_start, measured_landing in ((landing_start, landing), *alternative_landings.get(source_id, ())):
                    for hint in horizontal_landing_route_hints(anchor, measured_start, measured_landing,
                        bounds=routing_bounds, obstacles=obstacles,
                        circular_obstacles=tuple(circle for key, circle in rcp_symbol_circles.items() if key != source_id),
                        source_outline=source_outline,
                        search_budget=search_budget, source_id=source_id):
                        if not any(path == hint for _, path in candidates):
                            candidates.append((sum(math.dist(a, b) for a, b in zip(hint, hint[1:])), hint))
            if placement.side in {"top", "bottom"}:
                start = (landing[0] - 4.0, landing[1])
                points: Route = (anchor, (anchor[0], landing[1]), start, landing)
                segments = [(a, b) for a, b in zip(points, points[1:]) if math.dist(a, b) > .01]
                if candidate_ink.clear(points):
                    candidates.append((sum(math.dist(a, b) for a, b in segments), points))
                continue
            ys = {anchor[1], *(edge + delta for bounds in obstacles
                               for edge in (bounds[1], bounds[3]) for delta in (-1.5, 1.5))}
            for y in sorted(ys, key=lambda value: (abs(value - anchor[1]), value)):
                if not view_bounds[1] + 1.0 <= y <= view_bounds[3] - 1.0:
                    continue
                points = (anchor, (anchor[0], y), (corridor_x, y),
                          (corridor_x, landing[1]), landing)
                if four_sided_power:
                    points = (*points[:-1], landing_start, landing)
                    points = tuple(point for point_index, point in enumerate(points)
                                   if not point_index or point != points[point_index - 1])
                if device_plan and abs(corridor_x - landing[0]) < 4.0:
                    continue
                segments = [(a, b) for a, b in zip(points, points[1:], strict=False) if math.dist(a, b) > .01]
                if not candidate_ink.clear(points):
                    continue
                candidates.append((sum(math.dist(a, b) for a, b in segments), points))
        if device_plan or architecture_plan:
            joint_requests.append(AnnotationRouteRequest(
                source_id=source_id, anchors=tuple(anchors), landing=landing,
                landing_start=landing_start,
                obstacles=tuple(obstacles),
                preferred_routes=tuple(points for _, points in candidates),
                circular_obstacles=tuple(circle for key, circle in rcp_symbol_circles.items() if key != source_id),
                alternative_landings=alternative_landings.get(source_id, ()),
                source_outline=source_outline,
                parallel_obstacles=fixed_ink.room_edges if isinstance(source, _RcpRoomPaperCallout) else (),
            ))
            continue
        if not candidates and (isinstance(source, _ArchitecturalRoomPaperCallout)
                               or sheet.model_kind == "lighting_rcp"):
            route_target = ((landing[0] + (4.0 if placement.side == "left" else -4.0), landing[1])
                            if sheet.model_kind == "lighting_rcp" else landing)
            routed = route_orthogonal_annotation(
                anchors, route_target, obstacles=obstacles,
                bounds=(view_bounds[0] - policy.annotation_rail_gutter_mm + 1.5,
                        view_bounds[1] + 1.,
                        view_bounds[2] + policy.annotation_rail_gutter_mm - 1.5,
                        view_bounds[3] - 1.),
            )
            if sheet.model_kind == "lighting_rcp":
                if routed is not None and not any(
                    _segment_bbox_intersects((route_target, landing), bounds, clearance=1.0)
                    for bounds in obstacles
                ):
                    routed = (*routed, landing)
                    candidates.append((sum(math.dist(a, b) for a, b in zip(routed, routed[1:])), routed))
                routed = None
            terminal = (landing[0] + (-1. if placement.side == "left" else 1.), landing[1])
            if routed is not None and not any(
                _segment_bbox_intersects((landing, terminal), bounds, clearance=1.0)
                for bounds in obstacles
            ):
                # Preserve a separate horizontal landing at the label even
                # when the obstacle detour approaches the rail vertically.
                if len(routed) >= 2 and routed[-2][0] == landing[0]:
                    routed = (*routed, terminal)
                candidates.append((sum(math.dist(a, b) for a, b in zip(routed, routed[1:])), routed))
        if not candidates:
            raise ValueError(f"CAD_TEXT_LAYOUT_OVERFLOW: {sheet.sheet_id} source {source_id} has no clear leader path")
        points = min(candidates, key=lambda row: row[0])[1]
        planned_points[source_id] = points
        routed_leader_bounds.extend((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                                    for a, b in zip(points, points[1:], strict=False) if math.dist(a, b) > .01)

    if joint_requests:
        plotted_parallel_spacing = 0.5
        if joint_plan:
            weights = []
            for _, _, layer in pending_leaders:
                weight = layout.doc.layers.get(layer).dxf.lineweight
                if weight in {-1, -3}:
                    weight = layout.doc.header.get("$LWDEFAULT", 25)
                if weight < 0:
                    raise ValueError(f"{sheet.sheet_id}: unresolved plotted leader lineweight on {layer}")
                weights.append(weight / 100.0)
            # Same band, actual plotted width: preserve 0.3mm clear ink even
            # if a configured layer is heavier than the usual 0.13mm.
            plotted_parallel_spacing = max(0.5, 0.3 + max(weights, default=0.0))
        try:
            joint_options: _JointPlanOptions = {}
            if device_plan and policy.allow_annotation_crossings:
                joint_options["leader_trunk_tolerance_mm"] = plotted_parallel_spacing
            if _context is not None:
                joint_options["max_plan_attempts"] = _context.max_plan_attempts
            planned_points.update(route_orthogonal_annotations(joint_requests, bounds=routing_bounds if four_sided_power else rcp_routing_bounds if sheet.model_kind == "lighting_rcp" else (
                view_bounds[0] - policy.annotation_rail_gutter_mm + 1.5,
                view_bounds[1] - policy.bottom_annotation_band_height_mm + 1. if four_sided_power else view_bounds[1] + 1.,
                view_bounds[2] + policy.annotation_rail_gutter_mm - 1.5,
                view_bounds[3] + policy.top_annotation_band_height_mm - 1. if four_sided_power else view_bounds[3] - 1.,
            ), repair_future_conflicts=four_sided_power, search_budget=search_budget,
                allow_leader_crossings=device_plan and policy.allow_annotation_crossings,
                leader_clearance_mm=room_gap if architecture_plan else None,
            # Routing is already in physical paper coordinates, not model mm.
            **joint_options))
        except AnnotationJointPlanningExceeded as error:
            if _context is not None:
                raise
            raise ValueError(f"{sheet.sheet_id}: {error}") from error
        except ValueError as error:
            raise ValueError(f"{sheet.sheet_id}: {error}") from error
    for placement, geometric_tags, annotation_layer in pending_leaders:
        source_id = placement.callout.source_id
        source = sources[source_id]
        anchors = ([_paper_space_point(viewport, point) for point in source.anchor_candidates]
                   if isinstance(source, (_ArchitecturalRoomPaperCallout, _RcpRoomPaperCallout))
                   and source.anchor_candidates else [placement.leader_points[0]])
        points = planned_points[source_id]
        anchor = points[0]
        circle = device_outline_circles.get(source_id)
        if circle is not None and math.dist(anchor, circle.center) > 1e-7:
            tolerance = float(viewport.dxf.height) / float(viewport.dxf.view_height)
            for a, b in zip(points, points[1:]):
                dx, dy = b[0]-a[0], b[1]-a[1]
                length_sq = dx*dx + dy*dy
                fraction = min(1., max(0., ((circle.center[0]-a[0])*dx + (circle.center[1]-a[1])*dy)/length_sq)) if length_sq else 0.
                if math.dist(circle.center, (a[0]+fraction*dx, a[1]+fraction*dy)) < circle.radius-tolerance:
                    raise ValueError(f"{sheet.sheet_id} source {source_id}: leader crosses its source outline")
        if isinstance(source, (_ArchitecturalRoomPaperCallout, _RcpRoomPaperCallout)) and source.anchor_candidates:
            actual_source_anchor = source.anchor_candidates[anchors.index(anchor)]
            geometric_tags = [(code, value) for code, value in geometric_tags
                              if not str(value).startswith(("source_anchor_x_mm=", "source_anchor_y_mm="))]
            geometric_tags.extend(xdata_strings(f"source_anchor_x_mm={actual_source_anchor[0]:.3f}",
                                                f"source_anchor_y_mm={actual_source_anchor[1]:.3f}"))
            for entity, _ in paper_labels:
                if _xdata_value(entity, "room_id") == source_id:
                    _set_xdata_property(entity, "source_anchor_x_mm", f"{actual_source_anchor[0]:.3f}")
                    _set_xdata_property(entity, "source_anchor_y_mm", f"{actual_source_anchor[1]:.3f}")
        leader = layout.add_lwpolyline(points, dxfattribs={"layer": annotation_layer})
        leader.set_xdata(APPID_SCAFFOLD, geometric_tags)
        dot = layout.add_circle(anchor, radius=.55, dxfattribs={"layer": annotation_layer})
        dot.set_xdata(APPID_SCAFFOLD, [*geometric_tags, (1000, "callout_endpoint=dot")])


def _move_north_markers_to_paper(
    entities: Sequence[Any], modelspace: Any, layout: Any, viewport: Any,
) -> None:
    """Keep each sheet's orientation annotation out of other model views."""

    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    north = []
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
        north.append(projected)
        modelspace.delete_entity(entity)
    if north:
        _fit_paper_north_to_plotted_text(north, layout, viewport)
        _group_paper_north(north, layout)


def _group_paper_north(north: Sequence[Any], layout: Any) -> None:
    """Deliver the packed marker as one symbol. Each part keeps its role for the direction check."""
    stem = next(entity for entity in north if _xdata_value(entity, "north_component") == "stem")
    shapes: list[tuple[Any, ...]] = []
    for entity in north:
        role = {"north_component": _xdata_value(entity, "north_component")}
        if entity.dxftype() == "LINE":
            shapes.append(("line", entity.dxf.start, entity.dxf.end, role))
        else:
            shapes.append(("text", entity.dxf.text, entity.get_placement()[1], entity.dxf.height,
                           entity.dxf.style, role))
    place_symbol(
        layout, "SC_A_WCS_NORTH", shapes, (stem.dxf.start.x, stem.dxf.start.y), layer="X-NORT", sized=True,
        xdata=[(tag.code, tag.value) for tag in stem.get_xdata(APPID_SCAFFOLD)
               if not str(tag.value).startswith("north_component=")],
    )
    for entity in north:
        layout.delete_entity(entity)


def _fit_paper_north_to_plotted_text(
    north: Sequence[Any], layout: Any, viewport: Any,
) -> None:
    """Pack the rigid marker clear of visible glyphs and schematic targets."""
    cx, cy = viewport.dxf.center.x, viewport.dxf.center.y
    clip = (cx-viewport.dxf.width/2, cy-viewport.dxf.height/2,
            cx+viewport.dxf.width/2, cy+viewport.dxf.height/2)
    matrix = viewport.get_transformation_matrix()
    occupied = []
    for entity in layout.doc.modelspace():
        if "WCS_NORTH" in _xdata_values(entity) or entity.dxf.get("invisible", 0):
            continue
        layer = layout.doc.layers.get(entity.dxf.layer)
        if (layer.is_off() or layer.is_frozen() or not layer.dxf.plot
                or str(entity.dxf.layer).casefold() in {str(n).casefold() for n in viewport.frozen_layers}):
            continue
        if (entity.dxftype() in {"CIRCLE", "INSERT"}
                and set(_xdata_values(entity)) & {"DEVICE", "RCP_LIGHT", "RCP_SWITCH", "SANITARY_FIXTURE"}):
            projected_target = entity.copy()
            projected_target.transform(matrix)
            bounds = _entity_bounds((projected_target,))
            if _bounds_overlap(bounds, clip):
                occupied.append((max(bounds[0], clip[0]), max(bounds[1], clip[1]),
                                 min(bounds[2], clip[2]), min(bounds[3], clip[3])))
        for text in _paper_annotation_text((entity,)):
            projected = text.copy()
            projected.transform(matrix)
            bounds = _entity_bounds((projected,))
            if _bounds_overlap(bounds, clip):
                occupied.append((max(bounds[0], clip[0]), max(bounds[1], clip[1]),
                                 min(bounds[2], clip[2]), min(bounds[3], clip[3])))
    occupied.extend(_entity_bounds((text,)) for text in _paper_annotation_text(layout)
                    if "WCS_NORTH" not in _xdata_values(text))
    group = _entity_bounds(north)
    gap = 1.0  # Paper millimetres; no glyph-size or source-geometry change.
    low_x, high_x = clip[0]+gap-group[0], clip[2]-gap-group[2]
    low_y, high_y = clip[1]+gap-group[1], clip[3]-gap-group[3]

    def clear(dx: float, dy: float) -> bool:
        moved = (group[0]+dx, group[1]+dy, group[2]+dx, group[3]+dy)
        return not any(_bounds_overlap(moved, (b[0]-gap, b[1]-gap, b[2]+gap, b[3]+gap)) for b in occupied)

    # Preserve an already clear position. Only a colliding group needs packing.
    if clear(0., 0.):
        return
    if low_x > high_x or low_y > high_y:
        raise ValueError(f"{layout.name}: CAD_NORTH_ANNOTATION_NO_CAPACITY")
    epsilon = 1e-7
    xs = {low_x, high_x, max(low_x, min(high_x, 0.))}
    for bounds in occupied:
        xs.update(max(low_x, min(high_x, x)) for x in
                  (bounds[0]-gap-group[2]-epsilon, bounds[2]+gap-group[0]+epsilon))
    candidates = []
    # Sweep finite obstacle boundaries, merging forbidden Y intervals. This is
    # deterministic rectangle packing, not another routing/search budget.
    for dx in sorted(xs):
        excluded = sorted((max(low_y, b[1]-gap-group[3]), min(high_y, b[3]+gap-group[1]))
                          for b in occupied
                          if group[2]+dx >= b[0]-gap and group[0]+dx <= b[2]+gap
                          and b[3]+gap-group[1] >= low_y and b[1]-gap-group[3] <= high_y)
        cursor = low_y
        intervals = []
        for start, end in excluded:
            if start > cursor:
                intervals.append((cursor, start-epsilon))
            cursor = max(cursor, end+epsilon)
        if cursor <= high_y:
            intervals.append((cursor, high_y))
        for start, end in intervals:
            if start <= end:
                dy = max(start, min(end, 0.))
                if clear(dx, dy):
                    candidates.append((dx*dx+dy*dy, abs(dy), abs(dx), dy, dx))
    if not candidates:
        raise ValueError(f"{layout.name}: CAD_NORTH_ANNOTATION_NO_CAPACITY")
    _, _, _, dy, dx = min(candidates)
    for entity in north:
        entity.translate(dx, dy, 0.)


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
    font_name = layout.doc.styles.get("Standard").dxf.font
    name_metrics = fonts.make_font(font_name, 3.0).measurements
    reference_metrics = fonts.make_font(font_name, 2.5).measurements
    # The reference line is moved after measurement to preserve its internal
    # gap; reserve that complete plotted block before placing adjacent rows.
    measured_pitch = (name_metrics.cap_height + name_metrics.descender_height
                      + reference_metrics.cap_height + reference_metrics.descender_height
                      + 0.5 + 2.0 + 0.1)
    placements = layout_sanitary_paper_callouts(
        source_callouts,
        viewport_bounds=(viewport_left, viewport_bottom, viewport_right, viewport_top),
        rail_gutter_mm=rail_gutter,
        vertical_rail_width_mm=float(
            getattr(sheet.viewport_policy, "annotation_rail_width_mm", 0.0)
        ),
        top_annotation_band_height_mm=top_annotation_band_height,
        bottom_annotation_band_height_mm=annotation_band_height,
        label_step_mm=max(9.5, measured_pitch),
        measured_label_widths_mm={
            row.source_id: max(
                fonts.make_font(font_name, 3.0).text_width(row.display_name),
                fonts.make_font(font_name, 2.5).text_width(row.display_id),
            ) + 2.0
            for row in source_callouts
        },
        allow_horizontal_reflow=True,
    )

    alignment_by_name = {
        "left": TextEntityAlignment.LEFT,
        "right": TextEntityAlignment.RIGHT,
        "center": TextEntityAlignment.CENTER,
    }
    pending_sanitary_leaders = []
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
        label_bounds: list[Bounds] = []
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
            measured = _entity_bounds((label,))
            if role == "reference" and label_bounds:
                dy = label_bounds[0][1] - .5 - measured[3]
                if dy < 0.:
                    label.transform(Matrix44.translate(0., dy, 0.))
                    measured = _entity_bounds((label,))
            label_bounds.append(measured)
        box = (min(b[0] for b in label_bounds), min(b[1] for b in label_bounds),
               max(b[2] for b in label_bounds), max(b[3] for b in label_bounds))
        # Keep readable names fixed; end beside their measured glyph block,
        # rather than running a vertical leader into its own reference baseline.
        landing = ({"left": (box[2]+1.5, (box[1]+box[3])/2),
                    "right": (box[0]-1.5, (box[1]+box[3])/2),
                    "top": ((box[0]+box[2])/2, box[1]-1.5),
                    "bottom": ((box[0]+box[2])/2, box[3]+1.5)})[placement.side]
        pending_sanitary_leaders.append((placement, leader, landing))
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


    if pending_sanitary_leaders:
        sanitary_policy = _required_viewport_policy(sheet)
        ink = _collect_callout_routing_ink(layout, sheet, viewport)
        routing_bounds = (viewport_left-float(sanitary_policy.annotation_rail_width_mm)+1.,
                          viewport_bottom-annotation_band_height+1.,
                          viewport_right+float(sanitary_policy.annotation_rail_width_mm)-1.,
                          viewport_top+top_annotation_band_height-1.)
        search_budget = AnnotationSearchBudget()
        requests = []
        for placement, _, landing in pending_sanitary_leaders:
            anchor = placement.leader_points[0]
            requests.append(sanitary_leader_request(placement.callout.source_id, anchor, landing,
                side=placement.side, bounds=routing_bounds, obstacles=ink.text, search_budget=search_budget))
        weight = layout.doc.layers.get("P-ANNO").dxf.lineweight
        if weight in {-1, -3}:
            weight = layout.doc.header.get("$LWDEFAULT", 25)
        if weight < 0:
            raise ValueError(f"{sheet.sheet_id}: unresolved sanitary leader lineweight")
        routes = route_orthogonal_annotations(requests,
            bounds=routing_bounds,
            repair_future_conflicts=True, search_budget=search_budget,
            allow_leader_crossings=bool(sanitary_policy.allow_annotation_crossings),
            leader_trunk_tolerance_mm=max(.5, .3+weight/100.))
        for placement, leader, _ in pending_sanitary_leaders:
            leader.set_points(routes[placement.callout.source_id], format="xy")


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


def _upright_measurement_rotation(model_angle: float, viewport_twist: float = 0.) -> float:
    paper_angle = (model_angle + viewport_twist) % 360.
    if any(math.isclose(paper_angle, vertical, rel_tol=0., abs_tol=1e-9) for vertical in (90., 270.)):
        # Read vertical dimensions from bottom to top even after a WCS transform.
        return (90. - viewport_twist) % 360.
    return (model_angle + (180. if 90. < paper_angle < 270. else 0.)) % 360.


def _fit_site_dimension_text(entities: Sequence[Any], parcel_center: Vec2) -> None:
    """Align lot measurements to their projected strokes and clear site markers."""
    labels = []
    measures = []
    circles = []
    for entity in entities:
        markers = _xdata_values(entity)
        if entity.dxftype() == "CIRCLE" and {"SITE_ACCESS", "SITE_UTILITY"}.intersection(markers):
            circles.append((Vec2(entity.dxf.center), float(entity.dxf.radius)))
        elif "SITE_DIMENSION" in markers:
            if entity.dxftype() == "TEXT":
                labels.append(entity)
            elif entity.dxftype() == "LINE":
                start, end = Vec2(entity.dxf.start), Vec2(entity.dxf.end)
                length = start.distance(end)
                spans = [_xdata_value(entity, key) for key in ("width_mm", "depth_mm")]
                if length > 0. and any(value and math.isclose(length, float(value), abs_tol=1e-6)
                                      for value in spans):
                    measures.append((start.lerp(end), (end-start).normalize()))
    if not measures:
        return

    for label in labels:
        anchor = Vec2(label.dxf.get("align_point", label.dxf.insert))
        center, direction = min(measures, key=lambda measure: measure[0].distance(anchor))
        normal = direction.orthogonal()
        outward = -normal if normal.dot(parcel_center-center) > 0. else normal
        label.dxf.rotation = _upright_measurement_rotation(math.degrees(direction.angle))
        label.set_placement(center, align=TextEntityAlignment.CENTER)
        extent = bbox.extents((label,), fast=False)
        if not extent.has_data:
            raise ValueError("Site dimension requires measurable text")
        corners = [Vec2(x, y)-center for x in (extent.extmin.x, extent.extmax.x)
                   for y in (extent.extmin.y, extent.extmax.y)]
        nearest_ink = min(outward.dot(corner) for corner in corners)
        half_span = max(abs(direction.dot(corner)) for corner in corners)
        obstacle = max((outward.dot(point-center)+radius for point, radius in circles
                        if abs(direction.dot(point-center)) <= half_span+radius), default=0.)
        offset = max(0., obstacle) + float(label.dxf.height)/2 - nearest_ink
        label.set_placement(center + outward*offset, align=TextEntityAlignment.CENTER)


def _reflow_site_annotations(
    entities: Sequence[Any], *, preserve_frozen_dimensions: bool = False, floor_sheet: bool = False,
) -> None:
    boundaries = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LWPOLYLINE"
        and "SITE_BOUNDARY" in _xdata_values(entity)
    ]
    if not boundaries:
        return
    left, bottom, right, top = _union_bounds(boundaries)
    mid_y = (bottom + top) / 2.0

    # Detect actual rotated frontage/access side (e.g. North-facing house rotated
    # 180 deg to WCS North-up places the road edge & access circle at the TOP).
    access_circles = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "CIRCLE" and "SITE_ACCESS" in _xdata_values(entity)
    ]
    road_lines = [
        _entity_bounds((entity,))
        for entity in entities
        if entity.dxftype() == "LINE" and "ROAD_FRONTAGE" in _xdata_values(entity)
    ]
    frontage_y_samples = [
        (b[1] + b[3]) / 2.0 for b in (access_circles or road_lines)
    ]
    road_at_top = bool(frontage_y_samples) and (
        sum(frontage_y_samples) / len(frontage_y_samples) > mid_y
    )

    if preserve_frozen_dimensions:
        # Replay the pre-V2 frontage dimension lane recorded with frozen Runs.
        if access_circles:
            for entity in entities:
                if "SITE_DIMENSION" not in _xdata_values(entity):
                    continue
                bounds = _entity_bounds((entity,))
                if road_at_top and bounds[1] > mid_y and bounds[3] < top + 900.0:
                    entity.translate(0.0, 480.0, 0.0)
                elif not road_at_top and bounds[3] < mid_y and bounds[1] > bottom - 900.0:
                    entity.translate(0.0, -480.0, 0.0)
    else:
        _fit_site_dimension_text(entities, Vec2((left+right)/2., mid_y))

    top_note_base = top + (1_500.0 if road_at_top else 1_000.0)
    marker_positions = {
        "SITE_BOUNDARY": (left, top_note_base),
        "SITE_NOTE": (left, top_note_base + 950.0),
        "SITE_FEATURES_NEEDS_DATA": (left, top_note_base + 1_900.0),
        "SITE_ACCESS": (
            (left + right) / 2.0,
            (top - 900.0) if road_at_top else (bottom + 1_000.0),
        ),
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
        road_y = (
            (top - 600.0 - index * 1_000.0)
            if road_at_top
            else (bottom + 1_000.0 + index * 1_000.0)
        )
        _set_text_position(
            entity,
            (left - 1_000.0, road_y),
            align=TextEntityAlignment.RIGHT,
        )

    # Service and setback labels use a deterministic external rail so they do
    # not compete with dimensions or each other after WCS rotation.
    service_markers = {"SITE_UTILITY", "SITE_DRAINAGE", "SITE_SETBACK"}
    if floor_sheet:
        service_markers.add("SITE_ACCESS")
    service_notes = [
        entity
        for entity in entities
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and set(_xdata_values(entity)) & service_markers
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
        and not _xdata_value(entity, "geometry_sha256")
    ]
    roof_notes.sort(key=lambda entity: "ROOF_AREA" in _xdata_values(entity))
    for index, entity in enumerate(roof_notes):
        _set_text_position(entity, (left + 500.0, top - 800.0 - index * 900.0))


_FROZEN_ROOF_NOTE_MARKERS = (
    "ROOF_NOTE", "ROOF_AREA", "ROOF_DRAINAGE_NEEDS_DATA",
    "ROOF_STRUCTURE_NEEDS_DATA", "ROOF_MATERIAL_NOTE", ROOF_COVERAGE_NOTE, "ROOF_CONNECTION_CHECK", OUTLET_CAPACITY_MARKER,
)


def _fit_frozen_roof_dimensions(
    entities: Sequence[Any], scale: float, twist_deg: int, *, preserve_frozen_dimensions: bool = False,
) -> None:
    """Reposition text after font/rotation changes without modifying dimension strokes."""
    planes: dict[tuple[str, str], Any] = {}
    dimensions: dict[tuple[str, str, str, str], list[Any]] = {}
    for entity in entities:
        tags = _xdata_values(entity)
        if not {"ROOF_PLANE", "ROOF_DIMENSION"}.intersection(tags):
            continue
        identity = _xdata_value(entity, "roof_plane_id")
        digest = _xdata_value(entity, "geometry_sha256")
        if not identity or not digest:
            continue
        if entity.dxftype() == "LWPOLYLINE" and "ROOF_PLANE" in tags:
            planes[identity, digest] = entity
        elif "ROOF_DIMENSION" in tags:
            for axis in ("width_mm", "depth_mm"):
                value = _xdata_value(entity, axis)
                if value is not None:
                    dimensions.setdefault((identity, digest, axis, value), []).append(entity)
                    break

    for (identity, digest, axis, value), rows in dimensions.items():
        plane = planes.get((identity, digest))
        if plane is None:
            raise ValueError(f"Frozen roof {identity} {axis} has no boundary anchor")
        labels = [row for row in rows if row.dxftype() == "TEXT"]
        strokes = [row for row in rows if row.dxftype() == "LINE"]
        axes = [row for row in strokes if math.isclose(row.dxf.start.distance(row.dxf.end), float(value),
                                                      rel_tol=1e-5, abs_tol=1e-6)]
        if len(labels) != 1 or not axes:
            raise ValueError(f"Frozen roof {identity} {axis} requires its numeric label and measurement")
        # The first source stroke spans the measure. Later strokes are ticks,
        # which can happen to have the same length on a very small model.
        main = axes[0]
        first, last = Vec2(main.dxf.start), Vec2(main.dxf.end)
        center = first.lerp(last)
        direction = (last-first).normalize()
        normal = direction.orthogonal()
        left, bottom, right, top = _entity_bounds((plane,))
        inside = Vec2((left+right)/2, (bottom+top)/2)
        outward = -normal if normal.dot(inside-center) > 0. else normal
        label = labels[0]
        angle = math.degrees(direction.angle)
        if preserve_frozen_dimensions:
            paper_angle = (angle + twist_deg) % 360.
            label.dxf.rotation = (angle + (180. if 90. < paper_angle < 270. else 0.)) % 360.
        else:
            label.dxf.rotation = _upright_measurement_rotation(angle, twist_deg)
        label.set_placement(center, align=TextEntityAlignment.CENTER)
        extent = bbox.extents((label,), fast=False)
        if not extent.has_data:
            raise ValueError(f"Frozen roof {identity} {axis} has no measurable text ink")
        nearest_ink = min(outward.dot(Vec2(x,y)-center) for x in (extent.extmin.x, extent.extmax.x)
                          for y in (extent.extmin.y, extent.extmax.y))
        outer_stroke = max(outward.dot(Vec2(point)-center)
                           for row in strokes for point in (row.dxf.start, row.dxf.end))
        label.set_placement(center + outward*(outer_stroke+1.25*scale-nearest_ink),
                            align=TextEntityAlignment.CENTER)


def _fit_frozen_roof_notes(
    entities: Sequence[Any], scale: float, paper_size_mm: tuple[float, float],
) -> None:
    """Reserve measured external note rows without changing frozen roof geometry."""
    markers = _FROZEN_ROOF_NOTE_MARKERS
    planes = [entity for entity in entities if entity.dxftype() == "LWPOLYLINE"
              and "ROOF_PLANE" in _xdata_values(entity) and _xdata_value(entity, "geometry_sha256")]
    note_cursor = min((_entity_bounds((plane,))[1] for plane in planes), default=0.) - 14.0*scale
    report_notes: list[MText] = []
    report_note_left_edges: list[float] = []
    for plane in planes:
        plane_id = _xdata_value(plane, "roof_plane_id")
        digest = _xdata_value(plane, "geometry_sha256")
        left, bottom, right, _top = _entity_bounds((plane,))
        # Leave the dimension band clear; rows use actual font/layout extents.
        top = note_cursor
        bottom_limit_mm = 55.0 if len(planes) == 1 else math.inf
        coverage_present = any(ROOF_COVERAGE_OUTLINE in _xdata_values(entity)
                               and _xdata_value(entity, "roof_plane_id") == plane_id for entity in entities)
        for marker in markers:
            notes = [entity for entity in entities if entity.dxftype() in {"TEXT", "MTEXT"}
                     and marker in _xdata_values(entity)
                     and _xdata_value(entity, "roof_plane_id") == plane_id
                     and _xdata_value(entity, "geometry_sha256") == digest]
            if marker in {OUTLET_CAPACITY_MARKER, "ROOF_DRAINAGE_NEEDS_DATA", "ROOF_CONNECTION_CHECK"}:
                if not notes:
                    continue
            if marker == ROOF_COVERAGE_NOTE and not coverage_present and not notes:
                continue  # Earlier roof models do not supply a storey coverage proposal.
            if marker == "ROOF_STRUCTURE_NEEDS_DATA" and _xdata_value(plane, "assessed_frame_sha256") and not notes:
                continue
            if len(notes) != 1:
                raise ValueError(f"Frozen roof {plane_id} requires one {marker} annotation")
            entity = notes[0]
            if isinstance(entity, MText):
                if marker == OUTLET_CAPACITY_MARKER:
                    report_notes.append(entity)
                    report_note_left_edges.append(left)
                    continue
                entity.dxf.char_height = 3.0 * scale
                # This is a note band, not the physical building width. Narrow
                # faces must not force extra wraps and shrink the whole plan.
                entity.dxf.width = 280.0 * scale
                entity.set_location((left, top), rotation=0.0)
            else:
                entity.dxf.height = 3.0 * scale
                entity.dxf.rotation = 0.0
                _set_text_position(entity, (left, top))
                extents = _entity_bounds((entity,))
                _set_text_position(entity, (left, top - (extents[3] - top)))
            bounds = _entity_bounds((entity,))
            if bounds[2] - bounds[0] > 280.0 * scale or bottom - bounds[1] > bottom_limit_mm * scale:
                if isinstance(entity, MText) and marker == "ROOF_CONNECTION_CHECK":
                    # Give a long connection report the same measured fit as
                    # hydraulic reports, without reducing note height.
                    report_notes.append(entity)
                    report_note_left_edges.append(left)
                    continue
                raise ValueError(f"Frozen roof {plane_id} notes need a continuation sheet")
            top = bounds[1] - scale
        note_cursor = top - 2.*scale

    if not report_notes:
        return
    if len(planes) == len(report_notes) == 2 and all(
        str(note.plain_text()).startswith("DRAFT RAIN ") for note in report_notes
    ):
        # A separate column per roof preserves the model scale and the full-size note ink.
        groups = [[row for marker in markers for row in entities
                   if row.dxftype() in {"MTEXT", "TEXT"} and marker in _xdata_values(row)
                   and _xdata_value(row, "roof_plane_id") == _xdata_value(plane, "roof_plane_id")]
                  for plane in planes]
        groups.sort(key=lambda group: -sum(len(row.plain_text()) for row in group))
        note_ids = {id(row) for group in groups for row in group}
        model = [row for row in entities if id(row) not in note_ids]
        x0, y0, x1, y1 = _entity_bounds(model, fast=False)
        usable_w, usable_h = (size * scale / CAD_VIEWPORT_FIT_PADDING for size in paper_size_mm)
        spare = usable_w - (x1 - x0) - 10 * scale
        if spare > 0:
            for share in (0.55, 0.50, 0.60):
                x = x1 + 4 * scale
                fits = True
                for group, width in zip(groups, (spare * share, spare * (1 - share)), strict=True):
                    cursor = y1
                    for row in group:
                        if row.dxftype() == "MTEXT":
                            row.dxf.char_height = 3.0 * scale
                            row.dxf.line_spacing_factor = 0.9
                            row.dxf.width = width
                        else:
                            row.dxf.height = 3.0 * scale
                        _set_text_position(row, (x, cursor))
                        left, bottom, right, upper = _entity_bounds((row,), fast=False)
                        _set_text_position(row, (2 * x - left, 2 * cursor - upper))
                        cursor -= upper - bottom + scale
                        fits = fits and right - left <= width + 1e-5 and y1 - cursor <= usable_h
                    x += width + 4 * scale
                if fits and y1 - y0 <= usable_h:
                    return
            # The caller refits at supported scales and checks the final measured extents.
            return
    cursor = top
    for note, plane_left in zip(report_notes, report_note_left_edges, strict=True):
        note.dxf.char_height = 3.0 * scale
        note.dxf.line_spacing_factor = 0.9
        note.dxf.width = 280.0 * scale
        note.set_location((plane_left, cursor), rotation=0.0)
        cursor = _entity_bounds((note,))[1] - scale

    paper_width, paper_height = (size * scale / CAD_VIEWPORT_FIT_PADDING for size in paper_size_mm)
    left, bottom, right, top = _entity_bounds(entities)
    prefer_side = (paper_size_mm[0] > 800 and len(planes) == len(report_notes) == 1
                   and str(report_notes[0].plain_text()).startswith("DRAFT RAIN "))
    if not prefer_side and right - left <= paper_width and top - bottom <= paper_height:
        return

    # Keep each plane's report intact and separate from the other model ink.
    report_ids = {id(note) for note in report_notes}
    left, bottom, right, top = _entity_bounds([entity for entity in entities if id(entity) not in report_ids])
    column_left = right + 3.0 * scale
    column_width = min(280.0 * scale, left + paper_width - column_left - scale)
    if column_width <= 0:
        return
    original_positions = [note.dxf.insert for note in report_notes]
    cursor = top
    for note in report_notes:
        note.dxf.width = column_width
        note.set_location((column_left, cursor), rotation=0.0)
        cursor = _entity_bounds((note,))[1] - scale
    side_left, side_bottom, side_right, side_top = _entity_bounds(report_notes)
    if (side_left < right or max(right, side_right) - left > paper_width
            or max(top, side_top) - min(bottom, side_bottom) > paper_height):
        for note, position in zip(report_notes, original_positions, strict=True):
            note.dxf.width = 280.0 * scale
            note.set_location(position, rotation=0.0)


def _rcp_overview_catalog(entities: Sequence[Any], sheet: CadSheetContract,
                          contract: CadDisciplineFileContract) -> dict[str, str]:
    if sheet.rcp_annotation_mode != "linked_overview":
        return {}
    details = [row for row in contract.sheets if row.sheet_id in sheet.rcp_detail_sheet_ids
               and row.floor_number == sheet.floor_number and row.rcp_annotation_mode == "full_detail"
               and (row.viewport_crop_mode == "source_rcp_room" and row.viewport_crop_source_id
                    or row.viewport_crop_mode is None and row.viewport_crop_source_id is None
                    and row.viewport_crop_bounds_mm is None and row.viewport_policy is not None
                    and row.viewport_policy.oversize_fallback == "full_floor_rcp_detail"
                    and row.scale == "1:50" and row.viewport_policy.preferred_scale == 50
                    and row.viewport_policy.allowed_scales == (50,))]
    if len(details) != len(sheet.rcp_detail_sheet_ids) or {row.sheet_id for row in details} != set(sheet.rcp_detail_sheet_ids):
        raise ValueError(f"{sheet.sheet_id}: incomplete RCP source details")
    targets = {}
    for symbol in entities:
        if symbol.dxftype() not in {"CIRCLE", "INSERT"} or not set(_xdata_values(symbol)) & {"RCP_LIGHT", "RCP_SWITCH"}:
            continue
        identity = _xdata_value(symbol, "device_id")
        candidates = [row.sheet_id for row in details if row.viewport_crop_mode is None
                      or row.viewport_crop_source_id == _xdata_value(symbol, "room_id")]
        if not identity or len(candidates) != 1 or identity in targets:
            raise ValueError(f"{sheet.sheet_id}/{identity}: missing/ambiguous RCP detail coverage")
        targets[identity] = candidates[0]
    return targets


def _draw_rcp_overview_legend(layout: Any, sheet: CadSheetContract, viewport: Any) -> None:
    if sheet.rcp_annotation_mode != "linked_overview":
        return
    policy = sheet.viewport_policy
    assert policy is not None
    style = _rcp_text_style(layout.doc)
    bottom = viewport.dxf.center.y-viewport.dxf.height/2-policy.bottom_annotation_band_height_mm
    values = [("L - Lighting fixture", "RCP_OVERVIEW_LEGEND", "legend_code=L", 0, 0),
              ("SW - Switch", "RCP_OVERVIEW_LEGEND", "legend_code=SW", 1, 0)]
    values.extend((f"Detail: {target} (1:50)", "RCP_OVERVIEW_LINK", f"detail_sheet_id={target}",
                   index % 3, 1+index//3) for index, target in enumerate(sheet.rcp_detail_sheet_ids))
    baseline, required = annotation_legend_vertical_layout(1+math.ceil(len(sheet.rcp_detail_sheet_ids)/3))
    if required > policy.bottom_legend_reserved_height_mm:
        raise ValueError(f"{sheet.sheet_id}: RCP legend exceeds its readable reservation")
    for text, marker, identity, column, row in values:
        entity = layout.add_text(text, dxfattribs={"layer": "E-TEXT", "style": style, "height": 3.})
        entity.set_placement(Vec2(10+column*133, bottom+baseline+row*5))
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings(marker, identity, f"cad_sheet_id={sheet.sheet_id}"))
        bounds = _entity_bounds((entity,))
        if (bounds[2] > 10+column*133+125 or bounds[1] < bottom+1
                or bounds[3] > bottom+policy.bottom_legend_reserved_height_mm-1.):
            raise ValueError(f"{sheet.sheet_id}: RCP legend exceeds its readable reservation")


def _power_overview_catalog(
    entities: Sequence[Any], sheet: CadSheetContract,
    discipline_contract: CadDisciplineFileContract, building_rotation_deg: float,
) -> tuple[tuple[tuple[str, str], ...], dict[str, str]]:
    if sheet.power_annotation_mode != "linked_overview":
        return (), {}
    details = {row.sheet_id: row for row in discipline_contract.sheets
               if row.sheet_id in sheet.power_detail_sheet_ids and row.floor_number == sheet.floor_number
               and row.viewport_crop_mode == "source_plan_zone" and row.power_annotation_mode == "full_detail"}
    if not details or set(details) != set(sheet.power_detail_sheet_ids):
        raise ValueError(f"{sheet.sheet_id}: incomplete source-backed power details")
    rotation = Matrix44.z_rotate(math.radians(-building_rotation_deg))
    crops = {}
    for detail_id, row in details.items():
        if row.viewport_crop_bounds_mm is None:
            raise ValueError(f"{detail_id}: missing power source crop")
        left, bottom, right, top = row.viewport_crop_bounds_mm
        corners = [rotation.transform((x, y, 0)) for x in (left, right) for y in (bottom, top)]
        crops[detail_id] = (min(p.x for p in corners), min(p.y for p in corners),
                           max(p.x for p in corners), max(p.y for p in corners))
    targets = {}
    legends = set()
    for symbol in entities:
        identity = _xdata_value(symbol, "device_id")
        if symbol.dxftype() != "INSERT" or not identity or "DEVICE" not in _xdata_values(symbol):
            continue
        bounds = _entity_bounds((symbol,))
        available = [key for key, crop in crops.items() if _bounds_within(bounds, crop)]
        if not available or identity in targets:
            raise ValueError(f"{sheet.sheet_id}/{identity}: missing/ambiguous complete power detail coverage")
        targets[identity] = min(available)
        references = [row for row in entities if row.dxftype() in {"TEXT", "MTEXT"}
                      and "DEVICE" in _xdata_values(row) and _xdata_value(row, "device_id") == identity]
        if len(references) != 1:
            raise ValueError(f"{sheet.sheet_id}/{identity}: missing/duplicate source reference")
        reference = references[0].plain_text() if references[0].dxftype() == "MTEXT" else references[0].dxf.text
        semantic = str(_xdata_value(symbol, "semantic_type"))
        legends.add((semantic, f"{reference.split('-')[0]} - {get_electrical_symbol(semantic).label}"))
    return tuple(sorted(legends)), targets


def _draw_power_overview_legend(
    layout: Any, sheet: CadSheetContract, legends: Sequence[tuple[str, str]],
) -> None:
    if sheet.power_annotation_mode != "linked_overview":
        return
    style = apply_cad_font_style(layout.doc, "SCAFFOLD-POWER-REGULAR")
    policy = sheet.viewport_policy
    if policy is None:
        raise ValueError(f"{sheet.sheet_id}: missing legend reservation")
    viewport = next(row for row in layout.query("VIEWPORT") if row.dxf.id > 1 and row.dxf.status > 0)
    band_bottom = (viewport.dxf.center.y-viewport.dxf.height/2-policy.bottom_annotation_band_height_mm)
    row_count = math.ceil(len(legends)/3)+math.ceil(len(sheet.power_detail_sheet_ids)/3)
    baseline, required = annotation_legend_vertical_layout(row_count)
    if required > policy.bottom_legend_reserved_height_mm:
        raise ValueError(f"{sheet.sheet_id}: actual legend exceeds its reserved source inventory")
    rows = []
    for index, (semantic, value) in enumerate(legends):
        rows.append((value, (10+index%3*133, band_bottom+baseline+index//3*5),
                     ("POWER_OVERVIEW_LEGEND", f"semantic_type={semantic}"), 125.0))
    for index, target in enumerate(sheet.power_detail_sheet_ids):
        rows.append((f"Detail: {target} (1:50)",
                     (10+index%3*133, band_bottom+baseline+(math.ceil(len(legends)/3)+index//3)*5),
                     ("POWER_OVERVIEW_LINK", f"detail_sheet_id={target}"), 125.0))
    for text, position, tags, width in rows:
        entity = layout.add_text(text, dxfattribs={"layer": "E-TEXT", "style": style, "height": 3})
        entity.set_placement(Vec2(*position))
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings(*tags, f"cad_sheet_id={sheet.sheet_id}"))
        box = _entity_bounds((entity,))
        if (box[2] > position[0]+width or box[1] < band_bottom+1
                or box[3] > band_bottom+policy.bottom_legend_reserved_height_mm-1.):
            raise ValueError(f"{sheet.sheet_id}: power legend needs a readable continuation")


def _reflow_power_annotations(
    entities: Sequence[Any], *,
    paper_callouts: list[_PowerDevicePaperCallout] | None = None,
    annotation_mode: str = "full",
    detail_targets: Mapping[str, str] | None = None,
) -> None:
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
    if not labels:
        return
    if annotation_mode not in {"full", "full_detail", "linked_overview"}:
        raise ValueError(f"Unknown power annotation mode: {annotation_mode}")
    for device_id in {_xdata_value(label, "device_id") for label in labels}:
        if sum(entity.dxftype() == "INSERT" and _xdata_value(entity, "device_id") == device_id
               for entity in entities) != 1:
            raise ValueError(f"Power annotation has ambiguous source anchor: device={device_id}")
    if annotation_mode == "full_detail":
        if paper_callouts is None:
            raise ValueError("Full-name power detail requires paper callout ownership")
        for label in labels:
            device_id = str(_xdata_value(label, "device_id"))
            symbol = symbols[device_id]
            paper_callouts.append(_PowerDevicePaperCallout(
                device_id, get_electrical_symbol(str(_xdata_value(symbol, "semantic_type"))).label,
                label.plain_text() if label.dxftype() == "MTEXT" else label.dxf.text,
                (float(symbol.dxf.insert.x), float(symbol.dxf.insert.y)),
                tuple((tag.code, tag.value) for tag in label.get_xdata(APPID_SCAFFOLD))))
            label.destroy()
        return
    movable_handles = {entity.dxf.handle for entity in labels}
    fixed_ink_bounds = [
        _entity_bounds((part,))
        for entity in entities
        for part in (list(entity.virtual_entities()) if entity.dxftype() == "DIMENSION" else [entity])
        if part.dxftype() in {"TEXT", "MTEXT"}
        and entity.dxf.handle not in movable_handles
    ]
    fixed_ink_bounds.extend(_entity_bounds((symbol,)) for symbol in symbols.values())
    boundaries: list[tuple[Point, Point]] = []
    for entity in entities:
        source_layer = _xdata_value(entity, "source_layer") or str(entity.dxf.layer)
        if entity.dxftype() == "DIMENSION":
            boundaries.extend(_obstacle_segments(list(entity.virtual_entities())))
        elif source_layer.startswith(("A-WALL", "A-DOOR", "A-WIND", "A-STAIR", "A-GRID")):
            for part in _opening_parts(entity):
                if part.dxftype() == "ARC":
                    points = [(float(point.x), float(point.y))
                              for point in make_path(part).flattening(1.0)]
                    boundaries.extend(zip(points, points[1:]))
                else:
                    boundaries.extend(_obstacle_segments((part,)))
    fixed_ink_bounds.extend(
        (min(a[0], b[0]) - 1.0, min(a[1], b[1]) - 1.0,
         max(a[0], b[0]) + 1.0, max(a[1], b[1]) + 1.0)
        for a, b in boundaries
    )
    offsets: tuple[Point, ...] = (
        (350.0, 350.0),
        (-350.0, 350.0),
        (350.0, -350.0),
        (-350.0, -350.0),
        (700.0, 0.0),
        (-700.0, 0.0),
        (0.0, 700.0),
        (0.0, -700.0),
    )
    # Complete the same local 700 mm neighbourhood; the old eight positions
    # omit clear diagonal slots beside dense room/dimension ink.
    offsets += tuple(sorted(
        ((x, y) for x in (-700.0, -525.0, -350.0, -175.0, 0.0, 175.0, 350.0, 525.0, 700.0)
         for y in (-700.0, -525.0, -350.0, -175.0, 0.0, 175.0, 350.0, 525.0, 700.0)
         if (x, y) != (0.0, 0.0) and (x, y) not in offsets),
        key=lambda point: (point[0] ** 2 + point[1] ** 2, point[1], point[0]),
    ))

    def position_label(entity: Any, position: tuple[float, float], right: bool) -> None:
        if entity.dxftype() == "MTEXT":
            entity.dxf.attachment_point = 3 if right else 1
        _set_text_position(entity, position, align=(
            TextEntityAlignment.RIGHT if right else TextEntityAlignment.LEFT
        ))

    requests: list[PowerLabelRequest] = []
    for label in labels:
        device_id = _xdata_value(label, "device_id")
        if not device_id:
            raise ValueError("Power device annotation has no source device ID")
        symbol = symbols[device_id]
        insertion = symbol.dxf.insert
        trial = label.copy()
        candidates: list[PowerLabelCandidate] = []
        for offset, right_aligned in [(point, point[0] < 0.0) for point in offsets] + [
            (point, point[0] >= 0.0) for point in offsets
        ]:
            position = (float(insertion.x) + offset[0], float(insertion.y) + offset[1])
            position_label(trial, position, right_aligned)
            candidates.append(PowerLabelCandidate(
                position, right_aligned, _entity_bounds((trial,)),
            ))
        requests.append(PowerLabelRequest(
            device_id, (float(insertion.x), float(insertion.y)), tuple(candidates),
        ))
    external_ids: frozenset[str] = frozenset()
    internal_requests = requests
    nearby = [PowerLabelRequest(row.source_id, row.anchor, row.candidates[:len(offsets)])
              for row in internal_requests]
    try:
        plan = place_power_labels(nearby, fixed_ink_bounds)
    except PowerLabelLayoutOverflow:
        # Broader alignment choices can make bounded search harder. Preserve
        # the smaller known-local search before trying both text alignments.
        try:
            plan = place_power_labels(internal_requests, fixed_ink_bounds)
        except PowerLabelLayoutOverflow:
            if paper_callouts is None:
                raise
            plan, external_ids = plan_power_labels_with_rails(requests, fixed_ink_bounds)
    pending_callouts = []
    for label in labels:
        device_id = str(_xdata_value(label, "device_id"))
        if device_id in external_ids:
            symbol = symbols[device_id]
            definition = get_electrical_symbol(str(_xdata_value(symbol, "semantic_type")))
            reference = label.plain_text() if label.dxftype() == "MTEXT" else label.dxf.text
            target = (detail_targets or {}).get(device_id)
            if annotation_mode == "linked_overview" and not target:
                raise ValueError(f"Power overview device={device_id} lacks source-backed enlarged coverage")
            pending_callouts.append(_PowerDevicePaperCallout(
                device_id=device_id,
                name=reference if annotation_mode == "linked_overview" else definition.label,
                reference="" if annotation_mode == "linked_overview" else reference,
                anchor=(float(symbol.dxf.insert.x), float(symbol.dxf.insert.y)),
                source_tags=tuple((tag.code, tag.value) for tag in label.get_xdata(APPID_SCAFFOLD)),
                compact_reference=annotation_mode == "linked_overview",
            ))
    if paper_callouts is not None:
        paper_callouts.extend(pending_callouts)
    for label in labels:
        device_id = str(_xdata_value(label, "device_id"))
        if device_id in external_ids:
            label.destroy()
            continue
        candidate = plan[device_id]
        position_label(label, candidate.position, candidate.right_aligned)


def _reflow_sheet_annotations(
    entities: list[Any],
    model_kind: str,
    *,
    clearance_mm: float,
    preserve_frozen_site_dimensions: bool = False,
    rcp_room_callouts: list[_RcpRoomPaperCallout] | None = None,
    rcp_device_callouts: list[_RcpDevicePaperCallout] | None = None,
    power_device_callouts: list[_PowerDevicePaperCallout] | None = None,
    architectural_room_callouts: list[_ArchitecturalRoomPaperCallout] | None = None,
    power_annotation_mode: str = "full",
    power_detail_targets: Mapping[str, str] | None = None,
    rcp_annotation_mode: str = "full",
    rcp_detail_targets: Mapping[str, str] | None = None,
) -> None:
    if model_kind in {"floor_plan", "power_plan"}:
        _wrap_architectural_room_names(entities, clearance_mm, architectural_room_callouts)
    if model_kind in {"floor_plan", "power_plan", "wet_room_detail"}:
        _move_room_dimensions_outside_adjacent_rooms(
            entities, text_clearance_mm=clearance_mm,
            device_clearance_mm=clearance_mm if model_kind == "power_plan" else None,
        )
    _reflow_room_annotations(
        entities,
        clearance_mm=clearance_mm,
        architecture_plan=model_kind == "floor_plan",
        ceiling_plan=model_kind == "lighting_rcp",
        power_plan=model_kind == "power_plan",
        rcp_room_callouts=rcp_room_callouts,
        architectural_room_callouts=architectural_room_callouts,
    )
    entities[:] = [entity for entity in entities if entity.is_alive]
    if model_kind == "lighting_rcp":
        _reflow_rcp_annotations(entities)
        _reflow_rcp_device_annotations(entities, paper_callouts=rcp_device_callouts,
                                     annotation_mode=rcp_annotation_mode, detail_targets=rcp_detail_targets)
        entities[:] = [entity for entity in entities if entity.is_alive]
    if model_kind == "power_plan":
        _reflow_power_annotations(entities, paper_callouts=power_device_callouts,
                                 annotation_mode=power_annotation_mode, detail_targets=power_detail_targets)
        entities[:] = [entity for entity in entities if entity.is_alive]
    if model_kind in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
        _reflow_sanitary_callouts(entities)
        _reflow_room_annotations(
            entities,
            clearance_mm=clearance_mm,
            allow_external_band=True,
        )
    if model_kind == "site_plan":
        _reflow_site_annotations(entities, preserve_frozen_dimensions=preserve_frozen_site_dimensions)
    if model_kind == "roof_plan":
        _reflow_roof_annotations(entities)
    if model_kind == "building_elevations":
        notes_by_direction: dict[str, list[Any]] = {}
        for entity in entities:
            if entity.dxftype() == "TEXT" and {
                "ELEVATION_STOREY_GAP", "ELEVATION_DETAIL_GAP"
            }.intersection(_xdata_values(entity)):
                notes_by_direction.setdefault(_xdata_value(entity, "direction") or "", []).append(entity)
        for direction, notes in notes_by_direction.items():
            notes.sort(key=lambda entity: entity.dxf.insert.y, reverse=True)
            geometry = [entity for entity in entities if entity.dxftype() != "TEXT"
                        and _xdata_value(entity, "direction") == direction
                        and {"ELEVATION_WALL", "ELEVATION_SLAB", "ELEVATION_GROUND"}.intersection(_xdata_values(entity))]
            if geometry:
                rail_top = _entity_bounds(geometry)[1] - 2.0 * clearance_mm
                notes[0].translate(0.0, min(0.0, rail_top - _entity_bounds((notes[0],))[3]), 0.0)
            for upper, lower in zip(notes, notes[1:]):
                upper_bottom = _entity_bounds((upper,))[1]
                lower_top = _entity_bounds((lower,))[3]
                delta = min(0.0, upper_bottom - 2.0 * clearance_mm - lower_top)
                lower.translate(0.0, delta, 0.0)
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
        gap_note = "GAPS: " + (sheet.gap_codes[0].replace("_", " ") if sheet.gap_codes else "NONE DECLARED")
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


def _draw_panel_page(document: Any, modelspace: Any, sheet: CadSheetContract,
                     presentation: PanelPresentation, page: PanelPage) -> tuple[tuple[float, float, float, float], int, set[str]]:
    """Map pre-composed paper-mm cells into an editable NTS model bay."""
    scale = PANEL_MODEL_PER_PAPER_MM
    grid_layer = _direct_layer(document, "E-PANEL", sheet)
    text_layer = _direct_layer(document, "E-TEXT", sheet)
    style = apply_cad_font_style(document, "SCAFFOLD-PANEL-REGULAR")
    count = 0
    for cell in page.cells:
        x, top, width, height = cell.x * scale, cell.top * scale, cell.width * scale, cell.height * scale
        border = modelspace.add_lwpolyline([(x, top), (x + width, top), (x + width, top - height), (x, top - height)],
                                          close=True, dxfattribs={"layer": grid_layer, "lineweight": 25 if cell.major else 13})
        _tag_direct_entity(border, marker="SCHEDULE_GRID", sheet=sheet, discipline="electrical", source_layer="E-PANEL", extra=(
            f"schedule_field={cell.field}", f"circuit_id={cell.circuit_id}", f"recipe_id={presentation.profile}",
        ))
        count += 1
        if not any(cell.lines):
            continue
        lines = panel_cad_text(cell.field, "\n".join(cell.lines)).split("\n")
        escaped = [line.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}") for line in lines]
        centred = cell.alignment == "center"
        text = modelspace.add_mtext((r"\pxqc;" if centred else "") + "\\P".join(escaped), dxfattribs={
            "layer": text_layer, "style": style, "insert": (x + width / 2 if centred else x + scale, top - height / 2),
            "char_height": cell.text_height * scale, "width": width - 2 * scale,
            "attachment_point": 5 if centred else 4,
        })
        _tag_direct_entity(text, marker="SCHEDULE_CELL", sheet=sheet, discipline="electrical", source_layer="E-TEXT", extra=(
            "cad_text_contract=true", "display_truncated=false", f"schedule_field={cell.field}",
            f"circuit_id={cell.circuit_id}", f"source_model_hash={presentation.source_model_hash}",
            "panel_labels=en/1",
            f"recipe_id={presentation.profile}", f"text_zone_width_mm={width - 2 * scale}",
            f"text_zone_height_mm={height - 2 * scale}",
        ))
        count += 1
    return (1100.0, 7900.0, 40900.0, 28600.0), count, {grid_layer, text_layer}


def _draw_sanitary_schedule_page(document: Any, modelspace: Any, sheet: CadSheetContract,
                                 presentation: SanitarySchedulePresentation,
                                 page: SchedulePage) -> tuple[tuple[float, float, float, float], int, set[str]]:
    scale = SANITARY_SCHEDULE_SCALE
    layer = _direct_layer(document, "P-ANNO", sheet)
    style = apply_cad_font_style(document, "SCAFFOLD-SANITARY-SCHEDULE-REGULAR")
    count = 0
    for cell in page.cells:
        x, top, width, height = (value * scale for value in (cell.x, cell.top, cell.width, cell.height))
        tags = (*cell.markers, f"schedule_field={cell.field}", f"recipe_id={presentation.profile}",
                f"source_model_hash={presentation.source_model_hash}")
        if cell.border:
            border = modelspace.add_lwpolyline(
                [(x, top), (x + width, top), (x + width, top - height), (x, top - height)],
                close=True, dxfattribs={"layer": layer, "lineweight": 13},
            )
            _tag_direct_entity(border, marker="SCHEDULE_GRID", sheet=sheet, discipline="sanitary",
                               source_layer="P-ANNO", extra=tags)
            count += 1
        escaped = [line.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}") for line in cell.lines]
        centered = cell.alignment == "center"
        text = modelspace.add_mtext((r"\pxqc;" if centered else "") + "\\P".join(escaped), dxfattribs={
            "layer": layer, "style": style, "insert": (x + width / 2 if centered else x + scale, top - height / 2),
            "char_height": cell.text_height * scale, "width": width - 2 * scale,
            "attachment_point": 5 if centered else 4,
        })
        _tag_direct_entity(text, marker="SCHEDULE_CELL" if cell.border else cell.field,
                           sheet=sheet, discipline="sanitary", source_layer="P-ANNO", extra=(
            *tags, "cad_text_contract=true", "display_truncated=false",
            f"text_zone_width_mm={width - 2 * scale}", f"text_zone_height_mm={height - 2 * scale}",
        ))
        count += 1
    return (1100.0, 7900.0, 40900.0, 28600.0), count, {layer}


def _draw_schedule_for_sheet(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    discipline: str,
    drawing_set_payload: Mapping[str, Any],
    electrical_topology: Mapping[str, Any] | None,
    panel_presentation: PanelPresentation | None = None,
    sanitary_presentation: SanitarySchedulePresentation | None = None,
) -> tuple[tuple[float, float, float, float], int, set[str]] | None:
    if sheet.model_kind in {"panel_load_schedule", "panel_protective_detail"} and panel_presentation is not None:
        page = next(page for page in panel_presentation.pages if page.sheet_id == sheet.sheet_id)
        return _draw_panel_page(document, modelspace, sheet, panel_presentation, page)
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
                ("MARK", 2_000.0),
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
        presentation = sanitary_presentation or build_sanitary_schedule_presentation(drawing_set_payload)
        schedule_page = next(page for page in presentation.pages if page.sheet_id == sheet.sheet_id)
        return _draw_sanitary_schedule_page(document, modelspace, sheet, presentation, schedule_page)
    return None


def _draw_structural_preliminary(
    document: Any,
    modelspace: Any,
    *,
    sheet: CadSheetContract,
    drawing_set_payload: Mapping[str, Any],
    building_rotation_deg: float = 0.0,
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
            width_mm, length_mm = float(width), float(length)
            rotation = Matrix44.z_rotate(math.radians(-building_rotation_deg))
            corners = [rotation.transform(point) for point in (
                (x, y, 0.0), (x + width_mm, y, 0.0),
                (x + width_mm, y + length_mm, 0.0), (x, y + length_mm, 0.0),
            )]
            center = rotation.transform((x + width_mm / 2.0, y + length_mm / 2.0, 0.0))
            layer = _direct_layer(document, "S-FOOT", sheet)
            entity = _place_footing(modelspace, (center.x, center.y), width_mm, length_mm, layer)
            entity.dxf.rotation = -building_rotation_deg
            _tag_direct_entity(
                entity,
                marker="STRUCTURAL_FOOTING_SOURCE",
                sheet=sheet,
                discipline="structural",
                source_layer="S-FOOT",
                extra=(
                    f"footing_id={footing_id}",
                    "coordinate_frame=WCS",
                    f"wcs_rotation_deg={building_rotation_deg:g}",
                    f"source_status={footing.get('source_status') or 'needs_engineer_input'}",
                ),
            )
            add_properties(entity, FOOTING_ATTRS, xdata_strings(
                f"footing_id={footing_id}", f"width_mm={width_mm:g}", f"length_mm={length_mm:g}",
                f"source_status={footing.get('source_status') or 'needs_engineer_input'}",
            ), width_mm, length_mm)
            rectangle_bounds = (min(p.x for p in corners), min(p.y for p in corners),
                                max(p.x for p in corners), max(p.y for p in corners))
            bounds.append(rectangle_bounds)
            coordinate_bounds.append(rectangle_bounds)
            entity_count += 1
            _draw_text(
                document,
                modelspace,
                f"F{index:02d}",
                (center.x, center.y),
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


def _draw_member_details(
    document: Any, modelspace: Any, sheet: CadSheetContract, source: Mapping[str, Any],
) -> tuple[tuple[float, float, float, float], int, set[str]]:
    from app.services.generators.structural_detail_sheets import WIDTH, HEIGHT, detail_ink

    pages = [p for p in _rows(source.get("rc_details")) if p["id"] == sheet.sheet_id]
    if len(pages) != 1:
        raise ValueError(f"Missing or duplicate RC detail sheet {sheet.sheet_id}")
    items = detail_ink(dict(pages[0]))
    scale = 50.0
    layers: set[str] = set()
    for ink in items:
        base = {"bar": "S-BEAM", "steel": "S-BEAM", "link": "S-COLS"}.get(ink.role, "S-ANNO")
        layer = _direct_layer(document, base, sheet)
        layers.add(layer)
        extra = ("coordinate_frame=PRESENTATION", "civil_source=V2", f"member={ink.member}", f"role={ink.role}")
        points = [(ink.xy[i] * scale, -ink.xy[i + 1] * scale) for i in range(0, len(ink.xy), 2)]
        if ink.text:
            _draw_text(document, modelspace, ink.text, points[0], height=scale * ink.size,
                       base_layer=base, marker="RC_DETAIL_NOTE", sheet=sheet,
                       discipline="structural", extra=extra)
            continue
        if ink.role == "bar":
            entity = modelspace.add_circle(points[0], ink.size * scale, dxfattribs={"layer": layer})
        else:
            entity = modelspace.add_lwpolyline(points, dxfattribs={"layer": layer})
        _tag_direct_entity(entity, marker="RC_DETAIL_SOURCE", sheet=sheet, discipline="structural",
                           source_layer=base, extra=extra)
    return (0.0, -HEIGHT * scale, WIDTH * scale, 0.0), len(items), layers


def _place_footing(space: Any, centre: tuple[float, float], width: float, length: float, layer: str) -> Any:
    """Insert one plan outline at its centre. Pads of the same size share one definition."""
    x, y = centre
    size = "x".join(str(value).removesuffix(".0") for value in (width, length))
    return place_symbol(space, f"SC_S_FOOTING_{size}", [("loop", (
        (x - width / 2, y - length / 2), (x + width / 2, y - length / 2),
        (x + width / 2, y + length / 2), (x - width / 2, y + length / 2),
    ))], centre, layer=layer, xdata=[])


COLUMN_ATTRS = {
    "ITEM_ID": "column_id", "SOURCE_ID": "source_id", "TAG": "column_label",
    "GRID": "grid_ref", "FLOOR": "floor_number", "WIDTH_MM": "section_width_mm",
    "DEPTH_MM": "section_depth_mm", "STATUS": "source_status", "REV": "rev",
}


def _draw_structural_v2(
    document: Any, modelspace: Any, *, sheet: CadSheetContract, source: Mapping[str, Any],
    audit_tag: str = "",
) -> tuple[tuple[float, float, float, float], int, set[str]]:
    """Draw the same frozen model coordinates used by C4 and the IFC profile."""
    layers = {name: _direct_layer(document, name, sheet)
              for name in ("S-FOOT", "S-COLS", "S-BEAM", "S-GRID", "S-ANNO")}
    start = len(list(modelspace))
    ground = int(source["ground_floor"])
    roof = sheet.model_kind == "civil_v2_ring_plan"
    floor = ground if sheet.model_kind == "foundation_preliminary" else sheet.floor_number

    def outline(layer: str, marker: str, xy: Sequence[tuple[float, float]], extra: tuple[str, ...]) -> None:
        entity = modelspace.add_lwpolyline(xy, close=True, dxfattribs={"layer": layers[layer]})
        _tag_direct_entity(entity, marker=marker, sheet=sheet, discipline="structural",
                           source_layer=layer, extra=("coordinate_frame=WCS", "civil_source=V2", *extra))

    for row in _rows(source.get("footings")) if floor == ground else []:
        x, y, width, length = (float(row[key]) for key in ("x_mm", "y_mm", "width_mm", "length_mm"))
        code = str(row["id"])
        identity = (f"footing_id={code}", f"long_axis={row.get('long_axis') or '-'}")
        pad = _place_footing(modelspace, (x + width / 2.0, y + length / 2.0), width, length, layers["S-FOOT"])
        _tag_direct_entity(pad, marker="STRUCTURAL_FOOTING_SOURCE", sheet=sheet, discipline="structural",
                           source_layer="S-FOOT", extra=("coordinate_frame=WCS", "civil_source=V2", *identity))
        add_properties(pad, FOOTING_ATTRS, xdata_strings(
            *identity, f"width_mm={width:g}", f"length_mm={length:g}", f"source_status={sheet.source_status}",
        ), width, length)
        for pile in _rows(row.get("pile_centres")):
            px, py = float(pile["x_mm"]), float(pile["y_mm"])
            half = float(row["pile_size_mm"]) / 2
            for sign in (-1, 1):
                stroke = modelspace.add_line(
                    (px - half, py - sign * half), (px + half, py + sign * half),
                    dxfattribs={"layer": layers["S-FOOT"], "linetype": "CONTINUOUS"},
                )
                _tag_direct_entity(
                    stroke, marker="STRUCTURAL_PILE_CENTRE", sheet=sheet, discipline="structural",
                    source_layer="S-FOOT", extra=("coordinate_frame=WCS", "civil_source=V2",
                                                  f"footing_id={code}", f"pile_id={pile['id']}"),
                )
        _draw_text(document, modelspace, code, (x + width / 2.0, y + length / 2.0),
                   height=165.0, base_layer="S-ANNO", marker="STRUCTURAL_FOOTING_LABEL",
                   sheet=sheet, discipline="structural", extra=identity)

    for row in _rows(source.get("ring_beams" if roof else "beams")):
        if not roof and floor != row["floor_number"]:
            continue
        x1, y1, x2, y2, width = (float(row[key]) for key in
                                ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "width_mm"))
        length = math.hypot(x2 - x1, y2 - y1)
        normal_x, normal_y = -(y2 - y1) * width / (2.0 * length), (x2 - x1) * width / (2.0 * length)
        corners = [(x1 + normal_x, y1 + normal_y), (x2 + normal_x, y2 + normal_y),
                   (x2 - normal_x, y2 - normal_y), (x1 - normal_x, y1 - normal_y)]
        beam_identity: tuple[str, ...] = (f"beam_id={row['beam_id']}", f"beam_code={row['code']}")
        if roof:
            beam_identity += (f"top_z_mm={row['top_z_mm']}", f"depth_mm={row['depth_mm']}")
            outline("S-BEAM", "STRUCTURAL_RING_SOURCE", corners, beam_identity)
            # Keep the code parallel to the span, clear of both the grid and the beam.
            angle = math.atan2(y2 - y1, x2 - x1)
            if angle > math.pi / 2 or angle <= -math.pi / 2:
                angle += math.pi if angle < 0 else -math.pi
            offset = width / 2 + 90.0
            anchor = ((x1 + x2) / 2 - offset * math.sin(angle), (y1 + y2) / 2 + offset * math.cos(angle))
            label = _draw_text(document, modelspace, str(row["code"]), anchor, height=155.0,
                               base_layer="S-ANNO", marker="STRUCTURAL_RING_LABEL",
                               sheet=sheet, discipline="structural", extra=beam_identity)
            label.dxf.rotation = math.degrees(angle)
            label.set_placement(Vec2(*anchor), align=TextEntityAlignment.CENTER)
            continue
        beam_identity += (f"floor_number={floor}",)
        outline("S-BEAM", "STRUCTURAL_BEAM_SOURCE", corners, beam_identity)
        if floor != ground:
            # DXF TEXT begins at the insertion point. Place it on the positive
            # side of the beam so the caption does not run across the outline.
            label_x = (x1 + x2) / 2.0 + abs(normal_x) + 200.0
            label_y = (y1 + y2) / 2.0 + abs(normal_y) + 150.0
            _draw_text(document, modelspace, str(row["code"]),
                       (label_x, label_y),
                       height=155.0, base_layer="S-ANNO", marker="STRUCTURAL_BEAM_LABEL",
                       sheet=sheet, discipline="structural", extra=beam_identity)

    for row in _rows(source.get("columns")):
        if row.get("floor_number", ground) != floor:
            continue
        x, y, w, d = (float(row[key]) for key in ("x_mm", "y_mm", "section_width_mm", "section_depth_mm"))
        if not (math.isfinite(w) and math.isfinite(d) and w > 0 and d > 0):
            raise ValueError(f"Invalid Civil V2 column section for {row['column_id']}")
        # Use the exact frozen dimensions for reuse across levels. Each grid
        # intersection is the insertion point, independent of the section size.
        width_mm, depth_mm = str(w).removesuffix(".0"), str(d).removesuffix(".0")
        name = f"SC_S_COL_{width_mm}x{depth_mm}"
        if name not in document.blocks:
            block = document.blocks.new(name, base_point=(0., 0.))
            block.add_lwpolyline(
                [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)],
                close=True, dxfattribs={"layer": "0"},
            )
        column = modelspace.add_blockref(name, (x, y), dxfattribs={"layer": layers["S-COLS"]})
        column_tags = (
            "coordinate_frame=WCS", "civil_source=V2",
            f"coordinate_basis={source.get('coordinate_basis') or ''}",
            f"column_id={row['column_id']}", f"source_id={row['column_id']}",
            f"column_label={row.get('label') or ''}", f"grid_ref={row['grid_ref']}",
            f"floor_number={floor}", f"section_width_mm={width_mm}", f"section_depth_mm={depth_mm}",
            f"source_status={sheet.source_status}", f"rev={spec_revision(audit_tag)}",
        )
        _tag_direct_entity(column, marker="STRUCTURAL_COLUMN_SOURCE", sheet=sheet,
                           discipline="structural", source_layer="S-COLS", extra=column_tags)
        add_properties(column, COLUMN_ATTRS, xdata_strings(*column_tags), w, d)
        if row.get("label"):
            # Beam and footing captions start at the upper right of the grid point, so this corner stays free.
            show_tag(column, (-w / 2 - 50., -d / 2 - 50.), 155., layers["S-ANNO"])

    left, bottom, right, top = _entity_bounds(list(modelspace)[start:])
    margin = 450.0
    for row in _rows(source.get("grids")):
        position = float(row["position_mm"])
        if row["axis"] == "X":
            a, b = (position, bottom - margin), (position, top + margin)
        else:
            a, b = (left - margin, position), (right + margin, position)
        entity = modelspace.add_line(a, b, dxfattribs={"layer": layers["S-GRID"]})
        identity = (f"grid_axis={row['axis']}", f"grid_label={row['label']}")
        _tag_direct_entity(entity, marker="STRUCTURAL_GRID_SOURCE", sheet=sheet, discipline="structural",
                           source_layer="S-GRID", extra=identity)
        _draw_text(document, modelspace, str(row["label"]), a, height=180.0, base_layer="S-ANNO",
                   marker="STRUCTURAL_GRID_LABEL", sheet=sheet, discipline="structural", extra=identity)

    if floor == ground and any(row.get("pile_centres") for row in _rows(source.get("footings"))):
        _draw_text(document, modelspace, "X = PILE CENTRE / SEE C4 S-05-T",
                   (left, top + 3.0 * margin), height=200.0, base_layer="S-ANNO",
                   marker="STRUCTURAL_PILE_LEGEND", sheet=sheet, discipline="structural")
    _draw_text(document, modelspace, "CIVIL V2 PRELIMINARY - ENGINEER REVIEW REQUIRED",
               (left, top + 2.0 * margin), height=200.0, base_layer="S-ANNO",
               marker="ENGINEERING_GAP", sheet=sheet, discipline="structural",
               extra=("gap_code=STRUCTURAL_PRELIMINARY_ONLY",))
    entities = list(modelspace)[start:]
    return _entity_bounds(entities), len(entities), set(layers.values())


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
    panel_presentation: PanelPresentation | None = None,
    sanitary_presentation: SanitarySchedulePresentation | None = None,
) -> DisciplineDxfArtifact:
    assembler = assembler_factory()
    document = assembler.doc
    modelspace = assembler.msp
    sheet_layers: dict[str, set[str]] = {}
    sheet_summaries: list[dict[str, Any]] = []
    frozen_spec = _mapping(input_data.spec_json)
    described_structure = _mapping(drawing_set_payload.get("composition")).get("structural_v2")
    frozen_v1 = bool(
        _mapping(frozen_spec.get("architecture_geometry"))
        and not frozen_spec.get("civil_method_version")
        and not _mapping(described_structure)
    )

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
                panel_presentation=panel_presentation,
                sanitary_presentation=sanitary_presentation,
            )
        if direct is None and sheet.model_kind == "foundation_preliminary":
            structural_v2 = _mapping(_mapping(drawing_set_payload.get("composition")).get("structural_v2"))
            if structural_v2:
                direct = _draw_structural_v2(document, modelspace, sheet=sheet, source=structural_v2,
                                             audit_tag=audit_tag)
            else:
                direct = _draw_structural_preliminary(
                    document,
                    modelspace,
                    sheet=sheet,
                    drawing_set_payload=drawing_set_payload,
                    building_rotation_deg=package_contract.coordinate_system.building_rotation_deg,
                )
        if direct is None and sheet.model_kind == "civil_v2_detail":
            structural_v2 = _mapping(_mapping(drawing_set_payload.get("composition")).get("structural_v2"))
            direct = _draw_member_details(document, modelspace, sheet, structural_v2)
        if direct is None and sheet.model_kind in {"civil_v2_beam_plan", "civil_v2_ring_plan"}:
            structural_v2 = _mapping(_mapping(drawing_set_payload.get("composition")).get("structural_v2"))
            direct = _draw_structural_v2(document, modelspace, sheet=sheet, source=structural_v2,
                                         audit_tag=audit_tag)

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
            if sheet.model_kind == "lighting_rcp":
                style = _rcp_text_style(document)
                for entity in projected_entities:
                    if entity.dxftype() in {"TEXT", "MTEXT"}:
                        entity.dxf.style = style
                model_bounds = _entity_bounds([
                    entity for entity in projected_entities
                    if not set(_xdata_values(entity)) & {
                        "RCP_NOTE", "RCP_LEGEND", "RCP_MATERIAL_SCHEDULE",
                    }
                ])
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
        power_legends, power_detail_targets = _power_overview_catalog(
            sheet_entities, sheet, discipline_contract,
            package_contract.coordinate_system.building_rotation_deg)
        rcp_detail_targets = _rcp_overview_catalog(sheet_entities, sheet, discipline_contract)
        presentation_translation = _presentation_bay_translation(sheet, sheet_index, model_bounds)
        if presentation_translation != (0.0, 0.0):
            translation = Matrix44.translate(*presentation_translation, 0.0)
            for entity in sheet_entities:
                if entity.dxftype() == "HATCH" and "ROOF_MATERIAL" in _xdata_values(entity):
                    transform_roof_covering_hatch(entity, translation)
                else:
                    entity.transform(translation)
            model_bounds = _translate_bounds(model_bounds, presentation_translation)
            if viewport_bounds is not None:
                viewport_bounds = _translate_bounds(
                    viewport_bounds,
                    presentation_translation,
                )
        paper_callouts: tuple[_PaperSanitaryCallout, ...] = ()
        rcp_paper_notes: tuple[Any, ...] = ()
        rcp_room_callouts: list[_RcpRoomPaperCallout] = []
        architectural_room_callouts: list[_ArchitecturalRoomPaperCallout] = []
        rcp_device_callouts: list[_RcpDevicePaperCallout] = []
        power_device_callouts: list[_PowerDevicePaperCallout] = []
        if sheet.model_kind == "lighting_rcp":
            rcp_paper_notes = _detach_rcp_paper_notes(sheet_entities, modelspace)
            sheet_entities = [entity for entity in sheet_entities if entity.is_alive]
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
        is_panel_page = panel_presentation is not None and sheet.model_kind in {"panel_load_schedule", "panel_protective_detail"}
        is_sanitary_schedule = sanitary_presentation is not None and sheet.model_kind in {
            "fixture_schedule", "pipe_route_schedule",
        }
        if sheet.model_kind == "civil_v2_detail":
            viewport_solution = _ViewportSolution(50, 0, 1.0)
        elif is_panel_page or is_sanitary_schedule:
            fixed_scale = PANEL_MODEL_PER_PAPER_MM if is_panel_page else SANITARY_SCHEDULE_SCALE
            viewport_solution = _ViewportSolution(int(fixed_scale), 0, 1.0)
        elif sheet_entities:
            _reflow_sheet_annotations(
                sheet_entities,
                sheet.model_kind,
                rcp_annotation_mode=sheet.rcp_annotation_mode,
                rcp_detail_targets=rcp_detail_targets,
                clearance_mm=200.0,
                preserve_frozen_site_dimensions=frozen_v1,
                rcp_room_callouts=rcp_room_callouts if sheet.model_kind == "lighting_rcp" else None,
                rcp_device_callouts=rcp_device_callouts if sheet.model_kind == "lighting_rcp" else None,
                power_device_callouts=power_device_callouts if sheet.model_kind == "power_plan" else None,
                architectural_room_callouts=architectural_room_callouts if sheet.model_kind in {"floor_plan", "power_plan"} else None,
                power_annotation_mode=sheet.power_annotation_mode,
                power_detail_targets=power_detail_targets,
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
                model_kind=sheet.model_kind,
                preserve_frozen_roof_dimensions=frozen_v1,
                power_callouts=power_device_callouts if sheet.model_kind == "power_plan" else None,
                power_annotation_mode=sheet.power_annotation_mode,
                power_detail_targets=power_detail_targets,
            )
            sheet_entities = [entity for entity in sheet_entities if entity.is_alive]
            _reflow_sheet_annotations(
                sheet_entities,
                sheet.model_kind,
                rcp_annotation_mode=sheet.rcp_annotation_mode,
                rcp_detail_targets=rcp_detail_targets,
                clearance_mm=float(viewport_solution.scale),
                preserve_frozen_site_dimensions=frozen_v1,
                rcp_room_callouts=rcp_room_callouts if sheet.model_kind == "lighting_rcp" else None,
                rcp_device_callouts=rcp_device_callouts if sheet.model_kind == "lighting_rcp" else None,
                power_device_callouts=power_device_callouts if sheet.model_kind == "power_plan" else None,
                architectural_room_callouts=architectural_room_callouts if sheet.model_kind in {"floor_plan", "power_plan"} else None,
                power_annotation_mode=sheet.power_annotation_mode,
                power_detail_targets=power_detail_targets,
            )
            model_bounds, viewport_solution = _normalize_text_for_scale(
                sheet_entities,
                sheet.scale,
                minimum_paper_height_mm=minimum_paper_height,
                viewport_policy=sheet.viewport_policy,
                viewport_bounds=viewport_bounds,
                sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
                model_kind=sheet.model_kind,
                preserve_frozen_roof_dimensions=frozen_v1,
                power_callouts=power_device_callouts if sheet.model_kind == "power_plan" else None,
                power_annotation_mode=sheet.power_annotation_mode,
                power_detail_targets=power_detail_targets,
            )
            sheet_entities = [entity for entity in sheet_entities if entity.is_alive]
        else:
            viewport_solution = _select_viewport_solution(
                model_bounds,
                sheet.scale,
                viewport_policy=sheet.viewport_policy,
                sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
            )
        if sheet.model_kind == "wet_room_detail" and viewport_crop is not None:
            # New physical context can obstruct a previously legal numeral lane.
            # Each nonterminal pass retains more finite source entities, so it
            # cannot repeatedly import the same wall or raise routing budgets.
            source_capacity = sum(len(group.document.modelspace()) for group in groups)
            for _context_pass in range(source_capacity + 1):
                context, context_layers, groups = _complete_wet_room_final_context(
                    document, modelspace, groups, sheet=sheet,
                    discipline=discipline_contract.discipline, bounds=model_bounds,
                    building_rotation_deg=package_contract.coordinate_system.building_rotation_deg,
                    presentation_translation=presentation_translation,
                )
                if not context:
                    break
                sheet_entities.extend(context)
                active_layers.update(context_layers)
                entity_count += len(context)
                model_bounds, viewport_solution = _normalize_text_for_scale(
                    sheet_entities, sheet.scale,
                    minimum_paper_height_mm=_MIN_PAPER_TEXT_HEIGHT_MM,
                    viewport_policy=sheet.viewport_policy,
                    viewport_bounds=viewport_bounds,
                    sheet_context=f"{sheet.sheet_id} ({sheet.model_kind})",
                    model_kind=sheet.model_kind,
                )
                sheet_entities = [entity for entity in sheet_entities if entity.is_alive]
            else:
                raise ValueError(f"{sheet.sheet_id}: wet-room source context did not converge")
            # Planning keeps conservative obstacles from earlier frames. Only
            # copies wholly outside the final declared crop can be discarded.
            obsolete_context = [entity for entity in sheet_entities
                if _xdata_value(entity, "source_layer") in {"A-WALL", "A-WALL-HATCH"}
                and not _bounds_overlap(_entity_bounds((entity,)), model_bounds)]
            for entity in obsolete_context:
                modelspace.delete_entity(entity)
            sheet_entities = [entity for entity in sheet_entities if entity.is_alive]
            entity_count -= len(obsolete_context)
            viewport_crop = {**viewport_crop, "bounds_mm": model_bounds,
                "source_bounds_mm": (viewport_crop["source_bounds_mm"]
                    if viewport_crop["source_bounds_mm"] is not None else viewport_crop["bounds_mm"])}
        if sheet.model_kind == "floor_plan" and discipline_contract.discipline == "architecture":
            # Scale selection can rebuild dimension blocks and move room labels.
            # Fit the editable TAGs against the final ink, inside that same frame.
            print_opening_marks(
                sheet_entities, frame=model_bounds,
                minimum_height_mm=viewport_solution.scale * _MIN_PAPER_TEXT_HEIGHT_MM,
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
        if is_panel_page:
            viewport.dxf.view_height = float(viewport.dxf.height) * PANEL_MODEL_PER_PAPER_MM
            viewport.dxf.view_center_point = (
                float(viewport.dxf.center.x) * PANEL_MODEL_PER_PAPER_MM + presentation_translation[0],
                float(viewport.dxf.center.y) * PANEL_MODEL_PER_PAPER_MM + presentation_translation[1],
            )
        if sheet.viewport_crop_mode == "source_plan_zone":
            _discard_unseen_grid_gap_segments(sheet_entities, viewport)
        # Annotation must see the same hidden context as the delivered viewport.
        viewport.frozen_layers = sorted(_hidden_discipline_context_layers(
            discipline_contract.discipline,
            {str(entity.dxf.layer) for entity in sheet_entities if entity.is_alive},
        ))
        if sheet.model_kind == "floor_plan" and architectural_room_callouts and viewport_crop is None:
            final_ink = _entity_bounds([e for e in sheet_entities if e.is_alive])
            viewport_solution = _fit_plan_label_rails(
                viewport, _union_bounds((model_bounds, final_ink)), viewport_solution,
                _required_viewport_policy(sheet).geometry_fill_max,
            )
        _move_north_markers_to_paper(sheet_entities, modelspace, layout, viewport)
        if rcp_paper_notes:
            _draw_rcp_paper_notes(layout, sheet, rcp_paper_notes, viewport)
        _draw_power_overview_legend(layout, sheet, power_legends)
        _draw_rcp_overview_legend(layout, sheet, viewport)
        _draw_rcp_room_paper_callouts(layout, sheet, [*rcp_room_callouts, *architectural_room_callouts], viewport,
                                      [*rcp_device_callouts, *power_device_callouts])
        if sheet.model_kind == "power_plan" and power_device_callouts:
            _gap_power_grid_at_paper_tags(sheet_entities, layout, viewport)
            if sheet.viewport_crop_mode == "source_plan_zone":
                _discard_unseen_grid_gap_segments(sheet_entities, viewport)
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
                "power_annotation_mode": sheet.power_annotation_mode,
                "power_detail_sheet_ids": list(sheet.power_detail_sheet_ids),
                "rcp_annotation_mode": sheet.rcp_annotation_mode,
                "rcp_detail_sheet_ids": list(sheet.rcp_detail_sheet_ids),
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
                frozen_layers |= _hidden_discipline_context_layers(discipline_contract.discipline, active_layers)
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
    content = assembler.write_buffer(input_data=input_data)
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
    panel_presentation: PanelPresentation | None = None,
    sanitary_presentation: SanitarySchedulePresentation | None = None,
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
            panel_presentation=panel_presentation,
            sanitary_presentation=sanitary_presentation,
        )
        for discipline_contract in package_contract.files
    )
