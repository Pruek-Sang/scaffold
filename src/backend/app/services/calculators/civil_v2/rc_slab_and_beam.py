"""RC Slab (Suspended 1W/2W + Slab-on-Ground) & RC Beam Design per ACI 318-19 / EIT 1008-38.

Isolated inside ``app.services.calculators.civil_v2``.
All inputs and outputs are strictly SI (m, mm, kN, kNm, MPa).
"""

from __future__ import annotations

import math
from typing import Any

from .rc_detailing import edge_hook_cover_mm, edge_hook_side_mm

# A larger edge column is better than more depth than this. Beside a column that the plan holds back, a beam may use more.
HOOK_EXTRA_DEPTH_M = (0.10, 0.20)
PHI_FLEXURE = 0.90
PHI_SHEAR = 0.75
BETA1_C240 = 0.85


def _positive(value: Any, key: str) -> float:
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid Civil V2 {key}")
    return float(value)


def _count(value: Any, key: str) -> int:
    if not _positive(value, key).is_integer():
        raise ValueError(f"Nonintegral Civil V2 {key}")
    return int(value)


def link_layout(row: dict[str, Any]) -> tuple[list[float], str]:
    """Link centre fractions for an issued beam, counting shared boundaries once."""
    span = _positive(row["clear_span_m"], "span") * 1000
    pitch = _count(row["stirrup_pitch_mm"], "pitch")
    if "stirrup_zones_mm" not in row:
        steps = max(3, math.ceil(span / pitch - 1e-9))
        return [i / steps for i in range(steps + 1)], f"@{pitch}mm"
    zones = row["stirrup_zones_mm"]
    if len(zones) != 3 or zones[0] != zones[2] or not all(
        _count(v, "zone pitch") <= pitch for v in zones
    ):
        raise ValueError("Invalid Civil V2 link zones")
    points = [0.0]
    for a, b, gap in zip((0, .25, .75), (.25, .75, 1), zones, strict=True):
        steps = max(1, math.ceil((b - a) * span / gap - 1e-9))
        points.extend(a + (b - a) * i / steps for i in range(1, steps + 1))
    return points, "/".join(f"@{v}mm" for v in zones)


def bind_reinforcement_details(
    details: Any, beams: list[dict[str, Any]], slabs: list[dict[str, Any]], covers: dict[str, Any],
) -> None:
    """New calculations only. Bind an explicit symmetric schedule to matching sections."""
    from copy import deepcopy

    if not isinstance(details, dict):
        raise ValueError("Invalid reinforcement details")
    remaining = dict(details)
    for row in [*beams, *slabs]:
        code = row["beam_code"] if "beam_code" in row else row["panel_id"]
        if code in remaining:
            if not row.get("passed"):
                raise ValueError(f"Reinforcement for failed member {code}")
            row["detail"] = deepcopy(remaining.pop(code))
            rc_section_data(row, covers)
    if remaining:
        raise ValueError("Unknown reinforcement member")


def _detail(row: dict[str, Any], spans: list[float], dia: int) -> dict[str, Any]:
    """Both end legs / both support bars are symmetric. Never estimate development lengths."""
    if "detail" not in row:
        return {}
    data = row["detail"]
    beam = len(spans) == 1
    fields = {"source_ref", "spans_mm", "dia_mm", "cut_mm"}
    fields |= {"top_extra_per_end", "cutoff"} if beam else {"bend_per_end_mm"}
    if (not isinstance(data, dict) or set(data) != fields
            or not isinstance(data["source_ref"], str) or not data["source_ref"].strip()
            or _count(data["dia_mm"], "detail diameter") != dia):
        raise ValueError("Incomplete reinforcement source")
    for field in ("spans_mm", "cut_mm"):
        if not isinstance(data[field], list) or len(data[field]) != len(spans):
            raise ValueError("Reinforcement axes mismatch")
    for i, length in enumerate(spans):
        if abs(_positive(data["spans_mm"][i], "detail span") - length) > 0.5:
            raise ValueError("Reinforcement span mismatch")
        _count(data["cut_mm"][i], "cut")
    if beam:
        _count(data["top_extra_per_end"], "extra")
        if data["cutoff"] not in ("L/4", "L/3") or data["cut_mm"][0] < spans[0] / int(data["cutoff"][-1]):
            raise ValueError("Invalid extra cut")
    else:
        legs = data["bend_per_end_mm"]
        if not isinstance(legs, list) or len(legs) != 2:
            raise ValueError("Missing slab end bend")
        for i, leg in enumerate(legs):
            if data["cut_mm"][i] <= 2 * _count(leg, "bend"):
                raise ValueError("Invalid slab cut")
    return data


