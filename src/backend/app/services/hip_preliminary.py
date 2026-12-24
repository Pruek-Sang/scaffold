"""Coordinated section and RCP defaults for new fixed-frame HIP designs."""

from copy import deepcopy
import math
from typing import Any

from app.services.calculators.estimate_reference import preliminary_price_data
from app.services.calculators.opening_layout import (
    DerivedOpening,
    OpeningSectionAssemblyProfile,
    apply_opening_assembly_selections,
)

REFERENCE = "SCAFFOLD_RF05_HIP_CAD.md"
STOREY_PROFILE = "SCAFFOLD-HIP-VEHICLE-STOREY/1"
# Purlins and rafters hang below the roof control surface.
ROOF_FRAME_RESERVATION_MM = 320.
GROUND_LIVING_CEILING_M = 2.80


def _is_fixed_frame(pilot: Any) -> bool:
    return (isinstance(pilot, dict) and pilot.get("archetype_id") == "SC-2F-HIP"
            and pilot.get("frame_study") == "fixed-frame-1217-v1")


def apply_storey_height(spec: dict[str, Any], pilot: Any) -> None:
    """Set the lowest storey that keeps the vehicle height below the reserved bay beam.

    The value is absolute, so another revision of the same design never adds to it. A height
    entered by the owner or an engineer stays as entered and the run reports its clearance.
    """
    from app.services.calculators.clearance_geometry import VEHICLE_BEAM_RESERVATION_MM, VEHICLE_CLEAR_MM

    engineering = spec.get("engineering")
    if engineering is None and _is_fixed_frame(pilot):
        engineering = spec["engineering"] = {}
    if not isinstance(engineering, dict):
        return
    held = engineering.get("floor_to_floor_m")
    if held is not None and (not isinstance(held, dict) or held.get("source") != "system_default"):
        return
    if not _is_fixed_frame(pilot):
        if isinstance(held, dict) and held.get("profile_id") == STOREY_PROFILE and "replaced_default" in held:
            # Leaving this house type returns to the normal default for the next layout.
            engineering["floor_to_floor_m"] = deepcopy(held["replaced_default"])
        return
    replaced = held.get("replaced_default", held) if isinstance(held, dict) else {
        "value": 3.0, "source": "system_default", "confidence": 0.6, "unit": "m",
        "source_status": "derived_preliminary", "profile_id": "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STOREY/1"}
    engineering["floor_to_floor_m"] = {
        "value": round((VEHICLE_CLEAR_MM + VEHICLE_BEAM_RESERVATION_MM) / 1000, 3),
        "source": "system_default", "confidence": 0.6, "unit": "m", "source_status": "derived_preliminary",
        "profile_id": STOREY_PROFILE, "replaced_default": deepcopy(replaced),
        "basis": {"vehicle_clear_mm": VEHICLE_CLEAR_MM, "beam_reservation_mm": VEHICLE_BEAM_RESERVATION_MM,
                  "step_mm": 1.0},
    }


def raises_upper_walls(spec: dict[str, Any]) -> bool:
    """Designs saved with the earlier automatic 3.00 m storey keep their own roof datum."""
    held = (spec.get("engineering") or {}).get("floor_to_floor_m")
    targets = (spec.get("architecture") or {}).get("ceiling_targets_m")
    return (isinstance(held, dict) and isinstance(targets, dict) and bool(targets)
            and (held.get("source") in ("user", "engineer") or held.get("profile_id") == STOREY_PROFILE))


def main_ceiling_mm(spec: dict[str, Any], room_types: set[str]) -> float:
    targets = (spec.get("architecture") or {}).get("ceiling_targets_m") or {}
    return max(float(targets.get(kind, 2.60)) for kind in room_types) * 1000


