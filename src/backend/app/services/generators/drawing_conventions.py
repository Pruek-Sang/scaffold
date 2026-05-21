"""Shared drawing convention constants for SCAFFOLD generators.

The values in this module are implementation constants for
SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md v1.0.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

CONVENTION_VERSION = "SCAFFOLD-BIM-GEOMETRY-v1.0"

MM_PER_M = 1000.0
COARSE_SNAP_MM = 100.0
DEFAULT_DRAWING_SCALE = 50

A3_LANDSCAPE_MM = (420.0, 297.0)
A1_LANDSCAPE_MM = (841.0, 594.0)
DEFAULT_SHEET_SIZE = "A3"
DEFAULT_SHEET_SIZE_MM = A3_LANDSCAPE_MM
SHEET_MARGIN_MM = 10.0

TITLE_BLOCK_WIDTH_MM = 180.0
TITLE_BLOCK_HEIGHT_MM = 80.0
TITLE_BLOCK_SHEET_NO = "A-01"
TITLE_BLOCK_TITLE = "FLOOR PLAN"

SCALE_BAR_LENGTH_MM = 100.0
SCALE_BAR_SEGMENTS = 5
SCALE_BAR_MODEL_LENGTH_M = 5.0

APPID_SCAFFOLD = "SCAFFOLD"


@dataclass(frozen=True)
class LayerSpec:
    """CAD layer definition from the locked drawing convention."""

    name: str
    color: int
    linetype: str
    description: str


CANONICAL_LAYER_SPECS: tuple[LayerSpec, ...] = (
    LayerSpec("A-WALL", 7, "CONTINUOUS", "Architecture wall and room outline"),
    LayerSpec("A-DOOR", 4, "CONTINUOUS", "Door blocks and swing arcs"),
    LayerSpec("A-WINDOW", 4, "CONTINUOUS", "Window blocks"),
    LayerSpec("A-OPENING", 6, "CONTINUOUS", "Openings without door/window"),
    LayerSpec("A-ROOM-AREA", 252, "CONTINUOUS", "Closed room boundary polygon"),
    LayerSpec("A-ROOM-NAME", 7, "CONTINUOUS", "Room name and area text"),
    LayerSpec("A-TEXT", 7, "CONTINUOUS", "General architectural text"),
    LayerSpec("A-DIMS", 3, "CONTINUOUS", "Architecture dimensions"),
    LayerSpec("A-GRID", 4, "CENTER", "Column grid lines and labels"),
    LayerSpec("A-GRID-IDEN", 4, "CONTINUOUS", "Grid bubbles and identifiers"),
    LayerSpec("A-NORTH", 7, "CONTINUOUS", "North arrow and label"),
    LayerSpec("A-TITLE", 7, "CONTINUOUS", "Title block and sheet metadata"),
    LayerSpec("A-ANNO-NOTE", 7, "CONTINUOUS", "Drawing title and notes"),
    LayerSpec("X-SCAL-BAR", 7, "CONTINUOUS", "Paper-space scale bar"),
)

CANONICAL_LAYER_BY_NAME = {layer.name: layer for layer in CANONICAL_LAYER_SPECS}

LEGACY_LAYER_NAMES = frozenset({"A-ROOM-TEXT", "X-GRID", "X-NORTH"})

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


def extract_orientation(spec_json: dict[str, Any]) -> str:
    """Extract front/site orientation from known spec snapshots."""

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

    for candidate in candidates:
        orientation = normalize_orientation(candidate)
        if orientation != "north" or candidate is not None:
            return orientation
    return "north"


def north_arrow_rotation_deg(orientation: str) -> float:
    """Return north-arrow rotation in degrees, CCW from +X."""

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
