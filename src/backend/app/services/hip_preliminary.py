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


def coordinate(geometry: dict[str, Any], snapshot: dict[str, Any], declared: dict[str, Any]) -> None:
    """Repeat overhead checks once Civil V2 beam sizes and framing depths exist."""
    from app.services.calculators.preliminary_ceiling_catalog import (
        resolve_preliminary_ceiling_finishes, resolve_preliminary_roof_insulation,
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
    heights = {row["room_id"]: row["height_above_floor_mm"] / 1000 for row in finishes}
    for target in snapshot["brief_ceiling_targets"]:
        height = heights.get(target["room_id"])
        target["modeled_height_m"] = height
        target["status"] = ("MODELED_TARGET_REACHED" if height is not None and height >= target["target_m"]
                            else "NEEDS_EVIDENCE")
    parking = snapshot.get("brief_parking_clearance")
    if isinstance(parking, dict):
        route = review_vehicle_route(geometry)
        parking["vehicle_route"] = route
        parking["vehicle_clear_required_m"] = route["required_mm"] / 1000
        if route["minimum_mm"] is not None:
            parking["lowest_modeled_opening_or_ceiling_m"] = route["minimum_mm"] / 1000
        # The ceiling target belongs to the exposed slab. Beams and openings use the vehicle height.
        slabs = [row["bottom_z_mm"] for row in frame_obstacles(geometry, route["route"]["floor_id"])
                 if row["kind"] == "slab"] if "route" in route else []
        if slabs:
            level = route["route"]["segments"][0]["surface_mm"][0][2]
            parking["exposed_slab_height_m"] = round((min(slabs) - level) / 1000, 6)
            parking["ceiling_target_shortfall_m"] = round(
                max(0., parking["ceiling_target_m"] - parking["exposed_slab_height_m"]), 3)
        # Pipes and devices join the same test after their own coordinates exist.
        parking["remaining_checks"] = ["services", "external_ramp_levels"] if route["status"] == "PASS" else [
            "continuous_vehicle_path", "beams_doors_and_services"]

