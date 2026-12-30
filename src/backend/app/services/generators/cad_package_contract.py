"""Renderer-neutral, discipline-based CAD package contract for Phase 28I."""

from __future__ import annotations

import math
import textwrap
from dataclasses import asdict, dataclass, replace
from typing import Any, Mapping, Sequence
from app.services.generators.roof_drainage_model import plane_roof_gap_codes
from app.services.generators.electrical_symbol_registry import get_electrical_symbol, lighting_plan_device_kind
from app.services.generators.drawing_orientation import resolve_drawing_orientation

from app.services.generators.cad_standards_registry import (
    StandardsAuthorityRef,
    authority_refs_for,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    _polygon_area,
    _room_points,
    _optional_number,
)
from app.services.generators.drawing_conventions import (
    A3_DRAWING_VIEWPORT_HEIGHT_MM,
    A3_DRAWING_VIEWPORT_WIDTH_MM,
    CAD_VIEWPORT_FIT_PADDING,
    PLAN_ZONE_CONTEXT_MARGIN_MM,
    PLAN_ZONE_OVERLAP_MM,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    WET_ROOM_CONTEXT_MARGIN_MM,
    RCP_BASELINE_NOTE, RCP_FINISH_GAP_NOTE, RCP_FINISH_EXPLICIT_NOTE,
    expand_plan_bounds_for_coordination_evidence,
)


SCHEMA = "scaffold.cad_package_contract/2"
TRUTH_MANIFEST_SCHEMA = "scaffold.cad_truth_manifest/1"
ALLOWED_SOURCE_STATUSES = {
    "calculated",
    "explicit_design_input",
    "profile_default",
    "derived_preliminary",
    "needs_engineer_input",
}
MIN_RENDERABLE_OPENING_SPAN_MM = 0.01


def paper_source_status_label(raw: object) -> str:
    """Return a plotted, engineer-readable provenance label.

    The precise machine status remains in the CAD manifest and XDATA.  Paper
    space must state the review implication, not expose an implementation token
    such as ``needs_data`` or ``derived_preliminary``.
    """

    normalized = str(raw or "").strip().casefold().replace("-", "_").replace(" ", "_")
    labels = {
        "verified": "VERIFIED",
        "db_verified": "VERIFIED",
        "engineer_verified": "VERIFIED",
        "calculated": "PRELIMINARY - CALCULATED",
        "explicit_design_input": "PRELIMINARY - DESIGN INPUT",
        "profile_default": "PRELIMINARY - PROFILE DEFAULT",
        "derived_preliminary": "PRELIMINARY - DERIVED",
        "preliminary": "PRELIMINARY",
        "user_provided": "PRELIMINARY - DESIGN INPUT",
        "needs_data": "PENDING DATA INPUT",
        "needs_engineer_input": "PENDING ENGINEER INPUT",
    }
    return labels.get(normalized, "PENDING ENGINEER INPUT")


@dataclass(frozen=True)
class RoofGapPlane:
    roof_plane_id: str | None
    label: str | None


@dataclass(frozen=True)
class FixtureGapPoint:
    fixture_id: str
    display_id: str
    fixture_type: str
    room_id: str
    room_name: str
    floor_number: int | None
    model: str | None
    missing: tuple[str, ...]


@dataclass(frozen=True)
class EngineeringGap:
    code: str
    discipline: str
    severity: str
    message: str
    source_path: str | None = None
    blocks_final: bool = True
    roof_planes: tuple[RoofGapPlane, ...] = ()
    fixtures: tuple[FixtureGapPoint, ...] = ()

    def to_payload(self) -> dict[str, Any]:
        row = asdict(self)
        planes = row.pop("roof_planes")
        fixtures = row.pop("fixtures")
        if fixtures:
            row["fixtures"] = [{**point, "missing": list(point["missing"])} for point in fixtures]
        if planes:
            # Snapshot order may follow UUIDs. Keep the same readable order
            # in the contract, ledger, assumptions PDF and warning register.
            row["roof_planes"] = sorted(planes, key=lambda plane: (plane["label"] or "", plane["roof_plane_id"] or ""))
        return row


@dataclass(frozen=True)
class CadCoordinateContract:
    units: str
    x_axis: str
    y_axis: str
    origin: tuple[float, float, float]
    orientation: str
    building_rotation_deg: float
    source_status: str
    export_tolerance_mm: float = 1.0
    local_front_vector: tuple[float, float] = (0., 1.)
    frontage_edge: tuple[int, int] | None = None
    orientation_basis: str = "legacy_positive_y"


@dataclass(frozen=True)
class CadViewportPolicy:
    """Paper-space rules that must not alter source geometry or WCS."""

    preferred_scale: int | None = None
    paper_format: str = "A3"
    allowed_scales: tuple[int, ...] = ()
    allowed_twists_deg: tuple[int, ...] = (0,)
    geometry_fill_min: float = 0.55
    geometry_fill_max: float = 0.85
    annotation_rail_gutter_mm: float = 7.0
    # Width reserved on each viewport side for paper-space leaders and aligned
    # callout labels. It is part of the drawing zone, not a scale workaround.
    annotation_rail_width_mm: float = 0.0
    # Paper Space band below the model viewport for legends and route notes.
    bottom_annotation_band_height_mm: float = 0.0
    bottom_legend_reserved_height_mm: float = 0.0
    # Paper Space band above the model viewport for source-linked callouts.
    # It is reserved before scale selection, so presentation never shrinks or
    # clips the model geometry just to make labels appear to fit.
    top_annotation_band_height_mm: float = 0.0
    information_band_height_mm: float = 60.0
    drawing_zone_width_mm: float = 400.0
    drawing_zone_height_mm: float = 210.0
    oversize_fallback: str = "next_standard_scale"
    # Human approval2026-10-14: annotation crossings are cosmetic, not wires.
    allow_annotation_crossings: bool = False
    allow_annotation_outline_targets: bool = False
    # Opt-in presentation recipe; historical exports retain viewport rails.
    local_source_annotation_banks: bool = False


@dataclass(frozen=True)
class CadBasisNoteRow:
    source_note_index: int
    text: str
    gap_code: str | None = None


@dataclass(frozen=True)
class CadSheetContract:
    sheet_id: str
    sheet_number: str
    drawing_title: str
    model_kind: str
    floor_number: int | None
    required_features: tuple[str, ...]
    source_status: str
    scale: str
    watermark: str = "NOT FOR CONSTRUCTION"
    basis_note_rows: tuple[CadBasisNoteRow, ...] = ()
    basis_page_number: int = 1
    basis_page_count: int = 1
    page_number: int = 1
    page_count: int = 1
    gap_codes: tuple[str, ...] = ()
    viewport_policy: CadViewportPolicy | None = None
    # A detail crop is an explicit sheet contract, never an implicit renderer
    # optimization.  It lets the truth gate distinguish a source-backed detail
    # from geometry that was accidentally clipped by a paper-space viewport.
    viewport_crop_mode: str | None = None
    viewport_crop_source_id: str | None = None
    viewport_crop_bounds_mm: tuple[float, float, float, float] | None = None
    power_annotation_mode: str = "full"
    power_detail_sheet_ids: tuple[str, ...] = ()
    rcp_annotation_mode: str = "full"
    rcp_detail_sheet_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class CadDisciplineFileContract:
    discipline: str
    file_name: str
    sheets: tuple[CadSheetContract, ...]
    standards: tuple[StandardsAuthorityRef, ...]
    gaps: tuple[EngineeringGap, ...]
    final_status: str


def annotation_leader_crossings_allowed(sheet: Mapping[str, Any]) -> bool:
    policy = sheet.get("viewport_policy")
    return (sheet.get("model_kind") in {"floor_plan", "power_plan", "lighting_rcp", "sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
            and isinstance(policy, Mapping)
            and policy.get("allow_annotation_crossings") is True)


def annotation_source_outline_targets_allowed(sheet: Mapping[str, Any]) -> bool:
    policy = sheet.get("viewport_policy")
    return (sheet.get("model_kind") == "power_plan" and isinstance(policy, Mapping)
            and policy.get("allow_annotation_outline_targets") is True)


@dataclass(frozen=True)
class CadDisciplineOmission:
    discipline: str
    status: str
    reason: str


@dataclass(frozen=True)
class CadTruthManifest:
    schema: str
    lineage: Mapping[str, str]
    drawing_model_hash: str
    exact_id_sets: Mapping[str, tuple[str, ...]]
    exact_counts: Mapping[str, int]
    coordinate_tolerance_mm: float
    money_tolerance_thb: float
    source_status: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "lineage": dict(self.lineage),
            "drawing_model_hash": self.drawing_model_hash,
            "exact_id_sets": {
                key: list(values) for key, values in self.exact_id_sets.items()
            },
            "exact_counts": dict(self.exact_counts),
            "coordinate_tolerance_mm": self.coordinate_tolerance_mm,
            "money_tolerance_thb": self.money_tolerance_thb,
            "source_status": self.source_status,
        }


@dataclass(frozen=True)
class CadPackageContract:
    schema: str
    lineage: Mapping[str, str]
    drawing_model_hash: str
    source_status: str
    coordinate_system: CadCoordinateContract
    files: tuple[CadDisciplineFileContract, ...]
    not_generated: tuple[CadDisciplineOmission, ...]
    truth_manifest: CadTruthManifest
    unsupported_capabilities: tuple[str, ...]
    required_package_files: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "lineage": dict(self.lineage),
            "drawing_model_hash": self.drawing_model_hash,
            "source_status": self.source_status,
            "coordinate_system": asdict(self.coordinate_system),
            "files": [
                {
                    "discipline": item.discipline,
                    "file_name": item.file_name,
                    "sheets": [asdict(sheet) for sheet in item.sheets],
                    "standards": [standard.to_payload() for standard in item.standards],
                    "gaps": [gap.to_payload() for gap in item.gaps],
                    "final_status": item.final_status,
                }
                for item in self.files
            ],
            "not_generated": [asdict(item) for item in self.not_generated],
            "truth_manifest": self.truth_manifest.to_payload(),
            "unsupported_capabilities": list(self.unsupported_capabilities),
            "required_package_files": list(self.required_package_files),
        }


_ORIENTATION_ROTATION = {
    "north": 0.0,
    "northeast": 45.0,
    "east": 90.0,
    "southeast": 135.0,
    "south": 180.0,
    "southwest": 225.0,
    "west": 270.0,
    "northwest": 315.0,
}


def _sheet(
    sheet_id: str,
    number: str,
    title: str,
    model_kind: str,
    features: Sequence[str],
    *,
    floor: int | None = None,
    status: str = "derived_preliminary",
    scale: str = "AUTO_STANDARD",
    gaps: Sequence[str] = (),
    viewport_policy: CadViewportPolicy | None = None,
    viewport_crop_mode: str | None = None,
    viewport_crop_source_id: str | None = None,
    viewport_crop_bounds_mm: tuple[float, float, float, float] | None = None,
    power_annotation_mode: str = "full",
    power_detail_sheet_ids: tuple[str, ...] = (),
    rcp_annotation_mode: str = "full",
    rcp_detail_sheet_ids: tuple[str, ...] = (),
) -> CadSheetContract:
    return CadSheetContract(
        sheet_id=sheet_id,
        sheet_number=number,
        drawing_title=title,
        model_kind=model_kind,
        floor_number=floor,
        required_features=tuple(features),
        source_status=status,
        scale=scale,
        gap_codes=tuple(gaps),
        viewport_policy=viewport_policy,
        viewport_crop_mode=viewport_crop_mode,
        viewport_crop_source_id=viewport_crop_source_id,
        viewport_crop_bounds_mm=viewport_crop_bounds_mm,
        power_annotation_mode=power_annotation_mode,
        power_detail_sheet_ids=power_detail_sheet_ids,
        rcp_annotation_mode=rcp_annotation_mode,
        rcp_detail_sheet_ids=rcp_detail_sheet_ids,
    )


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: object) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, list) else []


def source_door_swing(opening: Mapping[str, Any]) -> tuple[str, str] | None:
    """Only source-backed hinged-door swings may produce a leaf and arc."""

    side = str(opening.get("swing_side") or "").strip().casefold()
    direction = str(opening.get("swing_direction") or "").strip().casefold()
    direction = {"in": "inward", "out": "outward"}.get(direction, direction)
    if side not in {"left", "right"} or direction not in {"inward", "outward"}:
        return None
    return side, direction


def wet_room_source_context(
    room_bounds: tuple[float, float, float, float],
    room_id: str,
    floor_source: Mapping[str, Any] | None = None,
) -> tuple[tuple[float, float, float, float], frozenset[str]]:
    """Keep the complete connected source door, without changing its geometry."""
    from app.services.generators.architectural_plan_geometry import opening_endpoints, wall_geometry

    left, bottom, right, top = room_bounds
    points = [(left-WET_ROOM_CONTEXT_MARGIN_MM, bottom-WET_ROOM_CONTEXT_MARGIN_MM),
              (right+WET_ROOM_CONTEXT_MARGIN_MM, top+WET_ROOM_CONTEXT_MARGIN_MM)]
    floor = _mapping(floor_source)
    walls = {str(row.get("id")): row for row in _rows(floor.get("wall_segments"))}
    connected: set[str] = set()
    for opening in _rows(floor.get("openings")):
        if (opening.get("opening_type") != "door" or room_id not in
                {str(opening.get("room_id") or ""), str(opening.get("connects_to_room_id") or "")}):
            continue
        identity = str(opening.get("id") or "")
        host = walls.get(str(opening.get("host_wall_segment_id") or ""))
        if not identity or host is None:
            raise ValueError(f"CAD_WET_CONNECTED_OPENING_HOST_MISSING: {identity}")
        first, second = opening_endpoints(dict(host), dict(opening))
        connected.add(identity)
        points.extend((first, second))
        swing = source_door_swing(opening)
        if swing is None:
            continue
        side, direction = swing
        hinge, closed = (first, second) if side == "left" else (second, first)
        _start, _end, _length, ux, uy = wall_geometry(dict(host))
        width = math.dist(first, second)
        sign = -1.0 if direction == "outward" else 1.0
        leaf = (hinge[0]-uy*width*sign, hinge[1]+ux*width*sign)
        points.extend((hinge, leaf))
        angles = sorted((math.atan2(closed[1]-hinge[1], closed[0]-hinge[0]) % math.tau,
                         math.atan2(leaf[1]-hinge[1], leaf[0]-hinge[0]) % math.tau))
        start, end = angles
        if end-start > math.pi:
            start, end = end, start+math.tau
        # Oblique hosts can put an arc extremum between the leaf endpoints.
        for index in range(9):
            angle = index*math.pi/2
            if start <= angle <= end:
                points.append((hinge[0]+width*math.cos(angle), hinge[1]+width*math.sin(angle)))
    return ((min(point[0] for point in points), min(point[1] for point in points),
             max(point[0] for point in points), max(point[1] for point in points)), frozenset(connected))


