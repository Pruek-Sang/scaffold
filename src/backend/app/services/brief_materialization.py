"""
Brief Materialization Service — Wave 2 Data Contract
=====================================================
Async service that materialises a ``ProjectSpec`` into a preliminary,
engineer-editable residential room program and persisted geometry.

Logic:
  1. Extract floor, bedroom, bathroom, and parking counts from ``spec_json``.
  2. Build a source-driven room program and select a stable layout variant.
  3. Create ``Floor`` rows if missing (idempotent by project_id + floor_number).
  4. Reconcile preliminary ``Room`` rows and remove stale preliminary output.
  5. Preserve confirmed or engineer-owned rooms and geometry.
  6. Persist boundaries, walls, and hosted openings for Canvas/PDF/DXF.
  7. Tag generated rows: ``status="preliminary"``, ``source="ai"``,
     ``source_spec_id=project_spec.id``.

Design:
  - Uses ``AsyncSession`` + ``select()`` — NO ``db.query()``.
  - All tables in ``bim`` schema.
  - Idempotent: safe to re-run with the same ProjectSpec.

References:
  - ADR-011: Room as primary BIM unit
  - ADR-002: project_specs as source of truth
"""

from __future__ import annotations

import uuid
import math
import hashlib
import json
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol, Sequence, TypedDict

if TYPE_CHECKING:
    from app.services.calculators.civil_v2.framing_load_path import FramingGrid
    from app.services.calculators.stair_access import StairAccessOpening

from pydantic import BaseModel, Field
from shapely import get_coordinates, union_all
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import (
    Floor,
    Project,
    ProjectSpec,
    Room,
    Assumption,
    MissingInput,
)
from app.models.geometry_runtime import (
    Footing,
    Opening,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    RoomBoundaryVertex,
    SectionLineORM,
    SiteBoundaryVertex,
    StairShaft,
    StructuralColumn,
    StructuralGrid,
    WallSegment,
)
from app.services.calculators.layout_engine import (
    LayoutReservation,
    RoomLayout,
    generate_layout,
    select_layout_variant,
)
from app.services.calculators.opening_layout import (
    DerivedOpening,
    OpeningAssemblyInputError,
    apply_opening_assembly_selections,
    apply_preliminary_opening_profiles,
    derive_preliminary_openings,
    derive_wall_adjacencies,
    validate_opening_assembly_selections,
)
from app.services.calculators.room_program import (
    ROOM_DIMENSIONS_M,
    build_residential_room_program,
    normalize_room_dimension_overrides,
)
from app.services.calculators.residential_site_program import (
    ENCLOSED_STOREYS_CIRCULATION_ROOMS,
    HALLWAY_EXTENSION_RULE,
    compose_enclosed_storeys,
    select_site_room_program,
    select_sketch_room_program,
)
from app.services.calculators.hallway_design_source import restore_hallway_design
from app.services.calculators.section_station import (
    RULE as SECTION_STATION_RULE,
    CrossWall,
    OpenArea,
    clear_section_station,
)
from app.services.calculators.stair_geometry import (
    DEFAULT_GUARD_INTRUSION_ALLOWANCE_MM,
    DEFAULT_GUARD_POST_SETBACK_MM,
    ENCLOSED_STOREYS_CIRCULATION_RULE,
    ENCLOSED_STOREYS_RULE,
    PROFILE_ID as STAIR_PROFILE_ID,
    SOLVER_ID as STAIR_SOLVER_ID,
    StairDesignProfile,
    StairGeometryInputError,
    solve_u_stair,
)
from app.models.catalog import CatalogEntry
from app.services.protected_layout_source import ProtectedIncomingAperture, is_protected, load_protected_program_source
from app.services.pilot_layout import FIXED_FRAME, HIP, MUJI, approved_layout, pilot_selection, reject, requested_pilot, slot_layouts
from app.services.site_spec_fields import SiteInputError, resolve_site_numeric_leaf
from src.ai.rag.brief_contract import RESIDENTIAL_BRIEF_PROFILE
from src.shared.utils.site_dimensions import SQM_PER_SQWAH, rectangular_area_conflict
from app.services.calculators.roof_geometry import (
    EDGE_TRIM_DEFAULT_DROP_MM, EDGE_TRIM_PROFILE_ID, RoofGeometryInputError,
    DECLARED_GABLE_SOLVER_ID, DECLARED_HIP_SOLVER_ID, DECLARED_MONO_SOLVER_ID,
    build_roof_edge_trim, minimum_roof_elevation_mm, solve_declared_gable_roof,
    solve_declared_hip_roof, solve_declared_mono_roof,
    solve_rectangular_roof,
)


class _LayoutBoundOptions(TypedDict, total=False):
    max_row_width_m: float
    hard_bounds_m: tuple[float, float]


class MaterializationSummary(BaseModel):
    """Summary of what happened during materialization.

    Attributes:
        floors_created: Number of Floor rows inserted.
        rooms_created: Number of Room rows inserted.
        rooms_preserved: Number of existing Room rows skipped (confirmed).
    """

    floors_created: int = Field(default=0, ge=0)
    floors_updated: int = Field(default=0, ge=0)
    rooms_created: int = Field(default=0, ge=0)
    rooms_updated: int = Field(default=0, ge=0)
    rooms_preserved: int = Field(default=0, ge=0)


ROOM_TYPE_DIMENSIONS = ROOM_DIMENSIONS_M
BRIEF_WALL_THICKNESS_M = Decimal("0.15")


def _preliminary_wall_height_m(spec_json: Mapping[str, Any] | None) -> Decimal:
    """Resolve preliminary wall height while preserving 2.80 m for legacy specs."""
    arch = (spec_json or {}).get("architecture")
    targets = arch.get("ceiling_targets_m") if isinstance(arch, Mapping) else None
    if not isinstance(targets, Mapping) or not targets:
        return Decimal("2.80")
    numeric = [float(v) for v in targets.values() if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0]
    if not numeric:
        return Decimal("2.80")
    max_target = max(numeric)
    needed = max(2.80, math.ceil((max_target + 0.18) * 20.0) / 20.0)
    if max_target >= 3.00:
        needed = max(needed, 3.20)
    elif max_target >= 2.70:
        needed = max(needed, 3.00)
    program = (spec_json or {}).get("program")
    floors_entry = program.get("floor_count") if isinstance(program, Mapping) else None
    floors_val = floors_entry.get("value") if isinstance(floors_entry, Mapping) else floors_entry
    floor_count = int(floors_val) if isinstance(floors_val, (int, float)) and not isinstance(floors_val, bool) else 1
    engineering = (spec_json or {}).get("engineering")
    f2f_entry = engineering.get("floor_to_floor_m") if isinstance(engineering, Mapping) else None
    f2f_val = f2f_entry.get("value") if isinstance(f2f_entry, Mapping) else f2f_entry
    if floor_count >= 2 and isinstance(f2f_val, (int, float)) and not isinstance(f2f_val, bool) and f2f_val > 0:
        needed = min(needed, max(2.80, round(float(f2f_val) - 0.20, 2)))
    return Decimal(f"{needed:.2f}")


# Depth kept for the 200 mm floor beam over the stair window, measured down from the upper floor level.
STAIR_WINDOW_BEAM_M = 0.45


def _preliminary_vehicle_opening_height_m(
    spec_json: Mapping[str, Any] | None,
    wall_height_m: Decimal,
) -> float:
    """Return 2.1 m for legacy specs, or clear height coordinated with 3.00 m parking ceiling target."""
    arch = (spec_json or {}).get("architecture")
    targets = arch.get("ceiling_targets_m") if isinstance(arch, Mapping) else None
    if not isinstance(targets, Mapping) or "parking" not in targets:
        return 2.1
    parking_target = targets.get("parking")
    if not isinstance(parking_target, (int, float)) or isinstance(parking_target, bool):
        return 2.1
    return round(min(float(parking_target) - 0.20, float(wall_height_m) - 0.20), 2)


def _stair_design_is_explicit(spec_json: Mapping[str, Any]) -> bool:
    program = spec_json.get("program", {})
    selection = program.get("stair_design") if isinstance(program, Mapping) else None
    if isinstance(selection, Mapping) and "value" in selection:
        selection = selection["value"]
    return selection is not None


def _plan_brief_stairs(
    spec_json: dict[str, Any], floor_count: int, floor_to_floor_m: float,
    *, default_origin_m: tuple[float, float] | None = None, default_rotation_deg: int = 0,
    default_framing_allowance_mm: float = 0.0,
    default_guard_allowance_mm: float = 0.0,
    default_guard_post_setback_mm: float = 0.0,
    mirror_x: bool = False,
) -> list[dict[str, Any]]:
    """Resolve preliminary stair surfaces before room packing or DB mutation."""
    program = spec_json.get("program", {})
    selection = program.get("stair_design") if isinstance(program, Mapping) else None
    if isinstance(selection, Mapping) and "value" in selection:
        selection = selection["value"]
    if selection is not None and not isinstance(selection, Mapping):
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair_design must be a mapping")
    if floor_count == 1:
        if selection is not None:
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair_design requires two or more floors")
        return []
    default_stack = selection is None
    selection = dict(selection or {})
    if default_origin_m is not None:
        selection.setdefault("origin_x_mm", default_origin_m[0]*1000)
        selection.setdefault("origin_y_mm", default_origin_m[1]*1000)
    allowed = {"type", "origin_x_mm", "origin_y_mm", "rotation_deg", "profile",
               "available_width_mm", "available_length_mm"}
    if set(selection) - allowed or selection.get("type", "u_shaped") != "u_shaped":
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: unsupported stair_design fields/type")
    profile = None
    if "profile" in selection:
        try:
            if not isinstance(selection["profile"], Mapping):
                raise TypeError("profile must be a mapping")
            profile = StairDesignProfile(**selection["profile"])
        except TypeError as exc:
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: invalid stair profile fields") from exc
    plans = []
    for bottom_number in range(1, floor_count):
        storey_selection = {key: value for key, value in selection.items() if key not in {"type", "profile"}}
        if default_stack:
            storey_selection["rotation_deg"] = (default_rotation_deg+(bottom_number-1)*180) % 360
        geometry = solve_u_stair(
            bottom_level_mm=round((bottom_number - 1) * floor_to_floor_m, 3) * 1000,
            top_level_mm=round(bottom_number * floor_to_floor_m, 3) * 1000,
            profile=profile,
            mirror_x=mirror_x,
            default_framing_allowance_mm=default_framing_allowance_mm if default_stack else 0.0,
            default_guard_allowance_mm=default_guard_allowance_mm if default_stack else 0.0,
            default_guard_post_setback_mm=default_guard_post_setback_mm if default_stack else 0.0,
            **storey_selection,
        )
        rectangle = geometry["reservation_mm"]
        # StairShaft stores origins to 0.1mm and envelope dimensions to 1mm.
        # Reject shifted explicit origins; round an envelope out, never inward.
        if (rectangle["x"] < 0 or rectangle["y"] < 0
                or max(rectangle["x"], rectangle["y"]) > 999999999.9
                or max(rectangle["width"], rectangle["length"]) > 999999):
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair exceeds persisted numeric range/precision")
        values = {"x_m": Decimal(str(rectangle["x"] / 1000)).quantize(Decimal("0.0001")),
                  "y_m": Decimal(str(rectangle["y"] / 1000)).quantize(Decimal("0.0001")),
                  "width_m": Decimal(str(math.ceil(rectangle["width"]) / 1000)),
                  "length_m": Decimal(str(math.ceil(rectangle["length"]) / 1000))}
        if (rectangle["x"] < 0 or rectangle["y"] < 0
                or abs(float(values["x_m"]) * 1000 - rectangle["x"]) > 1e-7
                or abs(float(values["y_m"]) * 1000 - rectangle["y"]) > 1e-7
                or max(abs(values["x_m"]), abs(values["y_m"])) > Decimal("999999.9999")
                or max(values["width_m"], values["length_m"]) > Decimal("999.999")):
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair exceeds persisted numeric range/precision")
        plans.append({"shaft_label": f"STAIR-F{bottom_number:02d}-F{bottom_number + 1:02d}",
                      "bottom_floor_number": bottom_number, "top_floor_number": bottom_number + 1,
                      "geometry": geometry, **values})
    return plans


def _stair_reservations(plans: list[dict[str, Any]], floor_number: int) -> tuple[LayoutReservation, ...]:
    # Adjacent storeys share a shaft footprint. Union identical envelopes so
    # a middle floor does not reserve/price the same circulation twice.
    rectangles: dict[tuple[float, float, float, float], LayoutReservation] = {}
    for plan in plans:
        if plan["bottom_floor_number"] <= floor_number <= plan["top_floor_number"]:
            coords = (float(plan["x_m"]), float(plan["y_m"]), float(plan["width_m"]), float(plan["length_m"]))
            rectangles.setdefault(coords, LayoutReservation(plan["shaft_label"], *coords))
    return tuple(rectangles.values())


async def _preflight_stair_rows(
    db: AsyncSession, project_id: uuid.UUID, spec_id: uuid.UUID, plans: list[dict[str, Any]],
    *, existing: Sequence[StairShaft] | None = None,
) -> list[StairShaft]:
    rows = list(existing) if existing is not None else list((await db.execute(select(StairShaft).where(
        StairShaft.project_id == project_id, StairShaft.design_run_id.is_(None),
    ))).scalars().all())
    managed = {plan["shaft_label"]: plan for plan in plans}
    for row in rows:
        protected = row.status in {"confirmed", "verified"} or row.source in {"engineer", "user"}
        plan = managed.get(row.shaft_label)
        unchanged = (plan is not None
                     and (row.properties or {}).get("stair_geometry") == plan["geometry"]
                     and all(getattr(row, key) == plan[key] for key in (
                         "bottom_floor_number", "top_floor_number", "x_m", "y_m", "width_m", "length_m")))
        if protected and unchanged:
            continue
        if (protected
                or (row.properties or {}).get("source_rule") != STAIR_SOLVER_ID):
            raise StairGeometryInputError(
                "NEEDS_ENGINEER_RECONFIRMATION: existing stair source must be coordinated, not replaced"
            )
    if len({row.shaft_label for row in rows if row.shaft_label in managed}) != sum(
            row.shaft_label in managed for row in rows):
        raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: duplicate managed stair sources")
    return rows


async def _assert_stair_room_clearance(
    db: AsyncSession, floor: Floor, reservations: tuple[LayoutReservation, ...],
) -> None:
    if not reservations:
        return
    vertices = list((await db.execute(select(RoomBoundaryVertex).where(
        RoomBoundaryVertex.floor_id == floor.id, RoomBoundaryVertex.design_run_id.is_(None),
    ))).scalars().all())
    by_room: dict[uuid.UUID, list[Any]] = {}
    for vertex in vertices:
        by_room.setdefault(vertex.room_id, []).append(vertex)
    room_bounds = []
    for room_id, points in by_room.items():
        xs, ys = [float(p.x_m) for p in points], [float(p.y_m) for p in points]
        if not all(math.isfinite(v) for v in [*xs, *ys]):
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: non-finite room/stair clearance geometry")
        # Conservative for protected nonrectangular rooms: never silently
        # replace an engineer polygon with a generated rectangle to make it fit.
        for r in reservations:
            if (min(max(xs), r.x + r.width) > max(min(xs), r.x) + 1e-7
                    and min(max(ys), r.y + r.length) > max(min(ys), r.y) + 1e-7):
                raise StairGeometryInputError(
                    f"NEEDS_ENGINEER_RECONFIRMATION: room {room_id} overlaps stair {r.source_id} on floor {floor.floor_number}"
                )
        room_bounds.append((str(room_id), min(xs), min(ys), max(xs), max(ys)))
    for index, (room_label, x0, y0, x1, y1) in enumerate(room_bounds):
        for other_id, ax0, ay0, ax1, ay1 in room_bounds[index + 1:]:
            if min(x1, ax1) > max(x0, ax0) + 1e-7 and min(y1, ay1) > max(y0, ay0) + 1e-7:
                raise StairGeometryInputError(
                    f"NEEDS_ENGINEER_RECONFIRMATION: reserved layout overlaps rooms {room_label}/{other_id} on floor {floor.floor_number}"
                )


async def _persist_stair_sources(
    db: AsyncSession, project: Project, project_spec: ProjectSpec,
    floors: dict[int, Floor], plans: list[dict[str, Any]], existing: list[StairShaft],
) -> list[StairShaft]:
    persisted = []
    for plan in plans:
        for floor_key, level_key in (("bottom_floor_number", "bottom_level_mm"),
                                     ("top_floor_number", "top_level_mm")):
            floor = floors.get(plan[floor_key])
            if (floor is None or floor.level_z_m is None
                    or not math.isfinite(float(floor.level_z_m))
                    or abs(float(floor.level_z_m) * 1000 - plan["geometry"][level_key]) > 1e-6):
                raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair geometry disagrees with persisted floor levels")
    by_label = {row.shaft_label: row for row in existing}
    labels = {plan["shaft_label"] for plan in plans}
    for existing_row in existing:
        if existing_row.shaft_label not in labels:
            if existing_row.status in {"confirmed", "verified"} or existing_row.source in {"engineer", "user"}:
                raise StairGeometryInputError("NEEDS_ENGINEER_RECONFIRMATION: cannot remove protected stair")
            await db.delete(existing_row)
    for plan in plans:
        label = plan["shaft_label"]
        row = by_label.get(label)
        if row is not None and (row.status in {"confirmed", "verified"} or row.source in {"engineer", "user"}):
            if row.floor_id != floors[plan["bottom_floor_number"]].id:
                raise StairGeometryInputError("NEEDS_ENGINEER_RECONFIRMATION: protected stair floor identity disagrees")
            if row.source_spec_id != project_spec.id:
                row.source_spec_id = project_spec.id
                properties = deepcopy(row.properties or {})
                provenance = dict(properties.get("input_provenance") or {})
                provenance["source_spec_id"] = str(project_spec.id)
                properties["input_provenance"] = provenance
                row.properties = properties
            persisted.append(row)
            continue
        if row is None:
            row = StairShaft(id=uuid.uuid5(project.id, f"brief-stair:{label}"),
                             project_id=project.id, shaft_label=label, design_run_id=None)
            db.add(row)
        row.floor_id = floors[plan["bottom_floor_number"]].id
        for key in ("bottom_floor_number", "top_floor_number", "x_m", "y_m", "width_m", "length_m"):
            setattr(row, key, plan[key])
        row.properties = {**deepcopy(row.properties or {}),
                          "source_rule": STAIR_SOLVER_ID, "stair_geometry": deepcopy(plan["geometry"]),
                          "input_provenance": {"profile_id": STAIR_PROFILE_ID,
                              "selection_path": "program.stair_design", "levels_source": "bim.floors",
                              "stack_turn_rule": "explicit_design_input" if _stair_design_is_explicit(
                                  project_spec.spec_json
                              ) else "SCAFFOLD-ALTERNATING-U-STAIR-STACK/1",
                              "placement_rule": plan.get("placement_rule", "preliminary_origin"),
                              **({"circulation_rule": ENCLOSED_STOREYS_CIRCULATION_RULE}
                                 if plan.get("placement_rule") == ENCLOSED_STOREYS_RULE else {}),
                              "bottom_floor_id": str(floors[plan["bottom_floor_number"]].id),
                              "top_floor_id": str(floors[plan["top_floor_number"]].id),
                              "source_spec_id": str(project_spec.id),
                              "storey_height_basis": "persisted_spec" if _field_exists(
                                  project_spec.spec_json, ["engineering", "floor_to_floor_m"]
                              ) else "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STOREY/1:3m"}}
        row.source_spec_id = project_spec.id
        row.source, row.status, row.confidence = "ai", "preliminary", Decimal("0.60")
        persisted.append(row)
    await db.flush()
    return persisted


def _extract_scalar(
    spec_json: dict[str, Any], *path: str, default: int | float | str | None = 1
) -> Any:
    """Extract a scalar value from nested spec_json, handling provenanced leaf dicts.

    Accepts both canonical SpecCompiler format (leaf dict with ``value`` key)
    and bare scalar values for backward compatibility.

    Args:
        spec_json: The nested spec dict.
        *path: Keys to traverse (e.g. ``"program", "floor_count"``).
        default: Fallback value if the path is missing.

    Returns:
        The extracted scalar value, or *default* if not found.
    """
    current: Any = spec_json
    for key in path:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    if isinstance(current, dict) and "value" in current:
        return current["value"]
    if current is not None and not isinstance(current, dict):
        return current
    return default


def _field_exists(spec_json: dict[str, Any], path: list[str]) -> bool:
    current: Any = spec_json
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return False
        current = current[key]
    if isinstance(current, dict) and "value" in current:
        return current["value"] is not None
    return current is not None and not isinstance(current, dict)


