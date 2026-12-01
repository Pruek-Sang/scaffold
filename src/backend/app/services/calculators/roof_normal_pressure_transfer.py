"""Declared face or zoned normal pressures at discrete physical attachment stations.

This is a geometric load transfer, not a pressure-coefficient selection, cladding
analysis, or attachment design. The declared panel/attachment system must be
able to transfer each six-component patch resultant for this model to apply.
"""
from __future__ import annotations

import hashlib
import json
import math
from itertools import pairwise
from typing import Any

SCHEMA = "scaffold.roof_normal_pressure_transfer/1"
COEFFICIENT_SCHEMA = "scaffold.roof_normal_pressure_transfer/2"
ZONE_SCHEMA = "scaffold.roof_normal_pressure_transfer/3"
INSET_SCHEMA = "scaffold.roof_normal_pressure_transfer/4"
NET_INSET_SCHEMA = "scaffold.roof_normal_pressure_transfer/5"
INSET_SCHEMAS = (INSET_SCHEMA, NET_INSET_SCHEMA)
ZONED_SCHEMAS = (ZONE_SCHEMA, *INSET_SCHEMAS)
MAX_ZONES = 32
FIELD = "roof_normal_pressure_transfer"
EPS = 1e-6


def _fail(message: str) -> None:
    raise ValueError(f"ROOF_FRAME_ANALYSIS:{FIELD}: {message}")


def _ref(value: Any) -> None:
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value.encode()) > 512 or any(ord(c) < 32 for c in value)):
        _fail("explicit source reference required")


def _number(value: Any) -> float:
    if type(value) not in (int, float):
        _fail("finite numeric pressure or station required")
    try:
        result = float(value)
    except OverflowError:
        _fail("finite numeric pressure or station required")
    if not math.isfinite(result):
        _fail("finite numeric pressure or station required")
    return result


def _case_pressures(row: Any, schema: str) -> dict[str, float]:
    """Use the same Civil pressure formula for each declared physical face.

    The declaration must already establish the velocity pressure and
    pressure coefficients. Uniform face loading is not a roof-zone design.
    """
    from app.services.calculators.civil import ec1_net_surface_pressure

    if schema in ZONED_SCHEMAS:
        if not isinstance(row, dict) or set(row) != {"basis_ref", "pressure_zones"}:
            _fail("explicit zoned pressures and basis required")
        _ref(row["basis_ref"])
        zones = row["pressure_zones"]
        if not isinstance(zones, dict) or not 1 <= len(zones) <= MAX_ZONES:
            _fail("bounded explicit pressure zone inventory required")
        result = {}
        pressure_fields = ({"outward_kn_m2"} if schema == NET_INSET_SCHEMA else
                           {"q_external_kn_m2", "c_external", "q_opposite_kn_m2", "c_opposite"})
        for zone_id in zones:
            _ref(zone_id)
        for zone_id, zone in sorted(zones.items()):
            if not isinstance(zone, dict) or set(zone) != pressure_fields | {
                    "face_id", "projected_bounds_mm", "basis_ref"}:
                _fail("zone requires face, projected bounds, pressure inputs and basis")
            _ref(zone["face_id"])
            _ref(zone["basis_ref"])
            bounds = zone["projected_bounds_mm"]
            if not isinstance(bounds, list) or len(bounds) != 4:
                _fail("zone requires four projected bounds")
            x0, y0, x1, y1 = (_number(v) for v in bounds)
            if x0 >= x1 or y0 >= y1:
                _fail("zone projected bounds must have positive area")
            result[zone_id] = (_number(zone["outward_kn_m2"]) if schema == NET_INSET_SCHEMA else
                               ec1_net_surface_pressure(**{k: _number(zone[k]) for k in pressure_fields}))
        if not any(pressure != 0. for pressure in result.values()):
            _fail("at least one nonzero zone pressure per case required")
        return result

    key = "outward_kn_m2_by_face" if schema == SCHEMA else "pressure_coefficients_by_face"
    if not isinstance(row, dict) or set(row) != {"basis_ref", key}:
        _fail("signed face pressures and basis required")
    _ref(row["basis_ref"])
    if not isinstance(row[key], dict) or not row[key]:
        _fail("explicit pressure on each actual face required")
    result = {}
    for face_id, value in row[key].items():
        _ref(face_id)
        if schema == SCHEMA:
            result[face_id] = _number(value)
        else:
            fields = {"q_external_kn_m2", "c_external", "q_opposite_kn_m2", "c_opposite"}
            if not isinstance(value, dict) or set(value) != fields:
                _fail("explicit velocity pressures and both signed pressure coefficients required")
            values = {field: _number(v) for field, v in value.items()}
            result[face_id] = ec1_net_surface_pressure(**values)
    if not any(pressure != 0. for pressure in result.values()):
        _fail("at least one nonzero face pressure per case required")
    return result


