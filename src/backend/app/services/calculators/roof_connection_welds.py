"""Elastic end-plate fillet-weld groups from declared RHS face geometry.

Resistance follows SCI P362 8.3.3.1–8.3.3.3, using the simplified
EN 1993-1-8 4.5.3.3 method. Parent walls, plates and joint stiffness
require their own checks.
"""
from __future__ import annotations

import math
from typing import Any, NoReturn

from app.services.generators.roof_structure_model import RoofMemberAxis


CONNECTION_NOTE_MARKER = "ROOF_CONNECTION_CHECK"


def has_connection_note_source(frame: Any, bearings: Any = None) -> bool:
    from app.services.generators.roof_bearing_model import ASSEMBLY_SEAT_SCHEMA, HORIZONTAL_SEAT_SCHEMA

    if not isinstance(frame, dict):
        return False
    releases = frame.get("bending_end_releases")
    return ("connection_end_details" in frame or "section_fit" in frame or
            isinstance(bearings, dict) and bearings.get("schema") in (HORIZONTAL_SEAT_SCHEMA, ASSEMBLY_SEAT_SCHEMA) or
            isinstance(releases, list) and any(isinstance(row, dict) and "rotation_capacity" in row
                                               for row in releases))


def connection_note_lines(report: dict[str, Any] | None) -> tuple[str, ...]:
    """Compact shared CAD/PDF disclosure from a recomputed frame report."""
    if report is None:
        return ()
    physical = report.get("multiport_reanalysis")
    qualification = report.get("multiport_qualification")
    if physical is not None and qualification is not None:
        # The multiport result is authoritative for this opted-in report.
        # Do not show the legacy centre-axis weld demands as physical checks.
        counts = qualification["basic_component_screen"]["counts"]
        ratings = qualification["counts"]
        kinds = ("whole_joint", "bearing_link", "bearing_contact")
        basic = " | ".join(f"{counts[k]['pass']}/{counts[k]['required']}" for k in kinds)
        from app.services.calculators.roof_multiport_qualification import current_design_qualification

        design = current_design_qualification(qualification)
        if design is None:
            rated = " | ".join(f"{ratings[k]['within_issued_envelope']}/{ratings[k]['required']}" for k in kinds)
            title = "ISSUED ASSEMBLY RATINGS (JOINT / LINK / CONTACT)"
            verdict = "WITHIN ISSUED ENVELOPES" if qualification["all_items_within_issued_envelopes"] else "ENGINEER INPUT REQUIRED"
        else:
            rated = " | ".join(f"{design['counts'][k]['pass']}/{design['counts'][k]['required']}" for k in kinds)
            title = "LEVEL 2 ASSEMBLY RATINGS (JOINT / LINK / CONTACT)"
            verdict = "ASSEMBLY CHECKS COMPLETE" if design["all_items_pass"] else "ENGINEER INPUT REQUIRED"
        failed = sum(counts[k]["fail"] for k in kinds)
        incomplete = sum(counts[k]["incomplete"] for k in kinds)
        return (
            f"PHYSICAL FRAME | {physical['member_count']} MEMBERS | {physical['node_count']} JOINTS",
            "BASIC COMPONENT CHECKS (JOINT WELD / LINK / CONTACT)",
            basic + f" | FAIL {failed} | INCOMPLETE {incomplete}",
            title,
            rated + " | " + verdict,
            "PRELIMINARY - NOT FOR CONSTRUCTION",
        )
    rotation_axes = [
        result
        for ends in report.get("bending_end_release_checks", {}).values()
        for end in ends.values()
        for combination in end.get("rotation_capacity_check", {}).get("combinations", {}).values()
        for result in combination["axes"].values()
    ]
    rotation_notes: tuple[str, ...] = ()
    if rotation_axes:
        worst = max(rotation_axes, key=lambda result: result["utilization"])
        status = "SHORTFALL" if worst["utilization"] > 1. else "WITHIN DECLARED LIMIT"
        rotation_notes = (
            f"JOINT ROTATION {abs(worst['relative_rad'])*1000:.6g} / "
            f"{worst['directional_limit_rad']*1000:.6g} MRAD | {status}",
        )
    fit = report.get("section_fit_check")
    fit_notes = () if not fit else (
        f"MEMBER ENVELOPES | {len(fit['overlap_pairs'])} OVERLAPPING PAIRS",
    )
    footprints = [row["seat_footprint"]
                  for row in report.get("bearing_contact_demands", {}).values() if "seat_footprint" in row]
    seat_areas = [row["gross_overlap_mm2"] for row in footprints
                  if row.get("method") != "fitted_assembly_plate_overlap"]
    plate_areas = [row["gross_overlap_mm2"] for row in footprints
                   if row.get("method") == "fitted_assembly_plate_overlap"]
    seat_notes: tuple[str, ...] = (f"EAVE SEATS {len(seat_areas)} | MIN GROSS OVERLAP {min(seat_areas):.6g} MM2",) if seat_areas else ()
    if plate_areas:
        seat_notes += (f"ASSEMBLY SEAT PLATES {len(plate_areas)} | MIN GROSS CONTACT {min(plate_areas):.6g} MM2"
                       " | GEOMETRY ONLY",)
    if report.get("bearing_links"):
        link_assessment = report.get("fitted_joints") or {}
        if "bearing_link_checks" in link_assessment:
            missing_links = len(link_assessment["unverified_bearing_links"])
            short_links = len(link_assessment["bearing_link_shortfalls"])
            link_status = ("SHORTFALL" if short_links else "UNRATED" if missing_links
                           else "WITHIN DECLARED LINK LIMITS")
            seat_notes += (f"BEARING LINKS {len(report['bearing_links'])} | {link_status}"
                           f" | MISSING {missing_links} | SHORTFALLS {short_links}",)
        else:
            seat_notes += (f"BEARING LINKS {len(report['bearing_links'])} | CONTACT-DATUM DEMANDS ONLY | UNRATED",)
    ends = [end for rows in report.get("member_on_joint_global_actions", {}).values() for end in rows]
    joint_notes: tuple[str, ...] = ()
    assessment = report.get("fitted_joints")
    if assessment:
        joint_notes = (
            f"ASSEMBLY RATINGS MISSING {len(assessment['unrated_nodes'])}/{len(assessment['nodes'])}"
            f" | BEARING RATINGS MISSING {len(assessment['unrated_bearings'])}/{len(report['bearing_nodes'])}",
            "FITTED JOINTS | " + ("PRELIMINARY SOURCE COMPLETE" if assessment["preliminary_source_complete"]
                                   else "ENGINEER INPUT REQUIRED")
            + f" | ASSEMBLY SHORTFALLS {len(assessment['joint_shortfalls'])}",
        )
    welds = [(end, end["connection_end_check"]["fillet_weld_report"]) for end in ends
             if "fillet_weld_report" in end.get("connection_end_check", {})]
    if not welds:
        return joint_notes + rotation_notes + fit_notes + seat_notes
    end, case, controlling = max(
        ((end, case, result) for end, weld in welds for case, result in weld["combinations"].items()),
        key=lambda item: item[2]["utilization"],
    )
    missing = sum("connection_end_check" not in end for end in ends)
    status = "SHORTFALL" if controlling["utilization"] > 1. else "WITHIN DECLARED WELD LIMIT"
    stress_label = {"equivalent": "DIRECTIONAL EQ STRESS", "absolute_normal": "DIRECTIONAL NORMAL STRESS"}.get(
        controlling.get("controlling_criterion"), "STRESS")
    return (
        f"FILLET WELDS ONLY: {len(welds)} CHECKED | {status} | {missing} END DETAILS MISSING",
        f"{stress_label} {controlling['maximum_stress_mpa']:.6g} / RESISTANCE {controlling['resistance_mpa']:.6g} MPa"
        f" | UTIL {controlling['utilization']:.6g} | {status}",
        f"MEMBER {end['member_id']} | WELD {controlling['controlling_weld_id']} | CASE {case}",
        *joint_notes,
        *rotation_notes,
        *fit_notes,
        *seat_notes,
    )