def bar_layer_counts(count: int) -> tuple[int, ...]:
    """Section convention from the outer face inward, two bars per full row."""
    pairs, single = divmod(_count(count, "bar count"), 2)
    return (2,) * pairs + (1,) * single


def bottom_bar_layout(
    height_mm: float, cover_mm: float, link_mm: int, dia_mm: int, count: int,
) -> tuple[float, list[dict[str, Any]]]:
    """Return d from the compression face and the preliminary bottom steel rows."""
    height = _positive(height_mm, "beam height")
    cover = _positive(cover_mm, "cover")
    link = _count(link_mm, "stirrup diameter")
    dia = _count(dia_mm, "main diameter")
    outer = height - cover - link - dia / 2
    pitch = dia + max(25, dia)
    rows = []
    for index, bars in enumerate(bar_layer_counts(count)):
        depth = outer - index * pitch
        if depth < cover + link + dia / 2:
            raise ValueError("Bottom bars outside beam section")
        rows.append({"count": bars, "diameter_mm": dia, "depth_from_top_mm": depth})
    # The selected diameter is common to all rows, so the bar area cancels.
    centroid = math.fsum(layer["count"] * layer["depth_from_top_mm"] for layer in rows) / count
    return centroid, rows


def rc_section_data(row: dict[str, Any], covers: dict[str, Any]) -> dict[str, Any]:
    """Read the issued design. Reference stations are never bar-cut instructions."""
    floor = _count(row["floor_number"], "floor")
    beam = "beam_code" in row
    code = row["beam_code" if beam else "panel_id"]
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Missing Civil V2 member code")
    key = ("grade_beam_formed" if floor == 1 else "beam_column") if beam else "slab"
    cover = _positive(covers[key], "cover")
    base = {"code": code, "floor": floor, "cover": cover, "passed": row.get("passed") is True}
    if not base["passed"]:
        return base
    if beam:
        span = 1000 * _positive(row["clear_span_m"], "span")
        width = 1000 * _positive(row["width_m"], "width")
        height = 1000 * _positive(row["depth_m"], "depth")
        dia = _count(row["main_bar_diameter_mm"], "main")
        link = _count(row["stirrup_diameter_mm"], "link")
        top = _count(row["top_bar_count"], "top")
        bot = _count(row["bottom_bar_count"], "bottom")
        pitch = _count(row["stirrup_pitch_mm"], "pitch")
        detail = _detail(row, [span], dia)
        end_top = top + int(detail.get("top_extra_per_end", 0))
        gap = max(25, dia)
        if (width < 2 * (cover + link + dia) + gap
                or height < 2 * (cover + link) + (math.ceil(end_top / 2) + math.ceil(bot / 2)) * (dia + gap) - gap):
            raise ValueError(f"Bar arrangement outside section {code}")
        # Legacy snapshots have no row evidence. Keep their issued values intact.
        if "bottom_bar_layers" in row:
            depth, layers = bottom_bar_layout(height, cover, link, dia, bot)
            if (row["bottom_bar_layers"] != layers
                    or row.get("effective_depth_mm") != round(depth, 1)):
                raise ValueError(f"Inconsistent bottom bar layout for {code}")
        stations, links = link_layout(row)
        return dict(base, detail=detail, span=span, width=width, height=height, dia=dia, link=link, links=links,
                    stations=stations, zones=row.get("stirrup_zones_mm", [pitch] * 3),
                    top=top, bot=bot, pitch=pitch, quarter=span / 4, third=span / 3)
    action = row["action_type"]
    if action not in {"one_way", "two_way", "slab_on_ground"}:
        raise ValueError("Invalid Civil V2 slab action")
    ground = action == "slab_on_ground"
    dia = _count(row["bar_diameter_mm"], "slab bar")
    thickness = _positive(row["selected_thickness_mm"], "thickness")
    if thickness <= 2 * cover + (2 if ground else 4) * dia:
        raise ValueError("Insufficient slab section")
    x, y = 1000 * _positive(row["lx_m"], "X"), 1000 * _positive(row["ly_m"], "Y")
    detail = _detail(row, [x, y], dia)
    if detail and any(
        leg > thickness - 2 * cover - dia or cut < length - 2 * cover
        for leg, cut, length in zip(detail["bend_per_end_mm"], detail["cut_mm"], (x, y), strict=True)
    ):
        raise ValueError("Slab leg or cut outside section")
    return dict(base, x=x, y=y, detail=detail,
                height=thickness, ground=ground, action=action, dia=dia,
                **({"bay": str(row["design_span"]["bay"])} if row.get("design_span") else {}),
                pitch=_count(row["bar_spacing_mm"], "slab pitch"))