def raised_wall_height_mm(
    *, floor_z_mm: float, ceiling_mm: float, wall_top_mm: float, roof_underside_mm: float, wall_height_mm: float,
) -> tuple[float, dict[str, Any]]:
    """Use the smallest persisted wall height that clears the roof frame."""
    from app.services.calculators.preliminary_ceiling_catalog import _DRAFT_SERVICE_CLEARANCE_MM

    board = float(ceilings()["interior_dry"]["board_thickness_mm"])
    needed = ceiling_mm + board + _DRAFT_SERVICE_CLEARANCE_MM + ROOF_FRAME_RESERVATION_MM
    # The roof moves with the wall head. Measure that fixed distance, not the previous lift.
    rise = roof_underside_mm - wall_top_mm
    # WallSegment.height_m is NUMERIC(6, 2). An extra millimetre stored only
    # on Opening.height_m would leave the aperture and roof off their host.
    step = 10.0
    height = max(math.ceil(wall_height_mm / step), math.floor((needed - rise) / step) + 1) * step
    return height, {
        "rule": "scaffold.hip_upper_wall_height/1", "lift_mm": round(height - wall_height_mm, 6), "step_mm": step,
        "base_wall_height_mm": wall_height_mm, "wall_height_mm": height, "ceiling_height_mm": ceiling_mm,
        "required_above_floor_mm": needed, "roof_underside_above_floor_mm": round(height + rise, 6),
        "floor_z_mm": floor_z_mm,
    }


def sections(openings: list[DerivedOpening], selections: dict[str, Any]) -> list[DerivedOpening]:
    result = []
    for opening in openings:
        kind = opening.opening_type
        if (kind in selections or kind not in ("door", "window")
                or opening.opening_subtype not in ("single_swing", "entry_single_swing", "sliding", "sliding_window")
                or opening.section_assembly_profile is not None or opening.assembly_profile is None):
            result.append(opening)
            continue
        depth = OpeningSectionAssemblyProfile(
            profile_id=f"HIP-{kind.upper()}-SECTION-PRELIM-v1",
            opening_type=kind, frame_depth_mm=100., sash_depth_mm=60.,
            infill_depth_mm=6. if kind == "window" else 35., center_offset_mm=10.,
            source_status="derived_preliminary", source_rule=f"{REFERENCE}#sections",
        )
        result.extend(apply_opening_assembly_selections(
            [opening], {kind: {"face": opening.assembly_profile.as_dict(), "section": depth.as_dict()}}
        ))
    return result


def ceilings() -> dict[str, dict[str, Any]]:
    sha = preliminary_price_data()["sha256"]
    return {environment: {
        "environment": environment, "source_status": "PROVISIONAL",
        "source_url": REFERENCE, "source_section": "RCP", "price_source_sha256": sha,
        "board_thickness_mm": 9, "code": "ARCH-CEIL-GYP9",
        **({"board": "MoistBloc"} if environment == "interior_humid" else {}),
    } for environment in ("interior_dry", "interior_humid")}


def living_target(geometry: dict[str, Any], targets: dict[str, Any]) -> dict[str, float]:
    """Aim the living room at the project's ground storey ceiling. Beam strips are still measured."""
    ground = min(geometry["floors"], key=lambda f: f["floor_number"])["id"]
    floors = {room["floor_id"] for room in geometry["rooms"] if room["room_type"] == "living_room"}
    target = targets.get("living_room")
    if floors != {ground} or (target is not None and not (type(target) in (int, float) and target < GROUND_LIVING_CEILING_M)):
        return {}
    return {"living_room": GROUND_LIVING_CEILING_M}


