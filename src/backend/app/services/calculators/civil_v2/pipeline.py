"""Civil Level 2 Unified Pipeline Orchestrator.

Runs all Civil Level 2 engines deterministically on a New Run snapshot:
1. Resolve Thai Ministerial Reg. 2566 profile & equipment loads
2. Build single-owner ULS/SLS load combinations (synchronized with C3 & STR-CALC)
3. Synthesize 2-storey structural grid, column stacks, beams, and tributary load path
4. Design RC slabs (Slab-on-Ground + 1W/2W Suspended) & RC beams
5. Size per-support foundations (Isolated -> auto Combined Footing on clash -> auto 1–4 Pile Cap when qa < 50 kPa)
   Steps 3 to 5 repeat with the wind and seismic forces of the whole frame until sizes and forces agree
6. Check cold-formed C/Z roof purlin (AISI S100 DSM + I6.2.1 + EN 1993-1-3)
7. Build single canonical rebar + net concrete + formwork takeoff
8. Return updated unlocked geometry + frozen ``civil_v2`` evidence bundle.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable
from copy import deepcopy
from functools import partial
from typing import Any

from app.services.calculators.civil_v2.column_design import (
    SECTIONS_MM,
    columns_to_help,
    deepest_beams_mm,
    design_columns,
    moment_strength_knm,
)
from app.services.calculators.civil_v2.combined_footing import design_combined_footing_aci318
from app.services.calculators.civil_v2.footing_aci318 import (
    design_isolated_footing_aci318,
    detect_overlapping_isolated_pads,
)
from app.services.calculators.civil_v2.foundation_levels import (
    LEVEL_STATUS,
    TIE_PITCH_MM,
    default_top_m,
    design_pedestal,
    least_pad_depth_m,
    pedestal_side_m,
    required_top_m,
    surcharge,
)
from app.services.calculators.civil_v2.framing_load_path import (
    MEMBER_ROOF_METHOD,
    build_multi_storey_framing_and_load_path,
)
from app.services.calculators.civil_v2.guard_design import BASIS as GUARD_BASIS, plan_guards
from app.services.calculators.civil_v2.lateral_analysis import (
    PILE_TENSION_SHARE,
    analyse_lateral,
    joint_checks,
    sliding_check,
    tie_beam_checks,
)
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
from app.services.calculators.civil_v2.rc_detailing import (
    BASIS as DETAILING_BASIS,
    detailing_schedule,
)
from app.services.calculators.civil_v2.rc_slab_and_beam import beam_hook_side_mm, design_rc_beam, design_rc_slab_panel
from app.services.calculators.civil_v2.rebar_takeoff import build_canonical_rebar_and_concrete_takeoff
from app.services.calculators.civil_v2.slab_bays import design_slabs_for_bays, panel_areas
from app.services.calculators.sway_review import lateral_verdict


MAX_HELP_ROUNDS = 3
MAX_HOOK_SIDE_MM = 350  # A larger column for a beam hook alone needs the engineer's own detail.
MAX_EXTRA_BEAM_DEPTH_MM = 150  # A beam grows this far for joints and drift before its columns have to.


def plain_zeros(value: Any) -> Any:
    """Store -0.0 as 0.0. PostgreSQL JSONB drops the sign, and a hash made before the save would not match."""
    if isinstance(value, dict):
        return {key: plain_zeros(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(plain_zeros(item) for item in value)
    return 0.0 if isinstance(value, float) and value == 0 else value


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


def _foot_cases(rows: list[dict[str, Any]], reaction: dict[str, Any]) -> list[dict[str, Any]]:
    """Axial load on one pad for every lateral case. The pad turns freely, so it takes no moment."""
    result = []
    for row in rows:
        factors = row["vertical"]
        wind = float(factors.get("W", 0.0))
        axial = (float(factors.get("D", 0.0)) * reaction["dead_kn"] + float(factors.get("L", 0.0)) * reaction["live_kn"]
                 + float(factors.get("Lr", 0.0)) * reaction["roof_live_kn"]
                 + wind * abs(reaction["wind_uplift_kn"] if wind < 0 else reaction["wind_down_kn"]) + row["p_lateral_kn"])
        result.append({"combo_id": row["combo_id"], "limit_state": row["limit_state"], "formula": row["combo_id"], "p_kn": axial,
                       "mx_knm": 0.0, "my_knm": 0.0, "is_uplift_reversal": axial < 0.0})
    return result


def _with_lateral(evaluation: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Add the lateral cases to the vertical ones and pick the governing loads again."""
    sls = [*evaluation["sls_cases"], *(c for c in cases if c["limit_state"] == "SLS")]
    uls = [*evaluation["uls_cases"], *(c for c in cases if c["limit_state"] == "ULS")]
    least = min(uls, key=lambda c: c["p_kn"])
    return {**evaluation, "sls_cases": sls, "uls_cases": uls, "governing_sls": max(sls, key=lambda c: c["p_kn"]),
            "governing_uls": max(uls, key=lambda c: c["p_kn"]), "governing_uls_uplift": least,
            "has_uplift_reversal": least["p_kn"] < 0.0}


def _mean_side_m(sides: list[float]) -> float:
    """Side of equal square pedestals with the same total area."""
    return math.sqrt(math.fsum(side ** 2 for side in sides) / len(sides))


