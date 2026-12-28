"""
Canvas Data API Routes — /api/v1/projects/{project_id}/canvas-data
===================================================================
Endpoints:
  GET /projects/{project_id}/canvas-data?run_id={optional}

Returns positioned floor layouts with room geometry for the Konva.js
frontend. Uses the layout engine to compute x/y coordinates from room
dimensions stored in the DB and calc results from the latest design run.
"""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Floor, Project, ProjectSpec, Room
from app.models.geometry_runtime import Opening, RoomBoundaryVertex, WallSegment
from app.models.run_results import CalcResult, DesignRun
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)
from app.schemas.canvas import (
    CanvasDataDTO,
    FixturePlanDTO,
    FloorLayoutDTO,
    OpeningLayoutDTO,
    RoomLayoutDTO,
    StairPlanDTO,
    WallLayoutDTO,
)
from app.services.calculators.layout_engine import (
    generate_layout,
    generate_layout_from_boundaries,
    select_layout_variant,
)
from app.services.calculators.opening_layout import (
    evaluate_circulation_connections,
    evaluate_public_circulation_connections,
    is_room_passage,
)
from app.services.architecture_snapshot import (
    ArchitectureGeometrySnapshot,
    load_architecture_geometry_snapshot,
)
from app.services.house_traits import has_template, is_multi_storey
from app.services.sanitary_fixture_bodies import body_boxes, read_layout
from app.services.geometry_selection import load_atomic_room_geometry

logger = logging.getLogger("scaffold.api.canvas")

router = APIRouter(tags=["Canvas"])


def _hip_stair(run: Any | None, floor_id: uuid.UUID) -> StairPlanDTO | None:
    if run is None:
        return None
    state = run.input_snapshot or {}
    frozen = state.get("architecture_geometry") or {}
    if not (has_template(frozen.get("pilot_layout")) and is_multi_storey(frozen)):
        return None
    from app.services.calculators.stair_access import validate_stair_access_snapshot

    def xy(vertices: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
        return [(x / 1000, y / 1000) for x, y, _z in vertices]

    try:
        validate_stair_access_snapshot(frozen)
        shaft, = frozen["ancillary_geometry"]["stair_shafts"]
        floor, = [row for row in frozen["floors"] if row["id"] == str(floor_id)]
        if (str(run.id) != frozen["design_run_id"]
                or str(run.spec_id) != shaft["source_spec_id"]
                or state["hip_plan_review"]["shaft_id"] != shaft["id"]):
            raise ValueError("stale shaft")
        g = shaft["properties"]["stair_geometry"]
        rising = floor["floor_number"] == shaft["bottom_floor_number"]
        path = xy(g["travel_path_mm"])
        return StairPlanDTO(
            shaft_id=shaft["id"], rising=rising,
            treads_m=[xy(tread["vertices_mm"]) for flight in g["flights"] for tread in flight["treads"]],
            landings_m=[xy(item["vertices_mm"]) for item in g["landings"]
                        if item["role"] == "intermediate" or abs(item["level_mm"]/1000 - floor["level_z_m"]) < 1e-7],
            path_m=path if rising else path[::-1],
            void_m=[] if rising else xy(g["upper_void_vertices_mm"]),
        )
    except (ValueError, TypeError, IndexError, KeyError, OverflowError) as exc:
        raise HTTPException(status_code=409, detail="HIP stair disagrees with frozen run") from exc


def _run_fixtures(
    run: Any | None,
    floors: Sequence[Floor | SimpleNamespace],
    rooms: Sequence[Room | SimpleNamespace],
) -> dict[str, list[FixturePlanDTO]] | None:
    """Fixtures by floor ID from the run's own record, or None when the run has no such record."""
    layout = (run.input_snapshot or {}).get("sanitary_layout") if run is not None else None
    if run is None or layout is None:
        return None
    numbers = {str(floor.id): floor.floor_number for floor in floors}
    room_floor = {str(room.id): str(room.floor_id) for room in rooms}
    placed: dict[str, list[FixturePlanDTO]] = {floor_id: [] for floor_id in numbers}
    try:
        for row in read_layout(layout, str(run.id), None):
            floor_id = room_floor[row["room_id"]]
            if numbers[floor_id] != row["floor_number"]:
                raise ValueError("fixture is on another floor than its room")
            placed[floor_id].append(FixturePlanDTO(
                fixture_id=row["fixture_id"], room_id=row["room_id"], tag=row["tag"], kind=row["kind"],
                shape_status=row["shape_status"],
                parts_m={part: (x0, y0, x1, y1) for part, (x0, y0, x1, y1), _low, _high in body_boxes(row)},
            ))
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=409, detail="Sanitary fixtures disagree with the frozen run") from exc
    return placed


