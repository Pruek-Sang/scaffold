"""Coordinated section and RCP defaults for new fixed-frame HIP designs."""

from typing import Any

from app.services.calculators.estimate_reference import preliminary_price_data
from app.services.calculators.opening_layout import (
    DerivedOpening,
    OpeningSectionAssemblyProfile,
    apply_opening_assembly_selections,
)

REFERENCE = "SCAFFOLD_RF05_HIP_CAD.md"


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

    anc = geometry["ancillary_geometry"]
    coordinated = {**geometry, "ancillary_geometry": {
        **anc, "beams": [*anc.get("beams", []), *anc.get("beams_v2", [])],
    }}
    systems = ceilings()
    if snapshot.get("hip_roof_framing"):
        for item in systems.values():
            item["frame_reservation_mm"] = 320.
    finishes, parameters = resolve_preliminary_ceiling_finishes(coordinated, declared, [], draft_systems=systems)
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

