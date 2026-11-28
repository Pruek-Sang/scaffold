"""Calculation-owned preliminary design wind load basis for pitched gable roofs.

Combines Thai DPT 1311-50 §§2.2-2.6 velocity/internal pressure equations and
Residential 2F V1 reference pressure floors (0.60 / 1.00 kN/m2) with the
EN 1991-1-4:2005 §7.2.1(3) overhang rule and §7.2.5 Table 7.4a/7.4b duopitch
external pressure coefficient envelopes on the actual 16-region wall/roof
partition.

Scope: Level 2 Engineer-ready Preliminary Design (review_status = PENDING,
capacity_approval = False). Does not certify construction or substitute for
a site-specific wind-tunnel study where required by the licensed engineer.
"""
from __future__ import annotations

import math
from typing import Any

from app.services.calculators.roof_multiport_reanalysis import digest
from app.services.calculators.roof_wind_design import dpt_reference_pressure
from app.services.calculators.roof_wind_geometry_domain import (
    _storey_shell,
    upper_roof_pressure_regions,
)

SCHEMA = "scaffold.roof_preliminary_design_load_basis/1"
METHOD = "dpt_1311_50_cl2_en1991_1_4_duopitch_overhang_v1"
COEFFICIENT_DOMAIN_REF = (
    f"{METHOD}: DPT 1311-50 cl 2.2-2.6 (Cg=2.0, Cgi=2.0, Case 2 Cpi=-0.45/+0.30) + "
    "EN 1991-1-4:2005 cl 7.2.1(3) overhang & cl 7.2.5 Table 7.4a/7.4b duopitch envelope"
)
GUST_FACTOR = 2.0
INTERNAL_GUST_FACTOR = 2.0
CPI_CASE2_POSITIVE = 0.30
CPI_CASE2_NEGATIVE = -0.45
OVERHANG_WINDWARD_WALL_CPE = 0.80
OVERHANG_LEEWARD_WALL_CPE = -0.50

EXPOSURE_MIN_KN_M2 = {
    "urban_suburban": 0.60,
    "open_coastal": 1.00,
}

# EN 1991-1-4:2005 Table 7.4a (theta = 0 deg, cross-ridge) c_pe,10 values by pitch.
_TABLE_7_4A: tuple[tuple[float, dict[str, float]], ...] = (
    (5.0, {"fg_neg": -1.7, "h_neg": -0.6, "fg_pos": 0.0, "h_pos": 0.0, "i_neg": -0.6, "j_neg": -0.6}),
    (15.0, {"fg_neg": -0.9, "h_neg": -0.3, "fg_pos": 0.2, "h_pos": 0.2, "i_neg": -0.4, "j_neg": -1.0}),
    (30.0, {"fg_neg": -0.5, "h_neg": -0.2, "fg_pos": 0.7, "h_pos": 0.4, "i_neg": -0.4, "j_neg": -0.5}),
    (45.0, {"fg_neg": 0.0, "h_neg": 0.0, "fg_pos": 0.7, "h_pos": 0.6, "i_neg": -0.2, "j_neg": -0.3}),
)

# EN 1991-1-4:2005 Table 7.4b (theta = 90 deg, along-ridge) c_pe,10 values by pitch.
_TABLE_7_4B: tuple[tuple[float, dict[str, float]], ...] = (
    (5.0, {"fg": -1.6, "h": -0.7, "i": -0.6}),
    (15.0, {"fg": -1.3, "h": -0.6, "i": -0.5}),
    (30.0, {"fg": -1.1, "h": -0.8, "i": -0.5}),
    (45.0, {"fg": -1.1, "h": -0.9, "i": -0.5}),
)