def _stiffer_beams(framing: dict[str, Any], record: dict[str, Any], joints: list[dict[str, Any]],
                   first: dict[str, int], deepest: dict[str, int]) -> tuple[dict[str, int], set[str]]:
    """One 50 mm step for the beams at a failed joint or on a storey that sways too far.

    A deeper beam needs fewer bars, so its joint takes less shear. Returns the new least depths and the columns of
    the failed joints that no beam can relieve any more.
    """
    designs = {str(row["beam_id"]): row for row in framing["beam_designs"] if row["passed"]}
    floors = sorted({int(c["floor_number"]) for c in framing["columns"]})
    place = {str(c["id"]): (str(c["stack_id"]), int(c["floor_number"])) for c in framing["columns"]}
    beams = [b for b in framing["beams"] if str(b["id"]) in designs and all(b["support_stack_ids"]) and b.get("role") != "half landing"]
    deeper: dict[str, int] = {}

    def step(beam: dict[str, Any]) -> bool:
        key, depth = str(beam["id"]), round(1000 * float(beam["depth_m"]))
        if depth >= first.setdefault(key, depth) + MAX_EXTRA_BEAM_DEPTH_MM or depth + 50 > deepest.get(key, 1200):
            return False
        deeper[key] = depth + 50
        return True

    stuck = set()
    for joint in joints:
        if joint["passed"]:
            continue
        stack, number = place[joint["column_id"]]
        level = next(floor for floor in floors if floor > number)
        relieved = False
        for beam in beams:
            row = designs[str(beam["id"])]
            bars = max(row["top_bar_count"], row["bottom_bar_count"]) * row["main_bar_diameter_mm"] ** 2
            # Two DB16 bars are about the least steel of a floor beam, so more depth would not help there.
            if (int(beam["floor_number"]) == level and beam["axis"] == joint["axis"] and stack in map(str, beam["support_stack_ids"])
                    and bars > 2 * 16 ** 2):
                relieved = step(beam) or relieved
        if not relieved:
            stuck.add(joint["column_id"])
    for storey in record.get("storeys") or ():
        if storey.get("passed") is not False:
            continue  # Only a failed seismic check asks for deeper beams. The wind review does not resize anything.
        levels = floors[storey["storey"] - 1:storey["storey"] + 1]
        for beam in beams:
            if int(beam["floor_number"]) in levels and beam["axis"] == storey["axis"]:
                step(beam)
    return deeper, stuck


def _edge_hooks(framing: dict[str, Any]) -> dict[str, list[tuple[str, int]]]:
    """The columns that hold a hooked end of each beam, with 0 for the X side and 1 for the Y side."""
    ground = min(int(c["floor_number"]) for c in framing["columns"])
    ids = {(str(c["stack_id"]), int(c["floor_number"])): str(c["id"]) for c in framing["columns"]}
    passing = Counter((str(stack), int(b["floor_number"]), b["axis"])
                      for b in framing["beams"] for stack in set(b["support_stack_ids"]) if stack)
    result: dict[str, list[tuple[str, int]]] = {}
    for beam in framing["beams"]:
        number = int(beam["floor_number"])
        for stack in beam["support_stack_ids"]:
            # A second beam on the same line takes the bars as a splice, so nothing hooks there.
            if stack and passing[str(stack), number, beam["axis"]] == 1:
                result.setdefault(str(beam["id"]), []).append((ids[str(stack), max(ground, number - 1)], int(beam["axis"] == "Y")))
    return result


def _hook_requests(framing: dict[str, Any], column_designs: list[dict[str, Any]], profile: dict[str, Any],
                   demands: dict[str, dict[str, Any]], room: dict[str, tuple[int, bool]],
                   least: dict[str, tuple[int, int]], bars: dict[str, int], rings: list[dict[str, Any]]) -> bool:
    """Bars that fit the edge columns first, then the smallest larger column that lets some bars fit.

    Updates the three maps and returns whether the frame has to be solved again. Every value moves one way only, so
    this settles. A column that the plan holds back keeps its section, and the hook stays on the list of open items.
    """
    sides = {row["column_id"]: (row["width_mm"], row["depth_mm"]) for row in column_designs}
    designs = {str(row["beam_id"]): row for row in framing["beam_designs"] if row["passed"]}
    hooks = _edge_hooks(framing)
    changed = False
    for column, dia in ((str(key), int(ring["design"]["bar_mm"])) for ring in rings for key in ring["column_ids"]):
        if bars.get(column, 99) > dia:
            bars[column], changed = dia, True
    for beam in framing["beams"]:
        key = str(beam["id"])
        if key not in designs or key not in hooks:
            continue
        design = designs[key]
        for column, _ in hooks[key]:
            dia = int(design["main_bar_diameter_mm"])
            if bars.get(column, 99) > dia:
                bars[column], changed = dia, True
        need, now = beam_hook_side_mm(design, profile), min(sides[column][way] for column, way in hooks[key])
        known = room.get(key, (0, False))
        if need <= now:
            continue
        if now > known[0]:
            room[key], changed = (now, known[1]), True
            continue
        if known[1]:
            continue
        trial = {**beam, **({"lateral_demand": demands[key]} if key in demands else {})}
        target = next((side for side in SECTIONS_MM if now < side <= MAX_HOOK_SIDE_MM and beam_hook_side_mm(
            design_rc_beam({**trial, "hook_room": (side, False)}, profile), profile) <= side), MAX_HOOK_SIDE_MM)
        stuck = False
        for column, way in hooks[key]:
            if sides[column][way] >= target:
                continue
            asked = least.get(column, (0, 0))
            if asked[way] >= target:
                stuck = True  # The last round asked for this side and the plan had no room for it.
                continue
            least[column] = (target, asked[1]) if way == 0 else (asked[0], target)
            changed = True
        if stuck:
            room[key], changed = (now, True), True
    return changed


