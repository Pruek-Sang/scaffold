"""Persist design-run MEP calculation rows for source-consistent documents."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Sequence

from shapely.geometry import box
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bim_core import Floor, Room
from app.models.discipline import (
    ElectricalCircuit,
    ElectricalCircuitLoad,
    ElectricalLoad,
    PlumbingFixture,
    PlumbingSegment,
)
from app.models.geometry_runtime import (
    ElectricalDevicePlacement,
    PlumbingFixturePlacement,
    RoomBoundaryVertex,
)
from app.models.run_results import DesignRun
from app.services.electrical_placement_model import (
    ElectricalPlacementModel,
    build_electrical_placement_model,
    structural_columns_by_floor,
)
from app.services.generators.base import GeneratorInput
from app.services.house_traits import has_template, is_multi_storey
from app.services.mep_design_basis import sanitary_axis_digest, sanitary_elevation_evidence
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModel,
    SanitarySegment,
    build_sanitary_route_model,
)


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _room_for_record(record: dict[str, Any], rooms: Sequence[Room]) -> Room:
    room_by_id = {str(room.id): room for room in rooms}
    for room_id in record.get("room_ids", []):
        if str(room_id) in room_by_id:
            return room_by_id[str(room_id)]
    direct = record.get("room_id")
    if direct is not None and str(direct) in room_by_id:
        return room_by_id[str(direct)]
    floor_number = int(record.get("floor_number", 1) or 1)
    for room in rooms:
        if room.floor and int(room.floor.floor_number) == floor_number:
            return room
    if not rooms:
        raise ValueError("MEP materialization requires at least one persisted room.")
    return rooms[0]


def _electrical_owner(record: dict[str, Any], rooms: Sequence[Room]) -> tuple[uuid.UUID | None, uuid.UUID]:
    """Resolve real room/floor association without borrowing an arbitrary Room."""
    locations = record.get("spatial_placements")
    if locations:
        floor_ids = {str(row["floor_id"]) for row in locations}
        available = {str(room.floor_id) for room in rooms}
        if (len(floor_ids) != 1 or not floor_ids <= available or record.get("room_ids")
                or record.get("device_counts_by_room")):
            raise ValueError("ELECTRICAL_SPATIAL_OWNERSHIP_CONFLICT")
        return None, uuid.UUID(next(iter(floor_ids)))
    identities = list(dict.fromkeys(str(value) for value in record.get("room_ids", [])))
    direct = record.get("room_id")
    if not identities and direct is not None:
        identities = [str(direct)]
    room_by_id = {str(room.id): room for room in rooms}
    if identities:
        if any(identity not in room_by_id for identity in identities):
            raise ValueError("ELECTRICAL_ROOM_SOURCE_NEEDS_DATA")
        selected = [room_by_id[identity] for identity in identities]
        floors = {room.floor_id for room in selected}
        if len(floors) != 1:
            raise ValueError("ELECTRICAL_MIXED_FLOOR_OWNERSHIP")
        return selected[0].id if len(selected) == 1 else None, next(iter(floors))
    raise ValueError("NEEDS_ENGINEER_INPUT: ELECTRICAL_SPATIAL_OWNER_NEEDS_DATA: "
                     "select an actual room or floor placement for "
                     f"{record.get('type', 'electrical equipment')}; no arbitrary owner assigned")


def _segment_length(points: list[tuple[float, float]]) -> float:
    return float(
        sum(
            math.hypot(end[0] - start[0], end[1] - start[1])
            for start, end in zip(points, points[1:], strict=False)
        )
    )


def _sanitary_segment_geometry(
    segment: SanitarySegment,
) -> tuple[list[dict[str, float]], float, str]:
    """Persist source geometry separately from any installed/procurement claim."""
    if segment.elevations_m and len(segment.elevations_m) != len(segment.points):
        raise ValueError(f"Sanitary route {segment.segment_id}: elevation/vertex count mismatch")
    points: list[dict[str, float]] = []
    for index, (x, y) in enumerate(segment.points):
        point = {"x_m": x, "y_m": y}
        elevation = segment.elevations_m[index] if segment.elevations_m else None
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError(f"Sanitary route {segment.segment_id}: invalid coordinates")
        if elevation is not None:
            if isinstance(elevation, bool) or not math.isfinite(elevation):
                raise ValueError(f"Sanitary route {segment.segment_id}: invalid elevation")
            point["z_m"] = elevation
        points.append(point)
    if segment.elevations_m and all(z is not None for z in segment.elevations_m):
        xyz = [(point["x_m"], point["y_m"], point["z_m"]) for point in points]
        length = sum(math.dist(start, end) for start, end in zip(xyz, xyz[1:], strict=False))
        return points, length, "source_xyz_centerline"
    # An interfloor symbol contains a drafting jog. Keep the path in the geometry
    # ledger, but never issue its stroke length as a pipe measurement.
    basis = "schematic_riser" if segment.is_interfloor_riser else "plan_projection_only"
    return points, _segment_length(segment.points), basis


def _slope_percent(label: str | None) -> float | None:
    if not isinstance(label, str) or not label:
        return None
    try:
        if ":" in label:
            rise, run = map(float, label.split(":"))
            if not (math.isfinite(rise) and math.isfinite(run) and rise > 0 and run > 0):
                return None
            value = rise / run * 100.0
        else:
            value = float(label.strip().removesuffix("%"))
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def _grade_review(segment: SanitarySegment, points: list[dict[str, float]], basis: str) -> str:
    """Screen the stated grade on each flow leg. Never infer an invert from nominal diameter."""
    if basis == "schematic_riser":
        return "schematic"
    if segment.system_class not in ("drain", "soil", "waste"):
        return "not_applicable"
    if len(points) < 2 or not any("z_m" in p for p in points):
        return "needs_elevations"
    if segment.is_interfloor_riser and segment.system_class == "soil" and basis == "source_xyz_centerline":
        return "vertical" if all(a["x_m"] == b["x_m"] and a["y_m"] == b["y_m"] and a["z_m"] > b["z_m"]
                                 for a, b in zip(points, points[1:])) else "needs_geometry"
    if segment.direction_label.strip().casefold() not in {"toward stack", "toward main stack", "toward septic/tank"}:
        return "needs_direction"
    required = _slope_percent(segment.slope_label)
    grades: list[float] = []
    incomplete = False
    for a, b in zip(points, points[1:], strict=False):
        if "z_m" not in a or "z_m" not in b:
            incomplete = True
            continue
        length = math.hypot(b["x_m"] - a["x_m"], b["y_m"] - a["y_m"])
        drop = a["z_m"] - b["z_m"]
        if drop < 0:
            return "reverse"
        if length:
            grades.append(100 * drop / length)
        elif not drop:
            return "needs_geometry"
    if grades and required is not None and min(grades) < required and not math.isclose(
        min(grades), required, rel_tol=1e-9,
    ):
        return "below_slope"
    if incomplete:
        return "needs_elevations"
    if not grades:
        return "vertical"
    return "needs_slope" if required is None else "consistent"


def _panel_route_review(
    points: list[dict[str, float]], basis: str, service_panel: dict[str, Any] | None,
) -> str:
    """Axis screening only. This does not certify a physical envelope or clearance."""
    from shapely.geometry import LineString, Point, Polygon

    if basis == "schematic_riser":
        return "schematic"
    placement = (service_panel or {}).get("placement_review") or {}
    if "cabinet_xy_m" not in placement:
        return "needs_panel"
    if len(points) < 2:
        return "needs_geometry"
    cabinet = Polygon(placement["cabinet_xy_m"])
    work = Polygon(placement["working_xy_m"])
    hits: set[str] = set()
    for a, b in zip(points, points[1:], strict=False):
        start, end = (a["x_m"], a["y_m"]), (b["x_m"], b["y_m"])
        path = Point(start) if start == end else LineString([start, end])
        if path.intersects(work):
            hits.add("work_area_projection")
        clipped = path.intersection(cabinet)
        if clipped.is_empty:
            continue
        if "z_m" not in a or "z_m" not in b:
            hits.add("needs_z_over_panel")
            continue
        levels = [a["z_m"], b["z_m"]]
        if start != end:
            levels = [a["z_m"] + (b["z_m"] - a["z_m"]) * path.project(Point(x, y), normalized=True)
                      for x, y in clipped.coords]
        if min(levels) > placement["top_z_m"]:
            hits.add("axis_above")
        elif max(levels) < placement["bottom_z_m"]:
            hits.add("axis_below")
        else:
            hits.add("axis_intersects")
    for issue in ("axis_intersects", "needs_z_over_panel", "axis_above", "work_area_projection", "axis_below"):
        if issue in hits:
            return issue
    return "outside_projection"


def _lineage(
    *,
    design_basis_hash: str,
    source_model_hash: str,
) -> dict[str, Any]:
    return {
        "design_basis_hash": design_basis_hash,
        "source_model_hash": source_model_hash,
        "requires_engineer_signoff": True,
        "engineer_signoff_status": "pending",
    }


def _room_payload(
    rooms: Sequence[Room],
    room_boundary_vertices: Sequence[RoomBoundaryVertex] = (),
) -> list[dict[str, Any]]:
    """Build sanitary input from the selected design geometry, not room order.

    Brief materialization may keep the authoritative boundary rows on the
    baseline geometry set while a design run is being calculated. The caller
    supplies the geometry-selection result so this materializer never looks up
    a stale project-wide row and never substitutes an arbitrary room index when
    persisted coordinates exist.
    """
    vertices_by_room: dict[str, list[RoomBoundaryVertex]] = {}
    for vertex in room_boundary_vertices:
        vertices_by_room.setdefault(str(vertex.room_id), []).append(vertex)

    payload: list[dict[str, Any]] = []
    for room in rooms:
        vertices = sorted(
            vertices_by_room.get(str(room.id), []),
            key=lambda vertex: int(getattr(vertex, "vertex_order", 0)),
        )
        source_ref: dict[str, Any] = {
            "source_id": str(room.id),
            "source_table": "bim.rooms",
            "source_status": "derived_preliminary",
        }
        entry: dict[str, Any] = {
            "id": str(room.id),
            "floor_id": str(room.floor_id),
            "room_code": room.room_code,
            "name": room.name,
            "type": room.room_type,
            "floor_number": int(room.floor.floor_number) if room.floor else 1,
            "width": float(room.width_m) if room.width_m is not None else None,
            "length": float(room.length_m) if room.length_m is not None else None,
            "area_sqm": float(room.area_sqm) if room.area_sqm is not None else None,
        }
        if vertices:
            x_values = [float(vertex.x_m) for vertex in vertices]
            y_values = [float(vertex.y_m) for vertex in vertices]
            min_x, max_x = min(x_values), max(x_values)
            min_y, max_y = min(y_values), max(y_values)
            geometry_width = max_x - min_x
            geometry_length = max_y - min_y
            entry.update(
                {
                    "x_m": min_x,
                    "y_m": min_y,
                    "boundary_points": [
                        {"x_m": float(vertex.x_m), "y_m": float(vertex.y_m)}
                        for vertex in vertices
                    ],
                }
            )
            if geometry_width > 0:
                entry["width"] = geometry_width
            if geometry_length > 0:
                entry["length"] = geometry_length
            source_ref = {
                "source_id": str(room.id),
                "source_table": "bim.room_boundary_vertices",
                "source_status": str(vertices[0].status or "derived_preliminary"),
            }
        entry["source_ref"] = source_ref
        payload.append(entry)
    return payload


async def read_electrical_coordination(db: AsyncSession, design_run_id: uuid.UUID) -> list[dict[str, Any]]:
    """Freeze the same typed instances used by the plan exports for the IFC writer."""
    query = (
        select(ElectricalDevicePlacement, ElectricalCircuit.circuit_label)
        .outerjoin(ElectricalCircuit, ElectricalDevicePlacement.circuit_id == ElectricalCircuit.id)
        .where(ElectricalDevicePlacement.design_run_id == design_run_id)
        .order_by(ElectricalDevicePlacement.floor_id, ElectricalDevicePlacement.label, ElectricalDevicePlacement.id)
    )
    result = await db.execute(query)
    return [{
        "id": str(device.id), "type": device.device_type, "label": device.label,
        "floor_id": str(device.floor_id), "room_id": str(device.room_id) if device.room_id else None,
        "circuit_id": circuit, "x_m": float(device.x_m), "y_m": float(device.y_m),
        "mounting": device.mounting, "source_status": device.status,
        "mounting_height_m": float(device.mounting_height_m) if device.mounting_height_m is not None else None,
        "host_wall_id": str(device.host_wall_segment_id) if device.host_wall_segment_id else None,
        "inward_normal_xy": device.properties.get("wall_inward_normal_xy"),
        "controlled_device_ids": device.properties.get("controlled_device_ids", []),
        **{key: device.properties[key] for key in ("provision_status", "provision_reason", "equipment_model")
           if key in device.properties},
        **({"mounting_height_source": device.properties["mounting_height_source"]}
           if isinstance(device.properties.get("mounting_height_source"), dict)
           and device.properties["mounting_height_source"].get("basis") in {
               "scaffold.hip_light_coordination/1", "scaffold.light_coordination/1",
               "scaffold.equipment_anchor/1", "scaffold.entry_light/1"} else {}),
    } for device, circuit in result.all()]


def plan_electrical_devices(
    design_run: DesignRun, rooms: Sequence[Room], vertices: Sequence[RoomBoundaryVertex],
    calc_results: dict[str, Any], *, include_pipe_scene: bool = False,
    pipe_zones: dict[str, list[Any]] | None = None,
) -> tuple[ElectricalPlacementModel, dict[str, Any]]:
    """Place once before route sizing. Persist exactly these anchors after sizing."""
    spec = getattr(design_run, "input_snapshot", None) or {}
    arch_geom = spec.get("architecture_geometry") or {}
    room_payload = _room_payload(rooms, vertices)
    electrical = calc_results.get("electrical") or {}
    circuit_rows = [row for row in electrical.get("circuits", []) if isinstance(row, dict)]
    scene: dict[str, Any] = {}
    snap_walls = list(arch_geom.get("walls") or [])
    snap_openings = list(arch_geom.get("openings") or [])
    civil_v2_cols = ((calc_results.get("civil") or {}).get("civil_v2") or {}).get("columns") or []
    col_coords = [
        (float(c["x_m"]), float(c["y_m"]))
        for c in civil_v2_cols
        if isinstance(c, dict) and "x_m" in c and "y_m" in c
    ]
    settings = spec.get("electrical") or {}
    wall_mounting_heights: dict[str, float] = {}
    for key in ("outlets.height_default", "lighting.switch_height"):
        height = settings.get(key)
        if isinstance(height, dict) and height.get("unit") == "mm":
            value = height.get("value")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 3000:
                wall_mounting_heights[key] = value / 1000
    room_floors = {str(row["id"]): str(row["floor_id"]) for row in room_payload}
    ceiling_heights = {}
    architecture = spec.get("architecture") or {}
    for finish in architecture.get("ceiling_finishes") or []:
        if not isinstance(finish, dict) or finish.get("schema") != "scaffold.ceiling_finish/1":
            continue
        room_id = str(finish.get("room_id"))
        height_mm = finish.get("height_above_floor_mm")
        if (room_floors.get(room_id) == str(finish.get("floor_id"))
                and isinstance(height_mm, (int, float)) and not isinstance(height_mm, bool)
                and math.isfinite(height_mm) and height_mm > 0 and finish.get("finish_id")):
            ceiling_heights[room_id] = {
                "mounting_height_m": height_mm / 1000,
                "mounting_height_status": finish.get("source_status"),
                "mounting_height_source": {"finish_id": finish["finish_id"], **(finish.get("source_ref") or {})},
            }

    service_panel = electrical.get("service_panel_placement") if isinstance(electrical, dict) else None
    require_finish = spec.get("muji_light_review_version") == 1
    locate_lights = require_finish or spec.get("hip_placement_review_version") == 1
    terrace_faces: list[list[tuple[float, float]]] = []
    if locate_lights or include_pipe_scene:
        from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene

        # The pipes are designed around the same bodies that the 3D model and the IFC show.
        scene = compile_bim_3d_scene(
            design_run_id=str(design_run.id), project_name="", project_code="",
            spec_id=str(design_run.spec_id or ""), input_snapshot=spec,
            civil_calc=calc_results.get("civil"),
        )
        if locate_lights and spec.get("hip_terrace_review_version") == 1:
            terrace_faces = [
                [(pt[0], pt[1]) for pt in plane["vertices_wcs_m"]]
                for plane in scene.get("roof_planes") or []
                if plane.get("id") and plane.get("normal") and len(plane.get("vertices_wcs_m") or []) >= 3
            ]
    parking = spec.get("brief_parking_clearance") or {}
    plate_spec = parking.get("wall_plate_reservation")
    lane = None
    if plate_spec is not None:
        from app.services.calculators.clearance_geometry import hip_vehicle_route, wall_plate_reservation

        lane = hip_vehicle_route(arch_geom)
        if not lane or plate_spec != wall_plate_reservation(lane) or lane["run_id"] != str(design_run.id):
            raise ValueError(f"Parking wall device clearance source mismatch {design_run.id}")
    showers: dict[str, list[Any]] = {}
    taps: dict[str, list[tuple[float, float]]] = {}
    for fixture in (spec.get("sanitary_layout") or {}).get("fixtures") or []:
        if fixture["kind"] in {"shower", "bathtub"}:
            showers.setdefault(str(fixture["room_id"]), []).append(box(*map(float, fixture["body_m"])))
            if tap := (fixture.get("ports_m") or {}).get("supply"):
                taps.setdefault(str(fixture["room_id"]), []).append((float(tap[0]), float(tap[1])))
    from app.services.calculators.entry_porch import entry_light
    from app.services.exhaust_fans import stair_outlines

    placement_model = build_electrical_placement_model(
        design_run_id=design_run.id,
        circuits=circuit_rows,
        rooms=room_payload,
        source_model_hash="",
        walls=snap_walls,
        openings=snap_openings,
        column_coords=col_coords,
        columns_by_floor=structural_columns_by_floor(arch_geom),
        outlet_mounting_height_m=wall_mounting_heights.get("outlets.height_default"),
        switch_mounting_height_m=wall_mounting_heights.get("lighting.switch_height"),
        ceiling_mounting_heights_m=ceiling_heights,
        service_panel_placement=service_panel,
        hip_roof_faces=terrace_faces, vehicle_lane=lane,
        resolve_landing_walls=spec.get("landing_switch_rule") == "wall_face/1", showers_by_room=showers,
        shower_taps_by_room=taps,
        pipe_zones_by_room=pipe_zones,
        stairs_by_floor={str(f["id"]): stair_outlines(arch_geom, int(f["floor_number"]))
                         for f in arch_geom.get("floors") or []},
        entrance=entry_light(arch_geom) if any(row.get("entry_light") for row in circuit_rows) else None,
    )
    if locate_lights:
        from app.services.electrical_placement_model import with_light_levels

        placement_model = with_light_levels(
            placement_model, scene, room_floors, exposed_light=parking.get("luminaire_envelope"),
            require_finish=require_finish, rooms=room_payload, walls=snap_walls, openings=snap_openings,
        )
    if locate_lights and spec.get("equipment_edition"):
        from app.services.electrical_placement_model import with_equipment_levels

        placement_model = with_equipment_levels(
            placement_model, calc_results, ceiling_heights, room_floors, str(design_run.id),
        )
    if locate_lights and spec.get("sanitary_layout"):
        from app.services.wall_outlet_review import with_counter_outlets, with_utility_outlets, with_wet_room_outlets

        placement_model = with_counter_outlets(
            placement_model, spec["sanitary_layout"], snap_walls, snap_openings, room_floors)
        wet_rooms = {str(room.id) for room in rooms if room.room_type == "bathroom"} | showers.keys()
        placement_model = with_wet_room_outlets(placement_model, wet_rooms, snap_walls, snap_openings, room_floors)
        placement_model = with_utility_outlets(
            placement_model, arch_geom, room_payload, structural_columns_by_floor(arch_geom), service_panel)
    if scene.get("storeys"):
        from app.services.device_fronts import device_fronts

        scene["device_fronts"] = device_fronts(
            placement_model.placements, room_floors, {str(s["id"]): float(s["elevation_m"]) for s in scene["storeys"]})
    return placement_model, scene


def branch_devices(model: ElectricalPlacementModel, rooms: Sequence[Room]) -> list[dict[str, Any]]:
    floors = {str(room.id): str(room.floor_id) for room in rooms}
    return [{
        "id": str(d.id), "circuit_id": d.circuit_key, "type": d.device_type,
        "floor_id": floors[d.room_id] if d.room_id is not None else d.floor_id,
        "x_m": d.x_m, "y_m": d.y_m, "mounting_height_m": d.properties.get("mounting_height_m"),
        "controlled_device_ids": d.properties.get("controlled_device_ids", []),
    } for d in model.placements]


def equipment_pipe_zones(
    axes: Sequence[dict[str, Any]], rooms: Sequence[Room], floors: Sequence[dict[str, Any]],
    run_levels: dict[str, float],
) -> dict[str, list[Any]]:
    """Plan areas where a conduit that comes down from the ceiling of a room would meet a water pipe."""
    from itertools import pairwise

    from shapely.geometry import LineString, Point

    from app.services.calculators.conduit_detour import KEEP_OFF, TICKS_PER_MM

    zones: dict[str, list[Any]] = {}
    for floor in floors:
        level, floor_id = float(floor["level_z_m"]), str(floor["id"])
        if floor_id not in run_levels:
            continue
        found = []
        for pipe in axes:
            reach = (float(pipe["outside_mm"]) / 2 + KEEP_OFF / TICKS_PER_MM) / 1000
            for a, b in pairwise(pipe["points"]):
                # Pipes at the floor, or over the conduit run, never meet a conduit that ends in the room.
                if max(a[2], b[2]) > level + 0.3 and min(a[2], b[2]) - reach < level + run_levels[floor_id]:
                    plan = Point(a[:2]) if math.dist(a[:2], b[:2]) < 1e-6 else LineString([a[:2], b[:2]])
                    found.append(plan.buffer(reach))
        for room in rooms:
            if str(room.floor_id) == floor_id:
                zones[str(room.id)] = found
    return zones


def equipment_on_pipes(model: ElectricalPlacementModel, zones: dict[str, list[Any]]) -> list[str]:
    """Names of the equipment points that stand on a water pipe: those without a wall host, and the shower heaters."""
    from shapely.geometry import Point

    return [device.label for device in model.placements
            if device.properties.get("placement_profile_id") == "residential-room-dedicated-inventory/1"
            and (device.device_type == "water_heater" or not device.properties.get("host_wall_segment_id"))
            and any(zone.covers(Point(device.x_m, device.y_m)) for zone in zones.get(str(device.room_id), ()))]


def equipment_beside_pipes(
    prepared: tuple[ElectricalPlacementModel, dict[str, Any]], pipes: DraftedPipes, zones: dict[str, list[Any]],
) -> list[str]:
    """Names of the equipment that a water pipe meets: at its conduit, or in the kept space of a shower heater."""
    from app.services.device_fronts import pipes_in_front

    model, scene = prepared
    heaters = {str(d.id) for d in model.placements if d.device_type == "water_heater"}
    return sorted({*equipment_on_pipes(model, zones), *(
        str(row["label"]) for row in pipes_in_front(pipes.axes, scene.get("device_fronts") or []) if row["device_id"] in heaters)})


@dataclass(frozen=True)
class DraftedPipes:
    """Water pipes designed before the conduits, so that the conduits can keep clear of them."""

    source_hash: str
    model: SanitaryRouteModel
    axes: list[dict[str, Any]]


_WET_ROOM_TYPES = {"bathroom", "toilet", "wc", "restroom", "kitchen", "pantry"}


def _mep_input(design_run: DesignRun, room_payload: list[dict[str, Any]], calc_results: dict[str, Any]) -> GeneratorInput:
    electrical, sanitary = (calc_results.get(key, {}) for key in ("electrical", "sanitary"))
    return GeneratorInput(
        project_id=design_run.project_id,
        project_name="",
        project_code="",
        design_run_id=design_run.id,
        spec_version=1,
        spec_json=getattr(design_run, "input_snapshot", None) or {},
        rooms=room_payload,
        calc_results=calc_results,
        house_ledger={
            "architecture": {"rooms": room_payload},
            "electrical": electrical if isinstance(electrical, dict) else {},
            "sanitary": sanitary if isinstance(sanitary, dict) else {},
        },
    )


def _has_sanitary_source(sanitary: Any, rooms: Sequence[Room]) -> bool:
    return bool(sanitary.get("fixtures") if isinstance(sanitary, dict) else None) or any(
        str(room.room_type).lower() in _WET_ROOM_TYPES for room in rooms)


def _design_pipe_model(
    source: GeneratorInput, draft: SanitaryRouteModel, scene: dict[str, Any],
) -> SanitaryRouteModel:
    from app.services.sanitary_route_design import VERSION as ROUTE_DESIGN_VERSION
    from app.services.sanitary_route_design import HIP_VERSION, design_routes

    spec, calc = source.spec_json, source.calc_results or {}
    electrical, sanitary = calc.get("electrical"), calc.get("sanitary") or {}
    pilot = (spec.get("architecture_geometry") or {}).get("pilot_layout") or {}
    version = HIP_VERSION if has_template(pilot) and is_multi_storey(spec["architecture_geometry"]) else ROUTE_DESIGN_VERSION
    if spec["sanitary_route_design_version"] != version:
        raise ValueError("Unknown pipe route design revision")
    if (sanitary.get("pipe_routes") or sanitary.get("route_measurements") or sanitary.get("riser_zones")
            or (sanitary.get("route_constraints") or {}).get("wastewater_terminal")):
        raise ValueError("A draft route cannot replace existing pipe design inputs")
    panel = electrical.get("service_panel_placement") if isinstance(electrical, dict) else None
    return design_routes(draft, scene, panel, reserve_hot=bool(spec.get("hot_water_study")))


def _site_works(source: GeneratorInput, model: SanitaryRouteModel, scene: dict[str, Any]) -> dict[str, Any]:
    from app.services.sanitary_site_works import design_site_works
    from app.services.site_storm_drainage import rain_flows

    calc = source.calc_results or {}
    geometry = source.spec_json.get("architecture_geometry") or {}
    ancillary, choice = geometry.get("ancillary_geometry") or {}, source.spec_json.get("site_parts")
    return design_site_works(
        ancillary.get("site_boundary_vertices") or [], scene, calc["electrical"].get("service_panel_placement"),
        model, calc["sanitary"], calc["electrical"], choice, rain_flows(geometry) if "storm" in (choice or {}) else None)


def _pipe_axes(spec: dict[str, Any], model: SanitaryRouteModel, works: dict[str, Any]) -> list[dict[str, Any]]:
    """Every pipe leg with a complete level, in the building and on the site."""
    from app.services.electrical_clearance_review import pipe_outside_mm

    rows = [(s.segment_id, s.material, s.diameter_mm, [(*p, z) for p, z in zip(s.points, s.elevations_m, strict=True)])
            for s in model.segments if s.elevations_m and all(z is not None for z in s.elevations_m)]
    rows += [(p["id"], p["material"], p["diameter_mm"], p["points"]) for p in works.get("pipes") or []]
    return [{"id": key, "outside_mm": pipe_outside_mm(spec, material, dn)[0], "points": points}
            for key, material, dn, points in rows]


def draft_pipes(
    design_run: DesignRun, rooms: Sequence[Room], vertices: Sequence[RoomBoundaryVertex],
    calc_results: dict[str, Any], scene: dict[str, Any],
) -> DraftedPipes | None:
    """Design the water pipes from the same input that the materializer reads later."""
    source = _mep_input(design_run, _room_payload(rooms, vertices), calc_results)
    if (not source.spec_json.get("sanitary_route_design_version")
            or not _has_sanitary_source(calc_results.get("sanitary"), rooms)):
        return None
    draft = build_sanitary_route_model(source)
    model = _design_pipe_model(source, draft, scene)
    designed = any(s.source_ref.get("route_design") for s in model.segments)
    works = _site_works(source, model, scene) if designed else {}
    return DraftedPipes(str(draft.to_payload()["model_hash"]), model, _pipe_axes(source.spec_json, model, works))


async def materialize_mep_results(
    db: AsyncSession,
    *,
    design_run: DesignRun,
    rooms: Sequence[Room],
    room_boundary_vertices: Sequence[RoomBoundaryVertex] = (),
    calc_results: dict[str, Any],
    design_basis_hash: str,
    prepared: tuple[ElectricalPlacementModel, dict[str, Any]] | None = None,
    pipes: DraftedPipes | None = None,
) -> dict[str, int]:
    """Atomically dual-write typed MEP rows from one immutable source snapshot."""
    async with db.begin_nested():
        return await _materialize_mep_results(
            db,
            design_run=design_run,
            rooms=rooms,
            room_boundary_vertices=room_boundary_vertices,
            calc_results=calc_results,
            design_basis_hash=design_basis_hash, prepared=prepared, pipes=pipes,
        )


async def _materialize_mep_results(
    db: AsyncSession,
    *,
    design_run: DesignRun,
    rooms: Sequence[Room],
    room_boundary_vertices: Sequence[RoomBoundaryVertex],
    calc_results: dict[str, Any],
    design_basis_hash: str,
    prepared: tuple[ElectricalPlacementModel, dict[str, Any]] | None = None,
    pipes: DraftedPipes | None = None,
) -> dict[str, int]:
    room_payload = _room_payload(rooms, room_boundary_vertices)
    electrical = calc_results.get("electrical", {})
    sanitary = calc_results.get("sanitary", {})
    circuits = electrical.get("circuits", []) if isinstance(electrical, dict) else []
    circuit_rows = [item for item in circuits if isinstance(item, dict)]
    stair_scopes: dict[str, dict[str, Any]] = {}
    if any(row.get("stair_lighting_group") for row in circuit_rows):
        from app.services.calculators.stair_lighting import stair_lighting_groups
        from app.services.mep_design_basis import build_mep_design_basis

        basis = build_mep_design_basis(design_run.input_snapshot)
        if basis["design_basis_hash"] != design_basis_hash:
            raise ValueError("ELECTRICAL_STAIR_DESIGN_BASIS_CONFLICT")
        expected_groups = {
            group["control_group_id"]: group for group in stair_lighting_groups(
                basis["electrical_spatial_source"],
                basis["effective_rules"]["electrical"]["stair_lighting_policy"],
            )
        }
        actual_floors = {str(floor.id): floor for floor in (await db.scalars(
            select(Floor).where(Floor.project_id == design_run.project_id)
        )).all()}
        used_groups: set[str] = set()
        for row in circuit_rows:
            group = row.get("stair_lighting_group")
            if group is None:
                continue
            identity = group.get("control_group_id")
            if group != expected_groups.get(identity) or identity in used_groups:
                raise ValueError("ELECTRICAL_STAIR_FROZEN_SOURCE_CONFLICT")
            for location in group["floor_locations"]:
                floor = actual_floors.get(location["floor_id"])
                if (floor is None or floor.source_spec_id != design_run.spec_id
                        or floor.floor_number != location["floor_number"]):
                    raise ValueError("ELECTRICAL_STAIR_FLOOR_SOURCE_CONFLICT")
            used_groups.add(identity)
            stair_scopes[str(row["circuit_id"])] = group
    fixtures = sanitary.get("fixtures", []) if isinstance(sanitary, dict) else []
    generator_input = _mep_input(design_run, room_payload, calc_results)
    electrical_model_hash = ""
    if circuit_rows:
        topology_model, _panel_model = build_electrical_models(generator_input)
        electrical_model_hash = str(topology_model.to_payload()["model_hash"])
    arch_geom = (getattr(design_run, "input_snapshot", None) or {}).get("architecture_geometry") or {}
    service_panel = electrical.get("service_panel_placement") if isinstance(electrical, dict) else None
    route_model = (
        build_sanitary_route_model(generator_input) if _has_sanitary_source(sanitary, rooms) else None
    )
    design_pipes = route_model is not None and bool(generator_input.spec_json.get("sanitary_route_design_version"))
    placement_model, scene = prepared or plan_electrical_devices(
        design_run, rooms, room_boundary_vertices, calc_results, include_pipe_scene=design_pipes,
    )
    if design_pipes and route_model is not None:
        # The conduits were routed around these pipes. Keep them unless their source has changed since.
        same = pipes is not None and pipes.source_hash == str(route_model.to_payload()["model_hash"])
        route_model = pipes.model if pipes is not None and same else _design_pipe_model(generator_input, route_model, scene)
    sanitary_model_hash = (
        str(route_model.to_payload()["model_hash"]) if route_model is not None else ""
    )

    circuit_ids = select(ElectricalCircuit.id).where(
        ElectricalCircuit.design_run_id == design_run.id
    )
    await db.execute(
        delete(ElectricalCircuitLoad).where(
            ElectricalCircuitLoad.circuit_id.in_(circuit_ids)
        )
    )
    await db.execute(
        delete(ElectricalDevicePlacement).where(
            ElectricalDevicePlacement.design_run_id == design_run.id
        )
    )
    await db.execute(
        delete(PlumbingFixturePlacement).where(
            PlumbingFixturePlacement.design_run_id == design_run.id
        )
    )
    for model in (ElectricalCircuit, ElectricalLoad, PlumbingFixture, PlumbingSegment):
        await db.execute(delete(model).where(model.design_run_id == design_run.id))

    electrical_count = 0
    persisted_circuits: dict[str, ElectricalCircuit] = {}
    persisted_loads: dict[str, ElectricalLoad] = {}
    for row in circuit_rows:
        circuit_key = str(row.get("circuit_id") or f"C-{electrical_count + 1:02d}")
        stair_scope = stair_scopes.get(circuit_key)
        if stair_scope is not None:
            electrical_room_id = None
            electrical_floor_id = uuid.UUID(stair_scope["owner_floor_id"])
        else:
            electrical_room_id, electrical_floor_id = _electrical_owner(row, rooms)
        load = ElectricalLoad(
            project_id=design_run.project_id,
            room_id=electrical_room_id,
            floor_id=electrical_floor_id,
            design_run_id=design_run.id,
            load_type=str(row.get("type") or "general"),
            quantity=max(int(row.get("quantity", 1) or 1), 1),
            source="calculator",
            load_code=circuit_key,
            name=str(row.get("description") or row.get("name") or "Electrical load"),
            connected_load_w=_decimal(row.get("power_w")),
            connected_load_va=_decimal(row.get("connected_load_va")),
            demand_factor=_decimal(row.get("demand_factor")),
            demand_load_va=_decimal(row.get("demand_load_va")),
            voltage_v=_decimal(electrical.get("voltage_ln", 230)),
            phase=str(row.get("phase") or "L1"),
            power_factor=_decimal(row.get("power_factor", 0.85)),
            is_dedicated=bool(
                row.get("type")
                in {"water_heater", "air_conditioner", "pump", "ev_charger", "ventilation_fan"}
            ),
            requires_rcd=bool(row.get("requires_rcd", False)),
            source_status=str(row.get("source_status") or "needs_data"),
            properties={
                "source_ref": row.get("source_ref", {}),
                "room_ids": row.get("room_ids", []),
                "device_counts_by_room": row.get("device_counts_by_room", {}),
                "placement_model_hash": placement_model.model_hash,
                "lineage": _lineage(
                    design_basis_hash=design_basis_hash,
                    source_model_hash=electrical_model_hash,
                ),
            },
        )
        db.add(load)
        await db.flush()
        circuit = ElectricalCircuit(
            project_id=design_run.project_id,
            room_id=electrical_room_id,
            floor_id=electrical_floor_id,
            design_run_id=design_run.id,
            circuit_label=circuit_key,
            circuit_type=str(row.get("type") or "general"),
            breaker_amps=int(float(row.get("breaker_a") or row.get("mcb_a") or 0)),
            cable_spec=f"{row.get('wire_mm2', 0)} mm2 Cu",
            panel_id=str(electrical.get("panel_id") or "LP-1"),
            phase=str(row.get("phase") or "L1"),
            poles=int(row.get("poles", 1) or 1),
            connected_load_va=_decimal(row.get("connected_load_va")),
            demand_load_va=_decimal(row.get("demand_load_va")),
            wire_size_mm2=_decimal(row.get("wire_mm2")),
            ground_size_mm2=_decimal(row.get("ground_wire_mm2")),
            conduit_size_mm=_decimal(row.get("conduit_size_mm")),
            conduit_fill_pct=_decimal(row.get("conduit_fill_pct")),
            conduit_within_limit=row.get("conduit_within_limit"),
            route_length_m=_decimal(row.get("route_length_m")),
            voltage_drop_pct=_decimal(row.get("voltage_drop_pct")),
            rcd_type=str(row.get("rcd_type") or "MCB"),
            interrupting_capacity_ka=_decimal(row.get("ic_ka", 6.0)),
            source_status=str(row.get("source_status") or "needs_data"),
            result_json={
                **dict(row),
                "lineage": _lineage(
                    design_basis_hash=design_basis_hash,
                    source_model_hash=electrical_model_hash,
                ),
                "placement_model_hash": placement_model.model_hash,
            },
        )
        db.add(circuit)
        await db.flush()
        db.add(ElectricalCircuitLoad(circuit_id=circuit.id, load_id=load.id))
        persisted_circuits[circuit_key] = circuit
        persisted_loads[circuit_key] = load
        electrical_count += 1

    room_by_id = {str(room.id): room for room in rooms}
    electrical_device_count = 0
    for placement in placement_model.placements:
        placement_room = room_by_id.get(placement.room_id) if placement.room_id is not None else None
        placement_circuit = persisted_circuits.get(placement.circuit_key)
        placement_load = persisted_loads.get(placement.circuit_key)
        if (
            (placement_room is None and placement.room_id is not None)
            or placement_circuit is None
            or placement_load is None
        ):
            raise ValueError(
                "Electrical placement references an unmaterialized owner, circuit, or load: "
                f"{placement.id}"
            )
        placement_floor_id = placement_room.floor_id if placement_room is not None else uuid.UUID(placement.floor_id)
        stair_scope = stair_scopes.get(placement.circuit_key)
        valid_stair_floor = (
            stair_scope is not None and placement.room_id is None
            and str(placement_floor_id) in stair_scope["served_floor_ids"]
            and placement.properties.get("control_group_id") == stair_scope["control_group_id"]
            and placement_circuit.floor_id == placement_load.floor_id
            == uuid.UUID(stair_scope["owner_floor_id"])
        )
        if not valid_stair_floor and (placement_floor_id != placement_circuit.floor_id or placement_floor_id != placement_load.floor_id):
            raise ValueError(f"ELECTRICAL_PLACEMENT_FLOOR_CONFLICT: {placement.id}")
        has_facing_wall = ((placement.device_type in {"receptacle", "air_conditioner", "switch", "ventilation_fan"}
                                                       or placement.device_type == "light" and placement.mounting == "wall")
                           and placement.properties.get("host_wall_status") == "derived_preliminary_host")
        db.add(
            ElectricalDevicePlacement(
                id=placement.id,
                project_id=design_run.project_id,
                room_id=placement_room.id if placement_room is not None else None,
                floor_id=placement_floor_id,
                electrical_load_id=placement_load.id,
                device_type=placement.device_type,
                mounting=placement.mounting,
                x_m=_decimal(placement.x_m),
                y_m=_decimal(placement.y_m),
                z_m=None,
                # A shower heater found on the wall of its tap keeps that wall. Its height comes from its anchor.
                host_wall_segment_id=(uuid.UUID(placement.properties["host_wall_segment_id"])
                                      if has_facing_wall or "shower_wall_review" in placement.properties else None),
                position_along_wall_m=(_decimal(placement.properties["position_along_wall_m"])
                                       if has_facing_wall or "shower_wall_review" in placement.properties else None),
                mounting_height_m=(_decimal(placement.properties.get("mounting_height_m"))
                                   if has_facing_wall or placement.device_type == "light"
                                   or (placement.properties.get("mounting_height_source") or {}).get("basis")
                                   == "scaffold.equipment_anchor/1"
                                   or placement.device_type == "switch" and valid_stair_floor else None),
                circuit_id=placement_circuit.id,
                catalog_ref=None,
                label=placement.label,
                properties={
                    **placement.properties,
                    "source_model_hash": electrical_model_hash,
                    "source_ref": placement_circuit.result_json.get("source_ref", {}),
                    "placement_model_hash": placement_model.model_hash,
                    "placement_issues": list(placement_model.issues),
                    "lineage": _lineage(
                        design_basis_hash=design_basis_hash,
                        source_model_hash=electrical_model_hash,
                    ),
                },
                source_spec_id=getattr(design_run, "spec_id", None),
                design_run_id=design_run.id,
                status=placement.source_status,
                source="placement_model",
                confidence=None,
            )
        )
        electrical_device_count += 1

    if isinstance(service_panel, dict):
        panel_room = room_by_id.get(service_panel["room_id"])
        if panel_room is None or str(panel_room.floor_id) != service_panel["floor_id"]:
            raise ValueError("ELECTRICAL_PANEL_HOST_ROOM_CONFLICT")
        db.add(ElectricalDevicePlacement(
            id=uuid.uuid5(design_run.id, "service-panel:" + service_panel["panel_id"]),
            project_id=design_run.project_id, design_run_id=design_run.id, source_spec_id=design_run.spec_id,
            room_id=panel_room.id, floor_id=panel_room.floor_id, device_type="distribution_panel",
            mounting="wall", label=service_panel["panel_id"], x_m=_decimal(service_panel["x_m"]),
            y_m=_decimal(service_panel["y_m"]),
            host_wall_segment_id=uuid.UUID(service_panel["host_wall_segment_id"]),
            position_along_wall_m=_decimal(service_panel["position_along_wall_m"]),
            mounting_height_m=_decimal(service_panel.get("mounting_height_m")),
            properties=service_panel, source="placement_model", status=service_panel["source_status"],
        ))
        electrical_device_count += 1

    fixture_count = 0
    for fixture in route_model.fixtures if route_model is not None else []:
        room = _room_for_record({"room_id": fixture.room_id}, rooms)
        fixture_lineage = _lineage(
            design_basis_hash=design_basis_hash,
            source_model_hash=sanitary_model_hash,
        )
        persisted_fixture = PlumbingFixture(
            project_id=design_run.project_id,
            room_id=room.id,
            floor_id=room.floor_id,
            design_run_id=design_run.id,
            fixture_type=fixture.fixture_type,
            quantity=1,
            source="sanitary_route_model",
            fixture_code=fixture.fixture_id,
            wsfu=_decimal(fixture.wsfu),
            dfu=_decimal(fixture.dfu),
            supply_size_mm=_decimal(fixture.supply_diameter_mm),
            drain_size_mm=_decimal(fixture.drain_diameter_mm),
            vent_size_mm=_decimal(fixture.vent_diameter_mm),
            source_status=fixture.source_status,
            properties={
                "source_ref": fixture.source_ref,
                "lineage": fixture_lineage,
            },
        )
        db.add(persisted_fixture)
        await db.flush()
        db.add(
            PlumbingFixturePlacement(
                project_id=design_run.project_id,
                room_id=room.id,
                floor_id=room.floor_id,
                plumbing_fixture_id=persisted_fixture.id,
                fixture_type=fixture.fixture_type,
                x_m=_decimal(fixture.x_m),
                y_m=_decimal(fixture.y_m),
                rotation_deg=_decimal(fixture.presentation.get("rotation_deg", 0.0)),
                catalog_ref=fixture.label,
                supply_type="cold_water" if fixture.supply_diameter_mm > 0 else None,
                drain_size_mm=fixture.drain_diameter_mm,
                properties={
                    "fixture_id": fixture.fixture_id,
                    # The export ledger reads the persisted placement before the calculation.
                    "presentation": dict(fixture.presentation),
                    "source_ref": fixture.source_ref,
                    "lineage": fixture_lineage,
                },
                source_spec_id=getattr(design_run, "spec_id", None),
                design_run_id=design_run.id,
                status=fixture.source_status,
                source="sanitary_route_model",
            )
        )
        fixture_count += 1

    segment_count = 0
    works: dict[str, Any] = {}
    if route_model is not None:
        fixture_rooms = {
            fixture.fixture_id: fixture.room_id for fixture in route_model.fixtures
        }
        route_measurements: list[dict[str, Any]] = []
        segment_ids: set[str] = set()
        for segment in route_model.segments:
            if not segment.segment_id or segment.segment_id in segment_ids:
                raise ValueError("Ambiguous sanitary route identity")
            segment_ids.add(segment.segment_id)
            source_points, geometry_length_m, length_basis = _sanitary_segment_geometry(segment)
            if not math.isfinite(geometry_length_m) or geometry_length_m < 0:
                raise ValueError("Invalid sanitary route measurement")
            route_measurements.append({
                "segment_id": segment.segment_id, "system": segment.system_class,
                "floor": segment.floor_number, "from_floor": segment.start_floor_number,
                "to_floor": segment.end_floor_number, "material": segment.material,
                "diameter_mm": segment.diameter_mm, "length_basis": length_basis,
                "length_m": None if length_basis == "schematic_riser" else round(geometry_length_m, 3),
                "slope": segment.slope_label,
                "missing_z": sum("z_m" not in point for point in source_points),
                "elevation_evidence": sanitary_elevation_evidence(source_points, segment.source_status),
                "axis_sha256": sanitary_axis_digest(segment.segment_id, segment.fixture_id, source_points),
                "grade_review": _grade_review(segment, source_points, length_basis),
                "panel_review": _panel_route_review(source_points, length_basis, service_panel),
            })
            room = _room_for_record(
                {"room_id": fixture_rooms.get(segment.fixture_id or "")},
                rooms,
            )
            db.add(
                PlumbingSegment(
                    project_id=design_run.project_id,
                    room_id=room.id,
                    floor_id=room.floor_id,
                    design_run_id=design_run.id,
                    pipe_material=segment.material,
                    diameter_mm=_decimal(segment.diameter_mm) or Decimal("0"),
                    length_m=_decimal(round(geometry_length_m, 3))
                    or Decimal("0"),
                    segment_type=segment.system_class,
                    slope_percent=_decimal(_slope_percent(segment.slope_label)),
                    flow_basis={
                        "fixture_id": segment.fixture_id,
                        "direction": segment.direction_label,
                        "lineage": _lineage(
                            design_basis_hash=design_basis_hash,
                            source_model_hash=sanitary_model_hash,
                        ),
                    },
                    source_status=segment.source_status,
                    properties={
                        "segment_id": segment.segment_id,
                        "label": segment.label,
                        "fixture_id": segment.fixture_id,
                        "floor_number": segment.floor_number,
                        "start_floor_number": segment.start_floor_number,
                        "end_floor_number": segment.end_floor_number,
                        "points": source_points,
                        "length_basis": length_basis,
                        "source_ref": segment.source_ref,
                        "lineage": _lineage(
                            design_basis_hash=design_basis_hash,
                            source_model_hash=sanitary_model_hash,
                        ),
                    },
                )
            )
            segment_count += 1
        sanitary["route_measurements"] = {
            "model_hash": sanitary_model_hash, "rows": route_measurements, "axis_binding": "sha256/1",
            "elevation_binding": "vertex/1",
            "plan_only_count": sum(row["length_basis"] == "plan_projection_only" for row in route_measurements),
            "schematic_riser_count": sum(row["length_basis"] == "schematic_riser" for row in route_measurements),
            "missing_z_count": sum(row["missing_z"] for row in route_measurements),
        }
        received = generator_input.spec_json.get("professional_inputs")
        frozen_layout = generator_input.spec_json.get("sanitary_layout")
        if received and frozen_layout:
            from app.services.professional_inputs import wet_room_records

            details = wet_room_records(received, rooms, frozen_layout["fixtures"], run_id=str(design_run.id),
                                       model_hash=sanitary_model_hash)
            if details:
                sanitary["route_measurements"]["wet_room_details"] = details
        if (generator_input.spec_json.get("pipe_dimension_profile") and design_pipes and route_measurements
                and not sanitary["route_measurements"]["missing_z_count"]):
            from app.services.calculators.pipe_accessories import EDITION, WYE_EDITION
            from app.services.calculators.pipe_accessories import check_supports, takeoff

            floor_z = min(float(f["level_z_m"]) for f in arch_geom["floors"])
            axes = [{
                "id": segment.segment_id, "material": segment.material, "dn_mm": segment.diameter_mm,
                "system": segment.system_class, "points": [[*p, z] for p, z in zip(segment.points, segment.elevations_m, strict=True)],
            } for segment in route_model.segments]
            parts_edition = WYE_EDITION if generator_input.spec_json.get("site_parts") else EDITION
            sanitary["route_measurements"].update(
                accessory_edition=parts_edition, accessories=takeoff(axes, floor_z, parts_edition), support_base_z_m=floor_z,
                accessory_axis_binding="source_xyz/1",
            )
            if has_template(arch_geom.get("pilot_layout")) and is_multi_storey(arch_geom):
                from app.services.calculators.pipe_ceiling_review import pipe_ceiling_review

                finishes = (generator_input.spec_json.get("architecture") or {}).get("ceiling_finishes") or []
                alerts = []
                for lower in sorted({int(f["floor_number"]) for f in arch_geom["floors"]})[:-1]:
                    upper_branches = {s.segment_id for s in route_model.segments
                                      if s.floor_number == lower + 1 and s.system_class in {"soil", "drain"}
                                      and not s.is_interfloor_riser}
                    alerts += pipe_ceiling_review(arch_geom, finishes, axes, upper_branches, floor_number=lower)
                if alerts:
                    sanitary["route_measurements"]["ceiling_alerts"] = alerts
            if generator_input.spec_json.get("equipment_edition"):
                reg = sanitary["route_measurements"]
                reg["support_check"] = check_supports(axes, reg["accessories"], floor_z)
            if sanitary.get("pump_basis", {}).get("duty"):
                from app.services.calculators.pump_duty import supply_head_check

                sanitary["route_measurements"]["head_check"] = supply_head_check(
                    route_model.segments, floor_z, sanitary["pump_basis"],
                )
        if design_pipes and generator_input.spec_json.get("hot_water_study"):
            from app.services.hot_water_study import study

            check = sanitary["route_measurements"].get("head_check") or {}
            sanitary["hot_water_study"] = study(
                generator_input.spec_json["hot_water_study"], generator_input.spec_json["sanitary_layout"], route_model,
                scene, electrical, {
                    **sanitary["pump_basis"],
                    "cold_loss_m": check["friction_m"] + check["local_loss_m"] if "friction_m" in check else None,
                }, int(sanitary["demand_basis"]["occupants"]), service_panel)
        if generator_input.spec_json.get("sanitary_route_design_version") and any(
                row["missing_z"] for row in route_measurements):
            sanitary["route_measurements"]["design_findings"] = [
                note for note in route_model.source_notes if note.startswith("Pipe levels are not designed:")
            ]
        if any(s.source_ref.get("route_design") for s in route_model.segments):
            from app.services.sanitary_route_design import VERSION as ROUTE_DESIGN_VERSION

            tank, = (n for n in route_model.nodes if n.node_type == "septic_tank")
            if (generator_input.spec_json["sanitary_route_design_version"] == ROUTE_DESIGN_VERSION
                    and any(s.segment_id == "VENT-MAIN-01" for s in route_model.segments)):
                vent, = (n for n in route_model.nodes if n.node_type == "vent_to_roof")
                sanitary["route_measurements"]["designed_vent"] = {
                    "node_id": vent.node_id, "x_m": vent.x_m, "y_m": vent.y_m,
                }
            sanitary["route_measurements"]["designed_terminal"] = {
                "node_id": tank.node_id, "x_m": tank.x_m, "y_m": tank.y_m,
            }
            from app.services.generators.pipe_line_sheet import route_marks
            from app.services.generators.wet_room_sheet import WALL_VIEWS
            from app.services.sanitary_route_design import declared_ports
            from app.services.sanitary_site_works import feed_head

            sanitary["route_measurements"]["fixture_ports"] = declared_ports(route_model, scene)
            # The marks of PIPE-LAYOUT and BOQ-SAN, for the 3D model and the IFC
            sanitary["route_measurements"]["printed_marks"] = route_marks(route_model)
            sanitary["route_measurements"]["wall_views"] = WALL_VIEWS

            works = _site_works(generator_input, route_model, scene)
            from app.services.device_fronts import pipes_in_front

            if blocked := pipes_in_front(_pipe_axes(generator_input.spec_json, route_model, works), scene.get("device_fronts") or []):
                sanitary["route_measurements"]["pipes_before_devices"] = blocked
            sanitary["route_measurements"]["site_works"] = {
                **works, **feed_head(works, sanitary["route_measurements"].get("head_check")),
                "model_hash": sanitary_model_hash,
            }
        obstacles = electrical.get("branch_obstacles") if isinstance(electrical, dict) else None
        if obstacles is not None:
            from app.services.calculators.conduit_detour import pipe_rows

            axes = _pipe_axes(generator_input.spec_json, route_model, works)
            if pipe_rows(axes) != [row for row in obstacles["rows"] if row["kind"] == "pipe"]:
                raise ValueError(f"The conduits of {design_run.id} were routed around other water pipes")
        if has_template(arch_geom.get("pilot_layout")) and is_multi_storey(arch_geom):
            from app.services.pilot_stack_review import soil_riser_review

            reviews = {}
            for segment in route_model.segments:
                if (segment.system_class == "soil" and segment.is_interfloor_riser
                        and segment.start_floor_number is not None and segment.end_floor_number is not None
                        and len(segment.points) >= 2):
                    reviews[segment.segment_id] = soil_riser_review(
                        generator_input.spec_json, fixtures, sanitary.get("riser_zones") or [],
                        from_floor=segment.start_floor_number, to_floor=segment.end_floor_number,
                        endpoints=(segment.points[0], segment.points[-1]), nominal_mm=segment.diameter_mm,
                    )
            if reviews:
                sanitary["route_measurements"]["soil_riser_review"] = reviews

    # The pilot area ledger is verified and the final ceilings are available
    # here. Persist the review before design_runs writes the HVAC CalcResult.
    hvac = calc_results.get("hvac")
    if isinstance(hvac, dict) and "ac_rooms" in hvac:
        from app.services.calculators.room_ventilation import review_ventilation

        ventilation = review_ventilation(
            generator_input.spec_json, hvac, run_id=str(design_run.id), spec_id=str(design_run.spec_id),
        )
        if ventilation is not None:
            hvac["ventilation"] = ventilation
            from app.services.split_ac_layout import split_ac_layout

            layout = split_ac_layout(arch_geom, placement_model.placements, hvac["ac_rooms"], works,
                                     run_id=str(design_run.id))
            if layout is not None:
                hvac["split_layout"] = layout
                open_units = [unit["id"] for unit in layout["units"] if unit["status"] != "derived_preliminary"]
                if layout.get("missing") or open_units:
                    hvac.setdefault("warnings", []).append(
                        "ยังวางคอยล์ร้อนไม่ครบ · " + (layout.get("missing") or ", ".join(open_units)))
            mechanical = len(ventilation["mechanical_room_ids"])
            conditioned = len(ventilation["conditioned_room_ids"])
            pending = len(ventilation["hold_room_ids"])
            fans = hvac.get("exhaust_fans")
            if fans is not None:
                from app.services.exhaust_fans import uncovered_rooms

                # The fans were sized before the final ceilings, so check them against this review.
                short = uncovered_rooms(ventilation, fans)
                if short:
                    raise ValueError(f"EXHAUST_FAN_AIRFLOW_SHORT: {design_run.id}: {', '.join(short)}")
            scope = ("ยังไม่รวมพัดลม วงจรและราคา" if fans is None else
                     f"ใส่พัดลมและวงจรเบื้องต้นแล้ว {sum(row['fan_count'] for row in fans)} ตัว "
                     "รอวิศวกรตรวจลมเข้า ช่องเจาะผนัง และราคา")
            if mechanical or conditioned or pending:
                hvac.setdefault("warnings", []).append(
                    f"ตรวจระบายอากาศเบื้องต้น {len(ventilation['rooms'])} ห้อง (มีแอร์ {conditioned} ห้อง) "
                    f"· ต้องเสริมวิธีกล {mechanical} ห้อง · รอข้อมูล {pending} ห้อง "
                    f"{scope}"
                )

    await db.flush()
    return {
        "electrical_circuits": electrical_count,
        "electrical_devices": electrical_device_count,
        "electrical_placement_issues": len(placement_model.issues),
        "sanitary_fixtures": fixture_count,
        "sanitary_segments": segment_count,
    }