def pressure_case_names(source: Any) -> set[str]:
    fields = {"schema", "roof_geometry_sha256", "transfer_basis_ref", "stations_mm_by_member", "cases"}
    inset = isinstance(source, dict) and source.get("schema") in INSET_SCHEMAS
    if inset:
        fields.add("projected_vertical_kn_m2_by_case")
        if "wind_design_basis" in source:
            fields.add("wind_design_basis")
    if (not isinstance(source, dict) or set(source) != fields
            or source["schema"] not in (SCHEMA, COEFFICIENT_SCHEMA, *ZONED_SCHEMAS)):
        _fail("complete versioned face pressure and attachment source required")
    if source["schema"] == NET_INSET_SCHEMA and "wind_design_basis" not in source:
        _fail("signed net pressures require their frozen project basis")
    _ref(source["roof_geometry_sha256"])
    _ref(source["transfer_basis_ref"])
    stations = source["stations_mm_by_member"]
    if not isinstance(stations, dict) or not stations:
        _fail("nonempty actual attachment inventory required")
    count = 0
    for identity, values in stations.items():
        _ref(identity)
        if not isinstance(values, list) or not 1 <= len(values) <= 16:
            _fail("bounded explicit attachment stations required")
        numeric = [_number(value) for value in values]
        if any(a >= b for a, b in pairwise(numeric)):
            _fail("attachment stations must be distinct and ordered")
        count += len(values)
    cases = source["cases"]
    if (not isinstance(cases, dict) or not 1 <= len(cases) <= 29
            or count > 512 or count * len(cases) > 2048):
        _fail("bounded pressure and attachment inventory required")
    for case, row in cases.items():
        _ref(case)
        _case_pressures(row, source["schema"])
    vertical = source.get("projected_vertical_kn_m2_by_case", {})
    if inset:
        if not isinstance(vertical, dict) or not vertical or set(vertical) & set(cases):
            _fail("distinct explicit projected vertical pressure cases required")
        for case, value in vertical.items():
            _ref(case)
            if _number(value) == 0.:
                _fail("projected vertical pressure must be nonzero")
        if count*(len(cases)+len(vertical)) > 2048 or len(cases)+len(vertical) > 31:
            _fail("bounded combined attachment load inventory required")
    if "wind_design_basis" in source:
        from app.services.calculators.roof_wind_profile import validate_compiled_wind_basis

        validate_compiled_wind_basis(source)
    return set(cases) | set(vertical)


