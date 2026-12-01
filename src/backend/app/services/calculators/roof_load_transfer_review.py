"""Reconcile a solved roof's declared surface actions with its frame loads."""
from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from app.services.calculators.roof_load_review_scope import fail, number
from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_normal_pressure_transfer import NET_INSET_SCHEMA


def _vector(values: Any, size: int) -> np.ndarray:
    vector = np.asarray(values, dtype=float)
    if vector.shape != (size,) or not np.isfinite(vector).all():
        fail("load transfer review requires finite force, moment and position")
    return vector


def _wrench(action: dict[str, Any], point_m: Any = (0., 0., 0.)) -> np.ndarray:
    force = _vector(action["force_kn"], 3)
    moment = _vector(action["moment_knm"], 3) + np.cross(_vector(point_m, 3), force)
    return np.concatenate((force, moment))


def _surface_resultants(solved, source, transfer):
    faces = {}
    for face in solved["faces"]:
        points = np.asarray(face["vertices_mm"], dtype=float) * .001
        p, q, r = points[:3]
        cross = np.cross(q - p, r - p)
        norm = np.linalg.norm(cross)
        if not np.isfinite(norm) or norm <= 0. or cross[2] == 0.:
            fail("load transfer review requires sloping or horizontal planar faces")
        normal = np.copysign(1., cross[2]) * cross / norm
        polygon = Polygon(points[:, :2])
        if (not polygon.is_valid or polygon.area <= 0.
                or not np.allclose((points-p) @ normal, 0., rtol=0., atol=1e-9)
                or not np.allclose(normal, face["normal"], rtol=0., atol=1e-9)):
            fail("load transfer face geometry or normal differs from its vertices")
        faces[face["id"]] = (polygon, normal, p)
    if not faces or len(faces) != len(solved["faces"]):
        fail("load transfer review requires distinct actual faces")

    totals = {case: np.zeros(6) for case in source["cases"]}
    zone_model = {}
    wind_faces = transfer["computed_outward_kn_m2_by_case"]
    if wind_faces.keys() != source["cases"].keys():
        fail("recorded normal pressure case inventory differs")
    for case, row in source["cases"].items():
        recorded = wind_faces[case]
        zone_model[case] = {}
        if recorded.keys() != row["pressure_zones"].keys():
            fail("recorded pressure zone inventory differs")
        covered = {fid: [] for fid in faces}
        for zone_id, zone in row["pressure_zones"].items():
            fid = zone["face_id"]
            polygon, normal, p = faces[fid]
            region = box(*(number(v) * .001 for v in zone["projected_bounds_mm"]))
            if region.area <= 0. or region.difference(polygon).area > 1e-9:
                fail("load transfer pressure zone lies outside its recorded face")
            covered[fid].append(region)
            # Outward traction is the opposite surface pressure minus the
            # external pressure on the sloping panel's actual area.
            outward = (number(zone["outward_kn_m2"]) if source["schema"] == NET_INSET_SCHEMA else
                       number(zone["q_opposite_kn_m2"]) * number(zone["c_opposite"])
                       - number(zone["q_external_kn_m2"]) * number(zone["c_external"]))
            if not np.isclose(outward, recorded[zone_id], rtol=1e-10, atol=1e-10):
                fail("recorded signed zone pressure differs from its surface inputs")
            zone_model[case][zone_id] = (fid, region, outward)
            x, y = region.centroid.coords[0]
            z = p[2] - np.dot(normal[:2], [x-p[0], y-p[1]]) / normal[2]
            force = outward * region.area / normal[2] * normal
            totals[case] += np.r_[force, np.cross([x, y, z], force)]
        for fid, parts in covered.items():
            union = unary_union(parts)
            if (faces[fid][0].symmetric_difference(union).area > 1e-9
                    or abs(sum(region.area for region in parts) - union.area) > 1e-9):
                fail("load transfer zones overlap or leave part of a face unloaded")

    for case, pressure in source["projected_vertical_kn_m2_by_case"].items():
        total = np.zeros(6)
        for polygon, _, _ in faces.values():
            x, y = polygon.centroid.coords[0]
            force = [0., 0., number(pressure) * polygon.area]
            total += np.r_[force, np.cross([x, y, 0.], force)]
        totals[case] = total
    return totals, faces, zone_model


def _attachment_wrench(patches, datum, faces, *, zones=None, vertical_pressure=None):
    """Recover the local force and couple from the saved panel portions."""
    from shapely.geometry import Point

    expected = np.zeros(6)
    for patch in patches:
        fid = patch["face_id"]
        polygon, normal, point = faces[fid]
        centroid = _vector(patch["centroid_mm"], 3) * .001
        area = number(patch["surface_area_m2"], positive=True)
        if zones is not None:
            owner, polygon, pressure = zones[patch["zone_id"]]
            if owner != fid:
                fail("attachment patch pressure zone belongs to another face")
            force = pressure * area * normal
        else:
            force = np.array([0., 0., vertical_pressure * area * normal[2]])
        if (not polygon.buffer(1e-9).covers(Point(*centroid[:2]))
                or not np.isclose((centroid-point) @ normal, 0., rtol=0., atol=1e-9)):
            fail("attachment patch centroid is outside its actual plane or pressure bounds")
        expected += np.r_[force, np.cross(centroid-datum, force)]
    return expected


