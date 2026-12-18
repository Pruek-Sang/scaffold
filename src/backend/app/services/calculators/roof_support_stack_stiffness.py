"""Condensed elastic column-stack trial using actual source geometry.

The roof and local contact solver remain unchanged in their resistance
methods. This is a gross, unbraced, fixed-base linear sensitivity model,
not cracked RC design, floor-system bracing or foundation verification.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

import numpy as np

SCHEMA = "scaffold.roof_gross_column_stack/1"
COUPLED_SCHEMA = "scaffold.roof_coupled_plate_contacts/3"
FLOOR_TRANSFER_SCHEMA = "scaffold.roof_column_floor_transfer/1"
# Conversion from [mm, 100*rad] port motions to [m, rad].
PORT_TRANSFORM = np.array([.001, .001, .001, .01, .01, .01])
AXES = ("FX", "FY", "FZ", "MX", "MY", "MZ")
DOFS = ("DX", "DY", "DZ", "RX", "RY", "RZ")


def fail(message: str) -> None:
    raise ValueError("ROOF_SUPPORT_STACK: " + message)


def finite(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        fail("finite " + label + " required")
    return float(value)


def _validate_floor_transfer(source: Any) -> None:
    if (not isinstance(source, dict)
            or set(source) != {"schema", "basis_ref", "combinations_sha256", "factored_wrenches_by_case"}
            or source["schema"] != FLOOR_TRANSFER_SCHEMA
            or not isinstance(source["basis_ref"], str) or not source["basis_ref"].strip()
            or not isinstance(source["combinations_sha256"], str) or len(source["combinations_sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in source["combinations_sha256"])):
        fail("explicit independent floor actions and combination fingerprint required")
    cases = source["factored_wrenches_by_case"]
    if not isinstance(cases, dict) or not cases:
        fail("factored floor action inventory required")
    for case, actions in cases.items():
        if not isinstance(case, str) or not case or not isinstance(actions, dict) or not actions:
            fail("named floor action combinations and column inventory required")
        for column, values in actions.items():
            if not isinstance(column, str) or not column or not isinstance(values, list) or len(values) != 6:
                fail("six floor action components at an actual column bottom required")
            for value in values:
                finite(value, "floor action in kN or kN m")


def validate_stack_basis(source: Any) -> dict[str, Any]:
    fields = {"schema", "basis_ref", "foundation_assumption", "base_z_mm",
              "elastic_modulus_mpa", "poisson_ratio", "unit_weight_kn_m3", "square_torsion_factor"}
    if isinstance(source, dict) and "floor_transfer" in source:
        fields.add("floor_transfer")
        _validate_floor_transfer(source["floor_transfer"])
    if isinstance(source, dict) and "rc_section_screen" in source:
        fields.add("rc_section_screen")
        rc = source["rc_section_screen"]
        rc_fields = {"schema","basis_ref","alpha_cc","gamma_c","gamma_s"}
        if isinstance(rc,dict) and "cage_search" in rc:
            from app.services.calculators.roof_rc_stack_design import validate_policy

            rc_fields.add("cage_search")
            validate_policy(rc["cage_search"])
        if (not isinstance(rc,dict) or set(rc) != rc_fields
                or rc["schema"] != "scaffold.lapin_rc_upper_midsection_screen/1"
                or not isinstance(rc["basis_ref"],str) or not rc["basis_ref"].strip()
                or not .8 <= finite(rc["alpha_cc"],"alpha_cc") <= 1.
                or not 1.5 <= finite(rc["gamma_c"],"gamma_c") <= 3.
                or not 1.15 <= finite(rc["gamma_s"],"gamma_s") <= 2.):
            fail("explicit Lapin reference section screening basis required")
    if (not isinstance(source, dict) or set(source) != fields or source["schema"] != SCHEMA
            or source["foundation_assumption"] != "unbraced_fixed_base_trial"
            or not isinstance(source["basis_ref"], str) or not source["basis_ref"].strip()):
        fail("explicit gross-column trial and fixed-base assumption required")
    finite(source["base_z_mm"], "base elevation")
    if (not 0. < finite(source["elastic_modulus_mpa"], "modulus") <= 100000.
            or not 0. <= finite(source["poisson_ratio"], "Poisson ratio") < .5
            or not 0. < finite(source["unit_weight_kn_m3"], "unit weight") <= 40.
            or not 0. < finite(source["square_torsion_factor"], "torsion factor") <= 1./6.):
        fail("column material or torsion outside declared gross elastic domain")
    result: dict[str, Any] = deepcopy(source)
    return result


def column_stacks(source: Any, supports: list[dict[str, Any]], composition: dict[str, Any]) -> dict[str, Any]:
    """Recover actual contiguous centred square stacks; no virtual column."""
    basis = validate_stack_basis(source)
    floor_rows = composition.get("floors", [])
    column_rows = composition.get("columns", [])
    floors = {str(row["floor_id"]): finite(row["level_z_mm"], "floor elevation") for row in floor_rows}
    columns = {str(row["id"]): row for row in column_rows}
    if len(floors) != len(floor_rows) or len(columns) != len(column_rows):
        fail("ambiguous frozen floor or column inventory")
    used: set[str] = set()
    stacks = {}
    for support in sorted(supports, key=lambda row: row["id"]):
        bid, cid = str(support["id"]), str(support["column_id"])
        chain: list[dict[str, Any]] = []
        while True:
            if cid not in columns or cid in used or len(chain) >= 4:
                fail("missing, shared or excessive actual aligned column stack")
            c = columns[cid]
            floor_id = str(c["floor_id"])
            if floor_id not in floors:
                fail("actual column floor unavailable")
            z = floors[floor_id]
            x, y, width, depth, height = [
                finite(c[key], key) for key in ("x_mm", "y_mm", "width_mm", "depth_mm", "height_mm")]
            if width != depth or not 100. <= width <= 1200. or not 100. <= height <= 10000.:
                fail("bounded square gross column geometry required")
            row = {"column_id": cid, "floor_id": floor_id, "point_mm": [x, y, z],
                   "width_mm": width, "depth_mm": depth, "height_mm": height}
            if chain and (chain[-1]["point_mm"][:2] != [x, y]
                          or not math.isclose(z+height, chain[-1]["point_mm"][2], rel_tol=0., abs_tol=1e-6)):
                fail("column stack has offset or gap")
            chain.append(row)
            used.add(cid)
            if math.isclose(z, basis["base_z_mm"], rel_tol=0., abs_tol=1e-6):
                break
            if z < basis["base_z_mm"]:
                fail("column stack extends below declared foundation")
            candidates = []
            for key, c2 in columns.items():
                if key in used or c2["x_mm"] != x or c2["y_mm"] != y:
                    continue
                lo = floors.get(str(c2["floor_id"]))
                if lo is not None and math.isclose(lo+finite(c2["height_mm"], "height"), z,
                                                   rel_tol=0., abs_tol=1e-6):
                    candidates.append(key)
            if len(candidates) != 1:
                fail("one actual contiguous lower column required at every level")
            cid = candidates[0]
        stacks[bid] = chain
    return stacks


def bind_column_stacks(coupling: dict[str, Any], supports: list[dict[str, Any]],
                       composition: dict[str, Any]) -> dict[str, Any]:
    if (set(coupling) != {"schema", "basis_ref", "support_stack"}
            or coupling["schema"] != COUPLED_SCHEMA):
        fail("complete column-stack coupling source required")
    basis = coupling["support_stack"]
    stacks = column_stacks(basis, supports, composition)
    if "floor_transfer" in basis:
        transitions = {row["column_id"] for chain in stacks.values() for row in chain[:-1]}
        if any(set(actions) != transitions for actions in basis["floor_transfer"]["factored_wrenches_by_case"].values()):
            fail("floor actions must cover the exact internal column transition inventory")
    return {**deepcopy(coupling), "column_stacks": stacks}


class SupportStack:
    """One actual gross column chain; independent public-engine replay."""
    def __init__(self, basis: dict[str, Any], chain: list[dict[str, Any]],
                 plate: Any, top_mm: list[float]):
        from Pynite import Analysis, FEModel3D

        self.basis = validate_stack_basis(basis)
        self.chain = deepcopy(chain)
        self.top_mm = np.asarray(top_mm, dtype=float)
        expected = np.asarray(chain[0]["point_mm"], dtype=float)
        expected[2] += chain[0]["height_mm"]
        if not np.allclose(self.top_mm, expected, rtol=0., atol=1e-6):
            fail("column head must coincide with actual plate top")
        e = self.basis["elastic_modulus_mpa"]*1000.
        nu = self.basis["poisson_ratio"]
        rho = self.basis["unit_weight_kn_m3"]
        model = FEModel3D()
        model.add_node("TOP", *(self.top_mm/1000.))
        self.elements = []
        self.weight_kn = 0.
        previous = "TOP"
        for i, row in enumerate(chain):
            name, bottom = f"C{i}", f"B{i}"
            model.add_node(bottom, *(np.asarray(row["point_mm"])/1000.))
            b = row["width_mm"]/1000.
            model.add_material(name, e, e/(2*(1+nu)), nu, rho)
            model.add_section(name, b*b, b**4/12., b**4/12., self.basis["square_torsion_factor"]*b**4)
            model.add_member(name, previous, bottom, name, name)
            element = model.members[name]
            if not math.isclose(element.L(), row["height_mm"]/1000., rel_tol=0., abs_tol=1e-9):
                fail("actual column length differs from solver geometry")
            model.add_member_dist_load(name, "FZ", -rho*b*b, -rho*b*b, case="RC_WEIGHT")
            self.weight_kn += rho*b*b*element.L()
            if i == 0:
                # Deduct replaced concrete mass at its actual depth. Gross
                # section stiffness deliberately remains a trial hypothesis.
                area = (2*plate.half/1000.)**2
                depth = plate.thickness/1000.
                if area > b*b or not 0. < depth < element.L():
                    fail("embedded plate recess outside gross head")
                model.add_member_dist_load(name, "FZ", rho*area, rho*area,
                                           x1=0., x2=depth, case="RC_WEIGHT")
                self.weight_kn -= rho*area*depth
            self.elements.append(name)
            previous = bottom
        self.base = previous
        model.def_support(previous, **{"support_"+d: True for d in DOFS})
        model.add_load_combo("RC_WEIGHT", {"RC_WEIGHT": 1.})
        model.analyze_linear(log=False, check_stability=True)
        free, _, _ = Analysis._partition_D(model)
        k = model.Ke("RC_WEIGHT", False, True, True).tocsr()
        ports = [free.index(6*model.nodes["TOP"].ID+j) for j in range(6)]
        loads = np.zeros((len(free), 6))
        loads[ports, :] = np.eye(6)
        influence = np.linalg.solve(k[free][:, free].toarray(), loads)
        compliance = influence[ports, :]
        scaled = compliance / PORT_TRANSFORM[:, None] / PORT_TRANSFORM[None, :] / 1e6
        if not np.allclose(scaled, scaled.T, rtol=1e-8, atol=1e-10):
            fail("gross stack compliance is not symmetric")
        scaled = (scaled+scaled.T)/2.
        if not np.isfinite(scaled).all() or np.linalg.eigvalsh(scaled)[0] <= 0.:
            fail("gross stack compliance is not positive definite")
        self.stiffness = np.linalg.inv(scaled)
        self.stiffness = (self.stiffness+self.stiffness.T)/2.
        self.weight_motion = np.array([getattr(model.nodes["TOP"], d)["RC_WEIGHT"] for d in DOFS])
        self.weight_equivalent = self.stiffness @ (self.weight_motion/PORT_TRANSFORM)
        self.model = model
        self.transitions = {row["column_id"]: f"B{i}" for i, row in enumerate(chain[:-1])}
        self.floor_influence = {
            cid: influence[[free.index(6*model.nodes[node].ID+j) for j in range(6)], :].T
            for cid, node in self.transitions.items()
        } if "floor_transfer" in self.basis else {}

    def validate_floor_cases(self, combinations: dict[str, Any]) -> None:
        from app.services.calculators.roof_multiport_reanalysis import digest

        declared = self.basis.get("floor_transfer")
        if declared is not None and (declared["combinations_sha256"] != digest(combinations)
                                     or declared["factored_wrenches_by_case"].keys() != combinations.keys()):
            fail("floor actions differ from the actual load combination inventory or factors")

    def _floor_actions(self, case: str) -> dict[str, list[float]]:
        if "floor_transfer" not in self.basis:
            return {}
        rows = self.basis["floor_transfer"]["factored_wrenches_by_case"][case]
        return {cid: rows[cid] for cid in self.transitions}

    def floor_equivalent(self, case: str) -> np.ndarray:
        """Condense already factored loads at internal joints to the top port."""
        top_motion = sum((self.floor_influence[cid] @ values for cid, values in self._floor_actions(case).items()),
                         np.zeros(6))
        return np.asarray(self.stiffness @ (top_motion / PORT_TRANSFORM))

    def replay(self, action: np.ndarray, factor: float, expected_motion: np.ndarray, *,
               case: str = "") -> dict[str, Any]:
        """Independently solve actual stack with recovered plate-bottom action."""
        model = self.model
        key = "REPLAY_" + str(len(model.load_combos))
        for axis, value in zip(AXES, action, strict=True):
            if value:
                model.add_node_load("TOP", axis, float(value), case=key)
        floor_actions = self._floor_actions(case)
        for cid, values in floor_actions.items():
            for axis, value in zip(AXES, values, strict=True):
                if value:
                    model.add_node_load(self.transitions[cid], axis, float(value), case=key)
        model.add_load_combo(key, {key: 1., "RC_WEIGHT": factor})
        model.analyze_linear(log=False, check_stability=True)
        top_motion = np.array([getattr(model.nodes["TOP"], d)[key] for d in DOFS])
        if not np.allclose(top_motion, expected_motion, rtol=1e-7, atol=1e-9):
            fail("independent column replay differs from coupled displacement")
        base = model.nodes[self.base]
        reaction = np.array([getattr(base, "Rxn"+axis)[key] for axis in AXES])
        arm = self.top_mm/1000.-np.array([base.X, base.Y, base.Z])
        applied = np.r_[action[:3]+[0., 0., -self.weight_kn*factor],
                        action[3:]+np.cross(arm, action[:3])]
        floor_resultant = np.zeros(6)
        for cid, values in floor_actions.items():
            node = model.nodes[self.transitions[cid]]
            offset = [node.X-base.X, node.Y-base.Y, node.Z-base.Z]
            force, moment = np.split(np.asarray(values, dtype=float), 2)
            floor_resultant += np.r_[force, moment + np.cross(offset, force)]
        if floor_actions:
            applied += floor_resultant
        if not np.allclose(applied+reaction, 0., rtol=0., atol=2e-6):
            fail("column stack force/moment equilibrium failed")
        rows = []
        for name, row in zip(self.elements, self.chain, strict=True):
            element, = model.members[name].sub_members.values()
            ends = element.F(key).reshape(2,6)
            record = {"column_id":row["column_id"],
                      "end_forces_on_member_kn_knm":ends.tolist()}
            if "rc_section_screen" in self.basis:
                # Axial sign of PyNite's internal field is compression positive
                # on the vertical top-to-bottom element. With no transverse
                # distributed forces, global section moments vary linearly.
                record["midsection_actions"] = {
                    "depth_from_head_mm":row["height_mm"]/2,
                    "compression_positive_kn":float(element.axial(element.L()/2,key)),
                    "global_moments_knm":((ends[0,3:]-ends[1,3:])/2).tolist(),
                    "global_shears_kn":ends[0,:2].tolist()}
            rows.append(record)
        return {"top_action_kn_knm": action.tolist(), "top_motion_m_rad": top_motion.tolist(),
                "base_point_mm": [base.X*1000., base.Y*1000., base.Z*1000.],
                "base_reaction_kn_knm": reaction.tolist(),
                "net_concrete_self_weight_kn": self.weight_kn, "weight_factor": factor,
                **({"floor_transfer": {"wrenches_by_column_bottom": floor_actions,
                                       "resultant_about_base_kn_knm": floor_resultant.tolist()}}
                   if floor_actions else {}),
                "equilibrium_residual_kn_knm": (applied+reaction).tolist(), "columns": rows}


def build_stacks(coupling: dict[str, Any], supports: list[dict[str, Any]], composition: dict[str, Any],
                 contacts: list[tuple[str, Any, str]], binding: dict[str, Any],
                 top_points: dict[str, list[float]]) -> list[SupportStack]:
    source = {k: v for k, v in coupling.items() if k != "column_stacks"}
    expected = bind_column_stacks(source, supports, composition)
    if expected != coupling:
        fail("frozen column stack differs from actual floor/column geometry")
    bids = {row["support_node_id"]: bid for bid, row in binding.items()}
    result = []
    for name, plate, _ in contacts:
        bid = bids[name]
        result.append(SupportStack(coupling["support_stack"], coupling["column_stacks"][bid],
                                   plate, top_points[bid]))
    return result


def coupled_series_displacements(plates: list[Any], stiffness: np.ndarray, external: np.ndarray,
                                 weights: list[float], stacks: list[SupportStack], *, case: str):
    """Eliminate gross column DOFs; reuse the existing unilateral solver.

    Both relative local plate displacement and rigid substrate movement
    contribute to the roof port. Plate body gravity also acts on the
    substrate, while net column weight is solved within its own stack.
    """
    from scipy.linalg import block_diag

    from app.services.calculators.roof_embedded_plate_fem import (
        coupled_plate_displacements,
    )

    n = len(plates)
    if not n == len(stacks) == len(weights):
        fail("every coupled contact needs its actual stack")
    b = block_diag(*(stack.stiffness for stack in stacks))
    plate_weight = []
    for p, factor in zip(plates, weights, strict=True):
        action = p.rigid.T @ p.gravity
        action[3:] -= np.cross([0., 0., p.thickness], action[:3])
        plate_weight.append(action/np.array([1., 1., 1., 100., 100., 100.])*factor)
    g_plate = np.concatenate(plate_weight)
    g = g_plate + np.concatenate([s.weight_equivalent*w for s, w in zip(stacks, weights, strict=True)])
    if any(s.floor_influence for s in stacks):
        g += np.concatenate([s.floor_equivalent(case) for s in stacks])
    system = stiffness+b
    condensed = stiffness-stiffness@np.linalg.solve(system, stiffness)
    condensed = (condensed+condensed.T)/2.
    load = external-stiffness@np.linalg.solve(system, external+g)
    relative, iterations = coupled_plate_displacements(plates, condensed, load, weights)
    substrate = np.linalg.solve(system, external+g-stiffness@relative)
    total = relative+substrate
    actions = external-stiffness@total+g_plate
    if not np.allclose(b@substrate-g, external-stiffness@total, rtol=1e-7, atol=1e-4):
        fail("coupled stack port equilibrium failed")
    rows = []
    for i, stack in enumerate(stacks):
        sl = slice(6*i, 6*i+6)
        action = actions[sl]/(1e6*PORT_TRANSFORM)
        rows.append(stack.replay(action, weights[i], substrate[sl]*PORT_TRANSFORM, case=case))
    return total, relative, substrate, iterations, rows


def floor_resultant_about_global_origin(stack: dict[str, Any]) -> np.ndarray:
    """Shift the independently replayed floor action to the frame datum."""
    if "floor_transfer" not in stack:
        return np.zeros(6)
    floor = np.asarray(stack["floor_transfer"]["resultant_about_base_kn_knm"])
    moment = floor[3:] + np.cross(np.asarray(stack["base_point_mm"]) / 1000., floor[:3])
    return np.concatenate((floor[:3], moment))


def screen_upper_rc_sections(coupling: dict[str,Any], contacts: dict[str,Any],
                             bearing_nodes: dict[str,Any], basis: dict[str,Any]) -> dict[str,Any]:
    """Apply the Lapin section reference to actual upper cage midsections.

    Lower column cages are not supplied by the existing embedded-head fit.
    Missing steel, full-length anchorage, all other building loads and
    member/foundation checks stay open. This result can reject, never qualify.
    """
    from app.services.calculators.civil import lapin_rc_biaxial_screen

    rc = basis["rc_section_screen"]
    results = {}
    missing: list[str] = []
    if set(contacts) != set(coupling["column_stacks"]) or set(contacts) != set(bearing_nodes):
        fail("complete actual bearing inventory required for RC screen")
    for bid,chain in sorted(coupling["column_stacks"].items()):
        upper = chain[0]
        cid = upper["column_id"]
        missing.extend(c["column_id"] for c in chain[1:])
        calc = contacts[bid].get("anchor_contact_calculation",{})
        cb = calc.get("basis",{})
        geometry = cb.get("maximum_plate_thickness_geometry",{})
        bars = geometry.get("longitudinal_bars",[])
        if len(bars) != 4:
            fail("actual four-corner cage required for reference section screen")
        b,h,length = upper["width_mm"],upper["depth_mm"],upper["height_mm"]
        if geometry.get("column_mm") != [b,h,length] or b != h:
            fail("reference cage does not match actual column geometry")
        diameter = finite(bars[0]["diameter_mm"],"bar diameter")
        a = abs(finite(bars[0]["xy_mm"][0],"bar x"))
        if not 6. <= diameter <= 40. or not diameter/2 < a < b/2-diameter/2:
            fail("invalid actual corner bar geometry")
        points = {tuple(r["xy_mm"]) for r in bars}
        if points != {(x,y) for x in (-a,a) for y in (-a,a)} or any(
                r["diameter_mm"] != diameter or not r["top_depth_mm"] < length/2 < r["bottom_depth_mm"]
                for r in bars):
            fail("equal symmetric actual bars must cross section")
        material = cb["declaration"]
        fc,fy = material["concrete_fck_mpa"],material["reinforcement_fyk_mpa"]
        d2 = b/2-a
        area = math.pi*diameter**2
        cases = {}
        name = bearing_nodes[bid]["support_node_id"]
        for case,data in sorted(coupling["cases"].items()):
            replay = data["column_stack_replay"][name]["columns"]
            if [r["column_id"] for r in replay] != [r["column_id"] for r in chain]:
                fail("RC screen column inventory differs from actual replay")
            section = replay[0]["midsection_actions"]
            if section["depth_from_head_mm"] != length/2:
                fail("RC screen is not on the actual cage midsection")
            n = section["compression_positive_kn"]
            mx,my,_ = section["global_moments_knm"]
            cases[case] = lapin_rc_biaxial_screen(n,mx,my,b,h,d2,area,fc,fy,
                                                rc["alpha_cc"],rc["gamma_c"],rc["gamma_s"])
        results[cid] = {"bearing_id":bid,"section_depth_mm":length/2,"column_mm":[b,h,length],
                        "bar_diameter_mm":diameter,"bar_area_mm2":area,"bar_axis_cover_mm":d2,
                        "fck_mpa":fc,"fyk_mpa":fy,"combinations":cases}
    rows = [r for col in results.values() for r in col["combinations"].values()]
    return {"schema":rc["schema"],"basis":deepcopy(rc),"scope":"lapin_indicative_upper_midsection_only",
            "reference_commit":"210b8aa830241802bfc6f93d567abf461e2dbd43",
            "columns":results,"lower_columns_without_cages":sorted(missing),
            "within_reference_section_screen":all(r["within_reference_section_screen"] for r in rows),
            "unverified":["whole_member_strength_and_stability","other_building_actions",
                          "cracking_creep_and_second_order","shear_and_torsion","bar_development_and_splice",
                          "column_transition_and_foundation"],"capacity_approval":False}
