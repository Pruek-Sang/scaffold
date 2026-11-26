"""New-run gable framing candidates from actual roof faces and column heads.

Geometry only: sections/spacing are explicit unapproved profile inputs, not
structural, connection, bracing, cladding or drainage capacity certification.
"""
from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from itertools import pairwise
from typing import Any, NoReturn
from uuid import NAMESPACE_URL, uuid5

from shapely.geometry import MultiPolygon, Polygon, box

from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.generators.roof_bearing_model import (
    RoofBearing,
    validate_roof_bearings,
)
from app.services.generators.roof_structure_model import (
    RoofStructureLayout,
    validate_roof_structure_layout,
)

KEY = "roof_framing_draft_basis"
INPUT_SCHEMA = "scaffold.roof_framing_draft_input/1"
SCHEMA = "scaffold.roof_framing_draft/1"
MAX_MEMBERS = 256
EPS_MM = 1e-6
_BOUND = frozenset({"structure_layout", "structure_bearings", "member_calculations",
                    "member_calculation_report", "frame_analysis", "frame_analysis_report"})


def _fail(path: str, message: str) -> NoReturn:
    raise ValueError(f"NEEDS_ENGINEER_INPUT: ROOF_FRAMING_DRAFT:{path}: {message}")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _number(value: Any, path: str, *, positive: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(path, "finite numeric source required")
    try:
        result = float(value)
    except OverflowError:
        _fail(path, "finite numeric source required")
    if not math.isfinite(result) or (positive and result <= 0.):
        _fail(path, "positive finite numeric source required")
    return result


def _text(value: Any, path: str) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value.encode()) > 512 or any(ord(c) < 32 for c in value)):
        _fail(path, "nonempty source reference required")
    return value


def _profile(raw: Any) -> dict[str, Any]:
    fields = {"schema", "profile_id", "profile_version", "basis_ref", "max_frame_spacing_mm",
              "max_purlin_spacing_mm", "roof_clearance_mm", "seed_section"}
    if (not isinstance(raw, dict) or raw.get("schema") != INPUT_SCHEMA
            or not fields <= raw.keys() <= fields | {"gravity_analysis", "bearing_geometry", "station_layout"}):
        _fail("declaration.fields", "unsupported or missing profile fields")
    if "bearing_geometry" in raw and raw["bearing_geometry"] not in ("horizontal_eave_bottom_overlap", "fitted_assembly_plate_overlap"):
        _fail("bearing_geometry", "unsupported physical bearing geometry")
    if "station_layout" in raw and raw["station_layout"] != "subdivide_between_anchors":
        _fail("station_layout", "unsupported framing station layout")
    for field in ("profile_id", "profile_version", "basis_ref"):
        _text(raw[field], field)
    for field in ("max_frame_spacing_mm", "max_purlin_spacing_mm", "roof_clearance_mm"):
        _number(raw[field], field)
    section = raw["seed_section"]
    base_fields = {"kind", "width_mm", "depth_mm", "material", "basis_ref"}
    if not isinstance(section, dict):
        _fail("seed_section", "explicit candidate section required")
    hollow = section.get("kind") == "rectangular_hollow_catalog"
    if not hollow and section.get("kind") != "solid_rectangle":
        _fail("seed_section.kind", "unsupported candidate shape")
    catalog_fields = {"profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4"} if hollow else set()
    if set(section) != base_fields | catalog_fields:
        _fail("seed_section.fields", "unexpected or missing section properties")
    width = _number(section["width_mm"], "seed_section.width_mm")/1000
    depth = _number(section["depth_mm"], "seed_section.depth_mm")/1000
    for field in ("material", "basis_ref"):
        _text(section[field], f"seed_section.{field}")
    if hollow:
        _text(section["profile_id"], "seed_section.profile_id")
        area, iy, iz, torsion = (_number(section[k], "seed_section."+k)
                                for k in ("area_m2", "iy_m4", "iz_m4", "j_m4"))
        if area >= width*depth or iy > area*width**2/4 or iz > area*depth**2/4 or torsion > iy+iz:
            _fail("seed_section", "catalog properties exceed the declared hollow envelope")
    if "gravity_analysis" in raw:
        _validate_gravity_profile(raw["gravity_analysis"])
    return deepcopy(raw)


