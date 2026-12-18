"""Bounded same-envelope RHS member/connection redesign.

Each alternative supplies its actual catalog resistance properties. Existing
flat-face weld trajectories are shortened to the new corner radius, with
nominal weld deposit volumes and eccentric weights rebuilt at every end.
This does not certify the parent wall, hub receiver or fabrication.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn

import numpy as np

METHODS = ("axial_compression_rating", "section_bending_rating",
           "rhs_shear_basis", "rhs_member_stability_basis")
FIELDS = {"id", "section", "wall_thickness_mm", "outer_corner_radius_mm",
          "mass_kg_m", "material_basis_ref", "member_methods"}


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_MEMBER_RESIZE: " + message)


def number(value: Any, label: str, lo: float, hi: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        fail(label + " outside bounded catalog family")
    return float(value)


def _normal(v: np.ndarray) -> np.ndarray:
    length = float(np.linalg.norm(v))
    if not math.isfinite(length) or length <= 1e-8:
        fail("degenerate actual weld geometry")
    return np.asarray(v / length)


def _redesign_weld(detail: dict[str, Any], joint: dict[str, Any],
                   old_section: dict[str, Any], option: dict[str, Any],
                   density: float) -> None:
    group = detail.get("fillet_weld_group")
    if (not isinstance(group, dict)
            or group.get("schema") not in ("scaffold.roof_connection_fillet_welds/1",
                                           "scaffold.roof_connection_fillet_welds/2")
            or group.get("profile_id") != old_section["profile_id"]
            or group.get("material") != old_section["material"]
            or len(group.get("segments_mm", [])) != 4):
        fail("actual four-flat weld source matching seed catalog required")
    radius = number(group["outer_corner_radius_mm"], "seed radius", 2., 100.)
    wall = number(group["wall_thickness_mm"], "seed wall", 2., 25.)
    throat = number(group["throat_mm"], "weld throat", 3., 15.)
    r_new, t_new = option["outer_corner_radius_mm"], option["wall_thickness_mm"]
    if t_new < wall or r_new < radius or throat*math.sqrt(2.) > t_new:
        fail("cannot inherit or enlarge a weld beyond the original receiver envelope")
    origin = np.asarray(detail["point_mm"], dtype=float)
    normal = _normal(np.asarray(detail["toward_mm"], dtype=float) - origin)
    segments = group["segments_mm"]
    try:
        points = np.asarray([row["points_mm"] for row in segments], dtype=float)
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("ROOF_MEMBER_RESIZE: invalid actual weld trajectories") from exc
    if points.shape != (4, 2, 3) or not np.isfinite(points).all():
        fail("four finite actual weld trajectories required")
    face = points.mean(axis=(0, 1))
    arm = face-origin
    if np.linalg.norm(arm - (arm@normal)*normal) > 1e-6 or arm@normal <= 0.:
        fail("weld face must be the actual positive member cut")
    depth = _normal(np.array([0., 0., 1.])-normal*normal[2])
    width = np.cross(normal, depth)
    axes = np.stack((depth, width), axis=1)
    half = np.array([old_section["depth_mm"], old_section["width_mm"]])/2.
    seen = set()
    for row, ends in zip(segments, points, strict=True):
        coords = (ends-face) @ axes
        delta = ends[1]-ends[0]
        if np.max(abs((ends-face)@normal)) > 1e-6:
            fail("seed weld does not lie on its actual fitted face")
        matches = [
            (i, sign) for i in (0, 1) for sign in (-1., 1.)
            if np.allclose(coords[:, i], sign*half[i], rtol=0., atol=1e-6)
            and np.allclose(sorted(coords[:, 1-i]), [-half[1-i]+radius, half[1-i]-radius],
                            rtol=0., atol=1e-6)
        ]
        if len(matches) != 1 or matches[0] in seen:
            fail("seed does not cover the four distinct full flat faces")
        i, sign = matches[0]
        seen.add((i, sign))
        along = _normal(delta)
        shift = r_new-radius
        a, b = ends[0]+shift*along, ends[1]-shift*along
        length = float((b-a)@along)
        if length <= 0.:
            fail("new radius consumes the flat weld")
        # Existing resistance calculator checks minimum effective length,
        # throat and full simultaneous actions after actual reanalysis.
        row["points_mm"] = [a.tolist(), b.tolist()]
        leg = math.sqrt(2.)*throat
        outward = sign*axes[:, i]
        centroid = (a+b)/2 + leg/3*(normal+outward)
        identity = f'{joint["node_id"]}:{detail["member_id"]}:{row["id"]}:nominal-deposit'
        if any(c["id"] == identity for c in joint["components"]):
            fail("seed already contains this weld deposit; double counting prohibited")
        joint["components"].append({
            "id": identity,
            "volume_mm3": throat**2*length,
            "centroid_mm": centroid.tolist(),
            "density_kn_m3": density,
            "material_basis_ref": "Nominal full triangular exterior flat fillet deposit; execution unverified",
            "load_application": {"kind": "joint_axis"},
        })
    group.update(profile_id=option["section"]["profile_id"],
                 wall_thickness_mm=t_new, outer_corner_radius_mm=r_new,
                 material_basis_ref=option["material_basis_ref"])
    detail["detail_ref"] = "Same-envelope RHS resized four-flat weld; complete parent receiver qualification required"


def expand_member_variants(profiles: list[dict[str, Any]], options: Any,
                           budget: int) -> list[dict[str, Any]]:
    from app.services.calculators.roof_framing_draft import _validate_candidate_section

    if not isinstance(options, list) or not options or not profiles or len(profiles)*len(options) > budget:
        fail("nonempty bounded candidate expansion required")
    names = set()
    for option in options:
        if not isinstance(option, dict) or set(option) != FIELDS:
            fail("complete catalog geometry and resistance row required")
        name = option["id"]
        if (not isinstance(name, str) or not name or len(name) > 40
                or not all(c.isascii() and (c.isalnum() or c in "_-") for c in name)
                or name in names):
            fail("unique bounded variant identity required")
        names.add(name)
        section = option["section"]
        _validate_candidate_section(section, "member_resize.section")
        wall = number(option["wall_thickness_mm"], "wall", 2.5, 16.)
        number(option["outer_corner_radius_mm"], "radius", wall,
               min(section["width_mm"], section["depth_mm"])/2-1e-6)
        number(option["mass_kg_m"], "mass", 1., 500.)
        methods = option["member_methods"]
        if (not isinstance(methods, dict) or set(methods) != set(METHODS)
                or any(not isinstance(row, dict) or row.get("profile_id") != section.get("profile_id")
                       or row.get("material") != section.get("material") for row in methods.values())
                or not isinstance(option["material_basis_ref"], str) or not option["material_basis_ref"].strip()):
            fail("all four actual catalog methods and material reference must match")
    result = []
    for seed in profiles:
        old = seed["seed_section"]
        if seed.get("member_sections_by_role") or old.get("kind") != "rectangular_hollow_catalog":
            fail("uniform actual catalog seed required for same-envelope resize")
        for option in sorted(options, key=lambda row: row["id"]):
            section = option["section"]
            if (section.get("kind") != old["kind"] or section["material"] != old["material"]
                    or any(section[k] != old[k] for k in ("width_mm", "depth_mm"))):
                fail("same outer envelope and material required; changing axes needs new fitted geometry")
            p = deepcopy(seed)
            p["profile_id"] += "--" + option["id"]
            g = p["gravity_analysis"]
            if ({"joint_assessments_by_roof", "contact_envelopes_by_column",
                 "vertical_contact_ratings_by_column", "bending_end_releases_by_roof"} & g.keys()):
                fail("fixed prior ratings or release models cannot be reused after resizing")
            details = g.get("connection_end_details")
            weights = g.get("joint_self_weight_by_roof")
            if (not isinstance(details, list) or not details or not isinstance(weights, dict) or len(weights) != 1):
                fail("single fitted roof with complete physical end and weight inventory required")
            weight, = weights.values()
            if weight.get("schema") != "scaffold.roof_joint_self_weight/2":
                fail("routed component self-weight required")
            joints = {tuple(j["point_mm"]): j for j in weight["joints"]}
            if len(joints) != len(weight["joints"]):
                fail("ambiguous joint geometry")
            density = option["mass_kg_m"]*9.80665/1000./section["area_m2"]
            if not 75. <= density <= 79.:
                fail("catalog mass and area inconsistent with steel")
            observed = set()
            for detail in details:
                point = tuple(detail["point_mm"])
                key = (point, detail["member_id"])
                if point not in joints or key in observed:
                    fail("distinct physical end belonging to actual joint required")
                observed.add(key)
                _redesign_weld(detail, joints[point], old, option, density)
            # Complete end coverage is independently required by the frame
            # and assembly check; no nominal capacity is derived from demand.
            p["seed_section"] = deepcopy(section)
            g.update(deepcopy(option["member_methods"]))
            g.update(unit_weight_kn_m3=density, torsion_m4=section["j_m4"],
                     section_basis_ref=section["basis_ref"], material_basis_ref=option["material_basis_ref"])
            result.append(p)
    return result