def _has_source_opening_width(opening: Mapping[str, Any]) -> bool:
    raw_width = opening.get("width_mm")
    if raw_width is None or isinstance(raw_width, bool):
        return False
    try:
        width = float(raw_width)
    except (TypeError, ValueError):
        return False
    return math.isfinite(width) and width > MIN_RENDERABLE_OPENING_SPAN_MM


def _floor_numbers(composition: Mapping[str, Any]) -> tuple[int, ...]:
    numbers = {
        int(row["floor_number"])
        for row in _rows(composition.get("floors"))
        if isinstance(row.get("floor_number"), int)
        and not isinstance(row.get("floor_number"), bool)
        and int(row["floor_number"]) > 0
    }
    return tuple(sorted(numbers))


def _semantic_ids(rows: Sequence[Mapping[str, Any]], *keys: str) -> tuple[str, ...]:
    values: set[str] = set()
    for row in rows:
        for key in keys:
            value = row.get(key)
            if value is not None and str(value).strip():
                values.add(str(value).strip())
                break
    return tuple(sorted(values))


def _architecture_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
) -> CadDisciplineFileContract:
    floor_rows = _rows(composition.get("floors"))
    gaps: list[EngineeringGap] = []
    sheets: list[CadSheetContract] = [
        _sheet(
            "A-000",
            "A-000",
            "ARCHITECTURAL INDEX, BASIS AND GAPS",
            "architecture_index",
            ("sheet_index", "design_basis", "assumptions", "gaps", "legend"),
            scale="NTS",
        )
    ]
    site = _mapping(composition.get("site_boundary"))
    if site:
        roads = _rows(site.get("road_frontages"))
        unknown_width = any(
            (width := _optional_number(road.get("road_width_m"))) is None or width <= 0
            for road in roads
        ) or (not roads and bool(site.get("road_frontage_edges")))
        road_gap = None
        # V1 replays already label unknown widths at the frontage in model space.
        # The current V2 package also exposes the gap in the title and basis ledger.
        if unknown_width and _mapping(composition.get("structural_v2")):
            road_gap = EngineeringGap(
                code="ARCH_ROAD_WIDTH_SOURCE_GAP", discipline="architecture", severity="blocking",
                message="At least one plotted road frontage has no declared width. Confirm the roadway width.",
                source_path="drawing_set.composition.site_boundary.road_frontages",
            )
            gaps.append(road_gap)
        sheets.append(
            _sheet(
                "A-101",
                "A-101",
                "SITE PLAN",
                "site_plan",
                ("lot", "north", "building_footprint", "setbacks", "access", "utilities", "dimensions"),
                scale="1:100",
                status="needs_engineer_input" if road_gap else "derived_preliminary",
                gaps=(road_gap.code,) if road_gap else (),
            )
        )
    else:
        gaps.append(
            EngineeringGap(
                code="ARCH_SITE_SOURCE_GAP",
                discipline="architecture",
                severity="blocking",
                message=(
                    "Site plan omitted: no source-proven site boundary is available."
                ),
                source_path="drawing_set.composition.site_boundary",
            )
        )
    for floor in floors:
        sheets.append(
            _sheet(
                f"A-2{floor:02d}",
                f"A-2{floor:02d}",
                f"FLOOR PLAN - LEVEL {floor}",
                "floor_plan",
                ("rooms", "walls", "openings", "dimensions", "levels", "room_schedule_refs"),
                floor=floor,
                viewport_policy=CadViewportPolicy(
                    preferred_scale=50, allowed_scales=(50, 75, 100, 150, 200, 250, 500),
                    annotation_rail_width_mm=45.0,
                    allow_annotation_crossings=True,
                ),
            )
        )
    roof = _mapping(composition.get("roof"))
    if _rows(roof.get("planes")):
        sheets.append(
            _sheet(
                "A-301",
                "A-301",
                "ROOF PLAN",
                "roof_plan",
                ("roof_planes", "ridge_hip", "slope", "drainage", "dimensions"),
            )
        )
    else:
        gaps.append(
            EngineeringGap(
                code="ARCH_ROOF_SOURCE_GAP",
                discipline="architecture",
                severity="blocking",
                message="Roof plan omitted: no source-proven roof plane is available.",
                source_path="drawing_set.composition.roof.planes",
            )
        )
    has_elevation_source = any(
        _rows(floor.get("wall_segments")) for floor in floor_rows
    )
    if floors and has_elevation_source:
        sheets.append(
            _sheet(
                "A-401",
                "A-401",
                "BUILDING ELEVATIONS",
                "building_elevations",
                ("north_elevation", "east_elevation", "south_elevation", "west_elevation", "levels", "openings"),
            )
        )
    elif floors:
        gaps.append(
            EngineeringGap(
                code="ARCH_ELEVATION_SOURCE_GAP",
                discipline="architecture",
                severity="warning",
                message="Elevation sheet omitted: no source-proven wall segments.",
                source_path="drawing_set.composition.floors[*].wall_segments",
            )
        )
    section_lines = _rows(composition.get("section_lines"))
    for index, section in enumerate(section_lines, start=1):
        section_id = str(section.get("section_id") or index)
        sheets.append(
            _sheet(
                f"A-50{index}",
                f"A-50{index}",
                f"BUILDING SECTION {section_id}",
                "building_section",
                ("section_line", "levels", "slabs", "walls", "openings", "roof", "foundations"),
            )
        )
    if not section_lines:
        gaps.append(
            EngineeringGap(
                code="ARCH_SECTION_SOURCE_GAP",
                discipline="architecture",
                severity="blocking",
                message=(
                    "Building sections omitted: no source-proven section line is available."
                ),
                source_path="drawing_set.composition.section_lines",
            )
        )
    elif len(section_lines) < 2:
        gaps.append(
            EngineeringGap(
                code="ARCH_SECTION_COVERAGE_INCOMPLETE",
                discipline="architecture",
                severity="blocking",
                message=(
                    "Only one source-proven section line is available; the engineer-"
                    "takeover baseline requires two independent building sections."
                ),
                source_path="drawing_set.composition.section_lines",
            )
        )
    openings = [
        opening
        for floor in floor_rows
        for opening in _rows(floor.get("openings"))
    ]
    opening_types = {
        str(opening.get("opening_type") or "").casefold()
        for opening in openings
    }
    if openings:
        if any(not _has_source_opening_width(opening) for opening in openings):
            gaps.append(
                EngineeringGap(
                    code="ARCH_OPENING_WIDTH_SOURCE_GAP",
                    discipline="architecture",
                    severity="blocking",
                    message=(
                        "At least one opening lacks a renderable source width; "
                        "its geometry cannot be plotted."
                    ),
                    source_path="drawing_set.composition.floors[*].openings[*].width_mm",
                )
            )
        if any(
            str(opening.get("opening_type") or "").casefold() == "door"
            and source_door_swing(opening) is None
            for opening in openings
        ):
            gaps.append(
                EngineeringGap(
                    code="ARCH_DOOR_SWING_SOURCE_GAP",
                    discipline="architecture",
                    severity="blocking",
                    message=(
                        "At least one door lacks a supported source swing; "
                        "no leaf or arc was inferred."
                    ),
                    source_path="drawing_set.composition.floors[*].openings[*]",
                )
            )
        sheets.append(
            _sheet(
                "A-601",
                "A-601",
                "OPENING SCHEDULE AND DETAILS",
                "opening_schedule",
                ("opening_ids", "types", "width_height", "host_walls", "sills", "schedule"),
                scale="NTS",
            )
        )
        # A floor plan with only one opening class is not a complete handoff
        # model. Keep the source-proven schedule editable, but make the absent
        # architectural evidence explicit rather than synthesizing a door or
        # window merely to improve the sheet appearance.
        if "door" not in opening_types:
            gaps.append(
                EngineeringGap(
                    code="ARCH_DOOR_SOURCE_GAP",
                    discipline="architecture",
                    severity="blocking",
                    message=(
                        "Door geometry is absent from the Architecture Snapshot; "
                        "no door symbol was synthesized."
                    ),
                    source_path="drawing_set.composition.floors[*].openings",
                )
            )
        if "window" not in opening_types:
            gaps.append(
                EngineeringGap(
                    code="ARCH_WINDOW_SOURCE_GAP",
                    discipline="architecture",
                    severity="blocking",
                    message=(
                        "Window geometry is absent from the Architecture Snapshot; "
                        "no window symbol was synthesized."
                    ),
                    source_path="drawing_set.composition.floors[*].openings",
                )
            )
    else:
        gaps.append(
            EngineeringGap(
                code="ARCH_OPENING_SOURCE_GAP",
                discipline="architecture",
                severity="blocking",
                message=(
                    "Opening schedule omitted: no source-proven door or window is available."
                ),
                source_path="drawing_set.composition.floors[*].openings",
            )
        )
    from app.services.calculators.roof_draft_design import read_draft_design
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

    roof_gap_planes: dict[str, list[RoofGapPlane]] = {}
    roof_reviews: list[str] = []
    review_planes: list[RoofGapPlane] = []
    for item in _rows(roof.get("planes")):
        plane = dict(item)
        props = _mapping(plane.get("properties"))
        analysis = _mapping(props.get("frame_analysis"))
        report = (validate_roof_frame_analysis(plane, dict(composition))
                  if {"joint_assessment", "multiport_qualification_catalog"} & analysis.keys() else None)
        # Attribute only the codes still open on this plane after its own
        # hydraulic and structural evidence has been applied.
        source = RoofGapPlane(
            str(plane.get("id") or plane.get("roof_plane_id") or "") or None,
            str(plane.get("label") or plane.get("plane_label") or "") or None,
        )
        pending = set(plane_roof_gap_codes(plane, props.get("gaps") or (), report))
        pending.update(str(code) for code in _mapping(props.get("edge_trim")).get("gaps") or ())
        for code in pending:
            sources = roof_gap_planes.setdefault(code, [])
            if (source.roof_plane_id or source.label) and source not in sources:
                sources.append(source)
        design = read_draft_design(plane)
        if design is not None and design["review"]:
            roof_reviews.extend(design["review"])
            if (source.roof_plane_id or source.label) and source not in review_planes:
                review_planes.append(source)
    roof_gap_codes = set(roof_gap_planes)
    if roof_reviews:
        # The draft answers the drawing inputs. It does not answer these engineering reviews.
        gaps.append(EngineeringGap(
            code="ROOF_DRAFT_DESIGN_ENGINEER_REVIEW", discipline="structural", severity="warning",
            message="Preliminary roof design; engineer review: " + "; ".join(dict.fromkeys(roof_reviews)) + ".",
            source_path="drawing_set.composition.roof.planes[*].properties.draft_design",
            roof_planes=tuple(review_planes),
        ))
    if len(_rows(roof.get("planes"))) > 1:
        # Multi-level sources retain every disclosure; enlarge their shared
        # coordination sheets instead of shrinking text or dropping surfaces.
        sheets = [replace(sheet, scale="1:100", viewport_policy=replace(
            sheet.viewport_policy or CadViewportPolicy(), paper_format="A0",
            preferred_scale=100, allowed_scales=(100,), allowed_twists_deg=(0,),
            oversize_fallback="declared_multi_level_roof",
            drawing_zone_width_mm=1169., drawing_zone_height_mm=754.))
            if sheet.model_kind in {"roof_plan", "building_elevations", "building_section"} else sheet
            for sheet in sheets]
    elif hip_policy := hip_rainwater_viewport_policy(roof.get("planes")):
        sheets = [replace(sheet, scale="1:100", viewport_policy=hip_policy)
                  if sheet.model_kind == "roof_plan" else sheet for sheet in sheets]
    if roof_gap_codes:
        known_messages = {
            "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT": "Roof footprint is a preliminary envelope, not a verified roof boundary.",
            "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": "Roof geometry does not prove structural member design or materials.",
            "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": "Roof drainage selection, outlets and sizing need engineer input.",
            "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT": "Fascia faces are preliminary; material, thickness and fixings need engineer input.",
            "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW": "Fascia net takeoff exists; priced BOQ/catalog routing is not yet proven.",
            "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT": "Soffit assembly is unresolved; no guessed underside depth is drawn.",
        }
        gaps.extend(EngineeringGap(
            code=code, discipline="architecture", severity="blocking",
            message=known_messages.get(code, f"Roof source declares unresolved input: {code}"),
            source_path="drawing_set.composition.roof.planes[*].properties",
            roof_planes=tuple(roof_gap_planes[code]),
        ) for code in sorted(roof_gap_codes))
        sheets = [replace(sheet, source_status="needs_engineer_input",
                          gap_codes=tuple(sorted(set(sheet.gap_codes) | roof_gap_codes)))
                  if sheet.model_kind in {"roof_plan", "building_elevations", "building_section"} else sheet
                  for sheet in sheets]
    if has_elevation_source:
        from app.services.generators.base import DXFFloorInput
        from app.services.generators.architectural_plan_geometry import (
            elevation_facades, elevation_storey_projection, elevation_wall_heights,
        )
        try:
            # A renderer-neutral contract can describe an incomplete legacy
            # model. Keep its source gap; do not fabricate UUIDs or coordinates.
            source_floors = [DXFFloorInput.from_dict(dict(row)) for row in floor_rows]
            wall_heights = elevation_wall_heights(source_floors)
            junction_codes = {code for facade in elevation_facades(source_floors)
                              for code in elevation_storey_projection(facade, wall_heights)[1]}
        except (KeyError, TypeError, ValueError):
            junction_codes = {"ARCH_STOREY_SOURCE_GAP"}
        for code in sorted(junction_codes):
            gaps.append(EngineeringGap(code=code, discipline="architecture", severity="blocking",
                message=("Slab source or storey junction unresolved; verify frozen floor/wall assembly. "
                         "No beam, wall extension or slab thickness is inferred."),
                source_path="drawing_set.composition.floors[*]"))
        sheets = [replace(sheet, source_status="needs_engineer_input",
                          gap_codes=tuple(sorted(set(sheet.gap_codes) | junction_codes)))
                  if junction_codes and sheet.model_kind in {"building_elevations", "building_section"}
                  else sheet for sheet in sheets]
    if section_lines and openings:
        from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
        from app.services.calculators.vehicle_opening_source import (
            validate_cased_opening_sources,
            validate_vehicle_opening_sources,
        )
        from app.services.generators.base import DXFFloorInput
        from app.services.generators.architectural_plan_geometry import section_wall_projection
        from app.services.generators.opening_assembly_geometry import opening_section_detail, SECTION_ASSEMBLY_GAP

        affected_sheets = set()
        detail_gap_code = SECTION_ASSEMBLY_GAP
        try:
            unframed_openings = (
                validate_stair_passage_drawing_sources(floor_rows, _rows(composition.get("stair_shafts")))
                | validate_vehicle_opening_sources(floor_rows)
                | validate_cased_opening_sources(floor_rows)
            )
            source_floors = [DXFFloorInput.from_dict(dict(row)) for row in floor_rows]
            for index, section in enumerate(section_lines, start=1):
                start = (section["start_x_mm"], section["start_y_mm"])
                end = (section["end_x_mm"], section["end_y_mm"])
                for source_floor in source_floors:
                    hosts = {str(row["id"]): row for row in source_floor.wall_segments}
                    by_id = {str(row["id"]): row for row in source_floor.openings}
                    for opening in section_wall_projection(source_floor, start, end)[1]:
                        if (opening.cut_bounds is not None and opening.opening_id not in unframed_openings
                                and opening_section_detail(
                                by_id[opening.opening_id], hosts[opening.wall_id], source_floor.level_z_mm,
                                start, end) is None):
                            affected_sheets.add(f"A-50{index}")
        except (KeyError, TypeError, ValueError):
            # Legacy/incomplete contracts describe a gap, never a fabricated
            # depth. Actual generation and the independent truth gate reject
            # malformed supplied geometry/profile data.
            affected_sheets.update(sheet.sheet_id for sheet in sheets if sheet.model_kind == "building_section")
            detail_gap_code = "ARCH_SECTION_DETAIL_SOURCE_GAP"
        if affected_sheets:
            gaps.append(EngineeringGap(code=detail_gap_code, discipline="architecture", severity="blocking",
                message=("Cut opening frame, sash or infill depth is unresolved; no section assembly is inferred."
                         if detail_gap_code == SECTION_ASSEMBLY_GAP else
                         "Section geometry or supplied joinery contract is incomplete/invalid; no cut detail is inferred."),
                source_path="drawing_set.composition.floors[*].openings[*].properties.section_assembly_profile"))
            sheets = [replace(sheet, source_status="needs_engineer_input",
                              gap_codes=tuple(sorted(set(sheet.gap_codes) | {detail_gap_code})))
                      if sheet.sheet_id in affected_sheets else sheet for sheet in sheets]
    if _rows(composition.get("stair_shafts")) or _mapping(composition.get("stair_shaft")):
        stair_gap = EngineeringGap(
            code="ARCH_STAIR_DETAIL_SOURCE_GAP", discipline="architecture", severity="blocking",
            message="Stair access, proposed slab opening/quantities, guard/finish and headroom require coordination; shaft-only sources also lack flights/treads and cut surfaces.",
            source_path="drawing_set.composition.stair_shafts[*].properties",
        )
        gaps.append(stair_gap)
        sheets = [replace(sheet, source_status="needs_engineer_input",
                          gap_codes=tuple(sorted(set(sheet.gap_codes) | (
                              {gap.code for gap in gaps} if sheet.model_kind == "architecture_index"
                              else {stair_gap.code}))))
                  if sheet.model_kind in {"architecture_index", "floor_plan", "building_section"}
                  else sheet for sheet in sheets]
    return CadDisciplineFileContract(
        discipline="architecture",
        file_name="A-ARCH.dxf",
        sheets=tuple(sheets),
        standards=authority_refs_for("architecture"),
        gaps=tuple(gaps),
        final_status=(
            "NEEDS_ENGINEER_INPUT" if any(gap.blocks_final for gap in gaps)
            else "NEEDS_ENGINEER_REVIEW"
        ),
    )


