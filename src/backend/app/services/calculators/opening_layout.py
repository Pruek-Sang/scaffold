"""Deterministic preliminary door/window topology derived from room geometry.

This module produces engineering-reviewable *draft* openings. It does not claim
construction coordination. Confirmed/user/engineer geometry remains owned by
the persistence layer and is never synthesized here.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import asdict, dataclass, replace
from typing import Any, Mapping, Sequence

from app.services.calculators.layout_engine import ROOM_GAP_M, RoomLayout


LEGACY_ROOM_GAP_M = 0.20
# New plans share wall centrelines, while existing projects may still carry the
# previous 200 mm room gap. Topology must read both without moving user data.
MAX_ADJACENCY_GAP_M = max(ROOM_GAP_M, LEGACY_ROOM_GAP_M) + 0.05
MIN_DOOR_CLEAR_WIDTH_M = 0.70
DEFAULT_DOOR_WIDTH_M = 0.90
DEFAULT_WINDOW_WIDTH_M = 1.20
PUBLIC_ROOM_WINDOW_WIDTH_M = 1.80
BATHROOM_WINDOW_WIDTH_M = 0.60
OPENING_EDGE_CLEARANCE_M = 0.10
VEHICLE_OPEN_FRONT_RULE = "brief_room_frontage_open_vehicle_bay_v1"
VEHICLE_OPEN_FRONT_SUBTYPE = "vehicle_open_front"
CARPORT_OPEN_SIDE_SUBTYPE = "carport_open_side"
CARPORT_OPEN_SIDE_RULE = "brief_open_carport_side_v1"
CASED_OPENING_SUBTYPE = "cased_opening"
CASED_OPENING_RULE = "brief_room_cased_opening_v1"
SPLIT_WINDOW_RULE = "brief_room_split_window_v1"
_HALLWAY_OPEN_TYPES = frozenset({"hallway", "hall", "corridor", "landing", "foyer"})
# Numerical comparison only: far below the source coordinate precision (0.1mm).
OPENING_NUMERIC_EPS_M = 1e-9

CIRCULATION_TYPES = frozenset(
    {
        "corridor",
        "entry",
        "foyer",
        "hall",
        "hallway",
        "living_room",
        "lobby",
    }
)
WINDOW_ROOM_TYPES = frozenset(
    {
        "bathroom",
        "bedroom",
        "dining_room",
        "kitchen",
        "living_room",
        "office",
        "pantry",
        "toilet",
        "utility",
        "wc",
    }
)
ENTRY_ROOM_TYPES = frozenset({"entry", "foyer", "living_room", "parking"})
PUBLIC_WINDOW_ROOM_TYPES = frozenset({"dining_room", "kitchen", "living_room"})
PRIVATE_TRANSIT_TYPES = frozenset({"bedroom", "master_bedroom", "bathroom", "toilet", "wc", "restroom"})
PUBLIC_ACCESS_ROOT_TYPES = frozenset({"hallway", "hall", "corridor", "landing", "lobby", "foyer", "entry"})


class OpeningAssemblyInputError(ValueError):
    """Expected source-selection limitation, not an internal renderer failure."""


@dataclass(frozen=True)
class WallAdjacency:
    """Facing room walls separated only by the layout service gap."""

    room_id: uuid.UUID
    wall_order: int
    neighbor_room_id: uuid.UUID
    neighbor_wall_order: int
    gap_m: float
    overlap_length_m: float
    overlap_start_on_wall_m: float


@dataclass(frozen=True)
class OpeningAssemblyProfile:
    """Preliminary joinery selection, not certified product/construction data.

    Face widths are draft design inputs, never substituted for aperture size.
    Physical reveal depth, fixings, material and cost remain unresolved.
    """

    profile_id: str
    opening_type: str
    frame_face_mm: float
    sash_face_mm: float
    mullion_face_mm: float
    panel_count: int
    glazed: bool
    schema: str = "scaffold.opening_assembly/1"
    source_status: str = "derived_preliminary"
    source_rule: str = "scaffold.preliminary_joinery_selection/1"
    units: str = "mm"

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["checksum"] = _assembly_checksum(payload)
        return payload


@dataclass(frozen=True)
class OpeningSectionAssemblyProfile:
    """Owned physical depths, independent of facade face widths and aperture size.

    Offset is along the host's left normal from its centreline. No default
    profile is selected: legacy openings remain unresolved in section.
    """

    profile_id: str
    opening_type: str
    frame_depth_mm: float
    sash_depth_mm: float
    infill_depth_mm: float
    center_offset_mm: float
    source_status: str
    source_rule: str
    schema: str = "scaffold.opening_section_assembly/1"
    units: str = "mm"

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["checksum"] = _assembly_checksum(payload)
        return payload


def _assembly_checksum(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps({key: value for key, value in payload.items()
                                     if key != "checksum"}, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def validate_opening_assembly(payload: object, opening_type: str) -> dict[str, Any]:
    """Validate persisted intent; never choose a profile inside a renderer."""
    if not isinstance(payload, Mapping):
        raise ValueError("Opening assembly profile must be a mapping")
    fields = set(OpeningAssemblyProfile.__dataclass_fields__) | {"checksum"}
    if set(payload) != fields or payload.get("schema") != "scaffold.opening_assembly/1":
        raise ValueError("Unsupported opening assembly contract")
    if (payload.get("opening_type") != opening_type or opening_type not in {"door", "window"}
            or payload.get("units") != "mm"
            or payload.get("source_status") not in {"derived_preliminary", "explicit_design_input", "engineer_verified"}
            or any(not isinstance(payload.get(key), str) or not payload[key].strip()
                   for key in ("profile_id", "source_rule"))):
        raise ValueError("Opening assembly type, units or provenance differs")
    for key in ("frame_face_mm", "sash_face_mm", "mullion_face_mm"):
        value = payload[key]
        if (isinstance(value, bool) or not isinstance(value, (float, int))
                or not math.isfinite(value) or value <= 0):
            raise ValueError(f"Invalid opening assembly {key}")
    count = payload["panel_count"]
    if type(count) is not int or not 1 <= count <= 8 or type(payload["glazed"]) is not bool:
        raise ValueError("Invalid opening assembly panel/glazing intent")
    if payload["checksum"] != _assembly_checksum(payload):
        raise ValueError("Opening assembly checksum differs")
    return dict(payload)


def validate_opening_section_assembly(payload: object, opening_type: str) -> dict[str, Any]:
    """Validate frozen depth intent without deriving it from a facade recipe."""
    if not isinstance(payload, Mapping):
        raise ValueError("Opening section assembly must be a mapping")
    fields = set(OpeningSectionAssemblyProfile.__dataclass_fields__) | {"checksum"}
    if set(payload) != fields or payload.get("schema") != "scaffold.opening_section_assembly/1":
        raise ValueError("Unsupported opening section assembly contract")
    if (payload.get("opening_type") != opening_type or opening_type not in {"door", "window"}
            or payload.get("units") != "mm"
            or payload.get("source_status") not in {"derived_preliminary", "explicit_design_input", "engineer_verified"}
            or any(not isinstance(payload.get(key), str) or not payload[key].strip()
                   for key in ("profile_id", "source_rule"))):
        raise ValueError("Opening section assembly type, units or provenance differs")
    for key in ("frame_depth_mm", "sash_depth_mm", "infill_depth_mm", "center_offset_mm"):
        value = payload[key]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or (key != "center_offset_mm" and value <= 0)):
            raise ValueError(f"Invalid opening section assembly {key}")
    if not payload["frame_depth_mm"] >= payload["sash_depth_mm"] >= payload["infill_depth_mm"]:
        raise ValueError("Opening section assembly depths do not nest")
    if payload["checksum"] != _assembly_checksum(payload):
        raise ValueError("Opening section assembly checksum differs")
    return dict(payload)


def validate_opening_assembly_selections(payload: object) -> dict[str, dict[str, Any]]:
    """Read supplied design selections; missing depth never becomes a default."""
    if not isinstance(payload, Mapping) or set(payload) - {"door", "window"}:
        raise ValueError("Opening assembly selections must map door/window types")
    selections: dict[str, dict[str, Any]] = {}
    for opening_type, selection in payload.items():
        if (not isinstance(selection, Mapping) or "face" not in selection
                or set(selection) - {"face", "section"}):
            raise ValueError("Opening assembly selection requires face and optional section")
        face = validate_opening_assembly(selection["face"], opening_type)
        depth = selection.get("section")
        selections[opening_type] = {
            "face": face,
            "section": validate_opening_section_assembly(depth, opening_type)
            if depth is not None else None,
        }
    return selections


# These are explicitly provisional design selections, not prices or standards.
_PRELIMINARY_WINDOW = OpeningAssemblyProfile(
    "JOINERY-SLIDING-2-PRELIM-v1", "window", 40.0, 25.0, 50.0, 2, True)
_PRELIMINARY_DOOR = OpeningAssemblyProfile(
    "JOINERY-SINGLE-OPAQUE-PRELIM-v1", "door", 50.0, 30.0, 50.0, 1, False)


@dataclass(frozen=True)
class DerivedOpening:
    """Opening intent that can be persisted against a concrete wall row."""

    room_id: uuid.UUID
    wall_order: int
    opening_type: str
    opening_subtype: str | None
    width_m: float
    height_m: float
    sill_height_m: float
    position_along_wall_m: float
    connects_to_room_id: uuid.UUID | None = None
    swing_direction: str | None = None
    swing_side: str | None = None
    source_rule: str = "brief_room_public_topology_v2"
    assembly_profile: OpeningAssemblyProfile | None = None
    section_assembly_profile: OpeningSectionAssemblyProfile | None = None


def apply_opening_assembly_selections(
    openings: list[DerivedOpening], selections: Mapping[str, Any],
) -> list[DerivedOpening]:
    """Apply owned profiles only to the replacement openings selected by the caller."""
    validated = validate_opening_assembly_selections(selections)
    result: list[DerivedOpening] = []
    for opening in openings:
        selection = validated.get(opening.opening_type)
        face, depth = opening.assembly_profile, opening.section_assembly_profile
        if selection is not None:
            face = OpeningAssemblyProfile(**{key: value for key, value in selection["face"].items()
                                             if key != "checksum"})
            depth = (OpeningSectionAssemblyProfile(**{
                key: value for key, value in selection["section"].items() if key != "checksum"})
                if selection["section"] is not None else None)
        if face is not None:
            clear_width = opening.width_m * 1000 - 2 * face.frame_face_mm
            clear_height = opening.height_m * 1000 - 2 * face.frame_face_mm
            pane_width = (clear_width - (face.panel_count - 1) * face.mullion_face_mm) / face.panel_count
            if pane_width <= 2 * face.sash_face_mm or clear_height <= 2 * face.sash_face_mm:
                raise ValueError("Opening assembly cannot fit the source aperture")
        result.append(replace(opening, assembly_profile=face, section_assembly_profile=depth))
    return result


@dataclass(frozen=True)
class CirculationEvidence:
    """Connectivity verdict for the draft room-to-room door graph."""

    status: str
    room_count: int
    connected_room_count: int
    component_count: int


@dataclass(frozen=True)
class PublicCirculationEvidence:
    status: str
    blocked_room_ids: tuple[uuid.UUID, ...]
    scope: str = "door_graph_not_physical_clearance"


def evaluate_public_circulation_connections(
    room_types: Mapping[uuid.UUID, str],
    connections: Sequence[tuple[uuid.UUID, uuid.UUID | None]],
    *, floor_number: int, stair_access_rooms: frozenset[uuid.UUID] | None = None,
) -> PublicCirculationEvidence:
    """Check public door paths separately from room-graph connectedness."""
    if type(floor_number) is not int or floor_number < 1:
        raise ValueError("CIRCULATION_FLOOR_SOURCE_INVALID")
    if not room_types:
        return PublicCirculationEvidence("empty", ())
    graph: dict[uuid.UUID | None, set[uuid.UUID | None]] = {key: set() for key in room_types}
    graph[None] = set()
    for first, second in connections:
        if first not in room_types or second is not None and second not in room_types:
            raise ValueError("CIRCULATION_UNKNOWN_ROOM_SOURCE")
        graph[first].add(second)
        graph[second].add(first)
    private = {key for key, value in room_types.items() if value.strip().lower() in PRIVATE_TRANSIT_TYPES}
    roots: set[uuid.UUID | None] = ({None} if graph[None] else set()) if floor_number == 1 else {
        key for key, value in room_types.items()
        if value.strip().lower() in PUBLIC_ACCESS_ROOT_TYPES
    }
    if floor_number > 1 and stair_access_rooms is not None:
        roots.intersection_update(stair_access_rooms)
    if not roots:
        return PublicCirculationEvidence("needs_data", ())
    blocked = []
    for target in sorted(room_types, key=str):
        allowed = (set(room_types) - private) | {target} | roots
        visited = set(roots)
        pending = list(roots)
        while pending:
            current = pending.pop()
            neighbors = (graph[current] & allowed) - visited
            visited.update(neighbors)
            pending.extend(neighbors)
        if target not in visited:
            blocked.append(target)
    return PublicCirculationEvidence("incomplete" if blocked else "complete", tuple(blocked))


def evaluate_circulation_connections(
    room_ids: list[uuid.UUID],
    connections: list[tuple[uuid.UUID, uuid.UUID]],
) -> CirculationEvidence:
    """Evaluate whether door connections reach every room on one floor."""
    unique_room_ids = list(dict.fromkeys(room_ids))
    if not unique_room_ids:
        return CirculationEvidence("empty", 0, 0, 0)
    if len(unique_room_ids) == 1:
        return CirculationEvidence("complete", 1, 1, 1)

    room_id_set = set(unique_room_ids)
    graph: dict[uuid.UUID, set[uuid.UUID]] = {
        room_id: set() for room_id in unique_room_ids
    }
    for first, second in connections:
        if first not in room_id_set or second not in room_id_set or first == second:
            continue
        graph[first].add(second)
        graph[second].add(first)

    component_sizes: list[int] = []
    remaining = set(unique_room_ids)
    while remaining:
        start = min(remaining, key=str)
        visited = {start}
        pending = [start]
        while pending:
            current = pending.pop()
            for neighbor in graph[current] - visited:
                visited.add(neighbor)
                pending.append(neighbor)
        component_sizes.append(len(visited))
        remaining -= visited

    connected_room_count = max(component_sizes)
    component_count = len(component_sizes)
    return CirculationEvidence(
        status="complete" if component_count == 1 else "incomplete",
        room_count=len(unique_room_ids),
        connected_room_count=connected_room_count,
        component_count=component_count,
    )


def is_room_passage(opening_type: str, opening_subtype: str | None) -> bool:
    """Whether this opening belongs to the interior circulation graph."""
    return opening_type == "door" or (
        opening_type == "opening" and opening_subtype == CASED_OPENING_SUBTYPE
    )


def evaluate_derived_circulation(
    rooms: list[RoomLayout],
    openings: list[DerivedOpening],
) -> CirculationEvidence:
    """Evaluate circulation directly from a derived opening model."""
    return evaluate_circulation_connections(
        [room.room_id for room in rooms],
        [
            (opening.room_id, opening.connects_to_room_id)
            for opening in openings
            if is_room_passage(opening.opening_type, opening.opening_subtype)
            and opening.connects_to_room_id is not None
        ],
    )


def _overlap(
    start_a: float, end_a: float, start_b: float, end_b: float
) -> tuple[float, float]:
    start = max(start_a, start_b)
    end = min(end_a, end_b)
    return start, max(end - start, 0.0)


def _append_horizontal_adjacency(
    result: list[WallAdjacency],
    upper: RoomLayout,
    lower: RoomLayout,
    gap_m: float,
) -> None:
    overlap_start, overlap_length = _overlap(
        upper.x,
        upper.x + upper.width,
        lower.x,
        lower.x + lower.width,
    )
    if overlap_length < MIN_DOOR_CLEAR_WIDTH_M:
        return
    overlap_end = overlap_start + overlap_length
    result.extend(
        [
            WallAdjacency(
                room_id=upper.room_id,
                wall_order=3,
                neighbor_room_id=lower.room_id,
                neighbor_wall_order=1,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                # Wall 3 is stored right-to-left.
                overlap_start_on_wall_m=(upper.x + upper.width) - overlap_end,
            ),
            WallAdjacency(
                room_id=lower.room_id,
                wall_order=1,
                neighbor_room_id=upper.room_id,
                neighbor_wall_order=3,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                overlap_start_on_wall_m=overlap_start - lower.x,
            ),
        ]
    )


def _append_vertical_adjacency(
    result: list[WallAdjacency],
    left: RoomLayout,
    right: RoomLayout,
    gap_m: float,
) -> None:
    overlap_start, overlap_length = _overlap(
        left.y,
        left.y + left.length,
        right.y,
        right.y + right.length,
    )
    if overlap_length < MIN_DOOR_CLEAR_WIDTH_M:
        return
    overlap_end = overlap_start + overlap_length
    result.extend(
        [
            WallAdjacency(
                room_id=left.room_id,
                wall_order=2,
                neighbor_room_id=right.room_id,
                neighbor_wall_order=4,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                overlap_start_on_wall_m=overlap_start - left.y,
            ),
            WallAdjacency(
                room_id=right.room_id,
                wall_order=4,
                neighbor_room_id=left.room_id,
                neighbor_wall_order=2,
                gap_m=gap_m,
                overlap_length_m=overlap_length,
                # Wall 4 is stored bottom-to-top.
                overlap_start_on_wall_m=(right.y + right.length) - overlap_end,
            ),
        ]
    )


def derive_wall_adjacencies(rooms: list[RoomLayout]) -> list[WallAdjacency]:
    """Find facing walls from persisted/derived room rectangles."""
    result: list[WallAdjacency] = []
    for index, first in enumerate(rooms):
        for second in rooms[index + 1 :]:
            first_to_second_x = second.x - (first.x + first.width)
            second_to_first_x = first.x - (second.x + second.width)
            first_to_second_y = second.y - (first.y + first.length)
            second_to_first_y = first.y - (second.y + second.length)

            if -1e-6 <= first_to_second_x <= MAX_ADJACENCY_GAP_M:
                _append_vertical_adjacency(result, first, second, first_to_second_x)
            elif -1e-6 <= second_to_first_x <= MAX_ADJACENCY_GAP_M:
                _append_vertical_adjacency(result, second, first, second_to_first_x)

            if -1e-6 <= first_to_second_y <= MAX_ADJACENCY_GAP_M:
                _append_horizontal_adjacency(result, first, second, first_to_second_y)
            elif -1e-6 <= second_to_first_y <= MAX_ADJACENCY_GAP_M:
                _append_horizontal_adjacency(result, second, first, second_to_first_y)
    return result


def _wall_length(room: RoomLayout, wall_order: int) -> float:
    return room.width if wall_order in {1, 3} else room.length


def _centered_position(
    available_start: float, available_length: float, width: float
) -> float:
    return round(available_start + max((available_length - width) / 2, 0.0), 4)


def _fit_opening_position(
    *,
    available_start: float,
    available_length: float,
    width: float,
    occupied: list[tuple[float, float]],
) -> float | None:
    """Fit one opening inside a wall interval while preserving edge clearance."""
    free_start = available_start + OPENING_EDGE_CLEARANCE_M
    free_end = available_start + available_length - OPENING_EDGE_CLEARANCE_M
    if free_end - free_start + OPENING_NUMERIC_EPS_M < width:
        return None
    cursor = free_start
    for occupied_start, occupied_end in sorted(occupied):
        blocked_start = occupied_start - OPENING_EDGE_CLEARANCE_M
        blocked_end = occupied_end + OPENING_EDGE_CLEARANCE_M
        if blocked_end <= cursor:
            continue
        # A reservation beyond this particular room contact must not extend
        # the usable opening interval past the actual adjacent destination.
        gap_end = min(blocked_start, free_end)
        if gap_end - cursor + OPENING_NUMERIC_EPS_M >= width:
            return round(cursor + ((gap_end - cursor - width) / 2), 4)
        cursor = max(cursor, blocked_end)
    if free_end - cursor + OPENING_NUMERIC_EPS_M >= width:
        return round(cursor + ((free_end - cursor - width) / 2), 4)
    return None


def _fit_preferred_cased_span(
    adjacency: WallAdjacency, occupied: list[tuple[float, float]], *, minimum: float, preferred: float,
) -> tuple[float, float] | None:
    """Find the widest millimetre-sized cased span that keeps the opening type."""
    low, high = round(minimum * 1000), round(preferred * 1000)
    best = None
    while low <= high:
        size_mm = (low + high) // 2
        width = size_mm / 1000
        position = _fit_opening_position(
            available_start=adjacency.overlap_start_on_wall_m,
            available_length=adjacency.overlap_length_m,
            width=width,
            occupied=occupied,
        )
        if position is None:
            high = size_mm - 1
        else:
            best = position, width
            low = size_mm + 1
    return best


_RoomKey = tuple[float, float, str, str, float, float]


def _door_candidate_key(
    adjacency: WallAdjacency,
    room_by_id: dict[uuid.UUID, RoomLayout],
) -> tuple[int, int, float, float, _RoomKey, _RoomKey]:
    room = room_by_id[adjacency.room_id]
    neighbor = room_by_id[adjacency.neighbor_room_id]
    circulation_rank = (
        0
        if {
            room.room_type.lower(),
            neighbor.room_type.lower(),
        }
        & CIRCULATION_TYPES
        else 1
    )
    return (
        int(room.room_type.lower() in PRIVATE_TRANSIT_TYPES)
        + int(neighbor.room_type.lower() in PRIVATE_TRANSIT_TYPES),
        circulation_rank,
        adjacency.gap_m,
        -adjacency.overlap_length_m,
        # The two directions of a shared wall often have the same score.
        # Fresh UUIDs must not change the host, device clearance or route length.
        _semantic_room_key(room),
        _semantic_room_key(neighbor),
    )


def _best_exterior_wall(
    room: RoomLayout,
    adjacency_by_wall: dict[tuple[uuid.UUID, int], WallAdjacency],
    occupied: Mapping[tuple[uuid.UUID, int], list[tuple[float, float]]] | None = None,
) -> int | None:
    candidates = [
        wall_order
        for wall_order in (1, 2, 3, 4)
        if (room.room_id, wall_order) not in adjacency_by_wall
    ]
    if not candidates:
        return None
    if occupied is not None:
        available = []
        for order in candidates:
            length = _wall_length(room, order)
            width = min(DEFAULT_DOOR_WIDTH_M,
                math.floor(max(length-2*OPENING_EDGE_CLEARANCE_M+OPENING_NUMERIC_EPS_M, 0.)*1000)/1000)
            if width >= MIN_DOOR_CLEAR_WIDTH_M and _fit_opening_position(available_start=0.,
                    available_length=length, width=width, occupied=occupied.get((room.room_id, order), [])) is not None:
                available.append(order)
        candidates = available
        if not candidates:
            return None
    return max(candidates, key=lambda order: (_wall_length(room, order), -order))


def _semantic_room_key(room: RoomLayout) -> _RoomKey:
    return (room.y, room.x, room.name, room.room_type, room.width, room.length)


def _should_use_cased_opening(
    room_type_a: str,
    room_type_b: str,
    mode: str | None,
) -> bool:
    """Return True when two adjacent rooms should connect via an open cased_opening (BQ-3)."""
    if mode is None:
        return False
    a, b = room_type_a.lower(), room_type_b.lower()
    # Upper-floor / hall-to-hall passages (e.g. LND-02 <-> HALL-02 <-> HALL-02-CROSS) stay open
    if a in _HALLWAY_OPEN_TYPES and b in _HALLWAY_OPEN_TYPES:
        return True
    pair = frozenset({a, b})
    if mode == "full_open_plan":
        return pair <= {"living_room", "dining_room", "kitchen"} and len(pair) == 2
    if mode in {"living_dining_open_kitchen_closed", "open_living_dining_closed_kitchen"}:
        return pair == frozenset({"living_room", "dining_room"})
    return False


def _window_pair(length: float, occupied: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Two equal windows in whole 50 mm steps, one on each side of a column that is too close for a single one."""
    end = length - OPENING_EDGE_CLEARANCE_M
    gaps, cursor = [], OPENING_EDGE_CLEARANCE_M
    for low, high in [*sorted(occupied), (length, length)]:
        low = min(low - OPENING_EDGE_CLEARANCE_M, end)
        if low - cursor + OPENING_NUMERIC_EPS_M >= DEFAULT_WINDOW_WIDTH_M:
            gaps.append((cursor, low - cursor))
        cursor = max(cursor, high + OPENING_EDGE_CLEARANCE_M)
    if len(gaps) != 2:
        return []
    free = min(PUBLIC_ROOM_WINDOW_WIDTH_M, *(size for _, size in gaps))
    width = round(math.floor((free + OPENING_NUMERIC_EPS_M) / 0.05 + 1e-6) * 0.05, 3)
    return [(_centered_position(start, size, width), width) for start, size in gaps]


