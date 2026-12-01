"""Source-bound elastic frame demands, never section/connection approval."""
from __future__ import annotations

import hashlib
import json
import math
from importlib.metadata import version
from itertools import pairwise
from typing import Any, NoReturn

from app.services.calculators.roof_normal_pressure_transfer import INSET_SCHEMAS
from app.services.generators.roof_bearing_model import validate_roof_bearings
from app.services.generators.roof_structure_model import validate_roof_structure_layout

KEY = "frame_analysis"
REPORT_KEY = "frame_analysis_report"
SCHEMA = "scaffold.roof_frame_analysis/1"
CANONICAL_SCHEMA = "scaffold.roof_frame_analysis/2"
ENGINE_VERSION = "3.2.1"
DOFS = ("DX", "DY", "DZ", "RX", "RY", "RZ")
RIGID_AXIS_JOINTS = "coincident_axes_rigid_not_connection_design"
DECLARED_BENDING_RELEASES = "coincident_axes_declared_bending_end_releases"


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _displacement_curve(submember: Any, direction: str, case: str, source_path: str,
                        lower: float = 0., upper: float = 1.) -> tuple[Any, Any, Any]:
    """Return the verified displacement polynomial on one continuous load interval."""
    import numpy as np
    from numpy.polynomial import Polynomial

    length = submember.L()
    degree = 3 if direction == "dx" else 5
    samples = (1-np.cos(np.pi*np.arange(degree+1)/degree))/2
    probes = (samples[:-1]+samples[1:])/2

    def displacement(station: float) -> float:
        return float(submember.deflection(direction, (lower+float(station)*(upper-lower))*length, case))

    observed = [displacement(station) for station in samples]
    curve = Polynomial.fit(samples, observed, degree, domain=[0., 1.])
    if (not np.all(np.isfinite(observed)) or not np.allclose(
            [displacement(station) for station in probes], curve(probes), rtol=1e-8, atol=1e-12)):
        raise ValueError(f"ROOF_FRAME_ANALYSIS:{source_path}:solver.displacement: unsupported or nonfinite field")
    return curve, samples, displacement


def _load_intervals(submember: Any, partial: bool) -> list[tuple[float, float]]:
    """Split only opted-in fields at the actual engine load discontinuities."""
    if not partial:
        return [(0., 1.)]
    length = submember.L()
    bounds = sorted({0., 1., *(float(x)/length for load in submember.DistLoads
                              for x in load[3:5] if 0. < x < length),
                     *(float(load[2])/length for load in submember.PtLoads
                       if 0. < load[2] < length)})
    return list(pairwise(bounds))


def _displacement_range(element: Any, direction: str, case: str, source_path: str,
                        partial: bool = False) -> list[float]:
    """Locate extrema of the engine's linear polynomial field, not 100 samples.

    Constant sections and linear distributed loads give cubic axial and
    quintic transverse displacement per actual physical submember. This
    adapter splits declared point attachments and partial line loads at their
    actual stations; P-Delta and variable sections remain unsupported.
    """
    values: list[float] = []
    for submember in element.sub_members.values():
        for lower, upper in _load_intervals(submember, partial):
            curve, samples, displacement = _displacement_curve(submember, direction, case, source_path, lower, upper)
            candidates = [*samples]
            for root in curve.deriv().roots():
                numeric_root = complex(root)
                if abs(numeric_root.imag) <= 1e-9 and -1e-10 <= numeric_root.real <= 1+1e-10:
                    candidates.append(min(1., max(0., numeric_root.real)))
            values.extend(displacement(station) for station in candidates)
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError(f"ROOF_FRAME_ANALYSIS:{source_path}:solver.displacement: missing or nonfinite result")
    return [min(values), max(values)]


def _cut_body_relative_deflection(
    element: Any, case: str, source_path: str, start_cut_mm: float, end_cut_mm: float,
    partial: bool,
) -> dict[str, Any]:
    """Diagnostic transverse deflection relative to the physical body's chord.

    No serviceability criterion is selected here. This is only for the
    fitted-face model, which requires splitting at interior analytical nodes.
    Absolute displacement remains a separate, unchanged reported demand.
    """
    import numpy as np
    from numpy.polynomial import Polynomial

    def fail() -> NoReturn:
        raise ValueError(f"ROOF_FRAME_ANALYSIS:{source_path}:solver.relative_deflection: unsupported body or displacement field")

    if len(element.sub_members) != 1:
        fail()
    part, = element.sub_members.values()
    length = float(part.L())
    a, b = start_cut_mm/1000., length-end_cut_mm/1000.
    if (not all(math.isfinite(x) for x in (length,a,b)) or not 0. <= a < b <= length
            or not math.isclose(length,element.L(),rel_tol=1e-10,abs_tol=1e-12)
            or part.i_node.name != element.i_node.name or part.j_node.name != element.j_node.name
            or not np.allclose(part.T()[:3,:3],element.T()[:3,:3],rtol=0.,atol=1e-10)):
        fail()
    result: dict[str, Any] = {"body_station_interval_m": [a,b], "body_span_m": b-a}
    peaks = []
    for direction in ("dy","dz"):
        va, vb = (float(part.deflection(direction,x,case)) for x in (a,b))
        if not all(math.isfinite(x) for x in (va,vb)):
            fail()
        def chord(x: float) -> float:
            return va+(vb-va)*(x-a)/(b-a)
        values: list[float] = []
        for lower,upper in _load_intervals(part,partial):
            lower = max(lower,a/length)
            upper = min(upper,b/length)
            if upper <= lower:
                continue
            curve,samples,displacement = _displacement_curve(
                part,direction,case,source_path,lower,upper)
            reference = Polynomial.fit([0.,1.],[chord(lower*length),chord(upper*length)],1,domain=[0.,1.])
            relative = curve-reference
            candidates = [*samples]
            for root in relative.deriv().roots():
                numeric_root = complex(root)
                if abs(numeric_root.imag)<=1e-9 and -1e-10<=numeric_root.real<=1.+1e-10:
                    candidates.append(min(1.,max(0.,numeric_root.real)))
            values.extend(displacement(t)-chord((lower+float(t)*(upper-lower))*length) for t in candidates)
        if not values or not all(math.isfinite(x) for x in values):
            fail()
        result["local_"+direction+"_end_displacements_m"] = [va,vb]
        result["local_"+direction+"_range_m"] = [min(values),max(values)]
        peaks.append(max(map(abs,values)))
    result["transverse_upper_bound_m"] = math.hypot(*peaks)
    if not math.isfinite(result["transverse_upper_bound_m"]):
        fail()
    return result


def _end_rotation_check(member: Any, end: str, node: dict[str, Any], limits: dict[str, Any],
                        partial: bool = False) -> dict[str, Any]:
    """Compare member tangent rotation relative to the same solved joint."""
    import numpy as np

    at_start = end == "start"
    station = 0. if at_start else 1.
    submember, = (part for part in member.sub_members.values()
                  if (part.i_node if at_start else part.j_node).name == node["id"])
    transform = submember.T()[0:3, 0:3]
    combinations = {}
    for case, displacements in node["displacements"].items():
        joint_rotation = transform @ np.asarray(displacements[3:])
        axes = {}
        for axis, positive_limit in limits["positive_limits_rad"].items():
            # Right-hand rotations: dy/dx about local z and -dz/dx about local y.
            index, direction, sign = (1, "dz", -1.) if axis == "local_y" else (2, "dy", 1.)
            lower, upper = _load_intervals(submember, partial)[0 if at_start else -1]
            curve, _, _ = _displacement_curve(
                submember, direction, case, f"{member.name}:{end}:{case}", lower, upper)
            member_rotation = sign * float(curve.deriv()(station)) / (submember.L()*(upper-lower))
            joint = float(joint_rotation[index])
            relative = member_rotation - joint
            limit = positive_limit if relative >= 0 else limits["negative_limits_rad"][axis]
            utilization = abs(relative)/limit
            if not all(map(math.isfinite, (member_rotation, joint, relative, utilization))):
                raise ValueError("ROOF_FRAME_ANALYSIS:solver.end_rotation: nonfinite rotation demand")
            axes[axis] = {"member_rad": member_rotation, "joint_rad": joint, "relative_rad": relative,
                          "directional_limit_rad": limit, "utilization": utilization}
        combinations[case] = {"axes": axes, "passes": all(row["utilization"] <= 1. for row in axes.values())}
    return {**limits, "scope": "declared_independent_released_axis_rotation", "combinations": combinations}


def validate_roof_frame_analysis(plane: dict[str, Any], composition: dict[str, Any]) -> dict[str, Any] | None:
    from app.services.calculators.roof_frame_replay_scope import replay_current

    return replay_current(plane, composition, _solve_roof_frame_analysis)


