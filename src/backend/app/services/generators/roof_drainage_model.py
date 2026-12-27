"""Source-bound roof drainage plan and supplied outlet capacity checks.

No outlets, pipe sizes, flow paths, rainfall or capacities are synthesized.
The optional contract lives in the existing immutable roof properties JSON.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from collections.abc import Callable, Iterable
import hashlib
import json
import math
import re
from typing import Any, NoReturn

from shapely import union_all
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.sanitary import rainwater_flow
from app.services.generators.geometry_loader import validate_frozen_roof_geometry


SCHEMA = "scaffold.roof_drainage_layout/1"
SPLIT_CATCHMENT_SCHEMA = "scaffold.roof_drainage_layout/2"
PLAN_SCOPE = "plan_geometry_not_hydraulic_approval"
HYDRAULICS_SCHEMA = "scaffold.roof_drainage_hydraulics/1"
OUTLET_CAPACITY_MARKER = "ROOF_OUTLET_CAPACITY"
HYDRAULICS_SOURCE_PATH = "properties.drainage_hydraulics"
GEOMETRY_EPSILON_MM = 1e-6
MAXIMUM_GUTTER_OFFSET_MM = 200.0
_PARTITION_AREA_TOLERANCE_MM2 = 1e-3
SOURCE_STATUSES = frozenset({
    "explicit_design_input", "derived_preliminary", "preliminary", "verified", "engineer_verified",
})
Point2 = tuple[float, float]


@dataclass(frozen=True)
class RoofGutter:
    id: str
    points_mm: tuple[Point2, ...]
    eave_offset_mm: float = 0.0


@dataclass(frozen=True)
class RoofOutlet:
    id: str
    gutter_id: str
    position_mm: Point2
    diameter_mm: float


@dataclass(frozen=True)
class RoofFlowPath:
    id: str
    roof_face_id: str
    gutter_id: str
    outlet_id: str
    points_mm: tuple[Point2, ...]
    catchment_area_m2: float


@dataclass(frozen=True)
class RoofDrainageLayout:
    roof_plane_id: str
    roof_geometry_sha256: str
    source_status: str
    source_path: str
    layout_sha256: str
    gutters: tuple[RoofGutter, ...]
    outlets: tuple[RoofOutlet, ...]
    flow_paths: tuple[RoofFlowPath, ...]


@dataclass(frozen=True)
class RoofOutletCapacityCheck:
    outlet_id: str
    catchment_area_m2: float
    design_flow_lpm: float
    capacity_lpm: float
    capacity_ref: str

    @property
    def meets_design_flow(self) -> bool:
        return self.capacity_lpm >= self.design_flow_lpm


@dataclass(frozen=True)
class RoofRatedConveyance:
    id: str
    design_flow_lpm: float
    capacity_lpm: float
    capacity_ref: str
    receiver_ref: str | None = None

    @property
    def meets_design_flow(self) -> bool:
        return self.capacity_lpm >= self.design_flow_lpm


@dataclass(frozen=True)
class RoofReceiverDemand:
    receiver_ref: str
    terminal_run_ids: tuple[str, ...]
    design_flow_lpm: float
    capacity_lpm: float | None = None
    capacity_ref: str | None = None

    @property
    def meets_design_flow(self) -> bool | None:
        return None if self.capacity_lpm is None else self.capacity_lpm >= self.design_flow_lpm


@dataclass(frozen=True)
class RoofGutterGrade:
    gutter_id: str
    outlet_id: str
    slope: float
    minimum_slope: float
    basis_ref: str
    high_z_mm: float
    outlet_z_mm: float
    plan_length_mm: float


@dataclass(frozen=True)
class RoofVerticalDrop:
    outlet_id: str
    run_id: str
    position_mm: Point2
    top_z_mm: float
    bottom_z_mm: float
    basis_ref: str


@dataclass(frozen=True)
class RoofRunSlopeCheck:
    run_id: str
    minimum_slope: float
    lowest_segment_slope: float | None
    basis_ref: str


@dataclass(frozen=True)
class RoofGutterFixings:
    gutter_id: str
    fascia_id: str
    fascia_checksum: str
    bracket_ref: str
    basis_ref: str
    stations_mm: tuple[float, ...]
    maximum_spacing_mm: float
    maximum_end_mm: float
    observed_spacing_mm: float
    observed_end_mm: float


@dataclass(frozen=True)
class RoofOverflowCheck:
    gutter_id: str
    receiver_id: str
    receiver_basis_ref: str
    rating_ref: str
    points_mm: tuple[tuple[float, float, float], ...]
    available_head_mm: float
    required_head_mm: float
    capacity_lpm: float
    design_flow_lpm: float

    @property
    def meets_design_flow(self) -> bool:
        return self.capacity_lpm >= self.design_flow_lpm


@dataclass(frozen=True)
class RoofConveyanceChecks:
    gutters: tuple[RoofRatedConveyance, ...]
    runs: tuple[RoofRatedConveyance, ...]
    receivers: tuple[RoofReceiverDemand, ...] = ()
    gutter_grades: tuple[RoofGutterGrade, ...] = ()
    vertical_drops: tuple[RoofVerticalDrop, ...] = ()
    run_paths_mm: tuple[tuple[str, tuple[tuple[float, float, float], ...]], ...] = ()
    run_slope_checks: tuple[RoofRunSlopeCheck, ...] = ()
    gutter_fixings: tuple[RoofGutterFixings, ...] = ()
    overflow_checks: tuple[RoofOverflowCheck, ...] = ()


@dataclass(frozen=True)
class RoofDrainageHydraulics:
    roof_plane_id: str
    roof_geometry_sha256: str
    layout_sha256: str
    rainfall_intensity_mm_h: float
    runoff_coeff: float
    basis_ref: str
    outlets: tuple[RoofOutletCapacityCheck, ...]
    conveyance: RoofConveyanceChecks | None = None


def roof_hydraulic_evidence(report: RoofDrainageHydraulics) -> dict[str, Any]:
    """Report completeness and capacity of the connected route from verified inputs."""
    missing: dict[str, list[str]] = {}
    shortfalls = {"outlets": [row.outlet_id for row in report.outlets if not row.meets_design_flow]}
    network = report.conveyance
    if network is None:
        missing["conveyance"] = [report.roof_plane_id]
    else:
        checks = {
            "gutter_grades": (
                {row.id for row in network.gutters}, {row.gutter_id for row in network.gutter_grades},
            ),
            "vertical_drops": (
                {row.outlet_id for row in report.outlets}, {row.outlet_id for row in network.vertical_drops},
            ),
            "receiver_ratings": (
                {row.receiver_ref for row in network.receivers},
                {row.receiver_ref for row in network.receivers if row.capacity_lpm is not None},
            ),
            "run_paths": ({row.id for row in network.runs}, {identity for identity, _ in network.run_paths_mm}),
            "run_slopes": (
                {identity for identity, points in network.run_paths_mm
                 if any(a[:2] != b[:2] for a, b in zip(points, points[1:]))},
                {row.run_id for row in network.run_slope_checks if row.lowest_segment_slope is not None},
            ),
        }
        missing = {key: sorted(expected - observed) for key, (expected, observed) in checks.items()
                   if expected - observed}
        shortfalls.update(
            gutters=[row.id for row in network.gutters if not row.meets_design_flow],
            runs=[row.id for row in network.runs if not row.meets_design_flow],
            receivers=[row.receiver_ref for row in network.receivers if row.meets_design_flow is False],
            overflow=[row.gutter_id for row in network.overflow_checks if not row.meets_design_flow],
        )
    shortfalls = {key: sorted(identities) for key, identities in shortfalls.items() if identities}
    return {
        "scope": "declared_connected_hydraulics",
        "missing": missing,
        "shortfalls": shortfalls,
        "passes": not missing and not shortfalls,
        **({"receiver_schedule": [
            {**asdict(item), "terminal_run_ids": list(item.terminal_run_ids),
             "required_lpm": math.ceil(item.design_flow_lpm * 1000) / 1000,
             "status": "UNRATED" if item.capacity_lpm is None else "OK" if item.meets_design_flow else "SHORTFALL"}
            for item in network.receivers
        ]} if network is not None and network.receivers else {}),
        **({"fascia_fixings": [asdict(item) for item in network.gutter_fixings]}
           if network is not None and network.gutter_fixings else {}),
        **({"overflow": [{**asdict(item), "passes": item.meets_design_flow} for item in network.overflow_checks]}
           if network is not None and network.overflow_checks else {}),
    }


def roof_structure_preliminary_complete(frame_report: dict[str, Any] | None) -> bool:
    """Return True only when legacy fitted joints OR verified Level 2 50/50+SLS pass."""
    if not isinstance(frame_report, dict):
        return False
    if "multiport_reanalysis" not in frame_report:
        return frame_report.get("fitted_joints", {}).get("preliminary_source_complete") is True
    # Strict Level 2 preliminary closure: require verified 50/50 engineering_design,
    # non-synthetic passed load basis, zero physical shortfalls, verified Level 2
    # assembly evidence (including 42-joint FEM convergence), and passed SLS.
    if (
        frame_report.get("capacity_approval") is not False
        or frame_report.get("whole_roof_approval") is not False
    ):
        return False
    physical = frame_report.get("multiport_reanalysis")
    if not isinstance(physical, dict) or any(physical.get("shortfalls", {}).values()):
        return False
    q = frame_report.get("multiport_qualification")
    if not isinstance(q, dict):
        return False
    from app.services.calculators.roof_level2_assembly_evidence import RESULT_SCHEMA
    from app.services.calculators.roof_multiport_qualification import current_design_qualification
    from app.services.calculators.roof_multiport_reanalysis import digest

    try:
        design = current_design_qualification(q)
    except ValueError:
        return False
    if (
        design is None
        or design.get("all_items_pass") is not True
        or design.get("load_basis_status") != "PASS"
        or design.get("load_basis_kind") == "synthetic_qa"
        or design.get("capacity_approval") is not False
    ):
        return False
    l2 = frame_report.get("level2_assembly_evidence")
    if (
        not isinstance(l2, dict)
        or l2.get("schema") != RESULT_SCHEMA
        or l2.get("all_checks_pass") is not True
        or l2.get("capacity_approval") is not False
        or l2.get("review_status") != "PENDING"
        or digest(l2) != design.get("level2_assembly_evidence_sha256")
        or l2.get("level2_serviceability", {}).get("all_pass") is not True
    ):
        return False
    return True


def effective_roof_gap_codes(codes: Iterable[str], report: RoofDrainageHydraulics | None,
                             frame_report: dict[str, Any] | None = None) -> tuple[str, ...]:
    """Resolve each discipline independently from its recomputed report."""
    remaining = set(codes)
    if roof_structure_preliminary_complete(frame_report):
        remaining.discard("ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT")
    if report is not None and roof_hydraulic_evidence(report)["passes"]:
        remaining.discard("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT")
    return tuple(sorted(remaining))


def fitted_structure_gap_codes(plane: dict[str, Any], codes: Iterable[str]) -> tuple[str, ...]:
    from app.services.calculators.roof_section_fit import FITTED_FACE_SCHEMA

    frame = plane.get("properties", {}).get("frame_analysis")
    fit = frame.get("section_fit") if isinstance(frame, dict) else None
    if isinstance(fit, dict) and fit.get("schema") == FITTED_FACE_SCHEMA:
        return (*codes, "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT")
    return tuple(codes)


def plane_roof_gap_codes(plane: dict[str, Any], codes: Iterable[str],
                         frame_report: dict[str, Any] | None = None) -> tuple[str, ...]:
    return plane_roof_gap_assessment(plane, codes, frame_report)[0]


def plane_roof_gap_assessment(
    plane: dict[str, Any], codes: Iterable[str], frame_report: dict[str, Any] | None,
) -> tuple[tuple[str, ...], RoofDrainageHydraulics | None]:
    if frame_report is not None and frame_report["roof_plane_id"] != str(plane["id"]):
        raise ValueError("ROOF_JOINT_ASSESSMENT: wrong roof report")
    if frame_report and ("multiport_reanalysis" in frame_report
                         or frame_report.get("fitted_joints", {}).get("preliminary_source_complete")):
        from app.services.calculators.roof_frame_analysis import _digest

        props = plane["properties"]
        if (frame_report["source_sha256"] != _digest(props.get("frame_analysis"))
                or frame_report["fitted_joints"]["roof_geometry_sha256"]
                != props.get("solved_geometry", {}).get("geometry_sha256")
                or frame_report["bearing_source_sha256"] != _digest(props.get("structure_bearings"))):
            raise ValueError("ROOF_JOINT_ASSESSMENT: assessment belongs to a different roof revision")
    codes = fitted_structure_gap_codes(plane, codes)
    hydraulics = None
    if "drainage_hydraulics" in plane.get("properties", {}):
        hydraulics = validate_roof_drainage_hydraulics(plane, validate_roof_drainage_layout(plane))
    return effective_roof_gap_codes(codes, hydraulics, frame_report), hydraulics


def outlet_capacity_note_lines(report: RoofDrainageHydraulics) -> tuple[str, ...]:
    """Shared drawing text; sufficiency refers to the individual supplied rating."""
    from app.services.calculators.province_basis import REGIONAL_RAIN
    from app.services.calculators.roof_draft_design import BASIS

    net = report.conveyance
    if net is not None and report.basis_ref in {BASIS["rain_source"], *(ref for _, ref in REGIONAL_RAIN.values())}:
        # Print one value per column under a shared legend. Keep each path, rating and shortfall.
        def rated(key: str, row: RoofOutletCapacityCheck | RoofRatedConveyance) -> str:
            return (f"{key}  {row.design_flow_lpm:.9g} / {row.capacity_lpm:.9g}  "
                    f"{'OK' if row.meets_design_flow else 'SHORTFALL'}")

        return (
            f"DRAFT RAIN {report.rainfall_intensity_mm_h:.9g} mm/h  C={report.runoff_coeff:.9g}",
            "DESIGN / CAPACITY (L/min) PER ITEM",
            *(rated(f"{row.outlet_id} {row.catchment_area_m2:.9g}m2", row) for row in report.outlets),
            *(rated(item.id, item) for item in (*net.gutters, *net.runs)),
            *(f"{r.receiver_ref} {r.design_flow_lpm:.9g} / "
              + ("UNRATED" if r.capacity_lpm is None else
                 f"{r.capacity_lpm:.9g} {'OK' if r.capacity_lpm >= r.design_flow_lpm else 'SHORTFALL'}")
              for r in net.receivers),
            *(f"{g.gutter_id} TO {g.outlet_id} {g.slope * 100:.6g}% MIN {g.minimum_slope * 100:.6g}%"
              for g in net.gutter_grades),
            *(f"{f.gutter_id} {f.fascia_id} {len(f.stations_mm)} FIXINGS (mm) "
              f"{f.observed_spacing_mm:.6g}/{f.maximum_spacing_mm:.6g} END "
              f"{f.observed_end_mm:.6g}/{f.maximum_end_mm:.6g}" for f in net.gutter_fixings),
            *(f"OVERFLOW {r.gutter_id} {r.design_flow_lpm:.6g}/{r.capacity_lpm:.6g} "
              f"{'OK' if r.meets_design_flow else 'SHORTFALL'}" for r in net.overflow_checks),
            *(("OVERFLOW ROUTE UNVERIFIED",) if not net.overflow_checks else ()),
            *(f"{d.outlet_id} {d.run_id} Z {d.top_z_mm:.9g} TO {d.bottom_z_mm:.9g} mm"
              for d in net.vertical_drops),
            *(f"{key} L {math.fsum(math.dist(a, b) for a, b in zip(path, path[1:])):.9g} mm "
              f"Z {path[0][2]:.9g} TO {path[-1][2]:.9g} mm" for key, path in net.run_paths_mm
              if key not in {d.run_id for d in net.vertical_drops}),
        )

    lines = (
        f"OUTLET CAPACITY CHECK | RAIN {report.rainfall_intensity_mm_h:.9g} mm/h"
        f" | RUNOFF {report.runoff_coeff:.9g}",
        *(f"{item.outlet_id} | AREA {item.catchment_area_m2:.9g} m2"
          f" | DESIGN {item.design_flow_lpm:.9g} L/min | RATED {item.capacity_lpm:.9g} L/min"
          f" | {'SUFFICIENT' if item.meets_design_flow else 'SHORTFALL'}"
          for item in report.outlets),
    )
    if report.conveyance is None:
        return lines
    return (
        *lines, "CONVEYANCE CHECK - DECLARED RATINGS",
        *(f"{label} {item.id} | DESIGN {item.design_flow_lpm:.9g} L/min"
          f" | RATED {item.capacity_lpm:.9g} L/min | {'SUFFICIENT' if item.meets_design_flow else 'SHORTFALL'}"
          for label, items in (("GUTTER", report.conveyance.gutters), ("RUN", report.conveyance.runs))
          for item in items),
        *(f"RECEIVER {item.receiver_ref} | DESIGN {item.design_flow_lpm:.9g} L/min"
          f" | RATED {item.capacity_lpm:.9g} L/min | {'SUFFICIENT' if item.meets_design_flow else 'SHORTFALL'}"
          for item in report.conveyance.receivers if item.capacity_lpm is not None),
        *(f"GRADE {item.gutter_id} TO {item.outlet_id} | FALL {item.slope * 100:.6g}%"
          f" | MIN {item.minimum_slope * 100:.6g}%"
          for item in report.conveyance.gutter_grades),
        *(f"FIX {item.gutter_id} / {item.fascia_id} | {len(item.stations_mm)} BRACKETS"
          f" | SPAN {item.observed_spacing_mm:.6g}/{item.maximum_spacing_mm:.6g} mm"
          f" | END {item.observed_end_mm:.6g}/{item.maximum_end_mm:.6g} mm"
          for item in report.conveyance.gutter_fixings),
        *(f"OVERFLOW {item.gutter_id} | {item.design_flow_lpm:.6g}/{item.capacity_lpm:.6g} L/min"
          f" | {'SUFFICIENT' if item.meets_design_flow else 'SHORTFALL'}"
          for item in report.conveyance.overflow_checks),
        *(f"DROP {item.outlet_id} / {item.run_id} | TOP {item.top_z_mm:.9g} mm"
          f" | BOTTOM {item.bottom_z_mm:.9g} mm"
          for item in report.conveyance.vertical_drops),
        *(f"PATH {identity} | LENGTH {math.fsum(math.dist(a, b) for a, b in zip(points, points[1:])):.9g} mm"
          f" | Z {points[0][2]:.9g} TO {points[-1][2]:.9g} mm"
          for identity, points in report.conveyance.run_paths_mm
          if identity not in {drop.run_id for drop in report.conveyance.vertical_drops}),
    )


def validate_roof_drainage_layout(plane: dict[str, Any]) -> RoofDrainageLayout | None:
    """Validate a complete supplied plan layout, preserving missing-source gaps.

    Version 1 uses one path per face. Version 2 checks supplied catchment
    polygons as a partition of each face. Neither establishes vertical
    discharge, gutter levels or sizing.
    """
    properties = plane.get("properties")
    if not isinstance(properties, dict) or "drainage_layout" not in properties:
        return None
    plane_id = str(plane.get("id") or "<missing>")

    def fail(path: str, reason: str) -> NoReturn:
        raise ValueError(f"ROOF_DRAINAGE_SOURCE:{plane_id}:properties.drainage_layout.{path}: {reason}")

    def mapping(value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            fail(path, "expected a mapping")
        return value

    def identity(value: Any, path: str) -> str:
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            fail(path, "expected a nonempty source identity")
        if any(character in value for character in "\r\n=") or len(value.encode("utf-8")) > 160:
            fail(path, "invalid CAD source identity")
        return value

    def positive(value: Any, path: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            fail(path, "expected a finite positive number in mm")
        return float(value)

    def point(value: Any, path: str) -> Point2:
        if not isinstance(value, (list, tuple)) or len(value) != 2 or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value
        ):
            fail(path, "expected two finite mm coordinates")
        return float(value[0]), float(value[1])

    def points(value: Any, path: str) -> tuple[Point2, ...]:
        if not isinstance(value, (list, tuple)) or len(value) < 2:
            fail(path, "expected at least two source points")
        result = tuple(point(v, f"{path}[{i}]") for i, v in enumerate(value))
        if any(math.dist(a, b) <= GEOMETRY_EPSILON_MM for a, b in zip(result, result[1:])):
            fail(path, "zero-length segment")
        if not LineString(result).is_simple:
            fail(path, "self-intersecting path")
        return result

    def rows(key: str) -> list[dict[str, Any]]:
        values = raw.get(key)
        if not isinstance(values, list) or not values:
            fail(key, "expected nonempty source inventory")
        result = [mapping(value, f"{key}[{i}]") for i, value in enumerate(values)]
        ids = [identity(row.get("id"), f"{key}[{i}].id") for i, row in enumerate(result)]
        if len(ids) != len(set(ids)):
            fail(key+".id", "duplicate source identity")
        return result

    raw = mapping(properties["drainage_layout"], "drainage_layout")
    if raw.get("schema") not in (SCHEMA, SPLIT_CATCHMENT_SCHEMA):
        fail("schema", "unsupported layout schema")
    split_catchments = raw["schema"] == SPLIT_CATCHMENT_SCHEMA
    if raw.get("units") != "mm":
        fail("units", "layout coordinates and diameter must explicitly use mm")
    if plane_id == "<missing>" or raw.get("roof_plane_id") != plane_id:
        fail("roof_plane_id", "layout is not bound to this source roof")
    try:
        solved = validate_frozen_roof_geometry(properties.get("solved_geometry"), plane.get("vertices", []))
    except (ValueError, KeyError, TypeError) as exc:
        fail("roof_geometry_sha256", f"invalid frozen roof binding: {exc}")
    if raw.get("roof_geometry_sha256") != solved["geometry_sha256"]:
        fail("roof_geometry_sha256", "layout is bound to different frozen roof geometry")
    status = raw.get("source_status")
    if not isinstance(status, str) or status not in SOURCE_STATUSES:
        fail("source_status", "unresolved or unsupported source status")
    reference = mapping(raw.get("source_ref"), "source_ref")
    if reference.get("source_id") != plane_id or reference.get("source_path") != "properties.drainage_layout":
        fail("source_ref", "provenance must identify the actual roof property")

    eaves = [LineString([p[:2] for p in edge]) for edge in solved["eaves"]]
    gutters = tuple(
        RoofGutter(row["id"], points(row.get("points_mm"), f"gutters[{i}].points_mm"),
                   positive(row["eave_offset_mm"], f"gutters[{i}].eave_offset_mm") if "eave_offset_mm" in row else 0.0)
        for i, row in enumerate(rows("gutters")))
    gutter_lines = {gutter.id: LineString(gutter.points_mm) for gutter in gutters}
    # A gutter hangs outside the eave. Its own source line says how far, at most one gutter width.
    roof_area = Polygon([p[:2] for p in solved["boundary_mm"]])
    for i, gutter in enumerate(gutters):
        line, offset = gutter_lines[gutter.id], gutter.eave_offset_mm
        if offset > MAXIMUM_GUTTER_OFFSET_MM:
            fail(f"gutters[{i}].eave_offset_mm", "gutter line is too far from its eave")
        if offset:
            # Both parallel lines are candidates. Only the one outside the roof can hold a gutter.
            parallel = [edge.parallel_offset(offset, side) for edge in eaves for side in ("left", "right")]
            # Validate the installed span. A full offset construction line may extend
            # across the adjoining roof beyond the cut end of a valley mitre.
            from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

            hip = solved.get("solver_id") == DECLARED_HIP_SOLVER_ID and len(solved["faces"]) == 6
            if roof_area.intersects(line) or not any(
                    edge.buffer(GEOMETRY_EPSILON_MM).covers(line) for edge in parallel
                    if hip or not roof_area.intersects(edge)):
                fail(f"gutters[{i}].points_mm", "gutter is not parallel to a real source eave at its offset")
        elif not any(edge.buffer(GEOMETRY_EPSILON_MM).covers(line) for edge in eaves):
            fail(f"gutters[{i}].points_mm", "gutter does not follow a real source eave")
        if any(line.intersection(gutter_lines[earlier.id]).length > GEOMETRY_EPSILON_MM for earlier in gutters[:i]):
            fail(f"gutters[{i}]", "overlapping gutter source geometry")

    outlets_list = []
    for i, row in enumerate(rows("outlets")):
        path = f"outlets[{i}]"
        gutter_id = identity(row.get("gutter_id"), path+".gutter_id")
        if gutter_id not in gutter_lines:
            fail(path+".gutter_id", "unknown gutter")
        position = point(row.get("position_mm"), path+".position_mm")
        if gutter_lines[gutter_id].distance(Point(position)) > GEOMETRY_EPSILON_MM:
            fail(path+".position_mm", "outlet is not on its source gutter")
        diameter = positive(row.get("diameter_mm"), path+".diameter_mm")
        outlets_list.append(RoofOutlet(row["id"], gutter_id, position, diameter))
    outlets = tuple(outlets_list)
    # Legacy and explicit sources must agree;document type cannot choose truth.
    for path, legacy, keys, factor in (
        ("legacy.downspout_positions", plane.get("downspout_positions", []), ("x_mm", "y_mm"), 1.),
        ("legacy.properties.downspout_positions", properties.get("downspout_positions", []), ("x_m", "y_m"), 1000.),
    ):
        if not isinstance(legacy, list):
            fail(path, "expected legacy outlet inventory")
        if not legacy:
            continue
        unmatched = [outlet.position_mm for outlet in outlets]
        for index, row in enumerate(legacy):
            item = mapping(row, f"{path}[{index}]")
            coordinate = point([item.get(key) for key in keys], f"{path}[{index}]")
            coordinate = coordinate[0]*factor, coordinate[1]*factor
            match = next((i for i,value in enumerate(unmatched)
                          if math.dist(value,coordinate) <= GEOMETRY_EPSILON_MM), None)
            if match is None:
                fail(path, "legacy outlet conflicts with explicit layout")
            unmatched.pop(match)
        if unmatched:
            fail(path, "legacy outlet inventory differs from explicit layout")
    outlet_by_id = {outlet.id: outlet for outlet in outlets}
    face_by_id = {str(face["id"]): face for face in solved["faces"]}
    face_shapes = {face_id: Polygon([p[:2] for p in face["vertices_mm"]])
                   for face_id, face in face_by_id.items()}
    partitions: dict[str, list[Polygon]] = {}
    flows_list = []
    seen_faces: set[str] = set()
    for i, row in enumerate(rows("flow_paths")):
        path = f"flow_paths[{i}]"
        if not split_catchments and "catchment_mm" in row:
            fail(path+".catchment_mm", "a declared catchment requires layout version 2")
        face_id = identity(row.get("roof_face_id"), path+".roof_face_id")
        if face_id not in face_by_id or (not split_catchments and face_id in seen_faces):
            fail(path+".roof_face_id", "unknown or repeated roof face")
        seen_faces.add(face_id)
        gutter_id = identity(row.get("gutter_id"), path+".gutter_id")
        outlet_id = identity(row.get("outlet_id"), path+".outlet_id")
        if outlet_id not in outlet_by_id:
            fail(path+".outlet_id", "unknown source outlet")
        outlet = outlet_by_id[outlet_id]
        if gutter_id != outlet.gutter_id:
            fail(path+".gutter_id", "flow and outlet reference different gutters")
        coordinates = points(row.get("points_mm"), path+".points_mm")
        if math.dist(coordinates[-1], outlet.position_mm) > GEOMETRY_EPSILON_MM:
            fail(path+".points_mm", "flow does not terminate at its own outlet")
        face = face_by_id[face_id]
        shape = face_shapes[face_id]
        route = LineString(coordinates)
        reach = GEOMETRY_EPSILON_MM + next(g.eave_offset_mm for g in gutters if g.id == gutter_id)
        if (not shape.buffer(reach, join_style="mitre").covers(route)
                or any(not shape.buffer(GEOMETRY_EPSILON_MM).covers(Point(xy)) for xy in coordinates[:-1])):
            fail(path+".points_mm", "flow leaves the source face")
        fall_x, fall_y = face["fall_direction_xy"]
        if any((b[0]-a[0])*fall_x + (b[1]-a[1])*fall_y < -GEOMETRY_EPSILON_MM
               for a, b in zip(coordinates, coordinates[1:])):
            fail(path+".points_mm", "flow travels uphill against source fall direction")
        if shape.boundary.distance(Point(coordinates[0])) <= GEOMETRY_EPSILON_MM:
            fail(path+".points_mm", "flow must begin within its source face")
        if not shape.boundary.buffer(reach, join_style="mitre").covers(gutter_lines[gutter_id]):
            fail(path+".gutter_id", "gutter is not on the referenced face boundary")
        area_mm2 = shape.area
        if split_catchments:
            field = path+".catchment_mm"
            ring_raw = row.get("catchment_mm")
            if not isinstance(ring_raw, list) or len(ring_raw) < 3:
                fail(field, "expected a simple polygon with at least three ordered vertices")
            ring = [point(value, f"{field}[{index}]") for index, value in enumerate(ring_raw)]
            catchment = Polygon(ring)
            if len(set(ring)) != len(ring) or not catchment.is_valid or not math.isfinite(catchment.area) \
                    or catchment.area <= _PARTITION_AREA_TOLERANCE_MM2:
                fail(field, "expected a simple polygon with positive area and no repeated vertex")
            if catchment.difference(shape).area > _PARTITION_AREA_TOLERANCE_MM2:
                fail(field, "catchment extends outside its declared face")
            earlier = partitions.setdefault(face_id, [])
            if any(catchment.intersection(other).area > _PARTITION_AREA_TOLERANCE_MM2 for other in earlier):
                fail(field, "catchment overlaps another catchment on its declared face")
            if not catchment.buffer(GEOMETRY_EPSILON_MM).covers(route):
                fail(path+".points_mm", "flow leaves the declared catchment")
            if not catchment.contains(Point(coordinates[0])):
                fail(path+".points_mm", "flow must begin within its declared catchment")
            earlier.append(catchment)
            area_mm2 = catchment.area
        flows_list.append(RoofFlowPath(row["id"], face_id, gutter_id, outlet_id, coordinates, area_mm2 / 1_000_000))
    flows = tuple(flows_list)
    if seen_faces != set(face_by_id):
        fail("flow_paths", "not every actual roof face has a source flow path")
    for face_id, catchments in partitions.items():
        exact_cover = union_all(catchments)
        if exact_cover.symmetric_difference(face_shapes[face_id]).area > _PARTITION_AREA_TOLERANCE_MM2:
            fail("flow_paths", f"catchment partition does not cover face {face_id}")
        if math.fsum(shape.area for shape in catchments) - exact_cover.area > _PARTITION_AREA_TOLERANCE_MM2:
            fail("flow_paths", f"catchment partition double-counts area on face {face_id}")
    if {flow.outlet_id for flow in flows} != set(outlet_by_id):
        fail("outlets", "source inventory contains unreferenced outlets")
    if {flow.gutter_id for flow in flows} != set(gutter_lines):
        fail("gutters", "source inventory contains unreferenced gutters")
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    return RoofDrainageLayout(plane_id, solved["geometry_sha256"], status,
        "properties.drainage_layout", digest, gutters, outlets, flows)


def validate_roof_drainage_hydraulics(
    plane: dict[str, Any], layout: RoofDrainageLayout | None,
) -> RoofDrainageHydraulics | None:
    """Check supplied ratings against design flow, using this plane's validated layout.

    A capacity shortfall is kept as a result. This does not independently
    establish the physical installation, slope, or adequacy of the ratings.
    """
    properties = plane.get("properties")
    if not isinstance(properties, dict) or "drainage_hydraulics" not in properties:
        return None
    plane_id = str(plane.get("id") or "<missing>")

    def fail(field: str, reason: str) -> NoReturn:
        raise ValueError(f"ROOF_HYDRAULIC_SOURCE:{plane_id}:properties.drainage_hydraulics.{field}: {reason}")

    def reference(value: object, field: str) -> str:
        if not isinstance(value, str) or not value.strip():
            fail(field, "a nonempty evidence reference is required")
        return value.strip()

    def positive(value: object, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail(field, "expected a positive finite number")
        try:
            number = float(value)
        except OverflowError:
            fail(field, "expected a positive finite number")
        if not math.isfinite(number) or number <= 0:
            fail(field, "expected a positive finite number")
        return number

    raw = properties["drainage_hydraulics"]
    if not isinstance(raw, dict) or raw.get("schema") != HYDRAULICS_SCHEMA:
        fail("schema", "unsupported hydraulic source schema")
    if layout is None:
        fail("layout_sha256", "a validated plan layout is required")
    for field, expected in (
        ("roof_plane_id", layout.roof_plane_id),
        ("roof_geometry_sha256", layout.roof_geometry_sha256),
        ("layout_sha256", layout.layout_sha256),
    ):
        if raw.get(field) != expected:
            fail(field, "does not match the validated roof drainage layout")

    rainfall = positive(raw.get("rainfall_intensity_mm_h"), "rainfall_intensity_mm_h")
    runoff = positive(raw.get("runoff_coeff"), "runoff_coeff")
    if runoff > 1:
        fail("runoff_coeff", "must not exceed 1")
    basis = reference(raw.get("basis_ref"), "basis_ref")
    outlet_ids = {outlet.id for outlet in layout.outlets}
    ratings: dict[str, tuple[float, str]] = {}
    rows = raw.get("outlet_capacities")
    if not isinstance(rows, list):
        fail("outlet_capacities", "expected outlet rating inventory")
    for index, row in enumerate(rows):
        field = f"outlet_capacities[{index}]"
        if not isinstance(row, dict):
            fail(field, "expected outlet rating")
        outlet = row.get("outlet_id")
        if not isinstance(outlet, str) or outlet not in outlet_ids or outlet in ratings:
            fail(field+".outlet_id", "unknown or duplicate source outlet")
        ratings[outlet] = (
            positive(row.get("capacity_lpm"), field+".capacity_lpm"),
            reference(row.get("capacity_ref"), field+".capacity_ref"),
        )
    if ratings.keys() != outlet_ids:
        fail("outlet_capacities", f"missing ratings for {', '.join(sorted(outlet_ids - ratings.keys()))}")

    by_outlet: dict[str, list[float]] = {outlet.id: [] for outlet in layout.outlets}
    for flow in layout.flow_paths:
        by_outlet[flow.outlet_id].append(flow.catchment_area_m2)
    checked: list[RoofOutletCapacityCheck] = []
    for outlet in layout.outlets:
        area = math.fsum(by_outlet[outlet.id])
        design_flow = rainwater_flow(rainfall, area, runoff)
        if not math.isfinite(design_flow) or design_flow <= 0:
            fail("rainfall_intensity_mm_h", f"invalid calculated flow for outlet {outlet.id}")
        capacity, capacity_ref = ratings[outlet.id]
        checked.append(RoofOutletCapacityCheck(outlet.id, area, design_flow, capacity, capacity_ref))
    conveyance = None
    if "conveyance" in raw:
        conveyance = _validate_conveyance(raw["conveyance"], layout, checked, plane=plane,
                                          fail=fail, positive=positive, reference=reference)
    return RoofDrainageHydraulics(plane_id, layout.roof_geometry_sha256, layout.layout_sha256,
                                 rainfall, runoff, basis, tuple(checked), conveyance)


def _validate_conveyance(
    raw: object, layout: RoofDrainageLayout, outlets: list[RoofOutletCapacityCheck], *,
    plane: dict[str, Any],
    fail: Callable[[str, str], NoReturn],
    positive: Callable[[object, str], float],
    reference: Callable[[object, str], str],
) -> RoofConveyanceChecks:
    if not isinstance(raw, dict):
        fail("conveyance", "expected a declared conveyance network")

    def rows(key: str) -> list[dict[str, Any]]:
        records = raw.get(key)
        if not isinstance(records, list) or not records or any(not isinstance(row, dict) for row in records):
            fail(f"conveyance.{key}", "expected a nonempty source inventory")
        return records

    def rating(row: dict[str, Any], path: str) -> tuple[float, str]:
        return (positive(row.get("capacity_lpm"), path+".capacity_lpm"),
                reference(row.get("capacity_ref"), path+".capacity_ref"))

    gutter_ids = {gutter.id for gutter in layout.gutters}
    gutter_ratings: dict[str, tuple[float, str]] = {}
    for index, row in enumerate(rows("gutter_ratings")):
        path = f"conveyance.gutter_ratings[{index}]"
        identity = row.get("id")
        if not isinstance(identity, str) or identity not in gutter_ids or identity in gutter_ratings:
            fail(path+".id", "unknown or duplicate source gutter")
        gutter_ratings[identity] = rating(row, path)
    if gutter_ratings.keys() != gutter_ids:
        fail("conveyance.gutter_ratings", "every source gutter needs a rating")

    ratings: dict[str, tuple[float, str]] = {}
    successors: dict[str, str] = {}
    receivers: dict[str, str] = {}
    for index, row in enumerate(rows("runs")):
        path = f"conveyance.runs[{index}]"
        identity = row.get("id")
        if not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", identity) or identity in ratings:
            fail(path+".id", "invalid or duplicate discharge-run ID")
        ratings[identity] = rating(row, path)
        if "next_run_id" in row:
            successor = row["next_run_id"]
            if not isinstance(successor, str) or "receiver_ref" in row:
                fail(path+".next_run_id", "specify one next run or one terminal receiver")
            successors[identity] = successor
        else:
            receivers[identity] = reference(row.get("receiver_ref"), path+".receiver_ref")
    for identity, successor in successors.items():
        if successor not in ratings:
            fail(f"conveyance.runs.{identity}.next_run_id", "downstream run is outside the declared inventory")

    design_flow = {outlet.outlet_id: outlet.design_flow_lpm for outlet in outlets}
    links: dict[str, str] = {}
    for index, row in enumerate(rows("outlet_links")):
        path = f"conveyance.outlet_links[{index}]"
        outlet_id = row.get("outlet_id")
        if not isinstance(outlet_id, str) or outlet_id not in design_flow or outlet_id in links:
            fail(path+".outlet_id", "unknown or duplicate source outlet")
        run_id = row.get("run_id")
        if not isinstance(run_id, str) or run_id not in ratings:
            fail(path+".run_id", "outlet links to an unknown discharge run")
        links[outlet_id] = run_id
    if links.keys() != design_flow.keys():
        fail("conveyance.outlet_links", "every source outlet needs a downstream run")

    run_flows: dict[str, list[float]] = {identity: [] for identity in ratings}
    for outlet_id, first in links.items():
        path_ids: set[str] = set()
        current = first
        while True:
            if current in path_ids:
                fail(f"conveyance.runs.{current}", f"cycle downstream of {outlet_id}")
            path_ids.add(current)
            run_flows[current].append(design_flow[outlet_id])
            if current in receivers:
                break
            current = successors[current]
    if any(not flows for flows in run_flows.values()):
        fail("conveyance.runs", "unreachable discharge run")

    gutter_flows: dict[str, list[float]] = {identity: [] for identity in gutter_ratings}
    for source_outlet in layout.outlets:
        gutter_flows[source_outlet.gutter_id].append(design_flow[source_outlet.id])

    def checked(identity: str, flows: list[float], capacity: tuple[float, str],
                receiver: str | None = None) -> RoofRatedConveyance:
        try:
            total = math.fsum(flows)
        except OverflowError:
            fail(f"conveyance.{identity}", "design flow is outside finite range")
        return RoofRatedConveyance(identity, total, *capacity, receiver)

    by_receiver: dict[str, list[str]] = {}
    for identity, receiver in sorted(receivers.items()):
        by_receiver.setdefault(receiver, []).append(identity)
    receiver_ratings: dict[str, tuple[float, str]] = {}
    if "receiver_ratings" in raw:
        for index, row in enumerate(rows("receiver_ratings")):
            path = f"conveyance.receiver_ratings[{index}]"
            identity = reference(row.get("id"), path+".id")
            if identity not in by_receiver or identity in receiver_ratings:
                fail(path+".id", "unknown or duplicate terminal receiver")
            receiver_ratings[identity] = rating(row, path)
    receiver_demands = []
    for receiver, terminal_ids in sorted(by_receiver.items()):
        try:
            total = math.fsum(flow for identity in terminal_ids for flow in run_flows[identity])
        except OverflowError:
            fail("conveyance.receivers", "terminal receiver design flow is outside finite range")
        capacity, capacity_ref = receiver_ratings.get(receiver, (None, None))
        receiver_demands.append(RoofReceiverDemand(receiver, tuple(terminal_ids), total, capacity, capacity_ref))
    grades: dict[str, RoofGutterGrade] = {}
    if "gutter_grades" in raw:
        gutters = {gutter.id: gutter for gutter in layout.gutters}
        for index, row in enumerate(rows("gutter_grades")):
            path = f"conveyance.gutter_grades[{index}]"
            gutter_id = reference(row.get("id"), path+".id")
            if gutter_id not in gutters or gutter_id in grades:
                fail(path+".id", "unknown or duplicate source gutter")
            span = gutters[gutter_id].points_mm
            candidates = [outlet for outlet in layout.outlets if outlet.gutter_id == gutter_id]
            if len(span) != 2 or len(candidates) != 1:
                fail(path, "grade requires a straight gutter with one terminal outlet")
            outlet = candidates[0]
            if outlet.id != row.get("outlet_id"):
                fail(path+".outlet_id", "does not match the gutter outlet")
            distances = [math.dist(point, outlet.position_mm) for point in span]
            near = min(range(2), key=distances.__getitem__)
            if distances[near] > GEOMETRY_EPSILON_MM:
                fail(path+".outlet_id", "outlet must be at the graded gutter endpoint")
            elevations = row.get("endpoint_z_mm")
            if (not isinstance(elevations, list) or len(elevations) != 2 or any(
                    isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) for value in elevations)):
                fail(path+".endpoint_z_mm", "expected two finite source elevations")
            minimum = positive(row.get("minimum_slope"), path+".minimum_slope")
            length = math.dist(*span)
            high_z, outlet_z = elevations[1-near], elevations[near]
            slope = (high_z - outlet_z) / length
            if not math.isfinite(slope) or slope < minimum:
                fail(path+".endpoint_z_mm", "gutter falls below its declared minimum slope toward outlet")
            grades[gutter_id] = RoofGutterGrade(
                gutter_id, outlet.id, slope, minimum, reference(row.get("basis_ref"), path+".basis_ref"),
                high_z, outlet_z, length,
            )
        if grades.keys() != gutter_ids:
            fail("conveyance.gutter_grades", "every source gutter needs a grade")
    drops: dict[str, RoofVerticalDrop] = {}
    if "vertical_drops" in raw:
        by_outlet = {outlet.id: outlet for outlet in layout.outlets}
        for index, row in enumerate(rows("vertical_drops")):
            path = f"conveyance.vertical_drops[{index}]"
            outlet_id = reference(row.get("outlet_id"), path+".outlet_id")
            if outlet_id not in by_outlet or outlet_id in drops:
                fail(path+".outlet_id", "unknown or duplicate source outlet")
            outlet = by_outlet[outlet_id]
            run_id = links[outlet_id]
            if (row.get("run_id") != run_id or list(links.values()).count(run_id) != 1
                    or run_id in successors.values()):
                fail(path+".run_id", "vertical drop must own its outlet's first run")
            grade = grades.get(outlet.gutter_id)
            if grade is None or grade.outlet_id != outlet_id:
                fail(path+".outlet_id", "vertical drop requires a graded gutter outlet")
            bottom = row.get("bottom_z_mm")
            if (isinstance(bottom, bool) or not isinstance(bottom, (int, float))
                    or not math.isfinite(bottom) or bottom >= grade.outlet_z_mm):
                fail(path+".bottom_z_mm", "bottom must be finite and below the graded outlet")
            drops[outlet_id] = RoofVerticalDrop(
                outlet_id, run_id, outlet.position_mm, grade.outlet_z_mm, float(bottom),
                reference(row.get("basis_ref"), path+".basis_ref"),
            )
        if drops.keys() != links.keys():
            fail("conveyance.vertical_drops", "every source outlet needs a vertical drop")
    paths: dict[str, tuple[tuple[float, float, float], ...]] = {}
    slope_checks: list[RoofRunSlopeCheck] = []
    receiver_points: dict[str, tuple[float, float, float]] = {}
    if "run_paths" in raw or "receiver_points" in raw:
        if not drops:
            fail("conveyance.run_paths", "declared vertical drops are required")
        for row in rows("receiver_points"):
            identity = reference(row.get("id"), "conveyance.receiver_points.id")
            if identity not in by_receiver or identity in receiver_points:
                fail("conveyance.receiver_points.id", "unknown or duplicate receiver")
            receiver_points[identity] = _xyz(row.get("point_mm"), "conveyance.receiver_points.point_mm", fail)
        if receiver_points.keys() != by_receiver.keys():
            fail("conveyance.receiver_points", "every receiver needs a connection point")
        for row in rows("run_paths"):
            identity = reference(row.get("id"), "conveyance.run_paths.id")
            values = row.get("points_mm")
            if identity not in ratings or identity in paths or not isinstance(values, list) or len(values) < 2:
                fail("conveyance.run_paths", "invalid or duplicate physical run")
            points = tuple(_xyz(value, "conveyance.run_paths.points_mm", fail) for value in values)
            if any(b[2] >= a[2] for a, b in zip(points, points[1:])):
                fail("conveyance.run_paths", f"{identity} must fall continuously")
            if "minimum_slope" in row or "minimum_slope_basis_ref" in row:
                field = "conveyance.run_paths"
                minimum = positive(row.get("minimum_slope"), field + ".minimum_slope")
                basis = reference(row.get("minimum_slope_basis_ref"), field + ".minimum_slope_basis_ref")
                slopes = []
                for upstream, downstream in zip(points, points[1:]):
                    horizontal = math.dist(upstream[:2], downstream[:2])
                    if horizontal > 0:
                        slope = (upstream[2] - downstream[2]) / horizontal
                        if not math.isfinite(slope):
                            fail(field, f"{identity} has a non-finite segment slope")
                        if slope < minimum:
                            fail(field, f"{identity} has a segment below its declared minimum slope")
                        slopes.append(slope)
                slope_checks.append(RoofRunSlopeCheck(identity, minimum, min(slopes, default=None), basis))
            paths[identity] = points
        if paths.keys() != ratings.keys():
            fail("conveyance.run_paths", "every declared run needs a physical path")
        for drop in drops.values():
            expected = ((*drop.position_mm, drop.top_z_mm), (*drop.position_mm, drop.bottom_z_mm))
            if len(paths[drop.run_id]) != 2 or any(
                math.dist(point, target) > GEOMETRY_EPSILON_MM
                for point, target in zip(paths[drop.run_id], expected, strict=True)
            ):
                fail("conveyance.run_paths", f"{drop.run_id} differs from its vertical drop")
        for identity, points in paths.items():
            target = paths[successors[identity]][0] if identity in successors else receiver_points[receivers[identity]]
            if math.dist(points[-1], target) > GEOMETRY_EPSILON_MM:
                fail("conveyance.run_paths", f"{identity} has a disconnected downstream endpoint")
    return RoofConveyanceChecks(
        tuple(checked(gutter.id, gutter_flows[gutter.id], gutter_ratings[gutter.id]) for gutter in layout.gutters),
        tuple(checked(identity, run_flows[identity], ratings[identity], receivers.get(identity))
              for identity in sorted(ratings)),
        tuple(receiver_demands),
        tuple(grades[identity] for identity in sorted(grades)),
        tuple(drops[identity] for identity in sorted(drops)),
        tuple(sorted(paths.items())),
        tuple(sorted(slope_checks, key=lambda check: check.run_id)),
        _validate_gutter_fixings(plane, layout, rows("gutter_fixings"), fail=fail, positive=positive,
                                 reference=reference) if "gutter_fixings" in raw else (),
        _validate_overflow(
            layout, rows("overflow_routes"), rows("overflow_receivers"),
            grades, paths, receiver_points, gutter_flows,
            fail=fail, positive=positive, reference=reference,
        ) if "overflow_routes" in raw or "overflow_receivers" in raw else (),
    )

def _validate_gutter_fixings(
    plane: dict[str, Any], layout: RoofDrainageLayout, records: list[dict[str, Any]], *,
    fail: Callable[[str, str], NoReturn], positive: Callable[[object, str], float],
    reference: Callable[[object, str], str],
) -> tuple[RoofGutterFixings, ...]:
    """Check declared fascia-mounted bracket positions against actual gutter geometry."""
    from app.services.calculators.roof_geometry import validate_roof_edge_trim

    path = "conveyance.gutter_fixings"
    props = plane["properties"]
    if not isinstance(props.get("edge_trim"), dict):
        fail(path, "the gutter needs a frozen fascia host")
    try:
        trim = validate_roof_edge_trim(props["edge_trim"], props["solved_geometry"])
    except ValueError as exc:
        fail(path, str(exc))
    eaves = {face["id"]: face for face in trim["faces"] if face["edge_kind"] == "eaves"}
    gutters = {gutter.id: gutter for gutter in layout.gutters}
    findings = {}
    fields = {"id", "fascia_id", "bracket_ref", "basis_ref", "maximum_spacing_mm", "maximum_end_mm", "points_mm"}
    for index, declaration in enumerate(records):
        field = f"{path}[{index}]"
        if set(declaration) != fields:
            fail(field, "expected a fascia, bracket basis, spacing limits and source points")
        identity = reference(declaration.get("id"), field+".id")
        fascia = reference(declaration.get("fascia_id"), field+".fascia_id")
        if identity not in gutters or identity in findings or fascia not in eaves:
            fail(field, "unknown or duplicate gutter, or missing eave fascia")
        roof_start, roof_end, *_ = eaves[fascia]["vertices_mm"]
        fascia_axis = LineString([roof_start[:2], roof_end[:2]])
        gutter_axis = LineString(gutters[identity].points_mm)
        reach = gutters[identity].eave_offset_mm + GEOMETRY_EPSILON_MM
        if (not gutter_axis.is_simple
                or gutter_axis.difference(fascia_axis.buffer(reach)).length > GEOMETRY_EPSILON_MM):
            fail(field+".fascia_id", "gutter does not coincide with its fascia edge")
        bracket = reference(declaration["bracket_ref"], field+".bracket_ref")
        basis = reference(declaration["basis_ref"], field+".basis_ref")
        maximum_spacing = positive(declaration["maximum_spacing_mm"], field+".maximum_spacing_mm")
        maximum_end = positive(declaration["maximum_end_mm"], field+".maximum_end_mm")
        points = declaration["points_mm"]
        if not isinstance(points, list) or not 2 <= len(points) <= 512:
            fail(field+".points_mm", "expected two to 512 actual bracket positions")
        stations = []
        for position in points:
            if (not isinstance(position, list) or len(position) != 3 or any(
                    type(value) not in (int, float) or not math.isfinite(value) for value in position)):
                fail(field+".points_mm", "expected three finite coordinates in mm")
            point = Point(position[:2])
            if gutter_axis.distance(point) > reach or fascia_axis.distance(point) > GEOMETRY_EPSILON_MM:
                fail(field+".points_mm", "bracket position lies off the gutter and its fascia")
            fraction = fascia_axis.project(point, normalized=True)
            top = roof_start[2] + (roof_end[2] - roof_start[2]) * fraction
            if not top - trim["fascia_drop_mm"] - GEOMETRY_EPSILON_MM <= position[2] <= top + GEOMETRY_EPSILON_MM:
                fail(field+".points_mm", "bracket height lies outside its fascia face")
            stations.append(gutter_axis.project(point))
        stations.sort()
        spans = [b - a for a, b in zip(stations, stations[1:])]
        if min(spans) <= GEOMETRY_EPSILON_MM:
            fail(field+".points_mm", "duplicate fixing station")
        observed_spacing = max(spans)
        observed_end = max(stations[0], gutter_axis.length - stations[-1])
        if observed_spacing > maximum_spacing + GEOMETRY_EPSILON_MM:
            fail(field+".points_mm", "bracket spacing exceeds its declared product limit")
        if observed_end > maximum_end + GEOMETRY_EPSILON_MM:
            fail(field+".points_mm", "unsupported gutter end exceeds its declared product limit")
        findings[identity] = RoofGutterFixings(identity, fascia, trim["checksum"], bracket, basis, tuple(stations),
                                              maximum_spacing, maximum_end, observed_spacing, observed_end)
    if findings.keys() != gutters.keys():
        fail(path, "every source gutter needs its own bracket inventory")
    return tuple(findings[key] for key in sorted(findings))

def _xyz(value: object, path: str, fail: Callable[[str, str], NoReturn]) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3 or any(type(item) not in (int, float) for item in value):
        fail(path, "expected three finite coordinates in mm")
    try:
        x, y, z = map(float, value)
    except OverflowError:
        fail(path, "expected three finite coordinates in mm")
    if not all(math.isfinite(item) for item in (x, y, z)):
        fail(path, "expected three finite coordinates in mm")
    return x, y, z


def _validate_overflow(
    layout: RoofDrainageLayout, routes: list[dict[str, Any]], receivers: list[dict[str, Any]],
    grades: dict[str, RoofGutterGrade], primary_paths: dict[str, tuple[tuple[float, float, float], ...]],
    primary_receivers: dict[str, tuple[float, float, float]], gutter_flows: dict[str, list[float]], *,
    fail: Callable[[str, str], NoReturn], positive: Callable[[object, str], float],
    reference: Callable[[object, str], str],
) -> tuple[RoofOverflowCheck, ...]:
    """Check one independent, rated overflow path from each graded gutter."""
    path = "conveyance.overflow"
    if not grades or not primary_paths or not primary_receivers:
        fail(path, "graded gutters and physical primary drainage are required")
    secondary: dict[str, tuple[tuple[float, float, float], float, str]] = {}
    for index, row in enumerate(receivers):
        field = f"{path}_receivers[{index}]"
        if set(row) != {"id", "point_mm", "capacity_lpm", "basis_ref"}:
            fail(field, "expected an independently rated receiver with a connection point")
        identity = reference(row["id"], field+".id")
        point = _xyz(row["point_mm"], field+".point_mm", fail)
        if identity in secondary or identity in primary_receivers or any(
            math.dist(point, other) <= GEOMETRY_EPSILON_MM
            for other in (*primary_receivers.values(), *(record[0] for record in secondary.values()))
        ):
            fail(field, "overflow receiver must have a separate connection")
        secondary[identity] = (point, positive(row["capacity_lpm"], field+".capacity_lpm"),
                               reference(row["basis_ref"], field+".basis_ref"))

    gutters = {item.id: item for item in layout.gutters}
    outlets = {item.id: item for item in layout.outlets}
    primary_lines = []
    for points in primary_paths.values():
        xy = [point[:2] for point in points]
        primary_lines.append(Point(xy[0]) if len(set(xy)) == 1 else LineString(xy))
    used = set()
    findings = {}
    fields = {"gutter_id", "receiver_id", "points_mm", "maximum_water_z_mm", "required_head_mm",
              "capacity_lpm", "rating_ref"}
    for index, row in enumerate(routes):
        field = f"{path}_routes[{index}]"
        if set(row) != fields:
            fail(field, "expected a routed, rated overflow from one gutter to one receiver")
        gutter_id = reference(row["gutter_id"], field+".gutter_id")
        receiver_id = reference(row["receiver_id"], field+".receiver_id")
        if gutter_id not in gutters or gutter_id in findings or receiver_id not in secondary or receiver_id in used:
            fail(field, "each overflow needs its own actual gutter and receiver")
        target, receiver_capacity, receiver_basis = secondary[receiver_id]
        positions = row["points_mm"]
        if not isinstance(positions, list) or not 2 <= len(positions) <= 512:
            fail(field+".points_mm", "expected a bounded physical overflow route")
        points = tuple(_xyz(point, field+".points_mm", fail) for point in positions)
        if math.dist(points[-1], target) > GEOMETRY_EPSILON_MM:
            fail(field+".points_mm", "overflow does not reach its receiver")
        if any(b[2] >= a[2] for a, b in zip(points, points[1:])):
            fail(field+".points_mm", "overflow must fall continuously")
        xy = [point[:2] for point in points]
        route_axis = Point(xy[0]) if len(set(xy)) == 1 else LineString(xy)
        start = Point(points[0][:2])
        grade = grades[gutter_id]
        outlet = outlets[grade.outlet_id]
        gutter_axis = LineString(gutters[gutter_id].points_mm)
        distance = start.distance(Point(outlet.position_mm))
        if start.distance(gutter_axis) > GEOMETRY_EPSILON_MM or distance <= GEOMETRY_EPSILON_MM:
            fail(field+".points_mm", "overflow entrance must be on its gutter away from the primary outlet")
        if any(line.distance(start) <= GEOMETRY_EPSILON_MM
               or line.distance(Point(target[:2])) <= GEOMETRY_EPSILON_MM
               or line.intersection(route_axis).length > GEOMETRY_EPSILON_MM
               for line in primary_lines):
            fail(field+".points_mm", "overflow must not use the primary route's alignment or connections")
        invert_z = grade.outlet_z_mm + grade.slope * distance
        water_z = _xyz([0, 0, row["maximum_water_z_mm"]], field+".maximum_water_z_mm", fail)[2]
        required_head = positive(row["required_head_mm"], field+".required_head_mm")
        available_head = water_z - points[0][2]
        if points[0][2] <= invert_z or not math.isfinite(available_head) or available_head < required_head:
            fail(field, "overflow crest and rated head do not fit the declared gutter water level")
        capacity = min(positive(row["capacity_lpm"], field+".capacity_lpm"), receiver_capacity)
        try:
            flow = math.fsum(gutter_flows[gutter_id])
        except OverflowError:
            fail(field, "overflow design flow is outside finite range")
        findings[gutter_id] = RoofOverflowCheck(
            gutter_id, receiver_id, receiver_basis, reference(row["rating_ref"], field+".rating_ref"),
            points, available_head, required_head, capacity, flow,
        )
        used.add(receiver_id)
    if findings.keys() != gutters.keys() or used != secondary.keys():
        fail(path, "every gutter needs an overflow and every overflow receiver must be used")
    return tuple(findings[key] for key in sorted(findings))
