"""Declared variations of real recorded source;not live/structural approval."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import uuid

import pytest
from shapely.geometry import GeometryCollection, LineString, Polygon, box, mapping, shape
from shapely import union_all

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.calculators.floor_plate_source import derive_floor_plate_sources, validate_floor_plate_sources
from app.services.calculators.wall_datum_source import (
    WALL_DATUM_RULE, derive_wall_head_assemblies, propose_wall_datum, read_wall_datum_basis,
    measure_wall_head_contact, propose_preliminary_wall_heads, read_wall_head_assemblies, unresolved_wall_head_contacts,
)


def profiles(snapshot):
    values = {row["floor_id"]: row for row in derive_floor_plate_sources(snapshot)}
    for floor in snapshot["floors"]:
        floor["floor_plate_source"] = values[floor["id"]]
    return snapshot


@pytest.fixture
def source():
    path = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "7a676f078ed115277affd6f4994dda1d80f5139e174bae2a2e654915ef044d43"
    return profiles(json.loads(raw)["architecture_geometry"])


def candidates(snapshot):
    lower, upper = sorted(snapshot["floors"], key=lambda row: row["floor_number"])
    region = union_all([Polygon(row["exterior_m"], row["holes_m"])
                        for row in upper["floor_plate_source"]["regions"]])
    result = []
    for wall in snapshot["walls"]:
        line = LineString([(wall["start_x_m"], wall["start_y_m"]), (wall["end_x_m"], wall["end_y_m"])])
        if wall["floor_id"] == lower["id"] and region.buffer(1e-9).covers(line.buffer(wall["thickness_m"]/2, cap_style=2)):
            result.append(wall)
    assert result
    return lower, upper, result


def test_loader_rejects_changed_datum_quantity(source):
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    assert proposed["wall_datum_basis"]["changes"]
    proposed["wall_datum_basis"]["changes"][0]["gross_side_area_delta_m2"] += .01
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE"):
        load_architecture_geometry_snapshot({"architecture_geometry": proposed},
            project_id=uuid.UUID(proposed["project_id"]), spec_id=uuid.UUID(proposed["spec_id"]),
            design_run_id=uuid.UUID(proposed["design_run_id"]))


@pytest.fixture
def wall_head_control(source):
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    contact = next(row for row in unresolved_wall_head_contacts(proposed) if row["opening_ids"])
    declared = {
        key: contact[key] for key in ("wall_id", "upper_floor_id", "slab_profile_sha256", "opening_ids")
    }
    declared.update({
        "type": "nonbearing_movement_joint",
        # Fixture values test software limits only and do not certify a construction detail.
        "assembly_code": "DECLARED_TEST_ASSEMBLY",
        "product_detail_ref": "test-product-detail",
        "movement_basis_ref": "test-movement-calculation",
        "lateral_restraint_basis_ref": "test-restraint-calculation",
        "min_gap_mm": 35, "max_gap_mm": 65,
        "closing_movement_mm": 5, "opening_movement_mm": 7,
    })
    return proposed, contact, declared


def test_wall_head_geometry_uses_partial_contact_and_keeps_opening_owner(wall_head_control):
    proposed, contact, declared = wall_head_control
    before = deepcopy(proposed)
    proposed["wall_head_assemblies"] = derive_wall_head_assemblies(proposed, [declared])
    restored = json.loads(json.dumps(proposed))
    assembly, = read_wall_head_assemblies(restored)
    assert before["openings"] == proposed["openings"]
    assert before["walls"] == proposed["walls"]
    assert assembly["opening_ids"] == contact["opening_ids"]
    assert assembly["supports_gravity"] is False and assembly["engineer_review"] == "PENDING"
    footprint = shape(assembly["footprint_mm"])
    assert footprint.intersection(shape(contact["exposed_footprint_mm"])).area < 1e-6
    assert assembly["nominal_void_volume_m3"] == pytest.approx(footprint.area * 50 / 1e9)
    assembly["footprint_mm"] = contact["exposed_footprint_mm"]
    restored["wall_head_assemblies"]["assemblies"] = [assembly]
    with pytest.raises(ValueError, match="WALL_HEAD_SOURCE"):
        read_wall_head_assemblies(restored)


def test_preliminary_wall_head_defaults_are_geometry_bound_and_versioned(wall_head_control):
    snapshot, contact, _ = wall_head_control
    assert not propose_preliminary_wall_heads(snapshot)
    wall = next(row for row in snapshot["walls"] if row["id"] == contact["wall_id"])
    wall["wall_type_code"] = "wall_brick_150_nonbearing"
    declarations = propose_preliminary_wall_heads(snapshot)
    snapshot["wall_head_assemblies"] = derive_wall_head_assemblies(snapshot, declarations)
    head, = read_wall_head_assemblies(json.loads(json.dumps(snapshot)))
    assert head["opening_ids"] == contact["opening_ids"]
    assert head["supports_gravity"] is False and head["engineer_review"] == "PENDING"
    basis = head["movement_joint_design"]
    assert basis["nominal_gap_mm"] == pytest.approx(50.)
    assert basis["review_status"] == "ENGINEER REVIEW REQUIRED"
    with pytest.raises(ValueError, match="preliminary concept"):
        derive_wall_head_assemblies(snapshot, [{**declarations[0], "opening_movement_mm": 4.}])


def test_wall_head_takeoff_excludes_slab_boundary_touch_without_area():
    wall = {"start_x_m": 0., "start_y_m": 0., "end_x_m": 3., "end_y_m": 0., "thickness_m": .15}
    contact = GeometryCollection([box(0, -75, 1000, 75), LineString([(1000, 75), (3000, 75)])])
    takeoff = measure_wall_head_contact(wall, {"footprint_mm": mapping(contact)})
    assert takeoff["covered_length_m"] == 1.
    assert takeoff["covered_intervals_mm"] == [[0., 1000.]]
    assert takeoff["constant_width_bands"] == [{"start_mm": 0., "end_mm": 1000., "support_strips_mm": [[-75., 75.]]}]


def test_wall_head_section_cuts_cover_only_the_clipped_footprint(wall_head_control):
    from app.services.generators.architectural_plan_geometry import section_wall_head_bounds

    proposed, contact, declared = wall_head_control
    assembly, = derive_wall_head_assemblies(proposed, [declared])["assemblies"]

    def cut_inside(polygon):
        center = polygon.representative_point()
        half = center.distance(polygon.boundary) / 2.
        return (center.x-half, center.y), (center.x+half, center.y), half

    start, end, half = cut_inside(shape(assembly["footprint_mm"]))
    cut, = section_wall_head_bounds(assembly, start, end)
    reverse, = section_wall_head_bounds(assembly, end, start)
    assert cut == pytest.approx((0., assembly["bottom_z_mm"], 2*half, assembly["top_z_mm"]))
    assert reverse == pytest.approx(cut)
    start, end, _half = cut_inside(shape(contact["exposed_footprint_mm"]))
    assert section_wall_head_bounds(assembly, start, end) == ()


def test_wall_head_facade_uses_disconnected_contacts_and_foreground_visibility():
    from app.services.generators.architectural_plan_geometry import elevation_facades
    from app.services.generators.base import DXFFloorInput
    from app.services.generators.cad_truth_gate import _WallHeadSource, _reader_elevation_regions

    def wall(identity, x0, x1, y, height):
        return {"id": identity, "is_exterior": True, "start_x_mm": x0, "end_x_mm": x1,
                "start_y_mm": y, "end_y_mm": y, "height_mm": height}

    footprint = union_all([box(1000., -50., 3000., 50.), box(5000., -50., 9000., 50.)])
    host = wall("host", 0., 10000., 0., 2800.)
    host["wall_head_assembly"] = {"footprint_mm": mapping(footprint), "bottom_z_mm": 2800., "top_z_mm": 2850.}
    foreground = wall("near-north", 2000., 7000., 200., 3000.)
    background = wall("behind-south", 1000., 3000., 400., 2850.)
    floor = DXFFloorInput(uuid.uuid4(), 1, 0., [(0., -100.), (10000., 400.)], [], [host, foreground, background], [], 150.)
    source = _WallHeadSource(str(floor.floor_id), "upper-floor", "test-slab-hash", footprint, 2800., 2850.)

    facades = {facade.direction: facade for facade in elevation_facades([floor])}
    expected = {"SOUTH": [(1000., 3000.), (5000., 9000.)], "NORTH": [(1000., 3000.)]}
    for direction, spans in expected.items():
        target = union_all([box(left, 2800., right, 2850.) for left, right in spans])
        facade = facades[direction]
        oracle = _reader_elevation_regions([asdict(floor)], axis=0, reverse=facade.reverse,
            view_min=0., view_max=10000., nearest_max=direction == "NORTH", wall_heads={"host": source})
        assert target.equals(facade.wall_head_regions["host"])
        assert target.equals(oracle["head:host"])
    assert "behind-south" not in facades["SOUTH"].wall_regions


@pytest.mark.parametrize(("key", "value"), [
    ("opening_ids", []),
    ("slab_profile_sha256", "different-slab-profile"),
    ("max_gap_mm", 50),
    ("lateral_restraint_basis_ref", ""),
])
def test_wall_head_rejects_missing_ownership_or_engineering_evidence(wall_head_control, key, value):
    proposed, _, declared = wall_head_control
    with pytest.raises(ValueError, match="WALL_HEAD_SOURCE"):
        derive_wall_head_assemblies(proposed, [{**declared, key: value}])


def test_source_geometry_quantities_protection_and_replay_are_exact(source):
    before = deepcopy(source)
    lower, upper, covered = candidates(source)
    target = upper["level_z_m"]-upper["slab_thickness_m"]-lower["level_z_m"]
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    assert source == before and proposed == propose_wall_datum(source, WALL_DATUM_RULE)
    assert read_wall_datum_basis(source) is None
    basis = read_wall_datum_basis(proposed)
    assert basis == proposed["wall_datum_basis"]
    assert validate_floor_plate_sources(proposed)
    by_id = {wall["id"]: wall for wall in proposed["walls"]}
    changed = {row["wall_id"]: row for row in basis["changes"]}
    assert set(changed) == {row["id"] for row in covered}
    for wall in covered:
        actual = by_id[wall["id"]]
        assert {key: value for key, value in actual.items() if key != "height_m"} == {
            key: value for key, value in wall.items() if key != "height_m"}
        assert actual["height_m"] == pytest.approx(target, abs=1e-12)
        length = ((wall["end_x_m"]-wall["start_x_m"])**2+(wall["end_y_m"]-wall["start_y_m"])**2)**.5
        row = changed[wall["id"]]
        assert row["source_length_m"] == pytest.approx(length, abs=1e-12)
        assert row["gross_side_area_after_m2"] == pytest.approx(length*target, abs=1e-12)
        assert row["gross_side_area_delta_m2"] == pytest.approx(length*(target-wall["height_m"]), abs=1e-12)
    for wall in source["walls"]:
        if wall["id"] not in changed:
            assert by_id[wall["id"]] == wall
    for key in ("rooms", "boundaries", "openings", "ancillary_geometry"):
        assert proposed[key] == source[key]


@pytest.mark.parametrize("collection,field,value", [
    ("rooms", "status", "confirmed"), ("walls", "source", "user"),
    ("boundaries", "status", "verified"), ("openings", "source", "engineer"),
])
def test_any_protected_room_part_preserves_all_its_walls(source, collection, field, value):
    _, _, covered = candidates(source)
    choices = [(wall, row) for wall in covered for row in source[collection]
               if (row["id"] if collection == "rooms" else row["room_id"]) == wall["room_id"]]
    assert choices
    wall, row = choices[0]
    row[field] = value
    profiles(source)
    original = deepcopy(source)
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    expected = {row["id"]: row for row in original["walls"] if row["room_id"] == wall["room_id"]}
    assert expected and {row["id"]: row for row in proposed["walls"] if row["id"] in expected} == expected
    assert not (set(expected) & {row["wall_id"] for row in proposed["wall_datum_basis"]["changes"]})
    assert source == original


@pytest.mark.parametrize("mutation", ["quantity", "height", "prior_height", "missing_wall", "statement"])
def test_frozen_wall_derivation_never_trusts_tampered_numbers(source, mutation):
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    row = proposed["wall_datum_basis"]["changes"][0]
    if mutation == "quantity":
        row["gross_side_area_after_m2"] += .1
    elif mutation == "height":
        next(w for w in proposed["walls"] if w["id"] == row["wall_id"])["height_m"] += .001
    elif mutation == "prior_height":
        row["before_height_m"] += .001
    elif mutation == "missing_wall":
        row["wall_id"] = "foreign-wall"
    else:
        proposed["wall_datum_basis"]["statement"] = "approved"
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE"):
        read_wall_datum_basis(proposed)


def test_policy_rejects_opening_above_proposed_datum(source):
    _, upper, covered = candidates(source)
    choices = [(wall, opening) for wall in covered for opening in source["openings"]
               if opening["wall_segment_id"] == wall["id"]]
    assert choices
    wall, opening = choices[0]
    opening["height_m"] = upper["level_z_m"]+1.
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE.*opening"):
        propose_wall_datum(source, WALL_DATUM_RULE)


def test_policy_requires_actual_floor_data_and_explicit_activation(source):
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE.*policy"):
        propose_wall_datum(source, "automatic")
    for floor in source["floors"]:
        floor.pop("floor_plate_source")
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE.*net floor profiles"):
        propose_wall_datum(source, WALL_DATUM_RULE)


@pytest.mark.parametrize("upper_level,slab_thickness", [(2.9, .1), (3.2, .2)])
def test_datum_uses_changed_actual_levels_and_thickness_not_default_height(source, upper_level, slab_thickness):
    from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair

    lower, upper, _ = candidates(source)
    upper["level_z_m"] = upper_level
    upper["slab_thickness_m"] = slab_thickness
    # Keep this declared source variation coherent with its real served stair.
    for shaft in source["ancillary_geometry"]["stair_shafts"]:
        previous = shaft["properties"]["stair_geometry"]
        shaft["properties"]["stair_geometry"] = solve_u_stair(
            bottom_level_mm=lower["level_z_m"]*1000, top_level_mm=upper_level*1000,
            origin_x_mm=shaft["x_m"]*1000, origin_y_mm=shaft["y_m"]*1000,
            rotation_deg=previous["rotation_deg"], profile=StairDesignProfile(**previous["profile"]),
            available_width_mm=shaft["width_m"]*1000, available_length_mm=shaft["length_m"]*1000)
    profiles(source)
    _, _, covered = candidates(source)
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    expected = upper_level-slab_thickness-lower["level_z_m"]
    walls = {row["id"]: row for row in proposed["walls"]}
    assert covered
    for wall in covered:
        assert walls[wall["id"]]["height_m"] == pytest.approx(expected, abs=1e-12)
    assert read_wall_datum_basis(proposed) == proposed["wall_datum_basis"]


@pytest.mark.parametrize("protection", ["run_bound", "structural", "floor_confirmed"])
def test_other_protected_sources_are_not_redrafted(source, protection):
    lower, _, covered = candidates(source)
    wall = covered[0]
    if protection == "run_bound":
        wall["source_geometry_design_run_id"] = source["design_run_id"]
    elif protection == "structural":
        wall["is_structural"] = True
    else:
        lower["status"] = "confirmed"
    profiles(source)
    before = deepcopy(wall)
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    assert next(row for row in proposed["walls"] if row["id"] == wall["id"]) == before
    assert {"wall_id": wall["id"], "reason": "protected_source"} in proposed["wall_datum_basis"]["preserved"]


@pytest.mark.parametrize("mutation", ["null_changes", "object_changes", "null_row", "missing_height"])
def test_malformed_frozen_derivation_reports_source_error(source, mutation):
    proposed = propose_wall_datum(source, WALL_DATUM_RULE)
    basis = proposed["wall_datum_basis"]
    if mutation == "null_changes":
        basis["changes"] = None
    elif mutation == "object_changes":
        basis["changes"] = {}
    elif mutation == "null_row":
        basis["changes"][0] = None
    else:
        basis["changes"][0].pop("after_height_m")
    with pytest.raises(ValueError, match="WALL_DATUM_SOURCE"):
        read_wall_datum_basis(proposed)
