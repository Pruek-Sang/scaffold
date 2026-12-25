"""Read the beams under the roof against the ceilings of any house, and box those that hang below a board.

The roof frame is designed after the ceilings, so its ring beams and steel tie beams are compared here. A beam that
stands inside a wall stays hidden and needs no box. The main board keeps its height.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any
import uuid

from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from app.services.calculators.clearance_geometry import beam_drop_rows, split_ceiling
from app.services.calculators.roof_structure import KEY as STRUCTURE
from app.services.calculators.roof_support_register import roof_tie_beams
from app.services.calculators.terrace_deck import room_rings, wall_line

Row = dict[str, Any]
SEEN_MM2 = 1.0


def roof_beam_bodies(geometry: Mapping[str, Any]) -> list[Row]:
    """Ring beams and steel tie beams of the last storey, in the row form of the floor beams.

    A ring beam repeats the ID of the floor beam under it, so each body gets an ID of its own. Its floor number is
    one above the last storey, because a floor beam also hangs over the storey below its number.
    """
    ancillary = geometry.get("ancillary_geometry") or {}
    if not geometry.get("floors") or not (ancillary.get(STRUCTURE) or ancillary.get("beams_v2")):
        return []
    number = max(int(f["floor_number"]) for f in geometry["floors"]) + 1
    found = [(r["code"], r["start_mm"], r["end_mm"], r["top_m"], r["width_m"], r["depth_m"]) for r in roof_tie_beams(dict(geometry))]
    found += [(t["code"], t["start_mm"], t["end_mm"], t["top_mm"] / 1000, t["design"]["width_mm"] / 1000, t["design"]["depth_mm"] / 1000)
              for t in (ancillary.get(STRUCTURE) or {}).get("tie_beams") or [] if t.get("design")]
    owner = uuid.UUID(str(geometry["spec_id"])) if found else None
    return [{
        "id": str(uuid.uuid5(owner, f"roof-beam:{code}")), "beam_code": code, "floor_number": number,
        "start_x_m": start[0] / 1000, "start_y_m": start[1] / 1000, "end_x_m": end[0] / 1000, "end_y_m": end[1] / 1000,
        "top_z_m": top, "width_m": width, "depth_m": depth,
    } for code, start, end, top, width, depth in found if owner is not None]


def wall_footprint(geometry: Mapping[str, Any], floor_id: object) -> BaseGeometry:
    """Plan area of the walls of one storey. Whatever stands inside it cannot be seen from a room."""
    return unary_union([wall_line(w).buffer(500 * float(w["thickness_m"]), cap_style="square")
                        for w in geometry.get("walls") or [] if str(w["floor_id"]) == str(floor_id) and w.get("thickness_m")])


def box_roof_beams(geometry: Mapping[str, Any], snapshot: Row) -> None:
    """Add a box under each roof beam that hangs below a derived ceiling. A declared ceiling is never changed."""
    from app.services.calculators.preliminary_ceiling_catalog import ceiling_target_fields

    finishes = {f["room_id"]: f for f in (snapshot.get("architecture") or {}).get("ceiling_finishes") or []}
    parameters = {p["room_id"]: p for p in snapshot.get("preliminary_ceiling_parameter_register") or []}
    bodies = roof_beam_bodies(geometry) if finishes else []
    if bodies:
        top = max(geometry["floors"], key=lambda f: int(f["floor_number"]))
        hidden, rings = wall_footprint(geometry, top["id"]), room_rings(dict(geometry))
        for room_id, finish in finishes.items():
            parameter = parameters.get(room_id)
            if parameter is None or str(finish["floor_id"]) != str(top["id"]) or finish.get("beam_drops"):
                continue
            outline, height = rings[str(room_id)], float(finish["height_above_floor_mm"])
            drops = beam_drop_rows(
                outline, bodies, spec_id=str(geometry["spec_id"]), room_id=str(room_id),
                floor_z_mm=float(top["level_z_m"]) * 1000, ceiling_mm=height,
                board_mm=float(parameter["catalog_source"]["board_thickness_mm"]), hidden=hidden)
            if not drops:
                continue
            finish["beam_drops"] = drops
            soffit = min(d["beam_soffit_z_mm"] for d in drops)
            parameter.update(
                drop_face_area_m2=round(split_ceiling(outline, drops, height)[1] / 1_000_000, 6),
                beam_drops=[{k: d[k] for k in ("drop_id", "beam_id", "beam_code", "height_above_floor_mm")} for d in drops],
                beam_soffit_z_mm=round(soffit, 1),
                actual_min_clear_under_beam_m=round(soffit / 1000 - float(top["level_z_m"]), 3))
            if "target_met" in parameter:
                parameter["target_met"] = ceiling_target_fields(
                    finish, parameter["target_height_above_floor_mm"] / 1000)["status"] == "MODELED_TARGET_REACHED"
    pierced: dict[str, float] = {}
    for row in beams_through_ceilings(geometry, finishes.values()) if finishes else []:
        height_mm = float(row["height_mm"])
        pierced[row["room_id"]] = min(height_mm, pierced.get(row["room_id"], height_mm))
    for target in snapshot.get("brief_ceiling_targets") or []:
        room_id, aim = target["room_id"], target["target_m"]
        target.update(ceiling_target_fields(finishes.get(room_id), aim))
        if room_id in pierced:
            target["exposed_beam_height_m"] = round(pierced[room_id] / 1000, 4)
            if pierced[room_id] < 1000 * aim:
                target["status"] = "MODELED_BELOW_TARGET"


def beams_through_ceilings(geometry: Mapping[str, Any], finishes: Iterable[Mapping[str, Any]]) -> list[Row]:
    """Floor and roof beams that hang below the board of a room, outside its walls and its own boxes."""
    ancillary = geometry.get("ancillary_geometry") or {}
    beams = [*(ancillary.get("beams_v2") or ancillary.get("beams") or []), *roof_beam_bodies(geometry)]
    floors, rings = {str(f["id"]): f for f in geometry["floors"]}, room_rings(dict(geometry))
    owner = {str(r["id"]): str(r["floor_id"]) for r in geometry["rooms"]}
    walls: dict[str, BaseGeometry] = {}
    rows: list[Row] = []
    for finish in finishes:
        room_id = str(finish["room_id"])
        floor = floors.get(owner.get(room_id, ""))
        if floor is None or room_id not in rings or not finish.get("height_above_floor_mm"):
            continue
        key = str(floor["id"])
        if key not in walls:
            walls[key] = wall_footprint(geometry, key)
        for beam in beams:
            if (int(beam.get("floor_number") or 0) != int(floor["floor_number"]) + 1
                    or any(beam.get(k) is None for k in ("top_z_m", "depth_m", "width_m", "start_x_m"))):
                continue
            under = 1000 * (float(beam["top_z_m"]) - float(beam["depth_m"]) - float(floor["level_z_m"]))
            if under >= float(finish["height_above_floor_mm"]) - 0.5:
                continue
            body = LineString([(1000 * float(beam["start_x_m"]), 1000 * float(beam["start_y_m"])),
                               (1000 * float(beam["end_x_m"]), 1000 * float(beam["end_y_m"]))]).buffer(
                                   500 * float(beam["width_m"]), cap_style="flat")
            boxes = [Polygon(d["polygon_mm"]) for d in finish.get("beam_drops") or [] if d["height_above_floor_mm"] <= under + 0.5]
            seen = body.intersection(rings[room_id]).difference(walls[key]).difference(unary_union(boxes).buffer(0.01))
            if seen.area > SEEN_MM2:
                at = seen.representative_point()
                rows.append({"room_id": room_id, "beam_code": str(beam.get("beam_code") or beam["id"]),
                             "beam_id": str(beam["id"]), "height_mm": round(under, 3), "at_mm": (at.x, at.y)})
    return rows
