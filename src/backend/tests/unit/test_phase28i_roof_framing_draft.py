"""Independent geometric candidates, never a selected structural roof design."""
import hashlib
import json
import math
from copy import deepcopy

import pytest

from app.services.calculators.roof_geometry import solve_rectangular_roof
from app.services.generators.roof_bearing_model import validate_roof_bearings
from app.services.generators.roof_structure_model import validate_roof_structure_layout


def source(*, swap=False, overhang=0., declared=False):
    solved = solve_rectangular_roof(
        footprint_mm=[(0., 0.), (6000., 0.), (6000., 4000.), (0., 4000.)],
        roof_type="gable_roof", slope_deg=30., eave_elevation_mm=3000.,
        overhang_mm=overhang)
    if swap:
        solved = solve_rectangular_roof(
            footprint_mm=[(0., 0.), (4000., 0.), (4000., 6000.), (0., 6000.)],
            roof_type="gable_roof", slope_deg=30., eave_elevation_mm=3000.,
            overhang_mm=overhang)
    if declared:
        from app.services.calculators.roof_geometry import solve_declared_gable_roof
        footprint = deepcopy(solved["inputs"]["footprint_mm"])
        footprint.insert(1, [(footprint[0][i]+footprint[1][i])/2 for i in (0, 1)])
        solved = solve_declared_gable_roof(footprint_mm=footprint,
            roof_type="gable_roof", slope_deg=30., slope_direction_deg=0. if swap else 90.,
            eave_elevation_mm=3000., overhang_mm=overhang)
    columns = [{"id": f"C{i}", "floor_id": "F1", "x_m": (y if swap else x)/1000,
                "y_m": (x if swap else y)/1000, "section_width_m": .2,
                "section_depth_m": .2, "height_m": 2.7}
               for i, (x, y) in enumerate(((0., 0.), (0., 4000.), (6000., 0.), (6000., 4000.)), 1)]
    roof = {"id": "R1", "floor_id": "F1", "source": "ai", "status": "preliminary",
            "design_run_id": None, "properties": {"solved_geometry": solved, "gaps": solved["gaps"]}}
    snapshot = {"project_id": "P1", "spec_id": "S1", "design_run_id": "RUN1",
                "floors": [{"id": "F1", "level_z_m": 0.}],
                "ancillary_geometry": {"roof_planes": [roof], "columns": columns}}
    profile = {"schema": "scaffold.roof_framing_draft_input/1", "profile_id": "ANALYTIC-GEOMETRY",
               "profile_version": "1", "basis_ref": "Independent geometric calibration; no capacity approval",
               "max_frame_spacing_mm": 2000., "max_purlin_spacing_mm": 1500., "roof_clearance_mm": 100.,
               "seed_section": {"kind": "solid_rectangle", "width_mm": 100., "depth_mm": 200., "material": "ANALYTIC-TIMBER",
                                "basis_ref": "Unapproved candidate section for geometry calibration"}}
    return snapshot, profile


def propose(snapshot, profile):
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    return propose_roof_framing(snapshot, profile)


def read(snapshot):
    from app.services.calculators.roof_framing_draft import read_roof_framing_basis
    return read_roof_framing_basis(snapshot)


def test_physical_bearing_replays_horizontal_seat_and_respects_end_cuts():
    from app.services.calculators.roof_framing_draft import _bearing_composition
    from app.services.generators.roof_bearing_model import (
        HORIZONTAL_SEAT_METHOD,
        HORIZONTAL_SEAT_SCHEMA,
    )

    snapshot, profile = source()
    frozen_old = propose(snapshot, profile)
    assert read(frozen_old)["declaration"] == profile
    profile["bearing_geometry"] = HORIZONTAL_SEAT_METHOD
    uncut = propose(snapshot, profile)
    plane, = uncut["ancillary_geometry"]["roof_planes"]
    props = plane["properties"]
    bearings = props["structure_bearings"]
    assert bearings["schema"] == HORIZONTAL_SEAT_SCHEMA
    assert all(row["seat_footprint"]["gross_overlap_mm2"] == pytest.approx(10000.) for row in bearings["bearings"])
    layout = {row["id"]: row for row in props["structure_layout"]["members"]}
    assert all(layout[row["member_id"]]["role"] == "eave_beam" for row in bearings["bearings"])
    picked = next(row for row in bearings["bearings"] if row["column_id"] == "C1")
    cut_id = picked["member_id"]
    assert picked["member_station"] == 0.
    cuts = {identity: {"start_mm": 0., "end_mm": 0.} for identity in layout}
    cuts[cut_id]["start_mm"] = 40.
    profile["gravity_analysis"] = {
        "basis_ref": "Analytical loads", "material_basis_ref": "Analytical material",
        "restraint_basis_ref": "Fixed supports", "section_basis_ref": "Analytical section",
        "elastic_modulus_mpa": 10000., "poisson_ratio": .3, "unit_weight_kn_m3": 5.,
        "torsion_m4": 1e-6, "projected_dead_kn_m2": .5, "projected_live_kn_m2": 1.,
        "restraints": dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True),
        "combinations": {"G": {"SELF_WEIGHT": 1., "COVERING_DEAD": 1., "ROOF_LIVE": 1.}},
        "section_fit_by_roof": {plane["id"]: {
            "schema": "scaffold.roof_member_section_fit/1", "basis_ref": "Analytical end cuts", "cuts": cuts,
        }},
    }
    trimmed = propose(snapshot, profile)
    assert read(trimmed)["declaration"] == profile
    trimmed_plane, = trimmed["ancillary_geometry"]["roof_planes"]
    area = next(row for row in trimmed_plane["properties"]["structure_bearings"]["bearings"] if row["column_id"] == "C1")
    assert area["seat_footprint"]["gross_overlap_mm2"] == pytest.approx(6000.)
    assert area["seat_footprint"]["centroid_mm"] == pytest.approx([70., 0., 2700.])
    composition = _bearing_composition("F1", 0., snapshot["ancillary_geometry"]["columns"])
    actual_plane = {**trimmed_plane, "vertices": [p[:2] for p in props["solved_geometry"]["boundary_mm"]]}
    actual_layout = validate_roof_structure_layout(actual_plane)
    checked = validate_roof_bearings(actual_plane, actual_layout, composition)
    assert next(row for row in checked if row.column_id == "C1").seat_footprint == area["seat_footprint"]
    area["seat_footprint"]["gross_overlap_mm2"] += 1.
    with pytest.raises(ValueError, match="physical eave seat differs"):
        validate_roof_bearings(actual_plane, actual_layout, composition)
    cuts[cut_id]["start_mm"] = 100.
    with pytest.raises(ValueError, match="no horizontal eave seat overlap"):
        propose(snapshot, profile)


