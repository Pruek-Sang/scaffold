"""Real elastic solver and analytic sources; no project/capacity certification."""
import hashlib
import json
import math
from copy import deepcopy

import pytest

from tests.unit.test_phase28i_roof_member_calculations import declared_source


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def source():
    plane, composition = declared_source()
    props = plane["properties"]
    props.pop("member_calculations")
    props["frame_analysis"] = {
        "schema": "scaffold.roof_frame_analysis/1", "roof_plane_id": plane["id"],
        "structure_layout_sha256": props["structure_bearings"]["structure_layout_sha256"],
        "bearing_source_sha256": digest(props["structure_bearings"]),
        "units": {"geometry": "mm", "forces": "kN", "line_loads": "kN/m", "modulus": "MPa"},
        "joint_model": "coincident_axes_rigid_not_connection_design",
        "basis_ref": "Independent analytic beam calibration, not a selected roof design",
        "members": [{"member_id": "M1", "material": "ANALYTIC-TIMBER", "E_mpa": 10000.,
                     "nu": .3, "density_kn_m3": 5., "material_basis_ref": "Analytic elastic material",
                     "section": {"kind": "solid_rectangle", "j_m4": .000001,
                                 "basis_ref": "Declared analytic torsion input; no torsion capacity claim"}}],
        "supports": [{"bearing_id": name, "restraints": dict(zip(
            ("DX", "DY", "DZ", "RX", "RY", "RZ"), flags, strict=True))}
            for name, flags in (("B1", (True, True, True, True, False, False)),
                                ("B2", (False, True, True, False, False, False)))],
        "load_cases": ["D", "W"],
        "member_loads": [
            {"id": "D1", "member_id": "M1", "case": "D", "direction": "FZ", "w1_kn_m": -2., "w2_kn_m": -2.},
            {"id": "W1", "member_id": "M1", "case": "W", "direction": "FZ", "w1_kn_m": 3., "w2_kn_m": 3.},
        ],
        "load_combinations": {"D": {"D": 1.}, "uplift": {"W": 1.}},
    }
    return plane, composition


def analyze(plane, composition):
    from app.services.calculators.roof_frame_analysis import (
        validate_roof_frame_analysis,
    )

    return validate_roof_frame_analysis(plane, composition)


def test_real_frame_solver_preserves_mm_geometry_and_uses_z_up_section_depth():
    plane, composition = source()
    before = deepcopy((plane, composition))
    report = analyze(plane, composition)
    assert (plane, composition) == before
    assert analyze(plane, composition) == report
    assert report["whole_roof_approval"] is False and report["capacity_approval"] is False
    assert report["engine_version"] == "3.2.1"
    assert report["schema"] == "scaffold.roof_frame_analysis_report/4"
    props = plane["properties"]
    bearings = props["structure_bearings"]["bearings"]
    nodes_by_id = {node["id"]: node for node in report["nodes"]}
    for bearing in bearings:
        binding = report["bearing_nodes"][bearing["id"]]
        assert binding["column_id"] == bearing["column_id"]
        assert binding["member_id"] == bearing["member_id"]
        assert nodes_by_id[binding["node_id"]]["reactions"]["D"][2] == pytest.approx(2)
        end, = report["member_on_joint_global_actions"][binding["node_id"]]
        assert end["member_id"] == binding["member_id"]
        assert end["combinations"]["D"] == pytest.approx([0., 0., -2., 0., 0., 0.], abs=1e-8)
        assert end["combinations"]["uplift"][2] == pytest.approx(3.)
    for version, omitted in ((1, {"bearing_contact_demands", "bearing_nodes"}), (2, {"bearing_contact_demands"}), (3, set())):
        legacy = {key: value for key, value in report.items() if key not in omitted | {"member_on_joint_global_actions"}}
        props["frame_analysis_report"] = {**legacy, "schema": f"scaffold.roof_frame_analysis_report/{version}"}
        assert analyze(plane, composition) == props["frame_analysis_report"]
    assert report["result_units"] == {"node_points": "mm", "translations": "m", "rotations": "rad",
                                      "forces": "kN", "moments": "kN*m", "section_area": "m2", "section_inertia": "m4"}
    row, = report["members"]
    assert row["member_id"] == "M1" and row["span_m"] == 2.
    assert row["section_depth_global"] == pytest.approx([0., 0., 1.], abs=1e-12)
    assert row["section"]["area_m2"] == pytest.approx(.02)
    assert row["section"]["iz_m4"] == pytest.approx(1/15000.)
    result = row["combinations"]["D"]
    assert max(map(abs, result["moment_z_knm"])) == pytest.approx(1.)
    assert max(map(abs, result["shear_y_kn"])) == pytest.approx(2.)
    assert result["midspan_local_displacement_m"][1] == pytest.approx(-.000625)
    assert row["combinations"]["uplift"]["midspan_local_displacement_m"][1] == pytest.approx(.0009375)
    assert sorted(node["point_mm"] for node in report["nodes"]) == [
        [1000., 1000., 2800.], [3000., 1000., 2800.]]
    assert [node["reactions"]["D"][2] for node in report["nodes"]] == pytest.approx([2., 2.])
    assert [node["reactions"]["uplift"][2] for node in report["nodes"]] == pytest.approx([-3., -3.])
    for case in ("D", "uplift"):
        assert report["equilibrium"][case]["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-9)
        assert report["equilibrium"][case]["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-9)


def test_fitted_joint_weight_transfers_eccentric_gravity_to_actual_nodes():
    from app.services.calculators.roof_frame_analysis import CANONICAL_SCHEMA

    plane, composition = source()
    props = plane["properties"]
    frame = props["frame_analysis"]
    frame["schema"] = CANONICAL_SCHEMA
    for support in frame["supports"]:
        support["restraints"] = dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True)
    frame["section_fit"] = {
        "schema": "scaffold.roof_member_section_fit/2", "basis_ref": "Analytical fitted beam",
        "cuts": {"M1": {"start_mm": 100., "end_mm": 50.}},
    }
    frame["load_cases"].append("JOINT_DEAD")
    frame["load_combinations"]["D"]["JOINT_DEAD"] = 1.
    frame["load_combinations"]["factored"] = {"D": 1.35, "JOINT_DEAD": 1.35}
    frame["joint_self_weight"] = {
        "schema": "scaffold.roof_joint_self_weight/1", "case": "JOINT_DEAD",
        "joints": [
            {"node_id": "N0000", "point_mm": [1000., 1000., 2800.], "assembly_ref": "Analytic left assembly",
             "components": [{"id": "LEFT", "volume_mm3": 20000000., "density_kn_m3": 50.,
                             "material_basis_ref": "Analytic material", "centroid_mm": [1200., 1100., 2800.]}]},
            {"node_id": "N0001", "point_mm": [3000., 1000., 2800.], "assembly_ref": "Analytic right assembly",
             "components": [{"id": "RIGHT", "volume_mm3": 10000000., "density_kn_m3": 50.,
                             "material_basis_ref": "Analytic material", "centroid_mm": [2900., 1000., 2800.]}]},
        ],
    }
    report = analyze(plane, composition)
    weight = report["joint_self_weight"]
    assert weight["total_weight_kn"] == pytest.approx(1.5)
    assert weight["nodes"]["N0000"]["moment_at_node_knm"] == pytest.approx([-.1, .2, 0.])
    assert report["equilibrium"]["D"]["applied_force_kn"] == pytest.approx([0., 0., -5.5])
    assert report["equilibrium"]["D"]["applied_moment_knm"] == pytest.approx([-5.6, 10.65, 0.])
    assert report["equilibrium"]["factored"]["applied_force_kn"] == pytest.approx([0., 0., -7.425])
    assert report["equilibrium"]["uplift"]["applied_force_kn"] == pytest.approx([0., 0., 6.])
    assert [node["reactions"]["D"][2] for node in report["nodes"]] == pytest.approx([3., 2.5])
    for balance in report["equilibrium"].values():
        assert balance["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-9)
        assert balance["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-9)
    assert not report["capacity_approval"] and not report["fitted_joints"]["preliminary_source_complete"]
    props["frame_analysis_report"] = report
    assert analyze(json.loads(json.dumps(plane, sort_keys=True)), composition) == report
    frame["joint_self_weight"]["joints"][0]["components"][0]["volume_mm3"] *= 2.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    del props["frame_analysis_report"]
    frame["joint_self_weight"]["joints"][0]["point_mm"][0] += 1.
    with pytest.raises(ValueError, match="joint_self_weight.*actual node"):
        analyze(plane, composition)
    frame["joint_self_weight"]["joints"][0]["point_mm"][0] -= 1.
    frame["joint_self_weight"]["joints"].pop()
    with pytest.raises(ValueError, match="joint_self_weight.*every actual node"):
        analyze(plane, composition)


def test_declared_bending_releases_change_end_moments_and_span_deflection():
    from app.services.calculators.roof_frame_analysis import (
        CANONICAL_SCHEMA,
        DECLARED_BENDING_RELEASES,
    )

    plane, composition = source()
    props = plane["properties"]
    frame = props["frame_analysis"]
    for support in frame["supports"]:
        support["restraints"] = dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True)
    rigid = analyze(plane, composition)
    rigid_case = rigid["members"][0]["combinations"]["D"]
    assert max(map(abs, rigid_case["moment_z_knm"])) == pytest.approx(2*2**2/12)
    assert rigid_case["midspan_local_displacement_m"][1] == pytest.approx(-.000125)
    frame.update(schema=CANONICAL_SCHEMA, joint_model=DECLARED_BENDING_RELEASES)
    frame["bending_end_releases"] = [
        {"member_id": "M1", "end": end, "point_mm": [x, 1000., 2800.],
         "axes": ["local_z"], "detail_ref": "Analytical bending pin"}
        for end, x in (("start", 1000.), ("end", 3000.))
    ]
    report = analyze(plane, composition)
    assert report["capacity_approval"] is False
    for declaration in report["bending_end_release_checks"]["M1"].values():
        assert declaration["local_moment_knm_by_combination"]["D"]["local_z"] == pytest.approx(0., abs=1e-10)
        assert declaration["local_moment_knm_by_combination"]["uplift"]["local_z"] == pytest.approx(0., abs=1e-10)
    case = report["members"][0]["combinations"]["D"]
    assert max(map(abs, case["moment_z_knm"])) == pytest.approx(1.)
    assert case["midspan_local_displacement_m"][1] == pytest.approx(-.000625)
    props["frame_analysis_report"] = report
    exported_plane = json.loads(json.dumps(plane, sort_keys=True))
    assert analyze(exported_plane, composition) == report
    frame["bending_end_releases"][0]["point_mm"][0] += 1.
    with pytest.raises(ValueError, match="differs from the actual physical end"):
        analyze(plane, composition)
    frame["bending_end_releases"][0]["point_mm"][0] -= 1.
    frame["bending_end_releases"][0]["axes"] = ["local_x"]
    with pytest.raises(ValueError, match="local bending axes"):
        analyze(plane, composition)
    frame["bending_end_releases"][0]["axes"] = ["local_y"]
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)


def test_released_bending_rotation_uses_signed_limits_and_actual_member_tangent():
    from app.services.calculators.roof_frame_analysis import (
        CANONICAL_SCHEMA,
        DECLARED_BENDING_RELEASES,
    )

    plane, composition = source()
    frame = plane["properties"]["frame_analysis"]
    for support in frame["supports"]:
        support["restraints"] = dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True)
    frame.update(schema=CANONICAL_SCHEMA, joint_model=DECLARED_BENDING_RELEASES)
    frame["member_loads"].append({"id": "SIDE", "member_id": "M1", "case": "D",
                                  "direction": "FY", "w1_kn_m": -4., "w2_kn_m": -4.})
    frame["bending_end_releases"] = [
        {"member_id": "M1", "end": end, "point_mm": [x, 1000., 2800.],
         "axes": ["local_y", "local_z"], "detail_ref": "Analytical pin in both planes",
         "rotation_capacity": {"basis_ref": "Analytical directional limits",
                               "positive_limits_rad": {"local_y": .009, "local_z": .002},
                               "negative_limits_rad": {"local_y": .005, "local_z": .0005}}}
        for end, x in (("start", 1000.), ("end", 3000.))
    ]
    report = analyze(plane, composition)
    ends = report["bending_end_release_checks"]["M1"]
    initial = ends["start"]["rotation_capacity_check"]["combinations"]
    final = ends["end"]["rotation_capacity_check"]["combinations"]
    assert initial["D"]["axes"]["local_z"]["relative_rad"] == pytest.approx(-.001)
    assert initial["D"]["axes"]["local_y"]["relative_rad"] == pytest.approx(-.008)
    assert final["D"]["axes"]["local_y"]["relative_rad"] == pytest.approx(.008)
    assert initial["uplift"]["axes"]["local_z"]["relative_rad"] == pytest.approx(.0015)
    assert initial["D"]["axes"]["local_z"]["joint_rad"] == 0.
    assert initial["D"]["axes"]["local_z"]["utilization"] == pytest.approx(2.)
    assert not initial["D"]["passes"] and final["D"]["passes"]
    assert initial["uplift"]["passes"] and not final["uplift"]["passes"]
    plane["properties"]["frame_analysis_report"] = report
    assert analyze(json.loads(json.dumps(plane, sort_keys=True)), composition) == report
    frame["bending_end_releases"][0]["rotation_capacity"]["negative_limits_rad"]["local_z"] = .003
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    frame["bending_end_releases"][0]["rotation_capacity"]["negative_limits_rad"].pop("local_y")
    with pytest.raises(ValueError, match="limits must match"):
        analyze(plane, composition)


