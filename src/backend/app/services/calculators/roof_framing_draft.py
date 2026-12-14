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
from app.services.calculators.roof_normal_pressure_transfer import INSET_SCHEMAS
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


_MEMBER_METHODS = ("axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "rhs_member_stability_basis")


def _validate_candidate_section(section: Any, path: str) -> None:
    base_fields = {"kind", "width_mm", "depth_mm", "material", "basis_ref"}
    if not isinstance(section, dict):
        _fail(path, "explicit candidate section required")
    hollow = section.get("kind") == "rectangular_hollow_catalog"
    if not hollow and section.get("kind") != "solid_rectangle":
        _fail(path+".kind", "unsupported candidate shape")
    catalog_fields = {"profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4"} if hollow else set()
    if set(section) != base_fields | catalog_fields:
        _fail(path+".fields", "unexpected or missing section properties")
    width = _number(section["width_mm"], path+".width_mm")/1000
    depth = _number(section["depth_mm"], path+".depth_mm")/1000
    for field in ("material", "basis_ref"):
        _text(section[field], f"{path}.{field}")
    if hollow:
        _text(section["profile_id"], path+".profile_id")
        area, iy, iz, torsion = (_number(section[k], path+"."+k)
                                for k in ("area_m2", "iy_m4", "iz_m4", "j_m4"))
        if area >= width*depth or iy > area*width**2/4 or iz > area*depth**2/4 or torsion > iy+iz:
            _fail(path, "catalog properties exceed the declared hollow envelope")


def _profile(raw: Any) -> dict[str, Any]:
    fields = {"schema", "profile_id", "profile_version", "basis_ref", "max_frame_spacing_mm",
              "max_purlin_spacing_mm", "roof_clearance_mm", "seed_section"}
    if (not isinstance(raw, dict) or raw.get("schema") != INPUT_SCHEMA
            or not fields <= raw.keys() <= fields | {"gravity_analysis", "bearing_geometry", "station_layout", "member_sections_by_role", "edge_axis_inset_mm", "frame_axis_lift_mm"}):
        _fail("declaration.fields", "unsupported or missing profile fields")
    if "bearing_geometry" in raw and raw["bearing_geometry"] not in ("horizontal_eave_bottom_overlap", "fitted_assembly_plate_overlap"):
        _fail("bearing_geometry", "unsupported physical bearing geometry")
    if "station_layout" in raw and raw["station_layout"] != "subdivide_between_anchors":
        _fail("station_layout", "unsupported framing station layout")
    for field in ("profile_id", "profile_version", "basis_ref"):
        _text(raw[field], field)
    for field in ("max_frame_spacing_mm", "max_purlin_spacing_mm", "roof_clearance_mm"):
        _number(raw[field], field)
    if "edge_axis_inset_mm" in raw:
        inset = _number(raw["edge_axis_inset_mm"], "edge_axis_inset_mm")
        if not 25. <= inset <= 300. or raw.get("station_layout") != "subdivide_between_anchors":
            _fail("edge_axis_inset_mm", "bounded explicit inset and anchor-subdivision layout required")
        if "gravity_analysis" in raw:
            g = raw["gravity_analysis"]
            if not isinstance(g, dict) or not g.get("all_receiver_hubs_by_roof") or not g.get("normal_pressure_transfer_by_roof"):
                _fail("edge_axis_inset_mm", "complete fitted receiver geometry and surface load transfer required")
    if "frame_axis_lift_mm" in raw:
        lift = _number(raw["frame_axis_lift_mm"], "frame_axis_lift_mm")
        if not 150. <= lift <= 350. or "edge_axis_inset_mm" not in raw:
            _fail("frame_axis_lift_mm", "bounded inset fitted raised frame required")
        if "gravity_analysis" in raw:
            g = raw["gravity_analysis"]
            if (raw.get("bearing_geometry") != "fitted_assembly_plate_overlap"
                    or not g.get("all_receiver_hubs_by_roof")
                    or not g.get("assembly_seats_by_roof")
                    or any(s.get("schema") != "scaffold.roof_fitted_assembly_seat/4"
                           for seats in g["assembly_seats_by_roof"].values() for s in seats.values())):
                _fail("frame_axis_lift_mm", "complete raised seats and actual receiver source required")
    section = raw["seed_section"]
    _validate_candidate_section(section, "seed_section")
    if "member_sections_by_role" in raw:
        path = "member_sections_by_role"
        overrides = raw[path]
        gravity = raw.get("gravity_analysis")
        deep_eave = (raw.get("bearing_geometry") == "fitted_assembly_plate_overlap"
                     and "edge_axis_inset_mm" in raw and isinstance(gravity, dict)
                     and bool(gravity.get("all_receiver_hubs_by_roof")))
        roles = {"rafter", "purlin", "tie"} | ({"eave_beam"} if deep_eave else set())
        if (section["kind"] != "rectangular_hollow_catalog"
                or raw.get("bearing_geometry") not in ("horizontal_eave_bottom_overlap", "fitted_assembly_plate_overlap")
                or not isinstance(gravity, dict) or not set(_MEMBER_METHODS) <= gravity.keys()
                or not isinstance(overrides, dict) or not overrides
                or not overrides.keys() <= roles):
            _fail(path, "catalog seed eave, explicit seat, member methods and supported non-eave roles required")
        for role, row in overrides.items():
            field = path+"."+role
            if not isinstance(row, dict) or set(row) != {"section", *_MEMBER_METHODS}:
                _fail(field, "section and all four member methods required")
            chosen = row["section"]
            _validate_candidate_section(chosen, field+".section")
            if (chosen["kind"] != "rectangular_hollow_catalog" or chosen["material"] != section["material"]
                    or (chosen["depth_mm"] > section["depth_mm"]
                        and not (deep_eave and role == "eave_beam"
                                 and chosen["depth_mm"] <= 2*section["depth_mm"]))):
                _fail(field, "same catalog material and depth within the seed-axis clearance required")
            if role == "eave_beam" and (not section["width_mm"] <= chosen["width_mm"] <= 2*section["width_mm"]
                                      or chosen["depth_mm"] < section["depth_mm"]):
                _fail(field, "bounded enlarged eave and actual receiver refit required")
            for method in _MEMBER_METHODS:
                rating = row[method]
                if (not isinstance(rating, dict) or rating.get("profile_id") != chosen["profile_id"]
                        or rating.get("material") != chosen["material"]):
                    _fail(field+"."+method, "rating must match the chosen catalog section and grade")
            if "linear_interaction_basis_ref" not in row["section_bending_rating"]:
                _fail(field, "combined member resistance method required")
    if "gravity_analysis" in raw:
        _validate_gravity_profile(raw["gravity_analysis"])
    return deepcopy(raw)


def validate_contact_stiffness(value: Any, restraints: dict[str, bool], field: str) -> dict[str, float]:
    """Declared bilateral uncoupled stiffness at the actual plate top.

    Translational kN/m, rotational kNm/rad. A finite spring replaces,
    never parallels, a fixed restraint. No implied coupled or unilateral
    contact law, verified restraint, or construction qualification.
    """
    if (not isinstance(value, dict) or set(value) != {"schema", "basis_ref", "stiffness"}
            or value["schema"] != "scaffold.roof_diagonal_contact_stiffness/1"):
        _fail(field, "explicit diagonal contact stiffness and basis required")
    _text(value["basis_ref"], field+".basis_ref")
    entries = value["stiffness"]
    if (not isinstance(entries, dict) or not entries or not entries.keys() <= restraints.keys()
            or any(restraints[key] for key in entries)):
        _fail(field, "spring DOFs must be distinct from fixed restraints")
    result = {key: _number(v, field+"."+key) for key, v in sorted(entries.items())}
    if any(not 1.e-3 <= v <= 1.e9 for v in result.values()):
        _fail(field, "stiffness outside bounded numerical domain")
    return result


def _validate_gravity_profile(value: Any) -> None:
    fields = {"basis_ref", "material_basis_ref", "restraint_basis_ref", "section_basis_ref",
              "elastic_modulus_mpa", "poisson_ratio", "unit_weight_kn_m3", "torsion_m4",
              "projected_dead_kn_m2", "projected_live_kn_m2", "restraints", "combinations"}
    optional = {"vertical_contact_ratings_by_column", "contact_envelopes_by_column",
                "contact_qualification_catalog", "additional_vertical_pressures",
                "axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "connection_end_details",
                "rhs_member_stability_basis", "combination_ordering", "bending_end_releases_by_roof", "section_fit_by_roof",
                "joint_assessments_by_roof", "joint_rating_catalog", "joint_qualification_catalog", "joint_self_weight_by_roof",
                "physical_member_self_weight_by_roof", "assembly_seats_by_roof", "bearing_links_by_roof",
                "relative_deflection_diagnostics", "normal_pressure_transfer_by_roof", "cut_end_load_transfer", "coupled_plate_contacts",
                "solid_bearing_hubs_by_roof", "all_receiver_hubs_by_roof", "multiport_joint_stiffness_by_roof",
                "multiport_qualification_catalog", "calculated_local_interface_resistance",
                "level2_assembly_evidence_by_roof"}
    individual_restraints = isinstance(value, dict) and "bearing_restraints_by_roof" in value
    if individual_restraints:
        fields.remove("restraints")
        fields.add("bearing_restraints_by_roof")
    if not isinstance(value, dict) or set(value) - optional != fields:
        _fail("gravity_analysis", "explicit material, pressure, restraint and combination source required")
    if "cut_end_load_transfer" in value:
        from app.services.calculators.roof_cut_end_load_transfer import validate_cut_end_load_transfer

        validate_cut_end_load_transfer(value["cut_end_load_transfer"])
    if "relative_deflection_diagnostics" in value:
        diagnostic = value["relative_deflection_diagnostics"]
        from app.services.calculators.roof_thai_sls import validate_request

        validate_request(diagnostic, value["combinations"])
        _text(diagnostic["basis_ref"], "gravity_analysis.relative_deflection_diagnostics.basis_ref")
    if "calculated_local_interface_resistance" in value:
        from app.services.calculators.roof_calculated_local_resistance import validate_policy

        validate_policy(value["calculated_local_interface_resistance"])
    if "level2_assembly_evidence_by_roof" in value:
        from app.services.calculators.roof_level2_assembly_evidence import validate_evidence_input

        l2_map = value["level2_assembly_evidence_by_roof"]
        if not isinstance(l2_map, dict) or not l2_map:
            _fail("gravity_analysis.level2_assembly_evidence_by_roof", "nonempty roof evidence map required")
        for l2_row in l2_map.values():
            validate_evidence_input(l2_row)
    if "multiport_qualification_catalog" in value:
        from app.services.calculators.roof_multiport_qualification import validate_catalog

        validate_catalog(value["multiport_qualification_catalog"])
        if (not value.get("multiport_joint_stiffness_by_roof")
                or {"joint_assessments_by_roof","joint_rating_catalog","joint_qualification_catalog",
                    "contact_qualification_catalog","contact_envelopes_by_column",
                    "vertical_contact_ratings_by_column"} & value.keys()):
            _fail("gravity_analysis.multiport_qualification_catalog",
                  "physical multiport matrices and no legacy rating selectors required")
    if "contact_qualification_catalog" in value:
        catalog = value["contact_qualification_catalog"]
        if ("contact_envelopes_by_column" in value or not isinstance(catalog, list)
                or not 1 <= len(catalog) <= 256 or any(not isinstance(item, str) for item in catalog)
                or len(set(catalog)) != len(catalog)):
            _fail("gravity_analysis.contact_qualification_catalog",
                  "one unambiguous list of issued contact qualifications required")
    if "joint_qualification_catalog" in value:
        catalog = value["joint_qualification_catalog"]
        if ({"joint_rating_catalog", "joint_assessments_by_roof"} & value.keys()
                or not isinstance(catalog, list) or not 1 <= len(catalog) <= 256
                or any(not isinstance(item, str) for item in catalog) or len(set(catalog)) != len(catalog)):
            _fail("gravity_analysis.joint_qualification_catalog", "one unambiguous list of issued qualification records required")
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
    def validate_restraints(restraints: Any, field: str, *, has_springs: bool = False) -> None:
        if (not isinstance(restraints, dict) or set(restraints) != {"DX", "DY", "DZ", "RX", "RY", "RZ"}
                or any(type(flag) is not bool for flag in restraints.values())
                or not (any(restraints.values()) or has_springs)):
            _fail(field, "six explicit restraint flags required")

    if individual_restraints:
        by_roof = value["bearing_restraints_by_roof"]
        field = "gravity_analysis.bearing_restraints_by_roof"
        if (not isinstance(by_roof, dict) or not by_roof
                or not isinstance(value.get("bearing_links_by_roof"), dict)
                or by_roof.keys() != value["bearing_links_by_roof"].keys()):
            _fail(field, "explicit restraint and physical link source for every actual roof required")
        for roof_id, by_column in by_roof.items():
            _text(roof_id, field+".roof_id")
            if not isinstance(by_column, dict) or not by_column:
                _fail(field, "explicit per-column restraints required")
            for column_id, row in by_column.items():
                _text(column_id, field+".column_id")
                if not isinstance(row, dict) or set(row) - {"contact_stiffness"} != {"basis_ref", "restraints"}:
                    _fail(field, "restraint basis and six explicit flags required")
                _text(row["basis_ref"], field+".basis_ref")
                validate_restraints(row["restraints"], field+".restraints",
                                    has_springs="contact_stiffness" in row)
                if "contact_stiffness" in row:
                    validate_contact_stiffness(row["contact_stiffness"], row["restraints"],
                                               field+".contact_stiffness")
    else:
        validate_restraints(value["restraints"], "gravity_analysis.restraints")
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
    if "normal_pressure_transfer_by_roof" in value:
        from app.services.calculators.roof_normal_pressure_transfer import pressure_case_names

        field = "gravity_analysis.normal_pressure_transfer_by_roof"
        by_roof = value["normal_pressure_transfer_by_roof"]
        if not isinstance(by_roof, dict) or not by_roof:
            _fail(field, "explicit source for every actual roof required")
        named = None
        for roof_id, declaration in by_roof.items():
            _text(roof_id, field+".roof_id")
            current = pressure_case_names(declaration)
            if declaration["schema"] in INSET_SCHEMAS:
                projected = {"COVERING_DEAD": -value["projected_dead_kn_m2"],
                             "ROOF_LIVE": -value["projected_live_kn_m2"],
                             **{k: row["upward_kn_m2"] for k, row in value.get("additional_vertical_pressures", {}).items()}}
                if declaration["projected_vertical_kn_m2_by_case"] != projected:
                    _fail(field, "projected attachment pressures must exactly match the declared gravity source")
                current -= set(projected)
            if named is not None and named != current:
                _fail(field, "same distinct pressure case inventory on every roof required")
            named = current
        assert named is not None
        if named & cases or len(named | cases) > 32:
            _fail(field, "distinct bounded pressure case inventory required")
        cases.update(named)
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


def select_framing_declaration(roof: dict[str, Any], standard_rules: dict[str, Any],
                               *, residential_2f: bool = False) -> dict[str, Any] | None:
    """Resolve explicit input first, then a registered residential default.

    A default must be a real run-standard candidate, never a copied fixture.
    Old callers and standards without a registered candidate are unchanged.
    """
    direct = roof.get("framing_draft")
    selection = roof.get("framing_profile_id")
    if selection is None:
        if direct is not None or not residential_2f:
            return direct
        structural=standard_rules.get("structural")
        selection=structural.get("residential_2f_default_framing_profile_id") if isinstance(structural,dict) else None
        if selection is None:
            return None
    identity = _text(selection, "framing_profile_id")
    if direct is not None:
        _fail("framing_profile_id", "select a standard profile or declare framing directly")
    structural = standard_rules.get("structural")
    profiles = structural.get("roof_framing_profiles") if isinstance(structural, dict) else None
    if not isinstance(profiles, dict) or identity not in profiles:
        _fail("framing_profile_id", "candidate is missing from the selected run standard")
    from app.services.calculators.roof_framing_search import SEARCH_SCHEMAS
    from app.services.calculators.roof_framing_search import validate_search_declaration

    selected = profiles[identity]
    declaration = (validate_search_declaration(selected) if isinstance(selected, dict)
                   and selected.get("schema") in SEARCH_SCHEMAS else _profile(selected))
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
    lift = profile.get("frame_axis_lift_mm", 0.)
    axis_level = supports[0][3]+depth/2+lift
    offset = surface(left)-axis_level
    if offset < depth/2+profile["roof_clearance_mm"]-EPS_MM:
        available = surface(left) - supports[0][3]
        required = depth + lift + profile["roof_clearance_mm"]
        _fail(
            owner + ".clearance",
            "actual column heads/candidate depth leave insufficient roof clearance "
            f"(roof {surface(left):.3f} mm, head {supports[0][3]:.3f} mm, "
            f"available {available:.3f} mm, required {required:.3f} mm, "
            f"shortfall {required - available:.3f} mm)",
        )
    stations = _stations_between_anchors if profile.get("station_layout") == "subdivide_between_anchors" else _stations
    inset = profile.get("edge_axis_inset_mm", 0.)
    if inset and (u0+inset >= u1-inset or not v0+inset < left < right < v1-inset
                  or any(not u0+inset < s[1] < u1-inset for s in supports)):
        _fail(owner+".supports", "inset consumes actual support spans")
    if inset and "gravity_analysis" in profile:
        g = profile["gravity_analysis"]
        if (owner not in g.get("all_receiver_hubs_by_roof", {})
                or g.get("normal_pressure_transfer_by_roof", {}).get(owner, {}).get("schema")
                not in INSET_SCHEMAS):
            _fail(owner+".supports", "complete inset receiver and projected surface source required")
    u_stations = stations(u0, u1, profile["max_frame_spacing_mm"], [s[1] for s in supports])
    # Purlin spacing is measured on the sloping roof, not its plan projection.
    v_stations = sorted(set(stations(v0, mid, profile["max_purlin_spacing_mm"]*math.cos(math.radians(
        solved["inputs"]["slope_deg"])), [left])+stations(mid, v1, profile["max_purlin_spacing_mm"]*math.cos(
            math.radians(solved["inputs"]["slope_deg"])), [right])))
    if inset:
        # Preserve the actual interior station topology and shorten only
        # exterior spans. Re-subdivision would silently discard roof rows.
        u_stations[0] += inset
        u_stations[-1] -= inset
        v_stations[0] += inset
        v_stations[-1] -= inset
        if any(b-a <= EPS_MM for stations_ in (u_stations, v_stations)
               for a, b in pairwise(stations_)):
            _fail(owner+".supports", "inset consumes an exterior member span")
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
    overrides = profile.get("member_sections_by_role", {})
    catalog_by_member = {}
    for role, start_point, end_point in members:
        identity = str(uuid5(NAMESPACE_URL, f"{SCHEMA}:{owner}:{role}:{_digest([start_point, end_point])}"))
        chosen = overrides.get(role, {}).get("section", section)
        rows.append({"id": identity, "axis_mm": [start_point, end_point],
                     "width_mm": float(chosen["width_mm"]), "depth_mm": float(chosen["depth_mm"]),
                     "material": chosen["material"], "evidence_ref": chosen["basis_ref"], "role": role})
        if overrides:
            catalog_by_member[identity] = deepcopy(chosen)
    # A rating describes an already defined frame. Its selector must not
    # change the physical layout digest that the rating itself references.
    geometry_profile = profile
    gravity_source = profile.get("gravity_analysis", {})
    from app.services.calculators.roof_contact_qualification import is_qualification_selector

    excluded = {"joint_assessments_by_roof", "joint_rating_catalog", "contact_qualification_catalog",
                "joint_qualification_catalog", "multiport_qualification_catalog"}
    envelopes = gravity_source.get("contact_envelopes_by_column")
    if isinstance(envelopes, dict) and envelopes and all(map(is_qualification_selector, envelopes.values())):
        excluded.add("contact_envelopes_by_column")
    if excluded & gravity_source.keys():
        geometry_profile = {**profile, "gravity_analysis": {k: v for k, v in gravity_source.items()
                            if k not in excluded}}
    layout = {"schema": "scaffold.roof_structure_layout/1", "units": "mm", "roof_plane_id": owner,
              "roof_geometry_sha256": solved["geometry_sha256"],
              "candidate_profile_sha256": _digest(geometry_profile),
              "source_ref": {"source_id": owner, "source_path": "properties.structure_layout"}, "members": rows}
    if inset:
        layout["edge_axis_inset_mm"] = inset
    if lift:
        layout["frame_axis_lift_mm"] = lift
    derived = {**deepcopy(roof), "vertices": [p[:2] for p in boundary]}
    if overrides:
        layout["catalog_sections_by_member"] = catalog_by_member
    elif section["kind"] == "rectangular_hollow_catalog":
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
                cuts,seats[identity],column_height_mm=column["height_mm"],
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
                         "seat_below_axis_mm": depth/2+lift, "evidence_ref": profile["basis_ref"],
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
        frame_gravity = gravity
        coupling = gravity.get("coupled_plate_contacts")
        if isinstance(coupling, dict) and coupling.get("schema") == "scaffold.roof_coupled_plate_contacts/3":
            from app.services.calculators.roof_support_stack_stiffness import bind_column_stacks

            if transfer_geometry:
                _fail(owner+".supports", "gross aligned column stacks cannot replace transfer beams")
            frame_gravity = {**gravity, "coupled_plate_contacts": bind_column_stacks(
                coupling, bearings, _full_bearing_composition(snapshot))}
        frame = _gravity_frame_input(roof, frame_gravity, tributaries, section, overrides=overrides)
        roof["properties"]["frame_analysis"] = frame
        derived["properties"]["frame_analysis"] = frame
    validated_bearings = validate_roof_bearings(derived, structure, composition)
    _require_bearing_paths(structure, validated_bearings)
    length = math.fsum(math.dist(row["axis_mm"][0], row["axis_mm"][1]) for row in rows)/1000
    return {"roof_plane_id": owner, "member_count": len(rows), "bearing_count": len(bearings),
            "structure_layout_sha256": structure.layout_sha256, "source_columns_sha256": _digest(columns),
            "total_length_m": length, "candidate_volume_m3": (
                math.fsum(math.dist(*row["axis_mm"])/1000 * catalog_by_member[row["id"]]["area_m2"] for row in rows)
                if overrides else (length*section["area_m2"] if "area_m2" in section else length*width*depth/1e6)),
            "capacity_approval": False, "section_status": "unapproved_profile_candidate",
            "source_status": "derived_preliminary", "support_floor_id": floor_id,
            **({"transfer_geometry": transfer_geometry} if transfer_geometry else {}),
            "statement": "PRELIMINARY framing geometry only; loads, sections, stability, connections and drainage require design."}


def propose_roof_framing(snapshot: dict[str, Any], declaration: Any) -> dict[str, Any]:
    """Propose complete supported topology atomically; never mutate editable/old rows."""
    if KEY in snapshot:
        _fail("basis", "cannot rederive a frozen framing inventory")
    from app.services.calculators.roof_framing_search import SEARCH_SCHEMAS
    from app.services.calculators.roof_framing_search import search_roof_framing

    if isinstance(declaration, dict) and declaration.get("schema") in SEARCH_SCHEMAS:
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
                  "physical_member_self_weight_by_roof", "assembly_seats_by_roof", "bearing_links_by_roof",
                  "solid_bearing_hubs_by_roof", "all_receiver_hubs_by_roof", "multiport_joint_stiffness_by_roof"):
        if field not in gravity:
            continue
        by_roof = gravity[field]
        value_type = str if field == "joint_assessments_by_roof" else dict
        if (not isinstance(by_roof, dict) or not by_roof or not by_roof.keys() <= {r["id"] for r in roofs}
                or any(not isinstance(row, value_type) for row in by_roof.values())):
            _fail("gravity_analysis."+field, "declarations must reference actual roof IDs")
    if ("bearing_restraints_by_roof" in gravity
            and gravity["bearing_restraints_by_roof"].keys() != {r["id"] for r in roofs}):
        _fail("gravity_analysis.bearing_restraints_by_roof", "restraints must match every actual roof")
    if ("normal_pressure_transfer_by_roof" in gravity
            and gravity["normal_pressure_transfer_by_roof"].keys() != {r["id"] for r in roofs}):
        _fail("gravity_analysis.normal_pressure_transfer_by_roof", "pressure declarations must match every actual roof")
    parents = deepcopy(roofs)
    results = [_build(proposal, roof, profile) for roof in roofs]
    stack_columns: set[str] = set()
    for roof in roofs:
        coupling = roof["properties"].get("frame_analysis", {}).get("coupled_plate_contacts", {})
        if coupling.get("schema") != "scaffold.roof_coupled_plate_contacts/3":
            continue
        ids = {row["column_id"] for chain in coupling["column_stacks"].values() for row in chain}
        if stack_columns & ids:
            _fail("supports", "a shared column stack requires combined loads from all roofs")
        stack_columns.update(ids)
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
    inset = props["structure_layout"].get("edge_axis_inset_mm", 0.)
    edges = [stations[0]-inset, *((a + b) / 2 for a, b in pairwise(stations)), stations[-1]+inset]
    along_low = min(face.bounds[along] for face in faces.values())
    along_high = max(face.bounds[along+2] for face in faces.values())
    members = []
    assigned_by_face: dict[str, list[float]] = {identity: [] for identity in faces}
    for station, low, high in zip(stations, edges[:-1], edges[1:], strict=True):
        for member in by_station[station]:
            start, end = member["axis_mm"]
            a, b = sorted((start[along], end[along]))
            patch_a = along_low if inset and abs(a-along_low-inset) <= EPS_MM else a
            patch_b = along_high if inset and abs(b-along_high+inset) <= EPS_MM else b
            patch = box(patch_a, low, patch_b, high) if along_x else box(low, patch_a, high, patch_b)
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
                         section: dict[str, Any], *, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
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
    if "cut_end_load_transfer" in gravity and (physical_weight is None or section_fit is None
            or section_fit.get("schema") != "scaffold.roof_member_section_fit/2" or releases is not None):
        _fail("gravity_analysis.cut_end_load_transfer", "actual fitted cut-body weight and rigid-axis joint sources required")
    canonical_order = (gravity.get("combination_ordering") == "lexicographic"
                       or "contact_envelopes_by_column" in gravity or releases is not None or section_fit is not None)
    pressure_source = gravity.get("normal_pressure_transfer_by_roof", {}).get(roof["id"])
    pressure_cases = sorted(pressure_source["cases"]) if pressure_source is not None else []
    if pressure_source is not None and section_fit is None:
        _fail("gravity_analysis.normal_pressure_transfer_by_roof", "actual fitted body source required")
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
    def analysis_section(row: dict[str, Any]) -> dict[str, Any]:
        if not overrides or row["role"] not in overrides:
            return deepcopy(frame_section)
        selected = overrides[row["role"]]["section"]
        return {"kind": "declared_catalog", **{key: selected[key] for key in (
            "profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4", "basis_ref")}}

    def member_methods(row: dict[str, Any]) -> dict[str, Any]:
        source = (overrides or {}).get(row["role"], gravity)
        return {key: deepcopy(source[key]) for key in _MEMBER_METHODS if key in source}

    if physical_weight is None:
        for row in rows:
            area = analysis_section(row).get("area_m2", section_area_m2)
            append_load(row["id"], "SELF_WEIGHT", area * gravity["unit_weight_kn_m3"])
    if pressure_source is not None and pressure_source["schema"] in INSET_SCHEMAS:
        if physical_weight is None or "cut_end_load_transfer" in gravity:
            _fail("gravity_analysis", "inset surface loads require cut-body weight and no duplicate line-load transfer")
    else:
        for row in tributaries["members"]:
            width_m = row["projected_area_m2"] / row["projected_span_m"]
            for case, pressure in weights.items():
                append_load(row["member_id"], case, width_m * pressure)

    individual = gravity.get("bearing_restraints_by_roof", {}).get(roof["id"])
    if individual is None:
        supports = [{"bearing_id": row["id"], "restraints": gravity["restraints"]} for row in bearings["bearings"]]
    else:
        if set(individual) != {row["column_id"] for row in bearings["bearings"]}:
            _fail("gravity_analysis.bearing_restraints_by_roof", "restraints must match every actual bearing column")
        supports = [{"bearing_id": row["id"],
                     "restraints": deepcopy(individual[row["column_id"]]["restraints"]),
                     "restraint_basis_ref": individual[row["column_id"]]["basis_ref"],
                     **({"contact_stiffness": deepcopy(individual[row["column_id"]]["contact_stiffness"])}
                        if "contact_stiffness" in individual[row["column_id"]] else {})}
                    for row in bearings["bearings"]]
    links = gravity.get("bearing_links_by_roof", {}).get(roof["id"])
    if individual is not None and links is None:
        _fail("gravity_analysis.bearing_restraints_by_roof", "individual restraints require physical link source")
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
        from app.services.calculators.roof_contact_qualification import is_qualification_selector

        if any(map(is_qualification_selector, envelopes.values())) and not all(
                map(is_qualification_selector, envelopes.values())):
            _fail("gravity_analysis.contact_envelopes_by_column", "use one contact qualification mode for the roof")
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
             "section": analysis_section(row),
             **member_methods(row)}
            for row in rows
        ],
        "supports": supports,
        **({"connection_end_details": deepcopy(gravity["connection_end_details"])} if "connection_end_details" in gravity else {}),
        **({"bending_end_releases": deepcopy(releases)} if releases is not None else {}),
        **({"section_fit": deepcopy(section_fit)} if section_fit is not None else {}),
        **({"solid_bearing_hubs": deepcopy(gravity["solid_bearing_hubs_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("solid_bearing_hubs_by_roof", {}) else {}),
        **({"all_receiver_hubs": deepcopy(gravity["all_receiver_hubs_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("all_receiver_hubs_by_roof", {}) else {}),
        **({"multiport_joint_stiffness": deepcopy(gravity["multiport_joint_stiffness_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("multiport_joint_stiffness_by_roof", {}) else {}),
        **({"joint_self_weight": deepcopy(joint_weight)} if joint_weight is not None else {}),
        **({"physical_member_self_weight": deepcopy(physical_weight)} if physical_weight is not None else {}),
        **({"calculated_local_interface_resistance": deepcopy(gravity["calculated_local_interface_resistance"])}
           if "calculated_local_interface_resistance" in gravity else {}),
        **({"level2_assembly_evidence": deepcopy(gravity["level2_assembly_evidence_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("level2_assembly_evidence_by_roof", {}) else {}),
        **({"relative_deflection_diagnostics": deepcopy(gravity["relative_deflection_diagnostics"])}
           if "relative_deflection_diagnostics" in gravity else {}),
        **({"joint_assessment": deepcopy(gravity["joint_assessments_by_roof"][roof["id"]])}
           if roof["id"] in gravity.get("joint_assessments_by_roof", {}) else {}),
        **({"roof_normal_pressure_transfer": deepcopy(pressure_source)} if pressure_source is not None else {}),
        **({"cut_end_load_transfer": deepcopy(gravity["cut_end_load_transfer"])}
           if "cut_end_load_transfer" in gravity else {}),
        **({"coupled_plate_contacts": deepcopy(gravity["coupled_plate_contacts"])}
           if "coupled_plate_contacts" in gravity else {}),
        "load_cases": ["SELF_WEIGHT", *weights, *pressure_cases], "load_combinations": gravity["combinations"], "member_loads": loads,
    }
    if "multiport_qualification_catalog" in gravity:
        if "multiport_joint_stiffness" not in frame:
            _fail("gravity_analysis.multiport_qualification_catalog", "every roof requires actual port stiffness")
        frame["multiport_qualification_catalog"] = deepcopy(gravity["multiport_qualification_catalog"])
    if "contact_qualification_catalog" in gravity:
        from app.services.calculators.roof_contact_qualification import select_contact_qualifications

        matches = select_contact_qualifications(frame, gravity["contact_qualification_catalog"])
        for support in frame["supports"]:
            if support["bearing_id"] in matches:
                support["contact_envelope"] = matches[support["bearing_id"]]
    if "joint_qualification_catalog" in gravity:
        from app.services.calculators.roof_fitted_joints import select_joint_qualifications

        selection = select_joint_qualifications(frame, gravity["joint_qualification_catalog"])
        if selection is not None:
            frame["joint_assessment"] = selection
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


def _full_bearing_composition(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Column-stack sources need all actual levels, not just the roof floor."""
    result: dict[str, Any] = {"floors": [], "columns": []}
    for floor in snapshot["floors"]:
        fid = floor["id"]
        rows = _bearing_composition(fid, float(floor["level_z_m"])*1000.,
                                   [row for row in snapshot["ancillary_geometry"]["columns"] if row["floor_id"] == fid])
        for key, values in rows.items():
            result[key].extend(values)
    return result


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
        if props["frame_analysis"].get("coupled_plate_contacts", {}).get("schema") == "scaffold.roof_coupled_plate_contacts/3":
            composition = _full_bearing_composition(snapshot)
        catalog=props["frame_analysis"].get("multiport_qualification_catalog",[])
        wind_domain=props["frame_analysis"].get("roof_normal_pressure_transfer",{}).get("wind_design_basis",{}).get("coefficient_domain_ref")
        need_enclosure=False
        if catalog:
            from app.services.calculators.roof_multiport_qualification import has_portable_load_review

            need_enclosure=has_portable_load_review(catalog)
        if not need_enclosure and wind_domain:
            from app.services.calculators.roof_preliminary_wind_basis import COEFFICIENT_DOMAIN_REF

            if wind_domain == COEFFICIENT_DOMAIN_REF and snapshot.get("walls"):
                need_enclosure=True
        if need_enclosure:
            from app.services.calculators.roof_load_review_scope import draft_context

            composition=draft_context(snapshot,composition)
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
