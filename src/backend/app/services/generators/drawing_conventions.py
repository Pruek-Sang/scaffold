"""Shared drawing convention constants for SCAFFOLD generators.

The values in this module are implementation constants for
SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md v1.0.
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

CONVENTION_VERSION = "SCAFFOLD-BIM-GEOMETRY-v1.0"

MM_PER_M = 1000.0
COARSE_SNAP_MM = 100.0
DEFAULT_DRAWING_SCALE = 50
CAD_VIEWPORT_FIT_PADDING = 1.05
PLAN_DRAWING_SCALES = (50, 75, 100, 150, 200, 250, 500)
PLAN_GRID_EXTENSION_MM = 350.0
PLAN_OVERALL_DIMENSION_OFFSET_MM = 900.0
PLAN_OVERALL_DIMENSION_TOP_OFFSET_PAPER_MM = 18.0
# 2.5 mm dimension text plus font ascent/descender and its above-line gap.
PLAN_DIMENSION_INK_RESERVE_PAPER_MM = 4.0
WET_ROOM_CONTEXT_MARGIN_MM = 600.0
RCP_BASELINE_NOTE = "RCP BASELINE - VERIFY SWITCHING, CIRCUITS, CEILING LEVELS AND COORDINATION"
RCP_FINISH_GAP_NOTE = "CEILING FINISH / GRID NOT SPECIFIED - NO GRID ASSUMED"
RCP_FINISH_EXPLICIT_NOTE = "CEILING FINISHES - EXPLICIT SOURCE / SEE ROOM TAGS"
PLAN_ZONE_CONTEXT_MARGIN_MM = 600.0
PLAN_ZONE_OVERLAP_MM = 1000.0
PLAN_COORDINATION_NORTH_RESERVE_X_MM = 2000.0
PLAN_COORDINATION_NORTH_RESERVE_Y_MM = 3500.0

A3_LANDSCAPE_MM = (420.0, 297.0)
A1_LANDSCAPE_MM = (841.0, 594.0)
DEFAULT_SHEET_SIZE = "A3"
DEFAULT_SHEET_SIZE_MM = A3_LANDSCAPE_MM
A3_PORTRAIT_MM = (297.0, 420.0)
A2_PORTRAIT_MM = (420.0, 594.0)
A2_LANDSCAPE_MM = (594.0, 420.0)
A1_PORTRAIT_MM = (594.0, 841.0)
A0_PORTRAIT_MM = (841.0, 1189.0)
A0_LANDSCAPE_MM = (1189.0, 841.0)
ISO_PAPER_SHORT_LONG_MM: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A2": (420.0, 594.0),
    "A1": (594.0, 841.0),
    "A0": (841.0, 1189.0),
}
SHEET_MARGIN_MM = 10.0


def paper_size_mm(sheet_size: str, orientation: str = "landscape") -> tuple[float, float]:
    """Return `(width_mm, height_mm)` for a standard ISO sheet size and orientation."""
    key = sheet_size.strip().upper()
    if key not in ISO_PAPER_SHORT_LONG_MM:
        raise ValueError(f"Unsupported ISO sheet size: {sheet_size!r}")
    short_mm, long_mm = ISO_PAPER_SHORT_LONG_MM[key]
    orient = orientation.strip().lower()
    if orient == "portrait":
        return (short_mm, long_mm)
    if orient == "landscape":
        return (long_mm, short_mm)
    raise ValueError(f"Unsupported sheet orientation: {orientation!r}")


def paper_size_pt(sheet_size: str, orientation: str = "landscape") -> tuple[float, float]:
    """Return `(width_pt, height_pt)` for ReportLab Canvas."""
    w_mm, h_mm = paper_size_mm(sheet_size, orientation)
    pt_per_mm = 72.0 / 25.4
    return (w_mm * pt_per_mm, h_mm * pt_per_mm)


def choose_sheet_orientation(
    width_mm: float,
    height_mm: float,
    *,
    portrait_ratio_threshold: float = 1.15,
) -> str:
    """Choose `'portrait'` for narrow/deep footprints and `'landscape'` otherwise."""
    w = max(float(width_mm), 1.0)
    h = max(float(height_mm), 1.0)
    return "portrait" if h > w * portrait_ratio_threshold else "landscape"

TITLE_BLOCK_WIDTH_MM = 180.0
TITLE_BLOCK_HEIGHT_MM = 55.0
TITLE_BLOCK_SHEET_NO = "A1-01"
TITLE_BLOCK_TITLE = "FLOOR PLAN - LEVEL 1"

# Drawing area above the title band after the canonical 10 mm paper insets.
A3_DRAWING_VIEWPORT_WIDTH_MM = A3_LANDSCAPE_MM[0] - (2 * SHEET_MARGIN_MM)
A3_DRAWING_VIEWPORT_HEIGHT_MM = (
    A3_LANDSCAPE_MM[1] - TITLE_BLOCK_HEIGHT_MM - (4 * SHEET_MARGIN_MM)
)

SCALE_BAR_LENGTH_MM = 100.0
SCALE_BAR_SEGMENTS = 5
SCALE_BAR_MODEL_LENGTH_M = 5.0

APPID_SCAFFOLD = "SCAFFOLD"


def elevation_dimstyle_attributes(scale: int) -> dict[str, Any]:
    """Locked ELEV paper profile,shared by assemblers and standalone contributors."""
    if scale not in PLAN_DRAWING_SCALES:
        raise ValueError("Unsupported elevation dimension scale")
    return {"dimscale": scale, "dimtxt": 2.5, "dimasz": 3.0, "dimexo": .625,
            "dimexe": 1.25, "dimdec": 0, "dimblk": "", "dimtad": 1, "dimgap": 1.0,
            "dimlunit": 2, "dimzin": 8, "dimlwd": 13, "dimlwe": 13}


def canonical_sanitary_pipe_type(route_type: str) -> str:
    """Map route vocabulary to the locked sanitary DXF XDATA codes."""
    normalized = route_type.strip().lower().replace("-", "_").replace(" ", "_")
    if "vent" in normalized:
        return "VT"
    if normalized in {"hot_water", "hotwater", "supply_hot", "hw"}:
        return "HW"
    if normalized in {
        "cold_water",
        "coldwater",
        "supply_cold",
        "supply",
        "supply_riser",
        "water_supply",
        "cw",
    }:
        return "CW"
    if normalized in {
        "drain",
        "drainage",
        "rainwater",
        "soil",
        "soil_riser",
        "waste",
        "sanitary",
        "dr",
    }:
        return "DR"
    return "UNKNOWN"


def floor_plan_sheet_number(floor_number: int) -> str:
    """Return the canonical architecture plan sheet identifier."""
    return f"A1-{max(int(floor_number), 1):02d}"


def floor_plan_drawing_title(floor_number: int, floor_count: int = 1) -> str:
    """Return a floor-specific title, or a combined multi-level title."""
    if floor_count > 1 and floor_number <= 0:
        return f"FLOOR PLANS - {floor_count} LEVELS"
    return f"FLOOR PLAN - LEVEL {max(int(floor_number), 1)}"


def select_plan_drawing_scale(
    bounds: tuple[float, float, float, float],
    *,
    viewport_width_mm: float,
    viewport_height_mm: float,
) -> int:
    """Select the smallest supported architectural scale that fits a viewport."""
    min_x, min_y, max_x, max_y = bounds
    model_width = max(max_x - min_x, 1.0)
    model_height = max(max_y - min_y, 1.0)
    required = max(
        model_width / viewport_width_mm,
        model_height / viewport_height_mm,
    ) * CAD_VIEWPORT_FIT_PADDING
    for scale in PLAN_DRAWING_SCALES:
        if scale >= required:
            return scale
    raise ValueError(
        f"Drawing bounds {model_width:.0f} x {model_height:.0f} mm "
        "do not fit the supported sheet scales"
    )


def expand_plan_bounds_for_sheet_evidence(
    bounds: tuple[float, float, float, float],
    *,
    drawing_scale: int = DEFAULT_DRAWING_SCALE,
) -> tuple[float, float, float, float]:
    """Reserve model-space room for dimensions and the north arrow.

    Delivery notes belong in paper space, so they must not inflate the model
    viewport. Overall dimensions and their plotted text, unlike delivery notes,
    are real model-space ink and must be reserved at the candidate plot scale.
    """

    min_x, min_y, max_x, max_y = bounds
    text_reserve = PLAN_DIMENSION_INK_RESERVE_PAPER_MM * drawing_scale
    top_dimension_offset = max(
        PLAN_OVERALL_DIMENSION_OFFSET_MM,
        PLAN_OVERALL_DIMENSION_TOP_OFFSET_PAPER_MM * drawing_scale,
    )
    return (
        min_x - max(1100.0, PLAN_OVERALL_DIMENSION_OFFSET_MM + text_reserve),
        min_y - PLAN_GRID_EXTENSION_MM,
        max_x + 2200.0,
        max_y + top_dimension_offset + text_reserve,
    )


def floor_plan_visual_bounds(
    source_bounds: tuple[float, float, float, float], *, floor_number: int,
    stair_sources: Sequence[Mapping[str, Any]] = (),
) -> tuple[float, float, float, float]:
    """Frame real stair reservations without changing room/dimension source bounds."""
    if (type(floor_number) is not int or floor_number < 1
            or len(source_bounds) != 4
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in source_bounds)
            or source_bounds[0] >= source_bounds[2] or source_bounds[1] >= source_bounds[3]):
        raise ValueError("Invalid floor-plan visual source bounds or floor")
    x0, y0, x1, y1 = source_bounds
    for shaft in stair_sources:
        bottom, top = shaft.get("bottom_floor_number"), shaft.get("top_floor_number")
        if type(bottom) is not int or type(top) is not int or bottom < 1 or top <= bottom:
            raise ValueError("Invalid floor-plan stair floor source")
        if floor_number not in (bottom, top):
            continue
        values = tuple(shaft.get(key) for key in ("x_mm", "y_mm", "width_mm", "length_mm"))
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            raise ValueError("Invalid floor-plan stair reservation source")
        sx, sy, width, length = cast(tuple[float, float, float, float], values)
        if width <= 0. or length <= 0.:
            raise ValueError("Invalid floor-plan stair reservation source")
        x0, y0, x1, y1 = min(x0, sx), min(y0, sy), max(x1, sx+width), max(y1, sy+length)
    return x0, y0, x1, y1


def select_floor_plan_drawing_scale(
    source_bounds: tuple[float, float, float, float],
    *,
    viewport_width_mm: float,
    viewport_height_mm: float,
) -> int:
    """Choose a shared PDF/DXF scale including scale-dependent annotation ink."""
    for scale in PLAN_DRAWING_SCALES:
        min_x, min_y, max_x, max_y = expand_plan_bounds_for_sheet_evidence(
            source_bounds, drawing_scale=scale,
        )
        if (
            (max_x - min_x) * CAD_VIEWPORT_FIT_PADDING <= viewport_width_mm * scale
            and (max_y - min_y) * CAD_VIEWPORT_FIT_PADDING <= viewport_height_mm * scale
        ):
            return scale
    raise ValueError("Floor plan and annotation bands do not fit the supported sheet scales")


def expand_plan_bounds_for_coordination_evidence(
    bounds: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """Reserve the source-plan evidence and the WCS north marker.

    Coordination sheets carry grid/dimension context from the architecture
    source plus a true-north marker generated beside that context.  Contract
    scale selection must include both; otherwise an overview can silently
    fall back to 1:75 while its promised 1:50 enlarged views are omitted.
    """

    min_x, min_y, max_x, max_y = expand_plan_bounds_for_sheet_evidence(bounds)
    return (
        min_x,
        min_y,
        max_x + PLAN_COORDINATION_NORTH_RESERVE_X_MM,
        max_y + PLAN_COORDINATION_NORTH_RESERVE_Y_MM,
    )


@dataclass(frozen=True)
class LayerSpec:
    """CAD layer definition from the locked drawing convention.

    ``lineweight`` is in hundredths of a mm (e.g. 50 = 0.50 mm).
    Use 0 for fill/hatch layers that should not plot.
    """

    name: str
    color: int
    linetype: str
    description: str
    lineweight: int = 0  # hundredths of mm; 0 = default/inherit


CANONICAL_LAYER_SPECS: tuple[LayerSpec, ...] = (
    # ── Architecture (A-*) ──────────────────────────────────────────────
    LayerSpec("A-WALL",       7, "CONTINUOUS", "Walls (heaviest)",                           50),
    LayerSpec("A-WALL-HATCH", 7, "CONTINUOUS", "Wall poché hatch (fill)",                     0),
    LayerSpec("A-DOOR",       4, "CONTINUOUS", "Doors + swing arcs",                         25),
    LayerSpec("A-WIND",       5, "CONTINUOUS", "Windows",                                    25),
    LayerSpec("A-OPEN-FRAME",  7, "CONTINUOUS", "Source-owned joinery contours",                18),
    LayerSpec("A-OPEN-GLAZ",   8, "CONTINUOUS", "Glazing notation (graphic only)",              13),
    LayerSpec("A-OPEN-TONE",   8, "CONTINUOUS", "Opening edge tone (not reveal depth)",          0),
    LayerSpec("A-ROOM",       3, "CONTINUOUS", "Room labels/area polygons",                  18),
    LayerSpec("A-STAIR",      7, "CONTINUOUS", "Source stair steps, landings and travel",     18),
    LayerSpec("A-STAIR-OVERHEAD", 8, "HIDDEN", "Stair above cut / reserved upper void",       13),
    LayerSpec("A-DIMS",       3, "CONTINUOUS", "Architecture dimensions",                    13),
    LayerSpec("A-FIXT",       6, "CONTINUOUS", "Fixtures (WC, sink, etc.)",                  18),
    LayerSpec("A-ANNO",       7, "CONTINUOUS", "Notes/legend/NEEDS_DATA markers",            13),
    LayerSpec("A-GRID",       4, "CENTER",     "Structural grid lines",                      13),
    LayerSpec("A-ELEV",       7, "CONTINUOUS", "Elevation markers",                          18),
    LayerSpec("A-CEIL",       8, "CONTINUOUS", "Reflected ceiling plan grid/boundary",        13),
    LayerSpec("A-ROOF",       30, "CONTINUOUS", "Roof outline, ridge, hip, and drainage",      25),
    LayerSpec("A-ROOF-HATCH", 8, "CONTINUOUS", "Roof covering graphic notation (not takeoff)", 13),
    LayerSpec("A-ROOF-EDGE", 7, "CONTINUOUS", "Source-resolved fascia and verge faces", 25),
    # ── Electrical (E-*) ────────────────────────────────────────────────
    LayerSpec("E-LIGHT",      2, "CONTINUOUS", "Light fixtures",                             25),
    LayerSpec("E-POWER",      5, "CONTINUOUS", "Receptacles / outlets",                      25),
    LayerSpec("E-CIRC",       1, "DASHED",     "Circuit / home-run lines",                   18),
    LayerSpec("E-PANEL",      7, "CONTINUOUS", "Panelboard symbols",                         25),
    LayerSpec("E-TEXT",       7, "CONTINUOUS", "Electrical text/labels",                     13),
    LayerSpec("E-DIMS",       2, "CONTINUOUS", "Electrical dims (rare)",                     13),
    # ── Plumbing / sanitary package v2 (P-*) ─────────────────────────────
    # The discipline ZIP uses P for plumbing.  Legacy per-floor DXFs retain
    # their older S-* source layers for one compatibility cycle and are mapped
    # during package projection; see ``discipline_dxf_package``.
    LayerSpec("P-PIPE-CW",    5, "CONTINUOUS", "Cold-water pipe runs",                       25),
    LayerSpec("P-PIPE-HW",    1, "CONTINUOUS", "Hot-water pipe runs",                        35),
    LayerSpec("P-PIPE-SAN",   3, "CONTINUOUS", "Sanitary drainage pipe runs",                35),
    LayerSpec("P-PIPE-VNT",   4, "DASHED2",    "Vent stacks and vent pipe runs",             25),
    LayerSpec("P-FIXT",       6, "CONTINUOUS", "Plumbing fixtures",                          18),
    LayerSpec("P-RISER",      1, "CONTINUOUS", "Plumbing riser penetration markers",         25),
    # The shipped monochrome CTB maps ACI 6 to black. Do not use ACI 7 here:
    # the DXF renderer treats it as the white foreground colour on paper.
    LayerSpec("P-ANNO",       6, "CONTINUOUS", "Plumbing labels, schedules and callouts",    18),
    # ── Structural package v2 (S-*) ──────────────────────────────────────
    LayerSpec("S-GRID",       4, "CENTER",     "Structural grid lines",                      18),
    LayerSpec("S-COLS",       7, "CONTINUOUS", "Columns (heavy like walls)",                 50),
    LayerSpec("S-FOOT",       7, "HIDDEN",     "Footings (below grade)",                     35),
    LayerSpec("S-BEAM",       7, "HIDDEN",     "Beams (overhead, hidden in plan)",           35),
    LayerSpec("S-REBAR",      1, "CONTINUOUS", "Rebar callouts",                             25),
    LayerSpec("S-DIMS",       3, "CONTINUOUS", "Structural dimensions",                      13),
    LayerSpec("S-ANNO",       7, "CONTINUOUS", "Structural IDs and preliminary gaps",        13),
    # ── Legacy floor-package source profile (S-* / C-*) ──────────────────
    # Do not use these in the Phase 28I discipline ZIP. They remain canonical
    # only because ``floor-*.dxf`` is retained for one release.
    LayerSpec("S-PIPE",       5, "CONTINUOUS", "All pipe runs (CW/HW/DR/VT differentiated by entity attribute)", 35),
    LayerSpec("S-FIXT",       6, "CONTINUOUS", "Plumbing fixtures",                          18),
    LayerSpec("S-RISER",      1, "CONTINUOUS", "Sanitary riser penetration markers",         25),
    LayerSpec("S-VENT",       4, "DASHED2",    "Vent stacks / risers",                       25),
    LayerSpec("S-TEXT",       6, "CONTINUOUS", "Pipe labels (Ø, slope)",                     13),
    LayerSpec("C-GRID",       4, "CENTER",     "Legacy structural grid lines",               18),
    LayerSpec("C-COL",        7, "CONTINUOUS", "Legacy structural columns",                  50),
    LayerSpec("C-FOOT",       7, "HIDDEN",     "Legacy structural footings",                  35),
    LayerSpec("C-BEAM",       7, "HIDDEN",     "Legacy structural beams",                     35),
    LayerSpec("C-REBAR",      1, "CONTINUOUS", "Legacy structural rebar callouts",           25),
    LayerSpec("C-DIMS",       3, "CONTINUOUS", "Legacy structural dimensions",               13),
    LayerSpec("C-TEXT",       7, "CONTINUOUS", "Legacy structural IDs",                      13),
    # ── Civil / site (C-*) ───────────────────────────────────────────────
    LayerSpec("C-SITE",       30, "CONTINUOUS", "Site/cadastral boundary",                    35),
    LayerSpec("C-ROAD",       5, "CONTINUOUS", "Road frontage and access edge",               50),
    LayerSpec("C-SETBACK",    4, "DASHED", "Brief-derived setback envelope",                   18),
    # ── Shared / Sheet (X-*) ────────────────────────────────────────────
    # These are paper-space entities.  ACI 6 stays black under the packaged
    # CTB and in the local DXF rasterizer; ACI 7 is treated as a white
    # foreground colour by the latter and makes title data unreadable.
    LayerSpec("X-TBLK",       7, "CONTINUOUS", "Title block frame + ATTRIB",                 35),
    LayerSpec("X-NORT",       6, "CONTINUOUS", "North arrow",                                25),
    LayerSpec("X-SCBAR",      6, "CONTINUOUS", "Scale bar",                                  25),
    LayerSpec("X-VPORT",      7, "CONTINUOUS", "Paper-space viewport frames (non-plot)",       0),
    # ── Non-plot ────────────────────────────────────────────────────────
    LayerSpec("DEFPOINTS",    7, "CONTINUOUS", "Audit XDATA marker points",                   0),
)

CANONICAL_LAYER_BY_NAME = {layer.name: layer for layer in CANONICAL_LAYER_SPECS}

DISCIPLINE_PACKAGE_LAYER_SCHEMA_VERSION = "SCAFFOLD-LAYER-V2"

LEGACY_LAYER_NAMES: frozenset[str] = frozenset({
    "A-ROOM-TEXT",
    "X-GRID",
    "X-NORTH",
    "A-WINDOW",      # → A-WIND
    "A-ROOM-NAME",   # → A-ROOM
    "A-ROOM-AREA",   # → A-ROOM
    "A-ANNO-NOTE",   # → A-ANNO
    "A-TITLE",       # → X-TBLK (legacy during transition; keep in validator)
    "A-NORTH",       # → X-NORT
    "X-SCAL-BAR",    # → X-SCBAR
    "A-OPENING",     # superseded by A-DOOR / A-WIND entity attributes
    "A-GRID-IDEN",   # merged into A-GRID
    "A-TEXT",        # superseded by discipline-specific A-ANNO / E-TEXT / S-TEXT / C-TEXT
})

NORTH_ARROW_ROTATION_DEG = {
    # §10.4: arrow points toward building front/facade direction.
    # north→UP(90°), east→LEFT(180°), south→DOWN(270°), west→RIGHT(0°).
    "east": 180.0,
    "northeast": 135.0,
    "north": 90.0,
    "northwest": 45.0,
    "west": 0.0,
    "southwest": 315.0,
    "south": 270.0,
    "southeast": 225.0,
}

ORIENTATION_ALIASES = {
    "e": "east",
    "east-facing": "east",
    "east_facing": "east",
    "n": "north",
    "north-facing": "north",
    "north_facing": "north",
    "w": "west",
    "west-facing": "west",
    "west_facing": "west",
    "s": "south",
    "south-facing": "south",
    "south_facing": "south",
    "ne": "northeast",
    "north-east": "northeast",
    "nw": "northwest",
    "north-west": "northwest",
    "se": "southeast",
    "south-east": "southeast",
    "sw": "southwest",
    "south-west": "southwest",
}


def safe_float(value: Any, default: float) -> float:
    """Return value as float, falling back to default on bad input."""

    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int) -> int:
    """Return value as int, falling back to default on bad input."""

    try:
        if value is None:
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def snap_mm(value_mm: float, grid_mm: float = COARSE_SNAP_MM) -> float:
    """Snap millimeter coordinate to the configured grid."""

    if grid_mm <= 0:
        return float(value_mm)
    return round(float(value_mm) / grid_mm) * grid_mm


def meters_to_snapped_mm(value_m: Any, grid_mm: float = COARSE_SNAP_MM) -> float:
    """Convert meters to millimeters and snap to convention grid."""

    return snap_mm(safe_float(value_m, 0.0) * MM_PER_M, grid_mm)


def coerce_uuid(value: Any, namespace_hint: str) -> uuid.UUID:
    """Coerce arbitrary IDs to stable UUIDs for generator-only inputs."""

    if isinstance(value, uuid.UUID):
        return value
    if value is not None:
        text = str(value)
        try:
            return uuid.UUID(text)
        except ValueError:
            return uuid.uuid5(uuid.NAMESPACE_URL, f"{namespace_hint}:{text}")
    return uuid.uuid5(uuid.NAMESPACE_URL, f"{namespace_hint}:missing")


def normalize_orientation(value: Any) -> str:
    """Normalize brief orientation values to a known compass token."""

    if isinstance(value, dict):
        return normalize_orientation(value.get("value") or value.get("label"))
    if value is None:
        return "north"
    text = str(value).strip().lower().replace("_", "-")
    if not text:
        return "north"
    return ORIENTATION_ALIASES.get(text, text if text in NORTH_ARROW_ROTATION_DEG else "north")


def orientation_source(spec_json: Mapping[str, Any]) -> Any:
    """Return the first stored front direction as it was written, or None when the spec names no side."""

    candidates: list[Any] = [
        spec_json.get("orientation"),
        spec_json.get("front_orientation"),
        spec_json.get("site_orientation"),
    ]
    site = spec_json.get("site")
    if isinstance(site, dict):
        candidates.extend(
            [
                site.get("orientation"),
                site.get("front_orientation"),
                site.get("frontage_orientation"),
                site.get("facing"),
            ]
        )
    brief = spec_json.get("brief")
    if isinstance(brief, dict):
        candidates.extend([brief.get("orientation"), brief.get("front_orientation")])

    return next((candidate for candidate in candidates if candidate is not None), None)


def extract_orientation(spec_json: dict[str, Any]) -> str:
    """Extract front/site orientation from known spec snapshots."""

    return normalize_orientation(orientation_source(spec_json))


def north_arrow_rotation_deg(orientation: str) -> float:
    """Legacy +Y-front angle; source-aware drawings use drawing_orientation."""

    return NORTH_ARROW_ROTATION_DEG.get(normalize_orientation(orientation), 90.0)


def build_audit_tag(
    project_code: str,
    spec_version: int,
    design_run_id: uuid.UUID,
    export_id: uuid.UUID | None = None,
) -> str:
    """Build the drawing audit tag, including export lineage when available."""

    tag = f"SCAFFOLD-RUN:{project_code}:v{spec_version}:run-{design_run_id}"
    if export_id is not None:
        tag = f"{tag}:exp-{export_id}"
    return tag


def xdata_strings(*values: Any) -> list[tuple[int, str]]:
    """Build simple text XDATA payload entries."""

    return [(1000, str(value)) for value in values if value is not None]


def visible_audit_tag(audit_tag: str) -> str:
    """Keep human-readable references short while preserving full metadata lineage."""
    return re.sub(r"(?i)(:(?:run|exp)-[0-9a-f]{8})-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b",
                  r"\1", audit_tag)