def review_roof_load_transfer(
    plane: dict[str, Any], raw: dict[str, Any], report: dict[str, Any], gravity: dict[str, Any],
) -> dict[str, Any]:
    """Compare independently integrated surface loads, applied loads and reactions.

    This receipt verifies numerical load transfer of the declared input cases.
    Its scope does not extend to aerodynamic coefficient or load applicability.
    """
    source = raw["roof_normal_pressure_transfer"]
    transfer = report["roof_normal_pressure_transfer"]
    solved = plane["properties"]["solved_geometry"]
    physical = report["multiport_reanalysis"]
    frame_digest = digest(raw)
    if (report["source_sha256"] != frame_digest or gravity["frame_source_sha256"] != frame_digest
            or gravity["physical_response_sha256"] != digest(physical) or gravity["status"] != "PASS"
            or gravity["pressure_source_sha256"] != digest(source)
            or transfer["source_sha256"] != gravity["pressure_source_sha256"]
            or solved["geometry_sha256"] != transfer["roof_geometry_sha256"]):
        fail("load transfer review requires the same frozen frame, pressure and physical response")

    surface, faces, zone_model = _surface_resultants(solved, source, transfer)
    stations = Counter((member, station) for member, rows in source["stations_mm_by_member"].items()
                       for station in rows)
    attachments = transfer["attachments"]
    if (Counter((row["member_id"], row["station_mm"]) for row in attachments) != stations
            or any(row["cases"].keys() != surface.keys() for row in attachments)
            or transfer["surface_resultants"].keys() != surface.keys()):
        fail("load transfer attachment or load case inventory differs")
    applied = {case: np.zeros(6) for case in surface}
    for row in attachments:
        datum = _vector(row["axis_point_mm"], 3) * .001
        for case, action in row["cases"].items():
            if case in zone_model:
                expected = _attachment_wrench(row["zone_patches_by_case"][case], datum, faces, zones=zone_model[case])
            else:
                pressure = source["projected_vertical_kn_m2_by_case"][case]
                expected = _attachment_wrench(row["patches"], datum, faces, vertical_pressure=pressure)
            if not np.allclose(expected, _wrench(action), rtol=1e-9, atol=1e-8):
                fail(f"{case}: attachment wrench differs from its declared panel portions")
            applied[case] += _wrench(action, datum)
    for case, expected in surface.items():
        stored = _wrench(transfer["surface_resultants"][case])
        if not (np.allclose(expected, stored, rtol=1e-9, atol=1e-8)
                and np.allclose(expected, applied[case], rtol=1e-9, atol=1e-8)):
            fail(f"{case}: integrated surface differs from the recorded resultant or attachments")

    # Shift the reaction at the bottom of each embedded plate to the same
    # global origin as its external roof actions. The cut-port model stores
    # these as roof-on-support actions (opposite to support reactions).
    contacts = physical["contact_demands"]
    if contacts.keys() != report["bearing_contact_demands"].keys():
        fail("load transfer physical contact inventory differs")
    named = {**surface, "SELF_WEIGHT": _vector(gravity["nominal_action_wrenches_kn_knm"]["SELF_WEIGHT"], 6)}
    combinations = raw["load_combinations"]
    if (combinations.keys() != report["equilibrium"].keys() or combinations.keys() != physical["cases"].keys()
            or any(actions.keys() != combinations.keys() for actions in contacts.values())):
        fail("load transfer combination inventory differs")
    results = {}
    for case, factors in sorted(combinations.items()):
        row = report["equilibrium"][case]
        expected = sum((factor * named[name] for name, factor in factors.items()), np.zeros(6))
        frame_action = _vector([*row["applied_force_kn"], *row["applied_moment_knm"]], 6)
        bearing_action = sum((_wrench(actions[case], [
            .001 * item for item in report["bearing_contact_demands"][bid]["seat_footprint"]
            ["embedded_plate"]["bottom_centroid_mm"]
        ]) for bid, actions in contacts.items()), np.zeros(6))
        whole_residual = _vector(physical["cases"][case]["whole_equilibrium_residual_kn_knm"], 6)
        if not (np.allclose(expected, frame_action, rtol=1e-9, atol=2e-6)
                and np.allclose(expected, bearing_action, rtol=1e-8, atol=2e-6)
                and np.allclose(whole_residual, 0., rtol=0., atol=1e-5)):
            fail(f"{case}: factored load differs from frame or physical support equilibrium")
        results[case] = {
            "integrated_kn_knm": expected.tolist(),
            "frame_difference_kn_knm": (frame_action - expected).tolist(),
            "roof_on_support_difference_kn_knm": (bearing_action - expected).tolist(),
            "whole_assembly_residual_kn_knm": whole_residual.tolist(),
        }
    return {
        "schema": "scaffold.roof_load_transfer_review/1",
        "status": "PASS",
        "scope": "declared_surface_force_moment_and_saved_support_equilibrium",
        "frame_source_sha256": frame_digest,
        "pressure_source_sha256": gravity["pressure_source_sha256"],
        "physical_response_sha256": gravity["physical_response_sha256"],
        "wind_basis_kind": source["wind_design_basis"]["basis_kind"],
        "surface_actions_kn_knm": {case: val.tolist() for case, val in sorted(surface.items())},
        "combinations": results,
        "capacity_approval": False,
    }
