"""Bind preliminary indoor finishes to a clear datum and source-backed overhead."""

from collections.abc import Sequence
import math
from typing import Any, TypeGuard
import uuid

from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.calculators.roof_geometry import minimum_roof_elevation_mm

_ROOM_ENVIRONMENT = {
    **dict.fromkeys(("bedroom", "living_room", "dining_room", "hallway", "corridor", "landing", "foyer", "office"), "interior_dry"),
    **dict.fromkeys(("bathroom", "kitchen", "utility"), "interior_humid"),
    "parking": "exterior_sheltered",
}
_FINISH_CODE = {
    "interior_dry": "CLG-KNAUF-CONCEALED-STD-9",
    "interior_humid": "CLG-KNAUF-CONCEALED-MOIST-9",
    "exterior_sheltered": "CLG-FIBRECEMENT-VENTED-4",
}
_DEFAULT_HEIGHT_M = 2.60
_DRAFT_SERVICE_CLEARANCE_MM = 100.


def ceiling_target_fields(finish: dict[str, Any] | None, target_m: float | None) -> dict[str, Any]:
    """Compare the lowest modeled board with this room's brief, independently of code approval."""
    main_mm = finish.get("height_above_floor_mm") if finish else None
    strips = (finish or {}).get("beam_drops") or []
    levels = [main_mm, *(s.get("height_above_floor_mm") for s in strips)]

    def valid(value: Any) -> TypeGuard[float]:
        return type(value) in (float, int) and math.isfinite(value) and value > 0

    known = [value for value in levels if valid(value)]
    minimum = min(known) / 1000 if len(known) == len(levels) else None
    status = "NEEDS_EVIDENCE"
    if minimum is not None and valid(target_m):
        status = "MODELED_TARGET_REACHED" if minimum >= target_m else "MODELED_BELOW_TARGET"
    return {
        "modeled_height_m": main_mm / 1000 if valid(main_mm) else None,
        "minimum_finish_height_m": minimum,
        "status": status,
    }


def _roof_overhead(geometry: dict[str, Any]) -> list[tuple[BaseGeometry, dict[str, Any], dict[str, Any]]]:
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    ancillary = geometry.get("ancillary_geometry", {})
    vertices: dict[str, list[dict[str, Any]]] = {}
    for vertex in ancillary.get("roof_plane_boundary_vertices", []):
        vertices.setdefault(vertex["roof_plane_id"], []).append(vertex)
    overhead = []
    for roof in ancillary.get("roof_planes", []):
        frozen = roof.get("properties", {}).get("solved_geometry")
        if frozen is None:
            continue
        points: list[tuple[float, ...]] = [
            (vertex["x_m"]*1000, vertex["y_m"]*1000, vertex["z_m"]*1000)
            for vertex in sorted(vertices.get(roof["id"], []), key=lambda row: row["vertex_order"])
        ]
        model = validate_frozen_roof_geometry(frozen, points)
        region = Polygon([point[:2] for point in model["boundary_mm"]])
        if region.is_valid and region.area > 0:
            overhead.append((region, model, {
                "source_id": roof["id"], "geometry_sha256": model["geometry_sha256"], "kind": "roof_projection",
            }))
    return overhead


def _ceiling_stair_separation(
    outline: BaseGeometry, ceiling_z: float, passages: list[dict[str, Any]], stairs: dict[str, Any],
) -> list[dict[str, Any]] | None:
    sources = []
    for passage in passages:
        if passage.get("opening_subtype") != "stair_passage":
            return None
        access = passage["properties"]["stair_access"]
        geometry = stairs[access["stair_shaft_id"]]
        minimum = geometry["headroom"]["minimum_mm"]
        surfaces = [*geometry["landings"], *(tread for flight in geometry["flights"] for tread in flight["treads"])]
        landing = next(row for row in geometry["landings"] if row["id"] == access["landing_id"])
        if ceiling_z - landing["level_mm"] < minimum or any(
            ceiling_z - max(point[2] for point in surface["vertices_mm"]) < minimum
            and outline.intersection(Polygon([point[:2] for point in surface["vertices_mm"]])).area > 1e-6
            for surface in surfaces
        ):
            return None
        sources.append({"source_id": access["stair_shaft_id"], "opening_id": passage["id"],
                        "geometry_sha256": geometry["geometry_sha256"], "minimum_headroom_mm": minimum})
    return sources