def test_new_run_binds_declared_joint_weight_to_fitted_roof_and_frozen_frame():
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
    )
    from tests.helpers.roof_member_search import member_search_declaration

    snapshot, _ = source()
    original = deepcopy(snapshot)
    profile = next(row for row in member_search_declaration()["candidate_profiles"]
                   if row["profile_id"] == "RHS-PUBLISHED")
    plane, = propose(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    ids = [row["id"] for row in plane["properties"]["structure_layout"]["members"]]
    gravity = profile["gravity_analysis"]
    gravity["section_fit_by_roof"] = {"R1": {"schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical fitted-roof calibration",
        "cuts": {identity: {"start_mm": 0., "end_mm": 0.} for identity in ids}}}
    baseline = propose(snapshot, profile)
    before = calculate_draft_gravity_reactions(baseline, read(baseline))["R1"]
    weights = {"schema": "scaffold.roof_joint_self_weight/1", "case": "SELF_WEIGHT",
        "joints": [{"node_id": node["id"], "point_mm": node["point_mm"], "assembly_ref": "Analytic component",
                    "components": [{"id": node["id"]+":test", "volume_mm3": 2000000.,
                                    "density_kn_m3": 50., "material_basis_ref": "Analytical density",
                                    "centroid_mm": node["point_mm"]}]}
                   for node in before["nodes"]]}
    gravity["joint_self_weight_by_roof"] = {"R1": weights}
    frozen = propose(snapshot, profile)
    basis = read(frozen)
    report = calculate_draft_gravity_reactions(frozen, basis)["R1"]
    total = .1 * len(before["nodes"])
    assert report["joint_self_weight"]["total_weight_kn"] == pytest.approx(total)
    for case, factors in gravity["combinations"].items():
        expected = before["equilibrium"][case]["applied_force_kn"][2] - total*factors.get("SELF_WEIGHT", 0.)
        assert report["equilibrium"][case]["applied_force_kn"][2] == pytest.approx(expected)
    assert snapshot == original
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert read(json.loads(json.dumps(frozen, sort_keys=True))) == basis
    # Existing minimum-member-weight search cannot rank assemblies by an incomplete objective.
    search = member_search_declaration()
    search["candidate_profiles"] = [deepcopy(profile)]
    with pytest.raises(ValueError, match="joint self-weight requires a fitted assembly weight objective"):
        propose(snapshot, search)
    gravity["joint_self_weight_by_roof"]["R1"]["joints"][0]["components"][0]["volume_mm3"] *= 2.
    assert calculate_draft_gravity_reactions(frozen, read(frozen))["R1"] == report
    gravity["joint_self_weight_by_roof"]["OTHER"] = gravity["joint_self_weight_by_roof"].pop("R1")
    with pytest.raises(ValueError, match="joint_self_weight_by_roof.*actual roof IDs"):
        propose(snapshot, profile)


def test_new_run_selects_only_the_catalog_revision_bound_to_its_fitted_frame(tmp_path, monkeypatch):
    from app.services.calculators import roof_fitted_joints
    from app.services.calculators.roof_frame_analysis import _digest
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
    )
    from tests.helpers.roof_member_search import member_search_declaration

    monkeypatch.setattr(roof_fitted_joints, "RATING_SCHEDULES", tmp_path)
    snapshot, _ = source()
    declaration = member_search_declaration()
    profile = next(row for row in declaration["candidate_profiles"] if row["profile_id"] == "RHS-PUBLISHED")
    original = deepcopy(snapshot)
    roof, = propose(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    ids = [row["id"] for row in roof["properties"]["structure_layout"]["members"]]
    gravity = profile["gravity_analysis"]
    gravity["section_fit_by_roof"] = {"R1": {"schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical catalog selection calibration", "cuts": {i: {"start_mm": 0., "end_mm": 0.} for i in ids}}}
    baseline, = propose(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    frame = baseline["properties"]["frame_analysis"]
    # A catalog match alone cannot clear a missing assembly.
    schedule = {"schema": "scaffold.roof_simultaneous_joint_envelopes/1", "frame_basis_sha256": _digest(frame),
                "load_basis_ref": "Analytical", "strength_combinations": ["G"], "serviceability_combinations": ["G"],
                "serviceability": declaration["serviceability"], "nodes": {}}
    payload = json.dumps(schedule).encode()
    digest = hashlib.sha256(payload).hexdigest()
    (tmp_path / (digest+".json")).write_bytes(payload)
    gravity["joint_rating_catalog"] = [digest]
    frozen = propose(snapshot, profile)
    basis = read(frozen)
    assert basis["declaration"] == profile and snapshot == original
    selected, = frozen["ancillary_geometry"]["roof_planes"]
    assert selected["properties"]["frame_analysis"] == {**frame, "joint_assessment": digest}
    with pytest.raises(ValueError, match="ratings must reference actual nodes"):
        calculate_draft_gravity_reactions(frozen, basis)
    gravity["projected_dead_kn_m2"] *= 2
    changed, = propose(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    assert "joint_assessment" not in changed["properties"]["frame_analysis"]


def test_selected_standard_framing_candidate_replays_without_catalog_mutation():
    from app.services.calculators.roof_framing_draft import select_framing_declaration

    snapshot, profile = source()
    identity = profile["profile_id"]
    rules = {"structural": {"roof_framing_profiles": {identity: profile}}}
    roof = {"framing_profile_id": identity}
    selected = select_framing_declaration(roof, rules)
    frozen = propose(snapshot, selected)
    profile["seed_section"]["width_mm"] += 10
    assert read(frozen)["declaration"] == selected
    assert read(frozen)["capacity_approval"] is False
    assert select_framing_declaration({}, rules) is None
    with pytest.raises(ValueError, match="missing from the selected run standard"):
        select_framing_declaration(roof, {})
    with pytest.raises(ValueError, match="or declare framing directly"):
        select_framing_declaration({**roof, "framing_draft": profile}, rules)
    profile["profile_id"] = "OTHER"
    with pytest.raises(ValueError, match="ID differ"):
        select_framing_declaration(roof, rules)


@pytest.mark.parametrize("swap", [False, True])
def test_projected_tributaries_cover_two_gable_faces_and_split_ridge(swap):
    from app.services.calculators.roof_framing_draft import projected_roof_tributaries

    snapshot, profile = source(swap=swap)
    frozen = propose(snapshot, profile)
    report, = projected_roof_tributaries(frozen, read(frozen))
    assert list(report["face_areas_m2"].values()) == [12., 12.]
    assert sum(member["projected_area_m2"] for member in report["members"]) == pytest.approx(24.)
    shares = [row for row in report["members"] if len(row["face_areas_m2"]) == 2]
    assert len(shares) == 3
    assert all(row["projected_span_m"] == pytest.approx(2.) for row in shares)
    assert all(list(row["face_areas_m2"].values()) == pytest.approx([1., 1.]) for row in shares)


def test_each_framing_component_needs_its_own_bearing_path():
    from dataclasses import replace

    from app.services.calculators.roof_framing_draft import _require_bearing_paths
    from tests.unit.test_phase28i_roof_member_calculations import declared_source

    plane, composition = declared_source()
    structure = validate_roof_structure_layout(plane)
    assert structure is not None
    bearings = validate_roof_bearings(plane, structure, composition)
    member, = structure.members
    remote = replace(member, id="separate-member", start_mm=(1000, 3000, 2800), end_mm=(3000, 3000, 2800))
    two_components = replace(structure, members=(member, remote))
    with pytest.raises(ValueError, match="disconnected from all bearing heads"):
        _require_bearing_paths(two_components, bearings)

    remote_bearing = replace(bearings[0], id="separate-bearing", member_id=remote.id,
                             column_id="separate-column", contact_mm=(1000, 3000, 2700))
    _require_bearing_paths(two_components, (*bearings, remote_bearing))


@pytest.mark.parametrize("swap,overhang,declared", [(False, 0., False), (True, 0., False),
                                                  (False, 500., False), (False, 0., True)])
def test_automatic_grid_uses_actual_supports_and_preserves_geometry(swap, overhang, declared):
    snapshot, profile = source(swap=swap, overhang=overhang, declared=declared)
    before = deepcopy(snapshot)
    result = propose(snapshot, profile)
    assert snapshot == before and propose(snapshot, profile) == result
    assert read(snapshot) is None
    assert read(result) == result["roof_framing_draft_basis"]
    roof, = result["ancillary_geometry"]["roof_planes"]
    assert roof["properties"]["solved_geometry"] == before["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"]
    assert roof["properties"]["gaps"] == before["ancillary_geometry"]["roof_planes"][0]["properties"]["gaps"]
    assert result["ancillary_geometry"]["columns"] == before["ancillary_geometry"]["columns"]
    plane = {**roof, "vertices": [p[:2] for p in roof["properties"]["solved_geometry"]["boundary_mm"]]}
    layout = validate_roof_structure_layout(plane)
    composition = {"floors": [{"floor_id": "F1", "level_z_mm": 0.}], "columns": [
        {"id": c["id"], "floor_id": "F1", "x_mm": c["x_m"]*1000, "y_mm": c["y_m"]*1000,
         "width_mm": 200., "depth_mm": 200., "height_mm": 2700.}
        for c in snapshot["ancillary_geometry"]["columns"]]}
    bearings = validate_roof_bearings(plane, layout, composition)
    assert {b.column_id for b in bearings} == {"C1", "C2", "C3", "C4"}
    assert sorted(b.contact_mm for b in bearings) == sorted(
        (c["x_m"]*1000, c["y_m"]*1000, 2700.) for c in before["ancillary_geometry"]["columns"])
    axes = [tuple(sorted((m.start_mm, m.end_mm))) for m in layout.members]
    assert len(axes) == len(set(axes))
    adjacency = {}
    for a, b in axes:
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)
    reached, pending = set(), [next(iter(adjacency))]
    while pending:
        node = pending.pop()
        if node not in reached:
            reached.add(node)
            pending.extend(adjacency[node]-reached)
    assert reached == adjacency.keys(), "DISCONNECTED_ROOF_DRAFT"
    rows, = result["roof_framing_draft_basis"]["roofs"]
    assert rows["member_count"] == len(layout.members)
    assert rows["total_length_m"] == pytest.approx(math.fsum(math.dist(*axis) for axis in axes)/1000)
    assert rows["candidate_volume_m3"] == pytest.approx(rows["total_length_m"]*.1*.2)
    assert rows["capacity_approval"] is False
    if not swap and overhang == 0.:
        # 4 frame stations, 5 purlin rows, 4 ties. Rafter intersections are actual nodes.
        assert len(layout.members) == 35
        assert sorted({p[0] for axis in axes for p in axis}) == [0., 2000., 4000., 6000.]
        assert sorted({p[1] for axis in axes for p in axis}) == [0., 1000., 2000., 3000., 4000.]
        assert rows["total_length_m"] == pytest.approx(30+16+16/math.cos(math.radians(30)))


@pytest.mark.parametrize("change,error", [
    ("missing", "found 0 of 0"), ("wrong_floor", "found 0 of 4"), ("interior", "support rows"),
    ("height", "head levels"), ("head_above", "clearance"), ("duplicate", "duplicate"),
    ("protected", "protected"), ("bound", "geometry-bound"), ("frozen", "frozen"),
    ("bool", "finite"), ("dense", "budget"), ("extra", "fields"),
    ("no_basis", "basis_ref"), ("nonrect", "rectangular"),
])
def test_draft_rejects_invalid_sources_without_modifying_any_input(change, error):
    snapshot, profile = source()
    columns = snapshot["ancillary_geometry"]["columns"]
    roof = snapshot["ancillary_geometry"]["roof_planes"][0]
    if change == "missing":
        columns.clear()
    elif change == "wrong_floor":
        for column in columns:
            column["floor_id"] = "GROUND-FLOOR"
    elif change == "interior":
        columns.append({**columns[0], "id": "MID", "x_m": 3., "y_m": 2.})
    elif change == "height":
        columns[0]["height_m"] -= .01
    elif change == "head_above":
        for column in columns:
            column["height_m"] = 3.
    elif change == "duplicate":
        columns.append(deepcopy(columns[0]))
    elif change == "protected":
        roof["source"] = "engineer"
    elif change == "bound":
        roof["properties"]["structure_layout"] = {}
    elif change == "frozen":
        roof["design_run_id"] = "OLD-RUN"
    elif change == "bool":
        profile["max_frame_spacing_mm"] = True
    elif change == "dense":
        profile["max_frame_spacing_mm"] = 1.
    elif change == "extra":
        profile["pretend_safe"] = True
    elif change == "no_basis":
        profile["basis_ref"] = ""
    else:
        from app.services.calculators.roof_geometry import solve_declared_gable_roof
        roof["properties"]["solved_geometry"] = solve_declared_gable_roof(
            footprint_mm=[(0.,0.),(6000.,0.),(6000.,4000.),(4000.,4000.),(4000.,2000.),(0.,2000.)],
            roof_type="gable_roof", slope_deg=30., slope_direction_deg=90., eave_elevation_mm=3000., overhang_mm=0.)
    before = deepcopy((snapshot, profile))
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT.*"+error):
        propose(snapshot, profile)
    assert (snapshot, profile) == before


@pytest.mark.parametrize("change", ["member", "bearing", "volume", "column", "profile", "parent", "hash"])
def test_frozen_framing_rejects_corruption_even_with_rehashed_basis(change):
    snapshot, profile = source()
    result = propose(snapshot, profile)
    basis = result["roof_framing_draft_basis"]
    props = result["ancillary_geometry"]["roof_planes"][0]["properties"]
    if change == "member":
        props["structure_layout"]["members"].pop()
    elif change == "bearing":
        props["structure_bearings"]["bearings"][0]["column_id"] = "FOREIGN"
    elif change == "volume":
        basis["roofs"][0]["candidate_volume_m3"] += .01
    elif change == "column":
        result["ancillary_geometry"]["columns"][0]["height_m"] -= .01
    elif change == "profile":
        basis["declaration"]["max_frame_spacing_mm"] = 2500.
    elif change == "parent":
        basis["parents"][0]["properties"]["solved_geometry"]["boundary_mm"][0][0] += 10.
    else:
        basis["basis_sha256"] = "0"*64
    if change != "hash":
        body = {k: v for k, v in basis.items() if k != "basis_sha256"}
        basis["basis_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT"):
        read(result)


def snapshot_rows():
    from types import SimpleNamespace
    from uuid import uuid4

    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from tests.test_architecture_snapshot import _source_rows

    project, spec, run, rooms, boundaries, walls, openings = _source_rows()
    geometry, profile = source()
    floor = rooms[0].floor_id
    roof_id = uuid4()
    raw = geometry["ancillary_geometry"]["roof_planes"][0]
    solved = raw["properties"]["solved_geometry"]
    raw["properties"]["edge_trim"] = build_roof_edge_trim(solved, fascia_drop_mm=200., source_status="derived_preliminary")
    common = {"project_id": project, "source_spec_id": spec, "design_run_id": None,
              "status": "preliminary", "source": "ai", "properties": {}, "confidence": None}
    roof = SimpleNamespace(**{**common, **raw, "id": roof_id, "floor_id": floor,
        "plane_label": "R1", "roof_type_code": "gable_roof", "slope_deg": 30., "slope_direction_deg": 90.,
        "eave_elevation_m": 3., "ridge_elevation_m": solved["ridge_elevation_mm"]/1000,
        "overhang_m": 0., "material": "metal_sheet"})
    columns = [SimpleNamespace(**{**common, **c, "id": uuid4(), "floor_id": floor, "column_label": c["id"],
                                 "section_type": "rectangular", "material": "RC"})
               for c in geometry["ancillary_geometry"]["columns"]]
    vertices = [SimpleNamespace(**{**common, "id": uuid4(), "roof_plane_id": roof_id,
        "vertex_order": i, "x_m": p[0]/1000, "y_m": p[1]/1000, "z_m": p[2]/1000})
        for i, p in enumerate(solved["boundary_mm"], 1)]
    return {"project_id": project, "spec_id": spec, "design_run_id": run, "rooms": rooms, "boundaries": boundaries,
            "walls": walls, "openings": openings, "lineage_by_room": {rooms[0].id: "baseline_room_unit"},
            "ancillary_geometry": {"roof_planes": [roof], "columns": columns, "roof_plane_boundary_vertices": vertices}}, profile


def test_new_snapshot_build_restore_and_calculation_share_framing_quantities():
    from app.services.architecture_snapshot import (
        build_architecture_geometry_snapshot,
        load_architecture_geometry_snapshot,
    )
    from app.services.calculators.orchestrator import _calc_architecture

    rows, profile = snapshot_rows()
    snapshot = build_architecture_geometry_snapshot(**rows, roof_framing_draft=profile)
    basis = read(snapshot)
    assert basis["roofs"][0]["member_count"] == 35
    assert basis["roofs"][0]["candidate_volume_m3"] == pytest.approx((46+16/math.cos(math.radians(30)))*.02)
    restored = load_architecture_geometry_snapshot({"architecture_geometry": snapshot},
        **{k: rows[k] for k in ("project_id", "spec_id", "design_run_id")})
    roof, = restored.ancillary_geometry["roof_planes"]
    assert roof.properties["structure_layout"] == snapshot["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]
    assert "structure_layout" not in rows["ancillary_geometry"]["roof_planes"][0].properties
    architecture = _calc_architecture({"rooms": [], "floors": 1, "architecture_geometry": snapshot})
    assert architecture["roof_framing_draft_basis"] == basis
    snapshot["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]["members"].pop()
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT"):
        load_architecture_geometry_snapshot({"architecture_geometry": snapshot},
            **{k: rows[k] for k in ("project_id", "spec_id", "design_run_id")})


def test_existing_snapshot_restore_refuses_corrupt_automatic_framing():
    from app.services.architecture_snapshot import (
        build_architecture_geometry_snapshot,
        load_architecture_geometry_snapshot,
    )
    rows, profile = snapshot_rows()
    result = propose(build_architecture_geometry_snapshot(**rows), profile)
    result["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]["members"].pop()
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT"):
        load_architecture_geometry_snapshot({"architecture_geometry": result},
            **{k: rows[k] for k in ("project_id", "spec_id", "design_run_id")})


def test_architecture_calculation_retains_real_framing_inventory_and_quantities():
    from app.services.architecture_snapshot import build_architecture_geometry_snapshot
    from app.services.calculators.orchestrator import _calc_architecture
    rows, profile = snapshot_rows()
    result = propose(build_architecture_geometry_snapshot(**rows), profile)
    actual = _calc_architecture({"rooms": [], "floors": 1, "architecture_geometry": result})
    assert actual["roof_framing_draft_basis"] == result["roof_framing_draft_basis"]
    assert actual["warnings"] == [row["statement"] for row in result["roof_framing_draft_basis"]["roofs"]]


def test_generated_grid_runs_through_actual_frame_solver_without_hidden_supports():
    from app.services.calculators.roof_frame_analysis import (
        validate_roof_frame_analysis,
    )
    snapshot, profile = source()
    result = propose(snapshot, profile)
    roof, = result["ancillary_geometry"]["roof_planes"]
    roof["vertices"] = [p[:2] for p in roof["properties"]["solved_geometry"]["boundary_mm"]]
    props = roof["properties"]
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    props["frame_analysis"] = {
        "schema": "scaffold.roof_frame_analysis/1", "roof_plane_id": "R1",
        "structure_layout_sha256": props["structure_bearings"]["structure_layout_sha256"],
        "bearing_source_sha256": digest(props["structure_bearings"]),
        "units": {"geometry": "mm", "forces": "kN", "line_loads": "kN/m", "modulus": "MPa"},
        "joint_model": "coincident_axes_rigid_not_connection_design", "basis_ref": "Analytic grid calibration",
        "members": [{"member_id": row["id"], "material": "ANALYTIC-TIMBER", "E_mpa": 10000., "nu": .3,
                     "density_kn_m3": 5., "material_basis_ref": "Analytic material, not a selected grade",
                     "section": {"kind": "solid_rectangle", "j_m4": 1e-6, "basis_ref": "Analytic torsion constant"}}
                    for row in props["structure_layout"]["members"]],
        "supports": [{"bearing_id": b["id"], "restraints": {dof: True for dof in ("DX", "DY", "DZ", "RX", "RY", "RZ")}}
                     for b in props["structure_bearings"]["bearings"]],
        "load_cases": ["D"], "load_combinations": {"D": {"D": 1.}},
        "member_loads": [{"id": row["id"], "member_id": row["id"], "case": "D", "direction": "FZ",
                          "w1_kn_m": -.1, "w2_kn_m": -.1} for row in props["structure_layout"]["members"]],
    }
    composition = {"floors": [{"floor_id": "F1", "level_z_mm": 0.}], "columns": [
        {"id": c["id"], "floor_id": "F1", "x_mm": c["x_m"]*1000, "y_mm": c["y_m"]*1000,
         "width_mm": 200., "depth_mm": 200., "height_mm": 2700.} for c in snapshot["ancillary_geometry"]["columns"]]}
    report = validate_roof_frame_analysis(roof, composition)
    assert len(report["members"]) == 35
    assert sum(n["reactions"]["D"][2] for n in report["nodes"]) == pytest.approx((46+16/math.cos(math.radians(30)))*.1)
    assert report["equilibrium"]["D"]["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-8)
    assert report["equilibrium"]["D"]["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-8)
    assert report["capacity_approval"] is False


@pytest.mark.parametrize("hollow", [False, True], ids=["solid", "hollow-catalog"])
def test_draft_gravity_uses_projected_areas_and_actual_member_weights(hollow):
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
    )

    snapshot, profile = source()
    profile["gravity_analysis"] = {
        "basis_ref": "Analytical gravity fixture", "material_basis_ref": "Analytical material",
        "restraint_basis_ref": "Fixed analytical supports", "section_basis_ref": "Analytical solid section",
        "elastic_modulus_mpa": 10000., "poisson_ratio": .3, "unit_weight_kn_m3": 5.,
        "torsion_m4": 1e-6, "projected_dead_kn_m2": .5, "projected_live_kn_m2": 1.,
        "restraints": dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True),
        "combinations": {"G": {"SELF_WEIGHT": 1., "COVERING_DEAD": 1., "ROOF_LIVE": 1.}},
    }
    ratings = {
        row["id"]: {"compression_kn": 1. if row["id"] == "C1" else 100., "uplift_kn": 0.,
                    "basis_ref": f"Analytical seat {row['id']}"}
        for row in snapshot["ancillary_geometry"]["columns"]
    }
    profile["gravity_analysis"]["vertical_contact_ratings_by_column"] = ratings
    gravity = profile["gravity_analysis"]
    if hollow:
        profile["seed_section"].update(kind="rectangular_hollow_catalog", profile_id="ANALYTICAL-RHS",
                                       area_m2=.003, iy_m4=4e-6, iz_m4=12e-6, j_m4=1e-6)
    gravity["additional_vertical_pressures"] = {
        "UPLIFT": {"upward_kn_m2": 2., "basis_ref": "Analytical uniform upward load on projected roof area"},
        "EQUIPMENT": {"upward_kn_m2": -.25, "basis_ref": "Analytical uniform permanent equipment load"},
    }
    gravity["combinations"]["UP"] = {"UPLIFT": 1., "SELF_WEIGHT": 1.}
    gravity["combinations"]["EQUIP"] = {"EQUIPMENT": 1.}
    zero_case = deepcopy(profile)
    zero_case["gravity_analysis"]["additional_vertical_pressures"]["UPLIFT"]["upward_kn_m2"] = 0.
    with pytest.raises(ValueError, match="nonzero pressure"):
        propose(snapshot, zero_case)
    frozen = propose(snapshot, profile)
    verified = read(frozen)
    report = calculate_draft_gravity_reactions(frozen, verified)["R1"]
    for bearing, binding in report["bearing_nodes"].items():
        check = report["bearing_contact_demands"][bearing]["vertical_check"]
        column = binding["column_id"]
        assert check["basis_ref"] == ratings[column]["basis_ref"]
        assert check["combinations"]["G"]["passes"] is (column != "C1")
    area = .003 if hollow else .02
    volume = (46 + 16 / math.cos(math.radians(30))) * area
    assert verified["roofs"][0]["candidate_volume_m3"] == pytest.approx(volume)
    assert all(row["section"]["area_m2"] == pytest.approx(area) for row in report["members"])
    weight = volume * 5
    force = 24 * (.5 + 1.) + weight
    assert report["equilibrium"]["UP"]["applied_force_kn"] == pytest.approx([0., 0., 48.-weight])
    assert report["equilibrium"]["EQUIP"]["applied_force_kn"] == pytest.approx([0., 0., -6.])
    assert all(not row["vertical_check"]["combinations"]["UP"]["passes"]
               for row in report["bearing_contact_demands"].values())

    equilibrium = report["equilibrium"]["G"]
    assert equilibrium["applied_force_kn"] == pytest.approx([0., 0., -force])
    assert equilibrium["applied_moment_knm"] == pytest.approx([-2 * force, 3 * force, 0.])
    assert equilibrium["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-8)
    assert equilibrium["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-8)
    assert sum(node["reactions"]["G"][2] for node in report["nodes"]) == pytest.approx(force)
    assert report["capacity_approval"] is False
    roof, = frozen["ancillary_geometry"]["roof_planes"]
    roof["properties"]["frame_analysis"]["member_loads"][0]["w1_kn_m"] *= 2
    with pytest.raises(ValueError, match="frozen framing differs"):
        read(frozen)


def test_transfer_axis_resolves_independent_reactions_and_weight():
    from app.services.calculators.roof_support_candidates import transfer_column_demands

    transfer = {
        "upper_column_id": "U", "lower_column_ids": ["A", "B"],
        "lower_column_heads_m": [[0., 0., 0.], [4., 0., 0.]], "width_m": .35, "depth_m": .2,
        "load_path": {"model": "pin_roller_with_torsion_at_first_support", "basis_ref": "Analytic supports",
                      "beam_unit_weight_kn_m3": 25., "column_unit_weight_kn_m3": 25.},
    }
    upper = {"x_m": 1., "y_m": 0., "height_m": 2., "section_width_m": .2, "section_depth_m": .2}
    report = {
        "source_sha256": "analytical",
        "bearing_nodes": {"seat": {"column_id": "U"}},
        "bearing_contact_demands": {"seat": {"contact_mm": [1000., 0., 3000.], "combinations": {
            "G": {"force_kn": [-4., 6., -20.], "moment_knm": [8., -2., 4.]},
            "UP": {"force_kn": [0., 0., 20.], "moment_knm": [0., 0., 0.]},
        }}},
    }
    delivered = transfer_column_demands(transfer, upper, report, {"G": {"SELF_WEIGHT": 1.}, "UP": {}})
    assert delivered["beam_self_weight_kn"] == pytest.approx(7.)
    assert delivered["upper_column_self_weight_kn"] == pytest.approx(2.)
    service = delivered["combinations"]["G"]
    assert service["applied_force_kn"] == pytest.approx([-4., 6., -29.])
    assert service["applied_moment_about_first_knm"] == pytest.approx([-10., 22., 10.])
    assert service["lower_column_demands"]["A"]["force_kn"] == pytest.approx([-4., 3.5, -23.5])
    assert service["lower_column_demands"]["A"]["moment_knm"] == pytest.approx([-10., 0., 0.])
    assert service["lower_column_demands"]["B"]["force_kn"] == pytest.approx([0., 2.5, -5.5])
    assert service["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-8)
    assert all(row["uplift_requires_restraint"] for row in delivered["combinations"]["UP"]["lower_column_demands"].values())
    assert delivered["capacity_approval"] is False


def test_storey_surface_and_framing_derivations_validate_together_without_hiding_corruption():
    from types import SimpleNamespace
    from uuid import uuid4

    from app.services.architecture_snapshot import build_architecture_geometry_snapshot
    from app.services.calculators.floor_plate_source import FLOOR_PLATE_RULE
    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from app.services.calculators.roof_storey_surface_source import (
        read_storey_roof_surface_basis,
    )

    rows, profile = snapshot_rows()
    upper_room = deepcopy(rows["rooms"][0])
    upper_room.id, upper_room.floor_id = uuid4(), uuid4()
    upper_room.floor.id, upper_room.floor.floor_number = upper_room.floor_id, 2
    upper_room.floor.level_z_m = 3.
    upper_room.floor.z_top_m = 3.
    rows["rooms"].append(upper_room)
    rows["lineage_by_room"][upper_room.id] = "baseline_room_unit"
    upper_walls, wall_ids = [], {}
    for wall in rows["walls"]:
        clone = deepcopy(wall)
        clone.id, clone.room_id, clone.floor_id = uuid4(), upper_room.id, upper_room.floor_id
        wall_ids[wall.id] = clone.id
        upper_walls.append(clone)
    upper_bounds = []
    for bound in rows["boundaries"]:
        clone = deepcopy(bound)
        clone.id, clone.room_id, clone.floor_id = uuid4(), upper_room.id, upper_room.floor_id
        upper_bounds.append(clone)
    for bound in rows["boundaries"]:
        if float(bound.x_m) == 4.:
            bound.x_m = 8.
    for wall in rows["walls"]:
        for field in ("start_x_m", "end_x_m"):
            if float(getattr(wall, field)) == 4.:
                setattr(wall, field, 8.)
    rows["rooms"][0].width_m, rows["rooms"][0].area_sqm = 8., 24.
    rows["rooms"][0].floor.area_sqm = 24.
    upper_openings = []
    for opening in rows["openings"]:
        clone = deepcopy(opening)
        clone.id, clone.room_id, clone.floor_id = uuid4(), upper_room.id, upper_room.floor_id
        clone.wall_segment_id = wall_ids[opening.wall_segment_id]
        upper_openings.append(clone)
    rows["walls"].extend(upper_walls)
    rows["boundaries"].extend(upper_bounds)
    rows["openings"].extend(upper_openings)
    # This independent rectangular calibration has wall solids inside its
    # declared floor perimeter, not projecting corner tabs/nonrectangular eaves.
    for wall in rows["walls"]:
        width = 4. if wall.floor_id == upper_room.floor_id else 8.
        for field in ("start_x_m", "end_x_m"):
            setattr(wall, field, min(width-.075, max(.075, float(getattr(wall, field)))))
        for field in ("start_y_m", "end_y_m"):
            setattr(wall, field, min(2.925, max(.075, float(getattr(wall, field)))))
    roof = rows["ancillary_geometry"]["roof_planes"][0]
    solved = solve_rectangular_roof(footprint_mm=[(0., 0.), (8000., 0.), (8000., 3000.), (0., 3000.)],
        roof_type="gable_roof", slope_deg=25., eave_elevation_mm=5800., overhang_mm=0.)
    roof.floor_id, roof.slope_deg = upper_room.floor_id, 25.
    roof.eave_elevation_m, roof.ridge_elevation_m = 5.8, solved["ridge_elevation_mm"]/1000
    roof.properties = {"solved_geometry": solved, "gaps": solved["gaps"],
        "edge_trim": build_roof_edge_trim(solved, fascia_drop_mm=200., source_status="derived_preliminary")}
    for vertex, point in zip(rows["ancillary_geometry"]["roof_plane_boundary_vertices"], solved["boundary_mm"], strict=True):
        vertex.x_m, vertex.y_m, vertex.z_m = (v/1000 for v in point)
    lower_columns = rows["ancillary_geometry"]["columns"]
    for column, (x, y) in zip(lower_columns, ((4., 0.), (8., 0.), (8., 3.), (4., 3.)), strict=True):
        column.x_m, column.y_m = x, y
    upper_columns = []
    for column in lower_columns:
        clone = deepcopy(column)
        clone.id, clone.floor_id, clone.x_m, clone.height_m = uuid4(), upper_room.floor_id, column.x_m-4, 2.5
        upper_columns.append(clone)
    lower_columns.extend(upper_columns)
    rows["ancillary_geometry"]["site_boundary_vertices"] = [SimpleNamespace(
        id=uuid4(), project_id=rows["project_id"], source_spec_id=rows["spec_id"], design_run_id=None,
        vertex_order=i, x_m=x, y_m=y, properties={}, status="preliminary", source="ai")
        for i, (x, y) in enumerate(((-1., -1.), (9., -1.), (9., 4.), (-1., 4.)), 1)]
    declaration = {"schema": "scaffold.roof_storey_surfaces_input/1", "levels": [
        {"floor_number": 1, "type": "gable_roof", "slope_deg": 10., "slope_direction_deg": 90.,
         "overhang_mm": 0., "eave_elevation_mm": 3000.},
        {"floor_number": 2, "type": "gable_roof", "slope_deg": 25., "slope_direction_deg": 90.,
         "overhang_mm": 0., "eave_elevation_mm": 5800.}]}
    result = build_architecture_geometry_snapshot(**rows, floor_plate_policy=FLOOR_PLATE_RULE,
        roof_storey_surfaces=declaration, roof_framing_draft=profile)
    assert len(result["ancillary_geometry"]["roof_planes"]) == 2
    assert read_storey_roof_surface_basis(result) == result["roof_storey_surface_basis"]
    basis = read(result)
    assert len(basis["roofs"]) == 2 and {row["bearing_count"] for row in basis["roofs"]} == {4}
    upper_floor_id = str(upper_room.floor_id)
    upper_basis, = [row for row in basis["roofs"] if row["support_floor_id"] == upper_floor_id]
    upper_plane, = [row for row in result["ancillary_geometry"]["roof_planes"]
                    if row["id"] == upper_basis["roof_plane_id"]]
    properties = upper_plane["properties"]
    members = {member["id"]: member for member in properties["structure_layout"]["members"]}
    bearings = properties["structure_bearings"]["bearings"]
    expected_columns = {str(column.id): column for column in upper_columns}
    assert {bearing["column_id"] for bearing in bearings} == expected_columns.keys()
    for bearing in bearings:
        column = expected_columns[bearing["column_id"]]
        start, end = members[bearing["member_id"]]["axis_mm"]
        station = bearing["member_station"]
        x, y, z = [a + station * (b - a) for a, b in zip(start, end, strict=True)]
        assert (x, y, z - bearing["seat_below_axis_mm"]) == pytest.approx(
            (column.x_m * 1000, column.y_m * 1000, (3.0 + column.height_m) * 1000)
        )
    transfer_input = deepcopy(result)
    transfer_input.pop("roof_storey_surface_basis")
    parents = transfer_input.pop("roof_framing_draft_basis")["parents"]
    transfer_input["ancillary_geometry"]["roof_planes"] = [
        plane for plane in parents if plane["floor_id"] == upper_floor_id
    ]
    inventory = transfer_input["ancillary_geometry"]["columns"]
    upper_sources = [column for column in inventory if column["floor_id"] == upper_floor_id]
    for column in upper_sources:
        column["x_m"] = 0.6 if column["x_m"] < 2 else 3.4
        column["y_m"] = 0.6 if column["y_m"] < 1.5 else 2.4
    supported = min(upper_sources, key=lambda column: (column["x_m"], column["y_m"]))
    upper = next(floor for floor in transfer_input["floors"] if floor["id"] == upper_floor_id)
    lower = next(floor for floor in transfer_input["floors"] if floor["floor_number"] == 1)
    ground = next(column for column in inventory if column["floor_id"] == lower["id"])
    depth = 0.2
    head = upper["z_top_m"] - upper["slab_thickness_m"] - depth
    anchors = [
        {**ground, "id": str(uuid4()), "x_m": supported["x_m"] + offset,
         "y_m": supported["y_m"], "height_m": head - lower["level_z_m"]}
        for offset in (-0.3, 0.3)
    ]
    inventory.extend(anchors)
    supported["properties"]["roof_transfer_support"] = {
        "lower_column_ids": [column["id"] for column in anchors],
        "width_m": 0.35, "depth_m": depth, "basis_ref": "Analytic transfer source replay",
    }
    frozen = propose(transfer_input, profile)
    report = read(frozen)
    transfer, = report["roofs"][0]["transfer_geometry"]
    assert transfer["upper_column_id"] == supported["id"]
    assert transfer["lower_column_ids"] == [column["id"] for column in anchors]
    assert report["capacity_approval"] is False

    from app.services.architecture_snapshot import _hydrate_ancillary_row
    from app.services.exports import _map_dxf_composition

    snapshot = {"architecture_geometry": frozen}
    run = SimpleNamespace(id=rows["design_run_id"], project_id=rows["project_id"],
                          spec_id=rows["spec_id"], input_snapshot=snapshot)
    geometry = {key: [_hydrate_ancillary_row(row) for row in frozen["ancillary_geometry"][key]]
                for key in ("roof_planes", "roof_plane_boundary_vertices")}
    floor_sources = {floor["id"]: floor for floor in frozen["floors"]}
    programs = [{**room, "floor_source_spec_id": str(run.spec_id),
                 "floor_number": floor_sources[room["floor_id"]]["floor_number"]}
                for room in frozen["rooms"]]
    mapped = _map_dxf_composition(run, SimpleNamespace(properties={}), programs, geometry)
    emitted, = mapped.roof.planes
    assert emitted["source_ref"]["transfer_geometry"] == [transfer]
    for column in frozen["ancillary_geometry"]["columns"]:
        if column["id"] == anchors[0]["id"]:
            column["x_m"] -= 0.01
    with pytest.raises(ValueError, match="frozen framing differs from current source/profile"):
        read(frozen)

    result["ancillary_geometry"]["roof_planes"][0]["properties"]["structure_layout"]["members"].pop()
    with pytest.raises(ValueError, match="ROOF_FRAMING_DRAFT"):
        read_storey_roof_surface_basis(result)


def test_new_run_replaces_axis_self_weight_with_physical_cut_body_weight():
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions,
    )
    from tests.helpers.roof_member_search import member_search_declaration

    snapshot, _ = source()
    original = deepcopy(snapshot)
    profile = next(row for row in member_search_declaration()["candidate_profiles"]
                   if row["profile_id"] == "RHS-PUBLISHED")
    plane, = propose(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    ids = [row["id"] for row in plane["properties"]["structure_layout"]["members"]]
    gravity = profile["gravity_analysis"]
    gravity["section_fit_by_roof"] = {"R1": {"schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical fitted-roof calibration",
        "cuts": {identity: {"start_mm": 0., "end_mm": 0.} for identity in ids}}}
    trimmed = ids[0]
    gravity["section_fit_by_roof"]["R1"]["cuts"][trimmed] = {"start_mm": 100., "end_mm": 50.}
    baseline = propose(snapshot, profile)
    before = calculate_draft_gravity_reactions(baseline, read(baseline))["R1"]
    gravity["joint_self_weight_by_roof"] = {"R1": {
        "schema": "scaffold.roof_joint_self_weight/1", "case": "SELF_WEIGHT",
        "joints": [{"node_id": node["id"], "point_mm": node["point_mm"], "assembly_ref": "Analytic component",
                    "components": [{"id": node["id"]+":test", "volume_mm3": 2000000.,
                                    "density_kn_m3": 50., "material_basis_ref": "Analytical density",
                                    "centroid_mm": node["point_mm"]}]}
                   for node in before["nodes"]]}}
    gravity["physical_member_self_weight_by_roof"] = {
        "R1": {"schema": "scaffold.roof_physical_member_self_weight/1", "case": "SELF_WEIGHT"}}
    frozen = propose(snapshot, profile)
    basis = read(frozen)
    report = calculate_draft_gravity_reactions(frozen, basis)["R1"]
    saved = report["physical_member_self_weight"]
    removed = .15*profile["seed_section"]["area_m2"]*gravity["unit_weight_kn_m3"]
    added = .1*len(before["nodes"])
    assert saved["analytical_axis_weight_kn"]-saved["total_weight_kn"] == pytest.approx(removed)
    assert report["joint_self_weight"]["total_weight_kn"] == pytest.approx(added)
    assert set(saved["members"]) == set(ids)
    for case, factors in gravity["combinations"].items():
        expected = before["equilibrium"][case]["applied_force_kn"][2] + (removed-added)*factors.get("SELF_WEIGHT", 0.)
        assert report["equilibrium"][case]["applied_force_kn"][2] == pytest.approx(expected)
    assert snapshot == original
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert read(json.loads(json.dumps(frozen, sort_keys=True))) == basis
    assert calculate_draft_gravity_reactions(baseline, read(baseline))["R1"] == before
    search = member_search_declaration()
    search["candidate_profiles"] = [deepcopy(profile)]
    search["candidate_profiles"][0]["gravity_analysis"].pop("joint_self_weight_by_roof")
    with pytest.raises(ValueError, match="physical member self-weight requires a fitted assembly weight objective"):
        propose(snapshot, search)
    gravity["physical_member_self_weight_by_roof"]["OTHER"] = gravity["physical_member_self_weight_by_roof"].pop("R1")
    with pytest.raises(ValueError, match="physical_member_self_weight_by_roof.*actual roof IDs"):
        propose(snapshot, profile)
