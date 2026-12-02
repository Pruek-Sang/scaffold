"""Preliminary grade-beam layout and member screening on actual foundation supports."""

from __future__ import annotations

import json
import math
import uuid
from collections import defaultdict
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, box
from shapely.ops import unary_union

from app.services.calculators.civil import beam_deflection, beam_moment
from app.services.calculators.foundation_source import FOUNDATION_RULE, foundation_support_basis

GRADE_BEAM_RULE = "SCAFFOLD-NEW-RUN-PRELIMINARY-GRADE-BEAMS/1"
CONCRETE_CODE = "CIV-STRUCTURAL-CONCRETE-240-CYLINDER"
_STRESS_BLOCK_REF = "https://www.concrete.org/Portals/0/Files/PDF/Previews/441.1R-18_preview.pdf#page=4"
_FORMED_COVER_MM = 50
_LINK_DIAMETER_MM = 10
_MASONRY_UNIT_WEIGHT_KN_M3 = 18.0


def _trial_section(
    span: float, width: float, wall_load: float, basis: dict[str, Any],
) -> dict[str, Any] | None:
    width_mm = width * 1000
    cover = _FORMED_COVER_MM + _LINK_DIAMETER_MM
    f_c, f_y = basis["concrete_mpa"], basis["steel_mpa"]
    es = 200_000.
    # Select a draft section from longitudinal packing, flexure, stirrup-only
    # shear resistance and cracked-section immediate gravity deflection.
    for height_mm in range(50 * math.ceil(max(.35, span / 16) * 20), 1501, 50):
        height = height_mm / 1000
        service = wall_load + basis["unit_weight_kn_m3"] * width * height
        factored = service * basis["dead_factor"]
        demand = beam_moment(factored, span)
        deflection = beam_deflection(service, span, E_mpa=4700 * math.sqrt(f_c), I_m4=.35 * width * height**3 / 12)
        if deflection > span / 360:
            continue
        for diameter in (16, 20, 25, 28):
            clear = max(25, diameter)
            if width_mm - 2 * cover < 2 * diameter + clear:
                continue
            for layers in range(1, 5):
                d_mm = height_mm - cover - diameter / 2 - (layers - 1) * (diameter + clear) / 2
                if d_mm <= .65 * height_mm:
                    continue
                a_s = 2 * layers * math.pi * diameter**2 / 4
                if a_s < max(.25 * math.sqrt(f_c), 1.4) * width_mm * d_mm / f_y:
                    continue
                a = a_s * f_y / (.85 * f_c * width_mm)
                if .003 * (d_mm / (a / .85) - 1) < f_y / es + .003:
                    continue
                flexure = .90 * a_s * f_y * (d_mm - a / 2) / 1e6
                if flexure < demand["m_max_knm"]:
                    continue
                for link_pitch in (150, 125, 100, 75):
                    link_area = 2 * math.pi * _LINK_DIAMETER_MM**2 / 4
                    shear = .75 * link_area * f_y * d_mm / link_pitch / 1000
                    shear_limit = .75 * .66 * math.sqrt(f_c) * width_mm * d_mm / 1000
                    if (link_pitch <= min(150, d_mm / 4) and demand["v_max_kn"] <= min(shear, shear_limit)):
                        return {
                            "depth_m": height, "effective_depth_mm": d_mm,
                            "bottom_bar_count": 2 * layers, "bottom_bar_diameter_mm": diameter,
                            "minimum_clear_bar_spacing_mm": clear, "formed_cover_mm": _FORMED_COVER_MM,
                            "link_diameter_mm": _LINK_DIAMETER_MM, "link_pitch_mm": link_pitch,
                            "service_load_kn_m": service, "factored_load_kn_m": factored,
                            "moment_knm": demand["m_max_knm"], "shear_kn": demand["v_max_kn"],
                            "screened_moment_resistance_knm": flexure,
                            "screened_shear_resistance_kn": min(shear, shear_limit),
                            "immediate_deflection_mm": deflection * 1000, "deflection_target_mm": span * 1000 / 360,
                        }
    return None