def test_rectangular_body_fit_checks_trim_and_three_dimensional_separation():
    from app.services.calculators.roof_section_fit import SCHEMA, section_fit_report
    from app.services.generators.roof_structure_model import RoofMemberAxis

    def member(identity, start, end):
        return RoofMemberAxis(identity, start, end, 100., 80., "S355", "Analytical section")

    host = member("HOST", (-500., 0., 0.), (500., 0., 0.))
    branch = member("BRANCH", (0., 0., 0.), (0., 500., 0.))
    above = member("ABOVE", (0., 0., 80.), (250., 250., 80.))
    fit = {"schema": SCHEMA, "basis_ref": "Analytical host and branch",
           "cuts": {row.id: {"start_mm": 0., "end_mm": 0.} for row in (host, branch, above)}}
    report = section_fit_report((above, host, branch), fit)
    assert not report["passes"]
    clash, = report["overlap_pairs"]
    assert clash["member_ids"] == ["BRANCH", "HOST"]
    assert clash["minimum_axis_overlap_mm"] == pytest.approx(50.)
    fit["cuts"]["BRANCH"]["start_mm"] = 50.
    report = section_fit_report((above, host, branch), fit)
    assert report["passes"] and report["cut_body_lengths_mm"]["BRANCH"] == 450.
    fit["cuts"]["BRANCH"]["end_mm"] = 450.
    with pytest.raises(ValueError, match="no remaining body"):
        section_fit_report((above, host, branch), fit)
    with pytest.raises(ValueError, match="exact member inventory"):
        section_fit_report((host, branch), fit)


def test_connection_detail_binds_to_one_directed_end_and_uses_combination_actions():
    plane, composition = source()
    detail = {"member_id": "M1", "point_mm": [1000., 1000., 2800.], "toward_mm": [3000., 1000., 2800.],
              "detail_ref": "Analytical end connection A", "rating_ref": "Analytical symmetric six-action envelope",
              "symmetric_global_linear_limits": dict.fromkeys(("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm"), 2.5)}
    frame = plane["properties"]["frame_analysis"]
    frame["connection_end_details"] = [detail]
    report = analyze(plane, composition)
    ends = [e for entries in report["member_on_joint_global_actions"].values() for e in entries]
    checked, = [e["connection_end_check"] for e in ends if "connection_end_check" in e]
    assert checked["utilization_by_combination"] == pytest.approx({"D": .8, "uplift": 1.2})
    assert not checked["within_declared_envelope"]
    coverage = report["connection_end_coverage"]
    assert [(row["point_mm"], row["status"]) for row in coverage] == [
        ([1000., 1000., 2800.], "capacity_shortfall"), ([3000., 1000., 2800.], "missing_detail"),
    ]
    assert checked["symmetric_global_linear_limits"] == detail["symmetric_global_linear_limits"]
    saved = deepcopy(report)
    plane["properties"]["frame_analysis_report"] = saved
    detail["symmetric_global_linear_limits"]["fz_kn"] = 5.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    plane["properties"].pop("frame_analysis_report")
    reverse = deepcopy(detail)
    reverse["point_mm"], reverse["toward_mm"] = reverse["toward_mm"], reverse["point_mm"]
    frame["connection_end_details"].append(reverse)
    complete = analyze(plane, composition)
    assert all(row["status"] == "within_declared_envelope" for row in complete["connection_end_coverage"])
    assert complete["capacity_approval"] is False
    frame["connection_end_details"].pop()
    detail["symmetric_global_linear_limits"]["fz_kn"] = 1e-320
    with pytest.raises(ValueError, match="finite calculation range"):
        analyze(plane, composition)
    detail["symmetric_global_linear_limits"]["fz_kn"] = 2.5
    frame["connection_end_details"].append(deepcopy(detail))
    with pytest.raises(ValueError, match="duplicate or unmatched"):
        analyze(plane, composition)


def add_weld_source(plane):
    props = plane["properties"]
    member, = props["structure_layout"]["members"]
    member["material"] = "S355"
    analysis, = props["frame_analysis"]["members"]
    analysis.update(material="S355", E_mpa=210000., density_kn_m3=78.5)
    section = {"profile_id": "CALIBRATION-RHS", "area_m2": .00358, "iy_m4": 6.13e-6,
               "iz_m4": 18.3e-6, "j_m4": 14.8e-6,
               "basis_ref": "Steel for Life HFRHS UK v18, 200x100x6.3, geometry for weld calibration"}
    analysis["section"] = {**section, "kind": "declared_catalog"}
    props["structure_layout"]["catalog_section"] = {
        **section, "kind": "rectangular_hollow_catalog", "material": "S355",
        "width_mm": 100., "depth_mm": 200.,
    }
    weld = {
        "schema": "scaffold.roof_connection_fillet_welds/1", "profile_id": "CALIBRATION-RHS", "material": "S355",
        "basis_ref": "Analytical two flat-face welds; SCI P362 8.3.3.1-8.3.3.3",
        "material_basis_ref": "Analytical weaker-part tensile strength",
        "wall_thickness_mm": 6.3, "outer_corner_radius_mm": 9.45, "throat_mm": 4.,
        "weaker_part_fu_mpa": 470., "beta_w": .9, "gamma_m2": 1.25, "full_size_at_ends": True,
        "segments_mm": [
            {"id": f"W{index}", "points_mm": [[1000., y, 2750.], [1000., y, 2850.]]}
            for index, y in enumerate((950., 1050.), 1)
        ],
    }
    props["frame_analysis"]["connection_end_details"] = [{
        "member_id": member["id"], "point_mm": [1000., 1000., 2800.], "toward_mm": [3000., 1000., 2800.],
        "detail_ref": "Analytical RHS end plate", "rating_ref": "Analytical weld-only calibration",
        "fillet_weld_group": weld,
    }]
    props.pop("member_calculations", None)
    rebind(plane)
    return weld


def test_weld_group_uses_real_frame_end_actions_and_preserves_missing_other_end():
    plane, composition = source()
    add_weld_source(plane)
    before = deepcopy(plane)
    report = analyze(plane, composition)
    assert plane == before
    end, = report["member_on_joint_global_actions"]["N0000"]
    weld = end["connection_end_check"]["fillet_weld_report"]
    assert weld["area_mm2"] == pytest.approx(800.)
    assert weld["centroid_mm"] == pytest.approx([1000., 1000., 2800.])
    assert weld["combinations"]["D"]["maximum_stress_mpa"] == pytest.approx(2.5)
    assert weld["combinations"]["uplift"]["maximum_stress_mpa"] == pytest.approx(3.75)
    assert weld["combinations"]["D"]["resistance_mpa"] == pytest.approx(470/(math.sqrt(3)*.9*1.25))
    assert report["connection_end_coverage"][0]["scope"] == "fillet_weld_group_only"
    assert report["connection_end_coverage"][1]["status"] == "missing_detail"
    assert report["capacity_approval"] is False


def test_fitted_joint_replays_both_end_faces_and_signed_wrenches():
    plane, composition = source()
    weld = add_weld_source(plane)
    props = plane["properties"]
    frame = props["frame_analysis"]
    frame["section_fit"] = {
        "schema": "scaffold.roof_member_section_fit/2", "basis_ref": "Analytical cut schedule",
        "cuts": {"M1": {"start_mm": 100., "end_mm": 50.}},
    }
    for segment in weld["segments_mm"]:
        for point in segment["points_mm"]:
            point[0] += 100.
    report = analyze(plane, composition)
    joints = report["fitted_joints"]["nodes"]
    start, = joints["N0000"]["ends"]
    end, = joints["N0001"]["ends"]
    assert start["face_mm"] == [1100., 1000., 2800.]
    assert end["face_mm"] == [2950., 1000., 2800.]
    assert start["actions"]["D"] == pytest.approx([0., 0., -2., 0., -.2, 0.], abs=1e-10)
    assert end["actions"]["D"] == pytest.approx([0., 0., -2., 0., .1, 0.], abs=1e-10)
    assert start["actions"]["uplift"] == pytest.approx([0., 0., 3., 0., .3, 0.], abs=1e-10)
    weld_report = report["member_on_joint_global_actions"]["N0000"][0]["connection_end_check"]["fillet_weld_report"]
    assert weld_report["centroid_mm"] == start["face_mm"]
    assert weld_report["combinations"]["D"]["maximum_stress_mpa"] > 2.5
    assert report["fitted_joints"]["unrated_nodes"] == ["N0000", "N0001"]
    assert report["fitted_joints"]["unrated_bearings"] == ["B1", "B2"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    props["frame_analysis_report"] = deepcopy(report)
    props["frame_analysis_report"]["fitted_joints"]["nodes"]["N0000"]["ends"][0]["actions"]["D"][4] = 0.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)