def _rebar_area_mm2(diameter_mm: int) -> float:
    return math.pi * (diameter_mm ** 2) / 4.0


def _rebar_unit_weight_kg_m(diameter_mm: int) -> float:
    return (diameter_mm ** 2) / 162.0


def _min_slab_steel_ratio(fy_mpa: float) -> float:
    # ACI 318-19 Table 24.4.3.2: 0.0018 for deformed bars (fy <= 420 MPa), 0.0020 for plain SR24
    return 0.0018 if fy_mpa >= 390.0 else 0.0020


def design_rc_slab_panel(
    panel: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Design a single slab panel (slab_on_ground ACI 360R or suspended one-way/two-way ACI 318-19)."""
    mat = profile["materials"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    cover_mm = float(profile["covers_mm"]["slab"])

    action_type = str(panel["action_type"])
    lx_m = max(0.5, float(panel["lx_m"]))
    ly_m = max(lx_m, float(panel["ly_m"]))
    h_mm = max(100.0, float(panel["thickness_m"]) * 1000.0)
    area_m2 = max(0.5, lx_m * ly_m)

    # Service & ULS uniform pressures (kN/m² = kPa) using Thai Reg. 2566 1.4D + 1.7L
    qd_kpa = float(panel["dead_kn"]) / area_m2
    ql_kpa = float(panel["live_kn"]) / area_m2
    qu_kpa = 1.4 * qd_kpa + 1.7 * ql_kpa

    if action_type == "slab_on_ground":
        # ACI 360R preliminary residential parking/utility slab-on-ground screen:
        # Min thickness 150 mm for passenger car parking (2.942 kN/m²), temperature/shrinkage mesh
        min_h_mm = 150.0 if ql_kpa >= 2.5 else 100.0
        selected_h_mm = max(h_mm, min_h_mm)
        bar_dia = 9  # RB9 or 6mm welded wire mesh -> use DB10/RB9 standard residential mesh
        as_min_mm2_m = _min_slab_steel_ratio(fy_mpa) * 1000.0 * selected_h_mm
        bar_area = _rebar_area_mm2(bar_dia)
        spacing_mm = min(200, int(25 * math.floor((bar_area * 1000.0 / as_min_mm2_m) / 25.0)))
        spacing_mm = max(100, spacing_mm)
        return {
            "panel_id": panel["panel_id"],
            "room_code": panel["room_code"],
            "floor_number": panel["floor_number"],
            "action_type": "slab_on_ground",
            "standard_ref": "ACI 360R / Thai Reg. 2566 (Slab-on-Ground)",
            "lx_m": lx_m,
            "ly_m": ly_m,
            "min_thickness_mm": min_h_mm,
            "selected_thickness_mm": selected_h_mm,
            "qd_kpa": round(qd_kpa, 3),
            "ql_kpa": round(ql_kpa, 3),
            "qu_kpa": round(qu_kpa, 3),
            "mu_pos_knm_m": 0.0,
            "mu_neg_knm_m": 0.0,
            "as_req_mm2_m": round(as_min_mm2_m, 1),
            "as_min_mm2_m": round(as_min_mm2_m, 1),
            "rebar_callout": f"RB{bar_dia}@{spacing_mm}mm B.W. (mid-depth mesh)",
            "bar_diameter_mm": bar_dia,
            "bar_spacing_mm": spacing_mm,
            "passed": selected_h_mm >= min_h_mm,
            "note": "Transfers gravity load directly to compacted subgrade; excluded from column footings.",
        }

    # Suspended One-Way or Two-Way RC Slab per ACI 318-19
    if action_type == "one_way":
        # ACI 318-19 Table 7.3.1.1 (one end continuous conservative: L/24)
        min_h_mm = max(100.0, round(lx_m * 1000.0 / 24.0, 1))
        mu_pos = qu_kpa * (lx_m ** 2) / 11.0  # ACI 318 coefficient continuous/one-end
        mu_neg = qu_kpa * (lx_m ** 2) / 10.0
    else:
        # Two-way slab (ACI 318-19 §8.3 / EIT Method 3 conservative edge-supported)
        perimeter_mm = 2.0 * (lx_m + ly_m) * 1000.0
        min_h_mm = max(100.0, round(perimeter_mm / 180.0, 1))
        ratio = lx_m / ly_m
        # Conservative moment coefficient bounded to [0.036, 0.065]
        alpha_pos = 0.036 + 0.025 * (1.0 - ratio)
        alpha_neg = 0.048 + 0.030 * (1.0 - ratio)
        mu_pos = alpha_pos * qu_kpa * (lx_m ** 2)
        mu_neg = alpha_neg * qu_kpa * (lx_m ** 2)

    selected_h_mm = max(h_mm, 10.0 * math.ceil(min_h_mm / 10.0))
    bar_dia = 12  # DB12 SD40
    d_mm = selected_h_mm - cover_mm - bar_dia / 2.0
    as_min_mm2_m = _min_slab_steel_ratio(fy_mpa) * 1000.0 * selected_h_mm

    mu_gov = max(mu_pos, mu_neg)
    rn = (mu_gov * 1e6) / (PHI_FLEXURE * 1000.0 * (d_mm ** 2))
    disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
    rho_req = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
    as_req_mm2_m = max(rho_req * 1000.0 * d_mm, as_min_mm2_m)

    bar_area = _rebar_area_mm2(bar_dia)
    max_spacing = min(300, int(3 * selected_h_mm))
    raw_spacing = bar_area * 1000.0 / as_req_mm2_m
    spacing_mm = max(100, min(max_spacing, int(25 * math.floor(raw_spacing / 25.0))))
    as_prov_mm2_m = bar_area * 1000.0 / spacing_mm

    a_mm = (as_prov_mm2_m * fy_mpa) / (0.85 * fc_mpa * 1000.0)
    phi_mn_knm_m = PHI_FLEXURE * as_prov_mm2_m * fy_mpa * (d_mm - a_mm / 2.0) / 1e6

    return {
        "panel_id": panel["panel_id"],
        "room_code": panel["room_code"],
        "floor_number": panel["floor_number"],
        "action_type": action_type,
        "standard_ref": "ACI 318-19 / EIT 1008-38 (Suspended RC Slab)",
        "lx_m": lx_m,
        "ly_m": ly_m,
        "min_thickness_mm": min_h_mm,
        "selected_thickness_mm": selected_h_mm,
        "effective_depth_mm": round(d_mm, 1),
        "qd_kpa": round(qd_kpa, 3),
        "ql_kpa": round(ql_kpa, 3),
        "qu_kpa": round(qu_kpa, 3),
        "mu_pos_knm_m": round(mu_pos, 3),
        "mu_neg_knm_m": round(mu_neg, 3),
        "phi_mn_knm_m": round(phi_mn_knm_m, 3),
        "utilization": round(mu_gov / phi_mn_knm_m, 3) if phi_mn_knm_m > 0 else 9.999,
        "as_req_mm2_m": round(as_req_mm2_m, 1),
        "as_min_mm2_m": round(as_min_mm2_m, 1),
        "as_prov_mm2_m": round(as_prov_mm2_m, 1),
        "rebar_callout": f"DB{bar_dia}@{spacing_mm}mm (top/bot)",
        "bar_diameter_mm": bar_dia,
        "bar_spacing_mm": spacing_mm,
        "passed": phi_mn_knm_m >= mu_gov and selected_h_mm >= min_h_mm,
    }


def _point_effects(span_m: float, loads: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Peak moment, peak end reaction and peak deflection x EI of point loads on a simple span."""
    moment = curve = 0.0
    for k in range(1, 40):
        x = span_m * k / 40
        m = d = 0.0
        for a, p in loads:
            b = span_m - a
            m += p * (b * x if x <= a else a * (span_m - x)) / span_m
            u, v = (x, b) if x <= a else (span_m - x, a)
            d += p * v * u * (span_m ** 2 - v ** 2 - u ** 2) / (6 * span_m)
        moment, curve = max(moment, m), max(curve, d)
    ends = [sum(p * (span_m - a) for a, p in loads) / span_m, sum(p * a for a, p in loads) / span_m]
    peak = max((sum(p * (min(x, a) * (span_m - max(x, a))) for a, p in loads) / span_m for x, _ in loads), default=0.0)
    return max(moment, peak), max(ends), curve


def design_rc_beam(beam: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Design a rectangular RC floor beam or grade beam per ACI 318-19 / Thai Reg. 2566.

    ``hook_room`` is the side of the narrowest edge column that holds a hook of this beam, and whether that column
    cannot grow. Bars whose hooks fit there are used while the beam stays near the depth of the free design. A beam
    over a room keeps the depth that its headroom already had, so the column grows instead.
    """
    free = _design_rc_beam(beam, profile)
    if not beam.get("hook_room") or not free["passed"]:
        return free
    side_mm, stuck = beam["hook_room"]
    held = _design_rc_beam(beam, profile, float(side_mm))
    deepest = (beam.get("headroom") or {}).get("hook_depth_max_m", free["depth_m"] + HOOK_EXTRA_DEPTH_M[stuck])
    return held if held["passed"] and held["depth_m"] <= deepest + 1e-9 else free


def beam_hook_side_mm(design: dict[str, Any], profile: dict[str, Any]) -> int:
    """Least side of an edge column for the hooks of the chosen bars."""
    dia = int(design["main_bar_diameter_mm"])
    return edge_hook_side_mm(dia, max(design["top_bar_count"], design["bottom_bar_count"]), profile["materials"],
                             edge_hook_cover_mm(dia, profile["covers_mm"], int(design["floor_number"]) == 1))


def _design_rc_beam(
    beam: dict[str, Any],
    profile: dict[str, Any],
    hook_room_mm: float | None = None,
) -> dict[str, Any]:
    mat = profile["materials"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    fy_tie_mpa = float(mat["fy_tie_mpa"])
    ec_mpa = 4700.0 * math.sqrt(fc_mpa)
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])

    fl_num = int(beam["floor_number"])
    cover_mm = float(profile["covers_mm"]["grade_beam_formed"] if fl_num == 1 else profile["covers_mm"]["beam_column"])
    link_dia = 9  # RB9 SR24 standard Thai residential stirrup

    span_m = max(0.5, float(beam["clear_length_m"]))
    width_m = float(beam["width_m"])
    width_mm = width_m * 1000.0

    # Non-self-weight line loads (kN/m) so self-weight updates cleanly if depth changes
    w_slab_wall_d = (float(beam["tributary_slab_dead_kn"]) + float(beam["wall_dead_kn"])) / span_m
    w_live = float(beam["tributary_slab_live_kn"]) / span_m

    # Reactions of the beams and posts that rest on this one, at their distance from the start support.
    offset = (float(beam.get("center_length_m", span_m)) - span_m) / 2
    points = [(min(span_m, max(0.0, float(p["at_m"]) - offset)), float(p["dead_kn"]), float(p["live_kn"]))
              for p in beam.get("point_loads") or ()]
    factored = _point_effects(span_m, [(a, 1.4 * d + 1.7 * v) for a, d, v in points]) if points else (0.0, 0.0, 0.0)
    service = _point_effects(span_m, [(a, d + v) for a, d, v in points]) if points else (0.0, 0.0, 0.0)

    # Largest factored end moment, middle moment and end shear of the lateral analysis, either sign. A joint or a
    # storey that needs a stiffer frame also asks for a least depth.
    sway = beam.get("lateral_demand") or {}
    min_h_mm = max(350, int(50 * math.ceil((span_m * 1000.0 / 14.0) / 50.0)), int(sway.get("min_depth_mm", 0)))
    # A beam over a door or window stops at the head of the opening. Without a section in that room it fails.
    max_h_mm = int(sway.get("max_depth_mm", 1200))
    chosen: dict[str, Any] | None = None

    def end_strength(h_mm: int, bar_dia: int, count: int) -> float:
        """Bars that yield in tension at a column face, without credit for the opposite bars."""
        if h_mm < 2 * (cover_mm + link_dia) + len(bar_layer_counts(count)) * (bar_dia + max(25, bar_dia)):
            return 0.0
        d_mm, _ = bottom_bar_layout(h_mm, cover_mm, link_dia, bar_dia, count)
        steel = count * _rebar_area_mm2(bar_dia)
        a_mm = steel * fy_mpa / (0.85 * fc_mpa * width_mm)
        if 0.003 * (d_mm * BETA1_C240 / a_mm - 1.0) < 0.004:
            return 0.0
        return PHI_FLEXURE * steel * fy_mpa * (d_mm - a_mm / 2.0) / 1e6

    for h_mm in range(min(min_h_mm, max_h_mm), max_h_mm + 1, 50):
        h_m = h_mm / 1000.0
        w_self = width_m * h_m * concrete_gamma
        w_d = w_slab_wall_d + w_self
        w_service = w_d + w_live
        # Thai Reg. 2566 Clause 7(1): 1.4D + 1.7L
        w_u = 1.4 * w_d + 1.7 * w_live

        # Simply supported conservative envelope for preliminary residential beam
        mu_knm = w_u * (span_m ** 2) / 8.0
        vu_kn = w_u * span_m / 2.0
        # Peaks of the two load sets are added, which is safe when they lie at different stations.
        mu_knm += factored[0]
        vu_kn += factored[1]

        # Immediate gravity deflection using cracked Ie = 0.35 Ig (ACI 318-19 Table 6.6.3.1.1)
        ig_m4 = width_m * (h_m ** 3) / 12.0
        ie_m4 = 0.35 * ig_m4
        e_kpa = ec_mpa * 1000.0
        defl_mm = (5.0 * w_service * (span_m ** 4) / (384.0 * e_kpa * ie_m4)) * 1000.0
        defl_mm += service[2] / (e_kpa * ie_m4) * 1000.0
        defl_limit_mm = (span_m * 1000.0) / 360.0
        if defl_mm > defl_limit_mm:
            continue

        for bar_dia in (12, 16, 20, 25):
            clear_bar = max(25.0, float(bar_dia))
            if width_mm - 2.0 * (cover_mm + link_dia) < 2.0 * bar_dia + clear_bar:
                continue
            for n_bars in (2, 3, 4, 6):
                if hook_room_mm is not None and edge_hook_side_mm(
                        bar_dia, n_bars, mat, edge_hook_cover_mm(bar_dia, profile["covers_mm"], fl_num == 1)) > hook_room_mm:
                    continue
                top_bars = max(2, n_bars // 2)
                if sway:
                    enough = [c for c in (2, 3, 4, 6) if top_bars <= c <= n_bars and end_strength(h_mm, bar_dia, c) >= sway["end_knm"]]
                    if not enough:
                        continue
                    top_bars = enough[0]
                row_count = len(bar_layer_counts(n_bars)) + len(bar_layer_counts(top_bars))
                if h_mm < 2 * (cover_mm + link_dia) + row_count * (bar_dia + clear_bar) - clear_bar:
                    continue
                d_mm, layers = bottom_bar_layout(h_mm, cover_mm, link_dia, bar_dia, n_bars)
                if d_mm <= 0.65 * h_mm:
                    continue
                as_prov = n_bars * _rebar_area_mm2(bar_dia)
                as_min = max(0.25 * math.sqrt(fc_mpa), 1.4) * width_mm * d_mm / fy_mpa
                if as_prov < as_min and hook_room_mm is None:
                    continue
                a_mm = as_prov * fy_mpa / (0.85 * fc_mpa * width_mm)
                c_mm = a_mm / BETA1_C240
                if c_mm <= 0 or 0.003 * (d_mm / c_mm - 1.0) < 0.004:
                    continue
                phi_mn = PHI_FLEXURE * as_prov * fy_mpa * (d_mm - a_mm / 2.0) / 1e6
                if phi_mn < mu_knm:
                    continue
                # 0.75(1.4D + 1.7L) with a straight line from +M to -M on top of it.
                gravity, swing = 0.75 * mu_knm, float(sway.get("end_knm", 0.0))
                peak = swing if swing >= 2 * gravity else gravity + swing ** 2 / (4 * gravity)
                peak += float(sway.get("mid_knm", 0.0))
                if sway and phi_mn < peak:
                    continue
                # ACI 318-19 9.6.1.3: a third more than the analysis needs replaces the minimum steel. Two thin bars
                # that hook inside a slender edge column often carry a lightly loaded beam this way.
                if as_prov < as_min and phi_mn < 4 / 3 * max(mu_knm, peak if sway else 0.0):
                    continue
                vu_sway = 0.75 * vu_kn + float(sway.get("shear_kn", 0.0))
                # มยผ. 1301/1302-61 clause 5.2.7.3.2, closest links over twice the depth from each support.
                close_mm = 10 * math.floor(min(d_mm / 4, 8 * bar_dia, 24 * link_dia, 300) / 10) if sway.get("seismic") else 200

                # Shear check: ACI 318-19 §22.5 (phi * (Vc + Vs))
                vc_kn = 0.17 * math.sqrt(fc_mpa) * width_mm * d_mm / 1000.0
                av_mm2 = 2.0 * _rebar_area_mm2(link_dia)
                for pitch_mm in (200, 175, 150, 125, 100, 75):
                    if pitch_mm > min(200.0, d_mm / 2.0):
                        continue
                    vs_kn = av_mm2 * fy_tie_mpa * d_mm / pitch_mm / 1000.0
                    vs_max_kn = 0.66 * math.sqrt(fc_mpa) * width_mm * d_mm / 1000.0
                    phi_vn = PHI_SHEAR * (vc_kn + min(vs_kn, vs_max_kn))
                    if phi_vn >= max(vu_kn, vu_sway if sway else 0.0) and vs_kn <= vs_max_kn:
                        # W3-03 draft detailing limits. Keep the original governing
                        # shear result and never relax its pitch or exceed Vs,max.
                        end, mid = min(100, pitch_mm), min(150, pitch_mm)
                        if vs_kn * pitch_mm / end > vs_max_kn:
                            end = mid = pitch_mm
                        if close_mm < end:
                            end = close_mm
                            # The end zone is a quarter of the span. A short span keeps the close links throughout.
                            mid = mid if span_m * 1000 / 4 >= 2 * h_mm else close_mm
                        chosen = {
                            "beam_id": beam["id"],
                            "beam_code": beam["beam_code"],
                            "floor_number": fl_num,
                            "clear_span_m": round(span_m, 4),
                            "width_m": width_m,
                            "depth_m": h_m,
                            "effective_depth_mm": round(d_mm, 1),
                            "service_dead_kn_m": round(w_d, 3),
                            "service_live_kn_m": round(w_live, 3),
                            "factored_wu_kn_m": round(w_u, 3),
                            **({"point_loads": [{"from": p["from"], "at_m": round(p["at_m"], 3),
                                                 "dead_kn": round(p["dead_kn"], 3), "live_kn": round(p["live_kn"], 3)}
                                                for p in beam["point_loads"]]} if points else {}),
                            "mu_knm": round(mu_knm, 3),
                            "phi_mn_knm": round(phi_mn, 3),
                            "flexure_utilization": round(mu_knm / phi_mn, 3),
                            "vu_kn": round(vu_kn, 3),
                            "phi_vn_kn": round(phi_vn, 3),
                            "shear_utilization": round(vu_kn / phi_vn, 3),
                            "deflection_mm": round(defl_mm, 2),
                            "deflection_limit_mm": round(defl_limit_mm, 2),
                            **({"lateral": {
                                **sway, "phi_mn_top_knm": round(end_strength(h_mm, bar_dia, top_bars), 3),
                                "span_knm": round(peak, 3), "vu_kn": round(vu_sway, 3),
                                "utilization": round(max(sway["end_knm"] / end_strength(h_mm, bar_dia, top_bars), peak / phi_mn,
                                                         vu_sway / phi_vn), 3)}} if sway else {}),
                            "bottom_bar_count": n_bars,
                            "bottom_bar_layers": layers,
                            "top_bar_count": top_bars,
                            "main_bar_diameter_mm": bar_dia,
                            "stirrup_diameter_mm": link_dia,
                            "stirrup_pitch_mm": pitch_mm,
                            "stirrup_zones_mm": [end, mid, end],
                            "rebar_callout": f"Top {top_bars}-DB{bar_dia} / Bot {n_bars}-DB{bar_dia} / RB{link_dia}@{end}/{mid}/{end}",
                            "passed": True,
                        }
                        break
                if chosen is not None:
                    break
            if chosen is not None:
                break
        if chosen is not None:
            break

    if chosen is None:
        return {
            "beam_id": beam["id"],
            "beam_code": beam["beam_code"],
            "floor_number": fl_num,
            "clear_span_m": round(span_m, 4),
            "width_m": width_m,
            "depth_m": min(float(beam["depth_m"]), max_h_mm / 1000),
            "passed": False,
            "status": "NEEDS_ENGINEER_REVIEW",
            "note": f"No feasible section within {max_h_mm} mm depth for current width/span.",
        }
    return chosen
