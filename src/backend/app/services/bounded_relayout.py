"""Bounded architectural room re-layout inside company-approved envelopes (#139 / CP2).

Discipline: Architecture (room program, bounded re-layout policy, and external proposal intake).
The only supported change is a swap of two rooms. Room spans, walls and openings stay where the
calculated source run has them. Only the occupants change. Uses the existing OR-Tools CP-SAT solver (`place_fixed_rooms`) with locked elements held fixed
via `ProtectedLayoutConstraints`. A feasible rectangle layout does not establish that
openings, furniture or circulation are valid for the changed model.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.archetype_catalog import load_reference_catalog_v2, supports_bounded_relayout
from app.services.calculators.bounded_room_layout import (
    BoundedLayoutInfeasible,
    place_fixed_rooms,
)
from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import (
    CARPORT_OPEN_SIDE_SUBTYPE,
    CASED_OPENING_SUBTYPE,
    ENTRY_ROOM_TYPES,
    PRIVATE_TRANSIT_TYPES,
    VEHICLE_OPEN_FRONT_SUBTYPE,
    WINDOW_ROOM_TYPES,
    evaluate_public_circulation_connections,
)
from app.services.calculators.protected_layout_constraints import (
    ProtectedLayoutConstraints,
)
from app.services.pilot_layout import FIXED_FRAME, HIP, MUJI, reflect_span

WALL_THICKNESS_M = 0.15
THAI_MIN_BEDROOM_CLEAR_WIDTH_M = 2.50
THAI_MIN_BEDROOM_NET_AREA_M2 = 8.0
THAI_MIN_CORRIDOR_CLEAR_WIDTH_M = 0.90

STAIR_PASSAGE_SUBTYPE = "stair_passage"
DOOR_SUBTYPES = frozenset({"single_swing", "entry_single_swing", CASED_OPENING_SUBTYPE})
OPEN_SIDE_SUBTYPES = frozenset({
    CARPORT_OPEN_SIDE_SUBTYPE, VEHICLE_OPEN_FRONT_SUBTYPE, STAIR_PASSAGE_SUBTYPE, "terrace_open_side",
})

# Room code, name, type, then left, front, right and back in metres.
Span = tuple[str, str, str, float, float, float, float]


class EditableZone(BaseModel):
    """Rectangular interior region within which bounded re-layout may rearrange rooms."""

    model_config = ConfigDict(extra="forbid")

    floor_number: int = Field(..., ge=1, le=2)
    x_min_m: float = Field(..., ge=0.0)
    y_min_m: float = Field(..., ge=0.0)
    x_max_m: float = Field(..., gt=0.0)
    y_max_m: float = Field(..., gt=0.0)
    allowed_room_types: list[str] = Field(
        default_factory=lambda: ["living_room", "dining_room", "bedroom", "hallway", "study"]
    )
    min_bedroom_clear_width_m: float = Field(default=THAI_MIN_BEDROOM_CLEAR_WIDTH_M, ge=2.0)
    min_bedroom_net_area_m2: float = Field(default=THAI_MIN_BEDROOM_NET_AREA_M2, ge=6.0)
    min_corridor_clear_width_m: float = Field(default=THAI_MIN_CORRIDOR_CLEAR_WIDTH_M, ge=0.85)
    step_m: float = Field(default=0.05, gt=0.0, le=0.5)

    @model_validator(mode="after")
    def _check_bounds(self) -> EditableZone:
        if self.x_max_m <= self.x_min_m or self.y_max_m <= self.y_min_m:
            raise ValueError("EditableZone max coordinates must exceed min coordinates")
        return self


class LayoutPolicy(BaseModel):
    """Versioned company layout policy constraining bounded re-layout proposals."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_id: Literal["scaffold.layout_policy/1"] = Field(
        default="scaffold.layout_policy/1", alias="schema"
    )
    policy_version: str = Field(default="1.0.0", min_length=1)
    archetype_id: Literal["SC-1F-MUJI", "SC-2F-HIP"]
    units: Literal["m"] = "m"
    coordinate_system: Literal["WCS_Z_UP"] = "WCS_Z_UP"
    mirror_x: bool = False
    parking_side: Literal["left", "right"] = "left"
    envelope_width_m: float = Field(..., gt=0.0)
    envelope_depth_m: float = Field(..., gt=0.0)
    min_bedrooms: int = Field(..., ge=1, le=6)
    max_bedrooms: int = Field(..., ge=1, le=6)
    allowed_bathrooms: list[int] = Field(..., min_length=1)
    allowed_parking_counts: list[int] = Field(..., min_length=1)
    locked_room_codes: list[str] = Field(default_factory=list)
    locked_wall_sides: list[str] = Field(default_factory=lambda: ["front"])
    locked_opening_subtypes: list[str] = Field(default_factory=list)
    editable_zones: list[EditableZone] = Field(default_factory=list)
    escalation_triggers: list[str] = Field(
        default_factory=lambda: [
            "envelope_expansion_required",
            "locked_room_or_facade_modification",
            "wet_core_or_stair_relocation",
        ]
    )

    @model_validator(mode="after")
    def _check_consistency(self) -> LayoutPolicy:
        if self.max_bedrooms < self.min_bedrooms:
            raise ValueError("max_bedrooms must be >= min_bedrooms")
        expected_side = "right" if self.mirror_x else "left"
        if self.parking_side != expected_side:
            raise ValueError(
                f"parking_side={self.parking_side!r} conflicts with mirror_x={self.mirror_x}"
            )
        return self