def _rcp_finish_note_reservation(rows: Sequence[str], width_mm: float) -> float:
    """Reserve actual canonical MTEXT envelopes before viewport/scale selection."""
    if not rows:
        return 0.
    import ezdxf
    from ezdxf import bbox
    from app.services.generators.cad_font_profile import apply_cad_font_style, canonical_cad_font

    document = ezdxf.new()
    apply_cad_font_style(document, "RCP-FINISH")
    font = canonical_cad_font(2.5)
    required = 0.
    for row in rows:
        lines, line = [], ""
        for word in row.split():
            if font.text_width(word) > width_mm:
                raise ValueError("CEILING_FINISH_NOTE_WORD_EXCEEDS_PAPER_BAND")
            candidate = f"{line} {word}".strip()
            if line and font.text_width(candidate) > width_mm:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        escaped = [value.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}") for value in lines]
        text = document.modelspace().add_mtext(r"\P".join(escaped), dxfattribs={
            "style": "RCP-FINISH", "char_height": 2.5, "width": width_mm})
        bounds = bbox.extents((text,))
        required += float(bounds.extmax.y - bounds.extmin.y) + 1.5
    return required


def annotation_legend_vertical_layout(row_count: int) -> tuple[float, float]:
    """Baseline offset and band height from actual glyphs, with 1mm insets."""
    from app.services.generators.cad_font_profile import canonical_cad_font

    if type(row_count) is not int or row_count <= 0:
        raise ValueError("Annotation legend requires a positive row inventory")
    metrics = canonical_cad_font(3.).measurements
    baseline = 1. + metrics.descender_height
    required = baseline + (row_count-1)*5. + metrics.cap_height + 1.
    return baseline, max(row_count*5., math.ceil(required*10.)/10.)