def fillet_weld_group_checks(
    raw: Any, *, member: RoofMemberAxis, section: dict[str, Any], catalog: dict[str, Any],
    origin_mm: tuple[float, ...], toward_mm: tuple[float, ...],
    depth_direction: list[float], actions: dict[str, list[float]],
) -> dict[str, Any]:
    """Apply each six-component end action to a uniform-throat planar group."""
    import numpy as np
    from shapely.geometry import LineString

    def fail(message: str) -> NoReturn:
        raise ValueError(f"ROOF_FRAME_ANALYSIS:connection_fillet_welds:{member.id}: {message}")

    def number(value: Any, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            fail(f"{field} requires a finite number")
        try:
            result = float(value)
        except OverflowError:
            fail(f"{field} requires a finite number")
        if not math.isfinite(result):
            fail(f"{field} requires a finite number")
        return result

    fields = {
        "schema", "profile_id", "material", "basis_ref", "material_basis_ref",
        "wall_thickness_mm", "outer_corner_radius_mm", "throat_mm",
        "weaker_part_fu_mpa", "beta_w", "gamma_m2", "full_size_at_ends", "segments_mm",
    }
    if not isinstance(raw, dict) or raw.get("schema") not in (
            "scaffold.roof_connection_fillet_welds/1", "scaffold.roof_connection_fillet_welds/2"):
        fail("complete geometric, material and effective-weld inputs required")
    directional = raw["schema"] == "scaffold.roof_connection_fillet_welds/2"
    if directional:
        fields.update(("geometry", "directional_basis_ref"))
    if set(raw) != fields:
        fail("complete geometric, material and effective-weld inputs required")
    if directional and raw["geometry"] != "external_right_angle_equal_leg":
        fail("directional method requires an external right-angle equal-leg fillet")
    if (catalog.get("kind") != "rectangular_hollow_catalog"
            or section.get("kind") != "declared_catalog" or raw["profile_id"] != section.get("profile_id")
            or raw["profile_id"] != catalog.get("profile_id")
            or raw["material"] != member.material or raw["material"] != "S355"):
        fail("this method requires the actual declared S355 catalog section")
    references = ("basis_ref", "material_basis_ref", "directional_basis_ref") if directional else (
        "basis_ref", "material_basis_ref")
    for key in references:
        value = raw[key]
        if (not isinstance(value, str) or not value or value != value.strip()
                or len(value.encode()) > 512 or any(ord(c) < 32 for c in value)):
            fail(f"{key} requires a nonempty source reference")
    numeric = {key: number(raw[key], key) for key in (
        "wall_thickness_mm", "outer_corner_radius_mm", "throat_mm", "weaker_part_fu_mpa", "beta_w", "gamma_m2")}
    wall, radius, throat = (numeric[key] for key in ("wall_thickness_mm", "outer_corner_radius_mm", "throat_mm"))
    if (not 0 < wall <= radius < min(member.width_mm, member.depth_mm)/2
            or throat < 3. or throat*math.sqrt(2.) > wall):
        fail("this flat-face, equal-leg detail requires a 3 mm minimum throat fitting the declared wall and corners")
    if numeric["weaker_part_fu_mpa"] <= 0 or numeric["beta_w"] < .9 or numeric["gamma_m2"] < 1.25:
        fail("positive weaker-part strength and S355/UK partial factors required")
    if type(raw["full_size_at_ends"]) is not bool:
        fail("full-size start and termination condition must be explicit")
    segments = raw["segments_mm"]
    if not isinstance(segments, list) or not 2 <= len(segments) <= 16:
        fail("2 to 16 distinct straight fillet welds required")
    origin = np.array(origin_mm, dtype=float)
    normal = np.array(toward_mm, dtype=float) - origin
    normal /= np.linalg.norm(normal)
    depth = np.array(depth_direction, dtype=float)
    width = np.cross(normal, depth)
    dimensions = np.array([member.depth_mm, member.width_mm])/2
    lines: list[tuple[str, Any, Any, float]] = []
    projected_lines: list[LineString] = []
    directional_normals: dict[str, Any] = {}
    identities: set[str] = set()
    for segment in segments:
        if not isinstance(segment, dict) or set(segment) != {"id", "points_mm"}:
            fail("each weld needs an identity and two XYZ endpoints")
        identity = segment["id"]
        if not isinstance(identity, str) or not identity.strip() or identity in identities:
            fail("weld identities must be nonempty and unique")
        identities.add(identity)
        points = segment["points_mm"]
        if not isinstance(points, list) or len(points) != 2:
            fail("two XYZ endpoints required")
        if any(not isinstance(point, list) or len(point) != 3 for point in points):
            fail("XYZ coordinates must use mm")
        points = np.array([[number(v, identity+".points_mm") for v in point] for point in points])
        relative = points-origin
        if np.max(np.abs(relative @ normal)) > 1e-6:
            fail("weld lies outside its actual member end plane")
        face = np.column_stack((relative @ depth, relative @ width))
        flat_faces = [
            axis for axis in (0, 1)
            if np.all(np.abs(np.abs(face[:, axis])-dimensions[axis]) <= 1e-6)
            and abs(face[0, axis]-face[1, axis]) <= 1e-6
            and np.all(np.abs(face[:, 1-axis]) <= dimensions[1-axis]-radius+1e-6)
        ]
        if not flat_faces:
            fail("weld must follow one actual flat RHS face clear of the rounded corners")
        if directional:
            if len(flat_faces) != 1:
                fail("directional weld requires one unambiguous flat RHS face")
            face_axis, = flat_faces
            outward = math.copysign(1., float(face[0, face_axis])) * (depth, width)[face_axis]
            # Exterior right-angle equal-leg fillet: throat plane is
            # spanned by the weld axis and the sum of its two leg directions.
            directional_normals[identity] = (normal-outward)/math.sqrt(2.)
        projected = LineString(face)
        if any(projected.intersection(other).length > 1e-6 for other in projected_lines):
            fail("overlapping weld lengths cannot be counted twice")
        projected_lines.append(projected)
        delta = points[1]-points[0]
        length = float(np.linalg.norm(delta))
        reduction = 0. if raw["full_size_at_ends"] else throat
        effective = length-2*reduction
        if effective < max(30., 6*throat) or length > 150*throat:
            fail("effective weld length is below its minimum or requires a separate long-joint method")
        unit = delta/length
        lines.append((identity, points[0]+reduction*unit, points[1]-reduction*unit, effective))
    area = math.fsum(throat*line[3] for line in lines)
    centre = sum((throat*length*(a+b)/2 for _, a, b, length in lines), np.zeros(3))/area
    second = np.zeros((3, 3))
    for _, a, b, length in lines:
        mid = (a+b)/2-centre
        delta = b-a
        second += throat*length*(np.outer(mid, mid)+np.outer(delta, delta)/12)
    inertia = np.trace(second)*np.eye(3)-second
    eigenvalues = np.linalg.eigvalsh(inertia)
    if not np.all(np.isfinite(eigenvalues)) or eigenvalues[0] <= 1e-12*eigenvalues[-1]:
        fail("weld group cannot resist all three moment directions")
    strength = numeric["weaker_part_fu_mpa"]/(math.sqrt(3.)*numeric["beta_w"]*numeric["gamma_m2"])
    if not math.isfinite(strength) or strength <= 0:
        fail("weld resistance exceeds finite calculation range")
    equivalent_limit = math.sqrt(3.)*strength
    normal_limit = .9*numeric["weaker_part_fu_mpa"]/numeric["gamma_m2"]
    if directional and not all(math.isfinite(v) and v > 0. for v in (equivalent_limit, normal_limit)):
        fail("directional weld resistance exceeds finite calculation range")
    results = {}
    for case, action in actions.items():
        force = np.array(action[:3])*1000.
        moment = np.array(action[3:])*1_000_000. + np.cross(origin-centre, force)
        rotation = np.linalg.solve(inertia, moment)
        stresses = [
            (float(np.linalg.norm(force/area+np.cross(rotation, point-centre))), identity, point)
            for identity, a, b, _ in lines for point in (a, b)
        ]
        # The norm of an affine traction field is convex on each straight weld.
        # Its maximum occurs at an effective segment endpoint.
        maximum, weld_id, point = max(stresses, key=lambda row: row[0])
        utilization = maximum/strength
        if not math.isfinite(utilization):
            fail("weld stress exceeds finite calculation range")
        if directional:
            # EN 1993-1-8:2005 4.5.3.2 Eq 4.1. Root-concentrated
            # line group. Both utilization norms are convex along a
            # straight weld, so the endpoints bound the whole segment.
            directional_stresses: list[tuple[float, float]] = []
            criteria: list[tuple[float, float, float, str, str, Any]] = []
            for identity, first, last, _ in lines:
                throat_normal = directional_normals[identity]
                for at in (first, last):
                    traction = force/area+np.cross(rotation, at-centre)
                    signed_normal = float(traction @ throat_normal)
                    shear = float(np.linalg.norm(traction-signed_normal*throat_normal))
                    equivalent = math.hypot(signed_normal, math.sqrt(3.)*shear)
                    abs_normal = abs(signed_normal)
                    if not all(math.isfinite(v) for v in (equivalent, abs_normal, shear)):
                        fail("weld stress exceeds finite calculation range")
                    directional_stresses.append((equivalent, abs_normal))
                    criteria.extend((
                        (equivalent/equivalent_limit, equivalent, equivalent_limit, "equivalent", identity, at),
                        (abs_normal/normal_limit, abs_normal, normal_limit, "absolute_normal", identity, at),
                    ))
            ratio, stress, resistance, criterion, controlling_id, controlling_point = max(
                criteria, key=lambda row: row[0])
            if not math.isfinite(ratio):
                fail("weld stress exceeds finite calculation range")
            results[case] = {
                "maximum_stress_mpa": stress, "resistance_mpa": resistance,
                "utilization": ratio, "passes": ratio <= 1.,
                "controlling_weld_id": controlling_id, "point_mm": controlling_point.tolist(),
                "controlling_criterion": criterion,
                "maximum_equivalent_stress_mpa": max(row[0] for row in directional_stresses),
                "maximum_abs_normal_stress_mpa": max(row[1] for row in directional_stresses),
                "equivalent_resistance_mpa": equivalent_limit,
                "absolute_normal_resistance_mpa": normal_limit,
                "simplified_utilization": utilization,
            }
        else:
            results[case] = {
                "maximum_stress_mpa": maximum, "resistance_mpa": strength,
                "utilization": utilization, "passes": utilization <= 1.,
                "controlling_weld_id": weld_id, "point_mm": point.tolist(),
            }
    return {
        "schema": f"scaffold.roof_connection_fillet_weld_report/{2 if directional else 1}",
        "scope": "declared_flat_face_fillet_welds_only", "basis_ref": raw["basis_ref"],
        **({"directional_basis_ref": raw["directional_basis_ref"], "geometry": raw["geometry"],
            "throat_normals": {key: value.tolist() for key, value in directional_normals.items()}}
           if directional else {}),
        "material_basis_ref": raw["material_basis_ref"], "area_mm2": area,
        "centroid_mm": centre.tolist(), "inertia_mm4": inertia.tolist(),
        "effective_welds": [{"id": identity, "points_mm": [a.tolist(), b.tolist()], "length_mm": length}
                            for identity, a, b, length in lines],
        "combinations": results,
    }