def _combine_foundations(
    pads: list[dict[str, Any]],
    overlaps: list[dict[str, Any]],
    *,
    force: bool,
    column_sections_m: dict[str, float],
    tops_m: dict[str, float],
    underside_m: float,
    pedestals_m: dict[str, float],
    profile: dict[str, Any],
    column_evals: dict[str, dict[str, Any]],
    deep_enough: Callable[..., dict[str, Any]],
) -> list[dict[str, Any]]:
    """Pair adjacent, collinear supports. Keep each column in exactly one foundation."""
    by_code = {str(pad["footing_code"]): pad for pad in pads}
    conflicting_pairs = {frozenset(row["footing_codes"]) for row in overlaps if row["type"] == "PAD_OVERLAP"}
    candidates: list[tuple[float, str, str, str]] = []
    for axis, coordinate, cross_coordinate in (("X", "center_x_m", "center_y_m"), ("Y", "center_y_m", "center_x_m")):
        groups: dict[float, list[str]] = defaultdict(list)
        for code, pad in by_code.items():
            groups[float(pad[cross_coordinate])].append(code)
        for group in groups.values():
            group.sort(key=lambda code: float(by_code[code][coordinate]))
            for first, second in zip(group, group[1:]):
                spacing = float(by_code[second][coordinate]) - float(by_code[first][coordinate])
                overlaps_here = frozenset((first, second)) in conflicting_pairs
                if spacing > 0.1 and (overlaps_here or (force and not conflicting_pairs and spacing <= 4.0)):
                    candidates.append((spacing, axis, first, second))

    if force and not conflicting_pairs and candidates:
        tighter_axis = min(candidates)[1]
        candidates = [candidate for candidate in candidates if candidate[1] == tighter_axis]

    merged: list[dict[str, Any]] = []
    used: set[str] = set()
    for spacing, axis, first, second in sorted(candidates):
        if first in used or second in used:
            continue
        p1, p2 = by_code[first], by_code[second]
        cases1, cases2 = (column_evals[pad["column_label"]] for pad in (p1, p2))
        sls1, sls2 = max(zip(cases1["sls_cases"], cases2["sls_cases"], strict=True),
                         key=lambda pair: pair[0]["p_kn"] + pair[1]["p_kn"])
        uls1, uls2 = max(zip(cases1["uls_cases"], cases2["uls_cases"], strict=True),
                         key=lambda pair: pair[0]["p_kn"] + pair[1]["p_kn"])
        if min(sls1["p_kn"], sls2["p_kn"], uls1["p_kn"], uls2["p_kn"]) <= 0.0:
            continue
        sides = [column_sections_m[pad["column_label"]] for pad in (p1, p2)]
        cf = deep_enough([p1["column_label"], p2["column_label"]], partial(
            design_combined_footing_aci318,
            footing_code=f"CF{len(merged) + 1}",
            col1_label=p1["column_label"],
            col2_label=p2["column_label"],
            col_spacing_m=spacing,
            col1_service_p_kn=sls1["p_kn"],
            col2_service_p_kn=sls2["p_kn"],
            col1_factored_pu_kn=uls1["p_kn"],
            col2_factored_pu_kn=uls2["p_kn"],
            col1_c_m=sides[0],
            col2_c_m=sides[1],
            col1_position=p1["column_position"],
            col2_position=p2["column_position"],
            cover_height_m=underside_m - min(tops_m[pad["column_label"]] for pad in (p1, p2)),
            pedestal_m=_mean_side_m([pedestals_m[pad["column_label"]] for pad in (p1, p2)]),
            profile=profile,
        ))
        short_m, long_m = float(cf["width_m"]), float(cf["length_m"])
        center_offset = long_m / 2.0 - float(cf["overhangs_m"]["left_a1"])
        x = round(float(p1["center_x_m"]) + (center_offset if axis == "X" else 0.0), 4)
        y = round(float(p1["center_y_m"]) + (center_offset if axis == "Y" else 0.0), 4)
        world_width, world_length = (long_m, short_m) if axis == "X" else (short_m, long_m)
        cf.update(
            long_axis=axis, design_length_m=long_m, design_width_m=short_m,
            width_m=world_width, length_m=world_length, center_x_m=x, center_y_m=y,
            x_m=round(x - world_width / 2.0, 4), y_m=round(y - world_length / 2.0, 4),
            grid_ref=f"{p1['grid_ref']}/{p2['grid_ref']}",
            member_footing_codes=[first, second],
            member_column_labels=[p1["column_label"], p2["column_label"]],
            column_coords_m=[[pad["center_x_m"], pad["center_y_m"]] for pad in (p1, p2)],
            governing_sls_id=sls1["combo_id"], governing_uls_id=uls1["combo_id"],
            member_service_p_kn=[round(case["p_kn"], 3) for case in (sls1, sls2)],
            member_factored_pu_kn=[round(case["p_kn"], 3) for case in (uls1, uls2)],
        )
        if not cf["passed"]:
            continue
        other_pads = [pad for code, pad in by_code.items() if code not in used | {first, second}]
        conflicts = detect_overlapping_isolated_pads([cf, *merged, *other_pads])
        if any(cf["footing_code"] in conflict["footing_codes"] for conflict in conflicts):
            continue
        merged.append(cf)
        used.update((first, second))
    return merged + [pad for code, pad in by_code.items() if code not in used]