def _wall_load(line: LineString, width: float, walls: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Peak gross first-floor masonry weight, counting shared wall solids once."""
    strip = line.buffer(width / 2, cap_style=2)
    sections = []
    (x1, y1), (x2, y2) = line.coords
    coordinate = 0 if x1 != x2 else 1
    normal = 1 - coordinate
    for wall in walls:
        wall_line = LineString([(wall["start_x_m"], wall["start_y_m"]), (wall["end_x_m"], wall["end_y_m"])])
        (ax, ay), (bx, by) = wall_line.coords
        if abs((x2 - x1) * (by - ay) - (y2 - y1) * (bx - ax)) > .001:
            continue
        wall_strip = wall_line.buffer(wall["thickness_m"] / 2, cap_style=2)
        contact = strip.intersection(wall_strip)
        if contact.area <= 1e-6:
            continue
        # Count the whole wall width once for shared or duplicate wall rows.
        along_start, along_end = contact.bounds[coordinate], contact.bounds[coordinate + 2]
        cross_section = box(wall_strip.bounds[normal], 0, wall_strip.bounds[normal + 2], wall["height_m"])
        sections.append((along_start, along_end, cross_section, str(wall["id"])))
    cuts = sorted({edge for start, end, _, _ in sections for edge in (start, end)})
    peak_area = max((unary_union([section for start, end, section, _ in sections
                                if start < hi and end > lo]).area for lo, hi in pairwise(cuts)), default=0.)
    return peak_area * _MASONRY_UNIT_WEIGHT_KN_M3, sorted(identity for _, _, _, identity in sections)


def propose_grade_beams(geometry: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Create draft spans on support axes and record unsupported cases in the design ledger."""
    ancillary = geometry["ancillary_geometry"]
    resolved: dict[str, Any] = {"rule": GRADE_BEAM_RULE, "beams": [], "findings": []}
    support = foundation_support_basis(geometry, FOUNDATION_RULE)
    floor = min(geometry["floors"], key=lambda row: row["floor_number"])
    footings = {row["column_id"]: row for row in ancillary["footings"]}
    columns = {row["id"]: row for row in ancillary["columns"] if row["id"] in support["source_column_ids"]
               and row["floor_id"] == floor["id"] and row["section_type"] == "rectangular"
               and row["material"] == "reinforced_concrete"}
    if len(columns) != support["column_count"] or profile.get("steel_grade") != "SD40" or profile.get("concrete_grade_ksc") != 240:
        resolved["findings"].append("Draft beam policy requires first-floor rectangular RC supports, C240 cylinder and SD40.")
        return resolved
    basis = {
        "profile_hash": profile["profile_hash"], "concrete_grade_ksc": profile["concrete_grade_ksc"],
        "concrete_mpa": 240 * .0980665, "steel_grade": "SD40", "steel_mpa": 390.,
        "steel_standard_ref": "https://service.tisi.go.th/fulltext/TIS-24-2559p.pdf#page=18",
        "unit_weight_kn_m3": profile["reinforced_concrete_unit_weight_kn_m3"],
        "dead_factor": max(combination["dead_factor"] for combination in profile["load_combinations"].values()),
        "masonry_unit_weight_kn_m3": _MASONRY_UNIT_WEIGHT_KN_M3,
        "top_z_m": round(floor["level_z_m"] - floor["slab_thickness_m"], 6),
        "vertical_basis": "Draft soffit of the first-floor slab; verify actual joint elevation and footing connection",
        "member_basis": "Suspended simply supported gravity screen; peak gross first-floor masonry load applied over the span. Slab reactions, tie forces, settlement and anchorage require separate engineering verification.",
        "standard_reference": _STRESS_BLOCK_REF,
    }
    axes = []
    for axis, normal, along_size, normal_size in (("x_m", "y_m", "section_width_m", "section_depth_m"),
                                                  ("y_m", "x_m", "section_depth_m", "section_width_m")):
        buckets: dict[float, list[dict[str, Any]]] = defaultdict(list)
        for column in columns.values():
            buckets[column[normal]].append(column)
        for coord in sorted(buckets):
            for start, end in pairwise(sorted(buckets[coord], key=lambda row: (row[axis], row["id"]))):
                axes.append((axis, along_size, normal_size, start, end))
    lines = [LineString([(a["x_m"], a["y_m"]), (b["x_m"], b["y_m"])]) for _, _, _, a, b in axes]
    if any(first.crosses(second) for i, first in enumerate(lines) for second in lines[i+1:]):
        resolved["findings"].append("Grade beam axes cross outside a modeled support.")
        return resolved
    masonry = [row for row in geometry["walls"] if row["floor_id"] == floor["id"]
               and row.get("wall_type_code") in {"wall_brick_150_nonbearing", "wall_brick_100"}]
    for (axis, along_size, normal_size, start, end), line in zip(axes, lines, strict=True):
        faces = (start[along_size] / 2, end[along_size] / 2)
        clear = line.length - sum(faces)
        width = min(start[normal_size], end[normal_size])
        if clear <= .001 or width <= 0:
            resolved["findings"].append(f"Grade beam {start['id']}–{end['id']} has invalid support faces.")
            continue
        wall_load, wall_ids = _wall_load(line, width, masonry)
        section = _trial_section(clear, width, wall_load, basis)
        if section is None:
            resolved["findings"].append(f"Grade beam {start['id']}–{end['id']} has no feasible drafted section within support width.")
            continue
        start_clear = line.interpolate(faces[0])
        end_clear = line.interpolate(line.length - faces[1])
        identity = str(uuid.uuid5(uuid.UUID(geometry["design_run_id"]), f"grade-beam:{start['id']}:{end['id']}"))
        quantity = {
            "axis_length_m": round(line.length, 6), "clear_length_m": round(clear, 6),
            "deducted_column_face_lengths_m": list(faces),
            "gross_volume_m3": round(line.length * width * section["depth_m"], 6),
            "net_volume_m3": round(clear * width * section["depth_m"], 6),
            "method": "Rectangular beam between actual column end faces; column and footing volumes are separate",
        }
        resolved["beams"].append({
            "id": identity, "project_id": geometry["project_id"], "floor_id": floor["id"],
            "start_x_m": round(start_clear.x, 6), "start_y_m": round(start_clear.y, 6),
            "end_x_m": round(end_clear.x, 6), "end_y_m": round(end_clear.y, 6),
            "width_m": width, "depth_m": section["depth_m"], "material": "reinforced_concrete",
            "source_spec_id": geometry["spec_id"], "design_run_id": geometry["design_run_id"],
            "source": "design_rule", "status": "preliminary", "confidence": None,
            "properties": {"source_rule": GRADE_BEAM_RULE, "support_column_ids": [start["id"], end["id"]],
                "support_footing_ids": [footings[start["id"]]["id"], footings[end["id"]]["id"]],
                "axis": axis, "wall_ids": wall_ids, "gross_masonry_load_kn_m": wall_load,
                "design_basis": basis, "section_screen": section, "concrete_quantity": quantity,
                "concrete_catalog_code": CONCRETE_CODE, "review_status": "ENGINEER REVIEW REQUIRED"},
        })
    if len({column_id for row in resolved["beams"] for column_id in row["properties"]["support_column_ids"]}) != len(columns):
        resolved["findings"].append("One or more foundation supports remain unconnected by a draft beam.")
    return resolved


def read_grade_beam_design(geometry: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any] | None:
    saved = geometry.get("grade_beam_design")
    if saved is None:
        return None
    expected = propose_grade_beams(geometry, profile)
    if (json.dumps(saved, sort_keys=True) != json.dumps(expected, sort_keys=True)
            or geometry["ancillary_geometry"]["grade_beams"] != expected["beams"]):
        raise ValueError("GRADE_BEAM_SOURCE: saved layout, load screen or quantities differ from foundation source")
    return expected


def grade_beam_service_reactions(beams: list[dict[str, Any]]) -> dict[str, float]:
    """Return the unrounded end reactions on each pad from the frozen clear spans."""
    reactions: dict[str, float] = defaultdict(float)
    for beam in beams:
        source = beam["properties"]
        end_reaction = source["section_screen"]["service_load_kn_m"] * source["concrete_quantity"]["clear_length_m"] / 2
        for identity in source["support_footing_ids"]:
            reactions[identity] += end_reaction
    return dict(reactions)


def grade_beam_bearing_screen(
    geometry: dict[str, Any], beams: list[dict[str, Any]], profile: dict[str, Any],
    building_dead_kn: float, building_live_kn: float, soil_bearing_kpa: float,
) -> dict[str, Any]:
    """Report the effect of draft grade beams on existing pads at service load."""
    footings = sorted(geometry["ancillary_geometry"]["footings"], key=lambda row: row["id"])
    baseline = (building_dead_kn + building_live_kn) / len(footings)
    reactions = grade_beam_service_reactions(beams)
    rows = []
    for footing in footings:
        area = footing["width_m"] * footing["length_m"]
        pad_weight = area * footing["depth_m"] * profile["reinforced_concrete_unit_weight_kn_m3"]
        reaction = reactions.get(footing["id"], 0.0)
        service_pressure = (baseline + pad_weight + reaction) / area
        rows.append({
            "footing_id": footing["id"], "column_id": footing["column_id"], "area_m2": round(area, 6),
            "pad_dead_load_kn": round(pad_weight, 3), "grade_beam_reaction_kn": round(reaction, 3),
            "average_service_pressure_kpa": round(service_pressure, 3),
            "exceeds_assumed_bearing": service_pressure > soil_bearing_kpa,
        })
    return {
        "method": "Equal-share building gravity, simply supported draft beam reactions and pad self-weight",
        "limitations": "Preliminary concentric screen. Building load may already carry a partition allowance. "
                       "Verify actual load distribution, moments, soil, settlement and pad strength.",
        "building_dead_kn": building_dead_kn, "building_live_kn": building_live_kn,
        "base_share_per_support_kn": round(baseline, 3), "assumed_allowable_bearing_kpa": soil_bearing_kpa,
        "review_status": "ENGINEER REVIEW REQUIRED", "rows": rows,
    }
