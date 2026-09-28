"""Renderer-neutral, discipline-based CAD package contract for Phase 28I."""

from __future__ import annotations

import math
import textwrap
from dataclasses import asdict, dataclass, replace
from typing import Any, Mapping, Sequence

from app.services.generators.cad_standards_registry import (
    StandardsAuthorityRef,
    authority_refs_for,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    _polygon_area,
    _room_points,
)
from app.services.generators.drawing_conventions import (
    CAD_VIEWPORT_FIT_PADDING,
    PLAN_ZONE_CONTEXT_MARGIN_MM,
    PLAN_ZONE_OVERLAP_MM,
    WET_ROOM_CONTEXT_MARGIN_MM,
    expand_plan_bounds_for_coordination_evidence,
)


SCHEMA = "scaffold.cad_package_contract/1"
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
class EngineeringGap:
    code: str
    discipline: str
    severity: str
    message: str
    source_path: str | None = None
    blocks_final: bool = True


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


@dataclass(frozen=True)
class CadViewportPolicy:
    """Paper-space rules that must not alter source geometry or WCS."""

    preferred_scale: int | None = None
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
    # Paper Space band above the model viewport for source-linked callouts.
    # It is reserved before scale selection, so presentation never shrinks or
    # clips the model geometry just to make labels appear to fit.
    top_annotation_band_height_mm: float = 0.0
    information_band_height_mm: float = 60.0
    drawing_zone_width_mm: float = 400.0
    drawing_zone_height_mm: float = 210.0
    oversize_fallback: str = "next_standard_scale"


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
    gap_codes: tuple[str, ...] = ()
    viewport_policy: CadViewportPolicy | None = None
    # A detail crop is an explicit sheet contract, never an implicit renderer
    # optimization.  It lets the truth gate distinguish a source-backed detail
    # from geometry that was accidentally clipped by a paper-space viewport.
    viewport_crop_mode: str | None = None
    viewport_crop_source_id: str | None = None
    viewport_crop_bounds_mm: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class CadDisciplineFileContract:
    discipline: str
    file_name: str
    sheets: tuple[CadSheetContract, ...]
    standards: tuple[StandardsAuthorityRef, ...]
    gaps: tuple[EngineeringGap, ...]
    final_status: str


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
                    "gaps": [asdict(gap) for gap in item.gaps],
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
    if _mapping(composition.get("site_boundary")):
        sheets.append(
            _sheet(
                "A-101",
                "A-101",
                "SITE PLAN",
                "site_plan",
                ("lot", "north", "building_footprint", "setbacks", "access", "utilities", "dimensions"),
                scale="1:100",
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


def _electrical_contract(
    composition: Mapping[str, Any],
    floors: tuple[int, ...],
) -> CadDisciplineFileContract | None:
    devices = _rows(composition.get("devices"))
    circuits = _semantic_ids(devices, "circuit_id")
    if not devices and not circuits:
        return None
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
        sheets.extend(
            (
                _sheet(
                    f"E-1{floor:02d}",
                    f"E-1{floor:02d}",
                    f"LIGHTING / RCP - LEVEL {floor}",
                    "lighting_rcp",
                    ("rooms", "lights", "switches", "controls", "circuit_ids", "legend"),
                    floor=floor,
                ),
                _sheet(
                    f"E-2{floor:02d}",
                    f"E-2{floor:02d}",
                    f"POWER PLAN - LEVEL {floor}",
                    "power_plan",
                    ("rooms", "receptacles", "dedicated_loads", "circuit_ids", "panel_home_runs"),
                    floor=floor,
                ),
            )
        )
    sheets.extend(
        (
            _sheet(
                "E-601",
                "E-601",
                "SINGLE LINE DIAGRAM",
                "electrical_single_line_diagram",
                ("utility", "meter", "main_protection", "panel_bus", "branches", "neutral_ground", "earth", "solar_state"),
                scale="NTS",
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
        sheets=tuple(sheets),
        standards=authority_refs_for("electrical"),
        gaps=(),
        final_status="NEEDS_ENGINEER_REVIEW",
    )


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


def _bounds_fit_viewport_at_scale(
    bounds: tuple[float, float, float, float],
    policy: CadViewportPolicy,
    scale: int,
    *,
    building_rotation_deg: float = 0.0,
) -> bool:
    width = max(bounds[2] - bounds[0], 1.0)
    height = max(bounds[3] - bounds[1], 1.0)
    paper_width = policy.drawing_zone_width_mm - 2 * policy.annotation_rail_width_mm
    paper_height = (
        policy.drawing_zone_height_mm
        - policy.bottom_annotation_band_height_mm
        - policy.top_annotation_band_height_mm
    )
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
    usable_width = policy.drawing_zone_width_mm - 2 * policy.annotation_rail_width_mm
    usable_height = (
        policy.drawing_zone_height_mm
        - policy.bottom_annotation_band_height_mm
        - policy.top_annotation_band_height_mm
    )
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


def _wet_room_fixture_zone_bounds(
    room_points: Sequence[tuple[float, float]],
    fixture_points: Sequence[tuple[float, float]],
    policy: CadViewportPolicy,
) -> tuple[tuple[float, float, float, float], ...]:
    """Create deterministic 1:25 coordination crops around source fixtures.

    An oversized wet room can contain a large amount of empty floor area. The
    detail contract therefore covers the authored fixture coordinates rather
    than inventing an arbitrary room grid or silently reducing the scale.
    """

    if not room_points or not fixture_points:
        return ()
    usable_width = policy.drawing_zone_width_mm - 2 * policy.annotation_rail_width_mm
    usable_height = (
        policy.drawing_zone_height_mm
        - policy.bottom_annotation_band_height_mm
        - policy.top_annotation_band_height_mm
    )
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
    for x_mm, y_mm in sorted(fixture_points, key=lambda point: (-point[1], point[0])):
        if any(
            crop[0] <= x_mm <= crop[2] and crop[1] <= y_mm <= crop[3]
            for crop in crops
        ):
            continue
        x_window = centered_window(x_mm, room_bounds[0], room_bounds[2], crop_width)
        y_window = centered_window(y_mm, room_bounds[1], room_bounds[3], crop_height)
        crop = (x_window[0], y_window[0], x_window[1], y_window[1])
        if crop not in crops:
            crops.append(crop)
    return tuple(crops)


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
        crop_sizes = sorted((
            max(point[0] for point in points) - min(point[0] for point in points)
            + 2 * WET_ROOM_CONTEXT_MARGIN_MM,
            max(point[1] for point in points) - min(point[1] for point in points)
            + 2 * WET_ROOM_CONTEXT_MARGIN_MM,
        ))
        for width in (260.0, 400.0):
            candidate_policy = replace(wet_room_viewport_policy, drawing_zone_width_mm=width)
            paper_sizes = sorted((
                width - 2 * candidate_policy.annotation_rail_width_mm,
                candidate_policy.drawing_zone_height_mm
                - candidate_policy.bottom_annotation_band_height_mm
                - candidate_policy.top_annotation_band_height_mm,
            ))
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
            fixture_points: list[tuple[float, float]] = []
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
                    fixture_points.append(point)
            detail_crops = _wet_room_fixture_zone_bounds(
                points,
                fixture_points,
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
    footings = _rows(_mapping(composition.get("footings")).get("footings"))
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

    files: list[CadDisciplineFileContract] = [
        _architecture_contract(composition, floors)
    ]
    not_generated: list[CadDisciplineOmission] = []
    electrical = _electrical_contract(composition, floors)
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
        building_rotation_deg=_ORIENTATION_ROTATION[normalized_orientation],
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
    return paginate_basis_notes(CadPackageContract(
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
            building_rotation_deg=_ORIENTATION_ROTATION[normalized_orientation],
            source_status=source_status,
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
        ),
    ))