def _electrical_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
    *,
    building_rotation_deg: float = 0.0,
) -> CadDisciplineFileContract | None:
    devices = _rows(composition.get("devices"))
    power_devices = [row for row in devices
                     if row.get("device_type") not in {"light", "light_fixture", "lighting_fixture", "ceiling_light"}
                     and _mapping(row.get("properties")).get("render_scope") != "electrical_sld"]
    circuits = _semantic_ids(devices, "circuit_id")
    if not devices and not circuits:
        return None
    from app.services.generators.ceiling_finish_model import exposure_label, validate_ceiling_finishes

    floor_rows = _rows(composition.get("floors"))
    finishes = validate_ceiling_finishes(floor_rows)
    source_rooms_by_floor = {int(row["floor_number"]): _rows(row.get("rooms")) for row in floor_rows}
    missing_finish_floors = {floor for floor in floors if not source_rooms_by_floor.get(floor)
                            or any(str(room.get("id")) not in finishes and not exposure_label(room)
                                   for room in source_rooms_by_floor[floor])}
    ceiling_gap = EngineeringGap(
        code="CEILING_FINISH_SOURCE_GAP",
        discipline="electrical",
        severity="blocking",
        message="Ceiling-finish/grid model not supplied; no grid inferred from room outlines.",
        source_path="dxf_composition.floors[*].rooms",
    )
    sheets: list[CadSheetContract] = [
        _sheet(
            "E-000",
            "E-000",
            "ELECTRICAL LEGEND AND DESIGN BASIS",
            "electrical_basis",
            ("legend", "service", "standards", "assumptions", "gaps"),
            scale="NTS",
        )
    ]
    for floor in floors:
        rcp_policy = CadViewportPolicy(
            preferred_scale=50, annotation_rail_width_mm=50.0,
            top_annotation_band_height_mm=16.0, bottom_annotation_band_height_mm=32.0,
            allow_annotation_crossings=True,
        )
        top_notes: list[str] = []
        source_lights = {str(row.get("id")): row for row in devices
                         if lighting_plan_device_kind(str(row.get("device_type"))) == "lighting_fixture"}
        for switch in devices:
            properties = _mapping(switch.get("properties"))
            if (switch.get("floor_number") != floor
                    or lighting_plan_device_kind(str(switch.get("device_type"))) != "switch"):
                continue
            top_notes.extend(
                f"{switch.get('label')} > {source_lights[str(identity)].get('label')}: REVIEW DOOR CLEARANCE"
                for identity, path in _mapping(properties.get("door_clear_control_paths")).items()
                if not path and str(identity) in source_lights
                and source_lights[str(identity)].get("floor_number") == floor)
            if not properties.get("stair_shaft_id"):
                continue
            controlled = properties.get("controlled_device_ids", properties.get("controls", properties.get("controlled_devices", [])))
            if not isinstance(controlled, list):
                raise ValueError("RCP_CONTROL_SOURCE_NEEDS_DATA")
            for identity in controlled:
                light = source_lights.get(str(identity))
                if light is not None and light.get("floor_number") != floor:
                    top_notes.append(f"{switch.get('label')} TO {light.get('label')} / E-1{int(light['floor_number']):02d}")
        exposed = [exposure_label(room) for room in source_rooms_by_floor.get(floor, []) if exposure_label(room)]
        top_notes.extend((RCP_FINISH_GAP_NOTE if floor in missing_finish_floors else
                          "NO SUSPENDED CEILING / " + ", ".join(exposed) if exposed else RCP_FINISH_EXPLICIT_NOTE,
                          RCP_BASELINE_NOTE))
        measured_top = _rcp_finish_note_reservation(top_notes, usable_cad_viewport_size_mm(rcp_policy)[0]-4.) + 1.5
        rcp_policy = replace(rcp_policy, top_annotation_band_height_mm=max(
            rcp_policy.top_annotation_band_height_mm, math.ceil(measured_top*10.)/10.))
        finish_notes = [f"{room.get('name', 'Room')}: {finishes[str(room['id'])].label}"
                        for row in floor_rows if row.get("floor_number") == floor
                        for room in _rows(row.get("rooms")) if str(room.get("id")) in finishes]
        if finish_notes:
            rcp_policy = replace(rcp_policy, bottom_annotation_band_height_mm=32.0 +
                _rcp_finish_note_reservation(finish_notes, usable_cad_viewport_size_mm(rcp_policy)[0] - 4.0))
        power_policy = CadViewportPolicy(
            preferred_scale=50, annotation_rail_width_mm=45.0,
            top_annotation_band_height_mm=20.0, bottom_annotation_band_height_mm=32.0,
            allow_annotation_crossings=True,
            allow_annotation_outline_targets=True,
            local_source_annotation_banks=True,
        )
        floor_bounds = _floor_device_coordination_bounds(composition, floor, power_devices)
        needs_power_zones = (floor_bounds is not None
                            and any(row.get("floor_number") == floor for row in power_devices)
                            and (floor in (1, 2) or not _bounds_fit_viewport_at_scale(
                                floor_bounds, power_policy, 50, building_rotation_deg=building_rotation_deg,
                            )))
        sheets.extend(
            (
                _sheet(
                    f"E-1{floor:02d}",
                    f"E-1{floor:02d}",
                    f"LIGHTING / RCP - LEVEL {floor}",
                    "lighting_rcp",
                    ("rooms", "lights", "switches", "controls", "circuit_ids", "legend"),
                    floor=floor,
                    viewport_policy=rcp_policy,
                ),
                _sheet(
                    f"E-2{floor:02d}",
                    f"E-2{floor:02d}",
                    f"POWER PLAN - LEVEL {floor}" + (" - OVERVIEW" if needs_power_zones else ""),
                    "power_plan",
                    ("rooms", "receptacles", "dedicated_loads", "circuit_ids", "panel_home_runs"),
                    floor=floor,
                    viewport_policy=power_policy,
                ),
            )
        )
        floor_rooms = [room for level in _rows(composition.get("floors"))
                       if level.get("floor_number") == floor for room in _rows(level.get("rooms"))]
        ceiling_devices = [row for row in devices if row.get("floor_number") == floor
                           and lighting_plan_device_kind(str(row.get("device_type"))) is not None]
        rcp = next(row for row in sheets if row.sheet_id == f"E-1{floor:02d}")
        selected_rcp_policy = rcp.viewport_policy
        assert selected_rcp_policy is not None
        rcp_policy = selected_rcp_policy
        rail_height = usable_cad_viewport_size_mm(rcp_policy)[1] - 2 * rcp_policy.annotation_rail_gutter_mm
        # Worst-case full-name reservations: no dependence on UUID/routing order.
        if len(floor_rooms) + len(ceiling_devices) > 2 * int(rail_height // 11.0):
            details = []
            if any(not row.get("room_id") for row in ceiling_devices):
                identity = f"E-1{floor:02d}-D01"
                details.append(_sheet(identity, identity,
                    f"LIGHTING / RCP - LEVEL {floor} - FULL FLOOR DETAIL",
                    "lighting_rcp", ("rooms", "stairs", "lights", "switches", "controls", "circuit_ids", "full_floor_source_scope"),
                    floor=floor, scale="1:50", rcp_annotation_mode="full_detail",
                    viewport_policy=_full_floor_rcp_detail_policy(composition, floor, ceiling_devices,
                        len(floor_rooms), rcp_policy, building_rotation_deg)))
            else:
                for index, room in enumerate(sorted(floor_rooms, key=lambda row: (
                        min((p[1] for p in _room_points(row)), default=0),
                        min((p[0] for p in _room_points(row)), default=0), str(row.get("id")))), 1):
                    points = _room_points(room)
                    if not points or not room.get("id"):
                        raise ValueError(f"E-1{floor:02d}: RCP detail requires actual room boundary/ID")
                    room_id = str(room["id"])
                    bounds = (min(p[0] for p in points)-400., min(p[1] for p in points)-400.,
                              max(p[0] for p in points)+400., max(p[1] for p in points)+400.)
                    identity = f"E-1{floor:02d}-R{index:02d}"
                    details.append(_sheet(identity, identity,
                        f"LIGHTING / RCP - LEVEL {floor} - {room.get('name', room_id)}",
                        "lighting_rcp", ("rooms", "lights", "switches", "controls", "circuit_ids", "source_crop"),
                        floor=floor, scale="1:50",
                        viewport_policy=_room_rcp_detail_policy(
                            bounds, rcp_policy, building_rotation_deg=building_rotation_deg),
                        viewport_crop_mode="source_rcp_room", viewport_crop_source_id=room_id,
                        viewport_crop_bounds_mm=bounds, rcp_annotation_mode="full_detail"))
            _, footer_height = annotation_legend_vertical_layout(1 + math.ceil(len(details)/3))
            sheets[sheets.index(rcp)] = replace(rcp, drawing_title=rcp.drawing_title+" - OVERVIEW",
                rcp_annotation_mode="linked_overview", rcp_detail_sheet_ids=tuple(row.sheet_id for row in details),
                viewport_policy=_rcp_linked_overview_policy(replace(rcp_policy,
                    bottom_legend_reserved_height_mm=footer_height,
                    bottom_annotation_band_height_mm=rcp_policy.bottom_annotation_band_height_mm+footer_height),
                    len(floor_rooms), len(ceiling_devices)),
                required_features=(*rcp.required_features, "full_name_legend", "enlarged_sheet_links"))
            overview_index = next(index for index, row in enumerate(sheets) if row.sheet_id == rcp.sheet_id)
            sheets[overview_index+1:overview_index+1] = details
        if needs_power_zones:
            assert floor_bounds is not None
            from app.services.generators.cad_font_profile import canonical_cad_font

            # A full outlet name and the next 3.5 mm stair step must both fit.
            # The measured text includes the same 2 mm allowance as the emitter.
            outlet_name = get_electrical_symbol("outlet").label
            outlet_label_width = canonical_cad_font(3.).text_width(outlet_name) + 2.0
            rail_width = max(power_policy.annotation_rail_width_mm,
                             math.ceil(power_policy.annotation_rail_gutter_mm + 3.5 + outlet_label_width))
            zone_policy = replace(power_policy, allowed_scales=(50,), allowed_twists_deg=(0,),
                                  annotation_rail_width_mm=rail_width, oversize_fallback="fail_closed")
            initial_zones = _sanitary_plan_zone_bounds(
                floor_bounds, zone_policy, building_rotation_deg=building_rotation_deg)
            zones = _density_limited_power_zone_bounds(initial_zones, zone_policy,
                [row for row in power_devices if row.get("floor_number") == floor], floor_rooms)
            direction_landings = _power_direction_landing_bounds(composition, floor)
            for index, bounds in enumerate(zones, 1):
                bounds, context_policy = _power_zone_stair_context(bounds, zone_policy,
                    direction_landings, building_rotation_deg=building_rotation_deg)
                sheet_id = f"E-2{floor:02d}-Z{index:02d}"
                sheets.append(_sheet(
                    sheet_id, sheet_id, f"POWER PLAN - LEVEL {floor} - ZONE {index}", "power_plan",
                    ("rooms", "receptacles", "dedicated_loads", "circuit_ids", "source_crop"),
                    floor=floor, scale="1:50", viewport_policy=context_policy,
                    viewport_crop_mode="source_plan_zone", viewport_crop_source_id=f"F{floor}-POWER-Z{index:02d}",
                    viewport_crop_bounds_mm=bounds,
                    power_annotation_mode="full_detail" if floor in (1, 2) else "full",
                ))
            if floor in (1, 2):
                targets = tuple(row.sheet_id for row in sheets
                                if row.floor_number == floor and row.model_kind == "power_plan"
                                and row.viewport_crop_mode == "source_plan_zone")
                # Reserve actual legend rows before fitting; enlarged zone bays
                # retain their original1:50 physical size and source coverage.
                floor_types = {(str(row.get("device_type")), str(row.get("label") or "").split('-')[0])
                               for row in power_devices if row.get("floor_number") == floor}
                legend_rows = math.ceil(len(floor_types)/3)
                _, footer_height = annotation_legend_vertical_layout(legend_rows+math.ceil(len(targets)/3))
                overview = next(row for row in sheets if row.sheet_id == f"E-2{floor:02d}")
                overview_policy = replace(power_policy,
                    paper_format="A2", preferred_scale=100, allowed_scales=(100,),
                    oversize_fallback="fail_closed",
                    drawing_zone_width_mm=574., drawing_zone_height_mm=333.,
                    bottom_legend_reserved_height_mm=footer_height,
                    bottom_annotation_band_height_mm=32+max(footer_height-15, 0))
                # A geometry-only fit cannot predict enlarged direction glyphs
                # and numerical ink. Declare the approved A2/1:100 overview;
                # never silently fall back to1:150 after static text fitting.
                sheets[sheets.index(overview)] = replace(overview,
                    power_annotation_mode="linked_overview", power_detail_sheet_ids=targets,
                    scale="1:100",
                    viewport_policy=overview_policy,
                    required_features=(*overview.required_features, "full_name_legend", "enlarged_sheet_links"))
    # The complete SLD includes a readable source-grounding/real-power rail.
    # Its schematic paper profile is separate from the physical plan scales.
    sld_policy = electrical_sld_viewport_policy()
    sheets.extend(
        (
            _sheet(
                "E-601",
                "E-601",
                "SINGLE LINE DIAGRAM",
                "electrical_single_line_diagram",
                ("utility", "meter", "main_protection", "panel_bus", "branches", "neutral_ground", "earth", "solar_state"),
                scale="NTS",
                viewport_policy=sld_policy,
            ),
            _sheet(
                "E-602",
                "E-602",
                "PANEL AND LOAD SCHEDULE",
                "panel_load_schedule",
                ("circuit_ids", "phases", "loads", "breakers", "wires", "conduits", "totals", "demand"),
                scale="NTS",
            ),
        )
    )
    return CadDisciplineFileContract(
        discipline="electrical",
        file_name="E-ELECTRICAL.dxf",
        sheets=tuple(
            replace(sheet, source_status="needs_engineer_input", gap_codes=(ceiling_gap.code,))
            if ((sheet.model_kind == "electrical_basis" and missing_finish_floors)
                or (sheet.model_kind == "lighting_rcp" and sheet.floor_number in missing_finish_floors))
            else sheet
            for sheet in sheets
        ),
        standards=authority_refs_for("electrical"),
        gaps=(ceiling_gap,) if missing_finish_floors else (),
        final_status="NEEDS_ENGINEER_INPUT" if missing_finish_floors else "NEEDS_ENGINEER_REVIEW",
    )


def with_panel_schedule_pages(package: CadPackageContract, presentation: Any) -> CadPackageContract:
    """Index every readable panel continuation in the existing CAD package."""
    files = []
    for discipline in package.files:
        sheets = []
        for sheet in discipline.sheets:
            if discipline.discipline != "electrical" or sheet.sheet_id != "E-602":
                sheets.append(sheet)
                continue
            for index, page in enumerate(presentation.pages, 1):
                sheets.append(replace(
                    sheet, sheet_id=page.sheet_id, sheet_number=page.sheet_id,
                    drawing_title=page.title,
                    model_kind="panel_load_schedule" if page.kind == "main" else "panel_protective_detail",
                    page_number=index, page_count=len(presentation.pages),
                    required_features=tuple(dict.fromkeys((*sheet.required_features, "panel_header", "source_fields", "page_index"))),
                ))
        files.append(replace(discipline, sheets=tuple(sheets)))
    return replace(package, files=tuple(files))


def with_sanitary_schedule_pages(package: CadPackageContract, presentation: Any) -> CadPackageContract:
    """Declare readable P continuations and source gaps before basis pagination."""
    definitions = {
        "SANITARY_CATALOG_NAME_SOURCE_GAP": (
            "Fixture catalog selection or human product name is pending; no product/price approval claimed.",
            "drawing_set.composition.fixtures.catalog_ref",
        ),
        "SANITARY_FIXTURE_ROOM_SOURCE_GAP": (
            "Fixture room reference has no human room name in this source snapshot.",
            "drawing_set.composition.fixtures.room_id",
        ),
        "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP": (
            "Route endpoint identities, plan/vertical/installed lengths and BOQ basis require source verification; NTS is not takeoff.",
            "drawing_set.composition.routes.vertices/source_ref",
        ),
    }
    files = []
    for discipline in package.files:
        if discipline.discipline != "sanitary":
            files.append(discipline)
            continue
        sheets = []
        codes = {code for page in presentation.pages for code in page.gap_codes}
        for sheet in discipline.sheets:
            if sheet.model_kind not in {"fixture_schedule", "pipe_route_schedule"}:
                sheets.append(replace(sheet, gap_codes=tuple(dict.fromkeys((*sheet.gap_codes, *sorted(codes)))),
                                      source_status="needs_engineer_input")
                              if sheet.model_kind == "sanitary_basis" and codes else sheet)
                continue
            for page in presentation.pages:
                if page.model_kind != sheet.model_kind:
                    continue
                sheets.append(replace(
                    sheet, sheet_id=page.sheet_id, sheet_number=page.sheet_id,
                    drawing_title=f"{page.title} ({page.page_number}/{page.page_count})",
                    page_number=page.page_number, page_count=page.page_count,
                    gap_codes=tuple(dict.fromkeys((*sheet.gap_codes, *page.gap_codes))),
                    source_status="needs_engineer_input" if page.gap_codes else sheet.source_status,
                    required_features=tuple(dict.fromkeys((*sheet.required_features, "full_names", "readable_cells", "page_index"))),
                    viewport_policy=CadViewportPolicy(preferred_scale=100, allowed_scales=(100,)),
                ))
        gaps = list(discipline.gaps)
        existing = {gap.code for gap in gaps}
        for code in sorted(codes - existing):
            message, path = definitions[code]
            gaps.append(EngineeringGap(code, "sanitary", "blocking", message, path))
        files.append(replace(discipline, sheets=tuple(sheets), gaps=tuple(gaps),
                             final_status="NEEDS_ENGINEER_INPUT" if gaps else discipline.final_status))
    return replace(package, files=tuple(files))


def with_sanitary_fixture_source_gaps(
    package: CadPackageContract, composition: Mapping[str, Any],
) -> CadPackageContract:
    """Keep each code open for the fixtures that still lack evidence. Nominal dimensions never count."""
    from app.services.generators.sanitary_installation_evidence import gap_fixtures, installation_points, pending

    fixtures = _rows(composition.get("fixtures"))
    if not fixtures:
        return package
    points = installation_points(composition, package.lineage["design_run_id"])
    definitions = (
        ("SANITARY_FIXTURE_HOST_SOURCE_GAP",
         "Fixture symbols have nominal footprints; physical host/mounting selection requires engineer input.",
         "drawing_set.composition.fixtures[*].presentation.host_status"),
        ("SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
         "Fixture route endpoints are source anchors, not verified physical outlets; connection selection requires engineer input.",
         "drawing_set.composition.fixtures[*].presentation.port_status"),
        ("SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP",
         "Nominal placement does not approve installation clearances; verify selected products, door sweeps and shower zone/tray intent.",
         "drawing_set.composition.fixtures[*].presentation"),
    )
    open_gaps = []
    for code, message, source_path in definitions:
        rows = gap_fixtures(points, code)
        if not rows:
            continue
        if len(rows) < len(points):
            # The sheet note has no room for reasons. The ledger row lists what each fixture lacks.
            message += f" Open at {len(rows)} of {len(points)}: " + ", ".join(row["display_id"] for row in rows) + "."
        open_gaps.append(EngineeringGap(code, "sanitary", "blocking", message, source_path, fixtures=tuple(
            FixtureGapPoint(**{**row, "missing": tuple(row["missing"])}) for row in rows)))
    files = []
    for file in package.files:
        if file.discipline != "sanitary":
            files.append(file)
            continue
        sheets = []
        for sheet in file.sheets:
            selected = [row for row in fixtures if sheet.floor_number is None
                        or row.get("floor_number") == sheet.floor_number]
            if sheet.model_kind == "wet_room_detail":
                selected = [row for row in selected if str(row.get("room_id") or "") == sheet.viewport_crop_source_id]
            shown = {str(row.get("fixture_id") or row.get("id") or "") for row in selected}
            on_sheet = [point for point in points if point.fixture_id in shown]
            codes = {gap.code for gap in open_gaps if pending(on_sheet, gap.code)}
            # Complete evidence is not an approval, so the status stays with the engineer.
            sheets.append(replace(sheet, source_status="needs_engineer_input",
                gap_codes=tuple(sorted(set(sheet.gap_codes) | codes))) if selected else sheet)
        existing = {gap.code for gap in file.gaps}
        files.append(replace(file, sheets=tuple(sheets),
            gaps=(*file.gaps, *(gap for gap in open_gaps if gap.code not in existing)),
            final_status="NEEDS_ENGINEER_INPUT"))
    return replace(package, files=tuple(files))


def with_gap_review(package: CadPackageContract, review: Any) -> CadPackageContract:
    """Drop only codes answered by this Run's evidence. The caller keeps every closed code in the gap ledger."""
    if review.run_id != package.lineage["design_run_id"]:
        raise ValueError("Source gap review belongs to a different design run")
    if not review.codes and not review.narrowed:
        return package
    files = []
    for file in package.files:
        gaps = tuple(replace(gap, message=review.narrowed.get(gap.code, gap.message))
                     for gap in file.gaps if gap.code not in review.codes)
        # Closing one code never upgrades the source status of a sheet or a discipline.
        files.append(replace(file, gaps=gaps, sheets=tuple(
            replace(sheet, gap_codes=tuple(code for code in sheet.gap_codes if code not in review.codes))
            for sheet in file.sheets)))
    return replace(package, files=tuple(files))


def with_electrical_source_gaps(
    package: CadPackageContract,
    topology: Mapping[str, Any] | None,
) -> CadPackageContract:
    """Bind frozen service gaps to sheets and assumptions without recalculation."""
    service = _mapping(_mapping(topology).get("service_equipment"))
    gaps: list[EngineeringGap] = []
    for name in (
        "metering_type", "incoming_fuse_required", "phase_indicator_required",
        "main_breaker_type", "main_breaker_poles",
    ):
        entry = _mapping(service.get(name))
        if entry.get("value") is not None and entry.get("source_status") not in (
            None, "", "needs_data", "needs_engineer_input",
        ):
            continue
        gaps.append(EngineeringGap(
            code=f"ELECTRICAL_SERVICE_{name.upper()}_GAP",
            discipline="electrical", severity="blocking",
            message=f"Service equipment {name}: needs engineer input or source provenance; no verified selection claimed.",
            source_path=str(_mapping(entry.get("source_ref")).get("source_path")
                            or f"electrical_topology.service_equipment.{name}"),
        ))
    panel = _mapping(_mapping(topology).get("panel_basis"))
    panel_gaps: list[EngineeringGap] = []
    for name in ("bus_rating_a", "usable_ways", "module_capacity", "main_ic_ka",
                 "upstream_panel", "panel_location", "panel_mounting"):
        entry = _mapping(panel.get(name))
        if entry.get("value") is not None and entry.get("source_status") not in (
            None, "", "needs_data", "needs_engineer_input",
        ):
            continue
        panel_gaps.append(EngineeringGap(
            code=f"ELECTRICAL_PANEL_{name.upper()}_GAP", discipline="electrical", severity="blocking",
            message=f"Panel {name}: needs engineer input or source provenance; main AT/circuit count is not a substitute.",
            source_path=str(_mapping(entry.get("source_ref")).get("source_path")
                            or f"electrical_topology.panel_basis.{name}"),
        ))
    layout = _mapping(_mapping(topology).get("panel_layout"))
    if not layout.get("ways") or layout.get("unplaced_circuit_ids") or layout.get("source_status") in (
        None, "", "needs_data", "needs_engineer_input",
    ):
        panel_gaps.append(EngineeringGap(
            code="ELECTRICAL_PANEL_WAY_LAYOUT_GAP", discipline="electrical", severity="blocking",
            message="Panel physical way/phase map needs engineer input; circuit ID parity is not a panel slot map.",
            source_path=str(_mapping(layout.get("source_ref")).get("source_path")
                            or "electrical_topology.panel_layout"),
        ))
    if not gaps and not panel_gaps:
        return package
    affected = {"electrical_basis", "electrical_single_line_diagram", "panel_load_schedule", "panel_protective_detail"}
    files = []
    for discipline in package.files:
        if discipline.discipline != "electrical":
            files.append(discipline)
            continue
        codes = {gap.code for gap in discipline.gaps}
        def sheet_with_gaps(sheet: CadSheetContract) -> CadSheetContract:
            selected = [*gaps] if sheet.model_kind in affected else []
            if sheet.model_kind in {"electrical_basis", "panel_load_schedule", "panel_protective_detail"}:
                selected.extend(panel_gaps)
            if not selected:
                return sheet
            return replace(sheet, source_status="needs_engineer_input",
                           gap_codes=tuple(sorted(set(sheet.gap_codes) | {gap.code for gap in selected})))

        files.append(replace(
            discipline,
            sheets=tuple(sheet_with_gaps(sheet) for sheet in discipline.sheets),
            gaps=(*discipline.gaps, *(gap for gap in (*gaps, *panel_gaps) if gap.code not in codes)),
            final_status="NEEDS_ENGINEER_INPUT",
        ))
    return replace(package, files=tuple(files))


def _floor_room_bounds(
    composition: Mapping[str, Any],
    floor_number: int,
) -> tuple[float, float, float, float] | None:
    points: list[tuple[float, float]] = []
    for floor in _rows(composition.get("floors")):
        if floor.get("floor_number") != floor_number:
            continue
        for room in _rows(floor.get("rooms")):
            try:
                room_points = _room_points(room)
            except (DrawingSetModelError, TypeError, ValueError):
                continue
            if abs(_polygon_area(room_points)) > 0.0:
                points.extend(room_points)
    if not points:
        return None
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def _floor_device_coordination_bounds(
    composition: Mapping[str, Any], floor_number: int,
    devices: Sequence[Mapping[str, Any]],
) -> tuple[float, float, float, float] | None:
    """Coordination views include actual roomless equipment, not only rooms."""
    room_bounds = _floor_room_bounds(composition, floor_number)
    points = [] if room_bounds is None else [(room_bounds[0], room_bounds[1]), (room_bounds[2], room_bounds[3])]
    for row in devices:
        if row.get("floor_number") != floor_number:
            continue
        x, y = row.get("x_mm"), row.get("y_mm")
        # Metadata-only inventory can omit both coordinates. A partial/invalid
        # spatial source must not be silently replaced with zero or a Room.
        if x is None and y is None:
            continue
        try:
            if isinstance(x, bool) or isinstance(y, bool):
                raise ValueError("Boolean coordinate")
            parsed_x, parsed_y = _optional_number(x), _optional_number(y)
            if parsed_x is None or parsed_y is None:
                raise ValueError("Nonfinite coordinate")
            point = parsed_x, parsed_y
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Floor device coordination extent requires finite source coordinates") from exc
        points.append(point)
    if not points:
        return None
    return (min(x for x, _ in points), min(y for _, y in points),
            max(x for x, _ in points), max(y for _, y in points))


def _rcp_linked_overview_policy(
    policy: CadViewportPolicy, room_count: int, device_count: int,
) -> CadViewportPolicy:
    from app.services.generators.cad_font_profile import cad_callout_vertical_metrics

    room_bounds, _ = cad_callout_vertical_metrics(3.5, compact=False)
    device_bounds, _ = cad_callout_vertical_metrics(3.0, compact=True)
    # Reserve a balanced pair of side rails including actual descenders and
    # the placer's2mm gaps. Final static/routing checks still enforce each side.
    required = (math.ceil(room_count/2)*(room_bounds[1]-room_bounds[0]+2.)
                + math.ceil(device_count/2)*(device_bounds[1]-device_bounds[0]+2.)-2.)
    for paper_format in ("A3", "A2", "A1", "A0"):
        width, height = cad_paper_size_mm({"paper_format": paper_format})
        candidate = policy if paper_format == policy.paper_format else replace(
            policy, paper_format=paper_format, oversize_fallback="rcp_linked_overview",
            drawing_zone_width_mm=width-2*SHEET_MARGIN_MM,
            drawing_zone_height_mm=height-2*SHEET_MARGIN_MM-policy.information_band_height_mm-policy.annotation_rail_gutter_mm)
        if usable_cad_viewport_size_mm(candidate)[1]-2*candidate.annotation_rail_gutter_mm >= required:
            return candidate
    raise ValueError("RCP_OVERVIEW_LABEL_CAPACITY: labels exceed standard paper; additional source regions required")


def _room_rcp_detail_policy(
    bounds: tuple[float, float, float, float],
    policy: CadViewportPolicy,
    *,
    building_rotation_deg: float = 0.0,
) -> CadViewportPolicy:
    """Keep A3 1:50 when a room crop fits; escalate standard paper at 1:50 for tall bays."""
    base_policy = replace(
        policy,
        preferred_scale=50,
        allowed_scales=(50,),
        allowed_twists_deg=(0,),
        oversize_fallback="fail_closed",
    )
    if _bounds_fit_viewport_at_scale(
        bounds, base_policy, 50, building_rotation_deg=building_rotation_deg
    ):
        return base_policy
    formats = ("A3", "A2", "A1", "A0")
    start_idx = formats.index(base_policy.paper_format) + 1 if base_policy.paper_format in formats else 1
    for paper_format in formats[start_idx:]:
        width, height = cad_paper_size_mm({"paper_format": paper_format})
        candidate = replace(
            base_policy,
            paper_format=paper_format,
            oversize_fallback="rcp_room_detail",
            drawing_zone_width_mm=width - 2 * SHEET_MARGIN_MM,
            drawing_zone_height_mm=(
                height
                - 2 * SHEET_MARGIN_MM
                - base_policy.information_band_height_mm
                - base_policy.annotation_rail_gutter_mm
            ),
        )
        if _bounds_fit_viewport_at_scale(
            bounds, candidate, 50, building_rotation_deg=building_rotation_deg
        ):
            return candidate
    return base_policy


def _full_floor_rcp_detail_policy(
    composition: Mapping[str, Any], floor: int, devices: Sequence[Mapping[str, Any]],
    room_count: int, policy: CadViewportPolicy, rotation: float,
) -> CadViewportPolicy:
    source = _floor_device_coordination_bounds(composition, floor, devices)
    if source is None:
        raise ValueError("Full-floor RCP detail requires actual source geometry")
    context = expand_plan_bounds_for_coordination_evidence(source)
    for paper_format in ("A3", "A2", "A1", "A0"):
        width, height = cad_paper_size_mm({"paper_format": paper_format})
        candidate = replace(policy, paper_format=paper_format, preferred_scale=50, allowed_scales=(50,),
            allowed_twists_deg=(0,), oversize_fallback="full_floor_rcp_detail",
            drawing_zone_width_mm=width-2*SHEET_MARGIN_MM,
            drawing_zone_height_mm=height-2*SHEET_MARGIN_MM-policy.information_band_height_mm-policy.annotation_rail_gutter_mm)
        paper_height = usable_cad_viewport_size_mm(candidate)[1]-2*candidate.annotation_rail_gutter_mm
        if (room_count+len(devices) <= 2*int(paper_height//11.)
                and _bounds_fit_viewport_at_scale(context, candidate, 50, building_rotation_deg=rotation)):
            return candidate
    raise ValueError("Full-floor RCP detail needs additional source coordination regions beyond standard paper capacity")


def _sanitary_floor_coordination_bounds(
    composition: Mapping[str, Any],
    floor_number: int,
) -> tuple[float, float, float, float] | None:
    """Bound source sanitary work and the rooms that contain its fixtures."""

    points: list[tuple[float, float]] = []
    fixture_room_ids: set[str] = set()
    for fixture in _rows(composition.get("fixtures")):
        if fixture.get("floor_number") != floor_number:
            continue
        try:
            points.append((float(fixture["x_mm"]), float(fixture["y_mm"])))
        except (KeyError, TypeError, ValueError):
            continue
        room_id = str(fixture.get("room_id") or "").strip()
        if room_id:
            fixture_room_ids.add(room_id)

    for route in _rows(composition.get("routes")):
        if route.get("floor_number") != floor_number:
            continue
        for vertex in _rows(route.get("vertices")):
            try:
                points.append((float(vertex["x_mm"]), float(vertex["y_mm"])))
            except (KeyError, TypeError, ValueError):
                continue

    if fixture_room_ids:
        for floor in _rows(composition.get("floors")):
            if floor.get("floor_number") != floor_number:
                continue
            for room in _rows(floor.get("rooms")):
                room_id = str(
                    _mapping(room.get("source_ref")).get("source_id")
                    or room.get("id")
                    or ""
                ).strip()
                if room_id not in fixture_room_ids:
                    continue
                try:
                    room_points = _room_points(room)
                except (DrawingSetModelError, TypeError, ValueError):
                    continue
                if abs(_polygon_area(room_points)) > 0.0:
                    points.extend(room_points)

    if not points:
        return None
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def hip_rainwater_viewport_policy(planes: object) -> CadViewportPolicy | None:
    """Use the same sheet for the source view and its A-301 discipline copy."""
    from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

    if not isinstance(planes, list) or len(planes) != 1:
        return None
    props = _mapping(_mapping(planes[0]).get("properties"))
    layout = _mapping(props.get("drainage_layout"))
    if (_mapping(props.get("solved_geometry")).get("solver_id") != DECLARED_HIP_SOLVER_ID
            or len(_rows(layout.get("outlets"))) != 6 or len(_rows(layout.get("gutters"))) != 6
            or not _mapping(props.get("drainage_hydraulics")).get("conveyance")):
        return None
    return CadViewportPolicy(
        paper_format="A1", preferred_scale=100, allowed_scales=(100,), allowed_twists_deg=(0,),
        oversize_fallback="hip_six_eave_schedule", drawing_zone_width_mm=821., drawing_zone_height_mm=507.,
    )


def electrical_sld_viewport_policy() -> CadViewportPolicy:
    """Share the readable schematic paper profile across every export path."""
    width, height = cad_paper_size_mm({"paper_format": "A2"})
    return CadViewportPolicy(
        paper_format="A2", drawing_zone_width_mm=width - 2 * SHEET_MARGIN_MM,
        drawing_zone_height_mm=height - 2 * SHEET_MARGIN_MM - TITLE_BLOCK_HEIGHT_MM - 7.0,
        oversize_fallback="fail_closed",
    )


def cad_paper_size_mm(policy: object | None) -> tuple[float, float]:
    """Only declared standard landscape formats may control plot dimensions."""
    name = (policy.get("paper_format", "A3") if isinstance(policy, Mapping)
            else getattr(policy, "paper_format", "A3"))
    sizes = {"A3": (420., 297.), "A2": (594., 420.), "A1": (841., 594.), "A0": (1189., 841.)}
    if name not in sizes:
        raise ValueError(f"Unsupported CAD paper format: {name!r}")
    return sizes[name]


def usable_cad_viewport_size_mm(policy: object | None) -> tuple[float, float]:
    """Reserve identical physical bands for source crops and final fitting."""
    sheet_width, sheet_height = cad_paper_size_mm(policy)
    width = float(getattr(policy, "drawing_zone_width_mm", A3_DRAWING_VIEWPORT_WIDTH_MM))
    height = float(getattr(policy, "drawing_zone_height_mm", A3_DRAWING_VIEWPORT_HEIGHT_MM))
    rail = float(getattr(policy, "annotation_rail_width_mm", 0.0))
    information = float(getattr(policy, "information_band_height_mm", TITLE_BLOCK_HEIGHT_MM))
    gutter = float(getattr(policy, "annotation_rail_gutter_mm", SHEET_MARGIN_MM))
    top = float(getattr(policy, "top_annotation_band_height_mm", 0.0))
    bottom = float(getattr(policy, "bottom_annotation_band_height_mm", 0.0))
    if not all(math.isfinite(value) for value in (width, height, rail, information, gutter, top, bottom)):
        raise ValueError("invalid paper viewport reservation")
    return (min(width, sheet_width-2*SHEET_MARGIN_MM)-2*rail,
            min(height, sheet_height-2*SHEET_MARGIN_MM-information-gutter)-top-bottom)


def _bounds_fit_viewport_at_scale(
    bounds: tuple[float, float, float, float],
    policy: CadViewportPolicy,
    scale: int,
    *,
    building_rotation_deg: float = 0.0,
) -> bool:
    width = max(bounds[2] - bounds[0], 1.0)
    height = max(bounds[3] - bounds[1], 1.0)
    paper_width, paper_height = usable_cad_viewport_size_mm(policy)
    if paper_width <= 0.0 or paper_height <= 0.0:
        return False
    orientations: list[tuple[float, float]] = []
    for twist_deg in policy.allowed_twists_deg:
        angle = math.radians((building_rotation_deg - twist_deg) % 180.0)
        cosine = abs(math.cos(angle))
        sine = abs(math.sin(angle))
        orientations.append(
            (
                width * cosine + height * sine,
                width * sine + height * cosine,
            )
        )
    return any(
        model_width * CAD_VIEWPORT_FIT_PADDING <= paper_width * scale
        and model_height * CAD_VIEWPORT_FIT_PADDING <= paper_height * scale
        for model_width, model_height in orientations
    )


def _power_direction_landing_bounds(composition: Mapping[str, Any], floor: int
        ) -> tuple[tuple[float, float, float, float], ...]:
    bounds = []
    for stair in _rows(composition.get("stair_shafts")):
        if floor not in (stair.get("bottom_floor_number"), stair.get("top_floor_number")):
            continue
        geometry = _mapping(_mapping(stair.get("properties")).get("stair_geometry"))
        if not geometry:
            continue
        landings = _rows(geometry.get("landings"))
        if len(landings) != 3:
            raise ValueError("POWER_ZONE_STAIR_CONTEXT: incomplete source landings")
        landing = landings[2 if floor == stair.get("top_floor_number") else 0]
        vertices = landing.get("vertices_mm")
        if (not isinstance(vertices, (list, tuple)) or len(vertices) != 4
                or any(not isinstance(point, (list, tuple)) or len(point) != 3
                       or any(type(value) not in (int, float) or not math.isfinite(value)
                              for value in point) for point in vertices)):
            raise ValueError("POWER_ZONE_STAIR_CONTEXT: invalid source landing vertices")
        xs, ys = [point[0] for point in vertices], [point[1] for point in vertices]
        bounds.append((min(xs), min(ys), max(xs), max(ys)))
    return tuple(bounds)


def _power_zone_stair_context(
    bounds: tuple[float, float, float, float], policy: CadViewportPolicy,
    landing_bounds: Sequence[tuple[float, float, float, float]], *, building_rotation_deg: float,
) -> tuple[tuple[float, float, float, float], CadViewportPolicy]:
    """Keep complete source direction landings, not arbitrary grid slivers."""
    expanded = bounds
    remaining = list(landing_bounds)
    margin = .5*int(policy.preferred_scale or 50)
    while remaining:
        touching = [landing for landing in remaining if (
            min(expanded[2], landing[2]) > max(expanded[0], landing[0])
            and min(expanded[3], landing[3]) > max(expanded[1], landing[1]))]
        if not touching:
            break
        for x0, y0, x1, y1 in touching:
            expanded = (min(expanded[0], x0-margin), min(expanded[1], y0-margin),
                        max(expanded[2], x1+margin), max(expanded[3], y1+margin))
        remaining = [landing for landing in remaining if landing not in touching]
    scale = int(policy.preferred_scale or 50)
    if expanded == bounds or _bounds_fit_viewport_at_scale(expanded, policy, scale,
            building_rotation_deg=building_rotation_deg):
        return expanded, policy
    formats = ("A3", "A2", "A1", "A0")
    for paper_format in formats[formats.index(policy.paper_format)+1:]:
        width, height = cad_paper_size_mm({"paper_format": paper_format})
        candidate = replace(policy, paper_format=paper_format,
            oversize_fallback="power_zone_stair_context",
            drawing_zone_width_mm=width-2*SHEET_MARGIN_MM,
            drawing_zone_height_mm=height-2*SHEET_MARGIN_MM-policy.information_band_height_mm-policy.annotation_rail_gutter_mm)
        if _bounds_fit_viewport_at_scale(expanded, candidate, scale, building_rotation_deg=building_rotation_deg):
            return expanded, candidate
    raise ValueError("POWER_ZONE_STAIR_CONTEXT: complete direction landing exceeds standard paper")


def _axis_plan_zone_windows(
    minimum: float,
    maximum: float,
    capacity_mm: float,
) -> tuple[tuple[float, float], ...]:
    span = max(maximum - minimum, 1.0)
    if span <= capacity_mm:
        return ((minimum, maximum),)
    overlap = min(PLAN_ZONE_OVERLAP_MM, capacity_mm / 4.0)
    step_capacity = max(capacity_mm - overlap, capacity_mm / 2.0)
    count = max(2, math.ceil((span - overlap) / step_capacity))
    step = (span - capacity_mm) / (count - 1)
    return tuple(
        (minimum + index * step, minimum + index * step + capacity_mm)
        for index in range(count)
    )


def _sanitary_plan_zone_bounds(
    floor_bounds: tuple[float, float, float, float],
    policy: CadViewportPolicy,
    *,
    building_rotation_deg: float = 0.0,
) -> tuple[tuple[float, float, float, float], ...]:
    scale = int(policy.preferred_scale or 50)
    usable_width, usable_height = usable_cad_viewport_size_mm(policy)
    if usable_width <= 0.0 or usable_height <= 0.0:
        raise ValueError("Sanitary plan annotation rails leave no enlarged-zone viewport")
    expanded = (
        floor_bounds[0] - PLAN_ZONE_CONTEXT_MARGIN_MM,
        floor_bounds[1] - PLAN_ZONE_CONTEXT_MARGIN_MM,
        floor_bounds[2] + PLAN_ZONE_CONTEXT_MARGIN_MM,
        floor_bounds[3] + PLAN_ZONE_CONTEXT_MARGIN_MM,
    )
    projected_capacity_x = usable_width * scale / CAD_VIEWPORT_FIT_PADDING
    projected_capacity_y = usable_height * scale / CAD_VIEWPORT_FIT_PADDING
    angle = math.radians(building_rotation_deg % 180.0)
    cosine = abs(math.cos(angle))
    sine = abs(math.sin(angle))
    if sine < 1e-9:
        source_capacity_x = projected_capacity_x
        source_capacity_y = projected_capacity_y
    elif cosine < 1e-9:
        source_capacity_x = projected_capacity_y
        source_capacity_y = projected_capacity_x
    else:
        source_width = max(expanded[2] - expanded[0], 1.0)
        source_height = max(expanded[3] - expanded[1], 1.0)
        source_aspect = source_width / source_height
        source_capacity_y = min(
            projected_capacity_x / (cosine * source_aspect + sine),
            projected_capacity_y / (sine * source_aspect + cosine),
        )
        source_capacity_x = source_capacity_y * source_aspect
    # Leave one model-space millimetre below the exact mathematical limit so
    # both the contract and renderer make the same decision at a float edge.
    capacity_x = max(source_capacity_x - 1.0, 1.0)
    capacity_y = max(source_capacity_y - 1.0, 1.0)
    x_windows = _axis_plan_zone_windows(expanded[0], expanded[2], capacity_x)
    y_windows = _axis_plan_zone_windows(expanded[1], expanded[3], capacity_y)
    return tuple(
        (x_window[0], y_window[0], x_window[1], y_window[1])
        for y_window in reversed(y_windows)
        for x_window in x_windows
    )


def _density_limited_power_zone_bounds(
    zones: Sequence[tuple[float, float, float, float]], policy: CadViewportPolicy,
    devices: Sequence[Mapping[str, Any]], rooms: Sequence[Mapping[str, Any]],
) -> tuple[tuple[float, float, float, float], ...]:
    """Split source crops before rendering when full-name rails are overfull."""
    height = usable_cad_viewport_size_mm(policy)[1] - 2*policy.annotation_rail_gutter_mm
    capacity = 2*int(height // 11.)
    if capacity < 1:
        raise ValueError("Power detail has no full-name annotation capacity")
    # Sparse contracts need no spatial density query (some metadata-only
    # consumers intentionally do not carry renderable device coordinates).
    if len(devices)+len(rooms) <= capacity:
        return tuple(zones)
    try:
        points = [(float(row["x_mm"]), float(row["y_mm"])) for row in devices]
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Dense power detail requires source coordinates") from error
    if any(not all(math.isfinite(value) for value in point) for point in points):
        raise ValueError("Power detail requires finite source coordinates")
    room_bounds = [(min(x for x, y in boundary), min(y for x, y in boundary),
                    max(x for x, y in boundary), max(y for x, y in boundary))
                   for row in rooms if (boundary := _room_points(row))]

    def count(box: tuple[float, float, float, float]) -> int:
        return (sum(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in points)
                + sum(box[0] <= room[0] and box[1] <= room[1]
                      and room[2] <= box[2] and room[3] <= box[3] for room in room_bounds))

    def split(box: tuple[float, float, float, float], depth: int) -> list[tuple[float, float, float, float]]:
        if count(box) <= capacity:
            return [box]
        # Preserve the canonical shared context so device footprints near the
        # cut remain present in at least one view, rather than clipping ink.
        overlap = PLAN_ZONE_OVERLAP_MM/2
        candidates = []
        for axis in (0, 1):
            if box[axis+2]-box[axis] <= 2*overlap+1.:
                continue
            middle = (box[axis]+box[axis+2])/2
            low, high = list(box), list(box)
            low[axis+2], high[axis] = middle+overlap, middle-overlap
            children = ((low[0], low[1], low[2], low[3]), (high[0], high[1], high[2], high[3]))
            candidates.append((max(count(child) for child in children), axis, children))
        if depth >= 8 or not candidates:
            raise ValueError("Power detail density cannot be split with source context; engineer input required")
        _, _, children = min(candidates, key=lambda row: (row[0], row[1]))
        return [result for child in children for result in split(child, depth+1)]

    result = tuple(dict.fromkeys(result for zone in zones for result in split(zone, 0)))
    if len(result) > 64:
        raise ValueError("Power detail density exceeds bounded sheet capacity; engineer input required")
    return result


def _wet_room_fixture_zone_bounds(
    room_points: Sequence[tuple[float, float]],
    fixture_bounds: Sequence[tuple[float, float, float, float]],
    policy: CadViewportPolicy,
) -> tuple[tuple[float, float, float, float], ...]:
    """Create deterministic 1:25 coordination crops around source fixtures.

    An oversized wet room can contain a large amount of empty floor area. The
    detail contract therefore covers complete declared fixture envelopes rather
    than inventing an arbitrary room grid or silently reducing the scale.
    """

    if not room_points or not fixture_bounds:
        return ()
    usable_width, usable_height = usable_cad_viewport_size_mm(policy)
    scale = int(policy.preferred_scale or 25)
    if usable_width <= 0.0 or usable_height <= 0.0:
        raise ValueError("Wet-room annotation rails leave no detail viewport")

    room_bounds = (
        min(point[0] for point in room_points) - WET_ROOM_CONTEXT_MARGIN_MM,
        min(point[1] for point in room_points) - WET_ROOM_CONTEXT_MARGIN_MM,
        max(point[0] for point in room_points) + WET_ROOM_CONTEXT_MARGIN_MM,
        max(point[1] for point in room_points) + WET_ROOM_CONTEXT_MARGIN_MM,
    )
    capacity_x = max(usable_width * scale / CAD_VIEWPORT_FIT_PADDING - 1.0, 1.0)
    capacity_y = max(usable_height * scale / CAD_VIEWPORT_FIT_PADDING - 1.0, 1.0)
    crop_width = min(room_bounds[2] - room_bounds[0], capacity_x)
    crop_height = min(room_bounds[3] - room_bounds[1], capacity_y)

    def centered_window(
        center: float,
        minimum: float,
        maximum: float,
        size: float,
    ) -> tuple[float, float]:
        start = max(minimum, min(center - size / 2.0, maximum - size))
        return (start, start + size)

    crops: list[tuple[float, float, float, float]] = []
    for bounds in sorted(fixture_bounds, key=lambda row: (-(row[1]+row[3])/2, (row[0]+row[2])/2, row)):
        if (bounds[2]-bounds[0] > crop_width or bounds[3]-bounds[1] > crop_height):
            raise ValueError("CAD_WET_ROOM_DETAIL_FOOTPRINT_OVERFLOW: source fixture cannot fit at 1:25")
        if (bounds[0] < room_bounds[0] or bounds[1] < room_bounds[1]
                or bounds[2] > room_bounds[2] or bounds[3] > room_bounds[3]):
            raise ValueError("CAD_WET_ROOM_DETAIL_SOURCE_CONFLICT: fixture extends beyond source room context")
        if any(
            crop[0]-1e-6 <= bounds[0] and crop[1]-1e-6 <= bounds[1]
            and bounds[2] <= crop[2]+1e-6 and bounds[3] <= crop[3]+1e-6
            for crop in crops
        ):
            continue
        x_mm, y_mm = (bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2
        x_window = centered_window(x_mm, room_bounds[0], room_bounds[2], crop_width)
        y_window = centered_window(y_mm, room_bounds[1], room_bounds[3], crop_height)
        crop = (x_window[0], y_window[0], x_window[1], y_window[1])
        if crop not in crops:
            crops.append(crop)
    return tuple(crops)


def _fixture_coordination_envelope(fixture: Mapping[str, Any]) -> tuple[float, float, float, float]:
    """Conservative source footprint for crop planning, without rendering ink."""
    presentation = fixture.get("presentation")
    identifier = str(fixture.get("fixture_id") or "unresolved")
    if not isinstance(presentation, Mapping):
        raise ValueError(f"CAD_WET_ROOM_DETAIL_FOOTPRINT_MISSING: {identifier}")
    values = (fixture.get("x_mm"), fixture.get("y_mm"), presentation.get("width_mm"),
              presentation.get("depth_mm"), fixture.get("rotation_deg", 0))
    try:
        if any(isinstance(value, bool) for value in values):
            raise ValueError("Boolean dimension")
        x, y, width, depth, rotation = (_optional_number(value) for value in values)
        if (x is None or y is None or width is None or depth is None or rotation is None
                or min(width, depth) <= 0):
            raise ValueError("Nonfinite/nonpositive dimension")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"CAD_WET_ROOM_DETAIL_FOOTPRINT_INVALID: {identifier}") from exc
    c, s = abs(math.cos(math.radians(rotation))), abs(math.sin(math.radians(rotation)))
    half_x, half_y = (c*width+s*depth)/2, (s*width+c*depth)/2
    return x-half_x, y-half_y, x+half_x, y+half_y


def _sanitary_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
    *,
    building_rotation_deg: float = 0.0,
) -> CadDisciplineFileContract | None:
    fixtures = _rows(composition.get("fixtures"))
    routes = _rows(composition.get("routes"))
    if not fixtures and not routes:
        return None
    sheets: list[CadSheetContract] = [
        _sheet(
            "P-000",
            "P-000",
            "SANITARY LEGEND AND DESIGN BASIS",
            "sanitary_basis",
            ("legend", "pipe_classes", "standards", "assumptions", "gaps"),
            scale="NTS",
        )
    ]
    plan_viewport_policy = CadViewportPolicy(
        preferred_scale=50,
        allowed_scales=(50, 75, 100),
        allowed_twists_deg=(0, 90),
        information_band_height_mm=TITLE_BLOCK_HEIGHT_MM,
        # This is the full printable drawing zone above the A3 information
        # block.  At 215 mm, both the contract and the paper-space renderer
        # reserve the same 163 mm after the 20 mm top and 32 mm bottom bands.
        # Keeping the values identical lets an oversized overview fall back to
        # 1:100 before its source-backed 1:50 zones are emitted.
        drawing_zone_height_mm=215.0,
        annotation_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        bottom_annotation_band_height_mm=32.0,
        oversize_fallback="overview_plus_enlarged_zone",
        allow_annotation_crossings=True,
    )
    wet_room_viewport_policy = CadViewportPolicy(
        preferred_scale=25,
        allowed_scales=(25,),
        allowed_twists_deg=(0, 90),
        # The 1:25 wet-room detail is deliberately narrower than the full A3
        # plan zone. This keeps the source room legible and leaves real paper
        # space for fixture callout rails instead of shrinking the detail.
        drawing_zone_width_mm=260.0,
        annotation_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        # The compact 1:25 detail reserves its lower band for the three-row
        # key only.  It keeps the full 1:25 source crop rather than forcing a
        # bottom callout into unreadable space; side and top rails remain.
        bottom_annotation_band_height_mm=20.0,
        oversize_fallback="one_wet_room_per_detail",
        allow_annotation_crossings=True,
    )
    gaps: list[EngineeringGap] = []
    route_floors = {
        int(route["floor_number"])
        for route in routes
        if isinstance(route.get("floor_number"), int)
        and not isinstance(route.get("floor_number"), bool)
    }

    def is_source_vertical_riser(route: Mapping[str, Any]) -> bool:
        direction = str(route.get("direction_label") or "").strip().casefold()
        start_floor = route.get("start_floor_number")
        end_floor = route.get("end_floor_number")
        try:
            has_interfloor_span = (
                start_floor is not None
                and end_floor is not None
                and int(start_floor) != int(end_floor)
            )
        except (TypeError, ValueError):
            has_interfloor_span = False
        return direction == "vertical riser" and has_interfloor_span

    zone_sheet_index = 0
    for floor in floors:
        gap_codes: tuple[str, ...] = ()
        status = "derived_preliminary"
        if floor not in route_floors:
            code = f"SANITARY_ROUTE_SOURCE_MISSING_F{floor}"
            gaps.append(
                EngineeringGap(
                    code=code,
                    discipline="sanitary",
                    severity="warning",
                    message=f"No source sanitary route is available for floor {floor}; sheet must display the gap and no invented route.",
                    source_path=f"drawing_set.composition.routes[floor={floor}]",
                )
            )
            gap_codes = (code,)
            status = "needs_engineer_input"
        floor_bounds = _floor_room_bounds(composition, floor)
        needs_enlarged_zones = bool(
            floor_bounds is not None
            and not _bounds_fit_viewport_at_scale(
                expand_plan_bounds_for_coordination_evidence(floor_bounds),
                plan_viewport_policy,
                int(plan_viewport_policy.preferred_scale or 50),
                building_rotation_deg=building_rotation_deg,
            )
        )
        plan_title = f"SANITARY AND WATER SUPPLY PLAN - LEVEL {floor}"
        sheets.append(
            _sheet(
                f"P-2{floor:02d}",
                f"P-2{floor:02d}",
                f"{plan_title} - OVERVIEW" if needs_enlarged_zones else plan_title,
                "sanitary_plan",
                ("rooms", "fixtures", "traps", "drain", "vent", "supply", "diameters", "slopes", "flow"),
                floor=floor,
                status=status,
                scale="1:50",
                gaps=gap_codes,
                viewport_policy=plan_viewport_policy,
            )
        )
        if needs_enlarged_zones and floor_bounds is not None:
            zone_policy = replace(
                plan_viewport_policy,
                allowed_scales=(50,),
                allowed_twists_deg=(0,),
                oversize_fallback="fail_closed",
            )
            coordination_bounds = _sanitary_floor_coordination_bounds(
                composition,
                floor,
            )
            zone_bounds = _sanitary_plan_zone_bounds(
                coordination_bounds or floor_bounds,
                zone_policy,
                building_rotation_deg=building_rotation_deg,
            )
            for floor_zone_index, bounds in enumerate(zone_bounds, start=1):
                zone_sheet_index += 1
                sheet_id = f"P-{210 + zone_sheet_index:03d}"
                source_id = f"F{floor}-Z{floor_zone_index:02d}"
                sheets.append(
                    _sheet(
                        sheet_id,
                        sheet_id,
                        f"{plan_title} - ZONE {floor_zone_index}",
                        "sanitary_plan_zone",
                        (
                            "rooms",
                            "fixtures",
                            "traps",
                            "drain",
                            "vent",
                            "supply",
                            "diameters",
                            "slopes",
                            "flow",
                            "source_crop",
                        ),
                        floor=floor,
                        status=status,
                        scale="1:50",
                        gaps=gap_codes,
                        viewport_policy=zone_policy,
                        viewport_crop_mode="source_plan_zone",
                        viewport_crop_source_id=source_id,
                        viewport_crop_bounds_mm=bounds,
                    )
                )
    if any(is_source_vertical_riser(route) for route in routes):
        sheets.append(
            _sheet(
                "P-401",
                "P-401",
                "SANITARY RISER DIAGRAM",
                "sanitary_riser_diagram",
                ("floor_levels", "fixtures", "branches", "stacks", "vents", "diameters", "flow"),
                scale="NTS",
            )
        )
    sheets.extend(
        (
            _sheet(
                "P-601",
                "P-601",
                "FIXTURE SCHEDULE",
                "fixture_schedule",
                ("fixture_ids", "fixture_types", "room_ids", "dfu", "wsfu"),
                scale="NTS",
            ),
            _sheet(
                "P-602",
                "P-602",
                "PIPE ROUTE SCHEDULE",
                "pipe_route_schedule",
                ("pipe_ids", "systems", "diameters", "materials", "slopes", "source_status"),
                scale="NTS",
            ),
        )
    )
    rooms_by_floor = {
        (int(floor["floor_number"]), str(room["id"])): room
        for floor in _rows(composition.get("floors"))
        for room in _rows(floor.get("rooms"))
        if floor.get("floor_number") in floors and room.get("id")
    }
    wet_rooms = sorted({
        (int(fixture["floor_number"]), str(fixture["room_id"]))
        for fixture in fixtures
        if fixture.get("room_id")
        and isinstance(fixture.get("floor_number"), int)
        and not isinstance(fixture.get("floor_number"), bool)
        and int(fixture["floor_number"]) in floors
    })
    detail_index = 0
    for room_index, (floor, room_id) in enumerate(wet_rooms, start=1):
        room = rooms_by_floor.get((floor, room_id), {})
        try:
            # Reuse DrawingSet's boundary interpretation; do not synthesize a
            # second geometry model just to fill a detail sheet.
            points = _room_points(room)
            has_boundary = abs(_polygon_area(points)) > 0.0
        except (DrawingSetModelError, TypeError, ValueError):
            has_boundary = False
        if not has_boundary:
            gaps.append(EngineeringGap(
                code=f"SANITARY_DETAIL_SOURCE_MISSING_F{floor}_R{room_index:02d}",
                discipline="sanitary", severity="warning",
                message=f"Wet-room detail omitted: level {floor}, {room.get('name') or f'room reference {room_index:02d}'} has no usable source boundary.",
                source_path=f"drawing_set.composition.floors[floor={floor}].rooms[id={room_id}]",
            ))
            continue
        detail_policy = wet_room_viewport_policy
        detail_crops: tuple[tuple[float, float, float, float] | None, ...] = (None,)
        floor_source = next(row for row in _rows(composition.get("floors")) if row["floor_number"] == floor)
        context, _connected = wet_room_source_context(
            (min(point[0] for point in points), min(point[1] for point in points),
             max(point[0] for point in points), max(point[1] for point in points)), room_id, floor_source)
        crop_sizes = sorted((context[2]-context[0], context[3]-context[1]))
        larger_paper = replace(wet_room_viewport_policy, paper_format="A2")
        larger_width, larger_height = cad_paper_size_mm(larger_paper)
        larger_paper = replace(
            larger_paper,
            drawing_zone_width_mm=larger_width - 2 * SHEET_MARGIN_MM,
            drawing_zone_height_mm=(larger_height - 2 * SHEET_MARGIN_MM
                                    - larger_paper.information_band_height_mm
                                    - larger_paper.annotation_rail_gutter_mm),
        )
        candidates = (
            replace(wet_room_viewport_policy, drawing_zone_width_mm=260.0),
            replace(wet_room_viewport_policy, drawing_zone_width_mm=400.0),
            larger_paper,
        )
        for candidate_policy in candidates:
            paper_sizes = sorted(usable_cad_viewport_size_mm(candidate_policy))
            if all(size * CAD_VIEWPORT_FIT_PADDING <= paper * 25
                   for size, paper in zip(crop_sizes, paper_sizes, strict=True)):
                detail_policy = candidate_policy
                break
        else:
            detail_policy = replace(
                wet_room_viewport_policy,
                drawing_zone_width_mm=400.0,
                oversize_fallback="fixture_coordination_zones",
            )
            fixture_bounds: list[tuple[float, float, float, float]] = []
            for fixture in fixtures:
                if (
                    fixture.get("floor_number") != floor
                    or str(fixture.get("room_id") or "") != room_id
                ):
                    continue
                try:
                    point = (float(fixture["x_mm"]), float(fixture["y_mm"]))
                except (KeyError, TypeError, ValueError):
                    continue
                if all(math.isfinite(value) for value in point):
                    fixture_bounds.append(_fixture_coordination_envelope(fixture))
            detail_crops = _wet_room_fixture_zone_bounds(
                points,
                fixture_bounds,
                detail_policy,
            )
            if not detail_crops:
                gaps.append(EngineeringGap(
                    code=f"SANITARY_DETAIL_FIXTURE_COORDINATES_MISSING_F{floor}_R{room_index:02d}",
                    discipline="sanitary", severity="warning",
                    message=f"Level {floor}, {room.get('name') or f'room reference {room_index:02d}'} needs subdivided 1:25 details but has no usable fixture coordinates.",
                    source_path=f"drawing_set.composition.fixtures[room_id={room_id}]",
                ))
                continue

        room_name = str(room.get("name") or f"ROOM {room_index}")
        for zone_number, crop_bounds in enumerate(detail_crops, start=1):
            detail_index += 1
            sheet_id = f"P-{700 + detail_index:03d}"
            zone_suffix = f" - ZONE {zone_number}" if len(detail_crops) > 1 else ""
            sheets.append(
                _sheet(
                    sheet_id,
                    sheet_id,
                    f"WET-ROOM DETAIL - LEVEL {floor} - {room_name}{zone_suffix}",
                    "wet_room_detail",
                    ("room_boundary", "fixtures", "traps", "branches", "stack", "cleanout", "dimensions"),
                    scale="1:25",
                    floor=floor,
                    viewport_policy=detail_policy,
                    viewport_crop_mode="source_wet_room",
                    viewport_crop_source_id=room_id,
                    viewport_crop_bounds_mm=crop_bounds,
                )
            )
    return CadDisciplineFileContract(
        discipline="sanitary",
        file_name="P-SANITARY.dxf",
        sheets=tuple(sheets),
        standards=authority_refs_for("sanitary"),
        gaps=tuple(gaps),
        final_status="NEEDS_ENGINEER_REVIEW" if not gaps else "NEEDS_ENGINEER_INPUT",
    )


def _structural_contract(
    composition: Mapping[str, Any],
    validation: Mapping[str, Any],
) -> CadDisciplineFileContract | None:
    civil_v2 = _mapping(composition.get("structural_v2"))
    footings = _rows((civil_v2 or _mapping(composition.get("footings"))).get("footings"))
    if not footings:
        return None
    gaps = [
        EngineeringGap(
            code="STRUCTURAL_PRELIMINARY_ONLY",
            discipline="structural",
            severity="blocking",
            message="Structural output contains only source-proven preliminary geometry and cannot receive final PASS.",
        )
    ]
    for warning in _rows(validation.get("warnings")):
        gaps.append(
            EngineeringGap(
                code=str(warning.get("code") or "STRUCTURAL_SOURCE_GAP"),
                discipline="structural",
                severity="warning",
                message=str(warning.get("message") or "Structural source gap"),
                source_path=str(warning.get("source_path") or "") or None,
            )
        )
    upper_floors = []
    if civil_v2:
        ground_floor = int(civil_v2["ground_floor"])
        upper_floors = sorted({
            int(member.get("floor_number", ground_floor))
            for collection in ("beams", "columns")
            for member in _rows(civil_v2.get(collection))
            if int(member.get("floor_number", ground_floor)) > ground_floor
        })
    return CadDisciplineFileContract(
        discipline="structural",
        file_name="S-STRUCTURAL-PRELIM.dxf",
        sheets=(
            _sheet(
                "S-000",
                "S-000",
                "STRUCTURAL PRELIMINARY BASIS AND GAPS",
                "structural_basis",
                ("basis", "source_inventory", "assumptions", "engineering_gaps"),
                status="needs_engineer_input",
                scale="NTS",
                gaps=tuple(gap.code for gap in gaps),
            ),
            _sheet(
                "S-101",
                "S-101",
                "GRID, COLUMN AND FOUNDATION PRELIMINARY PLAN",
                "foundation_preliminary",
                ("grid", "source_footings", "source_references", "dimensions", "gaps"),
                status="needs_engineer_input",
                gaps=tuple(gap.code for gap in gaps),
            ),
            *(
                _sheet(
                    f"S-{100 + floor:03d}", f"S-{100 + floor:03d}",
                    f"LEVEL {floor} STRUCTURAL FRAMING PLAN", "civil_v2_beam_plan",
                    ("beam_outlines", "beam_source_ids", "column_outlines", "column_source_ids", "engineering_gaps"),
                    floor=floor, status="needs_engineer_input", gaps=tuple(gap.code for gap in gaps),
                )
                for floor in upper_floors
            ),
            *((_sheet(
                "S-110", "S-110", "ROOF RING BEAM PLAN", "civil_v2_ring_plan",
                ("grid", "beam_outlines", "beam_source_ids", "beam_labels", "engineering_gaps"),
                status="needs_engineer_input", gaps=tuple(gap.code for gap in gaps),
            ),) if _rows(civil_v2.get("ring_beams")) else ()),
            *(
                _sheet(
                    str(page["id"]), str(page["id"]),
                    "BEAM ELEVATIONS AND SECTIONS" if page["kind"] == "beam" else "SLAB REINFORCEMENT",
                    "civil_v2_detail", ("rebar_sections", "bar_schedule_marks", "engineering_gaps"),
                    status="needs_engineer_input", scale="NTS", gaps=tuple(gap.code for gap in gaps),
                )
                for page in _rows(civil_v2.get("rc_details"))
            ),
        ),
        standards=authority_refs_for("structural"),
        gaps=tuple(gaps),
        final_status="NEEDS_ENGINEER_INPUT",
    )


def orientation_source_status_from_spec(spec_json: object) -> str:
    """Classify orientation provenance without interpreting its value."""

    if not isinstance(spec_json, Mapping):
        return "derived_preliminary"
    candidates: list[object] = [
        spec_json.get("orientation"),
        spec_json.get("front_orientation"),
        spec_json.get("site_orientation"),
    ]
    for group_name in ("site", "brief"):
        group = spec_json.get(group_name)
        if isinstance(group, Mapping):
            candidates.extend(
                (
                    group.get("orientation"),
                    group.get("front_orientation"),
                    group.get("frontage_orientation"),
                    group.get("facing"),
                )
            )
    for candidate in candidates:
        if candidate is None:
            continue
        if isinstance(candidate, Mapping):
            raw_status = str(
                candidate.get("source_status")
                or candidate.get("status")
                or candidate.get("source")
                or ""
            ).strip().lower()
            if "calc" in raw_status:
                return "calculated"
            if "profile" in raw_status or "default" in raw_status:
                return "profile_default"
            if (
                "engineer" in raw_status
                or "user" in raw_status
                or "explicit" in raw_status
            ):
                return "explicit_design_input"
        return "explicit_design_input"
    return "derived_preliminary"




# A basis sheet is a note page, not building geometry. At 1:100 these limits
# reserve 250 x 170 paper mm for 2.5 mm text even with monospace fallback.
_BASIS_ROW_CHARACTERS = 100
_BASIS_ROWS_PER_PAGE = 34


def basis_note_lines(
    discipline_contract: CadDisciplineFileContract,
    package_contract: CadPackageContract,
) -> list[str]:
    coordinate = package_contract.coordinate_system
    lines = [
        f"DISCIPLINE: {discipline_contract.discipline.upper()}",
        "TRACE: SEE MANIFEST.JSON / CAD SHEET XDATA",
        f"SPEC VERSION: {package_contract.lineage.get('spec_version', 'SEE MANIFEST')}",
        "DRAWING MODEL: SOURCE-LINKED",
        f"WCS: X={coordinate.x_axis}, Y={coordinate.y_axis}, {coordinate.units}",
        f"ORIENTATION: {coordinate.orientation.replace('_', ' ')} ({coordinate.source_status.replace('_', ' ')})",
        f"SOURCE STATUS: {paper_source_status_label(package_contract.source_status)}",
        "CALCULATION PROOF: SEE MANIFEST / CALCULATION AUDIT",
    ]
    lines.extend(
        f"STANDARD: {standard.authority_id} / {standard.version} / {standard.activation_status.replace('_', ' ')}"
        for standard in discipline_contract.standards
    )
    lines.extend(
        f"GAP: {gap.code} / {gap.message}"
        for gap in discipline_contract.gaps
    )
    lines.append("NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED")
    return lines


def paginate_basis_notes(package: CadPackageContract) -> CadPackageContract:
    """Declare every continuation page before producing DXF/manifest inventories."""
    files = []
    for discipline in package.files:
        rows = []
        for index, note in enumerate(basis_note_lines(discipline, package)):
            gap_code = (
                note.split(":", 1)[1].split("/", 1)[0].strip()
                if note.startswith("GAP:") else None
            )
            # Preserve the original gap key on every wrapped fragment for CAD XDATA.
            if gap_code:
                note = note.replace(f"GAP: {gap_code} /", f"GAP: {gap_code.replace('_', ' ')} /", 1)
            for fragment in textwrap.wrap(
                note, width=_BASIS_ROW_CHARACTERS, expand_tabs=False,
                replace_whitespace=False, drop_whitespace=False,
            ):
                rows.append(CadBasisNoteRow(index, fragment, gap_code))
        pages = tuple(
            tuple(rows[offset:offset + _BASIS_ROWS_PER_PAGE])
            for offset in range(0, len(rows), _BASIS_ROWS_PER_PAGE)
        )
        sheets = []
        for sheet in discipline.sheets:
            if not (sheet.model_kind.endswith("_basis") or sheet.model_kind == "architecture_index"):
                sheets.append(sheet)
                continue
            for page_index, page in enumerate(pages, start=1):
                suffix = "" if page_index == 1 else f"-{page_index:02d}"
                sheets.append(replace(
                    sheet,
                    sheet_id=sheet.sheet_id + suffix,
                    sheet_number=sheet.sheet_number + suffix,
                    drawing_title=sheet.drawing_title + (
                        f" ({page_index}/{len(pages)})" if len(pages) > 1 else ""
                    ),
                    # Each page belongs to the same discipline register, including continuations.
                    gap_codes=tuple(dict.fromkeys((*sheet.gap_codes, *(gap.code for gap in discipline.gaps)))),
                    basis_note_rows=page,
                    basis_page_number=page_index,
                    basis_page_count=len(pages),
                    viewport_policy=CadViewportPolicy(
                        preferred_scale=100, allowed_scales=(100,),
                    ),
                ))
        files.append(replace(discipline, sheets=tuple(sheets)))
    return replace(package, files=tuple(files))


def build_cad_package_contract(
    drawing_model: object,
    *,
    orientation: str | None = None,
    orientation_source_status: str | None = None,
    lineage_override: Mapping[str, object] | None = None,
    sanitary_presentation: Any = None,
    gap_review: Any = None,
) -> CadPackageContract:
    """Build sheet obligations from available source models, never from quotas."""

    payload = (
        drawing_model.to_payload()
        if hasattr(drawing_model, "to_payload")
        else drawing_model
    )
    if not isinstance(payload, Mapping):
        raise TypeError("drawing_model must be a DrawingSetModel or mapping payload")
    lineage = {
        str(key): str(value)
        for key, value in _mapping(payload.get("lineage")).items()
        if value is not None and str(value)
    }
    if lineage_override:
        lineage.update(
            {
                str(key): str(value)
                for key, value in lineage_override.items()
                if value is not None and str(value)
            }
        )
    missing_lineage = {
        key
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
        if not lineage.get(key)
    }
    if missing_lineage:
        raise ValueError(
            "CAD package contract requires lineage fields: "
            + ", ".join(sorted(missing_lineage))
        )
    composition = _mapping(payload.get("composition"))
    validation = _mapping(payload.get("validation"))
    floors = _floor_numbers(composition)
    if not floors:
        raise ValueError("CAD package contract requires at least one drawing floor")

    normalized_orientation = str(orientation or "north").strip().lower()
    if normalized_orientation not in _ORIENTATION_ROTATION:
        raise ValueError(f"Unsupported CAD orientation: {normalized_orientation}")
    source_status = str(orientation_source_status or "derived_preliminary")
    if source_status not in ALLOWED_SOURCE_STATUSES:
        raise ValueError(f"Unsupported orientation source status: {source_status}")
    frame = resolve_drawing_orientation(normalized_orientation, _mapping(composition.get("site_boundary")))

    files: list[CadDisciplineFileContract] = [
        _architecture_contract(composition, floors)
    ]
    not_generated: list[CadDisciplineOmission] = []
    electrical = _electrical_contract(
        composition, floors, building_rotation_deg=frame.building_rotation_deg,
    )
    if electrical is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="electrical",
                status="NOT_GENERATED",
                reason="No electrical devices/circuits exist in the DrawingSet.",
            )
        )
    else:
        files.append(electrical)
    sanitary = _sanitary_contract(
        composition,
        floors,
        building_rotation_deg=frame.building_rotation_deg,
    )
    if sanitary is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="sanitary",
                status="NOT_GENERATED",
                reason="No sanitary fixtures/routes exist in the DrawingSet.",
            )
        )
    else:
        files.append(sanitary)
    structural = _structural_contract(composition, validation)
    if structural is None:
        not_generated.append(
            CadDisciplineOmission(
                discipline="structural",
                status="NOT_GENERATED",
                reason="No source-proven structural model exists; a synthetic structural drawing is forbidden.",
            )
        )
    else:
        files.append(structural)

    # Coordination plans inherit missing architectural context. A gap in the
    # source snapshot must not become "none declared" on another discipline.
    opening_gaps = tuple(
        gap for gap in files[0].gaps
        if gap.code in {
            "ARCH_DOOR_SOURCE_GAP",
            "ARCH_WINDOW_SOURCE_GAP",
            "ARCH_OPENING_SOURCE_GAP",
            "ARCH_OPENING_WIDTH_SOURCE_GAP",
            "ARCH_DOOR_SWING_SOURCE_GAP",
        }
    )
    context_kinds = {
        "floor_plan",
        "lighting_rcp",
        "power_plan",
        "sanitary_plan",
        "sanitary_plan_zone",
        "wet_room_detail",
        "opening_schedule",
    }
    if opening_gaps:
        for index, discipline in enumerate(files):
            if not any(sheet.model_kind in context_kinds for sheet in discipline.sheets):
                continue
            codes = {gap.code for gap in discipline.gaps}
            files[index] = replace(
                discipline,
                sheets=tuple(
                    replace(
                        sheet,
                        gap_codes=tuple(sorted(set(sheet.gap_codes) | {gap.code for gap in opening_gaps})),
                        source_status="needs_engineer_input",
                    ) if sheet.model_kind in context_kinds else sheet
                    for sheet in discipline.sheets
                ),
                gaps=(*discipline.gaps, *(gap for gap in opening_gaps if gap.code not in codes)),
                final_status="NEEDS_ENGINEER_INPUT",
            )

    floor_rows = _rows(composition.get("floors"))
    rooms = [room for floor in floor_rows for room in _rows(floor.get("rooms"))]
    openings = [row for floor in floor_rows for row in _rows(floor.get("openings"))]
    devices = _rows(composition.get("devices"))
    fixtures = _rows(composition.get("fixtures"))
    routes = _rows(composition.get("routes"))
    exact_ids = {
        "rooms": _semantic_ids(rooms, "id"),
        "openings": _semantic_ids(openings, "id"),
        "circuits": _semantic_ids(devices, "circuit_id"),
        "fixtures": _semantic_ids(fixtures, "fixture_id", "plumbing_fixture_id", "id"),
        "routes": _semantic_ids(routes, "source_route_id", "route_id"),
    }
    truth = CadTruthManifest(
        schema=TRUTH_MANIFEST_SCHEMA,
        lineage=lineage,
        drawing_model_hash=str(payload.get("model_hash") or ""),
        exact_id_sets=exact_ids,
        exact_counts={key: len(values) for key, values in exact_ids.items()},
        coordinate_tolerance_mm=1.0,
        money_tolerance_thb=0.01,
        source_status=str(payload.get("source_status") or "needs_engineer_input"),
    )
    package = CadPackageContract(
        schema=SCHEMA,
        lineage=lineage,
        drawing_model_hash=str(payload.get("model_hash") or ""),
        source_status=str(payload.get("source_status") or "needs_engineer_input"),
        coordinate_system=CadCoordinateContract(
            units="millimeters",
            x_axis="EAST",
            y_axis="NORTH",
            origin=(0.0, 0.0, 0.0),
            orientation=normalized_orientation,
            building_rotation_deg=frame.building_rotation_deg,
            source_status=source_status,
            local_front_vector=frame.local_front_vector,
            frontage_edge=frame.frontage_edge,
            orientation_basis=frame.basis,
        ),
        files=tuple(files),
        not_generated=tuple(not_generated),
        truth_manifest=truth,
        unsupported_capabilities=("HVAC", "FIRE_PROTECTION", "GEOTECHNICAL"),
        required_package_files=(
            "manifest.json",
            "cross-artifact-trace.json",
            "standards-report.json",
            "assumptions-and-gaps.pdf",
            "SCAFFOLD.dws",
            "plot-styles/SCAFFOLD-MONO.ctb",
            "fonts/cad-font-profile.json",
            "fonts/Sarabun-Regular.ttf",
            "fonts/OFL-Sarabun.txt",
        ),
    )
    if sanitary_presentation is not None:
        package = with_sanitary_schedule_pages(package, sanitary_presentation)
    package = with_sanitary_fixture_source_gaps(package, composition)
    if gap_review is not None:
        package = with_gap_review(package, gap_review)
    return paginate_basis_notes(package)
