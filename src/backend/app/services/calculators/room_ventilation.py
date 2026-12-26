"""Preliminary room ventilation for a newly materialized residential Run.

Use the verified pilot area ledger and the finished ceiling, never cooling BTU
inputs. A rough wall cut is only a ceiling on possible free area. Requiring
sourced free area for a positive screen is a conservative project policy.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from typing import Any

from app.services.house_traits import has_fixed_frame

Row = dict[str, Any]
ZERO = Decimal(0)

# Thai Ministerial Regulation 39 (2537), §§9, 12–16 and Tables 4 & 5.
# Bangkok Building Ordinance (2544), §§61, 64–67. Only directly listed
# residential uses. Do not assign hotel/condominium rates to detached bedrooms.
_REGULATION = "https://webportal.bangkok.go.th/public/user_files_editor/95/ITA2566/O4/CI/ci-7.pdf"
_BANGKOK = "https://webportal.bangkok.go.th/public/user_files_editor/75/basic_info/Laws/03_Yota/Legis_Building_2544.pdf"
_ACH = {"bathroom": 2, "toilet": 2, "wc": 2, "kitchen": 12}
_AC_PER_M2 = {"bathroom": 10, "toilet": 10, "wc": 10, "kitchen": 30}


def _number(value: object) -> Decimal | None:
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        return None
    return n if n.is_finite() and n >= ZERO else None


def _opening(op: Row, wall: Row | None, room: Row) -> Row:
    subtype = op.get("opening_subtype")
    row: Row = dict(opening_id=op["id"], wall_id=op.get("wall_segment_id"),
                    kind=op.get("opening_type"), subtype=subtype)
    if (not wall or wall.get("room_id") != room["id"]
            or wall.get("floor_id") != room["floor_id"] or op.get("floor_id") != room["floor_id"]):
        return dict(row, basis="HOST_UNRESOLVED", free_m2=None, upper_m2=None)
    if op.get("connects_to_room_id") or subtype == "stair_passage":
        return dict(row, basis="INTERNAL", free_m2=0, upper_m2=0)
    if subtype in {"fixed", "fixed_circular_infill"}:
        return dict(row, basis="FIXED", free_m2=0, upper_m2=0)
    width, height = _number(op.get("width_m")), _number(op.get("height_m"))
    if not width or not height:
        return dict(row, basis="SIZE_UNRESOLVED", free_m2=None, upper_m2=None)
    gross = width * height
    row["rough_m2"] = float(gross)
    # A wall can be shared along only part of its length. A missing neighbour
    # alone does not establish outside exposure at the cut.
    if (wall.get("is_exterior") is not True or wall.get("adjacent_wall_segment_id")
            or op.get("opening_type") not in {"window", "door", "opening"}):
        return dict(row, basis="EXPOSURE_UNRESOLVED", free_m2=None, upper_m2=float(gross))
    props = op.get("properties") or {}
    free = _number(props.get("ventilation_free_area_m2"))
    source = props.get("ventilation_source")
    if free is None or free > gross or not isinstance(source, str) or not source.strip():
        return dict(row, basis="FREE_AREA_UNCONFIRMED", free_m2=None, upper_m2=float(gross))
    return dict(row, basis="DOCUMENTED", source=source.strip(), free_m2=float(free), upper_m2=float(free))


def _review_room(room: Row, area: Decimal, openings: list[Row], finishes: list[Row], conditioned: bool) -> Row:
    required = area / 10
    known = sum((Decimal(str(o["free_m2"])) for o in openings if o["free_m2"] is not None), ZERO)
    upper = (sum((Decimal(str(o["upper_m2"])) for o in openings), ZERO)
             if all(o["upper_m2"] is not None for o in openings) else None)
    natural = ("SUFFICIENT" if known >= required else
               "INSUFFICIENT" if upper is not None and upper < required else "UNKNOWN")
    kind = room["room_type"]
    finish = finishes[0] if len(finishes) == 1 and finishes[0].get("floor_id") == room["floor_id"] else {}
    height_mm = _number(finish.get("height_above_floor_mm"))
    # The main ceiling bounds the volume from above where local beam boxes
    # lower the soffit. Never substitute storey height for finished height.
    volume = area * height_mm / 1000 if height_mm else None
    row: Row = dict(room_id=room["id"], room_code=room["room_code"], floor_id=room["floor_id"],
                    room_type=kind, net_m2=float(area), conditioned=conditioned, openings=openings,
                    required_open_m2=float(required), known_open_m2=float(known),
                    upper_open_m2=float(upper) if upper is not None else None,
                    natural_status=natural, finish_id=finish.get("finish_id"),
                    height_mm=float(height_mm) if height_mm else None,
                    volume_upper_m3=float(volume) if volume else None, min_flow_m3_h=None)
    if not conditioned:
        if kind in {"storage", "storage_room"}:
            return dict(row, status="EXEMPT", reason="STORAGE", natural_status="NOT_APPLICABLE",
                        required_open_m2=None)
        if natural == "SUFFICIENT":
            return dict(row, status="NATURAL", reason="DOCUMENTED_OPEN_AREA")
        if natural == "UNKNOWN":
            # Show a sizing alternative without selecting or costing a fan.
            if volume and kind in _ACH:
                row["if_mechanical_m3_h"] = _flow(volume, _ACH[kind])
                row["alternative_ach"] = _ACH[kind]
            return dict(row, status="HOLD", reason="CONFIRM_EXTERIOR_FREE_AREA")
    rate = (_AC_PER_M2 if conditioned else _ACH).get(kind)
    if rate is None:
        return dict(row, status="HOLD", reason="REVIEW_COMPARABLE_USE")
    basis = area if conditioned else volume
    if basis is None:
        return dict(row, status="HOLD", reason="CONFIRM_CEILING_HEIGHT")
    return dict(row, status="CONDITIONED" if conditioned else "MECHANICAL",
                reason="CONDITIONED_SPACE" if conditioned else "OPEN_AREA_SHORTFALL",
                rate=rate, rate_unit="m3/h/m2" if conditioned else "ACH",
                min_flow_m3_h=_flow(basis, rate), table=5 if conditioned else 4)


def _flow(basis: Decimal, rate: int) -> float:
    return float((basis * rate).quantize(Decimal("0.01"), rounding=ROUND_CEILING))


def _explain_inner_rooms(rows: list[Row], openings: list[Row]) -> None:
    """Say why a room without outside air is on hold. The status never changes here.

    Rooms joined by an open passage may share the windows of the group. An engineer must accept that,
    so the row shows the sums of the group and stays on hold.
    """
    by_id = {r["room_id"]: r for r in rows}
    linked: dict[str, set[str]] = defaultdict(set)
    for op in openings:
        one, other = op["room_id"], op.get("connects_to_room_id")
        if op.get("opening_subtype") == "cased_opening" and other is not None and {one, other} <= by_id.keys():
            linked[one].add(other)
            linked[other].add(one)
    for row in rows:
        if row["status"] != "HOLD" or row["reason"] != "REVIEW_COMPARABLE_USE" or row["upper_open_m2"] != 0:
            continue
        group, queue = {row["room_id"]}, [row["room_id"]]
        while queue:
            for other in linked[queue.pop()] - group:
                group.add(other)
                queue.append(other)
        joined = [r for r in rows if r["room_id"] in group]
        if len(joined) == 1 or any(r["upper_open_m2"] is None for r in joined):
            row["reason"] = "NO_OUTSIDE_OPENING"
            continue
        required, upper = (round(sum(r[key] for r in joined), 4) for key in ("net_m2", "upper_open_m2"))
        row.update(reason="REVIEW_JOINED_ROOMS" if upper >= required / 10 else "NO_OUTSIDE_OPENING", joined={
            "room_codes": sorted(r["room_code"] for r in joined),
            "required_open_m2": round(required / 10, 4), "upper_open_m2": upper})


def review_ventilation(snapshot: Row, hvac: Row, *, run_id: str, spec_id: str) -> Row | None:
    """Read only this Run's verified geometry. Do not retrofit legacy results."""
    geometry = snapshot.get("architecture_geometry") or {}
    pilot = geometry.get("pilot_layout")
    if not isinstance(pilot, dict) or not has_fixed_frame(pilot):
        return None
    ledger = (snapshot.get("brief_configuration") or {}).get("pilot_area_ledger") or {}
    if (not run_id or not spec_id or geometry.get("design_run_id") != run_id
            or geometry.get("spec_id") != spec_id or ledger.get("source_spec_id") != spec_id
            or ledger.get("archetype_id") != pilot["archetype_id"]):
        raise ValueError("VENTILATION_SOURCE_MISMATCH")

    rooms = {r["id"]: r for r in geometry["rooms"]}
    walls = {w["id"]: w for w in geometry["walls"]}
    openings: dict[str, list[Row]] = defaultdict(list)
    seen: set[str] = set()
    for op in geometry["openings"]:
        rid = op["room_id"]
        if rid not in rooms or not op.get("id") or op["id"] in seen:
            raise ValueError("VENTILATION_OPENING_ID")
        seen.add(op["id"])
        openings[rid].append(_opening(op, walls.get(op.get("wall_segment_id")), rooms[rid]))
    finishes: dict[str, list[Row]] = defaultdict(list)
    for finish in (snapshot.get("architecture") or {}).get("ceiling_finishes") or []:
        finishes[finish["room_id"]].append(finish)
    cooled = {r["room_id"] for r in hvac["ac_rooms"]}
    rows: list[Row] = []
    measured: set[str] = set()
    for floor in ledger["floors"]:
        for entry in floor["rooms"]:
            rid = entry["room_id"]
            room = rooms.get(rid)
            if (not room or rid in measured or room["floor_id"] != floor["floor_id"]
                    or room["room_code"] != entry["code"]):
                raise ValueError("VENTILATION_ROOM_MISMATCH")
            measured.add(rid)
            if entry["category"] != "interior":
                continue
            area = _number(entry.get("net_m2"))
            if not area:
                raise ValueError("VENTILATION_ROOM_AREA")
            rows.append(_review_room(room, area, openings[rid], finishes[rid], rid in cooled))
    if (not rows or measured != rooms.keys() or not cooled <= measured
            or len(rooms) != len(geometry["rooms"]) or len(walls) != len(geometry["walls"])):
        raise ValueError("VENTILATION_INCOMPLETE_INVENTORY")
    _explain_inner_rooms(rows, geometry["openings"])

    return {
        "version": 1, "run_id": run_id, "spec_id": spec_id, "status": "PRELIMINARY",
        "sources": {"mr39": _REGULATION, "bangkok_2544": _BANGKOK},
        "area_basis": "pilot_area_ledger.net_m2", "rooms": rows,
        "mechanical_room_ids": [r["room_id"] for r in rows if r["status"] == "MECHANICAL"],
        # A conditioned bedroom still counts as cooled while its comparable
        # outdoor-air rate is under review.
        "conditioned_room_ids": [r["room_id"] for r in rows if r["conditioned"]],
        "hold_room_ids": [r["room_id"] for r in rows if r["status"] == "HOLD"],
        "pending_design": ["air_intake_and_discharge", "makeup_air", "duty_at_pressure",
                           "operation_during_occupancy", "circuit_and_cost"],
    }