class LayoutChangeRequest(BaseModel):
    """Single structured edit request from 2D, numeric controls, or Thai prompt parser."""

    model_config = ConfigDict(extra="forbid")

    swap: tuple[str, str] | None = None
    target_bedrooms: int | None = Field(default=None, ge=1, le=8)
    target_bathrooms: int | None = Field(default=None, ge=1, le=6)
    target_parking_count: int | None = Field(default=None, ge=0, le=4)
    mirror_x: bool | None = None
    source_run_id: str | None = None
    source_revision_id: str | None = None
    request_sequence: int = Field(default=1, ge=1)


class ProposalRoom(BaseModel):
    """Single room inside an external HouseModelProposal (AI or manual import)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    floor_number: int = Field(..., ge=1, le=4)
    room_code: str = Field(..., min_length=1)
    room_type: str = Field(..., min_length=1)
    x_m: float
    y_m: float
    width_m: float = Field(..., gt=0.0)
    length_m: float = Field(..., gt=0.0)
    source_image_ref: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    certainty: Literal["confirmed", "calculated", "inferred", "missing"] = "inferred"


class ProposalOpening(BaseModel):
    """Single door or window inside an external HouseModelProposal."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    host_wall_id: str = Field(..., min_length=1)
    opening_type: Literal["door", "window", "opening"]
    width_m: float = Field(..., gt=0.0)
    height_m: float = Field(..., gt=0.0)
    sill_height_m: float = Field(default=0.0, ge=0.0)
    source_image_ref: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class ProposalWall(BaseModel):
    """Single wall segment inside an external HouseModelProposal."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    floor_number: int = Field(..., ge=1, le=4)
    start_m: tuple[float, float]
    end_m: tuple[float, float]
    thickness_m: float = Field(..., gt=0.0, le=0.6)
    height_m: float = Field(..., gt=1.8, le=6.0)
    is_exterior: bool = True
    source_image_ref: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _nonzero_length(self) -> ProposalWall:
        if math.hypot(self.end_m[0] - self.start_m[0], self.end_m[1] - self.start_m[1]) <= 0.05:
            raise ValueError(f"Wall {self.id} has degenerate zero length")
        return self


class HouseModelProposal(BaseModel):
    """Provider-agnostic intake contract for future AI/manual house drafts (never auto-approves)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_id: Literal["scaffold.house_model_proposal/1"] = Field(
        default="scaffold.house_model_proposal/1", alias="schema"
    )
    units: Literal["m"]
    coordinate_system: Literal["WCS_Z_UP"]
    archetype_hint: str | None = None
    storeys: int = Field(..., ge=1, le=4)
    envelope_width_m: float = Field(..., gt=0.0)
    envelope_depth_m: float = Field(..., gt=0.0)
    roof_family: Literal["gable", "hip", "mono_pitch", "flat", "folded_parapet"] = "gable"
    source_images: list[str] = Field(default_factory=list)
    rooms: list[ProposalRoom] = Field(default_factory=list)
    walls: list[ProposalWall] = Field(default_factory=list)
    openings: list[ProposalOpening] = Field(default_factory=list)

    @field_validator("envelope_width_m", "envelope_depth_m")
    @classmethod
    def _finite_positive(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError("Envelope dimension must be finite and positive")
        return value


def validate_house_model_proposal(
    raw: dict[str, Any],
    *,
    confirmed_envelope_m: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Validate an external proposal without mutating confirmed dimensions or approving engineering."""
    proposal = HouseModelProposal.model_validate(raw)
    wall_ids = {w.id for w in proposal.walls}
    conflicts: list[dict[str, Any]] = []
    missing_fields: list[str] = []

    if confirmed_envelope_m is not None:
        cw, cd = confirmed_envelope_m
        if abs(proposal.envelope_width_m - cw) > 0.05 or abs(proposal.envelope_depth_m - cd) > 0.05:
            conflicts.append({
                "field": "envelope_m",
                "confirmed": [cw, cd],
                "proposed": [proposal.envelope_width_m, proposal.envelope_depth_m],
                "action": "retain_confirmed",
            })

    for op in proposal.openings:
        if op.host_wall_id not in wall_ids:
            conflicts.append({
                "field": f"openings.{op.id}.host_wall_id",
                "reason": "orphan_opening_missing_host_wall",
                "host_wall_id": op.host_wall_id,
            })

    for rm in proposal.rooms:
        if (
            rm.x_m < -1e-6
            or rm.y_m < -1e-6
            or rm.x_m + rm.width_m > proposal.envelope_width_m + 1e-6
            or rm.y_m + rm.length_m > proposal.envelope_depth_m + 1e-6
        ):
            conflicts.append({
                "field": f"rooms.{rm.room_code}",
                "reason": "room_exceeds_envelope",
            })

    if not proposal.rooms:
        missing_fields.append("rooms")
    if not proposal.walls:
        missing_fields.append("walls")
    if not proposal.source_images:
        missing_fields.append("source_images")

    status = (
        "CONFLICT_RETAIN_CONFIRMED"
        if conflicts
        else ("INCOMPLETE_DRAFT" if missing_fields else "VALID_PRELIMINARY_PROPOSAL")
    )
    return {
        "schema": "scaffold.house_model_proposal_review/1",
        "status": status,
        "engineering_approved": False,
        "overwrites_confirmed": False,
        "room_count": len(proposal.rooms),
        "wall_count": len(proposal.walls),
        "opening_count": len(proposal.openings),
        "conflicts": conflicts,
        "missing_fields": missing_fields,
        "inferred_room_codes": [r.room_code for r in proposal.rooms if r.certainty == "inferred"],
    }


def default_company_layout_policy(
    archetype_id: Literal["SC-1F-MUJI", "SC-2F-HIP"],
    *,
    mirror_x: bool = False,
) -> LayoutPolicy:
    """Return the company default bounded layout policy for a pilot archetype."""
    if not supports_bounded_relayout(archetype_id):
        raise ValueError(f"Bounded re-layout is not declared for {archetype_id}")
    cfg = load_reference_catalog_v2()[archetype_id]["inferred_engineering_defaults"]
    box = cfg["footprint_including_carport_m"]
    width = float(box["width"])
    depth = float(box["depth"])
    parking_side: Literal["left", "right"] = "right" if mirror_x else "left"

    if archetype_id == MUJI:
        return LayoutPolicy(
            archetype_id="SC-1F-MUJI",
            mirror_x=mirror_x,
            parking_side=parking_side,
            envelope_width_m=width,
            envelope_depth_m=depth,
            min_bedrooms=2,
            max_bedrooms=2,
            allowed_bathrooms=[2],
            allowed_parking_counts=[1],
            locked_room_codes=["PARK-01", "BED-01", "HALL-01", "KIT-01", "UTL-01", "BATH-01", "BATH-02"],
            locked_wall_sides=["front", "left", "right", "back"],
            locked_opening_subtypes=["entry_single_swing", "fixed_circular_infill", "vehicle_open_front"],
            editable_zones=[
                EditableZone(
                    floor_number=1,
                    x_min_m=3.30,
                    y_min_m=0.60,
                    x_max_m=round(width - WALL_THICKNESS_M, 4),
                    y_max_m=7.00,
                )
            ],
        )

    return LayoutPolicy(
        archetype_id="SC-2F-HIP",
        mirror_x=mirror_x,
        parking_side=parking_side,
        envelope_width_m=width,
        envelope_depth_m=depth,
        min_bedrooms=4,
        max_bedrooms=4,
        allowed_bathrooms=[3],
        allowed_parking_counts=[2],
        locked_room_codes=[
            "PARK-01", "ENTRY-01", "LIV-01", "DIN-01", "BATH-01", "UTL-01", "KIT-01", "BED-01",
            "TERR-02", "FOYER-02", "LAND-02", "HALL-02", "WET-HALL-02", "BATH-02", "BATH-03",
        ],
        locked_wall_sides=["front", "left", "right", "back"],
        locked_opening_subtypes=["entry_single_swing", "vehicle_open_front", "terrace_open_side"],
        editable_zones=[
            EditableZone(
                floor_number=2,
                x_min_m=0.0,
                y_min_m=5.45,
                x_max_m=round(width - WALL_THICKNESS_M, 4),
                y_max_m=round(depth - WALL_THICKNESS_M, 4),
            )
        ],
    )


def _room_net_area_m2(width_m: float, length_m: float) -> float:
    return round(max(0.0, width_m - WALL_THICKNESS_M) * max(0.0, length_m - WALL_THICKNESS_M), 4)


def _build_muji_spans(w: float, d: float, px: float, py: float) -> list[Span]:
    """Return the left-hand fixed-frame-1217-v1 MUJI plan."""
    wet, hall = 8.2, 7.0
    mid = round(w - 3.3, 4)
    split = round(w - 3.6, 4)
    recess = 0.6
    public_split = (recess + hall) / 2.0
    return [
        ("PARK-01", "Parking", "parking", 0.0, 0.0, px, py),
        ("LIV-01", "Living Room", "living_room", px, recess, mid, public_split),
        ("DIN-01", "Dining Room", "dining_room", px, public_split, mid, hall),
        ("BED-01", "Bedroom 1", "bedroom", mid, 0.0, w, 3.5),
        ("BED-02", "Bedroom 2", "bedroom", mid, 3.5, w, hall),
        ("HALL-01", "Hallway Floor 1", "hallway", px, hall, w, wet),
        ("KIT-01", "Kitchen", "kitchen", px, wet, round(split - 1.25, 4), d),
        ("UTL-01", "Utility", "utility", round(split - 1.25, 4), wet, split, d),
        ("BATH-01", "Bathroom 1", "bathroom", split, wet, round(w - 1.8, 4), d),
        ("BATH-02", "Bathroom 2", "bathroom", round(w - 1.8, 4), wet, w, d),
    ]


def _build_hip_spans(
    w: float, d: float, px: float, py: float, stair: tuple[float, float],
) -> tuple[list[Span], list[Span]]:
    """Return the left-hand fixed-frame-1217-v1 HIP plan for both floors."""
    sw, sy = stair
    sx = round(px + sw, 4)
    rear, wet = 7.55, 8.65
    landing, upper_rear = 5.45, 8.05
    bath_end = 6.15
    bedroom_start = round(max(px + 1.20, bath_end + 0.90 + 2 * 0.15), 4)
    floor1 = [
        ("PARK-01", "Parking", "parking", 0.0, 0.0, px, py),
        ("ENTRY-01", "Entry Hall", "foyer", sx, 0.0, w, sy),
        ("LIV-01", "Living Room", "living_room", px, sy, w, rear),
        ("DIN-01", "Dining Room", "dining_room", 0.0, py, px, wet),
        ("BATH-01", "Bathroom 1", "bathroom", 0.0, wet, 2.0, d),
        ("UTL-01", "Utility", "utility", 2.0, wet, 3.25, d),
        ("KIT-01", "Kitchen", "kitchen", 3.25, wet, px, d),
        ("BED-01", "Bedroom 1", "bedroom", px, rear, w, d),
    ]
    floor2 = [
        ("TERR-02", "Terrace", "terrace", 0.0, 0.0, px, py),
        ("FOYER-02", "Stair Hall", "hallway", sx, 0.0, w, sy),
        ("LAND-02", "Landing", "hallway", px, sy, w, landing),
        ("BED-02", "Bedroom 2", "bedroom", bedroom_start, landing, w, upper_rear),
        ("LINK-02", "Cross Hall", "hallway", px, landing, bedroom_start, upper_rear),
        ("BED-03", "Bedroom 3", "bedroom", 0.0, py, 3.25, wet),
        ("HALL-02", "Upper Hall", "hallway", 3.25, py, px, upper_rear),
        ("WET-HALL-02", "Bath Hall", "hallway", 3.25, upper_rear, 4.45, d),
        ("BATH-02", "Bathroom 2", "bathroom", 0.0, wet, 3.25, d),
        ("BATH-03", "Bathroom 3", "bathroom", 4.45, upper_rear, bath_end, d),
        ("BED-04", "Bedroom 4", "bedroom", bath_end, upper_rear, w, d),
    ]
    return floor1, floor2


def _verify_floor_with_cpsat(
    spans: list[Span],
    *,
    archetype_id: str,
    floor_number: int,
    w: float,
    d: float,
    locked_codes: frozenset[str],
    baseline: dict[str, tuple[float, float, float, float]],
    public_access: bool,
) -> tuple[list[RoomLayout], list[Span]]:
    """Run OR-Tools CP-SAT `place_fixed_rooms` to verify non-overlap, containment, and access."""
    fid = uuid.uuid5(uuid.NAMESPACE_URL, f"{archetype_id}/{floor_number}")
    rooms: list[RoomLayout] = []
    fixed_rooms: dict[uuid.UUID, tuple[float, float, float, float]] = {}
    code_by_id: dict[uuid.UUID, tuple[str, str]] = {}

    for code, name, rtype, x0, y0, x1, y1 in spans:
        rw = round(x1 - x0, 4)
        rl = round(y1 - y0, 4)
        rid = uuid.uuid5(fid, code)
        rlayout = RoomLayout(
            rid, name, round(x0, 4), round(y0, 4), rw, rl, round(rw * rl, 8), rtype, fid, rw
        )
        rooms.append(rlayout)
        code_by_id[rid] = (code, rtype)
        # The solver checks a specific arrangement. Letting CP-SAT move an
        # unlocked room here could move the recessed entrance to the plot edge.
        fixed_rooms[rid] = baseline[code] if code in locked_codes else (rlayout.x, rlayout.y, rw, rl)

    protected = ProtectedLayoutConstraints(
        fixed_rooms=fixed_rooms,
        internal_apertures=(),
        exterior_apertures=(),
        # The carport touches the plot edge and is the public root of a recessed front.
        exterior_entry_rooms=frozenset(),
    )
    coords = place_fixed_rooms(
        rooms,
        reservations=(),
        bounds=(w, d),
        variant="wet_core_right",
        wet_types=frozenset({"bathroom", "kitchen", "utility"}),
        public_access_floor=floor_number if public_access else None,
        protected_layout=protected,
        parking_side="left",
    )
    solved_rooms: list[RoomLayout] = []
    solved_spans: list[Span] = []
    for rm, (sx, sy) in zip(rooms, coords, strict=True):
        code, rtype = code_by_id[rm.room_id]
        srm = replace(rm, x=round(sx, 4), y=round(sy, 4))
        solved_rooms.append(srm)
        solved_spans.append((code, rm.name, rtype, srm.x, srm.y, round(srm.x + rm.width, 4), round(srm.y + rm.length, 4)))
    return solved_rooms, solved_spans


def _check_changes(
    original: list[Span],
    candidate: list[Span],
    locked: frozenset[str],
    zones: list[EditableZone],
    width: float,
    depth: float,
) -> list[str]:
    """Check both vacated and occupied spans in the template's local, unmirrored axes."""
    before = {row[0]: row[2:] for row in original}
    after = {row[0]: row[2:] for row in candidate}
    errors: list[str] = []
    if len(after) != len(candidate):
        errors.append("Duplicate room code in proposed layout")
    for code in sorted(before.keys() | after.keys()):
        if before.get(code) == after.get(code):
            continue
        if code in locked:
            errors.append(f"{code}: locked room cannot be moved, resized, added or removed")
            continue
        for rect in (before.get(code), after.get(code)):
            if rect is None:
                continue
            kind, x, y, right, back = rect
            if not (0 <= x < right <= width and 0 <= y < back <= depth):
                errors.append(f"{code}: outside envelope")
                continue
            permitted = False
            for zone in zones:
                if (kind not in zone.allowed_room_types or x < zone.x_min_m or y < zone.y_min_m
                        or right > zone.x_max_m or back > zone.y_max_m):
                    continue
                offsets = (x - zone.x_min_m, y - zone.y_min_m, right - zone.x_min_m, back - zone.y_min_m)
                if all(abs(value - round(value / zone.step_m) * zone.step_m) < 1e-6 for value in offsets):
                    permitted = True
                    break
            if not permitted:
                errors.append(f"{code}: outside editable zone, allowed room types or step")
                break
    return errors


def _move_to(row: Span, target: Span) -> Span:
    """Keep the room code, name and type. Take the other room's span."""
    return (row[0], row[1], row[2], target[3], target[4], target[5], target[6])


def _net_area(span: Span) -> float:
    return _room_net_area_m2(round(span[5] - span[3], 4), round(span[6] - span[4], 4))


def _check_swapped_openings(
    floor_number: int,
    kinds: dict[str, str],
    occupant: dict[str, str],
    cuts: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Read the source doors and windows with the two occupants exchanged.

    `cuts` name the rooms of the calculated source. No opening moves, so every
    rule is about who now stands behind it.
    """
    reasons: list[str] = []
    warnings: list[str] = []
    links: list[tuple[str, str | None]] = []
    open_links: dict[str, set[str]] = {}
    stair_rooms: set[str] = set()
    daylight_before: set[str] = set()
    for cut in cuts:
        old, old_other = str(cut["room"]), cut.get("connects_to")
        room = occupant.get(old, old)
        other = None if old_other is None else occupant.get(old_other, old_other)
        subtype = cut["subtype"]
        if subtype == STAIR_PASSAGE_SUBTYPE:
            stair_rooms.add(room)
        if subtype in DOOR_SUBTYPES:
            links.append((room, other))
            if subtype == CASED_OPENING_SUBTYPE and other is not None:
                open_links.setdefault(room, set()).add(other)
                open_links.setdefault(other, set()).add(room)
                for code in (room, other):
                    if kinds[code] in PRIVATE_TRANSIT_TYPES:
                        reasons.append(f"{code}: the passage to this position has no door")
        elif subtype not in OPEN_SIDE_SUBTYPES:
            if room != old and kinds[room] not in WINDOW_ROOM_TYPES:
                reasons.append(f"{room}: cannot take the window at this position")
            if other is None:
                daylight_before.add(old)
    daylight_after = {occupant.get(code, code) for code in daylight_before}
    for code in sorted((daylight_before - daylight_after) & set(occupant)):
        warnings.append(f"{code}: no window to the open air in the new position. Review light and ventilation")
    for room, other in links:
        # An open passage makes two public rooms one space, so either side may hold the front door.
        if other is None and not any(
            kinds[code] in ENTRY_ROOM_TYPES for code in {room} | open_links.get(room, set())
        ):
            reasons.append(f"{room}: the front door cannot open into this room type")
        if other is None and kinds[room] in PRIVATE_TRANSIT_TYPES:
            reasons.append(f"{room}: the front door would open into a private room")
    ids = {code: uuid.uuid5(uuid.NAMESPACE_OID, code) for code in kinds}
    circulation = evaluate_public_circulation_connections(
        {ids[code]: kind for code, kind in kinds.items()},
        [(ids[room], None if other is None else ids[other]) for room, other in links],
        floor_number=floor_number,
        stair_access_rooms=frozenset(ids[code] for code in stair_rooms) if stair_rooms else None,
    )
    if circulation.status != "complete":
        blocked = sorted(code for code, rid in ids.items() if rid in circulation.blocked_room_ids)
        reasons.append("No public way without crossing a private room to: " + (", ".join(blocked) or "this floor"))
    return list(dict.fromkeys(reasons)), warnings


def _check_room_minimums(
    spans: list[Span],
    zones: list[EditableZone],
    baseline_spans_left: dict[str, tuple[float, float, float, float]],
) -> tuple[list[str], list[str]]:
    reasons: list[str] = []
    warnings: list[str] = []
    for code, _name, rtype, x0, y0, x1, y1 in spans:
        covering = [z for z in zones if z.x_min_m <= x0 and z.y_min_m <= y0
                    and z.x_max_m >= x1 and z.y_max_m >= y1 and rtype in z.allowed_room_types]
        min_bed_w = max([THAI_MIN_BEDROOM_CLEAR_WIDTH_M, *(z.min_bedroom_clear_width_m for z in covering)])
        min_bed_a = max([THAI_MIN_BEDROOM_NET_AREA_M2, *(z.min_bedroom_net_area_m2 for z in covering)])
        min_corr_w = max([THAI_MIN_CORRIDOR_CLEAR_WIDTH_M, *(z.min_corridor_clear_width_m for z in covering)])
        rw = round(x1 - x0, 4)
        rl = round(y1 - y0, 4)
        clear_min = round(min(rw, rl) - WALL_THICKNESS_M, 4)
        net_a = _room_net_area_m2(rw, rl)
        prev = baseline_spans_left.get(code)
        unchanged_baseline = prev is not None and all(
            abs(a - b) <= 1e-4 for a, b in zip((x0, y0, rw, rl), prev, strict=True)
        )
        target_list = warnings if unchanged_baseline else reasons
        if rtype == "bedroom":
            if clear_min < min_bed_w - 1e-6:
                target_list.append(f"{code}: clear width {clear_min:.2f} m < minimum {min_bed_w:.2f} m")
            if net_a < min_bed_a - 1e-6:
                target_list.append(f"{code}: net area {net_a:.2f} m2 < minimum {min_bed_a:.2f} m2")
        elif rtype == "hallway" and clear_min < min_corr_w - 1e-6:
            target_list.append(f"{code}: corridor clear width {clear_min:.2f} m < minimum {min_corr_w:.2f} m")
    return reasons, warnings


def _serialize_floor_rooms(
    spans: list[Span],
    *,
    archetype_id: str,
    floor_number: int,
    w: float,
    mirror_x: bool,
    locked_codes: frozenset[str],
    baseline_map: dict[str, tuple[float, float, float, float]],
    slots: dict[str, str],
) -> list[dict[str, Any]]:
    fid = uuid.uuid5(uuid.NAMESPACE_URL, f"{archetype_id}/{floor_number}")
    result: list[dict[str, Any]] = []
    for code, name, rtype, x0, y0, x1, y1 in spans:
        rx0, rx1 = reflect_span(w, x0, x1) if mirror_x else (x0, x1)
        rw = round(rx1 - rx0, 4)
        rl = round(y1 - y0, 4)
        prev = baseline_map.get(code)
        changed = prev is None or any(
            abs(a - b) > 1e-4 for a, b in zip((rx0, y0, rw, rl), prev, strict=True)
        )
        result.append({
            "room_id": str(uuid.uuid5(fid, code)),
            "room_code": code,
            "name": name,
            "room_type": rtype,
            "floor_number": floor_number,
            # The template room whose span, walls and openings this room now uses.
            "slot_code": slots[code],
            "x_m": rx0,
            "y_m": round(y0, 4),
            "width_m": rw,
            "length_m": rl,
            "net_area_m2": _room_net_area_m2(rw, rl),
            "locked": code in locked_codes,
            "changed": changed,
        })
    return result


class SourceLayoutMismatch(ValueError):
    """A template must never silently replace a different saved layout."""


def _hip_stair_size(ledger: dict[str, Any] | None, width: float, bay_width: float) -> tuple[float, float]:
    """Read the two aligned reservations, never substitute the slab void for the stair envelope."""
    if ledger is None:
        return 2.40, 4.10  # Unpinned template only.
    from shapely.geometry import Polygon, box

    try:
        lower, upper = (f["stair"] for f in ledger["floors"])
        polygon = Polygon(lower["reservation_polygon_m"])
        x, y, right, back = polygon.bounds
        sw, sy = round(right - x, 4), round(back - y, 4)
        if (not lower["shaft_id"] or lower["shaft_id"] != upper["shaft_id"]
                or not polygon.is_valid or not polygon.equals(box(x, y, right, back))
                or not polygon.equals(Polygon(upper["reservation_polygon_m"]))
                or not 4.0 <= sy <= 4.4 or sw <= 0 or width - bay_width - sw < 1.85 - 1e-7):
            raise ValueError
        return sw, sy
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise SourceLayoutMismatch("Missing or inconsistent HIP stair reservation.") from exc


def _source_rooms(
    policy: LayoutPolicy, ledger: dict[str, Any], baseline: dict[int, list[dict[str, Any]]],
) -> tuple[dict[tuple[int, str], str], dict[int, dict[str, str]]]:
    """Return the saved room IDs and the template position each room occupies in that run."""
    from shapely.geometry import Polygon, box

    mismatch = "Saved room axes or locked openings do not match the selected pilot."
    try:
        floors = ledger["floors"]
        if ledger["archetype_id"] != policy.archetype_id or len(floors) != len(baseline):
            raise SourceLayoutMismatch(mismatch)
        polygons = {(f["floor_number"], r["code"]): Polygon(r["axis_polygon_m"])
                    for f in floors for r in f["rooms"]}
        ids = {(f["floor_number"], r["code"]): str(uuid.UUID(r["room_id"]))
               for f in floors for r in f["rooms"]}
        expected = {(number, r["room_code"]) for number, rows in baseline.items() for r in rows}
        if (set(ids) != expected or len(set(ids.values())) != len(expected)
                or len(ids) != sum(len(f["rooms"]) for f in floors)):
            raise SourceLayoutMismatch(mismatch)
        origin_x = min(poly.bounds[0] for poly in polygons.values())
        origin_y = min(poly.bounds[1] for poly in polygons.values())
        slots: dict[int, dict[str, str]] = {}
        for number, rows in baseline.items():
            targets = {
                r["room_code"]: box(x, y, x + r["width_m"], y + r["length_m"])
                for r in rows for x, y in [(origin_x + r["x_m"], origin_y + r["y_m"])]
            }
            slots[number] = {}
            for code in targets:
                poly = polygons[number, code]
                match = [slot for slot, target in targets.items()
                         if poly.is_valid and poly.symmetric_difference(target).area <= 1e-6]
                if len(match) != 1 or code in policy.locked_room_codes and match != [code]:
                    raise SourceLayoutMismatch(mismatch)
                slots[number][code] = match[0]
            if set(slots[number].values()) != set(targets):
                raise SourceLayoutMismatch(mismatch)
        present = {cut["subtype"] for f in floors for cut in f["cuts"]
                   if cut.get("opening_id") and cut.get("wall_id") and cut.get("axis_m")}
        if not set(policy.locked_opening_subtypes).issubset(present):
            raise SourceLayoutMismatch(mismatch)
        return ids, slots
    except SourceLayoutMismatch:
        raise
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        raise SourceLayoutMismatch(mismatch) from exc


def solve_bounded_relayout(
    policy: LayoutPolicy,
    request: LayoutChangeRequest,
    *,
    extra_locked_room_codes: frozenset[str] = frozenset(),
    source_ledger: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Solve a bounded room re-layout inside the company-approved frame without expanding it.

    Returns a deterministic preview payload with `status` in `{"FEASIBLE", "INFEASIBLE"}`.
    When infeasible, the source plan is returned verbatim with the reasons. The house is never
    extended and no requirement is reduced.
    """
    archetype_id = policy.archetype_id
    mirror_x = policy.mirror_x if request.mirror_x is None else request.mirror_x
    if not supports_bounded_relayout(archetype_id):
        raise ValueError(f"Bounded re-layout is not declared for {archetype_id}")
    cfg = load_reference_catalog_v2()[archetype_id]["inferred_engineering_defaults"]
    bay = cfg["carport_clear_m"]
    px = round(float(bay["width"]) + 0.3, 4)
    py = round(float(bay["depth"]) + 0.3, 4)
    w = round(policy.envelope_width_m - WALL_THICKNESS_M, 4)
    d = round(policy.envelope_depth_m - WALL_THICKNESS_M, 4)
    locked_codes = frozenset(policy.locked_room_codes) | extra_locked_room_codes

    # Compute deterministic source fingerprint
    fp_payload = {
        "policy": policy.model_dump(by_alias=True),
        "request": request.model_dump(),
        "extra_locked": sorted(extra_locked_room_codes),
    }
    source_fingerprint = hashlib.sha256(
        json.dumps(fp_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    draft_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"draft:{source_fingerprint}"))

    infeasibility_reasons: list[str] = []
    if request.target_bathrooms is not None and request.target_bathrooms not in policy.allowed_bathrooms:
        infeasibility_reasons.append(
            f"target_bathrooms={request.target_bathrooms} not permitted by wet-core policy {policy.allowed_bathrooms}"
        )
    if request.target_parking_count is not None and request.target_parking_count not in policy.allowed_parking_counts:
        infeasibility_reasons.append(
            f"target_parking_count={request.target_parking_count} not permitted by carport policy {policy.allowed_parking_counts}"
        )

    # Left-hand coordinates. The final orientation is applied once, when rooms are serialized.
    if archetype_id == MUJI:
        base_floors = [(_build_muji_spans(w, d, px, py), 1)]
    else:
        base1, base2 = _build_hip_spans(w, d, px, py, _hip_stair_size(source_ledger, w, px))
        base_floors = [(base1, 1), (base2, 2)]
    if request.source_run_id is not None and source_ledger is None:
        raise SourceLayoutMismatch("A pinned run requires its verified source ledger.")
    if request.swap is not None and source_ledger is None:
        raise SourceLayoutMismatch("A room swap requires a calculated source run.")

    def final_hand(spans: list[Span]) -> dict[str, tuple[float, float, float, float]]:
        result = {}
        for code, _name, _rt, x0, y0, x1, y1 in spans:
            rx0, rx1 = reflect_span(w, x0, x1) if mirror_x else (x0, x1)
            result[code] = (rx0, round(y0, 4), round(rx1 - rx0, 4), round(y1 - y0, 4))
        return result

    def serialize(spans: list[Span], number: int, slots: dict[str, str]) -> list[dict[str, Any]]:
        return _serialize_floor_rooms(
            spans, archetype_id=archetype_id, floor_number=number, w=w, mirror_x=mirror_x,
            locked_codes=locked_codes, baseline_map=baseline_map_by_floor[number], slots=slots,
        )

    baseline_map_by_floor = {number: final_hand(spans) for spans, number in base_floors}
    slots_by_floor = {number: {row[0]: row[0] for row in spans} for spans, number in base_floors}
    source_ids: dict[tuple[int, str], str] = {}
    if source_ledger is not None:
        template = {number: serialize(spans, number, slots_by_floor[number]) for spans, number in base_floors}
        source_ids, slots_by_floor = _source_rooms(policy, source_ledger, template)
        # An earlier swap is the new baseline. Keep each code, name and type on its saved span.
        base_floors = [
            ([_move_to(row, next(s for s in spans if s[0] == slots_by_floor[number][row[0]])) for row in spans], number)
            for spans, number in base_floors
        ]
        baseline_map_by_floor = {number: final_hand(spans) for spans, number in base_floors}
    baseline_rooms_by_floor = {
        number: serialize(spans, number, slots_by_floor[number]) for spans, number in base_floors
    }
    source_bedrooms = sum(row[2] == "bedroom" for spans, _ in base_floors for row in spans)
    if request.target_bedrooms is not None and request.target_bedrooms != source_bedrooms:
        infeasibility_reasons.append(
            f"target_bedrooms={request.target_bedrooms}: this house keeps its {source_bedrooms} bedrooms. "
            "Only room swaps inside the existing frame are supported"
        )

    cand_floors = base_floors
    occupant: dict[str, str] = {}
    swap_floor: int | None = None
    if request.swap is not None:
        first, second = request.swap
        home = {row[0]: number for spans, number in base_floors for row in spans}
        missing = sorted({first, second} - home.keys())
        if missing:
            infeasibility_reasons.append(f"Unknown room code: {', '.join(missing)}")
        elif first == second:
            infeasibility_reasons.append("Choose two different rooms to swap")
        elif home[first] != home[second]:
            infeasibility_reasons.append(f"{first} and {second} are on different floors")
        else:
            occupant = {first: second, second: first}
            swap_floor = home[first]
            cand_floors = [
                ([_move_to(row, next(s for s in spans if s[0] == occupant.get(row[0], row[0]))) for row in spans], number)
                for spans, number in base_floors
            ]

    # Verify candidate floors with OR-Tools CP-SAT + room checks
    solved_floors_serialized: list[dict[str, Any]] = []
    warnings: list[str] = []
    base_left_by_floor = {
        fl_num: {code: (x0, y0, round(x1 - x0, 4), round(y1 - y0, 4)) for code, _n, _rt, x0, y0, x1, y1 in spans}
        for spans, fl_num in base_floors
    }
    unknown = locked_codes.difference(code for floor in base_left_by_floor.values() for code in floor)
    if unknown:
        infeasibility_reasons.append(f"Unresolved source locks: {sorted(unknown)}")
    outcome = "POLICY_REJECTED" if infeasibility_reasons else "RECTANGLES_VERIFIED"
    if not infeasibility_reasons:
        for spans, fl_num in cand_floors:
            original = next(rows for rows, number in base_floors if number == fl_num)
            zones = [z for z in policy.editable_zones if z.floor_number == fl_num]
            changes = _check_changes(original, spans, locked_codes, zones, w, d)
            if changes:
                outcome = "POLICY_REJECTED"
                infeasibility_reasons.extend(changes)
                continue
            min_errs, min_warns = _check_room_minimums(
                spans, zones, base_left_by_floor.get(fl_num, {})
            )
            if fl_num == swap_floor and source_ledger is not None:
                before = {row[0]: row for row in original}
                for row in spans:
                    # Only these types have a declared minimum. Any other room must not shrink.
                    if (row[0] in occupant and row[2] not in {"bedroom", "hallway"}
                            and _net_area(row) < _net_area(before[row[0]]) - 1e-6):
                        min_errs.append(
                            f"{row[0]}: net area would drop from {_net_area(before[row[0]]):.2f} "
                            f"to {_net_area(row):.2f} m2 and {row[2]} has no declared minimum")
                cuts = next(f["cuts"] for f in source_ledger["floors"] if f["floor_number"] == fl_num)
                access_errs, access_warns = _check_swapped_openings(
                    fl_num, {row[0]: row[2] for row in spans}, occupant, cuts)
                min_warns.extend(access_warns)
                if access_errs:
                    outcome = "ACCESS_NOT_MET"
                    infeasibility_reasons.extend(access_errs)
                    if not min_errs:
                        continue
            warnings.extend(min_warns)
            if min_errs:
                outcome = "MINIMUM_NOT_MET"
                infeasibility_reasons.extend(min_errs)
                continue
            try:
                _rooms, solved_spans = _verify_floor_with_cpsat(
                    spans,
                    archetype_id=archetype_id,
                    floor_number=fl_num,
                    w=w,
                    d=d,
                    locked_codes=locked_codes,
                    baseline=base_left_by_floor[fl_num],
                    # Stairs need their own reservation, so only single-storey plans use this model.
                    public_access=len(base_floors) == 1,
                )
            except BoundedLayoutInfeasible as exc:
                outcome = "CANDIDATE_INFEASIBLE"
                infeasibility_reasons.append(f"Floor {fl_num} CP-SAT infeasible: {exc}")
                continue
            except ValueError as exc:
                outcome = "SOLVER_UNPROVEN"
                infeasibility_reasons.append(f"Floor {fl_num} verification incomplete: {exc}")
                continue
            post = _check_changes(original, solved_spans, locked_codes, zones, w, d)
            if solved_spans != spans:
                post.append(f"Floor {fl_num}: solver changed the requested geometry")
            if post:
                outcome = "POST_SOLVE_MISMATCH"
                infeasibility_reasons.extend(post)
                continue
            solved_floors_serialized.append({
                "floor_number": fl_num,
                "rooms": serialize(
                    solved_spans, fl_num,
                    {code: slots_by_floor[fl_num][occupant.get(code, code)] for code in slots_by_floor[fl_num]},
                ),
            })

    feasible = len(infeasibility_reasons) == 0 and len(solved_floors_serialized) == len(cand_floors)
    base_floor_objs: list[dict[str, Any]] = [
        {"floor_number": fl, "rooms": baseline_rooms_by_floor[fl]} for _sp, fl in base_floors
    ]
    final_floors: list[dict[str, Any]] = (
        solved_floors_serialized if feasible else base_floor_objs
    )
    for floor in final_floors:
        for room in floor["rooms"]:
            key = (floor["floor_number"], room["room_code"])
            if key in source_ids:
                room["room_id"] = source_ids[key]

    def _interior_sum(fl_list: list[dict[str, Any]]) -> float:
        total = 0.0
        for fl in fl_list:
            for r in fl["rooms"]:
                if r["room_type"] not in {"parking", "terrace"}:
                    total += float(r["net_area_m2"])
        return round(total, 4)

    base_interior = _interior_sum(base_floor_objs)
    new_interior = _interior_sum(final_floors)

    base_codes = {str(r["room_code"]) for fl in base_floor_objs for r in fl["rooms"]}
    new_codes = {str(r["room_code"]) for fl in final_floors for r in fl["rooms"]}
    changed_codes = sorted(
        {str(r["room_code"]) for fl in final_floors for r in fl["rooms"] if bool(r["changed"])}
    )
    bedroom_count = sum(
        1 for fl in final_floors for r in fl["rooms"] if r["room_type"] == "bedroom"
    )
    added_codes = sorted(new_codes - base_codes)
    removed_codes = sorted(base_codes - new_codes)

    return {
        "schema": "scaffold.bounded_relayout_preview/1",
        "status": "FEASIBLE" if feasible else "UNPROVEN" if outcome in {"SOLVER_UNPROVEN", "POST_SOLVE_MISMATCH"} else "INFEASIBLE",
        "baseline_source": "PINNED_RUN" if source_ids else "PILOT_TEMPLATE",
        "outcome": outcome,
        "scope": "ROOM_SWAP_SAME_SHELL" if request.swap is not None else "ROOM_RECTANGLES_ONLY",
        "swap": list(request.swap) if request.swap is not None else None,
        "requires_review": ["openings", "independent_circulation", "furniture", "structure", "services"],
        "draft_id": draft_id,
        "source_fingerprint": source_fingerprint,
        "policy_version": policy.policy_version,
        "frame_study": FIXED_FRAME,
        "archetype_id": archetype_id,
        "mirror_x": mirror_x,
        "parking_side": "right" if mirror_x else "left",
        "envelope_m": [policy.envelope_width_m, policy.envelope_depth_m],
        "request_sequence": request.request_sequence,
        "source_run_id": request.source_run_id,
        "source_revision_id": request.source_revision_id,
        "pricing_status": "DRAFT_UNPRICED_REQUIRES_DESIGN_RUN",
        "baseline_preserved": not feasible,
        "locked_room_codes": sorted(locked_codes),
        "changed_room_codes": changed_codes if feasible else [],
        "added_room_codes": added_codes if feasible else [],
        "removed_room_codes": removed_codes if feasible else [],
        "floors": final_floors,
        "area_summary": {
            "baseline_interior_net_m2": base_interior,
            "preview_interior_net_m2": new_interior,
            "delta_interior_net_m2": round(new_interior - base_interior, 4),
            "bedroom_count": bedroom_count,
        },
        "constraint_checks": {
            "envelope_preserved": True,
            "locked_rooms_preserved": feasible and not locked_codes.intersection(changed_codes + removed_codes),
            "locked_elements_preserved": None,
            "cpsat_zero_overlap": feasible,
            "thai_min_bedroom_8m2_2_5m": feasible and all(
                min(r["width_m"], r["length_m"]) - WALL_THICKNESS_M >= THAI_MIN_BEDROOM_CLEAR_WIDTH_M - 1e-6
                and r["net_area_m2"] >= THAI_MIN_BEDROOM_NET_AREA_M2
                for fl in final_floors for r in fl["rooms"] if r["room_type"] == "bedroom"
            ),
            "independent_circulation": feasible if request.swap is not None else None,
        },
        "infeasibility_reasons": infeasibility_reasons,
        "warnings": warnings,
    }