def test_full_joint_schedule_matches_actual_interfaces_cases_and_issued_bytes(tmp_path, monkeypatch):
    from app.services.calculators import roof_fitted_joints
    from app.services.generators.roof_bearing_model import (
        HORIZONTAL_SEAT_METHOD,
        HORIZONTAL_SEAT_SCHEMA,
    )
    from app.services.generators.roof_drainage_model import plane_roof_gap_codes
    from tests.helpers.roof_member_search import member_search_declaration

    # Isolate the two-support analytical calibration from deployed engineering records.
    monkeypatch.setattr(roof_fitted_joints, "RATING_SCHEDULES", tmp_path)
    drawing = drawing_source()
    plane, = drawing.dxf_composition.roof.planes
    for column in drawing.dxf_composition.columns:
        column.width_mm = 400.
    composition = roof_fitted_joints.frame_context(drawing.dxf_composition)
    add_weld_source(plane)
    props = plane["properties"]
    frame = props["frame_analysis"]
    del frame["connection_end_details"]
    frame["section_fit"] = {"schema": "scaffold.roof_member_section_fit/2",
                            "basis_ref": "Analytical beam with prescribed rigid end offsets",
                            "cuts": {"M1": {"start_mm": 100., "end_mm": 50.}}}
    profile, = [p for p in member_search_declaration()["candidate_profiles"] if p["profile_id"] == "RHS-PUBLISHED"]
    catalog = profile["seed_section"]
    props["structure_layout"]["catalog_section"] = deepcopy(catalog)
    member, = frame["members"]
    member["section"].update({key: catalog[key] for key in ("profile_id", "area_m2", "iy_m4", "iz_m4", "j_m4", "basis_ref")})
    for method in ("rhs_member_stability_basis", "section_bending_rating", "axial_compression_rating", "rhs_shear_basis"):
        member[method] = deepcopy(profile["gravity_analysis"][method])
    props["structure_layout"]["members"][0]["role"] = "eave_beam"
    props["structure_bearings"]["schema"] = HORIZONTAL_SEAT_SCHEMA
    for column, bearing in zip(composition["columns"], props["structure_bearings"]["bearings"], strict=True):
        start = bearing["member_station"] == 0.
        bearing["seat_footprint"] = {"method": HORIZONTAL_SEAT_METHOD, "member_ids": ["M1"],
            "gross_overlap_mm2": 10000. if start else 15000., "column_head_mm2": 400.*column["depth_mm"],
            "centroid_mm": [1150. if start else 2875., 1000., 2700.]}
    rebind(plane)
    # The centroids carry the moments from the eccentric pin reactions.
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    limits = dict.fromkeys(axes, 10.)
    for support in frame["supports"]:
        bearing, = [r for r in props["structure_bearings"]["bearings"] if r["id"] == support["bearing_id"]]
        support["contact_envelope"] = {"schema": "scaffold.roof_bearing_contact_envelope/1",
            "column_id": bearing["column_id"], "detail_ref": "Analytical beam support",
            "basis_ref": "Test-only signed linear envelope", "positive_limits": limits, "negative_limits": limits}
    baseline = analyze(plane, composition)["fitted_joints"]
    schedule = {"schema": "scaffold.roof_simultaneous_joint_envelopes/1",
        "frame_basis_sha256": baseline["frame_basis_sha256"], "load_basis_ref": "Analytical two-case beam",
        "strength_combinations": ["D", "uplift"], "serviceability_combinations": ["D", "uplift"],
        "serviceability": {"basis_ref": "Analytical beam limit", "span_ratio": 100., "maximum_displacement_mm": 10.},
        "nodes": {}}
    document = b"independent analytical unit-test specification"
    document_digest = hashlib.sha256(document).hexdigest()
    document_path = tmp_path / "documents" / document_digest
    document_path.parent.mkdir()
    document_path.write_bytes(document)
    for identity, node in baseline["nodes"].items():
        end, = node["ends"]
        interfaces = (f"M1:{end['end']}", "bearing:"+node["bearing"]["bearing_id"])
        schedule["nodes"][identity] = {
            "application_sha256": node["application_sha256"], "detail_ref": "Analytical test beam",
            "revision": "1", "rating_ref": "Calibration signed multi-interface L1 domain",
            "source_document_sha256": document_digest,
            "assembly_materials_ref": "Calibration RHS and ideal supports", "restraint_and_offset_model_ref": "Rigid arms to pins",
            "interfaces": {port: {"positive": limits.copy(), "negative": limits.copy()} for port in interfaces}}

    def install(record):
        body = json.dumps(record, sort_keys=True).encode()
        checksum = hashlib.sha256(body).hexdigest()
        path = tmp_path / (checksum+".json")
        path.write_bytes(body)
        frame["joint_assessment"] = checksum
        return path

    path = install(schedule)
    report = analyze(plane, composition)
    checked = report["fitted_joints"]
    assert checked["preliminary_source_complete"] and not report["capacity_approval"]
    utilization = checked["nodes"]["N0000"]["assembly_check"]["utilization_by_combination"]
    assert checked["nodes"]["N0000"]["bearing"]["actions"]["D"][4] == pytest.approx(.3)
    assert utilization == pytest.approx({"D": .45, "uplift": .675})
    gaps = ["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT", "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"]
    assert plane_roof_gap_codes(plane, gaps, report) == ("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT",)
    assert plane_roof_gap_codes(plane, []) == ("ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT",)
    _check_rated_joint_drawing_export(drawing, tmp_path, plane["id"])
    with pytest.raises(ValueError, match="wrong roof"):
        plane_roof_gap_codes({"id": "another", "properties": {}}, gaps, report)
    revised = deepcopy(plane)
    revised["properties"]["frame_analysis"]["section_fit"]["cuts"]["M1"]["end_mm"] += 1.
    with pytest.raises(ValueError, match="different roof revision"):
        plane_roof_gap_codes(revised, gaps, report)
    document_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="engineering document"):
        analyze(plane, composition)
    document_path.write_bytes(document)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum mismatch"):
        analyze(plane, composition)
    schedule["nodes"]["N0000"]["interfaces"]["M1:start"]["negative"]["fz_kn"] = 1.
    install(schedule)
    short = analyze(plane, composition)["fitted_joints"]
    assert short["joint_shortfalls"] == ["N0000"] and not short["preliminary_source_complete"]
    del schedule["nodes"]["N0001"]
    install(schedule)
    assert analyze(plane, composition)["fitted_joints"]["unrated_nodes"] == ["N0001"]
    del schedule["nodes"]["N0000"]["interfaces"]["M1:start"]
    install(schedule)
    with pytest.raises(ValueError, match="every connected interface"):
        analyze(plane, composition)
    frame["member_loads"][0]["w2_kn_m"] += .01
    with pytest.raises(ValueError, match="stale frame"):
        analyze(plane, composition)


def _check_rated_joint_drawing_export(drawing, directory, roof_id):
    import asyncio
    import io
    from zipfile import ZipFile

    import ezdxf
    import pymupdf

    from app.services.generators.drawing_sheet_scorecard import (
        _check_roof_edge_inventory,
        _read_roof_edge_source,
    )
    from app.services.generators.geometry_loader import load_geometry
    from app.services.generators.roof_plan_generator import RoofPlanGenerator
    from tests.helpers.declared_trace_sources import real_trace_export
    from tests.helpers.report_rcp_cad import data, markers
    from tests.helpers.report_roof_drainage import pdf_source_payload

    package = directory / "rated-analytic-beam.zip"
    package.write_bytes(real_trace_export(drawing, fresh=True))
    with ZipFile(package) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert not errors, errors
    roof = source[str(roof_id)]
    assert roof["_frame_report"]["fitted_joints"]["preliminary_source_complete"]
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" not in roof["gaps"]
    assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in roof["gaps"]
    observed = set()
    for floor in manifest["floors"]:
        doc = ezdxf.read(io.StringIO(bundle[floor["dxf_file"]].decode("utf-8-sig")))
        for entity in doc.modelspace():
            tags = data(entity)
            layout = tags.get("sheet_layout", "")
            if layout == "ROOF-PLAN" or layout.startswith("ELEV-"):
                observed.add(layout)
                assert tags.get("gap_code") != "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"
                assert "ROOF_STRUCTURE_NEEDS_DATA" not in markers(entity)
        if "ROOF-PLAN" in doc.layouts:
            from tests.helpers.report_rcp_cad import APPID_SCAFFOLD

            entities = [e for e in doc.modelspace() if data(e).get("sheet_layout") == "ROOF-PLAN"]
            boundary, = [e for e in entities if "ROOF_PLANE" in markers(e)]
            binding = "roof_structure_assessment_binding:"+str(roof_id)
            assert data(boundary)["assessed_frame_sha256"] == roof["_frame_report"]["source_sha256"]
            issues, _ = _check_roof_edge_inventory(doc, entities, source, "ROOF-PLAN")
            assert binding not in issues
            boundary.set_xdata(APPID_SCAFFOLD, [tag for tag in boundary.get_xdata(APPID_SCAFFOLD)
                                               if not str(tag.value).startswith("assessed_frame_sha256=")])
            issues, _ = _check_roof_edge_inventory(doc, entities, source, "ROOF-PLAN")
            assert binding in issues
    assert observed == {"ROOF-PLAN", "ELEV-NORTH", "ELEV-SOUTH", "ELEV-EAST", "ELEV-WEST"}
    plane, = drawing.dxf_composition.roof.planes
    drawing.geometry_data = load_geometry(pdf_source_payload(plane))
    pdf = directory / "rated-analytic-a7.pdf"
    pdf.write_bytes(asyncio.run(RoofPlanGenerator().generate(drawing)).content)
    with pymupdf.open(pdf) as document:
        printed = " ".join(" ".join(page.get_text().split()) for page in document)
    assert "PRELIMINARY SOURCE COMPLETE" in printed
    assert "ROOF STRUCTURE NEEDS ENGINEER INPUT" not in printed
    assert "ROOF DRAINAGE NEEDS ENGINEER INPUT" in printed