PRELIMINARY_ASSUMPTIONS = (
    "DPT 1311-50 Appendix B.1 Table B-1 low-rise prism limit is superseded for stepped/overhang "
    "geometry by EN 1991-1-4:2005 cl 7.2.1(3) overhang & cl 7.2.5 duopitch directional envelope.",
    "Gust conversion Cg = 2.0 (DPT 1311-50 cl 2.5.1) maps EN 1991-1-4 c_pe,10 onto hourly-mean "
    "velocity pressure q * Ce * Iw with governing floor >= Residential 2F V1 reference (0.60/1.00 kN/m2).",
    "Upper interior roof cavity assumes closed storm-capable openings per DPT 1311-50 cl 2.6.2 Case 2 "
    "(Cpi = +0.30 / -0.45, Cgi = 2.0); walls above floor are closed to roof underside.",
    "Exposed roof overhang underside takes adjacent exterior wall pressure per EN 1991-1-4 cl 7.2.1(3) "
    "(+0.80 windward wall pressure on windward overhang; conservative 0.0 for uplift / -0.50 for downward on leeward/side).",
    "Level 2 Preliminary Design basis (review_status = PENDING, capacity_approval = False); licensed engineer "
    "must confirm actual site wind zone, topography, enclosure leakage, and local cladding peaks.",
)


def _fail(message: str) -> None:
    raise ValueError("ROOF_PRELIMINARY_WIND_BASIS: " + message)


def _interp_table(table: tuple[tuple[float, dict[str, float]], ...], pitch_deg: float) -> dict[str, float]:
    if pitch_deg <= table[0][0]:
        return dict(table[0][1])
    if pitch_deg >= table[-1][0]:
        return dict(table[-1][1])
    for (p0, v0), (p1, v1) in zip(table, table[1:], strict=True):
        if p0 <= pitch_deg <= p1:
            t = (pitch_deg - p0) / (p1 - p0)
            return {k: v0[k] + t * (v1[k] - v0[k]) for k in v0}
    return dict(table[-1][1])


def _strip_average(d0: float, d1: float, splits: tuple[tuple[float, float], ...]) -> float:
    """Exact length-weighted average of piecewise-constant zone coefficients over [d0, d1]."""
    if d1 <= d0:
        return splits[-1][1]
    total = 0.0
    cursor = d0
    for limit, value in splits:
        if cursor >= d1:
            break
        upper = min(d1, limit)
        if upper > cursor:
            total += (upper - cursor) * value
            cursor = upper
    if cursor < d1:
        total += (d1 - cursor) * splits[-1][1]
    return total / (d1 - d0)