def _validate_gravity_profile(value: Any) -> None:
    fields = {"basis_ref", "material_basis_ref", "restraint_basis_ref", "section_basis_ref",
              "elastic_modulus_mpa", "poisson_ratio", "unit_weight_kn_m3", "torsion_m4",
              "projected_dead_kn_m2", "projected_live_kn_m2", "restraints", "combinations"}
    optional = {"vertical_contact_ratings_by_column", "contact_envelopes_by_column", "additional_vertical_pressures",
                "axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "connection_end_details",
                "rhs_member_stability_basis", "combination_ordering", "bending_end_releases_by_roof", "section_fit_by_roof",
                "joint_assessments_by_roof", "joint_rating_catalog", "joint_self_weight_by_roof",
                "physical_member_self_weight_by_roof", "assembly_seats_by_roof", "bearing_links_by_roof"}
    if not isinstance(value, dict) or set(value) - optional != fields:
        _fail("gravity_analysis", "explicit material, pressure, restraint and combination source required")
    if "joint_rating_catalog" in value:
        catalog = value["joint_rating_catalog"]
        if ("joint_assessments_by_roof" in value or not isinstance(catalog, list) or not 1 <= len(catalog) <= 256
                or any(not isinstance(item, str) for item in catalog) or len(set(catalog)) != len(catalog)):
            _fail("gravity_analysis.joint_rating_catalog", "one unambiguous list of issued rating schedules required")
    if "combination_ordering" in value and value["combination_ordering"] != "lexicographic":
        _fail("gravity_analysis.combination_ordering", "unsupported load factor ordering")
    for key in ("basis_ref", "material_basis_ref", "restraint_basis_ref", "section_basis_ref"):
        _text(value[key], key)
    for key in ("elastic_modulus_mpa", "unit_weight_kn_m3", "torsion_m4",
                "projected_dead_kn_m2", "projected_live_kn_m2"):
        _number(value[key], key)
    poisson = _number(value["poisson_ratio"], "poisson_ratio", positive=False)
    if not -1 < poisson < .5:
        _fail("poisson_ratio", "expected a stable isotropic material coefficient")
    restraints = value["restraints"]
    if (not isinstance(restraints, dict) or set(restraints) != {"DX", "DY", "DZ", "RX", "RY", "RZ"}
            or any(type(flag) is not bool for flag in restraints.values()) or not any(restraints.values())):
        _fail("gravity_analysis.restraints", "six explicit restraint flags required")
    combinations = value["combinations"]
    cases = {"SELF_WEIGHT", "COVERING_DEAD", "ROOF_LIVE"}
    if not isinstance(combinations, dict) or not 1 <= len(combinations) <= 32:
        _fail("gravity_analysis.combinations", "one or more explicit gravity combinations required")
    if "additional_vertical_pressures" in value:
        pressures = value["additional_vertical_pressures"]
        if not isinstance(pressures, dict) or not 1 <= len(pressures) <= 29:
            _fail("gravity_analysis.additional_vertical_pressures", "expected named, uniform projected-area loads")
        for case, row in pressures.items():
            _text(case, "additional_vertical_pressures.case")
            if case in cases or not isinstance(row, dict) or set(row) != {"upward_kn_m2", "basis_ref"}:
                _fail("gravity_analysis.additional_vertical_pressures", "expected a distinct case, signed pressure and basis")
            _text(row["basis_ref"], f"additional_vertical_pressures.{case}.basis_ref")
            if _number(row["upward_kn_m2"], f"additional_vertical_pressures.{case}.upward_kn_m2", positive=False) == 0:
                _fail(f"additional_vertical_pressures.{case}.upward_kn_m2", "declared load case requires nonzero pressure")
            cases.add(case)
    included = set()
    for name, factors in combinations.items():
        _text(name, "gravity_analysis.combinations")
        if not isinstance(factors, dict) or not factors or not factors.keys() <= cases:
            _fail("gravity_analysis.combinations", "combinations must reference declared gravity cases")
        for case, factor in factors.items():
            _number(factor, f"gravity_analysis.{name}.{case}")
            included.add(case)
    if included != cases:
        _fail("gravity_analysis.combinations", "each gravity case must appear in a combination")


def select_framing_declaration(roof: dict[str, Any], standard_rules: dict[str, Any]) -> dict[str, Any] | None:
    """Resolve a project-selected framing candidate against the run's standard profile."""
    direct = roof.get("framing_draft")
    selection = roof.get("framing_profile_id")
    if selection is None:
        return direct
    identity = _text(selection, "framing_profile_id")
    if direct is not None:
        _fail("framing_profile_id", "select a standard profile or declare framing directly")
    structural = standard_rules.get("structural")
    profiles = structural.get("roof_framing_profiles") if isinstance(structural, dict) else None
    if not isinstance(profiles, dict) or identity not in profiles:
        _fail("framing_profile_id", "candidate is missing from the selected run standard")
    from app.services.calculators.roof_framing_search import SCHEMA as SEARCH_SCHEMA
    from app.services.calculators.roof_framing_search import validate_search_declaration

    selected = profiles[identity]
    declaration = (validate_search_declaration(selected) if isinstance(selected, dict)
                   and selected.get("schema") == SEARCH_SCHEMA else _profile(selected))
    if declaration["profile_id"] != identity:
        _fail("framing_profile_id", "selected candidate and declared profile ID differ")
    return declaration


def _stations(low: float, high: float, spacing: float, extra: list[float]) -> list[float]:
    quotient = (high-low)/spacing
    if not math.isfinite(quotient) or quotient > MAX_MEMBERS:
        _fail("member_budget", "candidate spacing exceeds bounded inventory budget")
    count = max(1, math.ceil(quotient))
    stations = sorted([low, high, *extra, *(low+(high-low)*i/count for i in range(1, count))])
    result: list[float] = []
    for at in stations:
        if at < low-EPS_MM or at > high+EPS_MM:
            _fail("supports", "support coordinate lies outside the frozen roof")
        if result and at-result[-1] <= EPS_MM:
            if at != result[-1]:
                _fail("stations", "near-coincident source stations require explicit geometry resolution")
        else:
            result.append(at)
    return result


def _stations_between_anchors(low: float, high: float, spacing: float, anchors: list[float]) -> list[float]:
    """Subdivide each mandatory span instead of adding anchors to an independent grid."""
    required = _stations(low, high, high - low, anchors)
    stations = [required[0]]
    for first, last in pairwise(required):
        quotient = (last - first) / spacing
        if not math.isfinite(quotient) or quotient > MAX_MEMBERS:
            _fail("member_budget", "candidate spacing exceeds bounded inventory budget")
        count = max(1, math.ceil(quotient))
        if len(stations) + count > MAX_MEMBERS + 1:
            _fail("member_budget", "candidate stations exceed bounded inventory budget")
        stations.extend(first + (last - first) * i / count for i in range(1, count))
        stations.append(last)
    return stations