def test_weld_group_exact_torsion_combined_force_reversal_and_effective_ends():
    from app.services.calculators.roof_connection_welds import fillet_weld_group_checks
    from app.services.generators.roof_structure_model import (
        validate_roof_structure_layout,
    )

    plane, _ = source()
    weld = add_weld_source(plane)
    props = plane["properties"]
    member, = validate_roof_structure_layout(plane).members
    arguments = {"member": member, "section": props["frame_analysis"]["members"][0]["section"],
                 "catalog": props["structure_layout"]["catalog_section"],
                 "origin_mm": (1000., 1000., 2800.), "toward_mm": (3000., 1000., 2800.),
                 "depth_direction": [0., 0., 1.],
                 "actions": {"F": [80., 0., 0., 0., 0., 0.], "T": [0., 0., 0., 1., 0., 0.],
                             "BOTH": [80., 0., 0., 1., 0., 0.], "REVERSE": [-80., 0., 0., -1., 0., 0.],
                             "SHORTFALL": [300., 0., 0., 0., 0., 0.]}}
    report = fillet_weld_group_checks(weld, **arguments)
    cases = report["combinations"]
    polar = 800.*(50**2+100**2/12)
    torsion_stress = 1e6*math.hypot(50, 50)/polar
    assert cases["F"]["maximum_stress_mpa"] == pytest.approx(100.)
    assert cases["T"]["maximum_stress_mpa"] == pytest.approx(torsion_stress)
    assert cases["BOTH"]["maximum_stress_mpa"] == pytest.approx(math.hypot(100, torsion_stress))
    assert cases["BOTH"]["utilization"] == pytest.approx(cases["REVERSE"]["utilization"])
    assert not cases["SHORTFALL"]["passes"]
    weld["full_size_at_ends"] = False
    effective = fillet_weld_group_checks(weld, **arguments)
    assert effective["area_mm2"] == pytest.approx(736.)
    assert all(row["length_mm"] == pytest.approx(92.) for row in effective["effective_welds"])


@pytest.mark.parametrize(("defect", "message"), [
    ("throat", "3 mm minimum"), ("off_plane", "end plane"), ("off_face", "flat RHS face"),
    ("duplicate", "unique"), ("overlap", "counted twice"), ("short", "effective weld length"),
    ("strength", "finite number"), ("factor", "partial factors"), ("profile", "actual declared"),
    ("overflow_factor", "finite calculation range"),
])
def test_weld_group_rejects_invalid_source_at_frame_boundary(defect, message):
    plane, composition = source()
    weld = add_weld_source(plane)
    if defect == "throat":
        weld["throat_mm"] = 2.
    elif defect == "off_plane":
        weld["segments_mm"][0]["points_mm"][0][0] += 1.
    elif defect == "off_face":
        weld["segments_mm"][0]["points_mm"][0][1] += 1.
    elif defect == "duplicate":
        weld["segments_mm"][1]["id"] = "W1"
    elif defect == "overlap":
        weld["segments_mm"][1]["points_mm"] = deepcopy(weld["segments_mm"][0]["points_mm"])
    elif defect == "short":
        weld["segments_mm"][0]["points_mm"][1][2] = 2760.
    elif defect == "strength":
        weld["weaker_part_fu_mpa"] = 10**400
    elif defect == "factor":
        weld["gamma_m2"] = 1.
    elif defect == "profile":
        weld["profile_id"] = "OTHER"
    elif defect == "overflow_factor":
        weld["beta_w"] = weld["gamma_m2"] = 1e308
    with pytest.raises(ValueError, match=message):
        analyze(plane, composition)


def test_reactions_transfer_to_actual_contact_as_opposite_force_and_offset_moment():
    plane, composition = source()
    loads = plane["properties"]["frame_analysis"]["member_loads"]
    loads.append({"id": "DY", "member_id": "M1", "case": "D", "direction": "FY",
                  "w1_kn_m": -2.0, "w2_kn_m": -2.0})
    report = analyze(plane, composition)
    for bearing in ("B1", "B2"):
        binding = report["bearing_nodes"][bearing]
        node, = [item for item in report["nodes"] if item["id"] == binding["node_id"]]
        demand = report["bearing_contact_demands"][bearing]
        assert demand["contact_mm"][2] == 2700
        force = demand["combinations"]["D"]["force_kn"]
        moment = demand["combinations"]["D"]["moment_knm"]
        assert force == pytest.approx([0, -2, -2])
        assert moment == pytest.approx([0.2, 0, 0], abs=1e-10)
        assert node["point_mm"][2] - demand["contact_mm"][2] == 100
        assert demand["combinations"]["uplift"]["force_kn"] == pytest.approx([0, 0, 3])
    assert report["capacity_approval"] is False


def test_signed_contact_ratings_keep_gravity_and_uplift_separate():
    plane, composition = source()
    props = plane["properties"]
    support = props["frame_analysis"]["supports"][0]
    support["vertical_contact_rating"] = {
        "compression_kn": 2.1, "uplift_kn": 0., "basis_ref": "Analytical compression-only seat",
    }
    report = analyze(plane, composition)
    check = report["bearing_contact_demands"]["B1"]["vertical_check"]["combinations"]
    assert check["D"]["compression_demand_kn"] == pytest.approx(2.)
    assert check["D"]["passes"]
    assert check["uplift"]["uplift_demand_kn"] == pytest.approx(3.)
    assert not check["uplift"]["passes"]
    assert "vertical_check" not in report["bearing_contact_demands"]["B2"]
    assert report["capacity_approval"] is False
    props["frame_analysis_report"] = report
    support["vertical_contact_rating"]["uplift_kn"] = 4.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)


def test_contact_envelope_checks_combined_actions_at_the_actual_column_head():
    plane, composition = source()
    props = plane["properties"]
    frame = props["frame_analysis"]
    frame["member_loads"].append({"id": "DY", "member_id": "M1", "case": "D", "direction": "FY",
                                  "w1_kn_m": -2., "w2_kn_m": -2.})
    components = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    envelope = {
        "schema": "scaffold.roof_bearing_contact_envelope/1",
        "column_id": props["structure_bearings"]["bearings"][0]["column_id"],
        "detail_ref": "Analytical bolted seat at column head", "basis_ref": "Declared analytical interaction",
        "positive_limits": {**dict.fromkeys(components, 100.), "fz_kn": 0., "mx_knm": .5},
        "negative_limits": {**dict.fromkeys(components, 100.), "fy_kn": 4., "fz_kn": 5.},
    }
    frame["supports"][0]["contact_envelope"] = envelope
    report = analyze(plane, composition)
    checked = report["bearing_contact_demands"]["B1"]["contact_envelope_check"]
    assert checked["column_id"] == envelope["column_id"]
    gravity = checked["combinations"]["D"]
    assert gravity["utilization_by_action"] == pytest.approx(dict(zip(components, [0., .5, .4, .4, 0., 0.])))
    assert gravity["utilization"] == pytest.approx(1.3) and not gravity["passes"]
    uplift = checked["combinations"]["uplift"]
    assert uplift["unsupported_actions"] == ["fz_kn"]
    assert uplift["utilization"] is None and not uplift["passes"]
    assert "contact_envelope_check" not in report["bearing_contact_demands"]["B2"]
    assert report["capacity_approval"] is False
    props["frame_analysis_report"] = report
    envelope["positive_limits"]["mx_knm"] = 2.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    props.pop("frame_analysis_report")
    envelope["column_id"] = "OTHER"
    with pytest.raises(ValueError, match="actual bearing column"):
        analyze(plane, composition)
    envelope["column_id"] = checked["column_id"]
    frame["supports"][0]["vertical_contact_rating"] = {
        "compression_kn": 5., "uplift_kn": 1., "basis_ref": "Conflicting test declaration",
    }
    with pytest.raises(ValueError, match="vertical rating disagree"):
        analyze(plane, composition)


def test_compression_rating_uses_signed_axial_force_and_both_axes():
    plane, composition = source()
    frame = plane["properties"]["frame_analysis"]
    member, = frame["members"]
    member["section"] = {"kind": "declared_catalog", "profile_id": "TEST", "area_m2": .01,
                         "iy_m4": 1e-5, "iz_m4": 2e-5, "j_m4": 1e-6, "basis_ref": "Test section"}
    limit = {"buckling_length_m": 2., "table_length_m": 2., "resistance_kn": 3.}
    member["axial_compression_rating"] = {
        "profile_id": "TEST", "material": member["material"], "basis_ref": "Analytic threshold",
        "restraint_basis_ref": "Pinned test beam", "torsional_resistance_kn": 10.,
        "axes": {"local_y": limit, "local_z": {**limit, "resistance_kn": 5.}},
    }
    for load in frame["member_loads"]:
        load["direction"] = "FX"
    report = analyze(plane, composition)
    cases = report["members"][0]["combinations"]
    assert cases["D"]["axial_compression_check"]["demand_kn"] == pytest.approx(4.)
    assert not cases["D"]["axial_compression_check"]["passes"]
    assert cases["uplift"]["axial_compression_check"]["demand_kn"] == pytest.approx(0., abs=1e-10)
    limit["buckling_length_m"] = 3.
    with pytest.raises(ValueError, match="catalog length shorter"):
        analyze(plane, composition)


def test_rhs_member_stability_bound_uses_both_axes_and_rejects_missing_restraints():
    plane, composition = source()
    props = plane["properties"]
    member, = props["frame_analysis"]["members"]
    section = {"profile_id": "TEST-RHS", "area_m2": .01, "iy_m4": 1e-5,
               "iz_m4": 2e-5, "j_m4": 1e-6, "basis_ref": "Analytical section"}
    member["section"] = {**section, "kind": "declared_catalog"}
    props["structure_layout"]["catalog_section"] = {
        **section, "kind": "rectangular_hollow_catalog", "width_mm": 100., "depth_mm": 200.,
        "material": member["material"],
    }
    member["axial_compression_rating"] = {
        "profile_id": "TEST-RHS", "material": member["material"], "basis_ref": "Analytical axial limit",
        "restraint_basis_ref": "Analytical support interval", "torsional_resistance_kn": 10.,
        "axes": {f"local_{axis}": {"buckling_length_m": 2., "table_length_m": 2., "resistance_kn": 3.}
                 for axis in ("y", "z")},
    }
    member["section_bending_rating"] = {
        "profile_id": "TEST-RHS", "material": member["material"], "basis_ref": "Analytical moment limit",
        "local_y_knm": 2.5, "local_z_knm": 2.5,
        "reduced_moment_row": {"basis_ref": "Analytical class interval", "plastic_axial_resistance_kn": 10.,
                               "axial_ratio_limit": 1., "local_y_knm": 2.5, "local_z_knm": 2.5},
    }
    basis = {"profile_id": "TEST-RHS", "material": member["material"],
             "basis_ref": "Class 1/2 non-torsional RHS bound", "restraint_basis_ref": "Analytical 2 m supports",
             "section_class": 2, "non_torsional_rhs": True, "cm_y": 1., "cm_z": 1.,
             "lateral_unrestrained_length_m": 2., "lateral_table_length_m": 2.,
             "local_y_buckling_moment_knm": 2.5, "local_z_buckling_moment_knm": 2.5}
    member["rhs_member_stability_basis"] = basis
    rebind(plane)
    result = analyze(plane, composition)["members"][0]["combinations"]
    assert result["D"]["rhs_member_stability_check"]["equation_6_62_upper_bound"] == pytest.approx(.72)
    assert result["D"]["rhs_member_stability_check"]["within_declared_bound"]
    assert result["uplift"]["rhs_member_stability_check"]["equation_6_62_upper_bound"] == pytest.approx(1.08)
    assert not result["uplift"]["rhs_member_stability_check"]["within_declared_bound"]
    basis["non_torsional_rhs"] = False
    with pytest.raises(ValueError, match="non-susceptible"):
        analyze(plane, composition)
    basis["non_torsional_rhs"] = True
    basis["lateral_table_length_m"] = 1.
    with pytest.raises(ValueError, match="lateral length"):
        analyze(plane, composition)
    basis["lateral_table_length_m"] = 10**400
    with pytest.raises(ValueError, match="positive and finite"):
        analyze(plane, composition)


