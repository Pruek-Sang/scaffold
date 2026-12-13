"""One type mark per opening specification, independent of instance IDs."""
from collections.abc import Sequence
from typing import Any, NamedTuple


def wet_room_ids(rooms) -> set[str]:
    return {str(room["id"]) for room in rooms if room.get("id") and
           str(room.get("room_type") or room.get("type") or "").strip().lower() in
           {"bathroom", "toilet", "wc", "ห้องน้ำ"}}


def classify_openings(openings, rooms):
    wet = wet_room_ids(rooms)
    result = []
    for op in openings:
        if not isinstance(op, dict):
            continue
        adjacent = {str(op.get(field)) for field in ("room_id", "connects_to_room_id")}
        bath = (op.get("wet_room") or wet.intersection(adjacent)
                or "bath" in str(op.get("opening_subtype") or "").lower())
        result.append({**op, "wet_room": bool(bath) and op.get("opening_type") == "door"})
    return result


class OpeningScheduleType(NamedTuple):
    kind: str
    width_mm: int
    height_mm: int
    sill_mm: int
    subtype: str
    wet_room: bool = False


def opening_schedule_type(opening: dict[str, Any]) -> OpeningScheduleType | None:
    kind = str(opening.get("opening_type") or opening.get("type") or "").lower()
    subtype = str(opening.get("opening_subtype") or "").lower()
    if kind not in {"door", "window"} or subtype in {"cased_opening", "stair_passage", "vehicle_open_front"}:
        return None
    dimensions: list[int] = []
    for field, default in (("width", 0.9), ("height", 2.05), ("sill_height", 0.9 if kind == "window" else 0.0)):
        mm_value = opening.get(f"{field}_mm")
        metres = opening.get(f"{field}_m")
        dimensions.append(round(float(mm_value) if mm_value is not None
                                else 1000.0 * (float(metres) if metres is not None else default)))
    width, height, sill = dimensions
    return OpeningScheduleType(kind, width, height, sill, subtype, bool(opening.get('wet_room')))


def opening_marks(types: Sequence[OpeningScheduleType]) -> dict[OpeningScheduleType, str]:
    """Keep one mark for an opening type across all floors and linked sheets."""
    result = {}
    counts = {"door": 0, "window": 0}
    for kind in sorted(set(types), key=lambda item: (
        item.kind, -item.width_mm, -item.height_mm, item.sill_mm, item.subtype, item.wet_room,
    )):
        counts[kind.kind] += 1
        result[kind] = f"{kind.kind[0].upper()}{counts[kind.kind]:02d}"
    return result