def pressure_transfer(plane: dict[str, Any], layout: Any, cuts: dict[str, Any],
                      source: dict[str, Any]) -> dict[str, Any]:
    """Integrate pressure over nonoverlapping patches on an axis-aligned gable.

    Across-slope midbands and along-member midlines between declared stations
    define the patches. Transfer each exact pressure wrench to the declared
    axis station, retaining eccentricity as a couple (not just a force).
    """
    import numpy as np
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union

    from app.services.calculators.roof_section_fit import member_cut_offsets

    pressure_case_names(source)
    props = plane["properties"]
    solved = props["solved_geometry"]
    if source["roof_geometry_sha256"] != layout.roof_geometry_sha256:
        _fail("pressure source must match actual frozen roof geometry")
    ridges = solved["ridges"]
    if len(ridges) != 1:
        _fail("single straight axis-aligned gable ridge required")
    start, end = ridges[0]
    dx, dy = abs(end[0] - start[0]), abs(end[1] - start[1])
    if dx > EPS and dy <= EPS:
        along, across = 0, 1
    elif dy > EPS and dx <= EPS:
        along, across = 1, 0
    else:
        _fail("single straight axis-aligned gable ridge required")
    faces = {}
    for face in solved["faces"]:
        vertices = np.asarray(face["vertices_mm"], dtype=float)
        normal = np.asarray(face["normal"], dtype=float)
        polygon = Polygon(vertices[:, :2])
        if (not polygon.is_valid or polygon.area <= 0. or normal[2] <= 0.
                or abs(normal[along]) > 1e-10
                or not math.isclose(polygon.area, box(*polygon.bounds).area, abs_tol=1e-3, rel_tol=1e-12)):
            _fail("rectangular planar gable faces required")
        faces[face["id"]] = (polygon, normal, vertices[0])
    if len(faces) != 2:
        _fail("two actual gable faces required")
    pressures_by_case = {case: _case_pressures(row, source["schema"])
                         for case, row in source["cases"].items()}
    zoned = source["schema"] in ZONED_SCHEMAS
    inset_mode = source["schema"] in INSET_SCHEMAS
    vertical = source.get("projected_vertical_kn_m2_by_case", {})
    inset = _number(props["structure_layout"].get("edge_axis_inset_mm", 0.))
    if (inset_mode and not 25. <= inset <= 300.) or (not inset_mode and inset != 0.):
        _fail("matching bounded inset layout and surface transfer contract required")
    regions_by_case: dict[str, dict[str, tuple[Any, Any, Any, str]]] = {}
    if zoned:
        # Rectangles are in the actual model XY coordinate system, not
        # normalized local roof coordinates. Validate each face separately:
        # equal summed areas alone can conceal overlapping and missing zones.
        for case, row in sorted(source["cases"].items()):
            regions = {}
            for zid, zone in sorted(row["pressure_zones"].items()):
                fid = zone["face_id"]
                if fid not in faces:
                    _fail("pressure zone references an unknown actual face")
                face, normal, datum = faces[fid]
                x0, y0, x1, y1 = zone["projected_bounds_mm"]
                fx0, fy0, fx1, fy1 = face.bounds
                if x0 < fx0-EPS or y0 < fy0-EPS or x1 > fx1+EPS or y1 > fy1+EPS:
                    _fail("pressure zone outside its actual face")
                region = box(x0, y0, x1, y1)
                if region.difference(face).area > 1e-3:
                    _fail("pressure zone outside its actual face")
                regions[zid] = (region, normal, datum, fid)
            for fid, (face, _, _) in faces.items():
                parts = [region for region, _, _, owner in regions.values() if owner == fid]
                if not parts:
                    _fail("pressure zones must cover every actual face")
                union = unary_union(parts)
                if math.fsum(part.area for part in parts) - union.area > 1e-3:
                    _fail("pressure zone overlap")
                if face.symmetric_difference(union).area > 1e-3:
                    _fail("pressure zones must cover every actual face")
            regions_by_case[case] = regions
    else:
        for pressures in pressures_by_case.values():
            if set(pressures) != set(faces):
                _fail("pressure inventory must match every actual face")

    all_members = {member.id: member for member in layout.members}
    roles = {row["id"]: row.get("role") for row in props["structure_layout"]["members"]}
    receiving = {mid for mid, role in roles.items() if role in ("eave_beam", "purlin")}
    declared = source["stations_mm_by_member"]
    if not receiving or set(declared) != receiving:
        _fail("attachment inventory must match every actual eave/purlin member")
    by_station: dict[float, list[Any]] = {}
    for mid in sorted(receiving):
        member = all_members[mid]
        a, b = member.start_mm, member.end_mm
        if b[along] - a[along] <= EPS or abs(b[across] - a[across]) > EPS or abs(b[2] - a[2]) > EPS:
            _fail("receiving axes must be ordered, horizontal and parallel to ridge")
        by_station.setdefault(a[across], []).append(member)
    # Reject overlapping or incomplete longitudinal runs even if the sum of
    # all projected areas could otherwise accidentally look complete.
    lo = min(p.bounds[along] for p, _, _ in faces.values())
    hi = max(p.bounds[along + 2] for p, _, _ in faces.values())
    low = min(p.bounds[across] for p, _, _ in faces.values())
    high = max(p.bounds[across + 2] for p, _, _ in faces.values())
    stations = sorted(by_station)
    if len(stations) < 2 or abs(stations[0] - low-inset) > EPS or abs(stations[-1] - high+inset) > EPS:
        _fail("receiving rows must span the actual projected roof")
    edges = [low, *((a+b)/2 for a, b in pairwise(stations)), high]

    def face_centroid(polygon: Any, normal: Any, datum: Any) -> Any:
        x, y = polygon.centroid.x, polygon.centroid.y
        z = datum[2] - (normal[0]*(x-datum[0]) + normal[1]*(y-datum[1]))/normal[2]
        return np.asarray([x, y, z])/1000.

    areas: dict[str, list[float]] = {face_id: [] for face_id in faces}
    zone_areas: dict[str, dict[str, list[float]]] = {
        case: {zid: [] for zid in regions} for case, regions in regions_by_case.items()
    }
    attachments = []
    for station, lower, upper in zip(stations, edges[:-1], edges[1:], strict=True):
        members = sorted(by_station[station], key=lambda m: m.start_mm[along])
        end_u = lo+inset
        for member in members:
            a, b = member.start_mm, member.end_mm
            if abs(a[along] - end_u) > EPS:
                _fail("receiving members must partition each full longitudinal row")
            end_u = b[along]
            length = math.dist(a, b)
            start_cut, end_cut = member_cut_offsets(member, cuts[member.id])
            positions = [_number(x) for x in declared[member.id]]
            if any(not start_cut + EPS < x < length - end_cut - EPS for x in positions):
                _fail("attachment station must lie strictly inside the actual cut physical body")
            left_edge = -inset if abs(a[along]-lo-inset) <= EPS else 0.
            right_edge = length+inset if abs(b[along]-hi+inset) <= EPS else length
            along_edges = [left_edge, *((x+y)/2 for x, y in pairwise(positions)), right_edge]
            for x, left, right in zip(positions, along_edges[:-1], along_edges[1:], strict=True):
                u0, u1 = a[along] + left, a[along] + right
                patch = box(u0, lower, u1, upper) if along == 0 else box(lower, u0, upper, u1)
                axis = np.asarray(a, dtype=float)
                axis[along] += x
                point = axis / 1000.
                portions = []
                for fid, (polygon, normal, datum) in sorted(faces.items()):
                    part = polygon.intersection(patch)
                    if part.area <= 0.:
                        continue
                    areas[fid].append(part.area)
                    portions.append((fid, float(part.area / (1e6*normal[2])), normal,
                                     face_centroid(part, normal, datum)))
                if not portions:
                    _fail("attachment patch has no actual roof area")
                result = {"member_id": member.id, "station_mm": x, "axis_point_mm": axis.tolist(),
                          "cases": {}, "patches": [{"face_id": fid, "surface_area_m2": area,
                              "centroid_mm": (centroid*1000.).tolist()}
                              for fid, area, _, centroid in portions]}
                for case, pressures in sorted(pressures_by_case.items()):
                    force, moment = np.zeros(3), np.zeros(3)
                    if zoned:
                        zone_patches = []
                        for zid, (region, normal, datum, fid) in regions_by_case[case].items():
                            part = region.intersection(patch)
                            if part.area <= 0.:
                                continue
                            zone_areas[case][zid].append(part.area)
                            area = float(part.area/(1e6*normal[2]))
                            centroid = face_centroid(part, normal, datum)
                            f = pressures[zid]*area*normal
                            force += f
                            moment += np.cross(centroid-point, f)
                            zone_patches.append({"zone_id": zid, "face_id": fid, "surface_area_m2": area,
                                                 "centroid_mm": (centroid*1000.).tolist()})
                        result.setdefault("zone_patches_by_case", {})[case] = zone_patches
                    else:
                        for fid, area, normal, centroid in portions:
                            f = pressures[fid]*area*normal
                            force += f
                            moment += np.cross(centroid-point, f)
                    result["cases"][case] = {"force_kn": force.tolist(), "moment_knm": moment.tolist()}
                for case, q in sorted(vertical.items()):
                    force, moment = np.zeros(3), np.zeros(3)
                    for _, area, normal, centroid in portions:
                        f = np.array([0., 0., q*area*normal[2]])
                        force += f
                        moment += np.cross(centroid-point, f)
                    result["cases"][case] = {"force_kn": force.tolist(), "moment_knm": moment.tolist()}
                attachments.append(result)
        if abs(end_u - hi+inset) > EPS:
            _fail("receiving members must partition each full longitudinal row")
    for fid, (polygon, _, _) in faces.items():
        if not math.isclose(math.fsum(areas[fid]), polygon.area, abs_tol=1e-3, rel_tol=1e-12):
            _fail("incomplete projected pressure area partition")
    totals = {}
    for case, pressures in sorted(pressures_by_case.items()):
        expected, applied = np.zeros(6), np.zeros(6)
        if zoned:
            for zid, (polygon, normal, datum, _) in regions_by_case[case].items():
                if not math.isclose(math.fsum(zone_areas[case][zid]), polygon.area,
                                    abs_tol=1e-3, rel_tol=1e-12):
                    _fail("incomplete attachment pressure zone partition")
                force = pressures[zid]*polygon.area/(1e6*normal[2])*normal
                expected += np.r_[force, np.cross(face_centroid(polygon, normal, datum), force)]
        else:
            for fid, (polygon, normal, datum) in sorted(faces.items()):
                force = pressures[fid]*polygon.area/(1e6*normal[2])*normal
                expected += np.r_[force, np.cross(face_centroid(polygon, normal, datum), force)]
        for attachment in attachments:
            action = attachment["cases"][case]
            force, moment = np.asarray(action["force_kn"]), np.asarray(action["moment_knm"])
            applied += np.r_[force, moment+np.cross(np.asarray(attachment["axis_point_mm"])/1000., force)]
        if not (np.all(np.isfinite(expected)) and np.all(np.isfinite(applied))
                and np.allclose(applied, expected, rtol=1e-10, atol=1e-8)):
            _fail("attachment force/moment does not reproduce whole surface resultant")
        totals[case] = {"force_kn": expected[:3].tolist(), "moment_knm": expected[3:].tolist()}
    for case, q in sorted(vertical.items()):
        expected, applied = np.zeros(6), np.zeros(6)
        for polygon, normal, datum in faces.values():
            force = np.array([0., 0., q*polygon.area/1e6])
            expected += np.r_[force, np.cross(face_centroid(polygon, normal, datum), force)]
        for attachment in attachments:
            action = attachment["cases"][case]
            force, moment = np.asarray(action["force_kn"]), np.asarray(action["moment_knm"])
            applied += np.r_[force, moment+np.cross(np.asarray(attachment["axis_point_mm"])/1000., force)]
        if not np.all(np.isfinite(expected)) or not np.allclose(applied, expected, rtol=1e-10, atol=1e-8):
            _fail("projected vertical attachment wrench does not reproduce whole surface resultant")
        totals[case] = {"force_kn": expected[:3].tolist(), "moment_knm": expected[3:].tolist()}
    return {"schema": source["schema"], "scope": "declared_discrete_attachment_resultants_not_pressure_or_attachment_design",
            **({"computed_outward_kn_m2_by_case": pressures_by_case}
               if source["schema"] in (COEFFICIENT_SCHEMA, *ZONED_SCHEMAS) else {}),
            **({"edge_axis_inset_mm": inset, "projected_vertical_kn_m2_by_case": vertical} if inset_mode else {}),
            "source_sha256": hashlib.sha256(json.dumps(source, sort_keys=True, separators=(",", ":"),
                                                        allow_nan=False).encode()).hexdigest(),
            "roof_geometry_sha256": layout.roof_geometry_sha256, "attachment_count": len(attachments),
            "attachments": attachments, "surface_resultants": totals, "capacity_approval": False}
