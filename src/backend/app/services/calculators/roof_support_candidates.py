"""Screen trial seat positions; no beam, load path or capacity approval."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from shapely import get_parts
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import substring

from app.services.calculators.floor_plate_source import validate_floor_plate_sources


@dataclass(frozen=True)
class TransferSeatDatum:
    column_ids: tuple[str, str]
    point_m: tuple[float, float]
    slab_soffit_m: float
    column_head_levels_m: tuple[float, float]
    span_axis_covered: bool

    @property
    def head_to_soffit_m(self) -> tuple[float, float]:
        first, second = self.column_head_levels_m
        return self.slab_soffit_m - first, self.slab_soffit_m - second

    def flush_section_end_clearances_m(self, *, depth_m: float) -> tuple[float, float]:
        """Signed gaps for a trial section below the slab; negative means overlap."""
        if isinstance(depth_m, bool) or not math.isfinite(depth_m) or depth_m <= 0:
            raise ValueError("Trial section depth must be positive and finite")
        first, second = self.head_to_soffit_m
        return first - depth_m, second - depth_m


def transfer_seat_candidates(
    net_floor: Polygon | MultiPolygon, span_axis: LineString, *, width_m: float, depth_m: float,
    openings: tuple[Polygon, ...] = (),
) -> list[tuple[float, float]]:
    """Try the midpoint of each covered run; not an exhaustive placement search."""
    if not all(math.isfinite(size) and size > 0 for size in (width_m, depth_m)):
        raise ValueError("Trial seat dimensions must be positive and finite")
    if len(span_axis.coords) != 2 or not math.isfinite(span_axis.length) or span_axis.length <= 0:
        raise ValueError("Trial transfer axis must be a finite straight span")
    candidates: list[tuple[float, float]] = []
    for segment in get_parts(net_floor.intersection(span_axis)):
        if not isinstance(segment, LineString) or segment.length <= 0:
            continue
        centre = segment.interpolate(0.5, normalized=True)
        x, y = centre.x, centre.y
        footprint = box(x-width_m/2, y-depth_m/2, x+width_m/2, y+depth_m/2)
        if net_floor.covers(footprint) and all(not footprint.intersects(opening) for opening in openings):
            candidates.append((x, y))
    return sorted(candidates)


def _storey_openings(
    snapshot: Mapping[str, Any], floor_id: str, *, local_levels_m: tuple[float, float] | None = None,
) -> tuple[Polygon, ...]:
    walls = {row["id"]: row for row in snapshot["walls"] if row["floor_id"] == floor_id}
    cutouts = []
    for opening in snapshot["openings"]:
        if opening["floor_id"] != floor_id:
            continue
        if local_levels_m is not None:
            sill, height = opening["sill_height_m"], opening["height_m"]
            if not all(math.isfinite(value) for value in (sill, height)) or height <= 0:
                raise ValueError("Trial seat screening requires finite source aperture elevations")
            if sill >= local_levels_m[1] or sill + height <= local_levels_m[0]:
                continue
        wall = walls.get(opening["wall_segment_id"])
        if wall is None:
            raise ValueError("Trial seat screening requires an owning opening wall")
        axis = LineString([(wall["start_x_m"], wall["start_y_m"]), (wall["end_x_m"], wall["end_y_m"])])
        start, width, thickness = opening["position_along_wall_m"], opening["width_m"], wall["thickness_m"]
        if (not all(math.isfinite(value) for value in (start, width, thickness, axis.length))
                or start < 0 or min(width, thickness) <= 0 or start + width > axis.length + 1e-8):
            raise ValueError("Trial seat screening requires a valid source aperture")
        cutouts.append(substring(axis, start, start + width).buffer(thickness / 2, cap_style=2))
    return tuple(cutouts)


def screen_storey_transfer_seats(
    snapshot: Mapping[str, Any], upper_floor_id: str, *, width_m: float, depth_m: float,
) -> dict[tuple[str, str], list[tuple[float, float]]]:
    """Screen straight spans between preceding-storey columns, without proposing members."""
    _, seats = _screen_storey_transfer_seats(snapshot, upper_floor_id, width_m=width_m, depth_m=depth_m)
    return seats


def _screen_storey_transfer_seats(
    snapshot: Mapping[str, Any], upper_floor_id: str, *, width_m: float, depth_m: float,
) -> tuple[Polygon | MultiPolygon, dict[tuple[str, str], list[tuple[float, float]]]]:
    regions: dict[str, Polygon | MultiPolygon] = {}
    validate_floor_plate_sources(snapshot, net_regions=regions)
    if upper_floor_id not in regions:
        raise ValueError("A verified net floor region is required")
    upper, = [floor for floor in snapshot["floors"] if floor["id"] == upper_floor_id]
    lower = [floor for floor in snapshot["floors"]
             if floor["floor_number"] == upper["floor_number"] - 1]
    if len(lower) != 1 or lower[0]["level_z_m"] >= upper["level_z_m"]:
        raise ValueError("Exactly one preceding storey at a lower elevation is required")
    columns = sorted((column for column in snapshot["ancillary_geometry"]["columns"]
                      if column["floor_id"] == lower[0]["id"]), key=lambda column: column["id"])
    ids = [column["id"] for column in columns]
    if not all(isinstance(identity, str) and identity for identity in ids) or len(ids) != len(set(ids)):
        raise ValueError("Unique source column IDs are required")
    result = {}
    openings = _storey_openings(snapshot, upper_floor_id)
    for first, second in combinations(columns, 2):
        axis = LineString([(row["x_m"], row["y_m"]) for row in (first, second)])
        points = transfer_seat_candidates(
            regions[upper_floor_id], axis, width_m=width_m, depth_m=depth_m, openings=openings,
        )
        if points:
            result[(first["id"], second["id"])] = points
    return regions[upper_floor_id], result


def transfer_seat_datums(
    snapshot: Mapping[str, Any], upper_floor_id: str, *, width_m: float, depth_m: float,
) -> list[TransferSeatDatum]:
    """Attach vertical source datums to screened points without assuming bearing contact."""
    region, seats = _screen_storey_transfer_seats(snapshot, upper_floor_id, width_m=width_m, depth_m=depth_m)
    floors = {floor["id"]: floor for floor in snapshot["floors"]}
    upper = floors[upper_floor_id]

    def number(value: object, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"Finite source {field} is required")
        return float(value)

    soffit = number(upper["z_top_m"], "slab top") - number(upper["slab_thickness_m"], "slab thickness")
    columns = {}
    for column in snapshot["ancillary_geometry"]["columns"]:
        identity = column["id"]
        if identity in columns:
            raise ValueError("Duplicate source column ID")
        columns[identity] = column

    def head(identity: str) -> float:
        column = columns[identity]
        height = number(column["height_m"], "column height")
        if height <= 0:
            raise ValueError("Source column height must be positive")
        return number(floors[column["floor_id"]]["level_z_m"], "column floor level") + height

    result: list[TransferSeatDatum] = []
    for pair, points in seats.items():
        axis = LineString([(columns[key]["x_m"], columns[key]["y_m"]) for key in pair])
        span_covered = region.covers(axis)
        head_levels = (head(pair[0]), head(pair[1]))
        result.extend(TransferSeatDatum(pair, point, soffit, head_levels, span_covered) for point in points)
    return result


def validate_declared_roof_transfer(snapshot: Mapping[str, Any], column: Mapping[str, Any]) -> dict[str, Any]:
    """Screen geometry of a declared flush transfer beam against frozen source."""
    declaration = column["properties"]["roof_transfer_support"]
    fields = {"lower_column_ids", "width_m", "depth_m", "basis_ref"}
    if not isinstance(declaration, dict) or not fields <= declaration.keys() <= fields | {"load_path"}:
        raise ValueError("Expected declared roof transfer geometry and source reference")
    basis = declaration["basis_ref"]
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError("Expected roof transfer source reference")

    def positive(value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError("Roof transfer dimensions must be positive and finite")
        return float(value)

    width, depth = positive(declaration["width_m"]), positive(declaration["depth_m"])
    load_path = declaration.get("load_path")
    if "load_path" in declaration:
        load_fields = {"model", "basis_ref", "beam_unit_weight_kn_m3", "column_unit_weight_kn_m3"}
        if (not isinstance(load_path, dict) or set(load_path) != load_fields
                or load_path["model"] != "pin_roller_with_torsion_at_first_support"
                or not isinstance(load_path["basis_ref"], str) or not load_path["basis_ref"].strip()):
            raise ValueError("Expected explicit transfer restraint and weight basis")
        positive(load_path["beam_unit_weight_kn_m3"])
        positive(load_path["column_unit_weight_kn_m3"])
    identities = declaration["lower_column_ids"]
    if (not isinstance(identities, list) or len(identities) != 2
            or not all(isinstance(key, str) and key for key in identities) or identities[0] == identities[1]):
        raise ValueError("Two distinct preceding-storey column IDs are required")
    upper_id = column["floor_id"]
    upper, = [row for row in snapshot["floors"] if row["id"] == upper_id]
    lower, = [row for row in snapshot["floors"] if row["floor_number"] == upper["floor_number"] - 1]
    slab_top = upper["z_top_m"]
    floor_level = upper["level_z_m"]
    if (any(isinstance(level, bool) or not isinstance(level, (int, float)) or not math.isfinite(level)
            for level in (slab_top, floor_level))
            or not math.isclose(slab_top, floor_level, rel_tol=0, abs_tol=1e-6)):
        raise ValueError("Upper slab top must coincide with the upper column base datum")
    slab_thickness = positive(upper["slab_thickness_m"])
    if not math.isfinite(lower["level_z_m"]) or lower["level_z_m"] >= upper["level_z_m"]:
        raise ValueError("Roof transfer needs a preceding storey at a lower elevation")
    ends = []
    for identity in identities:
        matches = [row for row in snapshot["ancillary_geometry"]["columns"] if row["id"] == identity]
        if len(matches) != 1 or matches[0]["floor_id"] != lower["id"]:
            raise ValueError("Each roof transfer anchor must identify one preceding-storey column")
        ends.append(matches[0])
    axis = LineString([(row["x_m"], row["y_m"]) for row in ends])
    if not math.isfinite(axis.length) or axis.length <= 0:
        raise ValueError("Roof transfer span needs distinct finite endpoints")
    regions: dict[str, Polygon | MultiPolygon] = {}
    validate_floor_plate_sources(snapshot, net_regions=regions)
    beam = axis.buffer(width / 2, cap_style=2)
    if upper_id not in regions or not regions[upper_id].covers(beam):
        raise ValueError("Roof transfer width and full span must fit the verified upper net floor")
    if any(beam.intersects(opening) for opening in _storey_openings(snapshot, upper_id)):
        raise ValueError("Roof transfer crosses an upper-floor aperture")
    def footprint(source: Mapping[str, Any]) -> Polygon:
        x, y = source["x_m"], source["y_m"]
        half_width = positive(source["section_width_m"]) / 2
        half_depth = positive(source["section_depth_m"]) / 2
        return box(x-half_width, y-half_depth, x+half_width, y+half_depth)

    if not beam.covers(footprint(column)):
        raise ValueError("Upper column footprint does not fit on the declared transfer beam")
    contacts = [beam.intersection(footprint(row)).area for row in ends]
    if any(not math.isfinite(area) or area <= 0 for area in contacts):
        raise ValueError("Roof transfer requires a measurable bearing contact at both lower columns")
    underside = slab_top - slab_thickness - depth
    lower_band = (underside - lower["level_z_m"], underside + depth - lower["level_z_m"])
    if any(beam.intersects(opening) for opening in _storey_openings(
        snapshot, lower["id"], local_levels_m=lower_band,
    )):
        raise ValueError("Roof transfer crosses a preceding-storey aperture at the beam elevation")
    if any(not math.isclose(lower["level_z_m"] + positive(row["height_m"]), underside,
                            rel_tol=0, abs_tol=1e-6) for row in ends):
        raise ValueError("Declared transfer underside does not contact both source column heads")
    return {
        "upper_column_id": column["id"],
        "upper_floor_id": upper_id,
        "floor_profile_sha256": upper["floor_plate_source"]["profile_sha256"],
        "lower_column_ids": identities[:],
        "lower_column_heads_m": [
            [row["x_m"], row["y_m"], lower["level_z_m"] + positive(row["height_m"])] for row in ends
        ],
        "width_m": width,
        "depth_m": depth,
        "beam_underside_m": underside,
        "lower_contact_areas_m2": contacts,
        "basis_ref": basis,
        **({"load_path": dict(load_path)} if load_path is not None else {}),
        "source_status": "derived_preliminary",
    }

def transfer_column_demands(
    transfer: dict[str, Any], upper_column: dict[str, Any], frame_report: dict[str, Any],
    combinations: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Split a column's load under its declared pin/roller and torsion restraint model."""
    import numpy as np

    recipe = transfer["load_path"]
    anchor_a, anchor_b = (np.asarray(point, dtype=float) for point in transfer["lower_column_heads_m"])
    span_vector = anchor_b - anchor_a
    length = float(np.linalg.norm(span_vector))
    direction = span_vector / length
    bearing, = [identity for identity, node in frame_report["bearing_nodes"].items()
                if node["column_id"] == transfer["upper_column_id"]]
    contact = frame_report["bearing_contact_demands"][bearing]
    head = np.asarray(contact["contact_mm"], dtype=float) / 1000
    height = upper_column["height_m"]
    column_centre = np.array([upper_column["x_m"], upper_column["y_m"], head[2] - height / 2])
    beam_centre = (anchor_a + anchor_b) / 2 + np.array([0., 0., transfer["depth_m"] / 2])
    beam_weight = length * transfer["width_m"] * transfer["depth_m"] * recipe["beam_unit_weight_kn_m3"]
    column_weight = (height * upper_column["section_width_m"] * upper_column["section_depth_m"]
                     * recipe["column_unit_weight_kn_m3"])

    results = {}
    for name, demand in contact["combinations"].items():
        factor = combinations[name].get("SELF_WEIGHT", 0.)
        beam_force = np.array([0., 0., -beam_weight * factor])
        column_force = np.array([0., 0., -column_weight * factor])
        roof_force = np.asarray(demand["force_kn"], dtype=float)
        force = roof_force + beam_force + column_force
        moment = (np.asarray(demand["moment_knm"], dtype=float) + np.cross(head - anchor_a, roof_force)
                  + np.cross(beam_centre - anchor_a, beam_force)
                  + np.cross(column_centre - anchor_a, column_force))
        force_b = -np.cross(direction, moment) / length
        force_a = force - force_b
        torque_a = direction * float(np.dot(direction, moment))
        residual_force = force - force_a - force_b
        residual_moment = moment - np.cross(span_vector, force_b) - torque_a
        if (not np.all(np.isfinite(force)) or not np.all(np.isfinite(moment))
                or not np.allclose(residual_force, 0., atol=1e-8)
                or not np.allclose(residual_moment, 0., atol=1e-8)):
            raise ValueError("Transfer demand has nonfinite values or does not conserve equilibrium")
        results[name] = {
            "applied_force_kn": force.tolist(),
            "applied_moment_about_first_knm": moment.tolist(),
            "residual_force_kn": residual_force.tolist(),
            "residual_moment_knm": residual_moment.tolist(),
            "lower_column_demands": {
                transfer["lower_column_ids"][0]: {
                    "force_kn": force_a.tolist(), "moment_knm": torque_a.tolist(),
                    "uplift_requires_restraint": bool(force_a[2] > 1e-8),
                },
                transfer["lower_column_ids"][1]: {
                    "force_kn": force_b.tolist(), "moment_knm": [0., 0., 0.],
                    "uplift_requires_restraint": bool(force_b[2] > 1e-8),
                },
            },
        }
    return {
        "upper_column_id": transfer["upper_column_id"], "bearing_id": bearing,
        "basis_ref": recipe["basis_ref"], "model": recipe["model"],
        "frame_source_sha256": frame_report["source_sha256"],
        "lower_column_ids": transfer["lower_column_ids"],
        "span_m": length, "beam_self_weight_kn": beam_weight, "upper_column_self_weight_kn": column_weight,
        "load_scope": "roof_contact_and_declared_transfer_beam_and_upper_column_self_weight",
        "combinations": results, "capacity_approval": False,
    }