def derive_preliminary_openings(
    rooms: list[RoomLayout], *, assembly_selections: Mapping[str, Any] | None = None,
    reserved_wall_spans: Mapping[tuple[uuid.UUID, int], list[tuple[float, float]]] | None = None,
    retained_openings: Sequence[DerivedOpening] = (),
    noneditable_room_ids: frozenset[uuid.UUID] = frozenset(),
    vehicle_front_y_m: float | None = None,
    allow_exterior_entry: bool = True,
    open_carport_sides: bool = False,
    vehicle_opening_height_m: float = 2.1,
    public_zone_partition_mode: str | None = None,
    ac_target_room_types: frozenset[str] | None = None,
    split_public_windows: bool = False,
) -> list[DerivedOpening]:
    """Derive flexible draft doors/windows from actual room placement.

    Every internal door represents a real adjacency. Windows are placed only on
    walls classified as exterior by the same topology. The result intentionally
    remains preliminary until an engineer confirms coordinates and clearances.
    """
    selections = validate_opening_assembly_selections(
        assembly_selections if assembly_selections is not None else {})
    room_by_id = {room.room_id: room for room in rooms}
    adjacencies = derive_wall_adjacencies(rooms)
    adjacency_by_wall = {
        (adjacency.room_id, adjacency.wall_order): adjacency
        for adjacency in adjacencies
    }
    openings: list[DerivedOpening] = []
    occupied_by_wall: dict[tuple[uuid.UUID, int], list[tuple[float, float]]] = {}
    for (room_id, order), spans in (reserved_wall_spans or {}).items():
        room = room_by_id.get(room_id)
        if room is None or order not in (1, 2, 3, 4):
            raise ValueError("NEEDS_ENGINEER_INPUT: reserved opening span has no source wall")
        for low, high in spans:
            if (isinstance(low, bool) or isinstance(high, bool) or not math.isfinite(low) or not math.isfinite(high)
                    or low < -1e-9 or high <= low or high > _wall_length(room, order)+1e-9):
                raise ValueError("NEEDS_ENGINEER_INPUT: invalid reserved opening interval")
        occupied_by_wall[room_id, order] = list(spans)
    adjacency_by_direction = {
        (adjacency.room_id, adjacency.neighbor_room_id): adjacency
        for adjacency in adjacencies
    }

    parent = {room.room_id: room.room_id for room in rooms}

    def find(room_id: uuid.UUID) -> uuid.UUID:
        while parent[room_id] != room_id:
            parent[room_id] = parent[parent[room_id]]
            room_id = parent[room_id]
        return room_id

    for retained in retained_openings:
        room = room_by_id.get(retained.room_id)
        if room is None or retained.wall_order not in (1, 2, 3, 4):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: retained opening has no actual source host")
        low, high = retained.position_along_wall_m, retained.position_along_wall_m+retained.width_m
        if low < 0 or retained.width_m <= 0 or high > _wall_length(room, retained.wall_order)+1e-7:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: retained opening outside source wall")
        occupied_by_wall.setdefault((room.room_id, retained.wall_order), []).append((low, high))
        if (not is_room_passage(retained.opening_type, retained.opening_subtype)
                or retained.connects_to_room_id is None):
            continue
        neighbor = room_by_id.get(retained.connects_to_room_id)
        adjacency = adjacency_by_direction.get((room.room_id, retained.connects_to_room_id))
        reverse = adjacency_by_direction.get((retained.connects_to_room_id, room.room_id))
        if neighbor is None or adjacency is None or reverse is None or adjacency.wall_order != retained.wall_order:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: retained door has no actual adjacent destination")
        if (low < adjacency.overlap_start_on_wall_m-1e-7
                or high > adjacency.overlap_start_on_wall_m+adjacency.overlap_length_m+1e-7):
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: retained door misses source destination boundary")
        source_corners = {1: (room.x, 1), 2: (room.y, 1),
                          3: (room.x+room.width, -1), 4: (room.y+room.length, -1)}
        neighbor_corners = {1: (neighbor.x, 1), 2: (neighbor.y, 1),
                            3: (neighbor.x+neighbor.width, -1), 4: (neighbor.y+neighbor.length, -1)}
        base, direction = source_corners[retained.wall_order]
        other_base, other_direction = neighbor_corners[reverse.wall_order]
        mirror = sorted(((base+direction*value-other_base)/other_direction for value in (low, high)))
        occupied_by_wall.setdefault((neighbor.room_id, reverse.wall_order), []).append((mirror[0], mirror[1]))
        first_root, second_root = find(room.room_id), find(neighbor.room_id)
        parent[second_root] = first_root

    unique_edges: dict[frozenset[uuid.UUID], WallAdjacency] = {}
    for adjacency in adjacencies:
        if adjacency.room_id in noneditable_room_ids:
            continue
        pair = frozenset({adjacency.room_id, adjacency.neighbor_room_id})
        current = unique_edges.get(pair)
        if current is None or _door_candidate_key(
            adjacency, room_by_id
        ) < _door_candidate_key(current, room_by_id):
            unique_edges[pair] = adjacency

    position: float | None

    # A minimum spanning forest prevents isolated room clusters and duplicate
    # decorative doors. Circulation-facing, short-gap, wide-overlap edges win.
    ranked_edges = sorted(unique_edges.values(), key=lambda edge: _door_candidate_key(edge, room_by_id))
    # In an open plan, reserve feasible public passages before a wider
    # utility-room edge can connect the same rooms indirectly. If the
    # passage cannot fit, retain the normal door and circulation ordering.
    preferred = [
        edge for edge in ranked_edges
        if public_zone_partition_mode == "full_open_plan"
        and _should_use_cased_opening(
            room_by_id[edge.room_id].room_type, room_by_id[edge.neighbor_room_id].room_type,
            public_zone_partition_mode,
        )
        and room_by_id[edge.room_id].room_type.lower() not in _HALLWAY_OPEN_TYPES
    ]
    for index, selected in enumerate(preferred + ranked_edges):
        first_root = find(selected.room_id)
        second_root = find(selected.neighbor_room_id)
        if first_root == second_root:
            continue
        room_a = room_by_id[selected.room_id]
        room_b = room_by_id[selected.neighbor_room_id]
        host_key = selected.room_id, selected.wall_order
        reverse = adjacency_by_direction[(selected.neighbor_room_id, selected.room_id)]
        reverse_key = reverse.room_id, reverse.wall_order
        mirror_sum = (selected.overlap_start_on_wall_m + selected.overlap_length_m
                      + reverse.overlap_start_on_wall_m)
        occupied = occupied_by_wall.get(host_key, [])
        use_cased = _should_use_cased_opening(
            room_a.room_type, room_b.room_type, public_zone_partition_mode
        )
        max_clear = math.floor(
            max(
                selected.overlap_length_m - (2 * OPENING_EDGE_CLEARANCE_M) + OPENING_NUMERIC_EPS_M,
                0.0,
            )
            * 1000
        ) / 1000
        is_hall_pair = (
            room_a.room_type.lower() in _HALLWAY_OPEN_TYPES
            and room_b.room_type.lower() in _HALLWAY_OPEN_TYPES
        )
        min_cased_w = MIN_DOOR_CLEAR_WIDTH_M if is_hall_pair else 1.00
        if use_cased and max_clear >= min_cased_w:
            # Wide open cased opening (up to 2.20 m; narrow halls open nearly full clear width)
            target_cased_w = min(
                2.20,
                max_clear,
                max(min_cased_w, round(selected.overlap_length_m - (0.20 if is_hall_pair else 0.40), 3)),
            )
            fitted = _fit_preferred_cased_span(
                selected, occupied, minimum=min_cased_w, preferred=target_cased_w,
            )
            if fitted is not None:
                position, width = fitted
                openings.append(
                    DerivedOpening(
                        room_id=selected.room_id,
                        wall_order=selected.wall_order,
                        opening_type="opening",
                        opening_subtype=CASED_OPENING_SUBTYPE,
                        width_m=width,
                        height_m=2.2,
                        sill_height_m=0.0,
                        position_along_wall_m=position,
                        connects_to_room_id=selected.neighbor_room_id,
                        swing_direction=None,
                        swing_side=None,
                        source_rule=CASED_OPENING_RULE,
                    )
                )
                occupied_by_wall.setdefault(host_key, []).append((position, position + width))
                occupied_by_wall.setdefault(reverse_key, []).append(
                    (mirror_sum - position - width, mirror_sum - position)
                )
                parent[second_root] = first_root
                continue

        if index < len(preferred):
            continue
        door_width = min(DEFAULT_DOOR_WIDTH_M, max_clear)
        if door_width < MIN_DOOR_CLEAR_WIDTH_M:
            continue
        position = _fit_opening_position(
            available_start=selected.overlap_start_on_wall_m,
            available_length=selected.overlap_length_m,
            width=door_width,
            occupied=occupied,
        )
        if position is None:
            continue
        openings.append(
            DerivedOpening(
                room_id=selected.room_id,
                wall_order=selected.wall_order,
                opening_type="door",
                opening_subtype="single_swing",
                width_m=round(door_width, 3),
                height_m=2.0,
                sill_height_m=0.0,
                position_along_wall_m=position,
                connects_to_room_id=selected.neighbor_room_id,
                swing_direction="inward",
                swing_side="left",
            )
        )
        occupied_by_wall.setdefault(host_key, []).append((position, position + door_width))
        occupied_by_wall.setdefault(reverse_key, []).append(
            (mirror_sum - position - door_width, mirror_sum - position)
        )
        parent[second_root] = first_root

    ordered_rooms = sorted(rooms, key=_semantic_room_key)
    if vehicle_front_y_m is not None:
        if isinstance(vehicle_front_y_m, bool) or not math.isfinite(vehicle_front_y_m):
            raise ValueError("NEEDS_ENGINEER_INPUT: vehicle frontage needs finite source coordinates")
        for room in ordered_rooms:
            if room.room_type.lower() not in {"parking", "garage"} or room.room_id in noneditable_room_ids:
                continue
            if abs(room.y-vehicle_front_y_m) > 1e-8 or (room.room_id, 1) in adjacency_by_wall:
                raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: vehicle bay does not contact actual source frontage")
            width = round(room.width-2*OPENING_EDGE_CLEARANCE_M, 3)
            position = _fit_opening_position(available_start=0., available_length=room.width,
                width=width, occupied=occupied_by_wall.get((room.room_id, 1), []))
            if width <= 0 or position is None:
                raise ValueError("NEEDS_ENGINEER_INPUT: no source frontage span for preliminary vehicle opening")
            openings.append(DerivedOpening(room_id=room.room_id, wall_order=1, opening_type="opening",
                opening_subtype=VEHICLE_OPEN_FRONT_SUBTYPE, width_m=width, height_m=vehicle_opening_height_m, sill_height_m=0.,
                position_along_wall_m=position, source_rule=VEHICLE_OPEN_FRONT_RULE))
            occupied_by_wall.setdefault((room.room_id, 1), []).append((position, position+width))
            if open_carport_sides:
                for order in (2, 3, 4):
                    key = (room.room_id, order)
                    if key in adjacency_by_wall:
                        continue
                    span = _wall_length(room, order)
                    clear = round(span - 2 * OPENING_EDGE_CLEARANCE_M, 3)
                    offset = _fit_opening_position(available_start=0., available_length=span, width=clear,
                        occupied=occupied_by_wall.get(key, []))
                    if clear < MIN_DOOR_CLEAR_WIDTH_M or offset is None:
                        continue
                    openings.append(DerivedOpening(room_id=room.room_id, wall_order=order, opening_type="opening",
                        opening_subtype=CARPORT_OPEN_SIDE_SUBTYPE, width_m=clear, height_m=vehicle_opening_height_m, sill_height_m=0.,
                        position_along_wall_m=offset, source_rule="brief_open_carport_side_v1"))
                    occupied_by_wall.setdefault(key, []).append((offset, offset + clear))

    # Ensure the plan has one explicit exterior entry when the program includes
    # an entry-capable room. This is not used to manufacture doors for bedrooms.
    entry_room = next(
        (
            room
            for room in ordered_rooms
            if room.room_type.lower() in ENTRY_ROOM_TYPES
            and room.room_id not in noneditable_room_ids
            and _best_exterior_wall(room, adjacency_by_wall, occupied_by_wall) is not None
        ),
        None,
    )
    has_retained_entry = any(row.opening_type == "door" and row.connects_to_room_id is None
        and room_by_id[row.room_id].room_type.lower() in ENTRY_ROOM_TYPES for row in retained_openings)
    if allow_exterior_entry and entry_room is not None and not has_retained_entry:
        wall_order = _best_exterior_wall(entry_room, adjacency_by_wall, occupied_by_wall)
        assert wall_order is not None
        wall_length = _wall_length(entry_room, wall_order)
        width = min(DEFAULT_DOOR_WIDTH_M,
                    math.floor(max(wall_length - 2 * OPENING_EDGE_CLEARANCE_M
                                   + OPENING_NUMERIC_EPS_M, 0.0) * 1000) / 1000)
        position = _fit_opening_position(
            available_start=0.0,
            available_length=wall_length,
            width=width,
            occupied=occupied_by_wall.get((entry_room.room_id, wall_order), []),
        )
        if width >= MIN_DOOR_CLEAR_WIDTH_M and position is not None:
            openings.append(
                DerivedOpening(
                    room_id=entry_room.room_id,
                    wall_order=wall_order,
                    opening_type="door",
                    opening_subtype="entry_single_swing",
                    width_m=round(width, 3),
                    height_m=2.1,
                    sill_height_m=0.0,
                    position_along_wall_m=position,
                    swing_direction="inward",
                    swing_side="right",
                    source_rule="brief_room_public_topology_entry_v2",
                )
            )
            occupied_by_wall.setdefault(
                (entry_room.room_id, wall_order), []
            ).append((position, position + width))

    front_y_m = min((r.y for r in rooms), default=0.0)
    for room in rooms:
        if room.room_id in noneditable_room_ids:
            continue
        room_type = room.room_type.lower()
        if room_type not in WINDOW_ROOM_TYPES:
            continue
        if room_type in {"bathroom", "toilet", "wc"}:
            requested_width = BATHROOM_WINDOW_WIDTH_M
        elif room_type in PUBLIC_WINDOW_ROOM_TYPES:
            requested_width = PUBLIC_ROOM_WINDOW_WIDTH_M
        else:
            requested_width = DEFAULT_WINDOW_WIDTH_M
        prefer_front = (
            room_type in {"bedroom", "master_bedroom", "living_room", "dining_room"}
            and abs(room.y - front_y_m) <= 1e-6
        )
        exterior_walls = sorted(
            (
                wall_order
                for wall_order in (1, 2, 3, 4)
                if (room.room_id, wall_order) not in adjacency_by_wall
            ),
            key=lambda wall_order: (
                0 if (prefer_front and wall_order == 1 and _wall_length(room, 1) >= 1.2) else 1,
                -_wall_length(room, wall_order),
                wall_order,
            ),
        )
        # If this room requires AC wall hosting (BQ-6/P-10), verify placing the window still
        # leaves >= 1.15 m of clear solid wall on at least one wall of the room.
        needs_ac_wall = bool(ac_target_room_types and room_type in ac_target_room_types)

        def _room_has_ac_clear_wall(
            extra_wall_order: int | None = None,
            extra_span: tuple[float, float] | None = None,
        ) -> bool:
            for order in (1, 2, 3, 4):
                wlen = _wall_length(room, order)
                occ = list(occupied_by_wall.get((room.room_id, order), []))
                if extra_wall_order == order and extra_span is not None:
                    occ.append(extra_span)
                if _fit_opening_position(
                    available_start=0.0,
                    available_length=wlen,
                    width=1.15,
                    occupied=occ,
                ) is not None:
                    return True
            return False

        for wall_order in exterior_walls:
            wall_length = _wall_length(room, wall_order)
            width = min(requested_width, max(wall_length - 0.4, 0.0))
            if width < 0.45:
                continue
            position = _fit_opening_position(
                available_start=0.0,
                available_length=wall_length,
                width=width,
                occupied=occupied_by_wall.get((room.room_id, wall_order), []),
            )
            if position is None:
                continue
            if needs_ac_wall and not _room_has_ac_clear_wall(wall_order, (position, position + width)):
                # Narrow the window slightly to preserve a 1.15 m AC mounting zone if needed
                narrowed = round(max(0.60, min(width, wall_length - 1.55)), 3)
                if narrowed >= 0.60:
                    n_pos = _fit_opening_position(
                        available_start=0.0,
                        available_length=wall_length,
                        width=narrowed,
                        occupied=occupied_by_wall.get((room.room_id, wall_order), []),
                    )
                    if n_pos is not None and _room_has_ac_clear_wall(wall_order, (n_pos, n_pos + narrowed)):
                        width, position = narrowed, n_pos
            openings.append(
                DerivedOpening(
                    room_id=room.room_id,
                    wall_order=wall_order,
                    opening_type="window",
                    opening_subtype="sliding",
                    width_m=round(width, 3),
                    height_m=(
                        0.6
                        if room_type in {"bathroom", "toilet", "wc"}
                        else 1.2
                    ),
                    sill_height_m=(
                        1.5
                        if room_type in {"bathroom", "toilet", "wc"}
                        else 0.9
                    ),
                    position_along_wall_m=position,
                )
            )
            occupied_by_wall.setdefault((room.room_id, wall_order), []).append(
                (position, position + width)
            )
            break
        else:
            # A living space must not stay without outside air only because a column splits its wall.
            for wall_order in exterior_walls if split_public_windows and room_type in PUBLIC_WINDOW_ROOM_TYPES else ():
                split_key = (room.room_id, wall_order)
                already = list(occupied_by_wall.get(split_key, []))
                windows = _window_pair(_wall_length(room, wall_order), already)
                occupied_by_wall[split_key] = already + [(at, at + wide) for at, wide in windows]
                if needs_ac_wall and not _room_has_ac_clear_wall():
                    occupied_by_wall[split_key], windows = already, []
                for at, wide in windows:
                    openings.append(DerivedOpening(
                        room_id=room.room_id, wall_order=wall_order, opening_type="window", opening_subtype="sliding",
                        width_m=wide, height_m=1.2, sill_height_m=0.9, position_along_wall_m=at,
                        source_rule=SPLIT_WINDOW_RULE,
                    ))
                if windows:
                    break

    return apply_preliminary_opening_profiles(openings, selections)


def apply_preliminary_opening_profiles(
    openings: list[DerivedOpening], selections: Mapping[str, Any],
) -> list[DerivedOpening]:
    """Bind the same draft profiles for room and stairwell openings before explicit selections."""
    return apply_opening_assembly_selections([
        replace(opening, assembly_profile=_PRELIMINARY_WINDOW
                if opening.opening_type == "window" else _PRELIMINARY_DOOR
                if opening.opening_type == "door" else None)
        for opening in openings
    ], selections)


__all__ = [
    "CirculationEvidence",
    "DerivedOpening",
    "apply_preliminary_opening_profiles",
    "OpeningAssemblyProfile",
    "OpeningAssemblyInputError",
    "OpeningSectionAssemblyProfile",
    "WallAdjacency",
    "apply_opening_assembly_selections",
    "derive_preliminary_openings",
    "derive_wall_adjacencies",
    "evaluate_circulation_connections",
    "evaluate_derived_circulation",
    "validate_opening_assembly",
    "validate_opening_assembly_selections",
    "validate_opening_section_assembly",
]