def test_declared_catalog_section_is_not_treated_as_a_solid_or_capacity_approval():
    plane, composition = source()
    plane["properties"]["frame_analysis"]["members"][0]["section"] = {
        "kind": "declared_catalog", "profile_id": "ANALYTIC-OPEN-SECTION",
        "area_m2": .01, "iy_m4": .00001, "iz_m4": .00002, "j_m4": .000001,
        "basis_ref": "Independent analytic section declaration, not a manufacturer rating",
    }
    member, = plane["properties"]["frame_analysis"]["members"]
    member["section_bending_rating"] = {
        "profile_id": member["section"]["profile_id"], "material": member["material"],
        "basis_ref": "Analytical direction test", "local_y_knm": .1, "local_z_knm": 1.25,
        "reduced_moment_row": {"basis_ref": "Analytical table interval", "plastic_axial_resistance_kn": 10.,
                               "axial_ratio_limit": .1, "local_y_knm": .1, "local_z_knm": .75},
    }
    report = analyze(plane, composition)
    row, = report["members"]
    checks = row["combinations"]["D"]["uniaxial_section_bending_checks"]
    assert checks["y"]["demand_knm"] == pytest.approx(0.)
    assert checks["z"]["demand_knm"] == pytest.approx(1.)
    assert checks["y"]["passes"] and checks["z"]["passes"]
    reversed_load = row["combinations"]["uplift"]["uniaxial_section_bending_checks"]["z"]
    assert reversed_load["demand_knm"] == pytest.approx(1.5)
    assert not reversed_load["passes"]
    assert not row["combinations"]["D"]["reduced_moment_checks"]["z"]["passes"]
    frame = plane["properties"]["frame_analysis"]
    frame["member_loads"][0]["direction"] = "FX"
    outside = analyze(plane, composition)["members"][0]["combinations"]["D"]["reduced_moment_checks"]["z"]
    assert outside["axial_ratio"] == pytest.approx(.4)
    assert not outside["within_table"] and not outside["passes"]
    frame["member_loads"][0]["direction"] = "FZ"
    frame["member_loads"].append({"id": "DY", "member_id": member["member_id"], "case": "D",
                                  "direction": "FY", "w1_kn_m": -.12, "w2_kn_m": -.12})
    member["section_bending_rating"]["linear_interaction_basis_ref"] = "Analytical biaxial envelope"
    combined = analyze(plane, composition)["members"][0]["combinations"]["D"]
    assert all(check["passes"] for check in combined["uniaxial_section_bending_checks"].values())
    bound = combined["linear_section_interaction"]
    assert bound["utilization_upper_bound"] == pytest.approx(1.4)
    assert bound["within_table"] and not bound["within_linear_bound"]
    assert row["section"]["area_m2"] == .01
    assert row["section"]["iz_m4"] == .00002
    assert row["combinations"]["D"]["midspan_local_displacement_m"][1] == pytest.approx(-1/480.)
    assert report["capacity_approval"] is False


@pytest.mark.parametrize(("change", "error"), [
    ("owner", "roof_plane_id"), ("layout", "structure_layout_sha256"),
    ("bearing", "bearing_source_sha256"), ("units", "units"),
    ("member", "members"), ("material", "material"), ("bool", "E_mpa"),
    ("section", "section"), ("nu", "nu"), ("basis", "basis_ref"),
    ("support", "supports"), ("unknown_member", "member_loads"),
    ("local_load", "direction"), ("empty_case", "load_cases"),
    ("combo", "load_combinations"), ("unstable", "solver"),
])
def test_frame_analysis_rejects_wrong_or_unstable_actual_source(change, error):
    plane, composition = source()
    raw = plane["properties"]["frame_analysis"]
    if change in ("owner", "layout", "bearing"):
        raw[{"owner": "roof_plane_id", "layout": "structure_layout_sha256", "bearing": "bearing_source_sha256"}[change]] = "wrong"
    elif change == "units":
        raw["units"]["geometry"] = "m"
    elif change == "member":
        raw["members"] = []
    elif change == "material":
        raw["members"][0]["material"] = "OTHER"
    elif change == "bool":
        raw["members"][0]["E_mpa"] = True
    elif change == "nu":
        raw["members"][0]["nu"] = .5
    elif change == "section":
        raw["members"][0]["section"]["j_m4"] = 100.
    elif change == "basis":
        raw["basis_ref"] = ""
    elif change == "support":
        raw["supports"].pop()
    elif change == "unknown_member":
        raw["member_loads"][0]["member_id"] = "NOT-A-MEMBER"
    elif change == "local_load":
        raw["member_loads"][0]["direction"] = "Fz"
    elif change == "empty_case":
        raw["load_cases"].append("NO-LOADS")
    elif change == "combo":
        raw["load_combinations"]["D"] = {"UNKNOWN": 1.}
    else:
        raw["supports"][0]["restraints"]["DX"] = False
        raw["supports"][0]["restraints"]["RX"] = False
    with pytest.raises(ValueError, match="ROOF_FRAME_ANALYSIS.*"+error):
        analyze(plane, composition)


def test_frame_analysis_never_accepts_report_without_owning_source_or_changed_results():
    plane, composition = source()
    report = analyze(plane, composition)
    plane["properties"]["frame_analysis_report"] = deepcopy(report)
    plane["properties"]["frame_analysis_report"]["members"][0]["span_m"] += .1
    with pytest.raises(ValueError, match="ROOF_FRAME_ANALYSIS.*report"):
        analyze(plane, composition)
    plane["properties"].pop("frame_analysis")
    with pytest.raises(ValueError, match="ROOF_FRAME_ANALYSIS.*owning"):
        analyze(plane, composition)


def drawing_source():
    from tests.unit.test_phase28i_roof_member_calculations import (
        drawing_source as member_drawing_source,
    )

    data = member_drawing_source()
    plane = data.dxf_composition.roof.planes[0]
    raw, _ = source()
    declaration = deepcopy(raw["properties"]["frame_analysis"])
    declaration.update(roof_plane_id=str(plane["id"]),
        structure_layout_sha256=plane["properties"]["structure_bearings"]["structure_layout_sha256"],
        bearing_source_sha256=digest(plane["properties"]["structure_bearings"]))
    declaration["connection_end_details"] = [{
        "member_id": "M1", "point_mm": [1000., 1000., 2800.], "toward_mm": [3000., 1000., 2800.],
        "detail_ref": "Analytical calibration end A", "rating_ref": "Analytical 2.5-unit symmetric envelope",
        "symmetric_global_linear_limits": dict.fromkeys(("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm"), 2.5),
    }]
    plane["properties"]["frame_analysis"] = declaration
    return data


def test_actual_canonical_drawing_model_keeps_frame_demands_and_does_not_mutate_source():
    from app.services.generators.drawing_set_model import build_drawing_set_model

    data = drawing_source()
    before = deepcopy(data.dxf_composition.roof.planes)
    model = build_drawing_set_model(data).to_payload()
    plane, = model["composition"]["roof"]["planes"]
    assert "frame_analysis_report" in plane["properties"], "DRAWING_HANDOFF_DROPS_FRAME_DEMANDS"
    result = plane["properties"]["frame_analysis_report"]
    assert result["members"][0]["combinations"]["D"]["midspan_local_displacement_m"][1] == pytest.approx(-.000625)
    assert data.dxf_composition.roof.planes == before


def test_drawing_intake_rejects_incomplete_frame_analysis_source():
    from app.services.generators.drawing_set_model import (
        DrawingSetModelError,
        build_drawing_set_model,
    )

    data = drawing_source()
    data.dxf_composition.roof.planes[0]["properties"]["frame_analysis"]["members"] = []
    with pytest.raises(DrawingSetModelError, match="ROOF_FRAME_ANALYSIS.*members"):
        build_drawing_set_model(data)


def rebind(plane):
    from app.services.generators.roof_structure_model import (
        validate_roof_structure_layout,
    )

    props = plane["properties"]
    layout_hash = validate_roof_structure_layout(plane).layout_sha256
    props["structure_bearings"]["structure_layout_sha256"] = layout_hash
    props["frame_analysis"].update(structure_layout_sha256=layout_hash,
        bearing_source_sha256=digest(props["structure_bearings"]))


def test_real_inclined_axis_uses_actual_column_levels_and_projected_z_depth():
    plane, composition = source()
    plane["properties"]["structure_layout"]["members"][0]["axis_mm"][0][2] -= 1000.
    composition["columns"][0]["height_mm"] -= 1000.
    rebind(plane)
    result = analyze(plane, composition)
    member, = result["members"]
    length, projection = math.sqrt(5), 2/math.sqrt(5)
    assert member["span_m"] == pytest.approx(length)
    assert member["section_depth_global"] == pytest.approx([-1/math.sqrt(5), 0., projection])
    assert member["combinations"]["D"]["midspan_local_displacement_m"][1] == pytest.approx(
        -5*2*projection*length**4/(384*10000*1000/15000))
    assert [node["reactions"]["D"][2] for node in result["nodes"]] == pytest.approx([length, length])


def test_linearly_varying_load_uses_exact_resultant_and_reversed_source_stays_physical():
    plane, composition = source()
    load = plane["properties"]["frame_analysis"]["member_loads"][0]
    load.update(w1_kn_m=-1., w2_kn_m=-3.)
    first = analyze(plane, composition)
    assert [node["reactions"]["D"][2] for node in first["nodes"]] == pytest.approx([5/3, 7/3])
    plane["properties"]["structure_layout"]["members"][0]["axis_mm"].reverse()
    for seat in plane["properties"]["structure_bearings"]["bearings"]:
        seat["member_station"] = 1-seat["member_station"]
    load.update(w1_kn_m=-3., w2_kn_m=-1.)
    rebind(plane)
    second = analyze(plane, composition)
    for before, after in zip(first["nodes"], second["nodes"], strict=True):
        assert before["point_mm"] == after["point_mm"]
        for case in ("D", "uplift"):
            assert before["reactions"][case] == pytest.approx(after["reactions"][case], abs=1e-9)


