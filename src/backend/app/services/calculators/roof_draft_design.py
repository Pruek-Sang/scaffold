"""Preliminary roof framing, edge and gutter design solved from the frozen roof and its columns.

The result is a draft for engineer review. Every number is rebuilt from the stored inputs when it is
read, so a changed roof, column, section or load cannot keep an old result. Connections, anchors,
the concrete roof beam and the public drain connection stay on the review list.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Iterable
from copy import deepcopy
from functools import lru_cache, partial
from typing import Any

from shapely.geometry import Point, Polygon

from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG, check_cz_purlin_dsm_and_ec3
from app.services.calculators.roof_site_wind import RoofWind, tent_cells, tributary_mm

KEY = "roof_draft_design_basis"
PROPERTY = "draft_design"
SCHEMA = "scaffold.roof_draft_design/1"
ROOF_PURLIN_CHECK_SCHEMA = "scaffold.roof_purlin_check/2"
ROOF_MEMBER_TRANSFER_SCHEMA = "scaffold.roof_member_load_transfer/1"
ROOF_ACTION_CASES = ("dead_kn", "roof_live_kn", "wind_down_kn", "wind_uplift_kn")
STEEL_E_MPA = 203_000.0
PURLIN_CHECK_UNITS: dict[str, str] = {
    "length": "mm",
    "span": "mm",
    "deflection": "mm",
    "stress": "MPa",
    "pressure": "kPa",
    "reaction": "kN",
    "angle": "deg",
    "grid": "m",
}
NOTE = "PRELIMINARY DRAFT - ENGINEER REVIEW REQUIRED"

# Stated assumptions of the draft. None of them is a survey, a product approval or a code clause.
BASIS: dict[str, Any] = {
    "dead_kpa": 0.25, "live_kpa": 0.50, "wind_down_kpa": 0.30, "wind_uplift_kpa": 0.90,
    "fy_mpa": 245.0, "fu_mpa": 400.0, "deflection_ratio": 180.0,
    "load_source": "SCAFFOLD preliminary roof load profile (civil_v2 cold-formed purlin screen)",
    "steel": "Light lip channel, assumed Fy 245 MPa; mill certificate required",
    "sheet_span_mm": 1000.0,
    "rainfall_mm_h": 150.0, "runoff": 1.0,
    "rain_source": "Draft assumption 150 mm/h; replace with the local rainfall station record",
    "pvc_manning_n": 0.011, "gutter_manning_n": 0.013,
}
REVIEW = (
    "Wind zone, internal pressure and uplift anchorage",
    "Welds, bolts, cleats, seat plates and anchors at every support",
    "Concrete roof beam and column head under the listed roof reactions",
    "Roof sheet, fascia, soffit and gutter product data",
    "Local rainfall intensity, gutter overflow and the public drain connection",
)
CLEAR = 25.0
RAIL = 50.0  # Flange width shared by every section used in this draft.
SOFFIT_FRAME = 25.0
BOARD = {"fascia": ("ARCH-FASCIA-8", 16.0, 200.0), "soffit": ("ARCH-SOFFIT-V3", 4.0)}
_SECTIONS = ("C100x50x20x2.3", "C125x50x20x2.3", "C150x50x20x2.3", "C150x50x20x3.2")
_WIND_BEAMS = ("C200x75x20x2.3", "C200x75x20x3.2")
_WIND_SECTIONS = ("C100x50x20x2.3", "C125x50x20x2.3", "C125x50x20x3.2", "C150x50x20x2.3", "C150x50x20x3.2")


class DraftRoofError(ValueError):
    """The frozen roof and columns do not fit this draft method."""


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class RoofTransferError(ValueError):
    """The drawn members do not form a complete and balanced load path to the columns."""


def roof_wind(site: dict[str, Any] | None, solved: dict[str, Any]) -> RoofWind | None:
    """Wind of one roof plane. Runs stored before the site wind keep the fixed values of BASIS."""
    return RoofWind(site, solved, (BASIS["wind_down_kpa"], BASIS["wind_uplift_kpa"])) if site else None


def roof_surface_loads(gravity: dict[str, float] | None = None, wind: RoofWind | None = None) -> dict[str, float]:
    """Unfactored loads. The cover is per sloping m², every other action is per plan m²."""
    down, up = wind.main if wind else (float(BASIS["wind_down_kpa"]), float(BASIS["wind_uplift_kpa"]))
    return {
        "covering_dead_kpa": float(gravity["covering_dead"] if gravity else BASIS["dead_kpa"]),
        "equipment_dead_kpa": float(gravity["permanent_equipment"]) if gravity else 0.0,
        "roof_live_kpa": float(gravity["ordinary_roof_live"] if gravity else BASIS["live_kpa"]),
        "wind_down_kpa": down,
        "wind_uplift_kpa": up,
    }


def surface_actions(loads: dict[str, float], surface_m2: float, plan_m2: float) -> dict[str, float]:
    return {
        "dead_kn": loads["covering_dead_kpa"] * surface_m2 + loads["equipment_dead_kpa"] * plan_m2,
        "roof_live_kn": loads["roof_live_kpa"] * plan_m2,
        "wind_down_kn": loads["wind_down_kpa"] * plan_m2,
        "wind_uplift_kn": loads["wind_uplift_kpa"] * plan_m2,
    }


def _dead_action(value: float) -> dict[str, float]:
    return {case: value if case == "dead_kn" else 0.0 for case in ROOF_ACTION_CASES}


def _scaled(actions: dict[str, float], share: float) -> dict[str, float]:
    return {case: actions[case] * share for case in ROOF_ACTION_CASES}


def _accumulate(total: dict[str, float], actions: dict[str, float], share: float = 1.0) -> None:
    for case in ROOF_ACTION_CASES:
        total[case] += actions[case] * share


def transfer_record(
    *,
    loads: dict[str, float],
    surface_m2: float,
    plan_m2: float,
    steel_kn: float,
    points: list[tuple[float, float, dict[str, float]]],
    columns: dict[str, tuple[float, float]],
    reactions: dict[str, dict[str, float]],
    carriers: dict[str, set[str]],
    face_offsets: Iterable[tuple[float, float, dict[str, float]]] = (),
    moment_limit_kn_m: float = 1e-6,
    member_wind: bool = False,
) -> dict[str, Any]:
    """Check force and moment balance about both plan axes, then freeze the column reactions."""
    covering = loads["covering_dead_kpa"] * surface_m2
    equipment = loads["equipment_dead_kpa"] * plan_m2
    applied = surface_actions(loads, surface_m2, plan_m2)
    applied["dead_kn"] += steel_kn
    if member_wind:
        # The zones of the secondary members give no single surface pressure. Their sum is the applied wind.
        for case in ("wind_down_kn", "wind_uplift_kn"):
            applied[case] = math.fsum(row[case] for _, _, row in points)
    force_error = moment_error = 0.0
    for case in ROOF_ACTION_CASES:
        force_error = max(force_error, abs(math.fsum(row[case] for row in reactions.values()) - applied[case]))
        acting = (math.fsum(x * row[case] for x, _, row in points), math.fsum(y * row[case] for _, y, row in points))
        bearing = (
            math.fsum([columns[key][0] * row[case] for key, row in reactions.items()]
                      + [dx * row[case] for dx, _, row in face_offsets]),
            math.fsum([columns[key][1] * row[case] for key, row in reactions.items()]
                      + [dy * row[case] for _, dy, row in face_offsets]),
        )
        moment_error = max(moment_error, *(abs(a - b) / 1000.0 for a, b in zip(acting, bearing, strict=True)))
    if not force_error <= 1e-9 or not moment_error <= moment_limit_kn_m:
        raise RoofTransferError(
            f"Roof load path is not balanced: {force_error:.3e} kN and {moment_error:.3e} kN.m"
        )
    # Adding zero removes a negative zero, which JSON storage does not keep.
    rounded = {key: {case: round(row[case], 9) + 0.0 for case in ROOF_ACTION_CASES}
               for key, row in reactions.items()}
    return {
        "schema": ROOF_MEMBER_TRANSFER_SCHEMA,
        "surface_loads_kpa": dict(loads),
        "surface_applied_kn": {
            "dead_covering_kn": covering, "dead_equipment_kn": equipment, "dead_steel_kn": steel_kn, **applied,
        },
        "equilibrium_max_error_kn": round(force_error, 12),
        "moment_max_error_kn_m": round(moment_error, 6) + 0.0,
        "candidate_column_ids": sorted(columns),
        "bearing_column_ids": sorted(key for key, row in rounded.items() if any(row.values())),
        "column_reactions": [
            {"column_id": key, "x_mm": columns[key][0], "y_mm": columns[key][1],
             "source_carrier_ids": sorted(carriers[key]), "actions_kn": rounded[key]}
            for key in sorted(rounded) if any(rounded[key].values())
        ],
    }


def _member_weight_kn(member: dict[str, Any]) -> float:
    item = PURLIN_CATALOG[str(member["section"])]
    return float(member["length_mm"]) / 1000.0 * int(member["plies"]) * item.weight_kg_m * 9.80665e-3


def _distribute_point_to_stations(u_pt: float, stations: list[float], force: float) -> list[float]:
    """Determinate two-support lever-arm reaction for a point load along sorted support stations."""
    n = len(stations)
    if n == 0:
        raise RoofTransferError("A roof member has no support")
    if n == 1:
        return [force]
    out = [0.0] * n
    if u_pt <= stations[0]:
        k = 0
    elif u_pt >= stations[-1]:
        k = n - 2
    else:
        k = 0
        for idx in range(n - 1):
            if stations[idx] <= u_pt <= stations[idx + 1]:
                k = idx
                break
    span = stations[k + 1] - stations[k]
    if abs(span) <= 1e-12:
        out[k] = force
        return out
    right = force * (u_pt - stations[k]) / span
    out[k] += force - right
    out[k + 1] += right
    return out


def _distribute_line_to_stations(
    u_start: float, u_end: float, stations: list[float], load: float,
) -> list[float]:
    """Distribute a uniform load over [u_start, u_end] across sorted support stations with exact balance."""
    lo, hi = (u_start, u_end) if u_start <= u_end else (u_end, u_start)
    if hi - lo <= 1e-12:
        return _distribute_point_to_stations((lo + hi) / 2.0, stations, load)
    cuts = [lo, *[s for s in stations if lo + 1e-9 < s < hi - 1e-9], hi]
    out = [0.0] * len(stations)
    remaining = load
    for idx, (a, b) in enumerate(zip(cuts, cuts[1:])):
        part = remaining if idx == len(cuts) - 2 else load * (b - a) / (hi - lo)
        remaining -= part
        shares = _distribute_point_to_stations((a + b) / 2.0, stations, part)
        for s_i, val in enumerate(shares):
            out[s_i] += val
    return out


@lru_cache(maxsize=512)
def _capacity(section: str, unbraced_mm: float, fy_mpa: float, fu_mpa: float) -> tuple[float, float, float]:
    """Return gravity moment, uplift moment (kN.m) and shear (kN) of one channel."""
    row = check_cz_purlin_dsm_and_ec3(
        section_name=section, span_m=unbraced_mm / 1000, spacing_m=1.0, roof_slope_deg=0.0, continuous_spans=1,
        sag_rod_count=0, fy_mpa=fy_mpa, fu_mpa=fu_mpa, e_mpa=STEEL_E_MPA)["capacities"]
    return (min(row["phi_mn_dsm_gravity_knm"], row["mc_rd_ec3_ewm_knm"]), row["phi_mn_dsm_uplift_knm"],
            row["phi_vn_kn"])


@lru_cache(maxsize=4096)
def _beam(length: float, supports: tuple[float, float], load: float, tip: float = 0.0) -> dict[str, float]:
    """Statically determinate beam in mm and N/mm with two supports and an optional load at its end.

    Many options share one member, so results are kept. Callers only read them.
    """
    a, b = supports
    total = load * length
    right = (total * (length / 2 - a) + tip * (length - a)) / (b - a)
    left = total + tip - right
    steps = 400
    dx = length / steps
    moments = []
    shear = 0.0
    for i in range(steps + 1):
        x = i * dx
        moments.append(-load * x * x / 2 + left * max(0.0, x - a) + right * max(0.0, x - b))
        for side in (x - 1e-6, x + 1e-6):
            if 0 <= side <= length:
                shear = max(shear, abs(-load * side + left * (side > a) + right * (side > b)))
    # Integrate curvature twice and remove the line through both supports.
    slope = rise = 0.0
    curve = [0.0]
    for first, second in zip(moments, moments[1:]):
        rise += slope * dx + (2 * first + second) * dx * dx / 6
        slope += (first + second) * dx / 2
        curve.append(rise)

    def at(x: float) -> float:
        i = min(steps - 1, int(x / dx))
        return curve[i] + (curve[i + 1] - curve[i]) * (x / dx - i)

    tilt = (at(b) - at(a)) / (b - a)
    sag = max(abs(curve[i] - at(a) - tilt * (i * dx - a)) for i in range(steps + 1))
    return {"moment_nmm": max(abs(value) for value in moments), "shear_n": shear, "sag": sag,
            "left_n": left, "right_n": right}


def _check(role: str, section: str, plies: int, length: float, supports: tuple[float, float], width: float,
           brace: float, slope: float, tip_width: float = 0.0, extra_kn_m: float = 0.0,
           *, gravity: dict[str, float] | None = None, wind: tuple[float, float] | None = None) -> dict[str, Any]:
    """Check one member for a tributary width, all in the direction normal to the roof."""
    item = PURLIN_CATALOG[section]
    cos = math.cos(math.radians(slope))
    own = plies * item.weight_kg_m * 9.80665e-3 + extra_kn_m
    dead = (BASIS["dead_kpa"] * width / 1000 + own) * cos
    live = BASIS["live_kpa"] * width / 1000 * cos * cos
    stabilizing = dead
    if gravity is not None:
        # Cover mass is per sloping m². The other two actions are per plan m².
        # Don't credit provisional equipment weight against uplift.
        if tip_width:
            raise ValueError("Residential gravity envelope requires a uniform tributary strip")
        dead = ((gravity["covering_dead"] + gravity["permanent_equipment"] * cos) * width / 1000 + own) * cos
        live = gravity["ordinary_roof_live"] * width / 1000 * cos * cos
        stabilizing = min(stabilizing, (BASIS["dead_kpa"] * width / 1000 + own - extra_kn_m) * cos)
    down, up = (value * width / 1000 for value in wind or (BASIS["wind_down_kpa"], BASIS["wind_uplift_kpa"]))
    tip_dead, tip_live, tip_down, tip_up = (
        value * tip_width / width if width else 0.0 for value in (dead, live, down, up))
    cases = {
        "1.4D+1.7Lr": (1.4 * dead + 1.7 * live, 1.4 * tip_dead + 1.7 * tip_live),
        "1.05D+1.275Lr+1.6Wd": (1.05 * dead + 1.275 * live + 1.6 * down,
                                1.05 * tip_dead + 1.275 * tip_live + 1.6 * tip_down),
        "0.9D-1.6Wu": (0.9 * stabilizing - 1.6 * up, 0.9 * tip_dead - 1.6 * tip_up),
    }
    gravity_capacity, uplift, shear = _capacity(section, brace, BASIS["fy_mpa"], BASIS["fu_mpa"])
    utilization, reactions = {}, {}
    for name, (line, tip) in cases.items():
        row = _beam(length, supports, line, tip * 1000)
        strong = (min(gravity_capacity, uplift)
                  if line < 0 or len(supports) == 2 and supports != (0.0, length) else gravity_capacity)
        bending = row["moment_nmm"] / 1e6 / (plies * strong)
        cut = row["shear_n"] / 1000 / (plies * shear)
        utilization[name] = round(math.hypot(bending, cut), 4)
        reactions[name] = [round(row["left_n"] / 1000, 3), round(row["right_n"] / 1000, 3)]
    service = _beam(length, supports, dead + live, (tip_dead + tip_live) * 1000)
    deflection = service["sag"] / (STEEL_E_MPA * plies * item.ix_mm4)
    limit = (supports[1] - supports[0]) / BASIS["deflection_ratio"]
    return {"role": role, "section": section, "plies": plies, "length_mm": round(length, 3),
            "support_stations_mm": [round(value, 3) for value in supports], "tributary_width_mm": round(width, 3),
            "brace_spacing_mm": round(brace, 3), "utilization": utilization, "support_reactions_kn": reactions,
            "deflection_mm": round(deflection, 3), "deflection_limit_mm": round(limit, 3),
            **({"wind_kpa": list(wind)} if wind else {}),
            "passes": max(utilization.values()) <= 1.0 and deflection <= limit}


def _stations(first: float, last: float, spacing: float, blocks: list[tuple[float, float]]) -> list[float]:
    """Spread lines between two ends and move any line that meets a column head."""
    count = max(1, math.ceil((last - first) / spacing - 1e-9))
    result = []
    for i in range(count + 1):
        value = first + (last - first) * i / count
        for low, high in blocks:
            if low < value < high:
                value = min((low, high), key=lambda edge: (abs(edge - value), edge))
        result.append(round(value, 3))
    if any(b - a < RAIL + CLEAR for a, b in zip(result, result[1:])):
        raise DraftRoofError("Two roof members fall on one line")
    return result


def _solid(member: str, role: str, section: str, plies: int, start: list[float], direction: list[float],
           profile: list[list[float]], thickness: float, axis: list[list[float]], length: float) -> dict[str, Any]:
    """Store one member as a vertical profile with a horizontal thickness, the solid every view draws."""
    return {"id": member, "role": role, "section": section, "plies": plies, "length_mm": round(length, 3),
            "start_mm": [round(v, 3) for v in start], "direction_xy": direction,
            "profile_sz_mm": [[round(s, 3), round(z, 3)] for s, z in profile], "thickness_mm": round(thickness, 3),
            "axis_mm": [[round(v, 3) for v in point] for point in axis]}


class _Frame:
    """Map fall distance v and cross distance u of an axis-aligned roof to plan coordinates."""

    def __init__(self, across_x: bool) -> None:
        self.across_x = across_x

    def xy(self, u: float, v: float) -> list[float]:
        return [u, v] if self.across_x else [v, u]

    def uv(self, x: float, y: float) -> tuple[float, float]:
        return (x, y) if self.across_x else (y, x)

    def solid_along_fall(self, member: str, role: str, section: str, plies: int, *,
                         u: float, profile: list[list[float]], width: float,
                         axis: list[list[float]], length: float) -> dict[str, Any]:
        points = [[*self.xy(u, v), z] for v, z in axis]
        return _solid(member, role, section, plies, self.xy(u, 0.0), self.xy(0.0, 1.0), profile, width, points, length)

    def solid_across(self, member: str, role: str, section: str, plies: int, *,
                     u: tuple[float, float], profile: list[list[float]],
                     axis: tuple[float, float]) -> dict[str, Any]:
        """Extrude a cross-section in the fall plane over the member length."""
        points = [[*self.xy(value, axis[0]), axis[1]] for value in u]
        return _solid(member, role, section, plies, self.xy((u[0] + u[1]) / 2, 0.0), self.xy(0.0, 1.0), profile, u[1] - u[0], points,
                      u[1] - u[0])


def _rows(columns: list[dict[str, Any]], frame: _Frame) -> dict[float, list[dict[str, Any]]]:
    rows: dict[float, list[dict[str, Any]]] = {}
    for column in columns:
        u, v = frame.uv(column["x_mm"], column["y_mm"])
        rows.setdefault(round(v, 3), []).append({**column, "u": u, "v": v, "half": column["width_mm"] / 2})
    return {v: sorted(rows[v], key=lambda row: row["u"]) for v in sorted(rows)}


def _plumb(line_v: tuple[float, float], top: Any, depth: float) -> list[list[float]]:
    (a, b) = line_v
    return [[a, top(a) - depth], [b, top(b) - depth], [b, top(b)], [a, top(a)]]


def _gable(solved: dict[str, Any], columns: list[dict[str, Any]], drop: float,
           wind: RoofWind | None = None) -> dict[str, Any]:
    """Purlins over rafters. The slope beside the inner column row carries the ridge hinge on its cantilever."""
    ring = solved["boundary_mm"]
    ridge, = solved["ridges"]
    frame = _Frame(abs(ridge[0][1] - ridge[1][1]) < 1e-6)
    ends = [frame.uv(p[0], p[1]) for p in ring]
    u0, u1 = min(p[0] for p in ends), max(p[0] for p in ends)
    v0, v1 = min(p[1] for p in ends), max(p[1] for p in ends)
    peak = frame.uv(*ridge[0][:2])[1]
    eave_z = float(solved["eave_elevation_mm"])
    pitch = solved["inputs"]["slope_deg"]
    tan, cos, sin = (f(math.radians(pitch)) for f in (math.tan, math.cos, math.sin))
    rows = _rows(columns, frame)
    inner = [v for v in rows if v0 < v < v1]
    if len(inner) < 3 or not inner[0] < peak < inner[-1]:
        raise DraftRoofError("The gable needs two outer column rows and one inner row")
    middle = min(inner[1:-1], key=lambda v: (abs(v - peak), v))
    if abs(middle - peak) < 1.0:
        raise DraftRoofError("A ridge-supported roof needs another framing method")
    carrier = 1.0 if middle > peak else -1.0

    def surface(v: float) -> float:
        return eave_z + min(v - v0, v1 - v) * tan

    outer = {"low": inner[0], "high": inner[-1]}
    both = [rows[v] for v in outer.values()]
    left = max(row[0]["u"] for row in both + [rows[middle]])
    right = min(row[-1]["u"] for row in both + [rows[middle]])
    if any(abs(row[0]["u"] - left) > 1 or abs(row[-1]["u"] - right) > 1 for row in both + [rows[middle]]):
        raise DraftRoofError("The column rows do not frame one rectangle")
    blocks = [(c["u"] - c["half"] - RAIL / 2 - CLEAR, c["u"] + c["half"] + RAIL / 2 + CLEAR)
              for v in (*outer.values(), middle) for c in rows[v]]
    blocks += [(c["u"] - c["half"] - RAIL - CLEAR, c["u"] + c["half"] + RAIL + CLEAR) for v in (middle,) for c in rows[v]]
    first, last = max(b for a, b in blocks if a < left < b), min(a for a, b in blocks if a < right < b)
    purlin = PURLIN_CATALOG[_SECTIONS[0]]
    soffit_z = eave_z - drop + float(BOARD["soffit"][1]) + SOFFIT_FRAME
    column_lines = [(v - rows[v][0]["half"] - CLEAR - purlin.depth_mm, v + rows[v][0]["half"] + CLEAR + purlin.depth_mm)
                    for v in outer.values() if surface(v) - 200 < max(c["top_mm"] for c in rows[v])]
    options = []
    for count in range(math.ceil((last - first) / 1500), math.ceil((last - first) / 500) + 1):
        us = _stations(first, last, (last - first) / count, blocks)
        gap = max(b - a for a, b in zip(us, us[1:]))
        strips = _rafter_strips(frame, us, (u0, u1), {side: (v0 if side == "low" else v1, peak, outer[side]) for side in outer},
                                wind) if wind else None
        for plies in (1, 2):
            # With site wind the two verge rafters are checked for the overhang they carry and may have more channels.
            for edge_plies in (range(plies, 5) if wind else (plies,)):
                for name in (_WIND_SECTIONS if wind else _SECTIONS[:2]):
                    design = _gable_option(
                        frame, name, plies, us, gap, pitch, (u0, u1, v0, v1, peak), outer, middle, carrier, surface,
                        column_lines, rows, soffit_z, eave_z, edge_plies, strips, wind)
                    if design is not None:
                        # Four channels side by side are hard to join, so they are used only when nothing else passes.
                        options.append((edge_plies > 3, design["steel_kg"], count, plies, name, design))
    options = [row for row in options if all(check["passes"] for check in row[5]["checks"])]
    if not options:
        raise DraftRoofError("No listed light channel carries this gable")
    return {**min(options, key=lambda row: row[:5])[5], "fall_axis": "y" if frame.across_x else "x",
            "soffit_z_mm": round(eave_z - drop, 3), "sin": round(sin, 9), "cos": round(cos, 9)}


def _rafter_strips(frame: _Frame, us: list[float], sides: tuple[float, float], slopes: dict[str, tuple[float, float, float]],
                   wind: RoofWind) -> dict[str, tuple[float, tuple[float, float]]]:
    """Tributary width and wind of the verge rafters and of the strongest rafter between them.

    The wind is the uniform pressure that bends a rafter between its wall and the ridge as much as its zones do.
    """
    last, rows = len(us) - 1, []
    # Between the verges the zones repeat, so the first inner rafters and the middle one show the largest wind.
    for index in sorted({0, 1, 2, last // 2, last - 2, last - 1, last} & set(range(len(us)))):
        found = []
        for eave, peak, wall in slopes.values():
            cells = tent_cells(us, index, sides, (eave, peak), frame.xy)
            found.append((tributary_mm(cells, (eave, peak)),
                          wind.bending(cells, lambda x, y: frame.uv(x, y)[1], (wall, peak))))
        rows.append((max(row[0] for row in found), (max(row[1][0] for row in found), max(row[1][1] for row in found))))
    result = {"edge": max((rows[0], rows[-1]), key=lambda row: row[0] * row[1][1])}
    inner = rows[1:-1] or [rows[0]]
    result["inner"] = (max(row[0] for row in inner), (max(row[1][0] for row in inner), max(row[1][1] for row in inner)))
    return result


def _gable_option(
    frame: _Frame, name: str, plies: int, us: list[float], gap: float, pitch: float,
    bounds: tuple[float, float, float, float, float], outer: dict[str, float], middle: float, carrier: float,
    surface: Callable[[float], float], column_lines: list[tuple[float, float]], rows: dict[float, list[dict[str, Any]]],
    soffit_z: float, eave_z: float, edge_plies: int, strips: dict[str, tuple[float, tuple[float, float]]] | None,
    wind: RoofWind | None,
) -> dict[str, Any] | None:
    u0, u1, v0, v1, peak = bounds
    section, purlin = PURLIN_CATALOG[name], PURLIN_CATALOG[_SECTIONS[0]]
    cos, sin = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    top_drop, full_drop = purlin.depth_mm / cos, (purlin.depth_mm + section.depth_mm) / cos
    half_beam = 75.0
    seats = {side: min(surface(v - half_beam), surface(v + half_beam)) - full_drop for side, v in outer.items()}
    if min(seats.values()) < eave_z + 2.0:
        return None  # The rafter would cut into the concrete roof beam below it.
    members, checks = [], []
    slopes = {"low": (v0, peak, 1.0), "high": (v1, peak, -1.0)}
    for side, (eave, top, sign) in slopes.items():
        a, b = eave + sign * 5.0, top - sign * 5.0

        def upper(v: float) -> float:
            return surface(v) - top_drop

        profile = [[a, max(soffit_z, surface(a) - full_drop)], [b, surface(b) - full_drop], [b, upper(b)], [a, upper(a)]]
        # The tail is cut level above the soffit frame where the full depth does not fit.
        level = eave + sign * max(0.0, (soffit_z + full_drop - eave_z) / math.tan(math.radians(pitch)))
        if sign * (level - a) > 1.0:
            profile.insert(1, [level, soffit_z])
        for i, u in enumerate(us, 1):
            centre = (top_drop + full_drop) / 2
            count = edge_plies if i in (1, len(us)) else plies
            members.append(frame.solid_along_fall(
                f"RF-{side[0].upper()}{i:02d}", "rafter", name, count, u=u, profile=profile, width=count * section.flange_mm,
                axis=[[a, surface(a) - centre], [b, surface(b) - centre]], length=abs(b - a) / cos))
    # Purlin lines from the ridge to the eave, kept off the column heads.
    lines = {}
    for side, (eave, top, sign) in slopes.items():
        start, stop = top - sign * 110.0, eave + sign * (purlin.flange_mm / 2 * cos + purlin.depth_mm * sin + 8.0)
        low, high = sorted((start, stop))
        lines[side] = _stations(low, high, BASIS["sheet_span_mm"] * cos, column_lines)
        for i, v in enumerate(lines[side], 1):
            # Rotated channel envelope: one face on the roof underside, its web normal to the slope.
            along, normal = (cos, sign * sin), (sign * sin, -cos)
            corner = (v - along[0] * RAIL / 2, surface(v) - along[1] * RAIL / 2)
            ring = [corner, (corner[0] + along[0] * RAIL, corner[1] + along[1] * RAIL)]
            ring += [(p[0] + normal[0] * purlin.depth_mm, p[1] + normal[1] * purlin.depth_mm) for p in reversed(ring)]
            purlin_centre = (v + normal[0] * purlin.depth_mm / 2, surface(v) + normal[1] * purlin.depth_mm / 2)
            members.append(frame.solid_across(
                f"PL-{side[0].upper()}{i:02d}", "purlin", purlin.name, 1, u=(u0 + 5.0, u1 - 5.0),
                profile=[list(p) for p in ring], axis=purlin_centre))
    pitch_line = max((b - a) / cos for row in lines.values() for a, b in zip(row, row[1:]))
    if pitch_line > BASIS["sheet_span_mm"] + 200.0:
        return None
    # Purlins: the inner span as a simple span, the verge as a cantilever.
    end = max(us[0] - u0, u1 - us[-1])
    local = wind.corner() if wind else None
    checks.append(_check("purlin", purlin.name, 1, gap, (0.0, gap), pitch_line, gap, pitch, wind=local))
    checks.append(_check("purlin_verge", purlin.name, 1, gap + end, (0.0, gap), pitch_line, max(gap, end), pitch, wind=local))
    # The link slope is a simple span between its beam and the ridge hinge.
    link, carry = ("low", "high") if carrier > 0 else ("high", "low")
    tail = {side: abs(outer[side] - slopes[side][0]) / cos for side in outer}
    link_length = abs(peak - slopes[link][0]) / cos
    brace = min(2 * pitch_line, link_length)
    strip, blow = strips["inner"] if strips else (gap, None)
    first = _check("rafter_link", name, plies, link_length, (tail[link], link_length), strip, brace, pitch, wind=blow)
    checks.append(first)
    if not first["passes"]:
        return None  # An option with one failing member is never used.
    carry_length = abs(peak - slopes[carry][0]) / cos
    reach = abs(middle - slopes[carry][0]) / cos
    tip = (link_length / 2 - tail[link]) / (link_length - tail[link]) * link_length
    second = _check("rafter_carrier", name, plies, carry_length, (tail[carry], reach), strip, brace, pitch,
                    tip / 1000 * strip, wind=blow)
    checks.append(second)
    if not second["passes"]:
        return None
    if strips:
        side_width, side_blow = strips["edge"]
        checks += [
            _check("rafter_link_verge", name, edge_plies, link_length, (tail[link], link_length), side_width, brace, pitch,
                   wind=side_blow),
            _check("rafter_carrier_verge", name, edge_plies, carry_length, (tail[carry], reach), side_width, brace, pitch,
                   tip / 1000 * side_width, wind=side_blow)]
        if not all(check["passes"] for check in checks):
            return None
    # Doubled beam on posts at the inner row, under the carrier rafters.
    spans = [b["u"] - a["u"] for a, b in zip(rows[middle], rows[middle][1:])]
    reaction = max(abs(second["support_reactions_kn"][case][1]) for case in second["support_reactions_kn"])
    # The ridge beam carries both slopes, so it takes the wind of the main members.
    whole = _check("rafter_carrier", name, plies, carry_length, (tail[carry], reach), gap, brace, pitch,
                   tip / 1000 * gap, wind=wind.main) if wind else second
    area_load = {case: whole["support_reactions_kn"][case][1] / (gap / 1000) for case in whole["support_reactions_kn"]}
    beam = None
    for beam_plies, beam_name in ((2, s) for s in (*_SECTIONS[1:], "C150x65x20x2.3", *(_WIND_BEAMS if wind else _WIND_BEAMS[:1]))):
        row = _line_beam("ridge_side_beam", beam_name, beam_plies, max(spans), area_load, gap, pitch)
        if row["passes"]:
            beam = row
            break
    if beam is None:
        return None
    checks.append(beam)
    chosen = PURLIN_CATALOG[beam["section"]]
    half = chosen.flange_mm
    beam_top = min(surface(middle - half), surface(middle + half)) - full_drop - 2.0
    beam_bottom = beam_top - chosen.depth_mm
    ends = (rows[middle][0]["u"] - 75.0, rows[middle][-1]["u"] + 75.0)
    members.append(frame.solid_across(
        "RB-S01", "ridge_side_beam", chosen.name, 2, u=ends,
        profile=[[middle - half, beam_bottom], [middle + half, beam_bottom], [middle + half, beam_top],
                 [middle - half, beam_top]], axis=(middle, (beam_top + beam_bottom) / 2)))
    if beam_bottom <= max(c["top_mm"] for c in rows[middle]) + CLEAR:
        return None
    steel = sum(m["length_mm"] / 1000 * m["plies"] * PURLIN_CATALOG[m["section"]].weight_kg_m for m in members)
    outer_load = {side: {case: round(value[0 if side == link else 0] / (strip / 1000), 3)
                         for case, value in (first if side == link else second)["support_reactions_kn"].items()}
                  for side in outer}
    return {
        "members": members, "checks": checks, "steel_kg": round(steel, 2),
        "member_reaction_kn": round(reaction, 3),
        "posts": [{"column_id": c["id"], "x_mm": c["x_mm"], "y_mm": c["y_mm"], "top_mm": round(beam_bottom, 3)}
                  for c in rows[middle]],
        "seats": [{"kind": "roof_beam", "row_mm": round(v, 3), "underside_mm": round(seats[side], 3),
                   "beam_top_mm": round(eave_z, 3), "line_reaction_kn_m": outer_load[side],
                   "column_ids": [c["id"] for c in rows[v]]} for side, v in outer.items()],
        "load_transfer": partial(
            _gable_load_transfer, frame=frame, us=us, bounds=bounds, outer=outer, middle=middle,
            link=link, carry=carry, slopes=slopes, lines=lines, rows=rows,
            beam_ends=ends, members=members, cos=cos,
        ),
    }


_NO_WIND = {"wind_down_kpa": 0.0, "wind_uplift_kpa": 0.0}


def _wind_cells(wind: RoofWind, frame: _Frame, across: tuple[float, float],
                along: tuple[float, float]) -> list[tuple[float, float, dict[str, float]]]:
    """Local wind of the secondary members as small forces over one slope."""
    count, rows = (math.ceil(abs(b - a) / 250.0) for a, b in (across, along))
    du, dv = (across[1] - across[0]) / count, (along[1] - along[0]) / rows
    area = abs(du * dv) / 1e6
    cells = []
    for i in range(count):
        for j in range(rows):
            u, v = across[0] + (i + 0.5) * du, along[0] + (j + 0.5) * dv
            down, up = wind.at(*frame.xy(u, v))
            cells.append((u, v, {**_dead_action(0.0), "wind_down_kn": down * area, "wind_uplift_kn": up * area}))
    return cells


def _gable_load_transfer(
    loads: dict[str, float],
    *,
    frame: _Frame,
    us: list[float],
    bounds: tuple[float, float, float, float, float],
    outer: dict[str, float],
    middle: float,
    link: str,
    carry: str,
    slopes: dict[str, tuple[float, float, float]],
    lines: dict[str, list[float]],
    rows: dict[float, list[dict[str, Any]]],
    beam_ends: tuple[float, float],
    members: list[dict[str, Any]],
    cos: float,
    trace: dict[str, Any] | None = None,
    wind: RoofWind | None = None,
) -> dict[str, Any]:
    """Trace sheet and purlins to rafters, the ridge hinge, the beams and the bearing columns."""
    u0, u1, _, _, peak = bounds
    weight = {str(m["id"]): _member_weight_kn(m) for m in members}
    points: list[tuple[float, float, dict[str, float]]] = []
    on_rafter: dict[str, list[list[tuple[float, dict[str, float]]]]] = {side: [[] for _ in us] for side in slopes}

    def place(u: float, v: float, actions: dict[str, float]) -> None:
        x, y = frame.xy(u, v)
        points.append((x, y, actions))

    def spread(side: str, start: float, stop: float, v: float, actions: dict[str, float]) -> None:
        place((start + stop) / 2, v, actions)
        for rafter, share in zip(on_rafter[side], _distribute_line_to_stations(start, stop, us, 1.0), strict=True):
            rafter.append((v, _scaled(actions, share)))

    plan = surface = 0.0
    for side, (eave, top, _) in slopes.items():
        half_plan = (u1 - u0) * abs(top - eave) / 1e6
        plan += half_plan
        surface += half_plan / cos
        centre = (eave + top) / 2
        spread(side, u0, u1, centre, surface_actions({**loads, **_NO_WIND} if wind else loads, half_plan / cos, half_plan))
        if wind:
            for u, v, actions in _wind_cells(wind, frame, (u0, u1), (eave, top)):
                spread(side, u, u, v, actions)
        tag = side[0].upper()
        purlins = [m for m in members if m["role"] == "purlin" and str(m["id"]).startswith(f"PL-{tag}")]
        for v, member in zip(lines[side], purlins, strict=True):
            spread(side, u0 + 5.0, u1 - 5.0, v, _dead_action(weight[str(member["id"])]))
        rafters = [m for m in members if m["role"] == "rafter" and str(m["id"]).startswith(f"RF-{tag}")]
        for rafter, u, member in zip(on_rafter[side], us, rafters, strict=True):
            own = _dead_action(weight[str(member["id"])])
            place(u, centre, own)
            rafter.append((centre, own))

    def split(side: str, index: int, inner: float) -> tuple[dict[str, float], dict[str, float]]:
        """Return the reactions at the wall beam and at the inner support of one rafter."""
        stations = sorted((outer[side], inner))
        near = stations.index(outer[side])
        result = _dead_action(0.0), _dead_action(0.0)
        for v, actions in on_rafter[side][index]:
            shares = _distribute_point_to_stations(v, stations, 1.0)
            _accumulate(result[0], actions, shares[near])
            _accumulate(result[1], actions, shares[1 - near])
        return result

    seats: dict[str, list[tuple[float, dict[str, float]]]] = {"low": [], "high": [], "middle": []}
    for index, u in enumerate(us):
        wall, ridge = split(link, index, peak)
        seats[link].append((u, wall))
        # The link rafter hangs on the cantilever of the carrier rafter at the ridge.
        on_rafter[carry][index].append((peak, ridge))
        wall, beam = split(carry, index, middle)
        seats[carry].append((u, wall))
        seats["middle"].append((u, beam))

    beam_member, = [m for m in members if m["role"] == "ridge_side_beam"]
    bearing_rows = {"low": rows[outer["low"]], "high": rows[outer["high"]], "middle": rows[middle]}
    if trace is not None:
        for name, v in (("low", outer["low"]), ("high", outer["high"]), ("middle", middle)):
            kind = "steel_points" if name == "middle" else "beam_points"
            trace.setdefault(kind, []).extend(
                {"source": f"RF-{(carry if name == 'middle' else name)[0].upper()}{i:02d}", "at_mm": tuple(frame.xy(u, v)),
                 "actions_kn": actions} for i, (u, actions) in enumerate(seats[name], 1))
    columns: dict[str, tuple[float, float]] = {}
    reactions: dict[str, dict[str, float]] = {}
    carriers: dict[str, set[str]] = {}
    for name, row in bearing_rows.items():
        stations = [float(c["u"]) for c in row]
        carrier = str(beam_member["id"]) if name == "middle" else f"roof_beam:{name}"
        for column in row:
            identity = str(column["id"])
            columns[identity] = (float(column["x_mm"]), float(column["y_mm"]))
            reactions[identity] = _dead_action(0.0)
            carriers[identity] = {carrier}
        for u, actions in seats[name]:
            for column, share in zip(row, _distribute_point_to_stations(u, stations, 1.0), strict=True):
                _accumulate(reactions[str(column["id"])], actions, share)
        if name == "middle":
            own = _dead_action(weight[str(beam_member["id"])])
            place((beam_ends[0] + beam_ends[1]) / 2, middle, own)
            for column, share in zip(row, _distribute_line_to_stations(*beam_ends, stations, 1.0), strict=True):
                _accumulate(reactions[str(column["id"])], own, share)
    return transfer_record(
        loads=loads, surface_m2=surface, plan_m2=plan, steel_kn=math.fsum(weight.values()),
        points=points, columns=columns, reactions=reactions, carriers=carriers, member_wind=wind is not None,
    )


def _line_beam(role: str, section: str, plies: int, span: float, line: dict[str, float], brace: float,
               slope: float) -> dict[str, Any]:
    """Check a level beam under a factored line load in kN/m taken from the rafter reactions."""
    item = PURLIN_CATALOG[section]
    own = plies * item.weight_kg_m * 9.80665e-3
    gravity, uplift, shear = _capacity(section, max(brace, 300.0), BASIS["fy_mpa"], BASIS["fu_mpa"])
    utilization = {}
    for case, value in line.items():
        total = value + (1.4 if value > 0 else 0.9) * own
        strong = gravity if total > 0 else uplift
        moment, cut = abs(total) * span * span / 8e6, abs(total) * span / 2000
        utilization[case] = round(math.hypot(moment / (plies * strong), cut / (plies * shear)), 4)
    # The service load is bounded by the factored gravity load divided by its smaller factor.
    service = line["1.4D+1.7Lr"] / 1.4 + own
    deflection = 5 * service * span ** 4 / (384 * STEEL_E_MPA * plies * item.ix_mm4)
    limit = span / BASIS["deflection_ratio"]
    return {"role": role, "section": section, "plies": plies, "length_mm": round(span, 3),
            "support_stations_mm": [0.0, round(span, 3)], "brace_spacing_mm": round(brace, 3),
            "line_load_kn_m": {key: round(value, 3) for key, value in line.items()}, "utilization": utilization,
            "deflection_mm": round(deflection, 3), "deflection_limit_mm": round(limit, 3),
            "passes": max(utilization.values()) <= 1.0 and deflection <= limit}


def _canopy(solved: dict[str, Any], columns: list[dict[str, Any]], drop: float,
            wind: RoofWind | None = None) -> dict[str, Any]:
    """Level purlins framed between rafters, an edge beam at the low columns and a ledger on the house beam."""
    (face,) = solved["faces"]
    fall = face["fall_direction_xy"]
    frame = _Frame(abs(fall[0]) < 1e-6)
    ends = [frame.uv(p[0], p[1]) for p in solved["boundary_mm"]]
    u0 = min(p[0] for p in ends)
    v0, v1 = min(p[1] for p in ends), max(p[1] for p in ends)
    toward = fall[1] if frame.across_x else fall[0]
    low, high = (v0, v1) if toward < 0 else (v1, v0)
    sign = 1.0 if high > low else -1.0
    pitch = solved["inputs"]["slope_deg"]
    tan = math.tan(math.radians(pitch))
    eave_z = float(solved["eave_elevation_mm"])

    def surface(v: float) -> float:
        return eave_z + abs(v - low) * tan

    rows = _rows(columns, frame)
    if len(rows) != 2 or any(len(row) != 2 for row in rows.values()):
        raise DraftRoofError("The canopy needs four corner columns")
    near = min(rows, key=lambda v: abs(v - low))
    far = max(rows, key=lambda v: abs(v - low))
    half = rows[near][0]["half"]
    (ua, ub) = (rows[near][0]["u"], rows[near][1]["u"])
    if [round(c["u"], 3) for c in rows[far]] != [round(ua, 3), round(ub, 3)]:
        raise DraftRoofError("The canopy columns do not frame one rectangle")
    rafter = PURLIN_CATALOG[_SECTIONS[0]]
    depth = rafter.depth_mm
    inside = (ua + half + CLEAR + RAIL / 2, ub - half - CLEAR - RAIL / 2)
    ledger_v = high - sign * RAIL / 2
    ledger_top = surface(high - sign * RAIL) - depth - 2.0
    span = abs(ledger_v - near)
    best = None
    for count in range(math.ceil((inside[1] - inside[0]) / 1500), math.ceil((inside[1] - inside[0]) / 500) + 1):
        us = _stations(*inside, (inside[1] - inside[0]) / count, [])
        gap = max(b - a for a, b in zip([ua, *us], [*us, ub]))
        length = abs(high - low) - 10.0
        tail = abs(near - low) - 5.0
        blow = side_blow = None
        if wind:
            lines = [ua, *us, ub]
            strips = [wind.mean(tent_cells(lines, i, (u0, max(p[0] for p in ends)), (low, high), frame.xy)) for i in range(len(lines))]
            blow = max(row[0] for row in strips[1:-1]), max(row[1] for row in strips[1:-1])
            side_blow = max(strips[0][0], strips[-1][0]), max(strips[0][1], strips[-1][1])
        main = _check("canopy_rafter", rafter.name, 1, length, (tail, tail + span), gap, 1000.0, pitch, wind=blow)
        rail = _check("canopy_side_rafter", rafter.name, 1, abs(far - near) - 2 * half, (0.0, abs(far - near) - 2 * half),
                      (us[0] - ua) / 2 + ua - u0, 1000.0, pitch, wind=side_blow)
        if not main["passes"] or not rail["passes"]:
            continue
        line = {case: value[0] / (gap / 1000) for case, value in main["support_reactions_kn"].items()}
        for name in (*_SECTIONS[1:], "C150x65x20x2.3", *(_WIND_BEAMS if wind else ())):
            edge = _line_beam("canopy_edge_beam", name, 2, ub - ua - 2 * half, line, gap, pitch)
            if edge["passes"]:
                break
        else:
            continue
        steel = len(us) * length / 1000 * rafter.weight_kg_m + 2 * (ub - ua) / 1000 * PURLIN_CATALOG[name].weight_kg_m
        if best is None or steel < best[0]:
            best = (steel, us, gap, main, rail, edge, length)
    if best is None:
        raise DraftRoofError("No listed light channel carries this canopy")
    _, us, gap, main, rail, edge, length = best
    beam = PURLIN_CATALOG[edge["section"]]
    members = []

    def along(member: str, role: str, u: float, a: float, b: float) -> None:
        members.append(frame.solid_along_fall(
            member, role, rafter.name, 1, u=u, width=RAIL, length=abs(b - a),
            profile=_plumb((a, b), surface, depth), axis=[[a, surface(a) - depth / 2], [b, surface(b) - depth / 2]]))

    for i, u in enumerate(us, 1):
        along(f"RF-C{i:02d}", "canopy_rafter", u, low + sign * 5.0, high - sign * 5.0)
    for i, u in enumerate((ua, ub), 1):
        along(f"RF-S{i:02d}", "canopy_side_rafter", u, near + sign * (half + 2), min(
            far - sign * (half + 2), high - sign * 5.0, key=lambda v: abs(v - near)))
    edge_top = min(surface(near - beam.flange_mm), surface(near + beam.flange_mm)) - depth - 2.0
    edge_bottom = edge_top - beam.depth_mm
    members.append(frame.solid_across(
        "EB-01", "canopy_edge_beam", beam.name, 2, u=(ua + half + 2, ub - half - 2), axis=(near, (edge_top + edge_bottom) / 2),
        profile=[[near - beam.flange_mm, edge_bottom], [near + beam.flange_mm, edge_bottom],
                 [near + beam.flange_mm, edge_top], [near - beam.flange_mm, edge_top]]))
    members.append(frame.solid_across(
        "LG-01", "canopy_ledger", rafter.name, 1, u=(ua + half + 2, ub - half - 2), axis=(ledger_v, ledger_top - depth / 2),
        profile=[[ledger_v - RAIL / 2, ledger_top - depth], [ledger_v + RAIL / 2, ledger_top - depth],
                 [ledger_v + RAIL / 2, ledger_top], [ledger_v - RAIL / 2, ledger_top]]))
    # Purlins sit between the rafters, so their spans follow the rafter lines.
    edges = sorted((low + sign * (RAIL / 2 + 8.0), high - sign * (RAIL / 2 + 8.0)))
    vs = _stations(edges[0], edges[1], BASIS["sheet_span_mm"], [])
    bays = list(zip([ua, *us], [*us, ub]))
    for j, v in enumerate(vs, 1):
        blocked = abs(v - near) < half + RAIL / 2 + CLEAR or abs(v - far) < half + RAIL / 2 + CLEAR
        for i, (a, b) in enumerate(bays, 1):
            start = a + (half + 2 if blocked and i == 1 else RAIL / 2 + 1)
            stop = b - (half + 2 if blocked and i == len(bays) else RAIL / 2 + 1)
            if stop - start < 50.0:
                continue
            top = min(surface(v - RAIL / 2), surface(v + RAIL / 2)) - 0.5
            members.append(frame.solid_across(
                f"PL-C{j:02d}{i:02d}", "canopy_purlin", rafter.name, 1, u=(start, stop), axis=(v, top - depth / 2),
                profile=[[v - RAIL / 2, top - depth], [v + RAIL / 2, top - depth], [v + RAIL / 2, top], [v - RAIL / 2, top]]))
    strip = max(b - a for a, b in zip(vs, vs[1:]))
    checks = [_check("canopy_purlin", rafter.name, 1, gap, (0.0, gap), strip, gap, pitch,
                     wind=wind.corner() if wind else None), main, rail, edge]
    steel = sum(m["length_mm"] / 1000 * m["plies"] * PURLIN_CATALOG[m["section"]].weight_kg_m for m in members)
    reaction = {case: round(value[1] / (gap / 1000), 3) for case, value in main["support_reactions_kn"].items()}
    return {
        "members": members, "checks": checks, "steel_kg": round(steel, 2), "posts": [],
        "fall_axis": "y" if frame.across_x else "x",
        "soffit_z_mm": round(surface(near) - depth - float(BOARD["soffit"][1]) - SOFFIT_FRAME, 3),
        "edge_casing_underside_mm": round(min(eave_z - drop, edge_bottom - 15.0), 3),
        "seats": [
            {"kind": "column_face", "row_mm": round(near, 3), "underside_mm": round(edge_bottom, 3),
             "column_ids": [c["id"] for c in rows[near]]},
            {"kind": "house_beam_face", "row_mm": round(high, 3), "underside_mm": round(ledger_top - depth, 3),
             "line_reaction_kn_m": reaction, "column_ids": [c["id"] for c in rows[far]]},
        ],
        "load_transfer": partial(
            _canopy_load_transfer, frame=frame, solved=solved,
            bounds=(u0, max(p[0] for p in ends), v0, v1), near=near, far=far, ledger_v=ledger_v,
            us=us, rows=rows, members=members,
        ),
    }


def _canopy_load_transfer(
    loads: dict[str, float],
    *,
    frame: _Frame,
    solved: dict[str, Any],
    bounds: tuple[float, float, float, float],
    near: float,
    far: float,
    ledger_v: float,
    us: list[float],
    rows: dict[float, list[dict[str, Any]]],
    members: list[dict[str, Any]],
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Trace the canopy purlins to its rafters, the edge beam, the house ledger and four columns."""
    u0, u1, v0, v1 = bounds
    ends = [float(column["u"]) for column in rows[near]]
    stations = [ends[0], *us, ends[1]]
    weight = {str(m["id"]): _member_weight_kn(m) for m in members}
    points: list[tuple[float, float, dict[str, float]]] = []
    on_rafter: list[list[tuple[float, dict[str, float]]]] = [[] for _ in stations]

    def place(u: float, v: float, actions: dict[str, float]) -> None:
        x, y = frame.xy(u, v)
        points.append((x, y, actions))

    def spread(start: float, stop: float, v: float, actions: dict[str, float]) -> None:
        place((start + stop) / 2, v, actions)
        for rafter, share in zip(on_rafter, _distribute_line_to_stations(start, stop, stations, 1.0), strict=True):
            rafter.append((v, _scaled(actions, share)))

    def axis(member: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
        first, last = member["axis_mm"]
        return frame.uv(float(first[0]), float(first[1])), frame.uv(float(last[0]), float(last[1]))

    surface_m2, plan_m2 = float(solved["surface_area_m2"]), float(solved["plan_area_m2"])
    spread(u0, u1, (v0 + v1) / 2, surface_actions(loads, surface_m2, plan_m2))
    for member in members:
        if member["role"] == "canopy_purlin":
            (start, v), (stop, _) = axis(member)
            spread(start, stop, v, _dead_action(weight[str(member["id"])]))
    sides = [m for m in members if m["role"] == "canopy_side_rafter"]
    inner = [m for m in members if m["role"] == "canopy_rafter"]
    for rafter, u, member in zip(on_rafter, stations, [sides[0], *inner, sides[1]], strict=True):
        (_, first), (_, last) = axis(member)
        own = _dead_action(weight[str(member["id"])])
        place(u, (first + last) / 2, own)
        rafter.append(((first + last) / 2, own))

    columns = {str(c["id"]): (float(c["x_mm"]), float(c["y_mm"])) for v in (near, far) for c in rows[v]}
    reactions = {identity: _dead_action(0.0) for identity in columns}
    carriers: dict[str, set[str]] = {identity: set() for identity in columns}
    edge, = [m for m in members if m["role"] == "canopy_edge_beam"]
    ledger, = [m for m in members if m["role"] == "canopy_ledger"]
    ledger_total = _dead_action(0.0)

    def carry(row: list[dict[str, Any]], carrier: str, shares: list[float], actions: dict[str, float]) -> None:
        for column, share in zip(row, shares, strict=True):
            if share:
                _accumulate(reactions[str(column["id"])], actions, share)
                carriers[str(column["id"])].add(carrier)

    for index, (u, rafter) in enumerate(zip(stations, on_rafter, strict=True)):
        side = 0 if index == 0 else 1 if index == len(stations) - 1 else None
        back = ledger_v if side is None else far
        supports = sorted((near, back))
        front = supports.index(near)
        at_edge, at_house = _dead_action(0.0), _dead_action(0.0)
        for v, actions in rafter:
            split = _distribute_point_to_stations(v, supports, 1.0)
            _accumulate(at_edge, actions, split[front])
            _accumulate(at_house, actions, split[1 - front])
        if side is not None:
            # The side rafters frame straight into the column faces.
            carrier = str(sides[side]["id"])
            own_column = [1.0 - side, float(side)]
            carry(rows[near], carrier, own_column, at_edge)
            carry(rows[far], carrier, own_column, at_house)
            continue
        shares = _distribute_point_to_stations(u, ends, 1.0)
        carry(rows[near], str(edge["id"]), shares, at_edge)
        carry(rows[far], str(ledger["id"]), shares, at_house)
        if trace is not None:
            trace.setdefault("face_points", []).append(
                {"source": str(ledger["id"]), "at_mm": tuple(frame.xy(u, far)), "actions_kn": at_house})
        _accumulate(ledger_total, at_house)
    for member, row, v in ((edge, rows[near], near), (ledger, rows[far], ledger_v)):
        (start, _), (stop, _) = axis(member)
        own = _dead_action(weight[str(member["id"])])
        place((start + stop) / 2, v, own)
        carry(row, str(member["id"]), _distribute_line_to_stations(start, stop, ends, 1.0), own)
        if member is ledger:
            _accumulate(ledger_total, own)
    dx, dy = frame.xy(0.0, ledger_v - far)
    return transfer_record(
        loads=loads, surface_m2=surface_m2, plan_m2=plan_m2, steel_kn=math.fsum(weight.values()),
        points=points, columns=columns, reactions=reactions, carriers=carriers,
        # The ledger sits on the face of the house beam, not on the column line.
        face_offsets=[(dx, dy, ledger_total)],
    )


def design_basis(wind: RoofWind | None) -> dict[str, Any]:
    """The stated assumptions, with the wind of the main members and its source when the site is known."""
    basis = deepcopy(BASIS)
    if wind is not None:
        basis.update(wind_down_kpa=wind.main[0], wind_uplift_kpa=wind.main[1], wind=wind.record())
    return basis


def basis_site(basis: dict[str, Any]) -> dict[str, Any] | None:
    """The site a stored design used, or nothing for a Run stored before the site wind."""
    site: dict[str, Any] | None = (basis.get("wind") or {}).get("site")
    return site


def build_draft_design(solved: dict[str, Any], trim: dict[str, Any], columns: list[dict[str, Any]],
                       site: dict[str, Any] | None = None) -> dict[str, Any]:
    """Solve one roof plane. Equal inputs always give an equal result."""
    from app.services.calculators.roof_geometry import validate_roof_edge_trim

    validate_roof_edge_trim(trim, solved)
    if trim["fascia_drop_mm"] != BOARD["fascia"][2]:
        raise DraftRoofError("The fascia board does not cover the stored edge height")
    family = solved["roof_family"]
    if family not in ("gable", "mono_pitch"):
        raise DraftRoofError(f"No draft framing method for a {family} roof")
    wind = roof_wind(site, solved)
    frame = _framed(solved, columns, trim["fascia_drop_mm"], site)
    # The load path is replayed on demand. Runs stored before it existed keep the same design and checksum.
    frame.pop("load_transfer")
    boundary = Polygon([p[:2] for p in solved["boundary_mm"]]).buffer(1e-6)
    corners = [list(p) for p in solved["inputs"].get("footprint_mm") or []]
    borne = [any(math.dist(p[:2], (c["x_mm"], c["y_mm"])) <= 1.0 for c in columns) for p in corners]
    plan = solved["plan_area_m2"]
    footprint_area = 0.0
    if corners:
        footprint_area = Polygon([p[:2] for p in corners]).area / 1e6
    overhang = max(0.0, plan - footprint_area)
    code, thickness, height = BOARD["fascia"]
    passed = all(row["passes"] for row in frame["checks"])
    result = {
        "schema": SCHEMA, "status": "PRELIMINARY", "construction_release": False, "note": NOTE,
        "roof_geometry_sha256": solved["geometry_sha256"], "edge_trim_checksum": trim["checksum"],
        "basis": design_basis(wind), "columns": deepcopy(columns), **frame,
        "fascia": {"code": code, "board_mm": thickness, "height_mm": height,
                   "length_m": trim["quantities"]["fascia_length_m"],
                   "fixing": "Two screws at every purlin end, rafter tail or side rafter, 600 mm at most between them"},
        "soffit": {"code": BOARD["soffit"][0], "board_mm": float(BOARD["soffit"][1]), "frame_mm": SOFFIT_FRAME,
                   "plan_area_m2": round(overhang, 6), "underside_mm": frame["soffit_z_mm"]},
        "footprint": {"corners_mm": corners, "corner_on_column": borne,
                      "inside_boundary": all(boundary.covers(Point(p[:2])) for p in corners)},
        "drafted": sorted([key for key, ok in (
            ("structure", passed), ("fascia", passed), ("soffit", passed), ("footprint", bool(corners) and all(borne) and all(boundary.covers(Point(p[:2])) for p in corners)),
        ) if ok]),
        "review": list(REVIEW),
    }
    result["checksum"] = _digest(result)
    return result


def read_draft_design(plane: dict[str, Any]) -> dict[str, Any] | None:
    """Rebuild the stored design from its own inputs and reject any difference."""
    props = plane.get("properties")
    if not isinstance(props, dict) or PROPERTY not in props:
        return None
    stored = props[PROPERTY]
    try:
        expected = _rebuild(json.dumps([props["solved_geometry"], props["edge_trim"], stored["columns"],
                                        basis_site(stored["basis"])], sort_keys=True))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"ROOF_DRAFT_DESIGN:{plane.get('id')}: incomplete source") from exc
    if stored != expected:
        raise ValueError(f"ROOF_DRAFT_DESIGN:{plane.get('id')}: stored design differs from its source")
    layout = props.get("structure_layout")
    if layout != structure_layout(str(plane["id"]), expected):
        raise ValueError(f"ROOF_DRAFT_DESIGN:{plane.get('id')}: drawn members differ from the design")
    return deepcopy(expected)