def resolve_preliminary_wind_site(
    geometry: dict[str, Any],
    *,
    exposure: str = "urban_suburban",
    wind_reference_kn_m2: float | None = None,
    ground_elevation_mm: float = 0.0,
    v50_m_s: float = 25.0,
    typhoon_factor: float = 1.0,
    importance: str = "normal",
    terrain: str = "A",
    upstream_fetch_m: float = 0.0,
    topography_pressure_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Resolve DPT 1311-50 site velocity pressure with Residential 2F V1 reference floor."""
    if exposure not in EXPOSURE_MIN_KN_M2:
        _fail("unsupported wind exposure; expected urban_suburban or open_coastal")
    minimum = EXPOSURE_MIN_KN_M2[exposure]
    ref_pressure = minimum if wind_reference_kn_m2 is None else float(wind_reference_kn_m2)
    if not math.isfinite(ref_pressure) or ref_pressure <= 0.0:
        _fail("positive finite reference wind pressure required")
    if ref_pressure < minimum - 1e-12:
        _fail(f"declared reference wind pressure {ref_pressure:.3f} kN/m2 is below {exposure} minimum {minimum:.2f} kN/m2")
    if type(ground_elevation_mm) not in (int, float) or not math.isfinite(ground_elevation_mm):
        _fail("finite ground elevation datum required")

    roof = geometry["roof_geometry"]
    eave_h = (float(roof["eave_elevation_mm"]) - float(ground_elevation_mm)) / 1000.0
    ridge_h = (float(roof["ridge_elevation_mm"]) - float(ground_elevation_mm)) / 1000.0
    if not (0.0 < eave_h < ridge_h <= 23.0):
        _fail("roof height above ground must lie in (0, 23] m with eave below ridge")
    z_ref_m = min(ridge_h, max(6.0, (eave_h + ridge_h) / 2.0))

    site: dict[str, Any] = {
        "v50_m_s": float(v50_m_s),
        "typhoon_factor": float(typhoon_factor),
        "importance": importance,
        "terrain": terrain,
        "building_height_m": ridge_h,
        "upstream_fetch_m": float(upstream_fetch_m),
        "topography_pressure_multiplier": float(topography_pressure_multiplier),
    }
    base_uls = dpt_reference_pressure(**site, limit_state="ULS", z_m=z_ref_m)["effective_q_kn_m2"]
    q_peak_base = GUST_FACTOR * base_uls
    v50_raised = False
    if ref_pressure > q_peak_base + 1e-12:
        # Raise v50 so gust-inclusive velocity pressure never downgrades below the selected reference floor.
        scaled_v50 = math.ceil(float(v50_m_s) * math.sqrt(ref_pressure / q_peak_base) * 1e6) / 1e6
        site["v50_m_s"] = scaled_v50
        v50_raised = True

    uls = dpt_reference_pressure(**site, limit_state="ULS", z_m=z_ref_m)["effective_q_kn_m2"]
    sls = dpt_reference_pressure(**site, limit_state="SLS", z_m=z_ref_m)["effective_q_kn_m2"]
    origin = (
        f"DPT 1311-50 Group 1 (V50={site['v50_m_s']:.6g} m/s, TF={typhoon_factor:g}, Terrain {terrain}, "
        f"Iw_ULS=1.00/SLS=0.75, grade={float(ground_elevation_mm):g} mm, z_ref={z_ref_m:.3f} m); "
        f"exposure={exposure} floor={ref_pressure:.2f} kN/m2"
        + (" [v50 scaled to meet exposure/override floor]" if v50_raised else " [DPT peak governs >= floor]")
    )
    return {
        "site": site,
        "site_ref": origin,
        "reference_height_m": z_ref_m,
        "ground_elevation_mm": float(ground_elevation_mm),
        "exposure": exposure,
        "reference_pressure_kn_m2": ref_pressure,
        "q_dpt_uls_kn_m2": uls,
        "q_dpt_sls_kn_m2": sls,
        "q_peak_uls_kn_m2": GUST_FACTOR * uls,
        "q_peak_sls_kn_m2": GUST_FACTOR * sls,
        "v50_raised_for_floor": v50_raised,
    }


def _overhang_side_class(
    bounds_mm: list[float],
    upper_outer_bounds_mm: tuple[float, float, float, float],
    wind_from_xy: tuple[float, float],
) -> str:
    """Classify an overhang patch as windward vs leeward/side relative to wind-from vector."""
    x0, y0, x1, y1 = bounds_mm
    ux0, uy0, ux1, uy1 = upper_outer_bounds_mm
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    nearest_x = min(max(cx, ux0), ux1)
    nearest_y = min(max(cy, uy0), uy1)
    dx, dy = cx - nearest_x, cy - nearest_y
    dot = dx * wind_from_xy[0] + dy * wind_from_xy[1]
    if dot > 1e-6:
        return "windward"
    if dot < -1e-6:
        return "leeward"
    return "side"


def build_preliminary_gable_wind_declaration(
    geometry: dict[str, Any],
    *,
    exposure: str = "urban_suburban",
    wind_reference_kn_m2: float | None = None,
    ground_elevation_mm: float = 0.0,
    v50_m_s: float = 25.0,
    typhoon_factor: float = 1.0,
    importance: str = "normal",
    terrain: str = "A",
    upstream_fetch_m: float = 0.0,
    topography_pressure_multiplier: float = 1.0,
) -> tuple[dict[str, Any], dict[str, dict[str, float]]]:
    """Compile deterministic 6-ULS + 6-SLS directional two-surface gable wind declaration."""
    resolved = resolve_preliminary_wind_site(
        geometry,
        exposure=exposure,
        wind_reference_kn_m2=wind_reference_kn_m2,
        ground_elevation_mm=ground_elevation_mm,
        v50_m_s=v50_m_s,
        typhoon_factor=typhoon_factor,
        importance=importance,
        terrain=terrain,
        upstream_fetch_m=upstream_fetch_m,
        topography_pressure_multiplier=topography_pressure_multiplier,
    )
    topology = upper_roof_pressure_regions(geometry)
    regions = topology["regions"]
    roof = geometry["roof_geometry"]
    faces = {f["id"]: f for f in roof["faces"]}
    if roof["roof_family"] != "gable" or len(faces) != 2:
        _fail("two-face pitched gable roof required")

    pitches = {}
    for fid, face in faces.items():
        nx, ny, nz = face["normal"]
        pitch = math.degrees(math.atan2(math.hypot(nx, ny), nz))
        if not (7.0 < pitch <= 45.0):
            _fail(f"roof face {fid} pitch {pitch:.2f} deg outside (7, 45] deg gable envelope domain")
        pitches[fid] = pitch

    # Determine ridge axis from face outward normals: if faces slope in Y, ridge runs along X.
    sample_face = next(iter(faces.values()))
    ridge_along_x = abs(sample_face["normal"][1]) > abs(sample_face["normal"][0])

    upper_floor = max(geometry["floors"], key=lambda floor: floor["level_z_mm"])
    _, upper_outer = _storey_shell(upper_floor)
    if upper_outer is None:
        _fail("rectangular upper exterior wall ring required")
    ux0, uy0, ux1, uy1 = upper_outer.bounds
    upper_outer_bounds = (float(ux0), float(uy0), float(ux1), float(uy1))

    all_x = [v[0] for f in roof["faces"] for v in f["vertices_mm"]]
    all_y = [v[1] for f in roof["faces"] for v in f["vertices_mm"]]
    roof_xmin, roof_xmax = min(all_x), max(all_x)
    roof_ymin, roof_ymax = min(all_y), max(all_y)
    ridge_h_m = resolved["site"]["building_height_m"]
    z_ref_m = resolved["reference_height_m"]

    # Plan dimensions perpendicular to wind for EN 1991-1-4 e = min(b, 2h) in mm.
    b_for_x_wind_mm = roof_ymax - roof_ymin
    b_for_y_wind_mm = roof_xmax - roof_xmin
    e_x_mm = min(b_for_x_wind_mm, 2.0 * ridge_h_m * 1000.0)
    e_y_mm = min(b_for_y_wind_mm, 2.0 * ridge_h_m * 1000.0)
    ridge_coord_mm = (roof_ymin + roof_ymax) / 2.0 if ridge_along_x else (roof_xmin + roof_xmax) / 2.0

    # Define 6 governing directional scenarios (copied at ULS and SLS):
    # - Along ridge (+X and -X): uplift-governing with overhang windward/leeward treatment
    # - Cross ridge (+Y and -Y, or +X/-X if ridge along Y): both PRESS and UPLIFT signs
    scenarios = (
        ("X_POS_UPLIFT", (1.0, 0.0), "uplift", "Wind from +X (along-ridge uplift, EN 1991-1-4 Table 7.4b + cl 7.2.1(3))"),
        ("X_NEG_UPLIFT", (-1.0, 0.0), "uplift", "Wind from -X (along-ridge uplift, EN 1991-1-4 Table 7.4b + cl 7.2.1(3))"),
        ("Y_POS_PRESS", (0.0, 1.0), "press", "Wind from +Y (cross-ridge pressure, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("Y_POS_UPLIFT", (0.0, 1.0), "uplift", "Wind from +Y (cross-ridge uplift, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("Y_NEG_PRESS", (0.0, -1.0), "press", "Wind from -Y (cross-ridge pressure, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("Y_NEG_UPLIFT", (0.0, -1.0), "uplift", "Wind from -Y (cross-ridge uplift, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
    ) if ridge_along_x else (
        ("Y_POS_UPLIFT", (0.0, 1.0), "uplift", "Wind from +Y (along-ridge uplift, EN 1991-1-4 Table 7.4b + cl 7.2.1(3))"),
        ("Y_NEG_UPLIFT", (0.0, -1.0), "uplift", "Wind from -Y (along-ridge uplift, EN 1991-1-4 Table 7.4b + cl 7.2.1(3))"),
        ("X_POS_PRESS", (1.0, 0.0), "press", "Wind from +X (cross-ridge pressure, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("X_POS_UPLIFT", (1.0, 0.0), "uplift", "Wind from +X (cross-ridge uplift, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("X_NEG_PRESS", (-1.0, 0.0), "press", "Wind from -X (cross-ridge pressure, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
        ("X_NEG_UPLIFT", (-1.0, 0.0), "uplift", "Wind from -X (cross-ridge uplift, EN 1991-1-4 Table 7.4a + cl 7.2.1(3))"),
    )

    cases: dict[str, Any] = {}
    service_combinations: dict[str, dict[str, float]] = {}
    service_base = {"SELF_WEIGHT": 1.0, "COVERING_DEAD": 1.0, "EQUIPMENT": 1.0, "ROOF_LIVE": 1.0}

    for limit_state in ("ULS", "SLS"):
        for suffix, wind_vec, mode, desc in scenarios:
            case_name = f"PRELIM_{limit_state}_{suffix}"
            wx, wy = wind_vec
            along_ridge = (abs(wx) > 0.5) if ridge_along_x else (abs(wy) > 0.5)
            zones: dict[str, Any] = {}
            for region in regions:
                fid = region["face_id"]
                zid = region["zone_id"]
                bounds = [float(v) for v in region["projected_bounds_mm"]]
                x0, y0, x1, y1 = bounds
                pitch = pitches[fid]
                normal = faces[fid]["normal"]

                if along_ridge:
                    t74b = _interp_table(_TABLE_7_4B, pitch)
                    e_mm = e_x_mm if abs(wx) > 0.5 else e_y_mm
                    if wx > 0.5:
                        d0, d1 = roof_xmax - x1, roof_xmax - x0
                    elif wx < -0.5:
                        d0, d1 = x0 - roof_xmin, x1 - roof_xmin
                    elif wy > 0.5:
                        d0, d1 = roof_ymax - y1, roof_ymax - y0
                    else:
                        d0, d1 = y0 - roof_ymin, y1 - roof_ymin
                    cpe_ext = _strip_average(d0, d1, ((e_mm / 10.0, t74b["fg"]), (e_mm / 2.0, t74b["h"]), (math.inf, t74b["i"])))
                    ext_ref = f"EN 1991-1-4 Table 7.4b along-ridge (pitch={pitch:.1f} deg, Cpe10={cpe_ext:.4f}, Cg=2.0)"
                else:
                    t74a = _interp_table(_TABLE_7_4A, pitch)
                    e_mm = e_y_mm if abs(wy) > 0.5 else e_x_mm
                    # Windward face has outward normal pointing toward wind-from direction (dot > 0).
                    face_dot = normal[0] * wx + normal[1] * wy
                    is_windward = face_dot > 0.0
                    if is_windward:
                        if wy > 0.5:
                            d0, d1 = roof_ymax - y1, roof_ymax - y0
                        elif wy < -0.5:
                            d0, d1 = y0 - roof_ymin, y1 - roof_ymin
                        elif wx > 0.5:
                            d0, d1 = roof_xmax - x1, roof_xmax - x0
                        else:
                            d0, d1 = x0 - roof_xmin, x1 - roof_xmin
                        if mode == "press":
                            cpe_ext = _strip_average(d0, d1, ((e_mm / 10.0, t74a["fg_pos"]), (math.inf, t74a["h_pos"])))
                        else:
                            cpe_ext = _strip_average(d0, d1, ((e_mm / 10.0, t74a["fg_neg"]), (math.inf, t74a["h_neg"])))
                        ext_ref = f"EN 1991-1-4 Table 7.4a windward {mode} (pitch={pitch:.1f} deg, Cpe10={cpe_ext:.4f}, Cg=2.0)"
                    else:
                        # Distance downwind from ridge for Zone J (<= e/10) vs Zone I (> e/10).
                        if ridge_along_x:
                            d0, d1 = sorted((abs(y0 - ridge_coord_mm), abs(y1 - ridge_coord_mm)))
                        else:
                            d0, d1 = sorted((abs(x0 - ridge_coord_mm), abs(x1 - ridge_coord_mm)))
                        cpe_ext = _strip_average(d0, d1, ((e_mm / 10.0, t74a["j_neg"]), (math.inf, t74a["i_neg"])))
                        ext_ref = f"EN 1991-1-4 Table 7.4a leeward (pitch={pitch:.1f} deg, Cpe10={cpe_ext:.4f}, Cg=2.0)"

                underside = region["underside_region"]
                if underside == "above_wall_band":
                    c_opp = 0.0
                    opp_ref = "shielded above exterior wall band (C_opp=0)"
                elif underside == "inside_upper_wall":
                    cpi = CPI_CASE2_POSITIVE if mode == "uplift" else CPI_CASE2_NEGATIVE
                    c_opp = INTERNAL_GUST_FACTOR * cpi
                    opp_ref = f"DPT 1311-50 cl 2.6.2 Case 2 internal (Cpi={cpi:+.2f}, Cgi=2.0)"
                else:
                    side_class = _overhang_side_class(bounds, upper_outer_bounds, wind_vec)
                    if side_class == "windward":
                        c_opp = GUST_FACTOR * OVERHANG_WINDWARD_WALL_CPE
                        opp_ref = "EN 1991-1-4 cl 7.2.1(3) windward overhang underside (Cpe_wall=+0.80, Cg=2.0)"
                    elif mode == "press":
                        c_opp = GUST_FACTOR * OVERHANG_LEEWARD_WALL_CPE
                        opp_ref = f"EN 1991-1-4 cl 7.2.1(3) {side_class} overhang underside (Cpe_wall=-0.50, Cg=2.0)"
                    else:
                        c_opp = 0.0
                        opp_ref = f"EN 1991-1-4 cl 7.2.1(3) {side_class} overhang conservative uplift (C_opp=0)"

                zones[zid] = {
                    "face_id": fid,
                    "projected_bounds_mm": bounds,
                    "basis_ref": f"{ext_ref}; {opp_ref}",
                    "z_external_m": z_ref_m,
                    "z_opposite_m": z_ref_m,
                    "c_external": round(GUST_FACTOR * cpe_ext, 6),
                    "c_opposite": round(c_opp, 6),
                }

            cases[case_name] = {
                "limit_state": limit_state,
                "basis_ref": desc,
                "pressure_zones": zones,
            }
            if limit_state == "SLS":
                service_combinations[f"C_{case_name}"] = {**service_base, case_name: 1.0}

    declaration = {
        "site_ref": resolved["site_ref"],
        "coefficient_domain_ref": COEFFICIENT_DOMAIN_REF,
        "ground_elevation_mm": resolved["ground_elevation_mm"],
        "site": resolved["site"],
        "cases": cases,
    }
    return declaration, service_combinations


def _exposure_from_site_ref(site_ref: str) -> tuple[str, float]:
    for exposure, minimum in EXPOSURE_MIN_KN_M2.items():
        if f"exposure={exposure}" in site_ref:
            marker = "floor="
            if marker in site_ref:
                tail = site_ref.split(marker, 1)[1].split(" ", 1)[0]
                try:
                    floor_val = float(tail)
                    if math.isfinite(floor_val) and floor_val >= minimum - 1e-12:
                        return exposure, floor_val
                except ValueError:
                    pass
            return exposure, minimum
    return "urban_suburban", EXPOSURE_MIN_KN_M2["urban_suburban"]


def verify_preliminary_load_basis(
    plane: dict[str, Any] | None,
    composition: dict[str, Any] | None,
    raw: dict[str, Any],
    report: dict[str, Any],
) -> dict[str, Any] | None:
    """Independently recompute and verify a calculation-owned preliminary wind load basis.

    Returns None when the frame does not declare this preliminary method or lacks
    enclosure wall context (failing closed as INCOMPLETE). Raises ValueError when
    the method IS declared with enclosure context but inputs/pressures were altered.
    """
    from app.services.calculators.roof_load_review_scope import (
        ROOF_LIVE_MIN_KN_M2,
        review_preliminary_gravity,
        wind_enclosure_geometry,
    )
    from app.services.calculators.roof_load_transfer_review import review_roof_load_transfer
    from app.services.calculators.roof_multiport_qualification import frame_basis
    from app.services.calculators.roof_thai_grid_sls import wind_increment_pairs
    from app.services.calculators.roof_wind_profile import (
        THAI_WIND_BASIS_SCHEMA,
        thai_strength_rows,
        validate_frame_wind_basis,
    )

    source = raw.get("roof_normal_pressure_transfer")
    if not isinstance(source, dict):
        return None
    packet = source.get("wind_design_basis")
    if not isinstance(packet, dict):
        return None
    if packet.get("coefficient_domain_ref") != COEFFICIENT_DOMAIN_REF:
        return None
    if packet.get("basis_kind") == "synthetic_qa":
        _fail("synthetic wind cannot qualify as a preliminary design load basis")
    if packet.get("schema") != THAI_WIND_BASIS_SCHEMA or packet.get("basis_kind") != "declared_project":
        _fail("preliminary load basis requires declared_project Thai V2 wind packet")
    if plane is None or composition is None:
        return None
    floors = composition.get("floors")
    if not isinstance(floors, list) or not any(isinstance(f, dict) and f.get("wall_segments") for f in floors):
        return None

    validate_frame_wind_basis(plane, raw)
    geometry = wind_enclosure_geometry(plane, composition, raw)
    site = packet["site"]
    exposure, ref_floor = _exposure_from_site_ref(packet["site_ref"])
    expected_decl, expected_service = build_preliminary_gable_wind_declaration(
        geometry,
        exposure=exposure,
        wind_reference_kn_m2=ref_floor,
        ground_elevation_mm=packet["ground_elevation_mm"],
        v50_m_s=site["v50_m_s"],
        typhoon_factor=site["typhoon_factor"],
        importance=site["importance"],
        terrain=site["terrain"],
        upstream_fetch_m=site["upstream_fetch_m"],
        topography_pressure_multiplier=site["topography_pressure_multiplier"],
    )
    if site["v50_m_s"] < 25.0 - 1e-12:
        _fail("preliminary wind reference speed v50 cannot be below DPT Group 1 minimum 25 m/s")
    for field in ("site_ref", "coefficient_domain_ref", "ground_elevation_mm", "site", "cases"):
        if packet.get(field) != expected_decl[field]:
            _fail(f"declared preliminary wind {field} differs from independent geometry recomputation")

    if -source["projected_vertical_kn_m2_by_case"]["ROOF_LIVE"] < ROOF_LIVE_MIN_KN_M2:
        _fail("declared ordinary roof live load is below Thai clause 11 minimum")
    combos = raw["load_combinations"]
    required_strength = thai_strength_rows(source, packet)
    if any(combos.get(k) != v for k, v in required_strength.items()):
        _fail("actual combinations omit or alter required Thai clause 7 strength rows")
    for sname, sfactors in expected_service.items():
        if combos.get(sname) != sfactors:
            _fail(f"missing or altered required preliminary SLS combination {sname}")
    pairs = wind_increment_pairs(raw)
    if pairs["unmatched"] or not set(expected_service) <= set(pairs["pairs"]):
        _fail("preliminary wind SLS combinations lack unique independent gravity baselines")

    gravity = review_preliminary_gravity(plane, raw, report)
    if gravity["status"] != "PASS":
        _fail("independent ordinary-roof gravity equilibrium check did not pass")
    transfer = review_roof_load_transfer(plane, raw, report, gravity)
    if transfer["status"] != "PASS":
        _fail("independent 6-component surface load transfer equilibrium check did not pass")

    wind_uls = sorted(k for k, v in packet["classifications"].items() if v == "ULS")
    wind_sls = sorted(k for k, v in packet["classifications"].items() if v == "SLS")
    strength_combos = sorted(set(required_strength) | set(wind_uls))
    service_combos = sorted(
        {k for k, row in gravity["case_classifications"].items() if row["classification"] == "GRAVITY_SERVICE_REFERENCE"}
        | set(wind_sls)
    )
    comparison_combos = sorted(set(combos) - set(strength_combos) - set(service_combos))
    resolved_site = resolve_preliminary_wind_site(
        geometry,
        exposure=exposure,
        wind_reference_kn_m2=ref_floor,
        ground_elevation_mm=packet["ground_elevation_mm"],
        v50_m_s=site["v50_m_s"],
        typhoon_factor=site["typhoon_factor"],
        importance=site["importance"],
        terrain=site["terrain"],
        upstream_fetch_m=site["upstream_fetch_m"],
        topography_pressure_multiplier=site["topography_pressure_multiplier"],
    )
    return {
        "schema": SCHEMA,
        "method": METHOD,
        "status": "PASS",
        "load_basis_source": "calculated_preliminary_design",
        "frame_basis_sha256": frame_basis(raw),
        "geometry_sha256": digest(geometry),
        "pressure_source_sha256": digest(source),
        "combinations_sha256": digest(combos),
        "gravity_review_sha256": digest(gravity),
        "load_transfer_review_sha256": digest(transfer),
        "site_ref": packet["site_ref"],
        "standard_ref": COEFFICIENT_DOMAIN_REF,
        "exposure": exposure,
        "reference_pressure_kn_m2": resolved_site["reference_pressure_kn_m2"],
        "q_dpt_uls_kn_m2": resolved_site["q_dpt_uls_kn_m2"],
        "q_dpt_sls_kn_m2": resolved_site["q_dpt_sls_kn_m2"],
        "q_peak_uls_kn_m2": resolved_site["q_peak_uls_kn_m2"],
        "q_peak_sls_kn_m2": resolved_site["q_peak_sls_kn_m2"],
        "reference_height_m": resolved_site["reference_height_m"],
        "strength_combinations": strength_combos,
        "serviceability_combinations": service_combos,
        "wind_strength_combinations": wind_uls,
        "wind_serviceability_combinations": wind_sls,
        "comparison_combinations": comparison_combos,
        "assumptions": list(PRELIMINARY_ASSUMPTIONS),
        "review_status": "PENDING",
        "capacity_approval": False,
    }


def prepare_preliminary_wind_profile(
    snapshot: dict[str, Any],
    profile: dict[str, Any],
    *,
    enclosure_composition: dict[str, Any] | None = None,
    exposure: str = "urban_suburban",
    wind_reference_kn_m2: float | None = None,
    ground_elevation_mm: float = 0.0,
    **site_overrides: Any,
) -> dict[str, Any]:
    """Bind the standard preliminary gable/overhang wind basis onto an unrated V2 seed."""
    from app.services.calculators.roof_framing_draft import _full_bearing_composition, propose_roof_framing
    from app.services.calculators.roof_load_review_scope import (
        draft_context,
        wind_enclosure_digest,
        wind_enclosure_geometry,
    )
    from app.services.calculators.roof_wind_profile import prepare_project_wind_replacement

    preview = propose_roof_framing(snapshot, profile)
    roofs = preview["ancillary_geometry"]["roof_planes"]
    if len(roofs) != 1:
        _fail("single actual roof required for preliminary wind profile binding")
    plane, = roofs
    context = (
        enclosure_composition
        if enclosure_composition is not None
        else draft_context(preview, _full_bearing_composition(preview))
    )
    geometry = wind_enclosure_geometry(plane, context, plane["properties"]["frame_analysis"])
    declaration, service_combinations = build_preliminary_gable_wind_declaration(
        geometry,
        exposure=exposure,
        wind_reference_kn_m2=wind_reference_kn_m2,
        ground_elevation_mm=ground_elevation_mm,
        **site_overrides,
    )
    enclosure_sha = (
        None if enclosure_composition is not None
        else wind_enclosure_digest(plane, context, plane["properties"]["frame_analysis"])
    )
    revised: dict[str, Any] = prepare_project_wind_replacement(
        snapshot,
        profile,
        {plane["id"]: declaration},
        service_combinations,
        enclosure_sha256=enclosure_sha,
    )
    return revised
