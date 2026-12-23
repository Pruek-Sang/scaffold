"""One type mark per opening specification, independent of instance IDs."""
from collections.abc import Mapping, Sequence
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


def opening_numbers(places: Mapping[str, tuple[str, int, float, float]]) -> dict[str, str]:
    """One number per opening, such as D203: floor 2, third door from the top left of the plan.

    ``places`` gives the opening type, the floor and the centre in millimetres. The number has three digits, so
    that it cannot be read as a type mark such as D02.
    """
    letters = {"door": "D", "window": "W"}
    result, counts = {}, dict[tuple[str, int], int]()
    # The shift keeps half millimetres from rounding differently in two documents.
    for key, (kind, floor, _x, _y) in sorted(
            places.items(), key=lambda item: (item[1][1], -round(item[1][3] + .2), round(item[1][2] + .2), item[0])):
        group = (letters.get(kind.lower(), "O"), floor)
        counts[group] = counts.get(group, 0) + 1
        result[key] = f"{group[0]}{floor}{counts[group]:02d}"
    return result


def door_hand(side: str, direction: str) -> str:
    """Hinge side seen from the side the leaf opens to. The Run stores the side along its host wall."""
    if side not in {"left", "right"} or direction not in {"inward", "outward"}:
        raise ValueError("A door hand needs a side and a direction")
    return side if direction == "outward" else {"left": "right", "right": "left"}[side]