def _measured_pilot(
    run: Any | None, rooms: Sequence[Room | SimpleNamespace]
) -> tuple[str, dict[str, float]] | None:
    """Attach only measurements from the selected run and its exact room inventory."""
    if run is None:
        return None
    from shapely.geometry import Polygon

    snapshot = run.input_snapshot or {}
    frozen = snapshot.get("architecture_geometry") or {}
    pilot = frozen.get("pilot_layout")
    try:
        config = snapshot.get("brief_configuration") or {}
        if pilot is None and "pilot_area_ledger" not in config:
            return None
        ledger = config["pilot_area_ledger"]
        by_room = {str(r.id): str(r.floor_id) for r in rooms}
        measured: dict[str, float] = {}
        if (
            not pilot
            or config["pilot_layout"] != pilot
            or type(pilot["mirror_x"]) is not bool
            or frozen["design_run_id"] != str(run.id)
            or frozen["spec_id"] != str(run.spec_id)
            or ledger["source_spec_id"] != str(run.spec_id)
            or ledger["archetype_id"] != pilot["archetype_id"]
            or ledger["catalog_version"] != pilot["catalog_version"]
            or ledger["basis"] != pilot["area_policy"]
            or len(by_room) != len(rooms)
            or not by_room
        ):
            raise ValueError("pilot identity")
        seen_floors: set[str] = set()
        for floor in ledger["floors"]:
            floor_id = floor["floor_id"]
            if floor_id in seen_floors or not floor["rooms"]:
                raise ValueError("floor inventory")
            seen_floors.add(floor_id)
            for row in floor["rooms"]:
                identity = row["room_id"]
                area = row["net_m2"]
                if (
                    identity in measured
                    or by_room[identity] != floor_id
                    or type(area) not in (int, float)
                    or not math.isfinite(area)
                    or area <= 0
                ):
                    raise ValueError("room measurement")
                clear = Polygon(row["clear_polygon_m"])
                if not clear.is_valid or round(clear.area, 8) != area:
                    raise ValueError("net polygon mismatch")
                measured[identity] = area
        if measured.keys() != by_room.keys():
            raise ValueError("room inventory")
        hand = "mirror_x" if pilot["mirror_x"] else "original"
        return f"{pilot['archetype_id']}:{hand}", measured
    except (TypeError, KeyError, ValueError, IndexError, OverflowError) as exc:
        raise HTTPException(status_code=409, detail="Pilot area ledger disagrees with the frozen run") from exc


def _required_geometry_source_spec_id(
    source_spec_id: uuid.UUID | None,
    *,
    entity_kind: str,
    entity_id: uuid.UUID,
) -> uuid.UUID:
    if source_spec_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Canvas {entity_kind} {entity_id} has no source_spec_id; "
                "regenerate geometry from the active brief before previewing it"
            ),
        )
    return source_spec_id


