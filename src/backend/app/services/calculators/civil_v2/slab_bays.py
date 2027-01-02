"""Slab steel for the bay between real beams.

Room boundaries carry no load. A slab panel is named after its room, but it spans between
the beams on the structural grid, so its steel has to work for every bay that it lies in.
"""
from __future__ import annotations

from typing import Any

from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union

from .rc_slab_and_beam import design_rc_slab_panel

Row = dict[str, Any]
MIN_AREA_M2 = 0.01
_TOL_M = 0.001
# Room size, codes and loads stay with the room. These results follow the governing span.
_BAY_RESULTS = (
    "effective_depth_mm", "qu_kpa", "mu_pos_knm_m", "mu_neg_knm_m",
    "phi_mn_knm_m", "utilization", "as_req_mm2_m", "as_min_mm2_m", "as_prov_mm2_m", "rebar_callout",
    "bar_diameter_mm", "bar_spacing_mm", "passed",
)


def _demand(row: Row) -> tuple[bool, float, float]:
    """When minimum steel ties, keep the moments of the more demanding span."""
    return (not row["passed"], float(row["as_req_mm2_m"]),
            max(abs(row["mu_pos_knm_m"]), abs(row["mu_neg_knm_m"])))


def in_floor(beam: Row) -> bool:
    """A half landing beam lies between two storeys and carries no floor slab."""
    return beam.get("role") != "half landing"


def beam_cells(beams: list[Row]) -> list[Polygon]:
    """Closed cells between beam centre lines, from the front left."""
    lines = [LineString([(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])]) for b in beams if in_floor(b)]
    return sorted(polygonize(unary_union(lines)), key=lambda p: (p.bounds[1], p.bounds[0]))


def bay_name(cell: Polygon, grids: list[Row]) -> str:
    x0, y0, x1, y1 = cell.bounds

    def label(axis: str, value: float) -> str:
        return next((str(g["axis_label"]) for g in grids if g["axis_direction"] == axis
                     and abs(float(g["position_m"]) - value) <= _TOL_M), f"{value:.2f}")

    return f"{label('X', x0)}-{label('X', x1)} / {label('Y', y0)}-{label('Y', y1)}"


def bay_requirement(
    cell: Polygon, loaded: list[tuple[Row, float]], name: str, profile: Row, thickness_mm: float | None = None,
) -> Row:
    """Design the full bay with the area-weighted load of the panels in it.

    An opening or an irregular cell keeps this result as a lower limit. It is not a trimmer design.
    """
    x0, y0, x1, y1 = cell.bounds
    short, long = sorted((x1 - x0, y1 - y0))
    weight = sum(area for _, area in loaded)
    dead, live = (sum(float(design[key]) * area for design, area in loaded) / weight for key in ("qd_kpa", "ql_kpa"))
    return design_rc_slab_panel({
        "panel_id": name, "room_code": name, "floor_number": loaded[0][0]["floor_number"],
        "action_type": "one_way" if long / short > 2.0 else "two_way", "lx_m": short, "ly_m": long,
        "thickness_m": (thickness_mm or min(float(d["selected_thickness_mm"]) for d, _ in loaded)) / 1000,
        "dead_kn": dead * short * long, "live_kn": live * short * long,
    }, profile)