def _openings_below(
    drop: dict[str, Any], openings: list[dict[str, Any]], walls: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Openings of this room which stand under one lowered strip and reach above it."""
    region = Polygon(drop["polygon_mm"])
    hosts = {wall["id"]: wall for wall in walls}
    found = []
    for opening in openings:
        host = hosts.get(opening["wall_segment_id"])
        if (host is None
                or (opening["sill_height_m"] + opening["height_m"]) * 1000 <= drop["height_above_floor_mm"] + 1e-6):
            continue
        line = LineString([(host["start_x_m"] * 1000, host["start_y_m"] * 1000),
                           (host["end_x_m"] * 1000, host["end_y_m"] * 1000)])
        low = opening["position_along_wall_m"] * 1000
        aperture = LineString([line.interpolate(low), line.interpolate(low + opening["width_m"] * 1000)])
        if aperture.intersection(region.buffer(1.0)).length > 5.0:
            found.append(opening)
    return found


def resolve_preliminary_ceiling_finishes(
    geometry: dict[str, Any], declared: dict[str, Any], catalog: Sequence[Any],
    *, draft_systems: dict[str, dict[str, Any]] | None = None, lower_at_beams: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extend the explicit list without changing declared room selections.

    With ``lower_at_beams`` a beam lowers only its own strip. The room keeps its main height.
    """
    from app.services.calculators.clearance_geometry import BEAM_LINING_GAP_MM, beam_drop_rows, split_ceiling

    supplied = declared.get("ceiling_finishes", [])
    if not isinstance(supplied, list) or any(not isinstance(row, dict) for row in supplied):
        raise ValueError("CEILING_FINISH_SOURCE: expected an explicit list of objects")
    results = list(supplied)
    parameters: list[dict[str, Any]] = []
    default_height = "ceiling_height_m" not in declared
    base_height = declared.get("ceiling_height_m", _DEFAULT_HEIGHT_M)
    if (isinstance(base_height, bool) or not isinstance(base_height, (int, float))
            or not math.isfinite(base_height) or base_height <= 0):
        return results, parameters
    by_code = {entry.code: entry for entry in catalog}
    targets = declared.get("ceiling_targets_m")
    targets = targets if isinstance(targets, dict) else {}
    parking_mode = declared.get("parking_ceiling_mode")
    selected_rooms = {str(row.get("room_id")) for row in supplied}
    wall_rooms: dict[str, list[dict[str, Any]]] = {}
    for wall in geometry["walls"]:
        wall_rooms.setdefault(wall["room_id"], []).append(wall)
    openings_by_room: dict[str, list[dict[str, Any]]] = {}
    for opening in geometry["openings"]:
        openings_by_room.setdefault(opening["room_id"], []).append(opening)
    floors = sorted(geometry["floors"], key=lambda floor: floor["level_z_m"])
    floor_number_by_id = {floor["id"]: int(floor["floor_number"]) for floor in floors}
    # Collect structural beams (if present in snapshot) to check real under-beam clearance (P-09)
    raw_beams: list[dict[str, Any]] = []
    for beam_list in (
        (geometry.get("civil_v2") or {}).get("beams") or (),
        (geometry.get("ancillary_geometry") or {}).get("beams") or (),
    ):
        for b in beam_list:
            if isinstance(b, dict) and "start_x_m" in b and "top_z_m" in b:
                raw_beams.append(b)
    overhead = {
        lower["id"]: (
            (upper["level_z_m"] - upper["slab_thickness_m"]) * 1000,
            read_floor_plate_region_mm(
                upper["floor_plate_source"], floor_id=upper["id"], floor_number=upper["floor_number"],
            ), {"source_id": upper["id"], "geometry_sha256": upper["floor_plate_source"]["profile_sha256"],
                "kind": "upper_slab"},
        )
        for lower, upper in zip(floors, floors[1:]) if upper.get("floor_plate_source")
    }
    roof_regions = _roof_overhead(geometry) if default_height else []
    level_by_floor = {floor["id"]: floor["level_z_m"] * 1000 for floor in floors}
    stairs = {}
    if default_height and any(opening.get("opening_subtype") == "stair_passage" for opening in geometry["openings"]):
        from app.services.calculators.stair_access import validate_stair_access_snapshot

        validate_stair_access_snapshot(geometry)
        stairs = {shaft["id"]: shaft["properties"]["stair_geometry"]
                  for shaft in geometry["ancillary_geometry"].get("stair_shafts", [])
                  if "stair_geometry" in (shaft.get("properties") or {})}

    for room in sorted(geometry["rooms"], key=lambda row: row["id"]):
        room_id = room["id"]
        room_type = room["room_type"]
        environment = _ROOM_ENVIRONMENT.get(room_type)
        if room_id in selected_rooms or environment is None or room.get("status") != "preliminary":
            continue
        if room_type == "parking" and parking_mode in ("exposed_roof", "exposed_slab"):
            continue
        walls = wall_rooms.get(room_id, [])
        if not walls:
            continue
        raw_target = targets.get(room_type)
        target: float | None = (
            float(raw_target)
            if isinstance(raw_target, (int, float))
            and not isinstance(raw_target, bool)
            and math.isfinite(raw_target)
            and raw_target > 0
            else None
        )
        preferred_height = target if target is not None and (default_height or room_type == "parking") else base_height
        if draft_systems is not None:
            data = draft_systems.get(environment, {})
            if not data.get("code"):
                continue
            code = data["code"]
            entry_id = None
        else:
            entry = by_code.get(_FINISH_CODE[environment])
            if entry is None:
                continue
            data = entry.data or {}
            code = entry.code
            entry_id = str(entry.id)
        if (data.get("environment") != environment or data.get("source_status") != "PROVISIONAL"
                or not data.get("source_url") or not data.get("source_section")):
            continue
        slab = overhead.get(room["floor_id"])
        vertices = sorted(
            (row for row in geometry["boundaries"] if row["room_id"] == room_id),
            key=lambda row: row["vertex_order"],
        )
        thickness = data.get("board_thickness_mm")
        if len(vertices) < 3 or type(thickness) is not int or thickness <= 0:
            continue
        outline = Polygon([(row["x_m"] * 1000, row["y_m"] * 1000) for row in vertices])
        if not outline.is_valid or outline.is_empty:
            continue
        # Check structural beam soffit directly above this room (e.g. Floor 2 beams over integrated carport, P-09)
        room_floor_num = floor_number_by_id.get(room["floor_id"], 1)
        beam_soffit_mm: float | None = None
        room_beams: list[dict[str, Any]] = []
        if slab is not None and raw_beams:
            upper_fl_num = room_floor_num + 1
            for b in raw_beams:
                if int(b.get("floor_number") or 0) != upper_fl_num:
                    continue
                b_line = LineString(
                    [
                        (float(b["start_x_m"]) * 1000.0, float(b["start_y_m"]) * 1000.0),
                        (float(b["end_x_m"]) * 1000.0, float(b["end_y_m"]) * 1000.0),
                    ]
                )
                b_half_w = float(b.get("width_m") or 0.20) * 500.0
                if outline.intersects(b_line.buffer(b_half_w)):
                    room_beams.append(b)
                    soffit = (float(b["top_z_m"]) - float(b.get("depth_m") or 0.40)) * 1000.0
                    if beam_soffit_mm is None or soffit < beam_soffit_mm:
                        beam_soffit_mm = soffit
        beam_clear_height: float | None = None
        if beam_soffit_mm is not None:
            clear_mm = beam_soffit_mm - level_by_floor[room["floor_id"]] - thickness - BEAM_LINING_GAP_MM
            if clear_mm >= 2100.0:
                beam_clear_height = round(clear_mm / 1000.0, 3)

        reservation = float(data.get("frame_reservation_mm") or 0.)
        candidate_heights = list(dict.fromkeys(
            h for h in (preferred_height, base_height, beam_clear_height, 2.40 if reservation else None)
            if h is not None
        ))
        remote_windows: list[str] = []
        if reservation:
            # Stair enclosure glazing belongs administratively to the adjacent hall.
            # Only omit its height constraint when the aperture lies outside the ceiling polygon.
            for op in openings_by_room.get(room_id, []):
                if (op.get("properties") or {}).get("stairwell_window") is not True:
                    continue
                host = next((w for w in walls if w["id"] == op["wall_segment_id"]
                             and w.get("wall_type_code") == "stairwell_exterior_enclosure"), None)
                if host is None:
                    continue
                line = LineString([(host["start_x_m"] * 1000, host["start_y_m"] * 1000),
                                   (host["end_x_m"] * 1000, host["end_y_m"] * 1000)])
                lo = op["position_along_wall_m"] * 1000
                hi = lo + op["width_m"] * 1000
                if 0 <= lo < hi <= line.length and host.get("thickness_m"):
                    aperture = LineString([line.interpolate(lo), line.interpolate(hi)])
                    if aperture.distance(outline) > host["thickness_m"] * 500:
                        remote_windows.append(op["id"])
        for height in candidate_heights:
            if min(wall["height_m"] for wall in walls) <= height:
                continue
            taller_openings = [opening for opening in openings_by_room.get(room_id, [])
                               if opening.get("id") not in remote_windows
                               and opening["sill_height_m"] + opening["height_m"] > height]
            if taller_openings and not default_height:
                continue
            ceiling_level = level_by_floor[room["floor_id"]] + height*1000
            drops: list[dict[str, Any]] = []
            if lower_at_beams and room_beams:
                lowered = beam_drop_rows(
                    outline, room_beams, spec_id=geometry["spec_id"], room_id=room_id,
                    floor_z_mm=level_by_floor[room["floor_id"]], ceiling_mm=height * 1000, board_mm=float(thickness),
                )
                if lowered is None or any(
                    _ceiling_stair_separation(
                        Polygon(drop["polygon_mm"]), level_by_floor[room["floor_id"]] + drop["height_above_floor_mm"],
                        _openings_below(drop, openings_by_room.get(room_id, []), walls), stairs,
                    ) is None for drop in lowered
                ):
                    continue
                drops = lowered
            elif beam_soffit_mm is not None and ceiling_level + thickness > beam_soffit_mm - 1e-3:
                continue
            stair_sources = _ceiling_stair_separation(outline, ceiling_level, taller_openings, stairs)
            if stair_sources is None:
                continue
            clearance = _DRAFT_SERVICE_CLEARANCE_MM if default_height else 0.
            supporting_regions = []
            support_sources = []
            roof_domain = outline
            if slab is not None:
                slab_z, slab_region, slab_source = slab
                slab_contact = outline.intersection(slab_region)
                if slab_contact.area > 1e-6:
                    if ceiling_level + thickness + clearance >= slab_z:
                        continue
                    supporting_regions.append(slab_contact)
                    support_sources.append(slab_source)
                    roof_domain = outline.difference(slab_region)
            for region, roof_geometry, source in roof_regions:
                contact = roof_domain.intersection(region)
                if contact.area > 1e-6:
                    # The eave can be lower than every point above this room.
                    # Check the underside over the same area used as support.
                    minimum_z = minimum_roof_elevation_mm(roof_geometry, contact)
                    if minimum_z is None or ceiling_level + thickness + clearance + reservation >= minimum_z:
                        continue
                    supporting_regions.append(contact)
                    support_sources.append({**source, "minimum_underside_mm": round(minimum_z, 3)})
            if not supporting_regions or outline.difference(unary_union(supporting_regions)).area > 1e-6:
                continue
            break
        else:
            continue
        finish_id = str(uuid.uuid5(uuid.UUID(geometry["spec_id"]), f"ceiling:{room_id}"))
        face_area_m2 = round(split_ceiling(outline, drops, height * 1000)[1] / 1_000_000, 6) if drops else 0.
        results.append({
            "schema": "scaffold.ceiling_finish/1", "finish_id": finish_id, "room_id": room_id,
            "floor_id": room["floor_id"], "height_above_floor_mm": height * 1000,
            "material_ref": code, "source_status": "derived_preliminary", "pattern": {"kind": "plain"},
            "source_ref": {
                "source_id": geometry["spec_id"], "source_path": f"architecture.ceiling_finishes[{len(results)}]",
            },
            **({"beam_drops": drops} if drops else {}),
        })
        parameters.append({
            "room_id": room_id, "finish_id": finish_id, "height_above_floor_mm": height * 1000,
            "net_finish_area_m2": outline.area / 1_000_000, "height_unit": "mm",
            "height_source": (
                f"architecture.ceiling_targets_m.{room_type}" if target is not None and height == target
                else "Derived from measured beam soffit" if beam_clear_height is not None and height == beam_clear_height
                else "HIP frame clearance fallback 2.40 m" if reservation and height == 2.40
                else "Level 2 preliminary 2.60 m datum" if default_height else "architecture.ceiling_height_m"
            ),
            **({"target_height_above_floor_mm": target * 1000,
                "target_met": ceiling_target_fields(results[-1], target)["status"] == "MODELED_TARGET_REACHED"}
               if target is not None else {}),
            **({
                "beam_soffit_z_mm": round(beam_soffit_mm, 1),
                "actual_min_clear_under_beam_m": round(
                    (beam_soffit_mm - level_by_floor[room["floor_id"]]) / 1000.0, 3
                ),
            } if beam_soffit_mm is not None else {}),
            **({"disjoint_stair_window_ids": remote_windows} if remote_windows else {}),
            **({"drop_face_area_m2": face_area_m2,
                "beam_drops": [{k: drop[k] for k in ("drop_id", "beam_id", "beam_code", "height_above_floor_mm")}
                               for drop in drops]} if drops else {}),
            "service_clearance_mm": clearance, "catalog_entry_id": entry_id,
            "catalog_code": code, "catalog_source": data, "status": "PRELIMINARY",
            "overhead_basis": "Full overhead coverage from frozen slab or roof geometry; suspension and MEP clearance remain for review",
            "overhead_sources": support_sources,
            **({"stair_passage_clearance_sources": stair_sources} if stair_sources else {}),
            "review_status": "ENGINEER REVIEW REQUIRED",
        })
    return results, parameters


_PRELIMINARY_INSULATION = {
    "catalog_code": "INSUL-GLASS-75-ABOVE-CEILING",
    "thickness_mm": 75,
    "reference_product": "DURAONE foil-faced glass wool 75 mm",
    "reference_roll_area_m2": 2.40,
    "reference_material_thb_per_roll": 299.00,
    "reference_source": "https://www.homepro.co.th/p/1212728",
    "comparison_material_thb_per_roll": 399.00,
    "comparison_source": "https://www.homepro.co.th/p/213895",
    "reference_date": "2026-12-04",
}


def resolve_preliminary_roof_insulation(
    geometry: dict[str, Any], ceiling_parameters: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Use the verified ceiling region where the whole habitable room is roof-backed."""
    rooms = {room["id"]: room for room in geometry["rooms"]}
    metal_materials = {"metal_sheet", "metal_sheet_solar_ready", "standing_seam_metal_sheet"}
    metal_roofs = {roof["id"] for roof in geometry["ancillary_geometry"]["roof_planes"]
                   if roof.get("material") in metal_materials}
    habitable = {"living_room", "bedroom", "dining_room", "office"}
    regions = []
    for ceiling in ceiling_parameters:
        sources = ceiling["overhead_sources"]
        room = rooms[ceiling["room_id"]]
        if (room["room_type"] not in habitable or not sources
                or any(source["kind"] != "roof_projection" or source["source_id"] not in metal_roofs
                       for source in sources)
                or ceiling["service_clearance_mm"] < 100):
            continue
        regions.append({
            **_PRELIMINARY_INSULATION,
            "id": str(uuid.uuid5(uuid.UUID(ceiling["finish_id"]), "above-ceiling-insulation")),
            "room_id": room["id"], "room_type": room["room_type"], "room_name": room["name"],
            "finish_id": ceiling["finish_id"], "net_area_m2": ceiling["net_finish_area_m2"],
            "roof_ids": [{**source} for source in sources], "status": "PRELIMINARY",
        })
    return regions