def review(geometry: dict[str, Any], finishes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Register uncovered areas without measuring a board there."""
    by_room = {row["room_id"]: row for row in finishes}
    result = []
    for room in geometry["rooms"]:
        key = room["id"]
        kind = room["room_type"]
        finish = by_room.get(key)
        status = {"parking": "EXPOSED_SLAB_REVIEW", "terrace": "OPEN_TERRACE_REVIEW"}.get(
            kind, "NEEDS_OVERHEAD_OR_CLEARANCE")
        result.append({"room_id": key, "room_type": kind, "floor_id": room["floor_id"],
                       "decision": "PRELIMINARY_BOARD" if finish else status,
                       "finish_id": finish["finish_id"] if finish else None, "basis": REFERENCE + "#rcp"})
    return result


def _stair_review(
    geometry: dict[str, Any], shaft: dict[str, Any], finishes: list[dict[str, Any]],
    frame: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check a fixed-frame two-storey stair without rewriting the signed surface model."""
    from app.services.calculators.clearance_geometry import ceiling_room_geometry, frame_obstacles, stair_headroom
    from app.services.calculators.stair_access import validate_stair_access_snapshot

    validate_stair_access_snapshot(geometry)
    stair = shaft["properties"]["stair_geometry"]
    owner = str(geometry["design_run_id"])
    upper = next(f for f in geometry["floors"] if f["floor_number"] == shaft["top_floor_number"])
    plate = upper.get("floor_plate_source") or {}
    top = upper["level_z_m"] * 1000
    rows: list[dict[str, Any]] = [{**r, "top_z_mm": top} for r in frame if r["kind"] in {"beam", "slab"}]
    gaps = []
    if not any(r["kind"] == "beam" for r in rows):
        gaps.append("STAIR_BEAMS_MISSING")
    if not any(ref["shaft_id"] == shaft["id"] and ref["geometry_sha256"] == stair["geometry_sha256"]
               and ref["upper_void_applied"] for ref in plate.get("source_stair_refs", [])):
        gaps.append("STAIR_SLAB_VOID_MISSING")
    access = {o["id"] for o in geometry["openings"]
              if ((o.get("properties") or {}).get("stair_access") or {}).get("stair_shaft_id") == shaft["id"]}
    if len(access) != 2:
        gaps.append("STAIR_PASSAGES_MISSING")
    rows.extend({**r, "top_z_mm": top} for r in frame if r["id"] in access)
    rows.extend(r for r in frame_obstacles(geometry, upper["id"]) if r["id"] in access)
    for finish in finishes:
        room = ceiling_room_geometry(geometry, finish)
        for part in room["regions"]:
            rows.append({**part, "kind": "ceiling", "run_id": owner, "bottom_z_mm": part["ceiling_z_mm"],
                         "top_z_mm": top if room["floor_id"] != upper["id"] else math.inf})
    for roof in geometry["ancillary_geometry"]["roof_planes"]:
        model = (roof.get("properties") or {}).get("solved_geometry") or {}
        for face in model.get("faces", []):
            rows.append({"id": f"{roof['id']}:{face['id']}", "kind": "roof", "run_id": owner,
                         "underside_mm": [[x, y, z - ROOF_FRAME_RESERVATION_MM]
                                          for x, y, z in face["vertices_mm"]]})
    result = stair_headroom(stair, rows, run_id=owner, shaft_id=str(shaft["id"]))
    result["gaps"].extend(gaps)
    if gaps and result["status"] == "PASS":
        result["status"] = "NEEDS_DATA"
    result["frame_reservation_mm"] = ROOF_FRAME_RESERVATION_MM
    result["limits"] = ["services", "guard_assembly", "roof_fixings"]
    return result


def read_stair_clearance(spec: dict[str, Any], run_id: object) -> dict[str, Any] | None:
    """Reconcile the stored headroom with this Run before printing the result."""
    from app.services.calculators.clearance_geometry import frame_obstacles

    if "hip_stair_clearance" not in spec:
        return None
    source = spec["architecture_geometry"]
    if str(source["design_run_id"]) != str(run_id):
        raise ValueError(f"Stair headroom belongs to another Run, expected {run_id}")
    shaft, = source["ancillary_geometry"]["stair_shafts"]
    lower = min(source["floors"], key=lambda f: f["floor_number"])
    measured = _stair_review(source, shaft, spec["architecture"]["ceiling_finishes"],
                             frame_obstacles(source, lower["id"]))
    if measured != spec["hip_stair_clearance"]:
        raise ValueError(f"Stair headroom mismatch for Run {run_id} shaft {shaft['id']}")
    return measured


def coordinate(geometry: dict[str, Any], snapshot: dict[str, Any], declared: dict[str, Any]) -> None:
    """Repeat overhead checks once Civil V2 beam sizes and framing depths exist."""
    from app.services.calculators.preliminary_ceiling_catalog import (
        ceiling_target_fields, resolve_preliminary_ceiling_finishes, resolve_preliminary_roof_insulation,
    )

    from app.services.calculators.clearance_geometry import frame_obstacles, review_vehicle_route

    anc = geometry["ancillary_geometry"]
    # Civil V2 owns the final frame. Its beams replace the earlier grid sketch.
    coordinated = {**geometry, "ancillary_geometry": {
        **anc, "beams": anc.get("beams_v2") or anc.get("beams", []),
    }}
    systems = ceilings()
    if snapshot.get("hip_roof_framing"):
        for item in systems.values():
            item["frame_reservation_mm"] = ROOF_FRAME_RESERVATION_MM
    finishes, parameters = resolve_preliminary_ceiling_finishes(
        coordinated, declared, [], draft_systems=systems, lower_at_beams=True,
    )
    architecture = snapshot["architecture"]
    architecture["ceiling_finishes"] = finishes
    if "above_ceiling_insulation" in architecture:
        architecture["above_ceiling_insulation"] = resolve_preliminary_roof_insulation(geometry, parameters)
    snapshot["preliminary_ceiling_parameter_register"] = parameters
    snapshot["hip_ceiling_review"] = review(geometry, finishes)
    by_room = {row["room_id"]: row for row in finishes}
    for target in snapshot["brief_ceiling_targets"]:
        target.update(ceiling_target_fields(by_room.get(target["room_id"]), target["target_m"]))
    shafts = anc.get("stair_shafts") or []
    lower = min(geometry["floors"], key=lambda f: f["floor_number"])
    frame = frame_obstacles(geometry, lower["id"])
    if len(shafts) == 1 and (shafts[0].get("properties") or {}).get("stair_geometry"):
        snapshot["hip_stair_clearance"] = _stair_review(geometry, shafts[0], finishes, frame)
    parking = snapshot.get("brief_parking_clearance")
    if isinstance(parking, dict):
        route = review_vehicle_route(geometry)
        parking["vehicle_route"] = route
        if parking.get("ceiling_mode") == "exposed_slab" and route.get("route"):
            from app.services.calculators.clearance_geometry import wall_plate_reservation
            from app.services.calculators.lighting_review import SEALED

            # Dimensional reference for preliminary clearance, separate from procurement.
            # Reserve an installation zone about each fitting/support centre.
            # This is a planning allowance, not a manufacturer's fitting dimension.
            parking["wall_plate_reservation"] = wall_plate_reservation(route["route"])
            parking["pipe_accessory_reservation_mm"] = 300
            parking["luminaire_envelope"] = {
                "schema": "scaffold.surface_light_envelope/1", "status": "PROVISIONAL",
                "room_id": route["route"]["room_id"], "floor_id": route["route"]["floor_id"],
                "reference": SEALED["model"], "order_code": SEALED["code"], "source": SEALED["dimensions"],
                "diameter_mm": SEALED["diameter_mm"], "depth_mm": SEALED["depth_mm"],
            }
        parking["vehicle_clear_required_m"] = route["required_mm"] / 1000
        if route["minimum_mm"] is not None:
            parking["lowest_modeled_opening_or_ceiling_m"] = route["minimum_mm"] / 1000
        # The ceiling target belongs to the exposed slab. Beams and openings use the vehicle height.
        slabs = [row["bottom_z_mm"] for row in frame if row["kind"] == "slab"] if (
            route.get("route") or {}).get("floor_id") == lower["id"] else []
        if slabs:
            level = route["route"]["segments"][0]["surface_mm"][0][2]
            parking["exposed_slab_height_m"] = round((min(slabs) - level) / 1000, 6)
            parking["ceiling_target_shortfall_m"] = round(
                max(0., parking["ceiling_target_m"] - parking["exposed_slab_height_m"]), 3)
        # Pipes and devices join the same test after their own coordinates exist.
        parking["remaining_checks"] = ["services", "external_ramp_levels"] if route["status"] == "PASS" else [
            "continuous_vehicle_path", "beams_doors_and_services"]

