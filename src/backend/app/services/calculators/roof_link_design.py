"""Prepare physical shaft resistance extensions without altering local stiffness.

The effective length and position tolerance are explicit design assumptions,
not inferred from a demand or proof of global stability. This adapter only
changes the resistance declaration; the canonical frame is solved again.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

import numpy as np

from app.services.calculators.roof_multiport_reanalysis import digest, physical_source_digest

V3 = "scaffold.roof_vertical_bearing_link/3"
V4 = "scaffold.roof_vertical_bearing_link/4"


def fail(message: str) -> None:
    raise ValueError("ROOF_LINK_DESIGN: "+message)


def flat_shaft_end_gap_bounds(
    diameter_mm: float,
    plate_separation_mm: tuple[float, float],
    cut_length_mm: tuple[float, float],
    max_tilt_rad: float,
) -> dict[str, float]:
    """Exact gap bounds for a centred, flat-ended shaft between parallel planes."""
    h_min, h_max = plate_separation_mm
    l_min, l_max = cut_length_mm
    values = (diameter_mm, h_min, h_max, l_min, l_max, max_tilt_rad)
    if (any(type(value) not in (int, float) or not math.isfinite(value) for value in values)
            or min(diameter_mm, h_min, l_min) <= 0 or h_max < h_min or l_max < l_min
            or not 0 <= max_tilt_rad < math.pi / 2):
        fail("finite positive shaft dimensions and closed tilt bounds required")

    # A tilted end disk projects a vertical radius of (D/2) sin(theta).
    # Maximize L cos(theta) + D sin(theta) over the declared tilt interval.
    critical_tilt = min(max_tilt_rad, math.atan2(diameter_mm, l_max))
    full_extent = l_max * math.cos(critical_tilt) + diameter_mm * math.sin(critical_tilt)
    largest_gap = (h_max - l_min * math.cos(max_tilt_rad)
                   + diameter_mm * math.sin(max_tilt_rad)) / 2
    return {
        "minimum_gap_per_end_mm": (h_min - full_extent) / 2,
        "maximum_gap_per_end_mm": largest_gap,
        "interference_governing_tilt_rad": critical_tilt,
    }


def select_flat_shaft_cut_length(
    diameter_mm: float,
    plate_separation_mm: tuple[float, float],
    *,
    cut_tolerance_mm: float,
    max_tilt_rad: float,
    axial_centring_tolerance_mm: float,
    root_gap_per_end_mm: tuple[float, float],
) -> dict[str, Any]:
    """Size a flat shaft for all declared assembly conditions at both ends."""
    h_min, h_max = plate_separation_mm
    gap_min, gap_max = root_gap_per_end_mm
    values = (diameter_mm, h_min, h_max, cut_tolerance_mm, max_tilt_rad,
              axial_centring_tolerance_mm, gap_min, gap_max)
    if (any(type(value) not in (int, float) or not math.isfinite(value) for value in values)
            or min(diameter_mm, h_min) <= 0 or h_max < h_min
            or min(cut_tolerance_mm, axial_centring_tolerance_mm, gap_min) < 0
            or gap_max < gap_min or not 0 <= max_tilt_rad < math.pi / 2):
        fail("explicit finite fit and weld gap bounds required")

    # To avoid too small a gap, L cos(theta) + D sin(theta) must not
    # exceed the smallest separation less both reserved end gaps.
    clearance = h_min - 2 * (gap_min + axial_centring_tolerance_mm)
    if clearance <= 0:
        return {"status": "INFEASIBLE", "reason": "no_positive_axial_space"}
    critical_tilt = min(max_tilt_rad, math.asin(min(1., diameter_mm / clearance)))
    max_cut = (clearance - diameter_mm * math.sin(critical_tilt)) / math.cos(critical_tilt)

    # The largest opening uses the widest seat separation, shortest cut,
    # and largest tilt, with the adverse centring error at either end.
    min_cut = ((h_max + diameter_mm * math.sin(max_tilt_rad)
                + 2 * (axial_centring_tolerance_mm - gap_max)) / math.cos(max_tilt_rad))
    # Preserve the positive-length domain without presenting zero as an option.
    low = max(0., min_cut) + cut_tolerance_mm
    high = max_cut - cut_tolerance_mm
    if not (math.isfinite(low) and math.isfinite(high)):
        fail("finite derived cut length bounds required")
    if high < low or high <= cut_tolerance_mm:
        return {
            "status": "INFEASIBLE",
            "reason": "cut_length_constraints_do_not_overlap",
            "minimum_nominal_cut_mm": low,
            "maximum_nominal_cut_mm": high,
        }
    selected = low + (high - low) / 2
    cut_range = (selected - cut_tolerance_mm, selected + cut_tolerance_mm)
    gap = flat_shaft_end_gap_bounds(diameter_mm, plate_separation_mm, cut_range, max_tilt_rad)
    return {
        "status": "GEOMETRY_CANDIDATE",
        "minimum_nominal_cut_mm": low,
        "maximum_nominal_cut_mm": high,
        "selected_nominal_cut_mm": selected,
        "cut_length_interval_mm": list(cut_range),
        "minimum_gap_per_end_mm": gap["minimum_gap_per_end_mm"] - axial_centring_tolerance_mm,
        "maximum_gap_per_end_mm": gap["maximum_gap_per_end_mm"] + axial_centring_tolerance_mm,
    }


def annular_weld_tool_body_bounds(
    *,
    shaft_radius_mm: float,
    weld_leg_mm: float,
    pocket_clear_radius_mm: float,
    open_slab_height_mm: float,
    absolute_end_offset_mm: float,
    relative_radial_uncertainty_mm: float,
    tool_lead_mm: float,
    tool_body_length_mm: float,
    approach_angle_rad: float,
) -> dict[str, Any]:
    """Bound a radial capsule through a full revolution and vertical transfer."""
    values = (shaft_radius_mm, weld_leg_mm, pocket_clear_radius_mm, open_slab_height_mm,
              absolute_end_offset_mm, relative_radial_uncertainty_mm, tool_lead_mm,
              tool_body_length_mm, approach_angle_rad)
    if (any(type(value) not in (float, int) or not math.isfinite(value) for value in values)
            or min(shaft_radius_mm, weld_leg_mm, pocket_clear_radius_mm, tool_lead_mm, tool_body_length_mm) <= 0
            or min(open_slab_height_mm, absolute_end_offset_mm, relative_radial_uncertainty_mm) < 0
            or not 0 < approach_angle_rad < math.pi / 2):
        fail("finite positive geometry and tool approach dimensions required")
    radial = math.cos(approach_angle_rad)
    vertical = math.sin(approach_angle_rad)
    far = tool_lead_mm + tool_body_length_mm
    outer_spine = shaft_radius_mm + absolute_end_offset_mm + far * radial
    limits = {
        # Bound the existing shaft and nominal weld land as an annulus
        # throughout the transfer. The tool body clears even this overestimate.
        "shaft_and_nominal_weld": tool_lead_mm * radial - weld_leg_mm - relative_radial_uncertainty_mm,
        "pocket_wall": pocket_clear_radius_mm - outer_spine,
        "seat_plane": tool_lead_mm * vertical,
        "open_slab": (open_slab_height_mm - tool_body_length_mm * vertical) / 2,
    }
    return {
        "radius_limits_mm": limits,
        "limiting_condition": min(limits, key=limits.__getitem__),
        "maximum_body_radius_mm": max(0.0, min(limits.values())),
        "maximum_radial_spine_mm": outer_spine,
        "near_spine_height_mm": tool_lead_mm * vertical,
        "far_spine_height_mm": far * vertical,
    }


def review_flat_shaft_end_fit(raw: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """Recover the actual nominal gap and its sensitivity from the frozen fit record."""
    from app.services.calculators.roof_multiport_qualification import current_design_qualification
    from app.services.calculators.roof_receiver_geometry import vector

    qualification = current_design_qualification(report["multiport_qualification"])
    fit = report["all_receiver_hubs"]["declared_lateral_link_fit"]
    frame_sha256 = digest(raw)
    if (qualification is None or report["source_sha256"] != frame_sha256
            or fit["schema"] != "scaffold.roof_declared_lateral_link_fit/1"
            or fit["capacity_approval"] is not False):
        fail("current source-bound link fit required")
    links = report["bearing_links"]
    supports = {row["bearing_id"]: row["bearing_link"] for row in raw["supports"]}
    if (not links or len(supports) != len(raw["supports"])
            or set(links) != set(supports) or set(links) != set(fit["items"])):
        fail("complete actual shaft inventory required")
    rows = {}
    for bearing_id, shaft in sorted(links.items()):
        declaration = supports[bearing_id]
        landing = fit["items"][bearing_id]
        item = qualification["items"]["bearing_link:" + bearing_id]
        check = item["calculated_checks"]["declared_lateral_assembly_fit"]
        node = report["bearing_nodes"][bearing_id]["node_id"]
        plate = report["bearing_contact_demands"][bearing_id]["seat_footprint"]["embedded_plate"]
        upper = vector(landing["axis_point_mm"], (3,))
        lower = vector(landing["contact_mm"], (3,))
        if (declaration["schema"] != V4 or shaft["source_sha256"] != digest(declaration)
                or check["status"] != "PASS" or check["evidence_sha256"] != digest(landing)
                or landing["node_id"] != node or upper.tolist() != shaft["axis_point_mm"]
                or lower.tolist() != shaft["contact_mm"] or lower.tolist() != plate["top_centroid_mm"]
                or not np.allclose(upper[:2], lower[:2], rtol=0.0, atol=1e-6)
                or declaration["diameter_mm"] != shaft["section"]["diameter_mm"]):
            fail("shaft, pocket ceiling or bearing plate placement differs from frozen fit")
        height = float(upper[2] - lower[2])
        length = shaft["length_mm"]
        if type(length) not in (int, float) or not math.isclose(length, height, rel_tol=0.0, abs_tol=1e-6):
            fail("nominal shaft length must match the actual model datums")
        diameter = declaration["diameter_mm"]
        rows[bearing_id] = {
            "node_id": node,
            "upper_datum_mm": upper.tolist(),
            "lower_datum_mm": lower.tolist(),
            "nominal_plate_separation_mm": height,
            "nominal_modelled_shaft_length_mm": length,
            "diameter_mm": diameter,
            "nominal_axial_clearance_mm": height - length,
            **flat_shaft_end_gap_bounds(diameter, (height, height), (length, length), 0.0),
            "initial_axial_clearance_loss_mm_per_mrad": diameter / 1000,
            "status": "INCOMPLETE",
        }
    return {
        "schema": "scaffold.roof_flat_shaft_end_fit/1",
        "scope": "nominal_parallel_end_geometry_and_centring_comparison",
        "frame_source_sha256": frame_sha256,
        "lateral_fit_sha256": digest(fit),
        "items": rows,
        "unverified": [
            "fabricated_shaft_cut_length_interval",
            "installed_plate_separation_and_angular_tolerances",
            "weld_root_gap_and_access",
        ],
        "capacity_approval": False,
    }


def upper_annular_weld_landing(declaration: dict[str, Any], hub: dict[str, Any],
                               axis_point_mm: list[float]) -> dict[str, Any]:
    """Full weld footprint in the actual horizontal pocket ceiling.

    The radius includes the weld leg and explicit installation allowance.
    Halfspace distances bound the complete circular footprint, not a sampled
    polygon. This is geometry only; punching and end stress are not proved.
    """
    if declaration.get("schema") != V4:
        fail("extended link strength declaration required")
    origin = np.asarray(hub["point_mm"], dtype=float)
    if (origin.shape != (3,) or not np.isfinite(origin).all()
            or not np.allclose(origin, axis_point_mm, rtol=0., atol=1e-6)):
        fail("actual shaft upper axis must coincide with pocket ceiling")
    d = declaration["diameter_mm"]
    throat = declaration["strength_basis"]["welds"]["upper"]["throat_mm"]
    allowance = declaration["lower_weld_position_allowance_mm"]
    dimensions = (d, throat, allowance, hub["recess_half_width_mm"], hub["recess_half_depth_mm"])
    if (any(type(x) not in (int, float) or not math.isfinite(x) for x in dimensions)
            or min(d, throat, *dimensions[-2:]) <= 0. or allowance < 0.):
        fail("positive actual weld/ceiling dimensions and explicit allowance required")
    radius = d/2.+math.sqrt(2.)*throat+allowance
    # The pocket uses local z <= 0; z=0 is its horizontal ceiling.
    # Outer body halfspaces must also contain the full disk at that datum.
    planes = np.asarray(hub["outer_planes_local"], dtype=float)
    if planes.ndim != 2 or planes.shape[1] != 4 or not len(planes) or not np.isfinite(planes).all():
        fail("complete actual solid body planes required")
    lateral = np.linalg.norm(planes[:, :2], axis=1)
    if np.any(planes[:, 3] > 1e-6):
        fail("actual shaft centre lies outside solid envelope")
    limits = [-row[3]/n for row,n in zip(planes,lateral,strict=True) if n > 1e-12]
    if not limits:
        fail("finite outer radial limit required")
    pocket_limits = [float(dimensions[-2]), float(dimensions[-1])]
    if hub.get("faceted_corner_relief_mm"):
        pocket = np.asarray(hub["pocket_planes_local"], dtype=float)
        if pocket.ndim != 2 or pocket.shape[1] != 4 or not np.isfinite(pocket).all():
            fail("actual faceted pocket planes required")
        for row in pocket:
            n = np.linalg.norm(row[:2])
            if n > 1e-12:
                pocket_limits.append(float(-row[3]/n))
    available = min(*limits, *pocket_limits)
    # Positive material thickness above every point of the declared weld disk.
    upper = [float((-row[3]-radius*n)/row[2])
             for row,n in zip(planes,lateral,strict=True) if row[2] > 1e-12]
    if not upper:
        fail("actual solid material above pocket required")
    thickness = min(upper)
    return {"scope":"upper_solid_pocket_ceiling_weld_footprint_only",
            "available_radial_mm":available,"required_radial_mm":radius,
            "margin_mm":available-radius,"minimum_material_above_disk_mm":thickness,
            "within_bound":bool(available >= radius and thickness > 0.),
            "capacity_approval":False}


def prepare_extended_link_profile(snapshot: dict[str, Any], profile: dict[str, Any],
                                  *, effective_length_factor: float, gamma_m1: float,
                                  position_allowance_mm: float, basis_ref: str) -> dict[str, Any]:
    """Upgrade all actual shafts to V4 and rebind only unchanged local matrices."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    values=(effective_length_factor,gamma_m1,position_allowance_mm)
    if (any(type(x) not in (int,float) or not math.isfinite(x) for x in values)
            or not 1.<=effective_length_factor<=10. or not 1.<=gamma_m1<=3.
            or not 0.<=position_allowance_mm<=25.
            or not isinstance(basis_ref,str) or not basis_ref.strip()):
        fail("explicit bounded effective length, safety factor and weld allowance required")
    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if (not matrices or catalog not in (None,[])
            or any(k in g for k in ("joint_assessments_by_roof","joint_rating_catalog",
                  "joint_qualification_catalog","contact_qualification_catalog",
                  "contact_envelopes_by_column","vertical_contact_ratings_by_column"))):
        fail("complete unrated physical matrix seed required")
    before=propose_roof_framing(snapshot,candidate)["ancillary_geometry"]["roof_planes"]
    original={}
    for roof in before:
        rid=roof["id"]
        props=roof["properties"]
        raw=props["frame_analysis"]
        rows=g["bearing_links_by_roof"][rid]
        bearings=props["structure_bearings"]["bearings"]
        if (set(rows)!={b["column_id"] for b in bearings} or not bearings
                or any(row.get("schema")!=V3 for row in rows.values())):
            fail("all actual shafts must have V3 strength basis")
        original[rid]=raw
        for b in bearings:
            length=b["seat_below_axis_mm"]
            if type(length) not in (int,float) or not math.isfinite(length) or length<=0.:
                fail("actual positive shaft length required")
            rows[b["column_id"]].update(
                schema=V4,stability_basis={"basis_ref":basis_ref,
                    "effective_length_mm":length*effective_length_factor,"gamma_m1":gamma_m1},
                lower_weld_position_allowance_mm=position_allowance_mm)
    after=propose_roof_framing(snapshot,candidate)["ancillary_geometry"]["roof_planes"]
    if set(original)!=set(matrices) or set(original)!={r["id"] for r in after}:
        fail("actual roof inventory changed")
    for roof in after:
        rid=roof["id"]
        raw=roof["properties"]["frame_analysis"]
        restored=deepcopy(raw)
        for support in restored["supports"]:
            link=support["bearing_link"]
            if link["schema"]!=V4:
                fail("missing extended link in generated frame")
            link["schema"]=V3
            link.pop("stability_basis")
            link.pop("lower_weld_position_allowance_mm")
        if (physical_source_digest(restored)!=physical_source_digest(original[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(original[rid])):
            fail("physical source or previous matrix binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    if catalog is not None:
        g["multiport_qualification_catalog"]=catalog
    return candidate