def _require_bearing_paths(structure: RoofStructureLayout, bearings: tuple[RoofBearing, ...]) -> None:
    """Verify endpoint connectivity from validated bearing members."""
    members_by_id = {member.id: member for member in structure.members}
    neighbors: dict[tuple[float, float, float], set[tuple[float, float, float]]] = {}
    for member in structure.members:
        neighbors.setdefault(member.start_mm, set()).add(member.end_mm)
        neighbors.setdefault(member.end_mm, set()).add(member.start_mm)
    pending: list[tuple[float, float, float]] = []
    for bearing in bearings:
        member = members_by_id[bearing.member_id]
        pending.extend((member.start_mm, member.end_mm))
    reachable: set[tuple[float, float, float]] = set()
    while pending:
        point = pending.pop()
        if point not in reachable:
            reachable.add(point)
            pending.extend(neighbors[point] - reachable)
    if reachable != neighbors.keys():
        _fail(structure.roof_plane_id + ".supports", "generated framing has members disconnected from all bearing heads")


def _build(snapshot: dict[str, Any], roof: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    owner = _text(roof.get("id"), "roof.id")
    props = roof.get("properties")
    if roof.get("design_run_id") is not None:
        _fail(owner, "cannot replace frozen run source")
    if roof.get("source") != "ai" or roof.get("status") != "preliminary":
        _fail(owner, "cannot replace protected roof source")
    if not isinstance(props, dict) or _BOUND.intersection(props):
        _fail(owner, "cannot replace geometry-bound member source")
    raw = props.get("solved_geometry") or {}
    try:
        solved = validate_frozen_roof_geometry(raw, [p[:2] for p in raw["boundary_mm"]])
    except (KeyError, TypeError, ValueError) as exc:
        _fail(owner, f"invalid frozen roof: {exc}")
    boundary = solved["boundary_mm"]
    cover = Polygon([p[:2] for p in boundary])
    if (solved["roof_family"] != "gable" or not cover.equals(box(*cover.bounds))
            or len(solved["faces"]) != 2 or len(solved["ridges"]) != 1):
        _fail(owner, "only a rectangular two-face gable has a framing recipe")
    x0, y0, x1, y1 = (float(value) for value in cover.bounds)
    xs, ys = [x0, x1], [y0, y1]
    ridge, = solved["ridges"]
    along_x = abs(ridge[1][0]-ridge[0][0]) > EPS_MM
    us, vs = (xs, ys) if along_x else (ys, xs)
    u0, u1 = us
    v0, v1 = vs
    mid = (v0+v1)/2
    slope = math.tan(math.radians(solved["inputs"]["slope_deg"]))

    def surface(v: float) -> float:
        return float(solved["eave_elevation_mm"])+min(v-v0, v1-v)*slope

    floor_id = _text(roof.get("floor_id"), owner+".floor_id")
    floors = [floor for floor in snapshot["floors"] if floor["id"] == floor_id]
    if len(floors) != 1:
        _fail(owner+".supports", "exactly one actual owning floor required")
    floor_level = _number(floors[0].get("level_z_m"), "floor.level_z_m", positive=False)*1000
    source_columns = snapshot["ancillary_geometry"]["columns"]
    columns = sorted((c for c in source_columns if c.get("floor_id") == floor_id),
                     key=lambda c: str(c.get("id", "")))
    if len(columns) < 4:
        diagnostic = ""
        floor_number = floors[0].get("floor_number")
        if isinstance(floor_number, int) and floor_number > 1 and "floor_plate_source" in floors[0]:
            from app.services.calculators.floor_plate_source import (
                validate_floor_plate_sources,
            )

            regions: dict[str, Polygon | MultiPolygon] = {}
            validate_floor_plate_sources(snapshot, net_regions=regions)
            lower_ids = {floor["id"] for floor in snapshot["floors"] if floor.get("floor_number") == floor_number - 1}
            lower_columns = [column for column in source_columns if column["floor_id"] in lower_ids]
            covered = 0
            for column in lower_columns:
                x, y = (_number(column.get(f"{axis}_m"), f"lower column {axis}", positive=False) for axis in ("x", "y"))
                half_width = _number(column.get("section_width_m"), "lower column width") / 2
                half_depth = _number(column.get("section_depth_m"), "lower column depth") / 2
                if regions[floor_id].covers(box(x-half_width, y-half_depth, x+half_width, y+half_depth)):
                    covered += 1
            diagnostic = (f"; upper net floor covers {covered} of {len(lower_columns)} "
                          "preceding-storey column footprints")
        _fail(owner+".supports", f"at least four actual owning-floor column heads required for floor {floor_id}; "
              f"found {len(columns)} of {len(source_columns)} source columns on that floor{diagnostic}")
    supports = []
    identities: set[str] = set()
    locations: set[tuple[float, float]] = set()
    transfer_geometry = []
    for column in sorted(columns, key=lambda c: str(c.get("id", ""))):
        if "roof_transfer_support" in (column.get("properties") or {}):
            from app.services.calculators.roof_support_candidates import (
                validate_declared_roof_transfer,
            )

            try:
                transfer_geometry.append(validate_declared_roof_transfer(snapshot, column))
            except (KeyError, TypeError, ValueError) as exc:
                _fail(owner + ".supports", str(exc))
        identity = _text(column.get("id"), "column.id")
        x, y = (_number(column.get(f"{axis}_m"), f"{identity}.{axis}_m", positive=False)*1000 for axis in ("x", "y"))
        top = floor_level+_number(column.get("height_m"), identity+".height_m")*1000
        for dimension in ("section_width_m", "section_depth_m"):
            _number(column.get(dimension), identity+"."+dimension)
        if identity in identities or (x, y) in locations:
            _fail(owner+".supports", "duplicate source column identity or centre")
        identities.add(identity)
        locations.add((x, y))
        u, v = (x, y) if along_x else (y, x)
        if not u0 <= u <= u1 or not v0 <= v <= v1:
            _fail(owner+".supports", "owning-floor support is outside the roof; explicit topology required")
        supports.append((identity, u, v, top))
    support_rows = sorted({s[2] for s in supports})
    if len(support_rows) != 2 or not support_rows[0] < mid < support_rows[1]:
        _fail(owner+".supports", "two opposite eave support rows required")
    left, right = support_rows
    if any(sum(s[2] == v for s in supports) < 2 for v in support_rows):
        _fail(owner+".supports", "each support row requires two actual column heads")
    if max(s[3] for s in supports)-min(s[3] for s in supports) > EPS_MM:
        _fail(owner+".supports", "unequal column head levels require a separate framing recipe")
    if abs(surface(left)-surface(right)) > EPS_MM:
        _fail(owner+".supports", "asymmetric support rows require explicit framing geometry")
    section = profile["seed_section"]
    depth, width = float(section["depth_mm"]), float(section["width_mm"])
    axis_level = supports[0][3]+depth/2
    offset = surface(left)-axis_level
    if offset < depth/2+profile["roof_clearance_mm"]-EPS_MM:
        _fail(owner+".clearance", "actual column heads/candidate depth leave insufficient roof clearance")
    stations = _stations_between_anchors if profile.get("station_layout") == "subdivide_between_anchors" else _stations
    u_stations = stations(u0, u1, profile["max_frame_spacing_mm"], [s[1] for s in supports])
    # Purlin spacing is measured on the sloping roof, not its plan projection.
    v_stations = sorted(set(stations(v0, mid, profile["max_purlin_spacing_mm"]*math.cos(math.radians(
        solved["inputs"]["slope_deg"])), [left])+stations(mid, v1, profile["max_purlin_spacing_mm"]*math.cos(
            math.radians(solved["inputs"]["slope_deg"])), [right])))
    predicted = len(u_stations)*(len(v_stations)-1)+(len(u_stations)-1)*len(v_stations)+len(u_stations)
    if predicted > MAX_MEMBERS:
        _fail(owner+".member_budget", f"{predicted} members exceed {MAX_MEMBERS} candidate budget")

    def point(u: float, v: float, *, tie: bool = False) -> list[float]:
        z = axis_level if tie or v in support_rows else surface(v)-offset
        return [u, v, z] if along_x else [v, u, z]

    members = []
    for u in u_stations:
        for first, last in pairwise(v_stations):
            members.append(("rafter", point(u, first), point(u, last)))
    for v in v_stations:
        for first, last in pairwise(u_stations):
            members.append(("eave_beam" if v in support_rows else "purlin", point(first, v), point(last, v)))
    for u in u_stations:
        members.append(("tie", point(u, left, tie=True), point(u, right, tie=True)))
    rows = []
    for role, start_point, end_point in members:
        identity = str(uuid5(NAMESPACE_URL, f"{SCHEMA}:{owner}:{role}:{_digest([start_point, end_point])}"))
        rows.append({"id": identity, "axis_mm": [start_point, end_point], "width_mm": width, "depth_mm": depth,
                     "material": section["material"], "evidence_ref": section["basis_ref"], "role": role})
    # A rating describes an already defined frame. Its selector must not
    # change the physical layout digest that the rating itself references.
    geometry_profile = profile
    gravity_source = profile.get("gravity_analysis", {})
    if {"joint_assessments_by_roof", "joint_rating_catalog"} & gravity_source.keys():
        geometry_profile = {**profile, "gravity_analysis": {k: v for k, v in gravity_source.items()
                            if k not in ("joint_assessments_by_roof", "joint_rating_catalog")}}
    layout = {"schema": "scaffold.roof_structure_layout/1", "units": "mm", "roof_plane_id": owner,
              "roof_geometry_sha256": solved["geometry_sha256"],
              "candidate_profile_sha256": _digest(geometry_profile),
              "source_ref": {"source_id": owner, "source_path": "properties.structure_layout"}, "members": rows}
    derived = {**deepcopy(roof), "vertices": [p[:2] for p in boundary]}
    if section["kind"] == "rectangular_hollow_catalog":
        layout["catalog_section"] = deepcopy(section)
    derived["properties"]["structure_layout"] = layout
    structure = validate_roof_structure_layout(derived)
    if structure is None:
        _fail(owner, "generated member inventory was not validated")
    from app.services.generators.roof_bearing_model import (
        ASSEMBLY_SEAT_METHOD,
        ASSEMBLY_SEAT_SCHEMA,
        HORIZONTAL_SEAT_METHOD,
        HORIZONTAL_SEAT_SCHEMA,
        fitted_assembly_seat_footprint,
        horizontal_seat_footprint,
    )

    composition = _bearing_composition(floor_id, floor_level, columns)
    physical = profile.get("bearing_geometry") == HORIZONTAL_SEAT_METHOD
    assembly = profile.get("bearing_geometry") == ASSEMBLY_SEAT_METHOD
    gravity = profile.get("gravity_analysis", {})
    fit = gravity.get("section_fit_by_roof", {}).get(owner)
    cuts = fit.get("cuts") if fit else None
    if physical and fit is not None and not isinstance(cuts, dict):
        _fail(owner+".supports", "physical eave seat requires its declared body cuts")
    seats = gravity.get("assembly_seats_by_roof", {}).get(owner)
    if assembly:
        if (not isinstance(seats,dict) or set(seats) != {row[0] for row in supports}
                or not isinstance(cuts,dict) or fit.get("schema") != "scaffold.roof_member_section_fit/2"):
            _fail(owner+".supports", "assembly seats and fitted cuts must cover every actual support")
    elif seats is not None:
        _fail(owner+".supports", "assembly seats require the fitted assembly bearing method")
    source_columns_mm = {column["id"]: column for column in composition["columns"]}
    eave_ids = {row["id"] for row in rows if row["role"] == "eave_beam"}
    bearings = []
    for identity, u, v, top in supports:
        at = point(u, v)
        candidates = [(m["id"], station) for m in rows for station in (0, 1) if m["axis_mm"][station] == at]
        if not candidates:
            _fail(owner+".supports", "column head lacks an explicit shared endpoint")
        footprint = None
        if assembly:
            if not isinstance(cuts, dict) or not isinstance(seats, dict):
                _fail(owner+".supports", "assembly seats and fitted cuts required")
            column = source_columns_mm[identity]
            member_id,station,footprint = fitted_assembly_seat_footprint(
                structure.members,eave_ids,(at[0],at[1],at[2]),
                (column["x_mm"],column["y_mm"],column["width_mm"],column["depth_mm"],top),
                cuts,seats[identity],
            )
        elif physical:
            column = source_columns_mm[identity]
            candidate = horizontal_seat_footprint(
                structure.members, eave_ids, (at[0], at[1], at[2]),
                (column["x_mm"], column["y_mm"], column["width_mm"], column["depth_mm"], top), cuts,
            )
            if candidate is None:
                _fail(owner+".supports", f"column {identity} has no horizontal eave seat overlap")
            member_id, station, footprint = candidate
        else:
            member_id, station = min(candidates)
        bearings.append({"id": str(uuid5(NAMESPACE_URL, f"{SCHEMA}:{owner}:bearing:{identity}")),
                         "column_id": identity, "member_id": member_id, "member_station": float(station),
                         "seat_below_axis_mm": depth/2, "evidence_ref": profile["basis_ref"],
                         **({"seat_footprint": footprint} if footprint is not None else {}),
                         **({"assembly_seat": deepcopy(seats[identity])} if assembly else {})})
    declared_bearings = {"schema": ASSEMBLY_SEAT_SCHEMA if assembly else
                         HORIZONTAL_SEAT_SCHEMA if physical else "scaffold.roof_structure_bearings/1",
                        "units": "mm", "roof_plane_id": owner,
                        "structure_layout_sha256": structure.layout_sha256, "bearings": bearings}
    derived["properties"]["structure_bearings"] = declared_bearings
    roof["properties"]["structure_layout"] = layout
    roof["properties"]["structure_bearings"] = declared_bearings
    if "gravity_analysis" in profile:
        tributaries = _roof_tributaries(roof, structure.layout_sha256)
        frame = _gravity_frame_input(roof, gravity, tributaries, section)
        roof["properties"]["frame_analysis"] = frame
        derived["properties"]["frame_analysis"] = frame
    validated_bearings = validate_roof_bearings(derived, structure, composition)
    _require_bearing_paths(structure, validated_bearings)
    length = math.fsum(math.dist(row["axis_mm"][0], row["axis_mm"][1]) for row in rows)/1000
    return {"roof_plane_id": owner, "member_count": len(rows), "bearing_count": len(bearings),
            "structure_layout_sha256": structure.layout_sha256, "source_columns_sha256": _digest(columns),
            "total_length_m": length, "candidate_volume_m3": (length*section["area_m2"] if "area_m2" in section else length*width*depth/1e6),
            "capacity_approval": False, "section_status": "unapproved_profile_candidate",
            "source_status": "derived_preliminary", "support_floor_id": floor_id,
            **({"transfer_geometry": transfer_geometry} if transfer_geometry else {}),
            "statement": "PRELIMINARY framing geometry only; loads, sections, stability, connections and drainage require design."}


def propose_roof_framing(snapshot: dict[str, Any], declaration: Any) -> dict[str, Any]:
    """Propose complete supported topology atomically; never mutate editable/old rows."""
    if KEY in snapshot:
        _fail("basis", "cannot rederive a frozen framing inventory")
    from app.services.calculators.roof_framing_search import SCHEMA as SEARCH_SCHEMA
    from app.services.calculators.roof_framing_search import search_roof_framing

    if isinstance(declaration, dict) and declaration.get("schema") == SEARCH_SCHEMA:
        return search_roof_framing(snapshot, declaration)
    profile = _profile(declaration)
    proposal = deepcopy(snapshot)
    roofs = proposal["ancillary_geometry"]["roof_planes"]
    if not roofs or len({r["id"] for r in roofs}) != len(roofs):
        _fail("roofs", "nonempty unique roof inventory required")
    gravity = profile.get("gravity_analysis", {})
    if "bending_end_releases_by_roof" in gravity:
        releases = gravity["bending_end_releases_by_roof"]
        if (not isinstance(releases, dict) or not releases
                or not releases.keys() <= {r["id"] for r in roofs}
                or any(not isinstance(rows, list) or not rows for rows in releases.values())):
            _fail("gravity_analysis.bending_end_releases_by_roof", "release lists must reference actual roof IDs")
    for field in ("section_fit_by_roof", "joint_assessments_by_roof", "joint_self_weight_by_roof",
                  "physical_member_self_weight_by_roof", "assembly_seats_by_roof", "bearing_links_by_roof"):
        if field not in gravity:
            continue
        by_roof = gravity[field]
        value_type = str if field == "joint_assessments_by_roof" else dict
        if (not isinstance(by_roof, dict) or not by_roof or not by_roof.keys() <= {r["id"] for r in roofs}
                or any(not isinstance(row, value_type) for row in by_roof.values())):
            _fail("gravity_analysis."+field, "declarations must reference actual roof IDs")
    parents = deepcopy(roofs)
    results = [_build(proposal, roof, profile) for roof in roofs]
    analyzed_spans = [
        tuple(sorted(transfer["lower_column_ids"]))
        for result in results for transfer in result.get("transfer_geometry", ())
        if "load_path" in transfer
    ]
    if len(analyzed_spans) != len(set(analyzed_spans)):
        _fail("supports", "a shared transfer beam requires combined loading in one physical model")
    body = {"schema": SCHEMA, "declaration": profile, "parents": parents, "roofs": results,
            "project_id": snapshot["project_id"], "spec_id": snapshot["spec_id"],
            "design_run_id": snapshot["design_run_id"], "source_status": "derived_preliminary",
            "capacity_approval": False}
    proposal[KEY] = {**body, "basis_sha256": _digest(body)}
    return proposal


def read_roof_framing_basis(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    from app.services.calculators.roof_drainage_draft import (
        without_verified_eave_drainage,
    )

    snapshot = without_verified_eave_drainage(snapshot)
    """Independently rebuild actual geometry/quantities, not just the receipt hash."""
    if KEY not in snapshot:
        return None
    basis = snapshot[KEY]
    if not isinstance(basis, dict) or basis.get("schema") != SCHEMA:
        _fail("basis", "invalid framing schema")
    if not isinstance(basis.get("parents"), list) or not isinstance(basis.get("declaration"), dict):
        _fail("basis", "missing framing source")
    source = deepcopy(snapshot)
    del source[KEY]
    source["ancillary_geometry"]["roof_planes"] = deepcopy(basis["parents"])
    declaration = basis["declaration"]
    if "candidate_search" in basis:
        search = basis["candidate_search"]
        if not isinstance(search, dict) or not isinstance(search.get("declaration"), dict):
            _fail("basis.candidate_search", "missing frozen candidate search declaration")
        declaration = search["declaration"]
    if "candidate_search" in basis and basis["candidate_search"].get("schema") == "scaffold.roof_framing_member_search_report/1":
        from app.services.calculators.roof_framing_search import search_roof_framing

        expected = search_roof_framing(source, declaration, legacy=True)
    else:
        expected = propose_roof_framing(source, declaration)
    if expected[KEY] != basis or expected["ancillary_geometry"]["roof_planes"] != snapshot["ancillary_geometry"]["roof_planes"]:
        _fail("basis", "frozen framing differs from current source/profile")
    return deepcopy(basis)

def projected_roof_tributaries(
    snapshot: dict[str, Any], verified_basis: dict[str, Any],
) -> list[dict[str, Any]]:
    """Allocate projected roof area to the verified draft's purlin and eave axes.

    A band is bounded by the midlines to adjacent parallel axes, with the
    outer edges clipped to the roof. The ridge member can receive two faces.
    """
    roofs = {row["id"]: row for row in snapshot["ancillary_geometry"]["roof_planes"]}
    return [_roof_tributaries(roofs[row["roof_plane_id"]], row["structure_layout_sha256"])
            for row in verified_basis["roofs"]]


def _roof_tributaries(roof: dict[str, Any], layout_sha256: str) -> dict[str, Any]:
    owner = roof["id"]
    props = roof["properties"]
    solved = props["solved_geometry"]
    ridge, = solved["ridges"]
    along_x = abs(ridge[1][0] - ridge[0][0]) > EPS_MM
    along, across = (0, 1) if along_x else (1, 0)
    faces = {face["id"]: Polygon([point[:2] for point in face["vertices_mm"]])
             for face in solved["faces"]}
    by_station: dict[float, list[dict[str, Any]]] = {}
    for member in props["structure_layout"]["members"]:
        if member["role"] in {"eave_beam", "purlin"}:
            station = float(member["axis_mm"][0][across])
            by_station.setdefault(station, []).append(member)
    stations = sorted(by_station)
    edges = [stations[0], *((a + b) / 2 for a, b in pairwise(stations)), stations[-1]]
    members = []
    assigned_by_face: dict[str, list[float]] = {identity: [] for identity in faces}
    for station, low, high in zip(stations, edges[:-1], edges[1:], strict=True):
        for member in by_station[station]:
            start, end = member["axis_mm"]
            a, b = sorted((start[along], end[along]))
            patch = box(a, low, b, high) if along_x else box(low, a, high, b)
            shares = {}
            for identity, face in faces.items():
                area = face.intersection(patch).area
                if area > 0:
                    shares[identity] = area / 1_000_000
                    assigned_by_face[identity].append(area)
            members.append({
                "member_id": member["id"],
                "projected_span_m": (b - a) / 1000,
                "face_areas_m2": shares,
                "projected_area_m2": math.fsum(shares.values()),
            })
    for identity, face in faces.items():
        if not math.isclose(math.fsum(assigned_by_face[identity]), face.area, abs_tol=1e-3, rel_tol=1e-12):
            _fail(owner + ".tributaries", f"incomplete projected area partition for face {identity}")
    return {
        "roof_plane_id": owner,
        "roof_geometry_sha256": solved["geometry_sha256"],
        "structure_layout_sha256": layout_sha256,
        "method": "projected_midway_bands_on_parallel_gable_axes",
        "face_areas_m2": {identity: face.area / 1_000_000 for identity, face in faces.items()},
        "members": members,
    }

def _gravity_frame_input(roof: dict[str, Any], gravity: dict[str, Any], tributaries: dict[str, Any],
                         section: dict[str, Any]) -> dict[str, Any]:
    from app.services.calculators.roof_frame_analysis import (
        CANONICAL_SCHEMA,
        DECLARED_BENDING_RELEASES,
        RIGID_AXIS_JOINTS,
    )
    from app.services.calculators.roof_frame_analysis import (
        SCHEMA as FRAME_SCHEMA,
    )

    props = roof["properties"]
    rows = props["structure_layout"]["members"]
    bearings = props["structure_bearings"]
    releases = gravity.get("bending_end_releases_by_roof", {}).get(roof["id"])
    section_fit = gravity.get("section_fit_by_roof", {}).get(roof["id"])
    joint_weight = gravity.get("joint_self_weight_by_roof", {}).get(roof["id"])
    physical_weight = gravity.get("physical_member_self_weight_by_roof", {}).get(roof["id"])
    if physical_weight is not None and (section_fit is None or physical_weight.get("case") != "SELF_WEIGHT"):
        _fail("gravity_analysis.physical_member_self_weight_by_roof", "fitted-face section and SELF_WEIGHT load case required")
    if joint_weight is not None and (section_fit is None or joint_weight.get("case") != "SELF_WEIGHT"):
        _fail("gravity_analysis.joint_self_weight_by_roof", "fitted-face section and SELF_WEIGHT load case required")
    canonical_order = (gravity.get("combination_ordering") == "lexicographic"
                       or "contact_envelopes_by_column" in gravity or releases is not None or section_fit is not None)
    weights = {"COVERING_DEAD": gravity["projected_dead_kn_m2"], "ROOF_LIVE": gravity["projected_live_kn_m2"]}
    additional = gravity.get("additional_vertical_pressures", {})
    for case in sorted(additional) if canonical_order else additional:
        # append_load takes a downward-positive rate and writes global FZ.
        weights[case] = -additional[case]["upward_kn_m2"]
    loads = []

    def append_load(member_id: str, case: str, rate: float) -> None:
        loads.append({"id": f"{member_id}:{case}", "member_id": member_id, "case": case, "direction": "FZ",
                      "w1_kn_m": -rate, "w2_kn_m": -rate})

    frame_section = {"kind": "solid_rectangle", "j_m4": gravity["torsion_m4"], "basis_ref": gravity["section_basis_ref"]}
    section_area_m2 = section["width_mm"] * section["depth_mm"] / 1_000_000
    if section["kind"] == "rectangular_hollow_catalog":
        if section["j_m4"] != gravity["torsion_m4"]:
            _fail("gravity_analysis.torsion_m4", "torsion differs from the selected catalog profile")
        frame_section = {key: section[key] for key in ("profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4", "basis_ref")}
        frame_section["kind"] = "declared_catalog"
        section_area_m2 = section["area_m2"]
    if physical_weight is None:
        for row in rows:
            append_load(row["id"], "SELF_WEIGHT", section_area_m2 * gravity["unit_weight_kn_m3"])
    for row in tributaries["members"]:
        width_m = row["projected_area_m2"] / row["projected_span_m"]
        for case, pressure in weights.items():
            append_load(row["member_id"], case, width_m * pressure)

    supports = [{"bearing_id": row["id"], "restraints": gravity["restraints"]} for row in bearings["bearings"]]
    links = gravity.get("bearing_links_by_roof", {}).get(roof["id"])
    if links is not None:
        from app.services.generators.roof_bearing_model import ASSEMBLY_SEAT_SCHEMA

        if (bearings["schema"] != ASSEMBLY_SEAT_SCHEMA or physical_weight is None or joint_weight is None
                or not isinstance(links,dict) or set(links) != {row["column_id"] for row in bearings["bearings"]}
                or any(not isinstance(link,dict) for link in links.values())):
            _fail("gravity_analysis.bearing_links_by_roof",
                  "explicit link for every actual fitted plate and assembly weight source required")
        for support, bearing in zip(supports, bearings["bearings"], strict=True):
            support["bearing_link"] = deepcopy(links[bearing["column_id"]])
    if "vertical_contact_ratings_by_column" in gravity:
        ratings = gravity["vertical_contact_ratings_by_column"]
        if not isinstance(ratings, dict) or set(ratings) != {row["column_id"] for row in bearings["bearings"]}:
            _fail("gravity_analysis.vertical_contact_ratings_by_column", "ratings must match every actual bearing column")
        for support, bearing in zip(supports, bearings["bearings"], strict=True):
            support["vertical_contact_rating"] = deepcopy(ratings[bearing["column_id"]])
    if "contact_envelopes_by_column" in gravity:
        envelopes = gravity["contact_envelopes_by_column"]
        if not isinstance(envelopes, dict) or set(envelopes) != {row["column_id"] for row in bearings["bearings"]}:
            _fail("gravity_analysis.contact_envelopes_by_column", "envelopes must match every actual bearing column")
        for support, bearing in zip(supports, bearings["bearings"], strict=True):
            support["contact_envelope"] = deepcopy(envelopes[bearing["column_id"]])
    frame = {
        "schema": CANONICAL_SCHEMA if canonical_order else FRAME_SCHEMA, "roof_plane_id": roof["id"],
        "structure_layout_sha256": tributaries["structure_layout_sha256"],
        "bearing_source_sha256": _digest(bearings),
        "units": {"geometry": "mm", "forces": "kN", "line_loads": "kN/m", "modulus": "MPa"},
        "joint_model": DECLARED_BENDING_RELEASES if releases is not None else RIGID_AXIS_JOINTS,
        "basis_ref": _text(f'{gravity["basis_ref"]} | restraints: {gravity["restraint_basis_ref"]}', "frame.basis_ref"),
        "members": [
            {"member_id": row["id"], "material": row["material"], "E_mpa": gravity["elastic_modulus_mpa"],
             "nu": gravity["poisson_ratio"], "density_kn_m3": gravity["unit_weight_kn_m3"],
             "material_basis_ref": gravity["material_basis_ref"],
             "section": deepcopy(frame_section),
             **{key: deepcopy(gravity[key]) for key in ("axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "rhs_member_stability_basis") if key in gravity}}
            for row in rows
        ],
        "supports": supports,
        **({"connection_end_details": deepcopy(gravity["connection_end_details"])} if "connection_end_details" in gravity else {}),
        **({"bending_end_releases": deepcopy(releases)} if releases is not None else {}),
        **({"section_fit": deepcopy(section_fit)} if section_fit is not None else {}),
        **({"joint_self_weight": deepcopy(joint_weight)} if joint_weight is not None else {}),
        **({"physical_member_self_weight": deepcopy(physical_weight)} if physical_weight is not None else {}),
        **({"joint_assessment": deepcopy(gravity["joint_assessments_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("joint_assessments_by_roof", {}) else {}),
        "load_cases": ["SELF_WEIGHT", *weights], "load_combinations": gravity["combinations"], "member_loads": loads,
    }
    if "joint_rating_catalog" in gravity:
        from app.services.calculators.roof_fitted_joints import select_joint_rating

        selected = select_joint_rating(frame, gravity["joint_rating_catalog"])
        if selected is not None:
            frame["joint_assessment"] = selected
    return frame

def _bearing_composition(floor_id: str, level_mm: float, columns: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "floors": [{"floor_id": floor_id, "level_z_mm": level_mm}],
        "columns": [
            {"id": row["id"], "floor_id": floor_id, "x_mm": float(row["x_m"]) * 1000,
             "y_mm": float(row["y_m"]) * 1000, "width_mm": float(row["section_width_m"]) * 1000,
             "depth_mm": float(row["section_depth_m"]) * 1000, "height_mm": float(row["height_m"]) * 1000}
            for row in columns
        ],
    }


def calculate_draft_gravity_reactions(snapshot: dict[str, Any], basis: dict[str, Any]) -> dict[str, Any]:
    """Compute demands from the frame input already verified against the draft."""
    if "gravity_analysis" not in basis["declaration"]:
        return {}
    from app.services.calculators.roof_frame_analysis import (
        validate_roof_frame_analysis,
    )

    ancillary = snapshot["ancillary_geometry"]
    floors = {row["id"]: row for row in snapshot["floors"]}
    reports = {}
    for roof in ancillary["roof_planes"]:
        floor_id = roof["floor_id"]
        columns = [row for row in ancillary["columns"] if row["floor_id"] == floor_id]
        composition = _bearing_composition(floor_id, float(floors[floor_id]["level_z_m"]) * 1000, columns)
        props = roof["properties"]
        plane = {**roof, "vertices": [point[:2] for point in props["solved_geometry"]["boundary_mm"]]}
        reports[roof["id"]] = validate_roof_frame_analysis(plane, composition)
    return reports

def calculate_draft_transfer_demands(
    snapshot: dict[str, Any], framing: dict[str, Any], gravity: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    """Follow analyzed roof contacts to lower columns on declared transfer load paths."""
    if not gravity:
        return {}
    from app.services.calculators.roof_support_candidates import transfer_column_demands

    columns = {row["id"]: row for row in snapshot["ancillary_geometry"]["columns"]}
    combinations = framing["declaration"]["gravity_analysis"]["combinations"]
    results = {}
    for roof in framing["roofs"]:
        roof_id = roof["roof_plane_id"]
        transfers = [
            transfer_column_demands(row, columns[row["upper_column_id"]], gravity[roof_id], combinations)
            for row in roof.get("transfer_geometry", ()) if "load_path" in row
        ]
        if transfers:
            results[roof_id] = transfers
    return results
