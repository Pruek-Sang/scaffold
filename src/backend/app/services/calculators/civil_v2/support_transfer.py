"""Distribute preliminary tributary loads over supported spans of the same storey.

Projected lengths apportion the existing panel edge share. No bending model or
confirmation of the physical wall support is implied by this calculation.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterator
from itertools import pairwise
from typing import Any

from shapely import union_all
from shapely.geometry import LineString, box

Row = dict[str, Any]
_EPS = 1e-8
_WALL_CAPTURE_M = 0.55  # Existing preliminary alignment limit.


def _interval(row: Row, axis: str) -> tuple[float, float, float]:
    along, across = ("x", "y") if axis == "X" else ("y", "x")
    a, b = (float(row[f"{end}_{along}_m"]) for end in ("start", "end"))
    return min(a, b), max(a, b), float(row[f"start_{across}_m"])


def _projected_intervals(
    beams: list[Row], axis: str, lo: float, hi: float, station: float,
    *, capture_m: float,
) -> Iterator[tuple[float, float, list[Row]]]:
    """Split at beam ends and retain the coordinates of gaps and tied supports."""
    cuts = {lo, hi}
    spans = []
    for beam in beams:
        if beam["axis"] != axis:
            continue
        a, b, line = _interval(beam, axis)
        a, b = max(a, lo), min(b, hi)
        offset = abs(station - line)
        if b - a > _EPS and offset < capture_m - _EPS:
            spans.append((beam, a, b, offset))
            cuts.update((a, b))
    for a, b in pairwise(sorted(cuts)):
        mid = (a + b) / 2
        active = [(beam, d) for beam, start, end, d in spans if start <= mid <= end]
        if not active:
            yield a, b, []
            continue
        nearest = min(d for _, d in active)
        tied = [beam for beam, d in active if abs(d - nearest) <= _EPS]
        yield a, b, tied


def projected_spans(
    beams: list[Row], axis: str, lo: float, hi: float, station: float,
    *, capture_m: float = math.inf,
) -> tuple[list[tuple[Row, float]], float]:
    """Allocate each projected length once, dividing ties equally."""
    shares: list[tuple[Row, float]] = []
    missing = 0.0
    for a, b, tied in _projected_intervals(beams, axis, lo, hi, station, capture_m=capture_m):
        if not tied:
            missing += b - a
            continue
        shares.extend((beam, (b - a) / len(tied)) for beam in tied)
    return shares, missing


def edge_shares(
    beams: list[Row], axis: str, lo: float, hi: float, station: float, share: float,
) -> tuple[list[tuple[Row, float]], float]:
    """Keep the assigned panel load conserved and disclose incomplete support."""
    if not share:
        return [], 0.0
    lengths, gap = projected_spans(beams, axis, lo, hi, station)
    supported = math.fsum(length for _, length in lengths)
    if supported <= _EPS:
        raise ValueError(f"NEEDS_ENGINEER_INPUT: no projected {axis} beam span for suspended slab.")
    return [(beam, share * length / supported) for beam, length in lengths], gap


def transfer_wall_strips(
    walls: list[Row], beams: list[Row], gamma: float, *, panel_ids: set[str],
) -> Row:
    """Count coincident room boundaries once, including partial overlaps.

    Use the larger gross section on conflicting faces and record the conflict.
    Never imply a transfer to a perpendicular beam at a crossing. Unassigned
    strips retain their weight as a preliminary allowance shared once among
    their own panel IDs. This is a gravity estimate, not a verified slab path.
    If no panel is available, disclose the unresolved weight separately.
    """
    groups: dict[tuple[str, float], list[tuple[float, float, float, str]]] = defaultdict(list)
    raw = applied = unresolved = 0.0
    panel_loads: dict[str, float] = defaultdict(float)
    if not math.isfinite(gamma) or gamma <= 0:
        raise ValueError("Invalid masonry unit weight")
    sections: dict[str, Row] = {}
    strips: list[Row] = []
    assumed: set[str] = set()
    conflicts: set[str] = set()
    pending: set[str] = set()
    for wall in walls:
        dx = float(wall["end_x_m"]) - float(wall["start_x_m"])
        dy = float(wall["end_y_m"]) - float(wall["start_y_m"])
        length = math.hypot(dx, dy)
        thickness, height = float(wall.get("thickness_m", 0.10)), float(wall.get("height_m", 2.80))
        wid = str(wall["id"])
        if not wall["id"] or wid in sections:
            raise ValueError("Wall transfer requires distinct source IDs per floor")
        if not all(math.isfinite(v) for v in (length, thickness, height)):
            raise ValueError(f"Non-finite wall geometry for {wid}")
        missing = [key for key in ("thickness_m", "height_m") if key not in wall]
        if missing:
            assumed.add(wid)
        sections[wid] = {
            "room_id": str(wall["room_id"]) if wall.get("room_id") is not None else None,
            "thickness_m": thickness, "height_m": height, "assumed_fields": missing,
        }
        if length <= 1e-4 or thickness <= 0 or height <= 0:
            sections[wid]["reason"] = "invalid_section_or_length"
            pending.add(wid)
            continue
        weight = thickness * height * gamma
        raw += length * weight
        if min(abs(dx), abs(dy)) > _EPS:
            sections[wid].update(reason="non_axial_wall", unassigned_kn=length * weight)
            pending.add(wid)
            unresolved += length * weight
            continue
        axis = "X" if abs(dx) > abs(dy) else "Y"
        lo, hi, station = _interval(wall, axis)
        groups[axis, round(station, 8)].append((lo, hi, weight, wid))

    for (axis, station), faces in sorted(groups.items()):
        cuts = sorted({p for lo, hi, _, _ in faces for p in (lo, hi)})
        for lo, hi in pairwise(cuts):
            active = [(w, key) for a, b, w, key in faces if a <= lo and hi <= b]
            if not active:
                continue
            keys = {key for _, key in active}
            dimensions = {(sections[k]["thickness_m"], sections[k]["height_m"]) for k in keys}
            if len(dimensions) > 1:
                conflicts.update(keys)
            line_load = max(w for w, _ in active)
            for start, end, tied in _projected_intervals(
                beams, axis, lo, hi, station, capture_m=_WALL_CAPTURE_M,
            ):
                load = (end - start) * line_load
                record: Row = {
                    "wall_ids": sorted(keys), "axis": axis, "station_m": station,
                    "start_m": start, "end_m": end, "line_load_kn_m": line_load,
                    "load_kn": load, "section_conflict": len(dimensions) > 1,
                }
                strips.append(record)
                if tied:
                    share = load / len(tied)
                    record.update(path="beam_projection", beam_ids=sorted(str(b["id"]) for b in tied),
                                  per_beam_kn=share)
                    for beam in tied:
                        beam["wall_dead_kn"] += share
                        beam["wall_ids"] = sorted(set(beam["wall_ids"]) | keys)
                    applied += load
                    continue
                pending.update(keys)
                candidates = sorted({sections[k]["room_id"] for k in keys} & panel_ids)
                if candidates:
                    share = load / len(candidates)
                    record.update(path="panel_allowance", room_ids=candidates, per_room_kn=share)
                    for room_id in candidates:
                        panel_loads[room_id] += share
                else:
                    record["path"] = "unassigned"
                    unresolved += load
    indirect = math.fsum(panel_loads.values())
    review_ids = sorted(pending | conflicts | assumed)
    return {
        "status": "NEEDS_EVIDENCE" if review_ids else "PRELIMINARY",
        "review_wall_ids": review_ids,
        "sections_by_wall_id": sections,
        "masonry_unit_weight_kn_m3": gamma,
        "capture_m": _WALL_CAPTURE_M,
        "strips": strips,
        "gross_face_kn": round(raw, 8),
        "coincident_removed_kn": round(max(0.0, raw - applied - indirect - unresolved), 8),
        "applied_kn": round(applied, 8),
        "preliminary_panel_allowance_kn": indirect,
        "pending_support_by_room_kn": dict(sorted(panel_loads.items())),
        "unassigned_kn": round(unresolved, 8),
        "unconfirmed_wall_ids": sorted(pending),
        "section_conflict_ids": sorted(conflicts),
    }


def shared_wall_review(geometry: Row, walls_by_floor: dict[str, Row]) -> list[Row]:
    """Quantify conflicting wall faces without changing the gravity allowance.

    Each strip is already split at coincident face ends and beam spans. Clip
    both faces' openings in station/elevation space and count their union once.
    The higher face is only a sensitivity bound, never a new wall declaration.
    """
    from app.services.calculators.floor_plate_source import read_floor_plate_region_mm

    if not any(r["section_conflict_ids"] for r in walls_by_floor.values()):
        return []
    walls = {str(w["id"]): w for w in geometry.get("walls", [])}
    floors = {int(f["floor_number"]): f for f in geometry["floors"]}
    heads = {str(h["wall_id"]): h for h in
             (geometry.get("wall_head_assemblies") or {}).get("assemblies", [])}
    results: list[Row] = []
    for number, review in sorted(walls_by_floor.items()):
        conflicts = [s for s in review["strips"] if s["section_conflict"]]
        if not conflicts:
            continue
        lower = floors[int(number)]
        upper = floors.get(int(number) + 1)
        plate = upper.get("floor_plate_source") if upper else None
        region = read_floor_plate_region_mm(
            plate, floor_id=upper["id"], floor_number=upper["floor_number"],
        ) if upper and plate else None
        for strip in conflicts:
            ids = strip["wall_ids"]
            faces = [walls[key] for key in ids]
            if any(w["floor_id"] != lower["id"] for w in faces):
                raise ValueError("Wall section references a different floor")
            axis = strip["axis"].lower()
            lo, hi, station = strip["start_m"], strip["end_m"], strip["station_m"]
            heights = [float(w["height_m"]) for w in faces]
            low, high = min(heights), max(heights)
            thicknesses = {float(w["thickness_m"]) for w in faces}
            row: Row = {
                "status": "NEEDS_EVIDENCE", "floor_id": lower["id"], "wall_ids": ids,
                "axis": strip["axis"], "start_m": lo, "end_m": hi, "station_m": station,
                "room_ids": sorted({w["room_id"] for w in faces}),
                "height_range_m": [low, high], "height_difference_mm": round((high - low) * 1000, 6),
                "support_basis": strip["path"], "beam_ids": strip.get("beam_ids", []),
                "panel_room_ids": strip.get("room_ids", []), "gross_allowance_kn": strip["load_kn"],
                "head_assembly_wall_ids": sorted(set(ids) & heads.keys()),
                "gravity_adjustment_kn": 0.0,
            }
            results.append(row)
            if len(thicknesses) != 1 or any(w.get("is_structural") is not False for w in faces):
                row["reason"] = "verify_bearing_or_thickness"
                continue
            width, = thicknesses
            cuts = []
            opening_ids = []
            for op in geometry.get("openings", []):
                key = str(op["wall_segment_id"])
                if key not in ids:
                    continue
                host = walls[key]
                origin = float(host[f"start_{axis}_m"])
                extent = float(host[f"end_{axis}_m"]) - origin
                pos, size = float(op["position_along_wall_m"]), float(op["width_m"])
                sill, height = float(op["sill_height_m"]), float(op["height_m"])
                if (not all(math.isfinite(n) for n in (pos, size, sill, height))
                        or min(size, height) <= 0 or min(pos, sill) < 0
                        or pos + size > abs(extent) + _EPS or sill + height > host["height_m"] + _EPS):
                    raise ValueError(f"Invalid opening for shared wall: {op['id']}")
                start = origin + math.copysign(pos, extent)
                a, b = sorted((start, start + math.copysign(size, extent)))
                if min(b, hi) - max(a, lo) > _EPS:
                    cuts.append(box(max(a, lo), sill, min(b, hi), sill + height))
                    opening_ids.append(op["id"])
            void = union_all(cuts)
            common = box(lo, 0, hi, low).difference(void).area
            band = box(lo, low, hi, high).difference(void).area if high > low else 0.0
            row.update(opening_ids=sorted(opening_ids), opening_union_m2=round(void.area, 8),
                       common_net_face_m2=round(common, 8), disputed_net_face_m2=round(band, 8),
                       disputed_volume_m3=round(band * width, 8),
                       disputed_weight_kn=round(band * width * review["masonry_unit_weight_kn_m3"], 8))
            if region is None or upper is None or not plate:
                row["reason"] = "missing_upper_plate"
                continue
            half = width / 2
            bounds = ((lo, station - half, hi, station + half) if axis == "x"
                      else (station - half, lo, station + half, hi))
            footprint = box(*(v * 1000 for v in bounds))
            gap = footprint.difference(region).area / 1e6
            underside = upper["level_z_m"] - upper["slab_thickness_m"] - lower["level_z_m"]
            row.update(upper_floor_id=upper["id"], slab_profile_sha256=plate["profile_sha256"],
                       uncovered_footprint_m2=round(gap, 8),
                       soffit_above_floor_m=round(underside, 8),
                       head_gap_range_mm=[round(1000 * (underside - h), 6) for h in (high, low)],
                       reason="verify_head_detail" if gap <= _EPS else "partial_soffit_coverage")
    return results


def transfer_legacy_walls(walls: list[Row], beams: list[Row], gamma: float) -> None:
    """Retain the existing centroid capture for non-pilot Civil V2 inputs."""
    for wall in walls:
        line = LineString([
            (float(wall[f"{end}_x_m"]), float(wall[f"{end}_y_m"])) for end in ("start", "end")
        ])
        thickness = float(wall.get("thickness_m", 0.10))
        height = float(wall.get("height_m", 2.80))
        if line.length <= 1e-4 or thickness <= 0 or height <= 0:
            continue
        center = line.centroid
        best = None
        distance = _WALL_CAPTURE_M
        for beam in beams:
            segment = LineString([
                (beam[f"{end}_x_m"], beam[f"{end}_y_m"]) for end in ("start", "end")
            ])
            offset = center.distance(segment)
            if offset < distance:
                distance, best = offset, beam
        if best is not None:
            best["wall_dead_kn"] += line.length * thickness * height * gamma
            best["wall_ids"].append(str(wall["id"]))


def legacy_edge_beam(
    members: list[Row], axis: str, lo: float, hi: float, station: float, *, has_polygon: bool,
) -> Row:
    """Preserve Civil V2's nearest-member rule and fallback for legacy layouts."""
    candidates = []
    for beam in members:
        a, b, _ = _interval(beam, axis)
        if not has_polygon or min(b, hi) - max(a, lo) > 0.1:
            candidates.append(beam)
    return min(candidates or members, key=lambda b: abs(_interval(b, axis)[2] - station))