@router.get(
    "/projects/{project_id}/canvas-data",
    response_model=CanvasDataDTO,
    summary="Get canvas layout data for a project",
    description=(
        "Returns positioned floor layouts with room geometry. "
        "If run_id is provided, uses calc results from that run; "
        "otherwise uses the latest completed design run."
    ),
)
async def get_canvas_data(
    run_id: uuid.UUID | None = Query(
        default=None, description="Optional: specific design run to use"
    ),
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CanvasDataDTO:
    """Get positioned floor layouts for the Konva.js frontend.

    Merges DB rooms geometry (width_m, length_m) with calc results
    (calculated area_m2) and runs the layout engine for x/y coordinates.
    """
    project_id = project.id

    # ── 2. Load floors ───────────────────────────────────────────────────
    # Floor/room inventory is loaded only after the requested spec is selected.

    # ── 3. Load rooms ────────────────────────────────────────────────────
    # ── 4. Determine target design run ───────────────────────────────────
    target_run: Any | None = None
    spec_version: int = 1
    selected_spec: ProjectSpec | None = None

    # Both selection paths project only the frozen canvas keys, avoiding transfer
    # of large BOQ/price tables or calculation summaries inside input_snapshot.
    run_query = select(
        DesignRun.id,
        DesignRun.spec_id,
        DesignRun.status,
        func.jsonb_build_object(
            "architecture_geometry", DesignRun.input_snapshot["architecture_geometry"],
            "civil_method_version", DesignRun.input_snapshot["civil_method_version"],
            "hip_plan_review", DesignRun.input_snapshot["hip_plan_review"],
            "sanitary_layout", DesignRun.input_snapshot["sanitary_layout"],
            "brief_configuration", DesignRun.input_snapshot["brief_configuration"],
        ).label("input_snapshot"),
    )
    if run_id is not None:
        run_stmt = run_query.where(
            DesignRun.id == run_id,
            DesignRun.project_id == project_id,
        )
        run_result = await db.execute(run_stmt)
        target_run = run_result.first()
        if target_run is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"DesignRun {run_id} not found",
            )
        if target_run.status != "completed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"DesignRun {run_id} is {target_run.status}; "
                    "Canvas requires a completed run"
                ),
            )
        spec_result = await db.execute(
            select(ProjectSpec).where(
                ProjectSpec.id == target_run.spec_id,
                ProjectSpec.project_id == project_id,
            )
        )
        selected_spec = spec_result.scalars().first()
        if selected_spec is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"DesignRun {run_id} has no resolvable project spec",
            )
        spec_version = selected_spec.version
    else:
        # Get latest completed design run for the current latest spec.  A spec
        # revision must not leave Canvas showing a stale completed run.
        latest_spec_stmt = (
            select(ProjectSpec)
            .where(ProjectSpec.project_id == project_id)
            .where(ProjectSpec.is_latest.is_(True))
            .order_by(ProjectSpec.version.desc())
            .limit(1)
        )
        latest_spec_result = await db.execute(latest_spec_stmt)
        latest_spec = latest_spec_result.scalars().first()
        selected_spec = latest_spec
        if latest_spec is not None:
            spec_version = latest_spec.version
        latest_stmt = (
            run_query
            .where(DesignRun.project_id == project_id)
            .where(DesignRun.status == "completed")
            .order_by(desc(DesignRun.created_at))
            .limit(1)
        )
        if latest_spec is not None:
            latest_result = await db.execute(
                latest_stmt.where(DesignRun.spec_id == latest_spec.id)
            )
            target_run = latest_result.first()

    if selected_spec is None:
        return CanvasDataDTO(
            project_id=project.id,
            project_name=project.name,
            floors=[],
            spec_version=spec_version,
            run_id=target_run.id if target_run is not None else None,
        )

    run_geometry_snapshot: ArchitectureGeometrySnapshot | None = None
    if target_run is not None:
        try:
            run_geometry_snapshot = load_architecture_geometry_snapshot(
                target_run.input_snapshot,
                project_id=project_id,
                spec_id=selected_spec.id,
                design_run_id=target_run.id,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Design-run architecture snapshot is invalid: {exc}",
            ) from exc
        if run_geometry_snapshot is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Design run has no immutable architecture snapshot; "
                    "create a new design run from the active Brief"
                ),
            )

    floors: list[Floor | SimpleNamespace]
    rooms: list[Room | SimpleNamespace]
    if run_geometry_snapshot is not None:
        floors = list(run_geometry_snapshot.floors)
        rooms = list(run_geometry_snapshot.rooms)
    else:
        floors_result = await db.execute(
            select(Floor)
            .where(
                Floor.project_id == project_id,
                Floor.source_spec_id == selected_spec.id,
            )
            .order_by(Floor.floor_number)
        )
        floors = list(floors_result.scalars().all())
        rooms_result = await db.execute(
            select(Room)
            .where(
                Room.project_id == project_id,
                Room.source_spec_id == selected_spec.id,
            )
            .order_by(Room.sort_order)
        )
        rooms = list(rooms_result.scalars().all())

    if not floors:
        return CanvasDataDTO(
            project_id=project.id,
            project_name=project.name,
            floors=[],
            spec_version=selected_spec.version,
            run_id=target_run.id if target_run is not None else None,
        )

    # ── 5. Load calc results (architecture discipline) for area data ─────
    calc_area_map: dict[str, float] = {}  # room name → area_m2
    calc_rooms: list[dict[str, Any]] = []

    if target_run is not None:
        # Reuse the project-scoped spec above and fetch only the room array.
        calc_stmt = (
            select(CalcResult.output_data["rooms"])
            .where(CalcResult.design_run_id == target_run.id)
            .where(CalcResult.discipline == "architecture")
            .limit(1)
        )
        calc_rooms = (await db.execute(calc_stmt)).scalars().first() or []
        for r in calc_rooms:
            rname = str(r.get("name", ""))
            area = float(r.get("area_m2", 0.0))
            if rname:
                calc_area_map[rname] = area

    # ── 6. Merge DB rooms with calc results and build floor layouts ──────
    boundary_rows: Sequence[RoomBoundaryVertex | SimpleNamespace]
    wall_rows: Sequence[WallSegment | SimpleNamespace]
    opening_rows: Sequence[Opening | SimpleNamespace]
    if run_geometry_snapshot is not None:
        boundary_rows = run_geometry_snapshot.boundaries
        wall_rows = run_geometry_snapshot.walls
        opening_rows = run_geometry_snapshot.openings
        lineage_by_room = run_geometry_snapshot.lineage_by_room
    else:
        geometry_selection = await load_atomic_room_geometry(
            db,
            project_id=project_id,
            spec_id=selected_spec.id,
            design_run_id=target_run.id if target_run is not None else None,
            room_ids=[room.id for room in rooms],
        )
        boundary_rows = geometry_selection.boundaries
        wall_rows = geometry_selection.walls
        opening_rows = geometry_selection.openings
        lineage_by_room = geometry_selection.lineage_by_room
    boundaries_by_room: dict[str, list[tuple[float, float]]] = {}
    for vertex in boundary_rows:
        boundaries_by_room.setdefault(str(vertex.room_id), []).append(
            (float(vertex.x_m), float(vertex.y_m))
        )

    walls_by_floor: dict[uuid.UUID, list[WallSegment | SimpleNamespace]] = {
        f.id: [] for f in floors
    }
    for wall in wall_rows:
        walls_by_floor.setdefault(wall.floor_id, []).append(wall)
    openings_by_floor: dict[uuid.UUID, list[Opening | SimpleNamespace]] = {
        f.id: [] for f in floors
    }
    for opening in opening_rows:
        openings_by_floor.setdefault(opening.floor_id, []).append(opening)
    layout_variant = select_layout_variant(
        selected_spec.spec_json if selected_spec is not None else {},
        project_id,
    )

    measured = _measured_pilot(target_run, rooms)
    fixtures_by_floor = _run_fixtures(target_run, floors, rooms)
    floor_layouts: list[FloorLayoutDTO] = []

    # Build a lookup: floor_id → list of room dicts
    floor_rooms_map: dict[uuid.UUID, list[dict[str, Any]]] = {f.id: [] for f in floors}

    for room in rooms:
        width_m = float(room.width_m) if room.width_m is not None else 0.0
        length_m = float(room.length_m) if room.length_m is not None else 0.0
        area_m2 = float(room.area_sqm) if room.area_sqm is not None else 0.0
        dimension_source = "persisted_room"

        # Run calculations may refine the materialized dimensions, but the
        # renderer never manufactures dimensions when both sources are absent.
        for cr in calc_rooms:
            if cr.get("name") == room.name:
                calc_w = float(cr.get("width_m", 0.0))
                calc_l = float(cr.get("length_m", 0.0))
                if calc_w > 0:
                    width_m = calc_w
                if calc_l > 0:
                    length_m = calc_l
                if calc_w > 0 or calc_l > 0:
                    dimension_source = "run_calculation"
                break

        boundary_points = boundaries_by_room.get(str(room.id), [])
        if (width_m <= 0 or length_m <= 0) and len(boundary_points) >= 3:
            xs = [point[0] for point in boundary_points]
            ys = [point[1] for point in boundary_points]
            width_m = max(xs) - min(xs)
            length_m = max(ys) - min(ys)
            signed_area = sum(
                (x1 * y2) - (x2 * y1)
                for (x1, y1), (x2, y2) in zip(
                    boundary_points,
                    boundary_points[1:] + boundary_points[:1],
                    strict=True,
                )
            ) / 2.0
            area_m2 = abs(signed_area)
            dimension_source = "persisted_boundary"

        if width_m <= 0 or length_m <= 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Room {room.id} ({room.name}) has no positive source "
                    "dimensions or persisted boundary for this spec"
                ),
            )

        calc_area = calc_area_map.get(room.name, 0.0)
        if calc_area > 0:
            area_m2 = calc_area
        elif area_m2 <= 0:
            area_m2 = width_m * length_m

        room_dict: dict[str, Any] = {
            "id": room.id,
            "room_code": room.room_code,
            "name": room.name,
            "width_m": round(width_m, 2),
            "length_m": round(length_m, 2),
            "area_m2": round(area_m2, 2),
            "type": room.room_type,
            "source_spec_id": room.source_spec_id,
            "source_status": room.status,
            "dimension_source": dimension_source,
        }

        if room.floor_id in floor_rooms_map:
            floor_rooms_map[room.floor_id].append(room_dict)
        else:
            floor_rooms_map[room.floor_id] = [room_dict]

    # Generate layout for each floor
    for floor in floors:
        floor_rooms = floor_rooms_map.get(floor.id, [])
        floor_openings = openings_by_floor.get(floor.id, [])
        circulation = evaluate_circulation_connections(
            [room["id"] for room in floor_rooms],
            [
                (opening.room_id, opening.connects_to_room_id)
                for opening in floor_openings
                if is_room_passage(opening.opening_type, opening.opening_subtype)
                and opening.connects_to_room_id is not None
            ],
        )

        public_access = evaluate_public_circulation_connections(
            {room["id"]: str(room["type"]) for room in floor_rooms},
            [(opening.room_id, opening.connects_to_room_id) for opening in floor_openings
             if is_room_passage(opening.opening_type, opening.opening_subtype)], floor_number=floor.floor_number,
        )
        circulation_status = public_access.status if circulation.status == "complete" else circulation.status

        if not floor_rooms:
            # Empty floor — still emit a layout with 0 rooms
            floor_layouts.append(
                FloorLayoutDTO(
                    floor_id=floor.id,
                    floor_name=floor.name,
                    floor_number=floor.floor_number,
                    rooms=[],
                    wall_segments=[],
                    openings=[],
                    total_width=0.0,
                    total_length=0.0,
                    origin_x=0.0,
                    origin_y=0.0,
                    layout_variant=layout_variant,
                    layout_source_status="empty",
                    geometry_lineage_status="empty",
                    circulation_status=circulation_status,
                    public_access_status=public_access.status,
                    public_access_blocked_room_ids=list(public_access.blocked_room_ids),
                    circulation_room_count=circulation.room_count,
                    circulation_connected_room_count=(
                        circulation.connected_room_count
                    ),
                    circulation_component_count=circulation.component_count,
                )
            )
            continue

        has_complete_boundaries = all(
            len(boundaries_by_room.get(str(room["id"]), [])) >= 3
            for room in floor_rooms
        )
        if has_complete_boundaries:
            floor_layout = generate_layout_from_boundaries(
                rooms=floor_rooms,
                boundary_vertices_by_room=boundaries_by_room,
                floor_id=floor.id,
                floor_name=floor.name,
                floor_number=floor.floor_number,
                variant=layout_variant,
            )
        else:
            logger.warning(
                "Canvas fallback layout: project=%s floor=%s missing persisted boundaries",
                project_id,
                floor.id,
            )
            floor_layout = generate_layout(
                rooms=floor_rooms,
                floor_id=floor.id,
                floor_name=floor.name,
                floor_number=floor.floor_number,
                variant=layout_variant,
            )

        floor_lineages = {
            lineage_by_room.get(room["id"], "incomplete") for room in floor_rooms
        }
        if floor_lineages == {"run_snapshot"}:
            # ``run_snapshot`` is the persistence provenance. The public Canvas
            # contract names the same complete, atomic run-owned geometry
            # ``run_scoped`` so the UI does not treat valid snapshot geometry
            # as incomplete.
            floor_lineage_status = "run_scoped"
        elif floor_lineages == {"run_scoped"}:
            floor_lineage_status = "run_scoped"
        elif floor_lineages == {"baseline_room_unit"}:
            floor_lineage_status = "baseline_room_units"
        elif "incomplete" in floor_lineages:
            floor_lineage_status = "incomplete"
        else:
            floor_lineage_status = "mixed_atomic_room_units"
        origin_x = min((room.x for room in floor_layout.rooms), default=0.0)
        origin_y = min((room.y for room in floor_layout.rooms), default=0.0)
        source_room_by_id = {room["id"]: room for room in floor_rooms}

        floor_layouts.append(
            FloorLayoutDTO(
                floor_id=floor_layout.floor_id,
                floor_name=floor_layout.floor_name,
                floor_number=floor_layout.floor_number,
                rooms=[
                    RoomLayoutDTO(
                        room_id=r.room_id,
                        room_code=(
                            source_room_by_id[r.room_id].get("room_code")
                            if measured
                            else None
                        ),
                        name=r.name,
                        x=r.x,
                        y=r.y,
                        width=r.width,
                        length=r.length,
                        area_m2=r.area_m2,
                        net_area_m2=measured[1][str(r.room_id)] if measured else None,
                        room_type=r.room_type,
                        source_spec_id=source_room_by_id[r.room_id][
                            "source_spec_id"
                        ],
                        design_run_id=(
                            target_run.id if target_run is not None else None
                        ),
                        source_status=source_room_by_id[r.room_id][
                            "source_status"
                        ],
                        geometry_lineage_status=(
                            "run_scoped"
                            if lineage_by_room.get(r.room_id) == "run_snapshot"
                            else lineage_by_room.get(r.room_id, "incomplete")
                        ),
                        dimension_source=source_room_by_id[r.room_id][
                            "dimension_source"
                        ],
                    )
                    for r in floor_layout.rooms
                ],
                wall_segments=[
                    WallLayoutDTO(
                        wall_segment_id=wall.id,
                        room_id=wall.room_id,
                        start_x=float(wall.start_x_m),
                        start_y=float(wall.start_y_m),
                        end_x=float(wall.end_x_m),
                        end_y=float(wall.end_y_m),
                        thickness_m=float(wall.thickness_m),
                        height_m=float(wall.height_m),
                        wall_type_code=wall.wall_type_code,
                        is_exterior=wall.is_exterior,
                        is_structural=wall.is_structural,
                        adjacent_wall_segment_id=wall.adjacent_wall_segment_id,
                        source=wall.source,
                        status=wall.status,
                        confidence=(
                            float(wall.confidence)
                            if wall.confidence is not None
                            else None
                        ),
                        source_spec_id=_required_geometry_source_spec_id(
                            wall.source_spec_id,
                            entity_kind="wall",
                            entity_id=wall.id,
                        ),
                        design_run_id=wall.design_run_id,
                    )
                    for wall in walls_by_floor.get(floor.id, [])
                ],
                openings=[
                    OpeningLayoutDTO(
                        opening_id=opening.id,
                        wall_segment_id=opening.wall_segment_id,
                        room_id=opening.room_id,
                        opening_type=opening.opening_type,
                        opening_subtype=opening.opening_subtype,
                        width_m=float(opening.width_m),
                        height_m=float(opening.height_m),
                        sill_height_m=float(opening.sill_height_m),
                        position_along_wall_m=float(opening.position_along_wall_m),
                        swing_direction=opening.swing_direction,
                        swing_side=opening.swing_side,
                        connects_to_room_id=opening.connects_to_room_id,
                        source=opening.source,
                        status=opening.status,
                        confidence=(
                            float(opening.confidence)
                            if opening.confidence is not None
                            else None
                        ),
                        source_spec_id=_required_geometry_source_spec_id(
                            opening.source_spec_id,
                            entity_kind="opening",
                            entity_id=opening.id,
                        ),
                        design_run_id=opening.design_run_id,
                    )
                    for opening in floor_openings
                ],
                total_width=floor_layout.total_width,
                total_length=floor_layout.total_length,
                origin_x=round(origin_x, 4),
                origin_y=round(origin_y, 4),
                fixtures=fixtures_by_floor[str(floor.id)] if fixtures_by_floor is not None else None,
                stair=_hip_stair(target_run, floor_layout.floor_id) if measured else None,
                layout_variant=measured[0] if measured else floor_layout.layout_variant,
                layout_source_status=floor_layout.source_status,
                geometry_lineage_status=floor_lineage_status,
                circulation_status=circulation_status,
                public_access_status=public_access.status,
                public_access_blocked_room_ids=list(public_access.blocked_room_ids),
                circulation_room_count=circulation.room_count,
                circulation_connected_room_count=circulation.connected_room_count,
                circulation_component_count=circulation.component_count,
            )
        )

    return CanvasDataDTO(
        project_id=project.id,
        project_name=project.name,
        floors=floor_layouts,
        spec_version=spec_version,
        run_id=target_run.id if target_run else None,
        is_latest=selected_spec.is_latest,
    )