@pytest.mark.parametrize("disconnected", [False, True], ids=["connected", "disconnected"])
def test_frame_join_is_real_shared_geometry_not_an_automatic_stabilising_support(disconnected):
    plane, composition = source()
    props = plane["properties"]
    first, = props["structure_layout"]["members"]
    second = deepcopy(first)
    second["id"] = "M2"
    first["axis_mm"][1][0] = 2000.
    second["axis_mm"][0][0] = 2000.
    if disconnected:
        for point in second["axis_mm"]:
            point[1] += 500.
        # Retain the real end bearing on M1; M2 has no actual support or joint.
        first["axis_mm"][1][0] = 3000.
    else:
        props["structure_bearings"]["bearings"][1]["member_id"] = "M2"
    props["structure_layout"]["members"].append(second)
    declaration = props["frame_analysis"]
    row = deepcopy(declaration["members"][0])
    row["member_id"] = "M2"
    declaration["members"].append(row)
    for row in deepcopy(declaration["member_loads"]):
        row.update(id=row["id"]+"-2", member_id="M2")
        declaration["member_loads"].append(row)
    rebind(plane)
    if disconnected:
        with pytest.raises(ValueError, match="ROOF_FRAME_ANALYSIS.*solver"):
            analyze(plane, composition)
    else:
        report = analyze(plane, composition)
        assert len(report["members"]) == 2 and len(report["nodes"]) == 3
        joint, = [node for node in report["nodes"] if node["point_mm"][0] == 2000.]
        assert joint["displacements"]["D"][2] == pytest.approx(-.000625)
        assert joint["reactions"]["D"] == pytest.approx([0.]*6, abs=1e-9)


@pytest.fixture(scope="module")
def saved_frame_package(tmp_path_factory):
    from zipfile import ZipFile

    from tests.helpers.declared_trace_sources import real_trace_export

    path = tmp_path_factory.mktemp("frame-analysis")/"declared-unit-cad.zip"
    path.write_bytes(real_trace_export(drawing_source()))
    with ZipFile(path) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle


@pytest.fixture(scope="module")
def saved_weld_package(tmp_path_factory):
    from zipfile import ZipFile

    from tests.helpers.declared_trace_sources import real_trace_export

    data = drawing_source()
    add_weld_source(data.dxf_composition.roof.planes[0])
    path = tmp_path_factory.mktemp("frame-welds")/"declared-weld-cad.zip"
    path.write_bytes(real_trace_export(data))
    with ZipFile(path) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle


def test_saved_cad_preserves_weld_geometry_and_recomputed_end_checks(saved_weld_package):
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest, bundle = saved_weld_package
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane, = model["composition"]["roof"]["planes"]
    raw = plane["properties"]["frame_analysis"]["connection_end_details"][0]["fillet_weld_group"]
    report = plane["properties"]["frame_analysis_report"]
    weld = report["member_on_joint_global_actions"]["N0000"][0]["connection_end_check"]["fillet_weld_report"]
    assert [row["points_mm"] for row in weld["effective_welds"]] == [
        row["points_mm"] for row in raw["segments_mm"]]
    assert weld["area_mm2"] == pytest.approx(2*100*4)
    assert weld["combinations"]["D"]["maximum_stress_mpa"] == pytest.approx(2.5)
    assert weld["combinations"]["uplift"]["maximum_stress_mpa"] == pytest.approx(3.75)
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"]
    result, errors = _read_roof_edge_source(manifest, bundle)
    assert result is not None and not errors, errors


@pytest.mark.parametrize("defect", ["printed_value", "text_height"])
def test_saved_reader_checks_visible_weld_note_values_and_paper_height(saved_weld_package, defect):
    import io

    import ezdxf

    from app.services.calculators.roof_connection_welds import (
        CONNECTION_NOTE_MARKER,
        connection_note_lines,
    )
    from app.services.generators.drawing_sheet_scorecard import (
        _check_roof_edge_inventory,
        _read_roof_edge_source,
    )
    from tests.helpers.report_rcp_cad import data, markers

    manifest, bundle = saved_weld_package
    source, errors = _read_roof_edge_source(manifest, bundle)
    assert not errors
    record, = [row for row in manifest["floors"] if any(
        sheet["layout_name"] == "ROOF-PLAN" for sheet in row["auxiliary_sheets"])]
    document = ezdxf.read(io.StringIO(bundle[record["dxf_file"]].decode("utf-8-sig")))
    entities = [entity for entity in document.modelspace() if data(entity).get("sheet_layout") == "ROOF-PLAN"]
    note, = [entity for entity in entities if CONNECTION_NOTE_MARKER in markers(entity)]
    plane, = source.values()
    assert tuple(note.plain_text(split=True)) == connection_note_lines(plane["_frame_report"])
    baseline, _ = _check_roof_edge_inventory(document, entities, source, "ROOF-PLAN")
    assert not any("roof_connection_note" in issue for issue in baseline), baseline
    if defect == "printed_value":
        note.text += r"\PALTERED RESULT"
        diagnostic = "printed_values"
    else:
        note.dxf.char_height = .01
        diagnostic = "paper_bounds_or_text_height"
    failures, _ = _check_roof_edge_inventory(document, entities, source, "ROOF-PLAN")
    assert any("roof_connection_note" in issue and issue.endswith(diagnostic) for issue in failures), failures


