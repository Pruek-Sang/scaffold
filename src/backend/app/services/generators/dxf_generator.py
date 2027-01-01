"""DXF generator for convention-compliant floor plan drawings."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import time
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any, cast

import ezdxf
from app.services.calculators.calculation_truth_audit import (
    build_calculation_truth_audit,
)
from app.services.calculators.layout_engine import generate_layout
from app.services.calculators.opening_layout import (
    evaluate_circulation_connections,
    evaluate_public_circulation_connections,
    is_room_passage,
)
from app.services.generators.architectural_plan_geometry import (
    opening_span as _opening_span,
)
from app.services.generators.architectural_plan_geometry import (
    point_on_wall as _point_on_wall,
)
from app.services.generators.architectural_plan_geometry import (
    wall_face_segments,
)
from app.services.generators.architectural_plan_geometry import (
    wall_geometry as _wall_geometry,
)
from app.services.generators.architectural_plan_geometry import (
    wall_key as _wall_key,
)
from app.services.generators.archive_serialization import write_archive_member
from app.services.generators.artifact_render import CONSTRUCTION_NOTICE, render_source_time
from app.services.generators.base import (
    BaseGenerator,
    DXFSiteBoundaryInput,
    GeneratorInput,
    GeneratorResult,
    required_generator_lineage,
)
from app.services.generators.cad_archive_integrity import MANIFEST_SCHEMA
from app.services.generators.native_cad import finalize_cad_inventory
from app.services.generators.cad_export_metadata import (
    cad_snapshot_time,
    serialize_cad_document,
)
from app.services.generators.cad_font_profile import (
    apply_cad_font_style,
    load_cad_font_profile,
)
from app.services.generators.cad_font_readback import PROFILE_MEMBER
from app.services.generators.cad_package_contract import (
    MIN_RENDERABLE_OPENING_SPAN_MM,
    build_cad_package_contract,
    electrical_sld_viewport_policy,
    hip_rainwater_viewport_policy,
    orientation_source_status_from_spec,
    paper_source_status_label,
    source_door_swing,
    usable_cad_viewport_size_mm,
    with_electrical_source_gaps,
    with_panel_schedule_pages,
)
from app.services.generators.cad_package_support import (
    build_assumptions_and_gaps_pdf,
    build_cad_cross_artifact_trace,
    CAD_README_MEMBER, cad_readme, load_cad_support_assets,
)
from app.services.generators.cad_standards_registry import (
    standards_registry_payload,
)
from app.services.generators.cad_truth_gate import (
    CadGateResult,
    aggregate_cad_acceptance,
    build_discipline_cad_truth_report,
    paper_project_label,
)
from app.services.generators.cross_artifact_verifier import (
    build_cross_artifact_verdict,
)
from app.services.generators.dim_label_map_emit import build_dim_label_map
from app.services.generators.discipline_dxf_package import (
    _RcpRoomLabelFitError,
    _entity_bounds,
    _fit_elevation_presentation,
    _normalize_text_for_scale,
    _obstacle_segments,
    _opening_parts,
    _place_room_label_group,
    _schedule_display_id,
    _segment_bbox_intersects,
    _select_layout_entities,
    build_discipline_dxf_artifacts,
)
from app.services.generators.drawing_conventions import (
    A3_DRAWING_VIEWPORT_HEIGHT_MM,
    A3_DRAWING_VIEWPORT_WIDTH_MM,
    A3_LANDSCAPE_MM,
    APPID_SCAFFOLD,
    CANONICAL_LAYER_SPECS,
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    LEGACY_LAYER_NAMES,
    PLAN_DRAWING_SCALES,
    PLAN_GRID_EXTENSION_MM,
    PLAN_OVERALL_DIMENSION_OFFSET_MM,
    PLAN_OVERALL_DIMENSION_TOP_OFFSET_PAPER_MM,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    canonical_sanitary_pipe_type,
    coerce_uuid,
    elevation_dimstyle_attributes,
    expand_plan_bounds_for_sheet_evidence,
    extract_orientation,
    floor_plan_drawing_title,
    floor_plan_sheet_number,
    floor_plan_visual_bounds,
    safe_float,
    safe_int,
    select_floor_plan_drawing_scale,
    select_plan_drawing_scale,
    xdata_strings,
)
from app.services.generators.drawing_orientation import resolve_drawing_orientation
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.drawing_sheet_scorecard import (
    build_auxiliary_sheet_scorecards,
    semantic_failure_reasons,
)
from app.services.generators.dxf_architectural_views import (
    ArchitecturalSheetView,
    draw_electrical_sld_view,
    draw_reflected_ceiling_view,
    draw_roof_plan_view,
    draw_sanitary_riser_view,
    draw_site_plan_view,
)
from app.services.generators.dxf_section_elevation_views import (
    draw_elevation_views,
    draw_section_views,
    section_framing_sources,
    section_grid_sources,
)
from app.services.generators.electrical_models import (
    ElectricalTopologyModel,
    PanelScheduleModel,
    build_electrical_models,
)
from app.services.generators.electrical_panel_presentation import (
    build_panel_presentation,
)
from app.services.generators.dxf_instance_attributes import (
    DEVICE_ATTRS, FURNITURE_ATTRS, OPENING_ATTRS, add_grid_label, add_properties, define_properties,
    place_symbol,
    spec_revision,
)
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    SYMBOL_REGISTRY,
    get_electrical_symbol,
    device_inward_normal,
)
from app.services.generators.roof_drainage_model import OUTLET_CAPACITY_MARKER
from app.services.generators.sanitary_fixture_presentation import draw_fixture_contours
from app.services.generators.sanitary_schedule_presentation import (
    build_sanitary_schedule_presentation,
)
from app.services.generators.section_dimensions import section_dimension_grids
from app.services.generators.section_foundations import section_foundation_sources
from app.services.generators.source_gap_evidence import review_source_gaps
from app.services.generators.stair_presentation import draw_stair_plan
from app.services.generators.system_drawings import build_system_drawings, system_plans
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment
from ezdxf.lldxf.const import DXFTableEntryError
from ezdxf.math import ConstructionArc, Vec2
from shapely.affinity import translate
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry

logger = logging.getLogger("scaffold.generators.dxf")

_LEGACY_FLOOR_PLAN_FROZEN_LAYERS = tuple(
    sorted(
        layer.name
        for layer in CANONICAL_LAYER_SPECS
        if layer.name.startswith(("E-", "S-"))
    )
)


def _normalize_source_status(raw: str | None) -> str:
    """Normalize source_status to spec §5.2.2 values.

    The plotted title block intentionally has a compact three-state vocabulary:
    ``verified``, ``preliminary`` and ``needs_data``.  The drawing model keeps
    more precise provenance (for example ``calculated`` or
    ``derived_preliminary``) in its manifest/XDATA.  Do not degrade those valid
    preliminary states to ``needs_data`` just because they are not a paper-space
    display token.
    """
    normalized = str(raw or "").strip().casefold().replace("-", "_").replace(" ", "_")
    if not normalized:
        return "needs_data"
    if normalized in {"db_verified", "engineer_verified", "verified"}:
        return "verified"
    if normalized in {
        "preliminary",
        "calculated",
        "derived_preliminary",
        "explicit_design_input",
        "profile_default",
        "user_provided",
    }:
        return "preliminary"
    if normalized in {"needs_data", "needs_engineer_input"}:
        return "needs_data"
    return "needs_data"


def _manifest_status_for_rows(rows: list[Any]) -> str:
    """Summarize persisted discipline rows without upgrading their evidence."""
    if not rows:
        return "needs_data"
    raw_statuses = {
        str(
            getattr(row, "source_status", None)
            or (row.get("source_status") if isinstance(row, dict) else None)
            or "needs_data"
        ).lower()
        for row in rows
    }
    trusted = {"engineer_verified", "verified"}
    preliminary = {
        "calculated",
        "derived_preliminary",
        "preliminary",
        "profile_default",
        "user_provided",
    }
    if raw_statuses <= trusted:
        return "verified"
    if raw_statuses <= trusted | preliminary:
        return "preliminary"
    return "needs_data"


def _is_vertical_sanitary_riser(route: Any) -> bool:
    """Keep inter-floor plumbing out of a two-dimensional floor-plan viewport."""
    get_value = (
        route.get
        if isinstance(route, dict)
        else lambda key, default=None: getattr(route, key, default)
    )
    direction = str(get_value("direction_label", "") or "").strip().lower()
    if direction == "vertical riser":
        return True
    start_floor = get_value("start_floor_number")
    end_floor = get_value("end_floor_number")
    try:
        return (
            start_floor is not None
            and end_floor is not None
            and int(start_floor) != int(end_floor)
        )
    except (TypeError, ValueError):
        return False


def _requires_per_floor_riser_sheet(route: Any) -> bool:
    """Keep direct persisted risers available in every standalone floor file."""
    if not _is_vertical_sanitary_riser(route):
        return False
    source_ref = (
        route.get("source_ref")
        if isinstance(route, dict)
        else getattr(route, "source_ref", None)
    )
    if not isinstance(source_ref, dict):
        return False
    return source_ref.get("source_table") != "scaffold.sanitary_route_model"


def _floor_discipline_source_status(
    input_data: GeneratorInput,
    floor_number: int,
    architecture_status: str,
) -> dict[str, str]:
    composition = input_data.dxf_composition
    if composition is None:
        return {
            "architecture": architecture_status,
            "electrical": "needs_data",
            "sanitary": "needs_data",
            "civil": "needs_data",
        }
    devices = [
        device
        for device in composition.devices
        if device.floor_number in {None, floor_number}
    ]
    routes = [
        route
        for route in composition.routes
        if route.floor_number in {None, floor_number}
    ]
    fixtures = [
        fixture
        for fixture in composition.fixtures
        if fixture.floor_number in {None, floor_number}
    ]
    has_civil_geometry = bool(
        composition.site_boundary or composition.roof or composition.footings
    )
    return {
        "architecture": architecture_status,
        "electrical": _manifest_status_for_rows(devices),
        "sanitary": _manifest_status_for_rows([*fixtures, *routes]),
        "civil": "preliminary" if has_civil_geometry else "needs_data",
    }


def _floor_circulation_evidence(floor: Any) -> dict[str, Any]:
    room_ids = [
        uuid.UUID(str(_item_value(room, "id")))
        for room in floor.rooms
        if _item_value(room, "id")
    ]
    connections: list[tuple[uuid.UUID, uuid.UUID]] = []
    all_connections: list[tuple[uuid.UUID, uuid.UUID | None]] = []
    for opening in floor.openings:
        opening_type = str(_item_value(opening, "opening_type", "")).lower()
        opening_subtype_raw = _item_value(opening, "opening_subtype", None)
        opening_subtype = str(opening_subtype_raw).lower() if opening_subtype_raw is not None else None
        if not is_room_passage(opening_type, opening_subtype):
            continue
        room_id = _item_value(opening, "room_id")
        connects_to = _item_value(opening, "connects_to_room_id")
        if room_id:
            all_connections.append((uuid.UUID(str(room_id)), uuid.UUID(str(connects_to)) if connects_to else None))
        if room_id and connects_to:
            connections.append((uuid.UUID(str(room_id)), uuid.UUID(str(connects_to))))
    evidence = evaluate_circulation_connections(room_ids, connections)
    public_access = evaluate_public_circulation_connections(
        {uuid.UUID(str(_item_value(room, "id"))): str(_item_value(room, "room_type", _item_value(room, "type", "")))
         for room in floor.rooms if _item_value(room, "id")},
        all_connections, floor_number=floor.floor_number,
    )
    return {
        "status": public_access.status if evidence.status == "complete" else evidence.status,
        "public_access_status": public_access.status,
        "blocked_room_ids": [str(value) for value in public_access.blocked_room_ids],
        "scope": public_access.scope,
        "room_count": evidence.room_count,
        "connected_room_count": evidence.connected_room_count,
        "component_count": evidence.component_count,
    }


class _TempFloorLayout:
    """Lightweight floor layout data for model-notes drawing."""

    __slots__ = ("floor_name", "floor_number")

    def __init__(self, name: str, number: int) -> None:
        self.floor_name = name
        self.floor_number = number


class CompositeAssembler:
    """Manages the creation and configuration of a single composite DXF drawing."""

    def __init__(self) -> None:
        self.doc = ezdxf.new(dxfversion="AC1024")
        apply_cad_font_style(self.doc, "Standard")
        self.doc.header["$INSUNITS"] = 4  # millimeters
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LIMMIN"] = (0.0, 0.0)
        self.doc.header["$LIMMAX"] = A3_LANDSCAPE_MM
        self.msp = self.doc.modelspace()

        self._ensure_appid()
        self._ensure_linetypes()
        self._ensure_layers()
        self._ensure_dimstyles()
        self._ensure_blocks()

    def _ensure_appid(self) -> None:
        try:
            self.doc.appids.get(APPID_SCAFFOLD)
        except DXFTableEntryError:
            self.doc.appids.new(APPID_SCAFFOLD)

    # ── SCAFFOLD DIMSTYLE definitions (Hardening §6) ──────────────────
    SCAFFOLD_DIMSTYLE_DEFS: dict[str, dict[str, float | int | str]] = {
        "SCAFFOLD-DIM-PLAN-1-25": {
            "dimscale": 25,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-50": {
            "dimscale": 50,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-75": {
            "dimscale": 75,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-100": {
            "dimscale": 100,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-150": {
            "dimscale": 150,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-200": {
            "dimscale": 200,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-250": {
            "dimscale": 250,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-PLAN-1-500": {
            "dimscale": 500,
            "dimtxt": 2.5,
            "dimasz": 2.5,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-50": {
            "dimscale": 50,
            "dimtxt": 2.5,
            "dimasz": 3.0,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "CLOSEDFILLED",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-ELEV-1-100": {
            "dimscale": 100,
            "dimtxt": 2.5,
            "dimasz": 3.0,
            "dimexo": 0.625,
            "dimexe": 1.25,
            "dimdec": 0,
            "dimblk": "CLOSEDFILLED",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
        "SCAFFOLD-DIM-DETAIL-1-20": {
            "dimscale": 20,
            "dimtxt": 1.8,
            "dimasz": 1.8,
            "dimexo": 0.5,
            "dimexe": 1.0,
            "dimdec": 0,
            "dimblk": "OBLIQUE",
            "dimtad": 1,
            "dimlunit": 2,
            "dimzin": 8,
        },
    }

    def _ensure_dimstyles(self) -> None:
        """Create SCAFFOLD DIMSTYLE entries per Hardening §6 table."""
        from ezdxf import ARROWS

        definitions = {**self.SCAFFOLD_DIMSTYLE_DEFS,
            **{f"SCAFFOLD-DIM-ELEV-1-{scale}": elevation_dimstyle_attributes(scale)
               for scale in PLAN_DRAWING_SCALES}}
        for dim_name, attrs in definitions.items():
            try:
                _ = self.doc.dimstyles.get(dim_name)
                continue  # already exists
            except DXFTableEntryError:
                pass
            dimstyle = self.doc.dimstyles.new(dim_name)
            # Native AutoCAD needs a real text-style handle when regenerating
            # dimensions imported without their anonymous graphics block.
            dimstyle.dxf.dimtxsty = "Standard"
            for key, value in attrs.items():
                if key == "dimblk":
                    arrow_name = str(value)
                    # CLOSEDFILLED is the default AutoCAD arrow (empty string in dimblk)
                    if arrow_name == "CLOSEDFILLED":
                        dimstyle.dxf.dimblk = ""
                    else:
                        # Register the arrow block so the block handle can be resolved
                        ARROWS.create_block(self.doc.blocks, arrow_name)
                        dimstyle.dxf.dimblk = arrow_name
                else:
                    setattr(dimstyle.dxf, key, value)

    SCAFFOLD_LINETYPE_DEFS: dict[str, dict[str, Any]] = {
        "CENTER": {
            "description": "Center ____ _ ____",
            "pattern": [2.0, 1.25, -0.25, 0.25, -0.25],
        },
        "DASHED": {
            "description": "Dashed __ __ __ __ __",
            "pattern": [0.75, 0.5, -0.25],
        },
        "DASHED2": {
            "description": "Dashed (2x) __ __ __ __",
            "pattern": [1.5, 1.0, -0.5],
        },
        "HIDDEN": {
            "description": "Hidden __ __ __ __ __",
            "pattern": [0.375, 0.25, -0.125],
        },
    }

    def _ensure_linetypes(self) -> None:
        for lt_name, lt_attrs in self.SCAFFOLD_LINETYPE_DEFS.items():
            try:
                self.doc.linetypes.get(lt_name)
            except DXFTableEntryError:
                # ezdxf consumes the pattern values from dxfattribs. Keep the
                # class-level contract immutable across repeated export jobs.
                self.doc.linetypes.new(lt_name, dxfattribs=dict(lt_attrs))

    def _ensure_layers(self) -> None:
        for spec in CANONICAL_LAYER_SPECS:
            # ezdxf auto-creates "Defpoints" — handle both names
            if spec.name == "DEFPOINTS":
                try:
                    layer = self.doc.layers.get("Defpoints")
                    layer.dxf.color = spec.color
                    layer.dxf.lineweight = spec.lineweight
                    layer.description = spec.description
                except DXFTableEntryError:
                    pass
                continue
            try:
                layer = self.doc.layers.get(spec.name)
                layer.dxf.color = spec.color
                layer.dxf.linetype = spec.linetype
            except DXFTableEntryError:
                layer = self.doc.layers.new(
                    name=spec.name,
                    dxfattribs={"color": spec.color, "linetype": spec.linetype},
                )
            layer.dxf.lineweight = spec.lineweight
            if spec.name == "X-VPORT":
                layer.dxf.plot = 0
            layer.description = spec.description

    TITLEBLOCK_FIELD_DEFS: list[tuple[str, str, float, float, float, bool]] = [
        # (tag, prompt, x_mm, y_mm, height_mm, visible_on_plot)
        ("PROJECT_CODE", "Project Code?", 8.0, 47.0, 2.8, True),
        ("PROJECT_NAME", "Project Name?", 8.0, 40.0, 3.0, True),
        ("SHEET_NUMBER", "Sheet Number?", 8.0, 33.0, 2.5, True),
        ("DRAWING_TITLE", "Drawing Title?", 8.0, 26.0, 2.5, True),
        ("SCALE", "Drawing Scale?", 8.0, 19.0, 2.5, True),
        ("DATE", "Date?", 8.0, 12.0, 2.5, True),
        ("AUDIT_TAG", "Audit Tag?", 8.0, 5.0, 2.5, True),
        ("DESIGN_RUN_ID", "Design Run ID?", 92.0, 12.0, 2.5, False),
        ("EXPORT_ID", "Export ID?", 92.0, 5.0, 2.5, False),
        ("SOURCE_STATUS", "Source Status?", 112.0, 19.0, 2.5, True),
        ("LOD_STATUS", "LOD Status?", 152.0, 47.0, 2.8, True),
    ]

    def _create_title_block_def(self) -> None:
        """Create the SCAFFOLD-TITLEBLOCK block with ATTDEF fields (Hardening §7)."""
        if self.doc.blocks.get("SCAFFOLD-TITLEBLOCK") is not None:
            return
        tbw = TITLE_BLOCK_WIDTH_MM
        tbh = TITLE_BLOCK_HEIGHT_MM
        blk = self.doc.blocks.new("SCAFFOLD-TITLEBLOCK")
        # Frame rectangle on X-TBLK (paperspace mm, lineweight 35)
        blk.add_lwpolyline(
            [
                (0, 0),
                (tbw, 0),
                (tbw, tbh),
                (0, tbh),
            ],
            close=True,
            dxfattribs={"layer": "X-TBLK"},
        )
        for tag, prompt, x, y, height, visible_on_plot in self.TITLEBLOCK_FIELD_DEFS:
            blk.add_attdef(
                tag=tag,
                insert=(x, y),
                text="",
                dxfattribs={
                    "layer": "X-TBLK",
                    "height": height,
                    "tag": tag,
                    "prompt": prompt,
                    "invisible": 0 if visible_on_plot else 1,
                },
            )

    def _ensure_blocks(self) -> None:
        if self.doc.blocks.get("DOOR") is None:
            door_block = self.doc.blocks.new("DOOR")
            door_block.add_line((0, 0), (0, 500), dxfattribs={"layer": "0"})
            door_block.add_line((0, 500), (500, 500), dxfattribs={"layer": "0"})
            door_block.add_arc(
                center=(0, 0),
                radius=500,
                start_angle=0,
                end_angle=90,
                dxfattribs={"layer": "0"},
            )

        if self.doc.blocks.get("WINDOW") is None:
            win_block = self.doc.blocks.new("WINDOW")
            win_block.add_line((-300, 0), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 0), (-300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 100), (300, 100), dxfattribs={"layer": "0"})
            win_block.add_line((300, 100), (300, 0), dxfattribs={"layer": "0"})
            win_block.add_line((-300, 50), (300, 50), dxfattribs={"layer": "0"})

        symbol_scale = DXF_SYMBOL_UNIT_MM
        for definition in SYMBOL_REGISTRY.values():
            if self.doc.blocks.get(definition.dxf_block_name) is not None:
                continue
            block = self.doc.blocks.new(definition.dxf_block_name)
            for primitive in definition.primitives:
                if primitive.kind == "line" and len(primitive.points) == 2:
                    start, end = primitive.points
                    block.add_line(
                        (start[0] * symbol_scale, start[1] * symbol_scale),
                        (end[0] * symbol_scale, end[1] * symbol_scale),
                        dxfattribs={"layer": "0"},
                    )
                elif primitive.kind == "circle":
                    block.add_circle(
                        (0.0, 0.0),
                        primitive.radius * symbol_scale,
                        dxfattribs={"layer": "0"},
                    )
                elif primitive.kind == "rect":
                    half_width = primitive.width * symbol_scale / 2.0
                    half_height = primitive.height * symbol_scale / 2.0
                    block.add_lwpolyline(
                        (
                            (-half_width, -half_height),
                            (half_width, -half_height),
                            (half_width, half_height),
                            (-half_width, half_height),
                        ),
                        close=True,
                        dxfattribs={"layer": "0"},
                    )
                else:
                    raise ValueError(
                        f"Unsupported DXF electrical primitive {primitive.kind!r}."
                    )
            # The discipline template already contains this name when it imports
            # a floor INSERT. Give it the same ATTDEFs and units before assembly.
            define_properties(block, DEVICE_ATTRS, symbol_scale, symbol_scale)

        self._create_title_block_def()

    def add_anchor(
        self,
        point: tuple[float, float],
        audit_tag: str,
        floor_number: int,
        project_id: str,
        spec_id: str,
        design_run_id: str,
        export_id: str,
    ) -> None:
        """Preserve provenance without adding a plotted model-space origin."""
        record = self.doc.rootdict.add_xrecord(f"SCAFFOLD_LINEAGE_F{floor_number}")
        record.reset(
            [
                (1, audit_tag),
                (1, f"floor:{floor_number}"),
                (1, f"project_id:{project_id}"),
                (1, f"spec_id:{spec_id}"),
                (1, f"design_run_id:{design_run_id}"),
                (1, f"export_id:{export_id}"),
                (10, (float(point[0]), float(point[1]), 0.0)),
            ],
        )

    def write_buffer(self, *, input_data: GeneratorInput | None = None) -> bytes:
        return serialize_cad_document(self.doc, input_data)


def _item_value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _spec_number(spec_json: dict[str, Any], *path: str) -> float | None:
    value: Any = spec_json
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    if isinstance(value, dict) and "value" in value:
        value = value["value"]
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _room_boundary_points_mm(room: Any) -> list[tuple[float, float]]:
    raw_vertices = _item_value(room, "boundary_vertices", []) or []
    points: list[tuple[float, float]] = []
    for vertex in raw_vertices:
        if isinstance(vertex, dict):
            x_mm = vertex.get("x_mm", vertex.get("x", 0.0))
            y_mm = vertex.get("y_mm", vertex.get("y", 0.0))
        else:
            x_mm, y_mm = vertex[0], vertex[1]
        points.append((safe_float(x_mm, 0.0), safe_float(y_mm, 0.0)))
    if len(points) >= 3:
        return points

    x_m = safe_float(_item_value(room, "x", 0.0), 0.0)
    y_m = safe_float(_item_value(room, "y", 0.0), 0.0)
    width_m = safe_float(
        _item_value(room, "width_m", _item_value(room, "width")),
        0.0,
    )
    length_m = safe_float(
        _item_value(room, "length_m", _item_value(room, "length")),
        0.0,
    )
    if width_m <= 0 or length_m <= 0:
        raise ValueError(
            f"Room {_item_value(room, 'id', '')} has no positive source "
            "dimensions or persisted boundary"
        )
    x_mm = x_m * 1000.0
    y_mm = y_m * 1000.0
    width_mm = width_m * 1000.0
    length_mm = length_m * 1000.0
    return [
        (x_mm, y_mm),
        (x_mm + width_mm, y_mm),
        (x_mm + width_mm, y_mm + length_mm),
        (x_mm, y_mm + length_mm),
    ]


_COMPACT_ROOM_LABELS = {
    "bathroom": "Bath",
    "dining_room": "Dining",
    "hallway": "Hall",
    "living_room": "Living",
    "utility": "Utility",
}


def _room_label_for_width(room_name: str, room_type: str, width_mm: float) -> str:
    """Keep narrow-room labels readable without changing the source room name."""
    normalized_type = room_type.casefold().replace("-", "_").replace(" ", "_")
    estimated_width = max(len(room_name), 1) * 0.62 * 180.0
    if estimated_width <= max(width_mm - 360.0, 240.0):
        return room_name

    compact = _COMPACT_ROOM_LABELS.get(normalized_type)
    if compact is None:
        return room_name
    numeric_suffix = "".join(
        character for character in room_name if character.isdigit()
    )
    return f"{compact} {numeric_suffix}".strip()


def _room_annotation_x(
    *,
    room_min_x: float,
    room_width: float,
    annotation_width: float,
    grid_x_positions: tuple[float, ...],
    drawing_scale: int,
) -> float:
    """Choose a deterministic in-room label position clear of grid axes."""

    inset = min(max(room_width * 0.06, 140.0), 280.0)
    left = room_min_x + inset
    right = max(left, room_min_x + room_width - inset - annotation_width)
    clearance = max(float(drawing_scale), 1.0)

    def rank(candidate: float) -> tuple[int, float, float]:
        distances = [
            (
                candidate - axis
                if axis < candidate
                else axis - (candidate + annotation_width)
                if axis > candidate + annotation_width
                else 0.0
            )
            for axis in grid_x_positions
        ]
        violation_count = sum(distance < clearance for distance in distances)
        nearest_clearance = min(distances, default=float("inf"))
        return violation_count, abs(candidate - left), -nearest_clearance

    return min((left, right), key=rank)


@dataclass(frozen=True)
class _FloorRoomCaption:
    boundary: Polygon
    full_name: str
    name: Any
    area: Any


def _fit_floor_room_names(
    msp: Any, captions: Sequence[_FloorRoomCaption], drawing_scale: int,
) -> None:
    """Fit the two editable A-ROOM rows after all opening symbols are present."""
    clearance = float(drawing_scale)  # 1 mm on paper
    segments = _obstacle_segments([
        entity for entity in msp
        if entity.dxf.layer in {"A-WALL", "A-GRID", "A-ROOM", "A-DIMS"}
        and entity.dxftype() in {"LINE", "LWPOLYLINE", "DIMENSION"}
    ])
    # Reserve the complete opening envelope, including the inside of the swing.
    occupied = [
        _entity_bounds((entity,)) for entity in msp
        if entity.dxf.layer in {"A-DOOR", "A-WIND"}
    ]
    occupied.extend(
        _entity_bounds((part,)) for entity in msp if entity.dxf.layer == "A-FIXT"
        for part in _opening_parts(entity)
    )
    occupied.extend(
        _entity_bounds((part,)) for entity in msp if entity.dxftype() == "DIMENSION"
        for part in entity.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}
    )
    for caption in captions:
        boundary = caption.boundary
        if not boundary.is_valid or boundary.is_empty:
            continue
        room_bounds = boundary.bounds
        left, bottom, right, top = room_bounds
        local_segments = [
            segment for segment in segments
            if _segment_bbox_intersects(segment, room_bounds, clearance=clearance)
        ]
        local_ink = [
            bounds for bounds in occupied
            if bounds[2] >= left - clearance and bounds[0] <= right + clearance
            and bounds[3] >= bottom - clearance and bounds[1] <= top + clearance
        ]
        # Probe detached copies. A failed fit must leave both source TEXTs,
        # their XDATA, and the existing area value and height intact.
        name, area = caption.name.copy(), caption.area.copy()
        original_height = float(name.dxf.height)
        heights = sorted({
            original_height,
            *(max(original_height, mm * drawing_scale) for mm in (3.5, 3.0, 2.8, 2.5, 2.2)),
        }, reverse=True)
        for label in dict.fromkeys((caption.full_name, caption.name.dxf.text)):
            name.dxf.text = label
            for height in heights:
                name.dxf.height = height
                text_bounds = _entity_bounds((name,))
                if text_bounds[2] - text_bounds[0] + 2 * clearance > right - left:
                    continue
                try:
                    bounds = _place_room_label_group(
                        (name, area), room_bounds, local_segments, local_ink,
                        clearance_mm=clearance, allow_external_band=False,
                        fit_to_room=True, require_clear_placement=True,
                    )
                except _RcpRoomLabelFitError:
                    continue
                if bounds is None or not boundary.covers(box(*bounds).buffer(clearance)):
                    continue
                if _entity_bounds((name,))[1] < _entity_bounds((area,))[3] + clearance - 1e-6:
                    continue
                caption.name.dxf.text = label
                caption.name.dxf.height = height
                for target, fitted in ((caption.name, name), (caption.area, area)):
                    target.set_placement(fitted.dxf.insert, align=TextEntityAlignment.LEFT)
                occupied.append(bounds)
                break
            else:
                continue
            break
        else:
            logger.warning("No clear DXF room caption fit for %s at 1:%s, keeping source placement",
                           caption.full_name, drawing_scale)
            occupied.append(_entity_bounds((caption.name, caption.area)))


PlanAxes = tuple[tuple[str, float], ...]


def _plan_grid_axes(
    grids: Sequence[Mapping[str, Any]], bounds: tuple[float, float, float, float],
) -> tuple[PlanAxes, PlanAxes]:
    """Named column lines crossing one floor, or three even reference axes when no frame exists yet."""
    min_x, min_y, max_x, max_y = bounds
    if not grids:
        middle_x, middle_y = min_x + (max_x - min_x) / 2.0, min_y + (max_y - min_y) / 2.0
        return (("A", min_x), ("B", middle_x), ("C", max_x)), (("1", min_y), ("2", middle_y), ("3", max_y))

    def lines(direction: str, low: float, high: float) -> PlanAxes:
        found: dict[str, float] = {}
        for row in grids:
            label = str(row.get("axis_label") or "").strip()
            if str(row.get("axis_direction") or "").upper() != direction or not label or row.get("position_m") is None:
                continue
            position = round(1000.0 * float(row["position_m"]), 3)
            if low - 1.0 <= position <= high + 1.0:
                found.setdefault(label, position)
        return tuple(sorted(found.items(), key=lambda item: item[1]))

    return lines("X", min_x, max_x), lines("Y", min_y, max_y)


def _floor_bounds_mm(floor: Any) -> tuple[float, float, float, float]:
    points: list[tuple[float, float]] = []
    for room in floor.rooms:
        points.extend(_room_boundary_points_mm(room))
    for wall in floor.wall_segments:
        points.extend(
            [
                (
                    float(wall.get("start_x_mm", 0.0)),
                    float(wall.get("start_y_mm", 0.0)),
                ),
                (
                    float(wall.get("end_x_mm", 0.0)),
                    float(wall.get("end_y_mm", 0.0)),
                ),
            ]
        )
    if not points:
        return 0.0, 0.0, 10000.0, 10000.0
    min_x = min(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_x = max(point[0] for point in points)
    max_y = max(point[1] for point in points)
    if max_x - min_x <= 0.01 or max_y - min_y <= 0.01:
        raise ValueError(f"Floor {floor.floor_number} has degenerate geometry bounds")
    return min_x, min_y, max_x, max_y


def _floor_bounds_source_path(floor: Any, axis: str) -> str:
    """Describe the persisted coordinate collection used for an overall dim."""
    if any(_item_value(room, "boundary_vertices", []) for room in floor.rooms):
        coordinate = "x_m" if axis == "width" else "y_m"
        return (
            f"dxf_composition.floors[{floor.floor_number}]."
            f"rooms[*].boundary_vertices[*].{coordinate}:max-min"
        )
    if floor.wall_segments:
        coordinate = "x_mm" if axis == "width" else "y_mm"
        return (
            f"dxf_composition.floors[{floor.floor_number}]."
            f"wall_segments[*].start/end_{coordinate}:max-min"
        )
    coordinate = "x+width_m" if axis == "width" else "y+length_m"
    return f"dxf_composition.floors[{floor.floor_number}].rooms[*].{coordinate}:max-min"


def _sheet_model_bounds(
    bounds: tuple[float, float, float, float],
    drawing_scale: int = DEFAULT_DRAWING_SCALE,
) -> tuple[float, float, float, float]:
    """Include generated dimensions, grids, north arrow, and notes in a sheet."""
    return cast(
        tuple[float, float, float, float],
        expand_plan_bounds_for_sheet_evidence(bounds, drawing_scale=drawing_scale),
    )


def _select_drawing_scale(
    bounds: tuple[float, float, float, float],
    *,
    viewport_width_mm: float = A3_DRAWING_VIEWPORT_WIDTH_MM,
    viewport_height_mm: float = A3_DRAWING_VIEWPORT_HEIGHT_MM,
) -> int:
    """Select the smallest supported scale that fits the source model bounds."""
    return int(
        select_plan_drawing_scale(
            bounds,
            viewport_width_mm=viewport_width_mm,
            viewport_height_mm=viewport_height_mm,
        )
    )


def _validate_rendered_bounds_fit_scale(
    bounds: tuple[float, float, float, float],
    drawing_scale: int,
    *,
    viewport_width_mm: float = A3_DRAWING_VIEWPORT_WIDTH_MM,
    viewport_height_mm: float = A3_DRAWING_VIEWPORT_HEIGHT_MM,
) -> None:
    """Fail closed when renderer output would clip at the source-selected scale."""

    min_x, min_y, max_x, max_y = bounds
    model_width = max_x - min_x
    model_height = max_y - min_y
    available_width = viewport_width_mm * float(drawing_scale)
    available_height = viewport_height_mm * float(drawing_scale)
    if model_width > available_width + 1.0 or model_height > available_height + 1.0:
        raise ValueError(
            "Rendered floor-plan bounds do not fit the source-selected paired "
            f"PDF/DXF scale 1:{drawing_scale}: "
            f"{model_width:.1f} x {model_height:.1f} mm exceeds "
            f"{available_width:.1f} x {available_height:.1f} mm"
        )


class WallContributor:
    """Draw persisted wall faces and cut source-backed opening gaps."""

    def contribute(
        self,
        msp: Any,
        walls: list[dict[str, Any]],
        openings: list[dict[str, Any]],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        for wall, segments in wall_face_segments(walls, openings):
            wall_id = _wall_key(wall.get("id"))
            xdata = xdata_strings(
                "WALL",
                f"wall_id={wall_id}",
                f"room_id={_wall_key(wall.get('room_id'))}",
                (f"adjacent_wall_id={_wall_key(wall.get('adjacent_wall_segment_id'))}"),
                f"source_status={wall.get('source_status') or wall.get('status') or 'needs_data'}",
                audit_tag,
            )
            for line_start, line_end in segments:
                entity = msp.add_line(
                    (line_start[0] + offset_x, line_start[1] + offset_y),
                    (line_end[0] + offset_x, line_end[1] + offset_y),
                    dxfattribs={"layer": "A-WALL"},
                )
                entity.set_xdata(APPID_SCAFFOLD, xdata)


def _door_swing_geometry(
    first: tuple[float, float], second: tuple[float, float], normal: tuple[float, float],
    width: float, swing: tuple[str, str],
) -> tuple[tuple[float, float], tuple[float, float], float, float]:
    side, direction = swing
    hinge, closed_end = (second, first) if side == "right" else (first, second)
    signed_width = -width if direction == "outward" else width
    leaf_end = hinge[0] + normal[0] * signed_width, hinge[1] + normal[1] * signed_width
    start_angle, end_angle = sorted(
        math.degrees(math.atan2(end[1] - hinge[1], end[0] - hinge[0])) % 360.0
        for end in (closed_end, leaf_end)
    )
    if end_angle - start_angle > 180.0:
        start_angle, end_angle = end_angle, start_angle + 360.0
    return hinge, leaf_end, start_angle, end_angle


def architectural_door_sweeps(
    openings: list[dict[str, Any]], walls: list[dict[str, Any]], offset_x: float, offset_y: float,
    *, hinge_finish_mm: float | None = None,
) -> dict[str, list[BaseGeometry]]:
    """Reserve the operating region of each source-backed door for both rooms.

    The drawn hinge sits on the wall centreline. With ``hinge_finish_mm`` the region covers every hinge position
    from there to the wall face the leaf opens over, plus this allowance for the finish and the hinge itself.
    """
    walls_by_id = {_wall_key(wall.get("id")): wall for wall in walls}
    sweeps: dict[str, list[BaseGeometry]] = {}
    for opening in openings:
        if str(opening.get("opening_type", "")).lower() != "door":
            continue
        swing = source_door_swing(opening)
        wall = walls_by_id.get(_wall_key(opening.get("host_wall_segment_id")))
        if swing is None or wall is None:
            continue
        start, end = _opening_span(wall, opening)
        width = end - start
        if width <= MIN_RENDERABLE_OPENING_SPAN_MM:
            continue
        _a, _b, _length, ux, uy = _wall_geometry(wall)
        x1, y1 = _point_on_wall(wall, start)
        x2, y2 = _point_on_wall(wall, end)
        hinge, leaf, start_angle, end_angle = _door_swing_geometry(
            (x1 + offset_x, y1 + offset_y), (x2 + offset_x, y2 + offset_y), (-uy, ux), width, swing,
        )
        arc = ConstructionArc(hinge, width, start_angle, end_angle)
        # The buffer covers the maximum inward error of the arc chords.
        sweep = Polygon([hinge, *((point.x, point.y) for point in arc.flattening(0.05))]).buffer(0.1)
        if hinge_finish_mm is not None:
            reach = (float(wall["thickness_mm"]) / 2 + hinge_finish_mm) / width
            at_face = translate(sweep, (leaf[0] - hinge[0]) * reach, (leaf[1] - hinge[1]) * reach)
            sweep = sweep.union(at_face).convex_hull
        for owner in {opening.get("room_id"), opening.get("connects_to_room_id")} - {None}:
            sweeps.setdefault(_wall_key(owner), []).append(sweep)
    return sweeps


def _opening_schedule_tags(input_data: GeneratorInput) -> dict[str, tuple[str, str]]:
    """Use A3 and A4 directly so source overrides and changes to numbering stay in sync."""
    from app.services.generators.door_window_schedule_generator import DoorWindowScheduleGenerator

    result: dict[str, tuple[str, str]] = {}
    if input_data.dxf_composition is None:
        return result
    for code in ("A3", "A4"):
        try:
            rows = DoorWindowScheduleGenerator(code)._collect_rows(input_data)
        except ValueError as exc:
            # Historical runs may lack the information needed for a schedule.
            # Retain the wall gap and identity without inventing purchase marks.
            logger.warning("%s unavailable for DXF attributes: %s", code, exc)
            continue
        for row in rows:
            result[row.opening_id] = (row.tag, row.type_mark)
    return result


def _opening_symbol(msp: Any, kind: str, width: float, thickness: float,
                    swing: tuple[str, str] | None) -> str:
    """Local +X follows the host wall. A hinged symbol rotates about its actual hinge."""
    profile = {"door": "DR", "window": "WN", "opening": "OP"}.get(kind, "OTHER")
    if kind == "door":
        profile += "_" + ("_".join(swing).upper() if swing else "UNRESOLVED")
    # The span may be a clipped source measurement. Never snap it to a schedule size.
    name = f"SC_A_{profile}_{width:.6f}x{thickness:.6f}"
    if name in msp.doc.blocks:
        return name
    block = msp.doc.blocks.new(name, base_point=(0., 0.))
    x0 = (-width if swing and swing[0] == "right" else 0.) if kind == "door" else -width / 2
    first, last = (x0, 0.), (x0 + width, 0.)
    if kind == "door":
        block.add_line(first, last)
        if swing:
            hinge, end, start_angle, end_angle = _door_swing_geometry(first, last, (0., 1.), width, swing)
            block.add_line(hinge, end)
            block.add_arc(hinge, radius=width, start_angle=start_angle, end_angle=end_angle)
    elif kind == "opening":
        for edge in (first[0], last[0]):
            block.add_line((edge, -thickness / 2), (edge, thickness / 2))
    else:
        for offset in (-thickness / 3, 0., thickness / 3):
            block.add_line((first[0], offset), (last[0], offset))
    return name


class OpeningContributor:
    """Place reusable native symbols on the real host axes, preserving unverified swings."""

    def contribute(
        self,
        msp: Any,
        openings: list[dict[str, Any]],
        walls: list[dict[str, Any]],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        *,
        floor_number: int | None = None,
        marks: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        walls_by_id = {_wall_key(wall.get("id")): wall for wall in walls}
        for op in openings:
            host_id = _wall_key(op.get("host_wall_segment_id"))
            host = walls_by_id.get(host_id)
            if host is None:
                logger.warning("Skipping opening %s without persisted host wall %s", op.get("id"), host_id)
                continue
            span_start, span_end = _opening_span(host, op)
            width = span_end - span_start
            if width <= MIN_RENDERABLE_OPENING_SPAN_MM:
                logger.warning("Skipping zero-width opening %s", op.get("id"))
                continue
            _start, _end, _length, ux, uy = _wall_geometry(host)
            kind = str(op.get("opening_type", "opening")).lower()
            swing = source_door_swing(op) if kind == "door" else None
            thickness = max(float(host.get("thickness_mm") or 150.0), 20.0)
            identity = str(op.get("id") or "")
            tag, type_mark = (marks or {}).get(identity, ("", ""))
            pos = (span_start + span_end) / 2
            if kind == "door":
                pos = span_end if swing and swing[0] == "right" else span_start
            x, y = _point_on_wall(host, pos)
            name = _opening_symbol(msp, kind, width, thickness, swing)
            instance = msp.add_blockref(name, (x + offset_x, y + offset_y), dxfattribs={
                "layer": "A-WIND" if kind == "window" else "A-DOOR",
                "rotation": math.degrees(math.atan2(uy, ux)) % 360,
            })
            source_tags = [
                "OPENING",
                f"opening_id={identity}",
                f"host_wall_id={host_id}",
                f"room_id={_wall_key(op.get('room_id'))}",
                f"source_status={op.get('source_status') or op.get('status') or 'needs_data'}",
                f"opening_type={kind}",
                f"opening_subtype={op.get('opening_subtype') or ''}",
                f"opening_tag={tag}",
                f"cad_ref={_schedule_display_id(identity, prefix='OP')}",
                f"type_mark={type_mark}",
                f"floor_number={floor_number if floor_number is not None else ''}",
                f"span_mm={width:g}",
                f"rev={spec_revision(audit_tag)}",
            ]
            for field in ("width_mm", "height_mm", "sill_height_mm"):
                value = op.get(field)
                source_tags.append(f"{field}={value if value is not None else ''}")
            if kind == "door":
                source_tags.extend((
                    f"swing_status={'source_backed' if swing else 'needs_engineer_input'}",
                    f"hinge_along_wall={swing[0] if swing else ''}",
                    f"swing_direction={swing[1] if swing else ''}",
                ))
            xdata = xdata_strings(*source_tags, audit_tag)
            instance.set_xdata(APPID_SCAFFOLD, xdata)
            add_properties(instance, OPENING_ATTRS, xdata, width, thickness)


class ArchitecturalDetailContributor:
    """Draw room-type plan symbols as an editable preliminary CAD baseline.

    These entities improve plan readability but never become quantity or
    engineering sources. Their XDATA marks that boundary explicitly.
    """

    def __init__(self) -> None:
        self._shapes: list[tuple[Any, ...]] = []

    def _rect(self, x: float, y: float, width: float, height: float) -> None:
        self._shapes.append(("loop", ((x, y), (x + width, y), (x + width, y + height), (x, y + height))))

    def _line(self, start: tuple[float, float], end: tuple[float, float]) -> None:
        self._shapes.append(("line", start, end))

    def _circle(self, center: tuple[float, float], radius: float) -> None:
        self._shapes.append(("circle", center, max(radius, 20.0)))

    def _place(self, msp: Any, kind: str, xdata: list[tuple[int, str]], item_id: str = "") -> int:
        """Insert the collected outline as one movable item with its insertion point at the centre."""
        points = [point for shape, *values in self._shapes for point in (
            values if shape == "line" else values[0] if shape == "loop" else
            [(values[0][0] + side * values[1], values[0][1] + side * values[1]) for side in (-1, 1)])]
        left, right = min(p[0] for p in points), max(p[0] for p in points)
        bottom, top = min(p[1] for p in points), max(p[1] for p in points)
        data = [*xdata, *xdata_strings(
            f"item_type={kind}", f"item_id={item_id}",
            f"width_mm={right - left:g}", f"depth_mm={top - bottom:g}")]
        item = place_symbol(msp, f"SC_A_{kind.upper()}", self._shapes, ((left + right) / 2, (bottom + top) / 2),
                            layer="A-FIXT", xdata=data, sized=True)
        add_properties(item, FURNITURE_ATTRS, data, right - left, top - bottom)
        self._shapes = []
        return 1

    def contribute(
        self,
        msp: Any,
        *,
        room_type: str,
        room_id: str,
        rx: float,
        ry: float,
        rw: float,
        rh: float,
        audit_tag: str,
        door_sweeps: tuple[BaseGeometry, ...] = (),
        fixtures: tuple[dict[str, Any], ...] = (),
        offset_mm: tuple[float, float] = (0.0, 0.0),
    ) -> int:
        normalized = room_type.casefold().replace("-", "_").replace(" ", "_")
        if min(rw, rh) < 900.0:
            return 0
        xdata = xdata_strings(
            "ARCH_DETAIL",
            f"room_id={room_id}",
            f"room_type={normalized}",
            "source_status=derived_preliminary",
            "quantity_source=false",
            audit_tag,
        )
        margin = min(max(min(rw, rh) * 0.08, 120.0), 320.0)
        count = 0
        if fixtures:
            # The plan shows the same frozen bodies as the 3D model of this Run.
            from app.services.generators.arch_furniture_layout import build_room_furniture_layout

            ox, oy = offset_mm
            items: dict[str, list[Any]] = {}
            for piece in build_room_furniture_layout(
                room_id=room_id, room_type=normalized, x_m=(rx - ox) / 1000, y_m=(ry - oy) / 1000,
                width_m=rw / 1000, depth_m=rh / 1000, fixtures=fixtures,
            ):
                # The parts of one fixture, and the burners of one hob, are one item.
                key = piece.fixture_id or (
                    f"{room_id}:cooktop" if piece.category == "cooktop" else piece.item_id)
                items.setdefault(key, []).append(piece)
            for key, pieces in items.items():
                for piece in pieces:
                    x, y = piece.x_m * 1000 + ox, piece.y_m * 1000 + oy
                    w, d = piece.width_m * 1000, piece.depth_m * 1000
                    if piece.shape == "circle":
                        self._circle((x + w / 2, y + d / 2), w / 2)
                    else:
                        self._rect(x, y, w, d)
                fixture = pieces[0].presentation_fixture_type
                count += self._place(msp, fixture or pieces[0].category, xdata if fixture is None else [
                    *xdata, (1000, f"presentation_fixture_type={fixture}")], key)
            return count

        if "bed" in normalized:
            bed_w = min(max(rw * 0.50, 900.0), 1800.0)
            bed_h = min(max(rh * 0.56, 1400.0), 2100.0)
            bx = rx + (rw - bed_w) / 2.0
            by = ry + (rh - bed_h) / 2.0
            self._rect(bx, by, bed_w, bed_h)
            self._line((bx, by + bed_h), (bx + bed_w, by + bed_h))
            pillow_gap = bed_w * 0.08
            pillow_w = (bed_w - pillow_gap * 3.0) / 2.0
            pillow_h = min(360.0, bed_h * 0.18)
            self._rect(bx + pillow_gap, by + bed_h - pillow_h - pillow_gap, pillow_w, pillow_h)
            self._rect(bx + pillow_gap * 2.0 + pillow_w, by + bed_h - pillow_h - pillow_gap, pillow_w, pillow_h)
            count += self._place(msp, "bed", xdata, f"{room_id}:bed")
            return count

        if any(token in normalized for token in ("bath", "toilet", "wc")):
            toilet_xdata = [*xdata, (1000, "presentation_fixture_type=water_closet")]
            shower_xdata = [*xdata, (1000, "presentation_fixture_type=shower")]
            lavatory_xdata = [*xdata, (1000, "presentation_fixture_type=lavatory")]
            zone_w = max(rw - (margin * 2.0), 600.0)
            zone_h = max(rh - (margin * 2.0), 600.0)
            toilet_center = (
                rx + margin + zone_w * 0.22,
                ry + margin + zone_h * 0.28,
            )
            self._circle(toilet_center, min(zone_w, zone_h) * 0.10)
            self._rect(toilet_center[0] - min(zone_w * 0.11, 180.0), toilet_center[1] + min(zone_h * 0.10, 180.0),
                       min(zone_w * 0.22, 360.0), min(zone_h * 0.12, 220.0))
            count += self._place(msp, "water_closet", toilet_xdata, f"{room_id}:water_closet")
            shower_size = min(zone_w * 0.34, zone_h * 0.34, 900.0)
            shower_x = rx + rw - margin - shower_size
            shower_y = ry + margin
            self._rect(shower_x, shower_y, shower_size, shower_size)
            self._line((shower_x, shower_y), (shower_x + shower_size, shower_y + shower_size))
            self._line((shower_x + shower_size, shower_y), (shower_x, shower_y + shower_size))
            count += self._place(msp, "shower", shower_xdata, f"{room_id}:shower")
            vanity_w = min(zone_w * 0.30, 700.0)
            vanity_h = min(zone_h * 0.18, 450.0)
            vanity_x = rx + rw - margin - vanity_w
            vanity_y = ry + rh - margin - vanity_h
            self._rect(vanity_x, vanity_y, vanity_w, vanity_h)
            self._circle((vanity_x + vanity_w / 2.0, vanity_y + vanity_h / 2.0), min(vanity_w, vanity_h) * 0.22)
            count += self._place(msp, "lavatory", lavatory_xdata, f"{room_id}:lavatory")
            return count

        if "kitchen" in normalized:
            counter_depth = min(max(min(rw, rh) * 0.14, 450.0), 650.0)
            horizontal = (rx + margin, ry + rh - margin - counter_depth,
                          max(rw - margin * 2.0, 500.0), counter_depth)
            vertical = (rx + rw - margin - counter_depth, ry + margin,
                        counter_depth, max(rh - margin * 2.0, 500.0))
            reflect_x, reflect_y = False, False
            draw_horizontal, draw_vertical = True, True

            def position(x: float, y: float, width: float, height: float) -> tuple[float, float]:
                return (2 * rx + rw - x - width if reflect_x else x,
                        2 * ry + rh - y - height if reflect_y else y)

            def clears(rect: tuple[float, float, float, float]) -> bool:
                x, y = position(*rect)
                footprint = box(x, y, x + rect[2], y + rect[3])
                return all(not footprint.intersects(sweep) for sweep in door_sweeps)

            if door_sweeps:
                best = (0, False, False, False, False)
                for reflect_x, reflect_y in ((False, False), (True, False), (False, True), (True, True)):
                    clear_horizontal, clear_vertical = clears(horizontal), clears(vertical)
                    score = int(clear_horizontal) + int(clear_vertical)
                    if score > best[0]:
                        best = (score, reflect_x, reflect_y, clear_horizontal, clear_vertical)
                    if score == 2:
                        break
                _score, reflect_x, reflect_y, draw_horizontal, draw_vertical = best
                if not draw_horizontal and not draw_vertical:
                    logger.warning("No preliminary kitchen counter clears the source door sweeps in room %s", room_id)
            if draw_horizontal:
                self._rect(*position(*horizontal), *horizontal[2:])
                count += self._place(msp, "kitchen_counter", xdata, f"{room_id}:counter-h")
            if draw_vertical:
                self._rect(*position(*vertical), *vertical[2:])
                count += self._place(msp, "kitchen_counter", xdata, f"{room_id}:counter-v")
            sink_w = min(max(rw * 0.20, 450.0), 800.0)
            sink_h = counter_depth * 0.58
            sink_x = rx + margin + min(rw * 0.14, 600.0)
            sink_y = ry + rh - margin - counter_depth / 2.0 - sink_h / 2.0
            if draw_horizontal:
                self._rect(*position(sink_x, sink_y, sink_w, sink_h), sink_w, sink_h)
                count += self._place(
                    msp, "kitchen_sink", [*xdata, (1000, "presentation_fixture_type=kitchen_sink")],
                    f"{room_id}:kitchen_sink")
            if not draw_vertical:
                return count
            cook_x = rx + rw - margin - counter_depth / 2.0
            cook_y = ry + margin + min(rh * 0.24, 800.0)
            ring = min(counter_depth * 0.16, 90.0)
            for delta_x, delta_y in (
                (-ring * 1.3, -ring * 1.3),
                (ring * 1.3, -ring * 1.3),
                (-ring * 1.3, ring * 1.3),
                (ring * 1.3, ring * 1.3),
            ):
                self._circle(position(cook_x + delta_x, cook_y + delta_y, 0, 0), ring)
            count += self._place(msp, "cooktop", xdata, f"{room_id}:cooktop")
            return count

        if "living" in normalized or "lounge" in normalized:
            sofa_w = min(max(rw * 0.46, 1200.0), 2400.0)
            sofa_h = min(max(rh * 0.16, 550.0), 850.0)
            self._rect(rx + margin, ry + margin, sofa_w, sofa_h)
            count += self._place(msp, "sofa", xdata, f"{room_id}:sofa")
            table_w = min(max(rw * 0.22, 600.0), 1100.0)
            table_h = min(max(rh * 0.16, 450.0), 800.0)
            self._rect(rx + (rw - table_w) / 2.0, ry + (rh - table_h) / 2.0, table_w, table_h)
            count += self._place(msp, "table", xdata, f"{room_id}:table")
            return count

        if "dining" in normalized:
            table_w = min(max(rw * 0.42, 1000.0), 1800.0)
            table_h = min(max(rh * 0.30, 700.0), 1100.0)
            tx = rx + (rw - table_w) / 2.0
            ty = ry + (rh - table_h) / 2.0
            self._rect(tx, ty, table_w, table_h)
            chair_radius = min(table_h * 0.12, 130.0)
            for center in (
                (tx - margin * 0.45, ty + table_h / 2.0),
                (tx + table_w + margin * 0.45, ty + table_h / 2.0),
                (tx + table_w * 0.30, ty - margin * 0.45),
                (tx + table_w * 0.70, ty - margin * 0.45),
                (tx + table_w * 0.30, ty + table_h + margin * 0.45),
                (tx + table_w * 0.70, ty + table_h + margin * 0.45),
            ):
                self._circle(center, chair_radius)
            count += self._place(msp, "dining_set", xdata, f"{room_id}:dining_set")
            return count

        if any(token in normalized for token in ("parking", "garage", "car")):
            car_w = min(max(rw * 0.52, 1700.0), 2400.0)
            car_h = min(max(rh * 0.62, 3200.0), 4800.0)
            cx = rx + (rw - car_w) / 2.0
            cy = ry + (rh - car_h) / 2.0
            self._rect(cx, cy, car_w, car_h)
            wheel_r = min(car_w * 0.06, 120.0)
            for center in (
                (cx - wheel_r, cy + car_h * 0.24),
                (cx + car_w + wheel_r, cy + car_h * 0.24),
                (cx - wheel_r, cy + car_h * 0.76),
                (cx + car_w + wheel_r, cy + car_h * 0.76),
            ):
                self._circle(center, wheel_r)
            count += self._place(msp, "car", xdata, f"{room_id}:car")
            return count

        if any(token in normalized for token in ("utility", "laundry")):
            from app.services.generators.arch_furniture_layout import utility_counter

            self._rect(*utility_counter(rx, ry, rw, rh, door_sweeps, unit=1000.0))
            count += self._place(msp, "utility_counter", xdata, f"{room_id}:utility_counter")
        return count


class ElectricalContributor:
    """Draw traceable electrical blocks from the shared circuit model."""

    def contribute(
        self,
        msp: Any,
        devices: list[Any],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        floor_number: int,
        drawing_set_hash: str | None = None,
    ) -> None:
        for dev in devices:
            dev_floor = getattr(dev, "floor_number", None)
            if dev_floor is None and isinstance(dev, dict):
                dev_floor = dev.get("floor_number")
            if dev_floor != floor_number and dev_floor is not None:
                continue
            topology_device_id = (
                getattr(dev, "topology_device_id", None)
                if hasattr(dev, "topology_device_id")
                else dev.get("topology_device_id")
            )
            properties = (
                getattr(dev, "properties", {})
                if hasattr(dev, "properties")
                else dev.get("properties", {})
            )
            if topology_device_id or (
                isinstance(properties, dict)
                and properties.get("render_scope") == "electrical_sld"
            ):
                continue

            x_mm = float(
                getattr(dev, "x_mm", 0.0)
                if hasattr(dev, "x_mm")
                else dev.get("x_mm", 0.0)
            )
            y_mm = float(
                getattr(dev, "y_mm", 0.0)
                if hasattr(dev, "y_mm")
                else dev.get("y_mm", 0.0)
            )
            dx = offset_x + x_mm
            dy = offset_y + y_mm

            dev_type = str(
                getattr(dev, "device_type", "")
                if hasattr(dev, "device_type")
                else dev.get("device_type", "")
            )
            dev_id = str(
                getattr(dev, "id", "") if hasattr(dev, "id") else dev.get("id", "")
            )
            dev_label = str(
                getattr(dev, "label", "")
                if hasattr(dev, "label")
                else dev.get("label", "")
            )
            circuit_id = str((
                getattr(dev, "circuit_id", "")
                if hasattr(dev, "circuit_id")
                else dev.get("circuit_id", "")
            ) or "")
            circuit_no = (
                getattr(dev, "circuit_no", None)
                if hasattr(dev, "circuit_no")
                else dev.get("circuit_no")
            )
            phase = str((
                getattr(dev, "phase", "")
                if hasattr(dev, "phase")
                else dev.get("phase", "")
            ) or "")
            breaker_a = (
                getattr(dev, "breaker_a", None)
                if hasattr(dev, "breaker_a")
                else dev.get("breaker_a")
            )
            wire_size_mm2 = (
                getattr(dev, "wire_size_mm2", None)
                if hasattr(dev, "wire_size_mm2")
                else dev.get("wire_size_mm2")
            )
            conductor_count = (
                getattr(dev, "conductor_count", None)
                if hasattr(dev, "conductor_count")
                else dev.get("conductor_count")
            )
            ground_wire_mm2 = (
                getattr(dev, "ground_wire_mm2", None)
                if hasattr(dev, "ground_wire_mm2")
                else dev.get("ground_wire_mm2")
            )
            load_va = (
                getattr(dev, "load_va", None)
                if hasattr(dev, "load_va")
                else dev.get("load_va")
            )
            description = (
                getattr(dev, "description", "")
                if hasattr(dev, "description")
                else dev.get("description", "")
            )
            load_type = (
                getattr(dev, "load_type", "")
                if hasattr(dev, "load_type")
                else dev.get("load_type", "")
            )
            exact_values = {
                name: (
                    getattr(dev, name, None) if hasattr(dev, name) else dev.get(name)
                )
                for name in (
                    "poles",
                    "current_a",
                    "breaker_type",
                    "ic_ka",
                    "demand_factor",
                    "demand_load_va",
                    "wire_label",
                    "conduit_label",
                    "conduit_size_mm",
                    "route_length_m",
                    "voltage_drop_pct",
                    "rcd_type",
                    "requires_rcd",
                )
            }
            source_status = str(
                getattr(dev, "source_status", "needs_data")
                if hasattr(dev, "source_status")
                else dev.get("source_status", "needs_data")
            )
            source_ref = (
                getattr(dev, "source_ref", {})
                if hasattr(dev, "source_ref")
                else dev.get("source_ref", {})
            )
            source_ref = source_ref if isinstance(source_ref, dict) else {}

            # The physical board belongs to the drawing set, not to a branch circuit.
            panel = dev_type == "distribution_panel"
            model_hash = drawing_set_hash if panel else source_ref.get("source_model_hash")
            xdata = xdata_strings(
                "DEVICE",
                f"device_id={dev_id}",
                f"device_tag={dev_label or ''}",
                f"floor_number={floor_number}",
                f"rev={spec_revision(audit_tag)}",
                f"type={dev_type}",
                f"circuit_id={circuit_id}",
                f"circuit_no={circuit_no if circuit_no is not None else ''}",
                f"phase={phase}",
                f"breaker_a={breaker_a if breaker_a is not None else ''}",
                f"wire_size_mm2={wire_size_mm2 if wire_size_mm2 is not None else ''}",
                f"conductor_count={conductor_count if conductor_count is not None else ''}",
                f"ground_wire_mm2={ground_wire_mm2 if ground_wire_mm2 is not None else ''}",
                f"load_va={load_va if load_va is not None else ''}",
                f"description={description if description is not None else ''}",
                f"load_type={load_type if load_type is not None else ''}",
                *(
                    f"{name}={value if value is not None else ''}"
                    for name, value in exact_values.items()
                ),
                f"source_status={source_status}",
                f"source_table={source_ref.get('source_table', '')}",
                f"source_id={source_ref.get('source_id', circuit_id)}",
                f"source_model_hash={model_hash or ''}",
                *(["source_model_kind=scaffold.drawing_set_model/1"] if panel else []),
                audit_tag,
            )

            semantic_source = f"{load_type or ''} {dev_type}".strip().lower()
            if "switch" in dev_type.casefold():
                semantic_type = "switch"
            elif dev_type == "distribution_panel":
                semantic_type = "panel_bus"
            elif "light" in semantic_source:
                semantic_type = "lighting_fixture"
            elif any(token in semantic_source for token in ("recept", "outlet")):
                semantic_type = "outlet"
            elif any(
                token in semantic_source
                for token in ("air_condition", "air condition", "ac_", "a/c")
            ):
                semantic_type = "ac_unit"
            elif "ventilation_fan" in semantic_source:
                semantic_type = "exhaust_fan"
            elif "heater" in semantic_source:
                semantic_type = "water_heater"
            elif "pump" in semantic_source:
                semantic_type = "water_pump"
            elif "ev" in semantic_source:
                semantic_type = "ev_charger"
            elif any(token in semantic_source for token in ("solar", "inverter", "pv")):
                semantic_type = "solar_inverter"
            else:
                semantic_type = "electrical_load"

            layer = "E-LIGHT" if semantic_type == "lighting_fixture" else "E-POWER"
            definition = get_electrical_symbol(semantic_type)
            attributes: dict[str, Any] = {"layer": layer}
            facing = device_inward_normal(properties) if semantic_type in {"outlet", "ac_unit", "exhaust_fan", "panel_bus"} and isinstance(properties, dict) else None
            if facing is not None:
                nx, ny = facing
                attributes["rotation"] = math.degrees(math.atan2(ny, nx)) - 90
                wall_id = properties["host_wall_segment_id"]
                xdata += xdata_strings(f"host_wall_segment_id={wall_id}",
                                       f"wall_inward_normal_xy={nx:g},{ny:g}")
                # Short stroke from the wall side identifies which side the receptacle serves.
                tick = msp.add_line((dx - 188 * nx, dy - 188 * ny), (dx - 88 * nx, dy - 88 * ny),
                                    dxfattribs={"layer": layer})
                tick.set_xdata(APPID_SCAFFOLD, xdata_strings(
                    "EQUIPMENT_WALL_SIDE", f"linked_device_id={dev_id}", f"host_wall_segment_id={wall_id}",
                    audit_tag,
                ))
            symbol = msp.add_blockref(definition.dxf_block_name, (dx, dy), dxfattribs=attributes)
            symbol.set_xdata(
                APPID_SCAFFOLD,
                [*xdata, (1000, f"semantic_type={semantic_type}")],
            )

            add_properties(symbol, DEVICE_ATTRS, xdata, DXF_SYMBOL_UNIT_MM, DXF_SYMBOL_UNIT_MM)
            label_text = dev_label or circuit_id or dev_type.upper()[:4]
            lbl = msp.add_text(label_text, dxfattribs={"layer": layer, "height": 100})
            lbl.set_placement(Vec2(dx + 100, dy + 100))
            lbl.set_xdata(
                APPID_SCAFFOLD,
                [*xdata, (1000, f"semantic_type={semantic_type}")],
            )


class SanitaryContributor:
    """Draw traceable sanitary fixtures and routes from persisted geometry."""

    @staticmethod
    def _rotate_point(
        x: float,
        y: float,
        angle_deg: float,
    ) -> tuple[float, float]:
        angle = math.radians(angle_deg)
        return (
            (x * math.cos(angle)) - (y * math.sin(angle)),
            (x * math.sin(angle)) + (y * math.cos(angle)),
        )

    @staticmethod
    def _callout_launch_positions(
        anchors: list[tuple[str, int, float, float]],
        bus_positions: dict[tuple[str, int], float],
    ) -> dict[tuple[str, int], float]:
        """Separate different source anchors that share one horizontal level."""

        anchors_by_level: dict[float, list[tuple[str, int, float, float]]] = {}
        for anchor in anchors:
            anchors_by_level.setdefault(round(anchor[3], 3), []).append(anchor)

        levels = sorted(anchors_by_level)
        launch_positions: dict[tuple[str, int], float] = {}
        for level_index, level in enumerate(levels):
            level_anchors = anchors_by_level[level]
            anchors_by_source: dict[
                tuple[float, float],
                list[tuple[str, int, float, float]],
            ] = {}
            for anchor in level_anchors:
                anchors_by_source.setdefault(
                    (round(anchor[2], 3), round(anchor[3], 3)),
                    [],
                ).append(anchor)
            source_groups = sorted(
                anchors_by_source.items(),
                key=lambda item: -max(
                    bus_positions[(anchor[0], anchor[1])]
                    for anchor in item[1]
                ),
            )
            if len(source_groups) <= 1:
                continue

            previous_level = levels[level_index - 1] if level_index else None
            next_level = (
                levels[level_index + 1]
                if level_index + 1 < len(levels)
                else None
            )
            lower_span = min(
                20.0,
                (level - previous_level) / 3.0
                if previous_level is not None
                else 20.0,
            )
            upper_span = min(
                20.0,
                (next_level - level) / 3.0
                if next_level is not None
                else 20.0,
            )
            for source_rank, (_source, source_anchors) in enumerate(source_groups):
                fraction = source_rank / (len(source_groups) - 1)
                launch_y = level + upper_span - fraction * (
                    lower_span + upper_span
                )
                for kind, source_index, _x, _y in source_anchors:
                    launch_positions[(kind, source_index)] = launch_y
        return launch_positions

    def _draw_fixture(
        self,
        msp: Any,
        fixture: Any,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        *,
        label_position: tuple[float, float] | None = None,
        leader_bus_x: float | None = None,
        leader_launch_y: float | None = None,
    ) -> None:
        persisted_fixture_id = str(getattr(fixture, "id", ""))
        fixture_id = str(getattr(fixture, "fixture_id", None) or persisted_fixture_id)
        fixture_type = str(getattr(fixture, "fixture_type", "fixture"))
        x = offset_x + float(getattr(fixture, "x_mm", 0.0))
        y = offset_y + float(getattr(fixture, "y_mm", 0.0))
        rotation = float(getattr(fixture, "rotation_deg", 0.0))
        source_ref = getattr(fixture, "source_ref", {})
        source_ref = source_ref if isinstance(source_ref, dict) else {}
        drain_size = getattr(fixture, "drain_size_mm", None)
        supply_size = getattr(fixture, "supply_size_mm", None)
        vent_size = getattr(fixture, "vent_size_mm", None)
        dfu = getattr(fixture, "dfu", None)
        wsfu = getattr(fixture, "wsfu", None)
        slope_label = getattr(fixture, "slope_label", None)
        source_status = str(getattr(fixture, "source_status", "needs_data"))
        presentation = dict(getattr(fixture, "presentation", {}) or {})
        if not presentation:
            raise ValueError(f"Fixture {fixture_id} has no source-resolved footprint")
        angle = math.radians(rotation)
        half_width = (abs(math.cos(angle)) * float(presentation["width_mm"])
                      + abs(math.sin(angle)) * float(presentation["depth_mm"])) / 2.0
        # Match freeze_layout's model reference. A reservation is not an
        # approved installation, and a catalog ID alone is not a model name.
        model = (presentation.get("connection_reference") or {}).get("model")
        profile = str(presentation["profile_id"])
        if model is None and profile.startswith("SCAFFOLD-SAN-RESERVATION/"):
            model = profile.rsplit("/", 1)[1]
        floor_number = getattr(fixture, "floor_number", None)
        # The audit tag carries the exported spec revision before the Run ID.
        revision = spec_revision(audit_tag)
        xdata = xdata_strings(
            "SANITARY_FIXTURE",
            f"model={model or ''}",
            f"floor_number={floor_number if floor_number is not None else ''}",
            f"rev={revision}",
            f"fixture_id={fixture_id}",
            f"display_id={source_ref.get('display_id', '')}",
            f"persisted_fixture_id={persisted_fixture_id}",
            f"fixture_type={fixture_type}",
            f"room_id={getattr(fixture, 'room_id', None) or ''}",
            f"catalog_ref={getattr(fixture, 'catalog_ref', None) or ''}",
            f"drain_size_mm={drain_size if drain_size is not None else ''}",
            f"supply_size_mm={supply_size if supply_size is not None else ''}",
            f"vent_size_mm={vent_size if vent_size is not None else ''}",
            f"dfu={dfu if dfu is not None else ''}",
            f"wsfu={wsfu if wsfu is not None else ''}",
            f"slope_label={slope_label or ''}",
            f"source_status={source_status}",
            f"source_table={source_ref.get('source_table', '')}",
            f"source_id={source_ref.get('source_id', fixture_id)}",
            f"source_model_hash={source_ref.get('source_model_hash', '') or ''}",
            f"footprint_width_mm={presentation['width_mm']}",
            f"footprint_depth_mm={presentation['depth_mm']}",
            f"footprint_profile={presentation['profile_id']}",
            f"footprint_status={presentation['status']}",
            "port_status=source_anchor_only;physical_outlet_needs_engineer_input",
            audit_tag,
        )
        draw_fixture_contours(
            msp, fixture_type=fixture_type, presentation=presentation,
            center=(x, y), rotation_deg=rotation, layer="S-FIXT", xdata=xdata, as_block=True,
        )

        label_parts = [fixture_type.upper()]
        if drain_size is not None:
            label_parts.append(f"DN{float(drain_size):g}")
        supply_type = getattr(fixture, "supply_type", None)
        if supply_type:
            label_parts.append(str(supply_type).upper())
        label = msp.add_text(
            " ".join(label_parts),
            dxfattribs={"layer": "S-TEXT", "height": 100},
        )
        label_x, label_y = label_position or (x + half_width + 100.0, y)
        label.set_placement(Vec2(label_x, label_y))
        label.set_xdata(APPID_SCAFFOLD, xdata)
        if label_position is not None:
            callout_bus_x = leader_bus_x or (label_x - 420.0)
            leader_points = [(x, y)]
            if leader_launch_y is not None and abs(leader_launch_y - y) > 1.0:
                leader_points.append((x, leader_launch_y))
                leader_points.append((callout_bus_x, leader_launch_y))
            else:
                leader_points.append((callout_bus_x, y))
            leader_points.extend(
                (
                    (callout_bus_x, label_y),
                    (label_x - 140.0, label_y),
                )
            )
            leader = msp.add_lwpolyline(
                leader_points,
                dxfattribs={"layer": "S-TEXT"},
            )
            leader.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "SANITARY_FIXTURE_CALLOUT",
                    f"fixture_id={fixture_id}",
                    f"source_status={source_status}",
                    audit_tag,
                ),
            )

    def contribute(
        self,
        msp: Any,
        routes: list[Any],
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        floor_number: int,
        *,
        fixtures: list[Any] | None = None,
    ) -> None:
        floor_fixtures: list[Any] = []
        for fixture in fixtures or []:
            fixture_floor = getattr(fixture, "floor_number", None)
            if fixture_floor is None and isinstance(fixture, dict):
                fixture_floor = fixture.get("floor_number")
            if fixture_floor != floor_number and fixture_floor is not None:
                continue
            floor_fixtures.append(fixture)

        floor_routes: list[Any] = []
        for route in routes:
            if _is_vertical_sanitary_riser(route):
                continue
            route_floor = getattr(route, "floor_number", None)
            if route_floor is None and isinstance(route, dict):
                route_floor = route.get("floor_number")
            if route_floor != floor_number and route_floor is not None:
                continue
            floor_routes.append(route)

        source_points: list[tuple[float, float]] = []
        for fixture in floor_fixtures:
            source_points.append(
                (
                    offset_x + float(getattr(fixture, "x_mm", 0.0)),
                    offset_y + float(getattr(fixture, "y_mm", 0.0)),
                )
            )
        for route in floor_routes:
            vertices = list(
                getattr(route, "vertices", [])
                if hasattr(route, "vertices")
                else route.get("vertices", [])
            )
            for vertex in vertices:
                source_points.append(
                    (
                        offset_x
                        + float(
                            vertex.get("x_mm", 0.0)
                            if isinstance(vertex, dict)
                            else getattr(vertex, "x_mm", 0.0)
                        ),
                        offset_y
                        + float(
                            vertex.get("y_mm", 0.0)
                            if isinstance(vertex, dict)
                            else getattr(vertex, "y_mm", 0.0)
                        ),
                    )
                )

        # Labels are source annotations, but their callout positions are a
        # drafting concern. Fixtures and routes share an ordered note lane and
        # an orthogonal bus outside the plan so leaders do not form a crossing
        # fan across the wet-room geometry.
        callout_y = max((point[1] for point in source_points), default=offset_y) + 200.0
        callout_step = 300.0
        route_points_by_index: dict[int, list[tuple[float, float]]] = {}
        callout_anchors: list[tuple[str, int, float, float]] = []
        for fixture_index, fixture in enumerate(floor_fixtures):
            callout_anchors.append(
                (
                    "fixture",
                    fixture_index,
                    offset_x + float(getattr(fixture, "x_mm", 0.0)),
                    offset_y + float(getattr(fixture, "y_mm", 0.0)),
                )
            )
        for route_index, route in enumerate(floor_routes):
            vertices = list(
                getattr(route, "vertices", [])
                if hasattr(route, "vertices")
                else route.get("vertices", [])
            )
            points = [
                (
                    offset_x
                    + float(
                        vertex.get("x_mm", 0.0)
                        if isinstance(vertex, dict)
                        else getattr(vertex, "x_mm", 0.0)
                    ),
                    offset_y
                    + float(
                        vertex.get("y_mm", 0.0)
                        if isinstance(vertex, dict)
                        else getattr(vertex, "y_mm", 0.0)
                    ),
                )
                for vertex in vertices
            ]
            route_points_by_index[route_index] = points
            if len(points) >= 2:
                midpoint = points[len(points) // 2]
                callout_anchors.append(
                    ("route", route_index, midpoint[0], midpoint[1])
                )
        ordered_anchors = sorted(
            callout_anchors,
            key=lambda row: (-row[3], row[2], row[0], row[1]),
        )
        source_right = max(
            (point[0] for point in source_points),
            default=offset_x,
        )
        lane_step = 60.0
        lane_count = len(ordered_anchors)
        callout_x = source_right + max(1200.0, 500.0 + lane_count * lane_step)
        callout_positions = {
            (kind, source_index): callout_y - lane_index * callout_step
            for lane_index, (kind, source_index, _x, _y) in enumerate(
                ordered_anchors
            )
        }
        callout_bus_positions = {
            (kind, source_index): source_right
            + 100.0
            + (lane_count - lane_index - 1) * lane_step
            for lane_index, (kind, source_index, _x, _y) in enumerate(
                ordered_anchors
            )
        }
        callout_launch_positions = self._callout_launch_positions(
            callout_anchors,
            callout_bus_positions,
        )

        for fixture_index, fixture in enumerate(floor_fixtures):
            self._draw_fixture(
                msp,
                fixture,
                offset_x,
                offset_y,
                audit_tag,
                label_position=(
                    callout_x,
                    callout_positions[("fixture", fixture_index)],
                ),
                leader_bus_x=callout_bus_positions[("fixture", fixture_index)],
                leader_launch_y=callout_launch_positions.get(
                    ("fixture", fixture_index)
                ),
            )

        for route_index, route in enumerate(floor_routes):
            route_floor = getattr(route, "floor_number", None)
            if route_floor is None and isinstance(route, dict):
                route_floor = route.get("floor_number")

            route_type = str(
                getattr(route, "route_type", "")
                if hasattr(route, "route_type")
                else route.get("route_type", "")
            )
            route_id = str(
                getattr(route, "route_id", "")
                if hasattr(route, "route_id")
                else route.get("route_id", "")
            )
            raw_source_route_id = (
                getattr(route, "source_route_id", "")
                if hasattr(route, "source_route_id")
                else route.get("source_route_id", "")
            )
            source_route_id = (
                str(raw_source_route_id) if raw_source_route_id else route_id
            )
            raw_diameter_mm = (
                getattr(route, "diameter_mm", None)
                if hasattr(route, "diameter_mm")
                else route.get("diameter_mm")
            )
            diameter_mm = (
                float(raw_diameter_mm) if raw_diameter_mm is not None else None
            )
            slope_percent = (
                getattr(route, "slope_percent", None)
                if hasattr(route, "slope_percent")
                else route.get("slope_percent")
            )
            source_status = (
                getattr(route, "source_status", None)
                if hasattr(route, "source_status")
                else route.get("source_status")
            )
            raw_material = (
                getattr(route, "material", None)
                if hasattr(route, "material")
                else route.get("material")
            )
            material = str(raw_material or "")
            route_label = (
                getattr(route, "label", None)
                if hasattr(route, "label")
                else route.get("label")
            )
            fixture_id = (
                getattr(route, "fixture_id", None)
                if hasattr(route, "fixture_id")
                else route.get("fixture_id")
            )
            source_ref = (
                getattr(route, "source_ref", {})
                if hasattr(route, "source_ref")
                else route.get("source_ref", {})
            )
            source_ref = source_ref if isinstance(source_ref, dict) else {}
            source_model_hash = str(source_ref.get("source_model_hash") or "")

            pipe_type = canonical_sanitary_pipe_type(route_type)
            layer = "S-VENT" if pipe_type == "VT" else "S-PIPE"
            xdata = xdata_strings(
                "ROUTE",
                f"route_id={source_route_id}",
                f"display_id={source_ref.get('display_id', '')}",
                f"persisted_route_id={route_id}",
                f"type={route_type}",
                f"pipe_type={pipe_type}",
                f"diameter_mm={diameter_mm}",
                f"slope_percent={slope_percent if slope_percent is not None else ''}",
                f"fixture_id={fixture_id or ''}",
                f"material={material}",
                f"direction_label={getattr(route, 'direction_label', None) or ''}",
                f"floor_number={route_floor if route_floor is not None else ''}",
                f"start_floor_number={getattr(route, 'start_floor_number', None) or ''}",
                f"end_floor_number={getattr(route, 'end_floor_number', None) or ''}",
                f"source_status={source_status or 'needs_data'}",
                f"source_table={source_ref.get('source_table', '')}",
                f"source_id={source_ref.get('source_id', source_route_id)}",
                f"source_model_hash={source_model_hash}",
                audit_tag,
            )

            points = route_points_by_index[route_index]
            if len(points) >= 2:
                line = msp.add_lwpolyline(points, dxfattribs={"layer": layer})
                line.set_xdata(APPID_SCAFFOLD, xdata)
                label_parts = [
                    str(route_label or route_type).upper(),
                    f"DN{diameter_mm:g}" if diameter_mm is not None else "",
                ]
                if material:
                    label_parts.append(material.upper())
                if slope_percent is not None:
                    label_parts.append(f"S={float(slope_percent):g}%")
                midpoint = points[len(points) // 2]
                label_y = callout_positions[("route", route_index)]
                text = msp.add_text(
                    " ".join(part for part in label_parts if part),
                    dxfattribs={"layer": "S-TEXT", "height": 100},
                )
                text.set_placement(Vec2(callout_x, label_y))
                text.set_xdata(APPID_SCAFFOLD, xdata)
                callout_bus_x = callout_bus_positions[("route", route_index)]
                launch_y = callout_launch_positions.get(("route", route_index))
                leader_points = [midpoint]
                if launch_y is not None and abs(launch_y - midpoint[1]) > 1.0:
                    leader_points.append((midpoint[0], launch_y))
                    leader_points.append((callout_bus_x, launch_y))
                else:
                    leader_points.append((callout_bus_x, midpoint[1]))
                leader_points.extend(
                    (
                        (callout_bus_x, label_y),
                        (callout_x - 140.0, label_y),
                    )
                )
                leader = msp.add_lwpolyline(
                    leader_points,
                    dxfattribs={"layer": "S-TEXT"},
                )
                leader.set_xdata(
                    APPID_SCAFFOLD,
                    xdata_strings(
                        "SANITARY_ROUTE_CALLOUT",
                        f"route_id={source_route_id}",
                        f"source_status={source_status or 'needs_data'}",
                        audit_tag,
                    ),
                )


class DXFGenerator(BaseGenerator):
    """Generate AutoCAD R2010 DXF floor plans."""

    def document_code(self) -> str:
        return "FLR-PLAN-DXF"

    def document_name(self) -> str:
        return "Floor Plan DXF (AutoCAD)"

    def file_format(self) -> str:
        """Static format hint. Actual format is set on GeneratorResult.file_format.

        Returns ``"dxf"`` as the default. When multi-floor Mode 1 is active,
        :meth:`generate` returns ``GeneratorResult(file_format="zip", ...)``.
        Consumers must use ``result.file_format``, not this method.
        """
        return "dxf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate DXF content with model geometry and paper-space evidence."""
        from app.services.calculators.roof_frame_replay_scope import roof_replay_scope

        with roof_replay_scope():
            return await self._generate_in_replay_scope(input_data)

    async def _generate_in_replay_scope(self, input_data: GeneratorInput) -> GeneratorResult:
        lineage = required_generator_lineage(input_data)
        from app.services.sanitary_fixture_bodies import read_layout

        fixtures_by_room: dict[str, list[dict[str, Any]]] = {}
        for row in read_layout(input_data.spec_json.get("sanitary_layout"), str(input_data.design_run_id),
                               input_data.calc_results.get("sanitary")):
            fixtures_by_room.setdefault(_wall_key(row["room_id"]), []).append(row)
        if input_data.export_id is None:
            raise ValueError(
                "GeneratorInput.export_id is required for verifiable DXF generation"
            )
        project_code = input_data.project_code
        spec_version = input_data.spec_version
        design_run_id = input_data.design_run_id
        export_id = input_data.export_id

        audit_tag = build_audit_tag(
            project_code,
            spec_version,
            design_run_id,
            export_id,
        )
        orientation = extract_orientation(input_data.spec_json)

        # 1. Gather floor layout data
        floors = []
        if input_data.dxf_composition and input_data.dxf_composition.floors:
            floors = input_data.dxf_composition.floors
        else:
            floor_layouts = self._build_floor_layouts(input_data)
            from app.services.generators.base import DXFFloorInput

            for layout in floor_layouts:
                f_rooms = []
                for room in layout.rooms:
                    f_rooms.append(
                        {
                            "id": room.room_id,
                            "name": room.name,
                            "type": room.room_type,
                            "room_type": room.room_type,
                            "width_m": room.width,
                            "length_m": room.length,
                            "area_m2": room.area_m2,
                            "x": room.x,
                            "y": room.y,
                        }
                    )
                floors.append(
                    DXFFloorInput(
                        floor_id=layout.floor_id,
                        floor_number=layout.floor_number,
                        level_z_mm=float((layout.floor_number - 1) * 3000.0),
                        footprint=[],
                        rooms=f_rooms,
                        wall_segments=[],
                        openings=[],
                    )
                )

        dxf_mode = input_data.spec_json.get("dxf_composition_mode", "mode_1")

        if not floors:
            raise ValueError(
                "FLR-PLAN-DXF requires at least one source floor with room geometry"
            )

        # Renderer gate: validate and fingerprint the complete source handoff
        # before any DXF entity is emitted. The renderer consumes this model;
        # it does not repair invalid geometry or invent source lineage.
        drawing_set_model = build_drawing_set_model(
            input_data,
            floors_override=floors,
        )
        drawing_set_payload = drawing_set_model.to_payload()
        opening_marks_by_id = _opening_schedule_tags(input_data)
        gap_review = review_source_gaps(input_data, drawing_set_payload)
        sanitary_presentation = (
            build_sanitary_schedule_presentation(drawing_set_payload)
            if dxf_mode != "mode_2" and (
                drawing_set_payload["composition"].get("fixtures")
                or drawing_set_payload["composition"].get("routes")
            ) else None
        )
        cad_package_contract = build_cad_package_contract(
            drawing_set_model,
            orientation=orientation,
            orientation_source_status=orientation_source_status_from_spec(
                input_data.spec_json
            ),
            lineage_override={
                **lineage,
                "export_id": str(export_id),
                "spec_version": str(input_data.spec_version),
            },
            sanitary_presentation=sanitary_presentation,
            gap_review=gap_review,
        )
        cad_package_payload = cad_package_contract.to_payload()
        calculation_truth_audit = build_calculation_truth_audit(
            input_data.calc_results
            if isinstance(input_data.calc_results, dict)
            else {}
        )
        electrical_topology: ElectricalTopologyModel | None = None
        panel_schedule: PanelScheduleModel | None = None
        ledger = (
            input_data.house_ledger if isinstance(input_data.house_ledger, dict) else {}
        )
        electrical_sources = [
            input_data.calc_results.get("electrical"),
            ledger.get("electrical"),
        ]
        has_circuit_authority = any(
            isinstance(source, dict)
            and any(
                isinstance(source.get(key), list) and bool(source.get(key))
                for key in ("circuits", "circuit_loads", "panel_schedule")
            )
            for source in electrical_sources
        )
        if (
            has_circuit_authority
            and input_data.dxf_composition
            and any(
                device.circuit_id or device.topology_device_id
                for device in input_data.dxf_composition.devices
            )
        ):
            electrical_topology, panel_schedule = build_electrical_models(input_data)
        electrical_topology_payload = (
            electrical_topology.to_payload()
            if electrical_topology is not None
            else None
        )
        panel_schedule_payload = panel_schedule.to_payload() if panel_schedule is not None else None
        panel_presentation = (
            build_panel_presentation(panel_schedule_payload, input_data.project_name)
            if panel_schedule_payload is not None and dxf_mode != "mode_2" else None
        )
        if panel_presentation is not None:
            cad_package_contract = with_panel_schedule_pages(cad_package_contract, panel_presentation)
        cad_package_contract = with_electrical_source_gaps(
            cad_package_contract, electrical_topology_payload,
        )
        if dxf_mode != "mode_2" and any(plan.file_name == "M-COOLING.dxf" for plan in system_plans(input_data)):
            # The package holds the cooling drawing of this Run, so its list of missing work must not name HVAC.
            cad_package_contract = replace(cad_package_contract, unsupported_capabilities=tuple(
                name for name in cad_package_contract.unsupported_capabilities if name != "HVAC"))
        cad_package_payload = cad_package_contract.to_payload()

        captions: list[_FloorRoomCaption] = []
        # Mode 1 always carries its DXF files and machine-readable proofs in a
        # ZIP package, including one-floor projects. A raw physical DXF is only
        # the explicitly requested Mode 2 contract.
        if len(floors) <= 1 and dxf_mode == "mode_2":
            asm = CompositeAssembler()
            floor = floors[0]
            object_counter = 0
            architectural_detail_entity_count = 0

            min_x, min_y, max_x, max_y = _floor_bounds_mm(floor)
            total_w = max_x - min_x
            total_h = max_y - min_y
            source_bounds = (min_x, min_y, max_x, max_y)
            drawing_scale = select_floor_plan_drawing_scale(
                source_bounds, viewport_width_mm=A3_DRAWING_VIEWPORT_WIDTH_MM,
                viewport_height_mm=A3_DRAWING_VIEWPORT_HEIGHT_MM,
            )
            paper_bounds = _sheet_model_bounds(source_bounds, drawing_scale)

            grid_axes = _plan_grid_axes(section_grid_sources(input_data.spec_json), source_bounds)
            self._draw_grid(
                asm.msp, grid_axes, total_w, total_h, min_x, min_y, audit_tag, source_origin=(min_x, min_y),
            )
            self._draw_floor_plan_label(
                asm.msp,
                floor.floor_number,
                len(floors),
                total_w,
                total_h,
                min_x,
                min_y,
                audit_tag,
            )
            if floor.wall_segments:
                WallContributor().contribute(
                    asm.msp,
                    floor.wall_segments,
                    floor.openings,
                    0.0,
                    0.0,
                    audit_tag,
                )
            door_sweeps = architectural_door_sweeps(floor.openings, floor.wall_segments, 0.0, 0.0)
            for room in floor.rooms:
                object_counter += 1
                architectural_detail_entity_count += self._draw_room(
                    asm.msp,
                    room,
                    object_counter,
                    0.0,
                    0.0,
                    audit_tag,
                    draw_wall_outline=not floor.wall_segments,
                    drawing_scale=drawing_scale,
                    grid_x_positions=tuple(x for _name, x in grid_axes[0]),
                    captions=captions,
                    door_sweeps_by_room=door_sweeps,
                    fixtures_by_room=fixtures_by_room,
                )
            self._draw_floor_dimensions(
                asm.msp,
                min_x,
                min_y,
                max_x,
                max_y,
                floor.floor_number,
                audit_tag,
                drawing_scale,
                floor,
            )

            if floor.openings:
                OpeningContributor().contribute(
                    asm.msp,
                    floor.openings,
                    floor.wall_segments,
                    0.0,
                    0.0,
                    audit_tag,
                    floor_number=floor.floor_number,
                    marks=opening_marks_by_id,
                )

            # Draw electrical devices and sanitary routes if present
            if input_data.dxf_composition:
                if input_data.dxf_composition.devices:
                    ElectricalContributor().contribute(
                        asm.msp,
                        input_data.dxf_composition.devices,
                        0.0,
                        0.0,
                        audit_tag,
                        floor.floor_number,
                        drawing_set_hash=drawing_set_model.model_hash,
                    )
                if (
                    input_data.dxf_composition.routes
                    or input_data.dxf_composition.fixtures
                ):
                    SanitaryContributor().contribute(
                        asm.msp,
                        input_data.dxf_composition.routes,
                        0.0,
                        0.0,
                        audit_tag,
                        floor.floor_number,
                        fixtures=input_data.dxf_composition.fixtures,
                    )

            _fit_floor_room_names(asm.msp, captions, drawing_scale)
            self._draw_north_arrow(
                asm.msp,
                total_w,
                total_h,
                min_x,
                min_y,
                orientation,
                audit_tag,
                site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
            )

            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                1,
                design_run_id,
                export_id,
                paper_bounds,
                drawing_scale,
                floor.floor_number,
                frozen_layers=_LEGACY_FLOOR_PLAN_FROZEN_LAYERS,
            )
            auxiliary_sheets = self._draw_auxiliary_views(
                asm,
                input_data,
                [floor],
                audit_tag,
                design_run_id,
                export_id,
                orientation,
                start_offset_x=paper_bounds[2] + 5000.0,
                include_roof=True,
                include_site=True,
                electrical_topology=electrical_topology,
            )
            asm.add_anchor(
                (0.0, 0.0),
                audit_tag,
                floor.floor_number,
                lineage["project_id"],
                lineage["spec_id"],
                str(design_run_id),
                str(export_id),
            )

            self._finalize_auxiliary_sld(
                asm, input_data, auxiliary_sheets, audit_tag, design_run_id, export_id)
            content = asm.write_buffer(input_data=input_data)

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": 1,
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{drawing_scale}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "circulation": _floor_circulation_evidence(floor),
                "auxiliary_sheet_count": len(auxiliary_sheets),
                "auxiliary_sheets": auxiliary_sheets,
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

        elif dxf_mode == "mode_2":
            # Mode 2: Combined Side-by-side DXF in one drawing file
            asm = CompositeAssembler()
            object_counter = 0
            architectural_detail_entity_count = 0
            offset_x = 0.0
            mode_2_floor_bounds = [_floor_bounds_mm(floor) for floor in floors]
            combined_width = sum(
                max_x - min_x for min_x, _min_y, max_x, _max_y in mode_2_floor_bounds
            ) + (max(len(floors) - 1, 0) * 5000.0)
            combined_height = max(
                max_y - min_y for _min_x, min_y, _max_x, max_y in mode_2_floor_bounds
            )
            combined_bounds = (0.0, 0.0, combined_width, combined_height)
            drawing_scale = select_floor_plan_drawing_scale(
                combined_bounds, viewport_width_mm=A3_DRAWING_VIEWPORT_WIDTH_MM,
                viewport_height_mm=A3_DRAWING_VIEWPORT_HEIGHT_MM,
            )
            paper_bounds = _sheet_model_bounds(combined_bounds, drawing_scale)

            for floor, floor_bounds in zip(
                floors,
                mode_2_floor_bounds,
                strict=True,
            ):
                min_x, min_y, max_x, max_y = floor_bounds
                total_w = max_x - min_x
                total_h = max_y - min_y
                floor_offset_x = offset_x - min_x
                floor_offset_y = -min_y

                grid_axes = _plan_grid_axes(section_grid_sources(input_data.spec_json), floor_bounds)
                self._draw_grid(
                    asm.msp, grid_axes, total_w, total_h, offset_x, 0.0, audit_tag, source_origin=(min_x, min_y),
                )
                self._draw_floor_plan_label(
                    asm.msp,
                    floor.floor_number,
                    len(floors),
                    total_w,
                    total_h,
                    offset_x,
                    0.0,
                    audit_tag,
                )
                if floor.wall_segments:
                    WallContributor().contribute(
                        asm.msp,
                        floor.wall_segments,
                        floor.openings,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                    )
                door_sweeps = architectural_door_sweeps(
                    floor.openings, floor.wall_segments, floor_offset_x, floor_offset_y,
                )
                for room in floor.rooms:
                    object_counter += 1
                    architectural_detail_entity_count += self._draw_room(
                        asm.msp,
                        room,
                        object_counter,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                        draw_wall_outline=not floor.wall_segments,
                        drawing_scale=drawing_scale,
                        door_sweeps_by_room=door_sweeps,
                        fixtures_by_room=fixtures_by_room,
                        grid_x_positions=tuple(x + floor_offset_x for _name, x in grid_axes[0]),
                        captions=captions,
                    )
                self._draw_floor_dimensions(
                    asm.msp,
                    offset_x,
                    0.0,
                    offset_x + total_w,
                    total_h,
                    floor.floor_number,
                    audit_tag,
                    drawing_scale,
                    floor,
                )

                if floor.openings:
                    OpeningContributor().contribute(
                        asm.msp,
                        floor.openings,
                        floor.wall_segments,
                        floor_offset_x,
                        floor_offset_y,
                        audit_tag,
                        floor_number=floor.floor_number,
                        marks=opening_marks_by_id,
                    )

                if input_data.dxf_composition:
                    if input_data.dxf_composition.devices:
                        ElectricalContributor().contribute(
                            asm.msp,
                            input_data.dxf_composition.devices,
                            floor_offset_x,
                            floor_offset_y,
                            audit_tag,
                            floor.floor_number,
                            drawing_set_hash=drawing_set_model.model_hash,
                        )
                    if (
                        input_data.dxf_composition.routes
                        or input_data.dxf_composition.fixtures
                    ):
                        SanitaryContributor().contribute(
                            asm.msp,
                            input_data.dxf_composition.routes,
                            floor_offset_x,
                            floor_offset_y,
                            audit_tag,
                            floor.floor_number,
                            fixtures=input_data.dxf_composition.fixtures,
                        )

                self._draw_north_arrow(
                    asm.msp, total_w, total_h, offset_x, 0.0, orientation, audit_tag,
                    site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
                )

                asm.add_anchor(
                    (offset_x, 0.0),
                    audit_tag,
                    floor.floor_number,
                    lineage["project_id"],
                    lineage["spec_id"],
                    str(design_run_id),
                    str(export_id),
                )

                # Offset next floor: width + 5000mm spacing gap
                offset_x += total_w + 5000.0

            _fit_floor_room_names(asm.msp, captions, drawing_scale)
            auxiliary_sheets = self._draw_auxiliary_views(
                asm,
                input_data,
                floors,
                audit_tag,
                design_run_id,
                export_id,
                orientation,
                start_offset_x=paper_bounds[2] + 5000.0,
                include_roof=True,
                include_site=True,
                electrical_topology=electrical_topology,
            )
            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                len(floors),
                design_run_id,
                export_id,
                paper_bounds,
                drawing_scale,
                0,
                frozen_layers=_LEGACY_FLOOR_PLAN_FROZEN_LAYERS,
            )
            self._finalize_auxiliary_sld(
                asm, input_data, auxiliary_sheets, audit_tag, design_run_id, export_id)
            content = asm.write_buffer(input_data=input_data)

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{drawing_scale}",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "circulation": [
                    {
                        "floor_number": floor.floor_number,
                        **_floor_circulation_evidence(floor),
                    }
                    for floor in floors
                ],
                "auxiliary_sheet_count": len(auxiliary_sheets),
                "auxiliary_sheets": auxiliary_sheets,
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="dxf",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

        else:
            # Mode 1 Default: Zipped package of separate floor files
            zip_buffer = io.BytesIO()
            file_manifests: list[dict[str, Any]] = []
            legacy_floor_bytes: dict[int, bytes] = {}
            object_counter = 0
            architectural_detail_entity_count = 0
            auxiliary_sheet_count = 0
            lowest_floor_number = min(floor.floor_number for floor in floors)
            highest_floor_number = max(floor.floor_number for floor in floors)

            drawing_set_model_json = json.dumps(
                drawing_set_payload,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            drawing_set_validation_json = json.dumps(
                drawing_set_model.validation.to_payload(),
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            drawing_set_source_map_json = json.dumps(
                drawing_set_model.source_map,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            electrical_topology_json = (
                json.dumps(
                    electrical_topology_payload,
                    indent=2,
                    sort_keys=True,
                ).encode("utf-8")
                if electrical_topology_payload is not None
                else None
            )
            drawing_set_proofs = {
                "model": "proofs/drawing_set_model.json",
                "validation": "proofs/drawing_set_validation.json",
                "source_map": "proofs/drawing_set_source_map.json",
            }
            drawing_set_proof_hashes = {
                "model": hashlib.sha256(drawing_set_model_json).hexdigest(),
                "validation": hashlib.sha256(drawing_set_validation_json).hexdigest(),
                "source_map": hashlib.sha256(drawing_set_source_map_json).hexdigest(),
            }
            cad_package_contract_json = json.dumps(
                cad_package_payload,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            cad_truth_manifest_json = json.dumps(
                cad_package_contract.truth_manifest.to_payload(),
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            standards_report_json = json.dumps(
                standards_registry_payload(),
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            engineering_gaps_payload = {
                "schema": "scaffold.engineering_gaps/1",
                "gaps": [
                    {
                        "file_name": discipline["file_name"],
                        **gap,
                    }
                    for discipline in cad_package_payload["files"]
                    for gap in discipline["gaps"]
                ],
                "not_generated": cad_package_payload["not_generated"],
                "unsupported_capabilities": cad_package_payload[
                    "unsupported_capabilities"
                ],
                # A closed code moves here with its evidence and assumptions. It is never dropped silently.
                **({"evidence_review": gap_review.to_payload()}
                   if gap_review.resolved or gap_review.narrowed or gap_review.withheld else {}),
            }
            engineering_gaps_json = json.dumps(
                engineering_gaps_payload,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            cad_cross_artifact_trace = build_cad_cross_artifact_trace(
                cad_package_contract,
                drawing_set_payload,
            )
            panel_schedule_json = (
                json.dumps(panel_schedule_payload, indent=2, sort_keys=True).encode("utf-8")
                if panel_schedule_payload is not None else None
            )
            cad_cross_artifact_trace_json = json.dumps(
                cad_cross_artifact_trace,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            assumptions_and_gaps_pdf = build_assumptions_and_gaps_pdf(
                cad_package_contract,
                engineering_gaps_payload,
            )
            cad_support_assets, cad_support_asset_manifest = (
                load_cad_support_assets()
            )
            font_profile = load_cad_font_profile()
            font_profile_json = json.dumps(font_profile.to_payload(), sort_keys=True).encode("utf-8")
            calculation_truth_audit_json = json.dumps(
                calculation_truth_audit,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            cad_contract_proofs = {
                "package_contract": "proofs/cad_package_contract.json",
                "truth_manifest": "proofs/cad_truth_manifest.json",
                "standards_report": "proofs/standards_report.json",
                "engineering_gaps": "proofs/engineering_gaps.json",
                "calculation_truth_audit": "proofs/calculation_truth_audit.json",
            }
            cad_contract_hashes = {
                "package_contract": hashlib.sha256(
                    cad_package_contract_json
                ).hexdigest(),
                "truth_manifest": hashlib.sha256(
                    cad_truth_manifest_json
                ).hexdigest(),
                "standards_report": hashlib.sha256(
                    standards_report_json
                ).hexdigest(),
                "engineering_gaps": hashlib.sha256(
                    engineering_gaps_json
                ).hexdigest(),
                "calculation_truth_audit": hashlib.sha256(
                    calculation_truth_audit_json
                ).hexdigest(),
            }

            with zipfile.ZipFile(
                zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED
            ) as zf:
                from app.services.generators.roof_member_search_proof import (
                    PROOF_MEMBER,
                    build_member_search_proof,
                )

                member_search_proof = build_member_search_proof(
                    input_data.spec_json.get("architecture_geometry"), drawing_set_payload["lineage"],
                )
                member_search_bytes = (json.dumps(member_search_proof, indent=2, allow_nan=False).encode("utf-8")
                                       if member_search_proof is not None else None)
                if member_search_bytes is not None:
                    zf.writestr(PROOF_MEMBER, member_search_bytes)
                zf.writestr(
                    drawing_set_proofs["model"],
                    drawing_set_model_json,
                )
                zf.writestr(
                    cad_contract_proofs["package_contract"],
                    cad_package_contract_json,
                )
                zf.writestr(
                    cad_contract_proofs["truth_manifest"],
                    cad_truth_manifest_json,
                )
                zf.writestr(
                    cad_contract_proofs["standards_report"],
                    standards_report_json,
                )
                zf.writestr(
                    cad_contract_proofs["engineering_gaps"],
                    engineering_gaps_json,
                )
                zf.writestr(
                    cad_contract_proofs["calculation_truth_audit"],
                    calculation_truth_audit_json,
                )
                zf.writestr(
                    "cross-artifact-trace.json",
                    cad_cross_artifact_trace_json,
                )
                zf.writestr("standards-report.json", standards_report_json)
                zf.writestr(
                    "assumptions-and-gaps.pdf",
                    assumptions_and_gaps_pdf,
                )
                for package_path, asset_bytes in cad_support_assets.items():
                    zf.writestr(package_path, asset_bytes)
                for package_path, asset_bytes in font_profile.package_assets().items():
                    zf.writestr(package_path, asset_bytes)
                zf.writestr(PROFILE_MEMBER, font_profile_json)
                zf.writestr(CAD_README_MEMBER, cad_readme(has_dwg=False))
                zf.writestr(
                    drawing_set_proofs["validation"],
                    drawing_set_validation_json,
                )
                zf.writestr(
                    drawing_set_proofs["source_map"],
                    drawing_set_source_map_json,
                )
                if electrical_topology_json is not None:
                    zf.writestr(
                        "proofs/electrical_topology_model.json",
                        electrical_topology_json,
                    )
                if panel_schedule_json is not None:
                    zf.writestr("proofs/panel_schedule_model.json", panel_schedule_json)
                for floor in floors:
                    asm = CompositeAssembler()

                    min_x, min_y, max_x, max_y = _floor_bounds_mm(floor)
                    total_w = max_x - min_x
                    total_h = max_y - min_y
                    source_bounds = (min_x, min_y, max_x, max_y)
                    visual_bounds = floor_plan_visual_bounds(source_bounds, floor_number=floor.floor_number,
                        stair_sources=input_data.dxf_composition.stair_sources if input_data.dxf_composition else ())
                    drawing_scale = select_floor_plan_drawing_scale(
                        visual_bounds, viewport_width_mm=A3_DRAWING_VIEWPORT_WIDTH_MM,
                        viewport_height_mm=A3_DRAWING_VIEWPORT_HEIGHT_MM,
                    )
                    paper_bounds = _sheet_model_bounds(visual_bounds, drawing_scale)
                    raw_status = (
                        getattr(
                            input_data.dxf_composition, "source_status", "needs_data"
                        )
                        if input_data.dxf_composition
                        else "needs_data"
                    )
                    normalized_status = _normalize_source_status(raw_status)

                    grid_axes = _plan_grid_axes(section_grid_sources(input_data.spec_json), source_bounds)
                    self._draw_grid(
                        asm.msp, grid_axes, total_w, total_h, min_x, min_y, audit_tag, source_origin=(min_x, min_y),
                    )
                    self._draw_floor_plan_label(
                        asm.msp,
                        floor.floor_number,
                        len(floors),
                        total_w,
                        total_h,
                        min_x,
                        min_y,
                        audit_tag,
                    )
                    if floor.wall_segments:
                        WallContributor().contribute(
                            asm.msp,
                            floor.wall_segments,
                            floor.openings,
                            0.0,
                            0.0,
                            audit_tag,
                        )
                    dim_source_entries = []
                    floor_detail_entity_count = 0
                    door_sweeps = architectural_door_sweeps(floor.openings, floor.wall_segments, 0.0, 0.0)
                    captions = []
                    for room in floor.rooms:
                        object_counter += 1
                        floor_detail_entity_count += self._draw_room(
                            asm.msp,
                            room,
                            object_counter,
                            0.0,
                            0.0,
                            audit_tag,
                            draw_wall_outline=not floor.wall_segments,
                            drawing_scale=drawing_scale,
                            door_sweeps_by_room=door_sweeps,
                            fixtures_by_room=fixtures_by_room,
                            grid_x_positions=tuple(x for _name, x in grid_axes[0]),
                            captions=captions,
                        )
                        # Build dim_source_map entry using same object_counter as _draw_dimensions
                        room_name = str(_item_value(room, "name", "")).strip()
                        if not room_name:
                            raise ValueError(
                                f"Room {_item_value(room, 'id', '')} has no source name"
                            )
                        source_points = _room_boundary_points_mm(room)
                        source_x = [point[0] for point in source_points]
                        source_y = [point[1] for point in source_points]
                        width_m = (max(source_x) - min(source_x)) / 1000.0
                        length_m = (max(source_y) - min(source_y)) / 1000.0
                        room_source_path = f"dxf_composition.floors[{floor.floor_number}].rooms[{object_counter}]"
                        dim_source_entries.append(
                            {
                                "dim_id": f"room-{object_counter}-width",
                                "source": "brief",
                                "source_path": f"{room_source_path}.width_m",
                                "entity_type": "room",
                                "entity_name": room_name,
                                "axis": "width",
                                "value_m": width_m,
                                "expected_mm": width_m * 1000.0,
                                "tolerance_mm": 1.0,
                                "source_status": normalized_status,
                                "discipline": "architecture",
                            }
                        )
                        dim_source_entries.append(
                            {
                                "dim_id": f"room-{object_counter}-length",
                                "source": "brief",
                                "source_path": f"{room_source_path}.length_m",
                                "entity_type": "room",
                                "entity_name": room_name,
                                "axis": "length",
                                "value_m": length_m,
                                "expected_mm": length_m * 1000.0,
                                "tolerance_mm": 1.0,
                                "source_status": normalized_status,
                                "discipline": "architecture",
                            }
                        )

                    dim_source_entries.extend(
                        self._draw_floor_dimensions(
                            asm.msp,
                            min_x,
                            min_y,
                            max_x,
                            max_y,
                            floor.floor_number,
                            audit_tag,
                            drawing_scale,
                            floor,
                        )
                    )

                    if floor.openings:
                        OpeningContributor().contribute(
                            asm.msp,
                            floor.openings,
                            floor.wall_segments,
                            0.0,
                            0.0,
                            audit_tag,
                            floor_number=floor.floor_number,
                            marks=opening_marks_by_id,
                        )

                    if input_data.dxf_composition:
                        source_floors = {row.floor_number: row for row in input_data.dxf_composition.floors}
                        for shaft in input_data.dxf_composition.stair_sources:
                            draw_stair_plan(
                                asm.msp, shaft, floor_number=floor.floor_number,
                                bottom_level_mm=source_floors[shaft["bottom_floor_number"]].level_z_mm,
                                top_level_mm=source_floors[shaft["top_floor_number"]].level_z_mm,
                                drawing_scale=drawing_scale, audit_tag=audit_tag,
                            )
                        if input_data.dxf_composition.devices:
                            ElectricalContributor().contribute(
                                asm.msp,
                                input_data.dxf_composition.devices,
                                0.0,
                                0.0,
                                audit_tag,
                                floor.floor_number,
                                drawing_set_hash=drawing_set_model.model_hash,
                            )
                        if (
                            input_data.dxf_composition.routes
                            or input_data.dxf_composition.fixtures
                        ):
                            SanitaryContributor().contribute(
                                asm.msp,
                                input_data.dxf_composition.routes,
                                0.0,
                                0.0,
                                audit_tag,
                                floor.floor_number,
                                fixtures=input_data.dxf_composition.fixtures,
                            )

                    _fit_floor_room_names(asm.msp, captions, drawing_scale)
                    self._draw_north_arrow(
                        asm.msp,
                        total_w,
                        total_h,
                        min_x,
                        min_y,
                        orientation,
                        audit_tag,
                        site_boundary=input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
                    )

                    # Validate actual ink against the shared source-selected
                    # PDF/DXF scale; never silently shrink a delivered viewport.
                    floor_plan_entities = [
                        entity
                        for entity in asm.msp
                        if str(entity.dxf.get("layer", ""))
                        not in _LEGACY_FLOOR_PLAN_FROZEN_LAYERS
                    ]
                    rendered_extents = bbox.extents(
                        floor_plan_entities,
                        fast=True,
                    )
                    if not rendered_extents.has_data:
                        raise ValueError(
                            f"Floor {floor.floor_number} has no rendered CAD extents"
                        )
                    rendered_bounds = (
                        float(rendered_extents.extmin.x),
                        float(rendered_extents.extmin.y),
                        float(rendered_extents.extmax.x),
                        float(rendered_extents.extmax.y),
                    )
                    _validate_rendered_bounds_fit_scale(
                        rendered_bounds,
                        drawing_scale,
                    )
                    paper_bounds = rendered_bounds

                    self._draw_paper_space(
                        asm.doc,
                        input_data,
                        audit_tag,
                        1,
                        design_run_id,
                        export_id,
                        paper_bounds,
                        drawing_scale,
                        floor.floor_number,
                        frozen_layers=_LEGACY_FLOOR_PLAN_FROZEN_LAYERS,
                    )

                    auxiliary_sheets = self._draw_auxiliary_views(
                        asm,
                        input_data,
                        [floor],
                        audit_tag,
                        design_run_id,
                        export_id,
                        orientation,
                        start_offset_x=paper_bounds[2] + 5000.0,
                        include_roof=floor.floor_number == highest_floor_number,
                        include_site=floor.floor_number == lowest_floor_number,
                        include_electrical=(floor.floor_number == lowest_floor_number),
                        electrical_topology=electrical_topology,
                        include_sanitary=(
                            floor.floor_number == lowest_floor_number
                            or (
                                input_data.dxf_composition is not None
                                and any(
                                    _requires_per_floor_riser_sheet(route)
                                    for route in input_data.dxf_composition.routes
                                )
                            )
                        ),
                        building_floors=floors,
                        include_sections=(floor.floor_number == lowest_floor_number),
                        include_elevations=(floor.floor_number == lowest_floor_number),
                    )
                    auxiliary_sheet_count += len(auxiliary_sheets)
                    dim_source_entries.extend(entry for sheet in auxiliary_sheets
                        for entry in sheet.get("dimension_sources", []))
                    asm.add_anchor(
                        (0.0, 0.0),
                        audit_tag,
                        floor.floor_number,
                        lineage["project_id"],
                        lineage["spec_id"],
                        str(design_run_id),
                        str(export_id),
                    )

                    # Discipline composition consumes source views, not another
                    # export's fitted paper glyphs and imported font resources.
                    legacy_floor_bytes[floor.floor_number] = asm.write_buffer(input_data=input_data)
                    self._finalize_auxiliary_sld(
                        asm, input_data, auxiliary_sheets, audit_tag, design_run_id, export_id)
                    floor_dxf_bytes = asm.write_buffer(input_data=input_data)
                    file_path = f"dxf/floor-{floor.floor_number}.dxf"
                    zf.writestr(file_path, floor_dxf_bytes)

                    # sha256
                    sha256_hash = hashlib.sha256(floor_dxf_bytes).hexdigest()

                    # Write dim_source_map proof file
                    dim_map_data = {
                        "schema": "scaffold.dim_source_map/1",
                        "floor_number": floor.floor_number,
                        "design_run_id": str(design_run_id),
                        "dim_count": len(dim_source_entries),
                        "entries": dim_source_entries,
                    }
                    dim_map_json = json.dumps(dim_map_data, indent=2).encode("utf-8")
                    dim_map_path = (
                        f"proofs/dim_source_map_floor-{floor.floor_number}.json"
                    )
                    zf.writestr(dim_map_path, dim_map_json)
                    dim_map_sha = hashlib.sha256(dim_map_json).hexdigest()

                    # Write dim_label_map proof file (D3)
                    dim_label_json, dim_label_sha = build_dim_label_map(
                        dim_source_entries
                    )
                    dim_label_path = (
                        f"proofs/dim_label_map_floor-{floor.floor_number}.json"
                    )
                    zf.writestr(dim_label_path, dim_label_json)

                    file_manifests.append(
                        {
                            "floor_number": floor.floor_number,
                            "dxf_file": file_path,
                            "sha256": sha256_hash,
                            "bytes": len(floor_dxf_bytes),
                            "source_status": normalized_status,
                            "drawing_scale": f"1:{drawing_scale}",
                            "architectural_detail_entity_count": floor_detail_entity_count,
                            "architectural_detail_source_status": "derived_preliminary",
                            "circulation": _floor_circulation_evidence(floor),
                            "auxiliary_sheets": auxiliary_sheets,
                            "source_status_by_discipline": _floor_discipline_source_status(
                                input_data,
                                floor.floor_number,
                                normalized_status,
                            ),
                            "proofs": {
                                "dim_source_map": dim_map_path,
                                "dim_label_map": dim_label_path,
                            },
                            "proof_hashes": {
                                "dim_source_map": dim_map_sha,
                                "dim_label_map": dim_label_sha,
                            },
                        }
                    )
                    architectural_detail_entity_count += floor_detail_entity_count

                discipline_artifacts = build_discipline_dxf_artifacts(
                    legacy_floor_bytes=legacy_floor_bytes,
                    package_contract=cad_package_contract,
                    drawing_set_payload=drawing_set_payload,
                    electrical_topology=electrical_topology_payload,
                    panel_presentation=panel_presentation,
                    sanitary_presentation=sanitary_presentation,
                    input_data=input_data,
                    audit_tag=audit_tag,
                    assembler_factory=CompositeAssembler,
                    draw_paper_space=self._draw_paper_space,
                )
                for discipline_artifact in discipline_artifacts:
                    zf.writestr(
                        discipline_artifact.file_name,
                        discipline_artifact.content,
                    )
                started = time.perf_counter()
                system_drawings = build_system_drawings(
                    input_data, audit_tag=audit_tag, orientation=orientation, assembler_factory=CompositeAssembler,
                    draw_paper_space=self._draw_paper_space, draw_north=self._draw_north_arrow,
                )
                logger.info("Draw %d system plans elapsed=%.3fs", len(system_drawings), time.perf_counter() - started)
                for system_drawing in system_drawings:
                    zf.writestr(system_drawing.file_name, system_drawing.content)

                # Write manifest.json — aligned with DXF Composition Spec v2 §5.1.1
                building_id_str = (
                    str(input_data.dxf_composition.building_id)
                    if input_data.dxf_composition
                    else str(design_run_id)
                )
                manifest: dict[str, Any] = {
                    "schema": MANIFEST_SCHEMA,
                    "project_id": lineage["project_id"],
                    "spec_id": lineage["spec_id"],
                    "spec_version": input_data.spec_version,
                    "design_run_id": str(design_run_id),
                    "building_id": building_id_str,
                    "export_id": str(export_id),
                    "audit_tag": audit_tag,
                    "floor_count": len(floors),
                    "composition_mode": "per_floor",
                    "generated_at": render_source_time().isoformat(),
                    "drawing_set": {
                        "schema": drawing_set_model.schema,
                        "model_hash": drawing_set_model.model_hash,
                        "source_status": drawing_set_model.source_status,
                        "validation_status": (drawing_set_model.validation.status),
                        "proofs": drawing_set_proofs,
                        "proof_hashes": drawing_set_proof_hashes,
                    },
                    **({"roof_member_search": {
                        "schema": member_search_proof["schema"], "proof": PROOF_MEMBER,
                        "sha256": hashlib.sha256(member_search_bytes).hexdigest(),
                    }} if member_search_proof is not None and member_search_bytes is not None else {}),
                    "cad_package_contract": {
                        "schema": cad_package_payload["schema"],
                        "drawing_model_hash": cad_package_payload[
                            "drawing_model_hash"
                        ],
                        "delivery_status": "DISCIPLINE_PACKAGE_GENERATED_NEEDS_EVIDENCE",
                        "target_files": [
                            item["file_name"] for item in cad_package_payload["files"]
                        ],
                        "discipline_files": [
                            artifact.manifest_payload()
                            for artifact in discipline_artifacts
                        ],
                        "not_generated": cad_package_payload["not_generated"],
                        "required_package_files": cad_package_payload[
                            "required_package_files"
                        ],
                        "support_files": cad_support_asset_manifest,
                        "font_profile": {
                            "profile_id": font_profile.to_payload()["profile_id"],
                            "proof": PROFILE_MEMBER,
                            "sha256": hashlib.sha256(font_profile_json).hexdigest(),
                        },
                        "proofs": cad_contract_proofs,
                        "proof_hashes": cad_contract_hashes,
                    },
                    "calculation_truth": {
                        "truth_status": calculation_truth_audit["truth_status"],
                        "authority_status": calculation_truth_audit[
                            "authority_status"
                        ],
                        "final_status": calculation_truth_audit["final_status"],
                        "proof": cad_contract_proofs["calculation_truth_audit"],
                        "sha256": cad_contract_hashes[
                            "calculation_truth_audit"
                        ],
                    },
                    "electrical_topology": (
                        {
                            "schema": electrical_topology_payload["schema"],
                            "model_hash": electrical_topology_payload["model_hash"],
                            "proof": "proofs/electrical_topology_model.json",
                            "sha256": hashlib.sha256(
                                electrical_topology_json or b""
                            ).hexdigest(),
                            "device_count": len(
                                electrical_topology_payload.get("devices", [])
                            ),
                            "connection_count": len(
                                electrical_topology_payload.get("connections", [])
                            ),
                        }
                        if electrical_topology_payload is not None
                        else None
                    ),
                    "floors": file_manifests,
                    "panel_schedule": (
                        {
                            "schema": panel_schedule_payload["schema"],
                            "model_hash": panel_schedule_payload["model_hash"],
                            "proof": "proofs/panel_schedule_model.json",
                            "sha256": hashlib.sha256(panel_schedule_json or b"").hexdigest(),
                            "circuit_count": len(panel_schedule_payload["circuits"]),
                        } if panel_schedule_payload is not None else None
                    ),
                    "auxiliary_sheet_count": auxiliary_sheet_count,
                    **({"system_drawings": [drawing.record for drawing in system_drawings]} if system_drawings else {}),
                }
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))

            # Write cross_artifact_verdict.json (D5) — must read back from buffer
            # after closing the write context
            written_bytes = zip_buffer.getvalue()
            with zipfile.ZipFile(io.BytesIO(written_bytes), "r") as zf_read:
                bundle = {n: zf_read.read(n) for n in zf_read.namelist()}
            from app.services.calculators.roof_frame_replay_scope import (
                roof_replay_scope,
            )

            with roof_replay_scope():
                scorecard_data = build_auxiliary_sheet_scorecards(manifest, bundle)
            scorecard_path = "proofs/drawing_sheet_scorecards.json"
            scorecard_bytes = json.dumps(
                scorecard_data,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            manifest["sheet_scorecards"] = {
                "schema": scorecard_data["schema"],
                "proof": scorecard_path,
                "sha256": hashlib.sha256(scorecard_bytes).hexdigest(),
                "sheet_count": scorecard_data["sheet_count"],
                "local_verdict": scorecard_data["local_verdict"],
                "final_verdict": scorecard_data["final_verdict"],
            }
            bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")
            bundle[scorecard_path] = scorecard_bytes
            discipline_truth_data = build_discipline_cad_truth_report(
                manifest,
                bundle,
            )
            discipline_truth_path = "proofs/cad_discipline_truth.json"
            discipline_truth_bytes = json.dumps(
                discipline_truth_data,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            truth_passed = discipline_truth_data["verdict"] == "PASS"
            manifest["cad_truth_gate"] = {
                "schema": discipline_truth_data["schema"],
                "proof": discipline_truth_path,
                "sha256": hashlib.sha256(discipline_truth_bytes).hexdigest(),
                "truth_score": discipline_truth_data["truth_score"],
                "verdict": discipline_truth_data["verdict"],
            }
            manifest["cad_package_contract"]["delivery_status"] = (
                "DISCIPLINE_PACKAGE_TRUTH_VERIFIED_NEEDS_DRAFTING_NATIVE_HUMAN_LIVE"
                if truth_passed
                else "DISCIPLINE_PACKAGE_TRUTH_FAILED"
            )
            semantic_scores = [
                float(row["semantic_presence_score"])
                for row in scorecard_data.get("scorecards", [])
            ]
            semantic_score = min(semantic_scores) if semantic_scores else None
            semantic_gate = (
                CadGateResult.pass_(
                    "semantic_presence",
                    score=semantic_score,
                    evidence_refs=(scorecard_path,),
                )
                if scorecard_data["semantic_presence_verdict"] in {
                    "PASS",
                    "NOT_APPLICABLE",
                }
                else CadGateResult.fail(
                    "semantic_presence",
                    *semantic_failure_reasons(
                        scorecard_data, gap_review=gap_review, design_run_id=str(design_run_id),
                    ),
                    score=semantic_score,
                    evidence_refs=(scorecard_path,),
                )
            )
            truth_gate = (
                CadGateResult.pass_(
                    "truth",
                    score=100.0,
                    evidence_refs=(discipline_truth_path,),
                )
                if truth_passed
                else CadGateResult.fail(
                    "truth",
                    *discipline_truth_data["errors"],
                    score=float(discipline_truth_data["truth_score"]),
                    evidence_refs=(discipline_truth_path,),
                )
            )
            acceptance_data = aggregate_cad_acceptance(
                semantic_presence=semantic_gate,
                truth=truth_gate,
                drafting_sheets=(),
                native=None,
                human=None,
            ).to_payload()
            acceptance_path = "proofs/cad_acceptance_verdict.json"
            acceptance_bytes = json.dumps(
                acceptance_data,
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            manifest["cad_acceptance"] = {
                "schema": acceptance_data["schema"],
                "proof": acceptance_path,
                "sha256": hashlib.sha256(acceptance_bytes).hexdigest(),
                "verdict": acceptance_data["verdict"],
                "blocking_gates": acceptance_data["blocking_gates"],
            }
            bundle["manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")
            bundle[discipline_truth_path] = discipline_truth_bytes
            bundle[acceptance_path] = acceptance_bytes
            verdict_data = build_cross_artifact_verdict(manifest, bundle)
            bundle["proofs/cross_artifact_verdict.json"] = json.dumps(verdict_data, indent=2).encode("utf-8")
            finalize_cad_inventory(bundle, manifest)
            # Re-open ZIP, re-write everything plus the verdict
            final_buf = io.BytesIO()
            with zipfile.ZipFile(
                final_buf, "w", compression=zipfile.ZIP_DEFLATED
            ) as zf_out:
                for name, data in bundle.items():
                    write_archive_member(zf_out, name, data)

            content = final_buf.getvalue()

            source_status_raw = (
                getattr(input_data.dxf_composition, "source_status", None)
                if input_data.dxf_composition
                else None
            )
            metadata = {
                "layer_count": len(CANONICAL_LAYER_SPECS),
                "layer_names": [layer.name for layer in CANONICAL_LAYER_SPECS],
                "legacy_layers": sorted(LEGACY_LAYER_NAMES),
                "object_count": object_counter,
                "architectural_detail_entity_count": architectural_detail_entity_count,
                "architectural_detail_source_status": "derived_preliminary",
                "floor_count": len(floors),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": "per_floor",
                "orientation": orientation,
                "source_status": _normalize_source_status(source_status_raw),
                "drawing_set_model_hash": drawing_set_model.model_hash,
                "drawing_set_validation_status": (drawing_set_model.validation.status),
                "drawing_set_source_entry_count": (
                    drawing_set_model.source_map["entry_count"]
                ),
                "auxiliary_sheet_count": auxiliary_sheet_count,
                "auxiliary_sheets": [
                    sheet
                    for floor_manifest in file_manifests
                    for sheet in floor_manifest["auxiliary_sheets"]
                ],
                "sheet_scorecards_local_verdict": scorecard_data["local_verdict"],
                "sheet_scorecards_semantic_presence_verdict": scorecard_data[
                    "semantic_presence_verdict"
                ],
                "sheet_scorecards_final_verdict": scorecard_data["final_verdict"],
                "cad_package_delivery_status": (
                    manifest["cad_package_contract"]["delivery_status"]
                ),
                "cad_truth_gate_verdict": discipline_truth_data["verdict"],
                "cad_truth_score": discipline_truth_data["truth_score"],
                "cad_acceptance_verdict": acceptance_data["verdict"],
                "calculation_truth_status": calculation_truth_audit[
                    "truth_status"
                ],
                "calculation_authority_status": calculation_truth_audit[
                    "authority_status"
                ],
            }

            return GeneratorResult(
                document_code=self.document_code(),
                document_name=self.document_name(),
                file_format="zip",
                content=content,
                file_size_bytes=len(content),
                metadata=metadata,
            )

    def _build_floor_layouts(self, input_data: GeneratorInput) -> list[Any]:
        arch_data = input_data.calc_results.get("architecture", {})
        arch_rooms = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []
        area_by_name = {
            str(room.get("name", "")).casefold(): safe_float(room.get("area_m2"), 0.0)
            for room in arch_rooms
            if isinstance(room, dict)
        }

        floors: dict[str, dict[str, Any]] = {}
        for room in input_data.rooms:
            floor_number = safe_int(room.get("floor_number"), 0)
            floor_id = room.get("floor_id")
            room_id = room.get("id")
            if floor_number <= 0 or floor_id is None or room_id is None:
                raise ValueError(
                    "FLR-PLAN-DXF fallback rooms require floor_number, "
                    "floor_id, and room id lineage"
                )
            floor_key = str(floor_id)
            floor_entry = floors.setdefault(
                floor_key,
                {
                    "floor_id": coerce_uuid(floor_id, "floor"),
                    "floor_name": str(
                        room.get("floor_name") or f"Floor {floor_number}"
                    ),
                    "floor_number": floor_number,
                    "rooms": [],
                },
            )
            width_m = safe_float(room.get("width_m"), 0.0)
            length_m = safe_float(room.get("length_m"), 0.0)
            name = str(room.get("name") or "").strip()
            if width_m <= 0 or length_m <= 0 or not name:
                raise ValueError(
                    f"Room {room_id} requires a source name and positive dimensions"
                )
            room_area = safe_float(
                room.get("area_m2"),
                area_by_name.get(name.casefold(), width_m * length_m),
            )
            if room_area <= 0:
                room_area = area_by_name.get(name.casefold(), width_m * length_m)
            floor_entry["rooms"].append(
                {
                    "id": coerce_uuid(room_id, f"{floor_key}:room"),
                    "name": name,
                    "width_m": width_m,
                    "length_m": length_m,
                    "area_m2": room_area,
                    "type": str(room.get("type") or room.get("room_type") or "unknown"),
                }
            )

        floor_entries = sorted(
            floors.values(),
            key=lambda floor: (
                safe_int(floor.get("floor_number"), 1),
                str(floor.get("floor_name", "")),
            ),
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

    def _draw_grid(
        self,
        msp: Any,
        axes: tuple[PlanAxes, PlanAxes],
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        *,
        source_origin: tuple[float, float],
    ) -> None:
        """Draw the named reference axes of one floor, not a 1 m mesh."""
        # Separate the horizontal and vertical axis bubbles at each corner.
        # A 100 mm tail made the A/3 bubbles overlap after projection to paper.
        extension = PLAN_GRID_EXTENSION_MM
        shift = (offset_x - source_origin[0], offset_y - source_origin[1])
        rows = [
            (name, (x + shift[0], offset_y - extension), (x + shift[0], offset_y + total_h + extension), True)
            for name, x in axes[0]
        ] + [
            (name, (offset_x - extension, y + shift[1]), (offset_x + total_w + extension, y + shift[1]), False)
            for name, y in axes[1]
        ]
        for name, start, end, vertical in rows:
            line = msp.add_line(start, end, dxfattribs={"layer": "A-GRID"})
            xdata = xdata_strings("GRID", f"axis={name}", audit_tag)
            line.set_xdata(APPID_SCAFFOLD, xdata)
            centre = end if vertical else start
            head = place_symbol(msp, "SC_A_GRID_HEAD", [("circle", centre, 120.0)], centre,
                                layer="A-GRID", xdata=xdata)
            add_grid_label(head, name)

    def _draw_floor_plan_label(
        self,
        msp: Any,
        floor_number: int,
        floor_count: int,
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
    ) -> None:
        """Put the canonical sheet meaning in editable modelspace geometry."""
        title = floor_plan_drawing_title(floor_number, floor_count)
        label = msp.add_text(
            title,
            dxfattribs={"layer": "A-ANNO", "height": 180.0},
        )
        label.set_placement(
            Vec2(offset_x + (total_w / 2.0), offset_y + total_h + 150.0),
            align=TextEntityAlignment.MIDDLE_CENTER,
        )
        label.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "DRAWING_TITLE",
                f"floor={floor_number}",
                f"floor_count={floor_count}",
                audit_tag,
            ),
        )

    def _draw_room(
        self,
        msp: Any,
        room: Any,
        object_counter: int,
        offset_x: float,
        offset_y: float,
        audit_tag: str,
        *,
        draw_wall_outline: bool,
        drawing_scale: int,
        grid_x_positions: tuple[float, ...],
        captions: list[_FloorRoomCaption] | None = None,
        door_sweeps_by_room: dict[str, list[BaseGeometry]] | None = None,
        fixtures_by_room: dict[str, list[dict[str, Any]]] | None = None,
    ) -> int:
        source_points = _room_boundary_points_mm(room)
        points = [
            Vec2(offset_x + point[0], offset_y + point[1]) for point in source_points
        ]
        min_x = min(point.x for point in points)
        min_y = min(point.y for point in points)
        max_x = max(point.x for point in points)
        max_y = max(point.y for point in points)
        rx = min_x
        ry = min_y
        rw = max_x - min_x
        rh = max_y - min_y
        if rw <= 0.01 or rh <= 0.01:
            raise ValueError(
                f"Room {_item_value(room, 'id', '')} has degenerate geometry"
            )

        room_id = _item_value(
            room,
            "room_id",
            _item_value(room, "id", ""),
        )
        room_name = str(_item_value(room, "name", "Room"))
        room_type = str(
            _item_value(
                room,
                "room_type",
                _item_value(room, "type", "unknown"),
            )
        )
        area_m2 = safe_float(_item_value(room, "area_m2", 0.0), 0.0)
        if area_m2 <= 0.0:
            area_m2 = (rw * rh) / 1_000_000.0
        xdata = xdata_strings(
            "ROOM",
            f"object-{object_counter}",
            f"room_id={room_id}",
            f"name={room_name}",
            f"type={room_type}",
            audit_tag,
        )

        if draw_wall_outline:
            wall = msp.add_lwpolyline(
                points,
                close=True,
                dxfattribs={"layer": "A-WALL"},
            )
            wall.set_xdata(APPID_SCAFFOLD, xdata)
        area = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
        area.set_xdata(APPID_SCAFFOLD, xdata)

        source_room_label = room_name or room_type.replace("_", " ").title()
        room_label = _room_label_for_width(source_room_label, room_type, rw)
        normalized_room_type = room_type.casefold().replace("-", "_").replace(" ", "_")
        compact_room = (
            normalized_room_type
            in {
                "bathroom",
                "kitchen",
                "utility",
            }
            or min(rw, rh) < 2500.0
        )
        available_label_width = max(rw - (620.0 if compact_room else 480.0), 240.0)
        estimated_character_width = max(len(room_label), 1) * 0.62
        compact_name_cap = 120.0 if normalized_room_type == "bathroom" else 150.0
        name_height = min(
            compact_name_cap if compact_room else 210.0,
            max(90.0, available_label_width / estimated_character_width),
        )
        name_text = msp.add_text(
            room_label,
            dxfattribs={"layer": "A-ROOM", "height": name_height},
        )
        area_label = f"{area_m2:.1f} m2"
        area_height = min(170.0, max(100.0, name_height * 0.72))
        annotation_width = max(
            len(room_label) * name_height,
            len(area_label) * area_height,
        )
        label_x = _room_annotation_x(
            room_min_x=rx,
            room_width=rw,
            annotation_width=annotation_width,
            grid_x_positions=grid_x_positions,
            drawing_scale=drawing_scale,
        )
        if normalized_room_type == "bathroom":
            # Sanitary callouts originate at each wet-room fixture and leave
            # through the upper/right coordination lane. Keep the room label
            # in the lower-left clear zone at a legible 1:50 paper height.
            bottom_inset = min(max(rh * 0.10, 500.0), max(rh - 300.0, 300.0))
            label_y = ry + bottom_inset
        elif compact_room:
            # Compact wet/service rooms frequently straddle the middle grid
            # axis. Keep the annotation block inside the room and at least a
            # practical plotting clearance below its upper boundary.
            top_inset = min(max(520.0, rh * 0.12), max(rh * 0.4, 220.0))
            label_y = ry + rh - top_inset
        else:
            top_inset = min(max(rh * 0.08, 220.0), 340.0)
            label_y = ry + rh - top_inset
        name_text.set_placement(
            Vec2(label_x, label_y),
            align=TextEntityAlignment.LEFT,
        )
        name_text.set_xdata(APPID_SCAFFOLD, xdata)

        area_text = msp.add_text(
            area_label,
            dxfattribs={
                "layer": "A-ROOM",
                "height": area_height,
            },
        )
        area_text.set_placement(
            Vec2(label_x, label_y - max(170.0, name_height * 1.2)),
            align=TextEntityAlignment.LEFT,
        )
        area_text.set_xdata(APPID_SCAFFOLD, xdata)
        if captions is not None:
            captions.append(_FloorRoomCaption(
                Polygon([(point.x, point.y) for point in points]), source_room_label, name_text, area_text,
            ))
        detail_count = ArchitecturalDetailContributor().contribute(
            msp,
            room_type=room_type,
            room_id=str(room_id),
            rx=rx,
            ry=ry,
            rw=rw,
            rh=rh,
            audit_tag=audit_tag,
            door_sweeps=tuple((door_sweeps_by_room or {}).get(_wall_key(room_id), ())),
            fixtures=tuple((fixtures_by_room or {}).get(_wall_key(room_id), ())),
            offset_mm=(offset_x, offset_y),
        )
        self._draw_dimensions(
            msp,
            rx,
            ry,
            rw,
            rh,
            room,
            offset_x,
            offset_y,
            object_counter,
            audit_tag,
            drawing_scale,
        )
        return detail_count

    def _draw_dimensions(
        self,
        msp: Any,
        rx: float,
        ry: float,
        rw: float,
        rh: float,
        room: Any,
        offset_x: float,
        offset_y: float,
        object_counter: int = 0,
        audit_tag: str = "",
        drawing_scale: int = DEFAULT_DRAWING_SCALE,
    ) -> None:
        dim_offset = 300.0
        dim_dimstyle = f"SCAFFOLD-DIM-PLAN-1-{drawing_scale}"
        room_width_dim_id = f"room-{object_counter}-width"
        room_length_dim_id = f"room-{object_counter}-length"
        p1 = (rx, ry + rh)
        p2 = (rx + rw, ry + rh)
        d = msp.add_aligned_dim(
            p1,
            p2,
            distance=dim_offset,
            dimstyle=dim_dimstyle,
            dxfattribs={"layer": "A-DIMS"},
        )
        d.render()
        d.dimension.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings("DIM", f"dim_id={room_width_dim_id}", audit_tag),
        )

        p3 = (rx, ry)
        p4 = (rx, ry + rh)
        d2 = msp.add_aligned_dim(
            p3,
            p4,
            distance=dim_offset,
            dimstyle=dim_dimstyle,
            dxfattribs={"layer": "A-DIMS"},
        )
        d2.render()
        d2.dimension.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings("DIM", f"dim_id={room_length_dim_id}", audit_tag),
        )

    def _draw_floor_dimensions(
        self,
        msp: Any,
        min_x: float,
        min_y: float,
        max_x: float,
        max_y: float,
        floor_number: int,
        audit_tag: str,
        drawing_scale: int,
        floor: Any,
    ) -> list[dict[str, Any]]:
        """Draw overall footprint dimensions and return their source proof rows."""
        width_mm = max_x - min_x
        length_mm = max_y - min_y
        if width_mm <= 0 or length_mm <= 0:
            raise ValueError(
                f"Floor {floor_number} requires positive overall dimensions"
            )
        dimstyle = f"SCAFFOLD-DIM-PLAN-1-{drawing_scale}"
        dimension_specs = (
            (
                f"floor-{floor_number}-overall-width",
                (min_x, max_y),
                (max_x, max_y),
                max(PLAN_OVERALL_DIMENSION_OFFSET_MM,
                    PLAN_OVERALL_DIMENSION_TOP_OFFSET_PAPER_MM * drawing_scale),
                "width",
                width_mm,
            ),
            (
                f"floor-{floor_number}-overall-length",
                (min_x, min_y),
                (min_x, max_y),
                PLAN_OVERALL_DIMENSION_OFFSET_MM,
                "length",
                length_mm,
            ),
        )
        proof_rows: list[dict[str, Any]] = []
        for dim_id, point_a, point_b, distance, axis, value_mm in dimension_specs:
            dimension = msp.add_aligned_dim(
                point_a,
                point_b,
                distance=distance,
                dimstyle=dimstyle,
                dxfattribs={"layer": "A-DIMS"},
            )
            dimension.render()
            dimension.dimension.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings("DIM", f"dim_id={dim_id}", audit_tag),
            )
            proof_rows.append(
                {
                    "dim_id": dim_id,
                    "source": "persisted_geometry",
                    "source_path": _floor_bounds_source_path(floor, axis),
                    "derivation": "coordinate_extrema:max-min",
                    "entity_type": "floor",
                    "entity_name": f"Floor {floor_number}",
                    "axis": axis,
                    "value_m": value_mm / 1000.0,
                    "expected_mm": value_mm,
                    "tolerance_mm": 1.0,
                    "source_status": "preliminary",
                    "discipline": "architecture",
                }
            )
        return proof_rows

    def _draw_north_arrow(
        self,
        msp: Any,
        total_w: float,
        total_h: float,
        offset_x: float,
        offset_y: float,
        orientation: str,
        audit_tag: str,
        *, site_boundary: DXFSiteBoundaryInput | None = None,
    ) -> None:
        rotation = resolve_drawing_orientation(orientation, site_boundary).north_arrow_deg
        angle = math.radians(rotation)
        size = 800.0
        # Keep the orientation symbol outside the room footprint. Placing it at
        # an arbitrary percentage of the plan caused it to land inside narrow
        # hallways and bathrooms when the Brief changed.
        x = offset_x + total_w + 1200.0
        y = offset_y + max(1200.0, total_h - 1200.0)
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)
        heads = [(tip[0] + math.cos(head_angle) * size * 0.35, tip[1] + math.sin(head_angle) * size * 0.35)
                 for head_angle in (angle + math.radians(150), angle - math.radians(150))]
        # N stays upright, so the finished bearing is part of the symbol.
        place_symbol(msp, "SC_A_NORTH", [
            ("line", (x, y), tip), *(("line", tip, head) for head in heads),
            ("text", "N", (tip[0], tip[1] + 250), 300., "Standard"),
        ], (x, y), layer="X-NORT", xdata=xdata_strings("NORTH", f"orientation={orientation}", audit_tag), sized=True)

    def _draw_auxiliary_views(
        self,
        asm: CompositeAssembler,
        input_data: GeneratorInput,
        floors: list[Any],
        audit_tag: str,
        design_run_id: uuid.UUID,
        export_id: uuid.UUID,
        orientation: str,
        *,
        start_offset_x: float,
        include_roof: bool,
        include_site: bool,
        include_sanitary: bool = True,
        include_electrical: bool = True,
        building_floors: list[Any] | None = None,
        include_sections: bool = True,
        include_elevations: bool = True,
        electrical_topology: ElectricalTopologyModel | None = None,
    ) -> list[dict[str, Any]]:
        """Add source-driven auxiliary views and matching paper layouts."""

        composition = input_data.dxf_composition
        summaries: list[dict[str, Any]] = []
        views: list[ArchitecturalSheetView] = []
        roof_plot = None
        roof_policy = None
        cursor_x = start_offset_x + 75_000.0
        aux_view_gap_mm = 80_000.0
        ceiling_height_m = (
            _spec_number(input_data.spec_json, "architecture", "ceiling_height_m")
            or _spec_number(input_data.spec_json, "program", "ceiling_height_m")
            or _spec_number(input_data.spec_json, "engineering", "ceiling_height_m")
        )

        if include_electrical and electrical_topology is not None:
            electrical_view = draw_electrical_sld_view(
                asm.msp,
                electrical_topology,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            views.append(electrical_view)
            cursor_x = electrical_view.bounds[2] + aux_view_gap_mm

        for floor in floors:
            view = draw_reflected_ceiling_view(
                asm.msp,
                floor,
                composition.devices if composition else [],
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                ceiling_height_m=ceiling_height_m,
                stair_sources=composition.stair_sources if composition else [],
            )
            if view is not None:
                views.append(view)
                cursor_x = view.bounds[2] + aux_view_gap_mm

        if include_sanitary:
            sanitary_view = draw_sanitary_riser_view(
                asm.msp,
                composition.routes if composition else [],
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
            )
            if sanitary_view is not None:
                views.append(sanitary_view)
                cursor_x = sanitary_view.bounds[2] + aux_view_gap_mm

        if include_roof:
            from app.services.calculators.roof_fitted_joints import frame_context

            view = draw_roof_plan_view(
                asm.msp,
                composition.roof if composition else None,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                frame_context=frame_context(composition) if composition is not None else None,
            )
            if view is not None:
                from app.services.calculators.roof_connection_welds import (
                    has_connection_note_source,
                )

                if composition and composition.roof and any(
                    "drainage_hydraulics" in (plane.get("properties") or {})
                    or has_connection_note_source(
                        (plane.get("properties") or {}).get("frame_analysis"),
                        (plane.get("properties") or {}).get("structure_bearings"),
                    )
                    for plane in composition.roof.planes
                ):
                    roof_entities = _select_layout_entities(asm.doc, view.layout_name)
                    roof_policy = hip_rainwater_viewport_policy(composition.roof.planes)
                    roof_scale = roof_policy.preferred_scale if roof_policy else _select_drawing_scale(view.bounds)
                    fitted_bounds, roof_plot = _normalize_text_for_scale(
                        roof_entities, f"1:{roof_scale}", viewport_policy=roof_policy,
                        sheet_context=f"{view.layout_name} ({OUTLET_CAPACITY_MARKER})",
                        model_kind=view.model_kind,
                    )
                    view = replace(view, bounds=fitted_bounds)
                views.append(view)
                cursor_x = view.bounds[2] + aux_view_gap_mm

        if include_site and floors:
            ground_floor = min(floors, key=lambda floor: floor.floor_number)
            view = draw_site_plan_view(
                asm.msp,
                composition.site_boundary if composition else None,
                ground_floor,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                orientation=orientation,
                preserve_frozen_annotations=bool(
                    input_data.spec_json.get("architecture_geometry")
                    and not input_data.spec_json.get("civil_method_version")
                ),
            )
            if view is not None:
                views.append(view)
                cursor_x = view.bounds[2] + aux_view_gap_mm

        whole_building_floors = building_floors or floors
        from app.services.calculators.roof_fitted_joints import assessed_roofs
        from app.services.generators.stair_presentation import (
            section_stair_body_sources,
        )

        assessed = assessed_roofs(composition) if include_sections or include_elevations else {}
        from app.services.generators.roof_material_presentation import (
            frozen_parapet_solids,
        )

        from app.services.generators.terrace_projection import terrace_parts

        guards = terrace_parts(input_data.spec_json) if (include_sections or include_elevations) and composition else []
        parapets = frozen_parapet_solids(input_data) if (include_sections or include_elevations) and composition else []
        if include_sections and composition and composition.section_lines:
            from app.services.generators.elevation_material_sheets import ground_level
            from app.services.generators.floor_plan_pdf_generator import compile_plan_scene

            ground_scene = compile_plan_scene(input_data)
            section_views = draw_section_views(
                asm.msp,
                whole_building_floors,
                composition.roof,
                composition.footings,
                composition.section_lines,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                stair_shafts=composition.stair_sources,
                frame_reports=assessed,
                beam_sources=section_framing_sources(input_data.spec_json),
                outside_ground_mm=None if ground_scene is None else ground_level(ground_scene),
                stair_body_sources=section_stair_body_sources(input_data),
                grid_sources=section_grid_sources(input_data.spec_json),
                parapet_solids=parapets,
                guards=guards,
                foundation_sources=section_foundation_sources(input_data.spec_json),
                dimension_grids=section_dimension_grids(input_data.spec_json),
            )
            views.extend(section_views)
            if section_views:
                cursor_x = section_views[-1].bounds[2] + aux_view_gap_mm

        if include_elevations and composition:
            from app.services.generators.elevation_material_sheets import entry_scene

            elevation_views = draw_elevation_views(
                asm.msp,
                whole_building_floors,
                composition.roof,
                offset_x=cursor_x,
                offset_y=0.0,
                audit_tag=audit_tag,
                front_orientation=orientation,
                site_boundary=composition.site_boundary,
                stair_shafts=composition.stair_sources,
                frame_reports=assessed,
                parapet_solids=parapets,
                guards=guards,
                entry_scene=entry_scene(input_data),
            )
            views.extend(elevation_views)

        occupied_right = start_offset_x
        for view in views:
            roof_solution = roof_plot if view.model_kind == "roof_plan" else None
            drawing_scale = roof_solution.scale if roof_solution else _select_drawing_scale(view.bounds)
            entities = _select_layout_entities(asm.doc, view.layout_name)
            if view.model_kind == "building_elevation":
                # Final-font lanes can enlarge bounds; converge within supported scales.
                for _ in PLAN_DRAWING_SCALES:
                    _fit_elevation_presentation(entities, drawing_scale)
                    extents = bbox.extents(entities, fast=False)
                    fitted_bounds = (min(view.bounds[0], extents.extmin.x), min(view.bounds[1], extents.extmin.y),
                                     max(view.bounds[2], extents.extmax.x), max(view.bounds[3], extents.extmax.y))
                    selected_scale = max(drawing_scale, _select_drawing_scale(fitted_bounds))
                    view = replace(view, bounds=fitted_bounds)
                    if selected_scale == drawing_scale:
                        break
                    drawing_scale = selected_scale
                else:
                    raise ValueError(f"{view.layout_name}: elevation annotation scale did not converge")
            manifest_source_status = _normalize_source_status(view.source_status)
            self._draw_paper_space(
                asm.doc,
                input_data,
                audit_tag,
                1,
                design_run_id,
                export_id,
                view.bounds,
                drawing_scale,
                0,
                layout_name=view.layout_name,
                sheet_number=view.sheet_number,
                drawing_title=view.drawing_title,
                source_status=manifest_source_status,
                viewport_policy=asdict(roof_policy) if roof_solution and roof_policy else None,
                viewport_twist_deg=roof_solution.twist_deg if roof_solution else 0,
            )
            if view.model_kind != "electrical_single_line_diagram":
                # Neighbouring legacy layouts share layers. Reserve the full
                # viewport projection as well as the ink before placing the
                # next view. E-SLD is fitted and placed separately at the end.
                viewport, = [row for row in asm.doc.layout(view.layout_name).query("VIEWPORT")
                             if row.dxf.id > 1]
                angle = math.radians(viewport.dxf.view_twist_angle)
                cosine, sine = math.cos(angle), math.sin(angle)
                half_width = viewport.dxf.width * drawing_scale / 2
                half_height = viewport.dxf.view_height / 2
                x_span = abs(cosine) * half_width + abs(sine) * half_height
                center = viewport.dxf.view_center_point
                center_x = cosine * center.x + sine * center.y
                ink = bbox.extents(entities, fast=False)
                min_x = min(view.bounds[0], ink.extmin.x) if ink.has_data else view.bounds[0]
                max_x = max(view.bounds[2], ink.extmax.x) if ink.has_data else view.bounds[2]
                left = min(min_x, center_x - x_span)
                right = max(max_x, center_x + x_span)
                shift = max(0., occupied_right + drawing_scale - left)
                if shift:
                    for entity in entities:
                        entity.translate(shift, 0., 0.)
                    viewport.dxf.view_center_point = (center.x + shift * cosine, center.y + shift * sine)
                occupied_right = right + shift
            summaries.append(
                {
                    "layout_name": view.layout_name,
                    "drawing_title": view.drawing_title,
                    "sheet_number": view.sheet_number,
                    "drawing_scale": f"1:{drawing_scale}",
                    "entity_count": view.entity_count,
                    "source_status": manifest_source_status,
                    "source_refs": list(view.source_refs),
                    "model_kind": view.model_kind,
                    **({"dimension_sources": list(view.dimension_sources)} if view.dimension_sources else {}),
                }
            )
        return summaries

    def _finalize_auxiliary_sld(
        self, asm: CompositeAssembler, input_data: GeneratorInput,
        summaries: list[dict[str, object]], audit_tag: str,
        design_run_id: uuid.UUID, export_id: uuid.UUID,
    ) -> None:
        """Fit delivered schematics only after downstream source views are frozen."""
        for summary in summaries:
            if summary["model_kind"] != "electrical_single_line_diagram":
                continue
            layout_name = str(summary["layout_name"])
            entities = [entity for entity in asm.msp if entity.has_xdata(APPID_SCAFFOLD)
                        and f"sheet_layout={layout_name}" in {
                            str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000}]
            policy = electrical_sld_viewport_policy()
            fitted_bounds, solution = _normalize_text_for_scale(
                entities, "NTS", viewport_policy=policy,
                sheet_context=f"{layout_name} (standalone)", model_kind=str(summary["model_kind"]))
            # Auxiliary views share legacy layers, so layer freezing cannot
            # isolate their ink. Move only the NTS bay beyond all source views.
            other_ink = bbox.extents([entity for entity in asm.msp if entity not in entities], fast=True)
            if other_ink.has_data:
                paper_width, _paper_height = usable_cad_viewport_size_mm(policy)
                center_x = (fitted_bounds[0] + fitted_bounds[2]) / 2
                translation = max(0., float(other_ink.extmax.x)
                    + (paper_width / 2 + 5.) * solution.scale - center_x)
                for entity in entities:
                    entity.translate(translation, 0., 0.)
                fitted_bounds = (fitted_bounds[0] + translation, fitted_bounds[1],
                                 fitted_bounds[2] + translation, fitted_bounds[3])
            self._draw_paper_space(
                asm.doc, input_data, audit_tag, 1, design_run_id, export_id,
                fitted_bounds, solution.scale, 0, layout_name=layout_name,
                sheet_number=str(summary["sheet_number"]), drawing_title=str(summary["drawing_title"]),
                source_status=str(summary["source_status"]),
                viewport_policy={**asdict(policy), "display_scale": "NTS"})
            summary.update(drawing_scale=f"1:{solution.scale}", display_scale="NTS")

    def _draw_paper_space(
        self,
        doc: Any,
        input_data: GeneratorInput,
        audit_tag: str,
        floor_count: int,
        design_run_id: uuid.UUID,
        export_id: uuid.UUID,
        model_bounds: tuple[float, float, float, float],
        drawing_scale: int,
        floor_number: int,
        *,
        layout_name: str = "Layout1",
        sheet_number: str | None = None,
        drawing_title: str | None = None,
        source_status: str | None = None,
        frozen_layers: tuple[str, ...] = (),
        viewport_policy: dict[str, Any] | None = None,
        viewport_twist_deg: int = 0,
        viewport_crop: dict[str, Any] | None = None,
    ) -> None:
        if layout_name in doc.layout_names_in_taborder():
            psp = doc.layout(layout_name)
        else:
            psp = doc.new_layout(layout_name)
        from app.services.generators.cad_package_contract import cad_paper_size_mm

        policy = viewport_policy or {}
        sheet_w, sheet_h = cad_paper_size_mm(policy)
        paper_format = str(policy.get("paper_format", "A3"))
        # Pin physical plot geometry before calculating the drawing zone. Relying
        # on an ezdxf default leaves margins implicit and allows the selected
        # printer profile to change the usable viewport after generation.
        psp.page_setup(
            size=(sheet_w, sheet_h),
            margins=(SHEET_MARGIN_MM,) * 4,  # top, right, bottom, left
            # Sheet coordinates are measured from the paper edge, whereas the
            # printer origin starts at its lower-left printable margin.
            offset=(-SHEET_MARGIN_MM, -SHEET_MARGIN_MM),
            units="mm",
            scale=(1, 1),
            name=f"ISO_full_bleed_{paper_format}",
            device="AutoCAD PDF (High Quality Print).pc3",
        )
        # Model-space colors remain editable, while every paper-space sheet is
        # explicitly bound to the monochrome CTB shipped in the CAD package.
        psp.dxf.plot_configuration_file = "AutoCAD PDF (High Quality Print).pc3"
        psp.set_plot_style("SCAFFOLD-MONO.ctb", show=True)
        psp.set_plot_type(5)
        try:
            psp.delete_all_entities()
        except AttributeError:
            logger.debug("%s does not support delete_all_entities", layout_name)
        # AutoCAD requires the main paper-space viewport (ID 1) to activate
        # additional model viewports. delete_all_entities() removes it as well.
        if not any(
            int(viewport.dxf.get("id", 0)) == 1
            for viewport in psp.query("VIEWPORT")
        ):
            main_viewport = psp.add_new_main_viewport()
            # AutoCAD AUDIT requires the paperspace viewport (ID 1) on layer 0.
            # ezdxf inherits the regular VIEWPORTS layer, which AutoCAD repairs.
            main_viewport.dxf.layer = "0"

        tb_x = sheet_w - SHEET_MARGIN_MM - TITLE_BLOCK_WIDTH_MM
        tb_y = SHEET_MARGIN_MM
        display_scale = str(policy.get("display_scale") or f"1:{drawing_scale}")
        information_band_height = float(
            policy.get("information_band_height_mm", TITLE_BLOCK_HEIGHT_MM)
        )
        requested_drawing_zone_height = float(
            policy.get("drawing_zone_height_mm", 0.0)
        )
        requested_drawing_zone_width = float(
            policy.get("drawing_zone_width_mm", 0.0)
        )
        rail_gutter = float(
            policy.get("annotation_rail_gutter_mm", SHEET_MARGIN_MM)
        )
        annotation_rail_width = float(policy.get("annotation_rail_width_mm", 0.0))
        if annotation_rail_width < 0.0:
            raise ValueError("annotation rail width must not be negative")
        bottom_annotation_band_height = float(
            policy.get("bottom_annotation_band_height_mm", 0.0)
        )
        if bottom_annotation_band_height < 0.0:
            raise ValueError("bottom annotation band height must not be negative")
        top_annotation_band_height = float(
            policy.get("top_annotation_band_height_mm", 0.0)
        )
        if top_annotation_band_height < 0.0:
            raise ValueError("top annotation band height must not be negative")
        # The source model remains in WCS. Only paper space is compacted so a
        # discipline sheet can reserve an A3 drawing zone without shrinking
        # the plan around delivery metadata.
        drawing_zone_bottom = tb_y + information_band_height + rail_gutter
        viewport_bottom = drawing_zone_bottom + bottom_annotation_band_height
        # ``DXFNamespace.get()`` only returns explicitly stored attributes.  Plot
        # margins may still be DXF defaults, so read the namespace attributes
        # directly; otherwise a nominal A3 layout is treated as margin-free and
        # the viewport can extend outside AutoCAD's printable rectangle.
        printable_left = max(float(psp.dxf.left_margin), SHEET_MARGIN_MM)
        printable_right = min(
            sheet_w - float(psp.dxf.right_margin),
            sheet_w - SHEET_MARGIN_MM,
        )
        printable_top = min(
            sheet_h - float(psp.dxf.top_margin),
            sheet_h - SHEET_MARGIN_MM,
        )
        # AutoCAD clips paper-space viewports at the configured PC3 printable
        # margins. Keeping the viewport inside that rectangle prevents content
        # that fits the DXF view from disappearing in native PDF output.
        available_viewport_width = (
            printable_right - printable_left - (annotation_rail_width * 2.0)
        )
        requested_viewport_width = (
            requested_drawing_zone_width - (annotation_rail_width * 2.0)
            if requested_drawing_zone_width > 0.0
            else 0.0
        )
        viewport_width = (
            min(available_viewport_width, requested_viewport_width)
            if requested_viewport_width > 0.0
            else available_viewport_width
        )
        available_viewport_height = (
            printable_top - viewport_bottom - top_annotation_band_height
        )
        requested_content_height = (
            requested_drawing_zone_height
            - bottom_annotation_band_height
            - top_annotation_band_height
            if requested_drawing_zone_height > 0.0
            else 0.0
        )
        viewport_height = (
            min(available_viewport_height, requested_content_height)
            if requested_content_height > 0.0
            else available_viewport_height
        )
        if viewport_width <= 0.0 or viewport_height <= 0.0:
            raise ValueError(f"{paper_format} printable area cannot contain the drawing viewport")
        min_x, min_y, max_x, max_y = model_bounds
        view_center = ((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
        # DXF group 51 is degrees; group 12 is the rotated display centre.
        twist_radians = math.radians(viewport_twist_deg)
        view_center = (
            view_center[0] * math.cos(twist_radians) - view_center[1] * math.sin(twist_radians),
            view_center[0] * math.sin(twist_radians) + view_center[1] * math.cos(twist_radians),
        )
        viewport = psp.add_viewport(
            center=(
                printable_left + annotation_rail_width + (viewport_width / 2.0),
                viewport_bottom + (viewport_height / 2.0),
            ),
            size=(viewport_width, viewport_height),
            view_center_point=view_center,
            view_height=viewport_height * float(drawing_scale),
            status=2,
            dxfattribs={
                "layer": "X-VPORT",
                "view_twist_angle": float(viewport_twist_deg),
            },
        )
        crop_xdata: list[tuple[int, str]] = []
        if viewport_crop is not None:
            crop_mode = str(viewport_crop.get("mode") or "")
            crop_source_kind = str(viewport_crop.get("source_kind") or "")
            crop_source_id = str(viewport_crop.get("source_id") or "")
            raw_bounds = viewport_crop.get("bounds_mm")
            raw_source_bounds = viewport_crop.get("source_bounds_mm")
            expected_source_kind = {
                "source_wet_room": "room_boundary",
                "source_rcp_room": "room_boundary",
                "source_plan_zone": "plan_zone",
            }.get(crop_mode)
            if (
                expected_source_kind is None
                or crop_source_kind != expected_source_kind
                or not crop_source_id
                or not isinstance(raw_bounds, (list, tuple))
                or len(raw_bounds) != 4
            ):
                raise ValueError("viewport crop must use a supported source contract")
            crop_bounds = tuple(float(value) for value in raw_bounds)
            if crop_bounds[0] >= crop_bounds[2] or crop_bounds[1] >= crop_bounds[3]:
                raise ValueError("viewport crop bounds must have positive area")
            source_bounds: tuple[float, ...] = ()
            if raw_source_bounds is not None:
                if not isinstance(raw_source_bounds, (list, tuple)) or len(raw_source_bounds) != 4:
                    raise ValueError("viewport source crop bounds must contain four values")
                source_bounds = tuple(float(value) for value in raw_source_bounds)
            # This provenance is intentionally XDATA-only: the plotted sheet
            # stays human-readable while the truth gate can prove the viewport
            # is a deliberate room detail rather than accidental clipping.
            crop_xdata = xdata_strings(
                f"viewport_crop_mode={crop_mode}",
                f"viewport_crop_source_kind={crop_source_kind}",
                f"viewport_crop_source_id={crop_source_id}",
                "viewport_crop_bounds_mm=" + ",".join(
                    f"{value:.3f}" for value in crop_bounds
                ),
                *(
                    (
                        "viewport_crop_source_bounds_mm=" + ",".join(
                            f"{value:.3f}" for value in source_bounds
                        ),
                    )
                    if source_bounds
                    else ()
                ),
            )
        viewport.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "VIEWPORT",
                f"scale=1:{drawing_scale}",
                f"twist_deg={viewport_twist_deg}",
                f"floor_count={floor_count}",
                audit_tag,
            ) + crop_xdata,
        )
        viewport.frozen_layers = sorted(set(frozen_layers))

        # Insert the SCAFFOLD-TITLEBLOCK block reference on X-TBLK (Hardening §7)
        block_ref = psp.add_blockref(
            "SCAFFOLD-TITLEBLOCK",
            insert=(tb_x, tb_y),
            dxfattribs={"layer": "X-TBLK"},
        )
        source_status_raw = source_status or (
            getattr(input_data.dxf_composition, "source_status", None)
            if input_data.dxf_composition
            else None
        )
        snapshot_time = cad_snapshot_time(input_data)
        block_ref.add_auto_attribs(
            {
                "PROJECT_CODE": paper_project_label(input_data.project_code or "N/A"),
                "PROJECT_NAME": paper_project_label(input_data.project_name or "SCAFFOLD PROJECT"),
                "SHEET_NUMBER": sheet_number
                or floor_plan_sheet_number(floor_number if floor_number > 0 else 1),
                "DRAWING_TITLE": drawing_title
                or floor_plan_drawing_title(
                    floor_number,
                    floor_count,
                ),
                "SCALE": display_scale,
                "DATE": snapshot_time.strftime("%Y-%m-%d") if snapshot_time else "NOT PROVIDED",
                "AUDIT_TAG": "SCAFFOLD TRACE - SEE MANIFEST",
                "DESIGN_RUN_ID": "TRACE: SEE MANIFEST",
                "EXPORT_ID": "TRACE: SEE MANIFEST",
                "SOURCE_STATUS": paper_source_status_label(source_status_raw),
                "LOD_STATUS": "LOD 200",
            }
        )
        # New compound children inherit layout ownership until explicitly rebound.
        for attribute in block_ref.attribs:
            attribute.dxf.owner = block_ref.dxf.handle
        # Some preview/render engines ignore an ATTRIB invisibility flag. Keep
        # opaque database UUIDs in machine-readable XDATA/manifest only.
        block_ref.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "TITLE_BLOCK",
                audit_tag,
                f"design_run_id={design_run_id}",
                f"export_id={export_id}",
                f"source_status={_normalize_source_status(source_status_raw)}",
            ),
        )

        if display_scale != "NTS":
            self._draw_scale_bar(
                psp,
                SHEET_MARGIN_MM + 2.5,  # Leave room for the centred zero.
                tb_y + 10.0,
                audit_tag,
                drawing_scale,
            )
        delivery_notes = [
            "WCS ORIGIN / ROTATION: SEE MANIFEST",
            f"{CONVENTION_VERSION} / SCALE {display_scale}",
        ]
        pending = " - PENDING ENGINEER SIGN-OFF" if self.is_preliminary(input_data.spec_json) else ""
        delivery_notes.append(CONSTRUCTION_NOTICE + pending)
        for index, note_value in enumerate(delivery_notes):
            note = psp.add_text(
                note_value,
                dxfattribs={"layer": "X-TBLK", "height": 2.5},
            )
            note.set_placement(
                # Reserve 48-60 mm for the sheet-contract rows. This lower
                # band keeps WCS/convention notes separate from SOURCE/GAPS
                # text so plotted paper space remains readable at 1:1.
                Vec2(SHEET_MARGIN_MM, tb_y + 32.0 - (index * 6.0)),
                align=TextEntityAlignment.LEFT,
            )
            note.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings("PAPER_NOTE", audit_tag),
            )

    def _draw_scale_bar(
        self,
        psp: Any,
        x: float,
        y: float,
        audit_tag: str,
        drawing_scale: int,
    ) -> None:
        total_width = (SCALE_BAR_MODEL_LENGTH_M * 1000.0) / drawing_scale
        segment_w = total_width / SCALE_BAR_SEGMENTS
        for index in range(SCALE_BAR_SEGMENTS):
            rect = psp.add_lwpolyline(
                [
                    Vec2(x + index * segment_w, y),
                    Vec2(x + (index + 1) * segment_w, y),
                    Vec2(x + (index + 1) * segment_w, y + 5.0),
                    Vec2(x + index * segment_w, y + 5.0),
                ],
                close=True,
                dxfattribs={"layer": "X-SCBAR"},
            )
            rect.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))

        def caption(value: str, left: float, baseline: float, align: TextEntityAlignment) -> None:
            label = psp.add_text(value, dxfattribs={"layer": "X-SCBAR", "height": 3.0})
            label.set_placement(Vec2(left, baseline), align=align)
            label.set_xdata(APPID_SCAFFOLD, xdata_strings("SCALE_BAR", audit_tag))

        # Font advance is unrelated to paper scale. Anchor each number to its
        # tick and stagger adjacent digits when the ticks are only 2 mm apart.
        for index in range(SCALE_BAR_SEGMENTS + 1):
            baseline = y - (9.0 if segment_w < 4.0 and index % 2 else 4.0)
            value_m = index * SCALE_BAR_MODEL_LENGTH_M / SCALE_BAR_SEGMENTS
            caption(f"{value_m:g}", x + index * segment_w, baseline, TextEntityAlignment.CENTER)
        caption("m", x + total_width + 3.0, baseline, TextEntityAlignment.LEFT)
        # The 1:25 bar ends just before the A3 title block.
        beside = total_width <= 125.0
        caption(f"SCALE 1:{drawing_scale}", x + total_width + 10.0 if beside else x,
                y - (4.0 if beside else 9.0), TextEntityAlignment.LEFT)
