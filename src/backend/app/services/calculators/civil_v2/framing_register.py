"""Column lines and floor framing of one frozen Civil V2 Run, for drawings and review.

Everything is read from the frozen record. The comparison of slab steel with the bay
between real beams is a review result. It never changes the issued design or quantities.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import polygonize, unary_union

from app.services.calculators.foundation_source import PEDESTAL_MIN_SIZE_M, foundation_top_level_m

from .framing_load_path import _room_polygon
from .rc_slab_and_beam import design_rc_slab_panel
from .rebar_takeoff import COLUMN_LAP_ALLOWANCE_M
from .support_transfer import _projected_intervals

Row = dict[str, Any]
_TOL_M = 0.001
_MIN_AREA_M2 = 0.01
WALL_STRIP_M = 0.10  # Plate strips narrower than twice this lie under the outer wall faces.


def has_framing(geometry: Row, bundle: Row) -> bool:
    """Older Runs without levels on beams or centres on footings keep their old sheets."""
    ancillary = geometry.get("ancillary_geometry") or {}
    beams, footings = ancillary.get("beams_v2"), ancillary.get("foundations_v2")
    return bool(
        ancillary.get("columns_v2") and beams and footings and geometry.get("floors")
        and all("top_z_m" in b and "depth_m" in b for b in beams)
        and all("column_coords_m" in f or "center_x_m" in f for f in footings) and (bundle.get("framing") or {}).get("room_loads")
        and (bundle.get("rebar_takeoff") or {}).get("rebar_rows"))


def _floors(geometry: Row) -> list[Row]:
    rows = [{"id": str(f["id"]), "number": int(f["floor_number"]),
             "level_m": float(f.get("level_z_m", (int(f["floor_number"]) - 1) * 3.0)),
             "slab_m": f.get("slab_thickness_m"), "plate": f.get("floor_plate_source")}
            for f in geometry["floors"]]
    return sorted(rows, key=lambda f: f["number"])


def _by_member(rows: list[Row], categories: set[str]) -> dict[str, list[Row]]:
    result: dict[str, list[Row]] = {}
    for row in rows:
        if row["category"] in categories:
            result.setdefault(str(row["member_id"]), []).append(row)
    return result


def _footing_below(x: float, y: float, foundations: list[Row]) -> Row:
    hits = []
    for row in foundations:
        centres = row.get("column_coords_m") or [[row["center_x_m"], row["center_y_m"]]]
        if any(math.hypot(float(cx) - x, float(cy) - y) <= _TOL_M for cx, cy in centres):
            hits.append(row)
    if len(hits) != 1:
        raise ValueError(f"Column at {x:g}, {y:g} m needs one footing, found {len(hits)}")
    return hits[0]


def column_lines(geometry: Row, bundle: Row) -> list[Row]:
    """One line per grid point from its footing to its last storey, with the scheduled bars."""
    ancillary = geometry["ancillary_geometry"]
    floors = _floors(geometry)
    ground = floors[0]
    numbers = {f["number"] for f in floors}
    ground_slab = float(ground["slab_m"] if ground["slab_m"] is not None
                        else bundle["profile"]["framing_policy"]["default_slab_thickness_m"])
    bars = _by_member(bundle["rebar_takeoff"]["rebar_rows"], {"column"})
    stacks: dict[str, list[Row]] = {}
    ids: set[str] = set()
    codes: set[str] = set()
    for column in ancillary["columns_v2"]:
        identity, code = str(column["id"]), str(column["column_label"])
        if identity in ids or code in codes:
            raise ValueError(f"Duplicate column identity {code}")
        ids.add(identity)
        codes.add(code)
        stacks.setdefault(str(column["stack_id"]), []).append(column)
    if set(bars) != codes:
        raise ValueError("Column register differs from the bar schedule")
    lines = []
    for stack_id, columns in stacks.items():
        columns = sorted(columns, key=lambda c: int(c["floor_number"]))
        first = columns[0]
        x, y = float(first["x_m"]), float(first["y_m"])
        grid = str((first.get("properties") or {}).get("grid_ref") or "")
        storeys = [int(c["floor_number"]) for c in columns]
        if not grid or len(set(storeys)) != len(storeys) or not set(storeys) <= numbers:
            raise ValueError(f"Column line {grid or stack_id} has no grid or repeats a storey")
        if any(math.hypot(float(c["x_m"]) - x, float(c["y_m"]) - y) > _TOL_M for c in columns):
            raise ValueError(f"Column line {grid} moves between storeys")
        footing = _footing_below(x, y, ancillary["foundations_v2"])
        footing_top, assumed = foundation_top_level_m(
            footing, ground_elevation_m=ground["level_m"], slab_thickness_m=ground_slab)
        segments: list[Row] = []
        for column in columns:
            code = str(column["column_label"])
            stock = sorted(bars[code], key=lambda r: r["no"])
            if len(stock) != 2:
                raise ValueError(f"Column {code} needs one main and one tie bar set")
            main, tie = stock
            bottom, height = float(column["z_bottom_m"]), float(column["height_m"])
            # The schedule adds one allowance to the storey height. Nothing else is designed yet.
            lap = round(float(main["length_m"]) - height, 3)
            if abs(lap - COLUMN_LAP_ALLOWANCE_M) > _TOL_M:
                raise ValueError(f"Column {code} cut length differs from height plus lap allowance")
            segments.append({
                "column_id": str(column["id"]), "code": code, "floor_number": int(column["floor_number"]),
                "bottom_m": bottom, "height_m": height, "top_m": round(bottom + height, 4),
                "width_mm": 1000 * float(column["section_width_m"]),
                "depth_mm": 1000 * float(column["section_depth_m"]),
                "main": main, "tie": tie, "lap_allowance_m": lap, "embedment_m": None,
                "cut_length_m": float(main["length_m"]), "length_basis": "estimate",
                "short_stub": height < lap,
            })
        size = [max(first[f"section_{side}_m"], PEDESTAL_MIN_SIZE_M) for side in ("width", "depth")]
        clear = round(segments[0]["bottom_m"] - ground_slab - footing_top, 4)
        lines.append({
            "stack_id": stack_id, "grid": grid, "x_m": x, "y_m": y, "segments": segments,
            "footing": str(footing["footing_code"]), "footing_depth_m": float(footing["depth_m"]),
            "footing_top_m": round(footing_top, 4), "footing_top_assumed": assumed,
            "pedestal_height_m": max(0.0, clear), "pedestal_size_mm": [1000 * v for v in size],
            "pedestal_volume_m3": round(max(0.0, clear) * size[0] * size[1], 4),
            "level_gaps_m": [round(b["bottom_m"] - a["top_m"], 4) for a, b in zip(segments, segments[1:])
                             if abs(b["bottom_m"] - a["top_m"]) > _TOL_M],
        })
    return sorted(lines, key=lambda line: line["grid"])


def _parts(shape: Any) -> list[Polygon]:
    if isinstance(shape, Polygon):
        return [] if shape.is_empty else [shape]
    if isinstance(shape, MultiPolygon) or hasattr(shape, "geoms"):
        return [p for p in shape.geoms if isinstance(p, Polygon) and not p.is_empty]
    return []


def _open_edges(beams: list[Row], shape: Polygon, axes: str) -> list[Row]:
    """Stretches of the bearing edges that no beam section passes under."""
    x0, y0, x1, y1 = shape.bounds
    reach = max((float(b["width_m"]) for b in beams), default=0.0) / 2 + 1e-6
    result = []
    for side, axis, lo, hi, station in (
        ("bottom", "X", x0, x1, y0), ("top", "X", x0, x1, y1),
        ("left", "Y", y0, y1, x0), ("right", "Y", y0, y1, x1),
    ):
        if axis not in axes:
            continue
        for a, b, tied in _projected_intervals(beams, axis, lo, hi, station, capture_m=reach):
            if not tied and b - a > _TOL_M:
                ends = ((a, station), (b, station)) if axis == "X" else ((station, a), (station, b))
                result.append({"side": side, "length_m": round(b - a, 4), "ends_m": ends})
    return result


def _bays(beams: list[Row], panels: list[Row], voids: list[Polygon], grids: list[Row], profile: Row) -> list[Row]:
    """Closed cells between beam centre lines, each compared with the steel issued for the rooms in it."""
    names = {axis: [(float(g["position_m"]), str(g["axis_label"])) for g in grids if g["axis_direction"] == axis]
             for axis in ("X", "Y")}

    def label(axis: str, value: float) -> str:
        return next((name for position, name in names[axis] if abs(position - value) <= _TOL_M), f"{value:.2f}")

    lines = [LineString([(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])]) for b in beams]
    result = []
    for cell in sorted(polygonize(unary_union(lines)), key=lambda p: (p.bounds[1], p.bounds[0])):
        x0, y0, x1, y1 = cell.bounds
        inside = [(p, p["shape"].intersection(cell).area) for p in panels if p["shape"] is not None]
        inside = [(p, area) for p, area in inside if area > _MIN_AREA_M2]
        loaded = [(p, area) for p, area in inside if p["action"] != "slab_on_ground"]
        short, long = sorted((x1 - x0, y1 - y0))
        void = sum(cell.intersection(v).area for v in voids)
        row: Row = {
            "bay": f"{label('X', x0)}-{label('X', x1)} / {label('Y', y0)}-{label('Y', y1)}",
            "short_m": round(short, 3), "long_m": round(long, 3), "void_m2": round(void, 3),
            "panels": [p["code"] for p, _ in inside],
        }
        result.append(row)
        if not loaded:
            row["status"] = "ground" if inside else "empty"
            continue
        issued = [p["design"] for p, _ in loaded]
        row["issued_spacing_mm"] = max(int(d["bar_spacing_mm"]) for d in issued)
        row["issued_thickness_mm"] = min(float(d["selected_thickness_mm"]) for d in issued)
        if void > _MIN_AREA_M2:
            row["status"] = "opening"
            continue
        if abs(cell.area - short * long) > _MIN_AREA_M2:
            row["status"] = "shape"
            continue
        weight = sum(area for _, area in loaded)
        dead, live = (sum(float(p["design"][key]) * area for p, area in loaded) / weight
                      for key in ("qd_kpa", "ql_kpa"))
        need = design_rc_slab_panel({
            "panel_id": row["bay"], "room_code": row["bay"], "floor_number": loaded[0][0]["design"]["floor_number"],
            "action_type": "one_way" if long / short > 2.0 else "two_way", "lx_m": short, "ly_m": long,
            "thickness_m": row["issued_thickness_mm"] / 1000, "dead_kn": dead * short * long,
            "live_kn": live * short * long,
        }, profile)
        row.update(
            required_spacing_mm=int(need["bar_spacing_mm"]),
            required_thickness_mm=float(need["selected_thickness_mm"]),
            moment_knm_m=max(need["mu_pos_knm_m"], need["mu_neg_knm_m"]),
        )
        enough = (need["passed"] and row["required_thickness_mm"] <= row["issued_thickness_mm"] + 1e-6
                  and row["required_spacing_mm"] >= row["issued_spacing_mm"]
                  and all(int(d["bar_diameter_mm"]) >= int(need["bar_diameter_mm"]) for d in issued))
        row["status"] = "enough" if enough else "short"
    return result


def floor_framing(geometry: Row, bundle: Row) -> list[Row]:
    """Beams, slab panels, openings and quantities of every storey, keyed by the schedule IDs."""
    from app.services.calculators.floor_plate_source import read_floor_plate_region_mm

    ancillary = geometry["ancillary_geometry"]
    takeoff = bundle["rebar_takeoff"]
    concrete = _by_member(takeoff["concrete_rows"], {"grade_beam", "floor_beam", "suspended_slab", "slab_on_ground"})
    steel = _by_member(takeoff["rebar_rows"], {"grade_beam", "floor_beam", "slab"})
    beam_design = {str(b["beam_id"]): b for b in bundle["beam_designs"]}
    room_of = {f"S{r['floor_number']}-{r['room_code']}": str(r["room_id"]) for r in bundle["framing"]["room_loads"]}
    boundaries = geometry.get("boundaries") or []
    ground = _floors(geometry)[0]["number"]

    def quantity(code: str) -> tuple[float, float]:
        rows = concrete.get(code, [])
        if len(rows) != 1:
            raise ValueError(f"{code} needs one concrete quantity, found {len(rows)}")
        return float(rows[0]["net_volume_m3"]), round(sum(float(r["weight_kg"]) for r in steel.get(code, [])), 2)

    result = []
    for floor in _floors(geometry):
        number = floor["number"]
        beams = [b for b in ancillary["beams_v2"] if int(b["floor_number"]) == number]
        beam_rows = []
        for beam in beams:
            volume, mass = quantity(str(beam["beam_code"]))
            beam_rows.append({
                "code": str(beam["beam_code"]), "beam_id": str(beam["id"]),
                "start_m": (float(beam["start_x_m"]), float(beam["start_y_m"])),
                "end_m": (float(beam["end_x_m"]), float(beam["end_y_m"])),
                "width_mm": 1000 * float(beam["width_m"]), "depth_mm": 1000 * float(beam["depth_m"]),
                "top_m": float(beam["top_z_m"]), "clear_m": float(beam["clear_length_m"]),
                "passed": beam_design[str(beam["id"])].get("passed") is True,
                "concrete_m3": volume, "steel_kg": mass,
            })
        plate = None
        if floor["plate"]:
            region = read_floor_plate_region_mm(floor["plate"], floor_id=floor["id"], floor_number=number)
            plate = unary_union([Polygon(
                [(x / 1000, y / 1000) for x, y in p.exterior.coords],
                [[(x / 1000, y / 1000) for x, y in ring.coords] for ring in p.interiors],
            ) for p in _parts(region)])
        voids: list[Polygon] = []
        for shaft in ancillary.get("stair_shafts") or []:
            if not int(shaft.get("bottom_floor_number", ground)) < number <= int(shaft.get("top_floor_number", number)):
                continue
            x, y = float(shaft["x_m"]), float(shaft["y_m"])
            hole = box(x, y, x + float(shaft["width_m"]), y + float(shaft["length_m"]))
            voids += [p for p in _parts(hole.difference(plate) if plate is not None else hole) if p.area > _MIN_AREA_M2]
        panels = []
        for design in bundle["slab_designs"]:
            if int(design["floor_number"]) != number:
                continue
            code = str(design["panel_id"])
            shape = _room_polygon(room_of[code], boundaries)
            volume, mass = quantity(code)
            action = str(design["action_type"])
            axes = ""
            if shape is not None and action != "slab_on_ground":
                x0, y0, x1, y1 = shape.bounds
                axes = "XY" if action == "two_way" else "X" if x1 - x0 >= y1 - y0 else "Y"
            panels.append({
                "code": code, "action": action, "design": design, "shape": shape, "bearing_axes": axes,
                "beams": [str(b["beam_code"]) for b in beams if code in (b.get("slab_panel_ids") or [])],
                "open_edges": _open_edges(beams, shape, axes) if shape is not None else [],
                "void_m2": round(sum(shape.intersection(v).area for v in voids), 4) if shape is not None else 0.0,
                "concrete_m3": volume, "steel_kg": mass,
            })
        shapes = [p["shape"] for p in panels if p["shape"] is not None]
        covered = unary_union([*shapes, *voids])
        rest = plate.difference(covered) if plate is not None else Polygon()
        open_plate = rest.buffer(-WALL_STRIP_M, join_style="mitre").buffer(WALL_STRIP_M, join_style="mitre")
        missing = [p for p in _parts(open_plate) if p.area > _MIN_AREA_M2]
        shared = 0.0
        if number > ground and shapes:
            # Floor beams and the columns below share the slab depth with the panels above them.
            half = [(b, float(b["width_m"]) / 2) for b in beams]
            solids = [LineString([(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])]).buffer(
                w, cap_style="flat") for b, w in half]
            solids += [box(c["x_m"] - c["section_width_m"] / 2, c["y_m"] - c["section_depth_m"] / 2,
                           c["x_m"] + c["section_width_m"] / 2, c["y_m"] + c["section_depth_m"] / 2)
                       for c in ancillary["columns_v2"] if int(c["floor_number"]) == number - 1]
            solid = unary_union(solids)
            shared = sum(p["shape"].intersection(solid).area * float(p["design"]["selected_thickness_mm"]) / 1000
                         for p in panels if p["shape"] is not None and p["action"] != "slab_on_ground")
        result.append({
            "number": number, "level_m": floor["level_m"], "beams": beam_rows, "panels": panels,
            "columns": [{"code": str(c["column_label"]), "x_m": float(c["x_m"]), "y_m": float(c["y_m"]),
                         "width_m": float(c["section_width_m"]), "depth_m": float(c["section_depth_m"])}
                        for c in ancillary["columns_v2"] if int(c["floor_number"]) == number],
            "grids": ancillary.get("structural_grids_v2") or [], "plate": plate,
            "voids": [{"shape": v, "area_m2": round(v.area, 3), "open_edges": _open_edges(beams, v, "XY")}
                      for v in voids],
            "undesigned": missing, "undesigned_m2": round(sum(p.area for p in missing), 3),
            "bays": _bays(beams, panels, voids, ancillary.get("structural_grids_v2") or [], bundle["profile"]),
            "beam_concrete_m3": round(sum(b["concrete_m3"] for b in beam_rows), 4),
            "slab_concrete_m3": round(sum(p["concrete_m3"] for p in panels), 4),
            "shared_concrete_m3": round(shared, 4),
            "steel_kg": round(sum(r["steel_kg"] for r in [*beam_rows, *panels]), 2),
        })
    return result
