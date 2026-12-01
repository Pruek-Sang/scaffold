"""Frozen real stair source policy and source-anchor contract, not live proof."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import pytest
from shapely.geometry import Point, Polygon

from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair
from app.services.calculators.stair_lighting import stair_lighting_groups
from app.services.mep_design_basis import build_mep_design_basis, hash_mep_design_basis


def _basis():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_site_equipment_api_input_20261023.json").read_bytes()
    assert sha256(body).hexdigest() == "bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a"
    return build_mep_design_basis(json.loads(body)["run"]["input_snapshot"])


def test_actual_basis_freezes_stair_lighting_policy_without_changing_room_locks():
    rules = _basis()["effective_rules"]["electrical"]
    assert "stair_lighting_policy" in rules, "ST4_STAIR_LIGHTING_POLICY_NOT_FROZEN"
    assert rules["stair_lighting_policy"] == {
        "profile_id": "residential-stair-lighting/1",
        "lights_per_served_floor": 1,
        "switch_topology": "two_location",
        "preliminary_switch_separation_m": 0.4,
    }
    assert rules["lighting_inventory_policy"]["room_counts"] == {"bedroom": 1, "bathroom": 1}


def _inputs():
    basis = _basis()
    return basis["electrical_spatial_source"], basis["effective_rules"]["electrical"]["stair_lighting_policy"]


def _assert_actual_landings(source, policy, groups):
    assert len(groups) == len(source["stair_shafts"]) == 1
    group = groups[0]
    shaft = source["stair_shafts"][0]
    geometry = shaft["properties"]["stair_geometry"]
    assert group["schema"] == "scaffold.stair_lighting_group/1"
    assert group["stair_shaft_id"] == shaft["id"]
    assert group["light_quantity"] == len(group["floor_locations"]) == 2
    assert group["switch_topology"] == "two_location"
    assert group["stair_geometry_sha256"] == geometry["geometry_sha256"]
    assert group["placement_policy_id"] == policy["profile_id"]
    assert group["owner_floor_id"] == shaft["floor_id"]
    assert group["served_floor_ids"] == [row["floor_id"] for row in group["floor_locations"]]
    assert group["photometry_status"] == group["installed_wiring_status"] == "NEEDS_ENGINEER_INPUT"
    assert group["host_wall_status"] == group["mounting_height_status"] == group["physical_clearance_status"] == "needs_data"
    floors = {row["id"]: row for row in source["floors"]}
    for location in group["floor_locations"]:
        actual = next(row for row in geometry["landings"] if row["id"] == location["landing_id"])
        assert actual["role"] == "floor_access"
        assert actual["level_mm"] == floors[location["floor_id"]]["level_z_m"] * 1000
        polygon = Polygon([(point[0]/1000, point[1]/1000) for point in actual["vertices_mm"]])
        light, switch = location["light_anchor_m"], location["switch_anchor_m"]
        points = [Point(row["x_m"], row["y_m"]) for row in (light, switch)]
        assert all(polygon.contains(point) for point in points)
        assert points[0].distance(polygon.centroid) < 1e-12
        assert points[0].distance(points[1]) == pytest.approx(policy["preliminary_switch_separation_m"], abs=1e-12)


def test_actual_source_anchor_groups_preserve_inputs_and_json_replay():
    source, policy = _inputs()
    before = deepcopy((source, policy))
    groups = stair_lighting_groups(source, policy)
    _assert_actual_landings(source, policy, groups)
    assert (source, policy) == before
    assert groups == stair_lighting_groups(json.loads(json.dumps(source, sort_keys=True)), deepcopy(policy))
    source["floors"].reverse()
    assert groups == stair_lighting_groups(source, policy)


def test_actual_stair_label_survives_group_without_changing_control_or_geometry():
    source, policy = _inputs()
    original = deepcopy(source)
    shaft, = source["stair_shafts"]
    assert shaft["shaft_label"] == "STAIR-F01-F02"
    group, = stair_lighting_groups(source, policy)
    assert group.get("stair_label") == shaft["shaft_label"], "STAIR_SOURCE_LABEL_DROPPED"
    shaft.pop("shaft_label")
    legacy, = stair_lighting_groups(source, policy)
    assert "stair_label" not in legacy
    assert {key: value for key, value in group.items() if key != "stair_label"} == legacy
    assert group["stair_shaft_id"] == original["stair_shafts"][0]["id"]
    assert group["stair_geometry_sha256"] == original["stair_shafts"][0]["properties"]["stair_geometry"]["geometry_sha256"]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_real_stair_solver_cardinal_variants_produce_contained_source_anchors(rotation):
    source, policy = _inputs()
    shaft = source["stair_shafts"][0]
    old = shaft["properties"]["stair_geometry"]
    geometry = solve_u_stair(
        bottom_level_mm=old["bottom_level_mm"], top_level_mm=old["top_level_mm"],
        origin_x_mm=old["reservation_mm"]["x"], origin_y_mm=old["reservation_mm"]["y"],
        rotation_deg=rotation, profile=StairDesignProfile(**old["profile"]),
    )
    shaft["properties"]["stair_geometry"] = geometry
    shaft["width_m"], shaft["length_m"] = geometry["reservation_mm"]["width"]/1000, geometry["reservation_mm"]["length"]/1000
    _assert_actual_landings(source, policy, stair_lighting_groups(source, policy))


def test_real_stair_solver_translated_source_moves_anchors_without_reusing_reference_coordinates():
    source, policy = _inputs()
    before = stair_lighting_groups(source, policy)
    shaft = source["stair_shafts"][0]
    old = shaft["properties"]["stair_geometry"]
    dx, dy = 13.125, -7.25
    shaft["x_m"] += dx
    shaft["y_m"] += dy
    shaft["properties"]["stair_geometry"] = solve_u_stair(
        bottom_level_mm=old["bottom_level_mm"], top_level_mm=old["top_level_mm"],
        origin_x_mm=shaft["x_m"]*1000, origin_y_mm=shaft["y_m"]*1000,
        rotation_deg=old["rotation_deg"], profile=StairDesignProfile(**old["profile"]),
    )
    after = stair_lighting_groups(source, policy)
    _assert_actual_landings(source, policy, after)
    assert before[0]["control_group_id"] == after[0]["control_group_id"]
    for old_location, new_location in zip(before[0]["floor_locations"], after[0]["floor_locations"], strict=True):
        for key in ("light_anchor_m", "switch_anchor_m"):
            assert new_location[key]["x_m"] == pytest.approx(old_location[key]["x_m"] + dx, abs=1e-12)
            assert new_location[key]["y_m"] == pytest.approx(old_location[key]["y_m"] + dy, abs=1e-12)


@pytest.mark.parametrize("mutation", ["schema", "missing_floor", "duplicate_floor_id", "duplicate_floor_number",
                                    "missing_surface", "checksum", "units", "corrupt_signed_landing", "landing_role",
                                    "floor_level", "shaft_floor", "shaft_project", "duplicate_shaft", "duplicate_physical",
                                    "floor_project", "floor_spec", "nonadjacent", "separation_zero", "separation_nan",
                                    "separation_bool", "capacity", "count_bool", "count_two", "topology", "profile"])
def test_actual_source_or_policy_corruption_is_not_replaced_by_bbox_or_fake_floor(mutation):
    source, policy = _inputs()
    shaft = source["stair_shafts"][0]
    geometry = shaft["properties"]["stair_geometry"]
    if mutation == "schema":
        source["schema"] = "unsupported"
    elif mutation == "missing_floor":
        source["floors"].pop()
    elif mutation == "duplicate_floor_id":
        source["floors"][1]["id"] = source["floors"][0]["id"]
    elif mutation == "duplicate_floor_number":
        source["floors"][1]["floor_number"] = source["floors"][0]["floor_number"]
    elif mutation == "missing_surface":
        shaft["properties"].pop("stair_geometry")
    elif mutation == "checksum":
        geometry["geometry_sha256"] = "0"*64
    elif mutation == "units":
        geometry["units"] = "m"
    elif mutation in {"corrupt_signed_landing", "landing_role"}:
        if mutation == "corrupt_signed_landing":
            geometry["landings"][0]["vertices_mm"][1] = deepcopy(geometry["landings"][0]["vertices_mm"][0])
        else:
            geometry["landings"][0]["role"] = "intermediate"
        geometry["geometry_sha256"] = sha256(json.dumps({k: v for k, v in geometry.items() if k != "geometry_sha256"},
                                                       sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    elif mutation == "floor_level":
        source["floors"][1]["level_z_m"] += .1
    elif mutation == "shaft_floor":
        shaft["floor_id"] = source["floors"][1]["id"]
    elif mutation == "shaft_project":
        shaft["project_id"] = source["floors"][0]["source_spec_id"]
    elif mutation == "duplicate_shaft":
        source["stair_shafts"].append(deepcopy(shaft))
    elif mutation == "duplicate_physical":
        other = deepcopy(shaft)
        other["id"] = source["floors"][0]["id"]
        source["stair_shafts"].append(other)
    elif mutation == "floor_project":
        source["floors"][1]["project_id"] = shaft["id"]
    elif mutation == "floor_spec":
        source["floors"][1]["source_spec_id"] = shaft["id"]
    elif mutation == "nonadjacent":
        shaft["top_floor_number"] += 1
    elif mutation.startswith("separation_"):
        policy["preliminary_switch_separation_m"] = {"separation_zero": 0, "separation_nan": math.nan, "separation_bool": True}[mutation]
    elif mutation == "capacity":
        policy["preliminary_switch_separation_m"] = 5
    elif mutation in {"count_bool", "count_two"}:
        policy["lights_per_served_floor"] = True if mutation == "count_bool" else 2
    elif mutation == "topology":
        policy["switch_topology"] = "single_location"
    else:
        assert mutation == "profile"
        policy["profile_id"] = ""
    with pytest.raises(ValueError, match="ELECTRICAL_STAIR_SOURCE_NEEDS_DATA"):
        stair_lighting_groups(source, policy)


def test_source_without_shafts_does_not_invent_an_electrical_stair_group():
    source, policy = _inputs()
    source["stair_shafts"] = []
    assert stair_lighting_groups(source, policy) == []


def _resign(geometry):
    geometry["geometry_sha256"] = sha256(json.dumps({k: v for k, v in geometry.items() if k != "geometry_sha256"},
                                                   sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def test_duplicate_actual_surfaces_cannot_hide_behind_different_metadata_hashes():
    source, policy = _inputs()
    other = deepcopy(source["stair_shafts"][0])
    other["id"] = source["floors"][0]["id"]
    geometry = other["properties"]["stair_geometry"]
    geometry["engineering_gaps"].append("EXTRA_COORDINATION_GAP")
    _resign(geometry)
    source["stair_shafts"].append(other)
    with pytest.raises(ValueError, match="duplicate physical stair source"):
        stair_lighting_groups(source, policy)


def test_validator_accepted_numeric_surface_strings_keep_actual_anchor_values():
    source, policy = _inputs()
    before = stair_lighting_groups(source, policy)
    geometry = source["stair_shafts"][0]["properties"]["stair_geometry"]
    geometry["rotation_deg"] = str(geometry["rotation_deg"])
    for landing in geometry["landings"]:
        landing["level_mm"] = str(landing["level_mm"])
        landing["vertices_mm"] = [[str(value) for value in point] for point in landing["vertices_mm"]]
    _resign(geometry)
    after = stair_lighting_groups(source, policy)
    assert before[0]["floor_locations"] == after[0]["floor_locations"]


@pytest.mark.parametrize("bad_input", ["source_none", "policy_none", "unrepresentable_separation"])
def test_invalid_input_has_explicit_source_error_not_attribute_error_or_coincident_devices(bad_input):
    source, policy = _inputs()
    if bad_input == "source_none":
        source = None
    elif bad_input == "policy_none":
        policy = None
    else:
        policy["preliminary_switch_separation_m"] = 1e-300
    with pytest.raises(ValueError, match="ELECTRICAL_STAIR_SOURCE_NEEDS_DATA"):
        stair_lighting_groups(source, policy)


def test_frozen_policy_change_moves_only_switch_anchor_and_changes_basis_hash():
    basis = _basis()
    before = deepcopy(basis)
    source = basis["electrical_spatial_source"]
    policy = basis["effective_rules"]["electrical"]["stair_lighting_policy"]
    old = stair_lighting_groups(source, policy)
    policy["preliminary_switch_separation_m"] = .2
    new = stair_lighting_groups(source, policy)
    assert hash_mep_design_basis(basis) != hash_mep_design_basis(before)
    assert hash_mep_design_basis(basis) == hash_mep_design_basis(json.loads(json.dumps(basis, sort_keys=True)))
    for old_row, new_row in zip(old[0]["floor_locations"], new[0]["floor_locations"], strict=True):
        assert old_row["light_anchor_m"] == new_row["light_anchor_m"]
        light, switch = new_row["light_anchor_m"], new_row["switch_anchor_m"]
        assert math.dist((light["x_m"], light["y_m"]), (switch["x_m"], switch["y_m"])) == pytest.approx(.2)


def test_calculator_source_import_does_not_initialize_cad_or_document_generators():
    root = Path(__file__).resolve().parents[4]
    completed = subprocess.run([sys.executable, "-X", "utf8", "-c", (
        "import sys; from app.services.calculators.stair_lighting import stair_lighting_groups; "
        "loaded=sorted(k for k in sys.modules if k.startswith(('app.services.generators','ezdxf'))); "
        "assert loaded == [], ('ST4_CALCULATOR_IMPORTS_RENDERERS',loaded)"
    )], cwd=root, env={**os.environ, "PYTHONPATH": str(root / 'src/backend') + os.pathsep + str(root / 'src')},
        capture_output=True, text=True, encoding="utf-8", check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