def draft_load_transfer(
    plane: dict[str, Any], gravity: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    """Replay the load path through the drawn members of one verified draft roof."""
    design = read_draft_design(plane)
    if design is None:
        return None
    solved = plane["properties"]["solved_geometry"]
    drop = plane["properties"]["edge_trim"]["fascia_drop_mm"]
    return deepcopy(_rebuild_transfer(json.dumps(
        [solved, drop, design["columns"], gravity, basis_site(design["basis"])], sort_keys=True)))


def draft_load_trace(plane: dict[str, Any], gravity: dict[str, float] | None = None, *,
                     member_wind: bool = False) -> dict[str, Any]:
    """Point loads that one verified draft roof puts on the beams of the column lines.

    ``member_wind`` takes the local wind of the rafters, for their own seats, in place of the wind of the main members.
    """
    design = read_draft_design(plane)
    if design is None:
        return {}
    solved = plane["properties"]["solved_geometry"]
    drop = plane["properties"]["edge_trim"]["fascia_drop_mm"]
    site = basis_site(design["basis"])
    wind = roof_wind(site, solved)
    gable = solved["roof_family"] == "gable"
    frame = _framed(solved, design["columns"], drop, site)
    trace: dict[str, Any] = {}
    frame["load_transfer"](roof_surface_loads(gravity, wind), trace=trace,
                           **({"wind": wind} if member_wind and gable else {}))
    return trace


def _framed(solved: dict[str, Any], columns: list[dict[str, Any]], drop: float, site: dict[str, Any] | None) -> dict[str, Any]:
    """Solve the framing once for each source. The caller gets its own top level and must not change the members."""
    return dict(_solve_frame(json.dumps([solved, columns, drop, site], sort_keys=True)))


@lru_cache(maxsize=16)
def _solve_frame(source: str) -> dict[str, Any]:
    solved, columns, drop, site = json.loads(source)
    return (_gable if solved["roof_family"] == "gable" else _canopy)(solved, columns, drop, roof_wind(site, solved))


@lru_cache(maxsize=16)
def _rebuild_transfer(source: str) -> dict[str, Any]:
    solved, drop, columns, gravity, site = json.loads(source)
    frame = _framed(solved, columns, drop, site)
    transfer: dict[str, Any] = frame["load_transfer"](roof_surface_loads(gravity, roof_wind(site, solved)))
    return {**transfer, "fall_axis": frame["fall_axis"]}


@lru_cache(maxsize=16)
def _rebuild(source: str) -> dict[str, Any]:
    solved, trim, columns, site = json.loads(source)
    design: dict[str, Any] = json.loads(json.dumps(build_draft_design(solved, trim, columns, site)))
    return design


def structure_layout(roof_id: str, design: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": "scaffold.roof_structure_layout/1", "units": "mm", "roof_plane_id": roof_id,
        "roof_geometry_sha256": design["roof_geometry_sha256"],
        "source_ref": {"source_id": roof_id, "source_path": "properties.structure_layout"},
        "members": [{
            "id": row["id"], "axis_mm": row["axis_mm"],
            "width_mm": row["plies"] * PURLIN_CATALOG[row["section"]].flange_mm,
            "depth_mm": PURLIN_CATALOG[row["section"]].depth_mm,
            "material": f"{row['plies']}x{row['section']} light lip channel",
            "evidence_ref": f"{PROPERTY}:{design['checksum']}",
        } for row in design["members"]],
    }


def draft_note_lines(design: dict[str, Any]) -> list[str]:
    """Short readable lines for the drawings."""
    rows: dict[tuple[str, str, int], int] = {}
    for member in design["members"]:
        key = (member["role"], member["section"], member["plies"])
        rows[key] = rows.get(key, 0) + 1
    worst = max(max(check["utilization"].values()) for check in design["checks"])
    basis = design["basis"]
    source = (basis.get("wind") or {}).get("source")
    return [
        f"ROOF FRAMING: {NOTE}",
        *(f"{role.replace('_', ' ').upper()}: {plies}x{section} ({count} NOS)"
          for (role, section, plies), count in sorted(rows.items())),
        f"HIGHEST MEMBER UTILIZATION {worst:.2f} / ASSUMED D {basis['dead_kpa']:.2f} Lr {basis['live_kpa']:.2f} "
        f"W +{basis['wind_down_kpa']:.2f} -{basis['wind_uplift_kpa']:.2f} kPa",
        *([f"WIND: {source}"] if source else []),
        f"FASCIA {design['fascia']['code']} {design['fascia']['board_mm']:g} mm / SOFFIT {design['soffit']['code']} "
        f"{design['soffit']['board_mm']:g} mm",
    ]


def source_columns(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    levels = {floor["id"]: float(floor["level_z_m"]) for floor in snapshot["floors"]}
    for column in snapshot["ancillary_geometry"]["columns"]:
        rows.append({
            "id": str(column["id"]), "x_mm": round(float(column["x_m"]) * 1000, 3),
            "y_mm": round(float(column["y_m"]) * 1000, 3),
            "width_mm": round(float(column["section_width_m"]) * 1000, 3),
            "depth_mm": round(float(column["section_depth_m"]) * 1000, 3),
            "top_mm": round((levels[column["floor_id"]] + float(column["height_m"])) * 1000, 3),
        })
    return sorted(rows, key=lambda row: row["id"])


def _plane_columns(solved: dict[str, Any], columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A roof may bear on columns inside its edge or at the house wall that it meets."""
    cover = Polygon([p[:2] for p in solved["boundary_mm"]]).buffer(100.0, join_style="mitre")
    return [row for row in columns if cover.covers(Point(row["x_mm"], row["y_mm"]))]


def with_draft_design(snapshot: dict[str, Any], roof_ids: Iterable[str], site: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add a draft design to each named roof plane of a new run, or the reason why there is none.

    ``site`` is the record of roof_site_wind. Without it the wind stays at the fixed values of BASIS.
    """
    if KEY in snapshot:
        raise ValueError("The roof draft design is already frozen")
    result = deepcopy(snapshot)
    wanted = sorted(roof_ids)
    columns = source_columns(result)
    roofs = {row["id"]: row for row in result["ancillary_geometry"]["roof_planes"]}
    unresolved = {}
    for identity in wanted:
        roof = roofs[identity]
        props = roof["properties"]
        if (roof.get("design_run_id") is not None or roof.get("source") != "ai" or roof.get("status") != "preliminary"
                or {PROPERTY, "structure_layout", "member_calculations", "frame_analysis"} & props.keys()):
            raise ValueError("A protected or engineered roof keeps its own design")
        solved = props["solved_geometry"]
        chosen = _plane_columns(solved, columns)
        try:
            design = _rebuild(json.dumps([solved, props["edge_trim"], chosen, site], sort_keys=True))
        except DraftRoofError as exc:
            # Keep the open engineering codes on the roof. A missing design is never filled with a guess.
            unresolved[identity] = str(exc)
            continue
        props[PROPERTY] = deepcopy(design)
        props["structure_layout"] = structure_layout(identity, design)
    result[KEY] = {"schema": SCHEMA, "roof_plane_ids": wanted, "unresolved": unresolved,
                   **({"site_wind": deepcopy(site)} if site else {})}
    # Preserve the legacy basis byte-for-byte when no site ratings were supplied.
    from app.services.calculators.roof_draft_drainage import has_receiver_ratings
    from app.services.calculators.roof_drainage_draft import KEY as DRAINAGE_KEY

    rated = {pid: _digest([pid, declaration]) for pid, declaration in result.get(DRAINAGE_KEY, {}).items()
             if has_receiver_ratings(declaration)}
    if rated:
        result[KEY]["rated_drainage_sha256"] = rated
    return result


def without_verified_draft_design(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Replay the draft from the frozen columns and remove it for earlier source checks."""
    roofs = snapshot.get("ancillary_geometry", {}).get("roof_planes") or []
    if KEY not in snapshot:
        if any(PROPERTY in (roof.get("properties") or {}) for roof in roofs):
            raise ValueError("Unbound roof draft design")
        return snapshot
    source = deepcopy(snapshot)
    basis = source.pop(KEY)
    if not isinstance(basis, dict) or basis.get("schema") != SCHEMA:
        raise ValueError("Invalid roof draft design basis")
    ids = basis.get("roof_plane_ids")
    if not isinstance(ids, list) or sorted(r["id"] for r in roofs) != ids:
        raise ValueError("Roof draft inventory differs from the frozen roofs")
    for roof in source["ancillary_geometry"]["roof_planes"]:
        if roof["id"] in basis["roof_plane_ids"]:
            roof["properties"].pop(PROPERTY, None)
            roof["properties"].pop("structure_layout", None)
    from app.services.calculators.roof_draft_drainage import (
        declared_lip, declared_rain, eave_end_declaration, with_receiver_ratings,
    )
    from app.services.calculators.roof_drainage_draft import KEY as DRAINAGE_KEY

    centres = {r["id"]: Polygon([p[:2] for p in r["properties"]["solved_geometry"]["boundary_mm"]]).centroid
               for r in roofs}
    if len(centres) != 2 or set(source.get(DRAINAGE_KEY) or {}) != set(ids):
        raise ValueError("Incomplete draft roof drainage inventory")
    for roof in roofs:
        other, = (c for key, c in centres.items() if key != roof["id"])
        frozen = source[DRAINAGE_KEY][roof["id"]]
        rebuilt = eave_end_declaration(
            roof, (other.x, other.y), source_columns(source), 100, lip_mm=declared_lip(roof, frozen),
            rain=declared_rain(frozen))
        with_receiver_ratings(rebuilt, frozen)
    if with_draft_design(source, basis["roof_plane_ids"], basis.get("site_wind")) != snapshot:
        raise ValueError("The frozen roof draft design differs from its source")
    return source


def _purlin_rows(plane: dict[str, Any], design: dict[str, Any]) -> list[dict[str, Any]]:
    """Project the rebuilt draft checks. A verge and an interior span share physical steel."""
    pid = str(plane["id"])
    solved = plane["properties"]["solved_geometry"]
    basis = design["basis"]
    members = design["members"]
    loads = {k: basis[k] for k in ("dead_kpa", "live_kpa", "wind_down_kpa", "wind_uplift_kpa", "load_source")}
    face_gaps: dict[str, float] = {}
    if design.get("faces"):
        # HIP screens the maximum rafter gap and maximum strip across faces, not a grid bay.
        for face in design["faces"]:
            fid = face["face"]
            axes = [m["axis_mm"] for m in members if m["role"] == "rafter" and m["face"] == fid]
            if len(axes) < 2:
                raise ValueError(f"ROOF_PURLIN_CHECK:{pid}:{fid}: missing rafters")
            cross = 0 if axes[0][0][0] == axes[0][1][0] else 1
            positions = sorted({a[0][cross] for a in axes})
            face_gaps[fid] = round(max(b - a for a, b in zip(positions, positions[1:])), 3)
            if face_gaps[fid] != face["spacing_mm"]:
                raise ValueError(f"ROOF_PURLIN_CHECK:{pid}:{fid}: spacing differs from drawn rafters")
        gap, verge = max(face_gaps.values()), 0.
        gravity = basis["gravity_defaults_kn_m2"]
        loads.update({
            "stabilizing_dead_kpa": basis["dead_kpa"], "dead_kpa": gravity["covering_dead"],
            "permanent_equipment_kpa": gravity["permanent_equipment"], "live_kpa": gravity["ordinary_roof_live"],
            "load_source": "Residential roof profile. Cover on slope, equipment and live on plan.",
        })
        checksum, source_sha = design["sha256"], design["geometry_sha256"]
    else:
        cross = 0 if design["fall_axis"] == "y" else 1
        positions = sorted({m["axis_mm"][0][cross] for m in members
                            if m["role"] in {"rafter", "canopy_rafter", "canopy_side_rafter"}})
        if len(positions) < 2:
            raise ValueError(f"ROOF_PURLIN_CHECK:{pid}: missing rafter supports")
        gap = max(b - a for a, b in zip(positions, positions[1:]))
        limits = [point[cross] for point in solved["boundary_mm"]]
        verge = max(positions[0] - min(limits), max(limits) - positions[-1], 0.)
        checksum, source_sha = design["checksum"], design["roof_geometry_sha256"]
    rows = []
    for check in design["checks"]:
        role = check["role"]
        if role not in {"purlin", "purlin_verge", "canopy_purlin"}:
            continue
        group = "purlin" if role == "purlin_verge" else role
        axes = [m for m in members if m["role"] == group]
        section, plies = check["section"], check["plies"]
        if not axes or any((m["section"], m["plies"]) != (section, plies) for m in axes):
            raise ValueError(f"ROOF_PURLIN_CHECK:{pid}:{role}: member section mismatch")
        lengths = [m["length_mm"] for m in axes]
        start, end = check["support_stations_mm"]
        span = round(end - start, 3)
        overhang = round(max(start, check["length_mm"] - end), 3)
        # The draft records stations in mm to three decimals.
        expected_tail = verge if role == "purlin_verge" else 0.
        if abs(span - gap) > 0.0011 or abs(overhang - expected_tail) > 0.0011:
            raise ValueError(f"ROOF_PURLIN_CHECK:{pid}:{role}: support geometry mismatch")
        governing = max(check["utilization"], key=check["utilization"].__getitem__)
        blown = dict(zip(("wind_down_kpa", "wind_uplift_kpa"), check.get("wind_kpa", ()), strict=False))
        if blown:
            blown["load_source"] = f"{loads['load_source']} Wind: {basis['wind']['source']}, corner zone of a small area."
        rows.append({
            "roof_plane_id": pid, "role": role, "plane_label": plane.get("plane_label"),
            "roof_family": solved["roof_family"], "slope_deg": solved["inputs"]["slope_deg"],
            "member_ids": sorted(m["id"] for m in axes), "member_count": len(axes),
            "member_axis_length_range_mm": [min(lengths), max(lengths)],
            "section_name": section, "plies": plies,
            "material": {"steel": basis["steel"], "fy_mpa": basis["fy_mpa"],
                         "fu_mpa": basis["fu_mpa"], "e_mpa": STEEL_E_MPA},
            "loads": {**loads, **blown},
            **({"face_spans_mm": face_gaps} if face_gaps else {}),
            "checked_length_mm": check["length_mm"], "support_stations_mm": check["support_stations_mm"],
            "support_span_mm": span, "cantilever_mm": overhang,
            "brace_spacing_mm": check["brace_spacing_mm"], "tributary_width_mm": check["tributary_width_mm"],
            "governing_case": governing, "governing_utilization": check["utilization"][governing],
            "utilizations": check["utilization"], "support_reactions_kn": check["support_reactions_kn"],
            "deflection": {"delta_mm": check["deflection_mm"], "limit_mm": check["deflection_limit_mm"],
                           "limit_ratio": f"L/{basis['deflection_ratio']:g}"},
            "passes": check["passes"],
            "steel_takeoff": {
                "purlin_group_steel_kg": round(math.fsum(lengths) * plies * PURLIN_CATALOG[section].weight_kg_m / 1000, 3),
                "plane_total_steel_kg": design["steel_kg"],
            },
            "source": {"design_checksum": checksum, "roof_geometry_sha256": source_sha},
        })
    if not rows:
        raise ValueError(f"ROOF_PURLIN_CHECK:{pid}: no purlin checks in draft")
    return rows


def build_roof_purlin_check(civil: dict[str, Any], geometry: dict[str, Any]) -> dict[str, Any]:
    """Use the same roof members as A7. Column bays are reference dimensions only."""
    grid: dict[str, Any] = {"role": "informational_framing_grid_only"}
    for axis in ("x", "y"):
        stations = civil["framing"][f"{axis}_axes_m"]
        spans = [round(b - a, 4) for a, b in zip(stations, stations[1:])]
        grid[f"{axis}_bay_spans_m"] = spans
        grid[f"max_{axis}_bay_m"] = max(spans, default=None)
    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    basis = geometry.get(KEY) or {}
    if KEY in geometry and (basis.get("schema") != SCHEMA
                            or basis.get("roof_plane_ids") != sorted(str(p["id"]) for p in planes)):
        raise ValueError("ROOF_PURLIN_CHECK: roof inventory differs from its design basis")
    unresolved = basis.get("unresolved") or {}
    columns = source_columns(geometry) if basis else []
    checks: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    seen: set[str] = set()
    for plane in sorted(planes, key=lambda p: str(p.get("id") or "")):
        pid = str(plane.get("id") or "")
        if not pid or pid in seen:
            raise ValueError("ROOF_PURLIN_CHECK: missing or duplicate roof id")
        seen.add(pid)
        if "roof_frame_sha256" in civil:
            from app.services.calculators import hip_roof_frame

            frame = hip_roof_frame.verify(geometry)
            if (pid != str(frame["roof_id"]) or civil["roof_frame_sha256"] != frame["sha256"]
                    or basis or len(planes) != 1):
                raise ValueError("ROOF_PURLIN_CHECK: inconsistent roof frame source")
            grid["eligible_upper_column_ids"] = hip_roof_frame.upper_column_ids(geometry)
            checks.extend(_purlin_rows(plane, frame))
            continue
        design = read_draft_design(plane)
        solved = (plane.get("properties") or {}).get("solved_geometry") or {}
        if design is None:
            if basis and pid not in unresolved:
                raise ValueError(f"ROOF_PURLIN_CHECK:{pid}: missing frozen design")
            missing.append({"roof_plane_id": pid, "plane_label": plane.get("plane_label"),
                            "roof_family": solved.get("roof_family"),
                            "reason": unresolved.get(pid) or "No verified purlin member design on this plane."})
        else:
            if not basis or pid in unresolved or design["columns"] != _plane_columns(solved, columns):
                raise ValueError(f"ROOF_PURLIN_CHECK:{pid}: unbound design or changed supports")
            checks.extend(_purlin_rows(plane, design))
    selection = civil["profile"]["roof_purlin_defaults"]
    requested = selection["section_name"] if selection.get("source_status") == "user_specified" else None
    conflicts = sorted({row["roof_plane_id"] for row in checks if requested and row["section_name"] != requested})
    notes = [
        "Roof surface pressures are draft assumptions. Site wind, restraint and anchorage require review.",
        "Confirm steel grades, connections and load transfer to supports before construction.",
    ]
    if conflicts:
        notes.append(f"Requested section {requested} differs from the drawn members on {len(conflicts)} roof plane(s).")
    elif requested and not checks:
        notes.append(f"Requested section {requested} has no verified member layout.")
    return {
        "schema": ROOF_PURLIN_CHECK_SCHEMA, "units": dict(PURLIN_CHECK_UNITS),
        "status": "NEEDS_EVIDENCE", "passed": None, "construction_release": False,
        "requested_section": requested, "section_conflict_planes": conflicts,
        "screen_within_limits": all(row["passes"] for row in checks) if checks and not missing and not conflicts else None,
        "checks": checks, "missing_planes": missing, "grid_reference": grid,
        "wind_reference_kn_m2": civil["load_combinations_v2"]["wind_reference_kn_m2"],
        "missing_evidence": notes,
    }


def verify_roof_purlin_check(civil: dict[str, Any], geometry: dict[str, Any]) -> dict[str, Any] | None:
    """Only a known pre-member record can use the legacy presentation."""
    check = civil.get("roof_purlin_check")
    if "roof_purlin_check_version" not in civil:
        legacy_keys = {"section_name", "span_m", "governing_utilization", "deflection", "fy_mpa", "capacities"}
        if "roof_purlin_check" not in civil:
            return None
        if (isinstance(check, dict) and legacy_keys <= check.keys()
                and not {"schema", "checks", "grid_reference", "missing_planes"}.intersection(check)):
            return None
        raise ValueError("ROOF_PURLIN_CHECK: unrecognised legacy record")
    if (civil["roof_purlin_check_version"] != 2 or not isinstance(check, dict)
            or check.get("schema") != ROOF_PURLIN_CHECK_SCHEMA):
        raise ValueError("ROOF_PURLIN_CHECK: missing or unsupported member record")
    try:
        expected = build_roof_purlin_check(civil, geometry)
        if _digest(check) != _digest(expected):
            raise ValueError("record differs from the frozen geometry, grid or wind reference")
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        raise ValueError(f"ROOF_PURLIN_CHECK: {exc}") from exc
    return expected