def _solve_roof_frame_analysis(plane: dict[str, Any], composition: dict[str, Any]) -> dict[str, Any] | None:
    """Analyze declared frames from real mm axes and column bearings.

    No restraints, loads, sections, material grades or capacity are inferred.
    Global Z is up; section depth follows its projection normal to each axis.
    """
    props = plane.get("properties") or {}
    if KEY not in props:
        if REPORT_KEY in props:
            raise ValueError("ROOF_FRAME_ANALYSIS: report has no owning source")
        return None
    owner = str(plane.get("id") or "")

    def fail(field: str, message: str) -> NoReturn:
        raise ValueError(f"ROOF_FRAME_ANALYSIS:{owner}:properties.{KEY}.{field}: {message}")

    def number(value: Any, field: str, *, positive: bool = False) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail(field, "finite numeric source required")
        try:
            result = float(value)
        except OverflowError:
            fail(field, "finite numeric source required")
        if not math.isfinite(result) or (positive and result <= 0.):
            fail(field, "positive finite source required" if positive else "finite source required")
        return result

    def text(value: Any, field: str) -> str:
        if (not isinstance(value, str) or not value or value != value.strip()
                or any(ord(c) < 32 for c in value) or len(value.encode()) > 512):
            fail(field, "nonempty source identity/reference required")
        return value

    raw = props[KEY]
    if not isinstance(raw, dict) or raw.get("schema") not in (SCHEMA, CANONICAL_SCHEMA):
        fail("schema", "unsupported analysis contract")
    if set(raw) - {"joint_assessment", "connection_end_details", "bending_end_releases", "section_fit", "joint_self_weight", "physical_member_self_weight", "relative_deflection_diagnostics", "roof_normal_pressure_transfer", "cut_end_load_transfer", "coupled_plate_contacts", "solid_bearing_hubs", "all_receiver_hubs", "multiport_joint_stiffness", "multiport_qualification_catalog", "calculated_local_interface_resistance", "level2_assembly_evidence"} != {"schema", "roof_plane_id", "structure_layout_sha256", "bearing_source_sha256",
                    "units", "joint_model", "basis_ref", "members", "supports", "load_cases",
                    "member_loads", "load_combinations"}:
        fail("schema", "unexpected or missing analysis fields")
    if "level2_assembly_evidence" in raw:
        from app.services.calculators.roof_calculated_local_resistance import SCHEMA7
        from app.services.calculators.roof_level2_assembly_evidence import validate_evidence_input

        validate_evidence_input(raw["level2_assembly_evidence"])
        if (raw.get("calculated_local_interface_resistance", {}).get("schema") != SCHEMA7
                or "multiport_qualification_catalog" not in raw):
            fail("level2_assembly_evidence", "SCHEMA7 resistance policy and physical catalog required")
    if "calculated_local_interface_resistance" in raw:
        from app.services.calculators.roof_calculated_local_resistance import validate_policy

        validate_policy(raw["calculated_local_interface_resistance"])
        if "multiport_qualification_catalog" not in raw:
            fail("calculated_local_interface_resistance", "actual physical inventory required")
    if "multiport_qualification_catalog" in raw:
        from app.services.calculators.roof_multiport_qualification import validate_catalog

        validate_catalog(raw["multiport_qualification_catalog"])
        if ("multiport_joint_stiffness" not in raw or "joint_assessment" in raw
                or any({"vertical_contact_rating","contact_envelope","contact_stiffness"} & s.keys()
                       for s in raw["supports"])):
            fail("multiport_qualification_catalog", "physical unrated source required before evidence replay")
    if not owner or raw["roof_plane_id"] != owner:
        fail("roof_plane_id", "actual owning roof required")
    if raw["units"] != {"geometry": "mm", "forces": "kN", "line_loads": "kN/m", "modulus": "MPa"}:
        fail("units", "explicit mm/kN/kN-per-m/MPa contract required")
    released = "bending_end_releases" in raw
    if released:
        if raw["schema"] != CANONICAL_SCHEMA or raw["joint_model"] != DECLARED_BENDING_RELEASES:
            fail("joint_model", "bending end releases require the canonical declared-release model")
    elif raw["joint_model"] != RIGID_AXIS_JOINTS:
        fail("joint_model", "joint model requires an explicit matching release inventory")
    text(raw["basis_ref"], "basis_ref")
    layout = validate_roof_structure_layout(plane)
    if layout is None or raw["structure_layout_sha256"] != layout.layout_sha256:
        fail("structure_layout_sha256", "actual frozen member inventory required")
    bearings = validate_roof_bearings(plane, layout, composition)
    raised = [b for b in props.get("structure_bearings", {}).get("bearings", [])
              if b.get("assembly_seat", {}).get("schema") == "scaffold.roof_fitted_assembly_seat/4"]
    if raised:
        lift = props["structure_layout"].get("frame_axis_lift_mm")
        if (len(raised) != len(bearings) or type(lift) not in (int,float)
                or not 150. <= lift <= 350. or not raw.get("solid_bearing_hubs")
                or not raw.get("all_receiver_hubs")
                or raw.get("roof_normal_pressure_transfer", {}).get("schema") not in INSET_SCHEMAS):
            fail("raised_bearings", "complete raised frame, solid receiver and surface source required")
    if raw["bearing_source_sha256"] != _digest(props.get("structure_bearings")):
        fail("bearing_source_sha256", "actual frozen bearing inventory required")
    if len(layout.members) > 256:
        fail("members", "analysis budget exceeded (256 members); no partial result")
    fit_report = None
    from app.services.calculators.roof_section_fit import (
        FITTED_FACE_SCHEMA,
        section_fit_report,
    )

    fitted_faces = False
    if "section_fit" in raw:
        fit_report = section_fit_report(layout.members, raw["section_fit"])
        fitted_faces = raw["section_fit"]["schema"] == FITTED_FACE_SCHEMA
    if "joint_assessment" in raw and not fitted_faces:
        fail("joint_assessment", "requires fitted-face section source v2")
    if "joint_self_weight" in raw and (not fitted_faces or raw["schema"] != CANONICAL_SCHEMA):
        fail("joint_self_weight", "requires the canonical fitted-face analysis contract")

    if "physical_member_self_weight" in raw and (not fitted_faces or raw["schema"] != CANONICAL_SCHEMA):
        fail("physical_member_self_weight", "requires the canonical fitted-face analysis contract")

    cut_load_source = None
    if "cut_end_load_transfer" in raw:
        from app.services.calculators.roof_cut_end_load_transfer import validate_cut_end_load_transfer

        if (raw["schema"] != CANONICAL_SCHEMA or not fitted_faces or fit_report is None or not fit_report["passes"]
                or "physical_member_self_weight" not in raw or released):
            fail("cut_end_load_transfer", "nonoverlapping fitted bodies, derived cut-body weight and rigid-axis joints required")
        validate_cut_end_load_transfer(raw["cut_end_load_transfer"])
        cut_load_source = raw["cut_end_load_transfer"]

    relative_diagnostic = raw.get("relative_deflection_diagnostics")
    if "relative_deflection_diagnostics" in raw:
        from app.services.calculators.roof_thai_sls import validate_request

        if raw["schema"] != CANONICAL_SCHEMA or not fitted_faces:
            fail("relative_deflection_diagnostics", "explicit canonical fitted-face diagnostic source required")
        validate_request(relative_diagnostic, raw["load_combinations"])
        assert isinstance(relative_diagnostic, dict)
        if relative_diagnostic["schema"].endswith(("/2", "/3", "/4")) and "multiport_joint_stiffness" not in raw:
            fail("relative_deflection_diagnostics", "actual physical multiport analysis required")
        text(relative_diagnostic["basis_ref"], "relative_deflection_diagnostics.basis_ref")

    def inventory(value: Any, key: str, identities: set[str]) -> dict[str, dict[str, Any]]:
        if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
            fail(key, "complete mapping inventory required")
        names = [row.get(key[:-1]+"_id") for row in value]
        if key == "supports":
            names = [row.get("bearing_id") for row in value]
        if any(not isinstance(name, str) for name in names) or len(set(names)) != len(names) or set(names) != identities:
            fail(key, "each actual source item must appear exactly once")
        return dict(zip(names, value, strict=True))

    member_input = inventory(raw["members"], "members", {member.id for member in layout.members})
    layout_members = {member.id: member for member in layout.members}
    end_releases: dict[str, dict[str, dict[str, Any]]] = {}
    if released:
        rows = raw["bending_end_releases"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 2*len(layout.members):
            fail("bending_end_releases", "nonempty bounded inventory of released physical ends required")
        for index, release in enumerate(rows):
            path = f"bending_end_releases[{index}]"
            if not isinstance(release, dict) or set(release) - {"rotation_capacity"} != {
                "member_id", "end", "point_mm", "axes", "detail_ref",
            }:
                fail(path, "member, physical end, coordinates, local axes and detail reference required")
            identity = text(release["member_id"], path+".member_id")
            member = layout_members.get(identity)
            end = release["end"]
            if member is None or end not in ("start", "end"):
                fail(path, "release must reference an actual physical member end")
            point = release["point_mm"]
            if not isinstance(point, list) or len(point) != 3:
                fail(path+".point_mm", "three coordinates in mm required")
            actual = member.start_mm if end == "start" else member.end_mm
            if tuple(number(value, path+".point_mm") for value in point) != actual:
                fail(path+".point_mm", "release coordinate differs from the actual physical end")
            axes = release["axes"]
            if (not isinstance(axes, list) or not 1 <= len(axes) <= 2
                    or any(axis not in ("local_y", "local_z") for axis in axes)
                    or len(axes) != len(set(axes))):
                fail(path+".axes", "select distinct local bending axes only")
            details = end_releases.setdefault(identity, {})
            if end in details:
                fail(path, "duplicate release for the same physical end")
            details[end] = {"point_mm": list(actual), "axes": sorted(axes),
                            "detail_ref": text(release["detail_ref"], path+".detail_ref")}
            if "rotation_capacity" in release:
                capacity = release["rotation_capacity"]
                if not isinstance(capacity, dict) or set(capacity) != {
                    "basis_ref", "positive_limits_rad", "negative_limits_rad",
                }:
                    fail(path+".rotation_capacity", "sourced positive and negative limits required")
                limits: dict[str, Any] = {"basis_ref": text(capacity["basis_ref"], path+".rotation_capacity.basis_ref")}
                for key in ("positive_limits_rad", "negative_limits_rad"):
                    field = path+".rotation_capacity."+key
                    if not isinstance(capacity[key], dict) or set(capacity[key]) != set(axes):
                        fail(field, "limits must match the released local axes")
                    limits[key] = {axis: number(capacity[key][axis], field+"."+axis, positive=True)
                                   for axis in sorted(axes)}
                details[end]["rotation_capacity_check"] = limits
    support_input = inventory(raw["supports"], "supports", {bearing.id for bearing in bearings})
    if not bearings:
        fail("supports", "actual declared supports required")
    cases = raw["load_cases"]
    if (not isinstance(cases, list) or not cases or len(cases) > 32
            or any(not isinstance(case, str) for case in cases) or len(set(cases)) != len(cases)):
        fail("load_cases", "unique nonempty bounded case inventory required")
    for case in cases:
        text(case, "load_cases")
    combos = raw["load_combinations"]
    if not isinstance(combos, dict) or not combos or len(combos) > 32:
        fail("load_combinations", "1 to 32 explicit combinations required")
    used_cases: set[str] = set()
    for name, factors in combos.items():
        text(name, "load_combinations")
        if not isinstance(factors, dict) or not factors or set(factors)-set(cases):
            fail("load_combinations", "unknown or empty load-case factors")
        values = [number(value, "load_combinations") for value in factors.values()]
        if min(values) < 0. or max(values) <= 0.:
            fail("load_combinations", "nonnegative factors with a positive contribution required")
        used_cases.update(case for case, factor in factors.items() if factor > 0.)
    if used_cases != set(cases):
        fail("load_cases", "every declared case must be assessed in load_combinations")

    if "wind_design_basis" in raw.get("roof_normal_pressure_transfer", {}):
        from app.services.calculators.roof_wind_profile import validate_frame_wind_basis

        validate_frame_wind_basis(plane, raw)

    # Import only for declared analyses; legacy exports do not load the FEA engine.
    import numpy as np
    from Pynite import FEModel3D

    if version("PyNiteFEA") != ENGINE_VERSION:
        fail("engine", "the pinned PyNiteFEA version is required")
    model = FEModel3D()
    points = sorted({point for member in layout.members for point in (member.start_mm, member.end_mm)})
    nodes = {point: f"N{index:04d}" for index, point in enumerate(points)}
    for point, name in nodes.items():
        model.add_node(name, *(value/1000 for value in point))
    solid_hub_report = None
    if "solid_bearing_hubs" in raw:
        from app.services.calculators.roof_bearing_hub_refit import validate_refitted_hubs

        if not fitted_faces or raw["schema"] != CANONICAL_SCHEMA:
            fail("solid_bearing_hubs", "canonical fitted physical model required")
        solid_hub_report = validate_refitted_hubs(plane, layout, raw)
    receiver_report = None
    if "all_receiver_hubs" in raw:
        from app.services.calculators.roof_receiver_geometry import verify_receivers

        if not fitted_faces or fit_report is None or not fit_report["passes"] or raw["schema"] != CANONICAL_SCHEMA:
            fail("all_receiver_hubs", "canonical nonoverlapping fitted physical model required")
        receiver_report = verify_receivers(
            plane, layout, raw, solid_hub_report,
            check_lateral_fit=raw.get("calculated_local_interface_resistance", {}).get("schema") in (
                "scaffold.roof_calculated_local_interface_resistance/6",
                "scaffold.roof_calculated_local_interface_resistance/7",
            ))
    if ("edge_axis_inset_mm" in props["structure_layout"]
            and (receiver_report is None or raw.get("roof_normal_pressure_transfer", {}).get("schema")
                 not in INSET_SCHEMAS)):
        fail("all_receiver_hubs", "inset analytical layout requires verified physical receivers and surface load transfer")
    members, sections = {}, {}
    layout_source = props["structure_layout"]
    catalogs = layout_source.get("catalog_sections_by_member")
    if ("catalog_sections_by_member" in layout_source
            and ("catalog_section" in layout_source or not isinstance(catalogs, dict)
                 or set(catalogs) != {member.id for member in layout.members})):
        fail("members.section", "mixed catalog inventory must cover every actual member exactly once")

    def catalog_for(identity: str) -> Any:
        return catalogs[identity] if catalogs is not None else layout_source.get("catalog_section")

    for index, member in enumerate(sorted(layout.members, key=lambda item: item.id)):
        row, field = member_input[member.id], "members."+member.id
        if set(row) - {"axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "rhs_member_stability_basis"} != {"member_id", "material", "E_mpa", "nu", "density_kn_m3", "material_basis_ref", "section"}:
            fail(field, "unexpected or missing member analysis fields")
        if row.get("material") != member.material:
            fail(field+".material", "material differs from actual member")
        text(row.get("material_basis_ref"), field+".material_basis_ref")
        elastic = number(row.get("E_mpa"), field+".E_mpa", positive=True)*1000
        poisson = number(row.get("nu"), field+".nu")
        if not -1. < poisson < .5:
            fail(field+".nu", "isotropic Poisson ratio must be between -1 and 0.5")
        density = number(row.get("density_kn_m3"), field+".density_kn_m3", positive=True)
        section = row.get("section")
        if not isinstance(section, dict):
            fail(field+".section", "explicit section properties required")
        text(section.get("basis_ref"), field+".section.basis_ref")
        if "catalog_section" in layout_source or catalogs is not None:
            catalog = catalog_for(member.id)
            if (not isinstance(catalog, dict) or catalog.get("kind") != "rectangular_hollow_catalog"
                    or section.get("kind") != "declared_catalog"
                    or catalog.get("width_mm") != member.width_mm or catalog.get("depth_mm") != member.depth_mm
                    or catalog.get("material") != member.material
                    or any(catalog.get(key) != section.get(key)
                           for key in ("profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4", "basis_ref"))):
                fail(field+".section", "analysis differs from the frozen catalog section")
        width, depth = member.width_mm/1000, member.depth_mm/1000
        if section.get("kind") == "solid_rectangle":
            if set(section) != {"kind", "j_m4", "basis_ref"}:
                fail(field+".section", "solid area/inertias derive only from actual width/depth")
            area, iy, iz = width*depth, depth*width**3/12, width*depth**3/12
        elif section.get("kind") == "declared_catalog":
            if set(section) != {"kind", "profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4", "basis_ref"}:
                fail(field+".section", "unexpected or missing declared catalog fields")
            text(section.get("profile_id"), field+".section.profile_id")
            area, iy, iz = (number(section.get(key), field+".section."+key, positive=True)
                            for key in ("area_m2", "iy_m4", "iz_m4"))
        else:
            fail(field+".section", "unsupported section model")
        torsion = number(section.get("j_m4"), field+".section.j_m4", positive=True)
        if (not all(math.isfinite(value) and value > 0 for value in (elastic, area, iy, iz))
                or area > width*depth or iy > area*width**2/4 or iz > area*depth**2/4 or torsion > iy+iz):
            fail(field+".section", "properties exceed actual section bounds")
        name = f"M{index:04d}"
        model.add_material(name, E=elastic, G=elastic/(2*(1+poisson)), nu=poisson, rho=density)
        model.add_section(name, A=area, Iy=iy, Iz=iz, J=torsion)
        model.add_member(name, nodes[member.start_mm], nodes[member.end_mm], name, name)
        element = model.members[name]
        axis = np.array(member.end_mm)-np.array(member.start_mm)
        axis = axis/np.linalg.norm(axis)
        up = np.array([0., 0., 1.])-axis*axis[2]
        up = up/np.linalg.norm(up)
        transform = element.T()
        element.rotation = math.degrees(math.atan2(float(up@transform[2, :3]), float(up@transform[1, :3])))
        if not np.allclose(element.T()[1, :3], up, rtol=0., atol=1e-12):
            fail(field+".section", "global-Z-up section orientation mismatch")
        if member.id in end_releases:
            member_releases = end_releases[member.id]
            start_axes = member_releases.get("start", {}).get("axes", ())
            end_axes = member_releases.get("end", {}).get("axes", ())
            model.def_releases(name, Ryi="local_y" in start_axes, Rzi="local_z" in start_axes,
                               Ryj="local_y" in end_axes, Rzj="local_z" in end_axes)
        members[member.id] = element
        sections[member.id] = {"kind": section["kind"], "area_m2": area, "iy_m4": iy,
                               "iz_m4": iz, "j_m4": torsion, "basis_ref": section["basis_ref"]}
    constrained = set()
    bearing_nodes: dict[str, dict[str, str]] = {}
    bearing_links: dict[str, dict[str, Any]] = {}
    link_elements: dict[str, list[Any]] = {}
    link_components: set[str] = set()
    link_contacts: set[tuple[float, ...]] = set()
    bearing_source = {row["id"]: row for row in props["structure_bearings"]["bearings"]}
    for bearing in bearings:
        source = bearing_source[bearing.id]
        station = source["member_station"]
        if station not in (0., 1.):
            fail("supports."+bearing.id, "interior bearings require an explicit node split")
        member = layout_members[bearing.member_id]
        point = member.start_mm if station == 0 else member.end_mm
        name = nodes[point]
        support_fields = set(support_input[bearing.id])
        if support_fields - {"vertical_contact_rating", "contact_envelope", "bearing_link",
                             "restraint_basis_ref", "contact_stiffness"} != {"bearing_id", "restraints"}:
            fail("supports."+bearing.id, "unexpected or missing support fields")
        individual_basis = None
        if "restraint_basis_ref" in support_fields:
            if "bearing_link" not in support_fields:
                fail("supports."+bearing.id, "individual restraint basis requires physical link source")
            individual_basis = text(support_input[bearing.id]["restraint_basis_ref"],
                                    "supports."+bearing.id+".restraint_basis_ref")
        restraints = support_input[bearing.id].get("restraints")
        if (name in constrained or not isinstance(restraints, dict) or set(restraints) != set(DOFS)
                or any(type(value) is not bool for value in restraints.values())
                or not (any(restraints.values()) or "contact_stiffness" in support_fields)):
            fail("supports."+bearing.id, "unique node and six explicit boolean restraints required")
        springs = {}
        if "contact_stiffness" in support_fields:
            from app.services.calculators.roof_framing_draft import validate_contact_stiffness

            if ("bearing_link" not in support_fields or individual_basis is None
                    or raw["schema"] != CANONICAL_SCHEMA or not fitted_faces):
                fail("supports."+bearing.id, "contact stiffness requires actual canonical fitted link and restraint basis")
            springs = validate_contact_stiffness(support_input[bearing.id]["contact_stiffness"],
                                                 restraints, "supports."+bearing.id+".contact_stiffness")
        constrained.add(name)
        bearing_nodes[bearing.id] = {"node_id": name, "column_id": bearing.column_id, "member_id": bearing.member_id}
        support_name = name
        if (bearing.seat_footprint and "embedded_plate" in bearing.seat_footprint
                and "bearing_link" not in support_input[bearing.id]):
            fail("supports."+bearing.id, "embedded plate requires a finite link to the actual steel top interface")
        if "bearing_link" in support_input[bearing.id]:
            field = "supports."+bearing.id+".bearing_link"
            declaration = support_input[bearing.id]["bearing_link"]
            footprint = bearing.seat_footprint
            if (raw["schema"] != CANONICAL_SCHEMA or not fitted_faces or footprint is None
                    or footprint.get("method") != "fitted_assembly_plate_overlap"
                    or "physical_member_self_weight" not in raw or "joint_self_weight" not in raw):
                fail(field, "canonical fitted assembly seat, cut-body and component weight sources required")
            if not isinstance(declaration, dict):
                fail(field, "explicit finite solid circular link declaration required")
            schema = declaration.get("schema")
            extended_strength = schema == "scaffold.roof_vertical_bearing_link/4"
            strength_declared = schema in ("scaffold.roof_vertical_bearing_link/3",
                                           "scaffold.roof_vertical_bearing_link/4")
            required = {"schema", "component_id", "basis_ref", "diameter_mm", "E_mpa", "nu", "density_kn_m3", "case"}
            if strength_declared:
                required.add("strength_basis")
            if extended_strength:
                required.update(("stability_basis", "lower_weld_position_allowance_mm"))
            if set(declaration) != required or schema not in (
                    "scaffold.roof_vertical_bearing_link/1", "scaffold.roof_vertical_bearing_link/2",
                    "scaffold.roof_vertical_bearing_link/3", "scaffold.roof_vertical_bearing_link/4"):
                fail(field, "explicit finite solid circular link declaration required")
            shear_flexible = schema != "scaffold.roof_vertical_bearing_link/1"
            identity = text(declaration["component_id"], field+".component_id")
            if identity in link_components:
                fail(field, "duplicate link component")
            link_components.add(identity)
            basis_ref = text(declaration["basis_ref"], field+".basis_ref")
            case = text(declaration["case"], field+".case")
            if (case not in cases or not isinstance(raw["physical_member_self_weight"], dict)
                    or not isinstance(raw["joint_self_weight"], dict)
                    or raw["physical_member_self_weight"].get("case") != case
                    or raw["joint_self_weight"].get("case") != case):
                fail(field, "same actual assembly self-weight case required")
            diameter = number(declaration["diameter_mm"], field+".diameter_mm", positive=True)
            elastic = number(declaration["E_mpa"], field+".E_mpa", positive=True)*1000
            nu = number(declaration["nu"], field+".nu")
            density = number(declaration["density_kn_m3"], field+".density_kn_m3", positive=True)
            if not -1. < nu < .5:
                fail(field, "stable isotropic material required")
            if strength_declared and not extended_strength:
                from app.services.calculators.roof_bearing_link_mechanics import circular_link_resistance_case

                circular_link_resistance_case(declaration, [0.] * 6, [0.] * 6)
            contact = tuple(float(v) for v in footprint["centroid_mm"])
            if (contact[:2] != point[:2] or contact[2] >= point[2]
                    or contact in nodes or contact in link_contacts
                    or any(p[:2] == contact[:2] and contact[2] < p[2] < point[2] for p in nodes)):
                fail(field, "distinct vertical link to actual plate centre required")
            corners = np.asarray(source["assembly_seat"]["plate_bottom_corners_mm"])
            if diameter > float(min(np.ptp(corners[:,0]), np.ptp(corners[:,1]))):
                fail(field, "solid link diameter exceeds the declared seat plate")
            length = (point[2]-contact[2])/1000.
            landing = None
            if extended_strength:
                from app.services.calculators.roof_bearing_link_mechanics import (
                    circular_link_resistance_case, lower_annular_weld_landing,
                )
                landing = lower_annular_weld_landing(declaration, corners, contact)
                circular_link_resistance_case(declaration, [0.] * 6, [0.] * 6,
                                              length_mm=length*1000., lower_landing=landing)
            radius = diameter/2000.
            area = math.pi*radius**2
            inertia = math.pi*radius**4/4.
            weight = area*length*density
            if not all(math.isfinite(v) and v > 0. for v in (area,inertia,2*inertia,elastic,weight)):
                fail(field, "nonfinite section or weight")
            link_contacts.add(contact)
            support_name = f"BL{len(bearing_links):04d}"
            element_name = f"LINK{len(bearing_links):04d}"
            model.add_node(support_name, *(v/1000 for v in contact))
            flexibility = None
            if shear_flexible:
                from app.services.calculators.roof_bearing_link_mechanics import (
                    add_circular_link_segments,
                    circular_end_flexibility,
                )

                flexibility = circular_end_flexibility(length,diameter,elastic,nu)
                link_elements[bearing.id] = add_circular_link_segments(
                    model,name=element_name,upper=name,lower=support_name,
                    upper_mm=point,lower_mm=contact,density_kn_m3=density,
                    nu=nu,flexibility=flexibility,
                )
            else:
                model.add_material(element_name, E=elastic, G=elastic/(2*(1+nu)), nu=nu, rho=density)
                model.add_section(element_name, A=area, Iy=inertia, Iz=inertia, J=2*inertia)
                model.add_member(element_name, name, support_name, element_name, element_name)
                link_elements[bearing.id] = [model.members[element_name]]
            bearing_nodes[bearing.id]["support_node_id"] = support_name
            bearing_links[bearing.id] = {
                "scope": "declared_vertical_finite_elastic_link_demand_only",
                "component_id": identity, "basis_ref": basis_ref, "source_sha256": _digest(declaration),
                "axis_point_mm": list(point), "contact_mm": list(contact), "length_mm": length*1000.,
                "section": {"diameter_mm": diameter, "area_m2": area, "iy_m4": inertia, "iz_m4": inertia,
                            "j_m4": 2*inertia},
                "case": case, "weight_kn": weight, "restraints_at_contact": restraints,
                **({"restraint_basis_ref": individual_basis} if individual_basis is not None else {}),
                **({"end_flexibility": flexibility} if flexibility is not None else {}),
                **({"lower_weld_landing": landing} if landing is not None else {}),
            }
        model.def_support(support_name, **{"support_"+key: restraints[key] for key in DOFS})
        for dof, stiffness in springs.items():
            model.def_support_spring(support_name, dof, stiffness)
        if springs:
            bearing_links[bearing.id]["contact_stiffness"] = support_input[bearing.id]["contact_stiffness"]
    loads = raw["member_loads"]
    inset_surface = raw.get("roof_normal_pressure_transfer", {}).get("schema") in INSET_SCHEMAS
    if (not isinstance(loads, list) or len(loads) > 2048
            or (not loads and not (inset_surface and "physical_member_self_weight" in raw))):
        fail("member_loads", "explicit loads or complete derived cut-body and inset surface loads required")
    weight_field = "physical_member_self_weight"
    physical_case = None
    if weight_field in raw:
        declaration = raw[weight_field]
        if (not isinstance(declaration, dict) or set(declaration) != {"schema", "case"}
                or declaration["schema"] != "scaffold.roof_physical_member_self_weight/1"):
            fail(weight_field, "explicit cut-body self-weight case required")
        physical_case = text(declaration["case"], weight_field+".case")
        if physical_case not in cases:
            fail(weight_field, "unknown load case")
    force_by_case = {case: np.zeros(6) for case in cases}
    loaded_cases, load_ids = set(), set()
    cut_joint_loads = {name: {case: np.zeros(6) for case in cases}
                       for name in nodes.values()} if cut_load_source is not None else {}
    for row in loads:
        if not isinstance(row, dict):
            fail("member_loads", "explicit load mapping required")
        if set(row) != {"id", "member_id", "case", "direction", "w1_kn_m", "w2_kn_m"}:
            fail("member_loads", "unexpected or missing load fields; partial-span loads require their own source")
        identity = text(row.get("id"), "member_loads.id")
        target, case, direction = row.get("member_id"), row.get("case"), row.get("direction")
        if identity in load_ids or not isinstance(target, str) or target not in members or case not in cases:
            fail("member_loads", "duplicate load, unknown member or unknown case")
        if physical_case is not None and case == physical_case:
            fail(weight_field, "explicit member load in the derived cut-body self-weight case")
        if direction not in ("FX", "FY", "FZ"):
            fail("member_loads.direction", "global FX/FY/FZ required; no implicit local-axis conversion")
        first, last = (number(row.get(key), "member_loads."+identity+"."+key) for key in ("w1_kn_m", "w2_kn_m"))
        if first == last == 0.:
            fail("member_loads."+identity, "a declared load cannot be identically zero")
        element, member = members[target], layout_members[target]
        if cut_load_source is None:
            model.add_member_dist_load(element.name, direction, first, last, case=case)
        else:
            from app.services.calculators.roof_cut_end_load_transfer import split_line_load

            a, b, q_a, q_b, start_action, end_action = split_line_load(
                member, raw["section_fit"]["cuts"][target], direction, first, last)
            model.add_member_dist_load(element.name, direction, q_a, q_b, x1=a, x2=b, case=case)
            cut_joint_loads[nodes[member.start_mm]][case] += start_action
            cut_joint_loads[nodes[member.end_mm]][case] += end_action
        start, delta = np.array(member.start_mm)/1000, (np.array(member.end_mm)-np.array(member.start_mm))/1000
        length = math.dist(member.start_mm, member.end_mm)/1000
        unit = np.eye(3)[("FX", "FY", "FZ").index(direction)]
        force_by_case[case][:3] += unit*length*(first+last)/2
        # Integral of r cross q for a linearly varying global load, not its bbox centre.
        force_by_case[case][3:] += np.cross(start*(first+last)/2+delta*(first/6+last/3), unit)*length
        load_ids.add(identity)
        loaded_cases.add(case)
    cut_load_report = None
    if cut_load_source is not None:
        cut_nodes = {}
        for point, name in nodes.items():
            by_case = cut_joint_loads[name]
            for case, action_values in by_case.items():
                if not np.all(np.isfinite(action_values)):
                    fail("cut_end_load_transfer", "nonfinite transferred joint action")
                for direction, value in zip(("FX", "FY", "FZ", "MX", "MY", "MZ"), action_values, strict=True):
                    if value:
                        model.add_node_load(name, direction, float(value), case=case)
            combined = {combo: sum((by_case[case]*factor for case, factor in sorted(factors.items())),
                                   np.zeros(6)).tolist() for combo, factors in sorted(combos.items())}
            if any(not np.all(np.isfinite(values)) for values in combined.values()):
                fail("cut_end_load_transfer", "nonfinite combined joint action")
            cut_nodes[name] = {"point_mm": list(point),
                               "actions_by_load_case": {case: values.tolist() for case, values in sorted(by_case.items())},
                               "combinations": combined}
        cut_load_report = {
            "schema": cut_load_source["schema"], "basis_ref": cut_load_source["basis_ref"],
            "scope": "declared_cut_interval_external_load_transfer_not_joint_stiffness_or_capacity",
            "source_sha256": _digest({"declaration": cut_load_source, "structure_layout_sha256": layout.layout_sha256,
                                      "section_fit": raw["section_fit"], "member_loads": loads}),
            "load_count": len(load_ids), "nodes": cut_nodes, "capacity_approval": False,
        }
    physical_weight_report: dict[str, Any] | None = None
    if physical_case is not None:
        from app.services.calculators.roof_section_fit import member_cut_offsets

        physical_rows = {}
        for identity, member in sorted(layout_members.items()):
            start_cut, end_cut = member_cut_offsets(member, raw["section_fit"]["cuts"][identity])
            axis_length = math.dist(member.start_mm, member.end_mm)
            body_length = axis_length - start_cut - end_cut
            area = sections[identity]["area_m2"]
            density = member_input[identity]["density_kn_m3"]
            volume = area*body_length/1000.
            axis_weight = area*axis_length/1000.*density
            weight = volume*density
            rate = area*density
            if not all(math.isfinite(v) and v > 0. for v in (volume, weight, rate, axis_weight)):
                fail(weight_field, "nonfinite or nonpositive member weight")
            start = np.asarray(member.start_mm)
            delta = np.asarray(member.end_mm)-start
            centre = start + delta*((start_cut+body_length/2)/axis_length)
            if not np.all(np.isfinite(centre)):
                fail(weight_field, "nonfinite member centroid")
            force = np.array([0., 0., -weight])
            model.add_member_dist_load(members[identity].name, "FZ", -rate, -rate,
                                       x1=start_cut/1000., x2=(axis_length-end_cut)/1000., case=physical_case)
            force_by_case[physical_case][:3] += force
            force_by_case[physical_case][3:] += np.cross(centre/1000., force)
            physical_rows[identity] = {"body_length_mm": body_length, "centroid_mm": centre.tolist(),
                "section_area_m2": area, "density_kn_m3": density, "body_volume_m3": volume,
                "weight_kn": weight, "analytical_axis_weight_kn": axis_weight}
        physical_weight_report = {
            "scope": "cut_body_gravity_on_analytical_axes_not_assembly_stiffness",
            "case": physical_case, "source_sha256": _digest({"declaration": raw[weight_field],
                "structure_layout_sha256": layout.layout_sha256, "section_fit": raw["section_fit"],
                "members": raw["members"]}), "members": physical_rows,
            "total_weight_kn": math.fsum(row["weight_kn"] for row in physical_rows.values()),
            "analytical_axis_weight_kn": math.fsum(row["analytical_axis_weight_kn"] for row in physical_rows.values()),
        }
        if not np.all(np.isfinite(force_by_case[physical_case])):
            fail(weight_field, "nonfinite total member weight wrench")
        loaded_cases.add(physical_case)
    for bearing_id, link in bearing_links.items():
        elements = link_elements[bearing_id]
        case = link["case"]
        # Preserve the legacy single-element rate exactly. New numerical
        # segments retain the actual circular area, length and density.
        rate = link["weight_kn"]/(elements[0].L() if len(elements)==1 else link["length_mm"]/1000.)
        for element in elements:
            model.add_member_dist_load(element.name, "FZ", -rate, -rate, case=case)
        force = np.array([0., 0., -link["weight_kn"]])
        centre = (np.asarray(link["axis_point_mm"])+np.asarray(link["contact_mm"]))/2000.
        force_by_case[case][:3] += force
        force_by_case[case][3:] += np.cross(centre,force)
        loaded_cases.add(case)
    joint_weight_report: dict[str, Any] | None = None
    contact_weight_wrenches: dict[str, Any] = {}
    contact_weight_sources: dict[str, list[dict[str, Any]]] = {}
    if "joint_self_weight" in raw:
        field = "joint_self_weight"
        weight_source = raw[field]
        if (not isinstance(weight_source, dict) or set(weight_source) != {"schema", "case", "joints"}
                or weight_source["schema"] not in ("scaffold.roof_joint_self_weight/1",
                                                   "scaffold.roof_joint_self_weight/2")):
            fail(field, "explicit joint weight source and load case required")
        routed_weight = weight_source["schema"] == "scaffold.roof_joint_self_weight/2"
        if routed_weight:
            contact_weight_wrenches = {bid: np.zeros(6) for bid in bearing_links}
            contact_weight_sources = {bid: [] for bid in bearing_links}
        case = text(weight_source["case"], field+".case")
        if case not in cases:
            fail(field, "unknown load case")
        joint_rows = weight_source["joints"]
        if not isinstance(joint_rows, list) or len(joint_rows) != len(nodes):
            fail(field, "one weight inventory for every actual node required")
        points_by_node = {name: point for point, name in nodes.items()}
        weight_nodes: dict[str, Any] = {}
        component_ids: set[str] = set(link_components)
        embedded_plate_ids = {b.seat_footprint["plate_id"] for b in bearings
                              if b.seat_footprint and "embedded_plate" in b.seat_footprint}
        if embedded_plate_ids & component_ids:
            fail(field, "embedded support plate cannot be a roof link component")
        for joint in joint_rows:
            if not isinstance(joint, dict) or set(joint) != {"node_id", "point_mm", "assembly_ref", "components"}:
                fail(field, "complete joint identity and component inventory required")
            node_id = text(joint["node_id"], field+".node_id")
            point = joint["point_mm"]
            if (node_id not in points_by_node or node_id in weight_nodes or not isinstance(point, list)
                    or len(point) != 3 or tuple(number(v, field+".point_mm") for v in point) != points_by_node[node_id]):
                fail(field, "weight inventory must identify a distinct actual node")
            assembly_ref = text(joint["assembly_ref"], field+".assembly_ref")
            components = joint["components"]
            if not isinstance(components, list) or not components or len(components) > 2048-len(component_ids):
                fail(field, "bounded nonempty component inventory required")
            force = np.zeros(3)
            moment = np.zeros(3)
            for component in components:
                component_fields = {"id", "volume_mm3", "density_kn_m3", "material_basis_ref", "centroid_mm"}
                if routed_weight:
                    component_fields.add("load_application")
                if not isinstance(component, dict) or set(component) != component_fields:
                    fail(field, "explicit component volume, density, centroid and versioned load application required")
                contact_id = None
                if routed_weight:
                    application = component["load_application"]
                    if application == {"kind": "joint_axis"}:
                        pass
                    elif (isinstance(application, dict) and set(application) == {"kind", "bearing_id"}
                          and application["kind"] == "bearing_contact"
                          and isinstance(application["bearing_id"], str)):
                        contact_id = application["bearing_id"]
                        if contact_id not in bearing_links or bearing_nodes[contact_id]["node_id"] != node_id:
                            fail(field, "contact weight must reference the actual bearing at this joint")
                    else:
                        fail(field, "explicit joint_axis or actual bearing contact load application required")
                identity = text(component["id"], field+".component.id")
                if identity in embedded_plate_ids:
                    fail(field, "embedded support plate weight belongs to support design, not roof joint weight")
                if identity in component_ids:
                    fail(field, "duplicate joint weight component")
                component_ids.add(identity)
                text(component["material_basis_ref"], field+".component.material_basis_ref")
                volume = number(component["volume_mm3"], field+".component.volume_mm3", positive=True)
                density = number(component["density_kn_m3"], field+".component.density_kn_m3", positive=True)
                centroid = component["centroid_mm"]
                if not isinstance(centroid, list) or len(centroid) != 3:
                    fail(field, "three centroid coordinates in mm required")
                centre = np.array([number(v, field+".component.centroid_mm") for v in centroid])/1000.
                weight = volume/1e9*density
                if not math.isfinite(weight) or weight <= 0.:
                    fail(field, "component weight outside finite positive range")
                weight_force = np.array([0., 0., -weight])
                if contact_id is None:
                    force += weight_force
                    moment += np.cross(centre - np.asarray(points_by_node[node_id])/1000., weight_force)
                else:
                    # A component attached to the lower plate loads the actual
                    # contact node, not the upper end of the shaft. Retain its
                    # eccentric gravity moment at that datum.
                    contact_point = np.asarray(bearing_links[contact_id]["contact_mm"])/1000.
                    contact_weight_wrenches[contact_id] += np.r_[
                        weight_force, np.cross(centre-contact_point, weight_force)]
                    contact_weight_sources[contact_id].append(component)
                force_by_case[case][:3] += weight_force
                force_by_case[case][3:] += np.cross(centre, weight_force)
            wrench = np.concatenate((force, moment))
            if not np.all(np.isfinite(wrench)) or not np.all(np.isfinite(force_by_case[case])):
                fail(field, "nonfinite joint weight wrench")
            for direction, value in zip(("FX", "FY", "FZ", "MX", "MY", "MZ"), wrench, strict=True):
                if value:
                    model.add_node_load(node_id, direction, float(value), case=case)
            weight_nodes[node_id] = {"point_mm": point, "assembly_ref": assembly_ref,
                                     "weight_kn": float(-force[2]), "moment_at_node_knm": moment.tolist()}
        if set(weight_nodes) != set(points_by_node):
            fail(field, "one weight inventory for every actual node required")
        total_weight = math.fsum(row["weight_kn"] for row in weight_nodes.values())
        contact_weight_report = {}
        if routed_weight:
            for bid, wrench in sorted(contact_weight_wrenches.items()):
                if not np.all(np.isfinite(wrench)):
                    fail(field, "nonfinite bearing contact weight wrench")
                support_name = bearing_nodes[bid]["support_node_id"]
                for direction, value in zip(("FX", "FY", "FZ", "MX", "MY", "MZ"), wrench, strict=True):
                    if value:
                        model.add_node_load(support_name, direction, float(value), case=case)
                component_source = sorted(contact_weight_sources[bid], key=lambda row: row["id"])
                contact_weight_report[bid] = {
                    "point_mm": bearing_links[bid]["contact_mm"],
                    "component_ids": [row["id"] for row in component_source],
                    "source_sha256": _digest(component_source),
                    "weight_kn": float(-wrench[2]),
                    "moment_at_contact_knm": wrench[3:].tolist(),
                }
                bearing_links[bid]["contact_component_weight_source_sha256"] = contact_weight_report[bid]["source_sha256"]
            total_weight = math.fsum([*(row["weight_kn"] for row in weight_nodes.values()),
                                      *(row["weight_kn"] for row in contact_weight_report.values())])
        if not math.isfinite(total_weight):
            fail(field, "nonfinite total joint weight")
        joint_weight_report = {"scope": "declared_component_volume_and_density_not_assembly_verification",
                               "source_sha256": _digest(weight_source), "case": case,
                               "total_weight_kn": total_weight, "nodes": dict(sorted(weight_nodes.items())),
                               **({"bearing_contacts": contact_weight_report} if routed_weight else {})}
        loaded_cases.add(case)
    pressure_report = None
    if "roof_normal_pressure_transfer" in raw:
        from app.services.calculators.roof_normal_pressure_transfer import pressure_transfer

        field = "roof_normal_pressure_transfer"
        if not fitted_faces or raw["schema"] != CANONICAL_SCHEMA:
            fail(field, "canonical fitted physical bodies required for attachment stations")
        pressure_report = pressure_transfer(plane, layout, raw["section_fit"]["cuts"], raw[field])
        pressure_cases = set(pressure_report["surface_resultants"])
        if not pressure_cases <= set(cases) or pressure_cases & loaded_cases:
            fail(field, "distinct declared pressure cases must not duplicate other source loads")
        for attachment in pressure_report["attachments"]:
            element = members[attachment["member_id"]]
            for case, action in attachment["cases"].items():
                pressure_wrench = (*action["force_kn"], *action["moment_knm"])
                if not all(math.isfinite(value) for value in pressure_wrench):
                    fail(field, "nonfinite attachment wrench")
                for direction, value in zip(("FX", "FY", "FZ", "MX", "MY", "MZ"), pressure_wrench, strict=True):
                    if value:
                        model.add_member_pt_load(element.name, direction, value,
                                                 attachment["station_mm"]/1000., case=case)
        for case, resultant in pressure_report["surface_resultants"].items():
            force_by_case[case] += np.r_[resultant["force_kn"], resultant["moment_knm"]]
        loaded_cases.update(pressure_cases)
    piecewise_loads = physical_case is not None or pressure_report is not None
    if loaded_cases != set(cases):
        fail("load_cases", "every declared case requires actual nonzero source loads")
    for name, factors in sorted(combos.items()):
        model.add_load_combo(name, dict(sorted(factors.items())) if raw["schema"] == CANONICAL_SCHEMA else factors)
    try:
        model.analyze_linear(log=False, check_stability=True)
    except Exception as error:
        # Pinned upstream uses base Exception for singular/unstable matrices.
        if type(error) is Exception and any(word in str(error).lower() for word in ("unstable", "singular")):
            fail("solver", str(error))
        raise
    coupling_report = None
    if "coupled_plate_contacts" in raw:
        from app.services.calculators.roof_embedded_plate_fem import contact_plate_models, recouple_frame_contacts

        coupling = raw["coupled_plate_contacts"]
        column_coupling = isinstance(coupling, dict) and coupling.get("schema") == "scaffold.roof_coupled_plate_contacts/3"
        expected_fields = {"schema", "basis_ref", "support_stack", "column_stacks"} if column_coupling else {"schema", "basis_ref"}
        if (not isinstance(coupling, dict) or set(coupling) != expected_fields
                or coupling["schema"] not in ("scaffold.roof_coupled_plate_contacts/1",
                                               "scaffold.roof_coupled_plate_contacts/2",
                                               "scaffold.roof_coupled_plate_contacts/3")
                or raw["schema"] != CANONICAL_SCHEMA or not fitted_faces
                or set(bearing_links) != {b.id for b in bearings} or not 1 <= len(bearings) <= 8):
            fail("coupled_plate_contacts", "canonical fitted finite links at every actual support required")
        text(coupling["basis_ref"], "coupled_plate_contacts.basis_ref")
        contacts = []
        for bearing in sorted(bearings, key=lambda b: b.id):
            bid = bearing.id
            source = support_input[bid]
            embedded = (bearing.seat_footprint or {}).get("embedded_plate", {})
            basis = embedded.get("anchor_calculation_basis", {})
            if (not all(source["restraints"].values()) or "contact_stiffness" in source
                    or basis.get("schema") != "scaffold.roof_embedded_anchor_calculation_basis/3"):
                fail("coupled_plate_contacts", "six datum DOFs and actual flexible plate basis required; no parallel spring")
            plate = contact_plate_models(basis, embedded["anchor_fit"], source["bearing_link"])[-1]
            contacts.append((bearing_nodes[bid]["support_node_id"], plate, source["bearing_link"]["case"]))
        # /1 is retained for frozen experimental replay. /2 distinguishes
        # solver reference constraints from actual six-DOF contact mobility.
        if coupling["schema"] in ("scaffold.roof_coupled_plate_contacts/2", "scaffold.roof_coupled_plate_contacts/3"):
            for link in bearing_links.values():
                link["reference_restraints_at_contact"] = link["restraints_at_contact"].copy()
                link["restraints_at_contact"] = dict.fromkeys(DOFS, False)
                link["coupled_plate_contacts"] = coupling.copy()
        stacks = None
        if column_coupling:
            from app.services.calculators.roof_support_stack_stiffness import build_stacks

            stacks = build_stacks(coupling, props["structure_bearings"]["bearings"], composition,
                                  contacts, bearing_nodes, {bid: link["contact_mm"] for bid, link in bearing_links.items()})
        coupling_report = {"schema": coupling["schema"], "basis_ref": coupling["basis_ref"],
                           "scope": ("coupled_elastic_plate_and_gross_unbraced_fixed_base_column_stack_trial"
                                     if column_coupling else "coupled_fine_mesh_elastic_plate_declared_springs_only"),
                           "cases": recouple_frame_contacts(model, contacts, combos, stacks=stacks),
                           "capacity_approval": False,
                           **({"column_stacks": coupling["column_stacks"],
                               "unverified": ["cracked_RC_stiffness_and_second_order", "floor_loads_and_bracing",
                                              "actual_foundation_restraint_and_resistance",
                                              "support_steel_rebar_mass_and_local_interface_compatibility"]}
                              if column_coupling else {})}

    node_results: list[dict[str, Any]] = []
    equilibrium: dict[str, Any] = {}
    for point, name in nodes.items():
        node = model.nodes[name]
        node_results.append({"id": name, "point_mm": list(point),
            "displacements": {case: [float(getattr(node, dof)[case]) for dof in DOFS] for case in sorted(combos)},
            "reactions": {case: [float(getattr(node, "Rxn"+dof)[case]) for dof in ("FX", "FY", "FZ", "MX", "MY", "MZ")]
                          for case in sorted(combos)}})
    support_results = {}
    for bearing_id, link in bearing_links.items():
        name = bearing_nodes[bearing_id]["support_node_id"]
        node = model.nodes[name]
        support_results[name] = {"id": name, "point_mm": link["contact_mm"],
            "displacements": {case: [float(getattr(node, dof)[case]) for dof in DOFS] for case in sorted(combos)},
            "reactions": {case: [float(getattr(node, "Rxn"+dof)[case]) for dof in ("FX","FY","FZ","MX","MY","MZ")]
                          for case in sorted(combos)}}
        link["contact_node"] = support_results[name]
        if "contact_stiffness" in link:
            spring_checks = {}
            for case, movement in support_results[name]["displacements"].items():
                reaction = support_results[name]["reactions"][case]
                predicted = {dof: -k*movement[DOFS.index(dof)]
                             for dof, k in link["contact_stiffness"]["stiffness"].items()}
                if any(not math.isclose(value, reaction[DOFS.index(dof)], rel_tol=1e-8, abs_tol=1e-7)
                       for dof, value in predicted.items()):
                    fail("solver.bearing_link."+bearing_id, "contact spring reaction differs from declared law")
                spring_checks[case] = predicted
            link["contact_stiffness_reactions"] = spring_checks
        parts = []
        for element in link_elements[bearing_id]:
            if len(element.sub_members) != 1:
                fail("solver.bearing_link", "link intersects another analytical node")
            part, = element.sub_members.values()
            parts.append(part)
        axis_actions = {}
        shaft_contact_actions = {}
        flexibility_checks = {}
        resistance_cases = {}
        link_source = support_input[bearing_id]["bearing_link"]
        for case in sorted(combos):
            part_actions = [-part.F(case).reshape(2,6) for part in parts]
            link_end_actions = np.stack((part_actions[0][0],part_actions[-1][1]))
            if any(not np.allclose(first[1]+second[0],0.,rtol=0.,atol=1e-7)
                   for first,second in pairwise(part_actions)):
                fail("solver.bearing_link."+bearing_id, "internal numerical link equilibrium failed")
            axis_actions[case] = link_end_actions[0].tolist()
            reaction = np.asarray(support_results[name]["reactions"][case])
            factor = combos[case].get(link["case"],0.)
            weight_force = np.array([0.,0.,-link["weight_kn"]*factor])
            # The reaction is the total contact wrench; remove the direct
            # contact component load when checking the bare shaft balance.
            shaft_reaction = reaction
            if bearing_id in contact_weight_wrenches:
                shaft_reaction = reaction + factor*contact_weight_wrenches[bearing_id]
                shaft_contact_actions[case] = link_end_actions[1].tolist()
            arm = (np.asarray(link["contact_mm"])-np.asarray(link["axis_point_mm"]))/1000.
            expected = np.r_[shaft_reaction[:3]+weight_force,
                             shaft_reaction[3:]+np.cross(arm,shaft_reaction[:3])+np.cross(arm/2,weight_force)]
            if (not np.allclose(link_end_actions[1]+shaft_reaction,0.,rtol=0.,atol=1e-7)
                    or not np.allclose(link_end_actions[0],expected,rtol=1e-8,atol=1e-7)):
                fail("solver.bearing_link."+bearing_id, "link/contact force or moment equilibrium failed")
            if "strength_basis" in link_source:
                from app.services.calculators.roof_bearing_link_mechanics import circular_link_resistance_case

                resistance_cases[case] = circular_link_resistance_case(
                    link_source, link_end_actions[0].tolist(), link_end_actions[1].tolist(),
                    length_mm=link["length_mm"], lower_landing=link.get("lower_weld_landing"))
            if "end_flexibility" in link:
                from app.services.calculators.roof_bearing_link_mechanics import relative_end_motion

                top = np.array([
                    float(getattr(model.nodes[bearing_nodes[bearing_id]["node_id"]],dof)[case])
                    for dof in DOFS])
                bottom = np.array(support_results[name]["displacements"][case])
                measured = top-bottom
                measured[:3] -= np.cross(bottom[3:],-arm)
                predicted_motion = np.asarray(relative_end_motion(
                    link["end_flexibility"],(-link_end_actions[0,:3]).tolist(),
                    (-link_end_actions[0,3:]).tolist(),float(weight_force[2]),
                ))
                if not np.allclose(measured,predicted_motion,rtol=1e-8,atol=1e-10):
                    fail("solver.bearing_link."+bearing_id, "shear-flexible end compliance differs from independent solution")
                flexibility_checks[case] = {
                    "actual_relative_motion":measured.tolist(),
                    "analytical_relative_motion":predicted_motion.tolist(),
                    "residual":(measured-predicted_motion).tolist(),
                }
        link["axis_actions"] = axis_actions
        if resistance_cases:
            link["section_resistance_check"] = {
                "schema": ("scaffold.civil.circular_link_resistance_report/2" if "stability_basis" in link_source
                           else "scaffold.civil.circular_link_resistance_report/1"),
                "scope": "nominal_prismatic_section_and_declared_annular_weld_bounds_only",
                "basis": link_source["strength_basis"],
                "combinations": resistance_cases,
                "unverified": ["actual_end_stress_and_receiving_plate_resistance",
                               "weld_execution_fit_and_attachment_mass_consistency",
                               "shaft_stability_and_full_assembly_serviceability"],
                "preliminary_source_complete": False,
                "capacity_approval": False,
            }
        if bearing_id in contact_weight_wrenches:
            link["shaft_contact_actions"] = shaft_contact_actions
        if "end_flexibility" in link:
            link["end_flexibility_checks"] = flexibility_checks
    for case, factors in sorted(combos.items()):
        factor_items = sorted(factors.items()) if raw["schema"] == CANONICAL_SCHEMA else factors.items()
        applied = sum((force_by_case[key]*factor for key, factor in factor_items), np.zeros(6))
        reaction = np.zeros(6)
        reaction_magnitude = np.zeros(6)
        for node in (*node_results, *support_results.values()):
            vector = np.array(node["reactions"][case])
            arm_moment = np.cross(np.array(node["point_mm"])/1000, vector[:3])
            reaction += np.concatenate((vector[:3], vector[3:] + arm_moment))
            reaction_magnitude += np.concatenate((np.abs(vector[:3]), np.abs(vector[3:]) + np.abs(arm_moment)))
        residual = applied+reaction
        # Scale each balance by the forces or moments participating in that component,
        # including opposing support actions which cancel to zero net applied load.
        tolerance = 1e-8 + 1e-8*np.maximum(np.abs(applied), reaction_magnitude)
        if not np.all(np.isfinite(tolerance)) or not np.all(np.abs(residual) <= tolerance):
            fail("solver.equilibrium."+case,
                 f"reaction force/moment imbalance: force residual {residual[:3].tolist()} kN, "
                 f"moment residual {residual[3:].tolist()} kN*m")
        equilibrium[case] = {"applied_force_kn": applied[:3].tolist(), "applied_moment_knm": applied[3:].tolist(),
                             "residual_force_kn": residual[:3].tolist(), "residual_moment_knm": residual[3:].tolist()}
        if coupling_report is not None and coupling_report["schema"] == "scaffold.roof_coupled_plate_contacts/3":
            from app.services.calculators.roof_support_stack_stiffness import floor_resultant_about_global_origin

            # Include the plate weight, net concrete weight, and any floor
            # actions outside the roof-frame ledger in the whole-system balance.
            full_applied = applied.copy()
            full_reaction = np.zeros(6)
            for bid, link in bearing_links.items():
                name = bearing_nodes[bid]["support_node_id"]
                stack = coupling_report["cases"][case]["column_stack_replay"][name]
                plate = link["contact_mm"]
                local_plate = next(p for n, p, _ in contacts if n == name)
                weight = -local_plate.gravity.sum()/1000. + stack["net_concrete_self_weight_kn"]
                f = np.array([0., 0., -weight*stack["weight_factor"]])
                full_applied += np.r_[f, np.cross(np.asarray(plate)/1000., f)]
                if "floor_transfer" in stack:
                    full_applied += floor_resultant_about_global_origin(stack)
                r = np.asarray(stack["base_reaction_kn_knm"])
                full_reaction += np.r_[r[:3], r[3:]+np.cross(np.asarray(stack["base_point_mm"])/1000., r[:3])]
            total_residual = full_applied+full_reaction
            if not np.allclose(total_residual, 0., rtol=0., atol=1e-5):
                fail("solver.equilibrium."+case, "roof, plate and actual gross column stack total balance failed")
            coupling_report["cases"][case]["whole_load_path_equilibrium"] = {
                "applied_kn_knm": full_applied.tolist(), "base_reactions_kn_knm": full_reaction.tolist(),
                "residual_kn_knm": total_residual.tolist()}
    def recover_member_results(analysis_members: dict[str, Any], *, physical_cut_bodies: bool = False) -> list[dict[str, Any]]:
        """Same validated member methods for centre-axis and cut-port models."""
        member_results: list[dict[str, Any]] = []
        for identity, element in sorted(analysis_members.items()):
            results: dict[str, dict[str, Any]] = {}
            for case in sorted(combos):
                row: dict[str, Any] = {"axial_kn": [float(element.min_axial(case)), float(element.max_axial(case))]}
                row["torque_x_knm"] = [float(element.min_torque(case)), float(element.max_torque(case))]
                for key, direction, method in (("shear_y_kn", "Fy", "shear"), ("shear_z_kn", "Fz", "shear"),
                                               ("moment_y_knm", "My", "moment"), ("moment_z_knm", "Mz", "moment")):
                    row[key] = [float(getattr(element, "min_"+method)(direction, case)),
                                float(getattr(element, "max_"+method)(direction, case))]
                row["midspan_local_displacement_m"] = [float(element.deflection(direction, element.L()/2, case))
                                                        for direction in ("dx", "dy", "dz")]
                for direction in ("dx", "dy", "dz"):
                    row["local_"+direction+"_range_m"] = _displacement_range(
                        element, direction, case, f"{owner}:members.{identity}.{case}.{direction}",
                        partial=piecewise_loads)
                if relative_diagnostic is not None:
                    from app.services.calculators.roof_section_fit import member_cut_offsets

                    cut_start, cut_end = ((0.,0.) if physical_cut_bodies else
                                          member_cut_offsets(layout_members[identity],raw["section_fit"]["cuts"][identity]))
                    row["relative_deflection_diagnostics"] = _cut_body_relative_deflection(
                        element,case,f"{owner}:members.{identity}.{case}",cut_start,cut_end,piecewise_loads)
                results[case] = row
            rating = member_input[identity].get("axial_compression_rating")
            if "axial_compression_rating" in member_input[identity]:
                field = f"members.{identity}.axial_compression_rating"
                required = {"profile_id", "material", "basis_ref", "restraint_basis_ref", "axes", "torsional_resistance_kn"}
                if not isinstance(rating, dict) or set(rating) != required:
                    fail(field, "complete section, material, restraint and resistance inventory required")
                source = member_input[identity]
                if (source["section"].get("kind") != "declared_catalog" or rating["material"] != source["material"]
                        or rating["profile_id"] != source["section"]["profile_id"]):
                    fail(field, "rating must match the analyzed catalog section and material")
                for key in ("basis_ref", "restraint_basis_ref"):
                    text(rating[key], field+"."+key)
                capacities = [number(rating["torsional_resistance_kn"], field+".torsional_resistance_kn", positive=True)]
                axes = rating["axes"]
                if not isinstance(axes, dict) or set(axes) != {"local_y", "local_z"}:
                    fail(field+".axes", "both local buckling axes required")
                for axis, limit in axes.items():
                    if not isinstance(limit, dict) or set(limit) != {"buckling_length_m", "table_length_m", "resistance_kn"}:
                        fail(field+"."+axis, "declared effective length and its catalog rating required")
                    length = number(limit["buckling_length_m"], field+".buckling_length_m", positive=True)
                    if number(limit["table_length_m"], field+".table_length_m", positive=True) < length:
                        fail(field+"."+axis, "catalog length shorter than declared buckling length")
                    capacities.append(number(limit["resistance_kn"], field+".resistance_kn", positive=True))
                resistance = min(capacities)
                for result in results.values():
                    demand = max(0., result["axial_kn"][1])
                    result["axial_compression_check"] = {"demand_kn": demand, "resistance_kn": resistance,
                                                          "passes": demand <= resistance}
            source = member_input[identity]
            if "section_bending_rating" in source:
                rating = source["section_bending_rating"]
                field = f"members.{identity}.section_bending_rating"
                if (not isinstance(rating, dict)
                        or set(rating) - {"reduced_moment_row", "linear_interaction_basis_ref"} != {"basis_ref", "material", "profile_id", "local_y_knm", "local_z_knm"}
                        or source["section"].get("kind") != "declared_catalog"
                        or source["section"]["profile_id"] != rating["profile_id"] or source["material"] != rating["material"]):
                    fail(field, "both local section resistances and matching catalog profile and grade required")
                text(rating["basis_ref"], field+".basis_ref")
                for axis in ("y", "z"):
                    key = f"local_{axis}_knm"
                    capacity = number(rating[key], field+"."+key, positive=True)
                    for result in results.values():
                        demand = max(map(abs, result[f"moment_{axis}_knm"]))
                        result.setdefault("uniaxial_section_bending_checks", {})[axis] = {
                            "demand_knm": demand, "resistance_knm": capacity, "passes": demand <= capacity}
                if "reduced_moment_row" in rating:
                    reduced = rating["reduced_moment_row"]
                    if not isinstance(reduced, dict) or set(reduced) != {
                            "basis_ref", "plastic_axial_resistance_kn", "axial_ratio_limit", "local_y_knm", "local_z_knm"}:
                        fail(field+".reduced_moment_row", "a complete tabulated reduced-moment row is required")
                    text(reduced["basis_ref"], field+".reduced_moment_row.basis_ref")
                    plastic = number(reduced["plastic_axial_resistance_kn"], field+".plastic_axial_resistance_kn", positive=True)
                    limit = number(reduced["axial_ratio_limit"], field+".axial_ratio_limit", positive=True)
                    if limit > 1:
                        fail(field+".axial_ratio_limit", "tabulated ratio cannot exceed one")
                    for axis in ("y", "z"):
                        key = f"local_{axis}_knm"
                        resistance = number(reduced[key], field+".reduced_moment_row."+key, positive=True)
                        if resistance > rating[key]:
                            fail(field+".reduced_moment_row."+key, "reduced resistance exceeds pure bending resistance")
                        for result in results.values():
                            ratio = max(map(abs, result["axial_kn"])) / plastic
                            moment = result["uniaxial_section_bending_checks"][axis]["demand_knm"]
                            result.setdefault("reduced_moment_checks", {})[axis] = {
                                "axial_ratio": ratio, "table_ratio_limit": limit, "resistance_knm": resistance,
                                "within_table": ratio <= limit, "passes": ratio <= limit and moment <= resistance,
                            }
                if "linear_interaction_basis_ref" in rating:
                    reference = text(rating["linear_interaction_basis_ref"], field+".linear_interaction_basis_ref")
                    if "reduced_moment_row" not in rating:
                        fail(field, "combined section screening requires the axial resistance and classification interval")
                    for result in results.values():
                        axial = result["reduced_moment_checks"]["y"]
                        # Independent extrema bound the sum at every station in this combination.
                        terms = {"axial": axial["axial_ratio"]}
                        for axis, check in result["uniaxial_section_bending_checks"].items():
                            terms[axis] = check["demand_knm"] / check["resistance_knm"]
                        utilization = math.fsum(terms.values())
                        result["linear_section_interaction"] = {
                            "basis_ref": reference, "terms": terms, "utilization_upper_bound": utilization,
                            "within_table": axial["within_table"],
                            "within_linear_bound": axial["within_table"] and utilization <= 1.,
                        }
            if "rhs_shear_basis" in source:
                basis = source["rhs_shear_basis"]
                catalog = catalog_for(identity) or {}
                field = f"members.{identity}.rhs_shear_basis"
                if (catalog.get("kind") != "rectangular_hollow_catalog" or not isinstance(basis, dict)
                        or set(basis) != {"profile_id", "material", "basis_ref", "yield_mpa", "gamma_m0", "wt_cm3"}
                        or basis["profile_id"] != catalog["profile_id"] or basis["material"] != source["material"]):
                    fail(field, "matching hollow section, grade, torsional modulus and resistance basis required")
                text(basis["basis_ref"], field+".basis_ref")
                shear_strength = number(basis["yield_mpa"], field+".yield_mpa", positive=True) / (
                    math.sqrt(3.) * number(basis["gamma_m0"], field+".gamma_m0", positive=True))
                width, depth = catalog["width_mm"], catalog["depth_mm"]
                area = sections[identity]["area_m2"]
                shear_resistances = {
                    "shear_y_kn": 1000.*shear_strength*area*depth/(depth+width),
                    "shear_z_kn": 1000.*shear_strength*area*width/(depth+width),
                    "torque_x_knm": shear_strength*number(basis["wt_cm3"], field+".wt_cm3", positive=True)/1000.,
                }
                if not all(math.isfinite(v) and v > 0 for v in shear_resistances.values()):
                    fail(field, "nonfinite or zero resistance")
                for result in results.values():
                    ratios = {k: max(map(abs, result[k]))/v for k,v in shear_resistances.items()}
                    result["rhs_shear_torsion_screen"] = {
                        "resistances": shear_resistances.copy(), "demand_ratios": ratios,
                        "sum_of_absolute_ratios": math.fsum(ratios.values()),
                    }
            if "rhs_member_stability_basis" in source:
                from app.services.calculators.roof_member_stability import (
                    rhs_stability_checks,
                )

                stability = rhs_stability_checks(
                    source["rhs_member_stability_basis"], source,
                    catalog_for(identity) or {}, element.L(), results,
                )
                for case, check in stability.items():
                    results[case]["rhs_member_stability_check"] = check
            member_results.append({"member_id": identity, "span_m": element.L(), "section": sections[identity],
                                   "section_depth_global": element.T()[1, :3].tolist(), "combinations": results})
        return member_results

    member_results = recover_member_results(members)
    results_by_node = {row["id"]: row for row in node_results}
    contact_demands: dict[str, dict[str, Any]] = {}
    for bearing in sorted(bearings, key=lambda row: row.id):
        binding = bearing_nodes[bearing.id]
        result = (support_results[binding["support_node_id"]] if bearing.id in bearing_links
                  else results_by_node[binding["node_id"]])
        report_contact_point = (bearing.seat_footprint["centroid_mm"] if fitted_faces and bearing.seat_footprint
                                else bearing.contact_mm)
        offset_m = (np.array(result["point_mm"]) - np.array(report_contact_point)) / 1000
        combinations = {}
        for case, reaction in result["reactions"].items():
            force = -np.array(reaction[:3])
            moment = -np.array(reaction[3:]) + np.cross(offset_m, force)
            combinations[case] = {"force_kn": force.tolist(), "moment_knm": moment.tolist()}
        contact_demands[bearing.id] = {"contact_mm": list(report_contact_point), "combinations": combinations}
        if bearing.seat_footprint is not None:
            contact_demands[bearing.id]["seat_footprint"] = bearing.seat_footprint
        embedded_plate = (bearing.seat_footprint or {}).get("embedded_plate")
        support = support_input[bearing.id]
        if embedded_plate is not None:
            contact_demands[bearing.id]["embedded_contact_application_sha256"] = _digest({
                "bearing_id": bearing.id, "column_id": bearing.column_id,
                "seat_footprint": bearing.seat_footprint, "bearing_link": support["bearing_link"],
                "restraints": support["restraints"], "action_datum": "embedded_plate_top",
                **({"contact_component_weight_source_sha256": bearing_links[bearing.id]["contact_component_weight_source_sha256"]}
                   if bearing.id in contact_weight_wrenches else {}),
                **({"contact_stiffness": support["contact_stiffness"]} if "contact_stiffness" in support else {}),
                **({"coupled_plate_contacts": raw["coupled_plate_contacts"]}
                   if coupling_report is not None and raw["coupled_plate_contacts"]["schema"] in (
                       "scaffold.roof_coupled_plate_contacts/2", "scaffold.roof_coupled_plate_contacts/3") else {}),
                **({"restraint_basis_ref": support["restraint_basis_ref"]}
                   if "restraint_basis_ref" in support else {}),
            })
            # This is wrench transport, not a contact-pressure calculation.
            # Support/embedded steel self-weight is the support designer's
            # responsibility; it is not a load on the roof's physical stem.
            underside = embedded_plate["bottom_centroid_mm"]
            arm = (np.asarray(report_contact_point)-np.asarray(underside))/1000.
            contact_demands[bearing.id]["embedded_plate_bottom_demand"] = {
                "scope": "roof_load_wrench_transport_only_excludes_support_self_weight",
                "datum_mm": underside,
                "combinations": {
                    case: {"force_kn": row["force_kn"],
                           "moment_knm": (np.asarray(row["moment_knm"])+np.cross(arm,row["force_kn"])).tolist()}
                    for case,row in combinations.items()
                },
            }
            if "anchor_calculation_basis" in embedded_plate:
                from app.services.calculators.roof_embedded_anchor_contact import assess_anchor_contact

                from app.services.calculators.roof_contact_qualification import (
                    is_qualification_selector,
                )

                if "contact_envelope" in support and not is_qualification_selector(support["contact_envelope"]):
                    fail("supports."+bearing.id, "incomplete anchor calculation cannot be used as a contact envelope")
                contact_demands[bearing.id]["anchor_contact_calculation"] = assess_anchor_contact(
                    embedded_plate["anchor_calculation_basis"],embedded_plate["anchor_fit"],
                    contact_demands[bearing.id]["embedded_plate_bottom_demand"]["combinations"],
                    **({"bearing_link":support["bearing_link"],
                        "weight_factors":{case: factors.get(support["bearing_link"]["case"],0.)
                                          for case,factors in combos.items()}}
                       if embedded_plate["anchor_calculation_basis"]["schema"] ==
                          "scaffold.roof_embedded_anchor_calculation_basis/3" else {}),
                )
        if coupling_report is not None:
            calc = contact_demands[bearing.id]["anchor_contact_calculation"]
            calculated = calc["cases"]
            name = bearing_nodes[bearing.id]["support_node_id"]
            series = coupling_report["schema"] == "scaffold.roof_coupled_plate_contacts/3"
            if series:
                calc["unverified"].append("actual_column_stack_strength_stiffness_foundation_and_other_actions")
                calc["column_stack_replay_sha256"] = _digest({
                    case: row["column_stack_replay"][name] for case, row in coupling_report["cases"].items()})
            for case, row in calculated.items():
                motion = np.asarray(row["flexible_plate_check"]["top_work_conjugate_motion_mm_rad"])
                coupled_case = coupling_report["cases"][case]
                actual_motion = np.asarray(coupled_case["relative_plate_motion_m_rad" if series else "contact_motion_m_rad"][name])
                actual_motion[:3] *= 1000.
                if not np.allclose(actual_motion, motion, rtol=2e-6, atol=2e-7):
                    fail("coupled_plate_contacts", "independent contact replay disagrees with coupled frame motion")
                if series:
                    # Check the true transmitted wrench, including separately
                    # applied plate weight, against the independent stack solve.
                    action = combinations[case]
                    top = np.array([*action["force_kn"], *action["moment_knm"]])
                    plate = row["flexible_plate_check"]
                    top[2] -= plate["plate_weight_kn"]*plate["plate_weight_factor"]
                    stack = coupled_case["column_stack_replay"][name]
                    if not np.allclose(top, stack["top_action_kn_knm"], rtol=1e-7, atol=2e-6):
                        fail("coupled_plate_contacts", "independent column stack wrench differs from plate reaction")
        if bearing.id in bearing_links:
            contact_demands[bearing.id]["bearing_link_source_sha256"] = bearing_links[bearing.id]["source_sha256"]
        if "vertical_contact_rating" in support:
            rating = support["vertical_contact_rating"]
            path = "supports."+bearing.id+".vertical_contact_rating"
            if not isinstance(rating, dict) or set(rating) != {"compression_kn", "uplift_kn", "basis_ref"}:
                fail(path, "both directional ratings and their source are required")
            reference = text(rating["basis_ref"], path+".basis_ref")
            compression = number(rating["compression_kn"], path+".compression_kn")
            uplift = number(rating["uplift_kn"], path+".uplift_kn")
            if min(compression, uplift) < 0:
                fail(path, "directional resistance cannot be negative")
            contact_demands[bearing.id]["vertical_check"] = {
                "basis_ref": reference, "compression_kn": compression, "uplift_kn": uplift,
                "combinations": {
                    case: {"compression_demand_kn": max(0., -row["force_kn"][2]),
                           "uplift_demand_kn": max(0., row["force_kn"][2]),
                           "passes": -compression <= row["force_kn"][2] <= uplift}
                    for case, row in combinations.items()
                },
            }
        if "contact_envelope" in support:
            path = "supports."+bearing.id+".contact_envelope"
            from app.services.calculators.roof_contact_qualification import (
                is_qualification_selector,
                replay_contact_qualification,
            )

            envelope = support["contact_envelope"]
            qualification = None
            if is_qualification_selector(envelope):
                qualified_source = replay_contact_qualification(
                    envelope, raw, bearing.id, bearing.column_id, contact_demands[bearing.id])
                envelope = qualified_source["envelope"]
                qualification = qualified_source["receipt"]
            envelope_fields = {"schema", "column_id", "detail_ref", "basis_ref", "positive_limits", "negative_limits"}
            if embedded_plate is not None:
                envelope_fields.update(("geometry_source_sha256", "application_sha256", "action_datum",
                                        "source_document_sha256"))
                if (not isinstance(envelope, dict) or set(envelope) != envelope_fields
                        or envelope["schema"] != "scaffold.roof_bearing_contact_envelope/2"):
                    fail(path, "embedded plate requires a source-bound signed contact envelope /2")
                footprint = bearing.seat_footprint
                assert footprint is not None
                if (envelope["geometry_source_sha256"] != footprint["geometry_source_sha256"]
                        or envelope["application_sha256"] != contact_demands[bearing.id]["embedded_contact_application_sha256"]
                        or envelope["action_datum"] != "embedded_plate_top"):
                    fail(path, "embedded plate contact envelope differs from actual geometry or top datum")
                from app.services.calculators.roof_fitted_joints import _verify_rating_document

                _verify_rating_document(envelope["source_document_sha256"], set())
            elif (not isinstance(envelope, dict) or set(envelope) != envelope_fields
                  or envelope["schema"] != "scaffold.roof_bearing_contact_envelope/1"):
                fail(path, "complete signed contact envelope required")
            if envelope["column_id"] != bearing.column_id:
                fail(path, "rating must reference the actual bearing column")
            components = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
            limits = {}
            for sign in ("positive_limits", "negative_limits"):
                row = envelope[sign]
                if not isinstance(row, dict) or set(row) != set(components):
                    fail(path+"."+sign, "six global action limits required")
                limits[sign] = {key: number(row[key], path+"."+sign+"."+key) for key in components}
                if min(limits[sign].values()) < 0.:
                    fail(path+"."+sign, "directional limit magnitude cannot be negative")
            if qualification is not None and "vertical_check" not in contact_demands[bearing.id]:
                compression = limits["negative_limits"]["fz_kn"]
                uplift = limits["positive_limits"]["fz_kn"]
                contact_demands[bearing.id]["vertical_check"] = {
                    "basis_ref": text(envelope["basis_ref"], path+".basis_ref"),
                    "compression_kn": compression, "uplift_kn": uplift,
                    "combinations": {
                        case: {"compression_demand_kn": max(0., -row["force_kn"][2]),
                               "uplift_demand_kn": max(0., row["force_kn"][2]),
                               "passes": -compression <= row["force_kn"][2] <= uplift}
                        for case, row in combinations.items()},
                }
            if "vertical_check" in contact_demands[bearing.id]:
                vertical = contact_demands[bearing.id]["vertical_check"]
                if (limits["positive_limits"]["fz_kn"] != vertical["uplift_kn"]
                        or limits["negative_limits"]["fz_kn"] != vertical["compression_kn"]):
                    fail(path, "contact envelope and vertical rating disagree")
            checks = {}
            for case, row in combinations.items():
                action = dict(zip(components, (*row["force_kn"], *row["moment_knm"]), strict=True))
                action_utilization: dict[str, float | None] = {}
                for key, demand in action.items():
                    limit = limits["positive_limits" if demand >= 0. else "negative_limits"][key]
                    action_utilization[key] = abs(demand)/limit if limit else (0. if demand == 0. else None)
                try:
                    total = (None if any(value is None for value in action_utilization.values()) else
                             math.fsum(value for value in action_utilization.values() if value is not None))
                except OverflowError:
                    fail(path, "contact utilization exceeds finite calculation range")
                if total is not None and not math.isfinite(total):
                    fail(path, "contact utilization exceeds finite calculation range")
                checks[case] = {
                    "utilization_by_action": action_utilization, "utilization": total,
                    "unsupported_actions": [key for key, value in action_utilization.items() if value is None],
                    "passes": total is not None and total <= 1.,
                }
                if qualification is not None:
                    shortfalls = qualification["component_shortfalls_by_case"][case]
                    checks[case]["component_shortfalls"] = shortfalls
                    checks[case]["passes"] = bool(checks[case]["passes"] and not shortfalls)
            contact_demands[bearing.id]["contact_envelope_check"] = {
                "scope": "declared_global_linear_contact_envelope",
                "column_id": bearing.column_id,
                "detail_ref": text(envelope["detail_ref"], path+".detail_ref"),
                "basis_ref": text(envelope["basis_ref"], path+".basis_ref"),
                **({key: envelope[key] for key in ("geometry_source_sha256", "application_sha256", "action_datum",
                                                   "source_document_sha256")}
                   if embedded_plate is not None else {}),
                **limits, "combinations": checks,
                **({"issued_qualification_replay": qualification} if qualification is not None else {}),
            }

    saved = props.get(REPORT_KEY)
    saved_schema = saved.get("schema") if isinstance(saved, dict) else None
    legacy_schemas = {f"scaffold.roof_frame_analysis_report/{n}" for n in (1, 2, 3)}
    joint_actions: dict[str, list[dict[str, Any]]] = {}
    fitted_nodes: dict[str, dict[str, Any]] = {}
    faces_by_end: dict[tuple[str, tuple[float, ...]], dict[str, Any]] = {}
    if saved_schema in legacy_schemas and ("connection_end_details" in raw or released or fit_report is not None):
        fail("report", "legacy report cannot represent declared end details, releases or section fit")
    if saved_schema not in legacy_schemas:
        for member_id, element in sorted(members.items()):
            for part in element.sub_members.values():
                by_case = {case: -part.F(case).reshape(2, 6) for case in sorted(combos)}
                for end_index, (node, opposite) in enumerate(((part.i_node, part.j_node), (part.j_node, part.i_node))):
                    joint_actions.setdefault(node.name, []).append({
                        "member_id": member_id, "toward_node": opposite.name,
                        "combinations": {case: vector[end_index].tolist() for case, vector in by_case.items()},
                    })
        links_by_node = {bearing_nodes[key]["node_id"]: link for key,link in bearing_links.items()}
        for node in node_results:
            if fitted_faces:
                from app.services.calculators.roof_fitted_joints import fitted_end

                point = tuple(node["point_mm"])
                ends_at_node = []
                for row in joint_actions[node["id"]]:
                    member = layout_members[row["member_id"]]
                    face = fitted_end(member, raw["section_fit"]["cuts"][member.id], point,
                                      tuple(results_by_node[row["toward_node"]]["point_mm"]), row["combinations"])
                    faces_by_end[(member.id, point)] = face
                    ends_at_node.append(face)
                fitted_nodes[node["id"]] = {"point_mm": list(point), "ends": ends_at_node}
            for case, reaction in node["reactions"].items():
                forces = np.array([member_end["combinations"][case] for member_end in joint_actions[node["id"]]])
                residual = forces.sum(axis=0) + reaction
                magnitudes = np.abs(forces).sum(axis=0) + np.abs(reaction)
                if joint_weight_report is not None:
                    weight_node = joint_weight_report["nodes"][node["id"]]
                    factor = combos[case].get(joint_weight_report["case"], 0.)
                    applied = factor*np.array([0., 0., -weight_node["weight_kn"],
                                               *weight_node["moment_at_node_knm"]])
                    residual += applied
                    magnitudes += np.abs(applied)
                    fitted_nodes[node["id"]].setdefault("applied_joint_weight_actions", {})[case] = applied.tolist()
                if cut_load_report is not None:
                    applied = np.asarray(cut_load_report["nodes"][node["id"]]["combinations"][case])
                    residual += applied
                    magnitudes += np.abs(applied)
                    fitted_nodes[node["id"]].setdefault("applied_cut_end_load_actions", {})[case] = applied.tolist()
                if node["id"] in links_by_node:
                    link_action = np.asarray(links_by_node[node["id"]]["axis_actions"][case])
                    residual += link_action
                    magnitudes += np.abs(link_action)
                tolerance = 1e-8 + 1e-8 * magnitudes
                if not np.all(np.isfinite(tolerance)) or not np.all(np.abs(residual) <= tolerance):
                    fail("solver.joint_equilibrium."+node["id"]+"."+case, "member end actions do not balance reactions")
        if released:
            for identity, member_releases in sorted(end_releases.items()):
                for end, declaration in sorted(member_releases.items()):
                    node = nodes[tuple(declaration["point_mm"])]
                    actions = [row for row in joint_actions[node] if row["member_id"] == identity]
                    if len(actions) != 1:
                        fail("solver.end_release", "could not resolve the released physical end")
                    rotation = members[identity].T()[0:3, 0:3]
                    residuals = {}
                    for case, values in actions[0]["combinations"].items():
                        moments = np.asarray(values[3:])
                        local = rotation @ moments
                        residuals[case] = {axis: float(local[1 if axis == "local_y" else 2])
                                           for axis in declaration["axes"]}
                        if any(abs(value) > 1e-8 + 1e-8*np.linalg.norm(moments)
                               for value in residuals[case].values()):
                            fail("solver.end_release", f"nonzero moment on a released axis for {identity}/{end}/{case}")
                    declaration["local_moment_knm_by_combination"] = residuals
                    if "rotation_capacity_check" in declaration:
                        declaration["rotation_capacity_check"] = _end_rotation_check(
                            members[identity], end, results_by_node[node], declaration["rotation_capacity_check"],
                            partial=piecewise_loads,
                        )
        if "connection_end_details" in raw:
            details = raw["connection_end_details"]
            if not isinstance(details, list) or not details:
                fail("connection_end_details", "nonempty list of source-bound end details required")
            pending = {(member_end["member_id"], tuple(results_by_node[node]["point_mm"]),
                        tuple(results_by_node[member_end["toward_node"]]["point_mm"])): member_end
                       for node, ends in joint_actions.items() for member_end in ends}
            for index, detail in enumerate(details):
                field = f"connection_end_details[{index}]"
                required = {"member_id", "point_mm", "toward_mm", "detail_ref", "rating_ref"}
                if (not isinstance(detail, dict) or set(detail) not in (
                        required | {"symmetric_global_linear_limits"}, required | {"fillet_weld_group"})):
                    fail(field, "physical end, orientation, detail and directional rating required")
                identity = text(detail["member_id"], field+".member_id")
                detail_points: list[tuple[float, ...]] = []
                for key in ("point_mm", "toward_mm"):
                    if not isinstance(detail[key], list) or len(detail[key]) != 3:
                        fail(field+"."+key, "expected XYZ coordinates in mm")
                    detail_points.append(tuple(number(v, field+"."+key) for v in detail[key]))
                matched_end = pending.pop((identity, detail_points[0], detail_points[1]), None)
                if matched_end is None:
                    fail(field, "duplicate or unmatched directed physical member end")
                fitted = faces_by_end.get((identity, detail_points[0]))
                action_point = tuple(fitted["face_mm"]) if fitted else detail_points[0]
                end_actions = fitted["actions"] if fitted else matched_end["combinations"]
                if "fillet_weld_group" in detail:
                    from app.services.calculators.roof_connection_welds import (
                        fillet_weld_group_checks,
                    )

                    weld_report = fillet_weld_group_checks(
                        detail["fillet_weld_group"], member=layout_members[identity],
                        section=member_input[identity]["section"],
                        catalog=catalog_for(identity) or {},
                        origin_mm=action_point, toward_mm=detail_points[1],
                        depth_direction=members[identity].T()[1, :3].tolist(),
                        actions=end_actions,
                    )
                    matched_end["connection_end_check"] = {
                        "scope": "fillet_weld_group_only",
                        "detail_ref": text(detail["detail_ref"], field+".detail_ref"),
                        "rating_ref": text(detail["rating_ref"], field+".rating_ref"),
                        "fillet_weld_report": weld_report,
                        "utilization_by_combination": {
                            case: row["utilization"] for case, row in weld_report["combinations"].items()},
                        "within_declared_envelope": all(row["passes"] for row in weld_report["combinations"].values()),
                    }
                    continue
                limits = detail["symmetric_global_linear_limits"]
                components = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
                if not isinstance(limits, dict) or set(limits) != set(components):
                    fail(field, "six explicit symmetric global limits required")
                capacities = [number(limits[k], field+"."+k, positive=True) for k in components]
                case_utilizations: dict[str, float] = {}
                for case, values in end_actions.items():
                    try:
                        total = math.fsum(abs(v)/c for v, c in zip(values, capacities, strict=True))
                    except OverflowError:
                        fail(field, "connection demand exceeds finite calculation range")
                    if not math.isfinite(total):
                        fail(field, "connection demand exceeds finite calculation range")
                    case_utilizations[case] = total
                matched_end["connection_end_check"] = {
                    "detail_ref": text(detail["detail_ref"], field+".detail_ref"),
                    "rating_ref": text(detail["rating_ref"], field+".rating_ref"),
                    "symmetric_global_linear_limits": dict(zip(components, capacities, strict=True)),
                    "utilization_by_combination": case_utilizations,
                    "within_declared_envelope": all(u <= 1. for u in case_utilizations.values()),
                }
            connection_coverage = []
            for node, ends in sorted(joint_actions.items()):
                for member_end in ends:
                    check = member_end.get("connection_end_check")
                    connection_coverage.append({
                        "member_id": member_end["member_id"], "point_mm": results_by_node[node]["point_mm"],
                        "toward_mm": results_by_node[member_end["toward_node"]]["point_mm"],
                        "status": ("missing_detail" if check is None else
                                   "within_declared_envelope" if check["within_declared_envelope"] else
                                   "capacity_shortfall"),
                        **({"scope": check["scope"]} if check is not None and "scope" in check else {}),
                    })
    report = {"schema": "scaffold.roof_frame_analysis_report/4", "roof_plane_id": owner,
              "source_sha256": _digest(raw), "structure_layout_sha256": layout.layout_sha256,
              "bearing_source_sha256": raw["bearing_source_sha256"], "engine_version": ENGINE_VERSION,
              "scope": "declared_linear_elastic_demands_only", "joint_model": raw["joint_model"],
              "displacement_extrema_method": "linear_submember_field_stationary_points/1",
              "result_units": {"node_points": "mm", "translations": "m", "rotations": "rad",
                               "forces": "kN", "moments": "kN*m", "section_area": "m2", "section_inertia": "m4"},
              "support_idealisation": "column_head_bearings_at_axis_nodes_not_connection_design",
              "self_weight_application": "explicit_member_loads_only_not_automatically_added",
              "whole_roof_approval": False, "capacity_approval": False,
              "nodes": node_results, "members": member_results, "equilibrium": equilibrium,
              "bearing_nodes": dict(sorted(bearing_nodes.items())),
              "bearing_contact_demands": contact_demands}
    if joint_weight_report is not None:
        report["joint_self_weight"] = joint_weight_report
        report["self_weight_application"] = "explicit_member_loads_and_declared_joint_component_weights"
    if physical_weight_report is not None:
        report["physical_member_self_weight"] = physical_weight_report
        report["self_weight_application"] = ("cut_body_weight_and_declared_joint_component_weights"
            if joint_weight_report is not None else "cut_body_weight_on_analytical_axes")
        report["displacement_extrema_method"] = "piecewise_linear_load_field_stationary_points/1"
    if cut_load_report is not None:
        report["cut_end_load_transfer"] = cut_load_report
    if pressure_report is not None:
        report["roof_normal_pressure_transfer"] = pressure_report
        report["displacement_extrema_method"] = "piecewise_linear_load_field_stationary_points/1"
    if coupling_report is not None:
        report["coupled_plate_contacts"] = coupling_report
        if "rc_section_screen" in raw["coupled_plate_contacts"].get("support_stack",{}):
            from app.services.calculators.roof_support_stack_stiffness import screen_upper_rc_sections

            report["rc_section_screen"] = screen_upper_rc_sections(
                coupling_report,contact_demands,bearing_nodes,raw["coupled_plate_contacts"]["support_stack"])
    if solid_hub_report is not None:
        report["solid_bearing_hubs"] = solid_hub_report
    if receiver_report is not None:
        report["all_receiver_hubs"] = receiver_report
    if relative_diagnostic is not None:
        report["relative_deflection_diagnostics"] = {
            "schema": relative_diagnostic["schema"], "basis_ref": relative_diagnostic["basis_ref"],
            "scope": "transverse_displacement_relative_to_cut_body_chord_not_serviceability_verdict",
            "capacity_approval": False,
        }
    if bearing_links:
        report["bearing_links"] = dict(sorted(bearing_links.items()))
        report["support_idealisation"] = ("coupled_declared_elastic_plates_at_finite_link_contacts"
            if coupling_report is not None else "declared_finite_vertical_links_to_actual_contact_nodes")
        report["self_weight_application"] += "_and_declared_bearing_link_weights"
    if saved_schema in legacy_schemas:
        report["schema"] = saved_schema
    else:
        report["member_on_joint_global_actions"] = joint_actions
        if released:
            report["bending_end_release_checks"] = end_releases
        if fit_report is not None:
            report["section_fit_check"] = fit_report
        if "connection_end_details" in raw:
            report["connection_end_coverage"] = connection_coverage
        if fitted_faces:
            from app.services.calculators.roof_fitted_joints import assess_fitted_joints

            report["schema"] = "scaffold.roof_frame_analysis_report/5"
            report["fitted_joints"] = assess_fitted_joints(raw, report, fitted_nodes)
            report["fitted_joints"]["roof_geometry_sha256"] = layout.roof_geometry_sha256
    if saved_schema in ("scaffold.roof_frame_analysis_report/1", "scaffold.roof_frame_analysis_report/2"):
        if any({"vertical_check", "contact_envelope_check", "seat_footprint"} & row.keys()
               for row in contact_demands.values()):
            fail("report", "legacy report cannot represent supplied contact ratings")
        del report["bearing_contact_demands"]
        if saved_schema == "scaffold.roof_frame_analysis_report/1":
            del report["bearing_nodes"]
        report["schema"] = saved_schema
    if "multiport_joint_stiffness" in raw:
        from app.services.calculators.roof_multiport_reanalysis import replay

        if not fitted_faces or saved_schema in legacy_schemas:
            fail("multiport_joint_stiffness", "canonical fitted frame required")
        report["multiport_reanalysis"] = replay(
            raw,report,layout,layout_source,
            recover_members=lambda elements: recover_member_results(elements,physical_cut_bodies=True))
        if "multiport_qualification_catalog" in raw:
            from app.services.calculators.roof_multiport_qualification import replay as replay_qualification

            report["multiport_qualification"] = replay_qualification(raw,report,report["multiport_reanalysis"],plane=plane,composition=composition)
            if "calculated_local_interface_resistance" in raw:
                from app.services.calculators.roof_calculated_local_resistance import calculate

                report["calculated_local_interface_resistance"] = calculate(raw, report, report["multiport_reanalysis"])

        policy = raw.get("coupled_plate_contacts", {}).get("support_stack", {}).get("rc_section_screen", {}).get("cage_search")
        if policy is not None:
            from app.services.calculators.roof_rc_stack_design import screen_physical_stack

            report["rc_stack_cage_search"] = screen_physical_stack(raw, report, report["multiport_reanalysis"], policy)
        if (raw.get("calculated_local_interface_resistance", {}).get("schema")
                == "scaffold.roof_calculated_local_interface_resistance/7"
                and "level2_assembly_evidence" in raw):
            from app.services.calculators.roof_level2_assembly_evidence import (
                evaluate_level2_assembly_evidence,
            )

            report["level2_assembly_evidence"] = evaluate_level2_assembly_evidence(
                plane, raw, report, report["multiport_reanalysis"]
            )
        if raw.get("calculated_local_interface_resistance", {}).get("schema") in (
            "scaffold.roof_calculated_local_interface_resistance/3",
            "scaffold.roof_calculated_local_interface_resistance/4",
            "scaffold.roof_calculated_local_interface_resistance/5",
            "scaffold.roof_calculated_local_interface_resistance/6",
            "scaffold.roof_calculated_local_interface_resistance/7",
        ):
            from app.services.calculators.roof_multiport_qualification import attach_calculated_design

            attach_calculated_design(raw, report, report["multiport_reanalysis"])
    try:
        json.dumps(report, allow_nan=False)
    except ValueError:
        fail("solver", "nonfinite analysis result")
    if REPORT_KEY in props and props[REPORT_KEY] != report:
        fail("report", "saved analysis differs from actual source recomputation")
    return report