def panel_areas(framing: Row, geometry: Row) -> dict[str, tuple[float, float]]:
    """Net plan area of every suspended panel, and the part already counted in a floor beam or a column."""
    from .framing_load_path import panel_polygon

    boundaries = geometry.get("boundaries") or []
    ground = min(int(f["floor_number"]) for f in geometry["floors"])
    shafts = (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []
    result = {}
    for panel in framing["slab_panels"]:
        number = int(panel["floor_number"])
        shape = panel_polygon(panel, boundaries)
        if panel["action_type"] == "slab_on_ground" or shape is None:
            continue
        holes = [box(float(s["x_m"]), float(s["y_m"]), float(s["x_m"]) + float(s["width_m"]),
                     float(s["y_m"]) + float(s["length_m"])) for s in shafts
                 if int(s.get("bottom_floor_number", ground)) < number <= int(s.get("top_floor_number", number))]
        solids = []
        if number > ground:
            # The top of a grade beam lies under the ground slab. Only floor beams and columns share its depth.
            solids += [LineString([(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])]).buffer(
                float(b["width_m"]) / 2, cap_style="flat") for b in framing["beams"]
                if int(b["floor_number"]) == number and in_floor(b)]
            solids += [box(c["x_m"] - c["section_width_m"] / 2, c["y_m"] - c["section_depth_m"] / 2,
                           c["x_m"] + c["section_width_m"] / 2, c["y_m"] + c["section_depth_m"] / 2)
                       for c in framing["columns"] if int(c["floor_number"]) == number - 1]
        net = shape.difference(unary_union(holes)) if holes and not panel.get("vertices_m") else shape
        result[str(panel["panel_id"])] = (net.area, net.intersection(unary_union(solids)).area if solids else 0.0)
    return result


def design_slabs_for_bays(slabs: list[Row], framing: Row, geometry: Row, profile: Row) -> list[Row]:
    """Return new rows whose steel covers the worst beam bay of each suspended panel."""
    from .framing_load_path import panel_polygon

    sources = {str(p["panel_id"]): p for p in framing["slab_panels"]}
    boundaries = geometry.get("boundaries") or []
    shapes = {code: panel_polygon(p, boundaries) for code, p in sources.items()}
    shafts = (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []
    ground = min(int(f["floor_number"]) for f in geometry["floors"])
    bays: dict[str, list[tuple[Polygon, list[tuple[Row, float]], Row]]] = {}
    for number in sorted({int(s["floor_number"]) for s in slabs}):
        rows = [(s, panel_shape) for s in slabs
                if int(s["floor_number"]) == number and s["action_type"] != "slab_on_ground"
                and (panel_shape := shapes[str(s["panel_id"])]) is not None]
        holes = [box(float(s["x_m"]), float(s["y_m"]), float(s["x_m"]) + float(s["width_m"]),
                     float(s["y_m"]) + float(s["length_m"])) for s in shafts
                 if int(s.get("bottom_floor_number", ground)) < number <= int(s.get("top_floor_number", number))]
        for cell in beam_cells([b for b in framing["beams"] if int(b["floor_number"]) == number]):
            loaded = [(s, shape.intersection(cell).area) for s, shape in rows]
            loaded = [(s, area) for s, area in loaded if area > MIN_AREA_M2]
            x0, y0, x1, y1 = cell.bounds
            short, long = sorted((x1 - x0, y1 - y0))
            span = {
                "bay": bay_name(cell, framing["grids"]), "short_m": round(short, 3), "long_m": round(long, 3),
                "opening_m2": round(sum(cell.intersection(hole).area for hole in holes), 3),
                "regular": abs(cell.area - short * long) <= MIN_AREA_M2,
            }
            for slab, _ in loaded:
                bays.setdefault(str(slab["panel_id"]), []).append((cell, loaded, span))
    result = []
    for slab in slabs:
        code = str(slab["panel_id"])
        if code not in bays:
            result.append(slab)
            continue
        # Every span of the panel is checked at one thickness, then the largest steel demand is issued.
        thickness = max(float(row["selected_thickness_mm"]) for row in (
            slab, *(bay_requirement(cell, loaded, span["bay"], profile) for cell, loaded, span in bays[code])))
        room = design_rc_slab_panel({**sources[code], "thickness_m": thickness / 1000}, profile)
        checked = [(bay_requirement(cell, loaded, span["bay"], profile, thickness), span)
                   for cell, loaded, span in bays[code]]
        need, span = max(checked, key=lambda item: _demand(item[0]))
        governs = _demand(need) > _demand(room)
        result.append({
            **room, **({key: need[key] for key in _BAY_RESULTS} if governs else {}),
            "min_thickness_mm": max(float(row["min_thickness_mm"]) for row in (room, *(n for n, _ in checked))),
            "design_span": {**span, "governs": governs, "room_bar_spacing_mm": slab["bar_spacing_mm"],
                            "bays": sorted(item[1]["bay"] for item in checked)},
        })
    return result