@pytest.mark.parametrize("defect", ["length", "strength", "stress", "raw_throat", "missing_end"])
def test_saved_reader_rejects_rehashed_weld_corruption(saved_weld_package, defect):
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    original_manifest, original_bundle = saved_weld_package
    manifest, bundle = deepcopy(original_manifest), dict(original_bundle)
    registry = manifest["drawing_set"]
    path = registry["proofs"]["model"]
    model = json.loads(bundle[path])
    props = model["composition"]["roof"]["planes"][0]["properties"]
    check = props["frame_analysis_report"]["member_on_joint_global_actions"]["N0000"][0]["connection_end_check"]
    weld = check["fillet_weld_report"]
    if defect == "length":
        weld["effective_welds"][0]["length_mm"] += 10.
    elif defect == "strength":
        weld["combinations"]["D"]["resistance_mpa"] *= 2
    elif defect == "stress":
        weld["combinations"]["D"]["maximum_stress_mpa"] = 0.
    elif defect == "raw_throat":
        props["frame_analysis"]["connection_end_details"][0]["fillet_weld_group"]["throat_mm"] = 3.
    else:
        props["frame_analysis_report"]["connection_end_coverage"][1]["status"] = "within_declared_envelope"
    model["model_hash"] = registry["model_hash"] = drawing_set_semantic_hash(
        schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
    bundle[path] = json.dumps(model).encode()
    registry["proof_hashes"]["model"] = hashlib.sha256(bundle[path]).hexdigest()
    result, errors = _read_roof_edge_source(manifest, bundle)
    assert result is None and any("ROOF_FRAME_ANALYSIS" in error for error in errors), errors


def test_real_spatial_branch_transfers_torsion_at_a_source_axis_joint():
    plane, composition = source()
    props = plane["properties"]
    branch = deepcopy(props["structure_layout"]["members"][0])
    branch.update(id="M2", axis_mm=[[2000., 1000., 2800.], [2000., 1500., 2800.]])
    props["structure_layout"]["members"].append(branch)
    declaration = props["frame_analysis"]
    row = deepcopy(declaration["members"][0])
    row["member_id"] = "M2"
    declaration["members"].append(row)
    for row in deepcopy(declaration["member_loads"]):
        row.update(id=row["id"]+"-2", member_id="M2")
        declaration["member_loads"].append(row)
    rebind(plane)
    report = analyze(plane, composition)
    main, = [row for row in report["members"] if row["member_id"] == "M1"]
    assert max(map(abs, main["combinations"]["D"]["torque_x_knm"])) == pytest.approx(.25)
    assert sum(node["reactions"]["D"][2] for node in report["nodes"]) == pytest.approx(5.)
    assert sum(node["reactions"]["D"][3] for node in report["nodes"]) == pytest.approx(.25)
    assert report["equilibrium"]["D"]["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-9)


@pytest.mark.parametrize("triangular", [False, True], ids=["uniform", "triangular"])
def test_displacement_range_uses_actual_extremum_not_a_sampled_or_midspan_estimate(triangular):
    plane, composition = source()
    if triangular:
        plane["properties"]["frame_analysis"]["member_loads"][0].update(w1_kn_m=0., w2_kn_m=-3.)
        length, peak = 2., 3.
        position = length*math.sqrt(1-2*math.sqrt(30)/15)
        reaction, slope = peak*length/6, peak/length
        c1 = -7*peak*length**3/360
        expected = (reaction*position**3/6-slope*position**5/120+c1*position)/(10000*1000/15000)
    else:
        expected = -.000625
    report = analyze(plane, composition)
    result = report["members"][0]["combinations"]["D"]
    lower, upper = result["local_dy_range_m"]
    assert lower == pytest.approx(expected, rel=1e-10, abs=1e-12)
    assert upper == pytest.approx(0., abs=1e-12)
    assert lower-1e-12 <= result["midspan_local_displacement_m"][1] <= upper+1e-12


def test_delivered_real_unit_cad_keeps_frame_results_and_source_gaps(saved_frame_package):
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    manifest, bundle = saved_frame_package
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane, = model["composition"]["roof"]["planes"]
    report = plane["properties"]["frame_analysis_report"]
    assert report["members"][0]["span_m"] == 2.
    assert [row["status"] for row in report["connection_end_coverage"]] == ["capacity_shortfall", "missing_detail"]
    end = report["member_on_joint_global_actions"]["N0000"][0]
    assert end["connection_end_check"]["utilization_by_combination"] == pytest.approx({"D": .8, "uplift": 1.2})
    assert report["whole_roof_approval"] is False
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in plane["properties"]["gaps"]
    result, errors = _read_roof_edge_source(manifest, bundle)
    assert result is not None and str(plane["id"]) in result and not errors


@pytest.mark.parametrize("change", [
    "missing", "hash", "span", "force", "displacement", "reaction", "bearing_binding", "contact_demand",
    "connection_coverage", "connection_limit", "connection_utilization", "joint_force",
])
def test_saved_reader_rejects_frame_corruption_even_after_model_and_manifest_rehash(saved_frame_package, change):
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash
    from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

    original_manifest, original_bundle = saved_frame_package
    manifest, bundle = deepcopy(original_manifest), dict(original_bundle)
    registry = manifest["drawing_set"]
    path = registry["proofs"]["model"]
    model = json.loads(bundle[path])
    props = model["composition"]["roof"]["planes"][0]["properties"]
    report = props["frame_analysis_report"]
    if change == "missing":
        del props["frame_analysis_report"]
    elif change == "hash":
        report["source_sha256"] = "0"*64
    elif change == "span":
        report["members"][0]["span_m"] += .01
    elif change == "force":
        report["members"][0]["combinations"]["D"]["moment_z_knm"][0] += .01
    elif change == "displacement":
        report["members"][0]["combinations"]["D"]["midspan_local_displacement_m"][1] += .01
    elif change == "reaction":
        report["nodes"][0]["reactions"]["D"][2] += .01
    elif change == "bearing_binding":
        report["bearing_nodes"]["B1"]["column_id"] = report["bearing_nodes"]["B2"]["column_id"]
    elif change == "contact_demand":
        report["bearing_contact_demands"]["B1"]["combinations"]["D"]["moment_knm"][0] += .01
    elif change == "connection_coverage":
        report["connection_end_coverage"][1]["status"] = "within_declared_envelope"
    elif change == "connection_limit":
        report["member_on_joint_global_actions"]["N0000"][0]["connection_end_check"]["symmetric_global_linear_limits"]["fz_kn"] = 100.
    elif change == "connection_utilization":
        report["member_on_joint_global_actions"]["N0000"][0]["connection_end_check"]["utilization_by_combination"]["uplift"] = .1
    elif change == "joint_force":
        report["member_on_joint_global_actions"]["N0000"][0]["combinations"]["D"][2] += 1.
    model["model_hash"] = registry["model_hash"] = drawing_set_semantic_hash(
        schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
    bundle[path] = json.dumps(model).encode()
    registry["proof_hashes"]["model"] = hashlib.sha256(bundle[path]).hexdigest()
    result, errors = _read_roof_edge_source(manifest, bundle)
    assert result is None and any("ROOF_FRAME_ANALYSIS" in error for error in errors), errors


def test_physical_member_weight_uses_cut_interval_and_exact_piecewise_displacement():
    plane, composition = source()
    props = plane["properties"]
    frame = props["frame_analysis"]
    frame["schema"] = "scaffold.roof_frame_analysis/2"
    frame["section_fit"] = {
        "schema": "scaffold.roof_member_section_fit/2", "basis_ref": "Analytical asymmetric square cuts",
        "cuts": {"M1": {"start_mm": 100., "end_mm": 500.}},
    }
    frame["load_cases"].append("SELF_WEIGHT")
    frame["load_combinations"]["physical"] = {"SELF_WEIGHT": 1.}
    frame["physical_member_self_weight"] = {
        "schema": "scaffold.roof_physical_member_self_weight/1", "case": "SELF_WEIGHT",
    }
    before = deepcopy((plane, composition))
    report = analyze(plane, composition)
    assert (plane, composition) == before
    weight = report["physical_member_self_weight"]
    member = weight["members"]["M1"]
    assert member["body_length_mm"] == pytest.approx(1400.)
    assert member["centroid_mm"] == pytest.approx([1800., 1000., 2800.])
    assert member["body_volume_m3"] == pytest.approx(.028)
    assert weight["total_weight_kn"] == pytest.approx(.14)
    assert weight["analytical_axis_weight_kn"] == pytest.approx(.2)
    assert report["equilibrium"]["physical"]["applied_force_kn"] == pytest.approx([0., 0., -.14])
    assert report["equilibrium"]["physical"]["applied_moment_knm"] == pytest.approx([-.14, .252, 0.])
    assert [n["reactions"]["physical"][2] for n in report["nodes"]] == pytest.approx([.084, .056])
    result = report["members"][0]["combinations"]["physical"]
    # Independent Macaulay solution: uniform load on [0.1, 1.5] m only.
    a, b, q, r, length = .1, 1.5, .1, .084, 2.
    ei = 10000.*1000./15000.
    def numerator(x):
        return r*x**3/6-q*max(x-a, 0.)**4/24+q*max(x-b, 0.)**4/24
    c = -numerator(length)/length
    def slope(x):
        return r*x*x/2-q*max(x-a, 0.)**3/6+q*max(x-b, 0.)**3/6+c
    lo, hi = 0., length
    for _ in range(70):
        mid = (lo+hi)/2
        if slope(mid) < 0.:
            lo = mid
        else:
            hi = mid
    peak = (lo+hi)/2
    assert result["local_dy_range_m"] == pytest.approx([(numerator(peak)+c*peak)/ei, 0.], abs=1e-12)
    assert result["midspan_local_displacement_m"][1] == pytest.approx((numerator(1.)+c)/ei, abs=1e-12)
    assert max(map(abs, result["moment_z_knm"])) == pytest.approx(r*(a+r/q)-q*(r/q)**2/2)
    assert not report["capacity_approval"]
    props["frame_analysis_report"] = report
    assert analyze(json.loads(json.dumps(plane, sort_keys=True)), composition) == report
    frame["section_fit"]["cuts"]["M1"]["start_mm"] += 10.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    del props["frame_analysis_report"]
    frame["member_loads"].append({"id": "duplicate-weight", "member_id": "M1",
        "case": "SELF_WEIGHT", "direction": "FZ", "w1_kn_m": -.1, "w2_kn_m": -.1})
    with pytest.raises(ValueError, match="physical_member_self_weight.*explicit member load"):
        analyze(plane, composition)


def test_bearing_link_rating_requires_issued_application_and_signed_combined_limits(tmp_path, monkeypatch):
    # Isolated assessment calibration, not a Batch B design/rating. The
    # synthetic wrenches represent a 1 kN link supporting a 2 kN roof action.
    from app.services.calculators import roof_fitted_joints as joints
    from app.services.calculators.roof_connection_welds import connection_note_lines

    monkeypatch.setattr(joints, "RATING_SCHEDULES", tmp_path)
    frame = {"roof_plane_id": "CALIBRATION", "load_combinations": {"G": {"D": 1.}}}
    node = {"point_mm": [0., 0., 100.], "ends": [
        {"member_id": "M1", "end": "start", "actions": {"G": [0., 0., -2., 0., 0., 0.]}}]}
    link = {
        "scope": "declared_vertical_finite_elastic_link_demand_only",
        "component_id": "CAL-LINK", "basis_ref": "Analytical assessment calibration",
        "source_sha256": "a"*64, "axis_point_mm": [0., 0., 100.],
        "contact_mm": [0., 0., 0.], "length_mm": 100.,
        "section": {"diameter_mm": 100.}, "case": "D", "weight_kn": 1.,
        "restraints_at_contact": dict(DX=True, DY=True, DZ=True, RX=False, RY=False, RZ=False),
        "axis_actions": {"G": [0., 0., 2., 0., 0., 0.]},
        "contact_node": {"displacements": {"G": [0., 0., 0., -.002, 0., 0.]}},
    }
    member_result = {
        "linear_section_interaction": {"utilization_upper_bound": .1, "within_table": True},
        "rhs_member_stability_check": {"equation_6_61_upper_bound": .1, "equation_6_62_upper_bound": .1,
                                       "within_table_and_factor_bounds": True},
        "rhs_shear_torsion_screen": {"sum_of_absolute_ratios": .1},
        **{f"local_{axis}_range_m": [0., 0.] for axis in ("dx", "dy", "dz")},
    }
    report = {
        "bearing_nodes": {"B1": {"node_id": "N1", "column_id": "C1", "member_id": "M1"}},
        "bearing_links": {"B1": link},
        "bearing_contact_demands": {"B1": {
            "contact_mm": [0., 0., 0.],
            "combinations": {"G": {"force_kn": [0., 0., -3.], "moment_knm": [0., 0., 0.]}},
            "seat_footprint": {"method": "fitted_assembly_plate_overlap", "gross_overlap_mm2": 22500.},
            "vertical_check": {"combinations": {"G": {"passes": True}}},
            "contact_envelope_check": {"combinations": {"G": {"passes": True}}},
        }},
        "members": [{"member_id": "M1", "span_m": 2., "combinations": {"G": member_result}}],
    }

    def check():
        return joints.assess_fitted_joints(frame, deepcopy(report), {"N1": deepcopy(node)})

    baseline = check()
    assert baseline["unverified_bearing_links"] == ["B1"]
    assert not baseline["preliminary_source_complete"]
    document = b"Isolated analytical method calibration; not an issued project design"
    document_digest = hashlib.sha256(document).hexdigest()
    doc_path = tmp_path / "documents" / document_digest
    doc_path.parent.mkdir()
    doc_path.write_bytes(document)
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    def signed(keys, magnitude):
        return {sign: dict.fromkeys(keys, magnitude) for sign in ("positive", "negative")}

    refs = {"detail_ref": "Analytical method control", "rating_ref": "Test L1 envelope", "revision": "1",
            "source_document_sha256": document_digest, "assembly_materials_ref": "Analytical calibration",
            "restraint_and_offset_model_ref": "Analytical contact datum"}
    schedule = {
        "schema": "scaffold.roof_simultaneous_joint_envelopes/1",
        "frame_basis_sha256": baseline["frame_basis_sha256"], "load_basis_ref": "Analytical D",
        "strength_combinations": ["G"], "serviceability_combinations": ["G"],
        "serviceability": {"basis_ref": "Calibration only", "span_ratio": 100., "maximum_displacement_mm": 10.},
        "nodes": {"N1": {**refs, "application_sha256": baseline["nodes"]["N1"]["application_sha256"],
                        "interfaces": {"M1:start": signed(axes, 10.), "bearing:B1": signed(axes, 10.)}}},
    }

    def install(record):
        payload = json.dumps(record, sort_keys=True).encode()
        checksum = hashlib.sha256(payload).hexdigest()
        (tmp_path / (checksum+".json")).write_bytes(payload)
        frame["joint_assessment"] = checksum

    install(schedule)
    legacy = check()
    assert not legacy["preliminary_source_complete"]
    assert legacy["unverified_bearing_links"] == ["B1"]
    schedule["schema"] = "scaffold.roof_simultaneous_joint_envelopes/2"
    schedule["bearing_links"] = {}
    install(schedule)
    assert not check()["preliminary_source_complete"]
    entry = {
        **refs, "schema": "scaffold.roof_bearing_link_envelope/1",
        "application_sha256": joints.bearing_link_application_sha256(baseline["frame_basis_sha256"], "B1", link),
        "interfaces": {"axis_on_roof": signed(axes, 10.), "contact_on_support": signed(axes, 10.)},
        "contact_rotations": signed(("rx_rad", "ry_rad", "rz_rad"), .01),
    }
    schedule["bearing_links"]["B1"] = entry
    install(schedule)
    complete = check()
    assert complete["preliminary_source_complete"]
    assert complete["unverified_bearing_links"] == []
    assert complete["bearing_link_shortfalls"] == []
    assert complete["bearing_link_checks"]["B1"]["utilization_by_combination"] == pytest.approx({"G": .7})
    assert any("WITHIN DECLARED LINK LIMITS" in note for note in
               connection_note_lines({**report, "fitted_joints": complete}))
    entry["contact_rotations"]["negative"]["rx_rad"] = .001
    install(schedule)
    rejected = check()
    assert rejected["bearing_link_shortfalls"] == ["B1"]
    assert not rejected["preliminary_source_complete"]
    assert any("SHORTFALL" in note for note in connection_note_lines({**report, "fitted_joints": rejected}))
    entry["contact_rotations"]["negative"]["rx_rad"] = 0.
    install(schedule)
    assert check()["bearing_link_checks"]["B1"]["utilization_by_combination"] == {"G": None}
    entry["contact_rotations"]["negative"]["rx_rad"] = .01
    entry["application_sha256"] = "b"*64
    install(schedule)
    with pytest.raises(ValueError, match="bearing link.*application"):
        check()
    entry["application_sha256"] = joints.bearing_link_application_sha256(baseline["frame_basis_sha256"], "B1", link)
    entry["interfaces"].pop("contact_on_support")
    install(schedule)
    with pytest.raises(ValueError, match="both bearing link interfaces"):
        check()
    entry["interfaces"]["contact_on_support"] = signed(axes, 10.)
    schedule["bearing_links"]["UNKNOWN"] = deepcopy(entry)
    install(schedule)
    with pytest.raises(ValueError, match="actual bearing links"):
        check()
    schedule["bearing_links"].pop("UNKNOWN")
    install(schedule)
    doc_path.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="engineering document"):
        check()


def test_mobile_bearing_link_requires_simultaneous_signed_translation_envelope(tmp_path, monkeypatch):
    # Method calibration only: no project-specific hardware or capacity rating.
    from app.services.calculators import roof_fitted_joints as joints

    monkeypatch.setattr(joints, "RATING_SCHEDULES", tmp_path)
    payload = b"Independent method control, not a project assembly rating"
    digest = hashlib.sha256(payload).hexdigest()
    document = tmp_path / "documents" / digest
    document.parent.mkdir()
    document.write_bytes(payload)
    application = "a" * 64
    actions = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    def signed(keys, value):
        return {sign: dict.fromkeys(keys, value) for sign in ("positive", "negative")}

    link = {
        "restraints_at_contact": dict(DX=False, DY=True, DZ=True, RX=False, RY=False, RZ=False),
        "axis_actions": {"UP": [0., 0., -2., 0., 0., 0.]},
        "contact_node": {"displacements": {"UP": [-.002, 0., 0., .001, 0., 0.]}},
    }
    contact = {"combinations": {"UP": {"force_kn": [0., 0., 2.], "moment_knm": [0., 0., 0.]}}}
    rating = {
        "schema": "scaffold.roof_bearing_link_envelope/1", "application_sha256": application,
        "detail_ref": "Method", "rating_ref": "Method", "revision": "1",
        "source_document_sha256": digest, "assembly_materials_ref": "Method",
        "restraint_and_offset_model_ref": "Method",
        "interfaces": {"axis_on_roof": signed(actions, 20.), "contact_on_support": signed(actions, 20.)},
        "contact_rotations": signed(("rx_rad", "ry_rad", "rz_rad"), .01),
    }
    def check():
        return joints._bearing_link_utilizations(application, link, contact, rating, {"UP"}, set())

    with pytest.raises(ValueError, match="translation"):
        check()
    # A free translational DOF requires rated movement even with zero demand.
    link["contact_node"]["displacements"]["UP"][0] = 0.
    with pytest.raises(ValueError, match="translation"):
        check()
    link["contact_node"]["displacements"]["UP"][0] = -.002
    rating["schema"] = "scaffold.roof_bearing_link_envelope/2"
    rating["contact_translations"] = signed(("dx_m", "dy_m", "dz_m"), .01)
    assert check() == pytest.approx({"UP": .5})
    rating["contact_translations"]["negative"]["dx_m"] = .002
    assert check() == pytest.approx({"UP": 1.3})
    rating["contact_translations"]["negative"]["dx_m"] = 0.
    assert check() == {"UP": None}
    link["contact_node"]["displacements"]["UP"][0] = .002
    assert check() == pytest.approx({"UP": .5})
    rating["contact_translations"]["positive"]["dx_m"] = -1.
    with pytest.raises(ValueError, match="negative bearing link limit"):
        check()
    rating["contact_translations"]["positive"]["dx_m"] = .01
    rating["contact_translations"]["positive"].pop("dy_m")
    with pytest.raises(ValueError, match="all bearing link"):
        check()


def test_opt_in_cut_body_chord_deflection_is_not_absolute_displacement():
    plane, composition = source()
    props = plane["properties"]
    frame = props["frame_analysis"]
    frame["schema"] = "scaffold.roof_frame_analysis/2"
    frame["section_fit"] = {
        "schema": "scaffold.roof_member_section_fit/2", "basis_ref": "Independent cut-body analytic beam",
        "cuts": {"M1": {"start_mm": 100., "end_mm": 500.}},
    }
    frame["load_cases"].append("SELF_WEIGHT")
    frame["load_combinations"]["physical"] = {"SELF_WEIGHT": 1.}
    frame["physical_member_self_weight"] = {
        "schema": "scaffold.roof_physical_member_self_weight/1", "case": "SELF_WEIGHT",
    }
    baseline = analyze(plane, composition)
    assert "relative_deflection_diagnostics" not in baseline
    props["frame_analysis_report"] = deepcopy(baseline)
    assert analyze(plane, composition) == baseline
    del props["frame_analysis_report"]
    frame["relative_deflection_diagnostics"] = {
        "schema": "scaffold.roof_relative_deflection_diagnostics/1",
        "basis_ref": "Analytical chord diagnostic, not a serviceability limit",
    }
    saved = deepcopy((plane, composition))
    report = analyze(plane, composition)
    assert (plane, composition) == saved
    row = report["members"][0]["combinations"]["physical"]
    before = baseline["members"][0]["combinations"]["physical"]
    assert row["local_dy_range_m"] == before["local_dy_range_m"]
    diag = row["relative_deflection_diagnostics"]
    assert diag["body_station_interval_m"] == pytest.approx([.1, 1.5])
    # Independent Macaulay solution: subtract the line between the *cut*
    # body ends, not the nominal support axes.
    a, b, q, r, length = .1, 1.5, .1, .084, 2.
    ei = 10000.*1000./15000.
    def numerator(x):
        return r*x**3/6-q*max(x-a, 0.)**4/24+q*max(x-b, 0.)**4/24
    c = -numerator(length)/length
    def v(x):
        return (numerator(x)+c*x)/ei
    slope = (v(b)-v(a))/(b-a)
    def relative(x):
        return v(x)-v(a)-(x-a)*slope
    def derivative(x):
        return (r*x*x/2-q*max(x-a, 0.)**3/6+q*max(x-b, 0.)**3/6+c)/ei-slope
    lo, hi = a, b
    for _ in range(70):
        mid = (lo+hi)/2
        if derivative(mid) < 0.:
            lo = mid
        else:
            hi = mid
    minimum = relative((lo+hi)/2)
    assert diag["local_dy_range_m"] == pytest.approx([minimum, 0.], abs=1e-12)
    assert diag["local_dz_range_m"] == pytest.approx([0., 0.], abs=1e-12)
    assert abs(minimum) < abs(before["local_dy_range_m"][0])
    assert diag["transverse_upper_bound_m"] == pytest.approx(abs(minimum), abs=1e-12)
    assert not report["relative_deflection_diagnostics"]["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    props["frame_analysis_report"] = deepcopy(report)
    assert analyze(json.loads(json.dumps(plane, sort_keys=True)), composition) == report
    props["frame_analysis_report"]["members"][0]["combinations"]["physical"]["relative_deflection_diagnostics"]["transverse_upper_bound_m"] = 0.
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    del props["frame_analysis_report"]
    frame["relative_deflection_diagnostics"]["schema"] = "wrong"
    with pytest.raises(ValueError, match="relative_deflection_diagnostics"):
        analyze(plane, composition)


def test_directional_weld_method_uses_actual_external_throat_and_preserves_legacy():
    from app.services.calculators.roof_connection_welds import fillet_weld_group_checks
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    plane, composition = source()
    weld = add_weld_source(plane)
    props = plane["properties"]
    member, = validate_roof_structure_layout(plane).members
    args = {"member": member, "section": props["frame_analysis"]["members"][0]["section"],
            "catalog": props["structure_layout"]["catalog_section"],
            "origin_mm": (1000., 1000., 2800.), "toward_mm": (3000., 1000., 2800.),
            "depth_direction": [0., 0., 1.],
            "actions": {"AXIAL": [80., 0., 0., 0., 0., 0.], "ALONG": [0., 0., 80., 0., 0., 0.],
                        "REVERSE": [-80., 0., 0., 0., 0., 0.], "SHORT": [300., 0., 0., 0., 0., 0.]}}
    old = fillet_weld_group_checks(weld, **args)
    source_before = deepcopy(weld)
    legacy_report = analyze(plane, composition)
    weld.update(schema="scaffold.roof_connection_fillet_welds/2",
                geometry="external_right_angle_equal_leg",
                directional_basis_ref="EN 1993-1-8:2005 4.5.3.2 Eq 4.1; nominal analytical detail")
    report = fillet_weld_group_checks(weld, **args)
    assert report["schema"] == "scaffold.roof_connection_fillet_weld_report/2"
    results = report["combinations"]
    # Independent equilibrium: F=80 kN, two 100x4 mm throat areas,
    # 100 MPa axial traction. Throats at 45 degrees to member axis;
    # sigma_perp = tau_perp = 100/sqrt(2), tau_parallel = 0.
    eq_limit = 470./(.9*1.25)
    normal_limit = .9*470./1.25
    assert results["AXIAL"]["maximum_equivalent_stress_mpa"] == pytest.approx(100.*math.sqrt(2.))
    assert results["AXIAL"]["maximum_abs_normal_stress_mpa"] == pytest.approx(100./math.sqrt(2.))
    assert results["AXIAL"]["utilization"] == pytest.approx(max(100.*math.sqrt(2.)/eq_limit,100./math.sqrt(2.)/normal_limit))
    assert results["ALONG"]["utilization"] == pytest.approx(100.*math.sqrt(3.)/eq_limit)
    assert results["REVERSE"]["utilization"] == pytest.approx(results["AXIAL"]["utilization"])
    assert results["AXIAL"]["simplified_utilization"] == pytest.approx(old["combinations"]["AXIAL"]["utilization"])
    assert not results["SHORT"]["passes"]
    assert all(row["utilization"] == pytest.approx(row["maximum_stress_mpa"]/row["resistance_mpa"])
               for row in results.values())
    assert report["area_mm2"] == old["area_mm2"]
    assert report["inertia_mm4"] == old["inertia_mm4"]
    assert report["effective_welds"] == old["effective_welds"]
    from app.services.calculators.roof_connection_welds import connection_note_lines
    actual = analyze(plane, composition)
    assert actual["capacity_approval"] is False
    assert any("DIRECTIONAL" in line for line in connection_note_lines(actual))
    props["frame_analysis_report"] = deepcopy(actual)
    assert analyze(json.loads(json.dumps(plane, sort_keys=True)), composition) == actual
    props["frame_analysis_report"].pop("member_on_joint_global_actions")
    with pytest.raises(ValueError, match="saved analysis differs"):
        analyze(plane, composition)
    props.pop("frame_analysis_report")
    weld["geometry"] = "unknown"
    with pytest.raises(ValueError, match="external right-angle equal-leg"):
        analyze(plane, composition)
    weld.clear()
    weld.update(source_before)
    assert analyze(plane, composition) == legacy_report