def run_civil_v2_pipeline(
    *,
    spec: dict[str, Any],
    architecture_geometry: dict[str, Any],
    water_tank_volume_l: float = 0.0,
    solar_panel_count: int = 0,
    hvac_outdoor_unit_weight_kg: float = 0.0,
    outdoor_units: list[dict[str, Any]] | None = None,
    roof_wind_pressure_kn_m2: float | None = 0.60,
    roof_total_dead_kn: float = 0.0,
    roof_total_live_kn: float = 0.0,
    roof_wind_down_kn: float = 0.0,
    roof_wind_uplift_kn: float = 0.0,
    prepare_draft_frame: bool = False,
) -> dict[str, Any]:
    """Execute the complete Civil Level 2 calculation chain from a New Run snapshot."""
    profile = resolve_civil_v2_profile(spec, storeys=max(1, len(architecture_geometry.get("floors") or [])))
    raw_civil_spec = spec.get("civil")
    civil_spec: dict[str, Any] = raw_civil_spec if isinstance(raw_civil_spec, dict) else {}

    # Pass the unit inventory or the legacy aggregate exactly once.
    placement = civil_spec.get("hvac_outdoor_placement")
    if placement is not None and placement not in ("ground_bracket", "roof_frame"):
        raise ValueError("civil.hvac_outdoor_placement must be ground_bracket or roof_frame.")
    if outdoor_units is not None and (
            len({u["id"] for u in outdoor_units}) != len(outdoor_units)
            or any(not 0 < u["mass_kg"] < float("inf") for u in outdoor_units)
            or abs(sum(u["mass_kg"] for u in outdoor_units) - hvac_outdoor_unit_weight_kg) > .0001):
        raise ValueError("HVAC outdoor inventory differs from total")
    equipment = resolve_equipment_loads(
        water_tank_volume_l=water_tank_volume_l,
        water_tank_placement=str(civil_spec.get("water_tank_placement") or "ground_pad"),
        solar_panel_count=solar_panel_count,
        hvac_outdoor_units=(
            [dict(u, placement=placement or "ground_bracket") for u in outdoor_units] if outdoor_units is not None else
            [{"id": "CDU-01", "mass_kg": hvac_outdoor_unit_weight_kg, "placement": placement or "ground_bracket"}]
            if hvac_outdoor_unit_weight_kg > 0
            else []
        ),
    )

    if equipment["hvac"]["units"]:
        equipment["hvac"]["placement_source"] = "civil_spec" if placement is not None else "preliminary"

    combos = build_load_combinations_v2(
        profile=profile,
        wind_pressure_kn_m2=roof_wind_pressure_kn_m2,
        wind_source="residential_roof_design_inputs",
    )

    roof_gravity = _roof_gravity_basis(spec, architecture_geometry)
    declared_roof_totals = any((roof_total_dead_kn, roof_total_live_kn, roof_wind_down_kn, roof_wind_uplift_kn))
    if roof_gravity is not None and not roof_total_dead_kn and not roof_total_live_kn:
        roof_total_dead_kn = roof_gravity["covering_dead_kn"] + roof_gravity["permanent_equipment_dead_kn"]
        roof_total_live_kn = roof_gravity["ordinary_live_kn"]

    updated_geometry: dict[str, Any] = {}
    anc: dict[str, Any] = {}
    hip_frame: dict[str, Any] = {}

    def prepare_roof(columns: list[dict[str, Any]]) -> dict[str, Any] | None:
        from app.services.calculators import hip_roof_frame
        from app.services.calculators.roof_site_wind import site_wind

        anc["columns_v2"] = columns
        frame: dict[str, Any] | None = hip_roof_frame.attach(updated_geometry, site_wind(spec.get("site")))
        hip_frame["frame"] = frame
        return frame

    def roof_supports(columns: list[dict[str, Any]]) -> dict[str, Any]:
        from app.services.calculators.roof_draft_design import RoofTransferError
        from app.services.calculators.roof_member_support import roof_member_supports
        from app.services.calculators.roof_structure import KEY as ROOF_STRUCTURE, plan_roof_structure

        if declared_roof_totals:
            return {"gap": "The caller declared total roof actions without member reactions"}
        anc["columns_v2"] = columns
        policy = (
            (spec.get("residential_roof_design_inputs") or {})["gravity_defaults_kn_m2"]
            if roof_gravity is not None else None
        )
        try:
            roof_member_supports(updated_geometry, policy)
            # The concrete and steel below the drawn roof get their size, their weight and the column heads here.
            structure = plan_roof_structure(updated_geometry, hip_frame.get("frame"), policy, profile)
            if structure:
                anc[ROOF_STRUCTURE] = structure
            return {**roof_member_supports(updated_geometry, policy), "gravity_policy_kn_m2": policy,
                    **({"column_tops_m": structure["column_tops_m"]} if structure else {})}
        except RoofTransferError as exc:
            return {"gap": str(exc)}

    soil_qa = float(profile["soil"]["allowable_bearing_kpa"])
    soft_clay_limit = float(profile["soil"]["soft_clay_pile_threshold_kpa"])
    fnd_mode = str(profile["framing_policy"]["foundation_mode"])
    use_pile_cap = fnd_mode == "pile_cap" or (fnd_mode == "auto" and soil_qa < soft_clay_limit)
    ground = min(architecture_geometry["floors"], key=lambda floor: int(floor["floor_number"]))
    ground_number = int(ground["floor_number"])
    slab_m = ground.get("slab_thickness_m")
    underside_m = float(ground.get("level_z_m", 0.0)) - float(
        slab_m if slab_m is not None else profile["framing_policy"]["default_slab_thickness_m"])

    def pad_arms(framing: dict[str, Any]) -> dict[str, float]:
        """Depth of each pad underside below the foot of its column, for the pad that the grade beams allow."""
        rows = [b for b in framing["beams"] if b["floor_number"] == ground_number]
        result = {}
        for column in framing["columns"]:
            if int(column["floor_number"]) != ground_number:
                continue
            pad = {"x_m": column["x_m"] - 0.5, "y_m": column["y_m"] - 0.5, "width_m": 1.0, "length_m": 1.0}
            top, _ = required_top_m(pad, rows, underside_m)
            stack = str(column["stack_id"])
            result[stack] = max(deeper_arms.get(stack, 0.0),
                                round(float(column["z_bottom_m"]) - top + (0.60 if use_pile_cap else 0.35), 4))
        return result

    def place_foundations(
        framing: dict[str, Any], column_designs: list[dict[str, Any]], lateral: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Per-support foundation selection: isolated, combined or pile cap, with levels, pedestals and hold-down."""
        base_columns = {str(c["column_label"]): c for c in framing["columns"] if c["floor_number"] == ground_number}
        reactions = {str(row["column_label"]): row for row in framing["column_reactions"]}
        base_designs = {str(row["column_label"]): row for row in column_designs if row["floor_number"] == ground_number}
        column_sides = {label: max(float(column["section_width_m"]), float(column["section_depth_m"]))
                        for label, column in base_columns.items()}
        grade_beams = [b for b in framing["beams"] if b["floor_number"] == ground_number]
        # A post outside the lateral frame keeps the same list of cases without a lateral force.
        still = [{**row, "p_lateral_kn": 0.0} for row in next(iter(lateral["foot_cases"].values()), [])]
        column_evals = {
            rx["column_label"]: _with_lateral(evaluate_member_combinations(
                combinations_bundle=combos,
                dead_kn=rx["dead_kn"],
                live_kn=rx["live_kn"],
                roof_live_kn=rx["roof_live_kn"],
                wind_down_kn=rx["wind_down_kn"],
                wind_uplift_kn=rx["wind_uplift_kn"],
            ), _foot_cases(lateral["foot_cases"].get(rx["column_label"]) or still, rx))
            for rx in framing["column_reactions"]
        }

        pedestal_sides = {label: pedestal_side_m(
            side, base_designs[label], column_evals[label]["governing_uls"]["p_kn"], profile["materials"], profile["covers_mm"],
        ) for label, side in column_sides.items()}

        def hold_down(pad: dict[str, Any], labels: list[str], tops_m: dict[str, float]) -> dict[str, Any]:
            """Least service load against 0.6 of the pad and of the fill above it."""
            cases = zip(*(column_evals[label]["sls_cases"] for label in labels), strict=True)
            least = min(cases, key=lambda group: sum(case["p_kn"] for case in group))
            gamma = float(profile["materials"]["concrete_unit_weight_kn_m3"])
            area = float(pad["width_m"]) * float(pad["length_m"])
            above = sum(surcharge(area, underside_m - min(tops_m[label] for label in labels),
                                  _mean_side_m([pedestal_sides[label] for label in labels]), len(labels), gamma))
            load, weight = sum(case["p_kn"] for case in least), 0.6 * (area * float(pad["depth_m"]) * gamma + above)
            row = {"combo_id": least[0]["combo_id"], "service_min_kn": round(load, 3), "resisting_kn": round(weight, 3)}
            if use_pile_cap:
                tension = max(0.0, -load - weight) / int(pad["pile_count"])
                limit = PILE_TENSION_SHARE * float(pad["pile_safe_load_kn"])
                return {**row, "pile_tension_kn": round(tension, 3), "pile_tension_limit_kn": round(limit, 3),
                        "pile_tension_status": "ASSUMED", "passed": tension <= limit}
            return {**row, "passed": load + weight >= 0}

        def deep_enough(labels: list[str], build: Callable[..., dict[str, Any]]) -> dict[str, Any]:
            """The pad of ``build``, made deeper until it anchors the starter bars of its columns."""
            pad = build()
            for _ in range(4):
                need = max(least_pad_depth_m(
                    column=base_columns[label], design=base_designs[label], pad=pad, side=pedestal_sides[label],
                    factored_pu_kn=column_evals[label]["governing_uls"]["p_kn"],
                    factored_min_kn=column_evals[label]["governing_uls_uplift"]["p_kn"],
                    material=profile["materials"], covers=profile["covers_mm"]) for label in labels)
                if float(pad["depth_m"]) >= need - 1e-9:
                    break
                pad = build(min_depth_m=need)
            return pad

        def size_foundations(tops_m: dict[str, float]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            """Size every support for its own level, then combine the pads that overlap."""
            pads: list[dict[str, Any]] = []
            for idx, rx in enumerate(framing["column_reactions"], start=1):
                label = rx["column_label"]
                gov_sls, gov_uls = (column_evals[label][key] for key in ("governing_sls", "governing_uls"))
                shared = {
                    "column_label": label, "grid_ref": rx["grid_ref"], "x_m": rx["x_m"], "y_m": rx["y_m"],
                    "col_c1_m": float(base_columns[label]["section_width_m"]), "col_c2_m": float(base_columns[label]["section_depth_m"]),
                    "service_p_kn": gov_sls["p_kn"], "service_mx_knm": gov_sls["mx_knm"], "service_my_knm": gov_sls["my_knm"],
                    "factored_pu_kn": gov_uls["p_kn"], "factored_mux_knm": gov_uls["mx_knm"],
                    "factored_muy_knm": gov_uls["my_knm"], "profile": profile,
                    "cover_height_m": underside_m - tops_m[label], "pedestal_m": pedestal_sides[label],
                }
                if use_pile_cap:
                    pads.append(deep_enough([label], partial(design_pile_cap_aci318, cap_code=f"PC{idx}", **shared)))
                    continue
                kept: dict[str, Any] | None = None
                for extra in range(21):
                    pad = deep_enough([label], partial(
                        design_isolated_footing_aci318, footing_code=f"F{idx}", column_position=rx["position_role"],
                        governing_sls_id=gov_sls["combo_id"], governing_uls_id=gov_uls["combo_id"],
                        min_width_m=round(1.0 + 0.1 * extra, 3), **shared))
                    # A light column needs a pad heavy enough to stay down in the least service case. A deep pad for
                    # hooked starters may also need more width to anchor its own bars.
                    if hold_down(pad, [label], tops_m)["passed"]:
                        kept = kept or pad
                        if pad["passed"]:
                            kept = pad
                            break
                pads.append(kept or pad)
            # Auto-trigger Combined Footing if isolated pads overlap or mode == "combined"
            found = [] if use_pile_cap else detect_overlapping_isolated_pads(pads)
            if not use_pile_cap and (fnd_mode == "combined" or (fnd_mode == "auto" and found)):
                pads = _combine_foundations(
                    pads, found, force=fnd_mode == "combined", column_sections_m=column_sides, tops_m=tops_m,
                    underside_m=underside_m, pedestals_m=pedestal_sides, profile=profile, column_evals=column_evals,
                    deep_enough=deep_enough,
                )
            return pads, found

        # A deeper pad carries more fill and may widen under another beam. Levels only go down, so this settles.
        tops = {label: default_top_m(underside_m) for label in column_sides}
        for _ in range(12):
            foundations, overlap_findings = size_foundations(tops)
            moved = False
            for pad in foundations:
                labels = pad.get("member_column_labels") or [pad["column_label"]]
                need, beam = required_top_m(pad, grade_beams, underside_m)
                top = min(need, *(tops[label] for label in labels))
                moved = moved or any(top < tops[label] - 1e-9 for label in labels)
                tops.update(dict.fromkeys(labels, top))
                pad.update(top_z_m=top, top_level_status=LEVEL_STATUS,
                           top_level_basis=f"below grade beam {beam['beam_code']}" if beam else "default founding depth")
            if not moved:
                break
        else:
            raise RuntimeError("Civil V2 founding levels did not settle")
        for pad in foundations:
            labels = pad.get("member_column_labels") or [pad["column_label"]]
            pad["pedestals"] = [design_pedestal(
                label=label, column=base_columns[label], design=base_designs[label], pad=pad, underside_m=underside_m,
                side=pedestal_sides[label], factored_pu_kn=column_evals[label]["governing_uls"]["p_kn"],
                factored_min_kn=column_evals[label]["governing_uls_uplift"]["p_kn"], material=profile["materials"], covers=profile["covers_mm"],
                # The grade beam hooks reach into the pedestal head, so its ties keep the pitch of the column.
                **({"tie_pitch_mm": min(TIE_PITCH_MM, base_designs[label]["tie_spacing_mm"])} if hook_rule else {}))
                for label in labels]
            pad["hold_down"] = hold_down(pad, labels, tops)
            pad["passed"] = pad["passed"] and pad["hold_down"]["passed"]
            for post in pad["pedestals"]:
                rows = [(row, case["p_kn"]) for row, case in zip(
                    lateral["foot_cases"].get(post["column_label"], []), _foot_cases(
                        lateral["foot_cases"].get(post["column_label"], []), reactions[post["column_label"]]), strict=True)
                    if row["limit_state"] == "ULS"]
                worst = max(((row["mx_knm"] + row["my_knm"], moment_strength_knm(
                    round(1000 * post["side_m"]), post["bar_count"], post["bar_diameter_mm"], axial, profile["materials"],
                    post["earth_cover_mm"] - post["tie_diameter_mm"], post["tie_diameter_mm"]), row["combo_id"]) for row, axial in rows),
                    key=lambda found: found[0] / max(found[1], 1e-9), default=None)
                if worst is not None:
                    post["lateral"] = {"combo_id": worst[2], "mu_knm": round(worst[0], 3), "phi_mn_knm": round(worst[1], 3),
                                       "passed": worst[0] <= worst[1]}
                    post["checks"]["lateral"] = post["lateral"]["passed"]
                    post["passed"] = all(post["checks"].values())
        return foundations, overlap_findings

    # A larger column shortens its beams, adds weight and attracts lateral force, so the frame, its members and the
    # wind and seismic forces settle together. Sections and beam demands never shrink, which bounds the loop.
    sections: dict[tuple[str, int], tuple[float, float]] = {}
    beam_demand: dict[str, dict[str, Any]] = {}
    beam_depth: dict[str, int] = {}
    hook_rule = "edge_hook_rule" in profile["framing_policy"]
    hook_room: dict[str, tuple[int, bool]] = {}
    least_sides: dict[str, tuple[int, int]] = {}
    hook_bars: dict[str, int] = {}
    first_depth: dict[str, int] = {}
    deeper_arms: dict[str, float] = {}
    grow: frozenset[str] = frozenset()
    help_rounds = 0
    deepest: dict[str, int] = {}
    for _ in range(120):
        updated_geometry = deepcopy(architecture_geometry)
        anc = updated_geometry.setdefault("ancillary_geometry", {})
        hip_frame.clear()
        framing = build_multi_storey_framing_and_load_path(
            architecture_geometry=architecture_geometry,
            profile=profile,
            equipment_loads=equipment,
            roof_total_dead_kn=roof_total_dead_kn,
            roof_total_live_kn=roof_total_live_kn,
            roof_wind_down_kn=roof_wind_down_kn,
            roof_wind_uplift_kn=roof_wind_uplift_kn,
            prepare_roof=prepare_roof if prepare_draft_frame else None,
            roof_supports=roof_supports,
            column_sections_m=sections,
            beam_lateral=(demands := {key: {**row, **({"min_depth_mm": beam_depth[key]} if key in beam_depth else {}),
                                **({"max_depth_mm": deepest[key]} if key in deepest else {})}
                          for key, row in beam_demand.items()}),
            hook_room=hook_room,
        )
        deepest = deepest_beams_mm(framing["beams"], architecture_geometry)
        arms = pad_arms(framing)
        lateral = analyse_lateral(framing=framing, profile=profile, combinations=combos, geometry=updated_geometry,
                                  wind_kpa=float(roof_wind_pressure_kn_m2 or 0.0), pad_arms_m=arms)
        column_designs = design_columns(framing, combos, profile, architecture_geometry, lateral=lateral, grow=grow,
                                        least=least_sides, hook_bar_mm=hook_bars)
        chosen = {(row["stack_id"], row["floor_number"]): (row["width_mm"] / 1000, row["depth_mm"] / 1000)
                  for row in column_designs}
        settled = all(chosen[c["stack_id"], c["floor_number"]] == (c["section_width_m"], c["section_depth_m"]) for c in framing["columns"])
        for beam_id, demand in lateral["beam_demand"].items():
            known = beam_demand.get(beam_id, {})
            largest = {**demand, **{key: max(value, known.get(key, 0.0)) for key, value in demand.items() if key != "seismic"}}
            if largest != known:
                beam_demand[beam_id], settled = largest, False
        sections = chosen
        rings = (anc.get("roof_structure_v2") or {}).get("ring_beams") or []
        if hook_rule and _hook_requests(framing, column_designs, profile, demands, hook_room, least_sides, hook_bars, rings):
            settled = False
        if not settled:
            grow = frozenset()
            continue
        joints = joint_checks(framing, framing["beam_designs"], profile["materials"]) if lateral["record"]["seismic"].get("applied") else []
        stiffer, stuck = _stiffer_beams(framing, lateral["record"], joints, first_depth, deepest)
        wanted = frozenset(lateral["grow"] | stuck)
        # Ask for one larger section where the sway or a joint fails. A column that cannot grow stays marked as failed.
        if stiffer or (wanted and wanted != grow):
            beam_depth.update(stiffer)
            grow = wanted
            continue
        # Larger neighbours take a part of the sway from a column that the plan keeps slender.
        helpers = columns_to_help(column_designs)
        if helpers and help_rounds < MAX_HELP_ROUNDS:
            help_rounds += 1
            grow = helpers
            continue
        # A pad deeper than assumed lengthens the arm of the base shear, so the frame is solved again.
        foundations, overlap_findings = place_foundations(framing, column_designs, lateral)
        feet = {str(c["column_label"]): c for c in framing["columns"] if c["floor_number"] == ground_number}
        actual = {str(feet[label]["stack_id"]): round(float(feet[label]["z_bottom_m"]) - pad["top_z_m"] + pad["depth_m"], 4)
                  for pad in foundations for label in pad.get("member_column_labels") or [pad["column_label"]]}
        deeper = {stack: arm for stack, arm in actual.items() if arm > arms[stack] + 0.01}
        if not deeper:
            break
        deeper_arms.update(deeper)
    else:
        raise RuntimeError("Civil V2 column sections did not settle")
    roof_distribution = framing["roof_distribution"]
    member_roof = roof_distribution["method"] == MEMBER_ROOF_METHOD

    # ── Slab & Beam RC checks ─────────────────────────────────────────────
    slab_designs = design_slabs_for_bays(
        [design_rc_slab_panel(p, profile) for p in framing["slab_panels"]], framing, updated_geometry, profile)
    for slab, panel in zip(slab_designs, framing["slab_panels"], strict=True):
        if panel.get("vertices_m"):
            slab["vertices_m"] = panel["vertices_m"]
    beam_designs = framing["beam_designs"]

    # ── Canonical Rebar & Net Concrete Takeoff ────────────────────────────
    if "reinforcement_details" in civil_spec:
        from .rc_slab_and_beam import bind_reinforcement_details

        bind_reinforcement_details(
            civil_spec["reinforcement_details"], beam_designs, slab_designs, profile["covers_mm"]
        )
    record = lateral["record"]
    if lateral["column_cases"]:
        record["joints"] = joints
        # The factors and the axial force at each pad, so that any reader can rebuild the load of a lateral case.
        record["foot_axial"] = {
            "cases": [{"combo_id": row["combo_id"], "limit_state": row["limit_state"], "factors": row["vertical"]}
                      for row in next(iter(lateral["foot_cases"].values()), [])],
            "p_kn": {label: [row["p_lateral_kn"] for row in rows] for label, rows in lateral["foot_cases"].items()}}
        record["sliding"] = sliding_check(record, framing["column_reactions"], foundations, use_pile_cap)
        if record["seismic"].get("design_category") in {"ค", "ง"}:
            record["tie_beams"] = tie_beam_checks(framing, beam_designs, column_designs, record["seismic"]["sds_g"], profile["materials"])
        record["failed"] = [
            *(f"เสา {row['column_label']}" for row in column_designs if not row["passed"]),
            *(f"คาน {row['beam_code']}" for row in beam_designs if not row["passed"]),
            *(f"จุดต่อ {row['column_label']} แกน {row['axis']}" for row in joints if not row["passed"]),
            *(f"คานยึด {row['beam_code']}" for row in record.get("tie_beams", []) if not row["passed"]),
            *(f"ฐาน {pad['footing_code']}" for pad in foundations if not pad["passed"] or not all(p["passed"] for p in pad["pedestals"])),
            *(f"การเซชั้น {row['storey']} แกน {row['axis']}" for row in record["storeys"] if row.get("passed") is False),
            *(["การไถลของฐานราก"] if record["sliding"]["passed"] is False else []),
        ]
        record.update(lateral_verdict(record))
        tight = sorted({str(row["column_label"]).split("-F")[0] for row in column_designs if row.get("blocked_by_plan")})
        if tight:
            record["gaps"].append(f"เสา {', '.join(tight)} ต้องหนากว่านี้ แต่ติดที่จอดรถหรือช่องเปิด "
                                  "ต้องเลื่อนแนวเสาออกหรือเพิ่มเสา แล้วคำนวณใหม่")
        if record["sliding"]["passed"] is None:
            record["gaps"].append("แรงเฉือนที่ฐานต้องใช้กำลังรับแรงด้านข้างของเสาเข็ม วิศวกรต้องยืนยันจากข้อมูลเสาเข็ม")
    takeoff = build_canonical_rebar_and_concrete_takeoff(
        framing=framing,
        slab_designs=slab_designs,
        beam_designs=beam_designs,
        foundations=foundations,
        profile=profile,
        column_designs=column_designs,
        panel_areas=panel_areas(framing, updated_geometry),
    )

    # ── Build updated copy of unlocked architecture_geometry for CAD/3D ──
    anc["structural_grids_v2"] = framing["grids"]
    anc["columns_v2"] = framing["columns"]
    anc["beams_v2"] = framing["beams"]
    anc["foundations_v2"] = foundations
    if anc.get("roof_structure_v2"):
        # The ring beams take the numbers of the floor beams below them, which exist only now.
        from app.services.calculators.roof_structure import plan_roof_structure

        numbered = plan_roof_structure(
            updated_geometry, hip_frame.get("frame"), roof_distribution["gravity_policy_kn_m2"], profile)
        if numbered is None or numbered["column_dead_kn"] != anc["roof_structure_v2"]["column_dead_kn"]:
            raise RuntimeError("Civil V2 roof structure did not settle")
        anc["roof_structure_v2"] = numbered

    # A result stays outside the shaft. The frozen floor plates and the electrical basis hash that source row.
    stair_rows = []
    for plan in framing["stair_frames"]:
        designs = plan["designs"]
        stair_rows.append({
            "shaft_id": str(anc["stair_shafts"][plan["shaft_index"]].get("id")),
            "status": plan["status"], "beam_codes": plan["beams"], "posts": plan["posts"], "gaps": plan["gaps"],
            "waist_mm": max((d["waist_mm"] for d in designs), default=None),
            "landing_mm": max((d["landing_mm"] for d in designs), default=None),
            "bars": sorted({f"DB{d['bar_diameter_mm']}@{d['bar_spacing_mm']}" for d in designs}),
            "concrete_m3": round(sum(d["concrete_m3"] for d in designs), 4),
            "passed": bool(designs) and not plan["gaps"] and all(d["passed"] for d in designs),
        })
    if stair_rows:
        anc["stair_structures_v2"] = stair_rows
    guards = plan_guards(updated_geometry, float(roof_wind_pressure_kn_m2 or 0.0), profile["materials"])
    if guards:
        anc["guards_v2"] = guards

    payload: dict[str, Any] = {
        "schema": "scaffold.civil_v2_bundle/1",
        "method_version": CIVIL_METHOD_VERSION_V2,
        "profile": profile,
        "equipment_loads": equipment,
        "load_combinations_v2": combos,
        "roof_gravity_basis": roof_gravity,
        "load_path_scope": {
            "status": "PRELIMINARY",
            "column_reaction_method": (
                "roof member bearings and floor tributary distribution" if member_roof
                else "gravity tributary distribution"
            ),
            "beam_self_weight": {
                "basis": "selected section x clear span x concrete unit weight",
                "unverified_span_estimate_ids": [
                    b["beam_id"] for b in beam_designs if not b["passed"]
                ],
            },
            "roof_member_reactions": roof_distribution["member_reactions"],
            "whole_building_lateral_and_foundation_moments": "PRELIMINARY" if lateral["column_cases"] else "NEEDS_EVIDENCE",
        },
        "lateral_analysis": record,
        "framing": {
            "rule": framing["rule"],
            "x_axes_m": framing["x_axes_m"],
            "y_axes_m": framing["y_axes_m"],
            **({"axis_moves": framing["axis_moves"]} if framing.get("axis_moves") else {}),
            "column_count_floor1": sum(1 for c in framing["columns"] if c["floor_number"] == 1),
            "column_count_total": len(framing["columns"]),
            "beam_count": len(framing["beams"]),
            "slab_panel_count": len(framing["slab_panels"]),
            "slab_on_ground_totals_kn": framing["slab_on_ground_totals_kn"],
            "equilibrium": framing["equilibrium"],
            "column_reactions": framing["column_reactions"],
            "roof_distribution": roof_distribution,
            "room_loads": framing["room_loads"],
            **({"stair_frames": framing["stair_frames"], "stair_loads": framing["stair_loads"]} if framing["stair_frames"] else {}),
        },
        "slab_designs": slab_designs,
        "beam_designs": beam_designs,
        "column_designs": column_designs,
        "detailing": {"basis": DETAILING_BASIS, "bars": detailing_schedule(
            profile["materials"], {int(r["size_mm"]) for r in takeoff["rebar_rows"] if r["grade"] == profile["materials"]["main_rebar_grade"]})},
        **({"guards": {"basis": GUARD_BASIS, "rows": guards}} if guards else {}),
        "foundations": foundations,
        "foundation_overlap_findings": overlap_findings,
        "foundation_layout_conflicts": detect_overlapping_isolated_pads(foundations) if not use_pile_cap else [],
        "combined_foundation_status": (
            "PRELIMINARY" if any(f["foundation_type"] == "combined" for f in foundations)
            else "NEEDS_EVIDENCE" if fnd_mode == "combined" else "NOT_REQUESTED"
        ),
        "rebar_takeoff": takeoff,
    }
    if "support_transfer" in framing:
        payload["load_path_scope"]["support_transfer"] = framing["support_transfer"]["status"]
        payload["framing"]["support_transfer"] = framing["support_transfer"]
    # roof_draft_design imports the Civil V2 section catalogue during package startup.
    from app.services.calculators.roof_draft_design import build_roof_purlin_check

    if "roof_frame" in framing:
        payload["roof_frame_sha256"] = framing["roof_frame"]["sha256"]
    payload["roof_purlin_check_version"] = 2
    payload["roof_purlin_check"] = build_roof_purlin_check(payload, updated_geometry)
    payload = plain_zeros(payload)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    payload["bundle_hash"] = hashlib.sha256(encoded).hexdigest()

    result: dict[str, Any] = plain_zeros({
        "civil_v2": payload,
        "updated_geometry": updated_geometry,
        "roof_frame": framing.get("roof_frame"),
    })
    return result