def _coerce_first_int_field(
    spec_json: dict[str, Any],
    paths: list[list[str]],
    default_val: int,
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Read the first populated alias while recording one canonical fallback."""
    selected = next(
        (path for path in paths if _field_exists(spec_json, path)),
        paths[0],
    )
    return _coerce_int_field(spec_json, selected, default_val)


def _coerce_int_field(
    spec_json: dict[str, Any],
    path: list[str],
    default_val: int,
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Coerces a brief field to integer. Logs assumptions/missing inputs.
    Raises ValueError("NEEDS_CLARIFICATION: ...") if invalid or ambiguous.
    """
    val = _extract_scalar(spec_json, *path, default=None)
    field_name = ".".join(path)

    assumptions = []
    missing_inputs = []

    if val is None:
        assumptions.append(
            {
                "field_path": field_name,
                "assumption_text": f"Assumed {path[-1]} is {default_val} because it was missing in the brief.",
                "confidence": 0.5,
                "source": "default",
            }
        )
        missing_inputs.append(
            {
                "field_path": field_name,
                "reason": f"Missing {path[-1]} in project spec. Using default of {default_val}.",
                "severity": "warning",
            }
        )
        return default_val, assumptions, missing_inputs

    if isinstance(val, int):
        return val, assumptions, missing_inputs
    if isinstance(val, float):
        return int(val), assumptions, missing_inputs

    if isinstance(val, str):
        val_clean = val.strip()
        if val_clean.isdigit():
            return int(val_clean), assumptions, missing_inputs

        import re

        m = re.match(
            r"^(\d+)\s*(floor|bedroom|bed|bathroom|bath|parking|car|space|"
            r"story|stories|storey|storeys)s?$",
            val_clean.lower(),
        )
        if m:
            return int(m.group(1)), assumptions, missing_inputs

        raise ValueError(
            f"NEEDS_CLARIFICATION: Ambiguous or invalid value '{val}' for field '{field_name}'."
        )

    raise ValueError(
        f"NEEDS_CLARIFICATION: Invalid type {type(val)} for field '{field_name}'."
    )


def _coerce_float_value(value: Any, default: float | None = None) -> float | None:
    if isinstance(value, dict) and "value" in value:
        value = value["value"]
    if value is None:
        return default
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return default
    return default


def _extract_float(
    spec_json: dict[str, Any], *path: str, default: float | None = None
) -> float | None:
    return _coerce_float_value(
        _extract_scalar(spec_json, *path, default=None), default=default
    )


def _extract_slab_thickness_m(spec_json: dict[str, Any]) -> float:
    """Return structural slab thickness in meters from the current spec."""

    raw_value = (
        _extract_float(spec_json, "civil", "slab_thickness_m", default=None)
        or _extract_float(spec_json, "structure", "floor_thickness", default=None)
        or _extract_float(spec_json, "structure", "slab_thickness_mm", default=None)
        or 150.0
    )
    return raw_value if raw_value <= 1.0 else raw_value / 1000.0


def _derive_lot_dimensions(
    spec_json: dict[str, Any],
) -> tuple[float | None, float | None, str]:
    resolved = {field: resolve_site_numeric_leaf(spec_json, field)
                for field in ("plot_width_m", "plot_depth_m", "land_area_sqw")}
    width_m = resolved["plot_width_m"][1]["value"] if resolved["plot_width_m"] is not None else None
    depth_m = resolved["plot_depth_m"][1]["value"] if resolved["plot_depth_m"] is not None else None
    area_sqw = resolved["land_area_sqw"][1]["value"] if resolved["land_area_sqw"] is not None else None
    assumed_dimensions = _extract_scalar(spec_json, "site", "lot_dimension_status", default=None) == "assumed_from_area"
    if width_m and depth_m:
        if not assumed_dimensions and all(row is not None and row[1]["source"] in {"user", "engineer"}
                                          for row in resolved.values()):
            conflict = rectangular_area_conflict(width_m, depth_m, area_sqw)
            if conflict is not None:
                raise SiteInputError("Explicit lot area conflicts with width x depth; confirm the intended values",
                                     field_path="site", values=conflict)
        return width_m, depth_m, "assumed_from_area" if assumed_dimensions else "user_provided"
    if area_sqw:
        area_m2 = area_sqw * SQM_PER_SQWAH
        if width_m and not depth_m:
            return width_m, round(area_m2 / width_m, 3), "assumed_from_area"
        if depth_m and not width_m:
            return round(area_m2 / depth_m, 3), depth_m, "assumed_from_area"
        width_m = round(math.sqrt(area_m2 * 2.0 / 3.0), 3)
        return width_m, round(area_m2 / width_m, 3), "assumed_from_area"
    return None, None, "needs_data"


def _site_design_intent(
    spec_json: dict[str, Any], width_m: float, depth_m: float
) -> dict[str, Any]:
    """Build traceable preliminary site intent from the Brief-owned lot rectangle."""

    def _site_value(field: str, default: float) -> float:
        resolved = resolve_site_numeric_leaf(spec_json, field)
        return resolved[1]["value"] if resolved is not None else default

    front_m = _site_value("front_setback_m", 3.0)
    rear_m = _site_value("back_setback_m", 2.0)
    side_m = _site_value("side_setback_m", 1.5)
    if width_m-2*side_m <= 0 or depth_m-front_m-rear_m <= 0:
        raise SiteInputError("Declared setbacks leave no positive building envelope; clarify the site inputs",
            field_path="site.setbacks", values={"width_m": width_m, "depth_m": depth_m,
                "front_m": front_m, "rear_m": rear_m, "left_m": side_m, "right_m": side_m,
                "usable_width_m": width_m-2*side_m, "usable_depth_m": depth_m-front_m-rear_m})

    source_status = "derived_preliminary"
    source_rule = "brief_materialization.site_design_intent/1"
    frontage_y = 0.0
    site = spec_json.get("site")
    road_width_input = _extract_scalar(spec_json, "site", "road_width_m", default=None)
    road_width = None if isinstance(road_width_input, bool) else _coerce_float_value(road_width_input)
    road_frontage = (
        [{"id": "edge-0-1", "start_vertex_index": 0, "end_vertex_index": 1,
          "road_name": "ROAD FRONTAGE", "road_width_m": road_width,
          "source_status": "user_provided", "source_path": "spec_json.site.road_width_m"}]
        if road_width is not None and 0 < road_width < math.inf
        and not _extract_scalar(spec_json, "site", "road_frontage", default=None) else []
    )
    from app.services.muji_preliminary import frozen_defaults

    draft = frozen_defaults(spec_json)
    if (draft and road_width_input is None and not _extract_scalar(
            spec_json, "site", "road_frontage", default=None)
            and _extract_scalar(spec_json, "site", "front_direction", default="south") == "south"):
        road_frontage = [{
            "id": "edge-0-1", "start_vertex_index": 0, "end_vertex_index": 1,
            "road_name": "PRELIMINARY ROAD - SURVEY PENDING",
            "road_width_m": draft["site"]["road_width_m"],
            "source_status": "derived_preliminary",
            "source_path": "brief_configuration.muji_preliminary.site.road_width_m",
        }]
    from app.services.pilot_layout import FIXED_FRAME, HIP_DRAFT_ROAD_M

    pilot = (spec_json.get("brief_configuration") or {}).get("pilot_layout") or {}
    if (not road_frontage and road_width_input is None and pilot.get("archetype_id") == "SC-2F-HIP"
            and pilot.get("frame_study") == FIXED_FRAME
            and _extract_scalar(spec_json, "site", "front_direction", default="south") == "south"
            and not _extract_scalar(spec_json, "site", "road_frontage", default=None)):
        # The same stated assumption as the MUJI draft. A declared width always wins.
        road_frontage = [{
            "id": "edge-0-1", "start_vertex_index": 0, "end_vertex_index": 1,
            "road_name": "PRELIMINARY ROAD - SURVEY PENDING", "road_width_m": HIP_DRAFT_ROAD_M,
            "source_status": "derived_preliminary", "source_path": "pilot_layout.HIP_DRAFT_ROAD_M",
        }]
    access_value = site.get("vehicle_access_side") if isinstance(site, dict) else None
    access_side = access_value.get("value") if isinstance(access_value, dict) else access_value
    # The label is a user constraint. The marker within that half of the
    # frontage is still preliminary until the actual vehicle path is checked.
    access_fraction = {"left": 0.25, "right": 0.75}.get(access_side, 0.5) if isinstance(access_side, str) else 0.5
    return {
        **({"road_frontage": road_frontage} if road_frontage else {}),
        "setback_rules": {
            "front_m": round(front_m, 3),
            "rear_m": round(rear_m, 3),
            "left_m": round(side_m, 3),
            "right_m": round(side_m, 3),
        },
        "utility_connections": [
            {
                "id": "utility-water-candidate",
                "type": "water_service_candidate",
                "label": "PRELIMINARY WATER CONNECTION",
                "x_m": round(width_m * 0.15, 3),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            },
            {
                "id": "utility-electrical-candidate",
                "type": "electrical_service_candidate",
                "label": "PRELIMINARY ELECTRICAL CONNECTION",
                "x_m": round(width_m * 0.85, 3),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            },
        ],
        "access_points": [
            {
                "id": "frontage-access-candidate",
                "type": "driveway_candidate",
                "label": "PRELIMINARY SITE ACCESS",
                "x_m": round(width_m * access_fraction, 3),
                **({"requested_side_from_road": access_side} if access_fraction != 0.5 else {}),
                "y_m": frontage_y,
                "source_status": source_status,
                "source_rule": source_rule,
            }
        ],
        "drainage_routes": [
            {
                "id": "site-drainage-candidate",
                "type": "surface_drainage_candidate",
                "label": "PRELIMINARY DRAINAGE - VERIFY GRADES",
                "points": [
                    {"x_m": round(width_m - side_m, 3), "y_m": round(depth_m - rear_m, 3)},
                    {"x_m": round(width_m - side_m, 3), "y_m": round(front_m, 3)},
                    {"x_m": round(width_m * 0.9, 3), "y_m": frontage_y},
                ],
                "source_status": source_status,
                "source_rule": source_rule,
            }
        ],
    }


async def _project_wall_extent(
    db: AsyncSession,
    project_id: uuid.UUID,
    source_spec_id: uuid.UUID,
    *,
    floor_id: uuid.UUID | None = None,
    interior_only: bool = False,
) -> tuple[float, float, float, float] | None:
    stmt = select(WallSegment).where(
        WallSegment.project_id == project_id,
        WallSegment.source_spec_id == source_spec_id,
    )
    if interior_only:
        stmt = stmt.join(Room, Room.id == WallSegment.room_id).where(
            Room.room_type.not_in(("parking", "terrace", "balcony")), WallSegment.design_run_id.is_(None))
    if floor_id is not None:
        stmt = stmt.where(WallSegment.floor_id == floor_id)
    result = await db.execute(stmt)
    walls = list(result.scalars().all())
    points: list[tuple[float, float]] = []
    for wall in walls:
        points.append((float(wall.start_x_m), float(wall.start_y_m)))
        points.append((float(wall.end_x_m), float(wall.end_y_m)))
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _fallback_building_extent(
    spec_json: dict[str, Any],
) -> tuple[float, float, float, float]:
    width_m, depth_m, _status = _derive_lot_dimensions(spec_json)
    front = _extract_float(spec_json, "site", "setback_front", default=3.0) or 3.0
    side = _extract_float(spec_json, "site", "setback_side", default=2.0) or 2.0
    usable_width = max((width_m or 12.0) - (side * 2.0), 4.0)
    usable_depth = max((depth_m or 18.0) - (front + 2.0), 6.0)
    building_width = min(usable_width, 12.0)
    building_depth = min(usable_depth, 10.0)
    return side, front, side + building_width, front + building_depth


@dataclass(frozen=True)
class _SiteLayoutBounds:
    lot_width: float
    lot_depth: float
    front_m: float
    rear_m: float
    left_m: float
    right_m: float

    @property
    def origin(self) -> tuple[float, float]:
        half = float(BRIEF_WALL_THICKNESS_M)/2
        return round(self.left_m+half, 4), round(self.front_m+half, 4)

    @property
    def size(self) -> tuple[float, float]:
        thickness = float(BRIEF_WALL_THICKNESS_M)
        return (round(self.lot_width-self.left_m-self.right_m-thickness, 4),
                round(self.lot_depth-self.front_m-self.rear_m-thickness, 4))

    def values(self) -> dict[str, float]:
        return {"lot_width_m": self.lot_width, "lot_depth_m": self.lot_depth,
            "front_m": self.front_m, "rear_m": self.rear_m, "left_m": self.left_m, "right_m": self.right_m,
            "wall_thickness_m": float(BRIEF_WALL_THICKNESS_M),
            "usable_width_m": self.size[0], "usable_depth_m": self.size[1]}


async def _assert_site_source_containment(db: AsyncSession, project_id: uuid.UUID, bounds: _SiteLayoutBounds) -> None:
    """Read persisted source faces, including protected rows; never move a renderer."""
    walls = list((await db.execute(select(WallSegment).where(
        WallSegment.project_id == project_id, WallSegment.design_run_id.is_(None),
    ))).scalars().all())
    violations = []
    for wall in walls:
        half = float(wall.thickness_m)/2
        points = [(float(wall.start_x_m), float(wall.start_y_m)),
                  (float(wall.end_x_m), float(wall.end_y_m))]
        if any(x-half < bounds.left_m-1e-7 or x+half > bounds.lot_width-bounds.right_m+1e-7
               or y-half < bounds.front_m-1e-7 or y+half > bounds.lot_depth-bounds.rear_m+1e-7 for x, y in points):
            violations.append(str(wall.id))
    if violations:
        raise SiteInputError("Persisted wall faces exceed declared site envelope; source reconfirmation required",
            field_path="site.layout", values={**bounds.values(), "wall_ids": violations})
    roof = list((await db.execute(select(RoofPlaneBoundaryVertex).join(RoofPlane,
        RoofPlane.id == RoofPlaneBoundaryVertex.roof_plane_id).where(
        RoofPlane.project_id == project_id, RoofPlane.design_run_id.is_(None),
    ))).scalars().all())
    violations = [str(row.id) for row in roof if not (-1e-7 <= float(row.x_m) <= bounds.lot_width+1e-7
        and -1e-7 <= float(row.y_m) <= bounds.lot_depth+1e-7)]
    if violations:
        raise SiteInputError("Solved roof lies outside declared lot; source reconfirmation required",
            field_path="site.roof", values={**bounds.values(), "roof_boundary_ids": violations})


async def _ensure_site_boundary(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
) -> None:
    width_m, depth_m, dimension_status = _derive_lot_dimensions(
        project_spec.spec_json or {}
    )
    origin_x = origin_y = 0.0
    if not width_m or not depth_m:
        profile = _extract_scalar(project_spec.spec_json, "program", "residential_brief_profile")
        if profile != RESIDENTIAL_BRIEF_PROFILE:
            return
        extent = await _project_wall_extent(db, project.id, project_spec.id)
        if extent is None:
            return
        # The sketch working extent reserves room for exterior service proposals.
        # It carries no surveyed lot, road width, boundary or setback evidence.
        wall_margin = float(BRIEF_WALL_THICKNESS_M) / 2
        xmin, ymin, xmax, ymax = extent
        origin_x, origin_y = xmin - 1.5 - wall_margin, ymin - 3.0 - wall_margin
        width_m = xmax - origin_x + 1.5 + wall_margin
        depth_m = ymax - origin_y + 2.0 + wall_margin
        dimension_status = "derived_sketch_extent"

    existing = await db.execute(
        select(SiteBoundaryVertex)
        .where(SiteBoundaryVertex.project_id == project.id)
        .order_by(SiteBoundaryVertex.vertex_order)
    )
    existing_vertices = list(existing.scalars().all())
    vertices = [
        (1, origin_x, origin_y, True),
        (2, origin_x + width_m, origin_y, False),
        (3, origin_x + width_m, origin_y + depth_m, False),
        (4, origin_x, origin_y + depth_m, False),
    ]
    design_intent = _site_design_intent(project_spec.spec_json or {}, width_m, depth_m)
    if dimension_status == "derived_sketch_extent":
        design_intent.pop("road_frontage", None)
        design_intent.pop("access_points", None)
        design_intent.pop("drainage_routes", None)
        for point in design_intent["utility_connections"]:
            point["x_m"] = round(point["x_m"] + origin_x, 4)
            point["y_m"] = round(point["y_m"] + origin_y, 4)
        design_intent["review_status"] = "SITE_BOUNDARY_NOT_PROVIDED"
    if existing_vertices:
        by_order = {vertex.vertex_order: vertex for vertex in existing_vertices}
        if set(by_order) != {1, 2, 3, 4}:
            return
        if any(
            vertex.source != "ai" or vertex.status != "preliminary"
            for vertex in existing_vertices
        ):
            return
        for order, x_m, y_m, is_road_frontage in vertices:
            vertex = by_order[order]
            vertex.x_m = Decimal(str(x_m))
            vertex.y_m = Decimal(str(y_m))
            vertex.distance_to_next_m = Decimal(
                str(width_m if order in (1, 3) else depth_m)
            )
            vertex.properties = {
                "is_road_frontage": is_road_frontage,
                "dimension_status": dimension_status,
                "source_rule": "brief_materialization.site_rect",
                **(design_intent if order == 1 else {}),
            }
            vertex.source_spec_id = project_spec.id
        return

    for order, x_m, y_m, is_road_frontage in vertices:
        db.add(
            SiteBoundaryVertex(
                project_id=project.id,
                vertex_order=order,
                x_m=Decimal(str(x_m)),
                y_m=Decimal(str(y_m)),
                distance_to_next_m=Decimal(
                    str(width_m if order in (1, 3) else depth_m)
                ),
                properties={
                    "is_road_frontage": is_road_frontage,
                    "dimension_status": dimension_status,
                    "source_rule": "brief_materialization.site_rect",
                    **(design_intent if order == 1 else {}),
                },
                source_spec_id=project_spec.id,
                # This geometry belongs to the spec.  BriefMappingRun ids are
                # provenance, not DesignRun ids; export loading treats NULL as the
                # immutable spec-level fallback for a later design run.
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
        )


async def _clear_section_cut(
    db: AsyncSession, project_id: uuid.UUID, source_spec_id: uuid.UUID, *,
    preferred_m: float, limits_m: tuple[float, float], horizontal: bool,
) -> float:
    """Move a generic cut off any wall that runs along it, on every floor."""
    rows = (await db.execute(
        select(WallSegment, Room.room_type).join(Room, Room.id == WallSegment.room_id).where(
            WallSegment.project_id == project_id,
            WallSegment.source_spec_id == source_spec_id,
            WallSegment.design_run_id.is_(None),
        )
    )).all()
    walls: list[CrossWall] = []
    open_rooms: dict[uuid.UUID, list[tuple[float, float]]] = {}
    for wall, room_type in rows:
        # (along the cut, across the cut)
        ends = [(float(x), float(y)) if horizontal else (float(y), float(x))
                for x, y in ((wall.start_x_m, wall.start_y_m), (wall.end_x_m, wall.end_y_m))]
        if abs(ends[0][1] - ends[1][1]) <= 1e-6 < abs(ends[0][0] - ends[1][0]):
            walls.append(CrossWall(ends[0][1], float(wall.thickness_m)))
        if room_type in ("parking", "terrace", "balcony"):
            open_rooms.setdefault(wall.room_id, []).extend(ends)
    areas = []
    for points in open_rooms.values():
        along, across = [point[0] for point in points], [point[1] for point in points]
        areas.append(OpenArea(min(across), max(across), max(along) - min(along)))
    return clear_section_station(preferred_m, limits_m, walls, areas)


async def _parking_areas(
    db: AsyncSession, project_id: uuid.UUID, source_spec_id: uuid.UUID,
) -> list[tuple[float, float, float, float]]:
    """Return each drawn parking room as (min x, min y, max x, max y) in metres."""
    rows = (await db.execute(
        select(Room.id, RoomBoundaryVertex.x_m, RoomBoundaryVertex.y_m).join(
            RoomBoundaryVertex, RoomBoundaryVertex.room_id == Room.id,
        ).where(
            Room.project_id == project_id, Room.room_type == "parking",
            RoomBoundaryVertex.source_spec_id == source_spec_id, RoomBoundaryVertex.design_run_id.is_(None),
        )
    )).all()
    points: dict[uuid.UUID, list[tuple[float, float]]] = {}
    for room_id, x, y in rows:
        points.setdefault(room_id, []).append((float(x), float(y)))
    return sorted((min(x for x, _ in room), min(y for _, y in room),
                   max(x for x, _ in room), max(y for _, y in room)) for room in points.values())


async def _ensure_section_lines(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
    stairs: Sequence[StairShaft] = (),
    *,
    show_parking: bool = False,
) -> None:
    extent = await _project_wall_extent(
        db, project.id, project_spec.id
    ) or _fallback_building_extent(project_spec.spec_json or {})
    min_x, min_y, max_x, max_y = extent
    width = max(max_x - min_x, 4.0)
    depth = max(max_y - min_y, 4.0)
    cut_x, cut_y = min_x + width / 2, min_y + depth / 2
    stair_cut: dict[str, str] = {}
    for stair in sorted(stairs, key=lambda item: (item.bottom_floor_number, str(item.id))):
        geometry = (stair.properties or {}).get("stair_geometry") or {}
        flights = geometry.get("flights") or []
        risers = flights[0].get("risers") if flights else None
        if not risers:
            continue
        # The foot of a vertical riser spans the clear width across its flight.
        a, b = risers[0]["vertices_mm"][:2]
        if a[1] == b[1] and a[0] != b[0]:
            cut_x = (a[0] + b[0]) / 2000
            stair_cut["B-B"] = str(stair.id)
        elif a[0] == b[0] and a[1] != b[1]:
            cut_y = (a[1] + b[1]) / 2000
            stair_cut["A-A"] = str(stair.id)
        if stair_cut:
            break
    # The stair decides its own cut. The other cut must not follow a wall lengthwise.
    middle = {"A-A": cut_y, "B-B": cut_x}
    if "A-A" not in stair_cut:
        cut_y = await _clear_section_cut(db, project.id, project_spec.id, preferred_m=cut_y,
                                         limits_m=(min_y, max_y), horizontal=True)
    if "B-B" not in stair_cut:
        cut_x = await _clear_section_cut(db, project.id, project_spec.id, preferred_m=cut_x,
                                         limits_m=(min_x, max_x), horizontal=False)
    moved = {name: station - middle[name] for name, station in (("A-A", cut_y), ("B-B", cut_x))
             if abs(station - middle[name]) > 1e-6}
    roofs = (await db.scalars(select(RoofPlane).where(
        RoofPlane.project_id == project.id,
        RoofPlane.source_spec_id == project_spec.id,
        RoofPlane.design_run_id.is_(None),
    ).order_by(RoofPlane.plane_label))).all()
    roof_outlines = []
    for roof in roofs:
        boundary = ((roof.properties or {}).get("solved_geometry") or {}).get("boundary_mm") or []
        if len(boundary) >= 3:
            outline = Polygon([(float(x)/1000., float(y)/1000.) for x, y, _ in boundary])
            if outline.is_valid and outline.area > 0.:
                roof_outlines.append((str(roof.id), outline))
    lines = [
        (
            "A-A",
            min_x,
            cut_y,
            max_x,
            cut_y,
            "looking_north",
        ),
        # South is on the left of this cut, so the reader faces west.
        ("B-B", cut_x, min_y, cut_x, max_y, "looking_west"),
    ]
    # A house whose two cuts both miss the parking bay gets one more, along the way a car enters.
    parking = await _parking_areas(db, project.id, project_spec.id) if show_parking else []
    if parking and not any(x0 < cut_x < x1 or y0 < cut_y < y1 for x0, y0, x1, y1 in parking):
        x0, _, x1, _ = parking[0]
        middle["C-C"] = (x0 + x1) / 2
        parking_x = await _clear_section_cut(db, project.id, project_spec.id, preferred_m=middle["C-C"],
                                             limits_m=(x0, x1), horizontal=False)
        if abs(parking_x - middle["C-C"]) > 1e-6:
            moved["C-C"] = parking_x - middle["C-C"]
        lines.append(("C-C", parking_x, min_y, parking_x, max_y, "looking_west"))
    elif show_parking:
        await db.execute(delete(SectionLineORM).where(
            SectionLineORM.project_id == project.id, SectionLineORM.section_id == "C-C",
            SectionLineORM.source == "ai", SectionLineORM.status == "preliminary",
            SectionLineORM.design_run_id.is_(None),
        ))
    for section_id, sx, sy, ex, ey, direction in lines:
        properties: dict[str, str | float | list[str]] = {
            "source_rule": "brief_materialization.wall_extent_section",
            "source_status": "preliminary",
        }
        if section_id in moved:
            properties["station_rule"] = SECTION_STATION_RULE
            properties["moved_from_middle_m"] = round(moved[section_id], 4)
        horizontal = sy == ey
        axis = 0 if horizontal else 1
        cut_roof_ids = []
        lo, hi = (sx, ex) if horizontal else (sy, ey)
        for roof_id, outline in roof_outlines:
            low, high = outline.bounds[axis], outline.bounds[axis+2]
            line = LineString(((low, sy), (high, sy)) if horizontal else ((sx, low), (sx, high)))
            overlap = outline.intersection(line)
            if overlap.length <= 1e-7:
                continue
            stations = get_coordinates(overlap)[:, axis]
            lo, hi = min(lo, float(stations.min())), max(hi, float(stations.max()))
            cut_roof_ids.append(roof_id)
        if cut_roof_ids:
            properties["cut_extent_roof_plane_ids"] = cut_roof_ids
            if horizontal:
                sx, ex = lo, hi
            else:
                sy, ey = lo, hi
        if section_id == "C-C":
            properties["source_rule"] = "brief_materialization.parking_section"
        if section_id in stair_cut:
            properties.update(source_rule="brief_materialization.stair_flight_section",
                              stair_shaft_id=stair_cut[section_id])
        existing = await db.execute(
            select(SectionLineORM).where(
                SectionLineORM.project_id == project.id,
                SectionLineORM.section_id == section_id,
            )
        )
        existing_line = existing.scalars().first()
        if existing_line is not None:
            if (
                existing_line.source == "ai"
                and existing_line.status == "preliminary"
                and existing_line.design_run_id is None
            ):
                existing_line.start_x_m = Decimal(str(round(sx, 4)))
                existing_line.start_y_m = Decimal(str(round(sy, 4)))
                existing_line.end_x_m = Decimal(str(round(ex, 4)))
                existing_line.end_y_m = Decimal(str(round(ey, 4)))
                existing_line.view_direction = direction
                existing_line.properties = properties
                existing_line.source_spec_id = project_spec.id
            continue
        db.add(
            SectionLineORM(
                project_id=project.id,
                section_id=section_id,
                start_x_m=Decimal(str(round(sx, 4))),
                start_y_m=Decimal(str(round(sy, 4))),
                end_x_m=Decimal(str(round(ex, 4))),
                end_y_m=Decimal(str(round(ey, 4))),
                view_direction=direction,
                properties=properties,
                source_spec_id=project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
        )


async def _read_roof_eave_wall_source(
    db: AsyncSession, project_spec: ProjectSpec, floor: Floor,
) -> tuple[float, dict[str, Any], list[WallSegment]] | None:
    if floor.source_spec_id != project_spec.id or floor.level_z_m is None or not floor.level_z_m.is_finite():
        return None
    walls = list((await db.scalars(select(WallSegment).where(
        WallSegment.project_id == floor.project_id,
        WallSegment.floor_id == floor.id,
        WallSegment.is_exterior.is_(True),
        WallSegment.design_run_id.is_(None),
    ))).all())
    if not walls or any(wall.source_spec_id != project_spec.id
                       or not wall.height_m.is_finite() or wall.height_m <= 0 for wall in walls):
        return None
    heights = {wall.height_m for wall in walls}
    if len(heights) != 1:
        return None
    height, = heights
    return float((floor.level_z_m+height)*1000), {
        "status": "derived_preliminary",
        "formula_id": _ROOF_EAVE_WALL_DATUM,
        "floor_id": str(floor.id),
        "wall_ids": sorted(str(wall.id) for wall in walls),
        "floor_level_m": float(floor.level_z_m),
        "wall_height_m": float(height),
        "scope": "architectural_datum_not_structural_bearing",
    }, walls


_ROOF_EAVE_WALL_DATUM = "ROOF-EAVE-SOURCE-EXTERIOR-WALL-TOP/1"
_ROOF_EAVE_WALL_CONTACT_DATUM = "ROOF-EAVE-FROM-EXTERIOR-WALL-CONTACT/1"


async def _raise_upper_walls(
    db: AsyncSession, floor: Floor, project_spec: ProjectSpec, *, solved: dict[str, Any], outline: Polygon,
    wall_top_mm: float, ceiling_mm: float,
) -> dict[str, Any] | None:
    """Set one wall head for the whole upper floor, independent of which room stands where."""
    underside = minimum_roof_elevation_mm(solved, outline)
    walls = list((await db.scalars(select(WallSegment).where(
        WallSegment.floor_id == floor.id, WallSegment.design_run_id.is_(None)))).all())
    if underside is None or not walls or any(
            wall.source != "ai" or wall.status != "preliminary" or wall.source_spec_id != project_spec.id
            for wall in walls):
        return None
    from app.services.hip_preliminary import raised_wall_height_mm

    height, basis = raised_wall_height_mm(
        floor_z_mm=float(floor.level_z_m or 0) * 1000, ceiling_mm=ceiling_mm, wall_top_mm=wall_top_mm,
        roof_underside_mm=underside, wall_height_mm=float(_preliminary_wall_height_m(project_spec.spec_json)) * 1000,
    )
    head = Decimal(str(round(height / 1000, 3)))
    for wall in walls:
        wall.height_m = head
    edges = (await db.scalars(select(Opening).where(
        Opening.floor_id == floor.id, Opening.design_run_id.is_(None),
        Opening.opening_subtype.in_(("terrace_open_side", "stair_passage")),
        Opening.wall_segment_id.in_([wall.id for wall in walls]),
        Opening.source_spec_id == project_spec.id, Opening.source == "ai", Opening.status == "preliminary",
    ))).all()
    for edge in edges:
        # Both openings end at their host wall head. Preserve the landing, width and terrace sill.
        if edge.opening_subtype == "stair_passage":
            stair = (edge.properties or {}).get("stair_access") or {}
            if stair.get("height_basis") != "full_source_host_wall":
                continue
        edge.height_m = head - Decimal(str(edge.sill_height_m))
    await db.flush()
    return basis


class _RoofSolver(Protocol):
    """Keyword arguments shared by the primary and attached roof solvers."""

    def __call__(
        self,
        *,
        footprint_mm: Sequence[tuple[float, float]],
        roof_type: str,
        slope_deg: float,
        eave_elevation_mm: float,
        overhang_mm: float,
        slope_direction_deg: float,
    ) -> dict[str, Any]: ...


async def _ensure_roof_plane(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor_count: int,
    source_mapping_run_id: uuid.UUID | None,
    *,
    top_floor: Floor | None = None,
) -> None:
    existing_plane = await db.execute(
        select(RoofPlane).where(
            RoofPlane.project_id == project.id,
            RoofPlane.plane_label == "R1",
        )
    )
    roof_plane = existing_plane.scalars().first()
    if roof_plane is not None and not (
        roof_plane.source == "ai" and roof_plane.status == "preliminary"
        and roof_plane.design_run_id is None
    ):
        return
    if roof_plane is not None and any(key in (roof_plane.properties or {}) for key in (
        "structure_layout", "structure_bearings", "drainage_layout", "drainage_hydraulics",
        "member_calculations", "member_calculation_report",
        "frame_analysis", "frame_analysis_report",
    )):
        # Geometry-bound declarations cannot be rebased by the draft solver.
        if roof_plane.source_spec_id != project_spec.id:
            raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: rebind declared roof sources to the revised spec")
        return
    existing_vertex_rows: list[RoofPlaneBoundaryVertex] = []
    if roof_plane is not None:
        existing_vertices = await db.execute(
            select(RoofPlaneBoundaryVertex)
            .where(RoofPlaneBoundaryVertex.roof_plane_id == roof_plane.id)
            .order_by(RoofPlaneBoundaryVertex.vertex_order)
        )
        existing_vertex_rows = list(existing_vertices.scalars().all())
    # Protect the aggregate before rebasing either its plane or boundary.
    if existing_vertex_rows:
        by_order = {vertex.vertex_order: vertex for vertex in existing_vertex_rows}
        if set(by_order) != set(range(1,len(existing_vertex_rows)+1)) or any(
            vertex.source != "ai" or vertex.status != "preliminary"
            for vertex in existing_vertex_rows
        ):
            return

    spec_json = project_spec.spec_json or {}
    provenance: dict[str, Any] = {}

    from app.services.runtime_spec import SYSTEM_DEFAULTS, roof_spec_input

    def roof_input(name: str, default: Any, *aliases: str) -> Any:
        path, leaf = roof_spec_input(spec_json, name, *aliases)
        explicit = leaf is not None
        source = leaf["source"] if leaf else "profile"
        status = "profile_default" if not explicit or source in ("default", "system_default", "assumption", "profile") else (
            "explicit_design_input" if source in ("user", "engineer") else "derived_preliminary"
        )
        provenance[name] = {
            "status": status,
            "field_path": ".".join(path), "source": source,
            "profile_id": None if explicit else "SCAFFOLD-ROOF-PRELIM-INPUT/1",
        }
        return leaf["value"] if leaf else default

    roof_type = str(roof_input("type", SYSTEM_DEFAULTS["roof_type"][0], "roof_type"))
    material = str(roof_input("material", "metal_sheet", "roof_material"))
    slope = roof_input("slope", 25.0, "roof_slope")
    parapet_raw = _extract_scalar(spec_json, "roof", "parapet", default=False)
    roof_style_raw = str(_extract_scalar(spec_json, "roof", "roof_style", default="") or "").lower()
    is_parapet_roof = bool(parapet_raw is True) or roof_style_raw in {
        "modern_parapet",
        "parapet",
        "hidden_roof",
    }
    overhang = roof_input("overhang_m", 0.0 if is_parapet_roof else 0.5)
    direction = roof_input("slope_direction_deg", 90.0)
    footprint = roof_input("footprint_mm", None)
    from app.services.hip_preliminary import raises_upper_walls

    pilot = requested_pilot(spec_json)
    muji = pilot is not None and pilot.archetype_id == MUJI
    hip_fixed = pilot is not None and pilot.archetype_id == HIP and pilot.frame_study == FIXED_FRAME
    if pilot:
        from app.services.archetype_catalog import find_reference_entry

        entry = find_reference_entry(pilot.archetype_id, pilot.catalog_version)
        if entry is None:
            raise reject("Unsupported or changed pilot reference.")
        cfg = entry["inferred_engineering_defaults"]
        expected_type = "gable" if muji else "hip"
        if (footprint is not None or (provenance["type"]["status"] == "explicit_design_input"
                and roof_type not in (expected_type, expected_type + "_roof"))
                or (muji and float(direction)%180 != 90) or is_parapet_roof):
            raise reject("Reconcile the roof footprint and type with the selected pilot.")
        roof_type = expected_type + "_roof"
        if provenance["slope"]["status"] == "profile_default":
            slope = 26.0 if muji else cfg["roof_pitch_deg"]
        if provenance["overhang_m"]["status"] == "profile_default":
            overhang = 0.6 if muji else cfg["eaves_m"]
        for key in ("type", "slope", "overhang_m"):
            if provenance[key]["status"] == "profile_default":
                provenance[key]["profile_id"] = pilot.archetype_id
    fascia_drop = roof_input("fascia_drop_mm", EDGE_TRIM_DEFAULT_DROP_MM)
    if provenance["fascia_drop_mm"]["status"] == "profile_default":
        provenance["fascia_drop_mm"]["profile_id"] = EDGE_TRIM_PROFILE_ID
    f2f = _extract_scalar(spec_json, "engineering", "floor_to_floor_m", default=3.0)
    provenance["eave_elevation_mm"] = {
        "status": "derived_preliminary", "formula_id": "ROOF-EAVE-FLOOR-COUNT-TIMES-STOREY-HEIGHT/1",
        "input_paths": ["program.floor_count", "engineering.floor_to_floor_m"],
        "floor_count": floor_count, "floor_to_floor_m": f2f,
        "storey_height_basis": "persisted_spec" if _field_exists(spec_json, ["engineering", "floor_to_floor_m"]) else "SCAFFOLD-ROOF-PRELIM-INPUT/1",
    }
    try:
        if isinstance(f2f, bool) or not math.isfinite(float(f2f)) or float(f2f) <= 0 or floor_count < 1:
            raise ValueError("invalid floor elevations")
        eave_mm = float(floor_count) * float(f2f) * 1000.0
        if isinstance(overhang, bool):
            raise ValueError("invalid overhang")
        overhang_mm = float(overhang) * 1000.0
    except (ValueError, TypeError) as exc:
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: invalid roof elevation or overhang") from exc
    datum_gaps: list[str] = []
    owner_id: uuid.UUID | None = None
    anchor_walls: list[WallSegment] = []
    existing_formula = ((roof_plane.properties or {}).get("input_provenance", {}).get(
        "eave_elevation_mm", {}).get("formula_id") if roof_plane is not None else None)
    if top_floor is not None and top_floor.project_id == project.id and top_floor.floor_number == floor_count:
        if (roof_plane is not None and existing_formula not in (_ROOF_EAVE_WALL_DATUM, _ROOF_EAVE_WALL_CONTACT_DATUM)
                and roof_plane.floor_id not in (None, top_floor.id)):
            return
        wall_source = await _read_roof_eave_wall_source(db, project_spec, top_floor)
        if wall_source is not None:
            eave_mm, provenance["eave_elevation_mm"], anchor_walls = wall_source
            owner_id = top_floor.id
    if owner_id is None:
        datum_gaps.append("ROOF_EAVE_HOST_DATUM_NEEDS_ENGINEER_INPUT")
        if (roof_plane is not None and top_floor is not None and roof_plane.floor_id is not None
                and existing_formula not in (_ROOF_EAVE_WALL_DATUM, _ROOF_EAVE_WALL_CONTACT_DATUM)):
            return

    footprint_gaps: list[str] = []
    attached_carport_box: tuple[float, float, float, float] | None = None
    if footprint is None:
        extent: tuple[float, float, float, float] | None
        full_extent = await _project_wall_extent(db, project.id, project_spec.id)
        top_extent = (
            await _project_wall_extent(db, project.id, project_spec.id, floor_id=top_floor.id)
            if top_floor is not None and floor_count >= 2
            else None
        )
        if muji and top_floor is not None:
            top_extent = await _project_wall_extent(db, project.id, project_spec.id,
                floor_id=top_floor.id, interior_only=True)
        # If Floor 1 has an attached open-side carport projecting beyond Floor 2's walls,
        # keep main roof R1 over top_floor and add a dedicated Floor-1 mono-pitch R2-CARPORT.
        if (
            full_extent is not None
            and top_extent is not None
            and any(abs(full_extent[i] - top_extent[i]) > 0.25 for i in range(4))
        ):
            f1_rooms = (
                await db.execute(
                    select(Room)
                    .join(Floor, Floor.id == Room.floor_id)
                    .where(Room.project_id == project.id, Floor.floor_number == 1, Room.room_type == "parking")
                )
            ).scalars().all()
            if f1_rooms:
                p_verts = (
                    await db.execute(
                        select(RoomBoundaryVertex).where(
                            RoomBoundaryVertex.room_id == f1_rooms[0].id,
                            RoomBoundaryVertex.design_run_id.is_(None),
                        )
                    )
                ).scalars().all()
                if len(p_verts) >= 3:
                    pxs = [float(v.x_m) for v in p_verts]
                    pys = [float(v.y_m) for v in p_verts]
                    p_box = (min(pxs), min(pys), max(pxs), max(pys))
                    # Verify parking extends outside top_extent
                    if (
                        p_box[0] < top_extent[0] - 0.25
                        or p_box[2] > top_extent[2] + 0.25
                        or p_box[1] < top_extent[1] - 0.25
                        or p_box[3] > top_extent[3] + 0.25
                    ):
                        attached_carport_box = p_box
                        extent = top_extent
                    else:
                        extent = full_extent
                else:
                    extent = full_extent
            else:
                extent = full_extent
        else:
            extent = full_extent
        extent_source = "wall_envelope" if extent is not None else "site_profile_envelope"
        min_x, min_y, max_x, max_y = extent or _fallback_building_extent(spec_json)
        footprint = [(min_x*1000, min_y*1000), (max_x*1000, min_y*1000),
                     (max_x*1000, max_y*1000), (min_x*1000, max_y*1000)]
        hip_enclosed_l_poly = False
        enclosed_room_ids: set[uuid.UUID] = set()
        if hip_fixed and top_floor is not None:
            enclosed_rooms = (
                await db.execute(
                    select(Room).where(
                        Room.project_id == project.id,
                        Room.floor_id == top_floor.id,
                        Room.room_type.not_in(("parking", "terrace", "balcony")),
                    )
                )
            ).scalars().all()
            enclosed_room_ids = {r.id for r in enclosed_rooms}
            enclosed_polys: list[Polygon] = []
            if enclosed_rooms:
                enc_ids = [r.id for r in enclosed_rooms]
                enc_verts = (
                    await db.execute(
                        select(RoomBoundaryVertex)
                        .where(
                            RoomBoundaryVertex.room_id.in_(enc_ids),
                            RoomBoundaryVertex.design_run_id.is_(None),
                        )
                        .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
                    )
                ).scalars().all()
                verts_by_room: dict[uuid.UUID, list[tuple[float, float]]] = {}
                for enc_v in enc_verts:
                    verts_by_room.setdefault(enc_v.room_id, []).append(
                        (float(enc_v.x_m), float(enc_v.y_m))
                    )
                for pts in verts_by_room.values():
                    if len(pts) >= 3:
                        p = Polygon(pts)
                        if p.is_valid and p.area > 1e-4:
                            enclosed_polys.append(p)
            top_stairs = (
                await db.execute(
                    select(StairShaft).where(
                        StairShaft.project_id == project.id,
                        StairShaft.design_run_id.is_(None),
                    )
                )
            ).scalars().all()
            for st in top_stairs:
                if int(st.bottom_floor_number) <= int(top_floor.floor_number) <= int(st.top_floor_number):
                    sx, sy = float(st.x_m), float(st.y_m)
                    enclosed_polys.append(box(sx, sy, sx + float(st.width_m), sy + float(st.length_m)))
            if enclosed_polys:
                merged_enc = union_all(enclosed_polys).buffer(0)
                if isinstance(merged_enc, Polygon) and merged_enc.is_valid and not merged_enc.interiors:
                    raw_coords = list(merged_enc.exterior.coords)[:-1]
                    simplified: list[tuple[float, float]] = []
                    n_rc = len(raw_coords)
                    for idx_c in range(n_rc):
                        pa, pb, pc = raw_coords[(idx_c - 1) % n_rc], raw_coords[idx_c], raw_coords[(idx_c + 1) % n_rc]
                        if abs((pb[0] - pa[0]) * (pc[1] - pb[1]) - (pb[1] - pa[1]) * (pc[0] - pb[0])) > 1e-6:
                            simplified.append((round(float(pb[0]) * 1000.0, 3), round(float(pb[1]) * 1000.0, 3)))
                    if len(simplified) == 6:
                        footprint = simplified
                        hip_enclosed_l_poly = True
        footprint_gaps = ["ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT"]
        provenance["footprint_mm"] = {"status": "derived_preliminary", "basis": extent_source,
                                     "source_spec_id": str(project_spec.id),
                                     **({"enclosed_top_floor": True} if hip_enclosed_l_poly else {})}
    else:
        hip_enclosed_l_poly = False
        enclosed_room_ids = set()
    from functools import partial

    solver: _RoofSolver
    if muji:
        if extent is None or attached_carport_box is None or not anchor_walls:
            raise reject("Cannot tie the carport roof to an exterior gable face.")
        right_bay = attached_carport_box[2] > extent[2]
        attachment_x = extent[2] if right_bay else extent[0]
        host_thicknesses = [float(w.thickness_m) for w in anchor_walls
            if abs(float(w.start_x_m)-attachment_x)<1e-7 and abs(float(w.end_x_m)-attachment_x)<1e-7]
        if not host_thicknesses:
            raise reject("No attachment wall at the carport.")
        verge = attachment_x + (1 if right_bay else -1)*max(host_thicknesses)/2
        solver = partial(solve_rectangular_roof, gable_ridge_axis="X", attached_verge_x_mm=verge*1000)
    elif hip_enclosed_l_poly:
        solver = solve_declared_hip_roof
    else:
        solver = solve_rectangular_roof
    if provenance["footprint_mm"]["status"] == "explicit_design_input":
        if roof_type in {"mono_pitch","mono_pitch_roof"}:
            solver = solve_declared_mono_roof
        elif roof_type in {"gable","gable_roof"}:
            solver = solve_declared_gable_roof
        elif roof_type in {"hip", "hip_roof"}:
            solver = solve_declared_hip_roof
    solved = solver(
        footprint_mm=footprint, roof_type=roof_type, slope_deg=slope,
        eave_elevation_mm=eave_mm, overhang_mm=overhang_mm, slope_direction_deg=direction,
    )
    setback_gaps: list[str] = []
    lot_w_m, lot_d_m, _lot_st = _derive_lot_dimensions(spec_json)
    if lot_w_m is not None and lot_d_m is not None and lot_w_m > 0 and lot_d_m > 0:
        from app.services.calculators.roof_geometry import check_roof_overhang_setback

        ov_check = check_roof_overhang_setback(solved, (0.0, 0.0, float(lot_w_m), float(lot_d_m)))
        if not ov_check["passed"]:
            if provenance["overhang_m"]["status"] == "profile_default":
                # Auto-clamp preliminary default overhang so eave never trespasses parcel line (P-13)
                clamped_mm = max(0.0, round(overhang_mm - ov_check["encroachment_mm"] - 10.0, 1))
                if clamped_mm < overhang_mm:
                    overhang_mm = clamped_mm
                    solved = solver(
                        footprint_mm=footprint, roof_type=roof_type, slope_deg=slope,
                        eave_elevation_mm=eave_mm, overhang_mm=overhang_mm, slope_direction_deg=direction,
                    )
                    ov_check = check_roof_overhang_setback(solved, (0.0, 0.0, float(lot_w_m), float(lot_d_m)))
            setback_gaps = list(ov_check["gaps"])
    if anchor_walls and provenance["footprint_mm"].get("basis") == "wall_envelope" and not is_parapet_roof:
        contact_walls = (
            [
                wall for wall in anchor_walls
                if wall.room_id in enclosed_room_ids
                or wall.wall_type_code == "stairwell_exterior_enclosure"
            ]
            if hip_enclosed_l_poly and enclosed_room_ids
            else anchor_walls
        ) or anchor_walls
        wall_faces = union_all([
            LineString([(float(wall.start_x_m) * 1000., float(wall.start_y_m) * 1000.),
                        (float(wall.end_x_m) * 1000., float(wall.end_y_m) * 1000.)])
            .buffer(float(wall.thickness_m) * 500., cap_style="flat")
            for wall in contact_walls
        ])
        wall_top_mm = eave_mm
        low_point_mm = minimum_roof_elevation_mm(solved, wall_faces)
        if low_point_mm is not None:
            rise_to_wall_mm = max(0., low_point_mm - wall_top_mm)
            if rise_to_wall_mm > 1e-7:
                eave_mm = wall_top_mm - rise_to_wall_mm
                solved = solver(
                    footprint_mm=footprint, roof_type=roof_type, slope_deg=slope,
                    eave_elevation_mm=eave_mm, overhang_mm=overhang_mm, slope_direction_deg=direction,
                )
            provenance["eave_elevation_mm"].update({
                "formula_id": _ROOF_EAVE_WALL_CONTACT_DATUM,
                "wall_top_mm": wall_top_mm,
                "roof_rise_from_eave_to_wall_mm": rise_to_wall_mm,
            })
        else:
            datum_gaps.append("ROOF_EAVE_HOST_DATUM_NEEDS_ENGINEER_INPUT")
        if hip_enclosed_l_poly and top_floor is not None and low_point_mm is not None and raises_upper_walls(spec_json):
            from app.services.hip_preliminary import main_ceiling_mm

            raised = await _raise_upper_walls(
                db, top_floor, project_spec, solved=solved, outline=Polygon(footprint), wall_top_mm=wall_top_mm,
                ceiling_mm=main_ceiling_mm(spec_json, {r.room_type for r in enclosed_rooms}),
            )
            if raised is not None:
                moved = float(top_floor.level_z_m or 0) * 1000 + raised["wall_height_mm"] - wall_top_mm
                wall_top_mm += moved
                if abs(moved) > 1e-7:
                    eave_mm += moved
                    solved = solver(
                        footprint_mm=footprint, roof_type=roof_type, slope_deg=slope,
                        eave_elevation_mm=eave_mm, overhang_mm=overhang_mm, slope_direction_deg=direction,
                    )
                provenance["eave_elevation_mm"].update({
                    "wall_top_mm": wall_top_mm, "wall_height_m": raised["wall_height_mm"] / 1000,
                    "ceiling_lift": raised,
                })
    edge_trim = build_roof_edge_trim(
        solved, fascia_drop_mm=fascia_drop,
        source_status=provenance["fascia_drop_mm"]["status"],
    )
    # Validate rounded summaries before mutating the aggregate or flushing it.
    slope_summary = Decimal(str(round(solved["inputs"]["slope_deg"], 2)))
    overhang_summary = Decimal(str(round(overhang_mm / 1000, 3)))
    eave_summary = Decimal(str(round(solved["eave_elevation_mm"] / 1000, 3)))
    ridge_summary = Decimal(str(round(solved["ridge_elevation_mm"] / 1000, 3)))
    boundary_summary = [
        tuple(Decimal(str(round(value / 1000, 4))) for value in point)
        for point in solved["boundary_mm"]
    ]
    if (
        not Decimal("0") < slope_summary < Decimal("90")
        or abs(overhang_summary) >= Decimal("10")
        or any(abs(value) >= Decimal("1000") for value in (eave_summary, ridge_summary))
        or any(abs(value) >= Decimal("1000000") for point in boundary_summary for value in point)
    ):
        raise RoofGeometryInputError("NEEDS_ENGINEER_INPUT: roof input exceeds persisted numeric range")
    properties = dict(roof_plane.properties or {}) if roof_plane is not None else {}
    if properties.get("source_rule") == "brief_materialization.roof_from_building_extent":
        properties.pop("downspout_positions", None)
        properties.pop("drainage_type", None)
    properties.update({
        "solved_geometry": solved,
        "edge_trim": edge_trim,
        "source_rule": {
            DECLARED_GABLE_SOLVER_ID: "brief_materialization.declared_gable_roof/1",
            DECLARED_HIP_SOLVER_ID: "brief_materialization.declared_hip_roof/1",
            DECLARED_MONO_SOLVER_ID: "brief_materialization.declared_mono_roof/1",
        }.get(solved["solver_id"],"brief_materialization.rectangular_roof/1"),
        "source_ref": {"spec_id": str(project_spec.id), "mapping_run_id": str(source_mapping_run_id) if source_mapping_run_id else None},
        "input_provenance": provenance,
        "gaps": sorted(set(solved["gaps"] + footprint_gaps + datum_gaps + edge_trim["gaps"] + setback_gaps)),
        "storage_rounding": {"slope_deg": 2, "roof_level_m": 3, "boundary_m": 4},
        **({"parapet": True, "roof_style": "modern_parapet"} if is_parapet_roof else {}),
    })
    if roof_plane is None:
        roof_plane = RoofPlane(
            project_id=project.id, floor_id=None, plane_label="R1", design_run_id=None,
            status="preliminary", source="ai",
        )
        db.add(roof_plane)
    roof_plane.roof_type_code = roof_type
    roof_plane.slope_deg = slope_summary
    roof_plane.slope_direction_deg = Decimal(str(round(solved["inputs"]["slope_direction_deg"], 1)))
    roof_plane.eave_elevation_m = eave_summary
    roof_plane.ridge_elevation_m = ridge_summary
    roof_plane.overhang_m = overhang_summary
    roof_plane.material = material
    if top_floor is not None:
        roof_plane.floor_id = owner_id
    roof_plane.properties = properties
    roof_plane.source_spec_id = project_spec.id
    await db.flush()
    for order, point in enumerate(boundary_summary, 1):
        if existing_vertex_rows and order in by_order:
            vertex = by_order[order]
        else:
            vertex = RoofPlaneBoundaryVertex(
                roof_plane_id=roof_plane.id, project_id=project.id, vertex_order=order,
                status="preliminary", source="ai",
            )
            db.add(vertex)
        vertex.x_m, vertex.y_m, vertex.z_m = point
    for vertex in existing_vertex_rows:
        if vertex.vertex_order > len(boundary_summary):
            await db.delete(vertex)

    # Dedicated Floor-1 carport mono-pitch roof plane (R2-CARPORT) when Floor 1 has an attached
    # open-side carport extending beyond Floor 2's wall envelope (BQ-1 wide-lot rule).
    existing_carport_roof = (
        await db.execute(
            select(RoofPlane).where(
                RoofPlane.project_id == project.id,
                RoofPlane.plane_label == "R2-CARPORT",
                RoofPlane.design_run_id.is_(None),
            )
        )
    ).scalars().first()
    if attached_carport_box is not None:
        if existing_carport_roof is None or (
            existing_carport_roof.source == "ai" and existing_carport_roof.status == "preliminary"
        ):
            cp_min_x, cp_min_y, cp_max_x, cp_max_y = attached_carport_box
            cp_fp = [
                (cp_min_x * 1000.0, cp_min_y * 1000.0),
                (cp_max_x * 1000.0, cp_min_y * 1000.0),
                (cp_max_x * 1000.0, cp_max_y * 1000.0),
                (cp_min_x * 1000.0, cp_max_y * 1000.0),
            ]
            f1_floor = (
                await db.execute(
                    select(Floor).where(Floor.project_id == project.id, Floor.floor_number == 1)
                )
            ).scalars().first()
            cp_eave_mm = float(f2f) * 1000.0
            on_right = extent is not None and cp_max_x > extent[2]
            wall_axis = (extent[2] if on_right else extent[0]) if extent is not None else None
            attached_walls = [wall for wall in anchor_walls if wall_axis is not None
                              and abs(float(wall.start_x_m) - wall_axis) < 1e-7
                              and abs(float(wall.end_x_m) - wall_axis) < 1e-7]
            cp_solve: _RoofSolver = solve_rectangular_roof
            muji_fixed = muji and pilot is not None and pilot.frame_study == FIXED_FRAME
            cp_free_ov_m = 0.10 if muji_fixed else 0.30
            cp_slope_deg = 2.0 if muji_fixed else 5.0
            cp_roof_fp, cp_overhang = cp_fp, cp_free_ov_m * 1000.0
            cp_host: dict[str, Any] = {}
            if attached_walls and wall_axis is not None:
                # At the attachment the canopy ends at the outside face of the
                # upper facade. Keep the normal eave (or flush column-aligned portal
                # edge for MUJI fixed-frame) on its three free edges.
                clearance_m = max(float(wall.thickness_m) for wall in attached_walls) / 2.
                face_x = wall_axis + clearance_m if on_right else wall_axis - clearance_m
                low_x = face_x if on_right else cp_min_x - cp_free_ov_m
                high_x = cp_max_x + cp_free_ov_m if on_right else face_x
                roof_y0, roof_y1 = cp_min_y - cp_free_ov_m, cp_max_y + cp_free_ov_m
                cp_roof_fp = [(x*1000., y*1000.) for x, y in (
                    (low_x, roof_y0), (high_x, roof_y0), (high_x, roof_y1), (low_x, roof_y1),
                )]
                cp_solve = solve_declared_mono_roof
                cp_overhang = 0.
                cp_host = {"source_wall_ids": sorted(str(wall.id) for wall in attached_walls),
                           "exterior_face_x_mm": face_x*1000.,
                           "free_edge_overhang_mm": cp_free_ov_m * 1000.0,
                           "parking_outline_mm": cp_fp}
            if muji:
                if not cp_host or f1_floor is None or f1_floor.level_z_m is None:
                    raise reject("The secondary roof needs a host wall and floor datum.")
                if muji_fixed:
                    # Align low-slope carport canopy eave flush with solved R1 main gable eave
                    # (3443.9 mm): matches v2 cover soffit alignment, keeps portal slim (~0.37 m),
                    # and clears PARK-01 2.80 m ceiling (ARCH-SOFFIT-V3) + 4 mm board + 100 mm plenum (3404 mm).
                    cp_eave_mm = float(solved["eave_elevation_mm"])
                    cp_host["basis"] = "preliminary_carport_r1_eave_aligned"
                else:
                    # Keep the existing secondary pitch. Set the low edge by the
                    # outer wall contact, rather than a nominal floor-to-floor level.
                    cp_eave_mm = (
                        float(anchor_walls[0].height_m) * 1000.0
                        + float(f1_floor.level_z_m) * 1000.0
                        - (300.0 - clearance_m * 1000.0) * math.tan(math.radians(5.0))
                    )
                    cp_host["basis"] = "preliminary_carport_wall_contact"
            cp_solved = cp_solve(
                footprint_mm=cp_roof_fp,
                roof_type="mono_pitch_roof",
                slope_deg=cp_slope_deg,
                eave_elevation_mm=cp_eave_mm,
                overhang_mm=cp_overhang,
                slope_direction_deg=0.0 if on_right else 180.0,
            )
            cp_trim = build_roof_edge_trim(
                cp_solved, fascia_drop_mm=fascia_drop, source_status="profile_default"
            )
            cp_boundary = [
                tuple(Decimal(str(round(v / 1000.0, 4))) for v in pt)
                for pt in cp_solved["boundary_mm"]
            ]
            if existing_carport_roof is None:
                existing_carport_roof = RoofPlane(
                    project_id=project.id,
                    floor_id=f1_floor.id if f1_floor is not None else None,
                    plane_label="R2-CARPORT",
                    design_run_id=None,
                    status="preliminary",
                    source="ai",
                )
                db.add(existing_carport_roof)
            existing_carport_roof.roof_type_code = "mono_pitch_roof"
            existing_carport_roof.slope_deg = Decimal(f"{cp_slope_deg:.2f}")
            existing_carport_roof.slope_direction_deg = Decimal(
                str(round(cp_solved["inputs"]["slope_direction_deg"], 1))
            )
            existing_carport_roof.eave_elevation_m = Decimal(
                str(round(cp_solved["eave_elevation_mm"] / 1000.0, 3))
            )
            existing_carport_roof.ridge_elevation_m = Decimal(
                str(round(cp_solved["ridge_elevation_mm"] / 1000.0, 3))
            )
            existing_carport_roof.overhang_m = Decimal(str(cp_overhang / 1000.))
            existing_carport_roof.material = material
            existing_carport_roof.floor_id = f1_floor.id if f1_floor is not None else None
            existing_carport_roof.source_spec_id = project_spec.id
            existing_carport_roof.properties = {
                "solved_geometry": cp_solved,
                "edge_trim": cp_trim,
                "source_rule": "brief_materialization.carport_attached_roof/1",
                "open_sided_canopy": True,
                **({"attachment_geometry": cp_host} if cp_host else {}),
                "source_ref": {
                    "spec_id": str(project_spec.id),
                    "mapping_run_id": str(source_mapping_run_id) if source_mapping_run_id else None,
                },
                "gaps": sorted(set(cp_solved["gaps"] + cp_trim["gaps"])),
                "storage_rounding": {"slope_deg": 2, "roof_level_m": 3, "boundary_m": 4},
            }
            await db.flush()
            old_cp_verts = (
                await db.execute(
                    select(RoofPlaneBoundaryVertex)
                    .where(RoofPlaneBoundaryVertex.roof_plane_id == existing_carport_roof.id)
                    .order_by(RoofPlaneBoundaryVertex.vertex_order)
                )
            ).scalars().all()
            cp_by_order = {v.vertex_order: v for v in old_cp_verts}
            for order, pt in enumerate(cp_boundary, 1):
                v = cp_by_order.get(order)
                if v is None:
                    v = RoofPlaneBoundaryVertex(
                        roof_plane_id=existing_carport_roof.id,
                        project_id=project.id,
                        vertex_order=order,
                        status="preliminary",
                        source="ai",
                    )
                    db.add(v)
                v.x_m, v.y_m, v.z_m = pt
            for v in old_cp_verts:
                if v.vertex_order > len(cp_boundary):
                    await db.delete(v)
    elif (
        existing_carport_roof is not None
        and existing_carport_roof.source == "ai"
        and existing_carport_roof.status == "preliminary"
    ):
        await db.delete(existing_carport_roof)


async def _ensure_foundation_sources(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None,
    pilot_grid: FramingGrid | None = None,
) -> None:
    """Create preliminary C4 source rows from the same runtime extent.

    This is still preliminary source data, not construction-grade signoff.
    It prevents C4 from passing on labels alone by giving the generator real
    structural grid, column, and footing rows to consume.
    """
    floor_result = await db.execute(
        select(Floor).where(Floor.project_id == project.id).order_by(Floor.floor_number)
    )
    first_floor = floor_result.scalars().first()
    if first_floor is None:
        return

    extent = await _project_wall_extent(
        db, project.id, project_spec.id
    ) or _fallback_building_extent(project_spec.spec_json or {})
    min_x, min_y, max_x, max_y = extent
    grid_specs = [
        ("A", "X", min_x),
        ("B", "X", max_x),
        ("1", "Y", min_y),
        ("2", "Y", max_y),
    ]

    if pilot_grid is not None:
        # Grid tags follow the template so the same support and footing keep
        # their UUIDs when mirrored. World axes and road direction stay fixed.
        pilot_x = tuple(pilot_grid.x_axes)
        if project_spec.spec_json["brief_configuration"]["pilot_layout"].get("mirror_x", False):
            pilot_x = pilot_x[::-1]
        grid_specs = [(chr(65+i), "X", x) for i,x in enumerate(pilot_x)]
        grid_specs.extend((str(i+1), "Y", y) for i,y in enumerate(pilot_grid.y_axes))
    grid_by_key: dict[tuple[str, str], StructuralGrid] = {}
    existing_grid_result = await db.execute(
        select(StructuralGrid).where(StructuralGrid.project_id == project.id)
    )
    for grid in existing_grid_result.scalars().all():
        if pilot_grid is not None and grid.design_run_id is not None:
            continue
        grid_by_key[(grid.axis_label, grid.axis_direction)] = grid

    for label, direction, position in grid_specs:
        key = (label, direction)
        existing_grid = grid_by_key.get(key)
        if existing_grid is not None:
            if (
                existing_grid.source == "ai"
                and existing_grid.status == "preliminary"
                and existing_grid.design_run_id is None
            ):
                existing_grid.position_m = Decimal(str(round(position, 4)))
                existing_grid.properties = {
                    "source_rule": "brief_materialization.foundation_grid_from_extent",
                }
                existing_grid.source_spec_id = project_spec.id
            continue
        grid = StructuralGrid(
            project_id=project.id,
            axis_label=label,
            axis_direction=direction,
            position_m=Decimal(str(round(position, 4))),
            properties={
                "source_rule": "brief_materialization.foundation_grid_from_extent",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        )
        db.add(grid)
        await db.flush()
        grid_by_key[key] = grid

    existing_column_result = await db.execute(
        select(StructuralColumn).where(
            StructuralColumn.project_id == project.id,
            StructuralColumn.floor_id == first_floor.id,
        )
    )
    columns = list(existing_column_result.scalars().all())
    column_specs = [
        ("C-A1", min_x, min_y, ("A", "X"), ("1", "Y")),
        ("C-A2", min_x, max_y, ("A", "X"), ("2", "Y")),
        ("C-B1", max_x, min_y, ("B", "X"), ("1", "Y")),
        ("C-B2", max_x, max_y, ("B", "X"), ("2", "Y")),
    ]
    section = Decimal("0.200")
    if pilot_grid is not None:
        from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile

        policy = resolve_civil_v2_profile(project_spec.spec_json)["framing_policy"]
        section = Decimal(str(policy["default_column_section_m"]))
        column_specs = [
            (f"C-{chr(65+i)}{j+1}", x, y, (chr(65+i),"X"), (str(j+1),"Y"))
            for i,x in enumerate(pilot_x) for j,y in enumerate(pilot_grid.y_axes)
            if pilot_grid.supports(x,y,1)
        ]
        columns = [row for row in columns if row.design_run_id is None]
        labels = {label for label, *_ in column_specs}
        if (len({row.column_label for row in columns}) != len(columns)
                or any(row.column_label not in labels or row.source != "ai" or row.status != "preliminary"
                       for row in columns)):
            raise reject("Reconcile existing column sources before replacing the structural grid.")
    columns_by_label = {column.column_label: column for column in columns}
    for label, x_m, y_m, grid_x_key, grid_y_key in column_specs:
        existing_column = columns_by_label.get(label)
        if existing_column is not None:
            if (
                existing_column.source == "ai"
                and existing_column.status == "preliminary"
                and existing_column.design_run_id is None
            ):
                grid_x = grid_by_key.get(grid_x_key)
                grid_y = grid_by_key.get(grid_y_key)
                existing_column.grid_x_id = grid_x.id if grid_x is not None else None
                existing_column.grid_y_id = grid_y.id if grid_y is not None else None
                existing_column.x_m = Decimal(str(round(x_m, 4)))
                existing_column.y_m = Decimal(str(round(y_m, 4)))
                existing_column.source_spec_id = project_spec.id
                if pilot_grid is not None:
                    existing_column.section_width_m = existing_column.section_depth_m = section
            continue

        grid_x = grid_by_key.get(grid_x_key)
        grid_y = grid_by_key.get(grid_y_key)
        column = StructuralColumn(
            project_id=project.id,
            floor_id=first_floor.id,
            grid_x_id=grid_x.id if grid_x is not None else None,
            grid_y_id=grid_y.id if grid_y is not None else None,
            x_m=Decimal(str(round(x_m, 4))),
            y_m=Decimal(str(round(y_m, 4))),
            column_label=label,
            section_width_m=section,
            section_depth_m=section,
            section_type="rectangular",
            height_m=_preliminary_wall_height_m(project_spec.spec_json),
            material="reinforced_concrete",
            properties={
                "source_rule": "brief_materialization.foundation_column_from_grid",
            },
            source_spec_id=project_spec.id,
            design_run_id=None,
            status="preliminary",
            source="ai",
        )
        db.add(column)
        await db.flush()
        columns.append(column)
        columns_by_label[label] = column

    existing_footing_result = await db.execute(
        select(Footing).where(Footing.project_id == project.id)
    )
    existing_footings = list(existing_footing_result.scalars().all())
    if pilot_grid is not None:
        existing_footings = [row for row in existing_footings if row.design_run_id is None]
    footing_by_column_id = {
        footing.column_id: footing
        for footing in existing_footings
        if footing.column_id is not None
    }

    for idx, column in enumerate(columns, start=1):
        existing_footing = footing_by_column_id.get(column.id)
        if existing_footing is not None:
            if (
                existing_footing.source == "ai"
                and existing_footing.status == "preliminary"
                and existing_footing.design_run_id is None
            ):
                existing_footing.x_m = Decimal(str(round(float(column.x_m) - 0.6, 4)))
                existing_footing.y_m = Decimal(str(round(float(column.y_m) - 0.6, 4)))
                existing_footing.source_spec_id = project_spec.id
            continue
        db.add(
            Footing(
                project_id=project.id,
                column_id=column.id,
                footing_type="isolated",
                footing_type_code=f"F{idx}",
                x_m=Decimal(str(round(float(column.x_m) - 0.6, 4))),
                y_m=Decimal(str(round(float(column.y_m) - 0.6, 4))),
                depth_m=Decimal("0.300"),
                width_m=Decimal("1.200"),
                length_m=Decimal("1.200"),
                bearing_capacity_kpa=Decimal("150.00"),
                material="reinforced_concrete",
                properties={
                    "soil_type": "assumed_stiff_clay",
                    "source_rule": "brief_materialization.foundation_footing_from_column",
                },
                source_spec_id=project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
        )


async def _materialize_brief_geometry(
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor_count: int,
    source_mapping_run_id: uuid.UUID | None,
    *,
    top_floor: Floor,
    stairs: Sequence[StairShaft],
    pilot_grid: FramingGrid | None = None,
) -> None:
    await _ensure_site_boundary(db, project, project_spec, source_mapping_run_id)
    await _ensure_roof_plane(
        db, project, project_spec, floor_count, source_mapping_run_id, top_floor=top_floor,
    )
    await _ensure_section_lines(db, project, project_spec, source_mapping_run_id, stairs,
                                show_parking=pilot_grid is not None)
    await _ensure_foundation_sources(db, project, project_spec, source_mapping_run_id, pilot_grid)


async def _upsert_rectangular_room_geometry(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor: Floor,
    room: Room,
    x: float,
    y: float,
    width: float,
    length: float,
    layout_variant: str,
) -> None:
    """Move only preliminary geometry; confirmed or engineer rows stay fixed."""
    protected_statuses = {"confirmed", "verified"}
    protected_sources = {"engineer", "user"}
    start_x = Decimal(str(round(x, 4)))
    start_y = Decimal(str(round(y, 4)))
    end_x = Decimal(str(round(x + width, 4)))
    end_y = Decimal(str(round(y + length, 4)))

    vertex_result = await db.execute(
        select(RoomBoundaryVertex)
        .where(
            RoomBoundaryVertex.room_id == room.id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
        .order_by(RoomBoundaryVertex.vertex_order)
    )
    existing_vertices = list(vertex_result.scalars().all())
    wall_result = await db.execute(
        select(WallSegment)
        .where(
            WallSegment.room_id == room.id,
            WallSegment.design_run_id.is_(None),
        )
        .order_by(WallSegment.segment_order)
    )
    existing_walls = list(wall_result.scalars().all())
    opening_result = await db.execute(
        select(Opening).where(
            Opening.room_id == room.id,
            Opening.design_run_id.is_(None),
        )
    )
    existing_openings = list(opening_result.scalars().all())

    # Geometry is one ownership unit. If either boundaries or walls were
    # confirmed by a person, leave the whole room untouched rather than
    # creating a mixed-source rectangle that downstream routes cannot trust.
    vertices_are_protected = any(
        vertex.status in protected_statuses or vertex.source in protected_sources
        for vertex in existing_vertices
    )
    walls_are_protected = any(
        wall.status in protected_statuses or wall.source in protected_sources
        for wall in existing_walls
    )
    openings_are_protected = any(
        opening.status in protected_statuses or opening.source in protected_sources
        for opening in existing_openings
    )
    if vertices_are_protected or walls_are_protected or openings_are_protected:
        return
    vertex_values = [
        (1, start_x, start_y),
        (2, end_x, start_y),
        (3, end_x, end_y),
        (4, start_x, end_y),
    ]
    vertices_by_order = {vertex.vertex_order: vertex for vertex in existing_vertices}
    for order, vertex_x, vertex_y in vertex_values:
        vertex = vertices_by_order.get(order)
        if vertex is None:
            vertex = RoomBoundaryVertex(
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                vertex_order=order,
                is_arc_midpoint=False,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
            db.add(vertex)
        vertex.x_m = vertex_x
        vertex.y_m = vertex_y
        vertex.source_spec_id = project_spec.id

    wall_height_m = _preliminary_wall_height_m(project_spec.spec_json)
    wall_values = [
        (1, start_x, start_y, end_x, start_y, True),
        (2, end_x, start_y, end_x, end_y, False),
        (3, end_x, end_y, start_x, end_y, True),
        (4, start_x, end_y, start_x, start_y, False),
    ]
    walls_by_order = {wall.segment_order: wall for wall in existing_walls}
    for (
        order,
        wall_start_x,
        wall_start_y,
        wall_end_x,
        wall_end_y,
        exterior,
    ) in wall_values:
        wall = walls_by_order.get(order)
        if wall is None:
            wall = WallSegment(
                room_id=room.id,
                project_id=project.id,
                floor_id=floor.id,
                segment_order=order,
                thickness_m=BRIEF_WALL_THICKNESS_M,
                height_m=wall_height_m,
                is_structural=False,
                design_run_id=None,
                status="preliminary",
                source="ai",
            )
            db.add(wall)
        wall.start_x_m = wall_start_x
        wall.start_y_m = wall_start_y
        wall.end_x_m = wall_end_x
        wall.end_y_m = wall_end_y
        wall.height_m = wall_height_m
        wall.is_exterior = exterior
        wall.source_spec_id = project_spec.id
        await db.flush()

    # Openings are generated after every room on the floor has geometry. A
    # per-room default cannot distinguish an internal shared edge from an
    # exterior wall and was the source of generic/fake floor plans.


async def _rebase_protected_room_geometry(
    *,
    db: AsyncSession,
    room_id: uuid.UUID,
    project_spec_id: uuid.UUID,
) -> None:
    """Bind unchanged protected geometry to the latest equivalent room spec."""
    boundary_result = await db.execute(
        select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.room_id == room_id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
    )
    for boundary in boundary_result.scalars().all():
        boundary.source_spec_id = project_spec_id

    wall_result = await db.execute(
        select(WallSegment).where(
            WallSegment.room_id == room_id,
            WallSegment.design_run_id.is_(None),
        )
    )
    for wall in wall_result.scalars().all():
        wall.source_spec_id = project_spec_id

    opening_result = await db.execute(
        select(Opening).where(
            Opening.room_id == room_id,
            Opening.design_run_id.is_(None),
        )
    )
    for opening in opening_result.scalars().all():
        opening.source_spec_id = project_spec_id


def _opening_assembly_selections(spec_json: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    catalog = spec_json.get("catalog")
    if catalog is None:
        catalog = {}
    if not isinstance(catalog, Mapping):
        raise OpeningAssemblyInputError("NEEDS_ENGINEER_INPUT: Opening assembly catalog inputs must be a mapping")
    payload = catalog.get("opening_assemblies")
    if isinstance(payload, Mapping) and "value" in payload:
        payload = payload["value"]
    try:
        if payload is None:
            return {}
        if not isinstance(payload, Mapping) or set(payload) - {"door", "window"}:
            raise ValueError("Opening assembly selections must map door/window types")
        result = {}
        for opening_type, selection in payload.items():
            if isinstance(selection, Mapping) and "catalog_code" in selection:
                code, checksum = selection.get("catalog_code"), selection.get("catalog_sha256")
                if (set(selection) != {"catalog_code", "catalog_sha256"}
                        or not isinstance(code, str) or not code.strip() or code != code.strip()
                        or len(code) > 100 or not isinstance(checksum, str) or len(checksum) != 64
                        or any(char not in "0123456789abcdef" for char in checksum)):
                    raise ValueError("Opening assembly catalog reference requires code and SHA256")
                result[opening_type] = dict(selection)
            else:
                result.update(validate_opening_assembly_selections({opening_type: selection}))
        return result
    except ValueError as exc:
        raise OpeningAssemblyInputError(f"NEEDS_ENGINEER_INPUT: {exc}") from exc


@dataclass(frozen=True)
class _OpeningAssemblyResolution:
    selections: dict[str, dict[str, Any]]
    catalog_refs: dict[str, dict[str, Any]]


async def _resolve_opening_assembly_selections(
    db: AsyncSession, spec_json: Mapping[str, Any],
) -> _OpeningAssemblyResolution:
    """Resolve selected catalog bytes before mutation, never during rendering."""
    inputs = _opening_assembly_selections(spec_json)
    codes = {value["catalog_code"] for value in inputs.values() if "catalog_code" in value}
    if not codes:
        return _OpeningAssemblyResolution(inputs, {})
    rows = (await db.execute(select(CatalogEntry).where(CatalogEntry.code.in_(sorted(codes))))).scalars().all()
    entries = {row.code: row for row in rows}
    selections, refs = {}, {}
    try:
        for opening_type, selection in inputs.items():
            if "catalog_code" not in selection:
                selections[opening_type] = selection
                continue
            entry = entries.get(selection["catalog_code"])
            if entry is None:
                raise ValueError("Opening assembly catalog entry not found")
            if (entry.is_active is not True or entry.kind != "opening_assembly"
                    or entry.discipline != "architectural" or entry.unit != "set"):
                raise ValueError("Opening assembly catalog entry is inactive or has wrong kind/discipline/unit")
            data = entry.data
            fields = {"schema", "opening_type", "opening_subtypes", "version", "source_ref",
                      "selection", "aperture_limits_mm"}
            if (not isinstance(data, Mapping) or set(data) != fields
                    or data.get("schema") != "scaffold.catalog_opening_assembly/1"
                    or data.get("opening_type") != opening_type):
                raise ValueError("Unsupported opening assembly catalog contract/type")
            digest = hashlib.sha256(json.dumps(dict(data), sort_keys=True, separators=(",", ":"),
                                               allow_nan=False).encode()).hexdigest()
            if digest != selection["catalog_sha256"]:
                raise ValueError("Opening assembly catalog checksum differs from selected Spec")
            if any(not isinstance(data[key], str) or not data[key].strip() for key in ("version", "source_ref")):
                raise ValueError("Opening assembly catalog version/source is missing")
            subtypes = data["opening_subtypes"]
            if (not isinstance(subtypes, list) or not subtypes
                    or any(not isinstance(value, str) or not value.strip() for value in subtypes)
                    or len(set(subtypes)) != len(subtypes)):
                raise ValueError("Opening assembly catalog subtypes are invalid")
            limits = data["aperture_limits_mm"]
            if (not isinstance(limits, Mapping)
                    or set(limits) != {"width_min", "width_max", "height_min", "height_max"}
                    or any(isinstance(value, bool) or not isinstance(value, (int, float))
                           or not math.isfinite(value) or value <= 0 for value in limits.values())
                    or any(limits[f"{axis}_min"] > limits[f"{axis}_max"] for axis in ("width", "height"))):
                raise ValueError("Opening assembly catalog aperture limits are invalid")
            validated = validate_opening_assembly_selections({opening_type: data["selection"]})[opening_type]
            if validated["section"] is None:
                raise ValueError("Opening assembly catalog physical depth is missing")
            selections[opening_type] = validated
            refs[opening_type] = deepcopy({
                "catalog_entry_id": str(entry.id), "code": entry.code, "data_sha256": digest,
                "version": data["version"], "source_ref": data["source_ref"],
                "opening_subtypes": subtypes, "aperture_limits_mm": dict(limits),
            })
    except (TypeError, ValueError) as exc:
        raise OpeningAssemblyInputError(f"NEEDS_ENGINEER_INPUT: {exc}") from exc
    return _OpeningAssemblyResolution(selections, refs)


async def _upsert_stairwell_enclosure_walls(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor: Floor,
    stair_sources: Sequence[StairShaft],
) -> None:
    """Persist real exterior WallSegment rows closing any exposed outer stair shaft edges.

    Guarantees a single frozen source of truth (no renderer infill):
    - Floor 1 & Floor 2 exterior stairwell edges become real WallSegment rows owned by
      an adjacent public/circulation room on that floor (`segment_order >= 11`,
      `wall_type_code="stairwell_exterior_enclosure"`, `is_exterior=True`).
    - Automatically flows to floor_plate_source, DXF, PDF, A2/A6, Civil V2, BOQ, and IFC.
    """
    from shapely.geometry import LineString as _LineString, box as _box
    from shapely.ops import unary_union as _unary_union

    existing_walls = list(
        (
            await db.execute(
                select(WallSegment)
                .where(
                    WallSegment.floor_id == floor.id,
                    WallSegment.design_run_id.is_(None),
                )
                .order_by(WallSegment.room_id, WallSegment.segment_order)
            )
        )
        .scalars()
        .all()
    )
    room_walls = [wall for wall in existing_walls if wall.wall_type_code != "stairwell_exterior_enclosure"]
    enclosures = [wall for wall in existing_walls if wall.wall_type_code == "stairwell_exterior_enclosure"]
    by_geometry = {
        (wall.room_id, wall.start_x_m, wall.start_y_m, wall.end_x_m, wall.end_y_m): wall
        for wall in enclosures
    }
    protected_host_ids: set[uuid.UUID] = set()
    if enclosures:
        protected_host_ids.update((await db.execute(select(Opening.wall_segment_id).where(
            Opening.wall_segment_id.in_([wall.id for wall in enclosures]),
            Opening.design_run_id.is_(None),
            Opening.status.in_(("confirmed", "verified")) | Opening.source.in_(("user", "engineer")),
        ))).scalars().all())
        protected_host_ids.update(wall.id for wall in enclosures if is_protected(wall))
    retained_ids: set[uuid.UUID] = set()

    active_stairs = [
        shaft
        for shaft in stair_sources
        if shaft.bottom_floor_number <= floor.floor_number <= shaft.top_floor_number
    ]
    if not active_stairs and not enclosures:
        return

    rooms = list(
        (
            await db.execute(
                select(Room).where(Room.floor_id == floor.id).order_by(Room.sort_order)
            )
        )
        .scalars()
        .all()
    )
    if not rooms:
        return
    vertices = list(
        (
            await db.execute(
                select(RoomBoundaryVertex)
                .where(
                    RoomBoundaryVertex.floor_id == floor.id,
                    RoomBoundaryVertex.design_run_id.is_(None),
                )
                .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
            )
        )
        .scalars()
        .all()
    )
    verts_by_room: dict[uuid.UUID, list[RoomBoundaryVertex]] = {}
    for v in vertices:
        verts_by_room.setdefault(v.room_id, []).append(v)

    room_boxes: dict[uuid.UUID, Any] = {}
    for rm in rooms:
        rv = verts_by_room.get(rm.id, [])
        if len(rv) < 3:
            continue
        xs = [float(v.x_m) for v in rv]
        ys = [float(v.y_m) for v in rv]
        room_boxes[rm.id] = _box(min(xs), min(ys), max(xs), max(ys))

    existing_wall_union = (
        _unary_union(
            [
                _LineString(
                    [
                        (float(w.start_x_m), float(w.start_y_m)),
                        (float(w.end_x_m), float(w.end_y_m)),
                    ]
                ).buffer(0.02)
                for w in room_walls
            ]
        )
        if room_walls
        else None
    )
    wall_height_m = _preliminary_wall_height_m(project_spec.spec_json)
    next_order_by_room: dict[uuid.UUID, int] = {}
    for w in existing_walls:
        next_order_by_room[w.room_id] = max(next_order_by_room.get(w.room_id, 10), w.segment_order + 1, 11)

    for shaft in sorted(active_stairs, key=lambda s: (s.bottom_floor_number, str(s.id))):
        sx = float(shaft.x_m)
        sy = float(shaft.y_m)
        sw = float(shaft.width_m)
        sl = float(shaft.length_m)
        shaft_box = _box(sx, sy, sx + sw, sy + sl)

        # Pick deterministic host room on this floor adjacent to the shaft (prefer public/circulation)
        host_candidates: list[tuple[int, float, int, Room]] = []
        for rm in rooms:
            rb = room_boxes.get(rm.id)
            if rb is None:
                continue
            contact_len = rb.boundary.intersection(shaft_box.boundary).length
            if contact_len < 0.05:
                continue
            prio = (
                0
                if rm.room_type in {"hallway", "corridor", "landing", "foyer"}
                else 1
                if rm.room_type in {"living_room", "dining_room", "kitchen", "utility"}
                else 2
            )
            host_candidates.append((prio, -contact_len, rm.sort_order or 0, rm))
        if not host_candidates:
            continue
        host_room = min(host_candidates, key=lambda row: (row[0], row[1], row[2]))[3]

        # Inspect all 4 shaft edges in CCW order; persist any uncovered segment > 0.10 m
        edges = [
            ((sx, sy), (sx + sw, sy)),
            ((sx + sw, sy), (sx + sw, sy + sl)),
            ((sx + sw, sy + sl), (sx, sy + sl)),
            ((sx, sy + sl), (sx, sy)),
        ]
        for p0, p1 in edges:
            edge_line = _LineString([p0, p1])
            uncovered = (
                edge_line.difference(existing_wall_union)
                if existing_wall_union is not None
                else edge_line
            )
            parts = (
                [uncovered]
                if uncovered.geom_type == "LineString"
                else [g for g in getattr(uncovered, "geoms", ()) if g.geom_type == "LineString"]
            )
            for part in parts:
                if part.length < 0.10:
                    continue
                # Snap endpoints back to full shaft edge if nearly the full edge is exposed
                coords = list(part.coords)
                x0, y0 = coords[0]
                x1, y1 = coords[-1]
                if part.length >= edge_line.length - 0.06:
                    x0, y0 = p0
                    x1, y1 = p1
                start_x, start_y, end_x, end_y = (Decimal(str(round(value, 4))) for value in (x0, y0, x1, y1))
                geometry_key = (host_room.id, start_x, start_y, end_x, end_y)
                existing = by_geometry.get(geometry_key)
                if existing is not None:
                    retained_ids.add(existing.id)
                    if existing.id not in protected_host_ids:
                        existing.source_spec_id = project_spec.id
                        existing.height_m = wall_height_m
                    continue
                order = next_order_by_room.get(host_room.id, 11)
                next_order_by_room[host_room.id] = order + 1
                db.add(
                    WallSegment(
                        room_id=host_room.id,
                        project_id=project.id,
                        floor_id=floor.id,
                        segment_order=order,
                        start_x_m=start_x,
                        start_y_m=start_y,
                        end_x_m=end_x,
                        end_y_m=end_y,
                        thickness_m=BRIEF_WALL_THICKNESS_M,
                        height_m=wall_height_m,
                        wall_type_code="stairwell_exterior_enclosure",
                        is_exterior=True,
                        is_structural=False,
                        adjacent_wall_segment_id=None,
                        source_spec_id=project_spec.id,
                        design_run_id=None,
                        status="preliminary",
                        source="ai",
                    )
                )
    if protected_host_ids - retained_ids:
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: stairwell layout changes a protected enclosure wall or opening host")
    for wall in enclosures:
        if wall.id not in retained_ids:
            await db.delete(wall)
    await db.flush()


class _OpeningCirculationConflict(OpeningAssemblyInputError):
    """An otherwise valid preliminary grid leaves no usable public opening graph."""


def _check_opening_column_clearance(
    wall: WallSegment, offset_m: float, width_m: float, columns: BaseGeometry, *, stair: bool = False,
) -> None:
    line = LineString(((float(wall.start_x_m), float(wall.start_y_m)),
                       (float(wall.end_x_m), float(wall.end_y_m))))
    aperture = LineString((line.interpolate(offset_m), line.interpolate(offset_m + width_m)))
    if stair:
        from app.services.calculators.stair_access import STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM

        if aperture.distance(columns) * 1000 < STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM - 1e-6:
            raise _OpeningCirculationConflict("NEEDS_ENGINEER_RECONFIRMATION: column restricts stair approach")
    # Match the extruded wall void, which cuts 20 mm beyond either wall face.
    aperture_footprint = aperture.buffer(float(wall.thickness_m) / 2 + 0.02, cap_style="flat")
    if aperture_footprint.intersection(columns).area > 1e-8:
        raise _OpeningCirculationConflict("NEEDS_ENGINEER_RECONFIRMATION: structural column crosses a source wall aperture")


def _vehicle_front_bays(
    opening: DerivedOpening, wall: WallSegment, coords: Sequence[tuple[float, float]], section_m: float,
) -> list[DerivedOpening]:
    """Separate two standard 3 m car bays only when a real central support divides the frontage."""
    x0, y0 = float(wall.start_x_m), float(wall.start_y_m)
    x1, y1 = float(wall.end_x_m), float(wall.end_y_m)
    if (not math.isclose(abs(x1 - x0), 6.0, abs_tol=1e-4) or abs(y0 - y1) > 1e-4
            or not any(abs(x - (x0 + x1) / 2) < 1e-4 and abs(y - y0) < 1e-4 for x, y in coords)):
        return [opening]
    edge = max(opening.position_along_wall_m, section_m / 2 + 0.02)
    width = round(3.0 - 2 * edge, 4)
    if width <= 0:
        raise _OpeningCirculationConflict("NEEDS_ENGINEER_RECONFIRMATION: vehicle frontage blocked")
    return [replace(opening, position_along_wall_m=round(start + edge, 4), width_m=width)
            for start in (0.0, 3.0)]


async def _refresh_preliminary_floor_openings(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    floor: Floor,
    layout_variant: str,
    assembly_resolution: _OpeningAssemblyResolution | None = None,
    stair_sources: Sequence[StairShaft] = (),
    replay_room_ids: frozenset[uuid.UUID] = frozenset(),
    incoming_apertures: Sequence[ProtectedIncomingAperture] = (),
    vehicle_front_y_m: float | None = None,
    enclosed_storeys: bool = False,
    open_carport_sides: bool = False,
    site_bounds: _SiteLayoutBounds | None = None,
    public_zone_partition_mode: str = "living_dining_open_kitchen_closed",
    framing_column_coords: Sequence[tuple[float, float]] | None = None,
    framing_column_section_m: float = 0.20,
    keep_interior_column_clearance: bool = False,
    validate_only: bool = False,
) -> None:
    """Rebuild AI-owned openings from the complete floor topology."""
    protected_statuses = {"confirmed", "verified"}
    protected_sources = {"engineer", "user"}
    resolution = (assembly_resolution if assembly_resolution is not None
                  else await _resolve_opening_assembly_selections(db, project_spec.spec_json or {}))
    selections = resolution.selections

    room_result = await db.execute(
        select(Room).where(Room.floor_id == floor.id).order_by(Room.sort_order)
    )
    rooms = list(room_result.scalars().all())
    vertex_result = await db.execute(
        select(RoomBoundaryVertex)
        .where(
            RoomBoundaryVertex.floor_id == floor.id,
            RoomBoundaryVertex.design_run_id.is_(None),
        )
        .order_by(RoomBoundaryVertex.room_id, RoomBoundaryVertex.vertex_order)
    )
    vertices_by_room: dict[uuid.UUID, list[RoomBoundaryVertex]] = {}
    for vertex in vertex_result.scalars().all():
        vertices_by_room.setdefault(vertex.room_id, []).append(vertex)

    layouts: list[RoomLayout] = []
    for room in rooms:
        vertices = vertices_by_room.get(room.id, [])
        if len(vertices) < 3:
            continue
        xs = [float(vertex.x_m) for vertex in vertices]
        ys = [float(vertex.y_m) for vertex in vertices]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        layouts.append(
            RoomLayout(
                room_id=room.id,
                name=room.name,
                x=min_x,
                y=min_y,
                width=max(max_x - min_x, 0.01),
                length=max(max_y - min_y, 0.01),
                area_m2=float(room.area_sqm or ((max_x - min_x) * (max_y - min_y))),
                room_type=room.room_type,
                floor_id=floor.id,
            )
        )

    wall_result = await db.execute(
        select(WallSegment)
        .where(
            WallSegment.floor_id == floor.id,
            WallSegment.design_run_id.is_(None),
        )
        .order_by(WallSegment.room_id, WallSegment.segment_order)
    )
    walls = list(wall_result.scalars().all())
    walls_by_key = {(wall.room_id, wall.segment_order): wall for wall in walls}
    adjacencies = derive_wall_adjacencies(layouts)
    adjacency_by_key = {
        (adjacency.room_id, adjacency.wall_order): adjacency
        for adjacency in adjacencies
    }

    protected_room_ids: set[uuid.UUID] = {
        room.id
        for room in rooms
        if str(getattr(room, "status", "") or "") in protected_statuses
        or str(getattr(room, "source", "") or "") in protected_sources
    }
    protected_room_ids.update(room.id for room in rooms if room.id in replay_room_ids)
    protected_room_ids.update(
        room_id
        for room_id, vertices in vertices_by_room.items()
        if any(
            vertex.status in protected_statuses or vertex.source in protected_sources
            for vertex in vertices
        )
    )
    protected_room_ids.update(
        wall.room_id
        for wall in walls
        if wall.status in protected_statuses or wall.source in protected_sources
    )

    opening_result = await db.execute(
        select(Opening).where(
            Opening.floor_id == floor.id,
            Opening.design_run_id.is_(None),
        )
    )
    existing_openings = list(opening_result.scalars().all())
    incoming_offsets: dict[uuid.UUID, Decimal] = {}
    room_ids = {room.id for room in rooms}
    opening_by_id = {row.id: row for row in existing_openings}
    wall_by_id = {row.id: row for row in walls}
    for source in incoming_apertures:
        if source.host_room_id not in room_ids:
            continue
        opening, wall = opening_by_id.get(source.opening_id), wall_by_id.get(source.host_wall_id)
        if (opening is None or wall is None or opening.room_id != source.host_room_id
                or opening.connects_to_room_id != source.target_room_id or opening.wall_segment_id != wall.id
                or wall.room_id != source.host_room_id or wall.segment_order != source.wall_order
                or opening.width_m != source.end_m-source.start_m):
            raise OpeningAssemblyInputError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture source changed")
        axis = 1 if source.wall_order in (1, 3) else 0
        direction = 1 if source.wall_order in (1, 2) else -1
        coordinate = wall.start_y_m if axis == 1 else wall.start_x_m
        end_coordinate = wall.end_y_m if axis == 1 else wall.end_x_m
        base = wall.start_x_m if axis == 1 else wall.start_y_m
        terminal = wall.end_x_m if axis == 1 else wall.end_y_m
        offset = source.start_m-base if direction == 1 else base-source.end_m
        if (coordinate != source.coordinate_m or end_coordinate != source.coordinate_m
                or offset < 0 or offset+opening.width_m > (terminal-base)*direction):
            raise OpeningAssemblyInputError("NEEDS_ENGINEER_RECONFIRMATION: incoming protected aperture left its world span")
        incoming_offsets[opening.id] = offset
    for opening in existing_openings:
        if (
            opening.room_id in protected_room_ids
            or opening.status in protected_statuses
            or opening.source in protected_sources
        ):
            protected_room_ids.add(opening.room_id)

    selected_pilot = requested_pilot(project_spec.spec_json or {})
    stair_passages: list[StairAccessOpening] = []
    reserved_wall_spans = {}
    if stair_sources:
        from app.services.calculators.stair_access import derive_stair_access_openings

        if floor.level_z_m is None:
            raise OpeningAssemblyInputError("NEEDS_ENGINEER_INPUT: stair passage requires source floor level")

        access_room_id = None
        if selected_pilot and selected_pilot.archetype_id == HIP and floor.floor_number == 2:
            from app.services.pilot_layout import HIP_UPPER_STAIR_ACCESS

            # With two equal flights the landing also touches the rear hall.
            # Keep all wall reservations, but cut only the route defined by the layout.
            hosts = [r for r in rooms if r.room_code == HIP_UPPER_STAIR_ACCESS]
            if len(hosts) != 1:
                raise reject("Missing or ambiguous HIP upstairs stair hall.")
            access_room_id = str(hosts[0].id)
        stair_passages, reservations = derive_stair_access_openings(
            access_room_id=access_room_id,
            floor_id=str(floor.id), floor_number=floor.floor_number, level_z_mm=float(floor.level_z_m)*1000,
            rooms=[{"id": str(room.room_id), "name": room.name, "room_type": room.room_type} for room in layouts],
            walls=[{"id": str(wall.id), "room_id": str(wall.room_id), "floor_id": str(floor.id),
                "segment_order": wall.segment_order, "height_mm": float(wall.height_m)*1000,
                "start_x_mm": float(wall.start_x_m)*1000, "start_y_mm": float(wall.start_y_m)*1000,
                "end_x_mm": float(wall.end_x_m)*1000, "end_y_mm": float(wall.end_y_m)*1000,
                "is_structural": wall.is_structural, "wall_type_code": wall.wall_type_code} for wall in walls],
            shafts=[{"id": str(row.id), "floor_id": str(row.floor_id),
                "bottom_floor_number": row.bottom_floor_number, "top_floor_number": row.top_floor_number,
                "x_mm": float(row.x_m)*1000, "y_mm": float(row.y_m)*1000,
                "width_mm": float(row.width_m)*1000, "length_mm": float(row.length_m)*1000,
                "properties": deepcopy(row.properties or {})} for row in stair_sources])
        by_id = {str(wall.id): wall for wall in walls}
        reserved_wall_spans = {(by_id[key].room_id, by_id[key].segment_order):
            [(low/1000, high/1000) for low, high in spans] for key, spans in reservations.items()}
        for opening in existing_openings:
            if (opening.room_id not in protected_room_ids or opening.opening_type not in {"door", "window"}
                    or opening.connects_to_room_id is not None):
                continue
            low, high = float(opening.position_along_wall_m)*1000, float(opening.width_m)*1000
            if any(min(low+high, end)-max(low, start) > .001
                    for start, end in reservations.get(str(opening.wall_segment_id), ())):
                raise OpeningAssemblyInputError("NEEDS_ENGINEER_RECONFIRMATION: protected exterior opening faces actual stair source")
        for passage in stair_passages:
            if uuid.UUID(passage.room_id) not in protected_room_ids:
                continue
            matching = [row for row in existing_openings if str(row.wall_segment_id) == passage.host_wall_id
                and row.opening_type == "opening" and row.properties == passage.properties
                and float(row.width_m)*1000 == passage.width_mm
                and float(row.height_m)*1000 == passage.height_mm
                and abs(float(row.position_along_wall_m)*1000-passage.position_along_wall_mm) <= 1e-7]
            if len(matching) != 1:
                raise OpeningAssemblyInputError("NEEDS_ENGINEER_RECONFIRMATION: protected source requires actual stair access coordination")
    try:
        retained = [DerivedOpening(room_id=row.room_id, wall_order=host_wall.segment_order,
            opening_type=row.opening_type, opening_subtype=row.opening_subtype,
            width_m=float(row.width_m), height_m=float(row.height_m), sill_height_m=float(row.sill_height_m),
            position_along_wall_m=float(incoming_offsets.get(row.id, row.position_along_wall_m)),
            connects_to_room_id=row.connects_to_room_id)
            for row in existing_openings if row.room_id in protected_room_ids or row.id in incoming_offsets
            if (host_wall := wall_by_id.get(row.wall_segment_id)) is not None
            and host_wall.wall_type_code != "stairwell_exterior_enclosure"]
        wall_height_m = _preliminary_wall_height_m(project_spec.spec_json)
        veh_opening_h = _preliminary_vehicle_opening_height_m(project_spec.spec_json, wall_height_m)
        # Coordinate structural column reservations via shared Wall-Span Ledger (P-07)
        # Only reserve non-protected editable room walls so existing protected sources stay unchanged.
        merged_reserved = {k: list(v) for k, v in reserved_wall_spans.items()}
        ext_only_reserved = {k: list(v) for k, v in reserved_wall_spans.items()}
        col_coords: list[tuple[float, float]] = []
        if layouts and not protected_room_ids:
            from app.services.calculators.wall_span_ledger import (
                compute_column_wall_reservations,
                merge_intervals,
                predict_preliminary_column_coords,
            )

            stair_boxes = [
                (float(s.x_m), float(s.y_m), float(s.width_m), float(s.length_m))
                for s in stair_sources
                if s.bottom_floor_number <= floor.floor_number <= s.top_floor_number
            ]
            col_coords = (
                list(framing_column_coords) if framing_column_coords is not None
                else predict_preliminary_column_coords(layouts, stair_boxes)
            )
            col_res = compute_column_wall_reservations(
                layouts, col_coords, col_half_clearance_m=framing_column_section_m / 2 + 0.02,
            )
            for key, spans in col_res.items():
                # Skip front frontage wall of parking so full vehicle_open_front width stays intact
                rm_obj = next((r for r in layouts if r.room_id == key[0]), None)
                if rm_obj is not None and rm_obj.room_type.lower() in {"parking", "garage"} and key[1] == 1:
                    continue
                merged_reserved[key] = merge_intervals(merged_reserved.get(key, []) + spans)
                if key not in adjacency_by_key:
                    ext_only_reserved[key] = merge_intervals(ext_only_reserved.get(key, []) + spans)
        raw_ac_targets = _extract_scalar(project_spec.spec_json or {}, "hvac", "ac_target_rooms", default=None)
        if isinstance(raw_ac_targets, list):
            ac_target_types = frozenset(str(x).lower() for x in raw_ac_targets)
        else:
            ac_target_types = frozenset({"bedroom"})
        effective_partition_mode = (
            public_zone_partition_mode
            if (enclosed_storeys or _field_exists(project_spec.spec_json or {}, ["program", "public_zone_partition_mode"]))
            else None
        )
        # Pilot openings belong to the house shell. A room swap only changes who stands behind them.
        pilot_rooms = slot_layouts(
            project_spec.spec_json or {}, selected_pilot, floor.floor_number, layouts,
            {room.id: room.room_code for room in rooms},
        ) if selected_pilot else layouts
        if selected_pilot and selected_pilot.archetype_id == HIP:
            from app.services.pilot_layout import hip_openings

            if retained or protected_room_ids or len(stair_sources) != 1:
                raise reject("Review existing openings and the single HIP stair before applying the pilot.")
            # HIP preliminary bay reservation: 550 mm beam at the 5.8 m bay
            # plus 50 mm allowance. Recheck against the actual run's beam soffits.
            storey_m = _extract_float(project_spec.spec_json, "engineering", "floor_to_floor_m", default=3.0)
            bay_limit = round(float(storey_m or 3.0) - 0.60, 4)
            if bay_limit < 2.1:
                raise reject("Insufficient height below the HIP parking beam reservation.")
            proposed = apply_opening_assembly_selections(hip_openings(
                pilot_rooms, merged_reserved, selected_pilot.mirror_x,
                ground=floor.floor_number == 1, frontage=vehicle_front_y_m,
                height=min(veh_opening_h, bay_limit), partitions=effective_partition_mode, targets=ac_target_types,
                fixed_frame=selected_pilot.frame_study == FIXED_FRAME,
            ), selections)
            if selected_pilot.frame_study == FIXED_FRAME:
                from app.services.hip_preliminary import sections as hip_sections

                proposed = hip_sections(proposed, selections)
        elif selected_pilot and selected_pilot.archetype_id == MUJI:
            from app.services.pilot_layout import pilot_openings

            if retained or protected_room_ids or stair_sources:
                raise reject("Review existing openings before applying the pilot.")
            proposed = apply_opening_assembly_selections(pilot_openings(
                pilot_rooms, col_coords, framing_column_section_m, selected_pilot.mirror_x,
                vehicle_front_y_m, veh_opening_h, effective_partition_mode, ac_target_types,
                balance_front=selected_pilot.frame_study == FIXED_FRAME,
            ), selections)
            from app.services.muji_preliminary import apply_draft_sections, frozen_defaults

            draft = frozen_defaults(project_spec.spec_json or {})
            if draft:
                proposed = apply_draft_sections(proposed, selections, draft)
        else:
            proposed = apply_opening_assembly_selections([
                opening for opening in derive_preliminary_openings(layouts, reserved_wall_spans=merged_reserved,
                    retained_openings=retained, noneditable_room_ids=frozenset(protected_room_ids),
                    vehicle_front_y_m=vehicle_front_y_m,
                    allow_exterior_entry=not enclosed_storeys or floor.floor_number == 1,
                    open_carport_sides=open_carport_sides,
                    vehicle_opening_height_m=veh_opening_h,
                    public_zone_partition_mode=effective_partition_mode,
                    ac_target_room_types=ac_target_types)
                if opening.room_id not in protected_room_ids
            ], selections)
        if stair_sources and not keep_interior_column_clearance:
            from app.services.calculators.opening_layout import evaluate_public_circulation_connections

            _chk_conns = [
                (o.room_id, o.connects_to_room_id) for o in proposed
                if o.opening_type == "door" or (o.opening_type == "opening" and o.opening_subtype == "cased_opening")
            ]
            _chk_conns.extend(
                (o.room_id, o.connects_to_room_id) for o in existing_openings
                if (o.room_id in protected_room_ids or o.id in incoming_offsets)
                and (o.opening_type == "door" or (o.opening_type == "opening" and o.opening_subtype == "cased_opening"))
            )
            _pub = evaluate_public_circulation_connections(
                {room.id: room.room_type for room in rooms},
                _chk_conns,
                floor_number=floor.floor_number,
                stair_access_rooms=(frozenset(uuid.UUID(row.room_id) for row in stair_passages) if enclosed_storeys else None),
            )
            if _pub.status != "complete":
                # Preserve exterior column-vs-window coordination while freeing narrow interior corridor spans
                proposed = apply_opening_assembly_selections([
                    opening for opening in derive_preliminary_openings(layouts, reserved_wall_spans=ext_only_reserved,
                        retained_openings=retained, noneditable_room_ids=frozenset(protected_room_ids),
                        vehicle_front_y_m=vehicle_front_y_m,
                        allow_exterior_entry=not enclosed_storeys or floor.floor_number == 1,
                        open_carport_sides=open_carport_sides,
                        vehicle_opening_height_m=veh_opening_h,
                        public_zone_partition_mode=effective_partition_mode,
                        ac_target_room_types=ac_target_types)
                    if opening.room_id not in protected_room_ids
                ], selections)
    except ValueError as exc:
        raise OpeningAssemblyInputError(f"NEEDS_ENGINEER_INPUT: {exc}") from exc
    if stair_sources:
        from app.services.calculators.opening_layout import evaluate_public_circulation_connections

        connections = [(opening.room_id, opening.connects_to_room_id) for opening in proposed
                       if opening.opening_type == "door"
                       or (opening.opening_type == "opening" and opening.opening_subtype == "cased_opening")]
        connections.extend((opening.room_id, opening.connects_to_room_id) for opening in existing_openings
                           if (opening.room_id in protected_room_ids or opening.id in incoming_offsets)
                           and (opening.opening_type == "door"
                                or (opening.opening_type == "opening" and opening.opening_subtype == "cased_opening")))
        public = evaluate_public_circulation_connections(
            {room.id: room.room_type for room in rooms}, connections, floor_number=floor.floor_number,
            stair_access_rooms=(frozenset(uuid.UUID(row.room_id) for row in stair_passages)
                                if enclosed_storeys else None))
        if public.status != "complete":
            raise _OpeningCirculationConflict("NEEDS_ENGINEER_RECONFIRMATION: stair coordination has no complete actual public door/entry graph")
    if keep_interior_column_clearance and open_carport_sides:
        proposed = [
            bay for row in proposed
            for bay in (_vehicle_front_bays(row, walls_by_key[row.room_id, row.wall_order],
                                           col_coords, framing_column_section_m)
                        if row.opening_subtype == "vehicle_open_front" else [row])
        ]
    # Validate the whole replacement before changing walls or deleting old rows.
    for proposed_opening in proposed:
        wall = walls_by_key.get((proposed_opening.room_id, proposed_opening.wall_order))
        catalog_ref = resolution.catalog_refs.get(proposed_opening.opening_type)
        if catalog_ref is not None:
            limits = catalog_ref["aperture_limits_mm"]
            if proposed_opening.opening_subtype not in catalog_ref["opening_subtypes"]:
                raise OpeningAssemblyInputError("NEEDS_ENGINEER_INPUT: Opening assembly catalog subtype does not match source opening")
            if any(not limits[f"{axis}_min"] <= size * 1000 <= limits[f"{axis}_max"]
                   for axis, size in (("width", proposed_opening.width_m), ("height", proposed_opening.height_m))):
                raise OpeningAssemblyInputError("NEEDS_ENGINEER_INPUT: Opening assembly catalog aperture range does not fit source opening")
        depth = proposed_opening.section_assembly_profile
        if wall is not None and depth is not None:
            thickness = float(wall.thickness_m)
            if (not math.isfinite(thickness) or thickness <= 0
                    or abs(depth.center_offset_mm) + depth.frame_depth_mm / 2 > thickness * 500 + 1e-6):
                raise OpeningAssemblyInputError(
                    "NEEDS_ENGINEER_INPUT: Opening assembly exceeds the source host wall thickness")

    if keep_interior_column_clearance and col_coords:
        half = framing_column_section_m / 2
        column_mask = union_all([box(x - half, y - half, x + half, y + half) for x, y in col_coords])
        for row in proposed:
            wall = walls_by_key.get((row.room_id, row.wall_order))
            if wall is not None:
                _check_opening_column_clearance(wall, row.position_along_wall_m, row.width_m, column_mask)
        for passage in stair_passages:
            _check_opening_column_clearance(
                wall_by_id[uuid.UUID(passage.host_wall_id)], passage.position_along_wall_mm / 1000,
                passage.width_mm / 1000, column_mask, stair=True,
            )
    if validate_only:
        return

    for wall in walls:
        if (wall.room_id in protected_room_ids
                or wall.status in protected_statuses or wall.source in protected_sources):
            continue
        if wall.wall_type_code == "stairwell_exterior_enclosure":
            wall.is_exterior = True
            wall.adjacent_wall_segment_id = None
            wall.source_spec_id = project_spec.id
            continue
        adjacency = adjacency_by_key.get((wall.room_id, wall.segment_order))
        wall.is_exterior = adjacency is None
        adjacent_wall = (
            walls_by_key.get((adjacency.neighbor_room_id, adjacency.neighbor_wall_order))
            if adjacency is not None else None
        )
        wall.adjacent_wall_segment_id = adjacent_wall.id if adjacent_wall is not None else None
        wall.source_spec_id = project_spec.id

    for opening in existing_openings:
        if opening.id in incoming_offsets:
            opening.position_along_wall_m = incoming_offsets[opening.id]
            opening.source_spec_id = project_spec.id
            continue
        if opening.room_id in protected_room_ids:
            continue
        await db.delete(opening)
    await db.flush()

    disclosed_bays: dict[uuid.UUID, int] = {}
    for opening_spec in proposed:
        host_wall = walls_by_key.get((opening_spec.room_id, opening_spec.wall_order))
        if host_wall is None:
            continue
        if opening_spec.opening_subtype == "vehicle_open_front" and opening_spec.room_id not in disclosed_bays:
            bay_count = sum(row.room_id == opening_spec.room_id and row.opening_subtype == "vehicle_open_front"
                            for row in proposed)
            disclosed_bays[opening_spec.room_id] = bay_count
            owner = next(room for room in rooms if room.id == opening_spec.room_id)
            field_path = f"program.rooms.{owner.room_code}.vehicle_access"
            prior_disclosure = (await db.execute(select(Assumption).where(
                Assumption.project_spec_id == project_spec.id, Assumption.field_path == field_path))).scalar_one_or_none()
            disclosure = (f"Preliminary open vehicle bay on source wall {host_wall.id}: "
                f"{opening_spec.width_m:g}m x {opening_spec.height_m:g}m, local frontage y={vehicle_front_y_m:g}m. "
                "Available source span less existing edge allowance; no swing/frame invented. "
                "Vehicle height/clear frame/driveway/swept path/structural approval require engineer input.")
            if bay_count > 1:
                disclosure += f" {bay_count} equal clear openings separated by a structural column."
            if prior_disclosure is None:
                db.add(Assumption(project_spec_id=project_spec.id, field_path=field_path,
                    assumption_text=disclosure, confidence=Decimal("0.60"), source="design_rule", status="unknown"))
            elif prior_disclosure.assumption_text != disclosure:
                raise OpeningAssemblyInputError("NEEDS_ENGINEER_RECONFIRMATION: recorded vehicle aperture source differs")
        db.add(
            Opening(
                wall_segment_id=host_wall.id,
                room_id=opening_spec.room_id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type=opening_spec.opening_type,
                opening_subtype=opening_spec.opening_subtype,
                catalog_ref=resolution.catalog_refs.get(opening_spec.opening_type, {}).get("code"),
                width_m=Decimal(str(opening_spec.width_m)),
                height_m=Decimal(str(opening_spec.height_m)),
                sill_height_m=Decimal(str(opening_spec.sill_height_m)),
                position_along_wall_m=Decimal(str(opening_spec.position_along_wall_m)),
                swing_direction=opening_spec.swing_direction,
                swing_side=opening_spec.swing_side,
                connects_to_room_id=opening_spec.connects_to_room_id,
                properties={
                    "layout_variant": layout_variant,
                    "source_status": "derived_preliminary",
                    "source_rule": opening_spec.source_rule,
                    **({"edge_basis": "preliminary_solid_upstand",
                        "engineering_review": ["TERRACE_GUARD", "EDGE_CONNECTION", "DRAINAGE"]}
                       if opening_spec.opening_subtype == "terrace_open_side" else {}),
                    **({"hip_bay_reservation_m": 0.60, "review": "preliminary_check_beam_soffit"}
                       if selected_pilot and selected_pilot.archetype_id == HIP
                       and opening_spec.opening_subtype in {"vehicle_open_front", "carport_open_side"} else {}),
                    **({"vehicle_divider_mm": framing_column_section_m * 1000}
                       if opening_spec.opening_subtype == "vehicle_open_front"
                       and disclosed_bays.get(opening_spec.room_id) == 2 else {}),
                    "assembly_profile": opening_spec.assembly_profile.as_dict()
                    if opening_spec.assembly_profile is not None else None,
                    **({"assembly_input_ref": {
                        "spec_id": str(project_spec.id),
                        "field_path": "catalog.opening_assemblies",
                        "selection_key": opening_spec.opening_type,
                    }} if opening_spec.opening_type in selections else {}),
                    **({"assembly_catalog_ref": deepcopy(resolution.catalog_refs[opening_spec.opening_type])}
                       if opening_spec.opening_type in resolution.catalog_refs else {}),
                    **({"section_assembly_profile": opening_spec.section_assembly_profile.as_dict()}
                       if opening_spec.section_assembly_profile is not None else {}),
                },
                source_spec_id=host_wall.source_spec_id or project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
                confidence=Decimal("0.65"),
            )
        )
    # Stairwell exterior window (Thai Min. Reg. 55 Art. 50: >= 2.00 m setback from boundary, wall >= 1.60 m)
    for wall in walls:
        if (
            wall.wall_type_code != "stairwell_exterior_enclosure"
            or wall.room_id in protected_room_ids
            or wall.status in protected_statuses
            or wall.source in protected_sources
        ):
            continue
        wx0, wy0 = float(wall.start_x_m), float(wall.start_y_m)
        wx1, wy1 = float(wall.end_x_m), float(wall.end_y_m)
        wlen = math.hypot(wx1 - wx0, wy1 - wy0)
        if wlen < 1.60:
            continue
        # Verify >= 2.00 m clear setback to site boundary on the exterior side of this wall
        setback_ok = True
        if site_bounds is not None:
            half_t = float(wall.thickness_m or BRIEF_WALL_THICKNESS_M) / 2.0
            if abs(wx1 - wx0) < 1e-4:
                dist_edge = min(wx0, site_bounds.lot_width - wx0) - half_t
            else:
                dist_edge = min(wy0, site_bounds.lot_depth - wy0) - half_t
            setback_ok = dist_edge >= 2.00 - 1e-4
        if not setback_ok:
            continue
        # Two aligned glazing panels retain each floor's own head and sill.
        # Keep the slab edge between the panels and preserve explicit assemblies.
        hip_glass = bool(
            selected_pilot and selected_pilot.archetype_id == HIP
            and abs(wy1 - wy0) < 1e-4 and "window" not in selections
        )
        # The roof ring beam runs above the upper panel, so its head stays under the beam.
        win_h = 1.50 if hip_glass and floor.floor_number == 1 else 1.20
        win_sill = 1.10
        if hip_glass and floor.floor_number == 1:
            # The floor beam above carries the stair beam and cannot be wider without hanging over the half landing.
            storey = _extract_float(project_spec.spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
            win_h = round(min(win_h, storey - STAIR_WINDOW_BEAM_M - win_sill), 3)
        # Compare in millimetres to avoid dropping an exactly fitting 2.80 m panel.
        if round(float(wall.height_m) * 1000, 6) < round((win_sill + win_h + 0.20) * 1000, 6):
            continue
        # Respect structural column clearance on stairwell exterior enclosure walls (P2-02)
        from app.services.calculators.wall_span_ledger import free_wall_intervals
        from shapely.geometry import LineString as _ShLine, Point as _ShPt

        wall_line = _ShLine([(wx0, wy0), (wx1, wy1)])
        col_spans: list[tuple[float, float]] = []
        for cx_c, cy_c in col_coords:
            pt_c = _ShPt(cx_c, cy_c)
            if wall_line.distance(pt_c) <= 0.20:
                t_c = float(wall_line.project(pt_c))
                col_spans.append((max(0.0, t_c - 0.22), min(wlen, t_c + 0.22)))
        # An uncovered shaft edge can face a room across a narrow gap.
        # Reserve that span before placing a window, using the same exterior
        # wall depth as the immutable opening check on spec replay.
        normal_x, normal_y = (wy1 - wy0) / wlen, (wx0 - wx1) / wlen
        exterior_depth = float(wall.thickness_m or BRIEF_WALL_THICKNESS_M) / 2.0 + 0.0001
        exterior_strip = Polygon([
            (wx0, wy0), (wx1, wy1),
            (wx1 + normal_x * exterior_depth, wy1 + normal_y * exterior_depth),
            (wx0 + normal_x * exterior_depth, wy0 + normal_y * exterior_depth),
        ])
        blocked_spans = list(col_spans)
        for layout in layouts:
            overlap = exterior_strip.intersection(box(
                layout.x, layout.y, layout.x + layout.width, layout.y + layout.length,
            ))
            if overlap.area > 1e-10:
                projected = [float(wall_line.project(_ShPt(x, y))) for x, y in get_coordinates(overlap)]
                blocked_spans.append((min(projected), max(projected)))
        clear_spans = free_wall_intervals(wlen, blocked_spans, edge_clearance_m=0.15)
        chosen_win: tuple[float, float] | None = None
        for cand_w in ((1.8, 1.6, 1.4) if hip_glass else (1.00, 0.80, 0.60)):
            fitting = [
                (lo, hi) for lo, hi in clear_spans if (hi - lo) + 1e-6 >= cand_w
            ]
            if fitting:
                best_lo, best_hi = min(
                    fitting, key=lambda sp: abs(((sp[0] + sp[1]) / 2.0) - (wlen / 2.0))
                )
                mid = (best_lo + best_hi) / 2.0
                pos = max(best_lo, min(best_hi - cand_w, mid - cand_w / 2.0))
                chosen_win = (cand_w, round(pos, 2))
                break
        if chosen_win is None:
            continue
        win_w, win_pos = chosen_win
        win_derived = apply_preliminary_opening_profiles(
            [
                DerivedOpening(
                    room_id=wall.room_id,
                    wall_order=wall.segment_order,
                    opening_type="window",
                    opening_subtype="sliding_window",
                    width_m=win_w,
                    height_m=win_h,
                    sill_height_m=win_sill,
                    position_along_wall_m=win_pos,
                    source_rule="SCAFFOLD-STAIRWELL-EXTERIOR-WINDOW/1",
                )
            ],
            selections,
        )[0]
        if selected_pilot and selected_pilot.archetype_id == HIP and selected_pilot.frame_study == FIXED_FRAME:
            from app.services.hip_preliminary import sections as hip_window_sections

            win_derived = hip_window_sections([win_derived], selections)[0]
        db.add(
            Opening(
                wall_segment_id=wall.id,
                room_id=wall.room_id,
                project_id=project.id,
                floor_id=floor.id,
                opening_type="window",
                opening_subtype=win_derived.opening_subtype,
                catalog_ref=resolution.catalog_refs.get("window", {}).get("code"),
                width_m=Decimal(str(win_w)),
                height_m=Decimal(str(win_h)),
                sill_height_m=Decimal(str(win_sill)),
                position_along_wall_m=Decimal(str(win_pos)),
                swing_direction=None,
                swing_side=None,
                connects_to_room_id=None,
                properties={
                    "layout_variant": layout_variant,
                    "source_status": "derived_preliminary",
                    "source_rule": "SCAFFOLD-STAIRWELL-EXTERIOR-WINDOW/1",
                    "stairwell_window": True,
                    **({"preliminary_glazing": "HIP_ALIGNED_PANELS",
                        "engineering_review": ["GLAZING_SAFETY", "FALL_PROTECTION", "FRAME_CONNECTION"]}
                       if hip_glass else {}),
                    "assembly_profile": win_derived.assembly_profile.as_dict()
                    if win_derived.assembly_profile is not None else None,
                    **({"assembly_input_ref": {
                        "spec_id": str(project_spec.id),
                        "field_path": "catalog.opening_assemblies",
                        "selection_key": "window",
                    }} if "window" in selections else {}),
                    **({"assembly_catalog_ref": deepcopy(resolution.catalog_refs["window"])}
                       if "window" in resolution.catalog_refs else {}),
                    **({"section_assembly_profile": win_derived.section_assembly_profile.as_dict()}
                       if win_derived.section_assembly_profile is not None else {}),
                },
                source_spec_id=wall.source_spec_id or project_spec.id,
                design_run_id=None,
                status="preliminary",
                source="ai",
                confidence=Decimal("0.65"),
            )
        )

    for passage in stair_passages:
        if uuid.UUID(passage.room_id) in protected_room_ids:
            continue
        metadata = passage.properties["stair_access"]
        db.add(Opening(id=uuid.uuid5(uuid.UUID(passage.host_wall_id),
            f"stair-access:{metadata['stair_shaft_id']}:{metadata['landing_id']}"),
            wall_segment_id=uuid.UUID(passage.host_wall_id), room_id=uuid.UUID(passage.room_id),
            project_id=project.id, floor_id=floor.id, opening_type="opening", opening_subtype="stair_passage",
            width_m=Decimal(str(passage.width_mm/1000)), height_m=Decimal(str(passage.height_mm/1000)),
            sill_height_m=Decimal("0"), position_along_wall_m=Decimal(str(passage.position_along_wall_mm/1000)),
            connects_to_room_id=None, swing_direction=None, swing_side=None,
            properties=deepcopy(passage.properties), source_spec_id=project_spec.id,
            design_run_id=None, status="preliminary", source="ai", confidence=Decimal("0.60")))


async def materialize_brief_to_rooms(
    *,
    db: AsyncSession,
    project: Project,
    project_spec: ProjectSpec,
    source_mapping_run_id: uuid.UUID | None = None,
    previous_hallway_spec: ProjectSpec | None = None,
) -> MaterializationSummary:
    """Materialise a ProjectSpec into Floor and Room rows.

    Idempotent: looks up existing rows by (project_id, floor_number)
    for floors and (floor_id, room_code) for rooms. Only inserts
    rows that don't exist yet.

    Does NOT overwrite rooms with ``status="confirmed"``.

    Args:
        db: Database session.
        project: The Project ORM object.
        project_spec: The ProjectSpec ORM object with ``.spec_json``.
        source_mapping_run_id: Optional BriefMappingRun UUID for provenance.
        previous_hallway_spec: Internal revision source for a carried hallway record.

    Returns:
        MaterializationSummary with counts.
    """
    spec_json: dict[str, Any] = project_spec.spec_json or {}
    lot_width, lot_depth, _lot_status = _derive_lot_dimensions(spec_json)
    pilot = requested_pilot(spec_json)
    if pilot and _lot_status != "user_provided":
        raise reject("Provide the actual plot width and depth before using a pilot.")
    site_bounds = None
    if lot_width is not None and lot_depth is not None:
        rules = _site_design_intent(spec_json, lot_width, lot_depth)["setback_rules"]
        site_bounds = _SiteLayoutBounds(lot_width, lot_depth, rules["front_m"], rules["rear_m"],
            rules["left_m"], rules["right_m"])
        if min(site_bounds.size) <= 0:
            raise SiteInputError("Wall thickness leaves no positive source layout envelope",
                field_path="site.layout", values=site_bounds.values())
    if (spec_json.get("brief_configuration") or {}).get("layout_pending"):
        if source_mapping_run_id is None:
            raise SiteInputError("Review the reference layout in Brief first",
                                 field_path="brief_configuration.reference", values={})
        return MaterializationSummary()
    assembly_resolution = await _resolve_opening_assembly_selections(db, spec_json)

    # ── 1. Extract the Brief-owned residential program ────────────────────
    floor_count, floor_assumptions, floor_missing = _coerce_int_field(
        spec_json, ["program", "floor_count"], default_val=1
    )
    bedroom_count, bed_assumptions, bed_missing = _coerce_int_field(
        spec_json, ["program", "bedroom_count"], default_val=3
    )
    bathroom_count, bath_assumptions, bath_missing = _coerce_int_field(
        spec_json, ["program", "bathroom_count"], default_val=2
    )
    car_count, car_assumptions, car_missing = _coerce_first_int_field(
        spec_json,
        [
            ["program", "parking_count"],
            ["program", "car_parking"],
            ["program", "car_count"],
            ["site", "car_count"],
            ["site", "car_parking"],
        ],
        default_val=1,
    )
    if floor_count < 1 or bedroom_count < 1 or bathroom_count < 1 or car_count < 0:
        raise ValueError(
            "NEEDS_CLARIFICATION: floor, bedroom, and bathroom counts must be "
            "positive; parking count cannot be negative."
        )
    floor_to_floor_m = (
        _extract_float(spec_json, "engineering", "floor_to_floor_m", default=3.0) or 3.0
    )
    slab_thickness_m = _extract_slab_thickness_m(spec_json)
    if floor_count > 1:
        raw_height = _extract_scalar(spec_json, "engineering", "floor_to_floor_m", default=3.0)
        try:
            floor_to_floor_m = float(raw_height) if not isinstance(raw_height, bool) else math.nan
        except (ValueError, TypeError, OverflowError) as exc:
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair floor_to_floor_m is invalid") from exc
        if not math.isfinite(floor_to_floor_m) or floor_to_floor_m <= 0:
            raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: stair floor_to_floor_m is invalid")
    stair_origin = site_bounds.origin if site_bounds is not None else None
    stair_plans = _plan_brief_stairs(spec_json, floor_count, floor_to_floor_m, default_origin_m=stair_origin)
    existing_stairs = list((await db.execute(select(StairShaft).where(
        StairShaft.project_id == project.id, StairShaft.design_run_id.is_(None)))).scalars().all())
    stair_framing_allowance_mm = 0.0
    stair_guard_allowance_mm = 0.0
    stair_guard_post_setback_mm = 0.0
    if not _stair_design_is_explicit(spec_json) and floor_count == 2:
        if existing_stairs:
            previous_stair = (existing_stairs[0].properties or {}).get("stair_geometry") or {}
            previous_profile = previous_stair.get("profile") or {}
            stair_framing_allowance_mm = previous_profile.get("framing_edge_allowance_mm", 0.0)
            stair_guard_allowance_mm = previous_profile.get("guard_intrusion_allowance_mm", 0.0)
            stair_guard_post_setback_mm = previous_profile.get("guard_post_setback_mm", 0.0)
        elif site_bounds is not None:
            from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile

            framing = resolve_civil_v2_profile(spec_json)["framing_policy"]
            half_member_mm = 500 * max(framing["default_beam_width_m"], framing["default_column_section_m"])
            stair_framing_allowance_mm = math.ceil((half_member_mm + 6) / 10) * 10
            stair_guard_allowance_mm = DEFAULT_GUARD_INTRUSION_ALLOWANCE_MM
            stair_guard_post_setback_mm = DEFAULT_GUARD_POST_SETBACK_MM
    if stair_framing_allowance_mm or stair_guard_allowance_mm:
        stair_plans = _plan_brief_stairs(spec_json, floor_count, floor_to_floor_m,
            default_origin_m=stair_origin, default_framing_allowance_mm=stair_framing_allowance_mm,
            default_guard_allowance_mm=stair_guard_allowance_mm,
            default_guard_post_setback_mm=stair_guard_post_setback_mm)

    # Persist assumptions and missing inputs if any
    all_assumptions = (
        floor_assumptions + bed_assumptions + bath_assumptions + car_assumptions
    )
    all_missing = floor_missing + bed_missing + bath_missing + car_missing
    for item in all_assumptions:
        stmt_exist = select(Assumption).where(
            Assumption.project_spec_id == project_spec.id,
            Assumption.field_path == item["field_path"],
        )
        res_exist = await db.execute(stmt_exist)
        if res_exist.scalars().first() is None:
            ass_obj = Assumption(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                assumption_text=item["assumption_text"],
                confidence=item["confidence"],
                source=item["source"],
                status="unknown",
            )
            db.add(ass_obj)

    for item in all_missing:
        mi_stmt_exist = select(MissingInput).where(
            MissingInput.project_spec_id == project_spec.id,
            MissingInput.field_path == item["field_path"],
        )
        res_exist = await db.execute(mi_stmt_exist)
        if res_exist.scalars().first() is None:
            mi_obj = MissingInput(
                project_spec_id=project_spec.id,
                field_path=item["field_path"],
                reason=item["reason"],
                severity=item["severity"],
            )
            db.add(mi_obj)

    await db.flush()
    if all_missing:
        missing_fields = ", ".join(
            sorted(str(item["field_path"]) for item in all_missing)
        )
        raise ValueError(
            "NEEDS_CLARIFICATION: required residential program fields are "
            f"missing ({missing_fields}); no default room program was persisted."
        )

    # ── 2. Build the room program; spatial packing remains a later step ───
    # This is a structured object, not a scalar leaf: preserve bare dictionaries
    # from inline edits as well as provenanced {value: ...} inputs.
    program_fields = spec_json.get("program", {})
    dimension_overrides = normalize_room_dimension_overrides(
        program_fields.get("room_dimensions") if isinstance(program_fields, Mapping) else None
    )
    per_floor_rooms = build_residential_room_program(
        floor_count=floor_count,
        bedroom_count=bedroom_count,
        bathroom_count=bathroom_count,
        car_count=car_count,
        dimension_overrides=dimension_overrides,
    )
    layout_variant = select_layout_variant(spec_json, project.id)
    layout_intent = program_fields.get("layout_variant") if isinstance(program_fields, Mapping) else None
    explicit_wet_core = isinstance(layout_intent, Mapping) and layout_intent.get("source") == "user"
    parking_side = _extract_scalar(spec_json, "program", "parking_side")
    stair_side = _extract_scalar(spec_json, "program", "stair_side", default=None)
    if stair_side is not None and (stair_side not in ("left", "right") or not stair_plans):
        raise SiteInputError(
            "Choose a left or right stair position for a house with stairs",
            field_path="program.stair_side", values={"stair_side": stair_side, "floor_count": floor_count},
        )
    parking_integration = _extract_scalar(spec_json, "program", "parking_integration")
    open_carport_sides = parking_integration == "external"
    narrow_lot_priority = str(
        _extract_scalar(spec_json, "program", "narrow_lot_priority", default="extend_depth")
        or "extend_depth"
    )
    public_zone_partition_mode = str(
        _extract_scalar(
            spec_json,
            "program",
            "public_zone_partition_mode",
            default="living_dining_open_kitchen_closed",
        )
        or "living_dining_open_kitchen_closed"
    )
    target_house_area = _extract_float(spec_json, "program", "target_house_area_m2", default=None)
    parking_area_basis = _extract_scalar(spec_json, "program", "parking_included_in_target_area")
    if target_house_area is not None and car_count > 0 and parking_area_basis is True:
        parking_allowance = sum(room["width_m"] * room["length_m"]
                                for room in per_floor_rooms[0] if room["room_type"] == "parking")
        if parking_allowance >= target_house_area:
            raise ValueError("NEEDS_ENGINEER_INPUT: พื้นที่รวมไม่พอสำหรับทั้งตัวบ้านและที่จอดรถ")
        target_house_area -= parking_allowance
    site_selection = None
    hallway_assumption = (await db.execute(select(Assumption).where(
        Assumption.project_spec_id == project_spec.id, Assumption.field_path == "program.hallway_design"))).scalar_one_or_none()
    if hallway_assumption is not None and site_bounds is None:
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: recorded hallway design requires its declared site")
    hallway_replay_spec_id = None
    if hallway_assumption is not None:
        if previous_hallway_spec is None:
            hallway_replay_spec_id = project_spec.id
        elif select_layout_variant(previous_hallway_spec.spec_json, project.id) == layout_variant:
            hallway_replay_spec_id = previous_hallway_spec.id
    enclosed_replay = None
    if (pilot is None and site_bounds is not None and hallway_assumption is None and len(stair_plans) == 1
            and not _stair_design_is_explicit(spec_json) and not dimension_overrides
            and any((row.source_spec_id == project_spec.id or is_protected(row))
                    and (row.properties or {}).get("input_provenance", {}).get("placement_rule") == ENCLOSED_STOREYS_RULE
                    for row in existing_stairs)):
        # A locked shaft may belong to the preceding spec. Recompose the full
        # inventory including the two circulation rooms, then check the saved
        # pose, layout constraints and exact stair geometry before rebinding.
        enclosed_replay = compose_enclosed_storeys(
            per_floor_rooms, stair_plans[0], bounds=site_bounds.size, target_area=target_house_area,
            variant=layout_variant, explicit_wet_core=explicit_wet_core, parking_side=parking_side,
            parking_integration=parking_integration, narrow_lot_priority=narrow_lot_priority,
            stair_side=stair_side,
        )
    protected_source = await load_protected_program_source(db, project_id=project.id,
        program=enclosed_replay.program if enclosed_replay is not None else per_floor_rooms,
        world_origin_m=site_bounds.origin if site_bounds is not None else (0., 0.),
        stairs=existing_stairs, replay_spec_id=hallway_replay_spec_id,
        require_unlocked=pilot is not None)
    if enclosed_replay is not None and protected_source is None:
        site_selection = enclosed_replay
    elif enclosed_replay is not None and protected_source is not None and site_bounds is not None:
        stair = stair_plans[0]
        saved_stair = next((row for row in existing_stairs if row.shaft_label == stair["shaft_label"]), None)
        if (saved_stair is not None
                and enclosed_replay.stair_origin_m == (round(float(saved_stair.x_m) - site_bounds.origin[0], 4),
                                                      round(float(saved_stair.y_m) - site_bounds.origin[1], 4))
                and enclosed_replay.stair_rotation_deg == (saved_stair.properties or {}).get("stair_geometry", {}).get("rotation_deg")
                and protected_source.constraints.matches_layout(enclosed_replay.layouts)):
            site_selection = replace(enclosed_replay, program=protected_source.program)
        else:
            protected_source = await load_protected_program_source(db, project_id=project.id,
                program=per_floor_rooms, world_origin_m=site_bounds.origin, stairs=existing_stairs)
    protected_room_ids = protected_source.room_ids if protected_source is not None else frozenset()
    has_protected_source = protected_source is not None
    if pilot is not None:
        if (has_protected_source or hallway_assumption or dimension_overrides or explicit_wet_core
                or stair_side or _stair_design_is_explicit(spec_json)
                or _extract_scalar(spec_json, "program", "parking_integration", default=None) not in (None,"external")
                or site_bounds is None):
            raise reject("Retain the original plan or reconcile protected geometry and explicit layout choices.")
        site_selection = pilot_selection(pilot, per_floor_rooms, site_bounds.size,
            (site_bounds.lot_width, site_bounds.lot_depth), float(BRIEF_WALL_THICKNESS_M),
            (floor_count, bedroom_count, bathroom_count, car_count),
            _extract_scalar(spec_json, "program", "parking_side", default=None),
            (float(stair_plans[0]["width_m"]), float(stair_plans[0]["length_m"]))
            if len(stair_plans) == 1 else None,
            approved=approved_layout(spec_json, pilot))
        open_carport_sides = True
    if protected_source is not None:
        per_floor_rooms = protected_source.program
        if stair_plans and not _stair_design_is_explicit(spec_json):
            anchor = next((row for row in existing_stairs if row.shaft_label == stair_plans[0]["shaft_label"]), None)
            if anchor is not None:
                saved_geometry = (anchor.properties or {}).get("stair_geometry") or {}
                if (anchor.properties or {}).get("source_rule") != STAIR_SOLVER_ID or "rotation_deg" not in saved_geometry:
                    raise StairGeometryInputError("NEEDS_ENGINEER_RECONFIRMATION: saved stair pose has no managed source")
                stair_plans = _plan_brief_stairs(spec_json, floor_count, floor_to_floor_m,
                    default_origin_m=(float(anchor.x_m), float(anchor.y_m)),
                    default_rotation_deg=saved_geometry["rotation_deg"],
                    default_framing_allowance_mm=stair_framing_allowance_mm,
                    default_guard_allowance_mm=stair_guard_allowance_mm,
                    default_guard_post_setback_mm=stair_guard_post_setback_mm)
    existing_stairs = await _preflight_stair_rows(db, project.id, project_spec.id, stair_plans, existing=existing_stairs)
    movable_stairs = (not has_protected_source and not _stair_design_is_explicit(spec_json)
        and not any(row.status in {"confirmed", "verified"} or row.source in {"user", "engineer"}
                    for row in existing_stairs))
    if site_bounds is not None:
        origin_x, origin_y = site_bounds.origin
        width_bound, depth_bound = site_bounds.size
        profile_assumption = (await db.execute(select(Assumption).where(
            Assumption.project_spec_id == project_spec.id, Assumption.field_path == "program.room_profile"))).scalar_one_or_none()
        previous_room_count = (await db.execute(select(func.count(Room.id)).where(
            Room.project_id == project.id,
            Room.room_code.not_in([code for code, _, _ in ENCLOSED_STOREYS_CIRCULATION_ROOMS]),
        ))).scalar_one()
        expanding_program = sum(map(len, per_floor_rooms)) > previous_room_count > 0
        initial_draft_program = previous_room_count == 0 and not has_protected_source
        source_profile_id = protected_source.profile_id if protected_source is not None else "residential_preliminary"
        if hallway_assumption is not None:
            if profile_assumption is None or not profile_assumption.assumption_text.startswith("Selected "):
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: hallway record has no source profile")
            source_profile_id = profile_assumption.assumption_text.partition(":")[0].removeprefix("Selected ")
            per_floor_rooms = restore_hallway_design(per_floor_rooms, hallway_assumption.assumption_text,
                spec_id=project_spec.id, profile_id=source_profile_id)
        local_by_floor = {}
        for number in range(1, floor_count+1):
            reservations = _stair_reservations(stair_plans, number)
            if any(r.x < origin_x-1e-8 or r.y < origin_y-1e-8
                   or r.x+r.width > origin_x+width_bound+1e-8
                   or r.y+r.length > origin_y+depth_bound+1e-8 for r in reservations):
                raise SiteInputError("Explicit stair source exceeds declared layout envelope; source reconfirmation required",
                    field_path="site.stair", values=site_bounds.values())
            local_by_floor[number] = tuple(LayoutReservation(r.source_id, round(r.x-origin_x, 4),
                round(r.y-origin_y, 4), r.width, r.length) for r in reservations)
        try:
            site_selection = site_selection or select_site_room_program(per_floor_rooms, bounds=site_bounds.size,
                reservations=local_by_floor, variant=layout_variant,
                allow_compact=hallway_assumption is None and (not has_protected_source or profile_assumption is None),
                allow_hallway_extension=profile_assumption is None and (initial_draft_program or expanding_program),
                stair_plans=stair_plans, stair_world_origin_m=site_bounds.origin,
                movable_stairs=movable_stairs, allow_stair_reversal=movable_stairs,
                protected_layout=protected_source.constraints if protected_source is not None else None,
                source_profile_id=source_profile_id, parking_side=parking_side, target_house_area_m2=target_house_area,
                explicit_wet_core=explicit_wet_core,
                fit_parking_area_target=car_count > 0 and isinstance(parking_area_basis, bool),
                parking_integration=parking_integration,
                narrow_lot_priority=narrow_lot_priority,
                stair_side=stair_side,
                prefer_enclosed_two_storey=(
                    not has_protected_source
                    and not _stair_design_is_explicit(spec_json)
                    and not dimension_overrides
                ))
        except ValueError as exc:
            raise SiteInputError("Source room/stair layout cannot be proven inside declared site envelope",
                field_path="site.layout", values={**site_bounds.values(), "reason": str(exc),
                    **({"protected_layout": protected_source.constraints.evidence(),
                        "source_stairs": deepcopy(stair_plans), "source_program": deepcopy(per_floor_rooms),
                        "layout_variant": layout_variant} if protected_source is not None else {}),
                    "room_program": [{"code": row["room_code"], "width_m": row["width_m"],
                        "length_m": row["length_m"], "dimension_source": row["dimension_source"]}
                        for definitions in per_floor_rooms for row in definitions]}) from exc
        if site_selection.stair_origin_m is not None:
            sx, sy = site_selection.stair_origin_m
            if not _stair_design_is_explicit(spec_json):
                if site_selection.stair_rotation_deg is None:
                    raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: joint stair selection has no rotation source")
                stair_plans = _plan_brief_stairs(spec_json, floor_count, floor_to_floor_m,
                    default_origin_m=(round(origin_x+sx, 4), round(origin_y+sy, 4)),
                    default_rotation_deg=site_selection.stair_rotation_deg,
                    # The return flight exits toward the indoor foyer, never onto the terrace.
                    mirror_x=bool(pilot and pilot.archetype_id == HIP and not pilot.mirror_x),
                    default_framing_allowance_mm=stair_framing_allowance_mm,
                    default_guard_allowance_mm=stair_guard_allowance_mm,
                    default_guard_post_setback_mm=stair_guard_post_setback_mm)
            for plan in stair_plans:
                plan["placement_rule"] = (ENCLOSED_STOREYS_RULE if site_selection.enclosed_storeys
                    else "SCAFFOLD-PUBLIC-LANDING-JOINT-LAYOUT/1")
            existing_stairs = await _preflight_stair_rows(db, project.id, project_spec.id, stair_plans)
        per_floor_rooms = site_selection.program
        disclosure = f"Selected {site_selection.profile_id}: {site_selection.reason}. Dimensions are wall-centreline assumptions, not regulatory minima."
        if profile_assumption is None:
            db.add(Assumption(project_spec_id=project_spec.id, field_path="program.room_profile",
                assumption_text=disclosure, confidence=Decimal("0.60"), source="design_rule", status="unknown"))
        elif profile_assumption.assumption_text != disclosure and not (
                (protected_source is not None or hallway_assumption is not None)
                and profile_assumption.assumption_text.partition(":")[0] == f"Selected {site_selection.profile_id}"):
            raise SiteInputError("Recorded profile differs; new spec/reconfirmation required",
                field_path="program.room_profile", values={"recorded": profile_assumption.assumption_text, "selected": disclosure})
        if site_selection.hallway_design:
            if hallway_assumption is not None:
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: existing hallway design cannot change silently")
            db.add(Assumption(project_spec_id=project_spec.id, field_path="program.hallway_design",
                assumption_text=json.dumps({"rule": HALLWAY_EXTENSION_RULE, "source_spec_id": str(project_spec.id),
                    "profile_id": site_selection.profile_id, "rooms": site_selection.hallway_design},
                    sort_keys=True, allow_nan=False), confidence=Decimal("0.60"), source="design_rule", status="unknown"))
    elif stair_plans:
        site_selection = select_sketch_room_program(per_floor_rooms, variant=layout_variant,
            reservations={number: _stair_reservations(stair_plans, number) for number in range(1, floor_count+1)},
            stair_plans=stair_plans, movable_stairs=movable_stairs, allow_stair_reversal=movable_stairs,
            protected_layout=protected_source.constraints if protected_source is not None else None,
            parking_side=parking_side, target_house_area_m2=target_house_area, explicit_wet_core=explicit_wet_core,
            stair_side=stair_side)
        if not _stair_design_is_explicit(spec_json):
            if site_selection.stair_rotation_deg is None:
                raise StairGeometryInputError("NEEDS_ENGINEER_INPUT: joint stair selection has no rotation source")
            stair_plans = _plan_brief_stairs(spec_json, floor_count, floor_to_floor_m,
                default_origin_m=site_selection.stair_origin_m, default_rotation_deg=site_selection.stair_rotation_deg,
                default_framing_allowance_mm=stair_framing_allowance_mm,
                default_guard_allowance_mm=stair_guard_allowance_mm,
                default_guard_post_setback_mm=stair_guard_post_setback_mm)
        for plan in stair_plans:
            plan["placement_rule"] = (ENCLOSED_STOREYS_RULE if site_selection.enclosed_storeys
                else "SCAFFOLD-PUBLIC-LANDING-JOINT-SKETCH/1")
        existing_stairs = await _preflight_stair_rows(db, project.id, project_spec.id, stair_plans)
        per_floor_rooms = site_selection.program
        sketch_assumption = (await db.execute(select(Assumption).where(
            Assumption.project_spec_id == project_spec.id, Assumption.field_path == "program.sketch_layout"))).scalar_one_or_none()
        if sketch_assumption is None:
            db.add(Assumption(project_spec_id=project_spec.id, field_path="program.sketch_layout",
                assumption_text=site_selection.reason, confidence=Decimal("0.60"), source="design_rule", status="unknown"))
        elif sketch_assumption.assumption_text != site_selection.reason:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: recorded sketch extent differs; new spec required")
    for room_def in (room for floor_rooms in per_floor_rooms for room in floor_rooms):
        if room_def["dimension_source"] != "standard_preliminary":
            continue
        field_path = f"program.rooms.{room_def['room_code']}.dimensions"
        existing_assumption = await db.execute(
            select(Assumption).where(
                Assumption.project_spec_id == project_spec.id,
                Assumption.field_path == field_path,
            )
        )
        if existing_assumption.scalars().first() is None:
            db.add(
                Assumption(
                    project_spec_id=project_spec.id,
                    field_path=field_path,
                    assumption_text=(
                        f"Preliminary {room_def['room_type']} dimensions "
                        f"{room_def['width_m']}m x {room_def['length_m']}m use "
                        f"rule {room_def['dimension_rule']} and require engineer review."
                    ),
                    confidence=Decimal("0.60"),
                    source="design_rule",
                    status="unknown",
                )
            )
    await db.flush()

    floors_created = 0
    floors_updated = 0
    rooms_created = 0
    rooms_updated = 0
    rooms_preserved = 0
    source_floors: dict[int, Floor] = {}

    existing_floor_result = await db.execute(
        select(Floor).where(Floor.project_id == project.id)
    )
    for stale_floor in existing_floor_result.scalars().all():
        if stale_floor.floor_number <= floor_count:
            continue
        if stale_floor.status == "confirmed":
            raise ValueError(
                "NEEDS_ENGINEER_RECONFIRMATION: latest Brief removes confirmed "
                f"floor {stale_floor.floor_number}; no mixed-spec plan was persisted."
            )
        await db.delete(stale_floor)

    # ── 3. Create/ensure Floor rows ───────────────────────────────────────
    from app.services.muji_preliminary import frozen_defaults

    draft = frozen_defaults(spec_json)
    ffl_m = draft["levels_m"]["ffl"] if draft else 0.0
    for floor_num in range(1, floor_count + 1):
        # Idempotent lookup
        stmt = select(Floor).where(
            Floor.project_id == project.id,
            Floor.floor_number == floor_num,
        )
        result = await db.execute(stmt)
        existing_floor = result.scalars().first()

        if existing_floor is None:
            floor_name = f"Floor {floor_num}" if floor_num > 1 else "Ground Floor"
            floor = Floor(
                project_id=project.id,
                floor_number=floor_num,
                name=floor_name,
                level_z_m=Decimal(str(round(ffl_m + (floor_num - 1) * floor_to_floor_m, 3))),
                z_top_m=Decimal(str(round(ffl_m + (floor_num - 1) * floor_to_floor_m, 3))),
                slab_thickness_m=Decimal(str(round(slab_thickness_m, 3))),
                status="preliminary",
                source_spec_id=project_spec.id,
            )
            db.add(floor)
            await db.flush()
            floors_created += 1
        else:
            floor = existing_floor
            next_level = Decimal(str(round(ffl_m + (floor_num - 1) * floor_to_floor_m, 3)))
            next_slab = Decimal(str(round(slab_thickness_m, 3)))
            if floor.status != "confirmed":
                changed = False
                if floor.level_z_m != next_level:
                    floor.level_z_m = next_level
                    changed = True
                if floor.z_top_m != next_level:
                    floor.z_top_m = next_level
                    changed = True
                if floor.slab_thickness_m != next_slab:
                    floor.slab_thickness_m = next_slab
                    changed = True
                if floor.source_spec_id != project_spec.id:
                    floor.source_spec_id = project_spec.id
                    changed = True
                if changed:
                    floors_updated += 1
            else:
                confirmed_values = (
                    ("level_z_m", floor.level_z_m, next_level),
                    ("z_top_m", floor.z_top_m, next_level),
                    ("slab_thickness_m", floor.slab_thickness_m, next_slab),
                )
                conflicts = [
                    field_name
                    for field_name, current_value, next_value in confirmed_values
                    if current_value is not None and current_value != next_value
                ]
                if conflicts:
                    raise ValueError(
                        "NEEDS_ENGINEER_RECONFIRMATION: latest Brief changes "
                        f"confirmed floor {floor_num} fields ({', '.join(conflicts)})."
                    )
                floor.level_z_m = next_level
                floor.z_top_m = next_level
                floor.slab_thickness_m = next_slab
                floor.source_spec_id = project_spec.id

        source_floors[floor_num] = floor
        reservations = _stair_reservations(stair_plans, floor_num)
        local_reservations = reservations
        origin_x, origin_y = site_bounds.origin if site_bounds is not None else (0., 0.)
        if site_bounds is not None:
            width_bound, depth_bound = site_bounds.size
            if any(r.x < origin_x-1e-8 or r.y < origin_y-1e-8
                   or r.x+r.width > origin_x+width_bound+1e-8
                   or r.y+r.length > origin_y+depth_bound+1e-8 for r in reservations):
                raise SiteInputError("Explicit stair source exceeds declared layout envelope; source reconfirmation required",
                    field_path="site.stair", values=site_bounds.values())
            local_reservations = tuple(LayoutReservation(r.source_id, round(r.x-origin_x, 4),
                round(r.y-origin_y, 4), r.width, r.length) for r in reservations)
        # ── 4. Create/ensure Room rows for this floor ─────────────────────
        room_defs = (
            per_floor_rooms[floor_num - 1]
            if floor_num - 1 < len(per_floor_rooms)
            else []
        )

        layout_bounds_options: _LayoutBoundOptions = (
            {"max_row_width_m": site_bounds.size[0], "hard_bounds_m": site_bounds.size}
            if site_bounds is not None else {})
        try:
            planned_layout = site_selection.layouts[floor_num-1] if site_selection is not None else generate_layout(
                [
                    {
                        "id": uuid.uuid5(floor.id, room_def["room_code"]),
                        "name": room_def["name"],
                        "type": room_def["room_type"],
                        "width_m": room_def["width_m"],
                        "length_m": room_def["length_m"],
                        "area_m2": room_def["width_m"] * room_def["length_m"],
                    }
                    for room_def in room_defs
                ],
                floor.id,
                floor.name,
                floor.floor_number,
                variant=layout_variant,
                reservations=local_reservations,
                require_public_access=True,
                **layout_bounds_options,
            )
        except ValueError as exc:
            if site_bounds is None:
                raise
            raise SiteInputError("Source room/stair layout cannot be proven inside declared site envelope",
                field_path="site.layout", values={**site_bounds.values(), "reason": str(exc),
                    "floor_number": floor_num, "room_program": [{"code": row["room_code"],
                        "width_m": row["width_m"], "length_m": row["length_m"],
                        "dimension_source": row["dimension_source"]} for row in room_defs]}) from exc
        planned_by_name = {room.name: room for room in planned_layout.rooms}
        existing_room_result = await db.execute(
            select(Room).where(Room.floor_id == floor.id)
        )
        existing_rooms = list(existing_room_result.scalars().all())
        existing_by_code = {room.room_code: room for room in existing_rooms}
        existing_by_identity = {
            (room.name, room.room_type): room for room in existing_rooms
        }
        target_room_ids: set[uuid.UUID] = set()

        for room_def in room_defs:
            room_code: str = room_def["room_code"]
            next_width = Decimal(str(room_def["width_m"]))
            next_length = Decimal(str(room_def["length_m"]))
            next_area = (next_width*next_length).quantize(Decimal("0.01"))
            existing_room = existing_by_code.get(room_code) or existing_by_identity.get(
                (room_def["name"], room_def["room_type"])
            )

            if existing_room is not None:
                if (existing_room.id in protected_room_ids or existing_room.status in {"confirmed", "verified"}
                        or existing_room.source in {"user", "engineer"}):
                    conflicts = [
                        field_name
                        for field_name, next_value in (
                            ("name", room_def["name"]),
                            ("room_type", room_def["room_type"]),
                            ("width_m", next_width),
                            ("length_m", next_length),
                            ("area_sqm", next_area),
                        )
                        if getattr(existing_room, field_name) != next_value
                    ]
                    if conflicts:
                        raise ValueError(
                            "NEEDS_ENGINEER_RECONFIRMATION: latest Brief changes "
                            f"confirmed room {existing_room.room_code} fields "
                            f"({', '.join(conflicts)})."
                        )
                    existing_room.source_spec_id = project_spec.id
                    # ``None`` means this reconciliation is repairing the
                    # current Brief-owned geometry, not deliberately erasing
                    # the mapping-run provenance captured when the room was
                    # first materialized.
                    if source_mapping_run_id is not None:
                        existing_room.source_mapping_run_id = source_mapping_run_id
                    await _rebase_protected_room_geometry(
                        db=db,
                        room_id=existing_room.id,
                        project_spec_id=project_spec.id,
                    )
                    target_room_ids.add(existing_room.id)
                    rooms_preserved += 1
                    continue
                room = existing_room
                changed = False
                for field_name, next_value in (
                    ("name", room_def["name"]),
                    ("room_type", room_def["room_type"]),
                    ("sort_order", room_def["sort_order"]),
                    ("width_m", next_width),
                    ("length_m", next_length),
                    ("area_sqm", next_area),
                ):
                    if getattr(existing_room, field_name) != next_value:
                        setattr(existing_room, field_name, next_value)
                        changed = True
                if existing_room.source_spec_id != project_spec.id:
                    existing_room.source_spec_id = project_spec.id
                    changed = True
                if (
                    source_mapping_run_id is not None
                    and existing_room.source_mapping_run_id != source_mapping_run_id
                ):
                    existing_room.source_mapping_run_id = source_mapping_run_id
                    changed = True
                if changed:
                    rooms_updated += 1
            else:
                room = Room(
                    floor_id=floor.id,
                    project_id=project.id,
                    room_code=room_code,
                    name=room_def["name"],
                    room_type=room_def["room_type"],
                    sort_order=room_def["sort_order"],
                    width_m=next_width,
                    length_m=next_length,
                    area_sqm=next_area,
                    status="preliminary",
                    source="ai",
                    source_spec_id=project_spec.id,
                    source_mapping_run_id=source_mapping_run_id,
                )
                db.add(room)
                await db.flush()
                rooms_created += 1

            target_room_ids.add(room.id)
            planned_room = planned_by_name[room_def["name"]]
            await _upsert_rectangular_room_geometry(
                db=db,
                project=project,
                project_spec=project_spec,
                floor=floor,
                room=room,
                x=planned_room.x+origin_x,
                y=planned_room.y+origin_y,
                width=planned_room.width,
                length=planned_room.length,
                layout_variant=layout_variant,
            )

        for stale_room in existing_rooms:
            if stale_room.id in target_room_ids:
                continue
            if stale_room.status == "confirmed":
                raise ValueError(
                    "NEEDS_ENGINEER_RECONFIRMATION: latest Brief removes "
                    f"confirmed room {stale_room.room_code}; no mixed-spec "
                    "plan was persisted."
                )
            await db.delete(stale_room)
        await db.flush()

        await _assert_stair_room_clearance(db, floor, reservations)
    await db.flush()
    persisted_stairs = await _persist_stair_sources(db, project, project_spec, source_floors, stair_plans, existing_stairs)
    for floor in source_floors.values():
        await _upsert_stairwell_enclosure_walls(
            db=db,
            project=project,
            project_spec=project_spec,
            floor=floor,
            stair_sources=persisted_stairs,
        )
    from app.services.calculators.civil_v2.framing_load_path import (
        OPENING_GRID_SOURCE,
        build_framing_grid,
        opening_clearance_grid_candidates,
    )
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile

    floor_ids = [floor.id for floor in source_floors.values()]
    vertices = (await db.scalars(select(RoomBoundaryVertex).where(
        RoomBoundaryVertex.floor_id.in_(floor_ids), RoomBoundaryVertex.design_run_id.is_(None),
    ))).all()
    walls = (await db.scalars(select(WallSegment).where(
        WallSegment.floor_id.in_(floor_ids), WallSegment.design_run_id.is_(None),
    ))).all()
    framing_rooms = (await db.scalars(select(Room).where(Room.floor_id.in_(floor_ids)))).all()
    room_rows: list[dict[str, Any]] = [
        {"id": room.id, "floor_id": room.floor_id, "room_type": room.room_type}
        for room in framing_rooms
    ]
    framing_geometry: dict[str, Any] = {
        "floors": [{"id": floor.id, "floor_number": number} for number, floor in source_floors.items()],
        "rooms": room_rows,
        "boundaries": [{"room_id": vertex.room_id, "vertex_order": vertex.vertex_order,
                        "x_m": vertex.x_m, "y_m": vertex.y_m} for vertex in vertices],
        "walls": [{key: getattr(wall, key) for key in ("id", "start_x_m", "start_y_m", "end_x_m", "end_y_m")}
                  for wall in walls],
        "ancillary_geometry": {"stair_shafts": [
            {key: getattr(stair, key) for key in
             ("x_m", "y_m", "width_m", "length_m", "bottom_floor_number", "top_floor_number")}
            for stair in persisted_stairs
        ]},
    }
    policy = resolve_civil_v2_profile(project_spec.spec_json or {})["framing_policy"]
    if pilot:
        framing_geometry["pilot_layout"] = pilot.model_dump()
    base_grid = build_framing_grid(framing_geometry, policy)
    enclosed = site_selection is not None and site_selection.enclosed_storeys
    coordinate_openings = pilot is not None or (enclosed and not has_protected_source and len(persisted_stairs) == 1)
    if coordinate_openings:
        authored_grids = (await db.scalars(select(StructuralGrid).where(
            StructuralGrid.project_id == project.id, StructuralGrid.design_run_id.is_(None),
        ))).all()
        authored_columns = (await db.scalars(select(StructuralColumn).where(
            StructuralColumn.project_id == project.id, StructuralColumn.design_run_id.is_(None),
        ))).all()
        coordinate_openings = not any(is_protected(row) for row in [*authored_grids, *authored_columns])
        if pilot:
            footings = (await db.scalars(select(Footing).where(
                Footing.project_id == project.id, Footing.design_run_id.is_(None),
            ))).all()
            if not coordinate_openings or any(is_protected(row) for row in footings):
                raise reject("Existing grid, columns or footings must remain protected.")

    async def refresh_openings(candidate: FramingGrid, *, validate_only: bool) -> None:
        for floor in source_floors.values():
            coords = [(x, y) for x in candidate.x_axes for y in candidate.y_axes
                      if candidate.supports(x, y, floor.floor_number)]
            await _refresh_preliminary_floor_openings(db=db, project=project, project_spec=project_spec,
                floor=floor, layout_variant=layout_variant, assembly_resolution=assembly_resolution,
                stair_sources=persisted_stairs,
                replay_room_ids=protected_room_ids if hallway_assumption is not None else frozenset(),
                incoming_apertures=protected_source.incoming_apertures if protected_source is not None else (),
                vehicle_front_y_m=site_bounds.origin[1] if site_bounds is not None and floor.floor_number == 1 else None,
                enclosed_storeys=enclosed, open_carport_sides=open_carport_sides, site_bounds=site_bounds,
                public_zone_partition_mode=public_zone_partition_mode, framing_column_coords=coords,
                framing_column_section_m=float(policy["default_column_section_m"]),
                keep_interior_column_clearance=coordinate_openings, validate_only=validate_only)

    selected_grid = base_grid
    if coordinate_openings:
        # A moved axis can also take the place of the front door. The unmoved axis then gets its turn.
        blocked = _OpeningCirculationConflict if base_grid.unmoved is None else OpeningAssemblyInputError
        try:
            await refresh_openings(base_grid, validate_only=True)
        except blocked as original_conflict:
            # A door comes before a column on its wall line, so the axis may return to where the span rule put it.
            bases = [base_grid.unmoved, base_grid] if base_grid.unmoved is not None else [base_grid]
            options = ((base, candidate) for base in bases for candidate in (
                *([base] if base is not base_grid else []), *opening_clearance_grid_candidates(base, room_rows, policy)))
            for base, candidate in options:
                try:
                    await refresh_openings(candidate, validate_only=True)
                except blocked:
                    continue
                base_grid, selected_grid = base, candidate
                break
            else:
                raise original_conflict
    await refresh_openings(selected_grid, validate_only=False)
    # Autoflush is disabled. The roof step must see the newly inserted full-height openings.
    await db.flush()
    previous_coordination = (await db.scalars(select(Assumption).where(
        Assumption.project_spec_id == project_spec.id, Assumption.field_path == OPENING_GRID_SOURCE,
    ))).one_or_none()
    if selected_grid is not base_grid:
        record = json.dumps({
            "base_x_axes_m": base_grid.x_axes, "base_y_axes_m": base_grid.y_axes,
            "x_axes_m": selected_grid.x_axes, "y_axes_m": selected_grid.y_axes,
            "target_min_span_m": policy["target_min_span_m"],
            "target_min_deviations_m": [
                round(b - a, 4) for axes in (selected_grid.x_axes, selected_grid.y_axes)
                for a, b in zip(axes, axes[1:]) if b - a < float(policy["target_min_span_m"]) - 1e-6
            ],
            "status": "preliminary",
            "reason": "Maintain interior door and stair access with room-aligned column stacks.",
        }, sort_keys=True)
        if previous_coordination is None:
            db.add(Assumption(project_spec_id=project_spec.id, field_path=OPENING_GRID_SOURCE,
                              assumption_text=record, source="design_rule", status="unknown"))
        else:
            previous_coordination.assumption_text = record
    elif previous_coordination is not None:
        await db.delete(previous_coordination)
    await _materialize_brief_geometry(
        db,
        project,
        project_spec,
        floor_count,
        source_mapping_run_id,
        top_floor=source_floors[floor_count],
        stairs=persisted_stairs,
        pilot_grid=selected_grid if pilot else None,
    )
    if site_bounds is not None:
        await _assert_site_source_containment(db, project.id, site_bounds)
    await db.flush()
    if pilot is not None:
        from app.services.pilot_area_ledger import WALL_ORDER, measure_pilot_floor

        # Read the final persisted components after framing and opening placement.
        # A flush alone need not refresh the identity map with NUMERIC column values.
        if pilot.archetype_id == HIP:
            await db.refresh(persisted_stairs[0])
        walls = (await db.scalars(select(WallSegment).where(
            WallSegment.floor_id.in_(floor_ids), WallSegment.design_run_id.is_(None),
        ).execution_options(populate_existing=True))).all()
        vertices = (await db.scalars(select(RoomBoundaryVertex).where(
            RoomBoundaryVertex.floor_id.in_(floor_ids), RoomBoundaryVertex.design_run_id.is_(None),
        ).execution_options(populate_existing=True))).all()
        openings = (await db.scalars(select(Opening).where(
            Opening.floor_id.in_(floor_ids), Opening.design_run_id.is_(None),
        ).execution_options(populate_existing=True))).all()
        measurements = []
        for _, source_floor in sorted(source_floors.items()):
            measurements.append(measure_pilot_floor(
                source_floor,
                [r for r in framing_rooms if r.floor_id == source_floor.id],
                [v for v in vertices if v.floor_id == source_floor.id],
                [w for w in walls if w.floor_id == source_floor.id],
                [o for o in openings if o.floor_id == source_floor.id],
                stair=persisted_stairs[0] if pilot.archetype_id == HIP else None,
            ))
        config = spec_json["brief_configuration"]
        review = config["reference"]["interior_review"]
        measured_net = round(sum(m["areas_m2"]["interior"] for m in measurements), 8)
        ledger = {
            "source_spec_id": str(project_spec.id),
            "status": "derived_preliminary",
            "basis": pilot.area_policy,
            "archetype_id": pilot.archetype_id,
            "catalog_version": pilot.catalog_version,
            "catalog_target_m2": review["catalog_target_m2"],
            "net_interior_m2": measured_net,
            "shortfall_m2": round(max(0.0,review["catalog_target_m2"]-measured_net),8),
            "floors": measurements,
            **({"wall_order": WALL_ORDER} if pilot.archetype_id == MUJI else {}),
        }
        project_spec.spec_json = {**spec_json,
            "brief_configuration": {**config, "pilot_area_ledger": ledger}}
        await db.flush()
    return MaterializationSummary(
        floors_created=floors_created,
        floors_updated=floors_updated,
        rooms_created=rooms_created,
        rooms_updated=rooms_updated,
        rooms_preserved=rooms_preserved,
    )
