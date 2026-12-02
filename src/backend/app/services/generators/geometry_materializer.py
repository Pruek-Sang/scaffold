"""Source Data Materializer — loads explicit geometry into DB tables.

Construction-grade PASS requires typed source rows in the DB.
This module materializes fixture/import payloads into geometry_runtime
tables with honest status marking:
  - status="verified": all required coordinates complete
  - status="preliminary": some optional fields missing
  - status="needs_data": required coordinates absent

No row-packing, no default door/window becoming verified.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.geometry_runtime import (
    GradeBeamORM,
    RiserZone,
    RouteVertex,
    SectionLineORM,
    StairShaft,
)


# ── Status helper ──────────────────────────────────────────────────────


def _determine_status(
    required_fields: dict[str, Any],
    optional_fields: dict[str, Any] | None = None,
) -> str:
    """Determine row status based on field completeness.

    - All required fields present and non-None → "verified"
    - All required present but some optional missing → "preliminary"
    - Any required missing → "needs_data"
    """
    missing_required = [k for k, v in required_fields.items() if v is None]
    if missing_required:
        return "needs_data"
    if optional_fields:
        missing_optional = [k for k, v in optional_fields.items() if v is None]
        if missing_optional:
            return "preliminary"
    return "verified"


# ── Report container ───────────────────────────────────────────────────


@dataclass
class MaterializationReport:
    """Report from materialization run."""

    rows_created: int = 0
    rows_verified: int = 0
    rows_preliminary: int = 0
    rows_needs_data: int = 0
    table_counts: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def source_status(self) -> str:
        if self.rows_needs_data > 0:
            return "needs_data"
        if self.rows_preliminary > 0:
            return "preliminary"
        if self.rows_verified > 0:
            return "verified"
        return "needs_data"

    def _merge(self, other: MaterializationReport) -> None:
        """Merge another report into this one."""
        self.rows_created += other.rows_created
        self.rows_verified += other.rows_verified
        self.rows_preliminary += other.rows_preliminary
        self.rows_needs_data += other.rows_needs_data
        for table, count in other.table_counts.items():
            self.table_counts[table] = self.table_counts.get(table, 0) + count
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)


# ── Internal helpers ───────────────────────────────────────────────────


def _safe_dec(value: Any, default: Decimal | None = None) -> Decimal | None:
    """Convert value to Decimal, returning default on None or invalid."""
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def _safe_str(value: Any, default: str | None = None) -> str | None:
    """Convert value to string, returning default on None."""
    if value is None:
        return default
    return str(value)


def _safe_int(value: Any, default: int | None = None) -> int | None:
    """Convert value to int, returning default on None or invalid."""
    if value is None:
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


# ── Individual materializers ───────────────────────────────────────────


async def materialize_section_lines(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    payload: list[dict[str, Any]],
) -> MaterializationReport:
    """Materialize section cut lines into section_lines table.

    Payload items require: section_id, start_x_m, start_y_m, end_x_m, end_y_m.
    view_direction defaults to 'looking_east' if omitted.
    """
    report = MaterializationReport()
    rows: list[SectionLineORM] = []

    for idx, item in enumerate(payload):
        section_id = _safe_str(item.get("section_id"))
        if section_id is None:
            report.warnings.append(
                f"section_lines[{idx}]: missing section_id, skipping"
            )
            continue

        start_x = _safe_dec(item.get("start_x_m"))
        start_y = _safe_dec(item.get("start_y_m"))
        end_x = _safe_dec(item.get("end_x_m"))
        end_y = _safe_dec(item.get("end_y_m"))

        # Check required coordinates before creating row
        required_coords: dict[str, Any] = {
            "start_x_m": start_x,
            "start_y_m": start_y,
            "end_x_m": end_x,
            "end_y_m": end_y,
        }
        missing_coords = [
            k for k, v in required_coords.items()
            if v is None or (isinstance(v, Decimal) and v == Decimal("0"))
        ]
        if missing_coords:
            report.warnings.append(
                f"section_lines[{idx}]: missing required coords {missing_coords}, skipping"
            )
            continue  # DO NOT INSERT

        status = _determine_status(
            required_fields={
                "section_id": section_id,
                **required_coords,
            },
            optional_fields={
                "view_direction": _safe_str(item.get("view_direction")),
            },
        )

        view_direction = _safe_str(item.get("view_direction"), "looking_east")

        row = SectionLineORM(
            project_id=project_id,
            design_run_id=design_run_id,
            section_id=section_id,
            start_x_m=start_x or Decimal("0"),
            start_y_m=start_y or Decimal("0"),
            end_x_m=end_x or Decimal("0"),
            end_y_m=end_y or Decimal("0"),
            view_direction=view_direction,
            status=status,
            source="ai",
            properties=item.get("properties", {}),
        )
        rows.append(row)
        report.rows_created += 1
        if status == "verified":
            report.rows_verified += 1
        elif status == "preliminary":
            report.rows_preliminary += 1
        else:
            report.rows_needs_data += 1

    if rows:
        db.add_all(rows)
        await db.flush()

    report.table_counts["section_lines"] = len(rows)
    return report


async def materialize_grade_beams(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    floor_id: uuid.UUID,
    payload: list[dict[str, Any]],
    *,
    source_spec_id: uuid.UUID | None = None,
) -> MaterializationReport:
    """Materialize grade beams into grade_beams table.

    Payload items require: start_x_m, start_y_m, end_x_m, end_y_m.
    width_m, depth_m, material are optional (defaults applied if missing).
    A beam intended for New Run must be bound to its source spec and
    remain an editable source row (`design_run_id=None`).
    """
    report = MaterializationReport()
    rows: list[GradeBeamORM] = []

    for idx, item in enumerate(payload):
        start_x = _safe_dec(item.get("start_x_m"))
        start_y = _safe_dec(item.get("start_y_m"))
        end_x = _safe_dec(item.get("end_x_m"))
        end_y = _safe_dec(item.get("end_y_m"))

        # Check required coordinates before creating row
        required_coords = {
            "start_x_m": start_x,
            "start_y_m": start_y,
            "end_x_m": end_x,
            "end_y_m": end_y,
        }
        invalid_coords = [
            k for k, v in required_coords.items()
            if v is None or not v.is_finite()
        ]
        if invalid_coords:
            report.warnings.append(
                f"grade_beams[{idx}]: missing or invalid coords {invalid_coords}, skipping"
            )
            continue
        if (start_x, start_y) == (end_x, end_y):
            report.warnings.append(f"grade_beams[{idx}]: coincident endpoints, skipping")
            continue

        status = _determine_status(
            required_fields=required_coords,
            optional_fields={
                "width_m": _safe_dec(item.get("width_m")),
                "depth_m": _safe_dec(item.get("depth_m")),
                "material": _safe_str(item.get("material")),
            },
        )

        row = GradeBeamORM(
            project_id=project_id,
            design_run_id=design_run_id,
            source_spec_id=source_spec_id,
            floor_id=floor_id,
            start_x_m=start_x or Decimal("0"),
            start_y_m=start_y or Decimal("0"),
            end_x_m=end_x or Decimal("0"),
            end_y_m=end_y or Decimal("0"),
            width_m=_safe_dec(item.get("width_m"), Decimal("0.25")),
            depth_m=_safe_dec(item.get("depth_m"), Decimal("0.30")),
            material=_safe_str(item.get("material"), "reinforced_concrete"),
            status=status,
            source="ai",
            properties=item.get("properties", {}),
        )
        rows.append(row)
        report.rows_created += 1
        if status == "verified":
            report.rows_verified += 1
        elif status == "preliminary":
            report.rows_preliminary += 1
        else:
            report.rows_needs_data += 1

    if rows:
        db.add_all(rows)
        await db.flush()

    report.table_counts["grade_beams"] = len(rows)
    return report


async def materialize_stair_shafts(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    floor_id: uuid.UUID,
    payload: list[dict[str, Any]],
) -> MaterializationReport:
    """Materialize stair/elevator shafts into stair_shafts table.

    Payload items require: shaft_label, bottom_floor_number, top_floor_number,
    x_m, y_m. width_m and length_m are optional (defaults applied).
    """
    report = MaterializationReport()
    rows: list[StairShaft] = []

    for idx, item in enumerate(payload):
        shaft_label = _safe_str(item.get("shaft_label"))
        bottom_floor = _safe_int(item.get("bottom_floor_number"))
        top_floor = _safe_int(item.get("top_floor_number"))
        x_m = _safe_dec(item.get("x_m"))
        y_m = _safe_dec(item.get("y_m"))

        # Check required coordinates before creating row
        required_coords: dict[str, Any] = {
            "x_m": x_m,
            "y_m": y_m,
        }
        missing_coords = [
            k for k, v in required_coords.items()
            if v is None or (isinstance(v, Decimal) and v == Decimal("0"))
        ]
        if missing_coords:
            report.warnings.append(
                f"stair_shafts[{idx}]: missing required coords {missing_coords}, skipping"
            )
            continue  # DO NOT INSERT

        status = _determine_status(
            required_fields={
                "shaft_label": shaft_label,
                "bottom_floor_number": bottom_floor,
                "top_floor_number": top_floor,
                **required_coords,
            },
            optional_fields={
                "width_m": _safe_dec(item.get("width_m")),
                "length_m": _safe_dec(item.get("length_m")),
            },
        )

        row = StairShaft(
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            shaft_label=_safe_str(item.get("shaft_label"), ""),
            bottom_floor_number=_safe_int(item.get("bottom_floor_number"), 0),
            top_floor_number=_safe_int(item.get("top_floor_number"), 0),
            x_m=x_m or Decimal("0"),
            y_m=y_m or Decimal("0"),
            width_m=_safe_dec(item.get("width_m"), Decimal("1.2")),
            length_m=_safe_dec(item.get("length_m"), Decimal("2.5")),
            status=status,
            source="ai",
            properties=item.get("properties", {}),
        )
        rows.append(row)
        report.rows_created += 1
        if status == "verified":
            report.rows_verified += 1
        elif status == "preliminary":
            report.rows_preliminary += 1
        else:
            report.rows_needs_data += 1

    if rows:
        db.add_all(rows)
        await db.flush()

    report.table_counts["stair_shafts"] = len(rows)
    return report


async def materialize_riser_zones(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    floor_id: uuid.UUID,
    payload: list[dict[str, Any]],
) -> MaterializationReport:
    """Materialize MEP riser zones into riser_zones table.

    Payload items require: zone_label, discipline, x_m, y_m.
    Discipline must be one of: electrical, sanitary, hvac.
    width_m and depth_m are optional (defaults applied).
    """
    report = MaterializationReport()
    valid_disciplines = {"electrical", "sanitary", "hvac"}
    rows: list[RiserZone] = []

    for idx, item in enumerate(payload):
        zone_label = _safe_str(item.get("zone_label"))
        discipline = _safe_str(item.get("discipline"))
        x_m = _safe_dec(item.get("x_m"))
        y_m = _safe_dec(item.get("y_m"))

        # Validate discipline
        if discipline is not None and discipline not in valid_disciplines:
            report.warnings.append(
                f"riser_zones[{idx}]: invalid discipline '{discipline}', "
                f"expected one of {sorted(valid_disciplines)}, skipping"
            )
            continue

        # Check required coordinates before creating row
        required_coords: dict[str, Any] = {
            "x_m": x_m,
            "y_m": y_m,
        }
        missing_coords = [
            k for k, v in required_coords.items()
            if v is None or (isinstance(v, Decimal) and v == Decimal("0"))
        ]
        if missing_coords:
            report.warnings.append(
                f"riser_zones[{idx}]: missing required coords {missing_coords}, skipping"
            )
            continue  # DO NOT INSERT

        status = _determine_status(
            required_fields={
                "zone_label": zone_label,
                "discipline": discipline,
                **required_coords,
            },
            optional_fields={
                "width_m": _safe_dec(item.get("width_m")),
                "depth_m": _safe_dec(item.get("depth_m")),
            },
        )

        row = RiserZone(
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            zone_label=_safe_str(item.get("zone_label"), ""),
            discipline=_safe_str(item.get("discipline"), "electrical"),
            x_m=x_m or Decimal("0"),
            y_m=y_m or Decimal("0"),
            width_m=_safe_dec(item.get("width_m"), Decimal("0.6")),
            depth_m=_safe_dec(item.get("depth_m"), Decimal("0.4")),
            status=status,
            source="ai",
            properties=item.get("properties", {}),
        )
        rows.append(row)
        report.rows_created += 1
        if status == "verified":
            report.rows_verified += 1
        elif status == "preliminary":
            report.rows_preliminary += 1
        else:
            report.rows_needs_data += 1

    if rows:
        db.add_all(rows)
        await db.flush()

    report.table_counts["riser_zones"] = len(rows)
    return report


async def materialize_route_vertices(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    floor_id: uuid.UUID,
    payload: list[dict[str, Any]],
) -> MaterializationReport:
    """Materialize pipe route vertices into route_vertices table.

    Payload items require: pipe_route_id, role, x_m, y_m, z_m, vertex_order.
    Role must be one of: start, turn, junction, fixture, riser_up,
    riser_down, end.
    """
    report = MaterializationReport()
    valid_roles = {
        "start",
        "turn",
        "junction",
        "fixture",
        "riser_up",
        "riser_down",
        "end",
    }
    rows: list[RouteVertex] = []

    for idx, item in enumerate(payload):
        pipe_route_id_str = item.get("pipe_route_id")
        pipe_route_id: uuid.UUID | None = None
        if pipe_route_id_str is not None:
            try:
                pipe_route_id = uuid.UUID(str(pipe_route_id_str))
            except (ValueError, AttributeError):
                report.warnings.append(
                    f"route_vertices[{idx}]: invalid pipe_route_id '{pipe_route_id_str}', skipping"
                )
                continue

        role = _safe_str(item.get("role"))
        x_m = _safe_dec(item.get("x_m"))
        y_m = _safe_dec(item.get("y_m"))
        z_m = _safe_dec(item.get("z_m"))
        vertex_order = _safe_int(item.get("vertex_order"))

        # Validate role
        if role is not None and role not in valid_roles:
            report.warnings.append(
                f"route_vertices[{idx}]: invalid role '{role}', "
                f"expected one of {sorted(valid_roles)}, skipping"
            )
            continue

        # Check required coordinates before creating row
        required_coords: dict[str, Any] = {
            "x_m": x_m,
            "y_m": y_m,
            "z_m": z_m,
        }
        missing_coords = [
            k for k, v in required_coords.items()
            if v is None or (isinstance(v, Decimal) and v == Decimal("0"))
        ]
        if missing_coords:
            report.warnings.append(
                f"route_vertices[{idx}]: missing required coords {missing_coords}, skipping"
            )
            continue  # DO NOT INSERT

        status = _determine_status(
            required_fields={
                "pipe_route_id": pipe_route_id,
                "role": role,
                **required_coords,
                "vertex_order": vertex_order,
            },
        )

        row = RouteVertex(
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            pipe_route_id=pipe_route_id,
            role=_safe_str(item.get("role"), "start"),
            x_m=x_m or Decimal("0"),
            y_m=y_m or Decimal("0"),
            z_m=z_m or Decimal("0"),
            vertex_order=_safe_int(item.get("vertex_order"), 0),
            status=status,
            source="ai",
            properties=item.get("properties", {}),
        )
        rows.append(row)
        report.rows_created += 1
        if status == "verified":
            report.rows_verified += 1
        elif status == "preliminary":
            report.rows_preliminary += 1
        else:
            report.rows_needs_data += 1

    if rows:
        db.add_all(rows)
        await db.flush()

    report.table_counts["route_vertices"] = len(rows)
    return report


# ── Aggregate materializer ─────────────────────────────────────────────

# Expected keys in the full_payload dict
TABLE_KEY_MAP: dict[str, str] = {
    "section_lines": "section_lines",
    "grade_beams": "grade_beams",
    "stair_shafts": "stair_shafts",
    "riser_zones": "riser_zones",
    "route_vertices": "route_vertices",
}

# Default payload shapes (empty lists) so callers can skip tables
_DEFAULT_PAYLOAD: dict[str, list[dict[str, Any]]] = {
    "section_lines": [],
    "grade_beams": [],
    "stair_shafts": [],
    "riser_zones": [],
    "route_vertices": [],
}


async def materialize_all(
    db: AsyncSession,
    project_id: uuid.UUID,
    design_run_id: uuid.UUID | None,
    floor_id_map: dict[str, uuid.UUID],
    full_payload: dict[str, list[dict[str, Any]]] | None = None,
    *,
    source_spec_id: uuid.UUID | None = None,
) -> MaterializationReport:
    """Aggregate all individual materializers into one run.

    ``full_payload`` keys match table names:
        - "section_lines": list[dict] for materialize_section_lines
        - "grade_beams": list[dict] for materialize_grade_beams
        - "stair_shafts": list[dict] for materialize_stair_shafts
        - "riser_zones": list[dict] for materialize_riser_zones
        - "route_vertices": list[dict] for materialize_route_vertices

    ``floor_id_map`` provides floor UUIDs. If a table requires a floor_id
    and the payload does not supply one via the map, a warning is emitted
    and that table is skipped.
    ``source_spec_id`` binds imported grade beams to a New Run source spec.

    Returns a combined MaterializationReport.
    """
    combined = MaterializationReport()

    if full_payload is None:
        full_payload = {}

    # Ensure every table key exists at minimum as an empty list
    for key in _DEFAULT_PAYLOAD:
        if key not in full_payload:
            full_payload[key] = []

    # ── section_lines (no floor_id needed) ──────────────────────────
    if full_payload["section_lines"]:
        section_report = await materialize_section_lines(
            db,
            project_id=project_id,
            design_run_id=design_run_id,
            payload=full_payload["section_lines"],
        )
        combined._merge(section_report)

    # ── grade_beams ─────────────────────────────────────────────────
    floor_id = _resolve_floor_id(floor_id_map, combined, "grade_beams")
    if floor_id and full_payload["grade_beams"]:
        report = await materialize_grade_beams(
            db,
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            payload=full_payload["grade_beams"],
            source_spec_id=source_spec_id,
        )
        combined._merge(report)

    # ── stair_shafts ────────────────────────────────────────────────
    floor_id = _resolve_floor_id(floor_id_map, combined, "stair_shafts")
    if floor_id and full_payload["stair_shafts"]:
        report = await materialize_stair_shafts(
            db,
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            payload=full_payload["stair_shafts"],
        )
        combined._merge(report)

    # ── riser_zones ─────────────────────────────────────────────────
    floor_id = _resolve_floor_id(floor_id_map, combined, "riser_zones")
    if floor_id and full_payload["riser_zones"]:
        report = await materialize_riser_zones(
            db,
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            payload=full_payload["riser_zones"],
        )
        combined._merge(report)

    # ── route_vertices ──────────────────────────────────────────────
    floor_id = _resolve_floor_id(floor_id_map, combined, "route_vertices")
    if floor_id and full_payload["route_vertices"]:
        report = await materialize_route_vertices(
            db,
            project_id=project_id,
            design_run_id=design_run_id,
            floor_id=floor_id,
            payload=full_payload["route_vertices"],
        )
        combined._merge(report)

    if combined.rows_created > 0:
        await db.flush()

    return combined


def _resolve_floor_id(
    floor_id_map: dict[str, uuid.UUID],
    report: MaterializationReport,
    table_name: str,
) -> uuid.UUID | None:
    """Resolve a floor UUID from the map, defaulting to first entry.

    Emits a warning if the map is empty.
    """
    if not floor_id_map:
        report.warnings.append(
            f"{table_name}: empty floor_id_map, skipping"
        )
        return None
    # Use explicit key for the table, or fall back to first available floor
    if table_name in floor_id_map:
        return floor_id_map[table_name]
    # Fall back to any floor
    first_floor = next(iter(floor_id_map.values()), None)
    if first_floor is None:
        report.warnings.append(
            f"{table_name}: no floor_id in map, skipping"
        )
        return None
    report.warnings.append(
        f"{table_name}: using first available floor_id "
        f"(no explicit key '{table_name}' in floor_id_map)"
    )
    return first_floor


# ── Individual table materializer (convenience) ────────────────────────

# Single-table materializer map for dynamic dispatch
MATERIALIZER_MAP: dict[str, Any] = {
    "section_lines": materialize_section_lines,
    "grade_beams": materialize_grade_beams,
    "stair_shafts": materialize_stair_shafts,
    "riser_zones": materialize_riser_zones,
    "route_vertices": materialize_route_vertices,
}

__all__ = [
    "MaterializationReport",
    "materialize_section_lines",
    "materialize_grade_beams",
    "materialize_stair_shafts",
    "materialize_riser_zones",
    "materialize_route_vertices",
    "materialize_all",
]
