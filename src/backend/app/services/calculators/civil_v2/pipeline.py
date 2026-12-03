"""Civil Level 2 Unified Pipeline Orchestrator.

Runs all Civil Level 2 engines deterministically on a New Run snapshot:
1. Resolve Thai Ministerial Reg. 2566 profile & equipment loads
2. Build single-owner ULS/SLS load combinations (synchronized with C3 & STR-CALC)
3. Synthesize 2-storey structural grid, column stacks, beams, and tributary load path
4. Design RC slabs (Slab-on-Ground + 1W/2W Suspended) & RC beams
5. Size per-support foundations (Isolated -> auto Combined Footing on clash -> auto 1–4 Pile Cap when qa < 50 kPa)
6. Check cold-formed C/Z roof purlin (AISI S100 DSM + I6.2.1 + EN 1993-1-3)
7. Build single canonical rebar + net concrete + formwork takeoff
8. Return updated unlocked geometry + frozen ``civil_v2`` evidence bundle.
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from typing import Any

from app.services.calculators.civil_v2.combined_footing import design_combined_footing_aci318
from app.services.calculators.civil_v2.cz_purlin_dsm import check_cz_purlin_dsm_and_ec3
from app.services.calculators.civil_v2.footing_aci318 import (
    design_isolated_footing_aci318,
    detect_overlapping_isolated_pads,
)
from app.services.calculators.civil_v2.framing_load_path import build_multi_storey_framing_and_load_path
from app.services.calculators.civil_v2.load_combinations import (
    build_load_combinations_v2,
    evaluate_member_combinations,
)
from app.services.calculators.civil_v2.pile_cap import design_pile_cap_aci318
from app.services.calculators.civil_v2.profile_v2 import (
    CIVIL_METHOD_VERSION_V2,
    resolve_civil_v2_profile,
    resolve_equipment_loads,
)
from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_beam, design_rc_slab_panel
from app.services.calculators.civil_v2.rebar_takeoff import build_canonical_rebar_and_concrete_takeoff


def _roof_gravity_basis(spec: dict[str, Any], geometry: dict[str, Any]) -> dict[str, Any] | None:
    policy = (spec.get("residential_roof_design_inputs") or {}).get("gravity_defaults_kn_m2") or {}
    if not all(key in policy for key in ("covering_dead", "permanent_equipment", "ordinary_roof_live")):
        return None
    rows = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    surfaces = [(row.get("properties") or {}).get("solved_geometry") or {} for row in rows]
    if not surfaces or any(not row.get("surface_area_m2") or not row.get("plan_area_m2") for row in surfaces):
        return None
    surface_area = sum(float(row["surface_area_m2"]) for row in surfaces)
    plan_area = sum(float(row["plan_area_m2"]) for row in surfaces)
    return {
        "roof_ids": [str(row["id"]) for row in rows],
        "roof_geometry_hashes": [str(row["geometry_sha256"]) for row in surfaces],
        "surface_area_m2": surface_area,
        "plan_area_m2": plan_area,
        "covering_dead_kn": surface_area * float(policy["covering_dead"]),
        "permanent_equipment_dead_kn": plan_area * float(policy["permanent_equipment"]),
        "ordinary_live_kn": plan_area * float(policy["ordinary_roof_live"]),
        "status": "profile_assumed",
    }


def run_civil_v2_pipeline(
    *,
    spec: dict[str, Any],
    architecture_geometry: dict[str, Any],
    water_tank_volume_l: float = 0.0,
    solar_panel_count: int = 0,
    hvac_outdoor_unit_weight_kg: float = 0.0,
    roof_wind_pressure_kn_m2: float | None = 0.60,
    roof_total_dead_kn: float = 0.0,
    roof_total_live_kn: float = 0.0,
    roof_wind_down_kn: float = 0.0,
    roof_wind_uplift_kn: float = 0.0,
) -> dict[str, Any]:
    """Execute the complete Civil Level 2 calculation chain from a New Run snapshot."""
    profile = resolve_civil_v2_profile(spec)
    raw_civil_spec = spec.get("civil")
    civil_spec: dict[str, Any] = raw_civil_spec if isinstance(raw_civil_spec, dict) else {}

    equipment = resolve_equipment_loads(
        water_tank_volume_l=water_tank_volume_l,
        water_tank_placement=str(civil_spec.get("water_tank_placement") or "ground_pad"),
        solar_panel_count=solar_panel_count,
        hvac_outdoor_units=(
            [{"id": "CDU-01", "mass_kg": hvac_outdoor_unit_weight_kg, "placement": "ground_bracket"}]
            if hvac_outdoor_unit_weight_kg > 0
            else []
        ),
    )

    combos = build_load_combinations_v2(
        profile=profile,
        wind_pressure_kn_m2=roof_wind_pressure_kn_m2,
        wind_source="residential_roof_design_inputs",
    )

    roof_gravity = _roof_gravity_basis(spec, architecture_geometry)
    if roof_gravity is not None and not roof_total_dead_kn and not roof_total_live_kn:
        roof_total_dead_kn = roof_gravity["covering_dead_kn"] + roof_gravity["permanent_equipment_dead_kn"]
        roof_total_live_kn = roof_gravity["ordinary_live_kn"]

    framing = build_multi_storey_framing_and_load_path(
        architecture_geometry=architecture_geometry,
        profile=profile,
        equipment_loads=equipment,
        roof_total_dead_kn=roof_total_dead_kn,
        roof_total_live_kn=roof_total_live_kn,
        roof_wind_down_kn=roof_wind_down_kn,
        roof_wind_uplift_kn=roof_wind_uplift_kn,
    )

    # ── Slab & Beam RC checks ─────────────────────────────────────────────
    slab_designs = [design_rc_slab_panel(p, profile) for p in framing["slab_panels"]]
    beam_designs = [design_rc_beam(b, profile) for b in framing["beams"]]

    # Sync designed beam depths back onto framing beams for downstream takeoff & 3D
    depth_by_beam = {str(bd["beam_id"]): float(bd["depth_m"]) for bd in beam_designs}
    for b in framing["beams"]:
        b["depth_m"] = depth_by_beam.get(str(b["id"]), b["depth_m"])

    # ── Per-support Foundation Selection (Isolated / Combined / Pile Cap) ─
    soil_qa = float(profile["soil"]["allowable_bearing_kpa"])
    soft_clay_limit = float(profile["soil"]["soft_clay_pile_threshold_kpa"])
    fnd_mode = str(profile["framing_policy"]["foundation_mode"])
    col_b = float(profile["framing_policy"]["default_column_section_m"])

    use_pile_cap = fnd_mode == "pile_cap" or (fnd_mode == "auto" and soil_qa < soft_clay_limit)

    foundations: list[dict[str, Any]] = []
    column_evals: dict[str, dict[str, Any]] = {}
    for idx, rx in enumerate(framing["column_reactions"], start=1):
        ev = evaluate_member_combinations(
            combinations_bundle=combos,
            dead_kn=rx["dead_kn"],
            live_kn=rx["live_kn"],
            roof_live_kn=rx["roof_live_kn"],
            wind_down_kn=rx["wind_down_kn"],
            wind_uplift_kn=rx["wind_uplift_kn"],
        )
        column_evals[rx["column_label"]] = ev
        gov_sls = ev["governing_sls"]
        gov_uls = ev["governing_uls"]

        if use_pile_cap:
            cap = design_pile_cap_aci318(
                cap_code=f"PC{idx}",
                column_label=rx["column_label"],
                grid_ref=rx["grid_ref"],
                x_m=rx["x_m"],
                y_m=rx["y_m"],
                col_c1_m=col_b,
                col_c2_m=col_b,
                service_p_kn=gov_sls["p_kn"],
                service_mx_knm=gov_sls["mx_knm"],
                service_my_knm=gov_sls["my_knm"],
                factored_pu_kn=gov_uls["p_kn"],
                factored_mux_knm=gov_uls["mx_knm"],
                factored_muy_knm=gov_uls["my_knm"],
                profile=profile,
            )
            foundations.append(cap)
        else:
            pad = design_isolated_footing_aci318(
                footing_code=f"F{idx}",
                column_label=rx["column_label"],
                grid_ref=rx["grid_ref"],
                x_m=rx["x_m"],
                y_m=rx["y_m"],
                col_c1_m=col_b,
                col_c2_m=col_b,
                column_position=rx["position_role"],
                service_p_kn=gov_sls["p_kn"],
                service_mx_knm=gov_sls["mx_knm"],
                service_my_knm=gov_sls["my_knm"],
                factored_pu_kn=gov_uls["p_kn"],
                factored_mux_knm=gov_uls["mx_knm"],
                factored_muy_knm=gov_uls["my_knm"],
                governing_sls_id=gov_sls["combo_id"],
                governing_uls_id=gov_uls["combo_id"],
                profile=profile,
            )
            foundations.append(pad)

    # Auto-trigger Combined Footing if isolated pads overlap or mode == "combined"
    overlap_findings: list[dict[str, Any]] = []
    if not use_pile_cap:
        overlap_findings = detect_overlapping_isolated_pads(foundations)
        if fnd_mode == "auto" and overlap_findings:
            merged_codes: set[str] = set()
            pad_by_code = {f["footing_code"]: f for f in foundations}
            new_foundations: list[dict[str, Any]] = []
            cf_idx = 0
            for conflict in overlap_findings:
                if conflict["type"] != "PAD_OVERLAP":
                    continue
                c1_code, c2_code = conflict["footing_codes"]
                if c1_code in merged_codes or c2_code in merged_codes:
                    continue
                p1, p2 = pad_by_code[c1_code], pad_by_code[c2_code]
                spacing = math.hypot(p2["center_x_m"] - p1["center_x_m"], p2["center_y_m"] - p1["center_y_m"])
                if spacing <= 0.1:
                    continue
                cf_idx += 1
                cf = design_combined_footing_aci318(
                    footing_code=f"CF{cf_idx}",
                    col1_label=p1["column_label"],
                    col2_label=p2["column_label"],
                    col_spacing_m=spacing,
                    col1_service_p_kn=p1["service_p_kn"],
                    col2_service_p_kn=p2["service_p_kn"],
                    col1_factored_pu_kn=p1["factored_pu_kn"],
                    col2_factored_pu_kn=p2["factored_pu_kn"],
                    col1_c_m=col_b,
                    col2_c_m=col_b,
                    col1_position=p1["column_position"],
                    col2_position=p2["column_position"],
                    profile=profile,
                )
                cf["center_x_m"] = round((p1["center_x_m"] + p2["center_x_m"]) / 2.0, 4)
                cf["center_y_m"] = round((p1["center_y_m"] + p2["center_y_m"]) / 2.0, 4)
                cf["x_m"] = round(cf["center_x_m"] - cf["width_m"] / 2.0, 4)
                cf["y_m"] = round(cf["center_y_m"] - cf["length_m"] / 2.0, 4)
                new_foundations.append(cf)
                merged_codes.update({c1_code, c2_code})
            for f in foundations:
                if f["footing_code"] not in merged_codes:
                    new_foundations.append(f)
            foundations = new_foundations

    # ── Cold-formed C/Z Roof Purlin check ─────────────────────────────────
    purlin_cfg = profile["roof_purlin_defaults"]
    # Max X bay span from framing as purlin span (capped to typical 4.5 m rafter spacing)
    x_spans = [b - a for a, b in zip(framing["x_axes_m"], framing["x_axes_m"][1:])]
    purlin_span = min(4.5, max(x_spans)) if x_spans else 4.0
    purlin_check = check_cz_purlin_dsm_and_ec3(
        section_name=str(purlin_cfg["section_name"]),
        span_m=round(purlin_span, 3),
        spacing_m=float(purlin_cfg["purlin_spacing_m"]),
        wind_uplift_kpa=float(roof_wind_pressure_kn_m2 or 0.60) * 1.4,
        fy_mpa=float(purlin_cfg["fy_mpa"]),
        fu_mpa=float(purlin_cfg["fu_mpa"]),
        e_mpa=float(purlin_cfg["e_mpa"]),
        deflection_limit_ratio=float(purlin_cfg["deflection_limit_ratio"]),
    )

    # ── Canonical Rebar & Net Concrete Takeoff ────────────────────────────
    takeoff = build_canonical_rebar_and_concrete_takeoff(
        framing=framing,
        slab_designs=slab_designs,
        beam_designs=beam_designs,
        foundations=foundations,
        profile=profile,
    )

    # ── Build updated copy of unlocked architecture_geometry for CAD/3D ──
    updated_geometry = deepcopy(architecture_geometry)
    anc = updated_geometry.setdefault("ancillary_geometry", {})
    anc["structural_grids_v2"] = framing["grids"]
    anc["columns_v2"] = framing["columns"]
    anc["beams_v2"] = framing["beams"]
    anc["foundations_v2"] = foundations

    payload: dict[str, Any] = {
        "schema": "scaffold.civil_v2_bundle/1",
        "method_version": CIVIL_METHOD_VERSION_V2,
        "profile": profile,
        "equipment_loads": equipment,
        "load_combinations_v2": combos,
        "roof_gravity_basis": roof_gravity,
        "load_path_scope": {
            "status": "PRELIMINARY",
            "column_reaction_method": "gravity tributary distribution",
            "roof_member_reactions": "NEEDS_EVIDENCE",
            "whole_building_lateral_and_foundation_moments": "NEEDS_EVIDENCE",
        },
        "framing": {
            "rule": framing["rule"],
            "x_axes_m": framing["x_axes_m"],
            "y_axes_m": framing["y_axes_m"],
            "column_count_floor1": sum(1 for c in framing["columns"] if c["floor_number"] == 1),
            "column_count_total": len(framing["columns"]),
            "beam_count": len(framing["beams"]),
            "slab_panel_count": len(framing["slab_panels"]),
            "slab_on_ground_totals_kn": framing["slab_on_ground_totals_kn"],
            "equilibrium": framing["equilibrium"],
            "column_reactions": framing["column_reactions"],
            "room_loads": framing["room_loads"],
        },
        "slab_designs": slab_designs,
        "beam_designs": beam_designs,
        "foundations": foundations,
        "foundation_overlap_findings": overlap_findings,
        "roof_purlin_check": purlin_check,
        "rebar_takeoff": takeoff,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    payload["bundle_hash"] = hashlib.sha256(encoded).hexdigest()

    return {
        "civil_v2": payload,
        "updated_geometry": updated_geometry,
    }
